p = r".\scripts\07_cancel_checkpoint.py"
s = open(p, encoding="utf-8").read()
old = 'names = [e.get("event") for e in e5]'
new = 'names = [e.get("type") for e in e5]'
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("patched type field")
