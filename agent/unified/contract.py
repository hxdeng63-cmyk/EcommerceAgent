# -*- coding: utf-8 -*-
"""U1-00 统一层核心契约（所有权：agent/unified/contract.py，A 新增；阶段：U1-00）。

冻结内容（方案 §3.2/§3.3/§3.4 + U1_plan_review_adoption R2-N1/N2/N3/N4/N5）：
- 五类 ID 与格式校验：conversation_id / turn_id / parent_task_id / child_task_id /
  capability_call_id；
- 六契约实体：Conversation / Turn / CapabilityCall / FactRef / Response / Event；
- 状态机：TaskState（与 services/commerce_tasks.py 同值，探针机械一致性核验）、
  TurnState、CapabilityCallState；终态不可倒退；
- conversation namespace：每会话固定独占 tasks+events 两库（同 _system 目录，
  AtomicStore 成对绑定）；namespace 由构造期 SQLite 路径确定，会话生命周期内不变；
- 去重作用域：(conversation_namespace, normalize(resolved_question))；仅同会话内去重，
  不按 turn 换 namespace/nonce；
- 条件覆盖规则：显式条件覆盖继承、冲突→澄清、不支持条件不得静默丢弃；
- 预算/超时：每 turn 专业分派 Commerce<=2、knowledge<=1、research<=1；框架工具调用
  总<=12；实际 chat 请求总<=12（Supervisor<=4、knowledge<=2、research<=2、每 Commerce
  子任务<=2）；connect<=5s、read<=30s、回合 180s 截止；实际 Graph 执行全局并发<=2；
  TurnBudget 为每 turn 单一共享、进程内注册、跨线程安全，所有 HTTP 发起前预扣；
- 许可观测规则（R2-N3）：runner 真实退出 且 TaskStore 持久终态 才释放；仅见 cancelled
  不释放；未启动的提交异常走独立安全释放；
- 错误码区分（R2-N4）：真实 MODEL_UNAVAILABLE ≠ 预算阻止 BUDGET_EXHAUSTED；
  达到 2 次配额的真实失败保留原因，不得重标成功。

rev2 修订（2026-12-06，第2执行回合；rev1 字节已由 root 封存于
docs/implementation/runtime/u1_source_revisions/U1-00/technical_pre_review_turn1/）：
- U1-00-PRE-B1：TurnBudget 强制角色分桶（supervisor4/knowledge2/research2/commerce 每子
  任务2，分桶键=commerce_analysis:<真实child_task_id>）+全turn总额12，同锁原子先检查后
  扣账，拒绝零副作用；未知role/缺child_id显式拒绝；每turn最多2个Commerce子任务；
  本类为预算唯一权威实现，U1-02 必须复用、禁止平行第二套；
- ROOT-U1-00-CLARIFY-PERMIT：区分逻辑终态与执行收口——TaskState.EXECUTION_SETTLED=
  四终态∪awaiting_clarification；PermitReleaseRule 依执行收口释放；TurnFifoRule 澄清
  挂起不持执行锁、下一条用户补充可进入；单一权威观测点=持久行状态∧runner收口信号。

本文件为契约与纯函数；不 import 旧5dirty/main_agent、不做全局副作用、无网络/模型调用。
"""
from __future__ import annotations

import hashlib
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

CONTRACT_ID = "commerce_u1/contract@1"

# ---------------------------------------------------------------------------
# 五类 ID
# ---------------------------------------------------------------------------
HEX32 = r"[0-9a-f]{32}"
HEX16 = r"[0-9a-f]{16}"
ID_PATTERNS = {
    "conversation_id": re.compile(r"^conv_" + HEX32 + r"$"),
    "turn_id": re.compile(r"^turn_" + HEX32 + r"$"),
    "parent_task_id": re.compile(r"^ut_" + HEX16 + r"$"),
    "child_task_id": re.compile(r"^ct_" + HEX16 + r"$"),  # 与 commerce_tasks.new_task_id 同构
    "capability_call_id": re.compile(r"^cap_" + HEX32 + r"$"),
}


class IdFormatError(ValueError):
    """ID 格式非法（构造期拒绝；不产生任何持久化副作用）。"""


def _gen(prefix: str, n: int) -> str:
    return prefix + uuid.uuid4().hex[:n]


def new_conversation_id() -> str:
    return _gen("conv_", 32)


def new_turn_id() -> str:
    return _gen("turn_", 32)


def new_parent_task_id() -> str:
    return _gen("ut_", 16)


def new_capability_call_id() -> str:
    return _gen("cap_", 32)


def validate_id(kind: str, value: str) -> str:
    pat = ID_PATTERNS.get(kind)
    if pat is None or not isinstance(value, str) or not pat.match(value):
        raise IdFormatError(f"invalid {kind}: {str(value)[:40]!r}")
    return value


def validate_conversation_id(value: str) -> str:
    """会话 ID 校验（同时是路径安全锚：格式固定，杜绝 ../ 与绝对路径注入）。"""
    return validate_id("conversation_id", value)


# ---------------------------------------------------------------------------
# 能力与状态机
# ---------------------------------------------------------------------------
class AgentCapability:
    COMMERCE_ANALYSIS = "commerce_analysis"
    BUSINESS_KNOWLEDGE = "business_knowledge"
    WEB_RESEARCH = "web_research"
    ALL = (COMMERCE_ANALYSIS, BUSINESS_KNOWLEDGE, WEB_RESEARCH)


# 与 services/commerce_tasks.py 保持同值（探针 P6 机械一致性核验；此处不运行期 import）
class TaskState:
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    AWAITING_CLARIFICATION = "awaiting_clarification"
    INTERRUPTED = "interrupted"
    TERMINAL = (SUCCEEDED, FAILED, CANCELLED, INTERRUPTED)
    # 执行收口集合（rev2，ROOT-U1-00-CLARIFY-PERMIT）：四逻辑终态 ∪ awaiting_clarification。
    # awaiting_clarification 不是逻辑终态（旧状态机不变：仍可 cancelled/interrupted），
    # 但 runner 真实退出后执行已收口，执行许可必须释放（否则全局容量 2 泄漏）。
    EXECUTION_SETTLED = (SUCCEEDED, FAILED, CANCELLED, INTERRUPTED, AWAITING_CLARIFICATION)
    # 目标状态 → 允许源状态（与 commerce_tasks._TRANSITIONS 同源）
    TRANSITIONS = {
        "running": ("queued",),
        "succeeded": ("running",),
        "failed": ("running",),
        "cancelled": ("queued", "running", "awaiting_clarification"),
        "awaiting_clarification": ("running",),
        "interrupted": ("queued", "running"),
    }


class TurnState:
    OPEN = "open"
    RESOLVED = "resolved"
    CLARIFICATION_PENDING = "clarification_pending"
    DEADLINE_CUTOFF = "deadline_cutoff"
    FAILED = "failed"
    TERMINAL = (RESOLVED, DEADLINE_CUTOFF, FAILED)
    TRANSITIONS = {
        RESOLVED: (OPEN, CLARIFICATION_PENDING),
        CLARIFICATION_PENDING: (OPEN,),
        DEADLINE_CUTOFF: (OPEN, CLARIFICATION_PENDING),
        FAILED: (OPEN, CLARIFICATION_PENDING),
    }


class CapabilityCallState:
    PENDING = "pending"
    SUBMITTED = "submitted"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REJECTED_BUDGET = "rejected_budget"
    REJECTED_POLICY = "rejected_policy"
    MODEL_UNAVAILABLE = "model_unavailable"
    DEADLINE_EXCEEDED = "deadline_exceeded"
    TERMINAL = (SUCCEEDED, FAILED, CANCELLED, REJECTED_BUDGET, REJECTED_POLICY,
                 MODEL_UNAVAILABLE, DEADLINE_EXCEEDED)
    TRANSITIONS = {
        SUBMITTED: (PENDING,),
        RUNNING: (SUBMITTED,),
        SUCCEEDED: (RUNNING,),
        FAILED: (RUNNING,),
        CANCELLED: (PENDING, SUBMITTED, RUNNING),
        REJECTED_BUDGET: (PENDING,),
        REJECTED_POLICY: (PENDING,),
        MODEL_UNAVAILABLE: (SUBMITTED, RUNNING),
        DEADLINE_EXCEEDED: (SUBMITTED, RUNNING),
    }


def validate_transition(state_class, current: str, target: str) -> bool:
    """状态迁移合法性（终态不可为源、未登记目标非法）。"""
    allowed = state_class.TRANSITIONS.get(target)
    return bool(allowed) and current in allowed


# ---------------------------------------------------------------------------
# Conversation namespace（R2-N1）
# ---------------------------------------------------------------------------
CONVERSATIONS_ROOT = "output/unified/conversations"
SYSTEM_DIR = "_system"
TASKS_DB_NAME = "commerce_tasks.sqlite"
EVENTS_DB_NAME = "commerce_events.sqlite"


def conversation_system_dir(conversations_root: str | Path, conversation_id: str) -> Path:
    validate_conversation_id(conversation_id)
    return Path(conversations_root) / conversation_id / SYSTEM_DIR


def conversation_tasks_db_path(conversations_root: str | Path, conversation_id: str) -> Path:
    """会话独占任务库路径（namespace 由构造期路径确定；会话生命周期+重启不变）。"""
    return conversation_system_dir(conversations_root, conversation_id) / TASKS_DB_NAME


def conversation_events_db_path(conversations_root: str | Path, conversation_id: str) -> Path:
    """会话独占事件库路径（与任务库同 _system 目录；AtomicStore 成对绑定）。"""
    return conversation_system_dir(conversations_root, conversation_id) / EVENTS_DB_NAME


# 去重作用域：仅同会话内 (namespace, normalize(resolved_question))
def normalize_resolved_question(q: str | None) -> str:
    return (q or "").strip()


def conversation_dedup_key(namespace_db_path: str | Path, resolved_question: str | None) -> str:
    return hashlib.sha256(
        (f"{Path(namespace_db_path).as_posix()}\x00"
         f"{normalize_resolved_question(resolved_question)}").encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 条件覆盖规则（scope 覆盖）
# ---------------------------------------------------------------------------
class FilterPolicy:
    EXPLICIT_OVERRIDES_INHERITED = True
    CONFLICT_REQUIRES_CLARIFICATION = True
    UNSUPPORTED_MUST_NOT_BE_SILENTLY_DROPPED = True
    OVERRIDE_KEYS = ("months", "states", "categories", "window", "metric")  # 显式覆盖继承的键


@dataclass(frozen=True)
class FilterSource:
    filters: dict
    source: str  # "user_explicit" | "inherited"
    source_turn_id: Optional[str] = None


@dataclass(frozen=True)
class FilterResolution:
    explicit_filters: dict
    inherited_filters: dict
    inherited_from_turn: Optional[str]
    conflicts: tuple
    dropped_unsupported: tuple
    requires_clarification: bool
    clarify_codes: tuple

    def as_dict(self) -> dict:
        return {
            "explicit_filters": self.explicit_filters,
            "inherited_filters": self.inherited_filters,
            "inherited_from_turn": self.inherited_from_turn,
            "conflicts": list(self.conflicts),
            "dropped_unsupported": list(self.dropped_unsupported),
            "requires_clarification": self.requires_clarification,
            "clarify_codes": list(self.clarify_codes),
        }


def resolve_filters(explicit: dict, inherited: dict,
                    inherited_from_turn: str | None,
                    supported_keys: tuple = FilterPolicy.OVERRIDE_KEYS) -> FilterResolution:
    """scope 覆盖规则纯函数：
    - 显式键覆盖同名继承键（OVERRIDE_KEYS 内逐键替换，显式胜出并留痕）；
    - 显式与继承同键不同值且键不在 OVERRIDE_KEYS → 冲突 → 澄清；
    - 显式键不在 supported_keys → 记录 dropped_unsupported（不得静默丢弃后报成功），
      requires_clarification=True（UNSUPPORTED 条件须显式说明）。
    """
    conflicts: list[str] = []
    dropped: list[str] = []
    codes: list[str] = []
    merged_inherited = dict(inherited or {})
    for k, v in (explicit or {}).items():
        if k not in supported_keys:
            dropped.append(k)
            codes.append("UNSUPPORTED_CONDITION")
            continue
        if k in merged_inherited and merged_inherited[k] != v:
            # OVERRIDE_KEYS 内：显式覆盖继承（用户明示优先），继承值留档不参与执行
            if k in FilterPolicy.OVERRIDE_KEYS:
                merged_inherited[k] = f"<overridden_by_explicit:{merged_inherited[k]!r}>"
            else:
                conflicts.append(k)
                codes.append("AMBIGUOUS_CONDITION")
    requires_clarification = bool(conflicts) or bool(dropped)
    return FilterResolution(
        explicit_filters=dict(explicit or {}),
        inherited_filters=merged_inherited,
        inherited_from_turn=inherited_from_turn,
        conflicts=tuple(conflicts),
        dropped_unsupported=tuple(dropped),
        requires_clarification=requires_clarification,
        clarify_codes=tuple(codes),
    )


# ---------------------------------------------------------------------------
# 六契约实体
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Conversation:
    conversation_id: str
    created_at_utc: str
    tasks_db_path: str          # namespace 锚（构造期确定，不变）
    events_db_path: str
    status: str = "active"      # active | archived

    def __post_init__(self) -> None:
        validate_conversation_id(self.conversation_id)
        if Path(self.tasks_db_path).parent.name != SYSTEM_DIR \
                or Path(self.events_db_path).parent.name != SYSTEM_DIR:
            raise ValueError("conversation store 必须位于 _system 目录且成对绑定")
        if Path(self.tasks_db_path).name != TASKS_DB_NAME \
                or Path(self.events_db_path).name != EVENTS_DB_NAME:
            raise ValueError("store 文件名固定（commerce_tasks.sqlite / commerce_events.sqlite）")


@dataclass(frozen=True)
class Turn:
    turn_id: str
    conversation_id: str
    seq: int
    user_utterance: str                 # 原话（父层保存，不传给旧 Graph）
    resolved_question: str = ""         # 补齐后作为旧 Graph question_raw
    explicit_filters: dict = field(default_factory=dict)
    inherited_filters: dict = field(default_factory=dict)
    inherited_filters_source_turn: Optional[str] = None
    pending_clarification: tuple = ()
    verified_result_refs: tuple = ()    # FactRef.as_dict 列表
    state: str = TurnState.OPEN
    deadline_s: float = 180.0  # == TURN_DEADLINE_S（定义于本文件后段；探针机械核验相等）

    def __post_init__(self) -> None:
        validate_id("turn_id", self.turn_id)
        validate_conversation_id(self.conversation_id)
        if self.state not in (TurnState.OPEN, TurnState.RESOLVED,
                               TurnState.CLARIFICATION_PENDING, TurnState.DEADLINE_CUTOFF,
                               TurnState.FAILED):
            raise ValueError(f"illegal turn state: {self.state}")


@dataclass(frozen=True)
class CapabilityCall:
    capability_call_id: str
    turn_id: str
    conversation_id: str
    capability: str
    parent_task_id: str
    child_task_id: Optional[str] = None
    state: str = CapabilityCallState.PENDING
    error_code: Optional[str] = None
    budget_charges: tuple = ()          # TurnBudget 台账引用（预扣记录）

    def __post_init__(self) -> None:
        validate_id("capability_call_id", self.capability_call_id)
        validate_id("turn_id", self.turn_id)
        validate_conversation_id(self.conversation_id)
        validate_id("parent_task_id", self.parent_task_id)
        if self.child_task_id is not None:
            validate_id("child_task_id", self.child_task_id)
        if self.capability not in AgentCapability.ALL:
            raise ValueError(f"unknown capability: {self.capability}")
        known = {getattr(CapabilityCallState, a) for a in dir(CapabilityCallState)
                 if a.isupper() and not a.startswith("TERMINAL")
                 and not a.startswith("TRANSITIONS")}
        if self.state not in known:
            raise ValueError(f"illegal capability call state: {self.state}")


@dataclass(frozen=True)
class FactRef:
    """数字事实引用（方案 §3.3）：值必须绑定真实 child 报告，非“答案里出现过”。"""
    metric_id: str
    filters: dict
    period: str
    unit: str
    value: str | float | int
    source_field: str
    child_task_id: str
    report_sha256: str

    def __post_init__(self) -> None:
        validate_id("child_task_id", self.child_task_id)
        if not re.match(r"^[0-9a-f]{64}$", str(self.report_sha256)):
            raise ValueError("FactRef.report_sha256 必须为 64hex（child report.json 实算）")
        if not self.metric_id or not self.period or not self.unit or not self.source_field:
            raise ValueError("FactRef 字段不完整（metric_id/period/unit/source_field 必填）")

    def as_dict(self) -> dict:
        return {"metric_id": self.metric_id, "filters": dict(self.filters),
                 "period": self.period, "unit": self.unit, "value": self.value,
                 "source_field": self.source_field, "child_task_id": self.child_task_id,
                 "report_sha256": self.report_sha256}


@dataclass(frozen=True)
class ResponseEnvelope:
    """统一回复：核心数字区（绑定已验证 child Report）与背景区分离；部分失败显式可见。"""
    turn_id: str
    conversation_id: str
    core_fact_refs: tuple = ()           # FactRef.as_dict 列表（核心数字，不改数）
    background_refs: tuple = ()          # {title,url|doc_id,version/effective_time,fetched_at}
    partial_failures: tuple = ()         # {capability, error_code, detail_masked}
    clarifications: tuple = ()
    state: str = TurnState.RESOLVED

    def __post_init__(self) -> None:
        validate_id("turn_id", self.turn_id)
        validate_conversation_id(self.conversation_id)

    @property
    def has_partial_failure(self) -> bool:
        return bool(self.partial_failures)

    def as_dict(self) -> dict:
        return {"turn_id": self.turn_id, "conversation_id": self.conversation_id,
                 "core_fact_refs": list(self.core_fact_refs),
                 "background_refs": list(self.background_refs),
                 "partial_failures": list(self.partial_failures),
                 "clarifications": list(self.clarifications), "state": self.state}


class EventType:
    """统一事件枚举：M5 task_event@1 投影事件（原样沿用）+ U1 编排事件。"""
    # M5 投影（commerce_worker.PROJECT_MAP 同名沿用）
    TASK_CREATED = "task_created"
    PLAN_OK = "plan_ok"
    PLAN_CLARIFY = "plan_clarify"
    PLAN_REJECTED = "plan_rejected"
    SQL_OK = "sql_ok"
    RETRIEVE_OK = "retrieve_ok"
    ANALYSIS_OK = "analysis_ok"
    VALIDATE_OK = "validate_ok"
    VALIDATE_FAIL = "validate_fail"
    REPORT_OK = "report_ok"
    TASK_SUCCEEDED = "task_succeeded"
    TASK_FAILED = "task_failed"
    TASK_CANCELLED = "task_cancelled"
    TASK_INTERRUPTED = "task_interrupted"
    # U1 编排层新增
    CAPABILITY_SUBMITTED = "capability_submitted"
    CAPABILITY_REJECTED_BUDGET = "capability_rejected_budget"
    CAPABILITY_REJECTED_POLICY = "capability_rejected_policy"
    CAPABILITY_MODEL_UNAVAILABLE = "capability_model_unavailable"
    TURN_DEADLINE_EXCEEDED = "turn_deadline_exceeded"
    TURN_RESOLVED = "turn_resolved"
    CLARIFICATION_REQUESTED = "clarification_requested"
    ALL = tuple(v for k, v in locals().items() if k.isupper() and k != "ALL")


@dataclass(frozen=True)
class EventEnvelope:
    contract: str
    event_id: str
    conversation_id: str
    turn_id: str
    type: str
    ts_utc: str
    task_id: Optional[str] = None
    data: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        validate_conversation_id(self.conversation_id)
        validate_id("turn_id", self.turn_id)
        if self.task_id is not None:
            validate_id("child_task_id", self.task_id)
        if self.type not in EventType.ALL:
            raise ValueError(f"unknown event type: {self.type}")


# ---------------------------------------------------------------------------
# 预算 / 超时（§3.4，全部为发起前预扣语义）
# ---------------------------------------------------------------------------
CONNECT_TIMEOUT_S = 5.0
READ_TIMEOUT_S = 30.0
TURN_DEADLINE_S = 180.0
GLOBAL_GRAPH_CAPACITY = 2
CAPABILITY_SUBMIT_BUDGET_PER_TURN = {
    AgentCapability.COMMERCE_ANALYSIS: 2,
    AgentCapability.BUSINESS_KNOWLEDGE: 1,
    AgentCapability.WEB_RESEARCH: 1,
}
TOOL_CALL_BUDGET_PER_TURN = 12
CHAT_REQUEST_BUDGET_PER_TURN = 12
CHAT_BUDGET_BY_ROLE = {
    "supervisor": 4,
    AgentCapability.BUSINESS_KNOWLEDGE: 2,
    AgentCapability.WEB_RESEARCH: 2,
    AgentCapability.COMMERCE_ANALYSIS: 2,   # 每 Commerce 子任务（分桶键含真实 child_task_id）
}
COMMERCE_CHILDREN_PER_TURN = 2              # 每 turn 最多两个已登记 Commerce 子任务


class BudgetExhausted(Exception):
    """预算阻止（发起前拒绝；与真实 MODEL_UNAVAILABLE 严格区分）。"""
    code = "BUDGET_EXHAUSTED"


class PolicyViolation(Exception):
    """策略拒绝（越权工具/GP 目标等；执行开始前拦截）。"""
    code = "POLICY_REJECTED"


@dataclass(frozen=True)
class _Charge:
    kind: str          # "chat" | "tool" | "capability_submit"
    key: str           # role / tool name / capability
    charged: int
    remaining: int
    ts_utc: str


class TurnBudget:
    """每 turn 单一共享预算对象：进程内注册、跨线程安全、HTTP 发起前预扣。

    rev2（U1-00-PRE-B1）：chat 请求强制『角色分桶上限 + 全 turn 总额』双层约束，
    同一锁内原子『先检查后扣账』；任何拒绝零副作用（余额/分桶计数/台账不变、不触发传输）。

    - charge_chat(key, child_task_id=…) 在真正发起 HTTP 前调用：
      * key 必须是 CHAT_BUDGET_BY_ROLE 已登记角色（未知 role → ValueError，不创建无限桶）；
      * commerce_analysis 必须携带真实 child_task_id（ct_+16hex；缺失/格式错 → ValueError），
        分桶键 = "commerce_analysis:<child_task_id>"——nonce/换名无法规避单子任务<=2；
      * 每 turn 最多 COMMERCE_CHILDREN_PER_TURN=2 个已登记 Commerce 子任务（首次扣账即登记）；
      * 先查分桶余量、再查全 turn 余量；任一不足 → BudgetExhausted（对应
        CapabilityCallState.REJECTED_BUDGET）；扣账失败不退（失败已计数语义）。
    - charge_* 其余语义不变；台账记录每次预扣（时间/类别/键/扣量/余量）；
    - 不数“成功响应数”；不含 SDK 隐藏重试（调用方须关闭 SDK 重试）。
    - 权威性（C 预审 B1/N6）：本类是 per-role/per-child/chat 总额预算的唯一权威实现；
      U1-02 生产接线必须复用本实现，禁止另建平行第二套预算/截止实现。
    """

    _registry: dict[str, "TurnBudget"] = {}
    _registry_lock = threading.Lock()

    def __init__(self, turn_id: str, *, chat_total: int = CHAT_REQUEST_BUDGET_PER_TURN,
                 tool_total: int = TOOL_CALL_BUDGET_PER_TURN,
                 capability_submit: dict | None = None,
                 chat_role_buckets: dict | None = None):
        validate_id("turn_id", turn_id)
        self.turn_id = turn_id
        self._lock = threading.RLock()
        self._chat_remaining = int(chat_total)
        self._tool_remaining = int(tool_total)
        self._cap_remaining = {k: int(v) for k, v in
                                (capability_submit or CAPABILITY_SUBMIT_BUDGET_PER_TURN).items()}
        self._chat_role_limits = {k: int(v) for k, v in
                                   (chat_role_buckets or CHAT_BUDGET_BY_ROLE).items()}
        self._chat_role_used: dict[str, int] = {}
        self._commerce_children: set[str] = set()
        self.ledger: list[_Charge] = []

    # ---- 进程内注册（跨线程取同一 turn 的同一对象） ----
    @classmethod
    def register(cls, budget: "TurnBudget") -> "TurnBudget":
        with cls._registry_lock:
            cls._registry[budget.turn_id] = budget
        return budget

    @classmethod
    def for_turn(cls, turn_id: str) -> "TurnBudget":
        with cls._registry_lock:
            b = cls._registry.get(turn_id)
        if b is None:
            raise KeyError(f"no TurnBudget registered for turn {turn_id}")
        return b

    @classmethod
    def release_turn(cls, turn_id: str) -> None:
        with cls._registry_lock:
            cls._registry.pop(turn_id, None)

    def _now(self) -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())

    def _record(self, kind: str, key: str, charged: int, remaining: int) -> _Charge:
        rec = _Charge(kind, key, charged, remaining, self._now())
        self.ledger.append(rec)
        return rec

    def register_commerce_child(self, child_task_id: str) -> None:
        """预登记本 turn 的 Commerce 子任务（≤COMMERCE_CHILDREN_PER_TURN；幂等）。
        未预登记的子任务可在首次 charge_chat 时自动登记（同一上限约束）。"""
        with self._lock:
            validate_id("child_task_id", child_task_id)
            if child_task_id in self._commerce_children:
                return
            if len(self._commerce_children) >= COMMERCE_CHILDREN_PER_TURN:
                raise BudgetExhausted(
                    f"commerce child limit: max={COMMERCE_CHILDREN_PER_TURN} "
                    f"registered={sorted(self._commerce_children)}")
            self._commerce_children.add(child_task_id)

    def charge_chat(self, key: str, *, child_task_id: str | None = None,
                     n: int = 1) -> int:
        """角色分桶 + 全 turn 总额双层预算：同一锁内原子检查后扣账（HTTP 发起前）。

        拒绝路径（全部零副作用）：
        - 未知 role / commerce 缺 child_task_id / child 格式非法 → ValueError；
        - 分桶超限（如第 5 次 supervisor、单子任务第 3 次）→ BudgetExhausted；
        - 第 3 个不同 Commerce 子任务 → BudgetExhausted；
        - 全 turn 余量不足 → BudgetExhausted。
        """
        with self._lock:
            if not isinstance(key, str) or key not in self._chat_role_limits:
                raise ValueError(f"unknown chat role: {str(key)[:40]!r}"
                                  "（拒绝创建未知桶；合法角色="
                                  f"{sorted(self._chat_role_limits)}）")
            limit = self._chat_role_limits[key]
            bucket = key
            if key == AgentCapability.COMMERCE_ANALYSIS:
                if child_task_id is None:
                    raise ValueError("commerce_analysis chat 必须携带真实 child_task_id"
                                      "（缺失即拒绝，不创建无限桶）")
                validate_id("child_task_id", child_task_id)
                bucket = f"commerce_analysis:{child_task_id}"
            # ① 先查分桶（拒绝不改变任何余额/计数）
            used = self._chat_role_used.get(bucket, 0)
            if used + n > limit:
                raise BudgetExhausted(
                    f"role bucket exhausted: {bucket} need={n} used={used} limit={limit}"
                    f" global_remaining={self._chat_remaining}")
            # ② 再查全 turn 总额
            if n > self._chat_remaining:
                raise BudgetExhausted(
                    f"chat budget exhausted: need={n} remaining={self._chat_remaining}")
            # ③ Commerce 子任务登记（≤2；通过全部检查后才登记，拒绝零副作用）
            if key == AgentCapability.COMMERCE_ANALYSIS \
                    and child_task_id not in self._commerce_children:
                if len(self._commerce_children) >= COMMERCE_CHILDREN_PER_TURN:
                    raise BudgetExhausted(
                        f"commerce child limit: max={COMMERCE_CHILDREN_PER_TURN} "
                        f"registered={sorted(self._commerce_children)}")
                self._commerce_children.add(child_task_id)
            # ④ 扣账（分桶 + 总额）+ 台账
            self._chat_remaining -= n
            self._chat_role_used[bucket] = used + n
            self._record("chat", bucket, n, self._chat_remaining)
            return self._chat_remaining

    def chat_bucket_state(self, key: str, *, child_task_id: str | None = None) -> dict:
        """只读分桶状态（供 U1-02 观测/证据；不做任何扣账）。"""
        with self._lock:
            if key not in self._chat_role_limits:
                raise ValueError(f"unknown chat role: {str(key)[:40]!r}")
            bucket = key
            if key == AgentCapability.COMMERCE_ANALYSIS:
                if child_task_id is None:
                    raise ValueError("commerce_analysis 需要 child_task_id")
                validate_id("child_task_id", child_task_id)
                bucket = f"commerce_analysis:{child_task_id}"
            used = self._chat_role_used.get(bucket, 0)
            return {"bucket": bucket, "used": used,
                     "limit": self._chat_role_limits[key],
                     "global_remaining": self._chat_remaining}

    def charge_tool_call(self, key: str, n: int = 1) -> int:
        with self._lock:
            if n > self._tool_remaining:
                raise BudgetExhausted(
                    f"tool budget exhausted: need={n} remaining={self._tool_remaining}")
            self._tool_remaining -= n
            self._record("tool", key, n, self._tool_remaining)
            return self._tool_remaining

    def charge_capability_submit(self, capability: str, n: int = 1) -> int:
        with self._lock:
            rem = self._cap_remaining.get(capability)
            if rem is None:
                raise ValueError(f"unknown capability: {capability}")
            if n > rem:
                raise BudgetExhausted(
                    f"capability submit budget exhausted: {capability} "
                    f"need={n} remaining={rem}")
            self._cap_remaining[capability] = rem - n
            self._record("capability_submit", capability, n, rem - n)
            return rem - n

    def snapshot(self) -> dict:
        with self._lock:
            return {"turn_id": self.turn_id,
                     "chat_remaining": self._chat_remaining,
                     "tool_remaining": self._tool_remaining,
                     "capability_remaining": dict(self._cap_remaining),
                     "chat_role_limits": dict(self._chat_role_limits),
                     "chat_role_used": dict(self._chat_role_used),
                     "commerce_children": sorted(self._commerce_children),
                     "charges": len(self.ledger)}


# ---------------------------------------------------------------------------
# 许可观测规则（R2-N3；rev2 依 ROOT-U1-00-CLARIFY-PERMIT 细化）与错误码区分（R2-N4）
# ---------------------------------------------------------------------------
class PermitReleaseRule:
    """全局并发许可（容量 GLOBAL_GRAPH_CAPACITY）释放观测契约（单一权威 predicate）。

    权威观测点 = 持久 TaskStore 行状态（从 store 实读）∧ runner 真实收口信号
    （worker future 完成/线程退出）；事件通知与限频状态核查仅作兜底，
    不得单独作为释放依据（不能仅见 cancelled 事件就释放仍在运行的许可）。

    执行收口（execution-settled，rev2）：释放 = runner 真实退出 AND
    持久状态 ∈ TaskState.EXECUTION_SETTLED = 四逻辑终态 ∪ awaiting_clarification。
    - awaiting_clarification 不是逻辑终态（旧 TaskStore/Worker/状态机零改动；
      仍可 cancelled/interrupted 迁移），但 runner 真实退出后执行已收口，
      执行许可必须释放——否则全局容量 2 因澄清挂起而泄漏
      （root 真实 counterexample：Temp/u1_root_findings/clarification_repro/result.json）；
    - awaiting_clarification 而 runner 未退出（observer 中途置挂起、执行仍在收尾）
      → 不释放；queued/running 一律不释放（即便有误导性“done”事件）；cancelled
      而 runner 未退出 → 不释放；
    - 不自动取消、不改写悬挂状态来掩盖问题；逻辑待答与执行收口是两个维度；
    - 未启动的提交异常（submit 前失败）→ 走独立安全释放路径，不依赖终态；
    - 重复复用同一 task 不得重复占用许可。
    """

    EXECUTION_SETTLED = TaskState.EXECUTION_SETTLED

    @staticmethod
    def may_release(task_state: str, runner_exited: bool) -> bool:
        return bool(runner_exited) and task_state in TaskState.EXECUTION_SETTLED


class TurnFifoRule:
    """会话内 turn FIFO 与许可占用只针对『活跃执行』；澄清挂起不得死锁会话（rev2）。

    - 活跃执行 = runner 未收口 且 持久状态 ∈ {queued, running, awaiting_clarification}
      （observer 中途置 awaiting 而 runner 仍在收尾时仍属活跃执行，继续占 FIFO/许可）；
    - clarification_pending（逻辑待答）不持有执行许可/FIFO 槽：同一会话的下一条用户
      补充必须可进入（may_admit_next_reply=True），不得因待答持有执行锁死锁；
      逻辑待答状态持久保留（不判伪成功、不自动取消、不改写状态）；
    - U1-01 验证：两个产生澄清挂起的已完成执行不得永久占用全局容量 2；
      U1-03 验证：真实澄清答复续接（本阶段仅契约+fixture 边界）。
    """

    ACTIVE_EXECUTION_STATES = (TaskState.QUEUED, TaskState.RUNNING,
                                TaskState.AWAITING_CLARIFICATION)

    @staticmethod
    def is_execution_active(task_state: str, runner_exited: bool) -> bool:
        return (not runner_exited) and \
            task_state in TurnFifoRule.ACTIVE_EXECUTION_STATES

    @staticmethod
    def may_admit_next_reply(task_state: str, runner_exited: bool) -> bool:
        """已收口的澄清挂起（或任何非活跃执行）允许下一条用户补充进入。"""
        return not TurnFifoRule.is_execution_active(task_state, runner_exited)


class ErrorCode:
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"     # 真实模型/传输失败（保留原因，不重标成功）
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"       # 发起前被预算阻止
    POLICY_REJECTED = "POLICY_REJECTED"
    DEADLINE_EXCEEDED = "DEADLINE_EXCEEDED"
    MODEL_DRAFT_INVALID = "MODEL_DRAFT_INVALID"
    KB_UNAVAILABLE = "KB_UNAVAILABLE"


# ---------------------------------------------------------------------------
# 单进程启动形态与端口绑定占位（实查结果落 docs/implementation/U1-00/selected_binding.json）
# ---------------------------------------------------------------------------
STARTUP_FORM = "single_process_single_worker"   # 多进程部署须先改存储层租约（方案 §3.2）
