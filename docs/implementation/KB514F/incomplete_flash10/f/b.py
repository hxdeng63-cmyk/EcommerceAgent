import json, os
REPO = r"E:\python\code\MultiAgent"
g = json.load(open(os.path.join(REPO, "docs", "implementation", "runtime", "KB514F_container_hosts_grant.json"), encoding="utf-8"))
for k, v in g.items():
    print("grant.", k, "=", (json.dumps(v, ensure_ascii=False)[:230] if isinstance(v, (dict, list)) else repr(v)[:160]))
