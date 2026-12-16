# -*- coding: utf-8 -*-
"""M6-B3 candidate tests (revision2): services/m6_authority_v2.py — root trust anchor + expiry (RC3/RC4).

标注：**SYNTHETIC fixtures**（FixtureTrust 为内存对象，origin 明确非生产）；生产信任根只读真实 root 策略文件（批准列表为空）并只做拒绝断言。
不连任何 DB/RF；不写 live 文件；-B 无 pycache；不创建任何真实 authority/registry/grant。
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]   # candidate_source -> M6-B3 -> implementation -> docs -> repo root


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, str(path))
    mod = _ilu.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


A = _load("m6_auth_t", CAND / "services/m6_authority_v2.py")
REL = _load("m6_rel_t2", CAND / "services/m4_release.py")
CV, IV, MS = "1" * 64, "a" * 64, "c" * 64
NOW = datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc)
EXP_OK = "2030-01-01T00:00:00+08:00"
TARGET = {"db": "commerce_kb514_reviews_m6v1", "tables": ["m6_review_text_v2", "m6_review_index_map_v2"]}


def _auth(**over):
    base = {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": "corpus", "corpus_version": CV, "index_version": IV,
            "dataset_name": "kb514_reviews_m6v2", "target": TARGET, "expires_at": EXP_OK}
    return {**base, **over}


def _grant(**over):
    base = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "p" * 64, "corpus_version": CV, "index_version": IV,
            "dataset_name": "kb514_reviews_m6v2", "target": TARGET, "allowed_actions": ["load_text"], "expires_at": EXP_OK}
    return {**base, **over}


class ProductionTrustTests(unittest.TestCase):
    """REAL root policy file (read-only): pinned sha, empty approvals → nothing is approved."""

    def test_production_policy_is_pinned_and_empty(self):
        t = A.production_trust(REPO)
        self.assertEqual(t.sha256, A.TRUST_POLICY_SHA256); self.assertEqual(t.origin, "production:pinned-policy")
        self.assertEqual(t.authorities, {}); self.assertEqual(t.grants, {}); self.assertEqual(t.legacy_nonexpiring, set()); self.assertFalse(t.fixture_trust_allowed)
        self.assertEqual(t.raw["schema"], A.POLICY_SCHEMA); self.assertEqual(t.raw["issuer"], "root")

    def test_caller_cannot_substitute_policy_path_or_hash(self):
        for kw in (dict(policy_sha256="0" * 64), dict(policy_rel="docs/implementation/runtime/other.json"), dict(policy_sha256="0" * 64, policy_rel="x")):
            with self.assertRaises(A.TrustRefused) as cm:
                A.production_trust(REPO, **kw)
            self.assertEqual(cm.exception.code, "trust_policy_pinned")
        with self.assertRaises(A.TrustRefused) as cm:
            A.production_trust(REPO / "docs")   # wrong repo root → file missing
        self.assertEqual(cm.exception.code, "trust_policy_missing")

    def test_nothing_is_approved_by_production(self):
        t = A.production_trust(REPO)
        for fn, kw in ((t.approve_authority, dict(authority=_auth())), (t.approve_grant, dict(grant=_grant(), plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text"))):
            with self.assertRaises(A.TrustRefused) as cm:
                fn(now=NOW, **kw)
            self.assertIn(cm.exception.code, ("authority_not_trusted", "grant_not_trusted"))
        # self-consistent root-labelled record minted by the candidate's own issue_authority() is still NOT trusted
        draft = REL.issue_authority(kind="corpus", corpus_version=CV, index_version=IV, dataset_name="kb514_reviews_m6v2", target=TARGET, expires_at=EXP_OK)
        with self.assertRaises(A.TrustRefused) as cm:
            t.approve_authority(draft, now=NOW)
        self.assertEqual(cm.exception.code, "authority_not_trusted")
        with self.assertRaises(REL.ReleaseRefused) as cm:
            REL.verify_authority(draft, kind="corpus", corpus_version=CV, index_version=IV, dataset_name="kb514_reviews_m6v2", target=TARGET, trust=t, now=NOW)
        self.assertEqual(cm.exception.code, "authority_not_trusted")

    def test_verify_authority_without_trust_refuses(self):
        with self.assertRaises(REL.ReleaseRefused) as cm:
            REL.verify_authority(_auth(), kind="corpus", corpus_version=CV, index_version=IV, dataset_name="kb514_reviews_m6v2", target=TARGET, now=NOW)
        self.assertEqual(cm.exception.code, "trusted_root_required")


class FixtureTrustPositiveTests(unittest.TestCase):
    """SYNTHETIC: positive trust ONLY via FixtureTrust (in-memory), explicitly not production."""

    def _fx(self):
        return A.FixtureTrust([_auth()], [_grant()])

    def test_fixture_origin_is_marked_not_production(self):
        fx = self._fx()
        self.assertIn("FIXTURE", fx.origin); self.assertTrue(fx.fixture_trust_allowed)
        self.assertIsInstance(fx, A.FixtureTrust); self.assertNotIsInstance(A.production_trust(REPO), A.FixtureTrust)   # production never builds the fixture class

    def test_positive_authority_and_grant_with_fixture_trust(self):
        fx = self._fx()
        sha = fx.approve_authority(_auth(), now=NOW)
        self.assertEqual(sha, A.record_sha256(_auth()))
        self.assertEqual(REL.verify_authority(_auth(), kind="corpus", corpus_version=CV, index_version=IV, dataset_name="kb514_reviews_m6v2", target=TARGET, trust=fx, now=NOW), sha)
        g = fx.approve_grant(_grant(), plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", now=NOW)
        self.assertEqual(g, A.record_sha256(_grant()))

    def test_record_mutation_wrong_tuple_plan_action_forged_policy(self):
        fx = self._fx()
        # record mutated after approval list was built (e.g. dataset swapped) → sha differs → not trusted
        with self.assertRaises(A.TrustRefused) as cm:
            fx.approve_authority(_auth(dataset_name="other_ds"), now=NOW)
        self.assertEqual(cm.exception.code, "authority_not_trusted")
        # tuple mismatch inside the policy record vs the request: policy record lists corpus_version "2"*64 for a record whose own field says CV
        rec = {**_auth(), "corpus_version": "2" * 64}
        fx2 = A.FixtureTrust([rec], [])                                                                 # record sha computed over the mutated record
        self.assertIn(A.record_sha256(rec), fx2.authorities)
        self.assertEqual(fx2.approve_authority(rec, now=NOW), A.record_sha256(rec))                    # consistent with itself → passes
        # a record whose tuple differs from what the policy record describes cannot happen without changing its sha → not trusted:
        with self.assertRaises(A.TrustRefused) as cm:
            fx2.approve_authority(_auth(), now=NOW)
        self.assertEqual(cm.exception.code, "authority_not_trusted")
        # wrong plan / corpus / index / action on grants
        for kw, code in ((dict(plan_sha256="q" * 64), "grant_tuple_mismatch"), (dict(corpus_version="3" * 64), "grant_tuple_mismatch"),
                         (dict(index_version="4" * 64), "grant_tuple_mismatch"), (dict(action="publish"), "grant_tuple_mismatch")):
            args = dict(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text"); args.update(kw)
            with self.assertRaises(A.TrustRefused) as cm:
                fx.approve_grant(_grant(), now=NOW, **args)
            self.assertEqual(cm.exception.code, code)
        # forged policy path/hash via production_trust → refused (caller cannot substitute)
        with self.assertRaises(A.TrustRefused):
            A.production_trust(REPO, policy_rel="docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json", policy_sha256=A.record_sha256({"x": 1}))
        # grant record with authority label changed but same shape → different sha → not trusted
        with self.assertRaises(A.TrustRefused) as cm:
            fx.approve_grant(_grant(authority="self"), plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", now=NOW)
        self.assertEqual(cm.exception.code, "grant_not_trusted")


class ExpiryTests(unittest.TestCase):
    """RC4: timezone-aware expires_at; now >= expiry refused; naive/malformed/missing refused; UTC instants compared."""

    def test_exact_boundary_and_instants(self):
        fx = A.FixtureTrust([], [_grant(expires_at="2026-12-16T06:00:00Z")])
        with self.assertRaises(A.TrustRefused) as cm:
            fx.approve_grant(_grant(expires_at="2026-12-16T06:00:00Z"), plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", now=datetime(2026, 12, 16, 6, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(cm.exception.code, "expired")                                                   # now == expiry → expired (exact boundary)
        ok = fx.approve_grant(_grant(expires_at="2026-12-16T06:00:00Z"), plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", now=datetime(2026, 12, 16, 5, 59, 59, tzinfo=timezone.utc))
        self.assertEqual(ok, A.record_sha256(_grant(expires_at="2026-12-16T06:00:00Z")))
        # same instant expressed in +08:00 → still expired at 14:00+08:00 == 06:00Z
        with self.assertRaises(A.TrustRefused):
            fx.approve_grant(_grant(expires_at="2026-12-16T06:00:00Z"), plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", now=datetime(2026, 12, 16, 14, 0, 0, tzinfo=timezone(timedelta(hours=8))))
        # expires_at in +08:00 == 22:00Z previous day → expired at NOW (06:00Z on the 16th)
        fx2 = A.FixtureTrust([_auth(expires_at="2026-12-16T06:00:00+08:00")], [])
        with self.assertRaises(A.TrustRefused) as cm:
            fx2.approve_authority(_auth(expires_at="2026-12-16T06:00:00+08:00"), now=datetime(2026, 12, 15, 22, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(cm.exception.code, "expired")
        self.assertEqual(A.parse_expires_at("2026-12-16T06:00:00+08:00"), datetime(2026, 12, 15, 22, 0, 0, tzinfo=timezone.utc))

    def test_missing_malformed_naive(self):
        for v, code in ((None, "expires_at_missing"), ("", "expires_at_missing"), ("2030-01-01T00:00:00", "expires_at_malformed"), ("2030-01-01", "expires_at_malformed"),
                        ("2030-13-01T00:00:00Z", "expires_at_malformed"), ("2030-01-01T00:00:00+0800", "expires_at_malformed"), (12345, "expires_at_malformed")):
            with self.assertRaises(A.TrustRefused) as cm:
                A.parse_expires_at(v)
            self.assertEqual(cm.exception.code, code, v)
        with self.assertRaises(A.TrustRefused) as cm:
            A.check_not_expired(EXP_OK, now=datetime(2026, 12, 16, 6, 0, 0))                            # naive clock
        self.assertEqual(cm.exception.code, "clock_naive")
        fx = A.FixtureTrust([_auth(expires_at="2030-01-01T00:00:00")], [])                              # policy lists a malformed expiry
        with self.assertRaises(A.TrustRefused) as cm:
            fx.approve_authority(_auth(expires_at="2030-01-01T00:00:00"), now=NOW)
        self.assertEqual(cm.exception.code, "expires_at_malformed")
        # naive datetime object (not str) → malformed (we accept only strings)
        with self.assertRaises(A.TrustRefused):
            A.parse_expires_at(datetime(2030, 1, 1))

    def test_legacy_nonexpiring_only_when_listed(self):
        a = _auth(); a.pop("expires_at")
        fx = A.FixtureTrust([a], [], legacy_nonexpiring=[])                                           # not listed → missing expiry refused
        with self.assertRaises(A.TrustRefused) as cm:
            fx.approve_authority(a, now=NOW)
        self.assertEqual(cm.exception.code, "expires_at_missing")
        fx2 = A.FixtureTrust([a], [], legacy_nonexpiring=[A.record_sha256(a)])                        # explicitly listed → allowed
        self.assertEqual(fx2.approve_authority(a, now=NOW), A.record_sha256(a))
        self.assertEqual(A.production_trust(REPO).legacy_nonexpiring, set())                          # production: none listed


class GrantPathTests(unittest.TestCase):
    """Grant.require → anchored trust; expired/untrusted → controlled refusal BEFORE any connection (fake connector counts calls)."""

    def test_grant_refuses_untrusted_or_expired_before_connection(self):
        meta = _load("m6_meta_t3", CAND / "services/m6_review_metadata_v2.py")
        self.assertEqual(meta.GRANT_RECORD_TYPE, "m6-execution-grant")
        g = meta.Grant(_grant())
        with self.assertRaises(meta.MetadataRefused) as cm:
            g.require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", now=NOW)
        self.assertEqual(cm.exception.code, "trusted_root_required")
        prod = A.production_trust(REPO)
        with self.assertRaises(meta.MetadataRefused) as cm:
            g.require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", trust=prod, now=NOW)
        self.assertEqual(cm.exception.code, "grant_not_trusted")
        fx = A.FixtureTrust([], [_grant(expires_at="2026-12-16T06:00:00Z")])
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.Grant(_grant(expires_at="2026-12-16T06:00:00Z")).require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", trust=fx, now=datetime(2026, 12, 16, 6, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(cm.exception.code, "expired")
        # shape-level: old-style grant without record_type is refused
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.Grant({k: v for k, v in _grant().items() if k != "record_type"}).require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", trust=fx, now=NOW)
        self.assertEqual(cm.exception.code, "grant_invalid")
        # apply_load with an expired/untrusted grant never reaches the writer factory
        class Boom:
            def __call__(self): raise AssertionError("connection attempted")
        plan = {"plan_sha256": "p" * 64, "index_version": IV, "batches": [{"batch_index": 0, "keys": ["k1"], "insert_sql_template": "INSERT INTO x VALUES (%s, %s)"}]}
        man = {"corpus_version": CV}
        recs = {"k1": {"sanitized_text": "t", "sanitized_version": "v", "hashes": {"sanitized_text_sha256": "h"}}}
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.apply_load(plan, man, recs, grant=meta.Grant(_grant()), writer_factory=Boom(), reader_factory=Boom(), validate_sql=lambda s, **k: s, trust=prod, now=NOW)
        self.assertEqual(cm.exception.code, "grant_not_trusted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
