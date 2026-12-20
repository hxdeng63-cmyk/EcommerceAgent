# -*- coding: utf-8 -*-
"""M6-B3 candidate tests (revision2): services/m6_authority_v2.py — root trust anchor + expiry (RC3/RC4).

标注：**SYNTHETIC fixtures**（FixtureTrust 为内存对象，origin 明确非生产）；生产信任根只读真实 root 策略文件（批准列表为空）并只做拒绝断言。
不连任何 DB/RF；不写 live 文件；-B 无 pycache；不创建任何真实 authority/registry/grant。
"""
from __future__ import annotations

import importlib.util as _ilu
import contextlib
import copy as _copy
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]   # candidate_source -> M6-B3 -> implementation -> docs -> repo root
# (source28, R1/N5 portability) unit scratch = a FRESH short-lived temp dir through tempfile.mkdtemp at import time — the logged-child harness routes every
# mkdtemp (also from copy-only suites with older constants) into the CURRENT allowed output dir (its short `u/` tree), so no author live directory is
# hard-coded (the source27 literal s27_a4 broke the independent reviewer's run under a new live) and no old scratch tree is ever written.
SCRATCH = Path(tempfile.mkdtemp(prefix="t_auth_"))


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


AUTH = A


class ExecutionScopeTests(unittest.TestCase):
    """revision9 (ROOT-R8-PROBE-CAP)：execution_scope 形状层 + scope_allows 阶段门禁；registry tuple 绑定由 RegistryTrustView 测试（operator 套件）。"""

    def test_scope_shape_missing_unknown_and_invalid(self):
        rec = {"execution_scope": "probe", "scope_n_keys": 3, "scope_probe_keys_sha256": "a" * 64}
        self.assertEqual(AUTH.scope_of(rec)["execution_scope"], "probe")
        for bad, code in (({}, "execution_scope_missing"), ({"execution_scope": "everything"}, "execution_scope_unknown"), ({"execution_scope": None}, "execution_scope_missing"),
                          ({"execution_scope": "probe"}, "execution_scope_invalid"), ({"execution_scope": "probe", "scope_n_keys": 4, "scope_probe_keys_sha256": "a" * 64}, "execution_scope_invalid"),
                          ({"execution_scope": "probe", "scope_n_keys": True, "scope_probe_keys_sha256": "a" * 64}, "execution_scope_invalid"),
                          ({"execution_scope": "probe", "scope_n_keys": 3}, "execution_scope_invalid"), ("initialize_ok", {"execution_scope": "initialize"})):
            if bad == "initialize_ok":
                AUTH.scope_of(code); continue
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_of(bad)
            self.assertEqual(cm.exception.code, code, bad)
        self.assertEqual(AUTH.CANONICAL["execution_scope_rule"], "m6-execution-scope@1"); self.assertEqual(set(AUTH.EXECUTION_SCOPES), {"initialize", "probe", "full", "initialize_recovery", "window"})   # (source30) + window

    def test_scope_allows_matrix(self):
        init = {"execution_scope": "initialize"}; probe = {"execution_scope": "probe", "scope_n_keys": 3, "scope_probe_keys_sha256": "a" * 64}; full = {"execution_scope": "full"}
        ps = {"plan": {"probe": {"keys": ["a", "b", "c"]}}}
        AUTH.scope_allows(init, stage="initialize", action="initialize"); AUTH.scope_allows(probe, stage="initialize", action="initialize")
        for st in ("probe", "full"):
            for rec in (init,):
                with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_allows(rec, stage=st, action="create_dataset", plan_state=ps, n_keys=3)
                self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")
        AUTH.scope_allows(probe, stage="probe", action="create_dataset", plan_state=ps, n_keys=3)
        with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_allows(probe, stage="full", action="create_dataset", plan_state=ps, n_keys=7)
        self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")                         # the ROOT-R8-PROBE-CAP: shared create_dataset never upgrades to full
        for n in (None, 0, 4):
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_allows(probe, stage="probe", action="upload", plan_state=ps, n_keys=n)
            self.assertEqual(cm.exception.code, "execution_scope_cap_exceeded")
        AUTH.scope_allows(full, stage="full", action="create_dataset", plan_state=ps, n_keys=7); AUTH.scope_allows(full, stage="probe", action="probe", plan_state=ps, n_keys=3)
        AUTH.scope_allows(full, stage="initialize", action="initialize")                                   # initialize is action-gated, not scope-gated (any scope may provision if it carries the action)
        with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_allows(probe, stage="weird", action="upload", plan_state=ps, n_keys=3)
        self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")


class RecoveryScopeTests(unittest.TestCase):
    """revision12：initialize_recovery 独立 scope/action；scope_of 形状校验（adoption path/sha/origin/snapshot 必填且 fail-closed）；stage 隔离。"""

    def test_recovery_scope_shape_and_stage_isolation(self):
        rec = {"execution_scope": "initialize_recovery", "owned_partial_adoption_path": "docs/implementation/runtime/x.json", "owned_partial_adoption_sha256": "a" * 64,
               "owned_partial_origin_attempt_id": "M6-B3-initialize-only-v3", "owned_partial_snapshot_sha256": "b" * 64}
        self.assertEqual(AUTH.scope_of(rec)["execution_scope"], "initialize_recovery")
        for bad, code in (({k: v for k, v in rec.items() if k != "owned_partial_adoption_path"}, "execution_scope_invalid"),
                          ({**rec, "owned_partial_adoption_sha256": "zz"}, "execution_scope_invalid"),
                          ({**rec, "owned_partial_adoption_path": "../x.json"}, "execution_scope_invalid"),
                          ({**rec, "owned_partial_adoption_path": "deploy/doris/.env.local"}, "execution_scope_invalid"),
                          ({**rec, "owned_partial_adoption_path": "doris514-m6-readonly.json"}, "execution_scope_invalid"),
                          ({**rec, "owned_partial_origin_attempt_id": "other"}, "execution_scope_invalid")):
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_of(bad)
            self.assertEqual(cm.exception.code, code, bad)
        AUTH.scope_allows(rec, stage="initialize_recovery", action="initialize_recovery")
        for st in ("initialize", "probe", "full"):
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_allows(rec, stage=st, action="initialize")
            self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")                       # recovery record never runs other stages
        for other in ({"execution_scope": "initialize"}, {"execution_scope": "full"}, {"execution_scope": "probe", "scope_n_keys": 3, "scope_probe_keys_sha256": "a" * 64}):
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_allows(other, stage="initialize_recovery", action="initialize_recovery")
            self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")                       # old grants never gain recovery
        self.assertIn("initialize_recovery", AUTH.CANONICAL["actions"]); self.assertEqual(AUTH.RECOVERY_ACTION, "initialize_recovery")

    def test_load_owned_partial_adoption_sha_contract_and_mismatch(self):
        import hashlib, json as _json, tempfile
        from pathlib import Path as _P
        with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
            d = _P(d); repo = d / "repo"; (repo / "docs").mkdir(parents=True)
            snap = {"tables": ["m6_review_text_v2"], "row_counts": {}, "schema_rows_sha256": {"m6_review_text_v2": "a" * 64}, "users": [{"user": "commerce_kb514_m6ro", "host": "172.20.0.1"}]}
            doc = {"authority": "root", "record_type": AUTH.ADOPTION_RECORD_TYPE, "stage": "M6-B3", "status": AUTH.ADOPTION_STATUS, "origin_attempt_id": "M6-B3-initialize-only-v3", "origin_plan_sha256": "c" * 64,
                   "corpus_version": "1" * 64, "index_version": "2" * 64, "target": {"db": "commerce_kb514_reviews_m6v1", "tables": ["m6_review_text_v2", "m6_review_index_map_v2"], "users": snap["users"]},
                   "snapshot": snap, "snapshot_sha256": AUTH.hashlib.sha256(_json.dumps(snap, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest(),
                   "recovery_contract": {"required_scope": "initialize_recovery", "required_action": "initialize_recovery", "required_grant_file_hash_binding": True, "no_create_drop_grant_or_row_DML": True, "no_permission_from_this_record_alone": True}}
            f = repo / "docs" / "adoption.json"; f.write_text(_json.dumps(doc, sort_keys=True), encoding="utf-8"); sha = hashlib.sha256(f.read_bytes()).hexdigest()
            rec = {"owned_partial_adoption_path": "docs/adoption.json", "owned_partial_adoption_sha256": sha, "owned_partial_origin_attempt_id": "M6-B3-initialize-only-v3", "owned_partial_snapshot_sha256": doc["snapshot_sha256"],
                   "execution_plan_sha256": "c" * 64, "corpus_version": "1" * 64, "index_version": "2" * 64, "target": doc["target"]}
            got = AUTH.load_owned_partial_adoption(repo, rec); self.assertEqual(got["origin_attempt_id"], "M6-B3-initialize-only-v3")
            # (author17) the HISTORICAL origin plan may differ from the CURRENT plan: the loader must accept origin != current (form-only check on the origin plan)
            got2 = AUTH.load_owned_partial_adoption(repo, {**rec, "execution_plan_sha256": "9" * 64}); self.assertEqual(got2["origin_plan_sha256"], "c" * 64)
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.load_owned_partial_adoption(repo, {**rec, "owned_partial_adoption_path": "docs/missing.json", "owned_partial_adoption_sha256": "0" * 64})
            self.assertEqual(cm.exception.code, "adoption_missing")
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.load_owned_partial_adoption(repo, {**rec, "owned_partial_adoption_sha256": "0" * 64})
            self.assertEqual(cm.exception.code, "adoption_sha_mismatch")                                   # same path, wrong bound sha
            # malformed historical origin plan (not 64hex) still refuses
            bad_doc = {**doc, "origin_plan_sha256": "not-hex"}; (repo / "docs" / "bad_origin.json").write_text(_json.dumps(bad_doc, sort_keys=True), encoding="utf-8")
            bad_sha = hashlib.sha256((repo / "docs" / "bad_origin.json").read_bytes()).hexdigest()
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.load_owned_partial_adoption(repo, {**rec, "owned_partial_adoption_path": "docs/bad_origin.json", "owned_partial_adoption_sha256": bad_sha})
            self.assertEqual(cm.exception.code, "adoption_invalid")
            for label, patch, code in (("sha_substituted", {"owned_partial_adoption_sha256": "0" * 64}, "adoption_sha_mismatch"), ("origin_mismatch", {"owned_partial_origin_attempt_id": "M6-B3-initialize-only-v2"}, "adoption_origin_mismatch"),
                                       ("snapshot_mismatch", {"owned_partial_snapshot_sha256": "e" * 64}, "adoption_snapshot_mismatch"),
                                       ("missing_binding", {"owned_partial_adoption_path": None}, "adoption_binding_missing"), ("forbidden_path", {"owned_partial_adoption_path": "deploy/doris/.env.local"}, "adoption_path_forbidden")):
                with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.load_owned_partial_adoption(repo, {**rec, **patch})
                self.assertEqual(cm.exception.code, code, label)


class WindowScopeTests(unittest.TestCase):
    """source30（R2 第 5 页）：window scope 形状——九个 scope_window_* 绑定键**全部必填**且范围 fail-closed；阶段隔离——window 记录只跑 stage window，probe/full/initialize/
    initialize_recovery 记录永不携带窗口键、也永不授权窗口语义；registry tuple 把九个键全部绑定（approve_grant require_tuple_keys）。"""

    W = {"execution_scope": "window", "scope_window_id": "w003", "scope_window_offset": 6000, "scope_window_n_keys": 2000, "scope_window_keys_sha256": "c" * 64,
         "scope_window_attempt": 1, "scope_window_max_attempts": 3, "scope_window_reparse_budget": 1, "scope_window_deadline_s": 2700, "scope_window_predecessor_id": "w002"}

    def test_window_scope_shape_fail_closed(self):
        rec = dict(self.W); sc = AUTH.scope_of(rec)
        self.assertEqual(sc["execution_scope"], "window"); self.assertEqual(sc["scope_window_id"], "w003"); self.assertEqual(sc["scope_window_predecessor_id"], "w002")
        self.assertEqual(tuple(k for k in sc if k.startswith("scope_window_")), AUTH.WINDOW_KEYS)                       # the returned scope carries all nine binding keys
        self.assertEqual(len(AUTH.WINDOW_KEYS), 9)
        for k in AUTH.WINDOW_KEYS:                                                           # every binding key is REQUIRED
            bad = {kk: v for kk, v in rec.items() if kk != k}
            with self.subTest(missing=k):
                with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_of(bad)
                self.assertEqual(cm.exception.code, "execution_scope_invalid")
        for patch, why in (({"scope_window_id": "window3"}, "id form"), ({"scope_window_id": "w3x"}, "id form 2"), ({"scope_window_offset": -1}, "negative offset"), ({"scope_window_offset": True}, "bool"),
                           ({"scope_window_n_keys": 0}, "empty slice"), ({"scope_window_n_keys": 2001}, "above the cap"), ({"scope_window_n_keys": "2000"}, "string"),
                           ({"scope_window_keys_sha256": "C" * 64}, "not lower hex"), ({"scope_window_keys_sha256": "c" * 63}, "short"), ({"scope_window_attempt": 0}, "attempt 0"),
                           ({"scope_window_attempt": 4}, "attempt above the max"), ({"scope_window_max_attempts": 0}, "max 0"), ({"scope_window_max_attempts": 4}, "max above 3"),
                           ({"scope_window_reparse_budget": 2}, "reparse above the budget"), ({"scope_window_reparse_budget": -1}, "negative reparse"), ({"scope_window_deadline_s": 0}, "deadline 0"),
                           ({"scope_window_deadline_s": 2701}, "deadline above the cap"), ({"scope_window_predecessor_id": "w003"}, "predecessor == self"), ({"scope_window_predecessor_id": None}, "predecessor None"),
                           ({"scope_window_predecessor_id": "prev"}, "predecessor form")):
            with self.subTest(why):
                with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_of({**rec, **patch})
                self.assertEqual(cm.exception.code, "execution_scope_invalid")
        AUTH.scope_of({**rec, "scope_window_max_attempts": 1, "scope_window_attempt": 1, "scope_window_reparse_budget": 0, "scope_window_predecessor_id": ""})   # boundary values are valid ('' = first window)
        # old permits never carry window keys: a probe / full / initialize / recovery record with ANY window key is refused
        for other in ({"execution_scope": "probe", "scope_n_keys": 3, "scope_probe_keys_sha256": "a" * 64}, {"execution_scope": "full"}, {"execution_scope": "initialize"},
                      {"execution_scope": "initialize_recovery", "owned_partial_adoption_path": "docs/x.json", "owned_partial_adoption_sha256": "a" * 64, "owned_partial_origin_attempt_id": "M6-B3-initialize-only-v3", "owned_partial_snapshot_sha256": "b" * 64}):
            AUTH.scope_of(other)
            with self.subTest(other["execution_scope"]):
                with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_of({**other, "scope_window_id": "w000"})
                self.assertEqual(cm.exception.code, "execution_scope_invalid")

    def test_window_scope_stage_isolation_and_cap(self):
        rec = dict(self.W)
        AUTH.scope_allows(rec, stage="window", action="create_dataset", n_keys=2000); AUTH.scope_allows(rec, stage="window", action="upload", n_keys=1)   # only inside the slice cap
        for n in (None, 0, 2001, "x"):
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_allows(rec, stage="window", action="upload", n_keys=n)
            self.assertEqual(cm.exception.code, "execution_scope_cap_exceeded")
        for st in ("initialize", "probe", "full", "initialize_recovery"):
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_allows(rec, stage=st, action="initialize", n_keys=1)
            self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")                     # a window record never runs any other stage
        for other in ({"execution_scope": "probe", "scope_n_keys": 3, "scope_probe_keys_sha256": "a" * 64}, {"execution_scope": "full"}, {"execution_scope": "initialize"},
                      {"execution_scope": "initialize_recovery", "owned_partial_adoption_path": "docs/x.json", "owned_partial_adoption_sha256": "a" * 64, "owned_partial_origin_attempt_id": "M6-B3-initialize-only-v3", "owned_partial_snapshot_sha256": "b" * 64}):
            with self.subTest(other["execution_scope"]):
                with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_allows(other, stage="window", action="create_dataset", n_keys=1)
                self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")                   # old real permits never authorize the window stage
        self.assertEqual(AUTH.EXECUTION_SCOPES["window"], {"label": "window_slice", "stages": ("window",), "max_keys": AUTH.WINDOW_KEYS_MAX}); self.assertEqual(AUTH.WINDOW_KEYS_MAX, 2000)

    def test_registry_tuple_binds_every_window_key(self):
        class _Capture:
            def __init__(self): self.kw = None
            def approve_record(self, kind, record, *, now, extra_checks=None, require_tuple_keys=()):
                self.kw = {"kind": kind, "require": tuple(require_tuple_keys), "check": extra_checks, "record": record}; return "sha"
        anchor = _Capture(); view = AUTH.RegistryTrustView(anchor)
        rec = _grant(allowed_actions=["create_dataset", "upload", "parse", "load_index_map"], **self.W)
        self.assertEqual(view.approve_grant(rec, plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="upload", now=NOW), "sha")
        self.assertEqual(anchor.kw["kind"], "execution")
        self.assertEqual(anchor.kw["require"], ("execution_scope",) + AUTH.WINDOW_KEYS)                 # the nine binding keys are registered with the record
        self.assertEqual(anchor.kw["record"], rec)
        # a registry tuple carrying a different window binding refuses the copied grant (grant_tuple_mismatch) — a trimmed / re-bound permit is not authorization
        for k, v in (("scope_window_n_keys", 1500), ("scope_window_offset", 5000), ("scope_window_keys_sha256", "d" * 64), ("scope_window_id", "w004"), ("scope_window_attempt", 2), ("scope_window_predecessor_id", "w001")):
            with self.subTest(k):
                with self.assertRaises(AUTH.TrustRefused) as cm: anchor.kw["check"]({"allowed_actions": ["upload"], "tuple": {**self.W, k: v}})
                self.assertEqual(cm.exception.code, "grant_tuple_mismatch")
        anchor.kw["check"]({"allowed_actions": ["upload"], "tuple": dict(self.W)})                        # identical binding passes
        with self.assertRaises(AUTH.TrustRefused) as cm: anchor.kw["check"]({"allowed_actions": ["parse"], "tuple": dict(self.W)})
        self.assertEqual(cm.exception.code, "grant_action_forbidden")
        with self.assertRaises(AUTH.TrustRefused) as cm: view.approve_grant({**rec, "execution_plan_sha256": "0" * 64}, plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="upload", now=NOW)
        self.assertEqual(cm.exception.code, "grant_tuple_mismatch")
        # a probe record (old real permit) binds no window key: its tuple requirement stays the revision9 shape
        probe = _grant(allowed_actions=["probe"], execution_scope="probe", scope_n_keys=3, scope_probe_keys_sha256="a" * 64)
        view.approve_grant(probe, plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="probe", now=NOW)
        self.assertEqual(anchor.kw["require"], ("execution_scope", "scope_probe_keys_sha256", "scope_n_keys"))


class CurrentPlanGateTests(unittest.TestCase):
    """author17 条件 2/3：CURRENT 记录的 plan 只对 LOADED 当前计划校验（CLI/Operator：plan 文件 SHA == 记录绑定；registry tuple；0 adapter 拒），
    绝不与历史 origin 比对。registry tuple 含 execution_plan_sha256 的核验在 approve_record（tuple_mismatch）。"""
    def test_current_plan_tuple_mismatch_refused_by_registry(self):
        rec = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "a" * 64, "corpus_version": "1" * 64, "index_version": "2" * 64,
               "dataset_name": "kb514_reviews_m6v2", "target": {"db": "commerce_kb514_reviews_m6v1", "tables": ["m6_review_text_v2", "m6_review_index_map_v2"]}, "allowed_actions": ["initialize_recovery"], "expires_at": "2030-01-01T00:00:00+08:00",
               "execution_scope": "initialize_recovery", "owned_partial_adoption_path": "docs/x.json", "owned_partial_adoption_sha256": "b" * 64, "owned_partial_origin_attempt_id": "M6-B3-initialize-only-v3", "owned_partial_snapshot_sha256": "c" * 64}
        # grant_tuple_mismatch: RegistryTrustView compares the record's plan sha with the LOADED plan sha passed by the caller (expected from the loaded plan)
        class A:
            def approve_record(self, kind, record, *, now, extra_checks=None, require_tuple_keys=()): raise AssertionError("must not be reached")
        with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.RegistryTrustView(A()).approve_grant(rec, plan_sha256="f" * 64, corpus_version="1" * 64, index_version="2" * 64, action="initialize_recovery", now=None)
        self.assertEqual(cm.exception.code, "grant_tuple_mismatch")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class OwnedPartialProbeV2ChainTests(unittest.TestCase):
    """revision19 (ROOT-R18): the typed m6-owned-partial-probe@2 loader validates SEMANTIC LINKS (not only sha pins) between the root doc and its pinned
    origin receipt / historical raw plan / readonly review / root disposition / live audit. Positive = the REAL root v2 doc vs the REAL current plan built by
    the real zero-connection builder; negatives = a synthetic chain whose links are forged (the pins themselves are sha-bound, so the forged chain is
    registered with its OWN consistent shas to prove the semantic checks — not the sha checks — refuse). 0 adapters / 0 private / 0 network."""

    REAL = "docs/implementation/runtime/M6-B3_owned_partial_probe_v5_rf_dataset_root_adoption.json"

    def _current_state(self, d):
        import contextlib, io, hashlib
        spec = _ilu.spec_from_file_location("m6_auth_t_r19_builder", CAND / "ops/reviews/m6_reviews_cli.py"); rc = _ilu.module_from_spec(spec); sys.modules["m6_auth_t_r19_builder"] = rc; spec.loader.exec_module(rc)
        out = Path(d) / "r16"; out.mkdir(parents=True, exist_ok=True)
        with contextlib.redirect_stdout(io.StringIO()):
            rc.main(["plan", "--corpus-dir", str(REPO / "docs/implementation/M6-B3/preparation/corpus"), "--out-dir", str(out)])
        E = _load("m6_auth_t_r19_exec", CAND / "services/m6_review_execution_v2.py")
        sha = hashlib.sha256((out / "execution_plan.json").read_bytes()).hexdigest()
        return E.load_execution_plan(out / "execution_plan.json", expected_file_sha256=sha)

    def test_real_v2_doc_vs_real_current_plan_positive(self):
        real_sha = self._sha(REPO / self.REAL); self.assertEqual(real_sha, "7a0f13f68f2ec8da2641c9f200865523ffdb70cd7a100760a6de224a66eb2b5d")
        with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
            st = self._current_state(d)
            rec = {"execution_scope": "probe", "scope_n_keys": 3, "owned_partial_probe_adoption_path": self.REAL, "owned_partial_probe_adoption_sha256": real_sha}
            doc = A.load_owned_partial_probe_v2(REPO, rec, st)                                           # every semantic link holds for the REAL chain
            self.assertEqual(doc["RF_target"]["id"], "0cd2be53fae6430f989352b96b6cacbe"); self.assertEqual(doc["RF_target"]["config_observed_sha256"], "8bfba0af725d78f84a811f4ce34d55a7f4cd94bfbbe0deaa01f4388c827b716b")
            self.assertEqual(doc["origin_execution_plan_sha256"], "7e3c764c2437db7d713d98fcd4ab1aac491785a7b7767b06676342b0a33293a0")
            self.assertEqual({doc["origin_execution_plan_sha256"], st["plan_file_sha256"], "7b5855ad6b89decc5e43b7757d52136025394744825bf287f33b30b66873e778"}.__len__(), 3)   # three distinct identities

    @staticmethod
    def _sha(p): import hashlib; return hashlib.sha256(Path(p).read_bytes()).hexdigest()

    def test_forged_semantic_links_refused_even_with_consistent_shas(self):
        """Build a synthetic chain whose FILES hash to the doc-declared shas (so the sha layer passes) but whose CONTENT breaks one semantic link each."""
        real = json.loads((REPO / self.REAL).read_bytes()); real_plan = json.loads((REPO / "docs/implementation/M6-B3/execution_implementation_r14/execution_plan.json").read_bytes())
        receipt = json.loads((REPO / real["origin_dataset_created_receipt_path"]).read_bytes()); review = json.loads((REPO / real["independent_readonly_review"]).read_bytes())
        disp = json.loads((REPO / real["root_readonly_disposition"]).read_bytes()); audit = json.loads((REPO / real["audit_result"]).read_bytes())
        with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
            st = self._current_state(d)
            # synthetic RF snapshot with a SYNTHETIC id and the digest of the synthetic applied config (independent of the real 8bf…)
            E = _load("m6_auth_t_r19_exec2", CAND / "services/m6_review_execution_v2.py")
            applied = {"GeneralChunker:SixApplesFall": {"chunk_token_size": 512, "delimiters": ["\n"], "overlapped_percent": 0, "children_delimiters": []},
                       "Extractor:AutoExtractDefault": {"keywords": {"top_n": 0}, "questions": {"top_n": 0}, "tags": {"top_n": 0}, "summary": {"enabled": False}, "metadata": {"enabled": False}, "llm_id": "SYNTHETIC-LLM@SYNTHETIC"}}
            DS = "a" * 32; obs = {**applied, "parser_id": "general"}; cfg_sha = E.digest(obs)
            def mk(mutate_receipt=lambda r: None, mutate_review=lambda r: None, mutate_disp=lambda x: None, mutate_audit=lambda x: None, mutate_plan=lambda p: None):
                dd = Path(d) / "chain"; (dd / "docs/implementation/runtime").mkdir(parents=True, exist_ok=True); (dd / "docs/implementation/M6-B3/execution_implementation_r14").mkdir(parents=True, exist_ok=True); (dd / "Temp/rc").mkdir(parents=True, exist_ok=True)   # per-case subTests re-enter mk()
                pl_ = json.loads(json.dumps(st["plan"])); pl_["synthetic_origin_note"] = "revision19 synthetic historical origin plan (same identity, earlier plan)"; mutate_plan(pl_)
                (dd / "docs/implementation/M6-B3/execution_implementation_r14/execution_plan.json").write_text(json.dumps(pl_, sort_keys=True), encoding="utf-8")
                osha_ = self._sha(dd / "docs/implementation/M6-B3/execution_implementation_r14/execution_plan.json")      # historical raw origin plan written FIRST
                # (revision20) the origin receipt is built with plan_sha256 == the WRITTEN origin plan sha, then mutate_receipt is applied LAST and the
                # receipt is written/pinned — a forged plan_sha256 is never silently repaired afterwards
                rec_ = {**receipt, "corpus_version": st["corpus_version"], "index_version": st["index_version"], "dataset_id": DS, "name": st["dataset_name"], "embedding_model": st["plan"]["index_identity"]["embedding_model"], "parser_config_applied_observed": cfg_sha, "plan_sha256": osha_}
                mutate_receipt(rec_)
                (dd / "Temp/rc/receipt.json").write_text(json.dumps(rec_, sort_keys=True), encoding="utf-8")
                ident = {"id": DS, "name": st["dataset_name"], "embedding_model": st["plan"]["index_identity"]["embedding_model"], "parser_id": "general", "absent": False, "identity_matches_receipt": True}
                cfg = {"observed_config_sha256": cfg_sha, "matches_frozen_attempt_receipt": True, "all_critical_leaves_typed_equal": True, "leaf_proofs": review["partial_server_facts"]["rf_config"]["leaf_proofs"]}
                facts = {**review["partial_server_facts"], "rf_identity": ident, "rf_config": cfg}
                rv_ = {**review, "producer_session": "session-synth", "producer_actual_turn": 1, "code_producer_actual_turn": 1, "code_revision": 19, "partial_server_facts": facts}; mutate_review(rv_)
                (dd / "docs/implementation/runtime/review.json").write_text(json.dumps(rv_, sort_keys=True), encoding="utf-8")
                dp_ = {**disp, "partial_server_facts": facts, "review": "docs/implementation/runtime/review.json", "review_sha256": self._sha(dd / "docs/implementation/runtime/review.json")}; mutate_disp(dp_)   # disposition pins the SYNTHETIC review
                (dd / "docs/implementation/runtime/disp.json").write_text(json.dumps(dp_, sort_keys=True), encoding="utf-8")
                au_ = {**audit, "rf_target": ident, "rf_config_proof": {**audit["rf_config_proof"], "observed_config_sha256": cfg_sha}}; mutate_audit(au_)
                (dd / "docs/implementation/runtime/audit.json").write_text(json.dumps(au_, sort_keys=True), encoding="utf-8")
                crit = E.verify_parser_readback(obs)["observed_subset"]
                doc = {"authority": "root", "record_type": "m6-owned-partial-probe@2", "stage": "M6-B3", "status": "owned_text_rows_and_empty_rf_dataset_index_pending", "origin_attempt_id": "M6-B3-probe-synth",
                       "origin_producer_session": "session-synth", "origin_producer_actual_turn": 1, "origin_code_producer_actual_turn": 1, "origin_code_revision": 19,
                       "corpus_version": st["corpus_version"], "index_version": st["index_version"], "index_identity_sha256": st["index_version"],
                       "origin_execution_plan_path": "docs/implementation/M6-B3/execution_implementation_r14/execution_plan.json",
                       "origin_execution_plan_sha256": self._sha(dd / "docs/implementation/M6-B3/execution_implementation_r14/execution_plan.json"),
                       "target": {"db": st["plan"]["new_db"], "tables": list(st["plan"]["tables"])}, "dw_parent": dict(st["plan"]["index_identity"]["dw_parent"]),
                       "corpus_witnesses": {k: st["plan"]["inputs"][k] for k in ("corpus_manifest_sha256", "accepted_keys_sha256", "sanitized_reviews_sha256", "raw_source_data_version")},
                       "probe_keys": list(st["plan"]["probe"]["keys"]), "RF_target": {"id": DS, "name": st["dataset_name"], "embedding_model": st["plan"]["index_identity"]["embedding_model"], "parser_id": "general", "absent": False,
                           "owned": True, "identity_matches_receipt": True, "state": "owned_empty_unpublished_dataset", "documents_verified": 0, "documents_short_page_complete": True, "config_observed_sha256": cfg_sha,
                           "critical_leaves_typed_equal": True, "critical_observed": crit},
                       "physical_ownership_adopted": True, "runtime_usability_approved": False, "actual_probe_completed": False, "actual_retry_authorized": False, "actual_full_load_or_index_authorized": False, "release_authorized": False, "default_activation": False,
                       "independent_readonly_review": "docs/implementation/runtime/review.json", "independent_readonly_review_sha256": self._sha(dd / "docs/implementation/runtime/review.json"),
                       "root_readonly_disposition": "docs/implementation/runtime/disp.json", "root_readonly_disposition_sha256": self._sha(dd / "docs/implementation/runtime/disp.json"),
                       "audit_result": "docs/implementation/runtime/audit.json", "audit_result_sha256": self._sha(dd / "docs/implementation/runtime/audit.json"),
                       "origin_dataset_created_receipt_path": "Temp/rc/receipt.json", "origin_dataset_created_receipt_sha256": self._sha(dd / "Temp/rc/receipt.json")}
                (dd / "docs/implementation/runtime/v2.json").write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
                rec = {"execution_scope": "probe", "scope_n_keys": 3, "owned_partial_probe_adoption_path": "docs/implementation/runtime/v2.json", "owned_partial_probe_adoption_sha256": self._sha(dd / "docs/implementation/runtime/v2.json")}
                return dd, rec
            # positive synthetic chain passes (all links consistent)
            dd, rec = mk(); A.load_owned_partial_probe_v2(dd, rec, st)
            executed = []
            # each forged link refuses with its exact code (sha layer passes by construction)
            cases = [("receipt_plan", dict(mutate_receipt=lambda r: r.__setitem__("plan_sha256", "f" * 64)), "owned_partial_probe_origin_receipt_mismatch"),
                     ("receipt_status_usable", dict(mutate_receipt=lambda r: r.__setitem__("status", "ok")), "owned_partial_probe_origin_receipt_mismatch"),
                     ("receipt_id", dict(mutate_receipt=lambda r: r.__setitem__("dataset_id", "e" * 32)), "owned_partial_probe_origin_receipt_mismatch"),
                     ("origin_plan_cv", dict(mutate_plan=lambda p: p.__setitem__("corpus_version", "0" * 64)), "owned_partial_probe_origin_mismatch"),
                     ("origin_plan_parser_config", dict(mutate_plan=lambda p: p["index_identity"].__setitem__("parser_config", {"chunk_token_num": 1})), "owned_partial_probe_origin_mismatch"),
                     ("review_verdict", dict(mutate_review=lambda r: r.__setitem__("verdict", "fail")), "owned_partial_probe_chain_mismatch"),
                     ("review_identity", dict(mutate_review=lambda r: r["partial_server_facts"].__setitem__("rf_identity", {**r["partial_server_facts"]["rf_identity"], "id": "e" * 32})), "owned_partial_probe_chain_mismatch"),
                     ("review_zero_docs_flag", dict(mutate_review=lambda r: r.__setitem__("zero_documents_verified", False)), "owned_partial_probe_chain_mismatch"),
                     ("disposition_verdict", dict(mutate_disp=lambda x: x.__setitem__("readonly_audit_verdict", "fail")), "owned_partial_probe_chain_mismatch"),
                     ("audit_mutations", dict(mutate_audit=lambda x: x.__setitem__("mutations", 1)), "owned_partial_probe_chain_mismatch"),
                     ("audit_docs_nonzero", dict(mutate_audit=lambda x: x.__setitem__("rf_documents", {**x["rf_documents"], "count": 1, "empty": False})), "owned_partial_probe_chain_mismatch"),
                     ("audit_config_proof", dict(mutate_audit=lambda x: x["rf_config_proof"].__setitem__("observed_config_sha256", "9" * 64)), "owned_partial_probe_chain_mismatch")]
            for label, kw, want in cases:                                                      # per-case subTest: an early mismatch cannot hide later cases
                with self.subTest(label):
                    dd, rec = mk(**kw)
                    with self.assertRaises(A.TrustRefused, msg=label) as cm: A.load_owned_partial_probe_v2(dd, rec, st)
                    self.assertEqual(cm.exception.code, want, (label, cm.exception.code, cm.exception.detail))
                    executed.append((label, cm.exception.code))
            self.assertEqual(len(executed), len(cases)); self.assertEqual([l for l, _ in executed], [c[0] for c in cases])   # every case executed to its exact code


class OwnedPartialProbeV1LegacyTextTests(unittest.TestCase):
    """revision23 (root clarification): the LEGACY text-only root record m6-owned-partial-probe@1 / owned_text_rows_index_pending (owned text rows, index map 0,
    RF historically ABSENT) is bound by the SAME probe pair keys as @2 and must be authenticated by a TYPED dispatcher AFTER the canonical registry gate and
    BEFORE any adapter: @1 text-only vs @2 owned-empty-RF, unknown/malformed refused, never a fallback. Positive = the REAL ROOTv3 doc vs the REAL current plan
    (pure public-file compat, 0 adapters / 0 network / 0 private); negatives = the real chain copied into a scratch repo with ONE forged semantic link each,
    registered with its OWN consistent shas (so the sha layer passes and the SEMANTIC checks refuse). The initialization-recovery pair
    (m6-owned-partial-initialization@1 + owned_partial_adoption_*) is a different contract and is not exercised here."""

    REAL = "docs/implementation/runtime/M6-B3_owned_partial_probe_v3_root_adoption.json"
    REAL_SHA = "6fb912cdb3375c58ed14cb02d06e5133024a52eb9c9bb58e158705b7a0f72213"
    REAL_V2 = "docs/implementation/runtime/M6-B3_owned_partial_probe_v5_rf_dataset_root_adoption.json"
    REAL_V2_SHA = "7a0f13f68f2ec8da2641c9f200865523ffdb70cd7a100760a6de224a66eb2b5d"
    ORIGIN = "c959d3b931299e69e4f7a9cd60a3b23ed96f1221e60730abf1fd17eca43c2917"
    CREATION = "7b5855ad6b89decc5e43b7757d52136025394744825bf287f33b30b66873e778"

    def _current_state(self, d):
        return OwnedPartialProbeV2ChainTests("test_real_v2_doc_vs_real_current_plan_positive")._current_state(d)

    @staticmethod
    def _sha(p): import hashlib; return hashlib.sha256(Path(p).read_bytes()).hexdigest()

    def _rec(self, rel, sha): return {"execution_scope": "probe", "scope_n_keys": 3, "owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha}

    def test_real_v1_doc_vs_real_current_plan_positive_and_typed_dispatcher_variants(self):
        self.assertEqual(self._sha(REPO / self.REAL), self.REAL_SHA)
        real = json.loads((REPO / self.REAL).read_bytes())
        self.assertEqual((real["record_type"], real["status"], real["origin_execution_plan_sha256"]), ("m6-owned-partial-probe@1", "owned_text_rows_index_pending", self.ORIGIN))
        with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
            st = self._current_state(d)                                                  # REAL current plan built by the real zero-connection builder
            typed = A.load_owned_partial_probe(REPO, self._rec(self.REAL, self.REAL_SHA), st)
            self.assertEqual((typed["variant"], typed["record_type"], typed["rf_ownership"]), ("text_only_v1", "m6-owned-partial-probe@1", False))
            doc = typed["doc"]
            self.assertEqual(doc["origin_execution_plan_sha256"], self.ORIGIN); self.assertNotEqual(self.ORIGIN, st["plan_file_sha256"])
            self.assertEqual((doc["row_counts"]["m6_review_text_v2"], doc["row_counts"]["m6_review_index_map_v2"], len(doc["text_rows"])), (3, 0, 3))
            self.assertEqual(sorted(doc["probe_keys"]), sorted(st["plan"]["probe"]["keys"]))
            self.assertEqual((doc["RF_target"]["absent"], doc["RF_target"]["returned"]), (True, []))                 # historical absent snapshot, never an adoption
            self.assertEqual(A.load_owned_partial_probe_v1(REPO, self._rec(self.REAL, self.REAL_SHA), st), doc)          # the v1 loader is the dispatcher's @1 arm
            # the REAL @2 doc still dispatches to its own (unchanged) validator; the three plan identities stay apart
            t2 = A.load_owned_partial_probe(REPO, self._rec(self.REAL_V2, self.REAL_V2_SHA), st)
            self.assertEqual((t2["variant"], t2["rf_ownership"], t2["doc"]["RF_target"]["id"]), ("rf_partial_v2", True, "0cd2be53fae6430f989352b96b6cacbe"))
            self.assertEqual(len({self.ORIGIN, t2["doc"]["origin_execution_plan_sha256"], st["plan_file_sha256"], self.CREATION}), 4)
            # unknown record_type refuses through the dispatcher (never a fallback to either variant); a half pair refuses at the pair shape
            dd = Path(d) / "unk"; (dd / "docs/implementation/runtime").mkdir(parents=True); (dd / "docs/implementation/runtime/u.json").write_text(json.dumps({**real, "record_type": "m6-owned-partial-probe@3"}), encoding="utf-8")
            with self.assertRaises(A.TrustRefused) as cm: A.load_owned_partial_probe(dd, self._rec("docs/implementation/runtime/u.json", self._sha(dd / "docs/implementation/runtime/u.json")), st)
            self.assertEqual(cm.exception.code, "owned_partial_probe_invalid")
            for half in ({"owned_partial_probe_adoption_path": self.REAL}, {"owned_partial_probe_adoption_sha256": self.REAL_SHA}, {"owned_partial_probe_adoption_path": self.REAL, "owned_partial_probe_adoption_sha256": "nothex"}):
                with self.assertRaises(A.TrustRefused) as cm: A.load_owned_partial_probe(REPO, half, st)
                self.assertEqual(cm.exception.code, "owned_partial_probe_binding_invalid", (half, cm.exception.code))
            # @2-shaped doc carrying the @1 type but the v2 status (the legacy wrong_type reverse case) is refused by the @1 validator, not waved through
            dd2 = Path(d) / "w"; (dd2 / "docs/implementation/runtime").mkdir(parents=True)
            v2 = json.loads((REPO / self.REAL_V2).read_bytes()); v2["record_type"] = "m6-owned-partial-probe@1"
            (dd2 / "docs/implementation/runtime/w.json").write_text(json.dumps(v2), encoding="utf-8")
            with self.assertRaises(A.TrustRefused) as cm: A.load_owned_partial_probe(dd2, self._rec("docs/implementation/runtime/w.json", self._sha(dd2 / "docs/implementation/runtime/w.json")), st)
            self.assertEqual(cm.exception.code, "owned_partial_probe_invalid")

    def test_v1_forged_semantic_links_refused_even_with_consistent_shas(self):
        """Copy the REAL @1 chain into a scratch repo, re-pin the doc to the copies' own shas (sha layer passes), forge ONE link per case."""
        real = json.loads((REPO / self.REAL).read_bytes())
        src = {k: json.loads((REPO / real[k]).read_bytes()) for k in A.OWNED_PARTIAL_PROBE_V1_CHAIN}
        with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
            st = self._current_state(d)
            def mk(mut_doc=lambda x: None, **muts):
                dd = Path(d) / "chain"
                for k in A.OWNED_PARTIAL_PROBE_V1_CHAIN:
                    p = dd / real[k]; p.parent.mkdir(parents=True, exist_ok=True)
                    f = muts.get("mut_" + k)
                    if f is None:
                        p.write_bytes((REPO / real[k]).read_bytes())           # byte-identical copy: the REAL review/disposition pins keep matching (only the forge changes)
                    else:
                        obj = json.loads(json.dumps(src[k])); f(obj); p.write_text(json.dumps(obj, sort_keys=True), encoding="utf-8")
                doc = json.loads(json.dumps(real))
                for k in A.OWNED_PARTIAL_PROBE_V1_CHAIN: doc[k + "_sha256"] = self._sha(dd / real[k])     # consistent pins to the COPIES (never the real files)
                mut_doc(doc)
                (dd / self.REAL).parent.mkdir(parents=True, exist_ok=True); (dd / self.REAL).write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
                return dd, self._rec(self.REAL, self._sha(dd / self.REAL))
            dd, rec = mk(); self.assertEqual(A.load_owned_partial_probe(dd, rec, st)["variant"], "text_only_v1")     # consistent synthetic chain passes
            executed = []
            cases = [("record_type", dict(mut_doc=lambda x: x.__setitem__("record_type", "m6-owned-partial-probe@3")), "owned_partial_probe_invalid"),
                     ("status_v2", dict(mut_doc=lambda x: x.__setitem__("status", "owned_text_rows_and_empty_rf_dataset_index_pending")), "owned_partial_probe_invalid"),
                     ("authority", dict(mut_doc=lambda x: x.__setitem__("authority", "operator")), "owned_partial_probe_invalid"),
                     ("authority_flag", dict(mut_doc=lambda x: x.__setitem__("actual_retry_authorized", True)), "owned_partial_probe_invalid"),
                     ("cv", dict(mut_doc=lambda x: x.__setitem__("corpus_version", "0" * 64)), "owned_partial_probe_version_mismatch"),
                     ("target_db", dict(mut_doc=lambda x: x["target"].__setitem__("db", "other_db")), "owned_partial_probe_target_mismatch"),
                     ("parent_version", dict(mut_doc=lambda x: x["dw_parent"].__setitem__("data_version", "0")), "owned_partial_probe_parent_mismatch"),
                     ("keys", dict(mut_doc=lambda x: x.__setitem__("probe_keys", x["probe_keys"][:-1])), "owned_partial_probe_keys_mismatch"),
                     ("origin_is_current", dict(mut_doc=lambda x: x.__setitem__("origin_execution_plan_sha256", st["plan_file_sha256"])), "owned_partial_probe_origin_invalid"),
                     ("origin_attempt", dict(mut_doc=lambda x: x.__setitem__("origin_attempt_id", "M6-B3-initialize-only-v3")), "owned_partial_probe_origin_invalid"),
                     ("rf_adopted", dict(mut_doc=lambda x: x["RF_target"].__setitem__("absent", False)), "owned_partial_probe_rf_invalid"),
                     ("rf_query", dict(mut_doc=lambda x: x["RF_target"].__setitem__("query_name", "kb514_reviews_m6v1")), "owned_partial_probe_rf_invalid"),
                     ("rows_short", dict(mut_doc=lambda x: x.__setitem__("text_rows", x["text_rows"][:-1])), "owned_partial_probe_rows_invalid"),
                     ("row_not_frozen", dict(mut_doc=lambda x: x["text_rows"][0].__setitem__("matches_frozen_record", False)), "owned_partial_probe_rows_invalid"),
                     ("row_body_sha", dict(mut_doc=lambda x: x["text_rows"][0].__setitem__("computed_body_sha256", "0" * 64)), "owned_partial_probe_rows_invalid"),
                     ("row_cv", dict(mut_doc=lambda x: x["text_rows"][1]["metadata"].__setitem__("corpus_version", "0" * 64)), "owned_partial_probe_rows_invalid"),
                     ("row_counts", dict(mut_doc=lambda x: x["row_counts"].__setitem__("m6_review_text_v2", 4)), "owned_partial_probe_rows_invalid"),
                     ("map_nonzero", dict(mut_doc=lambda x: x["row_counts"].__setitem__("m6_review_index_map_v2", 1)), "owned_partial_probe_rows_invalid"),
                     ("receipt_rows_doc", dict(mut_doc=lambda x: x.__setitem__("load_receipt_rows_inserted", 4)), "owned_partial_probe_rows_invalid"),
                     ("review_pin_sha", dict(mut_doc=lambda x: x.__setitem__("independent_review_sha256", "f" * 64)), "owned_partial_probe_independent_review_sha_mismatch"),
                     ("receipt_plan", dict(mut_load_receipt=lambda r: r.__setitem__("plan_sha256", "f" * 64)), "owned_partial_probe_chain_mismatch"),
                     ("receipt_status", dict(mut_load_receipt=lambda r: r.__setitem__("status", "failed_readback")), "owned_partial_probe_chain_mismatch"),
                     ("receipt_rows", dict(mut_load_receipt=lambda r: r.__setitem__("rows_inserted", 2)), "owned_partial_probe_chain_mismatch"),
                     ("receipt_problems", dict(mut_load_receipt=lambda r: r.__setitem__("problems", ["x"])), "owned_partial_probe_chain_mismatch"),
                     ("review_verdict", dict(mut_independent_review=lambda r: r.__setitem__("verdict", "fail")), "owned_partial_probe_chain_mismatch"),
                     ("review_dependent", dict(mut_independent_review=lambda r: r.__setitem__("reviewer_session", r["producer_session"])), "owned_partial_probe_chain_mismatch"),
                     ("review_text_count", dict(mut_independent_review=lambda r: r["partial_server_facts"].__setitem__("text_count", 2)), "owned_partial_probe_chain_mismatch"),
                     ("review_rf", dict(mut_independent_review=lambda r: r["partial_server_facts"]["rf"].__setitem__("absent", False)), "owned_partial_probe_chain_mismatch"),
                     ("review_receipt_link", dict(mut_independent_review=lambda r: r["partial_server_facts"]["load_batch_receipt"].__setitem__("sha256", "f" * 64)), "owned_partial_probe_chain_mismatch"),
                     ("review_mutations", dict(mut_independent_review=lambda r: r["counts"].__setitem__("mutations", 1)), "owned_partial_probe_chain_mismatch"),
                     ("review_flag", dict(mut_independent_review=lambda r: r.__setitem__("release_authorized", True)), "owned_partial_probe_chain_mismatch"),
                     ("disposition_closed_turn", dict(mut_root_disposition=lambda x: x.__setitem__("producer_actual_closed_turn", 99)), "owned_partial_probe_chain_mismatch"),
                     ("disposition_verdict", dict(mut_root_disposition=lambda x: x.__setitem__("native_verdict", "fail")), "owned_partial_probe_chain_mismatch"),
                     ("disposition_review_link", dict(mut_root_disposition=lambda x: x.__setitem__("review_sha256", "f" * 64)), "owned_partial_probe_chain_mismatch"),
                     ("disposition_facts", dict(mut_root_disposition=lambda x: x.__setitem__("partial_server_facts", {**x["partial_server_facts"], "exact_rows": 2})), "owned_partial_probe_chain_mismatch"),
                     ("owner_status", dict(mut_physical_initialization_owner=lambda x: x.__setitem__("status", "owned_partial_recovery_only")), "owned_partial_probe_chain_mismatch"),
                     ("owner_type", dict(mut_physical_initialization_owner=lambda x: x.__setitem__("record_type", "m6-owned-partial-initialization@1")), "owned_partial_probe_chain_mismatch"),
                     ("owner_incomplete", dict(mut_physical_initialization_owner=lambda x: x.__setitem__("initialization_complete", False)), "owned_partial_probe_chain_mismatch"),
                     ("owner_tables", dict(mut_physical_initialization_owner=lambda x: x["target"].__setitem__("tables", ["m6_review_text_v2"])), "owned_partial_probe_chain_mismatch")]
            for label, kw, want in cases:
                with self.subTest(label):
                    dd, rec = mk(**kw)
                    with self.assertRaises(A.TrustRefused, msg=label) as cm: A.load_owned_partial_probe(dd, rec, st)
                    self.assertEqual(cm.exception.code, want, (label, cm.exception.code, cm.exception.detail))
                    executed.append((label, cm.exception.code))
            self.assertEqual(len(executed), len(cases)); self.assertEqual([l for l, _ in executed], [c[0] for c in cases])   # every case executed to its exact code
            # a missing chain pin never reaches the file layer; a credential-looking chain path is refused as a path, never read
            dd, rec = mk(mut_doc=lambda x: x.pop("load_receipt_sha256"))
            with self.assertRaises(A.TrustRefused) as cm: A.load_owned_partial_probe(dd, rec, st)
            self.assertEqual(cm.exception.code, "owned_partial_probe_chain_invalid")
            dd, rec = mk(mut_doc=lambda x: x.__setitem__("independent_review", "deploy/doris/doris514-m6-readonly.json"))
            with self.assertRaises(A.TrustRefused) as cm: A.load_owned_partial_probe(dd, rec, st)
            self.assertEqual(cm.exception.code, "owned_partial_probe_independent_review_path_forbidden")


class OwnedPartialProbeV3ChainTests(unittest.TestCase):
    """source25 r5 (revision25): the typed m6-owned-partial-probe@3 loader — the completed three-review probe (3 text rows / 3 map rows / 3 documents with ONE
    chunk each on the SAME owned dataset 0cd2be53…) adopted under a NEW current plan. Positive = the REAL public chain (r21 plan bf0021… + the REAL 13 origin
    receipts under probe_actual_v7 + REAL root F6 facts + REAL independent review + REAL root disposition) vs the REAL current plan built by the real
    zero-connection r5 builder, with a SYNTHETIC @3 record whose every pin / sha / semantic link is DERIVED from those real files (the live @3 record is signed
    by root only after the code freeze — this fixture never writes a live root record). Negatives run on scoped SYNTH copies under the test scratch dir
    (the real files are never modified): half pair / wrong sha / unknown type / the Root FACTS record passed as the pair / foreign dataset / config digest /
    chunk / doc identity / each receipt kind / F6 / review / disposition semantic links — each with its EXACT code and no fallback to another variant.
    0 adapters / 0 network / 0 private files."""

    R21 = "docs/implementation/M6-B3/execution_implementation_r21/execution_plan.json"
    R21_SHA = "bf0021fbc1a07459a33d016ea39ba7dd74b9283ec7f2b745eb34f806200d71ba"
    RC = "docs/implementation/M6-B3/probe_actual_v7/operator/receipts"
    F6 = "docs/implementation/runtime/M6-B3_probe_v7_root_adoption.json"
    REV = "docs/implementation/M6-B3/independent_probe_v7_fresh_review6_v1/review.json"
    DISP = "docs/implementation/runtime/M6-B3_probe_v7_fresh_review6_root_disposition.json"
    DS_ID = "0cd2be53fae6430f989352b96b6cacbe"
    CFG = "8bfba0af725d78f84a811f4ce34d55a7f4cd94bfbbe0deaa01f4388c827b716b"
    V2_ADOPTION_SHA = "7a0f13f68f2ec8da2641c9f200865523ffdb70cd7a100760a6de224a66eb2b5d"
    FIELDS = ("review_key", "doc_id", "chunk_id", "content_sha256", "body_sha256", "header_sha256", "name")

    def _current_state(self, d, tag):
        import contextlib, io, hashlib
        spec = _ilu.spec_from_file_location("m6_auth_t_r26_builder_" + tag, CAND / "ops/reviews/m6_reviews_cli.py"); rc = _ilu.module_from_spec(spec); sys.modules[spec.name] = rc; spec.loader.exec_module(rc)
        out = Path(d) / tag; out.mkdir(parents=True, exist_ok=True)
        with contextlib.redirect_stdout(io.StringIO()):
            rc.main(["plan", "--corpus-dir", str(REPO / "docs/implementation/M6-B3/preparation/corpus"), "--out-dir", str(out)])
        E = _load("m6_auth_t_r26_exec", CAND / "services/m6_review_execution_v2.py")
        sha = hashlib.sha256((out / "execution_plan.json").read_bytes()).hexdigest()
        return E.load_execution_plan(out / "execution_plan.json", expected_file_sha256=sha)

    @staticmethod
    def _sha(p): import hashlib; return hashlib.sha256(Path(p).read_bytes()).hexdigest()

    @staticmethod
    def _dump(obj): return json.dumps(obj, sort_keys=True, indent=1).encode("utf-8")

    def _origin(self, repo):
        """the 13 REAL r21 receipts read from `repo` (never modified): [(kind, rel, raw file sha, parsed)] in kind/file order."""
        out = []
        for kind in sorted(A.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS):
            for p in sorted((Path(repo) / self.RC / kind).glob("*.json")):
                raw = p.read_bytes(); out.append((kind, self.RC + "/" + kind + "/" + p.name, hashlib.sha256(raw).hexdigest(), json.loads(raw)))
        self.assertEqual({k: sum(1 for o in out if o[0] == k) for k, _ in A.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS.items()}, dict(A.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS))
        return out

    def _build(self, st, f6, rev, disp, r21, osha, origin):
        """the SYNTHETIC @3 record DERIVED from the chain files (every pin / link derived, nothing hand-pinned)."""
        (rs,) = [r for k, _, _, r in origin if k == "dataset_resumed_verified"]
        owned = [{"review_key": k, **{f: f6["document_chunk_sha_proofs"][k][f] for f in self.FIELDS if f != "review_key"}} for k in sorted(f6["probe_keys"])]
        return {"record_type": A.OWNED_PARTIAL_PROBE_V3_TYPE, "status": A.OWNED_PARTIAL_PROBE_V3_STATUS, "authority": "root", "stage": "M6-B3",
                "corpus_version": st["corpus_version"], "index_version": st["index_version"], "index_identity_sha256": st["index_version"],
                "target": {"db": st["plan"]["new_db"], "tables": list(st["plan"]["tables"])}, "dw_parent": dict(st["plan"]["index_identity"]["dw_parent"]),
                "corpus_witnesses": {k: st["plan"]["inputs"][k] for k in ("corpus_manifest_sha256", "accepted_keys_sha256", "sanitized_reviews_sha256", "raw_source_data_version")},
                "probe_keys": sorted(st["plan"]["probe"]["keys"]),
                "origin_execution_plan_sha256": osha, "origin_execution_plan_path": self.R21, "origin_attempt_id": f6["attempt_id"],
                "origin_producer_session": r21["producer_session"], "origin_code_revision": f6["code_revision"],
                "runtime_usability_approved": False, "actual_retry_authorized": False, "actual_probe_completed": False, "actual_full_load_or_index_authorized": False,
                "release_authorized": False, "default_activation": False, "physical_ownership_adopted": True,
                "RF_target": {"id": f6["RF_target"]["id"], "name": f6["RF_target"]["name"], "embedding_model": f6["RF_target"]["embedding_model"], "parser_id": f6["RF_target"]["parser_id"],
                              "absent": False, "owned": True, "identity_matches_receipt": True, "state": A.OWNED_PARTIAL_PROBE_V3_RF_STATE, "documents_verified": 3, "chunks_verified": 3,
                              "map_rows_verified": 3, "config_observed_sha256": rev["rf_config"]["applied_config_sha256"], "critical_leaves_typed_equal": True,
                              "critical_observed": rs["parser_config_applied_observed"]},
                "owned_documents": owned, "previous_root_adoption_sha256": rs["root_adoption_sha256"],
                "origin_receipts": [{"name": k, "path": rel, "file_sha256": s} for k, rel, s, _ in origin],
                "root_physical_adoption": self.F6, "root_physical_adoption_sha256": None, "independent_readonly_review": self.REV, "independent_readonly_review_sha256": None,
                "root_readonly_disposition": self.DISP, "root_readonly_disposition_sha256": None}

    def _synth(self, st, d, *, mut_doc=None, mut_f6=None, mut_rev=None, mut_disp=None, mut_receipt=None, drop_receipt=None, want_hits=None):
        """(source27 fixture contract) BASELINE first, then ONE intended layer. The REAL chain (F6 facts / review / disposition / r21 plan / 13 receipts) is copied
        verbatim under `d/chain_repo` (same relative paths, same bytes); the @3 record is DERIVED from the BASELINE objects (every pin / link derived, nothing
        hand-pinned) and only the file pins are recomputed AFTER the mutation, so the sha layer always passes and the SEMANTIC check is what refuses.
        Layer contract (exactly one layer is inconsistent per case):
          * mut_doc(x)  — mutates ONLY the derived record (record-level semantics);
          * mut_f6 / mut_rev / mut_disp — mutate ONLY that upstream file (the record keeps the baseline values -> the chain check sees the inconsistency);
          * mut_receipt(kind, ordinal_WITHIN_kind, copy) — may mutate the copy in place and/or return the replacement dict; the written object is the returned
            dict when one is returned, else the (in-place mutated) copy. `_synth` asserts that ≥1 receipt was REALLY changed (bytes differ from the verbatim
            copy) — `want_hits` asserts the exact number — that every other origin file stays byte-identical to the real one, and records the raw shas;
          * drop_receipt=(kind, ordinal_WITHIN_kind) — that ONE receipt is never copied (located programmatically, never by a hand-written global index).
        Returns (repo_dd, doc_rel, doc_sha, doc, hits) with hits = [(kind, rel, sha_before, sha_after)]."""
        import copy as _copy
        dd = Path(d) / "chain_repo"
        base_f6 = json.loads((REPO / self.F6).read_bytes()); base_rev = json.loads((REPO / self.REV).read_bytes()); base_disp = json.loads((REPO / self.DISP).read_bytes())
        r21 = json.loads((REPO / self.R21).read_bytes()); origin = self._origin(REPO)
        dropped = []
        if drop_receipt is not None:
            dk, dn = drop_receipt
            self.assertIn(dk, A.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS); self.assertIsInstance(dn, int); self.assertNotIsInstance(dn, bool)
            self.assertGreaterEqual(dn, 0); self.assertLess(dn, A.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS[dk])
            dropped = [j for j, o in enumerate(origin) if o[0] == dk][dn:dn + 1]
            self.assertEqual(len(dropped), 1)
        for rel in [self.F6, self.REV, self.DISP, self.R21] + [o[1] for j, o in enumerate(origin) if j not in dropped]:   # the dropped receipt is NEVER copied
            dst = dd / rel; dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes((REPO / rel).read_bytes())
        file_hits = 0
        for mut, p, base in ((mut_f6, self.F6, base_f6), (mut_rev, self.REV, base_rev), (mut_disp, self.DISP, base_disp)):
            if mut is None:   # a file that is NOT the intended layer stays verbatim (the real bytes were copied above and are never re-serialised)
                self.assertEqual((dd / p).read_bytes(), (REPO / p).read_bytes(), p)
                continue
            obj = _copy.deepcopy(base); mut(obj); b = self._dump(obj)
            self.assertNotEqual(b, self._dump(base), p + ": the mutation changed nothing (a vacuous mutation is not a test)")
            self.assertNotEqual(b, (REPO / p).read_bytes(), p); (dd / p).write_bytes(b); file_hits += 1
        self.assertEqual(file_hits, sum(m is not None for m in (mut_f6, mut_rev, mut_disp)), "exactly the intended upstream layer changed")
        new_origin = []; hits = []
        for j, (kind, rel, s, r) in enumerate(origin):
            if j in dropped: continue
            obj = _copy.deepcopy(r); before_b = self._dump(r)
            if mut_receipt is not None:
                out = mut_receipt(kind, sum(1 for o in origin[:j] if o[0] == kind), obj)
                obj = out if isinstance(out, dict) else obj
            after_b = self._dump(obj)
            if after_b != before_b:
                (dd / rel).write_bytes(after_b); s = self._sha(dd / rel); hits.append((kind, rel, s))
                self.assertNotEqual(s, origin[j][2], "a changed receipt must have a new raw sha")
            else:
                self.assertEqual(self._sha(dd / rel), origin[j][2]); self.assertEqual((dd / rel).read_bytes(), (REPO / rel).read_bytes())   # untouched -> verbatim
            new_origin.append((kind, rel, s, obj))
        if mut_receipt is not None:
            self.assertTrue(hits, "mut_receipt changed NO receipt (a vacuous mutation is not a test)")
            if want_hits is not None: self.assertEqual(len(hits), want_hits, [(k, rel) for k, rel, _ in hits])
        if drop_receipt is not None:
            self.assertEqual((len(new_origin), sum(1 for o in new_origin if o[0] == dk)), (len(origin) - 1, A.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS[dk] - 1))   # exactly one receipt of that kind gone
            self.assertFalse((dd / origin[dropped[0]][1]).exists())                                                                      # and its file is absent from the scoped copy
        doc = self._build(st, base_f6, base_rev, base_disp, r21, self._sha(dd / self.R21), new_origin)
        doc.update(root_physical_adoption_sha256=self._sha(dd / self.F6), independent_readonly_review_sha256=self._sha(dd / self.REV), root_readonly_disposition_sha256=self._sha(dd / self.DISP))
        if mut_doc: mut_doc(doc)
        dst = dd / "Temp/synth_v3/v3.json"; dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(self._dump(doc))
        return dd, "Temp/synth_v3/v3.json", self._sha(dst), doc, hits

    @staticmethod
    def _rec(rel, sha): return {"owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha}

    def test_real_v3_chain_vs_real_current_plan_positive_and_allowlist(self):
        """(A) the REAL chain (verbatim copy) authenticates; the dispatcher returns the raw-file allowlist of exactly the 13 real receipts; the four identities
        (private credential r9 — never read here, RF physical r14, three-doc origin r21, NEW current r22/r5) stay distinct. (B) the same record loaded with
        repo = the REAL repository and the record itself under the public test scratch dir (Temp/…)."""
        self.assertEqual(self._sha(REPO / self.R21), self.R21_SHA)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
            st = self._current_state(d, "r26plan")
            self.assertEqual((st["corpus_version"], st["index_version"], st["dataset_name"]), ("8da92c5398564fcfc6044ae0f122374c0b9da9ca5e4180cc03acd714f463389e", "8a31199bb3ef87d98ef2c91dd545177d663e4f1371c6fa910455f0df4c76ee70", "kb514_reviews_m6v2"))
            self.assertNotEqual(st["plan_file_sha256"], self.R21_SHA)
            dd, rel, sha, doc, hits0 = self._synth(st, d); self.assertEqual(hits0, [])   # baseline: nothing mutated
            typed = A.load_owned_partial_probe(dd, self._rec(rel, sha), st, expected_origin_plan_sha256=self.R21_SHA)
            self.assertEqual((typed["variant"], typed["record_type"], typed["rf_ownership"]), ("owned_three_v3", "m6-owned-partial-probe@3", True))
            self.assertEqual(typed["doc"], doc)
            self.assertEqual((doc["RF_target"]["id"], doc["RF_target"]["config_observed_sha256"], doc["previous_root_adoption_sha256"]), (self.DS_ID, self.CFG, self.V2_ADOPTION_SHA))
            self.assertEqual([o["name"] for o in doc["origin_receipts"]], sorted(k for k, n in A.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS.items() for _ in range(n)))
            allow = typed["origin_receipt_allowlist"]; self.assertEqual(len(allow), 13)
            self.assertEqual(sorted((a["name"], a["file_sha256"]) for a in allow), sorted((o[0], o[2]) for o in self._origin(dd)))   # multiset (allowlist is path-sorted)
            self.assertEqual({doc["origin_execution_plan_sha256"], st["plan_file_sha256"], self.V2_ADOPTION_SHA, "7e3c764c2437db7d713d98fcd4ab1aac491785a7b7767b06676342b0a33293a0"}.__len__(), 4)   # r21 / NEW current / v5 adoption / r14 physical — four distinct identities
            self.assertTrue(all(a["path"].startswith(self.RC + "/") for a in allow))
            # the v2 (empty-RF) and v1 (text-only) REAL records still dispatch to their own variants under the same current plan (no variant drift)
            self.assertEqual(A.load_owned_partial_probe(REPO, self._rec("docs/implementation/runtime/M6-B3_owned_partial_probe_v5_rf_dataset_root_adoption.json", self.V2_ADOPTION_SHA), st)["variant"], "rf_partial_v2")
            # (B / source28 R1-N5; metadata re-bound source29) repo = the REAL repository and the record = THIS ROUND'S unsigned typed@3 proposal record (written by the logged child's
            #     proposal step BEFORE the tests; never a root signature): the production loader authenticates the real public chain (r21 plan + the REAL 13
            #     receipts + F6 + review + disposition) against the CURRENT r28 plan through the SAME registry pair keys. The record path is resolved FROM THE
            #     PROPOSAL (portable — never a hard-coded author directory) and must be a public path of the current live dir; the same bytes under the test's
            #     own scratch copy give the identical result. (metadata re-bound source32: actual turn 9 / code revision 32; the r28 plan of source31 stays archived untouched)
            prop_path = Path(os.environ.get("M6_B3_TYPED_V3_PROPOSAL_PATH") or (REPO / "docs/implementation/M6-B3/execution_implementation_r29/typed_v3_root_signature_proposal.json"))
            prop = json.loads(prop_path.read_bytes())
            self.assertEqual((prop["record_type"], prop["status"], prop["not_a_signature"], prop["live_root_authorization_written"]), ("m6-owned-partial-probe-root-signature-proposal@1", "proposal_unsigned_pending_root", True, False))
            self.assertEqual((prop["producer_session"], prop["actual_turn"], prop["code_producer_actual_turn"], prop["code_revision"]), ("session-c9452ba9-cea7-4bde-b422-0825d7a10ac4", 9, 9, 32))
            self.assertEqual(prop["record"], doc)                                                       # the proposal's record IS the @3 document derived from the real chain
            self.assertEqual((prop["target_plan"]["execution_plan_sha256"], prop["target_plan"]["path"]), (st["plan_file_sha256"], "docs/implementation/M6-B3/execution_implementation_r29/execution_plan.json"))
            rec_rel = prop["record_example_path_in_this_run"]; self.assertTrue(rec_rel.startswith("Temp/kb514_author/M6-B3/"), rec_rel)   # a public live path of THIS round, never a private profile path
            self.assertTrue((REPO / rec_rel).is_file(), rec_rel); self.assertEqual(self._sha(REPO / rec_rel), prop["record_file_sha256"])
            copy = Path(d) / "v3_proposal_copy.json"; copy.write_bytes(self._dump(prop["record"])); self.assertEqual(self._sha(copy), prop["record_file_sha256"])   # canonical bytes == the record file
            pairs = [(REPO, rec_rel)] + ([(REPO, os.path.relpath(copy, REPO).replace("\\", "/"))] if Path(d).resolve().is_relative_to(REPO) else [])
            self.assertTrue(pairs and (Path(d).resolve().is_relative_to(REPO) or os.environ.get("M6_B3_TYPED_V3_PROPOSAL_PATH")), "outside a routed harness the scratch copy is not a public repo path")
            for repo, rel in pairs:
                t2 = A.load_owned_partial_probe(repo, self._rec(rel, prop["record_file_sha256"]), st)
                self.assertEqual((t2["variant"], t2["doc"], t2["origin_receipt_allowlist"]), ("owned_three_v3", doc, allow), rel)
            # SYNTH invalid inputs on the SAME real public chain are refused BEFORE any factory (the loader is the first gate; 0 adapters): the documentary
            # Root F6 facts record is not an adoption pair; a wrong sha fails the pair layer; a tampered copy of the record (config digest, sha recomputed)
            # fails the receipt semantic link — never a fallback to @1/@2
            (Path(d) / "v3_bad.json").write_bytes(self._dump({**doc, "RF_target": {**doc["RF_target"], "config_observed_sha256": "0" * 64}}))
            bad_rel = os.path.relpath(Path(d) / "v3_bad.json", REPO).replace("\\", "/")
            for label, rec, want in (("f6_facts_as_pair_real_repo", self._rec(self.F6, self._sha(REPO / self.F6)), "owned_partial_probe_invalid"),
                                     ("proposal_wrong_sha", self._rec(rec_rel, "0" * 64), "owned_partial_probe_sha_mismatch"),
                                     ("proposal_tampered_config", self._rec(bad_rel, self._sha(Path(d) / "v3_bad.json")), "owned_partial_probe_origin_receipt_mismatch")):
                with self.assertRaises(A.TrustRefused, msg=label) as cm: A.load_owned_partial_probe(REPO, rec, st)
                self.assertEqual(cm.exception.code, want, (label, cm.exception.code, cm.exception.detail))
            self.assertEqual(self._sha(REPO / self.R21), self.R21_SHA)

    def test_v3_negative_links_refused_with_exact_codes_no_fallback(self):
        """Every semantic link, refused with its exact code; the Root FACTS record cannot masquerade as the pair; a failed @3 never falls back to @1/@2."""
        with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
            st = self._current_state(d, "r26plan")
            dd0, rel0, sha0, doc0, _h = self._synth(st, d); self.assertEqual(A.load_owned_partial_probe(dd0, self._rec(rel0, sha0), st)["variant"], "owned_three_v3")
            f6 = json.loads((REPO / self.F6).read_bytes()); k0 = sorted(f6["probe_keys"])[0]
            # ---- pair layer (repo = the verbatim copy)
            for label, rec, want in (("half_pair_path_only", {"owned_partial_probe_adoption_path": rel0}, "owned_partial_probe_binding_invalid"),
                                     ("half_pair_sha_only", {"owned_partial_probe_adoption_sha256": sha0}, "owned_partial_probe_binding_invalid"),
                                     ("wrong_sha", self._rec(rel0, "0" * 64), "owned_partial_probe_sha_mismatch"),
                                     ("root_facts_as_pair", self._rec(self.F6, self._sha(REPO / self.F6)), "owned_partial_probe_invalid"),
                                     ("credential_path", self._rec("deploy/doris/doris514-m6-readonly.json", sha0), "owned_partial_probe_path_forbidden")):
                with self.assertRaises(A.TrustRefused, msg=label) as cm: A.load_owned_partial_probe(dd0, rec, st)
                self.assertEqual(cm.exception.code, want, (label, cm.exception.code))
            # ---- record / semantic layers: one link per case, shas recomputed consistently (the sha layer passes)
            cases = [
                ("unknown_type_@4", dict(mut_doc=lambda x: x.__setitem__("record_type", "m6-owned-partial-probe@4")), "owned_partial_probe_invalid"),
                ("v2_type_on_v3_body", dict(mut_doc=lambda x: x.__setitem__("record_type", A.OWNED_PARTIAL_PROBE_V2_TYPE)), "owned_partial_probe_invalid"),   # dispatched to @2, refused there (no @3 fallback)
                ("status_bad", dict(mut_doc=lambda x: x.__setitem__("status", "usable")), "owned_partial_probe_invalid"),
                ("authority_bad", dict(mut_doc=lambda x: x.__setitem__("authority", "author")), "owned_partial_probe_invalid"),
                ("cv_mismatch", dict(mut_doc=lambda x: x.__setitem__("corpus_version", "0" * 64)), "owned_partial_probe_version_mismatch"),
                ("iv_mismatch", dict(mut_doc=lambda x: x.__setitem__("index_version", "1" * 64)), "owned_partial_probe_version_mismatch"),
                ("identity_sha_mismatch", dict(mut_doc=lambda x: x.__setitem__("index_identity_sha256", "1" * 64)), "owned_partial_probe_version_mismatch"),
                ("target_mismatch", dict(mut_doc=lambda x: x["target"].__setitem__("db", "other_db")), "owned_partial_probe_target_mismatch"),
                ("parent_mismatch", dict(mut_doc=lambda x: x["dw_parent"].__setitem__("data_version", "2" * 64)), "owned_partial_probe_parent_mismatch"),
                ("corpus_mismatch", dict(mut_doc=lambda x: x["corpus_witnesses"].__setitem__("accepted_keys_sha256", "3" * 64)), "owned_partial_probe_corpus_mismatch"),
                ("probe_keys_mismatch", dict(mut_doc=lambda x: x.__setitem__("probe_keys", sorted(f6["probe_keys"])[:2])), "owned_partial_probe_keys_mismatch"),
                ("origin_sha_is_current", dict(mut_doc=lambda x: x.__setitem__("origin_execution_plan_sha256", st["plan_file_sha256"])), "owned_partial_probe_origin_invalid"),
                ("origin_path_not_docs", dict(mut_doc=lambda x: x.__setitem__("origin_execution_plan_path", "Temp/x.json")), "owned_partial_probe_origin_invalid"),
                ("origin_attempt_bad", dict(mut_doc=lambda x: x.__setitem__("origin_attempt_id", "M6-B3-other-1")), "owned_partial_probe_origin_invalid"),
                ("origin_session_bad", dict(mut_doc=lambda x: x.__setitem__("origin_producer_session", "session-someone-else")), "owned_partial_probe_origin_mismatch"),
                ("origin_revision_bad", dict(mut_doc=lambda x: x.__setitem__("origin_code_revision", 0)), "owned_partial_probe_origin_invalid"),
                ("authority_flag_true", dict(mut_doc=lambda x: x.__setitem__("release_authorized", True)), "owned_partial_probe_invalid"),
                ("retry_flag_true", dict(mut_doc=lambda x: x.__setitem__("actual_retry_authorized", True)), "owned_partial_probe_invalid"),
                ("ownership_false", dict(mut_doc=lambda x: x.__setitem__("physical_ownership_adopted", False)), "owned_partial_probe_invalid"),
                ("rf_foreign_dataset", dict(mut_doc=lambda x: x["RF_target"].__setitem__("id", "f" * 32)), "owned_partial_probe_origin_receipt_mismatch"),
                ("rf_id_not_hex", dict(mut_doc=lambda x: x["RF_target"].__setitem__("id", "zz")), "owned_partial_probe_rf_invalid"),
                ("rf_state_bad", dict(mut_doc=lambda x: x["RF_target"].__setitem__("state", "usable")), "owned_partial_probe_rf_invalid"),
                ("rf_docs_2", dict(mut_doc=lambda x: x["RF_target"].__setitem__("documents_verified", 2)), "owned_partial_probe_rf_invalid"),
                ("rf_docs_bool", dict(mut_doc=lambda x: x["RF_target"].__setitem__("documents_verified", True)), "owned_partial_probe_rf_invalid"),
                ("rf_config_foreign", dict(mut_doc=lambda x: x["RF_target"].__setitem__("config_observed_sha256", "0" * 64)), "owned_partial_probe_origin_receipt_mismatch"),
                ("rf_critical_untyped", dict(mut_doc=lambda x: x["RF_target"]["critical_observed"]["GeneralChunker:SixApplesFall"].__setitem__("chunk_token_size", True)), "owned_partial_probe_rf_invalid"),
                ("owned_doc_missing", dict(mut_doc=lambda x: x["owned_documents"].pop(0)), "owned_partial_probe_documents_invalid"),
                ("owned_chunk_foreign", dict(mut_doc=lambda x: x["owned_documents"][0].__setitem__("chunk_id", "zz")), "owned_partial_probe_origin_receipt_mismatch"),
                ("owned_doc_foreign", dict(mut_doc=lambda x: x["owned_documents"][0].__setitem__("doc_id", "0" * 32)), "owned_partial_probe_origin_receipt_mismatch"),
                ("owned_content_foreign", dict(mut_doc=lambda x: x["owned_documents"][0].__setitem__("content_sha256", "0" * 64)), "owned_partial_probe_origin_receipt_mismatch"),
                ("owned_doc_id_not_hex", dict(mut_doc=lambda x: x["owned_documents"][0].__setitem__("doc_id", "nothex")), "owned_partial_probe_documents_invalid"),
                ("previous_adoption_foreign", dict(mut_doc=lambda x: x.__setitem__("previous_root_adoption_sha256", "0" * 64)), "owned_partial_probe_origin_receipt_mismatch"),
                ("receipts_12", dict(drop_receipt=("load_plan", 0)), "owned_partial_probe_origin_receipts_invalid"),
                ("receipt_sha_wrong", dict(mut_doc=lambda x: x["origin_receipts"][0].__setitem__("file_sha256", "0" * 64)), "owned_partial_probe_origin_receipt_sha_mismatch"),
                ("receipt_path_missing", dict(mut_doc=lambda x: x["origin_receipts"][0].__setitem__("path", "docs/implementation/runtime/nope.json")), "owned_partial_probe_origin_receipt_missing"),
                # ---- receipt-layer rows (source27): 4-tuple (label, kw, code, want_hits) — the callback receives (kind, ordinal WITHIN the kind, copy), the written object
                #      is the returned dict (else the in-place copy); `_synth` asserts that EXACTLY want_hits receipts really changed bytes and every other origin file
                #      stayed byte-identical to the real one. Lists are written with standard json.dumps (no custom wrapper).
                ("resumed_created_true", dict(mut_receipt=lambda k, n, r: r.__setitem__("created_this_attempt", True) if k == "dataset_resumed_verified" else None), "owned_partial_probe_origin_receipt_mismatch", 1),
                ("resumed_docs_nonzero", dict(mut_receipt=lambda k, n, r: r.__setitem__("documents_initial", 1) if k == "dataset_resumed_verified" else None), "owned_partial_probe_origin_receipt_mismatch", 1),
                ("resumed_dataset_foreign", dict(mut_receipt=lambda k, n, r: r.__setitem__("dataset_id", "f" * 32) if k == "dataset_resumed_verified" else None), "owned_partial_probe_origin_receipt_mismatch", 1),
                ("upload_doc_foreign", dict(mut_receipt=lambda k, n, r: r.__setitem__("doc_id", "0" * 32) if k == "doc_uploaded" and n == 0 else None), "owned_partial_probe_origin_receipt_mismatch", 1),   # the FIRST doc_uploaded record (global rows 7/8/9 are doc_uploaded)
                ("upload_name_differs", dict(mut_receipt=lambda k, n, r: r.__setitem__("name_differs", True) if k == "doc_uploaded" else None), "owned_partial_probe_origin_receipt_mismatch", 3),
                ("parse_doc_foreign", dict(mut_receipt=lambda k, n, r: r.__setitem__("doc_id", "0" * 32) if k == "doc_parse_requested" else None), "owned_partial_probe_origin_receipt_mismatch", 3),
                ("chunk_content_foreign", dict(mut_receipt=lambda k, n, r: r.__setitem__("content_sha256", "0" * 64) if k == "doc_chunked" else None), "owned_partial_probe_origin_receipt_mismatch", 3),
                ("map_count_2", dict(mut_receipt=lambda k, n, r: r.__setitem__("count", 2) if k == "index_map_loaded" else None), "owned_partial_probe_origin_receipt_mismatch", 1),
                ("map_stage_full", dict(mut_receipt=lambda k, n, r: r.__setitem__("stage", "full") if k == "index_map_loaded" else None), "owned_partial_probe_origin_receipt_mismatch", 1),
                ("map_keys_2", dict(mut_receipt=lambda k, n, r: r.__setitem__("keys", sorted(f6["probe_keys"])[:2]) if k == "index_map_loaded" else None), "owned_partial_probe_origin_receipt_mismatch", 1),   # a REAL 2-element list field
                ("load_batch_index_1", dict(mut_receipt=lambda k, n, r: r.__setitem__("batch_index", 1) if k == "load_batch" else None), "owned_partial_probe_origin_receipt_mismatch", 1),
                ("load_plan_rows_2", dict(mut_receipt=lambda k, n, r: r.__setitem__("n_rows", 2) if k == "load_plan" else None), "owned_partial_probe_origin_receipt_mismatch", 1),
                ("receipt_foreign_plan", dict(mut_receipt=lambda k, n, r: r.__setitem__("plan_sha256", "0" * 64) if k == "load_plan" else None), "owned_partial_probe_origin_receipt_mismatch", 1),
                ("receipt_foreign_cv", dict(mut_receipt=lambda k, n, r: r.__setitem__("corpus_version", "0" * 64) if k == "load_batch" else None), "owned_partial_probe_origin_receipt_mismatch", 1),
                # (source28, R5) the origin resumed receipt's origin_attempt_id is the dataset-INITIALIZATION attempt pinned verbatim by the independent review
                # (static.dataset_resumed_verified); a foreign but well-formed value ("M6-B3-probe-v9") breaks that authenticated cross-link -> chain_mismatch
                ("resumed_origin_attempt_v9", dict(mut_receipt=lambda k, n, r: r.__setitem__("origin_attempt_id", "M6-B3-probe-v9") if k == "dataset_resumed_verified" else None), "owned_partial_probe_chain_mismatch", 1),
                ("f6_type_bad", dict(mut_f6=lambda x: x.__setitem__("record_type", "m6-owned-completed-three-review-probe-root-facts@2")), "owned_partial_probe_chain_mismatch"),
                ("f6_status_bad", dict(mut_f6=lambda x: x.__setitem__("status", "pending")), "owned_partial_probe_chain_mismatch"),
                ("f6_ownership_false", dict(mut_f6=lambda x: x.__setitem__("physical_ownership_adopted", False)), "owned_partial_probe_chain_mismatch"),
                ("f6_attempt_foreign", dict(mut_f6=lambda x: x.__setitem__("attempt_id", "M6-B3-probe-v6")), "owned_partial_probe_chain_mismatch"),
                ("f6_plan_sha_foreign", dict(mut_f6=lambda x: x.__setitem__("execution_plan_sha256", "0" * 64)), "owned_partial_probe_chain_mismatch"),
                ("f6_flag_true", dict(mut_f6=lambda x: x.__setitem__("release_authorized", True)), "owned_partial_probe_chain_mismatch"),
                ("f6_write_flag_true", dict(mut_f6=lambda x: x.__setitem__("actual_probe_write_authorized", True)), "owned_partial_probe_chain_mismatch"),
                ("f6_full_b3_true", dict(mut_f6=lambda x: x.__setitem__("full_b3_complete", True)), "owned_partial_probe_chain_mismatch"),
                ("f6_rf_config_foreign", dict(mut_f6=lambda x: x["RF_target"].__setitem__("full_config_sha256", "0" * 64)), "owned_partial_probe_chain_mismatch"),
                ("f6_chunks_2", dict(mut_f6=lambda x: x["RF_target"].__setitem__("chunks_verified", 2)), "owned_partial_probe_chain_mismatch"),
                ("f6_row_counts_2", dict(mut_f6=lambda x: x["row_counts"].__setitem__("m6_review_index_map_v2", 2)), "owned_partial_probe_chain_mismatch"),
                ("f6_map_row_foreign_doc", dict(mut_f6=lambda x: x["actual_map_rows"][k0].__setitem__("doc_id", "0" * 32)), "owned_partial_probe_chain_mismatch"),
                ("f6_map_row_status", dict(mut_f6=lambda x: x["actual_map_rows"][k0].__setitem__("status", "pending")), "owned_partial_probe_chain_mismatch"),
                ("f6_map_row_order_bool", dict(mut_f6=lambda x: x["actual_map_rows"][k0].__setitem__("order_id", True)), "owned_partial_probe_chain_mismatch"),
                ("f6_chunk_proof_foreign", dict(mut_f6=lambda x: x["document_chunk_sha_proofs"][k0].__setitem__("content_sha256", "0" * 64)), "owned_partial_probe_chain_mismatch"),
                ("f6_chunk_proof_key_dropped", dict(mut_f6=lambda x: x["document_chunk_sha_proofs"].pop(k0)), "owned_partial_probe_chain_mismatch"),
                ("f6_review_pin_foreign", dict(mut_f6=lambda x: x.__setitem__("independent_review_sha256", "0" * 64)), "owned_partial_probe_chain_mismatch"),
                ("f6_disposition_pin_foreign", dict(mut_f6=lambda x: x.__setitem__("root_disposition", "docs/implementation/runtime/other.json")), "owned_partial_probe_chain_mismatch"),
                ("review_type_bad", dict(mut_rev=lambda x: x.__setitem__("record_type", "m6-b3-probe7-fresh-readonly-review@2")), "owned_partial_probe_chain_mismatch"),
                ("review_verdict_fail", dict(mut_rev=lambda x: x.__setitem__("verdict", "fail")), "owned_partial_probe_chain_mismatch"),
                ("review_id_bad", dict(mut_rev=lambda x: x.__setitem__("review_id", "review-1")), "owned_partial_probe_chain_mismatch"),
                ("review_same_session", dict(mut_rev=lambda x: x.__setitem__("reviewer_session", x["producer_session"])), "owned_partial_probe_chain_mismatch"),
                ("review_producer_foreign", dict(mut_rev=lambda x: x.__setitem__("producer_session", "session-someone-else")), "owned_partial_probe_chain_mismatch"),
                ("review_revision_foreign", dict(mut_rev=lambda x: x.__setitem__("code_revision", 23)), "owned_partial_probe_chain_mismatch"),
                ("review_revision_field_foreign", dict(mut_rev=lambda x: x.__setitem__("revision", 23)), "owned_partial_probe_chain_mismatch"),   # the real review's own code-revision field
                ("review_revision_absent", dict(mut_rev=lambda x: (x.pop("revision", None), x.pop("code_revision", None))), "owned_partial_probe_chain_mismatch"),
                ("review_typed_flag_false", dict(mut_rev=lambda x: x["typed"].__setitem__("chunks3_content_sha_verified", False)), "owned_partial_probe_chain_mismatch"),
                ("review_rf_identity_foreign", dict(mut_rev=lambda x: x["rf_config"]["identity"].__setitem__("id", "f" * 32)), "owned_partial_probe_chain_mismatch"),
                ("review_rf_config_foreign", dict(mut_rev=lambda x: x["rf_config"].__setitem__("applied_config_sha256", "0" * 64)), "owned_partial_probe_chain_mismatch"),
                ("review_docs_2", dict(mut_rev=lambda x: x["rf_documents"].__setitem__("returned", 2)), "owned_partial_probe_chain_mismatch"),
                ("review_docs_foreign", dict(mut_rev=lambda x: x["rf_documents"].__setitem__("foreign_doc_ids", ["x"])), "owned_partial_probe_chain_mismatch"),
                ("review_doc_item_foreign", dict(mut_rev=lambda x: x["rf_documents"]["items"][0].__setitem__("id", "0" * 32)), "owned_partial_probe_chain_mismatch"),
                ("review_chunks_2", dict(mut_rev=lambda x: x["rf_chunks"].pop()), "owned_partial_probe_chain_mismatch"),
                ("review_chunk_id_foreign", dict(mut_rev=lambda x: x["rf_chunks"][0].__setitem__("chunk_ids", ["zz"])), "owned_partial_probe_chain_mismatch"),
                ("review_chunk_flag_false", dict(mut_rev=lambda x: x["rf_chunks"][0].__setitem__("content_sha_eq_pins", False)), "owned_partial_probe_chain_mismatch"),
                ("review_census_12", dict(mut_rev=lambda x: x["static"].__setitem__("receipt_total_on_disk", 12)), "owned_partial_probe_chain_mismatch"),
                ("review_census_created_1", dict(mut_rev=lambda x: x["static"].__setitem__("dataset_created_receipts", 1)), "owned_partial_probe_chain_mismatch"),
                ("review_resumed_plan_foreign", dict(mut_rev=lambda x: x["static"]["dataset_resumed_verified"].__setitem__("current_r21_plan_sha256", "0" * 64)), "owned_partial_probe_chain_mismatch"),
                ("review_resumed_adoption_foreign", dict(mut_rev=lambda x: x["static"]["dataset_resumed_verified"].__setitem__("root_adoption_v2_sha256", "0" * 64)), "owned_partial_probe_chain_mismatch"),
                ("review_mutations_1", dict(mut_rev=lambda x: x["budget"].__setitem__("mutations", 1)), "owned_partial_probe_chain_mismatch"),
                ("review_mutations_authorized", dict(mut_rev=lambda x: x["static"]["three_identities"].__setitem__("mutations_authorized", True)), "owned_partial_probe_chain_mismatch"),
                ("review_flag_mutation_true", dict(mut_rev=lambda x: x["flags"].__setitem__("mutations", True)), "owned_partial_probe_chain_mismatch"),
                ("review_plan_binding_foreign", dict(mut_rev=lambda x: x["plan_and_binding"].__setitem__("plan_file_sha256", "0" * 64)), "owned_partial_probe_chain_mismatch"),
                ("disp_verdict_fail", dict(mut_disp=lambda x: x.__setitem__("native_verdict", "fail")), "owned_partial_probe_chain_mismatch"),
                ("disp_review_pin_foreign", dict(mut_disp=lambda x: x.__setitem__("review", "docs/implementation/runtime/other.json")), "owned_partial_probe_chain_mismatch"),
                ("disp_reviewer_foreign", dict(mut_disp=lambda x: x.__setitem__("reviewer_session", "session-someone-else")), "owned_partial_probe_chain_mismatch"),
                ("disp_verified_flag_false", dict(mut_disp=lambda x: x.__setitem__("chunks3_content_sha_verified", False)), "owned_partial_probe_chain_mismatch"),
                ("disp_authorization_true", dict(mut_disp=lambda x: x.__setitem__("release_authorized", True)), "owned_partial_probe_chain_mismatch"),
                ("disp_default_true", dict(mut_disp=lambda x: x.__setitem__("default_activation", True)), "owned_partial_probe_chain_mismatch"),
                ("disp_full_project_true", dict(mut_disp=lambda x: x.__setitem__("full_project_complete", True)), "owned_partial_probe_chain_mismatch"),
                ("chain_pin_missing", dict(mut_doc=lambda x: x.pop("root_physical_adoption_sha256")), "owned_partial_probe_chain_invalid"),
                ("chain_review_pin_missing", dict(mut_doc=lambda x: x.pop("independent_readonly_review")), "owned_partial_probe_chain_invalid"),
                ("chain_f6_path_credential", dict(mut_doc=lambda x: x.__setitem__("root_physical_adoption", "deploy/doris/doris514-m6-readonly.json")), "owned_partial_probe_root_physical_adoption_path_forbidden"),
                ("chain_disposition_path_credential", dict(mut_doc=lambda x: x.__setitem__("root_readonly_disposition", "deploy/doris/doris514-m6-readonly.json")), "owned_partial_probe_root_readonly_disposition_path_forbidden"),
                ("chain_review_sha_bad", dict(mut_doc=lambda x: x.__setitem__("independent_readonly_review_sha256", "0" * 64)), "owned_partial_probe_independent_readonly_review_sha_mismatch"),
                ("chain_review_missing_file", dict(mut_doc=lambda x: x.__setitem__("independent_readonly_review", "docs/implementation/runtime/nope.json")), "owned_partial_probe_independent_readonly_review_missing"),
            ]
            self.assertEqual(len(cases), 106); self.assertEqual(len({c[0] for c in cases}), 106)   # every row is distinct and kept (105 source27 rows + the source28 R5 row)
            executed = []
            for n, row in enumerate(cases):
                label, kw, want = row[0], row[1], row[2]; want_hits = row[3] if len(row) > 3 else None
                with self.subTest(label=label):   # (source26) every row runs and is recorded even after an earlier row fails (no hidden rows)
                    sub = Path(d) / f"case_{n:03d}"; sub.mkdir(parents=True, exist_ok=True)
                    dd, rel, sha, doc, hits = self._synth(st, sub, want_hits=want_hits, **kw)
                    self.assertEqual((len(hits), want_hits or 0), (want_hits or 0, want_hits or 0), label)   # the fixture really changed exactly what the row intends (rows without a receipt selector must change NO origin file)
                    if kw.get("drop_receipt") is not None:   # the 12-record negative REALLY carries 12 receipts before the production loader is called
                        dk, dn = kw["drop_receipt"]; self.assertEqual((len(doc["origin_receipts"]), sum(1 for o in doc["origin_receipts"] if o["name"] == dk)), (12, A.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS[dk] - 1))
                        self.assertEqual(sum(A.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS.values()), 13)
                    with self.assertRaises(A.TrustRefused, msg=label) as cm: A.load_owned_partial_probe(dd, self._rec(rel, sha), st)
                    self.assertEqual(cm.exception.code, want, (label, cm.exception.code, cm.exception.detail)); executed.append((label, cm.exception.code))
            self.assertEqual(len(executed), len(cases)); self.assertEqual([l for l, _ in executed], [c[0] for c in cases])
            # expected_origin_plan_sha256 binding: the right r21 sha passes, a foreign one refuses; no fallback to @1/@2 after a failed @3 validation
            self.assertEqual(A.load_owned_partial_probe(dd0, self._rec(rel0, sha0), st, expected_origin_plan_sha256=self.R21_SHA)["variant"], "owned_three_v3")
            with self.assertRaises(A.TrustRefused) as cm: A.load_owned_partial_probe(dd0, self._rec(rel0, sha0), st, expected_origin_plan_sha256="0" * 64)
            self.assertEqual((cm.exception.code, cm.exception.detail), ("owned_partial_probe_origin_mismatch", "origin plan sha != expected three-doc origin"))
            bad = dict(self._rec(rel0, sha0)); dd_b, rel_b, sha_b, _, _ = self._synth(st, Path(d) / "fallback", mut_doc=lambda x: x.__setitem__("corpus_version", "0" * 64))
            with self.assertRaises(A.TrustRefused) as cm: A.load_owned_partial_probe(dd_b, self._rec(rel_b, sha_b), st)
            self.assertEqual(cm.exception.code, "owned_partial_probe_version_mismatch")
            # the real chain files are untouched
            self.assertEqual(self._sha(REPO / self.R21), self.R21_SHA); self.assertEqual(self._sha(REPO / self.F6), "bc37617ea9579bd1183b1a50fc6fa6ceca98aa7645d76f94c119c2f583528c4d")
