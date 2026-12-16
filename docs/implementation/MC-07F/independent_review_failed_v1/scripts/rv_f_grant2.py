# -*- coding: utf-8 -*-
"""grant2: (a) status() root_approved with a FORGED 'refused' adoption body when readonly_ready is patched True (pure-function patch, disclosed);
(b) CLI cmd_activate in-process with the CLI module's REPO patched to a C mirror holding a NON-approval repo JSON copy as grant + a marker; config in C.
Read-only on E (copies only)."""
import json, os, sys, shutil, hashlib, importlib.util as iu
from pathlib import Path
from unittest import mock
REPO = Path(r"E:\python\code\MultiAgent"); CF = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07f_pro_review_v1")
for p in (str(REPO), str(REPO / "services"), str(REPO / "api"), str(REPO / "ops/unified")):
    if p not in sys.path: sys.path.insert(0, p)
TMP = CF / "out" / "t"; TMP.mkdir(parents=True, exist_ok=True); os.environ["TEMP"] = str(TMP); os.environ["TMP"] = str(TMP)
import tempfile; tempfile.tempdir = str(TMP)
import commerce_default_bundle_policy as P
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
root = Path(tempfile.mkdtemp(prefix="grant2_", dir=str(TMP))); res = {}
# (a) forged final adoption + readonly patched
mirror = root / "mirror"; (mirror / "docs/implementation/runtime").mkdir(parents=True); (mirror / "config/bundle").mkdir(parents=True)
shutil.copyfile(P.ADOPTED_BUNDLE, mirror / "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json")
forged = mirror / "docs/implementation/runtime/MC-07F_final_default_adoption.json"
forged.write_text(json.dumps({"stage": "OTHER", "verdict": "refused", "scope_sha256": "0" * 64, "note": "FORGED — reviewer negative probe, not an approval"}), encoding="utf-8")
cfg = json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8"))
cfg["activation"] = "active"; cfg["root_grant"] = {"path": "docs/implementation/runtime/MC-07F_final_default_adoption.json", "sha256": sha(forged)}
cfgp = mirror / "config/bundle/cand.json"; cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
with mock.patch.object(P, "REPO", mirror), mock.patch.object(P, "DEFAULT_CONFIG", cfgp), mock.patch.object(P, "ADOPTED_BUNDLE", mirror / "docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json"), mock.patch.object(P, "readonly_ready", lambda: True):
    st = P.status()
res["forged_refused_adoption_status"] = {k: st.get(k) for k in ("default_active_for_new_conversations", "default_activation_root_approved", "candidate_qualification", "default_chat20_implemented")}
res["FINAL_APPROVAL_BY_FILENAME_AND_SHA_ONLY"] = st.get("default_activation_root_approved") is True and st.get("candidate_qualification") == "final"
# (b) CLI activate with scope JSON as grant (not an approval), marker inside patched REPO mirror
spec = iu.spec_from_file_location("cli_g2", REPO / "ops/unified/default_bundle_cutover.py"); cli = iu.module_from_spec(spec); spec.loader.exec_module(cli)
cli_mirror = root / "cli_mirror"; (cli_mirror / "docs/implementation/runtime").mkdir(parents=True); (cli_mirror / "output/unified/_runtime").mkdir(parents=True); (cli_mirror / "output/unified/conversations").mkdir()
shutil.copyfile(REPO / "docs/implementation/runtime/MC-07F_scope_and_ownership.json", cli_mirror / "docs/implementation/runtime/MC-07F_scope_and_ownership.json")
(cli_mirror / "output/unified/_runtime/default_bundle_cutover.json").write_text(json.dumps({"marker_version": "default-bundle-cutover-v1", "conversation_ids": [], "alias_conversation_ids": [], "note": "reviewer C marker (fake roots)"}), encoding="utf-8")
cand = root / "cand_cli.json"; cand.write_text(json.dumps({**json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8")), "activation": "inactive", "root_grant": None}, ensure_ascii=False, indent=2), encoding="utf-8")
grant = cli_mirror / "docs/implementation/runtime/MC-07F_scope_and_ownership.json"
import io, contextlib
with mock.patch.object(cli, "REPO", cli_mirror):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli.cmd_activate(type("A", (), {"root_grant": str(grant), "expected_sha256": sha(grant), "config": str(cand), "conversations_root": str(cli_mirror / "output/unified/conversations")})())
res["cli_activate_non_approval_grant"] = {"rc": rc, "out": buf.getvalue().strip()[-300:]}
final = json.loads(cand.read_text(encoding="utf-8"))
res["cli_resulting"] = {"activation": final.get("activation"), "root_grant": final.get("root_grant"), "cutover_marker": final.get("cutover_marker")}
res["CLI_ACTIVATES_WITH_NON_APPROVAL_GRANT"] = rc == 0 and final.get("activation") == "active" and (final.get("root_grant") or {}).get("path", "").endswith("MC-07F_scope_and_ownership.json")
res["repo_config_activation"] = json.loads((REPO / "config/bundle/default_bundle_policy_v1.json").read_text(encoding="utf-8")).get("activation")
(CF / "out" / "runs" / "grant2.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8"); print(json.dumps(res, ensure_ascii=False, indent=1))
