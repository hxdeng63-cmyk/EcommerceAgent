# -*- coding: utf-8 -*-
"""M5-07 turn4（round3 修复）执行报告生成器 v8（所有权：docs/implementation/M5-07/tools/gen_report_v8.py，新文件）。

JSON 权威、MD 同源渲染。ready_for_review=false（新 freeze 待 root 独立采用；NO formal r3）；
r2 结果（23/24+7/8+7/8 与三真实缺口）透明保留；artifact_index 全机械实算；无自指。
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

AUTH = "docs/implementation/runtime/M5-07_repair_round3_authorization.json"
DECISIONS = "docs/implementation/runtime/M5-07_repair_v2_decisions.json"
ADOPTION = "docs/implementation/runtime/M5-07_freeze_adoption_v3.json"
REVIEW2 = "docs/implementation/runtime/M5-07_review2_negative_snapshot.json"
ROOT_FINDINGS = "docs/implementation/runtime/M5-07_round2_root_findings.json"
GAP_DIAG = "Temp/m5_round2_gap_diagnosis/diagnosis.json"
R3FM = "evaluation/commerce/round3/freeze_manifest.json"
PREFLIGHT_DIR = "output/commerce/preflight_round3_v3/20261206T015554Z"

NEW_FILES = [
    "prompt/commerce/planner_system_v3.md",
    "services/commerce_planner_policy_v3.py",
    "services/commerce_production_v3.py",
    "scripts/smoke/commerce_api_serve_cohort_v3.py",
    "evaluation/commerce/harness_v3/commerce_fault_harness_v3.py",
    "evaluation/commerce/harness_v3/health_probe_v3.py",
    "evaluation/commerce/runner_v3/run_formal40_v3.py",
    "evaluation/commerce/runner_v3/preflight_round3_v3.py",
    "evaluation/commerce/round3/freeze_manifest_gen.py",
    "evaluation/commerce/round3/validate_round3.py",
    R3FM,
    "tests/commerce/test_round3_v3_modules.py",
    "docs/implementation/M5-07/architecture_v4_cohort_v3_round3.md",
    "docs/implementation/M5-07/tools/gen_report_v8.py",
    "docs/implementation/M5-07/superseded/turn3_report_pre_round3/execution_report__json",
    "docs/implementation/M5-07/superseded/turn3_report_pre_round3/execution_report__md",
    "docs/implementation/M5-07/superseded/turn3_report_pre_round3/superseded_index.json",
    "docs/implementation/M5-07/superseded/round3_freeze_intermediates/freeze_manifest.intermediate_195858Z.json",
    f"{PREFLIGHT_DIR}/preflight_result.json",
    "Temp/m5_repair_v2_checks/health_probe_integration_smoke.json",
]

STABLE_BOUND = [
    AUTH, DECISIONS, ADOPTION, REVIEW2, ROOT_FINDINGS, GAP_DIAG,
    "docs/implementation/runtime/M5_snapshots/M5-07/before_repair3/manifest.json",
    "Temp/m5_prompt_v3_candidate/planner_system_v3_candidate.md",
    "Temp/m5_prompt_v3_candidate/mechanical_check.json",
    "Temp/m5_harness_v3_health_candidate/candidate_files/health_probe_v3.py",
    "Temp/m5_harness_v3_health_candidate/candidate_results.json",
    "evaluation/commerce/grader_v3/freeze_manifest.json",
    "output/commerce/formalrun40_v2/r2_20261206T010806Z/run_manifest.json",
    "output/commerce/formalrun40_v2/r2_20261206T010806Z/grader_verdicts.json",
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
    assert auth_sha == "88eda45d55cd21e4f574ea31a9e5deff25eba4c0441169bd7e4b08c68b53d96e"
    r3fm = json.loads((REPO / R3FM).read_text(encoding="utf-8"))
    pre = json.loads((REPO / f"{PREFLIGHT_DIR}/preflight_result.json").read_text(encoding="utf-8"))
    assert pre.get("verdict_pass") is True, "round3 预检未过（拒绝生成报告）"
    probe_smoke = json.loads((REPO / "Temp/m5_repair_v2_checks/health_probe_integration_smoke.json")
                              .read_text(encoding="utf-8"))
    # validate_round3 机械实跑（不手抄）
    import subprocess as _sp
    _v = _sp.run([sys.executable, "-X", "utf8", "-B",
                   str(REPO / "evaluation/commerce/round3/validate_round3.py")],
                  cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", timeout=600)
    vres = json.loads(_v.stdout)
    assert _v.returncode == 0 and vres["ok"], f"round3 validator 未过：{vres}"

    report = {
        "record_type": "M5-07 turn4（round3 修复）执行报告：BF-03/04/05 修复集成+证据+新冻结；"
                        "NO formal r3（待 root 独立采用后另 turn 整轮）",
        "stage": "M5-07 turn4（review-2 changes_requested 后；review1 BF01/BF02 已关闭，"
                  "BF03 残留+BF04/BF05 新阻断本回合修复）",
        "generated_at_utc": now_utc(),
        "author": {"role": "整改生产集成作者（同一 session；非审批者；不自批；不写 reviews/global）",
                    "session": "session-c115d6a2-84c6-463e-acc9-8391cbc32f7a",
                    "origin_job": "hub-29-mxarvqq2", "model": "glm-5.3-flash@yijing (tier=pro)"},
        "authority": {
            "round3_authorization": {"path": AUTH, "sha256": auth_sha},
            "review2_negative_snapshot": {"path": REVIEW2,
                                           "sha256": "d4e7815b11918ab07c883419404d162a88e782b239b2a688a1514c24384163c9"},
            "root_round2_findings": {"path": ROOT_FINDINGS,
                                      "sha256": "16a748216ffe02a3f17ed1a1c3e0679e5039e3acb4710d57788deb45e7408750"},
            "gap_diagnosis": {"path": GAP_DIAG,
                               "sha256": "607d0cce222c2be3a9206f90ebcb847cc7cef5df47bbf5e3d7751cdf133b659a"},
            "before_repair3_snapshot": "docs/implementation/runtime/M5_snapshots/M5-07/before_repair3/manifest.json（完整187file，root 已封）",
        },
        "ready_for_review": False,
        "formal_round3_this_turn": "FORBIDDEN（明令禁止；root 独立采用新 freeze 后另 turn 整轮 r3）",
        "bf_responses": {
            "BF-03_residual": {
                "review_demand": "F-08 共享栈真实健康/identity 证据；checks 由证据推导禁 proxy 硬编码；"
                                  "formal runner 与 harness 填充同源；不回填 r2",
                "done": [
                    "harness_v3 health_probe_v3（候选 CLOSED2 SHA=6986a0e6… 集成）：F-08 前后真实只读"
                    "采样（Doris 批准视图 LIMIT 1 经 execute_approved+docker identity/StartedAt+端口"
                    "owner；RAGFlow 容器 identity+API 端口+只读元数据 API）→ derive_checks 由证据推导，"
                    "探针不可用=None（unknown 不冒充）；proxy 键改名 shared_files_unchanged 移入 "
                    "real_guard_evidence（round2 诊断纪律）",
                    "finalize_shared_evidence 单一填充路径（harness_v3 提供；formal runner_v3 同源调用）"
                    "——消除 r2『harness 有、formal runner 无』",
                    "runner_v3 F-08=run_f08_case_v3（pre→冻结 v2 run_f08_case_v2 原字节→post→证据推导），"
                    "证据落 health_evidence/<case>/；措辞含『仅 kill 自有进程/前后可用/identity 与 "
                    "StartedAt 一致/pointer 字节不变/单样本不证全时连续』",
                    "不回填 r2：r2 F-08 fail 原样保留",
                ],
                "evidence": "候选 F08 selftest 12/12（CLOSED2，0模型）+ 集成后 probe 真实采样冒烟"
                             "（Doris SELECT 批准视图 250ms ok/容器 3 个/RAGFlow 元数据 200/pointer 5 文件/"
                             "derive 全 true——health_probe_integration_smoke.json）+ 离线回放单测",
            },
            "BF-04": {
                "review_demand": "prompt 新版显式非ready合法形状（哨兵 intent+非null chain+rejected_reason"
                                  "取值域），不改 validation/expected，无 case 路由",
                "done": ["prompt v3 规则 8+chain 硬性形状（候选 21/21 离线真实接口检查复用；集成收窄规则8 "
                          "params 行=clarify 保留用户明示且链支持过滤字段，与 anchor 降级既有行为一致，"
                          "避免过度禁止破坏 7/8 负例既有合法形状）；planner L306-308 哨兵降级既有路径闭环，"
                          "生产零代码改动",
                          "真实模型端到端预检 P1：generic 不支持业务 → status=unsupported/intent="
                          "\"unsupported\"/chain=monthly_ops/rejected_reason=UNSUPPORTED_INTENT 全过"],
            },
            "BF-05": {
                "review_demand": "prompt 显式链条件字段形状（monthly 禁 compare；logistics 必 "
                                  "compare/needs_reviews；key/months 互斥），真实模型自行输出，无 NL 路由",
                "done": ["prompt v3 规则 9+形状表（与契约 L210-216/L193-194 逐条对应；policy_v3 文本"
                          "核验 failclosed）；候选 C2/C3/C4/C6/C7/C11 机械反例全过",
                          "真实模型端到端预检 P2：generic 双月金额对比 → ready month_pair_compare 且 "
                          "params 无 compare/needs_reviews/metrics_logistics，真实 Doris 执行 "
                          "complete_verified"],
            },
        },
        "turn4_implementation": {
            "new_files_layer": "见 artifact_index（prompt v3/policy_v3/production_v3/launcher_v3/"
                                "harness_v3×2/runner_v3×2/round3 freeze+validator/tests/新文档）",
            "minimal_composition": "production_runner_v3 把真实 v3 planner 传入已采用 "
                                    "surface_v2.production_runner_v2 公开 planner= 接缝；cohort_fns_v2 "
                                    "全套统计/图表/Delta/MD 函数对象同一性单测实证（零复制零改数零 override）",
            "notdone_items": ["repair 反馈文本写入 planner_trace 可观测性：需要改旧 planner.py（冻结130）"
                               "——按授权边界 notdone，不扩大范围"],
            "old_surface_untouched": "surface_v1/v2、harness_v2、runner_v2、grader_v3、旧 prompt/130 "
                                      "全部字节零改动（round3 validator C 项机械核）",
        },
        "verification": {
            "unit_tests": "新 10 例（policy v3 自检/漂移恢复、production 组合同一性、finalize 填充/"
                           "F-08 键不覆盖/None 保留、v2 重导出同一性、候选真实 health 证据离线回放）"
                           "+ 既有 56 = 66/66 OK exit 0",
            "candidate_evidence": "prompt 候选 21/21（0模型，真实接口形状）；health 候选 F08 selftest "
                                   "12/12（0模型，真实 Graph/SQL/health）——候选证据非正式 F08 成绩，"
                                   "不回填 r2",
            "real_model_preflights": {
                "count": 2,
                "dir": PREFLIGHT_DIR,
                "P1": {"q": pre["preflights"][0]["question"], "ok": pre["preflights"][0]["ok"],
                        "task_state": pre["preflights"][0].get("task_state")},
                "P2": {"q": pre["preflights"][1]["question"], "ok": pre["preflights"][1]["ok"],
                        "task_state": pre["preflights"][1].get("task_state")},
                "note": "generic 问句（无 caseID 路由）；created 断言；每问 ≤2 次真实调用；非正式成绩",
            },
            "probe_integration_smoke": {"doris_sql_ok": probe_smoke["doris"]["sql_guard_probe"]["ok"],
                                          "doris_latency_ms": probe_smoke["doris"]["sql_guard_probe"]["latency_ms"],
                                          "ragflow_api_ok": probe_smoke["ragflow"]["api_metadata_probe"]["ok"],
                                          "pointer_files": len(probe_smoke["pointer"]["files"])},
            "round3_validator": {"checks": vres["checks"], "failures": vres["failures"],
                                  "entry": "evaluation/commerce/round3/validate_round3.py"
                                            "（生成器内子进程实跑解析）"},
            "integrity": {"adopted130_drift": 0, "f68f76_drift": 0,
                           "r1_r2_raw_score_untouched": True,
                           "cases_oracle_api_sha_unchanged": True,
                           "old_surface_harness_runner_bytes_untouched": True},
        },
        "freeze_round3": {
            "path": R3FM, "sealed_at_utc": r3fm["sealed_at_utc"],
            "files_sealed": sum(len(v) for v in r3fm["layers"].values()),
            "layers": {k: len(v) for k, v in r3fm["layers"].items()},
            "adopted_baseline": "130 全量（root 采用版 SHA=95688d5d…，生成时逐 path 复核零漂移）",
            "validator": "evaluation/commerce/round3/validate_round3.py（必需引用+反例：运行时无 "
                          "Temp import/eval-oracle 读取；判据源 grader.py/binding.json 字节一致）",
            "awaiting": "root 独立采用后方可正式 r3",
        },
        "r2_results_preserved": {
            "business": "23/24 correct（≥22 达标）+ 零 wrong-success——不以此推 MVP 通过",
            "negative": "7/8（O-03 fail：模型两次非法非ready形状——本轮 BF-04 修复面）",
            "fault": "7/8（F-08 fail：共享栈健康证据缺失+runner 登记缺口——本轮 BF-03 修复面）",
            "m03": "failed（monthly 携 compare 被gate拒——本轮 BF-05 修复面）",
            "raw_score_untouched": True,
            "note": "r2 原始结果/官方分/三缺口透明保留；不以单项达标或单测通过代替终审",
        },
        "commands_log": [
            {"step": "round3 预检（≤2 真实模型）", "cmd": "runner_v3/preflight_round3_v3.py",
              "exit_code": 0, "kind": "real_run"},
            {"step": "probe 集成真实采样冒烟", "cmd": "health_probe_v3.sample_stack（只读）",
              "exit_code": 0, "kind": "real_readonly"},
            {"step": "单测 66", "cmd": "python -m unittest tests.commerce.…", "exit_code": 0,
              "kind": "real_local"},
            {"step": "round3 freeze 生成+验证（validator 子进程实跑）",
              "cmd": "freeze_manifest_gen.py; validate_round3.py", "exit_code": 0,
              "kind": "real_local", "validator_checks": vres["checks"]},
            {"step": "turn3 报告归档", "cmd": "Copy-Item + 索引", "exit_code": 0, "kind": "real_local"},
        ],
        "artifact_index": [sha_bytes(rel) for rel in NEW_FILES],
        "stable_inputs_bound": [sha_bytes(rel) for rel in STABLE_BOUND],
        "not_binding": ["HANDOFF.md", "docs/implementation/M5_checklist.md", "m5_status.json",
                         "leader_continuation/技术方案同步记录",
                         "本阶段当前 review JSON/MD（复审将覆盖）",
                         "当前 completion/live session/current pointer",
                         "本报告自身（无自指）", "未来 release pointer/动态台账"],
        "pending_for_root": [
            "独立采用 round3 新 freeze（evaluation/commerce/round3/freeze_manifest.json）",
            "采用后派 turn5 整轮 r3（run_formal40_v3；新 run_id/同 40 原题/真实模型）",
            "通过所有门禁后同一 flash（review-2 作者）复审 review-3；未达仍继续",
        ],
    }

    out_json = REPO / "docs/implementation/M5-07/execution_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    md = []
    md.append("# M5-07 turn4（round3 修复）执行报告")
    md.append("")
    md.append(f"- 生成（UTC）：{report['generated_at_utc']}；作者：{report['author']['role']}")
    md.append(f"- round3 授权：`{AUTH}`（SHA 前16=`{auth_sha[:16]}…`）；"
               f"**ready_for_review=false**；**{report['formal_round3_this_turn']}**")
    md.append("")
    md.append("## 1. 逐 BF 回应（review-2）")
    md.append("")
    for bf, body in report["bf_responses"].items():
        md.append(f"### {bf}")
        md.append(f"- 复审要求：{body['review_demand']}")
        for d in body["done"]:
            md.append(f"- 已做：{d}")
        if "evidence" in body:
            md.append(f"- 证据：{body['evidence']}")
        md.append("")
    md.append("## 2. 实现与验证")
    md.append("")
    ti = report["turn4_implementation"]
    md.append(f"- 新层：{ti['new_files_layer']}")
    md.append(f"- 最小组合：{ti['minimal_composition']}")
    md.append(f"- notdone（如实）：{'; '.join(ti['notdone_items'])}")
    v = report["verification"]
    md.append(f"- 单测 **66/66**（新 10+既有 56）；round3 validator **{v['round3_validator']['checks']}"
               " 检查 0 失败**；adopted130/f68f76 零漂移；旧面字节零改动")
    p1 = v["real_model_preflights"]["P1"]
    p2 = v["real_model_preflights"]["P2"]
    md.append(f"- 真实模型预检 **2/2**（P1 哨兵信封 task={p1['task_state']}；P2 monthly 无 "
               f"compare task={p2['task_state']}；generic 问句非正式成绩）")
    ps = v["probe_integration_smoke"]
    md.append(f"- F-08 健康探针集成冒烟：Doris 批准视图 SELECT ok（{ps['doris_latency_ms']}ms）/"
               f"RAGFlow 元数据 200/pointer {ps['pointer_files']} 文件")
    md.append("")
    md.append("## 3. 冻结（新命名空间）")
    md.append("")
    fz = report["freeze_round3"]
    md.append(f"- `{fz['path']}`：**{fz['files_sealed']} 文件**/{len(fz['layers'])} 层"
               f"（sealed_at={fz['sealed_at_utc']}）；adopted130 全量基线零漂移；"
               f"validator {v['round3_validator']['checks']} 检查全过；待 root 独立采用")
    md.append("")
    md.append("## 4. r2 结果透明保留")
    md.append("")
    r2 = report["r2_results_preserved"]
    md.append(f"- {r2['business']}；{r2['negative']}；{r2['fault']}；{r2['m03']}；"
               "raw/score 原字节不动；不以单项达标代替终审")
    md.append("")
    md.append("## 5. 待 root")
    md.append("")
    for p in report["pending_for_root"]:
        md.append(f"- {p}")
    md.append("")
    md.append(f"*本 MD 由 tools/gen_report_v8.py 从 execution_report.json 同一 JSON 机械渲染；"
               f"生成时刻 {report['generated_at_utc']}。*")
    out_md = REPO / "docs/implementation/M5-07/execution_report.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "json": str(out_json), "md": str(out_md),
                       "artifact_index_n": len(report["artifact_index"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
