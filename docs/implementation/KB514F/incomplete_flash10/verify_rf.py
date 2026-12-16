# -*- coding: utf-8 -*-
"""KB514F-review-1: RF GET-only public counts at reviewer observation point."""
import sys, os, json, datetime
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "services"))
import commerce_knowledge_release as L
R = {"record_type": "kb514f_rf_state", "review_id": "KB514F-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb",
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
     "method": "GET-only public listings; no write/retrieve", "checks": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
rf = L.make_client()
ds = {d["name"]: d for d in L.list_datasets_public(rf)}
old = ds.get("commerce_m5_knowledge_v1"); m4 = ds.get("m4_review_corpus_v1"); tgt = ds.get("commerce_kb_514_commerce-kb-514-v1")
ck("F1 old KB 28/28 unchanged", old and old["document_count"] == 28 and old["chunk_count"] == 28)
ck("F2 M4 index 800/800 unchanged", m4 and m4["document_count"] == 800 and m4["chunk_count"] == 800)
ck("F3 partial target still 1 doc/0 chunk", tgt and tgt["document_count"] == 1 and tgt["chunk_count"] == 0,
   {"id": (tgt or {}).get("id", "")[:12]})
ck("F4 dataset total count == 7 (baseline 6 + partial target)", len(ds) == 7, len(ds))
R["public"] = [{"name": k, "id": v["id"], "docs": v["document_count"], "chunks": v["chunk_count"]} for k, v in sorted(ds.items())]
R["verdict"] = {"all_pass": all(c["pass"] for c in R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]]}
with open(HERE / "o" / "rf_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
