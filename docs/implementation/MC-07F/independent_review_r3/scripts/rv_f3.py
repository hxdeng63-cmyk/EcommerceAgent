# -*- coding: utf-8 -*-
"""MC-07F r3 reviewer probes — HARNESS-SAFE entry.
Usage:  python -B rv_f3.py <case> <out.json>        (cases: lineage | legacy_native | final_registry | cas | state)
Child protocol (strict, checked BEFORE any import that may touch sys.argv):
        python -B rv_f3.py __child__ <tag> <cfg> <expected_sha> <hold>   → prints JSON lines, sys.exit(0)
Parent: guarded by if __name__ == '__main__'; at most 2 children, each timeout ≤ 30 s, parent waits with a deadline."""
import sys
_CHILD = len(sys.argv) >= 2 and sys.argv[1] == "__child__"
if _CHILD:
    _argv = list(sys.argv[1:])
    import json, time, hashlib, importlib.util as iu
    from pathlib import Path
    _REPO = Path(r"E:\python\code\MultiAgent")
    for _p in (str(_REPO), str(_REPO / "services"), str(_REPO / "ops/unified")):
        if _p not in sys.path: sys.path.insert(0, _p)
    def _child_main():
        tag, cfgp, exp, hold = _argv[1], Path(_argv[2]), _argv[3], _argv[4]
        spec = iu.spec_from_file_location("cli_cas3", _REPO / "ops/unified/default_bundle_cutover.py"); cli = iu.module_from_spec(spec); spec.loader.exec_module(cli)
        def emit(o): print(json.dumps(o, ensure_ascii=False))
        if hold == "hold":
            cas = cli.ConfigCas(cfgp); cas.__enter__()
            (cfgp.parent / f"{cfgp.name}.{tag}.holding").write_text("1", encoding="utf-8")
            time.sleep(3.0)
            try:
                r = cas.write_if(exp, lambda c: {**c, "note": f"written by {tag}"}); emit({"tag": tag, "ok": True, "new_sha": r["new_sha256"][:12]})
            except SystemExit: emit({"tag": tag, "ok": False, "cas": "refused"})
            cas.__exit__(None, None, None)
        else:
            try:
                with cli.ConfigCas(cfgp) as cas: r = cas.write_if(exp, lambda c: {**c, "note": f"written by {tag}"})
                emit({"tag": tag, "ok": True, "new_sha": r["new_sha256"][:12]})
            except SystemExit: emit({"tag": tag, "ok": False, "cas": "refused"})
    _child_main(); sys.exit(0)

import json, os, time, hashlib, sqlite3, subprocess, importlib.util as iu, io, contextlib, socket, shutil
from pathlib import Path
from unittest import mock
REPO = Path(r"E:\python\code\MultiAgent"); CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_r3")
LIVE = REPO / "Temp/mc_root/MC07F_review3_live"
for p in (str(REPO), str(REPO / "services"), str(REPO / "api"), str(REPO / "ops/unified")):
    if p not in sys.path: sys.path.insert(0, p)
OUT = CF / "out" / "runs"; OUT.mkdir(parents=True, exist_ok=True)
TMP = CF / "out" / "t"; TMP.mkdir(parents=True, exist_ok=True)
os.environ["TEMP"] = str(TMP); os.environ["TMP"] = str(TMP); os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
import tempfile; tempfile.tempdir = str(TMP)
import threading
import agent.unified.model as M
import commerce_metric_entry as ME
import httpx
LOCK = threading.Lock(); C = {"bpc": 0, "once": 0, "factory": 0, "unexpected": []}
_ORIG = {"bpc": M.bounded_post_chat, "once": M.BoundedChargedCommerceModel._call_once}
def _bpc(*a, **k):
    with LOCK: C["bpc"] += 1; C["unexpected"].append("bounded_post_chat")
    return {"content": "stub", "ok": True, "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "model_returned": "local-stub", "request_count": 1}
def _once(self, *a, **k):
    with LOCK: C["once"] += 1; C["unexpected"].append("charged_call_once")
    return {"ok": True, "content": json.dumps({"plan": {"contract": "commerce_m5/query_plan@1", "chain": "unsupported", "intent": "unsupported"}}), "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "model": "local-stub", "status_code": 200}
def install():
    M.bounded_post_chat = _bpc; M.BoundedChargedCommerceModel._call_once = _once
def uninstall():
    M.bounded_post_chat = _ORIG["bpc"]; M.BoundedChargedCommerceModel._call_once = _ORIG["once"]
def counts():
    with LOCK: return json.loads(json.dumps(C))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def trunc(o, n=160):
    if isinstance(o, dict): return {k: trunc(v, n) for k, v in o.items()}
    if isinstance(o, str) and len(o) > n: return o[:n] + "…"
    return o
import commerce_bundle_runtime as B
import commerce_default_bundle_policy as P
import unified_runtime as UR
import tests.test_commerce_knowledge_v2 as KB
def rows_of(b):
    cn = (b.get("guard") or {}).get("core_numbers"); return cn if isinstance(cn, list) else ((cn or {}).get("rows") or [])
def task_rows(conv_root, conv):
    db = Path(conv_root) / conv / "_system" / "commerce_tasks.sqlite"
    if not db.is_file(): return []
    c = sqlite3.connect(str(db)); c.row_factory = sqlite3.Row
    try: return [dict(r) for r in c.execute("select question_raw,state,error_code,error_message_masked,result_ref from commerce_tasks")]
    except sqlite3.OperationalError: return []
    finally: c.close()
def new_live(tag):
    d = LIVE / tag
    if d.exists(): shutil.rmtree(d)             # only my own case dir (created by this script); never a global scratch cleanup
    (d / "conversations").mkdir(parents=True); (d / "_runtime").mkdir(parents=True)
    return d
PY = sys.executable; ENV = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
def run_cli(args, cwd=None):
    r = subprocess.run([PY, "-B", str(REPO / "ops/unified/default_bundle_cutover.py")] + args, cwd=str(cwd or CF), env=ENV, capture_output=True, text=True, timeout=60, encoding="utf-8")
    return {"rc": r.returncode, "out": r.stdout.strip()[-500:], "err": r.stderr.strip()[-300:]}
SCOPE_GRANT = REPO / "docs/implementation/runtime/MC-07F_revision3_scope_and_ownership.json"; SCOPE_SHA = sha(SCOPE_GRANT)
def cand_cfg(path, activation="inactive", grant=None, grant_kind=None):
    cfg = json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8"))
    cfg["activation"] = activation; cfg["root_grant"] = grant; cfg["grant_kind"] = grant_kind
    Path(path).parent.mkdir(parents=True, exist_ok=True); Path(path).write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"); return Path(path)
def alias_rows(rt_dir):
    db = Path(rt_dir) / "unified_thread_alias.sqlite"
    if not db.is_file(): return {}
    c = sqlite3.connect(str(db)); r = {a: b for a, b in c.execute("select thread_id, conversation_id from thread_alias")}; c.close(); return r

# ---------------------------------------------------------------- 1. F-B4r: non-empty old alias (5) → v1 kept + lineage v2 → candidate → REAL API new threads → 514
def case_lineage():
    res = {}; lv = new_live("lineage"); conv_root = lv / "conversations"; rt_dir = lv / "_runtime"
    os.environ.pop(P.ENV_SELECT, None); install()
    rt = UR.UnifiedRuntime(conv_root, rt_dir, dispatcher_capacity=2)
    old = [rt.resolve_conversation(f"t-old-{i}")[0] for i in range(5)]              # 5 old aliases (simulates actual 5) + 1 legacy turn dir
    from services.knowledge_bundle_selector import pin_legacy_first
    lg = B.legacy_pin_from_disk(); pin_legacy_first(old[0], conv_root, pin={"namespace": "legacy", "dw": lg["dw"], "kb": lg["kb"], "index": lg["index"], "pinned_by_turn": 0})
    old_hist0 = (pin_legacy_first(old[0], conv_root, pin={"namespace": "legacy", "dw": lg["dw"], "kb": lg["kb"], "index": lg["index"], "pinned_by_turn": 0}).get("seq"), sha(conv_root / old[0] / "_system" / "commerce_tasks.sqlite"))
    res["inventory"] = run_cli(["inventory", "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)])
    v1 = rt_dir / "default_bundle_cutover.json"; v2 = rt_dir / B.LINEAGE_MARKER_NAME
    res["markers"] = {"v1_exists": v1.is_file(), "v2_exists": v2.is_file(), "v2_alias_lineage_n": len(json.loads(v2.read_text(encoding="utf-8"))["alias_lineage"]), "v2_v1_sha_ok": json.loads(v2.read_text(encoding="utf-8"))["v1_marker_sha256"] == sha(v1)}
    v1_sha0 = sha(v1)
    cfgp = cand_cfg(lv / "candidate_active.json", "inactive", None)
    res["activate"] = run_cli(["activate", "--root-grant", str(SCOPE_GRANT), "--expected-sha256", SCOPE_SHA, "--config", str(cfgp), "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)])
    cb = json.loads(cfgp.read_text(encoding="utf-8")); res["activated"] = {"grant_kind": cb.get("grant_kind"), "marker_path_is_v2": (cb.get("cutover_marker") or {}).get("path", "").endswith(B.LINEAGE_MARKER_NAME)}
    res["inventory_idempotent_v1_kept"] = (lambda r: (r, sha(v1) == v1_sha0))(run_cli(["inventory", "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)]))
    from fastapi import FastAPI; from fastapi.testclient import TestClient; import unified_router as URt
    app = FastAPI(); app.include_router(URt.router); URt._runtime = lambda: rt; cl = TestClient(app)
    real_rof = ME.readonly_factory
    def spy_rof(*a, **k):
        with LOCK: C["factory"] += 1
        return real_rof(*a, **k)
    def call(q, tid):
        with mock.patch.object(ME, "readonly_factory", spy_rof):
            r = cl.post("/api/unified/ask", json={"query": q, "thread_id": tid, "capability": "auto", "timeout_s": 150}); b = r.json()
        rep = json.loads(Path(b["result_ref"]).read_text(encoding="utf-8")) if b.get("result_ref") else None
        return {"state": b.get("state"), "error": b.get("error"), "error_code": b.get("error_code"), "ns": (b.get("bundle") or {}).get("namespace"), "rows": len(rows_of(b)),
                "pin_sha": ((b.get("bundle") or {}).get("pin_sha256") or "")[:12], "dv_eq_514": (((rep or {}).get("metric_surface") or {}).get("parent") or {}).get("data_version", "").startswith("514423")}
    with mock.patch.dict(os.environ, {P.ENV_SELECT: str(cfgp)}):
        res["new_t1_turn1"] = call("M02 2018-06", "t-new-1")
        res["new_t1_turn2"] = call("M02 2018-07", "t-new-1")                            # same thread next turn: same pin (seq unchanged)
        res["new_t2"] = call("M01 2018-06", "t-new-2"); res["new_t3"] = call("M16 2018-06", "t-new-3")   # consecutive new threads
        res["old_thread"] = call("2018-06 商品销售额", "t-old-0")                       # old thread keeps legacy chain (legacy phrase)
        res["old_thread_explicit_M"] = call("M01 2018-06", "t-old-1")                   # explicit Mxx on old (unpinned) thread → legacy first pin then B2 refusal (no silent 514)
        conv_old, _ = rt.resolve_conversation("t-old-0"); conv_n1, _ = rt.resolve_conversation("t-new-1")
        from services.knowledge_bundle_selector import read_pin
        rp_old = read_pin(conv_old, conv_root); rp_n1 = read_pin(conv_n1, conv_root)
        def ns_of(rp): return ((rp or {}).get("pin") or {}).get("namespace") or (rp or {}).get("namespace")
        res["old_thread_pin"] = {"ns": ns_of(rp_old), "dw": ((rp_old or {}).get("pin") or {}).get("dw", {}).get("data_version", "")[:12], "keys": sorted((rp_old or {}).keys())[:8]}
        res["alias_rows_after"] = len(alias_rows(rt_dir)); res["old_alias_mappings_kept"] = all(alias_rows(rt_dir).get(f"t-old-{i}") == old[i] for i in range(5))
        # tamper negatives — BEFORE writes, no new conv dir
        v2b = v2.read_text(); n0 = len(list(conv_root.glob("conv_*")))
        def attempt(tag, mutate):
            mutate(); cid = "conv_" + tag * 16
            try: B.resolve_turn_snapshot(cid, conv_root, requested=None, default_policy=True); r = {"returned": True}
            except B.BundleNotReady as e: r = {"refused": e.code}
            r["dir_created"] = (conv_root / cid).exists(); res[f"tamper_{tag}"] = r; v2.write_text(v2b)
        lin = json.loads(v2b)
        attempt("aa", lambda: v2.write_text(json.dumps({**lin, "conversations_root": "C:/wrong"})))
        attempt("bb", lambda: v2.write_text(json.dumps({**lin, "alias_lineage": {**lin["alias_lineage"], "t-old-0": "conv_" + "99" * 16}})))
        attempt("cc", lambda: v2.write_text(json.dumps({**lin, "alias_lineage": {k: v for k, v in lin["alias_lineage"].items() if k != "t-old-3"}})))
        attempt("dd", lambda: v2.write_text(v2b + " "))
        # live old mapping tampered in alias db (not marker) → detected
        c = sqlite3.connect(str(rt_dir / "unified_thread_alias.sqlite")); keep = c.execute("select conversation_id from thread_alias where thread_id='t-old-2'").fetchone()[0]
        c.execute("update thread_alias set conversation_id='conv_" + "77" * 16 + "' where thread_id='t-old-2'"); c.commit(); c.close()
        try: B.resolve_turn_snapshot("conv_" + "ee" * 16, conv_root, requested=None, default_policy=True); res["live_alias_tamper"] = {"returned": True}
        except B.BundleNotReady as e: res["live_alias_tamper"] = {"refused": e.code}
        c = sqlite3.connect(str(rt_dir / "unified_thread_alias.sqlite")); c.execute("update thread_alias set conversation_id=? where thread_id='t-old-2'", (keep,)); c.commit(); c.close()
        # v2 missing (active) → refuse; v1 alone insufficient
        v2.unlink()
        try: B.resolve_turn_snapshot("conv_" + "ff" * 16, conv_root, requested=None, default_policy=True); res["v2_missing"] = {"returned": True}
        except B.BundleNotReady as e: res["v2_missing"] = {"refused": e.code}
        v2.write_text(v2b); res["no_dirs_created_by_negatives"] = len(list(conv_root.glob("conv_*"))) == n0
        # restart: new runtime on same roots → same thread recovers kb514 pin; new thread → kb514; old thread legacy pin unchanged
        rt2 = UR.UnifiedRuntime(conv_root, rt_dir, dispatcher_capacity=2); URt._runtime = lambda: rt2
        c2 = read_pin(conv_n1, conv_root); res["restart"] = {"same_thread_pin_ns": ns_of(c2), "seq": (c2 or {}).get("seq"), "old_thread_pin_ns": ns_of(read_pin(conv_old, conv_root)), "old_thread_pin_sha_same": ((read_pin(conv_old, conv_root) or {}).get("pin_sha256") or "")[:12] == ((rp_old or {}).get("pin_sha256") or "")[:12]}
        res["restart_new_thread"] = call("M04 2018-06", "t-new-4")
        res["old_hist_unchanged"] = (read_pin(old[0], conv_root) or {}).get("seq") == old_hist0[0]
        res["recover"] = run_cli(["recover", "--config", str(cfgp), "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)])
        res["recover_pins_unchanged"] = (read_pin(conv_n1, conv_root) or {}).get("seq") == c2.get("seq") and json.loads(cfgp.read_text(encoding="utf-8")).get("activation") == "inactive"
    # wrong runtime_dir param (inside repo, not the marker's _runtime) while config still ACTIVE: lineage marker is looked up under THAT root's _runtime → clean refusal; the real v2 under the correct _runtime is never borrowed
    cfgp2 = cand_cfg(lv / "candidate_active2.json", "active", {"path": str(SCOPE_GRANT.relative_to(REPO)).replace("\\", "/"), "sha256": SCOPE_SHA}, "candidate")
    cb2 = json.loads(cfgp2.read_text(encoding="utf-8")); cb2["cutover_marker"] = {"path": str(v2.relative_to(REPO)).replace("\\", "/"), "sha256": sha(v2)}; cfgp2.write_text(json.dumps(cb2, ensure_ascii=False, indent=2), encoding="utf-8")
    r_wrong = run_cli(["dry-run", "--conversations-root", str(conv_root), "--runtime-dir", str(lv / "other_runtime"), "--config", str(cfgp2)])
    res["wrong_runtime_dir_dry_run"] = r_wrong
    with mock.patch.dict(os.environ, {P.ENV_SELECT: str(cfgp2)}):
        try: B.resolve_turn_snapshot("conv_" + "ab" * 16, Path(conv_root), requested=None, default_policy=True); rw = {"returned": True}
        except B.BundleNotReady as e: rw = {"refused": e.code}
    res["wrong_runtime_dir_runtime_refusal"] = rw
    res["wrong_runtime_dir_clean_refusal_ok"] = rw.get("refused") == "CUTOVER_LINEAGE_MARKER_MISSING" and '"ok": false' in r_wrong["out"] and "LINEAGE_MARKER_MISSING" in r_wrong["out"] and not (lv / "other_runtime" / B.LINEAGE_MARKER_NAME).exists()
    uninstall()
    res["counts"] = counts()
    def ns_of(rp): return ((rp or {}).get("pin") or (rp or {}).get("snapshot", {}).get("pin") or {}).get("namespace") or (rp or {}).get("namespace")
    res["FB4R_CLOSED"] = all(res[k]["ns"] == "kb514" and res[k]["rows"] > 0 for k in ("new_t1_turn1", "new_t2", "new_t3", "restart_new_thread")) and res["new_t1_turn2"]["ns"] == "kb514" \
        and res["new_t1_turn1"]["pin_sha"] == res["new_t1_turn2"]["pin_sha"] and res["old_thread"]["ns"] == "legacy" and res["old_thread"]["pin_sha"].startswith("4350b2c8") \
        and res["old_thread_explicit_M"]["ns"] == "legacy" and res["old_thread_explicit_M"]["rows"] == 0 and res["old_alias_mappings_kept"] and res["markers"]["v1_exists"] and res["markers"]["v2_alias_lineage_n"] == 5 \
        and res["inventory_idempotent_v1_kept"][1] and all(res[f"tamper_{t}"].get("refused") and not res[f"tamper_{t}"]["dir_created"] for t in ("aa", "bb", "cc", "dd")) \
        and res["live_alias_tamper"].get("refused") == "CUTOVER_LINEAGE_ALIAS_MAPPING_CHANGED" and res["v2_missing"].get("refused") == "CUTOVER_LINEAGE_MARKER_MISSING" \
        and res["restart"]["same_thread_pin_ns"] == "kb514" and res["restart"]["old_thread_pin_ns"] == "legacy" and res["restart"]["old_thread_pin_sha_same"] and res["recover_pins_unchanged"] and res["wrong_runtime_dir_clean_refusal_ok"]
    return res

# ---------------------------------------------------------------- 2. legacy native direct hits via real task boundary
LEGACY_PHRASES = ["2018-06 商品销售额", "2018年6月 客单价", "2018-06 aov_month", "2018-06 订单数", "2018-06 差评率", "2018-06 物流超时率", "2018-06 取消率"]
def case_legacy_native():
    res = {"classify": {}}; root = Path(tempfile.mkdtemp(prefix="nat_", dir=str(TMP))); conv_root = root / "conversations"; ns = KB._NS(root / "ns"); rt = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
    for q in LEGACY_PHRASES + ["M01 2018-06", "M17 2018-06 差评率"]: res["classify"][q] = {"legacy_owner": ME.classify(q, owner_namespace="legacy"), "kb514_owner": ME.classify(q, owner_namespace="kb514"), "no_owner": ME.classify(q)}
    from services.knowledge_bundle_selector import pin_legacy_first
    lg = B.legacy_pin_from_disk(); conv_l = "conv_" + "bb" * 16
    pin_legacy_first(conv_l, conv_root, pin={"namespace": "legacy", "dw": lg["dw"], "kb": lg["kb"], "index": lg["index"], "pinned_by_turn": 0})
    c = sqlite3.connect(str(rt._alias_db)); c.execute("INSERT OR REPLACE INTO thread_alias(thread_id,conversation_id) VALUES(?,?)", ("t-leg", conv_l)); c.commit(); c.close()
    real_rof = ME.readonly_factory
    def spy_rof(*a, **k):
        with LOCK: C["factory"] += 1
        return real_rof(*a, **k)
    install()
    res["legacy_tasks"] = {}
    for q in LEGACY_PHRASES + ["M01 2018-06"]:
        with mock.patch.object(ME, "readonly_factory", spy_rof): o = rt.ask(q, thread_id="t-leg", capability="commerce", deadline_seconds=150)
        rows = [r for r in task_rows(conv_root, conv_l) if r.get("question_raw") == q]
        res["legacy_tasks"][q] = {"state": o.get("state"), "action": o.get("action"), "ns": (o.get("bundle") or {}).get("namespace"), "tasks": trunc([(r.get("state"), r.get("error_code"), (r.get("error_message_masked") or "")[:70]) for r in rows])}
    res["legacy_no_mismatch"] = all(not any(r[1] == "BundleNotReady" and "DW_OWNER_MISMATCH" in r[2] for r in v["tasks"]) for q, v in res["legacy_tasks"].items() if q != "M01 2018-06")
    # legacy chain reached = the legacy production chain ran to its planner decision (bounded stub → MODEL_DRAFT_INVALID or decision_status=failed), not the metric chain
    res["legacy_chain_reached"] = all(any(r[0] == "failed" and (r[1] == "MODEL_DRAFT_INVALID" or (r[1] == "TASK_FAILED" and "decision_status=failed" in r[2])) for r in v["tasks"]) for q, v in res["legacy_tasks"].items() if q != "M01 2018-06")
    res["legacy_action_all_commerce_legacy_ns"] = all(v["action"] == "commerce" and v["ns"] == "legacy" for q, v in res["legacy_tasks"].items() if q != "M01 2018-06")
    res["explicit_M01_legacy_refused_B2"] = any(r[1] == "BundleNotReady" for r in res["legacy_tasks"]["M01 2018-06"]["tasks"])
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
        def run(q, tid):
            cv, _ = rt.resolve_conversation(tid); sk = B.pin_kb514_for_conversation(cv, conv_root); B.knowledge_for_snapshot(sk)
            with mock.patch.object(ME, "readonly_factory", spy_rof): oq = rt.ask(q, thread_id=tid, capability="commerce", deadline_seconds=150)
            rep = json.loads(Path(oq["result_ref"]).read_text(encoding="utf-8")) if oq.get("result_ref") else None; ms = (rep or {}).get("metric_surface") or {}
            return {"state": oq.get("state"), "ns": (oq.get("bundle") or {}).get("namespace"), "rows": len(rows_of(oq)), "metric_code": ms.get("metric_code"), "dv_eq": (ms.get("parent") or {}).get("data_version") == sk.pin["dw"]["data_version"],
                    "tasks": trunc([(r.get("state"), r.get("error_code")) for r in task_rows(conv_root, cv) if r.get("question_raw") == q])}
        res["kb514_alias_M01"] = run("2018-06 商品销售额", "t-k1"); res["kb514_alias_M04"] = run("2018年6月 客单价", "t-k2"); res["kb514_explicit_M17"] = run("M17 2018-06 差评率", "t-k3")
        res["kb514_day_window"] = run("2018-06-10至2018-06-12商品销售额", "t-k4"); res["kb514_two_months"] = run("2018-05和2018-06 商品销售额", "t-k5"); res["kb514_multi_code"] = run("M01 M02 2018-06 商品销售额", "t-k6")
        res["kb514_forbidden_sql"] = run("2018-06 商品销售额 sql=SELECT 1", "t-k7")
    uninstall()
    res["counts"] = counts()
    res["LEGACY_NATIVE_CLOSED"] = res["legacy_no_mismatch"] and res["legacy_chain_reached"] and res["legacy_action_all_commerce_legacy_ns"] and res["explicit_M01_legacy_refused_B2"] and res["kb514_alias_M01"]["metric_code"] == "M01" and res["kb514_alias_M04"]["metric_code"] == "M04" \
        and res["kb514_explicit_M17"]["metric_code"] == "M17" and res["kb514_day_window"]["metric_code"] != "M01" and res["kb514_two_months"]["metric_code"] != "M01" \
        and res["kb514_multi_code"]["metric_code"] not in ("M01", "M02") and res["kb514_forbidden_sql"]["state"] != "succeeded" \
        and all(res["classify"][q]["legacy_owner"] == "legacy" for q in LEGACY_PHRASES) and res["classify"]["M01 2018-06"]["legacy_owner"] == "metric"
    return res

# ---------------------------------------------------------------- 3. final registry schema (fixture registry in scratch; real registry absent)
def case_final_registry():
    res = {}; lv = new_live("final"); fdir = lv / "forged"; fdir.mkdir()
    def w(name, body):
        p = fdir / name; p.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8"); return p
    scope_body = json.loads(SCOPE_GRANT.read_text(encoding="utf-8"))
    bindings10 = {s: sha(REPO / s) for s in P.REQUIRED_FINAL_SOURCE_BINDINGS}
    review_file = w("fake_review.json", {"stage": "MC-07F/revision3", "review_id": "MC-07F-review-3", "verdict": "pass", "note": "FORGED reviewer fixture — not a real review"})
    def final_body(**over):
        b = {"stage": "MC-07F", "authority": "root", "grant_kind": "final_default_adoption", "producer_session": P.PRODUCER_SESSION, "producer_expected_actual_turn": 19, "immutable_source_witnesses": dict(scope_body["immutable_source_witnesses"]),
             "verdict": "pass", "default_activation": True, "allow_final_root_activation": True, "final_tuple": P.adopted_tuple(), "final_source_bindings": dict(bindings10),
             "independent_review": {"path": str(review_file.relative_to(REPO)).replace("\\", "/"), "sha256": sha(review_file)}, "scope": {"path": "docs/implementation/runtime/MC-07F_revision3_scope_and_ownership.json", "sha256": SCOPE_SHA}}
        b.update(over); return b
    def reg(entries, name="fixture_registry.json"):
        p = lv / name; p.write_text(json.dumps({"fixture": True, "approvals": entries}, ensure_ascii=False, indent=1), encoding="utf-8"); return p
    def rel(p): return str(Path(p).resolve().relative_to(REPO)).replace("\\", "/")
    def entry_for(gp, bindings=None, verdict="pass"):
        return {"verdict": verdict, "grant": {"path": rel(gp), "sha256": sha(gp)}, "bindings": bindings or {"scope": {"sha256": SCOPE_SHA}, "review": {"sha256": sha(review_file)}, "tuple": P.adopted_tuple(), "sources": dict(bindings10)}}
    def vg(gp, kind="final_default_adoption", registry=None):
        try: i = P.validate_grant(gp, sha(gp), require_kind=kind, registry_path=registry); return "ACCEPTED " + i["kind"]
        except P.PolicyRefused as e: return f"refused {e.code}"
    # negatives (no registry file at all, as in production now)
    g_ok = w("final_ok.json", final_body()); res["prod_registry_missing"] = vg(g_ok)
    res["verdict_refused"] = vg(w("final_refused.json", final_body(verdict="refused")))
    one_src = dict(bindings10); one_src.pop("services/unified_runtime.py"); res["one_source_missing"] = vg(w("final_one_src.json", final_body(final_source_bindings=one_src)))
    wrong_src = dict(bindings10); wrong_src["services/unified_runtime.py"] = "0" * 64; res["wrong_source_sha"] = vg(w("final_wrong_src.json", final_body(final_source_bindings=wrong_src)))
    res["fake_review_sha"] = vg(w("final_bad_review.json", final_body(independent_review={"path": rel(review_file), "sha256": "0" * 64})))
    res["scope_mismatch"] = vg(w("final_bad_scope.json", final_body(scope={"path": "docs/implementation/runtime/MC-07F_revision3_scope_and_ownership.json", "sha256": "0" * 64})))
    res["candidate_as_final"] = vg(SCOPE_GRANT, kind="final_default_adoption")
    # fixture registry (declared mock boundary) — only here can final pass
    ok_reg = reg([entry_for(g_ok)]); res["fixture_registered_ok"] = vg(g_ok, registry=ok_reg)
    res["fixture_unregistered"] = vg(w("final_ok2.json", final_body()), registry=ok_reg)                       # identical body, different file → not registered (canonical path)
    res["fixture_registered_but_wrong_sources"] = (lambda gp: vg(gp, registry=reg([entry_for(gp, bindings={"scope": {"sha256": SCOPE_SHA}, "review": {"sha256": sha(review_file)}, "tuple": P.adopted_tuple(), "sources": dict(one_src)})], "reg_bad_sources.json")))(w("final_ok3.json", final_body()))
    res["fixture_registered_but_wrong_tuple"] = (lambda gp: vg(gp, registry=reg([entry_for(gp, bindings={"scope": {"sha256": SCOPE_SHA}, "review": {"sha256": sha(review_file)}, "tuple": {**P.adopted_tuple(), "dw": {}}, "sources": dict(bindings10)})], "reg_bad_tuple.json")))(w("final_ok4.json", final_body()))
    res["fixture_registered_verdict_fail"] = (lambda gp: vg(gp, registry=reg([entry_for(gp, verdict="fail")], "reg_verdict_fail.json")))(w("final_ok5.json", final_body()))
    # status(): real registry absent → never root_approved even with a fully bound final in an active config
    cfgp = cand_cfg(lv / "cfg_final_prod.json", "active", {"path": rel(g_ok), "sha256": sha(g_ok)}, "final")
    with mock.patch.dict(os.environ, {P.ENV_SELECT: str(cfgp)}):
        try: st = P.status(); res["status_prod_registry_missing"] = {k: st.get(k) for k in ("default_active_for_new_conversations", "default_activation_root_approved", "candidate_qualification", "local_default_metric_coverage")}
        except P.PolicyRefused as e: res["status_prod_registry_missing"] = f"refused {e.code}"
    # status() with fixture registry injected (status() does not take registry_path → production path only; emulate via ROOT_APPROVAL_REGISTRY patch = fixture boundary)
    with mock.patch.dict(os.environ, {P.ENV_SELECT: str(cfgp)}), mock.patch.object(P, "ROOT_APPROVAL_REGISTRY", ok_reg):
        try: st2 = P.status(); res["status_fixture_registry"] = {k: st2.get(k) for k in ("default_activation_root_approved", "candidate_qualification", "local_default_metric_coverage")}
        except P.PolicyRefused as e: res["status_fixture_registry"] = f"refused {e.code}"
    # CLI --final with full forged final and NO registry → refused, no write
    roots = lv / "roots"; (roots / "conversations").mkdir(parents=True); (roots / "_runtime").mkdir()
    run_cli(["inventory", "--conversations-root", str(roots / "conversations"), "--runtime-dir", str(roots / "_runtime")])
    c2 = cand_cfg(lv / "cli_final.json", "inactive", None)
    res["cli_activate_final_no_registry"] = run_cli(["activate", "--final", "--root-grant", str(g_ok), "--expected-sha256", sha(g_ok), "--config", str(c2), "--conversations-root", str(roots / "conversations"), "--runtime-dir", str(roots / "_runtime")])
    res["cli_final_activation_after"] = json.loads(c2.read_text(encoding="utf-8")).get("activation")
    res["candidate_scope_still_works"] = (lambda c3: (run_cli(["activate", "--root-grant", str(SCOPE_GRANT), "--expected-sha256", SCOPE_SHA, "--config", str(c3), "--conversations-root", str(roots / "conversations"), "--runtime-dir", str(roots / "_runtime")]), json.loads(c3.read_text(encoding="utf-8")).get("grant_kind")))(cand_cfg(lv / "cli_cand.json", "inactive", None))[1]
    res["prod_files_absent"] = {"registry": not (REPO / "docs/implementation/runtime/MC-07F_root_approval_registry.json").exists(), "final": not P.FINAL_ADOPTION_PATH.exists()}
    res["repo_config_activation"] = json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8")).get("activation")
    spm = res["status_prod_registry_missing"]
    res["status_prod_registry_missing_ok"] = (isinstance(spm, str) and "GRANT_FINAL_NOT_REGISTERED" in spm) or (isinstance(spm, dict) and spm.get("default_activation_root_approved") is False and spm.get("candidate_qualification") != "final")
    res["FINAL_CLOSED"] = all(str(res[k]).startswith("refused") for k in ("prod_registry_missing", "verdict_refused", "one_source_missing", "wrong_source_sha", "fake_review_sha", "scope_mismatch", "candidate_as_final", "fixture_unregistered", "fixture_registered_but_wrong_sources", "fixture_registered_but_wrong_tuple", "fixture_registered_verdict_fail")) \
        and res["fixture_registered_ok"] == "ACCEPTED final" and res["status_prod_registry_missing_ok"] \
        and res["cli_final_activation_after"] == "inactive" and res["cli_activate_final_no_registry"]["rc"] != 0 and res["candidate_scope_still_works"] == "candidate" and all(res["prod_files_absent"].values()) and res["repo_config_activation"] == "inactive"
    return res

# ---------------------------------------------------------------- 4. CAS strict 2-process + lock recovery (pid-aware, constructed mtime, read-only pid probe)
def _child_run(args, timeout=30):
    r = subprocess.run([PY, "-B", __file__, "__child__"] + args, capture_output=True, text=True, env=ENV, timeout=timeout, encoding="utf-8")
    return [l for l in (r.stdout or "").splitlines() if l.startswith("{")], (r.stderr or "").strip()[-200:]
def case_cas():
    res = {}; lv = new_live("cas"); spec = iu.spec_from_file_location("cli_cas3", REPO / "ops/unified/default_bundle_cutover.py"); cli = iu.module_from_spec(spec); spec.loader.exec_module(cli)
    cfgp = cand_cfg(lv / "cas.json", "inactive", None); exp = sha(cfgp)
    pa = subprocess.Popen([PY, "-B", __file__, "__child__", "A", str(cfgp), exp, "hold"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV)
    hm = lv / f"{cfgp.name}.A.holding"; t0 = time.time()
    while not hm.exists() and time.time() - t0 < 20: time.sleep(0.05)
    res["A_holding"] = hm.exists(); res["B_during_hold"] = _child_run(["B", str(cfgp), exp, "none"], timeout=30)
    try: oa, ea = pa.communicate(timeout=30)
    except subprocess.TimeoutExpired: pa.kill(); oa, ea = "", "TIMEOUT"
    hm.unlink(missing_ok=True); res["A"] = [l for l in (oa or "").splitlines() if l.startswith("{")]; res["A_err"] = (ea or "").strip()[-200:]
    res["s1_final"] = json.loads(cfgp.read_text(encoding="utf-8")).get("note"); res["s1_residue"] = {"tmp": sorted(p.name for p in lv.glob("cas.json*.tmp")), "lock": (lv / "cas.json.lock").exists()}
    cfg2 = cand_cfg(lv / "cas2.json", "inactive", None); exp2 = sha(cfg2)
    res["s2_B"] = _child_run(["B", str(cfg2), exp2, "none"]); res["s2_A_stale"] = _child_run(["A", str(cfg2), exp2, "none"]); res["s2_final"] = json.loads(cfg2.read_text(encoding="utf-8")).get("note")
    # lock recovery: old mtime + ALIVE holder (this process) → not stale; old mtime + DEAD pid → stale
    lock = lv / "cas2.json.lock"; cas = cli.ConfigCas(cfg2)
    lock.write_text(json.dumps({"pid": os.getpid(), "ts": time.time()}), encoding="utf-8"); old = time.time() - 3600; os.utime(lock, (old, old))
    res["old_mtime_alive_holder_not_stale"] = cas._stale() is False
    lock.write_text(json.dumps({"pid": 999999, "ts": time.time()}), encoding="utf-8"); os.utime(lock, (old, old))
    res["old_mtime_dead_holder_is_stale"] = cas._stale() is True
    lock.write_text("garbage", encoding="utf-8"); os.utime(lock, (old, old)); res["garbage_lock_only_after_2x"] = cas._stale() is True
    os.utime(lock, (time.time(), time.time())); lock.write_text(json.dumps({"pid": 999999}), encoding="utf-8"); res["fresh_lock_not_stale"] = cas._stale() is False
    lock.unlink()
    res["pid_probe_read_only"] = {"self_alive": cli.ConfigCas._pid_alive(os.getpid()) is True, "dead_pid_false": cli.ConfigCas._pid_alive(999999) is False}
    # recovery: holder dies holding the lock (child killed) → second process recovers after STALE_S; emulate stale age via utime (no 60 s wait)
    cfg3 = cand_cfg(lv / "cas3.json", "inactive", None); exp3 = sha(cfg3)
    pv = subprocess.Popen([PY, "-B", __file__, "__child__", "A", str(cfg3), exp3, "hold"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV)
    hm3 = lv / f"{cfgp.name}"; hm3 = lv / "cas3.json.A.holding"; t0 = time.time()
    while not hm3.exists() and time.time() - t0 < 20: time.sleep(0.05)
    pv.kill(); pv.wait(timeout=10); hm3.unlink(missing_ok=True)                     # holder dead, lock left behind
    lk3 = lv / "cas3.json.lock"; dead_pid = json.loads(lk3.read_text(encoding="utf-8"))["pid"]; os.utime(lk3, (time.time() - 3600, time.time() - 3600))
    res["dead_holder_recovered"] = {"lock_left": lk3.is_file(), "holder_pid_dead": not cli.ConfigCas._pid_alive(dead_pid), "B_after_recovery": _child_run(["B", str(cfg3), exp3, "none"]), "final": json.loads(cfg3.read_text(encoding="utf-8")).get("note"), "lock_after": lk3.exists()}
    def ok(s): return any('"ok": true' in l for l in s)
    def refused(s): return any('"ok": false' in l and "CONFIG_CAS_FAILED" in l for l in s)
    res["CAS_CLOSED"] = res["A_holding"] and ok(res["A"]) and refused(res["B_during_hold"][0]) and res["s1_final"] == "written by A" and not res["s1_residue"]["tmp"] and not res["s1_residue"]["lock"] \
        and ok(res["s2_B"][0]) and refused(res["s2_A_stale"][0]) and res["s2_final"] == "written by B" and res["old_mtime_alive_holder_not_stale"] and res["old_mtime_dead_holder_is_stale"] \
        and res["fresh_lock_not_stale"] and res["pid_probe_read_only"]["self_alive"] and res["pid_probe_read_only"]["dead_pid_false"] and ok(res["dead_holder_recovered"]["B_after_recovery"][0]) \
        and res["dead_holder_recovered"]["final"] == "written by B" and not res["dead_holder_recovered"]["lock_after"]
    return res

# ---------------------------------------------------------------- 5. state: old store, v1 marker, config, registry absence, ledger
def case_state():
    res = {}; CP = CF / "out" / "copies"; CP.mkdir(parents=True, exist_ok=True)
    m = json.loads((REPO / "docs/implementation/runtime/MC-07F_development_state_before/manifest.json").read_text(encoding="utf-8"))
    rows = []
    for i, f in enumerate(m["files"]):
        live = REPO / f["path"]; arch = REPO / f["archive_path"]; dst = CP / f"{i:02d}_{arch.name}"; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(arch, dst)
        rows.append({"archive_ok": sha(arch) == f["sha256"], "live_eq": live.is_file() and sha(live) == f["sha256"], "copy_eq": sha(dst) == f["sha256"]})
    an = []
    for dst in sorted(CP.glob("*_*")):
        if dst.suffix not in (".sqlite", ".db"): continue
        c = sqlite3.connect(f"file:{dst.as_posix()}?mode=ro", uri=True); tabs = sorted(r[0] for r in c.execute("select name from sqlite_master where type='table'")); an.append({t: c.execute(f"select count(*) from {t}").fetchone()[0] for t in tabs}); c.close()
    res["old_store"] = {"files": len(rows), "archives_ok": sum(r["archive_ok"] for r in rows), "live_eq_recorded": sum(r["live_eq"] for r in rows), "copies_ok": sum(r["copy_eq"] for r in rows),
                        "turn_rows": sum(a.get("unified_turns", 0) for a in an), "alias_rows": sum(a.get("thread_alias", 0) for a in an), "bundle_records": sum(a.get("conversation_bundle", 0) for a in an)}
    mk = REPO / "output/unified/_runtime/default_bundle_cutover.json"; mj = json.loads(mk.read_text(encoding="utf-8"))
    res["frozen_v1"] = {"sha_prefix": sha(mk)[:12], "unchanged": sha(mk).startswith("fbd00b23"), "alias_convs": len(mj["alias_conversation_ids"]), "live_alias_eq": sha(REPO / "output/unified/_runtime/unified_thread_alias.sqlite") == mj["alias_db_sha256"],
                        "v2_in_real_runtime_exists": (REPO / "output/unified/_runtime" / B.LINEAGE_MARKER_NAME).exists()}
    res["repo_config"] = {k: v for k, v in json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8")).items() if k in ("activation", "root_grant", "cutover_marker", "grant_kind")}
    res["prod_files_absent"] = {"registry": not (REPO / "docs/implementation/runtime/MC-07F_root_approval_registry.json").exists(), "final": not P.FINAL_ADOPTION_PATH.exists()}
    st = P.status(); res["real_status"] = {k: st.get(k) for k in ("activation_flag", "default_tuple_ok", "readonly_ready", "default_active_for_new_conversations", "default_activation_root_approved", "candidate_qualification", "local_default_metric_coverage", "default_chat20_implemented")}
    try: res["r3_scope_is_candidate"] = P.validate_grant(SCOPE_GRANT, SCOPE_SHA, require_kind="candidate_execution_grant")["kind"]
    except P.PolicyRefused as e: res["r3_scope_is_candidate"] = f"refused {e.code}"
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(0.5); res["port_8774_listening"] = s.connect_ex(("127.0.0.1", 8774)) == 0; s.close()
    batch = REPO / "Temp/mc_author/MC-07F/revision3"; led = {}
    if batch.is_dir():
        for p in sorted(batch.rglob("*.json")):
            if p.is_file() and any(k in p.name for k in ("budget", "counter", "live_r3_result", "summary")):
                t = p.read_text(encoding="utf-8", errors="replace"); led[str(p.relative_to(batch)).replace("\\", "/")] = {"model_events": t.count('"kind": "model"'), "retrieve_events": t.count('"kind": "retrieve"'), "secret_hits": [w for w in ("password", "passwd", "api_key", "Bearer ", "sk-") if w in t]}
    res["author_r3_ledger"] = led
    return res

CASES = {"lineage": case_lineage, "legacy_native": case_legacy_native, "final_registry": case_final_registry, "cas": case_cas, "state": case_state}
if __name__ == "__main__" and not _CHILD:
    name = sys.argv[1]; r = CASES[name]()
    Path(sys.argv[2]).write_text(json.dumps(r, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("CASE", name, json.dumps({k: v for k, v in r.items() if k.endswith("_CLOSED")}, ensure_ascii=False))
    sys.exit(0)
