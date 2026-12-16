p = r".\scripts\02_official_src_verify.py"
s = open(p, encoding="utf-8").read()
old = '''def get(name):
    for f, meta in lst["files"].items():
        if f.split("/")[-1] == name:
            fp = os.path.join(BASE, "fe__fe-core__src__main__java__org__apache__doris__" + name)
            if os.path.isfile(fp):
                return open(fp, encoding="utf-8", errors="ignore").read().splitlines()
    return None'''
new = '''def get(name):
    for fn in os.listdir(BASE):
        if fn.endswith("__" + name):
            return open(os.path.join(BASE, fn), encoding="utf-8", errors="ignore").read().splitlines()
    return None'''
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("get() fixed")
