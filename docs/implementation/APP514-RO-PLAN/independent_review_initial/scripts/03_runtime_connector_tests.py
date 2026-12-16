# -*- coding: utf-8 -*-
"""APP514 step3: independent runtime connector tests (synthetic mysql double, labeled synthetic)."""
import hashlib, json, os, re, sys, unittest.mock
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
import commerce_runtime_readonly as R

F = CWD / "f"
F.mkdir(parents=True, exist_ok=True)
MAN_REL = "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json"
DV = "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0"
PLAN_SHA = "f8647a54c2997fb6262cf5f01b94a18892bbcb862f966e7512edbbe3bb49e5ca"
PW = "Reviewer-Synthetic-Pw-0123456789abcdef"

def valid_profile(**over):
    p = {"schema": "doris514-readonly-profile@1", "user": "commerce_dev514_ro", "password": PW, "host": "127.0.0.1",
         "port": 9030,
         "target": {"db": "commerce_dw_cand_g514423729791", "m19_db": "commerce_dw_cand_g514423729791_m19v1",
                    "data_version": DV, "parent_manifest_sha256": hashlib.sha256((REPO / MAN_REL).read_bytes()).hexdigest(),
                    "parent_manifest_path": MAN_REL},
         "plan": {"sha256": PLAN_SHA, "authority": "root"}}
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(p.get(k), dict):
            p[k] = {**p[k], **v}
        else:
            p[k] = v
    return p

_n = {"i": 0}
def wprof(prof):
    _n["i"] += 1
    p = F / ("prof_%03d.json" % _n["i"])
    p.write_text(json.dumps(prof), encoding="utf-8")
    return p

results = []
def rec(case, ok, **kw):
    results.append({"case": case, "ok": bool(ok), **kw})

# --- positives ---
calls = []
def connect(**kw):
    calls.append(kw)
    return object()
prof = valid_profile()
p1 = wprof(prof)
f = R.make_connection_factory(p1, repo=REPO, connect=connect, expected_plan_sha256=PLAN_SHA)
lazy_ok = (len(calls) == 0)                      # lazy: no connect before call
c1 = f()
per_call1 = (len(calls) == 1 and calls[0]["host"] == "127.0.0.1" and calls[0]["port"] == 9030
             and calls[0]["user"] == "commerce_dev514_ro" and calls[0]["password"] == PW
             and calls[0]["connection_timeout"] == 20 and calls[0]["charset"] == "utf8mb4")
c2 = f()
per_call2 = len(calls) == 2 and calls[1] == calls[0]
rec("valid_profile_lazy_and_per_call", lazy_ok and per_call1 and per_call2, connects=len(calls))
st = f.public_status()
rec("public_status_ok_shape", st["ready"] is True and st["user"] == "commerce_dev514_ro" and st["password_masked"] == "***"
    and st["password_present"] is True and PW not in json.dumps(st))
# profile drift between calls -> per-call recheck refuses
prof2 = valid_profile(user="root")
p1.write_text(json.dumps(prof2), encoding="utf-8")
try:
    f(); rec("profile_drift_between_calls_refused", False)
except R.ReadonlyRefused as e:
    rec("profile_drift_between_calls_refused", e.code == "USER_NOT_ALLOWED", code=e.code)

# --- expected plan sha binding ---
p_mis = wprof(valid_profile(plan={"sha256": "a" * 64, "authority": "root"}))
try:
    R.make_connection_factory(p_mis, repo=REPO, connect=connect, expected_plan_sha256=PLAN_SHA)()
    rec("random_plan_sha_refused", False)
except R.ReadonlyRefused as e:
    rec("random_plan_sha_refused", e.code == "PLAN_SHA_MISMATCH", code=e.code)

# --- negative matrix: each refused pre-connect, connect never invoked ---
def neg(case, prof_over=None, raw_text=None, expect=None, **kw):
    n0 = len(calls)
    if raw_text is not None:
        p = F / ("neg_%d.json" % (abs(hash(case)) % 10**9))
        p.write_text(raw_text, encoding="utf-8")
    else:
        p = wprof(valid_profile(**(prof_over or {})))
    try:
        R.make_connection_factory(p, repo=REPO, connect=connect, **kw)()
        rec(case, False, error="connected-unexpectedly")
    except R.ReadonlyRefused as e:
        ok = (expect is None or e.code == expect) and len(calls) == n0
        rec(case, ok, code=e.code, expect=expect, factory_calls_delta=len(calls) - n0)
    except Exception as e:  # noqa: BLE001
        rec(case, False, error="%s:%s" % (type(e).__name__, str(e)[:80]))

neg_case = wprof(valid_profile()); neg_case.unlink()
n0 = len(calls)
try:
    R.make_connection_factory(neg_case, repo=REPO, connect=connect)()
    rec("missing_profile_explicit", False)
except R.ReadonlyRefused as e:
    rec("missing_profile_explicit", e.code == "PROFILE_MISSING" and len(calls) == n0, code=e.code)
neg("unreadable_json", raw_text="{not-json", expect="PROFILE_UNREADABLE")
neg("schema_invalid", prof_over={"schema": "other@1"}, expect="PROFILE_SCHEMA_INVALID")
neg("user_none_value", prof_over={"user": None}, expect="USER_NOT_ALLOWED")
raw = json.dumps(valid_profile()).replace('"user": "commerce_dev514_ro",', "")
neg("missing_user_key", raw_text=raw, expect="PROFILE_SCHEMA_INVALID")
for u, case in (("root", "user_root"), ("admin", "user_admin"), ("commerce_etl", "user_etl"),
                ("xadmin", "user_admin_substring"), ("loader", "user_loader"), ("grant", "user_grant"),
                ("myuser", "user_free_string"), ("COMMERCE_DEV514_RO", "user_uppercase"),
                ("commerce_dev514_ro_v0", "user_v0_invalid"), ("commerce_dev514_ro_v01", "user_v01_invalid"),
                ("commerce_dev514_roX", "user_suffix_invalid"), ("root@localhost", "user_with_host")):
    neg(case, prof_over={"user": u}, expect="USER_NOT_ALLOWED")
neg("password_short", prof_over={"password": "short"}, expect="PASSWORD_INVALID")
neg("password_with_space", prof_over={"password": "has space inside password 123"}, expect="PASSWORD_INVALID")
neg("host_docker_ip", prof_over={"host": "172.20.0.2"}, expect="HOST_NOT_ALLOWED")
neg("host_external", prof_over={"host": "db.example.com"}, expect="HOST_NOT_ALLOWED")
neg("host_wildcard", prof_over={"host": "%"}, expect="HOST_NOT_ALLOWED")
neg("port_wrong", prof_over={"port": 3306}, expect="PORT_NOT_ALLOWED")
neg("port_string", prof_over={"port": "9030"}, expect="PORT_NOT_ALLOWED")
neg("port_bool", prof_over={"port": True}, expect="PORT_NOT_ALLOWED")
neg("db_wrong_pattern", prof_over={"target": {"db": "commerce_dw", "m19_db": "commerce_dw_m19v1"}}, expect="TARGET_DB_INVALID")
neg("db_m19_suffix", prof_over={"target": {"db": "commerce_dw_cand_g514423729791_m19v1", "m19_db": "x"}}, expect="TARGET_DB_INVALID")
neg("m19_db_mismatch", prof_over={"target": {"m19_db": "commerce_dw_cand_g999999999999_m19v1"}}, expect="TARGET_DB_INVALID")
neg("dv_not_hex", prof_over={"target": {"data_version": "not-a-dv"}}, expect="DATA_VERSION_INVALID")
neg("parent_sha_not_hex", prof_over={"target": {"parent_manifest_sha256": "zz"}}, expect="PARENT_MANIFEST_SHA_INVALID")
neg("plan_authority_not_root", prof_over={"plan": {"sha256": PLAN_SHA, "authority": "operator"}}, expect="PLAN_AUTHORITY_INVALID")
neg("plan_sha_not_hex", prof_over={"plan": {"sha256": "toto", "authority": "root"}}, expect="PLAN_SHA_INVALID")
# parent manifest path attacks
p_pm = wprof(valid_profile(target={"parent_manifest_path": "docs/implementation/MC-07C/execution_report.json",
                                   "parent_manifest_sha256": hashlib.sha256((REPO / r"docs\implementation\MC-07C\execution_report.json").read_bytes()).hexdigest()}))
n0 = len(calls)
try:
    R.make_connection_factory(p_pm, repo=REPO, connect=connect)()
    rec("parent_manifest_path_outside_dv02", False)
except R.ReadonlyRefused as e:
    rec("parent_manifest_path_outside_dv02", e.code == "PARENT_MANIFEST_PATH_INVALID" and len(calls) == n0, code=e.code)
p_pm2 = wprof(valid_profile(target={"parent_manifest_sha256": "b" * 64}))
n0 = len(calls)
try:
    R.make_connection_factory(p_pm2, repo=REPO, connect=connect)()
    rec("parent_manifest_sha_drift", False)
except R.ReadonlyRefused as e:
    rec("parent_manifest_sha_drift", e.code == "PARENT_MANIFEST_DRIFT" and len(calls) == n0, code=e.code)
p_pm3 = wprof(valid_profile(target={"data_version": "a" * 64}))
n0 = len(calls)
try:
    R.make_connection_factory(p_pm3, repo=REPO, connect=connect)()
    rec("parent_manifest_content_mismatch", False)
except R.ReadonlyRefused as e:
    rec("parent_manifest_content_mismatch", e.code == "PARENT_MANIFEST_CONTENT_MISMATCH" and len(calls) == n0, code=e.code)

# --- error masking / no-secret leakage ---
def evil_connect(**kw):
    raise RuntimeError("connect failed for user=%s password=%s at mysql://%s:%s@127.0.0.1:9030" % (kw["user"], kw["password"], kw["user"], kw["password"]))
pf = wprof(valid_profile())
fr = R.make_connection_factory(pf, repo=REPO, connect=evil_connect)
try:
    fr(); rec("connect_error_masked", False)
except R.ReadonlyRefused as e:
    det = e.detail or ""
    rec("connect_error_masked", e.code == "CONNECT_FAILED" and PW not in det and PW not in str(e) and "mysql://" not in str(e),
        code=e.code, detail_has_secret=(PW in det))
rc = R.ReadonlyConnection(object(), user="commerce_dev514_ro", host="127.0.0.1", port=9030)
rp = repr(rc)
rec("repr_safe", PW not in rp and "***" in rp and "password='***'" in rp)
st_missing = R.public_status(F / "nope.json", repo=REPO)
rec("public_status_missing_no_secret", st_missing["ready"] is False and st_missing["code"] == "PROFILE_MISSING" and PW not in json.dumps(st_missing))
# default path from LOCALAPPDATA (no real profile written)
with unittest.mock.patch.dict(os.environ, {"LOCALAPPDATA": str(F)}):
    dp = R.default_profile_path()
    rec("default_path_localappdata", str(dp).endswith("CommerceAgent\\doris514-readonly.json") and "CommerceAgent" in str(dp), path_tail=str(dp)[-40:])
# no root/.env fallback: root profile rejected above; .env not consulted (static)
src = (REPO / "services" / "commerce_runtime_readonly.py").read_text(encoding="utf-8")
src_only_root_literal = src.replace("^(root|admin)$|etl|admin|loader|grant", "")
env_lines = [l for l in src.splitlines() if "os.environ" in l]
root_lit_lines = [l for l in src.splitlines() if (chr(34) + "root" + chr(34)) in l]
rec("no_dotenv_or_root_fallback_static",
    "load_dotenv" not in src
    and len(env_lines) >= 1 and all("LOCALAPPDATA" in l for l in env_lines)
    and len(root_lit_lines) == 1 and "PLAN_AUTHORITY" in root_lit_lines[0]
    and [x for x in src.splitlines() if x.strip().startswith("PASSWORD")] == []
    and "getpass" not in src and "input(" not in src)
rec("no_ddl_grant_capability_static", "CREATE USER" not in src and "GRANT " not in src and "socket" not in src and "http.server" not in src)

with open(CWD / "results" / "03_runtime_connector_tests.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
fails = [r for r in results if not r["ok"]]
print("cases:", len(results), "| failed:", len(fails))
for r in fails: print("FAIL", r["case"], r)
print("ALL_OK:", not fails)
