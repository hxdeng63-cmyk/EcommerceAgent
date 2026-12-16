# -*- coding: utf-8 -*-
"""M5-07 freeze manifest v3 生成器（所有权：evaluation/commerce/grader_v3/freeze_manifest_gen.py）。

来源链：候选作者交付 Temp/m5_grader_v3_candidate/candidate_files/freeze_manifest_gen.py
（候选原字节保留），生产集成作者核对后在本命名空间改写为综合 v3 封存面（增改范围见
execution report；候选原 generator 的层结构与 sha_bytes 机制保留）。

封存范围（root 整改授权 M5-07_repair_v2_authorization.json）：v2 生产栈（prompt/policy/
surface/launcher）、grader_v3（含 B6-meta 集成）、harness_v2/runner_v2、复用的已批 v1 投影面、
已批 source deps、固定判据（cases/api_v1/oracle/binding）、候选采纳稳定快照、root 授权与
稳定负 review 快照、首轮 r1 全套证据（原字节不动）、本轮 preflight/重判诊断/探针稳定产物。
manifest 不含自身 hash（无自指）；不绑 root 动态状态文件（HANDOFF/checklist/m5_status/
leader_continuation/当前 review/当前 completion/live session/current pointer/未来 release
pointer——见 not_binding）。生成一次即封存；root 机械核验后作为正式第二轮判据基线。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]

LAYERS = {
    # ---- v3 判据层（候选采纳 + B6-meta 集成 + turn2 P1 强制执行） ----
    "grader_v3_active_layer": [
        "evaluation/commerce/grader_v3/binding.json",
        "evaluation/commerce/grader_v3/grader.py",
        "evaluation/commerce/grader_v3/validate_grader.py",
        "evaluation/commerce/grader_v3/column_shapes_evidence.json",
        "evaluation/commerce/grader_v3/harness_resolution.json",
        "evaluation/commerce/grader_v3/resolution.json",
        "evaluation/commerce/grader_v3/README.md",
        "evaluation/commerce/grader_v3/results/diagnostic_r1_regrade_v3strict_p1.json",
    ],
    # ---- v2 生产栈（本回合新增所有权） ----
    "production_v2_layer": [
        "prompt/commerce/planner_system_v2.md",
        "services/commerce_planner_policy_v2.py",
        "services/commerce_report_surface_v2.py",
        "scripts/smoke/commerce_api_serve_cohort_v2.py",
    ],
    # ---- 复用的已批 v1 投影面（bytes 零改动；只读复用） ----
    "production_v1_reused_readonly": [
        "services/commerce_report_surface_v1.py",
        "scripts/smoke/commerce_api_serve_cohort_v1.py",
    ],
    "approved_templates_used_readonly": [
        "services/sql/m4_stats_cohort.sql",
        "services/sql/m4_stats_global_all.sql",
        "services/sql/m4_m13_global.sql",
    ],
    "production_source_deps_readonly": [
        "services/m4_doris_client.py",
        "services/m4_query_filters.py",
        "services/logistics_review_analysis.py",
        "services/commerce_facade.py",
        "services/commerce_reports.py",
        "services/commerce_contracts.py",
        "services/commerce_worker.py",
        "services/commerce_tasks.py",
        "api/commerce_app.py",
        "api/commerce_router.py",
        "api/static/commerce/commerce.js",
        "api/static/commerce/index.html",
        "scripts/smoke/commerce_api_serve.py",
        "agent/commerce/graph.py",
        "agent/commerce/nodes.py",
        "agent/commerce/planner.py",
        "agent/commerce/schemas.py",
        "services/doris_client.py",
        "services/monthly_analysis.py",
        "services/m4_release.py",
        "services/review_retrieval.py",
        "services/commerce_model.py",
        "services/commerce_events.py",
        "services/commerce_tx.py",
        "services/commerce_knowledge.py",
        "config/contracts/commerce_m5/query_plan.contract.json",
        "config/contracts/commerce_m5/report_chart.contract.json",
    ],
    # ---- harness_v2 / runner_v2（候选 pro28 采纳 + 集成） ----
    "harness_v2_layer": [
        "evaluation/commerce/harness_v2/commerce_fault_harness_v2.py",
        "evaluation/commerce/harness_v2/harness_serve_entry_v2.py",
        "evaluation/commerce/runner_v2/run_harness_v2.py",
    ],
    "runner_v2_layer": [
        "evaluation/commerce/runner_v2/run_formal40_v2.py",
        "evaluation/commerce/runner_v2/policy_v2_devprobe.py",
        "evaluation/commerce/runner_v2/preflight_p1_turn2.py",
    ],
    # ---- 测试层（旧证据不变 + 新 v2/v3） ----
    "tests_layer": [
        "tests/commerce/test_report_surface_v1.py",
        "tests/commerce/test_e2e_grader_offline.py",
        "tests/commerce/test_e2e_harness_guards.py",
        "tests/commerce/test_e2e_runner_static.py",
        "tests/commerce/test_commerce_policy_v2.py",
        "tests/commerce/test_commerce_surface_v2.py",
        "tests/commerce/test_grader_v3_mechfixes.py",
    ],
    "frozen_case_layer": [
        "evaluation/commerce/cases/manifest.json",
        "evaluation/commerce/cases/acceptance/cases.json",
        "evaluation/commerce/cases/development/cases.json",
        "evaluation/commerce/cases/FREEZE.md",
        "evaluation/commerce/cases/oracle/m5_source_oracles.py",
        "evaluation/commerce/cases/oracle/results/m5_source_oracles.json",
        "evaluation/commerce/cases/oracle/validate_cases.py",
    ],
    "api_binding_layer_adopted": [
        "evaluation/commerce/bindings/api_v1/binding.json",
        "evaluation/commerce/bindings/api_v1/manifest.json",
        "evaluation/commerce/bindings/api_v1/resolution.json",
        "evaluation/commerce/bindings/api_v1/validate_bindings.py",
        "evaluation/commerce/bindings/api_v1/README.md",
    ],
    # ---- 授权/候选采纳/审计稳定快照 ----
    "authorization_and_audit_layer": [
        "docs/implementation/runtime/M5-07_repair_v2_authorization.json",
        "docs/implementation/runtime/M5-07_repair_v2_decisions.json",
        "docs/implementation/runtime/M5-07_repair_pro_dispatch.json",
        "docs/implementation/runtime/M5-07_review1_negative_snapshot.json",
        "Temp/m5_round1_failure_diagnosis/diagnosis.json",
        "Temp/m5_round1_grading_diagnosis/diagnosis.json",
        "Temp/m5_grader_v3_candidate/candidate_complete.json",
        "Temp/m5_grader_v3_candidate/CANDIDATE.md",
        "Temp/m5_harness_v2_candidate/candidate_complete.json",
        "Temp/m5_harness_v2_candidate/candidate_complete.md",
        "Temp/m5_harness_v2_candidate/evidence_schema.json",
        "docs/implementation/runtime/M5-07_projection_v2_authorization.json",
        "Temp/m5_07_projection_preflight/implementation_preflight.json",
        "docs/implementation/runtime/M5_snapshots/M5-07/before_production_extension/manifest.json",
        "docs/implementation/runtime/M5_snapshots/M5-07/before_global_rate_fix/manifest.json",
        "docs/implementation/M5-07/prefreeze_cohort_plan.json",
    ],
    # ---- turn1 封存面归档（root 未采用 turn1 freeze——pending P1；原字节留史） ----
    "turn1_superseded_archive_layer": [
        "docs/implementation/M5-07/superseded/turn1_freeze_and_report/grader_v3__freeze_manifest.json",
        "docs/implementation/M5-07/superseded/turn1_freeze_and_report/diagnostic_r1_regrade_v3strict.json",
        "docs/implementation/M5-07/superseded/turn1_freeze_and_report/docs__implementation__M5-07__execution_report.turn1.json",
        "docs/implementation/M5-07/superseded/turn1_freeze_and_report/docs__implementation__M5-07__execution_report.turn1.md",
        "docs/implementation/M5-07/superseded/turn1_freeze_and_report/superseded_index.json",
        "docs/implementation/M5-07/superseded/pre_repair_v2/docs__implementation__M5-07__execution_report.json",
        "docs/implementation/M5-07/superseded/pre_repair_v2/docs__implementation__M5-07__execution_report.md",
        "docs/implementation/M5-07/superseded/pre_repair_v2/superseded_index.json",
    ],
    # ---- 本轮 preflight/验证稳定产物（新命名空间；生成即冻结） ----
    "repair_round_preflight_layer": [
        "output/commerce/harness_v2_preflight/h2c1_20261205T191246Z/run_manifest_v2.json",
        "output/commerce/formalrun40_v2/r2_20261205T191411Z/run_manifest.json",
        "output/commerce/policy_v2_devprobe/20261205T192059Z/probe_result.json",
        "output/commerce/policy_v2_devprobe/20261205T192319Z/probe_result.json",
        "output/commerce/policy_v2_devprobe/20261205T192319Z/recheck_with_corrected_criteria.json",
        "output/commerce/preflight_p1_turn2/20261205T194140Z/run_manifest.json",
        "output/commerce/preflight_p1_turn2/20261205T194140Z/preflight_result.json",
        "output/commerce/preflight_p1_turn2/20261205T194140Z/grader_verdicts.json",
        "output/commerce/preflight_p1_turn2/20261205T194140Z/artifacts/plan.json",
        "output/commerce/preflight_p1_turn2/20261205T194140Z/artifacts/report.json",
        "output/commerce/preflight_p1_turn2/20261205T194140Z/artifacts/report.md",
    ],
    # ---- 首轮 r1 全套（原路径原字节；只读引用） ----
    "first_run_r1_immutable_layer": [
        "output/commerce/formalrun40/r1_20261205T174402Z/run_manifest.json",
        "output/commerce/formalrun40/r1_20261205T174402Z/grader_verdicts.json",
        "evaluation/commerce/grader_v2/freeze_manifest.json",
        "evaluation/commerce/grader_v2/grader.py",
        "evaluation/commerce/grader_v2/binding.json",
        "evaluation/commerce/grader_v2/validate_grader.py",
        "evaluation/commerce/grader_v2/harness_resolution.json",
        "evaluation/commerce/grader_v2/resolution.json",
    ],
    # ---- 旧 harness/runner（v1，已批面，只读引用） ----
    "harness_v1_readonly": [
        "evaluation/commerce/harness/harness_serve_entry.py",
        "evaluation/commerce/harness/commerce_fault_harness.py",
    ],
    "runner_v1_readonly": [
        "evaluation/commerce/runner/run_formal40.py",
        "evaluation/commerce/runner/verify_projection_v1.py",
        "evaluation/commerce/runner/projection_sql_verification.json",
    ],
    "ui_evidence_layer": [
        "docs/implementation/M5-07/screenshots/projection_v1_ui_charts.png",
        "docs/implementation/M5-07/screenshots/projection_v1_ui_global_rate.png",
    ],
    "superseded_candidates_layer": [
        "docs/implementation/M5-07/superseded/prefreeze1/binding.json",
        "docs/implementation/M5-07/superseded/prefreeze1/grader.py",
        "docs/implementation/M5-07/superseded/prefreeze1/README.md",
        "docs/implementation/M5-07/superseded/prefreeze1/resolution.json",
        "docs/implementation/M5-07/superseded/prefreeze1/freeze_manifest.json",
        "docs/implementation/M5-07/superseded/prefreeze1/superseded_index.json",
        "docs/implementation/M5-07/superseded/runner_pre_projection_v2/run_formal40.py",
        "docs/implementation/M5-07/superseded/pre_global_rate_fix/evaluation__commerce__grader_v2__grader.py",
    ],
    "runbook_layer": [
        "docs/implementation/M5-07/commerce_cohort_v1_runbook.md",
        "docs/implementation/M5-07/commerce_cohort_v2_runbook.md",
        "docs/implementation/M5-07/architecture_v2_cohort_v1.md",
    ],
}


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    out = HERE / "freeze_manifest.json"
    if out.exists():
        print(json.dumps({"ok": False,
                           "abort": f"freeze_manifest.json 已存在（不可覆盖；变更须归档+受影响重审）: {out}"},
                          ensure_ascii=False))
        return 2
    manifest = {
        "record_type": "M5-07 v3 freeze manifest turn2 重封存（P1 裁决执行：M-02 Δshare 生产真实投影"
                        "+判据强制；v2 生产栈+grader_v3+harness_v2/runner_v2+固定判据+候选采纳快照"
                        "+root 授权/补充裁决；由生产集成作者生成并交 root 机械核验；非成绩非审批；"
                        "不可自指；不绑 root 动态状态；turn1 freeze 未被采用，原字节已归档）",
        "turn2_decisions": "docs/implementation/runtime/M5-07_repair_v2_decisions.json"
                            "（SHA=a34c2e4684cd4cb7b65dc3caa4d6990ee8bcfd946577f54df2cb8c57b1931ccc）",
        "sealed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "author_session": "session-c115d6a2-84c6-463e-acc9-8391cbc32f7a",
        "author_origin_job": "hub-29-mxarvqq2",
        "authorization": "docs/implementation/runtime/M5-07_repair_v2_authorization.json",
        "authorization_sha256": sha_bytes(REPO / "docs/implementation/runtime/M5-07_repair_v2_authorization.json")["sha256"],
        "variant": "commerce_api_cohort_v2",
        "production_v2": {
            "prompt": "prompt/commerce/planner_system_v2.md（复制旧 prompt 安全边界+缺省比较组/"
                       "per-intent 指标表）",
            "policy": "services/commerce_planner_policy_v2.py（failclosed 注册自检；真实 "
                       "CommercePlanner(prompt_path=v2)；provider/model/预算/读超时=旧默认零改）",
            "surface": "services/commerce_report_surface_v2.py（logistics 复用已批 v1 函数原样；"
                        "monthly 链 chart_display 截断元数据+前N/共M标题+原渲染直走）",
            "launcher": "scripts/smoke/commerce_api_serve_cohort_v2.py（8771；output/commerce_cohort_v2）",
            "seam": "04 run_commerce_graph(planner=,fns=) + 05 create_app(runner=)（零已批源改动）",
            "default_port": 8771,
        },
        "grader_v3_status": "候选 pro27 采纳（SHA+diff 核对）+ 集成者增改：B6-meta（root BF02/D6）"
                             "+ P1 强制执行（root turn2 裁决：M-02 Δshare 缺席=ref_not_exposed）",
        "harness_v2_status": "候选 pro28 采纳（SHA+证据核对）；最终命名空间真实运行验证 "
                              "h2c1_20261205T191246Z（6/6 pass，shared_unchanged=true）",
        "p1_turn2_status": "生产真实投影+判据强制贯通实证：端到端 preflight "
                            "output/commerce/preflight_p1_turn2/20261205T194140Z（真实链 succeeded；"
                            "category_delta 69 行 0 错配 vs 冻结 oracle；grader_v3 M-02=correct 计分子）",
        "candidate_adoption": {
            "grader_v3_candidate": "Temp/m5_grader_v3_candidate/candidate_complete.json（owner="
                                    "session-28b63d9e；候选目录原字节保留）",
            "harness_v2_candidate": "Temp/m5_harness_v2_candidate/candidate_complete.json（owner="
                                     "session-3dd0e58c；候选目录原字节保留）",
        },
        "first_run_r1": "output/commerce/formalrun40/r1_20261205T174402Z（原 76 文件/旧 score 原路径"
                         "原字节不动；grader_verdicts.json sha=28ae8a89ffe9dab67b56cb679b41da9dbaddc1"
                         "01d3a1eca51ca4278d5c3aa4ad）",
        "r1_regrade_diagnostic": "evaluation/commerce/grader_v3/results/"
                                  "diagnostic_r1_regrade_v3strict_p1.json（仅诊断：9/24；"
                                  "M-02/03/04/09 因 r1 无 chart_display 元数据保持 hard；"
                                  "M-02 另记 P1 ref_not_exposed 注记（r1 无 Δshare 表）；"
                                  "L-11 真实偏差保持；不构成新成绩；turn1 版诊断已归档）",
        "frozen_inputs_consistency": {
            "case_manifest_sha": sha_bytes(REPO / "evaluation/commerce/cases/manifest.json"),
            "api_binding_manifest_sha": sha_bytes(REPO / "evaluation/commerce/bindings/api_v1/manifest.json"),
        },
        "layers": {},
        "not_binding": ["m5_status.json", "HANDOFF.md", "docs/implementation/M5_checklist.md",
                         "leader_continuation/技术方案同步记录",
                         "本阶段自身 review/completion/live-session/current pointer（将复审覆盖）",
                         "未来 release pointer/动态台账",
                         "本 manifest 自身（无自指）",
                         "execution_report（报告绑 freeze，反向不自指）",
                         "docs/implementation/M5-07/execution_report.json 与 .md 当前版"],
        "no_self_reference": "本 manifest 不含自身 hash",
        "validation_entry": "evaluation/commerce/grader_v3/validate_grader.py（exit 0=全过）",
    }
    missing = []
    for layer, files in LAYERS.items():
        entries = {}
        for rel in files:
            p = REPO / rel
            if not p.exists():
                missing.append(rel)
                continue
            entries[rel] = sha_bytes(p)
        manifest["layers"][layer] = entries
    if missing:
        manifest["missing"] = missing
        out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({"ok": False, "missing": missing}, ensure_ascii=False))
        return 1
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(len(v) for v in manifest["layers"].values())
    print(json.dumps({"ok": True, "out": str(out), "files_sealed": total,
                       "sealed_at": manifest["sealed_at_utc"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
