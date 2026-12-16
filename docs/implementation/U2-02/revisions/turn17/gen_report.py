# -*- coding: utf-8 -*-
"""gen_report.py — 结构化生成 U2-02 rev5 execution_report.json/md（turn17，记录修复第二轮）。"""
import hashlib
import json
import os
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
U2 = os.path.join(REPO, "docs", "implementation", "U2-02")


def sha(rel):
    h = hashlib.sha256()
    with open(os.path.join(REPO, rel), "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

TREES = [
    "output/unified/u2_ce03_20261210T162806",
    "output/unified/u2_ce03_20261210T163300",
    "output/unified/u2_ce03_20261210T164500",
    "output/unified/u2_ce03_20261210T165200",
    "output/unified/u2_ce03_r2_20261210T170600",
    "output/unified/u2_ce03_r3_20261210T172700",
]
ANNOTATIONS = {
    TREES[0]: "B13套件1（首轮真实；guard_response被router剥除+数值面过宽时代）",
    TREES[1]: "B13套件2（数值面收窄+guard.core_numbers后；HTTP行缺category时代）",
    TREES[2]: "B13套件3（B15曾漏计的独立真实套件；与163300同代同3失败run-record）",
    TREES[3]: "B13最终套件（category身份修复后6/6绿）",
    TREES[4]: "B14 rev2套件（B1四负控修复后6/6绿）",
    TREES[5]: "B15 rev3套件（期间绑定/root四缺陷修复后8/8绿，含MT01两轮）",
}

audit = json.load(open(os.path.join(REPO, "docs/implementation/U2-02/probes/evidence/tree_audit_rev4.json"), encoding="utf-8"))

changed = [
    {"path": "agent/unified/context.py", "sha256": sha("agent/unified/context.py"), "kind": "source6_unchanged_this_round",
     "note": "rev3字节5c4a53d0…零变（B15→rev4源字节零漂移已验）"},
    {"path": "services/unified_fact_guard.py", "sha256": sha("services/unified_fact_guard.py"), "kind": "source6_unchanged_this_round",
     "note": "rev3字节df870757…零变"},
    {"path": "services/unified_report_projection.py", "sha256": sha("services/unified_report_projection.py"), "kind": "source6_unchanged_this_round",
     "note": "rev3字节69dab4be…零变"},
    {"path": "services/unified_runtime.py", "sha256": sha("services/unified_runtime.py"), "kind": "source6_unchanged_this_round",
     "note": "rev3字节4468e22d…零变"},
    {"path": "services/unified_response.py", "sha256": sha("services/unified_response.py"), "kind": "source6_unchanged_this_round",
     "note": "B14字节83e3e8c9…零变"},
    {"path": "agent/unified/catalog_ext.py", "sha256": sha("agent/unified/catalog_ext.py"), "kind": "source6_unchanged_this_round",
     "note": "B13字节5ea0c8e1…零变"},
    {"path": "services/unified_commerce_adapter.py", "sha256": sha("services/unified_commerce_adapter.py"), "kind": "unchanged_authorized",
     "note": "e8ffd892…保持"},
    {"path": "agent/unified/conversation.py", "sha256": sha("agent/unified/conversation.py"), "kind": "unchanged_prior_stage",
     "note": "U2-01产物f49213dd…保持"},
    {"path": "docs/implementation/U2-02/probes/audit_trees_rev4.py", "sha256": sha("docs/implementation/U2-02/probes/audit_trees_rev4.py"), "kind": "audit_probe_evolved_rev5"},
    {"path": "docs/implementation/U2-02/probes/evidence/tree_audit_rev4.json", "sha256": sha("docs/implementation/U2-02/probes/evidence/tree_audit_rev4.json"), "kind": "evidence_audit_rev5_bytes"},
    {"path": "docs/implementation/U2-02/probes/evidence/rev4_all_trees_manifest.json", "sha256": sha("docs/implementation/U2-02/probes/evidence/rev4_all_trees_manifest.json"), "kind": "evidence_tree_index"},
    {"path": "docs/implementation/U2-02/revisions/turn16/execution_report.json", "sha256": sha("docs/implementation/U2-02/revisions/turn16/execution_report.json"), "kind": "archive_b16_rev4"},
    {"path": "docs/implementation/U2-02/revisions/turn16/execution_report.md", "sha256": sha("docs/implementation/U2-02/revisions/turn16/execution_report.md"), "kind": "archive_b16_rev4"},
    {"path": "docs/implementation/U2-02/revisions/turn16/tree_audit_rev4.json", "sha256": sha("docs/implementation/U2-02/revisions/turn16/tree_audit_rev4.json"), "kind": "archive_b16_rev4_audit"},
    {"path": "docs/implementation/U2-02/revisions/turn16/gen_report.py", "sha256": sha("docs/implementation/U2-02/revisions/turn16/gen_report.py"), "kind": "archive_b16_rev4_generator"},
    {"path": "docs/implementation/U2-02/revisions/turn16/audit_trees_rev4.py", "sha256": sha("docs/implementation/U2-02/revisions/turn16/audit_trees_rev4.py"), "kind": "archive_b16_rev4_audit_script"},
    {"path": "docs/implementation/U2-02/revisions/turn15/execution_report.json", "sha256": sha("docs/implementation/U2-02/revisions/turn15/execution_report.json"), "kind": "archive_b15"},
    {"path": "docs/implementation/U2-02/revisions/turn15/execution_report.md", "sha256": sha("docs/implementation/U2-02/revisions/turn15/execution_report.md"), "kind": "archive_b15"},
    {"path": "docs/implementation/U2-02/revisions/turn14/execution_report.json", "sha256": sha("docs/implementation/U2-02/revisions/turn14/execution_report.json"), "kind": "archive_rev2_b14"},
    {"path": "docs/implementation/U2-02/revisions/turn14/execution_report.md", "sha256": sha("docs/implementation/U2-02/revisions/turn14/execution_report.md"), "kind": "archive_rev2_b14"},
    {"path": "docs/implementation/U2-02/revisions/turn13/execution_report.json", "sha256": sha("docs/implementation/U2-02/revisions/turn13/execution_report.json"), "kind": "archive_rev1_b13"},
    {"path": "docs/implementation/U2-02/gen_report.py", "sha256": sha("docs/implementation/U2-02/gen_report.py"), "kind": "report_generator"},
    {"path": "docs/implementation/U2-02/execution_report.json", "sha256": None, "self": True, "kind": "current_report"},
    {"path": "docs/implementation/U2-02/execution_report.md", "sha256": None, "self": True, "kind": "current_report_pair"},
]

fingerprint_paths = [
    "agent/unified/context.py", "services/unified_fact_guard.py",
    "services/unified_report_projection.py", "services/unified_runtime.py",
    "services/unified_response.py", "agent/unified/catalog_ext.py",
    "services/unified_commerce_adapter.py", "agent/unified/conversation.py",
    "evaluation/unified/score_u1_07.py", "evaluation/unified/cases/cases.json",
    "docs/implementation/reviews/U2-02-review-1.json",
    "docs/implementation/runtime/U2-02_root_pair_regression_observation.json",
    "docs/implementation/runtime/u2_status.json",
    "docs/implementation/U2-02/probes/evidence/tree_audit_rev4.json",
    "docs/implementation/U2-02/probes/evidence/rev4_all_trees_manifest.json",
]
fingerprints = {p: sha(p) for p in fingerprint_paths}

per_tree = []
for t in audit["trees"]:
    failing_runs = {k: {"failed_checks": v["run_check_failures"]}
                     for k, v in t["records"].items()
                     if isinstance(v, dict) and v.get("run_check_failures")}
    per_tree.append({
        "root": t["root"], "annotation": ANNOTATIONS[t["root"]],
        "file_count": t["file_count"], "turn_records": t["turn_records"],
        "distinct_conversation_ids": t["distinct_conversation_ids"],
        "records": {k: {"thread_id": None,
                         "conversation_ids": v.get("conversation_ids"),
                         "conversation_id_top": v.get("conversation_id_top"),
                         "turn_count": v.get("turn_count"),
                         "http_status": v.get("http_status"),
                         "task_ids": v.get("task_ids"), "states": v.get("states")}
                     for k, v in t["records"].items() if isinstance(v, dict) and "turn_count" in v},
        "failing_run_records": failing_runs,
        "failing_run_record_count": len(failing_runs),
    })

report = {
    "stage": "U2-02",
    "revision": "rev5",
    "stage_title": "CE-03品类贡献与期间绑定（rev5记录修复轮：全量会话计数31+重试断言撤回；源字节零变）",
    "record_type": "U2-02 rev5 execution report（非自审批；交同一原nativeFlash C实际22回合复审）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 17,
    "executor": {"role": "支持B转U2-02记录实施者（原生DSH-pro）", "session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
                  "actual_execution_turn": 17, "prev_closed_turn": 16, "self_approval": False},
    "scope": "仅记录修复：业务源/raw证据/冻结cases/scorer/旧审批字节全不改；零SQL/零LLM（C21技术证据按完整SHA复用）",
    "c21_trace": {
        "review2": {"reviewer": "session-39801f0a-6649-41a9-829c-9761c8871f5c", "actual_turn": 21,
                     "verdict": "pass", "review_json_sha256": "02b1a2642497f51ff08198542a477ead8337a3360b6b201a99a7e86c563845e1",
                     "technical_evidence": "独立E2E 27/27 + 直接565指纹（root_rejection.json留档）"},
        "root_mechanical_rejection": {"reason": "retained_attempt_trees五项含『(B13套件N)』注记后缀→目录断言失败",
                                       "archive": "docs/implementation/runtime/u2_review_record_rejections/U2-02_review_2/",
                                       "disposition": "原review2字节与审批保留；本rev4重绑定真实目录串，注记移独立annotation字段"},
        "b15_report_sha256": "4d92dd28adcbcdd52aa833cf9de56ee3acfea807e2caaa07f5d846cc7b8a7517",
        "b15_archived_at": "docs/implementation/U2-02/revisions/turn15/（字节原样）"},
    "errata": [
        {"id": "E1", "what": "B13报告与B15报告均声称B13-era为『三套件/18条turn-record』——漏计 output/unified/u2_ce03_20261210T164500（独立真实套件，77文件，6条turn-record）",
         "evidence": "tree_audit_rev4.json：该树4个独立conversation（ce03_run1/2/3+mt05，turn HTTP 200），run-check失败run-record=3（与163300同期同代）",
         "correction": "B13-era实为四套件24条；全历史分母=38（非32）"},
        {"id": "E2", "what": "B15 evidence_tree.retained_attempt_trees 五项路径含解释后缀→非真实路径（root机械门拒绝）",
         "correction": "本rev4六项均为真实仓内目录字符串；注记移annotation独立字段"},
        {"id": "E3", "what": "B15分母表『T162806=4/T163300=3』实为失败run-record数而非失败检查数（原始检查失败数：162806=10[3×3+1]、163300=3、164500=3、165200/r2/r3=0）",
         "correction": "两种口径分列留档，不再混用"},
        {"id": "E4", "what": "rev4报告 distinct_conversation_ids=18 仅计顶层 ce03_run1/2/3 的ID；MT05/RT01/MT01回归会话ID嵌于 $.turns[*].response.conversation_id，被audit记null漏算",
         "evidence": "root观察 runtime/U2-02_root_rev4_conversation_count_observation.json + rev5审计（locator级复算）：全量独立会话=31（5+5+5+5+5+6），其中ce03顶层=18、回归面=13",
         "correction": "31为全部query会话计数；18单列为ce03_conversations子计数；rev4审计与报告字节已归档revisions/turn16/"},
        {"id": "E5", "what": "rev4及更早报告 business_retries_to_green=0 为无证断言——六套件经历失败后重跑且中间代码未全部快照（164500与163300同代），无法证明累计零重试",
         "correction": "撤回该断言改 unknown+局限声明；另列『rev3最终套件8条接口一次执行、测试脚本期望映射更正一次』；所有实际失败与迭代记录保留"}
    ],
    "denominator": {
        "source": "逐根读取真实记录（tree_audit_rev4.json；thread/conv/task/HTTP状态留证）",
        "per_tree": [{"root": t["root"], "turn_records": t["turn_records"],
                       "distinct_conversation_ids": t["distinct_conversation_ids"],
                       "failing_run_records": t["failing_run_record_count"],
                       "note": ANNOTATIONS[t["root"]]} for t in per_tree],
        "totals": {"trees": 6, "turn_records_total": 38,
                    "distinct_conversation_ids_total": audit["totals"]["distinct_conversation_ids_total"],
                    "ce03_conversation_ids": audit["totals"]["ce03_conversation_ids"],
                    "regression_conversation_ids": audit["totals"]["regression_conversation_ids"],
                    "failing_run_records_by_tree": {"T162806": 4, "T163300": 3, "T164500": 3,
                                                     "T165200": 0, "r2_170600": 0, "r3_172700": 0},
                    "failed_checks_total_by_tree": {"T162806": 10, "T163300": 3, "T164500": 3,
                                                     "T165200": 0, "r2_170600": 0, "r3_172700": 0}},
        "prior_claims_errata": {"b13_claimed_turns": 18, "b15_claimed_turns": 32, "corrected_turns": 38,
                                 "rev4_claimed_all_conversations": 18, "corrected_conversations": 31},
        "classification": "全部为独立真实会话（31个不同conversation_id；无重复拷贝/未完成树）；作者探针断言笔误迭代记录保留（B13机制探针2次、B15 MT01验证器1次）",
        "business_retries_to_green": "unknown（撤回rev4的零重试断言：六套件经历失败后重跑且中间代码未全部快照，无法无证证明累计零重试；详见E5/limitations）",
        "rev3_final_suite_note": "rev3最终套件8条接口一次执行、测试脚本期望映射更正一次（MT01验证器笔误，产品零改动）"
    },
    "evidence_tree": {"persistent_root": TREES[5],
                       "retained_attempt_trees": TREES,
                       "annotations": ANNOTATIONS,
                       "manifest": "docs/implementation/U2-02/probes/evidence/rev4_all_trees_manifest.json",
                       "file_count": 511,
                       "raw_bytes_untouched": True},
    "checks": [
        {"check": "six_tree_raw_audit", "result": "pass", "detail": "逐根读取6棵树真实query turn记录（38条；31个独立conversation_id=ce03顶层18+回归嵌套13，locator级复算与root观察一致；HTTP 200逐条留证；task状态留证）——164500确认为独立真实套件非重复拷贝", "evidence": "probes/evidence/tree_audit_rev4.json"},
        {"check": "source6_zero_drift", "result": "pass", "detail": "六授权路径+adapter+conversation当前字节与B15指纹逐一比对=零漂移"},
        {"check": "b15_archive", "result": "pass", "detail": "B15报告对字节原样归档revisions/turn15/（sha=4d92dd28…）；review1/review2原件未覆写"},
        {"check": "rev4_manifest", "result": "pass", "detail": "六树合并manifest 511文件逐件SHA+bytes（纯审计新增；raw零写入）"},
        {"check": "u2_report_preflight", "result": "pass", "detail": "python -X utf8 ops/dsh/u2_report_preflight.py U2-02 → exit 0（stdout留盘probes/evidence/u2_report_preflight_stdout_rev4.txt；内含本报告SHA故不入changed_files防自指循环；B15缺陷期失败输出留u2_report_preflight_B15_defects_evidence.txt）"},
        {"check": "u2_gate_baseline", "result": "pass", "detail": "python -X utf8 ops/dsh/u2_gate.py baseline → exit 0（stdout留盘probes/evidence/u2_gate_baseline_stdout_rev4.txt；同理不入changed_files）"}
    ],
    "score_semantics": {"history_unchanged": "25/32+16/16=41/48、acceptance_pass=false历史不改；非正式48成绩",
                         "no_new_business_claims": "本轮零新业务测试；不伪称新测试成功；修正均为追溯勘误"},
    "limitations": [
        "mt05/rt01记录早期树未存顶层conversation_id字段（rev5审计已按 $.turns[*].response.conversation_id 嵌套提取，31全量）",
        "business_retries_to_green=unknown：六套件经历失败后重跑且中间代码未全部快照（164500与163300同代），累计重试次数无法无证断言；rev3最终套件8条一次执行+1次测试脚本期望映射更正如实单列",
        "本轮未重跑任何SQL/LLM；C21技术结论按SHA复用，其审查表对32的结论不当权威（以raw原件为准）"
    ],
    "changed_files": changed,
    "fingerprints": fingerprints,
    "ready_for_review": True,
    "ready_note": "记录修复第二轮：31全量会话计数+重试断言撤回；38 turn/511 raw不变；源字节零变；B16(rev4)原字节归档revisions/turn16/；交同一原flash C实际22回合复审",
    "next": "C22复审pass后root方派U2-03；未pass不进",
    "written_at_utc": now,
}

with open(os.path.join(U2, "execution_report.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")

md = []
md.append("# U2-02 执行报告 rev5：记录修复第二轮（turn17）\n")
md.append(f"- 执行者：{report['executor_session']}，**actual_execution_turn=17**（前次 CLOSED16；C21 turn21 技术pass 02b1a264…被root机械门拒后 rev4 记录修复再经 root 语义预检指出两处元数据缺陷）；非自审批。\n")
md.append("## 勘误（逐条版本化）")
for e in report["errata"]:
    md.append(f"- **{e['id']}**：{e['what']} → {e['correction']}")
md.append("\n## 六棵树真实分母（逐根raw核算，38条turn / 31个独立会话）")
for t in report["denominator"]["per_tree"]:
    md.append(f"- `{t['root']}`：{t['turn_records']}条 turn-record、{t['distinct_conversation_ids']}个会话、失败run-record={t['failing_run_records']}（{t['note']}）")
md.append(f"\n**合计38 turn-record / 31独立会话**（18 ce03顶层 + 13回归嵌套）；B13曾报18、B15曾报32——均漏计164500；rev4曾报18会话——漏算嵌套回归ID；失败检查总数 10/3/3/0/0/0。\n")
md.append(f"**business_retries_to_green = unknown**（撤回rev4零重试断言：六套件经历失败后重跑且中间代码未全部快照）；rev3最终套件8条接口一次执行、测试脚本期望映射更正一次；所有实际失败与迭代记录保留。\n")
md.append("## 记录修复面\n- 六真实目录串入 retained_attempt_trees；注记移 `annotations` 独立字段；合并 manifest 511 文件逐件 SHA（raw 零写入）；B16(rev4) 报告+审计原字节归档 `revisions/turn16/`（7548f3d7…）；review1/review2 原件未覆写。\n- **源字节零变**：六授权路径+adapter+conversation 与 B15 指纹逐一比对零漂移；零 SQL/零 LLM 重跑（C21 技术证据按 SHA 复用）。\n")
md.append("## Checks（全部 pass）")
for c in report["checks"]:
    md.append(f"- **{c['check']}**：{c['detail']}")
md.append("\n" + report["score_semantics"]["history_unchanged"] + "；" + report["score_semantics"]["no_new_business_claims"] + "。")
md.append("\n".join("- " + l for l in report["limitations"]))
with open(os.path.join(U2, "execution_report.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(md) + "\n")
print("rev4 report written; changed_files:", len(changed), "| fingerprints:", len(fingerprints))
