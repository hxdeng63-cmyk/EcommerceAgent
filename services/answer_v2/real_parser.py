# -*- coding: utf-8 -*-
"""Real-mode hybrid NLU parser for Doris (M01-M20) + RAGFlow (kb514) + bounded glm-5.4.

Execution order (ALWAYS runs AFTER authentication & pre-execution RBAC gate!):
1. L1/L2 deterministic extraction:
   - Explicit M01-M20 code or canonical metric keywords
   - Explicit Olist category slugs / CN category aliases
   - Date windows (YYYY-MM, YYYY年M月, range, default Olist latest complete month 2018-07)
   - Concept definition vs company actual value separation
   - Known unsupported enterprise facts
   - Public external reference request cues
2. V1 `intent_pipeline_v2.analyze_intent(..., enable_l3_llm=False)` signal enrichment
3. Bounded `glm-5.4` NLU fallback (`BoundedNluLlmClient.classify`) ONLY when L1/L2
   cannot classify with high confidence (e.g. unfamiliar colloquial queries like
   "咱们厂有多少全职员工？" or "上季度市场投放费用率是多少？").
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from typing import Any

from services.answer_v2.auth import Principal
from services.answer_v2.nlu_llm import BoundedNluLlmClient, NluLlmSlotResult
from services.answer_v2.permissions import (
    ALL_METRICS,
    extract_explicit_metric_codes,
    extract_real_categories_from_query,
)
from services.answer_v2.session_store import SessionContext

# Default representative month in Olist when user specifies a metric without a date
DEFAULT_OLIST_START = "2018-07-01"
DEFAULT_OLIST_END = "2018-08-01"

_YM_PAIR_RE = re.compile(
    r"(?:(20\d{2})\s*(?:年|[-/.])\s*(1[0-2]|0?[1-9])\s*月?)"
    r"\s*(?:到|至|~|—|-|->|→)\s*"
    r"(?:(20\d{2})\s*(?:年|[-/.])\s*)?(1[0-2]|0?[1-9])\s*月?"
)
_SINGLE_YM_RE = re.compile(r"(20\d{2})\s*(?:年|[-/.])\s*(1[0-2]|0?[1-9])(?:\s*月)?(?!\d)")
_YEAR_ONLY_RE = re.compile(r"(20\d{2})\s*年(?:\s*全?年)?(?!\s*\d{1,2}\s*月)")
_ISO_DATE_RANGE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})\s*(?:到|至|~|—|->|→|\.\.)\s*(\d{4}-\d{2}-\d{2})")

_METRIC_KEYWORD_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"品类销售贡献|品类占比|品类贡献|分品类|按品类|品类销售额|类目销售额|各品类", re.I), "M11"),
    (re.compile(r"环比|mom", re.I), "M10"),
    (re.compile(r"投诉主题", re.I), "M19"),
    (re.compile(r"支付类型|支付方式.{0,4}份额|支付方式占比", re.I), "M18"),
    (re.compile(r"差评记录占比|评论差评率", re.I), "M17"),
    (re.compile(r"订单差评率|低评分.{0,4}订单|差评率", re.I), "M16"),
    (re.compile(r"代表评分|平均评分|评价星级", re.I), "M15"),
    (re.compile(r"准时交付率|准时率", re.I), "M14"),
    (re.compile(r"配送超时率|超时率|延迟率|迟延率", re.I), "M13"),
    (re.compile(r"平均配送时长|配送时长|履约时长", re.I), "M12"),
    (re.compile(r"评论内容覆盖率|评论覆盖率|留评率", re.I), "M20"),
    (re.compile(r"观测复购率|复购率", re.I), "M09"),
    (re.compile(r"独立客户数|独立买家数|客户数", re.I), "M08"),
    (re.compile(r"订单取消率|取消率", re.I), "M07"),
    (re.compile(r"运费合计|总运费|运费总额|运费", re.I), "M06"),
    (re.compile(r"支付金额合计|总支付金额|支付总额", re.I), "M05"),
    (re.compile(r"客单价|\bAOV\b|平均订单价值", re.I), "M04"),
    (re.compile(r"商品件数|销售件数|已交付件数|总件数", re.I), "M03"),
    (re.compile(r"有效订单数|订单数|订单量|总单量", re.I), "M02"),
    (re.compile(r"商品收入|商品销售额|销售额|成交额|\bGMV\b|总营收|营收", re.I), "M01"),
)

_CONCEPT_CUE_RE = re.compile(
    r"什么是|解释一下|介绍一下|科普|定义|计算口径|统计口径|口径是什么|口径说明|公式|怎么算|如何计算|原理|方法论|含义|规则口径",
    re.I,
)
_ACTUAL_VALUE_CUE_RE = re.compile(
    r"20\d{2}|\d{1,2}\s*月|上季度|上月|本月|去年|今年|是多少|有多少|有多高|几个人|多少人|多少单|查一下|查询|查\s*M\d{2}|金额|实际",
    re.I,
)
_PUBLIC_EXTERNAL_CUE_RE = re.compile(
    r"外部公开资料|公开资料|行业报告|行业趋势|市场报告|外部报告|白皮书|外部市场|竞品公开",
    re.I,
)
_UNSUPPORTED_ENTERPRISE_CLEAR_RE = re.compile(
    r"(?:我们|你们|咱们|本|我|贵)?(?:公司|企业|集团).{0,8}"
    r"(?:总部|办公地址|CEO|创始人|法定代表人|融资|估值|上市|毛利率|净利润率|净利率|营业利润|正式员工|注册资本|年终奖)|"
    r"(?:公司|企业).{0,6}(?:毛利率|净利率|净利润|员工人数|总部在)",
    re.I,
)
_V1_SPECIALIST_CUE_RE = re.compile(
    r"评论里|买家吐槽|差评原因|用户评价原文|实时联网|上网查|最新新闻",
    re.I,
)


def _next_month_start(year: int, month: int) -> str:
    if month == 12:
        return f"{year + 1}-01-01"
    return f"{year}-{month + 1:02d}-01"


def _extract_date_window(query: str) -> tuple[str | None, str | None, str | None, bool]:
    """Return (start, end, grouping_hint, explicit_date_found)."""
    raw = str(query or "")
    m_iso = _ISO_DATE_RANGE_RE.search(raw)
    if m_iso:
        return m_iso.group(1), m_iso.group(2), None, True

    m_pair = _YM_PAIR_RE.search(raw)
    if m_pair:
        y1, mo1 = int(m_pair.group(1)), int(m_pair.group(2))
        y2 = int(m_pair.group(3)) if m_pair.group(3) else y1
        mo2 = int(m_pair.group(4))
        s = f"{y1}-{mo1:02d}-01"
        e = _next_month_start(y2, mo2)
        if _dt.date.fromisoformat(s) < _dt.date.fromisoformat(e):
            return s, e, "month", True

    months = _SINGLE_YM_RE.findall(raw)
    if len(months) >= 2:
        pts = sorted({(int(y), int(m)) for y, m in months})
        y1, mo1 = pts[0]
        y2, mo2 = pts[-1]
        return f"{y1}-{mo1:02d}-01", _next_month_start(y2, mo2), "month", True
    if len(months) == 1:
        y1, mo1 = int(months[0][0]), int(months[0][1])
        return f"{y1}-{mo1:02d}-01", _next_month_start(y1, mo1), None, True

    m_yr = _YEAR_ONLY_RE.search(raw)
    if m_yr:
        yr = int(m_yr.group(1))
        return f"{yr}-01-01", f"{yr + 1}-01-01", "scalar", True

    return None, None, None, False


@dataclass
class RealParsedTurn:
    raw_query: str
    intent: str  # "warehouse_metric" | "knowledge_concept" | "unsupported_enterprise_fact" | "public_disabled" | "v1_delegate" | "hybrid" | "clarify" | "fallback"
    metric_code: str | None = None
    categories: tuple[str, ...] = ()
    start: str | None = None
    end: str | None = None
    grouping: str | None = None
    explicit_date: bool = False
    asks_company_actual_value: bool = False
    asks_concept_definition: bool = False
    wants_public: bool = False
    unsupported_topic: str | None = None
    reasoning: str = ""
    used_nlu_llm: bool = False
    nlu_llm_result: NluLlmSlotResult | None = None
    v1_intent_meta: dict[str, Any] | None = None


def parse_real_turn(
    query: str,
    principal: Principal,
    session: SessionContext,
    *,
    nlu_llm: BoundedNluLlmClient | None = None,
) -> RealParsedTurn:
    """Parse real-mode query with L1/L2 deterministic rules + bounded glm-5.4 NLU fallback."""
    raw = str(query or "").strip()
    explicit_codes = extract_explicit_metric_codes(raw)
    mentioned_cats = extract_real_categories_from_query(raw)
    start, end, group_hint, explicit_date = _extract_date_window(raw)

    asks_concept = bool(_CONCEPT_CUE_RE.search(raw))
    asks_actual = bool(_ACTUAL_VALUE_CUE_RE.search(raw))
    wants_public = bool(_PUBLIC_EXTERNAL_CUE_RE.search(raw))

    # 1. Explicit metric code or deterministic keyword match
    metric_code: str | None = explicit_codes[0] if explicit_codes else None
    if metric_code is None:
        for rx, code in _METRIC_KEYWORD_RULES:
            if rx.search(raw):
                metric_code = code
                break

    # If user explicitly named an Olist category and asked for sales/amount, map to M11!
    if mentioned_cats and metric_code in (None, "M01") and not (asks_concept and not asks_actual):
        metric_code = "M11"

    # 2. Pure concept definition (e.g. "M04 客单价的定义和计算口径是什么？" / "什么是复购率？")
    # Strict isolation: ONLY if asks_concept is True and asks_actual is False!
    if asks_concept and not asks_actual and not wants_public:
        return RealParsedTurn(
            raw_query=raw,
            intent="knowledge_concept",
            metric_code=metric_code,
            categories=tuple(mentioned_cats),
            asks_company_actual_value=False,
            asks_concept_definition=True,
            reasoning="L1_rule:pure_concept_definition",
        )

    # 3. Explicit external public corpus request (D4a)
    if wants_public and metric_code is None:
        return RealParsedTurn(
            raw_query=raw,
            intent="public_disabled",
            wants_public=True,
            asks_concept_definition=asks_concept,
            asks_company_actual_value=asks_actual,
            reasoning="L1_rule:external_public_request",
        )

    # 4. Clearly unsupported enterprise fact (high-confidence L1 regex)
    if _UNSUPPORTED_ENTERPRISE_CLEAR_RE.search(raw) and metric_code is None:
        return RealParsedTurn(
            raw_query=raw,
            intent="unsupported_enterprise_fact",
            asks_company_actual_value=True,
            asks_concept_definition=False,
            unsupported_topic=raw[:60],
            reasoning="L1_rule:unsupported_enterprise_fact",
        )

    # 5. V1 specialist queries (review comment raw text / web research)
    if _V1_SPECIALIST_CUE_RE.search(raw) and metric_code is None:
        return RealParsedTurn(
            raw_query=raw,
            intent="v1_delegate",
            asks_company_actual_value=asks_actual,
            reasoning="L1_rule:v1_specialist_route",
        )

    # 6. High-confidence warehouse metric query
    if metric_code is not None and metric_code in ALL_METRICS:
        # Resolve date window: explicit > session > default Olist month (2018-07)
        if not start or not end:
            if session.period_mode and ".." in session.period_mode:
                ps, pe = session.period_mode.split("..", 1)
                start, end = ps, pe
            else:
                start, end = DEFAULT_OLIST_START, DEFAULT_OLIST_END

        # If query asks BOTH metric actual value AND concept/definition -> hybrid
        intent = "hybrid" if (asks_concept and asks_actual) else "warehouse_metric"
        return RealParsedTurn(
            raw_query=raw,
            intent=intent,
            metric_code=metric_code,
            categories=tuple(mentioned_cats),
            start=start,
            end=end,
            grouping=group_hint,
            explicit_date=explicit_date,
            asks_company_actual_value=True,
            asks_concept_definition=asks_concept,
            wants_public=wants_public,
            reasoning=f"L1_rule:metric_{metric_code}",
        )

    # 7. Enrich with V1 intent_pipeline_v2 (L1+L2 deterministic, enable_l3_llm=False)
    v1_meta: dict[str, Any] | None = None
    try:
        from services.intent_pipeline_v2 import analyze_intent

        v1_dec = analyze_intent(raw, capability="auto", mode="conversation", enable_l3_llm=False)
        v1_meta = v1_dec.to_dict()
        if v1_dec.primary_route == "single_metric" and v1_dec.metric_code in ALL_METRICS:
            s = start or DEFAULT_OLIST_START
            e = end or DEFAULT_OLIST_END
            return RealParsedTurn(
                raw_query=raw,
                intent="warehouse_metric",
                metric_code=v1_dec.metric_code,
                categories=tuple(mentioned_cats),
                start=s,
                end=e,
                grouping=group_hint,
                explicit_date=explicit_date,
                asks_company_actual_value=True,
                asks_concept_definition=asks_concept,
                reasoning=f"L2_intent_v2:{v1_dec.metric_code}",
                v1_intent_meta=v1_meta,
            )
        if v1_dec.primary_route == "unsupported_dimension":
            return RealParsedTurn(
                raw_query=raw,
                intent="unsupported_enterprise_fact",
                asks_company_actual_value=True,
                asks_concept_definition=False,
                unsupported_topic="、".join(v1_dec.unsupported_dimensions or [raw[:40]]),
                reasoning=f"L2_intent_v2:unsupported_dimension",
                v1_intent_meta=v1_meta,
            )
    except Exception:  # noqa: BLE001
        v1_meta = None

    # 8. Low-confidence / unfamiliar colloquial query -> invoke bounded glm-5.4 NLU!
    if nlu_llm is not None and nlu_llm.enabled:
        llm_res = nlu_llm.classify(raw)
        if llm_res.ok:
            if llm_res.is_enterprise_unsupported_fact or llm_res.intent_type == "unsupported_enterprise_fact":
                return RealParsedTurn(
                    raw_query=raw,
                    intent="unsupported_enterprise_fact",
                    asks_company_actual_value=True,
                    asks_concept_definition=False,
                    unsupported_topic=llm_res.unsupported_topic or raw[:60],
                    reasoning=f"L3_glm_nlu:{llm_res.reasoning}",
                    used_nlu_llm=True,
                    nlu_llm_result=llm_res,
                    v1_intent_meta=v1_meta,
                )
            if llm_res.intent_type == "out_of_scope":
                return RealParsedTurn(
                    raw_query=raw,
                    intent="fallback",
                    asks_company_actual_value=llm_res.asks_company_actual_value,
                    asks_concept_definition=llm_res.asks_concept_definition,
                    unsupported_topic=llm_res.unsupported_topic or raw[:60],
                    reasoning=f"L3_glm_nlu:out_of_scope:{llm_res.reasoning}",
                    used_nlu_llm=True,
                    nlu_llm_result=llm_res,
                    v1_intent_meta=v1_meta,
                )
            if llm_res.intent_type == "warehouse_metric" and llm_res.metric_code in ALL_METRICS:
                return RealParsedTurn(
                    raw_query=raw,
                    intent="warehouse_metric",
                    metric_code=llm_res.metric_code,
                    categories=llm_res.categories or tuple(mentioned_cats),
                    start=llm_res.start or start or DEFAULT_OLIST_START,
                    end=llm_res.end or end or DEFAULT_OLIST_END,
                    grouping=group_hint,
                    explicit_date=bool(llm_res.start or explicit_date),
                    asks_company_actual_value=True,
                    asks_concept_definition=llm_res.asks_concept_definition,
                    reasoning=f"L3_glm_nlu:metric_{llm_res.metric_code}:{llm_res.reasoning}",
                    used_nlu_llm=True,
                    nlu_llm_result=llm_res,
                    v1_intent_meta=v1_meta,
                )
            if llm_res.intent_type == "knowledge_concept" and not llm_res.asks_company_actual_value:
                return RealParsedTurn(
                    raw_query=raw,
                    intent="knowledge_concept",
                    metric_code=llm_res.metric_code,
                    asks_company_actual_value=False,
                    asks_concept_definition=True,
                    reasoning=f"L3_glm_nlu:knowledge:{llm_res.reasoning}",
                    used_nlu_llm=True,
                    nlu_llm_result=llm_res,
                    v1_intent_meta=v1_meta,
                )
            # If LLM indicates user asks actual company value but no metric exists -> unsupported_enterprise_fact!
            if llm_res.asks_company_actual_value and not llm_res.metric_code:
                return RealParsedTurn(
                    raw_query=raw,
                    intent="unsupported_enterprise_fact",
                    asks_company_actual_value=True,
                    asks_concept_definition=False,
                    unsupported_topic=llm_res.unsupported_topic or raw[:60],
                    reasoning=f"L3_glm_nlu:actual_value_no_metric:{llm_res.reasoning}",
                    used_nlu_llm=True,
                    nlu_llm_result=llm_res,
                    v1_intent_meta=v1_meta,
                )
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                asks_company_actual_value=llm_res.asks_company_actual_value,
                asks_concept_definition=llm_res.asks_concept_definition,
                reasoning=f"L3_glm_nlu:clarify:{llm_res.reasoning}",
                used_nlu_llm=True,
                nlu_llm_result=llm_res,
                v1_intent_meta=v1_meta,
            )

    # 9. Graceful deterministic fallback when LLM is unavailable/disabled
    if asks_actual and not asks_concept:
        return RealParsedTurn(
            raw_query=raw,
            intent="unsupported_enterprise_fact",
            asks_company_actual_value=True,
            asks_concept_definition=False,
            unsupported_topic=raw[:60],
            reasoning="L2_fallback:unmatched_actual_value_query",
            v1_intent_meta=v1_meta,
        )

    return RealParsedTurn(
        raw_query=raw,
        intent="clarify",
        asks_company_actual_value=asks_actual,
        asks_concept_definition=asks_concept,
        reasoning="L2_fallback:ambiguous_clarify",
        v1_intent_meta=v1_meta,
    )
