# -*- coding: utf-8 -*-
"""record_fix_rev2.py — B21→rev2 blocked报告（渲染完成+语义修正+I-1未恢复如实）。"""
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
if r["revision"] == "rev1":
    r["revision"] = "rev8_style_followup_rev2"  # placeholder removed below
    r["revision"] = "rev2"
    r["actual_execution_turn"] = 22
    r["executor"]["actual_execution_turn"] = 22
    r["executor"]["prev_closed_turn"] = 21
# 自洽修正（可重入）：registry本轮语义修正后SHA更新；移除误引用U2-02路径项
for e in r["changed_files"]:
    if e["path"] == "docs/implementation/U2-03/source_registry.json":
        e["sha256"] = sha("docs/implementation/U2-03/source_registry.json")
        e["kind"] = "new_registry_semantics_updated_rev2"
        e["note"] = "rev2修正IBGE Volume/Receita Nominal列语义（maio −3,8=Volume环比、并列−3,7名义收入；junho同）"
r["changed_files"] = [e for e in r["changed_files"]
                       if e["path"] != "docs/implementation/U2-03/probes/persisted_turn_audit_rev7.py"]

r["revision"] = "rev8_style_followup_rev2"  # placeholder removed below
r["revision"] = "rev2"
r["actual_execution_turn"] = 22
r["executor"]["actual_execution_turn"] = 22
r["executor"]["prev_closed_turn"] = 21
r["stage_title"] = "研究证据补强（rev2：渲染完成+registry volume/nominal语义修正；I-1未恢复→blocked）"
r["blocked"] = {
    "status": "blocked_on_I1_original_recovery",
    "reason": "原批准证据字节（a1c04729…）本地无可信副本；mkdtemp 62^8 随机名不可按M4先例枚举；按root指令不自行裁定豁免、不改ledger/绑定/校验器",
    "evidence": "docs/implementation/U2-03/recovery_candidate.json（搜索链6源+可行性分析）",
    "gate_baseline": "exit 1 维持（stdout留证）",
    "author_writes_original_path": False
}
r["render_completed"] = {
    "tool": "pypdfium2 via root bundled runtime（无系统/全局新依赖）",
    "pages_total_reconfirmed": {"ws36": 45, "ws38": 39},
    "renders": "7 PNG（WS36物理页1/8/9+WS38物理页1/8/11/12；scale=1.5）",
    "manifest": "docs/implementation/U2-03/evidence/render/render_manifest.json（逐PNG SHA+bytes）",
    "page_mapping_note": "PDF物理页1-based；印刷页差异按原indicators.json口径区分；完整整页渲染（含图表/脚注/来源/样本范围），未裁剪未OCR"
}
r["registry_semantics_fix"] = {
    "finding": "IBGE PMS对比表头=Período|Variação(%): **Volume**|**Receita Nominal** 两列——maio −3,8 与 junho +6,6 均为 **Volume指数环比**（标题同证：'cai 3,8% frente a abril'/'sobe 6,6% frente a maio'）；rev1 registry误标'nominal'已修正",
    "adjacent_columns": "maio Receita Nominal环比=−3,7；junho=6,4（第二列，不同指标不得混标）",
    "webshoppers_discipline": "实绩(1S2018 R$23,6bi p11/1S2017 R$21bi p8) vs Ebit预期(2018全年 120M单/R$445 p8, estimation标注) 已分列；1S期别口径保持；全国行业≠Olist",
    "registry_updated_sha256": sha("docs/implementation/U2-03/source_registry.json")
}
r["i1_recovery"] = {
    "conclusion": "本地未恢复（6源搜索无字节候选；mkdtemp随机名重建不可行——详见recovery_candidate.json）",
    "root_coordination": "候选文件未产生（无可信候选）；恢复权威=root；原路径未写回",
    "baseline": "维持 exit 1 阻塞"
}
r["ready_for_review"] = False
r["ready_note"] = "blocked：I-1原件恢复未成功（按root指令不假写ready）；渲染+语义修正已完成可核；待root恢复/裁定后再交C23"
cf = r["changed_files"]
have = {e["path"] for e in cf}
adds = [
    ("docs/implementation/U2-03/revisions/turn21/execution_report.json", "archive_b21_rev1"),
    ("docs/implementation/U2-03/revisions/turn21/execution_report.md", "archive_b21_rev1"),
    ("docs/implementation/U2-03/revisions/turn21/source_registry.json", "archive_b21_rev1_registry"),
    ("docs/implementation/U2-03/revisions/turn21/unified_runtime.py", "archive_b21_runtime"),
    ("docs/implementation/U2-03/revisions/turn21/unified_source_registry.py", "archive_b21_helper"),
    ("docs/implementation/U2-03/revisions/turn21/verify_originals.py", "archive_b21_probe"),
    ("docs/implementation/U2-03/revisions/turn21/extract_fact_fields.py", "archive_b21_probe"),
    ("docs/implementation/U2-03/revisions/turn21/extract_ipca.py", "archive_b21_probe"),
    ("docs/implementation/U2-03/revisions/turn21/render_key_pages.py", "archive_b21_probe_late"),
    ("docs/implementation/U2-03/probes/render_key_pages.py", "new_probe"),
    ("docs/implementation/U2-03/evidence/render/render_manifest.json", "evidence_render"),
    ("docs/implementation/U2-03/recovery_candidate.json", "evidence_recovery_search"),
    ("docs/implementation/U2-03/record_fix_rev2.py", "record_fix_script"),
]
for path, kind in adds:
    if path not in have and os.path.isfile(os.path.join(REPO, path)):
        cf.append({"path": path, "sha256": sha(path), "kind": kind})
render_dir = os.path.join(REPO, "docs/implementation/U2-03/evidence/render")
for f in sorted(os.listdir(render_dir)):
    if f.endswith(".png"):
        rel = "docs/implementation/U2-03/evidence/render/" + f
        if rel not in have:
            cf.append({"path": rel, "sha256": sha(rel), "kind": "evidence_render_png"})
r["written_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

with open(REPORT, "w", encoding="utf-8", newline="\n") as f:
    json.dump(r, f, ensure_ascii=False, indent=1)
    f.write("\n")

# MD 一致性更新
md_path = os.path.join(U2, "execution_report.md")
md = open(md_path, encoding="utf-8").read()
md = md.replace("# U2-03 执行报告 rev1：研究证据补强（turn21）",
                "# U2-03 执行报告 rev2：渲染完成+语义修正（turn22；I-1 blocked）")
md = md.replace("**actual_execution_turn=21**（前次 CLOSED20）",
                "**actual_execution_turn=22**（前次 CLOSED21；I-1 未恢复→blocked，ready=false 如实）")
md = md.replace("## ⚠️ 事故 I-1（如实升级root）",
                "## ⚠️ I-1 状态（rev2）：本地未恢复→blocked\n- 搜索链6源+可行性分析见 recovery_candidate.json（M4先例时间戳枚举对mkdtemp 62^8不可行；无候选交root）；原路径未写回；baseline维持exit 1。\n\n## ⚠️ 事故 I-1（B21原始陈述，原样保留）")
md = md.replace("## 原件核验（7/7）",
                "## 渲染完成（rev2新增）\n- 7 PNG：WS36物理页1/8/9+WS38物理页1/8/11/12（pypdfium2经root bundled runtime；页总数45/39复证；逐PNG SHA入 render/render_manifest.json；完整整页未裁剪未OCR；物理页/印刷页口径区分）。\n- **registry语义修正**：IBGE PMS表头=Volume|Receita Nominal——−3,8/+6,6 均为Volume指数环比（标题同证），rev1误标nominal已改；并列列−3,7/6,4为名义收入环比不得混标；Webshoppers实绩vs预期vs 1S期别已分列。\n\n## 原件核验（7/7）")
md = md.replace("## 局限\n",
                "## blocked 状态\n- **ready_for_review=false**（按root指令不假写true）：I-1原件未恢复，baseline exit1 阻塞维持；待root统一恢复/裁定后再交C23。\n\n## 局限\n")
md += "\n\n---\nrecord_fix_rev2.py 生成；changed_files/SHA 见 JSON（含渲染PNG逐件、recovery_candidate、turn21归档16件）。\n"
with open(md_path, "w", encoding="utf-8", newline="\n") as f:
    f.write(md)
print("rev2 blocked report written; changed_files:", len(cf))
