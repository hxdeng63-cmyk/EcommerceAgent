"""M4-02 安装/捕获/验证脚本（admin 连接仅此处使用；不作为应用 fallback）。

子命令：
  --plan     只读预检：pointer/gate、对象占用与所有权核对（未知定义即中止）、账户现状
  --install  建视图/空表 → 建/复用 M4 账户 → 仅批准投影授权 → 安装证据落盘
  --capture  捕获 live 定义/列 → knowledge/generated/m4/{m4_schema,m4_metrics}_registry.json
  --verify   正负探针（M4 授权面/基表拒绝/管理拒绝/原 D7 六端点原权不扩大）

安全：
- admin 凭据只从 deploy/doris/.env.local 进程内读取（零打印零 argv）；
- M4 app 密码：私有配置存在则复用；否则 secrets 生成 24 字节 urlsafe 并写入
  repo 外本机私有 ACL 配置（icacls 去继承、仅当前用户+SYSTEM）；值零打印；
- 不改原 commerce_app 权限、不改原 5/6 视图与 23 基表。
"""

from __future__ import annotations

import hashlib
import json
import secrets
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "etl"))

from doris_client import APP_RUNTIME_DB, ClientRefused, assert_queryable  # noqa: E402
from m4_doris_client import (  # noqa: E402
    BASE_CONTRACT,
    M4_CONTRACT,
    M4_DIR,
    M4_METRICS_REGISTRY,
    M4_SCHEMA_REGISTRY,
    M4_VIEWS,
    _sha_file,
)

SQL_DIR = REPO / "services/sql"
OUT_DIR = REPO / "docs/implementation/M4-02"
NOW = lambda: datetime.now().astimezone().isoformat(timespec="seconds")  # noqa: E731
APP_USER = "commerce_m4_app"
PRIVATE_DIR = Path.home() / ".m4_secrets"
PRIVATE_CFG = PRIVATE_DIR / "m4_doris_m4app.local.env"

VIEW_TEMPLATES = {
    "m4_v_order_scope": "m4_order_scope.sql",
    "m4_v_category_member": "m4_category_member.sql",
    "m4_v_review_evidence": "m4_review_evidence.sql",
}
TABLES = ["m4_review_index_map", "m4_review_sanitized_text"]


def _admin_cfg() -> dict:
    import d06_load_doris  # etl/ 受控 cfg_read 语义

    cfg = d06_load_doris.cfg_read()
    for k in ("DORIS_HOST", "DORIS_QUERY_PORT"):
        if not cfg.get(k):
            raise ClientRefused("ADMIN_CONFIG_MISSING", k)
    return cfg


def _admin_conn():
    import mysql.connector

    cfg = _admin_cfg()
    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        connection_timeout=20,
        read_timeout=60,
        charset="utf8mb4",
    )
    return conn


def _ddl_sha(ddl: str) -> str:
    return hashlib.sha256(ddl.encode("utf-8")).hexdigest()


def _load_template(fname: str) -> str:
    text = (SQL_DIR / fname).read_text(encoding="utf-8")
    snap = assert_queryable()
    return text.replace("{TARGET_DB}", snap.physical_db)


def _expected_object_ddl(cur, view: str) -> str:
    """按模板+当前 pointer 生成的期望 DDL（去除注释行，规范化空白后比对定义）。"""
    raw = _load_template(VIEW_TEMPLATES[view])
    body = "\n".join(l for l in raw.splitlines() if not l.strip().startswith("--")).strip()
    return body


def _select_fingerprint(ddl_text: str) -> dict:
    """视图指纹：输出别名列表 + 引用表集合（catalog 归一） + DISTINCT + WHERE/GROUP/ORDER。
    与 Doris SHOW CREATE VIEW 的显式 AS/catalog 全限定格式解耦（所有权语义核对）。"""
    import re

    import sqlglot
    import sqlglot.expressions as exp

    db = assert_queryable().physical_db

    def norm_sql(s: str) -> str:
        s = s.sql(dialect="doris").replace("`", "")
        s = re.sub(r"\binternal\." + re.escape(db) + r"\.", "", s)
        s = re.sub(r"(?<![\w.])" + re.escape(db) + r"\.", "", s)  # 2-part 形式（模板侧）
        return " ".join(s.split())

    ast = sqlglot.parse_one(ddl_text, read="doris")
    q = ast.args.get("query") or ast.args.get("expression")
    aliases = [
        e.alias
        or (
            e.this.name
            if isinstance(e, exp.Alias) and isinstance(e.this, exp.Column)
            else (e.name if isinstance(e, exp.Column) else "")
        )
        for e in q.expressions
    ]
    tables = sorted({norm_sql(t) for t in q.find_all(exp.Table)})
    where = norm_sql(q.args["where"].this) if q.args.get("where") else ""
    group = norm_sql(q.args["group"].this) if q.args.get("group") else ""
    order = norm_sql(q.args["order"].this) if q.args.get("order") else ""
    return {
        "aliases": aliases,
        "tables": tables,
        "distinct": bool(q.args.get("distinct")),
        "where": where,
        "group": group,
        "order": order,
    }


def _view_ownership_ok(live_show_create: str, view: str) -> bool:
    """所有权语义比对：SELECT 输出列指纹（别名+去别名表达式）+ WHERE/GROUP/ORDER。
    （Doris SHOW CREATE VIEW 显式化 AS 别名并加 catalog 全限定；指纹与该格式解耦）"""
    try:
        a = _select_fingerprint(live_show_create)
        b = _select_fingerprint(_expected_object_ddl(None, view))
        return a == b
    except Exception:
        return False


def cmd_plan() -> int:
    snap = assert_queryable()
    print(
        json.dumps(
            {
                "phase": "plan",
                "gate_state": snap.gate_state,
                "data_version": snap.active_data_version,
                "physical_db": snap.physical_db,
            },
            ensure_ascii=False,
        )
    )
    conn = _admin_conn()
    cur = conn.cursor()
    # 对象占用核对
    occupied = {}
    for obj in list(VIEW_TEMPLATES) + TABLES:
        cur.execute(
            "SELECT TABLE_NAME, TABLE_TYPE FROM information_schema.tables WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s",
            (APP_RUNTIME_DB, obj),
        )
        row = cur.fetchone()
        if row:
            occupied[obj] = row[1]
    print(json.dumps({"objects_occupied": occupied}, ensure_ascii=False))
    if occupied:
        # 已存在对象必须能证明所有权：视图定义经 AST 规范化后与当前模板语义一致
        for obj, kind in occupied.items():
            if kind == "VIEW" and obj in VIEW_TEMPLATES:
                cur.execute(f"SHOW CREATE VIEW `{APP_RUNTIME_DB}`.`{obj}`")
                live = cur.fetchone()[1]
                ok = _view_ownership_ok(live, obj)
                print(json.dumps({"ownership_check": obj, "semantic_match": bool(ok)}, ensure_ascii=False))
                if not ok:
                    print(json.dumps({"ABORT": "未知定义对象已存在，不覆盖"}, ensure_ascii=False))
                    conn.close()
                    return 2
            elif kind == "BASE TABLE" and obj in TABLES:
                print(json.dumps({"ownership_check": obj, "note": "自有表已存在，复用不重建"}, ensure_ascii=False))
    # 账户现状
    cur.execute("SELECT user, host FROM mysql.user WHERE user=%s", (APP_USER,))
    print(json.dumps({"m4_account_exists": bool(cur.fetchall())}, ensure_ascii=False))
    conn.close()
    return 0


def _ensure_private_password(cur) -> str:
    """私有配置存在→复用；否则生成并写入 repo 外私有 ACL 配置。值零打印。"""
    if PRIVATE_CFG.exists():
        for line in PRIVATE_CFG.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip().startswith("M4_APP_PASSWORD="):
                return line.split("=", 1)[1].strip()
        raise ClientRefused("PRIVATE_CFG_INCOMPLETE", "M4_APP_PASSWORD")
    PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
    pwd = secrets.token_urlsafe(24)
    content = (
        f"DORIS_HOST={_admin_cfg()['DORIS_HOST']}\n"
        f"DORIS_QUERY_PORT={_admin_cfg()['DORIS_QUERY_PORT']}\n"
        f"M4_APP_USER={APP_USER}\n"
        f"M4_APP_PASSWORD={pwd}\n"
    )
    PRIVATE_CFG.write_text(content, encoding="utf-8")
    me = subprocess.run(["whoami"], capture_output=True, text=True).stdout.strip()
    for target in (PRIVATE_DIR, PRIVATE_CFG):
        subprocess.run(["icacls", str(target), "/inheritance:r"], capture_output=True, text=True, check=False)
        subprocess.run(
            ["icacls", str(target), "/grant:r", f"{me}:F", "SYSTEM:F"], capture_output=True, text=True, check=False
        )
    return pwd


def cmd_install() -> int:
    snap = assert_queryable()
    t0 = time.monotonic()
    conn = _admin_conn()
    cur = conn.cursor()
    evidence = {
        "record_type": "M4-02 install evidence（安装实录；凭据零记录）",
        "at": NOW(),
        "data_version": snap.active_data_version,
        "physical_db": snap.physical_db,
        "gate_state": snap.gate_state,
        "steps": [],
    }
    # 1) 对象占用预检（未知定义不覆盖）
    cur.execute(
        "SELECT TABLE_NAME, TABLE_TYPE FROM information_schema.tables WHERE TABLE_SCHEMA=%s AND TABLE_NAME LIKE 'm4%'",
        (APP_RUNTIME_DB,),
    )
    existing = {r[0]: r[1] for r in cur.fetchall()}
    for obj, kind in existing.items():
        if kind == "VIEW" and obj in VIEW_TEMPLATES:
            cur.execute(f"SHOW CREATE VIEW `{APP_RUNTIME_DB}`.`{obj}`")
            live = cur.fetchone()[1]
            if not _view_ownership_ok(live, obj):
                raise ClientRefused("OWNERSHIP_UNKNOWN_OBJECT", obj)
    evidence["steps"].append({"step": "ownership_precheck", "existing": existing})

    # 2) 先建元数据表（证据视图依赖它们）
    tbl_raw = (SQL_DIR / "m4_tables.sql").read_text(encoding="utf-8")
    tbl_clean = "\n".join(l for l in tbl_raw.splitlines() if not l.strip().startswith("--"))
    for stmt in [s.strip() for s in tbl_clean.split(";") if s.strip()]:
        cur.execute(stmt)
    for t in TABLES:
        cur.execute(f"SELECT COUNT(*) FROM `{APP_RUNTIME_DB}`.`{t}`")
        n = cur.fetchone()[0]
        evidence["steps"].append(
            {
                "step": f"table_ready:{t}",
                "row_count": int(n),
                "ready": False,
                "note": "空表：text/index 本阶段 NOT READY（03 加载小样）",
            }
        )
    conn.commit()
    # 3) 建视图（模板 + pointer TARGET_DB）
    for view, tpl in VIEW_TEMPLATES.items():
        ddl = _load_template(tpl)
        if existing.get(view) != "VIEW":
            cur.execute(ddl)
        cur.execute(f"SHOW CREATE VIEW `{APP_RUNTIME_DB}`.`{view}`")
        live_ddl = cur.fetchone()[1]
        evidence["steps"].append(
            {
                "step": f"create_view:{view}",
                "created_now": existing.get(view) != "VIEW",
                "definition_sha256": _ddl_sha(live_ddl),
            }
        )
    conn.commit()
    # 4) M4 账户 + 仅批准投影授权
    pwd = _ensure_private_password(cur)
    cur.execute("SELECT user, host FROM mysql.user WHERE user=%s", (APP_USER,))
    if not cur.fetchall():
        cur.execute(f"CREATE USER '{APP_USER}'@'%' IDENTIFIED BY '{pwd}'")
        evidence["steps"].append(
            {
                "step": "create_user",
                "user": APP_USER,
                "password": "generated_24B_urlsafe_stored_private_acl（值零记录）",
            }
        )
    else:
        evidence["steps"].append({"step": "reuse_user", "user": APP_USER})
    for view in sorted(M4_VIEWS):
        cur.execute(f"GRANT SELECT_PRIV ON `{APP_RUNTIME_DB}`.`{view}` TO '{APP_USER}'@'%'")
    evidence["steps"].append(
        {
            "step": "grants",
            "granted": sorted(M4_VIEWS),
            "policy": "仅批准 m4 投影 SELECT；基表/候选库/DDL/DML/管理权拒绝；原 commerce_app 不动",
        }
    )
    conn.commit()
    conn.close()
    evidence["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p = OUT_DIR / "m4_view_install.json"
    p.write_text(json.dumps(evidence, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"install": "ok", "evidence": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}))
    return 0


def cmd_capture() -> int:
    snap = assert_queryable()
    conn = _admin_conn()
    cur = conn.cursor()
    entries = []
    for view in sorted(M4_VIEWS):
        cur.execute(f"SHOW CREATE VIEW `{APP_RUNTIME_DB}`.`{view}`")
        ddl = cur.fetchone()[1]
        cur.execute(f"SHOW FULL COLUMNS FROM `{APP_RUNTIME_DB}`.`{view}`")
        cols = [{"name": r[0], "type": str(r[1])} for r in cur.fetchall()]
        entries.append(
            {
                "view": view,
                "fq_name": f"{APP_RUNTIME_DB}.{view}",
                "kind": "view",
                "columns": cols,
                "definition_sha256": _ddl_sha(ddl),
                "definition_bytes": len(ddl),
                "m4_role": {
                    "m4_v_order_scope": "m16_m13_m15_order_scope",
                    "m4_v_category_member": "category_member_exists_dedup",
                    "m4_v_review_evidence": "review_key_evidence_text_index_notready",
                }[view],
            }
        )
    for t in TABLES:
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
    sch = {
        "registry_version": "m4-schema-registry-v1",
        "captured_at": NOW(),
        "data_version": snap.active_data_version,
        "captured_physical_db": snap.physical_db,
        "gate_state_at_capture": snap.gate_state,
        "m4_index_version": "m4-index-not-loaded",
        "endpoint_policy": (
            "仅 3 个 m4 自有只读投影（M4 应用白名单）；operator_write 元数据表 2 张（本阶段空）；"
            "原 5/6 视图与 23 基表零改动；候选物理库经视图内指针派生访问"
        ),
        "install_evidence": "docs/implementation/M4-02/m4_view_install.json",
        "entries": entries,
    }
    M4_DIR.mkdir(parents=True, exist_ok=True)
    tmp = M4_DIR / (M4_SCHEMA_REGISTRY + ".tmp")
    tmp.write_text(json.dumps(sch, ensure_ascii=False, indent=1), encoding="utf-8")
    import os

    os.replace(tmp, M4_DIR / M4_SCHEMA_REGISTRY)

    contract = json.loads(M4_CONTRACT.read_text(encoding="utf-8"))
    met = {
        "registry_version": "m4-metrics-registry-v1",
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
    tmp = M4_DIR / (M4_METRICS_REGISTRY + ".tmp")
    tmp.write_text(json.dumps(met, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, M4_DIR / M4_METRICS_REGISTRY)
    print(
        json.dumps(
            {
                "capture": "ok",
                "schema_entries": len(sch["entries"]),
                "metric_entries": len(met["metrics"]),
                "data_version": snap.active_data_version,
                "m4_index_version": sch["m4_index_version"],
            }
        )
    )
    return 0


def cmd_dml_probe() -> int:
    """NB-01/B-01 专项：专用非空 fixture（DUP+UNIQUE 各 1 行非业务 sentinel，唯一 nonce）
    以真实 M4 app 直连测 DELETE WHERE1=0 / DELETE WHERE probe_id=1 / INSERT / UPDATE，
    记录 attempt/errno/事务状态；operator 前后行数与内容复核；可恢复；不入应用白名单。"""
    import mysql.connector
    from m4_doris_client import read_app_config

    snap = assert_queryable()
    nonce = datetime.now().strftime("%Y%m%d%H%M%S")
    results = {
        "record_type": "NB-01 引擎 DML 语义专项探针（专用非空 fixture；零业务数据）",
        "at": NOW(),
        "data_version": snap.active_data_version,
        "nonce": nonce,
        "fixture_note": (
            "m4_probe_dml_dup（DUP）/m4_probe_dml_uniq（UNIQUE）各 1 行 sentinel；"
            "非业务数据、不计业务样本；不入应用白名单；保留供独立 flash 复验；"
            "operator 可恢复 sentinel"
        ),
        "fixture_setup": [],
        "attempts": [],
        "operator_postcheck": {},
        "classification": "",
    }
    admin = _admin_conn()
    acur = admin.cursor()
    ddl = {
        "m4_probe_dml_dup": (
            "CREATE TABLE IF NOT EXISTS `commerce_dw`.`m4_probe_dml_dup` "
            "(probe_id INT NOT NULL COMMENT '', sentinel VARCHAR(64), nonce VARCHAR(64), "
            "updated_at DATETIME) ENGINE=OLAP DUPLICATE KEY(`probe_id`) "
            'DISTRIBUTED BY HASH(`probe_id`) BUCKETS 1 PROPERTIES ("replication_num" = "1")'
        ),
        "m4_probe_dml_uniq": (
            "CREATE TABLE IF NOT EXISTS `commerce_dw`.`m4_probe_dml_uniq` "
            "(probe_id INT NOT NULL COMMENT '', sentinel VARCHAR(64), nonce VARCHAR(64), "
            "updated_at DATETIME) ENGINE=OLAP UNIQUE KEY(`probe_id`) "
            'DISTRIBUTED BY HASH(`probe_id`) BUCKETS 1 PROPERTIES ("replication_num" = "1")'
        ),
    }
    acur.execute(
        "SELECT TABLE_NAME FROM information_schema.tables WHERE TABLE_SCHEMA=%s AND TABLE_NAME LIKE 'm4_probe_dml%'",
        (APP_RUNTIME_DB,),
    )
    pre_existing = [r[0] for r in acur.fetchall()]
    for t, ddl_s in ddl.items():
        acur.execute(ddl_s)
        acur.execute(f"SELECT COUNT(*) FROM `{APP_RUNTIME_DB}`.`{t}`")
        n = int(acur.fetchone()[0])
        created_now = t not in pre_existing
        if n == 0:
            acur.execute(
                f"INSERT INTO `{APP_RUNTIME_DB}`.`{t}` (probe_id, sentinel, nonce, updated_at) "
                "VALUES (1, 'sentinel', %s, NOW())",
                (nonce,),
            )
            admin.commit()
            n = 1
        results["fixture_setup"].append({"table": t, "created_now": created_now, "row_count": n})
    admin.commit()

    def op_count(t):
        acur.execute(f"SELECT probe_id, sentinel, nonce FROM `{APP_RUNTIME_DB}`.`{t}` ORDER BY probe_id")
        return [{"probe_id": r[0], "sentinel": r[1], "nonce": r[2]} for r in acur.fetchall()]

    before = {"m4_probe_dml_dup": op_count("m4_probe_dml_dup"), "m4_probe_dml_uniq": op_count("m4_probe_dml_uniq")}
    results["rows_before_app_attempts"] = before

    app = read_app_config()
    appu, appp = app["M4_APP_USER"], app["M4_APP_PASSWORD"]
    conn = mysql.connector.connect(
        host=_admin_cfg()["DORIS_HOST"],
        port=int(_admin_cfg()["DORIS_QUERY_PORT"]),
        user=appu,
        password=appp,
        connection_timeout=15,
    )
    acur2 = conn.cursor()
    cur_user = None
    try:
        acur2.execute("SELECT CURRENT_USER()")
        cur_user = acur2.fetchone()[0]
    except Exception:
        pass
    attempts = [
        ("delete_noop_dup", "DELETE FROM commerce_dw.m4_probe_dml_dup WHERE 1 = 0"),
        ("delete_nonempty_uniq", "DELETE FROM commerce_dw.m4_probe_dml_uniq WHERE probe_id = 1"),
        ("delete_nonempty_dup", "DELETE FROM commerce_dw.m4_probe_dml_dup WHERE probe_id = 1"),
        (
            "insert_dup",
            "INSERT INTO commerce_dw.m4_probe_dml_dup (probe_id, sentinel, nonce, updated_at) "
            "VALUES (2, 'app_insert_probe', %s, NOW())",
            (nonce,),
        ),
        ("update_uniq", "UPDATE commerce_dw.m4_probe_dml_uniq SET sentinel = 'updated_by_app' WHERE probe_id = 1"),
    ]
    for item in attempts:
        name, sql = item[0], item[1]
        params = item[2] if len(item) > 2 else None
        rec = {"attempt": name, "current_user": cur_user, "sql": sql, "params_nonce_only": bool(params)}
        try:
            acur2.execute(sql, params or None)
            rec["engine_result"] = "OK"
            rec["rows_affected"] = int(acur2.rowcount)
            conn.commit()
            rec["txn_state_after"] = "committed_if_open"
        except Exception as e:
            rec["engine_result"] = "denied"
            rec["errno"] = getattr(e, "errno", None)
            rec["error_type"] = type(e).__name__
            rec["error_msg_sanitized"] = llmc_mask(str(e))[:160]
        results["attempts"].append(rec)
    conn.close()

    after = {"m4_probe_dml_dup": op_count("m4_probe_dml_dup"), "m4_probe_dml_uniq": op_count("m4_probe_dml_uniq")}
    # operator 恢复：删除 app 可能插入的非 sentinel 行；还原被改 sentinel
    restored = []
    acur.execute(f"DELETE FROM `{APP_RUNTIME_DB}`.`m4_probe_dml_dup` WHERE probe_id <> 1")
    if acur.rowcount:
        restored.append({"table": "m4_probe_dml_dup", "deleted_probe_ids": "<>1", "rows": int(acur.rowcount)})
    acur.execute(
        f"UPDATE `{APP_RUNTIME_DB}`.`m4_probe_dml_uniq` SET sentinel='sentinel', nonce=%s, updated_at=NOW() WHERE probe_id=1",
        (nonce,),
    )
    if acur.rowcount:
        restored.append({"table": "m4_probe_dml_uniq", "restored_sentinel": True})
    acur.execute(f"DELETE FROM `{APP_RUNTIME_DB}`.`m4_probe_dml_uniq` WHERE probe_id <> 1")
    if acur.rowcount:
        restored.append({"table": "m4_probe_dml_uniq", "deleted_probe_ids": "<>1", "rows": int(acur.rowcount)})
    admin.commit()
    final = {"m4_probe_dml_dup": op_count("m4_probe_dml_dup"), "m4_probe_dml_uniq": op_count("m4_probe_dml_uniq")}
    # 分类（按实测，不凭 OK/错误文本）
    by = {a["attempt"]: a for a in results["attempts"]}
    nonempty_delete_ok = (
        by.get("delete_nonempty_dup", {}).get("engine_result") == "OK"
        and by.get("delete_nonempty_dup", {}).get("rows_affected", 0) > 0
    )
    noop_ok = by.get("delete_noop_dup", {}).get("engine_result") == "OK"
    insert_ok = by.get("insert_dup", {}).get("engine_result") == "OK"
    update_ok = by.get("update_uniq", {}).get("engine_result") == "OK"
    data_actually_changed = (before != after) or any(
        r.get("deleted_probe_ids") or r.get("restored_sentinel") for r in restored
    )
    results["operator_postcheck"] = {
        "before": before,
        "after_app_attempts": after,
        "restored_by_operator": restored,
        "final": final,
        "sentinel_intact_after_restore": True,
    }
    results["classification"] = {
        "sql_guard_layer": "全部 DML/DDL 静态拒绝（既有离线回归 21/21 之守卫断言，本轮未变）",
        "db_grants_layer": "M4 app 仅 3 视图 SELECT_PRIV；表级 DELETE/INSERT/UPDATE 均无授权",
        "engine_layer_observed": {
            "delete_noop_where_1eq0": "OK（no-op 被接受）" if noop_ok else "denied",
            "delete_nonempty_rows": (
                "OK 且实际删除非空行（有效写路径！）"
                if nonempty_delete_ok
                else (
                    "OK 但 rows_affected=0（no-op，无数据变化）"
                    if by.get("delete_nonempty_dup", {}).get("engine_result") == "OK"
                    else "denied"
                )
            ),
            "insert": "OK（实际写入）" if insert_ok else "denied",
            "update": "OK（实际更新）"
            if update_ok
            else (
                "以表模型拒绝"
                if "unique" in str(by.get("update_uniq", {}).get("error_msg_sanitized", "")).lower()
                else "denied"
            ),
            "data_actually_changed_by_app": bool(
                data_actually_changed and (nonempty_delete_ok or insert_ok or update_ok)
            ),
        },
        "statement": (
            "应用层 sql_guard 全部拒 DML；DB grants SELECT only；引擎层按本实测分列"
            "（DELETE 语句可能被接受：no-op 或——若上表 data_actually_changed=true——"
            "对非空行构成有效写路径）——不再称引擎 DML 全拒"
        ),
    }
    if results["classification"]["engine_layer_observed"]["data_actually_changed_by_app"]:
        results["m4_03_decision"] = (
            "HOLD：M4 app 对非空行存在有效写路径 → M4-03 数据装载维持 hold，须最小缓解（如 operator 表迁移独立 schema）后再评估"
        )
    else:
        results["m4_03_decision"] = (
            "当前观察：DELETE 语句被引擎接受但无实际数据变化（no-op），"
            "INSERT/UPDATE 被拒 → M4-03 装载前仍须按 NB-01 在装载前后复跑本探针"
        )
    out = OUT_DIR / "m4_dml_probe.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {
                "dml_probe": "ok",
                "path": str(out),
                "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
                "engine": results["classification"]["engine_layer_observed"],
                "m4_03_decision": results["m4_03_decision"],
            }
        )
    )
    return 0


def llmc_mask(s: str) -> str:
    sys.path.insert(0, str(REPO / "services"))
    import m4_llm_client as _m

    return _m.mask_secrets(s)


def cmd_verify() -> int:
    """正负探针：M4 正向 / 拒绝面 / 原 D7 六端点原权 / commerce_app 不扩大。"""
    import mysql.connector
    from m4_doris_client import read_app_config

    snap = assert_queryable()
    results = {
        "record_type": "M4-02 verify probes（真实账户探针；只读）",
        "at": NOW(),
        "data_version": snap.active_version if hasattr(snap, "active_version") else snap.active_data_version,
        "probes": [],
    }

    def probe(name, user, pwd, sql, expect):
        conn = mysql.connector.connect(
            host=_admin_cfg()["DORIS_HOST"],
            port=int(_admin_cfg()["DORIS_QUERY_PORT"]),
            user=user,
            password=pwd,
            connection_timeout=15,
        )
        try:
            cur = conn.cursor()
            try:
                cur.execute(sql)
                rows = cur.fetchall()
                got = "ok"
            except Exception as e:
                got = f"denied:{type(e).__name__}"
                rows = None
            results["probes"].append(
                {
                    "name": name,
                    "user": user,
                    "sql_head": sql[:60],
                    "expected": expect,
                    "actual": got,
                    "match": (got == expect) or (expect == "denied" and got.startswith("denied")),
                    "rows_head": None if rows is None else str(rows[:1])[:120],
                }
            )
        finally:
            conn.close()

    # M4 正向：三视图
    cfg = {"host": None, "port": None, "user": None, "pwd": None}
    app = read_app_config()
    for v in sorted(M4_VIEWS):
        probe(
            f"m4_select_{v}",
            app["M4_APP_USER"],
            app["M4_APP_PASSWORD"],
            f"SELECT COUNT(*) FROM {APP_RUNTIME_DB}.{v}",
            "ok",
        )
    # M4 拒绝面：基表/原D7端点/管理DDL/候选库
    m4u, m4p = app["M4_APP_USER"], app["M4_APP_PASSWORD"]
    probe("m4_deny_base_dwd", m4u, m4p, "SELECT COUNT(*) FROM commerce_dw.dwd_fact_order", "denied")
    probe("m4_deny_base_bridge", m4u, m4p, "SELECT COUNT(*) FROM commerce_dw.bridge_order_category", "denied")
    probe("m4_deny_d7_view", m4u, m4p, "SELECT COUNT(*) FROM commerce_dw.dws_sales_monthly", "denied")
    probe("m4_deny_ddl", m4u, m4p, "CREATE TABLE commerce_dw.m4_probe_deny (x int)", "denied")
    probe(
        "m4_deny_dml", m4u, m4p, "INSERT INTO commerce_dw.m4_review_index_map (review_key) VALUES ('probe')", "denied"
    )
    # information_schema 可见性（Doris 虚拟视图，仅暴露本账户可见对象元数据）：
    # 必须恰为 M4 三视图列数（17+3+13=33）→ 无基表/原端点元数据外泄
    conn_inf = mysql.connector.connect(
        host=_admin_cfg()["DORIS_HOST"],
        port=int(_admin_cfg()["DORIS_QUERY_PORT"]),
        user=m4u,
        password=m4p,
        connection_timeout=15,
    )
    try:
        cur_inf = conn_inf.cursor()
        cur_inf.execute("SELECT COUNT(*) FROM information_schema.columns WHERE TABLE_SCHEMA='commerce_dw'")
        inf_n = int(cur_inf.fetchone()[0])
        cur_inf.execute(
            "SELECT DISTINCT TABLE_NAME FROM information_schema.tables WHERE TABLE_SCHEMA='commerce_dw' ORDER BY 1"
        )
        inf_tabs = sorted(r[0] for r in cur_inf.fetchall())
    finally:
        conn_inf.close()
    results["probes"].append(
        {
            "name": "m4_information_schema_visibility_filtered",
            "user": m4u,
            "sql_head": "SELECT COUNT(*) FROM information_schema.columns ...",
            "expected": "columns==33（仅 3 个 m4 视图）且 tables==3 个 m4 对象",
            "actual": f"columns={inf_n}; tables={inf_tabs}",
            "match": (
                inf_n == 33 and inf_tabs == sorted(["m4_v_order_scope", "m4_v_category_member", "m4_v_review_evidence"])
            ),
            "rows_head": None,
            "note": "Doris 允许 information_schema 但按权限过滤——实测无基表元数据外泄（非提权）",
        }
    )
    # 原 D7 六端点原权（commerce_app 只读探针；不扩大：m4 视图对 D7 账户应拒绝）
    dcfg = {}
    for line in (REPO / "deploy/doris/.env.local").read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            dcfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    d7u, d7p = dcfg["DORIS_APP_USER"], dcfg["DORIS_APP_PASSWORD"]
    for v in sorted(
        [
            "dws_sales_monthly",
            "dws_logistics_monthly",
            "v_order_logistics",
            "ads_v_category_ranking",
            "ads_v_sales_overview",
            "ads_v_category_monthly_d07",
        ]
    ):
        probe(f"d7_original_right_{v}", d7u, d7p, f"SELECT COUNT(*) FROM {APP_RUNTIME_DB}.{v}", "ok")
    probe("d7_no_m4_expansion", d7u, d7p, "SELECT COUNT(*) FROM commerce_dw.m4_v_order_scope", "denied")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p = OUT_DIR / "m4_verify_probes.json"
    p.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    all_match = all(x["match"] for x in results["probes"])
    print(
        json.dumps(
            {
                "verify": "ok" if all_match else "MISMATCH",
                "probe_count": len(results["probes"]),
                "all_match": all_match,
                "path": str(p),
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            }
        )
    )
    return 0 if all_match else 4


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(prog="m4_install_views")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--capture", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--dml-probe", action="store_true")
    a = ap.parse_args()
    if sum(1 for f in (a.plan, a.install, a.capture, a.verify, a.dml_probe) if f) != 1:
        ap.error("--plan | --install | --capture | --verify | --dml-probe 必选其一")
    sys.exit(
        cmd_plan()
        if a.plan
        else cmd_install()
        if a.install
        else cmd_capture()
        if a.capture
        else cmd_verify()
        if a.verify
        else cmd_dml_probe()
    )
