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

# DV-02 revision2 reconciliation M11 dimension, including the signed UNKNOWN bucket.
# Snapshot here so authorization never needs to connect to the warehouse.
KNOWN_OLIST_CATEGORIES: frozenset[str] = frozenset(
    {
        "UNKNOWN",
        "agro_industry_and_commerce",
        "air_conditioning",
        "art",
        "arts_and_craftmanship",
        "audio",
        "auto",
        "baby",
        "bed_bath_table",
        "books_general_interest",
        "books_imported",
        "books_technical",
        "cds_dvds_musicals",
        "christmas_supplies",
        "cine_photo",
        "computers",
        "computers_accessories",
        "consoles_games",
        "construction_tools_construction",
        "construction_tools_lights",
        "construction_tools_safety",
        "cool_stuff",
        "costruction_tools_garden",
        "costruction_tools_tools",
        "diapers_and_hygiene",
        "drinks",
        "dvds_blu_ray",
        "electronics",
        "fashio_female_clothing",
        "fashion_bags_accessories",
        "fashion_childrens_clothes",
        "fashion_male_clothing",
        "fashion_shoes",
        "fashion_sport",
        "fashion_underwear_beach",
        "fixed_telephony",
        "flowers",
        "food",
        "food_drink",
        "furniture_bedroom",
        "furniture_decor",
        "furniture_living_room",
        "furniture_mattress_and_upholstery",
        "garden_tools",
        "health_beauty",
        "home_appliances",
        "home_appliances_2",
        "home_comfort_2",
        "home_confort",
        "home_construction",
        "housewares",
        "industry_commerce_and_business",
        "kitchen_dining_laundry_garden_furniture",
        "la_cuisine",
        "luggage_accessories",
        "market_place",
        "music",
        "musical_instruments",
        "office_furniture",
        "party_supplies",
        "pc_gamer",
        "perfumery",
        "pet_shop",
        "portateis_cozinha_e_preparadores_de_alimentos",
        "security_and_services",
        "signaling_and_security",
        "small_appliances",
        "small_appliances_home_oven_and_coffee",
        "sports_leisure",
        "stationery",
        "tablets_printing_image",
        "telephony",
        "toys",
        "watches_gifts",
    }
)
_CATEGORY_INDEX = {cat.lower(): cat for cat in KNOWN_OLIST_CATEGORIES}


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
    "家居床品": "bed_bath_table",
    "美妆健康": "health_beauty",
    "钟表礼品": "watches_gifts",
    "玩具母婴": "toys",
    "潮流好物": "cool_stuff",
    "园艺工具": "garden_tools",
    "香水香氛": "perfumery",
    "母婴用品": "baby",
    "文具办公": "stationery",
    "箱包配饰": "fashion_bags_accessories",
    "办公家具": "office_furniture",
    "游戏主机": "consoles_games",
    "旅行箱包": "luggage_accessories",
    "建材工具": "construction_tools_construction",
    "家用电器": "home_appliances",
    "小家电": "small_appliances",
    "乐器影音": "musical_instruments",
    "家装建材": "home_construction",
    "整机电脑": "computers",
    "固话通讯": "fixed_telephony",
    "时尚鞋履": "fashion_shoes",
    "食品饮料": "food_drink",
    "生鲜食品": "food",
    "饮品酒水": "drinks",
    "综合图书": "books_general_interest",
    "专业图书": "books_technical",
    "平台精选": "market_place",
    "空调暖通": "air_conditioning",
    "厨卫家具": "kitchen_dining_laundry_garden_furniture",
    "大型家电": "home_appliances_2",
    "工业商用": "industry_commerce_and_business",
    "影音设备": "audio",
    "平板与打印": "tablets_printing_image",
    "艺术收藏": "art",
    "男装服饰": "fashion_male_clothing",
    "内衣泳装": "fashion_underwear_beach",
    "农工商用": "agro_industry_and_commerce",
    "节日礼品": "christmas_supplies",
    "园艺建材": "costruction_tools_garden",
    "照明灯具": "construction_tools_lights",
    "安全防护工具": "construction_tools_safety",
    "五金工具": "costruction_tools_tools",
    "安防监控": "signaling_and_security",
    "客厅家具": "furniture_living_room",
    "卧室家具": "furniture_bedroom",
    "舒适家纺": "home_confort",
    "居家家纺": "home_comfort_2",
    "咖啡与烘焙电器": "small_appliances_home_oven_and_coffee",
    "手工艺品": "arts_and_craftmanship",
    "进口图书": "books_imported",
    "摄影摄像": "cine_photo",
    "纸尿裤与护理": "diapers_and_hygiene",
    "影视碟片": "dvds_blu_ray",
    "女装服饰": "fashio_female_clothing",
    "运动服饰": "fashion_sport",
    "童装服饰": "fashion_childrens_clothes",
    "音乐唱片": "music",
    "派对用品": "party_supplies",
    "游戏电脑": "pc_gamer",
    "便携厨房料理电器": "portateis_cozinha_e_preparadores_de_alimentos",
    "音乐影音碟片": "cds_dvds_musicals",
    "鲜花绿植": "flowers",
    "床垫与软体家具": "furniture_mattress_and_upholstery",
    "精品厨具": "la_cuisine",
    "安防与服务": "security_and_services",
    "未归类商品": "UNKNOWN",
    "艺术品": "art",
}

_EXPLICIT_METRIC_CODE_RE = re.compile(r"(?<![A-Za-z0-9_])(M(?:0[1-9]|1[0-9]|20))(?![A-Za-z0-9_])", re.I)
_WORD = re.compile(r"[a-zA-Z0-9_]+")
_ALIAS = re.compile("|".join(sorted(CN_CATEGORY_ALIASES, key=len, reverse=True)))
_CATEGORY_ARG = re.compile(r"(?<![a-z0-9_])category\s*[:=]\s*([a-z0-9_]+)", re.I)
_QUERY_TERMS = frozenset(
    "category gmv aov mom brl sku and or m m01 m02 m03 m04 m05 m06 m07 m08 m09 m10 m11 m12 m13 m14 m15 m16 m17 m18 m19 m20".split()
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
    r"^(?:请问什么是|什么是|请问|解释一下|解释|说明一下|说明|介绍一下|介绍|科普|请说明|请解释|请给出|请列出)|"
    r"(?:的定义|定义是什么|口径是什么|怎么定义|(?:计算)?公式(?:是什么)?|计算口径(?:是什么)?|"
    r"统计口径(?:是什么)?|怎么算|如何计算|如何定义|是什么含义|是什么概念|口径说明|规则口径)[？?。.\s]*$",
    re.I,
)
_REAL_CONCEPT_TARGET_RE = re.compile(
    r"(?:定义|口径|公式|怎么定义|怎么算|如何计算|怎么计算|怎样计算|如何算|如何定义|含义|概念|原理|方法论|什么是)",
    re.I,
)
_REAL_ACTUAL_VALUE_CUE_RE = re.compile(
    r"201[6-9]|202[0-6]|\d{1,2}\s*月|同期|同一时期|同月|上期|本期|当期|上季度|上月|本月|去年|今年|近期|最近|"
    r"是多少|有多少|(?:有)?多大|有多高|有多低|多少单|几单|多少钱|几成|百分之几|"
    r"报出|报一下|顺便|同时|并告诉|并给出|并列出|并输出|并报出|并计算|"
    r"查一下|查下|查询|查看|查\s*M\d{2}|总额|实际|实值|实绩|数值|数字|数据|明细|百分比|分品类|各品类|按品类|每个品类|"
    r"算一下|计算一下|测算|统计一下|排名|排行|top\s*\d|前\d+",
    re.I,
)
_REAL_CONCEPT_MIXED_VALUE_RE = re.compile(
    r"(?:公式|定义|口径).{0,6}(?:和|与|及|以及|、|并|同时|顺便).{0,10}"
    r"(?:金额|销售额|订单数|占比|份额|百分比|实值|实绩|数值|数据|明细)|"
    r"[，,；;]\s*(?:并|并且|同时|顺便|还要|另外|再)",
    re.I,
)
_REFERENCE = r"它|这(?:个|项|一项)|该项|该个|该(?=指标|公式|定义)|前面|上面|上述|刚才|之前|上一个|前一个"
_REAL_ANAPHORA_RE = re.compile(_REFERENCE)
_M11_NAME = r"(?:品类|类目)(?:月贡献份额|销售贡献|贡献|占比|销售额)"
_M11_CODE = r"(?<![a-z0-9_])M11(?![a-z0-9_])"
_M11_TARGET = re.compile(rf"{_M11_CODE}(?:\s*{_M11_NAME})?|{_M11_NAME}(?:\s*[（(]?\s*{_M11_CODE}[）)]?)?", re.I)
_CONTEXTUAL_CONCEPT_TOKEN_RE = re.compile(
    r"\s+|[，,、。？！?!：:（）()]|"
    r"请问什么是|什么是|请问|请|帮我|麻烦|解释一下|解释|说明一下|说明|介绍一下|介绍|科普|"
    r"给出|列出|展示|告诉我|讲一下|"
    rf"那|(?:{_REFERENCE})(?:的)?(?:指标|一项|项)?|指标|"
    r"(?:计算)?公式(?:是什么)?|(?:计算|统计)?口径(?:是什么|说明)?|规则口径|"
    r"定义(?:是什么)?|怎么定义|怎么算|如何计算|如何定义|是什么含义|是什么概念|是什么|含义|概念|原理|方法论|"
    r"的|以及|和|与|及|是|为|呢|吗|一下|怎么计算|怎样计算|如何算|讲讲|再",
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
    """Match whole identifiers, longest Chinese aliases and explicit filter values in input order."""
    hits = []
    for m in _WORD.finditer(query):
        key = m.group().lower()
        if key in _CATEGORY_INDEX:
            hits.append((m.start(), _CATEGORY_INDEX[key]))
    for m in _CATEGORY_ARG.finditer(query):
        key = m[1].lower()
        hits.append((m.start(1), _CATEGORY_INDEX.get(key, key)))
    hits.extend((m.start(), CN_CATEGORY_ALIASES[m.group()]) for m in _ALIAS.finditer(query))
    return list(dict.fromkeys(cat for _, cat in sorted(hits)))


def unresolved_category_scope(query: str) -> bool:
    """Never silently drop an unknown token or treat a damaged filter as all categories."""
    if re.search(r"category\s*[:=](?!\s*[a-z0-9_])|未知品类|未知类目", query, re.I):
        return True
    if re.search(r"(?<![a-z0-9_])category(?!\s*[:=])|[a-z_]-[a-z_]", query, re.I):
        return True
    if re.search(r"[,，、]\s*$|[,，、]\s*[,，、]|(?:和|以及|与|及)\s*$", query):
        return True
    for word in _WORD.findall(query.lower()):
        if not word.isdecimal() and word not in _QUERY_TERMS and word not in _CATEGORY_INDEX:
            return True
    return False


def extract_explicit_metric_codes(query: str) -> list[str]:
    codes: list[str] = []
    for m in _EXPLICIT_METRIC_CODE_RE.findall(str(query or "")):
        up = m.upper()
        if up not in codes:
            codes.append(up)
    return codes


def has_metric_reference(query: str) -> bool:
    return bool(_REAL_ANAPHORA_RE.search(query))


# Normalize only closed grammatical forms, never free text between
# a definition and a second clause. Components must ask for meaning.
_COMPONENTS = re.compile(
    r"分[子母](?:\s*(?:和|与|、|及)?\s*分[子母])?\s*(?:各自|分别|各)?\s*"
    r"(?:代表什么|表示什么|指的?是什么|指什么|是什么|是指什么|的含义)"
)
_DEFINITION_STYLE = re.compile(
    r"能不能|可不可以|能否|是否可以|可以|能|请你|帮忙|帮我|我想(?:知道|了解)|想问一下|"
    r"(?:用|以)一句话|用通俗(?:易懂)?的?(?:话|语言)|简要|简单|简短|详细|具体|清楚|"
    r"(?:刚刚?|刚才|上面|前面|之前)(?:说|提到|讲|提及)的|"
    r"(?:讲|说|解释|说明|介绍)(?:一遍|一次)|给我|给一下|说一下|说说|讲解一下|讲解|讲一讲|"
    r"解释下|说明下|写出|写一下"
)


def _definition_wording(raw: str) -> str:
    raw = raw.replace("啥", "什么")
    raw = re.sub(r"(指的?是?|表示|代表)什么(?:意思|含义)?", "代表什么", raw)
    raw = _COMPONENTS.sub("公式", raw)
    raw = re.sub(r"代表什么|是?什么意思|意思|意义|(?:如何|怎么|怎样)理解|是什么(?=[？?。！!\s]*$)", "含义", raw)
    raw = re.sub(r"计算(?:方法|方式|规则|原理)|算法", "公式", raw)
    raw = re.sub(r"公式\s*(?:是怎样的|是什么样的|怎么写|如何写|怎样写)", "公式", raw)
    raw = re.sub(r"是?(?:怎样|如何|怎么)(?:计算|算)(?:出来)?的?", "如何计算", raw)
    return _DEFINITION_STYLE.sub(" ", raw)


def is_m11_concept(query: str, *, contextual: bool = False, manager: bool = False) -> bool:
    """Require a complete definition, never just a definition-shaped prefix."""
    raw = _definition_wording(query.strip()) if manager else query.strip()
    if not _REAL_CONCEPT_TARGET_RE.search(raw):
        return False
    subject = _M11_TARGET.search(raw)
    if not contextual and not subject:
        return False
    if subject and re.search(r"定义|公式|口径|含义|怎么算|如何计算", raw[: subject.start()]):
        return False
    # Remove only the named subject. Every remaining token must be neutral
    # or part of a definition. In particular a second metric or value fails.
    return _concept_tokens_only(_M11_TARGET.sub(" ", raw, count=1))


def is_complete_contextual_concept_query(query: str) -> bool:
    return has_metric_reference(query) and is_m11_concept(query, contextual=True)


def _concept_tokens_only(raw: str) -> bool:
    pos = 0
    while pos < len(raw):
        m = _CONTEXTUAL_CONCEPT_TOKEN_RE.match(raw, pos)
        if not m:
            return False
        pos = m.end()
    return True


def is_pure_real_concept_query(query: str) -> bool:
    """True only when query strictly asks for a concept/formula definition with no actual data cue."""
    raw = str(query or "").strip()
    if not raw:
        return False
    if _REAL_ACTUAL_VALUE_CUE_RE.search(raw) or _REAL_CONCEPT_MIXED_VALUE_RE.search(raw):
        return False
    if not _REAL_CONCEPT_TARGET_RE.search(raw):
        return False
    explicit_codes = extract_explicit_metric_codes(raw)
    if _M11_TARGET.search(raw):
        return is_m11_concept(raw)
    if has_metric_reference(raw) and not explicit_codes:
        return is_complete_contextual_concept_query(raw)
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
    manager_definition = role == "manager" and is_m11_concept(raw, manager=True)
    pure_concept = manager_definition or is_pure_real_concept_query(raw)
    explicit_codes = extract_explicit_metric_codes(raw)
    mentioned_cats = extract_real_categories_from_query(raw)
    if unresolved_category_scope(raw) and not pure_concept:
        mentioned_cats.append("未识别的筛选条件")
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
        if (
            not pure_concept
            or bool(mentioned_cats)
            or len(explicit_codes) > 1
            or bool(re.search(r"明细|拆解|对比|下钻|哪(?:个|些)品类|拆到品类", raw, re.I))
            or ("分别" in raw and not manager_definition)
        ):
            if (
                "M11" in explicit_codes
                or _M11_TARGET.search(raw)
                or mentions_drilldown
                or mentioned_cats
                or re.search(r"品类|类目", raw)
            ):
                return PermissionDecision(
                    allowed=False,
                    role=role,
                    policy=None,
                    reason=(
                        "权限不足：当前角色 manager 仅授权查询全站指标（M01–M10 / M12–M20）"
                        "以及 M11 的纯定义或计算公式，禁止查询 M11 实际数值、混合请求或按品类下钻明细。"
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
    # Only delegate an unscoped qualitative review request. Unknown Chinese
    # modifiers (including unrecognized brands) must not cross the boundary.
    if capability == "auto":
        residue = re.sub(
            r"请问|请|帮我|看看|分析|总结|概括|整理|一下|买家|用户|顾客|大家|评论|评价|原文|"
            r"里|中|都|主要|普遍|最|常见|吐槽|反馈|差评|问题|原因|内容|关于|什么|哪些|如何|怎么样|"
            r"物流|配送|快递|包装|质量|售后|服务|客服|商品描述|退款|退货|时效|体验|情况|"
            r"[的在有是了吗呢和与及，。？！、\s?,.!]",
            "",
            raw,
        )
        if residue:
            return False, "无法核实评论查询范围，已在委托前拒绝。"
    if principal.role == "analyst":
        return True, "ok"
    if principal.role not in ("ops", "manager"):
        return False, f"未知角色 {principal.role!r}，禁止委托。"
    if capability == "research":
        return (
            False,
            f"权限不足：角色 {principal.role!r} 不支持外部公开研究委托（v1_web_research），仅 analyst 可使用该能力。",
        )
    if extract_explicit_metric_codes(raw):
        return False, "权限不足：受限角色不得通过 V1 委托查询内部指标代码，请使用已签指标直查。"
    cats = extract_real_categories_from_query(raw)
    if unresolved_category_scope(raw) or re.search(r"品类|类目|金额|销量|销售|营收|订单|收入|占比|份额|分母|\d", raw):
        return False, "无法核实委托范围，已在调用前拒绝。"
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
    """Check only upstream business content. Receipts and local messages have distinct schemas."""
    if principal.role == "analyst":
        return None
    if (
        extract_real_categories_from_query(text)
        or _V1_WHOLE_SITE_CUE_RE.search(text)
        or _OPS_REAL_SIDE_CHANNEL_RE.search(text)
        or re.search(
            r"[零〇一二三四五六七八九十百千万亿两]+(?:点[零一二三四五六七八九]+)?\s*(?:元|单|件|万|亿|成)|百分之", text
        )
        or re.search(r"[a-zA-Z0-9_％%￥$]|\d|金额|收入|销售|营收|品类|类目|订单数|分母|万元|亿元|利润|单价|销量", text)
    ):
        return "无法核实委托内容的授权范围"
    return None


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
                if re.search(rf"(?<![a-z0-9_]){re.escape(ucat.lower())}(?![a-z0-9_])", low):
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
