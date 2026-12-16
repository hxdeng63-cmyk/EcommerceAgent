# -*- coding: utf-8 -*-
"""KB514G-review-1: analyze the author's frozen publish_result.json http_obs (real outbound observer record) + retrieval_results.json.
Pure local file analysis; no RF calls; writes only under C."""
import collections, datetime, hashlib, json, pathlib, re
REPO = pathlib.Path(r"E:\python\code\MultiAgent")
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514g_pro_review_v1"); OUT = C / "out"
T = REPO / "Temp/kb514_author/KB514G"; DS = "92dbbfeae0744c30a1b65faed1b192e6"
pr = json.loads((T / "publish_result.json").read_text(encoding="utf-8"))
obs = pr["http_obs"]
R = {"record_type": "kb514g_review_obs_analysis", "review_id": "KB514G-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4", "actual_turn": 2,
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
     "publish_result_sha256": hashlib.sha256((T / "publish_result.json").read_bytes()).hexdigest()}
R["publish_header"] = {k: pr.get(k) for k in ("record_type", "started_at_utc", "finished_at_utc", "publish_calls", "allow_create", "fault_injection", "retries", "status", "elapsed_s")}
res = pr.get("result") or {}
R["result"] = {k: res.get(k) for k in ("status", "release_seq", "dataset_id", "entry_count", "stats", "limits") if k in res}
R["result_keys"] = sorted(res.keys())
R["error"] = pr.get("error"); R["namespace_state_after"] = {"current": {k: (pr["namespace_state"]["current"] or {}).get(k) for k in ("state", "gate", "release_seq", "dataset_id")}, "gate": pr["namespace_state"].get("gate"), "journal_entries": pr["namespace_state"].get("journal_entries")}
# observer coverage / shape
R["obs_total"] = len(obs); R["obs_keys_union"] = sorted(set(k for o in obs for k in o))
R["obs_by_method"] = dict(collections.Counter(o["method"] for o in obs))
R["obs_exceptions"] = [o for o in obs if "exception" in o]
R["obs_non_200"] = [o for o in obs if o.get("http_status") != 200]
R["obs_nonzero_json"] = [o for o in obs if o.get("json_code") not in (0, None)]
R["obs_json_code_none_count"] = sum(1 for o in obs if o.get("json_code") is None)
R["obs_has_headers_or_body_fields"] = sorted({k for o in obs for k in o if k.lower() in ("headers", "body", "request_body", "response_body", "params", "query", "json", "data")})
def norm(p):
    p = re.sub(r"/datasets/[0-9a-f]{32}", "/datasets/{DS}", p); p = re.sub(r"/documents/[0-9a-f]{32}", "/documents/{DOC}", p); return p
R["obs_by_method_path"] = dict(collections.Counter(f'{o["method"]} {norm(o["path"])}' for o in obs))
posts = [o for o in obs if o["method"] == "POST"]
R["posts_total"] = len(posts); R["posts_distinct_paths"] = len({o["path"] for o in posts})
R["posts_add_chunks_distinct_docs"] = len({m.group(1) for o in posts for m in [re.search(r"/datasets/[0-9a-f]{32}/documents/([0-9a-f]{32})/chunks$", o["path"])] if m})
R["posts_doc_upload"] = sum(1 for o in posts if re.fullmatch(r"/datasets/[0-9a-f]{32}/documents", o["path"]))
R["posts_dataset_create"] = sum(1 for o in posts if o["path"] in ("/datasets", "/datasets/"))
R["posts_other"] = [norm(o["path"]) for o in posts if not re.fullmatch(r"/datasets/[0-9a-f]{32}/documents(/[0-9a-f]{32}/chunks)?", o["path"])]
R["posts_add_chunks_all_200_json0"] = all(o.get("http_status") == 200 and o.get("json_code") == 0 for o in posts if o["path"].endswith("/chunks"))
R["posts_add_chunks_ms"] = {"min": min((o["ms"] for o in posts if o["path"].endswith("/chunks")), default=None), "max": max((o["ms"] for o in posts if o["path"].endswith("/chunks")), default=None), "sum": sum(o["ms"] for o in posts if o["path"].endswith("/chunks"))}
R["posts_52_plus_53"] = (R["posts_doc_upload"] == 52 and R["posts_add_chunks_distinct_docs"] == 53 and R["posts_total"] == 105)
R["observer_coverage_note"] = "observer wraps instance get/post/delete only; client also has put/patch (not wrapped). services/ has zero .put(/.patch( call sites, so coverage is complete for the publish path by code inspection."
R["container_log_window"] = pr.get("container_log_window")
R["unknown_outcome"] = {"exceptions": len(R["obs_exceptions"]), "note": "no exception records => no unknown-outcome requests"}
# timeline sanity
R["timeline"] = {"started": pr["started_at_utc"], "finished": pr["finished_at_utc"], "elapsed_s": pr["elapsed_s"], "journal_publish_start_line2": "2026-12-15T05:57:01Z", "journal_activated_line4": "2026-12-15T05:58:00Z"}
# author's retrieval results
rr = json.loads((T / "retrieval_results.json").read_text(encoding="utf-8"))
rows = []
for r in rr["results"]:
    t = r.get("top1") or {}
    rows.append({"ktype": r["q_ktype"], "status": r.get("status"), "n": r.get("n_entries"), "expected": r["expected_entry_id"], "expected_in_set": any(h == r["expected_entry_id"] for h in r.get("hit_ids", [])) if r.get("hit_ids") else None,
                 "top1": t.get("entry_id"), "top1_is_expected": t.get("entry_id") == r["expected_entry_id"], "sha_ok": t.get("content_sha256_ok"), "doc_bound": t.get("doc_bound"), "sem": t.get("semantic_terms_present"), "prov_ok": r.get("provenance_ok"), "pass": r.get("pass")})
R["author_retrieval"] = {"requests": rr["requests"], "summary": {k: rr[k] for k in ("per_type_nonempty_correct", "all_pass", "each_type_at_least_one", "pointer")},
    "expected_in_set_count": sum(1 for x in rows if x["expected_in_set"]), "top1_is_expected_count": sum(1 for x in rows if x["top1_is_expected"]), "rows": rows,
    "note": "author used product hybrid retrieval (vector_similarity_weight=0.3) with exact codes embedded in questions; not pure-vector evidence"}
(OUT / "obs_analysis.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(R, ensure_ascii=False, indent=1, default=str)[:7000])
