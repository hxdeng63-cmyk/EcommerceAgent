"""DV-02 候选 M4 视图安装器——视图建在**候选库内**（<cand_db>.m4_v_*），绝不触碰主库 commerce_dw。

为什么：主库 commerce_dw.m4_v_* 是生产读路径（U3 的 MT-04/RT-03/RT-10 读它）；DV-02 不安装生产 M4。
候选视图只能经 services/m4_doris_client_cand.py（app_db=候选库）读取，生产 allowlist 不变。

渲染 services/sql/cand/m4_{order_scope,category_member,review_evidence}.sql：{TARGET_DB}={CAND_DB}=候选库；
视图名前缀加候选库限定（CREATE VIEW `<cand_db>`.`m4_v_...`）；主库元数据表引用 `commerce_dw`.m4_review_* 原样保留
（候选库内不存在这些表 → LEFT JOIN 为 NULL，index_ready=0，如实）。
目标须经 verify_manifest_ext（与 manifest 同一三元组）。不使用 etl/d06_release.py 的任何写路径。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = Path(__file__).resolve().parent
for _p in (str(REPO / "etl"), str(PKG), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dwd_rep_d04.verify_manifest_ext import CAND_DB_RE  # noqa: E402

# (模板文件名, 真实视图名)——视图名取自模板 CREATE VIEW `commerce_dw`.`<view>` 头部
VIEWS = (
    ("m4_order_scope", "m4_v_order_scope"),
    ("m4_category_member", "m4_v_category_member"),
    ("m4_review_evidence", "m4_v_review_evidence"),
)
_VIEW_HEAD = re.compile(r"CREATE VIEW `commerce_dw`\.`(\w+)`")


def render(name: str, cand_db: str) -> tuple[str, str]:
    """候选视图 DDL：视图落候选库；FROM 指候选库；主库元数据表引用保留。"""
    if not CAND_DB_RE.fullmatch(cand_db):
        raise SystemExit(f"REFUSED: cand_db shape {cand_db}")
    s = (REPO / "services/sql/cand" / f"{name}.sql").read_text(encoding="utf-8")
    body = s.split("\n", 1)[1]
    if not _VIEW_HEAD.search(body):
        raise SystemExit(f"REFUSED: {name} 头部不是 CREATE VIEW `commerce_dw`.`…`——形态变化须人工复核")
    ddl = _VIEW_HEAD.sub(lambda m: f"CREATE VIEW `{cand_db}`.`{m.group(1)}`", body, count=1)
    ddl = ddl.replace("{TARGET_DB}", cand_db).replace("{CAND_DB}", cand_db)
    if "`commerce_dw`.`m4_v_" in ddl:
        raise SystemExit(f"REFUSED: {name} 渲染后仍定义/引用主库 M4 视图")
    return ddl, hashlib.sha256(ddl.encode("utf-8")).hexdigest()


def _live_cur():
    import d06_load_doris as L
    import mysql.connector

    cfg = L.cfg_read()
    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        connection_timeout=20,
    )
    cur = conn.cursor()
    cur._dv02_conn = conn
    return cur


def install(manifest_path: str, *, connect=None, log=print) -> dict:
    from dwd_rep_d04.verify_manifest_ext import verify_manifest_ext

    v = verify_manifest_ext(REPO, manifest_path, cur_factory=_live_cur)
    if connect is None:
        import d06_load_doris as L
        import mysql.connector

        cfg = L.cfg_read()

        def connect():
            return mysql.connector.connect(
                host=cfg["DORIS_HOST"],
                port=int(cfg["DORIS_QUERY_PORT"]),
                user="root",
                password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                database=v.db,
                connection_timeout=20,
            )

    conn = connect()
    cur = conn.cursor()
    out = {"cand_db": v.db, "dv_ext": v.dv_ext, "views": {}}
    try:
        for fname, vname in VIEWS:
            ddl, sha = render(fname, v.db)
            cur.execute(f"DROP VIEW IF EXISTS `{v.db}`.`{vname}`")
            cur.execute(ddl)
            cur.execute(f"SHOW CREATE VIEW `{v.db}`.`{vname}`")
            live = str(cur.fetchone()[1])
            out["views"][vname] = {
                "sha256": sha,
                "bytes": len(ddl),
                "live_points_to_cand": v.db in live,
                "live_sha256": hashlib.sha256(live.encode("utf-8")).hexdigest(),
            }
        # 主库生产视图不变证明（只读）
        cur.execute("SHOW CREATE VIEW `commerce_dw`.`m4_v_order_scope`")
        prod = str(cur.fetchone()[1])
        out["production_m4_v_order_scope_untouched"] = v.db not in prod
        out["production_m4_v_order_scope_points_to_active"] = "commerce_dw_cand_gb1bc516f5a49" in prod
    finally:
        try:
            conn.close()
        except Exception:
            pass
    return out


if __name__ == "__main__":
    mp = sys.argv[sys.argv.index("--manifest") + 1]
    print(json.dumps(install(mp), ensure_ascii=False, indent=1))
