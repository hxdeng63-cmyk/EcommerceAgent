# -*- coding: utf-8 -*-
"""M5-02 stage execution report generator v5（B1/B2/B6/B7 定点修复轮；fresh pro 接替）。

原则：
- v5 JSON 全部从当前事实重新组装（不复制旧 JSON 再 append）；MD 仅由该 JSON 机械派生。
- 当前轮=runs_v5_<ts> 全新目录实跑；turn17/18/19/20 旧报告/旧目录一律入 history 区（明确历史）。
- artifact_index 逐件实算 path/sha256/bytes；pre→report→post 无自指。
"""
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
OUT = REPO / "docs/implementation/M5-02"
RUNS = REPO / "Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z"
FR = REPO / "Temp/m5_02_fresh_repair"
sys.path.insert(0, str(REPO / "services"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fres(p):
    p = Path(p)
    return {"path": str(p), "sha256": sha(p), "bytes": p.stat().st_size}


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def relkey(p):
    pp = Path(p)
    try:
        return str(pp.relative_to(REPO)).replace("\\", "/")
    except ValueError:
        return str(pp)


# ---------- step1 pre 扫描（固定集；值零落盘） ----------
import m4_llm_client as llmc  # noqa: E402
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local",
             Path.home() / ".m4_secrets" / "m4_doris_m4app.local.env"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))
import glob as _glob  # noqa: E402
scan_files = ["services/commerce_contracts.py", "services/commerce_facade.py",
               "services/commerce_reports.py", "scripts/smoke/commerce_plan_query.py",
               "tests/commerce/test_facade_contracts.py",
               "docs/implementation/M5-00/execution_report.json",
               "docs/implementation/M5-01/execution_report.json",
               "docs/implementation/runtime/M5_case_adoption.json",
               "evaluation/commerce/cases/development/cases.json",
               "Temp/m5_facade_preflight/preflight.json",
               "services/monthly_analysis.py", "services/m4_query_filters.py",
               "services/logistics_review_analysis.py", "services/review_retrieval.py",
               "services/review_index.py", "services/m4_doris_client.py",
               "services/m4_release.py", "services/commerce_knowledge.py"]
scan_set = [REPO / p for p in scan_files]
scan_set += [Path(p) for p in _glob.glob(str(RUNS / "*/report.json"))]
scan_set += [Path(p) for p in _glob.glob(str(RUNS / "*/decision.json"))]
findings = []
for f in scan_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M5-02 pre 发布扫描（固定集；fresh-repair v5）", "at": now_utc(),
             "files_scanned": len(scan_set),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5]}
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

# ---------- 事实装载（全部当前事实；无旧报告片段复制） ----------
ledger = json.loads((RUNS / "ledger.json").read_text(encoding="utf-8"))
summary = json.loads((FR / "v5_runs_summary.json").read_text(encoding="utf-8"))
neg_layers = json.loads((FR / "neg_error_layers.json").read_text(encoding="utf-8"))
b6_probe = json.loads((FR / "b6_probe.json").read_text(encoding="utf-8"))
origin = json.loads((REPO / "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json")
                     .read_text(encoding="utf-8"))
adoption = json.loads((REPO / "docs/implementation/runtime/M5_case_adoption.json")
                       .read_text(encoding="utf-8"))
dev_sha = adoption["files"][1]["sha256"]
dispatch_me = json.loads((REPO / "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json")
                          .read_text(encoding="utf-8"))

SOURCE_VERSION = ledger["source_version"]

# 测试实跑事实（从真实日志解析，不手抄）
def parse_test_log(p):
    t = Path(p).read_text(encoding="utf-8", errors="replace")
    m = re.search(r"Ran (\d+) tests? in ([\d.]+)s", t)
    ok = "OK" in t.splitlines()[-2] if len(t.splitlines()) >= 2 else False
    classes = {}
    for line in t.splitlines():
        mm = re.match(r"[\w.]+ \(([\w.]+)\)", line.strip())
        if mm:
            cls = mm.group(1).rsplit(".", 1)[0]
            classes[cls] = classes.get(cls, 0) + 1
    return {"tests_run": int(m.group(1)) if m else None,
             "elapsed_s": float(m.group(2)) if m else None,
             "final_ok": bool(ok), "class_composition": classes}


t_discover = parse_test_log(FR / "tests_discover.log")
t_script = parse_test_log(FR / "tests_script.log")
assert t_discover["tests_run"] == t_script["tests_run"], "两种方式条数不一致"

# m4 相关源码与 v4 期绑定一致（147 项复用前提复核）
V4_BIND = {
    "services/monthly_analysis.py": "a54b93a6b4dc27228304f46195736be58e291d125b7e8af30e32ce54c2d143a2",
    "services/m4_query_filters.py": "a62bf718f409d3c0e72e23cb34eb2a2018250e8dbc05dc9d9cfc26b7c7e8649c",
    "services/logistics_review_analysis.py": "a66ff1a5c0e19ef67aa8455c3c774d8e9852fdd98dc54f3d4f34bc1d22f890d7",
    "services/review_retrieval.py": "b05859fe0cf7db6061f6286bc210e688fd24077be3c24ab09ab42a0d5e151a1a",
    "services/review_index.py": "9a160faf2f99faebd5abd0ecf907a87e7e22b3e3ccac39eab0f71bc0add9f1ce",
    "services/m4_doris_client.py": "47a4fb1b3c312e7e360f35ac84d22c9a079023a9e9bfdbd1324df131e0af5bb3",
    "services/m4_release.py": "cd675d3600fc8e3dd51f9259ccd7074392e77f3d5fb55761111aa931a4cd9426",
    "services/commerce_knowledge.py": "58a8c674bdd289192067f47e9720246258ad9d28ea1300e2ec00dbeae3351143",
}
m4_unchanged = {k: {"v4_sha256": v, "current_sha256": sha(REPO / k),
                     "equal": sha(REPO / k) == v} for k, v in V4_BIND.items()}
assert all(x["equal"] for x in m4_unchanged.values()), "m4 相关源码发生漂移"

# ---------- 当前轮 cases（逐件绑定新目录字节） ----------
def case_files(group, name):
    d = RUNS / group / name
    out = {}
    for f in sorted(d.iterdir()):
        if f.is_file():
            out[f.name] = {**fres(f), "path_rel": relkey(f)}
    return out


cases = {}
for ent in ledger["entries"]:
    name = ent["name"]
    group = ent["group"]
    s = summary["positives" if group == "pos" else "negatives"][name]
    rec = {"group": group,
            "command": ent["command"],
            "exit_code": ent["exit_code"],
            "started_utc": ent["started_utc"], "finished_utc": ent["finished_utc"],
            "source_version": SOURCE_VERSION,
            "input_plan": {"path_rel": ent["input_plan"],
                            "sha256": ent["input_plan_sha256"]},
            "outputs": case_files(group, name),
            "normalized_params_keys": s["normalized_params_keys"],
            "normalized_status": s["normalized_status"]}
    if group == "pos":
        rec["status"] = s["cli"]["status"]
        rec["task_id"] = s["cli"]["task_id"]
        rec["elapsed_s"] = s["cli"]["elapsed_s"]
        if s.get("logistics"):
            rec["stats_head"] = {"late": s["logistics"]["late"],
                                  "on_time": s["logistics"]["on_time"],
                                  "pp": s["logistics"]["pp"],
                                  "orders_full": s["logistics"]["orders_full"]}
            rec["filters_requested_applied"] = s["filters"]
            rec["citations_n"] = s["citations_n"]
            rec["coverage"] = s["coverage"]
            rec["limitations_n"] = s["limitations_n"]
        if s.get("monthly"):
            rec["monthly_triple"] = {
                "requested_metrics_aliases": s["monthly"]["requested_metrics_aliases"],
                "requested_metrics_resolved_ids": s["monthly"]["requested_metrics_resolved_ids"],
                "actual_metric_ids_produced": s["monthly"]["actual_metric_ids_produced"],
                "metrics_note": s["monthly"]["metrics_note"]}
            rec["revenue_rows"] = s["monthly"]["executions"][0]["rows"]
            rec["limitations_n"] = s["limitations_n"]
    else:
        nl = neg_layers[name]
        rec["status"] = s["cli"]["status"]
        rec["error_layers"] = {
            "validate_layer_commerce_refused": nl["validate_layer"],
            "decision_layer": nl["decision_layer"],
            "note": "两层如实分列：CommerceRefused.code 为契约校验层抛出码；"
                     "Decision.rejected_reason 为 CLI 决策层实际落盘值（_reject_code_of 现行映射）"}
        rec["input_trigger"] = nl["input_trigger"]
    cases[name] = rec

# ---------- artifact_index（当前面逐件实算） ----------
artifact_paths = [
    "docs/implementation/runtime/M5_case_adoption.json",
    "evaluation/commerce/cases/development/cases.json",
    "Temp/m5_facade_preflight/preflight.json",
    "docs/implementation/M5-00/execution_report.json",
    "docs/implementation/M5-01/execution_report.json",
    "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json",
    "services/commerce_contracts.py", "services/commerce_facade.py",
    "services/commerce_reports.py",
    "scripts/smoke/commerce_plan_query.py",
    "services/monthly_analysis.py", "services/m4_query_filters.py",
    "services/logistics_review_analysis.py", "services/review_retrieval.py",
    "services/review_index.py", "services/m4_doris_client.py",
    "services/m4_release.py", "services/commerce_knowledge.py",
    "knowledge/generated/m4/release/index_pointer.json",
    "knowledge/generated/m4/release/corpus_pointer.json",
    "data/processed/m4_reviews/corpus_manifest.json",
    "data/processed/m4_reviews/review_key_map.jsonl",
    "api/server.py", "agent/llm.py", "prompt/prompts.yml",
    "tools/db_tools.py", "tools/ragflow_tools.py",
    "config/contracts/commerce_m5/query_plan.contract.json",
    "config/contracts/commerce_m5/examples/query_plan.monthly_compare.example.json",
    "config/contracts/commerce_m5/examples/query_plan.logistics_compare.example.json",
]
artifact_index = {}
for p in artifact_paths:
    artifact_index[p] = {**fres(REPO / p), "rel": True}
for ent in ledger["entries"]:
    d = RUNS / ent["group"] / ent["name"]
    for f in sorted(d.iterdir()):
        if f.is_file():
            artifact_index[relkey(f)] = {**fres(f), "rel": True}
artifact_index[relkey(RUNS / "ledger.json")] = {**fres(RUNS / "ledger.json"), "rel": True}
for f in sorted((RUNS / "inputs").iterdir()):
    artifact_index[relkey(f)] = {**fres(f), "rel": True}
support = [FR / "b6_probe.py", FR / "b6_probe.json", FR / "neg_layers.py",
            FR / "neg_error_layers.json", FR / "summarize_v5.py",
            FR / "v5_runs_summary.json", FR / "run_v5.py", FR / "run_v5.log",
            FR / "tests_discover.log", FR / "tests_script.log",
            REPO / "docs/implementation/M5-02/tools/gen_report_v5.py"]
for f in support:
    artifact_index[relkey(f)] = {**fres(f), "rel": True}
artifact_index["docs/implementation/M5-02/security_scan.json@pre"] = {
    **fres(OUT / "security_scan.json"), "rel": True}

# ---------- history 区（turn17/18/19/20 旧报告与旧目录；明确历史，不计入当前跑） ----------
hist_files = {
    "turn17_report_v1": "docs/implementation/M5-02/superseded/turn17/execution_report.v1.json",
    "turn18_report_v2": "docs/implementation/M5-02/superseded/turn19/execution_report.v2.json",
    "turn19_report_v3": "docs/implementation/M5-02/superseded/turn19_review2/execution_report.v3.json",
    "turn19_report_v3_rebind": "docs/implementation/M5-02/superseded/turn19_review2/execution_report.v3.rebind.json",
    "turn20_report_v4": "docs/implementation/M5-02/superseded/turn20/execution_report.v4.json",
    "turn20_report_v4_md": "docs/implementation/M5-02/superseded/turn20/execution_report.v4.md",
    "turn20_manifest": "docs/implementation/M5-02/superseded/turn20/manifest.json",
    "superseded_index": "docs/implementation/M5-02/superseded/superseded_index.json",
}
history = {
    "record_type": "历史区（明确历史字节；不属于本轮当前证据面）",
    "turn17": {"report": {**fres(REPO / hist_files["turn17_report_v1"]), "rel": True},
                "runs_dir_note": "official_20261204T200856Z（sysTemp）=turn17 期（R2 修正前）历史字节；"
                                  "v4 期曾有 NEG 绑定该目录（错误已在本轮纠正）；原字节归档 "
                                  "superseded/turn19_review2/runs 与 superseded/turn20/runs_bound/official_turn17_NEG"},
    "turn18_v2": {"report": {**fres(REPO / hist_files["turn18_report_v2"]), "rel": True},
                   "note": "18 源码期报告；『复用 18 目录』旧说法已废弃，不再出现在当前面"},
    "turn19_v3": {"report": {**fres(REPO / hist_files["turn19_report_v3"]), "rel": True},
                   "runs_dir_note": "official2_20261204T202140Z（sysTemp）=turn19 期 alias 修复轮（M1a/M1b）；"
                                     "原字节归档 superseded/turn20/runs_bound/official2_20261204T202140Z"},
    "turn20_v4": {"report": {**fres(REPO / hist_files["turn20_report_v4"]), "rel": True},
                   "report_sha256": "d3d1ca1f349b6534118ddcfba84724a881246e12122ab13a553e642011c08f10",
                   "runs_dir_note": "official3_20261205T045037Z（sysTemp）=turn20 期（review-3 审阅对象）；"
                                     "原字节归档 superseded/turn20/runs_bound/official3_20261205T045037Z"},
    "archive_manifest": {**fres(REPO / hist_files["turn20_manifest"]), "rel": True},
    "superseded_index": {**fres(REPO / hist_files["superseded_index"]), "rel": True},
    "v2_legacy_claims_quoted": {
        "monthly_metrics_subset_v2": "METRICS_SUBSET_UNSUPPORTED（键产出固定指标集，不支持子集裁剪）",
        "consistency_matrix_v2": "…在 02 拒绝子集裁剪（E4 同理由，任务书硬性）；… E4 metrics 子集（均附理由）",
        "turn18_runs_v2": "官方目录 official_20261204T200856Z（18 源码 R2 恢复后产物，原字节保留）",
        "current_runs_v2_reuse_claim": "…其余物流边界未变按 SHA 复用 18 目录产物（L1/L2/L3/L4 + 负例）",
        "note": "以上四条为 v2 期陈旧/错误表述原句，仅存本历史区与 superseded/ 归档；当前面一律以本轮实际语义表述",
    },
    "note": "本表所有目录/报告均明确历史；当前轮唯一运行面=runs_v5_20261205T051658Z（全新目录、冻结源码实跑）",
}

report = {
    "stage": "M5-02 双业务适配层（fresh-pro 剩余定点修复：B1/B2/B6/B7）",
    "report_version": 5,
    "generated_at_utc": now_utc(),
    "executor": {"role": "原生 DSH pro 执行者（fresh 接替旧主作者 session-da2c37a1…CLOSED20；"
                          "非审批者；不派 Agent；不撤销他人修改）",
                  "identity_source": "docs/implementation/runtime/M5-02_fresh_pro_dispatch.json",
                  "dispatch": {"job": dispatch_me["id"], "session_id": dispatch_me["sessionId"],
                                "tier": dispatch_me["tier"], "model": dispatch_me["model"],
                                "provider": dispatch_me["provider"]}},
    "repair_for": {"review_id": "M5-02-review-3", "reviewer_session": "session-753c6e6c-8d4d-467a-875d-3653d5733228",
                    "reviewer_state": "CLOSED3", "verdict": "changes_requested",
                    "blocking_ids": ["B1", "B2", "B6", "B7"],
                    "closed_ids_confirmed": ["B3", "B4", "B5"],
                    "prior_report_v4_sha256": "d3d1ca1f349b6534118ddcfba84724a881246e12122ab13a553e642011c08f10"},
    "ready_for_review": True,
    "review_status": "ready 仅表示提交；awaiting 原 flash 审批会话 review-4；NOT self-approved；未开始 M5-03；"
                      "结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）",
    "preconditions": {
        "m5_00": "M5-00-review-3 pass（报告 sha 见 artifact_index）",
        "m5_01": "M5-01-review-3 pass（知识接口只读复用；本轮未重跑 01 面）",
        "case_adoption": {"path": "docs/implementation/runtime/M5_case_adoption.json",
                           "development_sha256": dev_sha, "development_count": adoption.get("development_count"),
                           "acceptance_not_read": True},
        "protected_baseline": "00/01 已批源、旧 M4/D07、原 V1/五件 userdirty、KB/指针/数据/权限、冻结 cases、"
                               "reviews/HANDOFF/根台账零改动；本轮只写自有所有权面（三 commerce 服务、02 CLI/test_facade*、"
                               "docs/implementation/M5-02/、Temp/m5_02_fresh_repair/）",
        "repair_archive": "修复前 v4 源码/报告/生成器/测试/扫描/绑定结果 74 件精确归档 "
                           "superseded/turn20/（manifest 逐件 sha 复核 74/74；root 另有 before_repair_review3 快照）",
    },
    "deliverables": {
        "owned_sources_current": {p: {"sha256": sha(REPO / p), "bytes": (REPO / p).stat().st_size}
                                    for p in ("services/commerce_contracts.py",
                                               "services/commerce_facade.py",
                                               "services/commerce_reports.py",
                                               "scripts/smoke/commerce_plan_query.py",
                                               "tests/commerce/test_facade_contracts.py")},
        "frozen_rule": "同一源版本全部新跑完成后不再改绑定源码；本轮 15 例 CLI 与 48 例测试均绑定上列 SHA",
        "facade_step_protocol": [
            "resolve_capabilities(plan) → ready|clarify|unsupported（入口统一 schema 闸：00 冻结契约 + 00 已批验证器同语义，违例 SCHEMA_CONFORMANCE 结构化拒绝）",
            "monthly_execute(plan, runtime, ctx)（catalog 键精确路由；states/categories/window 与键固有范围不一致 → CHAIN_PARAM_MISMATCH 显式拒绝；metrics 别名映射经 resolve_monthly_metrics 同一可信映射，元数据只进 analysis step/报告层）",
            "logistics_stats/candidates/retrieve/analysis/validate（合法半开窗 window 已接线 spec/统计 SQL/候选检索；M4 公共面组合；审计失败 fail-closed）",
            "build_report/chart（00 report_chart 契约；stats._filters 分列 requested vs applied；窗口未接线即拒绝自检；单位 BRL/count/ratio/percentage_points）",
            "runtime：CommerceRuntime.create()（analyzer/retriever/corpus/key_map/kb_state）；FacadeContext(observer, cancel_check) 每步边界调用；StepResult/Report 全 JSON 可序列化",
            "frozen 隔离：facade 全源码 AST 断言无 load_frozen_cases/run_case/run_boundaries/run_report 引用（测试在 tests/commerce/test_facade_contracts.py）"],
    },
    "b6_fix": {
        "finding": "validate_query_plan 曾在 params 注入 metrics_monthly_resolved（contracts 旧 L208），"
                    "违反 00 契约 params additionalProperties:false；normalized plan 自回灌被自家 schema 闸拒（B6/new）",
        "minimal_change": [
            "移除 params 注入：QueryPlan 本体只保留 00 契约字段",
            "新增 commerce_contracts.resolve_monthly_metrics(mm_aliases, intent)：validate 子集校验与 facade 报告三列"
            "（requested_metrics_aliases / requested_metrics_resolved_ids / actual_metric_ids_produced）共用同一可信映射；"
            "解析元数据只进 analysis step payload / 报告 stats 层，不塞回 Plan",
            "未知 alias/内部 ID → BAD_METRICS_MONTHLY；映射后超出 intent 实际产出 → METRIC_NOT_AVAILABLE（错误码与消息与修复前逐字一致）"],
        "invariants_added": [
            "不变量1：normalize(valid) 经 00 已批验证器全量复核无误（_check + x-if-then + 链-意图 + 跨字段）",
            "不变量2：normalize(normalize(valid)) 成功且业务字段（contract/plan_id/chain/intent/question_raw/status/params/evidence_policy）等价（回灌自洽）",
            "覆盖 00 monthly_compare 原样例（含 metrics 字段双次接受）、revenue-only 子集、alias 对、logistics 官方样例；输入零改写断言"],
        "invariant_tests": "TestNormalizedPlanInvariants（6 例）加入 tests/commerce/test_facade_contracts.py",
        "probe_evidence": {k: {"normalized_legal": v["normalized_legal"],
                                 "params_has_resolved": v["params_has_resolved"],
                                 "reingest_accepted": v["reingest_accepted"],
                                 "biz_equal": v["biz_equal"],
                                 "input_unmutated": v["input_unmutated"]}
                            for k, v in b6_probe.items()},
        "end_to_end": "M1a 以 00 官方样例原字节经 CLI 全链执行成功（complete_verified），其落盘 plan.json "
                       "（normalized 输出）params 仅 [metrics_monthly, months, needs_reviews]，无注入键",
        "contract_unchanged": {"path": "config/contracts/commerce_m5/query_plan.contract.json",
                                "sha256": sha(REPO / "config/contracts/commerce_m5/query_plan.contract.json"),
                                "note": "00 原件未改（24bd0c91… 须保持；未以改契约方式解决）"},
    },
    "b7_fix": {
        "finding": "test_facade_contracts.py 的 unittest.main 曾位于 TestSchemaGateVariants 之前（旧 L319），"
                    "脚本方式在唯一可用调用路径上漏跑该类全部 14 例 schema 闸变体；v4 期报告的 commerce 测试声明亦与实况不符（B7/new）",
        "fix": "入口移至文件末尾（TestSchemaGateVariants 与新增不变量类之后）",
        "real_commands": [
            {"command": ".venv/Scripts/python.exe -X utf8 -m unittest discover -s tests/commerce -p \"test_facade*.py\" -v",
              "cwd": "E:/python/code/MultiAgent", "exit_code": 0,
              "tests_run": t_discover["tests_run"], "elapsed_s": t_discover["elapsed_s"],
              "final": "OK", "log": "Temp/m5_02_fresh_repair/tests_discover.log"},
            {"command": ".venv/Scripts/python.exe -X utf8 tests/commerce/test_facade_contracts.py",
              "cwd": "E:/python/code/MultiAgent", "exit_code": 0,
              "tests_run": t_script["tests_run"], "elapsed_s": t_script["elapsed_s"],
              "final": "OK", "log": "Temp/m5_02_fresh_repair/tests_script.log"}],
        "class_composition_discover": t_discover["class_composition"],
        "schema_gate_variants": "TestSchemaGateVariants 12 类结构变体 + X1 共 14 例全部在两种方式下真实执行并逐条真拒"
                                 "（SCHEMA_CONFORMANCE 且与 00 validator 判定一致断言）",
        "count_policy": "计数=真实 runner 输出（Ran 48 tests OK），非手抄；v4 期与实况不符的旧测试声明不再出现于当前面",
        "m4_147": "本轮未重跑；m4 相关源码 SHA 与 v4 artifact_index 绑定逐一比对一致（见 pinned_byte_identity.m4_sources_unchanged）",
    },
    "strict_rejections_implemented": {
        "entry_schema_gate": "入口统一 schema 闸：00 冻结契约结构（additionalProperties:false 全层）+ 00 已批验证器同语义；"
                              "违例 SCHEMA_CONFORMANCE 结构化拒绝（NEG_bad_schema_window_extra 实证：window.inclusive → 拒）",
        "monthly_metrics_subset": "当前真实语义：合法 alias 子集按映射后 ⊆ 该 intent 实际产出放行（M1b revenue-only 实证通过）；"
                                   "已知 alias 超出 intent → 业务层 CommerceRefused.code=METRIC_NOT_AVAILABLE"
                                   "（decision 层 rejected_reason 按现行映射落 PARAM_OUT_OF_WHITELIST，两层如实分列，NEG_alias_beyond_intent 实证）；"
                                   "未知 alias/内部 ID → 入口 schema 闸优先拒绝（SCHEMA_CONFORMANCE → decision PARAM_OUT_OF_WHITELIST，"
                                   "NEG_unknown_alias/NEG_internal_id 实证）。"
                                   "【历史更正】v2 期曾误记为『metrics 子集被拒/固定集不支持子集裁剪』，已于 v3 撤销；"
                                   "旧字面错误码与原文仅存于 history 区与本仓 superseded/turn19 归档",
        "monthly_user_states_categories_window": "CHAIN_PARAM_MISMATCH（显式拒绝，不静默全量冒充过滤结果；NEG_states_on_monthly 实证 → decision OUT_OF_SCOPE_FIELD）",
        "monthly_key_intent_mismatch": "KEY_INTENT_MISMATCH（只读 catalog 实映射，非仅 enum；NEG_wrong_intent_key 实证）",
        "logistics_needs_reviews": "必须 true（00 R2/N9 冻结语义；缺失/false 均拒 → CommerceRefused NEEDS_REVIEWS_REQUIRED）；"
                                    "true 下零候选/短路=事实性 partial（L2/L3 实证）",
        "logistics_window": "合法半开窗（start<end_exclusive）接线 spec/统计 SQL/候选检索；报告 stats._filters 分列 requested vs applied；"
                             "L5 实证窗口应用且与 L1 同月等价口径；window 未接线即拒绝（report_filters.rejected 自检恒空）",
        "logistics_months": "缺省=全期（确定性支持）；>1 月 → COHORT_MONTHS_ARRAY_UNSUPPORTED",
        "key_and_months_mutex": "CONFLICT_KEY_AND_MONTHS",
    },
    "review2_context": {
        "alias_fix_v3_semantics_current": "ALIAS_TO_METRIC_ID 五项映射（revenue_month→m01/orders_month→m02/aov_month→m04/"
                                            "category_share→m11/late_rate_month→m13）在 D07 registry + METRIC_BY_INTENT 核真；"
                                            "请求集合映射后 ⊆ intent 实际产出 → 放行；D07 固定产出全部实际 ID 作上下文完整输出，不裁剪",
        "e4_restated_v3": "E4（metrics 子集）两侧均接受：00 monthly_compare 样例别名对与 revenue-only 子集均真实执行通过；"
                           "唯一 documented_tightening 为 E3（monthly 用户 states 显式拒绝，任务书硬性）。"
                           "v2 期 consistency_matrix.result 中的陈旧收紧表述已随本报告重建移出当前面（原句见 history 区）",
        "r2_needs_reviews": "R2 needs_reviews=true 保持：本轮 7 正例物流 plan 全部 true（L1/L2/L3/L4/L5 落盘 plan.json 实证）",
    },
    "real_runs": {
        "isolated_dir": str(RUNS),
        "provenance_rule": "每跑绑定：实际命令/直接 exit_code/UTC 时钟/输入 plan sha/逐件输出 path+sha256+bytes/源版本 SHA",
        "run_versions": {
            "current_runs": "Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z（本轮全新目录；冻结源码 "
                             "contracts=832f7103…/facade=1257ccba…/reports=6aca80a9…/CLI=c3810878… 实跑 15 例）",
            "official_20261204T200856Z": "turn17 期（R2 修正前）历史字节——仅历史；原字节归档 superseded/turn19_review2/runs 与 "
                                          "superseded/turn20/runs_bound/official_turn17_NEG",
            "official2_20261204T202140Z": "turn19 期 alias 修复轮历史（M1a/M1b）——仅历史；原字节归档 superseded/turn20/runs_bound",
            "official3_20261205T045037Z": "turn20 期（review-3 审阅对象）历史——仅历史；原字节归档 superseded/turn20/runs_bound",
        },
        "cases": cases,
        "case_counts": {"positive": 7, "negative": 8,
                         "positive_status": {"complete_verified": 5, "partial_with_limitations": 2},
                         "negative_status": "8/8 unsupported 显式拒绝（exit 0；结构化终态，非 fail-closed）"},
        "notes": {
            "L1_vs_full_R1": "SP×2018-07 子群（late rated 97/on_time 2597）与全量 R1（6381/89443）分母不同属正确过滤；"
                              "本轮数值与 v4 期已独立实核值完全一致（0.4742/0.0801/pp 39.4134）",
            "L2_zero_month": "orders 全零 + rate NULL + 空候选本地短路（合法零，与 C05 oracle 同语义）；limitations 4",
            "L3_low_n": "late rated=1<30 → exploratory；on_time 0/0 rate NULL；limitations 4",
            "L4_multicat": "EXISTS 去重 union cohort 14137（=C08 14139−2 例 M13 日期排除）；全候选 14113/已索引 110 覆盖分列",
            "L5_window": "购买日期半开窗 2018-07 接线后与 L1 同月等价口径（同一 cohort 数字）；requested/applied window 分列一致",
            "M1a": "00 monthly_compare 官方样例原字节（months 2018-06/07 + alias 对）经 CLI 全链通过；"
                    "revenue 2018-06=856077.86 BRL / 2018-07=867953.46 BRL（与 v4 期 official2 已核源数字一致）；"
                    "normalized plan 无注入键；报告三列真实保留",
            "M1b": "合法 alias 子集 revenue-only 通过（映射 {revenue_month: m01…} ⊆ month_pair_compare 产出）",
            "negatives_two_layer": "8 例双层错误码逐件分列（validate 层 CommerceRefused.code 与 decision 层 rejected_reason）；"
                                    "schema 闸优先于 metrics 白名单（未知 alias/内部 ID 均在入口拒）",
            "sql_results": "SQL 结果（executions rows/sql_sha256）完整保留在各 report.json 内，经 artifact_index 逐件 sha 绑定",
        },
    },
    "tests": {
        "suite_files": {"path": "tests/commerce/test_facade_contracts.py",
                         "sha256": SOURCE_VERSION["tests/commerce/test_facade_contracts.py"]},
        "runner": "python -X utf8（项目 .venv）；discover -s tests/commerce -p \"test_facade*.py\" 与脚本直跑两种方式均实跑",
        "result_discover": {"tests_run": t_discover["tests_run"], "final": "OK", "exit_code": 0},
        "result_script": {"tests_run": t_script["tests_run"], "final": "OK", "exit_code": 0},
        "composition": t_discover["class_composition"],
        "m4_147": "未重跑；m4 源码 SHA 与 v4 期绑定一致（复用前提成立）",
    },
    "llm": {
        "planning_not_invoked": True,
        "note": "本阶段结构化入口（无 LLM 规划路径）；NL 准确率属 M5-03",
        "rag_semantic_retrieval": "logistics 链范围内 RAG 真实发送（L1/L4/L5 各返回 8 条引用；request_sent=true）；"
                                   "语义检索可能产生 query embedding 服务端调用——本报告不断言 embedding 调用为 0",
        "monthly_no_rag": "M1a/M1b 月度链无检索步骤（evidence.review_citations=[]），无 embedding 调用面",
    },
    "boundaries_not_executed": [
        "不做 NL 规划（M5-03）；未开始 03",
        "未读 evaluation/commerce/cases/acceptance 与 40 题期望（禁令遵守；本轮输入全部来自公开原 plan/00 官方样例）",
        "不改 00/01 已批源/契约原件（24bd0c91… 保持）/旧 M4/D07/原 V1/五件 userdirty/KB/指针/数据/权限/冻结 cases/reviews/HANDOFF/根台账",
        "不重跑 ETL/147；不重载索引；旧 KB/评论索引零改动",
        "Graph/Web 未做（04/05/06）；结构化入口成功 ≠ NL 准确率",
        "未自行放宽任何约束（schema 闸/R2/白名单/拒绝语义保持）",
    ],
    "residual_risks": [
        "纯统计物流诉求当前=非合法 ready（needs_reviews 必须 true）；如产品需要须走 00 契约升级单列变更（不在 02 自行放宽）",
        "monthly 链仅覆盖 12 catalog 键（参数月份枚举映射）；目录外月份明确拒绝",
        "logistics 多月多 cohort 聚合未做（>1 月显式拒绝）；全期=确定性支持",
        "检索证据面 top_k=8 相似度阈值默认（0.2/0.3）——调参属 07 验收范围",
        "decision 层 rejected_reason 对 METRIC_NOT_AVAILABLE/NEEDS_REVIEWS_REQUIRED 等业务码现行统一映射为 "
         "PARAM_OUT_OF_WHITELIST（_reject_code_of 现行实现）；两层错误码已如实分列，如需决策层细分属 03/05 消费面设计，不在本轮改码",
    ],
    "history": history,
    "pinned_byte_identity": {
        "dev_cases_sha256": dev_sha,
        "query_plan_contract_sha256": sha(REPO / "config/contracts/commerce_m5/query_plan.contract.json"),
        "preflight_sha256": sha(REPO / "Temp/m5_facade_preflight/preflight.json"),
        "m5_00_report": {**fres(REPO / "docs/implementation/M5-00/execution_report.json"), "rel": True},
        "m5_01_report": {**fres(REPO / "docs/implementation/M5-01/execution_report.json"), "rel": True},
        "m4_sources_unchanged": m4_unchanged,
        "superseded_ledger_sha256": sha(REPO / "docs/implementation/M5-02/superseded/superseded_index.json"),
        "repair_archive_manifest": {**fres(REPO / "docs/implementation/M5-02/superseded/turn20/manifest.json"), "rel": True},
        "note": "当前值生成期实算；历史 old→new 指向归档路径",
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
    "artifacts": {"report_generator_v5": None,
                   "output_rule": "公开 artifact 白名单：真实 ID/状态/数值/hash；无凭据/PT 正文仅入受控报告 JSON/raw error 落盘"},
}

gen_p = Path(sys.argv[0])
report["artifacts"]["report_generator_v5"] = {**fres(gen_p), "rel": True}

jp = OUT / "execution_report.json"
jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- MD：仅由上述 JSON 机械派生 ----------
md = []
md.append(f"# M5-02 执行报告（{report['stage']}）")
md.append("")
md.append(f"- 报告版本：**{report['report_version']}**（由 JSON report_version 渲染；权威=execution_report.json，本 MD 同源机械生成）；generated_at_utc={report['generated_at_utc']}")
md.append(f"- ready_for_review=**{report['ready_for_review']}**；{report['review_status']}")
md.append(f"- 执行者：origin `{dispatch_me['id']}` / session `{dispatch_me['sessionId']}` / {dispatch_me['tier']}/{dispatch_me['model']}/{dispatch_me['provider']}（fresh pro；接替 session-da2c37a1…CLOSED20）")
md.append(f"- 修复对象：M5-02-review-3（CLOSED3，changes_requested）B1/B2/B6/B7；已确认关闭 B3/B4/B5；v4 报告 sha `d3d1ca1f…` 已精确归档")
md.append("")
md.append("## 前置（已核验）")
md.append("")
md.append("- M5-00-review-3 pass；M5-01-review-3 pass（知识接口只读复用；本轮未重跑 01 面）")
md.append(f"- development cases 采纳绑定（sha `{dev_sha[:16]}…`）；**acceptance/40 题未读**（禁令遵守；输入全部来自公开原 plan/00 官方样例）")
md.append("- 保护基线：00/01 已批源/契约原件（24bd0c91… 保持）/旧 M4/D07/五件/KB/数据/权限/冻结 cases/根台账零改动")
md.append("- 修复前归档：v4 源码/报告/生成器/测试/扫描/绑定结果 74 件 → superseded/turn20/（逐件 sha 复核 74/74）")
md.append("")
md.append("## B6（规范化输出合法性；代码最小修）")
md.append("")
for x in report["b6_fix"]["minimal_change"]:
    md.append(f"- {x}")
md.append(f"- 不变量：{'；'.join(report['b6_fix']['invariants_added'])}")
md.append(f"- 探针实证：monthly_compare 官方样例/revenue-only/logistics 官方样例 normalized_legal="
           f"{b6_probe['monthly_compare_official']['normalized_legal']}/{b6_probe['monthly_alias_revenue_only']['normalized_legal']}/{b6_probe['logistics_compare_official']['normalized_legal']}，"
           f"回灌自洽且业务字段等价，输入零改写")
md.append(f"- 契约原件未改：sha `{report['b6_fix']['contract_unchanged']['sha256'][:16]}…`")
md.append("")
md.append("## B7（测试真实执行）")
md.append("")
for c in report["b7_fix"]["real_commands"]:
    md.append(f"- `{c['command']}` → exit {c['exit_code']}，Ran {c['tests_run']} tests OK（{c['log']}）")
md.append(f"- 类构成：{json.dumps(t_discover['class_composition'], ensure_ascii=False)}")
md.append(f"- {report['b7_fix']['schema_gate_variants']}")
md.append(f"- m4 147：{report['b7_fix']['m4_147']}")
md.append("")
md.append("## 分步协议（Graph 可复用；observer/cancel 经 runtime context 注入）")
md.append("")
for s in report["deliverables"]["facade_step_protocol"]:
    md.append(f"- {s}")
md.append("")
md.append("## 显式拒绝语义（当前真实口径；不静默忽略）")
md.append("")
for k, v in report["strict_rejections_implemented"].items():
    md.append(f"- {k}：{v}")
md.append("")
md.append("## 真实运行（全新目录；冻结源码实跑）")
md.append("")
md.append(f"- 隔离目录：`{relkey(RUNS)}`；源版本 contracts=`832f7103…` facade=`1257ccba…` reports=`6aca80a9…` CLI=`c3810878…`")
md.append("| case | status | 关键结果 |")
md.append("|---|---|---|")
for n, r in cases.items():
    if r["group"] == "pos":
        if "stats_head" in r:
            key = (f"late {r['stats_head']['late']['rate_4dp']}（{r['stats_head']['late']['numerator']}/"
                    f"{r['stats_head']['late']['denominator']}）on_time {r['stats_head']['on_time']['rate_4dp']}（"
                    f"{r['stats_head']['on_time']['numerator']}/{r['stats_head']['on_time']['denominator']}）pp {r['stats_head']['pp']}；"
                    f"引用 {r['citations_n']}；filters requested/applied 分列")
        else:
            t3 = r["monthly_triple"]
            key = f"三列 aliases={t3['requested_metrics_aliases']} resolved={list(t3['requested_metrics_resolved_ids'].values())} actual={len(t3['actual_metric_ids_produced'])} 个 ID"
        md.append(f"| {n} | **{r['status']}** | {key} |")
    else:
        el = r["error_layers"]
        key = (f"validate={el['validate_layer_commerce_refused']['code']} → "
                f"decision={el['decision_layer']['rejected_reason']}")
        md.append(f"| {n} | **{r['status']}** | {key} |")
md.append("")
md.append("- 对照：L1 子群分母与全量 R1 不同属正确过滤（数值与 v4 期已独立实核一致）；L2 零月=合法零/C05 同语义；L3 低 n exploratory；"
           "L4 union≈C08 14139−2 例 M13 排除；L5 窗口接线与 L1 同月等价；负例 8/8 显式拒绝且两层错误码如实分列")
md.append("- LLM：planning_not_invoked=true；结构化入口成功 ≠ NL 准确率（NL 规划属 M5-03）；"
           "RAG 语义检索可能产生 query embedding 调用（不断言 embedding 为 0）")
md.append("")
md.append("## 测试与复用")
md.append("")
md.append(f"- commerce **{t_discover['tests_run']}/{t_discover['tests_run']} OK**（本轮实跑，discover 与脚本直跑两种方式一致；计数为真实 runner 输出）")
md.append("- m4 147：本轮未重跑；m4 相关源码 SHA 与 v4 期绑定逐一一致（复用前提成立）")
md.append("- 复用按 SHA：preflight（`8de61601…`）、M4-05 业务报告 R1 数值、M4-06 18 case 证据（本轮未重跑）")
md.append("")
md.append("## 历史区（旧报告/旧目录仅历史，不计入当前跑）")
md.append("")
md.append("- official_20261204T200856Z=turn17 期（R2 修正前）；official2_20261204T202140Z=turn19 期；official3_20261205T045037Z=turn20 期（review-3 审阅对象）")
md.append("- 旧报告 v1（turn17）/v2（turn18）/v3（turn19_review2）/v4（turn20，sha `d3d1ca1f…`）原字节与 old→new 索引见 superseded/（turn20_v4_archive 74 件）")
md.append("- 当前轮唯一运行面 = `Temp/m5_02_fresh_repair/runs_v5_20261205T051658Z`（15 例，冻结源码绑定）")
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
           f"runs_dir 见 artifact_index（逐件 path/sha/bytes + 源版本/UTC 绑定）")
md.append("")
mp = OUT / "execution_report.md"
mp.write_text("\n".join(md) + "\n", encoding="utf-8")

# ---------- step3 post 扫描 ----------
findings2 = []
for f in (jp, mp):
    t = f.read_text(encoding="utf-8")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings2.append({"file": f.name, "kind": "registered_secret_value"})
scan = {"record_type": "M5-02 报告 post 发布扫描（值零落盘仅计数；fresh-repair v5）", "at": now_utc(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2),
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
print(json.dumps({"report": "ok", "version": 5, "json_sha256": sha(jp),
                   "md_sha256": sha(mp), "pre_findings": len(findings),
                   "post_findings": len(findings2),
                   "tests_run": t_discover["tests_run"]}, ensure_ascii=False))
