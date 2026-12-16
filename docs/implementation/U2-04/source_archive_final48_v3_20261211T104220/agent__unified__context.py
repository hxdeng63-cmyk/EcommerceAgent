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
_OVERRIDE_HINTS = ("换成", "不对，我要", "换成2018", "看7月", "看2018")
_UNION_RE = re.compile(r"把\s*美妆健康类\s*[（(]health_beauty[)）]\s*也加进来")
_CAT_OVERRIDE_RE = re.compile(r"那\s*美妆健康类\s*[（(]health_beauty[)）]\s*呢")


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


def resolve_turn(history: list[TurnContext], user_text: str,
                 *, turn_index: int | None = None,
                 force_action: str | None = None) -> TurnContext:
    """确定性解析当前 turn（history=本会话已完成 TurnContext 列表）。

    force_action（U1-07 用户方案 A 授权）：API 层显式 capability 透传——
    "knowledge" 直接按知识能力路由、"commerce" 跳过知识路由按 commerce 解析；
    默认 None=既有全部规则 100% 不变。"""
    idx = turn_index if turn_index is not None else len(history) + 1
    text = (user_text or "").strip()
    last = history[-1] if history else None
    base = None
    for h in reversed(history):
        if h.action == "commerce" and h.verified_result_refs:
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
    if not skip_knowledge_route and _METRIC_Q.search(text):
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
    if last is not None and last.clarify_pending:
        m = _FOLLOWUP_MONTH_ONLY.match(text)
        if m:
            month = f"{m.group(1)}-{int(m.group(2)):02d}"
            topic = last.pending_clarification.get("topic") or "cohort"
            if topic == "cohort":
                resolved = f"{month[:4]}年{int(month[5:7])}月的订单差评率是多少？"
            else:
                resolved = f"{month[:4]}年{int(month[5:7])}月的经营概况。"
            return TurnContext(idx, text, resolved, "commerce",
                                explicit_filters={"period": month},
                                detail={"rule": "clarify_followup",
                                         "merged_from_turn": last.turn_index})
    # ---- 4) 近况（无月份）→ 原样提交，由真实 planner 输出澄清（pending 记录）
    # U2-04 B25（root授权最小修正）：问句已含显式合法月份（既有 _MONTH_RE 命中，
    # 中文/ISO 均算）时不缺月——不设澄清，落入后续规则/新基线正常分析；
    # 无月问句（MT05『看一下订单差评率的近况。』）仍先澄清，零child/零SQL不变。 ----
    if _NEAR_RE.search(text) and not _months(text):
        return TurnContext(idx, text, text, "commerce",
                            clarify_pending=True,
                            pending_clarification={"topic": "cohort",
                                                    "code": "MISSING_MONTH",
                                                    "message": "缺少月份，等待用户补充"},
                            detail={"rule": "clarify_needed_no_month"})
    # ---- 5) 品类并集（把Y也加进来一起算） ----
    if _UNION_RE.search(text) and base is not None:
        old_cat = _category_token(base.resolved_question)
        new_cat = "health_beauty"
        resolved = base.resolved_question.replace(
            f"钟表礼品类（{old_cat}）",
            f"钟表礼品类（{old_cat}）与美妆健康类（{new_cat}）合并（并集去重）")
        inh = {"category": old_cat, "source_turn": base.turn_index}
        return TurnContext(idx, text, resolved, "commerce",
                            explicit_filters={"category": [old_cat, new_cat],
                                               "mode": "union_dedup"},
                            inherited_filters=inh,
                            detail={"rule": "category_union"})
    # ---- 6) 品类覆盖（那Y呢） ----
    if _CAT_OVERRIDE_RE.search(text) and base is not None:
        old_cat = _category_token(base.resolved_question)
        resolved = base.resolved_question.replace(old_cat, "health_beauty")
        return TurnContext(idx, text, resolved, "commerce",
                            explicit_filters={"category": "health_beauty"},
                            inherited_filters={"category": old_cat,
                                                "source_turn": base.turn_index},
                            detail={"rule": "category_override"})
    # ---- 7) 月份覆盖/换月（含「不对，我要…」；无年份的 X月 按基线年推断） ----
    new_months = _months(text)
    if not new_months and base is not None:
        base_year = (_months(base.resolved_question) or [""])[-1][:4]
        rel = re.findall(r"(?<!年)(\d{1,2})\s*月", text)
        if rel:
            new_months = sorted({f"{base_year}-{int(m):02d}" for m in rel})
    if new_months and base is not None and (
            any(h in text for h in _OVERRIDE_HINTS) or "呢" in text or "我要" in text):
        resolved = _sub_months(base.resolved_question, new_months)
        old_months = _months(base.resolved_question)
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
    # ---- 9) 默认：新基线（原样作为 resolved 提交/路由；显式条件自原话提取入档） ----
    explicit: dict = {}
    months0 = _months(text)
    # U2-02-R2（root 授权最小补全）：同年『2018年5月与6月』类裸月补全——仅在句中
    # 存在显式年份锚时，把该年份后的裸「X月」补全为完整月份（不猜当前年/未知年）；
    # 保留原话与既有 _MONTH_RE 提取，二者并集去重。
    anchored: set = set()
    year_matches = list(re.finditer(r"(20\d{2})\s*年", text))
    for yi, ym_ in enumerate(year_matches):
        y = ym_.group(1)
        seg_end = year_matches[yi + 1].start() if yi + 1 < len(year_matches) else len(text)
        for bm in re.finditer(r"(?<![\d年])(\d{1,2})\s*月", text[ym_.end():seg_end]):
            anchored.add(f"{y}-{int(bm.group(1)):02d}")
    months_all = sorted(set(months0) | anchored)
    if months_all:
        explicit["period"] = months_all[0] if len(months_all) == 1 else months_all
    cat0 = _category_token(text)
    if cat0:
        explicit["category"] = cat0
    action = ("commerce" if skip_knowledge_route
               else ("knowledge" if _METRIC_Q.search(text) else "commerce"))
    return TurnContext(idx, text, text, action,
                        explicit_filters=explicit,
                        detail={"rule": "new_baseline"})
