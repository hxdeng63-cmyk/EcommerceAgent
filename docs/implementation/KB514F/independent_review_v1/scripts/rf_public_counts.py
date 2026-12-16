# -*- coding: utf-8 -*-
"""KB514F-review-1: RF public GET-only counts + namespace journal check. Uses the repo's legacy client factory
(credentials stay in memory; nothing printed/hashed/copied). GET only: /datasets and /datasets/{id}/documents."""
import datetime, hashlib, json, pathlib, sys
REPO = pathlib.Path(r"E:\python\code\MultiAgent")
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_pro_review_v1"); OUT = C / "out"
sys.path.insert(0, str(REPO / "services"))
R = {"record_type": "kb514f_review_rf_public_counts", "review_id": "KB514F-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4",
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "rf_get_calls": 0, "rf_post_put_delete": 0}
try:
    import commerce_knowledge_release as L
    rf = L.make_client()
    ds_list = L.list_datasets_public(rf); R["rf_get_calls"] += 1
    ds = {d["name"]: d for d in ds_list}
    R["rf_dataset_count"] = len(ds_list)
    t = ds.get("commerce_kb_514_commerce-kb-514-v1"); old = ds.get("commerce_m5_knowledge_v1"); m4 = ds.get("m4_review_corpus_v1")
    R["target_dataset"] = {"id": (t or {}).get("id"), "docs": (t or {}).get("document_count"), "chunks": (t or {}).get("chunk_count")}
    R["old_kb"] = {"docs": (old or {}).get("document_count"), "chunks": (old or {}).get("chunk_count")}
    R["m4_index"] = {"docs": (m4 or {}).get("document_count"), "chunks": (m4 or {}).get("chunk_count")}
    docs = L.list_documents(rf, "92dbbfeae0744c30a1b65faed1b192e6"); R["rf_get_calls"] += 1
    R["target_docs"] = [{"id": d["id"], "name": d["name"]} for d in docs]
    R["checks"] = {
        "dataset_count_7": len(ds_list) == 7,
        "target_id_match": (t or {}).get("id") == "92dbbfeae0744c30a1b65faed1b192e6",
        "target_1doc_0chunk": (t or {}).get("document_count") == 1 and (t or {}).get("chunk_count") == 0,
        "old_kb_28_28": (old or {}).get("document_count") == 28 and (old or {}).get("chunk_count") == 28,
        "m4_800_800": (m4 or {}).get("document_count") == 800 and (m4 or {}).get("chunk_count") == 800,
        "target_doc_listing_exactly_1_m01": len(docs) == 1 and docs[0]["name"] == "kb514_metric__expansion__m01_monthly_goods_revenue_delivered_brl_364740d7fb43.md",
    }
except Exception as e:
    R["error_type"] = type(e).__name__; R["error_detail_sanitized"] = str(e)[:160].replace("\n", " ")
    # never print anything that could carry credentials: only the exception class name is kept if the message looks sensitive
    if any(k in R["error_detail_sanitized"].lower() for k in ("key", "token", "bearer", "authorization", "sk-")): R["error_detail_sanitized"] = "(suppressed)"
# namespace journal (frozen witness 4d89ad18…)
jb = (REPO / "knowledge/generated/commerce_kb_514/release/journal.jsonl").read_bytes()
lines = [l for l in jb.decode("utf-8", "replace").splitlines() if l.strip()]
events = []
for l in lines:
    try: j = json.loads(l); events.append({k: j.get(k) for k in ("event", "type", "action", "seq", "state", "at", "ts", "timestamp", "dataset_id", "kb_version") if k in j})
    except Exception: events.append({"unparsed": True})
R["journal"] = {"sha256": hashlib.sha256(jb).hexdigest(), "bytes": len(jb), "line_count": len(lines), "events": events,
                "sha_matches_frozen_witness": hashlib.sha256(jb).hexdigest() == "4d89ad18021098606532938935dd6f254f94b4cb9f8d5de2ea77bfd190a989d1"}
R["all_pass"] = all(R.get("checks", {}).values()) and R["journal"]["sha_matches_frozen_witness"]
(OUT / "rf_public_counts.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(R, ensure_ascii=False, indent=1))
