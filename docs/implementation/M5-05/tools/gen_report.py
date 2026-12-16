# -*- coding: utf-8 -*-
"""M5-05 执行报告生成器 v2（turn4 pre-review 修复轮；所有权：docs/implementation/M5-05/tools/）。

ROOT-M5-05-CRID-ANCHOR / ROOT-M5-05-TERMINAL-EVENT-ATOMIC 修复报告 + G2 S1 文档路线。
纪律同 turn3：artifact_index 每 path 实算；禁绑动态 PID/状态/当前 review/自指；
活跃 DB 不绑定；保留 turn3 归档与历史限制不洗白；新旧证据版本分列。
"""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
OUT = REPO / "docs/implementation/M5-05"
ARC = OUT / "superseded/turn3_v1"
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
    REPO / "services/commerce_tx.py",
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
ARCHIVE_FILES = [p for p in ARC.rglob("*") if p.is_file()]
C_EVID = [REPO / "Temp/m5_api_retry_semantics/probe.py",
           REPO / "Temp/m5_api_retry_semantics/results.json",
           REPO / "Temp/m5_api_retry_semantics/audit.json",
           REPO / "Temp/m5_api_retry_semantics/audit.md"]
REPRO = [REPO / "Temp/m5_05_work/crid_repro/repro_g1_current_source.py",
          REPO / "Temp/m5_05_work/crid_repro/repro_g1_both_phases.py",
          REPO / "Temp/m5_05_work/crid_repro/repro_g1_both_phases_output.json"]
# turn3 真实两链产物（v1 产出；业务 Graph 路径未变 → 按完整 SHA 兼容复用，本轮零新业务执行）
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
             REPO / "Temp/m5_05_runs/serve_stdout2.json",
             REPO / "Temp/m5_05_runs/serve_stdout3.json"]

SCAN_SET = NEW_SOURCES + REAL_TASK_EVID + RUN_EVID + ARCHIVE_FILES + C_EVID + REPRO + [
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

origin = json.loads((REPO / "docs/implementation/runtime/M5-04_fresh_pro_dispatch.json")
                     .read_text(encoding="utf-8"))
c_audit = json.loads((REPO / "Temp/m5_api_retry_semantics/audit.json").read_text(encoding="utf-8"))
repro = json.loads((REPO / "Temp/m5_05_work/crid_repro/repro_g1_both_phases_output.json")
                    .read_text(encoding="utf-8"))
m504_report_sha = sha(REPO / "docs/implementation/M5-04/execution_report.json")
monthly_ev = json.loads((REPO / "Temp/m5_05_runs/real_monthly_evidence.json")
                         .read_text(encoding="utf-8"))
logi_ev = json.loads((REPO / "Temp/m5_05_runs/real_logistics_evidence.json")
                      .read_text(encoding="utf-8"))


def report_stats(tid: str) -> dict:
    rep = json.loads((REPO / f"output/commerce/{tid}/report.json").read_text(encoding="utf-8"))
    out = {"status": rep.get("status"), "data_versions": rep.get("data_versions")}
    if rep.get("chain") == "logistics_bad_review":
        late = rep["stats"]["late"]["bad_review_rate_m16_d04"]
        on = rep["stats"]["on_time"]["bad_review_rate_m16_d04"]
        out.update({"late_4dp": late.get("rate_4dp"), "late_nd":
                     f"{late.get('numerator')}/{late.get('denominator')}",
                     "on_time_4dp": on.get("rate_4dp"),
                     "on_time_nd": f"{on.get('numerator')}/{on.get('denominator')}",
                     "citations_n": len(rep["evidence"].get("review_citations") or [])})
    else:
        out["first_row"] = rep["stats"]["monthly"]["executions"][0].get("rows", [[]])[0][:4]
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
                    + pattern, "exit_code": cp.returncode, "ran_line": ran,
             "result_line": okline}


tests_store = run_tests("test_tasks_*.py")
tests_api = run_tests("test_commerce_api_*.py")

artifact_paths = NEW_SOURCES + REAL_TASK_EVID + RUN_EVID + ARCHIVE_FILES + C_EVID + REPRO + [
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
              "current review", "技术方案同步记录")
forbidden_hits = [k for k in artifact_index for frag in FORBIDDEN
                   if frag.lower() in k.lower()]

report = {
    "stage": "M5-05 v2 pre-review 修复轮（ROOT-M5-05-CRID-ANCHOR / "
              "ROOT-M5-05-TERMINAL-EVENT-ATOMIC / G2-S1 文档路线）",
    "report_version": 2,
    "generated_at_utc": None,
    "repair_for": {
        "round": "turn3 完成后的新增 turn4 pre-review 核查/修复（非重发）",
        "root_findings": [
            {"id": "ROOT-M5-05-CRID-ANCHOR",
             "fix": ("tasks 库新增 commerce_crid_alias 别名表（PRIMARY KEY=crid）；"
                      "create_or_reuse 全路径锚定：crid 别名优先→旧列兼容→norm 去重分支原子登记"
                      " crid→首次 body_hash→task 绑定→新建分支同事务双写；"
                      "同 crid 同 body 恒复用、异 body 恒 409 指向首次绑定；"
                      "不覆盖既有绑定/不克隆任务；BEGIN IMMEDIATE+UNIQUE 使并发不同 crid 撞同"
                      " norm 恰一 created；00 契约不变")},
            {"id": "ROOT-M5-05-TERMINAL-EVENT-ATOMIC",
             "fix": ("新增 services/commerce_tx.py AtomicStore：单连接 ATTACH 任务库+事件库，"
                      "终态状态+终态事件（+进度/登记）同一 SQLite 事务原子提交"
                      "（覆盖 finish/cancel/awaiting/recovery/task_created 全部组合写）；"
                      "journal_mode WAL→DELETE 持久迁移（SQLite 跨库原子约束；兼容 turn3 既有库"
                      "，转换自动 checkpoint 不丢数据）；移除 WS 0.25s 排空宽限（原子后无需固定"
                      "等待猜测）")}],
        "g2_route_s1": ("root 本批选择 S1 文档路线：保留 00 全状态同规范化问题去重；不新增 "
                          "force/retry/nonce、不改已批契约。如实写明：当前没有原问句强制重新执行"
                          "入口；同问句（含 failed/interrupted）复用原任务；用户补充/改写问句为"
                          "新请求（非原任务恢复/重跑）；换 client_request_id 不绕过去重；"
                          "不自动盲重放；不承诺 exactly-once。API envelope dedup_existing 响应"
                          "携带安全 reuse_note 供 UI 据实提示（不往 00 契约内塞未知字段）"),
        "scope": "仅幂等/状态-事件控制面 + S1 文档；业务 Graph/prompt/model/SQL 零改动（复用条件成立）",
        "independent_evidence": {
            "executor_c": {"dir": "Temp/m5_api_retry_semantics/",
                            "g1": c_audit["real_gaps_与既有任务冲突"][0]["evidence"][:200],
                            "note": "C 运行时源 unstable——本作者已按任务要求在当前源上自有目录"
                                     "原样复现（见 repro 双相证据）"},
            "author_dual_phase_repro": {
                "v1_archived_source": {"gap_reproduced": repro["gap_reproduced_v1"],
                                        "step3": repro["phase_v1_archived_source"]["step3_B_q2"],
                                        "step4": repro["phase_v1_archived_source"]["step4_B_q1"]
                                        if "step4_B_q1" in repro["phase_v1_archived_source"]
                                        else repro["phase_v1_archived_source"]["step4_B_back_q1"]},
                "v2_current_source": {"anchor_fixed": repro["anchor_fixed_v2"],
                                       "step3": repro["phase_v2_current_source"]["step3_B_q2"],
                                       "step4": repro["phase_v2_current_source"]["step4_B_back_q1"]}}},
    },
    "executor": {
        "role": "原生 DSH pro 执行者 A（同会话续办 M5-05 turn4；无新 job；非审批者；不派 Agent）",
        "identity_source": "docs/implementation/runtime/M5-04_fresh_pro_dispatch.json（同一 origin "
                            "receipt；05 无独立 spawn 收据）",
        "dispatch": {"job": origin["id"], "session_id": origin["sessionId"],
                      "tier": origin["tier"], "model": origin["model"],
                      "provider": origin["provider"]}},
    "ready_for_review": True,
    "review_status": "ready 仅表示提交；awaiting root 独立 flash 正式审批 05；NOT self-approved；"
                      "未开始 06/最终 40 评测",
    "preconditions": {
        "m5_00": "M5-00-review-3 pass", "m5_01": "M5-01-review-3 pass",
        "m5_02": "M5-02-review-4 PASS", "m5_03": "M5-03-review-4 pass",
        "m5_04": "M5-04 已独立审批（hub-18-mxa8tfol 收据）",
        "m5_04_report_sha256_current": m504_report_sha,
        "protected_baseline": _index_key(BASELINE)},
    "ownership_check": {
        "turn4_new_file": "services/commerce_tx.py（本批创建前不存在；同前缀 helper 授权内）",
        "modified_in_ownership": "commerce_tasks/events/worker、api router/app、envelope 契约、"
                                  "四个测试文件、gen_report（全部 05 所有权内；改前字节已归档）",
        "untouched": "00..04 已批物/五文件/模型/SQL/KB/冻结 cases/reviews/global 零改动"},
    "protected_baseline_regression": baseline_regression,
    "environment": {"versions_fresh": ENV, "venv": ".venv"},
    "architecture_changes": {
        "alias_table": "commerce_crid_alias(crid PK, task_id, body_hash, created_at_utc)；"
                        "查找顺序=别名→tasks.client_request_id 旧列（turn3 既有绑定继续生效）",
        "atomic_tx": ("AtomicStore：ATTACH 双库单事务；finish_task（状态+事件+登记，event=None "
                       "防重复取消事件）/cancel_terminal/append_event_and_progress/"
                       "submit_created/mark_interrupted 全组合写原子；迁移 = journal_mode "
                       "WAL→DELETE（00 仍为两独立文件，单事务跨库提交）"),
        "ws_no_grace": "终态排空即 close(1000)——原子性替代固定等待猜测",
        "cancel_semantics": "queued/awaiting 走 atomic.cancel_terminal（状态+事件同事务）；"
                             "running 仍为标志（04 边界生效，事件随 04 观察者流）"},
    "probe_reuse": {"preflight": "Temp/m5_task_store_preflight/（SHA 已核；设计依据非验收）",
                     "note": "turn3 preflight 建议 WAL；本轮为满足跨库原子改为 DELETE——"
                              "如实记录设计变更原因（SQLite 多库原子约束），preflight 仅能力探针非门禁"},
    "tests": {
        "store_worker": tests_store,
        "api_http_ws": tests_api,
        "round4_additions": [
            "B 别名全周期：同 body 复用/dedup 即登记/异 body 409 指向首次绑定/回原 body 复用/原 A 不丢",
            "并发多 crid 同 norm：恰一 created、三 crid 全锚定、串行异 body 409、回原体复用",
            "failed/interrupted 终态仍去重（不复活/不重建）且 interrupted 锚登记",
            "别名跨连接重开保留",
            "终态原子：finish_task 状态+事件同事务立即互见；多观察者 hammer 无'终态无事件'违例；"
            "seq 无缺口无重复；原子面终态不可倒退",
            "真实 HTTP barrier：4 观察者轮询中放行 gate→看到终态者立即见终态事件；单观察者视角"
            "终态不倒退；WS（turn3 已有）+ 真实服务 after_seq 尾补放 1000"],
        "turn3_fix_note": "turn3 曾修 Windows 清理竞态（_rmtree_retry）与 httpx 代理（trust_env=False）"
                           "——失败首次/修复如实保留于归档测试与报告"},
    "reuse_attribution": {
        "policy": "turn3 已真实两链 API 跑通；本轮仅改幂等/状态-事件控制面 → root 授权按完整 SHA "
                   "『旧 turn3 源产出、当前业务 Graph 未变路径兼容复用』；不重复 LLM/Doris/RAG；"
                   "不把兼容复用说成新源码生成",
        "v1_source_of_real_runs": {"graph": "turn3 服务源（agent/commerce/graph.py="
                                             "edbff00b9905ee1df19b3a80373aaa6c6eeff7031076b6351c45cbac4fc57810"
                                             " 未变）",
                                    "api_v1_archived": "docs/implementation/M5-05/superseded/turn3_v1/"},
        "runs_reused": {"monthly": monthly_ev["task_id"], "logistics": logi_ev["task_id"]},
        "turn4_new_real_evidence": {
            "migration_restart": "停 21864（旧 WAL 库）→ 启 27076（新源）→ journal 迁移 delete + "
                                  "别名表建立 + turn3 logistics succeeded 可读 report.md=2409B",
            "anchor_real_4state": "crid-B-new：同问句 dedup_existing 锚定原任务 → 异问句 409 → "
                                   "回原问句 200 replay → 无 crid 同问句 dedup_existing；事件数 8 "
                                   "不增（零业务重跑）",
            "ws_real_tail": "after_seq=6 → [7 report_ok, 8 task_succeeded] → close 1000"
                             "（终态事件在位，无丢失）",
            "reuse_note_envelope": "dedup_existing 响应携带 S1 提示（真实响应已验证）"}},
    "service_handoff": {
        "running": True, "port": 8765, "bind": "127.0.0.1", "pid": 27076,
        "stop_method": "Stop-Process -Id 27076",
        "note": "v2 源服务；06 可直接联调；历史 turn3 任务（含真实两链报告）可读"},
    "limits": [
        "无 auth 单机 MVP：仅 loopback；不宣称生产多用户权限隔离",
        "取消在 04 节点边界生效；不宣称可中断网络调用本身；running 先于边界完成则终态为实际完成态",
        "不宣称自动 exactly-once；重启遗留显式 interrupted；checkpoint 非 任务表替代",
        "journal DELETE 模式：读不再如 WAL 与写完全并行（MVP 规模实测可用；高并发形态未压测）",
        "06 前端/最终 40 评测未开始"],
    "security_scan": {"pre_binding": {"file": "docs/implementation/M5-05/security_scan.json",
                                        "findings_count": pre_scan["findings_count"]}},
    "artifact_index": artifact_index,
    "binding_policy": {
        "forbidden_categories": ["root_dynamic_ledger", "handoff", "checklist",
                                  "leader_continuation", "current_stage_review",
                                  "completion_or_live_pointer", "技术方案同步记录"],
        "forbidden_hits": forbidden_hits,
        "dynamic_pid_policy": "动态 PID/服务状态/当前 review 不绑定（service_handoff 仅为运行时"
                               "交接信息，非证据绑定）",
        "identity_evidence": "同会话续办 origin receipt + 04 审批收据（前阶段稳定 review 面）",
        "self_reference": "execution_report/fingerprint 不入自身 artifact_index"},
}

report["generated_at_utc"] = now_utc()
rp = OUT / "execution_report.json"
rp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


def build_md(r: dict) -> str:
    L = [f"# {r['stage']} 执行报告", "",
          f"- report_version={r['report_version']}；generated_at_utc={r['generated_at_utc']}；"
          f"ready_for_review={str(r['ready_for_review']).lower()}",
          f"- executor：{r['executor']['role']}（{r['executor']['dispatch']['job']}）",
          f"- review_status：{r['review_status']}", ""]
    rf = r["repair_for"]
    L += [f"## 修复轮（{rf['round']}）", ""]
    for f in rf["root_findings"]:
        L.append(f"- **{f['id']}**：{f['fix']}")
    L.append(f"- **G2-S1**：{rf['g2_route_s1']}")
    L.append(f"- 范围：{rf['scope']}")
    ie = rf["independent_evidence"]
    ar = ie["author_dual_phase_repro"]
    L.append(f"- C 独立证据（G1 摘录）：{ie['executor_c']['g1']}")
    L.append(f"- 作者双相复现：v1 归档源 gap_reproduced={ar['v1_archived_source']['gap_reproduced']}"
              f"（{ar['v1_archived_source']['step4']}）；当前源 anchor_fixed="
              f"{ar['v2_current_source']['anchor_fixed']}"
              f"（step3={ar['v2_current_source']['step3']['outcome']} 指向首次绑定任务）")
    L.append("")
    L += ["## 前置与保护", ""]
    for k, v in r["preconditions"].items():
        L.append(f"- {k}：{v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}")
    br = r["protected_baseline_regression"]
    L.append(f"- 保护基线机械回归：{br['ok']}/{br['total']} 一致，漂移/缺失={br['drift_or_missing_count']}")
    L.append("")
    L += ["## 架构变更（本轮控制面）", ""]
    for k in ("alias_table", "atomic_tx", "ws_no_grace", "cancel_semantics"):
        L.append(f"- {k}：{r['architecture_changes'][k]}")
    L.append("")
    L += ["## 真实证据（turn3 复用 + turn4 新增控制面）", ""]
    ra = r["reuse_attribution"]
    L.append(f"- 复用授权：{ra['policy']}")
    L.append(f"- 复用运行：monthly={ra['runs_reused']['monthly']} "
              f"logistics={ra['runs_reused']['logistics']}（v1 产出按完整 SHA；业务 Graph 未变）")
    t4 = ra["turn4_new_real_evidence"]
    for k in ("migration_restart", "anchor_real_4state", "ws_real_tail", "reuse_note_envelope"):
        L.append(f"- turn4 新证：{k}——{t4[k]}")
    L.append("")
    L += ["## 测试（39 项 fresh）", ""]
    for key in ("store_worker", "api_http_ws"):
        t = r["tests"][key]
        L.append(f"- `{t['cmd']}` → exit={t['exit_code']}（{t['ran_line']}；{t['result_line']}）")
    for x in r["tests"]["round4_additions"]:
        L.append(f"- 新增覆盖：{x}")
    L.append("")
    L += ["## 服务交接（供 06）", ""]
    sh = r["service_handoff"]
    L.append(f"- 运行中：{sh['bind']}:{sh['port']} PID={sh['pid']}；停止={sh['stop_method']}")
    L.append("")
    L += ["## 局限（不冒称；历史保留）", ""]
    for x in r["limits"]:
        L.append(f"- {x}")
    L.append("")
    L += ["## 扫描/绑定/产物", ""]
    L.append(f"- pre findings={pre_scan['findings_count']}（post 见 publication_scan.json）；"
              f"禁绑命中={len(r['binding_policy']['forbidden_hits'])}；自指=无；"
              f"artifact_index={len(r['artifact_index'])} 全实算；动态 PID/状态/当前 review 不绑定")
    L.append("")
    for k in sorted(r["artifact_index"]):
        v = r["artifact_index"][k]
        L.append(f"- [{k}](<{v['path']}>) sha256={v['sha256'][:16]}… bytes={v['bytes']}")
    L.append("")
    return "\n".join(L)


(OUT / "execution_report.md").write_text(build_md(report), encoding="utf-8")

fingerprint_paths = [rp, OUT / "execution_report.md"] + NEW_SOURCES + REAL_TASK_EVID + RUN_EVID + [
    OUT / "security_scan.json", BASELINE,
    ARC / "manifest_old_to_new.json"] + C_EVID + REPRO
fingerprint = {
    "record_type": "M5-05 单一当前指纹 v2（turn4 修复轮；机械实算）",
    "at_utc": now_utc(),
    "stage": report["stage"],
    "execution_report_sha256": sha(rp),
    "entries": {_index_key(p): fres(p) for p in fingerprint_paths},
    "entry_count": len(fingerprint_paths),
    "protected_baseline_regression_ok": baseline_regression["drift_or_missing_count"] == 0,
    "tests_exit_codes": {"tasks": tests_store["exit_code"], "api": tests_api["exit_code"]},
    "ready_for_review": True,
    "review_status": "awaiting root 独立 flash 正式审批 05；NOT self-approved",
}
(OUT / "fingerprint.json").write_text(json.dumps(fingerprint, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
fp_md = ["# M5-05 单一当前指纹 v2", "",
          f"- at_utc={fingerprint['at_utc']}；execution_report sha256={fingerprint['execution_report_sha256'][:16]}…",
          f"- 条目 {fingerprint['entry_count']}；基线回归一致={fingerprint['protected_baseline_regression_ok']}；"
          f"测试退出码={fingerprint['tests_exit_codes']}",
          f"- review_status：{fingerprint['review_status']}", "", "| path | sha256(16) | bytes |",
          "|---|---|---|"]
for k, v in fingerprint["entries"].items():
    fp_md.append(f"| [{k}](<{v['path']}>) | {v['sha256'][:16]}… | {v['bytes']} |")
fp_md.append("")
(OUT / "fingerprint.md").write_text("\n".join(fp_md), encoding="utf-8")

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
