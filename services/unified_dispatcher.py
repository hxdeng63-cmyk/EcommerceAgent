"""U1-01 全局执行调度器（所有权：services/unified_dispatcher.py，新文件；rev2）。

rev2 修复（U1-01-PRE-B1/B2，C5 独立审查 + root 采纳）：
- B1：收口信号=真实 per-task Worker future 完成（含冻结 _run_task 全程：业务调用、
  _finish（checkpoint 重开/终态原子落库）、checkpoint 连接关闭、work item 出池），
  不再以包装 Graph runner 的 finally 代替。实现方式=在新模块内子类化冻结
  CommerceWorker（_pool_submit 覆写登记 future；冻结源字节零改动）；
  PermitReleaseRule.may_release(state, worker_future_done) 为唯一释放 predicate；
  may_admit_next_reply / idle worker 释放同接该信号，不留第二套收口；
  future 仍 pending 时 awaiting/cancelled 等持久状态一律不放行；
  未启动安全释放必须附「无在跑 future」证明（future 注册表实查）。
- B2：worker 创建/start 失败与 submit_created 已提交后 _pool_submit 失败，都在
  调度器自身异常路径内自动完成持久补偿（queued→interrupted + task_interrupted
  事件 + 掩码原因）与安全许可收回；submit/get 轮询直接可见真实终态与错误原因，
  不依赖调用者调用 wait_settled；handle 创建异常不掉槽；补偿遇业务已启动则
  让位于真实执行（不中断运行中任务，槽位保持由正常收口释放）。
- 逐笔对账：acquire/release/queue_removal 一一对应；未取得许可的队列取消不释放
  槽位；失败不双释放。
- 不修 CANCEL-RACE（root 假设已被 probe3b 反证撤回）；不改冻结取消语义；
  直接 import agent.unified.contract，不改包导出；容量固定=GLOBAL_GRAPH_CAPACITY。
"""

from __future__ import annotations

import hashlib
import sys
import threading
import time
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from commerce_worker import CommerceWorker  # noqa: E402

from agent.unified.contract import (  # noqa: E402
    GLOBAL_GRAPH_CAPACITY,
    PermitReleaseRule,
    TaskState,
    TurnFifoRule,
)


def _now() -> float:
    return time.monotonic()


def _now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


class _FutureTrackingWorker(CommerceWorker):
    """冻结 CommerceWorker 的新模块内子类：仅覆写 _pool_submit 登记 per-task future。

    _run_task/_finish/事件投影等全部沿用冻结实现；future 完成（work item 出池，
    含 _finish 与 checkpoint 连接关闭之后）经回调上抛，作为真实收口信号。
    """

    def __init__(self, *args, future_done_callback=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._task_futures: dict = {}
        self._future_done_callback = future_done_callback

    def _pool_submit(self, task_id: str, question_raw: str) -> None:
        # 逻辑沿用冻结 CommerceWorker._pool_submit，仅追加 per-task 登记与回调
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="commerce-worker")
        fut = self._pool.submit(self._run_task, task_id, question_raw)
        self._futs.add(fut)
        fut.add_done_callback(self._futs.discard)
        self._task_futures[task_id] = fut
        fut.add_done_callback(lambda f, tid=task_id: self._complete_task_future(tid, f))

    def _complete_task_future(self, task_id: str, fut) -> None:
        self._task_futures.pop(task_id, None)
        if self._future_done_callback is not None:
            try:
                self._future_done_callback(task_id, fut)
            except Exception:  # noqa: BLE001 — 回调异常不反噬 worker 线程
                pass

    def live_future(self, task_id: str):
        fut = self._task_futures.get(task_id)
        return None if fut is None or fut.done() else fut

    def has_live_futures(self) -> bool:
        return any(not f.done() for f in self._task_futures.values())


class GlobalExecutionDispatcher:
    """进程级共享容量调度（单实例使用；线程安全）。"""

    def __init__(
        self,
        *,
        capacity: int | None = None,
        poll_interval_s: float = 0.02,
        worker_idle_shutdown_s: float = 1.0,
        submit_hook=None,
        worker_factory=None,
    ):
        # 容量固定=契约常量；不提供改小/改大后门（多实例 max_workers 不作全局上限证据）
        if capacity is None:
            capacity = GLOBAL_GRAPH_CAPACITY
        if capacity != GLOBAL_GRAPH_CAPACITY:
            raise ValueError(f"capacity must equal contract.GLOBAL_GRAPH_CAPACITY={GLOBAL_GRAPH_CAPACITY}")
        self.capacity = capacity
        self.poll_interval_s = poll_interval_s
        self.worker_idle_shutdown_s = worker_idle_shutdown_s
        self._submit_hook = submit_hook  # 显式测试缝：包装 worker.submit（可前置/后置失败）
        self._worker_factory = worker_factory  # 显式测试缝：替换 worker 构建（start 失败/_finish 门）
        self._cv = threading.Condition()
        self._slots = capacity
        self._seq = 0
        self._queues: dict[str, deque] = {}
        self._observations: dict[str, dict] = {}
        self._inflight: dict[str, set] = {}
        self._workers: dict[str, dict] = {}
        self._ledger: list[dict] = []
        self._stop = False
        self._thread = threading.Thread(target=self._loop, daemon=True, name="unified-dispatcher")
        self._thread.start()

    # ---- 提交（adapter 在 create_or_reuse=created 后调用；复用路径不进入本方法） ----
    def enqueue(self, space, child_task_id: str, question_raw: str) -> int:
        with self._cv:
            if child_task_id in self._observations:
                raise ValueError(f"task already enqueued: {child_task_id}")
            self._seq += 1
            seq = self._seq
            self._observations[child_task_id] = {
                "task_id": child_task_id,
                "conversation_id": space.conversation_id,
                "space": space,
                "submit_seq": seq,
                "enqueued_at_utc": _now_utc(),
                "runner_entered": False,
                "runner_exited": False,
                "runner_entered_at": None,
                "runner_exited_at": None,
                "runner_thread": None,
                # B1：真实收口信号（per-task Worker future 完成）
                "worker_future_done": False,
                "worker_future_done_at_mono": None,
                "future_exception": None,
                "released": False,
                "release_reason": None,
                "released_at": None,
                "released_at_mono": None,
                "state_at_release": None,
                "dispatched": False,
                "worker_submit_seq": None,
                "submit_error": None,
                "compensation": None,
            }
            self._queues.setdefault(space.conversation_id, deque()).append(
                {"task_id": child_task_id, "question_raw": question_raw, "seq": seq, "space": space}
            )
            self._cv.notify_all()
        return seq

    # ---- 观测/台账（审计面） ----
    def observation(self, task_id: str) -> dict | None:
        with self._cv:
            rec = self._observations.get(task_id)
            return dict(rec) if rec is not None else None

    def ledger_snapshot(self) -> list[dict]:
        with self._cv:
            return [dict(x) for x in self._ledger]

    def available_slots(self) -> int:
        with self._cv:
            return self._slots

    def stats(self) -> dict:
        with self._cv:
            return {
                "capacity": self.capacity,
                "available_slots": self._slots,
                "enqueued_total": self._seq,
                "queues": {k: len(v) for k, v in self._queues.items()},
                "inflight": {k: len(v) for k, v in self._inflight.items()},
                "workers_alive": sorted(self._workers.keys()),
                "released_count": sum(1 for x in self._ledger if x.get("kind") == "release"),
            }

    # ---- 取消（不直接释放许可；释放仅经收口规则） ----
    def cancel(self, space, task_id: str) -> dict:
        space.require_owned(task_id)  # 归属守卫
        row = space.tasks.get(task_id)
        before = row["state"] if row is not None else None
        action, applied = "terminal_noop", False
        if before == TaskState.QUEUED or before == TaskState.AWAITING_CLARIFICATION:
            event = {
                "contract": "commerce_m5/task_event@1",
                "event_id": "ce_"
                + hashlib.sha256(f"{task_id}:task_cancelled:{_now_utc()}:{uuid.uuid4().hex}".encode()).hexdigest()[:16],
                "task_id": task_id,
                "ts_utc": _now_utc(),
                "node": "lifecycle",
                "type": "task_cancelled",
            }
            action = "cancel_terminal_from_queued" if before == TaskState.QUEUED else "cancel_terminal_from_awaiting"
            applied = bool(space.atomic.cancel_terminal(task_id, event))
        elif before == TaskState.RUNNING:
            action = "cancel_requested_flag"
            applied = space.tasks.request_cancel(task_id) == "cancel_requested"
        after = space.tasks.get(task_id)
        return {
            "task_id": task_id,
            "before_state": before,
            "action": action,
            "applied": applied,
            "state_after": after["state"] if after is not None else None,
            "note": "running 取消=置标志由 Worker 在节点边界生效；"
            "许可仍按真实收口（future 完成 ∧ 持久EXECUTION_SETTLED）释放",
        }

    # ---- 等待收口（纯等待辅助；不再承担补偿职责——B2 补偿在调度器内自动完成） ----
    def wait_settled(self, space, task_id: str, *, timeout_s: float = 120.0, poll_s: float = 0.05) -> str:
        deadline = _now() + timeout_s
        while _now() < deadline:
            row = space.tasks.get(task_id)
            if row is not None and row["state"] in TaskState.EXECUTION_SETTLED:
                return row["state"]
            time.sleep(poll_s)
        raise TimeoutError(f"task not settled within {timeout_s}s: {task_id}")

    def may_admit_next_reply(self, space, task_id: str) -> bool:
        row = space.tasks.get(task_id)
        if row is None:
            raise ValueError(f"task not found: {task_id}")
        rec = self.observation(task_id) or {}
        # B1：以真实 future 完成信号（而非 wrapper runner 退出）判定活跃执行
        return TurnFifoRule.may_admit_next_reply(row["state"], bool(rec.get("worker_future_done")))

    def shutdown(self) -> None:
        with self._cv:
            self._stop = True
            self._cv.notify_all()
        self._thread.join(timeout=5.0)
        for h in list(self._workers.values()):
            try:
                h["worker"].shutdown(wait=False)
            except Exception:  # noqa: BLE001 — 收尾尽力而为
                pass
        self._workers.clear()

    # ---- 内部：调度主循环 ----
    def _loop(self) -> None:
        while True:
            with self._cv:
                if self._stop:
                    return
                self._cv.wait(timeout=self.poll_interval_s)
            try:
                self._sweep_releases()
                self._dispatch_ready()
                self._shutdown_idle_workers()
            except Exception as e:  # noqa: BLE001 — 调度器不因单轮异常退出
                self._ledger.append(
                    {
                        "kind": "scheduler_error",
                        "at_utc": _now_utc(),
                        "error": type(e).__name__,
                        "message": str(e)[:300],
                    }
                )

    def _on_worker_future_done(self, task_id: str, fut) -> None:
        with self._cv:
            rec = self._observations.get(task_id)
            if rec is not None:
                rec["worker_future_done"] = True
                rec["worker_future_done_at_mono"] = _now()
                try:
                    exc = fut.exception(timeout=0)
                    rec["future_exception"] = f"{type(exc).__name__}: {exc}"[:200] if exc is not None else None
                except Exception:  # noqa: BLE001
                    rec["future_exception"] = "future_exception_unavailable"

    def _sweep_releases(self) -> None:
        with self._cv:
            tasks = [(tid, dict(rec)) for tid, rec in self._observations.items() if not rec["released"]]
        for tid, rec in tasks:
            space = rec.get("space")
            if space is None:
                continue
            handle = self._worker_handle_if_any(rec["conversation_id"])
            live_fut = None
            if handle is not None:
                try:
                    live_fut = handle["worker"].live_future(tid)
                except Exception:  # noqa: BLE001
                    live_fut = None
            if not rec.get("dispatched"):
                # 未派发（尚在调度队列，从未持有许可、从未创建 future）：若已被外部
                # 落成终态（如 queued 阶段 cancel_terminal），仅做队列移除与观测收账，
                # 绝不动槽位；证明=dispatched=False ∧ future注册表无在跑项。
                row = space.tasks.get(tid)
                state = row["state"] if row is not None else None
                if state in TaskState.TERMINAL and live_fut is None:
                    with self._cv:
                        cur = self._observations.get(tid)
                        q = self._queues.get(rec["conversation_id"])
                        if cur is not None and not cur["released"]:
                            cur["released"] = True
                            cur["release_reason"] = "cancelled_before_dispatch"
                            cur["released_at"] = _now_utc()
                            cur["released_at_mono"] = _now()
                            cur["state_at_release"] = state
                            if q is not None:
                                for i, item in enumerate(list(q)):
                                    if item["task_id"] == tid:
                                        del q[i]
                                        break
                            self._ledger.append(
                                {
                                    "kind": "queue_removal",
                                    "task_id": tid,
                                    "conversation_id": rec["conversation_id"],
                                    "reason": "cancelled_before_dispatch",
                                    "state_at_release": state,
                                    "at_utc": _now_utc(),
                                    "proof": {"dispatched": False, "live_future": None},
                                }
                            )
                continue
            row = space.tasks.get(tid)
            state = row["state"] if row is not None else None
            if state is None:
                continue
            fd = bool(rec.get("worker_future_done"))
            if PermitReleaseRule.may_release(state, fd):
                self._release(
                    tid, rec, state, "execution_settled", proof={"worker_future_done": True, "live_future": None}
                )
            elif fd and state in TaskState.TERMINAL and not rec["runner_entered"] and live_fut is None:
                # 已派发但业务从未启动（future 已完成 + 终态 + runner 未进入）：
                # 如 transition 失败的提前返回；独立安全释放，附 future 证明。
                self._release(
                    tid,
                    rec,
                    state,
                    "terminal_without_start",
                    proof={
                        "worker_future_done": True,
                        "live_future": None,
                        "future_exception": rec.get("future_exception"),
                    },
                )
            # 其余一律持有：future pending 时不放行（awaiting/cancelled 亦然）

    def _dispatch_ready(self) -> None:
        while True:
            pick = None
            with self._cv:
                if self._slots <= 0:
                    break
                candidates = []
                for conv, q in self._queues.items():
                    if q and not self._inflight.get(conv):
                        head = q[0]
                        candidates.append((head["seq"], conv))
                if not candidates:
                    break
                candidates.sort()
                _, conv = candidates[0]
                head = self._queues[conv].popleft()
                self._slots -= 1
                self._inflight.setdefault(conv, set()).add(head["task_id"])
                rec0 = self._observations.get(head["task_id"])
                if rec0 is not None:
                    rec0["dispatched"] = True
                pick = head
            if pick is None:
                return
            self._submit_to_worker(pick)

    def _submit_to_worker(self, head: dict) -> None:
        space = head["space"]
        tid = head["task_id"]
        # B2：handle 构建/start 与 worker.submit 全程受保护；任一异常在调度器内
        # 自动持久补偿并安全收回许可（不依赖调用者 wait_settled；不掉槽）。
        try:
            handle = self._worker_handle(space)
        except Exception as e:  # noqa: BLE001
            self._compensate_submit_failure(space, tid, "worker_start_failed_safe_release", f"{type(e).__name__}: {e}")
            return
        try:
            submit = handle["worker"].submit
            if self._submit_hook is not None:
                submit = self._submit_hook(submit)
            seq = submit(tid, head["question_raw"])
        except Exception as e:  # noqa: BLE001
            self._compensate_submit_failure(space, tid, "submit_exception_safe_release", f"{type(e).__name__}: {e}")
            return
        with self._cv:
            rec = self._observations.get(tid)
            if rec is not None:
                rec["worker_submit_seq"] = seq
            self._ledger.append(
                {
                    "kind": "acquire",
                    "task_id": tid,
                    "conversation_id": space.conversation_id,
                    "submit_seq": rec["submit_seq"] if rec else None,
                    "worker_submit_seq": seq,
                    "at_utc": _now_utc(),
                }
            )

    def _compensate_submit_failure(self, space, tid: str, reason: str, error: str) -> None:
        """B2：调度器内自动补偿。持久中断 + 安全收回；遇业务已启动则让位真实执行。"""
        row = space.tasks.get(tid)
        state = row["state"] if row is not None else None
        persisted = False
        aborted = False
        if state == TaskState.QUEUED:
            event = {
                "contract": "commerce_m5/task_event@1",
                "event_id": "ce_"
                + hashlib.sha256(f"{tid}:task_interrupted:dispatch_failure:{uuid.uuid4().hex}".encode()).hexdigest()[
                    :16
                ],
                "task_id": tid,
                "ts_utc": _now_utc(),
                "node": "lifecycle",
                "type": "task_interrupted",
            }
            persisted = bool(
                space.atomic.mark_interrupted(tid, event, note_masked=f"unified dispatch failure: {error}"[:300])
            )
        elif state in (TaskState.RUNNING, TaskState.AWAITING_CLARIFICATION):
            # 半途态：worker.submit 实际已把任务交入池且业务已启动——不中断真实执行，
            # 槽位保持持有，交由正常收口路径释放（防误杀运行中任务/防双释放）。
            aborted = True
        elif state in TaskState.TERMINAL:
            persisted = True  # 已是终态：无需再补偿，仅收回许可
        if aborted:
            with self._cv:
                rec = self._observations.get(tid)
                if rec is not None:
                    rec["compensation"] = "aborted_business_started"
                    self._ledger.append(
                        {
                            "kind": "compensation_aborted",
                            "task_id": tid,
                            "conversation_id": space.conversation_id,
                            "reason": reason,
                            "state": state,
                            "at_utc": _now_utc(),
                            "note": "submit 失败时业务已在运行：保持许可由正常收口释放",
                        }
                    )
            return
        with self._cv:
            rec = self._observations.get(tid)
            if rec is not None and not rec["released"]:
                rec["submit_error"] = error[:300]
                rec["compensation"] = "persisted_interrupted"
                rec["released"] = True
                rec["release_reason"] = reason
                rec["released_at"] = _now_utc()
                rec["released_at_mono"] = _now()
                rec["state_at_release"] = state
                rec["dispatched"] = True  # 已按派发对账（槽位由本次补偿收回）
                self._slots += 1
                self._inflight.get(rec["conversation_id"], set()).discard(tid)
                self._ledger.append(
                    {
                        "kind": "release",
                        "task_id": tid,
                        "conversation_id": rec["conversation_id"],
                        "reason": reason,
                        "state_at_release": state,
                        "worker_future_done": False,
                        "at_utc": _now_utc(),
                        "proof": {"compensation": "persisted_interrupted", "persisted": persisted, "live_future": None},
                        "submit_error": error[:300],
                    }
                )
                self._cv.notify_all()

    def _release(self, tid: str, rec: dict, state: str, reason: str, proof: dict | None = None) -> None:
        with self._cv:
            cur = self._observations.get(tid)
            if cur is None or cur["released"]:
                return  # 防双释放
            cur["released"] = True
            cur["release_reason"] = reason
            cur["released_at"] = _now_utc()
            cur["released_at_mono"] = _now()
            cur["state_at_release"] = state
            self._slots += 1
            self._inflight.get(cur["conversation_id"], set()).discard(tid)
            self._ledger.append(
                {
                    "kind": "release",
                    "task_id": tid,
                    "conversation_id": cur["conversation_id"],
                    "reason": reason,
                    "state_at_release": state,
                    "worker_future_done": cur["worker_future_done"],
                    "runner_entered": cur["runner_entered"],
                    "runner_exited": cur["runner_exited"],
                    "at_utc": _now_utc(),
                    "proof": proof or {},
                }
            )
            self._cv.notify_all()

    def _worker_handle_if_any(self, conversation_id: str):
        with self._cv:
            h = self._workers.get(conversation_id)
            return h

    def _worker_handle(self, space) -> dict:
        with self._cv:
            h = self._workers.get(space.conversation_id)
            if h is None:
                dispatcher = self

                def observed_runner(question_raw: str, task_id: str, **kw):
                    # 观测埋点（仅记录，不作为收口依据——收口以 future 完成为准）
                    with dispatcher._cv:
                        rec = dispatcher._observations.get(task_id)
                        if rec is not None:
                            rec["runner_entered"] = True
                            rec["runner_entered_at"] = _now()
                            rec["runner_thread"] = threading.current_thread().name
                    try:
                        return space.runner(question_raw, task_id, **kw)
                    finally:
                        with dispatcher._cv:
                            rec = dispatcher._observations.get(task_id)
                            if rec is not None:
                                rec["runner_exited"] = True
                                rec["runner_exited_at"] = _now()

                if self._worker_factory is not None:
                    worker = self._worker_factory(space, observed_runner)
                else:
                    worker = _FutureTrackingWorker(
                        task_store=space.tasks,
                        event_store=space.events,
                        output_root=space.output_root,
                        max_workers=2,  # 每实例上界；全局上限由本调度器容量2承担
                        runner=observed_runner,
                        atomic=space.atomic,
                        future_done_callback=self._on_worker_future_done,
                    )
                worker.start()
                h = {"worker": worker, "space": space, "last_active": _now()}
                self._workers[space.conversation_id] = h
            h["last_active"] = _now()
            return h

    def _shutdown_idle_workers(self) -> None:
        with self._cv:
            idle = []
            for conv, h in self._workers.items():
                if self._queues.get(conv) or self._inflight.get(conv):
                    continue
                if (_now() - h["last_active"]) <= self.worker_idle_shutdown_s:
                    continue
                try:
                    if h["worker"].has_live_futures():
                        continue  # B1：仍有在跑 future 的 Worker 不释放
                except Exception:  # noqa: BLE001
                    continue
                idle.append(conv)
        for conv in idle:
            with self._cv:
                h = self._workers.pop(conv, None)
            if h is not None:
                try:
                    h["worker"].shutdown(wait=False)
                except Exception:  # noqa: BLE001
                    pass
                with self._cv:
                    self._ledger.append({"kind": "worker_idle_shutdown", "conversation_id": conv, "at_utc": _now_utc()})
