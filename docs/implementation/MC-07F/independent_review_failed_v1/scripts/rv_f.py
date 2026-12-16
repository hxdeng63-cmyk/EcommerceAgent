# -*- coding: utf-8 -*-
"""MC-07F reviewer probes. Usage: python -B rv_f.py <case> <out.json>
Cases: per_turn_verify | alias_parse | alias_e2e | grant | marker | cas_child | cas | warm_cache
Zero model/RF HTTP (transports stubbed+counted; httpx send guarded except where TestClient needed); real Doris read-only only where stated."""
import json, os, sys, threading, time, hashlib, sqlite3, subprocess
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock
REPO = Path(r"E:\python\code\MultiAgent")
CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_v1")
for p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if p not in sys.path: sys.path.insert(0, p)
OUT = CF / "out" / "runs"; OUT.mkdir(parents=True, exist_ok=True)
TMP = CF / "out" / "t"; TMP.mkdir(parents=True, exist_ok=True)
os.environ["TEMP"] = str(TMP); os.environ["TMP"] = str(TMP); os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
import tempfile; tempfile.tempdir = str(TMP)
import agent.unified.model as M
import services.commerce_knowledge as SCK
import services.commerce_knowledge_v2 as K2
import commerce_knowledge_release as CKR
import services.commerce_knowledge_release as SCKR
import httpx
LOCK = threading.Lock()
C = {"bpc": 0, "once": 0, "legacy_query": 0, "v2_query": 0, "rf": 0, "httpx_send": 0, "factory": 0, "unexpected": []}
_ORIG = {"bpc": M.bounded_post_chat, "once": M.BoundedChargedCommerceModel._call_once, "lq": SCK.CommerceKnowledge.query, "v2q": K2.CommerceKnowledgeV2.query, "send": httpx.Client.send}
def _bpc(*a, **k):
    with LOCK: C["bpc"] += 1; C["unexpected"].append("bounded_post_chat")
    return {"content": "stub", "ok": True, "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "model_returned": "local-stub", "request_count": 1}
def _once(self, *a, **k):
    with LOCK: C["once"] += 1; C["unexpected"].append("charged_call_once")
    return {"ok": True, "content": json.dumps({"plan": {"contract": "commerce_m5/query_plan@1", "chain": "unsupported", "intent": "unsupported"}}), "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "model": "local-stub", "status_code": 200}
def _send(*a, **k):
    with LOCK: C["httpx_send"] += 1; C["unexpected"].append("httpx_send")
    raise RuntimeError("OUTBOUND_BLOCKED_BY_REVIEWER")
def install(block_httpx=True):
    M.bounded_post_chat = _bpc; M.BoundedChargedCommerceModel._call_once = _once
    if block_httpx: httpx.Client.send = _send
def uninstall():
    M.bounded_post_chat = _ORIG["bpc"]; M.BoundedChargedCommerceModel._call_once = _ORIG["once"]; httpx.Client.send = _ORIG["send"]
def counts():
    with LOCK: return json.loads(json.dumps(C))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
import commerce_bundle_runtime as B
import commerce_default_bundle_policy as P
import unified_runtime as UR
import commerce_metric_entry as ME
import tests.test_commerce_knowledge_v2 as KB

def rows_of(b):
    cn = (b.get("guard") or {}).get("core_numbers"); return cn if isinstance(cn, list) else ((cn or {}).get("rows") or [])

# ------------------------------------------------------------------ 1. per-turn verify (concern F-PER-TURN-VERIFY)
def case_per_turn_verify():
    res = {}
    root = Path(tempfile.mkdtemp(prefix="ptv_", dir=str(TMP))); conv_root = root / "conversations"
    ns = KB._NS(root / "ns")
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
        conv = "conv_" + "aa" * 16
        snap = B.pin_kb514_for_conversation(conv, conv_root)
        g = ns.nd / "release" / "gate.json"; g0 = g.read_text()
        # control: old path (default_policy=False) with gate closed → refused
        d = json.loads(g0); d["state"] = "closed"; g.write_text(json.dumps(d))
        try: B.resolve_turn_snapshot(conv, conv_root, requested=None); res["control_old_path_gate_closed"] = "RETURNED (no refusal)"
        except B.BundleNotReady as e: res["control_old_path_gate_closed"] = f"refused {e.code}"
        # new default path (as ask() uses: default_policy=True, requested=None) with gate closed
        calls = {"verify": 0}
        orig_v = B.verify_kb514
        def spy_v(pin):
            calls["verify"] += 1; return orig_v(pin)
        with mock.patch.object(B, "verify_kb514", spy_v):
            try:
                s2 = B.resolve_turn_snapshot(conv, conv_root, requested=None, default_policy=True)
                res["default_path_gate_closed"] = {"returned_snapshot": True, "namespace": s2.namespace, "identity": s2.identity[:16], "verify_calls": calls["verify"]}
            except B.BundleNotReady as e:
                res["default_path_gate_closed"] = {"returned_snapshot": False, "code": e.code, "verify_calls": calls["verify"]}
        # manifest drift under default path
        g.write_text(g0)
        em = ns.nd / "bundles" / "commerce-kb-514-v1" / "entry_manifest.json"; em0 = em.read_bytes()
        em.write_bytes(em0.replace(b"metric", b"metriX", 1) if b"metric" in em0 else em0 + b" ")
        try:
            s3 = B.resolve_turn_snapshot(conv, conv_root, requested=None, default_policy=True); res["default_path_manifest_drift"] = {"returned_snapshot": True, "namespace": s3.namespace}
        except B.BundleNotReady as e: res["default_path_manifest_drift"] = {"returned_snapshot": False, "code": e.code}
        try: B.resolve_turn_snapshot(conv, conv_root, requested=None); res["control_old_path_manifest_drift"] = "RETURNED"
        except B.BundleNotReady as e: res["control_old_path_manifest_drift"] = f"refused {e.code}"
        em.write_bytes(em0)
        # namespace dir invalid under default path
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", root / "gone"):
            try: s4 = B.resolve_turn_snapshot(conv, conv_root, requested=None, default_policy=True); res["default_path_ns_invalid"] = {"returned_snapshot": True}
            except B.BundleNotReady as e: res["default_path_ns_invalid"] = {"returned_snapshot": False, "code": e.code}
            try: B.resolve_turn_snapshot(conv, conv_root, requested=None); res["control_old_path_ns_invalid"] = "RETURNED"
            except B.BundleNotReady as e: res["control_old_path_ns_invalid"] = f"refused {e.code}"
        # e2e through real ask(): gate closed, pinned kb514 conv, no requested → does SQL run / numbers publish? (real Doris, 1 query)
        d = json.loads(g0); d["state"] = "closed"; g.write_text(json.dumps(d))
        rt = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
        # bind a thread id to conv via alias db (as author probes do)
        conn = sqlite3.connect(str(rt._alias_db)); conn.execute("INSERT OR REPLACE INTO thread_alias(thread_id, conversation_id) VALUES(?,?)", ("t-ptv", conv)); conn.commit(); conn.close()
        real_rof = ME.readonly_factory
        def spy_rof(*a, **k):
            with LOCK: C["factory"] += 1
            return real_rof(*a, **k)
        install(block_httpx=False)
        with mock.patch.object(ME, "readonly_factory", spy_rof):
            o = rt.ask("M02 2018-06", thread_id="t-ptv", capability="commerce", deadline_seconds=150)
        uninstall()
        rep = json.loads(Path(o["result_ref"]).read_text(encoding="utf-8")) if o.get("result_ref") else None
        res["e2e_ask_gate_closed_no_requested"] = {"state": o.get("state"), "error": trunc(o.get("error")), "core_rows": len(rows_of(o)), "factory_built": counts()["factory"],
                                                    "report_parent_dv": (((rep or {}).get("metric_surface") or {}).get("parent") or {}).get("data_version", "")[:12], "bundle_ns": (o.get("bundle") or {}).get("namespace")}
        # control: same with requested="kb514" (old verify path) → refused before SQL
        C["factory"] = 0
        o2 = rt.ask("M02 2018-06", thread_id="t-ptv", capability="commerce", deadline_seconds=150, requested="kb514")
        res["e2e_ask_gate_closed_requested_kb514"] = {"error": o2.get("error"), "error_code": o2.get("error_code"), "factory_built": counts()["factory"]}
    res["BYPASS_confirmed"] = (res["default_path_gate_closed"].get("returned_snapshot") is True and res["default_path_gate_closed"].get("verify_calls") == 0
                               and res["e2e_ask_gate_closed_no_requested"]["state"] == "succeeded" and res["e2e_ask_gate_closed_no_requested"]["factory_built"] >= 1)
    return res

def trunc(o, n=160):
    if isinstance(o, dict): return {k: trunc(v, n) for k, v in o.items()}
    if isinstance(o, str) and len(o) > n: return o[:n] + "…"
    return o

# ------------------------------------------------------------------ 2. alias parse (concern F-ALIAS-AND-SEMANTICS)
def case_alias_parse():
    qs = ["2018-06 商品销售额", "2018年6月 客单价", "2018-06 差评率", "2018-06 订单数", "M17 2018-06 差评率", "M16 2018-06 差评率", "M01 M02 2018-06 商品销售额",
          "2018-06-10至2018-06-12商品销售额", "2018-05和2018-06 商品销售额", "2018-06 商品销售额 按月", "2018-06 商品销售额 group=category", "2018-06 商品销售额 sql=SELECT 1",
          "2018-06 商品销售额 db=commerce_dw", "2018-06 商品销售额 订单数", "2018年6月和7月比较", "2018-06 经营概况", "2018-06 商品销售额 环比", "2018-06 支付金额", "2018-06 取消率"]
    out = {}
    for q in qs:
        n = ME.normalize_metric_question(q)
        out[q] = {"normalized": (n or {}).get("question"), "code": (n or {}).get("code"), "group": (n or {}).get("group"), "classify": ME.classify(q)}
    return {"table": out,
            "explicit_M17_becomes_M16": out["M17 2018-06 差评率"]["code"] == "M16",
            "day_window_widened_to_month": out["2018-06-10至2018-06-12商品销售额"]["code"] == "M01" and out["2018-06-10至2018-06-12商品销售额"]["normalized"] == "M01 2018-06",
            "two_months_first_only": out["2018-05和2018-06 商品销售额"]["normalized"] == "M01 2018-05",
            "multi_code_collapsed": out["M01 M02 2018-06 商品销售额"]["code"] == "M01",
            "forbidden_sql_erased": out["2018-06 商品销售额 sql=SELECT 1"]["normalized"] == "M01 2018-06",
            "forbidden_db_erased": out["2018-06 商品销售额 db=commerce_dw"]["normalized"] == "M01 2018-06",
            "group_param_erased": out["2018-06 商品销售额 group=category"]["normalized"] == "M01 2018-06",
            "legacy_single_metric_now_metric": out["2018-06 商品销售额"]["classify"] == "metric"}

# ------------------------------------------------------------------ 3. alias e2e (real Doris; legacy regression + kb514 positives)
def case_alias_e2e():
    res = {}
    root = Path(tempfile.mkdtemp(prefix="alias_", dir=str(TMP))); conv_root = root / "conversations"
    ns = KB._NS(root / "ns"); rt = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
    legacy = B.legacy_pin_from_disk()
    # (a) legacy-pinned old conversation (as marker path would produce) + previously supported phrase
    conv_l = "conv_" + "bb" * 16
    from services.knowledge_bundle_selector import pin_legacy_first
    pin_legacy_first(conv_l, conv_root, pin={"namespace": "legacy", "dw": legacy["dw"], "kb": legacy["kb"], "index": legacy["index"], "pinned_by_turn": 0})
    conn = sqlite3.connect(str(rt._alias_db)); conn.execute("INSERT OR REPLACE INTO thread_alias(thread_id,conversation_id) VALUES(?,?)", ("t-leg", conv_l)); conn.commit(); conn.close()
    install(block_httpx=False); real_rof = ME.readonly_factory
    def spy_rof(*a, **k):
        with LOCK: C["factory"] += 1
        return real_rof(*a, **k)
    with mock.patch.object(ME, "readonly_factory", spy_rof):
        o = rt.ask("2018-06 商品销售额", thread_id="t-leg", capability="commerce", deadline_seconds=150)
    row = None
    db = conv_root / conv_l / "_system" / "commerce_tasks.sqlite"
    if db.is_file():
        c = sqlite3.connect(str(db)); c.row_factory = sqlite3.Row
        try: row = [dict(r) for r in c.execute("select question_raw,state,error_code,error_message_masked,result_ref from commerce_tasks")]
        finally: c.close()
    uninstall()
    res["legacy_pin_phrase"] = {"state": o.get("state"), "bundle_ns": (o.get("bundle") or {}).get("namespace"), "core_rows": len(rows_of(o)), "task_rows": trunc(row)}
    res["legacy_regression_confirmed"] = o.get("state") == "failed" and any((r.get("error_code") == "BundleNotReady") and "DW_OWNER_MISMATCH" in (r.get("error_message_masked") or "") for r in (row or []))
    # (b) kb514 pinned + alias positives and semantic attacks (real Doris)
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
        def run(q, tid):
            cv, _ = rt.resolve_conversation(tid); sk = B.pin_kb514_for_conversation(cv, conv_root); B.knowledge_for_snapshot(sk)
            install(block_httpx=False)
            with mock.patch.object(ME, "readonly_factory", spy_rof):
                oq = rt.ask(q, thread_id=tid, capability="commerce", deadline_seconds=150)
            uninstall()
            rep = json.loads(Path(oq["result_ref"]).read_text(encoding="utf-8")) if oq.get("result_ref") else None
            ms = (rep or {}).get("metric_surface") or {}
            return {"q": q, "state": oq.get("state"), "ns": (oq.get("bundle") or {}).get("namespace"), "rows": len(rows_of(oq)), "metric_code": ms.get("metric_code"), "metric_id": ms.get("metric_id"),
                    "window": ms.get("window"), "dv_eq_owner": (ms.get("parent") or {}).get("data_version") == sk.pin["dw"]["data_version"], "task_q": None, "error": trunc(oq.get("error"))}
        res["kb514_alias_M01"] = run("2018-06 商品销售额", "t-kb1")
        res["kb514_alias_M04"] = run("2018年6月 客单价", "t-kb2")
        res["kb514_explicit_M17_with_alias"] = run("M17 2018-06 差评率", "t-kb3")
        res["kb514_day_window"] = run("2018-06-10至2018-06-12商品销售额", "t-kb4")
        for k, tid in (("kb514_alias_M01", "t-kb1"), ("kb514_explicit_M17_with_alias", "t-kb3"), ("kb514_day_window", "t-kb4")):
            cv, _ = rt.resolve_conversation(tid); rws = None
            dbp = conv_root / cv / "_system" / "commerce_tasks.sqlite"
            if dbp.is_file():
                c = sqlite3.connect(str(dbp)); c.row_factory = sqlite3.Row
                try: rws = [dict(x) for x in c.execute("select question_raw,resolved_question from commerce_tasks")] if "resolved_question" in [x[1] for x in c.execute("pragma table_info(commerce_tasks)")] else [dict(x) for x in c.execute("select question_raw from commerce_tasks")]
                finally: c.close()
            res[k]["task_q"] = trunc(rws)
    res["explicit_M17_executed_as_M16"] = res["kb514_explicit_M17_with_alias"]["metric_code"] == "M16"
    res["day_window_executed_as_whole_month"] = res["kb514_day_window"]["metric_code"] == "M01" and (res["kb514_day_window"]["window"] or {}).get("start") == "2018-06-01"
    res["counts"] = counts()
    return res

# ------------------------------------------------------------------ 4. grant validation (concern F-GRANT-VALIDATION)
def _cand_cfg(dest: Path, activation="active", grant=None):
    cfg = json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8"))
    cfg["activation"] = activation; cfg["root_grant"] = grant
    dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"); return dest
def case_grant():
    res = {}
    root = Path(tempfile.mkdtemp(prefix="grant_", dir=str(TMP)))
    # 4a. load_policy accepts non-empty dict grant with fake sha / nonexistent path?
    for tag, grant in (("fake_sha_nonexistent_path", {"path": "docs/x/nope.json", "sha256": "nothex"}), ("empty_dict", {}), ("sha_only", {"sha256": "a" * 64}), ("path_only", {"path": "docs/x.json"})):
        p = _cand_cfg(root / f"cand_{tag}.json", "active", grant)
        try: P.load_policy(p); res[f"load_policy_{tag}"] = "ACCEPTED"
        except P.PolicyRefused as e: res[f"load_policy_{tag}"] = f"refused {e.code}"
    # 4b. status(): root_approved with a FORGED final adoption body (filename+sha only)? mirror REPO into C
    mirror = root / "mirror"; (mirror / "docs/implementation/runtime").mkdir(parents=True, exist_ok=True)
    (mirror / "config/bundle").mkdir(parents=True, exist_ok=True)
    import shutil
    shutil.copyfile(P.ADOPTED_BUNDLE, mirror / "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json")
    forged = mirror / "docs/implementation/runtime/MC-07F_final_default_adoption.json"
    forged.write_text(json.dumps({"stage": "MC-07F", "verdict": "refused", "note": "FORGED by reviewer negative probe — not an approval"}), encoding="utf-8")
    cfgp = _cand_cfg(mirror / "config/bundle/cand.json", "active", {"path": "docs/implementation/runtime/MC-07F_final_default_adoption.json", "sha256": sha(forged)})
    with mock.patch.object(P, "REPO", mirror), mock.patch.object(P, "DEFAULT_CONFIG", cfgp), mock.patch.object(P, "ADOPTED_BUNDLE", mirror / "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json"):
        try:
            st = P.status(); res["status_with_forged_refused_adoption"] = {k: st.get(k) for k in ("default_activation_root_approved", "candidate_qualification", "default_active_for_new_conversations")}
        except Exception as e:  # noqa: BLE001
            res["status_with_forged_refused_adoption"] = f"error {type(e).__name__}: {str(e)[:160]}"
    # 4c. real repo status (read-only): final adoption absent → not root approved
    st = P.status(); res["real_repo_status"] = {k: st.get(k) for k in ("activation_flag", "default_tuple_ok", "readonly_ready", "default_active_for_new_conversations", "default_activation_root_approved", "candidate_qualification", "default_chat20_implemented")}
    # 4d. CLI activate against a C config copy with a NON-approval repo JSON as grant (scope file) and a C marker
    cand = _cand_cfg(root / "cli" / "cand.json", "inactive", None)
    conv_root = root / "cli" / "conversations"; conv_root.mkdir(parents=True); (root / "cli" / "_runtime").mkdir()
    marker = root / "cli" / "_runtime" / "default_bundle_cutover.json"; marker.write_text(json.dumps({"marker_version": "default-bundle-cutover-v1", "conversation_ids": [], "alias_conversation_ids": []}), encoding="utf-8")
    cli = REPO / "ops/unified/default_bundle_cutover.py"; py = sys.executable
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    def run_cli(args):
        r = subprocess.run([py, "-B", str(cli)] + args, cwd=str(CF), env=env, capture_output=True, text=True, timeout=300)
        return {"rc": r.returncode, "out": r.stdout.strip()[-400:], "err": r.stderr.strip()[-300:]}
    scope = REPO / "docs/implementation/runtime/MC-07F_scope_and_ownership.json"
    res["cli_activate_with_scope_json_as_grant"] = run_cli(["activate", "--root-grant", str(scope), "--expected-sha256", sha(scope), "--config", str(cand), "--conversations-root", str(conv_root)])
    res["cli_resulting_config_activation"] = json.loads(cand.read_text(encoding="utf-8")).get("activation"); res["cli_resulting_grant"] = json.loads(cand.read_text(encoding="utf-8")).get("root_grant")
    cand2 = _cand_cfg(root / "cli" / "cand2.json", "inactive", None)
    res["cli_activate_wrong_sha"] = run_cli(["activate", "--root-grant", str(scope), "--expected-sha256", "0" * 64, "--config", str(cand2), "--conversations-root", str(conv_root)])
    res["cli_activate_dir_as_grant"] = run_cli(["activate", "--root-grant", str(REPO / "docs"), "--expected-sha256", "0" * 64, "--config", str(cand2), "--conversations-root", str(conv_root)])
    res["cli_activate_nonexistent_grant"] = run_cli(["activate", "--root-grant", str(REPO / "docs/nope.json"), "--expected-sha256", "0" * 64, "--config", str(cand2), "--conversations-root", str(conv_root)])
    res["cli_activate_grant_outside_repo"] = run_cli(["activate", "--root-grant", str(cfgp), "--expected-sha256", sha(cfgp), "--config", str(cand2), "--conversations-root", str(conv_root)])
    res["cli_activate_marker_missing"] = run_cli(["activate", "--root-grant", str(scope), "--expected-sha256", sha(scope), "--config", str(cand2), "--conversations-root", str(root / "cli" / "nomarker")])
    # repo config untouched
    res["repo_config_activation_after"] = json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8")).get("activation")
    return res

# ------------------------------------------------------------------ 5. marker binding (concern F-MARKER-LOSS-AND-BINDING) — real namespace (read-only verify), policy active via patched load_policy (disclosed)
def case_marker():
    res = {}
    root = Path(tempfile.mkdtemp(prefix="mark_", dir=str(TMP))); conv_root = root / "conversations"; conv_root.mkdir(); rt_dir = root / "_runtime"; rt_dir.mkdir()
    cand = _cand_cfg(root / "cand.json", "active", {"path": "docs/implementation/runtime/MC-07F_scope_and_ownership.json", "sha256": sha(REPO / "docs/implementation/runtime/MC-07F_scope_and_ownership.json")})
    loaded = P.load_policy(cand)
    def fake_load(config_path=None): return dict(loaded)
    # old unpinned conversation A listed in marker; B not listed (simulating marker loss later)
    marker = rt_dir / "default_bundle_cutover.json"
    marker.write_text(json.dumps({"marker_version": "default-bundle-cutover-v1", "conversation_ids": ["conv_" + "cc" * 16], "alias_conversation_ids": [], "conversations_root": "WRONG_ROOT", "alias_db_sha256": "WRONG"}), encoding="utf-8")
    with mock.patch.object(P, "load_policy", fake_load):
        sA = B.resolve_turn_snapshot("conv_" + "cc" * 16, conv_root, requested=None, default_policy=True)
        res["old_listed_unpinned"] = {"namespace": sA.namespace, "persisted": sA.persisted, "dw": sA.pin["dw"]["data_version"][:12], "marker_wrong_root_or_sha_checked": False}
        # marker disappears → an old unpinned conversation (not yet pinned) is treated as NEW → kb514 first pin (migration)
        marker.unlink()
        sB = B.resolve_turn_snapshot("conv_" + "dd" * 16, conv_root, requested=None, default_policy=True)
        res["old_unlisted_after_marker_loss"] = {"namespace": sB.namespace, "persisted": sB.persisted, "dw": sB.pin["dw"]["data_version"][:12]}
        # marker present but conversation_ids emptied (tamper) → same
        marker.write_text(json.dumps({"marker_version": "default-bundle-cutover-v1", "conversation_ids": [], "alias_conversation_ids": []}), encoding="utf-8")
        sC = B.resolve_turn_snapshot("conv_" + "ee" * 16, conv_root, requested=None, default_policy=True)
        res["old_unlisted_after_marker_tamper"] = {"namespace": sC.namespace, "dw": sC.pin["dw"]["data_version"][:12]}
        # config's cutover_marker sha not consumed: config says marker sha 0000 but resolution still works
        loaded2 = dict(loaded); loaded2["cutover_marker"] = {"path": "x", "sha256": "0" * 64}
        with mock.patch.object(P, "load_policy", lambda config_path=None: dict(loaded2)):
            sD = B.resolve_turn_snapshot("conv_" + "ff" * 16, conv_root, requested=None, default_policy=True)
        res["config_marker_sha_ignored"] = {"namespace": sD.namespace, "returned": True}
        # pinned conversations untouched by default policy
        sE = B.resolve_turn_snapshot("conv_" + "dd" * 16, conv_root, requested=None, default_policy=True)
        res["pinned_untouched_seq"] = {"namespace": sE.namespace, "seq": sE.seq, "identity_same": sE.identity == sB.identity}
    # legacy first pin writes only bundle/history (turns db untouched) — check tables
    c = sqlite3.connect(str(conv_root / ("conv_" + "cc" * 16) / "_system" / "unified_turns.sqlite")); tabs = sorted(r[0] for r in c.execute("select name from sqlite_master where type='table'")); c.close()
    res["legacy_first_pin_tables"] = tabs
    res["MIGRATION_ON_MARKER_LOSS_confirmed"] = res["old_unlisted_after_marker_loss"]["namespace"] == "kb514" and res["old_listed_unpinned"]["namespace"] == "legacy"
    return res

# ------------------------------------------------------------------ 6. CAS (concern F-CLI-CAS)
def case_cas_child():
    tag, cfgp, mode = sys.argv[2], Path(sys.argv[3]), sys.argv[4]
    sys.path.insert(0, str(REPO / "ops/unified")); sys.path.insert(0, str(REPO / "services")); sys.path.insert(0, str(REPO))
    import importlib.util as iu
    spec = iu.spec_from_file_location("cli_cas", REPO / "ops/unified/default_bundle_cutover.py"); cli = iu.module_from_spec(spec); spec.loader.exec_module(cli)
    exp = sys.argv[5]
    if mode == "slow":
        orig_sha = cli._sha
        def slow_sha(p):
            h = orig_sha(p); time.sleep(3.0); return h       # A: hash check passes, then pauses before write
        cli._sha = slow_sha
    try:
        r = cli._cas_write_config(cfgp, exp, lambda c: {**c, "note": f"written by {tag}"})
        print(json.dumps({"tag": tag, "result": r}))
    except SystemExit as e:
        print(json.dumps({"tag": tag, "cas_refused": str(e)[:200]}))
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"tag": tag, "error": f"{type(e).__name__}: {str(e)[:160]}"}))
def case_cas():
    root = Path(tempfile.mkdtemp(prefix="cas_", dir=str(TMP))); cfgp = _cand_cfg(root / "cas.json", "inactive", None)
    exp = sha(cfgp); py = sys.executable; env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    pa = subprocess.Popen([py, "-B", __file__, "cas_child", "A", str(cfgp), "slow", exp], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    time.sleep(1.0)
    pb = subprocess.run([py, "-B", __file__, "cas_child", "B", str(cfgp), "fast", exp], capture_output=True, text=True, env=env, timeout=60)
    out_a, _ = pa.communicate(timeout=60)
    final = json.loads(cfgp.read_text(encoding="utf-8")).get("note")
    res = {"A": out_a.strip()[-300:], "B": pb.stdout.strip()[-300:], "final_note": final, "tmp_left": cfgp.with_suffix(".json.tmp").exists()}
    res["both_reported_ok"] = ('"ok": true' in out_a) and ('"ok": true' in pb.stdout)
    res["lost_update"] = res["both_reported_ok"] and final == "written by A"       # B committed first, A overwrote without CAS refusal
    return res

# ------------------------------------------------------------------ 7. warm cache owner guard (F-WARM-CACHE-OWNER)
def case_warm_cache():
    import agent.unified.specialists as SP
    res = {}; root = Path(tempfile.mkdtemp(prefix="warm_", dir=str(TMP))); conv_root = root / "conversations"; conv_root.mkdir()
    ns = KB._NS(root / "ns")
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
        sk = B.pin_kb514_for_conversation("conv_" + "11" * 16, conv_root); kn_k = B.knowledge_for_snapshot(sk)
        sl_snap = B.BundleSnapshot(namespace="legacy", pin=B.legacy_pin_from_disk(), pin_sha256="4350b2c8263478f773de58225b5c3a4f4936230ddf9020579c3e83fd68c05a8c", seq=0, persisted=False)
        kn_l = B.knowledge_for_snapshot(sl_snap)
        B.TURN_SNAPSHOT.set(sk)
        try:
            try: SP._knowledge(sl_snap.identity); res["warm_foreign_legacy_identity_under_kb514"] = "ALLOWED"
            except Exception as e:  # noqa: BLE001
                res["warm_foreign_legacy_identity_under_kb514"] = f"refused {getattr(e, 'code', type(e).__name__)}"
            try: SP._knowledge(None); res["None_under_kb514"] = "ALLOWED"
            except Exception as e:  # noqa: BLE001
                res["None_under_kb514"] = f"refused {getattr(e, 'code', type(e).__name__)}"
            res["owner_identity_allowed"] = SP._knowledge(sk.identity) is kn_k
        finally: B.TURN_SNAPSHOT.set(sl_snap)
        try:
            try: SP._knowledge(sk.identity); res["warm_foreign_kb514_identity_under_legacy"] = "ALLOWED"
            except Exception as e:  # noqa: BLE001
                res["warm_foreign_kb514_identity_under_legacy"] = f"refused {getattr(e, 'code', type(e).__name__)}"
            res["None_under_legacy_ok"] = SP._knowledge(None) is not None
            res["legacy_identity_under_legacy_ok"] = SP._knowledge(sl_snap.identity) is kn_l
        finally: B.TURN_SNAPSHOT.set(None)
        res["registry_summary_static_no_query"] = "kb_version" in SP.registry_summary()
    res["pass"] = all(str(v).startswith("refused") for v in (res["warm_foreign_legacy_identity_under_kb514"], res["None_under_kb514"], res["warm_foreign_kb514_identity_under_legacy"])) and res["owner_identity_allowed"] and res["None_under_legacy_ok"]
    return res

CASES = {"per_turn_verify": case_per_turn_verify, "alias_parse": case_alias_parse, "alias_e2e": case_alias_e2e, "grant": case_grant, "marker": case_marker, "cas": case_cas, "warm_cache": case_warm_cache}
if __name__ == "__main__":
    name = sys.argv[1]
    if name == "cas_child": case_cas_child(); sys.exit(0)
    out = Path(sys.argv[2]); r = CASES[name]()
    r["_counts"] = counts()
    out.write_text(json.dumps(r, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("CASE", name, json.dumps({k: v for k, v in r.items() if k in ("BYPASS_confirmed", "legacy_regression_confirmed", "explicit_M17_executed_as_M16", "day_window_executed_as_whole_month", "MIGRATION_ON_MARKER_LOSS_confirmed", "lost_update", "pass")}, ensure_ascii=False))
