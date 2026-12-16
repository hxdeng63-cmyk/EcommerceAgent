p = r".\scripts\03_connector_r2_matrix.py"
s = open(p, encoding="utf-8").read()
old = "dsn=mysql://%s:%s@127.0.0.1" + chr(34)
new = "dsn=mysql://%s:%s@127.0.0.1:9030/db" + chr(34)
assert old in s, "old dsn not found"
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("dsn replaced ok")
