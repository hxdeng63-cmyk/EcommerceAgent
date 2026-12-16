p = r".\scripts\09_run_author_tests.py"
s = open(p, encoding="utf-8").read()
old = 'my_fixture = CWD / "fixtures" / "testfixture_registry"'
new = 'my_fixture = CWD / "fx"'
assert old in s, "pattern not found"
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("patched ok")
