# -*- coding: utf-8 -*-
"""KB514D-review-1 part2: independent READ-ONLY live verification via the existing bounded client.
GET-only public surfaces (datasets/documents/chunks listings). No POST/DELETE/PUT, no retrieve,
no embedding. Credentials stay inside make_client; never printed. Observation time recorded."""
import sys, os, json, time, datetime
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "services")); sys.path.insert(0, str(REPO / "etl")); sys.path.insert(0, str(REPO))
import commerce_knowledge_release as L
R = {"record_type": "kb514d_live_state_independent", "review_id": "KB514D-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb",
     "method": "GET-only public listings via existing bounded client (make_client); no write calls, no retrieve",
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
     "checks": [], "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
TARGET_NAME = "commerce_kb_514_commerce-kb-514-v1"
TARGET_ID = "92dbbfeae0744c30a1b65faed1b192e6"
try:
    rf = L.make_client()
    t0 = time.monotonic()
    ds = L.list_datasets_public(rf)
    elapsed = round(time.monotonic() - t0, 2)
    by_name = {d["name"]: d for d in ds}
    R["dataset_count"] = len(ds)
    ck("L1 GET /datasets ok (read-only)", isinstance(ds, list) and len(ds) >= 6, "n=%d elapsed=%ss" % (len(ds), elapsed))
    tgt = by_name.get(TARGET_NAME)
    ck("L2 target dataset exists with id/name as claimed",
       tgt is not None and tgt["id"] == TARGET_ID and tgt["name"] == TARGET_NAME,
       {"found": bool(tgt), "id": (tgt or {}).get("id", "")[:12]})
    ck("L3 target partial state: document_count=1 chunk_count=0",
       tgt is not None and tgt["document_count"] == 1 and tgt["chunk_count"] == 0,
       {"docs": (tgt or {}).get("document_count"), "chunks": (tgt or {}).get("chunk_count")})
    docs = L.list_documents(rf, TARGET_ID)
    names = [d["name"] for d in docs]
    exp_doc = "kb514_metric__expansion__m01_monthly_goods_revenue_delivered_brl_364740d7fb43.md"
    ck("L4 target docs listing: exactly 1 doc, content-addressed m01_monthly name as claimed",
       len(docs) == 1 and names == [exp_doc], names[:2])
    old = by_name.get("commerce_m5_knowledge_v1")
    ck("L5 old KB untouched: 28/28", old is not None and old["document_count"] == 28 and old["chunk_count"] == 28)
    m4 = by_name.get("m4_review_corpus_v1")
    ck("L6 M4 index untouched: 800/800", m4 is not None and m4["document_count"] == 800 and m4["chunk_count"] == 800)
    other_mut = [d["name"] for d in ds if d["name"] not in (TARGET_NAME, "commerce_m5_knowledge_v1", "m4_review_corpus_v1")
                 and (d["id"], d["document_count"], d["chunk_count"]) not in
                 [("34b4f25aaef9463fb0dd4dcaab37b4be", 8, 9), ("7836b6b89b2045be93f7d01bc4a9c937", 13, 217068),
                  ("a284fa558ffa4c198d244a57cd4af1f4", 2, 3), ("f3c22511f1f64a8e8eaf15af3e238c14", 1, 1)]]
    ck("L7 no other dataset shows drift vs author baseline (count+id level)", not other_mut, other_mut)
    R["datasets_public"] = [{"id": d["id"], "name": d["name"], "document_count": d["document_count"], "chunk_count": d["chunk_count"]} for d in ds]
    # per-doc chunk listing for target (GET only, proves 0 chunks at observation time)
    chunks = L.list_chunks(rf, TARGET_ID, docs[0]["id"]) if docs else []
    ck("L8 target doc chunk listing: 0 chunks at observation time", len(chunks) == 0, len(chunks))
except Exception as e:
    R["errors"].append({"type": type(e).__name__, "code": getattr(e, "code", ""), "msg": str(e)[:160]})
R["verdict"] = {"live_checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]],
                "all_pass": all(c["pass"] for c in R["checks"]) and not R["errors"]}
with open(HERE / "o" / "live_state_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps({"live_ok": R["verdict"]["all_pass"], "dataset_count": R.get("dataset_count"),
                  "failed": R["verdict"]["failed"], "errors": R["errors"], "observed_at": R["observed_at_utc"]}, ensure_ascii=False))
