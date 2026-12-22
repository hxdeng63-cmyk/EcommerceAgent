"""M4 corpus 发布状态机离线单测（fixture 状态目录；advisory §7 T1/T2/T3/T4 语义）。

v2（M4-04）：fixture 供给合法归档 manifest（NB02/NB03 读侧自证生效）；
新增归档漂移/单点 corpus_version 漂移/文件名绑定负控。v1 原字节已归档 superseded_M4-03/。
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import m4_release as mr  # noqa: E402

D6_FIXTURE = {"active_data_version": "dv-test", "physical_db": "db-test"}
IDENTITY = {"k1": "v1", "records": [1, 2, 3]}
IDENTITY2 = {"k1": "v2", "records": [4]}
# corpus_version 必须 = identity 内容 hash（归档自证链要求），64hex 由派生保证
CV = mr.canonical_content_sha256(IDENTITY)
CV2 = mr.canonical_content_sha256(IDENTITY2)
MSHA = "b" * 64  # 占位（实际 pointer 用归档字节实算 sha）


def _archive_bytes(cv: str = CV, identity=None) -> tuple[str, str]:
    """返回 (filename, bytes-text) 使 bytes sha 可求；调用方把 pointer.manifest_sha256 设为实际 sha。"""
    ident = identity if identity is not None else IDENTITY
    body = json.dumps({"corpus_version": cv, "identity": ident}, ensure_ascii=False, separators=(",", ":"))
    name = f"corpus__{cv[:8]}.json"
    return name, body


def _released(
    dirp: Path,
    seq: int = 1,
    cv: str = CV,
    msha: str | None = None,
    tombstone: bool = False,
    bind_cv: str | None = "match",
) -> str:
    """构建合法 released 状态（含归档 fixture）；返回实际归档字节 sha。"""
    name, body = _archive_bytes(cv)
    (dirp / "manifests").mkdir(parents=True, exist_ok=True)
    (dirp / "manifests" / name).write_text(body, encoding="utf-8")
    got_sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
    msha_use = msha or got_sha
    mr.pointer_write(
        release_seq=seq,
        corpus_version=cv,
        d6_data_version="dv-test",
        d6_physical_db="db-test",
        manifest_sha256=msha_use,
        expected_counts={"text_rows": 2, "index_map_rows": 0, "view_rows_total": 10, "text_ready_rows": 2},
        released_at="2026-12-04T12:00:00+08:00",
        tombstone=tombstone,
        release_dir=dirp,
    )
    mr.gate_write(
        "open",
        reason="released",
        release_dir=dirp,
        bound_release_seq=seq,
        bound_manifest_sha256=msha_use,
        bound_corpus_version=(cv if bind_cv == "match" else bind_cv),
        d6_data_version="dv-test",
    )
    mr.journal_write("released", release_dir=dirp, extra={"release_seq": seq})
    return got_sha


class TestReaderProtocol(unittest.TestCase):
    def setUp(self):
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
        (self.dirp / mr._FILES["corpus"]["pointer"]).write_text("{broken", encoding="utf-8")
        self._expect_refused(lambda: mr.read_corpus_state(self.dirp), "RELEASE_FILE_CORRUPT")

    def test_happy_path_readable(self):
        _released(self.dirp)
        snap = mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE)
        self.assertEqual(snap["release_seq"], 1)
        self.assertEqual(snap["corpus_version"], CV)

    def test_archive_drift_refused_nb02(self):
        _released(self.dirp)
        name, _ = _archive_bytes(CV)
        p = self.dirp / "manifests" / name
        tampered = json.loads(p.read_text(encoding="utf-8"))
        tampered["identity"]["k1"] = "tampered"  # 内容漂移 ⇒ 字节 sha 不再等于 pointer 值
        p.write_text(json.dumps(tampered, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        self._expect_refused(lambda: mr.read_corpus_state(self.dirp), "ARCHIVE_MANIFEST_DRIFT")

    def test_archive_missing_refused_nb02(self):
        _released(self.dirp)
        (self.dirp / "manifests" / f"corpus__{CV[:8]}.json").unlink()
        self._expect_refused(lambda: mr.read_corpus_state(self.dirp), "ARCHIVE_MANIFEST_MISSING")

    def test_pointer_corpus_version_single_point_drift_refused_nb03(self):
        _released(self.dirp, bind_cv=None)  # legacy gate（无 bound_corpus_version）→ 经归档链拒
        pp = self.dirp / mr._FILES["corpus"]["pointer"]
        obj = json.loads(pp.read_text(encoding="utf-8"))
        obj["corpus_version"] = "0" * 64  # 单点漂移
        pp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        # 归档文件名前缀绑定 corpus_version[:8] → 文件缺失即拒（单点漂移必拒）
        self._expect_refused(lambda: mr.read_corpus_state(self.dirp), "ARCHIVE_MANIFEST_MISSING")

    def test_archive_identity_hash_mismatch_nb02(self):
        # 归档内 corpus_version/identity 不自洽：identity 改了但 corpus_version 未变
        cv_bad = mr.canonical_content_sha256({"other": 1})
        name, body = _archive_bytes(cv_bad, identity={"other": 1})
        # 篡改 identity 但保持声明的 corpus_version（identity hash 不再自证）
        obj = json.loads(body)
        obj["identity"] = {"other": 2}
        (self.dirp / "manifests").mkdir(parents=True, exist_ok=True)
        p = self.dirp / "manifests" / name
        p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        mr.pointer_write(
            release_seq=1,
            corpus_version=cv_bad,
            d6_data_version="dv-test",
            d6_physical_db="db-test",
            manifest_sha256=got,
            expected_counts={},
            released_at="t",
            release_dir=self.dirp,
        )
        mr.gate_write(
            "open",
            reason="x",
            release_dir=self.dirp,
            bound_release_seq=1,
            bound_manifest_sha256=got,
            bound_corpus_version=cv_bad,
            d6_data_version="dv-test",
        )
        mr.journal_write("released", release_dir=self.dirp, extra={"release_seq": 1})
        self._expect_refused(lambda: mr.read_corpus_state(self.dirp), "ARCHIVE_IDENTITY_HASH_MISMATCH")

    def test_gate_corpus_version_binding_mismatch_nb03(self):
        _released(self.dirp, bind_cv="0" * 64)  # gate 显式绑定另一 corpus_version
        self._expect_refused(lambda: mr.read_corpus_state(self.dirp), "M4_MIXED_STATE")

    def test_gate_legacy_without_binding_still_selfproved_nb03(self):
        # 03 形态 gate（无 bound_corpus_version）→ 归档链自证放行
        _released(self.dirp, bind_cv=None)
        g = json.loads((self.dirp / mr._FILES["corpus"]["gate"]).read_text(encoding="utf-8"))
        self.assertIsNone(g["bound_corpus_version"])
        snap = mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE)
        self.assertEqual(snap["corpus_version"], CV)

    def test_gate_closed_refused_t1(self):
        _released(self.dirp)
        mr.gate_write("closed", reason="load", release_dir=self.dirp)
        self._expect_refused(lambda: mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE), "GATE_NOT_OPEN")

    def test_journal_switching_refused_t1(self):
        _released(self.dirp)
        mr.journal_write("switching", release_dir=self.dirp)
        self._expect_refused(lambda: mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE), "JOURNAL_NOT_CLOSED")

    def test_binding_mismatch_refused_t2(self):
        _released(self.dirp, seq=2)
        name, body = _archive_bytes(CV2, identity=IDENTITY2)
        (self.dirp / "manifests" / name).write_text(body, encoding="utf-8")
        sha2 = hashlib.sha256(body.encode("utf-8")).hexdigest()
        mr.pointer_write(
            release_seq=3,
            corpus_version=CV2,
            d6_data_version="dv-test",
            d6_physical_db="db-test",
            manifest_sha256=sha2,
            expected_counts={},
            released_at="t",
            release_dir=self.dirp,
        )
        # gate 仍绑定 seq=2 / manifest=MSHA，pointer 已到 seq=3 → 半旧半新
        self._expect_refused(lambda: mr.read_corpus_state(self.dirp), "M4_MIXED_STATE")

    def test_d6_dv_mismatch_refused(self):
        _released(self.dirp)
        self._expect_refused(
            lambda: mr.assert_corpus_readable(
                self.dirp, d6_snapshot={"active_data_version": "other", "physical_db": "db-test"}
            ),
            "D6_DV_MISMATCH",
        )

    def test_tombstone_refused(self):
        _released(self.dirp, seq=5, tombstone=True)
        self._expect_refused(lambda: mr.assert_corpus_readable(self.dirp, d6_snapshot=D6_FIXTURE), "POINTER_TOMBSTONE")

    def test_before_after_drift_detected(self):
        _released(self.dirp)
        b = mr.corpus_snapshot(self.dirp)
        name, body = _archive_bytes(CV2, identity=IDENTITY2)
        (self.dirp / "manifests" / name).write_text(body, encoding="utf-8")
        sha2 = hashlib.sha256(body.encode("utf-8")).hexdigest()
        mr.pointer_write(
            release_seq=2,
            corpus_version=CV2,
            d6_data_version="dv-test",
            d6_physical_db="db-test",
            manifest_sha256=sha2,
            expected_counts={},
            released_at="t2",
            release_dir=self.dirp,
        )
        mr.gate_write(
            "open",
            reason="released",
            release_dir=self.dirp,
            bound_release_seq=2,
            bound_manifest_sha256=sha2,
            bound_corpus_version=CV2,
            d6_data_version="dv-test",
        )
        a = mr.corpus_snapshot(self.dirp)
        self._expect_refused(lambda: mr.before_after_drift(b, a), "M4_STATE_DRIFT")
        mr.before_after_drift(b, b)  # 全等不抛

    def test_seq_monotonic_t3_aba(self):
        _released(self.dirp, seq=1)
        self._expect_refused(lambda: mr.enforce_seq_monotonic(1, self.dirp), "SEQ_NOT_MONOTONIC")
        self._expect_refused(lambda: mr.enforce_seq_monotonic(0, self.dirp), "SEQ_NOT_MONOTONIC")
        mr.enforce_seq_monotonic(2, self.dirp)  # 新 seq 放行
        b1 = mr.corpus_snapshot(self.dirp)
        name, body = _archive_bytes(CV2, identity=IDENTITY2)
        (self.dirp / "manifests" / name).write_text(body, encoding="utf-8")
        sha2 = hashlib.sha256(body.encode("utf-8")).hexdigest()
        mr.pointer_write(
            release_seq=2,
            corpus_version=CV2,
            d6_data_version="dv-test",
            d6_physical_db="db-test",
            manifest_sha256=sha2,
            expected_counts={},
            released_at="t2",
            release_dir=self.dirp,
        )
        mr.gate_write(
            "open",
            reason="released",
            release_dir=self.dirp,
            bound_release_seq=2,
            bound_manifest_sha256=sha2,
            bound_corpus_version=CV2,
            d6_data_version="dv-test",
        )
        b2 = mr.corpus_snapshot(self.dirp)
        self.assertNotEqual(b1["pointer_sha256"], b2["pointer_sha256"])  # seq 进字节 → ABA 必漂移


if __name__ == "__main__":
    unittest.main()
