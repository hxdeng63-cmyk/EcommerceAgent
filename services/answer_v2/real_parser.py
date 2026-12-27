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
from services.answer_v2.execution import call_if_active
from services.answer_v2.nlu_llm import BoundedNluLlmClient, NluLlmSlotResult
from services.answer_v2.permissions import (
    ALL_METRICS,
    CN_CATEGORY_ALIASES,
    KNOWN_OLIST_CATEGORIES,
    extract_explicit_metric_codes,
    extract_real_categories_from_query,
    has_metric_reference,
    is_complete_contextual_concept_query,
    is_m11_concept,
    unresolved_category_scope,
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
_METRIC_CODE_RE = re.compile(r"(?<![A-Za-z0-9_])(M(?:0[1-9]|1[0-9]|20))(?![A-Za-z0-9_])", re.I)
_NEGATED_METRIC_LOOKBEHIND_RE = re.compile(
    r"(?:不要|别|不看|不用看|不查|不用查|不是|排除|除掉|去掉)\s*"
    r"(?:看|查|算|要|展示|列出)?\s*[：:]?\s*$"
)
_RELATIVE_TIME_RE = re.compile(
    r"今年|去年|(?:上+|前|本|这|下|当)(?:一?个)?(?:自然)?(?:月|季|周|星期|年)|最近|近\s*\d+\s*[天日月]|过去\s*\d+\s*[天日月]",
    re.I,
)
_UNSUPPORTED_DIMENSION_RE = re.compile(
    r"(?:按(?:照)?|各|每个)\s*(?:省份?|州|城市|地区|区域|客户|用户|SKU|商品|卖家|商户|店铺|渠道|设备|品类)|"
    r"分(?:省份|州|城市|地区|客户|用户|SKU|商品|卖家|商户|店铺|渠道|设备|品类)|"
    r"(?:省份|州|城市|地区|客户|用户|SKU|商品|卖家|商户|店铺|渠道|设备|品类)"
    r"(?:维度|明细|分布|拆分)",
    re.I,
)

_SALES_NAME = re.compile(
    r"已交付有效明细商品收入|商品收入|商品销售额|销售额|成交额|(?<![a-z0-9_])GMV(?![a-z0-9_])|总营收|营收", re.I
)
_METRIC_KEYWORD_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"品类月贡献份额|品类销售贡献|品类占比|品类贡献|分品类|按品类|品类销售额|类目销售额|各品类", re.I),
        "M11",
    ),
    (re.compile(r"(?:(?:商品)?销售额|商品收入|营收)?环比|(?<![a-z])mom(?![a-z])", re.I), "M10"),
    (re.compile(r"投诉主题(?:份额)?", re.I), "M19"),
    (re.compile(r"支付(?:类型|方式)(?:金额)?(?:份额|占比)?", re.I), "M18"),
    (re.compile(r"差评记录占比|评论差评率", re.I), "M17"),
    (re.compile(r"订单差评率|低评分订单占比|差评率", re.I), "M16"),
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
    (re.compile(r"客单价|(?<![a-z0-9_])AOV(?![a-z0-9_])|平均订单价值", re.I), "M04"),
    (re.compile(r"商品件数|销售件数|已交付件数|总件数", re.I), "M03"),
    (
        re.compile(
            r"已交付有效订单数|有效订单数|订单总数|总订单数|订单数量|订单数|订单量|总单量|成交单数|多少(?:笔订单|单)",
            re.I,
        ),
        "M02",
    ),
    (_SALES_NAME, "M01"),
)

_CONCEPT_CUE_RE = re.compile(
    r"请问什么是|什么是|解释一下|解释|说明一下|说明|介绍一下|介绍|科普|(?:计算)?公式(?:是什么)?|"
    r"(?:定义|计算口径|统计口径|口径)(?:是什么)?|口径说明|怎么定义|怎么算|如何计算|如何定义|原理|方法论|含义|规则口径",
    re.I,
)
_ACTUAL_VALUE_CUE_RE = re.compile(
    r"20\d{2}|\d{1,2}\s*月|同期|同一时期|同月|上期|本期|当期|上季度|上月|本月|去年|今年|"
    r"是多少|有多少|(?:有)?多大|有多高|有多低|几个人|多少人|多少单|几单|多少钱|几成|百分之几|"
    r"报出|报一下|顺便|同时|并告诉|并给出|并列出|并输出|并报出|并计算|"
    r"查一下|查下|查询|查看|查\s*M\d{2}|实际|实值|实绩|数值|数字|数据|百分比|算一下|计算一下|各品类|分品类|按品类|明细",
    re.I,
)
_PUBLIC_EXTERNAL_CUE_RE = re.compile(
    r"外部公开资料|公开资料|行业报告|行业趋势|市场报告|外部报告|白皮书|外部市场|竞品公开",
    re.I,
)
_EXTERNAL_WEB_CUE_RE = re.compile(r"实时联网|上网查|最新新闻|网络搜索|联网搜索", re.I)
_UNSUPPORTED_ENTERPRISE_CLEAR_RE = re.compile(
    r"(?:我们|你们|咱们|本|我|贵)?(?:公司|企业|集团).{0,8}"
    r"(?:总部|办公地址|CEO|创始人|法定代表人|融资|估值|上市|毛利率|净利润率|净利率|营业利润|正式员工|注册资本|年终奖)|"
    r"(?:公司|企业).{0,6}(?:毛利率|净利率|净利润|员工人数|总部在)",
    re.I,
)
_V1_REVIEW_SPECIALIST_CUE_RE = re.compile(r"评论里|买家吐槽|差评原因|用户评价原文", re.I)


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


def _metric_mentions(query: str) -> tuple[list[str], list[str], dict[int, int]]:
    """Combine code and name spans. A compound like 销售额环比 consumes its nested 销售额."""
    spans = [(m.start(), m.end(), m.group().upper()) for m in _METRIC_CODE_RE.finditer(query)]
    for rx, code in _METRIC_KEYWORD_RULES:
        spans.extend((m.start(), m.end(), code) for m in rx.finditer(query))
    positive: list[str] = []
    negative: list[str] = []
    end = 0
    consumed = {}
    previous = None
    for start, stop, code in sorted(spans, key=lambda x: (x[0], -x[1])):
        if start < end:
            continue
        prefix = query[end:start]
        exclusion = _NEGATED_METRIC_LOOKBEHIND_RE.search(prefix)
        negated = bool(exclusion)
        # A negation belongs only to the immediately following metric. All
        # other exclusions (including category/date clauses) remain unconsumed.
        consumed[end + exclusion.start() if exclusion else start] = stop
        # A list following an exclusion stays excluded until a new positive
        # request starts. A comma or conjunction alone cannot change polarity.
        if previous in negative and not re.search(r"只要|只看|只查|仅看|查询|查|统计|看|展示|列出", prefix):
            negated = True
        target = negative if negated else positive
        if code not in target:
            target.append(code)
        previous = code
        end = stop
    return positive, negative, consumed


def _invalid_period(raw: str, start: str | None, end: str | None) -> bool:
    if _ISO_DATE_RANGE_RE.search(raw):
        try:
            return not start or not end or _dt.date.fromisoformat(start) >= _dt.date.fromisoformat(end)
        except ValueError:
            return True
    if re.search(r"20\d\d[-/.]\d{1,2}[-/.]\d", raw):
        return True
    pair = _YM_PAIR_RE.search(raw)
    if pair:
        y, m, y2, m2 = pair.groups()
        if (int(y), int(m)) > (int(y2 or y), int(m2)):
            return True
    remaining = (raw[: pair.start()] + raw[pair.end() :]) if pair else _SINGLE_YM_RE.sub("", raw, count=1)
    if len(_SINGLE_YM_RE.findall(raw)) > 1 and not pair:
        return True
    if not start and re.search(r"20\d\d", raw):
        return True
    remaining = _YEAR_ONLY_RE.sub("", remaining, count=1) if not pair and not _SINGLE_YM_RE.search(raw) else remaining
    if re.search(r"(?<![a-zA-Z_0-9])\d+", remaining):
        return True
    return bool(re.search(r"\d+\s*月|20\d\d[-/.]\d+|\d+\s*[日号]|季度|同比|按天|按日|按周", remaining))


# Accept only grammatical glue between recognized spans. Never erase all
# ASCII words, punctuation or Chinese single characters from a residual string.
_GLUE = re.compile(
    r"\s+|[，,、。？！?!：:（）()]|请问|请|帮我|麻烦|查一下|查一查|查询|查|统计|看看|看一下|看|"
    r"展示|列出|给出|说明|显示|一下|分别|只看|只查|只要|仅看|是多少|多少|有(?=多少)|情况|怎么样|"
    r"按月|月度|逐月|每月|各月|的|以及|和|与|及|是|为|呢|吗|实际|"
    r"(?<![a-z0-9_])and(?![a-z0-9_])",
    re.I,
)
_CATEGORY_TOKEN = re.compile(
    "|".join(sorted(CN_CATEGORY_ALIASES, key=len, reverse=True))
    + r"|(?<![a-z0-9_])(?:category\s*[:=]\s*)?(?:"
    + "|".join(sorted(KNOWN_OLIST_CATEGORIES))
    + r")(?![a-z0-9_])",
    re.I,
)
_CATEGORY_LABEL = re.compile(r"授权品类|品类|类目|销售贡献|贡献份额|占比|金额")
_SITE = re.compile(r"全站|全店|整体")
_ALL_CATEGORIES = re.compile(r"(?:所有|全部|全|每个)品类")


def _complete_scope(raw: str, code: str, consumed: dict[int, int], cats: list[str], concept: bool) -> bool:
    """Prove full coverage by the same slots used in the plan, before any provider."""
    if not consumed or unresolved_category_scope(raw):
        return False
    if cats and (code != "M11" or re.search(r"全站|全店|全品类|所有品类|全部品类|每个品类|各品类|整体", raw)):
        return False
    if re.search(r"(?:以及|和|与|及|、|(?<![a-z])and)\s*[？?。！!\s]*$", raw, re.I):
        return False
    if not cats and re.search(r"授权品类|(?:只|仅)(?:查|要|看)\s*(?:品类|类目)\s*[？?。！!\s]*$", raw):
        return False
    if re.search(r"(?:以及|和|与|及|(?<![a-z])and)\s*(?:授权)?(?:品类|类目)\s*[？?。！!\s]*$", raw, re.I):
        return False
    if re.search(r"(?:以及|和|与|及|(?<![a-z])and)\s*(?:以及|和|与|及|(?<![a-z])and)", raw, re.I):
        return False
    tokens = [_GLUE]
    if code == "M11":
        tokens.extend((_CATEGORY_TOKEN, _CATEGORY_LABEL, _ALL_CATEGORIES))
    else:
        tokens.append(_SITE)
    if concept:
        tokens.insert(0, _CONCEPT_CUE_RE)
    # Exactly one window is allowed. Reject split lists and period fragments.
    spans = consumed.copy()
    for pattern in (_ISO_DATE_RANGE_RE, _YM_PAIR_RE, _SINGLE_YM_RE, _YEAR_ONLY_RE):
        window = pattern.search(raw)
        if window:
            spans[window.start()] = window.end()
            break
    pos = 0
    while pos < len(raw):
        if pos in spans:
            pos = spans[pos]
            continue
        match = next((m for rx in tokens if (m := rx.match(raw, pos))), None)
        if not match:
            return False
        pos = match.end()
    return True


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
    nlu_attempted: bool = False
    nlu_error_code: str | None = None
    negated_metrics: tuple[str, ...] = ()
    gaps: list[str] = field(default_factory=list)
    needed: list[str] = field(default_factory=list)


def allowed_after_m11(raw: str) -> bool:
    """Manager must ask a pure definition or establish a new, independent scope."""
    if is_m11_concept(raw, contextual=True, manager=True):
        return True
    codes, negated, consumed = _metric_mentions(raw)
    if has_metric_reference(raw) or negated or len(codes) != 1 or codes[0] == "M11":
        return False
    # A bare amount/sales follow-up can still refer to the category.
    if codes == ["M01"] and not (_SITE.search(raw) or extract_explicit_metric_codes(raw)):
        return False
    return _complete_scope(raw, codes[0], consumed, extract_real_categories_from_query(raw), bool(_CONCEPT_CUE_RE.search(raw)))


def parse_real_turn(
    query: str,
    principal: Principal,
    session: SessionContext,
    *,
    nlu_llm: BoundedNluLlmClient | None = None,
) -> RealParsedTurn:
    """Parse real-mode query with L1/L2 deterministic rules + bounded glm-5.4 NLU fallback."""
    raw = str(query or "").strip()
    if is_m11_concept(raw, contextual=session.metric == "M11", manager=principal.role == "manager"):
        return RealParsedTurn(
            raw_query=raw,
            intent="knowledge_concept",
            metric_code="M11",
            asks_concept_definition=True,
            reasoning="L1_rule:m11_pure_definition",
        )
    explicit_codes = extract_explicit_metric_codes(raw)
    positive_codes, negated_codes, consumed = _metric_mentions(raw)
    mentioned_cats = extract_real_categories_from_query(raw)
    start, end, group_hint, explicit_date = _extract_date_window(raw)
    if re.search(r"逐月|按月|每月|各月|月度", raw):
        group_hint = "month"

    asks_concept = bool(_CONCEPT_CUE_RE.search(raw))
    asks_actual = bool(_ACTUAL_VALUE_CUE_RE.search(raw))
    wants_public = bool(_PUBLIC_EXTERNAL_CUE_RE.search(raw) or _EXTERNAL_WEB_CUE_RE.search(raw))

    # Only a sales-amount label can describe M11. Other M01 aliases
    # (e.g. total revenue) or a separately requested amount remain distinct.
    if "M01" in positive_codes and "M01" not in explicit_codes and (mentioned_cats or "M11" in positive_codes):
        labels = [m for m in _SALES_NAME.finditer(raw)]
        if (
            labels
            and all(
                m.group() in {"销售额", "商品销售额"}
                and not re.search(r"(?:和|以及|与|及|、|and|，|,)\s*$", raw[: m.start()], re.I)
                for m in labels
            )
            and not re.search(r"全站|全店|整体|销售额\s*(?:以及|和|与|及|、|and)", raw, re.I)
        ):
            positive_codes = list(dict.fromkeys("M11" if code == "M01" else code for code in positive_codes))
    metric_code = next(iter(positive_codes or negated_codes), None)

    if (
        metric_code is None
        and asks_concept
        and (
            mentioned_cats
            or re.search(r"品类|类目|SKU|维度|金额|订单|销售", raw, re.I)
            or _RELATIVE_TIME_RE.search(raw)
        )
    ):
        return RealParsedTurn(raw_query=raw, intent="clarify", gaps=["无法确认定义对应的指标或维度，未执行检索。"])

    # 2. Pure concept definition (e.g. "M04 客单价的定义和计算口径是什么？" / "什么是复购率？" / "M11 的计算公式是什么？")
    # Strict isolation: ONLY if asks_concept is True, asks_actual is False, no relative time, and whole sentence is covered!
    if asks_concept and not asks_actual and not wants_public and not _RELATIVE_TIME_RE.search(raw):
        if (
            metric_code is None
            and session.metric
            and not mentioned_cats
            and is_complete_contextual_concept_query(raw)
        ):
            return RealParsedTurn(
                raw_query=raw,
                intent="knowledge_concept",
                metric_code=session.metric,
                categories=(),
                asks_company_actual_value=False,
                asks_concept_definition=True,
                reasoning="L1_rule:contextual_pure_concept_definition",
            )
        if metric_code is None and has_metric_reference(raw):
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                metric_code=session.metric,
                gaps=["指代概念问句包含未覆盖的附加条件，未执行检索。"],
            )
        if metric_code and (
            len(positive_codes) != 1
            or negated_codes
            or mentioned_cats
            or not _complete_scope(raw, metric_code, consumed, mentioned_cats, True)
        ):
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                metric_code=metric_code,
                gaps=["指标定义或限定条件不明确，未执行检索。"],
            )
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
    if _V1_REVIEW_SPECIALIST_CUE_RE.search(raw) and metric_code is None:
        return RealParsedTurn(
            raw_query=raw,
            intent="v1_delegate",
            asks_company_actual_value=asks_actual,
            reasoning="L1_rule:v1_specialist_route",
        )

    def _metric_turn_or_clarify(
        code: str,
        *,
        reasoning: str,
        v1_meta: dict[str, Any] | None = None,
        llm_res: NluLlmSlotResult | None = None,
        nlu_error_code: str | None = None,
    ) -> RealParsedTurn:
        cats = tuple(mentioned_cats)
        attempted = llm_res is not None or nlu_error_code is not None

        if negated_codes and not positive_codes:
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                metric_code=code,
                asks_company_actual_value=True,
                asks_concept_definition=asks_concept,
                gaps=[f"已识别您要排除指标：{', '.join(negated_codes)}，但未明确要查询的指标。"],
                needed=["请明确要查询的 M01–M20 指标代码与时间窗（例如 2018年7月 M02）。"],
                reasoning=f"{reasoning}:negated_metric_only",
                used_nlu_llm=attempted,
                nlu_llm_result=llm_res,
                nlu_attempted=attempted,
                nlu_error_code=nlu_error_code,
                v1_intent_meta=v1_meta,
                negated_metrics=tuple(negated_codes),
            )

        if len(positive_codes) > 1 or set(positive_codes).intersection(negated_codes):
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                metric_code=code,
                asks_company_actual_value=True,
                asks_concept_definition=asks_concept,
                gaps=[f"一次仅支持查询一个已签指标；本次识别到 {', '.join(positive_codes)}，未静默丢弃任何一项。"],
                needed=["请拆分问句，一次查询一个指标。"],
                reasoning=f"{reasoning}:multi_metric_clarify",
                used_nlu_llm=attempted,
                nlu_llm_result=llm_res,
                nlu_attempted=attempted,
                nlu_error_code=nlu_error_code,
                v1_intent_meta=v1_meta,
                negated_metrics=tuple(negated_codes),
            )

        if _UNSUPPORTED_ENTERPRISE_CLEAR_RE.search(raw):
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                metric_code=code,
                asks_company_actual_value=True,
                asks_concept_definition=asks_concept,
                gaps=[f"{code} 可查询；企业内部毛利率/净利率/员工人数等未建库事实不在已签 20 指标范围内，未静默省略。"],
                needed=["请将已签指标与未建库企业事实拆开提问。"],
                reasoning=f"{reasoning}:mixed_unsupported_fact_clarify",
                used_nlu_llm=attempted,
                nlu_llm_result=llm_res,
                nlu_attempted=attempted,
                nlu_error_code=nlu_error_code,
                v1_intent_meta=v1_meta,
                negated_metrics=tuple(negated_codes),
            )

        if _RELATIVE_TIME_RE.search(raw):
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                metric_code=code,
                asks_company_actual_value=True,
                asks_concept_definition=asks_concept,
                gaps=["相对时间（今年/去年/上月/最近等）无法映射到 Olist 固定数据窗口（2016-09 至 2018-08）。"],
                needed=["请指定具体年月，例如 2018年7月。"],
                reasoning=f"{reasoning}:relative_time_clarify",
                used_nlu_llm=attempted,
                nlu_llm_result=llm_res,
                nlu_attempted=attempted,
                nlu_error_code=nlu_error_code,
                v1_intent_meta=v1_meta,
                negated_metrics=tuple(negated_codes),
            )

        if cats and code != "M11":
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                metric_code=code,
                asks_company_actual_value=True,
                asks_concept_definition=asks_concept,
                gaps=[f"{code} 为全站口径指标，不支持品类过滤；本次识别到品类 {list(cats)}，未扩大或丢弃该条件。"],
                needed=["请去掉品类条件，或改问 M11 品类销售额（例如 2018年7月 M11 housewares）。"],
                reasoning=f"{reasoning}:category_on_whole_site_metric_clarify",
                used_nlu_llm=attempted,
                nlu_llm_result=llm_res,
                nlu_attempted=attempted,
                nlu_error_code=nlu_error_code,
                v1_intent_meta=v1_meta,
                negated_metrics=tuple(negated_codes),
            )

        dim = next(
            (m for m in _UNSUPPORTED_DIMENSION_RE.finditer(raw) if not (code == "M11" and "品类" in m.group())), None
        )
        if dim:
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                metric_code=code,
                asks_company_actual_value=True,
                asks_concept_definition=asks_concept,
                gaps=[f"当前已签 20 指标不支持按「{dim.group(0)}」维度拆分，未静默改写为全站结果。"],
                needed=["请改按已签指标口径查询，或指定 M11 品类维度。"],
                reasoning=f"{reasoning}:unsupported_dimension_clarify",
                used_nlu_llm=attempted,
                nlu_llm_result=llm_res,
                nlu_attempted=attempted,
                nlu_error_code=nlu_error_code,
                v1_intent_meta=v1_meta,
                negated_metrics=tuple(negated_codes),
            )

        if (
            (group_hint == "month" and code in ("M15", "M16"))
            or (cats and negated_codes)
            or _invalid_period(raw, start, end)
            or not _complete_scope(raw, code, consumed, mentioned_cats, asks_concept)
        ):
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                metric_code=code,
                categories=cats,
                gaps=["时间、品类或筛选条件无法完整核实，未执行查询。"],
                needed=["请明确连续的年月范围、已签指标和品类标识。"],
                reasoning="unresolved_scope",
                nlu_attempted=attempted,
                nlu_llm_result=llm_res,
                used_nlu_llm=attempted,
                nlu_error_code=nlu_error_code,
            )
        s, e = start, end
        if not s or not e:
            if session.period_mode and ".." in session.period_mode:
                ps, pe = session.period_mode.split("..", 1)
                s, e = ps, pe
            else:
                s, e = DEFAULT_OLIST_START, DEFAULT_OLIST_END

        intent = "hybrid" if (asks_concept and asks_actual) else "warehouse_metric"
        return RealParsedTurn(
            raw_query=raw,
            intent=intent,
            metric_code=code,
            categories=cats,
            start=s,
            end=e,
            grouping=group_hint,
            explicit_date=explicit_date,
            asks_company_actual_value=True,
            asks_concept_definition=asks_concept,
            wants_public=wants_public,
            reasoning=f"{reasoning}:metric_{code}",
            used_nlu_llm=attempted,
            nlu_llm_result=llm_res,
            nlu_attempted=attempted,
            nlu_error_code=nlu_error_code,
            v1_intent_meta=v1_meta,
            negated_metrics=tuple(negated_codes),
        )

    # 6. High-confidence warehouse metric query
    if metric_code is not None and metric_code in ALL_METRICS:
        return _metric_turn_or_clarify(metric_code, reasoning="L1_rule")

    # An unrecognized metric/dimension is not an invitation to infer a
    # broader data scope from a model. Unrelated enterprise questions retain L3.
    if re.search(r"订单|销售|品类|类目|单量|几单|多少单|维度|SKU|(?<![a-z0-9_])M\d+", raw, re.I):
        return RealParsedTurn(raw_query=raw, intent="clarify", gaps=["无法确定指标或维度，未执行查询。"])

    # 7. Enrich with V1 intent_pipeline_v2 (L1+L2 deterministic, enable_l3_llm=False)
    v1_meta: dict[str, Any] | None = None
    try:
        from services.intent_pipeline_v2 import analyze_intent

        v1_dec = analyze_intent(raw, capability="auto", mode="conversation", enable_l3_llm=False)
        v1_meta = v1_dec.to_dict()
        if v1_dec.primary_route == "single_metric" and v1_dec.metric_code in ALL_METRICS:
            return _metric_turn_or_clarify(
                v1_dec.metric_code,
                reasoning=f"L2_intent_v2:{v1_dec.metric_code}",
                v1_meta=v1_meta,
            )
        if v1_dec.primary_route == "unsupported_dimension":
            return RealParsedTurn(
                raw_query=raw,
                intent="unsupported_enterprise_fact",
                asks_company_actual_value=True,
                asks_concept_definition=False,
                unsupported_topic="、".join(v1_dec.unsupported_dimensions or [raw[:40]]),
                reasoning="L2_intent_v2:unsupported_dimension",
                v1_intent_meta=v1_meta,
            )
    except Exception:  # noqa: BLE001
        v1_meta = None

    # 8. Low-confidence / unfamiliar colloquial query -> invoke bounded glm-5.4 NLU!
    llm_res: NluLlmSlotResult | None = None
    nlu_error_code: str | None = None
    if principal.role == "analyst" and nlu_llm is not None and nlu_llm.enabled:
        llm_res = call_if_active(nlu_llm.classify, raw)
        nlu_error_code = str(llm_res.error or "NLU_FAILED") if (llm_res is not None and not llm_res.ok) else None
        if llm_res.ok:
            if llm_res.is_enterprise_unsupported_fact or llm_res.intent_type == "unsupported_enterprise_fact":
                return RealParsedTurn(
                    raw_query=raw,
                    intent="unsupported_enterprise_fact",
                    asks_company_actual_value=True,
                    asks_concept_definition=False,
                    unsupported_topic=llm_res.unsupported_topic or raw[:60],
                    # Keep user-visible route labels deterministic; free-form model
                    # reasoning stays in llm_res and must not make sync/async differ.
                    reasoning="L3_glm_nlu:unsupported_enterprise_fact",
                    used_nlu_llm=True,
                    nlu_llm_result=llm_res,
                    nlu_attempted=True,
                    nlu_error_code=nlu_error_code,
                    v1_intent_meta=v1_meta,
                )
            if llm_res.intent_type == "out_of_scope":
                return RealParsedTurn(
                    raw_query=raw,
                    intent="fallback",
                    asks_company_actual_value=llm_res.asks_company_actual_value,
                    asks_concept_definition=llm_res.asks_concept_definition,
                    unsupported_topic=llm_res.unsupported_topic or raw[:60],
                    reasoning="L3_glm_nlu:out_of_scope",
                    used_nlu_llm=True,
                    nlu_llm_result=llm_res,
                    nlu_attempted=True,
                    nlu_error_code=nlu_error_code,
                    v1_intent_meta=v1_meta,
                )
            if llm_res.intent_type == "warehouse_metric" and llm_res.metric_code in ALL_METRICS:
                # NLU may identify a metric, but cannot replace a parsed filter,
                # drop part of a multi-select, or invent a different time window.
                if (llm_res.categories and set(llm_res.categories) != set(mentioned_cats)) or (
                    (llm_res.start or llm_res.end) and (llm_res.start, llm_res.end) != (start, end)
                ):
                    return RealParsedTurn(
                        raw_query=raw,
                        intent="clarify",
                        gaps=["模型识别的品类或时间与原始条件不一致，未执行查询。"],
                        reasoning="L3_scope_mismatch",
                        used_nlu_llm=True,
                        nlu_llm_result=llm_res,
                        nlu_attempted=True,
                    )
                return _metric_turn_or_clarify(
                    llm_res.metric_code,
                    reasoning="L3_glm_nlu:warehouse_metric",
                    v1_meta=v1_meta,
                    llm_res=llm_res,
                    nlu_error_code=nlu_error_code,
                )
            if llm_res.intent_type == "knowledge_concept" and not llm_res.asks_company_actual_value:
                return RealParsedTurn(
                    raw_query=raw,
                    intent="knowledge_concept",
                    metric_code=llm_res.metric_code,
                    asks_company_actual_value=False,
                    asks_concept_definition=True,
                    reasoning="L3_glm_nlu:knowledge_concept",
                    used_nlu_llm=True,
                    nlu_llm_result=llm_res,
                    nlu_attempted=True,
                    nlu_error_code=nlu_error_code,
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
                    reasoning="L3_glm_nlu:actual_value_no_metric",
                    used_nlu_llm=True,
                    nlu_llm_result=llm_res,
                    nlu_attempted=True,
                    nlu_error_code=nlu_error_code,
                    v1_intent_meta=v1_meta,
                )
            return RealParsedTurn(
                raw_query=raw,
                intent="clarify",
                asks_company_actual_value=llm_res.asks_company_actual_value,
                asks_concept_definition=llm_res.asks_concept_definition,
                reasoning="L3_glm_nlu:clarify",
                used_nlu_llm=True,
                nlu_llm_result=llm_res,
                nlu_attempted=True,
                nlu_error_code=nlu_error_code,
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
            used_nlu_llm=llm_res is not None,
            nlu_llm_result=llm_res,
            nlu_attempted=llm_res is not None,
            nlu_error_code=nlu_error_code,
            v1_intent_meta=v1_meta,
        )

    return RealParsedTurn(
        raw_query=raw,
        intent="clarify",
        asks_company_actual_value=asks_actual,
        asks_concept_definition=asks_concept,
        reasoning="L2_fallback:ambiguous_clarify",
        used_nlu_llm=llm_res is not None,
        nlu_llm_result=llm_res,
        nlu_attempted=llm_res is not None,
        nlu_error_code=nlu_error_code,
        v1_intent_meta=v1_meta,
    )
