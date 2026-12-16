# -*- coding: utf-8 -*-
"""U1-00 探针 P12（rev2）：真实冻结 Worker 生命周期 × 许可观测收口
（ROOT-U1-00-CLARIFY-PERMIT 修复验证。所有权：docs/implementation/U1-00/probes/，A）。

真实件（冻结零改动）：services/commerce_worker.CommerceWorker /
services/commerce_tasks.TaskStore / services/commerce_events.EventStore /
services/commerce_tx.AtomicStore。FIXTURE 件：runner（脚本化，无业务
LLM/SQL/RAG/外网）、许可台账、临时目录、会话/任务 id。

A  counterexample 复现（root 已在 Temp/u1_root_findings 复现；本探针独立重放）：
   fixture runner 返回 clarify decision → 真实 worker._finish → 持久
   state=awaiting_clarification，future 已完成。加载 root 封存的 rev1 契约
   （u1_source_revisions/U1-00/technical_pre_review_turn1/agent/unified/contract.py）
   实测旧 PermitReleaseRule.may_release(awaiting, True)=False（容量泄漏）；
   修复后契约 may_release(awaiting, True)=True。
B  awaiting + runner 未退出：fixture runner 经真实观察者路径发 plan_clarify
   （worker 投影置 awaiting_clarification）后阻塞收尾；此时 future 未完成 →
   不得释放（may_release False / is_execution_active True）；runner 真实退出后释放。
C  queued/running 拒绝（真实 store 行）；running+cancel_requested → held；
   cancelled 而 runner 未退出 → 拒绝。
D  澄清挂起不锁会话：case A 收口后行状态保持 awaiting_clarification（不改写、
   不自动取消、无伪成功——非终态如实保留），may_admit_next_reply=True，
   许可释放后容量可承接下一提交（登记新任务）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for p in (str(REPO / "services"), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

from agent.unified import contract as C  # noqa: E402
from commerce_events import EventStore  # noqa: E402
from commerce_tasks import TaskStore  # noqa: E402
from commerce_tx import AtomicStore  # noqa: E402
from commerce_worker import CommerceWorker  # noqa: E402

EVIDENCE_DIR = Path(__file__).resolve().parent / "evidence"
REV1_CONTRACT = (REPO / "docs/implementation/runtime/u1_source_revisions/"
                  "U1-00/technical_pre_review_turn1/agent/unified/contract.py")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def _load_rev1_rule():
    """加载 root 封存的 rev1 契约模块（只读），取旧 PermitReleaseRule 实测。"""
    spec = importlib.util.spec_from_file_location("u1_contract_rev1", REV1_CONTRACT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["u1_contract_rev1"] = mod  # dataclass 处理需要 sys.modules 注册
    spec.loader.exec_module(mod)
    return mod.PermitReleaseRule


class _Ledger:
    """FIXTURE 许可台账（容量=C.GLOBAL_GRAPH_CAPACITY）。"""

    def __init__(self):
        self.active: set[str] = set()
        self.log: list[dict] = []

    def acquire(self, tid: str) -> bool:
        if len(self.active) >= C.GLOBAL_GRAPH_CAPACITY:
            self.log.append({"op": "deny", "task_id": tid})
            return False
        self.active.add(tid)
        self.log.append({"op": "acquire", "task_id": tid})
        return True

    def try_release(self, tid: str, state: str, runner_exited: bool) -> str:
        if tid not in self.active:
            return "not_held"
        if C.PermitReleaseRule.may_release(state, runner_exited):
            self.active.discard(tid)
            self.log.append({"op": "released", "task_id": tid, "state": state})
            return "released"
        self.log.append({"op": "held", "task_id": tid, "state": state,
                          "runner_exited": runner_exited})
        return "held"


def _mk_stores(root: Path):
    tasks = TaskStore(root / "commerce_tasks.sqlite")
    EventStore(root / "commerce_events.sqlite")
    atomic = AtomicStore(root / "commerce_tasks.sqlite", root / "commerce_events.sqlite")
    return tasks, atomic


def _wait(predicate, timeout_s: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def main() -> int:
    failures: list[str] = []
    checks = 0

    def ck(cond: bool, msg: str):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(msg)

    result: dict = {"probe": "P12_worker_lifecycle_permit_settlement",
                     "revision": "rev2 (ROOT-U1-00-CLARIFY-PERMIT)",
                     "fixture_elements": ["fixture runner（脚本化）", "许可台账",
                                           "临时目录", "fixture 任务 id"],
                     "real_code_paths": ["services/commerce_worker.CommerceWorker（冻结）",
                                          "services/commerce_tasks.TaskStore（冻结）",
                                          "services/commerce_events.EventStore（冻结）",
                                          "services/commerce_tx.AtomicStore（冻结）",
                                          "agent/unified/contract（rev2 规则）",
                                          "root 封存 rev1 契约（counterexample 实测）"]}
    rev1_rule = _load_rev1_rule()

    # ---------------- A：counterexample 复现 + 修复后释放 ----------------
    with tempfile.TemporaryDirectory(prefix="u1p00_lc_a_") as td:
        root = Path(td)
        tasks, atomic = _mk_stores(root)
        q = "fixture clarification lifecycle A: missing month"
        tid = tasks.create_or_reuse(
            q, body_hash=hashlib.sha256(q.encode()).hexdigest())["row"]["task_id"]
        runner_entered = threading.Event()

        def runner_a(question, task_id, **kw):  # FIXTURE runner
            runner_entered.set()
            return {"status": "clarify", "decision": {"status": "clarify"},
                     "final_state": {"plan": {"clarifications": [
                         {"code": "MISSING_MONTH", "message": "请明确年月"}]}}}

        worker = CommerceWorker(task_store=tasks, event_store=EventStore(root / "x.sqlite"),
                                 atomic=atomic, output_root=root / "out",
                                 max_workers=1, runner=runner_a)
        ledger = _Ledger()
        ck(ledger.acquire(tid), "P12-A 许可获取失败")
        worker.submit(tid, q)
        done = _wait(lambda: runner_entered.is_set() and not worker._futs)
        row = tasks.get(tid)
        worker.shutdown(wait=True)
        ck(done and row["state"] == "awaiting_clarification",
            f"P12-A 未复现 awaiting_clarification 挂起: state={row['state']}")
        rev1_says = rev1_rule.may_release(row["state"], True)
        fixed_says = C.PermitReleaseRule.may_release(row["state"], True)
        ck(rev1_says is False,
            "P12-A rev1 规则对 awaiting+已退出未判 False（counterexample 未复现）")
        ck(fixed_says is True, "P12-A 修复规则未释放 awaiting+已退出")
        held_then_released = ledger.try_release(tid, row["state"], True) == "released"
        ck(held_then_released, "P12-A 台账未按修复规则释放")
        result["case_a_counterexample_and_fix"] = {
            "task_state": row["state"], "runner_exited": True,
            "rev1_rule_may_release": rev1_says,
            "rev2_rule_may_release": fixed_says,
            "rev1_contract_sha256": hashlib.sha256(REV1_CONTRACT.read_bytes()).hexdigest(),
            "ledger_released": held_then_released,
            "bug_reproduced": rev1_says is False and fixed_says is True}
        # D 前半：挂起状态不被改写/不自动取消/无伪成功
        state_after = tasks.get(tid)["state"]
        ck(state_after == "awaiting_clarification"
            and state_after not in C.TaskState.TERMINAL,
            "P12-D 挂起状态被改写或伪终态")
        ck(C.TurnFifoRule.may_admit_next_reply(state_after, True) is True,
            "P12-D 澄清挂起未放行下一条用户补充")
        next_tid = tasks.create_or_reuse(
            "fixture next reply after clarify A", body_hash="bh-next-a")["row"]["task_id"]
        ck(ledger.acquire(next_tid), "P12-D 许可释放后容量未承接下一提交")
        result["case_d_pending_not_locking"] = {
            "state_untouched": state_after == "awaiting_clarification",
            "still_not_logical_terminal": state_after not in C.TaskState.TERMINAL,
            "may_admit_next_reply": True, "capacity_admitted_next": True}

    # ---------------- B：awaiting + runner 未退出 → 不释放 ----------------
    with tempfile.TemporaryDirectory(prefix="u1p00_lc_b_") as td:
        root = Path(td)
        tasks, atomic = _mk_stores(root)
        q = "fixture clarification lifecycle B: clarify mid-run"
        tid = tasks.create_or_reuse(
            q, body_hash=hashlib.sha256(q.encode()).hexdigest())["row"]["task_id"]
        release_runner = threading.Event()
        runner_entered = threading.Event()

        def runner_b(question, task_id, **kw):  # FIXTURE runner
            runner_entered.set()
            kw["observer"]({"type": "plan_clarify", "event_id": "ce_p12_b_planc",
                             "ts_utc": _now(), "node": "planner",
                             "payload_summary": {"code": "MISSING_MONTH"}})
            release_runner.wait(timeout=20)   # runner 仍在收尾（未退出）
            return {"status": "clarify", "decision": {"status": "clarify"},
                     "final_state": {}}

        worker = CommerceWorker(task_store=tasks, event_store=EventStore(root / "x.sqlite"),
                                 atomic=atomic, output_root=root / "out",
                                 max_workers=1, runner=runner_b)
        ledger = _Ledger()
        ledger.acquire(tid)
        worker.submit(tid, q)
        mid = _wait(lambda: tasks.get(tid)["state"] == "awaiting_clarification"
                     and runner_entered.is_set() and bool(worker._futs))
        row_mid = tasks.get(tid)
        ck(mid and row_mid["state"] == "awaiting_clarification",
            f"P12-B 观察者中途挂起未复现: state={row_mid['state']}")
        ck(bool(worker._futs) or not release_runner.is_set(),
            "P12-B runner 应仍在收尾（future 未完成）")
        held_mid = C.PermitReleaseRule.may_release(row_mid["state"], False) is False
        active_mid = C.TurnFifoRule.is_execution_active(row_mid["state"], False) is True
        ledger_mid = ledger.try_release(tid, row_mid["state"], False)
        ck(held_mid, "P12-B awaiting+runner未退出被释放（违反规则）")
        ck(active_mid, "P12-B awaiting+runner未退出未标记为活跃执行")
        ck(ledger_mid == "held", "P12-B 台账未按规则保持持有")
        release_runner.set()
        done = _wait(lambda: not worker._futs)
        row_done = tasks.get(tid)
        worker.shutdown(wait=True)
        ck(done, "P12-B runner 退出未收口")
        released_after = C.PermitReleaseRule.may_release(row_done["state"], True)
        ck(released_after and ledger.try_release(tid, row_done["state"], True) == "released",
            "P12-B runner 退出后未释放")
        result["case_b_awaiting_runner_active"] = {
            "mid_state": row_mid["state"], "runner_exited_mid": False,
            "held_mid_correct": held_mid, "is_execution_active_mid": active_mid,
            "ledger_mid": ledger_mid,
            "after_exit_state": row_done["state"], "released_after_exit": released_after}

    # ---------------- C：queued/running/cancelled 拒绝面 ----------------
    with tempfile.TemporaryDirectory(prefix="u1p00_lc_c_") as td:
        root = Path(td)
        tasks, atomic = _mk_stores(root)
        q = "fixture lifecycle C states"
        tid = tasks.create_or_reuse(
            q, body_hash=hashlib.sha256(q.encode()).hexdigest())["row"]["task_id"]
        rejects = {
            "queued+exited": C.PermitReleaseRule.may_release(
                tasks.get(tid)["state"], True) is False,
        }
        tasks.transition(tid, "running")
        rejects["running+exited"] = C.PermitReleaseRule.may_release(
            tasks.get(tid)["state"], True) is False
        tasks.request_cancel(tid)   # 仅标志，状态仍 running
        ledger = _Ledger()
        ledger.acquire(tid)
        rejects["cancel_flag_while_running_held"] = \
            ledger.try_release(tid, tasks.get(tid)["state"], False) == "held"
        atomic.cancel_terminal(tid, {"contract": "commerce_m5/task_event@1",
                                      "event_id": "ce_p12_c_cancel", "task_id": tid,
                                      "ts_utc": _now(), "node": "lifecycle",
                                      "type": "task_cancelled"})
        rejects["cancelled+not_exited"] = C.PermitReleaseRule.may_release(
            tasks.get(tid)["state"], False) is False
        rejects["cancelled+exited_releases"] = C.PermitReleaseRule.may_release(
            tasks.get(tid)["state"], True) is True
        for k, v in rejects.items():
            ck(v, f"P12-C 拒绝面失败: {k}")
        result["case_c_reject_matrix"] = rejects

    result["ok"] = not failures
    result["failures"] = failures
    result["checks_total"] = checks
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    (EVIDENCE_DIR / "worker_lifecycle_permit_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "checks": checks, "failures": failures,
                       "cases": {k: v for k, v in result.items()
                                  if k.startswith("case_")}},
                      ensure_ascii=False, indent=1)[:4000])
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
