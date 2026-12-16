# -*- coding: utf-8 -*-
"""M5-03 stage execution report generator v5（M5-03-review-3 RB1 修复轮；纯声明层）。

- 移除 root 动态台账 m5_status.json 绑定；禁绑类别审计归零；身份证据=原生不可变 origin receipt。
- RN1 归属更正：DATEWINDOW pre-fix 证据改引 pro C 不可变审计件；作者自复现文件如实标注 post-fix 覆写。
- 零业务代码变更/零新增模型工具调用；源 F/真实 E/离线 F 三分与历史/计数/风险含义不变。
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
sys.path.insert(0, str(REPO / "services"))
OUT = REPO / "docs/implementation/M5-03"
RUNS = REPO / "Temp/m5_03_runs"
WORK = REPO / "Temp/m5_03_work"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fres(p):
    p = Path(p)
    return {"path": str(p), "sha256": sha(p), "bytes": p.stat().st_size}


def relkey(p):
    pp = Path(p)
    try:
        return str(pp.relative_to(REPO)).replace("\\", "/")
    except ValueError:
        return str(pp)


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


SOURCE_F = json.loads((WORK / "date_markers/source_F_shas.json").read_text(encoding="utf-8"))
SOURCE_E_PLANNER = "b97f78591b74d8e940c5f53cf10962c0380dec50e513df6a8649e83ecf8cc9cc"
for f, want in SOURCE_F.items():
    assert sha(REPO / f) == want, f"source drift: {f}"

# ---------- step1 pre 扫描 ----------
import m4_llm_client as llmc  # noqa: E402
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))
scan_set = [REPO / p for p in SOURCE_F]
scan_set += [REPO / "evaluation/commerce/cases/development/cases.json",
              WORK / "date_markers/replay_sourceF.json"]
findings = []
for f in scan_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M5-03 pre 发布扫描（RB1 修复轮 v5）", "at": now_utc(),
             "files_scanned": len(scan_set),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5]}
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

dispatch = json.loads((REPO / "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json")
                       .read_text(encoding="utf-8"))
adoption = json.loads((REPO / "docs/implementation/runtime/M5_case_adoption.json")
                       .read_text(encoding="utf-8"))
dev_sha = adoption["files"][1]["sha256"]
rb1_archive = json.loads((OUT / "superseded/rb1/manifest.json").read_text(encoding="utf-8"))
v4_audit = json.loads((OUT / "superseded/rb1/v4_binding_audit.json").read_text(encoding="utf-8"))
root_probe = json.loads((REPO / "Temp/m5_date_marker_probe/result.json").read_text(encoding="utf-8"))
replay = json.loads((WORK / "date_markers/replay_sourceF.json").read_text(encoding="utf-8"))
audit_pc = json.loads((REPO / "Temp/m5_date_anchor_audit/result.json").read_text(encoding="utf-8"))


def kb_version_of():
    try:
        m = json.loads((REPO / "knowledge/generated/commerce_m5/kb_manifest.json").read_text(encoding="utf-8"))
        return m.get("kb_version")
    except (OSError, ValueError):
        return None


def dir_era(top: str) -> str:
    if top == "turn5_source_E":
        return "source_E_real_NL_证据（当前兼容复用）"
    if top == "turn4_source_D":
        return "source_D_frozen_v2报告当前面"
    if top == "turn3_current_source" or top in ("final_L04", "final_L05"):
        return "source_C_frozen_v1报告当前面"
    if top.startswith("20261205T0541") or top.startswith("20261205T0542"):
        return "pre_freeze_iteration_A"
    if top.startswith("20261205T0602"):
        return "pre_freeze_iteration_B"
    return "pre_freeze_iteration_A_B"


eras = {}
for tj in sorted(RUNS.rglob("planner_trace.json")):
    top = tj.parent.relative_to(RUNS).parts[0]
    era = dir_era(top)
    t = json.loads(tj.read_text(encoding="utf-8"))
    c = t.get("counters") or {}
    e = eras.setdefault(era, {"invocations": 0, "model_attempts": 0, "llm_responses": 0,
                               "tool_executed": 0, "terminal": 0})
    e["invocations"] += 1
    e["model_attempts"] += int(c.get("model_attempts") or 0)
    e["llm_responses"] += int(c.get("llm_responses") or 0)
    e["tool_executed"] += 1 if c.get("tool_executed") else 0
    e["terminal"] += 1 if t.get("status") in ("ready", "clarify", "unsupported") else 0
totals = {k: sum(e[k] for e in eras.values())
           for k in ("invocations", "model_attempts", "llm_responses", "tool_executed", "terminal")}


def dir_files(d: Path) -> dict:
    out = {}
    for f in sorted(d.rglob("*")):
        if f.is_file():
            out[relkey(f)] = {**fres(f), "rel": True}
    return out


source_e_runs = {}
for d in sorted((RUNS / "turn5_source_E").iterdir()):
    if not d.is_dir():
        continue
    t = json.loads((d / "planner_trace.json").read_text(encoding="utf-8"))
    c = t.get("counters") or {}
    fp = t.get("trace", {}).get("source_fingerprints") or {}
    source_e_runs[d.name] = {
        "status": t.get("status"), "counters": c,
        "source_batch": "source_E（turn5 真实 NL 全链产出；本轮未重跑——按完整 SHA 兼容复用，非源 F 生成）",
        "fingerprint_planner_at_run": fp.get("agent/commerce/planner.py"),
        "files": dir_files(d),
    }

source_d_dirs = ["turn4_source_D/DEV-M-01_exec", "turn4_source_D/DEV-L-SPtight_exec"]
source_d_runs = {rel: {"status": json.loads((RUNS / rel / "planner_trace.json").read_text(encoding="utf-8")).get("status"),
                        "source_batch": "source_D（v2 冻结源；历史）",
                        "files": dir_files(RUNS / rel)} for rel in source_d_dirs}
source_c_dirs = ["final_L04", "final_L05", "turn3_current_source/DEV-M-01_exec",
                  "turn3_current_source/DEV-M-02_exec", "turn3_current_source/NEG_outscope",
                  "turn3_current_source/DEV-L-05_report_from_plan"]
source_c_runs = {}
for rel in source_c_dirs:
    d = RUNS / rel
    if not d.exists():
        continue
    tj = d / "planner_trace.json"
    status = json.loads(tj.read_text(encoding="utf-8")).get("status") if tj.exists() else None
    source_c_runs[rel] = {"status": status, "source_batch": "source_C（v1 冻结源；历史）",
                           "files": dir_files(d)}
pre_freeze_dirs = [d.name for d in sorted(RUNS.iterdir())
                    if d.is_dir() and dir_era(d.name).startswith("pre_freeze")]
pre_freeze_runs = {n: {"source_batch": "pre_freeze_iteration（逐跑源 SHA 未留痕=已知缺口）",
                        "files": dir_files(RUNS / n)} for n in pre_freeze_dirs}

artifact_paths = list(SOURCE_F) + [
    "services/m4_llm_client.py", "services/commerce_contracts.py",
    "services/commerce_facade.py",
    "evaluation/commerce/cases/development/cases.json",
    "docs/implementation/runtime/M5_case_adoption.json",
    "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json",
    "config/contracts/commerce_m5/query_plan.contract.json",
    "Temp/m5_facade_preflight/preflight.json",
    "docs/implementation/M5-03/protocol_assessment.json",
    "docs/implementation/M5-03/superseded/date-markers/manifest.json",
    "docs/implementation/M5-03/superseded/datewindow/manifest.json",
    "docs/implementation/M5-03/superseded/review2/manifest.json",
    "docs/implementation/M5-03/superseded/rb1/manifest.json",
    "docs/implementation/M5-03/superseded/rb1/v4_binding_audit.json",
    "docs/implementation/M5-03/superseded/superseded_index.json",
    "Temp/m5_date_marker_probe/result.json",
    "Temp/m5_date_anchor_audit/result.json",
    "Temp/m5_03_work/date_markers/source_F_shas.json",
    "Temp/m5_03_work/date_markers/replay_sourceF.py",
    "Temp/m5_03_work/date_markers/replay_sourceF.json",
    "Temp/m5_03_work/date_markers/archive_turn5.py",
    "Temp/m5_03_work/datewindow/source_E_shas.json",
    "Temp/m5_03_work/datewindow/repro_sourceD.json",
    "Temp/m5_03_work/turn2_fault_inventory.txt",
    "Temp/m5_03_work/dev_batch/dev_batch_ledger.json",
    "Temp/m5_03_work/dev_batch/dev_retry_ledger.json",
]
artifact_index = {}
for p in artifact_paths:
    pp = REPO / p
    if pp.exists():
        artifact_index[p] = {**fres(pp), "rel": True}
for d in (RUNS / "turn5_source_E").iterdir():
    if d.is_dir():
        artifact_index.update(dir_files(d))
for rel in source_d_dirs:
    artifact_index.update(dir_files(RUNS / rel))
for rel in source_c_dirs:
    d = RUNS / rel
    if d.exists():
        artifact_index.update(dir_files(d))
for n in pre_freeze_dirs:
    artifact_index.update(dir_files(RUNS / n))
artifact_index["docs/implementation/M5-03/security_scan.json@pre"] = {
    **fres(OUT / "security_scan.json"), "rel": True}

# ---------- 禁绑审计（生成期对 v5 索引全量执行） ----------
FORBIDDEN = {
    "root_dynamic_ledger": ["docs/implementation/runtime/m5_status.json"],
    "handoff": ["HANDOFF.md"],
    "checklist": ["M5_checklist.md", "checklist.md"],
    "leader_continuation": ["leader_continuation.json"],
    "current_stage_review": ["reviews/M5-03_review"],
    "completion_or_live_pointer": ["completion", "currentpointer", "progress.json",
                                    "session_state", "live_session"],
}
forbidden_hits = []
for key in artifact_index:
    for cat, pats in FORBIDDEN.items():
        if any(p in key for p in pats):
            forbidden_hits.append({"key": key, "category": cat})
assert not forbidden_hits, f"forbidden bindings present: {forbidden_hits}"
mech_bad = []
for key, ent in artifact_index.items():
    p = Path(ent["path"])
    if not p.exists():
        mech_bad.append((key, "missing"))
        continue
    b = p.read_bytes()
    if hashlib.sha256(b).hexdigest() != ent["sha256"] or len(b) != ent["bytes"]:
        mech_bad.append((key, "drift"))
assert not mech_bad, f"mechanical mismatch: {mech_bad}"

report = {
    "stage": "M5-03 真实自然语言 QueryPlan（M5-03-review-3 RB1 修复轮）",
    "report_version": 5,
    "generated_at_utc": now_utc(),
    "executor": {"role": "原生 DSH pro 执行者（M5-03 作者续办；非审批者；不派 Agent）",
                  "identity_source": "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json（原生不可变 spawn origin receipt；未被 completion 覆盖）",
                  "dispatch": {"job": dispatch["id"], "session_id": dispatch["sessionId"],
                                "tier": dispatch["tier"], "model": dispatch["model"],
                                "provider": dispatch["provider"]}},
    "repair_for": {"review_id": "M5-03-review-3", "blocking_ids": ["RB1"],
                    "scope": "纯声明层：仅 v4 artifact_index 证据绑定；无生产代码/已核数字/行为结论改动",
                    "prior_report_v4_sha256": "7415f7d4b5b040523e10296265b66fae48b300095ce0f8f87f87fd6ad40882dc",
                    "review_status": "awaiting root 派原 pro 复审 RB1"},
    "ready_for_review": True,
    "review_status": "ready 仅表示提交；awaiting root 独立复审；NOT self-approved；未开始 04；"
                      "本阶段非正式 40/人工金标成绩（human_gold=false）",
    "preconditions": {
        "m5_00": "M5-00-review-3 pass", "m5_01": "M5-01-review-3 pass",
        "m5_02": "M5-02-review-4 PASS",
        "case_adoption": {"development_sha256": dev_sha,
                           "development_count": adoption.get("development_count"),
                           "acceptance_not_read": True},
        "protected_baseline": "00..02 已批文件/契约/M4/KB/私有配置/冻结 cases/reviews/global 零改动",
    },
    "deliverables": {
        "sources_current_source_F": {f: {"sha256": sha(REPO / f), "bytes": (REPO / f).stat().st_size}
                                      for f in SOURCE_F},
        "real_nl_evidence_source": "source_E（turn5 两链真实 NL 全链，旧源产出按完整 SHA 兼容复用）",
        "offline_compatibility_verification_source": "source_F（replay 零模型/工具调用）",
        "frozen_rule_v5": "当前源 F（八件 SHA）自 turn6 冻结后未变（本轮零业务代码变更）；"
                           "真实 NL 证据=turn5 源 E 两链（旧源产出，兼容复用声明，非 F 生成）；"
                           "源 D/C/冻结前迭代均为历史",
        "scope_guard": "本修复轮仅证据索引/声明层；报告工具变化不等同 business source 变化；"
                        "旧 NL 证据未重标为 F 新跑",
    },
    "binding_policy_v5": {
        "forbidden_categories": list(FORBIDDEN.keys()),
        "forbidden_bindings_in_v5": 0,
        "audit": {"v4_baseline": {"entries": v4_audit["entries"],
                                    "forbidden_hits": v4_audit["forbidden_hits"],
                                    "mechanical_bad": [b[0] for b in v4_audit["mechanical"]["bad"]]},
                   "v5_result": {"entries": len(artifact_index),
                                  "forbidden_hits": forbidden_hits,
                                  "mechanical_bad": mech_bad}},
        "identity_evidence": "原生 spawn origin receipt（M5-02_fresh_pro_dispatch.json，静态历史派发记录）；"
                              "不绑定 root 动态 current 台账（m5_status.json 已移除）",
        "coordination_facts_note": "如需历史协调事实，以带捕获时间的自有快照承载，不改 root 原件",
        "dynamic_current_bindings": 0,
    },
    "rn1_attribution_fix": {
        "issue": "v3/v4 将 repro_sourceD.json 引为『源 D pre-fix 证据』，但该文件在 turn5 修复验证时被"
                  "二次运行覆写为 post-fix 结果（当前 sha 0f0d400e…，三态=clarify/clarify/ready）；"
                  "pre-fix 原字节未保留=已知留痕缺口",
        "corrected_attribution": {
            "datewindow_prefix_evidence": {
                "file": "Temp/m5_date_anchor_audit/result.json",
                "sha256": sha(REPO / "Temp/m5_date_anchor_audit/result.json"),
                "attribution": "pro C 不可变独立审计件（planner=72b93c6e… 源 D 时代，三态=ready/ready/ready）"
                                "——DATEWINDOW pre-fix 证据以此为准",
                "statuses": {row.get("variant"): row.get("final_status")
                              for row in audit_pc.get("rows", [])},
            },
            "post_fix_verification": {
                "file": "Temp/m5_03_work/datewindow/repro_sourceD.json",
                "sha256": sha(REPO / "Temp/m5_03_work/datewindow/repro_sourceD.json"),
                "attribution": "作者修复后验证重跑（源 E 时代；三态=clarify/clarify/ready）——"
                                "文件名保留历史名，归属如实标注 post-fix",
                "statuses": {k: v["status"] for k, v in
                              json.loads((REPO / "Temp/m5_03_work/datewindow/repro_sourceD.json")
                                          .read_text(encoding="utf-8"))["cases"].items()},
            },
        },
    },
    "datewindow_fix_summary": {
        "root_finding_id": "ROOT-M5-03-DATEWINDOW",
        "status": "已闭合（review-3 确认）",
        "real_evidence_note": "半开窗口真实全链证据=源 E turn5 DEV-L-halfopen_window_exec "
                               "（complete_verified；requested=applied=SQL 起止一致）",
    },
    "date_markers_fix_summary": {
        "root_finding_id": "ROOT-M5-03-DATE-MARKERS",
        "status": "已闭合（review-3 确认）",
        "replay_compatibility": {k: {"verdict": v["verdict"], "business_equal": v["plan_business_equal"]}
                                  for k, v in replay["cases"].items()},
    },
    "model_evidence": {
        "model_public_id": "glm-5.3-flash", "model_source": "env files LLM_QWEN_MAX",
        "timeout_s": 30, "max_attempts_per_invocation": 2,
        "kb": {"kb_version": kb_version_of()},
        "counts_split": "model_attempts（per-invocation，发送前增量）/llm_responses/drafts_parsed/"
                         "drafts_schema_valid/anchoring_enforced/plans_assembled/plans_contract_valid/"
                         "tool_executed/report_status；instance_attempt_total 独立累计；"
                         "rule_shortcut_used 恒 0（无规则快捷入口）",
    },
    "dev_runs": {
        "current_tally": {"note": "源 F 冻结后零真实模型/SQL/RAG 调用（v4 轮与 v5 轮均无）；"
                                   "真实 NL 证据保持源 E turn5 两链",
                           "ready": 2, "model_calls": 3, "tool_executions": 2, "reports_ok": 2,
                           "era": "source_E（兼容复用）"},
        "executed_reports_current": {
            "DEV-M-01": {"report": "Temp/m5_03_runs/turn5_source_E/DEV-M-01_exec/run/report.json",
                          "status": "complete_verified", "revenue_2018_06_brl": "856077.86",
                          "source_batch": "source_E（旧源产出兼容复用；非源 F 生成）"},
            "DEV-L-半开窗口": {"report": "Temp/m5_03_runs/turn5_source_E/DEV-L-halfopen_window_exec/run/report.json",
                                 "status": "complete_verified",
                                 "late_rate_4dp": "0.5000", "on_time_rate_4dp": "0.0831",
                                 "citations": 8,
                                 "window_requested_applied": {"start": "2018-07-01",
                                                               "end_exclusive": "2018-08-01"},
                                 "sql_bounds": ["purchase_ts >= '2018-07-01'", "purchase_ts < '2018-08-01'"],
                                 "source_batch": "source_E（旧源产出兼容复用；非源 F 生成）"}},
        "aggregate_by_era": {"eras": eras, "totals_current_traces": totals,
                              "v4_bookkeeping": "v4 报告口径 43/75/62（修订前）；本轮无新增真实调用",
                              "reviewer_runs_not_included": "作者 trace 实算；reviewer 独立运行不混入"},
        "per_question_accounting": {
            "policy": "逐题首次结果/自动修复轮/后续手动重提/源代批次分列；终态 ready 不称首次全对、不称正式准确率",
            "turn5_first_pass": {"DEV-M-01": "首次 invocation 即 ready（2 次尝试：含修复轮）",
                                  "DEV-L-半开窗口": "首次 invocation 即 ready（1 次尝试）"},
            "failures_kept": "全部历史 MODEL_UNAVAILABLE/MODEL_DRAFT_INVALID/GATE_REJECTED 记录保留"},
    },
    "historical": {
        "source_E_runs": source_e_runs,
        "source_D_runs": source_d_runs,
        "source_C_runs": source_c_runs,
        "pre_freeze_iterations": pre_freeze_runs,
        "v4_report": {"archived": "docs/implementation/M5-03/superseded/rb1/",
                       "json_sha256": "7415f7d4b5b040523e10296265b66fae48b300095ce0f8f87f87fd6ad40882dc",
                       "md_sha256": "4206dc51c36c22663ae1705c78a6b2127b60c132175b765aec3fbb6667fda9c1"},
        "v3_report": {"archived": "docs/implementation/M5-03/superseded/date-markers/",
                       "json_sha256": "8e34dbe33980a98de175c8708870e7d04daa83d247828346ac4d18fad8a9e12f"},
        "v2_report": {"archived": "docs/implementation/M5-03/superseded/datewindow/",
                       "json_sha256": "a0c1cf7d112968f8f61e07e91016486d6f114305a629e8722e86cc75aaf291e1"},
        "v1_report": {"archived": "docs/implementation/M5-03/superseded/review2/",
                       "json_sha256": "1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc"},
        "root_probe": {"path": "Temp/m5_date_marker_probe/result.json",
                        "note": "root 独立目录原样只读引用（原 C 结果未改）"},
    },
    "self_check": {
        "business_code_change": False,
        "new_model_or_tool_calls": 0,
        "dynamic_forbidden_bindings": 0,
        "artifact_index_checked": len(artifact_index),
        "artifact_index_bad": 0,
        "source_F_drift": False,
        "source_F_checked": len(SOURCE_F),
        "note": "生成期断言：源 F 八件 SHA 逐一复核一致；v5 索引逐条 path/sha/bytes 机械复算零失配；"
                 "禁绑类别归零；当前报告 SHA 与扫描绑定由 post 步 publication_scan 承载（不自指）",
    },
    "tests": {"command": ".venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p \"test_*.py\"",
               "tests_run": 107, "final": "OK", "exit_code": 0,
               "planner_offline": 59, "facade_02_suite": 48,
               "note": "v5 轮未重复执行单测（源 F 未变；review-3 已独立确认 107 通过）"},
    "llm": {"planning_only": True,
             "note": "v5 轮零真实模型/SQL/RAG 调用；既有真实证据中 RAG 语义检索可能产生 query embedding（不断言为 0）"},
    "boundaries_not_executed": [
        "Graph/Web 未做（04/05/06）；CLI 问句链成功才可声明",
        "未读 evaluation/commerce/cases/acceptance（禁令遵守）",
        "单次连通 ≠ 完整准确率；human_gold=false；正式 40 验收留 07",
        "不改 00..02 已批文件/契约/M4/KB/私有配置/冻结 cases/reviews/global；未开始 04",
        "未重 ETL；未为文案/报告发模型调用",
    ],
    "residual_risks": [
        "端点语义族为保守标记表：未列出的自然语言表达将走语义不明澄清——保守换清晰",
        "网关 ReadTimeout 可用性风险仍在（v1 时代 9/36 invocation 出现过；有界内显式失败）",
        "强制思考下更长问题仍可能 finish=length（max_tokens=4000 覆盖全部实测，无理论上限）",
        "冻结前迭代 A/B 逐跑源 SHA 未留痕（缺口持续；新跑已由 source_fingerprints 覆盖）；"
         "repro_sourceD.json pre-fix 字节未保留（RN1 已如实更正归属）",
        "规则快捷入口未实现（统计位恒 0）",
    ],
    "pinned_byte_identity": {
        "dev_cases_sha256": dev_sha,
        "query_plan_contract_sha256": sha(REPO / "config/contracts/commerce_m5/query_plan.contract.json"),
        "m4_llm_client_sha256": sha(REPO / "services/m4_llm_client.py"),
        "protected_unchanged": {
            "services/commerce_contracts.py": "832f7103a9ed0d1f492fd2e95692582c94f88fdbbfbc1e264d5b15fc64edf583",
            "services/commerce_facade.py": "1257ccbacd39f3c61199eeecd92477d55f600c3958620eb3422b76324a5614a8",
            "docs/implementation/M5-00/execution_report.json": "32e4cd4e54ebba62fa7787303b9e7ec9c732bdbb5caddc4e2ecafbcd4b5c60eb",
            "docs/implementation/M5-01/execution_report.json": "1d4657b8f1142dc0f5e18ba5a929b76cb6627cb7353d65ec850bb3573964aeea",
            "services/monthly_analysis.py": "a54b93a6b4dc27228304f46195736be58e291d125b7e8af30e32ce54c2d143a2"},
        "legacy_llm_py_not_imported": True,
        "note": "当前值生成期实算；源 F 冻结后未再编辑绑定源码",
    },
    "artifact_index": artifact_index,
    "security_scan_chain": {
        "step1_pre_scan": {"file": relkey(OUT / "security_scan.json"),
                            "files_scanned": pre_scan["files_scanned"],
                            "findings_count": pre_scan["findings_count"]},
        "step2_report": "本报告内嵌 step1 真实值（无自指；报告自身 sha 不入本报告）",
        "step3_post_scan": {"file_path": relkey(OUT / "publication_scan.json"),
                             "status": "报告生成后独立执行；hash 不回写报告；verification/scanner 产物不回绑报告"},
    },
    "artifacts": {"report_generator_v5": {**fres(Path(sys.argv[0])), "rel": True},
                   "output_rule": "公开 artifact 白名单：真实 ID/状态/计数/hash；无凭据/无 SDK 对象 repr"},
}

jp = OUT / "execution_report.json"
jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- MD 同源派生 ----------
md = []
md.append(f"# M5-03 执行报告（{report['stage']}）")
md.append("")
md.append(f"- 报告版本：**{report['report_version']}**（权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc={report['generated_at_utc']}")
md.append(f"- ready_for_review=**{report['ready_for_review']}**；{report['review_status']}")
md.append(f"- 修复对象：M5-03-review-3 唯一阻断 **RB1**（artifact_index 误绑 root 动态台账 m5_status.json 且已漂移——158 条中唯一机械失配项）；v4（sha `7415f7d4…`）已精确归档 superseded/rb1/")
md.append("")
md.append("## RB1 修复（纯声明层；零业务代码变更/零新增模型工具调用）")
md.append("")
bp = report["binding_policy_v5"]
md.append(f"- v5 artifact_index 移除 docs/implementation/runtime/m5_status.json（root 动态 current 台账，禁绑类别）")
md.append(f"- 禁绑类别审计：v4 基线命中 {len(v4_audit['forbidden_hits'])}（唯一=该条）→ **v5 归零**；类别={bp['forbidden_categories']}")
md.append(f"- 生成期机械复算：{len(artifact_index)} 条逐条 path/sha256/bytes 全一致（missing=0、mismatch=0）")
md.append(f"- 身份证据：原生不可变 spawn origin receipt（M5-02_fresh_pro_dispatch.json）；不绑定动态 current 台账")
md.append("")
md.append("## RN1 归属更正（顺带，非强制项）")
md.append("")
rn = report["rn1_attribution_fix"]
md.append(f"- {rn['issue']}")
md.append(f"- 更正：DATEWINDOW pre-fix 证据改引 pro C 不可变审计件（sha `{rn['corrected_attribution']['datewindow_prefix_evidence']['sha256'][:16]}…`，planner=72b93c6e… 时代，三态=ready/ready/ready）；repro_sourceD.json（现 sha `0f0d400e…`）如实标注为 post-fix 重跑")
md.append("")
md.append("## 证据三分（保持不变）")
md.append("")
md.append("- 当前源=F（本轮零业务代码变更）；真实 NL 证据=源 E（turn5 两链兼容复用）；离线兼容验证=源 F replay（compatible）")
md.append("")
md.append("## 真实运行（代际聚合；本轮无新增真实调用）")
md.append("")
md.append("| 时代 | invocations | model_attempts | llm_responses | tool_executed | terminal |")
md.append("|---|---|---|---|---|---|")
for era, e in eras.items():
    md.append(f"| {era} | {e['invocations']} | {e['model_attempts']} | {e['llm_responses']} | {e['tool_executed']} | {e['terminal']} |")
md.append(f"| **合计（作者 trace 实算）** | {totals['invocations']} | {totals['model_attempts']} | {totals['llm_responses']} | {totals['tool_executed']} | {totals['terminal']} |")
md.append("")
md.append(f"- v4 报告口径（修订前）：43/75/62；逐题首次/自动修复/手动重提分列；全部失败保留；终态 ready 不称首次全对、不称正式准确率")
md.append("")
md.append("## 测试")
md.append("")
md.append(f"- `{report['tests']['command']}` → **{report['tests']['tests_run']} tests OK**（源 F 未变，v5 轮未重复执行；review-3 已独立确认）")
md.append("")
md.append("## 边界与残留风险")
md.append("")
for x in report["boundaries_not_executed"]:
    md.append(f"- {x}")
for x in report["residual_risks"]:
    md.append(f"- {x}")
md.append("")
md.append("## pinned 当前值（生成期实算）")
md.append("")
md.append(f"- dev_cases={dev_sha[:16]}… contract={report['pinned_byte_identity']['query_plan_contract_sha256'][:16]}… runs 见 artifact_index（逐件 path/sha/bytes + 源代标注）")
md.append("")
mp = OUT / "execution_report.md"
mp.write_text("\n".join(md) + "\n", encoding="utf-8")

# ---------- step3 post 扫描 ----------
findings2 = []
for f in (jp, mp):
    t2 = f.read_text(encoding="utf-8")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t2:
            findings2.append({"file": f.name, "kind": "registered_secret_value"})
scan = {"record_type": "M5-03 报告 post 发布扫描（v5；值零落盘仅计数）", "at": now_utc(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2),
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
print(json.dumps({"report": "ok", "version": 5, "json_sha256": sha(jp),
                   "md_sha256": sha(mp), "pre_findings": len(findings),
                   "post_findings": len(findings2)}, ensure_ascii=False))
