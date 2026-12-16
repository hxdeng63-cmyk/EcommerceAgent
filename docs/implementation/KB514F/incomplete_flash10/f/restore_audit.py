import re
t = open(r"E:\python\code\MultiAgent\Temp\kb514_author\KB514F\restore_hosts.py", encoding="utf-8").read()
print("LINES:", t.count(chr(10)))
for m in re.finditer(r"def (\w+)\(([^\n]*)", t): print("  ", m.group(0)[:100])
print("--- write-capable ops ---")
for m in re.finditer(r"(open\([^)]*['\"]w|shutil\.|os\.remove|write_bytes|write_text|subprocess\.run\([^)]*tee|dd )", t):
    ls = t.rfind(chr(10), 0, m.start()) + 1
    print("  ", t[ls:t.find(chr(10), m.end())].strip()[:140])
print("--- dry-run gating ---")
for m in re.finditer(r"dry[_-]?run", t, re.I):
    ls = t.rfind(chr(10), 0, m.start()) + 1
    print("  ", t[ls:t.find(chr(10), m.end())].strip()[:150])
