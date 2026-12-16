# -*- coding: utf-8 -*-
"""M4-04 index 发布状态机离线单测（fixture；镜像 corpus 侧 + NB02/NB03 链）。"""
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
CORPUS_CV = "a" * 64
IDX_IDENTITY = {"corpus_version": CORPUS_CV, "embedding": {"model_id": "m", "dim": 1024}}
IDX_VER = mr.canonical_content_sha256(IDX_IDENTITY)


def _write_index_archive(dirp: Path, idx_ver: str = IDX_VER, identity=None) -> str:
    ident = identity if identity is not None else IDX_IDENTITY
    body = json.dumps({"index_version": idx_ver, "corpus_version": CORPUS_CV,
                        "identity": ident}, ensure_ascii=False, separators=(",", ":"))
    (dirp / "manifests").mkdir(parents=True, exist_ok=True)
    (dirp / "manifests" / f"index__{idx_ver[:8]}.json").write_text(body, encoding="utf-8")
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _released_index(dirp: Path, seq: int = 1, idx_ver: str = IDX_VER) -> str:
    msha = _write_index_archive(dirp, idx_ver)
    mr.pointer_write(release_seq=seq, kind="index", corpus_version=CORPUS_CV,
                     index_version=idx_ver, d6_data_version="dv-test",
                     d6_physical_db="db-test", manifest_sha256=msha,
                     expected_counts={"index_map_rows": 800, "dataset_chunk_count": 800,
                                       "document_count": 800},
                     released_at="t", binding_sha256="d" * 64, release_dir=dirp)
    mr.gate_write("open", reason="index released", kind="index", release_dir=dirp,
                  bound_release_seq=seq, bound_manifest_sha256=msha,
                  bound_corpus_version=CORPUS_CV, d6_data_version="dv-test")
    mr.journal_write("released", kind="index", release_dir=dirp, extra={"release_seq": seq})
    return msha


class TestIndexRelease(unittest.TestCase):
    def setUp(self):
        self.dirp = Path(tempfile.mkdtemp(prefix="m4idx_"))

    def _expect(self, fn, code):
        try:
            fn()
        except mr.ReleaseRefused as e:
            self.assertEqual(e.code, code, f"期望 {code} 实得 {e.code}: {e.detail}")
            return
        self.fail(f"未拒绝（期望 {code}）")

    def test_not_ready_when_missing(self):
        self._expect(lambda: mr.read_release_state("index", self.dirp), "RELEASE_FILE_MISSING")

    def test_happy_path(self):
        _released_index(self.dirp)
        snap = mr.assert_index_readable(self.dirp, d6_snapshot=D6_FIXTURE)
        self.assertEqual(snap["index_version"], IDX_VER)
        self.assertEqual(snap["corpus_version"], CORPUS_CV)
        self.assertEqual(snap["binding_sha256"], "d" * 64)

    def test_gate_closed_refused(self):
        _released_index(self.dirp)
        mr.gate_write("closed", reason="load", kind="index", release_dir=self.dirp)
        self._expect(lambda: mr.assert_index_readable(self.dirp, d6_snapshot=D6_FIXTURE),
                     "GATE_NOT_OPEN")

    def test_switching_refused(self):
        _released_index(self.dirp)
        mr.journal_write("switching", kind="index", release_dir=self.dirp)
        self._expect(lambda: mr.assert_index_readable(self.dirp, d6_snapshot=D6_FIXTURE),
                     "JOURNAL_NOT_CLOSED")

    def test_index_archive_drift_refused(self):
        _released_index(self.dirp)
        p = self.dirp / "manifests" / f"index__{IDX_VER[:8]}.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["identity"]["embedding"]["dim"] = 768   # 内容漂移
        p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        self._expect(lambda: mr.read_release_state("index", self.dirp), "ARCHIVE_MANIFEST_DRIFT")

    def test_index_corpus_version_drift_refused(self):
        _released_index(self.dirp)
        # identity 内 corpus_version 单点漂移 → 与 pointer.corpus_version 互核必拒
        p = self.dirp / "manifests" / f"index__{IDX_VER[:8]}.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["identity"]["corpus_version"] = "b" * 64
        new_ver = mr.canonical_content_sha256(obj["identity"])  # identity hash 自洽
        obj["index_version"] = new_ver
        body = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        new_sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
        p.write_text(body, encoding="utf-8")
        (self.dirp / "manifests" / f"index__{new_ver[:8]}.json").write_text(body,
                                                                             encoding="utf-8")
        pp = self.dirp / "index_pointer.json"
        po = json.loads(pp.read_text(encoding="utf-8"))
        po["manifest_sha256"] = new_sha           # pointer 也同步改 → 需靠 corpus_version 链拒绝
        po["index_version"] = new_ver
        pp.write_text(json.dumps(po, ensure_ascii=False, indent=1), encoding="utf-8")
        g = self.dirp / "index_gate.json"
        go = json.loads(g.read_text(encoding="utf-8"))
        go["bound_manifest_sha256"] = new_sha
        g.write_text(json.dumps(go, ensure_ascii=False, indent=1), encoding="utf-8")
        self._expect(lambda: mr.read_release_state("index", self.dirp), "M4_CORPUS_VERSION_DRIFT")

    def test_seq_monotonic_index(self):
        _released_index(self.dirp, seq=1)
        self._expect(lambda: mr.enforce_seq_monotonic(1, self.dirp, "index"), "SEQ_NOT_MONOTONIC")
        mr.enforce_seq_monotonic(2, self.dirp, "index")


if __name__ == "__main__":
    unittest.main()
