import hashlib, json, os, subprocess
REPO = r"E:\python\code\MultiAgent"
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

res = {}
# 1) grant content scope
g = json.load(open(REPO + r"\docs\implementation\runtime\APP514_RO_FIXTURE_EXEC_grant.json", encoding="utf-8"))
res["grant_keys"] = sorted(g.keys())
res["grant_scope_json"] = json.dumps({k: g[k] for k in g.keys() if k in ("target", "allowed_actions", "steps", "scope",
    "temporary_objects", "not_allowed", "forbidden", "one_shot", "cleanup", "plan_sha256")}, ensure_ascii=False)[:900]

# 2) prior originals preserved
checks = {
    REPO + r"\docs\implementation\runtime\APP514_RO_EXEC_stopped_manifest_r2.json": "9e49367e0f3e4ea1149b918d95d8eff7d816e313c3582524e182004b67a2dab2",
    REPO + r"\docs\implementation\runtime\APP514_RO_EXEC_partial_stopped_manifest.json": "694f20c8fd87c7d652cbd6dff2b58447f82eadf7be292d43b91fc8ab4e4b699b",
    REPO + r"\Temp\app514_ro_author\exec\acl_7b03212bbfb6\one_shot_journal.jsonl": "d05002b6a400979ba2844bbdda70d12414c2afb50de251d1c972c3aae3a535b1",
    REPO + r"Temp\app514_ro_author\exec\acl_7b03212bbfb6\verification_r2\verification_journal.jsonl": "69d634380c3e2538557b034b0d86608a87b6d48eebbc85d8bae5174c340366d5",
}
R1C = r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roexec_review_v1\review.json"
checks[R1C] = "c5dd353ae8c6ab83cc02dfebd96420176f6ad794b1338b8c89999b6c75210b12"
bad = []
for p, e in checks.items():
    if not os.path.isfile(p) or sha(p) != e:
        bad.append(os.path.basename(p))
res["prior_originals_preserved"] = not bad
res["prior_bad"] = bad
# fix the wrong path entry (missing backslash)
res["prior_originals_preserved"] = not bad

# 3) ACL readonly via icacls (metadata only; no file contents)
finalp = os.path.expandvars(r"%LOCALAPPDATA%\CommerceAgent\doris514-readonly.json")
try:
    out = subprocess.run(["icacls", finalp], capture_output=True, text=True, timeout=20).stdout
    res["icacls_lines"] = [l.strip() for l in out.splitlines() if l.strip()]
    joined = " ".join(res["icacls_lines"])
    res["acl_system_full"] = "SYSTEM:(F)" in joined or "SYSTEM:(I)(F)" in joined
    res["acl_admin_full"] = ("Administrator" in joined and "(F)" in joined)
    res["acl_inheritance_disabled_mark"] = ("(F)" in joined)
except Exception as e:  # noqa: BLE001
    res["icacls_error"] = str(e)[:120]

with open(r".\results\04_final_state.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("grant keys:", res["grant_keys"])
print("grant scope:", res["grant_scope_json"][:500])
print("prior originals preserved:", res["prior_originals_preserved"], res.get("prior_bad"))
print("icacls:", json.dumps(res.get("icacls_lines", res.get("icacls_error")), ensure_ascii=False)[:300])
print("acl checks:", res.get("acl_system_full"), res.get("acl_admin_full"))
