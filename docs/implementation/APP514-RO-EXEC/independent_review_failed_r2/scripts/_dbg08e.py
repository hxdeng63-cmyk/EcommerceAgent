p = r".\scripts\08_build_review.py"
raw = open(p, "rb").read()
newsrc = raw.decode("utf-8-sig")
marker = "checks = ["
i = newsrc.index(marker)
dbg = "import sys as _s; print('TUPLE_CHECK file=', _s.argv[0]); _r01 = (R(" + chr(34) + "01_frozen_docs.json" + chr(34) + "), R(" + chr(34) + "02_journal_chain.json" + chr(34) + "), R(" + chr(34) + "03_root_docs_chain.json" + chr(34) + "), R(" + chr(34) + "04_live_newuser_verify.json" + chr(34) + "), R(" + chr(34) + "05b_workload_columns.json" + chr(34) + "), R(" + chr(34) + "06_author_tests.json" + chr(34) + "), R(" + chr(34) + "06_final_integrity.json" + chr(34) + ")); print('TUPLE_LEN', len(_r01))" + chr(10)
newsrc2 = newsrc[:i] + dbg + newsrc[i:]
open(r".\scripts\08_dbg_probe.py", "w", encoding="utf-8", newline="\n").write(newsrc2)
print("probe written")
