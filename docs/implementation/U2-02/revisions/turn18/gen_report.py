# -*- coding: utf-8 -*-
"""gen_report.py — 结构化生成 U2-02 rev6 execution_report.json/md（turn18）。"""
import hashlib
import json
import os
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
U2 = os.path.join(REPO, "docs", "implementation", "U2-02")


def sha(rel):
    h = hashlib.sha256()
    with open(os.path.join(REPO, rel), "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

TREES = [
    "output/unified/u2_ce03_20261210T162806",
    "output/unified/u2_ce03_20261210T163300",
    "output/unified/u2_ce03_20261210T164500",
    "output/unified/u2_ce03_20261210T165200",
    "output/unified/u2_ce03_r2_20261210T170600",
    "output/unified/u2_ce03_r3_20261210T172700",
    "output/unified/u2_ce03_r6_20261210T181000",
    "output/unified/u2_ce03_r6_20261210T181200",
]
ANNOTATIONS = {
    TREES[0]: "B13套件1（首轮真实；guard_response被router剥除+数值面过宽时代）",
    TREES[1]: "B13套件2（数值面收窄+guard.core_numbers后；HTTP行缺category时代）",
    TREES[2]: "B13套件3（B15曾漏计的独立真实套件；与163300同代同3失败run-record）",
    TREES[3]: "B13最终套件（category身份修复后6/6绿）",
    TREES[4]: "B14 rev2套件（B1四负控修复后6/6绿）",
    TREES[5]: "B15 rev3套件（期间绑定/root四缺陷修复后8/8绿，含MT01两轮）",
    TREES[6]: "rev6首跑（3轮；projection元数据缺months_bound字段1项检查失败→runtime补字段）",
    TREES[7]: "rev6复跑（3轮全过；最终代码态）",
}

audit = json.load(open(os.path.join(REPO, "docs/implementation/U2-02/probes/evidence/tree_audit_rev4.json"), encoding="utf-8"))

changed = [
    {"path": "services/unified_fact_guard.py", "sha256": sha("services/unified_fact_guard.py"), "kind": "production_source",
     "evolution": {"old_sha256_b17": "df870757cd606f389c393b10fcf875fdb374b74d05dfef0df898c8f857608a37",
                    "new_sha256": sha("services/unified_fact_guard.py"),
                    "change": "U2-02-R3（root实锤修复）：品类行时期=SHA绑定report自身stats.monthly.fixed_params排序月列表（含重复值，a/b对应原冻结模板先a后b执行顺序）×品类执行块序号（basis=report_params_exec_order）；删除对未SHA绑定plan.json/目录key的读取（plan缺失/损坏/被改key均不影响report事实期）；参数缺失/不足/与块数不对应→PERIOD_UNVERIFIABLE诚实拒绝，绝不回退整体最大月份假装验证OK。category身份/单位列绑定/×100纪律/SHA/child/filters/概览行ym绑定全部保持"}},
    {"path": "services/unified_report_projection.py", "sha256": sha("services/unified_report_projection.py"), "kind": "production_source",
     "evolution": {"old_sha256_b17": "69dab4be6307efa860578d04d80947d37b8fd21664bda94165d88fca5022c4b5",
                    "new_sha256": sha("services/unified_report_projection.py"),
                    "change": "月份绑定改用fixed_params排序列表（含重复值，a=b双块正确绑June）；删除值匹配猜月分支（块数≠参数数→不绑定如实缺失）；冗余同参数执行块按月取首块并如实计数（duplicate_category_execs_skipped）"}},
    {"path": "services/unified_runtime.py", "sha256": sha("services/unified_runtime.py"), "kind": "production_source",
     "evolution": {"old_sha256_b17": "4468e22da21b66757d7656262c7d2fbfeeace6438dd8a4bcb07bce72ecf00a8f",
                    "new_sha256": sha("services/unified_runtime.py"),
                    "change": "category_projection审计面补months_bound字段（rev6首跑暴露的元数据缺口）"}},
    {"path": "agent/unified/context.py", "sha256": sha("agent/unified/context.py"), "kind": "source6_unchanged_this_round",
     "note": "rev3字节5c4a53d0…零变"},
    {"path": "services/unified_response.py", "sha256": sha("services/unified_response.py"), "kind": "source6_unchanged_this_round",
     "note": "B14字节83e3e8c9…零变"},
    {"path": "agent/unified/catalog_ext.py", "sha256": sha("agent/unified/catalog_ext.py"), "kind": "source6_unchanged_this_round",
     "note": "B13字节5ea0c8e1…零变"},
    {"path": "services/unified_commerce_adapter.py", "sha256": sha("services/unified_commerce_adapter.py"), "kind": "unchanged_authorized",
     "note": "e8ffd892…保持"},
    {"path": "agent/unified/conversation.py", "sha256": sha("agent/unified/conversation.py"), "kind": "unchanged_prior_stage",
     "note": "U2-01产物f49213dd…保持"},
    {"path": "docs/implementation/U2-02/probes/probe_u2_02_rev6_missing_plan.py", "sha256": sha("docs/implementation/U2-02/probes/probe_u2_02_rev6_missing_plan.py"), "kind": "new_probe"},
    {"path": "docs/implementation/U2-02/probes/probe_u2_02_rev6_real.py", "sha256": sha("docs/implementation/U2-02/probes/probe_u2_02_rev6_real.py"), "kind": "new_probe"},
    {"path": "docs/implementation/U2-02/probes/audit_trees_rev4.py", "sha256": sha("docs/implementation/U2-02/probes/audit_trees_rev4.py"), "kind": "audit_probe_evolved_rev6"},
    {"path": "docs/implementation/U2-02/probes/evidence/rev6_missing_plan_result.json", "sha256": sha("docs/implementation/U2-02/probes/evidence/rev6_missing_plan_result.json"), "kind": "evidence"},
    {"path": "docs/implementation/U2-02/probes/evidence/rev6_tree_manifest.json", "sha256": sha("docs/implementation/U2-02/probes/evidence/rev6_tree_manifest.json"), "kind": "evidence_tree_index"},
    {"path": "docs/implementation/U2-02/probes/evidence/rev6_all_trees_manifest.json", "sha256": sha("docs/implementation/U2-02/probes/evidence/rev6_all_trees_manifest.json"), "kind": "evidence_tree_index"},
    {"path": "docs/implementation/U2-02/probes/evidence/tree_audit_rev4.json", "sha256": sha("docs/implementation/U2-02/probes/evidence/tree_audit_rev4.json"), "kind": "evidence_audit_rev6_bytes"},
    {"path": "docs/implementation/U2-02/probes/evidence/real_r6/rev6_minimal_real.json", "sha256": sha("docs/implementation/U2-02/probes/evidence/real_r6/rev6_minimal_real.json"), "kind": "evidence_real"},
    {"path": "docs/implementation/U2-02/revisions/turn17/execution_report.json", "sha256": sha("docs/implementation/U2-02/revisions/turn17/execution_report.json"), "kind": "archive_b17_rev5"},
    {"path": "docs/implementation/U2-02/revisions/turn17/execution_report.md", "sha256": sha("docs/implementation/U2-02/revisions/turn17/execution_report.md"), "kind": "archive_b17_rev5"},
    {"path": "docs/implementation/U2-02/revisions/turn17/tree_audit_rev4.json", "sha256": sha("docs/implementation/U2-02/revisions/turn17/tree_audit_rev4.json"), "kind": "archive_b17_rev5_audit"},
    {"path": "docs/implementation/U2-02/revisions/turn17/gen_report.py", "sha256": sha("docs/implementation/U2-02/revisions/turn17/gen_report.py"), "kind": "archive_b17_rev5_generator"},
    {"path": "docs/implementation/U2-02/revisions/turn17/audit_trees_rev4.py", "sha256": sha("docs/implementation/U2-02/revisions/turn17/audit_trees_rev4.py"), "kind": "archive_b17_rev5_audit_script"},
    {"path": "docs/implementation/U2-02/revisions/turn16/execution_report.json", "sha256": sha("docs/implementation/U2-02/revisions/turn16/execution_report.json"), "kind": "archive_b16_rev4"},
    {"path": "docs/implementation/U2-02/gen_report.py", "sha256": sha("docs/implementation/U2-02/gen_report.py"), "kind": "report_generator"},
    {"path": "docs/implementation/U2-02/execution_report.json", "sha256": None, "self": True, "kind": "current_report"},
    {"path": "docs/implementation/U2-02/execution_report.md", "sha256": None, "self": True, "kind": "current_report_pair"},
]

fingerprint_paths = [
    "services/unified_fact_guard.py", "services/unified_report_projection.py",
    "services/unified_runtime.py", "agent/unified/context.py",
    "services/unified_response.py", "agent/unified/catalog_ext.py",
    "services/unified_commerce_adapter.py", "agent/unified/conversation.py",
    "evaluation/unified/score_u1_07.py", "evaluation/unified/cases/cases.json",
    "docs/implementation/reviews/U2-02-review-1.json",
    "docs/implementation/runtime/U2-02_root_pair_regression_observation.json",
    "docs/implementation/runtime/U2-02_root_missing_plan_period_observation.json",
    "docs/implementation/runtime/u2_status.json",
    "docs/implementation/U2-02/probes/evidence/rev6_missing_plan_result.json",
    "docs/implementation/U2-02/probes/evidence/rev6_all_trees_manifest.json",
]
fingerprints = {p: sha(p) for p in fingerprint_paths}

per_tree = []
for t in audit["trees"]:
    failing_runs = {k: {"failed_checks": v["run_check_failures"]}
                     for k, v in t["records"].items()
                     if isinstance(v, dict) and v.get("run_check_failures")}
    per_tree.append({
        "root": t["root"], "annotation": ANNOTATIONS.get(t["root"], ""),
        "file_count": t["file_count"], "turn_records": t["turn_records"],
        "distinct_conversation_ids": t["distinct_conversation_ids"],
        "records": {k: {"conversation_ids": v.get("conversation_ids"),
                         "conversation_id_top": v.get("conversation_id_top"),
                         "turn_count": v.get("turn_count"),
                         "http_status": v.get("http_status"),
                         "task_ids": v.get("task_ids"), "states": v.get("states")}
                     for k, v in t["records"].items() if isinstance(v, dict) and "turn_count" in v},
        "failing_run_records": failing_runs,
        "failing_run_record_count": len(failing_runs),
    })

report = {
    "stage": "U2-02",
    "revision": "rev6",
    "stage_title": "CE-03品类贡献与期间绑定（rev6：report自身参数权威修复缺plan回退漏洞）",
    "record_type": "U2-02 rev6 execution report（非自审批；交同一原nativeFlash C实际22回合review3独立复审）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 18,
    "executor": {"role": "支持B转U2-02记录实施者（原生DSH-pro）", "session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
                  "actual_execution_turn": 18, "prev_closed_turn": 17, "self_approval": False},
    "c22_context": {"c21": "turn21技术pass（02b1a264…）但针对B15代码版本；其证据按原SHA保留，不冒称已验证本次改后source",
                     "root_observation": "runtime/U2-02_root_missing_plan_period_observation.json（实锤：缺plan副本上May事实声明May被拒、声明June反OK=basis回退最大月）",
                     "root_precheck_rev5": "runtime/U2-02_root_rev4_conversation_count_observation.json（31会话，已在rev5修正）"},
    "blocking_closure": {
        "missing_plan_period_authority": {
            "root_evidence": "May品类119364.98@exec1声明May→PERIOD_TAMPERED；声明June→OK（basis=report_effective）",
            "fix": "verify_fact品类行时期改为SHA绑定report自身fixed_params排序月列表（含重复值）×品类执行块序号（report_params_exec_order，对应原冻结Graph/SQL先a后b固定顺序）；不再读未SHA绑定plan.json/目录key；不可derive→PERIOD_UNVERIFIABLE（绝不回退最大月）",
            "closure_evidence": [
                "A（root同fixture缺plan）：May声明May→OK（新basis）；May声明June→PERIOD_TAMPERED；June块双向正确",
                "B（坏plan.json字节）：May事实仍OK/冒标仍拒（plan不再参与period）",
                "C（plan key被改compare_2018_06_07）：May仍OK/June冒标仍拒——未知/被改目录key不影响report事实期",
                "D（合成fixture，标注）：fixed_params缺失/不完整（块数不对应）→PERIOD_UNVERIFIABLE",
                "三形态投影逐月绑定守恒：a=b六月65行==856077.86、05/06（977544.69+856077.86）、06/07（856077.86+867953.46），全refs验真；无值匹配猜月",
                "B1四负控（15/15）+旧投影（20/20）+rev3（25/25）全保持；概览行ym绑定不变"],
            "evidence": "docs/implementation/U2-02/probes/evidence/rev6_missing_plan_result.json"
        }
    },
    "scope_compliance": {"writes": ["services/unified_fact_guard.py", "services/unified_report_projection.py", "services/unified_runtime.py（仅审计字段）", "docs/implementation/U2-02/"],
                          "source6": "context/response/catalog_ext字节零变（adapter/conversation亦零变）；全部改动在既有六授权+投影helper范围内",
                          "frozen_untouched": "645/Graph/SQL模板/冻结case/scorer/旧签名报告审批零改动；不进03",
                          "raw_evidence": "591文件（8树）逐件SHA入rev6_all_trees_manifest.json；原511字节零改；Temp/u2_root fixture原字节未动",
                          "business_calls": "仅rev6最小真实回归（CE03单月×1+MT01两轮；两棵树=首跑+复跑如实计入）",
                          "services": "仅自有8774启停（healthz+监听pid双核；未job_kill启动树；收尾pid gone/8774 free/8772 pid 6624不变）"},
    "checks": [
        {"check": "missing_plan_authority_probe", "result": "pass", "detail": "14/14：A缺plan（May OK新basis/冒标拒/June双向）/B坏plan/C错key/D合成unverifiable+三形态投影逐月守恒（a=b/05-06/06-07）", "evidence": "probes/evidence/rev6_missing_plan_result.json"},
        {"check": "prior_probe_regressions", "result": "pass", "detail": "rev2负控15/15+投影20/20+rev3配对25/25全保持（B1身份单位保护/行ym绑定/范围诚实未回退）"},
        {"check": "rev6_minimal_real", "result": "pass", "detail": "CE03单月×1+MT01两轮（真实glm-5.4+Doris，自有8774）：逐条公开FactRef核对period与来源行/报告a/b执行序；两棵树如实保留——T181000首跑1项检查失败（projection审计面缺months_bound字段→runtime补字段）T181200复跑全过", "denominator": {"attempted": 6, "passed": 6, "iterations": "首跑失败1项（元数据字段缺口）→修复→复跑pass；全部turn计入"}, "evidence": "probes/evidence/real_r6/rev6_minimal_real.json"},
        {"check": "six_tree_audit_extended", "result": "pass", "detail": "8树44 turn-record/35独立会话（ce03顶层18+其余17含rev6新增4）；591文件逐件SHA合并manifest"},
        {"check": "u2_gate_baseline", "result": "pass", "detail": "exit 0（stdout留盘u2_gate_baseline_stdout_rev6.txt，不入changed_files防自指）"},
        {"check": "u2_report_preflight", "result": "pass", "detail": "exit 0（511→591 raw逐件SHA；留盘u2_report_preflight_stdout_rev6.txt）"}
    ],
    "denominator": {
        "per_tree": [{"root": t["root"], "turn_records": t["turn_records"],
                       "distinct_conversation_ids": t["distinct_conversation_ids"],
                       "failing_run_records": t["failing_run_record_count"],
                       "note": ANNOTATIONS.get(t["root"], "")} for t in per_tree],
        "totals": {"trees": 8, "turn_records_total": audit["totals"]["turn_records_total"],
                    "distinct_conversation_ids_total": audit["totals"]["distinct_conversation_ids_total"],
                    "ce03_top_level_named": audit["totals"]["ce03_conversation_ids"],
                    "failing_run_records_by_tree": {"T162806": 4, "T163300": 3, "T164500": 3,
                                                     "T165200": 0, "r2_170600": 0, "r3_172700": 0,
                                                     "r6_181000": 1, "r6_181200": 0}},
        "prior_claims_errata": {"b13_claimed_turns": 18, "b15_claimed_turns": 32, "b16_corrected_turns": 38,
                                 "rev5_corrected_conversations": 31, "rev6_total": 44,
                                 "rev6_conversations": 35},
        "classification": "全部独立真实会话；rev6两树均为真实运行（首跑+复跑），失败不删",
        "business_retries_to_green": "unknown（累计口径维持rev5撤回决定；rev6轮内1次真实失败→修复→复跑如实计入）",
        "rev6_iteration_note": "T181000首跑projection_bound_months失败系runtime审计字段缺口（非period语义缺陷）；补字段后T181200全过；两树均保留"
    },
    "score_semantics": {"frozen_scorer_untouched": "CE03四表达式原样判定；两已知假式继续failed；不改grader/不在runtime读gold", "history_unchanged": "25/32+16/16=41/48、acceptance_pass=false历史不改；非正式48成绩", "c21_evidence_scope": "C21技术27/27针对B15代码版本按SHA保留；本次改后source由本rev6链路验证并交C22"},
    "limitations": [
        "PERIOD_UNVERIFIABLE为新增诚实拒绝码（参数缺失/不足/块数不对应时）；正常a=b/单月/05-06/06-07形态全部可derive",
        "投影同参数冗余执行块按月取首块（a=b双块完全相同查询；首块完整代表当月贡献；冗余块计数入conservation_detail.duplicate_category_execs_skipped）",
        "rev6树record为rev6_minimal_real.json（3轮合并记录；conversation_id自turn.response提取）",
        "business_retries_to_green维持unknown（无证不断言）"
    ],
    "changed_files": changed,
    "fingerprints": fingerprints,
    "evidence_tree": {"persistent_root": TREES[7],
                       "retained_attempt_trees": TREES,
                       "annotations": ANNOTATIONS,
                       "manifest": "docs/implementation/U2-02/probes/evidence/rev6_all_trees_manifest.json",
                       "file_count": 591,
                       "raw_bytes_untouched": True},
    "ready_for_review": True,
    "ready_note": "缺plan回退漏洞修复+全负控/正控+最小真实回归；8树44turn/35conv全量核算；源六授权内演进；交同一原flash C实际22回合review3",
    "next": "C22 review3独立复审；pass前不进研究03",
    "written_at_utc": now,
}

with open(os.path.join(U2, "execution_report.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")

md = []
md.append("# U2-02 执行报告 rev6：缺plan期权威修复（turn18）\n")
md.append(f"- 执行者：{report['executor_session']}，**actual_execution_turn=18**（前次 CLOSED17；C21 turn21 技术pass 02b1a264… 未采纳为本阶段最终pass；root实锤缺plan回退缺陷）；非自审批。\n")
md.append("## Blocking 关闭：缺plan期权威（report自身参数）\n" + report["blocking_closure"]["missing_plan_period_authority"]["fix"] + "\n\n**关闭证据**：")
for e in report["blocking_closure"]["missing_plan_period_authority"]["closure_evidence"]:
    md.append(f"- {e}")
md.append("\n## Checks（全部 pass）")
for c in report["checks"]:
    md.append(f"- **{c['check']}**：{c['detail']}")
md.append("\n## 分母（8树 raw 核算）")
for t in report["denominator"]["per_tree"]:
    md.append(f"- `{t['root']}`：{t['turn_records']}条 turn-record、{t['distinct_conversation_ids']}会话、失败run-record={t['failing_run_records']}（{t['note']}）")
md.append(f"\n**合计 {report['denominator']['totals']['turn_records_total']} turn-record / {report['denominator']['totals']['distinct_conversation_ids_total']} 独立会话**（18 ce03顶层命名 + 其余17）；business_retries_to_green=unknown（维持撤回）；rev6轮内1次真实失败→修复→复跑如实计入。\n")
md.append("## 演进（B17→rev6）\n- `fact_guard` `df870757…→" + [c for c in changed if c["path"].endswith("unified_fact_guard.py")][0]["sha256"][:16] + "…`（report_params_exec_order权威+PERIOD_UNVERIFIABLE）\n- `projection` `69dab4be…→" + [c for c in changed if c["path"].endswith("unified_report_projection.py")][0]["sha256"][:16] + "…`（列表含重复绑定+删值匹配猜月+冗余块注记）\n- `runtime` `4468e22d…→" + [c for c in changed if c["path"].endswith("unified_runtime.py")][0]["sha256"][:16] + "…`（审计字段months_bound）\n- context/response/catalog_ext/adapter/conversation 字节零变。\n")
md.append("## 语义边界\n" + report["score_semantics"]["frozen_scorer_untouched"] + "；" + report["score_semantics"]["c21_evidence_scope"] + "。\n")
md.append("\n".join("- " + l for l in report["limitations"]))
md.append("\n\n## 证据树\n8 棵树 591 文件逐件 SHA 入 rev6_all_trees_manifest.json（raw 零写入）；B17 原字节归档 `revisions/turn17/`（64560f56…）。")
with open(os.path.join(U2, "execution_report.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(md) + "\n")
print("rev6 report written; changed_files:", len(changed), "| fingerprints:", len(fingerprints))
