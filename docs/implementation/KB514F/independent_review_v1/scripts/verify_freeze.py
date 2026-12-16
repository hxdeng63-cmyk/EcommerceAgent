# -*- coding: utf-8 -*-
"""KB514F-review-1 (independent Pro substitute): freeze + binding verification.
READ-ONLY on E:\\python\\code\\MultiAgent; writes only under the reviewer's C directory."""
import hashlib, json, pathlib, datetime
REPO = pathlib.Path(r"E:\python\code\MultiAgent")
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_pro_review_v1")
OUT = C / "out"; OUT.mkdir(parents=True, exist_ok=True)
B_SHA = "d2b3a79f8c755722ec49daf6db9d888118c9e0f72bbd7fd3b13fc1d81c85e4d0"
A_SHA = "dcd3d085cbb2dba544f3b2f336356d46e7770541c854b446b4fd472d99138b78"
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
R = {"record_type": "kb514f_review_freeze_check", "review_id": "KB514F-review-1",
     "reviewer_session": "session-5acea025-f364-45a7-a811-3fa812d4afc4",
     "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
# 1. the four reference files named by root
REF = {
 "docs/implementation/runtime/KB514F_stopped_manifest.json": "77c28ad0de7c97a191ca63cc8535ffb71b77a5e2d1a89a11bdbc479c6489d0c9",
 "docs/implementation/runtime/KB514F_container_hosts_grant.json": "0f825e9c0500fcf3d7ddb7751220201e3feac61fe77e6e291c163305e9de6ae9",
 "docs/implementation/KB514F/execution_report.json": "41df81d327a0789d600cf317f3c9a234322c2493adf6cb5b03bd5b07f7a73785",
 "docs/implementation/runtime/FLASH10_provider_unavailable_root_record.json": "0db44ac5ae277f117910552aa956219058a64cce54d6f82265b0087709f20a11",
}
R["reference_files"] = []
for rel, exp in REF.items():
    p = REPO / rel; got = sha(p) if p.exists() else None
    R["reference_files"].append({"path": str(p), "expected": exp, "actual": got, "match": got == exp})
# 2. stopped manifest: 20 frozen files + immutable witnesses
man = json.loads((REPO / "docs/implementation/runtime/KB514F_stopped_manifest.json").read_text(encoding="utf-8"))
def check_map(m, label):
    rows = []
    for rel, exp in m.items():
        p = REPO / rel; got = sha(p) if p.exists() else None
        rows.append({"rel": rel, "expected": exp, "actual": got, "match": got == exp})
    return {"label": label, "count": len(rows), "matched": sum(r["match"] for r in rows),
            "drifted": [r["rel"] for r in rows if not r["match"]], "rows": rows}
R["manifest_header"] = {k: man[k] for k in ("stage", "producer_session", "producer_actual_closed_turn", "scope_or_grant_sha256", "report_sha256", "local_default_metric_coverage", "local_release_approved") if k in man}
R["manifest_files"] = check_map(man["files"], "stopped_manifest.files")
R["immutable_witnesses"] = check_map(man["immutable_source_witnesses"], "stopped_manifest.immutable_source_witnesses")
grant = json.loads((REPO / "docs/implementation/runtime/KB514F_container_hosts_grant.json").read_text(encoding="utf-8"))
gw, mw = grant["immutable_source_witnesses"], man["immutable_source_witnesses"]
R["grant_vs_manifest_witnesses"] = {"grant_count": len(gw), "manifest_count": len(mw), "identical": gw == mw,
    "only_in_grant": sorted(set(gw) - set(mw)), "only_in_manifest": sorted(set(mw) - set(gw)),
    "sha_diff_for_common": [k for k in gw if k in mw and gw[k] != mw[k]]}
R["grant_named_inputs"] = []
for key, skey in (("diagnosis_adoption", "diagnosis_adoption_sha256"), ("root_options", "root_options_sha256")):
    got = sha(REPO / grant[key]); R["grant_named_inputs"].append({"rel": grant[key], "expected": grant[skey], "actual": got, "match": got == grant[skey]})
# 3. binding: before/after bytes <-> plan <-> journal <-> meta <-> evidence_manifest <-> report
T = REPO / "Temp/kb514_author/KB514F"
before = (T / "hosts_before.bin").read_bytes(); after = (T / "hosts_after.intended.bin").read_bytes()
plan = json.loads((T / "hosts_plan.json").read_text(encoding="utf-8"))
jrn = json.loads((T / "hosts_apply_journal.json").read_text(encoding="utf-8"))
meta = json.loads((T / "hosts_before.meta.json").read_text(encoding="utf-8"))
ev = json.loads((REPO / "docs/implementation/KB514F/evidence_manifest.json").read_text(encoding="utf-8"))
rep = json.loads((REPO / "docs/implementation/KB514F/execution_report.json").read_text(encoding="utf-8"))
B, A = hashlib.sha256(before).hexdigest(), hashlib.sha256(after).hexdigest()
appended = after[len(before):]
algo_bytes = (b"" if before.endswith(b"\n") else b"\n") + b"# CommerceAgent KB514F dev-temporary\n" + b"47.238.75.100 api.siliconflow.cn\n"
stat_strings = (plan["before"]["stat"], meta["stat"], jrn["steps"][0]["meta"], jrn["steps"][2]["meta_after"], jrn["checks"]["meta_after"])
R["binding"] = {
    "before": {"bytes": len(before), "sha256": B, "trailing_lf": before.endswith(b"\n")},
    "after": {"bytes": len(after), "sha256": A},
    "appended": {"bytes": len(appended), "repr": repr(appended), "equals_grant_algorithm_literal": appended == algo_bytes,
                 "equals_plan_appended_text": appended == plan["after"]["appended_text"].encode(),
                 "equals_report_appended_text": appended == rep["file_change"]["appended"]["text"].encode()},
    "prefix_is_before": after[:len(before)] == before,
    "plan": {"before_sha": plan["before"]["sha256"], "before_sha_in_container": plan["before"]["sha256_in_container"], "after_sha": plan["after"]["sha256"],
             "appended_bytes": plan["after"]["appended_bytes"], "captured_at_utc": plan["captured_at_utc"], "conflict_mapping_present": plan["conflict_mapping_present"]},
    "journal": {"before_sha_expected": jrn["before_sha_expected"], "after_sha_intended": jrn["after_sha_intended"], "sha_final": jrn["sha_final"],
                "append_bytes": jrn["append_bytes"], "outcome": jrn["outcome"], "started_at_utc": jrn["started_at_utc"], "finished_at_utc": jrn["finished_at_utc"],
                "steps": [s["step"] for s in jrn["steps"]]},
    "meta": {"sha256_in_container": meta["sha256_in_container"], "stat": meta["stat"], "bytes": meta["bytes"]},
    "report": {"before_sha": rep["file_change"]["before"]["sha256"], "after_sha": rep["file_change"]["after"]["sha256"], "appended_bytes": rep["file_change"]["appended"]["bytes"]},
    "consistent": {
        "before_sha_everywhere": B == plan["before"]["sha256"] == plan["before"]["sha256_in_container"] == meta["sha256_in_container"] == jrn["before_sha_expected"] == rep["file_change"]["before"]["sha256"] == B_SHA,
        "after_sha_everywhere": A == plan["after"]["sha256"] == jrn["after_sha_intended"] == jrn["sha_final"] == rep["file_change"]["after"]["sha256"] == A_SHA,
        "sizes_249_319_70": len(before) == 249 and len(after) == 319 and len(appended) == 70 and plan["after"]["appended_bytes"] == 70 and jrn["append_bytes"] == 70 and rep["file_change"]["appended"]["bytes"] == 70,
        "prefix_exact": after[:len(before)] == before and plan["after"]["prefix_is_before"] is True and jrn["checks"]["prefix_is_before"] is True,
        "append_equals_grant_algorithm": appended == algo_bytes,
        "inode_476621_everywhere": all("inode=476621" in s for s in stat_strings),
        "uid0_gid0_mode644_everywhere": all("uid=0 gid=0 mode=644" in s for s in stat_strings),
        "journal_outcome_APPLIED": jrn["outcome"] == "APPLIED",
        "timeline_plan_before_apply": plan["captured_at_utc"] < jrn["started_at_utc"] <= jrn["finished_at_utc"],
    }}
rows = []
for sec in ("inputs", "hosts_before_after", "author_evidence"):
    for e in ev[sec]:
        p = REPO / e["path"]; got = sha(p); sz = p.stat().st_size
        rows.append({"section": sec, "path": e["path"], "expected": e["sha256"], "actual": got, "match": got == e["sha256"], "bytes_match": sz == e["bytes"]})
R["evidence_manifest_entries"] = {"count": len(rows), "matched": sum(r["match"] and r["bytes_match"] for r in rows), "rows": rows}
# archived BEFORE content (Docker default hosts: localhost/container-IP/compose-links only; no credentials)
R["before_content"] = before.decode("utf-8", "replace")
R["after_tail_from_before_len"] = after[len(before):].decode("utf-8", "replace")
R["domain_lines_in_after"] = [l for l in after.decode("utf-8", "replace").splitlines() if "siliconflow" in l]
R["all_pass"] = (all(r["match"] for r in R["reference_files"]) and R["manifest_files"]["matched"] == R["manifest_files"]["count"] == 20
    and R["immutable_witnesses"]["matched"] == R["immutable_witnesses"]["count"] == 62 and all(R["binding"]["consistent"].values())
    and R["evidence_manifest_entries"]["matched"] == R["evidence_manifest_entries"]["count"] and all(r["match"] for r in R["grant_named_inputs"]))
(OUT / "freeze_check.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"reference_all_match": all(r["match"] for r in R["reference_files"]), "manifest_files": f'{R["manifest_files"]["matched"]}/{R["manifest_files"]["count"]}',
    "immutable": f'{R["immutable_witnesses"]["matched"]}/{R["immutable_witnesses"]["count"]}', "grant_witnesses_identical_to_manifest": R["grant_vs_manifest_witnesses"]["identical"],
    "binding_consistent": R["binding"]["consistent"], "evidence_entries": f'{R["evidence_manifest_entries"]["matched"]}/{R["evidence_manifest_entries"]["count"]}',
    "appended": R["binding"]["appended"], "domain_lines_in_after": R["domain_lines_in_after"], "all_pass": R["all_pass"]}, ensure_ascii=False, indent=1))
