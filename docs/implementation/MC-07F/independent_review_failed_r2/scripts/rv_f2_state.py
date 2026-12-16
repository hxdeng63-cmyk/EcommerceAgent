# -*- coding: utf-8 -*-
"""MC-07F r2 state checks. Originals read-only; SQLite analysis only on COPIES in C (no SHM on originals)."""
import hashlib, json, os, shutil, sqlite3, socket, sys, tempfile
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent"); CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_r2")
CP = CF / "out" / "copies"; CP.mkdir(parents=True, exist_ok=True)
os.environ["TEMP"] = str(CF / "out" / "t"); os.environ["TMP"] = os.environ["TEMP"]; Path(os.environ["TEMP"]).mkdir(parents=True, exist_ok=True); tempfile.tempdir = os.environ["TEMP"]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
    return h.hexdigest()
res = {}
m = json.loads((REPO / "docs/implementation/runtime/MC-07F_development_state_before/manifest.json").read_text(encoding="utf-8"))
rows = []; copies = []
for i, f in enumerate(m["files"]):
    live = REPO / f["path"]; arch = REPO / f["archive_path"]
    dst = CP / f"{i:02d}_{arch.name}"; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(arch, dst); copies.append(dst)
    rows.append({"path": f["path"], "archive_ok": sha(arch) == f["sha256"], "live_eq_recorded": live.is_file() and sha(live) == f["sha256"], "copy_eq": sha(dst) == f["sha256"]})
res["dev_state_before"] = {"files": len(rows), "archives_ok": sum(r["archive_ok"] for r in rows), "live_eq_recorded": sum(r["live_eq_recorded"] for r in rows), "copies_ok": sum(r["copy_eq"] for r in rows),
                           "live_changed": [r["path"] for r in rows if not r["live_eq_recorded"]], "inventory": {k: m["inventory"].get(k) for k in ("alias_count", "conversation_directory_count")},
                           "turns_total": sum(c.get("turns_count", 0) for c in m["inventory"]["conversations"]), "bundle_records_total": sum(c.get("bundle_record_count", 0) for c in m["inventory"]["conversations"])}
# analyze COPIES: per copy table names + row counts (no user text read)
an = []
for dst in sorted(CP.glob("*_*")):
    if dst.suffix not in (".sqlite", ".db"): continue
    try:
        c = sqlite3.connect(f"file:{dst.as_posix()}?mode=ro", uri=True)
        tabs = sorted(r[0] for r in c.execute("select name from sqlite_master where type='table'"))
        counts = {t: c.execute(f"select count(*) from {t}").fetchone()[0] for t in tabs}
        c.close(); an.append({"copy": dst.name, "tables": counts})
    except Exception as e:  # noqa: BLE001
        an.append({"copy": dst.name, "error": f"{type(e).__name__}: {str(e)[:80]}"})
res["copies_analysis"] = an
res["selector_bundle_records_in_copies"] = sum(v.get("conversation_bundle", 0) for a in an for k, v in a.items() if k == "tables")
res["turn_rows_in_copies"] = sum(v.get("unified_turns", 0) for a in an for k, v in a.items() if k == "tables")
res["alias_rows_in_copies"] = sum(v.get("thread_alias", 0) for a in an for k, v in a.items() if k == "tables")
# frozen actual marker / alias db / config untouched
mk = REPO / "output/unified/_runtime/default_bundle_cutover.json"; mj = json.loads(mk.read_text(encoding="utf-8"))
res["frozen_marker"] = {"sha256": sha(mk), "unchanged_fbd00b23": sha(mk).startswith("fbd00b23"), "conv_ids": len(mj["conversation_ids"]), "alias_convs": len(mj["alias_conversation_ids"]), "turns_total": mj.get("turns_total"), "bundle_records_total": mj.get("bundle_records_total")}
res["live_alias_db_eq_marker"] = sha(REPO / "output/unified/_runtime/unified_thread_alias.sqlite") == mj.get("alias_db_sha256")
res["repo_config"] = {k: v for k, v in json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8")).items() if k in ("activation", "root_grant", "cutover_marker", "grant_kind")}
res["final_adoption_exists"] = (REPO / "docs/implementation/runtime/MC-07F_final_default_adoption.json").is_file()
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(0.5); res["port_8774_listening"] = s.connect_ex(("127.0.0.1", 8774)) == 0; s.close()
# r2 scope grant is a legit candidate grant per validate_grant
sys.path.insert(0, str(REPO / "services")); sys.path.insert(0, str(REPO))
import commerce_default_bundle_policy as P
try: info = P.validate_grant(REPO / "docs/implementation/runtime/MC-07F_revision2_scope_and_ownership.json", "075aa1e9fe240eb27eff0df5cbf9c2ea4e39cd2c64b48b8890db7d5e0345975a", require_kind="candidate_execution_grant"); res["r2_scope_is_legit_candidate_grant"] = info["kind"]
except P.PolicyRefused as e: res["r2_scope_is_legit_candidate_grant"] = f"refused {e.code}"
st = P.status(); res["real_repo_status"] = {k: st.get(k) for k in ("activation_flag", "default_tuple_ok", "readonly_ready", "default_active_for_new_conversations", "default_activation_root_approved", "candidate_qualification", "local_default_metric_coverage", "default_chat20_implemented")}
# author r2 real-call ledger (read-only scan)
batch = REPO / "Temp/mc_author/MC-07F/revision2"; led = {}
for p in sorted(batch.rglob("*.json")) if batch.is_file() or batch.is_dir() else []:
    if p.is_file() and any(k in p.name for k in ("budget", "counter", "live_result", "summary")):
        try: t = p.read_text(encoding="utf-8", errors="replace")
        except Exception: continue
        led[str(p.relative_to(batch)).replace("\\", "/")] = {"model": t.count('"kind": "model"'), "retrieve": t.count('"kind": "retrieve"'), "secret_hits": [w for w in ("password", "passwd", "api_key", "Bearer ", "sk-") if w in t]}
res["author_r2_ledger"] = led
(CF / "out" / "runs" / "state2.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1, default=str)[:5000])
