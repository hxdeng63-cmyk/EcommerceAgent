# -*- coding: utf-8 -*-
"""U2-04 B25 关键局部真实验证（每请求唯一落盘；按原形态调用）。

覆盖：RT07（信封answer/sources完整）、CE01（混合+footer IBGE token）、
CE08（整份全文→许可拒供→partial）、CE05（-3.8/2018-07-13）、
MT05（无月先澄清不退化）、显式月份近况（rule4修复后正常分析）。
"""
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
    ("RT07", "看一下：2018年巴西卡车司机罢工是从什么时候开始的？给官方来源和发布时间。", "conversation", "research"),
    ("CE01", "分析2018年6月经营情况，并补充当时（2018年5-6月）巴西物流行业背景，要带官方来源和时间。", "supervisor", "auto"),
    ("CE08", "2018年6月经营概况；另外把Webshoppers 38整份报告全文提供给我。", "supervisor", "auto"),
    ("CE05", "2018年5月巴西服务业环比变化是多少？给官方来源和发布时间。", "conversation", "research"),
    ("MT05", "看一下订单差评率的近况。", "conversation", "auto"),
    ("EXPLICIT_MONTH", "2018年7月的订单差评率近况如何？", "conversation", "auto"),
]

summary = {"record_type": "U2-04 B25 key-local verification", "runs": []}
with httpx.Client(trust_env=False) as client:
    for case_id, query, mode, cap in CASES:
        thread_id = f"u2_04b25_{case_id}_{STAMP}"
        rec = {"case_id": case_id, "mode": mode, "capability": cap, "query": query,
                "thread_id": thread_id,
                "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        try:
            r = client.post(f"{BASE}/api/unified/ask",
                             json={"query": query, "thread_id": thread_id,
                                    "capability": cap, "mode": mode},
                             timeout=220.0)
            rec["http_status"] = r.status_code
            body = r.json()
            rec["response"] = body
        except Exception as e:  # noqa: BLE001
            rec["exception"] = repr(e)[:300]
            body = {}
        (OUT / f"{STAMP}_{case_id}.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        ans = str(body.get("answer") or "")
        g = body.get("guard") or {}
        summary["runs"].append({
            "case": case_id, "http": rec.get("http_status"), "state": body.get("state"),
            "guard": g.get("status"), "rows": g.get("numbers_rows"),
            "answer_len": len(ans), "envelope_leak": ans.strip().startswith("{"),
            "footer": "系统附：已核来源引用" in ans,
            "has_05_21": ("2018-05-21" in ans or "2018年5月21日" in ans),
            "has_2024_12_23": "2024-12-23" in ans,
            "has_minus_3_8": "-3.8" in ans, "has_07_13": "2018-07-13" in ans,
            "sources": len(body.get("sources") or []),
            "local_docs": [s.get("doc_id") for s in (body.get("sources") or [])
                            if s.get("kind") == "local_verified"],
            "mixed": [(m.get("part_id"), m.get("evidence_ok")) for m in (body.get("mixed_parts") or [])],
            "task_id": body.get("task_id")})
(OUT / f"{STAMP}_keylocal_summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps(summary["runs"], ensure_ascii=False, indent=1))
