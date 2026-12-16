import json
from pathlib import Path
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roexec_review_v1")
R = lambda n: json.load(open(CWD / "results" / n, encoding="utf-8"))
a1, a2, a3, a4, a5b, a6, a6b = (R("01_frozen_docs.json"), R("02_journal_chain.json"),
                                      R("03_root_docs_chain.json"), R("04_live_newuser_verify.json"),
                                      R("05b_workload_columns.json"), R("06_author_tests.json"), R("06_final_integrity.json"))
print("MINI OK", a1["stage"])
