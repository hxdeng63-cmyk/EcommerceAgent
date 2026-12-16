# -*- coding: utf-8 -*-
"""M4 corpus 发布状态机离线单测（fixture 状态目录；advisory §7 T1/T2/T3/T4 语义）。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import m4_release as mr  # noqa: E402

D6_FIXTURE = {"active_data_version": "dv-test", "physical_db": "db-test"}


def _released(dirp: Path, seq: int = 1) -> None:
    mr.pointer_write(release_seq=seq, corpus_version="cv" * 16, d6_data_version="dv-test",
                     d6_physical_db="db-test", manifest_sha256="msha",
                     expected_counts={"text_rows": 2, "index_map_rows": 0,
                                       "view_rows_total": 10, "text_ready_rows": 2},
                     released_at="2026-12-04T12:00:00+08:00", release_dir=dirp)
    mr.gate_write("open", reason="released", release_dir=dirp, bound_release_seq=seq,
                  bound_manifest_sha256="msha", d6_data_version="dv-test")
    mr.journal_write("released", release_dir=dirp, extra={"release_seq": seq})


class TestReaderProtocol(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.dirp = Path(tempfile.mkdtemp(prefix="m4rel_"))

    def _expect_refused(self, fn, code):
        try:
            fn()
        except mr.ReleaseRefused as e:
            self.assertEqual(e.code, code, f"期望 {code} 实得 {e.code}: {e.detail}")
            return
        self.fail(f"未拒绝（期望 {code}）")

    def test_missing_files_refused(self):
        self._expect_refused(lambda: mr.read_corpus_state(self.dirp), "RELEASE_FILE_MISSING")

    def test_corrupt_pointer_refused(self):
        _released(self.dirp)
        (self.dirp / mr.POINTER_F).write_text("{broken", encoding="utf-8")
        self._expect_refused(lambda: mr.read_corpus_state(self.dirp), "RELEASE_FILE_CORRUPT")

    def test_happy_path_readable(self):
        _released(self.dirp)
        snap = mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE)
        self.assertEqual(snap["release_seq"], 1)
        self.assertEqual(snap["corpus_version"], "cv" * 16)

    def test_gate_closed_refused_t1(self):
        _released(self.dirp)
        mr.gate_write("closed", reason="load", release_dir=self.dirp)
        self._expect_refused(lambda: mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE),
                             "GATE_NOT_OPEN")

    def test_journal_switching_refused_t1(self):
        _released(self.dirp)
        mr.journal_write("switching", release_dir=self.dirp)
        self._expect_refused(lambda: mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE),
                             "JOURNAL_NOT_CLOSED")

    def test_binding_mismatch_refused_t2(self):
        _released(self.dirp, seq=2)
        mr.pointer_write(release_seq=3, corpus_version="zz" * 16, d6_data_version="dv-test",
                         d6_physical_db="db-test", manifest_sha256="m2",
                         expected_counts={}, released_at="t", release_dir=self.dirp)
        # gate 仍绑定 seq=2 / manifest msha，pointer 已到 seq=3 → 半旧半新
        self._expect_refused(lambda: mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE),
                             "M4_MIXED_STATE")

    def test_gate_manifest_binding_mismatch(self):
        _released(self.dirp)
        g = mr.gate_write("open", reason="x", release_dir=self.dirp, bound_release_seq=1,
                          bound_manifest_sha256="OTHER", d6_data_version="dv-test")
        self.assertEqual(g["bound_manifest_sha256"], "OTHER")
        self._expect_refused(lambda: mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE),
                             "M4_MIXED_STATE")

    def test_d6_dv_mismatch_refused(self):
        _released(self.dirp)
        self._expect_refused(
            lambda: mr.assert_corpus_readable(self.dirp,
                                               d6_snapshot={"active_data_version": "other",
                                                             "physical_db": "db-test"}),
            "D6_DV_MISMATCH")

    def test_tombstone_refused(self):
        mr.pointer_write(release_seq=5, corpus_version="cv" * 16, d6_data_version="dv-test",
                         d6_physical_db="db-test", manifest_sha256="m",
                         expected_counts={}, released_at="t", tombstone=True,
                         release_dir=self.dirp)
        mr.gate_write("open", reason="x", release_dir=self.dirp, bound_release_seq=5,
                      bound_manifest_sha256="m", d6_data_version="dv-test")
        mr.journal_write("rolled_back", release_dir=self.dirp, extra={"release_seq": 5})
        self._expect_refused(lambda: mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE),
                             "POINTER_TOMBSTONE")

    def test_before_after_drift_detected(self):
        _released(self.dirp)
        b = mr.corpus_snapshot(self.dirp)
        mr.pointer_write(release_seq=2, corpus_version="zz" * 16, d6_data_version="dv-test",
                         d6_physical_db="db-test", manifest_sha256="m2",
                         expected_counts={}, released_at="t2", release_dir=self.dirp)
        mr.gate_write("open", reason="released", release_dir=self.dirp, bound_release_seq=2,
                      bound_manifest_sha256="m2", d6_data_version="dv-test")
        a = mr.corpus_snapshot(self.dirp)
        self._expect_refused(lambda: mr.before_after_drift(b, a), "M4_STATE_DRIFT")
        mr.before_after_drift(b, b)  # 全等不抛

    def test_seq_monotonic_t3_aba(self):
        _released(self.dirp, seq=1)
        self._expect_refused(lambda: mr.enforce_seq_monotonic(1, self.dirp), "SEQ_NOT_MONOTONIC")
        self._expect_refused(lambda: mr.enforce_seq_monotonic(0, self.dirp), "SEQ_NOT_MONOTONIC")
        mr.enforce_seq_monotonic(2, self.dirp)  # 新 seq 放行
        b1 = mr.corpus_snapshot(self.dirp)
        mr.pointer_write(release_seq=2, corpus_version="zz" * 16, d6_data_version="dv-test",
                         d6_physical_db="db-test", manifest_sha256="m2",
                         expected_counts={}, released_at="t2", release_dir=self.dirp)
        mr.gate_write("open", reason="released", release_dir=self.dirp, bound_release_seq=2,
                      bound_manifest_sha256="m2", d6_data_version="dv-test")
        b2 = mr.corpus_snapshot(self.dirp)
        self.assertNotEqual(b1["pointer_sha256"], b2["pointer_sha256"])  # seq 进字节 → ABA 必漂移


if __name__ == "__main__":
    unittest.main()
