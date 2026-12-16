# -*- coding: utf-8 -*-
"""U2-03 混合案复跑（root原形态：mode=supervisor+capability=auto；独立落盘不覆盖）。"""
import json
import sys
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8774"
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
STAMP = time.strftime("%Y%m%dT%H%M%S", time.gmtime())

MIXED = [
    ("RT10", "2017年11月配送超时情况；另外当时（2018年5-6月）巴西物流有什么行业背景？"),
    ("CE01", "分析2018年6月经营情况，并补充当时（2018年5-6月）巴西物流行业背景，要带官方来源和时间。"),
]

summary = {"record_type": "U2-03 mixed-case rerun (mode=supervisor per formal original)", "runs": []}
with httpx.Client(trust_env=False) as client:
    for case_id, query in MIXED:
        thread_id = f"u2_03_{case_id}_sup_{STAMP}"
        rec = {"case_id": case_id, "mode": "supervisor", "capability": "auto",
                "query": query, "thread_id": thread_id,
                "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        try:
            r = client.post(f"{BASE}/api/unified/ask",
                             json={"query": query, "thread_id": thread_id,
                                    "capability": "auto", "mode": "supervisor"},
                             timeout=220.0)
            rec["http_status"] = r.status_code
            body = r.json()
            rec["response"] = body
            (OUT / f"{STAMP}_{case_id}_sup.json").write_text(
                json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            sources = body.get("sources") or []
            summary["runs"].append({"case": case_id, "http": r.status_code,
                                     "state": body.get("state"),
                                     "routed": body.get("routed"),
                                     "mode": body.get("mode"),
                                     "answer_len": len(str(body.get("answer") or "")),
                                     "sources": len(sources)})
        except Exception as e:  # noqa: BLE001
            rec["exception"] = repr(e)[:300]
            (OUT / f"{STAMP}_{case_id}_sup.json").write_text(
                json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            summary["runs"].append({"case": case_id, "error": repr(e)[:120]})
(OUT / f"{STAMP}_mixed_rerun_summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps(summary["runs"], ensure_ascii=False, indent=1))
