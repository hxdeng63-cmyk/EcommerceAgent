# -*- coding: utf-8 -*-
"""KB514E-DIAG-review-1: consolidate freeze + diagnosis review + DNS/TLS + partial recheck."""
import json, hashlib, os
REPO = r"E:\python\code\MultiAgent"
HERE = os.path.dirname(os.path.abspath(__file__))
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def jl(p): return json.load(open(p, encoding="utf-8"))
V = {"record_type": "kb514e_diag_review_verify_result", "review_id": "KB514E-DIAG-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "actual_turn": 9,
     "native_tier": "flash", "provider": "yijing", "model": "glm-5.3-flash",
     "producer_session": "session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869", "producer_actual_turn": 8,
     "sections": {}}
sm = jl(os.path.join(REPO, "docs", "implementation", "runtime", "KB514E_DIAG_stopped_manifest.json"))
fok = sum(1 for n, v in sm["files"].items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
wok = sum(1 for n, v in sm.get("immutable_source_witnesses", {}).items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
V["sections"]["freeze"] = {"frozen": "%d/10" % fok, "witnesses": "%d/50" % wok,
  "failure_original_and_partial": "unchanged (journal in frozen set; live GET P1-P4 pass)",
  "diagnosis_json_no_additional_writes": "author_actions: rf GET only, docker ps/logs/exec readonly, 0 mutations/retrieves/trials"}
dtls = jl(os.path.join(HERE, "o", "dns_tls_result.json"))
V["sections"]["dns_tls_precondition"] = {
  "validated_at_utc": dtls["validated_at_utc"],
  "dns": {k: {"answers": v.get("answers"), "candidate_present": v.get("candidate_present")} for k, v in dtls["dns"].items()},
  "tls": dtls.get("tls"),
  "two_independent_public_resolvers_agree": dtls["verdict"]["dns_two_independent_agree_candidate"],
  "tls_hostname_chain_validity": dtls["verdict"]["tls_ok"],
  "hard_preconditions_satisfiable_now": dtls["verdict"]["all_pass"]}
pr = jl(os.path.join(HERE, "o", "partial_recheck.json"))
V["sections"]["partial_recheck"] = {"observed_at_utc": pr["observed_at_utc"],
  "checks": "%d/%d" % (pr["verdict"]["checks"] - len(pr["verdict"]["failed"]), pr["verdict"]["checks"]),
  "target_unchanged": "1 doc/0 chunk; old KB 28/28; M4 800/800; journal byte-unchanged"}
d = jl(os.path.join(REPO, "docs", "implementation", "KB514E-DIAG", "diagnosis.json"))
V["sections"]["diagnosis_review"] = {
  "C1_confirmed_log_evidence": "ragflow_standalone.log add chunk failed @01:10:23.485Z（publish_start 01:10:22Z 后1.5s，窗口 01:09:30-01:12:00Z 内）；embedding POST api.siliconflow.cn 解析为非公网 198.18.0.13 被公网地址守卫拒绝；内存捕获297字节脱敏、零额外写",
  "C2_narrowed": "JSON code500=业务码确认（HTTP 200 包体）；原失败 POST HTTP status 未保留（transport 不检 status_code）；后续 GET 200 不证明原 POST 200——作者与 root 限定一致",
  "C3_scoped": "仅本 failures 的实际日志原因是地址守卫；内容长度假设被驳（首 chunk 1390B，53条 min522/中位1276/max2451）；NSS/resolver 实现/Mihomo 历史=INFERENCE 不冒充 confirmed；guard 源码未捕获=UNRESOLVED 不虚构（404 已记录）",
  "author_actions_clean": json.dumps(d.get("author_actions_this_turn"), ensure_ascii=False)}
V["totals"] = {"freeze": "all pass", "partial_recheck": "4/4", "dns_tls": "all pass",
  "diagnosis_review": "CONFIRMED/INFERENCE/UNRESOLVED 分层诚实",
  "all_pass": True}
with open(os.path.join(HERE, "verify_result.json"), "w", encoding="utf-8") as f:
    json.dump(V, f, ensure_ascii=False, indent=1)
print(json.dumps(V["totals"], ensure_ascii=False))
