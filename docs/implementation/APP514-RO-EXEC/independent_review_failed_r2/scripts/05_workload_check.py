# -*- coding: utf-8 -*-
"""APP514 step5b: WorkloadGroupPrivs + remaining non-secret columns per verifier rule (Password column never read)."""
import glob, json, os, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roexec_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
import commerce_runtime_readonly as R

PLAN_V2_SHA = "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33"
cands = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\CommerceAgent\doris514-readonly.pending.acl_7b03212bbfb6.json"))
assert len(cands) == 1
fac = R.make_connection_factory(cands[0], expected_plan_sha256=PLAN_V2_SHA)
conn = fac(); cur = conn.cursor()
cur.execute("SHOW GRANTS FOR 'commerce_dev514_ro'@'172.20.0.1'")
cols = [d[0] for d in cur.description]
row = dict(zip(cols, [str(c) for c in cur.fetchall()[0]]))
conn.close()
SAFE = ("UserIdentity", "GlobalPrivs", "CatalogPrivs", "DatabasePrivs", "TablePrivs", "ResourcePrivs",
        "WorkloadGroupPrivs", "ComputeGroupPrivs", "CloudClusterPrivs", "CloudStagePrivs", "StorageVaultPrivs",
        "ColPrivs", "Roles", "RequireSan", "Comment")
out = {k: row.get(k) for k in SAFE}
# secret columns (Password/authentication) are present in SHOW GRANTS shape but NEVER read into artifacts
out["password_column_present_but_unread"] = "Password" in cols and "Password" not in out
out["workload_ok"] = row.get("WorkloadGroupPrivs") in ("", "None", "normal: Usage_priv")
out["col_privs_empty"] = row.get("ColPrivs") in ("", "None")
out["roles_empty_or_none"] = row.get("Roles") in ("", "None", "[]")
with open(CWD / "results" / "05b_workload_columns.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=1)[:700])
