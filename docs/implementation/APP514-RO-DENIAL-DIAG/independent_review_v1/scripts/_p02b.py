p = r".\scripts\02b_src_order.py"
lines = open(p, encoding="utf-8-sig").read().splitlines()
j = next(i for i, l in enumerate(lines) if "json.dump" in l)
lines = lines[:j + 2]
open(p, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
print("file trimmed to", len(lines), "lines")
