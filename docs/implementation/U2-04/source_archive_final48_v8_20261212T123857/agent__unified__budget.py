# -*- coding: utf-8 -*-
"""U1-02 预算接线层（所有权：agent/unified/budget.py，新文件）。

边界（root 派发令）：只做契约 TurnBudget 的复用/上下文接线/导出——不造第二套
计数、分桶或 180s 截止实现。全部计数/分桶/拒绝语义唯一权威 =
agent.unified.contract.TurnBudget（本模块原样复用并导出）。

本模块新增的仅是「接线面」：
- begin_turn_budget/end_turn_budget/current：turn 生命周期内 TurnBudget 对象的
  注册/取回/释放（直接走契约 register/for_turn/release_turn）；
- TurnDeadline：每 turn 唯一的 180s 截止时钟（常量=contract.TURN_DEADLINE_S；
  仅记录 turn 开始时刻并提供 before_request 检查；无任何第二套计数语义）。
"""
from __future__ import annotations

import threading
import time

from agent.unified.contract import (  # noqa: F401  （导出面）
    CHAT_BUDGET_BY_ROLE,
    CHAT_REQUEST_BUDGET_PER_TURN,
    COMMERCE_CHILDREN_PER_TURN,
    TOOL_CALL_BUDGET_PER_TURN,
    TURN_DEADLINE_S,
    BudgetExhausted,
    TurnBudget,
)

_LOCK = threading.Lock()
_DEADLINES: dict[str, "TurnDeadline"] = {}


def begin_turn_budget(turn_id: str, *, deadline: "TurnDeadline | None" = None) -> TurnBudget:
    """创建并注册本 turn 的唯一 TurnBudget（复用契约实现）。

    deadline 同时登记（同 turn_id；模型/专家层经 budget.py 取用同一截止时钟）。"""
    budget = TurnBudget(turn_id)
    TurnBudget.register(budget)
    if deadline is not None:
        with _LOCK:
            _DEADLINES[turn_id] = deadline
    return budget


def current(turn_id: str) -> TurnBudget:
    return TurnBudget.for_turn(turn_id)


def end_turn_budget(turn_id: str) -> None:
    TurnBudget.release_turn(turn_id)
    with _LOCK:
        _DEADLINES.pop(turn_id, None)


def turn_deadline(turn_id: str) -> "TurnDeadline | None":
    with _LOCK:
        return _DEADLINES.get(turn_id)


class DeadlineExceeded(Exception):
    """turn 180s 截止后拒绝发起新请求（发起前检查；不计费、无 HTTP）。"""
    code = "DEADLINE_EXCEEDED"


class TurnDeadline:
    """每 turn 唯一截止时钟（常量=contract.TURN_DEADLINE_S=180s；探针可注入更短
    deadline_seconds 仅作机制验证，生产默认必须为契约常量）。"""

    def __init__(self, turn_id: str, *, deadline_seconds: float | None = None):
        if deadline_seconds is None:
            deadline_seconds = TURN_DEADLINE_S
        else:
            from agent.unified.contract import TURN_DEADLINE_S as _T
            if deadline_seconds > _T:
                raise ValueError(
                    f"deadline_seconds={deadline_seconds} exceeds contract TURN_DEADLINE_S={_T}")
        self.turn_id = turn_id
        self.deadline_seconds = float(deadline_seconds)
        self.started_at = time.monotonic()
        self._lock = threading.Lock()

    def remaining_s(self) -> float:
        return self.deadline_seconds - (time.monotonic() - self.started_at)

    def before_request(self, *, what: str = "chat") -> None:
        """每个真实请求（HTTP/抓取/搜索/等待）发起前调用；超截止 → DeadlineExceeded。"""
        with self._lock:
            if self.remaining_s() <= 0:
                raise DeadlineExceeded(
                    f"turn deadline exceeded before {what}: turn={self.turn_id} "
                    f"deadline_s={self.deadline_seconds}")

    def snapshot(self) -> dict:
        return {"turn_id": self.turn_id, "deadline_seconds": self.deadline_seconds,
                 "remaining_s": round(self.remaining_s(), 3)}
