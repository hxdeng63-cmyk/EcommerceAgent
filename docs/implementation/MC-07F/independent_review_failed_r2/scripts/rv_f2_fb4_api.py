# -*- coding: utf-8 -*-
"""F-B4 regression via the REAL default API path: non-empty alias inventory → activate candidate → new threads through /api/unified/ask (capability=auto, no requested).
Repo-internal approved live scratch; model transports stubbed+counted; results → C."""
import sys, os, json, sqlite3, hashlib, shutil
from pathlib import Path
from unittest import mock
REPO = Path(r"E:\python\code\MultiAgent"); CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_r2")
LIVE = REPO / "Temp/mc_root/MC07F_review2_live/fb4_api"
for p in (str(REPO), str(REPO / "services"), str(REPO / "api"), str(REPO / "ops/unified")):
    if p not in sys.path: sys.path.insert(0, p)
(CF / "out" / "t").mkdir(parents=True, exist_ok=True); os.environ["TEMP"] = str(CF / "out" / "t"); os.environ["TMP"] = os.environ["TEMP"]
import tempfile; tempfile.tempdir = os.environ["TEMP"]
sys.path.insert(0, str(CF / "scripts")); import rv_f2 as D
import unified_runtime as UR, commerce_default_bundle_policy as P
if LIVE.exists(): shutil.rmtree(LIVE)
(LIVE / "conversations").mkdir(parents=True); (LIVE / "_runtime").mkdir()
conv_root = LIVE / "conversations"; rt_dir = LIVE / "_runtime"
os.environ.pop(P.ENV_SELECT, None)
D.install(block_httpx=False)                                   # model transports stubbed+counted (TestClient is in-process httpx)
rt = UR.UnifiedRuntime(conv_root, rt_dir, dispatcher_capacity=2)
conv_old, _ = rt.resolve_conversation("t-old")                  # pre-cutover alias → non-empty alias db
inv = D.run_cli(["inventory", "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)])
cfgp = D.cand_cfg(LIVE / "candidate_active.json", "inactive", None)
act = D.run_cli(["activate", "--root-grant", str(D.SCOPE_GRANT), "--expected-sha256", D.SCOPE_SHA, "--config", str(cfgp), "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)])
res = {"inventory_rc": inv["rc"], "activate_rc": act["rc"], "grant_kind": json.loads(cfgp.read_text(encoding="utf-8")).get("grant_kind")}
from fastapi import FastAPI; from fastapi.testclient import TestClient; import unified_router as URt
app = FastAPI(); app.include_router(URt.router); URt._runtime = lambda: rt; cl = TestClient(app)
def call(q, tid):
    r = cl.post("/api/unified/ask", json={"query": q, "thread_id": tid, "capability": "auto", "timeout_s": 150}); b = r.json()
    return {"state": b.get("state"), "error": b.get("error"), "error_code": b.get("error_code"), "ns": (b.get("bundle") or {}).get("namespace"), "result_ref": bool(b.get("result_ref")), "rows": len(D.rows_of(b))}
with mock.patch.dict(os.environ, {P.ENV_SELECT: str(cfgp)}):
    res["new_thread_1"] = call("M02 2018-06", "t-api-1")
    res["new_thread_2"] = call("M02 2018-06", "t-api-2")
    res["old_thread"] = call("M02 2018-06", "t-old")
    c = sqlite3.connect(str(rt_dir / "unified_thread_alias.sqlite")); res["alias_rows_now"] = c.execute("select count(*) from thread_alias").fetchone()[0]; c.close()
    res["marker_alias_sha_eq_now"] = json.loads((rt_dir / "default_bundle_cutover.json").read_text(encoding="utf-8"))["alias_db_sha256"] == hashlib.sha256((rt_dir / "unified_thread_alias.sqlite").read_bytes()).hexdigest()
D.uninstall()
res["NEW_THREADS_BLOCKED_AFTER_INVENTORY"] = res["new_thread_1"]["ns"] != "kb514" and res["new_thread_2"]["ns"] != "kb514"
(CF / "out" / "runs" / "fb4_api.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8"); print(json.dumps(res, ensure_ascii=False, indent=1))
