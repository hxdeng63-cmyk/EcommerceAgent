# -*- coding: utf-8 -*-
"""M5-07 round1 执行报告生成器（所有权：docs/implementation/M5-07/tools/，新文件）。

纪律：
- 证据=本会话真实命令输出（常量记录；命令/退出码/时钟如实）；生成器只从当前权威 JSON
  （freeze_manifest/binding/validate 结果）渲染，不从旧 MD 复制计数；
- artifact_index 每 path 实算 sha256/bytes，写后机械复检（内外层一致才 exit 0）；
- 报告不含自身 hash（无自指）；MD 由同一 JSON 渲染（同源）。"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
M5_DIR = HERE.parent
REPO = HERE.parents[3]

ARTIFACT_FILES = [
    "evaluation/commerce/bindings/grader_v1/binding.json",
    "evaluation/commerce/bindings/grader_v1/grader.py",
    "evaluation/commerce/bindings/grader_v1/validate_grader.py",
    "evaluation/commerce/bindings/grader_v1/column_probe.py",
    "evaluation/commerce/bindings/grader_v1/column_shapes_evidence.json",
    "evaluation/commerce/bindings/grader_v1/resolution.json",
    "evaluation/commerce/bindings/grader_v1/harness_resolution.json",
    "evaluation/commerce/bindings/grader_v1/freeze_manifest.json",
    "evaluation/commerce/bindings/grader_v1/freeze_manifest_gen.py",
    "evaluation/commerce/bindings/grader_v1/README.md",
    "evaluation/commerce/harness/harness_serve_entry.py",
    "evaluation/commerce/harness/commerce_fault_harness.py",
    "evaluation/commerce/runner/run_formal40.py",
    "tests/commerce/test_e2e_grader_offline.py",
    "tests/commerce/test_e2e_harness_guards.py",
    "tests/commerce/test_e2e_runner_static.py",
    "docs/implementation/M5-07/commerce_runbook.md",
    "docs/implementation/M5-07/tools/gen_report_v1.py",
]

# 本会话真实命令证据（命令/退出码/时钟如实——时钟取自命令产物自身记录/文件 mtime/报告时复跑实测）
REAL_COMMANDS = [
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/bindings/grader_v1/column_probe.py",
     "ts_utc": "2026-12-05T16:12:27+00:00", "exit_code": 0,
     "ts_source": "证据文件 captured_at_utc（column_shapes_evidence.json）",
     "result": "12/12 intent 列形状探针成功（真实只读执行；证据=column_shapes_evidence.json；"
                "当前 active 数据版本 b1bc516f…）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/harness/commerce_fault_harness.py "
             "--workdir Temp/m5_07_harness_selftest/run --offline-guards --clean",
     "ts_utc": "2026-12-05T16:28:11+00:00", "exit_code": 0,
     "ts_source": "结果文件 mtime（Temp/m5_07_harness_selftest/run/harness_offline_result.json）",
     "result": "副本真实护栏：gate_closed→RELEASE_STATE_BLOCKED；pointer_mismatch→"
                "SCHEMA_VERSION_MISMATCH；registry_corrupt→REGISTRY_CORRUPT；clean→QUERYABLE；"
                "共享文件 SHA 记录（零触碰）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 -m unittest discover -s tests/commerce "
             "-p 'test_e2e_*.py'",
     "ts_utc": "2026-12-05T16:38:50+00:00", "exit_code": 0,
     "ts_source": "报告时复跑实测（UTC 时钟采样）",
     "result": "29/29 OK（判分逻辑 14 + harness 护栏 7 + runner 静态 8；首过于 16:35 前后迭代达成）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 -m unittest discover -s tests/commerce -p 'test_*.py'",
     "ts_utc": "2026-12-05T16:39:04+00:00", "exit_code": 0,
     "ts_source": "报告时复跑实测（UTC 时钟采样）",
     "result": "207/207 OK（含既有 00-06 全部 commerce 测试——零回归）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/runner/run_formal40.py "
             "--round 0 --dry-run",
     "ts_utc": "2026-12-05T16:35:17+00:00", "exit_code": 0,
     "ts_source": "run_id 目录名内嵌 UTC 时间戳（r0_20261205T163517Z）",
     "result": "dry-run 通过（无任何 POST；命名空间守卫/端口探测/输入装载验证；"
                "产物=output/commerce/formalrun40/r0_20261205T163517Z/run_manifest.json）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/bindings/grader_v1/freeze_manifest_gen.py",
     "ts_utc": "2026-12-05T16:36:43+00:00", "exit_code": 0,
     "ts_source": "生成器输出 sealed_at_utc",
     "result": "封存 50 文件（首次草稿缺陷见 iteration_notes；重生成成功）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/bindings/grader_v1/validate_grader.py",
     "ts_utc": "2026-12-05T16:38:51+00:00", "exit_code": 0,
     "ts_source": "报告时复跑实测（UTC 时钟采样）",
     "result": "231 项机械校验全过（映射完整性/证据覆盖/pin 一致/manifest 全量 SHA/自测可导入）"},
]

ITERATION_NOTES = [
    {"note": "freeze_manifest 首次草稿将 api/commerce_app.py、api/commerce_router.py 误写为 services/ 前缀"
              "→ 生成器报 missing（ok:false）后仍落盘一份含 missing 字段的废件；已先记录精确原字节"
              "（bytes=9644，sha256=2f6fd25c0a90938fcf1add7e05ca17a121f29dc56322162def4f34f4a439f3cd）"
              "再删除重生成（修正路径后 ok:true）。旧→新索引：废件 2f6fd25c…（已删，字节见本记录）"
              " → 现行 freeze_manifest.json（见 artifact_index）。",
     "class": "self-authored draft superseded before any external reference"},
    {"note": "grader.py 在自测迭代中修复若干实现缺陷（bundle artifacts 包装键、surface_divergence "
              "短路顺序、expected-complete-vs-actual-partial 的归类路径、绝对/相对产物路径），"
              "全部发生在封存（freeze_manifest 生成）之前；封存字节=最终全过状态，"
              "此后未再改动任何被封存文件。",
     "class": "pre-freeze self-test iteration"},
    {"note": "判分逻辑自测初版 10/14 失败→修复后 14/14；失败根因三：测试 bundle 构造器少一层 "
              "artifacts 包装键（测试缺陷）、测试 fixture 的 rate_4dp 用全精度串而真实 facade 为 "
              "4dp 量化串（fixture 与真实形状不符）、fixture 图表未按真实 build_charts 条件渲染。"
              "均为测试侧修正；判分器侧同轮修正见 iteration_notes[1]。",
     "class": "pre-freeze self-test iteration"},
]


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    fm = json.loads((REPO / "evaluation/commerce/bindings/grader_v1/freeze_manifest.json")
                     .read_text(encoding="utf-8"))
    binding = json.loads((REPO / "evaluation/commerce/bindings/grader_v1/binding.json")
                          .read_text(encoding="utf-8"))
    finding = binding["field_bindings"]["logistics_stats_blocks"]["cohort_surface_divergence_finding"]

    artifact_index = {}
    missing = []
    for rel in ARTIFACT_FILES:
        p = REPO / rel
        if not p.exists():
            missing.append(rel)
            continue
        artifact_index[rel] = sha_bytes(p)
    if missing:
        print(json.dumps({"ok": False, "missing": missing}, ensure_ascii=False))
        return 1

    report = {
        "stage": "M5-07 端到端验收 · round1（正式 runner/grader/40 项字段与状态判据/隔离 harness/"
                  "新增 resolution 构建+离线自测+不可变封存）",
        "report_version": 1,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "executor": {
            "role": "原生 DSH pro 执行者（07 作者；非审批者；不自批）",
            "identity_source": "docs/implementation/runtime/M5-07_fresh_pro_dispatch.json（root origin 收据）",
            "dispatch": {"origin_id": "hub-24-mxalr9xv",
                          "session_id": "session-4316ebee-7e21-4fd3-91b5-275620556914",
                          "tier": "pro", "model": "glm-5.3-flash", "provider": "yijing",
                          "started_at": "2026-12-05T16:03:53.491Z",
                          "receipt_note": "status 字段 root 所有；本报告读取于 2026-12-05T16:03-16:4xZ 会话期"},
        },
        "ready_for_review": True,
        "review_status": "awaiting root 分派不同会话独立审批（round1=freeze 核验；正式 40 后另行正式审批）",
        "scope_per_root_instruction": {
            "done_this_round": ["正式 runner（fresh namespace 守卫/created 断言/实例拓扑）",
                                 "正式 grader（40 项字段与状态判据映射 v1 + 机械判分器）",
                                 "12 intent 列形状真实探针证据（U2 落实）",
                                 "隔离 fault/lifecycle harness（6 harness_pending 落实 + 2 边界问句 pin）",
                                 "grader_v1 resolution + harness resolution（新增；不改原 cases/api_v1）",
                                 "离线自测（判分逻辑/真实护栏/静态/回归）与不可变 freeze manifest 封存",
                                 "独立运行说明文档（commerce_runbook.md）"],
            "not_done_this_round": ["正式 40 执行（明令禁止）", "24 次新模型调用（明令不必）",
                                     "UI 链浏览器联验（正式运行观测活动）",
                                     "G5 判定/e2e_evaluation.json（正式运行产物）"],
        },
        "real_commands": REAL_COMMANDS,
        "new_vs_reused": {
            "new_this_round": ["grader_v1 全目录", "evaluation/commerce/harness/",
                                "evaluation/commerce/runner/run_formal40.py",
                                "tests/commerce/test_e2e_*（3 件）", "docs/implementation/M5-07/",
                                "output/commerce/formalrun40/r0_20261205T163517Z（dry-run 产物，非正式 run）",
                                "Temp/m5_07_harness_selftest/（离线护栏自测副本）",
                                "Temp/m5_07_round1_inspect/（只读核查中间产物）"],
            "reused_verified_by_sha": ["冻结 cases/manifest/oracle（6 文件，SHA 与 M5_case_adoption 一致）",
                                        "api_v1 binding 五件（SHA 与 M5_api_binding_adoption 一致）",
                                        "既有 00-06 生产源（只读核 19 文件，入 freeze manifest "
                                        "source_bindings_readonly 层）",
                                        "13 份既有 demo 报告（只读列形状复核；未改未重跑）"],
        },
        "real_vs_simulated": {
            "real_this_round": ["12 次 Doris 只读探针（有界 LIMIT≤2，经已批 execute_approved 治理链）",
                                 "副本真实护栏执行（F-01/F-02/F-04 真实 ClientRefused 码 + "
                                 "F-03 辅面真实 _require_same_snapshots REPORT_SNAPSHOT_DRIFT）",
                                 "全部离线判分逻辑测试（14+15 项）与既有 207 项回归（真实进程退出码 0）"],
            "simulated_or_virtual": ["判分器测试 fixture（虚拟 run bundle；期望值取自冻结 oracle，"
                                      "不产生成绩）", "runner dry-run（零 POST）"],
            "not_executed": ["正式 40 的真实模型/检索/端到端链（含 6 故障案例端到端注入）——round2"],
        },
        "findings_for_root": [
            {"id": "FND-1-cohort-surface-divergence",
             "severity": "需裁决（正式运行前）",
             "finding": finding["finding"],
             "resolution_frozen": finding["resolution_frozen"],
             "affected": finding["affected_cases"],
             "impact": finding["eligible_impact"],
             "request": "L-01/L-10 判『不可判分』（不计分子、非硬阻断）。root 可选：(a) 接受现状"
                         "（可判分上限 22/24，目标达成=可判分例全对）；(b) 授权新增 oracle 附加记录"
                         "（m13 split 口径的 union/全量字段）后另行绑定——不自行实施。",
             "not_changed": "未改冻结 cases/expected/oracle 任何字节；未改生产源码"},
            {"id": "FND-2-f01-real-code",
             "severity": "信息（binding 已按实测冻结）",
             "finding": "gate=closed 的真实拒绝码=RELEASE_STATE_BLOCKED（d06_release.read_release_state "
                         "矛盾检测，先于 C17 预测的 assert_queryable GATE_NOT_OPEN）；binding fault_codes "
                         "ACC-F-01 改为 expected_error_code_any=[RELEASE_STATE_BLOCKED, GATE_NOT_OPEN]，"
                         "两码同语义（gate 未开放拒绝），离线副本实测证据在案",
             "not_changed": "C17 原文件字节未动；仅 grader_v1 binding（本阶段新增件）内冻结实测值"},
            {"id": "FND-3-column-shapes-fully-evidenced",
             "severity": "信息",
             "finding": "C17 遗留『首轮 columns 复核』风险已前置消除：12 intent 列形状经真实只读探针"
                         "全部落证据（含 2016-11 空品类表/缺月行形状），首轮 runner 仍逐例复核防漂移"},
        ],
        "iteration_notes": ITERATION_NOTES,
        "self_test": {
            "grader_offline": "14/14 OK（判分逻辑：对→correct+计分子；错→hard_block；partial 政策；"
                               "surface_divergence；O/F/lifecycle；missing_evidence；汇总算术）",
            "harness_real_guards": "副本真实护栏 7/7 OK（gate/pointer/corrupt/clean/恢复字节/漂移比较器/"
                                    "pin 一致）",
            "runner_static": "8/8 OK（40 ID 三方覆盖/问句逐字一致/命名空间守卫/端口探测/判据完整性）",
            "regression": "tests/commerce 全量 207/207 OK（00-06 既有测试零回归；真实退出码 0）",
            "validate_grader": "231 项机械校验全过（exit 0）",
            "offline_guard_codes": {"gate_closed": "RELEASE_STATE_BLOCKED",
                                     "pointer_mismatch": "SCHEMA_VERSION_MISMATCH",
                                     "registry_corrupt": "REGISTRY_CORRUPT",
                                     "clean": "QUERYABLE"},
        },
        "freeze": {
            "manifest": "evaluation/commerce/bindings/grader_v1/freeze_manifest.json",
            "manifest_sha256": artifact_index["evaluation/commerce/bindings/grader_v1/freeze_manifest.json"]["sha256"],
            "files_sealed": sum(len(v) for v in fm["layers"].values()),
            "layers": {k: len(v) for k, v in fm["layers"].items()},
            "sealed_at_utc": fm["sealed_at_utc"],
            "rule": "正式 40 开始后 grader/映射/冻结 cases 禁止变；发现错误保存首轮失败，修复须新 run_id"
                     "+受影响面重新审批",
        },
        "protected_baseline_check": {
            "frozen_case_layer": "6 文件 SHA 与 M5_case_adoption 记录逐字节一致（validate A4 组）",
            "api_binding_layer": "5 文件 SHA 与 M5_api_binding_adoption 记录一致；历史 api_binding_pending=true 未改",
            "production_source": "19 个已批源文件只读核 SHA（freeze manifest source_bindings_readonly）；零修改",
            "shared_runtime": "D06 三件/D07 两件前后 SHA 一致（harness 自检证据）；共享 Doris/RAGFlow 未触碰",
        },
        "terminology_boundary": {
            "round1_pass_means": "仅指 round1 构建与自测完成并通过自测+待 root freeze 核验",
            "not_claimed": ["40 cases executed", "G5 pass", "24 业务题成绩", "UI 链已验",
                             "original_v1_full_g5_complete（恒 false 直至原 V1 人工金标等条件满足）",
                             "agent_assisted 24 题成绩替代人工金标"],
        },
        "next_step": "root 机械核验 freeze（validate_grader.py 231 项 + manifest SHA 抽核）→ 裁决 FND-1"
                      " → 以 dsh_session_prompt 续办正式运行（grader/映射/冻结 cases 届时禁变）",
        "artifact_index": artifact_index,
        "artifact_count": len(artifact_index),
        "not_binding_in_index": ["m5_status.json", "HANDOFF.md", "M5_checklist.md",
                                  "leader_continuation/技术方案同步记录", "本阶段自身 review/completion/"
                                  "live session/current pointer", "本报告自身与 MD（无自指）"],
        "non_claims": "ready_for_review=true 仅表示提交待审，不代表通过",
    }

    out_json = M5_DIR / "execution_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- MD 同源渲染 ----
    ai = report["artifact_index"]
    md = []
    md.append(f"# {report['stage']}")
    md.append("")
    md.append(f"- report_version：{report['report_version']}；generated_at_utc：{report['generated_at_utc']}")
    d = report["executor"]["dispatch"]
    md.append(f"- 执行者：{report['executor']['role']}；origin={d['origin_id']}；session={d['session_id']}"
               f"；{d['tier']}/{d['model']}@{d['provider']}；started_at={d['started_at']}"
               f"（身份读自 root origin 收据 {report['executor']['identity_source']}）")
    md.append(f"- ready_for_review=true（仅表示提交待审，不代表通过）；review_status：{report['review_status']}")
    md.append("")
    md.append("## 1. 本回合范围（按 root 指令）")
    md.append("")
    md.append("**已做**：" + "；".join(report["scope_per_root_instruction"]["done_this_round"]))
    md.append("")
    md.append("**未做（明令/边界）**：" + "；".join(report["scope_per_root_instruction"]["not_done_this_round"]))
    md.append("")
    md.append("## 2. 真实命令与退出码")
    md.append("")
    for c in REAL_COMMANDS:
        md.append(f"- `{c['cmd']}` → exit {c['exit_code']}（{c['ts_utc']}）：{c['result']}")
    md.append("")
    md.append("## 3. 自测与封存")
    md.append("")
    md.append(f"- 判分逻辑 {report['self_test']['grader_offline']}")
    md.append(f"- 副本真实护栏 {report['self_test']['harness_real_guards']}；实测码："
               + "、".join(f"{k}={v}" for k, v in report["self_test"]["offline_guard_codes"].items()))
    md.append(f"- runner 静态 {report['self_test']['runner_static']}")
    md.append(f"- 回归 {report['self_test']['regression']}")
    md.append(f"- validate_grader {report['self_test']['validate_grader']}")
    md.append(f"- freeze：{report['freeze']['files_sealed']} 文件封存于 {report['freeze']['manifest']} "
               f"（sha256={report['freeze']['manifest_sha256'][:16]}…；层："
               + "、".join(f"{k}={v}" for k, v in report["freeze"]["layers"].items()) + "）")
    md.append("")
    md.append("## 4. 需 root 裁决/知悉的发现")
    md.append("")
    for f in report["findings_for_root"]:
        md.append(f"### {f['id']}（{f['severity']}）")
        md.append("")
        md.append(f"- 发现：{f['finding']}")
        if "resolution_frozen" in f:
            md.append(f"- 已冻结处理：{f['resolution_frozen']}")
        if "impact" in f:
            md.append(f"- 影响：{f['impact']}")
        if "request" in f:
            md.append(f"- 请求：{f['request']}")
        if "not_changed" in f:
            md.append(f"- 未动：{f['not_changed']}")
        md.append("")
    md.append("## 5. 迭代记录（如实）")
    md.append("")
    for n in ITERATION_NOTES:
        md.append(f"- [{n['class']}] {n['note']}")
    md.append("")
    md.append("## 6. 新跑 vs 复用 · 真实 vs 模拟")
    md.append("")
    md.append("- 新增：" + "；".join(report["new_vs_reused"]["new_this_round"]))
    md.append("- 复用（SHA 核后）：" + "；".join(report["new_vs_reused"]["reused_verified_by_sha"]))
    md.append("- 本回合真实：" + "；".join(report["real_vs_simulated"]["real_this_round"]))
    md.append("- 模拟/虚拟：" + "；".join(report["real_vs_simulated"]["simulated_or_virtual"]))
    md.append("- 未执行：" + "；".join(report["real_vs_simulated"]["not_executed"]))
    md.append("")
    md.append("## 7. 保护基线核验")
    md.append("")
    for k, v in report["protected_baseline_check"].items():
        md.append(f"- {k}：{v}")
    md.append("")
    md.append("## 8. 术语边界")
    md.append("")
    md.append("本轮通过仅指 round1 构建自测完成+待核验；original_v1_full_g5_complete=false（原 V1 人工金标等"
               "条件未满足）；agent_assisted 24 题成绩不替代人工金标；不将 G5/全项目写成已完成。")
    md.append("")
    md.append("## 9. artifact_index（每 path 实算 sha256/bytes）")
    md.append("")
    md.append("| path | sha256 | bytes |")
    md.append("|---|---|---|")
    for rel, spec in ai.items():
        md.append(f"| `{rel}` | `{spec['sha256']}` | {spec['bytes']} |")
    md.append("")
    md.append(f"共 {report['artifact_count']} 项；被封存的 grader/harness/runner/tests/源绑定全层明细见 "
               "freeze_manifest.json（本报告不重复罗列）。不绑定：m5_status/HANDOFF/checklist/"
               "leader_continuation/自身 review/completion/live session/current pointer；无自指。")
    md.append("")
    out_md = M5_DIR / "execution_report.md"
    out_md.write_text("\n".join(md), encoding="utf-8")

    # ---- 机械复检：artifact_index 内外层一致 ----
    bad = []
    for rel, spec in ai.items():
        got = sha_bytes(REPO / rel)
        if got != spec:
            bad.append(rel)
    # MD 同源抽核：MD 中 sha256 出现次数 ≥ index 数
    md_text = out_md.read_text(encoding="utf-8")
    missing_in_md = [rel for rel in ai if rel not in md_text]
    ok = not bad and not missing_in_md
    print(json.dumps({"ok": ok, "artifacts": len(ai), "recheck_mismatch": bad,
                       "md_missing_paths": missing_in_md,
                       "json": str(out_json), "md": str(out_md)}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
