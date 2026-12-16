# -*- coding: utf-8 -*-
"""APP514-r2 step7: final integrity (4 frozen + 20 + 57) + inherited-NB state."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

FROZEN = {
    REPO + r"\docs\implementation\runtime\APP514-RO-PLAN_stopped_manifest_r2.json": "da674cf2bb687c09e34f0a33b859d0f6f8604a41d9d4a665e0e4526bd7e03964",
    REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_revision2_scope_and_ownership.json": "908fb74704eef1c42476d5646d0fcbf424d981b9233de7a9bc654f4947b21cca",
    REPO + r"\docs\implementation\APP514-RO-PLAN\revision2\execution_report.json": "54e9f996c6e405c4f74a7f210b0991ed90a0663206b947a889a659da119ef7de",
    REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_revision2_source\manifest.json": "94ae67f8329d9a5957edb52a77ebf9cde7b69d5804de09b2b5ca8c9cf7b8e06f",
}
man = json.load(open(REPO + r"\docs\implementation\runtime\APP514-RO-PLAN_stopped_manifest_r2.json", encoding="utf-8"))
bad = [k for k, e in FROZEN.items() if sha256_file(k) != e]
for rel, s in list(man.get("files", {}).items()) + list(man.get("immutable_source_witnesses", {}).items()):
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    if not os.path.isfile(fp) or sha256_file(fp) != s:
        bad.append(rel)
res = {"all_unchanged": not bad, "bad": bad[:8],
       "checked": len(FROZEN) + len(man.get("files", {})) + len(man.get("immutable_source_witnesses", {}))}

# inherited NB state by bytes
wits = man.get("immutable_source_witnesses", {})
res["mc07c_loader_gap_persists"] = wits.get("services/commerce_metric_expansion/registry20.py") == "a62ce028c0ae2860f8cc43bacab5aab805defb3db67d2135b24784553d5f9119"
em_c = REPO + r"\docs\implementation\MC-07C\evidence_manifest.json"
em = json.load(open(em_c, encoding="utf-8"))
res["mc07c_badref_persists"] = any(r.get("path") == "docs/implementation/MC07A/revision3/metric_wiring_matrix.json" and not r.get("sha256")
                                   for r in em.get("reused_references", []))
with open(r".\results\07_final_integrity.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("final integrity:", res["all_unchanged"], "| checked:", res["checked"], "| bad:", res["bad"])
print("MC-07C loader gap persists (NB carried):", res["mc07c_loader_gap_persists"])
print("MC-07C badref persists (NB carried):", res["mc07c_badref_persists"])
