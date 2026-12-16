# -*- coding: utf-8 -*-
"""Step 3: independent static audit of registry20 JSON vs signed backend constants (my own checks)."""
import json, os, re, sys
sys.path.insert(0, r"E:\python\code\MultiAgent")
sys.path.insert(0, r"E:\python\code\MultiAgent\services")

from services.commerce_metric_expansion import catalog as catmod
from services.commerce_metric_expansion import core8_cand_adapter as C8
from services.commerce_metric_expansion import m19_query as M19Q

REPO = r"E:\python\code\MultiAgent"
reg = json.load(open(REPO + r"\config\metrics\commerce_metric_registry20_v1.json", encoding="utf-8"))

res = {"rows": [], "issues": []}
codes = [m["code"] for m in reg["metrics"]]
res["codes_sorted_ok"] = sorted(codes) == ["M%02d" % i for i in range(1, 21)]
res["codes_unique"] = len(set(codes)) == 20

for m in reg["metrics"]:
    code = m["code"]
    row = {"code": code, "metric_id": m["metric_id"], "backend": m["backend"],
           "name": m.get("name"), "groups": m["groups_allowed"], "default_group": m["default_group"],
           "unit": m["unit"], "value_kind": m["value_kind"], "multi_row": m["multi_row"],
           "params": {p["name"]: {"enum": p["enum"], "default": p.get("default")} for p in m["params"]},
           "time_attribution": m.get("time_attribution"), "window_contract": m.get("window_contract"),
           "caliber_refs": [r.get("path") for r in m.get("caliber_refs", [])]}
    # independent cross-checks vs backend constants
    if m["backend"] == "core8_cand_adapter":
        ok_id = code in C8.METRICS
        row["xc_core8_in_METRICS"] = ok_id
        row["xc_core8_groups"] = tuple(m["groups_allowed"]) == C8.GROUP_OK.get(code)
        row["xc_core8_unit"] = C8.UNIT.get(code) == m["unit"]
        if not (ok_id and row["xc_core8_groups"] and row["xc_core8_unit"]):
            res["issues"].append("core8 drift at %s" % code)
    elif m["backend"] == "engine_v4":
        row["xc_v4_in_profile"] = m["metric_id"] in catmod.PROFILE_METRIC_SETS["v4"]
        for p in m["params"]:
            signed = catmod.EXPECTED_ENUM_SETS.get("%s_%s" % (code.lower(), p["name"]))
            row["xc_v4_enum_%s" % p["name"]] = (signed is not None and set(p["enum"]) == set(signed))
            if not row["xc_v4_enum_%s" % p["name"]]:
                res["issues"].append("engine enum drift %s:%s" % (code, p["name"]))
        if not row["xc_v4_in_profile"]:
            res["issues"].append("engine set drift %s" % code)
    elif m["backend"] == "m19_query":
        pm = {p["name"]: p for p in m["params"]}
        row["xc_m19_measure"] = set(pm["measure"]["enum"]) == set(M19Q.MEASURES)
        row["xc_m19_source"] = set(pm["source"]["enum"]) == {M19Q.ALLOWED_SOURCE}
        row["xc_m19_unavail"] = tuple(pm["source"].get("unavailable") or ()) == M19Q.UNAVAILABLE_SOURCES
        row["xc_m19_groups"] = tuple(m["groups_allowed"]) == M19Q.GROUPS
        for k in ("xc_m19_measure", "xc_m19_source", "xc_m19_unavail", "xc_m19_groups"):
            if not row[k]:
                res["issues"].append("m19 drift %s %s" % (code, k))
    res["rows"].append(row)

# rule-level checks
byc = {m["code"]: m for m in reg["metrics"]}
res["m10_m11_default_month"] = byc["M10"]["default_group"] == "month" and byc["M11"]["default_group"] == "month"
res["m15_m16_scalar_only"] = byc["M15"]["groups_allowed"] == ["scalar"] and byc["M16"]["groups_allowed"] == ["scalar"]
res["m07_is_cancellation_rate"] = ("cancel" in byc["M07"]["metric_id"]) or ("cancel" in (byc["M07"].get("name") or "").lower())
res["m19_single"] = [m["code"] for m in reg["metrics"] if m["backend"] == "m19_query"] == ["M19"]
res["backend_counts"] = {b: sum(1 for m in reg["metrics"] if m["backend"] == b)
                         for b in ("core8_cand_adapter", "engine_v4", "m19_query")}
res["mc07a_ref_in_registry"] = [r.get("path") for m in reg["metrics"] for r in m.get("caliber_refs", [])
                                if "MC07A" in r.get("path", "") and "MC-07A" not in r.get("path", "")]

with open(r".\results\03_registry_static_audit.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)

print("codes M01..M20 unique:", res["codes_sorted_ok"], res["codes_unique"])
print("backend_counts:", res["backend_counts"])
print("M10/M11 default month:", res["m10_m11_default_month"], "| M15/M16 scalar-only:", res["m15_m16_scalar_only"])
print("M07 cancellation:", res["m07_is_cancellation_rate"], "->", byc["M07"]["metric_id"], byc["M07"]["unit"])
print("M19 single entry:", res["m19_single"], "| bad MC07A ref in registry:", res["mc07a_ref_in_registry"])
print("issues:", res["issues"] if res["issues"] else "none")
for r in res["rows"]:
    print("  %s %-46s %-18s g=%-13s unit=%-10s kind=%-8s multi=%s" % (
        r["code"], r["metric_id"], r["backend"], "/".join(r["groups"]), r["unit"], r["value_kind"], r["multi_row"]))
