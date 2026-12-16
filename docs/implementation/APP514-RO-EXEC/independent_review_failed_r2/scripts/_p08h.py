p = r".\scripts\08_build_review.py"
s = open(p, encoding="utf-8-sig").read()
old = 'R("06_author_tests.json"), R("06_final_integrity.json"))'
new = 'R("06_author_tests.json"), R("06_final_integrity.json"), R("07_statement_sha_integrity.json"))'
if old in s:
    s = s.replace(old, new)
    print("added 8th: statement_sha loader")
open(p, "w", encoding="utf-8", newline="\n").write(s)
