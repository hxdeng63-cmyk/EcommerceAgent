p = r".\scripts\08_build_review.py"
s = open(p, encoding="utf-8-sig").read()
s = s.replace('{"id": "fixture_unchanged_and_temp_db_absent", "ok": r04["temp_db_absent_now"] and True,',
              '{"id": "fixture_unchanged_and_temp_db_absent", "ok": r03["temp_db_absent_now"] is True,')
s = s.replace('{"id": "cleanup_exact_original_10", "ok": r04["table_privs_exact_10"] and r04["db_privs_builtin_exact"],',
              '{"id": "cleanup_exact_original_10", "ok": r03["table_privs_exact_10"] and r03["db_privs_builtin_exact"],')
s = s.replace('{"id": "no_global_admin_load_grant", "ok": r04["no_global_admin_load"] and r04["colprivs_roles_empty"],',
              '{"id": "no_global_admin_load_grant", "ok": r03["no_global_admin_load"] and r03["colprivs_roles_empty"],')
s = s.replace('{"id": "final_profile_atomic_promotion", "ok": r04["final_present"] and r04["pending_gone"] and r04["public_status_final"].get("ready") is True,',
              '{"id": "final_profile_atomic_promotion", "ok": r03["final_present"] and r03["pending_gone"] and r03["public_status_final"].get("ready") is True,')
s = s.replace('{"id": "expected_mandatory_still_enforced", "ok": r04["public_status_no_expected_not_ready"],',
              '{"id": "expected_mandatory_still_enforced", "ok": r03["public_status_no_expected_not_ready"],')
s = s.replace('{"id": "live_m01_via_final_factory", "ok": r04["m01"]["value_eq_856077_86"] and r04["identity_ok"],',
              '{"id": "live_m01_via_final_factory", "ok": r03["m01"]["value_eq_856077_86"] and r03["identity_ok"],')
s = s.replace('"live_checks_this_round": {"identity_ok": r04["identity_ok"], "grants_block_ok": r04["grants_block_ok"],',
              '"live_checks_this_round": {"identity_ok": r03["identity_ok"], "grants_block_ok": r03["grants_block_ok"],')
s = s.replace('"m01_value": r04["m01"]["value"], "temp_db_absent": r04["temp_db_absent_now"]},',
              '"m01_value": r03["m01"]["value"], "temp_db_absent": r03["temp_db_absent_now"]},')
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("live key refs fixed")
