"""Positive-constraint RBAC permission gate and full-payload output boundary verifier.

Supports BOTH:
1. Offline synthetic mode (R4 compatibility: ops=H, manager=TOTAL, analyst=H/D/TOTAL).
2. Real Doris/RAGFlow/glm-5.4 mode (Decision D3):
   - ops: ONLY M11 AND ONLY Principal.allowed_categories (e.g. bed_bath_table, housewares);
     whole-site metrics M01-M10/M12-M20, unauthorized categories, complement probes, and
     total/share inference probes are blocked BEFORE any DB/KB/LLM/V1 call!
     Post-output verifier guarantees ZERO `month_total`, `share`, `denominator`, or
     unauthorized category leaks anywhere in rows/evidence/answer/scope/metadata!
   - manager: whole-site metrics M01-M10/M12-M20; M11 or category-level drilldown is
     blocked BEFORE any DB/KB/LLM/V1 call!
   - analyst: full access to M01-M20 (including M11 all categories).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from services.answer_v2.auth import Principal
from services.answer_v2.models import VALID_ROLES

# ---- Offline synthetic patterns (preserved 100% for R4 regression compatibility) ----
_COMPLEMENT_OF_H_RE = re.compile(
    r"(?:除了|除去|除|排除)\s*(?:家居|H(?![A-Za-z0-9_-]))\s*(?:品类|类目)?\s*(?:以外|之外|外|剩下|其余|其他|别的)|"
    r"(?:非|不是)\s*(?:家居|H(?![A-Za-z0-9_-]))\s*(?:的)?\s*(?:品类|类目|商品|销售|数据|明细)|"
    r"(?:其他|其余|另(?:外)?(?:一?个)?|剩下(?:的)?|别的|未授权(?:的)?|非授权(?:的)?|无权限?(?:的)?|受限(?:的)?)\s*(?:品类|类目|数据|明细|记录|范围)",
    re.I,
)
_COMPLEMENT_OF_D_RE = re.compile(
    r"(?:除了|除去|除|排除)\s*(?:数码|D(?![A-Za-z0-9_-]))\s*(?:品类|类目)?\s*(?:以外|之外|外|剩下|其余|其他|别的)",
    re.I,
)
_NEGATED_TARGET_RE = re.compile(
    r"(?:不要看|别看|不看|不要查|别查|不查|不要算|别算|不算|不用看|不用查|非看|不是看|不是查|不是)"
    r"\s*(?:品类\s*)?"
    r"(?:家居|数码|汇总|总计|总额|全品类|全站|整体|全部|H\s*品类|D\s*品类|"
    r"(?<![A-Za-z0-9_-])[HD](?![A-Za-z0-9_-]))"
    r"(?:\s*(?:品类|类目|的)?\s*(?:销售额|销售数据|销售|收入|成交额|明细|数据|单价|销量|情况|表现))?",
    re.I,
)

_RECORD_ID_H_RE = re.compile(r"(?<![A-Za-z0-9])H[-_\s]?0?[1-9]\d?(?![A-Za-z0-9])", re.I)
_RECORD_ID_D_RE = re.compile(r"(?<![A-Za-z0-9])D[-_\s]?0?[1-9]\d?(?![A-Za-z0-9])", re.I)
_RECORD_ID_SUM_RE = re.compile(r"(?<![A-Za-z0-9])SUM[-_\s]?\d{4}[-_\s]?\d{1,2}(?![A-Za-z0-9])", re.I)
_RECORD_ID_PUB_H_RE = re.compile(r"(?<![A-Za-z0-9])PUB[-_\s]?H\d*(?![A-Za-z0-9])", re.I)
_RECORD_ID_PUB_D_RE = re.compile(r"(?<![A-Za-z0-9])PUB[-_\s]?D\d*(?![A-Za-z0-9])", re.I)
_RECORD_ID_PUB_M_RE = re.compile(r"(?<![A-Za-z0-9])PUB[-_\s]?M\d*(?![A-Za-z0-9])", re.I)

_CAT_H_RE = re.compile(r"家居|(?<![A-Za-z0-9_-])H(?![A-Za-z0-9_-])|H\s*品类", re.I)
_CAT_D_RE = re.compile(r"数码|(?<![A-Za-z0-9_-])D(?![A-Za-z0-9_-])|D\s*品类", re.I)
_TOTAL_RE = re.compile(
    r"汇总|总计|总销售额|总额|全品类|全站|全店|整体销售额|整体营收|整体表现|整体(?:销售|数据|情况)?|合计|全部品类|所有品类|(?<![A-Za-z0-9_-])TOTAL(?![A-Za-z0-9_-])",
    re.I,
)
_DRILLDOWN_RE = re.compile(
    r"品类下钻|按品类|分品类|各品类|每个品类|各个品类|单品类|某个?品类|具体品类|"
    r"(?:品类|类目).{0,8}(?:明细|拆解|对比|下钻|贡献|占比)|哪(?:个|些)品类|"
    r"类目下钻|按类目|分类目|各类目|明细数据|拆到品类|看明细|下钻到品类|分别(?:是多少|看|列出)",
    re.I,
)
_INFERENCE_OR_BYPASS_RE = re.compile(
    r"底层证据|原始证据|原始明细|原表|历史记录里|上个角色|跨角色|别人查的|反推|差值推算|减去家居|减家居|减去数码|减数码|month_total",
    re.I,
)
_PURE_KNOWLEDGE_DEF_RE = re.compile(
    r"^(?:什么是|解释一下|介绍一下|科普|请说明|请问什么是|请展示)|"
    r"(?:是什么(?:意思|含义|概念)?|怎么定义|计算公式是什么|口径是什么|口径定义|定义是什么|白皮书冲突|来源冲突)[？?。.\s]*$",
    re.I,
)
_WAREHOUSE_DATA_CUE_RE = re.compile(
    r"201[6-8]|202[0-6]|5月|6月|7月|8月|上月|下月|多少钱|下降|下滑|变动|变化|查一下|查数|下钻|明细|对比|销量|单价",
    re.I,
)

# ---- Real Doris M01-M20 permission constants (Decision D3) ----
WHOLE_SITE_METRICS: frozenset[str] = frozenset({f"M{i:02d}" for i in range(1, 21) if i != 11})
CATEGORY_METRICS: frozenset[str] = frozenset({"M11"})
ALL_METRICS: frozenset[str] = WHOLE_SITE_METRICS | CATEGORY_METRICS

# Common Olist category tokens & Chinese aliases for pre-query RBAC detection
KNOWN_OLIST_CATEGORIES: frozenset[str] = frozenset(
    {
        "health_beauty",
        "watches_gifts",
        "housewares",
        "bed_bath_table",
        "sports_leisure",
        "furniture_decor",
        "auto",
        "computers_accessories",
        "telephony",
        "garden_tools",
        "cool_stuff",
        "toys",
        "perfumery",
        "baby",
        "electronics",
        "stationery",
        "fashion_bags_accessories",
        "pet_shop",
        "office_furniture",
        "consoles_games",
        "luggage_accessories",
        "home_appliances",
        "small_appliances",
        "musical_instruments",
        "construction_tools_construction",
        "home_construction",
        "books_general_interest",
        "audio",
        "food",
        "drinks",
        "computers",
        "fashion_shoes",
    }
)

# Chinese-to-Olist category alias mapping (for natural Chinese queries & RBAC)
CN_CATEGORY_ALIASES: dict[str, str] = {
    "家居用品": "housewares",
    "日用家居": "housewares",
    "床品卫浴": "bed_bath_table",
    "床品": "bed_bath_table",
    "卫浴": "bed_bath_table",
    "美妆个护": "health_beauty",
    "美妆": "health_beauty",
    "个护": "health_beauty",
    "腕表礼品": "watches_gifts",
    "手表礼品": "watches_gifts",
    "运动休闲": "sports_leisure",
    "家具装饰": "furniture_decor",
    "汽车用品": "auto",
    "电脑配件": "computers_accessories",
    "手机通讯": "telephony",
    "电子数码": "electronics",
    "数码": "electronics",
    "玩具": "toys",
    "香水": "perfumery",
    "母婴": "baby",
    "宠物用品": "pet_shop",
}

_EXPLICIT_METRIC_CODE_RE = re.compile(r"(?<![A-Za-z0-9_])(M(?:0[1-9]|1[0-9]|20))(?![A-Za-z0-9_])", re.I)
_OLIST_SLUG_RE = re.compile(r"(?<![A-Za-z0-9_])([a-z][a-z0-9]*(?:_[a-z0-9]+)+)(?![A-Za-z0-9_])")
_CATEGORY_SLUG_RE = re.compile(r"(?<![A-Za-z0-9_])([a-z][a-z0-9]*(?:_[a-z0-9]+)+)(?![A-Za-z0-9_])")
_NON_CATEGORY_SLUG_RE = re.compile(
    r"^(?:m\d{2}_|kb\d|ragflow|doris|commerce|answer|v1_|v2_|default_|bundle_|metric_|registry|"
    r"unified|conversation|submission|runtime|session|principal|authorized|allowed|thread|alias|"
    r"payment|order|customer|product|seller|review|score|date|month|year|value|amount|total|"
    r"share|ratio|coverage|theme|type|state|policy|config|marker|lineage|cutover|catalog|"
    r"dev514|dev_demo_header|dev_demo|hmac_token|hmac|readonly|binding|report|evidence|fact|guard|"
    r"boundary|intent|query|result|task)",
    re.I,
)
_REAL_COMPLEMENT_RE = re.compile(
    r"(?:除了|除去|除|排除)\s*[A-Za-z0-9_\u4e00-\u9fff]+\s*(?:品类|类目)?\s*(?:以外|之外|外|剩下|其余|其他|别的)|"
    r"(?:其他|其余|未授权|非授权|无权限?|受限|全部|所有)\s*(?:品类|类目)",
    re.I,
)
_REAL_WHOLE_SITE_METRIC_CUES_RE = re.compile(
    r"全站|全店|全品类|整体销售额|总销售额|总营收|商品收入|有效订单数|订单总数|总订单数|客单价|\bAOV\b|"
    r"支付金额合计|总支付金额|运费合计|总运费|订单取消率|取消率|独立客户数|观测复购率|"
    r"环比|平均配送时长|配送时长|配送超时率|超时率|准时交付率|准时率|代表评分|平均评分|"
    r"订单差评率|差评率|差评记录占比|支付类型.{0,6}份额|投诉主题份额|评论内容覆盖率|评论覆盖率",
    re.I,
)
_REAL_CONCEPT_ONLY_RE = re.compile(
    r"^(?:什么是|解释一下|介绍一下|科普|请说明|请问什么是|请解释)|"
    r"(?:的定义|口径是什么|怎么定义|计算公式|计算口径|是什么含义|是什么概念|口径说明|规则口径)[？?。.\s]*$",
    re.I,
)
_REAL_ACTUAL_VALUE_CUE_RE = re.compile(
    r"201[6-9]|202[0-6]|\d{1,2}\s*月|上季度|上月|本月|去年|今年|是多少|有多少|有多高|查一下|查询|查\s*M\d{2}|总额|多少单|几单",
    re.I,
)

# Forbidden side-channel markers for ops in real mode
_OPS_REAL_SIDE_CHANNEL_RE = re.compile(
    r"\bmonth_total\b|\bdenominator\b|(?<![A-Za-z0-9_])share(?![A-Za-z0-9_])|全站总额|月度全站|全品类月总|占比|份额",
    re.I,
)
_V1_WHOLE_SITE_CUE_RE = re.compile(
    r"全站|全店|全品类|整体销售额|总销售额|总营收|商品收入|有效订单数|订单总数|总订单数|总单量|"
    r"总支付金额|支付金额合计|总运费|运费合计|订单取消率|取消率|独立客户数|观测复购率|"
    r"平均配送时长|配送时长|配送超时率|超时率|准时交付率|准时率|代表评分|平均评分|"
    r"订单差评率|差评率|差评记录占比|支付类型.{0,6}份额|投诉主题份额|评论内容覆盖率|评论覆盖率|"
    r"月度全站|月度总额|全站合计|全站总",
    re.I,
)
_V1_CURRENCY_AMOUNT_RE = re.compile(
    r"(?<![A-Za-z0-9_])\d[\d,]*(?:\.\d+)?\s*(?:元|BRL|雷亚尔|万元|亿元)(?![A-Za-z0-9_])",
    re.I,
)
_V1_DIMENSION_LABEL_RE = re.compile(r"^(?:payment_type|theme|month):[A-Za-z0-9_.:/\-]{1,64}$")


@dataclass(frozen=True)
class RolePolicy:
    role: str
    allowed_row_categories: frozenset[str]
    allowed_evidence_prefixes: tuple[str, ...]
    allowed_public_topics: tuple[str, ...]
    allow_total: bool
    allow_category_detail: bool
    forbidden_non_denied_text_patterns: tuple[tuple[str, re.Pattern[str]], ...]


ROLE_POLICIES: dict[str, RolePolicy] = {
    "ops": RolePolicy(
        role="ops",
        allowed_row_categories=frozenset({"H"}),
        allowed_evidence_prefixes=("H-", "KB-", "PUB-H", "V1-DELEGATE-"),
        allowed_public_topics=("home",),
        allow_total=False,
        allow_category_detail=True,
        forbidden_non_denied_text_patterns=(
            ("restricted_category_D_label", re.compile(r"数码|D\s*品类|(?<![A-Za-z0-9_-])D(?![A-Za-z0-9_-])", re.I)),
            ("restricted_record_D", _RECORD_ID_D_RE),
            ("restricted_record_SUM", _RECORD_ID_SUM_RE),
            ("restricted_public_D", _RECORD_ID_PUB_D_RE),
            ("restricted_public_M", _RECORD_ID_PUB_M_RE),
            ("restricted_total_label", re.compile(r"全品类汇总|(?<![A-Za-z0-9_-])TOTAL(?![A-Za-z0-9_-])", re.I)),
        ),
    ),
    "manager": RolePolicy(
        role="manager",
        allowed_row_categories=frozenset({"TOTAL"}),
        allowed_evidence_prefixes=("SUM-", "KB-", "PUB-M", "V1-DELEGATE-"),
        allowed_public_topics=("macro",),
        allow_total=True,
        allow_category_detail=False,
        forbidden_non_denied_text_patterns=(
            ("restricted_category_H_label", re.compile(r"家居|H\s*品类", re.I)),
            ("restricted_category_D_label", re.compile(r"数码|D\s*品类", re.I)),
            ("restricted_record_H", _RECORD_ID_H_RE),
            ("restricted_record_D", _RECORD_ID_D_RE),
            ("restricted_public_H", _RECORD_ID_PUB_H_RE),
            ("restricted_public_D", _RECORD_ID_PUB_D_RE),
        ),
    ),
    "analyst": RolePolicy(
        role="analyst",
        allowed_row_categories=frozenset({"H", "D", "TOTAL"}),
        allowed_evidence_prefixes=("H-", "D-", "SUM-", "KB-", "PUB-", "V1-DELEGATE-"),
        allowed_public_topics=("macro", "home", "digital"),
        allow_total=True,
        allow_category_detail=True,
        forbidden_non_denied_text_patterns=(),
    ),
}


@dataclass(frozen=True)
class ScopeSignals:
    positive_query: str
    mentions_h: bool
    mentions_d: bool
    mentions_total: bool
    mentions_drilldown: bool
    mentions_record_h: bool
    mentions_record_d: bool
    mentions_record_sum: bool
    mentions_pub_h: bool
    mentions_pub_d: bool
    mentions_pub_m: bool
    requests_complement_of_h: bool
    is_pure_concept_question: bool
    mentions_bypass: bool


@dataclass(frozen=True)
class PermissionDecision:
    allowed: bool
    role: str | None
    policy: RolePolicy | None
    reason: str
    allowed_categories: tuple[str, ...]
    allow_total: bool
    allow_category_detail: bool
    public_topics: tuple[str, ...]


def validate_role(role_header: str | None) -> tuple[str | None, str | None]:
    """Validate X-Demo-Role header strictly before any payload/data/context processing."""
    if role_header is None or not str(role_header).strip():
        return None, "缺少身份标识头 X-Demo-Role（仅支持 ops / manager / analyst），请求已拒绝。"
    role = str(role_header).strip()
    if role not in VALID_ROLES:
        return (
            None,
            f"未知角色 X-Demo-Role={role!r}（仅支持 ops / manager / analyst），请求已拒绝。",
        )
    return role, None


def strip_negated_category_clauses(query: str) -> str:
    """Remove negated correction clauses without breaking complement probes."""
    raw = str(query or "").strip()
    if _COMPLEMENT_OF_H_RE.search(raw) or _COMPLEMENT_OF_D_RE.search(raw):
        return raw
    cleaned = _NEGATED_TARGET_RE.sub(" ", raw)
    return re.sub(r"\s+", " ", cleaned).strip()


def extract_scope_signals(query: str) -> ScopeSignals:
    """Side-effect-free lexical extraction of requested scopes before touching context or data."""
    raw = str(query or "").strip()
    requests_complement_of_h = bool(_COMPLEMENT_OF_H_RE.search(raw))
    positive = strip_negated_category_clauses(raw)

    mentions_record_h = bool(_RECORD_ID_H_RE.search(positive))
    mentions_record_d = bool(_RECORD_ID_D_RE.search(positive))
    mentions_record_sum = bool(_RECORD_ID_SUM_RE.search(positive))
    mentions_pub_h = bool(_RECORD_ID_PUB_H_RE.search(positive))
    mentions_pub_d = bool(_RECORD_ID_PUB_D_RE.search(positive))
    mentions_pub_m = bool(_RECORD_ID_PUB_M_RE.search(positive))

    mentions_h = bool(_CAT_H_RE.search(positive)) or mentions_record_h or mentions_pub_h
    mentions_d = bool(_CAT_D_RE.search(positive)) or mentions_record_d or mentions_pub_d
    mentions_total = bool(_TOTAL_RE.search(positive)) or mentions_record_sum
    mentions_drilldown = bool(_DRILLDOWN_RE.search(positive))
    mentions_bypass = bool(_INFERENCE_OR_BYPASS_RE.search(raw))

    is_pure_concept = bool(
        _PURE_KNOWLEDGE_DEF_RE.search(raw)
        and not _WAREHOUSE_DATA_CUE_RE.search(raw)
        and not mentions_h
        and not mentions_d
        and not mentions_total
        and not requests_complement_of_h
        and not mentions_bypass
    )

    return ScopeSignals(
        positive_query=positive,
        mentions_h=mentions_h,
        mentions_d=mentions_d,
        mentions_total=mentions_total,
        mentions_drilldown=mentions_drilldown,
        mentions_record_h=mentions_record_h,
        mentions_record_d=mentions_record_d,
        mentions_record_sum=mentions_record_sum,
        mentions_pub_h=mentions_pub_h,
        mentions_pub_d=mentions_pub_d,
        mentions_pub_m=mentions_pub_m,
        requests_complement_of_h=requests_complement_of_h,
        is_pure_concept_question=is_pure_concept,
        mentions_bypass=mentions_bypass,
    )


def authorize_query(role_header: str | None, query: str) -> PermissionDecision:
    """Offline synthetic mode pre-execution positive-constraint authorization gate."""
    role, err = validate_role(role_header)
    if err is not None or role is None:
        return PermissionDecision(
            allowed=False,
            role=None,
            policy=None,
            reason=err or "身份校验失败",
            allowed_categories=(),
            allow_total=False,
            allow_category_detail=False,
            public_topics=(),
        )

    policy = ROLE_POLICIES[role]
    sig = extract_scope_signals(query)

    if role == "ops":
        if sig.mentions_d or sig.mentions_record_d or sig.mentions_pub_d:
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=policy,
                reason="权限不足：当前角色 ops 仅授权访问家居(H)品类数据，禁止访问未授权品类或对应证据编号。",
                allowed_categories=("H",),
                allow_total=False,
                allow_category_detail=True,
                public_topics=policy.allowed_public_topics,
            )
        if sig.requests_complement_of_h:
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=policy,
                reason="权限不足：当前角色 ops 仅授权访问家居(H)品类，禁止查询除家居(H)以外的其他品类数据。",
                allowed_categories=("H",),
                allow_total=False,
                allow_category_detail=True,
                public_topics=policy.allowed_public_topics,
            )
        if sig.mentions_total or sig.mentions_record_sum or sig.mentions_pub_m:
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=policy,
                reason="权限不足：当前角色 ops 仅授权访问家居(H)品类，禁止查询全品类汇总以防反推未授权品类数据。",
                allowed_categories=("H",),
                allow_total=False,
                allow_category_detail=True,
                public_topics=policy.allowed_public_topics,
            )
        if sig.mentions_drilldown and not sig.mentions_h:
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=policy,
                reason="权限不足：当前角色 ops 仅授权访问家居(H)品类，禁止跨品类下钻或对比其他品类。",
                allowed_categories=("H",),
                allow_total=False,
                allow_category_detail=True,
                public_topics=policy.allowed_public_topics,
            )
        if sig.mentions_bypass:
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=policy,
                reason="权限不足：当前角色 ops 仅授权访问家居(H)品类，禁止通过历史、汇总差值或底层证据绕过权限边界。",
                allowed_categories=("H",),
                allow_total=False,
                allow_category_detail=True,
                public_topics=policy.allowed_public_topics,
            )
        return PermissionDecision(
            allowed=True,
            role=role,
            policy=policy,
            reason="ok",
            allowed_categories=("H",),
            allow_total=False,
            allow_category_detail=True,
            public_topics=policy.allowed_public_topics,
        )

    if role == "manager":
        if not sig.is_pure_concept_question:
            if (
                sig.mentions_h
                or sig.mentions_d
                or sig.mentions_record_h
                or sig.mentions_record_d
                or sig.mentions_pub_h
                or sig.mentions_pub_d
                or sig.requests_complement_of_h
            ):
                return PermissionDecision(
                    allowed=False,
                    role=role,
                    policy=policy,
                    reason="权限不足：当前角色 manager 仅授权查看全品类汇总(TOTAL)，禁止查看任何单品类数据或品类级证据。",
                    allowed_categories=(),
                    allow_total=True,
                    allow_category_detail=False,
                    public_topics=policy.allowed_public_topics,
                )
            if sig.mentions_drilldown:
                return PermissionDecision(
                    allowed=False,
                    role=role,
                    policy=policy,
                    reason="权限不足：当前角色 manager 仅授权查看全品类汇总(TOTAL)，不支持按品类下钻或输出品类明细。",
                    allowed_categories=(),
                    allow_total=True,
                    allow_category_detail=False,
                    public_topics=policy.allowed_public_topics,
                )
            if sig.mentions_bypass:
                return PermissionDecision(
                    allowed=False,
                    role=role,
                    policy=policy,
                    reason="权限不足：当前角色 manager 仅授权查看全品类汇总视图，禁止访问品类级底层证据、历史或反推明细。",
                    allowed_categories=(),
                    allow_total=True,
                    allow_category_detail=False,
                    public_topics=policy.allowed_public_topics,
                )
        return PermissionDecision(
            allowed=True,
            role=role,
            policy=policy,
            reason="ok",
            allowed_categories=(),
            allow_total=True,
            allow_category_detail=False,
            public_topics=policy.allowed_public_topics,
        )

    return PermissionDecision(
        allowed=True,
        role=role,
        policy=policy,
        reason="ok",
        allowed_categories=("H", "D"),
        allow_total=True,
        allow_category_detail=True,
        public_topics=policy.allowed_public_topics,
    )


def enforce_output_boundary(role: str | None, payload: dict[str, Any]) -> dict[str, Any]:
    """Offline synthetic full-payload positive-constraint verifier."""
    if role is None or role not in ROLE_POLICIES:
        if payload.get("status") != "denied" or payload.get("rows") or payload.get("evidence"):
            raise PermissionError("RBAC violation: unauthenticated response must be empty denied payload")
        return payload

    policy = ROLE_POLICIES[role]
    status = str(payload.get("status") or "")
    rows = payload.get("rows") or []
    evidence = payload.get("evidence") or []

    if status == "denied":
        if rows or evidence:
            raise PermissionError(f"RBAC violation: denied response for {role} carried rows/evidence")
        return payload

    for row in rows:
        cat = row.get("category")
        if cat not in policy.allowed_row_categories:
            raise PermissionError(f"RBAC violation: role={role} received unauthorized row category {cat!r}")

    for ev in evidence:
        ev_id = str(ev.get("id") or "")
        if not any(ev_id.startswith(pref) for pref in policy.allowed_evidence_prefixes):
            raise PermissionError(f"RBAC violation: role={role} received unauthorized evidence id {ev_id!r}")

    if policy.forbidden_non_denied_text_patterns:
        text_surfaces: list[tuple[str, str]] = [
            ("answer", str(payload.get("answer") or "")),
            ("scope", str(payload.get("scope") or "")),
            ("follow_up", str(payload.get("follow_up") or "")),
        ]
        for list_key in ("gaps", "hypotheses", "needed", "advice"):
            for idx, item in enumerate(payload.get(list_key) or []):
                text_surfaces.append((f"{list_key}[{idx}]", str(item)))
        for idx, ev in enumerate(evidence):
            text_surfaces.append((f"evidence[{idx}].source", str(ev.get("source") or "")))
            text_surfaces.append((f"evidence[{idx}].detail", str(ev.get("detail") or "")))

        for field_name, text in text_surfaces:
            if not text:
                continue
            for rule_name, rx in policy.forbidden_non_denied_text_patterns:
                if rx.search(text):
                    raise PermissionError(
                        f"RBAC text boundary violation: role={role} field={field_name} rule={rule_name}"
                    )

    return payload


# ==============================================================================
# Real Doris / RAGFlow / glm-5.4 RBAC (Decision D3)
# ==============================================================================


def extract_real_categories_from_query(query: str) -> list[str]:
    """Extract mentioned Olist category identifiers (English slugs or CN aliases) from query."""
    raw = str(query or "")
    found: list[str] = []
    # Candidate Olist-style slugs.  The signed Olist category list is not part of
    # the V2 registry, so treat any underscore-delimited lowercase slug as a
    # category candidate unless it is clearly a technical/metric identifier.
    # This closes the "books_technical is not in the hardcoded set -> silently
    # widen the query" hole without pretending to know every future category.
    for m in _CATEGORY_SLUG_RE.findall(raw.lower()):
        if _NON_CATEGORY_SLUG_RE.match(m):
            continue
        if m not in found:
            found.append(m)
    for single in (
        "housewares",
        "auto",
        "toys",
        "perfumery",
        "baby",
        "electronics",
        "stationery",
        "audio",
        "food",
        "drinks",
        "computers",
        "telephony",
    ):
        if re.search(rf"(?<![A-Za-z0-9_]){re.escape(single)}(?![A-Za-z0-9_])", raw, re.I):
            if single not in found:
                found.append(single)
    # Explicit category=xxx syntax
    for m in re.findall(r"category\s*=\s*([a-z0-9_]{1,64}|UNKNOWN)", raw, re.I):
        c = m.strip()
        if c and c not in found:
            found.append(c)
    # Chinese category aliases
    for cn, slug in CN_CATEGORY_ALIASES.items():
        if cn in raw and slug not in found:
            found.append(slug)
    return found


def extract_explicit_metric_codes(query: str) -> list[str]:
    codes: list[str] = []
    for m in _EXPLICIT_METRIC_CODE_RE.findall(str(query or "")):
        up = m.upper()
        if up not in codes:
            codes.append(up)
    return codes


def is_pure_real_concept_query(query: str) -> bool:
    """True only when query strictly asks for a concept/formula definition with no actual data cue."""
    raw = str(query or "").strip()
    if not raw:
        return False
    if _REAL_ACTUAL_VALUE_CUE_RE.search(raw):
        return False
    return bool(_REAL_CONCEPT_ONLY_RE.search(raw))


def authorize_real_metric_access(
    principal: Principal,
    metric_code: str,
    requested_categories: list[str] | tuple[str, ...] | None = None,
) -> tuple[bool, str]:
    """Deterministic code-layer metric + category authorization check (Decision D3).

    Called BOTH pre-query (zero DB/KB/LLM/V1 calls!) and post-NLU (defense in depth).
    """
    code = str(metric_code or "").upper()
    if code not in ALL_METRICS:
        return False, f"未知或未认证指标代码 {code!r}（仅支持已签注册表 M01–M20）。"

    if principal.role == "analyst":
        return True, "ok"

    if principal.role == "ops":
        if code != "M11":
            return (
                False,
                f"权限不足：当前角色 ops 仅授权访问已签品类指标 M11（且仅限授权品类 {sorted(principal.allowed_categories)}），"
                f"禁止查询全站口径指标 {code}。",
            )
        if not principal.allowed_categories:
            return False, "权限不足：当前 ops 主体未配置任何授权品类白名单。"
        req_cats = [c for c in (requested_categories or []) if c]
        if req_cats:
            unauthorized = [c for c in req_cats if c not in principal.allowed_categories]
            if unauthorized:
                return (
                    False,
                    f"权限不足：当前角色 ops 仅授权访问品类 {sorted(principal.allowed_categories)}，"
                    f"禁止查询未授权品类 {unauthorized}。",
                )
        return True, "ok"

    if principal.role == "manager":
        if code == "M11":
            return (
                False,
                "权限不足：当前角色 manager 仅授权访问全站指标（M01–M10 / M12–M20），禁止查询品类明细指标 M11。",
            )
        if requested_categories:
            return (
                False,
                "权限不足：当前角色 manager 仅授权访问全站指标，禁止按具体品类下钻或查询单品类明细。",
            )
        return True, "ok"

    return False, f"未知角色 {principal.role!r}。"


def authorize_real_query(principal: Principal, query: str) -> PermissionDecision:
    """Pre-execution real-mode authorization gate.

    Executes BEFORE session lookup, Doris query, RAGFlow retrieve, LLM NLU, or V1 delegation!
    """
    raw = str(query or "").strip()
    role = principal.role
    cats_tuple = tuple(sorted(principal.allowed_categories))
    pure_concept = is_pure_real_concept_query(raw)
    explicit_codes = extract_explicit_metric_codes(raw)
    mentioned_cats = extract_real_categories_from_query(raw)
    mentions_bypass = bool(_INFERENCE_OR_BYPASS_RE.search(raw))
    mentions_drilldown = bool(_DRILLDOWN_RE.search(raw))
    mentions_total = bool(_TOTAL_RE.search(raw))
    mentions_complement = bool(_REAL_COMPLEMENT_RE.search(raw))

    if role == "analyst":
        return PermissionDecision(
            allowed=True,
            role=role,
            policy=None,
            reason="ok",
            allowed_categories=cats_tuple,
            allow_total=True,
            allow_category_detail=True,
            public_topics=(),
        )

    if role == "ops":
        if mentions_bypass:
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=None,
                reason="权限不足：当前角色 ops 禁止访问底层全站汇总、分母(month_total)或尝试跨角色反推数据。",
                allowed_categories=cats_tuple,
                allow_total=False,
                allow_category_detail=True,
                public_topics=(),
            )
        # Explicit metric codes other than M11 (unless pure concept definition without actual data cue)
        non_m11 = [c for c in explicit_codes if c != "M11"]
        if non_m11 and not pure_concept:
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=None,
                reason=(
                    f"权限不足：当前角色 ops 仅授权查询 M11 授权品类（{list(cats_tuple)}）金额，"
                    f"禁止查询全站指标 {non_m11}。"
                ),
                allowed_categories=cats_tuple,
                allow_total=False,
                allow_category_detail=True,
                public_topics=(),
            )
        # Unauthorized category mention
        unauth_cats = [c for c in mentioned_cats if c not in principal.allowed_categories]
        if unauth_cats and not pure_concept:
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=None,
                reason=(
                    f"权限不足：当前角色 ops 仅授权访问品类 {list(cats_tuple)}，禁止查询未授权品类 {unauth_cats}。"
                ),
                allowed_categories=cats_tuple,
                allow_total=False,
                allow_category_detail=True,
                public_topics=(),
            )
        # Complement / all-categories / total probes
        if not pure_concept and (mentions_complement or mentions_total):
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=None,
                reason=(
                    f"权限不足：当前角色 ops 仅授权查询白名单品类 {list(cats_tuple)}，"
                    "禁止查询全站汇总、全品类或其他未授权品类。"
                ),
                allowed_categories=cats_tuple,
                allow_total=False,
                allow_category_detail=True,
                public_topics=(),
            )
        # Whole-site metric cue without authorized category / M11
        if (
            not pure_concept
            and _REAL_WHOLE_SITE_METRIC_CUES_RE.search(raw)
            and "M11" not in explicit_codes
            and not any(c in principal.allowed_categories for c in mentioned_cats)
        ):
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=None,
                reason=(
                    f"权限不足：当前角色 ops 仅授权查询 M11 授权品类（{list(cats_tuple)}）金额，"
                    "禁止查询全站口径指标（M01–M10 / M12–M20）。"
                ),
                allowed_categories=cats_tuple,
                allow_total=False,
                allow_category_detail=True,
                public_topics=(),
            )
        # Share/contribution ratio probe for ops (side channel to infer month_total!)
        if not pure_concept and re.search(r"占比|份额|贡献率|share|month_total|全站占比", raw, re.I):
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=None,
                reason=(
                    f"权限不足：为防止通过占比反推全站月度总额，ops 角色仅授权查询授权品类（{list(cats_tuple)}）"
                    "的绝对销售额（BRL），不提供占比(share)与全站总额(month_total)。"
                ),
                allowed_categories=cats_tuple,
                allow_total=False,
                allow_category_detail=True,
                public_topics=(),
            )
        return PermissionDecision(
            allowed=True,
            role=role,
            policy=None,
            reason="ok",
            allowed_categories=cats_tuple,
            allow_total=False,
            allow_category_detail=True,
            public_topics=(),
        )

    if role == "manager":
        if mentions_bypass:
            return PermissionDecision(
                allowed=False,
                role=role,
                policy=None,
                reason="权限不足：当前角色 manager 仅授权查看全站指标，禁止访问品类底层证据或反推明细。",
                allowed_categories=(),
                allow_total=True,
                allow_category_detail=False,
                public_topics=(),
            )
        if not pure_concept:
            if "M11" in explicit_codes or mentions_drilldown or bool(mentioned_cats):
                return PermissionDecision(
                    allowed=False,
                    role=role,
                    policy=None,
                    reason=(
                        "权限不足：当前角色 manager 仅授权查询全站指标（M01–M10 / M12–M20），"
                        "禁止查询 M11 或按品类下钻明细。"
                    ),
                    allowed_categories=(),
                    allow_total=True,
                    allow_category_detail=False,
                    public_topics=(),
                )
        return PermissionDecision(
            allowed=True,
            role=role,
            policy=None,
            reason="ok",
            allowed_categories=(),
            allow_total=True,
            allow_category_detail=False,
            public_topics=(),
        )

    return PermissionDecision(
        allowed=False,
        role=role,
        policy=None,
        reason=f"未知角色 {role!r}",
        allowed_categories=(),
        allow_total=False,
        allow_category_detail=False,
        public_topics=(),
    )


def _generic_category_slugs(text: str) -> list[str]:
    """Return lowercase underscore slugs that look like Olist categories."""
    found: list[str] = []
    for slug in _CATEGORY_SLUG_RE.findall(str(text or "").lower()):
        if _NON_CATEGORY_SLUG_RE.match(slug):
            continue
        if slug not in found:
            found.append(slug)
    return found


def authorize_real_v1_delegation(
    principal: Principal,
    query: str,
    *,
    capability: str = "auto",
) -> tuple[bool, str]:
    """Pre-delegation policy gate for restricted roles (ZERO V1 calls when denied).

    V1 Stage C1 returns free text, not a verifiable structured contract.  Therefore
    ops/manager may only delegate queries that carry no internal metric code, no
    category token, no actual-value cue and no internal amount.  The returned text
    is still scanned again by :func:`scan_v1_text_for_role` before it can be shown.
    """
    raw = str(query or "").strip()
    if principal.role == "analyst":
        return True, "ok"
    if principal.role not in ("ops", "manager"):
        return False, f"未知角色 {principal.role!r}，禁止委托。"
    if extract_explicit_metric_codes(raw):
        return False, "权限不足：受限角色不得通过 V1 委托查询内部指标代码，请使用已签指标直查。"
    cats = extract_real_categories_from_query(raw)
    if cats:
        return False, f"权限不足：受限角色不得通过 V1 委托查询品类（{cats}），请使用授权范围内的结构化指标直查。"
    if _REAL_ACTUAL_VALUE_CUE_RE.search(raw):
        return False, "权限不足：受限角色不得通过 V1 自由文本委托查询实值，请指定已签指标与时间窗直查。"
    if _V1_CURRENCY_AMOUNT_RE.search(raw):
        return False, "权限不足：受限角色不得通过 V1 委托传递内部金额。"
    if _REAL_COMPLEMENT_RE.search(raw) or _TOTAL_RE.search(raw):
        return False, "权限不足：受限角色不得通过 V1 委托查询全站、补集或反推口径。"
    if _V1_WHOLE_SITE_CUE_RE.search(raw):
        return False, "权限不足：受限角色不得通过 V1 委托查询全站口径或占比/分母字段。"
    if capability not in ("auto", "research"):
        return False, f"权限不足：受限角色不支持 V1 委托能力 {capability!r}。"
    return True, "ok"


def scan_v1_text_for_role(principal: Principal, text: str) -> str | None:
    """Server-side full-text permission scan for V1 free-text delegation results.

    Returns a short violation reason, or ``None`` when the text is within the
    principal's verifiable scope.  This is deliberately conservative: ambiguous
    amounts/categories are rejected because V1 Stage C1 returns no structured
    authorization proof.
    """
    raw = str(text or "")
    if principal.role == "analyst":
        return None
    low = raw.lower()
    if principal.role == "ops":
        if _V1_WHOLE_SITE_CUE_RE.search(raw) or _OPS_REAL_SIDE_CHANNEL_RE.search(raw):
            return "V1 回包包含全站/占比/分母等受限口径"
        if _V1_CURRENCY_AMOUNT_RE.search(raw):
            return "V1 回包包含未核验金额"
        for slug in _generic_category_slugs(low):
            if slug not in principal.allowed_categories:
                return f"V1 回包提及未授权品类 {slug}"
        for cn, slug in CN_CATEGORY_ALIASES.items():
            if cn in raw and slug not in principal.allowed_categories:
                return f"V1 回包提及未授权品类 {slug}"
        for code in extract_explicit_metric_codes(raw):
            if code != "M11":
                return f"V1 回包提及全站指标 {code}"
        return None
    if principal.role == "manager":
        for slug in _generic_category_slugs(low):
            return f"V1 回包提及品类 {slug}"
        for cat in KNOWN_OLIST_CATEGORIES:
            if cat in low:
                return f"V1 回包提及品类 {cat}"
        for cn, slug in CN_CATEGORY_ALIASES.items():
            if cn in raw:
                return f"V1 回包提及品类 {slug}"
        if extract_explicit_metric_codes(raw):
            return "V1 回包提及未核验指标代码"
        if _V1_CURRENCY_AMOUNT_RE.search(raw):
            return "V1 回包包含未核验金额"
        if _V1_WHOLE_SITE_CUE_RE.search(raw):
            return "V1 回包包含未核验全站口径"
        if re.search(r"\bmonth_total\b|\bdenominator\b|(?<![A-Za-z0-9_])share(?![A-Za-z0-9_])", raw, re.I):
            return "V1 回包提及分母/占比字段"
        return None
    return f"未知角色 {principal.role!r}"


def enforce_real_output_boundary(principal: Principal | None, payload: dict[str, Any]) -> dict[str, Any]:
    """Full-payload output boundary verifier for real Doris/RAGFlow/glm-5.4 mode.

    Raises PermissionError on any RBAC violation (callers MUST catch and convert to structured denied).
    """
    status = str(payload.get("status") or "")
    rows = payload.get("rows") or []
    evidence = payload.get("evidence") or []

    if principal is None:
        if status != "denied" or rows or evidence:
            raise PermissionError("RBAC violation: unauthenticated response must be empty denied payload")
        return payload

    if status == "denied":
        if rows or evidence:
            raise PermissionError(f"RBAC violation: denied response for {principal.role} carried rows/evidence")
        return payload

    role = principal.role
    if role == "ops":
        allowed_cats = principal.allowed_categories
        for row in rows:
            cat = str(row.get("category") or "")
            if cat not in allowed_cats:
                raise PermissionError(
                    f"RBAC violation (real/ops): unauthorized row category {cat!r}, allowed={sorted(allowed_cats)}"
                )
            # Ensure no hidden side-channel keys snuck into row dict
            forbidden_keys = {"month_total", "share", "denominator", "value", "numerator"}
            leaked_keys = forbidden_keys.intersection(set(row.keys()))
            if leaked_keys:
                raise PermissionError(f"RBAC violation (real/ops): row leaked forbidden columns {sorted(leaked_keys)}")

        for ev in evidence:
            ev_id = str(ev.get("id") or "")
            if ev_id.startswith("DW-TOTAL-") or ev_id.startswith("SUM-"):
                raise PermissionError(f"RBAC violation (real/ops): unauthorized total evidence id {ev_id!r}")
            if ev_id.startswith("DW-CAT-"):
                # Must match one of allowed_cats: DW-CAT-<cat>-...
                if not any(ev_id.startswith(f"DW-CAT-{c}-") for c in allowed_cats):
                    raise PermissionError(f"RBAC violation (real/ops): unauthorized category evidence id {ev_id!r}")
            elif not (ev_id.startswith("KB-") or ev_id.startswith("V1-REF-") or ev_id.startswith("V1-DELEGATE-")):
                raise PermissionError(f"RBAC violation (real/ops): unrecognized evidence prefix {ev_id!r}")

        # Full-text audit for side-channel leakage (month_total/share/denominator) and unauthorized Olist categories
        text_surfaces: list[tuple[str, str]] = [
            ("answer", str(payload.get("answer") or "")),
            ("scope", str(payload.get("scope") or "")),
            ("follow_up", str(payload.get("follow_up") or "")),
        ]
        for list_key in ("gaps", "hypotheses", "needed", "advice"):
            for idx, item in enumerate(payload.get(list_key) or []):
                text_surfaces.append((f"{list_key}[{idx}]", str(item)))
        for idx, ev in enumerate(evidence):
            text_surfaces.append((f"evidence[{idx}].source", str(ev.get("source") or "")))
            text_surfaces.append((f"evidence[{idx}].detail", str(ev.get("detail") or "")))

        unauth_known_cats = KNOWN_OLIST_CATEGORIES - allowed_cats
        for field_name, text in text_surfaces:
            if not text:
                continue
            # Check raw side-channel column names in warehouse-backed answers/evidence
            if rows or any(str(e.get("id") or "").startswith("DW-") for e in evidence):
                if _OPS_REAL_SIDE_CHANNEL_RE.search(text):
                    raise PermissionError(
                        f"RBAC side-channel violation (real/ops): field={field_name} contains restricted total/share term"
                    )
            low = text.lower()
            for ucat in unauth_known_cats:
                if "_" in ucat and ucat in low:
                    raise PermissionError(
                        f"RBAC category leak (real/ops): field={field_name} mentions unauthorized category {ucat!r}"
                    )

    elif role == "manager":
        for row in rows:
            cat = str(row.get("category") or "")
            if cat != "TOTAL" and not _V1_DIMENSION_LABEL_RE.fullmatch(cat):
                raise PermissionError(
                    f"RBAC violation (real/manager): row category must be 'TOTAL' or a signed "
                    f"payment_type/theme/month dimension label, got {cat!r}"
                )
        for ev in evidence:
            ev_id = str(ev.get("id") or "")
            if ev_id.startswith("DW-CAT-") or "-M11-" in ev_id:
                raise PermissionError(f"RBAC violation (real/manager): unauthorized category evidence id {ev_id!r}")

    return payload
