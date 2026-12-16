# -*- coding: utf-8 -*-
"""KB514A-review-1 part1: independent REAL call of review_evidence_514 provider on the same pinned 800 keys.
Read-only SELECT on the three authorized DBs via signed lazy factory (read_cfg, values never printed).
Own executor injected as cand/corpus callables; provider fail-closed logic runs unmodified.
Output: aggregates/hash/column-set only (<=5 masked ids on any mismatch). No comment text, no creds."""
import sys, os, json, time, hashlib
REPO = r"E:\python\code\MultiAgent"
sys.path.insert(0, os.path.join(REPO, "services"))
sys.path.insert(0, os.path.join(REPO, "etl"))
sys.path.insert(0, REPO)
OUT = os.path.dirname(os.path.abspath(__file__))
sha_t = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
import mysql.connector
from m4_doris_client_cand import read_cfg
import review_evidence_514 as P

cfg = read_cfg()
NEW = "commerce_dw_cand_g514423729791"
MAIN = "commerce_dw"
def exec_for(db):
    def ex(sql, *, row_cap, timeout_s):
        assert sql.lstrip().upper().startswith(("SELECT", "DESCRIBE", "SHOW")), "NON_READONLY_REFUSED"
        conn = mysql.connector.connect(host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]), user="root",
                                       password=cfg.get("DORIS_ROOT_PASSWORD", ""), connection_timeout=20,
                                       read_timeout=int(timeout_s), charset="utf8mb4")
        try:
            cur = conn.cursor(); cur.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchmany(int(row_cap) + 1)
            assert len(rows) <= int(row_cap), "ROW_CAP_EXCEEDED"
            return {"sql": sql, "columns": cols, "rows": rows}
        finally:
            conn.close()
    return ex
res = {"record_type": "kb514a_review1_provider_independent", "review_id": "KB514A-review-1",
       "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "mode": "REAL_READONLY_SQL",
       "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "errors": []}
t0 = time.monotonic()
try:
    out = P.load_verified_corpus_514(cand=exec_for(NEW), corpus=exec_for(MAIN),
                                     expect_cand_db=NEW, row_cap=2000, timeout_s=300)
    rows = out["rows"]; keys = sorted(rows)
    n = len(rows)
    recs = {x["review_key"]: x for x in out["manifest_identity"]["records"]}
    cols = sorted(rows[keys[0]].keys())
    san_ok = sum(1 for k in keys if sha_t(rows[k]["sanitized_text"] if rows[k]["sanitized_text"] is not None else "") == recs[k]["sanitized_text_sha256"])
    line = lambda k: "\t".join([k, str(rows[k]["review_id"]), str(rows[k]["order_id"]), str(int(rows[k]["review_score"])), sha_t(rows[k]["sanitized_text"] if rows[k]["sanitized_text"] is not None else "")])
    rowset = sha_t("\n".join(sorted(line(k) for k in keys)))
    res["corpus_call"] = {"ok": True, "n": n, "elapsed_s": round(time.monotonic() - t0, 2),
        "columns_sorted": cols, "n_cols": len(cols),
        "full16_plus_flag": cols == sorted(list(P.FULL_COLS) + ["_legacy_v2_sourced"]),
        "legacy_v2_sourced_flag_all_true": all(r.get("_legacy_v2_sourced") is True for r in rows.values()),
        "sanitized_sha_equal_manifest": san_ok, "sha_mismatch_masked": [P._masked(k) for k in keys if sha_t(rows[k]["sanitized_text"]) != recs[k]["sanitized_text_sha256"]][:5],
        "index_ready_sum": sum(int(rows[k]["index_ready"]) for k in keys), "text_ready_sum": sum(int(rows[k]["text_ready"]) for k in keys),
        "distinct": {"index_version": len({rows[k]["index_version"] for k in keys}), "index_dataset_id": len({rows[k]["index_dataset_id"] for k in keys}),
                     "text_data_version": len({rows[k]["text_data_version"] for k in keys}), "sanitized_version": len({rows[k]["sanitized_version"] for k in keys})},
        "index_version": rows[keys[0]]["index_version"], "corpus_version": out["corpus_version"],
        "dataset_id": out["index_reference"]["dataset_id"],
        "rowset_sha256_key_revid_order_score_sansha": rowset,
        "candidate_pin": out["candidate"], "readonly": out.get("readonly"),
        "external_dependencies_n": len(out.get("external_dependencies", [])),
        "legacy_v2_provenance": out["provenance"]["legacy_v2"]}
    t1 = time.monotonic()
    mp = P.index_mapping_514(cand=exec_for(NEW), corpus=exec_for(MAIN), expect_cand_db=NEW, row_cap=2000, timeout_s=300)
    res["mapping_call"] = {"active": mp["active"], "mapping_n": len(mp["mapping"]), "unique_keys": len(set(mp["mapping"])),
                           "index_version": mp["index_version"], "corpus_version": mp["corpus_version"],
                           "dataset_id": mp["dataset_id"], "elapsed_s": round(time.monotonic() - t1, 2)}
except Exception as e:
    res["errors"].append({"type": type(e).__name__, "code": getattr(e, "code", None), "msg": str(e)[:160]})
res["verdict"] = {"ok": not res["errors"] and res.get("corpus_call", {}).get("n") == 800
                  and res.get("corpus_call", {}).get("sanitized_sha_equal_manifest") == 800
                  and res.get("mapping_call", {}).get("mapping_n") == 800}
with open(os.path.join(OUT, "o", "provider_result.json"), "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=1)
print(json.dumps({"ok": res["verdict"]["ok"], "n": res.get("corpus_call", {}).get("n"),
                  "san_ok": res.get("corpus_call", {}).get("sanitized_sha_equal_manifest"),
                  "rowset": res.get("corpus_call", {}).get("rowset_sha256_key_revid_order_score_sansha"),
                  "cols16plus": res.get("corpus_call", {}).get("full16_plus_flag"),
                  "legacy_flag_all": res.get("corpus_call", {}).get("legacy_v2_sourced_flag_all_true"),
                  "mapping_n": res.get("mapping_call", {}).get("mapping_n"),
                  "errors": res["errors"]}, ensure_ascii=False))
