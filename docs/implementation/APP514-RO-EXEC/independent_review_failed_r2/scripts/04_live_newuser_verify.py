# -*- coding: utf-8 -*-
"""APP514 step4: LIVE verification via the REAL new account (pending profile read inside signed runtime factory; no secret printed).
Readonly only: identity, SHOW GRANTS, query20 x20, provider800, probe-table absence."""
import glob, hashlib, json, os, re, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roexec_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
import commerce_runtime_readonly as R
from services.commerce_metric_expansion import query20

PLAN_V2_SHA = "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33"
cands = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\CommerceAgent\doris514-readonly.pending.acl_7b03212bbfb6.json"))
res = {"pending_found": len(cands), "ok": False}
assert len(cands) == 1, "pending profile not uniquely found"
PENDING = cands[0]  # used in-memory only; never printed/copied/hashed

res["public_status"] = R.public_status(PENDING, expected_plan_sha256=PLAN_V2_SHA)
res["public_status_ready"] = res["public_status"].get("ready") is True

fac = R.make_connection_factory(PENDING, expected_plan_sha256=PLAN_V2_SHA)
conn = fac()
cur = conn.cursor()
iden = {}
for q in ("SELECT CURRENT_USER()", "SELECT USER()"):
    cur.execute(q)
    iden[q] = [str(r[0]) for r in cur.fetchall()]
res["identity"] = iden
res["identity_ok"] = all(v[0].replace(chr(39), "") == "commerce_dev514_ro@172.20.0.1" for v in iden.values())

cur.execute("SHOW GRANTS FOR 'commerce_dev514_ro'@'172.20.0.1'")
cols = [d[0] for d in cur.description] if cur.description else []
rows = cur.fetchall()
gr = [dict(zip(cols, [str(c) for c in r])) for r in rows]
res["show_grants_col_names"] = cols
res["show_grants_row_count"] = len(gr)
g = gr[0] if gr else {}
res["global_privs"] = g.get("GlobalPrivs")
res["catalog_privs"] = g.get("CatalogPrivs")
res["db_privs"] = g.get("DatabasePrivs")
res["resource_privs"] = g.get("ResourcePrivs")
tp = g.get("TablePrivs", "")
got = sorted(set(re.findall(r"internal\.([A-Za-z0-9_]+)\.([A-Za-z0-9_]+): Select_priv", tp)) for _ in [0])[0]
res["table_privs_parsed"] = sorted("%s.%s" % x for x in got)
res["builtin_db_exact"] = (res["db_privs"].replace(" ", "") == "internal.information_schema:Select_priv;internal.mysql:Select_priv")
res["global_ok"] = res["global_privs"] in ("normal: Usage_priv", "None", "")
res["catalog_ok"] = res["catalog_privs"] in ("None", "")
res["resource_ok"] = res["resource_privs"] in ("None", "")

EXPECT10 = sorted([
    ("commerce_dw_cand_g514423729791", "dwd_fact_order"), ("commerce_dw_cand_g514423729791", "dwd_fact_order_item"),
    ("commerce_dw_cand_g514423729791", "dwd_fact_payment"), ("commerce_dw_cand_g514423729791", "dwd_fact_review"),
    ("commerce_dw_cand_g514423729791", "dim_customer"), ("commerce_dw_cand_g514423729791", "bridge_order_category"),
    ("commerce_dw_cand_g514423729791", "m4_v_order_scope"), ("commerce_dw_cand_g514423729791_m19v1", "dwd_rt_rc2_0b5eedc0ffee"),
    ("commerce_dw_cand_g514423729791", "m4_v_review_evidence"), ("commerce_dw", "m4_v_review_evidence_v2")])
res["table_privs_exact_10"] = sorted("%s.%s" % x for x in got) == sorted("%s.%s" % x for x in EXPECT10)
conn.close()
res["grants_block_ok"] = res["identity_ok"] and res["builtin_db_exact"] and res["global_ok"] and res["catalog_ok"] and res["resource_ok"] and res["table_privs_exact_10"]

# ---- query20 x20 via NEW account (fresh SQL this round) ----
W = ("2018-06-01", "2018-07-01")
probe = json.loads((REPO / r"Temp\app514_ro_author\exec\acl_7b03212bbfb6\verification_r2\verification_summary.json").read_text(encoding="utf-8")) if (REPO / r"Temp\app514_ro_author\exec\acl_7b03212bbfb6\verification_r2\verification_summary.json").is_file() else {}
signed_probe = json.loads((REPO / r"Temp\mc_author\MC-07C\real_query20_probe.json").read_text(encoding="utf-8"))
probe_pos = {p["code"]: p for p in signed_probe["positives"]}
frozen_mc07c = json.loads((Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07c_registry20_independent_review_v1") / "results" / "05_positive_results.json").read_text(encoding="utf-8"))
frozen = {x["case"]: x for x in frozen_mc07c["results"]}

metrics = []
for i in range(1, 21):
    code = "M%02d" % i
    params = {}
    if code == "M19":
        params = {"measure": "theme_share", "source": "rules_v2"}
    env = query20.query_metric(code, W[0], W[1], None, params or None, fac)
    row = {"code": code, "grain": env["grain"], "row_count": env["row_count"],
           "sql_sha256": (env["raw_backend_result"].get("provenance") or {}).get("sql_sha256")}
    pp = probe_pos.get(code)
    if pp and pp.get("grain") == env["grain"] and pp.get("row") and env["rows"]:
        cmp_keys = [k for k in pp["row"].keys() if k in env["rows"][0]]
        row["row0_eq_signed_probe"] = all(env["rows"][0].get(k) == pp["row"][k] for k in cmp_keys)
        row["sql_eq_signed_probe"] = row["sql_sha256"] == pp.get("sql_sha256")
    fz = frozen.get("default_" + code)
    if fz and fz.get("grain") == env["grain"] and fz.get("row0") is not None and env["rows"]:
        row["row0_eq_frozen_mc07c"] = (env["rows"][0] == fz["row0"])
    if code == "M11":
        row["m11_denoms"] = sorted({str(r.get("denominator")) for r in env["rows"]})[:2]
    if code == "M18":
        row["m18_types"] = [r.get("payment_type") for r in env["rows"]]
    if code == "M19":
        shares = [float(r["ratio"]) for r in env["rows"] if isinstance(r.get("ratio"), (int, float))]
        row["m19_sum"] = sum(shares) if shares else None
        cov = query20.query_metric("M19", W[0], W[1], None, {"measure": "coverage", "source": "rules_v2"}, fac)
        row["m19c_coverage"] = (cov["summary"] or {}).get("backend_coverage")
    metrics.append(row)
res["numeric20"] = metrics
res["numeric20_ok"] = len(metrics) == 20 and all(m.get("row_count") is not None for m in metrics)
res["numeric20_rows_match_signed"] = all(m.get("row0_eq_signed_probe", False) or (m["code"] in ("M10", "M11", "M18", "M19")) for m in metrics)
res["m19_sum_value"] = next((m.get("m19_sum") for m in metrics if m["code"] == "M19"), None)
res["m19c"] = next((m.get("m19c_coverage") for m in metrics if m["code"] == "M19"), None)

# ---- provider 800 via NEW account ----
import re as _re
import review_evidence_514 as REV

def executor(sql, *, row_cap, timeout_s):
    c = fac(); cur = c.cursor()
    try:
        cur.execute(sql)
        cols_ = [d[0] for d in cur.description]; rows_ = cur.fetchall()
    finally:
        c.close()
    view = REV.LEGACY_V2_VIEW if _re.search(r"\\b" + REV.LEGACY_V2_VIEW + r"\\b", sql) else REV.CAND_VIEW
    views = [f"{v}.{view}" for v in sorted(set(_re.findall(r"FROM\\s+([A-Za-z0-9_]+)\\.", sql)))]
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
                      "readonly": out800.get("readonly")}

# ---- probe table absence (SELECT should fail: table not exists) ----
probe_absent = None
try:
    c2 = fac(); cu2 = c2.cursor()
    cu2.execute("SELECT COUNT(*) FROM commerce_dw_cand_g514423729791.__app514_acl_probe_acl_7b03212bbfb6")
    probe_absent = "EXISTS(unexpected)"
    c2.close()
except Exception as e:  # noqa: BLE001
    msg = str(e)
    probe_absent = "ABSENT_OK" if ("not exist" in msg.lower() or "UnknownTable" in msg or "does not exist" in msg.lower()) else "OTHER:" + msg[:80]
res["probe_table_absent"] = probe_absent

conn.close()
res["ok"] = (res["public_status_ready"] and res["grants_block_ok"] and res["numeric20_ok"] and res["probe_table_absent"] == "ABSENT_OK"
             and res["provider800"]["aggregate_matches_author"] and res["provider800"]["n_rows"] == 800)
with open(CWD / "results" / "04_live_newuser_verify.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2, default=str)
print("pending_found:", res["pending_found"], "| public_ready:", res["public_status_ready"])
print("identity_ok:", res["identity_ok"], "| grants_block_ok:", res["grants_block_ok"])
print("builtin_db_exact:", res["builtin_db_exact"], "| table_privs_exact_10:", res["table_privs_exact_10"])
print("global/catalog/resource ok:", res["global_ok"], res["catalog_ok"], res["resource_ok"])
print("numeric20 rows match signed probe:", res["numeric20_rows_match_signed"])
print("m19_sum:", res["m19_sum_value"], "| m19c:", json.dumps(res["m19c"], default=str)[:200])
print("probe_table:", probe_absent)
print("OVERALL:", res["ok"])
