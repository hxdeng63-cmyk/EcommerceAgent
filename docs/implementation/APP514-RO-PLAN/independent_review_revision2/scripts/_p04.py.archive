p = r".\scripts\04_planner_r2_matrix.py"
s = open(p, encoding="utf-8").read()
old1 = 'rec("existing_primary_aborts", e.code in ("USER_EXISTS", "USER_NOT_ALLOWED", "USER_PRIMARY_EXISTS") or e.code.startswith("USER"), code=e.code)'
new1 = 'rec("existing_primary_aborts", e.code == "NEW_USER_ALREADY_EXISTS", code=e.code)'
assert old1 in s
s = s.replace(old1, new1)
old2 = "rec(\"statements_only_account_host\", len(grants) == 10 and all(\"'@172.20.0.1'\" in g for g in grants))"
new2 = 'rec("statements_only_account_host", len(grants) == 10 and all(("@'" + chr(39) + '172.20.0.1' + chr(39) + '") in g for g in grants))'
assert old2 in s
s = s.replace(old2, new2)
open(p, "w", encoding="utf-8").write(s)
print("patched 04")
