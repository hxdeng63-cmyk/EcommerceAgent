# -*- coding: utf-8 -*-
"""U1-02 有界模型层（所有权：agent/unified/model.py，新文件）。

- UnifiedBoundedChatModel：独立有界 BaseChatModel（supervisor/knowledge/research
  聊天面）。沿用现有 provider/model/秘密读取方式（m4_llm_client.resolve_config /
  parse_env_files / register_secret / 掩码族），不复用旧 600s/多层重试实例；
  传输=自有 httpx 直连 trust_env=False，Timeout(read=30, connect=5)，单次尝试
  （无任何隐藏重试）；bind_tools 经 convert_to_openai_tool 标准实现（CommerceModel
  不具备 bind_tools 的结论来自 U1-00 P2 实证，本类与之无关）。
- BoundedChargedCommerceModel：冻结 services/commerce_model.CommerceModel 的子类
  （新模块内子类；冻结源字节零改动），复用既有 draft/repair 编排与单次传输，
  仅在每次真实传输前原子扣同一 TurnBudget 的 commerce_analysis:<child_task_id>
  复合桶（失败已扣不退=契约语义；BudgetExhausted 在 HTTP 前抛出，零传输）。
- 两条 HTTP 路径（本类与 Commerce Planner）都在真实发送前扣同一 turn 预算；
  MODEL_UNAVAILABLE（真实失败）与 BUDGET_EXHAUSTED（发起前拒绝）严格区分；
  每笔 HTTP 尝试与扣账逐笔可对账（http_attempts / charged_attempts）。
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any, ClassVar

import httpx
from langchain_core.callbacks import (AsyncCallbackManagerForLLMRun,
                                       CallbackManagerForLLMRun)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import ConfigDict, PrivateAttr

from pathlib import Path
import sys as _sys

_REPO = Path(__file__).resolve().parents[2]
for _p in (str(_REPO / "services"), str(_REPO)):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

from m4_llm_client import (auth_summary, mask_secrets, parse_env_files,  # noqa: F401
                            register_secret, resolve_config, sanitize_error)
from commerce_model import CommerceModel  # 冻结件只读导入（无循环依赖；字节零改动）

from agent.unified.budget import DeadlineExceeded  # noqa: F401  （导出面）
from agent.unified.contract import BudgetExhausted, TurnBudget

CONNECT_TIMEOUT_S = 5.0
READ_TIMEOUT_S = 30.0
# m4_llm_client 秘密注册一次性接线（与 CommerceModel 同法：env→内存注册，绝不输出值）
_CFG = resolve_config()
_ENV = parse_env_files()
_OPENAI_KEY = _ENV.get("OPENAI_API_KEY") or ""
if _OPENAI_KEY:
    register_secret(_OPENAI_KEY)


class ModelUnavailableError(Exception):
    """真实模型/传输失败（原因保留；不重标成功；已扣预算不退）。"""
    code = "MODEL_UNAVAILABLE"

    def __init__(self, detail: str = "", rec: dict | None = None):
        super().__init__(f"MODEL_UNAVAILABLE: {detail}")
        self.detail = detail
        self.rec = rec or {}


def to_openai_messages(messages) -> list[dict]:
    """按真实 OpenAI chat 协议序列化会话（NF6）：
    - assistant 保留 tool_calls（id/type/function.name/arguments）；
    - tool 消息保留 tool_call_id + name + content；
    - 同一 AI 响应多个 tool_calls 各自保留，后续请求逐条正确关联。"""
    out: list[dict] = []
    for m in messages:
        t = getattr(m, "type", "")
        content = m.content if isinstance(m.content, str) else str(m.content)
        if t == "system":
            out.append({"role": "system", "content": content})
        elif t == "human":
            out.append({"role": "user", "content": content})
        elif t == "ai":
            entry: dict[str, Any] = {"role": "assistant", "content": content}
            tcs = getattr(m, "tool_calls", None) or []
            if tcs:
                entry["tool_calls"] = [{
                    "id": str(tc.get("id") or ""),
                    "type": "function",
                    "function": {"name": str(tc.get("name") or ""),
                                  "arguments": json.dumps(tc.get("args") or {},
                                                           ensure_ascii=False)}}
                    for tc in tcs]
            out.append(entry)
        elif t == "tool":
            entry = {"role": "tool",
                      "tool_call_id": str(getattr(m, "tool_call_id", "") or ""),
                      "content": content}
            name = getattr(m, "name", None)
            if name:
                entry["name"] = str(name)
            out.append(entry)
        else:
            out.append({"role": "user", "content": content})
    return out


def bounded_post_chat(base_url: str, model: str, messages: list, api_key: str,
                      *, temperature: float = 0.0, max_tokens: int = 2000,
                      tools: list | None = None) -> dict:
    """单次真实 chat/completions（无重试；read≤30s connect≤5s；白名单摘要）。"""
    url = base_url.rstrip("/") + "/chat/completions"
    payload: dict[str, Any] = {"model": model, "messages": messages,
                                "temperature": temperature, "max_tokens": max_tokens}
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    rec: dict[str, Any] = {
        "url_path": "/chat/completions",
        "host": url.split("//", 1)[-1].split("/", 1)[0],
        "request_summary": {"model": model, "messages_count": len(messages),
                             "messages_total_chars": sum(len(str(m.get("content") or ""))
                                                          for m in messages),
                             "headers_whitelist": {"Content-Type": "application/json",
                                                    "Authorization": auth_summary(api_key)},
                             "tools_bound": len(tools or []),
                             "transport": "httpx direct trust_env=False "
                                           "Timeout(read=30,connect=5); attempts=1"},
        "attempts": [], "request_count": 1, "ok": False}
    secrets = [_OPENAI_KEY] if _OPENAI_KEY else []
    t0 = time.monotonic()
    try:
        with httpx.Client(trust_env=False,
                           timeout=httpx.Timeout(READ_TIMEOUT_S,
                                                  connect=CONNECT_TIMEOUT_S)) as client:
            resp = client.post(url, json=payload, headers=headers)
        latency = int((time.monotonic() - t0) * 1000)
        attempt = {"attempt": 1, "http_status": resp.status_code, "latency_ms": latency}
        if resp.status_code == 200:
            body = resp.json()
            choice = (body.get("choices") or [{}])[0]
            msg_obj = choice.get("message") or {}
            rec["ok"] = True
            attempt.update({"finish_reason": choice.get("finish_reason"),
                             "usage": body.get("usage"),
                             "model_returned": body.get("model")})
            rec["attempts"].append(attempt)
            rec["content"] = msg_obj.get("content")
            rec["tool_calls_raw"] = msg_obj.get("tool_calls") or []
            rec["usage"] = body.get("usage")
            rec["model_returned"] = body.get("model")
            return rec
        try:
            err_body = resp.json()
            msg_txt = str(err_body.get("error") or err_body.get("message") or "")
        except Exception:  # noqa: BLE001
            msg_txt = "<non-json body; suppressed>"
        attempt["error"] = mask_secrets(msg_txt, secrets)[:300]
        rec["attempts"].append(attempt)
    except Exception as e:  # noqa: BLE001 — 传输异常脱敏（类型/状态/host/path）
        rec["attempts"].append({"attempt": 1,
                                 "latency_ms": int((time.monotonic() - t0) * 1000),
                                 "error": sanitize_error(e, rec["host"],
                                                          "/chat/completions", secrets)})
    return rec


class UnifiedBoundedChatModel(BaseChatModel):
    """每角色一个实例；每笔 HTTP 前：①180s 截止检查（不计费、零HTTP）②TurnBudget 预扣
    （失败不退）。角色限 supervisor/business_knowledge/web_research。"""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    role: str
    budget: Any
    deadline: Any = None
    model_name: str = ""
    base_url: str = ""
    max_tokens: int = 2000
    temperature: float = 0.0
    http_attempts: list = []
    last_request_messages: list = []
    last_response: dict = {}
    responses: list = []
    _api_key: str = PrivateAttr(default="")
    _attempt_lock: Any = PrivateAttr(default=None)

    # NF4：逐笔 HTTP 记录类级登记表（持久化到证据的来源；条目为白名单摘要）
    ALL_HTTP_ATTEMPTS: ClassVar[list] = []

    def __init__(self, *, role: str, budget: TurnBudget, deadline=None,
                 model: str | None = None, base_url: str | None = None,
                 max_tokens: int = 2000, temperature: float = 0.0, **kw):
        if role not in ("supervisor", "business_knowledge", "web_research"):
            raise ValueError(f"unknown chat role for unified model: {role!r}")
        cfg_model = model or _CFG["resolved_model"]
        cfg_url = base_url or _CFG["resolved_base_url"]
        super().__init__(role=role, budget=budget, deadline=deadline,
                          model_name=cfg_model, base_url=cfg_url,
                          max_tokens=max_tokens, temperature=temperature, **kw)
        self._api_key = _OPENAI_KEY
        if not self._api_key:
            raise ModelUnavailableError("OPENAI_API_KEY 不在既有配置中（不发明凭据）")
        self._attempt_lock = threading.Lock()
        UnifiedBoundedChatModel.ALL_HTTP_ATTEMPTS.append(self.http_attempts)

    @property
    def _llm_type(self) -> str:
        return "u1-unified-bounded-chat"

    @property
    def identity(self) -> dict:
        return {"role": self.role, "model": self.model_name,
                 "base_url_source": _CFG["resolved_base_url_source"],
                 "read_timeout_s": READ_TIMEOUT_S, "connect_timeout_s": CONNECT_TIMEOUT_S,
                 "attempts_per_request": 1, "hidden_retries": False}

    def bind_tools(self, tools, **kwargs):
        from langchain_core.utils.function_calling import convert_to_openai_tool
        formatted = [convert_to_openai_tool(t) for t in tools]
        return self.bind(tools=formatted, **kwargs)

    def _generate(self, messages, stop=None,
                  run_manager: CallbackManagerForLLMRun | None = None,
                  **kwargs: Any) -> ChatResult:
        tools = kwargs.get("tools") or []
        if self.deadline is not None:
            self.deadline.before_request(what=f"chat:{self.role}")   # 截止检查：不计费、零HTTP
        self.budget.charge_chat(self.role)                            # 预扣：HTTP前；失败不退
        msgs = to_openai_messages(messages)                           # NF6：完整协议序列化
        self.last_request_messages = msgs                             # 白名单审计面（无凭据）
        rec = bounded_post_chat(self.base_url, self.model_name, msgs, self._api_key,
                                 temperature=self.temperature, max_tokens=self.max_tokens,
                                 tools=tools or None)
        with self._attempt_lock:
            self.http_attempts.append({
                "role": self.role, "ok": rec["ok"],
                "status": (rec["attempts"] or [{}])[0].get("http_status"),
                "latency_ms": (rec["attempts"] or [{}])[0].get("latency_ms"),
                "model": rec["request_summary"]["model"],
                "tools_bound": rec["request_summary"]["tools_bound"],
                "error_masked": (rec["attempts"] or [{}])[0].get("error")})
        if not rec["ok"]:
            raise ModelUnavailableError(
                str((rec["attempts"] or [{}])[0].get("error") or "transport failed")[:300], rec)
        msg_obj = AIMessage(content=str(rec.get("content") or ""))
        raw_calls = rec.get("tool_calls_raw") or []
        parsed = []
        for tc in raw_calls:
            fn = tc.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except ValueError:
                args = {"_unparsed": str(fn.get("arguments"))[:200]}
            parsed.append({"name": str(fn.get("name") or tc.get("name") or ""),
                            "args": args, "id": str(tc.get("id") or ""),
                            "type": "tool_call"})
        if parsed:
            msg_obj.tool_calls = parsed
        rec_response = {"content_head": str(msg_obj.content)[:200],
                          "content_chars": len(str(msg_obj.content)),
                          "tool_calls": [{"name": t["name"], "id": t["id"],
                                           "args_head": json.dumps(t["args"],
                                                                    ensure_ascii=False)[:200]}
                                           for t in parsed],
                          "finish_reason": (rec.get("attempts") or [{}])[0]
                              .get("finish_reason")}
        self.last_response = rec_response
        self.responses.append(rec_response)
        return ChatResult(generations=[ChatGeneration(message=msg_obj)])

    async def _agenerate(self, messages, stop=None,
                          run_manager: AsyncCallbackManagerForLLMRun | None = None,
                          **kwargs: Any) -> ChatResult:
        import asyncio
        return await asyncio.to_thread(self._generate, messages, stop, run_manager, **kwargs)


class BoundedChargedCommerceModel(CommerceModel):
    """Commerce Planner 面的有界扣账模型 rev2（继承冻结 CommerceModel；冻结源零改动）：
    - 复用冻结 draft/repair 编排（至多一轮修复；repair 同账）；
    - NF2：自有实际 HTTP 接缝（本方法内 httpx 直连，不再 super 到冻结
      chat_completion 的 connect30 合并超时）——单次尝试、connect<=5、
      read<=30 且随同 turn 剩余时间收敛（read=min(30, max(0.5, remaining)))；
    - 每笔真实 HTTP 前：①截止检查 ②原子预扣 commerce_analysis:<child_task_id>
      （BudgetExhausted 在发送前抛出，零传输零副作用；传输失败已扣不退）；
    - 逐笔脱敏 attempt 日志：started_at_utc/result/latency/http_status/role/
      turn_id/child_task_id/charged/attempt_counter——失败同样入账，可逐笔确认
      （不再以「≈8笔」口径替代）。"""

    ALL_ATTEMPT_LOGS: ClassVar[list] = []   # NF4：逐笔日志类级登记（证据持久化来源）

    def __init__(self, *, budget: TurnBudget, child_task_id: str, deadline=None,
                 model_override: str | None = None):
        super().__init__(model_override=model_override)
        self.budget = budget
        self.child_task_id = str(child_task_id)
        self.deadline = deadline
        self.charged_attempts = 0
        self.attempt_log: list[dict] = []
        self._charge_lock = threading.Lock()
        BoundedChargedCommerceModel.ALL_ATTEMPT_LOGS.append(self.attempt_log)

    def _remaining_read_timeout(self) -> float:
        if self.deadline is None:
            return READ_TIMEOUT_S
        rem = self.deadline.remaining_s()
        return max(0.5, min(READ_TIMEOUT_S, rem))

    def _call_once(self, messages: list, *, temperature: float, max_tokens: int) -> dict:
        started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        # ① 截止检查（不计费、零 HTTP）
        if self.deadline is not None:
            self.deadline.before_request(what="chat:commerce_analysis")
        # ② 原子预扣（发送前；BudgetExhausted 零传输零副作用）
        self.budget.charge_chat("commerce_analysis", child_task_id=self.child_task_id)
        with self._charge_lock:
            self.charged_attempts += 1
            self.attempt_counter += 1
        attempt_no = self.attempt_counter
        read_to = self._remaining_read_timeout()
        url = self.base_url.rstrip("/") + "/chat/completions"
        payload = {"model": self.model, "messages": messages,
                    "temperature": temperature, "max_tokens": max_tokens}
        headers = {"Content-Type": "application/json",
                    "Authorization": f"Bearer {self._api_key}"}
        rec: dict[str, Any] = {
            "attempt_no": attempt_no,
            "request_summary": {"model": self.model, "messages_count": len(messages),
                                 "messages_total_chars": sum(len(str(m.get("content") or ""))
                                                              for m in messages),
                                 "timeout_read_s": round(read_to, 2),
                                 "timeout_connect_s": CONNECT_TIMEOUT_S,
                                 "transport": "httpx direct trust_env=False (own seam); attempts=1"},
            "attempts": [], "request_count": 1, "ok": False,
            "role": "commerce_analysis", "turn_id": self.budget.turn_id,
            "child_task_id": self.child_task_id, "charged": True,
            "started_at_utc": started}
        t0 = time.monotonic()
        try:
            with httpx.Client(trust_env=False,
                               timeout=httpx.Timeout(read_to,
                                                      connect=CONNECT_TIMEOUT_S)) as client:
                resp = client.post(url, json=payload, headers=headers)
            latency = int((time.monotonic() - t0) * 1000)
            attempt = {"attempt": attempt_no, "http_status": resp.status_code,
                        "latency_ms": latency}
            if resp.status_code == 200:
                body = resp.json()
                choice = (body.get("choices") or [{}])[0]
                msg_obj = choice.get("message") or {}
                rec["ok"] = True
                attempt.update({"content": msg_obj.get("content"),
                                 "finish_reason": choice.get("finish_reason"),
                                 "usage": body.get("usage"),
                                 "model_returned": body.get("model")})
                rec["attempts"].append(attempt)
                rec["content"] = msg_obj.get("content")
                rec["usage"] = body.get("usage")
                rec["model_returned"] = body.get("model")
                rec["result"] = "ok"
                self.attempt_log.append(dict(rec))
                return rec
            try:
                err_body = resp.json()
                msg_txt = str(err_body.get("error") or err_body.get("message") or "")
            except Exception:  # noqa: BLE001
                msg_txt = "<non-json body; suppressed>"
            attempt["error"] = mask_secrets(msg_txt, [_OPENAI_KEY])[:300]
            rec["attempts"].append(attempt)
            rec["result"] = "http_error"
        except Exception as e:  # noqa: BLE001 — 传输异常脱敏（类型/状态/host/path）
            rec["attempts"].append({"attempt": attempt_no,
                                     "latency_ms": int((time.monotonic() - t0) * 1000),
                                     "error": sanitize_error(e, url.split("//", 1)[-1]
                                                              .split("/", 1)[0],
                                                              "/chat/completions",
                                                              [_OPENAI_KEY])})
            rec["result"] = "transport_error"
        self.attempt_log.append(dict(rec))
        return rec
