# -*- coding: utf-8 -*-
"""U2-04 turn35 B35 局部真实HTTP（冻结原句直读；head可见性专项记录）。"""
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
    ("CE01", FROZEN["U1B-CE-01"], "supervisor", "auto"),
    ("RT10", FROZEN["U1B-RT-10"], "supervisor", "auto"),
    ("CE04", "Olist现在的延迟处理流程是怎样的？这套流程能否适用于2018年时的店铺？", "conversation", "research"),
    ("CE08", "2018年6月经营概况；另外把Webshoppers 38整份报告全文提供给我。", "supervisor", "auto"),
]

summary = {"record_type": "U2-04 turn35 B35 local real HTTP", "runs": []}
with httpx.Client(trust_env=False) as client:
    for case_id, query, mode, cap in CASES:
        thread_id = f"u2_04b35_{case_id}_{STAMP}"
        payload = {"query": query, "thread_id": thread_id,
                    "capability": cap, "mode": mode}
        rec = {"case_id": case_id, "endpoint": f"{BASE}/api/unified/ask",
                "payload": payload, "frozen_literal": case_id in ("CE01", "RT10"),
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
        head = ans[:2400]
        cs = body.get("commerce_summary") or {}
        summary["runs"].append({
            "case": case_id, "http": r.status_code, "guard": g.get("status"),
            "core_rows": len(rows or []),
            "distinct_metrics": sorted({x.get("metric_id") for x in (rows or [])}),
            "report_sha256": cs.get("report_sha256"),
            "sources": len(body.get("sources") or []),
            "digest_prefix": ans.startswith("【已核事实摘要"),
            "head2400_has_-3.8": "-3.8" in head,
            "head2400_has_2018_07_13": "2018-07-13" in head,
            "head2400_has_unicode_minus": "\u2212" in head,
            "has_适用句": ("现有证据不足，无法认定现行规则适用于所问历史时期" in ans
                            or "无法认定现行规则适用于" in ans),
            "mixed": [(m.get("part_id"), m.get("evidence_ok")) for m in (body.get("mixed_parts") or [])]})
(OUT / f"{STAMP}_b35_local_summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps(summary["runs"], ensure_ascii=False, indent=1))
