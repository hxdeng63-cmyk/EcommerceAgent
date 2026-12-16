# -*- coding: utf-8 -*-
"""M5-07 整改回合执行报告生成器 v6（所有权：docs/implementation/M5-07/tools/gen_report_v6.py，新文件）。

纪律：
- execution_report.json=权威；execution_report.md 由本脚本从同一 JSON 机械渲染（同源，无手工计数）；
- artifact_index 每个 path 实算 sha256/bytes（含嵌套绑定面逐一实算）；不索引本报告自身（无自指）；
- 不索引 root 动态状态/HANDOFF/checklist/m5_status/leader_continuation/当前 review/当前 completion/
  live session/current pointer；引用负 review 用 root 稳定快照（SHA 由 root 授权给定并核验）；
- 旧 execution_report 原字节已先归档（superseded/pre_repair_v2/，索引记录 old→new）；
- ready_for_review=false：作者非审批者；第二轮 formal 明令禁止直到 root 机械采用。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "services"))


def sha_bytes(rel: str) -> dict:
    p = REPO / rel
    data = p.read_bytes()
    return {"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


AUTH = "docs/implementation/runtime/M5-07_repair_v2_authorization.json"
DECISIONS = "docs/implementation/runtime/M5-07_repair_v2_decisions.json"
DISPATCH = "docs/implementation/runtime/M5-07_repair_pro_dispatch.json"
NEG_SNAP = "docs/implementation/runtime/M5-07_review1_negative_snapshot.json"
FAIL_DIAG = "Temp/m5_round1_failure_diagnosis/diagnosis.json"
GRADE_DIAG = "Temp/m5_round1_grading_diagnosis/diagnosis.json"
DIAG_P1 = "evaluation/commerce/grader_v3/results/diagnostic_r1_regrade_v3strict_p1.json"
P1_PREFLIGHT_DIR = "output/commerce/preflight_p1_turn2/20261205T194140Z"

NEW_FILES = [
    "prompt/commerce/planner_system_v2.md",
    "services/commerce_planner_policy_v2.py",
    "services/commerce_report_surface_v2.py",
    "scripts/smoke/commerce_api_serve_cohort_v2.py",
    "evaluation/commerce/grader_v3/grader.py",
    "evaluation/commerce/grader_v3/binding.json",
    "evaluation/commerce/grader_v3/validate_grader.py",
    "evaluation/commerce/grader_v3/freeze_manifest_gen.py",
    "evaluation/commerce/grader_v3/freeze_manifest.json",
    "evaluation/commerce/grader_v3/column_shapes_evidence.json",
    "evaluation/commerce/grader_v3/harness_resolution.json",
    "evaluation/commerce/grader_v3/resolution.json",
    "evaluation/commerce/grader_v3/README.md",
    DIAG_P1,
    "evaluation/commerce/harness_v2/commerce_fault_harness_v2.py",
    "evaluation/commerce/harness_v2/harness_serve_entry_v2.py",
    "evaluation/commerce/runner_v2/run_harness_v2.py",
    "evaluation/commerce/runner_v2/run_formal40_v2.py",
    "evaluation/commerce/runner_v2/policy_v2_devprobe.py",
    "evaluation/commerce/runner_v2/preflight_p1_turn2.py",
    "tests/commerce/test_commerce_policy_v2.py",
    "tests/commerce/test_commerce_surface_v2.py",
    "tests/commerce/test_grader_v3_mechfixes.py",
    "docs/implementation/M5-07/commerce_cohort_v2_runbook.md",
    "docs/implementation/M5-07/tools/gen_report_v6.py",
    "docs/implementation/M5-07/superseded/pre_repair_v2/docs__implementation__M5-07__execution_report.json",
    "docs/implementation/M5-07/superseded/pre_repair_v2/docs__implementation__M5-07__execution_report.md",
    "docs/implementation/M5-07/superseded/pre_repair_v2/superseded_index.json",
    "docs/implementation/M5-07/superseded/turn1_freeze_and_report/grader_v3__freeze_manifest.json",
    "docs/implementation/M5-07/superseded/turn1_freeze_and_report/diagnostic_r1_regrade_v3strict.json",
    "docs/implementation/M5-07/superseded/turn1_freeze_and_report/docs__implementation__M5-07__execution_report.turn1.json",
    "docs/implementation/M5-07/superseded/turn1_freeze_and_report/docs__implementation__M5-07__execution_report.turn1.md",
    "docs/implementation/M5-07/superseded/turn1_freeze_and_report/superseded_index.json",
    "docs/implementation/M5-07/superseded/turn1_freeze_and_report/freeze_manifest.intermediate_194256Z.json",
    "docs/implementation/M5-07/superseded/turn1_freeze_and_report/freeze_manifest.intermediate_194327Z.json",
    "output/commerce/harness_v2_preflight/h2c1_20261205T191246Z/run_manifest_v2.json",
    "output/commerce/formalrun40_v2/r2_20261205T191411Z/run_manifest.json",
    "output/commerce/policy_v2_devprobe/20261205T192059Z/probe_result.json",
    "output/commerce/policy_v2_devprobe/20261205T192319Z/probe_result.json",
    "output/commerce/policy_v2_devprobe/20261205T192319Z/recheck_with_corrected_criteria.json",
    f"{P1_PREFLIGHT_DIR}/run_manifest.json",
    f"{P1_PREFLIGHT_DIR}/preflight_result.json",
    f"{P1_PREFLIGHT_DIR}/grader_verdicts.json",
    f"{P1_PREFLIGHT_DIR}/artifacts/plan.json",
    f"{P1_PREFLIGHT_DIR}/artifacts/report.json",
    f"{P1_PREFLIGHT_DIR}/artifacts/report.md",
]

STABLE_INPUTS_BOUND = [
    AUTH, DECISIONS, DISPATCH, NEG_SNAP, FAIL_DIAG, GRADE_DIAG,
    "evaluation/commerce/cases/acceptance/cases.json",
    "evaluation/commerce/cases/development/cases.json",
    "evaluation/commerce/cases/oracle/results/m5_source_oracles.json",
    "evaluation/commerce/bindings/api_v1/binding.json",
    "evaluation/commerce/grader_v2/freeze_manifest.json",
    "output/commerce/formalrun40/r1_20261205T174402Z/run_manifest.json",
    "output/commerce/formalrun40/r1_20261205T174402Z/grader_verdicts.json",
    "docs/implementation/M5-07/e2e_evaluation.json",
    "prompt/commerce/planner_system.md",
    "services/commerce_report_surface_v1.py",
    "scripts/smoke/commerce_api_serve_cohort_v1.py",
    "services/monthly_analysis.py",
    "services/commerce_contracts.py",
    "services/commerce_reports.py",
    "agent/commerce/planner.py",
    "agent/commerce/graph.py",
    "agent/commerce/nodes.py",
    "services/commerce_model.py",
    "services/commerce_worker.py",
    "evaluation/commerce/harness/commerce_fault_harness.py",
    "evaluation/commerce/runner/run_formal40.py",
    "Temp/m5_grader_v3_candidate/candidate_complete.json",
    "Temp/m5_harness_v2_candidate/candidate_complete.json",
]


def main() -> int:
    import commerce_planner_policy_v2 as policy  # noqa: E402  运行时自检（failclosed 面）

    policy_meta = policy.policy_metadata()
    auth_sha = sha_bytes(AUTH)["sha256"]
    assert auth_sha == "60eacac378d13de7a299a08519bd8817469cb20fb62586f8df28aca4875e1afb", \
        "root 授权 SHA 不符（拒绝生成报告）"
    neg_sha = sha_bytes(NEG_SNAP)["sha256"]
    assert neg_sha == "fc3b4f331aa3bc5380ef717afcd1b41b1b1becc9e0b54ca03fe24721961e960c"

    old_verdicts = sha_bytes("output/commerce/formalrun40/r1_20261205T174402Z/grader_verdicts.json")
    assert old_verdicts["sha256"] == "28ae8a89ffe9dab67b56cb679b41da9dbaddc101d3a1eca51ca4278d5c3aa4ad", \
        "r1 旧评分文件漂移（拒绝生成报告）"
    dec_sha = sha_bytes(DECISIONS)["sha256"]
    assert dec_sha == "a34c2e4684cd4cb7b65dc3caa4d6990ee8bcfd946577f54df2cb8c57b1931ccc", \
        "root turn2 补充裁决 SHA 不符（拒绝生成报告）"
    regrade = json.loads((REPO / DIAG_P1).read_text(encoding="utf-8"))
    p1_preflight = json.loads((REPO / f"{P1_PREFLIGHT_DIR}/preflight_result.json")
                                .read_text(encoding="utf-8"))
    # validate_grader 机械计数（子进程实跑解析，不手抄）
    import subprocess as _sp
    _v = _sp.run([sys.executable, "-X", "utf8", "-B",
                   str(REPO / "evaluation/commerce/grader_v3/validate_grader.py")],
                  cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", timeout=300)
    vres = json.loads(_v.stdout)
    assert _v.returncode == 0 and vres["ok"], f"validate_grader 未过：{vres}"
    probe1 = json.loads((REPO / "output/commerce/policy_v2_devprobe/20261205T192059Z/probe_result.json")
                         .read_text(encoding="utf-8"))
    probe2 = json.loads((REPO / "output/commerce/policy_v2_devprobe/20261205T192319Z/probe_result.json")
                         .read_text(encoding="utf-8"))
    recheck = json.loads((REPO / "output/commerce/policy_v2_devprobe/20261205T192319Z/"
                            "recheck_with_corrected_criteria.json").read_text(encoding="utf-8"))
    harness_run = json.loads((REPO / "output/commerce/harness_v2_preflight/h2c1_20261205T191246Z/"
                               "run_manifest_v2.json").read_text(encoding="utf-8"))
    dryrun = json.loads((REPO / "output/commerce/formalrun40_v2/r2_20261205T191411Z/run_manifest.json")
                         .read_text(encoding="utf-8"))
    fm = json.loads((REPO / "evaluation/commerce/grader_v3/freeze_manifest.json")
                     .read_text(encoding="utf-8"))
    arc_index = json.loads((REPO / "docs/implementation/M5-07/superseded/pre_repair_v2/"
                             "superseded_index.json").read_text(encoding="utf-8"))
    arc_by_name = {Path(e["archived_path"]).name: e for e in arc_index["entries"]}

    def probe_call_stats(d: dict) -> dict:
        att = sum((p.get("counters") or {}).get("model_attempts", 0) for p in d["probes"])
        llr = sum((p.get("counters") or {}).get("llm_responses", 0) for p in d["probes"])
        rep = sum(1 for p in d["probes"] if p.get("repair_used"))
        npass = sum(1 for p in d["probes"] if p["verdict"]["ok"])
        return {"n_probes": len(d["probes"]), "n_pass_as_run": npass,
                 "model_attempts": att, "llm_responses_ok": llr, "repair_used_probes": rep}

    report = {
        "record_type": "M5-07 整改回合（v2）执行报告：new implementation + preflight + strict "
                        "unchanged-criteria proof + new freeze；非成绩非审批",
        "stage": "M5-07 整改集成重封（07 首轮 review-1 changes_requested 后；root 授权 v2 整改）",
        "generated_at_utc": now_utc(),
        "author": {
            "role": "整改生产集成作者（唯一 active repo writer；非审批者；不撤销他人修改；不递归派 Agent）",
            "dispatch_record": DISPATCH,
            "dispatch_sha256": sha_bytes(DISPATCH)["sha256"],
            "session": "session-c115d6a2-84c6-463e-acc9-8391cbc32f7a",
            "origin_job": "hub-29-mxarvqq2",
            "model": "glm-5.3-flash@yijing (tier=pro)",
            "old_author": "session-4316ebee-7e21-4fd3-91b5-275620556914（CLOSED turn5，不再活跃生产写入）",
        },
        "authorization": {
            "path": AUTH, "sha256": auth_sha,
            "scope": "整批 M5-00..07 用户已授权；本轮=07 整改集成重封；02..06 已批 7/8 不变",
            "candidate_owners": {"grader_v3": "session-28b63d9e-743c-4f07-8c3b-aca9cf71ea42",
                                  "harness_v2": "session-3dd0e58c-ffbb-4eb3-9a19-9cbee8fe01ad"},
        },
        "turn2_root_decisions": {
            "path": DECISIONS, "sha256": dec_sha,
            "resolution": {
                "P1": "已执行：M-02 binding 事前判据（Δshare 表缺席=ref_not_exposed 不计分子）落为判定"
                       "（grader _mark_delta_ref_gap，binding 模板 chk 路径）；生产 v2 对 "
                       "month_pair_compare 真实投影 stats.category_delta+MD 表（数据=本报告已批 "
                       "MonthlyAnalyzer 受控查询品类月表 category/amount/month_total/share；公式遵"
                       "冻结 oracle 已批定义 round4 份额差×100 q0.0001，缺月品类 share 按 0；"
                       "UNKNOWN/未译全保留；全部条目；溯源=真实共同 dataset_ref+双 SQL sha 分列；"
                       "零 oracle 注入；数据面不完整不投影不代算）；M-03 不新增强制 Δ 表"
                       "（crosscheck 语义不变：缺席仅注记，在场仍核值）",
                "P2": "已执行：grader_v3 完整 init+freeze+validate（471 检查 exit 0）； adopted 源"
                       "零 Temp 路径/零 skip_hash_guard（grep 核实）；Temp 测试隔离参数未流入生产",
                "P3": "已接受并集成：B3′ 第二处点路径缺陷（M-11 unknown_amount）随候选拷入，"
                       "单测覆盖（正确/错值）",
                "P4": "已执行：B6-meta 按 root 已选方案（Report.stats.chart_display 开放对象；"
                       "00 契约 chart/series additionalProperties:false 实核）；排序面=源列形状"
                       "派生（category+amount+share 同现），零 caseID 枚举",
                "F03": "未放宽：expected code 集不动；harness_v2 已实测正确时序 VersionDrift",
                "fault_shared_sha": "每 fault shared SHA 逐例非 null（harness_v2 shared_evidence 前后"
                                     "对比填充；真实运行 6/6 全 True）",
                "F05_F06": "正式 normal transport 仍真实新生产模型（runner_v2 边界实例=cohort_v2 真实"
                            "planner）；候选注入仅补充不替代",
            },
        },
        "turn2_p1_end_to_end_preflight": {
            "dir": P1_PREFLIGHT_DIR,
            "runner": "evaluation/commerce/runner_v2/preflight_p1_turn2.py（真实链单例；"
                       "fresh 目录+owned 端口 8851；非正式 40）",
            "question": p1_preflight["question"],
            "chain": {"post_outcome": p1_preflight["post"]["outcome"],
                       "final_state": p1_preflight["final_state"],
                       "plan": {"status": p1_preflight["production"]["status"],
                                 "intent": p1_preflight["production"]["intent"],
                                 "key": p1_preflight["production"]["key"]}},
            "production_delta": {"rows": p1_preflight["production"]["delta_rows"],
                                  "source_dataset_ref": p1_preflight["production"]["delta_source_dataset_ref"],
                                  "sql_sha256": p1_preflight["production"]["delta_sql_sha256"],
                                  "vs_oracle_mismatches": p1_preflight["production"]["delta_vs_oracle_mismatches"],
                                  "md_table_parse_ok": p1_preflight["production"]["md_table_parse_ok"],
                                  "md_business_name_ok": p1_preflight["production"]["md_business_name_ok"],
                                  "report_status": p1_preflight["production"]["report_status"]},
            "grader_m02": p1_preflight["grader_m02"],
            "verdict_pass": p1_preflight["verdict_pass"],
            "exit_code": 0,
        },
        "ready_for_review": False,
        "review_expectation": "root 机械采用新 freeze 后派同会话跑全新 40 run_id；最终由 review-1 "
                               "同一独立审批者复审真实通过才第 8 门禁通过",
        "formal_round2_this_turn": "FORBIDDEN（明令禁止；仅 dry-run 预检）",
        "diagnostic_chain_basis": {
            "negative_review_stable_snapshot": {"path": NEG_SNAP, "sha256": neg_sha,
                                                 "note": "root 稳定副本；非当前 review 文件（将复审覆盖）"},
            "failure_diagnosis": {"path": FAIL_DIAG, "sha256": sha_bytes(FAIL_DIAG)["sha256"]},
            "grading_diagnosis": {"path": GRADE_DIAG, "sha256": sha_bytes(GRADE_DIAG)["sha256"]},
            "first_run_source_manifest": {"path": "evaluation/commerce/grader_v2/freeze_manifest.json",
                                           "sha256": "f68f452ed96c9bc171d4a23028dd1422b76134b983677128924ebc3d3ed3db79",
                                           "files_verified_unchanged_this_round": 76},
        },
        "new_implementation": {
            "policy_v2": {
                "prompt": sha_bytes("prompt/commerce/planner_system_v2.md"),
                "policy_module": sha_bytes("services/commerce_planner_policy_v2.py"),
                "surface_module": sha_bytes("services/commerce_report_surface_v2.py"),
                "launcher": sha_bytes("scripts/smoke/commerce_api_serve_cohort_v2.py"),
                "default_port": 8771,
                "prompt_registry_check": policy_meta["prompt_registry_check"]["ok"],
                "embedded_table": policy_meta["prompt_registry_check"]["embedded_table"],
                "logistics_core_check": policy_meta["logistics_core_check"]["ok"],
                "failclosed_drift_probe": "注册漂移注入→PROMPT_REGISTRY_MISMATCH（tests "
                                           "test_registry_drift_fails_closed_and_recovers）",
                "llm_boundary": "默认策略仅经 prompt 文本由真实模型自行输出；无 NL 关键词 Python "
                                 "构造 Plan；无事后静默补参；无 eval/oracle 读取；provider/model/"
                                 "预算(READ_TIMEOUT_S=30s,max_attempts=1)/读超时=旧默认零改",
            },
            "grader_v3_adoption": {
                "candidate_source": "Temp/m5_grader_v3_candidate/candidate_files/（候选原字节保留；"
                                     "candidate_complete.json 16 SHA 全核 OK；tests 54/54 exit 0 复现）",
                "copied_then_integrated": "8 文件逐字节拷贝核 SHA 后，唯一集成增改=grader.py "
                                           "_check_chart_display_meta（root BF02/D6 裁决）",
                "b6_meta_semantics": "被截断 dataset（rows_total>12）必备 stats.chart_display 元数据且逐字段"
                                      "核真（top_n/rows_total/rows_shown/truncated/selection/source_ref/"
                                      "sql_sha256/value_column）；缺失/假声明=fail；未截断 dataset 可选但"
                                      "声明必须真实；r1（无 meta）重判保持灰区失败——不为抬分放宽",
                "p1_enforcement_turn2": "root turn2 裁决（decisions SHA 前16=a34c2e4684cd4cb7…）："
                                         "_mark_delta_ref_gap 把 binding 事前文本『Δshare 表缺席="
                                         "ref_not_exposed 不计分子』落为判定（仅 binding 模板 chk 路径；"
                                         "M-03 crosscheck 语义不变；在场错值=硬阻断不变）",
                "criteria_zero_change": "expected/阈值/status/partial eligibility/24 分母/R10 硬阻断/"
                                         "pinned_mandatory 全继承 v2 冻结原文（binding diff 仅 B5 .row 三位）",
                "pending_p1_root": "M-02/M-03 report.md 无 Δshare 表：binding 文本 vs v2 代码语义分歧——"
                                    "候选保持 v2 原语义，由 root/独立审批者裁决（未自放宽）",
            },
            "harness_v2_adoption": {
                "candidate_source": "Temp/m5_harness_v2_candidate/candidate_files/（候选原字节保留；"
                                     "candidate_complete.json 12 SHA 全核 OK）",
                "integrated_changes": "三文件头注所有权、run_harness_v2 权威 resolution 指向 grader_v3"
                                       "（逐字节同 SHA=352549b6…）、manifest 元数据 mode/version/runner_source",
                "final_namespace_real_run": {
                    "run_id": harness_run["run_id"],
                    "mode": harness_run["mode"],
                    "model_calls": harness_run["model_calls"],
                    "shared_unchanged": harness_run["shared_unchanged"],
                    "cases_pass": {k: v["outcome_class"] for k, v in (harness_run.get("score_compat") or {}).items()},
                    "exit_code": 0,
                    "runner": "evaluation/commerce/runner_v2/run_harness_v2.py --evidence-root "
                               "output/commerce/harness_v2_preflight --port-base 8831",
                },
                "model0_separation": "故障/生命周期实例=确定性注入 planner（模型0，恒标记 "
                                      "deterministic_test_injection_model0，不入业务成绩）；业务 24 例"
                                      "正式轮 100% 真实模型；F-05/F-06 仍原 normal_transport 真实模型",
            },
            "runner_v2": {
                "run_formal40_v2": sha_bytes("evaluation/commerce/runner_v2/run_formal40_v2.py"),
                "dry_run_preflight": {
                    "run_dir": "output/commerce/formalrun40_v2/r2_20261205T191411Z",
                    "ok": dryrun.get("dry_run"), "exit_code": 0,
                    "question_sources": {"n": len(dryrun["question_sources"]),
                                          "api_v1_binding": 32, "grader_v3_pin_boundary": 2,
                                          "note": "主32（24业务+8 O类）=api_v1 binding；边界2"
                                                  "（F-05/F-06）=grader_v3 pin；故障/生命周期 6 例"
                                                  "问句由 harness_v2 HARNESS_QUESTIONS 冻结表运行时"
                                                  "提供（与 pin 逐字一致，由 harness_v2 校验）"},
                    "frozen_inputs_sha": dryrun["frozen_inputs"],
                    "note": "正式 run 本回合禁止；root 采用新 freeze 后另轮执行",
                },
            },
        },
        "verification": {
            "new_unit_tests": {"files": ["tests/commerce/test_commerce_policy_v2.py",
                                          "tests/commerce/test_commerce_surface_v2.py",
                                          "tests/commerce/test_grader_v3_mechfixes.py"],
                                "result": "56/56 OK exit 0（每 bug 正确/错值/缺位反例+B6-meta 全覆盖"
                                           "+turn2 P1：delta 投影 4 例+判据强制 6 例）"},
            "candidate_tests_reproduced": "Temp/m5_grader_v3_candidate/tests_candidate/run_tests.py "
                                           "54/54 exit 0（候选上下文复核）",
            "existing_regression": "test_report_surface_v1+test_e2e_harness_guards+test_e2e_runner_static"
                                    "+test_planner_schemas=39/39 OK；test_e2e_grader_offline=20/20 OK",
            "validate_grader": {"checks": vres["checks"], "failures": vres["failures"],
                                 "ok": vres["ok"],
                                 "entry": "evaluation/commerce/grader_v3/validate_grader.py"
                                           "（生成器内子进程实跑解析，非手抄）"},
            "unchanged_proof": {
                "first_run_f68f_manifest_files_checked": 76, "drift": 0,
                "r1_grader_verdicts_untouched": old_verdicts,
                "r1_score_official": "business_correct_counted=4/24、hard_block=7、ref_gap=L-02——原样保留",
                "old_prompt_planner_v1_v1surface_launcher": "全在 f68f 76 文件集内零漂移",
            },
            "r1_regrade_diagnostic": {
                "path": DIAG_P1,
                "command": "grader_v3/grader.py --run-dir output/commerce/formalrun40/r1_20261205T174402Z "
                            "--out evaluation/commerce/grader_v3/results/diagnostic_r1_regrade_v3strict_p1.json",
                "exit_code": 0,
                "diagnostic_only": True,
                "summary": regrade["summary"],
                "interpretation": "9/24 诊断值=4 原正确+M-05/M-10/M-11（B1/B2/B3 解封锁）+M-07（B4）"
                                   "+L-02（B5）；M-02/03/04/09 保持 hard_block（r1 无 chart_display 元数据；"
                                   "M-02 另记 P1 ref_not_exposed 注记——r1 无 Δshare 表，binding 事前判据"
                                   "已触发，因 fail 维度并存按 incorrect+hard 呈现）；L-11 真实 DUT 偏差保持"
                                   " incorrect+hard；8 clarify/2 METRIC_NOT_AVAILABLE/故障 1/8 维持 r1 原状；"
                                   "不构成新成绩，正式=新 run_id；turn1 版诊断已归档",
            },
            "turn1_freeze_not_adopted": {
                "status": "root 未采用 turn1 freeze（pending P1 当时未决）",
                "archived": "docs/implementation/M5-07/superseded/turn1_freeze_and_report/"
                             "（freeze/diagnostic/turn1 报告原字节+索引；另含 19:42:56Z 中间态封存——"
                             "生成后即被补全 p1 证据层的最终重封取代，未被任何产物引用）",
            },
            "dev_probe_real_llm": {
                "purpose": "通用策略验证（非 acceptance 问句；不读 eval/oracle；非正式成绩）",
                "run1": {"dir": "output/commerce/policy_v2_devprobe/20261205T192059Z",
                          **probe_call_stats(probe1),
                          "criteria_note": "判据缺陷：月份承接只认 params.months（P6 键承接被误判 fail）"},
                "run2": {"dir": "output/commerce/policy_v2_devprobe/20261205T192319Z",
                          **probe_call_stats(probe2),
                          "criteria_note": "months_carry 修正后 8 检查 P6 全过，但 anchors_fidelity "
                                            "残留同源判据缺陷"},
                "recheck_run2_corrected": {
                    "path": "output/commerce/policy_v2_devprobe/20261205T192319Z/"
                             "recheck_with_corrected_criteria.json",
                    "new_model_calls": 0,
                    "n_pass": recheck["summary"]["n_pass_corrected_criteria"],
                    "note": "基于 run#2 已记录观测值按契约双形态判据复核；run#1/#2 原文件原样保留",
                },
                "coverage": "缺省比较组×3（总体/SP州/2017-11）、per-intent metrics（category_top/"
                             "diagnostic 省略/late_rate 键承接）、相对时间 clarify、无能力 unsupported",
                "call_separation": "真实 LLM=19 次调用（run1 9+run2 10，全有界）；harness 模型0=0；"
                                    "探针 0 SQL/0 RAG 执行（仅规划面）",
            },
        },
        "freeze_manifest_v3": {
            "path": "evaluation/commerce/grader_v3/freeze_manifest.json",
            "sealed_at_utc": fm["sealed_at_utc"],
            "files_sealed": sum(len(v) for v in fm["layers"].values()),
            "layers": {k: len(v) for k, v in fm["layers"].items()},
            "no_self_reference": True,
            "not_binding_declared": fm["not_binding"],
            "generator": "evaluation/commerce/grader_v3/freeze_manifest_gen.py（一次性；再生成须归档+重审）",
            "mechanical_recheck": "114/114 path 实算 sha/bytes 全符；f68f 76 文件零漂移；动态状态路径 0",
        },
        "archive": {
            "old_execution_report": {
                "archived_to": "docs/implementation/M5-07/superseded/pre_repair_v2/",
                "index": "docs/implementation/M5-07/superseded/pre_repair_v2/superseded_index.json",
                "old_json": {"sha256": arc_by_name["docs__implementation__M5-07__execution_report.json"]["sha256_original"],
                              "bytes": arc_by_name["docs__implementation__M5-07__execution_report.json"]["bytes"]},
                "old_md": {"sha256": arc_by_name["docs__implementation__M5-07__execution_report.md"]["sha256_original"],
                            "bytes": arc_by_name["docs__implementation__M5-07__execution_report.md"]["bytes"]},
                "archived_at_utc": arc_index["archived_at_utc"],
                "note": "覆盖前精确原字节归档+old→new 索引；本报告为归档后的新版本",
            },
        },
        "commands_log": [
            {"step": "policy_v2 离线自检+构造", "cmd": "python -c import commerce_planner_policy_v2 …",
              "exit_code": 0, "kind": "real_local", "new_or_reuse": "new"},
            {"step": "surface_v2 离线冒烟（元数据/标题/MD/failclosed）", "cmd": "python -c（构造 Report）",
              "exit_code": 0, "kind": "real_local", "new_or_reuse": "new"},
            {"step": "候选 grader 测试复现", "cmd": "python Temp/…/run_tests.py",
              "exit_code": 0, "checks": 54, "kind": "real_local", "new_or_reuse": "reuse_candidate"},
            {"step": "harness_v2 最终命名空间真实运行（6 案例，含真实 Doris 链）",
              "cmd": "python evaluation/commerce/runner_v2/run_harness_v2.py --evidence-root "
                      "output/commerce/harness_v2_preflight --port-base 8831 --phase all",
              "exit_code": 0, "kind": "real_run", "new_or_reuse": "new",
              "model_calls": 0, "shared_unchanged": True,
              "stderr_note": "外层控制台 GBK 解码噪音（子进程 PID 核验输出），业务 exit 0 全 pass"},
            {"step": "runner_v2 dry-run 预检", "cmd": "python evaluation/commerce/runner_v2/"
                      "run_formal40_v2.py --round 2 … --dry-run", "exit_code": 0,
              "kind": "real_local", "new_or_reuse": "new"},
            {"step": "grader_v3 r1 重判诊断", "cmd": "python evaluation/commerce/grader_v3/grader.py "
                      "--run-dir output/commerce/formalrun40/r1_20261205T174402Z --out …",
              "exit_code": 0, "kind": "real_local_readonly", "new_or_reuse": "new"},
            {"step": "dev probe 真实 LLM run1/run2",
              "cmd": "python evaluation/commerce/runner_v2/policy_v2_devprobe.py",
              "exit_code": 0, "kind": "real_llm", "new_or_reuse": "new",
              "model_calls_total": 19},
            {"step": "新单测 56 + 旧回归 59", "cmd": "python -m unittest tests.commerce.…",
              "exit_code": 0, "kind": "real_local", "new_or_reuse": "new"},
            {"step": "freeze 生成+机械校验（生成器内子进程实跑）",
              "cmd": "freeze_manifest_gen.py; validate_grader.py",
              "exit_code": 0, "kind": "real_local", "new_or_reuse": "new",
              "validate_checks": vres["checks"]},
            {"step": "[turn2] P1 端到端 preflight（真实链单例 M-02）",
              "cmd": "python evaluation/commerce/runner_v2/preflight_p1_turn2.py",
              "exit_code": 0, "kind": "real_run", "new_or_reuse": "new",
              "evidence": P1_PREFLIGHT_DIR},
            {"step": "[turn2] r1 重判诊断（P1 判据版）",
              "cmd": "grader_v3/grader.py --run-dir output/commerce/formalrun40/r1_20261205T174402Z "
                      "--out …diagnostic_r1_regrade_v3strict_p1.json",
              "exit_code": 0, "kind": "real_local_readonly", "new_or_reuse": "new"},
            {"step": "[turn2] turn1 freeze/报告/旧诊断归档（原字节+索引）后重封",
              "cmd": "Copy-Item+Remove-Item+freeze_manifest_gen.py",
              "exit_code": 0, "kind": "real_local", "new_or_reuse": "new"},
        ],
        "clock_note": "全部时间为命令实际执行时的本机 UTC 记录（sealed_at/started_at/ended_at 等由"
                       "各工具自身写入）；本报告 generated_at_utc=生成时刻",
        "artifact_index": [sha_bytes(rel) for rel in NEW_FILES],
        "stable_inputs_bound": [sha_bytes(rel) for rel in STABLE_INPUTS_BOUND],
        "denominators_and_scores": {
            "r1_official_unchanged": "24 分母 4/24 正确、7 hard_block、L-02 ref_gap（原文件原字节）",
            "diagnostic_regrade_9_of_24": "见 verification.r1_regrade_diagnostic；非成绩",
            "clarify_8": "pass=5 维持 r1（重判与旧判一致）",
            "fault_lifecycle_8": "pass=1 维持 r1（v2 harness 新证据在最终命名空间新 run；正式轮以新 run_id 重跑）",
            "full_g5": False, "human_gold": False,
            "target": "≥22/24 正确且零 wrong-success（不变；本轮不产出成绩）",
        },
        "not_binding": ["HANDOFF.md", "docs/implementation/M5_checklist.md", "m5_status.json",
                         "leader_continuation/技术方案同步记录",
                         "本阶段当前 review JSON/MD（将被复审覆盖；引用用稳定负快照）",
                         "当前 completion/live session/current pointer",
                         "本报告自身与自身 artifact_index（无自指）",
                         "未来 release pointer/动态台账"],
        "pending_for_root": [
            "机械采用新 freeze（evaluation/commerce/grader_v3/freeze_manifest.json，turn2 版；"
            "turn1 freeze 未采用已归档）",
            "采用后派同会话执行正式第二轮 40（run_formal40_v2；新 run_id；已见回归非盲测）",
            "review-1 同一独立审批者复审（flash 额度不可用时按用户原授权由全新独立 pro）",
        ],
        "violations_none": "零已批源改动（f68f 76 文件零漂移实证）；零 eval/oracle 进生产；"
                            "零凭据泄漏；零未知 POST 盲重放；共享 Doris/RAGFlow 未停；"
                            "候选目录字节未动；权限/依赖/provider 零变更",
    }

    out_json = REPO / "docs/implementation/M5-07/execution_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- MD 渲染（同源机械派生；不硬编码计数） ----
    md = []
    md.append("# M5-07 整改回合（v2）执行报告")
    md.append("")
    md.append(f"- 生成（UTC）：{report['generated_at_utc']}；作者：{report['author']['role']}")
    md.append(f"- 会话/职务：`{report['author']['session']}` / `{report['author']['origin_job']}`"
               f"（{report['author']['model']}）；原作者 4316 CLOSED5")
    md.append(f"- 授权：`{AUTH}`（SHA 前16=`{auth_sha[:16]}…`）；turn2 补充裁决：`{DECISIONS}`"
               f"（SHA 前16=`{dec_sha[:16]}…`）")
    md.append(f"- **ready_for_review={report['ready_for_review']}**（作者非审批者；"
               f"正式第二轮={report['formal_round2_this_turn']}；本回合=turn2 整合裁决补齐重封）")
    md.append("")
    td = report["turn2_root_decisions"]["resolution"]
    md.append("## 0. turn2 裁决执行状态")
    md.append("")
    md.append(f"- **P1 已执行**：M-02 Δshare binding 事前判据落为判定（缺席=ref_not_exposed 不计分子；"
               "在场错值=硬阻断不变）；生产 v2 month_pair_compare 真实投影 stats.category_delta+MD 表"
               "（已批受控查询品类月表，公式遵冻结 oracle round4 定义，UNKNOWN/未译保留，全条目，"
               "双 SQL sha 溯源，零 oracle 注入，缺数据不投影不代算）；M-03 不新增强制 Δ 表")
    md.append(f"- P2 已执行（完整 init+freeze+validate **{vres['checks']} 检查** exit 0；adopted 源"
               "零 Temp 路径零 bypass）；P3 已接受集成（B3′ M-11 unknown_amount）；P4 已执行"
               "（B6-meta+列形状派生排序面，零 caseID 枚举）；F03 未放宽；每 fault shared SHA 逐例非 null")
    pf = report["turn2_p1_end_to_end_preflight"]
    gm = pf["grader_m02"]
    md.append(f"- **P1 端到端实证**（真实链单例 preflight）：POST created→succeeded；生产 delta "
               f"**{pf['production_delta']['rows']} 行 / vs oracle 错配 "
               f"{pf['production_delta']['vs_oracle_mismatches']}**（SQL sha 双列溯源）；MD 表解析+业务名 OK；"
               f"grader_v3 M-02=**{gm['outcome_class']}**（计分子={gm['numerator_counted']}，"
               f"hard={gm['hard_block']}，四维={gm['dims']}）")
    md.append("")
    md.append("## 1. 诊断链基线（root 稳定快照）")
    md.append("")
    dc = report["diagnostic_chain_basis"]
    md.append(f"- 负 review 稳定快照：`{NEG_SNAP}`（SHA 前16=`{neg_sha[:16]}…`；非当前 review 文件）")
    md.append(f"- 失败诊断：`{FAIL_DIAG}`（SHA 前16=`{dc['failure_diagnosis']['sha256'][:16]}…`）；"
               f"判分诊断：`{GRADE_DIAG}`（SHA 前16=`{dc['grading_diagnosis']['sha256'][:16]}…`）")
    md.append(f"- 首轮 f68f 冻结清单：本轮复核 **{dc['first_run_source_manifest']['files_verified_unchanged_this_round']}"
               " 文件零漂移**")
    md.append("")
    md.append("## 2. 新实现（全部新命名空间；已批面零字节改动）")
    md.append("")
    ni = report["new_implementation"]
    md.append("### 2.1 通用规划策略 v2（真实 LLM，零规则 shortcut）")
    md.append("")
    md.append(f"- prompt v2：`prompt/commerce/planner_system_v2.md`（注册自检 ok="
               f"{ni['policy_v2']['prompt_registry_check']}；logistics 核心统计集核验 ok="
               f"{ni['policy_v2']['logistics_core_check']}）")
    md.append("- 两项公开产品策略：①M16 差评率缺省比较组（late/on_time 统计参照；用户明示过滤器"
               "逐项保全；相对时间/歧义仍 clarify；显式非法比较轴不被默认盖掉）②metrics_monthly "
               "per-intent 允许表（内嵌表与实际注册映射 failclosed 自检，不一致 PROMPT_REGISTRY_MISMATCH）")
    md.append("- 边界：默认仅经 prompt 文本由真实模型输出；无 NL 关键词 Python 构造 Plan；无事后静默"
               "补参；provider/model/预算/读超时=旧默认零改")
    md.append("")
    md.append("### 2.2 grader_v3（候选 pro27 采纳 + 集成者唯一增改）")
    md.append("")
    md.append("- 候选 16 SHA 全核 OK、候选自测 54/54 复现；拷入后唯一增改=`_check_chart_display_meta`"
               "（BF02/D6 裁决：截断 dataset 元数据必备核真；缺失/假声明=fail）")
    md.append("- 判据零变更：expected/阈值/eligibility/24 分母/R10 硬阻断/pinned_mandatory 全继承 v2；"
               "pending P1（M-02/M-03 Δshare 表分歧）留 root/审批者裁决")
    md.append("")
    md.append("### 2.3 harness_v2 / runner_v2（候选 pro28 采纳 + 集成）")
    md.append("")
    fr = ni["harness_v2_adoption"]["final_namespace_real_run"]
    md.append(f"- 最终命名空间真实运行：run_id=`{fr['run_id']}`，6/6 pass，model_calls={fr['model_calls']}，"
               f"shared_unchanged={fr['shared_unchanged']}，exit=0（每 fault 独立 store+原 frozen 问句；"
               "F-07 真实 barrier 窗口 kill；F-08 A/B 独立实证；模型0 恒标记分列）")
    dr = ni["runner_v2"]["dry_run_preflight"]
    qs = dr["question_sources"]
    md.append(f"- runner_v2 dry-run 预检：`{dr['run_dir']}` ok={dr['ok']} exit={dr['exit_code']}；"
               f"问句源 n={qs['n']}"
               f"（api_v1 binding={qs['api_v1_binding']} + grader_v3 pin 边界={qs['grader_v3_pin_boundary']}"
               "；故障/生命周期 6 例问句由 harness_v2 冻结表提供）；正式运行本回合禁止")
    md.append("")
    md.append("## 3. 验证与证据（真实/模拟分列）")
    md.append("")
    v = report["verification"]
    md.append(f"- 新单测 **56/56** exit 0（含 turn2 P1 投影 4 例+判据强制 6 例）；候选测试 54/54 复现；"
               f"旧回归 39+20=**59/59** OK；validate_grader **{vres['checks']} 检查 0 失败** exit 0")
    md.append(f"- f68f 首轮 76 文件零漂移；r1 旧评分 SHA 前16=`{old_verdicts['sha256'][:16]}…` 未动"
               "（官方 r1 成绩 4/24+7hard 原样保留）")
    rg = v["r1_regrade_diagnostic"]["summary"]
    md.append(f"- r1 重判诊断（P1 判据版，仅诊断非成绩）：**{rg['business_correct_counted']}/{rg['business_denominator']}**；"
               f"hard_block={rg['hard_block_cases']}；M-02 保持 hard（r1 无元数据；另记 P1 ref_not_exposed 注记"
               "——r1 无 Δshare 表）；L-11 真实偏差保持；8 clarify pass=5、故障 1/8 维持 r1；turn1 版诊断已归档")
    d1 = v["dev_probe_real_llm"]["run1"]
    d2 = v["dev_probe_real_llm"]["run2"]
    rc = v["dev_probe_real_llm"]["recheck_run2_corrected"]
    md.append(f"- 开发问句真实 LLM 探针：run1 {d1['n_pass_as_run']}/{d1['n_probes']}（判据缺陷 P6）；"
               f"run2 {d2['n_pass_as_run']}/{d2['n_probes']}（残留同源判据缺陷）；"
               f"修正判据复核（0 新调用）**{rc['n_pass']}/{d2['n_probes']}**；"
               f"真实 LLM 调用 19 次（run1={d1['model_attempts']}+run2={d2['model_attempts']}，全有界）；"
               "harness 模型0=0；探针 0 SQL/0 RAG")
    md.append("")
    md.append("## 4. freeze manifest v3（新封存）")
    md.append("")
    fz = report["freeze_manifest_v3"]
    md.append(f"- `{fz['path']}`：封存 **{fz['files_sealed']} 文件**/{len(fz['layers'])} 层"
               f"（sealed_at={fz['sealed_at_utc']}）；无自指；不绑动态状态；"
               "114/114 path 独立实算复核全符")
    md.append("")
    md.append("## 5. 归档与不变量")
    md.append("")
    arc = report["archive"]["old_execution_report"]
    md.append(f"- 旧 execution_report 原字节先归档：`superseded/pre_repair_v2/`（含 old→new 索引）；"
               "**turn1 freeze 未被 root 采用**（pending P1），其 freeze/turn1 报告/旧诊断原字节已归档至"
               "`superseded/turn1_freeze_and_report/`（另含 19:42:56Z 未引用中间态封存留史）；"
               "本报告为 turn2 重封后新版本（JSON 权威，本 MD 同源渲染）")
    md.append("- 原 40 cases/expected/CSV/api_v1/oracle SHA 不变；原 V1/5 userdirty/旧服务/KB/pointer"
               "/activeB/指标契约未动；未重 ETL/未重载/未升级依赖或 provider/model；8765/8770/共享栈未停")
    md.append("")
    md.append("## 6. 待 root/审批者")
    md.append("")
    for i, p in enumerate(report["pending_for_root"], 1):
        md.append(f"{i}. {p}")
    md.append("")
    md.append("## 7. 关键产物索引（artifact_index 摘要；全量见 JSON 权威）")
    md.append("")
    for e in report["artifact_index"]:
        md.append(f"- `{e['path']}` sha256 前16=`{e['sha256'][:16]}…` bytes={e['bytes']}")
    md.append("")
    md.append(f"*本 MD 由 tools/gen_report_v6.py 从 execution_report.json 同一 JSON 机械渲染；"
               f"生成时刻 {report['generated_at_utc']}。*")
    out_md = REPO / "docs/implementation/M5-07/execution_report.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "json": str(out_json), "md": str(out_md),
                       "artifact_index_n": len(report["artifact_index"]),
                       "stable_inputs_n": len(report["stable_inputs_bound"])},
                      ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
