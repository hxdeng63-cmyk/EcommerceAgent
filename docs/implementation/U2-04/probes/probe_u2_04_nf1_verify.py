# -*- coding: utf-8 -*-
"""U2-04 NF1 最小真实验证：CE01 supervisor（结构化sources与子步骤同源）+RT07兼容。"""
import json
import sys
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8774"
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
STAMP = time.strftime("%Y%m%dT%H%M%S", time.gmtime())

CASES = [
    ("CE01_nf1", "supervisor", "auto",
     "分析2018年6月经营情况，并补充当时（2018年5-6月）巴西物流行业背景，要带官方来源和时间。"),
    ("RT07_compat", "conversation", "research",
     "看一下：2018年巴西卡车司机罢工是从什么时候开始的？给官方来源和发布时间。"),
]

summary = {"record_type": "U2-04 NF1 minimal verification (structured sources passthrough)", "runs": []}
with httpx.Client(trust_env=False) as client:
    for case_id, mode, cap, query in CASES:
        thread_id = f"u2_04_{case_id}_{STAMP}"
        rec = {"case_id": case_id, "mode": mode, "capability": cap, "query": query,
                "thread_id": thread_id,
                "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        r = client.post(f"{BASE}/api/unified/ask",
                         json={"query": query, "thread_id": thread_id,
                                "capability": cap, "mode": mode},
                         timeout=220.0)
        rec["http_status"] = r.status_code
        body = r.json()
        rec["response"] = body
        (OUT / f"{STAMP}_{case_id}.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        sources = body.get("sources") or []
        summary["runs"].append({
            "case": case_id, "http": r.status_code, "state": body.get("state"),
            "mode": body.get("mode"), "routed": body.get("routed"),
            "answer_len": len(str(body.get("answer") or "")),
            "sources": len(sources),
            "local_docs": [s.get("doc_id") for s in sources if s.get("kind") == "local_verified"],
            "has_sha": any(s.get("content_sha256") for s in sources),
            "guard": {k: (body.get("guard") or {}).get(k) for k in ("status", "numbers_rows")},
            "task_id": body.get("task_id")})
(OUT / f"{STAMP}_nf1_summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps(summary["runs"], ensure_ascii=False, indent=1))
