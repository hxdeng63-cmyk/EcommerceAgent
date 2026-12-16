# -*- coding: utf-8 -*-
"""MC-07D step1: verify 3 frozen files + 301 manifest files + immutable witnesses + manifest reference audit."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
FROZEN = {
    "stopped_manifest": (REPO + r"\docs\implementation\runtime\MC-07D_stopped_manifest.json",
                          "9ee69aed1307af6a439d194385a148cc9679ba429ec5b5ac90e8af793c999cde"),
    "scope": (REPO + r"\docs\implementation\runtime\MC-07D_scope_and_ownership.json",
               "3e6b12a649ec58e7404436b2711abdd03ea953f56c5f284eee165244767d83be"),
    "report": (REPO + r"\docs\implementation\MC-07D\execution_report.json",
                "407736d61c8acc2275c96e123b659ea0ae1e6f7b0cd05c5fd435fa79339c280a"),
}
HEX64 = re.compile(r"^[0-9a-f]{64}$")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

res = {"frozen": {}, "files": [], "witnesses": [], "manifest_ref_audit": {}, "ok": True}

for k, (p, e) in FROZEN.items():
    ok_file = os.path.isfile(p)
    got = sha256_file(p) if ok_file else None
    res["frozen"][k] = {"path": p, "expected": e, "actual": got, "match": got == e}
    res["ok"] = res["ok"] and got == e

man = json.load(open(FROZEN["stopped_manifest"][0], encoding="utf-8"))
res["manifest_keys"] = sorted(man.keys())

def verify_map(m, bucket):
    bad, n = [], 0
    for rel, s in m.items():
        n += 1
        good_sha = bool(isinstance(s, str) and HEX64.match(s))
        fp = os.path.join(REPO, rel.replace("/", os.sep))
        ok = good_sha and os.path.isfile(fp) and sha256_file(fp) == s
        if not ok:
            bad.append({"rel": rel, "sha_is_64hex": good_sha, "exists": os.path.isfile(fp)})
    res[bucket] = {"count": n, "all_ok": not bad, "failures": bad}
    return n, not bad

n_files, ok_files = verify_map(man.get("files", {}), "files")
n_wit, ok_wit = verify_map(man.get("immutable_source_witnesses", {}), "witnesses")
res["ok"] = res["ok"] and ok_files and ok_wit

# manifest non-map reference audit: every path/sha pair anywhere in manifest JSON must be path str + 64hex (or disclosed)
ref_issues = []
def walk(o, path):
    if isinstance(o, dict):
        if "path" in o and "sha256" in o and isinstance(o.get("path"), str):
            s = o.get("sha256")
            if not (isinstance(s, str) and HEX64.match(s)):
                ref_issues.append({"at": path, "path": o.get("path"), "sha256": s})
        for k, v in o.items():
            walk(v, path + "/" + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            walk(v, path + "/%d" % i)
walk(man, "manifest")
res["manifest_ref_audit"] = {"path_sha_pairs": True, "issues": ref_issues}
res["stage"] = man.get("stage"); res["producer_session"] = man.get("producer_session")
res["producer_actual_closed_turn"] = man.get("producer_actual_closed_turn")
res["producer_native_model"] = man.get("producer_native_model")
res["local_default_metric_coverage"] = man.get("local_default_metric_coverage")
res["counts"] = {"files": n_files, "witnesses": n_wit}

with open(r".\results\01_freeze_verify.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("frozen_ok:", all(v["match"] for v in res["frozen"].values()))
print("files:", n_files, "all_ok:", ok_files, "| witnesses:", n_wit, "all_ok:", ok_wit)
print("manifest ref issues:", len(ref_issues))
for r in ref_issues[:10]: print("  ", json.dumps(r, ensure_ascii=False)[:160])
print("stage:", res["stage"], "| producer:", res["producer_session"], "| turn:", res["producer_actual_closed_turn"], "| model:", json.dumps(res["producer_native_model"]))
print("overall_ok:", res["ok"])
