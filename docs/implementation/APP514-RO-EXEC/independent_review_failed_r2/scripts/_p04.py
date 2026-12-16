p = r".\scripts\04_live_newuser_verify.py"
s = open(p, encoding="utf-8").read()
old = '''from services.review_evidence_514 import load_verified_corpus_514  # noqa
prov = load_verified_corpus_514(connection_factory=fac)
res["provider800"] = {"n_rows": len(prov.get("rows", [])) if isinstance(prov, dict) else None,
                      "keys": sorted(prov.keys())[:10] if isinstance(prov, dict) else str(type(prov))}'''
new = '''import re as _re
import review_evidence_514 as REV

def executor(sql, *, row_cap, timeout_s):
    c = fac(); cur = c.cursor()
    try:
        cur.execute(sql)
        cols_ = [d[0] for d in cur.description]; rows_ = cur.fetchall()
    finally:
        c.close()
    view = REV.LEGACY_V2_VIEW if _re.search(r"\\\\b" + REV.LEGACY_V2_VIEW + r"\\\\b", sql) else REV.CAND_VIEW
    views = [f"{v}.{view}" for v in sorted(set(_re.findall(r"FROM\\\\s+([A-Za-z0-9_]+)\\\\.", sql)))]
    return {"sql": sql, "columns": cols_, "rows": rows_, "guard": {"referenced_views": views}}

out800 = REV.load_verified_corpus_514(cand=executor, corpus=executor, repo=REPO)
rows_joined = out800["rows"]
keys = sorted(rows_joined)
cols_all = sorted({k for r in rows_joined.values() for k in r} & (set(REV.CAND_COLS) | set(REV.LEGACY_COLS)))
agg = hashlib.sha256(json.dumps({"n": len(rows_joined), "keys_sha256": hashlib.sha256(chr(10).join(keys).encode()).hexdigest(), "columns": cols_all,
                                 "index_version": out800["index_reference"]["index_version"],
                                 "corpus_version": out800["provenance"]["corpus"]["corpus_version"]}, sort_keys=True).encode()).hexdigest()
res["provider800"] = {"n_rows": len(rows_joined), "columns": len(cols_all),
                      "index_version": out800["index_reference"]["index_version"],
                      "corpus_version": out800["provenance"]["corpus"]["corpus_version"],
                      "aggregate_sha256": agg,
                      "aggregate_matches_author": agg == "eb975c0fd615abc0d5eecd3816efcb33457b3854909e8231b7660d49766ce5bc",
                      "readonly": out800.get("readonly")}'''
assert old in s
s = s.replace(old, new)
s = s.replace('res["ok"] = (res["public_status_ready"] and res["grants_block_ok"] and res["numeric20_ok"] and res["probe_table_absent"] == "ABSENT_OK")',
'res["ok"] = (res["public_status_ready"] and res["grants_block_ok"] and res["numeric20_ok"] and res["probe_table_absent"] == "ABSENT_OK"\n             and res["provider800"]["aggregate_matches_author"] and res["provider800"]["n_rows"] == 800)')
open(p, "w", encoding="utf-8").write(s)
print("provider wired")
