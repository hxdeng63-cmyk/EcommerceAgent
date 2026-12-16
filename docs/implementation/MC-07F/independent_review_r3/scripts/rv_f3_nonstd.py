# -*- coding: utf-8 -*-
"""Marker-location consistency: runtime with runtime_dir != <conv_root>/../_runtime (both trusted, inside repo scratch).
Does the validator read the marker where the CLI writes it (rt/<marker>)? If it silently reads <conv_root>/../_runtime instead → marker-location mismatch (root instruction: 真实选中的 runtime_dir 跟参数一致或非规范根干净拒)."""
import sys, os, json, sqlite3, shutil
from pathlib import Path
from unittest import mock
REPO = Path(r"E:\python\code\MultiAgent"); CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_r3")
LIVE = REPO / "Temp/mc_root/MC07F_review3_live/nonstd"
for p in (str(REPO), str(REPO / "services"), str(REPO / "api"), str(REPO / "ops/unified")):
    if p not in sys.path: sys.path.insert(0, p)
os.environ["TEMP"] = str(CF / "out" / "t"); os.environ["TMP"] = os.environ["TEMP"]
sys.path.insert(0, str(CF / "scripts")); import rv_f3 as D
import unified_runtime as UR, commerce_bundle_runtime as B, commerce_default_bundle_policy as P
if LIVE.exists(): shutil.rmtree(LIVE)
conv_root = LIVE / "conversations"; rt_dir = LIVE / "rt_custom"; conv_root.mkdir(parents=True); rt_dir.mkdir()
os.environ.pop(P.ENV_SELECT, None)
rt = UR.UnifiedRuntime(conv_root, rt_dir, dispatcher_capacity=2)
old, _ = rt.resolve_conversation("t-old")                                   # alias db lives in rt_custom
res = {"alias_db_in": str(rt._alias_db).replace(str(REPO), ""), "marker_where_cli_writes": str(rt_dir / B.LINEAGE_MARKER_NAME).replace(str(REPO), ""), "marker_where_validator_reads": str(B.lineage_marker_path(conv_root)).replace(str(REPO), "")}
res["inventory"] = D.run_cli(["inventory", "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)])
res["v2_written_by_cli"] = (rt_dir / B.LINEAGE_MARKER_NAME).is_file(); res["v2_at_validator_path"] = B.lineage_marker_path(conv_root).is_file()
res["inventory_crashed_unhandled"] = "FileNotFoundError" in (res["inventory"]["err"] + res["inventory"]["out"]) and "default_bundle_cutover_lineage_v2" in (res["inventory"]["err"] + res["inventory"]["out"])
res["v1_partial_write_before_crash"] = (rt_dir / "default_bundle_cutover.json").is_file()
cfgp = D.cand_cfg(LIVE / "cand.json", "active", {"path": str(D.SCOPE_GRANT.relative_to(REPO)).replace("\\", "/"), "sha256": D.SCOPE_SHA}, "candidate")
if (rt_dir / B.LINEAGE_MARKER_NAME).is_file():
    cb = json.loads(cfgp.read_text(encoding="utf-8")); cb["cutover_marker"] = {"path": str((rt_dir / B.LINEAGE_MARKER_NAME).relative_to(REPO)).replace("\\", "/"), "sha256": D.sha(rt_dir / B.LINEAGE_MARKER_NAME)}; cfgp.write_text(json.dumps(cb, ensure_ascii=False, indent=2), encoding="utf-8")
res["cli_activate"] = D.run_cli(["activate", "--root-grant", str(D.SCOPE_GRANT), "--expected-sha256", D.SCOPE_SHA, "--config", str(cfgp), "--conversations-root", str(conv_root), "--runtime-dir", str(rt_dir)])
with mock.patch.dict(os.environ, {P.ENV_SELECT: str(cfgp)}):
    try: s_old = B.resolve_turn_snapshot(old, conv_root, requested=None, default_policy=True); res["old_thread"] = {"ns": s_old.namespace}
    except B.BundleNotReady as e: res["old_thread"] = {"refused": e.code}
    try: s_new = B.resolve_turn_snapshot("conv_" + "cd" * 16, conv_root, requested=None, default_policy=True); res["new_thread"] = {"ns": s_new.namespace, "dw": s_new.pin["dw"]["data_version"][:12]}
    except B.BundleNotReady as e: res["new_thread"] = {"refused": e.code}
res["alias_rows"] = len(D.alias_rows(rt_dir))
res["MISMATCH_OBSERVED"] = (res["marker_where_cli_writes"] != res["marker_where_validator_reads"]) and (res["new_thread"].get("ns") == "kb514")
(CF / "out" / "runs" / "nonstd_runtime_dir.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8"); print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
