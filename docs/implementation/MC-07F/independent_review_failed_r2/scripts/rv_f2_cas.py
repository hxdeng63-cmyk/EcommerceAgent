# -*- coding: utf-8 -*-
"""F-B5 controlled interleave (guarded entry — the child branch runs ONLY under the explicit 'child' argv, nothing at import/top level).
A: acquires the ConfigCas lock and holds it; B: arrives while held (blocks on O_EXCL lock, then CAS-refused). Reverse: B commits first → stale A refused."""
import json, os, sys, time, hashlib, subprocess, importlib.util as iu
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent"); CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_r2")
LIVE = REPO / "Temp/mc_root/MC07F_review2_live/fb5b"
for p in (str(REPO), str(REPO / "services"), str(REPO / "ops/unified")):
    if p not in sys.path: sys.path.insert(0, p)
PY = sys.executable; ENV = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load_cli():
    spec = iu.spec_from_file_location("cli_cas2", REPO / "ops/unified/default_bundle_cutover.py"); m = iu.module_from_spec(spec); spec.loader.exec_module(m); return m
def child(tag, cfgp, exp, hold):
    CLI = load_cli(); cfgp = Path(cfgp)
    if hold == "hold":
        cas = CLI.ConfigCas(cfgp); cas.__enter__()
        (cfgp.parent / f"{cfgp.name}.{tag}.holding").write_text("1")
        time.sleep(4.0)
        try:
            r = cas.write_if(exp, lambda c: {**c, "note": f"written by {tag}"}); print(json.dumps({"tag": tag, "ok": True, "new_sha": r["new_sha256"][:12]}))
        except SystemExit as e: print(json.dumps({"tag": tag, "ok": False, "cas": str(e)[:160]}))
        cas.__exit__(None, None, None)
    else:
        try:
            with CLI.ConfigCas(cfgp) as cas: r = cas.write_if(exp, lambda c: {**c, "note": f"written by {tag}"})
            print(json.dumps({"tag": tag, "ok": True, "new_sha": r["new_sha256"][:12]}))
        except SystemExit as e:
            # CLI prints the refusal JSON via _die() to stdout before raising SystemExit(1)
            print(json.dumps({"tag": tag, "ok": False, "cas": "refused"}))
def parent():
    import shutil
    if LIVE.exists(): shutil.rmtree(LIVE)
    LIVE.mkdir(parents=True)
    def cand(path):
        cfg = json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8")); cfg["activation"] = "inactive"; cfg["root_grant"] = None
        Path(path).write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"); return Path(path)
    def run_child(tag, cfg, exp, hold, timeout=120):
        r = subprocess.run([PY, "-B", __file__, "child", tag, str(cfg), exp, hold], capture_output=True, text=True, env=ENV, timeout=timeout, encoding="utf-8")
        out = [l for l in (r.stdout or "").splitlines() if l.startswith("{")]
        return {"rc": r.returncode, "all": out, "last": out[-1] if out else None, "err": (r.stderr or "").strip()[-200:]}
    res = {}
    cfg1 = cand(LIVE / "cas1.json"); exp1 = sha(cfg1)
    pa = subprocess.Popen([PY, "-B", __file__, "child", "A", str(cfg1), exp1, "hold"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV)
    hold_marker = LIVE / "cas1.json.A.holding"; t0 = time.time()
    while not hold_marker.exists() and time.time() - t0 < 20: time.sleep(0.05)
    res["A_holding_lock"] = hold_marker.exists()
    pb = run_child("B", cfg1, exp1, "none")
    oa, ea = pa.communicate(timeout=60); hold_marker.unlink(missing_ok=True)
    f1 = json.loads(cfg1.read_text(encoding="utf-8")).get("note")
    res["scenario_lock_held"] = {"A": [l for l in (oa or "").splitlines() if l.startswith("{")], "A_err": (ea or "").strip()[-200:], "B": pb["all"], "B_err": pb["err"], "final_note": f1,
                                 "tmp_left": sorted(p.name for p in LIVE.glob("cas1.json*.tmp")), "lock_left": (LIVE / "cas1.json.lock").exists()}
    cfg2 = cand(LIVE / "cas2.json"); exp2 = sha(cfg2)
    pb2 = run_child("B", cfg2, exp2, "none"); pa2 = run_child("A", cfg2, exp2, "none")
    res["scenario_stale_writer"] = {"B": pb2["all"], "A": pa2["all"], "final_note": json.loads(cfg2.read_text(encoding="utf-8")).get("note")}
    def ok(s): return any('"ok": true' in l for l in s)
    def refused(s): return any('"ok": false' in l and "CONFIG_CAS_FAILED" in l for l in s)
    s1, s2 = res["scenario_lock_held"], res["scenario_stale_writer"]
    res["FB5_CLOSED"] = (res["A_holding_lock"] and ok(s1["A"]) and refused(s1["B"]) and s1["final_note"] == "written by A" and not s1["tmp_left"] and not s1["lock_left"]
                         and ok(s2["B"]) and refused(s2["A"]) and s2["final_note"] == "written by B")
    (CF / "out" / "runs" / "fb5_controlled.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8"); print(json.dumps(res, ensure_ascii=False, indent=1))
if __name__ == "__main__" and len(sys.argv) >= 2 and sys.argv[1] == "child":
    child(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]); sys.exit(0)
if __name__ == "__main__" and len(sys.argv) >= 2 and sys.argv[1] == "parent":
    parent(); sys.exit(0)
