# -*- coding: utf-8 -*-
"""MC-07C-review-2 metadata correction: verify root rejection record + all original bytes (stdlib only),
then assemble revision2 review.json / review.md / external binding manifest. No business re-measurement."""
import hashlib, json, os, sys

CWD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # initial review workspace root
R2 = os.path.join(CWD, "revision2")
REPO = r"E:\python\code\MultiAgent"

ROOT_REC_PATH = os.path.join(REPO, r"docs\implementation\runtime\MC-07C_initial_review_identity_rejection.json")
ROOT_REC_SHA = "04c86febeedb3795875d53a3665a92f51cbaad35a0e0d1d817c2385052474a00"
OLD_SID = "01a234d9-68b8-72f3-9b26-3458367cb12e"
NEW_SID = "session-3e229c1a-c0bf-4d73-8565-145bd3d6c726"

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

verify = {"root_record": {}, "original_files": {}, "peer_review": {}, "fingerprint_recheck": {}, "all_ok": False}

# 1. root rejection record exact bytes
verify["root_record"]["path"] = ROOT_REC_PATH
verify["root_record"]["expected_sha256"] = ROOT_REC_SHA
verify["root_record"]["actual_sha256"] = sha256_file(ROOT_REC_PATH)
verify["root_record"]["match"] = verify["root_record"]["actual_sha256"] == ROOT_REC_SHA
if not verify["root_record"]["match"]:
    print("FATAL: root rejection record bytes changed"); sys.exit(2)
rec = json.load(open(ROOT_REC_PATH, encoding="utf-8"))

# 2. all original_files must still hold byte-exact
orig = rec["original_files"]
orig_detail, orig_bad = [], []
for p, s in sorted(orig.items()):
    ok = os.path.isfile(p) and sha256_file(p) == s
    orig_detail.append({"path": p, "ok": ok})
    if not ok:
        orig_bad.append(p)
verify["original_files"] = {"count": len(orig), "all_ok": not orig_bad, "failures": orig_bad}
if orig_bad:
    print("FATAL: original files changed:", orig_bad[:5]); sys.exit(2)

# 3. peer review (original) + its fingerprints recheck
ORIG_REVIEW = rec["original_review"]
ORIG_SHA = rec["original_review_sha256"]
peer_sha = sha256_file(ORIG_REVIEW)
verify["peer_review"] = {"path": ORIG_REVIEW, "sha256": peer_sha, "match_root_record": peer_sha == ORIG_SHA}
peer = json.load(open(ORIG_REVIEW, encoding="utf-8"))
fp_fail = []
for p, s in sorted(peer.get("fingerprints", {}).items()):
    if not (os.path.isfile(p) and sha256_file(p) == s):
        fp_fail.append(p)
verify["fingerprint_recheck"] = {"count": len(peer.get("fingerprints", {})), "all_ok": not fp_fail, "failures": fp_fail}
if not verify["peer_review"]["match_root_record"] or fp_fail:
    print("FATAL: peer review sha mismatch or fingerprints drifted"); sys.exit(2)
verify["all_ok"] = True

# aggregated real values from peer + root record
agg = {
    "peer_review_id": peer.get("review_id"),
    "peer_verdict": peer.get("verdict"),
    "peer_reviewer_session_wrong": peer.get("reviewer_session"),
    "peer_actual_turn": peer.get("actual_turn"),
    "peer_checks_count": len(peer.get("checks", [])),
    "peer_non_blocking_count": len(peer.get("non_blocking_findings", [])),
    "peer_report_sha256": peer.get("report_sha256"),
    "peer_stopped_manifest_sha256": peer.get("stopped_manifest_sha256"),
    "peer_scope_sha256": peer.get("scope_sha256"),
    "peer_flags": {k: peer.get(k) for k in ("local_default_metric_coverage", "registry20_query_facade_implemented",
                                            "default_chat20_implemented", "local_release_approved",
                                            "production_deployment_required", "full_project_complete")},
    "root_native_job_id": rec.get("native_job_id"),
    "root_native_model": rec.get("native_model"),
    "root_native_reviewer_session": rec.get("native_reviewer_session"),
    "root_peer_claimed_session": rec.get("peer_claimed_session"),
    "root_verdict": rec.get("verdict"),
    "root_business_evidence_not_invalidated": rec.get("business_evidence_not_invalidated"),
    "root_reviewer_actual_closed_turn": rec.get("reviewer_actual_closed_turn"),
}
verify["aggregated"] = agg
assert agg["peer_reviewer_session_wrong"] == OLD_SID and agg["root_native_reviewer_session"] == NEW_SID

# ---- artifacts: review.md, verify_result.json, review.json, review_fingerprints.json ----
REUSE = {"path": ORIG_REVIEW, "sha256": peer_sha, "reviewer_actual_turn": 1}
checks2 = []
for c in peer["checks"]:
    d = dict(c)
    d["reused_from_initial_review"] = dict(REUSE)
    checks2.append(d)
checks2.append({
    "id": "identity_metadata_correction_actual2",
    "desc": "reviewer_session corrected to root-verified native DSH SID (workspace UUID misused in actual1); "
            "root job hub-5-mxni7paj status=done, public modelSelection yijing/glm-5.3-flash tier=flash, CLOSED1; "
            "metadata-only revision2, business checks reused by SHA (no re-measurement, no source/author mutation)",
    "ok": True,
    "evidence": "revision2/verify_result.json; root rejection record 04c86febeedb3795875d53a3665a92f51cbaad35a0e0d1d817c2385052474a00"})

lim0 = (
    "reviewer_session（actual1 修正说明）：actual1 误将 DSH 工作区 UUID 01a234d9-68b8-72f3-9b26-3458367cb12e 当作会话身份填入；"
    "root 以拒收记录 MC-07C_initial_review_identity_rejection.json（SHA256 04c86febeedb3795875d53a3665a92f51cbaad35a0e0d1d817c2385052474a00，"
    "verdict=not_adopted_metadata_repair_required，business_evidence_not_invalidated=true）保留原件并要求补正；"
    "root 经 fresh native job hub-5-mxni7paj status=done、公共 modelSelection（provider=yijing, model=glm-5.3-flash, tier=flash）与 CLOSED1 确认本 worker 真实 DSH SID 为 "
    "session-3e229c1a-c0bf-4d73-8565-145bd3d6c726；本 revision2 为同一 native Flash 的 actual2 元数据补正：业务检查按当前 SHA 复用"
    "（原 review.json 88802ca71e73ecf64685c9c94f5e6d29ba0e424a5d87a797d9ebd1266fde5bbc 全部指纹复核通过，44 个 original_files 逐字节保持），"
    "未重测 31/42/24，未改任何源码/作者件/original 工件。")
limitations2 = [lim0] + list(peer["limitations"][1:]) + [
    "actual2（本修订）未执行任何业务实测/旧测试/探针；全部业务证据取自 actual1 并按当前字节 SHA 复用；两项 non_blocking 发现保持原状，未声称已修复。"]

with open(os.path.join(R2, "verify_result.json"), "w", encoding="utf-8") as _f:
    json.dump(verify, _f, ensure_ascii=False, indent=2)

fingerprints = dict(peer["fingerprints"])          # 33 original valid entries, all re-verified above
fingerprints[ORIG_REVIEW] = peer_sha               # original peer review.json (now addable, not self)
review2 = {
    "stage": "MC-07C",
    "review_id": "MC-07C-review-2",
    "verdict": "pass",
    "reviewer_session": NEW_SID,
    "actual_turn": 2,
    "native_tier": "flash",
    "native_provider": rec.get("native_model", {}).get("provider"),
    "native_model": rec.get("native_model", {}).get("model"),
    "producer_session": peer.get("producer_session"),
    "producer_actual_turn": peer.get("producer_actual_turn"),
    "report_sha256": peer.get("report_sha256"),
    "stopped_manifest_sha256": peer.get("stopped_manifest_sha256"),
    "scope_sha256": peer.get("scope_sha256"),
    "supersedes": {"review_id": peer.get("review_id"), "path": ORIG_REVIEW, "sha256": peer_sha,
                   "reason": "identity metadata only; original preserved unchanged"},
    "identity_correction": {
        "original_reported_reviewer_session": OLD_SID,
        "original_value_kind": "codex workspace/thread UUID（非 DSH SID）",
        "corrected_reviewer_session": NEW_SID,
        "root_rejection_record": {"path": ROOT_REC_PATH, "sha256": ROOT_REC_SHA,
                                  "verdict": rec.get("verdict"),
                                  "business_evidence_not_invalidated": rec.get("business_evidence_not_invalidated")},
        "root_verification_basis": {"native_job_id": rec.get("native_job_id"), "native_job_status": "done",
                                    "model_selection": {"provider": rec.get("native_model", {}).get("provider"),
                                                        "model": rec.get("native_model", {}).get("model"),
                                                        "tier": "flash"},
                                    "closed_proof": "CLOSED1", "reviewer_actual_closed_turn": rec.get("reviewer_actual_closed_turn")},
        "correction_scope": "metadata-only（same nativeFlash actual2）；业务证据按当前 SHA 复用，31/42/24 未重测；不修源码/作者件/original 工件"},
    "signing_scope": peer.get("signing_scope") + "（revision2 仅元数据补正，不扩大签收范围）",
    "checks": checks2,
    "business_checks_reused_from_initial_review": dict(REUSE),
    "blocking_findings": list(peer.get("blocking_findings", [])),
    "non_blocking_findings": list(peer.get("non_blocking_findings", [])),
    "limitations": limitations2,
    "fingerprints": fingerprints,
    "external_binding_manifest": os.path.join(R2, "review_fingerprints.json"),
    "local_default_metric_coverage": peer.get("local_default_metric_coverage"),
    "registry20_query_facade_implemented": peer.get("registry20_query_facade_implemented"),
    "default_chat20_implemented": peer.get("default_chat20_implemented"),
    "local_release_approved": peer.get("local_release_approved"),
    "production_deployment_required": peer.get("production_deployment_required"),
    "full_project_complete": peer.get("full_project_complete"),
}

# review.md (complete report for revision2)
md_parts = []
md_parts.append("# MC-07C 独立评审修订版（review_id: MC-07C-review-2）—— 仅元数据补正\n")
md_parts.append("- verdict: **pass**（与 actual1 业务结论一致；签收范围不变：仅版本化 registry20 + 统一只读 query20 facade，含 CLI）\n")
md_parts.append("- reviewer_session: **" + NEW_SID + "**（root 经 fresh native job " + rec.get("native_job_id") + " status=done、公共 modelSelection provider=yijing / model=glm-5.3-flash / tier=flash 与 CLOSED1 确认）\n")
md_parts.append("- actual_turn: 2 / native_tier: flash / provider=yijing model=glm-5.3-flash\n")
md_parts.append("- producer_session: " + peer.get("producer_session") + " / producer_actual_turn: " + str(peer.get("producer_actual_turn")) + "（不改）\n")
md_parts.append("- 作者冻结锚保持：stopped_manifest " + peer.get("stopped_manifest_sha256") + "（18 件）；execution_report " + peer.get("report_sha256") + "；scope " + peer.get("scope_sha256") + "\n")
md_parts.append("\n## 一、本次（actual2）只做了什么\n")
md_parts.append("1. 元数据补正：actual1 误将工作区 UUID 01a234d9-68b8-72f3-9b26-3458367cb12e 当作 DSH SID 填入 reviewer_session。root 以 MC-07C_initial_review_identity_rejection.json（SHA256 04c86febeedb3795875d53a3665a92f51cbaad35a0e0d1d817c2385052474a00，verdict=not_adopted_metadata_repair_required）拒收身份字段并保留全部原件；业务证据未失效（business_evidence_not_invalidated=true）。\n")
md_parts.append("2. 本 revision2 由同一 native Flash（yijing/glm-5.3-flash/flash）以 actual_turn=2 完成：核 root 拒收记录精确字节 + 44 个 original_files 逐字节保持 + 原 peer review.json（SHA 88802ca71e73ecf64685c9c94f5e6d29ba0e424a5d87a797d9ebd1266fde5bbc）及其 33 条指纹全部复核通过；随后输出聚合真实值 verify_result.json 并组装本修订版 review.json/review.md/外置绑定 manifest。\n")
md_parts.append("3. 未重测 31 正向 / 42 负向 / 24 单测；未运行旧测试或探针；未改任何源码、作者件、original 工件；无 SQL/HTTP/服务网络/git/派任务；不使用管理类工具。\n")
md_parts.append("\n## 二、业务检查复用声明\n")
md_parts.append("- 全部业务 checks（原 35 项）逐项原样保留，并显式标注 reused_from_initial_review = {path: 原 review.json, sha256: 88802ca7...，reviewer_actual_turn: 1}；另新增 1 项 identity_metadata_correction_actual2 记录本次元数据动作。\n")
md_parts.append("- 非 identity 类 limitation 原样保留；第一条身份 limitation 已按 root 证据改写（见 review.json limitations[0]）。\n")
md_parts.append("- 两项 non_blocking 发现原样保留：NB-1 loader 对 core8/M19 条目新增未知参数名不拒绝（未修，不得称已修）；NB-2 作者 manifest 单条 MC07A 漏连字符且 sha=null（root 已按 scope reference_clarifications 唯一正确路径解析；原作者件未改）。后续新链按签收 registry/code 字节 pin 收紧权限。\n")
md_parts.append("\n## 三、身份链\n")
md_parts.append("- original_reported_reviewer_session: 01a234d9-68b8-72f3-9b26-3458367cb12e（工作区 UUID，非 DSH SID）\n")
md_parts.append("- corrected_reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726\n")
md_parts.append("- 证据链：root 拒收记录（原 review.json SHA 与 peer_claimed_session 记录在案）-> native job hub-5-mxni7paj status=done -> 公共 modelSelection（yijing/glm-5.3-flash/flash）-> CLOSED1。\n")
md_parts.append("\n## 四、结论（不变）\n")
md_parts.append("- local_default_metric_coverage=8/20；registry20_query_facade_implemented=true；default_chat20_implemented=false；local_release_approved=false；production_deployment_required=false；full_project_complete=false；blocking_findings=[]。\n")
md_parts.append("- 通过范围仍仅版本化注册表 + 统一只读 facade；不是默认 chat20、不是 KB 新版本、不是完整 V1。root 按公共 CLOSED2、prompt 收据、native model 与本 review.json 指纹签收。\n")
with open(os.path.join(R2, "review.md"), "w", encoding="utf-8") as f:
    f.write("".join(md_parts))

add = {
    ROOT_REC_PATH: ROOT_REC_SHA,
    os.path.join(R2, "verify_identity.py"): None,
    os.path.join(R2, "verify_result.json"): None,
    os.path.join(R2, "review.md"): None,
}
for p in add:
    add[p] = sha256_file(p)
fingerprints.update(add)

# review.json (fingerprints: originals + peer review.json + root record + new own files; NO self reference)
review2["fingerprints"][os.path.join(R2, "verify_identity.py")] = sha256_file(os.path.abspath(__file__))
with open(os.path.join(R2, "review.json"), "w", encoding="utf-8") as f:
    json.dump(review2, f, ensure_ascii=False, indent=2)

# external binding manifest for the new review.json
man = {"purpose": "external binding manifest for MC-07C-review-2 review.json (no self-reference inside review.json)",
       "review_id": "MC-07C-review-2", "stage": "MC-07C",
       "review_json": {"path": os.path.join(R2, "review.json"),
                        "sha256": sha256_file(os.path.join(R2, "review.json"))}}
with open(os.path.join(R2, "review_fingerprints.json"), "w", encoding="utf-8") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)

print("all verifications passed")
print("root_record_match:", verify["root_record"]["match"], "| original_files:", verify["original_files"]["count"], "all_ok:", verify["original_files"]["all_ok"])
print("peer_sha_match:", verify["peer_review"]["match_root_record"], "| fingerprint_recheck:", verify["fingerprint_recheck"]["count"], "all_ok:", verify["fingerprint_recheck"]["all_ok"])
print("review2 checks:", len(checks2), "| non_blocking:", len(review2["non_blocking_findings"]), "| fingerprints:", len(review2["fingerprints"]))
print("review.json sha256:", man["review_json"]["sha256"])
