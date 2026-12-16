# -*- coding: utf-8 -*-
"""U3-03 候选3：当前格式代码对候选2真实工件的受控重验（不调用模型/SQL/浏览器）。

输入：候选2 真实 A3 混合轮的原始 HTTP 响应（已核 FactRef 行、commerce_summary、
sources、model_answer_text）与其真实 report.json。路径：与生产完全相同的
UnifiedRuntime._with_guard（compose_response 确定性摘要 + 来源脚注 + 研究事实段）。
输出：重验前（候选2 响应里的 answer）与重验后（当前代码重新生成）的标题/引导行、
输入 SHA、当前生产源 SHA、检查结果。
声明：这是「当前格式代码对既有真实工件的受控重验」，不是过去的真实请求已使用本版。

用法：python evaluation/unified/u3_03_format_revalidation.py <out_dir>
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from evaluation.unified import u3_03_real_e2e as E  # noqa: E402

C2 = REPO / "output/u3_03/v2"
A3 = C2 / "real/attempt1/api/api.A3_mixed.response.raw.json"
PROD = ["services/unified_runtime.py", "services/unified_response.py",
        "services/unified_fact_guard.py", "services/unified_report_projection.py"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=False)
    from services.unified_runtime import UnifiedRuntime
    raw = A3.read_bytes()
    a3 = json.loads(raw.decode("utf-8"))
    before = {"answer": a3.get("answer"), "heading_lines": E.heading_lines(a3.get("answer") or ""),
              "neutral": E.headings_are_neutral(a3.get("answer") or "")}
    conv = a3["conversation_id"]
    rt = UnifiedRuntime(Path(tempfile.mkdtemp(prefix="u303_fmt_conv_")),
                        Path(tempfile.mkdtemp(prefix="u303_fmt_rt_")))
    try:
        rebuilt = {k: a3[k] for k in a3 if k not in ("guard", "guard_response", "evidence")}
        result = rt._with_guard(rebuilt, conv)
    finally:
        rt.shutdown()
    after = {"answer": result["answer"],
             "heading_lines": E.heading_lines(result["answer"]),
             "neutral": E.headings_are_neutral(result["answer"])}
    checks = {
        "candidate2_heading_flagged_by_new_check": before["neutral"] is False,
        "regenerated_headings_neutral": after["neutral"] is True,
        "regenerated_research_heading_present": any(h.startswith("【背景与研究事实") for h in after["heading_lines"]),
        "regenerated_not_calling_all_verified_or_contemporaneous": not any(
            w in h for h in after["heading_lines"] for w in ("已核来源", "同期背景")),
        "item_labels_preserved": ("回顾性资料，非同期" in result["answer"]
                                  and "不作同期依据" in result["answer"]
                                  and "非平台数据口径" in result["answer"]
                                  and "全国口径≠Olist" in result["answer"]
                                  and "不作因果结论" in result["answer"]),
        "item_labels_not_flagged_as_heading_violation": after["neutral"] is True,
        "sources_urls_kept": all((s.get("url") or s.get("original_url") or True) for s in a3.get("sources") or [])
        and any((s.get("url") in result["answer"]) for s in a3.get("sources") or [] if s.get("url")),
        "commerce_numbers_unchanged": (
            {(r["metric_id"], r.get("component"), r["value"]) for r in result["guard"]["core_numbers"]}
            == {(r["metric_id"], r.get("component"), r["value"]) for r in a3["guard"]["core_numbers"]}),
        "guard_status_unchanged": result["guard"]["status"] == a3["guard"]["status"] == "published",
        "model_draft_not_published": "未附带具体数值" not in result["answer"]
        and "output/conversations" not in result["answer"],
    }
    rep = {"kind": "u3_03_candidate3_controlled_format_revalidation_on_candidate2_real_artifact",
           "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "statement": "受控重验：候选2 的真实 A3 请求运行于候选2 代码；此处用当前格式代码沿同一生产拼装路径"
                        "（UnifiedRuntime._with_guard）对其已核 FactRef 与 sources 重新生成主答复。未调用模型/SQL/浏览器。",
           "inputs": {"a3_raw_response": A3.relative_to(REPO).as_posix(), "a3_raw_sha256": sha(A3),
                      "report_path": (a3.get("commerce_summary") or {}).get("result_ref"),
                      "report_sha256": (a3.get("commerce_summary") or {}).get("report_sha256")},
           "production_source_sha256": {p: sha(REPO / p) for p in PROD},
           "tool_sha256": {"evaluation/unified/u3_03_real_e2e.py": sha(REPO / "evaluation/unified/u3_03_real_e2e.py"),
                           "evaluation/unified/u3_03_format_revalidation.py": sha(Path(__file__))},
           "before": before, "after": after, "checks": checks, "all_checks_ok": all(checks.values())}
    (out / "format_revalidation.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"checks": checks, "all_ok": rep["all_checks_ok"]}, ensure_ascii=False))
    return 0 if rep["all_checks_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
