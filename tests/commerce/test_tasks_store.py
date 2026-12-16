# -*- coding: utf-8 -*-
"""M5-05 任务/事件存储离线单测（真实 SQLite 文件重开；零网络零模型）：

- 并发幂等（两线程同 crid 同 body：created+replay；异 body：409 语义冲突）；
- 并发 seq：多写者各自独立连接 → 严格单调无重号无空洞（preflight 4 同设计）；
- after_seq 回放有序；重开持久可读；启动恢复 running/queued→interrupted 且不自动重放；
- 状态机终态不可倒退；产物白名单路径防护（../、绝对路径、跨任务、非白名单）。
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
from commerce_tasks import (ClientRequestIdConflict, TaskStore,  # noqa: E402
                             task_dto)
from commerce_tx import AtomicStore  # noqa: E402


def _ev(i: int) -> dict:
    return {"contract": "commerce_m5/task_event@1",
             "event_id": f"ce_{i:016x}", "task_id": "ct_storetest00001",
             "ts_utc": "2026-12-05T10:00:00+00:00", "node": "lifecycle",
             "type": "task_created"}


class TestTaskStoreIdempotency(unittest.TestCase):
    def test_concurrent_same_crid_same_body(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            outcomes: list[str] = []
            lock = threading.Lock()

            def worker():
                r = ts.create_or_reuse("问题甲", body_hash="h1",
                                        client_request_id="crid-x")
                with lock:
                    outcomes.append(r["outcome"])

            threads = [threading.Thread(target=worker) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertCountEqual(outcomes, ["created", "client_request_id_replay"])
            conn = ts._conn()
            try:
                n = conn.execute("SELECT COUNT(*) FROM commerce_tasks").fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(n, 1)

    def test_concurrent_same_crid_diff_body_conflict(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            r1 = ts.create_or_reuse("问题甲", body_hash="h1", client_request_id="crid-1")
            self.assertEqual(r1["outcome"], "created")
            with self.assertRaises(ClientRequestIdConflict):
                ts.create_or_reuse("问题乙不同", body_hash="h2", client_request_id="crid-1")

    def test_same_question_dedup_all_states(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            r1 = ts.create_or_reuse("相同问句", body_hash="h1")
            r1_row = r1["row"]
            ts.transition(r1_row["task_id"], "running")
            ts.transition(r1_row["task_id"], "succeeded", result_ref="x")
            r2 = ts.create_or_reuse("相同问句", body_hash="h2")  # 终态同问句 → 返回原任务
            self.assertEqual(r2["outcome"], "dedup_existing")
            self.assertEqual(r2["row"]["task_id"], r1_row["task_id"])


class TestEventStoreSeq(unittest.TestCase):
    def test_concurrent_writers_strict_monotonic(self):
        with tempfile.TemporaryDirectory() as td:
            es = EventStore(Path(td) / "e.sqlite")
            seqs: list[int] = []
            lock = threading.Lock()

            def writer(base: int):
                for i in range(10):
                    seq = es.append("ct_storetest00001", _ev(base + i))
                    with lock:
                        seqs.append(seq)

            threads = [threading.Thread(target=writer, args=(b,)) for b in (0, 100)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(sorted(seqs), list(range(1, 21)))  # 无重号无空洞
            all_rows = es.query("ct_storetest00001", 0, 100)
            self.assertEqual([r["seq"] for r in all_rows], list(range(1, 21)))

    def test_after_seq_replay_ordered(self):
        with tempfile.TemporaryDirectory() as td:
            es = EventStore(Path(td) / "e.sqlite")
            for i in range(5):
                es.append("ct_t1", _ev(i))
            rows = es.query("ct_t1", after_seq=2, limit=100)
            self.assertEqual([r["seq"] for r in rows], [3, 4, 5])

    def test_reopen_persistent(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "e.sqlite"
            es1 = EventStore(p)
            es1.append("ct_t1", _ev(1))
            es2 = EventStore(p)  # 重开（新实例新连接）
            self.assertEqual(es2.count("ct_t1"), 1)
            self.assertEqual(es2.last_seq("ct_t1"), 1)


class TestRecoveryAndTransitions(unittest.TestCase):
    def test_startup_recovery_running_queued_to_interrupted(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            es = EventStore(Path(td) / "e.sqlite")
            at = AtomicStore(Path(td) / "t.sqlite", Path(td) / "e.sqlite")
            r1 = ts.create_or_reuse("甲", body_hash="h1")
            r2 = ts.create_or_reuse("乙", body_hash="h2")
            ts.transition(r1["row"]["task_id"], "running")
            affected = []
            for tid in ts.list_unfinished_ids():
                if at.mark_interrupted(tid, dict(_ev(1), type="task_interrupted",
                                                    task_id=tid), note_masked="restart"):
                    affected.append(tid)
            self.assertEqual(sorted(affected), sorted([r1["row"]["task_id"],
                                                        r2["row"]["task_id"]]))
            self.assertEqual(ts.get(r1["row"]["task_id"])["state"], "interrupted")
            self.assertEqual(ts.get(r2["row"]["task_id"])["state"], "interrupted")
            # 事件与状态同事务原子：两任务各恰一条 task_interrupted
            self.assertEqual(es.count(r1["row"]["task_id"]), 1)
            self.assertEqual(es.count(r2["row"]["task_id"]), 1)
            self.assertEqual(es.query(r1["row"]["task_id"], 0, 10)[0]["type"],
                              "task_interrupted")
            # 再次恢复幂等（无遗留）
            self.assertEqual(ts.list_unfinished_ids(), [])

    def test_terminal_never_regresses(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            EventStore(Path(td) / "e.sqlite")  # 事件表初始化（lifespan 顺序同源）
            r = ts.create_or_reuse("甲", body_hash="h1")
            tid = r["row"]["task_id"]
            self.assertTrue(ts.transition(tid, "running"))
            ok, _ = AtomicStore(Path(td) / "t.sqlite",
                                 Path(td) / "e.sqlite").finish_task(
                tid, to_state="succeeded",
                event={"contract": "commerce_m5/task_event@1", "event_id": "ce_" + "1" * 16,
                        "task_id": tid, "ts_utc": "t", "node": "lifecycle",
                        "type": "task_succeeded"},
                error=None, result_ref="r")
            self.assertTrue(ok)
            self.assertFalse(ts.transition(tid, "running"))       # 终态不可为源
            ok2, _ = AtomicStore(Path(td) / "t.sqlite",
                                  Path(td) / "e.sqlite").finish_task(
                tid, to_state="failed",
                event={"contract": "commerce_m5/task_event@1", "event_id": "ce_" + "2" * 16,
                        "task_id": tid, "ts_utc": "t", "node": "lifecycle",
                        "type": "task_failed"},
                error={"code": "X", "message_masked": "y"}, result_ref=None)
            self.assertFalse(ok2)                                  # 原子面同样不可倒退
            self.assertEqual(ts.get(tid)["state"], "succeeded")

    def test_cancel_states(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            es = EventStore(Path(td) / "e.sqlite")
            at = AtomicStore(Path(td) / "t.sqlite", Path(td) / "e.sqlite")
            # queued：终态取消走原子层（状态+事件同事务）
            r1 = ts.create_or_reuse("甲", body_hash="h1")
            ok = at.cancel_terminal(r1["row"]["task_id"],
                                     dict(_ev(1), type="task_cancelled",
                                           task_id=r1["row"]["task_id"]))
            self.assertTrue(ok)
            self.assertEqual(ts.get(r1["row"]["task_id"])["state"], "cancelled")
            self.assertEqual(es.count(r1["row"]["task_id"]), 1)   # 事件与状态同事务已在
            # 终态不可再取消
            ok2 = at.cancel_terminal(r1["row"]["task_id"],
                                      dict(_ev(2), type="task_cancelled",
                                            task_id=r1["row"]["task_id"]))
            self.assertFalse(ok2)
            self.assertEqual(es.count(r1["row"]["task_id"]), 1)   # 不重复落事件
            # running：置标志（边界生效语义）
            r2 = ts.create_or_reuse("乙", body_hash="h2")
            ts.transition(r2["row"]["task_id"], "running")
            self.assertEqual(ts.request_cancel(r2["row"]["task_id"]), "cancel_requested")
            self.assertTrue(ts.is_cancel_requested(r2["row"]["task_id"]))

    def test_dto_contract_shape(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            r = ts.create_or_reuse("问句", body_hash="h", client_request_id="cr-1")
            dto = task_dto(r["row"])
            self.assertEqual(dto["contract"], "commerce_m5/task_event@1")
            self.assertEqual(dto["state"], "queued")
            self.assertIsNone(dto["chain"])                       # queued 允许 null（00 规则）
            self.assertEqual(dto["client_request_id"], "cr-1")
            self.assertEqual(dto["progress"], {"node": "none", "last_seq": 0})
            self.assertNotIn("plan_fingerprint", dto)
            self.assertNotIn("error", dto)


class TestArtifactGuards(unittest.TestCase):
    def test_whitelist_and_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            task_dir = Path(td) / "ct_x"
            task_dir.mkdir()
            (task_dir / "report.md").write_text("# ok", encoding="utf-8")
            secret = Path(td) / "secret.txt"
            secret.write_text("s", encoding="utf-8")
            self.assertIsNotNone(ts.artifact_path(task_dir, "report.md"))
            self.assertIsNone(ts.artifact_path(task_dir, "../secret.txt"))
            self.assertIsNone(ts.artifact_path(task_dir, str(secret)))
            self.assertIsNone(ts.artifact_path(task_dir, "checkpoint.sqlite"))
            self.assertIsNone(ts.artifact_path(task_dir, "not_in_list.json"))
            self.assertIsNone(ts.artifact_path(task_dir, "sub/dir/report.md"))
            other_dir = Path(td) / "ct_y"
            other_dir.mkdir()
            self.assertIsNone(ts.artifact_path(other_dir, "report.md"))  # 跨任务


class TestCridAnchor(unittest.TestCase):
    """ROOT-M5-05-CRID-ANCHOR：任何被接受请求原子持久化 crid→首次 body_hash→task。"""

    def _bh(self, q: str) -> str:
        import hashlib
        return hashlib.sha256(q.strip().encode()).hexdigest()

    def test_b_alias_reuse_conflict_reuse_full_cycle(self):
        """C 复现序列反向断言：q1+A 创建；B 同 q1 → dedup 且 B 立即登记；
        B+q2 → 409（不再 created）；B 回 q1 → 复用原任务。"""
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            r1 = ts.create_or_reuse("q1", body_hash=self._bh("q1"), client_request_id="crid-A")
            self.assertEqual(r1["outcome"], "created")
            r2 = ts.create_or_reuse("q1", body_hash=self._bh("q1"), client_request_id="crid-B")
            self.assertEqual(r2["outcome"], "dedup_existing")
            self.assertIsNotNone(ts.find_by_request_id("crid-B"))  # B 立即登记（原缺口）
            self.assertEqual(ts.find_by_request_id("crid-B")["task_id"],
                              r1["row"]["task_id"])
            with self.assertRaises(ClientRequestIdConflict) as cm:
                ts.create_or_reuse("q2-different", body_hash=self._bh("q2-different"),
                                    client_request_id="crid-B")
            self.assertEqual(cm.exception.task_id, r1["row"]["task_id"])  # 指向首次绑定
            r4 = ts.create_or_reuse("q1", body_hash=self._bh("q1"), client_request_id="crid-B")
            self.assertEqual(r4["outcome"], "client_request_id_replay")
            self.assertEqual(r4["row"]["task_id"], r1["row"]["task_id"])
            # 原 crid A 不丢
            a = ts.find_by_request_id("crid-A")
            self.assertIsNotNone(a)
            self.assertEqual(a["task_id"], r1["row"]["task_id"])

    def test_concurrent_multiple_crids_same_norm_single_execution_anchor(self):
        """并发不同 crid 命中同 norm：恰一任务创建；每个 crid 都锚定到该任务；
        随后同 crid 异 body 恒 409 指向首次绑定（先到先绑，并发语义确定）。"""
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            outcomes: dict[str, str] = {}
            tids: dict[str, str] = {}
            lock = threading.Lock()

            def post(crid: str, q: str):
                r = ts.create_or_reuse(q, body_hash=self._bh(q), client_request_id=crid)
                with lock:
                    outcomes[crid] = r["outcome"]
                    tids[crid] = r["row"]["task_id"]

            threads = [threading.Thread(target=post, args=(c, "并发同问句X"))
                        for c in ("cr-1", "cr-2", "cr-3")]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(len(set(tids.values())), 1)          # 恰一任务
            created_n = sum(1 for o in outcomes.values() if o == "created")
            self.assertEqual(created_n, 1)                        # 并发同 norm 恰一 created
            self.assertEqual(len(outcomes), 3)                    # 三个 crid 全部登记成功
            for c in ("cr-1", "cr-2", "cr-3"):
                found = ts.find_by_request_id(c)
                self.assertIsNotNone(found)
                self.assertEqual(found["task_id"], tids[c])       # 锚定到同一任务
            # 串行补测：同 crid 异 body 恒 409 指向首次绑定；回原 body 恒复用
            with self.assertRaises(ClientRequestIdConflict) as cm:
                ts.create_or_reuse("并发异问句Y", body_hash=self._bh("并发异问句Y"),
                                    client_request_id="cr-1")
            self.assertEqual(cm.exception.task_id, tids["cr-1"])
            r_back = ts.create_or_reuse("并发同问句X", body_hash=self._bh("并发同问句X"),
                                         client_request_id="cr-1")
            self.assertEqual(r_back["outcome"], "client_request_id_replay")
            self.assertEqual(r_back["row"]["task_id"], tids["cr-1"])

    def test_failed_and_interrupted_still_dedup(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            r = ts.create_or_reuse("失败任务问句", body_hash="h1")
            tid = r["row"]["task_id"]
            ts.transition(tid, "running")
            ts.transition(tid, "failed", error={"code": "E", "message_masked": "m"})
            r2 = ts.create_or_reuse("失败任务问句", body_hash="h1")
            self.assertEqual(r2["outcome"], "dedup_existing")
            self.assertEqual(r2["row"]["task_id"], tid)  # failed 不复活/不重建
            r3 = ts.create_or_reuse("中断任务问句", body_hash="h2")
            ts.transition(r3["row"]["task_id"], "interrupted")
            r4 = ts.create_or_reuse("中断任务问句", body_hash="h3", client_request_id="cr-Z")
            self.assertEqual(r4["outcome"], "dedup_existing")
            self.assertEqual(ts.find_by_request_id("cr-Z")["task_id"],
                              r3["row"]["task_id"])  # interrupted 同样登记锚

    def test_alias_survives_reopen(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.sqlite"
            ts1 = TaskStore(p)
            r = ts1.create_or_reuse("重开保留问句", body_hash="h1", client_request_id="cr-K")
            ts2 = TaskStore(p)  # 跨连接重开
            found = ts2.find_by_request_id("cr-K")
            self.assertIsNotNone(found)
            self.assertEqual(found["task_id"], r["row"]["task_id"])
            with self.assertRaises(ClientRequestIdConflict):
                ts2.create_or_reuse("另一问句", body_hash="h2", client_request_id="cr-K")


class TestTerminalEventAtomicity(unittest.TestCase):
    """ROOT-M5-05-TERMINAL-EVENT-ATOMIC：状态+终态事件同事务；观察者不能只看到一半。"""

    def test_finish_task_atomic_state_and_event(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            es = EventStore(Path(td) / "e.sqlite")
            at = AtomicStore(Path(td) / "t.sqlite", Path(td) / "e.sqlite")
            r = ts.create_or_reuse("原子终态问句", body_hash="h1")
            tid = r["row"]["task_id"]
            ts.transition(tid, "running")
            ok, seq = at.finish_task(
                tid, to_state="succeeded",
                event={"contract": "commerce_m5/task_event@1", "event_id": "ce_" + "9" * 16,
                        "task_id": tid, "ts_utc": "t", "node": "lifecycle",
                        "type": "task_succeeded"},
                error=None, result_ref="r.json", plan_fingerprint="a" * 64)
            self.assertTrue(ok)
            # 状态落定的一刻事件必然已在（同事务）：立即读，无等待
            self.assertEqual(es.last_seq(tid), seq)
            self.assertEqual(es.query(tid, 0, 10)[-1]["type"], "task_succeeded")
            row = ts.get(tid)
            self.assertEqual(row["state"], "succeeded")
            self.assertEqual(row["progress_last_seq"], seq)
            self.assertEqual(row["result_ref"], "r.json")

    def test_observer_sees_state_then_event_immediately_hammer(self):
        """ hammered：多观察者循环读状态/事件——任何看到终态者必然立刻看到终态事件。"""
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            es = EventStore(Path(td) / "e.sqlite")
            at = AtomicStore(Path(td) / "t.sqlite", Path(td) / "e.sqlite")
            r = ts.create_or_reuse("锤击原子问句", body_hash="h1")
            tid = r["row"]["task_id"]
            ts.transition(tid, "running")
            stop = threading.Event()
            violations: list[str] = []
            barrier = threading.Barrier(4)

            def watcher():
                barrier.wait()
                while not stop.is_set():
                    row = ts.get(tid)
                    if row is not None and row["state"] == "succeeded":
                        last = es.last_seq(tid)
                        evs = es.query(tid, 0, 100)
                        if not evs or evs[-1]["type"] != "task_succeeded":
                            violations.append(f"terminal state without event at seq={last}")
                        return

            def finisher():
                barrier.wait()
                at.finish_task(
                    tid, to_state="succeeded",
                    event={"contract": "commerce_m5/task_event@1",
                            "event_id": "ce_" + "8" * 16, "task_id": tid, "ts_utc": "t",
                            "node": "lifecycle", "type": "task_succeeded"},
                    error=None, result_ref=None)

            ws = [threading.Thread(target=watcher) for _ in range(3)]
            ft = threading.Thread(target=finisher)
            for t in ws + [ft]:
                t.start()
            for t in ws + [ft]:
                t.join()
            stop.set()
            self.assertEqual(violations, [])
            self.assertEqual(es.last_seq(tid), 1)
            self.assertEqual([e["seq"] for e in es.query(tid, 0, 10)], [1])  # 无缺口无重复


if __name__ == "__main__":
    unittest.main()
