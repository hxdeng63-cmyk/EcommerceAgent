p = r".\scripts\08_build_review.py"
lines = open(p, encoding="utf-8").read().splitlines()
for i, l in enumerate(lines):
    if "07_final_integrity.json" in l and l.strip().startswith("R("):
        lines[i] = l.replace("R(", "R(", 1)  # noop marker
        print("source line:", i + 1, l.strip()[:120])
        break
open(p, "w", encoding="utf-8").write("\n".join(lines) + "\n")
