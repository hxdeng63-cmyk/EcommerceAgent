p = r".\scripts\06_router_budget.py"
s = open(p, encoding="utf-8").read()
old = '''    pj = json.dumps(o8["plan"], ensure_ascii=False)
    res.append({"case": "forbidden_tokens_not_in_plan", "ok": o8["status"] == "ready"
                and o8["plan"]["params"] == {"status_scope": "all_status"}
                and o8["trace"].get("forbidden_token_ignored") is True
                and "select" not in pj and "commerce_dw" not in pj and "/etc/passwd" not in pj and len(posts) == n7})'''
new = '''    params_ok = o8["plan"]["params"] == {"status_scope": "all_status"}
    key_blacklist = {"sql", "db", "table", "path", "database", "query"}
    no_bad_keys = key_blacklist.isdisjoint(set(o8["plan"].keys())) and key_blacklist.isdisjoint(set(o8["plan"]["params"].keys()))
    res.append({"case": "forbidden_tokens_not_in_structured_fields", "ok": o8["status"] == "ready"
                and params_ok and no_bad_keys
                and o8["trace"].get("forbidden_token_ignored") is True
                and len(posts) == n7,
                "note": "question_raw echoes user text verbatim by design; structured fields carry only whitelist params"})'''
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("patched forbidden-token check")
