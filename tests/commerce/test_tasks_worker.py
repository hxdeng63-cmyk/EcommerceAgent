# -*- coding: utf-8 -*-
"""M5-05 worker 离线单测（注入 fake runner；零网络零模型；04 真入口由真实链跑另证）：

- 生命周期：queued→running→terminal；04 事件→00 枚举投影（plan_ok/versions 投影/中间事件不入流）；
- 终态映射：complete_verified→succeeded；clarify→awaiting_clarification；
  unsupported→failed（按 00 契约真实映射，不伪造完整报告）；cancelled 终态；
- 取消：running 中 cancel_check 触发 → 04 语义 task_cancelled 事件 → cancelled；
- checkpoint：文件在 worker 生命周期内创建/关闭；重开读回证据 checkpoint_reopen.json；
- 意外异常 → 结构化 failed（掩码）。
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

from commerce_events import EventStore  # noqa: E402
from commerce_tasks import TaskStore  # noqa: E402
from commerce_tx import AtomicStore  # noqa: E402
from commerce_worker import (CommerceWorker,  # noqa: E402
                              project_event)


def _ev04(task_id, etype, *, node="planner", chain=None, versions=None):
    ev = {"contract": "commerce_m5/task_event@1",
           "event_id": "ce_" + (f"{abs(hash(etype)) % 16**16:016x}"),
           "task_id": task_id, "ts_utc": "2026-12-05T10:00:00+00:00",
           "node": node, "type": etype, "payload_summary": {}}
    if chain:
        ev["payload_summary"]["chain"] = chain
    if versions is not None:
        ev["versions"] = versions
    return ev


def _wait_state(ts, tid, states, timeout=5.0):
    import time
    end = time.time() + timeout
    while time.time() < end:
        row = ts.get(tid)
        if row is not None and row["state"] in states:
            return row
        time.sleep(0.05)
    return ts.get(tid)


def _wait_terminal_event(es, tid, etype, timeout=5.0):
    """终态先落、lifecycle 事件紧随（跨库无原子）：轮询直到终态事件入流。"""
    import time
    end = time.time() + timeout
    while time.time() < end:
        evs = es.query(tid, 0, 1000)
        if any(e["type"] == etype for e in evs):
            return evs
        time.sleep(0.05)
    return es.query(tid, 0, 1000)


class _Env:
    def __init__(self, td, runner, max_workers=2):
        self.td = Path(td)
        self.tasks = TaskStore(self.td / "_system/commerce_tasks.sqlite")
        self.events = EventStore(self.td / "_system/commerce_events.sqlite")
        self.atomic = AtomicStore(self.td / "_system/commerce_tasks.sqlite",
                                   self.td / "_system/commerce_events.sqlite")
        self.worker = CommerceWorker(task_store=self.tasks, event_store=self.events,
                                      output_root=self.td / "out", max_workers=max_workers,
                                      runner=runner, drain_timeout_s=10.0,
                                      atomic=self.atomic)
        self.worker.start()

    def submit(self, question: str) -> str:
        r = self.tasks.create_or_reuse(question, body_hash="h-" + question)
        self.worker.submit(r["row"]["task_id"], question)
        return r["row"]["task_id"]

    def close(self):
        self.worker.shutdown(wait=True)


def _ok_runner(question, task_id, **kw):
    kw["observer"](_ev04(task_id, "plan_planned", chain="monthly_ops"))
    kw["observer"](_ev04(task_id, "sql_ok", node="sql"))
    kw["observer"](_ev04(task_id, "analysis_ok", node="analysis"))
    kw["observer"](_ev04(task_id, "validate_ok", node="validate"))
    kw["observer"](_ev04(task_id, "report_ok", node="report",
                          versions={"kb_version": "kb", "corpus_version": "cv",
                                     "index_version": "iv", "d6_data_version": "dv"}))
    p = Path(kw["out_dir"])
    p.mkdir(parents=True, exist_ok=True)
    (p / "report.json").write_text("{}", encoding="utf-8")
    return {"status": "complete_verified",
             "decision": {"status": "complete_verified"},
             "final_state": {"plan": {"chain": "monthly_ops",
                                       "intent": "month_overview",
                                       "params": {"a": "2018-06"}}}}


class TestWorkerLifecycle(unittest.TestCase):
    def _env(self, runner):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        env = _Env(td.name, runner)
        self.addCleanup(env.close)
        return env

    def test_happy_path_projection_and_finish(self):
        env = self._env(_ok_runner)
        tid = env.submit("问题A")
        row = _wait_state(env.tasks, tid, {"succeeded"})
        self.assertEqual(row["state"], "succeeded")
        self.assertEqual(row["chain"], "monthly_ops")
        self.assertIsNotNone(row["plan_fingerprint"])
        self.assertTrue(row["result_ref"].endswith("report.json"))
        evs = _wait_terminal_event(env.events, tid, "task_succeeded")
        # 00 枚举投影流：task_created/plan_ok/sql_ok/analysis_ok/validate_ok/report_ok/task_succeeded
        self.assertEqual([e["type"] for e in evs],
                          ["task_created", "plan_ok", "sql_ok", "analysis_ok",
                            "validate_ok", "report_ok", "task_succeeded"])
        self.assertEqual([e["seq"] for e in evs], list(range(1, 8)))  # 严格单调
        plan_ok = [e for e in evs if e["type"] == "plan_ok"][0]
        self.assertNotIn("versions", plan_ok)  # 三元不齐→不携带（00 required string 约束）
        report_ok = [e for e in evs if e["type"] == "report_ok"][0]
        self.assertEqual(report_ok["versions"],
                          {"d6_data_version": "dv", "corpus_version": "cv",
                            "index_version": "iv"})               # kb 剔除+三元齐全才携带
        # checkpoint 证据：文件存在且重开证据落盘（artifact 白名单内）
        ck = Path(row["result_ref"]).parent / "checkpoint.sqlite"
        self.assertTrue(ck.exists())
        reopen = json.loads((ck.parent / "checkpoint_reopen.json").read_text(encoding="utf-8"))
        self.assertIn("state_keys", reopen)

    def test_clarify_maps_awaiting(self):
        def runner(question, task_id, **kw):
            kw["observer"](_ev04(task_id, "plan_clarify", node="clarify"))
            return {"status": "clarify", "decision": {"status": "clarify"},
                     "final_state": {"plan": {"chain": "logistics_bad_review",
                                               "intent": "clarify",
                                               "params": {},
                                               "clarifications": [{"code": "MISSING_MONTH",
                                                                    "message": "请明确年月"}]}}}
        env = self._env(runner)
        tid = env.submit("上个月差评怎么样")
        row = _wait_state(env.tasks, tid, {"awaiting_clarification"})
        self.assertEqual(row["state"], "awaiting_clarification")
        evs = env.events.query(tid, 0, 100)
        self.assertIn("plan_clarify", [e["type"] for e in evs])
        self.assertNotIn("task_succeeded", [e["type"] for e in evs])  # 不伪造成功

    def test_unsupported_maps_failed_not_success(self):
        def runner(question, task_id, **kw):
            kw["observer"](_ev04(task_id, "plan_rejected", node="rejected"))
            return {"status": "unsupported",
                     "decision": {"status": "unsupported",
                                   "error": {"code": "UNSUPPORTED_INTENT",
                                              "detail_masked": "out of scope"}},
                     "final_state": {"plan": {"chain": "monthly_ops",
                                               "intent": "unsupported",
                                               "params": {},
                                               "rejected_reason": "UNSUPPORTED_INTENT"}}}
        env = self._env(runner)
        tid = env.submit("预测未来")
        row = _wait_state(env.tasks, tid, {"failed"})
        self.assertEqual(row["state"], "failed")
        self.assertEqual(row["error_code"], "UNSUPPORTED_INTENT")
        evs = env.events.query(tid, 0, 100)
        self.assertIn("plan_rejected", [e["type"] for e in evs])
        self.assertIn("task_failed", [e["type"] for e in evs])
        self.assertNotIn("report_ok", [e["type"] for e in evs])

    def test_failed_runner_exception_masked(self):
        def runner(question, task_id, **kw):
            raise RuntimeError("boom secret SYNTH-XYZ")
        env = self._env(runner)
        tid = env.submit("坏任务")
        row = _wait_state(env.tasks, tid, {"failed"})
        self.assertEqual(row["state"], "failed")
        self.assertEqual(row["error_code"], "RuntimeError")
        evs = env.events.query(tid, 0, 100)
        self.assertIn("task_failed", [e["type"] for e in evs])

    def test_cancel_running_boundary(self):
        started = threading.Event()

        def runner(question, task_id, **kw):
            started.set()
            kw["observer"](_ev04(task_id, "plan_planned", chain="monthly_ops"))
            for _ in range(100):                        # 模拟有界循环；边界处检查取消
                if kw["cancel_check"]():
                    # 04 真语义：ctx.checkpoint 发 task_cancelled 并抛 CommerceCancelled
                    kw["observer"](_ev04(task_id, "task_cancelled", node="sql"))
                    return {"status": "cancelled",
                             "decision": {"status": "cancelled", "cancelled_at_node": "sql"},
                             "final_state": {}}
                time.sleep(0.05)
            return {"status": "failed", "decision": {"status": "failed"}}
        import time
        env = self._env(runner)
        tid = env.submit("取消我")
        self.assertTrue(started.wait(5))
        _wait_state(env.tasks, tid, {"running"})
        self.assertEqual(env.tasks.request_cancel(tid), "cancel_requested")
        row = _wait_state(env.tasks, tid, {"cancelled"})
        self.assertEqual(row["state"], "cancelled")
        evs = env.events.query(tid, 0, 100)
        self.assertIn("task_cancelled", [e["type"] for e in evs])
        self.assertNotIn("task_succeeded", [e["type"] for e in evs])

    def test_two_tasks_no_interference(self):
        env = self._env(_ok_runner)
        t1 = env.submit("任务一")
        t2 = env.submit("任务二")
        r1 = _wait_state(env.tasks, t1, {"succeeded"})
        r2 = _wait_state(env.tasks, t2, {"succeeded"})
        self.assertEqual(r1["state"], "succeeded")
        self.assertEqual(r2["state"], "succeeded")
        self.assertNotEqual(r1["task_id"], r2["task_id"])
        e1 = env.events.query(t1, 0, 100)
        e2 = env.events.query(t2, 0, 100)
        self.assertEqual([e["seq"] for e in e1], list(range(1, len(e1) + 1)))
        self.assertEqual([e["seq"] for e in e2], list(range(1, len(e2) + 1)))
        self.assertTrue(all(e["task_id"] == t1 for e in e1))
        self.assertTrue(all(e["task_id"] == t2 for e in e2))


class TestProjectEvent(unittest.TestCase):
    def test_unmapped_intermediate_returns_none(self):
        self.assertIsNone(project_event({"type": "node_start"}, "ct_x"))
        self.assertIsNone(project_event({"type": "candidates_ok"}, "ct_x"))
        self.assertIsNone(project_event({"type": "plan_failed"}, "ct_x"))

    def test_versions_partial_omitted(self):
        ev = project_event({"type": "plan_planned", "event_id": "ce_" + "f" * 16,
                             "ts_utc": "t", "node": "planner",
                             "versions": {"kb_version": "kb", "corpus_version": None,
                                           "index_version": "iv",
                                           "d6_data_version": "dv"}}, "ct_x")
        self.assertEqual(ev["type"], "plan_ok")
        self.assertNotIn("versions", ev)  # 三元不齐→不携带（00 required string 约束）


if __name__ == "__main__":
    unittest.main()
