import json, os, re

REPO = r"E:\python\code\MultiAgent"
BASE = REPO + r"\Temp\app514_ro_author\denial_diag\official_src"
def load(name):
    for fn in os.listdir(BASE):
        if fn.endswith("__" + name):
            return open(os.path.join(BASE, fn), encoding="utf-8", errors="ignore").read().splitlines()
    return None

res = {}
d = load("DeleteFromCommand.java")
res["C1_delete_L175_200"] = ["DeleteFromCommand L%d: %s" % (i + 1, d[i].rstrip()[:130]) for i in range(174, 200)]
u = load("InsertIntoTableCommand.java")
hits = [(i + 1, l.strip()[:110]) for i, l in enumerate(u) if "unique table" in l.lower() or "checkTable" in l]
res["C2_unique_checktable_hits"] = ["L%d: %s" % (i, l) for i, l in hits[:8]]
j = next((i for i, l in enumerate(u) if "Only unique table could be updated" in l), None)
if j is not None:
    res["C2_unique_err_context"] = ["L%d: %s" % (i + 1, u[i].strip()[:120]) for i in range(max(0, j - 6), min(len(u), j + 3))]
meths = [(i + 1, l.strip()[:90]) for i, l in enumerate(u) if re.search(r"(public|private|protected)\s+\S+\s+(checkTable|initPlan|complete)", l)]
res["C2_method_markers"] = ["L%d: %s" % (i, l) for i, l in meths[:8]]

with open(r".\results\02b_src_order.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
for k, v in res.items():
    print("====", k)
    for l in v[:16]: print("  ", l[:145])
