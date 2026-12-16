# -*- coding: utf-8 -*-
"""M6-B3 candidate: ops/reviews/m6_reviews_cli.py — unified candidate entry (isolated; own process; explicit parameters).

所有权：M6-B3 候选源；live app 不导入；不改 live 模块/sys.path（本文件不向 sys.path 插入任何 live 目录；
live 只读原件按文件路径 importlib 装载，repo 由 --repo 显式给出）。

子命令（全部默认 dry-run；任何连接/写入都需精确 root grant；A12）：
  build-corpus   离线全量接受语料（DS02 + 只读 DW514 关联 + 既有守卫；零 admin/零写库）→ <out-dir>/corpus/*
  plan           只生成 execution_plan（metadata DDL/GRANT 文本、load 计划、index 动作计划、legacy 前后见证）；零连接
  apply          **拒绝**（本阶段 metadata_execution_approved=false）：无 grant → grant_required；有 grant 但非执行阶段 → phase_refused
  index          **拒绝**（本阶段 ragflow_execution_approved=false）：同上
  read           按 pin 读候选版本目录（candidate m4_release (m6 section)）并核 authority；零 DB（真库新表不存在）
任何 legacy 目标（commerce_dw.m4_review_*、m4_review_corpus_v1、live release 树、output/unified）出现在参数中 → 拒绝。
"""
from __future__ import annotations

import argparse
import importlib.util as _ilu
import json as _json
import sys as _sys
from pathlib import Path as _P

_CAND = _P(__file__).resolve().parents[2]
_CAND_SERVICES = _CAND / "services"
SESSION = "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6"
LEGACY_PARTS = ("knowledge/generated/m4/release", "knowledge/generated/commerce_kb_514/release", "output", "unified", "m4_review_corpus_v1")


def _load_module(name: str, path: _P):
    spec = _ilu.spec_from_file_location(name, str(path))
    mod = _ilu.module_from_spec(spec)
    _sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _guard_path(p: _P, what: str) -> _P:
    """路径守卫（A6）：按**规范化字符串**子串匹配（嵌套路径如 .../knowledge/generated/m4/release/x 也拒绝），不按单段精确匹配。"""
    rp = _P(p).resolve(strict=False)
    norm = str(rp).replace("\\", "/").lower()
    for bad in ("knowledge/generated/m4/release", "knowledge/generated/commerce_kb_514", "/output/", "/output", "/unified/", "/unified", "m4_review_corpus_v1", "m6-b1", "m6-b2", "data/processed"):
        if bad in norm:
            raise SystemExit(_json.dumps({"cli": "REFUSED", "code": "PATH_FORBIDDEN", "what": what, "matched": bad}, ensure_ascii=False))
    return rp


def _out(repo: str, out_dir: str, obj: dict, name: str) -> None:
    d = _guard_path(_P(out_dir), "out_dir")
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(_json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(prog="m6_reviews_cli (M6-B3 candidate)")
    ap.add_argument("cmd", choices=["build-corpus", "plan", "apply", "index", "read"])
    ap.add_argument("--repo", required=True, help="live repo root (read-only inputs)")
    ap.add_argument("--out-dir", required=True, help="candidate output dir (never live/frozen trees)")
    ap.add_argument("--corpus-dir", default=None)
    ap.add_argument("--release-dir", default=None, help="candidate version directory root (never the live release tree)")
    ap.add_argument("--grant", default=None, help="exact root grant JSON; absent → dry-run/refuse")
    ap.add_argument("--kind", default=None, choices=["corpus", "index"]); ap.add_argument("--version", default=None)
    ap.add_argument("--authority", default=None, help="authority record JSON (only trusted if its record sha is in the anchored root policy; label 'root' is not trust)")
    a = ap.parse_args()
    repo = _P(a.repo).resolve(strict=True)
    out_dir = _guard_path(_P(a.out_dir), "out_dir")
    base = {"record_type": "M6-B3 candidate CLI", "phase": "preparation", "producer_session": SESSION, "actual_turn": 6, "revision": 2, "cmd": a.cmd,
            "execution_approved": False, "metadata_execution_approved": False, "ragflow_execution_approved": False}
    if a.cmd == "build-corpus":
        corpus = _load_module("m6_corpus_v2", _CAND_SERVICES / "m6_corpus_v2.py")
        ME = _load_module("m6_live_commerce_metric_entry", repo / "services/commerce_metric_entry.py")
        SG = _load_module("m6_live_sql_guard", repo / "services/sql_guard.py")
        R20 = _load_module("m6_live_registry20", repo / "services/commerce_metric_expansion/registry20.py")
        res = corpus.build_corpus(repo, out_dir, connection_factory=ME.readonly_factory(), guard=SG.validate_sql,
                                  dw_parent=R20.ROOT_ADOPTED["parent_514"])
        summary = {**base, "status": "built_full_corpus", **{k: v for k, v in res["artifacts"].items() if k != "out_dir"}, "stats": res["stats"],
                   "sanitized_version": res["sanitized_version"], "dw_rows_seen": res["dw_rows_seen"], "acceptance_rule": corpus.ACCEPTANCE_RULE,
                   "raw_text_persisted": False, "admin_connections": 0, "db_writes": 0, "rf_calls": 0}
        _out(repo, out_dir, summary, "m6_corpus_build_summary.json")
        print(_json.dumps({k: v for k, v in summary.items() if k != "stats"}, ensure_ascii=False)); return 0
    if a.cmd == "plan":
        meta = _load_module("m6_review_metadata_v2", _CAND_SERVICES / "m6_review_metadata_v2.py")
        cd = _guard_path(_P(a.corpus_dir or ""), "corpus_dir")
        man = _json.loads((cd / "corpus_manifest.json").read_text(encoding="utf-8"))
        batches = [_json.loads(p.read_text(encoding="utf-8")) for p in sorted((cd / "batches").glob("batch_[0-9][0-9][0-9][0-9].json"))]
        corpus = _load_module("m6_corpus_v2", _CAND_SERVICES / "m6_corpus_v2.py")
        auth_mod = _load_module("m6_candidate_m6_authority_v2", _CAND_SERVICES / "m6_authority_v2.py")
        ident, index_version = meta.index_identity(corpus_version=man["corpus_version"], corpus_manifest_sha256=man["manifest_sha256"], dw_parent=man["dw_parent"], chunk_spec=corpus.CHUNK_SPEC)
        actions = meta.plan_index_actions(man, batches, index_version)
        plan = {**base, "status": "plan_only", "execution_approved": False, "new_db": meta.NEW_DB, "tables": list(meta.TABLES), "accounts": {"reader": meta.READER_USER, "writer": meta.WRITER_USER},
                "planned_statements": meta.planned_statements(), "public_policy": meta.PUBLIC_POLICY_PLAN, "dataset_name": meta.DATASET_NAME_V2,
                "privileges": {"reader": "SELECT_PRIV on both tables", "writer": "LOAD_PRIV on both tables", "writer_readback": meta.WRITER_READBACK_POLICY, "forbidden": list(meta.GRANT_FORBIDDEN), "readback": [meta.SHOW_GRANTS_READER, meta.SHOW_GRANTS_WRITER]},
                "initialization_phases": meta.INITIALIZATION_PHASES,
                "trust_policy": {"path": auth_mod.TRUST_POLICY_REL, "sha256": auth_mod.TRUST_POLICY_SHA256, "approvals": "empty — nothing approved; production CLI verifies authority/grant record sha against this file"},
                "index_identity": ident, "index_version": index_version, "load": {"batch_size": meta.LOAD_BATCH, "n_batches": len(batches), "n_rows": man["n_accepted"], "delete_statements": []},
                "index_actions": actions, "corpus_version": man["corpus_version"], "n_accepted": man["n_accepted"], "connections_opened": 0,
                "corpus_reuse": {"manifest_sha256": man["manifest_sha256"], "accepted_keys_sha256": man["accepted_keys_sha256"], "note": "r1 corpus/batches reused byte-identically (independently verified); new prospective index hash due to parser_config/naming in identity"}}
        _out(repo, out_dir, plan, "execution_plan.json")
        # RC8/NB-2：execution_plan_sha256 = 计划**文件字节** SHA（无自引用：sha 不写进计划文件，写在旁边的 receipt）
        import hashlib as _hl
        plan_sha = _hl.sha256((out_dir / "execution_plan.json").read_bytes()).hexdigest()
        _out(repo, out_dir, {"record_type": "m6_execution_plan_receipt", "execution_plan_path": "execution_plan.json", "execution_plan_sha256": plan_sha, "meaning": "exact file sha256 of execution_plan.json (no self-reference)"},
             "execution_plan_receipt.json")
        (out_dir / "planned_statements.sql").write_text("-- M6-B3 planned statements (NOT executed in this phase; root/admin under a later separate grant)\n"
                                                       + "\n\n".join(f"-- [{st['id']}] {st['kind']} ({st['actor']})\n{st['sql']}" for st in plan["planned_statements"]) + "\n", encoding="utf-8")
        print(_json.dumps({k: plan[k] for k in ("status", "new_db", "dataset_name", "index_version", "n_accepted", "connections_opened")}, ensure_ascii=False)); return 0
    if a.cmd in ("apply", "index"):
        # A12/RC3: no grant → refuse; with a grant record: shape → TRUST (anchored production policy, empty → grant_not_trusted) → phase gate. Zero connection throughout.
        grant = None
        if a.grant:
            meta = _load_module("m6_review_metadata_v2", _CAND_SERVICES / "m6_review_metadata_v2.py")
            auth_mod = _load_module("m6_candidate_m6_authority_v2", _CAND_SERVICES / "m6_authority_v2.py")
            try:
                grant = meta.Grant.load(a.grant)
                trust = auth_mod.production_trust(_P(a.repo).resolve(strict=True))
                grant.require(plan_sha256=grant.data.get("execution_plan_sha256"), corpus_version=grant.data.get("corpus_version"), index_version=grant.data.get("index_version"),
                              action="load_text" if a.cmd == "apply" else "create_dataset", trust=trust)     # self-consistent root-labelled record → grant_not_trusted here
            except (meta.MetadataRefused, auth_mod.TrustRefused) as e:
                print(_json.dumps({**base, "status": "REFUSED", "code": getattr(e, "code", "grant_invalid"), "detail": getattr(e, "detail", ""), "connections_opened": 0}, ensure_ascii=False)); return 2
        code = "grant_required" if grant is None else "phase_refused"
        print(_json.dumps({**base, "status": "REFUSED", "code": code, "detail": "metadata_execution_approved=false / ragflow_execution_approved=false in preparation; zero admin/RF calls", "connections_opened": 0}, ensure_ascii=False)); return 2
    if a.cmd == "read":
        # RC3/B-3：生产 CLI 读取**必须**校验受信任 authority：--authority 记录 + 生产信任根（锚定策略，批准列表当前为空 → 一律拒绝）。
        # CLI 永不构造 FixtureTrust；caller 不能替换策略路径/hash（production_trust 常量固定）。
        if not (a.release_dir and a.kind and a.version and a.authority):
            print(_json.dumps({**base, "status": "REFUSED", "code": "pin_or_authority_required", "detail": "--release-dir --kind --version --authority (trusted authority record required for production read)", "connections_opened": 0}, ensure_ascii=False)); return 2
        rel = _load_module("m6_candidate_m4_release", _CAND_SERVICES / "m4_release.py")   # version-specific API lives in the candidate m4_release.py (scope file)
        auth_mod = _load_module("m6_candidate_m6_authority_v2", _CAND_SERVICES / "m6_authority_v2.py")
        rd = _guard_path(_P(a.release_dir), "release_dir")
        try:
            ap_ = _P(a.authority)
            if not ap_.is_file():
                raise auth_mod.TrustRefused("authority_missing", ap_.name)
            authority = _json.loads(ap_.read_text(encoding="utf-8"))
            trust = auth_mod.production_trust(_P(a.repo).resolve(strict=True))        # pinned policy; empty approvals → approve nothing
            v = rel.read_version_with_authority(rd, authority, kind=a.kind, version=a.version, trust=trust)
        except (rel.ReleaseRefused, auth_mod.TrustRefused, ValueError) as e:
            print(_json.dumps({**base, "status": "REFUSED", "code": getattr(e, "code", "authority_malformed"), "detail": getattr(e, "detail", type(e).__name__), "connections_opened": 0}, ensure_ascii=False)); return 2
        print(_json.dumps({**base, "status": "read_version_ok", "kind": a.kind, "version": a.version, "manifest_sha256": v["pointer"]["manifest_sha256"], "auth_sha256": v["pointer"]["auth_sha256"], "connections_opened": 0}, ensure_ascii=False)); return 0
    return 2


if __name__ == "__main__":
    _sys.exit(main())
