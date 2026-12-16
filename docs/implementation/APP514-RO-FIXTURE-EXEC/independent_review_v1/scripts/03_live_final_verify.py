# -*- coding: utf-8 -*-
"""APP514-FIXTURE step3: independent readonly verification — current state + final profile + M01 via REAL final factory."""
import glob, hashlib, json, os, re, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_fixture_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
import commerce_runtime_readonly as R
from services.commerce_metric_expansion import query20, engine

PLAN_V2 = "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33"
res = {}

# 1) current profile files on disk (names only)
prof_files = [os.path.basename(p) for p in glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\CommerceAgent\doris514-readonly*"))]
res["profile_files_present"] = sorted(prof_files)
res["final_present"] = "doris514-readonly.json" in prof_files
res["pending_gone"] = not any("pending" in p for p in prof_files)

# 2) public_status on FINAL (default path) with mandatory expected
res["public_status_final"] = R.public_status(None, expected_plan_sha256=PLAN_V2)
res["status_ready"] = res["public_status_final"].get("ready") is True
res["status_account_host"] = res["public_status_final"].get("account_host")
res["status_network_host"] = res["public_status_final"].get("network_host")

# 3) refusals still hold (unchanged runtime bytes): missing expected
st_no = R.public_status(None)
res["public_status_no_expected_not_ready"] = st_no.get("ready") is False

# 4) REAL final factory: identity + SHOW GRANTS + M01 via NEW account
fac = R.make_connection_factory(None, expected_plan_sha256=PLAN_V2)
conn = fac(); cur = conn.cursor()
iden = {}
for q in ("SELECT CURRENT_USER()", "SELECT USER()"):
    cur.execute(q); iden[q] = [str(r[0]) for r in cur.fetchall()]
res["identity"] = iden
res["identity_ok"] = all(v[0].replace("'", "") == "commerce_dev514_ro@172.20.0.1" for v in iden.values())
cur.execute("SHOW GRANTS FOR 'commerce_dev514_ro'@'172.20.0.1'")
cols = [d[0] for d in cur.description]
row = dict(zip(cols, [str(c) for c in cur.fetchall()[0]]))
conn.close()
res["grants_public"] = {k: row.get(k) for k in ("UserIdentity", "GlobalPrivs", "CatalogPrivs", "DatabasePrivs", "ResourcePrivs", "WorkloadGroupPrivs", "ColPrivs")}
tp = row.get("TablePrivs", "")
got = sorted(set(re.findall(r"internal\.([A-Za-z0-9_]+)\.([A-Za-z0-9_]+): Select_priv", tp)))
res["table_privs_n"] = len(got)
res["table_privs"] = sorted("%s.%s" % x for x in got)
EXPECT10 = sorted([
    ("commerce_dw_cand_g514423729791", "dwd_fact_order"), ("commerce_dw_cand_g514423729791", "dwd_fact_order_item"),
    ("commerce_dw_cand_g514423729791", "dwd_fact_payment"), ("commerce_dw_cand_g514423729791", "dwd_fact_review"),
    ("commerce_dw_cand_g514423729791", "dim_customer"), ("commerce_dw_cand_g514423729791", "bridge_order_category"),
    ("commerce_dw_cand_g514423729791", "m4_v_order_scope"), ("commerce_dw_cand_g514423729791_m19v1", "dwd_rt_rc2_0b5eedc0ffee"),
    ("commerce_dw_cand_g514423729791", "m4_v_review_evidence"), ("commerce_dw", "m4_v_review_evidence_v2")])
res["table_privs_exact_10"] = res["table_privs"] == sorted("%s.%s" % x for x in EXPECT10)
res["db_privs_builtin_exact"] = row.get("DatabasePrivs", "").replace(" ", "") == "internal.information_schema:Select_priv;internal.mysql:Select_priv"
res["no_global_admin_load"] = row.get("GlobalPrivs") in ("None", "", "normal: Usage_priv") and "Load_priv" not in row.get("GlobalPrivs", "") and "Node_priv" not in row.get("GlobalPrivs", "") and "Grant_priv" not in row.get("GlobalPrivs", "")
res["colprivs_roles_empty"] = row.get("ColPrivs") in ("None", "") and row.get("Roles") in ("None", "", "[]")

# 5) M01 June 2018 via final factory (approved check)
env = query20.query_metric("M01", "2018-06-01", "2018-07-01", None, None, fac)
r0 = env["rows"][0] if env["rows"] else {}
res["m01"] = {"row_count": env["row_count"], "revenue": r0.get("revenue"), "orders": r0.get("orders"),
              "value": r0.get("value"), "value_eq_856077_86": r0.get("value") == 856077.86,
              "sql_sha256": (env["raw_backend_result"].get("provenance") or {}).get("sql_sha256")}

# 6) temp fixture db absent now (readonly via root-signed metadata factory)
conn2 = engine.default_connection_factory(); cur2 = conn2.cursor()
cur2.execute("SHOW DATABASES")
dbs = [str(r[0]) for r in cur2.fetchall()]
conn2.close()
res["databases_now"] = dbs
res["temp_db_absent_now"] = "commerce_acl_probe_acl_7b03212bbfb6" not in dbs

res["grants_block_ok"] = (res["identity_ok"] and res["table_privs_exact_10"] and res["db_privs_builtin_exact"]
                          and res["no_global_admin_load"] and res["colprivs_roles_empty"])
res["ok"] = (res["final_present"] and res["pending_gone"] and res["status_ready"] and res["grants_block_ok"]
             and res["m01"]["value_eq_856077_86"] and res["temp_db_absent_now"])
with open(CWD / "results" / "03_live_final_verify.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2, default=str)
print("profile files:", res["profile_files_present"], "| final:", res["final_present"], "| pending gone:", res["pending_gone"])
print("public_status final ready:", res["status_ready"], "| account_host:", res["status_account_host"], "| network:", res["status_network_host"])
print("no-expected not ready:", res["public_status_no_expected_not_ready"])
print("identity ok:", res["identity_ok"])
print("grants block ok:", res["grants_block_ok"], "| table privs:", res["table_privs_n"], "| exact10:", res["table_privs_exact_10"], "| builtin:", res["db_privs_builtin_exact"])
print("M01:", json.dumps(res["m01"], ensure_ascii=False)[:200])
print("temp db absent:", res["temp_db_absent_now"])
print("OVERALL:", res["ok"])
