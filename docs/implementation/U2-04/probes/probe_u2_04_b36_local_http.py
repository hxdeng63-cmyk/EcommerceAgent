# -*- coding: utf-8 -*-
"""U2-04 turn36 B36 局部真实HTTP（冻结原句直读；RT08/RT10/CE05/CE07/CE01+CE04）。"""
import json
import sys
import time
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[4]
cases = json.loads((REPO / "evaluation/unified/cases/cases.json").read_text(encoding="utf-8"))
lst = cases if isinstance(cases, list) else cases.get("cases")
FROZEN = {x["case_id"]: x["turns"][0]["request"] for x in lst}

BASE = "http://127.0.0.1:8774"
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
STAMP = time.strftime("%Y%m%dT%H%M%S", time.gmtime())

CASES = [
    ("RT08", FROZEN["U1B-RT-08"], "conversation", "research"),
    ("RT10", FROZEN["U1B-RT-10"], "supervisor", "auto"),
    ("CE05", FROZEN["U1B-CE-05"], "conversation", "research"),
    ("CE07", FROZEN["U1B-CE-07"], "conversation", "research"),
    ("CE01", FROZEN["U1B-CE-01"], "supervisor", "auto"),
    ("CE04", FROZEN["U1B-CE-04"], "conversation", "research"),
]

summary = {"record_type": "U2-04 turn36 B36 local real HTTP", "runs": []}
with httpx.Client(trust_env=False) as client:
    for case_id, query, mode, cap in CASES:
        thread_id = f"u2_04b36_{case_id}_{STAMP}"
        payload = {"query": query, "thread_id": thread_id,
                    "capability": cap, "mode": mode}
        rec = {"case_id": case_id, "endpoint": f"{BASE}/api/unified/ask",
                "payload": payload, "frozen_literal": True,
                "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        r = client.post(f"{BASE}/api/unified/ask", json=payload, timeout=220.0)
        rec["http_status"] = r.status_code
        body = r.json()
        rec["response_body"] = body
        (OUT / f"{STAMP}_{case_id}.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        g = body.get("guard") or {}
        core = g.get("core_numbers") or []
        rows = core.get("rows") if isinstance(core, dict) else core
        ans = str(body.get("answer") or "")
        cs = body.get("commerce_summary") or {}
        summary["runs"].append({
            "case": case_id, "http": r.status_code, "guard": g.get("status"),
            "core_rows": len(rows or []),
            "distinct_metrics": sorted({x.get("metric_id") for x in (rows or [])}),
            "report_sha256": cs.get("report_sha256"),
            "sources": len(body.get("sources") or []),
            "local": [s.get("doc_id") for s in (body.get("sources") or [])
                       if s.get("kind") == "local_verified"],
            "has_23.6": "23.6" in ans, "has_23600": "23600" in ans,
            "has_-3.8": "-3.8" in ans, "has_2018_07_13": "2018-07-13" in ans,
            "unavail_codes": [u.get("status_code") for u in (g.get("unavailable") or [])],
            "insufficient_ce07": ("证据不足，无法核实" in ans)})
(OUT / f"{STAMP}_b36_local_summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps(summary["runs"], ensure_ascii=False, indent=1))
