# -*- coding: utf-8 -*-
"""Assemble amendment.json / amendment.md / manifest.json for the M6-B1 review-1 fingerprint amendment.
Writes ONLY inside fingerprint_amendment. Read-only everywhere else. Never touches the original review files.
original_files_preserved is computed (not asserted) from a fresh read-only pass over the 62 paths and the 3 original files."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys

REPO = r"E:\python\code\MultiAgent"
VIS = r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\m6_b1_pro_review_v1"
AMD = os.path.join(VIS, "fingerprint_amendment")
SESSION = "session-cc8eb927-dd3c-4f36-b519-df74dcfee266"


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for ch in iter(lambda: fh.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def jload(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def resolve(rel):
    return rel if os.path.isabs(rel) else os.path.join(REPO, *rel.split("/"))


def main():
    if __name__ != "__main__":
        return 0
    chk = jload(os.path.join(AMD, "amendment_check_result.json"))
    orig = jload(os.path.join(VIS, "review.json"))
    rp, mp, fp = os.path.join(VIS, "review.json"), os.path.join(VIS, "review.md"), os.path.join(VIS, "fingerprints.txt")

    # fresh read-only pass: nothing may have changed during this turn
    changed_during_turn = [d["path"] for d in chk["fingerprints_detail"] if (sha_file(resolve(d["path"])) if os.path.isfile(resolve(d["path"])) else None) != d["current_sha256"]]
    originals_now = {"review.json": sha_file(rp), "review.md": sha_file(mp), "fingerprints.txt": sha_file(fp)}
    originals_ok = originals_now == {"review.json": "28a688d4ee4c45a3ecd7491ca521f86b9dc68732a6cda1e07b6624f42e90102b",
                                      "review.md": "1cb6e81d31672aea82b6f98cc1f05e615a85b32d8f061b3415c436744a31fe5f",
                                      "fingerprints.txt": "3653035cec80e5a8ef795e0858ed05b3c22700d0710cc63ac60ca6147fe13e39"}
    probe = chk["probe_artifact"]; rec = chk["cause_recovery"]
    original_files_preserved = (not changed_during_turn) and originals_ok and chk["originals_unchanged"]
    only_one_mismatch = chk["fingerprints_62"]["mismatch_paths"] == [probe["path"]] and chk["fingerprints_62"]["consistent"] == 61
    cause_proven = bool(rec.get("recovered") and rec.get("matches_registered") and rec.get("all_business_fields_identical"))
    business_ok = chk["freeze_current_all_match"] and chk["product_sources_unchanged"] and chk["original_business_evidence_reused_by_sha"]["independent_checks_result.json"]["match"] and chk["original_business_evidence_reused_by_sha"]["children_result.json"]["match"] and chk["original_business_evidence_reused_by_sha"]["independent_checks_result.json"]["n_failed"] == 0
    verdict = "pass" if (only_one_mismatch and cause_proven and business_ok and original_files_preserved) else "hold"

    corrected, changed_entries = [], []
    for d in chk["fingerprints_detail"]:
        new_sha = probe["current_sha256"] if d["path"] == probe["path"] else d["registered_sha256"]
        corrected.append({"path": d["path"], "sha256": new_sha})
        if new_sha != d["registered_sha256"]:
            changed_entries.append({"path": d["path"], "registered_sha256": d["registered_sha256"], "corrected_sha256": new_sha})
    assert len(corrected) == 62 and len({c["path"] for c in corrected}) == 62 and len(changed_entries) == 1 and all(re.fullmatch(r"[0-9a-f]{64}", c["sha256"]) for c in corrected)
    assert all(sha_file(resolve(c["path"])) == c["sha256"] for c in corrected)      # every corrected line describes the bytes on disk right now

    amd = {
        "stage": "M6-B1", "revision": 2, "review_id": "M6-B1-review-1", "artifact": "fingerprint_amendment",
        "reviewer_session": SESSION, "actual_turn": 2, "original_business_review_actual_turn": 1,
        "native_tier": "pro", "provider": "yijing", "model": "glm-5.4",
        "producer_session": "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6", "producer_actual_turn": 2, "producer_still_stopped": True,
        "original_review_path": rp, "original_review_sha256": originals_now["review.json"],
        "original_review_md_sha256": originals_now["review.md"], "original_fingerprints_txt_sha256": originals_now["fingerprints.txt"],
        "original_verdict": orig["verdict"], "verdict": verdict, "original_verdict_reaffirmed": verdict == "pass" and orig["verdict"] == "pass",
        "correction_kind": "artifact_fingerprint_only",
        "correction": {
            "path": probe["path"], "artifact_kind": "reviewer's own mutable probe result (freeze verification JSON written by verify_freeze.py)",
            "expected_sha256_registered": probe["registered_sha256_in_original_review"], "actual_sha256_current": probe["current_sha256"],
            "current_size": probe["current_size"], "current_mtime": probe["current_mtime"], "original_review_written_mtime": chk["originals"]["review.json"]["mtime"],
            "cause": chk["cause_explanation"],
            "cause_proof": {"method": rec["method"], "only_variable_field": "elapsed_sec", "registered_version_elapsed_sec": rec.get("recovered_elapsed_sec"), "current_version_elapsed_sec": probe["current_elapsed_sec_field"],
                            "recovered_original_bytes_sha256": rec.get("recovered_sha256"), "matches_registered": rec.get("matches_registered"), "top_level_keys_differing": rec.get("top_level_keys_differing_from_current"),
                            "original_bytes_recovered": bool(rec.get("recovered")), "recovered_file": rec.get("recovered_file"), "evidence_copy_of_current": probe["evidence_copy"]},
            "scope_of_correction": "the registered fingerprint of one reviewer probe artifact only; no product source, evidence file, authority file, script or business result changed",
            "why_registered_value_was_valid_at_registration": "the recovered bytes (elapsed_sec=1.23) hash to the registered value, i.e. build_review.py registered the file as it existed at 00:39:24; the reviewer's final-step re-run of verify_freeze.py at 00:39:49 rewrote it (elapsed_sec=1.13)"},
        "changed_entries": changed_entries, "unchanged_entries": 61,
        "corrected_fingerprints": corrected,
        "freeze_current": {k: {"match": v["match"], "total": v["total"]} for k, v in chk["freeze_current"].items() if isinstance(v, dict)},
        "authority_sha256_all_match": all(v["match"] for v in chk["authority_sha256"].values()),
        "product_sources_unchanged": chk["product_sources_unchanged"],
        "business_review_reused_by_sha": chk["original_business_evidence_reused_by_sha"],
        "repeated_business_sql": 0, "repeated_test_suite": 0, "repeated_cli": 0, "model_calls": 0, "rf_calls": 0, "http_calls": 0, "real_db_writes": 0,
        "original_files_preserved": original_files_preserved,
        "original_files_preserved_detail": {"originals_sha_now": originals_now, "originals_unchanged": originals_ok, "paths_changed_during_amendment_turn": changed_during_turn,
                                            "note": "the probe artifact itself had already been overwritten by the reviewer's own turn-1 final re-run BEFORE this amendment; this turn modified nothing outside fingerprint_amendment"},
        "writes_this_turn": "only inside " + AMD,
        "self_approved": False, "root_signs": True, "scope_or_pointer_modified": False,
        "stopped_writing": True, "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    with open(os.path.join(AMD, "amendment.json"), "w", encoding="utf-8") as fh:
        json.dump(amd, fh, indent=1, ensure_ascii=False)

    c = amd["correction"]
    md = f"""# M6-B1 review-1 指纹补正（fingerprint amendment）

- reviewer_session: `{SESSION}`，actual_turn=2（原业务审批 actual_turn=1 保留：149/149、37 条控制 SQL、51 tests、原 PASS 均按 SHA 复用，本轮重复业务 SQL=0、重复测试=0）
- 原审批：`review.json` sha256=`{amd['original_review_sha256']}`（未改动）；`review.md` `{amd['original_review_md_sha256'][:12]}…`；`fingerprints.txt` `{amd['original_fingerprints_txt_sha256'][:12]}…`
- correction_kind=`artifact_fingerprint_only`；verdict=**{verdict.upper()}**；original_verdict_reaffirmed={amd['original_verdict_reaffirmed']}

## 唯一不一致条目
`{c['path']}`
- 登记（expected）：`{c['expected_sha256_registered']}`
- 当前（actual）：`{c['actual_sha256_current']}`

## 原因（字节级证明）
该文件是审批者自己的探针产物（`verify_freeze.py` 写出的冻结核验 JSON），唯一可变字段是 `elapsed_sec`。
`build_review.py` 于 00:39:24 登记 62 条指纹（当时文件 `elapsed_sec=1.23`，SHA 即登记值）；随后审批者在 actual1 的"最终冻结复验"一步**再次运行 `verify_freeze.py`**（00:39:49.389 重写，`elapsed_sec=1.13`），使登记值不再描述该文件。这是审批者流程错误：登记了可变探针产物的指纹后又改写了它。

证明：在当前 bytes 中仅替换 `elapsed_sec` token 为 `1.23`，所得 SHA-256 = `{c['cause_proof']['recovered_original_bytes_sha256']}`，与登记值完全相等（SHA-256 原像匹配，候选空间 i/100, i∈0..12000）。登记版本与当前版本的顶层差异键仅为 `['elapsed_sec']`，全部业务字段相同。原始 bytes 已恢复为 `{c['cause_proof']['recovered_file']}`（未覆盖 E: 上的当前文件；当前 bytes 另存证据副本 `{c['cause_proof']['evidence_copy_of_current']}`）。

## 只读复核（新脚本 `amendment_check.py`，结果 `amendment_check_result.json` 不含任何时间可变字段，两次运行 SHA 相同）
- 62 条登记指纹 vs 当前：61 一致，1 不一致（即上条）。
- 38/2124/16/9 现值：{amd['freeze_current']['files']['match']}/{amd['freeze_current']['files']['total']}、{amd['freeze_current']['immutable']['match']}/{amd['freeze_current']['immutable']['total']}、{amd['freeze_current']['external']['match']}/{amd['freeze_current']['external']['total']}、{amd['freeze_current']['source_hashes']['match']}/{amd['freeze_current']['source_hashes']['total']}，scope↔manifest 见证映射一致；三份权威原件 SHA 一致 → product_sources_unchanged={amd['product_sources_unchanged']}。
- 原业务证据按 SHA 复用：`independent_checks_result.json`（{amd['business_review_reused_by_sha']['independent_checks_result.json']['n_checks']} 项/{amd['business_review_reused_by_sha']['independent_checks_result.json']['reviewer_sql_statements']} 条 SQL，failed=0）、`children_result.json`（{amd['business_review_reused_by_sha']['children_result.json']['author_tests_total']} tests OK，CLI 子进程 exit 0）均与登记 SHA 一致。
- original_files_preserved={amd['original_files_preserved']}（本轮 62 路径与三份原件前后 SHA 零变化；本轮写入仅限本目录）。

## corrected_fingerprints
完整 62 条 path→sha256 见 `amendment.json`；仅上述 1 条由登记值改为当前值 `{c['actual_sha256_current']}`，其余 61 条与原登记完全相同。

## 边界
不自批 root、未改 scope/指针/任何原件；作者 actual2 继续停写；stopped_writing=true。root 核后才最终签收。
"""
    with open(os.path.join(AMD, "amendment.md"), "w", encoding="utf-8") as fh:
        fh.write(md)

    manifest = {"artifact": "fingerprint_amendment_manifest", "reviewer_session": SESSION, "actual_turn": 2, "self_reference": False,
                "entry_count": 0, "files": {}}
    for name in sorted(os.listdir(AMD)):
        p = os.path.join(AMD, name)
        if os.path.isfile(p) and name != "manifest.json":
            manifest["files"][name] = sha_file(p)
    manifest["entry_count"] = len(manifest["files"])
    with open(os.path.join(AMD, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1, ensure_ascii=False)
    print(json.dumps({"verdict": verdict, "original_verdict_reaffirmed": amd["original_verdict_reaffirmed"], "original_files_preserved": original_files_preserved, "changed_during_turn": changed_during_turn,
                      "cause_proven": cause_proven, "changed_entries": changed_entries, "manifest_entries": manifest["entry_count"]}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
