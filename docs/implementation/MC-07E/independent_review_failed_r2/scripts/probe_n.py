# -*- coding: utf-8 -*-
"""R2 probe: traceability of the DW_OWNER_MISMATCH refusal via task_status; then N1/N2/N4 on real reports under kb514 pin."""
import json, sys, copy
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rv_common import *  # noqa
OUT = setup_out("n")
import commerce_bundle_runtime as B
import unified_runtime as UR
import commerce_metric_entry as ME
import agent.unified.specialists as SP
import tests.test_commerce_knowledge_v2 as KB
_p1, _p2, _blocked = block_model_http(); _p1.start(); _p2.start()
root = OUT / "rt"; conv_root = root / "conversations"
rt = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
ns = KB._NS(OUT / "ns"); res = {}
# traceability of a legacy-pin refusal
o = rt.ask("M02 2018-06", thread_id="t-leg", capability="commerce", deadline_seconds=120)
ts = rt.task_status(o["task_id"]) if o.get("task_id") else None
res["legacy_refusal_traceability"] = {"state": o.get("state"), "task_id": o.get("task_id"), "task_status": trunc(ts), "result_ref": o.get("result_ref"), "report_sha256": o.get("report_sha256")}
with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
    conv, _ = rt.resolve_conversation("t-kb-n"); snap = B.pin_kb514_for_conversation(conv, conv_root); B.knowledge_for_snapshot(snap)
    reps = {}
    for tag, q in (("M02", "M02 2018-06"), ("M18", "M18 2018-06"), ("M19", "M19 2018-06"), ("M19cov", "m19_complaint_theme_share measure=coverage 2018-06"), ("M11", "M11 2018-06 group=category"), ("M10", "M10 2018-06")):
        oq = rt.ask(q, thread_id="t-kb-n", capability="commerce", deadline_seconds=150)
        reps[tag] = {"o": oq, "rep": json.loads(Path(oq["result_ref"]).read_text(encoding="utf-8")) if oq.get("result_ref") else None}
    res["baselines"] = {t: {"state": v["o"].get("state"), "status": (v["o"].get("guard") or {}).get("status"), "rows": len(rows_of(v["o"])), "facts": (v["o"].get("metric_projection") or {}).get("facts"),
                            "ns": (v["o"].get("bundle") or {}).get("namespace"), "dv_eq_owner": (((v["rep"] or {}).get("metric_surface") or {}).get("parent") or {}).get("data_version") == snap.pin["dw"]["data_version"],
                            "row_count": (((v["rep"] or {}).get("metric_surface") or {}).get("row_count")), "err": trunc(v["o"].get("error"))} for t, v in reps.items()}
    _seq = [0]
    def G(tag, mut):
        _seq[0] += 1
        rep = reps[tag]["rep"]; r = copy.deepcopy(rep)
        try: mut(r)
        except Exception as e:  # noqa: BLE001
            return {"probe_error": f"{type(e).__name__}: {e}"}
        return guard_call(rt, r, reps[tag]["o"]["task_id"], OUT, f"{tag}_{_seq[0]}", conv)
    # ---- N1 coverage attacks (surface-only, joint non-conserving, joint conserving, types, extra, relabel, zero-NULL)
    def m_val(r): r["metric_surface"]["coverage"]["coverage"] = 0.5
    def m_lab(r): r["metric_surface"]["coverage"]["labelled"] = 279
    def m_eli(r): r["metric_surface"]["coverage"]["eligible"] = 2673
    def m_bool(r): r["metric_surface"]["coverage"]["labelled"] = True
    def m_neg(r): r["metric_surface"]["coverage"]["eligible"] = -1
    def m_str(r): r["metric_surface"]["coverage"]["coverage"] = "0.104"
    def m_float(r): r["metric_surface"]["coverage"]["labelled"] = 278.0
    def m_missing(r): r["metric_surface"]["coverage"].pop("eligible")
    def m_extra(r): r["metric_surface"]["coverage"]["description"] = "human gold"
    def m_relabel(r): c = r["metric_surface"]["coverage"]; c["labelled_count"] = c.pop("labelled")
    def m_gt(r): r["metric_surface"]["coverage"]["labelled"] = 3000
    def m_joint_nonconserving(r):
        c = r["metric_surface"]["coverage"]; c.update({"labelled": 100, "eligible": 200, "coverage": 0.7})
        r["metric_surface"]["raw_query20_envelope"]["summary"]["backend_coverage"] = dict(c)
    def m_joint_conserving_fake(r):
        c = r["metric_surface"]["coverage"]; c.update({"labelled": 100, "eligible": 200, "coverage": 0.5})
        r["metric_surface"]["raw_query20_envelope"]["summary"]["backend_coverage"] = dict(c)
    def m_joint_zero_with_ratio(r):
        c = r["metric_surface"]["coverage"]; c.update({"labelled": 0, "eligible": 0, "coverage": 0.0})
        r["metric_surface"]["raw_query20_envelope"]["summary"]["backend_coverage"] = dict(c)
    def m_joint_zero_null(r):
        c = r["metric_surface"]["coverage"]; c.update({"labelled": 0, "eligible": 0, "coverage": None})
        r["metric_surface"]["raw_query20_envelope"]["summary"]["backend_coverage"] = dict(c)
    def m_backend_only(r): r["metric_surface"]["raw_query20_envelope"]["summary"]["backend_coverage"]["eligible"] = 9999
    cov_res = {f.__name__: G("M19cov", f) for f in (m_val, m_lab, m_eli, m_bool, m_neg, m_str, m_float, m_missing, m_extra, m_relabel, m_gt, m_joint_nonconserving, m_joint_conserving_fake, m_joint_zero_with_ratio, m_joint_zero_null, m_backend_only)}
    res["N1"] = cov_res
    res["N1_summary"] = {"surface_attacks_rejected": all(v.get("status") == "verification_failed" and v.get("rows") == 0 for k, v in cov_res.items() if k in ("m_val", "m_lab", "m_eli", "m_bool", "m_neg", "m_str", "m_float", "m_missing", "m_extra", "m_relabel", "m_gt")),
                         "joint_nonconserving_rejected": cov_res["m_joint_nonconserving"].get("status") == "verification_failed",
                         "joint_conserving_fake": cov_res["m_joint_conserving_fake"].get("status"),
                         "joint_zero_with_ratio_rejected": cov_res["m_joint_zero_with_ratio"].get("status") == "verification_failed",
                         "joint_zero_null": cov_res["m_joint_zero_null"].get("status"),
                         "backend_only_tamper_rejected": cov_res["m_backend_only"].get("status") == "verification_failed",
                         "m19_default_8rows_still_published": res["baselines"]["M19"]["status"] == "published" and res["baselines"]["M19"]["row_count"] == 8}
    # ---- N2 dispatch end/metric + plan/envelope metric_code (+ informational measure/theme/group)
    def kw(r): return r["metric_surface"]["provenance"]["dispatch"]["kwargs_without_factory"]
    n2 = {
        "dispatch_end": G("M02", lambda r: kw(r).__setitem__("end", "2018-08-01")),
        "dispatch_metric": G("M02", lambda r: kw(r).__setitem__("metric", "M01")),
        "plan_metric_code": G("M02", lambda r: r["metric_surface"]["plan"].__setitem__("metric_code", "M01")),
        "envelope_metric_code": G("M02", lambda r: r["metric_surface"]["raw_query20_envelope"].__setitem__("metric_code", "M01")),
        "dispatch_start_removed": G("M02", lambda r: kw(r).pop("start")),
        "dispatch_end_removed": G("M02", lambda r: kw(r).pop("end")),
        "info_dispatch_group_M02": G("M02", lambda r: kw(r).__setitem__("group", "category")),
        "info_dispatch_measure_M19cov": G("M19cov", lambda r: kw(r).__setitem__("measure", "theme") if "measure" in kw(r) else kw(r).__setitem__("measure", "theme")),
    }
    res["N2"] = n2
    res["N2_summary"] = {"dispatch_end_rejected": n2["dispatch_end"].get("status") == "verification_failed", "dispatch_metric_rejected": n2["dispatch_metric"].get("status") == "verification_failed",
                         "plan_code_rejected": n2["plan_metric_code"].get("status") == "verification_failed", "envelope_code_rejected": n2["envelope_metric_code"].get("status") == "verification_failed",
                         "start_removed": n2["dispatch_start_removed"].get("status"), "end_removed": n2["dispatch_end_removed"].get("status")}
    # ---- N4 planner hints per owner bundle
    class M:
        def identity(self): return "owner-stub"
        def draft_with_repair(self, messages, validator): return {}
    m = M()
    p_kb = ME.build_entry_planner(kind="metric", model=m, bundle_snapshot=snap)
    p_lg = ME.build_entry_planner(kind="metric", model=m, bundle_snapshot=None)
    from commerce_knowledge import CommerceKnowledge
    from commerce_knowledge_v2 import CommerceKnowledgeV2
    res["N4"] = {"kb514_router_holds_owner": p_kb.model is m, "kb514_legacy_planner_knowledge_is_V2": isinstance(p_kb.legacy_planner.knowledge, CommerceKnowledgeV2),
                 "kb514_hint": getattr(p_kb, "_entry_kb_hint", None), "legacy_hint": getattr(p_lg, "_entry_kb_hint", None),
                 "legacy_planner_knowledge_is_legacy": isinstance(p_lg.legacy_planner.knowledge, CommerceKnowledge),
                 "kb514_legacy_planner_hint": getattr(p_kb.legacy_planner, "_entry_kb_hint", None)}
    # N4 failure path: kb514 snapshot whose namespace is not ready -> KB_HINTS_UNAVAILABLE, not silent None
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", OUT / "empty_ns"):
        p_fail = ME.build_entry_planner(kind="metric", model=m, bundle_snapshot=snap)
    res["N4"]["failure_hint"] = getattr(p_fail, "_entry_kb_hint", None); res["N4"]["failure_knowledge_is_None"] = p_fail.legacy_planner.knowledge is None
res["model_http_blocked_calls"] = _blocked["n"]; _p1.stop(); _p2.stop()
dump(OUT, "probe_n.json", res)
