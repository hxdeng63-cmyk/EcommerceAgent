# -*- coding: utf-8 -*-
"""MC-07D-r2 step r1: verify 4 frozen artifacts + 41-file r2 manifest + scope/report extraction."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
FROZEN = {
    "report_r2": (REPO + r"\docs\implementation\MC-07D\revision2\execution_report.json",
                   "535018c4c6eed0f870329172dfe47ffcf749a333a07ad91e5358eec943e1fe64"),
    "stopped_manifest_r2": (REPO + r"\docs\implementation\runtime\MC-07D_stopped_manifest_r2.json",
                             "9e0020de5d4d2a6a33c007abbc487bb992e46801d1f841c60c44b65c85d10b7a"),
    "scope_r2": (REPO + r"\docs\implementation\runtime\MC-07D_revision2_scope_and_ownership.json",
                  "0c5037e28a9731d84e13f3c467657eed3855804f0ee57e8fc25eb176f9c2a8ea"),
    "old2src_manifest": (REPO + r"\docs\implementation\runtime\MC-07D_revision2_source\manifest.json",
                          "7f70458a7346970163ad911d0fa560f08ad8f01a07a1fd5926555d05c22c370a"),
}
HEX64 = re.compile(r"^[0-9a-f]{64}$")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

res = {"frozen": {}, "manifest_files": [], "witnesses": [], "old2src": {}, "ok": True}
for k, (p, e) in FROZEN.items():
    got = sha256_file(p) if os.path.isfile(p) else None
    res["frozen"][k] = {"path": p, "expected": e, "actual": got, "match": got == e}
    res["ok"] = res["ok"] and got == e

man = json.load(open(FROZEN["stopped_manifest_r2"][0], encoding="utf-8"))
res["manifest_keys"] = sorted(man.keys())

def verify_map(m, bucket):
    bad, n = [], 0
    for rel, s in m.items():
        n += 1
        good = bool(isinstance(s, str) and HEX64.match(s))
        fp = os.path.join(REPO, rel.replace("/", os.sep))
        ok = good and os.path.isfile(fp) and sha256_file(fp) == s
        if not ok:
            bad.append({"rel": rel, "exists": os.path.isfile(fp), "sha_ok": good})
    res[bucket] = {"count": n, "all_ok": not bad, "failures": bad}
    return n, not bad

nf, okf = verify_map(man.get("files", {}), "manifest_files")
nw, okw = verify_map(man.get("immutable_source_witnesses", {}), "witnesses")
res["ok"] = res["ok"] and okf and okw
res["stage"] = man.get("stage"); res["producer_session"] = man.get("producer_session")
res["producer_actual_closed_turn"] = man.get("producer_actual_closed_turn")
res["producer_native_model"] = man.get("producer_native_model")
res["report_rel"] = man.get("report"); res["scope_rel"] = man.get("scope")

old2 = json.load(open(FROZEN["old2src_manifest"][0], encoding="utf-8"))
res["old2src"]["keys"] = sorted(old2.keys()) if isinstance(old2, dict) else type(old2).__name__
checks = {}
if isinstance(old2, dict):
    items = old2.get("files", old2)
    if isinstance(items, dict):
        for rel, s in items.items():
            if isinstance(s, str) and HEX64.match(s):
                fp = os.path.join(REPO, rel.replace("/", os.sep)) if not rel.startswith("docs") else os.path.join(REPO, rel.replace("/", os.sep))
                fp2 = os.path.join(REPO, r"docs\implementation\runtime\MC-07D_revision2_source", rel.replace("/", os.sep))
                actual_live = sha256_file(fp) if os.path.isfile(fp) else None
                actual_snap = sha256_file(fp2) if os.path.isfile(fp2) else None
                checks[rel] = {"declared_old_sha": s[:16], "snapshot_matches_declared": actual_snap == s,
                               "live_differs_from_old": actual_live != s}
res["old2src"]["checks"] = checks

sc = json.load(open(FROZEN["scope_r2"][0], encoding="utf-8"))
rep = json.load(open(FROZEN["report_r2"][0], encoding="utf-8"))
res["scope"] = {"keys": sorted(sc.keys()), "new_files": sc.get("new_files"),
                "existing_source_modifications": sc.get("existing_source_modifications"),
                "allowed_output_dirs": sc.get("allowed_output_dirs"),
                "witness_count": len(sc.get("immutable_source_witnesses", {})),
                "producer_actual": sc.get("producer_expected_actual_turn")}
res["report"] = {"keys": sorted(rep.keys()), "stage": rep.get("stage"), "revision": rep.get("revision"),
                 "producer_actual_turn": rep.get("actual_turn"), "producer_session": rep.get("producer_session"),
                 "fix_scope": rep.get("fix_scope", rep.get("correction_scope")),
                 "new_files_sha256": rep.get("new_files_sha256"),
                 "not_done_by_design": rep.get("not_done_by_design"),
                 "signing_scope": rep.get("signing_scope"),
                 "tests": rep.get("tests"),
                 "default_entry_state": rep.get("default_entry_state")}

new_sha_ok = {}
for rel, sha in (rep.get("new_files_sha256") or {}).items():
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    actual = sha256_file(fp) if os.path.isfile(fp) else None
    new_sha_ok[rel] = {"declared": sha[:16], "actual": (actual or "")[:16], "match": actual == sha}
res["report"]["new_files_sha_check"] = new_sha_ok

with open(r".\revision2\results\r1_freeze_context.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("frozen 4 match:", all(v["match"] for v in res["frozen"].values()))
print("r2 manifest files:", nf, "ok:", okf, "| witnesses:", nw, "ok:", okw)
print("stage:", res["stage"], "| producer turn:", res["producer_actual_closed_turn"], res.get("producer_native_model"))
print("scope new_files:", json.dumps(res["scope"]["new_files"], ensure_ascii=False))
print("scope existing_source_modifications:", res["scope"]["existing_source_modifications"])
print("scope witnesses:", res["scope"]["witness_count"])
print("old2src checks:", json.dumps(res["old2src"]["checks"], indent=1)[:400])
print("report new_files_sha_check match:", all(v["match"] for v in new_sha_ok.values()))
print("report fix_scope:", json.dumps(res["report"]["fix_scope"], ensure_ascii=False)[:300])
print("report tests:", json.dumps(res["report"].get("tests"), ensure_ascii=False)[:300])
