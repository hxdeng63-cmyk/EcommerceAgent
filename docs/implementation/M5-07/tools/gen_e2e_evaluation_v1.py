# -*- coding: utf-8 -*-
"""M5-07 正式 40 评测汇总生成器（所有权：docs/implementation/M5-07/tools/gen_e2e_evaluation_v1.py，新文件）。

纪律：只读 run_manifest.json + 已冻结 grader_v2 公开接口的 verdicts（不改判据/不丢例/不隐藏
hardblock）；40 ID 唯一完整、24 分母固定；失败/超时/澄清/不可判分如实入册；不绑动态文件；
不索引报告自身。输出 e2e_evaluation.json/.md（v1）。"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
M5_DIR = HERE.parent
REPO = HERE.parents[3]


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--out-dir", default=str(M5_DIR))
    a = ap.parse_args()
    run_dir = Path(a.run_dir)
    out_dir = Path(a.out_dir)

    # 1) 判分（已冻结 grader_v2 公开接口）
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / "services"))
    from evaluation.commerce.grader_v2.grader import Grader
    g = Grader()  # frozen_inputs SHA 校验（漂移即拒绝）
    run = g.load_run(run_dir)
    verdicts = g.grade(run)
    v_path = run_dir / "grader_verdicts.json"
    v_path.write_text(json.dumps(verdicts, ensure_ascii=False, indent=1), encoding="utf-8")

    # 2) 运行事实（只读 manifest）
    manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    s = verdicts["summary"]
    biz = [v for v in verdicts["per_case"] if v["category"] == "valid_business"]
    by_id = {v["id"]: v for v in verdicts["per_case"]}

    # 3) 真实模型/调用计数（从 run_manifest trace 计数器聚合）
    agg_counters = {"model_attempts": 0, "llm_responses": 0, "drafts_schema_valid": 0,
                     "plans_contract_valid": 0, "rule_shortcut_used": 0, "kb_retrievals": 0}
    model_ids = set()
    http_posts = 0
    for cid, ce in (manifest.get("cases") or {}).items():
        http_posts += 1
        c = ce.get("counters") or {}
        for k in agg_counters:
            if isinstance(c.get(k), int):
                agg_counters[k] += c[k]
        mi = ce.get("model_identity")
        if mi:
            model_ids.add(json.dumps(mi, ensure_ascii=False, sort_keys=True))
    harness_cases = manifest.get("harness") or {}
    fault_zero_model = [cid for cid in harness_cases
                         if cid in ("ACC-F-01", "ACC-F-02", "ACC-F-04")]

    target_achieved = (s["business_correct_counted"] >= 22
                        and not s["g5_blocked_by_wrong_success"])

    ev = {
        "record_type": "M5-07 首次正式 40 端到端评测（v1；判据=grader_v2 冻结；非自批；"
                        "ready 语义=提交独立审批）",
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "run": {
            "run_id": manifest.get("run_id"), "run_dir": str(run_dir),
            "round": manifest.get("round"), "mode": manifest.get("mode"),
            "serve_entry": manifest.get("question_sources") and "cohort_v1",
            "instances": manifest.get("instances"),
            "abort": manifest.get("abort"),
            "shared_unchanged": manifest.get("shared_unchanged"),
            "frozen_inputs_at_run": manifest.get("frozen_inputs"),
        },
        "labels": {"label_source": "agent_assisted", "human_confirmed": False,
                    "blind_test": "非全新盲测（暴露史见 cases FREEZE.md §5）",
                    "human_gold": "未做",
                    "original_v1_full_g5_complete": False},
        "denominators": {
            "business_24": 24, "clarify_out_of_scope_8": 8, "fault_lifecycle_8": 8,
            "note": "失败/超时/clarify 计入分母不剔除；24 分母固定"},
        "summary": s,
        "target": {"minimum_correct": 22, "business_correct_counted": s["business_correct_counted"],
                    "aggregate_90pct_required": ">=22/24 且零 wrong-success",
                    "target_achieved": target_achieved,
                    "hard_blocks": s["hard_block_cases"],
                    "wrong_success_count": len(s["hard_block_cases"])},
        "per_case": verdicts["per_case"],
        "real_model_calls": {
            "counters_aggregate": agg_counters,
            "rule_shortcut_used_note": "恒 0（planner 无规则快捷入口；统计位保留）",
            "model_identity": sorted(model_ids),
            "http_posts": http_posts,
            "boundary_http_posts": sum(1 for cid, ce in (manifest.get("cases") or {}).items()
                                        if ce.get("instance") == "boundary"),
            "caller_vs_http": "caller 方法（runner POST）与真正 HTTP 发送一致：Invoke/urllib 实发；"
                               "embedding 调用客户端/服务端 unknown（RAGFlow 服务端计数不可见，如实）",
            "fault_zero_model_cases": fault_zero_model,
            "preformal_manual_plan_probes": "不计入本正式成绩（分列：Temp 预检任务）",
        },
        "failures_and_gaps": [
            {"id": v["id"], "outcome_class": v["outcome_class"],
             "dims": {k: d["verdict"] for k, d in v["dims"].items()},
             "notes": v["notes"][:4]}
            for v in verdicts["per_case"]
            if v["outcome_class"] not in ("correct", "pass")
        ],
        "harness_observation": {cid: {"checks": rec.get("checks"),
                                       "harness_error": rec.get("harness_error")}
                                 for cid, rec in harness_cases.items()},
        "grader_binding": "evaluation/commerce/grader_v2/binding.json（v2 冻结判据；"
                           "formal 期间零改动）",
        "not_done": ["原 V1 完整 G5（人工金标/六类全覆盖/生产集群/MarketingFunnel 入仓等）",
                      "十项采集清单 docs/data_sources/checklist.md 10/10=采集与审批，非全部入仓",
                      "原件指标仍 8/20"],
    }

    # 输出指纹
    ev["fingerprints"] = {
        "run_manifest": sha_bytes(run_dir / "run_manifest.json"),
        "grader_verdicts": sha_bytes(v_path),
        "freeze_manifest_active": sha_bytes(REPO / "evaluation/commerce/grader_v2/freeze_manifest.json"),
        "cases_acceptance": sha_bytes(REPO / "evaluation/commerce/cases/acceptance/cases.json"),
        "no_self_reference": "本评测不含自身 hash",
    }

    out_json = out_dir / "e2e_evaluation.json"
    out_json.write_text(json.dumps(ev, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": True, "summary": s, "target_achieved": target_achieved,
                       "out": str(out_json)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
