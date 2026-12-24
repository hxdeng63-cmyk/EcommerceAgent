# -*- coding: utf-8 -*-
"""U1-01 commerce_analysis 能力适配层（所有权：services/unified_commerce_adapter.py，新文件）。

职责（U1-01 阶段任务书）：
- 把现有 production_runner_v3 经 TaskStore/CommerceWorker 封装为
  commerce_analysis_agent 能力：submit/get/cancel/verified_result_ref；
- 不在调用方线程（含 API 事件循环）运行 Graph：重活全部在冻结 CommerceWorker
  的有界池线程内（本模块 submit 仅入队即返回）；
- 父层存 user_utterance 与 resolved_question；resolved_question 作为旧 Graph
  question_raw 传入（worker.submit(task_id, question_raw) 原通道）；
- 父子映射五类ID持久（unified_tasks.UnifiedTaskSpace.links）；子结果保留原
  task_id 与 Report（result_ref=冻结 Worker 落盘文件；report_sha256 实算）；
- 去重唯一权威=TaskStore.create_or_reuse（三步语义零改动）；复用路径不占许可、
  不提交、不执行新 SQL；同会话全状态复用，跨会话同题必然不同 task_id；
- U1-02 接缝预留：runner/planner 可注入（默认=production_runner_v3，
  经 build_v3_planner(model=...) 与 production_runner_v3(planner=...) 既有公开
  **kw 接缝；不新增未计费 Commerce 聊天代理；本阶段不实现 Supervisor/预算）。

不改冻结件；零 git/全局配置/依赖变更；旧 8772 服务不动。
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from commerce_tasks import norm_hash, now_utc as _now_str  # noqa: F401
from unified_dispatcher import GlobalExecutionDispatcher  # noqa: E402
from unified_tasks import (  # noqa: E402
    TaskNotInConversation,
    UnifiedTaskSpace,
    canonical_request_hash,
)

from agent.unified.contract import (  # noqa: E402
    AgentCapability,
    conversation_dedup_key,
    new_capability_call_id,
    new_parent_task_id,
    normalize_resolved_question,
    validate_id,
)

_DEFAULT_DISPATCHER: GlobalExecutionDispatcher | None = None
_DEFAULT_LOCK = threading.Lock()


def default_dispatcher(**kw) -> GlobalExecutionDispatcher:
    """进程级默认调度器（容量固定=GLOBAL_GRAPH_CAPACITY）。"""
    global _DEFAULT_DISPATCHER
    with _DEFAULT_LOCK:
        if _DEFAULT_DISPATCHER is None:
            _DEFAULT_DISPATCHER = GlobalExecutionDispatcher(**kw)
        return _DEFAULT_DISPATCHER


class CommerceAnalysisCapability:
    """commerce_analysis_agent 能力：submit/get/cancel/verified_result_ref。"""

    CAPABILITY = AgentCapability.COMMERCE_ANALYSIS

    def __init__(self, conversations_root: str | Path = "output/unified/conversations",
                 *, dispatcher: GlobalExecutionDispatcher | None = None,
                 runner=None, planner_factory=None, recover_on_open: bool = True,
                 require_turn_budget: bool = False,
                 turn_budget_provider: object = None,
                 model_override: str | None = None):
        self.root = Path(conversations_root)
        self.dispatcher = dispatcher or default_dispatcher()
        self.runner = runner            # None → 真实 production_runner_v3（懒加载）
        self.planner_factory = planner_factory  # 显式 planner 覆盖（优先级最高）
        # turn10（用户授权）：可选模型名透传（默认 None=既有默认行为 100% 不变）；
        # 仅经 BoundedChargedCommerceModel(model_override=…) 作用于 commerce Planner
        # 单次传输；不改 .env/冻结源/全局配置。
        self.model_override = model_override
        # B1 rev2：预算/截止绑定到实际提交的 execution owner（task 维度、首个提交者
        # 即 owner、不可变——同会话复用 alias/并行调用/后续 turn 均不改写已执行
        # task 的归属）。
        self._owner_bindings: dict[str, dict] = {}
        self._binding_lock = threading.Lock()
        # require_turn_budget=True（Supervisor 装配路径）：缺预算 fail-closed 于
        # 入队前（零 HTTP 零排程）；False（U1-01 旧独立入口显式兼容边界）：无绑定时
        # 落回冻结默认 planner——旧入口行为保留并在报告中明示，不冒充已修。
        self.require_turn_budget = require_turn_budget
        # turn_budget_provider 自 rev2 起弃用（全局闭包会跨 turn/线程误记账——
        # C8 probe_b 实证）；参数仅保留签名兼容，值被忽略。
        self.turn_budget_provider = None
        self._spaces: dict[str, UnifiedTaskSpace] = {}
        self._lock = threading.Lock()
        self.recover_on_open = recover_on_open

    # ---- 空间（每会话惰性创建；构造期固定路径+重启恢复） ----
    def space(self, conversation_id: str) -> UnifiedTaskSpace:
        with self._lock:
            sp = self._spaces.get(conversation_id)
            if sp is None:
                sp = UnifiedTaskSpace(self.root, conversation_id,
                                       recover=self.recover_on_open)
                sp.runner = self._effective_runner  # dispatcher 包装层按此调用
                self._spaces[conversation_id] = sp
            return sp

    # ---- U1-07（用户方案 A 授权，MT-01）：metrics_monthly 枚举别名确定性别名映射 ----
    _METRIC_ENUM_ALIAS_FIX = {
        "revenue": "revenue_month", "orders": "orders_month", "aov": "aov_month"}

    def _effective_runner(self, question_raw: str, task_id: str, **kw):
        """真实桥接：production_runner_v3(planner=...) 公开接缝。
        B1 rev2：planner 预算取自该 task 的 execution owner 绑定（首个提交者、
        不可变）——真实 Planner 每笔 HTTP 前（BoundedChargedCommerceModel 内部）
        原子预扣 owner 的 TurnBudget；缺绑定且 require=True → fail-closed（零 HTTP）；
        require=False 且无绑定 → U1-01 旧独立入口显式兼容边界（冻结默认 planner，
        无界，报告中明示不冒充已修）。
        U1-07（用户方案 A 授权，MT-01）：若首次执行 decision 为 GATE_REJECTED 且
        错误含 SCHEMA_CONFORMANCE.*metrics_monthly.*not in enum，用确定性别名映射
        （revenue→revenue_month、orders→orders_month、aov→aov_month）改写后同
        task_id 重试最多 1 次（不新增任务行；repair 元数据随返回如实透出）。"""
        def _run(planner_obj):
            if self.runner is not None:
                return self.runner(question_raw, task_id, **kw)        # 旧自定义 runner 分支保持（兼容）
            # MC-07E：统一入口 runner——预分类一次、只规划一次（planner_obj 含 metric+legacy 双路），
            # 经旧 run_commerce_graph 公开入口；legacy 面仍为 production_runner_v3。
            from commerce_analysis_entry import entry_runner
            # MC-07E/revision2 B2：执行 DW 必须等于 owner snapshot 的 DW；否则在模型/SQL 连接前拒。
            # metric 链（已签 readonly 工厂）固定 DW 514（f92 计划）；legacy 链固定旧 DW b1bc。
            # 不能按意图悄悄切换、不能只改响应 bundle 标签；legacy 会话仍走原批准 legacy8 路径。
            from commerce_bundle_runtime import TURN_SNAPSHOT as _TS, BundleNotReady as _BNR
            from commerce_analysis_entry import classify as _classify
            from commerce_metric_entry import PLAN_SHA256 as _PLAN_SHA, readonly_factory as _rof
            snap = _binding_snapshot()
            owner_ns = getattr(snap, "namespace", None)
            # M6-B5（候选）：追问上下文仅来自该 task 的 owner 绑定（specialists 从上一轮已验证分析报告经 load_report 核 SHA 构造）
            analysis_ctx = _analysis_context()
            kind = _classify(question_raw, owner_namespace=owner_ns, context=analysis_ctx)   # F-B2：别名仅对 kb514 owner；legacy owner 原句保持原链
            if snap is not None:
                owner_dv = str((snap.pin.get("dw") or {}).get("data_version") or "")
                if kind in ("metric", "analysis"):
                    # analysis 工具经已签 commerce_metric_entry.readonly_factory（f92 计划）执行 → 同 metric 链：DW 必须等于 owner 514
                    want_dv = _metric_dw_version()
                    if owner_dv != want_dv:
                        raise _BNR("DW_OWNER_MISMATCH", f"{kind} 链执行 DW {want_dv[:12]}… != owner snapshot DW {owner_dv[:12]}…（legacy pin 下不得静默执行 514；需显式 kb514 pin）")
                else:
                    legacy_dv = _legacy_dw_version()
                    if owner_dv != legacy_dv:
                        raise _BNR("DW_OWNER_MISMATCH", f"legacy 链执行 DW {legacy_dv[:12]}… != owner snapshot DW {owner_dv[:12]}…")
            tok = _TS.set(snap) if snap is not None else None
            try:
                if kind == "analysis":
                    planner_obj = _ensure_analysis_planner(planner_obj, analysis_ctx)
                return entry_runner(question_raw, task_id, entry_planner_factory=lambda kind: planner_obj, owner_namespace=owner_ns, context=analysis_ctx, **kw)
            finally:
                if tok is not None:
                    _TS.reset(tok)

        def _binding_snapshot():
            with self._binding_lock:
                binding = self._owner_bindings.get(task_id)
            return (binding or {}).get("bundle_snapshot")

        def _analysis_context():
            with self._binding_lock:
                binding = self._owner_bindings.get(task_id)
            return (binding or {}).get("analysis_context")

        def _ensure_analysis_planner(planner_obj, analysis_ctx):
            """M6-B5（候选）：planner_factory 测试注入路径下 entry planner 可能不含 analysis 面 → 以同一 owner 模型对象包装
            AnalysisPlannerRouter（model 缺失 → ValueError fail-closed；已是 analysis planner 则原样）。"""
            try:
                from analysis_surface_entry import AnalysisPlannerRouter
            except Exception:  # noqa: BLE001 — 入口模块不可用：交给 entry_runner 原样失败
                return planner_obj
            if isinstance(planner_obj, AnalysisPlannerRouter):
                return planner_obj
            model = getattr(planner_obj, "model", None)
            if model is None:
                inner = getattr(planner_obj, "legacy_planner", None)
                model = getattr(inner, "model", None)
            if model is None:
                raise ValueError("MODEL_REQUIRED: analysis planner 必须消费 entry planner 的同一 owner 模型对象")
            return AnalysisPlannerRouter(model=model, inner=planner_obj, context=analysis_ctx)

        def _metric_dw_version() -> str:
            # 已签 f92 计划的候选 DW（registry20 固定受信常量 ROOT_ADOPTED.parent_514；不重新推导）
            from services.commerce_metric_expansion import registry20 as _R20
            return str(_R20.ROOT_ADOPTED["parent_514"]["data_version"])

        def _legacy_dw_version() -> str:
            from commerce_bundle_runtime import legacy_pin_from_disk
            return str(legacy_pin_from_disk()["dw"]["data_version"])

        def _build_planner():
            if self.planner_factory is not None:
                return _with_set_capability_note(self.planner_factory())   # 测试注入实际协议保持
            with self._binding_lock:
                binding = self._owner_bindings.get(task_id)
            if binding is not None and binding.get("budget") is not None:
                from commerce_planner_policy_v3 import build_v3_planner
                from agent.unified.model import BoundedChargedCommerceModel
                from commerce_metric_entry import build_entry_planner
                # MC-07E：同一 execution-owner 模型（budget/child_task_id/deadline/model_override）注入
                # entry planner（metric→MetricPlannerRouter(model, legacy_planner=<同一模型 v3>)；legacy→v3）；
                # 不新建无界 model；planner_factory 测试注入保持
                owner_model = BoundedChargedCommerceModel(
                    budget=binding["budget"], child_task_id=task_id,
                    deadline=binding.get("deadline"),
                    model_override=self.model_override)
                # M6-B5：同一 planner 对象按预分类服务 metric/legacy；analysis 预分类命中时在 _run 内以同一 owner 模型包装 AnalysisPlannerRouter
                return _with_set_capability_note(build_entry_planner(
                    kind="metric", model=owner_model, model_override=self.model_override,
                    bundle_snapshot=binding.get("bundle_snapshot")))   # N4：planner hints 同 owner bundle
            if self.require_turn_budget:
                raise ValueError(
                    f"budget binding missing for task {task_id} "
                    "(require_turn_budget=True; fail-closed before any HTTP)")
            return None   # U1-01 旧独立入口兼容边界（冻结默认 planner）

        planner = _build_planner()
        res = _run(planner)
        # ---- 枚举别名有界 repair（≤1 次；同 task_id；不新增任务行） ----
        try:
            pe = ((res or {}).get("decision") or {}).get("planner_error") or {}
            det = f"{pe.get('code', '')}: {pe.get('detail_masked', '')}"
            if pe.get("code") == "GATE_REJECTED" and "metrics_monthly" in det \
                    and "not in enum" in det:
                fixed = _build_planner()
                if fixed is not None:
                    # MC-07E：entry planner 为 MetricPlannerRouter（无 _assemble）时，别名修复仅针对其内含的
                    # 旧 planner（GATE_REJECTED 只来自旧链），委托到 legacy_planner._assemble，不改编排
                    _assemble_target = fixed if hasattr(fixed, "_assemble") else getattr(fixed, "legacy_planner", None)
                    if _assemble_target is None or not hasattr(_assemble_target, "_assemble"):
                        raise AttributeError("entry planner without legacy _assemble")
                    orig_assemble = _assemble_target._assemble

                    def _assemble_alias_fixed(draft, question, _orig=orig_assemble,
                                               _pl=_assemble_target):
                        plan = _orig(draft, question)
                        mm = ((plan.get("params") or {})
                               .get("metrics_monthly"))
                        if isinstance(mm, list):
                            mapped = [self._METRIC_ENUM_ALIAS_FIX.get(x, x) for x in mm]
                            if mapped != mm:
                                plan["params"]["metrics_monthly"] = mapped
                                _pl._alias_repair_meta = {"from": list(mm),
                                                           "to": mapped}
                        return plan

                    _assemble_target._assemble = _assemble_alias_fixed
                    res2 = _run(fixed)
                    if isinstance(res2, dict):
                        res2["enum_alias_repair"] = {
                            "applied": True,
                            "first_error_masked": det[:200],
                            "alias_map": dict(self._METRIC_ENUM_ALIAS_FIX),
                            "plan_rewritten": bool(
                                getattr(fixed, "_alias_repair_meta", None))}
                    return res2
        except (AttributeError, TypeError, KeyError):
            pass   # 返回面形态不符预期时如实使用首次结果（不掩盖）
        return res

    # ---- submit（幂等；created 才占许可入队；复用路径零执行；owner 绑定不可变） ----
    @staticmethod
    def _current_turn_snapshot():
        """MC-07E/revision2 B2：取当前 turn 的不可变 bundle snapshot（contextvar；submit 在 ask 的 turn 线程内调用）。"""
        try:
            from commerce_bundle_runtime import TURN_SNAPSHOT
            return TURN_SNAPSHOT.get(None)
        except Exception:  # noqa: BLE001 — 无 bundle 运行面（旧独立入口）→ None
            return None

    def submit(self, *, conversation_id: str, turn_id: str, user_utterance: str,
               resolved_question: str, client_request_id: str | None = None,
               body_extra: dict | None = None, parent_task_id: str | None = None,
               capability_call_id: str | None = None,
               turn_budget=None, turn_deadline=None, analysis_context: dict | None = None):
        validate_id("turn_id", turn_id)
        rq = normalize_resolved_question(resolved_question)
        if not rq:
            raise ValueError("resolved_question empty")
        parent = validate_id("parent_task_id", parent_task_id or new_parent_task_id())
        cap_id = validate_id("capability_call_id",
                              capability_call_id or new_capability_call_id())
        space = self.space(conversation_id)
        body_hash = canonical_request_hash(rq, body_extra)
        dedup_key = conversation_dedup_key(space.tasks_db, rq)
        # 去重唯一权威：冻结 TaskStore.create_or_reuse（crid别名→旧列→规范化问句三步）
        res = space.tasks.create_or_reuse(rq, body_hash=body_hash,
                                           client_request_id=client_request_id)
        child = res["row"]["task_id"]
        outcome = res["outcome"]
        # B1：execution owner 绑定——首个提交者即 owner，不可变（NF5/NF1；
        # 复用 alias 不改写归属；并行/后续 turn 均不偷账）
        with self._binding_lock:
            if child not in self._owner_bindings:
                self._owner_bindings[child] = {
                    "budget": turn_budget, "deadline": turn_deadline,
                    "owner_call_id": cap_id, "owner_turn_id": turn_id,
                    "conversation_id": conversation_id, "outcome_first": outcome,
                    # MC-07E/revision2 B2：本 turn 的不可变 bundle snapshot 随 owner 绑定（dispatcher worker 线程
                    # 不继承 contextvars；显式绑定到 task owner，不用全局当前 pin）；在途 owner 不受后续 switch 影响
                    "bundle_snapshot": self._current_turn_snapshot(),
                    # M6-B5（候选）：分析追问上下文（仅上一轮已验证 analysis_surface_v1 报告的 tool/params/as_of，
                    # 由 specialists 经 load_report 核 SHA 构造；首提交者绑定、不可变；非追问为 None）
                    "analysis_context": dict(analysis_context) if isinstance(analysis_context, dict) and analysis_context else None}
        space.register_capability_call(
            turn_id=turn_id, parent_task_id=parent, capability_call_id=cap_id,
            capability=self.CAPABILITY, user_utterance=user_utterance or "",
            resolved_question=rq, body_hash=body_hash, dedup_key=dedup_key,
            child_task_id=child, store_outcome=outcome)
        if outcome == "created":
            if self.require_turn_budget and \
                    self._owner_bindings[child]["budget"] is None:
                # fail-closed 于入队前：行 queued → interrupted（显式落定），零 HTTP 零排程
                import hashlib as _h
                space.atomic.mark_interrupted(
                    child,
                    {"contract": "commerce_m5/task_event@1",
                      "event_id": "ce_" + _h.sha256(
                          f"{child}:task_interrupted:budget_missing".encode()).hexdigest()[:16],
                      "task_id": child, "ts_utc": _now_str(), "node": "lifecycle",
                      "type": "task_interrupted"},
                    note_masked="budget binding required but missing (fail-closed)")
                raise ValueError(
                    "turn budget binding required (require_turn_budget=True) but missing")
            self.dispatcher.enqueue(space, child, rq)
        # 复用（client_request_id_replay/dedup_existing）：不占许可、不 worker.submit、
        # 不执行新 SQL；owner 绑定保持原值（alias 经返回的 outcome/call_id 追溯）。
        return {"task_id": child, "outcome": outcome,
                "conversation_id": conversation_id, "turn_id": turn_id,
                "parent_task_id": parent, "capability_call_id": cap_id,
                "capability": self.CAPABILITY,
                "state": res["row"]["state"], "question_norm_hash": norm_hash(rq),
                "dedup_key": dedup_key,
                "budget_owner_bound": self._owner_bindings[child]["budget"] is not None,
                "owner_turn_id": self._owner_bindings[child]["owner_turn_id"],
                "owner_call_id": self._owner_bindings[child]["owner_call_id"]}

    # ---- get / cancel / verified_result_ref（全部先过会话归属守卫） ----
    def get(self, conversation_id: str, task_id: str) -> dict:
        space = self.space(conversation_id)
        call, row = space.require_owned(task_id)
        return {"task_id": task_id, "conversation_id": conversation_id,
                "state": row["state"], "chain": row["chain"],
                "question_raw": row["question_raw"],
                "user_utterance": call["user_utterance"],
                "resolved_question": call["resolved_question"],
                "parent_task_id": call["parent_task_id"], "turn_id": call["turn_id"],
                "capability_call_id": call["capability_call_id"],
                "result_ref": row["result_ref"], "error_code": row["error_code"],
                "cancel_requested": bool(row["cancel_requested"]),
                "created_at_utc": row["created_at_utc"],
                "updated_at_utc": row["updated_at_utc"]}

    def verified_result_ref(self, conversation_id: str, task_id: str) -> dict:
        return self.space(conversation_id).verified_result_ref(task_id)

    def cancel(self, conversation_id: str, task_id: str) -> dict:
        return self.dispatcher.cancel(self.space(conversation_id), task_id)

    def wait_settled(self, conversation_id: str, task_id: str, *,
                      timeout_s: float = 120.0, poll_s: float = 0.05) -> str:
        space = self.space(conversation_id)
        space.require_owned(task_id)
        return self.dispatcher.wait_settled(space, task_id,
                                             timeout_s=timeout_s, poll_s=poll_s)

    def may_admit_next_reply(self, conversation_id: str, task_id: str) -> bool:
        space = self.space(conversation_id)
        space.require_owned(task_id)
        return self.dispatcher.may_admit_next_reply(space, task_id)

    def shutdown(self) -> None:
        with self._lock:
            self._spaces.clear()


# ---------------------------------------------------------------------------
# U3-02（MT-04）：有界 Planner 的集合能力说明（经既有 planner=/capability_context
# 公开接缝；原 Planner/prompt v3/schema/SQL 零改动）
# ---------------------------------------------------------------------------
SET_CAPABILITY_NOTE = (
    "【品类集合能力（U3-02，后端事实；仅更正一处误解，不扩大能力边界）】对既有"
    " M16 订单差评率/物流 cohort 统计，categories 是集合语义：用户要求多个品类"
    "『一起算/合并/并集/加上』时，ready 计划把全部品类代码（1–8 个，去重）写入"
    "同一个计划的 categories；后端在 delivered_valid 订单上按订单去重统计并集"
    "（一个订单属于多个品类只计一次），M16 分子=差评订单、分母=有评分订单。"
    "『多品类必须分列/不支持多品类』不是有效拒绝理由。除此之外的原有规则全部"
    "不变：不支持的指标（如利润、ROI）、不支持的筛选条件或比较轴、品类不合法、"
    "超过 8 个等，仍按原规则如实 clarify 或 unsupported，不得改为 ready。")

SET_CAPABILITY_NOTE_ID = "u3_02_category_set_capability_v2_narrowed"


def _with_set_capability_note(planner):
    """给有界 Planner 的能力上下文追加准确的集合能力描述（不改其 prompt 文件、
    schema、模型、预算或重试；模型调用次数与修复机制不变）。planner=None
    （U1-01 旧入口兼容边界）或无 capability_context 时原样返回。"""
    if planner is None or not callable(getattr(planner, "capability_context", None)):
        return planner
    if getattr(planner, "_u3_02_set_note_installed", False):
        return planner
    orig = planner.capability_context

    def capability_context_with_set(kb_block: str, _orig=orig):
        return _orig(kb_block) + "\n" + SET_CAPABILITY_NOTE

    planner.capability_context = capability_context_with_set
    planner._u3_02_set_note_installed = True
    planner._u3_02_set_note_id = SET_CAPABILITY_NOTE_ID
    return planner


__all__ = ["CommerceAnalysisCapability", "TaskNotInConversation", "default_dispatcher",
           "UnifiedTaskSpace", "canonical_request_hash"]
