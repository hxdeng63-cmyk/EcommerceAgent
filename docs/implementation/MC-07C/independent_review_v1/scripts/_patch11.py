p = r".\scripts\11_build_review_json.py"
s = open(p, encoding="utf-8").read()
old = '    r"docs\\implementation\\M C".replace(" C", "-07A\\\\revision3\\\\metric_wiring_matrix.json"),'
new = '    "docs\\\\implementation\\\\MC-07A\\\\revision3\\\\metric_wiring_matrix.json",'
assert old in s, "pattern not found"
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("patched ok")
