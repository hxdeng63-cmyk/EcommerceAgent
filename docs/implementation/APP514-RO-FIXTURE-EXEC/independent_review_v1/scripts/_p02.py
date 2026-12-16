import os
REPO = r"E:\python\code\MultiAgent"
BASE = REPO + r"\Temp\app514_ro_author\fixture_exec\official_src"
target = None
for fn in os.listdir(BASE):
    if fn.endswith("DeleteFromUsingCommand.java"):
        target = os.path.join(BASE, fn)
lines = open(target, encoding="utf-8", errors="ignore").read().splitlines()
out = ["==== DeleteFromUsingCommand.java FULL (113 lines) ===="]
out += ["L%d: %s" % (i + 1, l) for i, l in enumerate(lines)]
# also the InsertIntoTableCommand auth region (L265-280) for cross-ref
ic = None
for fn in os.listdir(BASE):
    if fn.endswith("insert__InsertIntoTableCommand.java"):
        ic = os.path.join(BASE, fn)
if ic:
    il = open(ic, encoding="utf-8", errors="ignore").read().splitlines()
    out.append("==== InsertIntoTableCommand L265-280 (auth) ====")
    out += ["L%d: %s" % (i + 1, il[i]) for i in range(264, 280)]
open(r".\results\delete_using_full_dump.txt", "w", encoding="utf-8").write(chr(10).join(out))
print("dumped", len(out), "lines")
