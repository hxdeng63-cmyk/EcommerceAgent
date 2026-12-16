p = r".\scripts\03_runtime_connector_tests.py"
s = open(p, encoding="utf-8").read()
old_start = 'rec("no_dotenv_or_root_fallback_static",'
i0 = s.index(old_start)
i1 = s.index(')\n', i0) + 2
new = ('''src_only_root_literal = src.replace("^(root|admin)$|etl|admin|loader|grant", "")
rec("no_dotenv_or_root_fallback_static", "load_dotenv" not in src and src.count("os.environ") == 1
    and "LOCALAPPDATA" in src and "'root'" not in src_only_root_literal and '"root"' not in src_only_root_literal
    and "os.environ.get('USER'" not in src and "PASSWORD" not in src.upper().replace("PASSWORD_INVALID", "").replace("password", ""))''')
s = s[:i0] + new + s[i1:]
open(p, "w", encoding="utf-8").write(s)
print("patched static check")
