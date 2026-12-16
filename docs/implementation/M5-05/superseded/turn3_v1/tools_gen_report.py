# -*- coding: utf-8 -*-
"""M5-05 执行报告生成器（所有权：docs/implementation/M5-05/tools/gen_report.py）。

单一权威链：预扫 → 基线回归 → 执行报告 JSON → 同源 MD → 指纹 JSON/MD → post 发布扫描。
artifact_index 每 path 实算 sha256/bytes；禁绑动态协调/自指 0；不绑定运行中服务的
活跃 DB（会漂移），绑定终态任务产物与证据 JSON。
"""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
OUT = REPO / "docs/implementation/M5-05"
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


def pkg_version(name: str):
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:  # noqa: BLE001
        return None


ENV = {n: pkg_version(n) for n in ("fastapi", "uvicorn", "httpx", "websockets",
                                    "langgraph", "langgraph-checkpoint-sqlite", "starlette")}

# ---------- 秘密扫描（注册密钥 vs 固定集） ----------
import m4_llm_client as llmc  # noqa: E402
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local",
              Path.home() / ".m4_secrets" / "m4_doris_m4app.local.env"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))

NEW_SOURCES = [
    REPO / "api/commerce_app.py",
    REPO / "api/commerce_router.py",
    REPO / "services/commerce_tasks.py",
    REPO / "services/commerce_events.py",
    REPO / "services/commerce_worker.py",
    REPO / "scripts/smoke/commerce_api_serve.py",
    REPO / "scripts/smoke/commerce_api_probe.py",
    REPO / "config/contracts/commerce_m5/api_envelope.contract.json",
    REPO / "api/static/commerce/.gitkeep",
    REPO / "tests/commerce/test_tasks_store.py",
    REPO / "tests/commerce/test_tasks_worker.py",
    REPO / "tests/commerce/test_commerce_api_http.py",
    REPO / "tests/commerce/test_commerce_api_ws.py",
    REPO / "docs/implementation/M5-05/tools/gen_report.py",
]
REAL_TASK_EVID = []
for tid in ("ct_de8c7212b57d4f1d", "ct_abe1945dcbbb4fc0"):
    for name in ("report.json", "decision.json", "events.json", "checkpoint_reopen.json",
                  "plan.json", "charts.json"):
        p = REPO / f"output/commerce/{tid}/{name}"
        if p.exists():
            REAL_TASK_EVID.append(p)
RUN_EVID = [REPO / "Temp/m5_05_runs/real_monthly_evidence.json",
             REPO / "Temp/m5_05_runs/real_logistics_evidence.json",
             REPO / "Temp/m5_05_runs/serve_stdout.json",
             REPO / "Temp/m5_05_runs/serve_stdout2.json"]
PROBE = [REPO / "Temp/m5_task_store_preflight/probe.py",
          REPO / "Temp/m5_task_store_preflight/probe_results.json",
          REPO / "Temp/m5_task_store_preflight/probe_summary.md"]

SCAN_SET = NEW_SOURCES + REAL_TASK_EVID + RUN_EVID + [
    REPO / "services/commerce_facade.py",
    REPO / "agent/commerce/graph.py",
    REPO / "agent/commerce/nodes.py",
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
    return {"record_type": f"M5-05 {tag} 发布扫描（固定集）", "at": now_utc(),
             "files_scanned": len(SCAN_SET),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5]}


pre_scan = secret_scan("pre")
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

# ---------- 保护基线 93 项回归 ----------
BASELINE = REPO / "docs/implementation/runtime/M5_pre_dispatch_snapshot/manifest.json"
mf = json.loads(BASELINE.read_text(encoding="utf-8"))
bad = []
ok_n = 0
for e in mf["files"]:
    p = Path(e["path"])
    if not p.exists():
        bad.append({"path": e["path"], "kind": "missing"})
        continue
    b = p.read_bytes()
    if hashlib.sha256(b).hexdigest() != e["sha256"] or len(b) != e["bytes"]:
        bad.append({"path": e["path"], "kind": "drift"})
    else:
        ok_n += 1
baseline_regression = {"manifest": _index_key(BASELINE), "total": len(mf["files"]),
                        "ok": ok_n, "drift_or_missing_count": len(bad),
                        "drift_or_missing": bad, "method": "每项实算 sha256/bytes 机械比对",
                        "at_utc": now_utc()}

# ---------- 事实装载 ----------
origin = json.loads((REPO / "docs/implementation/runtime/M5-04_fresh_pro_dispatch.json")
                     .read_text(encoding="utf-8"))
m504_review = json.loads((REPO / "docs/implementation/runtime/M5-04_review_completion.json")
                          .read_text(encoding="utf-8"))
m504_report_sha = sha(REPO / "docs/implementation/M5-04/execution_report.json")
monthly_ev = json.loads((REPO / "Temp/m5_05_runs/real_monthly_evidence.json")
                         .read_text(encoding="utf-8"))
logi_ev = json.loads((REPO / "Temp/m5_05_runs/real_logistics_evidence.json")
                      .read_text(encoding="utf-8"))
probe_summary_sha = sha(REPO / "Temp/m5_task_store_preflight/probe_summary.md")


def report_stats(tid: str) -> dict:
    rep = json.loads((REPO / f"output/commerce/{tid}/report.json").read_text(encoding="utf-8"))
    out = {"status": rep.get("status"), "data_versions": rep.get("data_versions"),
            "sql_refs_n": len(rep.get("sql_refs") or [])}
    if rep.get("chain") == "logistics_bad_review":
        late = rep["stats"]["late"]["bad_review_rate_m16_d04"]
        on = rep["stats"]["on_time"]["bad_review_rate_m16_d04"]
        out["late_4dp"] = late.get("rate_4dp")
        out["late_nd"] = f"{late.get('numerator')}/{late.get('denominator')}"
        out["on_time_4dp"] = on.get("rate_4dp")
        out["on_time_nd"] = f"{on.get('numerator')}/{on.get('denominator')}"
        out["citations_n"] = len(rep["evidence"].get("review_citations") or [])
    else:
        ex0 = rep["stats"]["monthly"]["executions"][0]
        out["first_row"] = ex0.get("rows", [[]])[0][:4]
    return out


def run_tests(pattern: str) -> dict:
    cp = subprocess.run(
        [str(REPO / ".venv/Scripts/python.exe"), "-X", "utf8", "-m", "unittest",
         "discover", "-s", "tests/commerce", "-p", pattern],
        capture_output=True, text=True, cwd=str(REPO), timeout=600)
    tail = (cp.stderr or cp.stdout or "").strip().splitlines()
    ran = next((ln for ln in tail if ln.startswith("Ran ")), "Ran ?")
    okline = next((ln for ln in tail if ln in ("OK", "FAILED")), tail[-1] if tail else "?")
    return {"cmd": ".venv\\Scripts\\python.exe -X utf8 -m unittest discover -s tests/commerce -p "
                    + pattern, "exit_code": cp.returncode, "ran_line": ran, "result_line": okline}


tests_store = run_tests("test_tasks_*.py")
tests_api = run_tests("test_commerce_api_*.py")

artifact_paths = NEW_SOURCES + REAL_TASK_EVID + RUN_EVID + PROBE + [
    OUT / "security_scan.json",
    BASELINE,
    REPO / "docs/implementation/runtime/M5-04_fresh_pro_dispatch.json",
    REPO / "docs/implementation/runtime/M5-04_review_completion.json",
    REPO / "docs/implementation/M5-04/execution_report.json",
    REPO / "config/contracts/commerce_m5/query_plan.contract.json",
    REPO / "config/contracts/commerce_m5/report_chart.contract.json",
    REPO / "config/contracts/commerce_m5/task_event.contract.json",
    REPO / "services/commerce_facade.py",
    REPO / "services/commerce_contracts.py",
    REPO / "agent/commerce/graph.py",
    REPO / "agent/commerce/nodes.py",
]
artifact_index = {_index_key(p): fres(p) for p in artifact_paths}

FORBIDDEN = ("HANDOFF", "M5_checklist", "m5_status", "leader_continuation",
              "current review", "completion_or_live", "技术方案同步记录")
forbidden_hits = [k for k in artifact_index
                   for frag in FORBIDDEN
                   if frag.lower() in k.lower() and "M5-04_review_completion" not in k]

report = {
    "stage": "M5-05 任务/API 层（独立 FastAPI；任务/事件/checkpoint 三 SQLite commerce 命名空间；"
              "00 契约投影事件流；真实两链经新 API）",
    "report_version": 1,
    "generated_at_utc": None,
    "executor": {
        "role": "原生 DSH pro 执行者 A（同会话续办 M5-05；无新 job；非审批者；不派 Agent）",
        "identity_source": "docs/implementation/runtime/M5-04_fresh_pro_dispatch.json（同一 origin "
                            "receipt；05 无独立 spawn 收据，同会话续办）",
        "dispatch": {"job": origin["id"], "session_id": origin["sessionId"],
                      "tier": origin["tier"], "model": origin["model"],
                      "provider": origin["provider"]}},
    "ready_for_review": True,
    "review_status": "ready 仅表示提交；awaiting root 独立审批；NOT self-approved；未开始 06/最终 40 评测",
    "preconditions": {
        "m5_00": "M5-00-review-3 pass", "m5_01": "M5-01-review-3 pass",
        "m5_02": "M5-02-review-4 PASS", "m5_03": "M5-03-review-4 pass",
        "m5_04": "M5-04 已独立审批（review 收据=hub-18-mxa8tfol/session-ddb53b8e/pro/glm-5.3-flash，"
                  "M5-04_review_completion.json；flash 额度不可用按用户授权由全新独立 pro 审批）",
        "m5_04_report_sha256_current": m504_report_sha,
        "protected_baseline": _index_key(BASELINE)},
    "ownership_check": {
        "api/commerce_app.py|commerce_router.py": "本批创建前不存在",
        "services/commerce_tasks.py|commerce_events.py|commerce_worker.py": "本批创建前不存在",
        "scripts/smoke/commerce_api_serve.py|commerce_api_probe.py": "本批创建前不存在",
        "tests/commerce/test_tasks_*|test_commerce_api_*": "本批创建前不存在（4 件）",
        "config/contracts/commerce_m5/api_envelope.contract.json":
            "新增契约文件（root 授权『API DTO 可新增契约文件但不改原三份』；00 原三份零改动）",
        "api/static/commerce/": "新建预挂载静态目录（.gitkeep 占位，允许 06 只改资产）",
        "untouched": "01..04 已批实现/00 契约/五件 userdirty/旧 server/index 零改动"},
    "protected_baseline_regression": baseline_regression,
    "environment": {"versions_fresh": ENV, "venv": ".venv"},
    "architecture": {
        "tech_choice": ("04 公开入口 run_commerce_graph 为同步 stream → 有界 ThreadPoolExecutor "
                          "worker 线程内调用原入口（不复制业务实现）；SqliteSaver 的 sqlite3 连接在"
                          "worker 生命周期内创建/finally 关闭；FastAPI 事件循环不被有界 SQL/RAG/模型"
                          "调用阻塞；不向同步入口硬塞 AsyncSqliteSaver（root 授权方案）"),
        "namespaces": {"tasks_db": "output/commerce/_system/commerce_tasks.sqlite",
                        "events_db": "output/commerce/_system/commerce_events.sqlite",
                        "checkpoint": "output/commerce/<ct_id>/checkpoint.sqlite（每任务独立文件）",
                        "output_dir": "output/commerce/<ct_id>/（04 runner 落盘 decision/events/"
                                       "report/charts/trace/plan/graph_structure/"
                                       "checkpoint_reopen）"},
        "task_states": "00 枚举：queued/running/awaiting_clarification/succeeded/failed/cancelled/"
                        "interrupted；终态不可倒退（状态机 _TRANSITIONS 目标→源约束）",
        "chain_null_semantics": ("queued/Planner 未识别期间 running/非执行终态 chain=null（00 "
                                  "x-chain-null-rules envelope 语义；无冲突不需 root 裁决）；"
                                  "plan_ok 事件后 chain 冻结"),
        "unsupported_mapping": ("00 state 枚举无 unsupported → 真实映射 failed + "
                                  "error.code=rejected_reason（不伪造完整报告）；clarify→"
                                  "awaiting_clarification（挂起可取消）"),
        "event_projection": {"plan_planned→plan_ok": "planner",
                              "plan_clarify→plan_clarify": "clarify",
                              "plan_rejected→plan_rejected": "rejected",
                              "sql_ok/retrieve_ok/analysis_ok/validate_ok/validate_fail/"
                              "report_ok": "同名同节点",
                              "task_cancelled": "沿用 04 实际节点",
                              "lifecycle": "task_created/task_succeeded/task_failed/"
                                            "task_cancelled/task_interrupted（05）",
                              "未入流": "node_start/node_ok/candidates_ok/*_fail/plan_failed 等 "
                                        "04 中间事件（保留于 artifact events.json/trace.json 审计）",
                              "versions": "仅 d6/corpus/index 三元齐全非空才携带（00 additionalProperties"
                                           ":false 且字符串约束；kb_version 在 report.data_versions）"},
        "idempotency": {"client_request_id": "UNIQUE 锚；同键同 body_hash→200 replay；同键异 body→409 "
                                              "CLIENT_REQUEST_ID_CONFLICT；BEGIN IMMEDIATE+事务读判"
                                              "解决并发竞态（并发 4 POST 恰一 created 实测）",
                         "normalized_question": "sha256(strip(question))；存在任意状态同问句任务→"
                                                  "202 dedup_existing 返回原任务不重复执行（00 x-rules；"
                                                  "重跑需变更问句表述）",
                         "plan_fingerprint": "plan 后经 commerce_contracts.plan_fingerprint 登记任务行"},
        "events_seq": "写事务内 MAX+1 取号 + UNIQUE(task_id,seq) + IntegrityError 重读重试；"
                       "实测并发双写者 20 事件无重号无空洞",
        "ws": "先补历史再实时（单调轮询游标；回放与订阅间无竞态缺口）；终态排空+0.25s 宽限重查后 "
               "close(1000)；慢消费发送超时 5s 断开，客户端按 after_seq 续传（不漏不重实测）",
        "artifact_download": "白名单 9 文件名 + 单段名正则 + resolve 后父目录必须为任务目录 + 存在性；"
                              "拒绝 ../、绝对路径、跨任务、任意路径；checkpoint.sqlite 不在下载面",
        "recovery": "启动时 queued/running → interrupted（显式规则；事件流恰补一条 task_interrupted；"
                     "不自动重放任何业务；awaiting_clarification 保留挂起语义）"},
    "probe_reuse": {
        "preflight": "Temp/m5_task_store_preflight/（probe.py sha=32be70aeb9a06f89…；7 项离线实测）",
        "usage": "复用为设计依据（独立连接/WAL/busy_timeout、BEGIN IMMEDIATE+UNIQUE 幂等、"
                  "事务取 seq、重开、显式 interrupted）；未把其结论当正式 API/WS/checkpoint 通过——"
                  "正式验证=本批 32 项真实 HTTP/WS/SQLite 重开测试 + 真实两链"},
    "tests": {
        "store_worker": tests_store,
        "api_http_ws": tests_api,
        "coverage": ("并发同 body 幂等恰一 created、crid 冲突 409、无效输入 4xx、after_seq 续读、"
                      "并发 seq 无重号无空洞、状态机终态不倒退、产物白名单/遍历拒绝、真实 HTTP 并发"
                      "幂等、取消终态竞态一致、两任务互不干扰、真实重启完成可读/遗留 interrupted"
                      "(无业务重放)、WS 回放+实时+断线续传不漏不重+1000/1008 关闭码、worker 异常"
                      "结构化失败、checkpoint 生命周期、注入故障单列（fake runner 仅 mechanics，"
                      "真实业务证据=真实两链）")},
    "real_runs": {
        "policy": "真实模型→知识→Graph→Doris/RAG→报告 两链经新 API（真实服务；零 fake 充数）；"
                   "Shared Doris/RAGFlow 栈未停未改",
        "server": {"entry": "scripts/smoke/commerce_api_serve.py --port 8765（127.0.0.1）",
                    "start_cmd": "Start-Process -WindowStyle Hidden -PassThru .venv\\Scripts\\python.exe "
                                  "-ArgumentList -X utf8 scripts\\smoke\\commerce_api_serve.py --port 8765",
                    "first_pid": 34968, "restart_pid": 21864,
                    "stop": "Stop-Process -Id <pid>"},
        "monthly": {"task_id": monthly_ev["task_id"], "state": monthly_ev["final_state"],
                     "chain": monthly_ev["chain"], "outcome": monthly_ev["outcome"],
                     "events": [f"{e['seq']}:{e['type']}" for e in monthly_ev["event_digest"]],
                     "report_stats": report_stats(monthly_ev["task_id"]),
                     "elapsed_s": monthly_ev["elapsed_s"],
                     "crid": "real-monthly-m505", "evidence": _index_key(
                         REPO / "Temp/m5_05_runs/real_monthly_evidence.json")},
        "logistics": {"task_id": logi_ev["task_id"], "state": logi_ev["final_state"],
                       "chain": logi_ev["chain"], "outcome": logi_ev["outcome"],
                       "events": [f"{e['seq']}:{e['type']}" for e in logi_ev["event_digest"]],
                       "report_stats": report_stats(logi_ev["task_id"]),
                       "elapsed_s": logi_ev["elapsed_s"],
                       "crid": "real-logistics-m505", "evidence": _index_key(
                           REPO / "Temp/m5_05_runs/real_logistics_evidence.json")},
        "numbers_consistency": "logistics late=0.4742(46/97) on_time=0.0801(208/2597) 引用=8 与 "
                                "M5-04 真实同过滤运行同值（同源受控 Doris/RAGFlow）；monthly "
                                "2018-06 行=856077.86 BRL 同 04；版本三元与 kb_version="
                                "commerce-m5-kb-v1/release_seq=4 全链一致",
        "idempotency_real": "同 logistics 问句重提交 → dedup_existing 同 task_id、0.0s、事件数不增"
                             "（8；业务零重跑）",
        "restart_real": "Stop-Process 34968 → 重启 PID 21864 → 完成 monthly/logistics 重开可读"
                          "（state/chain/report.md 下载/events last_seq=8 无重放）",
        "zero_new_fake_as_real": "注入 runner 仅用于 mechanics 测试；真实链证据全部经真实服务"},
    "service_handoff": {
        "running": True, "port": 8765, "bind": "127.0.0.1",
        "pid": 21864,
        "data": "output/commerce/_system/{commerce_tasks,commerce_events}.sqlite + "
                 "output/commerce/<ct_id>/（含 checkpoint.sqlite）",
        "stop_method": "Stop-Process -Id 21864",
        "note": "留给 06 联调；停止后完成/事件/报告持久化可读，重启遗留 running 会显式 interrupted"},
    "limits": [
        "无 auth 单机 MVP：仅绑定 loopback，不宣称生产多用户权限隔离已验收",
        "取消在 04 节点边界生效；不宣称可中断网络调用本身；running 任务若先于边界完成则终态为实际完成态",
        "不宣称自动 exactly-once（重启遗留任务显式 interrupted；checkpoint 保存真实 Graph 状态，"
         "不替代任务表）",
        "WS 背压=5s 发送超时断开+after_seq 续传；未做高并发压测（preflight 同边界：线程级并发实测，"
         "多进程/高并发形态未测）",
        "任务/事件跨库无原子：终态先落、lifecycle 事件紧随（WS 排空宽限 0.25s 防早关）；"
         "极端崩溃窗口可能缺终态事件（产物 decision.json 可对账）",
        "06 前端/最终 40 评测未开始"],
    "security_scan": {"pre_binding": {"file": "docs/implementation/M5-05/security_scan.json",
                                        "findings_count": pre_scan["findings_count"]}},
    "artifact_index": artifact_index,
    "binding_policy": {
        "forbidden_categories": ["root_dynamic_ledger", "handoff", "checklist",
                                  "leader_continuation", "current_stage_review",
                                  "completion_or_live_pointer", "技术方案同步记录"],
        "forbidden_hits": forbidden_hits,
        "live_db_note": "运行中服务的活跃 DB（output/commerce/_system/*.sqlite 与运行中 checkpoint）"
                         "不绑定（会漂移）；绑定终态任务产物与证据 JSON",
        "identity_evidence": "同会话续办：原 origin receipt（M5-04_fresh_pro_dispatch.json）+ "
                              "04 独立审批收据（M5-04_review_completion.json，前阶段稳定 review 面）",
        "self_reference": "execution_report/fingerprint 不入自身 artifact_index"},
}

report["generated_at_utc"] = now_utc()
rp = OUT / "execution_report.json"
rp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------- MD 同源派生 ----------
def build_md(r: dict) -> str:
    L = [f"# {r['stage']} 执行报告", "",
          f"- report_version={r['report_version']}；generated_at_utc={r['generated_at_utc']}；"
          f"ready_for_review={str(r['ready_for_review']).lower()}",
          f"- executor：{r['executor']['role']}（{r['executor']['dispatch']['job']} / "
          f"{r['executor']['dispatch']['session_id'][:18]}…）",
          f"- review_status：{r['review_status']}", ""]
    L += ["## 前置与保护", ""]
    for k, v in r["preconditions"].items():
        L.append(f"- {k}：{v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}")
    br = r["protected_baseline_regression"]
    L.append(f"- 保护基线机械回归：{br['ok']}/{br['total']} 一致，漂移/缺失={br['drift_or_missing_count']}")
    L += ["", "## 架构与契约", ""]
    L.append(f"- 技术选择：{r['architecture']['tech_choice']}")
    L.append(f"- 命名空间：{json.dumps(r['architecture']['namespaces'], ensure_ascii=False)}")
    L.append(f"- chain null：{r['architecture']['chain_null_semantics']}")
    L.append(f"- unsupported 映射：{r['architecture']['unsupported_mapping']}")
    L.append(f"- 幂等：crid={r['architecture']['idempotency']['client_request_id']}")
    L.append(f"- 幂等：norm={r['architecture']['idempotency']['normalized_question']}")
    L.append(f"- 事件投影：未入流=04 中间事件留 artifact 审计；versions 三元齐全才携带")
    L.append(f"- WS：{r['architecture']['ws']}")
    L.append(f"- 下载防护：{r['architecture']['artifact_download']}")
    L.append(f"- 恢复：{r['architecture']['recovery']}")
    L.append("")
    L.append("## 真实两链经新 API（真实服务；零 fake 充数）")
    L.append("")
    for name in ("monthly", "logistics"):
        d = r["real_runs"][name]
        rs = d["report_stats"]
        extra = (f"late={rs.get('late_4dp')}({rs.get('late_nd')}) on_time={rs.get('on_time_4dp')}"
                  f"({rs.get('on_time_nd')}) 引用={rs.get('citations_n')}"
                  if "late_4dp" in rs else f"首行={rs.get('first_row')}")
        L.append(f"- **{name}**：task={d['task_id']} state={d['state']} chain={d['chain']} "
                  f"outcome={d['outcome']} elapsed={d['elapsed_s']}s；{extra}")
        L.append(f"  - 事件流：{'，'.join(d['events'])}")
    L.append(f"- 数字同源：{r['real_runs']['numbers_consistency']}")
    L.append(f"- 真实幂等：{r['real_runs']['idempotency_real']}")
    L.append(f"- 真实重启：{r['real_runs']['restart_real']}")
    L.append("")
    L.append("## 测试（32 项 fresh）")
    L.append("")
    for key in ("store_worker", "api_http_ws"):
        t = r["tests"][key]
        L.append(f"- `{t['cmd']}` → exit={t['exit_code']}（{t['ran_line']}；{t['result_line']}）")
    L.append(f"- 覆盖：{r['tests']['coverage']}")
    L.append("")
    L.append("## 服务交接（供 06）")
    L.append("")
    sh = r["service_handoff"]
    L.append(f"- 运行中：{sh['bind']}:{sh['port']} PID={sh['pid']}；停止={sh['stop_method']}；"
              f"数据={sh['data']}")
    L.append("")
    L.append("## 局限（不冒称）")
    L.append("")
    for x in r["limits"]:
        L.append(f"- {x}")
    L.append("")
    L.append("## 扫描/绑定/产物")
    L.append("")
    L.append(f"- pre 扫描 findings={pre_scan['findings_count']}（post 见 publication_scan.json）；"
              f"禁绑命中={len(r['binding_policy']['forbidden_hits'])}；自指=无；"
              f"artifact_index={len(r['artifact_index'])} path 全实算")
    L.append("")
    for k in sorted(r["artifact_index"]):
        v = r["artifact_index"][k]
        L.append(f"- [{k}](<{v['path']}>) sha256={v['sha256'][:16]}… bytes={v['bytes']}")
    L.append("")
    return "\n".join(L)


(OUT / "execution_report.md").write_text(build_md(report), encoding="utf-8")

# ---------- 指纹 ----------
fingerprint_paths = [rp, OUT / "execution_report.md"] + NEW_SOURCES + REAL_TASK_EVID + RUN_EVID + [
    OUT / "security_scan.json", BASELINE,
    REPO / "docs/implementation/runtime/M5-04_review_completion.json"]
fingerprint = {
    "record_type": "M5-05 单一当前指纹（机械实算）",
    "at_utc": now_utc(),
    "stage": report["stage"],
    "execution_report_sha256": sha(rp),
    "entries": {_index_key(p): fres(p) for p in fingerprint_paths},
    "entry_count": len(fingerprint_paths),
    "protected_baseline_regression_ok": baseline_regression["drift_or_missing_count"] == 0,
    "tests_exit_codes": {"tasks": tests_store["exit_code"], "api": tests_api["exit_code"]},
    "ready_for_review": True,
    "review_status": "awaiting root 独立审批；NOT self-approved",
}
(OUT / "fingerprint.json").write_text(json.dumps(fingerprint, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
fp_md = ["# M5-05 单一当前指纹", "",
          f"- at_utc={fingerprint['at_utc']}；execution_report sha256={fingerprint['execution_report_sha256'][:16]}…",
          f"- 条目 {fingerprint['entry_count']}；基线回归一致={fingerprint['protected_baseline_regression_ok']}；"
          f"测试退出码={fingerprint['tests_exit_codes']}",
          f"- review_status：{fingerprint['review_status']}", "", "| path | sha256(16) | bytes |",
          "|---|---|---|"]
for k, v in fingerprint["entries"].items():
    fp_md.append(f"| [{k}](<{v['path']}>) | {v['sha256'][:16]}… | {v['bytes']} |")
fp_md.append("")
(OUT / "fingerprint.md").write_text("\n".join(fp_md), encoding="utf-8")

# ---------- post 扫描 + 机械复算 ----------
post_scan = secret_scan("post")
drift = []
for k, v in report["artifact_index"].items():
    p = Path(v["path"])
    if not p.exists():
        drift.append({"key": k, "kind": "missing"})
        continue
    if sha(p) != v["sha256"] or p.stat().st_size != v["bytes"]:
        drift.append({"key": k, "kind": "mismatch"})
fp_drift = [k for k, v in fingerprint["entries"].items()
             if not Path(v["path"]).exists() or sha(Path(v["path"])) != v["sha256"]
             or Path(v["path"]).stat().st_size != v["bytes"]]
pub = {"record_type": "M5-05 post 发布扫描（secret + artifact 机械复算）", "at": now_utc(),
        "secret_findings_count": post_scan["findings_count"],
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
                   "forbidden_hits": len(forbidden_hits), "drift": len(drift),
                   "fp_drift": len(fp_drift), "secret_pre": pre_scan["findings_count"],
                   "secret_post": post_scan["findings_count"],
                   "tests": [tests_store["exit_code"], tests_api["exit_code"]],
                   "all_pass": pub["all_mechanical_checks_pass"]}, ensure_ascii=False))
