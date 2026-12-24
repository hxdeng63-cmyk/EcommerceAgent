# -*- coding: utf-8 -*-
"""U1-03 多轮上下文解析器（所有权：agent/unified/context.py，新文件）。

确定性规则解析器（非 LLM）：针对 U1-03 冻结多轮场景矩阵（U1B-MT-01..12 的
turn 级行为）做可审计解析——产出 resolved_question/filters 变更(含 source_turn)/
action（commerce|knowledge|unsupported）。所有规则可单测；不支持/缺参场景显式
澄清或拒答（绝不丢条件假成功）。完整原话/逐 turn 记录由 conversation.py 持久化。

解析语义与冻结例对齐：
- 月份覆盖：「换成X」「看X月的」「不对，我要X」→ 基线问句中的年月 token 替换；
- 品类覆盖/并集：「那Y呢」→ 基线品类替换；「把Y也加进来一起算」→ 双品类并集去重；
- coref：「这个月的环比」「环比呢」→ 绑定基线月份构造 pair 问句；
- 澄清跟进：基线 pending（无月份 cohort）+「YYYY年M月。」→ 补齐为完整 cohort 问句；
- 不支持维度：卖家所在州/seller_state → unsupported（显式拒答，绝不静默丢条件）；
- 知识路由：「怎么算/口径/如何计算/是怎么算的」→ knowledge；
- 同题复用由 TaskStore.create_or_reuse 在同 conversation 内天然处理（此处不判）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_MONTH_RE = re.compile(r"(20\d{2})\s*年\s*(\d{1,2})\s*月")
_ISO_RE = re.compile(r"(20\d{2})-(\d{1,2})")
_CAT_RE = re.compile(r"[（(]([a-z][a-z0-9_]+)[)）]")
_BASE_MONTH_RE = re.compile(r"(20\d{2})\s*年\s*(\d{1,2})\s*月")
_METRIC_Q = re.compile(r"怎么算|如何计算|什么口径|是怎么算的|口径是")
_NEAR_RE = re.compile(r"近况|最近情况")
_SELLER_RE = re.compile(r"卖家所在州|seller_state", re.IGNORECASE)
_FOLLOWUP_MONTH_ONLY = re.compile(r"^\s*(20\d{2})\s*年\s*(\d{1,2})\s*月\s*[。.！!]?\s*$")
_ANALYSIS_MONTH_ONLY = re.compile(r"(?:(20\d{2}-(?:0[1-9]|1[0-2]))|(?:0?[1-9]|1[0-2])\s*月)\s*[。.！!]?")

# ---- M6-B5（候选）：分析工具参数/意图澄清的**类型化**判定 ----
# 分析歧义码不全带 ANALYSIS_ 前缀（AMBIGUOUS_ANALYSIS_INTENT / COHORT_INTENT_REQUIRED /
# ANOMALY_INTENT_REQUIRED 等），故按「码集合 ∪ 原工具 ∪ 原链」判定，不靠单一前缀。
ANALYSIS_CLARIFY_CHAIN = "analysis_surface_v1"
_ANALYSIS_CLARIFY_CODES = frozenset({
    "AMBIGUOUS_ANALYSIS_INTENT", "COHORT_INTENT_REQUIRED", "ANALYSIS_INTENT_CONFLICT",
    "ANALYSIS_SCOPE_REQUIRED", "ANOMALY_INTENT_REQUIRED", "ANALYSIS_PARAM_MISSING",
    "ANALYSIS_PARAM_AMBIGUOUS", "ANALYSIS_WINDOW_INVALID", "ANALYSIS_PARAM_UNKNOWN",
    "ANALYSIS_PARAM_INVALID",
})
_ANALYSIS_TOOLS = frozenset({
    "rfm_segment", "customer_cohort_retention", "abc_product", "abc_category",
    "abc_seller", "logistics_compare", "anomaly_scan", "sales_decomp",
})


def _is_analysis_clarification(pending) -> bool:
    """pending 是否为分析工具的澄清（类型化；非 dict → False；旧 MISSING_MONTH 等一律 False）。"""
    if not isinstance(pending, dict):
        return False
    if str(pending.get("code") or "") in _ANALYSIS_CLARIFY_CODES:
        return True
    if str(pending.get("tool") or "") in _ANALYSIS_TOOLS:
        return True
    return str(pending.get("chain") or "") == ANALYSIS_CLARIFY_CHAIN
_OVERRIDE_HINTS = ("换成", "不对，我要", "换成2018", "看7月", "看2018")
# U3-02：品类的非法代码（非 snake_case）显式拒绝（如「（Health-Beauty）」）
_CATEGORY_CODE_RE = re.compile(r"^[a-z][a-z0-9_]*$")
# U3-04（actual13，root 授权）：品类覆盖泛化——「那 <品类名>类（code） 呢」；
# 名与 code 都从用户原话解析，不再硬编码任何具体品类。
_CAT_OVERRIDE_RE = re.compile(r"那\s*([\u4e00-\u9fa5A-Za-z]{1,24}类)\s*[（(]([a-z][a-z0-9_]*)[)）]\s*呢")
# ---- U3-01 默认入口意图分解（需求侧标记；仅判「需要哪些能力」，不产出答案） ----
# 知识扩展标记：指标口径解释类（旧 _METRIC_Q 之外；命中且无独立经营统计分句仍只走知识）
_METRIC_Q_EXT = re.compile(
    r"解释[^，,；;。？?\n]{0,24}口径|口径[^，,；;。？?\n]{0,6}(?:是什么|怎么|如何)|"
    r"是什么意思|如何定义|怎么定义")
# 研究标记：公开背景/外部资料
_RESEARCH_RE = re.compile(r"背景|公开资料|联网|新闻|行业报告|研究报告|官方来源|政策")
# 经营统计锚位（未带月份也视为统计请求）
_STAT_ANCHOR_RE = re.compile(
    r"经营概况|经营情况|销售额|销售情况|订单差评率|配送超时|品类销售|销售贡献|"
    r"商品金额|客单价|环比|同比|Top\s*\d", re.IGNORECASE)
# 业务名词（须与显式月份同现才视为统计请求）
_BIZ_NOUN_RE = re.compile(r"经营|销售|订单|配送|品类|营业收入|差评")
# 显式「不限定月份」语义（全期/Top-N）：不触发缺月澄清，亦不计入带月统计分句
_PERIOD_FREE_RE = re.compile(r"全期|全部时期|所有时期|历史全部|整个观察期")
_LEAD_CONNECTIVE_RE = re.compile(r"^(?:另外|此外|同时|并|并且|请|再|然后|也|帮我|帮忙)+")
_COREF_PERIOD_RE = re.compile(r"同期|同时期|当时|那个月|这个月|本月|该月")
# M6-B5（候选）：显式 KV 日期/月参数（key=YYYY-MM[-DD]）中的年月——分析工具追问参数，不是换月请求
_KV_DATE_RE = re.compile(r"(?<![A-Za-z0-9_])[a-z_]+\s*=\s*(20\d{2})-(\d{2})(?:-\d{2})?")


def _kv_param_months(text: str) -> set[str]:
    return {f"{int(y):04d}-{int(m):02d}" for y, m in _KV_DATE_RE.findall(text)}


@dataclass
class TurnContext:
    """单 turn 上下文（持久化由 conversation.py 负责）。"""
    turn_index: int
    raw_question: str                     # 用户原话（逐字）
    resolved_question: str                # 完整问题（提交/路由用）
    action: str                           # commerce | knowledge | unsupported
    explicit_filters: dict = field(default_factory=dict)      # 本 turn 显式条件
    inherited_filters: dict = field(default_factory=dict)     # 继承条件 {k: v, "source_turn": n}
    pending_clarification: dict | None = None                 # 澄清挂起（问题/码）
    verified_result_refs: list = field(default_factory=list)  # 已验证结果引用
    clarify_pending: bool = False         # 本 turn 产出 awaiting_clarification
    detail: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"turn_index": self.turn_index, "raw_question": self.raw_question,
                 "resolved_question": self.resolved_question, "action": self.action,
                 "explicit_filters": self.explicit_filters,
                 "inherited_filters": self.inherited_filters,
                 "pending_clarification": self.pending_clarification,
                 "clarify_pending": self.clarify_pending,
                 "verified_result_refs": self.verified_result_refs,
                 "detail": self.detail}


def _months(text: str) -> list[str]:
    out = [f"{int(y):04d}-{int(m):02d}" for y, m in _MONTH_RE.findall(text)]
    out += [f"{int(y):04d}-{int(m):02d}" for y, m in _ISO_RE.findall(text)]
    return sorted(set(out))


def _sub_months(base: str, months: list[str]) -> str:
    """把基线问句中的全部月份 token（含裸「X月」，裸者继承基线年）依序替换为给定
    完整月份（YYYY-MM），保持句式结构。"""
    pat = re.compile(r"(?:(20\d{2})\s*年\s*)?(\d{1,2})\s*月")
    tokens = list(pat.finditer(base))
    if not tokens or not months:
        return base
    out, last = [], 0
    for i, m in enumerate(tokens):
        new = months[i] if i < len(months) else months[-1]
        out.append(base[last:m.start()])
        out.append(f"{new[:4]}年{int(new[5:7])}月")
        last = m.end()
    out.append(base[last:])
    return "".join(out)


def _category_token(base: str) -> str | None:
    m = _CAT_RE.search(base)
    return m.group(1) if m else None


# U3-02：品类追加请求（「把/将 X类（code）也加进来[一起算]」「X类（code）也一起算」）
_UNION_ADD_RE = re.compile(r"也(?:加进来|一起算|一起统计|合并进来|算进来|算进去)"
                           r"|加进来|一起算|一起统计|合并进来|算进来|算进去")
# 品类代码合法性=契约同一形态（snake_case；存在性由受控 SQL/Planner 如实处理）
MAX_CATEGORIES = 8
# 「品类名（code）」整体 token（名字=紧邻括号前、以「类」结尾的连续中文/字母）
_CAT_NAME_TOKEN_RE = re.compile(r"([\u4e00-\u9fa5A-Za-z]{1,24}类)\s*[（(]([a-z][a-z0-9_]*)[)）]")


def _merge_categories(base_cats: list[str], new_cats: list[str]) -> list[str] | str:
    """稳定顺序合并去重：基线顺序优先，其后为本次追加中的新代码。超限返回原因串。"""
    merged: list[str] = []
    # 同一轮追加的多个成员按代码排序=规范顺序（输入顺序不同→同一 resolved_question/
    # 去重键）；基线顺序优先（冻结 MT-04 T2 逐字不变）；不删任何条件
    for c in list(base_cats) + sorted(set(new_cats)):
        if c not in merged:
            merged.append(c)
    if len(merged) > MAX_CATEGORIES:
        return (f"品类集合 {len(merged)} 个超过上限 {MAX_CATEGORIES}"
                f"（{','.join(merged)}）；不静默截断，请拆分请求")
    return merged


def _union_question(base_resolved: str, base_cats: list[str], merged: list[str],
                    text: str) -> str:
    """把基线问句中的首个品类 token（名+代码）替换为并列表述。
    品类显示名：基线问句里的既有名优先，新增类取本次原话里的名字；缺名=「品类」。
    合并集合与基线相同（重复追加）时返回原问句（同题幂等）。"""
    if merged == base_cats:
        return base_resolved
    names = {code: _clean_category_name(name)
             for name, code in _CAT_NAME_TOKEN_RE.findall(base_resolved)}
    for name, code in _CAT_NAME_TOKEN_RE.findall(text):
        names.setdefault(code, _clean_category_name(name))
    first = _CAT_NAME_TOKEN_RE.search(base_resolved)
    head_name = first.group(1) if first else "品类"
    parts = [f"{head_name}（{merged[0]}）"] + [
        f"{names.get(c) or '品类'}（{c}）" for c in merged[1:]]
    union = "与".join(parts) + "合并（并集去重）"
    # 基线已是并列表述时，整体替换「首类…合并（并集去重）」整段（不留旧并列尾巴）
    start = first.start() if first else 0
    end = first.end() if first else 0
    tail_marker = "合并（并集去重）"
    k = base_resolved.find(tail_marker, end)
    if k != -1 and _CAT_NAME_TOKEN_RE.search(base_resolved[end:k]) is None or \
            (k != -1 and "与" in base_resolved[end:k] and base_resolved[end:k].find("的") == -1
             and base_resolved[end:k].find("？") == -1):
        end = k + len(tail_marker)
    return base_resolved[:start] + union + base_resolved[end:]


def _is_name_char(ch: str) -> bool:
    return bool(re.match(r"[\u4e00-\u9fa5A-Za-z0-9_]", ch))


# 品类名不可能包含的中文限定/时间/介词字（遇到即停，不吞入替换区间）
_CAT_NAME_STOP_CHARS = set("月年季度周日在的对于从到至与和及第是")
_CAT_NAME_STOP_ASCII = set("0123456789（）()【】[]{}，,。.、；;：:？?！! \"'")


def _category_replace_span(text: str, old_cat: str) -> tuple:
    """返回基线问句中「旧品类 token（名+code）」的 (start, end)，用于整体替换。
    end=「（old_cat）」右括号之后；start=紧邻其前的旧品类名起点——从左括号向前回溯
    直到遇到品类名里不可能出现的字（时间/序数/介词/标点/数字）。「2018年6月…」
    「第二季度…」「…的」等限定词因此原样保留。无括号 code → (-1,-1)；无品类名 →
    只替换括号 (m.start(), end)。"""
    m = re.search(r"[（(]" + re.escape(old_cat) + r"[)）]", text)
    if not m:
        return (-1, -1)
    end = m.end()
    k = m.start()
    while k > 0:
        ch = text[k - 1]
        if ch in _CAT_NAME_STOP_CHARS or ch in _CAT_NAME_STOP_ASCII:
            break
        k -= 1
    if not text[k:m.start()].endswith("类"):
        return (m.start(), end)
    return (k, end)


def _clean_category_name(name: str) -> str:
    """品类显示名去请求动词前缀（「把/将/再/也/请」）。"""
    return re.sub(r"^(?:再把|把|将|再|请|也|和|与|跟)+", "", name) or name


def _all_months(text: str) -> list[str]:
    """完整月份 ∪ 年份锚后的裸「X月」（与规则9既有提取同一口径）。"""
    out = set(_months(text))
    year_matches = list(re.finditer(r"(20\d{2})\s*年", text))
    for yi, ym_ in enumerate(year_matches):
        seg_end = year_matches[yi + 1].start() if yi + 1 < len(year_matches) else len(text)
        for bm in re.finditer(r"(?<![\d年])(\d{1,2})\s*月", text[ym_.end():seg_end]):
            out.add(f"{ym_.group(1)}-{int(bm.group(1)):02d}")
    return sorted(out)


def _split_clauses(text: str) -> list[str]:
    clauses = []
    for part in re.split(r"[，,；;。？?\n]", text):
        clause = part.strip()
        if not clause:
            continue
        split = re.search(r"并(?:且|请)?\s*(?=解释|说明)", clause)
        if split:
            analysis, explanation = clause[:split.start()].strip(), clause[split.start():]
            if _analysis_clause(analysis) and _is_knowledge_clause(explanation):
                clauses.extend((analysis, explanation))
                continue
        clauses.append(clause)
    return clauses


def _is_knowledge_clause(clause: str) -> bool:
    return bool(_METRIC_Q.search(clause) or _METRIC_Q_EXT.search(clause))


def _analysis_clause(clause: str) -> bool:
    from analysis_surface_entry import classify_analysis

    return not _is_knowledge_clause(clause) and classify_analysis(clause) is not None


def _is_stat_clause(clause: str) -> bool:
    """经营统计分句：带统计锚位，或显式月份与业务名词同现；口径解释分句不计。"""
    if _is_knowledge_clause(clause) or _PERIOD_FREE_RE.search(clause):
        return False
    if _STAT_ANCHOR_RE.search(clause):
        return True
    if _NEAR_RE.search(clause) and _BIZ_NOUN_RE.search(clause):
        return True     # 「经营近况」=缺月经营统计意图（公开资料的「最近情况」不算）
    return bool(_all_months(clause) and _BIZ_NOUN_RE.search(clause)) or _analysis_clause(clause)


def _needs(text: str, *, skip_knowledge_route: bool = False) -> dict:
    """确定性意图分解：本句需要哪些能力（commerce|knowledge|research）。"""
    commerce = knowledge = research = False
    for c in _split_clauses(text):
        if not skip_knowledge_route and _is_knowledge_clause(c):
            knowledge = True
        if _is_stat_clause(c):
            commerce = True
        if _RESEARCH_RE.search(c):
            research = True
    return {"commerce": commerce, "knowledge": knowledge, "research": research,
            "has_month": bool(_all_months(text)),
            "period_free": bool(_PERIOD_FREE_RE.search(text))}


def _commerce_question(resolved: str, month_prefix: str | None = None) -> str | None:
    """混合问句中的经营统计分句（交给 commerce 能力的补全问题；不含背景/口径分句）。
    分句自身无月份时用 month_prefix 补齐（前缀补月场景）；无法确定返回 None。"""
    for c in _split_clauses(resolved):
        if _is_stat_clause(c):
            seg = _LEAD_CONNECTIVE_RE.sub("", c).strip()
            if month_prefix and not _all_months(seg):
                seg = month_prefix + seg
            return seg or None
    return None


def _missing_target_month(question: str, analysis_context: dict | None) -> bool:
    from analysis_surface_entry import AnalysisClarify, AnalysisRefused, build_params

    try:
        build_params("anomaly_scan", question, analysis_context)
    except AnalysisClarify as exc:
        return "target_month" in exc.missing
    except AnalysisRefused:
        return False
    return False


def _route_baseline(idx: int, raw: str, resolved: str, base: TurnContext | None,
                    skip_knowledge_route: bool, rule: str) -> TurnContext:
    """U3-01 默认入口路由：按需求侧能力集合路由（规则9新基线/澄清跟进/换月的落地面）。

    - 纯经营统计 → commerce 受控快速路径（既有行为）；
    - 纯口径/纯公开资料 → knowledge / research；
    - ≥2 类能力 → mixed（既有两阶段 Supervisor，同一预算/截止）；
    - 经营统计缺月份：有同会话基线月份则继承；否则仅在同时需要其它能力（mixed）
      时提交前澄清（零 submit/零 SQL）并挂起原话，下轮补月恢复原混合意图；
      纯经营缺月沿用既有路径（由真实 planner 输出澄清，不在本层拦截）。"""
    nd = _needs(resolved, skip_knowledge_route=skip_knowledge_route)
    if skip_knowledge_route:
        # 显式 capability=commerce：只按经营能力处理（不因背景词改走研究）
        nd = {**nd, "knowledge": False, "research": False}
    months_all = _all_months(resolved)
    inherited: dict = {}
    month_prefix: str | None = None
    has_analysis_clause = any(_analysis_clause(clause) for clause in _split_clauses(resolved))
    if nd["commerce"] and not months_all and not nd["period_free"] and not has_analysis_clause:
        base_months = (_all_months(base.resolved_question)
                       if base is not None else [])
        if base_months:
            m0 = base_months[-1]
            month_prefix = f"{m0[:4]}年{int(m0[5:7])}月"
            resolved = month_prefix + resolved
            months_all = _all_months(resolved) or [m0]
            inherited = {"period": m0, "source_turn": base.turn_index}
        elif nd["knowledge"] or nd["research"]:
            needs = [n for n in ("commerce", "knowledge", "research") if nd[n]]
            return TurnContext(
                idx, raw, raw, "commerce", clarify_pending=True,
                pending_clarification={
                    "topic": "mixed", "code": "MISSING_MONTH",
                    "message": "缺少统计月份，等待用户补充",
                    "deferred_question": raw, "needs": needs},
                detail={"rule": "clarify_needed_no_month_mixed", "needs": needs})
    elif (nd["research"] and not nd["commerce"] and not months_all
          and base is not None and _COREF_PERIOD_RE.search(resolved)
          and _all_months(base.resolved_question)):
        # 纯背景追问（「补充同期…背景」）：月份不拦截，仅继承基线月份补全问题
        m0 = _all_months(base.resolved_question)[-1]
        resolved = f"{m0[:4]}年{int(m0[5:7])}月" + resolved
        inherited = {"period": m0, "source_turn": base.turn_index}
        months_all = [m0]
    explicit: dict = {}
    if months_all:
        explicit["period"] = (months_all[0] if len(months_all) == 1
                              else months_all)
    cat0 = _category_token(resolved)
    if cat0:
        explicit["category"] = cat0
    needs = [n for n in ("commerce", "knowledge", "research") if nd[n]]
    detail: dict = {"rule": rule, "needs": needs}
    if len(needs) >= 2:
        detail["route"] = "supervisor"
        cq = _commerce_question(resolved, month_prefix)
        if cq:
            detail["commerce_question"] = cq
        action = "mixed"
    elif needs == ["research"]:
        action = "research"
    elif needs == ["knowledge"]:
        action = "knowledge"
    else:
        action = "commerce"
    return TurnContext(idx, raw, resolved, action, explicit_filters=explicit,
                       inherited_filters=inherited, detail=detail)


def resolve_turn(history: list[TurnContext], user_text: str,
                 *, turn_index: int | None = None,
                 force_action: str | None = None,
                 analysis_context: dict | None = None) -> TurnContext:
    """确定性解析当前 turn（history=本会话已完成 TurnContext 列表）。

    force_action（U1-07 用户方案 A 授权）：API 层显式 capability 透传——
    "knowledge" 直接按知识能力路由、"commerce" 跳过知识路由按 commerce 解析；
    默认 None=既有全部规则 100% 不变。"""
    idx = turn_index if turn_index is not None else len(history) + 1
    text = (user_text or "").strip()
    last = history[-1] if history else None
    base = None
    for h in reversed(history):
        if h.action in ("commerce", "mixed") and h.verified_result_refs:
            base = h
            break
    # ---- 0) 显式能力路由（U1-07 force_action；默认 None 时零影响） ----
    if force_action == "knowledge":
        return TurnContext(idx, text, text, "knowledge",
                            detail={"route": "knowledge",
                                     "rule": "explicit_capability",
                                     "forced": "knowledge"})
    skip_knowledge_route = force_action == "commerce"
    # ---- 1) 知识路由（指标怎么算） ----
    # U3-01：仅当本句不含独立的经营统计分句时才整句走知识；「经营概况+口径」
    # 混合句交由规则9按能力集合路由（无月份的纯口径问句行为不变）。
    if not skip_knowledge_route and _is_knowledge_clause(text):
        nd0 = _needs(text)
        if not nd0["commerce"] and not nd0["research"]:
            return TurnContext(idx, text, text, "knowledge",
                               detail={"route": "knowledge", "rule": "metric_question"})
    # ---- 2) 不支持维度（卖家所在州）→ 显式 unsupported ----
    if _SELLER_RE.search(text):
        inh = dict(base.inherited_filters) if base else {}
        if base is not None:
            # 继承面如实记录基线已明确条件（显式→继承视角，来源=基线 turn）
            for k, v in base.explicit_filters.items():
                inh.setdefault(k, v)
        inh["source_turn"] = base.turn_index if base else None
        return TurnContext(idx, text, text, "unsupported",
                            inherited_filters=inh,
                            detail={"rule": "unsupported_dimension",
                                     "dimension": "seller_state",
                                     "reason": "非 planner 锚位维度（months/categories/"
                                                "states/dates，states=customer_state）；"
                                                "目录12键/受控视图均无 seller 侧",
                                     "verdict": "clarified_or_unsupported_显式，不静默丢条件"})
    # ---- 3) 澄清跟进：仅「YYYY年M月。」→ 用 pending 上下文补齐完整问句 ----
    # M6-B5（候选）：分析工具的参数/意图澄清（按 _is_analysis_clarification 类型化判定：码集合
    # ∪ 原工具 ∪ 原链；分析歧义码不全带 ANALYSIS_ 前缀）不是缺月份，不得改写成旧口径问句——
    # 原话交规则 3b 按原工具/原问题恢复参数，或由分析规划器再次澄清。
    if (last is not None and last.clarify_pending
            and not _is_analysis_clarification(last.pending_clarification)):
        m = _FOLLOWUP_MONTH_ONLY.match(text)
        if m:
            month = f"{m.group(1)}-{int(m.group(2)):02d}"
            topic = last.pending_clarification.get("topic") or "cohort"
            if topic == "cohort":
                resolved = f"{month[:4]}年{int(month[5:7])}月的订单差评率是多少？"
            else:
                resolved = f"{month[:4]}年{int(month[5:7])}月的经营概况。"
            # U3-01：混合问句澄清挂起（deferred_question=缺月原话逐字）→ 补月后
            # 恢复原混合意图，按能力集合重新路由（显式月份=本轮补齐值）
            dq = last.pending_clarification.get("deferred_question")
            if dq:
                mpfx = f"{month[:4]}年{int(month[5:7])}月"
                dq_months = _all_months(dq)
                if dq_months:
                    # 原混合意图已含月份而子任务仍澄清：以本轮补月替换原月份
                    resolved = dq if month in dq_months else _sub_months(dq, [month])
                else:
                    resolved = mpfx + dq      # 缺月原话 → 前缀补月
                ctx0 = _route_baseline(idx, text, resolved,
                                       base, skip_knowledge_route, "clarify_followup")
                ctx0.explicit_filters = {**ctx0.explicit_filters, "period": month}
                ctx0.detail = {**ctx0.detail, "merged_from_turn": last.turn_index}
                return ctx0
            return TurnContext(idx, text, resolved, "commerce",
                                explicit_filters={"period": month},
                                detail={"rule": "clarify_followup",
                                         "merged_from_turn": last.turn_index})
    # ---- 3b) M6-B5（候选）：分析工具参数澄清跟进 → 原工具/原问题 + 本轮补充参数 ----
    # 不得改写成旧口径问句、不得猜日期/默认补 as_of、不得统填月份：原问题逐字保留，本轮补充
    # 原样追加，由分析规划器重新解析（仍缺参则再次澄清）。
    if (last is not None and last.clarify_pending
            and _is_analysis_clarification(last.pending_clarification)):
        pend = last.pending_clarification or {}
        dq = str(pend.get("deferred_question") or "").strip()
        tool = str(pend.get("tool") or "")[:64]
        code = str(pend.get("code") or "")[:64]
        chinese_month = _FOLLOWUP_MONTH_ONLY.fullmatch(text)
        numeric_month = _ANALYSIS_MONTH_ONLY.fullmatch(text)
        month_only = chinese_month or numeric_month
        reply = text if not month_only else None
        if dq and month_only and tool == "anomaly_scan" and code == "ANALYSIS_PARAM_MISSING":
            if chinese_month and 1 <= int(chinese_month[2]) <= 12:
                target_month = f"{chinese_month[1]}-{int(chinese_month[2]):02d}"
            else:
                target_month = numeric_month[1] if numeric_month else None
            commerce = (_commerce_question(dq) or dq) if pend.get("topic") == "mixed" else dq
            if target_month and _missing_target_month(commerce, analysis_context):
                reply = f"target_month={target_month}"
        if dq and reply:
            resolved = f"{dq} {reply}".strip()
            detail = {"rule": "analysis_clarify_followup",
                      "merged_from_turn": last.turn_index,
                      "clarification_code": code, "analysis_tool": tool}
            if str(pend.get("topic") or "") == "mixed":
                # 混合意图（真实 summary 桥）：按原能力集合重新路由；不注入/继承月份，
                # 本轮补充必须随 commerce 子问题一起提交。
                nd = _needs(resolved, skip_knowledge_route=skip_knowledge_route)
                needs = [n for n in ("commerce", "knowledge", "research") if nd[n]]
                detail["needs"] = needs or list(pend.get("needs") or [])
                if len(needs) >= 2:
                    detail["route"] = "supervisor"
                    cq = _commerce_question(resolved) or resolved
                    if reply not in cq:
                        cq = f"{cq} {reply}".strip()
                    detail["commerce_question"] = cq
                    return TurnContext(idx, text, resolved, "mixed", detail=detail)
            return TurnContext(idx, text, resolved, "commerce", detail=detail)
        unresolved = {"rule": "analysis_clarify_followup_unresolved",
                      "merged_from_turn": last.turn_index,
                      "clarification_code": code, "analysis_tool": tool}
        if dq and month_only:
            if last.detail.get("analysis_source_refs"):
                unresolved["analysis_source_refs"] = last.detail["analysis_source_refs"]
            action = "mixed" if pend.get("topic") == "mixed" and not skip_knowledge_route else "commerce"
            return TurnContext(idx, text, text, action, detail=unresolved, clarify_pending=True,
                               pending_clarification=dict(pend),
                               verified_result_refs=list(last.verified_result_refs))
        return TurnContext(idx, text, text, "commerce", detail=unresolved)
    if analysis_context and base is not None:
        from analysis_surface_entry import AnalysisClarify, AnalysisRefused, build_params, classify_analysis

        classification = classify_analysis(text, analysis_context) or {}
        if classification.get("source") in ("context_followup", "context_switch"):
            tool = classification["tool"]
            try:
                params, _ = build_params(tool, text, analysis_context)
            except (AnalysisClarify, AnalysisRefused):
                commerce = f"{tool} {text}"
            else:
                # Include effective parameters in the resolved question so same-text
                # followups with different inherited conditions cannot deduplicate.
                tokens = [f"{key}={value}" for key, value in sorted(params.items()) if value is not None]
                commerce = " ".join([tool, *tokens])
            clauses = [c for c in _split_clauses(base.resolved_question) if not _is_stat_clause(c)]
            resolved = "，".join([commerce, *clauses]) if base.action == "mixed" and not skip_knowledge_route else commerce
            turn = _route_baseline(idx, text, resolved, None, skip_knowledge_route, "analysis_followup")
            turn.verified_result_refs = list(base.verified_result_refs)
            turn.detail.update(analysis_tool=tool, source_turn=base.turn_index)
            return turn
    # ---- 4) 近况（无月份）→ 提交前澄清（pending 记录；零child/零SQL）
    # U2-04 B25（root授权最小修正）：问句已含显式合法月份（既有 _MONTH_RE 命中，
    # 中文/ISO 均算）时不缺月——不设澄清，落入后续规则/新基线正常分析；
    # 无月问句（MT05『看一下订单差评率的近况。』）仍先澄清，零child/零SQL不变。
    # U3-01 修订（U3-01-PRE-01）：仅当本句确含经营统计意图（近况+业务名词，见
    # _is_stat_clause）才走本规则；纯公开资料检索（『检索…最近情况的公开资料』）
    # 不得被改判为经营月份澄清，落入规则9按能力集合路由（research）。 ----
    if _NEAR_RE.search(text) and not _months(text) \
            and _needs(text)["commerce"] and not _needs(text)["research"]:
        return TurnContext(idx, text, text, "commerce",
                            clarify_pending=True,
                            pending_clarification={"topic": "cohort",
                                                    "code": "MISSING_MONTH",
                                                    "message": "缺少月份，等待用户补充"},
                            detail={"rule": "clarify_needed_no_month"})
    # ---- 5) 品类并集（把Y也加进来[一起算]） ----
    # U3-02（MT-04 泛化）：从既有经营基线提取合法品类集合，与新追加品类合并去重
    # （基线顺序优先=稳定顺序）；支持任意合法品类、交换顺序、重复追加（同语义→
    # 同 resolved_question→同会话同题幂等）；>8 类或品类不可解析=显式拒绝，不截断。
    if _UNION_ADD_RE.search(text) and base is not None:
        new_cats = _CAT_RE.findall(text)
        if not new_cats or any(not _CATEGORY_CODE_RE.match(c) for c in new_cats):
            return TurnContext(idx, text, text, "unsupported",
                               detail={"rule": "category_union_unparseable",
                                       "reason": "追加品类的请求未给出合法品类代码"
                                                 "（形如「品类名（snake_case）」）；不静默忽略"})
        base_cats = _CAT_RE.findall(base.resolved_question)
        if base_cats:
            merged = _merge_categories(base_cats, new_cats)
            if isinstance(merged, str):       # 超限
                return TurnContext(idx, text, text, "unsupported",
                                   detail={"rule": "category_limit_exceeded",
                                           "categories": base_cats + new_cats,
                                           "reason": merged})
            resolved = _union_question(base.resolved_question, base_cats, merged, text)
            inh = {"category": base_cats if len(base_cats) > 1 else base_cats[0],
                   "source_turn": base.turn_index}
            return TurnContext(idx, text, resolved, "commerce",
                               explicit_filters={"category": merged,
                                                 "mode": "union_dedup"},
                               inherited_filters=inh,
                               detail={"rule": "category_union",
                                       "added": [c for c in new_cats
                                                 if c not in base_cats]})
    # ---- 6) 品类覆盖（那Y呢） ----
    m_ov = _CAT_OVERRIDE_RE.search(text)
    if m_ov and base is not None:
        # 用户原话里的整体品类 token：名（清洗请求动词前缀）+ code；两者都来自用户，不自造
        new_name = _clean_category_name(m_ov.group(1))
        new_code = m_ov.group(2)
        if not _CATEGORY_CODE_RE.match(new_code):
            return TurnContext(idx, text, text, "unsupported",
                               detail={"rule": "category_override_unparseable",
                                       "reason": "覆盖品类的请求未给出合法品类代码"
                                                 "（形如「品类名（snake_case）」）；不静默忽略"})
        old_cat = _category_token(base.resolved_question)
        if old_cat is None:
            return TurnContext(idx, text, text, "unsupported",
                               detail={"rule": "category_override_no_base_category",
                                       "reason": "基线问句无可覆盖的品类 token"})
        # 替换基线问句中的**整个**品类 token（名+code），而不是只换 code 留旧名；
        # 区间由 _category_replace_span 从 code 括号向前回溯品类名得到，紧邻的
        # 「2018年6月」「第二季度」「…的」等限定词原样保留。
        new_token = f"{new_name}（{new_code}）"
        sp_start, sp_end = _category_replace_span(base.resolved_question, old_cat)
        if sp_start >= 0:
            resolved = (base.resolved_question[:sp_start] + new_token
                        + base.resolved_question[sp_end:])
            whole = (sp_end - sp_start) > (len(old_cat) + 2)
        else:
            resolved = base.resolved_question.replace(old_cat, new_code, 1)
            whole = False
        return TurnContext(idx, text, resolved, "commerce",
                            explicit_filters={"category": new_code},
                            inherited_filters={"category": old_cat,
                                                "source_turn": base.turn_index},
                            detail={"rule": "category_override",
                                    "old_category": old_cat,
                                    "new_category": new_code,
                                    "new_label": new_name,
                                    "token_replaced_whole": whole})
    # ---- 7) 月份覆盖/换月（含「不对，我要…」；无年份的 X月 按基线年推断） ----
    # M6-B5（候选）：显式 KV 日期/月参数（as_of=2018-09-01、target_month=2018-07）不是换月请求——
    # 该 token 属于分析工具追问参数，按原话进入规则9（分析规划器按上下文继承），不得被改写为基线问句。
    new_months = [m for m in _months(text) if m not in _kv_param_months(text)]
    # 基线月份同样剔除 KV 参数月份（_months() 的 ISO 正则会把 as_of=2018-09-01 的前缀当月份）
    base_months = ([m for m in _months(base.resolved_question) if m not in _kv_param_months(base.resolved_question)]
                   if base is not None else [])
    if not new_months and base is not None and base_months:
        base_year = base_months[-1][:4]
        rel = re.findall(r"(?<!年)(\d{1,2})\s*月", text)
        if rel:
            new_months = sorted({f"{base_year}-{int(m):02d}" for m in rel})
    # M6-B5（候选）：基线问句的日期全是分析工具 KV 参数（无中文月份 token）时，_sub_months 对其无从替换
    # （会把基线原句原样回传），此类换月/换参追问按原话进入规则9 → 分析规划器按上下文继承参数。
    base_kv_only = (base is not None and bool(_kv_param_months(base.resolved_question))
                    and not base_months)
    if new_months and base is not None and not base_kv_only and (
            any(h in text for h in _OVERRIDE_HINTS) or "呢" in text or "我要" in text):
        resolved = _sub_months(base.resolved_question, new_months)
        old_months = _months(base.resolved_question)
        if base.action == "mixed":
            # U3-01：混合基线换月——保持原混合意图，按能力集合重新路由
            ctx0 = _route_baseline(idx, text, resolved, None,
                                   skip_knowledge_route, "month_override")
            ctx0.explicit_filters = {**ctx0.explicit_filters, "period": new_months}
            ctx0.inherited_filters = {"period": old_months,
                                      "source_turn": base.turn_index}
            return ctx0
        return TurnContext(idx, text, resolved, "commerce",
                            explicit_filters={"period": new_months},
                            inherited_filters={"period": old_months,
                                                "source_turn": base.turn_index},
                            detail={"rule": "month_override"})
    # ---- 8) coref 环比（这个月的环比 / 环比呢）→ 基线月份 pair ----
    if ("环比" in text or "比较" in text) and base is not None:
        bm = _BASE_MONTH_RE.search(base.resolved_question)
        if bm:
            month = f"{bm.group(1)}-{int(bm.group(2)):02d}"
            y, mth = int(month[:4]), int(month[5:7])
            prev_month = f"{y - 1:04d}-12" if mth == 1 else f"{y:04d}-{mth - 1:02d}"
            resolved = (f"比较{prev_month[:4]}年{int(prev_month[5:7])}月与"
                         f"{y}年{mth}月商品金额和环比")
            return TurnContext(idx, text, resolved, "commerce",
                                explicit_filters={"period": [prev_month, month]},
                                inherited_filters={"period": month,
                                                    "source_turn": base.turn_index},
                                detail={"rule": "coref_pair_from_base",
                                         "coref_month": month})
    # ---- 9) 默认：新基线（U3-01：按需求侧能力集合路由；显式条件自原话提取入档） ----
    # 月份提取口径不变（U2-02-R2：完整月份 ∪ 年份锚后的裸「X月」，见 _all_months）。
    return _route_baseline(idx, text, text, base, skip_knowledge_route,
                           "new_baseline")
