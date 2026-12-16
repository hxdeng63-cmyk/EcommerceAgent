# -*- coding: utf-8 -*-
"""APP514-r2 step2: plan v2 self-consistency, old-plan preservation, r1 freeze/peer preservation, source diff summary."""
import ast, hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
OLD_CWD = r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\app514_roplan_review_v1"
ARCH = os.path.join(REPO, r"docs\implementation\runtime\APP514_RO_PLAN_revision2_source")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

res = {"ok": True}

# 1) plan v2 checks
pv = json.load(open(REPO + r"\docs\implementation\APP514-RO-PLAN\revision2\plan.json", encoding="utf-8"))
target_for_hash = {k: v for k, v in pv["target"].items() if k != "doris_version"}
body = json.dumps({"version": pv["version"], "target": target_for_hash, "privileges": pv["privileges"], "statements": pv["statements"]},
                  ensure_ascii=False, sort_keys=True)
res["plan_v2_sha_recomputed"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
res["plan_v2_sha_declared"] = pv.get("plan_sha256")
res["plan_v2_sha_match"] = res["plan_v2_sha_recomputed"] == res["plan_v2_sha_declared"]
res["plan_v2_sha_matches_report"] = res["plan_v2_sha_declared"] == "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33"
res["plan_v2_version"] = pv.get("version")
res["plan_v2_account_host"] = (pv.get("target") or {}).get("account_host")
res["plan_v2_network_hosts"] = (pv.get("target") or {}).get("network_hosts")
res["plan_v2_host_verified"] = (pv.get("target") or {}).get("host_verified")
res["plan_v2_host_requires_verification"] = (pv.get("target") or {}).get("host_requires_verification")
res["plan_v2_user"] = (pv.get("target") or {}).get("user")
objs = [(o["db"], o["object"]) for o in (pv.get("privileges") or {}).get("select_objects", [])]
res["plan_v2_objects_n"] = len(objs)
res["plan_v2_objects"] = ["%s.%s" % (d, o) for d, o in objs]
def _stmt_sha(s):
    if s.get("kind") == "rule_check_not_sql":
        return hashlib.sha256(("rule:" + s["rule"]).encode("utf-8")).hexdigest()
    text = s.get("sql") or (";" + chr(10)).join(g["sql"] for g in s.get("grants", []))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
res["plan_v2_stmt_sha_recompute"] = all(_stmt_sha(s) == s["sha256"] for s in pv.get("statements", []))
res["plan_v2_seq4_nonempty_sha"] = next((s for s in pv["statements"] if s.get("action") == "VERIFY_READBACK"), {}).get("sha256") != hashlib.sha256(b"").hexdigest()
grant_lines = [g["sql"] for s in pv["statements"] for g in s.get("grants", [])]
res["plan_v2_grants_all_target_account_host"] = all(("'@'%s'" % res["plan_v2_account_host"]) in g for g in grant_lines)
res["plan_v2_grants_n"] = len(grant_lines)
# statement-level: account host in CREATE USER too
cu = [s["sql"] for s in pv["statements"] if s.get("action") == "CREATE_USER"]
res["plan_v2_create_user_host_ok"] = bool(cu) and res["plan_v2_account_host"] in cu[0] and ("@127.0.0.1" not in cu[0])
res["plan_v2_network_hosts_loopback_only"] = set(res.get("plan_v2_network_hosts") or []) <= {"127.0.0.1", "localhost", "::1"}
ho = json.load(open(REPO + r"\Temp\app514_ro_author\plan\revision2\host_observation.json", encoding="utf-8"))
res["host_observation_values"] = {"user_function": ho.get("user_function"), "fe_observed_source_host": ho.get("fe_observed_source_host")}
res["host_verified_chain_ok"] = (res["plan_v2_host_verified"] == ho.get("observation_sha256")
                                 and ho.get("fe_observed_source_host") == res["plan_v2_account_host"])
ho2 = {k: v for k, v in ho.items() if k != "observation_sha256"}
res["host_verified_canonical_recompute"] = hashlib.sha256(json.dumps(ho2, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]
res["ok"] = res["ok"] and res["plan_v2_sha_match"] and res["plan_v2_sha_matches_report"] and res["plan_v2_grants_all_target_account_host"]

# 2) old r1 plan NOT overwritten
old_plan = REPO + r"\docs\implementation\APP514-RO-PLAN\plan.json"
res["old_plan_sha_now"] = sha256_file(old_plan)
op = json.load(open(old_plan, encoding="utf-8"))
res["old_plan_sha_field"] = op.get("plan_sha256")
res["old_plan_intact"] = res["old_plan_sha_field"] == "f8647a54c2997fb6262cf5f01b94a18892bbcb862f966e7512edbbe3bb49e5ca" \
    and res["old_plan_sha_now"] == hashlib.sha256(open(old_plan, "rb").read()).hexdigest()
res["old_planned_sql_intact"] = sha256_file(REPO + r"\docs\implementation\APP514-RO-PLAN\planned_statements.sql") == \
    json.load(open(REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_stopped_manifest.json", encoding="utf-8"))["files"]["docs/implementation/APP514-RO-PLAN/planned_statements.sql"]
res["ok"] = res["ok"] and res["old_plan_intact"] and res["old_planned_sql_intact"]

# 3) r1 freeze preservation (27 files): only 4 modified sources drift (archived); others identical
man1 = json.load(open(REPO + r"\docs\implementation\runtime\APP514_RO_PLAN_stopped_manifest.json", encoding="utf-8"))
unexpected = []
for bucket in ("files", "immutable_source_witnesses"):
    for rel, s in man1.get(bucket, {}).items():
        fp = os.path.join(REPO, rel.replace("/", os.sep))
        if not os.path.isfile(fp):
            unexpected.append(rel + ":missing"); continue
        if sha256_file(fp) == s:
            continue
        arch = os.path.join(ARCH, rel.replace("/", os.sep))
        if os.path.isfile(arch) and sha256_file(arch) == s:
            continue
        unexpected.append(rel + ":drift-no-archive")
res["r1_freeze_preserved"] = not unexpected
res["r1_unexpected_drift"] = unexpected[:8]
res["ok"] = res["ok"] and res["r1_freeze_preserved"]

# 4) my review-1 fingerprints (41): verify except the 4 archived sources
rev1 = json.load(open(os.path.join(OLD_CWD, "review.json"), encoding="utf-8"))
res["review1_sha_intact"] = sha256_file(os.path.join(OLD_CWD, "review.json")) == "f34f943f04667ec22fc80595a754b27e5cfbc381cc57c855c7a0a43efb7c77b9"
fp_ok, fp_arch, fp_bad = 0, [], []
for p, s in rev1.get("fingerprints", {}).items():
    if not os.path.isfile(p):
        fp_bad.append(p + ":missing"); continue
    if sha256_file(p) == s:
        fp_ok += 1; continue
    arch = os.path.join(ARCH, p.replace(REPO + os.sep, ""))
    if os.path.isfile(arch) and sha256_file(arch) == s:
        fp_arch.append(os.path.basename(p))
    else:
        fp_bad.append(p + ":drift-no-archive")
res["review1_fp"] = {"ok_count": fp_ok, "archived": sorted(fp_arch), "bad": fp_bad}
res["ok"] = res["ok"] and not fp_bad and sorted(fp_arch) == sorted(["commerce_runtime_readonly.py", "prepare_readonly_514.py", "test_commerce_runtime_readonly.py", "test_readonly_514_plan.py"])

# 5) source diff summary (functions changed/added per file)
def func_map(tree):
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = ast.dump(node)
    return out
DIFF = {}
for rel in ("services/commerce_runtime_readonly.py", "ops/doris/prepare_readonly_514.py",
            "tests/test_commerce_runtime_readonly.py", "tests/test_readonly_514_plan.py"):
    old_src = open(os.path.join(ARCH, rel.replace("/", os.sep)), encoding="utf-8").read()
    new_src = open(os.path.join(REPO, rel.replace("/", os.sep)), encoding="utf-8").read()
    fo, fn = func_map(ast.parse(old_src)), func_map(ast.parse(new_src))
    changed = sorted(k for k in fo if k in fn and fo[k] != fn[k])
    added = sorted(k for k in fn if k not in fo)
    removed = sorted(k for k in fo if k not in fn)
    top_o = [ast.dump(n) for n in ast.parse(old_src).body if not isinstance(n, ast.FunctionDef)]
    top_n = [ast.dump(n) for n in ast.parse(new_src).body if not isinstance(n, ast.FunctionDef)]
    DIFF[rel.split("/")[-1]] = {"changed": changed, "added": added, "removed": removed, "nonfunc_top_differs": top_o != top_n}
res["source_diff"] = DIFF

with open(r".\results\02_plan_v2_and_preservation.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("plan v2 sha match:", res["plan_v2_sha_match"], "== report:", res["plan_v2_sha_matches_report"])
print("plan v2 version/account_host/user:", res["plan_v2_version"], res["plan_v2_account_host"], res["plan_v2_user"])
print("objects:", res["plan_v2_objects_n"], "| grants:", res["plan_v2_grants_n"], "| grants host ok:", res["plan_v2_grants_all_target_account_host"], "| create user ok:", res["plan_v2_create_user_host_ok"])
print("stmt shas recompute:", res["plan_v2_stmt_sha_recompute"], "| host_requires_verification:", res["plan_v2_host_requires_verification"])
print("old plan intact:", res["old_plan_intact"], "| old planned_sql intact:", res["old_planned_sql_intact"])
print("r1 freeze preserved:", res["r1_freeze_preserved"], res["r1_unexpected_drift"])
print("review1 sha intact:", res["review1_sha_intact"], "| fp ok/arch/bad:", res["review1_fp"]["ok_count"], res["review1_fp"]["archived"], res["review1_fp"]["bad"])
for k, v in DIFF.items():
    print("DIFF %-38s changed=%s added=%s removed=%s top=%s" % (k, v["changed"], v["added"], v["removed"], v["nonfunc_top_differs"]))
print("overall ok:", res["ok"])
