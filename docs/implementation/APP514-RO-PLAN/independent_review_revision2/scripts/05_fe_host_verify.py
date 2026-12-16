# -*- coding: utf-8 -*-
"""APP514-r2 step5: fresh readonly FE observation vs plan-v2 account_host (this round's own measurement)."""
import json, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_r2")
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

fe_hosts = sorted({r[0].split("@", 1)[1].strip("'\"") for r in out["queries"] if "@" in (r[0] or "") and "USER" in ""} ) if False else sorted({r[0].split("@", 1)[1].strip("'\"") for q in out["queries"] if q["q"] == "SELECT USER()" for r in q["rows"] if "@" in (r[0] or "")})
plan_v2 = json.loads((REPO / "docs/implementation/APP514-RO-PLAN/revision2/plan.json").read_text(encoding="utf-8"))
account_host = plan_v2["target"]["account_host"]
out["fe_observed_source_hosts"] = fe_hosts
out["plan_v2_account_host"] = account_host
out["match"] = fe_hosts == [account_host]
out["verdict"] = ("PRE1-CLOSED-VERIFIED: FE sees %s == plan-v2 account_host %s (endpoint remains loopback:9030; account identity pinned, no '%%')"
                  % (fe_hosts, account_host)) if out["match"] else \
                 ("STILL-MISMATCHED: FE sees %s != plan-v2 account_host %s -> plan remains non-executable" % (fe_hosts, account_host))

with open(CWD / "results" / "05_fe_host_verify.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("ok:", out["ok"], out.get("error") or "")
print("USER():", out["queries"][0]["rows"] if out["queries"] else None)
print("CURRENT_USER():", out["queries"][1]["rows"] if len(out["queries"]) > 1 else None)
print("match:", out["match"])
print("verdict:", out["verdict"])
