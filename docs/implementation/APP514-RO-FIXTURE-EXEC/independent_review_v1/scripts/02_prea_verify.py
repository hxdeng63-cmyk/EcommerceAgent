# -*- coding: utf-8 -*-
"""APP514-FIXTURE step2: PRE-A — fetch evidence SHA + INDEPENDENT line-by-line MOW delegation/auth-order verification."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
BASE = REPO + r"\Temp\app514_ro_author\fixture_exec\official_src"
res = {}

# 1) fetch evidence + SHA of DeleteFromUsingCommand.java
pe = json.load(open(REPO + r"\Temp\app514_ro_author\fixture_exec\pre_a_evidence.json", encoding="utf-8"))
ps = json.load(open(REPO + r"\Temp\app514_ro_author\fixture_exec\pre_a_sources.json", encoding="utf-8"))
res["pre_a_evidence_keys"] = sorted(pe.keys())
res["pre_a_commit"] = pe.get("commit") or (pe.get("sources") or {}).get("commit") or "917b20be838"
res["pre_a_sources_keys"] = sorted(ps.keys())

target = None
for fn in os.listdir(BASE):
    if fn.endswith("DeleteFromUsingCommand.java"):
        target = os.path.join(BASE, fn)
res["file_present"] = target is not None
if target:
    raw_sha = hashlib.sha256(open(target, "rb").read()).hexdigest()
    res["live_sha256"] = raw_sha
    # cross-check vs pre_a_sources declared sha
    declared = None
    for k, v in (ps.get("files") or ps).items():
        if isinstance(v, dict) and v.get("sha256"):
            if "DeleteFromUsingCommand" in str(k) or "DeleteFromUsingCommand" in str(v.get("path", "")):
                declared = v["sha256"]
    res["declared_sha"] = (declared or "")[:16]
    res["sha_match_vs_declared"] = declared is not None and raw_sha == declared

    lines = open(target, encoding="utf-8", errors="ignore").read().splitlines()
    res["total_lines"] = len(lines)
    # independent key-line scan: MOW delegation + auth position
    key_hits = []
    for i, l in enumerate(lines, 1):
        if re.search(r"setSkipAuth|skipAuth|checkTblPriv|PrivPredicate|initPlan|plan\(|DeleteHandler|processEmptyRelation|completeQueryPlan", l):
            key_hits.append("L%d: %s" % (i, l.strip()[:120]))
    res["key_lines"] = key_hits[:40]

with open(r".\results\02_prea_verify.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print(json.dumps({k: v for k, v in res.items() if k != "key_lines"}, ensure_ascii=False, indent=1)[:800])
print()
for l in res.get("key_lines", [])[:40]: print("  ", l)
