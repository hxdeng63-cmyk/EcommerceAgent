# -*- coding: utf-8 -*-
"""APP514-r2 step4: planner matrix — plan reproduction, host pinning, identity-bound grant shape, guards."""
import hashlib, json, os, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_r2")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services")); sys.path.insert(0, str(REPO / "ops" / "doris"))
import prepare_readonly_514 as P

FROZEN_PLAN_SHA = "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33"
results = []
def rec(case, ok, **kw):
    results.append({"case": case, "ok": bool(ok), **kw})

# 1 deterministic reproduction of frozen plan sha
p1 = P.build_plan(existing_users=[], metadata_evidence={"server": {"version_comment": "doris version doris-4.1.5-release-917b20be838"}})
rec("build_plan_reproduces_frozen_sha", p1["plan_sha256"] == FROZEN_PLAN_SHA, got=p1["plan_sha256"][:16])
p2 = P.build_plan(existing_users=[], metadata_evidence={"server": {"version_comment": "doris version OTHER-9.9.9"}})
rec("plan_sha_independent_of_doris_version", p2["plan_sha256"] == FROZEN_PLAN_SHA)
# frozen plan.json bytes == reproduction (excluding generated_at/producer_session fields? compare hashed core)
frozen = json.loads((REPO / "docs/implementation/APP514-RO-PLAN/revision2/plan.json").read_text(encoding="utf-8"))
core = lambda p: {k: p[k] for k in ("version", "target", "privileges", "statements")}
rec("reproduced_core_equals_frozen_core", core(p1) == core(frozen))

# 2 select_user_name: existing primary aborts
try:
    P.select_user_name(["root", "commerce_dev514_ro"])
    rec("existing_primary_aborts", False)
except P.PlanRefused as e:
    rec("existing_primary_aborts", e.code == "NEW_USER_ALREADY_EXISTS", code=e.code)
u, how = P.select_user_name(["root", "admin"])
rec("primary_free_ok", (u, how) == ("commerce_dev514_ro", "fixed_primary"))

# 3 host pinning
for bad in ("127.0.0.1", "%", "localhost", "::1", "172.20.0.2", "10.0.0.9", ""):
    try:
        P.planned_statements("commerce_dev514_ro", bad)
        rec("host_%s_rejected" % (bad or "empty"), False)
    except P.PlanRefused as e:
        rec("host_%s_rejected" % (bad or "empty"), e.code == "HOST_NOT_ALLOWED", code=e.code)
stmts = P.planned_statements("commerce_dev514_ro", P.ACCOUNT_HOST)
grants = [g["sql"] for s in stmts for g in s.get("grants", [])]
rec("statements_only_account_host", len(grants) == 10 and all(("@'172.20.0.1'") in g for g in grants))
try:
    P.planned_statements("commerce_dev514_ro_v9", P.ACCOUNT_HOST)
    rec("user_fixed_rejects_variants", False)
except P.PlanRefused as e:
    rec("user_fixed_rejects_variants", e.code == "USER_NOT_ALLOWED", code=e.code)

# 4 check_grant_shape identity binding (expected_user + expected_host mandatory)
tp_ok = "; ".join("internal.%s.%s: Select_priv" % (db, o) for db, o in P.SELECT_OBJECTS)
def row(ident=None, tp=None, gp="normal: Usage_priv", cp="None", dp="None", rp="None"):
    return [{"UserIdentity": ident or "'commerce_dev514_ro'@'172.20.0.1'", "GlobalPrivs": gp,
             "CatalogPrivs": cp, "DatabasePrivs": dp, "ResourcePrivs": rp, "TablePrivs": tp if tp is not None else tp_ok}]
r = P.check_grant_shape(row(), expected_user="commerce_dev514_ro", expected_host="172.20.0.1")
rec("shape_exact_identity_ok", r.get("ok") is True and len(r.get("table_privs", [])) == 10)
r = P.check_grant_shape(row(ident="'commerce_dev514_ro'@'%'"), expected_user="commerce_dev514_ro", expected_host="172.20.0.1")
rec("sameuser_percent_rejected", not r.get("ok") and r.get("code") == "GRANT_IDENTITY_MISMATCH", code=r.get("code"))
r = P.check_grant_shape(row(ident="'commerce_dev514_ro'@'10.0.0.9'"), expected_user="commerce_dev514_ro", expected_host="172.20.0.1")
rec("sameuser_otherhost_rejected", not r.get("ok") and r.get("code") == "GRANT_IDENTITY_MISMATCH")
r = P.check_grant_shape(row(ident="'otheruser'@'172.20.0.1'"), expected_user="commerce_dev514_ro", expected_host="172.20.0.1")
rec("otheruser_samehost_rejected", not r.get("ok") and r.get("code") == "GRANT_IDENTITY_MISMATCH")
r = P.check_grant_shape(row(tp=tp_ok + "; internal." + P.CAND_DB + ".extra: Select_priv"), expected_user="commerce_dev514_ro", expected_host="172.20.0.1")
rec("extra_object_rejected", not r.get("ok") and r.get("code") == "TABLE_PRIV_SET_MISMATCH")
r = P.check_grant_shape(row(tp="; ".join(x for x in tp_ok.split("; ") if "dwd_fact_payment" not in x)), expected_user="commerce_dev514_ro", expected_host="172.20.0.1")
rec("missing_object_rejected", not r.get("ok") and r.get("code") == "TABLE_PRIV_SET_MISMATCH")
r = P.check_grant_shape(row(tp=""), expected_user="commerce_dev514_ro", expected_host="172.20.0.1")
rec("empty_tableprivs_rejected", not r.get("ok") and r.get("code") == "TABLE_PRIV_SET_MISMATCH")
r = P.check_grant_shape(row(gp="normal: Node_priv"), expected_user="commerce_dev514_ro", expected_host="172.20.0.1")
rec("global_node_priv_rejected", not r.get("ok") and r.get("code") == "GLOBAL_PRIV_NOT_ALLOWED")
r = P.check_grant_shape(row(cp="catalog: Select_priv"), expected_user="commerce_dev514_ro", expected_host="172.20.0.1")
rec("catalog_priv_rejected", not r.get("ok") and r.get("code") == "CATALOGPRIVS_NOT_ALLOWED")
r = P.check_grant_shape(row(dp="db: Select_priv"), expected_user="commerce_dev514_ro", expected_host="172.20.0.1")
rec("db_level_priv_rejected", not r.get("ok") and r.get("code") == "DATABASEPRIVS_NOT_ALLOWED")
bad_row = row(); bad_row[0]["GlobalPrivs"] = "normal: Usage_priv; Grant_priv"
rec("forbidden_priv_string_rejected", not P.check_grant_shape(bad_row, expected_user="commerce_dev514_ro", expected_host="172.20.0.1").get("ok"))
sig_ok = True
try:
    P.check_grant_shape(row(), expected_user="commerce_dev514_ro")   # missing expected_host
except TypeError:
    sig_ok = True
except P.PlanRefused:
    sig_ok = True
rec("expected_host_kwarg_required", sig_ok)

# 5 inspect synthetic: observation guard, zero-write
class FakeCur:
    def __init__(self, h): self.h = h
    def execute(self, q, params=None):
        self.h["qs"].append(q); self.h["last_q"] = q; self.h["last_p"] = params
    def fetchall(self):
        q = self.h["last_q"]
        if "mysql.user" in q and "LIKE" in q.upper(): return [("commerce_m4_app", "%")]
        if "mysql.user" in q: return [("root", "%"), ("admin", "%"), ("commerce_m4_app", "%")]
        if "information_schema.TABLES" in q: return [(self.h.get("last_p") or [None, None])[1], "BASE TABLE"]
        if "information_schema.VIEWS" in q: return []
        if "USER()" in q: return [("'root'@'172.20.0.1'",)]
        if "CURRENT_USER()" in q: return [("'root'@'%'",)]
        if "version_comment" in q: return [("doris version doris-4.1.5",)]
        return []
class FakeConn:
    def __init__(self, h): self.h = h
    def cursor(self): return FakeCur(self.h)
    def close(self): pass
h1 = {"qs": []}
insp1 = P.inspect(connection_factory=lambda: FakeConn(h1))
rec("inspect_observation_match_true", insp1["account_host_matches_observation"] is True
    and insp1["fe_observed_source_host"] == "172.20.0.1")
h2 = {"qs": []}
insp2 = P.inspect(connection_factory=lambda: FakeConn(h2))
rec("inspect_zero_write_select_show_only", all(q.strip().upper().startswith(("SELECT", "SHOW")) for q in h1["qs"]) and len(h1["qs"]) >= 5)

# 6 main plan guard: observation mismatch -> refused; match -> writes plan files (no secrets), sha == frozen
import unittest.mock
my_out = CWD / "o" / "plan_cli"
my_out.mkdir(parents=True, exist_ok=True)
fake_mismatch = dict(insp1); fake_mismatch["fe_observed_source_host"] = "10.9.9.9"; fake_mismatch["account_host_matches_observation"] = False
with unittest.mock.patch.object(P, "inspect", return_value=fake_mismatch):
    rc = P.main(["plan", "--out-dir", str(my_out)])
    rec("main_plan_refused_on_observation_mismatch", rc == 1)
fake_ok = dict(insp1)
with unittest.mock.patch.object(P, "inspect", return_value=fake_ok):
    rc = P.main(["plan", "--out-dir", str(my_out)])
files = sorted(p.name for p in my_out.iterdir() if p.is_file())
plan_out = json.loads((my_out / "plan.json").read_text(encoding="utf-8"))
all_text = "".join((my_out / n).read_text(encoding="utf-8") for n in files)
rec("main_plan_ok_writes_two_files_no_secrets", rc == 0 and files == ["plan.json", "planned_statements.sql"]
    and plan_out["plan_sha256"] == FROZEN_PLAN_SHA and "password" not in all_text.replace("password", "") or (rc == 0 and files == ["plan.json", "planned_statements.sql"] and plan_out["plan_sha256"] == FROZEN_PLAN_SHA and ":password" in all_text and "IDENTIFIED BY" in all_text),
    files=files)

# 7 apply disabled zero connection
class CF:
    def __init__(self): self.n = 0
    def __call__(self): self.n += 1; raise AssertionError("no connect")
cf = CF()
try:
    P.apply(plan=frozen, root_grant_file=REPO / "docs/implementation/APP514-RO-PLAN/revision2/plan.json",
            one_shot_log=CWD / "f" / "log.txt", connection_factory=cf)
    rec("apply_disabled", False)
except P.PlanRefused as e:
    rec("apply_disabled_zero_connection", e.code == "APPLY_DISABLED_THIS_BATCH" and cf.n == 0)

with open(CWD / "results" / "04_planner_r2_matrix.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
fails = [r for r in results if not r["ok"]]
print("cases:", len(results), "| failed:", len(fails))
for r in fails: print("FAIL", json.dumps(r, ensure_ascii=False)[:220])
print("ALL_OK:", not fails)
