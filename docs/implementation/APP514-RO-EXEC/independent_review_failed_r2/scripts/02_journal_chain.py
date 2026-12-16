# -*- coding: utf-8 -*-
"""APP514 step2: one-shot journal chain verification (initial 29) + no-replay checks."""
import hashlib, json, re

REPO = r"E:\python\code\MultiAgent"
J = REPO + r"\Temp\app514_ro_author\exec\acl_7b03212bbfb6\one_shot_journal.jsonl"
entries = [json.loads(l) for l in open(J, encoding="utf-8") if l.strip()]
res = {"n_entries": len(entries), "actions": [], "issues": []}
creates = [e for e in entries if e.get("action") == "CREATE_USER"]
grants = [e for e in entries if str(e.get("action", "")).startswith("GRANT") or "GRANT SELECT" in str(e.get("sql", ""))]
for i, e in enumerate(entries, 1):
    res["actions"].append({"i": i, "seq": e.get("seq"), "action": e.get("action"),
                           "outcome": e.get("outcome"), "sql_head": re.sub(r"\s+", " ", str(e.get("sql", "")))[:70]})
create_user_sqls = [str(e.get("sql", "")) for e in entries if "CREATE USER" in str(e.get("sql", ""))]
grant_select_sqls = [str(e.get("sql", "")) for e in entries if "GRANT SELECT" in str(e.get("sql", ""))]
res["create_user_count"] = len(create_user_sqls)
res["grant_select_count"] = len(grant_select_sqls)
res["grant_targets_unique"] = sorted(set(re.findall(r"GRANT SELECT ON ([A-Za-z0-9_.]+) TO", " ".join(grant_select_sqls))))
res["uses_select_priv_spelling"] = any("SELECT_PRIV" in str(e.get("sql", "")) or any("SELECT_PRIV" in str(x) for x in (e.get("grants") or [])) for e in entries)
res["no_replay"] = len(create_user_sqls) == 1 and len(grant_select_sqls) == 10

# stop event
stops = [e for e in entries if str(e.get("outcome", "")).upper() in ("STOPPED", "HALT", "ABORT") or "stop" in str(e.get("note", "")).lower()]
res["stop_entries"] = [{k: str(v)[:80] for k, v in e.items()} for e in stops]

with open(r".\results\02_journal_chain.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("entries:", res["n_entries"], "| create_user:", res["create_user_count"], "| grant_select:", res["grant_select_count"], "| no_replay:", res["no_replay"])
print("grant targets:")
for t in res["grant_targets_unique"]: print("  ", t)
print("SELECT_PRIV spelling used:", res["uses_select_priv_spelling"])
print("actions timeline:")
for a in res["actions"]: print("  ", json.dumps(a, ensure_ascii=False)[:160])
