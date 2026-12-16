# -*- coding: utf-8 -*-
"""KB514E-DIAG-review-1: verify failed partial unchanged at this observation point (GET-only)."""
import sys, os, json, hashlib, datetime
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "services"))
import commerce_knowledge_release as L
R = {"record_type": "kb514e_partial_recheck", "review_id": "KB514E-DIAG-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb",
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "checks": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
TID = "92dbbfeae0744c30a1b65faed1b192e6"
rf = L.make_client()
ds = {d["name"]: d for d in L.list_datasets_public(rf)}
t = ds.get("commerce_kb_514_commerce-kb-514-v1")
ck("P1 target partial unchanged: 1 doc/0 chunk", t is not None and t["document_count"] == 1 and t["chunk_count"] == 0,
   {"docs": (t or {}).get("document_count"), "chunks": (t or {}).get("chunk_count")})
old = ds.get("commerce_m5_knowledge_v1"); m4 = ds.get("m4_review_corpus_v1")
ck("P2 old KB 28/28 + M4 800/800 still unchanged", old and old["document_count"] == 28 and old["chunk_count"] == 28
   and m4 and m4["document_count"] == 800 and m4["chunk_count"] == 800)
jsha = hashlib.sha256((REPO / "knowledge/generated/commerce_kb_514/release/journal.jsonl").read_bytes()).hexdigest()
ck("P3 namespace journal byte-unchanged (frozen sha)", jsha == "4d89ad180210" + jsha[12:] if False else jsha.startswith("4d89ad18"))
docs = L.list_documents(rf, TID)
ck("P4 target doc listing still exactly 1 (m01_monthly)", len(docs) == 1
   and docs[0]["name"] == "kb514_metric__expansion__m01_monthly_goods_revenue_delivered_brl_364740d7fb43.md")
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "partial_recheck.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
