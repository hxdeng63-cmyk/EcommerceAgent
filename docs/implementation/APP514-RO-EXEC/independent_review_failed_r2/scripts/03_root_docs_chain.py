# -*- coding: utf-8 -*-
"""APP514 step3: root docs chain — SHA cross-checks + content semantics."""
import hashlib, json, os

REPO = r"E:\python\code\MultiAgent"
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

res = {}
# journal file hashes vs recorded
j_one = REPO + r"\Temp\app514_ro_author\exec\acl_7b03212bbfb6\one_shot_journal.jsonl"
j_ver = REPO + r"\Temp\app514_ro_author\exec\acl_7b03212bbfb6\verification_r2\verification_journal.jsonl"
post = REPO + r"\Temp\app514_ro_author\exec\acl_7b03212bbfb6\post_stop_readonly.json"
res["one_shot_journal_sha"] = sha(j_one)
res["one_shot_matches_decision_evidence"] = res["one_shot_journal_sha"] == "d05002b6a400979ba2844bbdda70d12414c2afb50de251d1c972c3aae3a535b1"
res["post_stop_readonly_sha"] = sha(post)
res["post_stop_matches_decision_evidence"] = res["post_stop_readonly_sha"] == "cfa5d291d6e8582c14b1e638dc69c897e5f72c5c3084e29ebae04a17a43fc5a1"

vg = json.load(open(REPO + r"\docs\implementation\runtime\APP514_RO_VERIFY_grant_acl_7b03212bbfb6.json", encoding="utf-8"))
res["verify_acl_G4_closed"] = vg.get("G4_closed")
res["verify_acl_negative_probes"] = vg.get("negative_probes")
res["verify_acl_builtin_exact_set"] = vg.get("builtin_database_select_exact_set")
res["verify_acl_journal_sha"] = vg.get("journal")
res["verification_journal_sha_actual"] = sha(j_ver)
res["verification_journal_matches_acl"] = res["verification_journal_sha_actual"] == vg.get("journal")
res["verify_acl_initial_journal_sha"] = vg.get("initial_journal_sha256")
res["initial_journal_matches_acl"] = res["one_shot_journal_sha"] == vg.get("initial_journal_sha256")
res["verify_acl_private_rules"] = {k: vg.get(k) for k in ("private_staged_profile", "private_final_profile",
                                                          "private_final_write_only_after_every_positive_negative_check",
                                                          "no_secret_contents_or_file_fingerprints_in_public_artifacts")}
res["verify_acl_allow_writes"] = {k: vg.get(k) for k in ("allow_create_or_grant_or_revoke_or_drop", "allow_default_entry_activation",
                                                         "allow_service_or_hosts_or_git")}
res["verify_acl_allowed_select_objects_n"] = len(vg.get("allowed_select_objects", []))

ig = json.load(open(REPO + r"\docs\implementation\runtime\APP514_RO_EXEC_grant_acl_7b03212bbfb6.json", encoding="utf-8"))
res["initial_grant_keys"] = sorted(ig.keys())
ea = ig.get("execution_actions")
res["initial_grant_execution_actions_head"] = json.dumps(ea, ensure_ascii=False)[:600] if ea else None
res["initial_grant_journal_ref"] = {k: ig.get(k) for k in ig.keys() if "journal" in k.lower()}
res["initial_grant_spelling_note"] = json.dumps({k: v for k, v in ig.items() if "normal" in k.lower() or "spelling" in k.lower() or "select_priv" in str(k).lower()}, ensure_ascii=False)[:500]

with open(r".\results\03_root_docs_chain.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
for k, v in res.items():
    print(k, "=>", json.dumps(v, ensure_ascii=False)[:240] if isinstance(v, (dict, list)) else v)
