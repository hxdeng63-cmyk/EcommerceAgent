import json, os
REPO = r"E:\python\code\MultiAgent"
T = os.path.join(REPO, "Temp", "kb514_author", "KB514F")
for n in ("hosts_plan.json", "hosts_apply_journal.json", "postconditions.json", "final_state.json"):
    d = json.load(open(os.path.join(T, n), encoding="utf-8"))
    print("---", n, "---")
    print(json.dumps(d, ensure_ascii=False, indent=1)[:1500]); print()
