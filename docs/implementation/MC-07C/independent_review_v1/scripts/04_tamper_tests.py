# -*- coding: utf-8 -*-
"""Step 4: isolated tamper tests against REAL product load_registry20 (copies in reviewer cwd only)."""
import copy, json, os, sys
from pathlib import Path

REPO = r"E:\python\code\MultiAgent"
sys.path.insert(0, REPO)
from services.commerce_metric_expansion.registry20 import load_registry20, Registry20Error

SRC = REPO + r"\config\metrics\commerce_metric_registry20_v1.json"
WORK = Path(__file__).resolve().parents[1] / "fixtures"
WORK.mkdir(exist_ok=True)
base = json.load(open(SRC, encoding="utf-8"))

clean_path = WORK / "reg_clean.json"
with open(clean_path, "w", encoding="utf-8") as f:
    json.dump(base, f, ensure_ascii=False, indent=1)

def tampered(name, mutate):
    reg = copy.deepcopy(base)
    mutate(reg)
    p = WORK / ("reg_tamper_%s.json" % name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=1)
    return p

def m_del_metric(reg): reg["metrics"] = reg["metrics"][:19]; reg["count"] = 19
def m_count_only(reg): reg["count"] = 21
def m_code_dup(reg): reg["metrics"][1]["code"] = reg["metrics"][0]["code"]
def m_m10_default(reg):
    for m in reg["metrics"]:
        if m["code"] == "M10": m["default_group"] = "scalar"
def m_m15_add_month(reg):
    for m in reg["metrics"]:
        if m["code"] == "M15": m["groups_allowed"] = ["scalar", "month"]
def m_m15_default_month(reg):
    for m in reg["metrics"]:
        if m["code"] == "M15":
            m["groups_allowed"] = ["scalar", "month"]; m["default_group"] = "month"
def m_unit_drift(reg):
    for m in reg["metrics"]:
        if m["code"] == "M01": m["unit"] = "USD"
def m_m19_source_add_v1(reg):
    for m in reg["metrics"]:
        if m["code"] == "M19":
            for p in m["params"]:
                if p["name"] == "source": p["enum"] = ["rules_v1", "rules_v2"]
def m_backend_sha_decl(reg):
    reg["root_adopted"]["backends"]["core8_cand_adapter"]["sha256"] = "f" * 64
def m_scope_decl(reg):
    reg["root_adopted"]["scope"]["sha256"] = "a" * 64
def m_m19_second(reg):
    dup = copy.deepcopy([m for m in reg["metrics"] if m["code"] == "M19"][0])
    dup["code"] = "M21"; dup["metric_id"] = "m21_complaint_theme_share_dup"
    reg["metrics"].append(dup); reg["count"] = 21
def m_param_unknown_key(reg):
    for m in reg["metrics"]:
        if m["code"] == "M01": m["params"].append({"name": "sql", "enum": ["x"], "default": None})
def m_m19_theme_drift(reg):
    for m in reg["metrics"]:
        if m["code"] == "M19":
            for p in m["params"]:
                if p["name"] == "theme": p["enum"] = ["nonexistent_theme"]

CASES = [
    ("delete_metric", m_del_metric), ("count_only_21", m_count_only), ("code_dup", m_code_dup),
    ("m10_default_scalar", m_m10_default), ("m15_add_month", m_m15_add_month),
    ("m15_default_month", m_m15_default_month), ("m01_unit_usd", m_unit_drift),
    ("m19_source_rules_v1", m_m19_source_add_v1), ("backend_sha_decl", m_backend_sha_decl),
    ("scope_decl", m_scope_decl), ("m21_second_m19", m_m19_second),
    ("m01_unknown_param_sql", m_param_unknown_key), ("m19_theme_drift", m_m19_theme_drift),
]

results = [{"case": "clean_copy_loads_count20", "ok": False, "error": None}]
try:
    r = load_registry20(clean_path)
    results[0]["ok"] = (r["count"] == 20 and len(r["metrics"]) == 20)
except Registry20Error as e:
    results[0]["error"] = e.code

for name, fn in CASES:
    p = tampered(name, fn)
    try:
        load_registry20(p)
        results.append({"case": name, "ok": False, "error": None})
    except Registry20Error as e:
        results.append({"case": name, "ok": True, "error": e.code})
    except Exception as e:  # noqa: BLE001
        results.append({"case": name, "ok": True, "error": "other:%s" % type(e).__name__})

bad = WORK / "reg_tamper_unparseable.json"
with open(bad, "w", encoding="utf-8") as f:
    f.write("{not json")
try:
    load_registry20(bad); results.append({"case": "unparseable", "ok": False, "error": None})
except Registry20Error as e:
    results.append({"case": "unparseable", "ok": True, "error": e.code})
try:
    load_registry20(WORK / "no_such_registry.json")
    results.append({"case": "missing", "ok": False, "error": None})
except Registry20Error as e:
    results.append({"case": "missing", "ok": True, "error": e.code})

with open(r".\results\04_tamper_tests.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
allok = all(r["ok"] for r in results)
print("tamper_cases:", len(results), "all_rejected_or_clean_loads:", allok)
for r in results:
    print("  %-28s ok=%s err=%s" % (r["case"], r["ok"], r["error"]))
