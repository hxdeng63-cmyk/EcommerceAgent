"""DV-02 DQ10 扩展入口：复用 d06_dq10 的纯对账子件，把两次装载/两遍转换明确指向新入口。

复用（只读纯函数）：d06_dq10.select_physical_23 / snapshot_all / diff_snapshots / key_metrics /
  table_snapshot / canonical_cell / run_subprocess / sanitize_text / ODS_9
不调用：d06_dq10.run_dq10 / _bind / loader_rerun_args / transform_pass_args / 旧 LOADER / TRANSFORM。
新增：DQ-DWD-REP 两项（候选 DWD vs 候选 M4 视图 D04 差异==0；MAX 列 vs 旧 active DWD 差异==0）。
产物写 DV-02 目录；不进 identity。
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = Path(__file__).resolve().parent
for _p in (str(REPO / "etl"), str(PKG), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import d06_dq10 as Q  # noqa: E402 — 纯子件
from dwd_rep_d04.verify_manifest_ext import PHYSICAL_23, verify_manifest_ext  # noqa: E402

DV02_ROOT = REPO / "docs/implementation/DV-02"
OUT_DEFAULT = DV02_ROOT / "dq10_ext_result.json"
LOAD_EXT = PKG / "load_ext.py"
TRANSFORM_EXT = PKG / "transform_dwd_rep_d04.py"
LOADER_TIMEOUT_S = 3600
TRANSFORM_TIMEOUT_S = 3600


def _connect_real(db: str):
    import d06_load_doris as L
    import mysql.connector

    cfg = L.cfg_read()
    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        database=db,
        connection_timeout=30,
    )
    cur = conn.cursor()
    cur._dv02_conn = conn  # 保持连接强引用（cursor 仅弱引用连接；否则被 GC → Cursor is not connected）
    return cur


def _connect_main():
    import d06_load_doris as L
    import mysql.connector

    cfg = L.cfg_read()
    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        database="commerce_dw",
        connection_timeout=30,
    )
    cur = conn.cursor()
    cur._dv02_conn = conn  # 保持连接强引用（同 _connect_real；否则 GC → Cursor is not connected）
    return cur


def dq_dwd_rep(cur, db: str, dv_ext: str) -> dict:
    """DQ-DWD-REP：(a) 候选 dwd_fact_order.rep_review_score 与候选 M4 视图 D04 逐单差异；
    (b) rep_review_score_max 与旧 active DWD（跨库只读）差异。候选 M4 视图须已安装在候选库。"""
    out = {}
    cur.execute(f"SHOW TABLES FROM {db}")
    have = {str(r[0]) for r in cur.fetchall()}
    if "m4_v_order_scope" not in have:
        return {"status": "views_missing", "note": "候选 M4 视图未安装——先运行 install_m4_views_cand"}
    cur.execute(f"""SELECT COUNT(*) FROM {db}.dwd_fact_order o
        JOIN {db}.m4_v_order_scope s ON s.order_id = o.order_id
        WHERE (o.rep_review_score IS NULL) <> (s.rep_review_score_d04 IS NULL)
           OR (o.rep_review_score IS NOT NULL AND o.rep_review_score <> s.rep_review_score_d04)""")
    out["rep_vs_d04_diff_count"] = int(cur.fetchone()[0])
    cur.execute(f"SELECT COUNT(*) FROM {db}.dwd_fact_order")
    out["dwd_rows"] = int(cur.fetchone()[0])
    cur.execute(f"SELECT COUNT(*) FROM {db}.dwd_fact_order WHERE rep_review_score IS NOT NULL")
    out["rep_not_null"] = int(cur.fetchone()[0])
    cur.execute(f"SELECT COUNT(*) FROM {db}.dwd_fact_order WHERE rep_review_score_max IS NOT NULL")
    out["rep_max_not_null"] = int(cur.fetchone()[0])
    cur.execute(f"""SELECT SUM(CASE WHEN o.rep_review_score BETWEEN 1 AND 2 THEN 1 ELSE 0 END),
                           SUM(CASE WHEN o.rep_review_score_max BETWEEN 1 AND 2 THEN 1 ELSE 0 END),
                           SUM(CASE WHEN o.rep_review_score < o.rep_review_score_max THEN 1 ELSE 0 END),
                           SUM(CASE WHEN o.rep_review_score > o.rep_review_score_max THEN 1 ELSE 0 END)
                    FROM {db}.dwd_fact_order o WHERE o.rep_review_score IS NOT NULL""")
    r = cur.fetchone()
    out.update(
        {
            "bad_1_2_d04": int(r[0]),
            "bad_1_2_max": int(r[1]),
            "rep_lower_than_max": int(r[2]),
            "rep_higher_than_max": int(r[3]),
        }
    )
    # (b) 与旧 active DWD 逐单对比 MAX 列：拉两侧 (order_id, max) 到内存比对（按 order_id 排序，分批）
    act = json.loads((REPO / "docs/implementation/D06/active_data_version.json").read_text(encoding="utf-8")).get(
        "physical_db"
    )
    cur.execute(f"SELECT order_id, rep_review_score FROM {act}.dwd_fact_order ORDER BY order_id")
    old = {str(a): (None if b is None else float(b)) for a, b in cur.fetchall()}
    cur.execute(f"SELECT order_id, rep_review_score_max FROM {db}.dwd_fact_order ORDER BY order_id")
    new = {str(a): (None if b is None else float(b)) for a, b in cur.fetchall()}
    diff = sum(1 for k in set(old) | set(new) if old.get(k) != new.get(k))
    out["max_vs_active_dwd_diff_count"] = int(diff)
    out["active_dwd_rows"] = len(old)
    out["ok"] = (
        out["rep_vs_d04_diff_count"] == 0
        and diff == 0
        and out["rep_lower_than_max"] == 113
        and out["rep_higher_than_max"] == 0
        and out["bad_1_2_d04"] == 14494
        and out["bad_1_2_max"] == 14437
    )
    return out


def run_dq10_ext(
    manifest_path: str, *, out_path: Path | None = None, connect=None, runner=None, skip_rerun: bool = False
) -> dict:
    out_path = Path(out_path) if out_path else OUT_DEFAULT
    connect = connect or _connect_real
    runner = runner or subprocess.run
    v = verify_manifest_ext(REPO, manifest_path, cur_factory=_connect_main)
    result = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "fail",
        "db": v.db,
        "data_version": v.dv_ext,
        "generation": v.generation,
        "manifest_path": str(manifest_path),
        "batch_id": v.manifest.get("batch_id"),
        "dq10_ext_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16],
        "steps": {},
        "diffs": [],
        "problems": [],
        "dwd_rep": None,
    }
    cur = connect(v.db)
    sel = Q.select_physical_23(cur, v.db)
    if not sel["ok"]:
        result["problems"].append(f"对象选择失败 missing={sel['missing']} extra={sel['extra']}")
        result["status"] = "fail"
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        return result
    result["steps"]["selection"] = {"count": len(sel["selected"])}
    ods_before = Q.snapshot_all(cur, v.db, Q.ODS_9)
    result["steps"]["ods_before_rows"] = {t: ods_before[t]["rows"] for t in Q.ODS_9}
    if not skip_rerun:
        # 1) 同批 loader 重跑（幂等；指向新入口）
        # loader 重跑与 manifest 同一 revision 根（否则 load_ext 在默认根找不到本目标 manifest → 拒绝，实测 rc=2）
        _rev_root = Path(manifest_path).resolve().parents[3]
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            str(LOAD_EXT),
            "--generation",
            v.generation,
            "--rounds",
            "1",
            "--revision-root",
            str(_rev_root),
        ]
        lp = Q.run_subprocess(cmd, LOADER_TIMEOUT_S, "LOADER_EXT", runner)
        result["steps"]["loader_ext_rerun"] = lp
        if lp.get("returncode") not in (0,):
            result["problems"].append(f"loader_ext rerun rc={lp.get('returncode')}")
        cur = connect(v.db)
        ods_after_loader = Q.snapshot_all(cur, v.db, Q.ODS_9)
        d1 = Q.diff_snapshots(ods_before, ods_after_loader, Q.ODS_9)
        result["steps"]["ods_diff_after_loader_rerun"] = d1
        if d1:
            result["problems"].append(f"loader 重跑后 ODS 快照变化: {d1[:3]}")
    # 2) transform 两遍（指向新入口）
    snaps = []
    for i in (1, 2):
        cmd = [sys.executable, "-X", "utf8", str(TRANSFORM_EXT), "--manifest", str(manifest_path)]
        tp = Q.run_subprocess(cmd, TRANSFORM_TIMEOUT_S, f"TRANSFORM_EXT_P{i}", runner)
        result["steps"][f"transform_ext_pass{i}"] = tp
        if tp.get("returncode") != 0:
            result["problems"].append(f"transform_ext pass{i} rc={tp.get('returncode')}")
        cur = connect(v.db)
        snaps.append(Q.snapshot_all(cur, v.db, PHYSICAL_23))
    d2 = Q.diff_snapshots(snaps[0], snaps[1], PHYSICAL_23)
    result["steps"]["physical23_diff_pass1_vs_pass2"] = d2
    if d2:
        result["problems"].append(f"两遍 transform 结果不一致: {d2[:3]}")
    result["steps"]["key_metrics"] = Q.key_metrics(cur, v.db)
    ods_vs_before = Q.diff_snapshots(ods_before, snaps[1], Q.ODS_9)
    if ods_vs_before:
        result["problems"].append(f"transform 改动了 ODS: {ods_vs_before[:3]}")
    # 3) DQ-DWD-REP
    result["dwd_rep"] = dq_dwd_rep(cur, v.db, v.dv_ext)
    if not result["dwd_rep"].get("ok"):
        result["problems"].append(f"DQ-DWD-REP 未通过: {result['dwd_rep']}")
    result["status"] = "pass" if not result["problems"] else "fail"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return result


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if "--manifest" not in argv:
        print("usage: dq10_ext.py --manifest <path> [--out <path>]", file=sys.stderr)
        return 2
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    try:
        r = run_dq10_ext(argv[argv.index("--manifest") + 1], out_path=out)
    except SystemExit as e:
        print(str(e), file=sys.stderr)
        return 2
    print(
        json.dumps(
            {"status": r["status"], "problems": r["problems"][:5], "dwd_rep": r["dwd_rep"]},
            ensure_ascii=False,
            default=str,
        )
    )
    return 0 if r["status"] == "pass" else 4


if __name__ == "__main__":
    sys.exit(main())
