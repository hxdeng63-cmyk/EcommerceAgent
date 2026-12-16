# -*- coding: utf-8 -*-
"""gen_report.py — 结构化生成 U2-02 rev7 execution_report.json/md（turn19，持久化台账纠正轮）。"""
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
persisted = json.load(open(os.path.join(REPO, "docs/implementation/U2-02/probes/evidence/persisted_turn_audit_rev7.json"), encoding="utf-8"))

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
    {"path": "docs/implementation/U2-02/probes/persisted_turn_audit_rev7.py", "sha256": sha("docs/implementation/U2-02/probes/persisted_turn_audit_rev7.py"), "kind": "new_audit_probe"},
    {"path": "docs/implementation/U2-02/probes/evidence/persisted_turn_audit_rev7.json", "sha256": sha("docs/implementation/U2-02/probes/evidence/persisted_turn_audit_rev7.json"), "kind": "evidence_audit_persisted"},
    {"path": "docs/implementation/U2-02/probes/probe_u2_02_rev6_missing_plan.py", "sha256": sha("docs/implementation/U2-02/probes/probe_u2_02_rev6_missing_plan.py"), "kind": "probe_unchanged_b18"},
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
    {"path": "docs/implementation/U2-02/revisions/turn18/execution_report.json", "sha256": sha("docs/implementation/U2-02/revisions/turn18/execution_report.json"), "kind": "archive_b18_rev6"},
    {"path": "docs/implementation/U2-02/revisions/turn18/execution_report.md", "sha256": sha("docs/implementation/U2-02/revisions/turn18/execution_report.md"), "kind": "archive_b18_rev6"},
    {"path": "docs/implementation/U2-02/revisions/turn18/tree_audit_rev4.json", "sha256": sha("docs/implementation/U2-02/revisions/turn18/tree_audit_rev4.json"), "kind": "archive_b18_rev6_audit"},
    {"path": "docs/implementation/U2-02/revisions/turn18/gen_report.py", "sha256": sha("docs/implementation/U2-02/revisions/turn18/gen_report.py"), "kind": "archive_b18_rev6_generator"},
    {"path": "docs/implementation/U2-02/revisions/turn18/audit_trees_rev4.py", "sha256": sha("docs/implementation/U2-02/revisions/turn18/audit_trees_rev4.py"), "kind": "archive_b18_rev6_audit_script"},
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
    "revision": "rev7",
    "stage_title": "CE-03品类贡献与期间绑定（rev7：持久化台账纠正46/36+覆盖子集分列；源字节零变）",
    "record_type": "U2-02 rev7 execution report（非自审批；交同一原nativeFlash C实际22回合review3独立复审）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 19,
    "executor": {"role": "支持B转U2-02记录实施者（原生DSH-pro）", "session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
                  "actual_execution_turn": 19, "prev_closed_turn": 18, "self_approval": False},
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
    "errata": [
        {"id": "E1", "what": "B13/B15漏计独立真实套件T164500（6 turn-record）", "correction": "B13-era实为四套件24条；38/31为旧阶段观察子集口径"},
        {"id": "E2", "what": "B15 retained_attempt_trees 含注记后缀非真实路径（root机械门拒）", "correction": "rev4起六真实目录串+独立annotation字段"},
        {"id": "E3", "what": "失败run-record数与失败检查数曾混用（4/3 vs 10/3/3）", "correction": "两口径分列"},
        {"id": "E4", "what": "rev4会话计数18仅计顶层ce03_run记录", "correction": "rev5改嵌套全量提取（其时31）；rev7持久化台账36"},
        {"id": "E5", "what": "business_retries_to_green=0无证断言", "correction": "rev5起撤回为unknown+可观测timeline"},
        {"id": "E6", "what": "缺plan时品类行period回退整体最大月（root实锤）", "correction": "rev6改report自身fixed_params×块序权威+PERIOD_UNVERIFIABLE"},
        {"id": "E7", "what": "B18 rev6分母44/35系最终probe根JSON观察子集——实际持久化台账46 turn/36 conv：T172700实际7conv/10turn（旧MT01期望表更正引发整两轮API复跑，先轮2turn/1conv仍在SQLite与报告），B18漏计",
         "correction": "独立复算（persisted_turn_audit_rev7.py，ro&immutable逐库遍历）逐数吻合root观察；勘误链：38/31（旧阶段观察子集）→40/32；44/35→46/36；persisted-only子集HTTP响应=unknown"},
        {"id": "E8", "what": "旧'18'曾被用于会话总量表述——实为原六树顶层命名CE03主记录子集；全量CE03=20 conv/20 turn",
         "correction": "分类按raw_question独立统计：CE03 20/20、MT01 8turn/4conv、MT05 12turn/6conv、RT01 6turn/6conv（合计46/36）；零unclassified"},
    ],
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
        {"check": "persisted_turn_audit", "result": "pass", "detail": "逐库只读遍历8树全部conversations/*/_system/unified_turns.sqlite（mode=ro&immutable=1；逐库SHA留证）：46 turn/36 conv（CE03 20/20、MT01 8/4、MT05 12/6、RT01 6/6、零unclassified）；covered-by-final-JSON=44 turn、persisted-only=1conv/2turn（r3旧MT01复跑前轮，HTTP响应unknown如实）；独立复算与root观察逐数吻合", "evidence": "probes/evidence/persisted_turn_audit_rev7.json"},
        {"check": "u2_gate_baseline", "result": "pass", "detail": "exit 0（stdout留盘u2_gate_baseline_stdout_rev6.txt，不入changed_files防自指）"},
        {"check": "u2_report_preflight", "result": "pass", "detail": "exit 0（591 raw逐件SHA；留盘u2_report_preflight_stdout_rev6.txt）"}
    ],
    "denominator": {
        "source_of_truth": "实际conversations/*/_system/unified_turns.sqlite只读遍历（URI mode=ro&immutable=1；persisted_turn_audit_rev7.py独立复算，与root观察逐数吻合；不硬编码root数字）",
        "persisted_totals": {"trees": 8, "conversation_count": persisted["totals"]["conversation_count"],
                              "persisted_turn_count": persisted["totals"]["persisted_turn_count"],
                              "class_breakdown": persisted["totals"]["class_breakdown"]},
        "coverage_split": {"covered_by_final_json_turns": persisted["totals"]["covered_by_final_json_turns"],
                            "persisted_only_turns": persisted["totals"]["persisted_only_turns"],
                            "persisted_only_conversations": persisted["totals"]["persisted_only_conversations"],
                            "persisted_only_details": persisted["persisted_only_details"],
                            "http_response_availability": "persisted-only子集HTTP原响应不在树内→unknown（不以state=succeeded反推HTTP200）；covered子集HTTP响应在run-record内"},
        "run_record_subset": {"final_probe_json_turn_records": 38 + 8, "note": "run-record（probe根JSON）≠turn≠conv，三口径分列不混用；旧'18'仅为原六树顶层命名CE03主记录子集（全量CE03=20）"},
        "failing_run_records_by_tree": {"T162806": 4, "T163300": 3, "T164500": 3,
                                         "T165200": 0, "r2_170600": 0, "r3_172700": 0,
                                         "r6_181000": 1, "r6_181200": 0},
        "prior_claims_errata": {"b13_claimed_turns": 18, "b15_claimed_turns": 32, "b16_corrected_turns": 38,
                                 "rev5_corrected_conversations": 31, "b18_claimed_turns": 44,
                                 "b18_claimed_conversations": 35,
                                 "rev7_persisted_corrected": {"turns": 46, "conversations": 36},
                                 "old_stage_subset": {"turns": 40, "conversations": 32},
                                 "note": "38/31为旧阶段'可从最终根JSON取出的观察子集'勘误→40/32；累计44/35→46/36；原C21'32'等历史签名原样保留不擦"},
        "rev3_eight_reframed": "rev3最终probe JSON=8条run-record（覆盖8 turn）；另r3旧MT01真处理2 turn/1conv（期望表更正引发API复跑，产品source当时未改、失败属探针断言；其HTTP响应unknown）——三口径分列",
        "classification": "全部独立真实持久化会话（36 conv逐库SHA留证；零unclassified）",
        "business_retries_to_green": "unknown（累计口径维持撤回；可观测timeline：r6第一套元数据检查失败→补months_bound字段→复跑真实3turn如实入账）"
    },
    "score_semantics": {"frozen_scorer_untouched": "CE03四表达式原样判定；两已知假式继续failed；不改grader/不在runtime读gold", "history_unchanged": "25/32+16/16=41/48、acceptance_pass=false历史不改；非正式48成绩", "c21_evidence_scope": "C21技术27/27针对B15代码版本按SHA保留；B18已测source（rev6六授权+helper现SHA）本轮零改、C22可按SHA复用；本轮零新增业务测试", "rev3_eight_note": "rev3最终8=最终probe JSON run-record口径；另r3旧MT01真处理2 turn（HTTP响应unknown）——不再声称该版本全部请求一次执行"},
    "limitations": [
        "PERIOD_UNVERIFIABLE为新增诚实拒绝码（参数缺失/不足/块数不对应时）；正常a=b/单月/05-06/06-07形态全部可derive",
        "投影同参数冗余执行块按月取首块（a=b双块完全相同查询；首块完整代表当月贡献；冗余块计数入conservation_detail.duplicate_category_execs_skipped）",
        "persisted-only子集（1conv/2turn，r3旧MT01）HTTP原响应不在树内→unknown；不凭state=succeeded反推HTTP200",
        "business_retries_to_green维持unknown（累计无证；可观测timeline：r6首套元数据检查失败→补字段→复跑3turn）",
        "rev6树record为rev6_minimal_real.json（3轮合并记录；conversation_id自turn.response提取）"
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
    "ready_note": "持久化台账纠正轮：46/36全量核算+覆盖子集分列+HTTP unknown如实；源字节零变（B18已测source按SHA复用）；B18原字节归档revisions/turn18/；交同一原flash C实际22回合review3",
    "next": "C22 review3独立复审；pass前不进研究03",
    "written_at_utc": now,
}

with open(os.path.join(U2, "execution_report.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")

md = []
md.append("# U2-02 执行报告 rev7：持久化台账纠正（turn19）\n")
md.append(f"- 执行者：{report['executor_session']}，**actual_execution_turn=19**（前次 CLOSED18；B18 44/35 系最终probe JSON观察子集，root持久化台账实锤 46/36）；仅记录纠正——源/raw/冻结case/scorer全不改、零新增SQL/LLM/HTTP；非自审批。\n")
md.append("## 勘误（逐条版本化）")
for e in report["errata"]:
    md.append(f"- **{e['id']}**：{e['what']} → {e['correction']}")
p = report["denominator"]["persisted_totals"]
cv = report["denominator"]["coverage_split"]
md.append(f"\n## 持久化台账（独立逐库只读遍历，46/36）\n- **{p['persisted_turn_count']} turn / {p['conversation_count']} conv**；分类（按raw_question）：CE03 {p['class_breakdown']['CE03']}turn/{p['class_breakdown']['CE03']}conv、MT01 {p['class_breakdown']['MT01_T1']+p['class_breakdown']['MT01_T2']}turn/4conv、MT05 {p['class_breakdown']['MT05_T1']+p['class_breakdown']['MT05_T2']}turn/6conv、RT01 {p['class_breakdown']['RT01']}turn/6conv；零unclassified；逐库SHA留证。")
md.append(f"- **覆盖分列**：final-JSON覆盖 {cv['covered_by_final_json_turns']} turn；persisted-only {cv['persisted_only_turns']} turn/{cv['persisted_only_conversations']} conv（r3旧MT01复跑前轮，HTTP响应**unknown**）；run-record 38+8、turn 46、conv 36 三口径分列。\n")
md.append("## 口径澄清\n- rev3最终8=最终probe JSON run-record；另r3旧MT01真处理2 turn（HTTP unknown）——不再声称该版本全部请求一次执行；期望映射更正确有API复跑、产品source当时未改、失败属探针断言。\n- business_retries_to_green=unknown（维持撤回；timeline：r6首套元数据检查失败→补字段→复跑3turn如实）。\n- 旧'18'=原六树顶层命名CE03主记录子集，含本轮全部CE03后不再18（全量20）。\n")
md.append("## Checks（全部 pass）")
for c in report["checks"]:
    md.append(f"- **{c['check']}**：{c['detail']}")
md.append("\n## 演进\n- **源字节零变**：六授权路径+helper+adapter+conversation 与 B18 指纹逐一比对零漂移；B18已测source C22可按SHA复用；本轮零新增业务测试。\n- B18 原字节归档 `revisions/turn18/`（1e0b5d7e…）；8树591 raw逐件SHA manifest不变覆盖。\n")
md.append("## 语义边界\n" + report["score_semantics"]["frozen_scorer_untouched"] + "；" + report["score_semantics"]["history_unchanged"] + "；原C21'32'等历史签名原样保留。\n")
md.append("\n".join("- " + l for l in report["limitations"]))
with open(os.path.join(U2, "execution_report.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(md) + "\n")
print("rev6 report written; changed_files:", len(changed), "| fingerprints:", len(fingerprints))
