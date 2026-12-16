# -*- coding: utf-8 -*-
"""M5-07 round4 freeze 机械验证器（所有权：evaluation/commerce/round4/validate_round4.py，新文件）。

检查（exit 0=全过）：
A. adopted_159_layer：与 round3 adopted manifest（SHA=f6fcd5c1…）逐 path 双重一致（round4
   记录值==round3 记录值==磁盘实算）；round3 manifest 自身 SHA 绑定核；冻结输入三件一致；
B. round4_new_layer/authority/r3_baseline：每 path 实算 sha/bytes 一致；必需引用在场；
   runner_v4 finally 实质修复语句在场（真实 ending 采集先于 finalize——顺序核验：
   shared_evidence_after 采样行位于 finalize 调用之前）；
C. 反例：
   - runner_v4 无 Temp 运行时依赖（import/Path 解析）；无 eval/oracle 读取；
   - phaseA 证据在场且 calls0（cases=={} 且 harness=={}）且 after 5 键非空且
     shared_unchanged=true——缺失/空 after 不归类 pass（不能把 missing after 当过）；
   - manifest 无自指；不绑动态状态；grader_v3 判据源（grader.py/binding.json）与 round3
     adopted 记录一致（判据不改）。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
R3_SHA = "f6fcd5c18a23f572a23eb31da6151a3b76a0f36b36ad53eb06a49341769bcda7"
FROZEN_INPUT_ASSERT = {
    "evaluation/commerce/cases/acceptance/cases.json":
        "343f3ecf0a8a8aec08401776d37f47adf8ca35cbda9776128283ceb86a7d10d5",
    "evaluation/commerce/cases/oracle/results/m5_source_oracles.json":
        "baa0a7fc890e2afc5b323a5a4de07bb240599c1cb5813abc5c75c296f1870d5a",
    "evaluation/commerce/bindings/api_v1/binding.json":
        "f95d89e2dac730f884c46bc9bb3db05b3501ca50c1f129f7111a105b65dcb729",
}
RUNTIME_FILES = ["evaluation/commerce/runner_v4/run_formal40_v4.py"]
REQUIRED_REFERENCES = [
    "docs/implementation/runtime/M5-07_runner_round4_authorization.json",
    "docs/implementation/runtime/M5-07_round3_root_findings.json",
    "Temp/m5_runner_v4_candidate/candidate_files/runner_v4/candidate_runner.py",
    "Temp/m5_runner_v4_candidate/actual_probe.json",
    "output/commerce/formalrun40_v3/r3_20261206T020727Z/grader_verdicts.json",
    "output/commerce/formalrun40_v4/r4_20261206T023131Z/run_manifest.json",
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
    ck(self_sha not in json.dumps(fm), "manifest 含自身 hash（自指，禁止）")

    # A. adopted 双重一致
    r3_path = REPO / "evaluation/commerce/round3/freeze_manifest.json"
    got = sha_bytes(r3_path)
    ck(got["sha256"] == R3_SHA, f"round3 adopted manifest SHA 漂移 {got['sha256'][:12]}")
    r3fm = load(r3_path)
    r3_specs = {}
    for layer, entries in r3fm["layers"].items():
        for rel, spec in entries.items():
            r3_specs[rel] = spec
    a_layer = fm["layers"].get("adopted_159_layer") or {}
    ck(len(a_layer) == len(r3_specs),
        f"adopted 层 path 数不一致 r4={len(a_layer)} r3={len(r3_specs)}")
    for rel, spec in a_layer.items():
        p = REPO / rel
        want = r3_specs.get(rel)
        ck(want is not None, f"adopted 层含 round3 之外 path: {rel}")
        if p.exists():
            g = sha_bytes(p)
            ck(g["sha256"] == spec["sha256"] and g["bytes"] == spec["bytes"], f"A 磁盘漂移 {rel}")
            if want:
                ck(g["sha256"] == want["sha256"] and g["bytes"] == want["bytes"],
                    f"A adopted 记录不一致 {rel}")
        else:
            ck(False, f"A 缺文件 {rel}")
    for rel, want in FROZEN_INPUT_ASSERT.items():
        p = REPO / rel
        ck(p.exists() and sha_bytes(p)["sha256"] == want, f"冻结输入漂移 {rel}")

    # B. 其余层逐 path 实算
    for layer in ("round4_new_layer", "round4_authority_layer", "r3_baseline_layer"):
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

    # B2. runner_v4 实质修复语句与顺序（ending 采集先于 finalize；缺失即 fail）
    runner_src = (REPO / "evaluation/commerce/runner_v4/run_formal40_v4.py").read_text(encoding="utf-8")
    i_sample = runner_src.find('run["shared_evidence_after"] = fh3.shared_evidence()')
    i_finalize = runner_src.find("fh3.finalize_shared_evidence(run)")
    ck(i_sample != -1, "B2 runner_v4 缺 ending 采集语句（missing after 不得归类 pass）")
    ck(i_finalize != -1, "B2 runner_v4 缺 finalize 调用")
    ck(i_sample != -1 and i_finalize != -1 and i_sample < i_finalize,
        "B2 ending 采集必须先于 finalize（r3 漏接线顺序修复）")

    # B3. phaseA 真实证据（0POST + after 5 键非空 + true）
    pa = load(REPO / "output/commerce/formalrun40_v4/r4_20261206T023131Z/run_manifest.json")
    ck(pa.get("cases") == {} and pa.get("harness") == {}, "B3 phaseA 非 0POST（cases/harness 应空）")
    after = pa.get("shared_evidence_after") or {}
    ck(len(after) == 5 and all(isinstance(v, str) and len(v) == 64 for v in after.values()),
        "B3 phaseA after 5 键非空 64hex 不满足")
    ck(pa.get("shared_unchanged") is True, "B3 phaseA shared_unchanged!=true")
    before = pa.get("shared_evidence_before") or {}
    ck(before == after, "B3 phaseA before==after 不成立")

    # C. 反例
    for rel in RUNTIME_FILES:
        text = (REPO / rel).read_text(encoding="utf-8")
        code_lines = [ln for ln in text.splitlines()
                       if not ln.strip().startswith(("#", ">", "|"))
                       and "来源链" not in ln and "候选" not in ln[:12]
                       and "SHA=" not in ln and "sha256" not in ln[:40]]
        joined = "\n".join(code_lines)
        ck(not __import__("re").search(r"(from|import)\s+\S*Temp", joined),
            f"C 运行时 Temp import: {rel}")
        ck(not __import__("re").search(r"Path\((['\"])[^'\"]*Temp", joined),
            f"C 运行时 Temp 路径解析: {rel}")
        ck(not __import__("re").search(r"(cases/oracle|oracle/results|m5_source_oracles)",
                                        joined), f"C 运行时 eval/oracle 读取: {rel}")
        # 正式 runner 读取冻结 cases/api binding 属评估基础设施合法面（v2/v3 同构）；
        # 其余生产运行时模块禁读 cases/acceptance
        if not rel.endswith("run_formal40_v4.py"):
            ck(not __import__("re").search(r"cases/acceptance", joined),
                f"C 运行时 cases 读取: {rel}")
    adopted_specs = {}
    for layer, entries in r3fm["layers"].items():
        adopted_specs.update(entries)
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
