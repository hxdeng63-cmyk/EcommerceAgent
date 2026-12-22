"""M4-02 独立只读应用客户端（不读 root/ETL 凭据；不复用 D7 账户）。

与 services/doris_client.py 的关系：
- 复用（import，不猴补全局）：ClientRefused/VersionDrift/VersionSnapshot/assert_queryable/
  snapshot_versions（D6 发布状态语义与 D7 完全一致）与 sql_guard.validate_sql
  （本客户端以 allowed_views=M4 白名单调用，见 NB-05 术语：序列化/守卫层仍为敏感键黑名单，
  正向白名单在调用方）。
- 独立：M4 Schema/指标注册表（knowledge/generated/m4/）+ M4 契约
  （config/metrics/commerce_metrics_m4_v1.json，引用 base sha）；app 凭据从 repo 外
  本机私有 ACL 配置读取（路径常量见下），admin 凭据永不进入本客户端。

治理：guard → 注册表装载校验（对象/字段/版本/契约/basehash）→ 查询前后发布状态快照
（漂移即丢弃结果）→ M4 app 账户执行 → 行数上限。m4 index_version 独立字段，
不假装纳入 D6 核心 DV。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "services"))

from doris_client import ClientRefused, VersionDrift, VersionSnapshot, assert_queryable, snapshot_versions  # noqa: E402,F401
from sql_guard import SqlGuardError, validate_sql  # noqa: E402,F401

M4_DIR = REPO / "knowledge/generated/m4"
M4_CONTRACT = REPO / "config/metrics/commerce_metrics_m4_v1.json"
BASE_CONTRACT = REPO / "config/metrics/commerce_metrics_v1.json"
SQL_DIR = REPO / "services/sql"
APP_DB = "commerce_dw"

M4_SCHEMA_REGISTRY = "m4_schema_registry.json"
M4_METRICS_REGISTRY = "m4_metrics_registry.json"

# M4 应用白名单（仅自有只读投影；基表/原 D7 端点/管理面一律拒绝）
M4_VIEWS = frozenset(
    {
        "m4_v_order_scope",
        "m4_v_category_member",
        "m4_v_review_evidence",
    }
)

# repo 外私有配置（路径非秘密；内容零打印）。可用环境变量覆盖（仅测试进程内）。
DEFAULT_APP_CONFIG_PATH = Path.home() / ".m4_secrets" / "m4_doris_m4app.local.env"
APP_CONFIG_PATH_ENV = "M4_APP_CONFIG_PATH"

DEFAULT_ROW_CAP = 2000
DEFAULT_TIMEOUT_S = 60

# 渲染参数严格白名单（NB-05：调用方逐字段正向校验）
_RE_CATEGORY = re.compile(r"^[a-z0-9_]{1,64}$")
_RE_STATE = re.compile(r"^[A-Z]{2}$")
_RE_YM = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_RE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RE_ORDER_KEY = re.compile(r"^[0-9a-f]{32}$")
_MAX_CATEGORIES = 8
_MAX_ORDER_KEYS = 200

# 渲染器输入键（映射到模板槽位；与槽位名解耦）
INPUT_KEYS = frozenset({"CATEGORY_LIST", "PURCHASE_YM", "STATE_LIST", "WINDOW_START", "WINDOW_END", "ORDER_KEYS"})


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_app_config() -> dict:
    """进程内读取 repo 外私有 ACL 配置（M4 app 四键）；不读 deploy/doris 管理凭据。零打印。"""
    path = Path(os.environ.get(APP_CONFIG_PATH_ENV) or DEFAULT_APP_CONFIG_PATH)
    if not path.exists():
        raise ClientRefused("M4_APP_CONFIG_MISSING", str(path))
    cfg = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    for k in ("DORIS_HOST", "DORIS_QUERY_PORT", "M4_APP_USER", "M4_APP_PASSWORD"):
        if not cfg.get(k):
            raise ClientRefused("M4_APP_CONFIG_INCOMPLETE", k)
    return cfg


def load_m4_registries(registry_dir: Path | None = None, state_dir: Path | None = None) -> dict:
    """装载 M4 Schema/指标注册表 + M4 契约，并校验与当前 active 版本一致（fail-closed）。"""
    rd = registry_dir or M4_DIR
    sch_p = rd / M4_SCHEMA_REGISTRY
    met_p = rd / M4_METRICS_REGISTRY
    for p in (sch_p, met_p):
        if not p.exists():
            raise ClientRefused("M4_REGISTRY_MISSING", str(p))
    try:
        sch = json.loads(sch_p.read_text(encoding="utf-8"))
        met = json.loads(met_p.read_text(encoding="utf-8"))
    except Exception as e:
        raise ClientRefused("M4_REGISTRY_CORRUPT", type(e).__name__) from None
    snap = assert_queryable(state_dir)
    if sch.get("data_version") != snap.active_data_version:
        raise ClientRefused(
            "M4_SCHEMA_VERSION_MISMATCH",
            f"registry={sch.get('data_version')} pointer={snap.active_data_version}"
            "（数据版本变化 → fail-closed，须重新生成 M4 映射）",
        )
    if sch.get("captured_physical_db") != snap.physical_db:
        raise ClientRefused(
            "M4_SCHEMA_DB_MISMATCH", f"registry captured={sch.get('captured_physical_db')} pointer={snap.physical_db}"
        )
    reg_views = {e["view"] for e in sch.get("entries", []) if e.get("kind") == "view"}
    if reg_views != set(M4_VIEWS):
        raise ClientRefused("M4_VIEWSET_MISMATCH", f"registry={sorted(reg_views)} whitelist={sorted(M4_VIEWS)}")
    for e in sch.get("entries", []):
        if e.get("kind") == "view" and (not e.get("columns") or not e.get("definition_sha256")):
            raise ClientRefused("M4_SCHEMA_ENTRY_INCOMPLETE", e.get("view", "?"))
        if not e.get("columns"):
            raise ClientRefused("M4_SCHEMA_ENTRY_INCOMPLETE", e.get("view", "?"))
    # M4 契约绑定
    cfg_sha = met.get("m4_metrics_config_sha256")
    if cfg_sha != _sha_file(M4_CONTRACT):
        raise ClientRefused(
            "M4_CONTRACT_MISMATCH",
            f"registry pinned={cfg_sha} current m4 contract sha differs（M4 口径漂移，拒绝执行）",
        )
    # base 契约不得漂移（D6/D7 绑定其 hash）
    base = met.get("base_contract_sha256")
    if base != _sha_file(BASE_CONTRACT):
        raise ClientRefused(
            "BASE_CONTRACT_MISMATCH",
            f"base pinned={base} current base sha differs（base commerce_metrics_v1.json 被改动，拒绝执行）",
        )
    if not met.get("metrics"):
        raise ClientRefused("M4_METRICS_REGISTRY_EMPTY")
    return {
        "schema": sch,
        "metrics": met,
        "snapshot": snap,
        "registry_dir_used": str(rd),
        "paths": {
            "schema": str(sch_p),
            "metrics": str(met_p),
            "m4_contract": str(M4_CONTRACT),
            "base_contract": str(BASE_CONTRACT),
        },
        "sha": {"schema": _sha_file(sch_p), "metrics": _sha_file(met_p), "m4_contract": cfg_sha, "base_contract": base},
        "m4_index_version": sch.get("m4_index_version"),
        "view_entries": [
            {"view": e["view"], "fq_name": e.get("fq_name"), "m4_role": e.get("m4_role")}
            for e in sch.get("entries", [])
            if e.get("kind") == "view"
        ],
        "metric_entries": [m["metric_id"] for m in met.get("metrics", [])],
    }


def render_template(name: str, params: dict | None = None) -> str:
    """渲染 services/sql/m4_*.sql 模板：槽位以严格白名单校验；未知槽位报错（不留空槽）。"""
    params = params or {}
    tpl_p = SQL_DIR / name
    if not tpl_p.exists():
        raise ClientRefused("TEMPLATE_MISSING", name)
    text = tpl_p.read_text(encoding="utf-8")
    # 先剥离注释行：注释可能提及槽位名（说明文字），且守卫解析只需纯 SQL
    text = "\n".join(line for line in text.splitlines() if not line.strip().startswith("--"))
    slots = set(re.findall(r"\{([A-Z_]+)\}", text))
    unknown = sorted(set(params) - INPUT_KEYS)
    if unknown:
        raise ClientRefused("TEMPLATE_PARAM_UNKNOWN", ",".join(unknown))
    filled = text
    if "CATEGORY_EXISTS_CLAUSE" in slots:
        cats = params.get("CATEGORY_LIST") or []
        if len(cats) > _MAX_CATEGORIES:
            raise ClientRefused("TOO_MANY_CATEGORIES", str(len(cats)))
        for c in cats:
            if not _RE_CATEGORY.match(c):
                raise ClientRefused("BAD_PARAM", f"category={c[:12]}…")
        if cats:
            inlist = ", ".join("'" + c + "'" for c in cats)
            filled = filled.replace(
                "{CATEGORY_EXISTS_CLAUSE}",
                f"  AND EXISTS (SELECT 1 FROM {APP_DB}.m4_v_category_member m "
                f"WHERE m.order_id = o.order_id AND m.category IN ({inlist}))",
            )
        else:
            filled = filled.replace("{CATEGORY_EXISTS_CLAUSE}", "")
    if "EXTRA_CLAUSE" in slots:
        clauses = []
        if params.get("PURCHASE_YM"):
            ym = params["PURCHASE_YM"]
            if not _RE_YM.match(ym):
                raise ClientRefused("BAD_PARAM", f"purchase_ym={ym[:12]}…")
            clauses.append(f"o.purchase_ym = '{ym}'")
        if params.get("STATE_LIST"):
            states = params["STATE_LIST"]
            if len(states) > 10:
                raise ClientRefused("TOO_MANY_STATES", str(len(states)))
            for s in states:
                if not _RE_STATE.match(s):
                    raise ClientRefused("BAD_PARAM", f"state={s[:12]}…")
            inlist = ", ".join("'" + s + "'" for s in states)
            clauses.append(f"o.customer_state IN ({inlist})")
        if params.get("WINDOW_START") or params.get("WINDOW_END"):
            start, end = params.get("WINDOW_START"), params.get("WINDOW_END")
            if start and not _RE_DATE.match(start):
                raise ClientRefused("BAD_PARAM", f"window_start={start[:12]}…")
            if end and not _RE_DATE.match(end):
                raise ClientRefused("BAD_PARAM", f"window_end={end[:12]}…")
            if start:
                clauses.append(f"o.purchase_ts >= '{start} 00:00:00'")
            if end:
                clauses.append(f"o.purchase_ts < '{end} 00:00:00'")
        filled = filled.replace("{EXTRA_CLAUSE}", ("  AND " + "\n  AND ".join(clauses)) if clauses else "")
    if "ORDER_KEYS" in slots:
        keys = params.get("ORDER_KEYS") or []
        if not keys or len(keys) > _MAX_ORDER_KEYS:
            raise ClientRefused("ORDER_KEYS_RANGE", str(len(keys)))
        for k in keys:
            if not _RE_ORDER_KEY.match(k):
                raise ClientRefused("BAD_PARAM", "order_id 非法形态")
        filled = filled.replace("{ORDER_KEYS}", ", ".join("'" + k + "'" for k in keys))
    remaining = re.findall(r"\{[A-Z_]+\}", filled)
    if remaining:
        raise ClientRefused("TEMPLATE_UNFILLED", ",".join(sorted(set(remaining))[:5]))
    return filled


def execute_m4(
    sql: str,
    *,
    row_cap: int = DEFAULT_ROW_CAP,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    registry_dir: Path | None = None,
    state_dir: Path | None = None,
) -> dict:
    """受控只读查询全链（M4）：guard(M4 白名单) → 注册表校验 → 前后发布快照 → M4 app 执行。"""
    reg = load_m4_registries(registry_dir, state_dir)
    g = validate_sql(sql, allowed_views=M4_VIEWS, app_db=APP_DB)
    before = reg["snapshot"]
    cfg = read_app_config()
    import mysql.connector

    t0 = time.monotonic()
    try:
        conn = mysql.connector.connect(
            host=cfg["DORIS_HOST"],
            port=int(cfg["DORIS_QUERY_PORT"]),
            user=cfg["M4_APP_USER"],
            password=cfg["M4_APP_PASSWORD"],
            connection_timeout=20,
            read_timeout=timeout_s,
            charset="utf8mb4",
        )
    except Exception as e:
        raise ClientRefused("DB_CONNECT_FAILED", f"type={type(e).__name__};raw已抑制") from None
    try:
        cur = conn.cursor()
        try:
            cur.execute(sql)
        except Exception as e:
            raise ClientRefused(
                "EXECUTE_FAILED", f"type={type(e).__name__};raw已抑制（受控模板错误或引擎拒绝）"
            ) from None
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
    if (
        before.pointer_sha256 != after.pointer_sha256
        or before.gate_sha256 != after.gate_sha256
        or before.active_data_version != after.active_data_version
    ):
        raise VersionDrift(
            f"release state changed during query: before_dv={before.active_data_version} "
            f"after_dv={after.active_data_version}（结果已丢弃）"
        )
    return {
        "sql": sql,
        "columns": columns,
        "rows": rows,
        "row_cap": row_cap,
        "elapsed_ms": elapsed_ms,
        "guard": {
            "statement_type": g.statement_type,
            "referenced_views": g.referenced_views,
            "cte_names": g.cte_names,
            "has_limit": g.has_limit,
        },
        "versions": {"before": before.as_dict(), "after": after.as_dict()},
        "registry_used": {
            "registry_dir_used": reg["registry_dir_used"],
            "schema_registry_sha256": reg["sha"]["schema"],
            "metrics_registry_sha256": reg["sha"]["metrics"],
            "m4_contract_sha256": reg["sha"]["m4_contract"],
            "base_contract_sha256": reg["sha"]["base_contract"],
            "view_entries": reg["view_entries"],
            "metric_entries": reg["metric_entries"],
            "data_version": before.active_data_version,
            "captured_physical_db": reg["schema"].get("captured_physical_db"),
            "m4_index_version": reg["m4_index_version"],
            "views": sorted(M4_VIEWS),
        },
    }


def run_template(name: str, params: dict | None = None, **kw) -> dict:
    return execute_m4(render_template(name, params), **kw)


def high_precision_rate(bad, rated, prec: int = 40):
    """M4 契约比率：客户端原始计数 Decimal 高精度除法；rated<=0 → None（empty_cohort_rule）。"""
    if not rated:
        return None
    from decimal import Decimal, localcontext

    with localcontext() as ctx:
        ctx.prec = prec
        return str(Decimal(int(bad)) / Decimal(int(rated)))


def avg_4dp(raw):
    """avg 便利列：4dp 字符串；None 透传。"""
    if raw is None:
        return None
    from decimal import ROUND_HALF_UP, Decimal

    return str(Decimal(str(raw)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
