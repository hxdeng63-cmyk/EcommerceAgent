# -*- coding: utf-8 -*-
"""APP514-DENIAL step2: verify frozen official java sources — SHAs + key lines + call order."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
lst = json.load(open(REPO + r"\Temp\app514_ro_author\denial_diag\official_sources.json", encoding="utf-8"))
BASE = REPO + r"\Temp\app514_ro_author\denial_diag\official_src"

res = {"files": {}, "key_claims": {}}
for rel, meta in lst["files"].items():
    name = rel.split("/")[-1]
    fp = os.path.join(BASE, "fe__fe-core__src__main__java__org__apache__doris__" + name)
    if not os.path.isfile(fp):
        # nested path fallback
        fp2 = os.path.join(BASE, "fe__fe-core__src__main__java__org__apache__doris__" + rel.split("org/apache/doris/")[-1].replace("/", "__"))
        fp = fp2 if os.path.isfile(fp2) else fp
    rec = {"declared_sha": (meta.get("sha256") or "none")[:16], "url_status": meta.get("status", "fetched")}
    if os.path.isfile(fp):
        rec["sha_match"] = hashlib.sha256(open(fp, "rb").read()).hexdigest() == meta.get("sha256")
        rec["lines"] = sum(1 for _ in open(fp, encoding="utf-8", errors="ignore"))
    else:
        rec["sha_match"] = False
    res["files"][name] = rec

def get(name):
    for fn in os.listdir(BASE):
        if fn.endswith("__" + name):
            return open(os.path.join(BASE, fn), encoding="utf-8", errors="ignore").read().splitlines()
    return None

def show(lines, name, a, b, tag):
    out = []
    for i in range(a - 1, min(b, len(lines))):
        out.append("%s L%d: %s" % (name, i + 1, lines[i].rstrip()[:120]))
    res["key_claims"][tag] = out

# 1 DeleteFromCommand.run(): setSkipAuth + fold early-return + LOAD check after
d = get("DeleteFromCommand.java")
if d:
    show(d, "DeleteFromCommand", 160, 200, "C1_delete_run_160_200")
# 2 DeleteHandler.processEmptyRelation
dh = get("DeleteHandler.java")
if dh:
    i0 = next((i for i, l in enumerate(dh) if "processEmptyRelation" in l), None)
    if i0 is not None:
        show(dh, "DeleteHandler", i0 + 1, i0 + 14, "C1_processEmptyRelation")
# 3 FoldConstantRuleOnFE visitAnd fold
fc = get("FoldConstantRuleOnFE.java")
if fc:
    show(fc, "FoldConstantRuleOnFE", 330, 350, "C1_fold_children_336_347")
    show(fc, "FoldConstantRuleOnFE", 405, 420, "C1_visitAnd_413_414")
# 4 UpdateCommand.run() -> InsertIntoTableCommand
u = get("UpdateCommand.java")
if u:
    show(u, "UpdateCommand", 120, 140, "C2_update_run_128_130")
ic = get("InsertIntoTableCommand.java")
if ic:
    idx = [i for i, l in enumerate(ic) if "Only unique table could be updated" in l or "LOAD" in l and "check" in l.lower()]
    show(ic, "InsertIntoTableCommand", 265, 280, "C2_insert_load_auth_270_276")
    j = next((i for i, l in enumerate(ic) if "Only unique table could be updated" in l), None)
    if j is not None:
        show(ic, "InsertIntoTableCommand", max(1, j - 3), j + 3, "C2_unique_err_line_%d" % (j + 1))
# 5 AccessPrivilege.fromName
ap = get("AccessPrivilege.java")
if ap:
    show(ap, "AccessPrivilege", 85, 98, "C4_fromName_91_93")

with open(r".\results\02_official_src_verify.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("files:")
for k, v in res["files"].items(): print("  %-28s sha_match=%s lines=%s" % (k, v.get("sha_match"), v.get("lines")))
print("key claims captured:", sorted(res["key_claims"].keys()))
