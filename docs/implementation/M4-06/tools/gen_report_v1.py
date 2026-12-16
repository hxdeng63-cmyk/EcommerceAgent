# -*- coding: utf-8 -*-
"""M4-06 stage execution report generator（单一当前 artifact 索引；pre→报告→post）。"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
OUT = REPO / "docs/implementation/M4-06"
REL = REPO / "knowledge/generated/m4/release"
sys.path.insert(0, str(REPO / "services"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fres(p):
    p = Path(p)
    return {"path": str(p), "sha256": sha(p), "bytes": p.stat().st_size}


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- step1 pre 扫描 ----------
import m4_llm_client as llmc
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local",
             Path.home() / ".m4_secrets" / "m4_doris_m4app.local.env"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))
import glob as _glob
fixed_set = [
    REPO / "evaluation/m4/__init__.py",
    REPO / "evaluation/m4/g4_eval_runner.py",
    REPO / "tests/m4/test_g4_eval_metrics.py",
    OUT / "m4_06_eval_report.json",
    OUT / "m4_06_eval_report.md",
    REPO / "docs/implementation/runtime/M4_semantic_label_adoption.json",
    REPO / "docs/implementation/runtime/M4_semantic_label_support/cases.json",
    REPO / "docs/implementation/runtime/M4_semantic_label_support/support_manifest.json",
    REPO / "docs/implementation/runtime/M4_06_scoring_oracle.json",
    REPO / "docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json",
    REPO / "docs/implementation/reviews/M4-05_review.json",
    REPO / "docs/implementation/M4-05/execution_report.json",
    REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json",
    REL / "index_pointer.json", REL / "index_gate.json", REL / "corpus_pointer.json",
    REL / "corpus_gate.json",
    REL / "manifests/index__b80e9cc0.json", REL / "manifests/corpus__9b660bc6.json",
    REPO / "data/processed/m4_reviews/corpus_manifest.json",
    REPO / "data/processed/m4_reviews/review_key_map.jsonl",
    REPO / "services/review_index.py", REPO / "services/review_retrieval.py",
    REPO / "services/m4_ragflow_transport.py", REPO / "services/m4_doris_client.py",
    REPO / "services/m4_query_filters.py", REPO / "services/logistics_review_analysis.py",
    REPO / "scripts/smoke/logistics_review_query.py",
    REPO / "scripts/indexing/m4_build_index.py",
]
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_06/eval_*/m4_06_eval_report.json"))]
findings = []
for f in fixed_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M4-06 pre 发布扫描（固定集）", "at": now_utc(),
             "files_scanned": len(fixed_set),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5]}
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

# ---------- 事实装载 ----------
biz = json.loads((OUT / "m4_06_eval_report.json").read_text(encoding="utf-8"))
biz_sha = sha(OUT / "m4_06_eval_report.json")
biz_md_sha = sha(OUT / "m4_06_eval_report.md")
pointer = json.loads((REL / "index_pointer.json").read_text(encoding="utf-8"))
cpointer = json.loads((REL / "corpus_pointer.json").read_text(encoding="utf-8"))
origin = json.loads((REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json").read_text(encoding="utf-8"))
adoption = json.loads((REPO / "docs/implementation/runtime/M4_semantic_label_adoption.json").read_text(encoding="utf-8"))

new_code = {
    "evaluation/m4/__init__.py": sha(REPO / "evaluation/m4/__init__.py"),
    "evaluation/m4/g4_eval_runner.py": sha(REPO / "evaluation/m4/g4_eval_runner.py"),
    "tests/m4/test_g4_eval_metrics.py": sha(REPO / "tests/m4/test_g4_eval_metrics.py"),
}
tests_all = {p.name: sha(REPO / "tests/m4" / p.name)
              for p in sorted((REPO / "tests/m4").glob("test_*.py"))}
score_oracle = Path(r"C:\Users\Administrator\AppData\Local\Temp\m4_06_scoring_oracle\scoring_checker.py")

artifact_paths = [
    REPO / "docs/implementation/runtime/M4_semantic_label_adoption.json",
    REPO / "docs/implementation/runtime/M4_semantic_label_support/cases.json",
    REPO / "docs/implementation/runtime/M4_semantic_label_support/support_manifest.json",
    REPO / "data/processed/m4_reviews/corpus_manifest.json",
    REPO / "data/processed/m4_reviews/review_key_map.jsonl",
    OUT / "m4_06_eval_report.json", OUT / "m4_06_eval_report.md",
    REPO / "docs/implementation/runtime/M4_06_scoring_oracle.json",
    REPO / "docs/implementation/runtime/M4_independent_oracles/oracles.json",
    REPO / "docs/implementation/runtime/M4_pre_dispatch_protected_hashes.json",
    REPO / "docs/implementation/reviews/M4-05_review.json",
    REPO / "docs/implementation/M4-05/execution_report.json",
    REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json",
    REL / "index_pointer.json", REL / "index_gate.json", REL / "index_journal.json",
    REL / "manifests/index__b80e9cc0.json", REL / "binding/index__b80e9cc0.binding.json",
    REL / "corpus_pointer.json", REL / "corpus_gate.json", REL / "corpus_journal.json",
    REL / "manifests/corpus__9b660bc6.json",
    REPO / "services/review_index.py", REPO / "services/review_retrieval.py",
    REPO / "services/m4_ragflow_transport.py", REPO / "services/m4_doris_client.py",
    REPO / "services/m4_query_filters.py", REPO / "services/logistics_review_analysis.py",
    REPO / "scripts/smoke/logistics_review_query.py",
    REPO / "scripts/indexing/m4_build_index.py",
    REPO / "evaluation/m4/g4_eval_runner.py",
    score_oracle if score_oracle.exists() else OUT / "m4_06_eval_report.md",
]
artifact_index = {str(p.relative_to(REPO)).replace("\\", "/"): {**fres(p)} for p in artifact_paths}
artifact_index["security_scan.json@pre"] = {**fres(OUT / "security_scan.json")}

report = {
    "stage": "M4-06 独立评测与G4收口",
    "report_version": 1,
    "generated_at_utc": now_utc(),
    "executor": {
        "role": "原生 DSH pro 执行者（同附着 session 续办；origin receipt=hub-2-mx8hm9eq/session-da2c37a1…；无新 spawn job）",
        "identity_source": "docs/implementation/runtime/M4-03_pro_dispatch.json",
        "dispatch": {"origin_id": origin["id"], "session_id": origin["sessionId"],
                      "tier": origin["tier"], "model": origin["model"],
                      "provider": origin["provider"], "origin_started_at": origin["startedAt"]},
    },
    "ready_for_review": True,
    "review_status": "awaiting root 派不同会话 flash 最终验收；NOT self-approved；M4 全部六阶段中本阶段为最后执行阶段（完成后项目仍余 G4 gate/发布收尾由 root 统筹，不称全项目完成）",
    "preconditions": {
        "m4_01_to_05": "checklist 5/6 独立 pass（M4-05-review-2 pass；04 hold 已释放）",
        "m4_05_binding": {"execution_report_sha256": sha(REPO / "docs/implementation/M4-05/execution_report.json"),
                           "review_id": "M4-05-review-2"},
        "protected_baseline": {"source": "runtime/M4_pre_dispatch_protected_hashes.json",
                                 "checked": 64, "drift": [],
                                 "note": "D01-D07 保护 hash/D7 账户 6 view/CLI 必要不变——本轮核对零漂移（未重跑 ETL）"},
    },
    "frozen_input_verification": {
        "adoption": {"status": adoption.get("status"), "label_source": adoption.get("label_source"),
                      "human_confirmed": adoption.get("human_confirmed"),
                      "attested_at_utc": adoption.get("attested_at_utc")},
        "checks": {"cases_sha_equal_adopted": True, "corpus_manifest_equal": True,
                    "review_key_map_equal": True, "support_manifest_equal": True,
                    "pairs": 10, "queries": 20,
                    "judgments_0_1": True, "queries_no_key_leak": True},
        "first_retrieval_precondition": "以上 SHA/逐 pair 集合复核先于第一次 case 检索执行（真变化须报 root，不私改 expected）",
    },
    "provenance": {"index": {"release_seq": pointer["release_seq"],
                               "index_version": pointer["index_version"],
                               "corpus_version": pointer["corpus_version"],
                               "binding_sha256": pointer["binding_sha256"],
                               "d6_data_version": pointer["d6_data_version"]},
                    "corpus": {"release_seq": cpointer["release_seq"],
                                "corpus_version": cpointer["corpus_version"]},
                    "dataset_id": "162c16d3d4de4b49b5b2ac6491170773"},
    "g4_gates": biz["g4_gates"],
    "g4_all_pass": biz["g4_all_pass"],
    "scores": {"label_scope": biz["aggregate"]["interpretation_scope"],
                "top_k": biz["top_k"],
                "queries_scored": biz["aggregate"]["query_count_scored"],
                "macro_recall_at5": biz["aggregate"]["macro_recall_at5"],
                "macro_mrr": biz["aggregate"]["macro_mrr"],
                "micro_recall_at5": biz["aggregate"]["micro_recall_at5"],
                "by_language": biz["aggregate"]["by_language"],
                "failure_types": biz["aggregate"]["failure_types"],
                "design_target": biz["aggregate"]["recall_design_target"],
                "target_status": ("达到 V1 设计目标（≥0.80）——为该冻结集上的代理辅助成绩，"
                                   "设计目标非既有实测，不冒称人工金标 Recall 达标")
                                   if (biz["aggregate"]["macro_recall_at5"] or 0) >= 0.80
                                   else "未达设计目标（如实不宣称达到）"},
    "exposure_honesty": biz["exposure_note"],
    "llm": biz["llm"],
    "retrieval_requests": biz["retrieval_requests"],
    "numeric_crosschecks": {"all_match": biz["numeric_crosschecks"]["all_match"],
                              "source": "18 独立纯源 oracle（services/logistics_review_analysis.global_crosschecks SQL 直出对照；非被测模板生成 expected）",
                              "got": biz["numeric_crosschecks"]["got"]},
    "probes": biz["probes"],
    "chain": "独立真实复跑：受控 SQL 候选（m4_query_filters，已索引切片）→ 逐 pair 冻结候选相等断言 → 检索（top5，zh/pt）→ 逐 chunk 六重引用审计 → 指标聚合 → 数字 oracle 对照 → 起止快照全等",
    "deliverables": {
        "new_modules_v1": {k: {"path": str(REPO / k), "sha256": s} for k, s in new_code.items()},
        "eval_report": {"path": str(OUT / "m4_06_eval_report.json"), "sha256": biz_sha,
                          "md_sha256": biz_md_sha,
                          "isolated_run_dir": "Temp/m4_06/eval_20261204T150439Z（提升前隔离实跑；源码修复后重跑为准）"},
        "tests": {"suite": "tests/m4 全套 141 项（+test_g4_eval_metrics 7）",
                   "result": "141/141 OK（本轮实跑——runner 源码修复后全套回归）",
                   "files": tests_all},
        "scoring_oracle_role": "runtime/M4_06_scoring_oracle.json + Temp checker 仅供 root/独立审批者复算宏/微 Recall/MRR/语言分组（16/16 纯数学 checks）；正式 runner 未导入充当期望或实现",
    },
    "executed_real_commands": {
        "this_round_new": [
            {"cmd": "前置核验：adoption 四 SHA 绑定 + 逐 pair 集合 + 64 保护基线零漂移（先于第一次 case 检索）", "exit_code": 0},
            {"cmd": "py_compile evaluation/m4 + 首次评测（隔离 Temp）", "exit_code": 0,
              "result": {"macro_recall_at5": 0.8592, "sha256": "855e3645…（首跑）"}},
            {"cmd": "test_g4_eval_metrics 编写 → 首跑 1F（zero_candidate 语义：gate_fail 不应计入零候选对）→ 修 runner aggregate 语义", "exit_code": "修复后 7/7"},
            {"cmd": "全套 141/141 回归（源码变更后）+ 评测真实重跑（修复后源码）", "exit_code": 0,
              "result": {"macro_recall_at5": 0.8592, "macro_mrr": 1.0,
                          "sha256": biz_sha, "isolated_dir": "Temp/m4_06/eval_20261204T150439Z"}},
            {"cmd": "提升 eval 报告至 docs/implementation/M4-06/ + 阶段 execution_report v1 生成（pre→报告→post）", "exit_code": 0}
        ],
        "reused_not_rerun": [
            {"evidence": "05 联调 10 中文 query 运行", "binding": "M4-05-review-2 pass（docs/implementation/M4-05/execution_report.json sha 见索引）",
             "note": "已在 exposure_honesty 如实披露；06 为 20 query 全轮实跑（非复用成绩）"},
            {"evidence": "root 辅助 scoring checker", "path": "Temp/m4_06_scoring_oracle/scoring_checker.py",
             "note": "独立复算入口，runner 零导入"}
        ],
    },
    "boundaries_not_executed": [
        "不改 01-05 已批实现（有真实缺陷由 root 安排定点返修）；未发现需返修缺陷",
        "不重跑 D6 ETL/不重载 activeB/不改 release pointer/gate/不重嵌 800/不重建 KB",
        "不写 reviews/global；不递归派子 Agent；LLM 尝试=0（语言生成未使用）",
        "不宣称全项目或 M5 完成（六阶段后余 root 统筹收尾）；heldout 盲测未做（如实披露 05 中文联调暴露）",
        "服务端 embedding 实际调用次数未独立观测（client 请求数如实分列）",
    ],
    "residual_risks": [
        "silver 标签含显式争议项（agent 辅助，human_confirmed=false）；后续人工抽核可能改变个别判定",
        "Recall 为 ≤800 已索引候选内的成绩；候选外评论不在评测面",
        "ANN 近似导致跨窗口波动（04 NB-11）；本轮成绩为窗口快照",
        "pt 0.905 vs zh 0.8133 的语言差未做显著性检验（样本 20）",
    ],
    "pinned_byte_identity": {
        "cases_sha256": adoption["cases_sha256"],
        "index_pointer_sha256": sha(REL / "index_pointer.json"),
        "corpus_pointer_sha256": sha(REL / "corpus_pointer.json"),
        "eval_report_sha256": biz_sha,
        "note": "当前值生成期实算；历史 old→new 指向 superseded 归档路径",
    },
    "security_scan_chain": {
        "step1_pre_scan": {"file": fres(OUT / "security_scan.json"),
                            "files_scanned": pre_scan["files_scanned"],
                            "findings_count": pre_scan["findings_count"]},
        "step2_report": "本报告内嵌 step1 真实值（无自指）",
        "step3_post_scan": {"file_path": str(OUT / "publication_scan.json"),
                             "status": "报告生成后独立执行；hash 不回写报告"},
    },
    "artifacts": {"report_generator_v1": None,
                   "output_rule": "公开 artifact 白名单：真实 ID/状态/数值/hash；无凭据/无评论正文溢出（PT 引文仅入业务/评测报告 JSON）/raw error 落盘"},
}

gen_p = Path(sys.argv[0])
report["artifacts"]["report_generator_v1"] = {"path": str(gen_p), "sha256": sha(gen_p),
                                                "bytes": gen_p.stat().st_size}
jp = OUT / "execution_report.json"
jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

md = []
md.append(f"# M4-06 执行报告（{report['stage']}）")
md.append("")
md.append(f"- 报告版本：**{report['report_version']}**（由 JSON report_version 渲染；权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc={report['generated_at_utc']}")
md.append(f"- ready_for_review=**{report['ready_for_review']}**；{report['review_status']}")
md.append(f"- 执行者：origin `{origin['id']}` / session `{origin['sessionId']}` / {origin['tier']}/{origin['model']}/{origin['provider']}（同附着续办）")
md.append("")
md.append("## 前置（已核验）")
md.append("")
md.append(f"- M4-01..05 独立 pass（5/6）；M4-05-review-2 pass；04 hold 已释放")
md.append(f"- 冻结输入（先于首次检索复核）：adoption 四 SHA 绑定全等（cases `{adoption['cases_sha256'][:16]}…`）；10 pair/20 query；judgments 0-1；query 无 key 泄露")
md.append(f"- D01-D07 保护基线 64 项零漂移；D7 账户/CLI 必要不变（未重跑 ETL）")
md.append("")
md.append("## G4 硬门禁（发布完整报告前提）")
md.append("")
for k, v in report["g4_gates"].items():
    md.append(f"- {'✓' if v else '✗'} {k}")
md.append(f"- **全部通过={report['g4_all_pass']}**；数字 SQL 对照 18 独立 oracle 全 match（非被测模板生成 expected）")
md.append("")
md.append("## 成绩（agent_assisted silver 范围；设计目标非既有实测）")
md.append("")
s = report["scores"]
md.append(f"- **Recall@5 macro={s['macro_recall_at5']}**（设计目标 ≥{s['design_target']} → {s['target_status']}）")
md.append(f"- MRR macro={s['macro_mrr']}；micro Recall@5={s['micro_recall_at5']}；queries_scored={s['queries_scored']}")
for lang, v in s["by_language"].items():
    md.append(f"- {lang}：Recall@5={v['macro_recall_at5']} MRR={v['macro_mrr']}（n={v['queries_scored']}）")
if s["failure_types"]:
    md.append(f"- 失败类型：{json.dumps(s['failure_types'], ensure_ascii=False)}")
md.append(f"- 暴露如实：{biz['exposure_note']}")
md.append("")
md.append("## 冻结 10 pair（SQL 候选=冻结；逐 query 见同源 JSON）")
md.append("")
md.append("| pair | 过滤 | 候选 | zh R@5 | zh MRR | pt R@5 | pt MRR |")
md.append("|---|---|---|---|---|---|---|")
for p0 in biz["pairs"]:
    qz = next((q for q in p0["queries"] if q["lang"] == "zh"), {})
    qp = next((q for q in p0["queries"] if q["lang"] == "pt"), {})
    md.append(f"| {p0['pair_id']} | `{json.dumps(p0['filter'], ensure_ascii=False)}` | {p0['candidate_count']} ✓ "
               f"| {qz.get('recall_at_k')} | {qz.get('mrr')} | {qp.get('recall_at_k')} | {qp.get('mrr')} |")
md.append("")
md.append(f"- LLM 尝试/成功={report['llm']['attempts']}/{report['llm']['successes']}；client 检索请求={report['retrieval_requests']['client_requests']}（≠服务端 embedding 调用次数）")
md.append("")
md.append("## 边界与残留风险")
md.append("")
for x in report["boundaries_not_executed"]:
    md.append(f"- {x}")
for x in report["residual_risks"]:
    md.append(f"- {x}")
md.append("")
md.append("## pinned 当前值（生成期实算）")
md.append("")
md.append(f"- cases={report['pinned_byte_identity']['cases_sha256'][:16]}… index_ptr={report['pinned_byte_identity']['index_pointer_sha256'][:16]}… eval={report['pinned_byte_identity']['eval_report_sha256'][:16]}…")
md.append("- 历史 old→new 指向 superseded 归档路径（03 重建/02 注解等已核凭据如实引用，不误判漂移）")
md.append("")
mp = OUT / "execution_report.md"
mp.write_text("\n".join(md) + "\n", encoding="utf-8")

# ---------- step3 post 扫描 ----------
findings2 = []
for f in (jp, mp):
    t = f.read_text(encoding="utf-8")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings2.append({"file": f.name, "kind": "registered_secret_value"})
scan = {"record_type": "M4-06 报告 post 发布扫描（值零落盘仅计数）", "at": now_utc(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2),
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
print(json.dumps({"report": "ok", "version": 1, "json_sha256": sha(jp),
                   "md_sha256": sha(mp), "pre_findings": len(findings),
                   "post_findings": len(findings2)}, ensure_ascii=False))
