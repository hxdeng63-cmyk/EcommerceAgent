# -*- coding: utf-8 -*-
"""M5-07 round2（root 预冻结纠偏续办）执行报告生成器。

纪律同 v1：证据=本会话真实命令输出；artifact_index 每 path 实算 sha256/bytes 并机械复检；
JSON 权威、MD 同源；报告不含自身 hash（无自指）。round2 不宣称 ready_for_review。"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
M5_DIR = HERE.parent
REPO = HERE.parents[3]

ARTIFACT_FILES = [
    # grader_v1 v2 层
    "evaluation/commerce/bindings/grader_v1/binding.json",
    "evaluation/commerce/bindings/grader_v1/grader.py",
    "evaluation/commerce/bindings/grader_v1/validate_grader.py",
    "evaluation/commerce/bindings/grader_v1/README.md",
    "evaluation/commerce/bindings/grader_v1/resolution.json",
    "evaluation/commerce/bindings/grader_v1/freeze_manifest.json",
    "evaluation/commerce/bindings/grader_v1/freeze_manifest_gen.py",
    "evaluation/commerce/bindings/grader_v1/column_shapes_evidence.json",
    "evaluation/commerce/bindings/grader_v1/column_probe.py",
    "evaluation/commerce/bindings/grader_v1/harness_resolution.json",
    # superseded 留史层
    "docs/implementation/M5-07/superseded/prefreeze1/binding.json",
    "docs/implementation/M5-07/superseded/prefreeze1/grader.py",
    "docs/implementation/M5-07/superseded/prefreeze1/README.md",
    "docs/implementation/M5-07/superseded/prefreeze1/resolution.json",
    "docs/implementation/M5-07/superseded/prefreeze1/freeze_manifest.json",
    "docs/implementation/M5-07/superseded/prefreeze1/superseded_index.json",
    # 核心交付
    "docs/implementation/M5-07/prefreeze_cohort_plan.json",
    "docs/implementation/M5-07/prefreeze_cohort_plan.md",
    # harness/runner/tests（本回合未推倒；binding v2 引用后判据自动严格）
    "evaluation/commerce/harness/harness_serve_entry.py",
    "evaluation/commerce/harness/commerce_fault_harness.py",
    "evaluation/commerce/runner/run_formal40.py",
    "tests/commerce/test_e2e_grader_offline.py",
    "tests/commerce/test_e2e_harness_guards.py",
    "tests/commerce/test_e2e_runner_static.py",
    # 本工具
    "docs/implementation/M5-07/commerce_runbook.md",
    "docs/implementation/M5-07/tools/gen_report_v1.py",
    "docs/implementation/M5-07/tools/gen_report_v2.py",
    "docs/implementation/M5-07/tools/scans_v1.py",
]

REAL_COMMANDS = [
    {"cmd": "pwsh: Copy-Item ×5 → docs/implementation/M5-07/superseded/prefreeze1/（逐文件 Get-FileHash 记录）",
     "ts_utc": "2026-12-05T16:24:38+00:00~16:44:43+00:00 之间（会话步时钟界内；精确秒未采样）",
     "exit_code": 0,
     "ts_source": "会话步时钟界；留史字节于 2026-12-05T16:55:00+00:00 复核一致（sha256/bytes 逐文件复算=原始记录）",
     "result": "原字节留史复核一致：binding 9038f784…/36164B；grader 5c9c1e43…/65055B；README 65c03930…/3269B；"
                "resolution fd64596e…/3681B；freeze_manifest 86246ff5…/9839B"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 -m unittest discover -s tests/commerce -p 'test_*.py'",
     "ts_utc": "2026-12-05T16:54:45+00:00", "exit_code": 0,
     "ts_source": "报告时复跑实测（UTC 时钟采样 16:54:45..16:54:59）",
     "result": "211/211 OK（判分器 v2 18 用例；harness 护栏 7；runner 静态 8；既有 00-06 全量零回归）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/bindings/grader_v1/freeze_manifest_gen.py",
     "ts_utc": "2026-12-05T16:53:51+00:00", "exit_code": 0,
     "ts_source": "生成器输出 sealed_at_utc",
     "result": "draft2 索引 58 文件（v2 层+superseded 留史层+completion_plan 层；draft1 86246ff5… 已留史后替换）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/bindings/grader_v1/validate_grader.py",
     "ts_utc": "2026-12-05T16:55:00+00:00", "exit_code": 0,
     "ts_source": "报告时复跑实测（UTC 时钟采样）",
     "result": "255 项机械校验全过（映射完整性/证据覆盖/pin 一致/manifest 全量 SHA/自测可导入）"},
]

ITERATION_NOTES = [
    {"note": "round1 pre-freeze 草案（binding/grader v1）被 root 拒绝其判据策略（pinned 降级 oracle_context+"
              "同记录 split 代替）；本回合先原字节留史（superseded/prefreeze1/，5 文件精确 sha256/bytes）"
              "再实施 v2 严格修正。治理轨迹：resolution.json governance_trail。",
     "class": "root-directed correction"},
    {"note": "v2 判分器自测迭代中发现 _d 判定优先级缺陷（后续 pass 会洗掉 ref_not_exposed 标记）——修正为"
              "fail > ref_not_exposed > pass（仅 fail 可覆盖缺位标记）；随之一处 L-12 policy 漏 "
              "numerator_eligible 补齐。均在封存 draft2 之前。",
     "class": "pre-freeze self-test iteration"},
    {"note": "旧测试三处期望按 v2 语义更新（split 全对不挽救 ref 缺位；L-12 现存面=ref_gap、补齐面=correct；"
              "honest-partial 双变体）——测试期望跟随判据而非放宽判据。",
     "class": "test alignment"},
]


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    fm = json.loads((REPO / "evaluation/commerce/bindings/grader_v1/freeze_manifest.json")
                     .read_text(encoding="utf-8"))
    binding = json.loads((REPO / "evaluation/commerce/bindings/grader_v1/binding.json")
                          .read_text(encoding="utf-8"))
    gap = binding["field_bindings"]["logistics_stats_blocks"]["cohort_surface_gap_finding"]

    artifact_index = {}
    for rel in ARTIFACT_FILES:
        p = REPO / rel
        if not p.exists():
            print(json.dumps({"ok": False, "missing": rel}, ensure_ascii=False))
            return 1
        artifact_index[rel] = sha_bytes(p)

    report = {
        "stage": "M5-07 端到端验收 · round2（root 预冻结纠偏续办：严格判据修正 + 差异留史 + "
                  "报告面最小补齐方案交付；仍禁止正式 40）",
        "report_version": 2,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "executor": {
            "role": "原生 DSH pro 执行者（07 作者；非审批者；不自审）",
            "identity_source": "docs/implementation/runtime/M5-07_fresh_pro_dispatch.json（同会话续办，无新 job）",
            "dispatch": {"origin_id": "hub-24-mxalr9xv",
                          "session_id": "session-4316ebee-7e21-4fd3-91b5-275620556914",
                          "tier": "pro", "model": "glm-5.3-flash", "provider": "yijing",
                          "started_at": "2026-12-05T16:03:53.491Z"},
        },
        "ready_for_review": False,
        "review_status": "不宣称 ready——round2 交付物（严格判据+补齐方案）交 root 决定生产实施范围；"
                          "freeze 仍未获准（draft2 仅为草稿索引）",
        "governance_trail": {
            "round1_rejected_strategy": "binding v1 将 L-02 pinned exclusions 降级 oracle_context 并以同记录 "
                                         "split 字段集合作报告面断言集；L-01/L-10 判不可判分",
            "root_ruling": "所有冻结 numeric_refs 都是适用必验集合；known 字段无实际可核报告位标 "
                            "fail/ref_not_exposed 不判 correct；L-02 exclusions missing_delivered=8 是明确断言；"
                            "不为预期容错重定义 wrong-success",
            "independent_audit": "hub25 / session-2b05fb85-612a-4f68-9450-1dc61ed416d7"
                                  "（Temp/m5_oracle_cohort_audit/；原始CSV三层复算零差异；模型/SQL/网络 0）",
            "original_bytes_preserved": "docs/implementation/M5-07/superseded/prefreeze1/（5 文件+superseded_index.json）",
        },
        "strict_v2_changes": {
            "binding": "全部 L 案例+F-05/F-06 改 pinned_mandatory：每字段唯一绑定位"
                        "（stats.cohort / stats.all_orders_global / stats.m13_global）；"
                        "现存面缺位 → ref_not_exposed → 不判 correct；L-01/L-10 结构差异保留不判 correct"
                        "直至补齐面落地并获 root 审批",
            "grader": "pinned-mandatory 解析器 + ref_not_exposed 状态机（fail > ref_not_exposed > pass）；"
                       "现存面 split 检查继续必验但不挽救 ref 缺位；硬阻断语义原样（R10）",
            "tests": "211/211（含新增：ref_gap 不判 correct、补齐面 correct、补齐面错值硬阻断、"
                      "伪造替代守卫、honest-partial 双变体）",
        },
        "real_commands": REAL_COMMANDS,
        "core_deliverable": {
            "plan": "docs/implementation/M5-07/prefreeze_cohort_plan.json / .md",
            "root_q_answer": gap["finding"],
            "answer_summary": "cohort 级=纯投影丢失（已批 cohort_stats 已算未投影）；"
                                "all_orders 总体/排除原因分列=已批模板存在但商务链从未调用（调用缺口）——"
                                "全部缺失位可由已批模板+已批读路径产出真实数字：零新 SQL、零已批源修改、"
                                "零权限新增、零 oracle 注入",
            "minimal_plan": "纯扩展点（04 run_commerce_graph(fns=...)/05 create_app(runner=...)）："
                             "新增 3 文件（services/commerce_report_surface_v1.py helper、"
                             "scripts/smoke/commerce_api_serve_cohort_v1.py 生产入口、"
                             "tests/commerce/test_report_surface_v1.py 单测）；确切 fns 键/签名/一致性/"
                             "兼容性验证见 plan；交 root 决定实施范围",
        },
        "self_test": {
            "grader_v2": "18 用例全过（ref_gap/补齐面 correct/错值硬阻断/零月双变体/honest-partial 双变体/"
                          "O/F/lifecycle/missing_evidence/汇总算术）",
            "regression": "tests/commerce 全量 211/211 OK（真实退出码 0）",
            "validate_grader": "255 项机械校验全过（exit 0）",
            "freeze_draft2": "58 文件索引（v2 层+superseded 层+completion_plan 层）；root 未接受前仅为草稿",
        },
        "protected_baseline_check": {
            "pre_dispatch_93": "全量复算 93/93 字节一致（problems=[]，本回合实测）",
            "frozen_case_layer": "6 文件 SHA 与 M5_case_adoption 一致（validate A4）",
            "api_binding_layer": "5 文件 SHA 与 M5_api_binding_adoption 一致；历史 pending 标志未改",
            "production_source": "已批源零字节改动（本回合仅新增 docs/evaluation/tests 命名空间文件）",
            "shared_runtime": "D06/D07/KB/pointer 零触碰",
        },
        "explicitly_not_done": ["正式 40", "生产补齐实施（交 root 决定）", "24 次新模型调用",
                                 "UI 链联验", "G5 判定", "freeze 正式获准"],
        "terminology_boundary": {
            "round2_means": "仅指严格判据修正完成+最小方案交付+自测通过；不指向任何验收通过",
            "not_claimed": ["ready_for_review", "40 cases executed", "G5 pass",
                             "original_v1_full_g5_complete（恒 false）", "freeze 已获准"]
        },
        "next_step": "root 裁决 prefreeze_cohort_plan 实施范围 → 下一回合实施+parity 证据+freeze draft3"
                      " → root 核验 → 明令解除正式 40 禁止后执行",
        "artifact_index": artifact_index,
        "artifact_count": len(artifact_index),
        "not_binding_in_index": ["m5_status.json", "HANDOFF.md", "M5_checklist.md",
                                  "leader_continuation/技术方案同步记录", "本阶段自身 review/completion/"
                                  "live session/current pointer", "本报告自身与 MD（无自指）",
                                  "Temp/m5_oracle_cohort_audit（他方独立审计产物，只读引用不入索引）"],
        "non_claims": "本报告不宣称 ready_for_review；不宣称 freeze 获准；不宣称任何验收通过",
    }

    out_json = M5_DIR / "execution_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    ai = report["artifact_index"]
    md = []
    md.append(f"# {report['stage']}")
    md.append("")
    md.append(f"- report_version：{report['report_version']}；generated_at_utc：{report['generated_at_utc']}")
    d = report["executor"]["dispatch"]
    md.append(f"- 执行者：{report['executor']['role']}；origin={d['origin_id']}；session={d['session_id']}"
               f"；{d['tier']}/{d['model']}@{d['provider']}（同会话续办，无新 job）")
    md.append(f"- **ready_for_review=false（不宣称 ready）**；review_status：{report['review_status']}")
    md.append("")
    md.append("## 1. 治理轨迹（round1 拒绝 → round2 修正）")
    md.append("")
    md.append(f"- round1 被拒策略：{report['governance_trail']['round1_rejected_strategy']}")
    md.append(f"- root 裁决：{report['governance_trail']['root_ruling']}")
    md.append(f"- 独立审计依据：{report['governance_trail']['independent_audit']}")
    md.append(f"- 原字节留史：{report['governance_trail']['original_bytes_preserved']}")
    md.append("")
    md.append("## 2. 严格 v2 变更")
    md.append("")
    md.append(f"- binding：{report['strict_v2_changes']['binding']}")
    md.append(f"- grader：{report['strict_v2_changes']['grader']}")
    md.append(f"- tests：{report['strict_v2_changes']['tests']}")
    md.append("")
    md.append("## 3. 核心交付：报告面最小补齐方案")
    md.append("")
    md.append(f"- 方案文件：prefreeze_cohort_plan.json / .md（同源；对象序列化；实算来源 SHA；无动态自指）")
    md.append(f"- root 问题答案：{report['core_deliverable']['answer_summary']}")
    md.append(f"- 最小方案：{report['core_deliverable']['minimal_plan']}")
    md.append("")
    md.append("## 4. 真实命令与退出码")
    md.append("")
    for c in REAL_COMMANDS:
        md.append(f"- `{c['cmd']}` → exit {c['exit_code']}（{c['ts_utc']}；时钟源={c['ts_source']}）：{c['result']}")
    md.append("")
    md.append("## 5. 自测与封存状态")
    md.append("")
    md.append(f"- 判分器 v2：{report['self_test']['grader_v2']}")
    md.append(f"- 回归：{report['self_test']['regression']}")
    md.append(f"- validate：{report['self_test']['validate_grader']}")
    md.append(f"- freeze：{report['self_test']['freeze_draft2']}")
    md.append("")
    md.append("## 6. 迭代记录（如实）")
    md.append("")
    for n in ITERATION_NOTES:
        md.append(f"- [{n['class']}] {n['note']}")
    md.append("")
    md.append("## 7. 保护基线核验")
    md.append("")
    for k, v in report["protected_baseline_check"].items():
        md.append(f"- {k}：{v}")
    md.append("")
    md.append("## 8. 未做与术语边界")
    md.append("")
    md.append("- 未做：" + "；".join(report["explicitly_not_done"]))
    md.append("- 术语：round2 仅指严格判据修正+方案交付+自测通过；original_v1_full_g5_complete=false；"
               "不将 G5/全项目写成已完成")
    md.append("")
    md.append("## 9. artifact_index（每 path 实算 sha256/bytes）")
    md.append("")
    md.append("| path | sha256 | bytes |")
    md.append("|---|---|---|")
    for rel, spec in ai.items():
        md.append(f"| `{rel}` | `{spec['sha256']}` | {spec['bytes']} |")
    md.append("")
    md.append(f"共 {report['artifact_count']} 项；不绑定动态协调文件；无自指。")
    md.append("")
    out_md = M5_DIR / "execution_report.md"
    out_md.write_text("\n".join(md), encoding="utf-8")

    bad = []
    for rel, spec in ai.items():
        got = sha_bytes(REPO / rel)
        if got != spec:
            bad.append(rel)
    md_text = out_md.read_text(encoding="utf-8")
    missing_in_md = [rel for rel in ai if rel not in md_text]
    ok = not bad and not missing_in_md
    print(json.dumps({"ok": ok, "artifacts": len(ai), "recheck_mismatch": bad,
                       "md_missing_paths": missing_in_md,
                       "json": str(out_json), "md": str(out_md),
                       "json_sha256": hashlib.sha256(out_json.read_bytes()).hexdigest()},
                      ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
