# -*- coding: utf-8 -*-
"""M6-B3 candidate r4: ops/reviews/m6_execute_cli.py — production execution CLI (in-process main; production trust = protected root anchor).

所有权：M6-B3 候选源 r4（revision4；producer session-97d04c99-5270-4a8a-b1b7-a1de45995953 / actual_turn 2）。live app 不导入；
本阶段 root anchor 的 registries 为 null → 一切变更命令在**任何适配器构造之前**受控拒绝（registry_not_anchored，零连接）。

r4 修复（root 静态缺口）：有效锚定 permit + 计划绑定 + 输入见证 + 动作允许之后，CLI **真实分派**到共享 operator
（services/m6_review_operator_v2.Operator；生产适配器懒构造：admin = 既有 engine.default_connection_factory 内部；writer/reader = 新 profile；
rf = 既有 review_retrieval._rf_client）。不再有"无条件 actual_execution_not_authorized"，不再有只 load 的 run_fixture——
fixture 测试把 fake 适配器注入**同一个** Operator 类。独立 PASS 与 root 激活精确 registry 之间**无需任何代码改动**。

子命令：
  plan        读顶层 execution_plan.json，独立重算子计划 digest，写出 plan receipt（精确文件 SHA + subplan digests）。零连接。
  provision   permit(initialize)：共享 operator.provision（preflight → db/2 tables/2 users → SHOW ALL GRANTS → 独占 profile → owned receipt）。
  load        --stage probe|full：permit(probe|load_text)：共享 operator.load（精确 keys；幂等恢复；逐批 reader 回读；receipt）。
  index       --stage probe|full：permit(create_dataset/upload/parse/load_index_map)：共享 operator.index（SDK 0.26 真实形状；每次 mutation 前 gate）。
  release     --authority：post-GET 发布授权（锚定 release registry；绑定 payload 摘要）→ full64 版本目录（原子、不可覆盖）。不移动 current（B5 决定）。
  spotcheck   只读：确定性抽样（>=2% 且 >=40）核 chunk 回执/计划条目/隐私残留。

**生产 CLI 不提供 fixture 开关**（无 FixtureTrust、无注入时钟、无 caller 策略/sha）。
"""
from __future__ import annotations

import argparse
import importlib.util as _ilu
import json as _json
import sys as _sys
from pathlib import Path as _P

_CAND = _P(__file__).resolve().parents[2]
_SVC = _CAND / "services"
SESSION = "session-97d04c99-5270-4a8a-b1b7-a1de45995953"
ACTUAL_TURN = 2
REVISION = 4
LEGACY_PARTS = ("knowledge/generated/m4/release", "knowledge/generated/commerce_kb_514", "output/unified", "m4_review_corpus_v1", "data/processed")
FORBIDDEN_DIR_NAMES = frozenset({"execution_implementation", "preparation", "preparation_r2", "m6-b1", "m6-b2", "output", "unified", "candidate_source"})   # whole path components only (r4 dirs end with _r4)


def _load(name: str, path: _P):
    spec = _ilu.spec_from_file_location(name, str(path)); mod = _ilu.module_from_spec(spec); _sys.modules[name] = mod; spec.loader.exec_module(mod); return mod


def modules():
    return {"op": _load("m6_op_cli", _SVC / "m6_review_operator_v2.py"), "exec": _load("m6_exec_cli", _SVC / "m6_review_execution_v2.py"),
            "prov": _load("m6_prov_cli", _SVC / "m6_review_provisioning_v2.py"), "meta": _load("m6_meta_cli", _SVC / "m6_review_metadata_v2.py"),
            "rel": _load("m6_rel_cli", _SVC / "m4_release.py"), "auth": _load("m6_auth_cli", _SVC / "m6_authority_v2.py")}


def _guard_path(p, what: str) -> _P:
    """路径守卫：legacy 子串 + **整段目录名**（旧作者输出树 execution_implementation/preparation*/m6-b*/live output/unified/旧 candidate_source）；r4 目录以 _r4 结尾不受影响。"""
    rp = _P(p).resolve(strict=False); norm = str(rp).replace("\\", "/").lower()
    hit = next((bad for bad in LEGACY_PARTS if bad in norm), None) or next((part for part in rp.parts if part.lower() in FORBIDDEN_DIR_NAMES), None)
    if hit:
        raise SystemExit(_json.dumps({"cli": "REFUSED", "code": "PATH_FORBIDDEN", "what": what, "matched": hit}, ensure_ascii=False))
    return rp


def _read_record(path: str, what: str) -> dict:
    p = _P(path)
    if not p.is_file():
        raise ValueError(f"{what}_missing")
    try:
        rec = _json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{what}_invalid:{type(e).__name__}") from None
    if not isinstance(rec, dict):
        raise ValueError(f"{what}_invalid:not_an_object")
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog=f"m6_execute_cli (M6-B3 candidate r{REVISION})")
    ap.add_argument("cmd", choices=["plan", "provision", "load", "index", "release", "spotcheck"])
    ap.add_argument("--repo", default=None, help="optional; must equal the derived repository root (redirection refused)")
    ap.add_argument("--plan", default=None, help="top-level execution_plan.json")
    ap.add_argument("--grant", default=None, help="anchored execution permit record JSON (approved only via the anchored execution registry)")
    ap.add_argument("--authority", default=None, help="release authority record JSON (post-GET; binds the release payload digest; anchored release registry)")
    ap.add_argument("--corpus-dir", default=None, help="frozen accepted corpus dir (read-only; verified against plan.inputs before any adapter)")
    ap.add_argument("--out-dir", required=True); ap.add_argument("--release-dir", default=None)
    ap.add_argument("--stage", default=None, choices=["probe", "full"], help="load/index stage (required for load/index)")
    ap.add_argument("--expected-plan-sha", default=None, help="optional extra check: plan file sha (must equal the grant-bound value when --grant is given)")
    a = ap.parse_args(argv)
    try:
        out_dir = _guard_path(a.out_dir, "out_dir")
    except SystemExit as e:
        print(e.code if isinstance(e.code, str) else _json.dumps({"status": "REFUSED", "code": "PATH_FORBIDDEN"})); return 2
    base = {"record_type": f"M6-B3 execution CLI r{REVISION}", "phase": "execution_implementation", "revision": REVISION, "producer_session": SESSION, "actual_turn": ACTUAL_TURN,
            "cmd": a.cmd, "execution_approved": False, "actual_execution_authorized": False, "metadata_execution_approved": False, "ragflow_execution_approved": False}

    def emit(obj, code):
        print(_json.dumps({**base, **obj}, ensure_ascii=False, default=str)); return code
    M = modules(); OP, E, P = M["op"], M["exec"], M["prov"]
    try:
        anchor = P.load_root_anchor(a.repo)                              # 生产信任根：受保护 anchor；--repo 重定向拒绝；schema/issuer/仓库根核（不比较文件 SHA：无 hash 环）
    except P.ProvisioningRefused as e:
        return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0}, 2)
    if a.cmd == "plan":
        if not a.plan:
            return emit({"status": "REFUSED", "code": "plan_required", "connections_opened": 0}, 2)
        ps = _P(a.plan)
        if not ps.is_file():
            return emit({"status": "REFUSED", "code": "plan_missing", "detail": ps.name, "connections_opened": 0}, 2)
        try:
            st = E.load_execution_plan(ps, expected_file_sha256=a.expected_plan_sha or E.file_sha256(ps))   # 子计划独立重算（无 grant 时仅自洽性证明，不构成绑定）
        except E.ExecutionRefused as e:
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0}, 2)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "plan_receipt.json").write_text(_json.dumps({"plan_file": str(ps), "plan_file_sha256": st["plan_file_sha256"], "subplan_digests": st["subplan_digests"],
                                                                "corpus_version": st["corpus_version"], "index_version": st["index_version"], "anchor_file_sha256_at_run": anchor.anchor_file_sha256},
                                                               ensure_ascii=False, indent=1), encoding="utf-8")
        return emit({"status": "plan_ok", "plan_file_sha256": st["plan_file_sha256"], "subplan_digests": st["subplan_digests"], "corpus_version": st["corpus_version"],
                     "index_version": st["index_version"], "connections_opened": 0}, 0)
    if a.cmd == "spotcheck":
        # 只读：计划（自洽或 --expected-plan-sha）+ 输入见证 + 本地 receipts；零连接、零 permit
        ps = _P(a.plan) if a.plan else None
        if ps is None or not ps.is_file():
            return emit({"status": "REFUSED", "code": "plan_required", "connections_opened": 0}, 2)
        try:
            st = E.load_execution_plan(ps, expected_file_sha256=a.expected_plan_sha or E.file_sha256(ps))
            if not a.corpus_dir:
                raise E.ExecutionRefused("corpus_dir_required", "--corpus-dir")
            cd = _P(a.corpus_dir).resolve(strict=True); E.verify_plan_inputs(st["plan"], cd); records, batches = E.load_corpus_records(cd)
            adapters = OP.Adapters(label="production", receipt_store=OP.FileReceiptStore(out_dir / "receipts"))
            op = OP.Operator(adapters=adapters, anchor=anchor)
            res = op.spot_check(plan_state=st, batches=batches, records_by_key=records)
        except E.ExecutionRefused as e:
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0}, 2)
        except OP.OperatorRefused as e:
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0}, 2)
        return emit({"status": res["status"], "result": res, "connections_opened": 0}, 0 if res["status"] == "spot_check_ok" else 2)
    # ---- production gate for every mutating command: anchored registries (null → refuse BEFORE any adapter/connection) ----
    kind = "release" if a.cmd == "release" else "execution"
    if anchor.registry(kind) is None:
        return emit({"status": "REFUSED", "code": "registry_not_anchored", "detail": f"root anchor {kind}_registry is null — no real execution is approved now; zero adapters, zero connections",
                     "anchor_file_sha256": anchor.anchor_file_sha256, "connections_opened": 0}, 2)
    record_name = "authority" if a.cmd == "release" else "grant"
    if getattr(a, record_name) is None:
        return emit({"status": "REFUSED", "code": f"{record_name}_required", "connections_opened": 0}, 2)
    try:
        record = _read_record(getattr(a, record_name), record_name)
    except ValueError as e:
        return emit({"status": "REFUSED", "code": f"{record_name}_invalid", "detail": str(e), "connections_opened": 0}, 2)
    authority = None
    try:
        ps = _P(a.plan) if a.plan else None
        if ps is None or not ps.is_file():
            raise E.ExecutionRefused("plan_required", "--plan execution_plan.json")
        want = record.get("execution_plan_sha256")
        if not isinstance(want, str) or not E.HEX64.fullmatch(want):
            raise E.ExecutionRefused(f"{record_name}_plan_sha_invalid", "record must bind the top-level plan file sha (64hex)")
        if a.expected_plan_sha and a.expected_plan_sha != want:
            raise E.ExecutionRefused("plan_file_sha_mismatch", "--expected-plan-sha != record-bound value")
        st = E.load_execution_plan(ps, expected_file_sha256=want)       # 文件 SHA = 记录绑定；子计划独立重算；SQL/目标/版本形状核（连接前）
        if not a.corpus_dir:
            raise E.ExecutionRefused("corpus_dir_required", "--corpus-dir (frozen accepted corpus) is mandatory for execution commands")
        cd = _P(a.corpus_dir).resolve(strict=True)
        counts_in = E.verify_plan_inputs(st["plan"], cd)                # 输入见证：任何漂移在连接前拒绝
        records, batches = E.load_corpus_records(cd)
        if counts_in["n_records"] != len(records):
            raise E.ExecutionRefused("input_drift", "records count")
        if a.cmd == "release":
            authority = record
            if record.get("corpus_version") != st["corpus_version"] or record.get("index_version") != st["index_version"]:
                raise E.ExecutionRefused("authority_version_mismatch", "authority corpus/index version differ from the approved plan")
            if not a.release_dir:
                raise E.ExecutionRefused("release_dir_required", "--release-dir")
    except E.ExecutionRefused as e:
        return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0}, 2)
    except OSError as e:
        return emit({"status": "REFUSED", "code": "corpus_dir_invalid", "detail": type(e).__name__, "connections_opened": 0}, 2)
    # ---- from here: an otherwise VALID anchored permit/authority → build production adapters (lazy) and DISPATCH to the shared operator ----
    adapters = None
    try:
        adapters = OP.production_adapters(repo=P.derived_repository_root(), plan=st["plan"], plan_file_sha256=st["plan_file_sha256"], receipt_dir=out_dir / "receipts")
        op = OP.Operator(adapters=adapters, anchor=anchor)
        out_dir.mkdir(parents=True, exist_ok=True)
        if a.cmd == "provision":
            res = op.provision(plan_state=st, permit=record)
        elif a.cmd == "load":
            if not a.stage:
                raise OP.OperatorRefused("stage_required", "--stage probe|full")
            res = op.load(plan_state=st, permit=record, stage=a.stage, batches=batches, records_by_key=records)
        elif a.cmd == "index":
            if not a.stage:
                raise OP.OperatorRefused("stage_required", "--stage probe|full")
            res = op.index(plan_state=st, permit=record, stage=a.stage, batches=batches, records_by_key=records)
        else:
            op.bind_entries(batches)
            rd = _guard_path(a.release_dir, "release_dir")
            res = op.release(plan_state=st, authority=authority, release_root=rd)
    except SystemExit as e:  # path guard
        print(e.code if isinstance(e.code, str) else _json.dumps({"status": "REFUSED", "code": "PATH_FORBIDDEN"})); return 2
    except (OP.OperatorRefused, E.ExecutionRefused, M["meta"].MetadataRefused, P.ProvisioningRefused, M["rel"].ReleaseRefused, M["auth"].TrustRefused) as e:
        ctx = {k: v for k, v in (getattr(e, "context", None) or {}).items() if k in ("steps", "attempts")}
        return emit({"status": "REFUSED", "code": getattr(e, "code", type(e).__name__), "detail": getattr(e, "detail", ""), "adapter": adapters.label if adapters else None,
                     "real_adapter_calls": dict(adapters.counts) if adapters else {}, "profile_store_calls": getattr(getattr(adapters, "profile_store", None), "calls", []),
                     "context": ctx}, 2)
    return emit({"status": res.get("status", "ok"), "result": {k: v for k, v in res.items() if k not in ("receipts", "attempts", "steps")}, "n_attempts": len(res.get("attempts", [])),
                 "adapter": adapters.label, "real_adapter_calls": dict(adapters.counts), "profile_store_calls": getattr(adapters.profile_store, "calls", []),
                 "execution_approved": False, "note": "executed under the anchored record; activation remains a separate B5 decision"}, 0)


if __name__ == "__main__":
    _sys.exit(main())
