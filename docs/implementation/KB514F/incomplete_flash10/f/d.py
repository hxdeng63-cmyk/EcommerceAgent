import json, os
REPO = r"E:\python\code\MultiAgent"
er = json.load(open(os.path.join(REPO, "docs", "implementation", "KB514F", "execution_report.json"), encoding="utf-8"))
for k in ("container", "file_change", "preconditions_fresh", "postconditions"):
    print("---", k, "---")
    print(json.dumps(er[k], ensure_ascii=False, indent=1)[:1800]); print()
