import json, re
me=json.load(open(r"E:\python\code\MultiAgent\docs\implementation\APP514-RO-PLAN\metadata_evidence.json",encoding="utf-8"))
v=me.get("views") or {}
print("views keys:", sorted(v.keys()) if isinstance(v,dict) else type(v).__name__)
for k in v:
    if isinstance(v[k], dict):
        print(k, "=>", json.dumps(v[k], ensure_ascii=False)[:420])
print()
cols=me.get("objects") or {}
for k in cols:
    if "review_evidence" in k:
        print(k, "columns:", [c["column"] for c in cols[k]][:24])
print()
rep=json.load(open(r"E:\python\code\MultiAgent\docs\implementation\APP514-RO-PLAN\execution_report.json",encoding="utf-8"))
for d in rep.get("self_identified_non_blocking_disclosures", []):
    print("DISCLOSURE:", d[:260])
print()
# provider SQL: direct base-table access outside views?
for f in (r"services\m4_doris_client_cand.py", r"services\m4_corpus_client.py", r"services\review_evidence_514.py", r"services\review_index.py", r"services\review_retrieval.py", r"services\logistics_review_analysis.py", r"services\sql\cand\m4_review_evidence.sql", r"services\sql\cand\m4_review_evidence_v2.sql", r"services\sql\cand\m4_review_evidence_by_order.sql"):
    p = r"E:\python\code\MultiAgent" + "\\" + f
    try:
        t=open(p,encoding="utf-8",errors="ignore").read()
    except OSError:
        print("missing:", f); continue
    refs=set()
    for m in re.finditer(r"(?:FROM|JOIN)\s+`?([A-Za-z_][A-Za-z0-9_.]*)`?", t, re.I):
        refs.add(m.group(1))
    direct = sorted(x for x in refs if x.startswith(("commerce_dw", "commerce_dw_cand")) and "m4_v_review" not in x)
    print("%-46s FROM/JOIN refs: %s" % (f, sorted(refs)[:12]))
    if direct: print("    DIRECT non-view refs:", direct)
