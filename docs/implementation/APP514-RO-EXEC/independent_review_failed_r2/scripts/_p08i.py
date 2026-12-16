p = r".\scripts\08_build_review.py"
s = open(p, encoding="utf-8-sig").read()
s = s.replace('r01, r02, r03, r04, r05, r05b, r06, r06b = (',
              'r01, r02, r03, r04, r05b, r06, r06b = (')
s = s.replace('R("06_author_tests.json"), R("06_final_integrity.json"), R("07_statement_sha_integrity.json"))',
              'R("06_author_tests.json"), R("06_final_integrity.json"))')
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("7 names, 7 loaders")
