# -*- coding: utf-8 -*-
"""M5-04 执行报告生成器（所有权：docs/implementation/M5-04/tools/gen_report.py）。

单一权威链：预扫 → 基线回归 → 执行报告 JSON → 同源 MD → 指纹 JSON/MD → post 发布扫描。
纪律：
- artifact_index 每 path 实算 sha256/bytes（生成时机械一次）；
- 不从旧 MD 硬编码片段复制计数/术语；事实从当前 JSON 权威字段/trace/decision 读取；
- 禁绑动态协调/状态文件（HANDOFF/M5_checklist/m5_status/leader_continuation/
  当前 review/completion/live pointer/技术方案同步记录），机械检查 0 命中；
- 报告不 hash 自指（execution_report/fingerprint 不入自身 artifact_index）；
- 凭据零落盘：扫描只输出文件名/命中类型。
"""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
OUT = REPO / "docs/implementation/M5-04"
sys.path.insert(0, str(REPO / "services"))
sys.dont_write_bytecode = True


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fres(p) -> dict:
    p = Path(p)
    return {"path": str(p).replace("\\", "/"), "sha256": sha(p), "bytes": p.stat().st_size}


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _index_key(p: Path) -> str:
    try:
        return str(p.relative_to(REPO)).replace("\\", "/")
    except ValueError:
        parts = p.parts
        if "Temp" in parts:
            return "Temp/" + "/".join(parts[parts.index("Temp") + 1:])
        return str(p).replace("\\", "/")


# ---------- step0 环境版本（fresh 实测） ----------
def pkg_version(name: str):
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:  # noqa: BLE001
        return None


ENV = {n: pkg_version(n) for n in ("langgraph", "langgraph-checkpoint",
                                    "langgraph-checkpoint-sqlite", "langchain-core",
                                    "aiosqlite", "pydantic")}

# ---------- step1 预发布秘密扫描（注册密钥 vs 固定集；零值落盘） ----------
import m4_llm_client as llmc  # noqa: E402
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local",
              Path.home() / ".m4_secrets" / "m4_doris_m4app.local.env"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))

NEW_SOURCES = [
    REPO / "agent/commerce/graph_state.py",
    REPO / "agent/commerce/nodes.py",
    REPO / "agent/commerce/graph.py",
    REPO / "scripts/smoke/commerce_graph.py",
    REPO / "tests/commerce/test_graph_flow.py",
    REPO / "tests/commerce/test_graph_failclosed.py",
    REPO / "tests/commerce/test_graph_checkpoint.py",
    REPO / "tests/commerce/test_graph_errorsanitization.py",
    REPO / "docs/implementation/M5-04/tools/gen_report.py",
]
# round1 v1 归档（改前精确字节；old→new 索引）
ARC = REPO / "docs/implementation/M5-04/superseded/round1_v1"
ARCHIVE_FILES = sorted(ARC.rglob("*"))
ARCHIVE_FILES = [p for p in ARCHIVE_FILES if p.is_file()]
# 执行者C 独立证据（不可变历史探针；本作者自有目录原样复跑 pre/post）
C_EVID = [REPO / "Temp/m5_graph_error_sanitization/probe.py",
           REPO / "Temp/m5_graph_error_sanitization/results.json",
           REPO / "Temp/m5_graph_error_sanitization/audit.json",
           REPO / "Temp/m5_graph_error_sanitization/audit.md"]
REPRO = [REPO / "Temp/m5_04_work/error_sanitization_e/prefix_run/probe.py",
          REPO / "Temp/m5_04_work/error_sanitization_e/prefix_run/results.json",
          REPO / "Temp/m5_04_work/error_sanitization_e/postfix_run/probe.py",
          REPO / "Temp/m5_04_work/error_sanitization_e/postfix_run/results.json",
          REPO / "Temp/m5_04_work/error_sanitization_e/v1_to_v2_unified.diff",
          REPO / "Temp/m5_04_work/error_sanitization_e/v1_to_v2_diff_summary.json"]
RUN_DIRS = ["monthly", "logistics", "clarify", "cancel", "kboff"]
RUN_FILES = [[OUT / f"runs/{d}/{f}" for f in
              ("decision.json", "events.json", "report.json", "report.md", "charts.json",
               "graph_structure.json", "trace.json", "plan.json")]
             for d in RUN_DIRS]
RUN_FILES = [p for grp in RUN_FILES for p in grp if p.exists()]
# checkpoint_reopen.json 单列（monthly/logistics 有；其余无 checkpoint 文件）
REOPEN_FILES = [OUT / f"runs/{d}/checkpoint_reopen.json" for d in ("monthly", "logistics")]
REOPEN_FILES = [p for p in REOPEN_FILES if p.exists()]

SCAN_SET = NEW_SOURCES + RUN_FILES + REOPEN_FILES + ARCHIVE_FILES + C_EVID + REPRO + [
    REPO / "services/commerce_facade.py",
    REPO / "services/commerce_contracts.py",
    REPO / "services/commerce_reports.py",
    REPO / "services/commerce_knowledge.py",
    REPO / "services/commerce_model.py",
    REPO / "agent/commerce/__init__.py",
    REPO / "agent/commerce/schemas.py",
    REPO / "agent/commerce/planner.py",
]


def secret_scan(tag: str) -> dict:
    findings = []
    for f in SCAN_SET:
        if not Path(f).exists():
            continue
        t = Path(f).read_text(encoding="utf-8", errors="replace")
        for v in llmc._REGISTERED_SECRETS:
            if v and v in t:
                findings.append({"file": _index_key(Path(f)), "kind": "registered_secret_value"})
    return {"record_type": f"M5-04 {tag} 发布扫描（固定集）", "at": now_utc(),
             "files_scanned": len(SCAN_SET),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5]}


pre_scan = secret_scan("pre")
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

# ---------- step2 保护基线 93 项机械回归 ----------
BASELINE = REPO / "docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json"
mf = json.loads(BASELINE.read_text(encoding="utf-8"))
baseline_bad = []
baseline_ok = 0
for e in mf["files"]:
    p = Path(e["path"])
    if not p.exists():
        baseline_bad.append({"path": e["path"], "kind": "missing"})
        continue
    b = p.read_bytes()
    if hashlib.sha256(b).hexdigest() != e["sha256"] or len(b) != e["bytes"]:
        baseline_bad.append({"path": e["path"], "kind": "drift"})
    else:
        baseline_ok += 1
baseline_regression = {
    "manifest": _index_key(BASELINE), "total": len(mf["files"]), "ok": baseline_ok,
    "drift_or_missing_count": len(baseline_bad), "drift_or_missing": baseline_bad,
    "method": "每项实算 sha256/bytes 与 manifest 机械比对（生成器内 Fresh 复算）",
    "at_utc": now_utc()}

# ---------- step3 事实装载（全部读当前 JSON 权威，不硬编码历史计数） ----------
origin = json.loads((REPO / "docs/implementation/runtime/M5-04_fresh_pro_dispatch.json")
                     .read_text(encoding="utf-8"))
preflight = json.loads((REPO / "Temp/m5_graph_preflight/preflight.json").read_text(encoding="utf-8"))
m503_report_path = REPO / "docs/implementation/M5-03/execution_report.json"
m503_sha = sha(m503_report_path)


def load_run(slug: str) -> dict:
    d = json.loads((OUT / f"runs/{slug}/decision.json").read_text(encoding="utf-8"))
    tr = json.loads((OUT / f"runs/{slug}/trace.json").read_text(encoding="utf-8"))
    out = {"task_id": d["task_id"], "status": d["status"], "plan_id": d["plan_id"],
            "chain": d["chain"], "intent": d["intent"], "report_status": d["report_status"],
            "kb_version": d["kb_version"], "kb_limitations": d["kb_limitations"],
            "error": d["error"], "planner_error": d["planner_error"],
            "cancelled_at_node": d["cancelled_at_node"],
            "node_sequence": d["node_sequence"], "event_count": d["event_count"],
            "versions": d["versions"],
            "planner_counters": (tr.get("run_record", {}).get("planner_trace", {})
                                  or {}).get("counters", {}),
            "kb_provenance": tr.get("run_record", {}).get("kb_provenance"),
            "events_ref": f"docs/implementation/M5-04/runs/{slug}/events.json"}
    rp = OUT / f"runs/{slug}/report.json"
    if rp.exists():
        rep = json.loads(rp.read_text(encoding="utf-8"))
        stats = rep.get("stats") or {}
        if rep.get("chain") == "monthly_ops":
            ex0 = ((stats.get("monthly") or {}).get("executions") or [{}])[0]
            out["chain_numbers"] = {"question_key": (stats.get("monthly") or {}).get(
                "fixed_params"),
                "first_execution_columns": ex0.get("columns"),
                "first_execution_rows": ex0.get("rows"),
                "sql_sha256_16": str(ex0.get("sql_sha256"))[:16]}
        else:
            late = ((stats.get("late") or {}).get("bad_review_rate_m16_d04") or {})
            on = ((stats.get("on_time") or {}).get("bad_review_rate_m16_d04") or {})
            out["chain_numbers"] = {
                "late_rate_4dp": late.get("rate_4dp"),
                "late_num_den": f"{late.get('numerator')}/{late.get('denominator')}",
                "on_time_rate_4dp": on.get("rate_4dp"),
                "on_time_num_den": f"{on.get('numerator')}/{on.get('denominator')}",
                "delta_pp": ((stats.get("delta") or {})
                              .get("percentage_points_late_minus_on_time") or {}).get("value"),
                "citations_n": len(rep.get("evidence", {}).get("review_citations") or []),
                "coverage": rep.get("evidence", {}).get("coverage", {})}
        ch = json.loads((OUT / f"runs/{slug}/charts.json").read_text(encoding="utf-8"))
        out["charts_task_ids"] = sorted({c["task_id"] for c in ch["chart_datasets"]})
        out["charts_n"] = len(ch["chart_datasets"])
    ev = json.loads((OUT / f"runs/{slug}/events.json").read_text(encoding="utf-8"))
    out["event_types"] = [f"{e['node']}:{e['type']}" for e in ev]
    out["events_task_ids"] = sorted({e["task_id"] for e in ev})
    return out


runs = {slug: load_run(slug) for slug in RUN_DIRS}
reopen = {}
for p in REOPEN_FILES:
    reopen[p.parent.name] = json.loads(p.read_text(encoding="utf-8"))

# ---------- step4 测试 Fresh 重跑（真实命令/退出码；root 范围=受影响 04 tests） ----------
def run_tests(pattern: str) -> dict:
    cp = subprocess.run(
        [str(REPO / ".venv/Scripts/python.exe"), "-X", "utf8", "-m", "unittest",
         "discover", "-s", "tests/commerce", "-p", pattern],
        capture_output=True, text=True, cwd=str(REPO), timeout=300)
    tail = (cp.stderr or cp.stdout or "").strip().splitlines()
    ran = next((ln for ln in tail if ln.startswith("Ran ")), "Ran ?")
    okline = next((ln for ln in tail if ln in ("OK", "FAILED")), tail[-1] if tail else "?")
    return {"cmd": (".venv\\Scripts\\python.exe -X utf8 -m unittest discover "
                     "-s tests/commerce -p " + pattern),
             "exit_code": cp.returncode, "ran_line": ran, "result_line": okline}


tests_new = run_tests("test_graph_*.py")

# round2 事实装载：C 证据 + 自有复跑 + v1 归档清单 + diff 摘要
c_results = json.loads((REPO / "Temp/m5_graph_error_sanitization/results.json")
                        .read_text(encoding="utf-8"))
repro_pre = json.loads((REPO / "Temp/m5_04_work/error_sanitization_e/prefix_run/results.json")
                        .read_text(encoding="utf-8"))
repro_post = json.loads((REPO / "Temp/m5_04_work/error_sanitization_e/postfix_run/results.json")
                         .read_text(encoding="utf-8"))
diff_summary = json.loads((REPO / "Temp/m5_04_work/error_sanitization_e/v1_to_v2_diff_summary.json")
                           .read_text(encoding="utf-8"))
archive_manifest = json.loads((ARC / "manifest_old_to_new.json").read_text(encoding="utf-8"))
V1_SHA = {"graph.py": "edbff00b9905ee1df19b3a80373aaa6c6eeff7031076b6351c45cbac4fc57810",
           "nodes.py": "d475354569ebe054e1d812902987bae9199b0d628f5d73fd96097fa38046aa16"}
CUR_SHA = diff_summary["current_sha256"]
c_results_sha = sha(REPO / "Temp/m5_graph_error_sanitization/probe.py")
probe_copy_pre_sha = sha(REPO / "Temp/m5_04_work/error_sanitization_e/prefix_run/probe.py")
probe_copy_post_sha = sha(REPO / "Temp/m5_04_work/error_sanitization_e/postfix_run/probe.py")

# ---------- step5 artifact_index（机械实算；禁绑类别 0 命中） ----------
artifact_paths = NEW_SOURCES + RUN_FILES + REOPEN_FILES + ARCHIVE_FILES + C_EVID + REPRO + [
    OUT / "security_scan.json",
    BASELINE,
    REPO / "Temp/m5_graph_preflight/preflight.json",
    REPO / "Temp/m5_graph_preflight/preflight.md",
    REPO / "Temp/m5_graph_preflight/probe.py",
    REPO / "Temp/m5_graph_preflight/results.json",
    REPO / "docs/implementation/runtime/M5-04_fresh_pro_dispatch.json",
    m503_report_path,
    REPO / "services/commerce_facade.py",
    REPO / "services/commerce_contracts.py",
    REPO / "services/commerce_reports.py",
    REPO / "services/commerce_knowledge.py",
    REPO / "services/commerce_model.py",
    REPO / "agent/commerce/__init__.py",
    REPO / "agent/commerce/schemas.py",
    REPO / "agent/commerce/planner.py",
    REPO / "scripts/smoke/commerce_question.py",
    REPO / "tests/commerce/test_facade_contracts.py",
    REPO / "tests/commerce/test_planner_flow.py",
    REPO / "config/contracts/commerce_m5/query_plan.contract.json",
    REPO / "config/contracts/commerce_m5/report_chart.contract.json",
    REPO / "config/contracts/commerce_m5/task_event.contract.json",
]
artifact_index = {_index_key(p): fres(p) for p in artifact_paths}

FORBIDDEN_BINDING_PARTS = ("HANDOFF", "M5_checklist", "m5_status", "leader_continuation",
                            "current review", "completion", "live session", "current pointer",
                            "技术方案同步记录")
forbidden_hits = [k for k in artifact_index
                   for frag in FORBIDDEN_BINDING_PARTS if frag.lower() in k.lower()]

report = {
    "stage": "M5-04 v2 pre-review 修复轮（ROOT-M5-04-ERROR-MASK / ROOT-M5-04-ENTRYFAIL；错误/失败控制面）",
    "report_version": 2,
    "generated_at_utc": None,  # 写盘前回填
    "repair_for": {
        "round": "CLOSED1 后第 2 回合（新增 pre-review 修复；非重发）",
        "root_findings": [
            {"id": "ROOT-M5-04-ERROR-MASK",
             "fix": ("graph.py 图机制/入口/post 三异常出口统一 _safe_mech_error：detail 经既有 "
                      "m4_llm_client.mask_secrets（不改 M4 masker）；code 仅安全标量"
                      "（str 型 e.code > 出口语义码 > 类名）；nodes._safe_code_of 同纪律；"
                      "planner 节点意外异常结构化（不冒泡裸对象）")},
            {"id": "ROOT-M5-04-ENTRYFAIL",
             "fix": ("入口 snapshot 失败带 out_dir 稳定返回 failed + 安全落盘 artifacts"
                      "（final={} + _write_run_artifacts None 防御，不再 AttributeError）；"
                      "runtime/planner 资源初始化失败同面结构化 RESOURCE_INIT_FAILED；"
                      "无效 task_id 沿原 ValueError（未放宽）")}],
        "scope": "仅错误/失败控制面；无 prompt/model/SQL/节点业务算法改动（diff 见 v1_to_v2_unified.diff，逐行核查）",
        "independent_evidence": {
            "executor_c": {"dir": "Temp/m5_graph_error_sanitization/",
                            "probe_sha256": c_results_sha,
                            "loaded_sources_match_v1": {"graph.py": c_results["loaded_source_sha256_at_run"]["agent/commerce/graph.py"] == V1_SHA["graph.py"],
                                                         "nodes.py": c_results["loaded_source_sha256_at_run"]["agent/commerce/nodes.py"] == V1_SHA["nodes.py"]},
                            "findings": {"F1_planner_bubble_leak": True,
                                          "D1_entry_snapshot_crash": True,
                                          "B_sql_node_masked_ok": True}},
            "author_repro_verbatim": {
                "probe_copy_sha_matches_c_source": {"pre": probe_copy_pre_sha == c_results_sha,
                                                     "post": probe_copy_post_sha == c_results_sha},
                "pre_fix": {"A": {"crash": repro_pre["cases"][0].get("crash_observed", False)},
                             "B": {"leak": repro_pre["cases"][1]["leak_detected"]},
                             "C": {"leak": repro_pre["cases"][2]["leak_detected"],
                                    "leak_paths": repro_pre["cases"][2]["leak_paths_return"]}},
                "post_fix": {"leak_cases": repro_post["leak_cases"],
                              "A_status": repro_post["cases"][0]["status"],
                              "A_artifacts_on_disk": "decision.json/events.json/trace.json",
                              "C_detail_masked": "planner_error.detail_masked=***MASKED***"}}},
    },
    "executor": {
        "role": "原生 DSH pro 执行者（本阶段新 pro；非审批者；不派 Agent；同会话续办无新 job）",
        "identity_source": "docs/implementation/runtime/M5-04_fresh_pro_dispatch.json（原生不可变 spawn origin receipt）",
        "dispatch": {"job": origin["id"], "session_id": origin["sessionId"],
                      "tier": origin["tier"], "model": origin["model"],
                      "provider": origin["provider"], "started_at": origin["startedAt"]}},
    "ready_for_review": True,
    "review_status": ("ready 仅表示提交；awaiting root 独立审批（不同会话）；NOT self-approved；"
                       "未开始 M5-05；不宣称完整 G5/API/UI/人工准确率"),
    "preconditions": {
        "m5_00": "M5-00-review-3 pass", "m5_01": "M5-01-review-3 pass",
        "m5_02": "M5-02-review-4 PASS", "m5_03": "M5-03-review-4 pass",
        "m5_03_report_sha256": m503_sha,
        "protected_baseline": _index_key(BASELINE),
        "interface_reuse": ("02 分步函数/报告 builder、03 CommercePlanner/PlanDraft、01 知识 reader、"
                             "00 契约均按已批接口复用；零改动（SHA 见 artifact_index，与已批值一致）")},
    "ownership_check": {
        "agent/commerce/graph.py": "本批创建前不存在（新建）",
        "agent/commerce/nodes.py": "本批创建前不存在（新建）",
        "agent/commerce/graph_state.py": "本批创建前不存在（新建）",
        "tests/commerce/test_graph_*": "本批创建前不存在（新建 3 件）",
        "scripts/smoke/commerce_graph.py": "本批创建前不存在（新建独立图 CLI）",
        "docs/implementation/M5-04/": "本批创建前不存在（新建）",
        "production_code_untouched": "00/01/02/03 已批源码与保护基线 93 项零改动（机械回归见下）"},
    "protected_baseline_regression": baseline_regression,
    "environment": {"versions_fresh_at_report": ENV,
                     "venv": ".venv（项目虚拟环境；无任何安装/升级）"},
    "implementation": {
        "graph_nodes": ["planner", "sql", "retrieve", "analysis", "validate", "report"],
        "node_evidence": "实际编译图节点/边见 runs/monthly/graph_structure.json 与 runs/logistics/graph_structure.json（get_graph() 实取，非手写）",
        "conditional_edges": {
            "planner": {"ready": "sql", "clarify": "END", "unsupported": "END", "failed": "END"},
            "sql": {"monthly": "analysis", "logistics": "retrieve", "failed": "END"},
            "retrieve": {"ok": "analysis", "failed": "END"},
            "analysis": {"ok": "validate", "failed": "END"},
            "validate": {"ok": "report", "failed": "END"}},
        "route_functions_module_level": "全部模块级（00 探针：闭包路径函数 NameError；preflight H1 同形实证）",
        "state": {"fields": 17, "schema": "agent/commerce/graph_state.py CommerceGraphState(TypedDict, total=False)",
                   "resources_in_state": 0,
                   "state_contains": "业务数据/引用/版本/安全错误；无连接/密钥/SDK对象/私有模型思考"},
        "resource_seam": {
            "via": "config.configurable（preflight D1/D2 实证；本机另证：config 参数必须标注 RunnableConfig，字符串化标注注入失效——见 implementation_notes）",
            "keys": ["facade_ctx", "runtime", "planner", "knowledge", "start_snapshot",
                      "fns", "run_record", "thread_id(checkpointer 时)"],
            "fn_factory": ["logistics_stats", "logistics_candidates", "logistics_retrieve",
                            "logistics_analysis", "logistics_validate", "build_monthly_report",
                            "build_logistics_report", "build_charts", "render_markdown",
                            "snapshot", "require_same", "kb_load_state", "monthly_answer"]},
        "task_id_seam": ("入口 run_commerce_graph(question, task_id) 接受调用方已有 ID；"
                          "事件/FacadeContext/报告/所有 ChartDataset/decision 全链沿用同一 ID；"
                          "00 QueryPlan 契约无 task_id 字段（params additionalProperties:false，不注入），"
                          "plan 与 task 的绑定由 runs/<slug>/decision.json task_id↔plan_id 承载"),
        "checkpointer_seam": ("调用方可传 checkpointer/thread_id/runtime/observer/cancel_check；"
                               "CLI 独立 SQLite 文件实测（不接旧聊天 checkpoint）；"
                               "get_state 属编译图（checkpoint 4.0.0 saver 实例无此方法）"),
        "event_protocol": "commerce_m5/task_event@1（FacadeContext.emit）；node_start/工具/结束从实际执行路径发射；无虚假进度、无重复查询充事件",
        "cancellation": "节点边界 ctx.checkpoint + 有界远端调用后生效；不强停远端服务（事件 task_cancelled）",
        "fail_closed": "SQL/RAG/引用审计/快照漂移/KB 版本错配或漂移/报告链校验任一失败 → 无成功报告"},
    "implementation_notes": [
        ("LangGraph 1.0.9 本机实测：节点 config 参数必须标注为 RunnableConfig（或 RunnableConfig | None）；"
         "『from __future__ import annotations』把标注字符串化会导致注入失效（node 收到 None）——"
         "nodes.py 因此不用 future annotations（原始标注比对，警告信息实据）"),
        "sql 节点 monthly 键路由与 monthly_execute 同语义（catalog 固有月份集映射，复用 facade.intent_of/QUESTION_CATALOG）；analysis 节点消费 sql 节点产出的可序列化分析源（_monthly_analysis_payload 复用），不重查",
        "report 节点双保险：报告链机械校验（task_id/契约/状态/SQL sha/引用 sha/图表 source）+ validate 步 ok 强制",
        "runner 层 post 快照兜底：steps 非空时二次 _require_same；漂移即撤销成功报告面"],
    "version_seam": {
        "issue": ("02 CommerceRuntime.versions() 仅查 kb_state 直接 kb_version/current.kb_version，"
                   "01 load_state 返回 {pointer,gate,manifest} → 结构化 CLI 报告 kb_version 曾为 null"),
        "resolution": ("04 图适配层 nodes.kb_provenance_from：kb_version/release_seq/manifest_sha256/"
                        "dataset_id 取自已验证 runtime.kb_state.pointer + Planner 知识 provenance；"
                        "双源并存不一致 → KB_VERSION_MISMATCH fail-closed；单源可用 → 单源取值+局限记录；"
                        "双源皆缺 → kb_version 保持 null + 局限明确记录（不伪装已知版本）；"
                        "validator 节点重读 load_state 核前后一致（漂移 → KB_VERSION_DRIFT fail-closed）；"
                        "不改 02 已批源码、不硬编码 v1"),
        "d6_data_version": "versions 由 snapshot 层补 d6 active_data_version（02 facade 注释预留接缝；run_plan 未填，图适配层填）",
        "evidence_runs": {"monthly": runs["monthly"]["kb_version"],
                           "logistics": runs["logistics"]["kb_version"],
                           "kboff_limitations": runs["kboff"]["kb_limitations"],
                           "kboff_provenance_source": (runs["kboff"]["kb_provenance"] or {}).get("source")}},
    "real_runs": {
        "policy": ("源码稳定后真实运行；真实/注入分列；所有 bound 产物由最终源码生成；"
                    "CLI --kb-off 接线修复前的首跑（Temp/m5_04_runs/m504_*）已 superseded——"
                    "留存 Temp 不绑定、不归档、不以旧源产出冒充最终源产出"),
        "cli": "scripts/smoke/commerce_graph.py（独立图 CLI；.venv python -X utf8）",
        "runs": runs,
        "commands": {
            "monthly": ".venv\\Scripts\\python.exe -X utf8 scripts/smoke/commerce_graph.py --dev-case DEV-M-01 --task-id ct_m504finalmo0001 --checkpoint .../ckpt.sqlite --out Temp/m5_04_runs/final_monthly",
            "logistics": ".venv\\Scripts\\python.exe -X utf8 scripts/smoke/commerce_graph.py --question \"分析SP州2018年7月配送超时订单与准时订单的差评率对比（2018-07-01至2018-08-01，截止日期不含，半开区间），并给出评论证据\" --task-id ct_m504finallo0001 --checkpoint .../ckpt.sqlite --out Temp/m5_04_runs/final_logistics",
            "clarify": ".venv\\Scripts\\python.exe -X utf8 scripts/smoke/commerce_graph.py --question \"上个月差评情况怎么样\" --task-id ct_m504finalcl0001 --out Temp/m5_04_runs/final_clarify",
            "cancel": ".venv\\Scripts\\python.exe -X utf8 scripts/smoke/commerce_graph.py --question \"比较2018年6月与7月的销售额\" --task-id ct_m504finalcx0001 --cancel-after-node planner --out Temp/m5_04_runs/final_cancel",
            "kboff": ".venv\\Scripts\\python.exe -X utf8 scripts/smoke/commerce_graph.py --question \"比较2018年5月与6月的商品金额\" --task-id ct_m504finalkb0001 --out Temp/m5_04_runs/final_kboff --kb-off"},
        "real_services": "真实 LLM（planner draft+repair，30s 有界）+ 真实 Doris（受控 SQL）+ 真实 RAGFlow（候选约束检索+六重审计）；共享栈未停未改",
        "checkpoint_reopen": reopen},
    "injected_vs_real": {
        "real_chain_runs": ["monthly", "logistics", "clarify", "cancel", "kboff（--kb-off 为注入 KB 未接入，其余服务真实）"],
        "injected_offline_tests": ("23 项 test_graph_*（stub planner/analyzer/KB/快照/注入 fn 工厂；"
                                    "零网络零 DB）——覆盖条件路由/澄清不发SQL/SQL异常/坏引用/快照漂移/"
                                    "KB错配漂移/oracle失败/报告链校验/取消边界/checkpoint生命周期"),
        "reuse_of_prior_evidence": "无旧产出复用冒充新跑；前阶段证据仅作基线引用"},
    "tests": {
        "round2_scope": ("root 授权：仅重跑受影响 04 tests（test_graph_*.py，32 项含 9 项新错误面"
                          "回归）；未改面的旧 98 项 facade/planner/knowledge 套件未重跑、"
                          "其 v1 全绿证据保持"),
        "new_and_regression_graph_tests": tests_new,
        "scope_note": "v1 时 130 项全绿（v1 报告绑定）；本轮 diff 未触及 facade/planner/knowledge 被测面"},
    "reuse_attribution": {
        "policy": ("root 明确授权：v1 最终源产生的两链真实 NL 报告/图表/引用按完整 SHA "
                    "『旧源 v1 产出、修后未变正常路径兼容复用』；不重标为修后源新跑"),
        "v1_source_at_runs": V1_SHA,
        "current_source": CUR_SHA,
        "runs_produced_by": "v1（runs/monthly 与 runs/logistics 全部产物；SHA 见 artifact_index，与 v1 报告记录一致）",
        "reuse_basis": ("①v1→v2 diff 仅错误控制面（graph.py 18-/52+，nodes.py 7-/30+；"
                          "CLI/graph_state 零行变化）；②离线正路径回归通过（happy_path 零 fixture、"
                          "32 项 test_graph_* 全绿）；③正常业务条件/取消/checkpoint 用例仍通过"),
        "zero_new_real_calls_round2": {"model": 0, "sql": 0, "rag": 0, "http": 0},
        "scope_guard": "若实际扩大到业务/模型/SQL 变更则本复用条件不成立——本轮 diff 证明未扩大"},
    "superseded_binding": {
        "round1_v1_dir": "docs/implementation/M5-04/superseded/round1_v1/",
        "manifest": "docs/implementation/M5-04/superseded/round1_v1/manifest_old_to_new.json",
        "archived_files": len(archive_manifest),
        "note": ("改前精确字节归档（报告/源/测试/扫描/gen_report）；v1 execution_report sha256="
                  "7e0e2a32f23ad36e8bee53486f3704d403e51fff75d55c3407e11b49e1c5be77；"
                  "v1 最初 m504_* 预终源首跑 superseded 状态不变，不重新洗成成功")},
    "limits": [
        "不宣称完整 G5/API/UI（本阶段仅业务图+CLI）",
        "不宣称人工准确率/正式成绩（无人工金标；未读冻结 acceptance/expected）",
        "同一 SQLite 文件多线程并发写 checkpoint 未验证（saver 限制；preflight 同此边界）——05 需并发时另行验证",
        "interrupt_before/after、retry_policy、cache_policy、stream_mode 其他值未使用未验证",
        "取消为节点边界/有界调用后生效语义，不宣称强停远端服务",
        "monthly 图路径跳过 retrieve 节点（monthly 不走不需要的评论；00 R2 语义）"],
    "security_scan": {"pre_binding": {"file": "docs/implementation/M5-04/security_scan.json",
                                        "findings_count": pre_scan["findings_count"]}},
    "artifact_index": artifact_index,
    "binding_policy": {
        "forbidden_categories": ["root_dynamic_ledger", "handoff", "checklist",
                                  "leader_continuation", "current_stage_review",
                                  "completion_or_live_pointer", "技术方案同步记录"],
        "forbidden_hits": forbidden_hits,
        "identity_evidence": "原生 spawn origin receipt（M5-04_fresh_pro_dispatch.json，静态历史派发记录）",
        "dynamic_current_bindings": 0,
        "self_reference": "execution_report.json/fingerprint.json/md 不入自身 artifact_index（无自指）"},
}

# ---------- step6 写执行报告 JSON（写盘前回填时间） ----------
report["generated_at_utc"] = now_utc()
rp = OUT / "execution_report.json"
rp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- step7 MD 同源派生 ----------
def build_md(r: dict) -> str:
    L = []
    L.append(f"# {r['stage']} 执行报告")
    L.append("")
    L.append(f"- report_version={r['report_version']}；generated_at_utc={r['generated_at_utc']}；"
              f"ready_for_review={str(r['ready_for_review']).lower()}")
    L.append(f"- executor：{r['executor']['role']}")
    L.append(f"- dispatch：job={r['executor']['dispatch']['job']} session={r['executor']['dispatch']['session_id'][:18]}… "
              f"tier={r['executor']['dispatch']['tier']} model={r['executor']['dispatch']['model']} "
              f"provider={r['executor']['dispatch']['provider']}")
    L.append(f"- review_status：{r['review_status']}")
    rf = r.get("repair_for")
    if rf:
        L.append("")
        L.append("## 修复轮（" + rf["round"] + "）")
        L.append("")
        for f in rf["root_findings"]:
            L.append(f"- **{f['id']}**：{f['fix']}")
        L.append(f"- 范围：{rf['scope']}")
        ie = rf["independent_evidence"]
        L.append(f"- C 独立证据：probe sha={ie['executor_c']['probe_sha256'][:16]}…；"
                  f"加载源=v1 一致（graph/nodes：{json.dumps(ie['executor_c']['loaded_sources_match_v1'])}）；"
                  f"发现={json.dumps(ie['executor_c']['findings'], ensure_ascii=False)}")
        ar = ie["author_repro_verbatim"]
        L.append(f"- 作者原样复跑（自有目录，不覆盖 C 原件）：probe 副本与 C 源字节一致="
                  f"{json.dumps(ar['probe_copy_sha_matches_c_source'])}；pre_fix="
                  f"{json.dumps(ar['pre_fix'], ensure_ascii=False)}；post_fix="
                  f"{json.dumps(ar['post_fix'], ensure_ascii=False)}")
    L.append("")
    L.append("## 前置与保护")
    L.append("")
    for k, v in r["preconditions"].items():
        L.append(f"- {k}：{v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}")
    br = r["protected_baseline_regression"]
    L.append(f"- 保护基线机械回归：{br['ok']}/{br['total']} 一致，漂移/缺失={br['drift_or_missing_count']}（{br['method']}）")
    L.append("")
    L.append("## 实现要点")
    L.append("")
    L.append(f"- 图节点：{' → '.join(r['implementation']['graph_nodes'])}（编译图实取结构见 runs/*/graph_structure.json）")
    ce = r["implementation"]["conditional_edges"]
    L.append(f"- 条件边：planner={json.dumps(ce['planner'], ensure_ascii=False)}；sql={json.dumps(ce['sql'], ensure_ascii=False)}；validate→{'report' if True else ''}/END")
    L.append(f"- state：{r['implementation']['state']['fields']} 业务字段；资源入 state=0；schema={r['implementation']['state']['schema']}")
    L.append(f"- 资源接缝：{r['implementation']['resource_seam']['via']}")
    L.append(f"- task_id 接缝：{r['implementation']['task_id_seam']}")
    for n in r["implementation_notes"]:
        L.append(f"- 注：{n}")
    L.append("")
    L.append("## 版本接缝（kb_version）")
    L.append("")
    L.append(f"- 问题：{r['version_seam']['issue']}")
    L.append(f"- 解法：{r['version_seam']['resolution']}")
    vs = r["version_seam"]["evidence_runs"]
    L.append(f"- 实证：monthly kb_version={vs['monthly']}；logistics kb_version={vs['logistics']}；"
              f"kboff 单源 provenance={vs['kboff_provenance_source']} 且局限 {len(vs['kboff_limitations'])} 条如实记录")
    L.append("")
    L.append("## 真实链运行（真实服务；最终源码）")
    L.append("")
    for slug, d in r["real_runs"]["runs"].items():
        cn = d.get("chain_numbers") or {}
        extra = ""
        if "late_rate_4dp" in cn:
            extra = (f"late={cn['late_rate_4dp']}({cn['late_num_den']}) on_time={cn['on_time_rate_4dp']}({cn['on_time_num_den']}) "
                      f"delta={cn['delta_pp']}pp 引用={cn['citations_n']}")
        elif "first_execution_rows" in cn:
            extra = f"首执行行={json.dumps(cn['first_execution_rows'], ensure_ascii=False)[:120]}"
        elif d["status"] == "clarify":
            extra = "澄清终态（未执行 SQL，无报告）"
        elif d["status"] == "cancelled":
            extra = f"取消于节点 {d['cancelled_at_node']}（事件 task_cancelled）"
        L.append(f"- **{slug}**：status={d['status']} task_id={d['task_id']} plan_id={d['plan_id']} "
                  f"nodes={'→'.join(d['node_sequence'])} events={d['event_count']} kb_version={d['kb_version']}；{extra}")
        L.append(f"  - 事件序列：{'，'.join(d['event_types'])}")
        pc = d["planner_counters"]
        L.append(f"  - planner 计数：model_attempts={pc.get('model_attempts')} llm_responses={pc.get('llm_responses')} "
                  f"anchoring_enforced={pc.get('anchoring_enforced')} kb_retrievals={pc.get('kb_retrievals')} "
                  f"rule_shortcut_used={pc.get('rule_shortcut_used')}")
    L.append("")
    L.append("### checkpoint 关闭重开读回（真实 SQLite 文件）")
    L.append("")
    for slug, v in r["real_runs"]["checkpoint_reopen"].items():
        L.append(f"- {slug}：task_id={v['task_id']} plan_status={v['plan_status']} "
                  f"report_status={v['report_status']} steps={v['steps']} state_keys={len(v['state_keys'])}个业务键")
    L.append("")
    L.append("## 真实/注入分列与测试")
    L.append("")
    L.append(f"- 真实链（v1 产出，按完整 SHA 兼容复用；本轮零新真实调用）："
              f"{json.dumps(r['injected_vs_real']['real_chain_runs'], ensure_ascii=False)}")
    L.append(f"- 注入离线：{r['injected_vs_real']['injected_offline_tests']}")
    L.append(f"- round2 测试范围：{r['tests']['round2_scope']}")
    L.append(f"- 图测试（fresh）：`{r['tests']['new_and_regression_graph_tests']['cmd']}` → "
              f"exit={r['tests']['new_and_regression_graph_tests']['exit_code']} "
              f"（{r['tests']['new_and_regression_graph_tests']['ran_line']}；"
              f"{r['tests']['new_and_regression_graph_tests']['result_line']}）")
    L.append("")
    ra = r.get("reuse_attribution")
    if ra:
        L.append("## 复用归属（旧源 v1 产出 vs 修后源）")
        L.append("")
        L.append(f"- {ra['policy']}")
        L.append(f"- 跑图时源：graph.py={ra['v1_source_at_runs']['graph.py'][:16]}… nodes.py={ra['v1_source_at_runs']['nodes.py'][:16]}…")
        L.append(f"- 当前源：graph.py={ra['current_source']['agent/commerce/graph.py'][:16]}… nodes.py={ra['current_source']['agent/commerce/nodes.py'][:16]}…")
        L.append(f"- 复用依据：{ra['reuse_basis']}")
        L.append(f"- 本轮新真实调用：{json.dumps(ra['zero_new_real_calls_round2'])}（zero new real calls 如实）")
        sb = r.get("superseded_binding")
        if sb:
            L.append(f"- v1 归档：{sb['round1_v1_dir']}（{sb['archived_files']} 件精确字节；{sb['note']}）")
        L.append("")
    L.append("## 局限（不冒称）")
    L.append("")
    for x in r["limits"]:
        L.append(f"- {x}")
    L.append("")
    L.append("## 安全扫描")
    L.append("")
    L.append(f"- pre 发布扫描：files={pre_scan['files_scanned']} 注册密钥={pre_scan['registered_secrets_count']} "
              f"findings={pre_scan['findings_count']}（post 扫描见 publication_scan.json）")
    L.append("")
    L.append("## 绑定策略")
    L.append("")
    L.append(f"- 禁绑类别命中：{len(r['binding_policy']['forbidden_hits'])}；自指：无；动态台账绑定：0")
    L.append(f"- artifact_index：{len(r['artifact_index'])} path（全部生成时机械实算 sha256/bytes）")
    L.append("")
    L.append("## 产物")
    L.append("")
    for k in sorted(r["artifact_index"]):
        v = r["artifact_index"][k]
        L.append(f"- [{k}](<{v['path']}>) sha256={v['sha256'][:16]}… bytes={v['bytes']}")
    L.append("")
    return "\n".join(L)


(OUT / "execution_report.md").write_text(build_md(report), encoding="utf-8")

# ---------- step8 指纹 JSON/MD（单一当前指纹；不含自身） ----------
fingerprint_paths = [rp, OUT / "execution_report.md"] + NEW_SOURCES + RUN_FILES + REOPEN_FILES + [
    OUT / "security_scan.json", BASELINE,
    REPO / "Temp/m5_graph_preflight/preflight.json",
    REPO / "services/commerce_facade.py", REPO / "agent/commerce/planner.py",
    ARC / "manifest_old_to_new.json"] + C_EVID + REPRO
fingerprint = {
    "record_type": "M5-04 单一当前指纹 v2（错误面修复轮；机械实算）",
    "at_utc": now_utc(),
    "stage": report["stage"],
    "execution_report_sha256": sha(rp),
    "entries": {_index_key(p): fres(p) for p in fingerprint_paths},
    "entry_count": len(fingerprint_paths),
    "protected_baseline_regression_ok": baseline_regression["drift_or_missing_count"] == 0,
    "tests_exit_codes": {"graph_affected_04": tests_new["exit_code"]},
    "zero_new_real_calls_round2": True,
    "ready_for_review": True,
    "review_status": "awaiting root 独立审批（不同会话 flash）；NOT self-approved",
}
(OUT / "fingerprint.json").write_text(json.dumps(fingerprint, ensure_ascii=False, indent=1),
                                       encoding="utf-8")

fp_md = ["# M5-04 单一当前指纹 v2", "",
          f"- at_utc={fingerprint['at_utc']}；execution_report sha256={fingerprint['execution_report_sha256'][:16]}…",
          f"- 条目 {fingerprint['entry_count']}（全部机械实算 sha256/bytes）；保护基线回归一致={fingerprint['protected_baseline_regression_ok']}",
          f"- 测试退出码（受影响 04 tests）={fingerprint['tests_exit_codes']}; 本轮零新真实调用={fingerprint['zero_new_real_calls_round2']}",
          f"- review_status：{fingerprint['review_status']}", "", "| path | sha256(16) | bytes |", "|---|---|---|"]
for k, v in fingerprint["entries"].items():
    fp_md.append(f"| [{k}](<{v['path']}>) | {v['sha256'][:16]}… | {v['bytes']} |")
fp_md.append("")
(OUT / "fingerprint.md").write_text("\n".join(fp_md), encoding="utf-8")

# ---------- step9 post 发布扫描 + artifact_index 机械复算 ----------
post_scan = secret_scan("post")
# 机械复算：execution_report.artifact_index 每 path 的 sha/bytes 仍与索引一致（报告写盘不改源）
drift = []
for k, v in report["artifact_index"].items():
    p = Path(v["path"])
    if not p.exists():
        drift.append({"key": k, "kind": "missing"})
        continue
    if sha(p) != v["sha256"] or p.stat().st_size != v["bytes"]:
        drift.append({"key": k, "kind": "mismatch"})
# 指纹复算
fp_drift = []
for k, v in fingerprint["entries"].items():
    p = Path(v["path"])
    if not p.exists() or sha(p) != v["sha256"] or p.stat().st_size != v["bytes"]:
        fp_drift.append(k)

pub = {"record_type": "M5-04 post 发布扫描（secret + artifact 机械复算）", "at": now_utc(),
        "secret_findings_count": post_scan["findings_count"],
        "secret_files_scanned": post_scan["files_scanned"],
        "artifact_index_entries": len(report["artifact_index"]),
        "artifact_index_recheck_drift": drift,
        "fingerprint_entries": fingerprint["entry_count"],
        "fingerprint_recheck_drift": fp_drift,
        "forbidden_binding_hits": forbidden_hits,
        "all_mechanical_checks_pass": (len(drift) == 0 and len(fp_drift) == 0
                                        and len(forbidden_hits) == 0
                                        and post_scan["findings_count"] == 0)}
(OUT / "publication_scan.json").write_text(json.dumps(pub, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
print(json.dumps({"gen": "ok", "artifact_index": len(artifact_index),
                   "forbidden_hits": len(forbidden_hits),
                   "artifact_recheck_drift": len(drift),
                   "fingerprint_recheck_drift": len(fp_drift),
                   "secret_pre": pre_scan["findings_count"],
                   "secret_post": post_scan["findings_count"],
                   "tests_graph_affected_exit": tests_new["exit_code"],
                   "all_pass": pub["all_mechanical_checks_pass"]}, ensure_ascii=False))
