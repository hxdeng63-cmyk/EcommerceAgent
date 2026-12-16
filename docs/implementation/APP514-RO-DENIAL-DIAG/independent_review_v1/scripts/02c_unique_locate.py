import json, os
REPO = r"E:\python\code\MultiAgent"
BASE = REPO + r"\Temp\app514_ro_author\denial_diag\official_src"
res = {}
for fn in os.listdir(BASE):
    if not fn.endswith(".java"):
        continue
    p = os.path.join(BASE, fn)
    lines = open(p, encoding="utf-8", errors="ignore").read().splitlines()
    hits = [(i + 1, l.strip()[:110]) for i, l in enumerate(lines) if "unique table could be updated" in l.lower() or "should be an olaptable" in l.lower()]
    if hits:
        res[fn.split("__")[-1]] = ["L%d: %s" % (i, l) for i, l in hits]
        j = hits[0][0]
        res[fn.split("__")[-1] + "_context"] = ["L%d: %s" % (i, lines[i - 1].strip()[:120]) for i in range(max(0, j - 6), min(len(lines), j + 3))]
with open(r".\results\02c_unique_locate.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
for k, v in res.items():
    print("====", k)
    for l in v: print("  ", l[:145])
