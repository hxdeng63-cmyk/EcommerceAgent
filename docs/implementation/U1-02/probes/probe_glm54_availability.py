# -*- coding: utf-8 -*-
"""turn10 第一步探测（只读探测脚本；零生产代码改动；单次尝试 read<=30s）。

① 短请求确认 glm-5.4 可用；② 真实 commerce planner 9.1k prompt（v3 模板+真实
capability_context，与生产 plan_question 同构）经 glm-5.4 单次传输，30s 内是否
返回 200+JSON。结果 JSON 落本目录 evidence/。不打印任何凭据。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from m4_llm_client import (chat_completion, extract_json_object,
                            parse_env_files, register_secret, resolve_config)

OUT = Path(__file__).resolve().parent / "evidence" / "glm54_probe_result.json"
CFG = resolve_config()
BASE_URL = CFG["resolved_base_url"]
_cfg = parse_env_files()
KEY = _cfg.get("OPENAI_API_KEY") or ""
if KEY:
    register_secret(KEY)
MODEL = "glm-5.3-flash"
CAND = "glm-5.4"
READ_S = 30.0


def main() -> int:
    t0 = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    result: dict = {"record_type": "turn10 glm-5.4 availability probe (single attempt, read<=30s)", "started_at_utc": t0}

    # ① 短请求可用性
    t = time.monotonic()
    short = chat_completion(BASE_URL, CAND,
                             [{"role": "user", "content": "只回答两个字：可用"}],
                             KEY, timeout_s=READ_S, max_attempts=1,
                             temperature=0.0, max_tokens=16)
    short_s = round(time.monotonic() - t, 2)
    result["step1_short"] = {"ok": bool(short.get("ok")),
                              "status": (short.get("attempts") or [{}])[0].get("http_status"),
                              "latency_s": short_s,
                              "model_returned": short.get("model_returned"),
                              "error": (short.get("attempts") or [{}])[0].get("error")}
    print(json.dumps({"step1": result["step1_short"]}, ensure_ascii=False))
    if not short.get("ok"):
        result["verdict"] = "UNAVAILABLE"
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 1

    # ② 真实 commerce planner 9.1k prompt（生产同构消息构造）
    from commerce_planner_policy_v3 import build_v3_planner
    import commerce_knowledge as _ck
    try:
        knowledge = _ck.CommerceKnowledge()
    except Exception:  # noqa: BLE001
        knowledge = None
    planner = build_v3_planner(knowledge=knowledge)
    question = "2018年6月经营情况如何？"
    counters = planner._counters()
    kb_block, _prov = planner._kb_block(question, counters)
    context = planner.capability_context(kb_block)
    system = planner.prompt_template.replace("{capability_context}", context)
    messages = [{"role": "system", "content": system},
                 {"role": "user", "content": question}]
    total_chars = sum(len(str(m.get("content") or "")) for m in messages)
    result["step2_prompt"] = {"messages_count": len(messages), "total_chars": total_chars,
                               "sha256": hashlib.sha256(
                                   json.dumps(messages, ensure_ascii=False).encode()
                               ).hexdigest()}
    t = time.monotonic()
    long = chat_completion(BASE_URL, CAND, messages, KEY, timeout_s=READ_S,
                            max_attempts=1, temperature=0.0, max_tokens=4000)
    long_s = round(time.monotonic() - t, 2)
    content = str(long.get("content") or "")
    parsed = extract_json_object(content) if long.get("ok") else None
    validate_fb = planner._validate_draft(parsed) if parsed is not None else "NO_JSON"
    result["step2_real_prompt"] = {"ok": bool(long.get("ok")),
                                    "status": (long.get("attempts") or [{}])[0].get("http_status"),
                                    "latency_s": long_s,
                                    "model_returned": long.get("model_returned"),
                                    "finish_reason": (long.get("attempts") or [{}])[0].get("finish_reason"),
                                    "content_chars": len(content),
                                    "json_parsed": parsed is not None,
                                    "draft_validate_feedback": (validate_fb or None) if isinstance(validate_fb, str) else validate_fb,
                                    "error": (long.get("attempts") or [{}])[0].get("error"),
                                    "usage": long.get("usage")}
    ok2 = bool(long.get("ok")) and parsed is not None and long_s < READ_S
    result["step2_real_prompt"]["within_30s_valid_json"] = ok2
    # ③ 对照：同一 prompt 在 glm-5.3-flash 上的现状（如 ReadTimeout 则如实记录）
    t = time.monotonic()
    base = chat_completion(BASE_URL, MODEL, messages, KEY, timeout_s=READ_S,
                            max_attempts=1, temperature=0.0, max_tokens=4000)
    base_s = round(time.monotonic() - t, 2)
    result["step3_baseline_5_3flash"] = {"ok": bool(base.get("ok")),
                                          "latency_s": base_s,
                                          "error": (base.get("attempts") or [{}])[0].get("error")}
    result["verdict"] = "AVAILABLE_AND_FAST" if ok2 else "CANDIDATE_UNFIT"
    result["finished_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"step2": {k: result["step2_real_prompt"].get(k) for k in
                                 ("ok", "status", "latency_s", "json_parsed",
                                  "within_30s_valid_json", "error")},
                       "baseline_5_3flash": result["step3_baseline_5_3flash"],
                       "verdict": result["verdict"]}, ensure_ascii=False))
    return 0 if result["verdict"] == "AVAILABLE_AND_FAST" else 1


if __name__ == "__main__":
    sys.exit(main())
