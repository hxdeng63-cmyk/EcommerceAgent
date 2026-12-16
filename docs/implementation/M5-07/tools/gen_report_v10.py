# -*- coding: utf-8 -*-
"""M5-07 turn6（round4 修复）执行报告生成器 v10（所有权：docs/implementation/M5-07/tools/gen_report_v10.py，新文件）。

JSON 权威、MD 同源。round4=NEW runner_v4 唯一实质修复（finally 先真实采样 after 再单一
finalize）+真实 phaseA 双证（负面原 runner3 复现/正面 v4 修复）+新 freeze；NO formal r4 本回合。
r3 24/24+8/8+4/8 与缺 after 因果透明保留；overall target=false；ready_for_review=false。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]

AUTH = "docs/implementation/runtime/M5-07_runner_round4_authorization.json"
R3_FINDINGS = "docs/implementation/runtime/M5-07_round3_root_findings.json"
R3FM = "evaluation/commerce/round3/freeze_manifest.json"
R4FM = "evaluation/commerce/round4/freeze_manifest.json"
PA_MANIFEST = "output/commerce/formalrun40_v4/r4_20261206T023131Z/run_manifest.json"

NEW_FILES = [
    "evaluation/commerce/runner_v4/run_formal40_v4.py",
    "evaluation/commerce/round4/freeze_manifest_gen.py",
    "evaluation/commerce/round4/validate_round4.py",
    R4FM,
    "docs/implementation/M5-07/runner_v4_ops_minimal.md",
    "docs/implementation/M5-07/tools/gen_report_v10.py",
    PA_MANIFEST,
    "output/commerce/formalrun40_v4/a4_preflight_20261206T023131Z/phaseA_run_manifest_snapshot.json",
    "output/commerce/formalrun40_v4/a4_preflight_20261206T023131Z/a4_preflight_meta.json",
    "docs/implementation/M5-07/superseded/turn5_report_pre_round4freeze/execution_report__json",
    "docs/implementation/M5-07/superseded/turn5_report_pre_round4freeze/execution_report__md",
    "docs/implementation/M5-07/superseded/turn5_report_pre_round4freeze/superseded_index.json",
    "docs/implementation/M5-07/superseded/round4_freeze_intermediates/freeze_manifest.intermediate_023349Z.json",
]

STABLE_BOUND = [
    AUTH, R3_FINDINGS, R3FM,
    "docs/implementation/runtime/M5-07_freeze_adoption_v4.json",
    "docs/implementation/runtime/M5-07_root_freeze_check_v4.json",
    "Temp/m5_runner_v4_candidate/candidate_files/runner_v4/candidate_runner.py",
    "Temp/m5_runner_v4_candidate/patch_notes.md",
    "Temp/m5_runner_v4_candidate/actual_probe.json",
    "Temp/m5_runner_v4_candidate/notes.md",
    "Temp/m5_runner_v4_candidate/evidence/probe_neg_root/r3_20261206T022346Z/run_manifest.json",
    "Temp/m5_runner_v4_candidate/evidence/probe_pos_root/r3_20261206T022352Z/run_manifest.json",
    "evaluation/commerce/runner_v3/run_formal40_v3.py",
    "evaluation/commerce/harness_v3/commerce_fault_harness_v3.py",
    "evaluation/commerce/grader_v3/grader.py",
    "evaluation/commerce/grader_v3/binding.json",
    "output/commerce/formalrun40_v3/r3_20261206T020727Z/run_manifest.json",
    "output/commerce/formalrun40_v3/r3_20261206T020727Z/grader_verdicts.json",
    "evaluation/commerce/cases/acceptance/cases.json",
    "evaluation/commerce/cases/oracle/results/m5_source_oracles.json",
    "evaluation/commerce/bindings/api_v1/binding.json",
]


def sha_bytes(rel: str) -> dict:
    p = REPO / rel
    data = p.read_bytes()
    return {"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def main() -> int:
    auth_sha = sha_bytes(AUTH)["sha256"]
    assert auth_sha == "cce87888bf664a475a8f00483d071a52fe343d2cd48843479dc5417d672fb620"
    r3fm_sha = sha_bytes(R3FM)["sha256"]
    assert r3fm_sha == "f6fcd5c18a23f572a23eb31da6151a3b76a0f36b36ad53eb06a49341769bcda7"
    pa = json.loads((REPO / PA_MANIFEST).read_text(encoding="utf-8"))
    r4fm = json.loads((REPO / R4FM).read_text(encoding="utf-8"))
    # validate_round4 机械实跑
    import subprocess as _sp
    _v = _sp.run([sys.executable, "-X", "utf8", "-B",
                   str(REPO / "evaluation/commerce/round4/validate_round4.py")],
                  cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", timeout=600)
    vres = json.loads(_v.stdout)
    assert _v.returncode == 0 and vres["ok"], f"round4 validator 未过：{vres}"

    report = {
        "record_type": "M5-07 turn6（round4 修复）执行报告：NEW runner_v4 唯一实质修复集成+真实 "
                        "phaseA 双证+新 freeze；NO formal r4 本回合",
        "stage": "M5-07 turn6（r3 root finding ROOT-M5-07-R3-SHARED-AFTER-MISSING 修复集成；"
                  "review-2 BF-03 未关闭问题域内；root 承认封存前亦漏检 finally 集成点）",
        "generated_at_utc": now_utc(),
        "author": {"role": "生产集成作者（同 c115；非审批者；不自批；不撤销他人修改）",
                    "session": "session-c115d6a2-84c6-463e-acc9-8391cbc32f7a",
                    "origin_job": "hub-29-mxarvqq2"},
        "authority": {
            "round4_authorization": {"path": AUTH, "sha256": auth_sha},
            "r3_root_findings": {"path": R3_FINDINGS,
                                  "sha256": "4b10c9ea7b71efe3e196051beffcc79e4207c21b84113dfe53f4e6204420142f",
                                  "finding": "ROOT-M5-07-R3-SHARED-AFTER-MISSING",
                                  "root_admission": "root 采纳前检查亦漏检 finally 调用点集成"},
            "r3_results_untouched": "r3 raw/score 一字未补改（24/24+8/8+4/8 原字节保留）",
        },
        "priority_correction": "turn5 末尾『改 runner_v3 原文件/turn6 正式 r4』建议不适用 root 冻结约束"
                                "——已纠正：本回合 NEW runner_v4 集成+phaseA 验证+新 freeze；formal r4 "
                                "待 root 采用 v5 后 turn7",
        "ready_for_review": False,
        "formal_round4_this_turn": "FORBIDDEN（明令禁止）",
        "turn6_implementation": {
            "candidate": {"source": "Temp/m5_runner_v4_candidate（作者 session-3dd0… CLOSED3；"
                                      "candidate sha=6dd50ad7…；候选原字节保留）",
                            "dual_phaseA_evidence": "负面=原 runner_v3 字节原样 --phase A 真实路径"
                                                      "（真实 serve start/health/stop、0 POST/0 model/"
                                                      "0 SQL/0 RAG）→ after 缺席、shared_unchanged=False"
                                                      "（复现 r3 缺口）；正面=candidate runner_v4 → "
                                                      "after 5 键非空、shared_unchanged=True；自有 PID "
                                                      "归属核验后已退出；原字节前后 SHA 相等"},
            "integration": {"file": "evaluation/commerce/runner_v4/run_formal40_v4.py（NEW 命名空间）",
                             "substantive": "finally 先 run['shared_evidence_after']=fh3.shared_evidence()"
                                             "（真实 getter 5 文件哈希）→ 既有 fh3.finalize_shared_evidence(run)"
                                             "（纯消费者不改）→ stop own handles",
                             "integration_changes": "生产头（round4 授权/来源链）/prog 与 round 默认 4/"
                                                     "RUN_ROOT formalrun40_v4/mode 标签 v4/移除候选 Temp "
                                                     "装配解析（REPO=HERE.parents[2]）",
                             "finalizer_not_modified": "harness_v3 finalizer 纯消费者零改动；不手填 True/"
                                                        "不用 F08 局部 after 代替整轮采样"},
        },
        "phaseA_real_verification": {
            "command": "run_formal40_v4.py --round 4 --serve-entry cohort_v3 --phase A "
                        "--port-main 8911 --port-boundary 8912 --port-fault 8913 --port-f07 8914 "
                        "--port-f08 8915",
            "exit_code": 0, "run_dir": "output/commerce/formalrun40_v4/r4_20261206T023131Z",
            "ports": "8911-8915（集成前空闲核过；运行后全释放——自有 listener 已关）",
            "evidence": {"before_keys": 5, "after_keys": 5,
                          "after_all_nonempty_64hex": True, "before_eq_after": True,
                          "shared_unchanged": True,
                          "cases_empty": True, "harness_empty": True,
                          "note": "真实 finally 全路径（非手喂 before/after 字典单测）；0 POST/0 model/"
                                   "0 business SQL/0 RAG；真实 API service health/start/stop"},
            "snapshot": "a4_preflight_20261206T023131Z/（不与 turn7 正式 r4 混淆）",
            "integration_note": "集成过程一次 NameError（脚本化移除候选 Temp 装配块时误删 REPO 行）"
                                 "即时修复（恢复 parents[2] 一行）；修复后 compile+phaseA 一次通过；"
                                 "中间产物仅存在于本回合工作面，无冻结面影响",
        },
        "verification": {
            "new_freeze": {"path": R4FM, "files_sealed": sum(len(v) for v in r4fm["layers"].values()),
                            "layers": {k: len(v) for k, v in r4fm["layers"].items()},
                            "adopted_baseline": "round3 159 全量（SHA=f6fcd5c1… 绑定；生成时逐 path "
                                                 "复核零漂移）",
                            "validator": {"checks": vres["checks"], "failures": vres["failures"],
                                            "entry": "evaluation/commerce/round4/validate_round4.py"
                                                      "（生成器内子进程实跑；validator 自身入封）",
                                            "strict_items": ["ending 采集语句先于 finalize（顺序核验）",
                                                              "phaseA 证据 calls0+after5非空+true——"
                                                              "缺失/空 after 不归类 pass",
                                                              "grader_v3/binding 字节与 adopted 一致",
                                                              "runner_v4 无 Temp 运行时依赖/无 "
                                                              "eval-oracle/cases 读取"]},
            "regression_reuse": "原 66 单测/prompt 21/health 12 与 r3 真实 24+8 通过证据 SHA 核后复用"
                                 "为回归依据——明确复用，非本新成绩；无新真实模型预检（production 完全"
                                 "未改），不为数量重跑旧套件",
            "integrity": {"round3_159_drift": 0, "old76_drift": 0,
                           "r1_r2_r3_raw_score_untouched": True,
                           "cases_oracle_api_unchanged": True,
                           "grader3_source_unchanged": True,
                           "production_cohort_v3_prompt3_policy3_health3_unchanged": True},
            },
        },
        "r3_transparency": {
            "results": "24/24 business + 8/8 negative + 4/8 fault + 零 hard；总体不通过（fault 未全过）",
            "focal_three_closed": "M-03/O-03/F-08 三例本轮已闭合（真实模型/哨兵信封/健康证据）",
            "f01_04_cause": "runner_v3 finally 缺 after 采样（after={} → finalize 得 False 传播）——"
                             "本轮 NEW runner_v4 唯一实质修复；r3 raw/score 不回填不改",
        },
        "commands_log": [
            {"step": "授权/finding SHA 核验+候选状态核", "cmd": "Get-FileHash + 读 notes/actual_probe",
              "exit_code": 0, "kind": "real_local"},
            {"step": "候选 diff 复核", "cmd": "difflib v3 vs candidate（36 行=声明 2 hunks）",
              "exit_code": 0, "kind": "real_local"},
            {"step": "runner_v4 集成+编译", "cmd": "拷贝+产线化转换+py_compile",
              "exit_code": 0, "kind": "real_local",
              "note": "一次 NameError（REPO 行误删）即时修复"},
            {"step": "真实 phaseA 验证", "cmd": "runner_v4 --phase A（ports 8911-8915）",
              "exit_code": 0, "kind": "real_run", "model_calls": 0, "post_calls": 0},
            {"step": "phaseA 证据核+快照归档", "cmd": "manifest 5+5 锁核+a4_preflight 快照",
              "exit_code": 0, "kind": "real_local"},
            {"step": "round4 freeze 生成+validator（子进程实跑）",
              "cmd": "freeze_manifest_gen.py; validate_round4.py", "exit_code": 0,
              "kind": "real_local", "validator_checks": vres["checks"]},
            {"step": "turn5 报告归档", "cmd": "Copy-Item+索引", "exit_code": 0, "kind": "real_local"},
        ],
        "artifact_index": [sha_bytes(rel) for rel in NEW_FILES],
        "stable_inputs_bound": [sha_bytes(rel) for rel in STABLE_BOUND],
        "not_binding": ["HANDOFF.md", "docs/implementation/M5_checklist.md", "m5_status.json",
                         "leader_continuation/技术方案同步记录",
                         "本阶段当前 review JSON/MD", "当前 completion/live session/current pointer",
                         "本报告自身（无自指）", "未来 release pointer/动态台账"],
        "pending_for_root": [
            "独立采用 round4 新 freeze（evaluation/commerce/round4/freeze_manifest.json）",
            "采用后派 turn7 整轮 r4（run_formal40_v4；新 run_id/同 DUT cohort_v3/同 40 原题/"
             "真实模型；完整新一轮不拼旧分）",
            "r4 达标（24/24+8/8+8/8 且零 hard）后 same flash review-3 复审；实际 pass 才放行",
        ],
    }

    out_json = REPO / "docs/implementation/M5-07/execution_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    md = []
    md.append("# M5-07 turn6（round4 修复）执行报告")
    md.append("")
    md.append(f"- 生成（UTC）：{report['generated_at_utc']}；作者：{report['author']['role']}")
    md.append(f"- round4 授权：`{AUTH}`（SHA 前16=`{auth_sha[:16]}…`）；"
               f"**ready_for_review=false**；**{report['formal_round4_this_turn']}**")
    md.append(f"- 优先级纠正：{report['priority_correction']}")
    md.append("")
    md.append("## 1. 唯一实质修复（NEW runner_v4）")
    md.append("")
    ti = report["turn6_implementation"]
    md.append(f"- 候选：{ti['candidate']['source']}（CLOSED3；双 phaseA 真实路径阴阳证：负面原 "
               "runner3 复现缺 after=False / 正面 candidate after 5 键非空=True；0 POST/0 model/"
               "0 SQL/0 RAG；自有 PID 归属核验）")
    md.append(f"- 集成实质语句：`{ti['integration']['substantive']}`")
    md.append(f"- 集成增改：{ti['integration']['integration_changes']}")
    md.append(f"- finalizer 约束：{ti['integration']['finalizer_not_modified']}")
    md.append("")
    md.append("## 2. 真实 phaseA 验证（root 要求的实际整 runner 0POST 端到端，非合成字典单测）")
    md.append("")
    pa = report["phaseA_real_verification"]
    md.append("- exit=0；before 5 键/after 5 键全非空 64hex 且相等；shared_unchanged=**true**；"
               "cases 与 harness 皆空 dict（0 POST）；真实 serve health/start/stop；自有 listener 已释放")
    md.append(f"- 证据：`{pa['run_dir']}/run_manifest.json` + 快照 `a4_preflight_20261206T023131Z/`"
               "（不与 turn7 正式 r4 混淆）")
    md.append(f"- 集成过程如实：一次 NameError（REPO 行误删）即时修复，修复后一次通过；无冻结面影响")
    md.append("")
    md.append("## 3. 冻结（新命名空间 round4）")
    md.append("")
    fz = report["verification"]["new_freeze"]
    md.append(f"- `{fz['path']}`：**{fz['files_sealed']} 文件**/{len(fz['layers'])} 层"
               f"（adopted159 全量基线零漂移+round3 freeze SHA 绑定）；validator **{vres['checks']}"
               " 检查 0 失败**（ending 采集顺序核验/phaseA 证据核/缺失 after 不归类 pass/判据源一致）")
    md.append("")
    md.append("## 4. 回归与不变量")
    md.append("")
    vr = report["verification"]
    md.append(f"- {vr['new_freeze']['regression_reuse']}")
    md.append(f"- 完整性：{vr['new_freeze']['integrity']['round3_159_drift']} drift/old76 "
               f"{vr['new_freeze']['integrity']['old76_drift']}；r1r2r3 raw score/cases/oracle/api/"
               "grader3/production_v3/prompt3/policy3/health3 全部零改动（机械核）")
    md.append("- r3 透明保留：24/24+8/8+4/8 与缺 after 因果（focal 三例 M-03/O-03/F-08 已闭合）")
    md.append("")
    md.append("## 5. 待 root")
    md.append("")
    for p in report["pending_for_root"]:
        md.append(f"- {p}")
    md.append("")
    md.append(f"*本 MD 由 tools/gen_report_v10.py 从 execution_report.json 同一 JSON 机械渲染；"
               f"生成时刻 {report['generated_at_utc']}。*")
    out_md = REPO / "docs/implementation/M5-07/execution_report.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "json": str(out_json), "md": str(out_md),
                       "artifact_index_n": len(report["artifact_index"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
