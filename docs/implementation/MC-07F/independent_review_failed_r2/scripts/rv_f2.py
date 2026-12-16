# -*- coding: utf-8 -*-
"""MC-07F r2 reviewer probes. Usage: python -B rv_f2.py <case> <out.json>   (cas_child: cas_child <tag> <cfg> <mode> <expected>)
Live scratch (approved, inside REPO): E:/python/code/MultiAgent/Temp/mc_root/MC07F_review2_live/<case>/…  — candidate config / roots / marker / forged-final negatives.
All results/logs → C mc07f_pro_review_r2. Zero model/RF HTTP (transports stubbed+counted). Real Doris read-only only where stated."""
import json, os, sys, threading, time, hashlib, sqlite3, subprocess, shutil, importlib.util as iu, io, contextlib
from pathlib import Path
from unittest import mock
REPO = Path(r"E:\python\code\MultiAgent")
CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_r2")
LIVE = REPO / "Temp/mc_root/MC07F_review2_live"
for p in (str(REPO), str(REPO / "services"), str(REPO / "api"), str(REPO / "ops/unified")):
    if p not in sys.path: sys.path.insert(0, p)
OUT = CF / "out" / "runs"; OUT.mkdir(parents=True, exist_ok=True)
TMP = CF / "out" / "t"; TMP.mkdir(parents=True, exist_ok=True)
os.environ["TEMP"] = str(TMP); os.environ["TMP"] = str(TMP); os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
import tempfile; tempfile.tempdir = str(TMP)
import agent.unified.model as M
import commerce_metric_entry as ME
import httpx
LOCK = threading.Lock(); C = {"bpc": 0, "once": 0, "factory": 0, "httpx_send": 0, "unexpected": []}
_ORIG = {"bpc": M.bounded_post_chat, "once": M.BoundedChargedCommerceModel._call_once, "send": httpx.Client.send}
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
def alias_bind(rt, tid, conv):
    c = sqlite3.connect(str(rt._alias_db)); c.execute("INSERT OR REPLACE INTO thread_alias(thread_id,conversation_id) VALUES(?,?)", (tid, conv)); c.commit(); c.close()
def task_rows(conv_root, conv):
    db = Path(conv_root) / conv / "_system" / "commerce_tasks.sqlite"
    if not db.is_file(): return []
    c = sqlite3.connect(str(db)); c.row_factory = sqlite3.Row
    try: return [dict(r) for r in c.execute("select question_raw,state,error_code,error_message_masked,result_ref,chain from commerce_tasks")]
    except sqlite3.OperationalError: return []
    finally: c.close()
def new_live(tag):
    d = LIVE / tag
    if d.exists(): shutil.rmtree(d)
    (d / "conversations").mkdir(parents=True); (d / "_runtime").mkdir(parents=True)
    return d
cli_spec = iu.spec_from_file_location("cli_f2", REPO / "ops/unified/default_bundle_cutover.py"); CLI = iu.module_from_spec(cli_spec); cli_spec.loader.exec_module(CLI)
PY = sys.executable; ENV = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
def run_cli(args, cwd=None):
    r = subprocess.run([PY, "-B", str(REPO / "ops/unified/default_bundle_cutover.py")] + args, cwd=str(cwd or CF), env=ENV, capture_output=True, text=True, timeout=300)
    return {"rc": r.returncode, "out": r.stdout.strip()[-500:], "err": r.stderr.strip()[-300:]}
SCOPE_GRANT = REPO / "docs/implementation/runtime/MC-07F_revision2_scope_and_ownership.json"; SCOPE_SHA = sha(SCOPE_GRANT)
def cand_cfg(path: Path, activation="inactive", grant=None, grant_kind=None):
    cfg = json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8"))
    cfg["activation"] = activation; cfg["root_grant"] = grant; cfg["grant_kind"] = grant_kind
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"); return path

# ---------------------------------------------------------------- F-B1 per-turn verify via the DEFAULT path
def case_fb1():
    res = {}; root = Path(tempfile.mkdtemp(prefix="fb1_", dir=str(TMP))); conv_root = root / "conversations"
    ns = KB._NS(root / "ns"); rt = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
        conv = "conv_" + "aa" * 16; snap = B.pin_kb514_for_conversation(conv, conv_root); B.knowledge_for_snapshot(snap); alias_bind(rt, "t-kb", conv)
        g = ns.nd / "release" / "gate.json"; g0 = g.read_text()
        calls = {"verify": 0}; orig_v = B.verify_kb514
        def spy_v(pin):
            calls["verify"] += 1; return orig_v(pin)
        def default_resolve():
            with mock.patch.object(B, "verify_kb514", spy_v):
                try: s = B.resolve_turn_snapshot(conv, conv_root, requested=None, default_policy=True); return {"returned": True, "ns": s.namespace}
                except B.BundleNotReady as e: return {"returned": False, "code": e.code}
        res["default_gate_open"] = default_resolve(); res["default_gate_open_verify_calls"] = calls["verify"]
        calls["verify"] = 0; d = json.loads(g0); d["state"] = "closed"; g.write_text(json.dumps(d)); res["default_gate_closed"] = default_resolve(); res["default_gate_closed_verify_calls"] = calls["verify"]
        g.write_text(g0); em = ns.nd / "bundles" / "commerce-kb-514-v1" / "entry_manifest.json"; em0 = em.read_bytes(); em.write_bytes(em0 + b" ")
        res["default_manifest_drift"] = default_resolve(); em.write_bytes(em0)
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", root / "gone"): res["default_ns_invalid"] = default_resolve()
        # real rt.ask default path under closed gate: 0 connection / 0 numbers / 0 model / 0 retrieve
        d = json.loads(g0); d["state"] = "closed"; g.write_text(json.dumps(d))
        real_rof = ME.readonly_factory
        def spy_rof(*a, **k):
            with LOCK: C["factory"] += 1
            return real_rof(*a, **k)
        C["factory"] = 0; C["unexpected"].clear()
        install(block_httpx=False)
        with mock.patch.object(ME, "readonly_factory", spy_rof): o = rt.ask("M02 2018-06", thread_id="t-kb", capability="commerce", deadline_seconds=150)
        uninstall()
        res["real_ask_gate_closed_default"] = {"error": o.get("error"), "error_code": o.get("error_code"), "factory_built": C["factory"], "result_ref": o.get("result_ref"), "core_rows": len(rows_of(o)), "metric_projection": o.get("metric_projection"), "unexpected": list(C["unexpected"])}
        # gate reopened → default path succeeds (real Doris, 1 query)
        g.write_text(g0); C["factory"] = 0
        install(block_httpx=False)
        with mock.patch.object(ME, "readonly_factory", spy_rof): o2 = rt.ask("M02 2018-06 r2ok", thread_id="t-kb", capability="commerce", deadline_seconds=150)
        uninstall()
        res["real_ask_gate_reopened_default"] = {"state": o2.get("state"), "core_rows": len(rows_of(o2)), "factory_built": C["factory"]}
        # legacy pinned conversation under bad new KB → stays legacy (not migrated, not refused by kb514 verify)
        from services.knowledge_bundle_selector import pin_legacy_first
        lg = B.legacy_pin_from_disk(); conv_l = "conv_" + "bb" * 16
        pin_legacy_first(conv_l, conv_root, pin={"namespace": "legacy", "dw": lg["dw"], "kb": lg["kb"], "index": lg["index"], "pinned_by_turn": 0})
        d = json.loads(g0); d["state"] = "closed"; g.write_text(json.dumps(d))
        with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
            s_l = B.resolve_turn_snapshot(conv_l, conv_root, requested=None, default_policy=True)
        res["legacy_pin_under_bad_kb"] = {"ns": s_l.namespace, "dw": s_l.pin["dw"]["data_version"][:12], "identity": s_l.identity[:16]}
    res["FB1_CLOSED"] = all(res[k]["returned"] is False for k in ("default_gate_closed", "default_manifest_drift", "default_ns_invalid")) and res["default_gate_closed_verify_calls"] >= 1 \
        and res["real_ask_gate_closed_default"]["error"] == "BUNDLE_NOT_READY" and res["real_ask_gate_closed_default"]["factory_built"] == 0 and not res["real_ask_gate_closed_default"]["result_ref"] \
        and res["real_ask_gate_reopened_default"]["state"] == "succeeded" and res["legacy_pin_under_bad_kb"]["ns"] == "legacy"
    return res

# ---------------------------------------------------------------- F-B2 alias owner-aware (parse + real task boundary)
LEGACY_PHRASES = ["2018-06 商品销售额", "2018年6月 客单价", "2018-06 订单数", "2018-06 差评率"]
def case_fb2():
    res = {"parse": {}}
    qs = LEGACY_PHRASES + ["M17 2018-06 差评率", "M16 2018-06 差评率", "M01 M02 2018-06 商品销售额", "2018-06-10至2018-06-12商品销售额", "2018-05和2018-06 商品销售额", "2018-06 商品销售额 按月",
          "2018-06 商品销售额 group=category", "2018-06 商品销售额 sql=SELECT 1", "2018-06 商品销售额 db=commerce_dw", "M01 2018-06 商品销售额", "2018-06 取消率", "2018-06 商品销售额 订单数", "2018年6月和7月比较"]
    for q in qs:
        n = ME.normalize_metric_question(q)
        res["parse"][q] = {"classify_legacy_owner": ME.classify(q, owner_namespace="legacy"), "classify_kb514_owner": ME.classify(q, owner_namespace="kb514"), "classify_no_owner": ME.classify(q),
                           "norm": (n or {}).get("question"), "code": (n or {}).get("code"), "forbidden_hit": (n or {}).get("forbidden_hit")}
    # real task boundary
    root = Path(tempfile.mkdtemp(prefix="fb2_", dir=str(TMP))); conv_root = root / "conversations"; ns = KB._NS(root / "ns"); rt = UR.UnifiedRuntime(conv_root, root / "runtime", dispatcher_capacity=2)
    from services.knowledge_bundle_selector import pin_legacy_first
    lg = B.legacy_pin_from_disk()
    real_rof = ME.readonly_factory
    def spy_rof(*a, **k):
        with LOCK: C["factory"] += 1
        return real_rof(*a, **k)
    # legacy owner: bounded planner stub (unsupported plan) → legacy chain completes without model HTTP; must NOT be DW_OWNER_MISMATCH
    conv_l = "conv_" + "cc" * 16; pin_legacy_first(conv_l, conv_root, pin={"namespace": "legacy", "dw": lg["dw"], "kb": lg["kb"], "index": lg["index"], "pinned_by_turn": 0}); alias_bind(rt, "t-leg", conv_l)
    install(block_httpx=False)
    for i, q in enumerate(LEGACY_PHRASES):
        with mock.patch.object(ME, "readonly_factory", spy_rof): o = rt.ask(q, thread_id="t-leg", capability="commerce", deadline_seconds=150)
        rows = task_rows(conv_root, conv_l)
        res[f"legacy_owner[{q}]"] = {"state": o.get("state"), "action": o.get("action"), "bundle_ns": (o.get("bundle") or {}).get("namespace"), "task_rows": trunc([r for r in rows if r.get("question_raw") == q], 200)}
    res["legacy_owner_keeps_chain"] = all(not any((r.get("error_code") == "BundleNotReady") for r in (res[f"legacy_owner[{q}]"]["task_rows"] or [])) for q in LEGACY_PHRASES)
    # kb514 owner: simple alias → signed-20 via real task (real Doris); explicit M17 stays M17; adversarial → clarify/refuse (no silent rewrite)
    with mock.patch.object(B, "KB514_NAMESPACE_DIR", ns.nd):
        def run(q, tid):
            cv, _ = rt.resolve_conversation(tid); sk = B.pin_kb514_for_conversation(cv, conv_root); B.knowledge_for_snapshot(sk)
            C["factory"] = 0
            with mock.patch.object(ME, "readonly_factory", spy_rof): oq = rt.ask(q, thread_id=tid, capability="commerce", deadline_seconds=150)
            rep = json.loads(Path(oq["result_ref"]).read_text(encoding="utf-8")) if oq.get("result_ref") else None
            ms = (rep or {}).get("metric_surface") or {}; tr = [r for r in task_rows(conv_root, cv) if r.get("question_raw") == q]
            return {"state": oq.get("state"), "ns": (oq.get("bundle") or {}).get("namespace"), "rows": len(rows_of(oq)), "metric_code": ms.get("metric_code"), "window": ms.get("window"),
                    "dv_eq_owner": (ms.get("parent") or {}).get("data_version") == sk.pin["dw"]["data_version"], "task": trunc(tr, 220), "error": trunc(oq.get("error")), "factory": C["factory"]}
        res["kb514_alias_M01"] = run("2018-06 商品销售额", "t-k1"); res["kb514_alias_M04"] = run("2018年6月 客单价", "t-k2")
        res["kb514_explicit_M17"] = run("M17 2018-06 差评率", "t-k3"); res["kb514_day_window"] = run("2018-06-10至2018-06-12商品销售额", "t-k4")
        res["kb514_two_months"] = run("2018-05和2018-06 商品销售额", "t-k5"); res["kb514_multi_code"] = run("M01 M02 2018-06 商品销售额", "t-k6")
        res["kb514_forbidden_sql"] = run("2018-06 商品销售额 sql=SELECT 1", "t-k7")
    uninstall()
    p = res["parse"]
    res["FB2_CLOSED"] = (res["legacy_owner_keeps_chain"] and res["kb514_alias_M01"]["state"] == "succeeded" and res["kb514_alias_M01"]["metric_code"] == "M01" and res["kb514_alias_M04"]["metric_code"] == "M04"
        and res["kb514_explicit_M17"]["metric_code"] == "M17" and res["kb514_day_window"]["metric_code"] != "M01" and res["kb514_two_months"]["metric_code"] != "M01"
        and res["kb514_multi_code"]["metric_code"] not in ("M01", "M02") and res["kb514_forbidden_sql"]["state"] != "succeeded"
        and all(p[q]["classify_legacy_owner"] == "legacy" for q in LEGACY_PHRASES) and p["M17 2018-06 差评率"]["code"] != "M16")
    return res

# ---------------------------------------------------------------- F-B3 grant schema (runtime + CLI) with approved live scratch
def case_fb3():
    res = {}; lv = new_live("fb3"); forged_dir = lv / "forged"; forged_dir.mkdir()
    def forged(name, body):
        p = forged_dir / name; p.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8"); return p
    plain = forged("plain.json", {"hello": "world"})
    stage = forged("wrong_stage.json", {"stage": "MC-07E", "authority": "root", "grant_kind": "candidate_execution_grant", "producer_session": P.PRODUCER_SESSION, "producer_expected_actual_turn": 18, "immutable_source_witnesses": {"x": "0" * 64}})
    failed = forged("failed_body.json", {"stage": "MC-07F", "authority": "root", "grant_kind": "candidate_execution_grant", "producer_session": P.PRODUCER_SESSION, "producer_expected_actual_turn": 18, "immutable_source_witnesses": {"x": "0" * 64}, "allow_candidate_activation_for_qualification": False, "allow_final_root_activation": False})
    fake_final = forged("MC-07F_final_default_adoption.json", {"stage": "MC-07F", "authority": "root", "grant_kind": "final_default_adoption", "producer_session": P.PRODUCER_SESSION, "producer_expected_actual_turn": 18, "immutable_source_witnesses": {"x": "0" * 64}, "default_activation": True, "allow_final_root_activation": True, "final_tuple": {"dw": {}, "kb": {}, "index": {}}, "final_source_bindings": {}})
    fake_final2 = forged("MC-07F_final_default_adoption_v2.json", {"stage": "MC-07F", "authority": "root", "grant_kind": "final_default_adoption", "producer_session": P.PRODUCER_SESSION, "producer_expected_actual_turn": 18,
        "immutable_source_witnesses": dict(json.loads(SCOPE_GRANT.read_text(encoding="utf-8"))["immutable_source_witnesses"]), "default_activation": True, "allow_final_root_activation": True, "verdict": "refused",
        "final_tuple": P.adopted_tuple(), "final_source_bindings": {"services/commerce_metric_entry.py": sha(REPO / "services/commerce_metric_entry.py")}})
    def vg(path, exp, kind=None):
        try: i = P.validate_grant(path, exp, require_kind=kind); return "ACCEPTED " + i["kind"]
        except P.PolicyRefused as e: return f"refused {e.code}"
    res["nonexistent"] = vg(forged_dir / "nope.json", "0" * 64); res["non_hex_sha"] = vg(SCOPE_GRANT, "nothex"); res["wrong_sha"] = vg(SCOPE_GRANT, "0" * 64)
    res["plain_json_real_sha"] = vg(plain, sha(plain)); res["wrong_stage"] = vg(stage, sha(stage)); res["failed_body"] = vg(failed, sha(failed))
    res["legit_candidate_grant"] = vg(SCOPE_GRANT, SCOPE_SHA, kind="candidate_execution_grant"); res["candidate_as_final"] = vg(SCOPE_GRANT, SCOPE_SHA, kind="final_default_adoption")
    res["fake_same_name_final"] = vg(fake_final, sha(fake_final), kind="final_default_adoption"); res["forged_final_refused_verdict_but_full_bindings"] = vg(fake_final2, sha(fake_final2), kind="final_default_adoption")
    # runtime load_policy: active config bound to each grant (inside REPO scratch → trusted); env-selected real path
    cfgs = {}
    for tag, (gp, gs, kind) in {"plain": (plain, sha(plain), "candidate"), "scope": (SCOPE_GRANT, SCOPE_SHA, "candidate"), "fake_final": (fake_final, sha(fake_final), "final"), "fake_final2": (fake_final2, sha(fake_final2), "final"), "wrong_sha": (SCOPE_GRANT, "0" * 64, "candidate")}.items():
        cp = cand_cfg(lv / f"cfg_{tag}.json", "active", {"path": str(gp.relative_to(REPO)).replace("\\", "/"), "sha256": gs}, kind)
        try: P.load_policy(cp); cfgs[tag] = "ACCEPTED"
        except P.PolicyRefused as e: cfgs[tag] = f"refused {e.code}"
    res["load_policy_active"] = cfgs
    # status root_approved under legit candidate (env-selected, real path)
    cp_scope = cand_cfg(lv / "cfg_scope_env.json", "active", {"path": str(SCOPE_GRANT.relative_to(REPO)).replace("\\", "/"), "sha256": SCOPE_SHA}, "candidate")
    with mock.patch.dict(os.environ, {P.ENV_SELECT: str(cp_scope)}):
        st = P.status()
    res["status_with_legit_candidate"] = {k: st.get(k) for k in ("activation_flag", "default_active_for_new_conversations", "default_activation_root_approved", "candidate_qualification", "local_default_metric_coverage")}
    cp_fake = cand_cfg(lv / "cfg_fake_final_env.json", "active", {"path": str(fake_final2.relative_to(REPO)).replace("\\", "/"), "sha256": sha(fake_final2)}, "final")
    with mock.patch.dict(os.environ, {P.ENV_SELECT: str(cp_fake)}):
        try: st2 = P.status(); res["status_with_forged_final"] = {k: st2.get(k) for k in ("default_active_for_new_conversations", "default_activation_root_approved", "candidate_qualification", "local_default_metric_coverage")}
        except P.PolicyRefused as e: res["status_with_forged_final"] = f"refused {e.code}"
    # CLI activate: plain JSON w/ real sha → refused, no write; scope as candidate → ok (candidate); --final w/ scope → refused
    roots = lv / "roots"; (roots / "conversations").mkdir(parents=True); (roots / "_runtime").mkdir()
    r_inv = run_cli(["inventory", "--conversations-root", str(roots / "conversations"), "--runtime-dir", str(roots / "_runtime")])
    res["cli_inventory"] = r_inv
    c1 = cand_cfg(lv / "cli_plain.json", "inactive", None); res["cli_activate_plain_json"] = run_cli(["activate", "--root-grant", str(plain), "--expected-sha256", sha(plain), "--config", str(c1), "--conversations-root", str(roots / "conversations"), "--runtime-dir", str(roots / "_runtime")])
    res["cli_plain_activation_after"] = json.loads(c1.read_text(encoding="utf-8")).get("activation")
    c2 = cand_cfg(lv / "cli_scope.json", "inactive", None); res["cli_activate_scope_candidate"] = run_cli(["activate", "--root-grant", str(SCOPE_GRANT), "--expected-sha256", SCOPE_SHA, "--config", str(c2), "--conversations-root", str(roots / "conversations"), "--runtime-dir", str(roots / "_runtime")])
    c2b = json.loads(c2.read_text(encoding="utf-8")); res["cli_scope_result"] = {"activation": c2b.get("activation"), "grant_kind": c2b.get("grant_kind"), "cutover_marker": c2b.get("cutover_marker")}
    c3 = cand_cfg(lv / "cli_scope_final.json", "inactive", None); res["cli_activate_scope_with_final_flag"] = run_cli(["activate", "--root-grant", str(SCOPE_GRANT), "--expected-sha256", SCOPE_SHA, "--final", "--config", str(c3), "--conversations-root", str(roots / "conversations"), "--runtime-dir", str(roots / "_runtime")])
    c4 = cand_cfg(lv / "cli_fakefinal.json", "inactive", None); res["cli_activate_fake_final"] = run_cli(["activate", "--root-grant", str(fake_final2), "--expected-sha256", sha(fake_final2), "--final", "--config", str(c4), "--conversations-root", str(roots / "conversations"), "--runtime-dir", str(roots / "_runtime")])
    res["repo_config_activation"] = json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8")).get("activation")
    res["FB3_CLOSED"] = (all(str(v).startswith("refused") for k, v in res.items() if k in ("nonexistent", "non_hex_sha", "wrong_sha", "plain_json_real_sha", "wrong_stage", "failed_body", "candidate_as_final", "fake_same_name_final", "forged_final_refused_verdict_but_full_bindings"))
        and res["legit_candidate_grant"] == "ACCEPTED candidate" and all(str(v).startswith("refused") for v in cfgs.values()) and "refused" in str(res["status_with_forged_final"])
        and res["cli_plain_activation_after"] == "inactive" and res["cli_scope_result"]["activation"] == "active" and res["cli_scope_result"]["grant_kind"] == "candidate"
        and res["cli_activate_scope_with_final_flag"]["rc"] != 0 and res["cli_activate_fake_final"]["rc"] != 0 and res["repo_config_activation"] == "inactive")
    return res

# ---------------------------------------------------------------- F-B4 marker: real path (env-selected live candidate config), non-empty alias inventory then NEW alias/request
def case_fb4():
    res = {}; lv = new_live("fb4"); conv_root = lv / "conversations"; rt_dir = lv / "_runtime"
    os.environ.pop(P.ENV_SELECT, None)
    # runtime alias db lives under runtime_dir; the CLI marker dir = conv_root.parent/_runtime → use the same dir for both (matches CLI layout)
    rt = UR.UnifiedRuntime(conv_root, rt_dir, dispatcher_capacity=2)
    # old conversation with an alias (pre-cutover); no model/RF needed — alias-mapped conversation suffices for inventory
    install(block_httpx=True)
    conv_old, _created = rt.resolve_conversation("t-old")
    res["old_conv"] = {"conv": conv_old[:20], "alias_rows": sqlite3.connect(str(rt_dir / "unified_thread_alias.sqlite")).execute("select count(*) from thread_alias").fetchone()[0]}
    # inventory (8774 must be idle) → marker with non-empty alias db
    res["inventory"] = run_cli(["inventory", "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)])
    mk = rt_dir / "default_bundle_cutover.json"; mj = json.loads(mk.read_text(encoding="utf-8")); res["marker"] = {"alias_sha_nonnull": mj.get("alias_db_sha256") is not None, "conv_ids": len(mj["conversation_ids"]), "alias_convs": len(mj["alias_conversation_ids"])}
    res["inventory_idempotent"] = run_cli(["inventory", "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)])
    # activate candidate (legit scope grant) → config in live scratch; select via env for the runtime
    cfgp = cand_cfg(lv / "candidate_active.json", "inactive", None)
    res["activate"] = run_cli(["activate", "--root-grant", str(SCOPE_GRANT), "--expected-sha256", SCOPE_SHA, "--config", str(cfgp), "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)])
    cfgb = json.loads(cfgp.read_text(encoding="utf-8")); res["activated_cfg"] = {"activation": cfgb.get("activation"), "grant_kind": cfgb.get("grant_kind"), "marker_bound": bool((cfgb.get("cutover_marker") or {}).get("sha256"))}
    env = {P.ENV_SELECT: str(cfgp)}
    from services.knowledge_bundle_selector import read_pin
    with mock.patch.dict(os.environ, env):
        # (a) old conversation (in marker, no pin) → default turn → legacy first pin (no migration)
        s_old = B.resolve_turn_snapshot(conv_old, conv_root, requested=None, default_policy=True)
        res["old_conv_default"] = {"ns": s_old.namespace, "dw": s_old.pin["dw"]["data_version"][:12], "persisted": s_old.persisted}
        # (b) NEW thread after inventory: resolve_conversation inserts alias → alias db bytes change → default resolve
        conv_new, created = rt.resolve_conversation("t-new-1"); res["new_thread_created"] = created
        try: s_new = B.resolve_turn_snapshot(conv_new, conv_root, requested=None, default_policy=True); res["new_thread_1_default"] = {"ns": s_new.namespace, "dw": s_new.pin["dw"]["data_version"][:12], "persisted": s_new.persisted}
        except B.BundleNotReady as e: res["new_thread_1_default"] = {"refused": e.code, "detail": e.detail[:120]}
        conv_new2, _ = rt.resolve_conversation("t-new-2")
        try: s_new2 = B.resolve_turn_snapshot(conv_new2, conv_root, requested=None, default_policy=True); res["new_thread_2_default"] = {"ns": s_new2.namespace}
        except B.BundleNotReady as e: res["new_thread_2_default"] = {"refused": e.code}
        # (c) old alias mapping preserved
        c = sqlite3.connect(str(rt_dir / "unified_thread_alias.sqlite")); res["old_alias_kept"] = c.execute("select count(*) from thread_alias where thread_id='t-old' and conversation_id=?", (conv_old,)).fetchone()[0] == 1; c.close()
        # (d) tamper: roots wrong / sha wrong / ids emptied / marker missing → refusal BEFORE writes (use a fresh unpinned conv id each time)
        m0 = mk.read_text()
        def attempt(tag, mutate):
            mutate(); n_dirs = len(list(conv_root.glob("conv_*")))
            cid = "conv_" + tag * 16
            try: B.resolve_turn_snapshot(cid, conv_root, requested=None, default_policy=True); r = {"returned": True}
            except B.BundleNotReady as e: r = {"refused": e.code}
            r["conv_dir_created"] = (conv_root / cid).exists(); res[f"tamper_{tag}"] = r; mk.write_text(m0)
        attempt("ab", lambda: mk.write_text(json.dumps({**json.loads(m0), "conversations_root": "C:/wrong"})))
        attempt("cd", lambda: mk.write_text(json.dumps({**json.loads(m0), "alias_db_sha256": "0" * 64})))
        attempt("ef", lambda: mk.write_text(json.dumps({**json.loads(m0), "conversation_ids": [], "alias_conversation_ids": []})))
        attempt("ff", lambda: mk.write_text(m0 + " "))
        # marker missing (active) → refuse
        mk.unlink(); n_before = len(list(conv_root.glob("conv_*")))
        try: B.resolve_turn_snapshot("conv_" + "ee" * 16, conv_root, requested=None, default_policy=True); res["marker_missing"] = {"returned": True}
        except B.BundleNotReady as e: res["marker_missing"] = {"refused": e.code}
        res["marker_missing_no_dir_created"] = len(list(conv_root.glob("conv_*"))) == n_before; mk.write_text(m0)
        # (e) recover → inactive only; pins unchanged
        pins_before = {cid: (read_pin(cid, conv_root) or {}).get("pin_sha256", "")[:12] for cid in (conv_old, conv_new, conv_new2)}
        res["recover"] = run_cli(["recover", "--config", str(cfgp), "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir), "--reason", "reviewer_probe"])
        pins_after = {cid: (read_pin(cid, conv_root) or {}).get("pin_sha256", "")[:12] for cid in (conv_old, conv_new, conv_new2)}
        res["recover_pins_unchanged"] = pins_before == pins_after; res["recover_cfg_inactive"] = json.loads(cfgp.read_text(encoding="utf-8")).get("activation") == "inactive"
    res["FB4_CLOSED"] = (res["old_conv_default"].get("ns") == "legacy" and res["new_thread_1_default"].get("ns") == "kb514" and res["new_thread_2_default"].get("ns") == "kb514" and res["old_alias_kept"]
        and all(res[f"tamper_{t}"].get("refused") and not res[f"tamper_{t}"]["conv_dir_created"] for t in ("ab", "cd", "ef", "ff"))
        and res["marker_missing"].get("refused") == "CUTOVER_MARKER_MISSING" and res["recover_pins_unchanged"] and res["recover_cfg_inactive"])
    return res

# ---------------------------------------------------------------- F-B5 CAS with real interleaving on the live scratch config
def case_cas_child():
    tag, cfgp, mode, exp = sys.argv[2], Path(sys.argv[3]), sys.argv[4], sys.argv[5]
    sys.path.insert(0, str(REPO / "ops/unified")); sys.path.insert(0, str(REPO / "services")); sys.path.insert(0, str(REPO))
    spec = iu.spec_from_file_location("cli_cas", REPO / "ops/unified/default_bundle_cutover.py"); cli = iu.module_from_spec(spec); spec.loader.exec_module(cli)
    if mode == "slow": time.sleep(3.0)          # A: read expected sha (stale) outside the lock, pause while B commits, then enter CAS
    try:
        with cli.ConfigCas(cfgp) as cas:
            r = cas.write_if(exp, lambda c: {**c, "note": f"written by {tag}"})
        print(json.dumps({"tag": tag, "ok": True, "new_sha": r["new_sha256"][:12]}))
    except SystemExit as e:
        print(json.dumps({"tag": tag, "ok": False, "cas": str(e)[:160]}))
def case_fb5():
    res = {}; lv = new_live("fb5"); cfgp = cand_cfg(lv / "cas.json", "inactive", None); exp = sha(cfgp)
    pa = subprocess.Popen([PY, "-B", __file__, "cas_child", "A", str(cfgp), "slow", exp], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV)
    time.sleep(0.8)
    pb = subprocess.run([PY, "-B", __file__, "cas_child", "B", str(cfgp), "fast", exp], capture_output=True, text=True, env=ENV, timeout=90)
    out_a, _ = pa.communicate(timeout=90)
    ja = json.loads(out_a.strip().splitlines()[-1]); jb = json.loads(pb.stdout.strip().splitlines()[-1])
    final = json.loads(cfgp.read_text(encoding="utf-8")).get("note")
    res.update({"A": ja, "B": jb, "final_note": final, "tmp_left": sorted(p.name for p in lv.glob("*.tmp")), "lock_left": (lv / "cas.json.lock").exists()})
    res["FB5_CLOSED"] = jb["ok"] is True and ja["ok"] is False and "CONFIG_CAS_FAILED" in ja.get("cas", "") and final == "written by B" and not res["tmp_left"] and not res["lock_left"]
    return res

CASES = {"fb1": case_fb1, "fb2": case_fb2, "fb3": case_fb3, "fb4": case_fb4, "fb5": case_fb5}
if __name__ == "__main__":
    name = sys.argv[1]
    if name == "cas_child": case_cas_child(); sys.exit(0)
    r = CASES[name](); r["_counts"] = counts()
    Path(sys.argv[2]).write_text(json.dumps(r, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("CASE", name, json.dumps({k: v for k, v in r.items() if k.endswith("_CLOSED")}, ensure_ascii=False))
