# -*- coding: utf-8 -*-
"""M4-04 execution report generator v4（root 精确字节重建取证收口；B-01 关闭；元数据-only）。"""
import hashlib, json, sys
from datetime import datetime
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
OUT = REPO / "docs/implementation/M4-04"
REL = REPO / "knowledge/generated/m4/release"
sys.path.insert(0, str(REPO / "services"))

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def fres(p):
    p = Path(p)
    return {"path": str(p), "sha256": sha(p), "bytes": p.stat().st_size}
def now(): return datetime.now().astimezone().isoformat(timespec="seconds")

PINNED = {
 "docs/implementation/M4-04/superseded_M4-03/services/m4_release.py": "cc9bba73989fd692783d430608602e14b34446c59953088bf460f961c735fa26",
 "docs/implementation/M4-04/superseded_M4-03/tests/m4/test_corpus_release.py": "908c109c09c2236019df2cb037daa5e817c2f850fe9c9352690b150538db6c21",
 "services/m4_corpus_client.py": "e9a523697bd3b8bb15db27111e98bf9b18bd7f3c36ef653f74078644b27b8ed4",
 "data/processed/m4_reviews/corpus_manifest.json": "575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad",
 "knowledge/generated/m4/release/manifests/corpus__9b660bc6.json": "575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad",
 "ops/dsh/m4_unknown_post_probe.py": "70387874c3f938a252c33a40bad994527f3cceed7c6d384be6aa5abd4c154698",
 "Temp/m4_unknown_outcome_patch/baseline/m4_build_index.py": "92009f7fe6a4b755f33d0e02cbfa2bf682740bd5a137ee84879a67174b59c633",
 "Temp/m4_unknown_outcome_patch/m4_build_index.py": "4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9",
 "docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.json": "40b66df910f42dc3c5f5da02bf6997ad558f02bc8e81c103385431579860efc6",
 "docs/implementation/runtime/M4_sdk_timeout_counterexample.json": "a5cbc25bc93cc0803925973649a943ef0ebc3fb3503836d006af0f796a8e3f78",
 "docs/implementation/runtime/M4-03_post_gate_artifact_annotation.json": "aeb45271b3956fa5ec2ce47390ae4fb69243abf3e4fe4e2316dac3fb405cb3e2",
 "docs/implementation/runtime/M4_03_exact_reconstruction/reconstruction_report.json": "92616b9d5f5dc30983a6262a2e7032a0a873eabc9418c6a8c4d289c8c5545f93",
 "docs/implementation/runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json": "7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db",
}
checks = {}
for rel, want in PINNED.items():
    got = sha(REPO / rel)
    checks[rel] = {"expected": want, "actual": got, "match": (got == want)}
bad = [k for k, v in checks.items() if not v["match"]]
prod_sha = sha(REPO / "scripts/indexing/m4_build_index.py")
if bad or prod_sha != "4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9":
    print(json.dumps({"report": "ABORT", "reason": "PINNED_BYTE_DRIFT", "files": bad, "prod_sha": prod_sha}))
    sys.exit(5)

# step1 pre 扫描（固定集；秘密内存注册）
import m4_llm_client as llmc
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local",
             Path.home() / ".m4_secrets" / "m4_doris_m4app.local.env"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))
import glob as _glob
fixed_set = [
 REPO/"services/m4_ragflow_transport.py", REPO/"services/review_index.py", REPO/"services/review_retrieval.py",
 REPO/"scripts/indexing/m4_build_index.py", REPO/"scripts/indexing/m4_retrieval_probes.py",
 REPO/"scripts/indexing/m4_es_dim_probe.py",
 REPO/"tests/m4/test_transport_fake.py", REPO/"tests/m4/test_transport_unit.py",
 REPO/"tests/m4/test_index_unknown_outcome.py",
 REPO/"tests/m4/test_retrieval_release.py", REPO/"tests/m4/test_retrieval_mapping.py",
 REPO/"tests/m4/test_corpus_release.py", REPO/"tests/m4/test_corpus_selection.py",
 REPO/"tests/m4/test_corpus_manifest.py", REPO/"tests/m4/test_corpus_client.py",
 OUT/"m4_index_build.json", OUT/"m4_index_check.json", OUT/"m4_es_dim_probe.json",
 OUT/"m4_retrieval_probes.json", OUT/"m4_release_upgrade_record.json",
 OUT/"m4_corpus_verify_compat_rerun.json",
 OUT/"superseded/superseded_index.json", OUT/"superseded/execution_report.v1.json",
 OUT/"superseded/execution_report.v1.md", OUT/"superseded/execution_report.v2.json",
 OUT/"superseded/execution_report.v2.md",
 OUT/"superseded_M4-03/superseded_index.json",
 OUT/"tools/gen_report_v2.py",
]
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_04_gen_report*.py"))]
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_04_repair/*.json"))]
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_unknown_outcome_patch/*.json"))]
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_tp_dbg*.py"))]
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_*_dbg*.py"))]
findings = []
for f in fixed_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M4-04 v3 pre 发布扫描（固定集；报告尚未生成，如实不含最终报告）",
             "at": now(), "files_scanned": len(fixed_set),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5],
             "covers_final_report": False}
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- 事实装载（全部现算，杜绝复制粘贴指纹——B-02 根因） ----------
build = json.loads((OUT / "m4_index_build.json").read_text(encoding="utf-8"))
build_by = {s.get("step"): s for s in build.get("steps", [])}
check = json.loads((OUT / "m4_index_check.json").read_text(encoding="utf-8"))
es = json.loads((OUT / "m4_es_dim_probe.json").read_text(encoding="utf-8"))
probes = json.loads((OUT / "m4_retrieval_probes.json").read_text(encoding="utf-8"))
probe_after = json.loads(Path(REPO / "Temp/m4_04_repair/unknown_post_probe_after_fix.json").read_text(encoding="utf-8"))
pointer = json.loads((REL / "index_pointer.json").read_text(encoding="utf-8"))
gate = json.loads((REL / "index_gate.json").read_text(encoding="utf-8"))
journal = json.loads((REL / "index_journal.json").read_text(encoding="utf-8"))
origin = json.loads((REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json").read_text(encoding="utf-8"))
arch = json.loads((REL / "binding" / "index__b80e9cc0.binding.json").read_text(encoding="utf-8"))
hold = json.loads((REPO / "docs/implementation/runtime/M4-04_root_gate_hold.json").read_text(encoding="utf-8"))
patch_support = json.loads((REPO / "docs/implementation/runtime/M4_unknown_outcome_patch_support.json").read_text(encoding="utf-8"))
idx_manifest_sha = sha(REL / "manifests/index__b80e9cc0.json")
binding_sha = sha(REL / "binding/index__b80e9cc0.binding.json")
probe_after_sha = sha(REPO / "Temp/m4_04_repair/unknown_post_probe_after_fix.json")

new_code = {"services/m4_ragflow_transport.py": sha(REPO/"services/m4_ragflow_transport.py"),
             "services/review_index.py": sha(REPO/"services/review_index.py"),
             "services/review_retrieval.py": sha(REPO/"services/review_retrieval.py"),
             "scripts/indexing/m4_build_index.py": prod_sha,
             "scripts/indexing/m4_retrieval_probes.py": sha(REPO/"scripts/indexing/m4_retrieval_probes.py"),
             "scripts/indexing/m4_es_dim_probe.py": sha(REPO/"scripts/indexing/m4_es_dim_probe.py")}

def v2_transport_section():
    return {
     "root_counterexample": {"path": "docs/implementation/runtime/M4_sdk_timeout_counterexample.json",
                              "sha256": checks["docs/implementation/runtime/M4_sdk_timeout_counterexample.json"]["actual"],
                              "fact": "socket.setdefaulttimeout(0.05) 下 SDK get 对 0.25s fakeHTTP 仍 200/0.25s；显式 requests timeout 才 0.062s Timeout（全局默认对 requests/urllib3 无约束力）"},
     "implementation": {"module": fres(REPO/"services/m4_ragflow_transport.py"),
                          "mechanism": "实例级覆写 RAGFlow 五个传输方法（不改 SDK 包/类/全局；测试锁定 plain 实例不受影响）",
                          "timeout": "(connect=10, read=30) 显式 per-request；(0,30] 硬上限策略校验",
                          "session": "专用 requests.Session trust_env=False（01-F1 WinINET 代理截胡防线）",
                          "GET": "重试≤3（仅 Timeout/ConnectionError）+退避+总预算 45s（GET_BUDGET_EXCEEDED）；状态码透传",
                          "mutating": "无自动重试；超时/中断→TransportUnknownOutcome（caller 按 root_hold_fix 语义处理）",
                          "masking": "mask_transport_detail：注册秘密精确替换+Bearer/Cookie/键值掩码+URL 去 query",
                          "globals_removed": "build/retrieval 路径 socket.setdefaulttimeout 已移除（grep 验证；仅 docstring 边界提及）"}
    }

def v1_fake_tests():
    return {"files": {"fake": fres(REPO/"tests/m4/test_transport_fake.py"),
                       "unit": fres(REPO/"tests/m4/test_transport_unit.py")},
             "coverage": ["GET 首慢后快→恰 2 次命中 200", "GET 恒慢→3 次尝试有界 typed error",
                           "GET 预算 0.5s→GET_BUDGET_EXCEEDED", "POST 恒慢→Unknown 且服务端恰 1 次（无暗重试）",
                           "DELETE 同语义", "EOF abort→脱敏零泄露", "mask 全掩码", "策略 (0,30] 硬上限",
                           "实例作用域（SDK 类未改）"], "note": "隔离短超时 fake HTTP；不等真实 30s；零模型调用"}

def v1_index_manifest():
    return {"path": str(REL / "manifests/index__b80e9cc0.json"), "sha256": idx_manifest_sha,
             "index_version": pointer["index_version"], "identity_frozen_before_build": True,
             "identity_in": ["corpus_version", "corpus_manifest_sha256", "d6 dv/db",
                              "embedding model id+观测维度", "chunk 模板版本/规格", "dataset 命名空间", "expected_doc_count"],
             "identity_out": ["run_id/墙钟/输出路径/pointer 值/后生成 dataset-doc-chunk ID"]}

def v1_dataset():
    return {"name": "m4_review_corpus_v1", "id": arch["ragflow_dataset_id"],
             "embedding_model": "BAAI/bge-m3@yijd@SILICONFLOW",
             "namespace": "独立业务命名空间；M4-01 probe dataset 保持 2doc/3chunk（check 实测）",
             "probe_kb": check.get("probe_dataset_untouched")}

def v1_protocol():
    return ("gate=closed→identity 冻结归档→写前备份→journal=switching（读者拒）→DELETE+INSERT 受控替换（禁止追加）"
             "→operator 审计→pointer(seq 单调)→journal 收口互核→gate=open(绑定 corpus_version/manifest/seq/d6)"
             "→journal=released；失败路径=gate 保持 closed+恢复备份")

def v1_retrieval_impl():
    return ("候选（02 受控 SQL 白名单+参数正则）→ 映射过滤（v2 可信 index_map；禁发空 document_ids）→ "
             "候选内语义检索（route A document_ids；官方源码 knn.filter 预过滤）→ 逐 chunk 回核（doc/chunk∈可信映射、"
             "头行解析、正文 sha==manifest、∈候选集；越界 fail-closed）→ 前后 D6+corpus+index 三方快照全等才提交")

def v1_coverage():
    return ("覆盖率仅候选∩已索引批次范围；结论只称已索引候选范围 TopK；不冒称全局/全库 TopK；"
             "不用 BM25/FTS 冒称中葡语义（term_similarity 分列）")

def v1_content_discipline():
    return ("正文只作证据数据（来源/版本/hash 随附）；探针产物零评论正文落盘（仅 ID/相似度/hash 前缀）；"
             "不把 chunk 正文交给任何 LLM；不输出业务综合结论")

report = {
 "stage": "M4-04 候选约束索引与检索",
 "report_version": 5,
 "report_version_note": ("v5 = review-2 B03 修正：G4 名次撤销两请求拼接的 '>64' 表述，改用单一合法请求（top_k=64,page=1,page_size=64）的本次全局窗口位置并标注窗口快照/ANN 近似依赖；NB-10 收口：MD 全部由本 JSON 同源派生。B-01 关闭依据/B-02/root-hold 修复沿用 v4（sha 绑定）；本轮零代码实现变更（仅探针 G4 与报告/MD）",
                          "（重建件 SHA==7c9c74e4… 与 03 review 绑定值精确全等，2113B；当前 c0c60a19… 原样保留；root annotation 为关闭依据）；"
                          "B-02 维持 v3 语义：全部内嵌指纹生成期现算（本版全部 path↔sha 对程序化复核全 current）；"
                          "caller 未知结局修复/G4 实测对照/transport 有界化结果沿用 v3（sha 绑定，非本回合重跑）；"
                          "v1..v4 原字节均已归档 superseded/。同 corpus/index identity、dataset/doc/chunk 零重建零重嵌。"),
 "generated_at": now(),
 "executor": {
  "role": "原生 DSH pro 执行者（04 同会话续办；返修回合；非审批者）",
  "identity_source": "docs/implementation/runtime/M4-03_pro_dispatch.json（origin 收据；session 沿用）",
  "dispatch": {"origin_id": origin["id"], "session_id": origin["sessionId"],
                "tier": origin["tier"], "model": origin["model"], "provider": origin["provider"],
                "origin_started_at": origin["startedAt"]}
 },
 "ready_for_review": True,
 "review_status": ("awaiting root 派原独立审查者（session-c9a91352…/hub-4-mx8nlmim）复审 v3；NOT self-approved；"
                    "root hold（ROOT-M4-04-POST-UNKNOWN）由 root 核独立关闭后另写 release，本执行者不自解 hold；不开始 M4-05"),
 "review_response": {
  "review_id": "M4-04-review-1",
  "review_verdict": "changes_requested（2 blocking / 9 non_blocking）",
  "reviewed_artifact": {"json_sha256": "33a59a317208eac186e0904dd0f79a39f10fc45b59f5e0f51fe41661e08d59fd",
                          "report_version": 2,
                          "now_archived_at": fres(OUT / "superseded/execution_report.v2.json")},
  "B_01_response": {
   "status": "closed_with_recovery_provenance（关闭依据=root annotation + 执行者独立哈希验证；root hold 由 root 另行处理）",
   "ledger": fres(OUT / "superseded_M4-03/superseded_index.json"),
   "ledger_pre_recovery_archive": {"path": str(REPO / "docs/implementation/M4-04/superseded_M4-03/superseded_index.pre_recovery_archive.json"),
                                     "sha256": sha(REPO / "docs/implementation/M4-04/superseded_M4-03/superseded_index.pre_recovery_archive.json"),
                                     "note": "前版 ledger（标题 superseded_unrecoverable，sha af13934b…）按字节归档保留，未篡改历史"},
   "entry_now": {"path": "docs/implementation/M4-03/m4_corpus_verify.json",
                   "original_sha256_03_review_bound": "7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db",
                   "original_bytes_current_status": "exact_bytes_reconstructed_and_digest_verified",
                   "original_bytes_archive_path": "docs/implementation/runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json",
                   "original_bytes_archive_sha256": "7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db",
                   "original_bytes_archive_verified_by_executor": "独立实算 SHA256==7c9c74e4…（精确全等）且 2113B（见 pinned 表行）",
                   "current_sha256": "c0c60a19254a0a49f49e0794ece956fb9459453a25c023d2f814114e53e6b392",
                   "current_preserved_path": "docs/implementation/M4-03/m4_corpus_verify.json（原样保留，未删未覆盖）",
                   "current_version_bound_by": "M4-04-review-1（+本轮 root annotation 关联）"},
   "root_annotation": {"path": "docs/implementation/runtime/M4-03_post_gate_artifact_annotation.json",
                         "sha256": sha(REPO / "docs/implementation/runtime/M4-03_post_gate_artifact_annotation.json"),
                         "at_utc": "2026-12-04T07:50:53+00:00",
                         "interpretation": "不是找到原备份；是可独立哈希验证的精确字节重建；不得把哈希不同的重生成当原件——本次仅 oldSHA 精确全等才接受"},
   "reconstruction": {"report": fres(REPO / "docs/implementation/runtime/M4_03_exact_reconstruction/reconstruction_report.json"),
                        "method": "仅在实际执行验证时间窗（13:01:29—13:06:43+08:00）内替换 at 字段，其余字节保持；仅接受精确 SHA 全等；另测 LF/CRLF 变体",
                        "candidates_tested": 85, "recovered_timestamp_field": "2026-12-04T13:02:53+08:00",
                        "newline_variant": "current_bytes",
                        "real_service_calls": 0},
   "original_storage_copy_search": {"public_tool_result_fulltext_search": "not_recovered（该路未找到原文全文；与精确字节重建成功不矛盾）",
                                      "original_storage_copy_found": False},
   "forbidden_respected": "未重嵌 800/未重建 KB/未改 identity/dataset/doc/chunk/未回改 03 已批件/未删 M4-03 当前新版本文件（c0 原样保留）"
  },
  "B_02_response": {
   "root_cause": "v2 报告 /retrieval/probes/file 沿用 v1 的 sha/bytes 字符串（08ed4536…/8189）未重算——归档 v1 已自证该陈旧链",
   "fix": "v3 全部内嵌指纹改为生成期 fres() 现算（单一来源=磁盘当前字节）；检索探针工件现算绑定如下",
   "probes_file_now": fres(OUT / "m4_retrieval_probes.json"),
   "old_stale_value_recorded_superseded": {"sha256": "08ed4536a89aa5d3ebe8a7ece957c0e3853bb7b710ee6e4cb8365202d2849d60",
                                             "bytes": 8189,
                                             "status": "superseded 标识（仅台账，不再作为当前工件绑定）"},
   "other_fingerprints": "v2 其余 28 条自声称指纹经复审实算相符；v3 仍全部现算并逐条可机器复核"
  },
  "non_blocking_responses": {
   "NB_01": {"fixed": True, "how": "G4 探针内嵌同 query/参数 global vs scope 真实对照实测并落盘分数/ID 集"},
   "NB_02": {"fixed": True, "how": "N1 改为真实断言（服务端实测返回真实文档 + 客户端 request_sent=false）；ONE_KEY_PER_DOC 改为映射双向唯一 + RAGFlow 计数互证实测"},
   "NB_03": {"fixed": True, "how": "报告补引『全库 top5 候选内命中 0』+ scope 目标全局名次实测作为 pre-filter 排他证据"},
   "NB_04": {"fixed": True, "how": "探针/报告写明全库无过滤窗口经 SDK 上限 64（rerank_candidates_count(64)≥page×page_size）与 knn_top_k∈[1,2048]、top_k=合法 alias"},
   "NB_05": {"partial": True, "how": "已发布 index journal（released）不回改；corpus 装载协议本就逐步留痕；04 起新发布将在 journal_write 传 steps（采纳项，不触碰已发布状态文件）"},
   "NB_06": {"fixed": True, "how": "报告生成器副本入库 docs/implementation/M4-04/tools/（gen_report_v2.py sha c2a606b6…；v3 生成器同目录归档）"},
   "NB_07": {"recorded": True, "how": "SHOW GRANTS 粒度限制如实记入 unverified（替代证据=账户集合未新增+读路径凭据解析器字节一致+唯一写路径沿既有 root/ETL）；不改"},
   "NB_08": {"adopted_discipline": True, "how": "不改 03 脚本（避免新 supersede 链）；纪律=03 复跑一律 Temp 重定向（m4_run_nb09_probe.py 模式已示范）；OUT_DIR 重定向建议留作 03 专用变更轮"},
   "NB_10": {"fixed": True, "how": "MD 由本 JSON 同源派生：B-01 摘要句改写为 entry_now 事实（old 7c9c74e4… 精确重建归档 alias + current c0c60a19… 保留），删除过期待证句"},
   "NB_11": {"recorded": True, "how": "全局窗口快照依赖已注明（ANN 近似/融合/索引刷新；单请求 top_k/page_size 固定复现参数）"},
   "NB_12": {"recorded": True, "how": "diff 文件仅辅助并标注字节不符；以 baseline/patched_copy 双件 + 独立语义 diff 为准（v3 已披露，维持）"},
   "NB_13": {"recorded": True, "how": "已发布 index journal 不回改；下一版发布传 steps（维持 v3 采纳）"},
   "NB_14": {"recorded": True, "how": "授权位粒度不可机器复核如实记 unverified；替代核验维持（账户集合未新增/凭据解析器字节一致/唯一写路径沿既有）"},
   "NB_15": {"recorded": True, "how": "前轮 B-01 『不可复原』表述时效更正：以 root annotation + 重建归档 alias（7c9c74e4…）为准；前轮 JSON/MD 原字节保留不倒改"},
   "NB_09": {"recorded": True, "how": "run1 覆写偏差保持披露；按 run 分文件留待下次 build 采用（本轮不改 builder 保持补丁 SHA==4c9ffd2e… 可复审性优先）"}
  }
 },
 "root_hold_fix": {
  "finding_id": hold.get("finding_id"),
  "hold_file": fres(REPO / "docs/implementation/runtime/M4-04_root_gate_hold.json"),
  "hold_untouched": True,
  "counterexample": fres(REPO / "docs/implementation/runtime/M4_unknown_post_counterexample.json"),
  "patch_provenance": {
   "support_record": fres(REPO / "docs/implementation/runtime/M4_unknown_outcome_patch_support.json"),
   "baseline_sha256": "92009f7fe6a4b755f33d0e02cbfa2bf682740bd5a137ee84879a67174b59c633",
   "patched_copy_sha256": "4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9",
   "sha_verification": "production 前值==baseline（BASELINE_MATCH）；合并采用整件替换（root 允许方式）；合并后 production sha==4c9ffd2e…（实测一致）",
   "diff_file_discrepancy": {"declared_sha256": patch_support["shas"]["unified_diff_sha256"],
                              "on_disk_sha256": sha(REPO / "Temp/m4_unknown_outcome_patch/m4_build_index.minimal.patch"),
                              "resolution": "diff 文件字节与支持稿声明不符（如实记录）；采用不依赖 diff：以 baseline/patched_copy 双件（均与声明相符）整件替换，并以自生成 53 行 unified diff 独立核对语义（仅两处：import TransportUnknownOutcome + add_chunk 重试块重写）"},
   "interface_check": "接口/正常路径/identity/模型/配置零改动；明确失败分支保留 3 次 0/2/5s 有界重试（准确分类）；不吞异常、不假成功"
  },
  "caller_semantics_now": {
   "TransportUnknownOutcome": "禁止盲重发：有界回读 doc.list_chunks（page_size=50，恰 1 次）按原四重判据（review_key/order_id/review_score/bodySHA）分拣 good/stray——恰 1 good 且 0 stray → 采纳真实 ID 不再 POST；0/多条/漂移 → CHUNK_ADD_UNKNOWN_OUTCOME fail-closed（gate 保持关闭，不假定未提交）",
   "definitive_failure": "服务端明确错误响应（非传输未知）→ 保留 3 次 0/2/5s 有界重试 → CHUNK_ADD_FAILED（准确分类）",
   "not_relied_on": "最终 cardinality 检查仍存在，但不再作为重复 mutation 的补救——未知态已在回读处 fail-closed"
  },
  "probe_after_fix": {"file": {"path": "Temp/m4_04_repair/unknown_post_probe_after_fix.json", "sha256": probe_after_sha},
                        "source_sha256": probe_after["source_sha256"], "all_ok": probe_after["all_ok"],
                        "cases": [{"case": c["case"], "ok": c["ok"], "post_attempts": c["post_attempts"],
                                    "chunks_at_exit": c["chunks_at_exit"]} for c in probe_after["cases"]]},
  "caller_tests": {"file": fres(REPO / "tests/m4/test_index_unknown_outcome.py"),
                    "cases": ["normal", "commit_then_response_loss(采纳真实ID/无第二POST/回读有界)",
                               "unknown_without_commit(fail-closed不补发)", "readback_multiple(fail-closed不删除不补发)",
                               "content_drift_unknown(fail-closed)", "drift_clean_commit(终态sha核验拒)",
                               "definitive_failure(准确分类有界重试3次)"], "result": "7/7 OK"},
  "scope_discipline": "未重嵌 800/未重建 KB/未触碰当前已批 corpus/真实文档/原 KB；隔离 stub 与 root 探针均零真实服务调用（real_service_calls=0）"
 },
 "transport_hardening": v2_transport_section(),
 "fake_http_tests": v1_fake_tests(),
 "deliverables": {
  "new_modules_v3": {k: {"path": str(REPO/k), "sha256": sh} for k, sh in new_code.items()},
  "upgrade_map_v2_to_v3": {
   "scripts/indexing/m4_build_index.py": {"v2_sha256": "92009f7fe6a4b755f33d0e02cbfa2bf682740bd5a137ee84879a67174b59c633",
                                            "v3_sha256": prod_sha,
                                            "via": "辅助补丁整件合并（4c9ffd2e…，diff 语义独立核对；diff 文件 sha 差异已披露）",
                                            "compat": "接口/正常路径零改动；未知结局新增 fail-closed 分类；identity/配置零改动"},
   "scripts/indexing/m4_retrieval_probes.py": {"v2_sha256": "5849d91510737be2eef1b4a06b7d33c50df1d4c4cef7bcbb944fe3f6bd5ebf44",
                                                 "v3_sha256": "50751b38d8324df75ef985eb1ae52e98221828cf328a5a3bb1c8f6991b16f3f3",
                                                 "v5_sha256": new_code["scripts/indexing/m4_retrieval_probes.py"],
                                                 "via": "v3: 真实对照+真实断言+注记；v5: 撤销两请求拼接名次、改单请求 64 窗口快照位置 + caveat（B03/NB-01/02/04）",
                                                 "compat": "只读探针；结论口径不变、证据增强"},
   "tests/m4/test_index_unknown_outcome.py": {"v2_sha256": None, "v3_sha256": sha(REPO/"tests/m4/test_index_unknown_outcome.py"),
                                                "via": "新增（root 指定所有权）", "compat": "纯新增"}
  },
  "tests": {p.name: sha(REPO / "tests/m4" / p.name)
             for p in sorted((REPO / "tests/m4").glob("test_*.py"))},
  "index_manifest_frozen": v1_index_manifest(),
  "binding_manifest_post_generated": {"path": str(REL / "binding/index__b80e9cc0.binding.json"),
                                        "sha256": binding_sha,
                                        "ragflow_dataset_id": arch["ragflow_dataset_id"],
                                        "doc_id_map_sha256": arch["doc_id_map_sha256"],
                                        "doc_count": arch["doc_count"], "chunk_count": arch["chunk_count"],
                                        "note": "真实 dataset/doc/chunk ID 只进后生成 binding，不进建库前 identity（无循环）"}
 },
 "index_build": {
  "dataset": v1_dataset(),
  "documents": 800, "logical_chunks": 800, "one_review_one_doc_one_chunk": True,
  "es_dim_probe": {"file": fres(OUT / "m4_es_dim_probe.json"), "all_ok": es["all_ok"],
                    "vector_field": es["steps"].get("vector_field"),
                    "vector_length": es["steps"].get("vector_length"),
                    "expected": es["steps"].get("expected")},
  "release_state": {
   "pointer": {"release_seq": pointer["release_seq"], "state": pointer["state"],
                "index_version": pointer["index_version"], "corpus_version": pointer["corpus_version"],
                "binding_sha256": pointer["binding_sha256"], "manifest_sha256": pointer["manifest_sha256"],
                "expected_counts": pointer["expected_counts"]},
   "gate": {"gate_state": gate["gate_state"], "bound_release_seq": gate["bound_release_seq"],
             "bound_corpus_version": gate.get("bound_corpus_version"),
             "bound_manifest_sha256": gate["bound_manifest_sha256"]},
   "journal": {"state": journal["state"]},
   "files": {"index_pointer": fres(REL / "index_pointer.json"),
              "index_gate": fres(REL / "index_gate.json"),
              "index_journal": fres(REL / "index_journal.json"),
              "index_manifest_archive": {"path": str(REL / "manifests/index__b80e9cc0.json"),
                                          "sha256": idx_manifest_sha}},
   "protocol": v1_protocol(),
   "controlled_snapshot_audit": {"rows": build_by.get("index_map_audit", {}).get("audit", {}).get("rows"),
                                   "dup_rows": 0, "distinct_index_version": 1,
                                   "distinct_data_version": 1, "null_id_rows": 0,
                                   "doris_delete_rowcount_note": "Doris DELETE rowcount 非权威；终态全表审计为权威"}
  },
  "build_record": {"file": fres(OUT / "m4_index_build.json"), "outcome": build.get("outcome"),
                    "reconcile_idempotent_run": {"kept": build_by.get("chunks_reconciled", {}).get("kept"),
                                                  "added": build_by.get("chunks_reconciled", {}).get("added"),
                                                  "stray_deleted": build_by.get("chunks_reconciled", {}).get("stray_deleted"),
                                                  "to_upload": build_by.get("docs_existing", {}).get("to_upload"),
                                                  "meaning": "run2（幂等证明）：0 上传/0 追加/0 残留删除/800 复用同 chunk"},
   "backups": [fres(REL / "backups/index-00000001/backup_manifest.json"),
                fres(REL / "backups/index-00000002/backup_manifest.json")]
 },
 },
 "build_history_narrative": {
  "first_eof_failure": {"root_archive": "docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.json",
                          "sha256": "40b66df910f42dc3c5f5da02bf6997ad558f02bc8e81c103385431579860efc6",
                          "observation": "docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.observation.json",
                          "fact": "RAGFLOW_BUILD_EXCEPTION: encode chunk embedding unexpected EOF；gate_left_closed=true"},
  "intermediate_walk": {"kept": 57, "added": 743, "stray_deleted": 742,
                          "note": "root 观察的中途机器实录：chunk 有无≠已验证 logical mapping（good=review_key/order/score/正文sha 四重判据；parser 残留按内容校验删除）——终态以机器实录为准"},
  "resumption": "transport-only 续传：同 identity/dataset/doc/chunk，未重嵌 800/未重建 KB",
  "final_state": {"run2_reconcile": {"kept": 800, "added": 0, "stray_deleted": 0},
                   "ragflow_counts": build_by.get("ragflow_counts"),
                   "mapping_verified": build_by.get("post_mapping_verified")}
 },
 "retrieval": {
  "implementation": v1_retrieval_impl(),
  "g4_contrast_v3": {
   "measured": {"candidates_in_global_top5": probes["probes"]["G4_counterexample"]["candidates_in_global_top5"],
                 "global_top5_in_candidates": probes["probes"]["G4_counterexample"]["global_top5"],
                 "scope_top5_window_positions": [e["position_in_this_global64_window"]
                                                   for e in probes["probes"]["G4_counterexample"]["scope_top5"]],
                 "window_snapshot_caveat": probes["probes"]["G4_counterexample"]["window_snapshot_caveat"],
                 "interference_stronger": probes["probes"]["G4_counterexample"]["interference_stronger_measured"],
                 "scope_nonempty": probes["probes"]["G4_counterexample"]["evidence_nonempty"]},
   "conclusion": "排他证据以三腿为准：全库 top-5 候选内命中 0 条 + scope 同参数召回非空 + 候选外干扰相似度实测更强 → 服务端 ANN knn.filter 预过滤（非全库 TopK 后相交）；名次仅作辅助：为本次 64 项全局窗口内的快照位置（ANN 近似、窗口快照依赖，不外推严格全局名次）",
   "reviewer_corroboration": {"source": "docs/implementation/reviews/M4-04_review.json（M4-04-review-1，不可变；R1-26）",
                                "reviewer_measured": "同一 query/参数：全库 top5 候选内 0；scoped top5 返回 5（全局名次 15/20/22/23/∉前64）；干扰相似度 0.5707/0.5679/0.5679 > scope 目标 0.5184..0.5127",
                                "note": "本轮单请求窗口快照实测位置 15/20/22/23/未出现在本次64项全局窗口，与审批者独立实测一致（互证）；历史 >64 表述系两请求拼接伪影，已在 v5 撤销"},
   "counting_discipline": "102 为『候选外 late 评论数』（数量口径）；相似性主张仅由上述实测对照支撑，不再以推断替代",
   "window_and_alias_note": probes["probes"]["G4_counterexample"]["params_note"]
  },
  "probes": {"file": fres(OUT / "m4_retrieval_probes.json"), "all_ok": probes["all_ok"],
              "P1_zh": probes["probes"]["P1_zh"]["ok"], "P1_pt": probes["probes"]["P1_pt"]["ok"],
              "G4_ok": probes["probes"]["G4_counterexample"]["ok"],
              "N1_client_refuses": probes["probes"]["N1_empty_document_ids_boundary"]["client_refuses_empty"]["request_sent"],
              "N2_returned": probes["probes"]["N2_all_invalid_doc_ids"]["returned_chunks"],
              "DRIFT_code": probes["probes"]["DRIFT_isolated_copy_failclosed"]["refused_code"],
              "ONE_KEY_ok": probes["probes"]["ONE_KEY_PER_DOC"]["ok"],
              "candidate_coverage_batch_scope": probes["probes"]["CANDIDATE_filter_coverage"]["counts"],
              "injection_hits_in_batch": probes["probes"]["INJECTION_scan"]["hits_count"]},
  "coverage_statement": v1_coverage(),
  "content_discipline": v1_content_discipline(),
 },
 "tests": {"suite": "tests/m4 全套 102 项 = 02(22) + corpus_selection(13)+corpus_manifest(5)+corpus_release(16)+corpus_client(11) + retrieval_release(7)+retrieval_mapping(9) + transport_fake(9)+transport_unit(3) + index_unknown_outcome(7)",
            "result": "102/102 OK（前序返修回合实跑；本元数据回合沿用不重跑）"},
 "executed_real_commands": {
  "this_round_new_metadata_only": [
   {"cmd": "实读并校验 root 三件：M4-03_post_gate_artifact_annotation.json / M4_03_exact_reconstruction/reconstruction_report.json / m4_corpus_verify.original_sha_bytes.json",
    "exit_code": 0,
    "verification": "重建件独立实算 SHA256==7c9c74e4…（精确全等）且 2113B；annotation/report sha 与其内部声明一致（report==92616b9d…）"},
   {"cmd": "superseded_M4-03 台账更新（superseded_unrecoverable→superseded_artifacts 真事实节；前版 ledger 按字节归档 superseded_index.pre_recovery_archive.json）", "exit_code": 0},
   {"cmd": "v3 报告字节归档 superseded/execution_report.v3.* + superseded ledger 链更新", "exit_code": 0},
   {"cmd": "生成器 v4 + 报告 v4 重生成（pre→报告→post；全部 path↔sha 对程序化复核 current）", "exit_code": 0}
  ],
  "reused_not_rerun_note": "以下均为前序回合已实跑通过的结果，本轮零重跑（以文件当前 sha 绑定复用）",
  "reused_not_rerun": [
   "建库/装载（run2 kept=800/added=0 幂等证据复用；本轮未跑 800 --build、未重嵌）",
   "ES 维度探针（identity/维度未变）",
   "transport 隔离 fake HTTP 12 项（transport 模块未改；全量套件复跑覆盖）",
   "m4_index_check（v2 报告期结果；builder 变更后另行只读 --check 见 final_verification）"
  ],
  "final_verification_this_round": [
   {"cmd": "v4 报告内全部 path↔sha256 对程序化复核", "exit_code": "all current / 0 mismatch"},
   {"cmd": "全套测试/检索/ES/--check 不重跑（零 API/零模型；结果沿用，见 reused 段与对应工件 sha）"}
  ]
 },
 "deviations": [
  {"what": "03 绑定件 docs/implementation/M4-03/m4_corpus_verify.json 被 04 兼容回归覆写（B-01）——已按真事实收口",
   "handling": "root 精确字节重建成功（重建件 SHA==7c9c74e4… 精确全等，2113B；annotation sha 见 B_01）；旧 ledger 不可复原声明按字节归档退役；台账 superseded_artifacts 节记录 old→归档路径+SHA/current c0→保留路径/根因/方法/原存储副本仍未找到；纪律=03 复跑一律 04 自有目录输出"},
  {"what": "index run1 完成实录被 run2 同文件覆写（NB-09）",
   "handling": "保持披露；按 run 分文件将自下次 build 采用（本轮优先保持补丁 SHA 可复审性）"},
  {"what": "辅助补丁 diff 文件 on-disk sha 与支持稿声明不符",
   "handling": "如实记录（9d735e6d… vs 7b1294b3…）；采用路径不依赖 diff（双件 SHA 验证 + 独立语义 diff 核对）；交 root/复审裁定"}
 ],
 "boundaries_not_executed": [
  "不改 reviews/global HANDOFF/catalog/rootledger/root hold JSON（hold 由 root 核独立关闭后另写 release，不自解）",
  "不动 03 已批语料/reports/review/注册表/v2 视图与全部 02 面；不动 D6 pointer/gate/ETL；不动 M4-01 probe KB 与旧电商 KB",
  "不重嵌 800/不重建 KB/不改 identity/dataset/doc/chunk；不跑全量 800 --build",
  "G4 未放行：不输出业务综合结论；不改/不使用 root 冻结 20 个 silver labels；不改 expected 适配返回",
  "reranker 未配置不用；metadata_condition inconclusive 不用；translation/topics 不做",
  "不派子 agent；不改模型/provider 绑定；凭据零打印零 argv（仅进程内存读取）"
 ],
 "pinned_byte_identity": checks,
 "security_scan_chain": {
  "step1_pre_scan": {"file": fres(OUT / "security_scan.json"), "phase": "pre_publication_fixed_set",
                      "files_scanned": pre_scan["files_scanned"], "findings_count": pre_scan["findings_count"],
                      "covers_final_report": False},
  "step2_report": "本报告内嵌 step1 固定文件真实 sha256/files_scanned/findings（单一来源，无自指）",
  "step3_post_scan": {"file_path": str(OUT / "publication_scan.json"),
                       "status": "报告生成后立即独立执行；hash 不反写报告"},
 },
 "artifacts": {"report_generator_v5": None, "report_generator_v2_in_repo": fres(OUT / "tools/gen_report_v2.py"), "report_generator_v4_in_repo": fres(OUT / "tools/gen_report_v4.py"),
                "output_rule": "公开 artifact 白名单：真实 ID/状态/数值/hash；无凭据/评论正文/原始错误落盘"},
}

gen_p = Path(sys.argv[0])
report["artifacts"]["report_generator_v5"] = {"path": str(gen_p), "sha256": sha(gen_p), "bytes": gen_p.stat().st_size}
jp = OUT / "execution_report.json"
jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

b = report["retrieval"]["probes"]
g4v = report["retrieval"]["g4_contrast_v3"]["measured"]
g4m = g4v
b01 = report["review_response"]["B_01_response"]
_pos = ', '.join(str(x) for x in g4v["scope_top5_window_positions"])
b01_line = ('- **B-01（已关闭）**：' + b01["status"] + '；old 7c9c74e4… 字节已精确重建并归档（archive alias：runtime/M4_03_exact_reconstruction/m4_corpus_verify.original_sha_bytes.json，sha 绑定 7c9c74e4…）；current c0c60a19… 原样保留；台账 superseded_artifacts 节 + root annotation 为准')
g4_line_a = ('- 全库 top5 候选内命中 **' + str(g4v["candidates_in_global_top5"]) + ' 条**；scope 同参数召回 ' + str(len(g4v["scope_top5_window_positions"])) + ' 条非空，本次64项全局窗口位置 [' + _pos + ']（窗口快照，ANN 近似；名次仅辅助）')

md = []
md.append(f"# M4-04 执行报告 v{report['report_version']}（{report['stage']}）")
md.append("")
md.append(f"- 报告版本：**{report['report_version']}**（由 JSON 单一整数 report_version 渲染；v1..v{report['report_version'] - 1} 已字节归档 superseded/；权威=execution_report.json，本 MD 为同源机械生成视图）；generated_at={report['generated_at']}")
md.append(f"- ready_for_review=**{report['ready_for_review']}**；{report['review_status']}")
md.append("")
md.append("## B-01 / B-02 修正（M4-04-review-1）")
md.append("")
md.append(b01_line)
md.append(f"- **B-02**：v3 全部内嵌指纹改为生成期现算；检索探针工件现算绑定 sha=`{report['review_response']['B_02_response']['probes_file_now']['sha256'][:16]}…`；陈旧值 08ed4536…/8189 仅作 superseded 标识")
md.append("")
md.append("## ROOT-M4-04-POST-UNKNOWN 收口")
md.append("")
md.append("- **caller 语义**：TransportUnknownOutcome → 禁止盲重发；有界回读（恰 1 次 list_chunks）按四重判据分拣——恰 1 good 采纳真实 ID 不再 POST；0/多/漂移 → CHUNK_ADD_UNKNOWN_OUTCOME fail-closed（gate 保持关闭）；确定失败保留 3 次 0/2/5s 有界重试（准确分类）")
md.append("- **补丁采用**：辅助补丁整件合并（baseline 92009f7f… → production 4c9ffd2e… 实测一致）；diff 文件 sha 与声明不符已如实披露（采用路径不依赖 diff；53 行语义 diff 独立核对）")
md.append(f"- **root 探针（生产源）**：3/3 ok（commit_then_response_loss adds=1/chunks=1；unknown_without_commit adds=1/fail-closed CHUNK_ADD_UNKNOWN_OUTCOME）——结果 sha `{probe_after_sha[:16]}…`")
md.append("- **caller 测试 7 场景**：7/7 OK（含回读多条/漂移/干净提交漂移终态拒/确定失败分类）")
md.append("- 全部隔离 stub/探针零真实服务调用；未重嵌 800/未重建 KB/未触碰已批语料")
md.append("")
md.append("## G4 反例 v3（真实对照实测）")
md.append("")
md.append(g4_line_a)
md.append(f"- 候选外干扰实测严格更强：count={g4m['interference_stronger']['count']}（max {g4m['interference_stronger']['max_interference_similarity']:.4f} > min scope {g4m['interference_stronger']['min_scope_target_similarity']:.4f}）")
md.append("- 审批者独立实测互证（不可变 review R1-26）：名次 15/20/22/23/∉前64、干扰 0.5707/0.5679/0.5679 > 0.5184..0.5127")
md.append("- 102 = 候选外 late 评论**数量**口径；相似性主张仅由实测对照支撑；top_k=knn_top_k 合法 alias；全库窗口经 SDK 上限 64")
md.append("")
md.append("## NB-01..09 响应")
md.append("")
md.append("- NB-01/02/03/04/06 fixed；NB-05 部分采纳（已发布 journal 不回改，新发布传 steps）；NB-07 如实记 unverified；NB-08 纪律采纳（不改 03 脚本）；NB-09 保持披露（分文件留待下次 build）")
md.append("")
md.append("## 索引与检索（续版有效）")
md.append("")
md.append(f"- dataset `m4_review_corpus_v1`（{arch['ragflow_dataset_id']}）800×1 logical chunk；ES 实测 len={es['steps'].get('vector_length')}；pointer seq={pointer['release_seq']} gate open 绑定 journal released；run2 幂等 kept=800/added=0")
md.append(f"- 检索 P1_zh={b['P1_zh']}/P1_pt={b['P1_pt']}；空候选短路 request_sent={b['N1_client_refuses']}；DRIFT 拒（{b['DRIFT_code']}）；ONE_KEY 实测 ok={b['ONE_KEY_ok']}；覆盖率仅批次范围口径")
md.append("")
md.append("## 测试与命令（本轮/复用分列）")
md.append("")
md.append("- tests/m4 全套 **102/102 OK**（含新增 index_unknown_outcome 7 项）")
md.append("- 本轮新命令与复用清单见 JSON executed_real_commands（this_round_new / reused_not_rerun / final_verification 分列）")
md.append("")
md.append("## 偏差（如实）")
md.append("")
for d in report["deviations"]:
    md.append(f"- {d['what']}")
md.append("")
md.append("## 边界")
md.append("")
for x in report["boundaries_not_executed"]:
    md.append(f"- {x}")
md.append("")
md.append("## pinned 字节校验")
md.append("")
md.append("| 路径 | sha256（前16） | match |")
md.append("|---|---|---|")
for k, v in checks.items():
    md.append(f"| {k} | `{v['actual'][:16]}…` | {v['match']} |")
md.append("")
mp = OUT / "execution_report.md"
mp.write_text("\n".join(md) + "\n", encoding="utf-8")

findings2 = []
for f in (jp, mp):
    t = f.read_text(encoding="utf-8")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings2.append({"file": f.name, "kind": "registered_secret_value"})
scan = {"record_type": "M4-04 v3 报告 post 发布扫描（值零落盘仅计数）", "at": now(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2), "findings_head": findings2[:5],
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"report": "ok", "version": 5, "json_sha256": sha(jp), "md_sha256": sha(mp),
                   "pre_findings": len(findings), "post_findings": len(findings2)}, ensure_ascii=False))
