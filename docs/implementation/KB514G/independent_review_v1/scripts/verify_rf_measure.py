# -*- coding: utf-8 -*-
"""KB514G-review-1: independent RF GET-only measurement of the published dataset.
Every doc -> exactly one chunk; chunk header (product format) + body sha + full body must equal the IMMUTABLE candidate
entries.json/chunks.json; plus old KB 28/28 and M4 index 800/800. Writes only under C. No POST/PUT/PATCH/DELETE (wrapped to raise)."""
import datetime, hashlib, json, pathlib, sys
REPO = pathlib.Path(r"E:\python\code\MultiAgent"); C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514g_pro_review_v1"); OUT = C / "out"
for p in (str(REPO), str(REPO / "services")): sys.path.insert(0, p); sys.dont_write_bytecode = True
import commerce_knowledge_release as legacy
from commerce_knowledge_v2 import parse_header   # product reader-side parser ('[commerce_kb] ... | k=v' header line)
NS = REPO / "knowledge/generated/commerce_kb_514"; B = NS / "bundles/commerce-kb-514-v1"; DS = "92dbbfeae0744c30a1b65faed1b192e6"; NAME = "commerce_kb_514_commerce-kb-514-v1"
KBV = "commerce-kb-514-v1"
rf = legacy.make_client(); calls = {"GET": 0}; 
_orig_get = rf.get
def _get(path, *a, **k): calls["GET"] += 1; return _orig_get(path, *a, **k)
rf.get = _get
def _forbid(m):
    def f(*a, **k): raise RuntimeError(f"REVIEWER GUARD: {m} not allowed in this script")
    return f
for m in ("post", "put", "patch", "delete"): setattr(rf, m, _forbid(m.upper()))
sha_t = lambda s: hashlib.sha256((s or "").encode("utf-8")).hexdigest()
R = {"record_type": "kb514g_review_rf_measure", "review_id": "KB514G-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4", "actual_turn": 2,
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
cand_entries = json.loads((B / "candidate/entries.json").read_text(encoding="utf-8")); cand_chunks = json.loads((B / "candidate/chunks.json").read_text(encoding="utf-8"))
ce_by_id = {e["entry_id"]: e for e in cand_entries}; cc_by_id = {c["entry_id"]: c for c in cand_chunks}
cur = json.loads((NS / "release/current.json").read_text(encoding="utf-8")); bind = cur["bindings"]
sets = legacy.list_datasets_public(rf)
ds_by_id = {d["id"]: d for d in sets}; ds = ds_by_id.get(DS)
R["datasets"] = {"count": len(sets), "target": ds, "name_hits_for_target_name": sum(1 for d in sets if d["name"] == NAME), "id_hits": sum(1 for d in sets if d["id"] == DS),
    "target_id_name_consistent": bool(ds) and ds["name"] == NAME,
    "old_kb": next(({"docs": d["document_count"], "chunks": d["chunk_count"]} for d in sets if d["name"] == legacy.DATASET_NAME), None),
    "m4_index": next(({"docs": d["document_count"], "chunks": d["chunk_count"]} for d in sets if d["id"] == legacy.M4_DATASET_ID), None),
    "all_dataset_counts": sorted((d["name"], d["document_count"], d["chunk_count"]) for d in sets)}
docs = legacy.list_documents(rf, DS)
doc_by_id = {d["id"]: d for d in docs}
R["docs"] = {"listed": len(docs), "unique_ids": len(doc_by_id), "unique_names": len({d["name"] for d in docs}),
    "doc_ids_equal_binding_doc_ids": set(doc_by_id) == {b["doc_id"] for b in bind.values()},
    "doc_names_equal_binding_doc_names": {d["name"] for d in docs} == {b["doc_name"] for b in bind.values()},
    "first_doc_name": docs[0]["name"] if docs else None}
per = []; mism = []; verified = 0
for eid, b in bind.items():
    e = ce_by_id.get(eid); d = doc_by_id.get(b["doc_id"]); row = {"entry_id": eid, "ktype": b.get("ktype"), "doc_id": b["doc_id"], "doc_name": b["doc_name"], "chunk_id": b["chunk_id"]}
    if e is None: mism.append({**row, "kind": "entry_not_in_candidate"}); continue
    if d is None or d["name"] != b["doc_name"]: mism.append({**row, "kind": "doc_missing_or_name"}); continue
    chs = legacy.list_chunks(rf, DS, b["doc_id"]); row["chunk_count"] = len(chs)
    if len(chs) != 1 or chs[0]["id"] != b["chunk_id"]: mism.append({**row, "kind": "chunk_count_or_id", "n": len(chs)}); continue
    content = chs[0]["content"] or ""; first, _, body = content.partition("\n"); h = parse_header(first)
    cc = cc_by_id.get(eid)
    ok = {"header_parsed": h is not None, "header_entry_id": bool(h) and h.get("entry_id") == eid, "header_ktype": bool(h) and h.get("ktype") == e["ktype"], "header_kb_version": bool(h) and h.get("kb_version") == KBV,
          "header_content_sha256": bool(h) and h.get("content_sha256") == e["content_sha256"], "body_sha": sha_t(body) == e["content_sha256"], "body_equals_entry": body == e["body"],
          "body_equals_candidate_chunk_body": cc is not None and cc["content"].partition("\n")[2] == body, "content_equals_candidate_chunk": cc is not None and cc["content"] == content,
          "binding_content_sha256": b.get("content_sha256") == e["content_sha256"], "binding_ktype": b.get("ktype") == e["ktype"]}
    row["checks"] = ok; row["sha256"] = e["content_sha256"]
    if all(ok.values()): verified += 1
    else: mism.append({**row, "kind": "header_or_body", "failed": [k for k, v in ok.items() if not v]})
    per.append(row)
R["per_entry"] = {"bindings": len(bind), "verified_all_checks": verified, "mismatch_count": len(mism), "mismatches": mism[:10],
    "chunk_ids_unique": len({b["chunk_id"] for b in bind.values()}) == len(bind), "doc_ids_unique": len({b["doc_id"] for b in bind.values()}) == len(bind),
    "by_ktype": {k: sum(1 for b in bind.values() if b.get("ktype") == k) for k in ("metric", "schema", "method")},
    "remote_total_chunks_listed": sum(r.get("chunk_count", 0) for r in per), "rows": per}
R["candidate_immutable"] = {"entries_sha256": hashlib.sha256((B / "candidate/entries.json").read_bytes()).hexdigest(), "chunks_sha256": hashlib.sha256((B / "candidate/chunks.json").read_bytes()).hexdigest(), "entries": len(cand_entries), "chunks": len(cand_chunks),
    "every_candidate_entry_bound": set(ce_by_id) == set(bind), "every_candidate_chunk_has_entry": set(cc_by_id) == set(ce_by_id), "candidate_body_sha_all_ok": all(sha_t(e["body"]) == e["content_sha256"] for e in cand_entries)}
R["rf_calls"] = calls
R["all_pass"] = (R["datasets"]["count"] == 7 and ds and ds["document_count"] == 53 and ds["chunk_count"] == 53 and R["datasets"]["name_hits_for_target_name"] == 1 and R["datasets"]["id_hits"] == 1
    and R["datasets"]["old_kb"] == {"docs": 28, "chunks": 28} and R["datasets"]["m4_index"] == {"docs": 800, "chunks": 800}
    and R["docs"]["listed"] == 53 and R["docs"]["unique_ids"] == 53 and R["docs"]["unique_names"] == 53 and R["docs"]["doc_ids_equal_binding_doc_ids"] and R["docs"]["doc_names_equal_binding_doc_names"]
    and R["per_entry"]["verified_all_checks"] == 53 and R["per_entry"]["mismatch_count"] == 0 and R["per_entry"]["remote_total_chunks_listed"] == 53 and R["per_entry"]["chunk_ids_unique"] and R["per_entry"]["doc_ids_unique"]
    and all(R["candidate_immutable"][k] for k in ("every_candidate_entry_bound", "every_candidate_chunk_has_entry", "candidate_body_sha_all_ok")) and calls["GET"] == 55)
(OUT / "rf_measure.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: R[k] for k in ("datasets", "docs", "candidate_immutable", "rf_calls", "all_pass")}, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: v for k, v in R["per_entry"].items() if k != "rows"}, ensure_ascii=False, indent=1, default=str))
