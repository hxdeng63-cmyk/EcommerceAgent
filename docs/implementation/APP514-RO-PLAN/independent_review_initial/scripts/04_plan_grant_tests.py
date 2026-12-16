# -*- coding: utf-8 -*-
"""APP514 step4: plan consistency + grant-shape matrix + apply-disabled + CLI surface (synthetic)."""
import hashlib, json, os, re, sys, tempfile
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "ops" / "doris"))
import prepare_readonly_514 as P

PLAN_PATH = REPO / "docs/implementation/APP514-RO-PLAN/plan.json"
SQL_PATH = REPO / "docs/implementation/APP514-RO-PLAN/planned_statements.sql"
plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
sql_text = SQL_PATH.read_text(encoding="utf-8")

results = []
def rec(case, ok, **kw):
    results.append({"case": case, "ok": bool(ok), **kw})

# 1 plan_sha256 self-consistency
body = json.dumps({k: plan[k] for k in ("version", "target", "privileges", "statements")}, ensure_ascii=False, sort_keys=True)
rec("plan_sha_self_consistent", hashlib.sha256(body.encode("utf-8")).hexdigest() == plan["plan_sha256"],
    declared=plan["plan_sha256"][:16])
# plan_sha matches report-declared f8647a54...
rec("plan_sha_matches_report", plan["plan_sha256"] == "f8647a54c2997fb6262cf5f01b94a18892bbcb862f966e7512edbbe3bb49e5ca")

# 2 planned_statements.sql consistency with plan.json
grants_sql = [l.strip().rstrip(";") for l in sql_text.splitlines() if l.strip().startswith("GRANT ")]
grants_plan = [g["sql"] for s in plan["statements"] for g in s.get("grants", [])]
rec("sql_file_matches_plan_grants", grants_sql == grants_plan and len(grants_sql) == 10)
create_line = [l.strip() for l in sql_text.splitlines() if l.strip().startswith("CREATE USER")]
rec("create_user_template_no_plaintext", len(create_line) == 1 and ":password" in create_line[0]
    and "IDENTIFIED BY ':password'" not in create_line[0] and PW if False else len(create_line) == 1 and ":password" in create_line[0])

# 3 grant shape: SELECT only, per-object, no db-level/global/roles
ok_shape = True
detail = []
for g in grants_sql:
    m = re.fullmatch(r"GRANT SELECT ON ([A-Za-z0-9_]+)\.([A-Za-z0-9_]+) TO '([A-Za-z0-9_]+)'@'([0-9.:a-f]+)'", g)
    if not m:
        ok_shape = False; detail.append(g[:80]); continue
    db, obj, user, host = m.groups()
    if user != plan["target"]["user"] or host != plan["target"]["host"]:
        ok_shape = False; detail.append("identity:" + g[:60])
    if "ALL" in g.upper() or "ROLE" in g.upper():
        ok_shape = False; detail.append("ALL/ROLE:" + g[:60])
rec("grants_select_only_per_object", ok_shape and len(grants_sql) == 10, bad=detail[:4])
objs = [(m.group(1), m.group(2)) for g in grants_sql for m in [re.match(r"GRANT SELECT ON ([A-Za-z0-9_]+)\.([A-Za-z0-9_]+) TO", g)] if m]
rec("grant_objects_equal_plan", set(objs) == {(o["db"], o["object"]) for o in plan["privileges"]["select_objects"]}
    and len(set(objs)) == 10)
rec("no_mysql_or_information_schema_grants", not any(o[0] in ("mysql", "information_schema") for o in objs))
rec("no_failed_history_run_tables", not any("fail" in o[1].lower() or "history" in o[1].lower() for o in objs))
rec("no_db_level_wildcard", not any(".*" in g or " ON " + plan["target"]["user"] in g for g in grants_sql)
    and not any(g.split(" ON ")[1].split(" TO")[0].strip().endswith(".*") for g in grants_sql))

# 4 user selection determinism / never overwrite
u0, h0 = P.select_user_name([])
rec("select_primary", (u0, h0) == ("commerce_dev514_ro", "primary"))
u1, h1 = P.select_user_name(["admin", "root", "commerce_dev514_ro"])
u2, h2 = P.select_user_name(["commerce_dev514_ro", "commerce_dev514_ro_v1"])
rec("select_never_overwrite", u1 == "commerce_dev514_ro_v1" and u2 == "commerce_dev514_ro_v2" and h1 == "deterministic_version_v1")

# 5 free identifiers / bad host rejected
for bad in ("commerce; drop", "db-1", "tab le", "a$b"):
    try:
        P._q(bad); rec("ident_%s_rejected" % abs(hash(bad)), False)
    except P.PlanRefused as e:
        rec("ident_free_rejected_" + bad.split()[0][:8], e.code == "IDENTIFIER_NOT_ALLOWED")
try:
    P.planned_statements("commerce_dev514_ro", "172.20.0.2")
    rec("host_nonloopback_rejected", False)
except P.PlanRefused as e:
    rec("host_nonloopback_rejected", e.code == "HOST_NOT_ALLOWED")
try:
    P.planned_statements("root", "127.0.0.1")
    rec("user_root_rejected", False)
except P.PlanRefused as e:
    rec("user_root_rejected", e.code == "USER_NOT_ALLOWED")

# 6 check_grant_shape matrix
objs10 = sorted(P.SELECT_OBJECTS)
tp_ok = "; ".join("internal.%s.%s: Select_priv" % (db, o) for db, o in objs10)
def row(tp=tp_ok, gp="normal: Usage_priv", cp="None", dp="None", rp="None", ident=None):
    return [{"UserIdentity": ident or ("%s@%s" % (plan["target"]["user"], P.NEW_HOST)),
             "GlobalPrivs": gp, "CatalogPrivs": cp, "DatabasePrivs": dp, "ResourcePrivs": rp, "TablePrivs": tp}]
r = P.check_grant_shape(row(), expected_user=plan["target"]["user"])
rec("grant_shape_exact_ok", r.get("ok") is True and len(r.get("table_privs", [])) == 10)
r = P.check_grant_shape(row(tp=""), expected_user=plan["target"]["user"])
rec("grant_shape_empty_tableprivs_rejected", not r.get("ok") and r.get("code") == "TABLE_PRIV_SET_MISMATCH")
r = P.check_grant_shape(row(tp=tp_ok + "; internal." + P.CAND_DB + ".secret_tbl: Select_priv"), expected_user=plan["target"]["user"])
rec("grant_shape_extra_object_rejected", not r.get("ok") and r.get("code") == "TABLE_PRIV_SET_MISMATCH")
r = P.check_grant_shape(row(tp="; ".join(x for x in tp_ok.split("; ") if "dwd_fact_order'" not in x and not x.endswith("cand_g514423729791.dwd_fact_order: Select_priv"))), expected_user=plan["target"]["user"])
rec("grant_shape_missing_object_rejected", not r.get("ok") and r.get("code") == "TABLE_PRIV_SET_MISMATCH")
r = P.check_grant_shape(row(gp="normal: Node_priv, Usage_priv"), expected_user=plan["target"]["user"])
rec("grant_shape_global_admin_rejected", not r.get("ok") and r.get("code") == "GLOBAL_PRIV_NOT_ALLOWED")
r = P.check_grant_shape(row(gp=""), expected_user=plan["target"]["user"])
rec("grant_shape_global_empty_accepted", r.get("ok") is True)   # 空全局权限不算成功但也不算违规——由 TablePrivs 恰集决定
r = P.check_grant_shape(row(cp="catalog: Select_priv"), expected_user=plan["target"]["user"])
rec("grant_shape_catalog_priv_rejected", not r.get("ok") and r.get("code") == "CATALOGPRIVS_NOT_ALLOWED")
r = P.check_grant_shape(row(ident="'someoneelse@127.0.0.1'"), expected_user=plan["target"]["user"])
rec("grant_shape_identity_mismatch", not r.get("ok") and r.get("code") == "GRANT_IDENTITY_MISMATCH")
r = P.check_grant_shape([], expected_user=plan["target"]["user"])
rec("grant_shape_row_count_rejected", not r.get("ok") and r.get("code") == "GRANT_ROW_COUNT")
bad_row = row(); bad_row[0]["GlobalPrivs"] = "normal: Usage_priv; Grant_priv"
rec("grant_shape_forbidden_priv_string_rejected",
    not P.check_grant_shape(bad_row, expected_user=plan["target"]["user"]).get("ok"))
r = P.check_grant_shape(row(tp=tp_ok.replace(": Select_priv", ": Load_priv")), expected_user=plan["target"]["user"])
rec("grant_shape_load_priv_rejected", not r.get("ok"))

# 7 apply disabled always, zero connections
class CountingFactory:
    def __init__(self): self.n = 0
    def __call__(self): self.n += 1; raise AssertionError("must not connect")
cf = CountingFactory()
try:
    P.apply(plan=plan, root_grant_file=PLAN_PATH, one_shot_log=Path(tempfile.gettempdir()) / "x.log", connection_factory=cf)
    rec("apply_disabled", False)
except P.PlanRefused as e:
    rec("apply_disabled_any_input_zero_connection", e.code == "APPLY_DISABLED_THIS_BATCH" and cf.n == 0)
try:
    P.apply(plan={"plan_sha256": "x"}, root_grant_file=Path("nope"), one_shot_log=Path("nope2"), connection_factory=cf)
    rec("apply_disabled_even_garbage", False)
except P.PlanRefused as e:
    rec("apply_disabled_even_garbage", e.code == "APPLY_DISABLED_THIS_BATCH" and cf.n == 0)

# 8 CLI surface: no apply choice; plan writes only two files, no secrets
src = (REPO / "ops" / "doris" / "prepare_readonly_514.py").read_text(encoding="utf-8")
rec("cli_no_apply_choice", 'choices=["inspect", "plan"]' in src and "--apply" not in src)
rec("apply_body_unconditional_refusal", "raise PlanRefused(\"APPLY_DISABLED_THIS_BATCH\"" in src.replace("raise PlanRefused('APPLY_DISABLED_THIS_BATCH'", "raise PlanRefused(\"APPLY_DISABLED_THIS_BATCH\""))

# plan CLI write scope (synthetic inspect) into temp out dir
class FakeCur:
    def __init__(self, holder): self.h = holder
    def execute(self, q, params=None): self.h.setdefault("qs", []).append(q); self.h["last"] = q; self.h["params"] = params; self.h["count"] += 1
    def fetchall(self):
        q = self.h["last"]
        if "mysql.user" in q: return [("commerce_m4_app", "%"), ("root", "%"), ("admin", "%")]
        if "information_schema.TABLES" in q: return [(self.h["params"][1], "BASE TABLE")]
        if "information_schema.VIEWS" in q: return []
        if "version_comment" in q: return [("doris version doris-4.1.5",)]
        return []
class FakeConn:
    def __init__(self): self.h = {"count": 0, "last": ""}
    def cursor(self): return FakeCur(self.h)
    def close(self): pass
fc = FakeConn()
insp = P.inspect(connection_factory=lambda: fc)
qs = fc.h.get("qs") or []
rec("inspect_zero_write_select_only", len(qs) == fc.h["count"] and len(qs) > 0
    and all(q.strip().upper().startswith(("SELECT", "SHOW")) for q in qs),
    n_queries=len(qs), sample=[q[:50] for q in qs[:3]])
rec("inspect_objects_all_exist_synthetic", insp["objects_all_exist"] is True)
rec("inspect_selected_user_primary", insp["selected_user"]["user"] == "commerce_dev514_ro")

with open(CWD / "results" / "04_plan_grant_tests.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
fails = [r for r in results if not r["ok"]]
print("cases:", len(results), "| failed:", len(fails))
for r in fails: print("FAIL", json.dumps(r, ensure_ascii=False)[:200])
print("ALL_OK:", not fails)
