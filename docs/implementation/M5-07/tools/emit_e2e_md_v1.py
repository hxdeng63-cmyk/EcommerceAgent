# -*- coding: utf-8 -*-
"""e2e_evaluation.md 同源发射器（读 e2e_evaluation.json + diagnosis.json + run_manifest 原文，
不改判据不丢例）。所有权：docs/implementation/M5-07/tools/emit_e2e_md_v1.py。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]


def main() -> int:
    ev = json.loads((REPO / "docs/implementation/M5-07/e2e_evaluation.json")
                     .read_text(encoding="utf-8"))
    diag_path = REPO / "Temp/m5_07_formal_round1/diagnosis.json"
    diag = json.loads(diag_path.read_text(encoding="utf-8")) if diag_path.exists() else {}
    cls = diag.get("classification") or {}
    s = ev["summary"]
    md = []
    md.append(f"# M5-07 首次正式 40 端到端评测（{ev['run']['run_id']}）")
    md.append("")
    md.append(f"- generated_at_utc：{ev['generated_at_utc']}；判据：grader_v2 冻结（formal 期间零改动）")
    md.append(f"- 标签：agent_assisted；human_confirmed=false；非盲测（暴露史在案）；人工金标未做；"
               f"**original_v1_full_g5_complete=false**")
    md.append(f"- **target_achieved={ev['target']['target_achieved']}**"
               f"（correct {ev['target']['business_correct_counted']}/24，需 ≥22；"
               f"wrong-success hard block={ev['target']['wrong_success_count']}）——如实呈交，不放宽")
    md.append("")
    md.append("## 汇总（冻结判据原样）")
    md.append("")
    md.append("| 项 | 值 |")
    md.append("|---|---|")
    for k in ("business_denominator", "business_correct_counted", "target_min_correct",
               "target_arithmetic", "g5_blocked_by_wrong_success"):
        md.append(f"| {k} | {s.get(k)} |")
    md.append("| clarify_8 pass | " + str(s['clarify_8']['pass']) + "/" + str(s['clarify_8']['denominator']) + " |")
    md.append("")
    md.append("## 逐例（40 ID 唯一完整；失败/超时/澄清/不可判分如实入册）")
    md.append("")
    md.append("| case | outcome | counted | hard_block | 归因类别（作者分析） | 摘要 |")
    md.append("|---|---|---|---|---|---|")
    for v in ev["per_case"]:
        d = cls.get(v["id"]) or {}
        note = (v["notes"][0][:60] if v["notes"] else "")
        md.append(f"| {v['id']} | {v['outcome_class']} | {v.get('numerator_counted')} | "
                   f"{v.get('hard_block')} | {d.get('category', '')} | {note} |")
    md.append("")
    md.append("## 真实模型/调用计数（聚合）")
    md.append("")
    for k, val in ev["real_model_calls"]["counters_aggregate"].items():
        md.append(f"- {k}：{val}")
    md.append(f"- http_posts：{ev['real_model_calls']['http_posts']}"
               f"（boundary={ev['real_model_calls']['boundary_http_posts']}）；"
               f"零模型注入实例：{ev['real_model_calls']['fault_zero_model_cases']}")
    md.append(f"- model_identity：{ev['real_model_calls']['model_identity']}")
    md.append(f"- caller/HTTP/embedding 分列：{ev['real_model_calls']['caller_vs_http']}")
    md.append("")
    md.append("## 归因图例（作者分析；判分未改）")
    md.append("")
    for k, t in (diag.get("category_legend") or {}).items():
        md.append("- " + k + "：" + t)
    md.append("")
    md.append("## 未做与边界")
    md.append("")
    for nd in ev["not_done"]:
        md.append(f"- {nd}")
    md.append("")
    out = REPO / "docs/implementation/M5-07/e2e_evaluation.md"
    out.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(out)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
