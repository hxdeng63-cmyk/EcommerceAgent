import os
base = r"E:\python\code\MultiAgent\Temp\app514_ro_author\plan\revision2"
for fn in os.listdir(base):
    p = os.path.join(base, fn)
    if os.path.isfile(p):
        t = open(p, encoding="utf-8", errors="ignore").read()
        if "b3fbf419" in t:
            i = t.find("b3fbf419")
            print(fn, "=>", t[max(0, i - 260):i + 120].replace("\n", " | ")[:420])
            print()
