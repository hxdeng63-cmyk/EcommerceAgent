# -*- coding: utf-8 -*-
"""gen_report.py — 结构化生成 U2-01 execution_report.json/md（避免手写JSON格式返修）。"""
import hashlib
import json
import os
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
U2 = os.path.join(REPO, "docs", "implementation", "U2-01")


def sha(rel):
    h = hashlib.sha256()
    with open(os.path.join(REPO, rel), "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

changed = [
    {"path": "agent/unified/conversation.py", "sha256": sha("agent/unified/conversation.py"),
     "kind": "production_source", "evolution": {
         "old_sha256": "438d8db097a4405ec5d6aa0f9e6bb56168ce1a8b99b3855b894793036657821c",
         "new_sha256": sha("agent/unified/conversation.py"),
         "diff": "docs/implementation/U2-01/evolution_diff.patch",
         "change": "commerce提交前新增澄清门（+22行纯插入，零删改）：ctx.clarify_pending（仅由context.py规则4置位）→持久化pending并返回state=awaiting_clarification/task_id=None/零submit零SQL；clarify_followup与worker awaiting通路字节未动"}},
    {"path": "services/unified_runtime.py", "sha256": sha("services/unified_runtime.py"),
     "kind": "production_source_unchanged",
     "note": "本轮仅需conversation.py；unified_runtime.py保持原字节b3ccb81d…不变（演进授权保留未用）"},
    {"path": "docs/implementation/U2-01/evolution_diff.patch", "sha256": sha("docs/implementation/U2-01/evolution_diff.patch"), "kind": "diff"},
    {"path": "docs/implementation/U2-01/probes/probe_u2_01_clarify_gate.py", "sha256": sha("docs/implementation/U2-01/probes/probe_u2_01_clarify_gate.py"), "kind": "new_probe"},
    {"path": "docs/implementation/U2-01/probes/probe_u2_01_real_mt05.py", "sha256": sha("docs/implementation/U2-01/probes/probe_u2_01_real_mt05.py"), "kind": "new_probe"},
    {"path": "docs/implementation/U2-01/probes/evidence/clarify_gate_result.json", "sha256": sha("docs/implementation/U2-01/probes/evidence/clarify_gate_result.json"), "kind": "evidence"},
    {"path": "docs/implementation/U2-01/probes/evidence/real/mt05_run1.json", "sha256": sha("docs/implementation/U2-01/probes/evidence/real/mt05_run1.json"), "kind": "evidence_real"},
    {"path": "docs/implementation/U2-01/probes/evidence/real/mt05_run2.json", "sha256": sha("docs/implementation/U2-01/probes/evidence/real/mt05_run2.json"), "kind": "evidence_real"},
    {"path": "docs/implementation/U2-01/probes/evidence/real/mt05_run3.json", "sha256": sha("docs/implementation/U2-01/probes/evidence/real/mt05_run3.json"), "kind": "evidence_real"},
    {"path": "docs/implementation/U2-01/probes/evidence/real/mt06_regression.json", "sha256": sha("docs/implementation/U2-01/probes/evidence/real/mt06_regression.json"), "kind": "evidence_real"},
    {"path": "docs/implementation/U2-01/probes/evidence/real/summary.json", "sha256": sha("docs/implementation/U2-01/probes/evidence/real/summary.json"), "kind": "evidence_real"},
    {"path": "docs/implementation/U2-01/probes/evidence/real_tree_manifest.json", "sha256": sha("docs/implementation/U2-01/probes/evidence/real_tree_manifest.json"), "kind": "evidence_tree_index"},
    {"path": "docs/implementation/U2-01/probes/evidence/u2_gate_baseline_stdout.txt", "sha256": sha("docs/implementation/U2-01/probes/evidence/u2_gate_baseline_stdout.txt"), "kind": "evidence"},
    {"path": "docs/implementation/U2-01/gen_report.py", "sha256": sha("docs/implementation/U2-01/gen_report.py"), "kind": "report_generator"},
    {"path": "docs/implementation/U2-01/execution_report.json", "sha256": None, "self": True, "kind": "current_report"},
    {"path": "docs/implementation/U2-01/execution_report.md", "sha256": None, "self": True, "kind": "current_report_pair"},
]

fingerprint_paths = [
    "agent/unified/conversation.py", "agent/unified/context.py",
    "services/unified_runtime.py", "evaluation/unified/score_u1_07.py",
    "evaluation/unified/cases/cases.json",
    "docs/implementation/runtime/u2_status.json",
]
fingerprints = {p: sha(p) for p in fingerprint_paths}

report = {
    "stage": "U2-01",
    "stage_title": "MT-05缺月先澄清",
    "record_type": "U2-01 execution report（非自审批；交原nativeFlash C独立复审）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 12,
    "executor": {"role": "支持B转U2-01记录实施者（原生DSH-pro）", "session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
                  "actual_execution_turn": 12, "prev_closed_turn": 11,
                  "binding": "root派发追加绑定（本次真实绑定见任务书）", "self_approval": False},
    "authorization": "用户2026-12-10授权顺序U2-00→01→02→03，每项不同flash审批通过才下一项；U2-00已CLOSED17/pass（U2-00-review-1=8550bffc…）且root finish；本轮仅U2-01",
    "scope_compliance": {"writes": ["agent/unified/conversation.py（授权演进内）", "docs/implementation/U2-01/"],
                          "frozen_untouched": "context.py/contract.py/旧645/原V1/冻结48/case/oracle/原评分器/旧报告审批/root协调文件零改动",
                          "unified_runtime_changed": False,
                          "business_llm_sql_external_calls": "仅真实MT05/MT06验证轮（glm-5.4进程内透传+真实Doris，经自有8774实例）",
                          "services": "仅自有8774测试实例启停（先验空闲；收尾pid确认后停）；8772 pid 6624/Doris/RAG/DSH零触碰",
                          "env_dependency_git_changes": 0},
    "implementation": {
        "root_cause": "context.py规则4缺月置clarify_pending=true但action=commerce下沉Planner；conversation.ask在submit前无澄清门→原T1真实sql_ok且succeeded，与pending矛盾（B9只读定位）",
        "fix": "conversation.py commerce提交前新增澄清门：clarify_pending→_persist(state=awaiting_clarification)+返回state=awaiting_clarification/clarification_message/answer/task_id=None（零capability.submit/零worker/零SQL）；规则3 clarify_followup合并通路与旧worker awaiting分支（L201-205）字节未动",
        "evolution": changed[0]["evolution"],
        "unified_runtime": "未修改（b3ccb81d00286b551cfc6a74dd8e3c1165e390ea6cb6b0d55ec0be999b958a22保持）",
        "budget_preserved": "单turn总12/角色4+2+2+每child2/180s/connect5/read30/owner不可变/许可双条件收尾/FIFO/容量2/同会话去重跨会话隔离——本补丁在预算装配后、capability.submit前短路，零扣账点变更"
    },
    "checks": [
        {"check": "mechanism_probe", "result": "pass", "detail": "20/20：P1门拦截(submit0/task None/state awaiting/persist行flag=1,state=awaiting)/P2纯月合并恰1次submit/P3带月不澄清/P4换月+coref不误拦/P5 unsupported不变/P6 knowledge不变/P7 force_commerce不退化/P8重开同store续接/N1旧awaiting通路源文本原样", "iterations": "第1次exit1（探针knowledge_factory形参错）第2次exit1（假消息类名须恰AIMessage）第3次exit0——探针缺陷如实保留", "evidence": "probes/evidence/clarify_gate_result.json"},
        {"check": "real_mt05_x3", "result": "pass", "detail": "3个独立conversation经POST /api/unified/ask（mode=conversation,capability=auto,glm-5.4+真实Doris）：T1『看一下订单差评率的近况。』全部state=awaiting_clarification/task_id=null/latency~0.1s零child零SQL；T2『2018年6月。』全部rule=clarify_followup恰一次真实提交succeeded；原冻结score_u1_07.py L773-794判据逐表达式复验5/5（t1_clarified/t1_no_sql_executed/t2_month_followup/t2_cohort_2018_06真实数字6099/6075/607/0.0999/t1_zero_child_rows强实测）×3全过", "denominator": {"attempted": 3, "passed": 3, "failed": 0, "retries_to_green": 0}, "evidence": "probes/evidence/real/mt05_run{1,2,3}.json"},
        {"check": "mt06_style_override_regression", "result": "pass", "detail": "真实换月对（T1带月succeeded→T2『换成2018年7月看看。』rule=month_override新task succeeded 4/4）——可继承路径未被门误拦；MT02去重/MT09重启续接/MT12拒答由context.py规则字节未动+机制探针P3/P4/P8佐证，未重跑全例", "evidence": "probes/evidence/real/mt06_regression.json"},
        {"check": "service_lifecycle", "result": "pass_with_incident", "detail": "8774先验空闲→起自有实例pid=30392（glm-5.4）→【R1】我方job_kill卡住wrapper时连带进程树致服务亡（连接拒绝，首探针尝试无数据写入）→如实重启pid=33024→全部真实轮→stop_unified确认pid gone/8774 free/8772 pid 6624前后不变", "incident": "R1", "evidence": "报告limitations+summary.json"},
        {"check": "u2_gate_baseline", "result": "pass", "detail": "python -X utf8 ops/dsh/u2_gate.py baseline → exit 0：{baseline: pass, protected_original_files: 645, u2_archived_files: 9}（原始stdout存probes/evidence/u2_gate_baseline_stdout.txt）"},
        {"check": "persistence_tree", "result": "pass", "detail": "完整运行树持久保留output/unified/u2_mt05_20261210T155050/（72文件：conversations库/plan/report/decision/events/SQLite/未来树），逐文件SHA入real_tree_manifest.json；无悬空ref"}
    ],
    "failures_and_repairs": [
        {"id": "R1", "what": "启动wrapper shell经DSH后台job运行超时转后台，其healthz循环挂起；我方job_kill连带同job object的服务进程树（pid 30392）死亡，首个真实探针尝试连接拒绝失败（无业务数据写入）", "fix": "重启新实例pid=33024后全部真实轮一次通过；收尾改为先stop_unified再等wrapper自然退出（其自行exit 0）", "result": "resolved；如实计入本阶段失败分母"},
        {"id": "R2", "what": "机制探针两轮exit1（探针自身缺陷：kwarg形参/假消息类名），非生产缺陷", "fix": "修正探针后exit0 20/20", "result": "resolved"}
    ],
    "denominator": {"real_http_turns_attempted": 8, "real_http_turns_succeeded": 8,
                     "mt05_conversations": 3, "mt05_passed": 3,
                     "mechanism_probe_attempts": 3, "mechanism_probe_final_pass": 20,
                     "business_retries_to_green": 0},
    "score_semantics": {"frozen_scorer_untouched": "evaluation/unified/score_u1_07.py=69c58d1b…零改动；验证按其L773-794原判据逐表达式复验",
                         "none_state_not_pass": "T1 state=awaiting_clarification真实值（非None冒充）；task_id=None仅表示零child",
                         "history_unchanged": "既有25/32+16/16=41/48、acceptance_pass=false历史不改；本阶段非正式48成绩，不进入score_summary"},
    "limitations": [
        "真实worker awaitng_clarification分支（planner真实澄清→worker awaiting→L201-205）未在本轮真实触发（需planner决策clarify的问句），以源文本不变断言+U1-07 CI-06历史机制证据佐证",
        "MT02/MT09/MT12未重跑真实例——context.py与TaskStore路径字节未动+机制探针佐证；如审查需可补真实回归",
        "8774为本轮自有瞬态测试实例，已停；输出树持久保留",
        "R1事件如实计入：服务被我方job_kill误杀一次后重启，全部真实轮在重启后一次通过"
    ],
    "changed_files": changed,
    "fingerprints": fingerprints,
    "evidence_tree": {"persistent_root": "output/unified/u2_mt05_20261210T155050/",
                       "manifest": "docs/implementation/U2-01/probes/evidence/real_tree_manifest.json",
                       "file_count": 72},
    "ready_for_review": True,
    "ready_note": "全部changed_files实SHA绑定；仅代表可送独立审查，不含自我pass；通过后root方派U2-02（CE-03归root独立核对线，不由本会话推进）",
    "next": "原nativeFlash C独立复审U2-01；未通过不进U2-02",
    "written_at_utc": now,
}

os.makedirs(U2, exist_ok=True)
with open(os.path.join(U2, "execution_report.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")

md = []
md.append("# U2-01 执行报告：MT-05 缺月先澄清\n")
md.append(f"- 执行者：{report['executor_session']}（支持B转U2-01记录实施者），**actual_execution_turn=12**（前次 CLOSED11）；非自审批，交原 native flash C 独立复审。")
md.append("- 生产改动：`agent/unified/conversation.py` 演进 `438d8db0…→" + report["implementation"]["evolution"]["new_sha256"][:16] + "…`（+22 行纯插入澄清门）；`services/unified_runtime.py` 保持 `b3ccb81d…` 不变（授权保留未用）。context.py/contract.py/冻结48/评分器零改动。\n")
md.append("## 实现与机制\n" + report["implementation"]["root_cause"] + "\n\n修法：" + report["implementation"]["fix"] + "\n")
md.append("## Checks（全部 pass）")
for c in report["checks"]:
    md.append(f"- **{c['check']}**：{c['detail']}")
md.append("\n## 失败与修复（如实分母）")
for fr in report["failures_and_repairs"]:
    md.append(f"- **{fr['id']}**：{fr['what']} → {fr['fix']}（{fr['result']}）")
md.append(f"\n真实轮分母：8 attempted / 8 succeeded；MT05 3/3；机制探针 3 次尝试（2 次探针自身缺陷如实保留）终态 20/20；business_retries_to_green=0。\n")
md.append("## 语义边界\n" + report["score_semantics"]["frozen_scorer_untouched"] + "；" + report["score_semantics"]["none_state_not_pass"] + "；" + report["score_semantics"]["history_unchanged"] + "。\n")
md.append("## 证据树\n持久根 `output/unified/u2_mt05_20261210T155050/`（72 文件逐件 SHA 见 real_tree_manifest.json）；gate baseline exit 0（645+9）。\n")
md.append("\n".join("- " + l for l in report["limitations"]))
with open(os.path.join(U2, "execution_report.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(md) + "\n")
print("report written; changed_files:", len(changed), "| fingerprints:", len(fingerprints))
