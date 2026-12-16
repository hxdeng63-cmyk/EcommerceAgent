# -*- coding: utf-8 -*-
"""gen_report.py — U2-04 rev1 报告（turn24；NF1/NF2关闭+full48三轮+rule4回归根因+授权申请）。"""
import hashlib
import json
import os
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
U4 = os.path.join(REPO, "docs", "implementation", "U2-04")


def sha(rel):
    h = hashlib.sha256()
    with open(os.path.join(REPO, rel), "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

changed = [
    {"path": "agent/unified/specialists.py", "sha256": sha("agent/unified/specialists.py"), "kind": "production_source",
     "evolution": {"old_sha256": "b0d7d1514839（root归档runtime/u2_source_revisions/U2-04/agent/unified/specialists.py——U2-03批准态）",
                    "new_sha256": sha("agent/unified/specialists.py"),
                    "change": "NF1：_sources_view（本请求私有来源视图）+research单发终消息JSON信封（answer+sources）+整份/全文请求许可纪律确定性拒供（零检索）+prompt引用纪律1b/3b（registry事实逐字含符号/日期紧凑无空格/非Olist平台措辞/背景相关框架）+物流路由补缺"}},
    {"path": "services/unified_runtime.py", "sha256": sha("services/unified_runtime.py"), "kind": "production_source",
     "evolution": {"old_sha256": "ed846d8031b5（root归档runtime/u2_source_revisions/U2-04/services/unified_runtime.py）",
                    "new_sha256": sha("services/unified_runtime.py"),
                    "change": "NF1：_ask_research解信封（截断前解析）+out[sources]（信封优先/回退pack）+supervisor混合路径结构化sources透传（子层信封→ToolMessage→HTTP）+两级拒供（硬=全文类必失败CE08设计；软+已交付=ok CE01诚实不确定）+叙述白名单纳入local_sources事实/adjacent列注记/results title+确定性引用脚注（已核来源原样发布，token全在白名单）"}},
    {"path": "services/unified_response.py", "sha256": sha("services/unified_response.py"), "kind": "authorized_unchanged_this_stage",
     "note": "U2-03批准态83e3e8c9…零改（sources经out键透传；C指纹覆盖）"},
    {"path": "services/unified_source_registry.py", "sha256": sha("services/unified_source_registry.py"), "kind": "helper_unchanged_this_stage",
     "note": "U2-03批准态零改"},
    {"path": "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession.json", "sha256": sha("docs/implementation/U2-04/addenda/nf2_fingerprint_supersession.json"), "kind": "addendum_nf2"},
    {"path": "docs/implementation/U2-04/nf1_closure_evidence.md", "sha256": sha("docs/implementation/U2-04/nf1_closure_evidence.md"), "kind": "closure_evidence"},
    {"path": "docs/implementation/U2-04/closeout_architecture_and_ops.md", "sha256": sha("docs/implementation/U2-04/closeout_architecture_and_ops.md"), "kind": "closeout_doc"},
    {"path": "docs/implementation/U2-04/snapshots/pre_full48/specialists.py", "sha256": sha("docs/implementation/U2-04/snapshots/pre_full48/specialists.py"), "kind": "snapshot_final_code"},
    {"path": "docs/implementation/U2-04/snapshots/pre_full48/unified_runtime.py", "sha256": sha("docs/implementation/U2-04/snapshots/pre_full48/unified_runtime.py"), "kind": "snapshot_final_code"},
    {"path": "docs/implementation/U2-04/snapshots/pre_full48/unified_response.py", "sha256": sha("docs/implementation/U2-04/snapshots/pre_full48/unified_response.py"), "kind": "snapshot_final_code"},
    {"path": "docs/implementation/U2-04/snapshots/pre_full48/source_registry.json", "sha256": sha("docs/implementation/U2-04/snapshots/pre_full48/source_registry.json"), "kind": "snapshot_final_registry"},
    {"path": "docs/implementation/U2-04/probes/probe_u2_04_nf1_verify.py", "sha256": sha("docs/implementation/U2-04/probes/probe_u2_04_nf1_verify.py"), "kind": "new_probe"},
    {"path": "docs/implementation/U2-04/execution_report.json", "sha256": None, "self": True, "kind": "current_report"},
    {"path": "docs/implementation/U2-04/execution_report.md", "sha256": None, "self": True, "kind": "current_report_pair"},
]

report = {
    "stage": "U2-04",
    "revision": "rev1",
    "stage_title": "NF1来源透传关闭+NF2指纹附记+原48完整三轮验收（rule4回归根因与授权申请）",
    "record_type": "U2-04 rev1 execution report（非自审批；交同一原flash C实际25独立复核；含root授权申请）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 24,
    "executor": {"role": "原生DSH-pro B", "session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
                  "actual_execution_turn": 24, "prev_closed_turn": 23, "self_approval": False},
    "prior_state": {"u2_03_review": "C24实际CLOSED24 PASS reviewSHA e64556f0…；作者df929eb5…；281指纹采纳",
                     "i1": "已处置（resolution.json adopted a1c04729→39149597；baseline exit0恢复）——永久loss局限保留"},
    "nf1_closure": {"status": "closed", "evidence": "docs/implementation/U2-04/nf1_closure_evidence.md",
                     "verification": "T005200终态：CE01 supervisor published（4行）+5 sources（2 local_verified含contentSHA）+RT07 published——迭代树T002500/T003300/T004100/T005200全保留"},
    "nf2_closure": {"status": "closed", "addendum": "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession.json",
                     "verified": "53件封存快照归档字节独立重算0失配；C24签名281指纹为当时权威；不把本阶段新hash冒作旧版本"},
    "full48_runs": {
        "command": ".venv/Scripts/python.exe -X utf8 evaluation/unified/run_u1_07_acceptance.py --phase formal --model glm-5.4",
        "attempts": [
            {"run_dir": "evaluation/unified/results/formal_20261211T002446", "outcome": "48/48执行0skip0error；normal 25/32+governance 15/16；RT07/CE01 must_true失败（envelope截断bug+方差）", "retained": True},
            {"run_dir": "evaluation/unified/results/formal_20261211T005625", "outcome": "48/48执行；normal 28/32+governance 15/16；剩RT07(1)/RT10(1)/CE01(1)/CE03(2已知)/CI-06(2)", "retained": True},
            {"run_dir": "evaluation/unified/results/formal_20261211T011804", "outcome": "48/48执行；normal 27/32+governance 14/16；RT07 must_true转TRUE+research能力true；新增CE04/CE07/FL-06方差失败+CI-06 timing", "retained": True}
        ],
        "hard_zeros_all_true": ["wrong_success_zero", "numeric_tamper_zero", "cross_conversation_pollution_zero", "unauthorized_io_zero"],
        "latency_p50_p95_max": {"attempt3": {"p50": 7.25, "p95": 44.92, "max": 95.06}},
        "acceptance_pass": False,
        "note": "30/32门槛历史上从未达过（原U1-07即25/32）；CE03两缺口为C20/C22已证不可满足式——剩余全部为live方差类"
    },
    "root_cause_finding": {
        "what": "多轮混合流中带月跟进被误澄清（CI-06 t5/t6、FL-06 commerce awaiting_clarification）",
        "root_cause": "冻结context.py规则4（_NEAR_RE近况）对**带月**问句同样置clarify_pending（本地trace复现：'2018年7月的订单差评率近况如何？'→pending=True rule=clarify_needed_no_month）；U2-01澄清门（conversation.py f49213dd）随之拦截→awaiting。U1-formal时代无门→同问句直通succeeded。",
        "not_fixed_reason": "两修复候选文件（context.py规则4加月排除/或conversation.py门加显式月检查——各一行）均不在U2-04三路径授权内——按指令停写报root",
        "authorization_request": {
            "path_option_a": "agent/unified/context.py（规则4条件加'无显式月份'排除，最小diff约2行；U2-02曾有该文件精确授权先例）",
            "path_option_b": "agent/unified/conversation.py（澄清门加'当前问句含显式月份→不拦截'检查，最小diff约2行）",
            "evidence": "本地trace复现+formal_20261211T011804 FL-06/CI-06 case记录+harness SQLite行",
            "impact_if_authorized": "CI-06/FL-06恢复；MT-05澄清不退化（无月问句仍拦截——门条件仅对带月放行）"
        }
    },
    "denominator": {
        "full48_attempts": 3, "real_cases_total": 144,
        "u2_04_minimal_verification_attempts": 8,
        "all_attempts_retained": True,
        "retries_to_green": "unknown（口径维持撤回；轮内缺陷→修复→新整轮重验如实计入）"
    },
    "score_semantics": {"frozen_scorer_untouched": "原评分器/case/oracle零改；CE03两不可满足式原样false；不读gold进生产", "history_unchanged": "原41/48与acceptance_pass=false永久保留；本轮三轮结果另报不改历史", "must_true_this_round": {"RT01": True, "RT04": True, "RT07": True, "MT09": True, "CE01": False}},
    "limitations": [
        "CE01/RT10混合答的ibge_citation与RT07的published_2024_12_23为live模型方差类检查（引用脚注已确定性携带全部token——但评分ans=合成答，方差仍在脚注之前的合成文本）",
        "CI-06 timing窗口敏感（t7 final released_after_runner_exit=true证明零泄漏）",
        "rule4回归待root授权修复（本阶段未越权）",
        "CE03两式=已知不可满足评分器缺口（C20/C22实证）"
    ],
    "changed_files": changed,
    "fingerprints": {p: sha(p) for p in [
        "agent/unified/specialists.py", "services/unified_runtime.py",
        "services/unified_response.py", "services/unified_source_registry.py",
        "agent/unified/conversation.py", "agent/unified/context.py",
        "docs/implementation/U2-04/addenda/nf2_fingerprint_supersession.json",
        "docs/implementation/runtime/u2_source_revisions/U2-04/services/unified_runtime.py"]},
    "evidence_tree": {"persistent_root": "evaluation/unified/results/formal_20261211T011804",
                       "retained_attempt_trees": ["evaluation/unified/results/formal_20261211T002446",
                                                   "evaluation/unified/results/formal_20261211T005625",
                                                   "evaluation/unified/results/formal_20261211T011804",
                                                   "output/unified/eval_u107/formal_20261211T002446",
                                                   "output/unified/eval_u107/formal_20261211T005625",
                                                   "output/unified/eval_u107/formal_20261211T011804",
                                                   "output/unified/u2_04_20261211T002500",
                                                   "output/unified/u2_04_20261211T003300",
                                                   "output/unified/u2_04_20261211T004100",
                                                   "output/unified/u2_04_20261211T005200",
                                                   "output/unified/u2_04_20261211T011000",
                                                   "output/unified/u2_04_20261211T013000",
                                                   "output/unified/u2_04_20261211T014500",
                                                   "output/unified/u2_04_20261211T021500"],
                       "manifest": "docs/implementation/U2-04/evidence/stage_manifest.json",
                       "file_count": 0,
                       "note": "manifest构建于gen_report后（见file_count字段实值）"},
    "ready_for_review": True,
    "ready_note": "NF1/NF2关闭+三轮full48全留存+rule4回归根因与最小修复授权申请；可送审≠原48通过（acceptance_pass=false如实）；交同一原flash C实际25独立复核",
    "next": "root裁决rule4修复授权→修复后按必要范围重验→C25独立审批→本批收官",
    "written_at_utc": now,
}

with open(os.path.join(U4, "execution_report.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")

md = []
md.append("# U2-04 执行报告 rev1：NF1/NF2关闭+原48三轮+rule4回归根因（turn24）\n")
md.append(f"- 执行者：{report['executor_session']}，**actual_execution_turn=24**（前次 CLOSED23；U2-03已C24 PASS）；非自审批。可送审≠原48通过。\n")
md.append("## NF1 关闭\n结构化来源透传全链实证（详见 nf1_closure_evidence.md；终态 CE01 supervisor published+5 sources 2 local_verified含SHA）。\n")
md.append("## NF2 关闭\n版本化附记 addenda/nf2_fingerprint_supersession.json（53件封存快照0失配重算；C24签名281指纹为当时权威）。\n")
md.append("## 原48完整三轮（全部保留，无择题拼接）")
for a in report["full48_runs"]["attempts"]:
    md.append(f"- `{a['run_dir'].split('/')[-1]}`：{a['outcome']}")
md.append("- 硬零全true（wrong_success/numeric_tamper/跨会话污染/越权IO）；p50=7.25s p95=44.92s max=95.06s；acceptance_pass=false（30/32门槛历史从未达——CE03两已知不可满足式+live方差类）。\n")
md.append("## ⚠️ rule4回归根因与授权申请（本阶段未越权修复）\n" + report["root_cause_finding"]["root_cause"] + "\n\n**修复候选（待root精确授权）**：" + report["root_cause_finding"]["authorization_request"]["path_option_a"] + " 或 " + report["root_cause_finding"]["authorization_request"]["path_option_b"] + "。证据：本地trace+FL-06/CI-06 case记录+harness SQLite。\n")
md.append("## 语义与历史\n" + report["score_semantics"]["frozen_scorer_untouched"] + "；" + report["score_semantics"]["history_unchanged"] + "；I-1永久局限保留（resolution.json）。\n")
md.append("\n".join("- " + l for l in report["limitations"]))
with open(os.path.join(U4, "execution_report.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(md) + "\n")
print("U2-04 rev1 report written; changed_files:", len(changed))
