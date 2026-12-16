# -*- coding: utf-8 -*-
"""Step 5: independent real-DB positive runs of the unified facade vs direct backend (exact, time-fields dropped)."""
import json, re, sys, traceback
from pathlib import Path

REPO = r"E:\python\code\MultiAgent"
sys.path.insert(0, REPO)
sys.path.insert(0, REPO + r"\services")

from services.commerce_metric_expansion import engine, core8_cand_adapter as C8, m19_query as M19Q
from services.commerce_metric_expansion import query20, registry20 as R20

W_JUN18 = ("2018-06-01", "2018-07-01")
W_JUN17 = ("2017-06-01", "2017-07-01")
TIME_KEY = re.compile(r"(generated_at|elapsed|duration|took|_time$|^time)", re.I)

probe = json.load(open(REPO + r"\Temp\mc_author\MC-07C\real_query20_probe.json", encoding="utf-8"))
probe_pos = {p["code"]: p for p in probe["positives"]}
binding = json.load(open(REPO + r"\docs\implementation\runtime\M19_ADOPTED_FACT_BINDING_V1.json", encoding="utf-8"))
june17 = binding["verified_fact_values"]["june"]

_calls = {"n": 0}
def factory():
    _calls["n"] += 1
    return engine.default_connection_factory()

def drop_time(obj):
    if isinstance(obj, dict):
        return {k: drop_time(v) for k, v in obj.items() if not TIME_KEY.search(str(k))}
    if isinstance(obj, list):
        return [drop_time(v) for v in obj]
    return obj

def norm(obj):
    return json.loads(json.dumps(drop_time(obj), ensure_ascii=False, default=str))

results = []
def run_case(tag, code, window, grouping=None, params=None, expect_probe=None):
    rec = {"case": tag, "code": code, "window": window, "grouping": grouping, "params": params}
    try:
        before = _calls["n"]
        env = query20.query_metric(code, window[0], window[1], grouping, params, factory)
        rec["factory_calls_facade"] = _calls["n"] - before
        rec["grain"] = env["grain"]; rec["row_count"] = env["row_count"]
        rec["unit"] = env["unit"]; rec["backend"] = env["backend"]
        kw = dict(env["provenance"]["dispatch"]["kwargs_without_factory"])
        bbefore = _calls["n"]
        if env["backend"] == "core8_cand_adapter":
            direct = C8.query_core8(**kw, connect_fn=engine.default_connection_factory)
        elif env["backend"] == "engine_v4":
            eng = engine.MetricEngine(profile="v4", connection_factory=engine.default_connection_factory)
            direct = eng.query(kw["metric_id"], start=kw["start"], end=kw["end"],
                               grouping=kw["grouping"], params=kw.get("params") or {})
        else:
            direct = M19Q.query_m19(**kw, connect_fn=engine.default_connection_factory)
        rec["factory_calls_direct"] = _calls["n"] - bbefore
        a, b = norm(env["raw_backend_result"]), norm(drop_time(direct))
        rec["facade_eq_direct_backend"] = (a == b)
        if a != b:
            rec["diff_keys"] = sorted(set(json.dumps(a)) ^ set(json.dumps(b)))[:20] or ["value-diff"]
        json.loads(json.dumps(env, ensure_ascii=False))
        rec["envelope_serializable"] = True
        first = env["rows"][0] if env["rows"] else None
        rec["row0"] = first
        if expect_probe and code in probe_pos:
            prow = probe_pos[code].get("row") or {}
            cmp_keys = [k for k in prow.keys() if k in (first or {})]
            rec["probe_row0_match"] = all(first.get(k) == prow[k] for k in cmp_keys) if cmp_keys else None
        if code == "M19" and env["grain"] == "scalar":
            shares = [r.get("theme_share") for r in env["rows"] if isinstance(r.get("theme_share"), (int, float))]
            rec["m19_scalar_theme_share_sum"] = (sum(float(s) for s in shares) if shares else None)
            rec["m19_cov_in_summary"] = env["summary"].get("backend_coverage")
        results.append(rec)
        return rec
    except Exception as e:  # noqa: BLE001
        rec["error"] = "%s:%s" % (type(e).__name__, str(e)[:200])
        rec["traceback"] = traceback.format_exc(limit=3)
        results.append(rec)
        return rec

reg = R20.load_registry20()
for m in reg["metrics"]:
    code = m["code"]
    params = {}
    for p in m["params"]:
        if p.get("default") is not None and p["name"] in ("measure", "source"):
            params[p["name"]] = p["default"]
    run_case("default_" + code, code, W_JUN18, None, params or None, expect_probe=True)

run_case("M19_jun2017_theme_share", "M19", W_JUN17, None, {"measure": "theme_share", "source": "rules_v2"})
cov17 = run_case("M19_jun2017_coverage", "M19", W_JUN17, None, {"measure": "coverage", "source": "rules_v2"})
cov17["binding_june17_expect"] = {"eligible": june17["eligible"], "labelled": june17["labelled"]}
bc = cov17.get("m19_cov_in_summary") or {}
cov17["binding_june17_match"] = bool(bc) and bc.get("eligible") == june17["eligible"] and bc.get("labelled") == june17["labelled"]

run_case("V_M19_cov_jun18", "M19", W_JUN18, None, {"measure": "coverage", "source": "rules_v2"})
run_case("V_M19_month_atraso", "M19", W_JUN18, "month", {"measure": "theme_share", "theme": "atraso_entrega", "source": "rules_v2"})
run_case("V_M03_month", "M03", W_JUN18, "month")
run_case("V_M01_month", "M01", W_JUN18, "month")
run_case("V_M11_cat_unknown", "M11", W_JUN18, "month", {"category": "UNKNOWN"})
run_case("V_M05_all_status", "M05", W_JUN18, None, {"status_scope": "all_status"})
run_case("V_M12_natural_day", "M12", W_JUN18, None, {"duration_caliber": "natural_day"})
run_case("V_M18_month", "M18", W_JUN18, "month")
run_case("V_M13_month", "M13", W_JUN18, "month")

summary = {
    "total_cases": len(results),
    "errors": [r["case"] for r in results if r.get("error")],
    "facade_ne_direct": [r["case"] for r in results if r.get("facade_eq_direct_backend") is False],
    "probe_row0_mismatches": [r["case"] for r in results if r.get("probe_row0_match") is False],
    "serializable_all": all(r.get("envelope_serializable") for r in results),
    "total_factory_calls": _calls["n"],
    "m19_jun2017": {k: cov17.get(k) for k in ("m19_cov_in_summary", "binding_june17_match", "binding_june17_expect")},
    "m19_theme_share_sum_jun18": next((r.get("m19_scalar_theme_share_sum") for r in results if r["case"] == "default_M19"), None),
    "m19_theme_share_sum_jun17": next((r.get("m19_scalar_theme_share_sum") for r in results if r["case"] == "M19_jun2017_theme_share"), None),
}
with open(r".\results\05_positive_results.json", "w", encoding="utf-8") as f:
    json.dump({"summary": summary, "results": results}, f, ensure_ascii=False, indent=2, default=str)

print("cases:", summary["total_cases"], "| factory_calls:", summary["total_factory_calls"])
print("errors:", summary["errors"] or "none")
print("facade!=direct:", summary["facade_ne_direct"] or "none")
print("probe_row0 mismatches:", summary["probe_row0_mismatches"] or "none")
print("serializable_all:", summary["serializable_all"])
print("M19 2017-06 coverage vs binding:", summary["m19_jun2017"])
print("M19 theme_share sums: jun18=%s jun17=%s" % (summary["m19_theme_share_sum_jun18"], summary["m19_theme_share_sum_jun17"]))
for r in results:
    if r.get("row_count") is not None and r.get("error") is None:
        pv = r.get("probe_row0_match")
        print("  %-24s %-4s g=%-6s rc=%-3d eq=%s probe=%s" % (r["case"], r["code"], r["grain"], r["row_count"], r["facade_eq_direct_backend"], pv))
