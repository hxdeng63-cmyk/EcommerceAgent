p = r".\scripts\08_build_review.py"
lines = open(p, encoding="utf-8").read().splitlines()
lines[18] = "                                      R(" + chr(34) + "03_root_docs_chain.json" + chr(34) + "), R(" + chr(34) + "04_live_newuser_verify.json" + chr(34) + "),"
lines[19] = "                                      R(" + chr(34) + "05b_workload_columns.json" + chr(34) + "), R(" + chr(34) + "06_author_tests.json" + chr(34) + "), R(" + chr(34) + "06_final_integrity.json" + chr(34) + ")),"
open(p, "w", encoding="utf-8").write(chr(10).join(lines) + chr(10))
print("tuple fixed")
