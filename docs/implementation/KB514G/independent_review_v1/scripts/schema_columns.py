# -*- coding: utf-8 -*-
"""KB514G-review-1 helper: print the 'columns' line of every schema entry (local read only) to choose distinctive vector targets."""
import json, pathlib
B = pathlib.Path(r"E:\python\code\MultiAgent\knowledge\generated\commerce_kb_514\bundles\commerce-kb-514-v1")
for e in json.loads((B / "entries.json").read_text(encoding="utf-8")):
    if e["ktype"] != "schema": continue
    cols = next((l for l in e["body"].split("\n") if l.startswith("columns(")), "(no columns line)")
    note = next((l for l in e["body"].split("\n") if l.startswith("note:")), "")
    print(f'{e["entry_id"]:<44} {cols[:200]} {note[:80]}')
print("--- metric lines 7-16 of m12/m13 ---")
E = {e["entry_id"]: e for e in json.loads((B / "entries.json").read_text(encoding="utf-8"))}
for k in ("metric:expansion:m12_avg_delivery_duration", "metric:expansion:m13_delivery_late_rate_naturaldays"):
    print(k); print("\n".join(l[:200] for l in E[k]["body"].split("\n")[6:16]))
