"""M5-07 freeze manifest v2 生成器（所有权：evaluation/commerce/grader_v2/freeze_manifest_gen.py，新文件）。

封存范围（root 指令）：40 字段/状态/partial 策略（binding v2）、故障 harness、生产 variant
helper/launcher/所用已批模板、旧已批 sourceSHA、投影授权与本回合预检证据、独立审计来源。
manifest 不含自身 hash（无自指）；不绑 root 动态状态文件。生成一次即封存候选；root 机械核验
后作为首次正式 40 的判据基线。"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]

LAYERS = {
    "grader_v2_active_layer": [
        "evaluation/commerce/grader_v2/binding.json",
        "evaluation/commerce/grader_v2/grader.py",
        "evaluation/commerce/grader_v2/validate_grader.py",
        "evaluation/commerce/grader_v2/column_shapes_evidence.json",
        "evaluation/commerce/grader_v2/harness_resolution.json",
        "evaluation/commerce/grader_v2/resolution.json",
        "evaluation/commerce/grader_v2/README.md",
    ],
    "production_projection_layer": [
        "services/commerce_report_surface_v1.py",
        "scripts/smoke/commerce_api_serve_cohort_v1.py",
    ],
    "approved_templates_used_readonly": [
        "services/sql/m4_stats_cohort.sql",
        "services/sql/m4_stats_global_all.sql",
        "services/sql/m4_m13_global.sql",
    ],
    "production_source_deps_readonly": [
        "services/m4_doris_client.py",
        "services/m4_query_filters.py",
        "services/logistics_review_analysis.py",
        "services/commerce_facade.py",
        "services/commerce_reports.py",
        "services/commerce_contracts.py",
        "services/commerce_worker.py",
        "services/commerce_tasks.py",
        "api/commerce_app.py",
        "api/commerce_router.py",
        "api/static/commerce/commerce.js",
        "api/static/commerce/index.html",
        "scripts/smoke/commerce_api_serve.py",
        "agent/commerce/graph.py",
        "agent/commerce/nodes.py",
        "agent/commerce/planner.py",
        "services/doris_client.py",
        "services/monthly_analysis.py",
        "services/m4_release.py",
        "services/review_retrieval.py",
        "services/commerce_model.py",
        "services/commerce_events.py",
        "services/commerce_tx.py",
    ],
    "harness_layer": [
        "evaluation/commerce/harness/harness_serve_entry.py",
        "evaluation/commerce/harness/commerce_fault_harness.py",
    ],
    "runner_layer": [
        "evaluation/commerce/runner/run_formal40.py",
        "evaluation/commerce/runner/verify_projection_v1.py",
        "evaluation/commerce/runner/projection_sql_verification.json",
    ],
    "tests_layer": [
        "tests/commerce/test_report_surface_v1.py",
        "tests/commerce/test_e2e_grader_offline.py",
        "tests/commerce/test_e2e_harness_guards.py",
        "tests/commerce/test_e2e_runner_static.py",
    ],
    "frozen_case_layer": [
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
    "authorization_and_audit_layer": [
        "docs/implementation/runtime/M5-07_projection_v2_authorization.json",
        "Temp/m5_oracle_cohort_audit/audit.json",
        "Temp/m5_oracle_cohort_audit/audit.md",
        "Temp/m5_context_projection_preflight/preflight.json",
        "Temp/m5_context_projection_preflight/preflight.md",
        "Temp/m5_07_projection_preflight/implementation_preflight.json",
        "Temp/m5_07_projection_preflight/rate_fix_preflight.json",
        "docs/implementation/runtime/M5_snapshots/M5-07/before_production_extension/manifest.json",
        "docs/implementation/runtime/M5_snapshots/M5-07/before_global_rate_fix/manifest.json",
        "docs/implementation/M5-07/prefreeze_cohort_plan.json",
    ],
    "ui_evidence_layer": [
        "docs/implementation/M5-07/screenshots/projection_v1_ui_charts.png",
        "docs/implementation/M5-07/screenshots/projection_v1_ui_global_rate.png",
    ],
    "superseded_candidates_layer": [
        "docs/implementation/M5-07/superseded/prefreeze1/binding.json",
        "docs/implementation/M5-07/superseded/prefreeze1/grader.py",
        "docs/implementation/M5-07/superseded/prefreeze1/README.md",
        "docs/implementation/M5-07/superseded/prefreeze1/resolution.json",
        "docs/implementation/M5-07/superseded/prefreeze1/freeze_manifest.json",
        "docs/implementation/M5-07/superseded/prefreeze1/superseded_index.json",
        "docs/implementation/M5-07/superseded/runner_pre_projection_v2/run_formal40.py",
    ],
    "runbook_layer": [
        "docs/implementation/M5-07/commerce_cohort_v1_runbook.md",
    ],
}


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    out = HERE / "freeze_manifest.json"
    if out.exists():
        print(
            json.dumps(
                {"ok": False, "abort": f"freeze_manifest.json 已存在（不可覆盖；变更须归档+受影响重审）: {out}"},
                ensure_ascii=False,
            )
        )
        return 2
    manifest = {
        "record_type": "M5-07 v2 freeze manifest（root 投影授权框架内候选封存；root 机械核验后作为首次"
        "正式 40 判据基线；非成绩非审批；不可自指；不绑 root 动态状态）",
        "sealed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "author_session": "session-4316ebee-7e21-4fd3-91b5-275620556914",
        "author_origin_job": "hub-24-mxalr9xv",
        "variant": "commerce_api_cohort_v1",
        "authorization": "docs/implementation/runtime/M5-07_projection_v2_authorization.json",
        "production_surface": {
            "helper": "services/commerce_report_surface_v1.py",
            "launcher": "scripts/smoke/commerce_api_serve_cohort_v1.py",
            "seam": "04 run_commerce_graph(fns=...) + 05 create_app(runner=...)（零已批源改动）",
            "new_sql_templates": "0 个（全部复用已批模板；授权可选模板未使用）",
            "live_evidence": "Temp/m5_07_projection_preflight/implementation_preflight.json",
            "sql_verification": "evaluation/commerce/runner/projection_sql_verification.json（26/26 对独立锚）",
        },
        "grader_v1_candidate_status": "root 未接受（superseded_candidates_layer 留史）；不可用于 formal",
        "frozen_inputs_consistency": {
            "case_manifest_sha": sha_bytes(REPO / "evaluation/commerce/cases/manifest.json"),
            "api_binding_manifest_sha": sha_bytes(REPO / "evaluation/commerce/bindings/api_v1/manifest.json"),
        },
        "layers": {},
        "not_binding": [
            "m5_status.json",
            "HANDOFF.md",
            "docs/implementation/M5_checklist.md",
            "leader_continuation/技术方案同步记录",
            "本阶段自身 review/completion/live-session/current pointer",
            "未来 release pointer/动态台账",
            "本 manifest 自身（无自指）",
            "execution_report（报告绑 freeze，反向不自指）",
        ],
        "no_self_reference": "本 manifest 不含自身 hash",
        "validation_entry": "evaluation/commerce/grader_v2/validate_grader.py（exit 0=全过）",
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
