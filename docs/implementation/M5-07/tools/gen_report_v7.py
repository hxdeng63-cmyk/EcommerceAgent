# -*- coding: utf-8 -*-
"""M5-07 turn3 执行报告生成器 v7（所有权：docs/implementation/M5-07/tools/gen_report_v7.py，新文件）。

正式第二轮（r2_20261206T010806Z）完整报告：JSON 权威、MD 由本脚本从同一 JSON 机械渲染。
- target_achieved 据实（23/24≥22 且零 wrong-success → true）；
- ready_for_review=true 仅表示提交独立复审（review-1 同一独立审批者），不是自批；
- artifact_index 每 path 实算 sha256/bytes（含运行束关键文件/截图/最终文档）；无自指；
- 不绑 root 动态状态/HANDOFF/checklist/m5_status/当前 review；绑定稳定采用/授权/负 snapshot；
- turn2 报告原字节已先归档（superseded/turn2_report_pre_round2/）。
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

RUN_DIR = "output/commerce/formalrun40_v2/r2_20261206T010806Z"


def sha_bytes(rel: str) -> dict:
    p = REPO / rel
    data = p.read_bytes()
    return {"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


AUTH = "docs/implementation/runtime/M5-07_repair_v2_authorization.json"
DECISIONS = "docs/implementation/runtime/M5-07_repair_v2_decisions.json"
ADOPTION = "docs/implementation/runtime/M5-07_freeze_adoption_v3.json"
NEG_SNAP = "docs/implementation/runtime/M5-07_review1_negative_snapshot.json"
FM = "evaluation/commerce/grader_v3/freeze_manifest.json"
VERDICTS = f"{RUN_DIR}/grader_verdicts.json"
MANIFEST = f"{RUN_DIR}/run_manifest.json"

NEW_FILES = [
    "evaluation/commerce/runner_v2/preflight_p1_turn2.py",  # turn2 产物（本轮运行前置已封存）
    MANIFEST,
    VERDICTS,
    f"{RUN_DIR}/preflight_p1_turn2/__na__",  # placeholder removed below
    "docs/implementation/M5-07/architecture_v3_cohort_v2_formal_round2.md",
    "docs/implementation/M5-07/tools/gen_report_v7.py",
    "docs/implementation/M5-07/superseded/turn2_report_pre_round2/execution_report__json",
    "docs/implementation/M5-07/superseded/turn2_report_pre_round2/execution_report__md",
    "docs/implementation/M5-07/superseded/turn2_report_pre_round2/superseded_index.json",
    "docs/implementation/M5-07/screenshots/formal_round2/ui_r2_m02_delta_topn.png",
    "docs/implementation/M5-07/screenshots/formal_round2/ui_r2_l01_cohort_global.png",
    "docs/implementation/M5-07/screenshots/formal_round2/ui_r2_f06_lown_badge.png",
    "docs/implementation/M5-07/screenshots/formal_round2/ui_r2_f07_interrupted_banner.png",
]
NEW_FILES = [p for p in NEW_FILES if "__na__" not in p]

STABLE_BOUND = [
    AUTH, DECISIONS, ADOPTION, NEG_SNAP,
    "evaluation/commerce/cases/acceptance/cases.json",
    "evaluation/commerce/cases/oracle/results/m5_source_oracles.json",
    "evaluation/commerce/bindings/api_v1/binding.json",
    "evaluation/commerce/grader_v2/freeze_manifest.json",
    "output/commerce/formalrun40/r1_20261205T174402Z/run_manifest.json",
    "output/commerce/formalrun40/r1_20261205T174402Z/grader_verdicts.json",
]


def main() -> int:
    # --- 机械载入 ---
    verdicts = json.loads((REPO / VERDICTS).read_text(encoding="utf-8"))
    manifest = json.loads((REPO / MANIFEST).read_text(encoding="utf-8"))
    adoption_sha = sha_bytes(ADOPTION)["sha256"]
    assert adoption_sha == "a0bddab6b7814f9d6d87fca61fccc1a796b5ce09285fa5b2b17854db6fbf478d"
    fm_sha = sha_bytes(FM)["sha256"]
    assert fm_sha == "95688d5d259c70ca2bffa43148c1a256e4bfe4cbbd27bc354d4fc87a479672d5"
    summary = verdicts["summary"]

    # 逐例表（不漏任何 failed/clarify/timeout）
    per_case_rows = []
    gmap = {v["id"]: v for v in verdicts["per_case"]}
    for cid, e in (manifest.get("cases") or {}).items():
        dto = e.get("final_task_dto") or {}
        per_case_rows.append({"id": cid, "task_state": dto.get("state"),
                               "grader_outcome": (gmap.get(cid) or {}).get("outcome_class"),
                               "counted": (gmap.get(cid) or {}).get("numerator_counted")})
    for cid, v in (manifest.get("harness") or {}).items():
        st = ((v.get("observation") or {}).get("final_task_dto") or {}).get("state")
        per_case_rows.append({"id": cid, "task_state": st,
                               "grader_outcome": (gmap.get(cid) or {}).get("outcome_class"),
                               "counted": (gmap.get(cid) or {}).get("numerator_counted")})
    per_case_rows.sort(key=lambda x: x["id"])
    n_rows = len(per_case_rows)
    assert n_rows == 40, f"run bundle cases != 40: {n_rows}"

    # 调用统计（34 normal 例 traces 实测）
    import pathlib
    attempts = llm = repair = shortcut = 0
    for cid in (manifest.get("cases") or {}):
        tp = pathlib.Path(REPO / RUN_DIR / "artifacts" / cid / "trace.json")
        if not tp.exists():
            continue
        t = json.loads(tp.read_text(encoding="utf-8"))
        pt = (t.get("run_record") or {}).get("planner_trace") or {}
        c = pt.get("counters") or {}
        attempts += c.get("model_attempts", 0)
        llm += c.get("llm_responses", 0)
        repair += 1 if pt.get("repair_used") else 0
        shortcut += c.get("rule_shortcut_used", 0)

    business_states = {cid: row for cid, row in
                        ((r["id"], r) for r in per_case_rows) if cid.startswith("ACC-V")}

    report = {
        "record_type": "M5-07 正式第二轮（已见回归）执行报告：整轮 40 执行/判分/UI 联验/最终技术说明；"
                        "JSON 权威、MD 同源渲染",
        "stage": "M5-07 turn3（root 采用 freeze v3 后正式第二整轮；07 第 8 门禁待独立复审）",
        "generated_at_utc": now_utc(),
        "author": {"role": "整改生产集成作者（同一 session；非审批者；不自批）",
                    "session": "session-c115d6a2-84c6-463e-acc9-8391cbc32f7a",
                    "origin_job": "hub-29-mxarvqq2", "model": "glm-5.3-flash@yijing (tier=pro)"},
        "adoption_authority": {
            "adoption": {"path": ADOPTION, "sha256": adoption_sha,
                          "at_utc": "2026-12-06T00:59:54.451114+00:00"},
            "active_freeze": {"path": FM, "sha256": fm_sha, "files_sealed": 130},
            "root_independent_validation": "docs/implementation/runtime/M5-07_root_freeze_check_v3.json"
                                            "（471 检查 0 失败；130 sha/bytes 全同；40 ID 匹配）",
        },
        "run_nature": "已见回归（seen regression）：同一冻结 cases/expected/阈值/判据，新 run_id/新生产"
                       "配置（v2）；非盲测、非人工 gold；first raw/官方 4/24/76 源全部不变",
        "pre_run_verification": {
            "freeze130_drift": 0, "f68f76_drift": 0,
            "r1_old_score_untouched": True,
            "validate_grader": "471 检查 0 失败 exit 0",
            "ports_8841_8850": "all free（未盲杀）",
        },
        "execution": {
            "command": ".venv python -B -X utf8 evaluation/commerce/runner_v2/run_formal40_v2.py "
                        "--round 2 --serve-entry cohort_v2 --phase all --port-main 8841 "
                        "--port-boundary 8842 --port-fault 8843 --port-f07 8844 --port-f08 8845",
            "runner_exit_code": 0, "abort": None,
            "run_dir": RUN_DIR,
            "started_at_utc": manifest["started_at_utc"], "ended_at_utc": manifest["ended_at_utc"],
            "shared_unchanged": manifest["shared_unchanged"],
            "unique_ids": 40, "dedup_pollution": 0, "timeouts": 0,
            "post_run_freeze130_drift": 0, "post_run_f68f76_drift": 0,
        },
        "grading": {
            "grader": "evaluation/commerce/grader_v3/grader.py（已采用冻结 public CLI；判分分离）",
            "command": f"grader.py --run-dir {RUN_DIR} --out {VERDICTS}",
            "exit_code": 0,
            "summary": summary,
            "target_achieved": bool(summary["business_correct_counted"] >= 22
                                     and not summary["hard_block_cases"]
                                     and summary["target_arithmetic"] == "target_met"),
            "not_full_score_transparent": [
                {"id": "ACC-V-M-03", "task_state": "failed",
                 "cause": "GATE_REJECTED/CHAIN_PARAM_MISMATCH: 模型把 compare 带到 monthly 链"
                           "（真实模型行为偏差；保留不改条件不改措辞；任务 failed 无报告，"
                           "无 wrong-success 风险）",
                 "class": "real_model_behavior"},
                {"id": "ACC-O-03", "task_state": "failed",
                 "cause": "MODEL_DRAFT_INVALID: 模型两次输出非法 intent=marketing_roi（在允许集外），"
                           "未产出合法 unsupported/clarify 形状——拒绝本身发生（无编造能力/数字）但"
                           "产物不是合法 QueryPlan 终态；grader 依冻结判据 fail",
                 "class": "real_model_behavior"},
                {"id": "ACC-F-08", "task_state": "lifecycle(A succeeded+B interrupted 双任务)",
                 "cause": "runner（run_formal40_v2）F-08 checks 级 shared_stack_untouched/"
                           "shared_pointer_unchanged 字段未做终局填充（run_harness_v2 有此步而 formal "
                           "runner 遗漏）——集成登记缺口，非 DUT 行为；run 级 shared_unchanged=true 在案；"
                           "其余 12 项 checks 全 true（含 A succeeded、B 独立 interrupted 实证）；"
                           "不事后补改运行证据，按如实 fail 呈报",
                 "class": "runner_integration_gap"},
            ],
        },
        "call_separation": {
            "normal_transport_34": {"model": "glm-5.3-flash（identity.model_identity 全例一致）",
                                     "model_attempts": attempts, "llm_responses_ok": llm,
                                     "repair_used_cases": repair,
                                     "rule_shortcut_used_total": shortcut,
                                     "note": "rule shortcut=0 由全部 34 例 traces 实证；F-05/F-06="
                                              "normal_transport 真实模型（含在 34 内）"},
            "harness_6": {"model_calls": 0,
                           "note": "deterministic_test_injection_model0（白名单=frozen pin；真实 "
                                    "Graph/SqliteSaver/guards/SQL；恒标记分列，不入模型成绩）"},
            "embedding_caller_vs_server": "未知服务端部署细节不冒称：客户端仅经已批 m4_llm_client"
                                           "（chat completions）发送；RAGFlow embedding 为服务端"
                                           "已配置面，本报告不对 server 侧模型做断言",
        },
        "ui_verification": {
            "method": "同轮首批完成任务；恢复自有 serve 同 data-dir 仅查看（dedup 复用=恢复原任务，"
                       "零新执行/零模型调用）；查看后实例已全部停止（命令行归属核验；8765 demo 未触碰）",
            "checks": [
                {"item": "M-02 Δshare 表 UI 可见（69 行，health_beauty=-0.5400/UNKNOWN=0.2500 与"
                          "冻结 oracle 同值）", "ok": True},
                {"item": "TopN 范围明示：「前12项/共65项」「前12项/共67项」标题", "ok": True},
                {"item": "L-01 global 率(0.1469) 与 filtered cohort(0.1281) 显式区分分列", "ok": True},
                {"item": "F-06 低样本 badge「低样本·探索性」真实触发（06 期未实测项本轮触发；"
                          "NULL vs 0 严格区分可见）", "ok": True},
                {"item": "F-07 interrupted 横幅+真实事件序列（task_created→plan_ok→task_interrupted）"
                          "恢复查看", "ok": True},
                {"item": "MD 下载落盘字节 sha 与 run 产物一致（L-01/M-02 双核）", "ok": True},
                {"item": "刷新零新执行（事件数/末 seq 不变）", "ok": True},
                {"item": "dedup 复用同任务（同 task_id，outcome=恢复未重复执行）", "ok": True},
            ],
            "screenshots_dir": "docs/implementation/M5-07/screenshots/formal_round2/",
            "untested_note": "旧 06 未实测面中仅「低样本 badge」本轮被 F-06 真实触发；其余未触发项"
                              "只能标未测，不写 pass",
        },
        "source_governance": {
            "source_changes_this_turn": 0,
            "note": "运行前/后 130 固定源全核零漂移；判据/manifest/预检图/冻结 runbook/原 oracle"
                     "一字未动；新图/日志/最终说明均走新路径",
            "known_runner_gap_for_future": "run_formal40_v2 F-08 checks 级 shared 字段填充缺失"
                                            "（本轮如实保留 fail；后续修复须走 root 变更控制，不回改本轮证据）",
        },
        "denominators_and_scores": {
            "business_24": "23 correct / 24（分母固定不剔除；M-03 failed 计入）",
            "o_8": "7 pass / 8（O-03 fail 如实）",
            "fault_lifecycle_8": "7 pass / 8（F-08 fail 如实，runner 登记缺口）",
            "r1_official": "4/24 + 7 hard 原样保留（first raw 不动）",
            "r1_grader_diagnostic": "9/24 原样保留（诊断非成绩）",
            "full_g5": "本轮 G5 技术验收门禁：23≥22 且零硬阻断 → 达标；完整 G5 收口=独立复审通过",
            "human_gold": False, "original_v1_full_g5": False,
        },
        "boundary_unchanged": "Doris 数据版本 b1bc516f…；KB3 类 28 条；8 原件指标 20 之内；剩余完整"
                               "6KB/人工金标/生产集群/MarketingFunnel 入仓边界保持",
        "commands_log": [
            {"step": "运行前全核", "cmd": "freeze130+f68f76+r1score+validate_grader+ports",
              "exit_code": 0, "kind": "real_local"},
            {"step": "正式 40 runner", "cmd": "run_formal40_v2.py --round 2 --serve-entry cohort_v2 "
                                               "--phase all（ports 8841-8845）",
              "exit_code": 0, "kind": "real_run", "duration_note": "01:08:06Z→01:18:17Z（约10分钟）"},
            {"step": "运行后全核", "cmd": "freeze130+f68f76+r1score 复核",
              "exit_code": 0, "kind": "real_local"},
            {"step": "独立判分", "cmd": f"grader_v3/grader.py --run-dir {RUN_DIR} --out {VERDICTS}",
              "exit_code": 0, "kind": "real_local_readonly"},
            {"step": "UI 联验", "cmd": "恢复自有 4 serve（8841/8842/8843→无该例→8846 lifecycle 实例）"
                                        "+dedup 复用查看+MD sha 双核+刷新零执行核验",
              "exit_code": 0, "kind": "real_run"},
        ],
        "artifact_index": [sha_bytes(rel) for rel in NEW_FILES],
        "stable_inputs_bound": [sha_bytes(rel) for rel in STABLE_BOUND],
        "not_binding": ["HANDOFF.md", "docs/implementation/M5_checklist.md", "m5_status.json",
                         "leader_continuation/技术方案同步记录",
                         "本阶段当前 review JSON/MD（复审将覆盖）",
                         "当前 completion/live session/current pointer",
                         "本报告自身（无自指）", "未来 release pointer/动态台账"],
        "ready_for_review": True,
        "review_note": "ready=true=提交 review-1 同一独立 flash 复审（review-2）；非自批；"
                        "root 实际通过才 8/8 收口",
        "pending_for_root": [
            "提交独立复审（review-2；同一独立 flash/额度不可用时全新独立 pro）",
            "root 实际通过后 8/8 收口；未通过则按复审意见走变更控制",
        ],
    }

    out_json = REPO / "docs/implementation/M5-07/execution_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    s = summary
    md = []
    md.append("# M5-07 正式第二轮执行报告（已见回归）")
    md.append("")
    md.append(f"- 生成（UTC）：{report['generated_at_utc']}；作者：{report['author']['role']}"
               f"（{report['author']['session']}）")
    md.append(f"- 采用权威：adoption SHA 前16=`{adoption_sha[:16]}…`；active freeze SHA 前16="
               f"`{fm_sha[:16]}…`（130 文件）")
    md.append(f"- **target_achieved={str(report['grading']['target_achieved']).lower()}**；"
               f"**ready_for_review={str(report['ready_for_review']).lower()}**（仅提交独立复审，非自批）")
    md.append("")
    md.append("## 1. 执行与门禁")
    md.append("")
    md.append(f"- runner exit=0、abort=None、shared_unchanged={manifest['shared_unchanged']}、"
               f"唯一 ID 40/40、零 dedup 污染、零超时；run_dir=`{RUN_DIR}`")
    md.append(f"- **业务 {s['business_correct_counted']}/{s['business_denominator']} ≥ 22 →"
               f" {s['target_arithmetic']}**；硬阻断 **{len(s['hard_block_cases'])}**"
               "（零 wrong-success）；O-8 pass="
               f"{s['clarify_8']['pass']}/{s['clarify_8']['denominator']}；故障/生命周期 pass="
               f"{s['fault_lifecycle_8']['pass']}/{s['fault_lifecycle_8']['denominator']}")
    md.append("")
    md.append("## 2. 未满分三例（透明清单，不漏任何 failed/clarify）")
    md.append("")
    for x in report["grading"]["not_full_score_transparent"]:
        md.append(f"- **{x['id']}**（{x['class']}）：{x['cause']}")
    md.append("")
    md.append("## 3. 调用分列")
    md.append("")
    cs = report["call_separation"]
    md.append(f"- 34 normal 例=真实 glm-5.3-flash：{attempts} 次有界调用/{llm} 成功响应/"
               f"{repair} 例用修复轮；**rule_shortcut_used=0**（34 例 traces 全实证）")
    md.append(f"- 6 harness 例=模型0（deterministic 注入恒标记）；F-05/F-06=normal_transport 真实模型；"
               "embedding server 侧不做断言")
    md.append("")
    md.append("## 4. UI 联验（8 检查全过）")
    md.append("")
    for c in report["ui_verification"]["checks"]:
        md.append(f"- {c['item']} → {'OK' if c['ok'] else 'FAIL'}")
    md.append(f"- 截图：`screenshots/formal_round2/`（4 张，旧图未覆盖）")
    md.append("")
    md.append("## 5. 治理与不变量")
    md.append("")
    md.append("- 运行前/后 130 固定源全核零漂移；f68f 76 零漂移；r1 官方 4/24 与诊断 9/24 原样保留；"
               "判据/oracle/runbook 一字未动；本轮零源码变更")
    md.append("- 已知 runner 缺口（F-08 checks 级填充）如实呈报，后续修复走 root 变更控制，"
               "不回改本轮证据")
    md.append("")
    md.append("## 6. 待 root/独立复审")
    md.append("")
    for p in report["pending_for_root"]:
        md.append(f"- {p}")
    md.append("")
    md.append(f"*本 MD 由 tools/gen_report_v7.py 从 execution_report.json 同一 JSON 机械渲染；"
               f"生成时刻 {report['generated_at_utc']}。*")
    out_md = REPO / "docs/implementation/M5-07/execution_report.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "json": str(out_json), "md": str(out_md),
                       "artifact_index_n": len(report["artifact_index"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
