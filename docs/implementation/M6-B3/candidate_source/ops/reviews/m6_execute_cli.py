# -*- coding: utf-8 -*-
"""M6-B3 candidate: ops/reviews/m6_execute_cli.py — unified execution CLI (in-process main; production trust = protected root anchor).

所有权：M6-B3 候选源（revision3 新文件）。live app 不导入；本阶段绝不执行任何真实 DB/RF/profile 写。

子命令（默认 dry-run；任何连接/写入都需锚定批准，anchor.registries 为 null → 一切拒绝）：
  plan        读顶层 execution_plan.json，独立重算子计划 digest，写出 plan receipt（精确文件 SHA + subplan digests）。零连接。
  load        需 --grant 记录 + 生产 anchor 批准（动作 load_text）；逐批 writer INSERT（%s）+ reader 回读；失败不发布。
  index       需 grant（动作 create_dataset/upload/parse/probe/load_index_map 各自精确 + expiry）；分页唯一 ID；同名不同 ID 拒绝。
  release     post-GET 发布授权：payload digest 绑定（实际 dataset/doc/chunk ID + binding）→ 校验 binding/pointer/manifest 对批准 payload。
  provision   未来精确初始化许可：经既有 engine.default_connection_factory 内部 admin 连接（本阶段绝不调用）。
  publish     原子/不可覆盖发布版本目录（full64 身份；前缀冲突拒绝）。

**生产 CLI 不提供 fixture 开关**：测试通过 `run_fixture(...)` 直接注入内存 fake stores 与 FixtureTrust（不经过 main 的生产参数面）。
"""
from __future__ import annotations

import argparse
import importlib.util as _ilu
import json as _json
import sys as _sys
from datetime import datetime, timezone
from pathlib import Path as _P

_CAND = _P(__file__).resolve().parents[2]
_SVC = _CAND / "services"
SESSION = "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6"
LEGACY_PARTS = ("knowledge/generated/m4/release", "knowledge/generated/commerce_kb_514", "output/unified", "m4_review_corpus_v1")


def _load(name: str, path: _P):
    spec = _ilu.spec_from_file_location(name, str(path)); mod = _ilu.module_from_spec(spec); _sys.modules[name] = mod; spec.loader.exec_module(mod); return mod


def _modules():
    return {"exec": _load("m6_exec_cli", _SVC / "m6_review_execution_v2.py"), "prov": _load("m6_prov_cli", _SVC / "m6_review_provisioning_v2.py"),
            "meta": _load("m6_meta_cli", _SVC / "m6_review_metadata_v2.py"), "rel": _load("m6_rel_cli", _SVC / "m4_release.py"), "auth": _load("m6_auth_cli", _SVC / "m6_authority_v2.py")}


def _guard_path(p, what: str) -> _P:
    rp = _P(p).resolve(strict=False); norm = str(rp).replace("\\", "/").lower()
    for bad in LEGACY_PARTS + ("m6-b1", "m6-b2", "preparation/", "preparation_r2/"):
        if bad in norm:
            raise SystemExit(_json.dumps({"cli": "REFUSED", "code": "PATH_FORBIDDEN", "what": what, "matched": bad}, ensure_ascii=False))
    return rp


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="m6_execute_cli (M6-B3 candidate r3)")
    ap.add_argument("cmd", choices=["plan", "load", "index", "release", "provision", "publish"])
    ap.add_argument("--repo", default=None, help="optional; must equal the derived repository root (redirection refused)")
    ap.add_argument("--plan", default=None, help="top-level execution_plan.json")
    ap.add_argument("--grant", default=None, help="execution grant record JSON (approved only via anchored registry)")
    ap.add_argument("--authority", default=None, help="release authority record JSON (post-GET; binds payload digest)")
    ap.add_argument("--corpus-dir", default=None); ap.add_argument("--out-dir", required=True); ap.add_argument("--release-dir", default=None)
    ap.add_argument("--expected-plan-sha", default=None, help="top-level plan file sha bound by the grant (also checked against the grant record)")
    a = ap.parse_args(argv)
    out_dir = _guard_path(a.out_dir, "out_dir")
    base = {"record_type": "M6-B3 execution CLI", "phase": "execution_implementation", "revision": 3, "producer_session": SESSION, "actual_turn": 7, "cmd": a.cmd,
            "execution_approved": False, "actual_execution_authorized": False, "metadata_execution_approved": False, "ragflow_execution_approved": False}
    M = _modules()
    def emit(obj, code):
        print(_json.dumps({**base, **obj}, ensure_ascii=False)); return code
    try:
        anchor = M["prov"].load_root_anchor(a.repo)              # 生产信任根：受保护 anchor；--repo 重定向拒绝；schema/issuer/仓库根核
    except M["prov"].ProvisioningRefused as e:
        return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0}, 2)
    if a.cmd == "plan":
        if not a.plan:
            return emit({"status": "REFUSED", "code": "plan_required"}, 2)
        ps = _P(a.plan)
        if not ps.is_file():
            return emit({"status": "REFUSED", "code": "plan_missing", "detail": ps.name, "connections_opened": 0}, 2)
        try:
            if a.expected_plan_sha:
                st = M["exec"].load_execution_plan(ps, expected_file_sha256=a.expected_plan_sha)   # 独立重算子计划 digest
            else:
                st = M["exec"].load_execution_plan(ps, expected_file_sha256=M["exec"].file_sha256(ps))   # self-hash only proves integrity vs subplans (no grant binding here)
        except M["exec"].ExecutionRefused as e:
            return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0}, 2)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "plan_receipt.json").write_text(_json.dumps({"plan_file": str(ps), "plan_file_sha256": st["plan_file_sha256"], "subplan_digests": st["subplan_digests"], "corpus_version": st["corpus_version"], "index_version": st["index_version"]}, ensure_ascii=False, indent=1), encoding="utf-8")
        return emit({"status": "plan_ok", "plan_file_sha256": st["plan_file_sha256"], "subplan_digests": st["subplan_digests"], "corpus_version": st["corpus_version"], "index_version": st["index_version"], "connections_opened": 0}, 0)
    # ---- production gate for every mutating command: anchored registries (null → refuse) ----
    if anchor.registry("execution") is None:
        return emit({"status": "REFUSED", "code": "registry_not_anchored", "detail": "root anchor execution_registry is null — no real execution is approved now; zero connections", "connections_opened": 0}, 2)
    if anchor.registry("release") is None and a.cmd == "release":
        return emit({"status": "REFUSED", "code": "registry_not_anchored", "detail": "root anchor release_registry is null — no release authority is approved now", "connections_opened": 0}, 2)
    if a.grant is None:
        return emit({"status": "REFUSED", "code": "grant_required", "connections_opened": 0}, 2)
    try:
        grant = _json.loads(_P(a.grant).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return emit({"status": "REFUSED", "code": "grant_invalid", "detail": type(e).__name__, "connections_opened": 0}, 2)
    now = datetime.now(timezone.utc)
    try:
        sha = anchor.approve_record("execution", grant, now=now)
    except M["prov"].ProvisioningRefused as e:
        return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0}, 2)
    # ---- from here a REAL execution would need: plan bound to grant's execution_plan_sha256 (file bytes), writer/reader/RF clients built from the NEW profiles ----
    ps = _P(a.plan) if a.plan else None
    if ps is None or not ps.is_file():
        return emit({"status": "REFUSED", "code": "plan_required"}, 2)
    want = grant.get("execution_plan_sha256")
    try:
        st = M["exec"].load_execution_plan(ps, expected_file_sha256=want)
    except M["exec"].ExecutionRefused as e:
        return emit({"status": "REFUSED", "code": e.code, "detail": e.detail, "connections_opened": 0}, 2)
    if a.cmd == "provision":
        # IC9：仅未来精确初始化许可；admin 连接由既有 engine.default_connection_factory 内部提供（本阶段绝不调用）
        return emit({"status": "REFUSED", "code": "actual_execution_not_authorized", "detail": "provisioning driver exists (services/m6_review_provisioning_v2.run_provisioning) but this phase forbids invoking engine.default_connection_factory or any admin connection", "approved_record": sha[:16], "plan_file_sha256": st["plan_file_sha256"][:16], "connections_opened": 0}, 2)
    return emit({"status": "REFUSED", "code": "actual_execution_not_authorized", "detail": f"{a.cmd}: driver code is implemented and fixture-tested (services/m6_review_execution_v2.py) but actual DB/RF execution requires the separately reviewed exact grant; zero connections", "approved_record": sha[:16], "plan_file_sha256": st["plan_file_sha256"][:16], "connections_opened": 0}, 2)


# ======================================================================================
# FIXTURE RUNNER（测试专用；生产 CLI 不暴露）
# ======================================================================================
def run_fixture(*, scenario: str, stores: dict, plan_path: _P, plan_sha: str, grant: dict, trust, batches: list, records_by_key: dict, now=None, clock=None) -> dict:
    """隔离正向链（fake admin/writer/reader/RF/profile stores + FixtureTrust）：
    plan → build_load_plan → apply_load（writer executemany %s + reader 回读）→ RF 分页/子集/一评一 chunk → post-GET release payload 校验。
    这里走的是**实际 driver 代码**（apply_load/paginate_unique/prove_one_chunk/verify_release_against_authority），不是 connection stub。"""
    M = _modules(); E = M["exec"]
    st = E.load_execution_plan(plan_path, expected_file_sha256=plan_sha)
    E.require_grant_for_plan(_GrantShim(grant), trust, plan_state=st, action="load_text", now=now)
    lp = E.build_load_plan(st["plan"], batches, records_by_key)
    gate = E.MutationGate(_GrantShim(grant), trust, st, now_fn=clock)
    res = E.apply_load(lp, records_by_key, grant=None, trust=None, writer_exec=stores["writer_exec"], reader_exec=stores["reader_exec"], now=now, batch_guard=lambda cur: gate.allow("load_text"))
    return {"plan_state": st, "load_plan": lp, "load": res, "gate_log": gate.log}


class _GrantShim:
    """适配器：把 grant 记录包装成 executor 期望的 .require(...) 形态（委托 m6_review_metadata_v2.Grant）。"""
    def __init__(self, data):
        G = _load("m6_meta_cli_grant", _SVC / "m6_review_metadata_v2.py").Grant
        self._g = G(data)
    def require(self, **kw):
        return self._g.require(**kw)


if __name__ == "__main__":
    _sys.exit(main())
