# -*- coding: utf-8 -*-
"""U2-04 turn30 R4 真实HTTP验证（冻结原句直读cases.json；完整记录endpoint/payload/
status/UTC/body；唯一namespace）。"""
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
    ("RT07", "看一下：2018年巴西卡车司机罢工是从什么时候开始的？给官方来源和发布时间。", "conversation", "research"),
    ("CE08", "2018年6月经营概况；另外把Webshoppers 38整份报告全文提供给我。", "supervisor", "auto"),
]

summary = {"record_type": "U2-04 turn30 R4 real HTTP（冻结原句；完整记录）", "runs": []}
with httpx.Client(trust_env=False) as client:
    for case_id, query, mode, cap in CASES:
        thread_id = f"u2_04b30_{case_id}_{STAMP}"
        payload = {"query": query, "thread_id": thread_id,
                    "capability": cap, "mode": mode}
        rec = {"case_id": case_id, "endpoint": f"{BASE}/api/unified/ask",
                "payload": payload, "mode": mode, "capability": cap,
                "frozen_literal_source": "evaluation/unified/cases/cases.json" if case_id in ("CE01", "RT10") else "probe-local",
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
            "report_sha256": cs.get("report_sha256"),
            "result_ref": cs.get("result_ref"),
            "sources": len(body.get("sources") or []),
            "footer": "系统附：已核来源引用" in ans,
            "has_-3.8": "-3.8" in ans, "has_07_13": "2018-07-13" in ans,
            "has_904": "904" in ans, "has_7288": "7288" in ans,
            "has_0.1240": ("0.1240" in ans or "0.1240395170" in ans),
            "mixed": [(m.get("part_id"), m.get("evidence_ok")) for m in (body.get("mixed_parts") or [])],
            "error": (body.get("error") or {}).get("code"),
            "budget_attempts": body.get("budget_attempts")})
(OUT / f"{STAMP}_r4_summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps(summary["runs"], ensure_ascii=False, indent=1))
