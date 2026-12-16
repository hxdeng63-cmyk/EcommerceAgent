# -*- coding: utf-8 -*-
"""APP514 step5: FE-seen source host for THIS machine via signed root factory (readonly metadata only)."""
import json, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
from services.commerce_metric_expansion import engine

out = {"queries": [], "ok": None, "error": None}
try:
    conn = engine.default_connection_factory()
    cur = conn.cursor()
    for q in ("SELECT USER()", "SELECT CURRENT_USER()"):
        cur.execute(q)
        rows = cur.fetchall()
        out["queries"].append({"q": q, "rows": [[str(c) for c in r] for r in rows]})
    conn.close()
    out["ok"] = True
except Exception as e:  # noqa: BLE001
    out["ok"] = False
    out["error"] = "%s:%s" % (type(e).__name__, str(e)[:160])

# machine-checkable evaluation vs plan host 127.0.0.1
plan_host = "127.0.0.1"
fe_user_rows = []
for q in out["queries"]:
    if q["q"] == "SELECT USER()":
        fe_user_rows = q["rows"]
seen_hosts = sorted({r[0].split("@", 1)[1] for r in fe_user_rows if "@" in (r[0] or "")})
out["fe_seen_hosts_for_this_connection"] = seen_hosts
if seen_hosts:
    match = [h for h in seen_hosts if h == plan_host]
    out["plan_host_matches_fe"] = bool(match)
    out["verdict"] = ("MATCH: FE sees " + ",".join(seen_hosts) + " for loopback-originated connections") if match else \
        ("MISMATCH: FE sees " + ",".join(seen_hosts) + " != plan host 127.0.0.1 -> new user @127.0.0.1 would NOT match this client; "
         "execution requires host re-derivation (or '%' choice by root) before grant")
else:
    out["verdict"] = "UNVERIFIABLE: USER() did not expose client host — keep host_requires_verification as blocking pre-close condition"
out["plan_host"] = plan_host

with open(CWD / "results" / "05_host_verify.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("ok:", out["ok"], out.get("error") or "")
print("USER() rows:", out["queries"][0]["rows"] if out["queries"] else None)
print("CURRENT_USER() rows:", out["queries"][1]["rows"] if len(out["queries"]) > 1 else None)
print("fe_seen_hosts:", seen_hosts)
print("verdict:", out["verdict"])
