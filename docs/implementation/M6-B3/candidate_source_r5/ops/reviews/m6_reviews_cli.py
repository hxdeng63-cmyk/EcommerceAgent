# -*- coding: utf-8 -*-
"""M6-B3 candidate r5: ops/reviews/m6_reviews_cli.py — candidate preparation entry (plan generation / offline corpus / pinned read). ISOLATED; own process.

所有权：M6-B3 候选源 r5（revision32 artifact / source32 code31；producer session-c9452ba9-cea7-4bde-b422-0825d7a10ac4 / actual_turn 9 / code producer actual 9；候选布局 5 未搬家）。live app 不导入；不改 live 模块/sys.path
（本文件不向 sys.path 插入任何目录；live 只读原件按文件路径 importlib 装载，repo 由 --repo 显式给出或由模块位置推导）。
provenance（source32）：新 r29 计划绑定当前全部 31 个 r5 文件字节（7 owned 演进：README 来源标签 / 两个 CLI 元数据 / 两个测试文件版本绑定 / OP 与 EXEC 的两处候选安全修复
（W-PROOF-01：发布前可信全量物理读回，自报 proof 回执不再可信；W-PARSE-02：解析请求 intent/unknown 与确认回执区分，RUNNING 不重提）；24 copy 字节不变，含 AUTH = source31 原字节）；
CV/IV/index_identity/accepted 42687/22 batches（2000 上限，末批 687）/同一 RF dataset id 与 r21–r28 完全相同；冻结的 "windows" 节（source30，R2 第 5 页：按全部键的有序唯一并集切窗，每窗 ≤2000、末窗 687、22 窗；
每窗 window_id/offset/n_keys/首末键/keys_sha256/累计摘要；尝试上限 / 重解析预算 / 整窗时限上限）本字节不改——窗口执行与只读全量证明见 m6_execute_cli。source30 未获技术通过（175 测试 2 fail 1 error）；source31 修夹具与绑定后仍余 1 失败（旧回执身份断言）；source32 修该残余并修两处候选缺陷（root 静态发现 W-PROOF-01 / W-PARSE-02）。
四身份分列 = private creation r9（仅工厂内部，不读）/ RF physical r14 / three-doc origin r21（13 条原回执字节不改）/ NEW current r29。

子命令：
  build-corpus   离线全量接受语料（DS02 + 只读 DW514 关联 + 既有守卫；零 admin/零写库）→ <out-dir>/corpus/*   （r5：语料已冻结接受，**不重建**；保留入口）
  plan           只生成 r5 execution_plan（精确计划：inputs/probe/windows/子计划 digest/live 见证/命令/阶段/预算）+ receipt（文件 SHA，无自引用）+ planned_statements.sql；零连接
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
SESSION = "session-c9452ba9-cea7-4bde-b422-0825d7a10ac4"   # (source32 / revision32) the same native Pro author session, actual turn 9 (code producer actual 9); the r29 plan is bound to this producer; the r21-r28 author sessions are closed history
ACTUAL_TURN = 9
REVISION = 32                                  # source revision 32 (two candidate safety repairs in OP: release-time full physical readback + parse intent/unknown distinction; one residual fixture repair; plan binding r29); logical artifact 32, actor/test/native turn 9
CANDIDATE_REVISION = 5                         # candidate layout 5 (candidate_source_r5; 31 files = 7 owned + 24 copied byte-identical under source32)
SOURCE_REVISION = 32
CODE_PRODUCER_ACTUAL_TURN = 9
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
    return _CAND.parents[3]          # candidate_source_r5 → M6-B3 → implementation → docs → repo


def _out(out_dir: _P, obj: dict, name: str) -> None:
    (out_dir / name).write_text(_json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def _flags() -> dict:
    return {"execution_approved": False, "actual_execution_authorized": False, "metadata_execution_approved": False, "ragflow_execution_approved": False, "metadata_applied": False,
            "ragflow_published": False, "full_b3_complete": False, "default_integration": False, "default_activation": False, "local_release_approved": False, "full_project_complete": False}


LIVE_SOURCE_WITNESSES = ("services/commerce_metric_expansion/engine.py", "services/review_retrieval.py", "services/m4_ragflow_transport.py", "services/sql_guard.py",
                         "services/commerce_metric_entry.py", "scripts/data_collection/m4_corpus_common.py", "scripts/data_collection/02_reviews.py")


def build_plan(*, repo: _P, corpus_dir: _P) -> dict:
    """r5 计划生成（零连接；source25/revision25；候选见证 = candidate_source_r5 全部 31 文件字节 SHA）：inputs 见证（冻结语料文件字节 SHA）+ 确定性 probe keys + 子计划 digest + live/candidate 源见证 + 命令/阶段/预算。
    index_version 由同一语料身份算法导出（与 r21/r4 相同 CVIV；绝不改数据身份算法）。"""
    meta = _load_module("m6_r5_plan_meta", _CAND_SERVICES / "m6_review_metadata_v2.py")
    corpus = _load_module("m6_r5_plan_corpus", _CAND_SERVICES / "m6_corpus_v2.py")
    E = _load_module("m6_r5_plan_exec", _CAND_SERVICES / "m6_review_execution_v2.py")
    P = _load_module("m6_r5_plan_prov", _CAND_SERVICES / "m6_review_provisioning_v2.py")
    A = _load_module("m6_r5_plan_auth", _CAND_SERVICES / "m6_authority_v2.py")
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
    cli = "python -B -X utf8 docs/implementation/M6-B3/candidate_source_r5/ops/reviews/m6_execute_cli.py"
    common = f"--repo {repo.as_posix()} --plan <out-dir>/execution_plan.json --corpus-dir {corpus_dir.relative_to(repo).as_posix()}"
    actions = list(A.CANONICAL["actions"])
    windows = E.build_windows(batches)           # (source30) frozen window plan over the ordered unique union of all keys: 22 windows (21 x 2000 + 687); never re-derived by the operator
    plan = {
        "record_type": "m6_execution_plan@32", "stage": "M6-B3", "phase": "execution_implementation", "revision": REVISION, "source_revision": SOURCE_REVISION, "candidate_revision": CANDIDATE_REVISION,
        "producer_session": SESSION, "actual_turn": ACTUAL_TURN,
        "status": "plan_only", "producer_actual_turn": ACTUAL_TURN, "code_implementation_actual_turn": ACTUAL_TURN, "code_producer_actual_turn": CODE_PRODUCER_ACTUAL_TURN, **_flags(),
        "operator": "docs/implementation/M6-B3/candidate_source_r5/services/m6_review_operator_v2.py (ONE path for CLI and fixture tests)",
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
        "execution_scope_contract": {"rule": "permit records declare execution_scope (initialize|probe|full|window|initialize_recovery), bound in the anchored registry tuple; probe binds scope_n_keys<=3 and scope_probe_keys_sha256; full stage requires scope full (shared RF actions never upgrade a probe-only record); window binds the nine scope_window_* keys to ONE frozen plan slice (source30) and admits only the window stage; enforced in the CLI before adapters, at the Operator entry and at every mutation with the real clock (ROOT-R8-PROBE-CAP)",
                                     "scopes": {"initialize": ["initialize"], "probe": ["initialize", "probe"], "full": ["full"], "window": ["window"], "initialize_recovery": ["initialize_recovery"]}, "probe_keys": list(probe_keys), "probe_keys_sha256": E.digest(list(probe_keys))},
        "windows": windows,
        "window_execution_contract": {
            "rule": "(source30, R2 第 5–7 页) windows are frozen by this plan over the ordered unique union of all batch keys (<= window_keys_max each, last window 687; 22 windows); each window runs as ONE slice bound in the permit by scope_window_id / offset / n_keys / keys_sha256 (shrinking a window is allowed, leaving it never), attempt / max_attempts / reparse_budget / deadline_s (<= the plan caps) and predecessor id; the permit cannot be trimmed by the caller to another key list",
            "control_before_any_adapter": "Operator._index_window: slice == permit binding, predecessor windows complete (cumulative proven set == each window key set), later windows not started, no other in-flight attempt, attempt == 1 + opened attempts of this slice; the CLI resolves the same slice (EXEC.window_slice) and gates the window scope before adapters",
            "per_window": "dataset precheck (same as probe/full) -> read-only reconciliation of upload receipts / document enumeration -> quarantined unreceipted documents (adopted only with a planned display name AND a proven content digest; never claimed by name, never re-uploaded, never deleted) -> upload (returned objects associated by display-name set equality, never by response order) -> parse (CANCEL never re-submitted; a CONFIRMED FAIL may be re-parsed only within the permit's reparse budget) -> poll within the whole-window deadline (FAIL/CANCEL never a success even with progress >= 1; parse_requested is never a success) -> slice subset + cumulative counts -> index map in sub-batches <= 2000 (per-key readback, no IN-less total) -> window_progress receipt (completed | failed | unknown | deadline_exceeded | rate_limited_429 | parse_timeout)",
            "never": "a window never writes a full-stage receipt, never marks a partial original batch load_batch complete, never extends its deadline, never resumes writes after the deadline (read-only reconciliation only)",
            "final_proof": "prove-full (read-only) after every window completed: all 42687 keys re-read per sub-batch + an IN-less exact COUNT/DISTINCT total == n_rows -> ONE full_index_proof receipt (proved_unpublished); release of a window plan requires exactly that proof bound to this plan file / CV / IV / dataset and still-complete window coverage; readiness is never replaced by spot_check",
            "legacy": "old @1/@2/@3 records, probe/full permits and real origin receipts keep their semantics; a probe/full record never carries window keys and cannot run the window stage; a window record cannot run probe/full/initialize"},
        "release_coverage": {"rule": "release() derives index coverage by IDENTITY from complete verified full-stage index_map_loaded receipts (status loaded_unpublished|resumed_verified, count==distinct==n_rows==len(keys), keys == all planned keys, batches == all plan batches, same dataset/CV/IV/plan); probe-stage and partial receipts never count; repeated full receipts must agree (coverage_conflict otherwise); raw sums are never used (R7-F1). Window plans (plan.windows present) instead require the full_index_proof receipt of prove_full bound to this plan/dataset with still-complete window coverage; window receipts never count and no full-stage receipt may stand beside them (source30)",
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
        "index_map": {"rule": "(source25) the whole index map is applied in bounded sub-batches: every pre-read / COUNT-DISTINCT / per-key readback IN list and every INSERT carries at most subbatch_max keys/rows; the real clock/grant guard runs immediately before EACH INSERT sub-batch; a failure records the completed/failed/mutated sub-batch positions (never delete/overwrite/claim full success); the operator still writes ONE index_map_loaded per stage after the whole map applied — the release rule rejecting partial/truncated full receipts is unchanged",
                      "subbatch_max": E.INDEX_MAP_SUBBATCH_MAX, "n_subbatches_full": -(-man["n_accepted"] // E.INDEX_MAP_SUBBATCH_MAX),
                      "exact_total": "the full stage additionally requires one global COUNT(*)/COUNT(DISTINCT review_key) (2 version parameters, no IN list) == n_rows"},
        "typed_owned_resume": {"rule": "(source25) the tuple-bound registry pair owned_partial_probe_adoption_path/sha256 dispatches typed m6-owned-partial-probe@1 (legacy text) / @2 (owned-empty RF) / @3 (completed three-review probe: 3 docs + 3 chunks + map 3 on the SAME owned dataset, 13 origin receipts by RAW sha, root F6 facts + independent review + root disposition chain); every other type refuses and no variant falls back to another; the ROOT @3 record is signed only after this code freeze",
                               "variant": "owned_three_v3", "origin_receipt_allowlist": "raw (name, path, file_sha256) x 13 accepted by the operator only inside the authenticated @3 context (or via the CURRENT dataset_resumed_verified receipt's embedded allowlist)"},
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
            {"stage": "window_index", "cmd": f"{cli} index {common} --grant <permit_window_wNNN.json> --stage window --window-id wNNN [--window-offset N --window-n-keys N] --out-dir <out-dir>",
             "permit_actions": ["create_dataset", "upload", "parse", "load_index_map"], "execution_scope": "window", "connections": "RF + writer + reader (NO admin)",
             "one_permit_per_slice": "scope_window_id / offset / n_keys / keys_sha256 must equal the frozen slice; scope_window_attempt == 1 + opened attempts; scope_window_predecessor_id == the previous window id ('' for w000); deadline / reparse budget <= the plan caps; the next window never starts before the previous one completed",
             "then": "window_progress receipt completed (cumulative proven set == window key set) before the next window's permit is signed"},
            {"stage": "prove_full", "cmd": f"{cli} prove-full {common} --grant <permit.json> --out-dir <out-dir>", "permit_actions": ["load_index_map"], "connections": "reader only (read-only re-read; one full_index_proof receipt)",
             "then": "every window completed -> all 42687 keys re-read per sub-batch + IN-less exact total == n_rows -> proved_unpublished; only then a release authority is requested"},
            {"stage": "spot_check", "cmd": f"{cli} spotcheck {common} --expected-plan-sha <plan_file_sha256> --out-dir <out-dir>", "permit_actions": [], "connections": "none (local receipts)"},
            {"stage": "post_get_release_approval", "cmd": f"{cli} release {common} --authority <authority.json> --release-dir <candidate-release-dir> --out-dir <out-dir>", "permit_actions": ["publish (release registry)"],
             "connections": "none (local files)", "then": "NO current pointer move (default_activation stays false until B5)"}],
        "stages": [{"name": n, "order": i} for i, n in enumerate(A.CANONICAL["stage_order"])],
        "actions_canonical": actions, "record_types": {"permit": A.CANONICAL["permit_record_type"], "authority": A.CANONICAL["authority_record_type"],
                                                        "execution_registry": A.CANONICAL["execution_registry_type"], "release_registry": A.CANONICAL["release_registry_type"]},
        "attempts_and_recovery": {"max_attempts_per_batch": 1, "resume": "receipt-driven; pre-existing rows/docs verified, never re-uploaded/replaced", "parse_poll_cap_s": E.POLL_CAP_S, "parse_poll_interval_s": E.POLL_INTERVAL_S,
                                  "upload_docs_per_call": E.UPLOAD_DOCS_PER_CALL, "parse_docs_per_call": E.PARSE_DOCS_PER_CALL, "failed_batch": "retained as failed_readback; no publish; earlier state never overwritten",
                                  "window_max_attempts_per_slice": windows["max_attempts_per_window"], "window_reparse_budget_max": windows["reparse_budget_max"], "window_deadline_s_max": windows["window_deadline_s_max"],
                                  "window_recovery": "a window attempt that never closed is recorded unknown and reconciled read-only by the next attempt; only a confirmed recoverable parse FAIL is re-parsed (bounded); an unreceipted remote document is quarantined until ownership is proven by content digest; 429 / deadline / permit expiry are recorded separately and never claimed as progress",
                                  "rollback_bounds": "only newly owned objects listed in the owned receipt (new db, two tables, two accounts, new dataset) — documentary, never planned statements"},
        "trust": {"anchor": anchor_rel, "anchor_sha256_at_plan_time": _hl.sha256((repo / anchor_rel).read_bytes()).hexdigest(),
                  "anchor_enforcement": "protected root-owned path/ownership + schema/issuer/stage/trusted_repository_root; the file SHA is NOT pinned in code (no code→anchor→registry→plan→code cycle)",
                  "registries": "execution_registry/release_registry are null now → every real call refuses registry_not_anchored before any adapter",
                  "approval": "records approved by canonical-record SHA in the anchored registry + tuple + finite expiry (real clock at every mutation)",
                  "release_binding": "release registry tuple must bind release_payload_sha256 (actual dataset/doc/chunk IDs + metadata/source binding + parent/CV/IV)",
                  "assumption": "protected root file, not a cryptographic signature; anchor evolution is root-only (archive old bytes → new scope)"},
        "live_source_witnesses": live_w, "candidate_source_witnesses": cand_w,
        "process": {"child_launch_budget": 3, "serial": True, "deadline_s_per_child": 600, "icacls": "production profile ACL only; mocked in tests (no nested OS subprocess)",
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
        print(_json.dumps({**base, "status": "REFUSED", "code": "corpus_frozen_reuse_existing", "detail": "the accepted corpus (42687/22 batches) is frozen and reused byte-identically; r5 does not rebuild it",
                           "frozen_corpus_dir": "docs/implementation/M6-B3/preparation/corpus", "connections_opened": 0}, ensure_ascii=False)); return 2
    if a.cmd == "plan":
        if not a.corpus_dir:
            print(_json.dumps({**base, "status": "REFUSED", "code": "corpus_dir_required"}, ensure_ascii=False)); return 2
        cd = _P(a.corpus_dir).resolve(strict=True)                                          # read-only frozen corpus input (never a write target; verified by describe_corpus_inputs)
        out_dir.mkdir(parents=True, exist_ok=True)
        plan = build_plan(repo=repo, corpus_dir=cd)
        _out(out_dir, plan, "execution_plan.json")
        plan_sha = _hl.sha256((out_dir / "execution_plan.json").read_bytes()).hexdigest()        # 精确文件字节 SHA（无自引用：写旁边的 receipt）
        _out(out_dir, {"record_type": "m6_execution_plan_receipt@32", "plan_file": "execution_plan.json", "execution_plan_sha256": plan_sha,
                       "meaning": "exact file-byte SHA (what a future permit/authority must bind); subplan digests inside the plan are independently recomputed on load",
                       "subplan_digests": plan["subplan_digests"], "index_version": plan["index_version"], "corpus_version": plan["corpus_version"], "producer_session": SESSION, "actual_turn": ACTUAL_TURN,
                       "code_producer_actual_turn": CODE_PRODUCER_ACTUAL_TURN, "source_revision": SOURCE_REVISION, "candidate_revision": CANDIDATE_REVISION,
                       "n_candidate_witnesses": len(plan["candidate_source_witnesses"])}, "execution_plan_receipt.json")
        (out_dir / "planned_statements.sql").write_text("-- M6-B3 r5 planned statements (NOT executed in this phase; admin under a future exact initialize permit)\n"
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
        rel = _load_module("m6_r5_read_m4_release", _CAND_SERVICES / "m4_release.py")
        A = _load_module("m6_r5_read_auth", _CAND_SERVICES / "m6_authority_v2.py")
        P = _load_module("m6_r5_read_prov", _CAND_SERVICES / "m6_review_provisioning_v2.py")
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
