# -*- coding: utf-8 -*-
"""M6-B3 candidate tests: multi-version release / authority chain / pin coexistence (A6/A7/A9/A12).

SYNTHETIC fixtures（临时目录内自建候选版本树；绝不触碰 knowledge/generated/** 或 output/unified）。
证明：fixture 全局 current 指针移到新版本后，显式旧 pin 仍可读；自洽但未根批准（伪造 authority）的版本文件被拒；
错 pin / 跨版本 / 漂移 / 路径逃逸 / live 目录 全部拒绝；候选 m4_release 无显式 release_dir 即拒绝。
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import sys
import tempfile
import unittest
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]   # candidate_source -> M6-B3 -> implementation -> docs -> repo root


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, str(path))
    mod = _ilu.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


rel = _load("m6_rel_t", CAND / "services/m4_release.py")   # version-specific API (m6 section) lives in the scope-authorized candidate m4_release.py
m4rel = _load("m6_m4rel_t", CAND / "services/m4_release.py")
sel = _load("m6_sel_t", CAND / "services/knowledge_bundle_selector.py")
meta = _load("m6_meta_t2", CAND / "services/m6_review_metadata_v2.py")
CV1, CV2, IV1, IV2 = "1" * 64, "2" * 64, "a" * 64, "b" * 64
TARGET = {"db": meta.NEW_DB, "tables": list(meta.TABLES)}


def _authority(kind, cv, iv, ds="kb514_reviews_m6v2"):
    # SYNTHETIC: root issuance is emulated in tests only (the candidate code never issues authority at runtime)
    return {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": kind, "corpus_version": cv, "index_version": iv,
            "dataset_name": ds, "target": TARGET, "expires_at": "2030-01-01T00:00:00+08:00"}


class MultiVersionReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=REPO / "Temp/kb514_author/M6-B3/preparation")
        self.rd = Path(self.tmp.name) / "candidate_release"
        self.a1 = _authority("corpus", CV1, IV1); self.a2 = _authority("corpus", CV2, IV2)
        self.v1 = rel.write_version(self.rd, kind="corpus", version=CV1, manifest={"kind": "corpus", "version": CV1, "corpus_version": CV1, "index_version": IV1, "dataset_name": "kb514_reviews_m6v2", "target": TARGET}, authority=self.a1)
        self.v2 = rel.write_version(self.rd, kind="corpus", version=CV2, manifest={"kind": "corpus", "version": CV2, "corpus_version": CV2, "index_version": IV2, "dataset_name": "kb514_reviews_m6v2", "target": TARGET}, authority=self.a2)
        rel.move_current(self.rd, kind="corpus", version=CV1, authority=self.a1)        # global (fixture) pointer at OLD version

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_current_then_move_pointer_old_pin_still_readable(self):
        """A9 核心：全局指针移到新版本后，显式旧 pin 仍可读；current 读到新版本。"""
        self.assertEqual(rel.read_current(self.rd, kind="corpus")["manifest"]["version"], CV1)
        rel.move_current(self.rd, kind="corpus", version=CV2, authority=self.a2)        # pointer moves (fixture dir only)
        self.assertEqual(rel.read_current(self.rd, kind="corpus")["manifest"]["version"], CV2)
        old = rel.read_version(self.rd, kind="corpus", version=CV1, expect_corpus_version=CV1, expect_index_version=IV1)
        self.assertEqual(old["manifest"]["corpus_version"], CV1)                       # old pin still readable, unchanged bytes
        old_auth = rel.read_version_with_authority(self.rd, self.a1, kind="corpus", version=CV1)
        self.assertEqual(old_auth["pointer"]["auth_sha256"], rel.authority_sha256(self.a1))
        self.assertNotEqual(old["pointer"]["manifest_sha256"], self.v2["manifest_sha256"])

    def test_forged_or_self_issued_authority_rejected(self):
        """A7：一组自洽但未根批准的版本文件（authority 由自己签发/篡改）不是 authority。"""
        forged = {**self.a2, "corpus_version": CV2, "authority": "self"}               # self-consistent payload, not root
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.read_version_with_authority(self.rd, forged, kind="corpus", version=CV2)
        self.assertEqual(cm.exception.code, "authority_forged")
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.verify_authority({**self.a2, "authority": "self"}, kind="corpus", corpus_version=CV2)
        self.assertEqual(cm.exception.code, "authority_not_root")
        # a version written with a mismatched authority (dataset/target swap) is refused at write time
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.write_version(self.rd, kind="corpus", version="3" * 64, manifest={"kind": "corpus", "version": "3" * 64, "corpus_version": "3" * 64, "index_version": IV1, "dataset_name": "other_ds", "target": TARGET}, authority=_authority("corpus", "3" * 64, IV1, ds="kb514_reviews_m6v2"))
        self.assertEqual(cm.exception.code, "authority_dataset_mismatch")

    def test_wrong_pin_cross_version_drift_corruption_path_escape(self):
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.read_version(self.rd, kind="corpus", version=CV1, expect_corpus_version=CV2)      # wrong pin
        self.assertEqual(cm.exception.code, "pin_corpus_mismatch")
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.read_version(self.rd, kind="index", version=CV1)                                  # cross-kind (no index dir)
        self.assertEqual(cm.exception.code, "pointer_missing")
        d = Path(self.v1["dir"])
        man = json.loads((d / "manifest.json").read_text(encoding="utf-8")); man["n"] = 1        # corrupt manifest content
        (d / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.read_version(self.rd, kind="corpus", version=CV1)
        self.assertEqual(cm.exception.code, "manifest_corrupt")                          # manifest bytes edited → recomputed sha ≠ recorded sha
        for bad in ("../" + CV1, "short", "z" * 64):
            with self.assertRaises(rel.ReleaseRefused):
                rel.read_version(self.rd, kind="corpus", version=bad)
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.read_version(self.rd, kind="reviews", version=CV1)
        self.assertEqual(cm.exception.code, "kind_invalid")

    def test_live_release_dirs_refused_and_explicit_dir_required(self):
        for live in (REPO / "knowledge/generated/m4/release", REPO / "knowledge/generated/commerce_kb_514/release", REPO / "output/unified"):
            with self.assertRaises(rel.ReleaseRefused) as cm:
                rel.read_version(live, kind="corpus", version=CV1)
            self.assertEqual(cm.exception.code, "legacy_release_dir_forbidden")
            with self.assertRaises(rel.ReleaseRefused) as cm:
                rel.move_current(live, kind="corpus", version=CV1, authority=self.a1)
            self.assertEqual(cm.exception.code, "legacy_release_dir_forbidden")
        # candidate m4_release (evolved copy): no explicit release_dir → refuse; live dir → refuse; explicit fixture dir → ok
        with self.assertRaises(m4rel.ReleaseRefused) as cm:
            m4rel.read_pointer_seq(kind="corpus", release_dir=None)
        self.assertEqual(cm.exception.code, "RELEASE_DIR_REQUIRED")
        with self.assertRaises(m4rel.ReleaseRefused) as cm:
            m4rel.read_pointer_seq(kind="corpus", release_dir=REPO / "knowledge/generated/m4/release")
        self.assertEqual(cm.exception.code, "LIVE_RELEASE_DIR_FORBIDDEN")
        self.assertEqual(rel.before_after_drift({"a": "1"}, {"a": "1"}), []); self.assertEqual(rel.before_after_drift({"a": "1"}, {"a": "2"}), ["a"])

    def test_selector_reviews_pin_namespace_coexists_with_legacy_kb514(self):
        """kb514_reviews pin 形状独立；legacy/kb514 pin 形状校验不变（字节级行为）。"""
        p = sel.reviews_pin(corpus_version=CV2, index_version=IV2, manifest_sha256=self.v2["manifest_sha256"], auth_sha256=rel.authority_sha256(self.a2), dataset_name="kb514_reviews_m6v2", release_dir=str(self.rd))
        sel._validate_pin(p)                                                               # accepted shape
        self.assertEqual(p["namespace"], "kb514_reviews")
        with self.assertRaises(sel.PinRefused):
            sel._validate_pin({**p, "auth_sha256": "nothex"})
        with self.assertRaises(sel.PinRefused):
            sel._validate_pin({k: v for k, v in p.items() if k != "release_dir"})
        legacy = sel.legacy_pin(dw={"db": "commerce_dw_cand_g514423729791", "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0", "parent_manifest_path": "x", "parent_manifest_sha256": "b" * 64},
                                kb={"namespace": "kb514", "kb_version": "commerce-kb-514-v1", "release_seq": 1, "manifest_sha256": "c" * 64},
                                index={"index_version": IV1, "corpus_version": CV1, "dataset_id": "162c16d3d4de4b49b5b2ac6491170773"})
        sel._validate_pin(legacy); self.assertEqual(legacy["namespace"], "legacy")        # legacy_pin() builds the legacy namespace pin (unchanged live behavior)
        with self.assertRaises(sel.PinRefused):
            sel._validate_pin({**legacy, "namespace": "bogus"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
