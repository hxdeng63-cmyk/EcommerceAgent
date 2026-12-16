import hashlib, json, os
REPO = r"E:\python\code\MultiAgent"
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1<<20), b""):
            h.update(c)
    return h.hexdigest()
FILES = {
 "stopped_manifest_r2": (REPO + r"\docs\implementation\runtime\APP514_RO_EXEC_stopped_manifest_r2.json", "9e49367e0f3e4ea1149b918d95d8eff7d816e313c3582524e182004b67a2dab2"),
 "verify_grant_acl": (REPO + r"\docs\implementation\runtime\APP514_RO_VERIFY_grant_acl_7b03212bbfb6.json", "23b1d26d9ecd2d47282cfb1c176dcacc6a8386105c408629eb713e34bae39cc8"),
 "report": (REPO + r"\docs\implementation\APP514-RO-EXEC\revision2\execution_report.json", "09f6749d6e4279399c1c7e50554365fe7513ea1ee5042e33434437d58eff0dfa"),
 "partial_manifest": (REPO + r"\docs\implementation\runtime\APP514_RO_EXEC_partial_stopped_manifest.json", "694f20c8fd87c7d652cbd6dff2b58447f82eadf7be292d43b91fc8ab4e4b699b"),
 "initial_grant": (REPO + r"\docs\implementation\runtime\APP514_RO_EXEC_grant_acl_7b03212bbfb6.json", "372fe726bc50f49a27aebef1826de00f3b2abe2346629fcdfcefa763a0f125af"),
 "builtin_decision": (REPO + r"\docs\implementation\runtime\APP514_RO_builtin_catalog_readback_decision.json", "e3cc8a98f359274cf1188453d9bd66e9293b4234b7dd7a201d84a7229b2f0b20"),
}
out = {}
allok = True
for k, (p, e) in FILES.items():
    ok = os.path.isfile(p)
    got = sha(p) if ok else None
    out[k] = {"path": p, "expected": e, "actual": got, "match": got == e, "size": os.path.getsize(p) if ok else None}
    allok = allok and got == e
print("all frozen docs match:", allok)
for k, v in out.items():
    print(" ", k, v["match"], v["size"])
json.dump(out, open(r"results\01_frozen_docs.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
