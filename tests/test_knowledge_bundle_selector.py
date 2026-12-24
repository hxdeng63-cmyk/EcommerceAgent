"""KB514B revision2 — services/knowledge_bundle_selector.py 单测（隔离 Temp sqlite；不打开任何 live conversation DB；零 DB/HTTP）。

revision2 重点（root 首审 BLK-PIN-VERIFY-TUPLE + SQLite CAS 事务间隙）：
  - verify 返回值必须被消费：返回 dict 且 dw/kb/index 逐项 == pin；no-op / None / True / 缺字段 / 错 tuple → PIN_VERIFY_FAILED
  - 读回重验：pin_json 与 pin_sha256 不符 → PIN_STORE_CORRUPT（不返回坏快照）
  - 原子 CAS：两个独立进程、同一 expected 竞争 → 恰一胜（PIN_CAS_FAILED 另一），history/seq 无漏无重复；跨进程不靠进程内锁
  - legacy 零记录 / 并发首 pin / 已 pin 忽略 requested / switch CAS / rollback ABA / 非法 conv id / draft 不许 pin
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_knowledge_bundle_selector -v
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from knowledge_bundle_selector import (  # noqa: E402
    PinRefused,
    history,
    legacy_pin,
    pin_kb514,
    pin_sha256,
    read_pin,
    resolve_bundle_pin,
    rollback_bundle_pin,
    switch_bundle_pin,
)

from agent.unified.contract import conversation_tasks_db_path  # noqa: E402

H = "0123456789abcdef" * 4
CONV = "conv_" + "a" * 32
CONV2 = "conv_" + "b" * 32
LEGACY = {
    "dw": {"db": "commerce_dw_cand_gb1bc516f5a49_r01", "data_version": H.replace("0123", "b1bc")},
    "kb": {"namespace": "legacy", "kb_version": "commerce-m5-kb-v1", "release_seq": 4, "manifest_sha256": H},
    "index": {
        "index_version": H.replace("0123", "b80e"),
        "corpus_version": H.replace("0123", "9b66"),
        "dataset_id": "162c16d3d4de4b49b5b2ac6491170773",
    },
}
KB514 = {
    "namespace": "kb514",
    "dw": {
        "db": "commerce_dw_cand_g514423729791",
        "data_version": H.replace("0123", "5144"),
        "parent_manifest_path": "docs/x/manifest.json",
        "parent_manifest_sha256": H.replace("0123", "bba3"),
    },
    "kb": {
        "namespace": "kb514",
        "kb_version": "commerce-kb-514-v1",
        "release_seq": 1,
        "manifest_sha256": H.replace("0123", "aaaa"),
    },
    "index": {
        "index_version": H.replace("0123", "b80e"),
        "corpus_version": H.replace("0123", "9b66"),
        "dataset_id": "162c16d3d4de4b49b5b2ac6491170773",
    },
}


def _tuple_of(pin):
    """模拟产品 strong verifier 的返回：权威 tuple（dw/kb/index 三组字段）。"""
    return {
        "dw": {k: pin["dw"][k] for k in ("db", "data_version", "parent_manifest_path", "parent_manifest_sha256")},
        "kb": {k: pin["kb"][k] for k in ("namespace", "kb_version", "release_seq", "manifest_sha256")},
        "index": {k: pin["index"][k] for k in ("index_version", "corpus_version", "dataset_id")},
    }


class _Strong:
    """强校验替身：返回权威 tuple；released=False 模拟 draft/漂移（抛）。"""

    def __init__(self, released=True, mutate=None):
        self.released, self.mutate, self.calls = released, mutate, 0

    def __call__(self, pin: dict) -> dict:
        self.calls += 1
        if not self.released:
            raise PinRefused("DRAFT_NOT_READABLE", "verify: draft")
        t = _tuple_of(pin)
        if self.mutate:
            self.mutate(t)
        return t


class TestSelector(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._mk_turns_db(CONV)
        self._mk_turns_db(CONV2)

    def tearDown(self):
        self.tmp.cleanup()

    def _mk_turns_db(self, cid: str) -> Path:
        db = Path(conversation_tasks_db_path(self.root, cid))
        db.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS unified_turns (turn_index INTEGER PRIMARY KEY, raw_question TEXT NOT NULL, created_at_utc TEXT)"
        )
        conn.execute("INSERT INTO unified_turns(turn_index, raw_question, created_at_utc) VALUES(1,'q','t')")
        conn.commit()
        conn.close()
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
        self.assertEqual(s["pin"]["namespace"], "legacy")
        self.assertFalse(s["persisted"])
        self.assertEqual(s["seq"], 0)
        self.assertEqual(s["pin"]["kb"]["release_seq"], 4)
        self.assertIsNone(read_pin(CONV, self.root))
        self.assertEqual(self._tables(CONV), {"unified_turns"})

    def test_legacy_requires_disk_truth_and_kb514_needs_pin_kb514(self):
        with self.assertRaises(PinRefused) as c:
            resolve_bundle_pin(CONV, self.root, requested=None, legacy=None)
        self.assertEqual(c.exception.code, "LEGACY_PIN_REQUIRED")
        with self.assertRaises(PinRefused) as c:
            resolve_bundle_pin(CONV, self.root, requested="kb514", legacy=LEGACY)
        self.assertEqual(c.exception.code, "KB514_FIRST_PIN_REQUIRES_PIN_KB514")

    # ---------------- 首 pin / 持久重开 / 并发 ----------------
    def test_first_pin_persists_and_reopen_recovers_same_snapshot(self):
        s = pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        self.assertTrue(s["persisted"])
        self.assertEqual(s["seq"], 1)
        self.assertEqual(s["pin_sha256"], pin_sha256(KB514))
        again = read_pin(CONV, self.root)
        self.assertEqual(again["pin_sha256"], s["pin_sha256"])
        r = resolve_bundle_pin(CONV, self.root, requested="kb514")
        self.assertEqual(r["pin_sha256"], s["pin_sha256"])
        self.assertFalse(r["requested_ignored"])
        self.assertIn("conversation_bundle", self._tables(CONV))
        self.assertIn("conversation_bundle_history", self._tables(CONV))

    def test_verify_return_value_is_consumed(self):
        """no-op / None / True / 缺字段 / 错 tuple 一律拒；正确 tuple 放行。"""

        def pin_kb514_ok(v):
            return lambda: pin_kb514(CONV, self.root, pin=KB514, verify=v)

        for bad, why in (
            (lambda p: None, "no-op 返回 None"),
            (lambda p: True, "返回 True"),
            (lambda p: {}, "缺组"),
            (lambda p: _tuple_of(p) | {"index": {"index_version": p["index"]["index_version"]}}, "index 缺字段"),
            (lambda p: {**_tuple_of(p), "dw": {**_tuple_of(p)["dw"], "db": "commerce_dw_WRONG"}}, "dw.db 错"),
            (
                lambda p: {**_tuple_of(p), "index": {**_tuple_of(p)["index"], "dataset_id": "ds-wrong"}},
                "index.dataset 错",
            ),
            (lambda p: {**_tuple_of(p), "kb": {**_tuple_of(p)["kb"], "manifest_sha256": "f" * 64}}, "kb.sha 错"),
        ):
            with self.subTest(why=why), self.assertRaises(PinRefused) as c:
                pin_kb514_ok(bad)()
            self.assertEqual(c.exception.code, "PIN_VERIFY_FAILED", why)
        with self.assertRaises(PinRefused) as c:
            pin_kb514_ok(None)()
        self.assertEqual(c.exception.code, "KB514_VERIFY_REQUIRED")
        self.assertIsNone(read_pin(CONV, self.root))  # 全部拒绝后无副作用
        s = pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        self.assertEqual(s["seq"], 1)

    def test_first_pin_requires_verify_and_rejects_draft(self):
        with self.assertRaises(PinRefused) as c:
            pin_kb514(CONV, self.root, pin=KB514, verify=None)
        self.assertEqual(c.exception.code, "KB514_VERIFY_REQUIRED")
        with self.assertRaises(PinRefused) as c:
            pin_kb514(CONV, self.root, pin=KB514, verify=_Strong(released=False))
        self.assertEqual(c.exception.code, "PIN_VERIFY_FAILED")
        self.assertIn("DRAFT_NOT_READABLE", c.exception.detail)
        self.assertIsNone(read_pin(CONV, self.root))

    def test_concurrent_first_pin_only_one_wins(self):
        results, errs = [], []

        def worker(i):
            try:
                pin = json.loads(json.dumps(KB514))
                pin["pinned_by_turn"] = i
                results.append(pin_kb514(CONV, self.root, pin=pin, verify=_Strong()))
            except Exception as e:
                errs.append(e)

        ts = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(results), 8)
        self.assertFalse(errs)
        firsts = [r for r in results if r.get("requested_ignored") is not True and r["seq"] == 1]
        self.assertEqual(len(firsts), 1)
        self.assertEqual(len({r["pin_sha256"] for r in results}), 1)
        self.assertEqual(len(history(CONV, self.root)), 1)

    def test_pinned_conversation_ignores_requested(self):
        pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        r = resolve_bundle_pin(CONV, self.root, requested="legacy", legacy=LEGACY)
        self.assertTrue(r["requested_ignored"])
        self.assertEqual(r["pin"]["namespace"], "kb514")

    # ---------------- 读回重验 ----------------
    def test_read_pin_detects_store_corruption(self):
        pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        db = Path(conversation_tasks_db_path(self.root, CONV))
        conn = sqlite3.connect(str(db))
        conn.execute(
            "UPDATE conversation_bundle SET pin_json=? WHERE conversation_id=?",
            (json.dumps({"namespace": "kb514", "tampered": True}), CONV),
        )
        conn.commit()
        conn.close()
        for fn in (
            lambda: read_pin(CONV, self.root),
            lambda: resolve_bundle_pin(CONV, self.root, requested="kb514", legacy=LEGACY),
        ):
            with self.assertRaises(PinRefused) as c:
                fn()
            self.assertEqual(c.exception.code, "PIN_STORE_CORRUPT")

    def test_resolve_reverifies_tuple_each_turn(self):
        """已 pin 会话每 Turn（verify 给出时）重验 tuple：权威漂移（如 index 换版）→ 拒，不悄悄换数据。"""
        pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        s = resolve_bundle_pin(CONV, self.root, requested="kb514", verify=_Strong())
        self.assertEqual(s["pin"]["namespace"], "kb514")

        def drifted(pin):
            return {**_tuple_of(pin), "index": {**_tuple_of(pin)["index"], "dataset_id": "ds-NEW"}}

        with self.assertRaises(PinRefused) as c:
            resolve_bundle_pin(CONV, self.root, requested="kb514", verify=drifted)
        self.assertEqual(c.exception.code, "PIN_VERIFY_FAILED")

    # ---------------- switch / rollback / ABA ----------------
    def test_switch_cas_and_rollback(self):
        s1 = pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        leg = legacy_pin(**LEGACY)
        with self.assertRaises(PinRefused) as c:
            switch_bundle_pin(CONV, self.root, leg, expected_pin_sha256="f" * 64, reason="r")
        self.assertEqual(c.exception.code, "PIN_CAS_FAILED")
        s2 = switch_bundle_pin(CONV, self.root, leg, expected_pin_sha256=s1["pin_sha256"], reason="back to legacy")
        self.assertEqual(s2["seq"], 2)
        self.assertEqual(s2["pin"]["namespace"], "legacy")
        with self.assertRaises(PinRefused) as c:  # 目标 kb514：verify 先于 CAS（fail-closed 优先）
            rollback_bundle_pin(CONV, self.root, to_seq=1, expected_current_seq=1)
        self.assertEqual(c.exception.code, "KB514_VERIFY_REQUIRED")
        with self.assertRaises(PinRefused) as c:  # ABA/并发：expected_current_seq 错（verify 给出）→ 事务内 CAS 拒
            rollback_bundle_pin(CONV, self.root, to_seq=1, expected_current_seq=1, verify=_Strong())
        self.assertEqual(c.exception.code, "PIN_CAS_FAILED")
        s3 = rollback_bundle_pin(CONV, self.root, to_seq=1, expected_current_seq=2, verify=_Strong())
        self.assertEqual(s3["seq"], 3)
        self.assertEqual(s3["pin_sha256"], s1["pin_sha256"])
        self.assertEqual([h["seq"] for h in history(CONV, self.root)], [1, 2, 3])
        with self.assertRaises(PinRefused) as c:
            rollback_bundle_pin(CONV, self.root, to_seq=9, expected_current_seq=3)
        self.assertEqual(c.exception.code, "ROLLBACK_TARGET_NOT_FOUND")

    def test_switch_to_kb514_requires_verify_and_reason(self):
        s1 = pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        leg = legacy_pin(**LEGACY)
        with self.assertRaises(PinRefused) as c:
            switch_bundle_pin(CONV, self.root, leg, expected_pin_sha256=s1["pin_sha256"], reason="")
        self.assertEqual(c.exception.code, "REASON_REQUIRED")
        with self.assertRaises(PinRefused) as c:
            switch_bundle_pin(CONV2, self.root, KB514, expected_pin_sha256="0" * 64, reason="x")  # verify 先于 CAS
        self.assertEqual(c.exception.code, "KB514_VERIFY_REQUIRED")
        with self.assertRaises(PinRefused) as c:
            switch_bundle_pin(CONV2, self.root, legacy_pin(**LEGACY), expected_pin_sha256="0" * 64, reason="x")
        self.assertEqual(c.exception.code, "PIN_CAS_FAILED")
        switch_bundle_pin(CONV, self.root, leg, expected_pin_sha256=s1["pin_sha256"], reason="to legacy")
        with self.assertRaises(PinRefused) as c:  # 切回 kb514：verify 错 tuple → 拒，不改状态
            switch_bundle_pin(
                CONV,
                self.root,
                KB514,
                expected_pin_sha256=pin_sha256(leg),
                reason="x",
                verify=lambda p: {**_tuple_of(p), "dw": {**_tuple_of(p)["dw"], "db": "commerce_dw_WRONG"}},
            )
        self.assertEqual(c.exception.code, "PIN_VERIFY_FAILED")
        self.assertEqual(read_pin(CONV, self.root)["pin"]["namespace"], "legacy")

    def test_rollback_to_kb514_requires_verify_passing(self):
        pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        switch_bundle_pin(CONV, self.root, legacy_pin(**LEGACY), expected_pin_sha256=pin_sha256(KB514), reason="r")
        with self.assertRaises(PinRefused) as c:
            rollback_bundle_pin(CONV, self.root, to_seq=1, expected_current_seq=2)
        self.assertEqual(c.exception.code, "KB514_VERIFY_REQUIRED")
        with self.assertRaises(PinRefused) as c:
            rollback_bundle_pin(CONV, self.root, to_seq=1, expected_current_seq=2, verify=_Strong(released=False))
        self.assertEqual(c.exception.code, "PIN_VERIFY_FAILED")

    # ---------------- 原子 CAS：跨进程（独立连接/独立进程，不靠进程内锁） ----------------
    _WORKER = r"""
import sys, json, os, time
sys.path.insert(0, r"%(repo)s"); sys.path.insert(0, r"%(repo)s\services")
from knowledge_bundle_selector import switch_bundle_pin, rollback_bundle_pin, pin_kb514, PinRefused
barrier, ready, root, conv, expected, newpin = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]
open(ready, "w").close()
while not os.path.exists(barrier):      # 有界等待：主进程在两 worker 均 ready 后放行
    time.sleep(0.005)
try:
    r = switch_bundle_pin(conv, root, json.loads(newpin), expected_pin_sha256=expected, reason="race")
    print(json.dumps({"ok": True, "seq": r["seq"], "sha": r["pin_sha256"]}))
except PinRefused as e:
    print(json.dumps({"ok": False, "code": e.code}))
"""

    def test_cross_process_switch_cas_exactly_one_winner(self):
        s1 = pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        leg = legacy_pin(**LEGACY)
        leg2 = dict(leg, pinned_by_turn=7)
        wdir = self.root / "_race"
        wdir.mkdir()
        (wdir / "worker.py").write_text(self._WORKER % {"repo": str(REPO)}, encoding="utf-8")
        ready = [wdir / f"ready{i}" for i in range(2)]

        def cmd(i, pin):
            return [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(wdir / "worker.py"),
                str(wdir / "barrier"),
                str(ready[i]),
                str(self.root),
                CONV,
                s1["pin_sha256"],
                json.dumps(pin),
            ]

        procs = [
            subprocess.Popen(cmd(0, leg), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8"),
            subprocess.Popen(cmd(1, leg2), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8"),
        ]
        for _ in range(2000):  # 有界屏障：两进程均 ready 后同时放行
            if all(p.exists() for p in ready):
                break
            time.sleep(0.005)
        else:
            self.fail("workers not ready")
        (wdir / "barrier").write_text("go")
        outs = []
        for p in procs:
            o, e = p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0, e)
            outs.append(json.loads(o.strip().splitlines()[-1]))
        winners = [o for o in outs if o["ok"]]
        losers = [o for o in outs if not o["ok"]]
        self.assertEqual(len(winners), 1, outs)
        self.assertEqual(len(losers), 1, outs)
        self.assertEqual(losers[0]["code"], "PIN_CAS_FAILED")
        self.assertEqual(winners[0]["seq"], 2)
        h = history(CONV, self.root)
        self.assertEqual([x["seq"] for x in h], [1, 2])  # 无漏无重复
        self.assertEqual(h[1]["pin_sha256"], winners[0]["sha"])
        self.assertEqual(read_pin(CONV, self.root)["seq"], 2)

    def test_cross_process_rollback_cas_exactly_one_winner(self):
        pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        switch_bundle_pin(CONV, self.root, legacy_pin(**LEGACY), expected_pin_sha256=pin_sha256(KB514), reason="r")
        wdir = self.root / "_race2"
        wdir.mkdir()
        (wdir / "worker.py").write_text(
            self._WORKER.replace(
                'r = switch_bundle_pin(conv, root, json.loads(newpin), expected_pin_sha256=expected, reason="race")',
                "r = rollback_bundle_pin(conv, root, to_seq=1, expected_current_seq=2, verify=lambda p: {'dw': {k: p['dw'][k] for k in ('db','data_version','parent_manifest_path','parent_manifest_sha256')}, 'kb': {k: p['kb'][k] for k in ('namespace','kb_version','release_seq','manifest_sha256')}, 'index': {k: p['index'][k] for k in ('index_version','corpus_version','dataset_id')}})",
            )
            % {"repo": str(REPO)},
            encoding="utf-8",
        )
        ready = [wdir / f"ready{i}" for i in range(2)]

        def cmd(i):
            return [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(wdir / "worker.py"),
                str(wdir / "barrier"),
                str(ready[i]),
                str(self.root),
                CONV,
                "unused",
                "{}",
            ]

        procs = [
            subprocess.Popen(cmd(i), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            for i in range(2)
        ]
        for _ in range(2000):
            if all(p.exists() for p in ready):
                break
            time.sleep(0.005)
        else:
            self.fail("workers not ready")
        (wdir / "barrier").write_text("go")
        outs = []
        for p in procs:
            o, e = p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0, e)
            outs.append(json.loads(o.strip().splitlines()[-1]))
        self.assertEqual(len([o for o in outs if o["ok"]]), 1, outs)
        self.assertEqual([o for o in outs if not o["ok"]][0]["code"], "PIN_CAS_FAILED")
        self.assertEqual([x["seq"] for x in history(CONV, self.root)], [1, 2, 3])

    def test_concurrent_first_pin_cross_process(self):
        wdir = self.root / "_race3"
        wdir.mkdir()
        src = self._WORKER.replace(
            'switch_bundle_pin(conv, root, json.loads(newpin), expected_pin_sha256=expected, reason="race")',
            "pin_kb514(conv, root, pin=json.loads(newpin), verify=lambda p: {'dw': {k: p['dw'][k] for k in ('db','data_version','parent_manifest_path','parent_manifest_sha256')}, 'kb': {k: p['kb'][k] for k in ('namespace','kb_version','release_seq','manifest_sha256')}, 'index': {k: p['index'][k] for k in ('index_version','corpus_version','dataset_id')}})",
        ) % {"repo": str(REPO)}
        (wdir / "worker.py").write_text(src, encoding="utf-8")
        ready = [wdir / f"ready{i}" for i in range(2)]

        def cmd(i):
            return [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(wdir / "worker.py"),
                str(wdir / "barrier"),
                str(ready[i]),
                str(self.root),
                CONV2,
                "unused",
                json.dumps(KB514),
            ]

        procs = [
            subprocess.Popen(cmd(i), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            for i in range(2)
        ]
        for _ in range(2000):
            if all(p.exists() for p in ready):
                break
            time.sleep(0.005)
        else:
            self.fail("workers not ready")
        (wdir / "barrier").write_text("go")
        outs = []
        for p in procs:
            o, e = p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0, e)
            outs.append(json.loads(o.strip().splitlines()[-1]))
        self.assertTrue(all(o["ok"] for o in outs), outs)
        self.assertEqual(len(history(CONV2, self.root)), 1)  # 恰一条历史
        self.assertEqual(read_pin(CONV2, self.root)["seq"], 1)

    # ---------------- 校验 / 路径安全 ----------------
    def test_invalid_conversation_id_rejected_without_side_effect(self):
        for bad in ("../x", "conv_short", "conv_" + "g" * 32, "CONV_" + "a" * 32, "", "conv_" + "a" * 32 + "/.."):
            with self.subTest(bad=bad):
                with self.assertRaises((PinRefused, ValueError)):
                    read_pin(bad, self.root)
        self.assertEqual(sorted(p.name for p in self.root.iterdir() if p.is_dir()), sorted([CONV, CONV2]))

    def test_pin_shape_validation(self):
        for mutate in (
            {"namespace": "other"},
            {"index": {}},
            {"kb": {"kb_version": "x"}},
            {"kb": {"kb_version": "v", "release_seq": 0, "manifest_sha256": H}},
            {"kb": {"kb_version": "v", "release_seq": True, "manifest_sha256": H}},
        ):
            bad = json.loads(json.dumps(KB514))
            bad.update(mutate)
            with self.assertRaises(PinRefused) as c:
                pin_kb514(CONV, self.root, pin=bad, verify=_Strong())
            self.assertEqual(c.exception.code, "PIN_SHAPE_INVALID")
        self.assertIsNone(read_pin(CONV, self.root))

    def test_missing_db_read_returns_none_and_expected_sha_shape(self):
        self.assertEqual(read_pin("conv_" + "c" * 32, self.root), None)
        pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        with self.assertRaises(PinRefused) as c:
            switch_bundle_pin(CONV, self.root, legacy_pin(**LEGACY), expected_pin_sha256="zz", reason="r")
        self.assertEqual(c.exception.code, "EXPECTED_SHA_INVALID")


class TestLegacyFirstPinNarrow(unittest.TestCase):
    """MC-07F：selector 窄 legacy 首 pin API（F-OLD-UNPINNED）——复用同一 BEGIN IMMEDIATE CAS/schema/hashes；
    仅接受 legacy（kb514 一律拒，不绕 pin_kb514 强校验）；已有记录 → 返回既有不覆盖；只写 bundle/history。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _legacy_pin(self):
        return legacy_pin(dw=LEGACY["dw"], kb=LEGACY["kb"], index=LEGACY["index"])

    def test_first_pin_persists_and_second_returns_existing(self):
        from knowledge_bundle_selector import history, pin_legacy_first, read_pin

        r = pin_legacy_first(CONV, self.root, pin=self._legacy_pin())
        self.assertEqual((r["seq"], r["persisted"]), (1, True))
        self.assertEqual(r["pin"]["namespace"], "legacy")
        r2 = pin_legacy_first(CONV, self.root, pin=self._legacy_pin())
        self.assertEqual(r2["seq"], 1)
        self.assertTrue(r2.get("requested_ignored"))  # 既有记录不覆盖
        self.assertEqual(len(history(CONV, self.root)), 1)
        self.assertEqual(read_pin(CONV, self.root)["pin_sha256"], r["pin_sha256"])

    def test_kb514_namespace_rejected_by_narrow_api(self):
        from knowledge_bundle_selector import pin_legacy_first

        with self.assertRaises(PinRefused) as c:
            pin_legacy_first(CONV, self.root, pin=dict(KB514))
        self.assertEqual(c.exception.code, "PIN_NAMESPACE_INVALID")
        self.assertIsNone(__import__("knowledge_bundle_selector").read_pin(CONV, self.root))  # 零写入

    def test_concurrent_legacy_first_pin_only_one_record(self):
        from knowledge_bundle_selector import history, pin_legacy_first

        res = []

        def run():
            res.append(pin_legacy_first(CONV, self.root, pin=self._legacy_pin()))

        ts = [threading.Thread(target=run) for _ in range(2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertTrue(all(r["seq"] == 1 for r in res))
        self.assertEqual(len(history(CONV, self.root)), 1)

    def test_does_not_touch_existing_kb514_pin(self):
        from knowledge_bundle_selector import pin_legacy_first

        pin_kb514(CONV, self.root, pin=KB514, verify=_Strong())
        r = pin_legacy_first(CONV, self.root, pin=self._legacy_pin())
        self.assertTrue(r.get("requested_ignored"))
        self.assertEqual(r["pin"]["namespace"], "kb514")  # 已 pin 恒原 tuple


if __name__ == "__main__":
    unittest.main()
