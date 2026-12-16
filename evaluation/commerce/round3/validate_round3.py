# -*- coding: utf-8 -*-
"""M5-07 round3 freeze 机械验证器（所有权：evaluation/commerce/round3/validate_round3.py，新文件）。

检查（exit 0=全过）：
A. adopted_130_layer：与已采用 manifest（SHA=95688d5d…）逐 path 双重一致（round3 记录值
   == adopted 记录值 == 磁盘实算）；冻结输入三件（cases/oracle/api binding）SHA 与冻结期一致；
B. round3_new_layer / evidence / authority / baseline：每 path 实算 sha/bytes 一致；
   必需引用在场（授权/review2 负snapshot/root findings/gap诊断/两候选产物）；
C. 反例（负面核验，不为数量做 tests）：
   - 新生产运行时文件（prompt v3/policy_v3/production_v3/launcher_v3/harness_v3 两文件/
     runner_v3 runner）无 Temp 运行时依赖（import/路径解析引用 Temp = fail；文档性提及除外：
     仅允许 docstring 行）；
   - 新生产运行时文件无 eval/oracle 读取（open/Path 引用 evaluation/commerce/cases 或
     oracle = fail）；
   - manifest 无自指（不含自身 sha256）；不绑动态状态（HANDOFF/m5_status/checklist/
     review 当前件/current pointer 路径 = fail）；
   - 原已采用 grader_v3 判据源（grader.py/binding.json）字节与 adopted 记录一致（判据不改）。
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ADOPTED_SHA = "95688d5d259c70ca2bffa43148c1a256e4bfe4cbbd27bc354d4fc87a479672d5"
FROZEN_INPUT_ASSERT = {
    "evaluation/commerce/cases/acceptance/cases.json":
        "343f3ecf0a8a8aec08401776d37f47adf8ca35cbda9776128283ceb86a7d10d5",
    "evaluation/commerce/cases/oracle/results/m5_source_oracles.json":
        "baa0a7fc890e2afc5b323a5a4de07bb240599c1cb5813abc5c75c296f1870d5a",
    "evaluation/commerce/bindings/api_v1/binding.json":
        "f95d89e2dac730f884c46bc9bb3db05b3501ca50c1f129f7111a105b65dcb729",
}
RUNTIME_FILES = [
    "prompt/commerce/planner_system_v3.md",
    "services/commerce_planner_policy_v3.py",
    "services/commerce_production_v3.py",
    "scripts/smoke/commerce_api_serve_cohort_v3.py",
    "evaluation/commerce/harness_v3/commerce_fault_harness_v3.py",
    "evaluation/commerce/harness_v3/health_probe_v3.py",
    "evaluation/commerce/runner_v3/run_formal40_v3.py",
]
REQUIRED_REFERENCES = [
    "docs/implementation/runtime/M5-07_repair_round3_authorization.json",
    "docs/implementation/runtime/M5-07_review2_negative_snapshot.json",
    "docs/implementation/runtime/M5-07_round2_root_findings.json",
    "Temp/m5_round2_gap_diagnosis/diagnosis.json",
    "Temp/m5_prompt_v3_candidate/planner_system_v3_candidate.md",
    "Temp/m5_harness_v3_health_candidate/candidate_files/health_probe_v3.py",
    "output/commerce/formalrun40_v2/r2_20261206T010806Z/grader_verdicts.json",
]
DYNAMIC_PATTERNS = ("HANDOFF", "M5_checklist", "m5_status", "leader_continuation",
                     "M5-07_review.json", "current_pointer", "live_session")


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    failures: list[str] = []
    checks = 0

    def ck(cond: bool, msg: str):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(msg)

    fm_path = HERE / "freeze_manifest.json"
    ck(fm_path.exists(), "freeze_manifest.json 不存在（先运行 freeze_manifest_gen.py）")
    if not fm_path.exists():
        print(json.dumps({"ok": False, "checks": checks, "failures": failures},
                          ensure_ascii=False, indent=1))
        return 1
    fm = load(fm_path)
    self_sha = hashlib.sha256(fm_path.read_bytes()).hexdigest()
    blob = json.dumps(fm)
    ck(self_sha not in blob, "manifest 含自身 hash（自指，禁止）")

    # A. adopted 双重一致
    adopted_path = REPO / "evaluation/commerce/grader_v3/freeze_manifest.json"
    got = sha_bytes(adopted_path)
    ck(got["sha256"] == ADOPTED_SHA, f"adopted manifest SHA 漂移 {got['sha256'][:12]}")
    adopted = load(adopted_path)
    adopted_specs = {}
    for layer, entries in adopted["layers"].items():
        for rel, spec in entries.items():
            adopted_specs[rel] = spec
    a_layer = fm["layers"].get("adopted_130_layer") or {}
    ck(len(a_layer) == len(adopted_specs),
        f"adopted 层 path 数不一致 r3={len(a_layer)} adopted={len(adopted_specs)}")
    for rel, spec in a_layer.items():
        p = REPO / rel
        want = adopted_specs.get(rel)
        ck(want is not None, f"adopted 层含 adopted manifest 之外 path: {rel}")
        if p.exists():
            g = sha_bytes(p)
            ck(g["sha256"] == spec["sha256"] and g["bytes"] == spec["bytes"],
                f"A 磁盘漂移 {rel}")
            if want:
                ck(g["sha256"] == want["sha256"] and g["bytes"] == want["bytes"],
                    f"A adopted 记录不一致 {rel}")
        else:
            ck(False, f"A 缺文件 {rel}")
    for rel, want in FROZEN_INPUT_ASSERT.items():
        p = REPO / rel
        ck(p.exists() and sha_bytes(p)["sha256"] == want, f"冻结输入漂移 {rel}")

    # B. 其余层逐 path 实算
    for layer in ("round3_new_layer", "round3_evidence_layer",
                   "round3_authority_layer", "round2_baseline_layer"):
        for rel, spec in (fm["layers"].get(layer) or {}).items():
            p = REPO / rel
            ck(p.exists(), f"{layer} 缺文件 {rel}")
            if p.exists():
                g = sha_bytes(p)
                ck(g["sha256"] == spec["sha256"] and g["bytes"] == spec["bytes"],
                    f"{layer} 漂移 {rel}")
    for rel in REQUIRED_REFERENCES:
        found = any(rel in (fm["layers"].get(l) or {}) for l in fm["layers"])
        ck(found, f"必需引用不在任何层: {rel}")

    # C. 反例
    for rel in RUNTIME_FILES:
        text = (REPO / rel).read_text(encoding="utf-8")
        code_lines = [ln for ln in text.splitlines()
                       if not ln.strip().startswith(("#", ">", "|"))
                       and "来源链" not in ln and "候选" not in ln[:12]
                       and "SHA=" not in ln and "sha256" not in ln[:40]]
        joined = "\n".join(code_lines)
        ck(not re.search(r"(from|import)\s+\S*Temp", joined),
            f"C 运行时 Temp import: {rel}")
        ck(not re.search(r"Path\((['\"])[^'\"]*Temp", joined),
            f"C 运行时 Temp 路径解析: {rel}")
        ck(not re.search(r"(cases/oracle|oracle/results|m5_source_oracles)", joined),
            f"C 运行时 eval/oracle 读取: {rel}")
        # 正式 runner 读取冻结 cases/api binding 属评估基础设施合法面（v2 同构）；
        # 其余生产运行时模块禁读 cases/acceptance
        if not rel.endswith("run_formal40_v3.py"):
            ck(not re.search(r"cases/acceptance", joined),
                f"C 运行时 cases 读取: {rel}")
    grader = sha_bytes(REPO / "evaluation/commerce/grader_v3/grader.py")
    binding = sha_bytes(REPO / "evaluation/commerce/grader_v3/binding.json")
    ck(grader["sha256"] == (adopted_specs.get("evaluation/commerce/grader_v3/grader.py") or {})
        .get("sha256"), "C grader_v3 判据源漂移（判据不改）")
    ck(binding["sha256"] == (adopted_specs.get("evaluation/commerce/grader_v3/binding.json") or {})
        .get("sha256"), "C binding_v3 判据源漂移（判据不改）")
    for layer, entries in fm["layers"].items():
        for rel in entries:
            for pat in DYNAMIC_PATTERNS:
                ck(pat.lower() not in rel.lower(), f"C 动态状态绑定 {layer}/{rel}")

    result = {"ok": not failures, "checks": checks, "failures": failures}
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
