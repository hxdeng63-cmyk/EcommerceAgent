# -*- coding: utf-8 -*-
"""R2 probe B2: legacy pin (DW b1bc) + metric -> refused BEFORE SQL (factory never built, no report, no numbers);
kb514 pin (Temp released, DW 514) + 20 metrics via TestClient -> report parent DV == owner DW, bundle kb514, published;
kb514 pin + legacy question -> DW_OWNER_MISMATCH, bundle not switched; legacy pin + M99 (unregistered) -> legacy chain, bundle legacy;
legacy8 positive under legacy pin; requested cannot override pin; idempotent reuse; cancel/budget small checks."""
import json, sys, threading, time
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rv_common import *  # noqa
OUT = setup_out("b2")
import commerce_bundle_runtime as B
import unified_runtime as UR
import commerce_metric_entry as ME
import commerce_runtime_readonly as RO
import tests.test_commerce_knowledge_v2 as KB
from fastapi import FastAPI
from fastapi.testclient import TestClient
import unified_router as URt
root = OUT / "rt"; conv_root = root / "conversations"
rt = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
ns = KB._NS(OUT / "ns")
res = {"legacy_pin_dw": B.legacy_pin_from_disk()["dw"]["data_version"], "metric_dw": str(__import__("services.commerce_metric_expansion.registry20", fromlist=["x"]).ROOT_ADOPTED["parent_514"]["data_version"])}
app = FastAPI(); app.include_router(URt.router); URt._runtime = lambda: rt
client = TestClient(app)
_p1, _p2, _blocked = block_model_http(); _p1.start(); _p2.start()   # zero model HTTP (legacy planner outcomes = blocked, not product verdicts)
factory_calls = []
orig_rof = ME.readonly_factory
def spy_rof(*a, **k):
    factory_calls.append(threading.current_thread().name); return orig_rof(*a, **k)
def ask_spy(payload):
    factory_calls.clear()
    with mock.patch.object(ME, "readonly_factory", spy_rof):
        r = client.post("/api/unified/ask", json=payload)
    return r.status_code, r.json()
# ---- legacy pin + metrics -> refused before SQL
codes = ("M01", "M02", "M05", "M18", "M19")
refusals = {}
for c in codes:
    q = f"{c} 2018-06"
    sc, b = ask_spy({"query": q, "thread_id": "t-legacy-m", "capability": "commerce", "timeout_s": 120})
    rows = task_rows(conv_root, b.get("conversation_id", ""))
    refusals[c] = {"http": sc, "state": b.get("state"), "bundle_ns": (b.get("bundle") or {}).get("namespace"), "error": trunc(b.get("error")),
                   "error_code_top": b.get("error_code"), "has_result_ref": bool(b.get("result_ref")), "core_rows": len(rows_of(b)),
                   "metric_projection_facts": (b.get("metric_projection") or {}).get("facts"), "factory_built": len(factory_calls),
                   "task_row_error_code": (rows[-1]["error_code"] if rows else None), "task_row_msg": trunc(rows[-1]["error_message_masked"]) if rows else None,
                   "task_row_result_ref": (rows[-1]["result_ref"] if rows else None)}
res["legacy_pin_metric_refused"] = refusals
res["legacy_pin_all_refused_before_sql"] = all(v["state"] == "failed" and v["factory_built"] == 0 and not v["has_result_ref"] and v["core_rows"] == 0
                                               and "DW_OWNER_MISMATCH" in json.dumps(v["error"], ensure_ascii=False) for v in refusals.values())
# ---- legacy pin + M99 (unregistered -> legacy chain), legacy8 positive
sc, b = ask_spy({"query": "M99 2018-06", "thread_id": "t-legacy-m", "capability": "commerce", "timeout_s": 120})
res["legacy_pin_M99"] = {"state": b.get("state"), "action": b.get("action"), "bundle_ns": (b.get("bundle") or {}).get("namespace"), "error": trunc(b.get("error")), "has_metric_surface": bool((b.get("metric_projection") or {}).get("facts"))}
sc, b = ask_spy({"query": "2018年6月和7月比较", "thread_id": "t-legacy-m", "capability": "commerce", "timeout_s": 150})
rep = json.loads(Path(b["result_ref"]).read_text(encoding="utf-8")) if b.get("result_ref") else None
res["legacy_pin_legacy8_question"] = {"state": b.get("state"), "action": b.get("action"), "bundle_ns": (b.get("bundle") or {}).get("namespace"),
                                       "metric_surface_version": ((rep or {}).get("metric_surface") or {}).get("version"), "chain": (rep or {}).get("chain"), "status": (b.get("guard") or {}).get("status"), "core_rows": len(rows_of(b))}
# ---- kb514 pin: 20 metrics via TestClient
with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
    conv20, _ = rt.resolve_conversation("t-kb-20")
    snap = B.pin_kb514_for_conversation(conv20, conv_root); B.knowledge_for_snapshot(snap)
    res["kb514_pin_dw"] = snap.pin["dw"]["data_version"]
    ok = []; per = {}
    for i in range(1, 21):
        q = f"M{i:02d} 2018-06"
        sc, b = ask_spy({"query": q, "thread_id": "t-kb-20", "capability": "commerce", "timeout_s": 150})
        rep = json.loads(Path(b["result_ref"]).read_text(encoding="utf-8")) if b.get("result_ref") else None
        ms = (rep or {}).get("metric_surface") or {}
        per[f"M{i:02d}"] = {"http": sc, "state": b.get("state"), "ns": (b.get("bundle") or {}).get("namespace"), "status": (b.get("guard") or {}).get("status"),
                            "facts": (b.get("metric_projection") or {}).get("facts"), "rows": len(rows_of(b)), "dv_eq_owner": ms.get("parent", {}).get("data_version") == snap.pin["dw"]["data_version"],
                            "db": ms.get("parent", {}).get("db"), "versions_d6": (ms.get("versions") or {}).get("d6_data_version", "")[:12] == snap.pin["dw"]["data_version"][:12],
                            "sha_ok": b.get("report_sha256") == sha(b["result_ref"]) if b.get("result_ref") else False, "task": b.get("task_id"), "err": trunc(b.get("error"))}
        if b.get("task_id"): ok.append(b["task_id"])
    res["kb514_20"] = {"per": per, "all_succeeded_published": all(v["state"] == "succeeded" and v["status"] == "published" for v in per.values()),
                       "all_ns_kb514": all(v["ns"] == "kb514" for v in per.values()), "all_dv_eq_owner": all(v["dv_eq_owner"] for v in per.values()),
                       "all_sha_ok": all(v["sha_ok"] for v in per.values()), "unique_tasks": len(set(ok)), "all_facts_gt0": all((v["facts"] or 0) > 0 for v in per.values())}
    # kb514 pin + legacy question -> mismatch, bundle unchanged
    sc, b = ask_spy({"query": "2018年6月和7月比较", "thread_id": "t-kb-20", "capability": "commerce", "timeout_s": 150})
    res["kb514_pin_legacy_question"] = {"state": b.get("state"), "bundle_ns": (b.get("bundle") or {}).get("namespace"), "error": trunc(b.get("error")), "core_rows": len(rows_of(b)),
                                         "after_ns": B.resolve_turn_snapshot(conv20, conv_root).namespace, "has_result_ref": bool(b.get("result_ref"))}
    # requested=legacy cannot override the pin
    sc, b = ask_spy({"query": "M02 2018-06 r2b", "thread_id": "t-kb-20", "capability": "commerce", "timeout_s": 150, "requested": "legacy"})
    res["kb514_requested_legacy_ignored"] = {"state": b.get("state"), "ns": (b.get("bundle") or {}).get("namespace"), "requested_ignored": (b.get("bundle") or {}).get("requested_ignored"), "rows": len(rows_of(b))}
    # idempotent reuse
    n0 = count_tasks(conv_root)
    sc, b1 = ask_spy({"query": "M02 2018-06 r2b", "thread_id": "t-kb-20", "capability": "commerce", "timeout_s": 150})
    res["idempotent_reuse"] = {"outcome": b1.get("outcome"), "same_task": b1.get("task_id") == b.get("task_id"), "tasks_delta": count_tasks(conv_root) - n0}
    # cancel on succeeded -> terminal_noop; cancelled wrapper zero numbers
    c = rt.capability.cancel(conv20, b1["task_id"])
    bad = rt._with_guard({"action": "commerce", "state": "cancelled", "task_id": b1["task_id"], "result_ref": b1["result_ref"], "report_sha256": b1["report_sha256"], "capability_effective": "commerce"}, conv20)
    res["cancel"] = {"action": c.get("action"), "cancelled_core_rows": len(rows_of(bad))}
# ---- legacy session: unsupported legacy metric-like question does not switch bundle; metrics endpoint honesty
m = client.get("/api/unified/metrics").json()
res["metrics_endpoint"] = {"registered_n": m.get("registered_n"), "default_activated": m.get("default_activated"), "default_chat20_implemented": m.get("default_chat20_implemented"),
                           "coverage": m.get("local_default_metric_coverage"), "kb514_bundle_ready_live": m.get("kb514_bundle_ready")}
res["model_http_blocked_calls"] = _blocked["n"]; _p1.stop(); _p2.stop()
dump(OUT, "probe_b2.json", res)
