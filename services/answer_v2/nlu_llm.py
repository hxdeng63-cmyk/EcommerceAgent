"""Layer 3A: Bounded LLM NLU Slot Extractor (`glm-5.4` via V1 `agent/unified/model.py`).

Security & Cost Invariants:
1. NEVER called before identity authentication and pre-execution role authorization pass!
2. ONLY called when L1/L2 deterministic rules cannot classify with high confidence
   (e.g. unfamiliar colloquial enterprise questions like "咱们厂有多少全职员工？" or
   "上季度市场投放费用率是多少？").
3. Single bounded HTTP call (`attempts=1`, zero hidden retries, `trust_env=False`,
   `connect<=5s`, `read<=12s`) reusing V1 `agent/unified/model.py` (`resolve_config`,
   `parse_env_files`, `register_secret`, `mask_secrets`, `auth_summary`).
4. Zero global `os.environ` mutation!
5. LLM output is strictly parsed as JSON and validated by deterministic code against:
   - Registry20 metric whitelist (`M01`..`M20`)
   - Category regex & Principal RBAC allowlist
   - LLM NEVER calculates or fabricates numbers.
6. Any timeout / transport / JSON error gracefully falls back to L1/L2 deterministic rules.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

from services.answer_v2.execution import call_if_active
from services.answer_v2.permissions import ALL_METRICS
from services.answer_v2.providers.request_transport import RequestTransport

_VALID_INTENTS = frozenset(
    {
        "warehouse_metric",
        "knowledge_concept",
        "unsupported_enterprise_fact",
        "out_of_scope",
        "clarify",
        "hybrid",
    }
)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CATEGORY_SLUG_RE = re.compile(r"^(?:UNKNOWN|[a-z0-9_]{1,64})$")

_SYSTEM_PROMPT = """你是电商数据分析系统的意图与槽位分类器（只做语义理解，不计算任何数字、不编造任何事实）。
当前数仓（Olist 2016-09 至 2018-08）仅包含 20 项已认证电商指标（M01 商品销售额、M02 有效订单数、M03 商品件数、M04 客单价、M05 支付金额、M06 运费、M07 订单取消率、M08 独立客户数、M09 观测复购率、M10 销售环比、M11 品类销售贡献、M12 平均配送时长、M13 配送超时率、M14 准时交付率、M15 代表评分均值、M16 订单差评率、M17 差评记录占比、M18 支付类型份额、M19 投诉主题份额、M20 评论覆盖率），以及 RAGFlow 电商概念/口径知识库。

请仅输出一个严格合法的 JSON 对象（不要输出 Markdown 代码块或任何多余文字），包含以下字段：
{
  "intent_type": "warehouse_metric | knowledge_concept | unsupported_enterprise_fact | out_of_scope | clarify | hybrid",
  "metric_code": "M01..M20 或 null",
  "categories": ["olist英文品类slug，如无则空数组"],
  "start": "YYYY-MM-DD 或 null",
  "end": "YYYY-MM-DD（右开）或 null",
  "is_enterprise_unsupported_fact": true/false,
  "unsupported_topic": "若问的是企业内部未建库事实（如全职员工数、工厂人数、市场投放费用率、毛利率、融资、高管、总部等），用简短中文概括主题；否则 null",
  "asks_company_actual_value": true/false,
  "asks_concept_definition": true/false,
  "reasoning": "不超过40字中文理由"
}

特别注意：
1. 若用户以口语询问公司/工厂/企业内部未在电商订单数仓中的经营、人力、财务、营销投放事实（如“咱们厂有多少全职员工？”、“上季度市场投放费用率是多少？”、“公司毛利率多少？”），必须设 intent_type="unsupported_enterprise_fact", is_enterprise_unsupported_fact=true, asks_company_actual_value=true, asks_concept_definition=false。
2. 若用户问概念定义/计算口径/公式（如“什么是复购率”），设 intent_type="knowledge_concept", asks_concept_definition=true, asks_company_actual_value=false。
3. 若用户问具体业务实际数值，绝不能误判为纯概念定义。
"""


@dataclass(frozen=True)
class NluLlmSlotResult:
    ok: bool
    used_llm: bool
    intent_type: str = "clarify"
    metric_code: str | None = None
    categories: tuple[str, ...] = ()
    start: str | None = None
    end: str | None = None
    is_enterprise_unsupported_fact: bool = False
    unsupported_topic: str | None = None
    asks_company_actual_value: bool = False
    asks_concept_definition: bool = False
    reasoning: str = ""
    model: str = ""
    latency_ms: int = 0
    error: str | None = None
    raw_fields: dict[str, Any] = field(default_factory=dict)


def _extract_json_object(text: str) -> dict[str, Any] | None:
    s = str(text or "").strip()
    if not s:
        return None
    # Strip optional fenced block
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
        s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except Exception:  # noqa: BLE001
        pass
    m = re.search(r"\{.*\}", s, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except Exception:  # noqa: BLE001
        return None


class BoundedNluLlmClient:
    """Bounded single-shot LLM NLU classifier reusing V1 model gateway config."""

    def __init__(
        self,
        *,
        model: str | None = None,
        read_timeout_s: float = 12.0,
        connect_timeout_s: float = 5.0,
        enabled: bool = True,
        post_fn: Callable[..., dict[str, Any]] | None = None,
    ) -> None:
        self.enabled = bool(enabled)
        self.read_timeout_s = max(2.0, min(30.0, float(read_timeout_s)))
        self.connect_timeout_s = max(1.0, min(10.0, float(connect_timeout_s)))
        self._post_fn = post_fn
        self._explicit_model = (os.environ.get("COMMERCE_V2_NLU_MODEL") or model or "").strip()

    def _resolve_gateway(self) -> tuple[str, str, str]:
        from services.m4_llm_client import parse_env_files, register_secret, resolve_config

        cfg = resolve_config()
        env = parse_env_files()
        base_url = str(cfg.get("resolved_base_url") or "").strip()
        model = self._explicit_model or str(cfg.get("resolved_model") or "glm-5.4").strip()
        api_key = str(os.environ.get("OPENAI_API_KEY") or env.get("OPENAI_API_KEY") or "").strip()
        if api_key:
            register_secret(api_key)
        return base_url, model, api_key

    def _bounded_http_call(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        messages: list[dict[str, str]],
    ) -> dict[str, Any]:
        if self._post_fn is not None:
            return call_if_active(
                self._post_fn,
                base_url=base_url,
                model=model,
                messages=messages,
                api_key=api_key,
                temperature=0.0,
                max_tokens=320,
            )

        from services.m4_llm_client import mask_secrets, sanitize_error

        url = base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.0,
            "max_tokens": 320,
        }
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
        secrets = [api_key] if api_key else []
        t0 = time.monotonic()
        try:
            with httpx.Client(
                transport=RequestTransport(),
                trust_env=False,
                timeout=httpx.Timeout(self.read_timeout_s, connect=self.connect_timeout_s),
            ) as client:
                resp = call_if_active(client.post, url, json=payload, headers=headers)
            latency_ms = int((time.monotonic() - t0) * 1000)
            if resp.status_code == 200:
                body = resp.json()
                choice = (body.get("choices") or [{}])[0]
                msg = choice.get("message") or {}
                return {
                    "ok": True,
                    "content": msg.get("content") or "",
                    "model_returned": body.get("model") or model,
                    "latency_ms": latency_ms,
                }
            return {
                "ok": False,
                "latency_ms": latency_ms,
                "error": mask_secrets(f"HTTP_{resp.status_code}", secrets),
            }
        except Exception as exc:  # noqa: BLE001
            host = url.split("//", 1)[-1].split("/", 1)[0]
            return {
                "ok": False,
                "latency_ms": int((time.monotonic() - t0) * 1000),
                "error": sanitize_error(exc, host, "/chat/completions", secrets),
            }

    def classify(self, query: str) -> NluLlmSlotResult:
        """Run bounded single-shot LLM classification and validate all slots in code."""
        if not self.enabled:
            return NluLlmSlotResult(ok=False, used_llm=False, error="nlu_llm_disabled")

        try:
            base_url, model, api_key = self._resolve_gateway()
        except Exception as exc:  # noqa: BLE001
            return NluLlmSlotResult(ok=False, used_llm=False, error=f"config_error:{type(exc).__name__}")

        if not api_key and self._post_fn is None:
            return NluLlmSlotResult(ok=False, used_llm=False, model=model, error="MODEL_KEY_MISSING")

        messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": f"用户提问：{str(query or '').strip()[:400]}"},
        ]
        t0 = time.monotonic()
        rec = self._bounded_http_call(
            base_url=base_url,
            model=model,
            api_key=api_key,
            messages=messages,
        )
        latency_ms = int(rec.get("latency_ms") or ((time.monotonic() - t0) * 1000))
        if not rec.get("ok"):
            return NluLlmSlotResult(
                ok=False,
                used_llm=True,
                model=model,
                latency_ms=latency_ms,
                error=str(rec.get("error") or "llm_call_failed"),
            )

        parsed = _extract_json_object(str(rec.get("content") or ""))
        if parsed is None:
            return NluLlmSlotResult(
                ok=False,
                used_llm=True,
                model=str(rec.get("model_returned") or model),
                latency_ms=latency_ms,
                error="invalid_json_output",
            )

        # ---- Strict code-layer validation of every LLM slot ----
        intent_type = str(parsed.get("intent_type") or "clarify").strip()
        if intent_type not in _VALID_INTENTS:
            intent_type = "clarify"

        raw_code = parsed.get("metric_code")
        metric_code: str | None = None
        if isinstance(raw_code, str) and raw_code.strip().upper() in ALL_METRICS:
            metric_code = raw_code.strip().upper()

        cats: list[str] = []
        if isinstance(parsed.get("categories"), list):
            for c in parsed["categories"]:
                if isinstance(c, str) and _CATEGORY_SLUG_RE.fullmatch(c.strip()):
                    val = c.strip()
                    if val not in cats:
                        cats.append(val)

        start = (
            parsed.get("start")
            if isinstance(parsed.get("start"), str) and _DATE_RE.fullmatch(parsed["start"].strip())
            else None
        )
        end = (
            parsed.get("end")
            if isinstance(parsed.get("end"), str) and _DATE_RE.fullmatch(parsed["end"].strip())
            else None
        )

        is_ent = bool(parsed.get("is_enterprise_unsupported_fact"))
        topic = str(parsed.get("unsupported_topic") or "").strip()[:80] or None
        if is_ent and intent_type not in ("unsupported_enterprise_fact", "hybrid"):
            intent_type = "unsupported_enterprise_fact"

        return NluLlmSlotResult(
            ok=True,
            used_llm=True,
            intent_type=intent_type,
            metric_code=metric_code,
            categories=tuple(cats),
            start=start,
            end=end,
            is_enterprise_unsupported_fact=is_ent,
            unsupported_topic=topic,
            asks_company_actual_value=bool(parsed.get("asks_company_actual_value")),
            asks_concept_definition=bool(parsed.get("asks_concept_definition")),
            reasoning=str(parsed.get("reasoning") or "")[:120],
            model=str(rec.get("model_returned") or model),
            latency_ms=latency_ms,
            raw_fields=parsed,
        )
