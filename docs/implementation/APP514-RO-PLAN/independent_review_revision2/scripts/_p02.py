p = r".\scripts\02_plan_v2_and_preservation.py"
s = open(p, encoding="utf-8").read()
s = s.replace('res["plan_v2_account_host"] = (pv.get("target") or {}).get("host")',
              'res["plan_v2_account_host"] = (pv.get("target") or {}).get("account_host")\n'
              'res["plan_v2_network_hosts"] = (pv.get("target") or {}).get("network_hosts")\n'
              'res["plan_v2_host_verified"] = (pv.get("target") or {}).get("host_verified")')
s = s.replace('res["plan_v2_create_user_host_ok"] = bool(cu) and res["plan_v2_account_host"] in cu[0] and "127.0.0.1" not in cu[0]',
              'res["plan_v2_create_user_host_ok"] = bool(cu) and res["plan_v2_account_host"] in cu[0] and ("@127.0.0.1" not in cu[0])\n'
              'res["plan_v2_network_hosts_loopback_only"] = set(res.get("plan_v2_network_hosts") or []) <= {"127.0.0.1", "localhost", "::1"}\n'
              'ho = json.load(open(REPO + r"\\Temp\\app514_ro_author\\plan\\revision2\\host_observation.json", encoding="utf-8"))\n'
              'res["host_observation_values"] = {"user_function": ho.get("user_function"), "fe_observed_source_host": ho.get("fe_observed_source_host")}\n'
              'res["host_verified_chain_ok"] = (res["plan_v2_host_verified"] == ho.get("observation_sha256")\n'
              '                                 and ho.get("fe_observed_source_host") == res["plan_v2_account_host"])\n'
              'ho2 = {k: v for k, v in ho.items() if k != "observation_sha256"}\n'
              'res["host_verified_canonical_recompute"] = hashlib.sha256(json.dumps(ho2, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]')
open(p, "w", encoding="utf-8").write(s)
print("patched 02")
