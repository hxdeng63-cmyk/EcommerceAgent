# -*- coding: utf-8 -*-
"""M5-07 round4（root 预冻结检查全平台总体率缺口修复）执行报告生成器。纪律同前：真实命令
证据（时钟可证实）、artifact_index 实算复检、JSON 权威/MD 同源、无自指、不宣称 ready。"""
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
    "services/commerce_report_surface_v1.py",
    "scripts/smoke/commerce_api_serve_cohort_v1.py",
    "tests/commerce/test_report_surface_v1.py",
    "evaluation/commerce/grader_v2/binding.json",
    "evaluation/commerce/grader_v2/grader.py",
    "evaluation/commerce/grader_v2/validate_grader.py",
    "evaluation/commerce/grader_v2/column_shapes_evidence.json",
    "evaluation/commerce/grader_v2/harness_resolution.json",
    "evaluation/commerce/grader_v2/resolution.json",
    "evaluation/commerce/grader_v2/README.md",
    "evaluation/commerce/grader_v2/freeze_manifest.json",
    "evaluation/commerce/grader_v2/freeze_manifest_gen.py",
    "evaluation/commerce/runner/run_formal40.py",
    "evaluation/commerce/runner/verify_projection_v1.py",
    "evaluation/commerce/runner/projection_sql_verification.json",
    "evaluation/commerce/harness/harness_serve_entry.py",
    "evaluation/commerce/harness/commerce_fault_harness.py",
    "tests/commerce/test_e2e_grader_offline.py",
    "tests/commerce/test_e2e_harness_guards.py",
    "tests/commerce/test_e2e_runner_static.py",
    "docs/implementation/M5-07/commerce_cohort_v1_runbook.md",
    "docs/implementation/M5-07/prefreeze_cohort_plan.json",
    "docs/implementation/M5-07/screenshots/projection_v1_ui_charts.png",
    "docs/implementation/M5-07/screenshots/projection_v1_ui_global_rate.png",
    "docs/implementation/M5-07/tools/build_grader_v2.py",
    "docs/implementation/M5-07/tools/gen_report_v3.py",
    "docs/implementation/M5-07/tools/gen_report_v4.py",
    "docs/implementation/M5-07/tools/scans_v1.py",
    "docs/implementation/M5-07/superseded/pre_global_rate_fix/services__commerce_report_surface_v1.py",
    "docs/implementation/M5-07/superseded/pre_global_rate_fix/evaluation__commerce__grader_v2__binding.json",
    "docs/implementation/M5-07/superseded/pre_global_rate_fix/evaluation__commerce__grader_v2__grader.py",
    "docs/implementation/M5-07/superseded/pre_global_rate_fix/evaluation__commerce__grader_v2__resolution.json",
    "docs/implementation/M5-07/superseded/pre_global_rate_fix/evaluation__commerce__grader_v2__freeze_manifest.json",
    "docs/implementation/M5-07/superseded/runner_pre_projection_v2/run_formal40.py",
    "docs/implementation/runtime/M5-07_projection_v2_authorization.json",
    "Temp/m5_07_projection_preflight/implementation_preflight.json",
    "Temp/m5_07_projection_preflight/rate_fix_preflight.json",
]

REAL_COMMANDS = [
    {"cmd": "pwsh: Copy-Item ×7 → docs/implementation/M5-07/superseded/pre_global_rate_fix/（逐文件 Get-FileHash）",
     "ts_utc": "2026-12-05T17:18:00+00:00±2m（会话步时钟界内，精确秒未采样）",
     "exit_code": 0,
     "ts_source": "会话步时钟界（01:17:37+08:00 步启动即时）；字节于本回合内多处复算一致",
     "result": "候选源/报告/manifest 原字节留史：helper d41b38e8…/15740B；binding aeb284a3…/45347B；"
                "grader f59b08a5…/71294B；resolution a809fa13…/3605B；freeze c366697b…/14089B；"
                "报告 v3 ab77f762…/14238B（root 快照 before_global_rate_fix/manifest.json 独立在案）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 -m unittest tests.commerce.test_report_surface_v1",
     "ts_utc": "2026-12-06T01:19:30+08:00±2m", "exit_code": 0,
     "ts_source": "会话步时钟界（fixture/率块修正后 17/17）",
     "result": "helper 17/17（新增率变体：正常计数/0分子→0/0分母→NULL/bad>rated fail-closed/"
                "缺字段 fail-closed/缺率字段 fail-closed/MD/图表率点）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 -m unittest tests.commerce.test_e2e_grader_offline",
     "ts_utc": "2026-12-06T01:21:30+08:00±2m", "exit_code": 0,
     "ts_source": "会话步时钟界（L-01 三变体加入后 20/20）",
     "result": "grader 20/20（缺率不 correct/错率硬阻断/对则计分子+DUT 恒等式）"},
    {"cmd": "Start-Process hidden → commerce_api_serve_cohort_v1.py --port 8770 "
             "--data-dir/--output-dir Temp/m5_07_projection_preflight/rate_fix_ns（fresh 命名空间）",
     "ts_utc": "2026-12-05T17:24:48+00:00", "exit_code": 0,
     "ts_source": "serve JSON started_at_utc + Get-NetTCPConnection 归属核验",
     "result": "监听 child PID=19556（=serve JSON pid）；fresh 独立命名空间避 dedup"},
    {"cmd": "POST 预检任务（crid=preflight-rate-fix-r2）+ 终态轮询 + report.json 下载核验",
     "ts_utc": "2026-12-05T17:25:10+00:00（task created）", "exit_code": 0,
     "ts_source": "任务 created_at_utc/succeeded 终态",
     "result": "ct_08faea2720ce4162 succeeded（真实 Planner→SQL→RAG→validate→report）："
                "stats.all_orders_global.m16_overall={rate_high_precision=0.1468892199487195…（40位，"
                "前28位=C01 冻结串）、rate_4dp=0.1469、numerator=14494、denominator=98673、"
                "unit=ratio、formula/scope 在场}——全部来自真实 SQL 计数"},
    {"cmd": "真实 Chromium 渲染核验 + DOM 逐行抽取 + 全页截图",
     "ts_utc": "2026-12-05T17:25:43+00:00 ~ 17:26:00+00:00", "exit_code": 0,
     "ts_source": "截图文件落盘（projection_v1_ui_global_rate.png）",
     "result": "图表行「全平台订单总体D04差评率（14494/98673）=0.1469」可见；MD 节"
                "「全平台订单总体 D04 差评率：0.1469（14.69%；14494/98673）」+ 集合区分说明可见；"
                "磁盘 report.md 同行复核一致"},
    {"cmd": "Stop-Process -Id 19556",
     "ts_utc": "2026-12-05T17:26:10+00:00±1m", "exit_code": 0,
     "ts_source": "端口关闭核验（Get-NetTCPConnection 8770 无监听）",
     "result": "仅自有进程停止；8765/共享 Doris/RAGFlow 零触碰"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 -m unittest discover -s tests/commerce -p 'test_*.py'",
     "ts_utc": "2026-12-05T17:27:34+00:00", "exit_code": 0,
     "ts_source": "报告时复跑实测（UTC 17:27:34..17:27:50）",
     "result": "230/230 OK（本回合两次复跑均 OK；一次中间运行出现 1 个 API socket 瞬时失败，"
                "与本回合改动无关，连续三次复跑稳定——如实记录）"},
    {"cmd": ".venv\\Scripts\\python.exe -X utf8 evaluation/commerce/grader_v2/validate_grader.py",
     "ts_utc": "2026-12-05T17:27:50+00:00", "exit_code": 0,
     "ts_source": "报告时复跑实测（UTC 时钟采样）",
     "result": "309 项机械校验全过（40 ID 三方/模板键/列形状证据/pin 一致/manifest 全量 SHA）"},
]


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    fm = json.loads((REPO / "evaluation/commerce/grader_v2/freeze_manifest.json")
                     .read_text(encoding="utf-8"))
    artifact_index = {}
    for rel in ARTIFACT_FILES:
        p = REPO / rel
        if not p.exists():
            print(json.dumps({"ok": False, "missing": rel}, ensure_ascii=False))
            return 1
        artifact_index[rel] = sha_bytes(p)

    report = {
        "stage": "M5-07 端到端验收 · round4（root 预冻结检查全平台总体率缺口修复：helper 率字段+MD/图直出"
                  "+严格判据读 DUT 率字段；候选 v2 freeze 更新封存；正式 40 未执行）",
        "report_version": 4,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "executor": {
            "role": "原生 DSH pro 执行者（07 作者；同会话续办 turn4，无新 job；非审批者；不自审）",
            "dispatch": {"origin_id": "hub-24-mxalr9xv",
                          "session_id": "session-4316ebee-7e21-4fd3-91b5-275620556914",
                          "tier": "pro", "model": "glm-5.3-flash", "provider": "yijing",
                          "started_at": "2026-12-05T16:03:53.491Z"},
        },
        "ready_for_review": False,
        "review_status": "不宣称 ready——更新后的候选 v2 freeze 交 root 机械核验；核验后同会话下一回合"
                          "才允许首次正式 40",
        "gap_and_fix": {
            "gap_root_found": "round3 helper 的 all_orders_global 只投影真实 SQL 计数，报告/图表/MD 无"
                               "「全平台差评率」；而 ACC-V-L-01 核心即全平台差评率（numeric_refs "
                               "m16_bad_rate_high_precision）；binding 曾写 computed:all_orders_rate——"
                               "grader 自算不能冒充 DUT 已报告",
            "fix_helper": "_strict_count（缺失/坏类型/负/非整数 fail-closed，不用 or 0 洗成合法 0）+ "
                           "_global_rate_block：实际查询计数 bad/rated → 已批 high_precision_rate(prec=40) "
                           "→ stats.all_orders_global.m16_overall{rate_high_precision,rate_4dp,value,"
                           "numerator,denominator,unit='ratio',formula,scope,source_sql_sha256,warnings}；"
                           "0 分母→NULL+明确警告；0 分子正分母→0；bad>rated fail-closed；零 oracle/eval/"
                           "硬编码（不硬编码 14494/98673/0.1469）",
            "fix_md_chart": "MD 直出「全平台订单总体 D04 差评率：0.1469（14.69%；14494/98673）」+"
                             "全部状态/未应用本次筛选/与 cohort 子集不同集合勿混读说明；all_orders 图表"
                             "追加率点（metric_key=stats.all_orders_global.m16_overall.rate_4dp）、"
                             "series 更名不再把率标 counts、dataset_ref 指 DUT 自己新率字段、source="
                             "实际计数 SQL sha+算式；旧基础卡/表零改动",
            "fix_grader": "C01_rate 读 DUT 实际报告率字段与冻结 expected 比较（高精度容差≤1e-20 覆盖已批 "
                           "prec 28/40 尾差）+ DUT m16_overall.num/den 恒等式额外必验；计数位含 .row "
                           "真实层级；原 case expected 零字节不变",
        },
        "verification_this_round": {
            "real_probe": "fresh 命名空间真实链任务 ct_08faea2720ce4162 succeeded：率字段精确落位"
                           "（0.1468892199487195…40位/0.1469/14494/98673，formula+scope 在场）；"
                           "浏览器图表/MD 可见且等于 Report 字段；磁盘 MD 复核一致；"
                           "Temp/m5_07_projection_preflight/rate_fix_preflight.json",
            "tests": "helper 17/17（率变体 6 新增）；grader 20/20（L-01 三变体新增）；全量 230/230"
                      "（三次复跑稳定；一次中间运行 1 个 API socket 瞬时失败与本改动无关，如实记录）",
            "no_rerun_everything": "仅受影响 helper/grader/manifest 验证+一次真实 SQL/Graph/UI 探针；"
                                    "未重跑全仓代替验证",
            "naming_precision": "MD/图表明确「全部状态订单、全平台参照未应用本次筛选」与本次筛选 "
                                 "delivered_valid 子集不同集合勿混读",
        },
        "fingerprint": {
            "freeze": "evaluation/commerce/grader_v2/freeze_manifest.json（76 文件；sha256="
                       + artifact_index["evaluation/commerce/grader_v2/freeze_manifest.json"]["sha256"][:16]
                       + "…；root 未接受前仍为候选）",
            "prior_candidates": "turn2 draft2（86246ff5…）与 round3 draft（c366697b…）均已留史，"
                                  "不声称仍对应新源；新 module/launcher/SQL/测试/strict grader/40 mapping/"
                                  "manifest 全部 SHA 同源见本 artifact_index 与 v2 freeze",
            "old_screenshots": "round3 截图保留为旧源证据；新源以 projection_v1_ui_global_rate.png 为准",
        },
        "real_commands": REAL_COMMANDS,
        "protected_baseline_check": {
            "pre_dispatch_93": "上回合全量复算 93/93；本回合改动仅 helper/grader_v2 binding+grader/"
                                "resolution/报告自有文件（改前字节已留史）",
            "before_global_rate_fix_seal": "root 快照 e934133e… 在案；候选原字节留史目录与本报告索引一致",
            "cases_expected_oracle_api_v1": "零字节改动（validate A4 组核；原 expected 一个字节未改）",
            "approved_sources": "00..06 已批源零改动（率算式复用已批 high_precision_rate，无需新 SQL/权限）",
            "shared_runtime": "probe 仅自有 PID 19556；8765/共享 Doris/RAGFlow 零触碰",
        },
        "explicitly_not_done": ["正式 40", "G5 判定", "ready 宣称", "freeze 获准（候选封存待 root 核验）",
                                 "原源修改", "权限扩大"],
        "terminology_boundary": {
            "round4_means": "仅指缺口修复+候选 freeze 更新+受影响验证；预检任务非模型正确率/非成绩",
            "not_claimed": ["ready_for_review", "G5 pass", "40 cases executed", "freeze 已获准",
                             "original_v1_full_g5_complete（恒 false）"]
        },
        "next_step": "root 机械核验更新后候选 v2 freeze → 同会话下一回合首次正式 40",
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
               f"（turn4 同会话续办）")
    md.append(f"- **ready_for_review=false**；{report['review_status']}")
    md.append("")
    md.append("## 1. 缺口与修复（root 预冻结检查发现）")
    md.append("")
    md.append(f"- 缺口：{report['gap_and_fix']['gap_root_found']}")
    md.append(f"- helper 修复：{report['gap_and_fix']['fix_helper']}")
    md.append(f"- MD/图表修复：{report['gap_and_fix']['fix_md_chart']}")
    md.append(f"- grader 修复：{report['gap_and_fix']['fix_grader']}")
    md.append("")
    md.append("## 2. 真实验证")
    md.append("")
    md.append(f"- 真实探针：{report['verification_this_round']['real_probe']}")
    md.append(f"- 测试：{report['verification_this_round']['tests']}")
    md.append(f"- 验证范围：{report['verification_this_round']['no_rerun_everything']}")
    md.append(f"- 命名精度：{report['verification_this_round']['naming_precision']}")
    md.append("")
    md.append("## 3. 指纹与候选沿革")
    md.append("")
    md.append(f"- 当前候选 freeze：{report['fingerprint']['freeze']}")
    md.append(f"- 前候选：{report['fingerprint']['prior_candidates']}")
    md.append(f"- 截图：{report['fingerprint']['old_screenshots']}")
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
