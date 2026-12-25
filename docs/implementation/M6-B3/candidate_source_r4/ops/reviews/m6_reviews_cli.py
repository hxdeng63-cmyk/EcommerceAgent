# -*- coding: utf-8 -*-
"""M6-B3 candidate r4: ops/reviews/m6_reviews_cli.py — candidate preparation entry (plan generation / offline corpus / pinned read). ISOLATED; own process.

所有权：M6-B3 候选源 r4（revision23 artifact；producer session-a6285c77-77d5-42cc-9cf6-8ec0c135787d / actual_turn 2）。live app 不导入；不改 live 模块/sys.path
（本文件不向 sys.path 插入任何目录；live 只读原件按文件路径 importlib 装载，repo 由 --repo 显式给出或由模块位置推导）。

子命令：
  build-corpus   离线全量接受语料（DS02 + 只读 DW514 关联 + 既有守卫；零 admin/零写库）→ <out-dir>/corpus/*   （r4：语料已冻结接受，**不重建**；保留入口）
  plan           只生成 r4 execution_plan（精确计划：inputs/probe/子计划 digest/live 见证/命令/阶段/预算）+ receipt（文件 SHA，无自引用）+ planned_statements.sql；零连接
  apply|index    **委派**：真实执行只在 m6_execute_cli（共享 operator）；此处一律拒绝 delegate_to_execute_cli（零连接）
  read           按 pin 读候选版本目录（candidate m4_release m6 section）并核 authority（信任 = root anchor + 锚定 release registry；registries=null → 拒绝）；零 DB
任何 legacy 目标（commerce_dw.m4_review_*、m4_review_corpus_v1、live release 树、output/unified、旧作者输出树）出现在参数中 → 拒绝。
"""
from __future__ import annotations

import argparse
import hashlib as _hl
import importlib.util as _ilu
import json as _json
import sys as _sys
from pathlib import Path as _P

_CAND = _P(__file__).resolve().parents[2]
_CAND_SERVICES = _CAND / "services"
SESSION = "session-a6285c77-77d5-42cc-9cf6-8ec0c135787d"   # (revision23) fresh native author, actual turn 2 (the old author B session is closed; its failed actual33 scope is retained, never re-prompted)
ACTUAL_TURN = 2
REVISION = 23                                  # report revision (candidate tree stays r4); logical artifact 23, actor/test/native turn 2
CANDIDATE_REVISION = 4
LEGACY_PARTS = ("knowledge/generated/m4/release", "knowledge/generated/commerce_kb_514", "output/unified", "m4_review_corpus_v1", "data/processed")
FORBIDDEN_DIR_NAMES = frozenset({"execution_implementation", "preparation", "preparation_r2", "m6-b1", "m6-b2", "output", "unified", "candidate_source"})   # whole path components only (write targets)


def _load_module(name: str, path: _P):
    spec = _ilu.spec_from_file_location(name, str(path))
    mod = _ilu.module_from_spec(spec)
    _sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _guard_path(p: _P, what: str) -> _P:
    """写目标路径守卫（out_dir / release_dir）：legacy 子串 + 整段目录名（旧作者输出树/live 树/旧 candidate_source）；只读输入（--corpus-dir）不经此守卫。"""
    rp = _P(p).resolve(strict=False)
    norm = str(rp).replace("\\", "/").lower()
    hit = next((bad for bad in LEGACY_PARTS if bad in norm), None) or next((part for part in rp.parts if part.lower() in FORBIDDEN_DIR_NAMES), None)
    if hit:
        raise SystemExit(_json.dumps({"cli": "REFUSED", "code": "PATH_FORBIDDEN", "what": what, "matched": hit}, ensure_ascii=False))
    return rp


def _derived_repo() -> _P:
    return _CAND.parents[3]          # candidate_source_r4 → M6-B3 → implementation → docs → repo


def _out(out_dir: _P, obj: dict, name: str) -> None:
    (out_dir / name).write_text(_json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def _flags() -> dict:
    return {"execution_approved": False, "actual_execution_authorized": False, "metadata_execution_approved": False, "ragflow_execution_approved": False, "metadata_applied": False,
            "ragflow_published": False, "full_b3_complete": False, "default_integration": False, "default_activation": False, "local_release_approved": False, "full_project_complete": False}


LIVE_SOURCE_WITNESSES = ("services/commerce_metric_expansion/engine.py", "services/review_retrieval.py", "services/m4_ragflow_transport.py", "services/sql_guard.py",
                         "services/commerce_metric_entry.py", "scripts/data_collection/m4_corpus_common.py", "scripts/data_collection/02_reviews.py")


def build_plan(*, repo: _P, corpus_dir: _P) -> dict:
    """r4 计划生成（零连接）：inputs 见证（冻结语料文件字节 SHA）+ 确定性 probe keys + 子计划 digest + live/candidate 源见证 + 命令/阶段/预算。"""
    meta = _load_module("m6_r4_plan_meta", _CAND_SERVICES / "m6_review_metadata_v2.py")
    corpus = _load_module("m6_r4_plan_corpus", _CAND_SERVICES / "m6_corpus_v2.py")
    E = _load_module("m6_r4_plan_exec", _CAND_SERVICES / "m6_review_execution_v2.py")
    P = _load_module("m6_r4_plan_prov", _CAND_SERVICES / "m6_review_provisioning_v2.py")
    A = _load_module("m6_r4_plan_auth", _CAND_SERVICES / "m6_authority_v2.py")
    man = _json.loads((corpus_dir / "corpus_manifest.json").read_text(encoding="utf-8"))
    batches = [_json.loads(p.read_text(encoding="utf-8")) for p in sorted((corpus_dir / "batches").glob("batch_[0-9][0-9][0-9][0-9].json"))]
    ident, index_version = meta.index_identity(corpus_version=man["corpus_version"], corpus_manifest_sha256=man["manifest_sha256"], dw_parent=man["dw_parent"], chunk_spec=corpus.CHUNK_SPEC)
    inputs = E.describe_corpus_inputs(corpus_dir, raw_source_data_version=man["raw_source_data_version"])
    probe_keys = E.select_probe_keys(batches, 3)
    anchor_rel = A.CANONICAL["anchor_rel"]
    live_w = {}
    for rel in LIVE_SOURCE_WITNESSES:
        live_w[rel] = _hl.sha256((repo / rel).read_bytes()).hexdigest()
    cand_w = {p.relative_to(repo).as_posix(): _hl.sha256(p.read_bytes()).hexdigest() for p in sorted(_CAND.rglob("*")) if p.is_file()}
    cli = "python -B -X utf8 docs/implementation/M6-B3/candidate_source_r4/ops/reviews/m6_execute_cli.py"
    common = f"--repo {repo.as_posix()} --plan <out-dir>/execution_plan.json --corpus-dir {corpus_dir.relative_to(repo).as_posix()}"
    actions = list(A.CANONICAL["actions"])
    plan = {
        "record_type": "m6_execution_plan@23", "stage": "M6-B3", "phase": "execution_implementation", "revision": REVISION, "candidate_revision": CANDIDATE_REVISION, "producer_session": SESSION, "actual_turn": ACTUAL_TURN,
        "status": "plan_only", "producer_actual_turn": ACTUAL_TURN, "code_implementation_actual_turn": ACTUAL_TURN, **_flags(),
        "operator": "docs/implementation/M6-B3/candidate_source_r4/services/m6_review_operator_v2.py (ONE path for CLI and fixture tests)",
        "new_db": meta.NEW_DB, "tables": list(meta.TABLES), "dataset_name": meta.DATASET_NAME_V2, "accounts": {"reader": meta.READER_USER, "writer": meta.WRITER_USER, "account_host": meta.ACCOUNT_HOST, "port": meta.PORT},
        "privileges": {"reader": "SELECT_PRIV on both tables", "writer": "LOAD_PRIV on both tables", "writer_readback": meta.WRITER_READBACK_POLICY, "forbidden": list(meta.GRANT_FORBIDDEN),
                       "readback_shape": {"statement": P.SHOW_GRANTS_READER, "columns": list(P.SHOW_GRANTS_COLUMNS), "shape": P.SHOW_GRANTS_SHAPE, "official_reference": P.SHOW_GRANTS_DOC,
                                         "rule": "official aggregated privilege cells (UserIdentity/Roles/GlobalPrivs/CatalogPrivs/DatabasePrivs/TablePrivs/ColPrivs/ResourcePrivs/WorkloadGroupPrivs; dict or tuple rows); exact principal, catalog=internal, planned db, two exact tables, one privilege per account; refuse other db/table/suffix/extra business grants/global/catalog/column/resource/roles/unknown; "
                                                 "implicit defaults allowed only: internal.information_schema & internal.mysql SELECT_PRIV, normal workload-group USAGE_PRIV", "implicit_db_defaults": sorted(":".join(x) for x in P.IMPLICIT_DB_DEFAULTS), "implicit_workload_defaults": sorted(":".join(x) for x in P.IMPLICIT_WORKLOAD_DEFAULTS),
                                         "server_output_verified": False}},
        "parameter_binding": meta.PARAMETER_BINDING,
        "planned_statements": meta.planned_statements(),
        "provisioning_statements": [{"id": k, **{kk: vv for kk, vv in v.items() if kk != "args"}, "args": "none" if not v["args"] else "generated secret (connector-quoted)"} for k, v in P.EXEC_STATEMENTS.items()],
        "preflight_semantics": {"absent_planned_db": "SHOW DATABASES LIKE returns no row → the planned db is absent → SHOW TABLES is NOT issued (ROOT-R6-P2); tables are queried only when the db exists", "query_failure": "a preflight query error is a controlled refusal (preflight_query_failed), never treated as absent", "profile_gate": "permit + initialize + real clock re-checked immediately before EACH profile write (ROOT-R6-P3); expiry after the reader refuses the writer with a sanitized partial outcome",
                     "grants_unknown_columns": "dict rows: any key outside the 11 official columns whose value is non-empty after NULL/empty normalisation refuses (unknown_nonempty_column:<name>; value never logged); tuple rows: arity strict (R7-F2)"},
        "execution_scope_contract": {"rule": "permit records declare execution_scope (initialize|probe|full), bound in the anchored registry tuple; probe binds scope_n_keys<=3 and scope_probe_keys_sha256; full stage requires scope full (shared RF actions never upgrade a probe-only record); enforced in the CLI before adapters, at the Operator entry and at every mutation with the real clock (ROOT-R8-PROBE-CAP)", "scopes": {"initialize": ["initialize"], "probe": ["initialize", "probe"], "full": ["full"]}, "probe_keys": list(probe_keys), "probe_keys_sha256": E.digest(list(probe_keys))},
        "release_coverage": {"rule": "release() derives index coverage by IDENTITY from complete verified full-stage index_map_loaded receipts (status loaded_unpublished|resumed_verified, count==distinct==n_rows==len(keys), keys == all planned keys, batches == all plan batches, same dataset/CV/IV/plan); probe-stage and partial receipts never count; repeated full receipts must agree (coverage_conflict otherwise); raw sums are never used (R7-F1)",
                             "receipt_identity_fields": ["dataset_id", "corpus_version", "index_version", "keys", "keys_sha256", "batches", "n_batches_plan", "stage", "probe_subset", "count", "distinct", "n_rows", "status", "source_binding"]},
        "preflight_statements": dict(P.PREFLIGHT_STATEMENTS),
        "public_policy": meta.PUBLIC_POLICY_PLAN, "initialization_phases": meta.INITIALIZATION_PHASES,
        "rf_create_wire_contract": E.RF_CREATE_WIRE_CONTRACT,           # (revision15) exact create wire contract, validated before adapters
        "parser_wire_translation": E.PARSER_WIRE_TRANSLATION,           # (revision16) component-scoped parser_config translation, validated before adapters
        "parser_readback_rule": E.PARSER_READBACK_RULE,                   # (revision18) required-leaf projection rule, validated before adapters
        "index_identity": ident, "index_version": index_version, "corpus_version": man["corpus_version"], "n_accepted": man["n_accepted"],
        "load": {"batch_size": meta.LOAD_BATCH, "n_batches": len(batches), "n_rows": man["n_accepted"], "delete_statements": [],
                 "stages": ["probe (<=3 deterministic batch-0 keys; reused)", "full (all 22 batches; batch 0 resumes over the probe rows)"],
                 "placeholders": "mysql.connector %s only", "readback": "reader per batch: exact keys / count / distinct / version / textSHA / source / parent / batch_index",
                 "resume": "pre-existing rows verified field-by-field before insert; never DELETE/replace; unverified rows never skipped", "failed_batch": "stops unpublished; receipts keep the true attempt state"},
        "inputs": inputs,
        "probe": {"n": len(probe_keys), "rule": E.PROBE_RULE, "keys": probe_keys, "batch_index": 0, "actual_ids": None, "server_behaviour_verified": False,
                  "gate": "upload → async_parse → poll → list_chunks: exactly 1 chunk per doc and sha256(content) == entry.content_sha256; any mismatch → stop (dataset left for root decision)"},
        "index_actions": meta.plan_index_actions(man, batches, index_version),
        "spot_check": {"seed": "m6-spot-check-v1", "fraction": 0.02, "minimum": 40, "n_expected": len(E.spot_check_keys([e["review_key"] for b in batches for e in b["entries"]], seed="m6-spot-check-v1")),
                       "rule": "keys sorted by sha256(seed|review_key); chunk receipt content/header/body sha == planned entry; privacy rescan residual == 0; mapping row == receipt",
                       "note": "engineering sample of the 854 post-index audits (separate later step); not human gold"},
        "commands": [
            {"stage": "initialize", "cmd": f"{cli} provision {common} --grant <permit.json> --out-dir <out-dir>", "permit_actions": ["initialize"], "connections": "admin (existing engine.default_connection_factory, internal env only)",
             "outputs": ["<out-dir>/receipts/owned_initialization/*", "<out-dir>/receipts/provisioning_attempt_failed/* (on failure)"], "then": "independent review + ROOT ADOPTION of the owned receipt"},
            {"stage": "probe", "cmd": f"{cli} load {common} --grant <permit.json> --stage probe --out-dir <out-dir>", "permit_actions": ["probe"], "connections": "writer + reader (new profiles)"},
            {"stage": "probe_index", "cmd": f"{cli} index {common} --grant <permit.json> --stage probe --out-dir <out-dir>", "permit_actions": ["probe", "create_dataset", "upload", "parse", "load_index_map"], "connections": "RF (existing bounded client) + writer + reader",
             "then": "root reviews the probe result (one-chunk/content-sha proof on the real server) before any full-batch grant"},
            {"stage": "full_load_and_index", "cmd": f"{cli} load {common} --grant <permit.json> --stage full --out-dir <out-dir> && {cli} index {common} --grant <permit.json> --stage full --out-dir <out-dir>",
             "permit_actions": ["load_text", "create_dataset", "upload", "parse", "load_index_map"], "connections": "RF + writer + reader (NO admin)"},
            {"stage": "spot_check", "cmd": f"{cli} spotcheck {common} --expected-plan-sha <plan_file_sha256> --out-dir <out-dir>", "permit_actions": [], "connections": "none (local receipts)"},
            {"stage": "post_get_release_approval", "cmd": f"{cli} release {common} --authority <authority.json> --release-dir <candidate-release-dir> --out-dir <out-dir>", "permit_actions": ["publish (release registry)"],
             "connections": "none (local files)", "then": "NO current pointer move (default_activation stays false until B5)"}],
        "stages": [{"name": n, "order": i} for i, n in enumerate(A.CANONICAL["stage_order"])],
        "actions_canonical": actions, "record_types": {"permit": A.CANONICAL["permit_record_type"], "authority": A.CANONICAL["authority_record_type"],
                                                        "execution_registry": A.CANONICAL["execution_registry_type"], "release_registry": A.CANONICAL["release_registry_type"]},
        "attempts_and_recovery": {"max_attempts_per_batch": 1, "resume": "receipt-driven; pre-existing rows/docs verified, never re-uploaded/replaced", "parse_poll_cap_s": E.POLL_CAP_S, "parse_poll_interval_s": E.POLL_INTERVAL_S,
                                  "upload_docs_per_call": E.UPLOAD_DOCS_PER_CALL, "parse_docs_per_call": E.PARSE_DOCS_PER_CALL, "failed_batch": "retained as failed_readback; no publish; earlier state never overwritten",
                                  "rollback_bounds": "only newly owned objects listed in the owned receipt (new db, two tables, two accounts, new dataset) — documentary, never planned statements"},
        "trust": {"anchor": anchor_rel, "anchor_sha256_at_plan_time": _hl.sha256((repo / anchor_rel).read_bytes()).hexdigest(),
                  "anchor_enforcement": "protected root-owned path/ownership + schema/issuer/stage/trusted_repository_root; the file SHA is NOT pinned in code (no code→anchor→registry→plan→code cycle)",
                  "registries": "execution_registry/release_registry are null now → every real call refuses registry_not_anchored before any adapter",
                  "approval": "records approved by canonical-record SHA in the anchored registry + tuple + finite expiry (real clock at every mutation)",
                  "release_binding": "release registry tuple must bind release_payload_sha256 (actual dataset/doc/chunk IDs + metadata/source binding + parent/CV/IV)",
                  "assumption": "protected root file, not a cryptographic signature; anchor evolution is root-only (archive old bytes → new scope)"},
        "live_source_witnesses": live_w, "candidate_source_witnesses": cand_w,
        "process": {"child_launch_budget": 6, "serial": True, "deadline_s_per_child": 600, "icacls": "production profile ACL only; mocked in tests (no nested OS subprocess)",
                    "flags": "-B / PYTHONDONTWRITEBYTECODE / no cache"},
        "corpus_reuse": {"corpus_dir": corpus_dir.relative_to(repo).as_posix(), "manifest_sha256": man["manifest_sha256"], "accepted_keys_sha256": man["accepted_keys_sha256"],
                         "raw_source_data_version": man["raw_source_data_version"], "n_accepted": man["n_accepted"], "n_batches": len(batches),
                         "note": "frozen accepted corpus reused byte-identically (not rebuilt, not re-sanitized); index identity unchanged vs r3 (same parser_config/naming/embedding)"},
    }
    plan["recovery_contract"] = {"entry": "recover-initialize", "execution_scope": "initialize_recovery", "action": "initialize_recovery",
                                 "grant_binding": "registry tuple binds owned_partial_adoption_path / sha256 / origin_attempt_id / snapshot_sha256; adoption loaded by exact file sha BEFORE adapters",
                                 "revalidation": "exact 2 tables, SHOW CREATE canonical sha == adoption snapshot, 0 rows, exact 2 user@host, strict SHOW GRANTS FOR verify, 4 profile locations absent",
                                 "mutations": ["ALTER USER reader IDENTIFIED BY %s", "ALTER USER writer IDENTIFIED BY %s", "exclusive profiles x2 + ACL", "public validation", "owned_initialization receipt (pending root adoption)"],
                                 "no_create_drop_grant_or_row_DML": True, "root_adoption_reference": "docs/implementation/runtime/M6-B3_owned_partial_initialize_v3_root_adoption.json (6feb27ce...)",
                                 "show_grants_form": "SHOW GRANTS FOR '<user>'@'<host>' (ALL+FOR rejected by the server)", "profile_default": "LOCALAPPDATA/CommerceAgent/<file> exactly once"}
    plan["subplan_digests"] = E.subplan_digests(plan)
    return plan


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog=f"m6_reviews_cli (M6-B3 candidate r{REVISION})")
    ap.add_argument("cmd", choices=["build-corpus", "plan", "apply", "index", "read"])
    ap.add_argument("--repo", default=None, help="live repo root (read-only inputs); default = derived from this module's location (redirection refused)")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--corpus-dir", default=None)
    ap.add_argument("--release-dir", default=None); ap.add_argument("--kind", default=None, choices=["corpus", "index"]); ap.add_argument("--version", default=None)
    ap.add_argument("--authority", default=None, help="authority record JSON (trusted only as an anchored release-registry record; label 'root' is not trust)")
    ap.add_argument("--grant", default=None, help="ignored (delegated to m6_execute_cli)")
    a = ap.parse_args(argv)
    repo = _P(a.repo).resolve(strict=True) if a.repo else _derived_repo()
    if repo != _derived_repo():
        print(_json.dumps({"cli": "REFUSED", "code": "repo_redirection_refused", "detail": "--repo must equal the derived repository root"}, ensure_ascii=False)); return 2
    try:
        out_dir = _guard_path(_P(a.out_dir), "out_dir")
    except SystemExit as e:
        print(e.code if isinstance(e.code, str) else e); return 2
    base = {"record_type": f"M6-B3 candidate CLI r{REVISION}", "phase": "execution_implementation", "producer_session": SESSION, "actual_turn": ACTUAL_TURN, "revision": REVISION, "cmd": a.cmd, **_flags()}
    if a.cmd == "build-corpus":
        print(_json.dumps({**base, "status": "REFUSED", "code": "corpus_frozen_reuse_existing", "detail": "the accepted corpus (42687/22 batches) is frozen and reused byte-identically; r4 does not rebuild it",
                           "frozen_corpus_dir": "docs/implementation/M6-B3/preparation/corpus", "connections_opened": 0}, ensure_ascii=False)); return 2
    if a.cmd == "plan":
        if not a.corpus_dir:
            print(_json.dumps({**base, "status": "REFUSED", "code": "corpus_dir_required"}, ensure_ascii=False)); return 2
        cd = _P(a.corpus_dir).resolve(strict=True)                                          # read-only frozen corpus input (never a write target; verified by describe_corpus_inputs)
        out_dir.mkdir(parents=True, exist_ok=True)
        plan = build_plan(repo=repo, corpus_dir=cd)
        _out(out_dir, plan, "execution_plan.json")
        plan_sha = _hl.sha256((out_dir / "execution_plan.json").read_bytes()).hexdigest()        # 精确文件字节 SHA（无自引用：写旁边的 receipt）
        _out(out_dir, {"record_type": "m6_execution_plan_receipt@23", "plan_file": "execution_plan.json", "execution_plan_sha256": plan_sha,
                       "meaning": "exact file-byte SHA (what a future permit/authority must bind); subplan digests inside the plan are independently recomputed on load",
                       "subplan_digests": plan["subplan_digests"], "index_version": plan["index_version"], "corpus_version": plan["corpus_version"], "producer_session": SESSION, "actual_turn": ACTUAL_TURN}, "execution_plan_receipt.json")
        (out_dir / "planned_statements.sql").write_text("-- M6-B3 r4 planned statements (NOT executed in this phase; admin under a future exact initialize permit)\n"
                                                        "-- parameter binding: mysql.connector %s (the connector quotes string parameters; never write '%s')\n"
                                                        + "\n\n".join(f"-- [{st['id']}] {st['kind']} ({st['actor']})\n{st['sql']}" for st in plan["planned_statements"]) + "\n", encoding="utf-8")
        print(_json.dumps({**base, "status": "plan_only", "execution_plan_sha256": plan_sha, "index_version": plan["index_version"], "n_accepted": plan["n_accepted"], "probe_keys": plan["probe"]["keys"],
                           "n_inputs": len(plan["inputs"]["batches"]), "n_candidate_witnesses": len(plan["candidate_source_witnesses"]), "connections_opened": 0}, ensure_ascii=False)); return 0
    if a.cmd in ("apply", "index"):
        print(_json.dumps({**base, "status": "REFUSED", "code": "delegate_to_execute_cli", "detail": "real execution lives ONLY in m6_execute_cli → m6_review_operator_v2 under an anchored permit; zero admin/RF calls here",
                           "connections_opened": 0}, ensure_ascii=False)); return 2
    if a.cmd == "read":
        if not (a.release_dir and a.kind and a.version and a.authority):
            print(_json.dumps({**base, "status": "REFUSED", "code": "pin_or_authority_required", "detail": "--release-dir --kind --version --authority", "connections_opened": 0}, ensure_ascii=False)); return 2
        rel = _load_module("m6_r4_read_m4_release", _CAND_SERVICES / "m4_release.py")
        A = _load_module("m6_r4_read_auth", _CAND_SERVICES / "m6_authority_v2.py")
        P = _load_module("m6_r4_read_prov", _CAND_SERVICES / "m6_review_provisioning_v2.py")
        rd = _guard_path(_P(a.release_dir), "release_dir")
        try:
            anchor = P.load_root_anchor(str(repo))
            authority = _json.loads(_P(a.authority).read_text(encoding="utf-8"))
            v = rel.read_version_with_authority(rd, authority, kind=a.kind, version=a.version, trust=A.RegistryTrustView(anchor))   # registries=null → registry_not_anchored
        except (rel.ReleaseRefused, A.TrustRefused, P.ProvisioningRefused, ValueError, OSError) as e:
            print(_json.dumps({**base, "status": "REFUSED", "code": getattr(e, "code", "authority_malformed"), "detail": getattr(e, "detail", type(e).__name__), "connections_opened": 0}, ensure_ascii=False)); return 2
        print(_json.dumps({**base, "status": "read_version_ok", "kind": a.kind, "version": a.version, "manifest_sha256": v["pointer"]["manifest_sha256"], "auth_sha256": v["pointer"]["auth_sha256"],
                           "connections_opened": 0}, ensure_ascii=False)); return 0
    return 2


if __name__ == "__main__":
    _sys.exit(main())
