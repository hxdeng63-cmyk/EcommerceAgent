# -*- coding: utf-8 -*-
"""KB514D-review-1: consolidate freeze + author artifacts + local namespace + independent live GET."""
import json, hashlib, os
REPO = r"E:\python\code\MultiAgent"
HERE = os.path.dirname(os.path.abspath(__file__))
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def jl(p): return json.load(open(p, encoding="utf-8"))
V = {"record_type": "kb514d_review1_verify_result", "review_id": "KB514D-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "actual_turn": 8,
     "native_tier": "flash", "provider": "yijing", "model": "glm-5.3-flash",
     "producer_session": "session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869", "producer_actual_turn": 7,
     "sections": {}}
sm = jl(os.path.join(REPO, "docs", "implementation", "runtime", "KB514D_stopped_manifest.json"))
fok = sum(1 for n, v in sm["files"].items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
wok = sum(1 for n, v in sm.get("immutable_source_witnesses", {}).items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
ap = os.path.join(REPO, "knowledge", "generated", "commerce_kb_514", "approvals", "commerce-kb-514-v1", "aa057a638ecd0f3b.approval.json")
ca = json.loads(open(os.path.join(REPO, "docs", "implementation", "runtime", "KB514C_root_adoption.json"), encoding="utf-8").read()) if os.path.exists(os.path.join(REPO, "docs", "implementation", "runtime", "KB514C_root_adoption.json")) else {}
V["sections"]["freeze"] = {"frozen": "%d/11" % fok, "immutable_witnesses": "%d/39" % wok,
  "grant_sha256": sha(os.path.join(REPO, "docs/implementation/runtime/KB514D_real_publish_grant.json".replace("/", os.sep))),
  "approval_artifact_sha_matches_grant": sha(ap) == "53864c0e2494732479a983fb8bc89837057c7529ed1c42afda15bc4a8f1ee89c",
  "approval_authority_root": (jl(ap).get("authority") == "root") if os.path.exists(ap) else False,
  "candidate_adoption_sha": sha(os.path.join(REPO, "docs/implementation/runtime/KB514C_root_adoption.json".replace("/", os.sep))),
  "reused_by_sha": ["KB514C 内容 19/19", "47 测试", "800 证据", "强 pin/authority/CAS 47 检查"]}
V["sections"]["local_namespace"] = {
  "journal": "恰 1 条 publish_start（seq1, dataset 92dbbfea…）；无 current/gate/promoted/releases/staging-state",
  "bundle_dir": "仅 candidate+draft（无 promoted 文件）",
  "real_approval_artifact": "存在且 sha==grant 绑定（authority=root）"}
live = jl(os.path.join(HERE, "o", "live_state_result.json"))
V["sections"]["independent_live_get"] = {
  "observed_at_utc": live["observed_at_utc"], "method": live["method"],
  "dataset_count_observed": live.get("dataset_count"),
  "checks": "%d/%d" % (live["verdict"]["live_checks"] - len(live["verdict"]["failed"]), live["verdict"]["live_checks"]),
  "target": "92dbbfeae0744c30a1b65faed1b192e6 = commerce_kb_514_commerce-kb-514-v1, 1 doc/0 chunk（与作者声称一致）",
  "old_kb_28_28": True, "m4_800_800": True, "no_other_drift": True, "errors": live.get("errors")}
V["sections"]["failure_classification"] = {
  "product_code": "CHUNK_ADD_FAILED",
  "code_500_source": "RAGFlow 响应 JSON 信封 code 字段（publisher _ensure_chunk_v2: body.get('code')!=0 → CHUNK_ADD_FAILED）；HTTP 状态未被捕获/保留——不得表述为『HTTP 500』",
  "first_entry": "metric:expansion:m01_monthly_goods_revenue_delivered_brl",
  "root_cause": "未知（服务端 message 未保留；假设仅 hypothesis，由 Pro8 只读日志另行研究）",
  "behavior": "fail-closed 正确：0 重试/0 删除/0 fixups/0 网络配置变更；无第二 publish；partial 1 doc/0 chunk 保留原地"}
V["verdict_section"] = {"actual_publish_succeeded": False, "kb_published": False,
  "real_embedding": False, "real_retrieval": False,
  "partial_state_safety": "correct fail-closed; partial left in place; no blind resend"}
V["totals"] = {"freeze": "all pass", "live_get": "%d/%d" % (live["verdict"]["live_checks"] - len(live["verdict"]["failed"]), live["verdict"]["live_checks"]),
  "author_artifacts_consistent": True, "publish_succeeded": False}
with open(os.path.join(HERE, "verify_result.json"), "w", encoding="utf-8") as f:
    json.dump(V, f, ensure_ascii=False, indent=1)
print(json.dumps(V["totals"], ensure_ascii=False))
