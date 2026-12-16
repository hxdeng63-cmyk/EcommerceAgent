# -*- coding: utf-8 -*-
"""MC-07D step4: bridge byte-pin tamper tests on isolated copies (my cwd f/), factory must stay 0."""
import copy, json, os, shutil, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
import commerce_metric_bridge as bridge

FIX = CWD / "f" / "iso"
if FIX.exists():
    shutil.rmtree(FIX, ignore_errors=True)

class CountingFactory:
    def __init__(self): self.calls = 0
    def __call__(self):
        self.calls += 1
        raise AssertionError("connection must not be opened in refusal tests")

PLAN = {"plan_id": "mp_x", "chain": "metric_registry20", "intent": "metric_query", "metric_code": "M01",
        "window": {"start": "2018-06-01", "end": "2018-07-01"}, "group": "scalar", "params": {}}

def make_copy(name):
    d = FIX / name
    for rel in [bridge.MC07C_ADOPTION["path"], *bridge.ADOPTION_SOURCE_SHA256_MAP]:
        dst = d / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((REPO / rel).read_bytes())
    return d

results = []
fac = CountingFactory()

# 1 pristine isolated copy passes (zero DB)
d0 = make_copy("pristine")
try:
    b = bridge.verify_live_binding(repo=d0)
    results.append({"case": "pristine_copy_passes", "ok": b["surface"] == "metric_chain_binding_v1", "factory_calls": fac.calls})
except Exception as e:  # noqa: BLE001
    results.append({"case": "pristine_copy_passes", "ok": False, "err": str(e)[:120]})

# 2 query20.py byte drift -> BINDING_DRIFT before connection, factory0
d1 = make_copy("drift_q20")
(d1 / "services/commerce_metric_expansion/query20.py").write_bytes(
    (REPO / "services/commerce_metric_expansion/query20.py").read_bytes() + b"\n# drift\n")
import unittest.mock
try:
    with unittest.mock.patch.object(bridge, "REPO", d1):
        bridge.execute_metric_plan(PLAN, connection_factory=fac)
    results.append({"case": "query20_drift_refused_factory0", "ok": False})
except bridge.MetricBridgeRefused as e:
    results.append({"case": "query20_drift_refused_factory0", "ok": e.code == "BINDING_DRIFT" and "query20.py" in e.detail and fac.calls == 0,
                    "code": e.code, "factory_calls": fac.calls})

# 3 registry json UNKNOWN-PARAM injection tamper -> bridge rejects (factory0) though MC07C loader alone misses it
d2 = make_copy("tamper_unknown_param")
rj = d2 / "config/metrics/commerce_metric_registry20_v1.json"
d = json.loads(rj.read_text(encoding="utf-8"))
d["metrics"][0]["params"].append({"name": "sql", "enum": ["x"], "default": None})
rj.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
from services.commerce_metric_expansion.registry20 import load_registry20, Registry20Error
loader_gaps = []
try:
    load_registry20(rj)   # MC-07C loader alone: does it catch? (known gap -> passes)
    loader_gaps.append("loader_missed_unknown_param_on_isolated_copy")
except Registry20Error as e:
    loader_gaps.append("loader_refused:%s" % e.code)
try:
    with unittest.mock.patch.object(bridge, "REPO", d2):
        bridge.execute_metric_plan(PLAN, connection_factory=fac)
    results.append({"case": "unknown_param_tamper_refused_factory0", "ok": False})
except bridge.MetricBridgeRefused as e:
    results.append({"case": "unknown_param_tamper_refused_factory0", "ok": e.code == "BINDING_DRIFT" and fac.calls == 0,
                    "code": e.code, "factory_calls": fac.calls, "loader_alone": loader_gaps})

# 4 registry json unit metadata tamper -> BINDING_DRIFT factory0
d3 = make_copy("tamper_unit")
rj3 = d3 / "config/metrics/commerce_metric_registry20_v1.json"
d3j = json.loads(rj3.read_text(encoding="utf-8"))
d3j["metrics"][0]["unit"] = "USD"
rj3.write_text(json.dumps(d3j, ensure_ascii=False), encoding="utf-8")
try:
    with unittest.mock.patch.object(bridge, "REPO", d3):
        bridge.execute_metric_plan(PLAN, connection_factory=fac)
    results.append({"case": "unit_tamper_refused_factory0", "ok": False})
except bridge.MetricBridgeRefused as e:
    results.append({"case": "unit_tamper_refused_factory0", "ok": e.code == "BINDING_DRIFT" and fac.calls == 0, "code": e.code})

# 5 adoption self-declared map tamper -> BINDING_DRIFT
try:
    bridge.verify_live_binding(repo=REPO, adoption_map_override={"x": "0" * 64})
    results.append({"case": "adoption_map_override_refused", "ok": False})
except bridge.MetricBridgeRefused as e:
    results.append({"case": "adoption_map_override_refused", "ok": e.code == "BINDING_DRIFT", "code": e.code})

# 6 plan.registry_sha256 mismatch -> refused factory0
plan_bad = dict(PLAN); plan_bad["registry_sha256"] = "f" * 64
try:
    bridge.execute_metric_plan(plan_bad, connection_factory=fac)
    results.append({"case": "plan_registry_sha_mismatch_refused", "ok": False})
except bridge.MetricBridgeRefused as e:
    results.append({"case": "plan_registry_sha_mismatch_refused", "ok": e.code == "BINDING_DRIFT" and fac.calls == 0, "code": e.code})

# 7 malformed plan shape -> refused factory0
try:
    bridge.execute_metric_plan({"chain": "monthly_ops"}, connection_factory=fac)
    results.append({"case": "plan_shape_invalid_refused", "ok": False})
except bridge.MetricBridgeRefused as e:
    results.append({"case": "plan_shape_invalid_refused", "ok": e.code == "PLAN_SHAPE_INVALID" and fac.calls == 0, "code": e.code})

results.append({"case": "factory_never_opened_total", "ok": fac.calls == 0, "factory_calls": fac.calls})
with open(CWD / "results" / "04_pin_tamper.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
for r in results:
    print("%-38s ok=%s %s" % (r["case"], r["ok"], {k: v for k, v in r.items() if k in ("code", "factory_calls", "loader_alone", "err")} or ""))
print("ALL_OK:", all(r["ok"] for r in results))
