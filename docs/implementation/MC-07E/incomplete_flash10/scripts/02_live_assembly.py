# -*- coding: utf-8 -*-
"""MC-07E step: independent live assembly run — real ask chain 20/20 + negatives + FactRef attacks + traceability."""
import hashlib, json, os, shutil, sys, tempfile, traceback
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
os.environ["PYTHONUTF8"] = "1"

from unified_runtime import UnifiedRuntime  # noqa: E402
from commerce_bundle_runtime import current_bundle_identity, TURN_SNAPSHOT  # noqa: E402

ROOT = CWD / "f" / "conv"
if ROOT.exists():
    shutil.rmtree(ROOT, ignore_errors=True)
ROOT.mkdir(parents=True, exist_ok=True)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()
rt = UnifiedRuntime(ROOT / "conversations", ROOT / "runtime", dispatcher_capacity=2)

W = "2018-06"
QS = {("M%02d" % i): ("M%02d 2018年6月" % i if i not in (10, 11) else "M%02d 2018-06" % i) for i in range(1, 21)}

res = {"metric_runs": [], "negatives": [], "factref_attacks": [], "trace": {}, "errors": []}

def add(coll, **kw):
    coll.append(kw)

try:
    # ---------- A. 20/20 real assembly ----------
    for i in range(1, 21):
        code = "M%02d" % i
        q = QS[code]
        try:
            out = rt.ask(q, capability="commerce", deadline_seconds=120)
            rr = out.get("result_ref")
            rep = json.loads(Path(rr).read_text(encoding="utf-8")) if rr and os.path.isfile(rr) else {}
            s = rep.get("metric_surface") or {}
            spot = {}
            if code == "M01":
                spot = {"revenue": (s.get("rows") or [{}])[0].get("revenue")}
            if code == "M18":
                spot = {"n_rows": len(s.get("rows") or []),
                        "types": [r.get("payment_type") for r in s.get("rows") or []]}
            if code == "M19":
                rows = s.get("rows") or []
                spot = {"n_themes": len(rows),
                        "sum_ratio": sum(float(r["ratio"]) for r in rows if isinstance(r.get("ratio"), (int, float))),
                        "coverage": s.get("coverage")}
            if code == "M10":
                r0 = (s.get("rows") or [{}])[0]
                spot = {"comparability": r0.get("comparability"), "mom_pct": r0.get("mom_pct"), "value": r0.get("value")}
            if code == "M05":
                r0 = (s.get("rows") or [{}])[0]
                spot = {"value_is_decimal_str": isinstance(r0.get("value"), str), "value": r0.get("value")}
            add(res["metric_runs"], code=code, action=out.get("action"), state=out.get("state"),
                task_id=out.get("task_id"), result_ref=bool(out.get("result_ref")),
                report_sha256=(out.get("report_sha256") or "")[:16],
                facts=(out.get("metric_projection") or {}).get("facts"),
                verified=out.get("verified"), bundle_ns=(out.get("bundle") or {}).get("namespace"),
                surface_rows=len(s.get("rows") or []), surface_sha=s.get("registry", {}).get("sha256", "")[:12],
                **spot)
        except Exception as e:  # noqa: BLE001
            add(res["metric_runs"], code=code, error="%s:%s" % (type(e).__name__, str(e)[:120]))
            res["errors"].append("metric " + code)

    # ---------- B. negatives ----------
    # B1 kb514 requested on fresh conversation (unpublished) -> structured BUNDLE_NOT_READY, no numbers
    out = rt.ask("kb514 概览测试", capability="commerce", requested="kb514")
    has_numbers = bool(out.get("metric_projection") or out.get("verified") or out.get("core_numbers")
                       or ((out.get("guard") or {}).get("sections") or {}).get("core_numbers"))
    add(res["negatives"], case="kb514_unpublished_before_model_sql_rf", ok=(out.get("error") == "BUNDLE_NOT_READY" and not has_numbers),
        error=out.get("error"), error_code=out.get("error_code"), ready=(out.get("bundle") or {}).get("ready"),
        task_created=bool(out.get("task_id") and out.get("state") == "succeeded"))
    # B2 invalid requested enum
    try:
        rt.ask("M01 2018-06", requested="mysql")
        add(res["negatives"], case="requested_enum_invalid", ok=False)
    except ValueError:
        add(res["negatives"], case="requested_enum_invalid", ok=True, raised="ValueError")
    # B3 forbidden free-field keys at router layer are FastAPI-level; at runtime level requested enum only.
    # legacy conversation metric question -> bundle legacy namespace recorded (strict pin observability)
    out = rt.ask("M01 2018年6月按月", capability="commerce")
    bns = (out.get("bundle") or {}).get("namespace")
    kb_ev = ((out.get("guard") or {}).get("sections") or {}).get("knowledge") or {}
    add(res["negatives"], case="legacy_pin_metric_question_provenance", ok=(out.get("state") == "succeeded" and bns == "legacy"),
        bundle_ns=bns, state=out.get("state"),
        kb_evidence=json.dumps(kb_ev, ensure_ascii=False)[:160])
    # contextvar restore: main thread after asks has no snapshot
    add(res["negatives"], case="contextvar_restored_none_main", ok=(current_bundle_identity() is None), identity=current_bundle_identity())

    # ---------- C. FactRef attacks on REAL reports ----------
    import commerce_runtime_readonly as RRO
    sys.path.insert(0, str(REPO / "services"))
    from unified_metric_projection import project_metric_facts
    from unified_fact_guard import FactRef
    from unified_metric_fact_guard import verify_fact_dispatch
    real = json.load(open(r".\results\03_live_final_verify.json", encoding="utf-8")) if False else None
    m01_runs = [r for r in res["metric_runs"] if r.get("code") == "M01"]
    rr1 = m01_runs[0].get("result_ref")
    # recover actual path from persisted tasks
    task_id = m01_runs[0].get("task_id")
    st = rt.task_status(task_id)
    rr1 = st.get("result_ref") or rr1
    rep1 = json.loads(Path(rr1).read_text(encoding="utf-8"))
    s1 = rep1["metric_surface"]
    res["trace"] = {"task_id": task_id, "result_ref_exists": os.path.isfile(rr1),
                    "sha_on_disk": hashlib.sha256(Path(rr1).read_bytes()).hexdigest()[:16],
                    "claimed_sha": (res["metric_runs"][0].get("report_sha256"))}

    def base_ref(**kw):
        d = dict(metric_id="m01_monthly_goods_revenue_delivered_brl", value="856077.86", unit="BRL",
                 period="2018-06", filters={"group": "month", "window": {"start": "2018-06-01", "end": "2018-07-01"}},
                 source_field="metric_surface_v1.rows[0].value", child_task_id=task_id, report_sha=sha(Path(rr1).read_bytes()),
                 report_path=rr1, display="raw", category="", claim_type="data_fact", component="")
        d.update(kw)
        return FactRef(**d)

    good = verify_fact_dispatch(base_ref())
    add(res["factref_attacks"], case="real_fact_ok", ok=good.ok and good.code == "OK")
    # attack 1: surface.window tamper (synthetic copy, declared value synced)
    sd = Path(CWD / "f" / "atk_win.json")
    rep2 = json.loads(Path(rr1).read_text(encoding="utf-8"))
    rep2["metric_surface"]["window"]["start"] = "2018-05-01"
    sd.write_text(json.dumps(rep2, ensure_ascii=False), encoding="utf-8")
    bad = verify_fact_dispatch(base_ref(report_path=str(sd), report_sha=sha(sd)))
    add(res["factref_attacks"], case="surface_window_tamper_fail_closed", ok=(not bad.ok))
    # attack 2: plan.window tamper
    sd2 = Path(CWD / "f" / "atk_plan.json")
    rep3 = json.loads(Path(rr1).read_text(encoding="utf-8"))
    rep3["metric_surface"]["plan"]["window"]["start"] = "2018-05-01"
    sd2.write_text(json.dumps(rep3, ensure_ascii=False), encoding="utf-8")
    bad2 = verify_fact_dispatch(base_ref(report_path=str(sd2), report_sha=sha(sd2)))
    add(res["factref_attacks"], case="plan_window_tamper_fail_closed", ok=(not bad2.ok))
    # attack 3: raw envelope window tamper
    sd3 = Path(CWD / "f" / "atk_env.json")
    rep4 = json.loads(Path(rr1).read_text(encoding="utf-8"))
    rep4["metric_surface"]["raw_query20_envelope"]["window"]["start"] = "2018-05-01"
    sd3.write_text(json.dumps(rep4, ensure_ascii=False), encoding="utf-8")
    bad3 = verify_fact_dispatch(base_ref(report_path=str(sd3), report_sha=sha(sd3)))
    add(res["factref_attacks"], case="envelope_window_tamper_fail_closed", ok=(not bad3.ok))
    # attack 4/5: cross-row relabel on M18/M19 real reports
    m18 = [r for r in res["metric_runs"] if r.get("code") == "M18"][0]
    st18 = rt.task_status(m18["task_id"]); rr18 = st18["result_ref"]
    proj18 = project_metric_facts(rr18, expect_task_id=m18["task_id"])
    f0 = proj18["fact_objects"][0]
    relabeled = FactRef(**{**f0.as_dict(), "category": "credit_card"})
    rr18v = verify_fact_dispatch(relabeled)
    add(res["factref_attacks"], case="m18_cross_payment_relabel_rejected", ok=(not rr18v.ok), code=rr18v.code)
    m19 = [r for r in res["metric_runs"] if r.get("code") == "M19"][0]
    st19 = rt.task_status(m19["task_id"]); rr19 = st19["result_ref"]
    proj19 = project_metric_facts(rr19, expect_task_id=m19["task_id"])
    g0 = proj19["fact_objects"][0]
    gbad = FactRef(**{**g0.as_dict(), "category": "frete_envio"})
    rr19v = verify_fact_dispatch(gbad)
    add(res["factref_attacks"], case="m19_cross_theme_relabel_rejected", ok=(not rr19v.ok), code=rr19v.code)
    # attack 6: projection exception not swallowed -> raises (caller can't publish empty)
    corrupt = Path(CWD / "f" / "corrupt.json")
    corrupt.write_text("{broken", encoding="utf-8")
    raised = False
    try:
        project_metric_facts(corrupt)
    except Exception:
        raised = True
    add(res["factref_attacks"], case="projection_exception_raises_not_swallowed", ok=raised)

    # ---------- D. traceability ----------
    st_all_ok = res["trace"]["result_ref_exists"] and res["trace"]["sha_on_disk"] == res["trace"]["claimed_sha"]
    add(res["negatives"], case="persisted_result_ref_sha_traceable", ok=st_all_ok)

finally:
    try:
        rt.shutdown()
    except Exception:
        pass

with open(CWD / "results" / "02_live_assembly.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2, default=str)
ok20 = sum(1 for r in res["metric_runs"] if r.get("state") == "succeeded" and r.get("facts"))
print("metric runs ok:", ok20, "/ 20 | errors:", res["errors"])
for r in res["metric_runs"]:
    print("  %s st=%s facts=%s rows=%s %s" % (r.get("code"), r.get("state"), r.get("facts"), r.get("surface_rows"),
          json.dumps({k: v for k, v in r.items() if k in ("revenue", "n_rows", "n_themes", "sum_ratio", "comparability", "value_is_decimal_str", "coverage", "m01")}, ensure_ascii=False)[:110]))
print("negatives:")
for n in res["negatives"]: print("  %-42s ok=%s %s" % (n["case"], n["ok"], {k: v for k, v in n.items() if k not in ("case", "ok")} or ""))
print("factref attacks:")
for a in res["factref_attacks"]: print("  %-42s ok=%s %s" % (a["case"], a["ok"], {k: v for k, v in a.items() if k in ("code",)} or ""))
print("trace:", json.dumps(res["trace"], ensure_ascii=False)[:220])
