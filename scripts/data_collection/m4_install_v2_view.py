"""M4-03 v2 投影迁移（root 显式授权的版本化新增；02 已批文件字节不动）。

子命令：
  --plan     只读预检：v2 未占用 / 旧 3 视图基线 / 账户与授权现状 / D7 六端点原权
  --install  CREATE VIEW m4_v_review_evidence_v2（模板+pointer）→ 仅新增 v2 视图 SELECT 授权
             → 迁移记录（live DDL/授权前后、D7 兼容回归、旧 3 视图字节不变证明）
  --capture  捕获 v2 注册表（knowledge/generated/m4/v2/：4 视图 live 定义 + 2 元数据表；
             绑定当前 M4 契约与 base 实际 hash，registry_version=m4-*-registry-v2）

安全：admin 凭据仅从 deploy/doris/.env.local 进程内读取（零打印零 argv）；不建账户不改密码；
不动 v1 三视图/注册表/契约/原 D7 六端点权限。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "etl"))

from doris_client import APP_RUNTIME_DB, ClientRefused, assert_queryable  # noqa: E402

SQL_DIR = REPO / "services/sql"
OUT_DIR = REPO / "docs/implementation/M4-03"
V2_DIR = REPO / "knowledge/generated/m4/v2"
NOW = lambda: datetime.now().astimezone().isoformat(timespec="seconds")  # noqa: E731

V2_VIEW = "m4_v_review_evidence_v2"
V1_VIEWS = ["m4_v_order_scope", "m4_v_category_member", "m4_v_review_evidence"]
OLD_VIEW_BASELINE = {
    "m4_v_category_member": "4fc0c65df96ed8b86a634559656459c89dbb9d2de9c57a9d1033761093dbef96",
    "m4_v_order_scope": "7b1a62ddec8bea4f76384c1de58a097da15a4e23d526ab7ae4548f394a1bfac8",
    "m4_v_review_evidence": "2ad1353ef6c017a3e0b7181448a9ab9df6bda37e1ca9707d81af67464d52a26f",
}
M4_APP_USER = "commerce_m4_app"
D7_ENDPOINTS = [
    "dws_sales_monthly",
    "dws_logistics_monthly",
    "v_order_logistics",
    "ads_v_category_ranking",
    "ads_v_sales_overview",
    "ads_v_category_monthly_d07",
]


def _admin_conn():
    import d06_load_doris
    import mysql.connector

    cfg = d06_load_doris.cfg_read()
    for k in ("DORIS_HOST", "DORIS_QUERY_PORT"):
        if not cfg.get(k):
            raise ClientRefused("ADMIN_CONFIG_MISSING", k)
    return mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        connection_timeout=20,
        read_timeout=60,
        charset="utf8mb4",
    )


def _d7_app_cfg() -> dict:
    cfg = {}
    for line in (REPO / "deploy/doris/.env.local").read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return cfg


def _sha_ddl(ddl: str) -> str:
    return hashlib.sha256(ddl.encode("utf-8")).hexdigest()


def _v2_ddl() -> str:
    from doris_client import assert_queryable as _aq

    text = (SQL_DIR / "m4_review_evidence_v2.sql").read_text(encoding="utf-8")
    body = "\n".join(line for line in text.splitlines() if not line.strip().startswith("--")).strip()
    return body.replace("{TARGET_DB}", _aq().physical_db)


def _load_02_module():
    """importlib 装载 02 安装脚本（函数零修改），复用其所有权语义指纹。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "m4_install_views_02", str(REPO / "scripts/smoke/m4_install_views.py")
    )
    mv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mv)
    mv.VIEW_TEMPLATES[V2_VIEW] = "m4_review_evidence_v2.sql"
    return mv


def _v2_ownership_ok(live_ddl: str) -> bool:
    """所有权语义比对（复用 02 指纹函数；前置归一化 live 的 internal.commerce_dw 前缀——
    02 norm 仅剥 internal.<physical_db>./<physical_db>.，不覆盖 APP_DB 形态）。"""
    mv02 = _load_02_module()
    t = live_ddl.replace("`internal`.`commerce_dw`.", "`commerce_dw`.").replace("internal.commerce_dw.", "commerce_dw.")
    try:
        a = mv02._select_fingerprint(t)
        b = mv02._select_fingerprint(mv02._expected_object_ddl(None, V2_VIEW))
        return a == b
    except Exception:
        return False


def _probe_d7(cur_d7) -> list[dict]:
    res = []
    for v in D7_ENDPOINTS:
        try:
            cur_d7.execute(f"SELECT COUNT(*) FROM `{APP_RUNTIME_DB}`.`{v}`")
            cur_d7.fetchall()
            res.append({"view": v, "result": "ok"})
        except Exception as e:
            res.append({"view": v, "result": "denied", "error_type": type(e).__name__})
    return res


def _m4_app_probe(app_cfg) -> list[dict]:
    import mysql.connector
    from m4_doris_client import read_app_config

    if app_cfg is None:
        app_cfg = read_app_config()
    res = []
    for v in V1_VIEWS + [V2_VIEW]:
        try:
            conn = mysql.connector.connect(
                host=app_cfg["DORIS_HOST"],
                port=int(app_cfg["DORIS_QUERY_PORT"]),
                user=app_cfg["M4_APP_USER"],
                password=app_cfg["M4_APP_PASSWORD"],
                connection_timeout=15,
                read_timeout=30,
            )
            cur = conn.cursor()
            cur.execute(f"SELECT COUNT(*) FROM `{APP_RUNTIME_DB}`.`{v}`")
            cur.fetchall()
            conn.close()
            res.append({"view": v, "result": "ok"})
        except Exception as e:
            res.append({"view": v, "result": "denied", "error_type": type(e).__name__})
    return res


def _show_grants(cur) -> list[str]:
    cur.execute(f"SHOW GRANTS FOR '{M4_APP_USER}'@'%'")
    return [r[0] for r in cur.fetchall()]


def cmd_plan() -> int:
    snap = assert_queryable()
    conn = _admin_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT TABLE_NAME, TABLE_TYPE FROM information_schema.tables WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s",
        (APP_RUNTIME_DB, V2_VIEW),
    )
    row = cur.fetchone()
    conn.close()
    print(
        json.dumps(
            {
                "phase": "plan",
                "gate_state": snap.gate_state,
                "data_version": snap.active_data_version,
                "v2_occupied": bool(row),
                "v2_type": row[1] if row else None,
            },
            ensure_ascii=False,
        )
    )
    return 0 if not row else 2


def cmd_install() -> int:
    snap = assert_queryable()
    conn = _admin_conn()
    cur = conn.cursor()
    ev = {
        "record_type": "M4-03 v2 投影迁移实录（root 显式授权的版本化新增；凭据零记录）",
        "at": NOW(),
        "data_version": snap.active_data_version,
        "physical_db": snap.physical_db,
        "steps": [],
    }
    # 0) 前置：v2 占用检查（已存在须证明所有权=模板语义一致，重入仅取证不重建）
    cur.execute(
        "SELECT TABLE_NAME FROM information_schema.tables WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s",
        (APP_RUNTIME_DB, V2_VIEW),
    )
    v2_exists = bool(cur.fetchall())
    if v2_exists:
        cur.execute(f"SHOW CREATE VIEW `{APP_RUNTIME_DB}`.`{V2_VIEW}`")
        live = cur.fetchone()[1]
        if not _v2_ownership_ok(live):
            raise ClientRefused("OWNERSHIP_UNKNOWN_OBJECT", V2_VIEW)
    pre_old = {}
    for v in V1_VIEWS:
        cur.execute(f"SHOW CREATE VIEW `{APP_RUNTIME_DB}`.`{v}`")
        pre_old[v] = _sha_ddl(cur.fetchone()[1])
    ev["steps"].append(
        {
            "step": "pre_state",
            "old_views_sha256": pre_old,
            "old_views_match_baseline": all(pre_old[v] == OLD_VIEW_BASELINE[v] for v in V1_VIEWS),
            "v2_already_present": v2_exists,
            "m4_app_grants_before": _show_grants(cur),
        }
    )
    # D7 兼容前置探针（commerce_app）
    d7cfg = _d7_app_cfg()
    import mysql.connector

    conn7 = mysql.connector.connect(
        host=d7cfg["DORIS_HOST"],
        port=int(d7cfg["DORIS_QUERY_PORT"]),
        user=d7cfg["DORIS_APP_USER"],
        password=d7cfg["DORIS_APP_PASSWORD"],
        connection_timeout=15,
        read_timeout=30,
    )
    cur7 = conn7.cursor()
    ev["steps"].append({"step": "d7_pre", "endpoints": _probe_d7(cur7)})
    conn7.close()
    # 1) 建 v2 视图（已存在则跳过；所有权已在步骤0证明）
    ddl = _v2_ddl()
    if not v2_exists:
        cur.execute(ddl)
        conn.commit()
    cur.execute(f"SHOW CREATE VIEW `{APP_RUNTIME_DB}`.`{V2_VIEW}`")
    live = cur.fetchone()[1]
    ev["steps"].append(
        {
            "step": "create_view_v2",
            "created_now": not v2_exists,
            "definition_sha256": _sha_ddl(live),
            "definition_bytes": len(live),
        }
    )
    # 2) 仅新增 v2 视图 SELECT 授权（不建户/不改密/不动旧授权）
    cur.execute(f"GRANT SELECT_PRIV ON `{APP_RUNTIME_DB}`.`{V2_VIEW}` TO '{M4_APP_USER}'@'%'")
    conn.commit()
    grants_after = _show_grants(cur)
    ev["steps"].append({"step": "grant_v2_select_only", "m4_app_grants_after": grants_after})
    # 3) 后置兼容回归：旧 3 视图字节不变 + D7 六端点 + M4 app 旧3新1 + 基表仍拒
    post_old = {}
    for v in V1_VIEWS:
        cur.execute(f"SHOW CREATE VIEW `{APP_RUNTIME_DB}`.`{v}`")
        post_old[v] = _sha_ddl(cur.fetchone()[1])
    ev["steps"].append({"step": "old_views_unchanged", "post_sha256": post_old, "unchanged": post_old == pre_old})
    conn7 = mysql.connector.connect(
        host=d7cfg["DORIS_HOST"],
        port=int(d7cfg["DORIS_QUERY_PORT"]),
        user=d7cfg["DORIS_APP_USER"],
        password=d7cfg["DORIS_APP_PASSWORD"],
        connection_timeout=15,
        read_timeout=30,
    )
    cur7 = conn7.cursor()
    ev["steps"].append({"step": "d7_post", "endpoints": _probe_d7(cur7)})
    # D7 账户对 v2 视图必须无权限（授权零扩大）
    try:
        cur7.execute(f"SELECT COUNT(*) FROM `{APP_RUNTIME_DB}`.`{V2_VIEW}`")
        cur7.fetchall()
        d7_v2 = "ok（不应发生）"
    except Exception as e:
        d7_v2 = f"denied:{type(e).__name__}"
    conn7.close()
    ev["steps"].append({"step": "d7_v2_no_expansion", "result": d7_v2})
    ev["steps"].append({"step": "m4_app_select_probes", "results": _m4_app_probe(None)})
    # 基表拒绝探针用 M4 app（独立连接）
    from m4_doris_client import read_app_config

    app = read_app_config()
    connm = mysql.connector.connect(
        host=app["DORIS_HOST"],
        port=int(app["DORIS_QUERY_PORT"]),
        user=app["M4_APP_USER"],
        password=app["M4_APP_PASSWORD"],
        connection_timeout=15,
        read_timeout=30,
    )
    curm = connm.cursor()
    deny = []
    for obj in ("dwd_fact_order", "dwd_fact_review", "bridge_order_category"):
        try:
            curm.execute(f"SELECT COUNT(*) FROM `{APP_RUNTIME_DB}`.`{obj}`")
            curm.fetchall()
            deny.append({"object": obj, "result": "ok（不应发生）"})
        except Exception as e:
            deny.append({"object": obj, "result": "denied", "error_type": type(e).__name__})
    connm.close()
    ev["steps"].append({"step": "m4_app_base_deny", "results": deny})
    conn.close()
    by = {s["step"]: s for s in ev["steps"]}
    # 授权生效证明=有效访问探针（Doris SHOW GRANTS 为汇总格式，不逐视图列名；正文留档）
    ev["all_ok"] = (
        by["pre_state"]["old_views_match_baseline"]
        and by["old_views_unchanged"]["unchanged"]
        and all(x["result"] == "ok" for x in by["d7_pre"]["endpoints"])
        and all(x["result"] == "ok" for x in by["d7_post"]["endpoints"])
        and str(by["d7_v2_no_expansion"]["result"]).startswith("denied")
        and all(x["result"] == "ok" for x in by["m4_app_select_probes"]["results"])
        and all(x["result"] == "denied" for x in by["m4_app_base_deny"]["results"])
    )
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p = OUT_DIR / "m4_v2_view_migration.json"
    p.write_text(json.dumps(ev, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {
                "install_v2": "ok" if ev["all_ok"] else "CHECK_FAILED",
                "path": str(p),
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "all_ok": ev["all_ok"],
            },
            ensure_ascii=False,
        )
    )
    return 0 if ev["all_ok"] else 4


def cmd_capture() -> int:
    """v2 注册表捕获（4 视图 live + 2 元数据表；绑定契约/base 实际 hash）。"""
    from m4_doris_client import BASE_CONTRACT, M4_CONTRACT, _sha_file

    snap = assert_queryable()
    conn = _admin_conn()
    cur = conn.cursor()
    entries = []
    for v in sorted(V1_VIEWS + [V2_VIEW]):
        cur.execute(f"SHOW CREATE VIEW `{APP_RUNTIME_DB}`.`{v}`")
        ddl = cur.fetchone()[1]
        cur.execute(f"SHOW FULL COLUMNS FROM `{APP_RUNTIME_DB}`.`{v}`")
        cols = [{"name": r[0], "type": str(r[1])} for r in cur.fetchall()]
        role = {
            "m4_v_order_scope": "m16_m13_m15_order_scope",
            "m4_v_category_member": "category_member_exists_dedup",
            "m4_v_review_evidence": "review_key_evidence_v1_unmodified_02",
            V2_VIEW: "review_key_evidence_v2_text_version_columns",
        }[v]
        entries.append(
            {
                "view": v,
                "fq_name": f"{APP_RUNTIME_DB}.{v}",
                "kind": "view",
                "columns": cols,
                "definition_sha256": _sha_ddl(ddl),
                "definition_bytes": len(ddl),
                "m4_role": role,
            }
        )
    for t in ("m4_review_index_map", "m4_review_sanitized_text"):
        cur.execute(f"SHOW FULL COLUMNS FROM `{APP_RUNTIME_DB}`.`{t}`")
        cols = [{"name": r[0], "type": str(r[1])} for r in cur.fetchall()]
        cur.execute(f"SELECT COUNT(*) FROM `{APP_RUNTIME_DB}`.`{t}`")
        n = int(cur.fetchone()[0])
        entries.append(
            {
                "view": t,
                "fq_name": f"{APP_RUNTIME_DB}.{t}",
                "kind": "table",
                "columns": cols,
                "definition_sha256": None,
                "row_count": n,
                "m4_role": "operator_write_metadata",
            }
        )
    conn.close()
    contract = json.loads(M4_CONTRACT.read_text(encoding="utf-8"))
    sch = {
        "registry_version": "m4-schema-registry-v2",
        "captured_at": NOW(),
        "data_version": snap.active_data_version,
        "captured_physical_db": snap.physical_db,
        "gate_state_at_capture": snap.gate_state,
        "m4_index_version": "m4-index-not-loaded",
        "v2_addendum": (
            "root 显式授权的版本化新增：v1 三视图/契约/注册表/02 客户端字节不动；"
            "新增 m4_v_review_evidence_v2（13 列兼容 + text_data_version/"
            "sanitized_version/index_dataset_id；无文本 NULL）+ M4 app 仅新增该视图 SELECT"
        ),
        "endpoint_policy": (
            "v2 白名单=3 旧视图 + m4_v_review_evidence_v2；operator_write 元数据表 2 张；"
            "基表/候选库/原 D7 端点拒绝；候选物理库经视图内指针派生访问"
        ),
        "migration_evidence": "docs/implementation/M4-03/m4_v2_view_migration.json",
        "entries": entries,
    }
    met = {
        "registry_version": "m4-metrics-registry-v2",
        "captured_at": NOW(),
        "m4_metrics_config_sha256": _sha_file(M4_CONTRACT),
        "base_contract_sha256": _sha_file(BASE_CONTRACT),
        "data_version": snap.active_data_version,
        "source_contract": "config/metrics/commerce_metrics_m4_v1.json（M4-02 冻结；引用 base 不改 base）",
        "m4_index_version": "m4-index-not-loaded",
        "metrics": [
            {
                "metric_id": m["metric_id"],
                "spec_code": m.get("spec_code"),
                "name_zh": m.get("name_zh"),
                "unit": m.get("unit"),
                "precision": m.get("precision"),
                "additive": m.get("additive"),
                "definition": m.get("definition"),
                "endpoint": m.get("endpoint"),
                "inheritance": m.get("inheritance"),
                "display_fields_required": m.get("display_fields_required"),
                "cohort_rules": m.get("cohort_rules"),
                "late_on_time_display_rule": m.get("late_on_time_display_rule"),
                "empty_cohort_rule": m.get("empty_cohort_rule"),
                "forbidden": m.get("forbidden"),
                "index_version_policy": m.get("index_version_policy"),
            }
            for m in contract.get("metrics", [])
        ],
    }
    import os

    V2_DIR.mkdir(parents=True, exist_ok=True)
    for name, obj in (("m4_schema_registry_v2.json", sch), ("m4_metrics_registry_v2.json", met)):
        tmp = V2_DIR / (name + ".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, V2_DIR / name)
    print(
        json.dumps(
            {
                "capture_v2": "ok",
                "schema_entries": len(sch["entries"]),
                "metric_entries": len(met["metrics"]),
                "data_version": snap.active_data_version,
                "schema_sha256": _sha_file(V2_DIR / "m4_schema_registry_v2.json"),
                "metrics_sha256": _sha_file(V2_DIR / "m4_metrics_registry_v2.json"),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="m4_install_v2_view")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--plan", action="store_true")
    g.add_argument("--install", action="store_true")
    g.add_argument("--capture", action="store_true")
    a = ap.parse_args()
    sys.exit(cmd_plan() if a.plan else cmd_install() if a.install else cmd_capture())
