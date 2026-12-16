# -*- coding: utf-8 -*-
"""MC-07D step10: final E: integrity re-verify (frozen+301+95) + compose_response wiring check."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

FROZEN = {
    REPO + r"\docs\implementation\runtime\MC-07D_stopped_manifest.json": "9ee69aed1307af6a439d194385a148cc9679ba429ec5b5ac90e8af793c999cde",
    REPO + r"\docs\implementation\runtime\MC-07D_scope_and_ownership.json": "3e6b12a649ec58e7404436b2711abdd03ea953f56c5f284eee165244767d83be",
    REPO + r"\docs\implementation\MC-07D\execution_report.json": "407736d61c8acc2275c96e123b659ea0ae1e6f7b0cd05c5fd435fa79339c280a",
}
man = json.load(open(REPO + r"\docs\implementation\runtime\MC-07D_stopped_manifest.json", encoding="utf-8"))
bad = [k for k, e in FROZEN.items() if sha256_file(k) != e]
for rel, s in list(man.get("files", {}).items()) + list(man.get("immutable_source_witnesses", {}).items()):
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    if not os.path.isfile(fp) or sha256_file(fp) != s:
        bad.append(rel)
res = {"all_unchanged": not bad, "bad": bad[:8], "checked": 3 + len(man.get("files", {})) + len(man.get("immutable_source_witnesses", {}))}

# compose_response wiring: new files must not modify old runtime/guard or claim default entry
claims = {}
for rel in ["agent/commerce/metric_graph.py", "agent/commerce/metric_planner.py", "agent/commerce/metric_contracts.py",
            "services/commerce_metric_bridge.py", "services/unified_metric_projection.py", "services/unified_metric_fact_guard.py"]:
    s = open(os.path.join(REPO, rel.replace("/", os.sep)), encoding="utf-8").read()
    claims[rel.split("/")[-1]] = {"compose_response_refs": len(re.findall(r"compose_response", s)),
                                  "runtime_wiring_refs": len(re.findall(r"unified_runtime|register_route|add_route", s))}
res["compose_response_claims"] = claims
with open(r".\results\10_final_integrity.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("E: all unchanged:", res["all_unchanged"], "| checked:", res["checked"], "| bad:", res["bad"])
print("compose_response refs in new files:", claims)
