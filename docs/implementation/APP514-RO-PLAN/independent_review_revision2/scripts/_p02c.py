p = r".\scripts\02_plan_v2_and_preservation.py"
s = open(p, encoding="utf-8").read()
old = 'text = s.get("sql") or ";\\n".join(g["sql"] for g in s.get("grants", []))'
new = 'text = s.get("sql") or (";" + chr(10)).join(g["sql"] for g in s.get("grants", []))'
assert old in s, "pattern missing"
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("fixed join escape")
