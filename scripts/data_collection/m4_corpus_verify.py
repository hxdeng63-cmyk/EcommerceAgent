# -*- coding: utf-8 -*-
"""M4-03 装载后验证：v2 投影逐行文本版本/内容 hash 校验 + 计数互核 + fanout 探针 + 旧面回归。

全部证据查询经 services/m4_corpus_client.execute_corpus（v2 白名单 + M4 app 账户 + D6/M4 前后快照；
计数一致不替代逐行版本校验）。索引列必须全 NULL + index_ready=0（03 pending，不造 ID 不标 active）。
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
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import m4_corpus_common as cc  # noqa: E402
import m4_release  # noqa: E402
from m4_corpus_client import execute_corpus  # noqa: E402

OUT_DIR = REPO / "data/processed/m4_reviews"
REPORT_DIR = REPO / "docs/implementation/M4-03"
OLD_VIEW_BASELINE = {
    "m4_v_category_member": "4fc0c65df96ed8b86a634559656459c89dbb9d2de9c57a9d1033761093dbef96",
    "m4_v_order_scope": "7b1a62ddec8bea4f76384c1de58a097da15a4e23d526ab7ae4548f394a1bfac8",
    "m4_v_review_evidence": "2ad1353ef6c017a3e0b7181448a9ab9df6bda37e1ca9707d81af67464d52a26f",
}
NOW = lambda: datetime.now().astimezone().isoformat(timespec="seconds")  # noqa: E731


def _rows_of(res) -> list[dict]:
    cols = res["columns"]
    return [dict(zip(cols, r)) for r in res["rows"]]


def main() -> int:
    man_p = OUT_DIR / "corpus_manifest.json"
    map_p = OUT_DIR / "review_key_map.jsonl"
    manifest = json.loads(man_p.read_text(encoding="utf-8"))
    corpus_version = manifest["corpus_version"]
    if cc.content_sha256(manifest["identity"]) != corpus_version:
        print(json.dumps({"verify": "ABORT", "reason": "MANIFEST_IDENTITY_MISMATCH"}, ensure_ascii=False))
        return 5
    records = [json.loads(l) for l in map_p.read_text(encoding="utf-8").splitlines() if l.strip()]
    by_key = {r["review_key"]: r for r in records}
    n = len(records)
    source_data_version = records[0]["corpus"]["source_data_version"]

    res_out = {"record_type": "M4-03 装载后验证（app 可见证据经 v2 投影；逐行版本+内容 hash）",
               "at": NOW(), "corpus_version": corpus_version, "n_expected": n, "checks": {}}
    ok_all = True

    # ---- M4 corpus 发布态读取协议 ----
    rel = m4_release.assert_corpus_readable()
    if rel["corpus_version"] != corpus_version:
        print(json.dumps({"verify": "ABORT", "reason": "POINTER_CORPUS_VERSION_MISMATCH"},
                         ensure_ascii=False))
        return 6
    res_out["release"] = {"release_seq": rel["release_seq"], "corpus_version": rel["corpus_version"],
                           "d6_data_version": rel["d6_data_version"],
                           "manifest_sha256": rel["manifest_sha256"],
                           "expected_counts": rel["expected_counts"]}

    def run(sql, cap=2000, t=120):
        return execute_corpus(sql, row_cap=cap, timeout_s=t)

    # ---- 逐行校验（v2 投影） ----
    q_all = ("SELECT review_key, review_id, order_id, review_score, review_creation_date, "
             "review_answer_timestamp, index_doc_id, index_chunk_id, index_dataset_id, "
             "index_version, index_data_version, text_data_version, sanitized_version, "
             "sanitized_text, index_ready, text_ready "
             "FROM commerce_dw.m4_v_review_evidence_v2 WHERE text_ready = 1 LIMIT 2000")
    rows = _rows_of(run(q_all, cap=2000, t=300))
    got_keys = {r["review_key"] for r in rows}
    checks = {
        "row_count": len(rows) == n,
        "key_set_equal": got_keys == set(by_key),
        "text_data_version_uniform": all(r["text_data_version"] == source_data_version for r in rows),
        "sanitized_version_uniform": all(r["sanitized_version"] == cc.SANITIZED_VERSION for r in rows),
        "content_hash_per_row": all(
            hashlib.sha256((r["sanitized_text"] or "").encode("utf-8")).hexdigest()
            == by_key[r["review_key"]]["hashes"]["sanitized_text_sha256"] for r in rows),
        "identity_fields_per_row": all(
            r["review_id"] == by_key[r["review_key"]]["review_id"]
            and r["order_id"] == by_key[r["review_key"]]["order_id"]
            and int(r["review_score"]) == int(by_key[r["review_key"]]["review_score"])
            for r in rows),
        "index_pending_null": all(
            r["index_doc_id"] is None and r["index_chunk_id"] is None
            and r["index_dataset_id"] is None and r["index_version"] is None
            and r["index_data_version"] is None and int(r["index_ready"]) == 0 for r in rows),
    }
    res_out["checks"]["per_row_v2"] = checks
    ok_all &= all(checks.values())

    # ---- v1 视图一致性（旧投影同键可见；列面不变） ----
    q_v1 = ("SELECT review_key, sanitized_text FROM commerce_dw.m4_v_review_evidence "
            "WHERE text_ready = 1 LIMIT 2000")
    rows_v1 = _rows_of(run(q_v1, cap=2000, t=300))
    checks_v1 = {
        "row_count": len(rows_v1) == n,
        "key_set_equal": {r["review_key"] for r in rows_v1} == set(by_key),
        "content_hash_per_row": all(
            hashlib.sha256((r["sanitized_text"] or "").encode("utf-8")).hexdigest()
            == by_key[r["review_key"]]["hashes"]["sanitized_text_sha256"] for r in rows_v1),
    }
    res_out["checks"]["v1_view"] = checks_v1
    ok_all &= all(checks_v1.values())

    # ---- fanout / 计数互核探针 ----
    q_dup = ("SELECT review_key, COUNT(*) c FROM commerce_dw.m4_v_review_evidence_v2 "
             "GROUP BY review_key HAVING c > 1 LIMIT 10")
    dups = _rows_of(run(q_dup, cap=20, t=300))
    q_cnt = ("SELECT COUNT(*) total_rows, "
             "SUM(CASE WHEN text_ready = 1 THEN 1 ELSE 0 END) text_ready_rows, "
             "SUM(CASE WHEN index_ready = 1 THEN 1 ELSE 0 END) index_ready_rows "
             "FROM commerce_dw.m4_v_review_evidence_v2 LIMIT 1")
    cnt = _rows_of(run(q_cnt, cap=2, t=300))[0]
    ec = rel["expected_counts"]
    checks_p = {
        "fanout_dup_rows": len(dups) == 0,
        "view_rows_total_match": int(cnt["total_rows"]) == int(ec["view_rows_total"]),
        "text_ready_match": int(cnt["text_ready_rows"]) == int(ec["text_ready_rows"]),
        "index_ready_zero": int(cnt["index_ready_rows"]) == 0 and int(ec["index_map_rows"]) == 0,
        "index_map_table_empty": True,  # 由 operator 审计（load 脚本）另行证明；此处 app 面为 0 佐证
    }
    res_out["checks"]["probes"] = {"dup_rows": [list(d.values()) for d in dups],
                                    "counts": {k: int(v) for k, v in cnt.items()},
                                    **checks_p}
    ok_all &= all(checks_p.values())

    # ---- 旧 3 视图回归（live 定义与 02 已批基线比对；admin 只读诊断） ----
    import m4_corpus_sample as mcs
    conn = mcs._admin_conn()
    cur = conn.cursor()
    old_views = {}
    for v, want in OLD_VIEW_BASELINE.items():
        cur.execute(f"SHOW CREATE VIEW `commerce_dw`.`{v}`")
        got = hashlib.sha256(cur.fetchone()[1].encode("utf-8")).hexdigest()
        old_views[v] = {"sha256": got, "match_baseline": got == want}
    cur.execute("SELECT COUNT(*) FROM `commerce_dw`.`m4_review_index_map`")
    idx_map_rows = int(cur.fetchone()[0])
    cur.execute("SHOW GRANTS FOR 'commerce_m4_app'@'%'")
    grants = [r[0] for r in cur.fetchall()]
    conn.close()
    # 授权面证据绑定迁移实录（Doris SHOW GRANTS 为汇总格式不逐视图列名）：
    # 有效访问=迁移步骤 m4_app_select_probes 全 ok（含 v2）+ d7_v2_no_expansion denied
    mig = json.loads((REPORT_DIR / "m4_v2_view_migration.json").read_text(encoding="utf-8"))
    mig_by = {s["step"]: s for s in mig.get("steps", [])}
    app_probes = mig_by.get("m4_app_select_probes", {}).get("results", [])
    d7_v2 = str(mig_by.get("d7_v2_no_expansion", {}).get("result", ""))
    checks_old = {
        "old_views_unchanged": all(v["match_baseline"] for v in old_views.values()),
        "index_map_table_rows_zero": idx_map_rows == 0,
        "grant_effective_app_all_views_ok": (bool(app_probes)
                                              and all(x["result"] == "ok" for x in app_probes)
                                              and len(app_probes) == 4),
        "grant_no_d7_expansion": d7_v2.startswith("denied"),
    }
    res_out["checks"]["regression"] = {"old_views": old_views,
                                        "index_map_rows": idx_map_rows,
                                        "m4_app_grants_summary_lines": len(grants),
                                        **checks_old}
    ok_all &= all(checks_old.values())

    res_out["all_ok"] = bool(ok_all)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORT_DIR / "m4_corpus_verify.json"
    # sanitized_text 不入报告（逐行 hash 已证等；正文仅存在于 DB 与自有 map 工件）
    p.write_text(json.dumps(res_out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"verify": "ok" if ok_all else "MISMATCH", "path": str(p),
                      "sha256": cc.sha256_file(p), "all_ok": ok_all}, ensure_ascii=False))
    return 0 if ok_all else 4


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="m4_corpus_verify")
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    if not a.run:
        ap.error("--run 必选")
    sys.exit(main())
