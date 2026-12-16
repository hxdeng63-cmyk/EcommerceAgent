# -*- coding: utf-8 -*-
"""MC-07C independent review step 1: verify frozen bytes + 18 files + 76 witnesses."""
import hashlib, json, os

REPO = r"E:\python\code\MultiAgent"
FROZEN = {
    "stopped_manifest": (REPO + r"\docs\implementation\runtime\MC-07C_stopped_manifest.json",
                          "275949016d6d1dffa8551b624525c324e3bed1ae4ae2d7fb4dd146379f074293"),
    "scope_and_ownership": (REPO + r"\docs\implementation\runtime\MC-07C_scope_and_ownership.json",
                             "7a289a502930da86df38e05b2fc09c171eb3f08d584feb5a9aa887545c36152c"),
    "execution_report": (REPO + r"\docs\implementation\MC-07C\execution_report.json",
                          "149bdd15e235973af03c9e333d3ecba06905d2ca3894ebdd5070a40eba7f28df"),
}

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def verify_rel(rel_map, label):
    out, ok_all = [], True
    for rel, sha in sorted(rel_map.items()):
        fp = os.path.join(REPO, rel.replace("/", os.sep))
        rec = {"rel": rel, "declared": sha, "exists": os.path.isfile(fp)}
        if rec["exists"]:
            rec["actual"] = sha256_file(fp)
            rec["match"] = rec["actual"] == sha
        else:
            rec["actual"], rec["match"] = None, False
        rec["ok"] = rec["match"]
        ok_all = ok_all and rec["ok"]
        out.append(rec)
    return out, ok_all

result = {"repo_root": REPO, "frozen_files": {}, "files": [], "files_ok": False,
          "witnesses": [], "witnesses_ok": False, "ok": True}

for key, (path, expect) in FROZEN.items():
    entry = {"path": path, "expected": expect, "exists": os.path.isfile(path),
             "size_bytes": os.path.getsize(path) if os.path.isfile(path) else None}
    entry["actual"] = sha256_file(path) if entry["exists"] else None
    entry["match"] = entry["actual"] == expect
    entry["ok"] = entry["match"]
    result["frozen_files"][key] = entry
    result["ok"] = result["ok"] and entry["ok"]

with open(FROZEN["stopped_manifest"][0], "rb") as f:
    man = json.loads(f.read().decode("utf-8"))

result["files"], result["files_ok"] = verify_rel(man["files"], "files")
result["witnesses"], result["witnesses_ok"] = verify_rel(man["immutable_source_witnesses"], "witnesses")
result["file_count"] = len(man["files"])
result["witness_count"] = len(man["immutable_source_witnesses"])
result["stage"] = man.get("stage")
result["producer_session"] = man.get("producer_session")
result["producer_actual_closed_turn"] = man.get("producer_actual_closed_turn")
result["producer_native_model"] = man.get("producer_native_model")
result["local_default_metric_coverage"] = man.get("local_default_metric_coverage")
result["local_release_approved"] = man.get("local_release_approved")
result["full_project_complete"] = man.get("full_project_complete")
result["reference_clarifications"] = man.get("reference_clarifications")
result["ok"] = result["ok"] and result["files_ok"] and result["witnesses_ok"]
result["counts_match_task"] = (result["file_count"] == 18 and result["witness_count"] == 76)

with open(r".\results\01_freeze_result.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

print("frozen_ok =", all(e["ok"] for e in result["frozen_files"].values()))
print("files:", result["file_count"], "ok =", result["files_ok"])
print("witnesses:", result["witness_count"], "ok =", result["witnesses_ok"])
print("counts 18/76:", result["counts_match_task"])
print("overall_ok =", result["ok"])
