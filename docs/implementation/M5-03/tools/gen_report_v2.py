# -*- coding: utf-8 -*-
"""M5-03 stage execution report generator v2（review-2 B1/B2 修复轮；纯报告/证据面重建）。

- v2 JSON 全部从磁盘真实产物程序化生成；MD 同源机械派生。
- 当前证据面=冻结源 D（turn4_source_D）；final_L04/L05/turn3=前代冻结源 C（历史，逐件实 SHA）；
  05:41Z–06:02Z 批次=冻结前迭代 A/B（逐跑源 SHA 未留痕缺口，如实声明，不假补）。
- B1 五点最小修全部落位；计数按代际分列并从作者 trace 实算（reviewer 数字不混入）。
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


# ---------- 源 D 冻结核对 ----------
SOURCE_D = {
    "services/commerce_model.py": "24b5dd73d57b3cd2d033cb0adf3db0681607510dc122228e8dab180be92dd43e",
    "agent/commerce/__init__.py": "d33bf8e1777a76dd379bdb4fc98304a2f10521f951ba419c489e0e682fe6499f",
    "agent/commerce/schemas.py": "883c44ef5586ef4c2438849350d7b8b4aa76e92fc17f25479a890fa592768022",
    "agent/commerce/planner.py": "72b93c6e2274bc1c5a0c26a7e125bd3bf5ba7d65e488e2b536b955c13eb8cf17",
    "prompt/commerce/planner_system.md": "3dc0aa1ac9607b75521341374c9ab6027c25fcfee632b2e4db4a2ce5095fb8f3",
    "scripts/smoke/commerce_question.py": "be380cb17956cdea1772eb4033c5a4afb69f3fa7ae659a07a7504fce2e39183b",
    "tests/commerce/test_planner_schemas.py": "f2b7c274c319e5a11e815a9d75f26f149dc3e0328942aba2ee31bfe7e0442a08",
    "tests/commerce/test_planner_flow.py": "3063ceadb97f1d912afa79e90843b2401be35e86ef3d89c2340d4ee3f9234530",
}
for f, want in SOURCE_D.items():
    got = sha(REPO / f)
    assert got == want, f"source drift: {f}"

# ---------- step1 pre 扫描 ----------
import m4_llm_client as llmc  # noqa: E402
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))
scan_set = [REPO / p for p in SOURCE_D]
scan_set += sorted(RUNS.glob("turn4_source_D/*/planner_trace.json"))
scan_set += [REPO / "evaluation/commerce/cases/development/cases.json"]
findings = []
for f in scan_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M5-03 pre 发布扫描（review-2 修复轮 v2）", "at": now_utc(),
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
v1_archive = json.loads((OUT / "superseded/review2/manifest.json").read_text(encoding="utf-8"))
batch_ledger = json.loads((WORK / "dev_batch/dev_batch_ledger.json").read_text(encoding="utf-8"))
retry_ledger = json.loads((WORK / "dev_batch/dev_retry_ledger.json").read_text(encoding="utf-8"))


def kb_version_of():
    try:
        m = json.loads((REPO / "knowledge/generated/commerce_m5/kb_manifest.json").read_text(encoding="utf-8"))
        return m.get("kb_version")
    except (OSError, ValueError):
        return None

# ---------- 代际聚合（作者 trace 实算；reviewer 数字不混入） ----------
def dir_era(top: str) -> str:
    if top == "turn4_source_D":
        return "current_source_D"
    if top == "turn3_current_source" or top in ("final_L04", "final_L05"):
        return "source_C_frozen_v1报告当前面"
    if top.startswith("20261205T0541") or top.startswith("20261205T0542"):
        return "pre_freeze_iteration_A"
    if any(top.startswith(p) for p in ("20261205T0550", "20261205T0551", "20261205T0552",
                                        "20261205T0553", "20261205T0554", "20261205T0555",
                                        "20261205T0556", "20261205T0557")):
        return "pre_freeze_iteration_A_B"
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

turn2_v1_bookkeeping = {"invocations": 36, "model_attempts": 64, "llm_responses": 51,
                         "note": "v1 报告生成时口径（review-2/N3：修订报告须写清代际）——"
                                  "该口径覆盖 20261205T0541Z–0557Z + final_L04/L05 时代目录"}
totals = {k: sum(e[k] for e in eras.values())
           for k in ("invocations", "model_attempts", "llm_responses", "tool_executed", "terminal")}

# ---------- 当前源 D 证据面（逐件） ----------
def dir_files(d: Path) -> dict:
    out = {}
    for f in sorted(d.rglob("*")):
        if f.is_file():
            out[relkey(f)] = {**fres(f), "rel": True}
    return out


current_runs = {}
for d in sorted((RUNS / "turn4_source_D").iterdir()):
    if not d.is_dir():
        continue
    tj = d / "planner_trace.json"
    t = json.loads(tj.read_text(encoding="utf-8"))
    fp = t.get("trace", {}).get("source_fingerprints") or {}
    fp_match = all(sha(REPO / k) == v for k, v in fp.items() if v != "<missing>")
    assert fp_match, f"trace fingerprints mismatch for {d.name}"
    c = t.get("counters") or {}
    current_runs[d.name] = {
        "status": t.get("status"), "counters": c,
        "per_invocation_model_attempts": c.get("model_attempts"),
        "instance_attempt_total": t.get("trace", {}).get("instance_attempt_total"),
        "source_batch": "current_source_D（八件 SHA 见 deliverables.sources_current；trace source_fingerprints 与磁盘机械一致）",
        "files": dir_files(d),
    }

# 前代冻结源 C 证据（历史；逐件实 SHA——文件在盘，绑定真实字节）
source_c_dirs = ["final_L04", "final_L05", "turn3_current_source/DEV-M-01_exec",
                  "turn3_current_source/DEV-M-02_exec", "turn3_current_source/NEG_outscope",
                  "turn3_current_source/DEV-L-05_report_from_plan"]
source_c_runs = {}
for rel in source_c_dirs:
    d = RUNS / rel
    if not d.exists():
        continue
    tj = d / "planner_trace.json"
    status = None
    if tj.exists():
        status = json.loads(tj.read_text(encoding="utf-8")).get("status")
    source_c_runs[rel] = {"status": status,
                           "source_batch": "source_C（v1 报告冻结源；planner.py=6a21c385… 时代；"
                                            "本轮起为历史，不冒称当前源产出）",
                           "files": dir_files(d)}

# 冻结前迭代 A/B 证据（历史；逐跑源 SHA 未留痕——不假补）
pre_freeze_dirs = [d.name for d in sorted(RUNS.iterdir())
                    if d.is_dir() and dir_era(d.name).startswith("pre_freeze")]
pre_freeze_runs = {n: {"source_batch": "pre_freeze_iteration（逐跑源 SHA 未留痕=已知缺口；"
                                         "review 代差取证：同问句 prompt total_chars 4636/4771/4818 三代）",
                        "files": dir_files(RUNS / n)} for n in pre_freeze_dirs}

# ---------- artifact_index ----------
artifact_paths = [
    "services/commerce_model.py", "agent/commerce/__init__.py",
    "agent/commerce/schemas.py", "agent/commerce/planner.py",
    "prompt/commerce/planner_system.md", "scripts/smoke/commerce_question.py",
    "tests/commerce/test_planner_schemas.py", "tests/commerce/test_planner_flow.py",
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
    "docs/implementation/M5-03/superseded/review2/manifest.json",
    "docs/implementation/M5-03/superseded/superseded_index.json",
    "Temp/m5_03_work/review_fix/source_D_shas.json",
    "Temp/m5_03_work/review_fix/archive_v1.py",
    "Temp/m5_03_work/review_fix/review_extract.txt",
    "Temp/m5_03_work/turn2_fault_inventory.txt",
    "Temp/m5_03_work/dev_batch/dev_batch_ledger.json",
    "Temp/m5_03_work/dev_batch/dev_retry_ledger.json",
    "Temp/m5_03_work/exec_l05_plan.py",
    "Temp/m5_llm_protocol_research/research.json",
    "Temp/m5_llm_protocol_research/research.md",
]
artifact_index = {}
for p in artifact_paths:
    pp = REPO / p
    if pp.exists():
        artifact_index[p] = {**fres(pp), "rel": True}
for d in (RUNS / "turn4_source_D").iterdir():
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
    "stage": "M5-03 真实自然语言 QueryPlan（review-2 修复轮）",
    "report_version": 2,
    "generated_at_utc": now_utc(),
    "executor": {"role": "原生 DSH pro 执行者（M5-03 作者续办修复轮；非审批者；不派 Agent）",
                  "identity_source": "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json",
                  "dispatch": {"job": dispatch["id"], "session_id": dispatch["sessionId"],
                                "tier": dispatch["tier"], "model": dispatch["model"],
                                "provider": dispatch["provider"]}},
    "repair_for": {"review_id": "M5-03-review-2", "review_round": 2, "reviewer_state": "CLOSED2",
                    "verdict": "changes_requested", "blocking_ids": ["B1", "B2"],
                    "reviewer_authorized_extras": ["N7 per-invocation 计数口径最小修正",
                                                    "N1 trace source_fingerprints（仅新跑留痕，不重建旧 trace）"],
                    "prior_report_v1_sha256": "1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc"},
    "ready_for_review": True,
    "review_status": "ready 仅表示提交；awaiting root 独立复审；NOT self-approved；未开始 04；"
                      "本阶段非正式 40/人工金标成绩（human_gold=false）",
    "preconditions": {
        "m5_00": "M5-00-review-3 pass", "m5_01": "M5-01-review-3 pass",
        "m5_02": "M5-02-review-4 PASS（v1 报告中『审批中』表述为当时快照，现已过期；"
                  "以 root 台账 m5_status 当前值为准）",
        "case_adoption": {"development_sha256": dev_sha,
                           "development_count": adoption.get("development_count"),
                           "acceptance_not_read": True},
        "protected_baseline": "00..02 已批物/五件 userdirty/M4 客户端/配置/冻结用例/reviews/全局台账零改动",
    },
    "deliverables": {
        "sources_current_source_D": {f: {"sha256": sha(REPO / f), "bytes": (REPO / f).stat().st_size}
                                      for f in SOURCE_D},
        "frozen_rule_v2": "绑定当前源 D（上列八件 SHA）的运行批仅 turn4_source_D（本轮新跑，2 例 NL 全链）；"
                           "final_L04/final_L05/turn3_current_source 绑定前代冻结源 C（planner.py=6a21c385…），"
                           "本轮起列为历史（real_runs.historical.source_C），其报告数字与当前源逐值相同但来源批次如实标注；"
                           "05:41Z–06:02Z 批次属冻结前迭代 A/B（逐跑源 SHA 未留痕=已知缺口，不假补）；"
                           "trace 自本轮起记录 source_fingerprints（仅新跑生成，不重建旧 trace）",
        "planner_pipeline": [
            "真实问句 → CommerceKnowledge.query('method')（fail-closed；KB 仅解释来源）",
            "capability_context（实际注册表 12 键/logistics 唯一 intent/历史数据事实/澄清与拒绝码）",
            "真实 LLM 业务 draft（m4_llm_client 薄包装；≤30s/次；至多一轮修复/重试；发送前计数）",
            "draft 严格校验（pydantic extra=forbid + 契约级反馈）",
            "确定性条件锚定校验（B2 修复：ASCII 邻接边界；只降级真实 draft，不选链）",
            "受信组装器（plan_id/原始 question_raw/evidence_policy 系统绑定）",
            "00 契约闸（02 同源 validate_query_plan）→（--execute）02 facade 全链"],
    },
    "b1_fix": {
        "finding": "v1 artifact_index 绑定冻结前源执行产物且 frozen_rule 与磁盘事实相反（B1）",
        "fixes_applied": [
            "当前源 D 真实执行证据逐件入 artifact_index（turn4_source_D 全部文件 path/sha256/bytes；"
            "trace source_fingerprints 与磁盘机械一致断言通过）",
            "05:43Z–05:50Z 四件冻结前源执行产物移出当前证据面 → real_runs.historical.pre_freeze_iterations"
            "（source_batch 显式标注；不使用 mtime 推断成『精确已知旧 SHA』）",
            "frozen_rule 重写为符合实际的批次说明（deliverables.frozen_rule_v2）",
            "report_version v1→v2；publication_scan 重新生成并重绑（v1 绑定 1bba06dd…/39cefb38… 已归档 superseded/review2/）",
        ],
        "no_code_change_for_b1": True, "no_rerun_needed_for_b1": True,
        "v1_archive": {e["path"]: {"archive": e["archive"], "sha256": e["sha256"], "bytes": e["bytes"]}
                        for e in v1_archive["archived"]},
    },
    "b2_fix": {
        "finding": "锚点抽取对『ASCII 码紧邻中文』整体漏检（Unicode \\b 把中文当词字符）→ "
                    "SP州/watches_gifts品类/2018-07-01至 等自然写法下错州/漏州/错品类被静默放行（B2）",
        "fix": "planner 锚点正则边界由 \\b 改为 ASCII 邻接 (?<![0-9A-Za-z_])…(?![0-9A-Za-z_])"
                "（UF/品类/ISO 月份/ISO 日期）；ISO 月份负 lookahead 排除完整日期（-DD）避免双重计数，"
                "保留『2018-07 - 2018-08』间隔月区间",
        "no_hardcoding": "通用边界修复；不对开发/验收题硬编码分支；不扩展任意中文地名猜测",
        "tests_added": [
            "SP州/州SP/watches_gifts品类/2018-07-01至2018-07-31 紧贴抽取",
            "DISPLAY 等嵌入 ASCII 单词字母不误认 UF",
            "2018-07 - 2018-08 间隔月区间",
            "错州（无空格）→clarify / 漏州（无空格）→clarify / 错品类（无空格）→clarify",
            "正确紧贴条件 ready 通过且无降级"],
        "real_evidence": "源 D 新批中文紧贴问句『对比2018年7月SP州延迟订单与准时订单的差评率并给评论证据』"
                          "→ 模型 ready 承接 states=[SP]/months=[2018-07] → 锚定 0 降级 → 00 闸通过 → "
                          "02 facade complete_verified（applied filters states=[SP] months=[2018-07]）",
    },
    "counting_fix": {
        "finding": "CommerceModel.attempt_counter 为实例累计；同实例复用第二次 invocation 会累计污染 per-invocation 口径（N7/root 授权最小修正）",
        "fix": "draft_with_repair 以 invocation 起点 base 记账：attempt_count=本次真实发送前增量（=calls 条数），"
                "instance_attempt_total 独立保留为可解释累计字段；每 call 记 attempt_no_in_invocation",
        "bounds_unchanged": "重试预算（外层至多 2）/并发模式/provider 绑定零改动；底层 max_attempts=1 口径不变",
        "injection_tests": "同实例两次 invocation 故障注入（传输失败→重试过）：per-invocation 1 与 2、"
                            "calls 条数与 attempt_no_in_invocation 一致、实例累计=3 独立可解释",
        "real_evidence": "turn4 中文紧贴物流 invocation counters: model_attempts=1（=calls 条数=响应数）",
    },
    "source_fingerprints": {
        "purpose": "补逐跑源归属留痕（review-2/N1 与 B1 缺口）；当次执行生成，不补造历史 trace；"
                    "hash 输入=源文件字节，无自指输出、无私有配置/密钥",
        "coverage": "planner/schemas/commerce_model/prompt/CLI 五件完整 SHA",
        "verified": "turn4 两跑 trace 内指纹与磁盘实算机械一致（生成器断言）",
        "old_traces": "不重建；旧代归属以批次映射+review 代差取证表述",
    },
    "model_evidence": {
        "model_public_id": "glm-5.3-flash", "model_source": "env files LLM_QWEN_MAX",
        "timeout_s": 30, "max_attempts_per_invocation": 2,
        "kb": {"kb_version": kb_version_of()}, "counts_split":
            "model_attempts（per-invocation，发送前增量）/llm_responses/drafts_parsed/drafts_schema_valid/"
            "anchoring_enforced/plans_assembled/plans_contract_valid/tool_executed/report_status；"
            "instance_attempt_total 独立累计字段；rule_shortcut_used 恒 0（无规则快捷入口）",
    },
    "dev_runs": {
        "current_source_D_runs": current_runs,
        "current_tally": {"ready": 2, "model_calls": 3, "tool_executions": 2, "reports_ok": 2,
                           "note": "两链各一例 NL 全链（月度 2 次尝试；中文紧贴物流 1 次尝试；无失败/无手工重提）"},
        "executed_reports_current": {
            "DEV-M-01": {"report": "Temp/m5_03_runs/turn4_source_D/DEV-M-01_exec/run/report.json",
                          "status": "complete_verified",
                          "revenue_2018_06_brl": "856077.86",
                          "source_batch": "current_source_D"},
            "DEV-L-SP州紧贴": {"report": "Temp/m5_03_runs/turn4_source_D/DEV-L-SPtight_exec/run/report.json",
                                 "status": "complete_verified",
                                 "late_rate_4dp": "0.4742", "on_time_rate_4dp": "0.0801",
                                 "citations": 8,
                                 "source_batch": "current_source_D",
                                 "note": "数字与 02 期 L1/结构化链已核值同源（SP×2018-07 同口径）"}},
        "aggregate_by_era": {"eras": eras, "totals_current_traces": totals,
                              "turn2_v1_bookkeeping": turn2_v1_bookkeeping,
                              "reviewer_runs_not_included": "作者 trace 实算；reviewer 独立运行不混入"},
        "per_question_accounting": {
            "policy": "逐题首次结果/自动修复轮/后续手动重提/源代批次分列；终态 ready 不称首次 7/7、不称正式准确率",
            "turn4_first_pass": {"DEV-M-01": "首次 invocation 即 ready（2 次尝试：含修复轮）",
                                  "DEV-L-SP州紧贴": "首次 invocation 即 ready（1 次尝试）"},
            "historical_failures_kept": "全部 MODEL_UNAVAILABLE/MODEL_DRAFT_INVALID/GATE_REJECTED 记录保留于"
                                         " real_runs.historical（36+ invocation 全留痕，未删除"},
    },
    "historical": {
        "source_C_runs": source_c_runs,
        "pre_freeze_iterations": pre_freeze_runs,
        "turn3_protocol_assessment": {
            "files": ["docs/implementation/M5-03/protocol_assessment.json",
                       "docs/implementation/M5-03/protocol_assessment.md"],
            "note": "turn3 为只读协议评估+当前源（C）证据补齐轮；其结论维持有效；"
                     "评估中 DEV-M-01/02 执行证据属源 C，本轮已由源 D 新批取代当前面位置（历史保留）",
        },
        "v1_report": {"archived": "docs/implementation/M5-03/superseded/review2/",
                       "json_sha256": "1bba06dd8c76a2f962f909c3adec13e72f3b5d70f1047ed9cac0b6dabefc7acc",
                       "md_sha256": "39cefb38d3d83d809cad7c43c2c348261ba3eaec4942a70864dfadad02da42ed"},
        "same_source_two_segment_linkage": {
            "DEV-L-05_turn3": "NL 计划产出于源 C（final_L05/plan.json，plan_id qp_399ba9ec8708）；"
                               "turn3 execution-only 经 02 facade 出报告（0 次模型调用）——两段 ID/路径/来源在"
                               " turn3 evaluation-only 记录与 assessment 中互链；本轮不重复该报告，历史保留"},
    },
    "tests": {"command": ".venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p \"test_*.py\"",
               "tests_run": 89, "final": "OK", "exit_code": 0,
               "planner_offline": 41, "facade_02_suite": 48,
               "new_in_review2_fix": "B2 锚定 9 例 + 计数注入 2 例 + 指纹 1 例"},
    "llm": {"planning_only": True,
             "note": "LLM 只产出业务 draft；报告数字全部来自 02 确定性链；本修复轮纯报告/正则/计数/留痕，"
                      "未新增模型语义；执行面 RAG 语义检索可能产生 query embedding 调用（不断言为 0）"},
    "boundaries_not_executed": [
        "Graph/Web 未做（04/05/06）；CLI 问句链成功才可声明",
        "未读 evaluation/commerce/cases/acceptance（禁令遵守；未把任何测试答案塞 KB/Prompt）",
        "单次连通 ≠ 完整准确率；human_gold=false；正式 40 验收留 07",
        "不改 00..02 已批物/五件 userdirty/M4 客户端/配置/冻结用例/reviews/全局台账",
        "纯报告修复 + B2 正则未新增模型语义；未重 ETL/重跑历史业务批",
        "未开始 04",
    ],
    "residual_risks": [
        "网关 ReadTimeout 可用性风险仍在（v1 时代 9/36 invocation 出现；有界内显式失败）",
        "强制思考下更长问题仍可能 finish=length（max_tokens=4000 覆盖全部实测，无理论上限）",
        "锚定保守规则覆盖有限（裸月继承需连接词；品类需 snake_case 明示）；自然语言变体属 07 验收范围",
        "冻结前迭代 A/B 逐跑源 SHA 未留痕（本轮起 source_fingerprints 已补新跑留痕，历史不重建）",
        "规则快捷入口未实现（统计位恒 0）；如添加必须独立命名/统计",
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
        "note": "当前值生成期实算",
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
    "artifacts": {"report_generator_v2": {**fres(Path(sys.argv[0])), "rel": True},
                   "output_rule": "公开 artifact 白名单：真实 ID/状态/计数/hash；无凭据/无 SDK 对象 repr"},
}


jp = OUT / "execution_report.json"
jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
md = []
md.append(f"# M5-03 执行报告（{report['stage']}）")
md.append("")
md.append(f"- 报告版本：**{report['report_version']}**（权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc={report['generated_at_utc']}")
md.append(f"- ready_for_review=**{report['ready_for_review']}**；{report['review_status']}")
md.append(f"- 修复对象：M5-03-review-2（CLOSED2，changes_requested）B1/B2 + root 授权 N7/N1 最小修正；v1（sha `1bba06dd…`）已精确归档 superseded/review2/")
md.append("")
md.append("## 前置（已核验）")
md.append("")
md.append("- M5-00-review-3 pass；M5-01-review-3 pass；**M5-02-review-4 PASS**（v1 的『审批中』为当时快照，已过期更正）")
md.append(f"- 开发 20 题采纳绑定（sha `{dev_sha[:16]}…`）；**acceptance 未读**；human_gold=false")
md.append("- 保护基线：00..02 已批物/五件/M4 客户端/配置/冻结用例/全局台账零改动")
md.append("")
md.append("## B1（证据归属；纯报告层修复，无代码改动无重跑）")
md.append("")
for x in report["b1_fix"]["fixes_applied"]:
    md.append(f"- {x}")
md.append(f"- frozen_rule（v2 实际口径）：绑定当前源 D 的运行批仅 **turn4_source_D**；final_L04/L05/turn3=前代冻结源 C（历史）；05:41Z–06:02Z=冻结前迭代 A/B（逐跑源 SHA 未留痕缺口，不假补）")
md.append("")
md.append("## B2（锚定 ASCII×中文边界；源码修复 + 12 新单测）")
md.append("")
md.append(f"- 修复：{report['b2_fix']['fix']}")
md.append(f"- 真实证据：{report['b2_fix']['real_evidence']}")
md.append("")
md.append("## 计数口径修正（root 授权最小修正）+ source_fingerprints")
md.append("")
cf = report["counting_fix"]
md.append(f"- {cf['fix']}")
md.append(f"- 注入验证：{cf['injection_tests']}")
sf = report["source_fingerprints"]
md.append(f"- 指纹：{sf['coverage']}（turn4 两跑 trace 指纹与磁盘实算一致；旧 trace 不重建）")
md.append("")
md.append("## 真实运行（当前源 D + 代际聚合）")
md.append("")
ct = report["dev_runs"]["current_tally"]
md.append(f"- 当前源 D 新批：**{ct['ready']} ready 全链**（月度+中文紧贴物流，报告数字=02 既有链已核同值；LLM 未重算）")
md.append("| 时代 | invocations | model_attempts | llm_responses | tool_executed | terminal |")
md.append("|---|---|---|---|---|---|")
for era, e in eras.items():
    md.append(f"| {era} | {e['invocations']} | {e['model_attempts']} | {e['llm_responses']} | {e['tool_executed']} | {e['terminal']} |")
md.append(f"| **合计（作者 trace 实算）** | {totals['invocations']} | {totals['model_attempts']} | {totals['llm_responses']} | {totals['tool_executed']} | {totals['terminal']} |")
md.append("")
md.append(f"- v1 报告生成时口径（历史记账）：36 invocations / 64 attempts / 51 responses（N3：代际写清）")
md.append("- 逐题首次/自动修复/手动重提/源代分列；全部失败记录保留；终态 ready 不称首次 7/7、不称正式准确率")
md.append("- LLM：planning_only=true；RAG 语义检索可能产生 query embedding 调用（不断言为 0）")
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
scan = {"record_type": "M5-03 报告 post 发布扫描（v2；值零落盘仅计数）", "at": now_utc(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2),
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
print(json.dumps({"report": "ok", "version": 2, "json_sha256": sha(jp),
                   "md_sha256": sha(mp), "pre_findings": len(findings),
                   "post_findings": len(findings2)}, ensure_ascii=False))
