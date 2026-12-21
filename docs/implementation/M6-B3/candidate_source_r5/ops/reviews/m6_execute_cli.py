# -*- coding: utf-8 -*-
"""M6-B3 candidate r5 (source32 / code31 windowed execution + recoverable failure + receipt-store single-writer + release-time full physical readback; producer actual9): ops/reviews/m6_execute_cli.py — production execution CLI (in-process main; production trust = protected root anchor).

所有权：M6-B3 候选源 r5（revision32 artifact / code31；producer session-c9452ba9-cea7-4bde-b422-0825d7a10ac4 / actual_turn 9；code producer actual 9；本 CLI 在 source32 只更新元数据，行为分派路径与 source30 字节语义相同——两处安全修复落在 shared operator）。live app 不导入；
本阶段 root anchor 的 registries 为 null → 一切变更命令在**任何适配器构造之前**受控拒绝（registry_not_anchored，零连接）。

r4 修复（root 静态缺口）：有效锚定 permit + 计划绑定 + 输入见证 + 动作允许之后，CLI **真实分派**到共享 operator
（services/m6_review_operator_v2.Operator；生产适配器懒构造：admin = 既有 engine.default_connection_factory 内部；writer/reader = 新 profile；
rf = 既有 review_retrieval._rf_client）。不再有"无条件 actual_execution_not_authorized"，不再有只 load 的 run_fixture——
fixture 测试把 fake 适配器注入**同一个** Operator 类。独立 PASS 与 root 激活精确 registry 之间**无需任何代码改动**。
r5（source25）：shared operator 的 index map 改为 ≤2000 keys/rows 的有界子批；typed owned-partial-probe@3（三文档/映射 origin r21 + 13 条旧回执
raw-sha 白名单）经**同一** typed dispatcher 在任何适配器前认证；release 接受经认证/同 ID/完整 origin 链的 dataset_resumed_verified。
source28（code28）：本文件仅 provenance/协议元数据演进（actual 5 / source 28）；R2 配置漂移拒绝、R3 伪造 created 拒绝、R4 受控坏 JSON、R5 origin
attempt 绑定全部落在 shared operator / authority（同一 CLI 分派路径，无新开关、无新命令）。
source29（code29）：仍仅 provenance/协议元数据演进（actual 6 / source 29；REVISION 保持布局 5）；本轮只修测试侧 dd 隔离与 r26 计划绑定，分派路径不变。
source30（code30，R2 第 5–7 页）：新增 `index --stage window`（许可九键切片绑定 + 整窗时限 + 可恢复失败有界重解析 + 独立窗口进度回执）与只读
`prove-full`（全部窗口完成后的全量逐键对账，单独生成 full_index_proof）；变更命令在适配器构造后、任何远端调用前先做回执存储重启校验
（临时文件 / 重复序号 / 断尾 / 摘要不符 / 并发写锁 → 受控拒绝，零远端调用）；旧 probe/full/@1/@2/@3 路径与语义不变。
source32（code31，root 静态发现 W-PROOF-01 / W-PARSE-02）：release 在写版本/指针之前、对合法 authority 做全量物理读回（逐键 + 无 IN count/distinct，发布绑定携带实测证明；
自报 full_index_proof 回执不再可信，缺/多/篡改映射、真 proof 后漂移、冲突同身份 proof 均拒绝）；窗口解析请求 intent/unknown 与确认回执区分，RUNNING/WAITING/未知不重提。
本 CLI 的分派路径不变（release / index --stage window 仍走同一 operator）。

子命令：
  plan        读顶层 execution_plan.json，独立重算子计划 digest，写出 plan receipt（精确文件 SHA + subplan digests）。零连接。
  provision   permit(initialize)：共享 operator.provision（preflight → db/2 tables/2 users → SHOW ALL GRANTS → 独占 profile → owned receipt）。
  load        --stage probe|full：permit(probe|load_text)：共享 operator.load（精确 keys；幂等恢复；逐批 reader 回读；receipt）。
  index       --stage probe|full：permit(create_dataset/upload/parse/load_index_map)：共享 operator.index（SDK 0.26 真实形状；每次 mutation 前 gate）。
  index       --stage window --window-id wNNN [--window-offset N] [--window-n-keys N]：许可 execution_scope=window（九键绑定计划冻结切片、
              尝试 / 重解析预算 / 整窗时限 / 前序窗口）；只跑本窗键，其它窗口的键只做身份/归属对账；窗口回执独立，永不写 full 阶段回执。
  prove-full  只读全量逐键对账（全部窗口完成后）：每子批回读 + 无 IN 的 COUNT/DISTINCT 总量 → 单独 full_index_proof 回执；发布授权仍独立。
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
SESSION = "session-c9452ba9-cea7-4bde-b422-0825d7a10ac4"   # (source32 / code31) the same native Pro author session, actual turn 9 (code producer actual 9; the two safety repairs live in the shared operator, this CLI's dispatch is unchanged); the r21 author session a6285c77 is closed history, never re-prompted
ACTUAL_TURN = 9
REVISION = 5                                      # CLI artifact revision = candidate layout 5 (unchanged by code30–code31; the SOURCE revision 32 is reported separately)
SOURCE_REVISION = 32
CODE_PRODUCER_ACTUAL_TURN = 9
LEGACY_PARTS = ("knowledge/generated/m4/release", "knowledge/generated/commerce_kb_514", "output/unified", "m4_review_corpus_v1", "data/processed")
FORBIDDEN_DIR_NAMES = frozenset({"execution_implementation", "preparation", "preparation_r2", "m6-b1", "m6-b2", "output", "unified", "candidate_source"})   # whole path components only (candidate_source_r4/_r5 dirs end with a suffix)
REFUSAL_TYPE_NAMES = frozenset({"OperatorRefused", "ExecutionRefused", "MetadataRefused", "ProvisioningRefused", "ReleaseRefused", "TrustRefused"})   # controlled refusals of the sibling modules (same file loaded twice = same refusal type)
C02_COMMANDS = ("c02-window", "c02-prove-full", "c02-release")


def _load(name: str, path: _P):
    spec = _ilu.spec_from_file_location(name, str(path)); mod = _ilu.module_from_spec(spec); _sys.modules[name] = mod; spec.loader.exec_module(mod); return mod


def modules():
    return {"op": _load("m6_op_cli", _SVC / "m6_review_operator_v2.py"), "exec": _load("m6_exec_cli", _SVC / "m6_review_execution_v2.py"),
            "prov": _load("m6_prov_cli", _SVC / "m6_review_provisioning_v2.py"), "meta": _load("m6_meta_cli", _SVC / "m6_review_metadata_v2.py"),
            "rel": _load("m6_rel_cli", _SVC / "m4_release.py"), "auth": _load("m6_auth_cli", _SVC / "m6_authority_v2.py")}


def _guard_path(p, what: str) -> _P:
    """路径守卫：legacy 子串 + **整段目录名**（旧作者输出树 execution_implementation/preparation*/m6-b*/live output/unified/旧 candidate_source）；candidate_source_r4/_r5 目录以 _rN 结尾不受影响。"""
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


def AUTCLOCK():
    """真实 UTC 时钟（CLI 不暴露任何注入时钟；与 Operator 生产默认一致）。"""
    from datetime import datetime as _dt, timezone as _tz
    return _dt.now(_tz.utc)


def main(argv=None, *, _anchor=None, _adapters_factory=None) -> int:
    return _main(argv, _anchor=_anchor, _adapters_factory=_adapters_factory)


def replay_c02(argv, *, root, clock, ticker, factory) -> int:
    """Invoke the same parser and C02 route selection in a marked synthetic repository."""
    return _main(argv, _c02_replay={"root": root, "clock": clock, "ticker": ticker, "factory": factory})


def _main(argv=None, *, _anchor=None, _adapters_factory=None, _c02_replay=None) -> int:
    """生产入口。`_anchor` / `_adapters_factory` 是**仅供测试**的关键字依赖缝（argv/env 永远无法设置；生产调用方不传）：
    注入合成 anchor + fake 适配器时，main 仍完整经过 registry → permit/plan 绑定 → 输入见证 → 共享 operator 的同一代码路径（正向可达性证明）；
    不传时 = 生产路径（受保护 anchor + 懒构造真实适配器），校验一个不少。"""
    ap = argparse.ArgumentParser(prog=f"m6_execute_cli (M6-B3 candidate r{REVISION})")
    ap.add_argument("cmd", choices=["plan", "provision", "load", "index", "prove-full", "release", "spotcheck", "recover-initialize", *C02_COMMANDS])
    ap.add_argument("--repo", default=None, help="optional; must equal the derived repository root (redirection refused)")
    ap.add_argument("--plan", default=None, help="top-level execution_plan.json")
    ap.add_argument("--grant", default=None, help="anchored execution permit record JSON (approved only via the anchored execution registry)")
    ap.add_argument("--authority", default=None, help="release authority record JSON (post-GET; binds the release payload digest; anchored release registry)")
    ap.add_argument("--corpus-dir", default=None, help="frozen accepted corpus dir (read-only; verified against plan.inputs before any adapter)")
    ap.add_argument("--out-dir", required=True); ap.add_argument("--release-dir", default=None)
    ap.add_argument("--stage", default=None, choices=["probe", "full", "window"], help="load/index stage (required for load/index); window = one frozen plan slice (source30)")
    ap.add_argument("--window-id", default=None, help="index --stage window: plan window id (wNNN); the permit's scope_window_* keys must bind the resolved slice exactly")
    ap.add_argument("--window-offset", type=int, default=None, help="index --stage window: optional shrink — first key offset (global key order; omitted = window start; never outside)")
    ap.add_argument("--window-n-keys", type=int, default=None, help="index --stage window: optional shrink — number of keys from the offset (<= remaining keys of the window)")
    ap.add_argument("--expected-plan-sha", default=None, help="optional extra check: plan file sha (must equal the grant-bound value when --grant is given)")
    a = ap.parse_args(argv)
    if a.cmd in C02_COMMANDS:
        contract = _load("m6_c02_contract_cli", _SVC / "m6_c02_contract.py")
        trust = _load("m6_c02_trust_cli", _SVC / "m6_c02_trust.py")
        operator = _load("m6_c02_operator_cli", _SVC / "m6_c02_operator.py")
        counters = {"adapters_built": 0, "private_loads": 0, "connections_opened": 0, "requests_sent": 0, "writes": 0}
        try:
            credential = contract.select_credential(a.cmd, grant=a.grant, authority=a.authority)
            if any(value is not None for value in (a.stage, a.window_id, a.window_offset, a.window_n_keys)):
                raise contract.Refused("c02_legacy_selection")
            if _c02_replay is None:
                operator.production_entry(contract, trust, a.cmd, requested_repo=a.repo)
            contract.require(a.repo is None, "c02_repo_redirection")
            contract.require(a.plan is not None, "c02_plan_required")
            contract.require(a.expected_plan_sha is None and a.corpus_dir is None and a.release_dir is None,
                             "c02_legacy_selection")
            execution = _load("m6_c02_execution_cli", _SVC / "m6_review_execution_v2.py")
            dispatch = _load("m6_c02_dispatch_cli", _SVC / "m6_c02_dispatch.py")
            data = operator.replay_entry(contract, trust, dispatch, execution, a.cmd, record_path=credential,
                                         plan_path=a.plan, **_c02_replay)
            print(_json.dumps(data))
            return 0
        except contract.Refused as refusal:
            print(_json.dumps({"cmd": a.cmd, "status": "REFUSED", "code": refusal.code, "detail": refusal.field,
                               **(counters if _c02_replay is None else {})}))
            return 2
    if _c02_replay is not None:
        print(_json.dumps({"status": "REFUSED", "code": "c02_route_required"}))
        return 2
    try:
        out_dir = _guard_path(a.out_dir, "out_dir")
    except SystemExit as e:
        print(e.code if isinstance(e.code, str) else _json.dumps({"status": "REFUSED", "code": "PATH_FORBIDDEN"})); return 2
    base = {"record_type": f"M6-B3 execution CLI r{REVISION}", "phase": "execution_implementation", "revision": REVISION, "source_revision": SOURCE_REVISION, "producer_session": SESSION,
            "actual_turn": ACTUAL_TURN, "code_producer_actual_turn": CODE_PRODUCER_ACTUAL_TURN,
            "cmd": a.cmd, "execution_approved": False, "actual_execution_authorized": False, "metadata_execution_approved": False, "ragflow_execution_approved": False}

    def emit(obj, code):
        print(_json.dumps({**base, **obj}, ensure_ascii=False, default=str)); return code
    if (a.cmd in ("plan", "spotcheck") and (a.grant is not None or a.authority is not None)
            or a.cmd == "release" and a.grant is not None
            or a.cmd != "release" and a.authority is not None):
        return emit({"status": "REFUSED", "code": "stray_credential", "connections_opened": 0, "adapters_built": 0}, 2)
    M = modules(); OP, E, P = M["op"], M["exec"], M["prov"]
    try:
        anchor = _anchor if _anchor is not None else P.load_root_anchor(a.repo)   # 生产信任根：受保护 anchor；--repo 重定向拒绝；schema/issuer/仓库根核（不比较文件 SHA：无 hash 环）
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
            adapters = (_adapters_factory(st, out_dir) if _adapters_factory is not None else OP.Adapters(label="production", receipt_store=OP.FileReceiptStore(out_dir / "receipts")))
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
                     "anchor_file_sha256": anchor.anchor_file_sha256, "connections_opened": 0, "adapters_built": 0}, 2)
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
    # ---- (ROOT-R9-CLI-REGISTRY-ORDER / F14-1) REGISTRY-FIRST: validate the record against the SAME real RootAnchor / RegistryTrustView the shared Operator uses
    # BEFORE any production adapter is constructed: anchored membership (canonical record SHA), registry tuple (plan sha / CV / IV / execution_scope + probe cap keys),
    # finite expiry with the real clock. Expected identity values come from the LOADED APPROVED PLAN (never from the record's self-values). This early check is additive:
    # the shared Operator re-checks membership/tuple/expiry/scope at its entry and again at every mutation.
    AUTH = M["auth"]
    try:
        trust = AUTH.RegistryTrustView(anchor)                        # production trust view; no FixtureTrust / stubs
    except AUTH.TrustRefused as e:
        return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0, "adapters_built": 0}, 2)
    if a.cmd == "release":
        # registered authority / expiry / tuple (release_payload_sha256 bound) before adapters; the post-GET actual payload/IDs validation stays in Operator.release
        try:
            trust.approve_authority(record, now=AUTCLOCK())
        except AUTH.TrustRefused as e:
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0, "adapters_built": 0}, 2)
    else:
        try:
            entry_action = {"provision": "initialize", "load": ("probe" if a.stage == "probe" else "load_text"), "index": ("probe" if a.stage == "probe" else "create_dataset"),
                            "prove-full": "load_index_map", "recover-initialize": "initialize_recovery"}[a.cmd]   # (source30) prove-full authenticates the plan-bound record with the map action it reads under
            trust.approve_grant(record, plan_sha256=st["plan_file_sha256"], corpus_version=st["corpus_version"], index_version=st["index_version"], action=entry_action, now=AUTCLOCK())
        except AUTH.TrustRefused as e:
            if e.code == "grant_action_forbidden":
                # membership/tuple/expiry already passed; if the APPROVED scope also forbids the requested stage, report the scope code (precise, still 0 adapters)
                try:
                    req = "initialize" if a.cmd == "provision" else ("initialize_recovery" if a.cmd == "recover-initialize" else a.stage)
                    n_keys = (len(st["plan"]["probe"]["keys"]) if req == "probe" else int(st["plan"]["inputs"]["n_accepted"]) if req == "full"
                              else (E.window_slice(st["plan"], batches, window_id=a.window_id or "", offset=a.window_offset, n_keys=a.window_n_keys)["n_keys"] if req == "window" else None))
                    if req is not None:
                        AUTH.scope_allows(record, stage=req, action=entry_action, plan_state=st, n_keys=n_keys)
                except (AUTH.TrustRefused, E.ExecutionRefused) as e2:
                    return emit({"status": "REFUSED", "code": e2.code, "detail": e2.detail, "connections_opened": 0, "adapters_built": 0}, 2)
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0, "adapters_built": 0}, 2)
    if a.cmd in ("load", "index") and ("profile_plan_binding_path" in record or "profile_plan_binding_sha256" in record):
        # (revision13) optional profile-plan compatibility pair: authenticated by the registry tuple (approve_grant above), then the public record + the exact
        # accepted owned-initialization adoption are loaded by FILE SHA before any adapter; expected CURRENT values come from the LOADED plan only.
        try:
            AUTH.load_profile_plan_compatibility(P.derived_repository_root(), record, loaded_plan_state=st)
        except AUTH.TrustRefused as e:
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0, "adapters_built": 0}, 2)
    if a.cmd in ("load", "index") and ("owned_partial_probe_adoption_path" in record or "owned_partial_probe_adoption_sha256" in record):
        # (revision18 ROOT-R17 / revision23 typed dispatcher / source25 @3) owned-partial-probe pair: the record sha (anchored registry membership above) covers
        # both keys; the root ownership doc is loaded by exact FILE sha through the SAME typed dispatcher the shared Operator uses (@1 legacy text-rows-only /
        # @2 owned-empty-RF / @3 completed three-review probe with the 13-receipt raw-sha allowlist; unknown or failed variant never falls back) and every
        # identity is checked against the LOADED plan BEFORE any adapter / private factory is built. @1 grants text rows only — it never adopts an existing
        # RF dataset (the operator's absent->create / foreign gate stays).
        try:
            AUTH.load_owned_partial_probe(P.derived_repository_root(), record, st)
        except AUTH.TrustRefused as e:
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0, "adapters_built": 0}, 2)
    if a.cmd == "recover-initialize":
        # (revision12) the root owned-partial adoption record is loaded by its grant-bound exact file SHA BEFORE any adapter (repo-relative public path; never .env/credential)
        try:
            AUTH.load_owned_partial_adoption(P.derived_repository_root(), record)
        except AUTH.TrustRefused as e:
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0, "adapters_built": 0}, 2)
    # ---- (ROOT-R8-PROBE-CAP) stage gate BEFORE production adapters: the APPROVED record's execution_scope must admit the requested stage/cap.
    # The scope is registry-bound (RegistryTrustView.approve_grant requires it in the anchored tuple), so a copied grant field without membership is not authorization;
    # the shared Operator re-checks it independently (and again at every mutation).
    if a.cmd in ("provision", "load", "index", "recover-initialize"):
        try:
            req_stage = "initialize" if a.cmd == "provision" else ("initialize_recovery" if a.cmd == "recover-initialize" else a.stage)
            if a.cmd in ("load", "index") and not req_stage:
                raise E.ExecutionRefused("stage_required", "--stage probe|full|window")
            if req_stage == "probe":
                n_keys = len(st["plan"]["probe"]["keys"])
            elif req_stage == "full":
                n_keys = int(st["plan"]["inputs"]["n_accepted"])
            elif req_stage == "window":
                if a.cmd != "index" or not a.window_id:               # (source30) the window stage exists for index only; the slice comes from the FROZEN plan
                    raise E.ExecutionRefused("window_required", "--stage window needs cmd index and --window-id wNNN")
                n_keys = E.window_slice(st["plan"], batches, window_id=a.window_id, offset=a.window_offset, n_keys=a.window_n_keys)["n_keys"]
            else:
                n_keys = None
            AUTH.scope_allows(record, stage=req_stage, action={"provision": "initialize", "load": "load_text", "index": "create_dataset", "recover-initialize": "initialize_recovery"}[a.cmd] if req_stage != "probe" else "probe", plan_state=st, n_keys=n_keys)
        except AUTH.TrustRefused as e:
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0, "adapters_built": 0}, 2)
        except E.ExecutionRefused as e:
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0}, 2)
    # ---- from here: an otherwise VALID anchored permit/authority → build production adapters (lazy) and DISPATCH to the shared operator ----
    adapters = None
    try:
        adapters = (_adapters_factory(st, out_dir) if _adapters_factory is not None
                    else OP.production_adapters(repo=P.derived_repository_root(), plan=st["plan"], plan_file_sha256=st["plan_file_sha256"], receipt_dir=out_dir / "receipts"))
        op = OP.Operator(adapters=adapters, anchor=anchor)
        out_dir.mkdir(parents=True, exist_ok=True)
        rs = getattr(adapters, "receipt_store", None)
        if hasattr(rs, "verify_restart"):
            # (source30, R2 第 7 页) receipt-store restart validation BEFORE any remote call / write of a mutating command: temporary files of an interrupted
            # write, duplicate or gapped sequence numbers, truncated/rewritten bodies and a concurrent writer's lock are all controlled refusals here (0 remote calls).
            rs.verify_restart()
        if a.cmd == "provision":
            res = op.provision(plan_state=st, permit=record)
        elif a.cmd == "recover-initialize":
            res = op.recover_initialize(plan_state=st, permit=record)
        elif a.cmd == "load":
            if not a.stage:
                raise OP.OperatorRefused("stage_required", "--stage probe|full")
            res = op.load(plan_state=st, permit=record, stage=a.stage, batches=batches, records_by_key=records)
        elif a.cmd == "index":
            if not a.stage:
                raise OP.OperatorRefused("stage_required", "--stage probe|full|window")
            window = ({"window_id": a.window_id, "offset": a.window_offset, "n_keys": a.window_n_keys} if a.stage == "window" else None)
            res = op.index(plan_state=st, permit=record, stage=a.stage, batches=batches, records_by_key=records, window=window)
        elif a.cmd == "prove-full":
            op.bind_entries(batches)
            res = op.prove_full(plan_state=st, permit=record, batches=batches)
        else:
            op.bind_entries(batches)
            rd = _guard_path(a.release_dir, "release_dir")
            res = op.release(plan_state=st, authority=authority, release_root=rd)
    except SystemExit as e:  # path guard
        print(e.code if isinstance(e.code, str) else _json.dumps({"status": "REFUSED", "code": "PATH_FORBIDDEN"})); return 2
    except Exception as e:  # noqa: BLE001 — every refusal class of the sibling modules; an injected adapters factory (tests) may carry identical-name refusal classes
        if not isinstance(e, (OP.OperatorRefused, E.ExecutionRefused, M["meta"].MetadataRefused, P.ProvisioningRefused, M["rel"].ReleaseRefused, M["auth"].TrustRefused)) and type(e).__name__ not in REFUSAL_TYPE_NAMES:
            raise                                                       # anything else is a defect, never a "refusal"
        ctx = {k: v for k, v in (getattr(e, "context", None) or {}).items() if k in ("steps", "attempts")}
        return emit({"status": "REFUSED", "code": getattr(e, "code", type(e).__name__), "detail": getattr(e, "detail", ""), "adapter": adapters.label if adapters else None,
                     "real_adapter_calls": dict(adapters.counts) if adapters else {}, "profile_store_calls": getattr(getattr(adapters, "profile_store", None), "calls", []),
                     "context": ctx}, 2)
    finally:
        if adapters is not None and hasattr(getattr(adapters, "receipt_store", None), "close"):
            adapters.receipt_store.close()                           # (source30) release the single-writer lock on every exit path (idempotent; stale locks are a root decision)
    return emit({"status": res.get("status", "ok"), "result": {k: v for k, v in res.items() if k not in ("receipts", "attempts", "steps")}, "n_attempts": len(res.get("attempts", [])),
                 "adapter": adapters.label, "real_adapter_calls": dict(adapters.counts), "profile_store_calls": getattr(adapters.profile_store, "calls", []),
                 "execution_approved": False, "note": "executed under the anchored record; activation remains a separate B5 decision"}, 0)


if __name__ == "__main__":
    _sys.exit(main())
