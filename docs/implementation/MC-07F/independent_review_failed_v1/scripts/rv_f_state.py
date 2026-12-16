# -*- coding: utf-8 -*-
"""MC-07F state checks (read-only on E; SQLite files hashed as bytes only, never opened)."""
import hashlib, json, os, re, sys, socket
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent"); CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_v1")
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
    return h.hexdigest()
res = {}
# 1. development_state_before manifest: archives vs recorded sha vs live originals
m = json.loads((REPO / "docs/implementation/runtime/MC-07F_development_state_before/manifest.json").read_text(encoding="utf-8"))
rows = []
for f in m["files"]:
    live = REPO / f["path"]; arch = REPO / f["archive_path"]
    rows.append({"path": f["path"], "archive_ok": arch.is_file() and sha(arch) == f["sha256"], "live_sha_eq_recorded": live.is_file() and sha(live) == f["sha256"]})
res["dev_state_before"] = {"manifest_sha256": sha(REPO / "docs/implementation/runtime/MC-07F_development_state_before/manifest.json"), "files": len(rows), "archives_ok": sum(r["archive_ok"] for r in rows),
                           "live_eq_recorded": sum(r["live_sha_eq_recorded"] for r in rows), "live_changed": [r["path"].split("/")[-2][:20] + "/" + r["path"].split("/")[-1] for r in rows if not r["live_sha_eq_recorded"]],
                           "inventory": {k: m["inventory"].get(k) for k in ("alias_count", "conversation_directory_count")}, "turns_total": sum(c.get("turns_count", 0) for c in m["inventory"]["conversations"]),
                           "bundle_records_total": sum(c.get("bundle_record_count", 0) for c in m["inventory"]["conversations"])}
# 2. actual cutover marker (frozen) — read-only
mk = REPO / "output/unified/_runtime/default_bundle_cutover.json"
if mk.is_file():
    mj = json.loads(mk.read_text(encoding="utf-8"))
    res["frozen_marker"] = {"sha256": sha(mk), "marker_version": mj.get("marker_version"), "conv_ids": len(mj.get("conversation_ids") or []), "alias_convs": len(mj.get("alias_conversation_ids") or []),
                            "turns_total": mj.get("turns_total"), "bundle_records_total": mj.get("bundle_records_total"), "conversations_root": mj.get("conversations_root"), "runtime_dir": mj.get("runtime_dir")}
# 3. live alias db hash vs marker alias_db_sha256 (bytes only)
alias_db = REPO / "output/unified/_runtime/unified_thread_alias.sqlite"
if alias_db.is_file() and mk.is_file():
    res["alias_db_live_sha_eq_marker"] = sha(alias_db) == mj.get("alias_db_sha256")
# 4. metadata correction file
corr = REPO / "docs/implementation/runtime/MC07F_ROOT_METADATA_INVENTORY_CORRECTION.json"
res["metadata_correction"] = json.loads(corr.read_text(encoding="utf-8")) if corr.is_file() else None
# 5. final adoption absent; repo config inactive
res["final_adoption_exists"] = (REPO / "docs/implementation/runtime/MC-07F_final_default_adoption.json").is_file()
res["repo_config"] = {k: v for k, v in json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8")).items() if k in ("activation", "root_grant", "cutover_marker")}
# 6. author ledger / live logs: locate, scan secrets, count
batch = REPO / "Temp/mc_author/MC-07F/implementation"
led = {}
for p in sorted(batch.rglob("*")):
    if p.is_file() and re.search(r"budget|ledger|transport|live.*\.json$|summary", p.name, re.I):
        try: txt = p.read_text(encoding="utf-8", errors="replace")
        except Exception: continue
        sec = re.findall(r"(?i)(password|passwd|secret|api[_-]?key|bearer |authorization\"?\s*:\s*\"bearer|sk-[A-Za-z0-9]{8,}|mysql://|pymysql://|dsn=)", txt)
        cnt = {k: len(re.findall(k, txt)) for k in ("bounded_post_chat", "charged_call_once", "retrieve", "rf_retrieve")}
        led[str(p.relative_to(batch)).replace("\\", "/")] = {"size": p.stat().st_size, "secret_hits": sec[:5], "tokens": cnt}
res["author_ledger_files"] = led
# 7. launcher
lp = REPO / "api/unified_ui_app.py"
if lp.is_file():
    src = lp.read_text(encoding="utf-8")
    res["launcher"] = {"uvicorn": "uvicorn" in src, "host_127": "127.0.0.1" in src, "port_8774": "8774" in src, "workers_1": re.search(r"workers\s*=\s*1", src) is not None,
                       "selected_binding_sha_check": bool(re.search(r"selected_binding|binding.*sha", src, re.I)), "port_conflict": "PORT_CONFLICT" in src, "stub": bool(re.search(r"stub|fake", src, re.I))}
# 8. author test GRANT constant
tg = (REPO / "tests/test_default_bundle_cutover.py").read_text(encoding="utf-8")
gm = re.search(r"GRANT\s*=\s*(\{[^}]*\})", tg, re.S); res["author_test_grant"] = gm.group(1).replace("\n", " ")[:200] if gm else None
# 9. 8774 idle
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(0.5); res["port_8774_listening"] = s.connect_ex(("127.0.0.1", 8774)) == 0; s.close()
# 10. scope grant literal in author live qualification == real scope sha
res["scope_sha_real"] = sha(REPO / "docs/implementation/runtime/MC-07F_scope_and_ownership.json")
lq = (batch / "live_qualification.py").read_text(encoding="utf-8") if (batch / "live_qualification.py").is_file() else ""
lm = re.search(r'"sha256":\s*"([0-9a-f]{64})"', lq); res["author_grant_literal_matches_scope"] = (lm.group(1) == res["scope_sha_real"]) if lm else None
(CF / "out" / "runs" / "state.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1, default=str)[:6000])
