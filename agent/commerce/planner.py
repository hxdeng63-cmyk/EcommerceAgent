"""M5-03 自然语言 QueryPlan 规划器（所有权：agent/commerce/planner.py）。

链路：真实用户问句 → KB 语义检索（fail-closed 记录，不静默回查旧库）→ 实际注册表能力上下文
→ 真实 LLM 业务 draft（有界：≤30s/次、至多一轮修复）→ 确定性条件锚定校验（只校验真实 draft）
→ 受信组装器补固定字段（plan_id/原始 question_raw/evidence_policy）→ 00 契约严格闸（02 同源）。

边界：
- 业务 chain/intent/日期州品类/指标/澄清或拒绝语义必须来自真实模型 draft；确定性检查只降级
  （ready draft 违背用户明示条件/相对时间事实时降为 clarify/unsupported），绝不替模型选链充作 NL 成功。
- 无真实 LLM 响应 → 显式 failed（MODEL_UNAVAILABLE/MODEL_DRAFT_INVALID），不手填 JSON 冒充。
- 报告数字仍由 02 确定性链产生；规划器不计算任何业务数值。
"""

from __future__ import annotations

import hashlib
import re
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO / "services"), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
import monthly_analysis as ma  # noqa: E402
from commerce_model import CommerceModel  # noqa: E402

PROMPT_PATH = REPO / "prompt/commerce/planner_system.md"

UF_CODES = (
    "AC",
    "AL",
    "AP",
    "AM",
    "BA",
    "CE",
    "DF",
    "ES",
    "GO",
    "MA",
    "MT",
    "MS",
    "MG",
    "PA",
    "PB",
    "PR",
    "PE",
    "PI",
    "RJ",
    "RN",
    "RS",
    "RO",
    "RR",
    "SC",
    "SP",
    "SE",
    "TO",
)
_RELATIVE_RE = re.compile(r"上个月|上月|上一个月|本月|这个月|当月|最近一个月|今年|去年")
_MONTH_CN_RE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月")
# B2：ASCII 码边界用「非 [0-9A-Za-z_] 邻接」判定（Unicode \b 会把中文当词字符，
# 导致『SP州』『watches_gifts品类』『2018-07-01至』等紧贴中文写法整体漏检）
_AL = r"(?<![0-9A-Za-z_])"
_AR = r"(?![0-9A-Za-z_])"
_MONTH_ISO_RE = re.compile(_AL + r"(\d{4})-(\d{1,2})(?!\s*-\d{2}(?![0-9A-Za-z_]))" + _AR)
_DATE_ISO_RE = re.compile(_AL + r"(\d{4}-\d{2}-\d{2})" + _AR)
_UF_RE = re.compile(_AL + "(" + "|".join(UF_CODES) + ")" + _AR)
_CAT_RE = re.compile(_AL + r"([a-z][a-z0-9]*(?:_[a-z0-9]+)+)" + _AR)
# ROOT-M5-03-DATE-MARKERS：端点语义分类（顺序掩码防正负词互撞）。
# half_open=起含止不含（系统唯一可承接口径）；open=双端不含（含排除起点——系统无法承接）；
# inclusive=截止含/闭区间（与半开口径不同）。子串陷阱：「半开区间」含「开区间」、「不含截止」含「含截止」
# ——按族顺序匹配并掩码已命中词，避免误判；跨族同时命中=自相矛盾→澄清。
_HALF_OPEN_MARKERS = ("半开", "截止日期不含", "截止不含", "不含截止", "起含止不含")
_INCLUSIVE_MARKERS = ("闭区间", "截止日期含", "含截止", "包含截止", "起止都含", "含两端")
_OPEN_MARKERS = (
    "开区间",
    "不含起点和终点",
    "不含起点",
    "排除起点",
    "双端不含",
    "都不不含",
    "均不含",
    "起点和终点均不含",
    "不含起点终点",
)


def _endpoint_semantics(question: str) -> set:
    """返回命中的端点语义族集合：{"half_open"|"inclusive"|"open"}；空集=语义不明。"""
    text = question
    found: set = set()
    for m in _HALF_OPEN_MARKERS:  # 1) 半开族先扫先掩码
        if m in text:
            found.add("half_open")
            text = text.replace(m, "□")
    for m in _INCLUSIVE_MARKERS:  # 2) 截止含族（在半开掩码后，防「不含截止」撞「含截止」）
        if m in text:
            found.add("inclusive")
            text = text.replace(m, "□")
    for m in _OPEN_MARKERS:  # 3) 开区间/双端不含族（在半开掩码后，防「半开区间」撞「开区间」）
        if m in text:
            found.add("open")
            text = text.replace(m, "□")
    return found


class PlannerError(Exception):
    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")

    def to_dict(self) -> dict:
        return {"code": self.code, "detail_masked": self.detail[:300]}


@dataclass
class QuestionAnchors:
    months: list = field(default_factory=list)
    states: list = field(default_factory=list)
    categories: list = field(default_factory=list)
    dates: list = field(default_factory=list)
    relative_time: bool = False

    def to_dict(self) -> dict:
        return {
            "months": self.months,
            "states": self.states,
            "categories": self.categories,
            "dates": self.dates,
            "relative_time": self.relative_time,
        }


def extract_anchors(question: str) -> QuestionAnchors:
    """确定性抽取用户明示且可可靠解析的条件锚（年月/UF/品类代码/日期/相对时间词）。"""
    a = QuestionAnchors()
    for m in _MONTH_CN_RE.finditer(question):
        y, mo = int(m.group(1)), int(m.group(2))
        if 2000 <= y <= 2035 and 1 <= mo <= 12:
            a.months.append(f"{y:04d}-{mo:02d}")
    # 裸月继承：「2018年6月与7月」第二个裸「7月」继承前邻年份（间隔≤6字且含连接词才继承，保守）
    for m in re.finditer(r"(\d{4})\s*年\s*(\d{1,2})\s*月(.{0,6}?)(?:与|和|到|至|及)\s*(\d{1,2})\s*月", question):
        y, mo2 = int(m.group(1)), int(m.group(4))
        if 1 <= mo2 <= 12:
            v = f"{y:04d}-{mo2:02d}"
            if v not in a.months:
                a.months.append(v)
    for m in _MONTH_ISO_RE.finditer(question):
        y, mo = int(m.group(1)), int(m.group(2))
        if 2000 <= y <= 2035 and 1 <= mo <= 12:
            v = f"{y:04d}-{mo:02d}"
            if v not in a.months:
                a.months.append(v)
    for m in _UF_RE.finditer(question):
        if m.group(1) not in a.states:
            a.states.append(m.group(1))
    for m in _CAT_RE.finditer(question):
        if m.group(1) not in a.categories and m.group(1) not in ("end_exclusive",):
            a.categories.append(m.group(1))
    for m in _DATE_ISO_RE.finditer(question):
        if m.group(1) not in a.dates:
            a.dates.append(m.group(1))
    a.relative_time = bool(_RELATIVE_RE.search(question))
    a.months = sorted(set(a.months))
    return a


def _catalog_month_sets() -> dict:
    """实际 catalog 键 → (intent, 固有月份集)（只读注册表）。"""
    out = {}
    for k, q in ma.QUESTION_CATALOG.items():
        months = {v for v in (q.get("params") or {}).values() if isinstance(v, str) and len(v) == 7 and v[4] == "-"}
        out[k] = {"intent": q["intent"], "months": months, "hint": str(q.get("question", ""))[:60]}
    return out


class CommercePlanner:
    """问句 → 受控 QueryPlan（00 契约；02 facade 可直接消费）。"""

    def __init__(self, *, model: CommerceModel | None = None, knowledge=None, prompt_path: Path | None = None):
        self.model = model  # 延迟创建（离线注入 stub）
        self.knowledge = knowledge  # CommerceKnowledge 或注入 stub
        self.prompt_path = prompt_path or PROMPT_PATH
        self.prompt_template = self.prompt_path.read_text(encoding="utf-8")
        self.kb_state = None
        self.kb_version = None
        if knowledge is not None:
            try:
                self.kb_state = knowledge.state
                self.kb_version = self.kb_state["pointer"]["kb_version"]
            except (KeyError, AttributeError, TypeError):
                self.kb_version = None

    def _source_fingerprints(self) -> dict:
        """当次执行的真实本机源/提示完整 SHA（补逐跑源归属留痕；生成于当次执行，
        不补造历史 trace；hash 输入=源文件字节，不含任何输出/私有配置/密钥）。"""
        import commerce_model as cm_mod

        files = {
            "agent/commerce/planner.py": Path(__file__).resolve(),
            "agent/commerce/schemas.py": Path(__file__).resolve().parent / "schemas.py",
            "services/commerce_model.py": Path(cm_mod.__file__).resolve(),
            "prompt/commerce/planner_system.md": Path(self.prompt_path).resolve(),
            "scripts/smoke/commerce_question.py": REPO / "scripts/smoke/commerce_question.py",
        }
        out = {}
        for rel, p in files.items():
            try:
                out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
            except OSError:
                out[rel] = "<missing>"
        return out

    # ---------- 计数 ----------
    def _counters(self) -> dict:
        return {
            "model_attempts": 0,
            "llm_responses": 0,
            "drafts_parsed": 0,
            "drafts_schema_valid": 0,
            "anchoring_enforced": 0,
            "plans_assembled": 0,
            "plans_contract_valid": 0,
            "kb_retrievals": 0,
            "kb_failures": 0,
            "rule_shortcut_used": 0,
        }  # 恒 0：本阶段无规则快捷入口，统计位独立保留

    # ---------- KB ----------
    def _kb_block(self, question: str, counters: dict) -> tuple[str, dict | None]:
        """KB 语义检索（解释来源；失败显式记录，不静默回查旧库，也不阻断注册表权威面）。"""
        if self.knowledge is None:
            return "（KB 未接入：以实际注册表为准）", {"status": "not_connected", "kb_version": None}
        try:
            res = self.knowledge.query("method", question, top_k=3)
            counters["kb_retrievals"] += 1
            lines = []
            for e in res.get("entries", []):
                lines.append(
                    f"- [{e['entry_id']}] {e.get('title') or ''}：" + str(e.get("text", ""))[:160].replace("\n", " ")
                )
            prov = res.get("provenance") or {}
            block = "KB 语义参考（kb_version={}；解释来源，不替代注册表）：\n{}".format(
                prov.get("kb_version"),
                "\n".join(lines) or "（无命中）",
            )
            return block, {
                "status": "ok",
                "kb_version": prov.get("kb_version"),
                "entries_n": len(res.get("entries", [])),
            }
        except Exception as e:  # noqa: BLE001  KnowledgeNotReady 等一律显式记录
            counters["kb_failures"] += 1
            code = getattr(e, "code", None) or type(e).__name__
            return (f"（KB 不可用：fail-closed，不回查旧库；以实际注册表为准。错误码={str(code)[:40]}）"), {
                "status": "failed",
                "code": str(code)[:40],
            }

    # ---------- 能力上下文（权威=实际注册表） ----------
    def capability_context(self, kb_block: str) -> str:
        cat = _catalog_month_sets()
        lines = ["【monthly_ops 链】受控目录键（键=唯一执行单元，键内嵌固有月份）："]
        for k, v in cat.items():
            ms = "、".join(sorted(v["months"])) if v["months"] else "（无月份参数，全期/粒度说明类）"
            lines.append(f"- {k} | intent={v['intent']} | 固有月份={ms} | {v['hint']}")
        lines.append(
            "monthly 链不支持用户附加 states/categories/window；metrics_monthly 白名单=" + ",".join(cc.METRICS_MONTHLY)
        )
        lines.append(
            "【logistics_bad_review 链】唯一 intent=logistics_late_vs_on_time_bad_review；"
            "单月 cohort 差评率对比：ready 必须 compare(late/on_time 成对)"
            " 且 needs_reviews=true；支持 months（恰 1 个真实历史月，缺省=全期）、states（UF 大写两位）、"
            "categories（snake_case 品类代码）、window（半开 YYYY-MM-DD）；metrics_logistics 白名单="
            + ",".join(cc.METRICS_LOGISTICS)
        )
        lines.append(
            "【数据事实】本系统只有历史数据，无当前（如 2026）业务；月度目录覆盖月份见上表；"
            "『上个月/本月』等相对时间必须 clarify 实际可用期间，不得冒充当前期间。"
        )
        lines.append(
            "【澄清码】MISSING_MONTH/MISSING_CATEGORY/AMBIGUOUS_METRIC/AMBIGUOUS_GROUP/"
            "MISSING_COMPARE_GROUP；【拒绝码】UNSUPPORTED_INTENT/METRIC_NOT_AVAILABLE/"
            "OUT_OF_SCOPE_FIELD/PARAM_OUT_OF_WHITELIST/FROZEN_LABEL_ROUTE_REFUSED"
        )
        lines.append(kb_block)
        return "\n".join(lines)

    # ---------- draft 校验（给 repair 的反馈） ----------
    def _validate_draft(self, parsed: dict) -> str | None:
        try:
            from agent.commerce.schemas import PlanDraft  # 延迟导入便于离线注入路径
        except ImportError:  # pragma: no cover - 包内直跑兜底
            from .schemas import PlanDraft  # type: ignore
        try:
            draft = PlanDraft(**parsed)
        except Exception as e:  # noqa: BLE001  pydantic ValidationError
            return f"业务 draft schema 校验失败：{str(e)[:280]}"
        problems = []
        sentinels = ("clarify", "unsupported")
        known = {
            "monthly_ops": (
                "month_pair_compare",
                "month_overview",
                "late_rate_month",
                "category_top",
                "category_share_sum",
                "category_named",
                "category_diagnostic_allstatus",
                "grain_discipline",
            ),
            "logistics_bad_review": ("logistics_late_vs_on_time_bad_review",),
        }
        allowed = set(known.get(draft.chain, ())) | set(sentinels)
        if draft.intent not in allowed:
            problems.append(
                f"intent={draft.intent} 不在 {draft.chain} 允许集"
                f"{sorted(known.get(draft.chain, ()))}；非 ready 终态可用哨兵 intent=clarify/unsupported"
            )
        if (
            draft.status == "ready"
            and draft.chain == "monthly_ops"
            and draft.intent
            not in (
                "month_pair_compare",
                "month_overview",
                "late_rate_month",
                "category_top",
                "category_share_sum",
                "category_named",
                "category_diagnostic_allstatus",
                "grain_discipline",
            )
        ):
            problems.append("ready monthly intent 必须为实际目录 intent（禁哨兵）")
        if (
            draft.status == "ready"
            and draft.chain == "logistics_bad_review"
            and draft.intent != "logistics_late_vs_on_time_bad_review"
        ):
            problems.append("ready logistics intent 必须 logistics_late_vs_on_time_bad_review")
        if draft.status == "ready" and draft.chain == "logistics_bad_review" and draft.needs_reviews is not True:
            problems.append("ready logistics 必须 needs_reviews=true（00 R2 冻结语义）")
        if draft.status == "ready" and draft.chain == "logistics_bad_review" and (draft.compare is None):
            problems.append("ready logistics 必须 compare(late/on_time 成对)")
        if draft.d07_question_key is not None and draft.months:
            problems.append(
                "d07_question_key 与 months 互斥（00 既选语义）：二选一，有键则删 months，无键则只给 months"
            )
        if problems:
            return "；".join(problems)
        return None

    # ---------- 锚定校验（只校验真实模型 draft；只降级，不选链） ----------
    def anchor_check(self, question: str, draft) -> dict:
        a = extract_anchors(question)
        violations: list[str] = []
        downgrade_to = None
        message = ""
        clarify_code = None
        if draft.status == "ready":
            p = draft.params_clean()
            if draft.chain == "monthly_ops":
                if a.states or a.categories:
                    violations.append(
                        "monthly 链不支持州/品类条件，用户问题明示了 " + ",".join(a.states + a.categories)
                    )
                    downgrade_to = "unsupported"
                    message = "monthly 目录键不支持州/品类条件（显式拒绝，不静默全量）"
                elif a.dates:
                    # ROOT-M5-03-DATEWINDOW：月度目录键不支持用户日期窗口（与州/品类同类越界）
                    violations.append("monthly 链不支持用户日期窗口条件，用户问题明示了 " + ",".join(a.dates))
                    downgrade_to = "unsupported"
                    message = "monthly 目录键不支持日期窗口条件（显式拒绝，不静默全量）"
                elif a.months:
                    intent = draft.intent
                    if intent in ("clarify", "unsupported"):
                        violations.append("哨兵 intent 不得 ready")
                        downgrade_to = "unsupported"
                        message = "哨兵 intent 不可执行"
                    else:
                        cat = _catalog_month_sets()
                        covering = [
                            k
                            for k, v in cat.items()
                            if v["intent"] == intent and a.months and set(a.months) <= v["months"]
                        ]
                        key = draft.d07_question_key
                        if key is not None:
                            kv = cat.get(key)
                            if kv is None or not set(a.months) <= kv["months"]:
                                violations.append(f"用户明示月份 {a.months} 不在键 {key} 固有范围内")
                                downgrade_to = "clarify"
                                clarify_code = "MISSING_MONTH"
                                message = "明示月份不在所选目录键固有范围内；目录覆盖月份见能力上下文"
                        elif len(covering) == 0:
                            avail = sorted({m for v in cat.values() if v["intent"] == intent for m in v["months"]})
                            violations.append(f"用户明示月份 {a.months} 无该 intent 目录键覆盖")
                            downgrade_to = "clarify"
                            clarify_code = "MISSING_MONTH"
                            message = "该 intent 可用月份=%s；请明确具体年月或改用其它能力" % ("、".join(avail) or "无")
                elif a.relative_time:
                    violations.append("相对时间（无明确年月）不得 ready（历史数据事实）")
                    downgrade_to = "clarify"
                    clarify_code = "MISSING_MONTH"
                    message = "系统只有历史数据：请明确具体年月（月度目录覆盖月份见能力上下文）"
            else:  # logistics
                clarify_code = "MISSING_MONTH"
                if a.months:
                    if len(a.months) > 1:
                        violations.append(f"logistics cohort 仅单月，用户明示多月 {a.months}")
                        downgrade_to = "clarify"
                        message = "单月 cohort 口径：多月请分次请求"
                    elif sorted(p.get("months") or []) != a.months:
                        violations.append(f"用户明示月份 {a.months} 未被计划 months {p.get('months')} 如实承接")
                        downgrade_to = "clarify"
                        message = "计划必须逐项承接用户明示月份（防漏条件后用全量冒充）"
                elif a.relative_time:
                    violations.append("相对时间（无明确年月）不得 ready（历史数据事实）")
                    downgrade_to = "clarify"
                    message = "系统只有历史数据：请明确具体年月（如 2018-07）"
                if a.categories and sorted(p.get("categories") or []) != sorted(a.categories):
                    violations.append(f"用户明示品类 {a.categories} 未被计划 categories {p.get('categories')} 如实承接")
                    downgrade_to = "clarify"
                    clarify_code = "MISSING_CATEGORY"
                    message = "计划必须逐项承接用户明示品类（防漏条件）"
                if a.states and sorted(p.get("states") or []) != sorted(a.states):
                    violations.append(f"用户明示州 {a.states} 未被计划 states {p.get('states')} 如实承接")
                    downgrade_to = "clarify"
                    clarify_code = "MISSING_CATEGORY"
                    message = "计划必须逐项承接用户明示州（防漏条件）"
                if a.dates:
                    # ROOT-M5-03-DATEWINDOW + ROOT-M5-03-DATE-MARKERS：先判端点语义族，
                    # 仅纯半开（起含止不含）才逐项承接真实 draft.window；其余一律澄清，不代转换。
                    sem = _endpoint_semantics(question)
                    if len(a.dates) != 2:
                        violations.append(f"日期锚不可可靠承接（{len(a.dates)} 个日期）：{a.dates}")
                        downgrade_to = "clarify"
                        clarify_code = "MISSING_MONTH"
                        message = "请给出明确起止日期（YYYY-MM-DD 至 YYYY-MM-DD，截止日期不含）；单日/多端无法唯一承接"
                    elif a.dates[0] >= a.dates[1]:
                        violations.append(f"用户明示起止顺序无效：{a.dates}")
                        downgrade_to = "clarify"
                        clarify_code = "MISSING_MONTH"
                        message = "起止顺序无效（start 须早于 end）：请按先后顺序给出起止日期"
                    elif sem != {"half_open"}:
                        if "open" in sem:
                            violations.append(
                                f"用户口径为开区间/排除起点（{sorted(sem)}）："
                                "系统窗口仅支持 [start, end_exclusive)（起点含），"
                                "无法按开区间原义承接"
                            )
                            message = (
                                "系统窗口口径为半开区间 [start, end_exclusive)（起点含、截止不含）；"
                                "『开区间/不含起点』口径无法按原义承接，请按半开方式重述，"
                                "例如『…至 2018-08-01（截止日期不含，半开区间）』"
                            )
                        elif "inclusive" in sem:
                            violations.append("用户口径为截止含/闭区间，与系统半开口径不同")
                            message = (
                                "系统窗口口径为半开区间 [start, end_exclusive)（截止日期不含）；"
                                "请以截止不含方式重述起止"
                            )
                        elif len(sem) > 1:
                            violations.append(f"端点语义自相矛盾/混用：{sorted(sem)}")
                            message = "端点语义自相矛盾（如半开与闭区间并用）；请明确单一口径后重试"
                        else:
                            violations.append("端点含不含语义不明（未明示半开/截止不含）")
                            message = (
                                "请明示端点语义：如『…至 2018-08-01（截止日期不含，半开区间）』；"
                                "无法可靠承接时不代用户假定"
                            )
                        downgrade_to = "clarify"
                        clarify_code = "MISSING_MONTH"
                    else:
                        start, end = a.dates[0], a.dates[1]
                        w = p.get("window") or {}
                        if w.get("start") != start or w.get("end_exclusive") != end:
                            violations.append(
                                f"用户明示半开窗口 [{start}, {end}) 未被计划 window {w or '缺失'} 逐项承接"
                            )
                            downgrade_to = "clarify"
                            clarify_code = "MISSING_MONTH"
                            message = "计划必须逐项承接用户明示半开窗口（防换全量冒充）"
        return {
            "anchors": a.to_dict(),
            "violations": violations,
            "downgrade_to": downgrade_to,
            "message": message,
            "clarify_code": clarify_code,
        }

    # ---------- 受信组装器 ----------
    def _assemble(self, draft, question: str) -> dict:
        plan = {
            "contract": "commerce_m5/query_plan@1",
            "plan_id": "qp_" + uuid.uuid4().hex[:12],
            "chain": draft.chain,
            "intent": draft.intent,
            "question_raw": question,  # 原始问句原样绑定（不模型改写）
            "status": draft.status,
            "params": draft.params_clean(),
            "evidence_policy": dict(cc.EVIDENCE_POLICY),  # 系统固定绑定
            "clarifications": [],
            "rejected_reason": None,
        }
        if draft.status == "clarify":
            plan["clarifications"] = [c.model_dump() for c in (draft.clarifications or [])] or [
                {"code": "MISSING_MONTH", "message": "缺少必要参数"}
            ]
            plan.pop("rejected_reason")
        elif draft.status == "unsupported":
            plan["rejected_reason"] = draft.rejected_reason or "UNSUPPORTED_INTENT"
            plan.pop("clarifications")
        return plan

    # ---------- 主入口 ----------
    def plan_question(self, question: str) -> dict:
        counters = self._counters()
        trace: dict = {
            "question_chars": len(question),
            "counters": counters,
            "source_fingerprints": self._source_fingerprints(),
        }
        if not question or not question.strip():
            return {"status": "failed", "error": PlannerError("EMPTY_QUESTION").to_dict(), "plan": None, "trace": trace}
        if len(question) > 500:
            return {
                "status": "failed",
                "error": PlannerError("QUESTION_TOO_LONG", f"len={len(question)}>500（00 契约上限）").to_dict(),
                "plan": None,
                "trace": trace,
            }
        kb_block, kb_prov = self._kb_block(question, counters)
        trace["kb"] = kb_prov
        context = self.capability_context(kb_block)
        system = self.prompt_template.replace("{capability_context}", context)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
        if self.model is None:
            self.model = CommerceModel()
        trace["model_identity"] = self.model.identity()

        result = self.model.draft_with_repair(messages, self._validate_draft)
        counters["model_attempts"] = result.get("attempt_count", len(result.get("calls", [])))
        counters["llm_responses"] = sum(1 for c in result.get("calls", []) if c.get("ok"))
        trace["instance_attempt_total"] = result.get("instance_attempt_total")
        trace["model_calls"] = [{k: v for k, v in c.items() if k != "request_summary"} for c in result.get("calls", [])]
        if result["status"] == "unavailable":
            return {
                "status": "failed",
                "error": PlannerError("MODEL_UNAVAILABLE", result.get("detail", "")).to_dict(),
                "plan": None,
                "trace": trace,
            }
        if result["status"] == "invalid":
            if result.get("draft_parse_ok"):
                counters["drafts_parsed"] += 1
            return {
                "status": "failed",
                "error": PlannerError("MODEL_DRAFT_INVALID", result.get("detail", "")).to_dict(),
                "plan": None,
                "trace": {**trace, "invalid_draft_masked": result.get("parsed_masked")},
            }
        counters["drafts_parsed"] = max(counters["drafts_parsed"], 1)
        try:
            from agent.commerce.schemas import PlanDraft
        except ImportError:  # pragma: no cover
            from .schemas import PlanDraft  # type: ignore
        draft = PlanDraft(**result["parsed"])
        counters["drafts_schema_valid"] += 1
        trace["draft"] = draft.safe_summary()
        trace["repair_used"] = bool(result.get("repair_used"))

        anchor = self.anchor_check(question, draft)
        trace["anchoring"] = anchor
        final_draft = draft
        if anchor["downgrade_to"] and draft.status == "ready":
            counters["anchoring_enforced"] += 1
            from agent.commerce.schemas import ClarifyItem

            if anchor["downgrade_to"] == "clarify":
                final_draft = draft.model_copy(
                    update={
                        "status": "clarify",
                        "needs_reviews": None,
                        "clarifications": [
                            ClarifyItem(
                                code=anchor.get("clarify_code") or "MISSING_MONTH", message=anchor["message"][:300]
                            )
                        ],
                        "rejected_reason": None,
                    }
                )
            else:
                final_draft = draft.model_copy(
                    update={
                        "status": "unsupported",
                        "rejected_reason": "OUT_OF_SCOPE_FIELD",
                        "clarifications": None,
                        "needs_reviews": None,
                    }
                )
            trace["draft_after_anchor"] = final_draft.safe_summary()

        plan = self._assemble(final_draft, question)
        counters["plans_assembled"] += 1
        key_map = cc.key_intent_map()
        try:
            normalized = cc.validate_query_plan(plan, key_map=key_map)
        except cc.CommerceRefused as e:
            return {
                "status": "failed",
                "error": PlannerError("GATE_REJECTED", f"{e.code}: {e.detail}").to_dict(),
                "plan": None,
                "trace": {**trace, "gate_refused_code": e.code},
            }
        counters["plans_contract_valid"] += 1
        status = normalized["status"]
        return {"status": status, "plan": normalized, "trace": trace}
