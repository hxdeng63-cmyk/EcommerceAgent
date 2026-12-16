p = r".\scripts\04_live_newuser_verify.py"
s = open(p, encoding="utf-8").read()
i = s.find("res[\"identity_ok\"] =")
assert i >= 0
j = s.find("\n", i)
new_line = 'res["identity_ok"] = all(v[0].replace(chr(39), "") == "commerce_dev514_ro@172.20.0.1" for v in iden.values())'
s = s[:i] + new_line + s[j:]
open(p, "w", encoding="utf-8").write(s)
print("identity check fixed")
