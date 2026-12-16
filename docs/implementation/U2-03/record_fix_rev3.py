# -*- coding: utf-8 -*-
"""record_fix_rev3.py — B22→rev3（I-1 resolved_by_reviewed_evidence_supersession；语义回归+白名单修复；unblock）。"""
import hashlib
import json
import os
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
U2 = os.path.join(REPO, "docs", "implementation", "U2-03")
REPORT = os.path.join(U2, "execution_report.json")


def sha(rel):
    h = hashlib.sha256()
    with open(os.path.join(REPO, rel), "rb") as f:
        for ch in iter(lambda: f.read(65536), b""):
            h.update(ch)
    return h.hexdigest()


r = json.load(open(REPORT, encoding="utf-8"))

r["revision"] = "rev3"
r["actual_execution_turn"] = 23
r["executor"]["actual_execution_turn"] = 23
r["executor"]["prev_closed_turn"] = 22
r["stage_title"] = "研究证据补强（rev3：I-1 resolved_by_reviewed_evidence_supersession；Volume语义回归+白名单修复；unblock）"
r.pop("blocked", None)
r["ready_for_review"] = True
r["ready_note"] = ("I-1经C23独立PASS的reviewed-evidence supersession正式处置（baseline exit0恢复）；"
                    "Volume/Receita Nominal语义回归通过；研究能力最小回归通过；交同一原flash C实际24全面独审研究03")

r["i1_resolution"] = {
    "status": "resolved_by_reviewed_evidence_supersession（不是original_recovered——原字节未找回，永久loss局限如实）",
    "resolution": "docs/implementation/runtime/U2-03_I1_recovery/resolution.json（adoption=adopted；adoption_at=2026-12-10T15:07:11Z）",
    "review": "docs/implementation/reviews/U2-03-I1-review-1.json",
    "review_sha256": "144dcd4298b8c090d0cb2fb268d495c6f8ecb89f4a5ed71a287fb9870081a418",
    "reviewer_closed_turn": 23,
    "binding": "ONE current evidence binding a1c04729…→39149597…（B21 genuine rerun of unchanged approved 20-check fixture；C23独立fresh 20/20全字段一致仅tmp_root异）",
    "preserved": ["old hash与原签名收据永久保留", "proposal=runtime/U2-03_I1_recovery/supersession_proposal.json（44d2862c…）",
                   "version_history=U2-01/probes/evidence/clarify_gate_result.version_history.json"],
    "baseline_after_adoption": "exit 0：{baseline: pass, protected_original_files: 645, u2_archived_files: 9}（baseline_after_adoption.txt；u2_gate原检查器零放宽）",
    "author_discipline": "未改ledger/绑定/校验器；未把3914冒作旧结果；旧审批不可变"
}

r["semantics_regression"] = {
    "scope": "最新registry/source字节按原题最小回归：RT07（mode=conversation+capability=research，formal原形态）+CE01（mode=supervisor+auto）；RT10无新缺口不扩测",
    "attempt1_T231500": "RT07 guard=verification_failed——真实缺陷发现：registry事实数字入答但叙述白名单仅含fetch/results→合法registry引用被误翻",
    "fix": "runtime._numeric_whitelist_from_research_pack纳入pack.local_sources事实值/locator/发布/更新/事件期（SHA绑定已核来源与fetch摘录同信任级；核心数字区纪律不变）",
    "attempt2_T233000": "RT07 guard=published（与formal/B21同形）+CE01双agent路由published 4行（真实Doris原ReportSHA/FactRefs/core守卫通过）",
    "registry_semantics_verified": "IBGE Volume vs Receita Nominal（maio −3,8/−3,7；junho +6,6/6,4；标题同证）已在registry修正并经原表定位；Webshoppers实绩vs预期vs 1S期别分列；发布时间与事件期分列；2024回顾显式回顾定位；全国行业≠Olist因果",
    "fact_units_http": ["%（2018年累计通胀）", "date"],
    "evidence": "output/unified/u2_03_20261210T231500+T233000（每请求唯一文件）"
}
r["denominator"] = {
    "u2_03_real_http_attempts_total": 14,
    "breakdown": {"B21_first_suite": 8, "B21_mixed_rerun_supervisor": 2, "B22_rev3_attempt1": 2, "B22_rev3_attempt2": 2},
    "http_200": 14, "product_failed_states": 1,
    "failed_iterations_kept": ["B21 RT10 conversation-mode误路由空答", "B21 CE01 conversation-mode failed",
                                "B22 rev3 attempt1 RT07 verification_failed（白名单缺陷→修复）"],
    "sqlite_alignment": {"attempted_turns": 14, "unified_turns_rows": 3, "distinct_conversations": 16,
                          "implementation_fact": "research/supervisor模式不写unified_turns（仅commerce会话路径持久化）——模式不落store差异如实；HTTP响应JSON为主要记录（14/14留证）；不以state推HTTP200（全部200实测）"},
    "ui_mode_note": "统一UI发送mode与formal runner一致（conversation/research与supervisor）；误模式尝试作为旧失败保留",
    "retries_to_green": "unknown（维持撤回；rev3轮内1次真实缺陷→修复→复跑如实计入）"
}
r["limitations"] = [
    "supervisor混合路径结构化sources透传未达（子层ToolMessage summary不含pack形态）——research-mode已全通；混合答文内引用来源，结构化面待后续演进",
    "PDF PNG渲染：7关键页已完成（WS36 p1/8/9+WS38 p1/8/11/12；逐PNG SHA入render_manifest.json）；root已实view全部7张；主flash仍独立核原件",
    "WS36/WS38/iab published_at未定位→unknown如实；不以PDF creationDate冒充发布日期",
    "I-1原字节永久loss（未找回）——resolution以独立审阅的supersession处置，旧hash/签名永久保留",
    "business_retries_to_green维持unknown"
]
cf = r["changed_files"]
have = {e["path"] for e in cf}
# runtime SHA 更新（白名单修复演进）
for e in cf:
    if e["path"] == "services/unified_runtime.py":
        e["sha256"] = sha("services/unified_runtime.py")
        e["evolution"]["new_sha256"] = sha("services/unified_runtime.py")
        e["evolution"]["change"] += "；rev3：叙述数字白名单纳入local_sources事实（修复registry引用误翻verification_failed）"
adds = [
    ("docs/implementation/U2-03/probes/probe_u2_03_semantics_rev3.py", "new_probe"),
    ("docs/implementation/U2-03/revisions/turn22/execution_report.json", "archive_b22_rev2"),
    ("docs/implementation/U2-03/revisions/turn22/execution_report.md", "archive_b22_rev2"),
    ("docs/implementation/U2-03/revisions/turn22/source_registry.json", "archive_b22_registry"),
    ("docs/implementation/U2-03/revisions/turn22/record_fix_rev2.py", "archive_b22_fix_script"),
    ("docs/implementation/U2-03/revisions/turn22/recovery_candidate.json", "archive_b22_recovery_search"),
    ("docs/implementation/U2-03/revisions/turn22/render_manifest.json", "archive_b22_render_manifest"),
    ("docs/implementation/U2-03/evidence/stage_manifest.json", "evidence_tree_index"),
    ("docs/implementation/U2-03/record_fix_rev3.py", "record_fix_script"),
    ("docs/implementation/U2-03/evidence/u2_report_preflight_stdout_rev3.txt", "evidence_preflight"),
    ("docs/implementation/U2-03/evidence/u2_gate_baseline_stdout_rev3.txt", "evidence_gate"),
]
for path, kind in adds:
    if path not in have and os.path.isfile(os.path.join(REPO, path)):
        cf.append({"path": path, "sha256": sha(path), "kind": kind})
for f in sorted(os.listdir(os.path.join(REPO, "docs/implementation/U2-03/revisions/turn22"))):
    rel = "docs/implementation/U2-03/revisions/turn22/" + f
    if f.endswith(".png") and rel not in have:
        cf.append({"path": rel, "sha256": sha(rel), "kind": "archive_b22_render_png"})
r["written_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

with open(REPORT, "w", encoding="utf-8", newline="\n") as f:
    json.dump(r, f, ensure_ascii=False, indent=1)
    f.write("\n")

md_path = os.path.join(U2, "execution_report.md")
md = open(md_path, encoding="utf-8").read()
md = md.replace("# U2-03 执行报告 rev2：渲染完成+语义修正（turn22；I-1 blocked）",
                "# U2-03 执行报告 rev3：I-1 supersession处置+语义回归（turn23；unblock）")
md = md.replace("**actual_execution_turn=22**（前次 CLOSED21；I-1 未恢复→blocked，ready=false 如实）",
                "**actual_execution_turn=23**（前次 CLOSED22；I-1 经 C23 独立 PASS 的 reviewed-evidence supersession 正式处置：adopted a1c04729…→39149597…，reviewSHA 144dcd42…，baseline exit0 恢复；原字节永久loss如实）")
md = md.replace("## ⚠️ I-1 状态（rev2）：本地未恢复→blocked",
                "## ✅ I-1 处置（rev3）：resolved_by_reviewed_evidence_supersession\n- resolution.json adoption=adopted；C23独立fresh 20/20（仅tmp_root异）；old hash/签名永久保留；checker零放宽；baseline exit0（645+9）。原字节未找回=永久loss局限如实。\n\n## ⚠️ I-1 B22态（历史，原样保留）")
md = md.replace("## blocked 状态\n- **ready_for_review=false**（按root指令不假写true）：I-1原件未恢复，baseline exit1 阻塞维持；待root统一恢复/裁定后再交C23。",
                "## rev3 语义回归\n- RT07（formal原形态）+CE01（supervisor）最小回归：attempt1 发现真实缺陷（registry事实未入叙述白名单→verification_failed）→runtime白名单纳入local_sources（授权内）→attempt2 RT07 published+CE01 published 4行（真实Doris ReportSHA/FactRefs守卫通过）。两棵树+全部迭代保留。\n- **SQLite对齐（实现事实）**：14次真实HTTP尝试 vs unified_turns仅3行/16conv——research/supervisor模式不落turn store（如实）；HTTP响应JSON 14/14为主要记录。\n- 根JSON文件/覆盖turn/持久化turn/conv四口径分列沿用；旧阶段46/36与本阶段14独立不混。\n\n## blocked 状态（已解除）\n- rev3：I-1 supersession处置完成、baseline exit0、ready=true；原48完整复验留待本项有效pass之后。")
md += "\n\n---\nrecord_fix_rev3.py 生成；I-1 resolution/review/proposal SHA 与新旧源演进见 JSON。\n"
with open(md_path, "w", encoding="utf-8", newline="\n") as f:
    f.write(md)
print("rev3 unblock report written; changed_files:", len(cf))
