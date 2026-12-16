# -*- coding: utf-8 -*-
"""APP514-r2 step3: connector matrix — mandatory expected, host/account_host split, kwargs hygiene."""
import hashlib, json, os, sys, unittest.mock
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_r2")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
import commerce_runtime_readonly as R

F = CWD / "f"; F.mkdir(parents=True, exist_ok=True)
PLAN_V2_SHA = "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33"
MAN_REL = "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json"
DV = "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0"
PW = "Reviewer-Synthetic-Pw-r2-0123456789abcdef"

def valid_profile(**over):
    p = {"schema": "doris514-readonly-profile@2", "user": "commerce_dev514_ro", "password": PW,
         "host": "127.0.0.1", "account_host": "172.20.0.1", "port": 9030,
         "target": {"db": "commerce_dw_cand_g514423729791", "m19_db": "commerce_dw_cand_g514423729791_m19v1",
                    "data_version": DV, "parent_manifest_sha256": hashlib.sha256((REPO / MAN_REL).read_bytes()).hexdigest(),
                    "parent_manifest_path": MAN_REL},
         "plan": {"sha256": PLAN_V2_SHA, "authority": "root"}}
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(p.get(k), dict):
            p[k] = {**p[k], **v}
        else:
            p[k] = v
    return p

_n = {"i": 0}
def wprof(prof):
    _n["i"] += 1
    p = F / ("r2_prof_%03d.json" % _n["i"])
    p.write_text(json.dumps(prof), encoding="utf-8")
    return p

results = []
def rec(case, ok, **kw):
    results.append({"case": case, "ok": bool(ok), **kw})

# 1 expected mandatory at construction (zero connect)
connected = []
def connect(**kw):
    connected.append(kw); return object()
construction_failures = []
for label, bad in (("missing", None), ("empty", ""), ("abc", "abc"), ("63hex", "a" * 63), ("int", 123)):
    try:
        R.make_connection_factory(wprof(valid_profile()), repo=REPO, connect=connect,
                                  expected_plan_sha256=bad)
        construction_failures.append(label)
    except R.ReadonlyRefused as e:
        want = "EXPECTED_PLAN_SHA_REQUIRED" if bad is None else "EXPECTED_PLAN_SHA_INVALID"
        if e.code != want:
            construction_failures.append("%s->%s" % (label, e.code))
rec("expected_mandatory_at_construction_zero_connect", not construction_failures and not connected,
    failures=construction_failures)
try:
    R.load_profile(wprof(valid_profile()), repo=REPO)   # no expected kwarg at all
    rec("load_profile_expected_kwarg_required", False)
except R.ReadonlyRefused as e:
    rec("load_profile_expected_kwarg_required", e.code == "EXPECTED_PLAN_SHA_REQUIRED", code=e.code)

# 2 public_status never ready without correct expected
st = R.public_status(wprof(valid_profile()), repo=REPO)
rec("public_status_not_ready_without_expected", st["ready"] is False and st["code"] == "EXPECTED_PLAN_SHA_REQUIRED")
st2 = R.public_status(wprof(valid_profile(plan={"sha256": "b" * 64, "authority": "root"})), repo=REPO, expected_plan_sha256=PLAN_V2_SHA)
rec("public_status_not_ready_random_sha", st2["ready"] is False and st2["code"] == "PLAN_SHA_MISMATCH")

# 3 correct profile with REAL frozen plan sha -> pass; kwargs carry network host only
f = R.make_connection_factory(wprof(valid_profile()), repo=REPO, connect=connect, expected_plan_sha256=PLAN_V2_SHA)
c1 = f()
kw = connected[-1]
rec("valid_profile_with_real_newplan_sha", kw["host"] == "127.0.0.1" and kw["port"] == 9030
    and kw["user"] == "commerce_dev514_ro" and kw["password"] == PW)
rec("kwargs_network_host_only_no_account_host", "account_host" not in kw and kw["host"] in R.ALLOWED_HOSTS,
    kwargs_keys=sorted(kw.keys()))

# 4 account_host matrix
for ah, case in (("127.0.0.1", "account_host_127_rejected"), ("%", "account_host_percent_rejected"),
                 ("172.20.0.2", "account_host_172_0_2_rejected"), (None, "account_host_none_rejected"),
                 ("localhost", "account_host_localhost_rejected"), ("10.1.2.3", "account_host_other_ip_rejected")):
    p = wprof(valid_profile(account_host=ah))
    n0 = len(connected)
    try:
        R.make_connection_factory(p, repo=REPO, connect=connect, expected_plan_sha256=PLAN_V2_SHA)()
        rec(case, False)
    except R.ReadonlyRefused as e:
        rec(case, e.code == "ACCOUNT_HOST_MISMATCH" and len(connected) == n0, code=e.code)
# missing account_host key
raw = json.dumps(valid_profile()).replace('"account_host": "172.20.0.1",', "")
p = F / "r2_prof_no_ah.json"; p.write_text(raw, encoding="utf-8")
try:
    R.make_connection_factory(p, repo=REPO, connect=connect, expected_plan_sha256=PLAN_V2_SHA)()
    rec("account_host_missing_key", False)
except R.ReadonlyRefused as e:
    rec("account_host_missing_key", e.code == "PROFILE_SCHEMA_INVALID" and "account_host" in e.detail, code=e.code, detail=e.detail[:80])

# 5 free path/db/port/name cannot bypass
p_free = wprof(valid_profile(user="root"))
try:
    R.make_connection_factory(p_free, repo=REPO, connect=connect, expected_plan_sha256=PLAN_V2_SHA)()
    rec("free_user_root_bypass_blocked", False)
except R.ReadonlyRefused as e:
    rec("free_user_root_bypass_blocked", e.code == "USER_NOT_ALLOWED", code=e.code)
p_db = wprof(valid_profile(target={"db": "commerce_dw"}))
try:
    R.make_connection_factory(p_db, repo=REPO, connect=connect, expected_plan_sha256=PLAN_V2_SHA)()
    rec("free_db_bypass_blocked", False)
except R.ReadonlyRefused as e:
    rec("free_db_bypass_blocked", e.code == "TARGET_DB_INVALID", code=e.code)
p_port = wprof(valid_profile(port=3306))
try:
    R.make_connection_factory(p_port, repo=REPO, connect=connect, expected_plan_sha256=PLAN_V2_SHA)()
    rec("free_port_bypass_blocked", False)
except R.ReadonlyRefused as e:
    rec("free_port_bypass_blocked", e.code == "PORT_NOT_ALLOWED", code=e.code)

# 6 binding to REAL frozen plan bytes
real_plan = json.loads((REPO / "docs/implementation/APP514-RO-PLAN/revision2/plan.json").read_text(encoding="utf-8"))
rec("expected_equals_real_frozen_plan_sha", real_plan["plan_sha256"] == PLAN_V2_SHA)
p_ok = wprof(valid_profile())
st3 = R.public_status(p_ok, repo=REPO, expected_plan_sha256=PLAN_V2_SHA)
rec("public_status_ready_only_with_real_newplan", st3["ready"] is True and st3["account_host"] == "172.20.0.1"
    and st3["network_host"] == "127.0.0.1" and PW not in json.dumps(st3))

# 7 hygiene repr/error masking (spot)
def evil_connect(**kw):
    raise RuntimeError("failed auth user=%s password=%s dsn=mysql://%s:%s@127.0.0.1:9030/db" % (kw["user"], kw["password"], kw["user"], kw["password"]))
fr = R.make_connection_factory(wprof(valid_profile()), repo=REPO, connect=evil_connect, expected_plan_sha256=PLAN_V2_SHA)
try:
    fr(); rec("error_masked", False)
except R.ReadonlyRefused as e:
    rec("error_masked", e.code == "CONNECT_FAILED" and PW not in str(e) and "mysql://" not in str(e), code=e.code, detail=str(e)[:140])

with open(CWD / "results" / "03_connector_r2_matrix.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
fails = [r for r in results if not r["ok"]]
print("cases:", len(results), "| failed:", len(fails))
for r in fails: print("FAIL", json.dumps(r, ensure_ascii=False)[:200])
print("ALL_OK:", not fails)
