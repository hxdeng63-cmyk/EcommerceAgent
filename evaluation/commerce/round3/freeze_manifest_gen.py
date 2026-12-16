# -*- coding: utf-8 -*-
"""M5-07 round3 freeze manifest 生成器（所有权：evaluation/commerce/round3/freeze_manifest_gen.py，新文件）。

授权：docs/implementation/runtime/M5-07_repair_round3_authorization.json
（SHA=88eda45d55cd21e4f574ea31a9e5deff25eba4c0441169bd7e4b08c68b53d96e）。

封存范围（新命名空间，不改原 130 manifest）：
- adopted_130_layer：root 已采用 freeze v3（grader_v3/freeze_manifest.json，
  SHA=95688d5d259c70ca2bffa43148c1a256e4bfe4cbbd27bc354d4fc87a479672d5）的全部层，
  生成时逐 path 实算复核（当前版本零漂移才可封）；
- round3_new_layer：prompt v3 / policy_v3 / production_v3 / launcher_v3 / harness_v3
  （fault_harness_v3+health_probe_v3）/ runner_v3（runner+preflight）/ 新 tests /
  预检证据 / probe 集成冒烟证据；
- round3_authority_layer：round3 授权、review-2 负 snapshot（json+md）、root round2
  findings、gap 诊断、before_repair3 快照、两份 Temp 候选稳定产物；
- round2_baseline_layer：r2 run_manifest + grader_verdicts（原字节不动，只读引用）。

manifest 不含自身 hash（无自指）；不绑 root 动态状态/当前 review。生成一次即封存；
root 独立采用后作为正式 r3 判据基线。precision/criteria 不变；原 grader_v3 判据源不改。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]

ADOPTED_MANIFEST = REPO / "evaluation/commerce/grader_v3/freeze_manifest.json"
ADOPTED_SHA = "95688d5d259c70ca2bffa43148c1a256e4bfe4cbbd27bc354d4fc87a479672d5"

NEW_FILES = {
    "round3_new_layer": [
        "prompt/commerce/planner_system_v3.md",
        "services/commerce_planner_policy_v3.py",
        "services/commerce_production_v3.py",
        "scripts/smoke/commerce_api_serve_cohort_v3.py",
        "evaluation/commerce/harness_v3/commerce_fault_harness_v3.py",
        "evaluation/commerce/harness_v3/health_probe_v3.py",
        "evaluation/commerce/runner_v3/run_formal40_v3.py",
        "evaluation/commerce/runner_v3/preflight_round3_v3.py",
        "tests/commerce/test_round3_v3_modules.py",
        "evaluation/commerce/round3/validate_round3.py",
        "docs/implementation/M5-07/architecture_v4_cohort_v3_round3.md",
    ],
    "round3_evidence_layer": [
        "output/commerce/preflight_round3_v3/__LATEST__/preflight_result.json",
        "Temp/m5_repair_v2_checks/health_probe_integration_smoke.json",
    ],
    "round3_authority_layer": [
        "docs/implementation/runtime/M5-07_repair_round3_authorization.json",
        "docs/implementation/runtime/M5-07_review2_negative_snapshot.json",
        "docs/implementation/runtime/M5-07_review2_negative_snapshot.md",
        "docs/implementation/runtime/M5-07_round2_root_findings.json",
        "Temp/m5_round2_gap_diagnosis/diagnosis.json",
        "Temp/m5_round2_gap_diagnosis/diagnosis.md",
        "docs/implementation/runtime/M5_snapshots/M5-07/before_repair3/manifest.json",
        "Temp/m5_prompt_v3_candidate/planner_system_v3_candidate.md",
        "Temp/m5_prompt_v3_candidate/mechanical_check.json",
        "Temp/m5_harness_v3_health_candidate/candidate_files/health_probe_v3.py",
        "Temp/m5_harness_v3_health_candidate/candidate_results.json",
        "Temp/m5_harness_v3_health_candidate/evidence/h3c1_20261206T012958Z/health/health_pre.json",
        "Temp/m5_harness_v3_health_candidate/evidence/h3c1_20261206T012958Z/health/health_post.json",
        "Temp/m5_harness_v3_health_candidate/evidence/h3c1_20261206T012958Z/health/health_derived.json",
    ],
    "round2_baseline_layer": [
        "output/commerce/formalrun40_v2/r2_20261206T010806Z/run_manifest.json",
        "output/commerce/formalrun40_v2/r2_20261206T010806Z/grader_verdicts.json",
    ],
}

FROZEN_INPUT_ASSERT = {
    "evaluation/commerce/cases/acceptance/cases.json":
        "343f3ecf0a8a8aec08401776d37f47adf8ca35cbda9776128283ceb86a7d10d5",
    "evaluation/commerce/cases/oracle/results/m5_source_oracles.json":
        "baa0a7fc890e2afc5b323a5a4de07bb240599c1cb5813abc5c75c296f1870d5a",
    "evaluation/commerce/bindings/api_v1/binding.json":
        "f95d89e2dac730f884c46bc9bb3db05b3501ca50c1f129f7111a105b65dcb729",
}


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def resolve_latest() -> Path | None:
    d = REPO / "output/commerce/preflight_round3_v3"
    if not d.exists():
        return None
    runs = sorted(x for x in d.iterdir() if x.is_dir())
    return runs[-1] if runs else None


def main() -> int:
    out = HERE / "freeze_manifest.json"
    if out.exists():
        print(json.dumps({"ok": False,
                           "abort": f"freeze_manifest.json 已存在（不可覆盖；变更须归档+受影响重审）: {out}"},
                          ensure_ascii=False))
        return 2
    adopted_raw = ADOPTED_MANIFEST.read_bytes()
    adopted_sha = hashlib.sha256(adopted_raw).hexdigest()
    if adopted_sha != ADOPTED_SHA:
        print(json.dumps({"ok": False,
                           "abort": f"已采用 manifest SHA 漂移: {adopted_sha[:16]}… want {ADOPTED_SHA[:16]}…"},
                          ensure_ascii=False))
        return 1
    adopted = json.loads(adopted_raw.decode("utf-8"))

    manifest = {
        "record_type": "M5-07 round3 freeze manifest（review-2 BF-03/04/05 修复面重封存：prompt/policy/"
                        "production/launcher v3 + harness_v3/runner_v3[F-08 真实健康证据+单一填充路径] "
                        "+ 已采用130全量基线 + 候选采纳稳定产物 + root 授权；由生产集成作者生成交 root "
                        "独立采用；非成绩非审批；不可自指；不绑 root 动态状态；precision/criteria 不变；"
                        "原 grader_v3 判据源不改）",
        "sealed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "author_session": "session-c115d6a2-84c6-463e-acc9-8391cbc32f7a",
        "author_origin_job": "hub-29-mxarvqq2",
        "authorization": "docs/implementation/runtime/M5-07_repair_round3_authorization.json",
        "authorization_sha256": sha_bytes(REPO / "docs/implementation/runtime/M5-07_repair_round3_authorization.json")["sha256"],
        "variant": "commerce_api_cohort_v3",
        "adopted_baseline": {
            "manifest": "evaluation/commerce/grader_v3/freeze_manifest.json",
            "sha256": ADOPTED_SHA,
            "adopted_at": "docs/implementation/runtime/M5-07_freeze_adoption_v3.json",
            "files": sum(len(v) for v in adopted["layers"].values()),
        },
        "production_v3": {
            "prompt": "prompt/commerce/planner_system_v3.md（候选 8c450636… 集成；哨兵信封+链反约束；"
                       "集成增改=生产头+规则8 params 行按实际语义收窄）",
            "policy": "services/commerce_planner_policy_v3.py（failclosed 注册自检+哨兵规则文本核验）",
            "production": "services/commerce_production_v3.py（planner v3 → surface_v2.production_runner_v2 "
                           "公开接缝最小组合；cohort_fns_v2 全套复用）",
            "launcher": "scripts/smoke/commerce_api_serve_cohort_v3.py（8772；output/commerce_cohort_v3）",
            "harness": "evaluation/commerce/harness_v3/（v2 冻结复用 + F-08 真实健康证据 + "
                        "finalize_shared_evidence 单一填充路径）",
            "runner": "evaluation/commerce/runner_v3/run_formal40_v3.py（formal r3 入口；本回合不执行）",
        },
        "frozen_inputs_consistency": {
            rel: sha_bytes(REPO / rel) for rel in FROZEN_INPUT_ASSERT
        },
        "layers": {},
        "not_binding": ["m5_status.json", "HANDOFF.md", "docs/implementation/M5_checklist.md",
                         "leader_continuation/技术方案同步记录",
                         "本阶段自身 review/completion/live-session/current pointer",
                         "未来 release pointer/动态台账",
                         "本 manifest 自身（无自指）",
                         "execution_report（报告绑 freeze，反向不自指）"],
        "no_self_reference": "本 manifest 不含自身 hash",
        "validation_entry": "evaluation/commerce/round3/validate_round3.py（exit 0=全过）",
    }
    # adopted 130 基线层（生成时逐 path 实算复核）
    adopted_layer = {}
    drift = []
    for layer, entries in adopted["layers"].items():
        for rel, spec in entries.items():
            p = REPO / rel
            if not p.exists():
                drift.append(("missing", rel))
                continue
            got = sha_bytes(p)
            if got["sha256"] != spec["sha256"] or got["bytes"] != spec["bytes"]:
                drift.append(("drift", rel))
                continue
            adopted_layer[rel] = got
    manifest["layers"]["adopted_130_layer"] = adopted_layer

    for layer, files in NEW_FILES.items():
        entries = {}
        for rel in files:
            if "__LATEST__" in rel:
                latest = resolve_latest()
                if latest is None:
                    drift.append(("missing", rel))
                    continue
                p = latest / "preflight_result.json"
            else:
                p = REPO / rel
            if not p.exists():
                drift.append(("missing", str(p)))
                continue
            entries[str(p.relative_to(REPO)).replace("\\", "/")] = sha_bytes(p)
        manifest["layers"][layer] = entries

    if drift:
        manifest["missing_or_drift"] = [list(d) for d in drift]
        out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({"ok": False, "missing_or_drift": manifest["missing_or_drift"]},
                          ensure_ascii=False))
        return 1
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(len(v) for v in manifest["layers"].values())
    print(json.dumps({"ok": True, "out": str(out), "files_sealed": total,
                       "sealed_at": manifest["sealed_at_utc"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
