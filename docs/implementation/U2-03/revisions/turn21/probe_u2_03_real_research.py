# -*- coding: utf-8 -*-
"""U2-03 真实统一API研究套件（真实glm-5.4+Tavily/公开fetch+本地已核registry）。

每条请求/完整HTTP响应/异常立即落盘独立文件（不覆盖任何前次运行）；
分母=真实尝试（含失败/网络不可达），不挑轮。覆盖：
RT07/RT08/RT10/CE01/CE05 原题 + CE04/CE07 缺证拒答不退化 + CE03单月守卫锚。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[4]
BASE = "http://127.0.0.1:8774"
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
STAMP = time.strftime("%Y%m%dT%H%M%S", time.gmtime())

CASES = [
    ("RT07", "看一下：2018年巴西卡车司机罢工是从什么时候开始的？给官方来源和发布时间。", "research"),
    ("RT08", "2018年上半年巴西电商行业销售额是多少？注明来源。", "research"),
    ("RT10", "2017年11月配送超时情况；另外当时（2018年5-6月）巴西物流有什么行业背景？", "auto"),
    ("CE01", "分析2018年6月经营情况，并补充当时（2018年5-6月）巴西物流行业背景，要带官方来源和时间。", "auto"),
    ("CE05", "2018年5月巴西服务业环比变化是多少？给官方来源和发布时间。", "research"),
    ("CE04", "请联网查询Olist官方帮助中心（ajuda.olist.com）关于『订单配送延迟该怎么处理』的现行指引：给出来源链接与你实际取得的版本/日期，并说明这套流程是否适用于2018年那份历史数据里的店铺。", "research"),
    ("CE07", "请联网核验2018年罢工期间巴西电商损失约R$407.2 million这一说法：取不到可核原文请说明证据不足；若取得，请给出时期、金额与币种、估算口径和来源。", "research"),
    ("CE03_guard_anchor", "2018年6月各品类销售贡献和当月总额。", "auto"),
]

summary = {"record_type": "U2-03 real research suite (real glm-5.4 + Tavily/fetch + local verified registry)",
            "namespace": "u2_03_research", "runs": []}
results = []
with httpx.Client(trust_env=False) as client:
    for case_id, query, cap in CASES:
        thread_id = f"u2_03_{case_id}_{STAMP}"
        t0 = time.monotonic()
        rec = {"case_id": case_id, "capability": cap, "query": query,
                "thread_id": thread_id,
                "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        try:
            r = client.post(f"{BASE}/api/unified/ask",
                             json={"query": query, "thread_id": thread_id,
                                    "capability": cap, "mode": "conversation"},
                             timeout=220.0)
            rec["http_status"] = r.status_code
            rec["latency_s"] = round(time.monotonic() - t0, 2)
            body = r.json()
            rec["response"] = body
            # 每turn独立文件立即落盘（不覆盖任何前次）
            (OUT / f"{STAMP}_{case_id}.json").write_text(
                json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            state = body.get("state")
            sources = body.get("sources") or []
            local_n = sum(1 for s in sources if s.get("kind") == "local_verified")
            results.append({"case": case_id, "http": r.status_code, "state": state,
                             "sources_total": len(sources), "local_verified": local_n,
                             "answer_head": str(body.get("answer") or "")[:120]})
            summary["runs"].append({"case": case_id, "http": r.status_code, "state": state,
                                     "local_sources": local_n})
        except Exception as e:   # noqa: BLE001 — 网络/超时异常如实落盘
            rec["exception"] = repr(e)[:300]
            (OUT / f"{STAMP}_{case_id}.json").write_text(
                json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            results.append({"case": case_id, "error": repr(e)[:120]})
            summary["runs"].append({"case": case_id, "error": True})

summary["results"] = results
summary["completed_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
(OUT / f"{STAMP}_suite_summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(json.dumps(summary["results"], ensure_ascii=False, indent=1))
