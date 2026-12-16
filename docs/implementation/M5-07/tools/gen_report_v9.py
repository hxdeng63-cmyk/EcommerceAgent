# -*- coding: utf-8 -*-
"""M5-07 turn5（正式 r3）执行报告生成器 v9（所有权：docs/implementation/M5-07/tools/gen_report_v9.py，新文件）。

JSON 权威、MD 同源渲染。总体 target_achieved 含 8negative/8fault 硬条件（不只 business）：
r3 = 24/24 + 8/8 + 4/8 → **false**（F-01..F-04 唯一失败项=runner_v3 after 快照缺失集成缺陷，
冻结159不可改，须 root 变更控制）；ready_for_review=false；r1/r2 原字节保留。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]

RUN_DIR = "output/commerce/formalrun40_v3/r3_20261206T020727Z"
AUTH = "docs/implementation/runtime/M5-07_repair_round3_authorization.json"
ADOPT_V4 = "docs/implementation/runtime/M5-07_freeze_adoption_v4.json"
ROOT_CHECK_V4 = "docs/implementation/runtime/M5-07_root_freeze_check_v4.json"
R3FM = "evaluation/commerce/round3/freeze_manifest.json"
VERDICTS = f"{RUN_DIR}/grader_verdicts.json"
MANIFEST = f"{RUN_DIR}/run_manifest.json"

NEW_FILES = [
    "evaluation/commerce/runner_v3/run_formal40_v3.py",
    "evaluation/commerce/runner_v3/preflight_round3_v3.py",
    "evaluation/commerce/round3/freeze_manifest_gen.py",
    "evaluation/commerce/round3/validate_round3.py",
    R3FM,
    "tests/commerce/test_round3_v3_modules.py",
    MANIFEST,
    VERDICTS,
    "docs/implementation/M5-07/formal_round3_results_and_ops.md",
    "docs/implementation/M5-07/tools/gen_report_v9.py",
    "docs/implementation/M5-07/superseded/turn4_report_pre_round3run/execution_report__json",
    "docs/implementation/M5-07/superseded/turn4_report_pre_round3run/execution_report__md",
    "docs/implementation/M5-07/superseded/turn4_report_pre_round3run/superseded_index.json",
    "docs/implementation/M5-07/superseded/round3_freeze_intermediates/freeze_manifest.intermediate_195858Z.json",
    "docs/implementation/M5-07/screenshots/formal_round3/ui_r3_m02_delta_section_titled.png",
    "docs/implementation/M5-07/screenshots/formal_round3/ui_r3_m02_delta_section.png",
    "docs/implementation/M5-07/screenshots/formal_round3/ui_r3_m03_succeeded_reuse.png",
    "docs/implementation/M5-07/screenshots/formal_round3/ui_r3_o03_unsupported_envelope.png",
    f"{RUN_DIR}/health_evidence/ACC-F-08/health_pre.json",
    f"{RUN_DIR}/health_evidence/ACC-F-08/health_post.json",
    f"{RUN_DIR}/health_evidence/ACC-F-08/health_derived.json",
    "Temp/m5_repair_v2_checks/r3_shared_diff.py",
    "Temp/m5_repair_v2_checks/r3_grade_detail.py",
    "Temp/m5_repair_v2_checks/f01_detail.py",
]

STABLE_BOUND = [
    ADOPT_V4, ROOT_CHECK_V4, AUTH,
    "docs/implementation/runtime/M5-07_repair_v2_authorization.json",
    "docs/implementation/runtime/M5-07_repair_v2_decisions.json",
    "docs/implementation/runtime/M5-07_review2_negative_snapshot.json",
    "evaluation/commerce/grader_v3/freeze_manifest.json",
    "evaluation/commerce/cases/acceptance/cases.json",
    "evaluation/commerce/cases/oracle/results/m5_source_oracles.json",
    "evaluation/commerce/bindings/api_v1/binding.json",
    "output/commerce/formalrun40/r1_20261205T174402Z/grader_verdicts.json",
    "output/commerce/formalrun40_v2/r2_20261206T010806Z/grader_verdicts.json",
    "output/commerce/formalrun40_v2/r2_20261206T010806Z/run_manifest.json",
]


def sha_bytes(rel: str) -> dict:
    p = REPO / rel
    data = p.read_bytes()
    return {"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def main() -> int:
    verdicts = json.loads((REPO / VERDICTS).read_text(encoding="utf-8"))
    manifest = json.loads((REPO / MANIFEST).read_text(encoding="utf-8"))
    adoption_sha = sha_bytes(ADOPT_V4)["sha256"]
    assert adoption_sha == "1b0c4ac46cc86a17a05c21ee55788c409575177e4f6e155f2f3732739f6dd4ea"
    fm_sha = sha_bytes(R3FM)["sha256"]
    assert fm_sha == "f6fcd5c18a23f572a23eb31da6151a3b76a0f36b36ad53eb06a49341769bcda7"
    s = verdicts["summary"]

    # 总体判定：business>=22 且零硬阻断 且 8negative 全过 且 8fault 全过
    overall = (s["business_correct_counted"] >= 22
                and not s["hard_block_cases"]
                and s["clarify_8"]["pass"] == s["clarify_8"]["denominator"]
                and s["fault_lifecycle_8"]["pass"] == s["fault_lifecycle_8"]["denominator"])

    per_case_rows = []
    gmap = {v["id"]: v for v in verdicts["per_case"]}
    for cid, e in (manifest.get("cases") or {}).items():
        dto = e.get("final_task_dto") or {}
        per_case_rows.append({"id": cid, "task_state": dto.get("state"),
                               "grader_outcome": (gmap.get(cid) or {}).get("outcome_class")})
    for cid, v in (manifest.get("harness") or {}).items():
        st = ((v.get("observation") or {}).get("final_task_dto") or {}).get("state")
        per_case_rows.append({"id": cid, "task_state": st,
                               "grader_outcome": (gmap.get(cid) or {}).get("outcome_class")})
    per_case_rows.sort(key=lambda x: x["id"])
    assert len(per_case_rows) == 40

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

    f08 = manifest["harness"]["ACC-F-08"]
    report = {
        "record_type": "M5-07 正式第三轮（r3）执行报告：整轮 40/判分/UI/结果与治理；JSON 权威 MD 同源",
        "stage": "M5-07 turn5（root 采用 round3 freeze v4 后正式第三整轮；已见回归非盲测）",
        "generated_at_utc": now_utc(),
        "author": {"role": "整改生产集成作者（同一 session；非审批者；不自批）",
                    "session": "session-c115d6a2-84c6-463e-acc9-8391cbc32f7a",
                    "origin_job": "hub-29-mxarvqq2"},
        "adoption_authority": {
            "adoption_v4": {"path": ADOPT_V4, "sha256": adoption_sha,
                             "at_utc": "2026-12-06T02:05:32+00:00",
                             "formal_round3_authorized": True,
                             "before_any_formal_round3_POST": True},
            "root_check_v4": {"path": ROOT_CHECK_V4,
                               "sha256": "72531d21724b997009771c2d32970ad065db7ded1fc23f0590da9a3e1f6d14ce",
                               "checks": 1604, "failures": 0},
            "active_freeze": {"path": R3FM, "sha256": fm_sha, "files": 159},
        },
        "run_nature": "已见回归：同一冻结 cases/expected/判据，新 run_id/新生产配置 v3；非盲测非人工 gold",
        "pre_run_verification": {"round3_159_drift": 0, "old76_drift": 0,
                                  "r1_r2_score_untouched": True,
                                  "validator": "1604 checks 0 fail",
                                  "ports_8871_8880": "all free",
                                  "formal_r3_dir_absent_before": True},
        "execution": {
            "command": "run_formal40_v3.py --round 3 --serve-entry cohort_v3 --phase all "
                        "--port-main 8871 --port-boundary 8872 --port-fault 8873 "
                        "--port-f07 8874 --port-f08 8875",
            "runner_exit_code": 0, "abort": None, "run_dir": RUN_DIR,
            "started_at_utc": manifest["started_at_utc"], "ended_at_utc": manifest["ended_at_utc"],
            "unique_ids": 40, "dedup_pollution": 0, "timeouts": 0,
            "post_run_round3_159_drift": 0, "post_run_old76_drift": 0,
            "unicode_decode_noise": "外层控制台 GBK 解码噪音再现（如实分层记录）；runner exit=0、"
                                     "证据束核验为准；冻结代码未修、异常不当不存在",
        },
        "grading": {
            "grader": "evaluation/commerce/grader_v3/grader.py（固定公开 CLI；判分分离）",
            "exit_code": 0, "summary": s,
            "business_gate": "24/24 correct ≥22 → target_met；零 wrong-success",
            "negative_gate": "8/8 pass（O-03 闭合：哨兵信封合法拒绝）",
            "fault_gate": "4/8 pass（F-05/06/07/08 过；F-01..F-04 因 runner 集成缺陷 fail）",
            "overall_target_achieved": overall,
            "focal_cases_closed": {
                "M-03": "succeeded（r2 GATE_REJECTED → 本轮 ready month_pair_compare 无 compare；"
                         "plan.json params 无 compare/needs_reviews/metrics_logistics）",
                "O-03": "合法拒绝（r2 MODEL_DRAFT_INVALID → 本轮 plan_rejected/UNSUPPORTED_INTENT；"
                         "plan.json={status:unsupported,chain:monthly_ops,intent:unsupported,"
                         "rejected_reason:UNSUPPORTED_INTENT,params:{}} 哨兵信封逐字）",
                "F-08": "pass（checks 全 true 无 None；真实 pre/post 健康+容器 identity/StartedAt+"
                         "pointer SHA 证据推导；零手填零 proxy）",
            },
            "fault_f01_04_root_cause": {
                "only_failing_check": "共享文件字节不变=False（grader 明细唯一 fail 项）",
                "cause": "runner_v3（冻结159内）finally 缺 run['shared_evidence_after']="
                          "fh3.shared_evidence() 一行：finalize_shared_evidence 在 after={} 上"
                          "计算 False 并传播进四例 injection_isolation——作者集成缺陷，非 DUT 行为",
                "not_backfilled": "事后只读核（当前五文件 SHA==manifest before 记录，逐条 MATCH）"
                                   "仅作诊断明示；不回填运行证据、不改冻结源、不挑分重跑",
                "everything_else_pass": "task.state/error.code 精确命中/注入仅副本/真实 guard 证据在场/"
                                         "无执行事件/无错误成功报告",
            },
        },
        "call_separation": {
            "normal_34": {"model": "glm-5.3-flash（全例 identity 一致）", "model_attempts": attempts,
                           "llm_responses_ok": llm, "repair_used_cases": repair,
                           "rule_shortcut_used_total": shortcut,
                           "note": "budget2/timeout 不变；零新 provider；F-05/F-06 真实模型含在内"},
            "harness_6": {"model_calls": 0, "note": "deterministic 注入恒标记；真实 guard/SQL/"
                                                      "checkpoint/barrier；自身 kill"},
            "health_sql_separate": "F-08 健康 SELECT（批准视图 LIMIT 1）与业务 SQL 分列；RAGFlow 只读"
                                     "元数据 API；采样限制如实（非全时可用监控）",
        },
        "ui_verification": {
            "reused_r2_evidence": ["F-06 低样本 badge", "F-07 interrupted 横幅", "MD 下载刷新 dedup",
                                    "dedup 复用机制"],
            "reuse_basis": "旧 UI/static/Graph/API/surface2 冻结未改（SHA 核过）——明确 reuse 非新测",
            "new_this_round": [
                {"item": "M-02（ct_51cfe42682aa4e70）滚动至 Δshare 节：标题+表头+数据行同框"
                          "（NB01 视口缺口闭合）", "screenshot": "ui_r3_m02_delta_section_titled.png"},
                {"item": "M-03（ct_fa569426c2d148c5）succeeded 全链+Δ表 67 条（dedup 复用 0 新模型）",
                  "screenshot": "ui_r3_m03_succeeded_reuse.png"},
                {"item": "O-03（ct_30a98988c5cf4e01）plan_rejected→UNSUPPORTED_INTENT 合法拒绝信封",
                  "screenshot": "ui_r3_o03_unsupported_envelope.png"},
            ],
            "screenshots_dir": "docs/implementation/M5-07/screenshots/formal_round3/",
            "own_serves_stopped": True,
        },
        "boundaries_unchanged": "Doris 数据版本 b1bc516f…；KB3 类 28 条；原件 8/20 指标；10 项采集完成"
                                 "≠入DW/KB；人工 gold=false；原 V1 完整 G5=false；MarketingFunnel 入仓/"
                                 "生产集群未做如实；8765 demo 未触碰",
        "history_preserved": {"r1_official": "4/24 原字节", "r2": "23/24+7/8+7/8 原字节",
                               "r3_this": "24/24+8/8+4/8（本轮）"},
        "commands_log": [
            {"step": "运行前全核", "cmd": "159+f68f76+scores+validator1604+ports+r3dir",
              "exit_code": 0, "kind": "real_local"},
            {"step": "正式 r3 runner", "cmd": "run_formal40_v3.py --round 3 --serve-entry cohort_v3 "
                                               "--phase all（ports 8871-8875）",
              "exit_code": 0, "kind": "real_run", "duration": "02:07:27Z→02:17:03Z"},
            {"step": "运行后全核", "cmd": "159+f68f76 复核", "exit_code": 0, "kind": "real_local"},
            {"step": "固定 CLI 判分", "cmd": f"grader_v3/grader.py --run-dir {RUN_DIR} --out {VERDICTS}",
              "exit_code": 0, "kind": "real_local_readonly"},
            {"step": "UI 回归", "cmd": "恢复自有主 serve（8871 同 data-dir）+dedup 复用查看 3 例+截图；"
                                        "查看后停止", "exit_code": 0, "kind": "real_run"},
            {"step": "事后只读诊断", "cmd": "当前五文件 SHA vs manifest before 记录（MATCH 全条）",
              "exit_code": 0, "kind": "real_local_readonly_diagnostic_only"},
        ],
        "artifact_index": [sha_bytes(rel) for rel in NEW_FILES],
        "stable_inputs_bound": [sha_bytes(rel) for rel in STABLE_BOUND],
        "not_binding": ["HANDOFF.md", "docs/implementation/M5_checklist.md", "m5_status.json",
                         "leader_continuation/技术方案同步记录",
                         "本阶段当前 review JSON/MD", "当前 completion/live session/current pointer",
                         "本报告自身（无自指）", "未来 release pointer/动态台账"],
        "ready_for_review": False,
        "target_achieved": overall,
        "review_note": "总体 target 未达（8fault 4/8）：F-01..F-04 唯一失败项=runner_v3 after 快照"
                        "缺失（作者集成缺陷，冻结159内不可自改）；据实 false 交 root 继续修复授权"
                        "（一行修复走变更控制后正式 r4 新 run_id），不挑分不回填",
        "pending_for_root": [
            "root 变更控制授权：runner_v3 finally 补 run['shared_evidence_after']=fh3.shared_evidence()"
             "（一行；修改前精确原字节归档）",
            "修复经独立采用后派 turn6 正式 r4（新 run_id/同 40 原题）",
            "r4 全门禁（24/24+8/8+8/8）后同一 flash 复审 review-3；实际 pass 才放行",
        ],
    }

    out_json = REPO / "docs/implementation/M5-07/execution_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    md = []
    md.append("# M5-07 正式第三轮（r3）执行报告")
    md.append("")
    md.append(f"- 生成（UTC）：{report['generated_at_utc']}；作者：{report['author']['role']}")
    md.append(f"- 采用权威：adoption_v4 SHA 前16=`{adoption_sha[:16]}…`；active freeze SHA 前16="
               f"`{fm_sha[:16]}…`（159 files）")
    md.append(f"- **target_achieved={str(overall).lower()}**（总体=business≥22+零硬阻断+8negative"
               f"全过+8fault全过）；**ready_for_review=false**")
    md.append("")
    md.append("## 1. 执行与三门禁")
    md.append("")
    md.append(f"- runner exit=0、abort=None、唯一 ID 40/40、零 dedup/零超时；run_dir=`{RUN_DIR}`；"
               "运行前后 159/old76 全核零漂移")
    md.append(f"- 业务 **{s['business_correct_counted']}/24**（≥22 ✓；零 wrong-success）；"
               f"8 negative **{s['clarify_8']['pass']}/8** ✓；8 fault "
               f"**{s['fault_lifecycle_8']['pass']}/8** ✗")
    md.append("")
    md.append("## 2. 三焦点例闭合（r2 阻断 → r3 实证）")
    md.append("")
    fc = report["grading"]["focal_cases_closed"]
    md.append(f"- M-03：{fc['M-03']}")
    md.append(f"- O-03：{fc['O-03']}")
    md.append(f"- F-08：{fc['F-08']}")
    md.append("")
    md.append("## 3. 未闭合项（transparent；非 DUT 行为）")
    md.append("")
    rc = report["grading"]["fault_f01_04_root_cause"]
    md.append(f"- F-01..F-04 唯一失败项：{rc['only_failing_check']}")
    md.append(f"- 根因：{rc['cause']}")
    md.append(f"- {rc['not_backfilled']}")
    md.append(f"- 其余全过：{rc['everything_else_pass']}")
    md.append("")
    md.append("## 4. 调用分列")
    md.append("")
    cs = report["call_separation"]
    md.append(f"- 34 normal=真实 glm-5.3-flash：{attempts} 调用/{llm} 成功/{repair} 例修复轮；"
               f"rule_shortcut=0（34 traces 实证）；6 harness=模型0；health SQL 与业务 SQL 分列")
    md.append("")
    md.append("## 5. UI 回归")
    md.append("")
    uv = report["ui_verification"]
    md.append(f"- 复用 r2 已证项（冻结未改 SHA 核过）：{'；'.join(uv['reused_r2_evidence'])}")
    for n in uv["new_this_round"]:
        md.append(f"- 本轮新证：{n['item']}（{n['screenshot']}）")
    md.append("")
    md.append("## 6. 治理与待 root")
    md.append("")
    md.append("- r1 官方 4/24、r2 23/24+7/8+7/8、r3 24/24+8/8+4/8 原字节全保留；人工 gold/原 V1 "
               "完整 G5=false；MarketingFunnel 入仓/生产集群未做如实")
    for p in report["pending_for_root"]:
        md.append(f"- {p}")
    md.append("")
    md.append(f"*本 MD 由 tools/gen_report_v9.py 从 execution_report.json 同一 JSON 机械渲染；"
               f"生成时刻 {report['generated_at_utc']}。*")
    out_md = REPO / "docs/implementation/M5-07/execution_report.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "json": str(out_json), "md": str(out_md),
                       "artifact_index_n": len(report["artifact_index"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
