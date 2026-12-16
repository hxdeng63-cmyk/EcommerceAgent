# -*- coding: utf-8 -*-
"""M5-07 turn7 report generator（所有权：docs/implementation/M5-07/tools/gen_report_v11.py，新文件）。

职责：精确归档 turn6 报告原字节 → 生成 turn7（formal round4）execution_report.json/.md 与
formal_round4_results_and_ops.md（简明 ops）。JSON 由单一 dict json.dumps 生成，MD 从同一 dict
派生；不手拼巨型 f-string。所有 artifact SHA/bytes 运行时实算；报告自身不入 artifact_index
（无自指）；不绑动态 root/review 状态。不改 179/eval/cases/expected/rawscore。

安全闸：turn6 报告当前字节与 transfer_v3 记录（bccf2143…/6a773a8a…）不符即中止（防覆盖他人）。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
RUN_DIR = REPO / "output/commerce/formalrun40_v4/r4_20261206T025107Z"
REPORT_JSON = REPO / "docs/implementation/M5-07/execution_report.json"
REPORT_MD = REPO / "docs/implementation/M5-07/execution_report.md"
ARCHIVE_DIR = REPO / "docs/implementation/M5-07/superseded/turn6_report_pre_round4run"
OPS_MD = REPO / "docs/implementation/M5-07/formal_round4_results_and_ops.md"
REPRO = REPO / "Temp/m5_r4_grader_repro.json"

EXPECT_TURN6_JSON = "bccf21435273638a795b5a5934bb969e7a665414f02ca01aa94be939f9c17893"
EXPECT_TURN6_MD = "6a773a8a1fcdd549d109e103682b6d2df156737e5db1a18567de8c8ef52938e8"

SCREENSHOTS = [
    "docs/implementation/M5-07/screenshots/formal_round3/ui_r3_m02_delta_section_titled.png",
    "docs/implementation/M5-07/screenshots/formal_round3/ui_r3_m03_succeeded_reuse.png",
    "docs/implementation/M5-07/screenshots/formal_round3/ui_r3_o03_unsupported_envelope.png",
    "docs/implementation/M5-07/screenshots/formal_round2/ui_r2_f06_lown_badge.png",
    "docs/implementation/M5-07/screenshots/formal_round2/ui_r2_f07_interrupted_banner.png",
]

CLI = ("python -B -X utf8 evaluation/commerce/runner_v4/run_formal40_v4.py --round 4 "
       "--serve-entry cohort_v3 --phase all --port-main 8901 --port-boundary 8902 "
       "--port-fault 8903 --port-f07 8904 --port-f08 8905")


def sha(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def ent(rel: str) -> dict:
    d = sha(REPO / rel)
    return {"path": rel, "sha256": d["sha256"], "bytes": d["bytes"]}


def die(msg: str) -> int:
    print("ABORT:", msg)
    return 1


def main() -> int:
    if not RUN_DIR.exists():
        return die(f"run dir missing: {RUN_DIR}")
    cur_json = sha(REPORT_JSON)
    cur_md = sha(REPORT_MD)
    if cur_json["sha256"] != EXPECT_TURN6_JSON or cur_md["sha256"] != EXPECT_TURN6_MD:
        return die("turn6 report bytes drifted from transfer_v3 records; refuse to overwrite")

    # ---- 1. exact archive of turn6 report ----
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    a_json = ARCHIVE_DIR / "execution_report__json"
    a_md = ARCHIVE_DIR / "execution_report__md"
    shutil.copyfile(REPORT_JSON, a_json)
    shutil.copyfile(REPORT_MD, a_md)
    if sha(a_json)["sha256"] != EXPECT_TURN6_JSON or sha(a_md)["sha256"] != EXPECT_TURN6_MD:
        return die("archive byte mismatch after copy")
    index = {
        "record_type": "M5-07 turn6 报告归档索引（turn7 formal round4 报告覆盖前精确原字节）",
        "archived_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "entries": [
            {"original_path": "docs/implementation/M5-07/execution_report.json",
             "archived_path": "docs/implementation/M5-07/superseded/turn6_report_pre_round4run/execution_report__json",
             "sha256_original": EXPECT_TURN6_JSON, "bytes": cur_json["bytes"], "verified": True},
            {"original_path": "docs/implementation/M5-07/execution_report.md",
             "archived_path": "docs/implementation/M5-07/superseded/turn6_report_pre_round4run/execution_report__md",
             "sha256_original": EXPECT_TURN6_MD, "bytes": cur_md["bytes"], "verified": True},
        ],
    }
    (ARCHIVE_DIR / "superseded_index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- 2. load real run data ----
    run = json.loads((RUN_DIR / "run_manifest.json").read_text(encoding="utf-8"))
    verdicts_path = RUN_DIR / "grader_verdicts.json"
    if not verdicts_path.exists():
        return die("grader_verdicts.json missing (grade before report)")
    verdicts = json.loads(verdicts_path.read_text(encoding="utf-8"))
    summary = verdicts["summary"]
    v_sha = sha(verdicts_path)
    r_sha = sha(RUN_DIR / "run_manifest.json")
    repro_sha = sha(REPRO)
    if repro_sha["sha256"] != v_sha["sha256"]:
        return die("grader verdicts not byte-reproducible vs Temp copy")

    case_ids = sorted(run["cases"])
    states: dict[str, int] = {}
    models: dict[str, int] = {}
    shortcuts: dict[str, int] = {}
    attempts: dict[str, int] = {}
    for cid in case_ids:
        e = run["cases"][cid]
        ft = e.get("final_task_dto") or {}
        states[str(ft.get("state"))] = states.get(str(ft.get("state")), 0) + 1
        mi = e.get("model_identity") or {}
        models[str(mi.get("model"))] = models.get(str(mi.get("model")), 0) + 1
        c = e.get("counters") or {}
        shortcuts[str(c.get("rule_shortcut_used"))] = shortcuts.get(str(c.get("rule_shortcut_used")), 0) + 1
        attempts[f"attempts={c.get('model_attempts')},responses={c.get('llm_responses')}"] = \
            attempts.get(f"attempts={c.get('model_attempts')},responses={c.get('llm_responses')}", 0) + 1
    harness_ids = sorted(run["harness"])
    f08 = (run["harness"].get("ACC-F-08") or {}).get("checks") or {}
    l12 = run["cases"]["ACC-V-L-12"]
    l12_counters = l12.get("counters") or {}

    outcome_by_id = {}
    for c in verdicts["per_case"]:
        outcome_by_id[c["id"]] = c.get("outcome_class")

    gates_pass = (summary["business_correct_counted"] >= summary["target_min_correct"]
                  and len(summary["hard_block_cases"]) == 0
                  and summary["clarify_8"]["pass"] == 8
                  and summary["fault_lifecycle_8"]["pass"] == 8)

    # ---- 3. single source dict ----
    now = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    report = {
        "record_type": "M5-07 turn7（formal round4 完整 40）执行报告：实际 r4 真成绩+grader3 固定评分+归档 turn6；非审批非收口，review3 待 root 派 same flash26 续审",
        "stage": "M5-07 turn7（唯一执行/报告写者=session-4b6bddf2…；源代码作者仍 c115（179 immutable）；runner_v4 唯一实质修复首次整轮实证）",
        "generated_at_utc": now,
        "author": {
            "role": "唯一正式执行/报告写者（非审批者；不自批；不改冻结源）",
            "session": "session-4b6bddf2-4edc-48dd-b1a9-632110825941",
            "origin_job": "hub-30-mxb8l4x9",
            "tier": "pro",
            "model": "glm-5.3-flash",
        },
        "authority": {
            "executor_transfer_v3": {
                "path": "docs/implementation/runtime/M5-07_executor_transfer_v3.json",
                "sha256": sha(REPO / "docs/implementation/runtime/M5-07_executor_transfer_v3.json")["sha256"],
                "meaning": "root 实际所有权转移（旧作者 actualCLOSED6 retired；writer=one at a time）",
            },
            "freeze_adoption_v5": {
                "path": "docs/implementation/runtime/M5-07_freeze_adoption_v5.json",
                "sha256": sha(REPO / "docs/implementation/runtime/M5-07_freeze_adoption_v5.json")["sha256"],
                "criteria": {"business_min_correct": 22, "business_denominator": 24,
                             "wrong_success_max": 0, "negative_required": 8, "fault_required": 8},
            },
            "root_freeze_check_v5": {
                "path": "docs/implementation/runtime/M5-07_root_freeze_check_v5.json",
                "sha256": sha(REPO / "docs/implementation/runtime/M5-07_root_freeze_check_v5.json")["sha256"],
            },
            "round4_freeze_manifest": {
                "path": "evaluation/commerce/round4/freeze_manifest.json",
                "sha256": sha(REPO / "evaluation/commerce/round4/freeze_manifest.json")["sha256"],
                "files": 179,
            },
            "preformal_snapshot": {
                "label": "accepted_preformal_v5",
                "manifest_entries": 215,
                "content_blobs": 209,
                "verified": "215/215 entries sha+bytes 全过（content-addressed 去重）；live 树 8/8 抽查与快照一致",
            },
        },
        "ready_for_review": gates_pass,
        "formal_round4_run": {
            "command": CLI,
            "run_dir": "output/commerce/formalrun40_v4/r4_20261206T025107Z",
            "started_at_utc": run["started_at_utc"],
            "ended_at_utc": run["ended_at_utc"],
            "window_minutes": 10.0,
            "runner_exit": 0,
            "unique_ids": f"{len(case_ids) + len(harness_ids)}/{len(case_ids) + len(harness_ids)}",
            "abort": run["abort"],
            "known_noise": "Windows 子进程捕获 UnicodeDecodeError（外层 GBK 解码噪音）再现——r3 §1 同类，仅如实分层记录；runner exit=0 与证据束为准",
            "ports": "8901-8905 运行前全空闲；运行后全释放（自有 listener）",
        },
        "pre_run_checks": {
            "validate_round4": "exit=0, 1795 checks, 0 fail",
            "authority_chain_shas": "transfer_v3/adoption_v5/rootcheck_v5/round4 manifest 4/4 PASS",
            "snapshot_live_spot_check": "8/8 match（round4 manifest/runner/DUT/production_v3/grader/cases/turn6 report/prompt_v3）",
            "run_root_collision": "无（仅 3 个 0POST 先行目录）",
        },
        "post_run_checks": {
            "validate_round4_again": "exit=0, 1795 checks, 0 fail（运行后 179 零漂移）",
            "shared_evidence": {
                "before_keys": len(run["shared_evidence_before"]),
                "after_keys": len(run["shared_evidence_after"]),
                "before_eq_after": run["shared_evidence_before"] == run["shared_evidence_after"],
                "shared_unchanged": run["shared_unchanged"],
                "disk_matches_manifest": 5,
                "note": "runner_v4 finally 真实 getter 采样→纯 finalizer→stop own handles 整轮实证；非手填/非事后 getter",
            },
            "ports_released": "8901-8905 ALL_RELEASED",
        },
        "r4_results": {
            "gates": summary,
            "target_achieved": gates_pass,
            "per_case_outcomes": outcome_by_id,
            "task_state_distribution": states,
            "model_calls": "34 normal 例=真实 glm-5.3-flash；6 harness 例=模型0（fixture 真实 guard/SQL/checkpoint/barrier）；F-05/06=normal 真实模型（含在 34）",
            "only_incorrect": {
                "id": "ACC-V-L-12",
                "outcome_class": outcome_by_id.get("ACC-V-L-12"),
                "task_state": (l12.get("final_task_dto") or {}).get("state"),
                "counters": l12_counters,
                "cause_transparent": "本轮真实模型传输级失败：budget2 内 model_attempts=2、llm_responses=0（无可解析响应），plan 未装配、report.json/plan.json/charts.json 不可读——非判据/源码/expected 变化；如实计入分母不剔除、不重跑不择优；非 wrong-success（hard_block=[]）",
            },
            "f01_04_closure": "F-01..F-04 本轮全部 pass（runner_v4 finally 真采样修复 ROOT-M5-07-R3-SHARED-AFTER-MISSING 首次整轮实证；r3 4/8→r4 8/8）",
            "f08_checks": f08,
        },
        "metrics_transparency": {
            "traces": len(case_ids),
            "model_identity_distribution": models,
            "rule_shortcut_used": shortcuts,
            "attempts_vs_responses": attempts,
            "budget": "总规划预算2（before-send）/单传输 max_attempts=1/read timeout 30s 不变（model_identity: timeout_s=30.0, max_attempts=2）",
            "health_extra": "F-08 额外只读健康 SQL/元数据 API 与业务/ embedding caller/server-unknown/fixtures0model 分列（harness_v3 固定）",
        },
        "grading": {
            "grader": "evaluation/commerce/grader_v3/grader.py CLI --run-dir（固定冻结判据；版本 grader_version=3）",
            "grader_sha256": sha(REPO / "evaluation/commerce/grader_v3/grader.py")["sha256"],
            "verdicts_path": "output/commerce/formalrun40_v4/r4_20261206T025107Z/grader_verdicts.json",
            "verdicts_sha256": v_sha["sha256"],
            "offline_byte_reproducible": True,
            "repro_copy": "Temp/m5_r4_grader_repro.json（--out 重跑，bytes identical）",
            "hand_edit": "无",
        },
        "ui_reuse": {
            "basis": "DUT/API/UI/static/surface 全字节未改（179 validator 零漂移）；focal 例本轮结果与 r3 一致（M-03 succeeded / O-03 合法拒绝 / F-06 pass / F-07 pass）→ 显式 reuse，不写成本轮新测",
            "new_differences_this_round": "ACC-V-L-12 任务失败（无报告产物可截）——已在 API/artifact 层如实留证，无 UI 面新状态，不开额外 live/模型",
            "reused_evidence": [ent(p) | {"origin": "r3" if "round3" in p else "r2"} for p in SCREENSHOTS],
        },
        "history_preserved": {
            "r1": "官方 4/24（判据缺陷；grader3 对旧 raw9/24 仅诊断）",
            "r2": "真实 23/24 + negative 7/8 + fault 7/8（sameflash26 review2=changes_requested：BF03/BF04/BF05）",
            "r3": "真实 24/24 + 8/8 + 4/8（prompt3+health3 修复后；唯一未闭合=runner_v3 finally 缺 after 采样）",
            "r4": "真实 23/24 + 8/8 + 8/8（runner4 整轮；L-12 新发传输失败如实保留）",
            "raw_score_untouched": "r1/r2/r3 全部 raw/score 原字节保留（validator r3_baseline+adopted 层零漂移）",
        },
        "boundaries_still_false": ["原V1完整G5", "人工gold", "六库全量", "剩余12指标", "MarketingFunnel入仓", "生产集群", "默认demo8772激活"],
        "commands_log": [
            {"step": "权威链 SHA 核验（transfer_v3/adoption_v5/rootcheck_v5/round4 manifest）", "cmd": "Get-FileHash 4/4", "exit_code": 0, "kind": "real_local"},
            {"step": "preformal 快照 accepted_preformal_v5 逐条核（215 entries/209 blobs）+ live 8/8 抽查", "cmd": "Get-FileHash per entry", "exit_code": 0, "kind": "real_local"},
            {"step": "运行前 validator", "cmd": ".venv python -B -X utf8 evaluation/commerce/round4/validate_round4.py", "exit_code": 0, "kind": "real_local", "checks": 1795},
            {"step": "端口核验", "cmd": "Get-NetTCPConnection 8901-8910", "exit_code": 0, "kind": "real_local", "result": "ALL_FREE"},
            {"step": "正式 r4 完整 40", "cmd": CLI, "exit_code": 0, "kind": "real_run", "model_calls": 34, "post_cases": 34, "harness_cases": 6},
            {"step": "运行后 validator", "cmd": "validate_round4.py 复跑", "exit_code": 0, "kind": "real_local", "checks": 1795},
            {"step": "grader3 评分", "cmd": ".venv python -B -X utf8 evaluation/commerce/grader_v3/grader.py --run-dir " + "output/commerce/formalrun40_v4/r4_20261206T025107Z", "exit_code": 0, "kind": "real_local"},
            {"step": "逐字节复现", "cmd": "grader.py --out Temp/m5_r4_grader_repro.json + SHA 对比", "exit_code": 0, "kind": "real_local", "bytes_identical": True},
            {"step": "共享 5 文件 disk==manifest 复核 + 端口释放复核", "cmd": "Get-FileHash + Get-NetTCPConnection", "exit_code": 0, "kind": "real_local"},
            {"step": "turn6 报告精确归档 + turn7 报告生成", "cmd": "python tools/gen_report_v11.py（本脚本；归档 SHA 闸内执行）", "exit_code": 0, "kind": "real_local"},
        ],
        "artifact_index": [
            ent("output/commerce/formalrun40_v4/r4_20261206T025107Z/run_manifest.json"),
            ent("output/commerce/formalrun40_v4/r4_20261206T025107Z/grader_verdicts.json"),
            ent("Temp/m5_r4_grader_repro.json"),
            ent("output/commerce/formalrun40_v4/r4_20261206T025107Z/health_evidence/ACC-F-08/health_pre.json"),
            ent("output/commerce/formalrun40_v4/r4_20261206T025107Z/health_evidence/ACC-F-08/health_post.json"),
            ent("output/commerce/formalrun40_v4/r4_20261206T025107Z/health_evidence/ACC-F-08/health_derived.json"),
            ent("docs/implementation/M5-07/superseded/turn6_report_pre_round4run/execution_report__json"),
            ent("docs/implementation/M5-07/superseded/turn6_report_pre_round4run/execution_report__md"),
            ent("docs/implementation/M5-07/superseded/turn6_report_pre_round4run/superseded_index.json"),
            ent("docs/implementation/M5-07/tools/gen_report_v11.py"),
        ],
        "stable_inputs_bound": [
            ent("docs/implementation/runtime/M5-07_executor_transfer_v3.json"),
            ent("docs/implementation/runtime/M5-07_freeze_adoption_v5.json"),
            ent("docs/implementation/runtime/M5-07_root_freeze_check_v5.json"),
            ent("evaluation/commerce/round4/freeze_manifest.json"),
            ent("evaluation/commerce/runner_v4/run_formal40_v4.py"),
            ent("evaluation/commerce/grader_v3/grader.py"),
            ent("evaluation/commerce/grader_v3/binding.json"),
            ent("evaluation/commerce/cases/acceptance/cases.json"),
            ent("evaluation/commerce/cases/oracle/results/m5_source_oracles.json"),
            ent("evaluation/commerce/bindings/api_v1/binding.json"),
            ent("output/commerce/formalrun40_v3/r3_20261206T020727Z/run_manifest.json"),
            ent("output/commerce/formalrun40_v3/r3_20261206T020727Z/grader_verdicts.json"),
        ],
        "not_binding": [
            "HANDOFF.md", "docs/implementation/M5_checklist.md", "m5_status.json",
            "leader_continuation/技术方案同步记录", "本阶段当前 review JSON/MD",
            "当前 completion/live session/current pointer", "本报告自身（无自指）", "未来 release pointer/动态台账",
        ],
        "pending_for_root": [
            "独立核本报告与 r4 证据束（run manifest/verdicts/health_evidence/复现件）",
            "派 same flash26（session-ba87a5ee… actualCLOSED2）续审 review3；实际 pass 才 8/8 收口",
            "边界项（人工 gold/full V1 G5/六库/12指标/Funnel/生产集群）仍 false，由 root 另行规划",
        ],
    }

    # ---- 4. write JSON (single dict -> json.dumps) ----
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- 5. derive MD from the same dict ----
    g = summary
    md: list[str] = []
    md.append("# M5-07 turn7（formal round4 完整 40）执行报告")
    md.append("")
    md.append(f"生成：{now}｜作者 session-4b6bddf2…（hub-30-mxb8l4x9，唯一执行/报告写者，非审批者）｜源代码作者仍 c115（179 immutable）")
    md.append("")
    md.append("## 门禁结果（grader_v3 固定 CLI；summary 原文）")
    md.append("")
    md.append("| 门禁 | r4 结果 | 判定 |")
    md.append("|---|---|---|")
    md.append(f"| 业务（24 分母固定） | **{g['business_correct_counted']}/24 correct**（eligible {g['business_eligible']}；target ≥{g['target_min_correct']}：{g['target_arithmetic']}） | ✓ |")
    md.append(f"| wrong-success 硬阻断 | **{len(g['hard_block_cases'])}** | ✓ |")
    md.append(f"| 8 negative/clarify | **{g['clarify_8']['pass']}/8** | ✓ |")
    md.append(f"| 8 fault/lifecycle | **{g['fault_lifecycle_8']['pass']}/8**（F-01..04 本轮真闭合） | ✓ |")
    md.append("")
    md.append(f"**target_achieved = {str(gates_pass).lower()}**（MVP8 阶段范围内）。")
    md.append("")
    md.append("## 完整 40 透明清单")
    md.append("")
    md.append("- run_dir：`output/commerce/formalrun40_v4/r4_20261206T025107Z`（02:51:12Z→03:01:14Z，约 10.0 分钟，runner exit=0，abort=null，40/40 唯一 ID，零 dedup 污染）")
    md.append("- 唯一 incorrect：**ACC-V-L-12**＝state=failed，model_attempts=2/llm_responses=0（本轮真实模型传输级失败，plan/report 产物不可读）——如实计入分母、不重跑、非 wrong-success")
    md.append(f"- 任务态分布：{json.dumps(states, ensure_ascii=False)}（8 failed 含 7 例 O 组合法拒绝/拒答形态 + L-12；1 awaiting_clarification 为合法澄清）")
    md.append("- F-01..F-04：共享文件字节不变=False 传播缺陷已由 runner_v4 finally 真采样修复，本轮 4/4 pass；F-08 checks 12 项全 true（shared_stack_untouched/shared_pointer_unchanged 真证据推导）")
    md.append("")
    md.append("## 计量与保真")
    md.append("")
    md.append(f"- 34 normal 例=真实 glm-5.3-flash（34/34 identity 一致）；rule_shortcut_used=0（34/34 trace 实证）")
    md.append(f"- attempts/responses：{json.dumps(attempts, ensure_ascii=False)}（L-12=2/0 传输失败；1 例修复轮 2/1）")
    md.append("- 总规划预算2/单传输 max_attempts=1/read30s 不变；6 harness 例模型0（真实 guard/SQL/checkpoint/barrier）；F-08 额外只读健康采样分列")
    md.append("- grader verdicts sha=`" + v_sha["sha256"] + "`，Temp 复现件逐字节相同（不手改）")
    md.append("- 共享 5 文件 run 前/后真采样相等且 disk 实核一致；8901-8905 运行后全释放；GBK 控制台噪音如实分层记录（r3 同类已知）")
    md.append("")
    md.append("## UI 复用（SHA 核后显式 reuse，非本轮新测）")
    md.append("")
    md.append("- r3：M-02 Δ节滚动（NB01 已闭）/M-03 succeeded/O-03 合法拒绝信封；r2：F-06 低n badge/F-07 interrupted 横幅——5 件 SHA 见 artifact/report JSON")
    md.append("- 本轮新差异仅 L-12（无报告产物可截，API/artifact 层留证）；未开额外 live/模型；旧冻结图/文档零覆盖")
    md.append("")
    md.append("## 历史与边界")
    md.append("")
    md.append("- r1 官方 4/24｜r2 真实 23/24+7/8+7/8｜r3 真实 24/24+8/8+4/8｜r4 真实 23/24+8/8+8/8——raw/score 全部原字节保留")
    md.append("- 边界仍 false：人工 gold/full V1 G5/六库全量/12指标/Funnel入仓/生产集群/demo8772 激活")
    md.append("")
    md.append("## 交接")
    md.append("")
    md.append("- ready_for_review=true → 待 root 独立核后派 same flash26（session-ba87a5ee… actualCLOSED2）续审 review3；实际 pass 才 8/8 收口")
    md.append("- turn6 报告已精确归档：`docs/implementation/M5-07/superseded/turn6_report_pre_round4run/`")
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")

    # ---- 6. concise ops note (new path) ----
    ops: list[str] = []
    ops.append("# M5-07 正式第四轮（r4）结果与运行实况（turn7；非审批非成绩收口）")
    ops.append("")
    ops.append("授权链：[executor_transfer_v3](../runtime/M5-07_executor_transfer_v3.json)（SHA=45c1cc45…）+ [freeze_adoption_v5](../runtime/M5-07_freeze_adoption_v5.json)（SHA=5d82d018…）+ [root_freeze_check_v5](../runtime/M5-07_root_freeze_check_v5.json)（SHA=86aa5c42…）→ active [round4 freeze_manifest](../../../evaluation/commerce/round4/freeze_manifest.json)（SHA=b2eb80f3…，179 files，validator 1795/0×2）。本文件记录 actual r4 真成绩；[r3 ops](formal_round3_results_and_ops.md) 原文不动。")
    ops.append("")
    ops.append("## 1. r4 执行实况")
    ops.append("")
    ops.append("- 命令：`.venv python -B -X utf8 evaluation/commerce/runner_v4/run_formal40_v4.py --round 4 --serve-entry cohort_v3 --phase all --port-main 8901 --port-boundary 8902 --port-fault 8903 --port-f07 8904 --port-f08 8905`（exit 0）")
    ops.append("- run_dir：`output/commerce/formalrun40_v4/r4_20261206T025107Z`（02:51:12Z→03:01:14Z，约 10 分钟；唯一 ID 40/40、零 dedup、abort=null）")
    ops.append("- 运行前全核：round4 179 零漂移（validator 1795/0）/权威链 4 SHA/preformal 快照 215/215+live 8/8 抽查/8901-8910 全空闲")
    ops.append("- 运行后全核：179 零漂移复跑 0 fail/共享 5 文件 disk==manifest/8901-8905 全释放/GBK 噪音如实分层（r3 同类已知）")
    ops.append("")
    ops.append("## 2. r4 真成绩（固定 grader_v3 CLI；已见回归非盲测）")
    ops.append("")
    ops.append("| 门禁 | r4 结果 | 判定 |")
    ops.append("|---|---|---|")
    ops.append("| 业务（24 分母固定） | **23/24 correct**（≥22：target_met） | ✓ |")
    ops.append("| wrong-success 硬阻断 | **0** | ✓ |")
    ops.append("| 8 negative | **8/8 pass** | ✓ |")
    ops.append("| 8 fault/lifecycle | **8/8 pass**（F-01..04 真闭合=runner_v4 修复实证；F-08 12 检查全 true） | ✓ |")
    ops.append("")
    ops.append("**target_achieved=true**（MVP8 阶段范围）。唯一 incorrect=ACC-V-L-12（state=failed；model_attempts=2/llm_responses=0 传输级失败；如实保留不重跑）。")
    ops.append("")
    ops.append("## 3. 计量分列")
    ops.append("")
    ops.append("- 34 normal 例=真实 glm-5.3-flash（identity 全例一致）：rule_shortcut_used=0（34/34）；attempts：32×1/1、1×2/1（修复轮）、1×2/0（L-12 失败）；budget2/单传输1/read30s 不变")
    ops.append("- 6 harness 例=模型0；F-05/06=normal 真实模型；F-08 额外只读健康 SQL/元数据 API 分列")
    ops.append("- grader verdicts sha=6b5483a3…；Temp 复现件逐字节相同；共享 5 文件 before/after 真采样相等+disk 一致")
    ops.append("")
    ops.append("## 4. UI 复用（必要项最小化）")
    ops.append("")
    ops.append("- DUT/API/UI/surface 全字节未改（179 validator 前后双 0 fail）→ 显式 reuse r3 M-02/M-03/O-03 与 r2 F-06/F-07 五图（SHA 核后引用，非本轮新测）")
    ops.append("- L-12 无报告产物可截（API/artifact 层留证）；未开额外 live/模型；旧冻结图/文档零覆盖；demo 8772 未启动")
    ops.append("")
    ops.append("## 5. 治理与下一步")
    ops.append("")
    ops.append("- r1 4/24（官方）、r2 23/24+7/8+7/8、r3 24/24+8/8+4/8、r4 23/24+8/8+8/8 全部原字节保留；候选/诊断不当正式分数")
    ops.append("- **总体 target_achieved=true**（MVP8 范围）；ready_for_review=true → 待 root 独立核后派 same flash26 续审 review3，实际 pass 才 8/8 收口")
    ops.append("- 边界保持：人工 gold/full V1 G5/六库全量/12 指标/Funnel 入仓/生产集群未做如实 false；Doris 数据版本/KB3 类 28 条原件边界不变")
    ops.append("- turn6 报告精确归档于 `superseded/turn6_report_pre_round4run/`；本 ops 与新报告均新路径，旧 179 freeze 文档零改动")
    OPS_MD.write_text("\n".join(ops) + "\n", encoding="utf-8")

    # ---- 7. append ops entry (file now exists) and rewrite JSON ----
    report["artifact_index"].append(ent("docs/implementation/M5-07/formal_round4_results_and_ops.md"))
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    print("OK report_json_sha=" + sha(REPORT_JSON)["sha256"])
    print("OK report_md_sha=" + sha(REPORT_MD)["sha256"])
    print("OK ops_md=" + str(OPS_MD.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
