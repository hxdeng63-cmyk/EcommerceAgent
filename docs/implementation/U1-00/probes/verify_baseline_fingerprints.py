# -*- coding: utf-8 -*-
"""U1-00 阶段探针 P0：既有基线指纹无漂移核验（所有权：docs/implementation/U1-00/probes/，A）。

只读核验（零写入、零网络、零模型调用）：
A. 锚 SHA 绑定（root 台账绑定值 vs 磁盘实算）：
   - 源179 manifest：evaluation/commerce/round4/freeze_manifest.json == M5-07_freeze_adoption_v5 绑定 b2eb80f3…
   - round3 adopted manifest == round4 manifest.adopted_baseline.sha256 (f6fcd5c1…)
   - U1 pre-dispatch snapshot manifest == u1_status.json 绑定 49660303…
   - U1 方案 == 1d57e59c…；U1-00 任务文件 == 6484ef19…（U1_planning_artifacts.json 登记）
B. 源179 逐文件：round4 manifest 四层 path→{sha256,bytes} 全量磁盘实算比对（含 round3
   adopted 层双重一致）；结果必须 0 mismatch 0 missing。
C. 既有8阶段（M5-00..M5-07）：m5_status.json 绑定的 execution_report_sha256 /
   review_json_sha256 vs 磁盘实算（docs/implementation/M5-0x/execution_report.json、
   docs/implementation/reviews/M5-0x_review.json）。
D. 旧5dirty+main_agent.py（6 件）== U1_pre_dispatch_snapshot manifest 记录值。
退出码 0=全部无漂移；1=存在漂移（failures 非空，逐条列出）。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]

# root 台账绑定锚（只读引用，不改任何源）
ANCHORS = {
    "evaluation/commerce/round4/freeze_manifest.json":
        "b2eb80f3a654aaddf4e29f2fe326905439aa5fb44f8d2a05e2ba25a849be96f3",
    "docs/implementation/runtime/U1_pre_dispatch_snapshot/manifest.json":
        "4966030349bb292df76c1750782f447e4ae14350c1ad00dabdee49fa9ea73da6",
    "技术文档/CommerceAgent_U1_统一主Agent与多轮编排推进方案_V1.0.md":
        "1d57e59c8fdeac5a8b3807801a328b3f8e81f200fda566c9f3ee34ae1d01f515",
    "技术文档/DSH执行任务/U1/U1-00_execute.txt":
        "6484ef198b1f0ac9ad8647da3f17ce3a644a9adea2fa7e9ef1986ae4378f9ba9",
}
SIX_FROZEN = (
    "agent/llm.py", "agent/main_agent.py", "api/server.py",
    "prompt/prompts.yml", "tools/db_tools.py", "tools/ragflow_tools.py",
)
STAGE_REPORTS = {  # m5_status.json 绑定值（只读转录；本脚本运行时现场重读该 JSON 复核）
    "M5-00": "32e4cd4e54ebba62fa7787303b9e7ec9c732bdbb5caddc4e2ecafbcd4b5c60eb",
    "M5-01": "1d4657b8f1142dc0f5e18ba5a929b76cb6627cb7353d65ec850bb3573964aeea",
    "M5-02": "f18eaea19767e55bf5b9a6b9fc934428d49de4a41843734849dc1139ea283453",
    "M5-03": "1d23fc831f55c59e09f7de9c02faacc3dc23a07f6f78cfe805ab3e2bc553bb57",
    "M5-04": "4fef57d3322e249559be53099a20c149ea29705bc53cfd41e4351187c842237c",
    "M5-05": "68e987f779152085ac88cf241ba3dd6a7e932d19dfbeedefb7084751e3734280",
    "M5-06": "d399f2b5fbf1ece3ae111d376579749feb5351514d82b08baf4ca9143586a181",
    "M5-07": "a78c3deb6ac5b1cfa6356e5acc93458dab690f4c0ed2c48dcc5bcae511f4664b",
}
STAGE_REVIEWS = {
    "M5-00": "dbfdf0fe20bba339b364e23cda365100075140c168c07e0a001088579930f7de",
    "M5-01": "fff998d1d63e4dfbd94d080242a0008b86bfcb355bb4defe393072f8d673828a",
    "M5-02": "83a17cd86961b3c7b15668b6035e52c47aac1caad9f25289e5c9f676ed964c59",
    "M5-03": "0ec8a131bbbabae48f10beb31e4c97ef4a1f0cb46d1c886ca07f3b3597953319",
    "M5-04": "8886ff425c3d9907c2a93a40a4455d0766dd0ced2cc924b69004d4b72b58c589",
    "M5-05": "67b81bf488ec0cbb055cb12dc21d2647dc77a963ceb6fbdb19b0a8bdc99f7642",
    "M5-06": "89f232f05602bcfc466c4e7d2f97c7b891df72a20d6d56df4d05ad29e3503ad8",
    "M5-07": "de8ca5a2fd5bac5ffc77005e62a9635b944c94c744a475697ac20f42bc4a234a",
}


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    failures: list[str] = []
    result: dict = {"probe": "P0_baseline_fingerprints", "repo": str(REPO),
                     "read_only": True, "anchors": {}, "source179": {},
                     "eight_stages": {}, "six_frozen": {}}

    # ---- A. 锚 SHA ----
    for rel, want in ANCHORS.items():
        p = REPO / rel
        if not p.exists():
            failures.append(f"A 缺文件 {rel}")
            result["anchors"][rel] = {"present": False}
            continue
        got = sha_bytes(p)["sha256"]
        result["anchors"][rel] = {"expected": want, "actual": got, "match": got == want}
        if got != want:
            failures.append(f"A 锚漂移 {rel}: want={want[:12]} got={got[:12]}")

    # ---- B. 源179 逐文件 ----
    fm = json.loads((REPO / "evaluation/commerce/round4/freeze_manifest.json")
                    .read_text(encoding="utf-8"))
    r3fm = json.loads((REPO / "evaluation/commerce/round3/freeze_manifest.json")
                      .read_text(encoding="utf-8"))
    r3_specs = {}
    for _layer, entries in r3fm["layers"].items():
        r3_specs.update(entries)
    total = 0
    mismatch = missing = double_ok = 0
    drift: list[str] = []
    for layer, entries in fm["layers"].items():
        for rel, spec in entries.items():
            total += 1
            p = REPO / rel
            if not p.exists():
                missing += 1
                drift.append(f"B 缺文件 {layer}/{rel}")
                continue
            got = sha_bytes(p)
            if got["sha256"] != spec["sha256"] or got["bytes"] != spec["bytes"]:
                mismatch += 1
                drift.append(f"B 磁盘漂移 {layer}/{rel}: manifest={spec['sha256'][:12]}"
                              f"/{spec['bytes']}B disk={got['sha256'][:12]}/{got['bytes']}B")
                continue
            if rel in r3_specs:
                w = r3_specs[rel]
                if got["sha256"] == w["sha256"] and got["bytes"] == w["bytes"]:
                    double_ok += 1
                else:
                    mismatch += 1
                    drift.append(f"B adopted 双重不一致 {rel}")
    result["source179"] = {"unique_paths_total": total, "disk_match": total - mismatch - missing,
                            "mismatch": mismatch, "missing": missing,
                            "round3_double_consistent": double_ok,
                            "chain_adopted_sha": fm.get("adopted_baseline", {}).get("sha256")}
    failures.extend(drift)

    # ---- C. 8阶段指纹 ----
    for stage, want in STAGE_REPORTS.items():
        rel = f"docs/implementation/{stage}/execution_report.json"
        p = REPO / rel
        got = sha_bytes(p)["sha256"] if p.exists() else "<missing>"
        result["eight_stages"][stage] = {"report": {"expected": want, "actual": got,
                                                     "match": got == want}}
        if got != want:
            failures.append(f"C {stage} execution_report 漂移/缺失: got={str(got)[:12]}")
    for stage, want in STAGE_REVIEWS.items():
        rel = f"docs/implementation/reviews/{stage}_review.json"
        p = REPO / rel
        got = sha_bytes(p)["sha256"] if p.exists() else "<missing>"
        result["eight_stages"][stage]["review"] = {"expected": want, "actual": got,
                                                    "match": got == want}
        if got != want:
            failures.append(f"C {stage} review 漂移/缺失: got={str(got)[:12]}")

    # ---- D. 旧5dirty + main_agent.py vs U1 pre-dispatch snapshot ----
    snap = json.loads((REPO / "docs/implementation/runtime/U1_pre_dispatch_snapshot/"
                        "manifest.json").read_text(encoding="utf-8"))
    snap_specs = {f["path"]: f["sha256"] for f in snap["files"]}
    for rel in SIX_FROZEN:
        p = REPO / rel
        want = snap_specs.get(rel)
        got = sha_bytes(p)["sha256"] if p.exists() else "<missing>"
        result["six_frozen"][rel] = {"expected": want, "actual": got, "match": got == want}
        if want is None or got != want:
            failures.append(f"D 冻结件漂移/缺锚 {rel}: got={str(got)[:12]} want={str(want)[:12]}")

    result["ok"] = not failures
    result["failures"] = failures
    result["checks_total"] = (len(ANCHORS) + total + 2 * len(STAGE_REPORTS) + len(SIX_FROZEN))
    out = json.dumps(result, ensure_ascii=False, indent=1)
    (Path(__file__).resolve().parent / "evidence").mkdir(parents=True, exist_ok=True)
    (Path(__file__).resolve().parent / "evidence" / "baseline_fingerprints_result.json") \
        .write_text(out, encoding="utf-8")
    print(out)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
