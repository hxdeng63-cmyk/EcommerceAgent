# -*- coding: utf-8 -*-
"""Probe 4: focused attack re-checks on real reports (real Doris; zero external HTTP).
(a) M19 default 8-theme rows: theme relabel + value swap; (b) M19 coverage: tamper coverage/labelled/eligible;
(c) what dispatch_end/dispatch_metric tamper publishes; (d) owner-model sameness with a conforming stub."""
import copy, hashlib, json, sys, tempfile
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent")
for p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    sys.path.insert(0, p) if p not in sys.path else None
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
tempfile.tempdir = str(OUT / "tmp"); Path(tempfile.tempdir).mkdir(exist_ok=True)
import unified_runtime as UR
root = OUT / "rt4"
rt = UR.UnifiedRuntime(root / "conversations", root / "runtime", dispatcher_capacity=2)
res = {}
q19 = "M19 2018-06"
o19 = rt.ask(q19, thread_id="t-m19", capability="commerce", deadline_seconds=150)
o18 = rt.ask("M18 2018-06", thread_id="t-m18", capability="commerce", deadline_seconds=150)
ocov = rt.ask("m19_complaint_theme_share measure=coverage 2018-06", thread_id="t-cov", capability="commerce", deadline_seconds=150)
o02 = rt.ask("M02 2018-06", thread_id="t-m02", capability="commerce", deadline_seconds=150)
def rows_of(x):
    g = x.get("guard") or {}; cn = g.get("core_numbers"); return cn if isinstance(cn, list) else ((cn or {}).get("rows") or [])
res["baseline"] = {k: {"state": v.get("state"), "status": (v.get("guard") or {}).get("status"), "rows": len(rows_of(v)), "facts": (v.get("metric_projection") or {}).get("facts")}
                   for k, v in (("M19", o19), ("M18", o18), ("M19cov", ocov), ("M02", o02))}
rep19 = json.loads(Path(o19["result_ref"]).read_text(encoding="utf-8")) if o19.get("result_ref") else None
if rep19:
    ms = rep19["metric_surface"]; res["m19_rows_n"] = len(ms.get("rows") or []); res["m19_row0"] = ms["rows"][0] if ms.get("rows") else None
    res["m19_coverage_in_default"] = ms.get("coverage")
def guard(o, rep, tag):
    d = OUT / f"atk_{tag}"; d.mkdir(exist_ok=True); tp = d / "report.json"
    tp.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8"); sha = hashlib.sha256(tp.read_bytes()).hexdigest()
    r = rt._with_guard({"action": "commerce", "state": "succeeded", "task_id": o["task_id"], "result_ref": str(tp), "report_sha256": sha,
                        "capability_effective": "commerce"}, "conv_atk")
    return {"status": (r.get("guard") or {}).get("status"), "rows": len(rows_of(r)), "metric_projection": r.get("metric_projection"),
            "first_rows": [ {k: x.get(k) for k in ("metric_id", "value", "unit", "source_field", "verification_ok")} for x in rows_of(r)[:3]]}
def _swap(rows, i, j, k):
    rows[i][k], rows[j][k] = rows[j][k], rows[i][k]
def mut_guard(o, tag, mut):
    try:
        rep = json.loads(Path(o["result_ref"]).read_text(encoding="utf-8")); r = copy.deepcopy(rep); mut(r); return guard(o, r, tag)
    except Exception as e:  # noqa: BLE001
        return {"probe_error": f"{type(e).__name__}: {e}"}
# (a) M19 theme relabel
if rep19 and res.get("m19_rows_n") == 8:
    rk = [k for k in res["m19_row0"] if k in ("theme", "complaint_theme", "label", "theme_key")]
    res["m19_row_keys"] = list(res["m19_row0"].keys()); res["m19_theme_key"] = rk[0] if rk else None
    if rk:
        k = rk[0]
        res["atk_m19_swap_theme_labels"] = mut_guard(o19, "m19_theme", lambda r: _swap(r["metric_surface"]["rows"], 2, 5, k))
        numk = [x for x in res["m19_row0"] if x not in (k, "result_index") and isinstance(res["m19_row0"][x], (int, float, str)) and not isinstance(res["m19_row0"][x], bool)]
        res["m19_numeric_keys"] = numk
        for nk in numk[:3]:
            res[f"atk_m19_swap_{nk}"] = mut_guard(o19, f"m19_{nk}", lambda r, nk=nk: _swap(r["metric_surface"]["rows"], 2, 5, nk))
else:
    res["atk_m19_note"] = "default M19 did not yield 8 rows"
# (b) coverage tamper (explicit keys)
if ocov.get("result_ref"):
    for key in ("coverage", "labelled", "eligible"):
        def mk(key):
            def m(r):
                c = r["metric_surface"]["coverage"]; c[key] = (1.0 - c[key]) if key == "coverage" else int(c[key]) + 1000
            return m
        res[f"atk_cov_{key}"] = mut_guard(ocov, f"cov_{key}", mk(key))
    res["cov_baseline_guard"] = guard(ocov, json.loads(Path(ocov["result_ref"]).read_text(encoding="utf-8")), "cov_base")
# (c) dispatch metadata tamper: what is published
res["atk_dispatch_end"] = mut_guard(o02, "d_end", lambda r: r["metric_surface"]["provenance"]["dispatch"]["kwargs_without_factory"].__setitem__("end", "2018-08-01"))
res["atk_dispatch_metric"] = mut_guard(o02, "d_met", lambda r: r["metric_surface"]["provenance"]["dispatch"]["kwargs_without_factory"].__setitem__("metric", "M01"))
# (d) owner model sameness
from commerce_metric_entry import build_entry_planner
class M:
    def identity(self): return "owner-stub"
    def draft_with_repair(self, messages, validator): return {}
m = M(); pl = build_entry_planner(kind="metric", model=m)
lp = pl.legacy_planner
res["owner_model"] = {"router_model_is_owner": pl.model is m, "legacy_planner_type": type(lp).__name__,
                      "legacy_planner_holds_owner": any(getattr(lp, a, None) is m for a in ("model", "_model", "_chat", "chat") if hasattr(lp, a)),
                      "legacy_planner_attrs_with_model": [a for a in dir(lp) if "model" in a.lower()][:10]}
(OUT / "probe4.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
