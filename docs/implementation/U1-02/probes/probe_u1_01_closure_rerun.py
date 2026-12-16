# -*- coding: utf-8 -*-
"""U1-01 收口与补偿定向回归探针 rev2（fixture；零业务 LLM/SQL/RAG/外网）。

针对 C5 独立反例（U1-01-PRE-B1/B2）的修复验证：
N1 = B1 负控/正控：fixture 子类 Worker 令 _finish 阻塞在门上——窗口内 runner 已返回、
     持久状态=awaiting_clarification、per-task future 仍 pending：断言许可不放行、
     may_admit_next_reply=False、槽位保持1；第二会话第二任务可合法占用另一槽
     （总占用恰2/2、t1 不提前腾槽）；开门后 future 完成→execution_settled 释放（正控）。
N2 = B2 worker 创建/start 失败：调度器自动持久补偿（queued→interrupted+事件）+
     安全收回槽位；全程不调用 wait_settled，仅 get() 轮询即见真实终态与错误原因。
N3 = B2 submit_created 已提交（task_created 事件已落库）后 _pool_submit 路径失败：
     调度器自动持久补偿；get() 轮询见 interrupted+INTERRUPTED_ON_STARTUP；事件含
     task_created 与 task_interrupted；无业务执行；无双释放。
不改冻结源；门控 Worker 为探针进程内子类（与 C5 probe1 同方法）；fixture 工作目录
用系统临时目录（本探针不留仓库垃圾；证据仅 result JSON）。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import unified_dispatcher as UD  # noqa: E402
from unified_commerce_adapter import CommerceAnalysisCapability  # noqa: E402
from unified_dispatcher import _FutureTrackingWorker  # noqa: E402

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name: str, ok: bool, **detail) -> None:
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {detail}")


def wait_until(fn, timeout_s: float = 20.0, poll_s: float = 0.02):
    deadline = time.monotonic() + timeout_s
    last = None
    while time.monotonic() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(poll_s)
    return last


def terminal_or_none(row_state: str | None):
    return row_state if row_state in ("interrupted", "succeeded", "failed",
                                       "cancelled", "awaiting_clarification") else None


def main() -> int:
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())

    # ================= N1：B1 门控负控/正控 =================
    finish_started = threading.Event()
    allow_finish = threading.Event()

    class _GateWorker(_FutureTrackingWorker):
        """探针进程内 fixture 子类：_finish 阻塞在门上（模拟 Worker 收尾未完）。"""

        def _finish(self, task_id, res, task_dir, ckpt_path, saver):
            finish_started.set()
            allow_finish.wait(timeout=25)
            return super()._finish(task_id, res, task_dir, ckpt_path, saver)

    def clarify_runner(question_raw: str, task_id: str, **kw):
        kw["observer"]({"contract": "commerce_m5/task_event@1",
                         "event_id": "ce_fix_clarify_" + task_id[-8:],
                         "task_id": task_id,
                         "ts_utc": "2026-01-01T00:00:00+00:00",
                         "node": "planner", "type": "plan_clarify"})
        return {"status": "clarify", "decision": {"status": "clarify"}}

    work1 = Path(tempfile.mkdtemp(prefix="u101_n1_"))
    try:
        disp1 = UD.GlobalExecutionDispatcher(
            poll_interval_s=0.02,
            worker_factory=lambda space, runner: _GateWorker(
                task_store=space.tasks, event_store=space.events,
                output_root=space.output_root, max_workers=2, runner=runner,
                atomic=space.atomic,
                future_done_callback=disp1._on_worker_future_done))
        cap1 = CommerceAnalysisCapability(work1, runner=clarify_runner,
                                           dispatcher=disp1)
        conv1 = "conv_" + hashlib.sha256(b"n1a").hexdigest()[:32]
        conv2 = "conv_" + hashlib.sha256(b"n1b").hexdigest()[:32]
        s1 = cap1.submit(conversation_id=conv1, turn_id="turn_" + "1" * 32,
                          user_utterance="u1", resolved_question="2018年6月经营情况")
        t1 = s1["task_id"]
        setup = wait_until(lambda: (
            cap1.get(conv1, t1)["state"] == "awaiting_clarification"
            and (disp1.observation(t1) or {}).get("runner_exited")) and True)
        check("N1_setup_awaiting_runner_returned", bool(setup),
              state=cap1.get(conv1, t1)["state"])
        # 窗口：_finish 已被门阻塞（已开始且未放行）
        window = wait_until(lambda: finish_started.is_set()
                             and not allow_finish.is_set() and True, timeout_s=5)
        time.sleep(0.5)  # 让调度器扫过多个周期（0.02s 间隔）
        handle = disp1._worker_handle_if_any(conv1)
        fut = handle["worker"]._task_futures.get(t1) if handle else None
        obs_w = disp1.observation(t1) or {}
        check("N1_window_future_pending_no_release",
              bool(window) and fut is not None and not fut.done()
              and obs_w.get("released") is False
              and obs_w.get("worker_future_done") is False,
              released=obs_w.get("released"),
              future_done=obs_w.get("worker_future_done"),
              finish_blocked=bool(window),
              future_pending=bool(fut is not None and not fut.done()))
        check("N1_window_slot_held_not_overreleased",
              disp1.available_slots() == 1,
              available=disp1.available_slots(),
              note="容量2：t1 占1槽未释放；不得出现2/2超发（C5 反例形态）")
        check("N1_window_may_admit_next_reply_false",
              disp1.may_admit_next_reply(cap1.space(conv1), t1) is False,
              note="future pending：awaiting 挂起不放行下一条")
        # 影响面：第二会话第二任务合法占用另一槽（总量恰2，t1 不提前腾槽）
        s2 = cap1.submit(conversation_id=conv2, turn_id="turn_" + "2" * 32,
                          user_utterance="u2", resolved_question="2018年7月退货率")
        t2 = s2["task_id"]
        time.sleep(0.6)
        obs2 = disp1.observation(t2) or {}
        check("N1_second_conversation_within_capacity",
              obs2.get("dispatched") is True and disp1.available_slots() == 0,
              available=disp1.available_slots(),
              t1_released=obs_w.get("released"),
              note="t1 未释放时总占用=2/2（第二会话合法并发），无超发")
        # 正控：开门 → future 完成 → execution_settled 释放
        allow_finish.set()
        ok_rel = wait_until(lambda: (disp1.observation(t1) or {})
                             .get("release_reason") == "execution_settled")
        obs_r = disp1.observation(t1) or {}
        check("N1_positive_release_after_future_done",
              bool(ok_rel) and obs_r.get("worker_future_done") is True
              and cap1.get(conv1, t1)["state"] == "awaiting_clarification",
              release_reason=obs_r.get("release_reason"),
              state=cap1.get(conv1, t1)["state"])
        st2 = cap1.wait_settled(conv2, t2, timeout_s=20)
        ok_all = wait_until(lambda: disp1.available_slots() == 2)
        check("N1_final_slots_restored",
              st2 in ("succeeded", "awaiting_clarification") and bool(ok_all),
              available=disp1.available_slots(), t2_state=st2,
              note="t2 为 clarify fixture→awaiting_clarification 属正常收口")
        led1 = [x for x in disp1.ledger_snapshot() if x["kind"] == "release"
                and x["task_id"] == t1]
        check("N1_single_release_no_double", len(led1) == 1, releases=len(led1),
              proof=led1[0].get("proof") if led1 else None)
    finally:
        allow_finish.set()
        try:
            disp1.shutdown()
        except Exception:  # noqa: BLE001
            pass
        try:
            cap1.shutdown()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(work1, ignore_errors=True)

    # ================= N2：worker 创建/start 失败 =================
    def broken_factory(space, runner):
        raise RuntimeError("injected worker start failure (fixture)")

    work2 = Path(tempfile.mkdtemp(prefix="u101_n2_"))
    try:
        disp2 = UD.GlobalExecutionDispatcher(poll_interval_s=0.02,
                                              worker_factory=broken_factory)
        cap2 = CommerceAnalysisCapability(work2, runner=clarify_runner,
                                           dispatcher=disp2)
        conv3 = "conv_" + hashlib.sha256(b"n2").hexdigest()[:32]
        s3 = cap2.submit(conversation_id=conv3, turn_id="turn_" + "3" * 32,
                          user_utterance="u3", resolved_question="FIFO-1")
        t3 = s3["task_id"]
        # B2：全程不调用 wait_settled——仅 get() 轮询自动看到持久终态+错误原因
        g3 = wait_until(lambda: terminal_or_none(cap2.get(conv3, t3)["state"]))
        g3_state = g3 or cap2.get(conv3, t3)["state"]
        g3_row = cap2.get(conv3, t3)
        led2 = [x for x in disp2.ledger_snapshot() if x["kind"] == "release"
                and x["task_id"] == t3]
        obs3 = disp2.observation(t3) or {}
        ev3 = [ev["type"] for ev in cap2.space(conv3).events.query(t3)]
        check("N2_worker_start_failure_auto_compensated",
              g3_state == "interrupted" and g3_row["error_code"] == "INTERRUPTED_ON_STARTUP"
              and disp2.available_slots() == 2
              and len(led2) == 1
              and led2[0]["reason"] == "worker_start_failed_safe_release"
              and obs3.get("compensation") == "persisted_interrupted"
              and "task_interrupted" in ev3,
              state=g3_state, error_code=g3_row["error_code"],
              available=disp2.available_slots(), release=led2,
              events=ev3, note="全程未调用 wait_settled；handle 创建异常不掉槽")
    finally:
        try:
            cap2.shutdown(); disp2.shutdown()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(work2, ignore_errors=True)

    # ================= N3：submit_created 后 _pool_submit 失败（确定性） =================
    # 与 C5 probe2 同方法：fixture 子类令 _pool_submit 抛错——submit_created 已提交
    # task_created 事件，work item 从未入池（无 future）→ 必走 queued 持久补偿。
    class _PoolExplodeWorker(_FutureTrackingWorker):
        def _pool_submit(self, task_id, question_raw):
            raise RuntimeError("injected _pool_submit failure after submit_created")

    work3 = Path(tempfile.mkdtemp(prefix="u101_n3_"))
    try:
        disp3 = UD.GlobalExecutionDispatcher(
            poll_interval_s=0.02,
            worker_factory=lambda space, runner: _PoolExplodeWorker(
                task_store=space.tasks, event_store=space.events,
                output_root=space.output_root, max_workers=2, runner=runner,
                atomic=space.atomic,
                future_done_callback=disp3._on_worker_future_done))
        cap3 = CommerceAnalysisCapability(work3, runner=clarify_runner,
                                           dispatcher=disp3)
        conv4 = "conv_" + hashlib.sha256(b"n3").hexdigest()[:32]
        s4 = cap3.submit(conversation_id=conv4, turn_id="turn_" + "4" * 32,
                          user_utterance="u4", resolved_question="FIFO-2")
        t4 = s4["task_id"]
        # B2：全程不调用 wait_settled——仅 get() 轮询自动看到持久终态+错误原因
        g4 = wait_until(lambda: terminal_or_none(cap3.get(conv4, t4)["state"]))
        g4_state = g4 or cap3.get(conv4, t4)["state"]
        g4_row = cap3.get(conv4, t4)
        led3 = [x for x in disp3.ledger_snapshot() if x["kind"] == "release"
                and x["task_id"] == t4]
        obs4 = disp3.observation(t4) or {}
        ev4 = [ev["type"] for ev in cap3.space(conv4).events.query(t4)]
        check("N3_post_submit_failure_auto_compensated",
              g4_state == "interrupted" and g4_row["error_code"] == "INTERRUPTED_ON_STARTUP"
              and disp3.available_slots() == 2
              and len(led3) == 1
              and led3[0]["reason"] == "submit_exception_safe_release"
              and "task_created" in ev4 and "task_interrupted" in ev4
              and obs4.get("compensation") == "persisted_interrupted",
              state=g4_state, error_code=g4_row["error_code"],
              available=disp3.available_slots(), release=led3, events=ev4,
              note="半途态（task_created 已提交后 _pool_submit 失败）自动持久补偿；未调用 wait_settled")
    finally:
        try:
            cap3.shutdown(); disp3.shutdown()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(work3, ignore_errors=True)

    # ================= N4：补偿让位正控（submit 失败时业务已启动） =================
    box = {"calls": 0}

    def post_submit_failure_hook(submit):
        def wrapped(tid, q):
            seq = submit(tid, q)   # 真实提交：task_created 已原子落库、work item 入池
            box["calls"] += 1
            time.sleep(0.05)       # fixture 快速收口完成后再抛错
            raise RuntimeError("injected post-submit failure (fixture)")
        return wrapped

    work4 = Path(tempfile.mkdtemp(prefix="u101_n4_"))
    try:
        disp4 = UD.GlobalExecutionDispatcher(poll_interval_s=0.02,
                                              submit_hook=post_submit_failure_hook)
        cap4 = CommerceAnalysisCapability(work4, runner=clarify_runner,
                                           dispatcher=disp4)
        conv5 = "conv_" + hashlib.sha256(b"n4").hexdigest()[:32]
        s5 = cap4.submit(conversation_id=conv5, turn_id="turn_" + "5" * 32,
                          user_utterance="u5", resolved_question="FIFO-3")
        t5 = s5["task_id"]
        wait_until(lambda: box["calls"] == 1 and "plan_clarify" in
                   [ev["type"] for ev in cap4.space(conv5).events.query(t5)])
        st5 = cap4.wait_settled(conv5, t5, timeout_s=20)
        ok5 = wait_until(lambda: disp4.available_slots() == 2)
        led4 = [x for x in disp4.ledger_snapshot() if x["kind"] == "release"
                and x["task_id"] == t5]
        aborts = [x for x in disp4.ledger_snapshot()
                  if x["kind"] == "compensation_aborted" and x["task_id"] == t5]
        check("N4_compensation_yields_to_started_business",
              st5 == "awaiting_clarification" and bool(ok5)
              and len(led4) == 1 and led4[0]["reason"] == "execution_settled"
              and len(aborts) == 1,
              state=st5, release=led4[0]["reason"] if led4 else None,
              aborts=len(aborts), available=disp4.available_slots(),
              note="submit 失败时业务已真实启动：补偿让位，许可由正常收口释放，不误杀不双释放")
    finally:
        try:
            cap4.shutdown(); disp4.shutdown()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(work4, ignore_errors=True)

    result = {
        "record_type": "U1-01 closure/compensation targeted regression rev2 (fixture; real per-task future closure via _FutureTrackingWorker subclass; frozen sources untouched)",
        "ok": not FAILURES,
        "failures": FAILURES,
        "checks_total": len(CHECKS),
        "checks": CHECKS,
        "started_at_utc": started,
        "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
    }
    out = Path(__file__).resolve().parent / "evidence" / "u1_regression_closure_result.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "checks_total": result["checks_total"],
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
