p = r".\scripts\08_build_review.py"
s = open(p, encoding="utf-8").read()
s = s.replace("r05b, r06 = (R(", "r05b, r06, r06b = (R(")
s = s.replace('R("06_author_tests.json"), R("07_final_integrity.json"))',
              'R("06_author_tests.json"), R("06_final_integrity.json"))')
s = s.replace('r06["partial_manifest_entries_unchanged"] and r06["r1_review_intact"]',
              'r06b["partial_manifest_entries_unchanged"] and r06b["r1_review_intact"]')
s = s.replace('{"id": "final_integrity_68_unchanged", "ok": r06["overall"]},',
              '{"id": "final_integrity_68_unchanged", "ok": r06b["overall"]},')
open(p, "w", encoding="utf-8").write(s)
print("fixed unpack")
