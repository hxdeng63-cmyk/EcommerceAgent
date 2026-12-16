# -*- coding: utf-8 -*-
"""M5-07 round4 freeze manifest 生成器（所有权：evaluation/commerce/round4/freeze_manifest_gen.py，新文件）。

授权：docs/implementation/runtime/M5-07_runner_round4_authorization.json
（SHA=cce87888bf664a475a8f00483d071a52fe343d2cd48843479dc5417d672fb620；
root finding ROOT-M5-07-R3-SHARED-AFTER-MISSING）。

封存范围（新命名空间，不改 round3/159）：
- adopted_159_layer：round3 freeze（evaluation/commerce/round3/freeze_manifest.json，
  SHA=f6fcd5c18a23f572a23eb31da6151a3b76a0f36b36ad53eb06a49341769bcda7）全部层，生成时逐
  path 实算复核零漂移才可封（旧 freeze 自身以 SHA 绑定于 adopted_baseline）；
- round4_new_layer：runner_v4（唯一实质修复=finally 先真实采样 after 再单一 finalize）/
  round4 生成器+validator/phaseA 真实证据（run manifest+快照+meta）；
- round4_authority_layer：round4 授权、r3 root findings、候选稳定产物（candidate_runner/
  patch_notes/actual_probe/notes/双 phaseA 证据 run_manifest/probe 脚本+bootstraps）；
- r3_baseline_layer：r3 run_manifest + grader_verdicts（原字节不动，只读引用）。

manifest 不含自身 hash；不绑 root 动态状态/当前 review。判据/精度/eligible/门槛完全不变
（grader_v3 源/binding 字节零改动——validator 负面核）。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]

R3_MANIFEST = REPO / "evaluation/commerce/round3/freeze_manifest.json"
R3_SHA = "f6fcd5c18a23f572a23eb31da6151a3b76a0f36b36ad53eb06a49341769bcda7"

NEW_FILES = {
    "round4_new_layer": [
        "evaluation/commerce/runner_v4/run_formal40_v4.py",
        "evaluation/commerce/round4/freeze_manifest_gen.py",
        "evaluation/commerce/round4/validate_round4.py",
        "docs/implementation/M5-07/runner_v4_ops_minimal.md",
        "output/commerce/formalrun40_v4/r4_20261206T023131Z/run_manifest.json",
        "output/commerce/formalrun40_v4/a4_preflight_20261206T023131Z/phaseA_run_manifest_snapshot.json",
        "output/commerce/formalrun40_v4/a4_preflight_20261206T023131Z/a4_preflight_meta.json",
    ],
    "round4_authority_layer": [
        "docs/implementation/runtime/M5-07_runner_round4_authorization.json",
        "docs/implementation/runtime/M5-07_round3_root_findings.json",
        "Temp/m5_runner_v4_candidate/candidate_files/runner_v4/candidate_runner.py",
        "Temp/m5_runner_v4_candidate/patch_notes.md",
        "Temp/m5_runner_v4_candidate/actual_probe.json",
        "Temp/m5_runner_v4_candidate/notes.md",
        "Temp/m5_runner_v4_candidate/evidence/probe_neg_root/r3_20261206T022346Z/run_manifest.json",
        "Temp/m5_runner_v4_candidate/evidence/probe_pos_root/r3_20261206T022352Z/run_manifest.json",
        "Temp/m5_runner_v4_candidate/tests_candidate/probe_finally_wiring.py",
        "Temp/m5_runner_v4_candidate/tests_candidate/_bootstrap_bad.py",
        "Temp/m5_runner_v4_candidate/tests_candidate/_bootstrap_fixed.py",
    ],
    "r3_baseline_layer": [
        "output/commerce/formalrun40_v3/r3_20261206T020727Z/run_manifest.json",
        "output/commerce/formalrun40_v3/r3_20261206T020727Z/grader_verdicts.json",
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


def main() -> int:
    out = HERE / "freeze_manifest.json"
    if out.exists():
        print(json.dumps({"ok": False,
                           "abort": f"freeze_manifest.json 已存在（不可覆盖；变更须归档+受影响重审）: {out}"},
                          ensure_ascii=False))
        return 2
    r3_raw = R3_MANIFEST.read_bytes()
    r3_sha = hashlib.sha256(r3_raw).hexdigest()
    if r3_sha != R3_SHA:
        print(json.dumps({"ok": False,
                           "abort": f"round3 adopted manifest SHA 漂移: {r3_sha[:16]}… want {R3_SHA[:16]}…"},
                          ensure_ascii=False))
        return 1
    r3fm = json.loads(r3_raw.decode("utf-8"))

    manifest = {
        "record_type": "M5-07 round4 freeze manifest（ROOT-M5-07-R3-SHARED-AFTER-MISSING 修复面重封存："
                        "NEW runner_v4 唯一实质修复=finally 先真实采样 shared_evidence_after 再单一 "
                        "finalize（真实 phaseA 0POST/0model 双证：负面原 runner3 复现缺 after=false/"
                        "正面 runner_v4 after 5hash=true）；adopted159 全量基线+候选稳定产物+round4 授权"
                        "；由生产集成作者生成交 root 独立采用；非成绩非审批；不可自指；不绑 root 动态状态；"
                        "判据/精度/eligible/门槛完全不变）",
        "sealed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "author_session": "session-c115d6a2-84c6-463e-acc9-8391cbc32f7a",
        "author_origin_job": "hub-29-mxarvqq2",
        "authorization": "docs/implementation/runtime/M5-07_runner_round4_authorization.json",
        "authorization_sha256": sha_bytes(REPO / "docs/implementation/runtime/M5-07_runner_round4_authorization.json")["sha256"],
        "variant": "commerce_api_cohort_v3",
        "adopted_baseline": {
            "manifest": "evaluation/commerce/round3/freeze_manifest.json",
            "sha256": R3_SHA,
            "adopted_at": "docs/implementation/runtime/M5-07_freeze_adoption_v4.json",
            "files": sum(len(v) for v in r3fm["layers"].values()),
        },
        "runner_v4_fix": {
            "substantive": "finally 先 run['shared_evidence_after']=fh3.shared_evidence()（真 getter "
                            "5 文件哈希）→ 既有 fh3.finalize_shared_evidence(run)（纯消费者不改）→ stop "
                            "own handles；finalizer 不手填 True、不用 F08 局部 after 代替整轮采样",
            "integration_from_candidate": "Temp/m5_runner_v4_candidate candidate sha=6dd50ad7…；集成增改="
                                           "生产头/round4 默认/RUN_ROOT formalrun40_v4/移除 Temp 装配解析"
                                           "（REPO=HERE.parents[2]）/mode 标签 v4",
            "phaseA_real_verification": "output/commerce/formalrun40_v4/r4_20261206T023131Z"
                                          "（--phase A 0POST/0model；before 5/after 5 全非空 64hex、"
                                          "before==after、shared_unchanged=true、自有 listener 已释放）",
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
        "validation_entry": "evaluation/commerce/round4/validate_round4.py（exit 0=全过）",
    }
    adopted_layer = {}
    drift = []
    for layer, entries in r3fm["layers"].items():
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
    manifest["layers"]["adopted_159_layer"] = adopted_layer

    for layer, files in NEW_FILES.items():
        entries = {}
        for rel in files:
            p = REPO / rel
            if not p.exists():
                drift.append(("missing", rel))
                continue
            entries[rel] = sha_bytes(p)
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
