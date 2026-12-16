p = r".\scripts\07_cancel_checkpoint.py"
s = open(p, encoding="utf-8").read()
old = '''res.append({"case": "observer_event_sequence",
            "ok": (r5["status"] == "complete_verified"
                   and nodes[:5] == ["planner", "sql", "analysis", "validate", "report"]
                   and "sql_ok" in names and "validate_ok" in names and "report_ok" in names),
            "first_nodes": nodes[:5], "n_events": len(e5)})'''
new = '''seen = []
for nd in nodes:
    if nd not in seen:
        seen.append(nd)
res.append({"case": "observer_event_sequence",
            "ok": (r5["status"] == "complete_verified"
                   and seen == ["planner", "sql", "analysis", "validate", "report"]
                   and "sql_ok" in names and "validate_ok" in names and "report_ok" in names),
            "node_order_unique": seen, "n_events": len(e5)})'''
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("patched")
