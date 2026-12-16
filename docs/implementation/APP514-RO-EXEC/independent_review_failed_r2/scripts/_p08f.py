p = r".\scripts\08_build_review.py"
lines = open(p, encoding="utf-8").read().splitlines()
Q = chr(34)
lines[19] = "                                      R(" + Q + "05b_workload_columns.json" + Q + "), R(" + Q + "06_author_tests.json" + Q + "),"
lines[20] = "                                      R(" + Q + "06_final_integrity.json" + Q + ")),"
open(p, "w", encoding="utf-8").write(chr(10).join(lines) + chr(10))
print("tuple now 8 items")
