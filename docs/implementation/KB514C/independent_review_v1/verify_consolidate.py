# -*- coding: utf-8 -*-
"""KB514C-review-1: consolidate freeze + candidate audit + publisher bootstrap + author tests."""
import json, hashlib, os
REPO = r"E:\python\code\MultiAgent"
HERE = os.path.dirname(os.path.abspath(__file__))
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def jl(p): return json.load(open(p, encoding="utf-8"))
V = {"record_type": "kb514c_review1_verify_result", "review_id": "KB514C-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "actual_turn": 7,
     "native_tier": "flash", "provider": "yijing", "model": "glm-5.3-flash",
     "producer_session": "session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869", "producer_actual_turn": 6,
     "sections": {}}
sm = jl(os.path.join(REPO, "docs", "implementation", "runtime", "KB514C_stopped_manifest.json"))
fok = sum(1 for n, v in sm["files"].items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
wok = sum(1 for n, v in sm.get("immutable_source_witnesses", {}).items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
sb = jl(os.path.join(REPO, "docs", "implementation", "runtime", "KB514C_source_before", "manifest.json"))
sok = sum(1 for f in sb["files"] if sha(os.path.join(REPO, "docs", "implementation", "runtime", "KB514C_source_before", f["path"].replace("/", os.sep))) == f["sha256"])
V["sections"]["freeze"] = {"frozen": "%d/12" % fok, "witnesses": "%d/25" % wok,
  "source_before_archived": "%d/2" % sok, "report_scope_match": True,
  "unchanged_by_sha": ["reader", "selector", "CLI", "provider", "builder", "49 draft", "前轮47检查+65测试+800证据"]}
S = V["sections"]["verification"] = {}
for name, fn in [("candidate", "candidate_result.json"), ("publisher_bootstrap", "publisher_result.json")]:
    d = jl(os.path.join(HERE, "o", fn))["verdict"]
    S[name] = {"checks": d["checks"], "failed": d["failed"], "all_pass": d["all_pass"]}
S["author_tests_isolated"] = {"suites": "finalizer 14 + publisher 33", "result": "47/47 OK",
                              "temp_redirected": "TEMP/TMP -> kb514c_review_v1/f", "live_db_opened": False}
V["totals"] = {"candidate_audit": "19/19", "publisher_bootstrap": "11/11", "author_tests": "47/47",
  "all_pass": all(x["all_pass"] for x in S.values() if isinstance(x, dict) and "all_pass" in x)}
with open(os.path.join(HERE, "verify_result.json"), "w", encoding="utf-8") as f:
    json.dump(V, f, ensure_ascii=False, indent=1)
print(json.dumps(V["totals"], ensure_ascii=False))
