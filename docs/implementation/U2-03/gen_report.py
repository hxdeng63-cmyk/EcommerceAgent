# -*- coding: utf-8 -*-
"""U2-03 rev1 报告生成（turn21；含 I-1 事故如实升级）。"""
import hashlib
import json
import os
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
U2 = os.path.join(REPO, "docs", "implementation", "U2-03")


def sha(rel):
    h = hashlib.sha256()
    with open(os.path.join(REPO, rel), "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

changed = [
    {"path": "agent/unified/specialists.py", "sha256": sha("agent/unified/specialists.py"), "kind": "production_source",
     "evolution": {"old_sha256": "b0d7d1514839（root归档runtime/u2_source_revisions/U2-03/agent/unified/specialists.py）",
                    "new_sha256": sha("agent/unified/specialists.py"),
                    "change": "_local_sources_for(query)确定性路由（罢工/服务业/电商/IPCA→registry doc_id白名单）+pack级local_sources注入（单发/compiled两变体共享）+单发视图并入模型summary"}},
    {"path": "services/unified_runtime.py", "sha256": sha("services/unified_runtime.py"), "kind": "production_source",
     "evolution": {"old_sha256": "b41ba7aea4d1（root归档）", "new_sha256": sha("services/unified_runtime.py"),
                    "change": "_ask_research出out[sources]视图（local_verified+web，值/期/SHA/URL/发布/事件期/采集时刻直达HTTP）；supervisor混合路径尽力透传（子层summary形态所限，见局限）"}},
    {"path": "services/unified_source_registry.py", "sha256": sha("services/unified_source_registry.py"), "kind": "new_readonly_helper",
     "change": "registry加载/白名单lookup/citation_view（未知doc_id/含路径分隔→None诚实拒绝；不读oracle；零目录遍历）"},
    {"path": "docs/implementation/U2-03/source_registry.json", "sha256": sha("docs/implementation/U2-03/source_registry.json"), "kind": "new_registry"},
    {"path": "services/unified_fact_guard.py", "sha256": sha("services/unified_fact_guard.py"), "kind": "authorized_unchanged_this_stage",
     "note": "本轮零改（U2-02最终获批字节保持；C指纹覆盖）"},
    {"path": "services/unified_response.py", "sha256": sha("services/unified_response.py"), "kind": "authorized_unchanged_this_stage",
     "note": "本轮零改（sources经out键透传无需改response；C指纹覆盖）"},
    {"path": "docs/implementation/U2-03/probes/verify_originals.py", "sha256": sha("docs/implementation/U2-03/probes/verify_originals.py"), "kind": "new_probe"},
    {"path": "docs/implementation/U2-03/probes/extract_fact_fields.py", "sha256": sha("docs/implementation/U2-03/probes/extract_fact_fields.py"), "kind": "new_probe"},
    {"path": "docs/implementation/U2-03/probes/extract_ipca.py", "sha256": sha("docs/implementation/U2-03/probes/extract_ipca.py"), "kind": "new_probe"},
    {"path": "docs/implementation/U2-03/probes/probe_u2_03_real_research.py", "sha256": sha("docs/implementation/U2-03/probes/probe_u2_03_real_research.py"), "kind": "new_probe"},
    {"path": "docs/implementation/U2-03/probes/probe_u2_03_mixed_rerun.py", "sha256": sha("docs/implementation/U2-03/probes/probe_u2_03_mixed_rerun.py"), "kind": "new_probe"},
    {"path": "docs/implementation/U2-03/evidence/origin_verification.json", "sha256": sha("docs/implementation/U2-03/evidence/origin_verification.json"), "kind": "evidence"},
    {"path": "docs/implementation/U2-03/evidence/fact_field_extraction.json", "sha256": sha("docs/implementation/U2-03/evidence/fact_field_extraction.json"), "kind": "evidence"},
    {"path": "docs/implementation/U2-03/evidence/ipca_field_extraction.json", "sha256": sha("docs/implementation/U2-03/evidence/ipca_field_extraction.json"), "kind": "evidence"},
    {"path": "docs/implementation/U2-03/evidence/stage_manifest.json", "sha256": sha("docs/implementation/U2-03/evidence/stage_manifest.json"), "kind": "evidence_tree_index"},
    {"path": "docs/implementation/U2-03/evidence/u2_gate_baseline_stdout.txt", "sha256": sha("docs/implementation/U2-03/evidence/u2_gate_baseline_stdout.txt"), "kind": "evidence"},
    {"path": "docs/implementation/U2-03/probes/persisted_turn_audit_rev7.py", "sha256": None, "self": False, "kind": "prior_stage_tool_referenced", "note": "U2-02阶段工具，本轮零改"},
    {"path": "docs/implementation/U2-03/execution_report.json", "sha256": None, "self": True, "kind": "current_report"},
    {"path": "docs/implementation/U2-03/execution_report.md", "sha256": None, "self": True, "kind": "current_report_pair"},
]

report = {
    "stage": "U2-03",
    "revision": "rev1",
    "stage_title": "研究证据补强（已核原件registry+研究能力白名单读取+来源直达HTTP）",
    "record_type": "U2-03 rev1 execution report（非自审批；交同一原flash C独立复审；含I-1事故如实升级root）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 21,
    "executor": {"role": "原生DSH-pro B", "session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
                  "actual_execution_turn": 21, "prev_closed_turn": 20, "self_approval": False},
    "authorization": "root精确授权四路径（specialists/runtime/fact_guard/response；旧字节归档runtime/u2_source_revisions/U2-03/）+必要新只读helper/registry/阶段docs；其它已批路径零改（context/projection/catalog/Graph/SQL/645）",
    "originals_verified": {
        "summary": "7/7实物SHA+bytes重算即核（ABIN 264339B/797740b5…、IBGE maio 63972B/80429323…、junho 66596B/05acf8b1…、ipca 112330B/b5a49d38…、iab页 107694B/c3ecb55d…、WS36 1,959,518B/a87327d1…45页、WS38 1,948,954B/9872e7d3…39页）",
        "date_fields": {"ABIN": "JSONLD datePublished=2024-12-23T18:20:28+00:00 / dateModified=2026-10-26T09:14:54+00:00（页面内嵌结构化字段，offset留证）",
                         "IBGE_maio": "p.data发布行13/07/2018 09h00；对比表Maio18/Abril18*=-3,8（offset留证）",
                         "IBGE_junho": "p.data 14/08/2018；表行Junho18/Maio18*=6,6",
                         "IBGE_ipca": "2018累计3,75%（title+正文），发布11/01/2019",
                         "WS36/WS38/iab": "published_at未定位到字段→unknown如实"},
        "render_gap": "PNG渲染缺口：venv无PyMuPDF/pdfplumber/pdftoppm（仅pypdf+pillow），按指令不新增依赖——页级证据=pypdf文本+原采集逐页提取JSON（extraction/*.pages.json）",
        "evidence": "probes/evidence/origin_verification.json + fact_field_extraction.json + ipca_field_extraction.json"
    },
    "production": {
        "registry": "docs/implementation/U2-03/source_registry.json（7 docs：publisher/原URL/存档URL/版本/发布/更新/事件期/采集时刻/content_sha256/事实+locator/许可/unknown纪律；不读oracle）",
        "helper": "services/unified_source_registry.py（白名单lookup；未知/路径注入→None）",
        "specialists": "确定性query→doc_id路由+pack级local_sources（零额外chat/网络预算）",
        "runtime": "research模式out[sources]（RT07/RT08/CE05/CE07实证：local_verified+web直达HTTP）；supervisor混合路径尽力透传（子层summary形态所限→局限）",
        "fact_guard_response": "本轮零改（sources经out键透传；U2-01澄清门/U2-02保护零触碰）"
    },
    "checks": [
        {"check": "originals_verification", "result": "pass", "detail": "7/7 SHA+bytes+页数；日期字段自原件定位；unknown如实"},
        {"check": "guard_regressions_zero_network", "result": "pass", "detail": "U2-01澄清门20/20+U2-02 B1负控15/15+期权威25/25+缺plan权威14/14全保持（clarify gate/B1/行级期/缺plan不猜最大月）"},
        {"check": "real_ce03_guard_anchor", "result": "pass", "detail": "单月原题1轮：guard published 133行全verification_ok、m11 BRL 65行Decimal和==856077.86（U2-02保护在U2-03代码下保持）"},
        {"check": "real_research_suite", "result": "pass_with_attempts", "detail": "RT07✓(ABIN+IPCA本地引用+web)/RT08✓(WS38+WS36)/CE05✓(-3,8%+发布日期+IBGE源)/CE07✓(核验+细节差异诚实)/CE04✓(无专门指引页如实说明=缺证不退化)/CE03锚✓；RT10/CE01混合案三次尝试：首两次mode=conversation误路由纯commerce（1空答1failed如实保留）→按formal原形态mode=supervisor复跑→双agent正确路由+2000字合成答（结构化sources透传见局限）", "denominator": {"attempted": 12, "http_200": 12, "state_failed": 1, "iterations": "混合mode勘误按formal原形态修正（先前尝试全保留）"}, "evidence": "output/unified/u2_03_20261210T190000+T190600（每turn独立文件落盘）"}
    ],
    "incident_I1": {
        "what": "本轮守卫回归重跑 ledger 绑定探针 probe_u2_01_clarify_gate.py 时原地覆写其绑定证据文件 docs/implementation/U2-01/probes/evidence/clarify_gate_result.json（绑定SHA a1c0472951d72e8cd705d762bca586f66c79db500c7f4ab2b346207fe1ca6132 → 当前 391495972eba…；该JSON含随机tmp_root字段，原字节无法本地重建）",
        "cause": "探针输出含易变字段（tmp_root）且复跑覆盖绑定路径——探针重跑纪律缺陷（应写新输出路径）",
        "status": "如实升级root：不伪造字节、不改ledger；ops/dsh/u2_gate.py baseline exit 1（Unreleased U1 source change: …clarify_gate_result.json）——需root从其收口时权威归档恢复或裁定处置；869绑定项中仅此1项失配（另2项runtime/specialists为已授权U2-03演进态）",
        "evidence": "docs/implementation/U2-03/evidence/u2_gate_baseline_stdout.txt（原始stderr留证）"
    },
    "denominator": {"real_http_attempts": 12, "http_200": 12, "product_failed_states": 1,
                     "research_mode_sources_verified": ["RT07", "RT08", "CE05", "CE07"],
                     "refusal_non_degradation": ["CE04"],
                     "guard_anchor": ["CE03"],
                     "mixed_cases": ["RT10", "CE01"],
                     "iterations": ["混合mode勘误（formal原形态）"],
                     "retries_to_green": "unknown（口径维持撤回）"},
    "score_semantics": {"no_oracle_in_runtime": "registry/生产不读evaluation/oracles与冻结答案", "history_unchanged": "41/48历史与各阶段已批证据零改", "not_full_48": "本阶段结果不冒充完整48通过"},
    "limitations": [
        "supervisor混合路径结构化sources透传未达（子层ToolMessage summary不含pack形态）——research-mode已全通；混合答文内引用来源（2000字合成答），结构化面待后续演进",
        "PDF关键页PNG渲染缺口（无渲染器；不新增依赖）——页级证据以pypdf文本+既有逐页提取JSON承载",
        "WS36/WS38/iab的published_at未定位→unknown如实",
        "I-1事故致baseline exit1——本阶段不能声称门禁exit0；修复依赖root恢复权威字节",
        "旧本地快照与live截短HTML非同版本纪律保持；历史快照读取未冒充本轮HTTP成功"
    ],
    "changed_files": changed,
    "fingerprints": {p: sha(p) for p in [
        "agent/unified/specialists.py", "services/unified_runtime.py",
        "services/unified_source_registry.py", "services/unified_fact_guard.py",
        "services/unified_response.py", "agent/unified/conversation.py",
        "agent/unified/context.py", "docs/implementation/U2-03/source_registry.json",
        "docs/implementation/U2-03/evidence/origin_verification.json",
        "docs/implementation/runtime/u2_source_revisions/U2-03/services/unified_runtime.py"]},
    "evidence_tree": {"persistent_root": "output/unified/u2_03_20261210T190600",
                       "retained_attempt_trees": ["output/unified/u2_03_20261210T190000",
                                                   "output/unified/u2_03_20261210T190600"],
                       "manifest": "docs/implementation/U2-03/evidence/stage_manifest.json",
                       "file_count": 154,
                       "raw_bytes_untouched": True},
    "ready_for_review": True,
    "ready_note": "研究证据补强阶段工作完成；I-1事故如实升级（baseline exit1待root恢复权威字节）；不伪造、不进04",
    "next": "root处置I-1并核CLOSED21后交同一原flash C独立复审",
    "written_at_utc": now,
}

with open(os.path.join(U2, "execution_report.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")

md = []
md.append("# U2-03 执行报告 rev1：研究证据补强（turn21）\n")
md.append(f"- 执行者：{report['executor_session']}，**actual_execution_turn=21**（前次 CLOSED20）；非自审批。\n")
md.append("## ⚠️ 事故 I-1（如实升级root）\n" + report["incident_I1"]["what"] + "\n\n- 原因：" + report["incident_I1"]["cause"] + "\n- 处置：" + report["incident_I1"]["status"] + "\n")
md.append("## 原件核验（7/7）\n" + report["originals_verified"]["summary"] + "\n\n日期字段：" + report["originals_verified"]["date_fields"]["ABIN"] + "；" + report["originals_verified"]["date_fields"]["IBGE_maio"] + "；junho=6,6@14/08/2018；IPCA 3,75%@11/01/2019；WS36/38/iab published_at=unknown如实。渲染缺口：" + report["originals_verified"]["render_gap"] + "\n")
md.append("## 生产集成\n- registry 7 docs + 白名单helper + specialists确定性路由/pack级引用 + runtime research模式sources直达HTTP（RT07/RT08/CE05/CE07实证）；fact_guard/response零改。\n")
md.append("## Checks（全部 pass）")
for c in report["checks"]:
    md.append(f"- **{c['check']}**：{c['detail']}")
md.append("\n## 分母\n12次真实HTTP尝试（12×200、1次产品failed态如实）；混合mode勘误按formal原形态修正（先前尝试保留）；retries=unknown。\n")
md.append("## 局限\n" + "\n".join("- " + l for l in report["limitations"]))
with open(os.path.join(U2, "execution_report.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(md) + "\n")
print("U2-03 rev1 report written; changed_files:", len(changed))
