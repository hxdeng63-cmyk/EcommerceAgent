# -*- coding: utf-8 -*-
"""MC-07D-r2 step r7: final integrity (4 frozen + r2 41 + 562) + inherited NB persistence."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

FROZEN = {
    REPO + r"\docs\implementation\MC-07D\revision2\execution_report.json": "535018c4c6eed0f870329172dfe47ffcf749a333a07ad91e5358eec943e1fe64",
    REPO + r"\docs\implementation\runtime\MC-07D_stopped_manifest_r2.json": "9e0020de5d4d2a6a33c007abbc487bb992e46801d1f841c60c44b65c85d10b7a",
    REPO + r"\docs\implementation\runtime\MC-07D_revision2_scope_and_ownership.json": "0c5037e28a9731d84e13f3c467657eed3855804f0ee57e8fc25eb176f9c2a8ea",
    REPO + r"\docs\implementation\runtime\MC-07D_revision2_source\manifest.json": "7f70458a7346970163ad911d0fa560f08ad8f01a07a1fd5926555d05c22c370a",
}
man = json.load(open(REPO + r"\docs\implementation\runtime\MC-07D_stopped_manifest_r2.json", encoding="utf-8"))
bad = [k for k, e in FROZEN.items() if not os.path.isfile(k) or sha256_file(k) != e]
for rel, s in list(man.get("files", {}).items()) + list(man.get("immutable_source_witnesses", {}).items()):
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    if not os.path.isfile(fp) or sha256_file(fp) != s:
        bad.append(rel)
res = {"all_unchanged": not bad, "bad": bad[:8],
       "checked": len(FROZEN) + len(man.get("files", {})) + len(man.get("immutable_source_witnesses", {}))}

# inherited NB persistence (bytes identity, no re-execution)
wits = man.get("immutable_source_witnesses", {})
res["nb1_loader_unchanged"] = wits.get("services/commerce_metric_expansion/registry20.py") == "a62ce028c0ae2860f8cc43bacab5aab805defb3db67d2135b24784553d5f9119"
em_c = REPO + r"\docs\implementation\MC-07C\evidence_manifest.json"
em = json.load(open(em_c, encoding="utf-8"))
res["nb2_badref_persists"] = any(r.get("path") == "docs/implementation/MC07A/revision3/metric_wiring_matrix.json" and not r.get("sha256")
                                 for r in em.get("reused_references", []))

with open(r".\revision2\results\r7_final_integrity.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("final integrity:", res["all_unchanged"], "| checked:", res["checked"], "| bad:", res["bad"])
print("NB1 loader unchanged (gap persists):", res["nb1_loader_unchanged"])
print("NB2 MC-07C manifest bad ref persists:", res["nb2_badref_persists"])
