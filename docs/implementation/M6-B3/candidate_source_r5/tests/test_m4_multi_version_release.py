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
REPO = CAND.parents[3]   # candidate_source_r4 -> M6-B3 -> implementation -> docs -> repo root
SCRATCH = REPO / "Temp/kb514_author/M6-B3/execution_implementation_r2/scratch"   # r4: scratch only inside the author's allowed output dir (never the old author trees)
SCRATCH.mkdir(parents=True, exist_ok=True)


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
AUTH = _load("m6_auth_t_r", CAND / "services/m6_authority_v2.py")
import datetime as _dt
NOW = _dt.datetime(2026, 12, 16, 6, 0, tzinfo=_dt.timezone.utc)
CV1, CV2, IV1, IV2 = "1" * 64, "2" * 64, "a" * 64, "b" * 64
TARGET = {"db": meta.NEW_DB, "tables": list(meta.TABLES)}


def _authority(kind, cv, iv, ds="kb514_reviews_m6v2"):
    # SYNTHETIC draft (shape only). It is NOT trust: acceptance requires an anchored trust view (FixtureTrust here; production policy is empty).
    return {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": kind, "corpus_version": cv, "index_version": iv,
            "dataset_name": ds, "target": TARGET, "expires_at": "2030-01-01T00:00:00+08:00"}


class MultiVersionReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.rd = Path(self.tmp.name) / "candidate_release"
        self.a1 = _authority("corpus", CV1, IV1); self.a2 = _authority("corpus", CV2, IV2)
        self.fx = AUTH.FixtureTrust([self.a1, self.a2], [])                            # SYNTHETIC positive trust context (fixture only)
        self.v1 = rel.write_version(self.rd, kind="corpus", version=CV1, manifest={"kind": "corpus", "version": CV1, "corpus_version": CV1, "index_version": IV1, "dataset_name": "kb514_reviews_m6v2", "target": TARGET}, authority=self.a1, trust=self.fx, now=NOW)
        self.v2 = rel.write_version(self.rd, kind="corpus", version=CV2, manifest={"kind": "corpus", "version": CV2, "corpus_version": CV2, "index_version": IV2, "dataset_name": "kb514_reviews_m6v2", "target": TARGET}, authority=self.a2, trust=self.fx, now=NOW)
        rel.move_current(self.rd, kind="corpus", version=CV1, authority=self.a1, trust=self.fx, now=NOW)        # global (fixture) pointer at OLD version

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_current_then_move_pointer_old_pin_still_readable(self):
        """A9 核心：全局指针移到新版本后，显式旧 pin 仍可读；current 读到新版本。"""
        self.assertEqual(rel.read_current(self.rd, kind="corpus")["manifest"]["version"], CV1)
        rel.move_current(self.rd, kind="corpus", version=CV2, authority=self.a2, trust=self.fx, now=NOW)        # pointer moves (fixture dir only)
        self.assertEqual(rel.read_current(self.rd, kind="corpus")["manifest"]["version"], CV2)
        old = rel.read_version(self.rd, kind="corpus", version=CV1, expect_corpus_version=CV1, expect_index_version=IV1)
        self.assertEqual(old["manifest"]["corpus_version"], CV1)                       # old pin still readable, unchanged bytes
        old_auth = rel.read_version_with_authority(self.rd, self.a1, kind="corpus", version=CV1, trust=self.fx, now=NOW)
        self.assertEqual(old_auth["pointer"]["auth_sha256"], rel.authority_sha256(self.a1))
        self.assertNotEqual(old["pointer"]["manifest_sha256"], self.v2["manifest_sha256"])

    def test_forged_or_self_issued_authority_rejected(self):
        """RC3/B-3：一组自洽、带 root 标签的版本文件（authority 由候选自己的 issue_authority() 造出）**不是** authority。
        无 trust → trusted_root_required；生产 trust（空策略）→ authority_not_trusted；记录被改 → sha 变 → not trusted；tuple 不符 → 拒。"""
        forged = rel.issue_authority(kind="corpus", corpus_version=CV2, index_version=IV2, dataset_name="kb514_reviews_m6v2", target=TARGET, expires_at="2030-01-01T00:00:00+08:00")
        self.assertEqual(forged, self.a2)                                                   # byte-identical to the "approved" shape → shape is not trust
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.read_version_with_authority(self.rd, forged, kind="corpus", version=CV2)   # no trust
        self.assertEqual(cm.exception.code, "trusted_root_required")
        prod = AUTH.production_trust(REPO)                                                  # REAL empty policy
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.read_version_with_authority(self.rd, forged, kind="corpus", version=CV2, trust=prod, now=NOW)
        self.assertEqual(cm.exception.code, "authority_not_trusted")
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.verify_authority(forged, kind="corpus", corpus_version=CV2, trust=prod, now=NOW)
        self.assertEqual(cm.exception.code, "authority_not_trusted")
        mutated = {**forged, "dataset_name": "other_ds"}                                   # record mutation → different sha → not in fixture list either
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.verify_authority(mutated, kind="corpus", corpus_version=CV2, dataset_name="other_ds", trust=self.fx, now=NOW)
        self.assertEqual(cm.exception.code, "authority_not_trusted")
        with self.assertRaises(rel.ReleaseRefused) as cm:                                  # wrong tuple vs request
            rel.verify_authority(forged, kind="corpus", corpus_version=CV1, trust=self.fx, now=NOW)
        self.assertEqual(cm.exception.code, "authority_version_mismatch")
        with self.assertRaises(rel.ReleaseRefused) as cm:                                  # self-labelled authority
            rel.verify_authority({**forged, "authority": "self"}, kind="corpus", corpus_version=CV2, trust=self.fx, now=NOW)
        self.assertEqual(cm.exception.code, "authority_not_trusted")
        with self.assertRaises(rel.ReleaseRefused) as cm:                                  # write with untrusted authority refused before touching disk
            rel.write_version(self.rd, kind="corpus", version="3" * 64, manifest={"kind": "corpus", "version": "3" * 64, "corpus_version": "3" * 64, "index_version": IV1, "dataset_name": "kb514_reviews_m6v2", "target": TARGET},
                              authority=rel.issue_authority(kind="corpus", corpus_version="3" * 64, index_version=IV1, dataset_name="kb514_reviews_m6v2", target=TARGET, expires_at="2030-01-01T00:00:00+08:00"), trust=self.fx, now=NOW)
        self.assertEqual(cm.exception.code, "authority_not_trusted")
        self.assertFalse((self.rd / "versions" / ("corpus__" + "3" * 8)).exists())
        with self.assertRaises(rel.ReleaseRefused) as cm:                                  # authority bound to another dataset → dataset mismatch at shape layer
            rel.write_version(self.rd, kind="corpus", version="3" * 64, manifest={"kind": "corpus", "version": "3" * 64, "corpus_version": "3" * 64, "index_version": IV1, "dataset_name": "other_ds", "target": TARGET},
                              authority=rel.issue_authority(kind="corpus", corpus_version="3" * 64, index_version=IV1, dataset_name="kb514_reviews_m6v2", target=TARGET, expires_at="2030-01-01T00:00:00+08:00"), trust=self.fx, now=NOW)
        self.assertEqual(cm.exception.code, "authority_dataset_mismatch")

    def test_expired_authority_refused_before_disk_or_pointer_move(self):
        """RC4/B-4：过期 authority 在写盘/移指针之前拒绝（now >= expiry 精确边界；带时区解析）。"""
        exp = "2026-12-16T06:00:00Z"
        at = _dt.datetime(2026, 12, 16, 6, 0, 0, tzinfo=_dt.timezone.utc)
        with self.assertRaises(rel.ReleaseRefused) as cm:                                      # untrusted authority refused before any pointer move
            rel.move_current(self.rd, kind="corpus", version=CV2, authority=self.a2, trust=AUTH.FixtureTrust([], []), now=at)
        self.assertEqual(cm.exception.code, "authority_not_trusted")
        # a trusted-but-expired authority record written as its own version directory (fixture), read at the exact expiry instant
        from pathlib import Path as _P
        rd2 = _P(self.tmp.name) / "candidate_release_expired"
        a_exp = _authority("corpus", CV1, IV1); a_exp["expires_at"] = exp
        fx2 = AUTH.FixtureTrust([a_exp], [])
        rel.write_version(rd2, kind="corpus", version=CV1, manifest={"kind": "corpus", "version": CV1, "corpus_version": CV1, "index_version": IV1, "dataset_name": "kb514_reviews_m6v2", "target": TARGET}, authority=a_exp, trust=fx2, now=at - _dt.timedelta(seconds=1))
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.read_version_with_authority(rd2, a_exp, kind="corpus", version=CV1, trust=fx2, now=at)
        self.assertEqual(cm.exception.code, "expired")
        self.assertEqual(rel.read_version_with_authority(rd2, a_exp, kind="corpus", version=CV1, trust=fx2, now=at - _dt.timedelta(seconds=1))["manifest"]["version"], CV1)
        with self.assertRaises(rel.ReleaseRefused) as cm:                                  # pointer move at expiry → refused, current untouched
            rel.move_current(rd2, kind="corpus", version=CV1, authority=a_exp, trust=fx2, now=at)
        self.assertEqual(cm.exception.code, "expired"); self.assertFalse((rd2 / "current_corpus.json").exists())
        bad = _authority("corpus", CV1, IV1); bad["expires_at"] = "2030-01-01T00:00:00"   # naive
        fxb = AUTH.FixtureTrust([bad], [])
        with self.assertRaises(rel.ReleaseRefused) as cm:
            rel.write_version(rd2, kind="corpus", version=CV1, manifest={"kind": "corpus", "version": CV1, "corpus_version": CV1, "index_version": IV1, "dataset_name": "kb514_reviews_m6v2", "target": TARGET}, authority=bad, trust=fxb, now=at)
        self.assertEqual(cm.exception.code, "expires_at_malformed")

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
                rel.move_current(live, kind="corpus", version=CV1, authority=self.a1, trust=self.fx, now=NOW)
            self.assertEqual(cm.exception.code, "legacy_release_dir_forbidden")
        # candidate m4_release (evolved copy): no explicit release_dir → refuse; live dir → refuse; explicit fixture dir → ok
        with self.assertRaises(m4rel.ReleaseRefused) as cm:
            m4rel.read_pointer_seq(kind="corpus", release_dir=None)
        self.assertEqual(cm.exception.code, "RELEASE_DIR_REQUIRED")
        with self.assertRaises(m4rel.ReleaseRefused) as cm:
            m4rel.read_pointer_seq(kind="corpus", release_dir=REPO / "knowledge/generated/m4/release")
        self.assertEqual(cm.exception.code, "LIVE_RELEASE_DIR_FORBIDDEN")
        self.assertEqual(rel.m6_before_after_drift({"a": "1"}, {"a": "1"}), []); self.assertEqual(rel.m6_before_after_drift({"a": "1"}, {"a": "2"}), ["a"])

    def test_r4_full64_identity_prefix_collision_immutable_atomic(self):
        """r4/IC7 + root artifact-binding hold：版本目录用 full64 身份；8 位前缀相同的不同 full 版本 → prefix_collision 拒绝；
        同版本同字节幂等；同版本不同字节 → version_dir_immutable（绝不覆盖）；失败不留 staging、旧版本可读。"""
        with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
            rd = Path(d) / "cand"
            v1 = "a" * 64; v2 = "a" * 8 + "b" * 56                      # same 8-char prefix, different full version
            a1 = _authority("index", CV1, v1); fx = AUTH.FixtureTrust([a1], [])
            man = {"kind": "index", "version": v1, "corpus_version": CV1, "index_version": v1, "dataset_name": "kb514_reviews_m6v2", "target": TARGET}
            r = rel.write_version(rd, kind="index", version=v1, manifest=man, authority=a1, trust=fx, now=NOW)
            self.assertEqual(r["status"], "published"); self.assertTrue(Path(r["dir"]).name.endswith(v1)); self.assertTrue((Path(r["dir"]) / "pointer.json").is_file())
            a2 = _authority("index", CV1, v2); fx2 = AUTH.FixtureTrust([a2], [])
            with self.assertRaises(rel.ReleaseRefused) as cm:
                rel.write_version(rd, kind="index", version=v2, manifest={**man, "version": v2, "index_version": v2}, authority=a2, trust=fx2, now=NOW)
            self.assertEqual(cm.exception.code, "prefix_collision")
            self.assertEqual(rel.write_version(rd, kind="index", version=v1, manifest=man, authority=a1, trust=fx, now=NOW)["status"], "idempotent_same_bytes")
            with self.assertRaises(rel.ReleaseRefused) as cm:
                rel.write_version(rd, kind="index", version=v1, manifest={**man, "n_indexed": 7}, authority=a1, trust=fx, now=NOW)
            self.assertEqual(cm.exception.code, "version_dir_immutable")
            self.assertEqual([p.name for p in (rd / "versions").iterdir() if p.name.startswith(".staging")], [])
            self.assertEqual(rel.read_version_with_authority(rd, a1, kind="index", version=v1, trust=fx, now=NOW)["manifest"]["version"], v1)   # old pin readable

    def test_r4_payload_bound_authority_refuses_substituted_dataset_or_binding(self):
        """r4/IC6 root replay：authority 绑定 release_payload_sha256；manifest/binding 被替换（dataset_id / docs）即使 pointer/manifest 自洽 → 拒绝；
        缺 binding → binding_required；重建摘要 == 绑定摘要才通过。"""
        E = _load("m6_exec_rel_t", CAND / "services/m6_review_execution_v2.py")
        with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
            rd = Path(d) / "cand"; iv = "c" * 64
            payload = E.release_payload(corpus_version=CV1, index_version=iv, dw_parent={"db": "dw", "data_version": "d" * 64, "manifest_path": "m", "manifest_sha256": "b" * 64},
                                        dataset_id="ds_real", doc_map={"rk1": "d1", "rk2": "d2"}, chunk_map={"rk1": "c1", "rk2": "c2"},
                                        metadata_binding={"db": meta.NEW_DB, "rows": 2}, source_binding={"corpus_manifest_sha256": "9" * 64})
            pd = E.release_payload_digest(payload)
            binding = {**payload, "release_payload_sha256": pd}; binding["binding_sha256"] = E.digest({k: v for k, v in binding.items() if k != "binding_sha256"})
            a = {**_authority("index", CV1, iv), "release_payload_sha256": pd}; fx = AUTH.FixtureTrust([a], [])
            man = {"kind": "index", "version": iv, "corpus_version": CV1, "index_version": iv, "dataset_name": "kb514_reviews_m6v2", "target": TARGET,
                   "dataset_id": "ds_real", "dw_parent": payload["dw_parent"], "release_payload_sha256": pd}
            w = rel.write_version(rd, kind="index", version=iv, manifest=man, authority=a, binding=binding, trust=fx, now=NOW)
            self.assertEqual(w["status"], "published")
            v = rel.read_version_with_authority(rd, a, kind="index", version=iv, trust=fx, now=NOW)
            self.assertEqual(rel.payload_digest_of(v["manifest"], v["binding"]), pd)                       # reconstructed == bound
            self.assertTrue(E.verify_release_against_authority(payload, authority=a, trust=fx, binding=v["binding"], pointer=v["pointer"], manifest=v["manifest"], now=NOW)["verified"])
            # replay 1: substitute dataset_id in binding + manifest + recompute local hashes (self-consistent) → still refused
            vdir = Path(w["dir"]); b2 = {**v["binding"], "dataset_id": "ds_evil"}; b2["binding_sha256"] = E.digest({k: k2 for k, k2 in b2.items() if k != "binding_sha256"})
            m2 = {**v["manifest"], "dataset_id": "ds_evil"}; m2["manifest_sha256"] = rel.canonical_content_sha256({k: k2 for k, k2 in m2.items() if k != "manifest_sha256"})
            p2 = {**v["pointer"], "manifest_sha256": m2["manifest_sha256"], "binding_sha256": b2["binding_sha256"]}
            (vdir / "binding.json").write_text(json.dumps(b2), encoding="utf-8"); (vdir / "manifest.json").write_text(json.dumps(m2), encoding="utf-8"); (vdir / "pointer.json").write_text(json.dumps(p2), encoding="utf-8")
            with self.assertRaises(rel.ReleaseRefused) as cm:
                rel.read_version_with_authority(rd, a, kind="index", version=iv, trust=fx, now=NOW)
            self.assertEqual(cm.exception.code, "release_payload_mismatch")
            with self.assertRaises(E.ExecutionRefused) as cm:                                           # executor-side check on the same tampered files
                E.verify_release_against_authority({**payload, "dataset_id": "ds_evil"}, authority=a, trust=fx, binding=b2, pointer=p2, manifest=m2, now=NOW)
            self.assertEqual(cm.exception.code, "release_payload_mismatch")
            # replay 2: missing binding → refuse
            (vdir / "binding.json").unlink()
            with self.assertRaises(rel.ReleaseRefused) as cm:
                rel.read_version_with_authority(rd, a, kind="index", version=iv, trust=fx, now=NOW)
            self.assertEqual(cm.exception.code, "binding_required")

    def test_selector_reviews_pin_namespace_coexists_with_legacy_kb514(self):
        """kb514_reviews pin 形状独立；legacy/kb514 pin 形状校验不变（字节级行为）。"""
        p = sel.reviews_pin(corpus_version=CV2, index_version=IV2, manifest_sha256=self.v2["manifest_sha256"], auth_sha256=rel.authority_sha256(self.a2), dataset_name="kb514_reviews_m6v2", release_dir=str(self.rd))
        sel._validate_pin(p)                                                               # accepted shape
        # RC8: candidate root never inserted into sys.path; live contract module bound only via explicit repo
        self.assertNotIn(str(CAND), sys.path); self.assertNotIn(str(CAND), [str(Path(x)) for x in sys.path])
        with self.assertRaises(sel.PinRefused) as cm:
            sel._db(Path(self.tmp.name) / "conv", "c0ffee00-0000-4000-8000-000000000000", create=False)
        self.assertEqual(cm.exception.code, "LIVE_REPO_NOT_BOUND")
        sel._bind_live_repo(REPO)                                                         # explicit live repo (read-only contract module)
        self.assertEqual(sel.REPO, REPO.resolve())
        with self.assertRaises(sel.PinRefused):
            sel._bind_live_repo(CAND)                                                     # candidate root is not a live repo
        ck = _load("m6_ckv2_t", CAND / "services/commerce_knowledge_v2.py")
        with self.assertRaises(ck.KnowledgeNotReady) as cm:
            ck.load_authority(None)                                                       # no implicit live root
        self.assertEqual(cm.exception.code, "REPO_REQUIRED")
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
