src = open(r"E:\python\code\MultiAgent\services\commerce_runtime_readonly.py", encoding="utf-8").read()
print("load_dotenv absent:", "load_dotenv" not in src)
print("os.environ count:", src.count("os.environ"))
print("LOCALAPPDATA:", "LOCALAPPDATA" in src)
q = chr(39); dq = chr(34)
s2 = src.replace("^(root|admin)$|etl|admin|loader|grant", "")
print("single-quote root absent:", (q + "root" + q) not in s2)
print("double-quote root absent:", (dq + "root" + dq) not in s2)
for i, l in enumerate(s2.splitlines(), 1):
    if (q + "root" + q) in l or (dq + "root" + dq) in l:
        print(" %4d %s" % (i, l.strip()[:120]))
print("environ.get USER:", "os.environ.get(" + q + "USER" + q in src)
up = src.upper().replace("PASSWORD_INVALID", "")
print("PASSWORD residual lines:", [l.strip()[:90] for l in src.splitlines() if "PASSWORD" in l.upper()][:6])
