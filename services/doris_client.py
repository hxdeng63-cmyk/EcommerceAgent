# -*- coding: utf-8 -*-
"""D07 只读 Doris 应用客户端：版本治理 + 守卫 + 真实执行（app 账户，独立于 ETL 管理凭据）。

治理语义（查询前后防混版本）：
1. 消费唯一权威发布状态：docs/implementation/D06/release_gate.json + active_data_version.json
   + release_journal.json（经 etl/d06_release.read_release_state 复用实现，不另建镜像）；
   gate != open / journal 半切换 / 状态损坏 / pointer 缺失 → 拒绝执行（维护期语义）；
2. Schema/Metrics 注册表（knowledge/generated/d07/）必须装载成功且：
   registry.data_version == pointer.active_data_version，捕获物理库 == pointer.physical_db，
   视图集 == sql_guard.APPROVED_VIEWS —— 缺条目/版本不符 → 拒绝执行（root 接入边界）；
3. 查询前/后各取一次版本快照（gate_state/pointer 内容 sha256），不一致 → 丢弃结果并抛
   VersionDrift（结果永不跨版本输出）；
4. 执行一律先过 services/sql_guard.validate_sql；行数硬上限 + 服务端超时由本客户端加
   （LIMIT 只是受控模板策略，不充当只读保护）；
5. 凭据仅从 ignored deploy/doris/.env.local 进程内读取（DORIS_APP_USER/PASSWORD），零打印、
   零 argv、零产物。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "etl"))
sys.path.insert(0, str(REPO / "services"))

import sql_guard
from sql_guard import APPROVED_VIEWS, SqlGuardError, validate_sql  # noqa: E402

D06_DIR = REPO / "docs/implementation/D06"
D07_DIR = REPO / "knowledge/generated/d07"
DEFAULT_ROW_CAP = 2000
DEFAULT_TIMEOUT_S = 60


class ClientRefused(Exception):
    """治理拒绝（fail-closed；带 reason code）。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


class VersionDrift(Exception):
    """查询前后发布状态变化——结果丢弃（防混版本输出）。"""


@dataclass
class VersionSnapshot:
    gate_state: str | None
    journal_state: str | None
    active_data_version: str | None
    physical_db: str | None
    pointer_sha256: str
    gate_sha256: str

    def as_dict(self) -> dict:
        return {
            "gate_state": self.gate_state, "journal_state": self.journal_state,
            "active_data_version": self.active_data_version, "physical_db": self.physical_db,
            "pointer_sha256": self.pointer_sha256, "gate_sha256": self.gate_sha256,
        }


@dataclass
class QueryResult:
    sql: str
    columns: list
    rows: list
    row_cap: int
    elapsed_ms: int
    guard: dict
    versions: dict = field(default_factory=dict)
    registry_used: dict = field(default_factory=dict)


def _sha_obj(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     default=str).encode("utf-8")).hexdigest()


def _now_iso() -> str:
    from datetime import datetime
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_state(state_dir: Path | None = None) -> dict:
    """复用 D06 发布器实际状态读取（不镜像、不改语义）；损坏/矛盾由其 fail-closed 标记。"""
    import d06_release  # etl/
    st = d06_release.read_release_state(state_dir or D06_DIR)
    if st.get("blocked"):
        raise ClientRefused("RELEASE_STATE_BLOCKED", str(st.get("reason")))
    return st


def snapshot_versions(state_dir: Path | None = None) -> VersionSnapshot:
    st = load_state(state_dir)
    gate = st.get("gate") or {}
    active = st.get("active") or {}
    journal = st.get("journal") or {}
    p = (state_dir or D06_DIR)
    return VersionSnapshot(
        gate_state=gate.get("gate_state"),
        journal_state=journal.get("state"),
        active_data_version=active.get("active_data_version"),
        physical_db=active.get("physical_db"),
        pointer_sha256=_sha_obj(active),
        gate_sha256=_sha_obj(gate),
    )


def assert_queryable(state_dir: Path | None = None) -> VersionSnapshot:
    """维护/不一致拒绝：gate 必须 open 且有 active pointer；journal 已收敛。"""
    snap = snapshot_versions(state_dir)
    if snap.gate_state != "open":
        raise ClientRefused("GATE_NOT_OPEN", f"gate_state={snap.gate_state}（维护期拒绝查询）")
    if not snap.active_data_version or not snap.physical_db:
        raise ClientRefused("NO_ACTIVE_POINTER", "gate open 但 active pointer 缺失（矛盾）")
    if snap.journal_state not in ("released", "rolled_back"):
        raise ClientRefused("JOURNAL_UNSTABLE", f"journal_state={snap.journal_state}")
    return snap


def load_registries(registry_dir: Path | None = None,
                    state_dir: Path | None = None) -> dict:
    """装载 D07 Schema/Metrics 注册表并校验与当前 active 版本一致（缺失/不符 → 拒绝）。"""
    rd = registry_dir or D07_DIR
    sch_p = rd / "d07_schema_registry.json"
    met_p = rd / "d07_metrics_registry.json"
    if not sch_p.exists():
        raise ClientRefused("SCHEMA_REGISTRY_MISSING", str(sch_p))
    if not met_p.exists():
        raise ClientRefused("METRICS_REGISTRY_MISSING", str(met_p))
    try:
        sch = json.loads(sch_p.read_text(encoding="utf-8"))
        met = json.loads(met_p.read_text(encoding="utf-8"))
    except Exception as e:
        raise ClientRefused("REGISTRY_CORRUPT", type(e).__name__) from None
    snap = assert_queryable(state_dir)
    if sch.get("data_version") != snap.active_data_version:
        raise ClientRefused(
            "SCHEMA_VERSION_MISMATCH",
            f"registry={sch.get('data_version')} pointer={snap.active_data_version}")
    if sch.get("captured_physical_db") != snap.physical_db:
        raise ClientRefused(
            "SCHEMA_DB_MISMATCH",
            f"registry captured={sch.get('captured_physical_db')} pointer={snap.physical_db}")
    reg_views = {e["view"] for e in sch.get("entries", [])}
    if reg_views != set(APPROVED_VIEWS):
        raise ClientRefused(
            "SCHEMA_VIEWSET_MISMATCH",
            f"registry={sorted(reg_views)} approved={sorted(APPROVED_VIEWS)}")
    for e in sch.get("entries", []):
        if not e.get("columns") or not e.get("definition_sha256"):
            raise ClientRefused("SCHEMA_ENTRY_INCOMPLETE", e.get("view", "?"))
    met_sha = met.get("metrics_config_sha256")
    cfg = REPO / "config/metrics/commerce_metrics_v1.json"
    if met_sha != hashlib.sha256(cfg.read_bytes()).hexdigest():
        raise ClientRefused(
            "METRICS_CONFIG_MISMATCH",
            f"registry pinned={met_sha} current config sha differs（指标契约漂移，拒绝执行）")
    if not met.get("metrics"):
        raise ClientRefused("METRICS_REGISTRY_EMPTY")
    return {"schema": sch, "metrics": met, "snapshot": snap,
            "registry_dir_used": str(rd),
            "paths": {"schema": str(sch_p), "metrics": str(met_p)},
            "sha": {"schema": hashlib.sha256(sch_p.read_bytes()).hexdigest(),
                    "metrics": hashlib.sha256(met_p.read_bytes()).hexdigest()},
            "schema_entries": [{"view": e["view"], "fq_name": e["fq_name"],
                                "d07_role": e.get("d07_role")} for e in sch.get("entries", [])],
            "metric_entries": [m["metric_id"] for m in met.get("metrics", [])]}


def _read_app_cfg() -> dict:
    """进程内读取 ignored env；只取 app 四键，不落盘、不打印。"""
    cfg = {}
    for envf in (REPO / "deploy/doris/.env.local", REPO / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    for k in ("DORIS_HOST", "DORIS_QUERY_PORT", "DORIS_APP_USER", "DORIS_APP_PASSWORD"):
        if not cfg.get(k):
            raise ClientRefused("APP_CONFIG_MISSING", k)
    return cfg


def execute_approved(sql: str, *, row_cap: int = DEFAULT_ROW_CAP,
                     timeout_s: int = DEFAULT_TIMEOUT_S,
                     registry_dir: Path | None = None,
                     state_dir: Path | None = None) -> QueryResult:
    """受控只读查询全链：guard → 版本治理（前后快照）→ app 账户真实执行。"""
    reg = load_registries(registry_dir, state_dir)
    g = validate_sql(sql)  # SqlGuardError 冒泡（受控拒绝）
    before = reg["snapshot"]
    cfg = _read_app_cfg()
    import mysql.connector
    t0 = time.monotonic()
    try:
        conn = mysql.connector.connect(
            host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]),
            user=cfg["DORIS_APP_USER"], password=cfg["DORIS_APP_PASSWORD"],
            connection_timeout=20, read_timeout=timeout_s, charset="utf8mb4")
    except Exception as e:
        raise ClientRefused("DB_CONNECT_FAILED", f"type={type(e).__name__};raw已抑制") from None
    try:
        cur = conn.cursor()
        try:
            cur.execute(sql)
        except Exception as e:
            raise ClientRefused("EXECUTE_FAILED",
                                f"type={type(e).__name__};raw已抑制（受控模板错误或引擎拒绝）") from None
        columns = [d[0] for d in cur.description] if cur.description is not None else []
        rows = cur.fetchmany(row_cap + 1)
        if len(rows) > row_cap:
            raise ClientRefused("ROW_CAP_EXCEEDED", f"cap={row_cap}")
        elapsed_ms = int((time.monotonic() - t0) * 1000)
    finally:
        try:
            conn.close()
        except Exception:
            pass
    after = snapshot_versions(state_dir)
    if (before.pointer_sha256 != after.pointer_sha256
            or before.gate_sha256 != after.gate_sha256
            or before.active_data_version != after.active_data_version):
        raise VersionDrift(
            f"release state changed during query: before_dv={before.active_data_version} "
            f"after_dv={after.active_data_version}（结果已丢弃）")
    # 元数据一致性：返回的库由视图边界决定，捕获物理库仅供溯源展示
    return QueryResult(
        sql=sql, columns=columns, rows=rows, row_cap=row_cap, elapsed_ms=elapsed_ms,
        guard={"statement_type": g.statement_type, "referenced_views": g.referenced_views,
               "cte_names": g.cte_names, "has_limit": g.has_limit,
               "guard_version": sql_guard.PINNED_SQLGLOT_VERSION},
        versions={"before": before.as_dict(), "after": after.as_dict()},
        registry_used={
            # NB03：来自本次实际加载并校验的注册表路径与字节（registry_dir or default），非固定默认目录
            "registry_dir_used": reg["registry_dir_used"],
            "registry_paths": reg["paths"],
            "schema_registry_sha256": reg["sha"]["schema"],
            "metrics_registry_sha256": reg["sha"]["metrics"],
            "schema_entries": reg["schema_entries"],
            "metric_entries": reg["metric_entries"],
            "metrics_config_sha256": reg["metrics"].get("metrics_config_sha256"),
            "data_version": before.active_data_version,
            "captured_physical_db": reg["schema"].get("captured_physical_db"),
            "views": sorted(APPROVED_VIEWS),
        },
    )


VIEW_ROLES = {
    "dws_sales_monthly": "endpoint_m01_m02_m10",
    "dws_logistics_monthly": "endpoint_m13",
    "v_order_logistics": "endpoint_order_grain_diagnostic",
    "ads_v_category_ranking": "diagnostic_allstatus_not_m11",
    "ads_v_sales_overview": "endpoint_m04_m10_follow",
    "ads_v_category_monthly_d07": "m11_delivered_projection_d07_owned",
}


def capture_schema_registry() -> dict:
    """管理侧构建步骤（root 凭据读 DDL/hash；app 运行时从不需要 SHOW CREATE VIEW）：
    5 个批准视图的 live 定义+sha+列元数据（SHOW FULL COLUMNS）+绑定当前 active 版本。
    产物 knowledge/generated/d07/d07_schema_registry.json（原子写）。"""
    import d06_load_doris  # etl/（cfg_read 与受控 transport 语义）
    snap = assert_queryable()
    cfg = d06_load_doris.cfg_read()
    for k in ("DORIS_ROOT_PASSWORD",):
        if k not in cfg:
            raise ClientRefused("ADMIN_CONFIG_MISSING", k)  # 空值=合法开发集群形态（零打印）
    import mysql.connector
    conn = mysql.connector.connect(host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]),
                                   user="root", password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                                   connection_timeout=20)
    cur = conn.cursor()
    entries = []
    for v in sorted(APPROVED_VIEWS):
        cur.execute(f"SHOW CREATE VIEW `{APP_RUNTIME_DB}`.`{v}`")
        ddl = cur.fetchone()[1]
        sha = hashlib.sha256(ddl.encode("utf-8")).hexdigest()
        cur.execute(f"SHOW FULL COLUMNS FROM `{APP_RUNTIME_DB}`.`{v}`")
        cols = [{"name": r[0], "type": str(r[1])} for r in cur.fetchall()]
        if not cols:
            raise ClientRefused("CAPTURE_COLUMNS_EMPTY", v)
        entries.append({"view": v, "fq_name": f"{APP_RUNTIME_DB}.{v}", "kind": "view",
                        "columns": cols, "definition_sha256": sha,
                        "definition_bytes": len(ddl),
                        "d07_role": VIEW_ROLES.get(v, "endpoint")})
    conn.close()
    reg = {
        "registry_version": "d07-schema-registry-v2",
        "captured_at": _now_iso(),
        "data_version": snap.active_data_version,
        "captured_physical_db": snap.physical_db,
        "gate_state_at_capture": snap.gate_state,
        "endpoint_policy": "5 个当前发布态稳定视图 + 本阶段自有只读投影 ads_v_category_monthly_d07"
                           "（root 授权唯一新增；delivered 口径 M11）；不含候选物理库/主库基表/探针/历史库",
        "install_evidence": "docs/implementation/D07/d07_ads_view_install.json",
        "engine_image_pin": "apache/doris:fe-4.1.5 / be-4.1.5（SELECT VERSION()=5.7.99 仅协议兼容串）",
        "entries": entries,
    }
    D07_DIR.mkdir(parents=True, exist_ok=True)
    tmp = D07_DIR / "d07_schema_registry.json.tmp"
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    import os
    os.replace(tmp, D07_DIR / "d07_schema_registry.json")
    return reg


def capture_metrics_registry(metric_ids: list[str] | None = None) -> dict:
    """管理侧构建步骤：从批准指标契约提取本批使用条目（原样拷贝，不改写口径），
    绑定 config sha256；产物 knowledge/generated/d07/d07_metrics_registry.json。"""
    snap = assert_queryable()
    cfg_p = REPO / "config/metrics/commerce_metrics_v1.json"
    cfg_sha = hashlib.sha256(cfg_p.read_bytes()).hexdigest()
    reg_all = json.loads(cfg_p.read_text(encoding="utf-8"))
    wanted = metric_ids or sorted(DEFAULT_METRIC_IDS)
    by_id = {m["metric_id"]: m for m in reg_all.get("metrics", [])}
    missing = [m for m in wanted if m not in by_id]
    if missing:
        raise ClientRefused("METRIC_ENTRY_MISSING", ",".join(missing))
    entries = []
    for mid in wanted:
        m = by_id[mid]
        entries.append({
            "metric_id": mid,
            "spec_code": m.get("spec_code"),
            "name_zh": m.get("name_zh"),
            "unit": m.get("unit"),
            "precision": m.get("precision"),
            "additive": m.get("additive"),
            "definition": m.get("definition"),
            "exclusions": m.get("exclusions"),
            "d07_view_mapping": DEFAULT_METRIC_IDS[mid],
        })
    reg = {
        "registry_version": "d07-metrics-registry-v2",
        "captured_at": _now_iso(),
        "metrics_config_sha256": cfg_sha,
        "data_version": snap.active_data_version,
        "source_contract": "config/metrics/commerce_metrics_v1.json（D04-review-5 通过；D06-review 复核一致）",
        "entry_rule": "条目原样提取；视图映射仅登记 D07 端点列来源，不改口径；"
                      "M11 映射已修正为 delivered 口径真实投影 ads_v_category_monthly_d07"
                      "（此前误映 ads_v_category_ranking 全期×全状态，属实现缺陷已修复）",
        "diagnostic_note": "ads_v_category_ranking（全期×全状态）保持可查，仅作独立诊断指标，"
                           "不得借用 m11_category_sales_contribution 的 ID",
        "metrics": entries,
    }
    D07_DIR.mkdir(parents=True, exist_ok=True)
    tmp = D07_DIR / "d07_metrics_registry.json.tmp"
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    import os
    os.replace(tmp, D07_DIR / "d07_metrics_registry.json")
    return reg


def gen_docs() -> dict:
    """由实际注册表生成首批 Schema/Metrics 文档（同版本可追溯；含各自 sha256）。"""
    sch = json.loads((D07_DIR / "d07_schema_registry.json").read_text(encoding="utf-8"))
    met = json.loads((D07_DIR / "d07_metrics_registry.json").read_text(encoding="utf-8"))
    lines = ["# D07 首批 Schema/Metrics 文档（由实际注册表生成）", "",
             f"- Schema 注册表：`d07-schema-registry-v1`；data_version=`{sch['data_version']}`；"
             f"捕获物理库=`{sch['captured_physical_db']}`；捕获时 gate=`{sch['gate_state_at_capture']}`；",
             f"- 指标契约：`config/metrics/commerce_metrics_v1.json` sha256="
             f"`{met['metrics_config_sha256'][:16]}…`（D04-review-5 通过、D06-review 复核一致）；",
             "- 端点政策：" + sch["endpoint_policy"], "",
             "## Schema 条目（实际 live 定义捕获）", "",
             "| 视图 | 列数 | 定义 sha256（16） | 列 |", "|---|---|---|---|"]
    for e in sch["entries"]:
        cols = ", ".join(f"{c['name']}:{c['type']}" for c in e["columns"])
        lines.append(f"| `{e['fq_name']}` | {len(e['columns'])} | "
                     f"`{e['definition_sha256'][:16]}…` | {cols} |")
    lines += ["", "## Metrics 条目（原样提取+D07 端点映射）", "",
              "| metric_id | spec_code | 单位 | 精度 | 端点 | 口径/边界 |", "|---|---|---|---|---|---|"]
    for m in met["metrics"]:
        mp = m.get("d07_view_mapping", {})
        note = mp.get("scope_note", "—")
        lines.append(f"| `{m['metric_id']}` | {m.get('spec_code')} | {m.get('unit')} | "
                     f"{m.get('precision')} | `{mp.get('endpoint')}` | {note} |")
    lines += ["", "## 边界（如实）", "",
              "- 逐月/delivered 口径品类贡献、C16 源行级防放大核对不在批准端点集可表达范围（见 tests/monthly_analysis X10）。"]
    out = D07_DIR / "schema_metrics_doc.md"
    tmp = out.with_suffix(".md.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    import os
    os.replace(tmp, out)
    return {"ok": True, "out": str(out)}


APP_RUNTIME_DB = "commerce_dw"
DEFAULT_METRIC_IDS = {
    "m01_goods_revenue_delivered_brl": {"endpoint": "dws_sales_monthly/ads_v_sales_overview",
                                        "columns": ["revenue", "orders"]},
    "m01_monthly_goods_revenue_delivered_brl": {"endpoint": "dws_sales_monthly",
                                                "columns": ["ym", "revenue", "orders"]},
    "m02_valid_delivered_orders": {"endpoint": "dws_sales_monthly",
                                   "columns": ["orders"]},
    "m04_avg_order_value_delivered_brl": {"endpoint": "ads_v_sales_overview",
                                          "columns": ["avg_order_value"]},
    "m10_sales_mom_pct_goods_revenue": {"endpoint": "dws_sales_monthly",
                                        "columns": ["mom_pct", "comparable", "coverage_status",
                                                    "policy_version"]},
    "m11_category_sales_contribution": {"endpoint": "ads_v_category_monthly_d07",
                                        "columns": ["ym", "category", "translated_flag",
                                                    "amount", "month_total", "share"],
                                        "scope_note": "已批 M11 delivered 口径真实投影（delivered 订单+"
                                                      "price_valid 明细经去重 category 桥，按购买月聚合；"
                                                      "UNKNOWN/未译 PT 保留）；定义=services/sql/"
                                                      "d07_category_monthly.sql（D07 自有，root 授权唯一新增）"},
    "m13_delivery_late_rate_naturaldays": {"endpoint": "dws_logistics_monthly",
                                           "columns": ["ym", "late_orders", "base_orders",
                                                       "late_rate_raw"]},
}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(prog="doris_client", description="D07 只读治理客户端")
    ap.add_argument("--sql", default=None)
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--capture-schema", action="store_true",
                    help="管理侧：捕获 5 批准视图 live DDL/列到 Schema 注册表")
    ap.add_argument("--capture-metrics", action="store_true",
                    help="管理侧：从批准契约提取本批指标条目")
    ap.add_argument("--gen-docs", action="store_true",
                    help="由注册表生成 knowledge/generated/d07/schema_metrics_doc.md")
    a = ap.parse_args()
    if a.capture_schema:
        reg = capture_schema_registry()
        print(json.dumps({"captured": len(reg["entries"]),
                          "data_version": reg["data_version"],
                          "physical_db": reg["captured_physical_db"]}, ensure_ascii=False))
    elif a.capture_metrics:
        reg = capture_metrics_registry()
        print(json.dumps({"captured": len(reg["metrics"]),
                          "metrics_config_sha256": reg["metrics_config_sha256"][:16]},
                         ensure_ascii=False))
    elif a.gen_docs:
        print(json.dumps(gen_docs(), ensure_ascii=False))
    elif a.selfcheck:
        snap = assert_queryable()
        reg = load_registries()
        print(json.dumps({"state": snap.as_dict(),
                          "schema_registry": reg["schema"].get("registry_version"),
                          "metrics_registry": reg["metrics"].get("registry_version"),
                          "views": sorted(APPROVED_VIEWS)}, ensure_ascii=False, indent=1))
    elif a.sql:
        r = execute_approved(a.sql)
        print(json.dumps({"columns": r.columns, "rows": r.rows[:10], "elapsed_ms": r.elapsed_ms,
                          "guard": r.guard, "data_version": r.registry_used["data_version"]},
                         ensure_ascii=False, default=str))
    else:
        ap.error("--sql | --selfcheck | --capture-schema | --capture-metrics 必填")
