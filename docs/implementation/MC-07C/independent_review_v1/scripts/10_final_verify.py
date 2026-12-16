# -*- coding: utf-8 -*-
"""Step 10: final integrity re-verification (frozen bytes unchanged after all review activity) + aggregate."""
import hashlib, json, os

REPO = r"E:\python\code\MultiAgent"
def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

man = json.load(open(REPO + r"\docs\implementation\runtime\MC-07C_stopped_manifest.json", encoding="utf-8"))
checks = {
    "stopped_manifest": (REPO + r"\docs\implementation\runtime\MC-07C_stopped_manifest.json",
                          "275949016d6d1dffa8551b624525c324e3bed1ae4ae2d7fb4dd146379f074293"),
    "scope": (REPO + r"\docs\implementation\runtime\MC-07C_scope_and_ownership.json",
               "7a289a502930da86df38e05b2fc09c171eb3f08d584feb5a9aa887545c36152c"),
    "report": (REPO + r"\docs\implementation\MC-07C\execution_report.json",
                "149bdd15e235973af03c9e333d3ecba06905d2ca3894ebdd5070a40eba7f28df"),
}
bad = []
for k, (p, e) in checks.items():
    if sha256_file(p) != e:
        bad.append(k)
n_bad = 0
for rel, sha in list(man["files"].items()) + list(man["immutable_source_witnesses"].items()):
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    if not os.path.isfile(fp) or sha256_file(fp) != sha:
        bad.append(rel); n_bad += 1
result = {"frozen_unchanged": not bad, "bad": bad[:10], "total_checked": 3 + 18 + 76}
with open(r".\results\10_final_integrity.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
print("final integrity: frozen+18+76 all unchanged =", result["frozen_unchanged"], "| checked:", result["total_checked"])
