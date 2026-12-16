import json, os, re
REPO = r"E:\python\code\MultiAgent"
BASE = REPO + r"\Temp\app514_ro_author\denial_diag\official_src"
res = {}
# 1 DeleteFromUsingCommand references in frozen sources
hits = {}
for fn in os.listdir(BASE):
    if not fn.endswith(".java"):
        continue
    lines = open(os.path.join(BASE, fn), encoding="utf-8", errors="ignore").read().splitlines()
    for i, l in enumerate(lines, 1):
        if "DeleteFromUsingCommand" in l:
            hits.setdefault(fn.split("__")[-1], []).append("L%d: %s" % (i, l.strip()[:110]))
res["delete_using_refs"] = hits
res["delete_using_class_present"] = any("DeleteFromUsingCommand.java" in fn for fn in os.listdir(BASE))
# 2 UNIQUE key table facts (frozen readonly metadata)
utf = json.load(open(REPO + r"\Temp\app514_ro_author\denial_diag\unique_table_facts.json", encoding="utf-8"))
res["unique_table_facts_head"] = json.dumps(utf, ensure_ascii=False)[:500]
rmn = json.load(open(REPO + r"\Temp\app514_ro_author\denial_diag\readonly_metadata_now.json", encoding="utf-8"))
s = json.dumps(rmn, ensure_ascii=False)
import re as _re
i = s.find("dws_sales_monthly_v1")
res["readonly_meta_unique_ctx"] = s[max(0, i - 120):i + 260] if i >= 0 else "n/a"
with open(r".\results\03_delete_using_check.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
for k, v in res.items():
    print("====", k)
    print(json.dumps(v, ensure_ascii=False)[:600] if isinstance(v, (dict, list)) else str(v)[:300])
