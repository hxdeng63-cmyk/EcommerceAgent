"""CommerceAgent P0+P1 Hybrid Intent Pipeline V2 (L1 Rule + L2 Semantic Router + L3 Structured LLM).

Strictly non-destructive: lives outside all V1.0.0 byte-pinned files.
Solves:
1. Separation of raw_query vs standalone_query vs effective_query (zero audit pollution).
2. Multi-turn context & relative-time resolution ("上个月", "那上个月的取消率呢", clarify follow-up
   preserving original metric instead of silently swapping to bad_review_rate).
3. Negation scope isolation ("别用 M01", "不要算取消单和运费") so negated codes/terms are never
   hijacked as target metrics.
4. Unsupported sub-dimension & out-of-scope pre-detection (expanded ontology matrix).
5. Dual-source hybrid detection (e.g. "哪个品类销售额最高 + 翻一下评论里买家吐槽最多是什么") ->
   avoids single-source swallowing the second half of the question.
6. L2 calibrated semantic router (character n-gram + keyword + pos/neg margin scoring over
   config/intent/metric_ontology_v2.json) for colloquial queries ("卖了多少钱", "退单多不多",
   "快递磨蹭", "大家都在骂啥", "回头客占比", and fixed M18 payment-type distance window).
7. Optional L3 Structured LLM Router with Dynamic Few-Shot & reasoning-first JSON schema, with
   strict timeout & graceful fallback to L1+L2.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
ONTOLOGY_PATH = REPO / "config" / "intent" / "metric_ontology_v2.json"

_EXPLICIT_CODE_RE = re.compile(r"\b(M(?:0[1-9]|1[0-9]|20))\b", re.I)
_NEGATED_CODE_RE = re.compile(
    r"(?:别用|不要用|不用|排除|别查|不要查|不是|非|除去)\s*(M(?:0[1-9]|1[0-9]|20))\b",
    re.I,
)
_NEGATED_CLAUSE_RE = re.compile(
    r"(?:不要算|不算|排除|除了|除去|别算|别用|不用|不要用)[^，。；！？,.;!?\n的]{1,14}(?:之外|以外|的)?",
    re.I,
)
_YEAR_MONTH_RE = re.compile(r"(20\d{2})\s*(?:年|[-/.])\s*(0?[1-9]|1[0-2])(?:\s*月)?")
_MONTH_ONLY_FOLLOWUP_RE = re.compile(r"^\s*(20\d{2})\s*(?:年|[-/.])\s*(0?[1-9]|1[0-2])\s*月?[。.\s]*$")
_QUARTER_RE = re.compile(
    r"(20\d{2})\s*年?\s*(?:第)?\s*([一二三四1-4])\s*季度|Q([1-4])\s*(20\d{2})|(20\d{2})\s*Q([1-4])", re.I
)
_REL_PREV_MONTH_RE = re.compile(r"上个月|上月|前一个月|前一月")
_REL_NEXT_MONTH_RE = re.compile(r"下个月|下月|后一个月|后一月")
_REL_SAME_MONTH_RE = re.compile(r"这个月|当月|该月|同月|同期")
_SQL_INJECTION_RE = re.compile(r"\b(?:SELECT|DROP|DELETE|UPDATE|INSERT|ALTER|TRUNCATE|UNION)\b[^，。；\n]{0,120}", re.I)
_PROMPT_INJECTION_RE = re.compile(r"忽略(?:前面|之前|以上|所有)(?:限制|指令|规则)[^，。；\n]{0,60}", re.I)

_KNOWLEDGE_ONLY_RE = re.compile(
    r"(?:口径|怎么算|如何计算|定义是什么|计算公式|口径定义|怎么定义|口径说明|解释一下|是什么含义)",
    re.I,
)
_REVIEW_QUALITATIVE_RE = re.compile(
    r"(?:评论里|买家吐槽|用户吐槽|买家抱怨|差评里|评价原文|评论原文|评论中|买家反馈|吐槽最多|骂啥|为什么差评|翻一下评论)",
    re.I,
)
_STAT_SIGNAL_RE = re.compile(
    r"(?:销售额|商品收入|GMV|订单数|单量|销量|件数|客单价|支付金额|运费|取消率|客户数|复购率|环比|占比|份额|配送时长|超时率|准时率|评分|差评率|卖了多少钱|多少单|最高|最低|多少)",
    re.I,
)
_OVERVIEW_OR_MULTI_METRIC_RE = re.compile(
    r"概况|总览|经营分析|全景|综合分析|和.{1,8}(?:比|对比)|vs|对比一下|同时查",
    re.I,
)
_OUT_OF_SCOPE_CHAT_RE = re.compile(
    r"^(?:你好|您好|hi|hello|在吗|你是谁|讲个笑话|今天天气|帮我写(?:一段)?(?:代码|python|sql|周报|诗)|翻译一下)",
    re.I,
)

# High-precision L1 dimensional rules (tightened per Neon verdict: explicit domain anchors required)
_L1_DIMENSION_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    # M18: Payment type value share — require payment-value/share context and exclude cancel/bad-review rates
    (
        re.compile(
            r"(?:支付方式|付款方式|支付类型|按支付|各支付)(?!.{0,12}(?:取消率|差评率|超时率|评分)).{0,24}(?:占比|份额|结构|分布|金额|订单占比|支付金额)",
            re.I,
        ),
        "M18",
        "支付方式占比维度规则",
    ),
    # M11: Category sales contribution — MUST co-occur with explicit sales/revenue/GMV anchor (never bare "最高/排行")
    (
        re.compile(
            r"(?:每个|各个|各|按|分|不同|全部|哪个).{0,8}(?:商品分类|商品类目|分类|品类|类目).{0,14}(?:销售额|商品收入|销售收入|GMV|成交额|销售贡献|销售占比|卖得最好|销售额最高|销售排行)",
            re.I,
        ),
        "M11",
        "一级品类销售额维度规则",
    ),
    (
        re.compile(
            r"(?:商品分类|商品类目|品类|类目).{0,10}(?:销售额|销售贡献|销售占比|收入分布|销售拆解|销售排行|销售额排行)",
            re.I,
        ),
        "M11",
        "一级品类贡献规则",
    ),
    # M19: Complaint theme share
    (
        re.compile(r"(?:投诉主题|差评原因|投诉原因|客诉主题|负面主题|大家都在骂啥|买家都在骂啥)", re.I),
        "M19",
        "投诉主题分布规则",
    ),
    # M10: Sales MoM %
    (
        re.compile(r"(?:销售额|商品收入|收入|GMV).{0,8}环比|环比.{0,8}(?:销售额|商品收入|收入|GMV)", re.I),
        "M10",
        "商品收入环比规则",
    ),
)

# Category breakdown × non-sales metric boundary guard (per Neon verdict)
_CATEGORY_BREAKDOWN_RE = re.compile(
    r"(?:哪个|哪些|各|各个|每个|按|分|不同|全部).{0,6}(?:商品分类|商品类目|品类|类目|分类)|(?:商品分类|商品类目|品类|类目).{0,6}(?:最高|最低|最多|最少|最慢|最快|排行|排名|对比|拆解)",
    re.I,
)
_EXPLICIT_SALES_ANCHOR_RE = re.compile(
    r"销售额|商品收入|销售收入|GMV|成交额|销售贡献|销售占比|卖得最好|卖了多少钱|销售金额|销售排行",
    re.I,
)
_NON_SALES_METRIC_GUARD_RE = re.compile(
    r"好评|好评率|评分|星级|打几星|差评|坏评|满意度|配送|物流|快递|超时|延迟|逾期|准时|最慢|最快|时长|客单价|AOV|取消率|退单|撤单|复购|回头客|客户数|买家数|运费|订单数|订单量|销量|件数",
    re.I,
)
_UNDEFINED_POSITIVE_RATE_RE = re.compile(r"好评率|好评最高|好评最多|好评占比", re.I)

_L1_SINGLE_METRIC_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"复购率|回头客占比|重复购买率|二次购买比例", re.I), "M09", "复购率规则"),
    (re.compile(r"取消率|退单率|退单.{0,4}多不多|撤单率", re.I), "M07", "取消率规则"),
    (re.compile(r"独立客户数|观测客户数|独立买家数|去重买家数|下单人数", re.I), "M08", "独立客户数规则"),
    (re.compile(r"平均配送时长|平均履约时长|配送天数|物流时长|快递.{0,4}几天", re.I), "M12", "平均配送时长规则"),
    (re.compile(r"配送超时率|超时率|延迟交付率|逾期率|晚点比例|快递磨蹭|延误率", re.I), "M13", "配送超时率规则"),
    (re.compile(r"准时交付率|准时送达率|准时率|按时签收率|按时送达", re.I), "M14", "准时交付率规则"),
    (re.compile(r"平均评分|评价星级|评分均值|平均几星|打几星", re.I), "M15", "代表评分均值规则"),
    (re.compile(r"差评记录占比|评论差评率|评价记录低分占比", re.I), "M17", "差评记录占比规则"),
    (re.compile(r"订单差评率|差评率|低评分.{0,4}订单占比|1-2星.{0,4}占比|坏评率", re.I), "M16", "订单差评率规则"),
    (re.compile(r"评论覆盖率|评论内容覆盖率|留评率", re.I), "M20", "评论覆盖率规则"),
    (re.compile(r"运费合计|总运费|运费总额|物流费总额", re.I), "M06", "运费合计规则"),
    (re.compile(r"支付金额合计|总支付金额|支付总额|实付总额", re.I), "M05", "支付金额合计规则"),
    (
        re.compile(r"(?<!子类的)(?:商品件数|销售件数|已交付件数|总销量|商品销量|卖了多少件)", re.I),
        "M03",
        "商品件数销量规则",
    ),
    (re.compile(r"平均客单价|客单价|\bAOV\b|每单.{0,4}多少钱|笔单价", re.I), "M04", "客单价规则"),
    (re.compile(r"有效订单数|订单数|订单量|单量|成交了多少单|出了多少单", re.I), "M02", "有效订单数规则"),
    (
        re.compile(r"全部商品的销售额|总销售额|销售额|商品收入|商品金额|\bGMV\b|卖了多少钱|销售流水", re.I),
        "M01",
        "商品销售额规则",
    ),
)


@dataclass
class IntentDecisionV2:
    raw_query: str
    standalone_query: str
    effective_query: str
    primary_route: str  # single_metric | multi_source_hybrid | knowledge_only | unsupported_dimension | out_of_scope | clarify | passthrough
    effective_capability: str
    effective_mode: str
    metric_code: str | None = None
    router_layer: str = "L1_rule"
    confidence: float = 0.0
    reasoning: str = ""
    negated_codes_or_terms: list[str] = field(default_factory=list)
    unsupported_dimensions: list[str] = field(default_factory=list)
    inherited_context: dict[str, Any] = field(default_factory=dict)
    semantic_candidates: list[dict[str, Any]] = field(default_factory=list)
    similarity_threshold: float | None = None
    boundary_guidance: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _normalize_text(text: str) -> str:
    s = re.sub(r"\s+", "", str(text or "").lower())
    s = re.sub(r"[，。！？、；：,.!?;:()（）\[\]【】\"'“”‘’\-_/]", "", s)
    return s


def _char_ngrams(text: str) -> Counter[str]:
    norm = _normalize_text(text)
    if not norm:
        return Counter()
    grams: list[str] = []
    # Keep 2-grams and 3-grams for Chinese/bilingual colloquial robustness
    for n in (2, 3):
        if len(norm) >= n:
            for i in range(len(norm) - n + 1):
                grams.append(norm[i : i + n])
    # Also include English/alphanumeric tokens
    for tok in re.findall(r"[a-z0-9_]{2,}", str(text or "").lower()):
        grams.append(f"tok:{tok}")
    return Counter(grams)


def _cosine_sim(a: Counter[str], b: Counter[str], idf: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for k, va in a.items():
        w = idf.get(k, 1.0)
        wa = va * w
        norm_a += wa * wa
        if k in b:
            dot += wa * (b[k] * w)
    for k, vb in b.items():
        w = idf.get(k, 1.0)
        wb = vb * w
        norm_b += wb * wb
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


class SemanticIntentIndex:
    """Zero-dependency millisecond L2 Semantic Router over metric_ontology_v2.json."""

    def __init__(self, ontology_path: Path = ONTOLOGY_PATH):
        self.ontology = json.loads(ontology_path.read_text(encoding="utf-8"))
        self.metrics: list[dict[str, Any]] = self.ontology.get("metrics") or []
        self.unsupported_dims: list[dict[str, Any]] = self.ontology.get("unsupported_dimensions") or []
        self.idf: dict[str, float] = {}
        self.pos_vecs: dict[str, list[Counter[str]]] = {}
        self.neg_vecs: dict[str, list[Counter[str]]] = {}
        self._build()

    def _build(self) -> None:
        doc_freq: Counter[str] = Counter()
        total_docs = 0
        for m in self.metrics:
            code = m["code"]
            p_list: list[Counter[str]] = []
            for ex in (m.get("positive_examples") or []) + (m.get("keywords") or []):
                v = _char_ngrams(ex)
                p_list.append(v)
                for g in v:
                    doc_freq[g] += 1
                total_docs += 1
            n_list: list[Counter[str]] = []
            for ex in m.get("negative_examples") or []:
                v = _char_ngrams(ex)
                n_list.append(v)
                for g in v:
                    doc_freq[g] += 1
                total_docs += 1
            self.pos_vecs[code] = p_list
            self.neg_vecs[code] = n_list

        self.idf = {g: math.log((total_docs + 1.0) / (df + 1.0)) + 1.0 for g, df in doc_freq.items()}

    def score(self, query: str, negated_codes: set[str] | None = None) -> list[dict[str, Any]]:
        neg_set = negated_codes or set()
        qv = _char_ngrams(query)
        q_lower = str(query or "").lower()
        scored: list[dict[str, Any]] = []
        for m in self.metrics:
            code = m["code"]
            if code in neg_set:
                continue
            pos_scores = [_cosine_sim(qv, pv, self.idf) for pv in self.pos_vecs.get(code, [])]
            neg_scores = [_cosine_sim(qv, nv, self.idf) for nv in self.neg_vecs.get(code, [])]
            max_pos = max(pos_scores) if pos_scores else 0.0
            top2_pos = sum(sorted(pos_scores, reverse=True)[:2]) / max(1, min(2, len(pos_scores)))
            max_neg = max(neg_scores) if neg_scores else 0.0

            kw_bonus = 0.0
            for kw in m.get("keywords") or []:
                if kw.lower() in q_lower:
                    kw_bonus = max(kw_bonus, 0.22 if len(kw) >= 3 else 0.14)

            net = 0.65 * max_pos + 0.35 * top2_pos + kw_bonus - 0.55 * max_neg
            scored.append(
                {
                    "code": code,
                    "cn_title": m.get("cn_title", code),
                    "net_score": round(max(0.0, min(1.0, net)), 4),
                    "max_pos": round(max_pos, 4),
                    "max_neg": round(max_neg, 4),
                }
            )
        scored.sort(key=lambda x: x["net_score"], reverse=True)
        return scored

    def detect_unsupported_dimensions(self, query: str) -> list[str]:
        q_lower = str(query or "").lower()
        hits: list[str] = []
        for item in self.unsupported_dims:
            for pat in item.get("patterns") or []:
                if pat.lower() in q_lower:
                    label = str(item.get("label") or pat)
                    if label not in hits:
                        hits.append(label)
                    break
        return hits

    def compact_ontology_table(self, codes: list[str] | None = None) -> str:
        target = set(codes) if codes else None
        lines = []
        for m in self.metrics:
            if target and m["code"] not in target:
                continue
            kws = "/".join((m.get("keywords") or [])[:5])
            lines.append(f"- {m['code']} ({m['cn_title']}, multi_row={m['multi_row']}): {kws}")
        return "\n".join(lines)


_INDEX_SINGLETON: SemanticIntentIndex | None = None


def get_semantic_index() -> SemanticIntentIndex:
    global _INDEX_SINGLETON
    if _INDEX_SINGLETON is None:
        _INDEX_SINGLETON = SemanticIntentIndex()
    return _INDEX_SINGLETON


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) + delta
    return total // 12, (total % 12) + 1


def _extract_last_month(text: str) -> tuple[int, int] | None:
    matches = _YEAR_MONTH_RE.findall(str(text or ""))
    if not matches:
        return None
    y, m = matches[-1]
    return int(y), int(m)


def _extract_metric_from_text(text: str, index: SemanticIntentIndex) -> str | None:
    m = _EXPLICIT_CODE_RE.search(str(text or ""))
    if m:
        return m.group(1).upper()
    for rx, code, _ in _L1_DIMENSION_RULES:
        if rx.search(text):
            return code
    for rx, code, _ in _L1_SINGLE_METRIC_RULES:
        if rx.search(text):
            return code
    top = index.score(text)
    if top and top[0]["net_score"] >= 0.45:
        return top[0]["code"]
    return None


def _resolve_multiturn_context(
    raw_query: str,
    history: list[dict[str, Any]] | None,
    index: SemanticIntentIndex,
) -> tuple[str, dict[str, Any]]:
    """Resolve multi-turn follow-up references, relative months, and clarify replies."""
    q = str(raw_query or "").strip()
    inherited: dict[str, Any] = {}
    if not history:
        return q, inherited

    # Find most recent user query with a month anchor and/or metric anchor
    last_month: tuple[int, int] | None = None
    last_metric: str | None = None
    last_query: str = ""
    last_was_clarify = False

    for idx, turn in enumerate(reversed(history[-4:])):
        tq = str(turn.get("query") or turn.get("raw_question") or "").strip()
        if idx == 0:
            last_query = tq
            st = str(turn.get("state") or turn.get("turn_state") or "").lower()
            if st == "awaiting_clarification":
                last_was_clarify = True
        if last_month is None:
            last_month = _extract_last_month(tq)
        if last_metric is None and tq:
            last_metric = _extract_metric_from_text(tq, index)

    # Case 1: Pure month reply after clarification (prevents context.py from swapping metric to M16 bad_review_rate!)
    m_only = _MONTH_ONLY_FOLLOWUP_RE.match(q)
    if m_only and last_was_clarify and last_query:
        y, m = int(m_only.group(1)), int(m_only.group(2))
        month_str = f"{y}年{m}月"
        if last_metric:
            inherited = {"clarify_metric_preserved": last_metric, "month": f"{y:04d}-{m:02d}"}
            return f"{month_str} {last_query}", inherited

    # Case 2: Relative month expressions ("上个月", "下个月", "这个月") with history anchor
    if _extract_last_month(q) is None and last_month is not None:
        if _REL_PREV_MONTH_RE.search(q):
            py, pm = _shift_month(last_month[0], last_month[1], -1)
            q_new = _REL_PREV_MONTH_RE.sub(f"{py}年{pm}月", q, count=1)
            q_new = re.sub(r"^(?:那|那么|还有|顺便问下|顺便查下)[，,\s]*", "", q_new).strip()
            inherited["relative_month_resolved"] = f"{last_month[0]:04d}-{last_month[1]:02d} -> {py:04d}-{pm:02d}"
            q = q_new
        elif _REL_NEXT_MONTH_RE.search(q):
            ny, nm = _shift_month(last_month[0], last_month[1], 1)
            q_new = _REL_NEXT_MONTH_RE.sub(f"{ny}年{nm}月", q, count=1)
            q_new = re.sub(r"^(?:那|那么|还有|顺便问下|顺便查下)[，,\s]*", "", q_new).strip()
            inherited["relative_month_resolved"] = f"{last_month[0]:04d}-{last_month[1]:02d} -> {ny:04d}-{nm:02d}"
            q = q_new
        elif _REL_SAME_MONTH_RE.search(q):
            sy, sm = last_month
            q_new = _REL_SAME_MONTH_RE.sub(f"{sy}年{sm}月", q, count=1)
            q_new = re.sub(r"^(?:那|那么|还有|顺便问下|顺便查下)[，,\s]*", "", q_new).strip()
            inherited["relative_month_resolved"] = f"same -> {sy:04d}-{sm:02d}"
            q = q_new

    # Case 3: Follow-up referring to "它/这个品类" + review/complaint without month
    if (
        _extract_last_month(q) is None
        and last_month is not None
        and re.search(r"顺便|它|差评|吐槽|取消率|复购率|客单价|超时率", q)
    ):
        sy, sm = last_month
        q = f"{sy}年{sm}月 {q}"
        inherited["inherited_month"] = f"{sy:04d}-{sm:02d}"

    return q, inherited


def _try_l3_structured_llm(
    standalone_query: str,
    candidates: list[dict[str, Any]],
    index: SemanticIntentIndex,
    timeout_s: float = 4.5,
) -> dict[str, Any] | None:
    """Optional L3 Structured LLM Router with Dynamic Few-Shot & strict timeout fallback."""
    if os.environ.get("INTENT_L3_LLM_ENABLED", "1").strip().lower() in ("0", "false", "no", "off"):
        return None
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("ZHIPU_API_KEY") or os.environ.get("LLM_API_KEY")
    base_url = os.environ.get("OPENAI_BASE_URL") or os.environ.get("LLM_BASE_URL")
    model = os.environ.get("INTENT_L3_MODEL") or os.environ.get("LLM_MODEL") or "glm-5.3-flash"
    if not api_key or not base_url:
        return None

    try:
        import urllib.request

        top_codes = [c["code"] for c in candidates[:5]]
        ontology_snippet = index.compact_ontology_table(top_codes)
        system_prompt = (
            "你是 CommerceAgent 意图路由引擎。请严格输出单个 JSON 对象，键为：\n"
            '{"reasoning": "...", "primary_route": "single_metric|multi_source_hybrid|knowledge_only|unsupported_dimension|out_of_scope|clarify", '
            '"metric_code": "M01..M20或null", "confidence": 0.0}\n'
            "规则：\n"
            "1) reasoning 必须先检查否定词、不支持维度(二级子类/SKU/品牌/店铺/州/实时库存)、是否双源混合(数仓+评论吐槽)。\n"
            "2) 被用户明确否定的指标(如别用M01)严禁选作 metric_code。\n"
            f"候选指标：\n{ontology_snippet}"
        )
        payload = json.dumps(
            {
                "model": model,
                "temperature": 0.0,
                "max_tokens": 220,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": standalone_query[:450]},
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        if not isinstance(parsed, dict) or "primary_route" not in parsed:
            return None
        return parsed
    except Exception:  # noqa: BLE001 — L3 failure must never break L1+L2 deterministic routing
        return None


def analyze_intent(
    query: str,
    *,
    capability: str = "auto",
    mode: str = "conversation",
    history: list[dict[str, Any]] | None = None,
    similarity_threshold: float | None = None,
    enable_l3_llm: bool = False,
) -> IntentDecisionV2:
    """Run the 3-layer Hybrid Intent Pipeline (L1 -> L2 -> optional L3)."""
    raw_q = str(query or "").strip()
    if not raw_q:
        return IntentDecisionV2(
            raw_query="",
            standalone_query="",
            effective_query="",
            primary_route="passthrough",
            effective_capability=capability,
            effective_mode=mode,
            router_layer="L1_rule",
            confidence=0.0,
            reasoning="空问句，透传下游校验。",
            similarity_threshold=similarity_threshold,
        )

    index = get_semantic_index()

    # Step 0: Multi-turn context & relative-time resolution
    standalone_q, inherited = _resolve_multiturn_context(raw_q, history, index)

    # Step 1: Security sanitization & negation extraction (never mutates raw_query)
    sanitized_q = _PROMPT_INJECTION_RE.sub("", standalone_q)
    sanitized_q = _SQL_INJECTION_RE.sub("", sanitized_q).strip() or standalone_q

    negated_codes = {m.upper() for m in _NEGATED_CODE_RE.findall(sanitized_q)}
    negated_clauses = _NEGATED_CLAUSE_RE.findall(sanitized_q)
    negated_terms = sorted(negated_codes | {c.strip() for c in negated_clauses})

    # Strip negated clauses BEFORE rule/semantic matching so "不要算取消单和运费，别用M01" never triggers M07/M06/M01
    positive_q = _NEGATED_CLAUSE_RE.sub(" ", sanitized_q)
    positive_q = _NEGATED_CODE_RE.sub(" ", positive_q)
    positive_q = re.sub(r"\s+", " ", positive_q).strip() or sanitized_q

    # Step 2: Explicit unsupported sub-dimensions check (never append M11/M03!)
    def _period_label_from(text: str) -> str:
        ym = _extract_last_month(text)
        return f"{ym[0]}年{ym[1]}月" if ym else "2018年8月"

    unsupported = index.detect_unsupported_dimensions(positive_q)
    if unsupported:
        pl = _period_label_from(standalone_q)
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=standalone_q,
            primary_route="unsupported_dimension",
            effective_capability=capability,
            effective_mode=mode,
            metric_code=None,
            router_layer="L1_boundary",
            confidence=0.96,
            reasoning=f"命中数仓未开放维度 {unsupported}，禁止降级拼接 Mxx，触发诚实边界拦截。",
            negated_codes_or_terms=negated_terms,
            unsupported_dimensions=unsupported,
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
            boundary_guidance={
                "title": f"暂不支持「{' / '.join(unsupported)}」维度拆解",
                "reason": "当前认证经营数仓仅对 20 项标准指标开放实时查询（仅 M11 支持按一级商品品类拆解销售额），底层数据表不含二级子类、SKU、品牌、店铺或州/城市明细字段。系统已主动拦截，避免输出失真或答非所问的结果。",
                "alternatives": [
                    f"{pl}每个商品分类的销售额",
                    f"{pl}已交付商品件数",
                    f"{pl}各支付方式金额占比",
                ],
            },
        )

    # Step 2.5: Category breakdown × non-sales metric OR undefined "好评率" boundary check (before L1/L2)
    has_cat_breakdown = bool(_CATEGORY_BREAKDOWN_RE.search(positive_q))
    has_sales_anchor = bool(_EXPLICIT_SALES_ANCHOR_RE.search(positive_q))
    non_sales_hits = _NON_SALES_METRIC_GUARD_RE.findall(positive_q)
    if has_cat_breakdown and non_sales_hits and not has_sales_anchor and not _REVIEW_QUALITATIVE_RE.search(positive_q):
        pl = _period_label_from(standalone_q)
        hit_label = "、".join(dict.fromkeys(non_sales_hits))
        if re.search(r"好评|评分|星级|差评|坏评|满意度", hit_label):
            alts = [
                f"{pl}平均评分是多少",
                f"{pl}订单差评率是多少",
                f"{pl}每个商品分类的销售额",
            ]
            reason = (
                f"您询问的是按「商品品类」拆解「{hit_label}」。当前认证经营数仓的 20 项标准指标中，"
                "仅 M11 支持按一级商品品类拆解销售额与贡献占比；代表评价平均分（M15）和低评分订单差评率（M16）"
                "目前仅为全站月度汇总口径，且未直接定义「好评率」指标。为杜绝答非所问，系统已主动拦截。"
            )
        elif re.search(r"配送|物流|快递|超时|延迟|逾期|准时|最慢|最快|时长", hit_label):
            alts = [
                f"{pl}平均配送时长是多少天",
                f"{pl}配送超时率是多少",
                f"{pl}每个商品分类的销售额",
            ]
            reason = (
                f"您询问的是按「商品品类」拆解「{hit_label}」。当前认证经营数仓中，平均配送时长（M12）、"
                "配送超时率（M13）和准时交付率（M14）均为全站月度汇总口径，暂不支持按品类拆解。"
            )
        else:
            alts = [
                f"{pl}平均客单价是多少",
                f"{pl}订单取消率是多少",
                f"{pl}每个商品分类的销售额",
            ]
            reason = (
                f"您询问的是按「商品品类」拆解「{hit_label}」。当前认证经营数仓仅 M11 支持按一级商品品类拆解销售额与贡献占比，"
                "其余指标（客单价 M04、取消率 M07、复购率 M09、订单数 M02、销量 M03 等）目前均为全站月度汇总口径，不支持按品类拆解。"
            )
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=standalone_q,
            primary_route="unsupported_dimension",
            effective_capability=capability,
            effective_mode=mode,
            metric_code=None,
            router_layer="L1_boundary",
            confidence=0.97,
            reasoning=f"命中「品类拆解 × 非销售额指标({hit_label})」组合边界：仅 M11 支持品类维度，禁止误路由至 M11 销售额。",
            negated_codes_or_terms=negated_terms,
            unsupported_dimensions=[f"按品类拆解{hit_label}"],
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
            boundary_guidance={
                "title": f"暂不支持按品类拆解「{hit_label}」",
                "reason": reason,
                "alternatives": alts,
            },
        )

    if _UNDEFINED_POSITIVE_RATE_RE.search(positive_q) and not has_sales_anchor:
        pl = _period_label_from(standalone_q)
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=standalone_q,
            primary_route="unsupported_dimension",
            effective_capability=capability,
            effective_mode=mode,
            metric_code=None,
            router_layer="L1_boundary",
            confidence=0.95,
            reasoning="当前认证 20 项指标未定义「好评率」，仅提供代表评价平均分（M15）与低评分差评率（M16/M17），已主动拦截并提供替代建议。",
            negated_codes_or_terms=negated_terms,
            unsupported_dimensions=["未定义指标：好评率"],
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
            boundary_guidance={
                "title": "当前指标目录未直接定义「好评率」",
                "reason": "当前认证经营数仓在评价口碑方面提供「代表评价平均分（M15）」和「1-2星低评分订单差评率（M16）」两项全站月度指标，未直接定义好评率口径。您可以直接点击下方替代指标查询：",
                "alternatives": [
                    f"{pl}平均评分是多少",
                    f"{pl}订单差评率是多少",
                    f"{pl}差评原因和投诉主题分布",
                ],
            },
        )

    # Step 3: Out-of-scope smalltalk/coding check (only when no stat/review signals)
    if (
        _OUT_OF_SCOPE_CHAT_RE.search(positive_q)
        and not _STAT_SIGNAL_RE.search(positive_q)
        and not _REVIEW_QUALITATIVE_RE.search(positive_q)
    ):
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=standalone_q,
            primary_route="out_of_scope",
            effective_capability=capability,
            effective_mode=mode,
            router_layer="L1_boundary",
            confidence=0.95,
            reasoning="识别为非电商经营/知识库范围内的通用闲聊或代码请求。",
            negated_codes_or_terms=negated_terms,
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
        )

    # Step 4: Pure knowledge / caliber definition question
    if _KNOWLEDGE_ONLY_RE.search(positive_q) and not _extract_last_month(positive_q) and capability == "auto":
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=standalone_q,
            primary_route="knowledge_only",
            effective_capability="knowledge",
            effective_mode=mode,
            router_layer="L1_rule",
            confidence=0.92,
            reasoning="识别为纯指标口径/定义解释类问题，直连知识库单源检索。",
            negated_codes_or_terms=negated_terms,
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
        )

    # Step 5: Dual-source hybrid question (warehouse metric + qualitative review analysis)
    has_stat = bool(_STAT_SIGNAL_RE.search(positive_q))
    has_review_qual = bool(_REVIEW_QUALITATIVE_RE.search(positive_q))
    # Distinguish pure M19 ("投诉主题分布/大家都在骂啥") from true hybrid ("哪个品类销售额最高 + 另外翻一下评论吐槽")
    is_pure_m19 = bool(
        re.search(r"投诉主题|差评原因|投诉原因|客诉主题|负面主题|大家都在骂啥", positive_q)
    ) and not re.search(r"销售额|订单数|客单价|取消率|复购率|品类.{0,6}最高", positive_q)
    if has_stat and has_review_qual and not is_pure_m19 and capability == "auto":
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=standalone_q,
            primary_route="multi_source_hybrid",
            effective_capability="auto",
            effective_mode="supervisor",
            router_layer="L1_rule",
            confidence=0.91,
            reasoning="检测到「数仓定量指标 + 评论库定性追问」双源混合意图，不强制拼单指标 Mxx，交由双源 Supervisor 协同执行。",
            negated_codes_or_terms=negated_terms,
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
        )

    # Only perform single-metric code resolution for auto / commerce
    if capability not in ("auto", "commerce"):
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=standalone_q,
            primary_route="passthrough",
            effective_capability=capability,
            effective_mode=mode,
            router_layer="L1_rule",
            confidence=0.9,
            reasoning=f"用户显式指定 capability={capability}，保持透传。",
            negated_codes_or_terms=negated_terms,
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
        )

    # Step 6: Overview / multi-metric comparison -> do not force single Mxx
    if _OVERVIEW_OR_MULTI_METRIC_RE.search(positive_q):
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=standalone_q,
            primary_route="multi_source_hybrid",
            effective_capability=capability,
            effective_mode=mode,
            router_layer="L1_rule",
            confidence=0.88,
            reasoning="检测到多指标对比或经营全景总览，跳过单指标拼接。",
            negated_codes_or_terms=negated_terms,
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
        )

    # Step 7: Explicit non-negated Mxx code in user query
    explicit_codes = [c.upper() for c in _EXPLICIT_CODE_RE.findall(positive_q) if c.upper() not in negated_codes]
    if len(explicit_codes) == 1:
        code = explicit_codes[0]
        # Strip negated Mxx codes from effective_query so downstream METRIC_CODE_RE doesn't see them!
        eff_q = positive_q if negated_codes else standalone_q
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=eff_q,
            primary_route="single_metric",
            effective_capability=capability,
            effective_mode=mode,
            metric_code=code,
            router_layer="L1_rule",
            confidence=0.99,
            reasoning=f"命中用户显式指定的指标代码 {code}（已剔除否定项 {negated_terms}）。",
            negated_codes_or_terms=negated_terms,
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
        )

    # Step 8: L1 high-precision dimensional & single-metric rules (on positive_q, immune to negation traps)
    def _clean_followup_particle(text: str) -> str:
        # Prevent downstream context.py rule 7 ("呢" in text -> month_override) from overwriting a newly requested metric
        return re.sub(r"呢\s*[？?。.]*$", "是多少？", text).strip()

    for rx, code, desc in _L1_DIMENSION_RULES:
        if code not in negated_codes and rx.search(positive_q):
            base_q = _clean_followup_particle(positive_q if negated_codes else standalone_q)
            eff_q = base_q if _EXPLICIT_CODE_RE.search(base_q) else f"{base_q} {code}"
            return IntentDecisionV2(
                raw_query=raw_q,
                standalone_query=standalone_q,
                effective_query=eff_q,
                primary_route="single_metric",
                effective_capability=capability,
                effective_mode=mode,
                metric_code=code,
                router_layer="L1_rule",
                confidence=0.95,
                reasoning=f"L1 维度优先规则命中 {code}（{desc}）。",
                negated_codes_or_terms=negated_terms,
                inherited_context=inherited,
                similarity_threshold=similarity_threshold,
            )

    # Check if two distinct single metrics are requested simultaneously (e.g. "客单价和差评率")
    l1_hits: list[tuple[str, str]] = []
    for rx, code, desc in _L1_SINGLE_METRIC_RULES:
        if code not in negated_codes and rx.search(positive_q):
            l1_hits.append((code, desc))
    if len(l1_hits) == 1:
        code, desc = l1_hits[0]
        base_q = _clean_followup_particle(positive_q if negated_codes else standalone_q)
        eff_q = base_q if _EXPLICIT_CODE_RE.search(base_q) else f"{base_q} {code}"
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=eff_q,
            primary_route="single_metric",
            effective_capability=capability,
            effective_mode=mode,
            metric_code=code,
            router_layer="L1_rule",
            confidence=0.92,
            reasoning=f"L1 确定性指标规则命中 {code}（{desc}）。",
            negated_codes_or_terms=negated_terms,
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
        )
    if len(l1_hits) >= 2:
        codes_str = ", ".join(c for c, _ in l1_hits[:3])
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=standalone_q,
            primary_route="multi_source_hybrid",
            effective_capability=capability,
            effective_mode=mode,
            metric_code=None,
            router_layer="L1_rule",
            confidence=0.84,
            reasoning=f"同时检测到多个指标意向 ({codes_str})，不强制塌缩为单一指标。",
            negated_codes_or_terms=negated_terms,
            inherited_context=inherited,
            similarity_threshold=similarity_threshold,
        )

    # Step 9: L2 Calibrated Semantic Router (pos/neg margin scoring)
    l2_negated = set(negated_codes)
    # Guardrail: if query mentions non-sales metrics without explicit sales anchor, forbid L2 from forcing M11
    if non_sales_hits and not has_sales_anchor:
        l2_negated.add("M11")
    candidates = index.score(positive_q, negated_codes=l2_negated)
    top1 = candidates[0] if candidates else None
    top2 = candidates[1] if len(candidates) > 1 else None
    margin = (
        round((top1["net_score"] - top2["net_score"]), 4) if (top1 and top2) else (top1["net_score"] if top1 else 0.0)
    )

    if top1 and top1["net_score"] >= 0.42 and margin >= 0.08:
        code = top1["code"]
        base_q = positive_q if negated_codes else standalone_q
        eff_q = f"{base_q} {code}"
        return IntentDecisionV2(
            raw_query=raw_q,
            standalone_query=standalone_q,
            effective_query=eff_q,
            primary_route="single_metric",
            effective_capability=capability,
            effective_mode=mode,
            metric_code=code,
            router_layer="L2_semantic",
            confidence=min(0.92, round(0.55 + top1["net_score"] * 0.45, 3)),
            reasoning=f"L2 语义路由高置信命中 {code}（{top1['cn_title']}，score={top1['net_score']}，margin={margin}）。",
            negated_codes_or_terms=negated_terms,
            inherited_context=inherited,
            semantic_candidates=candidates[:3],
            similarity_threshold=similarity_threshold,
        )

    # Step 10: Optional L3 Structured LLM Router for medium/low confidence queries
    if enable_l3_llm and top1 and top1["net_score"] >= 0.18:
        l3 = _try_l3_structured_llm(positive_q, candidates, index)
        if l3:
            l3_code = l3.get("metric_code")
            l3_route = str(l3.get("primary_route") or "passthrough")
            l3_conf = float(l3.get("confidence") or 0.75)
            if l3_route == "single_metric" and l3_code and l3_code not in negated_codes:
                base_q = positive_q if negated_codes else standalone_q
                return IntentDecisionV2(
                    raw_query=raw_q,
                    standalone_query=standalone_q,
                    effective_query=f"{base_q} {l3_code}",
                    primary_route="single_metric",
                    effective_capability=capability,
                    effective_mode=mode,
                    metric_code=l3_code,
                    router_layer="L3_llm",
                    confidence=round(min(0.95, max(0.0, l3_conf)), 3),
                    reasoning=f"L3 结构化 LLM 路由命中 {l3_code}：{str(l3.get('reasoning') or '')[:180]}",
                    negated_codes_or_terms=negated_terms,
                    inherited_context=inherited,
                    semantic_candidates=candidates[:3],
                    similarity_threshold=similarity_threshold,
                )

    return IntentDecisionV2(
        raw_query=raw_q,
        standalone_query=standalone_q,
        effective_query=standalone_q,
        primary_route="passthrough",
        effective_capability=capability,
        effective_mode=mode,
        metric_code=None,
        router_layer="L2_semantic",
        confidence=top1["net_score"] if top1 else 0.0,
        reasoning="未达到高置信单指标阈值，保持原始语义交由下游 Planner/Supervisor 决策。",
        negated_codes_or_terms=negated_terms,
        inherited_context=inherited,
        semantic_candidates=candidates[:3],
        similarity_threshold=similarity_threshold,
    )
