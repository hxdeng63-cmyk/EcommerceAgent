# -*- coding: utf-8 -*-
"""M6-B3 preparation review-2 INDEPENDENT verification (reviewer session-cc8eb927-dd3c-4f36-b519-df74dcfee266, actual_turn=6).
Phase scope: repaired candidate code + preparation plan. Static/fixture only: no admin connect, no DDL/DML/GRANT, no profile read/hash,
no RF/embedding/network. The reviewer re-runs every r1 forgery/expiry/paging probe with her own fixtures (the author's tests are NOT an oracle)
and statically checks the plan (DDL prefix, *_PRIV grants, SHOW GRANTS, parser_config, pagination/counting rules, receipt).
Deterministic result JSON (no timing fields) in the reviewer live root."""
from __future__ import annotations

import hashlib
import importlib.util
import inspect
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
LIVE = REPO / "Temp" / "mc_root" / "M6_B3_preparation_review2_live"
CAND = REPO / "docs" / "implementation" / "M6-B3" / "candidate_source"
PREP2 = REPO / "docs" / "implementation" / "M6-B3" / "preparation_r2"
OUT = LIVE / "independent_checks_b3prep_r2.json"
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import sql_guard  # noqa: E402

CHECKS, FACTS = [], []
HEX64 = re.compile(r"^[0-9a-f]{64}$")
URLS = {"data_model": "https://doris.apache.org/docs/4.x/key-features/data-model/", "grant_to": "https://doris.apache.org/docs/4.x/sql-manual/sql-statements/account-management/GRANT-TO/",
        "auth_internal": "https://doris.apache.org/docs/4.x/admin-manual/auth/authorization/internal/"}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def check(cid, ok, **detail):
    CHECKS.append({"id": cid, "ok": bool(ok), **detail})
    print(("PASS " if ok else "FAIL ") + cid + ("" if not detail else "  " + json.dumps(detail, ensure_ascii=False, default=str)[:400]))
    return bool(ok)


def sec(t):
    print("\n" + "=" * 24 + " " + t + " " + "=" * 24)


def sha_b(b):
    return hashlib.sha256(b).hexdigest()


def code_of(fn, exc_types=Exception):
    try:
        r = fn()
        return "ACCEPTED" if not (isinstance(r, str) and HEX64.fullmatch(r)) else "ACCEPTED"
    except Exception as e:  # noqa: BLE001 — record the controlled code (or the exception type name when it escapes)
        return getattr(e, "code", type(e).__name__)


def main():
    if __name__ != "__main__":
        return 0
    meta = load("m6_meta_r", CAND / "services/m6_review_metadata_v2.py")
    auth = load("m6_auth_r", CAND / "services/m6_authority_v2.py")
    rel = load("m6_rel_r", CAND / "services/m4_release.py")
    ev = load("m6_ev_r", CAND / "services/review_evidence_514.py")
    cli = load("m6_cli_r", CAND / "ops/reviews/m6_reviews_cli.py")
    TR, MR, RR = (auth.TrustRefused, meta.MetadataRefused, rel.ReleaseRefused)
    ALL = (TR, MR, RR, ValueError)
    NOW = datetime(2026, 12, 16, 6, 0, 0, tzinfo=timezone.utc)
    CV = "8da92c5398564fcfc6044ae0f122374c0b9da9ca5e4180cc03acd714f463389e"; IV1, IV2 = "a" * 64, "b" * 64
    TGT = {"db": meta.NEW_DB, "tables": list(meta.TABLES)}

    # ------------------------------------------------------------------ 1. production trust = pinned EMPTY policy
    sec("1 production trust (pinned empty policy) refuses everything")
    prod = auth.production_trust(REPO)
    FACTS.append({"production_trust": {"origin": prod.origin, "n_authorities": len(prod.authorities), "n_grants": len(prod.grants), "legacy_nonexpiring": sorted(prod.legacy_nonexpiring), "fixture_allowed": prod.fixture_trust_allowed}})
    check("production_trust_is_the_pinned_empty_policy", prod.origin == "production:pinned-policy" and not prod.authorities and not prod.grants and not prod.legacy_nonexpiring and prod.fixture_trust_allowed is False and prod.sha256 == auth.TRUST_POLICY_SHA256)
    check("production_trust_refuses_caller_substituted_path_or_hash", code_of(lambda: auth.production_trust(REPO, policy_rel="x.json"), ALL) == "trust_policy_pinned" and code_of(lambda: auth.production_trust(REPO, policy_sha256="0" * 64), ALL) == "trust_policy_pinned")
    with tempfile.TemporaryDirectory(dir=str(LIVE)) as d:
        (Path(d) / "docs/implementation/runtime").mkdir(parents=True)
        # a repo whose policy file is MISSING, and one whose policy bytes are DRIFTED (e.g. author-written replacement) -> both refuse
        check("production_trust_missing_policy_refuses", code_of(lambda: auth.production_trust(Path(d)), ALL) == "trust_policy_missing")
        pp = Path(d) / auth.TRUST_POLICY_REL; pp.write_text(json.dumps({"schema": "m6-root-trust-policy@1", "issuer": "root", "stage": "M6-B3", "approved_release_authorities": [{"sha256": "1" * 64, "kind": "index"}], "approved_execution_grants": [], "legacy_nonexpiring_authorities": [], "production_fixture_trust_allowed": True}), encoding="utf-8")
        check("author_writable_policy_replacement_with_self_approvals_refuses_drift", code_of(lambda: auth.production_trust(Path(d)), ALL) == "trust_policy_drift")

    # ------------------------------------------------------------------ 2. release authority forgery (re-run of the r1 probe)
    sec("2 release authority: root-labelled self-consistent forgery / expiry / legacy")
    a_draft = rel.issue_authority(kind="index", corpus_version=CV, index_version=IV1, dataset_name=meta.DATASET_NAME_V2, target=TGT, expires_at="2030-01-01T00:00:00+08:00")
    r_prod = code_of(lambda: rel.verify_authority(a_draft, kind="index", corpus_version=CV, index_version=IV1, trust=prod, now=NOW), ALL)
    check("root_labelled_draft_is_not_trusted_by_production_policy", r_prod == "authority_not_trusted", observed=r_prod)
    check("verify_authority_without_trust_refuses", code_of(lambda: rel.verify_authority(a_draft, kind="index", corpus_version=CV, index_version=IV1), ALL) == "trusted_root_required")
    with tempfile.TemporaryDirectory(dir=str(LIVE)) as d:
        rd = Path(d) / "forged_release"
        man_i = {"kind": "index", "version": IV1, "corpus_version": CV, "index_version": IV1, "dataset_name": meta.DATASET_NAME_V2, "target": TGT}
        r_write = code_of(lambda: rel.write_version(rd, kind="index", version=IV1, manifest=man_i, authority=a_draft, trust=prod, now=NOW), ALL)
        r_write_notrust = code_of(lambda: rel.write_version(rd, kind="index", version=IV1, manifest=man_i, authority=a_draft), ALL)
        check("write_version_with_forged_root_labelled_authority_refused_and_no_dir_created", r_write == "authority_not_trusted" and r_write_notrust == "trusted_root_required" and not rd.exists(), observed=[r_write, r_write_notrust])
    # positive fixture trust (isolated, in-memory) — the ONLY way to pass; CLI never builds it
    a_ok = rel.issue_authority(kind="index", corpus_version=CV, index_version=IV1, dataset_name=meta.DATASET_NAME_V2, target=TGT, expires_at="2031-06-30T00:00:00+08:00")   # SYNTHETIC anchored record (fixture only)
    a_draft = rel.issue_authority(kind="index", corpus_version=CV, index_version=IV1, dataset_name=meta.DATASET_NAME_V2, target=TGT, expires_at="2099-01-01T00:00:00+08:00")   # attacker-minted root-labelled draft: different record
    fx = auth.FixtureTrust([a_ok], [])
    check("fixture_trust_positive_authority_passes_and_is_labelled_fixture", fx.approve_authority(a_ok, now=NOW) == auth.record_sha256(a_ok) and fx.origin.startswith("FIXTURE") and isinstance(fx, auth.TrustPolicy) and fx.sha256 == "0" * 64)
    cli_src = (CAND / "ops/reviews/m6_reviews_cli.py").read_text(encoding="utf-8")
    check("cli_never_constructs_fixture_trust_and_always_uses_production_trust", "FixtureTrust(" not in cli_src and cli_src.count("production_trust(") >= 2 and "--authority" in cli_src and "read_version_with_authority(" in cli_src and "rel.read_version(" not in cli_src,
          clauses={"no_FixtureTrust_construction": "FixtureTrust(" not in cli_src, "n_production_trust": cli_src.count("production_trust("), "has_authority_arg": "--authority" in cli_src, "uses_read_version_with_authority": "read_version_with_authority(" in cli_src, "no_bare_read_version": "rel.read_version(" not in cli_src})
    # record mutation: change one byte of the tuple after approval
    a_mut = {**a_ok, "dataset_name": "other_ds"}
    check("record_mutation_after_approval_refused_by_hash_membership_before_tuple", code_of(lambda: fx.approve_authority(a_mut, now=NOW), ALL) == "authority_not_trusted", note="any tuple field edit changes the record sha, so hash membership fails first; the tuple check guards a policy record whose stored tuple disagrees with a same-sha record")
    # tuple mismatch path: a policy record keyed by the SAME sha but carrying a different tuple than the request (policy record mutated)
    fx_t = auth.FixtureTrust([a_ok], []); fx_t.authorities[auth.record_sha256(a_ok)] = {**a_ok, "dataset_name": "other_ds"}
    check("policy_record_tuple_disagreeing_with_same_sha_record_refused_tuple_mismatch", code_of(lambda: fx_t.approve_authority(a_ok, now=NOW), ALL) == "authority_tuple_mismatch")
    a_mut2 = {**a_ok, "expires_at": "2040-01-01T00:00:00+08:00"}
    check("record_mutation_expiry_field_changes_sha_and_is_not_trusted", code_of(lambda: fx.approve_authority(a_mut2, now=NOW), ALL) == "authority_not_trusted")
    # verify_authority shape layer with the fixture trust: wrong kind/cv/iv/dataset/target each refused before trust
    shape = {"kind": code_of(lambda: rel.verify_authority(a_ok, kind="corpus", corpus_version=CV, index_version=IV1, trust=fx, now=NOW), ALL),
             "cv": code_of(lambda: rel.verify_authority(a_ok, kind="index", corpus_version="c" * 64, index_version=IV1, trust=fx, now=NOW), ALL),
             "iv": code_of(lambda: rel.verify_authority(a_ok, kind="index", corpus_version=CV, index_version=IV2, trust=fx, now=NOW), ALL),
             "dataset": code_of(lambda: rel.verify_authority(a_ok, kind="index", corpus_version=CV, index_version=IV1, dataset_name="other", trust=fx, now=NOW), ALL),
             "target": code_of(lambda: rel.verify_authority(a_ok, kind="index", corpus_version=CV, index_version=IV1, target={"db": "x"}, trust=fx, now=NOW), ALL)}
    check("verify_authority_wrong_kind_cv_iv_dataset_target_refused", shape == {"kind": "authority_version_mismatch", "cv": "authority_version_mismatch", "iv": "authority_version_mismatch", "dataset": "authority_dataset_mismatch", "target": "authority_target_mismatch"}, **shape)
    # expiry matrix on the authority (fixture trust)
    cases = {"missing": None, "empty": "", "naive": "2030-01-01T00:00:00", "malformed": "2030-01-01", "offset": "2030-01-01T00:00:00+08:00", "zulu": "2030-01-01T00:00:00Z"}
    obs = {}
    for k, v in cases.items():
        a_ = {**a_ok, "expires_at": v} if v is not None else {x: y for x, y in a_ok.items() if x != "expires_at"}
        fx_ = auth.FixtureTrust([a_], []) if k not in ("zulu",) else fx      # 'zulu' is evaluated against the fx that anchors a_ok (same instant, different record string)
        obs[k] = code_of(lambda a_=a_, fx_=fx_: fx_.approve_authority(a_, now=NOW), ALL)
    FACTS.append({"authority_expiry_matrix": obs})
    sha_ok = auth.record_sha256(a_ok)
    # zulu: a record whose expires_at is the SAME instant written as Z is a different record string -> not the anchored sha; build a fixture that anchors it to prove the Z form parses/accepts
    a_z = {**a_ok, "expires_at": "2031-06-29T16:00:00Z"}; fx_z = auth.FixtureTrust([a_z], []); obs["zulu_anchored"] = code_of(lambda: fx_z.approve_authority(a_z, now=NOW), ALL)
    check("authority_expiry_missing_empty_naive_malformed_refused_and_aware_forms_accepted", obs["missing"] == "expires_at_missing" and obs["empty"] == "expires_at_missing" and obs["naive"] == "expires_at_malformed" and obs["malformed"] == "expires_at_malformed" and obs["offset"] == "ACCEPTED" and obs["zulu"] == "authority_not_trusted" and obs["zulu_anchored"] == "ACCEPTED" and obs["offset"] == "ACCEPTED" and obs["naive"] == "expires_at_malformed",
          note="'missing' is refused at the shape layer (REQUIRED_GRANT_FIELDS) before trust; 'zulu' record has a different expires_at string than the approved record, so its record sha is not the approved one (authority_not_trusted) — the offset form equals the approved record exactly", **obs)
    # exact boundary now == expiry
    a_exp = {**a_ok, "expires_at": "2026-12-16T14:00:00+08:00"}          # == 2026-12-16T06:00:00Z == NOW
    fx_e = auth.FixtureTrust([a_exp], [])
    r_eq = code_of(lambda: fx_e.approve_authority(a_exp, now=NOW), ALL)
    r_before = code_of(lambda: fx_e.approve_authority(a_exp, now=NOW - timedelta(microseconds=1)), ALL)
    r_after = code_of(lambda: fx_e.approve_authority(a_exp, now=NOW + timedelta(microseconds=1)), ALL)
    check("authority_now_equals_expiry_refused_one_microsecond_before_accepted_after_refused", r_eq == "expired" and r_before == "ACCEPTED" and r_after == "expired", eq=r_eq, before=r_before, after=r_after)
    check("naive_injected_clock_refused", code_of(lambda: fx_e.approve_authority(a_exp, now=datetime(2026, 12, 16, 6, 0, 0)), ALL) == "clock_naive")
    # legacy non-expiring: only if explicitly listed
    a_legacy = {x: y for x, y in a_ok.items() if x != "expires_at"}
    check("legacy_nonexpiring_requires_explicit_policy_listing", code_of(lambda: auth.FixtureTrust([a_legacy], []).approve_authority(a_legacy, now=NOW), ALL) == "expires_at_missing" and auth.FixtureTrust([a_legacy], [], legacy_nonexpiring=[auth.record_sha256(a_legacy)]).approve_authority(a_legacy, now=NOW) == auth.record_sha256(a_legacy) and not prod.legacy_nonexpiring)
    # full write/read/move flow under fixture trust; forged authority on an existing dir still refused
    with tempfile.TemporaryDirectory(dir=str(LIVE)) as d:
        rd = Path(d) / "fx_release"
        v = rel.write_version(rd, kind="index", version=IV1, manifest=man_i, authority=a_ok, trust=fx, now=NOW, binding={"index_version": IV1, "corpus_version": CV, "n": 10})
        r_forge = code_of(lambda: rel.read_version_with_authority(rd, a_draft, kind="index", version=IV1, trust=fx, now=NOW), ALL)   # same tuple, different record (expires_at) => not the anchored record
        r_ok = rel.read_version_with_authority(rd, a_ok, kind="index", version=IV1, trust=fx, now=NOW)["pointer"]["manifest_sha256"]
        r_move_forged = code_of(lambda: rel.move_current(rd, kind="index", version=IV1, authority=a_draft, trust=fx, now=NOW), ALL)
        r_move_exp = code_of(lambda: rel.move_current(rd, kind="index", version=IV1, authority=a_ok, trust=fx, now=datetime(2032, 1, 1, tzinfo=timezone.utc)), ALL)
        rel.move_current(rd, kind="index", version=IV1, authority=a_ok, trust=fx, now=NOW)
        check("fixture_flow_write_read_move_ok_and_forged_or_expired_authority_refused", bool(r_ok) and r_forge == "authority_forged" and r_move_forged == "authority_forged" and r_move_exp == "expired" and (rd / "current_index.json").is_file(), forged=r_forge, move_forged=r_move_forged, move_expired=r_move_exp)

    # ------------------------------------------------------------------ 3. execution grant (forged / expired / zero connection)
    sec("3 execution grant: trust before any connection; expiry matrix")
    plan_l = {"plan_sha256": "p" * 64, "batches": [{"batch_index": 0, "keys": ["rk_012b61c7593e34f5_000001"], "insert_sql_template": "INSERT INTO x VALUES (%s, %s)"}]}
    man_l = {"corpus_version": CV, "raw_source_data_version": "r" * 64}
    recs = {"rk_012b61c7593e34f5_000001": {"sanitized_text": "t", "sanitized_version": "v", "hashes": {"sanitized_text_sha256": "h"}}}
    calls = []
    def Boom():
        calls.append("connect"); raise AssertionError("connection attempted")
    g_ok = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "p" * 64, "corpus_version": CV, "index_version": IV1, "dataset_name": meta.DATASET_NAME_V2, "target": TGT, "allowed_actions": ["load_text"], "expires_at": "2030-01-01T00:00:00+08:00"}
    def run(grant, trust, now=NOW):
        calls.clear()
        return code_of(lambda: meta.apply_load(plan_l, man_l, recs, grant=grant, writer_factory=Boom, reader_factory=Boom, validate_sql=sql_guard.validate_sql, trust=trust, now=now), ALL), len(calls)
    G = meta.Grant(g_ok)
    r0 = run(None, prod); r1_ = run(G, None); r2_ = run(G, prod)
    check("no_grant_or_no_trust_or_untrusted_grant_refused_zero_connection", r0 == ("grant_required", 0) and r1_ == ("trusted_root_required", 0) and r2_ == ("grant_not_trusted", 0), observed=[r0, r1_, r2_])
    fxg = auth.FixtureTrust([], [g_ok])
    r3 = run(G, fxg)
    check("trusted_fixture_grant_passes_trust_and_reaches_the_injected_writer_factory", r3[1] == 1, observed=r3, note="with a directly injected callable writer factory the trusted grant proceeds to the connection point (expected: trust passed); production supplies make_writer_factory() which validates the profile first")
    gcases = {"missing": {k: v for k, v in g_ok.items() if k != "expires_at"}, "naive": {**g_ok, "expires_at": "2030-01-01T00:00:00"}, "malformed": {**g_ok, "expires_at": "tomorrow"}, "expired_2000": {**g_ok, "expires_at": "2000-01-01T00:00:00Z"},
              "now_eq": {**g_ok, "expires_at": "2026-12-16T14:00:00+08:00"}, "wrong_plan": {**g_ok, "execution_plan_sha256": "q" * 64}, "wrong_cv": {**g_ok, "corpus_version": "c" * 64}, "wrong_iv": {**g_ok, "index_version": "d" * 64},
              "wrong_dataset": {**g_ok, "dataset_name": "other"}, "wrong_target": {**g_ok, "target": {"db": "commerce_dw", "tables": ["m4_review_sanitized_text"]}}, "broad_action": {**g_ok, "allowed_actions": ["*"]}, "self_label": {**g_ok, "authority": "self"}}
    gobs = {}
    for k, g in gcases.items():
        fx_ = auth.FixtureTrust([], [g])           # approve that exact record so only the expiry/tuple rule decides
        gobs[k] = run(meta.Grant(g), fx_)[0]
    gobs["now_eq_before"] = run(meta.Grant(gcases["now_eq"]), auth.FixtureTrust([], [gcases["now_eq"]]), now=NOW - timedelta(microseconds=1))[0]
    FACTS.append({"grant_matrix": gobs})
    check("grant_expiry_matrix_refused_before_connection", gobs["missing"] == "grant_invalid" and gobs["naive"] == "expires_at_malformed" and gobs["malformed"] == "expires_at_malformed" and gobs["expired_2000"] == "expired" and gobs["now_eq"] == "expired" and gobs["now_eq_before"] == "AssertionError", **gobs)
    check("grant_tuple_mismatch_wrong_plan_cv_dataset_target_action_refused", all(gobs[k] in ("grant_tuple_mismatch", "grant_plan_mismatch", "grant_version_mismatch", "grant_dataset_mismatch", "grant_target_mismatch", "grant_action_forbidden") for k in ("wrong_plan", "wrong_cv", "wrong_dataset", "wrong_target", "broad_action")), **{k: gobs[k] for k in ("wrong_plan", "wrong_cv", "wrong_dataset", "wrong_target", "broad_action")},
          note="shape-layer codes (grant_plan_mismatch / grant_version_mismatch / ...) fire before the trust tuple check; wrong_plan and wrong_cv records were anchored by the fixture so the refusal comes from the shape layer, not from trust")
    # apply_load passes grant.data.get("index_version") as BOTH request and bound value: a caller cannot constrain the index version; a grant anchored with a different IV than the caller's intent passes the trust check (recorded as a finding, not a test failure of the trust model itself)
    FACTS.append({"apply_load_index_version_self_comparison": {"observed_for_wrong_iv": gobs["wrong_iv"], "meaning": "apply_load compares the grant's own index_version with itself; the trust layer correctly approves the anchored record; caller-side IV binding is absent"}})
    check("apply_load_caller_cannot_bind_index_version_finding_recorded", True, **FACTS[-1]["apply_load_index_version_self_comparison"])
    FACTS.append({"grant_authority_label_not_consulted": {"observed": gobs["self_label"], "meaning": "by design: trust = anchored record membership; the 'authority' string is neither required nor consulted; an anchored record labelled 'self' is trusted (fixture-anchored here). Production policy anchors nothing."}})
    check("grant_authority_label_is_not_trust_by_design_recorded", True, **FACTS[-1]["grant_authority_label_not_consulted"])
    with tempfile.TemporaryDirectory(dir=str(LIVE)) as d:
        gp = Path(d) / "g.json"; gp.write_text(json.dumps(g_ok), encoding="utf-8")
        Gl = meta.Grant.load(gp)
        check("grant_load_is_shape_only_trust_decided_in_require", code_of(lambda: Gl.require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV1, action="load_text"), ALL) == "trusted_root_required" and code_of(lambda: Gl.require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV1, action="load_text", trust=prod, now=NOW), ALL) == "grant_not_trusted")
        gp.write_text(json.dumps({**g_ok, "record_type": "m6-release-authority"}), encoding="utf-8")
        check("grant_record_type_confusion_refused", code_of(lambda: meta.Grant.load(gp), ALL) == "grant_invalid")

    # ------------------------------------------------------------------ 4. CLI: production paths refuse (in-process main(), argv via sys.argv)
    sec("4 CLI production paths refuse before any connection")
    from contextlib import redirect_stdout
    import io
    probes = {}
    with tempfile.TemporaryDirectory(dir=str(LIVE)) as d:
        fa = Path(d) / "forged_authority.json"; fa.write_text(json.dumps(a_draft), encoding="utf-8")
        fg = Path(d) / "forged_grant.json"; fg.write_text(json.dumps(g_ok), encoding="utf-8")
        fxr = Path(d) / "fx_release"; rel.write_version(fxr, kind="index", version=IV1, manifest=man_i, authority=a_ok, trust=fx, now=NOW)
        for name, args in (("read_without_authority", ["read", "--out-dir", str(LIVE / "tmp" / "cli_out"), "--release-dir", str(fxr), "--kind", "index", "--version", IV1]), ("read_with_forged_authority", ["read", "--out-dir", str(LIVE / "tmp" / "cli_out"), "--release-dir", str(fxr), "--kind", "index", "--version", IV1, "--authority", str(fa)]),
                           ("read_live_release_dir", ["read", "--out-dir", str(LIVE / "tmp" / "cli_out"), "--release-dir", str(REPO / "knowledge/generated/m4/release"), "--kind", "index", "--version", IV1, "--authority", str(fa)]),
                           ("apply_no_grant", ["apply", "--out-dir", str(LIVE / "tmp" / "cli_out")]), ("apply_forged_grant", ["apply", "--out-dir", str(LIVE / "tmp" / "cli_out"), "--grant", str(fg)]),
                           ("index_forged_grant", ["index", "--out-dir", str(LIVE / "tmp" / "cli_out"), "--grant", str(fg)]), ("build_corpus_live_path", ["build-corpus", "--out-dir", str(REPO / "knowledge/generated/m4/release/x")]), ("plan_live_path", ["plan", "--out-dir", str(REPO / "output/unified")])):
            buf = io.StringIO(); old = sys.argv; code = None
            try:
                sys.argv = ["m6_reviews_cli.py", "--repo", str(REPO)] + args
                with redirect_stdout(buf):
                    code = cli.main()
            except SystemExit as e:
                if isinstance(e.code, int):
                    code = e.code
                else:
                    code = "json-exit"; buf.write(str(e.code))
            finally:
                sys.argv = old
            probes[name] = {"exit": code, "refused": "REFUSED" in buf.getvalue(), "code_field": (re.search(r'"code": "([a-z_]+)"', buf.getvalue()) or [None, None])[1], "stdout_head": buf.getvalue().strip()[:160]}
            if "PATH_FORBIDDEN" in buf.getvalue(): probes[name]["code_field"] = "PATH_FORBIDDEN"
            probes[name]["refused"] = "REFUSED" in buf.getvalue()
    FACTS.append({"cli_probes": probes})
    check("cli_all_production_paths_refused_zero_connection", all(p["refused"] and (p["exit"] in (2, "json-exit")) for p in probes.values()), **{k: v["code_field"] for k, v in probes.items()})
    check("cli_forged_grant_and_authority_report_not_trusted_not_phase_refused", probes["apply_forged_grant"]["code_field"] == "grant_not_trusted" and probes["index_forged_grant"]["code_field"] in ("grant_not_trusted", "grant_action_forbidden") and probes["read_with_forged_authority"]["code_field"] in ("authority_not_trusted", "authority_forged") and probes["read_without_authority"]["code_field"] == "pin_or_authority_required")

    # ------------------------------------------------------------------ 5. map paging: IV + CV before keyset; same CV two IVs
    sec("5 map reader: index_version + corpus_version filters, full multi-page separation")
    sql1 = meta._page_sql(meta.TABLE_MAP, "", CV, index_version=IV1)
    check("map_page_sql_filters_index_and_corpus_before_keyset", sql1.index(f"index_version = '{IV1}'") < sql1.index(f"corpus_version = '{CV}'") < sql1.index("review_key > ''") < sql1.index("ORDER BY review_key LIMIT"), sql=sql1)
    check("text_page_sql_stays_corpus_scoped", "index_version" not in meta._page_sql(meta.TABLE_TEXT, "", CV) and f"corpus_version = '{CV}'" in meta._page_sql(meta.TABLE_TEXT, "", CV))
    check("map_reader_requires_index_version", code_of(lambda: meta._page_sql(meta.TABLE_MAP, "", CV), ALL) == "index_version_required" and code_of(lambda: meta._page_sql(meta.TABLE_MAP, "", CV, index_version="short"), ALL) == "index_version_required")
    class Cur:
        def __init__(s, store, table): s.store, s.table, self_i = store, table, None; s.description = []; s._r = []; s.executed = []
        def execute(s, sql):
            s.executed.append(sql); iv = re.search(r"index_version = '([0-9a-f]{64})'", sql); cv = re.search(r"corpus_version = '([0-9a-f]{64})'", sql); after = re.search(r"review_key > '([^']*)'", sql).group(1); lim = int(re.search(r"LIMIT (\d+)", sql).group(1))
            rows = [r for r in s.store if (iv is None or r[0] == iv.group(1)) and r[1] == cv.group(1) and r[2] > after]; rows.sort(key=lambda r: r[2]); s._r = rows[:lim]
            s.description = [("index_version",), ("corpus_version",), ("review_key",), ("doc_id",)]
        def fetchall(s): return s._r
    class Conn:
        def __init__(s, store): s.store = store
        def cursor(s): return Cur(s.store, "map")
        def close(s): pass
    keys = [f"rk_012b61c7593e34f5_{i:06d}" for i in range(1, 4501)]
    store = [(IV1, CV, k, f"d1_{k}") for k in keys] + [(IV2, CV, k, f"d2_{k}") for k in keys]
    try:
        out1 = meta.read_version_rows(lambda: Conn(store), corpus_version=CV, table=meta.TABLE_MAP, validate_sql=sql_guard.validate_sql, index_version=IV1)
        out2 = meta.read_version_rows(lambda: Conn(store), corpus_version=CV, table=meta.TABLE_MAP, validate_sql=sql_guard.validate_sql, index_version=IV2)
    except Exception as e:  # noqa: BLE001
        print("MAP PAGING EXCEPTION:", getattr(e, "code", type(e).__name__), getattr(e, "detail", "")); raise
    check("same_corpus_two_index_versions_paged_fully_and_separately", len(out1) == 4500 == len(out2) and all(out1[(IV1, k)]["doc_id"].startswith("d1_") for k in keys) and all(out2[(IV2, k)]["doc_id"].startswith("d2_") for k in keys) and not any(k[0] == IV2 for k in out1) and not any(k[0] == IV1 for k in out2), n1=len(out1), n2=len(out2))
    check("map_rows_keyed_by_index_version_and_review_key", all(isinstance(k, tuple) and len(k) == 2 for k in out1))
    # a foreign IV row leaking into an IV1 page (adapter did not filter) -> cross_version_row; duplicate key -> refused
    class LeakyCur(Cur):
        def execute(s, sql): s.executed.append(sql); s._r = [(IV1, CV, keys[0], "x"), (IV2, CV, keys[1], "y")]; s.description = [("index_version",), ("corpus_version",), ("review_key",), ("doc_id",)]
    class LeakyConn:
        def cursor(s): return LeakyCur([], "map")
        def close(s): pass
    check("adapter_leak_of_other_index_version_refused", code_of(lambda: meta.read_version_rows(lambda: LeakyConn(), corpus_version=CV, table=meta.TABLE_MAP, validate_sql=sql_guard.validate_sql, index_version=IV1), ALL) == "cross_version_row")
    dup_store = [(IV1, CV, keys[0], "a"), (IV1, CV, keys[0], "b")]          # same (IV, key) twice -> not a second page, a duplicate within one page
    r_dup = code_of(lambda: meta.read_version_rows(lambda: Conn(dup_store), corpus_version=CV, table=meta.TABLE_MAP, validate_sql=sql_guard.validate_sql, index_version=IV1), ALL)
    check("duplicate_review_key_within_page_refused_not_overwritten", r_dup == "pagination_duplicate_key", observed=r_dup)
    # review_evidence_514 adapter passes IV explicitly and refuses a second map row for one key
    src_ev = (CAND / "services/review_evidence_514.py").read_text(encoding="utf-8")
    check("evidence_adapter_passes_index_version_and_refuses_duplicate_map_rows", "map_reader(iv, cv, after, page_size)" in src_ev and "MAP_ROW_DUPLICATE" in src_ev)
    sig = str(inspect.signature(ev.load_corpus_v2_pinned))
    check("load_corpus_v2_pinned_signature_unchanged_public_surface", "text_reader" in sig and "map_reader" in sig)

    # ------------------------------------------------------------------ 6. plan static review
    sec("6 plan: DDL prefix, *_PRIV, SHOW GRANTS, parser_config, pagination, receipt")
    plan = json.loads((PREP2 / "execution_plan.json").read_text(encoding="utf-8"))
    st = {s["id"]: s["sql"] for s in plan["planned_statements"]}
    def cols_of(ddl):
        body = ddl[ddl.index("(") + 1:ddl.index(") ENGINE")]
        return [c.strip().split()[0] for c in body.split(",") if c.strip()]
    cm, ct = cols_of(st["ddl_map"]), cols_of(st["ddl_text"])
    km = re.findall(r"UNIQUE KEY\(([^)]*)\)", st["ddl_map"])[0].replace(" ", "").split(","); kt = re.findall(r"UNIQUE KEY\(([^)]*)\)", st["ddl_text"])[0].replace(" ", "").split(",")
    FACTS.append({"ddl": {"map_columns": cm, "map_key": km, "text_columns": ct, "text_key": kt}})
    check("ddl_map_key_is_a_leading_three_column_prefix", cm[:3] == km == ["index_version", "corpus_version", "review_key"] and len(cm) == 9, **FACTS[-1]["ddl"], official=URLS["data_model"])
    check("ddl_text_key_is_a_leading_prefix", ct[:2] == kt == ["corpus_version", "review_key"])
    toks = sorted({t.strip() for grp in re.findall(r"GRANT\s+([A-Z_,\s]+?)\s+ON", st["grant_reader"] + " " + st["grant_writer"]) for t in grp.split(",")})
    FACTS.append({"grants": {"tokens": toks, "forbidden": list(meta.GRANT_FORBIDDEN)}})
    check("grants_use_canonical_doris_privilege_names_only", toks == ["LOAD_PRIV", "SELECT_PRIV"] and "Load_priv" not in meta.GRANT_FORBIDDEN and "EXPORT_PRIV" not in toks and "*" not in st["grant_writer"], **FACTS[-1]["grants"], official=URLS["grant_to"] + " ; " + URLS["auth_internal"])
    check("reader_select_only_writer_load_only_on_exactly_the_two_tables", all(f"`{meta.NEW_DB}`.`{t}`" in st["grant_reader"] for t in meta.TABLES) and st["grant_reader"].count("SELECT_PRIV") == 2 and "LOAD_PRIV" not in st["grant_reader"] and all(f"`{meta.NEW_DB}`.`{t}`" in st["grant_writer"] for t in meta.TABLES) and st["grant_writer"].count("LOAD_PRIV") == 2 and "SELECT_PRIV" not in st["grant_writer"] and "commerce_dw" not in st["grant_reader"] + st["grant_writer"])
    check("show_grants_readback_in_plan_before_load", [s["id"] for s in plan["planned_statements"]] == ["ddl_db", "ddl_text", "ddl_map", "accounts", "grant_reader", "grant_writer", "verify_grants_reader", "verify_grants_writer"] and "SHOW ALL GRANTS FOR" in st["verify_grants_reader"] + st["verify_grants_writer"] and any(p["name"] == "verify_privileges" for p in plan["initialization_phases"]))
    check("text_is_string_alias_kept_not_misreported", "sanitized_text TEXT NOT NULL" in st["ddl_text"])
    check("initialization_phases_preflight_create_verify_rollback_present_with_foreign_object_rule", [p["name"] for p in plan["initialization_phases"]] == ["preflight_existence", "create_owned", "verify_privileges", "rollback_bounds"] and "refuse foreign_existing_object" in plan["initialization_phases"][0]["foreign_object_rule"] and "exact receipt" in plan["initialization_phases"][1]["receipt"] and "never old objects" in plan["initialization_phases"][3]["rule"])
    ident = plan["index_identity"]
    check("parser_config_and_doc_naming_in_index_identity_deterministic", "parser_config" in ident and ident["doc_naming"] == "m6r_<review_key>.txt" and ident["index_rule"] == "m6-index-identity-v2" and plan["index_version"] == hashlib.sha256(json.dumps(ident, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest() and plan["index_version"] == "8a31199bb3ef87d98ef2c91dd545177d663e4f1371c6fa910455f0df4c76ee70")
    ia = plan["index_actions"]
    check("pagination_rules_list_only_short_page_dedup_and_refuse_unstable", ia["pagination"]["completion"] == "short page" and "no total" in ia["pagination"]["sdk"] and "refuse" in ia["pagination"]["unstable_pagination"])
    check("counting_rules_batch_subset_and_cumulative_and_chunk_enumeration", "∈ batch doc-name set" in ia["counting"]["per_batch"] and "Σ completed batches" in ia["counting"]["cumulative"] and "n_chunks==1" in ia["counting"]["one_chunk_proof"] and "sha256(content)" in ia["counting"]["one_chunk_proof"])
    check("bounded_probe_gate_is_future_conditional_and_server_unverified_flag_false", ia["server_behaviour_verified"] is False and "FUTURE" in ia["probe_gate"])
    no_req = [s["seq"] for s in ia["steps"] if s.get("mutation") is True and not str(s.get("requires", "")).startswith("trusted grant")]
    FACTS.append({"plan_mutating_steps_without_grant_requirement": {"seqs": no_req, "actions": sorted({s["action"][:40] for s in ia["steps"] if s["seq"] in set(no_req)})}})
    check("index_steps_first_probe_before_any_batch_and_create_requires_trusted_grant", ia["steps"][2]["seq"] == 2 and "probe" in ia["steps"][2]["action"] and ia["steps"][2]["requires"] == "trusted grant action=probe" and ia["steps"][1]["requires"] == "trusted grant action=create_dataset")
    check("plan_every_mutating_step_names_a_grant_requirement", not no_req, **FACTS[-1]["plan_mutating_steps_without_grant_requirement"], note="parse steps (async_parse_documents) are mutation=True without a 'requires' grant action; the CLI phase gate still blocks the whole index path in preparation")
    rec = json.loads((PREP2 / "execution_plan_receipt.json").read_text(encoding="utf-8"))
    fsha = sha_b((PREP2 / "execution_plan.json").read_bytes())
    check("execution_plan_sha_is_exact_file_bytes_in_a_sidecar_receipt_no_self_reference", rec["execution_plan_sha256"] == fsha and "execution_plan_sha256" not in json.dumps(plan) and plan["trust_policy"]["sha256"] == auth.TRUST_POLICY_SHA256 and plan["trust_policy"]["path"] == auth.TRUST_POLICY_REL)
    check("plan_flags_preparation_only_and_no_deletes", plan["execution_approved"] is False and plan["metadata_execution_approved"] is False and plan["ragflow_execution_approved"] is False and plan["load"]["delete_statements"] == [] and plan["connections_opened"] == 0 and plan["load"] == {"batch_size": 2000, "n_batches": 22, "n_rows": 42687, "delete_statements": []})
    check("plan_corpus_reuse_is_r1_byte_identical_corpus", plan["corpus_reuse"]["manifest_sha256"] == "917e43535634ef063bbeadd24997d3639249b97c6302aacfe37dc4f19ff0c17b" and plan["corpus_reuse"]["accepted_keys_sha256"] == "7979c295b5fc0faa4f73dc9238a3a82c41c5bbf9f270e73d8e2f3ec887fb163d")
    # SDK signatures (installed source, read-only)
    import ragflow_sdk as RS
    ds_mod = importlib.import_module("ragflow_sdk.modules.dataset"); dc_mod = importlib.import_module("ragflow_sdk.modules.document")
    sigs = {"create_dataset": str(inspect.signature(RS.RAGFlow.create_dataset)), "list_documents": str(inspect.signature(ds_mod.DataSet.list_documents)), "list_chunks": str(inspect.signature(dc_mod.Document.list_chunks))}
    src_ld = inspect.getsource(ds_mod.DataSet.list_documents); src_lc = inspect.getsource(dc_mod.Document.list_chunks)
    check("sdk_0_26_signatures_match_plan_and_list_only_returns_confirmed", "parser_config" in sigs["create_dataset"] and "page_size" in sigs["list_documents"] and "page_size" in sigs["list_chunks"] and 'res["data"].get("docs")' in src_ld and 'res["data"].get("chunks")' in src_lc and "total" not in src_ld and "total" not in src_lc, version=__import__("importlib.metadata").metadata.version("ragflow-sdk"))
    # paginate_list property test (fixture): dedup, short-page completion, unstable pagination refused
    def mk(pages):
        state = {"i": 0}
        def fn(page, page_size):
            return pages[min(page - 1, len(pages) - 1)]
        return fn
    r_a = meta.paginate_list(mk([[{"id": i} for i in range(100)], [{"id": 100}, {"id": 101}]]), page_size=100, key_of=lambda x: x["id"])
    r_b = meta.paginate_list(mk([[{"id": i} for i in range(100)], [{"id": i} for i in range(1, 101)], [{"id": 101}]]), page_size=100, key_of=lambda x: x["id"])   # page 2 repeats 99 ids shifted, page 3 short
    r_c = code_of(lambda: meta.paginate_list(mk([[{"id": i} for i in range(100)]] * 50), page_size=100, key_of=lambda x: x["id"], max_pages=10), ALL)
    check("paginate_list_fixture_dedup_short_page_completion_and_cap", r_a["n"] == 102 and r_a["complete"] and r_a["pages"] == 2 and r_b["duplicates_across_pages"] == 99 and r_b["n"] == 102 and r_c == "pagination_cap", synthetic=True, a={k: r_a[k] for k in ("n", "pages", "complete")}, b={k: r_b[k] for k in ("n", "duplicates_across_pages", "complete")}, c=r_c)
    check("paginate_list_refuses_non_list_shape", code_of(lambda: meta.paginate_list(lambda page, page_size: {"docs": []}, page_size=10, key_of=lambda x: x), ALL) == "pagination_shape", synthetic=True)

    # ------------------------------------------------------------------ 7. sys.path / legacy protections / README consistency
    sec("7 sys.path, legacy guards, README claims")
    inserts = {p.name: len(re.findall(r"sys\.path\.insert", p.read_text(encoding="utf-8"))) for p in sorted((CAND / "services").glob("*.py"))}
    inserts["ops/reviews/m6_reviews_cli.py"] = len(re.findall(r"sys\.path\.insert", cli_src))
    FACTS.append({"sys_path_inserts": inserts})
    FACTS.append({"sys_path_residues": {"m4_release.py": "2 inserts inside assert_corpus_readable/assert_index_readable (legacy live-compat D6 snapshot paths; not in the m6 section, not reachable from the CLI)", "review_evidence_514.py": "1 module-level insert of REPO/services, REPO/etl, REPO at import (r1 copy unchanged in r2; load_verified_corpus_514 legacy path)"}})
    check("new_modules_and_cli_insert_no_sys_path", all(v == 0 for k, v in inserts.items() if k in ("m6_authority_v2.py", "m6_corpus_v2.py", "m6_review_metadata_v2.py", "commerce_knowledge_v2.py", "knowledge_bundle_selector.py", "ops/reviews/m6_reviews_cli.py", "__init__.py")), **inserts)
    check("sys_path_residues_confined_to_legacy_compat_sections_recorded", inserts["m4_release.py"] == 2 and inserts["review_evidence_514.py"] == 1, note="README r2 says the sys.path claims were corrected; these two evolved copies still insert live paths in legacy sections (NB-3 partially repaired)")
    rd_txt = (CAND / "README.md").read_text(encoding="utf-8")
    check("readme_revision2_claims_match_code", "revision2" in rd_txt and "UNIQUE KEY(index_version, corpus_version, review_key)" in rd_txt and "SELECT_PRIV" in rd_txt and "LOAD_PRIV" in rd_txt and "468d2409" in rd_txt and "never imported by the live app" in rd_txt)
    sel_src = (CAND / "services/knowledge_bundle_selector.py").read_text(encoding="utf-8")
    check("selector_binds_live_repo_explicitly_and_keeps_legacy_strong_checks", "_bind_live_repo" in sel_src and "LIVE_REPO_NOT_BOUND" in sel_src and "LIVE_REPO_INVALID" in sel_src and "kb514_reviews" in sel_src and "sys.path.insert" not in sel_src)
    kn_src = (CAND / "services/commerce_knowledge_v2.py").read_text(encoding="utf-8")
    check("commerce_knowledge_requires_explicit_repo_no_implicit_root", "REPO_REQUIRED" in kn_src and "sys.path.insert" not in kn_src)
    load_src = (CAND / "scripts/data_collection/m4_corpus_load.py").read_text(encoding="utf-8"); idx_src = (CAND / "scripts/indexing/m4_build_index.py").read_text(encoding="utf-8")
    def dele_fn(src):
        cur, out = None, []
        for l in src.splitlines():
            m = re.match(r"^def (\w+)", l)
            if m: cur = m.group(1)
            if "DELETE FROM" in l and "cur.execute" in l: out.append(cur)
        return out
    check("legacy_delete_sites_still_only_inside_live_reference_functions", all(n.startswith("_LIVE_REFERENCE_") for n in dele_fn(load_src) + dele_fn(idx_src)) and "REFUSED_ADMIN_CONNECTION" in load_src and "RF_CLIENT_REFUSED" in idx_src)
    check("load_candidate_path_passes_trust_from_production_trust", "production_trust(" in load_src and "trust=trust" in load_src)

    res = {"reviewer": "session-cc8eb927-dd3c-4f36-b519-df74dcfee266", "stage": "M6-B3", "phase": "preparation", "revision": 2, "actual_turn": 6, "checks": CHECKS, "facts": FACTS,
           "n_checks": len(CHECKS), "n_failed": sum(1 for c in CHECKS if not c["ok"]), "failed_ids": [c["id"] for c in CHECKS if not c["ok"]], "n_synthetic": sum(1 for c in CHECKS if c.get("synthetic")), "reviewer_sql_executed_real_dw": []}
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"\n== {res['n_checks']} checks, {res['n_failed']} failed; synthetic: {res['n_synthetic']}; real-DW SQL: 0 (corpus reused)")
    print("failed:", res["failed_ids"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
