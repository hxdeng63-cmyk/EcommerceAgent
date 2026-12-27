"""CommerceAgent Answer Engine V2 — Dual-mode (Real Doris/RAGFlow/glm-5.4 & Offline Synthetic).

Mode 1 (`runtime_mode="real"`):
- Hard-forbids `SyntheticPublicCorpus` at construction (Decision D4a).
- Enforces Principal authentication + Pre-Query RBAC BEFORE touching session, Doris,
  RAGFlow, LLM NLU, or V1 delegation (Decision D2 & D3).
- Queries real Doris via `RealDorisWarehouseAdapter` (3-stage RBAC + M11 column stripping +
  null_conventions without zero-filling).
- Queries real RAGFlow (`kb514`) via `RealRagflowKnowledgeAdapter` (full provenance +
  strict isolation between actual company values and concept definitions + fail-closed).
- Uses bounded `glm-5.4` NLU (`BoundedNluLlmClient`) ONLY after auth + L1/L2 miss,
  with deterministic code-layer re-validation of slots against RBAC and registry20.
- Delegates to real V1 via `V1DelegateBackend` (`HttpLoopbackV1Delegate` in Stage C1,
  `InProcessV1Delegate` in Stage C2) with zero `[V1 离线模拟委托]` strings.

Mode 2 (`runtime_mode="offline_synthetic"`):
- Preserves 100% of R4 offline synthetic behavior for offline regression compatibility.
"""

from __future__ import annotations

import os
import re
import threading
from collections.abc import Callable
from typing import Any

from services.answer_v2.auth import Principal, principal_from_role_header
from services.answer_v2.models import (
    VALID_SCENARIOS,
    EvidenceItem,
    ResultRow,
    TerminalResponse,
    make_denied_response,
    make_error_response,
)
from services.answer_v2.nlu_llm import BoundedNluLlmClient
from services.answer_v2.parser import ParsedTurn, parse_turn
from services.answer_v2.permissions import (
    PermissionDecision,
    authorize_query,
    authorize_real_metric_access,
    authorize_real_query,
    authorize_real_v1_delegation,
    enforce_output_boundary,
    enforce_real_output_boundary,
    extract_explicit_metric_codes,
    is_pure_real_concept_query,
    scan_v1_text_for_role,
    validate_role,
)
from services.answer_v2.providers.doris_provider import (
    MetricQueryRequest,
    RealDorisWarehouseAdapter,
    WarehouseQueryResult,
)
from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter, metric_definition
from services.answer_v2.providers.v1_delegate import (
    HttpLoopbackV1Delegate,
    InProcessV1Delegate,
    V1DelegateBackend,
    V1DelegateResult,
    sanitize_public_query,
)
from services.answer_v2.real_parser import RealParsedTurn, parse_real_turn
from services.answer_v2.session_store import SessionContext, SessionContextStore
from services.answer_v2.synthetic_data import (
    CategoryCalc,
    SyntheticKnowledgeBase,
    SyntheticPublicCorpus,
    SyntheticWarehouse,
)

V1DelegateFn = Callable[[str, str, str, str], dict[str, Any]]

_PERIOD_LABELS = {
    "single_05": "2026年5月",
    "single_06": "2026年6月",
    "compare_05_06": "2026年5月→2026年6月",
}
_METRIC_LABELS = {
    "sales": "销售查数",
    "price_volume": "价量拆解",
    "why_drop": "变动归因（先量价拆解）",
    "drilldown": "品类下钻",
    "knowledge": "通用电商知识/公开资料",
    "hybrid": "混合问答（内部数仓+知识/公开资料）",
    "enterprise_no_basis": "企业内部事实缺依据披露",
}
_CAT_LABELS = {
    "H": "家居(H)",
    "D": "数码(D)",
    "ALL": "全品类明细(H/D/TOTAL)",
    "TOTAL": "全品类汇总(TOTAL)",
}


def _fmt_signed(val: int | float | None) -> str:
    if val is None:
        return "缺失"
    if isinstance(val, int) or (isinstance(val, float) and val.is_integer()):
        iv = int(val)
        return f"+{iv}" if iv > 0 else str(iv)
    return f"+{val:.2f}" if val > 0 else f"{val:.2f}"


def _change_verb(delta: int | float | None) -> str:
    if delta is None:
        return "变动至"
    if delta < 0:
        return "下降至"
    if delta > 0:
        return "上升至"
    return "持平于"


def _fmt_pct(pct: float | None) -> str:
    if pct is None:
        return "N/A"
    return f"{pct:+.2f}%"


def _build_category_hypotheses(c: CategoryCalc, *, is_missing: bool) -> list[str]:
    label = f"{c.category_name}({c.category})"
    if is_missing or c.after_price is None:
        if c.before_qty is not None and c.after_qty is not None:
            q_delta = c.after_qty - c.before_qty
            q_dir = "增长" if q_delta > 0 else ("回落" if q_delta < 0 else "持平")
            return [
                (
                    f"{label} 6月销量由 {c.before_qty} 件{q_dir}至 {c.after_qty} 件"
                    f"（按基期单价测算量贡献 {_fmt_signed(c.volume)} 元），"
                    "但因6月单价缺失，暂无法判断价格侧变动方向与促销/结构影响（待补齐单价后验证）。"
                ),
                f"{label} 销量{q_dir}可能源于流量曝光、转化率或促销活动变化（待结合漏斗与活动日志验证）。",
            ]
        return [f"{label} 关键量价字段存在缺失，需补齐成交单价与销量明细后再形成可检验假设。"]

    q_delta = (c.after_qty - c.before_qty) if (c.after_qty is not None and c.before_qty is not None) else 0
    p_delta = (c.after_price - c.before_price) if (c.after_price is not None and c.before_price is not None) else 0

    hyps: list[str] = []
    if q_delta < 0 and p_delta > 0:
        hyps.append(
            f"{label} 呈量缩价升（销量 {c.before_qty}→{c.after_qty} 件、单价 {c.before_price}→{c.after_price} 元，"
            f"量贡献 {_fmt_signed(c.volume)} 元、价贡献 {_fmt_signed(c.price)} 元）："
            "可能源于提价后价格弹性抑制成交、或高客单SKU占比上升同时整体流量回落（待验证）。"
        )
        hyps.append(f"{label} 销量回落亦可能与站内曝光下降、主推SKU缺货或渠道分流有关（待验证）。")
    elif q_delta > 0 and p_delta < 0:
        hyps.append(
            f"{label} 呈量增价跌（销量 {c.before_qty}→{c.after_qty} 件、单价 {c.before_price}→{c.after_price} 元，"
            f"量贡献 {_fmt_signed(c.volume)} 元、价贡献 {_fmt_signed(c.price)} 元）："
            "可能源于大促折扣让利以价换量，或低客单SKU放量拉低均价（待验证）。"
        )
        hyps.append(f"{label} 均价回落需核查是否伴随满减补贴扩大或高单价SKU断货导致结构下移（待验证）。")
    elif q_delta > 0 and p_delta > 0:
        hyps.append(
            f"{label} 呈量价齐升（销量 {c.before_qty}→{c.after_qty} 件、单价 {c.before_price}→{c.after_price} 元，"
            f"量贡献 {_fmt_signed(c.volume)} 元、价贡献 {_fmt_signed(c.price)} 元）："
            "可能源于需求景气度提升、流量转化改善或高客单新品拉动（待验证）。"
        )
        hyps.append(f"{label} 需验证增长是否来自阶段性活动透支或渠道自然流量扩张（待验证）。")
    elif q_delta < 0 and p_delta < 0:
        hyps.append(
            f"{label} 呈量价齐跌（销量 {c.before_qty}→{c.after_qty} 件、单价 {c.before_price}→{c.after_price} 元，"
            f"量贡献 {_fmt_signed(c.volume)} 元、价贡献 {_fmt_signed(c.price)} 元）："
            "可能源于需求整体走弱或竞争加剧，即便均价下调也未能拉动销量（待验证）。"
        )
        hyps.append(f"{label} 需同步排查流量入口萎缩、差评/退货率上升或库存履约问题（待验证）。")
    else:
        hyps.append(
            f"{label} 销量 {c.before_qty}→{c.after_qty} 件、单价 {c.before_price}→{c.after_price} 元"
            f"（量贡献 {_fmt_signed(c.volume)} 元、价贡献 {_fmt_signed(c.price)} 元），"
            "需核查流量结构、转化率与SKU价格带是否发生内部抵消（待验证）。"
        )
    return hyps


def _build_manager_hypotheses(total: CategoryCalc, *, is_missing: bool) -> list[str]:
    hyps: list[str] = []
    vol = total.volume
    prc = total.price

    if vol is not None:
        if vol < 0:
            hyps.append(
                f"整体量贡献为负（{_fmt_signed(vol)} 元），可能源于全站流量回落、下单转化率下降或部分货盘缺货（待验证）。"
            )
        elif vol > 0:
            hyps.append(
                f"整体量贡献为正（{_fmt_signed(vol)} 元），可能源于大促拉新、曝光放量或转化率提升带动成交件数增长（待验证）。"
            )
        else:
            hyps.append("整体净量贡献为 0 元，可能反映了内部不同货盘销量一增一减的结构抵消（待授权明细层核验）。")

    if is_missing or prc is None:
        hyps.append("因6月部分单价数据缺失，整体价格贡献与完整总额方向尚待补齐单价后复算确认（待验证）。")
    elif prc < 0:
        hyps.append(
            f"整体价贡献为负（{_fmt_signed(prc)} 元），可能源于6月促销折扣让利扩大或低客单商品销售占比上升（待验证）。"
        )
    elif prc > 0:
        hyps.append(
            f"整体价贡献为正（{_fmt_signed(prc)} 元），可能源于商品提价、折扣收窄或高客单结构占比提升（待验证）。"
        )
    else:
        hyps.append("整体净价贡献为 0 元，需核查不同价格带折扣与商品结构是否相互抵消（待验证）。")

    return hyps


def _build_scope(
    role: str,
    scenario: str,
    parsed: ParsedTurn,
    *,
    effective_category: str | None = None,
    extra: str | None = None,
) -> str:
    parts = [f"角色={role}（本机合成测试身份）", f"场景={scenario}", "币种=人民币(元)"]
    if parsed.period_mode:
        tag = "沿用" if parsed.inherited_period else ("显式更正" if parsed.explicit_correction else "本次指定")
        parts.append(f"期间={_PERIOD_LABELS.get(parsed.period_mode, parsed.period_mode)}（{tag}）")
    if parsed.intent in _METRIC_LABELS:
        tag = "沿用" if parsed.inherited_metric else ("显式更正" if parsed.explicit_correction else "本次指定")
        metric_lbl = _METRIC_LABELS[parsed.intent]
        if parsed.metric_focus == "volume":
            metric_lbl = f"{metric_lbl}·销量贡献（量贡献）"
        elif parsed.metric_focus == "price":
            metric_lbl = f"{metric_lbl}·单价贡献（价贡献）"
        parts.append(f"指标={metric_lbl}（{tag}）")
    cat = effective_category or parsed.category_scope
    if cat:
        tag = "沿用" if parsed.inherited_category else ("显式更正" if parsed.explicit_correction else "当前口径")
        parts.append(f"品类={_CAT_LABELS.get(cat, cat)}（{tag}）")
    if parsed.intent in ("price_volume", "why_drop", "hybrid") and parsed.period_mode == "compare_05_06":
        parts.append("价量口径=按品类先量后价（量=(新量-旧量)×旧价，价=新量×(新价-旧价)）")
    if extra:
        parts.append(extra)
    return " | ".join(parts)


def _dedup(xs: list[str]) -> list[str]:
    return list(dict.fromkeys(x for x in xs if x and x.strip()))


class AnswerV2Engine:
    """Answer Engine V2 supporting both real Doris/RAGFlow/glm-5.4 mode and offline synthetic mode."""

    def __init__(
        self,
        session_store: SessionContextStore,
        *,
        runtime_mode: str = "offline_synthetic",
        warehouse: SyntheticWarehouse | None = None,
        public_corpus: Any = None,
        public_source: str | None = None,
        doris_adapter: RealDorisWarehouseAdapter | None = None,
        ragflow_adapter: RealRagflowKnowledgeAdapter | None = None,
        nlu_llm: BoundedNluLlmClient | None = None,
        v1_backend: V1DelegateBackend | None = None,
    ) -> None:
        if runtime_mode not in ("real", "offline_synthetic"):
            raise ValueError(f"Unsupported runtime_mode: {runtime_mode!r}")
        self.runtime_mode = runtime_mode
        self.sessions = session_store
        self._abort_local = threading.local()

        # Decision D4a: HARD REJECT SyntheticPublicCorpus when runtime_mode == "real"!
        eff_public_source = (
            (public_source if public_source is not None else os.environ.get("COMMERCE_V2_PUBLIC_SOURCE", "disabled"))
            .strip()
            .lower()
        )
        if self.runtime_mode == "real":
            if isinstance(public_corpus, SyntheticPublicCorpus) or public_corpus is not None:
                raise ValueError(
                    "Decision D4a violation: SyntheticPublicCorpus is strictly forbidden when runtime_mode=='real'."
                )
            if eff_public_source not in ("disabled", "v1_web_research"):
                raise ValueError(
                    f"Decision D4a violation: unsupported COMMERCE_V2_PUBLIC_SOURCE={eff_public_source!r} in real mode "
                    "(expected 'disabled' or 'v1_web_research'; synthetic corpus is forbidden)."
                )
            self.public_source = eff_public_source
            self.public_corpus = None
            self.warehouse = None
            self.kb = None
            self.doris_adapter = doris_adapter or RealDorisWarehouseAdapter()
            self.ragflow_adapter = ragflow_adapter or RealRagflowKnowledgeAdapter()
            self.nlu_llm = nlu_llm if nlu_llm is not None else BoundedNluLlmClient(enabled=True)
            self.v1_backend = v1_backend
        else:
            self.public_source = "synthetic"
            self.warehouse = warehouse or SyntheticWarehouse()
            self.kb = SyntheticKnowledgeBase()
            self.public_corpus = public_corpus or SyntheticPublicCorpus()
            self.doris_adapter = doris_adapter
            self.ragflow_adapter = ragflow_adapter
            self.nlu_llm = nlu_llm
            self.v1_backend = v1_backend

    def _is_aborted(self) -> bool:
        abort_fn = getattr(self._abort_local, "fn", None)
        return bool(callable(abort_fn) and abort_fn())

    def _aborted_real_result(
        self,
        principal: Principal | None,
        audit: dict[str, Any],
    ) -> tuple[int, dict[str, Any], dict[str, Any]]:
        audit["aborted"] = True
        scope = self._real_scope(principal, "执行中止（已停止后续查数/检索/委托）") if principal else "执行中止"
        return 503, make_error_response("请求已取消或服务正在关闭，已停止后续执行。", scope=scope), audit

    def _save_session(self, session: SessionContext) -> None:
        abort_fn = getattr(self._abort_local, "fn", None)
        if callable(abort_fn) and abort_fn():
            return
        self.sessions.save(session, should_abort=abort_fn)

    # ==========================================================================
    # Unified entry point
    # ==========================================================================

    def execute(
        self,
        *,
        role_header: str | None = None,
        principal: Principal | None = None,
        query: Any,
        thread_id: Any,
        scenario: Any = None,
        v1_delegate: V1DelegateFn | None = None,
        entry_label: str = "sync",
        entry_channel: str = "sync",
        scoped_thread_id: str | None = None,
        should_abort: Callable[[], bool] | None = None,
    ) -> tuple[int, dict[str, Any], dict[str, Any]]:
        prev_abort = getattr(self._abort_local, "fn", None)
        self._abort_local.fn = should_abort
        try:
            if self.runtime_mode == "real":
                return self._execute_real(
                    role_header=role_header,
                    principal=principal,
                    query=query,
                    thread_id=thread_id,
                    scenario=scenario,
                    entry_label=entry_label,
                    entry_channel=entry_channel,
                    scoped_thread_id=scoped_thread_id,
                )
            return self._execute_offline_synthetic(
                role_header=role_header,
                principal=principal,
                query=query,
                thread_id=thread_id,
                scenario=scenario,
                v1_delegate=v1_delegate,
                entry_label=entry_label,
            )
        finally:
            self._abort_local.fn = prev_abort

    # ==========================================================================
    # REAL MODE: Doris + RAGFlow + Bounded glm-5.4 + Real V1 Delegation
    # ==========================================================================

    def _safe_return_real(
        self,
        principal: Principal | None,
        http_status: int,
        resp: dict[str, Any],
        audit: dict[str, Any],
    ) -> tuple[int, dict[str, Any], dict[str, Any]]:
        try:
            checked = enforce_real_output_boundary(principal, resp)
            return http_status, checked, audit
        except PermissionError as exc:
            audit["output_boundary_blocked"] = str(exc)
            denied = make_denied_response(
                "权限边界校验拦截：输出内容超出当前角色授权数据范围，已阻断返回。",
                scope=f"角色={principal.role if principal else '未认证'} | 真实模式输出边界拦截",
                advice=["请缩小查询范围至当前角色授权口径。"],
            )
            return (200 if principal is not None else 403), denied, audit

    def _real_scope(self, principal: Principal, extra: str) -> str:
        if principal.role == "ops":
            auth_desc = f"授权品类={sorted(principal.allowed_categories)}（仅绝对金额BRL）"
        elif principal.role == "manager":
            auth_desc = "全站指标 M01-M10/M12-M20（无品类明细）"
        else:
            auth_desc = "全量指标 M01-M20"
        return (
            f"主体={principal.subject_id} | 角色={principal.role}({principal.auth_mode}) | 口径={auth_desc} | {extra}"
        )

    def _execute_real(
        self,
        *,
        role_header: str | None,
        principal: Principal | None,
        query: Any,
        thread_id: Any,
        scenario: Any,
        entry_label: str,
        entry_channel: str,
        scoped_thread_id: str | None,
    ) -> tuple[int, dict[str, Any], dict[str, Any]]:
        audit: dict[str, Any] = {
            "runtime_mode": "real",
            "entry_label": entry_label,
            "permission_checked_first": True,
            "context_loaded": False,
            "doris_called": False,
            "ragflow_called": False,
            "llm_nlu_called": False,
            "v1_delegated": False,
        }

        if self._is_aborted():
            return self._aborted_real_result(principal, audit)

        # Step 1: Principal / identity verification FIRST (0 downstream calls!)
        if principal is None:
            auth_res = principal_from_role_header(role_header, runtime_mode="real")
            if not auth_res.ok or auth_res.principal is None:
                resp = make_denied_response(
                    auth_res.error or "身份校验失败",
                    scope="角色=未认证 | 真实模式身份预检拦截（0 查库 / 0 检索 / 0 调模型 / 0 委托）",
                    advice=["请提供合法身份凭据（X-Demo-Role 或 Bearer Token）后重试。"],
                )
                return self._safe_return_real(None, 403, resp, audit)
            principal = auth_res.principal

        # Step 2: Payload validation (scenario is OPTIONAL in real mode)
        if not isinstance(query, str) or not query.strip():
            return self._safe_return_real(
                principal,
                400,
                make_error_response(
                    "参数错误：query 必须为非空字符串。", scope=self._real_scope(principal, "参数校验失败")
                ),
                audit,
            )
        if not isinstance(thread_id, str) or not thread_id.strip():
            return self._safe_return_real(
                principal,
                400,
                make_error_response(
                    "参数错误：thread_id 必须为非空字符串。", scope=self._real_scope(principal, "参数校验失败")
                ),
                audit,
            )

        clean_query = query.strip()
        clean_tid = thread_id.strip()
        scen_key = "real"

        # Step 3: Pre-execution RBAC Gate (BEFORE session, Doris, RAGFlow, LLM NLU, V1!)
        perm = authorize_real_query(principal, clean_query)
        if not perm.allowed:
            hint = (
                f"您可以查询授权品类 {sorted(principal.allowed_categories)} 的 M11 月度销售额（BRL），"
                f"例如：查 2018年7月 {sorted(principal.allowed_categories)[0]} 品类销售额"
                if (principal.role == "ops" and principal.allowed_categories)
                else "您可以查询全站口径指标（如 2018年7月 M01 商品销售额、M02 有效订单数或 M04 客单价）。"
            )
            resp = make_denied_response(
                perm.reason,
                scope=self._real_scope(principal, "权限预检拦截（0 查库 / 0 检索 / 0 调模型 / 0 委托）"),
                advice=[hint],
                follow_up="是否改为查询当前角色授权范围内的数据口径？",
            )
            return self._safe_return_real(principal, 200, resp, audit)

        if self._is_aborted():
            return self._aborted_real_result(principal, audit)

        # Step 4: Use the same authenticated thread as the downstream session.
        session = self.sessions.get(principal.role, scen_key, scoped_thread_id or clean_tid, subject_id=principal.subject_id)
        audit["context_loaded"] = True

        # Step 4b: Manager follow-up guard after an M11 pure definition/formula turn.
        # Any contextual actual-value / share / date follow-up or mixed M11 + whole-site query
        # MUST be explicitly denied with ZERO provider calls. Clean whole-site switches stay allowed.
        if (
            principal.role == "manager"
            and session.metric == "M11"
            and not is_pure_real_concept_query(clean_query)
        ):
            explicit_codes = extract_explicit_metric_codes(clean_query)
            has_allowed_explicit_code = any(c != "M11" for c in explicit_codes)
            has_anaphora = bool(re.search(r"那它|它的|它|这个公式|这项指标|该指标|上面|上述|按这个", clean_query))
            has_contextual_m11_cue = bool(
                re.search(
                    r"同期(?:金额|销售额|占比|份额|百分比|数据|实值|实绩|数值)|同一时期|上期(?:实值|数据|金额|占比)",
                    clean_query,
                )
            )
            has_whole_site_switch = bool(
                re.search(
                    r"全站|全店|整体|有效订单数|订单数|客单价|\bAOV\b|支付金额合计|运费合计|取消率|独立客户数|复购率|配送时长|超时率|准时交付率|平均评分|差评率",
                    clean_query,
                    re.I,
                )
            )
            has_followup_value_cue = bool(
                re.search(
                    r"实际|实值|实绩|数值|数据|金额|销售额|占比|份额|百分比|多少|多大|算一下|报出|同期|上期|20\d{2}|\d{1,2}\s*月|上月|本月|去年|今年",
                    clean_query,
                )
            )
            references_m11 = has_anaphora or ("M11" in explicit_codes) or has_contextual_m11_cue
            if references_m11 or (
                not has_allowed_explicit_code and not has_whole_site_switch and has_followup_value_cue
            ):
                resp = make_denied_response(
                    "权限不足：当前会话上下文为 M11（品类销售贡献），角色 manager 仅允许查看 M11 的定义或计算公式，"
                    "禁止基于上下文追问或混合查询 M11 的实际数值、金额或占比。",
                    scope=self._real_scope(principal, "上下文 M11 实值/混合追问权限拦截（0 查库 / 0 检索 / 0 调模型 / 0 委托）"),
                    advice=["如需查询全站实际数值，请显式且单独指定授权全站指标（如 2018年7月 M01 商品销售额或 M02 有效订单数）。"],
                )
                return self._safe_return_real(principal, 200, resp, audit)

        if self._is_aborted():
            return self._aborted_real_result(principal, audit)

        # Step 5: Real hybrid NLU (L1/L2 rules -> bounded glm-5.4 fallback only on low confidence)
        parsed = parse_real_turn(clean_query, principal, session, nlu_llm=self.nlu_llm)
        audit["llm_nlu_called"] = parsed.nlu_attempted
        audit["llm_nlu_attempted"] = parsed.nlu_attempted
        if parsed.nlu_llm_result is not None:
            audit["llm_nlu_model"] = parsed.nlu_llm_result.model
            audit["llm_nlu_latency_ms"] = parsed.nlu_llm_result.latency_ms
            audit["llm_nlu_intent"] = parsed.nlu_llm_result.intent_type
            audit["llm_nlu_result_ok"] = bool(parsed.nlu_llm_result.ok)
            audit["llm_nlu_error_code"] = parsed.nlu_error_code
        elif parsed.nlu_error_code:
            audit["llm_nlu_error_code"] = parsed.nlu_error_code

        # Restricted roles never reach an external LLM on an unrecognized request.
        # If deterministic parsing could not establish any positive metric scope,
        # refuse before session data is used or any provider is called.
        if (
            principal.role in ("ops", "manager")
            and parsed.intent == "clarify"
            and parsed.metric_code is None
            and not parsed.gaps
        ):
            return self._safe_return_real(
                principal,
                200,
                make_denied_response(
                    "无法在调用外部模型或委托前确认受限角色的查询范围，已按 fail-closed 拒绝。",
                    scope=self._real_scope(principal, "低置信度受限意图拦截（0 调模型 / 0 查询 / 0 委托）"),
                    advice=["请明确已签指标代码、时间窗及授权品类后重试。"],
                ),
                audit,
            )

        # Step 6: Code-layer defense-in-depth RBAC re-check AFTER NLU (blocks LLM prompt injection!)
        if parsed.metric_code and not (parsed.intent == "knowledge_concept" and not parsed.asks_company_actual_value):
            ok_m, m_reason = authorize_real_metric_access(principal, parsed.metric_code, parsed.categories)
            if not ok_m:
                resp = make_denied_response(
                    m_reason,
                    scope=self._real_scope(principal, "解析后二次权限拦截（0 查库）"),
                    advice=["请限定在当前角色授权指标与品类范围内查询。"],
                )
                return self._safe_return_real(principal, 200, resp, audit)
            # ops must name an authorized category before any M11 query; never widen
            # an unspecified category request to the whole allowlist.
            if principal.role == "ops" and parsed.metric_code == "M11" and not parsed.categories:
                resp_dict = TerminalResponse(
                    status="clarify",
                    answer=(
                        "请明确要查询的授权品类（M11 仅支持逐品类查询）。"
                        f"当前可选品类：{sorted(principal.allowed_categories)}。"
                    ),
                    scope=self._real_scope(principal, "M11 品类未指定（0 查库）"),
                    gaps=["M11 查询缺少明确品类，未自动扩大到全部授权品类。"],
                    hypotheses=[],
                    needed=["请指定一个授权品类，例如：2018年7月 M11 housewares。"],
                    advice=["多品类查询请逐项列出品类，系统会逐项下推。"],
                    follow_up="请问要查询哪个授权品类的 M11 销售额？",
                    evidence=[],
                    rows=[],
                ).to_dict()
                return self._safe_return_real(principal, 200, resp_dict, audit)

        if self._is_aborted():
            return self._aborted_real_result(principal, audit)

        # Step 7: Execute authorized branch
        if parsed.intent in ("warehouse_metric", "hybrid"):
            resp_dict = self._handle_real_warehouse(principal, session, parsed, audit)
            return self._safe_return_real(principal, 200, resp_dict, audit)

        if parsed.intent == "knowledge_concept":
            # Hard guard: actual company value vs concept definition isolation!
            if parsed.asks_company_actual_value and not parsed.asks_concept_definition:
                resp_dict = self._handle_real_unsupported_enterprise(principal, parsed, audit)
                return self._safe_return_real(principal, 200, resp_dict, audit)
            resp_dict = self._handle_real_knowledge(principal, parsed, audit)
            if resp_dict.get("status") == "answered" and parsed.metric_code:
                session.metric = parsed.metric_code
                session.period_mode = None
                session.category = None
                session.turn_count += 1
                self._save_session(session)
            return self._safe_return_real(principal, 200, resp_dict, audit)

        if parsed.intent == "public_disabled":
            resp_dict = self._handle_real_public_request(
                principal, parsed, audit, entry_channel=entry_channel, scoped_thread_id=scoped_thread_id or clean_tid
            )
            return self._safe_return_real(principal, 200, resp_dict, audit)

        if parsed.intent in ("unsupported_enterprise_fact", "fallback"):
            resp_dict = self._handle_real_unsupported_enterprise(principal, parsed, audit)
            return self._safe_return_real(principal, 200, resp_dict, audit)

        if parsed.intent == "v1_delegate":
            resp_dict = self._handle_real_v1_delegate(
                principal, parsed, audit, entry_channel=entry_channel, scoped_thread_id=scoped_thread_id or clean_tid
            )
            return self._safe_return_real(principal, 200, resp_dict, audit)

        # Clarify branch
        resp_dict = TerminalResponse(
            status="clarify",
            answer=(
                "；".join(parsed.gaps)
                if parsed.gaps
                else (
                    "为保证查询口径准确，请补充您想查询的具体指标（如 M01 商品销售额、M02 有效订单数、M11 品类销售额）"
                    "或电商概念定义，以及时间范围（当前 Olist 数仓覆盖 2016-09 至 2018-08）。"
                )
            ),
            scope=self._real_scope(principal, f"路由=澄清 ({parsed.reasoning})"),
            gaps=parsed.gaps or ["缺少明确的已认证指标或概念主题。"],
            hypotheses=[],
            needed=parsed.needed or ["请明确指标名称/代码（M01–M20）或知识口径主题与时间范围。"],
            advice=["例如：查询 2018年7月 M01 商品销售额，或询问「什么是 M04 客单价口径」。"],
            follow_up="请问您想查询哪项指标及哪个时间段？",
            evidence=[],
            rows=[],
        ).to_dict()
        return self._safe_return_real(principal, 200, resp_dict, audit)

    def _handle_real_warehouse(
        self,
        principal: Principal,
        session: SessionContext,
        parsed: RealParsedTurn,
        audit: dict[str, Any],
    ) -> dict[str, Any]:
        assert self.doris_adapter is not None
        code = parsed.metric_code or "M01"
        start = parsed.start or "2018-07-01"
        end = parsed.end or "2018-08-01"

        req = MetricQueryRequest(
            metric_code=code,
            start=start,
            end=end,
            grouping=parsed.grouping,
            requested_categories=parsed.categories,
        )
        if self._is_aborted():
            audit["aborted"] = True
            return make_error_response(
                "请求已取消或服务正在关闭，已停止数仓查询。",
                scope=self._real_scope(principal, "Doris 查前中止"),
            )
        audit["doris_called"] = True
        wres: WarehouseQueryResult = self.doris_adapter.query_metric(principal, req)

        if wres.denied:
            return make_denied_response(
                wres.denied_reason or "数仓权限校验拦截。",
                scope=self._real_scope(principal, "Doris 查前权限拦截"),
            )

        if not wres.ok:
            if code == "M19" and wres.refused_code == "m19_query:ready_missing":
                return TerminalResponse(
                    status="error",
                    answer=(
                        "M19 投诉主题份额在当前迁移工作区缺少已签绑定产物"
                        "（m19_query:ready_missing），V2 按诚实缺口阻断，不补造数据、不改签约链。"
                    ),
                    scope=self._real_scope(principal, f"真实 Doris M19 既有绑定缺口 ({wres.refused_code})"),
                    gaps=[
                        "M19 依赖的 ready_0b5eedc0ffee.json / journal.jsonl 未迁入当前工作区，"
                        "既有 V1 测试同样受 ready_missing 影响；本次仅做 V2 诚实缺口处理。",
                        *list(wres.null_gaps),
                    ],
                    hypotheses=[],
                    needed=["恢复经签核的 M19 绑定产物后另行验证；V2 不补造、不绕过。"],
                    advice=["M19 单列为既有环境缺口，不作为本次 V2 新增能力签署。"],
                    follow_up=None,
                    evidence=[],
                    rows=[],
                ).to_dict()
            return TerminalResponse(
                status="error",
                answer=f"真实 Doris 只读查询失败（已按 fail-closed 阻断，不编造数值）：{'; '.join(wres.null_gaps)}",
                scope=self._real_scope(principal, f"Doris 查询异常 ({wres.refused_code})"),
                gaps=list(wres.null_gaps),
                hypotheses=[],
                needed=["请确认 Doris 只读服务与 MC-07C 绑定状态正常后重试。"],
                advice=["如为窗口或参数问题，请调整至 Olist 有效区间（2016-09 至 2018-08）。"],
                follow_up=None,
                evidence=[],
                rows=[],
            ).to_dict()

        # Persist verified period in isolated session
        session.period_mode = f"{start}..{end}"
        session.metric = code
        if parsed.categories:
            session.category = ",".join(parsed.categories)
        session.turn_count += 1
        self._save_session(session)

        result_rows, answer_lines = self._format_real_doris_output(principal, wres)
        evidence = list(wres.evidence)
        gaps = list(wres.null_gaps)
        needed: list[str] = []
        advice: list[str] = []

        if any(r.after is None for r in result_rows):
            gaps.append("结构化 rows 中存在 NULL 值（遵循已签 null_conventions，不补零）。")
        unit = wres.unit
        if code in ("M10", "M11") and principal.role != "ops":
            field = "mom_pct" if code == "M10" else "share"
            unit = f"BRL | {field}=ratio（原始比值，显示百分数时乘 100）"
            if any(row.to_dict().get(field) is None for row in result_rows):
                gaps.append(f"{field} 有 NULL 值，未补零。")
        if code == "M11" and len(result_rows) > 10:
            advice.append(
                f"M11 结构化 rows 保留全部 {len(result_rows)} 行；正文仅列前 10 行，完整明细可在工作台表格查看。"
            )

        if wres.out_of_window:
            needed.append("请将查询时间窗调整至 Olist 数仓覆盖区间（2016-09 至 2018-08）")
        if not parsed.explicit_date:
            advice.append(
                f"本次未指定月份，默认查询 Olist 代表完整月 [{start}, {end})；您可指定 2016-09 至 2018-08 任意月份。"
            )

        if parsed.intent == "hybrid" and parsed.asks_concept_definition:
            match = None
            if self.ragflow_adapter is not None and not self._is_aborted():
                audit["ragflow_called"] = True
                kres = self.ragflow_adapter.search(parsed.raw_query, knowledge_type="metric", top_k=3)
                match = metric_definition(kres, code, amount_only=principal.role == "ops")
            if match:
                hit, ev = match
                answer_lines.append(f"【RAGFlow 口径参考：{hit['title']}】{hit['text']}")
                evidence.append(ev)
            else:
                gaps.append(f"{code} 口径检索不可用或未命中匹配的已验证条目，仅返回数仓查询结果。")

        status = "partial" if (wres.out_of_window or gaps or not wres.rows) else "answered"
        if not advice:
            advice.append("以上数值来自真实 Apache Doris 只读账户（commerce_dev514_ro）与已签 20 指标注册表。")

        return TerminalResponse(
            status=status,
            answer="\n".join(answer_lines),
            scope=self._real_scope(
                principal,
                f"真实 Doris 只读 | 指标={wres.metric_code}({wres.grain}) | 窗口=[{start},{end}) | 单位={unit}",
            ),
            gaps=_dedup(gaps),
            hypotheses=[],
            needed=_dedup(needed),
            advice=_dedup(advice),
            follow_up="是否需要切换月份窗口或查询其他授权指标对比？",
            evidence=evidence,
            rows=result_rows,
        ).to_dict()

    @staticmethod
    def _format_real_doris_output(
        principal: Principal,
        wres: WarehouseQueryResult,
    ) -> tuple[list[ResultRow], list[str]]:
        code = wres.metric_code
        start = wres.window.get("start")
        end = wres.window.get("end")
        rows_out: list[ResultRow] = []
        lines: list[str] = []

        if not wres.rows:
            lines.append(
                f"【缺口披露】真实 Doris 中指标 {code}（{wres.metric_name}）在窗口 [{start}, {end}) 未检索到记录（空集不补零）。"
            )
            return rows_out, lines

        # The category and period jointly identify a row. Never aggregate or
        # compare endpoints in the presentation layer.
        parts = []
        ratio_field = {"M10": "mom_pct", "M11": "share"}.get(code) if principal.role != "ops" else None
        for raw in wres.rows:
            period = next((str(raw[k]) for k in ("ym", "month_start", "month_key") if raw.get(k)), None)
            category = "TOTAL"
            if code == "M11":
                category = str(raw["category"])
            elif raw.get("payment_type"):
                category = f"payment_type:{raw['payment_type']}"
            elif raw.get("theme"):
                category = f"theme:{raw['theme']}"
            elif period and (len(wres.rows) > 1 or code == "M10"):
                category = f"month:{period}"
            if code in ("M10", "M11"):
                value = raw.get("amount")
            elif code == "M19":
                value = raw.get("ratio", raw.get("coverage"))
            else:
                value = raw.get("value")
            row = ResultRow(
                category=category,
                period=period,
                after=value,
                allow_real_category=True,
                ratio_field=ratio_field,
                ratio=raw.get(ratio_field) if ratio_field else None,
            )
            rows_out.append(row)
            display = row.to_dict()
            label = category if not period or category.startswith("month:") else f"{period} {category}"
            unit = "BRL" if code in ("M10", "M11") else wres.unit
            amount = "NULL（不补零）" if display["after"] is None else f"{display['after']} {unit}"
            part = f"{label}={amount}"
            if ratio_field:
                ratio = display[ratio_field]
                name = "环比" if code == "M10" else "占比"
                shown = f"{ratio:.2%}" if ratio is not None else "NULL（不可比）"
                part += f"（{name} {shown}）"
            parts.append(part)
        if code == "M11":
            count = len({row.category for row in rows_out})
            title = f"品类销售金额，结构化 rows 保留 {count} 个品类 / {len(rows_out)} 行"
            parts = parts[:10]
        else:
            title = wres.metric_name
        lines.append(
            f"【真实 Doris 结论】{code} {title}（窗口 [{start}, {end})，粒度 {wres.grain}）：{'；'.join(parts)}。"
        )
        return rows_out, lines

    def _handle_real_knowledge(
        self,
        principal: Principal,
        parsed: RealParsedTurn,
        audit: dict[str, Any],
    ) -> dict[str, Any]:
        assert self.ragflow_adapter is not None
        if self._is_aborted():
            audit["aborted"] = True
            return make_error_response(
                "请求已取消或服务正在关闭，已停止知识库检索。",
                scope=self._real_scope(principal, "RAGFlow 检索前中止"),
            )
        audit["ragflow_called"] = True
        kres = self.ragflow_adapter.search(parsed.raw_query, knowledge_type="all", top_k=5)

        if not kres.ok:
            return TerminalResponse(
                status="error",
                answer=kres.error_detail or "KNOWLEDGE_SEMANTIC_UNAVAILABLE：知识库检索失败（fail-closed）。",
                scope=self._real_scope(principal, f"真实 RAGFlow kb514 检索异常 ({kres.error_code})"),
                gaps=[kres.error_detail or "知识库检索不可用（fail-closed）"],
                hypotheses=[],
                needed=["请检查 RAGFlow 服务与 kb514 发布绑定状态后重试。"],
                advice=["当前已按 fail-closed 原则阻断，不回退未认证来源或编造口径。"],
                follow_up=None,
                evidence=[],
                rows=[],
            ).to_dict()

        entries = []
        evidence = []
        if parsed.metric_code:
            match = metric_definition(kres, parsed.metric_code)
            if match:
                hit, ev = match
                entries.append(hit)
                evidence.append(ev)
        else:
            for ent, ev in zip(kres.entries, kres.evidence, strict=False):
                if ev.id == ent.get("ev_id"):
                    entries.append(ent)
                    evidence.append(ev)

        if not entries:
            return TerminalResponse(
                status="fallback",
                answer="【知识库空命中】真实 RAGFlow 知识库（kb514）中未检索到与该问题匹配的概念或口径条目（诚实空结果，不编造、不回退未认证来源）。",
                scope=self._real_scope(principal, "真实 RAGFlow kb514 | 无命中"),
                gaps=[kres.note or "RAGFlow kb514 未命中相关条目。"],
                hypotheses=[],
                needed=["请提供更具体的已认证指标名称（M01–M20）或确认知识库收录范围。"],
                advice=["可尝试查询 M01–M20 任一指标的计算口径、时间归属或数仓 schema 说明。"],
                follow_up="是否改为查询已认证 20 项指标的口径说明？",
                evidence=[],
                rows=[],
            ).to_dict()

        answer_lines = ["【真实 RAGFlow 知识库（kb514）概念与口径说明】（注：仅口径定义参考，非实时业务实测数值）"]
        for ent in entries[:3]:
            txt = str(ent.get("text") or "").strip()
            answer_lines.append(f"- 【{ent['title']}】{txt[:320]}{'…' if len(txt) > 320 else ''}")

        prov = kres.provenance
        return TerminalResponse(
            status="answered",
            answer="\n".join(answer_lines),
            scope=self._real_scope(
                principal,
                f"真实 RAGFlow kb514 ({prov.get('kb_version', 'kb514')}@seq{prov.get('release_seq', '?')}) | 仅概念/口径",
            ),
            gaps=[],
            hypotheses=[],
            needed=[],
            advice=[
                "以上为已发布知识库（kb514）中的口径/概念定义；如需具体时期业务数值，请指定时间窗查询 Doris 指标。"
            ],
            follow_up="是否需要基于上述口径进一步查询授权范围内的真实 Doris 指标数值？",
            evidence=evidence[:5],
            rows=[],
        ).to_dict()

    def _handle_real_unsupported_enterprise(
        self,
        principal: Principal,
        parsed: RealParsedTurn,
        audit: dict[str, Any],
    ) -> dict[str, Any]:
        topic = parsed.unsupported_topic or parsed.raw_query[:60]
        nlu_note = (
            f"（经有界 NLU 模型 {parsed.nlu_llm_result.model} 识别为企业内部未建库事实，代码层零编造拦截）"
            if (parsed.used_nlu_llm and parsed.nlu_llm_result)
            else "（经确定性规则识别为当前数仓/知识库未覆盖的企业内部事实，零编造拦截）"
        )
        return TerminalResponse(
            status="fallback",
            answer=(
                f"【能力边界与诚实缺口】您询问的「{topic}」属于企业内部经营/人力/财务或未建库实际数值，"
                f"不在当前 Apache Doris（Olist 20 项电商认证指标 M01–M20）与 RAGFlow（kb514）的数据覆盖范围内{nlu_note}。"
                "为防止编造数据或用知识库概念定义冒充实际业务数值，系统拒绝猜测或补数。"
            ),
            scope=self._real_scope(principal, f"路由=fallback（企业未建库实际事实缺口 | {parsed.reasoning}）"),
            gaps=[
                f"当前 Doris（M01–M20）与 RAGFlow（kb514）缺少「{topic}」的实际业务台账数据，拒绝编造且不以概念定义顶替实际数值。",
            ],
            hypotheses=[],
            needed=[f"经核实的企业内部对应业务系统数据（如 HR、财务总账或营销投放平台中的「{topic}」原始记录）。"],
            advice=["如需查询已入库的电商经营实测数据，可查询当前角色授权的 Olist 20 项指标（2016-09 至 2018-08）。"],
            follow_up="是否改为查询授权范围内的已认证电商指标（如 2018年7月销售额或订单数）？",
            evidence=[],
            rows=[],
        ).to_dict()

    def _handle_real_public_request(
        self,
        principal: Principal,
        parsed: RealParsedTurn,
        audit: dict[str, Any],
        *,
        entry_channel: str,
        scoped_thread_id: str,
    ) -> dict[str, Any]:
        if self.public_source == "disabled" or self.v1_backend is None:
            return TerminalResponse(
                status="fallback",
                answer=(
                    "【外部公开资料未启用】当前真实运行环境已按安全策略硬禁用合成公开语料"
                    "（COMMERCE_V2_PUBLIC_SOURCE=disabled），未加载虚构行业报告，也未向外网发送任何查询。"
                ),
                scope=self._real_scope(principal, "外部公开源=disabled（严禁合成语料）"),
                gaps=[
                    "当前环境未开启外部公开资料检索（COMMERCE_V2_PUBLIC_SOURCE=disabled），仅提供内部数仓与已认证知识库内容。"
                ],
                hypotheses=[],
                needed=["如需引入外部公开参考，须由运维显式开启受控外部源（v1_web_research）并确认脱敏策略。"],
                advice=["您可直接查询真实 Doris 已签指标或 RAGFlow（kb514）知识库口径。"],
                follow_up="是否改为查询内部数仓指标或知识库口径说明？",
                evidence=[],
                rows=[],
            ).to_dict()

        # Restricted roles must pass a deterministic pre-delegation gate.  This runs
        # before sanitize/audit/delegate and therefore guarantees ZERO V1 calls on denial.
        allowed, reason = authorize_real_v1_delegation(principal, parsed.raw_query, capability="research")
        if not allowed:
            return TerminalResponse(
                status="denied",
                answer=reason,
                scope=self._real_scope(principal, "V1 委托前权限拦截（0 委托 / 0 外发）"),
                gaps=[],
                hypotheses=[],
                needed=[],
                advice=["请改用当前角色可校验的授权数据口径，或由 analyst 发起该委托。"],
                follow_up=None,
                evidence=[],
                rows=[],
            ).to_dict()

        # Explicit v1_web_research path: sanitize query BEFORE outbound delegation!
        safe_q = sanitize_public_query(parsed.raw_query, principal)
        if not safe_q:
            return TerminalResponse(
                status="denied",
                answer="外部研究问题在脱敏后为空，已拒绝委托（0 外发）。",
                scope=self._real_scope(principal, "V1 委托前脱敏拦截（0 委托 / 0 外发）"),
                gaps=["原始问题仅包含内部数值或受限品类，脱敏后无可外发内容。"],
                hypotheses=[],
                needed=[],
                advice=["请改问不含企业内部数值的公开行业概念。"],
                follow_up=None,
                evidence=[],
                rows=[],
            ).to_dict()
        if self._is_aborted():
            audit["aborted"] = True
            return make_error_response(
                "请求已取消或服务正在关闭，已停止 V1 研究委托。",
                scope=self._real_scope(principal, "V1 研究委托前中止"),
            )
        audit["v1_delegated"] = True
        v1_res = (
            self.v1_backend.delegate_async(
                principal=principal,
                scoped_thread_id=scoped_thread_id,
                query=safe_q,
                capability="research",
            )
            if entry_channel == "async"
            else self.v1_backend.delegate_sync(
                principal=principal,
                scoped_thread_id=scoped_thread_id,
                query=safe_q,
                capability="research",
            )
        )
        return self._map_real_v1_result(
            principal,
            v1_res,
            extra_note="外部公开参考（已脱敏，非本企业实测数据）",
            audit=audit,
        )

    def _handle_real_v1_delegate(
        self,
        principal: Principal,
        parsed: RealParsedTurn,
        audit: dict[str, Any],
        *,
        entry_channel: str,
        scoped_thread_id: str,
    ) -> dict[str, Any]:
        if self.v1_backend is None:
            return TerminalResponse(
                status="fallback",
                answer="当前未装配真实 V1 委托后端，无法执行该专项能力（不编造结果）。",
                scope=self._real_scope(principal, "V1 委托后端未配置"),
                gaps=["真实 V1 委托后端未注入。"],
                hypotheses=[],
                needed=["请在影子或主服务启动时注入 HttpLoopbackV1Delegate 或 InProcessV1Delegate。"],
                advice=[],
                follow_up=None,
                evidence=[],
                rows=[],
            ).to_dict()

        allowed, reason = authorize_real_v1_delegation(principal, parsed.raw_query, capability="auto")
        if not allowed:
            return TerminalResponse(
                status="denied",
                answer=reason,
                scope=self._real_scope(principal, "V1 委托前权限拦截（0 委托 / 0 外发）"),
                gaps=[],
                hypotheses=[],
                needed=[],
                advice=["请改用当前角色可校验的授权数据口径，或由 analyst 发起该专项委托。"],
                follow_up=None,
                evidence=[],
                rows=[],
            ).to_dict()

        safe_q = sanitize_public_query(parsed.raw_query, principal)
        if not safe_q:
            return TerminalResponse(
                status="denied",
                answer="专项问题在脱敏后为空，已拒绝委托（0 委托 / 0 外发）。",
                scope=self._real_scope(principal, "V1 委托前脱敏拦截（0 委托 / 0 外发）"),
                gaps=["原始问题仅包含内部数值或受限品类，脱敏后无可委托内容。"],
                hypotheses=[],
                needed=[],
                advice=["请改问不含企业内部数值的专项问题。"],
                follow_up=None,
                evidence=[],
                rows=[],
            ).to_dict()
        # The deployed V1 currently exposes deterministic numeric commerce delivery only.
        # Refuse qualitative review delegation before any dispatch unless an injected
        # backend explicitly declares qualitative_capability=True.
        if (
            isinstance(self.v1_backend, (HttpLoopbackV1Delegate, InProcessV1Delegate))
            and not self.v1_backend.qualitative_capability
        ):
            return TerminalResponse(
                status="fallback",
                answer="当前 V1 未提供可核实的定性评论摘要能力，已在委托前停止。",
                scope=self._real_scope(principal, "V1 定性评论能力不可用（0 委托 / 0 外发）"),
                gaps=["当前生产 V1 回执仅证明经营数字，未提供定性评论主题生产者。"],
                hypotheses=[],
                needed=["请改用已签指标，或待接入可核实的评论摘要生产者后重试。"],
                advice=[],
                follow_up=None,
                evidence=[],
                rows=[],
            ).to_dict()
        if self._is_aborted():
            audit["aborted"] = True
            return make_error_response(
                "请求已取消或服务正在关闭，已停止 V1 专项委托。",
                scope=self._real_scope(principal, "V1 委托前中止"),
            )
        audit["v1_delegated"] = True
        v1_res = (
            self.v1_backend.delegate_async(
                principal=principal,
                scoped_thread_id=scoped_thread_id,
                query=safe_q,
            )
            if entry_channel == "async"
            else self.v1_backend.delegate_sync(
                principal=principal,
                scoped_thread_id=scoped_thread_id,
                query=safe_q,
            )
        )
        audit["v1_entry_meta"] = {
            "channel": entry_channel,
            "processing_completed": v1_res.processing_completed,
            "business_ok": v1_res.ok and v1_res.business_ok,
            "answer_truncated": v1_res.answer_truncated,
        }
        return self._map_real_v1_result(principal, v1_res, audit=audit, review_request=True)

    def _map_real_v1_result(
        self,
        principal: Principal,
        v1_res: V1DelegateResult,
        *,
        extra_note: str | None = None,
        review_request: bool = False,
        audit: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        result = v1_res
        scope = self._real_scope(principal, "V1 委托")
        if (
            not (result.processing_completed and result.ok and result.business_ok and result.v1_answer.strip())
            or result.error_code
            or not result.valid_receipt()
        ):
            safe_codes = {
                "V1_FAILED",
                "V1_VERIFICATION_FAILED",
                "V1_BUSINESS_STATE_UNVERIFIED",
                "V1_EMPTY_ANSWER",
                "V1_INVALID_PAYLOAD",
            }
            code = result.error_code if result.error_code in safe_codes else "V1_DELEGATION_FAILED"
            return TerminalResponse(
                status="error",
                answer="V1 委托未返回可核实的结果。",
                scope=scope,
                gaps=[code],
                needed=["请稍后重试或改用已签指标查询。"],
            ).to_dict()

        answer = result.v1_answer.strip()
        if extra_note and principal.role == "analyst":
            answer = f"【{extra_note}】{answer}"
        boundary = result.v1_state == "unsupported_boundary" or result.guard_status == "refused_boundary"
        clarify = result.v1_state == "awaiting_clarification"
        if principal.role != "analyst":
            # Only project qualitative review topics. A published guard is not an
            # authorization proof for arbitrary prose, citations, or nested data.
            topics = [
                topic
                for topic in (
                    "物流",
                    "配送",
                    "快递",
                    "包装",
                    "质量",
                    "客服",
                    "服务",
                    "商品描述",
                    "发货",
                    "退款",
                    "退货",
                    "售后",
                    "体验",
                    "时效",
                    "破损",
                    "延迟",
                    "价格",
                    "评价",
                    "评论",
                    "反馈",
                    "吐槽",
                )
                if topic in answer
            ]
            blocked = next(
                (
                    field
                    for field, bad in (
                        ("answer", scan_v1_text_for_role(principal, answer)),
                        ("receipt", not result.valid_receipt()),
                        (
                            "route",
                            not review_request or result.v1_route not in {"reviews", "review_specialist", "commerce"},
                        ),
                        (
                            "references",
                            result.verified_refs or result.core_numbers or result.sources or result.boundary_guidance,
                        ),
                        # commerce alone says nothing about the subject. Require a review
                        # context and a concrete qualitative topic in the reply as well.
                        (
                            "scope",
                            not (boundary or clarify)
                            and (
                                not topics
                                or (
                                    result.v1_route == "commerce"
                                    and (
                                        not re.search(r"买家|用户|评论|评价|反馈|吐槽", answer)
                                        or not set(topics).difference({"评价", "评论", "反馈", "吐槽"})
                                    )
                                )
                            ),
                        ),
                    )
                    if bad
                ),
                None,
            )
            if blocked:
                if audit is not None:
                    audit.update(v1_output_blocked="V1_OUTPUT_PERMISSION_SCAN", v1_output_blocked_field=blocked)
                return make_denied_response("无法核实 V1 回包的授权范围，已阻断答案与证据。", scope=scope)
            answer = "买家评论摘要提及以下主题：" + "、".join(topics) + "。"
            evidence = [
                EvidenceItem(id="V1-REF-" + result.v1_ref, source="v1_unified:reviews", detail="买家评论主题回执")
            ]
        else:
            evidence = result.to_evidence_items()
        if boundary:
            return TerminalResponse(
                status="fallback",
                answer="此请求超出已支持的业务范围。",
                scope=scope,
                gaps=["请调整至已认证的指标或知识口径。"],
            ).to_dict()
        if clarify:
            prompt = answer if principal.role == "analyst" else "请补充需要查询的评论主题。"
            return TerminalResponse(status="clarify", answer=prompt, scope=scope, follow_up=prompt).to_dict()
        gaps = []
        if result.answer_truncated:
            gaps.append(
                "V1 异步回包仅保留 400 字摘要，完整答案未核实。"
                if result.mapped_unified_endpoint.endswith("/async")
                else "V1 回包可能截断，完整答案未核实。"
            )
        if result.guard_status == "partial_failure":
            gaps.append("V1 部分子能力或证据未完整交付。")
        return TerminalResponse(
            status="partial" if gaps else "answered", answer=answer, scope=scope, gaps=gaps, evidence=evidence
        ).to_dict()

    # ==========================================================================
    # OFFLINE SYNTHETIC MODE (R4 Regression Compatibility)
    # ==========================================================================

    def _safe_return(
        self,
        role: str | None,
        http_status: int,
        resp: dict[str, Any],
        audit: dict[str, Any],
    ) -> tuple[int, dict[str, Any], dict[str, Any]]:
        try:
            checked = enforce_output_boundary(role, resp)
            return http_status, checked, audit
        except PermissionError as exc:
            audit["output_boundary_blocked"] = str(exc)
            denied = make_denied_response(
                "权限边界校验拦截：输出内容超出当前角色授权数据范围，已阻断返回。",
                scope=f"角色={role or '未认证'} | 输出权限边界拦截（受限行与受限文本已阻断）",
                advice=["请缩小查询范围至当前角色授权口径。"],
            )
            return 200 if role else 403, denied, audit

    def _execute_offline_synthetic(
        self,
        *,
        role_header: str | None,
        principal: Principal | None,
        query: Any,
        thread_id: Any,
        scenario: Any,
        v1_delegate: V1DelegateFn | None,
        entry_label: str = "sync",
    ) -> tuple[int, dict[str, Any], dict[str, Any]]:
        audit: dict[str, Any] = {
            "runtime_mode": "offline_synthetic",
            "entry_label": entry_label,
            "permission_checked_first": True,
            "context_loaded": False,
            "warehouse_accessed": False,
            "kb_searched": False,
            "public_searched": False,
            "v1_delegated": False,
            "v1_entry_meta": None,
        }

        eff_role_header = principal.role if principal is not None else role_header
        eff_subject_id = principal.subject_id if principal is not None else None
        role, role_err = validate_role(eff_role_header)
        if role_err is not None or role is None:
            resp = make_denied_response(
                role_err or "身份校验失败",
                scope=f"角色=未认证 | 场景={scenario if scenario in VALID_SCENARIOS else 'unknown'} | 权限预检拦截（未读取上下文/数仓/知识/公开资料）",
                advice=["请在请求头传入合法的 X-Demo-Role（ops / manager / analyst）后重试。"],
                follow_up=None,
            )
            return self._safe_return(None, 403, resp, audit)

        if not isinstance(query, str) or not query.strip():
            return self._safe_return(
                role,
                400,
                make_error_response("参数错误：query 必须为非空字符串。", scope=f"角色={role} | 参数校验失败"),
                audit,
            )
        if not isinstance(thread_id, str) or not thread_id.strip():
            return self._safe_return(
                role,
                400,
                make_error_response("参数错误：thread_id 必须为非空字符串。", scope=f"角色={role} | 参数校验失败"),
                audit,
            )
        if scenario not in VALID_SCENARIOS:
            return self._safe_return(
                role,
                400,
                make_error_response(
                    f"参数错误：scenario 必须为 complete 或 missing，收到 {scenario!r}。",
                    scope=f"角色={role} | 参数校验失败",
                ),
                audit,
            )

        clean_query = query.strip()
        clean_tid = thread_id.strip()

        perm: PermissionDecision = authorize_query(role, clean_query)
        if not perm.allowed:
            role_hint = (
                "您可以改为查询家居(H)的销售或价量拆解，例如：为什么家居 H 销售额下降了？"
                if role == "ops"
                else "您可以改为查询全品类汇总表现，例如：为什么整体销售额下降了？"
            )
            resp = make_denied_response(
                perm.reason,
                scope=f"角色={role}（本机合成测试身份） | 场景={scenario} | 权限预检拦截（受限行不返回）",
                advice=[role_hint],
                follow_up="是否改为查询当前角色授权范围内的数据口径？",
            )
            return self._safe_return(role, 200, resp, audit)

        session = self.sessions.get(role, scenario, clean_tid, subject_id=eff_subject_id)
        audit["context_loaded"] = True

        parsed = parse_turn(clean_query, role, session)

        if role == "ops" and parsed.category_scope in ("D", "ALL", "TOTAL"):
            resp = make_denied_response(
                "权限不足：当前角色 ops 仅授权访问家居(H)品类，不能查看未授权品类或全品类汇总。",
                scope=f"角色=ops（本机合成测试身份） | 场景={scenario} | 解析后权限拦截（受限行不返回）",
                advice=["请限定在家居(H)品类范围内查询。"],
                follow_up="是否改为查看家居(H) 2026年5月→6月销售额与价量拆解？",
            )
            return self._safe_return(role, 200, resp, audit)
        if role == "manager" and parsed.category_scope in ("H", "D", "ALL"):
            resp = make_denied_response(
                "权限不足：当前角色 manager 仅授权查看全品类汇总(TOTAL)，不能查看任何品类明细或按品类下钻。",
                scope=f"角色=manager（本机合成测试身份） | 场景={scenario} | 解析后权限拦截（受限行不返回）",
                advice=["请查询全品类汇总口径的销售额或整体价量变动。"],
                follow_up="是否改为查看 2026年5月→6月全品类汇总的销售额与价量拆解？",
            )
            return self._safe_return(role, 200, resp, audit)

        delegate_fn: V1DelegateFn = v1_delegate or (
            lambda r, s, t, q: {
                "mapped_unified_endpoint": "/api/unified/ask",
                "v1_ref": "offline_v1_sim",
                "v1_route": "passthrough",
                "v1_answer": "",
            }
        )

        if parsed.intent in ("fallback", "enterprise_no_basis"):
            resp_dict, v1_meta = self._handle_v1_fallback(
                role=role,
                scenario=scenario,
                thread_id=clean_tid,
                query=clean_query,
                parsed=parsed,
                v1_delegate=delegate_fn,
            )
            audit["v1_delegated"] = True
            audit["v1_entry_meta"] = v1_meta
            return self._safe_return(role, 200, resp_dict, audit)

        if parsed.intent == "clarify":
            resp_dict = self._handle_clarify(role, scenario, session, parsed)
            return self._safe_return(role, 200, resp_dict, audit)

        if parsed.intent == "out_of_window":
            resp_dict = self._handle_out_of_window(role, scenario, parsed)
            return self._safe_return(role, 200, resp_dict, audit)

        if parsed.intent == "knowledge":
            resp_dict = self._handle_knowledge(role, scenario, clean_tid, perm, parsed, audit, v1_delegate=delegate_fn)
            self._update_session(session, parsed, clear_pending=True)
            return self._safe_return(role, 200, resp_dict, audit)

        resp_dict = self._handle_warehouse_or_hybrid(
            role, scenario, clean_tid, perm, parsed, audit, v1_delegate=delegate_fn
        )
        self._update_session(session, parsed, clear_pending=True)
        return self._safe_return(role, 200, resp_dict, audit)

    def _update_session(self, session: SessionContext, parsed: ParsedTurn, *, clear_pending: bool) -> None:
        if parsed.period_mode:
            session.period_mode = parsed.period_mode
        if parsed.intent in ("sales", "price_volume", "why_drop", "drilldown", "knowledge", "hybrid"):
            session.metric = parsed.intent
        if parsed.category_scope:
            session.category = parsed.category_scope
        if clear_pending:
            session.pending_clarification = None
        session.turn_count += 1
        self._save_session(session)

    def _handle_clarify(
        self,
        role: str,
        scenario: str,
        session: SessionContext,
        parsed: ParsedTurn,
    ) -> dict[str, Any]:
        session.pending_clarification = {
            "slot": parsed.clarify_slot,
            "base_metric": session.metric or ("sales" if parsed.clarify_slot == "month" else None),
            "base_period": parsed.period_mode or session.period_mode,
            "base_category": parsed.category_scope or session.category,
        }
        session.turn_count += 1
        self._save_session(session)

        q_text = parsed.clarify_question or "请问您要查看 2026年5月、2026年6月，还是 2026年5月→6月 对比？"
        return TerminalResponse(
            status="clarify",
            answer=f"为保证口径准确，当前仅需确认一项关键信息：{q_text}",
            scope=_build_scope(role, scenario, parsed, extra="待澄清单一项"),
            gaps=[f"尚未明确关键口径项：{parsed.clarify_slot}"],
            hypotheses=[],
            needed=[f"请补充确认：{parsed.clarify_slot}"],
            advice=["回复简短选项即可（如「2026年6月」或「5月到6月」），系统将沿用本会话已确认条件继续回答。"],
            follow_up=q_text,
            evidence=[],
            rows=[],
        ).to_dict()

    def _handle_out_of_window(self, role: str, scenario: str, parsed: ParsedTurn) -> dict[str, Any]:
        missing_str = "、".join(parsed.out_of_window_months)
        req_months = parsed.requested_months or parsed.out_of_window_months
        req_period_str = (
            "→".join(req_months) if len(req_months) >= 2 else (req_months[0] if req_months else missing_str)
        )
        corr_tag = "显式更正，" if parsed.explicit_correction else ""
        return TerminalResponse(
            status="partial",
            answer=(
                f"【缺口披露】您请求的期间 {req_period_str} 中包含 {missing_str}，"
                f"当前合成数仓仅收录 2026-05（2026年5月）与 2026-06（2026年6月）数据，暂不包含 {missing_str} 的销售记录，"
                "因此无法完成该期间的完整对比或查询（存在数据缺口，不补零、不外推、不以单月数据冒充跨月结果）。"
            ),
            scope=_build_scope(
                role,
                scenario,
                parsed,
                extra=f"期间={req_period_str}（{corr_tag}含超出合成仓窗口月份 {missing_str}）",
            ),
            gaps=[
                f"合成数仓缺少 {missing_str} 数据（仅覆盖 2026-05 与 2026-06），无法完成 {req_period_str} 口径计算。"
            ],
            hypotheses=[],
            needed=[f"{missing_str} 的销售量价原始记录"],
            advice=["可改查已收录窗口内的 2026年5月、2026年6月或 2026年5月→6月 对比。"],
            follow_up="是否改为查看已收录的 2026年5月→2026年6月 销售与价量拆解？",
            evidence=[],
            rows=[],
        ).to_dict()

    def _handle_v1_fallback(
        self,
        *,
        role: str,
        scenario: str,
        thread_id: str,
        query: str,
        parsed: ParsedTurn,
        v1_delegate: V1DelegateFn,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        v1_res = v1_delegate(role, scenario, thread_id, query)
        v1_answer = str(v1_res.get("v1_answer") or "").strip()
        v1_entry = str(v1_res.get("mapped_unified_endpoint") or "/api/unified/ask")
        v1_ref = str(v1_res.get("v1_ref") or "offline_v1_sim")
        v1_route = str(v1_res.get("v1_route") or "passthrough")

        if parsed.missing_enterprise_topics:
            topics_str = "、".join(parsed.missing_enterprise_topics)
            answer = (
                f"【已委托 V1（离线模拟）】您询问的「{topics_str}」属于本企业内部事实/财务或经营指标，"
                "超出 V2 首版合成数仓与知识库覆盖范围，当前缺少可核实依据（不编造、不外发）。"
                "已通过隔离适配层委托至 V1 离线模拟基线处理。" + (f" V1 离线回执：{v1_answer}" if v1_answer else "")
            )
            scope = (
                f"角色={role}（本机合成测试身份） | 场景={scenario} | "
                "路由=V1 离线模拟委托（企业内部事实超出 V2 范围，未连接真实数仓/模型，不编造、不外发）"
            )
            gaps = [
                f"合成数仓与本地知识库缺少「{topics_str}」的可核实企业内部记录，拒绝编造无依据企业事实。",
                "当前运行在离线隔离模式，V1 委托结果由本地离线模拟基线生成，未查询真实 Doris/RAGFlow、企业内部台账或外部网络。",
            ]
            needed = [
                f"经核实的企业内部资料来源（对应「{topics_str}」，如财务报表、HR/工商台账或内部经营系统）。",
                "如需真实历史数仓或企业知识检索，请在获授权的正式环境使用 V1 服务。",
            ]
            ev_detail = (
                f"离线模拟委托回执（route={v1_route}，未调用真实 Doris/RAGFlow/LLM，不编造企业事实）：{v1_answer[:240]}"
            )
        else:
            answer = (
                "【已委托 V1（离线模拟）】该问题不在 V2 首版能力覆盖范围内，"
                "已通过隔离适配层委托至 V1 离线模拟基线处理。" + (f" V1 离线回执：{v1_answer}" if v1_answer else "")
            )
            scope = f"角色={role}（本机合成测试身份） | 场景={scenario} | 路由=V1 离线模拟委托（未连接真实数仓/模型）"
            gaps = ["当前运行在离线隔离模式，V1 委托结果由离线模拟基线生成，未查询真实 Doris/RAGFlow 或外部模型。"]
            needed = ["如需真实历史数仓或 RAGFlow 检索，请在获授权的正式环境使用 V1 服务。"]
            ev_detail = f"离线模拟委托回执（route={v1_route}，未调用真实 Doris/RAGFlow/LLM）：{v1_answer[:240]}"

        ev = EvidenceItem(
            id=f"V1-DELEGATE-{v1_ref[:16]}",
            source=f"v1_offline_delegation:{v1_entry}",
            detail=ev_detail,
        )
        resp = TerminalResponse(
            status="fallback",
            answer=answer,
            scope=scope,
            gaps=gaps,
            hypotheses=[],
            needed=needed,
            advice=["若您想体验 V2 首版能力，可改问 2026年5月→6月 销售额、价量拆解或通用电商知识。"],
            follow_up="是否切换为 2026年5月→6月 销售与价量分析？",
            evidence=[ev],
            rows=[],
        ).to_dict()
        return resp, v1_res

    def _delegate_oos_subclause(
        self,
        *,
        role: str,
        scenario: str,
        thread_id: str,
        parsed: ParsedTurn,
        v1_delegate: V1DelegateFn,
        audit: dict[str, Any],
    ) -> tuple[str, EvidenceItem]:
        oos_q = parsed.oos_subquery or "、".join(parsed.out_of_scope_subtopics)
        v1_res = v1_delegate(role, scenario, thread_id, oos_q)
        audit["v1_delegated"] = True
        audit["v1_entry_meta"] = v1_res
        v1_answer = str(v1_res.get("v1_answer") or "").strip()
        v1_entry = str(v1_res.get("mapped_unified_endpoint") or "/api/unified/ask")
        v1_ref = str(v1_res.get("v1_ref") or "offline_v1_sim")
        v1_route = str(v1_res.get("v1_route") or "unsupported_dimension")
        ev = EvidenceItem(
            id=f"V1-DELEGATE-{v1_ref[:16]}",
            source=f"v1_offline_delegation:{v1_entry}",
            detail=f"范围外子问题离线模拟委托回执（route={v1_route}，未调用真实 Doris/RAGFlow/LLM）：{v1_answer[:240]}",
        )
        return v1_answer, ev

    def _handle_knowledge(
        self,
        role: str,
        scenario: str,
        thread_id: str,
        perm: PermissionDecision,
        parsed: ParsedTurn,
        audit: dict[str, Any],
        *,
        v1_delegate: V1DelegateFn,
    ) -> dict[str, Any]:
        assert self.kb is not None and self.public_corpus is not None
        evidence: list[EvidenceItem] = []
        answer_parts: list[str] = []
        gaps: list[str] = []
        needed: list[str] = []
        advice: list[str] = []

        if parsed.wants_knowledge:
            kb_hits = self.kb.search(parsed.raw_query, top_k=2)
            audit["kb_searched"] = True
            for item in kb_hits:
                answer_parts.append(f"【{item.title}】{item.detail}")
                evidence.append(
                    EvidenceItem(
                        id=item.id,
                        source=item.source,
                        detail=item.detail,
                        published_at=item.published_at,
                        retrieved_at=item.retrieved_at,
                    )
                )

        if parsed.wants_public:
            pub_hits = self.public_corpus.search(parsed.raw_query, allowed_topics=perm.public_topics)
            audit["public_searched"] = True
            if pub_hits:
                conflict_lines = ["【本地合成公开资料（冲突并列呈现，仅本地离线样本、未外送任何内部数据）】"]
                for doc in pub_hits:
                    conflict_lines.append(
                        f"- {doc.source}（发布 {doc.published_at} / 检索 {doc.retrieved_at}）：{doc.detail}"
                    )
                    evidence.append(
                        EvidenceItem(
                            id=doc.id,
                            source=doc.source,
                            detail=doc.detail,
                            published_at=doc.published_at,
                            retrieved_at=doc.retrieved_at,
                        )
                    )
                answer_parts.append("\n".join(conflict_lines))
                gaps.append("不同外部公开资料在口径与趋势判断上存在明显分歧，均属外部参考而非本企业内部实测数据。")
                needed.append("如要验证外部趋势是否适用于本公司，需对照内部同期成交、折扣与渠道流量明细。")
                advice.append("引用外部报告前请核对统计口径（如支付口径 vs 发货口径、样本范围），勿与内部数据混用。")

        status = "answered"
        if parsed.missing_enterprise_topics:
            status = "partial"
            topics_str = "、".join(parsed.missing_enterprise_topics)
            answer_parts.append(
                f"【缺口披露】您同时询问的「{topics_str}」属于本企业内部事实/财务组织字段，当前合成数仓与知识库缺少依据，暂无法提供。"
            )
            gaps.append(f"缺少「{topics_str}」的权威企业内部记录，仅回答了有依据的通用知识/公开资料部分。")
            needed.append(f"经核实的企业内部资料（对应「{topics_str}」）。")

        if parsed.out_of_scope_subtopics:
            status = "partial"
            oos_str = "、".join(parsed.out_of_scope_subtopics)
            v1_answer, v1_ev = self._delegate_oos_subclause(
                role=role,
                scenario=scenario,
                thread_id=thread_id,
                parsed=parsed,
                v1_delegate=v1_delegate,
                audit=audit,
            )
            evidence.append(v1_ev)
            answer_parts.append(
                f"【范围边界缺口与 V1 离线模拟委托】您同时询问的「{oos_str}」超出当前 V2 合成数仓支持范围，"
                "已将范围外子问题通过隔离适配层委托至 V1 离线模拟基线处理（不编造、不外发）；以上仅回答有依据的通用知识/公开资料部分。"
                + (f" V1 离线回执：{v1_answer}" if v1_answer else "")
            )
            gaps.append(
                f"「{oos_str}」不在合成数仓与 V2 首版支持范围内，已委托 V1 离线模拟处理并仅返回有依据的知识/公开资料部分。"
            )
            needed.append(f"针对「{oos_str}」的对应业务系统数据源或获授权正式环境的 V1 专项能力。")

        if not advice:
            advice.append("如需结合本企业 2026年5月→6月 授权合成销售数据做定量测算，可直接指定月份与指标。")

        return TerminalResponse(
            status=status,
            answer="\n".join(answer_parts),
            scope=_build_scope(role, scenario, parsed, extra="本地合成知识/公开资料（离线不外送）"),
            gaps=gaps,
            hypotheses=[],
            needed=needed,
            advice=advice,
            follow_up="是否需要结合 2026年5月→6月 授权范围内合成销售数据进一步对照分析？",
            evidence=evidence,
            rows=[],
        ).to_dict()

    def _build_rows_and_facts(
        self,
        role: str,
        scenario: str,
        parsed: ParsedTurn,
    ) -> tuple[str, list[ResultRow], list[EvidenceItem], list[str], list[str], list[str], list[str], list[str]]:
        assert self.warehouse is not None
        period = parsed.period_mode or "compare_05_06"
        cat_scope = parsed.category_scope or ("H" if role == "ops" else ("TOTAL" if role == "manager" else "ALL"))
        is_compare = period == "compare_05_06"
        include_pv = is_compare and parsed.intent in ("price_volume", "why_drop", "hybrid", "drilldown", "sales")
        if not is_compare:
            include_pv = False

        months_tuple = (
            ("2026-05",)
            if period == "single_05"
            else (("2026-06",) if period == "single_06" else ("2026-05", "2026-06"))
        )

        rows: list[ResultRow] = []
        evidence: list[EvidenceItem] = []
        facts: list[str] = []
        gaps: list[str] = []
        hypotheses: list[str] = []
        needed: list[str] = []
        advice: list[str] = []

        def _row_from_calc(c: CategoryCalc) -> ResultRow:
            if period == "single_05":
                return ResultRow(category=c.category, before=c.before, after=None, volume=None, price=None)
            if period == "single_06":
                return ResultRow(category=c.category, before=None, after=c.after, volume=None, price=None)
            return ResultRow(
                category=c.category,
                before=c.before,
                after=c.after,
                volume=c.volume if include_pv else None,
                price=c.price if include_pv else None,
            )

        if role == "manager":
            _h, _d, total = self.warehouse.calc_total(scenario)
            rows.append(_row_from_calc(total))
            evidence.extend(self.warehouse.evidence_for_manager_summary(scenario, months_tuple))

            is_missing = (period in ("single_06", "compare_05_06")) and (total.after is None)
            if period == "single_05":
                facts.append(f"【结论/事实】2026年5月全品类汇总销售额为 {total.before} 元（人民币）。")
            elif period == "single_06":
                if is_missing:
                    facts.append(
                        "【结论/事实】2026年6月因存在部分单价数据缺失，全品类完整汇总销售额暂无法计算（按口径不补零、不沿用上月单价、不报完整总额）。"
                    )
                    gaps.append("2026年6月存在部分单价数据缺失，导致 6月完整汇总销售额不可计算。")
                else:
                    facts.append(f"【结论/事实】2026年6月全品类汇总销售额为 {total.after} 元（人民币）。")
            else:
                if is_missing:
                    facts.append(
                        f"【结论/事实】2026年5月全品类汇总销售额为 {total.before} 元；"
                        "2026年6月因存在部分单价数据缺失，完整汇总销售额与总价格贡献均暂无法计算（不补零、不沿用上月单价、不报完整总额）。"
                        f"基于已知销量与基期单价按品类先量后价汇总的量贡献为 {_fmt_signed(total.volume)} 元。"
                    )
                    gaps.append("2026年6月存在部分单价数据缺失，完整汇总销售额与总价格贡献缺失。")
                else:
                    facts.append(
                        f"【结论/事实】2026年5月→6月全品类汇总销售额由 {total.before} 元{_change_verb(total.delta)} {total.after} 元，"
                        f"净变动 {_fmt_signed(total.delta)} 元（{_fmt_pct(total.delta_pct)}）。"
                        f"按品类先量后价汇总拆解：量贡献 {_fmt_signed(total.volume)} 元，价贡献 {_fmt_signed(total.price)} 元。"
                    )

            if parsed.intent in ("why_drop", "price_volume", "hybrid"):
                facts.append(
                    "【归因边界】价量拆解属于会计恒等式（量贡献 + 价贡献 = 销售额变动），仅反映账面变动构成，不能直接等同于业务原因。"
                )
                gaps.append("汇总视图不包含品类明细，且缺少流量、转化率、促销折扣、SKU价格带与退货等业务归因字段。")
                hypotheses.extend(_build_manager_hypotheses(total, is_missing=is_missing))
                needed.extend(
                    [
                        "2026年5–6月促销折扣台账与毛利率报表（汇总及授权部门复核）",
                        "2026年5–6月全站流量（UV）、下单转化率（CVR）与客单价价格带分布",
                    ]
                )
                if is_missing:
                    needed.insert(0, "补齐 2026年6月缺失单价记录后再复算完整汇总与价格贡献")
                advice.append("建议先核对缺失单价记录（如适用），再联合运营/分析团队排查折扣力度与流量转化漏斗。")
            else:
                if is_missing:
                    needed.append("补齐 2026年6月缺失单价记录后重算汇总销售额")
                advice.append("如需进一步诊断变动构成，可继续查看全品类汇总的价量拆解。")

            status = "partial" if is_missing else "answered"
            return status, rows, evidence, facts, gaps, hypotheses, needed, advice

        if role == "ops":
            h = self.warehouse.calc_category("H", scenario)
            rows.append(_row_from_calc(h))
            evidence.extend(self.warehouse.evidence_for_category("H", scenario, months_tuple))
            is_h_missing = (period in ("single_06", "compare_05_06")) and (h.after is None)

            if period == "single_05":
                facts.append(
                    f"【结论/事实】{h.category_name}({h.category}) 2026年5月销售额为 {h.before} 元（销量 {h.before_qty} 件 × 单价 {h.before_price} 元）。"
                )
            elif period == "single_06":
                if is_h_missing:
                    facts.append(
                        f"【结论/事实】{h.category_name}({h.category}) 2026年6月已知销量 {h.after_qty} 件但单价缺失，6月销售额暂无法计算（不补零、不沿用上月单价）。"
                    )
                    gaps.extend(list(h.missing_reasons))
                else:
                    facts.append(
                        f"【结论/事实】{h.category_name}({h.category}) 2026年6月销售额为 {h.after} 元（销量 {h.after_qty} 件 × 单价 {h.after_price} 元）。"
                    )
            else:
                if is_h_missing:
                    facts.append(
                        f"【结论/事实】{h.category_name}({h.category}) 2026年5月销售额为 {h.before} 元（{h.before_qty}件×{h.before_price}元）；"
                        f"2026年6月已知销量 {h.after_qty} 件但单价缺失，6月销售额与价贡献暂无法计算（按基期单价测算量贡献 {_fmt_signed(h.volume)} 元）。"
                    )
                    gaps.extend(list(h.missing_reasons))
                else:
                    facts.append(
                        f"【结论/事实】{h.category_name}({h.category}) 2026年5月→6月销售额由 {h.before} 元（{h.before_qty}件×{h.before_price}元）"
                        f"{_change_verb(h.delta)} {h.after} 元（{h.after_qty}件×{h.after_price}元），"
                        f"净变动 {_fmt_signed(h.delta)} 元（{_fmt_pct(h.delta_pct)}）。"
                        f"按先量后价拆解：量贡献 {_fmt_signed(h.volume)} 元，价贡献 {_fmt_signed(h.price)} 元。"
                    )

            if parsed.intent in ("why_drop", "price_volume", "hybrid"):
                facts.append(
                    f"【归因边界】上述价量拆解（量贡献 {_fmt_signed(h.volume)} 元、价贡献 {_fmt_signed(h.price)} 元）"
                    "属于会计恒等式，仅说明账面变动结构，不能直接等同于业务原因。"
                )
                gaps.append("当前合成仓缺少家居(H)的曝光/点击/转化漏斗、价格弹性测试、库存缺货及退换货记录。")
                hypotheses.extend(_build_category_hypotheses(h, is_missing=is_h_missing))
                needed.extend(
                    [
                        "家居(H) 2026年5–6月SKU级曝光、点击率、加购转化率及支付转化率",
                        "家居(H) 6月调价记录、满减/券后实付价及畅销SKU库存缺货日志",
                    ]
                )
                advice.append("建议优先排查家居(H)价格变动后的转化率变化与核心SKU库存情况，再评估组合策略或投放调整。")
            else:
                advice.append("如需分析家居(H)销售额变动构成，可进一步做 5月→6月 价量拆解。")

            return ("partial" if is_h_missing else "answered"), rows, evidence, facts, gaps, hypotheses, needed, advice

        h, d, total = self.warehouse.calc_total(scenario)
        only_total = bool(
            cat_scope == "TOTAL"
            and any(tok in parsed.raw_query for tok in ("仅汇总", "只看汇总", "只要汇总", "只看总计"))
        )
        if cat_scope == "H":
            target_cats = ["H"]
        elif cat_scope == "D":
            target_cats = ["D"]
        elif only_total:
            target_cats = ["TOTAL"]
        else:
            target_cats = ["H", "D", "TOTAL"]

        for code in target_cats:
            if code == "H":
                rows.append(_row_from_calc(h))
                evidence.extend(self.warehouse.evidence_for_category("H", scenario, months_tuple))
            elif code == "D":
                rows.append(_row_from_calc(d))
                evidence.extend(self.warehouse.evidence_for_category("D", scenario, months_tuple))
            else:
                rows.append(_row_from_calc(total))
                if "H" not in target_cats:
                    evidence.extend(self.warehouse.evidence_for_category("H", scenario, months_tuple))
                if "D" not in target_cats:
                    evidence.extend(self.warehouse.evidence_for_category("D", scenario, months_tuple))

        missing_calcs = [
            c
            for code, c in (("H", h), ("D", d))
            if (code in target_cats or "TOTAL" in target_cats)
            and period in ("single_06", "compare_05_06")
            and c.after is None
        ]
        is_missing = len(missing_calcs) > 0

        if target_cats == ["H"]:
            if period == "single_05":
                facts.append(
                    f"【结论/事实】{h.category_name}(H) 2026年5月销售额为 {h.before} 元（{h.before_qty}件×{h.before_price}元）。"
                )
            elif period == "single_06":
                if h.after is None:
                    facts.append(
                        f"【结论/事实】{h.category_name}(H) 2026年6月已知销量 {h.after_qty} 件但单价未知，6月销售额暂无法计算（不补零、不沿用5月 {h.before_price} 元单价）。"
                    )
                else:
                    facts.append(
                        f"【结论/事实】{h.category_name}(H) 2026年6月销售额为 {h.after} 元（{h.after_qty}件×{h.after_price}元）。"
                    )
            else:
                if h.after is None:
                    facts.append(
                        f"【结论/事实】{h.category_name}(H) 2026年5月销售额为 {h.before} 元（{h.before_qty}件×{h.before_price}元）；"
                        f"2026年6月已知销量 {h.after_qty} 件但单价未知，6月销售额与价贡献暂无法计算（按基期单价测算量贡献 {_fmt_signed(h.volume)} 元）。"
                    )
                else:
                    facts.append(
                        f"【结论/事实】{h.category_name}(H) 2026年5月→6月销售额由 {h.before} 元{_change_verb(h.delta)} {h.after} 元，"
                        f"净变动 {_fmt_signed(h.delta)} 元（{_fmt_pct(h.delta_pct)}）；先量后价拆解：量贡献 {_fmt_signed(h.volume)} 元、价贡献 {_fmt_signed(h.price)} 元。"
                    )
        elif target_cats == ["D"]:
            if period == "single_05":
                facts.append(
                    f"【结论/事实】{d.category_name}(D) 2026年5月销售额为 {d.before} 元（{d.before_qty}件×{d.before_price}元）。"
                )
            elif period == "single_06":
                if d.after is None:
                    facts.append(
                        f"【结论/事实】{d.category_name}(D) 2026年6月已知销量 {d.after_qty} 件，但源记录 {d.evidence_ids[1]} 单价未知，"
                        f"故 6月销售额暂无法计算（不补零、不沿用5月 {d.before_price} 元单价）。"
                    )
                else:
                    facts.append(
                        f"【结论/事实】{d.category_name}(D) 2026年6月销售额为 {d.after} 元（{d.after_qty}件×{d.after_price}元）。"
                    )
            else:
                if d.after is None:
                    facts.append(
                        f"【结论/事实】{d.category_name}(D) 2026年5月销售额为 {d.before} 元（{d.before_qty}件×{d.before_price}元）；"
                        f"2026年6月源记录 {d.evidence_ids[1]} 已知销量 {d.after_qty} 件但单价未知，故 6月销售额与价格贡献暂无法计算（不补零、不沿用上月单价）。"
                        f"仅基于已知销量与5月基期单价，量贡献为 {_fmt_signed(d.volume)} 元。"
                    )
                else:
                    facts.append(
                        f"【结论/事实】{d.category_name}(D) 2026年5月→6月销售额由 {d.before} 元{_change_verb(d.delta)} {d.after} 元，"
                        f"净变动 {_fmt_signed(d.delta)} 元（{_fmt_pct(d.delta_pct)}）；先量后价拆解：量贡献 {_fmt_signed(d.volume)} 元、价贡献 {_fmt_signed(d.price)} 元。"
                    )
        else:
            if period == "single_05":
                facts.append(
                    f"【结论/事实】2026年5月全品类汇总销售额为 {total.before} 元，"
                    f"其中{h.category_name}(H) {h.before} 元（{h.before_qty}×{h.before_price}）、"
                    f"{d.category_name}(D) {d.before} 元（{d.before_qty}×{d.before_price}）。"
                )
            elif period == "single_06":
                if is_missing:
                    known_parts = []
                    miss_parts = []
                    for c in (h, d):
                        if c.after is not None:
                            known_parts.append(
                                f"{c.category_name}({c.category}) {c.after} 元（{c.after_qty}×{c.after_price}）"
                            )
                        else:
                            miss_parts.append(
                                f"{c.category_name}({c.category}) 源记录 {c.evidence_ids[1]} 单价未知（仅知销量 {c.after_qty} 件）"
                            )
                    facts.append(
                        f"【结论/事实】2026年6月已核实部分：{'、'.join(known_parts) if known_parts else '无'}；"
                        f"缺失部分：{'、'.join(miss_parts)}。"
                        "受单价缺失影响，缺失品类与全品类完整总额均暂无法计算（严禁补零、严禁沿用上月单价、严禁以部分品类金额冒充完整总额）。"
                    )
                else:
                    facts.append(
                        f"【结论/事实】2026年6月全品类汇总销售额为 {total.after} 元，"
                        f"其中{h.category_name}(H) {h.after} 元（{h.after_qty}×{h.after_price}）、"
                        f"{d.category_name}(D) {d.after} 元（{d.after_qty}×{d.after_price}）。"
                    )
            else:
                if is_missing:
                    known_lines = []
                    miss_lines = []
                    for c in (h, d):
                        if c.after is not None:
                            known_lines.append(
                                f"{c.category_name}({c.category}) {c.before}→{c.after} 元"
                                f"（净变动 {_fmt_signed(c.delta)} 元，量 {_fmt_signed(c.volume)} 元、价 {_fmt_signed(c.price)} 元）"
                            )
                        else:
                            miss_lines.append(
                                f"{c.category_name}({c.category}) 源记录 {c.evidence_ids[1]} 单价缺失"
                                f"（已知销量 {c.after_qty} 件，基期单价测算量贡献 {_fmt_signed(c.volume)} 元，6月销售额与价贡献不可算）"
                            )
                    facts.append(
                        f"【结论/事实】2026年5月全品类汇总销售额为 {total.before} 元"
                        f"（{h.category_name} H {h.before} 元、{d.category_name} D {d.before} 元）。"
                        f"2026年6月可核实部分：{'；'.join(known_lines) if known_lines else '无'}；"
                        f"缺失部分：{'；'.join(miss_lines)}。"
                        f"因此全品类 6月完整总额与总价贡献暂无法计算（不补零、不沿用上月单价、不报完整总额）；"
                        f"按已知销量与基期单价汇总的全品类量贡献为 {_fmt_signed(total.volume)} 元。"
                    )
                else:
                    facts.append(
                        f"【结论/事实】2026年5月→6月全品类汇总销售额由 {total.before} 元{_change_verb(total.delta)} {total.after} 元，"
                        f"净变动 {_fmt_signed(total.delta)} 元（{_fmt_pct(total.delta_pct)}）。"
                        f"按品类先量后价拆解：全品类量贡献 {_fmt_signed(total.volume)} 元、价贡献 {_fmt_signed(total.price)} 元；"
                        f"其中{h.category_name}(H) {h.before}→{h.after} 元（{_fmt_signed(h.delta)} 元，量 {_fmt_signed(h.volume)} / 价 {_fmt_signed(h.price)}），"
                        f"{d.category_name}(D) {d.before}→{d.after} 元（{_fmt_signed(d.delta)} 元，量 {_fmt_signed(d.volume)} / 价 {_fmt_signed(d.price)}）。"
                    )

        if is_missing:
            for mc in missing_calcs:
                gaps.extend(list(mc.missing_reasons))
                needed.append(
                    f"补齐 {mc.evidence_ids[1]}（2026年6月{mc.category_name}品类）实际成交单价与结算明细后重算完整总额与价贡献"
                )
            gaps.append("受缺失单价影响，对应品类6月销售额、全品类完整总额与总价格贡献均留空（null）。")

        if parsed.intent in ("why_drop", "price_volume", "hybrid"):
            facts.append(
                "【归因边界】价量拆解属于会计恒等式（量贡献 + 价贡献 = 销售额变动），仅说明账面结构，不能直接等同于业务原因。"
            )
            gaps.append(
                "合成仓仅含品类级月度销量与单价，缺少流量/转化漏斗、促销折扣率、SKU价格带结构、库存缺货及退货原因数据。"
            )
            if "H" in target_cats or target_cats == ["TOTAL"]:
                hypotheses.extend(_build_category_hypotheses(h, is_missing=(h.after is None))[:1])
            if "D" in target_cats or target_cats == ["TOTAL"]:
                hypotheses.extend(_build_category_hypotheses(d, is_missing=(d.after is None))[:1])
            needed.extend(
                [
                    "家居(H)与数码(D) 2026年5–6月SKU级成交价格带、促销补贴与折扣明细",
                    "各品类 2026年5–6月曝光、点击、加购、下单转化漏斗及核心SKU库存缺货日志",
                ]
            )
            advice.extend(
                [
                    "按各品类量价变动方向，分别核查促销折扣力度、SKU价格带结构与核心品库存状况。",
                    "同步拉通曝光→点击→加购→支付漏斗数据，区分自然需求变化与运营策略弹性影响。",
                ]
            )
        else:
            if is_missing:
                advice.append("建议先补齐缺失记录的成交单价并完成对账，再输出 6月完整汇总及价量归因。")
            else:
                advice.append("建议进一步结合价量拆解与促销/转化数据定位各品类变动驱动因素。")

        status = "partial" if is_missing else "answered"
        return status, rows, evidence, facts, gaps, hypotheses, needed, advice

    def _handle_warehouse_or_hybrid(
        self,
        role: str,
        scenario: str,
        thread_id: str,
        perm: PermissionDecision,
        parsed: ParsedTurn,
        audit: dict[str, Any],
        *,
        v1_delegate: V1DelegateFn,
    ) -> dict[str, Any]:
        assert self.kb is not None and self.public_corpus is not None
        audit["warehouse_accessed"] = True
        status, rows, evidence, facts, gaps, hypotheses, needed, advice = self._build_rows_and_facts(
            role, scenario, parsed
        )

        if parsed.intent == "hybrid":
            if parsed.wants_knowledge:
                clauses = [c.strip() for c in re.split(r"[？?。！!；;，,]+", parsed.raw_query) if c.strip()]
                kb_clauses = [
                    c
                    for c in clauses
                    if re.search(
                        r"定义|口径|公式|怎么算|如何计算|什么是|含义|概念|复购率|客单价|AOV|转化率|漏斗|促销|价格弹性|辛普森|结构效应",
                        c,
                        re.I,
                    )
                ]
                kb_query = " ".join(kb_clauses) if kb_clauses else parsed.raw_query
                kb_hits = self.kb.search(kb_query, top_k=2 if kb_clauses else 1)
                audit["kb_searched"] = True
                for item in kb_hits:
                    facts.append(f"【方法/口径参考：{item.title}】{item.detail}")
                    evidence.append(
                        EvidenceItem(
                            id=item.id,
                            source=item.source,
                            detail=item.detail,
                            published_at=item.published_at,
                            retrieved_at=item.retrieved_at,
                        )
                    )
            if parsed.wants_public or not parsed.wants_knowledge:
                pub_hits = self.public_corpus.search(parsed.raw_query, allowed_topics=perm.public_topics)
                audit["public_searched"] = True
                if pub_hits:
                    pub_lines = ["【本地合成公开资料参考（冲突并列，仅外部背景、非内部因果证明，数据不外送）】"]
                    for doc in pub_hits:
                        pub_lines.append(
                            f"- {doc.source}（发布 {doc.published_at} / 检索 {doc.retrieved_at}）：{doc.detail}"
                        )
                        evidence.append(
                            EvidenceItem(
                                id=doc.id,
                                source=doc.source,
                                detail=doc.detail,
                                published_at=doc.published_at,
                                retrieved_at=doc.retrieved_at,
                            )
                        )
                    facts.append("\n".join(pub_lines))
                    gaps.append("外部公开资料存在口径与方向冲突，仅可作为假设线索，不能直接证明本公司内部变动原因。")

        if parsed.out_of_scope_subtopics:
            status = "partial"
            oos_str = "、".join(parsed.out_of_scope_subtopics)
            v1_answer, v1_ev = self._delegate_oos_subclause(
                role=role,
                scenario=scenario,
                thread_id=thread_id,
                parsed=parsed,
                v1_delegate=v1_delegate,
                audit=audit,
            )
            evidence.append(v1_ev)
            facts.append(
                f"【范围边界缺口与 V1 离线模拟委托】您同时询问的「{oos_str}」超出当前 V2 合成数仓支持范围，"
                "已将范围外子问题通过隔离适配层委托至 V1 离线模拟基线处理（不编造、不外发）；"
                "以上仅发布已核实且在当前角色权限范围内的销售数据。"
                + (f" V1 离线回执：{v1_answer}" if v1_answer else "")
            )
            gaps.append(
                f"「{oos_str}」不在合成数仓与 V2 首版支持范围内，已委托 V1 离线模拟处理并仅返回可核实的销售部分。"
            )
            gaps.append(
                "当前运行在离线隔离模式，范围外子问题的 V1 委托结果由本地离线模拟基线生成，未查询真实业务系统。"
            )
            needed.append(f"针对「{oos_str}」的对应业务系统数据源或获授权正式环境的 V1 专项能力。")

        if parsed.missing_enterprise_topics:
            status = "partial"
            topics_str = "、".join(parsed.missing_enterprise_topics)
            facts.append(
                f"【缺口披露】您同时询问的「{topics_str}」不在当前合成数仓字段范围内，缺少可核实依据，已留空不编造。"
            )
            gaps.append(f"合成数仓缺少「{topics_str}」字段，仅提供已有依据的销售/价量分析部分。")
            needed.append(f"经核实的企业内部资料（对应「{topics_str}」）。")

        follow_up = self._choose_single_followup(role, scenario, parsed, status)
        return TerminalResponse(
            status=status,
            answer="\n".join(facts),
            scope=_build_scope(role, scenario, parsed),
            gaps=_dedup(gaps),
            hypotheses=_dedup(hypotheses),
            needed=_dedup(needed),
            advice=_dedup(advice),
            follow_up=follow_up,
            evidence=evidence,
            rows=rows,
        ).to_dict()

    @staticmethod
    def _choose_single_followup(role: str, scenario: str, parsed: ParsedTurn, status: str) -> str:
        if status == "partial":
            return "是否先按当前可核实口径查看已有数据细节，或待补齐缺失字段后复算？"
        if parsed.intent in ("why_drop", "price_volume"):
            if role == "analyst":
                return "是否需要结合本地行业公开资料，对照分析各品类的价格与销量变动假设？"
            if role == "ops":
                return "是否需要结合本地家居行业公开资料，对照检验家居(H)的量价变动假设？"
            return "是否需要结合本地电商大盘公开资料，对照检视整体价格与销量变动的行业背景？"
        if parsed.intent == "sales":
            return "是否需要进一步按 2026年5月→6月 做价量拆解并列出待证假设？"
        return "是否需要补充查看电商价量口径说明或本地公开行业对比资料？"
