# -*- coding: utf-8 -*-
"""MC-07D step3: bridge pin triple-check, old-anchor SHA equality vs MC-07C, MC-07C gaps persist by SHA."""
import hashlib, json, os, re

REPO = r"E:\python\code\MultiAgent"
OLD_CWD = r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07c_registry20_independent_review_v1"

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

sys_paths = (REPO, REPO + os.sep + "services")
for p in reversed(sys_paths):
    if p in os.sys.path if hasattr(os, "sys") else False:
        pass
import sys
for p in reversed(sys_paths):
    if p not in sys.path:
        sys.path.insert(0, p)
import commerce_metric_bridge as bridge

res = {}
# a) adoption file + 5 pinned sources: bytes vs bridge constants vs MC-07D manifest vs MC-07C adoption content
man = json.load(open(REPO + r"\docs\implementation\runtime\MC-07D_stopped_manifest.json", encoding="utf-8"))
adoption_path = os.path.join(REPO, bridge.MC07C_ADOPTION["path"].replace("/", os.sep))
res["adoption_file_exists"] = os.path.isfile(adoption_path)
res["adoption_sha_matches_const"] = os.path.isfile(adoption_path) and sha256_file(adoption_path) == bridge.MC07C_ADOPTION["sha256"]
res["adoption_in_mc07d_manifest"] = bridge.MC07C_ADOPTION["path"] in man.get("immutable_source_witnesses", {}) or bridge.MC07C_ADOPTION["path"] in man.get("files", {})
adopt = json.load(open(adoption_path, encoding="utf-8")) if os.path.isfile(adoption_path) else {}
res["adoption_content_map_matches_const"] = adopt.get("source_sha256_map") == bridge.ADOPTION_SOURCE_SHA256_MAP
pins = {}
for rel, expected in bridge.ADOPTION_SOURCE_SHA256_MAP.items():
    fp = os.path.join(REPO, rel.replace("/", os.sep))
    actual = sha256_file(fp) if os.path.isfile(fp) else None
    in_manifest = (man.get("files", {}).get(rel) == expected) or (man.get("immutable_source_witnesses", {}).get(rel) == expected)
    pins[rel] = {"const": expected, "actual": actual, "bytes_match": actual == expected,
                 "in_mc07d_manifest_with_same_sha": in_manifest}
res["pin_triple_check"] = pins
res["pin_all_ok"] = all(v["bytes_match"] and v["in_mc07d_manifest_with_same_sha"] for v in pins.values())

# b) verify_live_binding() passes live (zero DB)
try:
    b = bridge.verify_live_binding()
    res["verify_live_binding_ok"] = True
    res["live_binding_surface"] = b["surface"]
    res["live_parent_dv16"] = b["parent"]["data_version"][:16]
except Exception as e:  # noqa: BLE001
    res["verify_live_binding_ok"] = False
    res["verify_live_binding_error"] = "%s:%s" % (getattr(e, "code", type(e).__name__), str(e)[:120])

# c) old anchors equality vs MC-07C scope witnesses (read-only read of old frozen scope)
sc_d = json.load(open(REPO + r"\docs\implementation\runtime\MC-07D_scope_and_ownership.json", encoding="utf-8"))
sc_c = json.load(open(REPO + r"\docs\implementation\runtime\MC-07C_scope_and_ownership.json", encoding="utf-8"))
wd, wc = sc_d.get("immutable_source_witnesses", {}), sc_c.get("immutable_source_witnesses", {})
common = sorted(set(wd) & set(wc))
diff = [k for k in common if wd[k] != wc[k]]
res["witness_common_files"] = len(common)
res["witness_sha_conflicts"] = diff
res["old_anchors_equal_mc07c"] = not diff
res["key_anchor_shas"] = {k: wd[k][:16] for k in ("services/commerce_metric_expansion/engine.py",
                                                  "services/commerce_metric_expansion/catalog.py",
                                                  "services/commerce_metric_expansion/cli.py",
                                                  "services/commerce_metric_expansion/m19_query.py",
                                                  "services/commerce_metric_expansion/core8_cand_adapter.py",
                                                  "services/commerce_knowledge.py",
                                                  "agent/commerce/graph.py",
                                                  "api/unified_router.py",
                                                  "services/unified_fact_guard.py",
                                                  "services/unified_runtime.py") if k in wd}

# d) MC-07C known gaps persist (by SHA identity, no re-execution needed)
res["mc07c_gap_loader_code_unchanged"] = wd.get("services/commerce_metric_expansion/registry20.py") == "a62ce028c0ae2860f8cc43bacab5aab805defb3db67d2135b24784553d5f9119"
em_c = REPO + r"\docs\implementation\MC-07C\evidence_manifest.json"
res["mc07c_gap_manifest_badref_persists"] = False
if os.path.isfile(em_c):
    em = json.load(open(em_c, encoding="utf-8"))
    bad = [r for r in em.get("reused_references", []) if r.get("path") == "docs/implementation/MC07A/revision3/metric_wiring_matrix.json" and not r.get("sha256")]
    res["mc07c_gap_manifest_badref_persists"] = bool(bad)
    res["mc07c_evidence_manifest_sha16"] = sha256_file(em_c)[:16]
# new MC-07D author manifest is fully valid (from step2)
ctx = json.load(open(r".\results\02_context.json", encoding="utf-8"))
res["mc07d_author_em_invalid_count"] = ctx["evidence_manifest_audit"].get("invalid_count")

# e) no MC_ROOT_NEXT in new chain sources; no CommerceModel self-construction in planner
def grep(rel, pat):
    s = open(os.path.join(REPO, rel.replace("/", os.sep)), encoding="utf-8").read()
    return len(re.findall(pat, s))
for rel in sc_d["new_files"]:
    res["noref_%s" % rel.split("/")[-1]] = {"MC_ROOT_NEXT": grep(rel, r"MC_ROOT_NEXT"),
                                            "CommerceModel\\(": grep(rel, r"CommerceModel\("),
                                            "httpx": grep(rel, r"httpx"),
                                            "requests\\.": grep(rel, r"requests\.")}

with open(r".\results\03_static_audit.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("pin_all_ok:", res["pin_all_ok"])
for k, v in pins.items():
    print("  %-58s bytes=%s manifest=%s" % (k.split("/")[-1], v["bytes_match"], v["in_mc07d_manifest_with_same_sha"]))
print("adoption: exists=%s sha_ok=%s in_manifest=%s content_map_ok=%s" % (
    res["adoption_file_exists"], res["adoption_sha_matches_const"], res["adoption_in_mc07d_manifest"], res["adoption_content_map_matches_const"]))
print("verify_live_binding_ok:", res["verify_live_binding_ok"], "parent_dv16:", res.get("live_parent_dv16"))
print("witness common:", res["witness_common_files"], "conflicts:", res["witness_sha_conflicts"][:5], "old_anchors_equal:", res["old_anchors_equal_mc07c"])
print("mc07c gaps persist: loader_code_unchanged=%s manifest_badref_persists=%s | mc07d_author_em_invalid=%s" % (
    res["mc07c_gap_loader_code_unchanged"], res["mc07c_gap_manifest_badref_persists"], res["mc07d_author_em_invalid_count"]))
print("new-chain forbidden refs:", {k.split('_',1)[1].split('.')[0]: v for k,v in res.items() if k.startswith('noref_')})
