# -*- coding: utf-8 -*-
"""MC-07D step8: dedicated FactRef verifier — positive + full negative matrix.
Real reports for value/locator/identity negatives; clearly-labeled SYNTHETIC copies for DV/registry/binding tamper."""
import hashlib, json, shutil, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))

from unified_fact_guard import FactRef, verify_fact
from unified_metric_fact_guard import verify_metric_fact, verify_fact_dispatch, verify_metric_report
from unified_metric_projection import project_metric_facts

O = CWD / "o"
F = CWD / "f"
F.mkdir(parents=True, exist_ok=True)

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()

def base_ref(report_path, task, **kw):
    rp = str(report_path)
    try:
        rsha = sha(rp)
    except (FileNotFoundError, OSError):
        rsha = "0" * 64
    d = dict(metric_id="m01_monthly_goods_revenue_delivered_brl", value="856077.86", unit="BRL",
             period="2018-06", filters={"group": "month", "window": {"start": "2018-06-01", "end": "2018-07-01"}},
             source_field="metric_surface_v1.rows[0].value", child_task_id=task, report_sha=rsha,
             report_path=rp, display="raw", category="", claim_type="data_fact", component="")
    d.update(kw)
    return FactRef(**d)

results = []
def neg(name, ref, expect, check_live=True):
    r = verify_metric_fact(ref, check_live=check_live)
    results.append({"case": name, "ok": (not r.ok) and r.code == expect, "code": r.code, "expect": expect})

# ---------- positive on real reports ----------
pos = []
for task in ("t_m01", "t_m07", "t_m05", "t_m10", "t_m11", "t_m18", "t_m19", "t_m19c"):
    v = verify_metric_report(O / task / "report.json", expect_task_id=task)
    pos.append({"task": task, "facts": v["facts"], "ok": v["ok"]})
results.append({"case": "positive_verify_metric_report_all_tasks", "ok": all(p["facts"] == p["ok"] and p["facts"] > 0 for p in pos), "detail": pos})

# per-row binding proof on M18: facts reference rows[0..3], not always rows[0]
proj18 = project_metric_facts(O / "t_m18" / "report.json", expect_task_id="t_m18")
locs = sorted({f["source_field"] for f in proj18["facts"]})
res18 = [verify_metric_fact(f, check_live=True) for f in proj18["fact_objects"]]
results.append({"case": "m18_per_row_binding_not_rows0",
                "ok": len(res18) == 12 and all(r.ok for r in res18)
                and sum(1 for l in locs if l.startswith("metric_surface_v1.rows[0].")) == 3
                and sum(1 for l in locs if l.startswith("metric_surface_v1.rows[3].")) == 3,
                "locators": locs[:12]})
# M19 theme rows identity binding
proj19 = project_metric_facts(O / "t_m19" / "report.json", expect_task_id="t_m19")
cats = {f["category"] for f in proj19["facts"]}
results.append({"case": "m19_row_identity_theme_binding", "ok": len(cats) == 8 and all(r.ok for r in (verify_metric_fact(f, check_live=True) for f in proj19["fact_objects"])), "n_categories": len(cats)})

# ---------- negatives on real reports ----------
p01 = O / "t_m01" / "report.json"
neg("value_tampered", base_ref(p01, "t_m01", value="856077.87"), "VALUE_TAMPERED")
neg("null_declared_for_value", base_ref(p01, "t_m01", value="null"), "NULL_DECLARED_FOR_VALUE")
neg("metric_identity_mismatch", base_ref(p01, "t_m01", metric_id="m02_valid_delivered_orders"), "METRIC_IDENTITY_MISMATCH")
neg("unit_mismatch", base_ref(p01, "t_m01", unit="percent"), "UNIT_MISMATCH")
neg("component_field_mismatch", base_ref(p01, "t_m01", component="numerator"), "COMPONENT_FIELD_MISMATCH")
neg("locator_row_index_required", base_ref(p01, "t_m01", source_field="metric_surface_v1.rows.value"), "LOCATOR_ROW_INDEX_REQUIRED")
neg("bad_locator", base_ref(p01, "t_m01", source_field="metric_surface_v1.summary"), "BAD_LOCATOR")
neg("locator_index_missing", base_ref(p01, "t_m01", source_field="metric_surface_v1.rows[999].value"), "LOCATOR_INDEX_MISSING")
neg("period_mismatch", base_ref(p01, "t_m01", period="2018-05"), "PERIOD_MISMATCH")
neg("filter_not_allowed", base_ref(p01, "t_m01", filters={"group": "month", "window": {"start": "2018-06-01", "end": "2018-07-01"}, "sql": "x"}), "FILTER_NOT_ALLOWED")
neg("filter_mismatch", base_ref(p01, "t_m01", filters={"group": "month", "window": {"start": "2018-05-01", "end": "2018-07-01"}}), "FILTER_MISMATCH")
neg("report_sha_mismatch", base_ref(p01, "t_m01", report_sha="0" * 64), "REPORT_SHA_MISMATCH")
neg("claim_type_not_allowed", base_ref(p01, "t_m01", claim_type="inference"), "CLAIM_TYPE_NOT_ALLOWED")
neg("display_pct_rejected", base_ref(p01, "t_m01", display="pct"), "DISPLAY_NOT_ALLOWED")
neg("category_not_allowed_on_identityless_row", base_ref(p01, "t_m01", category="x"), "CATEGORY_NOT_ALLOWED")
# M18 category mismatch (row identity)
p18 = O / "t_m18" / "report.json"
neg("m18_category_mismatch", base_ref(p18, "t_m18", metric_id="m18_payment_type_value_share", unit="ratio",
                                      source_field="metric_surface_v1.rows[0].value", category="credit_card"), "CATEGORY_MISMATCH")
# M10 real NULL: null declared OK positive + NULL_AS_VALUE negative
p10n = O / "t_m10null" / "report.json"
r10 = project_metric_facts(p10n, expect_task_id="t_m10null")
nulf = next(f for f in r10["fact_objects"] if f.value == "null")
oknull = verify_metric_fact(nulf, check_live=True)
results.append({"case": "real_null_m10_fact_verifies_as_null", "ok": oknull.ok and oknull.code == "OK", "locator": nulf.source_field})
badnull = FactRef(**{**nulf.as_dict(), "value": "0"})
neg("null_forged_as_zero", badnull, "NULL_AS_VALUE")
# cross-task
neg("cross_task_report_existing_file", base_ref(p01, "t_m18"), "TASK_ID_MISMATCH")
neg("missing_report_wrong_child_task", base_ref(F / "no_such_report.json", "t_x"), "WRONG_CHILD_TASK_ID")

# ---------- synthetic copies (clearly labeled) for identity/binding tamper ----------
def synth(task, mutate, name):
    d = F / ("synth_" + name)
    d.mkdir(parents=True, exist_ok=True)
    rp = d / "report.json"
    rep = json.loads((O / task / "report.json").read_text(encoding="utf-8"))
    mutate(rep)
    rp.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    return rp

def m_parent(rep): rep["metric_surface"]["parent"]["data_version"] = "f" * 64
rp = synth("t_m01", m_parent, "parent")
neg("parent_dv_tamper", base_ref(rp, "t_m01"), "PARENT_IDENTITY_MISMATCH", check_live=False)

def m_registry(rep): rep["metric_surface"]["registry"]["sha256"] = "a" * 64
rp = synth("t_m01", m_registry, "registry")
neg("registry_sha_tamper", base_ref(rp, "t_m01"), "REGISTRY_SHA_MISMATCH", check_live=False)

def m_backend(rep):
    rep["metric_surface"]["registry"]["backends"]["core8_cand_adapter"]["sha256"] = "b" * 64
rp = synth("t_m01", m_backend, "backend")
neg("backend_source_tamper", base_ref(rp, "t_m01"), "BACKEND_SOURCE_MISMATCH", check_live=False)

def m_surface_version(rep): rep["metric_surface"]["version"] = "metric_surface_v2"
rp = synth("t_m01", m_surface_version, "version")
neg("surface_version_tamper", base_ref(rp, "t_m01"), "SURFACE_IDENTITY_INVALID", check_live=False)

def m_prov(rep):
    rep["metric_surface"]["rows"][0]["value"] = 1.0   # declared value synced below; raw envelope kept original
rp = synth("t_m01", m_prov, "prov")
neg("provenance_not_conserved", base_ref(rp, "t_m01", value="1.0"), "PROVENANCE_NOT_CONSERVED", check_live=False)

def m_m19binding(rep): rep["metric_surface"]["fact_binding"]["sha256"] = "c" * 64
rp = synth("t_m19", m_m19binding, "m19bind")
neg("m19_binding_tamper", base_ref(rp, "t_m19", metric_id="m19_complaint_theme_share", unit=rp and json.loads(rp.read_text(encoding='utf-8'))["metric_surface"]["unit"],
                                  source_field="metric_surface_v1.rows[0].ratio", category=sorted({f["category"] for f in project_metric_facts(O / 't_m19' / 'report.json', expect_task_id='t_m19')['facts']})[0]),
    "M19_BINDING_MISMATCH", check_live=False)

# ---------- dispatch routing (no bypass of old guard) ----------
from unified_metric_projection import METRIC_SURFACE_NS
metric_ref = base_ref(p01, "t_m01")
d_metric = verify_fact_dispatch(metric_ref)
old_ref = FactRef(metric_id="m13_delivery_late_rate_naturaldays", value="0.5", unit="late_rate", period="2018-06",
                  filters={}, source_field="stats.cohort.m13_delivery_late_rate", child_task_id="t_none",
                  report_sha="0" * 64, report_path=str(F / "nonexistent_old_report.json"), display="raw",
                  category="", claim_type="data_fact", component="")
d_old = verify_fact_dispatch(old_ref)
results.append({"case": "dispatch_routes_metric_vs_old_namespace",
                "ok": d_metric.ok and d_metric.code == "OK" and not d_old.ok and d_old.code != "OK" and d_old.code != d_metric.code,
                "metric_code": d_metric.code, "old_guard_code": d_old.code})

with open(CWD / "results" / "08_factref_verify.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2, default=str)
for r in results:
    print("%-44s ok=%s %s" % (r["case"], r["ok"], {k: v for k, v in r.items() if k in ("code", "expect", "detail", "locators")} or ""))
print("ALL_OK:", all(r["ok"] for r in results))
