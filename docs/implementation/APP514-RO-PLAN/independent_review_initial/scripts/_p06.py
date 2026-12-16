p = r".\scripts\06_author_tests.py"
s = open(p, encoding="utf-8").read()
old = '''TP.REPO = my_f          # CLI test's TemporaryDirectory base -> reviewer cwd
assert Path(TR.FIXTURE) == my_f'''
new = '''TP.REPO = my_f          # CLI test's TemporaryDirectory base -> reviewer cwd
assert Path(TR.FIXTURE) == my_f
# shadow tree: module-source read test needs ops/doris/prepare_readonly_514.py under (redirected) REPO
import hashlib as _h
src = (REPO / "ops" / "doris" / "prepare_readonly_514.py").read_bytes()
dst = my_f / "ops" / "doris" / "prepare_readonly_514.py"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_bytes(src)
assert _h.sha256(dst.read_bytes()).hexdigest() == _h.sha256(src).hexdigest()  # same bytes'''
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("patched 06 with shadow tree")
