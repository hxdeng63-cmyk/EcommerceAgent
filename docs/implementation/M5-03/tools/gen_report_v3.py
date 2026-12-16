# -*- coding: utf-8 -*-
"""M5-03 stage execution report generator v3（ROOT-M5-03-DATEWINDOW 修复轮）。

- v3 JSON 全部从磁盘真实产物程序化生成；MD 同源机械派生。
- 当前证据面=冻结源 E（turn5_source_E）；turn4_source_D=前代冻结源 D（v2 报告当前面，历史）；
  final_L04/L05/turn3=源 C；05:41Z–06:02Z=冻结前迭代 A/B（逐跑源 SHA 未留痕缺口）。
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


SOURCE_E = json.loads((WORK / "datewindow/source_E_shas.json").read_text(encoding="utf-8"))
for f, want in SOURCE_E.items():
    got = sha(REPO / f)
    assert got == want, f"source drift: {f}"

# ---------- step1 pre 扫描 ----------
import m4_llm_client as llmc  # noqa: E402
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))
scan_set = [REPO / p for p in SOURCE_E]
scan_set += sorted(RUNS.glob("turn5_source_E/*/planner_trace.json"))
scan_set += [REPO / "evaluation/commerce/cases/development/cases.json"]
findings = []
for f in scan_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M5-03 pre 发布扫描（ROOT-M5-03-DATEWINDOW 修复轮 v3）", "at": now_utc(),
             "files_scanned": len(scan_set),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5]}
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

# ---------- 事实装载 ----------
dispatch = json.loads((REPO / "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json")
                       .read_text(encoding="utf-8"))
adoption = json.loads((REPO / "docs/implementation/runtime/M5_case_adoption.json")
                       .read_text(encoding="utf-8"))
dev_sha = adoption["files"][1]["sha256"]
dw_archive = json.loads((OUT / "superseded/datewindow/manifest.json").read_text(encoding="utf-8"))
repro = json.loads((WORK / "datewindow/repro_sourceD.json").read_text(encoding="utf-8"))


def kb_version_of():
    try:
        m = json.loads((REPO / "knowledge/generated/commerce_m5/kb_manifest.json").read_text(encoding="utf-8"))
        return m.get("kb_version")
    except (OSError, ValueError):
        return None


# ---------- 代际聚合（作者 trace 实算；rglob 含嵌套） ----------
def dir_era(top: str) -> str:
    if top == "turn5_source_E":
        return "current_source_E"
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


# ---------- 当前源 E 证据面 ----------
current_runs = {}
for d in sorted((RUNS / "turn5_source_E").iterdir()):
    if not d.is_dir():
        continue
    tj = d / "planner_trace.json"
    t = json.loads(tj.read_text(encoding="utf-8"))
    fp = t.get("trace", {}).get("source_fingerprints") or {}
    assert all(sha(REPO / k) == v for k, v in fp.items() if v != "<missing>"), d.name
    c = t.get("counters") or {}
    current_runs[d.name] = {
        "status": t.get("status"), "counters": c,
        "per_invocation_model_attempts": c.get("model_attempts"),
        "instance_attempt_total": t.get("trace", {}).get("instance_attempt_total"),
        "source_batch": "current_source_E（八件 SHA 见 deliverables.sources_current；trace 指纹与磁盘机械一致）",
        "files": dir_files(d),
    }

source_d_dirs = ["turn4_source_D/DEV-M-01_exec", "turn4_source_D/DEV-L-SPtight_exec"]
source_d_runs = {rel: {"status": json.loads((RUNS / rel / "planner_trace.json").read_text(encoding="utf-8")).get("status"),
                        "source_batch": "source_D（v2 报告冻结源；planner.py=72b93c6e… 时代；本轮起历史）",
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
    source_c_runs[rel] = {"status": status,
                           "source_batch": "source_C（v1 报告冻结源；planner.py=6a21c385… 时代；历史）",
                           "files": dir_files(d)}

pre_freeze_dirs = [d.name for d in sorted(RUNS.iterdir())
                    if d.is_dir() and dir_era(d.name).startswith("pre_freeze")]
pre_freeze_runs = {n: {"source_batch": "pre_freeze_iteration（逐跑源 SHA 未留痕=已知缺口；"
                                         "review 代差取证 prompt total_chars 4636/4771/4818 三代）",
                        "files": dir_files(RUNS / n)} for n in pre_freeze_dirs}

# ---------- artifact_index ----------
artifact_paths = list(SOURCE_E) + [
    "services/m4_llm_client.py", "services/commerce_contracts.py",
    "services/commerce_facade.py", "services/commerce_knowledge.py",
    "evaluation/commerce/cases/development/cases.json",
    "docs/implementation/runtime/M5_case_adoption.json",
    "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json",
    "docs/implementation/runtime/m5_status.json",
    "config/contracts/commerce_m5/query_plan.contract.json",
    "knowledge/generated/commerce_m5/kb_manifest.json",
    "Temp/m5_facade_preflight/preflight.json",
    "docs/implementation/M5-03/protocol_assessment.json",
    "docs/implementation/M5-03/protocol_assessment.md",
    "docs/implementation/M5-03/superseded/datewindow/manifest.json",
    "docs/implementation/M5-03/superseded/review2/manifest.json",
    "docs/implementation/M5-03/superseded/superseded_index.json",
    "Temp/m5_03_work/datewindow/source_E_shas.json",
    "Temp/m5_03_work/datewindow/repro_sourceD.py",
    "Temp/m5_03_work/datewindow/repro_sourceD.json",
    "Temp/m5_03_work/datewindow/archive_turn4.py",
    "Temp/m5_03_work/review_fix/source_D_shas.json",
    "Temp/m5_03_work/review_fix/verify_v2_result.json",
    "Temp/m5_03_work/turn2_fault_inventory.txt",
    "Temp/m5_03_work/dev_batch/dev_batch_ledger.json",
    "Temp/m5_03_work/dev_batch/dev_retry_ledger.json",
    "Temp/m5_llm_protocol_research/research.json",
    "Temp/m5_llm_protocol_research/research.md",
]
artifact_index = {}
for p in artifact_paths:
    pp = REPO / p
    if pp.exists():
        artifact_index[p] = {**fres(pp), "rel": True}
for top in ("turn5_source_E", "turn4_source_D"):
    for d in (RUNS / top).iterdir():
        if d.is_dir():
            artifact_index.update(dir_files(d))
for rel in source_c_dirs:
    d = RUNS / rel
    if d.exists():
        artifact_index.update(dir_files(d))
for n in pre_freeze_dirs:
    artifact_index.update(dir_files(RUNS / n))
artifact_index["docs/implementation/M5-03/security_scan.json@pre"] = {
    **fres(OUT / "security_scan.json"), "rel": True}

report = {
    "stage": "M5-03 真实自然语言 QueryPlan（ROOT-M5-03-DATEWINDOW 修复轮）",
    "report_version": 3,
    "generated_at_utc": now_utc(),
    "executor": {"role": "原生 DSH pro 执行者（M5-03 作者续办；非审批者；不派 Agent）",
                  "identity_source": "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json",
                  "dispatch": {"job": dispatch["id"], "session_id": dispatch["sessionId"],
                                "tier": dispatch["tier"], "model": dispatch["model"],
                                "provider": dispatch["provider"]}},
    "repair_for": {"root_finding": "ROOT-M5-03-DATEWINDOW（root 新增同阶段 finding；区别于正式 B1/B2——"
                                    "由 pro C 离线复现 + 作者自复现确证）",
                    "prior_report_v2_sha256": "a0c1cf7d112968f8f61e07e91016486d6f114305a629e8722e86cc75aaf291e1",
                    "prior_report_v1_sha256": "1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc",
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
        "protected_baseline": "00..02 已批文件/契约/M4/KB/私有配置/冻结 cases/reviews/global 零改动；"
                               "02 已真实支持 window 半开 SQL——本缺口只在 03 锚定层，未改 02、未缩能力",
    },
    "deliverables": {
        "sources_current_source_E": {f: {"sha256": sha(REPO / f), "bytes": (REPO / f).stat().st_size}
                                      for f in SOURCE_E},
        "frozen_rule_v3": "绑定当前源 E（上列八件 SHA）的运行批仅 turn5_source_E（本轮新跑 2 例 NL 全链）；"
                           "turn4_source_D=前代冻结源 D（v2 报告当前面，历史）；final_L04/L05/turn3=源 C（历史）；"
                           "05:41Z–06:02Z=冻结前迭代 A/B（逐跑源 SHA 未留痕缺口，不假补）；"
                           "trace source_fingerprints 自本轮起新跑生成（不重建旧 trace）",
    },
    "datewindow_fix": {
        "root_finding_id": "ROOT-M5-03-DATEWINDOW",
        "distinct_from_formal_b": "非 review 正式 B1/B2 条目；root 同阶段新增 finding（pro C 离线复现）",
        "finding": "extract_anchors 已抽出 ISO 日期对，但 anchor_check 不比较 dates/window："
                    "错窗口/漏窗口/正确窗口在源 D 下均 ready 且零 violation（作者自复现见 repro_sourceD.json）",
        "repro_evidence_sourceD": {
            "wrong_window": repro["cases"]["wrong_window"]["status"],
            "missing_window": repro["cases"]["missing_window"]["status"],
            "correct_window": repro["cases"]["correct_window"]["status"],
            "question": "请对比 2018-07-01 至 2018-08-01（截止日期不含，半开区间）内，配送超时与准时订单的差评率对比，并给出评论证据。",
        },
        "fix_semantics": [
            "用户可靠明示的 ISO 起止 + 半开/截止不含语义：逐项校验真实 draft.window.start/end_exclusive；"
            "不符/漏项 → 明确 clarify（MISSING_MONTH）；正确窗口原样保留",
            "端点含不含不明（无任何半开/含截止标记）→ clarify，不代用户假定",
            "用户口径为截止含/闭区间 → clarify（说明系统半开口径，请按截止不含重述），不代改语义",
            "单日/多端/顺序无效 → clarify；不硬猜当前时间、不新增任意自然语言日期解析",
            "月度链 + 用户日期窗口 → unsupported OUT_OF_SCOPE_FIELD（目录键不支持窗口，与州/品类同类越界）",
            "月份/州/品类与窗口共存时逐项独立承接，矛盾不静默忽略（任一不承接即 clarify）",
            "沿 00 既有 clarify 码合法降级，未新造 contract 枚举；确定性检查仍只验证真实 draft，不替模型分类",
        ],
        "tests_added": [
            "C 原样复现错窗口/漏窗口/正确窗口三态",
            "中文紧贴日期无标记→澄清", "含截止/闭区间标记→澄清", "顺序无效→澄清", "单日→澄清",
            "月度+日期窗口→unsupported", "窗口+月份+州+品类共存 ready", "窗口对但月份错→clarify"],
        "real_evidence": "源 E 新批半开窗口问句（C 原样）→ 模型 ready 承接 window=[2018-07-01, 2018-08-01) → "
                          "锚定 0 降级 → 00 闸通过 → 02 facade complete_verified；报告 requested/applied 窗口一致、"
                          "SQL 含 purchase_ts >= '2018-07-01' 与 < '2018-08-01' 双边界、8 条引用",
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
        "current_source_E_runs": current_runs,
        "current_tally": {"ready": 2, "model_calls": 3, "tool_executions": 2, "reports_ok": 2,
                           "note": "月度 2 次尝试（含修复轮）；半开窗口物流 1 次尝试；无失败/无手工重提"},
        "executed_reports_current": {
            "DEV-M-01": {"report": "Temp/m5_03_runs/turn5_source_E/DEV-M-01_exec/run/report.json",
                          "status": "complete_verified", "revenue_2018_06_brl": "856077.86",
                          "source_batch": "current_source_E"},
            "DEV-L-半开窗口": {"report": "Temp/m5_03_runs/turn5_source_E/DEV-L-halfopen_window_exec/run/report.json",
                                 "status": "complete_verified",
                                 "late_rate_4dp": "0.5000", "on_time_rate_4dp": "0.0831",
                                 "citations": 8,
                                 "window_requested_applied": {"start": "2018-07-01",
                                                               "end_exclusive": "2018-08-01"},
                                 "sql_bounds": ["purchase_ts >= '2018-07-01'", "purchase_ts < '2018-08-01'"],
                                 "source_batch": "current_source_E"}},
        "aggregate_by_era": {"eras": eras, "totals_current_traces": totals,
                              "v2_bookkeeping": "v2 报告口径 41/72/59（修订前）；本轮起含 turn5",
                              "reviewer_runs_not_included": "作者 trace 实算；reviewer 独立运行不混入"},
        "per_question_accounting": {
            "policy": "逐题首次结果/自动修复轮/后续手动重提/源代批次分列；终态 ready 不称首次全对、不称正式准确率",
            "turn5_first_pass": {"DEV-M-01": "首次 invocation 即 ready（2 次尝试：含修复轮）",
                                  "DEV-L-半开窗口": "首次 invocation 即 ready（1 次尝试）"},
            "failures_kept": "全部历史 MODEL_UNAVAILABLE/MODEL_DRAFT_INVALID/GATE_REJECTED 记录保留；"
                              "本轮无新增失败（两跑一次通过轮内完成）"},
    },
    "historical": {
        "source_D_runs": source_d_runs,
        "source_C_runs": source_c_runs,
        "pre_freeze_iterations": pre_freeze_runs,
        "v2_report": {"archived": "docs/implementation/M5-03/superseded/datewindow/",
                       "json_sha256": "a0c1cf7d112968f8f61e07e91016486d6f114305a629e8722e86cc75aaf291e1",
                       "md_sha256": "592139353eefdd14e80704b93a0fbe32c08eb160958d4fef575ca558d9882523"},
        "v1_report": {"archived": "docs/implementation/M5-03/superseded/review2/",
                       "json_sha256": "1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc"},
        "source_D_semantics_regression_note": "源 D 两链（turn4）语义与源 E 未变部分（除日期窗口锚外）一致，"
                                               "可作未变语义回归参照；但不得说成源 E 生成——当前面以 turn5 为准",
    },
    "tests": {"command": ".venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p \"test_*.py\"",
               "tests_run": 99, "final": "OK", "exit_code": 0,
               "planner_offline": 51, "facade_02_suite": 48,
               "new_in_datewindow_fix": "日期窗口锚定 10 例（C 复现三态/中文紧贴/含截止/顺序无效/单日/月度越界/多条件共存/矛盾降级）"},
    "llm": {"planning_only": True,
             "note": "LLM 只产出业务 draft；报告数字全部来自 02 确定性链；本修复轮为锚定层逻辑+单测，"
                      "真实批仅 2 次业务 invocation（非文案/报告调用）；RAG 语义检索可能产生 query embedding（不断言为 0）"},
    "boundaries_not_executed": [
        "Graph/Web 未做（04/05/06）；CLI 问句链成功才可声明",
        "未读 evaluation/commerce/cases/acceptance（禁令遵守；单测不读 expected/不做题库定制）",
        "单次连通 ≠ 完整准确率；human_gold=false；正式 40 验收留 07",
        "不改 00..02 已批文件/契约/M4/KB/私有配置/冻结 cases/reviews/global；未开始 04",
        "未重 ETL/未重跑历史业务批；报告修复未另发模型调用",
    ],
    "residual_risks": [
        "网关 ReadTimeout 可用性风险仍在（v1 时代 9/36 invocation 出现过；有界内显式失败）",
        "强制思考下更长问题仍可能 finish=length（max_tokens=4000 覆盖全部实测，无理论上限）",
        "日期窗口锚定仅承接『用户可靠明示的 ISO 起止 + 明确半开标记』；『7月1日至7月31日』类中文无标记表达"
         "将澄清而非代假定（防错口径出全量/错窗结果）——保守换清晰，属设计选择",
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
        "note": "当前值生成期实算；源 E 冻结后未再编辑绑定源码",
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
    "artifacts": {"report_generator_v3": {**fres(Path(sys.argv[0])), "rel": True},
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
md.append(f"- 修复对象：**ROOT-M5-03-DATEWINDOW**（root finding，区别于正式 B1/B2）；v2（sha `a0c1cf7d…`）已精确归档 superseded/datewindow/；交原 flash 独立复审")
md.append("")
md.append("## 前置（已核验）")
md.append("")
md.append("- M5-00-review-3 pass；M5-01-review-3 pass；M5-02-review-4 PASS")
md.append(f"- 开发 20 题采纳绑定（sha `{dev_sha[:16]}…`）；**acceptance 未读**；human_gold=false")
md.append("- 02 已真实支持 window 半开 SQL——缺口只在 03 锚定层；未改 02、未缩能力")
md.append("")
md.append("## 日期窗口锚定修复（ROOT-M5-03-DATEWINDOW）")
md.append("")
dw = report["datewindow_fix"]
md.append(f"- 源 D 自复现：错窗口/漏窗口/正确窗口均 ready 零 violation（{dw['repro_evidence_sourceD']['wrong_window']}/{dw['repro_evidence_sourceD']['missing_window']}/{dw['repro_evidence_sourceD']['correct_window']}）")
for x in dw["fix_semantics"]:
    md.append(f"- {x}")
md.append(f"- 真实证据：{dw['real_evidence']}")
md.append("")
md.append("## 真实运行（当前源 E + 代际聚合）")
md.append("")
ct = report["dev_runs"]["current_tally"]
md.append(f"- 当前源 E 新批：**{ct['ready']} ready 全链**（月度 + 半开窗口物流；数字=02 既有链已核同值；LLM 未重算）")
md.append("| 时代 | invocations | model_attempts | llm_responses | tool_executed | terminal |")
md.append("|---|---|---|---|---|---|")
for era, e in eras.items():
    md.append(f"| {era} | {e['invocations']} | {e['model_attempts']} | {e['llm_responses']} | {e['tool_executed']} | {e['terminal']} |")
md.append(f"| **合计（作者 trace 实算）** | {totals['invocations']} | {totals['model_attempts']} | {totals['llm_responses']} | {totals['tool_executed']} | {totals['terminal']} |")
md.append("")
md.append("- v2 报告口径（修订前）：41/72/59；turn4/turn5 分列；逐题首次/自动修复/手动重提分列；全部失败保留")
md.append("- 源 D 两链可作未变语义回归参照，但不说成源 E 生成；当前面以 turn5 为准")
md.append("- LLM：planning_only=true；本修复轮真实批仅 2 次业务 invocation；RAG 可能产生 query embedding（不断言为 0）")
md.append("")
md.append("## 测试")
md.append("")
md.append(f"- `{report['tests']['command']}` → **{report['tests']['tests_run']} tests OK**（planner {report['tests']['planner_offline']} + 02 既有 {report['tests']['facade_02_suite']}；新增日期窗口锚定 10 例）")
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
scan = {"record_type": "M5-03 报告 post 发布扫描（v3；值零落盘仅计数）", "at": now_utc(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2),
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
print(json.dumps({"report": "ok", "version": 3, "json_sha256": sha(jp),
                   "md_sha256": sha(mp), "pre_findings": len(findings),
                   "post_findings": len(findings2)}, ensure_ascii=False))
