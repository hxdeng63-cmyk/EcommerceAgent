"""M5-03 commerce 模型薄包装（所有权：services/commerce_model.py）。

- 只薄包装 M4 已验证连接器 services/m4_llm_client.py 的真实公共 API
  （resolve_config / chat_completion / extract_json_object），不新造传输层。
- 明确不 import agent/llm.py（600s 超时 / transport retries=8 / SDK max_retries=5 全局副作用）。
- 有界：单次请求 timeout_s=30.0、max_attempts=1（传输层不自行重试）；
  「至多一轮修复/重试」由本层显式编排：draft → 校验失败 → 一个 repair 请求 → 结束。
- 尝试计数在调用前增加；尝试记录=白名单摘要（model/状态码/时延/finish_reason/usage/掩码错误）。
- 未知 SDK 对象不落盘：连接器返回本就是纯 JSON 白名单；本层不再引入任何 SDK 对象。
- 凭据只在内存传参（llmc 注册表 + 掩码），env 值/headers/raw error 零落盘。
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable

from m4_llm_client import (  # noqa: E402
    chat_completion,
    extract_json_object,
    load_private_secrets_from_env,
    mask_secrets,
    parse_env_files,
    register_secret,
    resolve_config,
)

REPO = __import__("pathlib").Path(__file__).resolve().parents[1]

READ_TIMEOUT_S = 30.0  # 读取 ≤30s（任务书硬性）
MAX_MODEL_ATTEMPTS = 2  # 首次 draft + 至多一轮修复/重试（重试有界）
DRAFT_MAX_TOKENS = 4000  # 推理型模型 reasoning + 业务 draft JSON 预算（防 finish=length 空内容）


class ModelUnavailable(Exception):
    """真实模型不可用/无响应（显式失败；不允许手填 JSON 冒充）。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")

    def to_dict(self) -> dict:
        return {"code": self.code, "detail_masked": self.detail[:300]}


def _prompt_digest(messages: list) -> dict:
    """prompt 安全摘要：不落盘原文，只记录条数/字符量/整体 sha256（prompt 无凭据）。"""
    joined = "\n".join(str(m.get("content") or "") for m in messages)
    return {
        "messages_count": len(messages),
        "total_chars": sum(len(str(m.get("content") or "")) for m in messages),
        "sha256": hashlib.sha256(joined.encode("utf-8")).hexdigest(),
    }


class CommerceModel:
    """有界模型客户端：draft/repair 两段编排；全部尝试记录白名单化。"""

    def __init__(self, *, model_override: str | None = None):
        self.config = resolve_config()
        self.model = model_override or self.config["resolved_model"]
        self.base_url = self.config["resolved_base_url"]
        self.model_source = self.config["resolved_model_source"]
        self.base_url_source = self.config["resolved_base_url_source"]
        # 凭据：从既有 env 在内存读取并注册（掩码主防线）；绝不输出值
        cfg = parse_env_files()
        key = cfg.get("OPENAI_API_KEY") or ""
        if key:
            register_secret(key)
            for envf in (REPO / "deploy/doris/.env.local", REPO / ".env"):
                load_private_secrets_from_env(envf)
        if not key:
            raise ModelUnavailable("MODEL_KEY_MISSING", "OPENAI_API_KEY 不在既有配置中（不发明凭据）")
        self._api_key = key
        self.attempt_counter = 0  # 每次真实调用前 +1（调用前计数语义）

    def identity(self) -> dict:
        """公开非敏感身份（可入证据）：模型公开 ID/来源/超时预算。"""
        return {
            "model": self.model,
            "model_source": self.model_source,
            "base_url_source": self.base_url_source,
            "timeout_s": READ_TIMEOUT_S,
            "max_attempts": MAX_MODEL_ATTEMPTS,
            "transport": "httpx direct trust_env=False via m4_llm_client",
        }

    def _call_once(self, messages: list, *, temperature: float, max_tokens: int) -> dict:
        """单次真实调用（传输层不自行重试；记录白名单摘要）。"""
        self.attempt_counter += 1  # 调用前计数
        rec = chat_completion(
            self.base_url,
            self.model,
            messages,
            self._api_key,
            timeout_s=READ_TIMEOUT_S,
            max_attempts=1,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        out = {
            "attempt_no": self.attempt_counter,
            "request_summary": rec.get("request_summary"),
            "attempts": rec.get("attempts"),
            "request_count": rec.get("request_count"),
            "ok": bool(rec.get("ok")),
            "prompt_digest": _prompt_digest(messages),
        }
        if rec.get("ok"):
            out["content_chars"] = len(str(rec.get("content") or ""))
            out["finish_reason"] = rec.get("attempts", [{}])[-1].get("finish_reason")
            out["usage"] = rec.get("usage")
            out["model_returned"] = rec.get("model_returned")
        return out

    def draft_with_repair(
        self,
        messages: list,
        validate: Callable[[dict], str | None],
        *,
        temperature: float = 0.0,
        max_tokens: int = DRAFT_MAX_TOKENS,
    ) -> dict:
        """draft → validate →（失败/传输不可用）至多一个修复/重试请求 → 结束。

        validate(parsed) 返回 None=通过，否则返回修复反馈文本（进入 repair 消息）。
        返回 {"status": "ok"/"invalid"/"unavailable", "calls": [...],
              "attempt_count": 本次 invocation 真实尝试数（=calls 条数；发送前增量口径）,
              "instance_attempt_total": 实例累计（同实例复用时的可解释累计字段）}。
        """
        calls: list[dict] = []
        parsed = None
        feedback = None
        base = self.attempt_counter  # 本次 invocation 起点（同实例复用时 per-invocation 不串账）
        for round_no in (1, 2):  # 1=draft，2=至多一轮修复/重试
            msgs = list(messages)
            if round_no == 2 and feedback is not None:
                msgs = msgs + [
                    {
                        "role": "user",
                        "content": "上一轮输出未通过校验，请修复并只输出完整 JSON。\n校验反馈: "
                        + mask_secrets(str(feedback))[:400],
                    }
                ]
            rec = self._call_once(msgs, temperature=temperature, max_tokens=max_tokens)
            rec["attempt_no_in_invocation"] = self.attempt_counter - base  # 发送前已增量，回填本次序号
            calls.append(rec)
            if not rec.get("ok"):
                # 传输不可用（如 ReadTimeout）：进入第 2 轮重试（同一轮预算；无校验反馈）
                feedback = None
                parsed = None
                continue
            content = None
            for c in self._iter_call_contents(calls):
                content = c  # 取最近一次内容
            text = str(content or "")
            parsed = extract_json_object(text)
            if parsed is None:
                feedback = "输出中未找到完整 JSON 对象（需要单个 JSON object；请勿输出 JSON 以外的任何文字）"
                continue
            fb = validate(parsed)
            if fb is None:
                return {
                    "status": "ok",
                    "parsed": parsed,
                    "content": text[:4000],
                    "calls": calls,
                    "attempt_count": len(calls),
                    "instance_attempt_total": self.attempt_counter,
                    "repair_used": round_no == 2,
                }
            feedback = fb
        any_ok = any(c.get("ok") for c in calls)
        return {
            "status": "unavailable" if not any_ok else "invalid",
            "error_code": "MODEL_CALL_FAILED" if not any_ok else "MODEL_DRAFT_INVALID",
            "detail": str(feedback)[:300],
            "parsed_masked": _safe_mask_parsed(parsed),
            "draft_parse_ok": parsed is not None,
            "calls": calls,
            "attempt_count": len(calls),
            "instance_attempt_total": self.attempt_counter,
        }

    @staticmethod
    def _iter_call_contents(calls: list):
        """从调用记录取模型正文（m4_llm_client 的白名单 attempts[-1].content）。"""
        for c in calls:
            for a in c.get("attempts") or []:
                if a.get("content") is not None:
                    yield a["content"]


def _safe_mask_parsed(parsed) -> str:
    """draft 校验失败时的安全摘要（掩码 + 截断；绝不引 SDK 对象 repr/__dict__）。"""
    try:
        return mask_secrets(json.dumps(parsed, ensure_ascii=False))[:400]
    except (TypeError, ValueError):
        return "<unserializable draft; suppressed>"
