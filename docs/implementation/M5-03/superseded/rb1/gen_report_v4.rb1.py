# -*- coding: utf-8 -*-
"""M5-03 stage execution report generator v4（ROOT-M5-03-DATE-MARKERS 微修轮）。

- 当前源=F（turn6 微修：端点语义族分类）；真实 NL 证据=源 E（turn5，旧源产出兼容复用，非 F 生成）；
  离线兼容 replay=源 F 处理器（零模型/工具调用，非新 NL 准确率）——三者分别写清。
- 本轮零真实模型/SQL/RAG 调用（root 授权：仅确定性拒绝/澄清分支微修，未触 prompt/模型/SQL/业务分支）。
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
SOURCE_E = json.loads((WORK / "datewindow/source_E_shas.json").read_text(encoding="utf-8"))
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
pre_scan = {"record_type": "M5-03 pre 发布扫描（ROOT-M5-03-DATE-MARKERS 微修轮 v4）", "at": now_utc(),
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
dm_archive = json.loads((OUT / "superseded/date-markers/manifest.json").read_text(encoding="utf-8"))
root_probe = json.loads((REPO / "Temp/m5_date_marker_probe/result.json").read_text(encoding="utf-8"))
replay = json.loads((WORK / "date_markers/replay_sourceF.json").read_text(encoding="utf-8"))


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


# 源 E 真实 NL 证据（turn5；兼容复用声明）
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
    "docs/implementation/runtime/m5_status.json",
    "config/contracts/commerce_m5/query_plan.contract.json",
    "Temp/m5_facade_preflight/preflight.json",
    "docs/implementation/M5-03/protocol_assessment.json",
    "docs/implementation/M5-03/superseded/date-markers/manifest.json",
    "docs/implementation/M5-03/superseded/datewindow/manifest.json",
    "docs/implementation/M5-03/superseded/review2/manifest.json",
    "docs/implementation/M5-03/superseded/superseded_index.json",
    "Temp/m5_date_marker_probe/result.json",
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

report = {
    "stage": "M5-03 真实自然语言 QueryPlan（ROOT-M5-03-DATE-MARKERS 微修轮）",
    "report_version": 4,
    "generated_at_utc": now_utc(),
    "executor": {"role": "原生 DSH pro 执行者（M5-03 作者续办；非审批者；不派 Agent）",
                  "identity_source": "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json",
                  "dispatch": {"job": dispatch["id"], "session_id": dispatch["sessionId"],
                                "tier": dispatch["tier"], "model": dispatch["model"],
                                "provider": dispatch["provider"]}},
    "repair_for": {"root_finding": "ROOT-M5-03-DATE-MARKERS（root 新增微修 finding；区别于正式 review-2 B1/B2；"
                                    "前一轮 ROOT-M5-03-DATEWINDOW 之补充）",
                    "prior_report_v3_sha256": "8e34dbe33980a98de175c8708870e7d04daa83d247828346ac4d18fad8a9e12f",
                    "review_status": "awaiting root 派原 flash 独立复审"},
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
        "frozen_rule_v4": "当前源 F（八件 SHA）本轮零真实模型/SQL/RAG 调用（root 授权：微修仅触确定性拒绝/澄清分支）；"
                           "真实 NL 证据=turn5 源 E 两链（旧源产出，兼容复用声明，非 F 生成）；"
                           "源 D/C/冻结前迭代均为历史（逐件实 SHA/未留痕缺口如实）",
        "scope_guard": "本微修只改确定性拒绝/澄清分支（锚定端点语义分类）；未触 prompt/模型调用/SQL/业务分支——"
                        "root 免重跑条件成立，未扩大修改",
    },
    "date_markers_fix": {
        "root_finding_id": "ROOT-M5-03-DATE-MARKERS",
        "distinct_from_formal_b": "root 新增微修 finding；区别于正式 review-2 B1/B2（独立归属，原 flash 复审）",
        "finding": "root 于冻结源 E 下实际复现：问句『…（不含起点和终点，开区间）…』+ 合法 draft.window "
                    "{2018-07-01, 2018-08-01} 仍 ready 零 violation——_EXCLUSIVE_MARKERS 把『开区间』当半开"
                    "同义词，而 (start,end) 同时排除起点，系统 window 仅支持 [start, end_exclusive)"
                    "（root 探针 Temp/m5_date_marker_probe/result.json；planner=b97f7859… 时代）",
        "fix_semantics": [
            "端点语义族分类（顺序掩码防正负词互撞）：half_open=『半开/截止日期不含/不含截止/起含止不含』；"
            "inclusive=『闭区间/含截止/包含截止』；open=『开区间/不含起点(和终点)/排除起点』",
            "仅纯 half_open 命中才按现有半开逐项承接 draft.window；其余一律沿 00 既有 clarify 码澄清：",
            "open → 『系统仅支持 [start, end_exclusive)（起点含），无法按开区间原义承接，请按半开重述』",
            "inclusive → 『截止含口径，请按截止不含重述』；跨族同时命中（如『半开并闭区间』）→ 自相矛盾澄清——"
            "不因任一标志命中就 ready",
            "子串陷阱处理：『半开区间』先掩码再扫『开区间』（真半开不误拒）；『不含截止』先掩码再扫『含截止』"
            "（真半开不误判闭区间）",
            "不扩展任意自然语言理解；无新 contract 枚举；确定性检查仍只验证真实 draft",
        ],
        "tests_added": "8 例：root 原样 repro clarify/无『开区间』词变体 clarify/真半开不误拒/"
                        "不含截止不误判/分类器族断言/矛盾双命中 clarify/错漏窗口保持 clarify",
        "tests_total": "99→107（全绿）",
        "replay_compatibility": {
            "scope": "源 F 处理器重放源 E 真实 NL 产出的锚定+00 闸层（零真实模型/工具调用；非新 NL 准确率）",
            "cases": {k: {"verdict": v["verdict"], "downgrade": v["anchor_downgrade_to"],
                           "business_equal": v["plan_business_equal"]}
                       for k, v in replay["cases"].items()},
            "evidence": "Temp/m5_03_work/date_markers/replay_sourceF.json（逐例源 E plan/trace 输入 SHA + "
                         "源 F 处理器 SHA）",
        },
        "real_evidence_note": "本轮未发模型/SQL/RAG 调用；半开窗口真实全链证据仍为源 E turn5 "
                               "（DEV-L-halfopen_window_exec，complete_verified，requested=applied=SQL 起止一致）",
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
        "current_tally": {"note": "本轮（源 F）零真实模型/SQL/RAG 调用——真实 NL 证据保持源 E turn5 两链",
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
                              "v3_bookkeeping": "v3 报告口径 43/75/62（修订前）；本轮无新增真实调用",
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
        "v3_report": {"archived": "docs/implementation/M5-03/superseded/date-markers/",
                       "json_sha256": "8e34dbe33980a98de175c8708870e7d04daa83d247828346ac4d18fad8a9e12f",
                       "md_sha256": "cb41e04e5312e28e8a4d98765a0fd7287eece7624418a3660cec6f13d7ed3f33"},
        "v2_report": {"archived": "docs/implementation/M5-03/superseded/datewindow/",
                       "json_sha256": "a0c1cf7d112968f8f61e07e91016486d6f114305a629e8722e86cc75aaf291e1"},
        "v1_report": {"archived": "docs/implementation/M5-03/superseded/review2/",
                       "json_sha256": "1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc"},
        "root_probe": {"path": "Temp/m5_date_marker_probe/result.json",
                        "note": "root 独立目录原样只读引用（原 C 结果未改）"},
    },
    "tests": {"command": ".venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p \"test_*.py\"",
               "tests_run": 107, "final": "OK", "exit_code": 0,
               "planner_offline": 59, "facade_02_suite": 48,
               "new_in_date_markers_fix": "端点语义族 8 例（root repro/变体/真半开不误拒/正负子串/矛盾/错漏保持）"},
    "llm": {"planning_only": True,
             "note": "本微修轮零真实模型/SQL/RAG 调用（root 授权免重跑，条件=未触 prompt/模型/SQL/业务分支——成立）；"
                      "既有真实证据中 RAG 语义检索可能产生 query embedding（不断言为 0）"},
    "boundaries_not_executed": [
        "Graph/Web 未做（04/05/06）；CLI 问句链成功才可声明",
        "未读 evaluation/commerce/cases/acceptance（禁令遵守；单测不读 expected/不做题库定制）",
        "单次连通 ≠ 完整准确率；human_gold=false；正式 40 验收留 07",
        "不改 00..02 已批文件/契约/M4/KB/私有配置/冻结 cases/reviews/global；未开始 04",
        "未重 ETL；未为文案/报告发模型调用",
    ],
    "residual_risks": [
        "端点语义族为保守标记表：未列出的自然语言表达（如『截止日期当天含』变体）将走语义不明澄清——保守换清晰",
        "网关 ReadTimeout 可用性风险仍在（v1 时代 9/36 invocation 出现过；有界内显式失败）",
        "强制思考下更长问题仍可能 finish=length（max_tokens=4000 覆盖全部实测，无理论上限）",
        "冻结前迭代 A/B 逐跑源 SHA 未留痕（缺口持续；新跑已由 source_fingerprints 覆盖）",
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
                             "status": "报告生成后独立执行；hash 不回写报告"},
    },
    "artifacts": {"report_generator_v4": {**fres(Path(sys.argv[0])), "rel": True},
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
md.append(f"- 修复对象：**ROOT-M5-03-DATE-MARKERS**（root 微修 finding，区别于正式 review-2 B1/B2）；"
           f"v3（sha `8e34dbe3…`）已精确归档 superseded/date-markers/；交原 flash 独立复审")
md.append("")
md.append("## 当前源/证据三分（防混标）")
md.append("")
md.append("- **当前源=F**（planner=`795e3961…` 时代八件；本轮零真实模型/SQL/RAG 调用——微修仅触确定性拒绝/澄清分支，免重跑条件成立）")
md.append("- **真实 NL 证据=源 E**（turn5 月度+半开窗口物流两链 complete_verified；旧源产出按完整 SHA 兼容复用，非 F 生成）")
md.append("- **离线兼容验证=源 F**（replay 零模型/工具调用：源 E 两例在 F 锚定+闸层下 verdict=compatible、business_equal）")
md.append("")
md.append("## DATE-MARKERS 修复")
md.append("")
dmf = report["date_markers_fix"]
md.append(f"- root 复现：『…（不含起点和终点，开区间）…』+ 正确 window 仍 ready——『开区间』被当半开同义词，"
           "而 (start,end) 排除起点；系统仅支持 [start, end_exclusive)")
for x in dmf["fix_semantics"]:
    md.append(f"- {x}")
md.append(f"- 单测：{dmf['tests_added']}；{dmf['tests_total']}")
md.append(f"- replay：{json.dumps(dmf['replay_compatibility']['cases'], ensure_ascii=False)}")
md.append("")
md.append("## 真实运行（代际聚合；本轮无新增真实调用）")
md.append("")
md.append("| 时代 | invocations | model_attempts | llm_responses | tool_executed | terminal |")
md.append("|---|---|---|---|---|---|")
for era, e in eras.items():
    md.append(f"| {era} | {e['invocations']} | {e['model_attempts']} | {e['llm_responses']} | {e['tool_executed']} | {e['terminal']} |")
md.append(f"| **合计（作者 trace 实算）** | {totals['invocations']} | {totals['model_attempts']} | {totals['llm_responses']} | {totals['tool_executed']} | {totals['terminal']} |")
md.append("")
md.append(f"- v3 报告口径（修订前）：43/75/62；逐题首次/自动修复/手动重提分列；全部失败保留；终态 ready 不称首次全对、不称正式准确率")
md.append("- 证据归属：真实 NL=源 E（兼容复用）；离线验证=源 F；旧数据未静默重标")
md.append("")
md.append("## 测试")
md.append("")
md.append(f"- `{report['tests']['command']}` → **{report['tests']['tests_run']} tests OK**（planner {report['tests']['planner_offline']} + 02 既有 {report['tests']['facade_02_suite']}）")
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
scan = {"record_type": "M5-03 报告 post 发布扫描（v4；值零落盘仅计数）", "at": now_utc(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2),
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
print(json.dumps({"report": "ok", "version": 4, "json_sha256": sha(jp),
                   "md_sha256": sha(mp), "pre_findings": len(findings),
                   "post_findings": len(findings2)}, ensure_ascii=False))
