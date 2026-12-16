# -*- coding: utf-8 -*-
"""Step 6: negative invocations (factory=0), controlled DB-API shape tests, exception propagation,
sum-checks on real M19/M11/M18 rows, zero-connection load/list, CLI positive/negative."""
import io, json, subprocess, sys, traceback
from contextlib import redirect_stdout
from pathlib import Path

REPO = r"E:\python\code\MultiAgent"
sys.path.insert(0, REPO)
sys.path.insert(0, REPO + r"\services")

from services.commerce_metric_expansion import engine, core8_cand_adapter as C8, m19_query as M19Q
from services.commerce_metric_expansion import query20, registry20 as R20
from services.commerce_metric_expansion.query20 import Query20Refused, Query20Error

_calls = {"n": 0}
def factory():
    _calls["n"] += 1
    return engine.default_connection_factory()

results = []
def neg(name, fn, expect_code_substr=None):
    rec = {"case": name, "kind": "negative"}
    before = _calls["n"]
    try:
        fn()
        rec["ok"] = False; rec["error"] = "no-refusal-raised"
    except Query20Refused as e:
        rec["ok"] = True; rec["code"] = e.code
        rec["code_ok"] = (expect_code_substr in e.code) if expect_code_substr else True
        rec["ok"] = rec["code_ok"]
    except Exception as e:  # noqa: BLE001
        rec["ok"] = False; rec["error"] = "%s:%s" % (type(e).__name__, str(e)[:160])
    rec["factory_calls"] = _calls["n"] - before
    rec["ok"] = rec["ok"] and rec["factory_calls"] == 0
    results.append(rec)
    return rec

W = ("2018-06-01", "2018-07-01")
Q = query20.query_metric

# --- illegal dates ---
neg("date_week_of_year", lambda: Q("M01", "2018-W23-1", "2018-07-01", None, None, factory), "window_invalid")
neg("date_week_compact", lambda: Q("M01", "2018W23", "2018-07-01", None, None, factory), "window_invalid")
neg("date_compact_ymd", lambda: Q("M01", "20180601", "2018-07-01", None, None, factory), "window_invalid")
neg("date_empty", lambda: Q("M01", "", "2018-07-01", None, None, factory), "window_invalid")
neg("date_illegal_day", lambda: Q("M01", "2018-06-31", "2018-07-01", None, None, factory), "window_invalid")
neg("date_month_only", lambda: Q("M01", "2018-06", "2018-07-01", None, None, factory), "window_invalid")
neg("date_slash", lambda: Q("M01", "2018/06/01", "2018-07-01", None, None, factory), "window_invalid")
neg("date_int_type", lambda: Q("M01", 20180601, "2018-07-01", None, None, factory), "window_invalid")
neg("date_none", lambda: Q("M01", None, "2018-07-01", None, None, factory), "window_invalid")
neg("window_reversed", lambda: Q("M01", "2018-07-01", "2018-06-01", None, None, factory), "calendar_invalid")
neg("window_equal", lambda: Q("M01", "2018-06-01", "2018-06-01", None, None, factory), "calendar_invalid")
# --- unknown metric / id ---
neg("unknown_code_M21", lambda: Q("M21", *W, None, None, factory), "registry:metric_code_invalid")
neg("unknown_code_bogus", lambda: Q("DROP ALL", *W, None, None, factory), "registry:metric_code_invalid")
neg("metric_path_inject", lambda: Q("../../config/metrics/commerce_metric_registry20_v1", *W, None, None, factory), "registry:metric_code_invalid")
neg("unknown_metric_id", lambda: Q("m99_bogus_metric_x", *W, None, None, factory), "registry:metric_code_invalid")
# --- group ---
neg("M10_group_scalar", lambda: Q("M10", *W, "scalar", None, factory), "group_not_supported_for_metric")
neg("M11_group_scalar", lambda: Q("M11", *W, "scalar", None, factory), "group_not_supported_for_metric")
neg("M15_group_month", lambda: Q("M15", *W, "month", None, factory), "group_not_supported_for_metric")
neg("M16_group_month", lambda: Q("M16", *W, "month", None, factory), "group_not_supported_for_metric")
neg("M01_group_week", lambda: Q("M01", *W, "week", None, factory), "group_not_supported_for_metric")
neg("M01_group_int", lambda: Q("M01", *W, 3, None, factory), "group_not_supported_for_metric")
# --- params ---
neg("unknown_param_db", lambda: Q("M01", *W, None, {"db": "other_db"}, factory), "parameter_not_allowed")
neg("unknown_param_table", lambda: Q("M01", *W, None, {"table": "orders"}, factory), "parameter_not_allowed")
neg("unknown_param_path", lambda: Q("M01", *W, None, {"path": "/etc/passwd"}, factory), "parameter_not_allowed")
neg("unknown_param_sql", lambda: Q("M05", *W, None, {"sql": "1=1"}, factory), "parameter_not_allowed")
neg("params_not_dict", lambda: Q("M01", *W, None, "status_scope=delivered", factory), "params_invalid")
neg("param_int_value", lambda: Q("M05", *W, None, {"status_scope": 1}, factory), "status_scope_illegal")
# --- enums ---
neg("M05_status_scope_bogus", lambda: Q("M05", *W, None, {"status_scope": "bogus"}, factory), "status_scope_illegal")
neg("M05_status_scope_inject", lambda: Q("M05", *W, None, {"status_scope": "delivered' OR '1'='1"}, factory), "status_scope_illegal")
neg("M12_duration_bogus", lambda: Q("M12", *W, None, {"duration_caliber": "bogus"}, factory), "duration_caliber_illegal")
neg("M01_freight_bogus", lambda: Q("M06", *W, None, {"freight_caliber": "bogus"}, factory), "freight_caliber_illegal")
neg("M19_measure_bogus", lambda: Q("M19", *W, None, {"measure": "bogus"}, factory), "measure_illegal")
neg("M19_theme_bogus", lambda: Q("M19", *W, None, {"theme": "nonexistent_theme"}, factory), "theme_illegal")
neg("M19_theme_inject", lambda: Q("M19", *W, None, {"theme": "atraso_entrega'; DROP TABLE x;--"}, factory), "theme_illegal")
neg("M19_source_rules_v1", lambda: Q("M19", *W, None, {"source": "rules_v1"}, factory), "source_unavailable")
neg("M19_source_human_gold", lambda: Q("M19", *W, None, {"source": "human_gold"}, factory), "source_unavailable")
neg("M19_source_bogus", lambda: Q("M19", *W, None, {"source": "bogus"}, factory), "source_illegal")
neg("M11_category_inject", lambda: Q("M11", *W, "month", {"category": "x'; DROP TABLE orders;--"}, factory), "category_invalid")
neg("M11_category_upper", lambda: Q("M11", *W, "month", {"category": "XYZ}; --"}, factory), "category_invalid")
# --- factory ---
neg("factory_none", lambda: Q("M01", *W, None, None, None), "connection_factory_required")
neg("factory_string", lambda: Q("M01", *W, None, None, "engine.default_connection_factory"), "connection_factory_required")
neg("factory_int", lambda: Q("M01", *W, None, None, 123), "connection_factory_required")

# --- backend-mapped refusal through facade: wide window on engine month grouping ---
rec = {"case": "backend_mapped_wide_window_M03_month", "kind": "backend_mapped"}
try:
    env = Q("M03", "2018-01-01", "2018-07-01", "month", None, factory)
    rec["refused"] = False
    rec["row_count"] = env["row_count"]
    rec["note"] = "facade+backend accepted 6-month month-window; no backend refusal exists for this shape"
except Query20Refused as e:
    rec["refused"] = True; rec["code"] = e.code
    rec["is_backend_mapped"] = e.code.startswith(("engine_v4:", "core8_cand_adapter:", "m19_query:", "catalog:", "sql_guard:"))
except Exception as e:  # noqa: BLE001
    rec["error"] = "%s:%s" % (type(e).__name__, str(e)[:160])
results.append(rec)

# backend-mapped codes via direct exception mapping (controlled, not real DB)
from services.commerce_metric_expansion.engine import Refused as ERef
from services.commerce_metric_expansion.m19_query import M19QueryRefused as MRef
from services.commerce_metric_expansion.core8_cand_adapter import Core8Refused as CRef
m1 = query20._map_backend_refused(ERef("status_scope_illegal", "x"))
m2 = query20._map_backend_refused(MRef("theme_invalid", "y"))
m3 = query20._map_backend_refused(CRef("window_invalid", "z"))
results.append({"case": "mapping_engine", "kind": "mapping_test", "ok": bool(m1 and m1.code == "engine_v4:status_scope_illegal"), "code": m1.code if m1 else None})
results.append({"case": "mapping_m19", "kind": "mapping_test", "ok": bool(m2 and m2.code == "m19_query:theme_invalid"), "code": m2.code if m2 else None})
results.append({"case": "mapping_core8", "kind": "mapping_test", "ok": bool(m3 and m3.code == "core8_cand_adapter:window_invalid"), "code": m3.code if m3 else None})
results.append({"case": "mapping_nonbackend_passthrough", "kind": "mapping_test", "ok": query20._map_backend_refused(ValueError("v")) is None})

# --- exception propagation: raising factory must NOT become empty success (controlled DB-API shape) ---
class BoomFactory:
    def __call__(self):
        raise RuntimeError("db-driver-boom")
prop_ok, prop_detail = None, None
try:
    env = Q("M01", *W, None, None, BoomFactory())
    prop_ok = False; prop_detail = "swallowed->success"
except Query20Refused as e:
    prop_ok = False; prop_detail = "masked-as-refused:%s" % e.code
except RuntimeError as e:
    prop_ok = True; prop_detail = "RuntimeError propagated"
except Exception as e:  # noqa: BLE001
    prop_ok = False; prop_detail = "wrong-exc:%s" % type(e).__name__
results.append({"case": "factory_raise_propagates", "kind": "controlled_dbapi_shape", "ok": prop_ok, "detail": prop_detail})

# --- zero-denominator via controlled DB-API shape on m19 backend semantics (coverage eligible=0) ---
zd = {"ok": None, "detail": ""}
try:
    class Cur:
        def execute(self, *a, **k): pass
        def fetchall(self): return []
    class ConnZ:
        def cursor(self): return Cur()
        def close(self): pass
    raw = M19Q.query_m19("coverage", "2018-06-01", "2018-07-01", "scalar", None, "rules_v2", connect_fn=lambda: ConnZ())
    zd["detail"] = "coverage-with-0-eligible -> coverage=%r rows=%r" % (raw.get("coverage"), raw.get("rows"))
    zd["ok"] = raw.get("coverage") is not None
except Exception as e:  # noqa: BLE001
    zd["detail"] = "%s:%s" % (type(e).__name__, str(e)[:160])
    zd["ok"] = isinstance(e, MRef)
results.append({"case": "m19_zero_eligible_controlled", "kind": "controlled_dbapi_shape", "ok": zd["ok"], "detail": zd["detail"]})

# --- zero-connection registry ops ---
before = _calls["n"]
reg = R20.load_registry20()
lc = R20.list_codes(reg)
ge = R20.get_entry(reg, "M19")
results.append({"case": "registry_ops_zero_connection", "kind": "infra",
                "ok": _calls["n"] == before and reg["count"] == 20 and len(lc) == 20 and ge["code"] == "M19",
                "factory_calls": _calls["n"] - before})

# --- real sums: M19 multi-label sum>1 (both months), M11 shares sum, M18 shares sum ---
def sum_real(tag, code, window, grouping, params):
    env = Q(code, window[0], window[1], grouping, params, factory)
    vals = []
    for r in env["rows"]:
        for k in ("ratio", "share", "value"):
            if isinstance(r.get(k), (int, float)):
                vals.append(float(r[k])); break
    s = sum(vals) if vals else None
    results.append({"case": tag, "kind": "real_db_sum", "ok": s is not None,
                    "n_rows": len(vals), "sum": s})
    return s

sum_m19_18 = sum_real("M19_theme_share_sum_jun18_multi_label", "M19", W, "scalar", {"measure": "theme_share", "source": "rules_v2"})
sum_m19_17 = sum_real("M19_theme_share_sum_jun17_multi_label", "M19", ("2017-06-01", "2017-07-01"), "scalar", {"measure": "theme_share", "source": "rules_v2"})
results.append({"case": "M19_multi_label_sum_gt_1_observed", "kind": "real_db_evidence",
                "ok": True, "sum_jun18": sum_m19_18, "sum_jun17": sum_m19_17,
                "note": "multi-label themes: sum>1 is expected per-theme share semantics; recorded, not asserted<=1"})
sum_real("M11_share_sum_jun18", "M11", W, "month", None)
sum_real("M18_share_sum_jun18_scalar", "M18", W, "scalar", None)

with open(r".\results\06_negative_infra.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2, default=str)

negs = [r for r in results if r.get("kind") == "negative"]
print("negative cases:", len(negs), "all ok&factory0:", all(r["ok"] for r in negs))
print("other cases:")
for r in results:
    if r.get("kind") != "negative":
        print("  %-38s ok=%s %s" % (r["case"], r.get("ok"), {k: v for k, v in r.items() if k in ("code", "detail", "sum", "row_count", "refused", "sum_jun18", "sum_jun17")} or ""))
print("M19 sums: jun18=%s jun17=%s" % (sum_m19_18, sum_m19_17))
bad = [r for r in results if r.get("ok") is False]
print("FAILED:", [r["case"] for r in bad] or "none")
