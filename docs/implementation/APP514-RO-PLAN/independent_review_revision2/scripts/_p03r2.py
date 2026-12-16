p = r".\scripts\03_connector_r2_matrix.py"
s = open(p, encoding="utf-8").read()
old = 'code=e.code)' + chr(10) + 'rc = R.ReadonlyConnection'
new = 'code=e.code, detail=str(e)[:140])' + chr(10) + 'rc = R.ReadonlyConnection'
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("detail recorded")
