# -*- coding: utf-8 -*-
"""KB514B — services/knowledge_bundle_selector.py 单测（隔离 Temp sqlite；不打开任何 live conversation DB；零 DB/HTTP）。

覆盖：legacy 无记录会话（不落库）/ 持久重开 / 并发首 pin 仅一个成功 / 已 pin 忽略 requested / 显式 switch CAS /
rollback 回指历史 + expected seq ABA 拒绝 / 非法 conv id / 路径安全 / verify 缺省拒 kb514 / draft 不许 pin。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_knowledge_bundle_selector -v
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent.unified.contract import conversation_tasks_db_path  # noqa: E402
from knowledge_bundle_selector import (PinRefused, history, legacy_pin, pin_kb514, pin_sha256,  # noqa: E402
                                       read_pin, resolve_bundle_pin, rollback_bundle_pin, switch_bundle_pin)

H = "0123456789abcdef" * 4
CONV = "conv_" + "a" * 32
CONV2 = "conv_" + "b" * 32
LEGACY = {"dw": {"db": "commerce_dw_cand_gb1bc516f5a49_r01", "data_version": H.replace("0123", "b1bc")},
          "kb": {"namespace": "legacy", "kb_version": "commerce-m5-kb-v1", "release_seq": 4, "manifest_sha256": H},
          "index": {"index_version": H.replace("0123", "b80e"), "corpus_version": H.replace("0123", "9b66"), "dataset_id": "162c16d3d4de4b49b5b2ac6491170773"}}
KB514 = {"namespace": "kb514", "dw": {"db": "commerce_dw_cand_g514423729791", "data_version": H.replace("0123", "5144")},
         "kb": {"namespace": "kb514", "kb_version": "commerce-kb-514-v1", "release_seq": 1, "manifest_sha256": H.replace("0123", "aaaa")},
         "index": {"index_version": H.replace("0123", "b80e"), "corpus_version": H.replace("0123", "9b66"), "dataset_id": "162c16d3d4de4b49b5b2ac6491170773"}}


class _FakeReader:
    """verify 钩子的替身：模拟 reader.load_bundle 的 released/draft 判定（不读真实文件）。"""
    def __init__(self, released=True, manifest_sha=None):
        self.released, self.manifest_sha, self.calls = released, manifest_sha, 0

    def __call__(self, pin: dict) -> None:
        self.calls += 1
        if not self.released:
            raise PinRefused("DRAFT_NOT_READABLE", "verify: draft")
        if self.manifest_sha and pin["kb"]["manifest_sha256"] != self.manifest_sha:
            raise PinRefused("PIN_MANIFEST_MISMATCH", "verify: sha")


class TestSelector(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._mk_turns_db(CONV)                                   # 既有 unified_turns 表（模拟真实会话库）
        self._mk_turns_db(CONV2)

    def tearDown(self):
        self.tmp.cleanup()

    def _mk_turns_db(self, cid: str) -> Path:
        db = Path(conversation_tasks_db_path(self.root, cid))
        db.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db))
        conn.execute("CREATE TABLE IF NOT EXISTS unified_turns (turn_index INTEGER PRIMARY KEY, raw_question TEXT NOT NULL, created_at_utc TEXT)")
        conn.execute("INSERT INTO unified_turns(turn_index, raw_question, created_at_utc) VALUES(1,'q','t')")
        conn.commit(); conn.close()
        return db

    def _tables(self, cid: str) -> set[str]:
        db = Path(conversation_tasks_db_path(self.root, cid))
        conn = sqlite3.connect(str(db))
        t = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        n = conn.execute("SELECT COUNT(*) FROM unified_turns").fetchone()[0]
        conn.close()
        self.assertEqual(n, 1, "既有 unified_turns 行不得被改动")
        return t

    # ---------------- legacy / 无记录 ----------------
    def test_no_record_returns_legacy_unpersisted_and_writes_nothing(self):
        s = resolve_bundle_pin(CONV, self.root, requested=None, legacy=LEGACY)
        self.assertEqual(s["pin"]["namespace"], "legacy"); self.assertFalse(s["persisted"]); self.assertEqual(s["seq"], 0)
        self.assertEqual(s["pin"]["kb"]["release_seq"], 4)
        self.assertIsNone(read_pin(CONV, self.root))              # 未落库
        self.assertEqual(self._tables(CONV), {"unified_turns"})    # 未新增表

    def test_legacy_requires_disk_truth(self):
        with self.assertRaises(PinRefused) as c:
            resolve_bundle_pin(CONV, self.root, requested=None, legacy=None)
        self.assertEqual(c.exception.code, "LEGACY_PIN_REQUIRED")

    def test_kb514_requested_without_record_requires_pin_kb514(self):
        with self.assertRaises(PinRefused) as c:
            resolve_bundle_pin(CONV, self.root, requested="kb514", legacy=LEGACY)
        self.assertEqual(c.exception.code, "KB514_FIRST_PIN_REQUIRES_PIN_KB514")

    def test_requested_invalid(self):
        with self.assertRaises(PinRefused):
            resolve_bundle_pin(CONV, self.root, requested="whatever", legacy=LEGACY)

    # ---------------- 首 pin / 持久重开 / 并发 ----------------
    def test_first_pin_persists_and_reopen_recovers_same_snapshot(self):
        s = pin_kb514(CONV, self.root, pin=KB514, verify=_FakeReader())
        self.assertTrue(s["persisted"]); self.assertEqual(s["seq"], 1)
        self.assertEqual(s["pin_sha256"], pin_sha256(KB514))
        again = read_pin(CONV, self.root)                         # 新实例（重开）
        self.assertEqual(again["pin_sha256"], s["pin_sha256"]); self.assertEqual(again["seq"], 1)
        r = resolve_bundle_pin(CONV, self.root, requested="kb514")
        self.assertEqual(r["pin_sha256"], s["pin_sha256"]); self.assertFalse(r["requested_ignored"])
        self.assertIn("conversation_bundle", self._tables(CONV)); self.assertIn("conversation_bundle_history", self._tables(CONV))

    def test_first_pin_requires_verify_and_rejects_draft(self):
        with self.assertRaises(PinRefused) as c:
            pin_kb514(CONV, self.root, pin=KB514, verify=None)
        self.assertEqual(c.exception.code, "KB514_VERIFY_REQUIRED")
        with self.assertRaises(PinRefused) as c:
            pin_kb514(CONV, self.root, pin=KB514, verify=_FakeReader(released=False))
        self.assertEqual(c.exception.code, "DRAFT_NOT_READABLE")   # draft 不许 pin
        self.assertIsNone(read_pin(CONV, self.root))               # 拒绝后无副作用

    def test_concurrent_first_pin_only_one_wins(self):
        results, errs = [], []
        def worker(i):
            try:
                pin = json.loads(json.dumps(KB514)); pin["pinned_by_turn"] = i
                results.append(pin_kb514(CONV, self.root, pin=pin, verify=_FakeReader()))
            except Exception as e:
                errs.append(e)
        ts = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(len(results), 8); self.assertFalse(errs)
        firsts = [r for r in results if r.get("requested_ignored") is not True and r["seq"] == 1]
        self.assertEqual(len(firsts), 1, "恰一个首 pin 写入；其余返回既有")
        self.assertEqual(len({r["pin_sha256"] for r in results}), 1)
        self.assertEqual(len(history(CONV, self.root)), 1)          # 历史只 1 条

    def test_pinned_conversation_ignores_requested(self):
        pin_kb514(CONV, self.root, pin=KB514, verify=_FakeReader())
        r = resolve_bundle_pin(CONV, self.root, requested="legacy", legacy=LEGACY)
        self.assertTrue(r["requested_ignored"]); self.assertEqual(r["pin"]["namespace"], "kb514")   # 不静默覆盖

    # ---------------- switch / rollback / ABA ----------------
    def test_switch_cas_and_rollback(self):
        s1 = pin_kb514(CONV, self.root, pin=KB514, verify=_FakeReader())
        leg = legacy_pin(**LEGACY)
        with self.assertRaises(PinRefused) as c:                   # CAS：expected 错
            switch_bundle_pin(CONV, self.root, leg, expected_pin_sha256="f" * 64, reason="r")
        self.assertEqual(c.exception.code, "PIN_CAS_FAILED")
        s2 = switch_bundle_pin(CONV, self.root, leg, expected_pin_sha256=s1["pin_sha256"], reason="back to legacy")
        self.assertEqual(s2["seq"], 2); self.assertEqual(s2["pin"]["namespace"], "legacy")
        with self.assertRaises(PinRefused) as c:                   # ABA/并发：expected_current_seq 错
            rollback_bundle_pin(CONV, self.root, to_seq=1, expected_current_seq=1)
        self.assertEqual(c.exception.code, "PIN_CAS_FAILED")
        s3 = rollback_bundle_pin(CONV, self.root, to_seq=1, expected_current_seq=2, verify=_FakeReader())
        self.assertEqual(s3["seq"], 3); self.assertEqual(s3["pin"]["namespace"], "kb514")
        self.assertEqual(s3["pin_sha256"], s1["pin_sha256"])       # 回指历史 pin
        self.assertEqual([h["seq"] for h in history(CONV, self.root)], [1, 2, 3])   # 不删除任何记录
        with self.assertRaises(PinRefused) as c:
            rollback_bundle_pin(CONV, self.root, to_seq=9, expected_current_seq=3)
        self.assertEqual(c.exception.code, "ROLLBACK_TARGET_NOT_FOUND")

    def test_switch_to_kb514_requires_verify_and_reason(self):
        s1 = pin_kb514(CONV, self.root, pin=KB514, verify=_FakeReader())
        leg = legacy_pin(**LEGACY)
        with self.assertRaises(PinRefused) as c:
            switch_bundle_pin(CONV, self.root, leg, expected_pin_sha256=s1["pin_sha256"], reason="")
        self.assertEqual(c.exception.code, "REASON_REQUIRED")
        with self.assertRaises(PinRefused) as c:
            switch_bundle_pin(CONV2, self.root, KB514, expected_pin_sha256="0" * 64, reason="x")   # kb514：verify 先于 CAS（fail-closed 优先）
        self.assertEqual(c.exception.code, "KB514_VERIFY_REQUIRED")
        with self.assertRaises(PinRefused) as c:
            switch_bundle_pin(CONV2, self.root, legacy_pin(**LEGACY), expected_pin_sha256="0" * 64, reason="x")   # 无记录 → CAS 失败
        self.assertEqual(c.exception.code, "PIN_CAS_FAILED")

    def test_rollback_to_kb514_requires_verify_passing(self):
        pin_kb514(CONV, self.root, pin=KB514, verify=_FakeReader())
        switch_bundle_pin(CONV, self.root, legacy_pin(**LEGACY), expected_pin_sha256=pin_sha256(KB514), reason="r")
        with self.assertRaises(PinRefused) as c:
            rollback_bundle_pin(CONV, self.root, to_seq=1, expected_current_seq=2)        # 目标 kb514 须 verify
        self.assertEqual(c.exception.code, "KB514_VERIFY_REQUIRED")
        with self.assertRaises(PinRefused) as c:                                               # verify 失败（如 index 漂移/draft）
            rollback_bundle_pin(CONV, self.root, to_seq=1, expected_current_seq=2, verify=_FakeReader(released=False))
        self.assertEqual(c.exception.code, "DRAFT_NOT_READABLE")

    # ---------------- 校验 / 路径安全 ----------------
    def test_invalid_conversation_id_rejected_without_side_effect(self):
        for bad in ("../x", "conv_short", "conv_" + "g" * 32, "CONV_" + "a" * 32, "", "conv_" + "a" * 32 + "/.."):
            with self.subTest(bad=bad):
                with self.assertRaises((PinRefused, ValueError)):
                    read_pin(bad, self.root)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), sorted([CONV, CONV2]))   # 无新增目录

    def test_pin_shape_validation(self):
        for mutate in ({"namespace": "other"}, {"index": {}}, {"kb": {"kb_version": "x"}}):
            bad = json.loads(json.dumps(KB514)); bad.update(mutate)
            with self.assertRaises(PinRefused) as c:
                pin_kb514(CONV, self.root, pin=bad, verify=_FakeReader())
            self.assertEqual(c.exception.code, "PIN_SHAPE_INVALID")
        self.assertIsNone(read_pin(CONV, self.root))

    def test_missing_db_read_returns_none(self):
        self.assertEqual(read_pin("conv_" + "c" * 32, self.root), None)   # 无库=无记录

    def test_switch_expected_sha_must_be_64hex(self):
        pin_kb514(CONV, self.root, pin=KB514, verify=_FakeReader())
        with self.assertRaises(PinRefused) as c:
            switch_bundle_pin(CONV, self.root, legacy_pin(**LEGACY), expected_pin_sha256="zz", reason="r")
        self.assertEqual(c.exception.code, "EXPECTED_SHA_INVALID")


if __name__ == "__main__":
    unittest.main()
