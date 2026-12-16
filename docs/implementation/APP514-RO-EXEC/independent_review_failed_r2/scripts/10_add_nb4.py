import hashlib, json, os
from pathlib import Path
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roexec_review_v1")
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()
rp = CWD / "review.json"
r = json.load(open(rp, encoding="utf-8"))
nb4 = {"id": "NB-4", "title": "post-execution world state breaks one author planner test (expected, not a regression)",
       "detail": "tests.test_readonly_514_plan.test_cli_plan_writes_only_to_out_dir_and_no_secrets now fails deterministically: its plan path calls inspect() via the root factory against the LIVE server and select_user_name raises NEW_USER_ALREADY_EXISTS because commerce_dev514_ro was genuinely created in run acl_7b03212bbfb6. 19/20 author tests pass; the failing one documents the executed world state (account exists) and needs a fixture-level skip/stub in a future product revision. Not a code regression introduced by the EXEC revision.",
       "evidence": "results/06_author_tests.json (run=15, errors=1) + live error NEW_USER_ALREADY_EXISTS"}
if not any(x.get("id") == "NB-4" for x in r["non_blocking_findings"]):
    r["non_blocking_findings"].append(nb4)
r["limitations"].append("作者 planner CLI-plan 测试在执行后世界状态（账号已存在）下确定性失败（NEW_USER_ALREADY_EXISTS）——预期、非回归；已记 NB-4。")
with open(rp, "w", encoding="utf-8", newline="\n") as f:
    json.dump(r, f, ensure_ascii=False, indent=2)
man = {"purpose": "external binding manifest for APP514-RO-EXEC-review-1 review.json (no self-reference inside review.json)",
       "review_id": "APP514-RO-EXEC-review-1", "stage": "APP514-RO-EXEC",
       "review_json": {"path": str(rp), "sha256": sha(rp)}}
with open(CWD / "review_fingerprints.json", "w", encoding="utf-8", newline="\n") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
print("NB-4 added; review.json sha256:", man["review_json"]["sha256"])
bad = [p for p, s in r["fingerprints"].items() if not os.path.isfile(p) or sha(p) != s]
print("fingerprints:", len(r["fingerprints"]), "| all verify:", not bad)
