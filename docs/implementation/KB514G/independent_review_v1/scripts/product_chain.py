# -*- coding: utf-8 -*-
"""KB514G-review-1: product read chain (local files only, no RF): load_bundle / authoritative_tuple / verify_pin_strong positive
+ NEGATIVE pin tests (each single-field tamper must be rejected); promoted manifest dw514_parent/index_reference vs authority."""
import copy, datetime, hashlib, json, pathlib, sys
REPO = pathlib.Path(r"E:\python\code\MultiAgent"); C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514g_pro_review_v1"); OUT = C / "out"
for p in (str(REPO), str(REPO / "services")): sys.path.insert(0, p); sys.dont_write_bytecode = True
import commerce_knowledge_v2 as R2
NS = REPO / "knowledge/generated/commerce_kb_514"; B = NS / "bundles/commerce-kb-514-v1"
R = {"record_type": "kb514g_review_product_chain", "review_id": "KB514G-review-1", "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4", "actual_turn": 2,
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
b = R2.load_bundle(NS, repo=REPO); t = R2.authoritative_tuple(NS, repo=REPO)
pin = {"namespace": "kb514", "dw": dict(t["dw"]), "kb": dict(t["kb"]), "index": dict(t["index"])}
vt = R2.verify_pin_strong(pin, NS, repo=REPO)
R["positive"] = {"load_bundle_ok": True, "loaded_entries": len(b["entries"]), "pointer": {k: b["pointer"].get(k) for k in ("release_seq", "state", "gate", "dataset_id", "manifest_sha256", "approval_id", "entry_count", "kb_version")},
                 "authoritative_tuple": t, "verify_pin_strong_ok": vt == t,
                 "authority": {"dw_db": t["dw"]["db"], "dw_data_version_prefix": t["dw"]["data_version"][:16], "index_version": t["index"]["index_version"], "index_corpus_version": t["index"]["corpus_version"], "index_dataset": t["index"]["dataset_id"], "kb_dataset_id": t["kb_dataset_id"]},
                 "kb_dataset_differs_from_index_dataset": t["kb_dataset_id"] != t["index"]["dataset_id"]}
# negative pins: each must raise KnowledgeNotReady with a specific code
neg = []
def neg_case(name, mut):
    p = copy.deepcopy(pin); mut(p)
    try: R2.verify_pin_strong(p, NS, repo=REPO); neg.append({"case": name, "rejected": False})
    except Exception as e: neg.append({"case": name, "rejected": True, "type": type(e).__name__, "code": getattr(e, "code", None)})
neg_case("kb.release_seq 1->2", lambda p: p["kb"].__setitem__("release_seq", 2))
neg_case("kb.manifest_sha256 tampered", lambda p: p["kb"].__setitem__("manifest_sha256", "0" * 64))
neg_case("dw.db wrong", lambda p: p["dw"].__setitem__("db", "commerce_dw"))
neg_case("dw.data_version wrong", lambda p: p["dw"].__setitem__("data_version", "f" * 64))
neg_case("index.dataset_id == KB dataset (confusion)", lambda p: p["index"].__setitem__("dataset_id", t["kb_dataset_id"]))
neg_case("index.index_version wrong", lambda p: p["index"].__setitem__("index_version", "deadbeef"))
neg_case("namespace wrong", lambda p: p.__setitem__("namespace", "kb515"))
R["negative_pins"] = neg
R["all_negatives_rejected"] = all(n["rejected"] for n in neg)
# promoted manifest self-claimed tuple vs authority
pm = json.loads((B / "entry_manifest.json").read_text(encoding="utf-8"))
R["promoted_manifest_vs_authority"] = {"dw514_parent": pm.get("dw514_parent"), "index_reference": pm.get("index_reference"),
    "dw_db_equal": (pm.get("dw514_parent") or {}).get("db") == t["dw"]["db"], "dw_data_version_equal": (pm.get("dw514_parent") or {}).get("data_version") == t["dw"]["data_version"],
    "index_version_equal": (pm.get("index_reference") or {}).get("index_version") == t["index"]["index_version"], "index_dataset_equal": (pm.get("index_reference") or {}).get("dataset_id") == t["index"]["dataset_id"],
    "promoted_from": pm.get("promoted_from"), "promoted_at": pm.get("promoted_at"), "counts": pm.get("counts"), "default_chat20": pm.get("default_chat20"), "real_retrieval_verified": pm.get("real_retrieval_verified"),
    "actual_published": pm.get("actual_published"), "knowledge_six_types_complete": pm.get("knowledge_six_types_complete"), "local_release": pm.get("local_release"), "runtime_compatibility_approved": pm.get("runtime_compatibility_approved")}
R["all_pass"] = R["positive"]["verify_pin_strong_ok"] and R["all_negatives_rejected"] and all(R["promoted_manifest_vs_authority"][k] for k in ("dw_db_equal", "dw_data_version_equal", "index_version_equal", "index_dataset_equal")) and R["positive"]["kb_dataset_differs_from_index_dataset"]
(OUT / "product_chain.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(R, ensure_ascii=False, indent=1, default=str))
