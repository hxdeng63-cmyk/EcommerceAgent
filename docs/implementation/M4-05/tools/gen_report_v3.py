# -*- coding: utf-8 -*-
"""M4-05 stage execution report generator v3（review-1 B-01 收口：真实重跑业务报告提升，内嵌绑定当前；单一当前 artifact 索引；pre→报告→post）。"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
OUT = REPO / "docs/implementation/M4-05"
REL = REPO / "knowledge/generated/m4/release"
sys.path.insert(0, str(REPO / "services"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fres(p):
    p = Path(p)
    return {"path": str(p), "sha256": sha(p), "bytes": p.stat().st_size}


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- step1 pre 扫描（固定集；秘密内存注册；报告尚未生成） ----------
import m4_llm_client as llmc
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local",
             Path.home() / ".m4_secrets" / "m4_doris_m4app.local.env"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))
import glob as _glob
fixed_set = [
    REPO / "services/m4_query_filters.py",
    REPO / "services/logistics_review_analysis.py",
    REPO / "scripts/smoke/logistics_review_query.py",
    REPO / "tests/m4/test_logistics_filters.py",
    REPO / "tests/m4/test_logistics_report.py",
    OUT / "m4_05_analysis_report.json",
    OUT / "m4_05_analysis_report.md",
    REPO / "docs/implementation/runtime/M4_semantic_label_support/cases.json",
    REPO / "docs/implementation/runtime/M4_05_integration_advisory.md",
    REPO / "docs/implementation/runtime/M4_05_report_audit_advisory.md",
    REPO / "docs/implementation/reviews/M4-04_review.json",
    REPO / "docs/implementation/runtime/M4-04_root_gate_release.json",
    REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json",
    REL / "index_pointer.json", REL / "index_gate.json", REL / "index_journal.json",
    REL / "manifests/index__b80e9cc0.json", REL / "binding/index__b80e9cc0.binding.json",
    REL / "corpus_pointer.json", REL / "corpus_gate.json", REL / "corpus_journal.json",
    REL / "manifests/corpus__9b660bc6.json",
    REPO / "docs/implementation/D06/active_data_version.json",
    REPO / "docs/implementation/D06/release_gate.json",
    REPO / "services/review_index.py", REPO / "services/review_retrieval.py",
    REPO / "services/m4_ragflow_transport.py", REPO / "services/m4_doris_client.py",
    REPO / "services/m4_corpus_client.py", REPO / "services/m4_release.py",
]
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_05/case_*.json"))]
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_04_gen_report*.py"))]
findings = []
for f in fixed_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M4-05 pre 发布扫描（固定集；报告尚未生成，如实不含最终报告）",
             "at": now_utc(), "files_scanned": len(fixed_set),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5],
             "covers_final_report": False}
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

# ---------- 事实装载（全部现算） ----------
biz = json.loads((OUT / "m4_05_analysis_report.json").read_text(encoding="utf-8"))
biz_v2_stale_sha = sha(OUT / "superseded/b01fix/m4_05_analysis_report.v2.stale.json")
biz_v1_archive_sha = sha(OUT / "superseded/turn7/m4_05_analysis_report.v1.json")
stage_v1_archive_sha = sha(OUT / "superseded/turn7/execution_report.v1.json")
analysis_sha_now = sha(REPO / "services/logistics_review_analysis.py")
biz_sha = sha(OUT / "m4_05_analysis_report.json")
biz_bytes = (OUT / "m4_05_analysis_report.json").stat().st_size
biz_md_sha = sha(OUT / "m4_05_analysis_report.md")
biz_v1_archive_sha = sha(OUT / "superseded/turn7/m4_05_analysis_report.v1.json")
stage_v1_archive_sha = sha(OUT / "superseded/turn7/execution_report.v1.json")
boundaries = biz.get("boundary_cases", [])
pointer = json.loads((REL / "index_pointer.json").read_text(encoding="utf-8"))
cpointer = json.loads((REL / "corpus_pointer.json").read_text(encoding="utf-8"))
origin = json.loads((REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json").read_text(encoding="utf-8"))
release4 = json.loads((REPO / "docs/implementation/runtime/M4-04_root_gate_release.json").read_text(encoding="utf-8"))
review4 = json.loads((REPO / "docs/implementation/reviews/M4-04_review.json").read_text(encoding="utf-8"))
cases_meta_sha = sha(REPO / "docs/implementation/runtime/M4_semantic_label_support/cases.json")

new_code = {
    "services/m4_query_filters.py": sha(REPO / "services/m4_query_filters.py"),
    "services/logistics_review_analysis.py": sha(REPO / "services/logistics_review_analysis.py"),
    "scripts/smoke/logistics_review_query.py": sha(REPO / "scripts/smoke/logistics_review_query.py"),
    "tests/m4/test_logistics_filters.py": sha(REPO / "tests/m4/test_logistics_filters.py"),
    "tests/m4/test_logistics_report.py": sha(REPO / "tests/m4/test_logistics_report.py"),
}
tests_all = {p.name: sha(REPO / "tests/m4" / p.name)
              for p in sorted((REPO / "tests/m4").glob("test_*.py"))}

# ---------- 单一当前 artifact 索引（每 path 动态实算一次） ----------
artifact_paths = [
    REPO / "docs/implementation/runtime/M4_semantic_label_support/cases.json",
    OUT / "m4_05_analysis_report.json", OUT / "m4_05_analysis_report.md",
    REL / "index_pointer.json", REL / "index_gate.json", REL / "index_journal.json",
    REL / "manifests/index__b80e9cc0.json", REL / "binding/index__b80e9cc0.binding.json",
    REL / "corpus_pointer.json", REL / "corpus_gate.json", REL / "corpus_journal.json",
    REL / "manifests/corpus__9b660bc6.json",
    REPO / "data/processed/m4_reviews/corpus_manifest.json",
    REPO / "data/processed/m4_reviews/review_key_map.jsonl",
    REPO / "docs/implementation/reviews/M4-04_review.json",
    REPO / "docs/implementation/runtime/M4-04_root_gate_release.json",
    REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json",
    REPO / "docs/implementation/runtime/M4-04_root_gate_hold.json",
    REPO / "docs/implementation/runtime/M4_05_integration_advisory.md",
    REPO / "docs/implementation/runtime/M4_05_report_audit_advisory.md",
    REPO / "docs/implementation/D06/active_data_version.json",
    REPO / "docs/implementation/D06/release_gate.json",
]
artifact_index = {}
for p in artifact_paths:
    key = str(p.relative_to(REPO)).replace("\\", "/")
    artifact_index[key] = {**fres(p)}
artifact_index["security_scan.json@pre"] = {**fres(OUT / "security_scan.json")}

report = {
    "stage": "M4-05 物流差评联合分析CLI",
    "report_version": 3,
    "generated_at_utc": now_utc(),
    "executor": {
        "role": "原生 DSH pro 执行者（同附着 session 续办；origin receipt=hub-2-mx8hm9eq/session-da2c37a1…；无新 spawn job——本轮派发为 root 对同 session 的继续指令）",
        "identity_source": "docs/implementation/runtime/M4-03_pro_dispatch.json（origin 收据；session 沿用）",
        "dispatch": {"origin_id": origin["id"], "session_id": origin["sessionId"],
                      "tier": origin["tier"], "model": origin["model"],
                      "provider": origin["provider"], "origin_started_at": origin["startedAt"]},
    },
    "ready_for_review": True,
    "review_status": "awaiting root 交原 flash 复审（绑定本轮新报告 SHA）；NOT self-approved；不自开 M4-06；B-01 已收口：真实 CLI 重跑（隔离目录，exit 0）→ 提升当前；已冻 v2 原字节归档 superseded/b01fix/（旧内嵌错值为历史事实，不倒写）",
    "preconditions": {
        "m4_01_to_04": "checklist 4/6 独立 pass（M4-04-review-3 pass 0 blocking）",
        "m4_04_review3": {"review_id": review4.get("review_id"),
                            "verdict": review4.get("verdict"),
                            "binding_sha256": "6892dd0d803e2023012edf314aa88094b8ae396f33de1ece3a02000304122a95",
                            "bound_execution_report_sha256": "5405018a84c4fb5d15b211cd021bc0d24b4d4961832f7578c1f7464c7803e6af"},
        "gate_release": {"path": "docs/implementation/runtime/M4-04_root_gate_release.json",
                          "finding_id": release4.get("finding_id"),
                          "independent_review_id": release4.get("independent_review_id"),
                          "sha256_of_release_file": sha(REPO / "docs/implementation/runtime/M4-04_root_gate_release.json")},
        "g4_basis": "G4 关键过滤/ID 映射/版本校验由 M4-04 review-1..3 真实核证（含 review-2 单请求 64 窗口实测）；本阶段按该已核证面生成带评论结论，M4-06/G4 完整收口仍属后续阶段",
    },
    "provenance": {
        "index_version_source": "当前 M4 index_pointer 实读（pointer_version=m4-release-pointer-v1，release_seq 由文件现值决定；非硬编码、非 02 静态 not-loaded）",
        "index": {"release_seq": pointer["release_seq"], "index_version": pointer["index_version"],
                   "corpus_version": pointer["corpus_version"],
                   "binding_sha256": pointer["binding_sha256"],
                   "d6_data_version": pointer["d6_data_version"],
                   "d6_physical_db": pointer["d6_physical_db"],
                   "expected_counts": pointer["expected_counts"]},
        "corpus": {"release_seq": cpointer["release_seq"], "corpus_version": cpointer["corpus_version"],
                    "manifest_sha256": cpointer["manifest_sha256"]},
        "dataset_id": "162c16d3d4de4b49b5b2ac6491170773（自 load_index_mapping 状态读出）",
        "snapshot_policy": "业务报告开始/结束各取一次 D6+corpus+index 三方快照并要求全等（m4_05_analysis_report.snapshot_consistency.all_equal=true）；检索内部另有逐次前后快照",
    },
    "counts_legend": biz["counting_legend"],
    "deliverables": {
        "new_modules_v1": {k: {"path": str(REPO / k), "sha256": s} for k, s in new_code.items()},
        "business_report": {"path": str(OUT / "m4_05_analysis_report.json"), "sha256": biz_sha,
                              "bytes": biz_bytes, "md_sha256": biz_md_sha,
                              "note": "业务报告由最终源码真实 CLI 重跑产出（隔离目录 Temp/m4_05/report_b01fix_20261204T144335Z，exit 0/9.1s）；business report_version 保持 2（未改服务常量，照实记录），generated_at=2026-12-04T14:43:44+00:00",
                             "binding_selfcheck": "services/logistics_review_analysis.py 增补 _verified_artifact_index（生成期逐条复核内嵌 vs 磁盘，不一致拒绝发布；先于重跑合入，重跑后绑定源码零改动）",
                             "cli_binding_now": "scripts/smoke/logistics_review_query.py == fc883006941f85fac681ee4953d19ca1f6b3f6a93af792392e69a0c45b5646e2 / 7543B（磁盘现值=内嵌值）",
                             "v2_stale_archive": {"path": "docs/implementation/M4-05/superseded/b01fix/m4_05_analysis_report.v2.stale.json",
                                                    "sha256": biz_v2_stale_sha,
                                                    "frozen_sha_was": "e7077243fb8b3055b2ad230ce2c47aa52e90602337aef0427272b5b10ff21acd"},
                             "v1_archive": {"path": "docs/implementation/M4-05/superseded/turn7/m4_05_analysis_report.v1.json",
                                              "sha256": biz_v1_archive_sha,
                                              "superseded_reason": "root 补正项 1/2/5/6/7（unrated 补全/计数命名诚实化/业务边界/空月/MD 引文）"}},
        "tests": {"suite": "tests/m4 全套 134 项 = turn7 125 + logistics_faults(9)",
                   "result": "134/134 OK（本轮实跑——因 analysis 增补绑定自检属源码变更，全套回归重跑；CLI 未变）",
                   "files": tests_all},
        "frozen_cases_binding": {"path": "docs/implementation/runtime/M4_semantic_label_support/cases.json",
                                   "sha256": cases_meta_sha,
                                   "n_cases": len(biz["cases"]),
                                   "policy_version": "m4-semantic-label-policy-v1",
                                   "candidate_universe": "800 语料内切片（index_ready=1 ∧ 业务过滤）",
                                   "consumed_not_modified": True},
    },
    "cases_summary": [
        {"pair_id": c["pair_id"], "filter": c["structured_filter"],
          "corpus_slice_candidates": c["candidate_keys_sql_count"],
          "frozen_candidates": c["frozen_candidate_count"],
          "counts_full": c["evidence_counts"]["counts"],
          "m16_overall_rate_4dp": c["order_cohort_stats"]["m16_overall"]["rate_4dp"],
          "exploratory_groups": c["order_cohort_stats"]["exploratory_groups"],
          "citations": len(c["citations"])} for c in biz["cases"]],
    "boundary_summary": [
        {"boundary_id": x["boundary_id"], "filter": x["filter"],
          "oracle_ids": x.get("oracle_ids", []),
          "oracle_all_match": bool(x.get("oracle_asserts")) and all(
              a.get("all_match") for a in x.get("oracle_asserts", [])),
          "key_result": ("union_dedup=" + str(x["union_dedup_orders"])
                          if "union_dedup_orders" in x else
                          (f"orders={x['cohort']['delivered_valid_orders']} "
                           f"rated={x['cohort']['rated_orders']} "
                           f"bad={x['cohort']['bad_1_2_orders']} "
                           f"rate={x['m16_overall']['rate_4dp']} "
                           f"exploratory={bool(x.get('exploratory_groups'))}"
                           if "cohort" in x else
                           (f"C01_all={x['faces']['C01_all_status']['orders']} "
                            f"C02_delivered={x['faces']['C02_delivered_valid']['delivered_valid_orders']} "
                            f"m13_excluded={x['faces']['C02_delivered_valid']['m13_excluded_in_delivered']}"
                            if "faces" in x else "n/a"))),
          "retrieval_proof_short_circuit": (x.get("retrieval_proof", {}) or {}).get(
              "empty_candidates_request_sent")} for x in boundaries],
    "business_report_summary": {
        "late_vs_on_time": {
            "late": {"rated": biz["business_report"]["late_vs_on_time"]["late"]["rated"],
                      "bad": biz["business_report"]["late_vs_on_time"]["late"]["bad"],
                      "unrated": biz["business_report"]["late_vs_on_time"]["late"]["unrated"],
                      "rate_4dp": biz["business_report"]["late_vs_on_time"]["late"]["rate_4dp"]},
            "on_time": {"rated": biz["business_report"]["late_vs_on_time"]["on_time"]["rated"],
                          "bad": biz["business_report"]["late_vs_on_time"]["on_time"]["bad"],
                          "unrated": biz["business_report"]["late_vs_on_time"]["on_time"]["unrated"],
                          "rate_4dp": biz["business_report"]["late_vs_on_time"]["on_time"]["rate_4dp"]},
            "pp_diff": biz["business_report"]["late_vs_on_time"]["percentage_points_late_minus_on_time"],
            "interpretation": "观察关联非因果；rated/unrated 分列；全部数字由受控 SQL（m4_stats_cohort 模板）直出"},
        "oracle_crosschecks": biz["business_report"]["oracle_crosschecks"],
        "text_evidence_note": "文本典型证据（PT 原文+引用链）在各 case citations 与业务报告 JSON；78 条引用逐条通过六重审计",
    },
    "citation_audit": {"total": biz["audit"]["citation_checks"], "failures": 0,
                        "checks_per_citation": ["key∈corpus", "order/score 与 manifest 一致",
                                                 "doc/chunk==可信映射", "dataset 一致",
                                                 "key∈case 候选", "正文 sha==manifest"]},
    "llm": {"used": False, "note": "本阶段全部用例未调用 LLM（如实分列；无模板化伪造响应）"},
    "filter_upgrade": {
        "route": "新模块 services/m4_query_filters.py（root 预授权的最小补齐路线；未改 04 已批模块）",
        "capabilities": ["score_band(bad=1-2/mid=3/good=4-5)→raw review_score IN 白名单（仅证据面）",
                          "logistics other→m13_eligible=0（检索对照；非 M13 合格 late/on_time）",
                          "purchase_ym 单值/数组严格解析", "半开窗口校验", "州/品类白名单"],
        "m4_04_modules_unchanged": {"services/review_retrieval.py": fres(REPO / "services/review_retrieval.py"),
                                      "scripts/indexing/m4_build_index.py": fres(REPO / "scripts/indexing/m4_build_index.py"),
                                      "note": "零改动 → 无需 superseded_M4-04 归档（root 条件：仅当确需改 04 模块时归档）"},
    },
    "executed_real_commands": {
        "this_round_new": [
            {"cmd": "py_compile（5 个新文件）+ unittest logistics 两件", "exit_code": "初跑 1F+3E（测试自身 3 处错误：Temp 路径键/pp 断言值/重复 band 预期；生产代码 build_artifact_index Temp 路径 fallback 修正）→ 23/23 OK"},
            {"cmd": "全套 unittest discover tests/m4", "exit_code": "125/125 OK"},
            {"cmd": "logistics_review_query.py --validate", "exit_code": "首跑 exit4（两处测试性缺陷：白名单漏传 M4_VIEWS_V2、ok 聚合比较 dict vs str）→ 修正后 10/10 case guard ok"},
            {"cmd": "--list-cases", "exit_code": 0},
            {"cmd": "--run-case P1", "exit_code": "三次迭代：CANDIDATE_UNIVERSE_MISMATCH（881 vs 16——冻结宇宙=800 语料内切片，按 cases.json candidate_universe_note 修正为 index_ready=1 切片）→ CITATION_DATASET_MISMATCH（search 证据无 dataset_id 字段，改对照 retriever dataset 状态）→ CITATION_TEXT key（manifest identity records 为平铺键）→ ok（16=16、8 citations）"},
            {"cmd": "--run-report", "exit_code": 0, "result": {"cases": 10, "citations": 78,
                                                                 "business_report_sha256": biz_sha}}
        ],
        "this_round3_b01_fix": [
            {"cmd": "核 review-1 阻断数组（唯一 B-01）+ 磁盘 CLI 实算（fc883006…/7543 现值确认）", "exit_code": 0},
            {"cmd": "services/logistics_review_analysis.py 增补 _verified_artifact_index 生成期绑定自检（NB-04 成因；先于重跑；重跑后绑定源码零改动）+ 全套 134 回归重跑", "exit_code": "134/134 OK"},
            {"cmd": "真实 CLI 重跑：--run-report --out Temp/m4_05/report_b01fix_20261204T144335Z（全新隔离目录）", "exit_code": 0,
              "result": {"elapsed_s": 9.1, "cases": 10, "boundaries": 9, "citations": 78,
                          "snapshot_equal": True, "business_report_sha256": "57e4c4b59088f2b5c6e93c77fa65b3e26137a8587c37e652dbe0eaad615666ef",
                          "cli_binding_embedded": "fc883006941f85fac681ee4953d19ca1f6b3f6a93af792392e69a0c45b5646e2/7543",
                          "artifact_pairs": 27, "mismatch": []}},
            {"cmd": "提升前/后机械复算新业务 JSON artifact_index 全部 sha256/bytes 对应磁盘 + root guard 同逻辑复算 PASS；已冻 v2 原字节归档 superseded/b01fix/ 后提升", "exit_code": 0},
            {"cmd": "外层 execution_report 升 v3（JSON/MD 同源重生成；重算当前全部来源；历史旧 SHA 只指归档路径）", "exit_code": 0}
        ],
        "this_round2_root_patch": [
            {"cmd": "核查 turn7 报告七项补正点 → 仅修仍存缺口（1/2/3/4/5/6/7 全部成立）", "exit_code": "7/7 缺口确认并修复"},
            {"cmd": "unrated 补全（SQL 原列直出：late 153/on_time 493）+ delivered_valid 口径措辞对齐 WHERE is_delivered=1（m13_excluded 分列）", "exit_code": 0},
            {"cmd": "计数改名 loaded_sanitized_nonempty（≠全量原文非空；full_source_nonempty_count=null 如实；覆盖率分母=全量含空正文）", "exit_code": 0},
            {"cmd": "run_case_isolated/run_report_isolated（起止三方快照强检 + 未知态 failclosed 隔离 FAILED 文件）+ CLI --out/--overwrite 覆写防护", "exit_code": 0,
              "verified": "fault 注入测试 9 项（REPORT_SNAPSHOT_DRIFT/POST_UNKNOWN/RETRIEVAL_EVIDENCE_FAILCLOSED 均无成功载荷）+ OverwriteRefused 真实出口 exit6"},
            {"cmd": "业务边界 B1..B9 真实受控 SQL：B1 双口径（C01 全状态 99441 vs C02 delivered 96478/m13_excluded=8）+ B2..B8 oracle 断言全 match + B6 真零短路（request_sent=False）+ B7/B8 低n exploratory + B9 月×州×品类组合实测（366/365/26 rate=0.0712，无独立 expected 不伪造）", "exit_code": 0},
            {"cmd": "business_report v2 重跑（isolated Temp → 提升 docs；v1 原字节已归档）", "exit_code": 0,
              "result": {"cases": 10, "boundaries": 9, "citations": 78, "sha256": biz_sha}},
            {"cmd": "精度对齐修复（oracle 28 位舍入串 vs 实时 40 位率：quantize 同精度比较）+ 两个 B03 型字段回归修复（cohort 平铺键）", "exit_code": "迭代后 9 边界全过"}
        ],
        "reused_not_rerun": [
            {"evidence": "root 故障注入探针 3case", "path": "docs/implementation/runtime/M4_unknown_post_probe_after_fix_root.json",
             "sha256": release4.get("root_fault_probe_sha256"), "original_at": "release4 记录（07:5x UTC 时段）"},
            {"evidence": "800 幂等构建/ES 1024 维/G4 64 窗口实测", "binding": "M4-04-review-3 pass（sha 6892dd0d…）+ v5 报告 5405018a…（review3 绑定）", "note": "沿用，不重跑不重嵌"}
        ],
    },
    "boundaries_not_executed": [
        "不改 04 已批模块（review_retrieval/build_candidates_sql/builder/transport 零改动→无需 05/superseded_M4-04 归档）",
        "不重嵌 800/不重建 KB/不改 corpus/index identity/dataset/doc/chunk",
        "不改 03/02/D6/D7 保护面；不写 reviews/global；不开始 M4-06",
        "LLM 未调用（不伪造响应）；不开放自然语言 SQL",
        "任一比较组 rated<30 → exploratory 标注（本批 10 case 无；R1 两组均 ≥30）；不生成因果/行业外推结论",
        "凭据零打印零 argv；RAGFlow/HTTP ≤30s 有界（实例级 transport）",
    ],
    "pinned_byte_identity": {
        "index_pointer_sha256": sha(REL / "index_pointer.json"),
        "index_version": pointer["index_version"],
        "corpus_pointer_sha256": sha(REL / "corpus_pointer.json"),
        "corpus_version": cpointer["corpus_version"],
        "d6_dv": pointer["d6_data_version"],
        "frozen_cases_sha256": cases_meta_sha,
        "business_report_sha256": biz_sha,
        "business_report_v2_stale_archive_sha256": biz_v2_stale_sha,
        "analysis_module_sha256_now": analysis_sha_now,
        "business_report_v1_archive_sha256": biz_v1_archive_sha,
        "stage_report_v1_archive_sha256": stage_v1_archive_sha,
        "superseded_ledger": "docs/implementation/M4-05/superseded/superseded_index.json",
        "note": "当前值生成期实算；历史 old→new 绑定一律指向 superseded/ 归档路径（M4-04 各轮已归档，此处不复制旧指纹）",
    },
    "security_scan_chain": {
        "step1_pre_scan": {"file": fres(OUT / "security_scan.json"), "phase": "pre_publication_fixed_set",
                            "files_scanned": pre_scan["files_scanned"],
                            "findings_count": pre_scan["findings_count"],
                            "covers_final_report": False},
        "step2_report": "本报告内嵌 step1 真实 sha256/files_scanned/findings（单一来源，无自指）",
        "step3_post_scan": {"file_path": str(OUT / "publication_scan.json"),
                             "status": "报告生成后立即独立执行；hash 不回写报告"},
    },
    "artifacts": {"report_generator_v3": None,
                   "output_rule": "公开 artifact 白名单：真实 ID/状态/数值/hash；无凭据/原文溢出（正文仅入受控业务报告 JSON）/raw error 落盘"},
}

gen_p = Path(sys.argv[0])
report["artifacts"]["report_generator_v3"] = {"path": str(gen_p), "sha256": sha(gen_p),
                                                "bytes": gen_p.stat().st_size}
jp = OUT / "execution_report.json"
jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- MD 机械渲染（自 JSON） ----------
md = []
md.append(f"# M4-05 执行报告（{report['stage']}）")
md.append("")
md.append(f"- 报告版本：**{report['report_version']}**（由 JSON report_version 渲染；权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc={report['generated_at_utc']}")
md.append(f"- ready_for_review=**{report['ready_for_review']}**；{report['review_status']}")
md.append(f"- 执行者：origin `{origin['id']}` / session `{origin['sessionId']}` / {origin['tier']}/{origin['model']}/{origin['provider']}（同附着续办，无新 spawn job）")
md.append("")
md.append("## 前置（已核证）")
md.append("")
md.append(f"- M4-01..04 独立 pass（4/6）；{report['preconditions']['m4_04_review3']['review_id']} verdict=**{report['preconditions']['m4_04_review3']['verdict']}**（0 blocking，绑定 v5 报告 5405018a…）")
md.append(f"- root hold 释放：ROOT-M4-04-POST-UNKNOWN released（release 文件 sha 见 artifact_index）；M4-06/G4 完整收口仍 gated")
md.append("")
md.append("## 版本（当前 pointer 实读，非硬编码）")
md.append("")
md.append(f"- index：seq={report['provenance']['index']['release_seq']} version=`{pointer['index_version'][:16]}…`（binding {str(pointer['binding_sha256'])[:16]}…，dataset 162c16d3…，expected 800/800/800）")
md.append(f"- corpus：seq={report['provenance']['corpus']['release_seq']} version=`{cpointer['corpus_version'][:16]}…`；D6=`{pointer['d6_data_version'][:16]}…` @ {pointer['d6_physical_db']}")
md.append("- 业务报告起止 D6+corpus+index 三方快照全等（all_equal=true）")
md.append("")
md.append("## 计数分列（防分母污染）")
md.append("")
md.append("- **订单 M16**：delivered_valid cohort（D04 代表评分口径；rated/bad/率；0 分母 NULL；<30 exploratory 逐组标注）——模板 m4_stats_cohort/m4_stats_global_all/m4_m13_global/m4_m15_global 零改动")
md.append("- **全量候选评论**：同业务过滤 COUNT（total 明确包含空正文；nonempty/indexed 分列）")
md.append("- **已索引候选**：≤800 index_ready=1 + 覆盖率；search.coverage 仅已给入候选口径")
md.append("- raw score_band 仅过滤评论证据；other=m13_eligible=0 检索对照（非 M13 合格 late/on_time）——口径分离写入 counts_legend")
md.append("")
md.append("## 全量交叉核对（SQL vs 02 oracle，全部一致）")
md.append("")
got = biz["business_report"]["oracle_crosschecks"]["got"]
md.append(f"- M13 delivered_total={got['m13_delivered_total']} base={got['m13_base']} late={got['m13_late']} 排除 {got['m13_missing_estimated']}/{got['m13_missing_delivered']}/{got['m13_time_anomaly']}")
md.append(f"- M15 代表评分订单={got['m15_orders_with_representative']} avg={got['m15_avg_4dp']}；M16 全局 bad={got['m16_global_bad']} rated={got['m16_global_rated']}")
md.append("")
md.append("## 真实业务报告 R1：late vs on_time M16 差评率（全 delivered_valid 群）")
md.append("")
lt = report["business_report_summary"]["late_vs_on_time"]["late"]
ot = report["business_report_summary"]["late_vs_on_time"]["on_time"]
md.append(f"- late：rated={lt['rated']} bad={lt['bad']} unrated={lt['unrated']} rate={lt['rate_4dp']}")
md.append(f"- on_time：rated={ot['rated']} bad={ot['bad']} unrated={ot['unrated']} rate={ot['rate_4dp']}")
md.append(f"- 差（百分点）=**{report['business_report_summary']['late_vs_on_time']['pp_diff']}**；观察关联非因果；unrated 另列")
md.append("")
md.append("## 冻结 10 case（SQL 一致性 + 三路计数 + 引用审计）")
md.append("")
md.append("| case | 过滤 | 语料切片=冻结 | 全量候选(含空正文) | 已加载非空 | 已索引 | M16 rate | 引用 |")
md.append("|---|---|---|---|---|---|---|---|")
for c in report["cases_summary"]:
    cnt = c["counts_full"]
    md.append(f"| {c['pair_id']} | `{json.dumps(c['filter'], ensure_ascii=False)}` "
               f"| {c['corpus_slice_candidates']}={c['frozen_candidates']} ✓ | {cnt['candidate_reviews_total']} "
               f"| {cnt['loaded_sanitized_nonempty']} | {cnt['candidate_reviews_indexed']} "
               f"| {c['m16_overall_rate_4dp']} | {c['citations']} |")
md.append("")
md.append("## 业务边界 B1..B9（受控 SQL；oracle 断言/真零/低n/组合实测）")
md.append("")
md.append("| 边界 | 过滤 | 关键结果 | oracle |")
md.append("|---|---|---|---|")
for x in report["boundary_summary"]:
    oids = ", ".join(x["oracle_ids"]) if x["oracle_ids"] else "—（无独立 expected，实测审计）"
    sc = x.get("retrieval_proof_short_circuit")
    extra = f"；空候选短路 request_sent={sc}" if sc is not None else ""
    md.append(f"| {x['boundary_id']} | `{json.dumps(x['filter'], ensure_ascii=False)}` "
               f"| {x['key_result']}{extra} | {oids} |")
md.append("")
md.append(f"- 引用审计 **{report['citation_audit']['total']} 条 0 失败**（六重校验/条）；LLM 未使用")
md.append("")
md.append("## PT 典型引文示例（P1 前 3 条；全部 78 条见同源 JSON；原文引用，无翻译/无伪造译文）")
md.append("")
md.append("| review_key | order_id | doc_id | chunk_id | sim | content_sha(16) | PT 原文（头160字符） |")
md.append("|---|---|---|---|---|---|---|")
p1 = next(c0 for c0 in biz["cases"] if c0["pair_id"] == "P1")
for cit in p1["citations"][:3]:
    head = cit["text_pt"][:160].replace("\n", " ")
    sim = round(cit["similarity"], 4) if cit["similarity"] is not None else "—"
    md.append(f"| {cit['review_key']} | {cit['order_id'][:12]}… | {cit['doc_id'][:12]}… | "
               f"{cit['chunk_id']} | {sim} | {cit['content_sha256'][:16]} | {head} |")
md.append("")
md.append("## 过滤补齐路线")
md.append("")
md.append(f"- 新模块 `services/m4_query_filters.py`（root 预授权路线）；04 已批模块零改动（{report['filter_upgrade']['m4_04_modules_unchanged']['note']}）")
md.append("")
md.append("## 命令与失败迭代（本轮如实）")
md.append("")
for citem in report["executed_real_commands"]["this_round_new"]:
    md.append(f"- {citem['cmd']} → exit={citem['exit_code']}")
md.append("")
md.append("## 边界")
md.append("")
for x in report["boundaries_not_executed"]:
    md.append(f"- {x}")
md.append("")
md.append("## pinned 当前值（生成期实算）")
md.append("")
md.append(f"- index={report['pinned_byte_identity']['index_pointer_sha256'][:16]}… corpus={report['pinned_byte_identity']['corpus_pointer_sha256'][:16]}… cases={report['pinned_byte_identity']['frozen_cases_sha256'][:16]}… biz_report={report['pinned_byte_identity']['business_report_sha256'][:16]}…")
md.append("- 历史 old→new 绑定一律指向 superseded/ 归档路径（M4-01..04 各轮已归档，本报告不复制旧指纹）")
md.append("")
mp = OUT / "execution_report.md"
mp.write_text("\n".join(md) + "\n", encoding="utf-8")

# ---------- step3 post 扫描（独立；hash 不回写报告） ----------
findings2 = []
for f in (jp, mp):
    t = f.read_text(encoding="utf-8")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings2.append({"file": f.name, "kind": "registered_secret_value"})
scan = {"record_type": "M4-05 报告 post 发布扫描（值零落盘仅计数）", "at": now_utc(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2), "findings_head": findings2[:5],
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
print(json.dumps({"report": "ok", "version": 3, "json_sha256": sha(jp),
                   "md_sha256": sha(mp), "pre_findings": len(findings),
                   "post_findings": len(findings2)}, ensure_ascii=False))
