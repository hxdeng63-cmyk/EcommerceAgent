# -*- coding: utf-8 -*-
"""M5-07 round3（root 投影授权生产实施）执行报告生成器。纪律同前：真实命令证据、
artifact_index 实算复检、JSON 权威/MD 同源、无自指、不宣称 ready。"""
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
    # 生产投影层
    "services/commerce_report_surface_v1.py",
    "scripts/smoke/commerce_api_serve_cohort_v1.py",
    "tests/commerce/test_report_surface_v1.py",
    # grader_v2 活动层
    "evaluation/commerce/grader_v2/binding.json",
    "evaluation/commerce/grader_v2/grader.py",
    "evaluation/commerce/grader_v2/validate_grader.py",
    "evaluation/commerce/grader_v2/column_shapes_evidence.json",
    "evaluation/commerce/grader_v2/harness_resolution.json",
    "evaluation/commerce/grader_v2/resolution.json",
    "evaluation/commerce/grader_v2/README.md",
    "evaluation/commerce/grader_v2/freeze_manifest.json",
    "evaluation/commerce/grader_v2/freeze_manifest_gen.py",
    # runner v2 real mode + SQL 验证
    "evaluation/commerce/runner/run_formal40.py",
    "evaluation/commerce/runner/verify_projection_v1.py",
    "evaluation/commerce/runner/projection_sql_verification.json",
    # harness（未推倒）
    "evaluation/commerce/harness/harness_serve_entry.py",
    "evaluation/commerce/harness/commerce_fault_harness.py",
    # tests
    "tests/commerce/test_e2e_grader_offline.py",
    "tests/commerce/test_e2e_harness_guards.py",
    "tests/commerce/test_e2e_runner_static.py",
    # docs
    "docs/implementation/M5-07/commerce_cohort_v1_runbook.md",
    "docs/implementation/M5-07/prefreeze_cohort_plan.json",
    "docs/implementation/M5-07/screenshots/projection_v1_ui_charts.png",
    "docs/implementation/M5-07/tools/build_grader_v2.py",
    "docs/implementation/M5-07/tools/grader_v2_build_provenance.json",
    # superseded（本回合 runner 修改前字节留史）
    "docs/implementation/M5-07/superseded/runner_pre_projection_v2/run_formal40.py",
    # 授权与预检引用（冻结层已封；报告索引核对在场）
    "docs/implementation/runtime/M5-07_projection_v2_authorization.json",
    "Temp/m5_07_projection_preflight/implementation_preflight.json",
]

REAL_COMMANDS = [
    {"cmd": "pwsh: Copy-Item run_formal40.py → superseded/runner_pre_projection_v2/（Get-FileHash 记录）",
     "ts_utc": "2026-12-06T01:04:20+08:00", "exit_code": 0,
     "ts_source": "会话步时钟界（01:05:07+08:00 步前即时）",
     "result": "runner 修改前字节留史：bytes=16686 sha256=9fee8a18bd30bdec…"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/runner/verify_projection_v1.py",
     "ts_utc": "2026-12-06T01:06:00+08:00", "exit_code": 0,
     "ts_source": "探针输出（26/26，写 projection_sql_verification.json）",
     "result": "真实只读 SQL 26/26 对独立锚（global cohort/all_orders/m13 排除分列/单月/union 去重/"
                "ISO 半开窗）"},
    {"cmd": "Start-Process hidden → scripts/smoke/commerce_api_serve_cohort_v1.py --port 8770",
     "ts_utc": "2026-12-05T17:06:41+00:00", "exit_code": 0,
     "ts_source": "serve JSON started_at_utc + Get-NetTCPConnection 归属核验",
     "result": "监听 child PID=45684（=serve JSON pid；redirector 父 45612）；命令行归属核验一致；"
                "17:10Z Stop-Process 后 8770 关闭核验"},
    {"cmd": "Invoke-WebRequest POST /api/commerce/tasks ×2（专用预检任务）+ 终态轮询 + "
             "artifacts 下载 + 真实 Chromium 渲染核验 + 全页截图",
     "ts_utc": "2026-12-05T17:07:03+00:00 ~ 17:08:36+00:00", "exit_code": 0,
     "ts_source": "任务 created_at_utc/updated_at_utc + 截图文件落盘",
     "result": "r0=真实 Planner 判 clarify（如实）；r1=真实全链 succeeded：stats 八键齐、"
                "cohort=C04 锚精确（6099/6096/3/6075/607）、all_orders_global=C01 锚、m13_global=C03 锚、"
                "5 图 dataset_ref 逐块精确、DOM 逐行同源（截图 projection_v1_ui_charts.png）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 -m unittest tests.commerce.test_report_surface_v1",
     "ts_utc": "2026-12-06T01:04:30+08:00", "exit_code": 0,
     "ts_source": "会话步时钟界（fixture 修正后 9/9）",
     "result": "helper 单测 9/9（恒等式 fail-closed/版本漂移/原面零改动/dataset_ref/业务命名/组装）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 -m unittest discover -s tests/commerce -p 'test_*.py'",
     "ts_utc": "2026-12-05T17:11:56+00:00", "exit_code": 0,
     "ts_source": "报告时复跑实测（UTC 16:54:45 复跑一次 + 17:11:56 复跑一次均 OK）",
     "result": "220/220 OK（helper 9 + grader_v2 判据 18 + harness 7 + runner 静态 8 + 既有全量零回归）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/grader_v2/freeze_manifest_gen.py",
     "ts_utc": "2026-12-05T17:11:46+00:00", "exit_code": 0,
     "ts_source": "生成器输出 sealed_at_utc",
     "result": "v2 freeze 封存 72 文件（grader_v2 活动层/生产投影层/已批模板/源依赖/harness/runner/"
                "tests/cases/api_v1/授权与审计/留史层/runbook）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/grader_v2/validate_grader.py",
     "ts_utc": "2026-12-05T17:12:12+00:00", "exit_code": 0,
     "ts_source": "报告时复跑实测（UTC 时钟采样）",
     "result": "297 项机械校验全过（40 ID 三方/模板键/列形状证据/pin 一致/manifest 全量 SHA/自测导入）"},
]


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    fm = json.loads((REPO / "evaluation/commerce/grader_v2/freeze_manifest.json")
                     .read_text(encoding="utf-8"))
    auth = json.loads((REPO / "docs/implementation/runtime/M5-07_projection_v2_authorization.json")
                       .read_text(encoding="utf-8"))
    artifact_index = {}
    for rel in ARTIFACT_FILES:
        p = REPO / rel
        if not p.exists():
            print(json.dumps({"ok": False, "missing": rel}, ensure_ascii=False))
            return 1
        artifact_index[rel] = sha_bytes(p)

    report = {
        "stage": "M5-07 端到端验收 · round3（root 投影授权生产实施：cohort_v1 变体 + 严格 grader_v2 "
                  "+ runner real mode + 真实预检 + v2 freeze 候选封存；正式 40 未执行）",
        "report_version": 3,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "executor": {
            "role": "原生 DSH pro 执行者（07 作者；同会话续办，无新 job；非审批者；不自审）",
            "dispatch": {"origin_id": "hub-24-mxalr9xv",
                          "session_id": "session-4316ebee-7e21-4fd3-91b5-275620556914",
                          "tier": "pro", "model": "glm-5.3-flash", "provider": "yijing",
                          "started_at": "2026-12-05T16:03:53.491Z"},
        },
        "ready_for_review": False,
        "review_status": "不宣称 ready——v2 freeze 候选交 root 机械核验；核验后同会话下一回合才允许首次正式 40",
        "authorization": {
            "file": "docs/implementation/runtime/M5-07_projection_v2_authorization.json",
            "sha256": auth["basis"]["docs/implementation/M5-07/prefreeze_cohort_plan.json"],
            "plan_basis_sha256_verified": "8542db0acb8cbd9efdb7654abbb027416173d43d9d2ad02fbd3ee9e020459656"
                                           "（本回合实算复检=授权 basis 一致）",
            "new_sql_templates_used": 0,
            "approved_source_changes": 0,
        },
        "production_implementation": {
            "variant": "commerce_api_cohort_v1",
            "files": ["services/commerce_report_surface_v1.py", "scripts/smoke/commerce_api_serve_cohort_v1.py"],
            "seam": "04 run_commerce_graph(fns=...) + 05 create_app(runner=...)；production_runner 注入 fns 后"
                     "转调 CommerceWorker._default_runner（**kw 透传真实 Graph；不复制/不 fake/无关键词路由）",
            "overrides": "仅 logistics_stats/build_logistics_report/build_charts/render_markdown（授权清单内；"
                          "monthly 不 override；planner/analysis/validate/snapshot/require_same/kb/"
                          "candidates/retrieve 未 override；ORACLE_CROSSCHECK 原样 fail-closed）",
            "failclosed_integrity": "恒等式（delivered=m13+排除；late+on_time=m13；m16_overall 计数一致；"
                                     "all_orders rated+unrated=eligible；m13_global base+三排除=total；"
                                     "未过滤计划全局=cohort 重合）+ 数据版本一致——stats wrapper 内 fail-closed，"
                                     "先于 validate_report_chain；validate 后不改落盘 report",
            "naming": "产品面业务命名（订单总体对照/统计范围与排除订单/统计范围/统计口径对照）；"
                       "无『原件必验统计』『grader』等实现词；全平台参照与本次筛选显式分列不冒充",
        },
        "verification_this_round": {
            "real_sql": "26/26 对独立锚（生产真实路径 cohort_stats+render_template/execute_m4；"
                         "含全部月份/州/品类 EXISTS 去重/ISO 半开窗）——projection_sql_verification.json",
            "real_graph_probe": "cohort_v1 入口真实任务 ct_f4e1a876924a463b（真实 LLM→SQL→RAG→validate→report）"
                                 "succeeded：cohort=C04 锚精确、all_orders_global=C01 锚、m13_global=C03 锚、"
                                 "5 图 dataset_ref 逐块精确；真实浏览器 DOM 逐行同源 + 全页截图；"
                                 "第二问句独立 crid 非首轮覆盖； clarify 探针如实记录",
            "unit_and_regression": "helper 9/9；全量 220/220（两次复跑实测）",
            "launcher_discipline": "hidden 启动；监听 child PID=45684 与 serve JSON 一致；命令行归属核验；"
                                    "停止自有进程后 8770 关闭；8765/共享栈零触碰",
            "separation": "生产真实 SQL/图预检 与 故障注入（harness，未推倒） 与 正式 40（未跑） 三面分列",
        },
        "strict_grader_v2": {
            "active_dir": "evaluation/commerce/grader_v2/（v1 候选 root 未接受留史不可用于 formal）",
            "pinned_refs": "全部原 exact numeric_refs 映射到生产面真实位（stats.cohort/all_orders_global/"
                            "m13_global/split）；缺失=fail/ref_not_exposed 不判 correct；无 oracle_context/"
                            "same_record 替代计 correct",
            "freeze": "evaluation/commerce/grader_v2/freeze_manifest.json（72 文件；含 40 字段/状态/partial、"
                       "故障 harness、生产 variant/helper/launcher/所用已批模板、旧已批 sourceSHA、"
                       "本授权与独立审计来源；无自指；不绑 root 动态状态）",
        },
        "real_commands": REAL_COMMANDS,
        "protected_baseline_check": {
            "pre_dispatch_93": "前回合全量复算 93/93；本回合改动面仅新增文件+自有 runner（修改前字节已留史）",
            "before_production_extension_seal_110": "全量复算：110 件中 102 件零漂移；8 件 drift 全部为"
                                                     "授权内自有文件——execution_report.json/.md、"
                                                     "publication_scan.json、security_scan.json（round3 报告"
                                                     "轮换，本目录所有权）；run_formal40.py（root 授权 "
                                                     "real-mode 修改，旧字节 superseded/runner_pre_projection_v2/"
                                                     "9fee8a18… 留史）；test_e2e_grader_offline.py、"
                                                     "test_e2e_runner_static.py（活动判据 grader_v2 指向对齐）。"
                                                     "00..06 已批源零漂移",
            "approved_sources": "00..06 已批源/SQL/契约/reviews/原V1/五件dirty/KB/pointer 零字节改动"
                                 "（helper 经公开接缝；before_production_extension/manifest.json 封存对照）",
            "cases_expected_oracle_api_v1": "零字节改动（validate A4 组核）",
            "shared_runtime": "8765/共享 Doris/RAGFlow 未触碰；probe 仅自有 PID",
        },
        "explicitly_not_done": ["正式 40", "G5 判定", "ready 宣称", "freeze 获准（候选封存待 root 核验）",
                                 "原源任何修改", "权限扩大"],
        "terminology_boundary": {
            "round3_means": "仅指授权范围内生产实现+真实预检+严格判据/freeze 候选交付；"
                             "预检任务非模型正确率、非成绩",
            "not_claimed": ["ready_for_review", "G5 pass", "40 cases executed", "freeze 已获准",
                             "original_v1_full_g5_complete（恒 false）"]
        },
        "next_step": "root 机械核验 v2 freeze（validate 297 项+SHA 抽核）→ 同会话下一回合首次正式 40"
                      "（runner --serve-entry cohort_v1）→ 正式 40 后独立 flash/pro 审批（含新生产源码"
                      "与全部实测审核）",
        "artifact_index": artifact_index,
        "artifact_count": len(artifact_index),
        "not_binding_in_index": ["m5_status.json", "HANDOFF.md", "M5_checklist.md",
                                  "leader_continuation/技术方案同步记录", "本阶段自身 review/completion/"
                                  "live session/current pointer", "本报告自身与 MD（无自指）"],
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
               f"；{d['tier']}/{d['model']}@{d['provider']}（同会话续办）")
    md.append(f"- **ready_for_review=false**；{report['review_status']}")
    md.append("")
    md.append("## 1. 生产实现（root 授权框架内）")
    md.append("")
    md.append(f"- 变体：{report['production_implementation']['variant']}；接缝：{report['production_implementation']['seam']}")
    md.append(f"- overrides：{report['production_implementation']['overrides']}")
    md.append(f"- fail-closed：{report['production_implementation']['failclosed_integrity']}")
    md.append(f"- 命名：{report['production_implementation']['naming']}")
    md.append(f"- 新 SQL 模板：0（授权可选未用）；已批源改动：0 字节")
    md.append("")
    md.append("## 2. 真实验证（生产真实/故障注入/正式未跑 三面分列）")
    md.append("")
    md.append(f"- 真实 SQL：{report['verification_this_round']['real_sql']}")
    md.append(f"- 真实链预检：{report['verification_this_round']['real_graph_probe']}")
    md.append(f"- 单测/回归：{report['verification_this_round']['unit_and_regression']}")
    md.append(f"- 启动纪律：{report['verification_this_round']['launcher_discipline']}")
    md.append("")
    md.append("## 3. 严格 grader_v2 与 v2 freeze")
    md.append("")
    md.append(f"- {report['strict_grader_v2']['active_dir']}：{report['strict_grader_v2']['pinned_refs']}")
    md.append(f"- freeze：{report['strict_grader_v2']['freeze']}")
    md.append("")
    md.append("## 4. 真实命令与退出码")
    md.append("")
    for c in REAL_COMMANDS:
        md.append(f"- `{c['cmd']}` → exit {c['exit_code']}（{c['ts_utc']}；时钟源={c['ts_source']}）：{c['result']}")
    md.append("")
    md.append("## 5. 保护基线核验")
    md.append("")
    for k, v in report["protected_baseline_check"].items():
        md.append(f"- {k}：{v}")
    md.append("")
    md.append("## 6. 未做与术语边界")
    md.append("")
    md.append("- 未做：" + "；".join(report["explicitly_not_done"]))
    md.append("- 术语：预检任务非模型正确率/非成绩；original_v1_full_g5_complete=false")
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
    out_md.write_text("\n".join(md), encoding="utf-8")

    bad = [rel for rel, spec in ai.items() if sha_bytes(REPO / rel) != spec]
    md_text = out_md.read_text(encoding="utf-8")
    missing_in_md = [rel for rel in ai if rel not in md_text]
    ok = not bad and not missing_in_md
    print(json.dumps({"ok": ok, "artifacts": len(ai), "recheck_mismatch": bad,
                       "md_missing_paths": missing_in_md, "json": str(out_json), "md": str(out_md),
                       "json_sha256": hashlib.sha256(out_json.read_bytes()).hexdigest()},
                      ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
