import json, os
REPO = r"E:\python\code\MultiAgent"
er = json.load(open(os.path.join(REPO, "docs", "implementation", "KB514F", "execution_report.json"), encoding="utf-8"))
for k, v in er.items():
    if isinstance(v, list): print(" report.", k, "list[%d]" % len(v))
    elif isinstance(v, dict): print(" report.", k, "dict{%s}" % ",".join(list(v.keys())[:12]))
    else: print(" report.", k, "=", repr(v)[:140])
