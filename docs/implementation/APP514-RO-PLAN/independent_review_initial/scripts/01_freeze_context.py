# -*- coding: utf-8 -*-
"""APP514-RO-PLAN step1: verify 3 frozen + 27 manifest + witnesses; extract scope/report context."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
FROZEN = {
    "stopped_manifest": (REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_stopped_manifest.json",
                          "b5a941f772fd2d69436dcf63875e2d59a6cff3824fd393fc566f2490e80aa1f5"),
    "scope": (REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_scope_and_ownership.json",
               "7fab67b97d4f4a351a7598978914f05d0e493162e35d0ad5f44125028303795a"),
    "report": (REPO + r"\docs\implementation\APP514-RO-PLAN\execution_report.json",
                "a2fa739746bf0bf043629121305ab2e386008d79961dc8412d18d4a0474fbbcf"),
}
HEX64 = re.compile(r"^[0-9a-f]{64}$")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

res = {"frozen": {}, "files": [], "witnesses": [], "ok": True}
for k, (p, e) in FROZEN.items():
    got = sha256_file(p) if os.path.isfile(p) else None
    res["frozen"][k] = {"path": p, "expected": e, "actual": got, "match": got == e}
    res["ok"] = res["ok"] and got == e

man = json.load(open(FROZEN["stopped_manifest"][0], encoding="utf-8"))
res["manifest_keys"] = sorted(man.keys())

def verify_map(m, bucket):
    bad, n = [], 0
    for rel, s in m.items():
        n += 1
        good = bool(isinstance(s, str) and HEX64.match(s))
        fp = os.path.join(REPO, rel.replace("/", os.sep))
        ok = good and os.path.isfile(fp) and sha256_file(fp) == s
        if not ok:
            bad.append({"rel": rel, "exists": os.path.isfile(fp)})
    res[bucket] = {"count": n, "all_ok": not bad, "failures": bad}
    return n, not bad

nf, okf = verify_map(man.get("files", {}), "files")
nw, okw = verify_map(man.get("immutable_source_witnesses", {}), "witnesses")
res["ok"] = res["ok"] and okf and okw
res["stage"] = man.get("stage"); res["producer_session"] = man.get("producer_session")
res["producer_actual_closed_turn"] = man.get("producer_actual_closed_turn")
res["producer_native_model"] = man.get("producer_native_model")

sc = json.load(open(FROZEN["scope"][0], encoding="utf-8"))
rep = json.load(open(FROZEN["report"][0], encoding="utf-8"))
res["scope_keys"] = sorted(sc.keys())
res["scope"] = {k: sc.get(k) for k in ("new_files", "existing_source_modifications", "allowed_output_dirs",
                                       "authority", "producer_expected_actual_turn", "stage",
                                       "allow_database_acl_change", "allow_execution", "execution_gate",
                                       "g4", "notes") if k in sc}
res["report_keys"] = sorted(rep.keys())
res["report_summary"] = {k: rep.get(k) for k in ("stage", "actual_turn", "producer_session", "plan_path",
                                                 "plan_sha256", "connector_profile_written", "apply_disabled",
                                                 "g4_closed", "app_readonly_user_created", "not_done_by_design",
                                                 "signing_scope", "host_requires_verification", "ready_for_review") if k in rep}
sha_checks = {}
for rel, sha in (rep.get("new_files_sha256") or {}).items():
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    actual = sha256_file(fp) if os.path.isfile(fp) else None
    sha_checks[rel] = {"declared": sha[:16], "actual": (actual or "")[:16], "match": actual == sha}
res["new_files_sha_check"] = sha_checks

with open(r".\results\01_freeze_context.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("frozen 3 match:", all(v["match"] for v in res["frozen"].values()))
print("files:", nf, "ok:", okf, "| witnesses:", nw, "ok:", okw)
print("stage:", res["stage"], "| producer:", res["producer_session"], "turn", res["producer_actual_closed_turn"], res.get("producer_native_model"))
print("scope new_files:", json.dumps(res["scope"].get("new_files"), ensure_ascii=False))
print("scope existing_source_modifications:", json.dumps(res["scope"].get("existing_source_modifications"), ensure_ascii=False)[:200])
print("scope extra keys present:", [k for k in ("allow_database_acl_change","allow_execution","execution_gate","g4","notes") if k in sc])
print("new_files_sha all match:", all(v["match"] for v in sha_checks.values()), "| count:", len(sha_checks))
print("report keys:", res["report_keys"])
print("report summary:", json.dumps(res["report_summary"], ensure_ascii=False)[:600])
