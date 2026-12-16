p = r".\scripts\02_plan_v2_and_preservation.py"
lines = open(p, encoding="utf-8").read().splitlines()
i = next(i for i, l in enumerate(lines) if l.strip().startswith('res["plan_v2_stmt_sha_recompute"] = all('))
# find end: the line containing 'for s in pv.get("statements", []))'
j = next(idx for idx in range(i, len(lines)) if 'for s in pv.get("statements", []))' in lines[idx])
new_block = [
    'def _stmt_sha(s):',
    '    if s.get("kind") == "rule_check_not_sql":',
    '        return hashlib.sha256(("rule:" + s["rule"]).encode("utf-8")).hexdigest()',
    '    text = s.get("sql") or (";" + chr(10)).join(g["sql"] for g in s.get("grants", []))',
    '    return hashlib.sha256(text.encode("utf-8")).hexdigest()',
    'res["plan_v2_stmt_sha_recompute"] = all(_stmt_sha(s) == s["sha256"] for s in pv.get("statements", []))',
    'res["plan_v2_seq4_nonempty_sha"] = next((s for s in pv["statements"] if s.get("action") == "VERIFY_READBACK"), {}).get("sha256") != hashlib.sha256(b"").hexdigest()',
]
lines[i:j + 1] = new_block
open(p, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("replaced lines %d..%d" % (i + 1, j + 1))
