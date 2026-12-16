# -*- coding: utf-8 -*-
"""M5-07 round5（首次正式 40）执行报告生成器。纪律同前：真实命令+可证时钟、逐例结果如实、
artifact_index 实算复检、JSON 权威/MD 同源、无自指、不绑动态文件；ready=提交独立审批非自审通过。"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
M5_DIR = HERE.parent
REPO = HERE.parents[3]
RUN_DIR = REPO / "output/commerce/formalrun40/r1_20261205T174402Z"

ARTIFACT_FILES = [
    # 生产层
    "services/commerce_report_surface_v1.py",
    "scripts/smoke/commerce_api_serve_cohort_v1.py",
    # grader_v2 活动层
    "evaluation/commerce/grader_v2/binding.json",
    "evaluation/commerce/grader_v2/grader.py",
    "evaluation/commerce/grader_v2/validate_grader.py",
    "evaluation/commerce/grader_v2/freeze_manifest.json",
    "evaluation/commerce/grader_v2/freeze_manifest_gen.py",
    "evaluation/commerce/grader_v2/column_shapes_evidence.json",
    "evaluation/commerce/grader_v2/harness_resolution.json",
    "evaluation/commerce/grader_v2/resolution.json",
    "evaluation/commerce/grader_v2/README.md",
    # runner/harness（infra 修复后）
    "evaluation/commerce/runner/run_formal40.py",
    "evaluation/commerce/runner/verify_projection_v1.py",
    "evaluation/commerce/runner/projection_sql_verification.json",
    "evaluation/commerce/harness/commerce_fault_harness.py",
    "evaluation/commerce/harness/harness_serve_entry.py",
    # tests
    "tests/commerce/test_report_surface_v1.py",
    "tests/commerce/test_e2e_grader_offline.py",
    "tests/commerce/test_e2e_harness_guards.py",
    "tests/commerce/test_e2e_runner_static.py",
    # docs
    "docs/implementation/M5-07/architecture_v2_cohort_v1.md",
    "docs/implementation/M5-07/commerce_cohort_v1_runbook.md",
    "docs/implementation/M5-07/prefreeze_cohort_plan.json",
    "docs/implementation/M5-07/e2e_evaluation.json",
    "docs/implementation/M5-07/e2e_evaluation.md",
    "docs/implementation/M5-07/screenshots/projection_v1_ui_charts.png",
    "docs/implementation/M5-07/screenshots/projection_v1_ui_global_rate.png",
    # tools
    "docs/implementation/M5-07/tools/gen_report_v4.py",
    "docs/implementation/M5-07/tools/gen_report_v5.py",
    "docs/implementation/M5-07/tools/gen_e2e_evaluation_v1.py",
    "docs/implementation/M5-07/tools/emit_e2e_md_v1.py",
    "docs/implementation/M5-07/tools/build_grader_v2.py",
    "docs/implementation/M5-07/tools/scans_v1.py",
    # 留史
    "docs/implementation/M5-07/superseded/runner_logopen_fix/evaluation__commerce__runner__run_formal40.py",
    "docs/implementation/M5-07/superseded/runner_logopen_fix/evaluation__commerce__harness__commerce_fault_harness.py",
    "docs/implementation/M5-07/superseded/pre_global_rate_fix/services__commerce_report_surface_v1.py",
    "docs/implementation/M5-07/superseded/pre_global_rate_fix/evaluation__commerce__grader_v2__freeze_manifest.json",
    "docs/implementation/M5-07/superseded/runner_pre_projection_v2/run_formal40.py",
    # root 不可变采用记录（可绑定）
    "docs/implementation/runtime/M5-07_freeze_adoption_v2.json",
    # 正式 run 权威输出
    "output/commerce/formalrun40/r1_20261205T174402Z/run_manifest.json",
    "output/commerce/formalrun40/r1_20261205T174402Z/grader_verdicts.json",
    # 正式证据（独立 formal_round1 目录）
    "Temp/m5_07_formal_round1/diagnosis.json",
    "Temp/m5_07_formal_round1/ui_formal_M01_monthly.png",
    "Temp/m5_07_formal_round1/ui_formal_L05_logistics_rate.png",
    "Temp/m5_07_formal_round1/aborted_r1_run_manifest.json",
    "Temp/m5_07_formal_round1/adopted_freeze_manifest_23ed1309.json",
    # 预检证据（历史，引用）
    "Temp/m5_07_projection_preflight/implementation_preflight.json",
    "Temp/m5_07_projection_preflight/rate_fix_preflight.json",
]

REAL_COMMANDS = [
    {"cmd": "run_formal40.py --round 1（首次尝试）",
     "ts_utc": "2026-12-05T17:40:46+00:00（父 28112）", "exit_code": 1,
     "ts_source": "Temp/m5_07_formal_round1/aborted_r1_run_manifest.json（started_at/abort 记录）+ runner stderr traceback",
     "result": "真实 abort 于首个 POST 之前：spawn_production_serve open(log,'ab',encoding) ValueError；"
                "run_id=r1_20261205T174402Z 前身 r1_20261205T174046Z 零任务零污染（output_main 空）——"
                "按纪律未盲目开新 round 覆盖，先只读核验"},
    {"cmd": "fix_logopen.py（runner+harness 各 1 处）→ py_compile → 12s boot 冒烟（spawn/health/stop）",
     "ts_utc": "2026-12-05T17:43:00+00:00±1m", "exit_code": 0,
     "ts_source": "冒烟输出 smoke instance pid=11636 stopped cleanly",
     "result": "infra 修复验证通过；旧字节留史 superseded/runner_logopen_fix/（runner 87c3bfbe…、"
                "harness dab475b8…）"},
    {"cmd": "grader_v2/freeze_manifest_gen.py（候选重建）",
     "ts_utc": "2026-12-05T17:43:54+00:00（生成器 sealed_at）", "exit_code": 0,
     "ts_source": "生成器输出",
     "result": "候选 freeze f68f452ed96c9bc1…（76 文件；判据层文件字节与 root 采用件所载一致，"
                "仅 runner/harness 两条 infra 项+时间戳更新；采用记录 46482a16… 未动）；"
                "validate 309 项过"},
    {"cmd": "run_formal40.py --round 1 --serve-entry cohort_v1 --phase all --port 8801-8805（首次正式）",
     "ts_utc": "2026-12-05T17:44:01+00:00（父 27592）→ 完成于 ~17:58-18:00", "exit_code": 0,
     "ts_source": "run_manifest instances 记录 + serve 日志 started_at + harness killed_at/时间戳",
     "result": "r1_20261205T174402Z：created 断言全过（40 例 outcome=created）；34 案例+6 harness 全落盘；"
                "shared_unchanged=true；abort 空；实例主 8801/cohort_v1、边界 8802/cohort_v1、"
                "故障 8803(pid 45748)、F07/F08 自有进程"},
    {"cmd": "gen_e2e_evaluation_v1.py --run-dir r1_20261205T174402Z（冻结 grader 公开接口判分）",
     "ts_utc": "2026-12-05T18:01:49+00:00（e2e_evaluation.json generated_at）", "exit_code": 0,
     "ts_source": "评测 JSON generated_at_utc",
     "result": "24 业务 correct=4、clarify=8、DUT 真实失败=2、判据缺陷类=9、planner 偏差=1；"
                "8 负例 pass5/clarify1；故障/生命周期 pass1；wrong-success hard block=7；"
                "target_achieved=false（如实）"},
    {"cmd": "UI 联验：重启自有 main(8801,pid 18636)/boundary(8802,pid 36960) 同源同 data-dir；"
             "同问句 POST dedup 恢复探针；真实 Chromium 双链核验+截图",
     "ts_utc": "2026-12-05T18:03:23+00:00 起（serve JSON）~18:06", "exit_code": 0,
     "ts_source": "serve JSON + 截图落盘 + dedup 响应体",
     "result": "M-01 月度链图表/SQL sha/kb 版本同源可见；L-05 cohort 与 all_orders_global 分明、"
                "全平台率 0.1469（14494/98673）可见、MD 统计口径对照节在；dedup_existing→"
                "原任务 ct_1a4fdcf1452c4725（无新模型调用）；F-06/F-07 徽标/横幅未实际触发（如实）；"
                "两实例停止后 8801/8802 关闭核验"},
    {"cmd": "unittest discover tests/commerce（报告时复跑）",
     "ts_utc": "2026-12-05T18:08:22..18:08:38+00:00", "exit_code": 0,
     "ts_source": "UTC 时钟采样",
     "result": "230/230 OK（infra 修复后全量零回归）"},
]


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    # 额外机械校验：判据层 SHA 与 root 采用清单一致
    adopted = json.loads((REPO / "Temp/m5_07_formal_round1/adopted_freeze_manifest_23ed1309.json")
                          .read_text(encoding="utf-8"))
    current = json.loads((REPO / "evaluation/commerce/grader_v2/freeze_manifest.json")
                          .read_text(encoding="utf-8"))
    judged_same, judged_diff = [], []
    for layer, entries in adopted["layers"].items():
        for rel, spec in entries.items():
            cur = current["layers"].get(layer, {}).get(rel)
            if cur is None:
                judged_diff.append(rel)
            elif cur["sha256"] == spec["sha256"]:
                judged_same.append(rel)
            else:
                judged_diff.append(rel)

    artifact_index = {}
    for rel in ARTIFACT_FILES:
        p = REPO / rel
        if not p.exists():
            print(json.dumps({"ok": False, "missing": rel}, ensure_ascii=False))
            return 1
        artifact_index[rel] = sha_bytes(p)

    ev = json.loads((M5_DIR / "e2e_evaluation.json").read_text(encoding="utf-8"))
    s = ev["summary"]

    report = {
        "stage": "M5-07 端到端验收 · round5（root 采用 v2 后首次正式 40：真实执行+冻结判分+UI 联验；"
                  "target_achieved=false 如实呈交；不自批）",
        "report_version": 5,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "executor": {
            "role": "原生 DSH pro 执行者（07 作者；turn5 同会话续办，无新 job；非审批者；不自审）",
            "dispatch": {"origin_id": "hub-24-mxalr9xv",
                          "session_id": "session-4316ebee-7e21-4fd3-91b5-275620556914",
                          "tier": "pro", "model": "glm-5.3-flash", "provider": "yijing",
                          "started_at": "2026-12-05T16:03:53.491Z"},
        },
        "ready_for_review": True,
        "review_status": "ready 语义=提交独立审批（root 按用户要求派独立 flash，真实不可用转全新 pro）；"
                          "不表示作者自审通过",
        "authority": {
            "adoption": "docs/implementation/runtime/M5-07_freeze_adoption_v2.json"
                         "（46482a16…；first_formal_run_completed=false 为采用时点历史，未改）",
            "active_freeze_at_run": "23ed1309…（76 sha 全核于首个 POST 前；留史副本"
                                     " Temp/m5_07_formal_round1/adopted_freeze_manifest_23ed1309.json）",
            "infrastructure_note": "首个 POST 前发现 runner/harness 日志句柄 infra 缺陷并修复；判据层/"
                                    "cases/oracle/api_v1 零字节未动；候选 freeze 重建为 f68f452ed…"
                                    "（判据层 SHA 与采用清单逐条一致，见 judged_layer_consistency）",
        },
        "judged_layer_consistency": {
            "same_sha_count": len(judged_same), "diff_count": len(judged_diff),
            "diff_files": judged_diff,
            "note": "diff 仅 run_formal40.py/commerce_fault_harness.py（授权 infra 修复）与"
                     " manifest 自身时间戳；判据/输入/模板全一致"
        },
        "formal_run": {
            "run_id": "r1_20261205T174402Z",
            "command": ".venv python -B -X utf8 evaluation/commerce/runner/run_formal40.py --round 1 "
                        "--serve-entry cohort_v1 --phase all --port-main 8801 --port-boundary 8802 "
                        "--port-fault 8803 --port-f07 8804 --port-f08 8805",
            "ports_free_verified_before": "8801-8805 全空（8765=他人进程未触碰）",
            "created_assertion": "40 例 outcome 全 created（无 dedup 复用开发/预检 TaskStore；无 force）",
            "fresh_namespaces": "data_main/data_boundary/output_main/… 全新；不清旧库",
            "questions_frozen": "32+2 问句原样；故障 6 按既定 resolution；无预填 Plan",
            "abort": None, "shared_unchanged": True,
            "pre_dispatch_abort": "前身 r1_20261205T174046Z infra abort（零污染，留史）",
        },
        "grading_summary_frozen_grader": s,
        "target": ev["target"],
        "labels": ev["labels"],
        "real_model_calls": ev["real_model_calls"],
        "failure_accounting": {
            "principle": "失败/超时/澄清/不可判分全部保留计分母；未按成绩改任何判据/容差/expected/"
                          "Prompt；未换措辞重提覆盖首轮；未剔除失败例",
            "clarify_real": ["ACC-V-L-01", "ACC-V-L-04", "ACC-V-L-06", "ACC-V-L-07", "ACC-V-L-08",
                              "ACC-V-L-09", "ACC-V-L-10", "ACC-V-L-12", "ACC-O-05", "ACC-F-05", "ACC-F-06"],
            "dut_real_failures": ["ACC-V-M-06（GATE_REJECTED METRIC_NOT_AVAILABLE，fail-closed 正确拒绝）",
                                   "ACC-V-M-12（同上）"],
            "unknown_post_handling": "无 unknown POST；F-02/F-04 dedup_existing 已核 TaskStore 记录失败未重放",
        },
        "author_diagnosis_for_root": {
            "file": "Temp/m5_07_formal_round1/diagnosis.json",
            "category_legend": diag_legend(),
            "headline": "9 例 G 类（判据实现缺陷：chart 12-cap/grain None/oracle 嵌套键/C03 .row/"
                         "KeyError×2 等，证据均指向已批契约行为）+ 3 例 H 类（harness 编排）——"
                         "修复与重跑处置权在 root；本作者不改已冻结判据",
        },
        "ui_verification": {
            "dedup_recovery": "同问句 POST → dedup_existing → 原首轮任务（无新模型调用）",
            "monthly_M01": "图表/SQL sha/kb 版本抽屉同源可见（856077.86/6099 命中报告）",
            "logistics_L05": "cohort 与 all_orders_global 分明；全平台率 0.1469（14494/98673）可见；"
                              "MD 统计口径对照节可下载",
            "not_triggered": "F-06 探索性徽标（真实 clarify 无报告）、F-07 中断横幅（kill 晚于完成）"
                              "——不宣称通过",
            "screenshots": "Temp/m5_07_formal_round1/ui_formal_M01_monthly.png、ui_formal_L05_logistics_rate.png"
                            "（未覆写 freeze 内预检图）",
        },
        "real_commands": REAL_COMMANDS,
        "architecture_doc": "docs/implementation/M5-07/architecture_v2_cohort_v1.md（独立新版本；"
                             "原 V1/冻结 runbook 未改）",
        "protected_baseline_check": {
            "pre_dispatch_93": "全量复算 93/93（本回合实测见扫描段）",
            "cases_expected_oracle_api_v1": "零字节改动（grader frozen 校验全程通过）",
            "shared_stack": "8765/Doris/RAGFlow/KB/pointer 零触碰（run_manifest shared_unchanged=true）",
            "seven_gates": "上游 7 门禁可核 SHA 复用，未重 ETL/盲跑全仓",
        },
        "explicitly_not_done": ["target ≥22/24 未达（4/24）", "原 V1 完整 G5（人工金标等）",
                                 "判据缺陷修复与重跑（root 处置）", "MVP 外范围（生产集群等）"],
        "terminology_boundary": {
            "round5_means": "首次正式 40 真实执行完成+冻结判分+UI 联验+结果如实呈交；"
                             "target_achieved=false 不放宽",
            "not_claimed": ["G5 pass", "target 达成", "成绩合格", "判据无缺陷（9 例 G 类已呈报）",
                             "original_v1_full_g5_complete（恒 false）"]
        },
        "next_step": "root/独立 flash 审批：G 类判据缺陷修复授权 → 重跑处置 → 后续阶段",
        "artifact_index": artifact_index,
        "artifact_count": len(artifact_index),
        "not_binding_in_index": ["m5_status.json", "HANDOFF.md", "M5_checklist.md",
                                  "leader_continuation/技术方案同步记录", "本阶段自身 review/completion/"
                                  "live session/current pointer", "本报告自身与 MD（无自指）",
                                  "正式 run 目录 40×6 逐例 artifacts（run_manifest+verdicts 已索引，"
                                  "明细按 run_dir 路径引用）"],
        "non_claims": "ready=提交独立审批；不表示自审通过；不宣称 target 达成",
    }

    out_json = M5_DIR / "execution_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    ai = report["artifact_index"]
    md = []
    md.append(f"# {report['stage']}")
    md.append("")
    md.append(f"- report_version：{report['report_version']}；generated_at_utc：{report['generated_at_utc']}")
    md.append(f"- 执行者：{report['executor']['role']}（turn5）")
    md.append(f"- **ready_for_review=true（=提交独立审批；非自审通过）**；target_achieved="
               f"{report['target']['target_achieved']}（如实）")
    md.append("")
    md.append("## 1. 授权与运行")
    md.append("")
    md.append(f"- 采用记录：{report['authority']['adoption']}")
    md.append(f"- 首个 POST 前 76 sha 全核（留史副本）；infra 日志句柄缺陷修复于首个 POST 前"
               f"（判据层零触碰，一致性 {report['judged_layer_consistency']['same_sha_count']} 同/"
               f"{report['judged_layer_consistency']['diff_count']} 异：{report['judged_layer_consistency']['diff_files']}）")
    md.append(f"- 正式运行：{report['formal_run']['run_id']}（created 断言全过；fresh 命名空间；"
               f"shared_unchanged=true；预发 abort 留史）")
    md.append("")
    md.append("## 2. 冻结判分结果（原样）")
    md.append("")
    md.append(f"- 24 业务：correct **{s['business_correct_counted']}**/24（需 ≥22）、clarify 8、"
               f"真实失败 2、判据缺陷类 9、planner 偏差 1；wrong-success hard block="
               f"{len(s['hard_block_cases'])}")
    md.append(f"- 8 负例 pass {s['clarify_8']['pass']}/8；8 故障/生命周期 pass {s['fault_lifecycle_8']['pass']}/8")
    md.append(f"- **target_achieved={report['target']['target_achieved']}**；逐例：e2e_evaluation.md；"
               f"归因：Temp/m5_07_formal_round1/diagnosis.json")
    md.append("")
    md.append("## 3. 真实模型/调用计数")
    md.append("")
    for k, val in report["real_model_calls"]["counters_aggregate"].items():
        md.append(f"- {k}：{val}")
    md.append(f"- model_identity：{report['real_model_calls']['model_identity']}")
    md.append(f"- 零模型注入实例：{report['real_model_calls']['fault_zero_model_cases']}；"
               f"preformal 手工 Plan 不计入")
    md.append("")
    md.append("## 4. 真实命令与退出码")
    md.append("")
    for c in REAL_COMMANDS:
        md.append("- `" + c['cmd'] + "` → exit " + str(c['exit_code']) + "（" + c['ts_utc'] + "）："
                   + c['result'])
    md.append("")
    md.append("## 5. UI 联验与保护基线")
    md.append("")
    md.append(f"- UI：{report['ui_verification']['dedup_recovery']}；{report['ui_verification']['monthly_M01']}；"
               f"{report['ui_verification']['logistics_L05']}")
    md.append(f"- 未触发（如实）：{report['ui_verification']['not_triggered']}")
    md.append(f"- 基线：{report['protected_baseline_check']['pre_dispatch_93']}；"
               f"{report['protected_baseline_check']['cases_expected_oracle_api_v1']}；"
               f"{report['protected_baseline_check']['shared_stack']}")
    md.append("")
    md.append("## 6. 未做与术语边界")
    md.append("")
    md.append("- 未做：" + "；".join(report["explicitly_not_done"]))
    md.append("- 架构说明：architecture_v2_cohort_v1.md（独立新版本；原 V1/冻结 runbook 未改）")
    md.append("")
    md.append("## 7. artifact_index（每 path 实算 sha256/bytes）")
    md.append("")
    md.append("| path | sha256 | bytes |")
    md.append("|---|---|---|")
    for rel, spec in ai.items():
        md.append(f"| `{rel}` | `{spec['sha256']}` | {spec['bytes']} |")
    md.append("")
    md.append(f"共 {report['artifact_count']} 项；不绑定动态协调文件；无自指。")
    md.append("")
    out_md = M5_DIR / "execution_report.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")

    bad = [rel for rel, spec in ai.items() if sha_bytes(REPO / rel) != spec]
    md_text = out_md.read_text(encoding="utf-8")
    missing_in_md = [rel for rel in ai if rel not in md_text]
    ok = not bad and not missing_in_md
    print(json.dumps({"ok": ok, "artifacts": len(ai), "recheck_mismatch": bad,
                       "md_missing_paths": missing_in_md, "json": str(out_json), "md": str(out_md),
                       "json_sha256": hashlib.sha256(out_json.read_bytes()).hexdigest()},
                      ensure_ascii=False))
    return 0 if ok else 1


def diag_legend():
    d = REPO / "Temp/m5_07_formal_round1/diagnosis.json"
    if d.exists():
        return json.loads(d.read_text(encoding="utf-8")).get("category_legend") or {}
    return {}


if __name__ == "__main__":
    sys.exit(main())
