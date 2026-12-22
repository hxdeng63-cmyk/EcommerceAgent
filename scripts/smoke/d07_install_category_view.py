"""D07 新增自有 ADS 视图安装（管理侧；本阶段 root 明确授权的唯一新增对象）。

commerce_dw.ads_v_category_monthly_d07：
1. 目标物理库 = D06 active pointer 派生（CAND 模式校验；禁止 master/未发布数据）；
2. 名称占用检查：已存在时取 live 定义归一比对——同定义（本阶段自有）→ 幂等复验；
   不同定义 → 拒绝（不覆盖未知对象）；
3. 渲染 services/sql/d07_category_monthly.sql（{TARGET_DB} 替换）→ CREATE VIEW（仅本对象）；
4. 应用账户仅增授该视图 SELECT（不授候选基表、不恢复全库、无 SHOW_VIEW/管理权）；
5. 6 视图只读探针复验 + 证据落 docs/implementation/D07/d07_ads_view_install.json。
"""

import hashlib
import json
import re
import sys
import time
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
sys.path.insert(0, str(REPO / "etl"))
sys.path.insert(0, str(REPO / "services"))

import d06_load_doris as L  # noqa: E402
import d06_release as R6  # noqa: E402
import doris_client as DC  # noqa: E402

VIEW = "ads_v_category_monthly_d07"
APP_DB = "commerce_dw"
VIEWS_5 = sorted(DC.APPROVED_VIEWS)  # 原 5 批准视图（不含本新增）
VIEWS_6 = sorted(set(VIEWS_5) | {VIEW})

st = R6.read_release_state(REPO / "docs/implementation/D06")
if st.get("blocked"):
    raise SystemExit(f"RELEASE_STATE_BLOCKED: {st.get('reason')}")
if (st.get("gate") or {}).get("gate_state") != "open":
    raise SystemExit("GATE_NOT_OPEN")
active = st.get("active") or {}
TARGET_DB = active.get("physical_db") or ""
if not re.fullmatch(r"commerce_dw_cand_g[0-9a-f]{12}(_r01)?", TARGET_DB):
    raise SystemExit(f"BAD_TARGET_DB: {TARGET_DB}")

sql_tpl = (REPO / "services/sql/d07_category_monthly.sql").read_text(encoding="utf-8")
rendered = sql_tpl.replace("{TARGET_DB}", TARGET_DB)
body_sha = hashlib.sha256(rendered.encode("utf-8")).hexdigest()


def norm(t: str) -> str:
    t = R6._def_body(t)
    return re.sub(r"`([A-Za-z0-9_]+)` AS `\1`", r"`\1`", t)


cfg = L.cfg_read()
import mysql.connector  # noqa: E402

conn = mysql.connector.connect(
    host=cfg["DORIS_HOST"],
    port=int(cfg["DORIS_QUERY_PORT"]),
    user="root",
    password=cfg.get("DORIS_ROOT_PASSWORD", ""),
    connection_timeout=20,
)
cur = conn.cursor()
cur.execute(f"SHOW FULL TABLES FROM `{APP_DB}` LIKE '{VIEW}'")
occupied = cur.fetchall()
ownership = {"name_occupied": bool(occupied), "resolution": None}
if occupied:
    cur.execute(f"SHOW CREATE VIEW `{APP_DB}`.`{VIEW}`")
    live = cur.fetchone()[1]
    if norm(live) == norm(rendered):
        ownership["resolution"] = "idempotent_same_definition_owned"
    else:
        conn.close()
        raise SystemExit("REFUSE_OVERWRITE_UNKNOWN_OBJECT: 同名视图定义不一致（非本阶段自有）")
else:
    cur.execute(rendered)
    ownership["resolution"] = "created"
cur.execute(f"SHOW CREATE VIEW `{APP_DB}`.`{VIEW}`")
live_def = cur.fetchone()[1]
live_sha = hashlib.sha256(live_def.encode("utf-8")).hexdigest()
# 应用账户仅增授本视图 SELECT
cur.execute(f"GRANT SELECT_PRIV ON `{APP_DB}`.`{VIEW}` TO '{cfg['DORIS_APP_USER']}'@'%'")
cur.execute(f"SHOW GRANTS FOR '{cfg['DORIS_APP_USER']}'@'%'")
grants = [r[0] for r in cur.fetchall()]
conn.close()


# 6 视图只读探针复验（app 身份）
def probe(cur_, label, sql, expect):
    t0 = time.monotonic()
    try:
        cur_.execute(sql)
        rows = cur_.fetchall() if cur_.description is not None else None
        return {
            "probe": label,
            "allowed": True,
            "expect": expect,
            "match": expect == "allowed",
            "ms": int((time.monotonic() - t0) * 1000),
            "rows_or_none": (len(rows) if rows is not None else None),
        }
    except Exception as e:
        return {
            "probe": label,
            "allowed": False,
            "expect": expect,
            "match": expect == "denied",
            "errno": getattr(e, "errno", None),
            "sqlstate": getattr(e, "sqlstate", None),
            "ms": int((time.monotonic() - t0) * 1000),
        }


app = mysql.connector.connect(
    host=cfg["DORIS_HOST"],
    port=int(cfg["DORIS_QUERY_PORT"]),
    user=cfg["DORIS_APP_USER"],
    password=cfg["DORIS_APP_PASSWORD"],
    connection_timeout=20,
)
pcur = app.cursor()
probes = [probe(pcur, f"view_select_{v}", f"SELECT COUNT(*) FROM {APP_DB}.{v}", "allowed") for v in VIEWS_6]
probes += [
    probe(pcur, "base_table_select_denied", f"SELECT COUNT(*) FROM {APP_DB}.dwd_fact_order", "denied"),
    probe(pcur, "candidate_physical_denied", f"SELECT COUNT(*) FROM {TARGET_DB}.bridge_order_category", "denied"),
    probe(pcur, "write_insert_denied", f"INSERT INTO {APP_DB}.{VIEW} VALUES ('x','y',0,1,1,1)", "denied"),
    probe(pcur, "ddl_create_denied", f"CREATE TABLE {APP_DB}.d07_probe2 (k int)", "denied"),
    probe(pcur, "show_create_view_denied", f"SHOW CREATE VIEW {APP_DB}.{VIEW}", "denied"),
    probe(pcur, "metadata_show_full_columns_allowed", f"SHOW FULL COLUMNS FROM {APP_DB}.{VIEW}", "allowed"),
]
app.close()

out = {
    "record_type": "D07 owned ADS view install (authorized single new object) + 6-view grant re-verification",
    "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    "view": f"{APP_DB}.{VIEW}",
    "target_physical_db": TARGET_DB,
    "data_version": active.get("active_data_version"),
    "definition_template": "services/sql/d07_category_monthly.sql",
    "rendered_definition_sha256": body_sha,
    "live_definition_sha256": live_sha,
    "live_definition_bytes": len(live_def),
    "ownership": ownership,
    "grants_final_count": len(grants),
    "grants_final_sha256": hashlib.sha256("\n".join(grants).encode()).hexdigest(),
    "grant_added": [f"SELECT_PRIV {APP_DB}.{VIEW}"],
    "not_granted": ["候选基表", "全库恢复", "Show_view_priv", "管理权", "服务端 root fallback（app 运行时无）"],
    "views_6": [f"{APP_DB}.{v}" for v in VIEWS_6],
    "probes": probes,
    "all_match": all(p["match"] for p in probes),
    "scope_note": "本视图为 D07 新增 Schema/metric 证据（delivered 口径 M11 投影），不冒充 D06 已批 28 模型对象；旧 ads_v_category_ranking（全期×全状态）保持现状，仅作独立诊断，不是 M11",
}
R6.atomic_write_json(REPO / "docs/implementation/D07/d07_ads_view_install.json", out)
print(
    json.dumps(
        {
            "ownership": ownership["resolution"],
            "live_sha16": live_sha[:16],
            "grants_final_count": len(grants),
            "all_match": out["all_match"],
            "denied_ok": [p["probe"] for p in probes if p["expect"] == "denied" and p["match"]],
        },
        ensure_ascii=False,
        indent=1,
    )
)
