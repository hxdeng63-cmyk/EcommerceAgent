# -*- coding: utf-8 -*-
"""D01 上游最小任务（smoke）：真实模型调用 → Markdown 产物。

纪律：
  - 输入为固定非敏感文本；凭据仅运行时读 .env，绝不打印/落盘。
  - 成功判据 = HTTP 200 + choices[0].message.content 非空 + usage 存在（仅 import API 不算成功）。
  - 产物：docs/implementation/D01/upstream_smoke_result.md + upstream_smoke_log.json（无凭据）。
用法：.venv-commerce/Scripts/python.exe scripts/smoke/upstream_smoke.py
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import requests

REPO = Path(__file__).resolve().parents[2]
OUTD = REPO / "docs" / "implementation" / "D01"
OUTD.mkdir(parents=True, exist_ok=True)


def load_env() -> dict:
    env = {}
    for line in (REPO / ".env").read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


PROMPT_USER = "用不超过80个汉字说明：delivered 口径下『交付订单数』指标的业务含义与统计边界。"
SYSTEM = "你是 CommerceAgent 数据助手，回答必须简洁、准确、不引入未提供的信息。"


def main() -> int:
    env = load_env()
    base = (env.get("OPENAI_BASE_URL") or "").rstrip("/")
    if base.endswith("/chat/completions"):
        endpoint = base
    else:
        endpoint = base + "/chat/completions"
    model = env.get("LLM_QWEN_MAX") or env.get("LLM_MODEL") or ""
    key = env.get("OPENAI_API_KEY") or ""
    if not (base and key and model):
        print("MISSING_ENV: OPENAI_BASE_URL/OPENAI_API_KEY/LLM_QWEN_MAX",
              file=sys.stderr)
        return 2

    payload = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": PROMPT_USER}],
        "temperature": 0.2,
        "max_tokens": 800,
    }
    t0 = time.time()
    resp = requests.post(endpoint, json=payload,
                          headers={"Authorization": f"Bearer {key}",
                                    "Content-Type": "application/json"},
                          timeout=120)
    latency = round(time.time() - t0, 2)
    ok_http = resp.status_code == 200
    body = {}
    try:
        body = resp.json()
    except Exception:
        pass
    content = ""
    try:
        content = body["choices"][0]["message"]["content"]
    except Exception:
        pass
    usage = body.get("usage") or {}
    ch0 = (body.get("choices") or [{}])[0]
    reasoning_len = len(str((ch0.get("message") or {}).get("reasoning_content") or ""))
    success = bool(ok_http and content.strip() and usage)
    host = urlparse(base).netloc

    log = {
        "executed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "endpoint_host": host,          # 仅主机名，不含 key/path 之外的敏感信息
        "endpoint_path": urlparse(endpoint).path,
        "model": model,
        "http_status": resp.status_code,
        "latency_seconds": latency,
        "usage": usage,
        "finish_reason": ch0.get("finish_reason"),
        "reasoning_content_chars": reasoning_len,
        "model_note": "上游为推理型模型（reasoning 先行）；max_tokens 需覆盖推理+正文",
        "prompt_sha256": hashlib.sha256((SYSTEM + PROMPT_USER).encode("utf-8")).hexdigest(),
        "output_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "output_chars": len(content),
        "engine": "python-requests（.venv-commerce）",
        "success": success,
        "success_rule": "HTTP 200 + choices[0].message.content 非空 + usage 存在",
        "note": "凭据仅运行时读取 .env，未打印未落盘",
    }
    (OUTD / "upstream_smoke_log.json").write_text(
        json.dumps(log, indent=1, ensure_ascii=False), encoding="utf-8")

    md = [
        "# D01 上游最小任务产物（真实模型调用）",
        "",
        f"- 执行时刻：{log['executed_at']}；模型：`{model}`；端点主机：`{host}`；延迟：{latency}s",
        f"- HTTP {resp.status_code}；usage：{json.dumps(usage, ensure_ascii=False)}；"
        f"输出 sha256：`{log['output_sha256']}`",
        "",
        "## 固定输入（非敏感）",
        "",
        f"- system：{SYSTEM}",
        f"- user：{PROMPT_USER}",
        "",
        "## 模型输出（原文）",
        "",
        content.strip(),
        "",
        "---",
        "",
        f"success={success}（判据：{log['success_rule']}）；本文件由真实调用生成，非模板。",
    ]
    (OUTD / "upstream_smoke_result.md").write_text("\n".join(md), encoding="utf-8")
    print(f"success={success} http={resp.status_code} chars={len(content)} model={model}")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
