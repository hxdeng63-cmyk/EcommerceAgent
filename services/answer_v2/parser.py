"""Deterministic intent, slot, negation, enterprise-gap, and multi-turn parser (R4 offline synthetic mode).

Preserved cleanly for offline synthetic regression test compatibility.
Real Doris/RAGFlow/glm-5.4 parsing lives in `services/answer_v2/real_parser.py`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from services.answer_v2.permissions import strip_negated_category_clauses
from services.answer_v2.session_store import SessionContext
from services.intent_pipeline_v2 import analyze_intent

_NEG_MONTH_RE = re.compile(
    r"(?:不要看|别看|不看|不是|非|排除|不查|别查|改成不是|别算)\s*(?:2026\s*年\s*)?(?:0?[56])\s*月",
    re.I,
)
_CORRECTION_CUE_RE = re.compile(
    r"不对|改看|改成|换成|改为|更正|修正|其实|说错了|不是.+?(?:而是|看|查)|别看.+?看|只看",
    re.I,
)

_OLD_YEAR_RE = re.compile(r"\b(201[6-9]|202[0-5])\s*(?:年|[-/.])")
_ANY_2026_MONTH_RE = re.compile(r"(?:2026\s*(?:年|[-/.])\s*)?(1[0-2]|0?[1-9])\s*月|2026-(1[0-2]|0[1-9])")
_MONTH_05_RE = re.compile(r"(?:2026\s*(?:年|[-/.])\s*)?0?5\s*月|2026-05")
_MONTH_06_RE = re.compile(r"(?:2026\s*(?:年|[-/.])\s*)?0?6\s*月|2026-06")
_COMPARE_CUE_RE = re.compile(
    r"5\s*(?:月)?\s*(?:到|至|->|→|~|—|-|和|与|对比|比)\s*(?:2026年)?\s*6\s*月|"
    r"环比|变化|变动|对比|较上月|比上月|增长|下降|下滑|跌了|波动|走势|趋势变化",
    re.I,
)
_REL_PREV_RE = re.compile(r"上个月|上月|前一个月|前一月")
_REL_NEXT_RE = re.compile(r"下个月|下月|后一个月|后一月")
_REL_SAME_RE = re.compile(r"这个月|当月|同月|该月")

_CAT_H_RE = re.compile(r"家居|(?<![A-Za-z0-9_-])H(?![A-Za-z0-9_-])|H\s*品类|H[-_\s]?0?[56](?![A-Za-z0-9])", re.I)
_CAT_D_RE = re.compile(r"数码|(?<![A-Za-z0-9_-])D(?![A-Za-z0-9_-])|D\s*品类|D[-_\s]?0?[56](?![A-Za-z0-9])", re.I)
_CAT_TOTAL_RE = re.compile(
    r"汇总|总计|总销售额|总额|全品类|全站|全店|整体|合计|全部品类|(?<![A-Za-z0-9_-])TOTAL(?![A-Za-z0-9_-])", re.I
)
_DRILLDOWN_RE = re.compile(
    r"品类下钻|按品类|分品类|各品类|每个品类|各个品类|品类明细|品类拆解|品类对比|哪(?:个|些)品类|"
    r"类目下钻|按类目|分类目|各类目|下钻|明细|拆到品类",
    re.I,
)

_WHY_DROP_RE = re.compile(
    r"(?:为什么|为何|为啥|怎么会).{0,32}(?:下降|下滑|减少|跌|变少|低了|变差|走低|变动|变化|波动|上升|增长|增加|涨)|"
    r"(?:下降|下滑|减少|跌|变少|变动|变化|波动|上升|增长).{0,18}(?:的?原因|为什么|为何|为啥|归因)|"
    r"(?:怎么|为啥)(?:降了|跌了|少了|下降|下滑)|"
    r"归因|待证假设",
    re.I,
)
_PV_RE = re.compile(
    r"价量|量价|量贡献|价贡献|销量贡献|单价贡献|价格贡献|拆解量价|拆解价量|先量后价|"
    r"量价拆解|价量拆解|销量和单价|量价分解|价量分解|价格效应|销量效应|拆解.{0,18}(?:销售额|变动|变化|收入)",
    re.I,
)
_TARGET_COMPOUND_RE = re.compile(r"(?:全年|年度|今年|2026年)?(?:营收|销售|业绩|GMV)\s*(?:目标|计划|预算|KPI)", re.I)
_CONCEPT_SALES_COMPOUND_RE = re.compile(
    r"(?:公共|通用|行业)?(?:电商)?(?:销售额|成交额|GMV)\s*(?:统计)?(?:口径|定义|公式|概念)", re.I
)

_SALES_RE = re.compile(
    r"销售额|商品收入|销售收入|成交额|GMV|营收|卖了多少钱|收入|金额|销量|单价|件数|总额|多少钱|表现",
    re.I,
)
_KNOWLEDGE_RE = re.compile(
    r"什么是|口径|怎么算|如何计算|公式|定义|含义|概念|原理|方法论|电商知识|科普|解释一下|介绍一下|"
    r"客单价|AOV|转化率|漏斗|复购率|价格弹性|连带率|辛普森|结构效应|以价换量",
    re.I,
)
_PUBLIC_RE = re.compile(
    r"公开资料|外部资料|行业报告|行业趋势|市场报告|大盘|外部报道|公开报道|行业对比|"
    r"外部信息|第三方报告|行业大盘|市场趋势|行业情况|同行|公开数据|媒体报道|大促复盘|"
    r"公共电商|公共资料|公共口径|公共样本|白皮书|来源冲突|口径冲突|样本及来源",
    re.I,
)
_V1_DOMAIN_RE = re.compile(
    r"olist|巴西|圣保罗|\bM(?:0[1-9]|1[0-9]|20)\b|"
    r"配送时长|履约时长|超时率|准时率|取消率|退单率|差评率|平均评分|评价星级|评论里|买家吐槽|"
    r"投诉主题|支付方式|运费合计|总运费|独立客户数|二级分类|三级分类|子类|细分类目|sku|单品明细|"
    r"按品牌|各品牌|各店铺|按卖家|按州|各州|各城市|实时库存|写代码|写脚本|写邮件|写周报|翻译成|爬取|讲个笑话|天气|导出\s*PPT",
    re.I,
)
_VOLUME_FOCUS_RE = re.compile(r"销量贡献|量贡献|销量效应|数量贡献", re.I)
_PRICE_FOCUS_RE = re.compile(r"单价贡献|价格贡献|价贡献|价格效应|单价效应", re.I)
_OOS_CLAUSE_CUE_RE = re.compile(
    r"实时库存|当前库存|抖音|快手|直播间|小红书|天气|写代码|写脚本|写邮件|写周报|翻译成|爬取|讲个笑话|导出\s*PPT|"
    r"二级分类|三级分类|子类|细分类目|sku|单品明细|按品牌|各品牌|各店铺|按卖家|按州|各州|各城市",
    re.I,
)

_PURE_CONCEPT_CUE_RE = re.compile(
    r"^(?:什么是|解释一下|介绍一下|科普|请说明|请问什么是|请展示)|"
    r"(?:是什么(?:意思|含义|概念)?|怎么定义|怎么算|如何计算|计算公式|口径是什么|口径定义|白皮书冲突|来源冲突|统计口径)[？?。.\s]*$",
    re.I,
)
_CONCEPT_DEF_NEAR_RE = re.compile(
    r"定义|公式|口径|怎么算|如何计算|什么是|含义|概念|原理|方法论|科普|解释|介绍",
    re.I,
)

_ORG_SUBJ = r"(?:我们|你们|咱们|本|我|贵)?(?:公司|企业|司|集团)"
_SPAN_GAP = r"[^，,。？?；;！!和与]{0,10}"
_ENTERPRISE_FACT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "企业总部/办公地址/成立信息",
        re.compile(
            rf"{_ORG_SUBJ}{_SPAN_GAP}(?:总部|办公地址|办公楼|注册地|注册地址|在哪个城市|位于哪|成立时间|成立年份|哪一年成立|创立时间)",
            re.I,
        ),
    ),
    (
        "企业员工/组织规模/薪酬",
        re.compile(
            rf"{_ORG_SUBJ}{_SPAN_GAP}(?:正式员工|员工|人数|多少人|团队规模|组织架构|部门设置|年终奖|薪资|薪酬)|"
            r"(?:去年|今年|公司|企业|你们|我们)[^，,。？?；;！!和与]{0,6}年终奖",
            re.I,
        ),
    ),
    (
        "企业融资/估值/上市信息",
        re.compile(
            rf"(?:{_ORG_SUBJ}|去年|今年|历史|累计|最近|A轮|B轮|C轮|天使轮)?[^，,。？?；;！!和与]{{0,6}}(?:融资了?|融了)(?:多少钱|多少|几轮)?|"
            rf"{_ORG_SUBJ}{_SPAN_GAP}(?:融资|估值|投资方|上市|IPO|股权|股东)",
            re.I,
        ),
    ),
    (
        "企业高管/法人/工商信息",
        re.compile(
            r"(?:CEO|CFO|CTO|COO|首席执行官|创始人|董事长|法定代表人|法人代表|法人|总裁|总经理|高管)(?:姓名|是谁|叫什么)?|"
            rf"{_ORG_SUBJ}{_SPAN_GAP}(?:注册资本|实缴资本|统一社会信用代码|税号|营业执照|子公司|分公司|分支机构|纳税信用|ISO认证|资质|许可证|专利|商标)",
            re.I,
        ),
    ),
    (
        "企业年度/预算目标",
        re.compile(
            r"(?:全年|年度|今年|公司|企业|贵司|我司|2026年)[^，,。？?；;！!和与]{0,8}(?:营收目标|销售目标|业绩目标|预算|KPI)",
            re.I,
        ),
    ),
    (
        "企业毛利/净利/财务成本指标",
        re.compile(
            rf"(?:{_ORG_SUBJ}|去年|今年|2026年|\d+月|实际){_SPAN_GAP}"
            r"(?:毛利率|净利润率|净利率|毛利额|净利润|营业利润|利润率|成本率|费用率|现金流|EBITDA|研发费用|研发投入|资产负债率|税率|净资产收益率)|"
            r"(?:营业利润|净利润率|毛利率|现金流|EBITDA)(?:\s*(?:是多少|多少|如何|怎么样))?",
            re.I,
        ),
    ),
    (
        "企业其他内部运营台账",
        re.compile(
            rf"{_ORG_SUBJ}{_SPAN_GAP}(?:门店数|仓储面积|供应商名单|主要供应商|合作工厂|合作物流商|广告ROI|投放预算|客服电话|客服热线|审计机构|办公面积)",
            re.I,
        ),
    ),
)

_ACTUAL_COMPANY_KPI_RE = re.compile(
    rf"(?:{_ORG_SUBJ}|实际|2026\s*年|\d+\s*月|去年|今年|上月|当月|目前|现在){_SPAN_GAP}"
    r"(?:实际)?(?:复购率|留存率|退货率|客诉率|下单转化率|支付转化率|点击率|加购率)"
    r"(?:\s*(?:是多少|多少|有多高|为多少|怎么样|如何|数据|数值|水平|高不高|低不低))?|"
    r"(?:实际)?(?:复购率|留存率|退货率|客诉率)\s*(?:是多少|有多少|有多高|为多少)",
    re.I,
)

_ORG_EXPLICIT_SUBJ_RE = re.compile(
    r"(?:我们|你们|咱们|本|我|贵)(?:公司|企业|司|集团)|"
    r"(?:^|[，,；;。？?])(?:公司|企业)(?:的|现在|目前|去年|今年|主营|旗下|拥有|最近|主要|合作|是否|有没有)",
    re.I,
)
_CORE_V2_IN_CLAUSE_RE = re.compile(
    r"销售额|商品收入|销售收入|成交额|GMV|销量|单价|件数|总额|价量|量价|归因|"
    r"为什么.{0,16}(?:下降|下滑|变动|变化|上升|增长)|品类下钻|按品类|分品类|各品类|家居|数码|"
    r"(?<![A-Za-z0-9_-])[HD](?![A-Za-z0-9_-])|(?<![A-Za-z0-9_-])TOTAL(?![A-Za-z0-9_-])|"
    r"客单价|AOV|漏斗|价格弹性|辛普森|公开资料|行业报告|白皮书|统计口径|"
    r"什么是|怎么定义|计算公式|怎么算|如何计算|科普|解释一下|介绍一下",
    re.I,
)
_FACTUAL_Q_CUE_RE = re.compile(r"多少|哪|谁|什么|几|有没有|是否|如何|怎么样|[？?]$", re.I)
_GENERIC_VAGUE_STEM_RE = re.compile(
    r"^(?:的|数据|情况|表现|业务|指标|分析|信息|报表|销售|经营|成绩|业绩|概览|概况|整体|全部|一下|看|查|帮我)+$",
    re.I,
)

_CN_CONJ_SPLIT_RE = re.compile(r"(以及|顺便|另外|还有|同时|并且|并(?=查|看|提供|告诉)|再(?=查|看|算)|和|与|及)")


@dataclass
class ParsedTurn:
    raw_query: str
    intent: str
    period_mode: str | None
    category_scope: str | None
    wants_knowledge: bool = False
    wants_public: bool = False
    explicit_correction: bool = False
    inherited_period: bool = False
    inherited_metric: bool = False
    inherited_category: bool = False
    clarify_slot: str | None = None
    clarify_question: str | None = None
    v1_reason: str | None = None
    requested_months: list[str] = field(default_factory=list)
    out_of_window_months: list[str] = field(default_factory=list)
    missing_enterprise_topics: list[str] = field(default_factory=list)
    out_of_scope_subtopics: list[str] = field(default_factory=list)
    oos_subquery: str | None = None
    metric_focus: str | None = None
    v1_intent_meta: dict[str, Any] | None = None


def _strip_negations(text: str) -> str:
    cleaned = strip_negated_category_clauses(text)
    cleaned = _NEG_MONTH_RE.sub(" ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _is_unfamiliar_enterprise_clause(clause: str) -> bool:
    cl = clause.strip()
    if not cl or _CONCEPT_DEF_NEAR_RE.search(cl):
        return False
    if not _ORG_EXPLICIT_SUBJ_RE.search(cl):
        return False
    if _CORE_V2_IN_CLAUSE_RE.search(cl) or _OOS_CLAUSE_CUE_RE.search(cl):
        return False
    if not _FACTUAL_Q_CUE_RE.search(cl):
        return False
    stem = _ORG_EXPLICIT_SUBJ_RE.sub(" ", cl)
    stem = re.sub(
        r"20\d{2}\s*年|\d{1,2}\s*月|去年|今年|目前|现在|最近|请问|顺便|另外|告诉我|问下|查一下|看看|帮我", " ", stem
    )
    stem = re.sub(
        r"是多少|有多少|有多高|为多少|怎么样|如何|是什么|是哪家|在哪个|在哪|有哪些|有几位|有没有|是否|是谁|叫什么|多少|哪|谁|几|[？?。！!；;，,\s]+",
        " ",
        stem,
    )
    stem = re.sub(r"\s+", "", stem)
    if len(stem) < 2:
        return False
    if _GENERIC_VAGUE_STEM_RE.match(stem):
        return False
    return True


def extract_unsupported_enterprise_facts(query: str) -> tuple[list[str], str]:
    raw = str(query or "").strip()
    if re.match(
        r"^(?:什么是|解释一下|介绍一下|科普)\s*(?:毛利率|净利率|净利润率|利润率|营业利润|现金流|复购率|留存率|转化率)",
        raw,
    ):
        return [], raw

    hits: list[str] = []
    tokens = re.split(r"([？?。！!；;，,]+)", raw)
    rebuilt_parts: list[str] = []

    for tok in tokens:
        if not tok or re.fullmatch(r"[？?。！!；;，,\s]+", tok):
            rebuilt_parts.append(tok)
            continue

        cl = tok.strip()
        is_def_clause = bool(_CONCEPT_DEF_NEAR_RE.search(cl))
        cl_remaining = cl
        cl_matched = False

        for label, rx in _ENTERPRISE_FACT_PATTERNS:
            if is_def_clause and label == "企业毛利/净利/财务成本指标":
                continue
            if rx.search(cl_remaining):
                if label not in hits:
                    hits.append(label)
                cl_remaining = rx.sub(" ", cl_remaining)
                cl_matched = True

        if not is_def_clause and _ACTUAL_COMPANY_KPI_RE.search(cl_remaining):
            lbl = "企业实际复购率/内部经营指标"
            if lbl not in hits:
                hits.append(lbl)
            cl_remaining = _ACTUAL_COMPANY_KPI_RE.sub(" ", cl_remaining)
            cl_matched = True

        if not cl_matched and _is_unfamiliar_enterprise_clause(cl_remaining):
            lbl = "企业内部属性/事实"
            if lbl not in hits:
                hits.append(lbl)
            cl_remaining = ""
            cl_matched = True

        if cl_matched and not (
            _CORE_V2_IN_CLAUSE_RE.search(cl_remaining)
            or _SALES_RE.search(
                re.sub(
                    r"多少钱|多少|表现|情况|收入",
                    " ",
                    _CONCEPT_SALES_COMPOUND_RE.sub(" ", _TARGET_COMPOUND_RE.sub(" ", cl_remaining)),
                )
            )
            or _OOS_CLAUSE_CUE_RE.search(cl_remaining)
        ):
            cl_remaining = ""

        rebuilt_parts.append(cl_remaining)

    stripped = re.sub(r"\s+", " ", "".join(rebuilt_parts)).strip()
    stripped = re.sub(r"^[？?。！!；;，,\s]+|[？?。！!；;，,\s]+$", "", stripped).strip()
    return hits, stripped


def detect_unsupported_enterprise_facts(query: str) -> list[str]:
    hits, _ = extract_unsupported_enterprise_facts(query)
    return hits


def _detect_explicit_period(positive_q: str, prev_period: str | None) -> tuple[str | None, list[str], list[str]]:
    requested_months: list[str] = []
    for m1, m2 in _ANY_2026_MONTH_RE.findall(positive_q):
        num = int(m1 or m2)
        ym = f"2026-{num:02d}"
        if ym not in requested_months:
            requested_months.append(ym)

    out_of_window = [ym for ym in requested_months if ym not in ("2026-05", "2026-06")]
    if out_of_window:
        return None, requested_months, out_of_window

    has_05 = "2026-05" in requested_months or bool(_MONTH_05_RE.search(positive_q))
    has_06 = "2026-06" in requested_months or bool(_MONTH_06_RE.search(positive_q))
    has_cmp = bool(_COMPARE_CUE_RE.search(positive_q))

    if (has_05 and has_06) or has_cmp:
        return "compare_05_06", ["2026-05", "2026-06"], []
    if has_06:
        return "single_06", ["2026-06"], []
    if has_05:
        return "single_05", ["2026-05"], []

    if prev_period:
        if _REL_PREV_RE.search(positive_q):
            if prev_period in ("single_06", "compare_05_06"):
                return "single_05", ["2026-05"], []
            return None, ["2026-04"], ["2026-04"]
        if _REL_NEXT_RE.search(positive_q):
            if prev_period == "single_05":
                return "single_06", ["2026-06"], []
            return None, ["2026-07"], ["2026-07"]
        if _REL_SAME_RE.search(positive_q):
            return prev_period, [], []

    return None, [], []


def _split_out_of_scope_clauses(text: str) -> tuple[str, list[str], str]:
    segments = [c.strip() for c in re.split(r"[？?。！!；;，,]+", text) if c.strip()]
    in_scope_segments: list[str] = []
    oos_clauses: list[str] = []
    oos_hits: list[str] = []

    def _collect_tokens(s: str) -> None:
        for tok in _OOS_CLAUSE_CUE_RE.findall(s):
            if tok not in oos_hits:
                oos_hits.append(tok)

    for seg in segments:
        if not _OOS_CLAUSE_CUE_RE.search(seg):
            in_scope_segments.append(seg)
            continue

        has_v2_in_seg = bool(
            _SALES_RE.search(seg)
            or _PV_RE.search(seg)
            or _WHY_DROP_RE.search(seg)
            or _DRILLDOWN_RE.search(seg)
            or _KNOWLEDGE_RE.search(seg)
            or _PUBLIC_RE.search(seg)
            or _CAT_H_RE.search(seg)
            or _CAT_D_RE.search(seg)
            or _CAT_TOTAL_RE.search(seg)
            or _MONTH_05_RE.search(seg)
            or _MONTH_06_RE.search(seg)
        )
        if not has_v2_in_seg:
            oos_clauses.append(seg)
            _collect_tokens(seg)
            continue

        parts = _CN_CONJ_SPLIT_RE.split(seg)
        seg_in_scope_buf = ""
        pending_conj = ""
        for idx, part in enumerate(parts):
            if idx % 2 == 1:
                pending_conj = part
                continue
            piece = part.strip()
            if not piece:
                continue
            if _OOS_CLAUSE_CUE_RE.search(piece):
                oos_clauses.append(piece)
                _collect_tokens(piece)
                pending_conj = ""
            else:
                if seg_in_scope_buf:
                    seg_in_scope_buf += pending_conj + piece
                else:
                    seg_in_scope_buf = piece
                pending_conj = ""

        if seg_in_scope_buf.strip():
            in_scope_segments.append(seg_in_scope_buf.strip())

    return "。".join(in_scope_segments).strip(), oos_hits, "，".join(oos_clauses).strip()


def _detect_explicit_category(positive_q: str) -> str | None:
    has_h = bool(_CAT_H_RE.search(positive_q))
    has_d = bool(_CAT_D_RE.search(positive_q))
    has_total = bool(_CAT_TOTAL_RE.search(positive_q))
    has_drill = bool(_DRILLDOWN_RE.search(positive_q))

    if has_h and has_d:
        return "ALL"
    if has_drill and not has_h and not has_d:
        return "ALL"
    if has_h and not has_d and not has_total:
        return "H"
    if has_d and not has_h and not has_total:
        return "D"
    if has_total and not has_h and not has_d:
        return "TOTAL"
    return None


def parse_turn(query: str, role: str, session: SessionContext) -> ParsedTurn:
    raw = str(query or "").strip()
    positive_q = _strip_negations(raw)
    explicit_correction = bool(_CORRECTION_CUE_RE.search(raw))

    missing_enterprise, non_enterprise_q = extract_unsupported_enterprise_facts(positive_q)

    sales_scan_q = _TARGET_COMPOUND_RE.sub(" ", non_enterprise_q)
    sales_scan_q = _CONCEPT_SALES_COMPOUND_RE.sub(" ", sales_scan_q)
    sales_scan_q = re.sub(r"融资了?多少钱|融了多少钱|市值多少|估值多少", " ", sales_scan_q)

    warehouse_scan_q = re.sub(
        r"(?:什么是|解释一下|介绍一下|科普)\s*(?:[一-龥A-Za-z0-9、与和及]+?)(?:[？?。！!；;]|$)",
        " ",
        non_enterprise_q,
    )
    warehouse_scan_q = re.sub(r"\s+", " ", warehouse_scan_q).strip()

    wants_why_drop = bool(_WHY_DROP_RE.search(warehouse_scan_q))
    wants_pv = bool(_PV_RE.search(warehouse_scan_q))
    wants_drill = bool(_DRILLDOWN_RE.search(warehouse_scan_q))
    wants_sales = bool(_SALES_RE.search(sales_scan_q))
    wants_knowledge = bool(_KNOWLEDGE_RE.search(non_enterprise_q))
    wants_public = bool(_PUBLIC_RE.search(non_enterprise_q))

    explicit_period, requested_months, out_of_window = _detect_explicit_period(warehouse_scan_q, session.period_mode)
    explicit_cat = _detect_explicit_category(warehouse_scan_q)

    has_vol_focus = bool(_VOLUME_FOCUS_RE.search(warehouse_scan_q))
    has_prc_focus = bool(_PRICE_FOCUS_RE.search(warehouse_scan_q))
    metric_focus: str | None = None
    if has_vol_focus and not has_prc_focus:
        metric_focus = "volume"
    elif has_prc_focus and not has_vol_focus:
        metric_focus = "price"

    negation_had_sales = (
        (positive_q != raw) and bool(re.search(r"销售额|销售|成交额|销量|单价|收入", raw)) and not wants_sales
    )

    has_internal_warehouse_cue = bool(
        _MONTH_05_RE.search(warehouse_scan_q)
        or _MONTH_06_RE.search(warehouse_scan_q)
        or _COMPARE_CUE_RE.search(warehouse_scan_q)
        or _CAT_H_RE.search(warehouse_scan_q)
        or _CAT_D_RE.search(warehouse_scan_q)
        or _CAT_TOTAL_RE.search(warehouse_scan_q)
        or _OLD_YEAR_RE.search(warehouse_scan_q)
        or bool(out_of_window)
        or wants_why_drop
        or wants_pv
        or wants_drill
    )
    is_pure_concept = bool(
        (wants_knowledge or wants_public)
        and (_PURE_CONCEPT_CUE_RE.search(non_enterprise_q) or wants_public or not wants_sales)
        and not has_internal_warehouse_cue
        and not re.search(r"olist|巴西|\bM(?:0[1-9]|1[0-9]|20)\b", non_enterprise_q, re.I)
        and not _OOS_CLAUSE_CUE_RE.search(non_enterprise_q)
    )

    out_of_scope_subtopics: list[str] = []
    oos_subquery: str | None = None
    if not is_pure_concept and non_enterprise_q:
        v1_dec = analyze_intent(non_enterprise_q, capability="auto", mode="conversation", enable_l3_llm=False)
        v1_hit = bool(_OLD_YEAR_RE.search(non_enterprise_q) or _V1_DOMAIN_RE.search(non_enterprise_q))
        v1_route_fallback = v1_dec.primary_route in ("unsupported_dimension", "out_of_scope")
        if v1_hit or v1_route_fallback:
            is_strict_olist_v1 = bool(
                _OLD_YEAR_RE.search(non_enterprise_q)
                or re.search(
                    r"olist|巴西|\bM(?:0[1-9]|1[0-9]|20)\b|配送时长|超时率|准时率|取消率|差评率|平均评分|支付方式|运费合计|评论里|买家吐槽",
                    non_enterprise_q,
                    re.I,
                )
            )
            in_scope_part, oos_tokens, oos_clause_str = _split_out_of_scope_clauses(non_enterprise_q)
            has_in_scope_v2 = bool(
                not is_strict_olist_v1
                and in_scope_part
                and (
                    _SALES_RE.search(in_scope_part)
                    or _PV_RE.search(in_scope_part)
                    or _WHY_DROP_RE.search(in_scope_part)
                    or _DRILLDOWN_RE.search(in_scope_part)
                    or _KNOWLEDGE_RE.search(in_scope_part)
                    or _PUBLIC_RE.search(in_scope_part)
                    or (
                        negation_had_sales
                        and (
                            _CAT_H_RE.search(in_scope_part)
                            or _CAT_D_RE.search(in_scope_part)
                            or _CAT_TOTAL_RE.search(in_scope_part)
                        )
                    )
                )
            )
            if has_in_scope_v2 and (oos_tokens or v1_dec.unsupported_dimensions):
                out_of_scope_subtopics = list(dict.fromkeys((v1_dec.unsupported_dimensions or []) + oos_tokens))
                oos_subquery = oos_clause_str or "、".join(out_of_scope_subtopics)
                warehouse_scan_q = in_scope_part
                sales_scan_q = _CONCEPT_SALES_COMPOUND_RE.sub(" ", _TARGET_COMPOUND_RE.sub(" ", in_scope_part))
                wants_why_drop = bool(_WHY_DROP_RE.search(warehouse_scan_q))
                wants_pv = bool(_PV_RE.search(warehouse_scan_q))
                wants_drill = bool(_DRILLDOWN_RE.search(warehouse_scan_q))
                wants_sales = bool(_SALES_RE.search(sales_scan_q))
                wants_knowledge = bool(_KNOWLEDGE_RE.search(in_scope_part))
                wants_public = bool(_PUBLIC_RE.search(in_scope_part))
                explicit_period, requested_months, out_of_window = _detect_explicit_period(
                    warehouse_scan_q, session.period_mode
                )
                explicit_cat = _detect_explicit_category(warehouse_scan_q)
            else:
                is_v2_2026_sales = bool(
                    (
                        re.search(r"2026|H[-_\s]?0?[56]|D[-_\s]?0?[56]|家居|数码", non_enterprise_q, re.I)
                        or wants_pv
                        or wants_why_drop
                    )
                    and not is_strict_olist_v1
                    and not _OOS_CLAUSE_CUE_RE.search(non_enterprise_q)
                )
                if not is_v2_2026_sales:
                    return ParsedTurn(
                        raw_query=raw,
                        intent="fallback",
                        period_mode=None,
                        category_scope=None,
                        v1_reason=(
                            f"超出 V2 首版能力范围（{v1_dec.primary_route}/{v1_dec.router_layer}：{v1_dec.reasoning}），"
                            "委托 V1 处理。"
                        ),
                        missing_enterprise_topics=missing_enterprise,
                        v1_intent_meta=v1_dec.to_dict(),
                    )

    if is_pure_concept:
        return ParsedTurn(
            raw_query=raw,
            intent="knowledge",
            period_mode=None,
            category_scope=None,
            wants_knowledge=wants_knowledge or not wants_public,
            wants_public=wants_public,
            explicit_correction=explicit_correction,
            missing_enterprise_topics=missing_enterprise,
        )

    has_evidenced_data_intent = wants_why_drop or wants_pv or wants_drill or wants_sales or (explicit_cat is not None)
    if missing_enterprise and not has_evidenced_data_intent and not (wants_knowledge or wants_public):
        return ParsedTurn(
            raw_query=raw,
            intent="enterprise_no_basis",
            period_mode=None,
            category_scope=None,
            missing_enterprise_topics=missing_enterprise,
        )

    if out_of_window and not missing_enterprise:
        return ParsedTurn(
            raw_query=raw,
            intent="out_of_window",
            period_mode=None,
            category_scope=explicit_cat or session.category,
            explicit_correction=explicit_correction,
            requested_months=requested_months,
            out_of_window_months=out_of_window,
            out_of_scope_subtopics=out_of_scope_subtopics,
        )

    explicit_metric: str | None = None
    if (wants_knowledge or wants_public) and (has_evidenced_data_intent or explicit_period is not None):
        explicit_metric = "hybrid"
    elif wants_why_drop:
        explicit_metric = "why_drop"
    elif wants_pv:
        explicit_metric = "price_volume"
    elif wants_drill:
        explicit_metric = "drilldown"
    elif wants_sales:
        explicit_metric = "sales"
    elif explicit_cat is not None and (explicit_period is not None or negation_had_sales) and not missing_enterprise:
        explicit_metric = "sales"

    pending = session.pending_clarification
    inherited_period = False
    inherited_metric = False
    inherited_category = False

    period_mode = explicit_period
    metric = explicit_metric
    category_scope = explicit_cat

    if pending:
        slot = pending.get("slot")
        if slot == "month" and explicit_period is not None and metric is None:
            metric = pending.get("base_metric") or "sales"
            inherited_metric = True
            if category_scope is None and pending.get("base_category"):
                category_scope = pending.get("base_category")
                inherited_category = True
        elif slot == "metric" and metric is not None:
            if period_mode is None and pending.get("base_period"):
                period_mode = pending.get("base_period")
                inherited_period = True
            if category_scope is None and pending.get("base_category"):
                category_scope = pending.get("base_category")
                inherited_category = True

    if (
        metric is None
        and session.metric is not None
        and (
            explicit_period is not None
            or explicit_cat is not None
            or explicit_correction
            or re.search(r"那|再看|继续|呢|同样", raw)
        )
    ):
        metric = session.metric
        inherited_metric = True

    if period_mode is None and session.period_mode is not None and metric not in ("knowledge",):
        if metric in ("why_drop", "price_volume"):
            period_mode = "compare_05_06"
        else:
            period_mode = session.period_mode
            inherited_period = True

    if category_scope is None and session.category is not None and metric not in ("knowledge",):
        if metric == "drilldown" and role == "analyst":
            category_scope = "ALL"
        else:
            category_scope = session.category
            inherited_category = True

    if metric in ("why_drop", "price_volume") and period_mode is None:
        period_mode = "compare_05_06"
    if metric == "hybrid" and period_mode is None and (wants_why_drop or wants_pv):
        period_mode = "compare_05_06"

    if missing_enterprise and period_mode is None and (wants_knowledge or wants_public):
        return ParsedTurn(
            raw_query=raw,
            intent="knowledge",
            period_mode=None,
            category_scope=None,
            wants_knowledge=wants_knowledge,
            wants_public=wants_public,
            missing_enterprise_topics=missing_enterprise,
        )

    if metric is None:
        return ParsedTurn(
            raw_query=raw,
            intent="clarify",
            period_mode=period_mode,
            category_scope=category_scope,
            clarify_slot="metric",
            clarify_question="请问您希望执行哪项分析：销售查数、价量拆解（或下降归因）、品类下钻，还是电商知识/公开资料查询？",
        )

    if period_mode is None and metric in ("sales", "drilldown", "hybrid"):
        return ParsedTurn(
            raw_query=raw,
            intent="clarify",
            period_mode=None,
            category_scope=category_scope,
            wants_knowledge=wants_knowledge,
            wants_public=wants_public,
            clarify_slot="month",
            clarify_question="请问您要查看 2026年5月、2026年6月，还是 2026年5月→6月 对比？",
        )

    if category_scope is None:
        if role == "ops":
            category_scope = "H"
        elif role == "manager":
            category_scope = "TOTAL"
        else:
            category_scope = "ALL"

    return ParsedTurn(
        raw_query=raw,
        intent=metric,
        period_mode=period_mode,
        category_scope=category_scope,
        wants_knowledge=wants_knowledge,
        wants_public=wants_public,
        explicit_correction=explicit_correction,
        inherited_period=inherited_period,
        inherited_metric=inherited_metric,
        inherited_category=inherited_category,
        requested_months=requested_months,
        missing_enterprise_topics=missing_enterprise,
        out_of_scope_subtopics=out_of_scope_subtopics,
        oos_subquery=oos_subquery,
        metric_focus=metric_focus,
    )
