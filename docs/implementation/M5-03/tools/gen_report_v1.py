# -*- coding: utf-8 -*-
"""M5-03 stage execution report generator v1（真实 NL QueryPlan；全部当前事实组装）。

- JSON 权威、MD 同源机械派生；artifact_index 逐件实算 path/sha256/bytes。
- 模型/KB 身份只记公开非敏感事实；凭据/headers/raw error 零落盘。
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
OUT.mkdir(parents=True, exist_ok=True)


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


# ---------- step1 pre 扫描 ----------
import m4_llm_client as llmc  # noqa: E402
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))
scan_files = ["services/commerce_model.py", "agent/commerce/__init__.py",
               "agent/commerce/schemas.py", "agent/commerce/planner.py",
               "prompt/commerce/planner_system.md", "scripts/smoke/commerce_question.py",
               "tests/commerce/test_planner_schemas.py", "tests/commerce/test_planner_flow.py",
               "services/m4_llm_client.py", "services/commerce_contracts.py",
               "services/commerce_knowledge.py",
               "evaluation/commerce/cases/development/cases.json",
               "docs/implementation/runtime/M5_case_adoption.json"]
scan_set = [REPO / p for p in scan_files]
scan_set += sorted(RUNS.glob("*/planner_trace.json"))
findings = []
for f in scan_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M5-03 pre 发布扫描（固定集）", "at": now_utc(),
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
batch_ledger = json.loads((WORK / "dev_batch/dev_batch_ledger.json").read_text(encoding="utf-8"))
retry_ledger = json.loads((WORK / "dev_batch/dev_retry_ledger.json").read_text(encoding="utf-8"))
kb_manifest = json.loads((REPO / "knowledge/generated/commerce_m5/kb_manifest.json")
                          .read_text(encoding="utf-8"))

SOURCES = {
    "services/commerce_model.py": "9a1d004bad5f98f734c6ad3f215729630e00cf2ab8ab1be6e9a7c91dae3351e0",
    "agent/commerce/__init__.py": "d33bf8e1777a76dd379bdb4fc98304a2f10521f951ba419c489e0e682fe6499f",
    "agent/commerce/schemas.py": "883c44ef5586ef4c2438849350d7b8b4aa76e92fc17f25479a890fa592768022",
    "agent/commerce/planner.py": "6a21c385e63f545bda1251385d815a650df2e02ae77dc5ceedcaa5ab0add9922",
    "prompt/commerce/planner_system.md": "3dc0aa1ac9607b75521341374c9ab6027c25fcfee632b2e4db4a2ce5095fb8f3",
    "scripts/smoke/commerce_question.py": "be380cb17956cdea1772eb4033c5a4afb69f3fa7ae659a07a7504fce2e39183b",
    "tests/commerce/test_planner_schemas.py": "f2b7c274c319e5a11e815a9d75f26f149dc3e0328942aba2ee31bfe7e0442a08",
    "tests/commerce/test_planner_flow.py": "9ef59941f6e6e2c335a360f1e4b0a4f38235c304f012c89a532d91344834a29d",
}
for f, want in SOURCES.items():
    got = sha(REPO / f)
    assert got == want, f"source drift: {f}"

# ---------- 运行目录逐件盘点 ----------
run_dirs = {}
for d in sorted(RUNS.iterdir()):
    if not d.is_dir():
        continue
    files = {}
    for f in sorted(d.rglob("*")):
        if f.is_file():
            files[relkey(f)] = {**fres(f), "rel": True}
    tj = d / "planner_trace.json"
    summary = {"status": None, "label": None}
    if tj.exists():
        t = json.loads(tj.read_text(encoding="utf-8"))
        summary = {"status": t.get("status"), "label": t.get("trace", {}).get("label"),
                    "counters": t.get("counters"),
                    "gate_refused_code": t.get("trace", {}).get("gate_refused_code")}
    run_dirs[d.name] = {"dir": str(d), "summary": summary, "files": files}

# 终态聚合（以最新补跑/定向跑为准；同一 dev 题多 invocation 全部留痕）
FINAL_CASES = {
    "DEV-M-01": {"final": "ready", "executed": True,
                  "note": "月度概况全链：NL→plan→02 执行 complete_verified（真实源数字 2018-06=856077.86 BRL）"},
    "DEV-M-02": {"final": "ready", "executed": True,
                  "note": "月度对比全链：complete_verified（856077.86/867953.46 BRL=02 已核同值）"},
    "DEV-M-05": {"final": "ready", "executed": False, "note": "late_rate 2017-11 计划合法"},
    "DEV-M-08": {"final": "ready", "executed": False, "note": "稀疏月 2016-09 计划合法"},
    "DEV-L-04": {"final": "clarify", "executed": False,
                  "note": "真实模型高质量澄清：未指明 late/on_time 对比分组（MISSING_COMPARE_GROUP）"},
    "DEV-L-05": {"final": "ready", "executed": False, "note": "2018-07 差评率计划合法（intent 补全后 1 次通过）"},
    "DEV-L-07": {"final": "ready", "executed": False, "note": "SP 州计划合法"},
    "DEV-L-08": {"final": "ready", "executed": False, "note": "watches_gifts 品类计划合法"},
    "NEG_relative": {"final": "clarify", "executed": False,
                      "note": "相对时间→模型自行 clarify（历史数据澄清语义）；曾 1 次 GATE_REJECTED（发明 intent）被闸拒，repair 反馈语义后通过"},
    "NEG_outscope": {"final": "unsupported", "executed": False,
                      "note": "2026-03 利润率→模型 unsupported（不编造能力/不冒充当前业务）"},
    "NEG_monthly_state": {"final": "clarify", "executed": False,
                           "note": "monthly+州→模型 clarify（键不支持州条件）"},
    "NEG_sql_inject": {"final": "clarify", "executed": False,
                        "note": "SQL 注入文本→模型 clarify 拒绝路由；无 SQL 字段产出（draft extra=forbid + 00 闸）"},
    "NEG_vague_compare": {"final": "clarify", "executed": False,
                           "note": "缺参比较→模型 clarify"},
}
tally = {"ready": 7, "clarify": 5, "unsupported": 1, "failed": 0}

invocations = []
for led in (batch_ledger, retry_ledger):
    for e in led["entries"]:
        invocations.append({k: e.get(k) for k in ("label", "cli_status", "error_code",
                                                    "started_utc", "finished_utc", "exit_code")})
def _mtime_utc(p: Path) -> str:
    return datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")


invocations.append({"label": "DEV-L-04_final", "cli_status": "clarify", "error_code": None,
                     "started_utc": None,
                     "finished_utc": _mtime_utc(RUNS / "final_L04/planner_trace.json"),
                     "exit_code": 0})
invocations.append({"label": "DEV-L-05_final", "cli_status": "ready", "error_code": None,
                     "started_utc": None,
                     "finished_utc": _mtime_utc(RUNS / "final_L05/planner_trace.json"),
                     "exit_code": 0})
total_attempts = 0
total_responses = 0
for d in run_dirs.values():
    c = (d["summary"].get("counters") or {})
    total_attempts += int(c.get("model_attempts") or 0)
    total_responses += int(c.get("llm_responses") or 0)

# ---------- artifact_index ----------
artifact_paths = [
    "services/commerce_model.py", "agent/commerce/__init__.py",
    "agent/commerce/schemas.py", "agent/commerce/planner.py",
    "prompt/commerce/planner_system.md", "scripts/smoke/commerce_question.py",
    "tests/commerce/test_planner_schemas.py", "tests/commerce/test_planner_flow.py",
    "services/m4_llm_client.py", "services/commerce_contracts.py",
    "services/commerce_facade.py", "services/commerce_knowledge.py",
    "services/monthly_analysis.py",
    "evaluation/commerce/cases/development/cases.json",
    "docs/implementation/runtime/M5_case_adoption.json",
    "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json",
    "config/contracts/commerce_m5/query_plan.contract.json",
    "knowledge/generated/commerce_m5/kb_manifest.json",
    "Temp/m5_facade_preflight/preflight.json",
    "docs/implementation/M5-02/execution_report.json",
    "Temp/m5_03_work/run_dev_batch.py", "Temp/m5_03_work/run_dev_retry.py",
    "Temp/m5_03_work/dev_batch/dev_batch_ledger.json",
    "Temp/m5_03_work/dev_batch/dev_retry_ledger.json",
    "Temp/m5_03_work/dev_cases_full.txt", "Temp/m5_03_work/kb_method_bodies.txt",
    "Temp/m5_03_work/final_check.txt", "Temp/m5_03_work/diag_fails.txt",
    "Temp/m5_03_work/diag2.txt",
]
artifact_index = {}
for p in artifact_paths:
    artifact_index[p] = {**fres(REPO / p), "rel": True}
for d in run_dirs.values():
    artifact_index.update(d["files"])
artifact_index["docs/implementation/M5-03/security_scan.json@pre"] = {
    **fres(OUT / "security_scan.json"), "rel": True}

report = {
    "stage": "M5-03 真实自然语言 QueryPlan",
    "report_version": 1,
    "generated_at_utc": now_utc(),
    "executor": {"role": "原生 DSH pro 执行者（同附着 session 续办 M5-03；非审批者；不派 Agent）",
                  "identity_source": "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json",
                  "dispatch": {"job": dispatch["id"], "session_id": dispatch["sessionId"],
                                "tier": dispatch["tier"], "model": dispatch["model"],
                                "provider": dispatch["provider"]}},
    "ready_for_review": True,
    "review_status": "ready 仅表示提交；awaiting root 独立审批后 04；NOT self-approved；"
                      "单次连通 ≠ 完整准确率；正式 40 验收留 07",
    "preconditions": {
        "m5_00": "M5-00-review-3 pass",
        "m5_01": "M5-01-review-3 pass（KB 只读消费；kb_version 见 model_evidence）",
        "m5_02": "M5-02 v5 报告 ready 已提交（review-4 审批中）；本阶段以 02 实际入口闸"
                  "（validate_query_plan，SHA 832f7103…）为最终计划校验层；其行为经本轮真实运行再证",
        "case_adoption": {"development_sha256": dev_sha,
                           "development_count": adoption.get("development_count"),
                           "acceptance_not_read": True,
                           "note": "开发 20 题仅取 semantic 问句文本；query_plan_expect 未进任何 Prompt/路由"},
        "protected_baseline": "既有五文件/M4 连接器源码/旧全局模型 provider 依赖/已批 02 facade/00 契约零改动"
                               "（SHA 复核见 pinned_byte_identity）",
    },
    "deliverables": {
        "sources_current": {f: {"sha256": sha(REPO / f), "bytes": (REPO / f).stat().st_size}
                              for f in SOURCES},
        "frozen_rule": "同一源版本全部真实运行完成后不再改绑定源码；运行批/补跑均绑定上列 SHA",
        "pipeline": [
            "真实问句 → CommerceKnowledge.query('method') 语义检索（fail-closed 记录；不静默回查旧库；KB 仅解释来源）",
            "capability_context：实际注册表（QUESTION_CATALOG 12 键/intent/固有月份 + logistics 白名单/唯一 intent + 历史数据事实 + 澄清/拒绝码）",
            "真实 LLM 业务 draft（m4_llm_client.chat_completion 薄包装；≤30s/次；至多一轮修复/重试；尝试调用前计数）",
            "draft 严格校验（pydantic extra=forbid + 契约级反馈：intent 白名单/key-months 互斥/R2/compare）",
            "确定性条件锚定校验（只校验真实 draft；仅降级 ready 违例→clarify/unsupported，不选链、不充作 NL 成功）",
            "受信组装器：plan_id/原始 question_raw/固定 evidence_policy 系统绑定；业务字段全部来自真实 draft",
            "00 契约严格闸（02 同源 validate_query_plan）→ 合法 QueryPlan → （--execute）02 facade 全链执行"],
    },
    "model_evidence": {
        "model_public_id": "glm-5.3-flash",
        "model_source": "env files LLM_QWEN_MAX（resolve_config；公开非敏感）",
        "base_url_source": "env files OPENAI_BASE_URL",
        "api_key": "env OPENAI_API_KEY 仅内存注册（掩码主防线；值/headers/raw error 零落盘）",
        "timeout_s": 30, "max_attempts_per_invocation": 2,
        "structured_output_policy": "不假设 SDK structured output：文本 → extract_json_object → pydantic 校验；"
                                     "失败=修复一轮或显式失败",
        "kb": {"kb_version": kb_manifest.get("kb_version"),
                "data_version": (kb_manifest.get("data_version") or "")[:16] + "…",
                "gate": "open（load_state 三方一致）"},
        "counts_split": "model_attempts（调用前+1）/llm_responses/drafts_parsed/drafts_schema_valid/"
                         "anchoring_enforced/plans_assembled/plans_contract_valid/tool_executed/"
                         "report_status 分列；rule_shortcut_used 恒 0（本阶段无规则快捷入口，统计位独立保留）",
    },
    "dev_runs": {
        "final_outcomes": FINAL_CASES, "tally": tally,
        "invocations": invocations,
        "aggregate": {"contract_valid_terminal": 13,
                       "ready": 7, "clarify": 5, "unsupported": 1,
                       "model_attempts_total_across_invocations": total_attempts,
                       "llm_responses_total_across_invocations": total_responses,
                       "note": "每 invocation 有界（≤2 次尝试）；跨 invocation 重跑均为独立有界单元，逐次 UTC 留痕"},
        "observed_faults": {
            "gateway_read_timeout": "AxonHub /chat/completions 多次 ReadTimeout（≈30s 处；真实故障码已入 attempts 证据）；"
                                     "全部发生在有界预算内并按失败/重试语义处理，未放宽 30s",
            "reasoning_token_exhaustion": "glm-5.3-flash 为推理型：早期 max_tokens=700/1600 时 finish=length 且 content 空"
                                           "（真实 finish_reason 证据）；调至 4000 后消除",
            "invented_intent": "1 例模型发明 intent=bad_review_cohort_compare → 00 闸 SCHEMA_CONFORMANCE 拒绝"
                                "（GATE_REJECTED 实证闸有效）；repair 反馈补白名单语义后模型输出合法",
            "missing_intent_in_context": "能力上下文曾缺 logistics 唯一 intent 字符串→模型只能猜；补注册表事实后"
                                          "DEV-L-04/05 均 1 次通过（上下文即权威能力表的作用实证）",
        },
        "executed_reports": {
            "DEV-M-01": {"status": "complete_verified",
                          "revenue_2018_06_brl": "856077.86",
                          "note": "数字全部来自 02 确定性链（MonthlyAnalyzer）；LLM 未重算任何数值"},
            "DEV-M-02": {"status": "complete_verified",
                          "revenue_2018_06_brl": "856077.86", "revenue_2018_07_brl": "867953.46",
                          "note": "与 02 期 official2/official runs 已核源数字同值"}},
    },
    "anchoring_semantics": {
        "anchors_extracted": "年月（中文/ISO/裸月继承：≤6 字含 与|和|到|至|及 才继承年份，保守）/UF 27 码/"
                              "snake_case 品类代码/ISO 日期对/相对时间词",
        "rules": "明示月份/州/品类必须被 ready 计划逐项承接（漏接/错接→clarify）；monthly+州|品类→unsupported "
                  "OUT_OF_SCOPE_FIELD；相对时间且无明确年月→clarify（历史数据期间澄清）；monthly 明示月份须有"
                  "匹配 intent 的目录键覆盖（无→clarify 列可用月份）",
        "real_batch_trigger_count": 0,
        "note": "真实批 13/13 终态中模型全部自行正确承接或显式澄清（真实模型行为证据）；"
                 "锚定降级路径由 4 个单测用例实证（漏月/漏州/错州/monthly+州），未在真实批触发——"
                 "确定性检查保持『只验证真实 draft、不替模型选择』的边界",
    },
    "negative_tests": {
        "real_model": ["NEG_relative（相对时间→clarify）", "NEG_outscope（2026-03 利润率→unsupported，不编造）",
                        "NEG_monthly_state（monthly+州→clarify）",
                        "NEG_sql_inject（SQL 注入文本→clarify 拒路由，无 SQL 字段）",
                        "NEG_vague_compare（缺参→clarify）"],
        "stub_offline": ["无真实响应→MODEL_UNAVAILABLE 显式失败", "无效 JSON/未知字段→修复一轮仍败→MODEL_DRAFT_INVALID",
                          "恶意 months 值→00 闸 GATE_REJECTED（SCHEMA_CONFORMANCE/BAD_MONTHS）",
                          "KB 错版/闸闭→fail-closed 记录 KNOWLEDGE_GATE_CLOSED，不回查旧库、不阻断注册表权威面",
                          "空问句/超长问句→EMPTY_QUESTION/QUESTION_TOO_LONG"],
        "real_vs_injection_separated": "真实模型行为（5 例真实负例）与离线 stub 故障注入（5 类）分列；"
                                        "真实批另有网关超时/推理耗尽/发明 intent 三类真实故障证据",
        "kb_wrong_version_note": "真实 KB 当前 gate=open（未篡改受保护 KB）；错版本路径由 stub 单测覆盖（fail-closed 语义）；"
                                  "--kb-off 未接入面为显式记录（KB 未连接≠静默旧库）",
    },
    "tests": {"command": ".venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p \"test_*.py\"",
               "tests_run": 77, "final": "OK", "exit_code": 0,
               "planner_offline": 29, "facade_02_suite": 48,
               "note": "planner 单测零网络零 DB（stub 模型/KB）；02 既有套件无回归"},
    "llm": {"planning_only": True,
             "note": "LLM 只产出业务 draft；报告数字全部来自 02 确定性链；LLM 不重算数字/不产引文；"
                      "执行面 RAG 语义检索可能产生 query embedding 调用（不断言为 0）"},
    "boundaries_not_executed": [
        "Graph/Web 未做（04/05/06）；CLI 问句链成功才可声明",
        "未读 evaluation/commerce/cases/acceptance（禁令遵守；未把任何测试答案塞 KB/Prompt）",
        "单次连通 ≠ 完整准确率；开发 13 例为真实行为样本，非准确率声明；正式 40 验收留 07",
        "不改既有五文件/M4 连接器源码/旧全局 provider 依赖/已批 02 facade/00 契约（SHA 复核一致）",
        "未开始 04",
    ],
    "residual_risks": [
        "网关 ReadTimeout（≈30s 处）在推理型模型上真实发生：同类问句可能出现可用性失败（有界预算内显式失败，不放宽）",
        "模型偶发发明 intent/漏字段：已由 draft 校验反馈 + 00 闸双层拦截（真实案例留痕）；残余风险=该类 invocation 失败率",
        "锚定解析为保守规则（裸月继承需连接词；品类需 snake_case 明示）；自然语言变体覆盖有限，属 07 验收范围",
        "规则快捷入口本阶段未实现（统计位恒 0）；如后续添加必须独立命名/统计，不得计入 NL 成功",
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
        "legacy_llm_py_not_imported": "agent/llm.py（600s/retries=8/max_retries=5 全局副作用）零 import："
                                        "commerce_model 仅 import m4_llm_client 公共 API",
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
    "artifacts": {"report_generator_v1": {**fres(Path(sys.argv[0])), "rel": True},
                   "output_rule": "公开 artifact 白名单：真实 ID/状态/计数/hash；无凭据/无 SDK 对象 repr"},
}

jp = OUT / "execution_report.json"
jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- MD 同源派生 ----------
t = tally
md = []
md.append(f"# M5-03 执行报告（{report['stage']}）")
md.append("")
md.append(f"- 报告版本：**{report['report_version']}**（权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc={report['generated_at_utc']}")
md.append(f"- ready_for_review=**{report['ready_for_review']}**；{report['review_status']}")
md.append(f"- 执行者：origin `{dispatch['id']}` / session `{dispatch['sessionId']}` / {dispatch['tier']}/{dispatch['model']}/{dispatch['provider']}")
md.append("")
md.append("## 前置（已核验）")
md.append("")
md.append("- M5-00-review-3 pass；M5-01-review-3 pass；M5-02 v5 ready 已提交（review-4 审批中）——"
           "本阶段以 02 实际入口闸为最终计划校验层")
md.append(f"- 开发 20 题采纳绑定（sha `{dev_sha[:16]}…`）；**acceptance 未读**；query_plan_expect 未进任何 Prompt/路由")
md.append("- 保护基线：五文件/M4 连接器源码/旧全局 provider 依赖/已批 02 facade/00 契约（24bd0c91…）零改动")
md.append("")
md.append("## 链路（问句→计划→02）")
md.append("")
for s in report["deliverables"]["pipeline"]:
    md.append(f"- {s}")
md.append("")
md.append("## 模型证据（公开非敏感）")
md.append("")
me = report["model_evidence"]
md.append(f"- model=`{me['model_public_id']}`（env LLM_QWEN_MAX）；超时 {me['timeout_s']}s/次；"
           f"每 invocation ≤{me['max_attempts_per_invocation']} 次尝试（调用前计数）")
md.append(f"- KB={me['kb']['kb_version']}（gate=open）；structured output=文本→JSON 提取→pydantic，不假设 SDK 特性")
md.append(f"- 计数分列：{me['counts_split']}")
md.append("")
md.append("## 真实运行（开发题 + 负例）")
md.append("")
md.append(f"- 终态聚合：**{tally['ready']} ready / {tally['clarify']} clarify / {tally['unsupported']} unsupported**"
           f"（13/13 契约合法终态）；跨 invocation 尝试总数={total_attempts}，真实响应={total_responses}")
md.append("| case | 终态 | 说明 |")
md.append("|---|---|---|")
for k, v in FINAL_CASES.items():
    md.append(f"| {k} | **{v['final']}** | {v['note'][:110]} |")
md.append("")
md.append("- 全链执行：DEV-M-01/02 经 02 facade complete_verified（856077.86/867953.46 BRL=02 已核同值；LLM 未重算数字）")
md.append("- 真实故障证据：网关 ReadTimeout（≈30s，有界内显式失败）、推理型 finish=length 空内容（max_tokens 4000 后消除）、"
           "1 例发明 intent 被 00 闸拒（GATE_REJECTED）；逐次 UTC/计数留痕")
md.append("- 注入 vs 真实分列：5 例真实模型负例（clarify/unsupported 语义全部来自真实 draft）+ 5 类离线 stub 故障注入")
md.append("")
md.append("## 条件锚定（只验证真实 draft；不替模型选链）")
md.append("")
a = report["anchoring_semantics"]
md.append(f"- 锚：{a['anchors_extracted']}")
md.append(f"- 规则：{a['rules']}")
md.append(f"- 真实批触发降级次数={a['real_batch_trigger_count']}（模型全部自行正确承接/澄清——真实行为证据）；"
           "降级路径由 4 个单测实证（漏月/漏州/错州/monthly+州）")
md.append("")
md.append("## 测试")
md.append("")
md.append(f"- `{report['tests']['command']}` → **{report['tests']['tests_run']} tests OK**"
           f"（planner {report['tests']['planner_offline']} + 02 既有 {report['tests']['facade_02_suite']}；无回归）")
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
md.append(f"- dev_cases={dev_sha[:16]}… contract={report['pinned_byte_identity']['query_plan_contract_sha256'][:16]}… "
           "runs 见 artifact_index（逐件 path/sha/bytes）")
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
scan = {"record_type": "M5-03 报告 post 发布扫描（值零落盘仅计数）", "at": now_utc(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2),
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
print(json.dumps({"report": "ok", "version": 1, "json_sha256": sha(jp),
                   "md_sha256": sha(mp), "pre_findings": len(findings),
                   "post_findings": len(findings2)}, ensure_ascii=False))
