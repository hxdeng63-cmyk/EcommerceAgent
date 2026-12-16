p = r".\scripts\02_plan_v2_and_preservation.py"
s = open(p, encoding="utf-8").read()
s = s.replace('''body = json.dumps({k: pv[k] for k in ("version", "target", "privileges", "statements")}, ensure_ascii=False, sort_keys=True)
res["plan_v2_sha_recomputed"] = hashlib.sha256(body.encode("utf-8")).hexdigest()''',
'''target_for_hash = {k: v for k, v in pv["target"].items() if k != "doris_version"}
body = json.dumps({"version": pv["version"], "target": target_for_hash, "privileges": pv["privileges"], "statements": pv["statements"]},
                  ensure_ascii=False, sort_keys=True)
res["plan_v2_sha_recomputed"] = hashlib.sha256(body.encode("utf-8")).hexdigest()''')
s = s.replace('''res["plan_v2_stmt_sha_recompute"] = all(
    hashlib.sha256((s.get("sql") or ";\n".join(g["sql"] for g in s.get("grants", []))).encode("utf-8")).hexdigest() == s["sha256"]
    for s in pv.get("statements", []))''',
'''def _stmt_sha(s):
    if s.get("kind") == "rule_check_not_sql":
        return hashlib.sha256(("rule:" + s["rule"]).encode("utf-8")).hexdigest()
    text = s.get("sql") or ";\\n".join(g["sql"] for g in s.get("grants", []))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
res["plan_v2_stmt_sha_recompute"] = all(_stmt_sha(s) == s["sha256"] for s in pv.get("statements", []))
res["plan_v2_seq4_nonempty_sha"] = next((s for s in pv["statements"] if s.get("action") == "VERIFY_READBACK"), {}).get("sha256", "") != hashlib.sha256(b"").hexdigest()''')
open(p, "w", encoding="utf-8").write(s)
print("patched formulas")
