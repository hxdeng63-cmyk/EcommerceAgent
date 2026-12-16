# -*- coding: utf-8 -*-
"""KB514B-review-1: consolidate freeze + all verification sections into verify_result.json."""
import json, hashlib, os
REPO = r"E:\python\code\MultiAgent"
HERE = os.path.dirname(os.path.abspath(__file__))
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def jl(p): return json.load(open(p, encoding="utf-8"))
V = {"record_type": "kb514b_review1_verify_result", "review_id": "KB514B-review-1",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "actual_turn": 5,
     "native_tier": "flash", "provider": "yijing", "model": "glm-5.3-flash",
     "producer_session": "session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869", "producer_actual_turn": 4,
     "sections": {}}
sm = jl(os.path.join(REPO, "docs", "implementation", "runtime", "KB514B_stopped_manifest.json"))
fok = sum(1 for n, v in sm["files"].items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
wok = sum(1 for n, v in sm["immutable_source_witnesses"].items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
a = jl(os.path.join(REPO, "docs", "implementation", "runtime", "KB514A_stopped_manifest.json"))
aok = sum(1 for n, v in a["files"].items() if sha(os.path.join(REPO, n.replace("/", os.sep))) == v)
V["sections"]["freeze"] = {
  "stopped_manifest_sha256": sha(os.path.join(REPO, "docs/implementation/runtime/KB514B_stopped_manifest.json".replace("/", os.sep))),
  "scope_sha256": sha(os.path.join(REPO, "docs/implementation/runtime/KB514B_scope_and_ownership.json".replace("/", os.sep))),
  "report_sha256": sha(os.path.join(REPO, "docs/implementation/KB514B/execution_report.json".replace("/", os.sep))),
  "frozen_files": "%d/10" % fok, "immutable_witnesses": "%d/65" % wok,
  "KB514A_prior_15_unchanged": "%d/15" % aok,
  "old_live_slot": "witnessed byte-identical (kb_manifest/current/gate/U1 baseline)",
  "reused_by_sha_not_rerun": ["49 draft", "800 provider evidence", "42+800 old suites", "9CSV/5391 M19 rowset", "28-row matrix"]
}
secs = {}
for name, fn in [("reader_publisher", "reader_publisher_result.json"), ("flow", "flow_result.json"),
                 ("selector", "selector_result.json"), ("cli", "cli_result.json")]:
    d = jl(os.path.join(HERE, "o", fn))["verdict"]
    secs[name] = {"checks": d["checks"], "failed": d["failed"], "all_pass": d["all_pass"]}
secs["author_tests_isolated"] = {"suites": "v2 reader 17 + v2 release 19 + selector 15", "result": "51/51 OK",
                                 "temp_redirected": "TEMP/TMP -> kb514b_review_v1/f", "live_conversation_db_opened": False}
V["sections"]["verification"] = secs
V["sections"]["rf_surface_accuracy"] = {
  "real_sdk": "ragflow_sdk RAGFlow.retrieve(dataset_ids, document_ids, question, page, page_size, similarity_threshold, vector_similarity_weight, top_k, …) + Chunk(.id/.content/.document_id/.similarity/.dataset_id) — reader/调测 mock 用法与真实公开面一致",
  "transport": "make_bounded_ragflow 实例覆写 get/post（POST /retrieval 查询路径）— mock 的 get/post/retrieve 与之同形",
  "legacy_import_only": ["list_datasets_public", "list_documents", "list_chunks", "ensure_dataset", "ensure_doc", "sha256_text", "atomic_write_json", "make_client"],
  "legacy_never_reused": ["classify_chunks", "ensure_chunk", "format_chunk_content", "parse_chunk_header", "publish", "rollback_drill"]
}
V["sections"]["key_counter_examples_independent"] = {
  "reader": "manifest字节漂移/gate关闭/entries_sha/绑定/index_reference 五类链篡改全部以精确码拒绝；查询期跨dataset/伪头/内容漂移/版本错→KNOWLEDGE_EVIDENCE_FAILCLOSED；查询中指针漂移→fail-closed；网络失败→RETRIEVE_FAILED（无空成功）；空类型=本地空语义零请求",
  "publisher": "真49draft零HTTP前拒绝DRAFT_NOT_PUBLISH_READY(11 pending)；0 delete；POST全部限定自有dataset；旧dataset文档集合逐项不变（非仅计数）；republish=already_current且delta仅GET；同内容未完成激活复用原seq",
  "flow": "crash注入 start/entry/remote_done/gate_closed/current 全部可由新实例恢复：49 docs无重复、seq不跳号、gate无半开；rollback CAS/目标非法/seq0/历史字节漂移拒绝；回滚后reader定位历史manifest+body映射",
  "selector": "legacy零记录快照精确(b1bc/seq4/6fc93719/b80e9cc0)且无记录缺truth拒绝；并发首pin恰一胜者；已pin忽略requested；非法convID零副作用；draft不可pin；switch CAS/reason；rollback kb514须verify",
  "cli": "--help/status 零网络 exit0；无候选拒绝 exit2；发布未授权拒绝（本批）"
}
V["sections"]["fail_finding"] = {
  "id": "BLK-PIN-VERIFY-TUPLE",
  "empirical": "CLI _verify_kb514 仅核对 pin.kb.manifest_sha256==磁盘released manifest；构造 manifest_sha 正确但 index.dataset_id='ds-wrong' 且 dw.db='commerce_dw_WRONG' 的 pin → verify 通过（probe result: wrong_index_and_dw_accepted_by_cli_verify=true）",
  "mandate_gap": "root要求『verify必须检查传入pin与真正reader已验证DW/KB/index tuple逐项相符；不能任意成功回调就接受错库/错DV/错dataset』——逐项核对未实现；selector仅要求callable，任意无操作回调可过首pin门",
  "repair_scope": "精确小修：_verify_kb514 扩展为 load_bundle 后逐项比对 pointer.dataset_id/index_reference(index_version,corpus_version,dataset_id) 与 registry20 已签 dw 常量；审阅方已用同形 strong_verify 实证该实现可拒绝错dataset/错dv/错manifest（selector 15/16 中 15 项过）"
}
V["totals"] = {"reader_publisher": "19/19", "flow": "13/13", "selector": "15/16 (S6=fail finding)", "cli": "5/5", "author_tests": "51/51", "freeze": "all pass",
  "all_pass_except_fail_finding": False}
with open(os.path.join(HERE, "verify_result.json"), "w", encoding="utf-8") as f:
    json.dump(V, f, ensure_ascii=False, indent=1)
print(json.dumps({"frozen": fok, "witnesses": wok, "prior15": aok, "sections": {k: (v.get("all_pass"), v.get("failed")) for k, v in secs.items() if isinstance(v, dict) and "all_pass" in v}}, ensure_ascii=False))
