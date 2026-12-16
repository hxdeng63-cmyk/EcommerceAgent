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
            r1 = ts.create_or_reuse("甲", body_hash="h1")
            r2 = ts.create_or_reuse("乙", body_hash="h2")
            ts.transition(r1["row"]["task_id"], "running")
            affected = ts.mark_interrupted_on_startup(note_masked="restart")
            self.assertEqual(sorted(affected), sorted([r1["row"]["task_id"],
                                                        r2["row"]["task_id"]]))
            self.assertEqual(ts.get(r1["row"]["task_id"])["state"], "interrupted")
            self.assertEqual(ts.get(r2["row"]["task_id"])["state"], "interrupted")
            # 再次恢复幂等（无遗留）
            self.assertEqual(ts.mark_interrupted_on_startup(note_masked="restart2"), [])

    def test_terminal_never_regresses(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            r = ts.create_or_reuse("甲", body_hash="h1")
            tid = r["row"]["task_id"]
            self.assertTrue(ts.transition(tid, "running"))
            self.assertTrue(ts.transition(tid, "succeeded", result_ref="r"))
            self.assertFalse(ts.transition(tid, "running"))       # 终态不可为源
            self.assertFalse(ts.transition(tid, "failed"))
            self.assertEqual(ts.get(tid)["state"], "succeeded")

    def test_cancel_states(self):
        with tempfile.TemporaryDirectory() as td:
            ts = TaskStore(Path(td) / "t.sqlite")
            r1 = ts.create_or_reuse("甲", body_hash="h1")          # queued
            self.assertEqual(ts.request_cancel(r1["row"]["task_id"]), "cancelled")
            self.assertEqual(ts.get(r1["row"]["task_id"])["state"], "cancelled")
            self.assertEqual(ts.request_cancel(r1["row"]["task_id"]), "terminal")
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


if __name__ == "__main__":
    unittest.main()
