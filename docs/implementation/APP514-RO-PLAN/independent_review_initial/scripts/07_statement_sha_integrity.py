# -*- coding: utf-8 -*-
"""APP514 step7: statement SHA recompute, SHOW GRANTS column-shape evidence, final integrity."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

plan = json.load(open(REPO + r"\docs\implementation\APP514-RO-PLAN\plan.json", encoding="utf-8"))
res = {"statement_shas": {}}
ok_all = True
for s in plan["statements"]:
    text = s.get("sql") or ";\n".join(g["sql"] for g in s.get("grants", []))
    got = hashlib.sha256(text.encode("utf-8")).hexdigest()
    res["statement_shas"]["seq%d_%s" % (s["seq"], s["action"])] = {"declared": s["sha256"][:16], "recomputed": got[:16], "match": got == s["sha256"]}
    ok_all = ok_all and got == s["sha256"]
res["statement_shas_all_match"] = ok_all

me = json.load(open(REPO + r"\docs\implementation\APP514-RO-PLAN\metadata_evidence.json", encoding="utf-8"))
acc = me.get("accounts") or {}
res["accounts_keys"] = sorted(acc.keys())
for k, v in acc.items():
    if isinstance(v, list) and v and isinstance(v[0], dict):
        res["show_grants_columns_evidence"] = {"account": k, "columns": sorted(v[0].keys())}
        break
res["accounts_existing_users"] = [u for u in acc.keys()]

FROZEN = {
    REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_stopped_manifest.json": "b5a941f772fd2d69436dcf63875e2d59a6cff3824fd393fc566f2490e80aa1f5",
    REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_scope_and_ownership.json": "7fab67b97d4f4a351a7598978914f05d0e493162e35d0ad5f44125028303795a",
    REPO + r"\docs\implementation\APP514-RO-PLAN\execution_report.json": "a2fa739746bf0bf043629121305ab2e386008d79961dc8412d18d4a0474fbbcf",
}
man = json.load(open(REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_stopped_manifest.json", encoding="utf-8"))
bad = [k for k, e in FROZEN.items() if sha256_file(k) != e]
for rel, s in list(man.get("files", {}).items()) + list(man.get("immutable_source_witnesses", {}).items()):
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    if not os.path.isfile(fp) or sha256_file(fp) != s:
        bad.append(rel)
res["final_integrity_all_unchanged"] = not bad
res["checked"] = len(FROZEN) + len(man.get("files", {})) + len(man.get("immutable_source_witnesses", {}))

with open(r".\results\07_statement_sha_integrity.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("statement shas all match:", res["statement_shas_all_match"])
print("SHOW GRANTS columns evidence:", json.dumps(res.get("show_grants_columns_evidence"), ensure_ascii=False))
print("accounts seen:", res["accounts_keys"][:8])
print("final integrity:", res["final_integrity_all_unchanged"], "| checked:", res["checked"])
