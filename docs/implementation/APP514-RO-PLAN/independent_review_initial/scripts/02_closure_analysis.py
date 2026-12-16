# -*- coding: utf-8 -*-
"""APP514 step2: object-closure analysis — granted 10 objects vs real SQL references of all signed consumers."""
import json, re

REPO = r"E:\python\code\MultiAgent"
CAND = "commerce_dw_cand_g514423729791"
M19 = CAND + "_m19v1"
LEGACY = "commerce_dw"
GRANTED = {(CAND, "dwd_fact_order"), (CAND, "dwd_fact_order_item"), (CAND, "dwd_fact_payment"),
           (CAND, "dwd_fact_review"), (CAND, "dwd_fact_review"), (CAND, "dim_customer"),
           (CAND, "bridge_order_category"), (CAND, "m4_v_order_scope"), (M19, "dwd_rt_rc2_0b5eedc0ffee"),
           (CAND, "m4_v_review_evidence"), (LEGACY, "m4_v_review_evidence_v2")}
GRANTED = {(db, o) for db, o in GRANTED}

SQL_SOURCES = {
    "core8_cand_adapter": REPO + r"\services\commerce_metric_expansion\core8_cand_adapter.py",
    "engine_v4": REPO + r"\services\commerce_metric_expansion\engine.py",
    "m19_query": REPO + r"\services\commerce_metric_expansion\m19_query.py",
    "m4_m13_global.sql": REPO + r"\services\sql\cand\m4_m13_global.sql",
    "m4_m15_global.sql": REPO + r"\services\sql\cand\m4_m15_global.sql",
    "m4_stats_global_all.sql": REPO + r"\services\sql\cand\m4_stats_global_all.sql",
    "d07_category_monthly.sql": REPO + r"\services\sql\d07_category_monthly.sql",
    "m10_mom_pct_comparable.sql": REPO + r"\warehouse\sql\reference_mysql\v1\m10_sales_mom_pct_comparable.sql",
}

def refs_from_sql_text(text):
    """Extract table refs: qualified db.obj and bare FROM/JOIN obj."""
    refs = set()
    for db, obj in re.findall(r"[`]?([A-Za-z_][A-Za-z0-9_]*)`?\.[`]?([A-Za-z_][A-Za-z0-9_]*)`?", text):
        refs.add((db, obj))
    for kw in ("FROM", "JOIN"):
        for m in re.finditer(kw + r"\s+[`]?([A-Za-z_][A-Za-z0-9_]*)`?(?:\s+[`]?([A-Za-z_][A-Za-z0-9_]*)`?\.)?", text, re.I):
            refs.add(("", m.group(1)))
    return refs

PER_SOURCE = {}
all_refs = set()
for name, path in SQL_SOURCES.items():
    txt = open(path, encoding="utf-8").read()
    if name in ("core8_cand_adapter", "engine_v4", "m19_query"):
        # extract string literals containing SQL keywords only
        chunks = re.findall(r'["\']([^"\']*(?:FROM|JOIN|SELECT)[^"\']*)["\']', txt, re.I)
        txt2 = "\n".join(c for c in chunks if re.search(r"\bFROM\b|\bJOIN\b", c, re.I))
        refs = refs_from_sql_text(txt2)
    else:
        refs = refs_from_sql_text(txt)
    PER_SOURCE[name] = sorted(".".join(x) if x[0] else x[1] for x in refs)
    all_refs |= refs

# 800 provider: find consumers of m4_v_review_evidence*
import os
prov_hits = {}
for root, dirs, files in os.walk(REPO + r"\services"):
    for fn in files:
        if fn.endswith((".py", ".sql")):
            p = os.path.join(root, fn)
            try:
                t = open(p, encoding="utf-8").read()
            except OSError:
                continue
            if "m4_v_review_evidence" in t:
                prov_hits[os.path.relpath(p, REPO)] = t.count("m4_v_review_evidence")
res_prov = {"consumers": prov_hits}

# resolve bare names against known dbs
resolved, unresolved = set(), set()
for db, obj in all_refs:
    if db in (CAND, M19, LEGACY):
        resolved.add((db, obj))
    elif db == "":
        hits = [g for g in GRANTED if g[1] == obj]
        if len(hits) == 1:
            resolved.add(hits[0])
        else:
            unresolved.add(obj)
    else:
        unresolved.add(db + "." + obj)

granted_names = {o for _, o in GRANTED}
extra_granted = sorted(".".join(g) for g in GRANTED if g not in resolved and g[1] not in unresolved)
missing = sorted(".".join(r) for r in resolved if r not in GRANTED)

res = {"per_source_refs": PER_SOURCE, "prov_hits": res_prov,
       "resolved_refs": sorted(".".join(x) for x in resolved),
       "unresolved_bare_names": sorted(unresolved),
       "granted_but_not_seen_in_sql": extra_granted,
       "seen_in_sql_but_not_granted": missing,
       "closure_ok": not missing}
with open(r".\results\02_closure_analysis.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("resolved refs:")
for r in sorted(".".join(x) for x in resolved): print("  ", r)
print("unresolved bare:", sorted(unresolved))
print("GRANTED but not seen in consumer SQL:", extra_granted or "none")
print("SEEN in SQL but NOT granted:", missing or "none")
print("closure_ok:", not missing)
