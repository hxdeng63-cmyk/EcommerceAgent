# -*- coding: utf-8 -*-
"""MC-07D-r2 step r2: archive/live diff, r1 301+51 preservation check, AST-level metric_graph.py diff."""
import ast, hashlib, json, os

REPO = r"E:\python\code\MultiAgent"
OLD_CWD_MC07D = r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1"
ARCH = os.path.join(REPO, r"docs\implementation\runtime\MC-07D_revision2_source")

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

res = {"old2src": {}, "r1_301": {}, "r1_51fp": {}, "ast_diff": {}, "ok": True}

# 1) old-2-source archive: snapshot bytes == declared old shas; live differs
o2 = json.load(open(os.path.join(REPO, r"docs\implementation\runtime\MC-07D_revision2_source\manifest.json"), encoding="utf-8"))
for item in o2["files"]:
    rel, s, arch = item["path"], item["sha256"], item["archive_path"]
    ap = os.path.join(REPO, arch.replace("/", os.sep))
    lp = os.path.join(REPO, rel.replace("/", os.sep))
    snap_ok = os.path.isfile(ap) and sha256_file(ap) == s
    live_diff = os.path.isfile(lp) and sha256_file(lp) != s
    res["old2src"][rel] = {"declared_old": s[:16], "snapshot_ok": snap_ok, "live_differs": live_diff}
    res["ok"] = res["ok"] and snap_ok and live_diff

# 2) r1 301-manifest preservation: all files still byte-match except the 2 modified (whose old bytes live in archive)
man1 = json.load(open(os.path.join(REPO, r"docs\implementation\runtime\MC-07D_stopped_manifest.json"), encoding="utf-8"))
unexpected, missing_ok = [], []
for rel, s in man1.get("files", {}).items():
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    if not os.path.isfile(fp):
        unexpected.append(rel + ":missing"); continue
    if sha256_file(fp) == s:
        continue
    # drifted: must be one of the 2 modified sources and old bytes must be archived
    arch = os.path.join(ARCH, rel.replace("/", os.sep))
    if os.path.isfile(arch) and sha256_file(arch) == s:
        missing_ok.append(rel)
    else:
        unexpected.append(rel + ":drift-no-archive")
for rel, s in man1.get("immutable_source_witnesses", {}).items():
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    if os.path.isfile(fp) and sha256_file(fp) == s:
        continue
    arch = os.path.join(ARCH, rel.replace("/", os.sep))
    if os.path.isfile(arch) and sha256_file(arch) == s:
        missing_ok.append(rel)
    else:
        unexpected.append(rel + ":drift-no-archive")
res["r1_301"] = {"drifted_with_archive": missing_ok, "unexpected_drift": unexpected,
                 "ok": not unexpected and sorted(missing_ok) == ["agent/commerce/metric_graph.py", "tests/test_metric_chain_integration.py"]}
res["ok"] = res["ok"] and res["r1_301"]["ok"]

# 3) my review-1 51 fingerprints: all verify except the 2 modified files
rev1 = json.load(open(os.path.join(OLD_CWD_MC07D, "review.json"), encoding="utf-8"))
res["review1_sha_intact"] = hashlib.sha256(open(os.path.join(OLD_CWD_MC07D, "review.json"), "rb").read()).hexdigest() == \
    "f07833e2f958a176dc54a8a3033f92ff8957a5fcf1285d2a40ca1f5de09ba31f"
fp_ok, fp_drift_archived, fp_bad = 0, [], []
for p, s in rev1.get("fingerprints", {}).items():
    if not os.path.isfile(p):
        fp_bad.append(p + ":missing"); continue
    if sha256_file(p) == s:
        fp_ok += 1; continue
    arch = os.path.join(ARCH, p.replace(REPO + os.sep, ""))
    if os.path.isfile(arch) and sha256_file(arch) == s:
        fp_drift_archived.append(os.path.basename(p))
    else:
        fp_bad.append(p + ":drift-no-archive")
res["r1_51fp"] = {"total": len(rev1.get("fingerprints", {})), "still_ok": fp_ok,
                  "drifted_archived": fp_drift_archived, "bad": fp_bad,
                  "ok": not fp_bad and sorted(fp_drift_archived) == ["metric_graph.py", "test_metric_chain_integration.py"]}
res["ok"] = res["ok"] and res["r1_51fp"]["ok"] and res["review1_sha_intact"]

# 4) AST diff: metric_graph.py archive(r1) vs live(r2) — only validate_metric_surface may differ
old_src = open(os.path.join(ARCH, "agent/commerce/metric_graph.py"), encoding="utf-8").read()
new_src = open(os.path.join(REPO, r"agent\commerce\metric_graph.py"), encoding="utf-8").read()
t_old = ast.parse(old_src); t_new = ast.parse(new_src)

def func_map(tree):
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = ast.dump(node)
    return out

f_old, f_new = func_map(t_old), func_map(t_new)
same = sorted(k for k in f_old if k in f_new and f_old[k] == f_new[k])
changed = sorted(k for k in f_old if k in f_new and f_old[k] != f_new[k])
removed = sorted(k for k in f_old if k not in f_new)
added = sorted(k for k in f_new if k not in f_old)
# non-function top-level statements diff (imports/constants/classes)
top_old = [ast.dump(n) for n in t_old.body if not isinstance(n, ast.FunctionDef)]
top_new = [ast.dump(n) for n in t_new.body if not isinstance(n, ast.FunctionDef)]
res["ast_diff"] = {"functions_same_count": len(same), "changed": changed, "removed": removed, "added": added,
                   "nonfunc_top_differs": top_old != top_new,
                   "module_docstring_same": ast.get_docstring(t_old) == ast.get_docstring(t_new)}
res["ast_diff"]["only_validate_metric_surface_changed"] = (changed == ["validate_metric_surface"] and not removed and not added)
res["ok"] = res["ok"] and res["ast_diff"]["only_validate_metric_surface_changed"]

# 5) same AST diff for the test file (author also modified tests; scope says allowed)
old_t = open(os.path.join(ARCH, "tests/test_metric_chain_integration.py"), encoding="utf-8").read()
new_t = open(os.path.join(REPO, r"tests\test_metric_chain_integration.py"), encoding="utf-8").read()
ft_old, ft_new = func_map(ast.parse(old_t)), func_map(ast.parse(new_t))
changed_t = sorted(k for k in ft_old if k in ft_new and ft_old[k] != ft_new[k])
added_t = sorted(k for k in ft_new if k not in ft_old)
removed_t = sorted(k for k in ft_old if k not in ft_new)
res["ast_diff_test_file"] = {"changed": changed_t, "added": added_t, "removed": removed_t}

with open(r".\revision2\results\r2_ast_diff.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("old2src:", json.dumps(res["old2src"], ensure_ascii=False))
print("r1_301 drifted_with_archive:", missing_ok, "| unexpected:", unexpected or "none", "| ok:", res["r1_301"]["ok"])
print("review1 sha intact:", res["review1_sha_intact"], "| 51fp: ok=%d archived=%s bad=%s" % (fp_ok, fp_drift_archived, fp_bad))
print("AST metric_graph: same=%d changed=%s removed=%s added=%s top_differs=%s docstring_same=%s" % (
    len(same), changed, removed, added, res["ast_diff"]["nonfunc_top_differs"], res["ast_diff"]["module_docstring_same"]))
print("AST test file: changed=%s added=%s removed=%s" % (changed_t, added_t, removed_t))
print("ONLY validate_metric_surface changed:", res["ast_diff"]["only_validate_metric_surface_changed"])
print("overall ok:", res["ok"])
