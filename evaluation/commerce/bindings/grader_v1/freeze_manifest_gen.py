"""M5-07 freeze manifest 生成器（所有权：evaluation/commerce/bindings/grader_v1/，新文件）。

职责：生成/更新 freeze_manifest.json——对 grader_v1 层、harness 层、runner 层、测试层、
被绑定生产源（字段映射依据，只读核）逐文件实算 sha256/bytes。manifest 不含自身 hash（无自指）。
运行一次即封存；此后任何被绑文件字节变化都会被 validate_grader.py 检出。
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]

# 分层绑定清单（相对 REPO 路径）
LAYERS = {
    "case_layer_frozen": [
        "evaluation/commerce/cases/manifest.json",
        "evaluation/commerce/cases/acceptance/cases.json",
        "evaluation/commerce/cases/development/cases.json",
        "evaluation/commerce/cases/FREEZE.md",
        "evaluation/commerce/cases/oracle/m5_source_oracles.py",
        "evaluation/commerce/cases/oracle/results/m5_source_oracles.json",
        "evaluation/commerce/cases/oracle/validate_cases.py",
    ],
    "api_binding_layer_adopted": [
        "evaluation/commerce/bindings/api_v1/binding.json",
        "evaluation/commerce/bindings/api_v1/manifest.json",
        "evaluation/commerce/bindings/api_v1/resolution.json",
        "evaluation/commerce/bindings/api_v1/validate_bindings.py",
        "evaluation/commerce/bindings/api_v1/README.md",
    ],
    "grader_v1_layer": [
        "evaluation/commerce/bindings/grader_v1/binding.json",
        "evaluation/commerce/bindings/grader_v1/grader.py",
        "evaluation/commerce/bindings/grader_v1/validate_grader.py",
        "evaluation/commerce/bindings/grader_v1/column_probe.py",
        "evaluation/commerce/bindings/grader_v1/column_shapes_evidence.json",
        "evaluation/commerce/bindings/grader_v1/resolution.json",
        "evaluation/commerce/bindings/grader_v1/harness_resolution.json",
        "evaluation/commerce/bindings/grader_v1/README.md",
    ],
    "superseded_prefreeze1_layer": [
        "docs/implementation/M5-07/superseded/prefreeze1/binding.json",
        "docs/implementation/M5-07/superseded/prefreeze1/grader.py",
        "docs/implementation/M5-07/superseded/prefreeze1/README.md",
        "docs/implementation/M5-07/superseded/prefreeze1/resolution.json",
        "docs/implementation/M5-07/superseded/prefreeze1/freeze_manifest.json",
        "docs/implementation/M5-07/superseded/prefreeze1/superseded_index.json",
    ],
    "completion_plan_layer": [
        "docs/implementation/M5-07/prefreeze_cohort_plan.json",
        "docs/implementation/M5-07/prefreeze_cohort_plan.md",
    ],
    "harness_layer": [
        "evaluation/commerce/harness/harness_serve_entry.py",
        "evaluation/commerce/harness/commerce_fault_harness.py",
    ],
    "runner_layer": [
        "evaluation/commerce/runner/run_formal40.py",
    ],
    "tests_layer": [
        "tests/commerce/test_e2e_grader_offline.py",
        "tests/commerce/test_e2e_harness_guards.py",
        "tests/commerce/test_e2e_runner_static.py",
    ],
    "source_bindings_readonly": [
        "services/commerce_facade.py",
        "services/doris_client.py",
        "services/monthly_analysis.py",
        "services/logistics_review_analysis.py",
        "services/commerce_worker.py",
        "services/commerce_tasks.py",
        "api/commerce_app.py",
        "api/commerce_router.py",
        "services/commerce_tx.py",
        "services/commerce_reports.py",
        "services/commerce_contracts.py",
        "services/commerce_model.py",
        "services/commerce_events.py",
        "services/review_retrieval.py",
        "services/m4_release.py",
        "agent/commerce/graph.py",
        "agent/commerce/nodes.py",
        "agent/commerce/planner.py",
        "scripts/smoke/commerce_api_serve.py",
    ],
    "reference_only_not_binding": [
        "Temp/m5_formal_grader_preflight/preflight.json",
        "Temp/m5_formal_grader_preflight/preflight.md",
        "Temp/m5_formal_grader_preflight/immutable_sources.json",
        "Temp/m5_e2e_comparator_preflight/preflight.json",
        "Temp/m5_e2e_comparator_preflight/compare_probe.py",
    ],
}

ADOPTION_RECORDS = [
    "docs/implementation/runtime/M5_case_adoption.json",
    "docs/implementation/runtime/M5_api_binding_adoption.json",
]


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    out = HERE / "freeze_manifest.json"
    if out.exists():
        print(
            json.dumps(
                {
                    "ok": False,
                    "abort": f"freeze_manifest.json 已存在（不可覆盖；如确需变更须走归档+重新审批流程）: {out}",
                },
                ensure_ascii=False,
            )
        )
        return 2
    manifest = {
        "record_type": "M5-07 draft2 索引 manifest（root 纠偏后 v2 严格判据层字节索引；root 未接受前"
        "仅为草稿，非正式 freeze；含 superseded/prefreeze1 原字节留史层）",
        "sealed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "author_session": "session-4316ebee-7e21-4fd3-91b5-275620556914",
        "author_origin_job": "hub-24-mxalr9xv",
        "round_scope": "round1 仅构建+自测+封存；正式 40 未执行（明令）",
        "frozen_inputs_consistency": {
            "case_manifest_sha": sha_bytes(REPO / "evaluation/commerce/cases/manifest.json"),
            "api_binding_manifest_sha": sha_bytes(REPO / "evaluation/commerce/bindings/api_v1/manifest.json"),
            "adoption_records": {p: sha_bytes(REPO / p) for p in ADOPTION_RECORDS},
        },
        "layers": {},
        "not_binding": [
            "m5_status.json",
            "HANDOFF.md",
            "docs/implementation/M5_checklist.md",
            "leader_continuation/技术方案同步记录",
            "本阶段自身 review/completion/live-session/current pointer",
            "未来 release pointer/动态台账",
            "报告自指",
        ],
        "no_self_reference": "本 manifest 不含自身 hash",
        "validation_entry": "evaluation/commerce/bindings/grader_v1/validate_grader.py（exit 0=全过）",
    }
    missing = []
    for layer, files in LAYERS.items():
        entries = {}
        for rel in files:
            p = REPO / rel
            if not p.exists():
                missing.append(rel)
                continue
            entries[rel] = sha_bytes(p)
        manifest["layers"][layer] = entries
    if missing:
        manifest["missing"] = missing
        out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({"ok": False, "missing": missing}, ensure_ascii=False))
        return 1
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(len(v) for v in manifest["layers"].values())
    print(
        json.dumps(
            {"ok": True, "out": str(out), "files_sealed": total, "sealed_at": manifest["sealed_at_utc"]},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
