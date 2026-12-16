# -*- coding: utf-8 -*-
"""KB514G-review-1: list the 53 published entries (id/ktype/code/title/keys) to choose independent retrieval targets. Local read only."""
import json, pathlib
C = pathlib.Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514g_pro_review_v1"); OUT = C / "out"
B = pathlib.Path(r"E:\python\code\MultiAgent\knowledge\generated\commerce_kb_514\bundles\commerce-kb-514-v1")
entries = json.loads((B / "entries.json").read_text(encoding="utf-8"))
rows = []
for e in entries:
    rows.append({"entry_id": e["entry_id"], "ktype": e["ktype"], "code": e.get("code"), "metric_id": e.get("metric_id"), "title": e.get("title"), "table": e.get("table"), "view": e.get("view"),
                 "body_head": e["body"].split("\n", 1)[1][:90] if "\n" in e["body"] else "", "content_sha256": e["content_sha256"][:12]})
(OUT / "entries_list.json").write_text(json.dumps({"count": len(entries), "keys": sorted(set(k for e in entries for k in e)), "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
print("count", len(entries)); print("keys", sorted(set(k for e in entries for k in e)))
for r in rows: print(f'{r["entry_id"]:<48} {r["ktype"]:<7} code={str(r["code"]):<38} title={r["title"]}')
