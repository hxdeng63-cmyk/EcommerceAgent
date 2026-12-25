# -*- coding: utf-8 -*-
"""M6-B3 candidate tests (revision2): services/m6_authority_v2.py — root trust anchor + expiry (RC3/RC4).

标注：**SYNTHETIC fixtures**（FixtureTrust 为内存对象，origin 明确非生产）；生产信任根只读真实 root 策略文件（批准列表为空）并只做拒绝断言。
不连任何 DB/RF；不写 live 文件；-B 无 pycache；不创建任何真实 authority/registry/grant。
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]   # candidate_source -> M6-B3 -> implementation -> docs -> repo root
SCRATCH = REPO / "Temp/kb514_author/M6-B3/execution_implementation_r16/scratch"; SCRATCH.mkdir(parents=True, exist_ok=True)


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
        self.assertEqual(AUTH.CANONICAL["execution_scope_rule"], "m6-execution-scope@1"); self.assertEqual(set(AUTH.EXECUTION_SCOPES), {"initialize", "probe", "full", "initialize_recovery"})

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
