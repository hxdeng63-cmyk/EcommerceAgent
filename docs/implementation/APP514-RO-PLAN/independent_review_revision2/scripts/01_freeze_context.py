# -*- coding: utf-8 -*-
"""APP514-r2 step1: verify 4 frozen artifacts + r2 manifest(20) + witnesses + scope/report extraction."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
FROZEN = {
    "stopped_manifest_r2": (REPO + r"\docs\implementation\runtime\APP514-RO-PLAN_stopped_manifest_r2.json",
                             "da674cf2bb687c09e34f0a33b859d0f6f8604a41d9d4a665e0e4526bd7e03964"),
    "scope_r2": (REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_revision2_scope_and_ownership.json",
                  "908fb74704eef1c42476d5646d0fcbf424d981b9233de7a9bc654f4947b21cca"),
    "report_r2": (REPO + r"\docs\implementation\APP514-RO-PLAN\revision2\execution_report.json",
                   "54e9f996c6e405c4f74a7f210b0991ed90a0663206b947a889a659da119ef7de"),
    "oldsrc_manifest": (REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_revision2_source\manifest.json",
                         "94ae67f8329d9a5957edb52a77ebf9cde7b69d5804de09b2b5ca8c9cf7b8e06f"),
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

man = json.load(open(FROZEN["stopped_manifest_r2"][0], encoding="utf-8"))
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
res["stage"] = man.get("stage"); res["revision"] = man.get("revision")
res["producer_session"] = man.get("producer_session"); res["producer_turn"] = man.get("producer_actual_closed_turn")

o2 = json.load(open(FROZEN["oldsrc_manifest"][0], encoding="utf-8"))
res["oldsrc"] = []
for item in (o2.get("files") if isinstance(o2.get("files"), list) else [o2] if isinstance(o2, dict) else []):
    rel, s, arch = item.get("path"), item.get("sha256"), item.get("archive_path")
    if not rel:
        continue
    ap = os.path.join(REPO, (arch or "").replace("/", os.sep))
    lp = os.path.join(REPO, rel.replace("/", os.sep))
    rec = {"rel": rel, "declared_old": (s or "")[:16],
           "snapshot_exists": os.path.isfile(ap),
           "snapshot_match": os.path.isfile(ap) and sha256_file(ap) == s,
           "live_differs": os.path.isfile(lp) and sha256_file(lp) != s}
    res["oldsrc"].append(rec)
    res["ok"] = res["ok"] and rec["snapshot_match"]

sc = json.load(open(FROZEN["scope_r2"][0], encoding="utf-8"))
rep = json.load(open(FROZEN["report_r2"][0], encoding="utf-8"))
res["scope_keys"] = sorted(sc.keys())
res["scope"] = {k: sc.get(k) for k in ("allowed_existing_files", "allowed_implementation_change",
                                       "allowed_output_dirs", "revision", "producer_expected_actual_turn") if k in sc}
res["report_keys"] = sorted(rep.keys())
res["report"] = {k: rep.get(k) for k in ("stage", "revision", "actual_turn", "fix_scope", "closes",
                                         "new_sources_sha256", "plan_v2", "plan_sha256", "host_evidence",
                                         "real_runtime_status", "tests", "not_done_by_design", "signing_scope",
                                         "reused_not_remeasured", "self_identified_non_blocking_disclosures") if k in rep}
sha_checks = {}
for rel, sha in (rep.get("new_sources_sha256") or rep.get("new_files_sha256") or {}).items():
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    actual = sha256_file(fp) if os.path.isfile(fp) else None
    sha_checks[rel] = {"declared": (sha or "")[:16], "actual": (actual or "")[:16], "match": actual == sha}
res["sources_sha_check"] = sha_checks

with open(r".\results\01_freeze_context.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("frozen 4 match:", all(v["match"] for v in res["frozen"].values()))
print("r2 manifest files:", nf, "ok:", okf, "| witnesses:", nw, "ok:", okw)
print("stage/revision:", res["stage"], res.get("revision"), "| producer turn:", res.get("producer_turn"))
print("oldsrc archive:")
for x in res["oldsrc"]: print("  ", json.dumps(x, ensure_ascii=False))
print("scope allowed_existing_files:", json.dumps(res["scope"].get("allowed_existing_files"), ensure_ascii=False)[:300])
print("scope allowed_implementation_change:", json.dumps(res["scope"].get("allowed_implementation_change"), ensure_ascii=False)[:300])
print("sources sha check match:", all(v["match"] for v in sha_checks.values()), "| n:", len(sha_checks))
print("report plan_v2/host:", json.dumps({k: rep.get(k) for k in ("plan_v2", "plan_sha256", "host_evidence")}, ensure_ascii=False)[:500])
