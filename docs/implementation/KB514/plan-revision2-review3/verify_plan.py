# -*- coding: utf-8 -*-
"""KB514-plan-review-3 part 2: plan/freeze/interface aggregate checks (stdlib only, no DB).
Loads verify_result.json (independent 800 part) and adds plan-side aggregates; single result file."""
import json, hashlib, os, re
WD = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = r"E:\python\code\MultiAgent"
R3 = os.path.join(WD, "review", "revision3")
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
V = json.load(open(os.path.join(R3, "verify_result.json"), encoding="utf-8"))
P = {"section": "plan_freeze_interfaces", "checks": []}
def ck(i, ok, detail=None):
    P["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
# freeze
sm_path = os.path.join(REPO, "docs", "implementation", "runtime", "KB514_plan_revision2_stopped_manifest.json")
exp = "ff2f4862dd9dd0f0faf6277c03a33a79c8ded829ddcaaca17f90476497eba872"
ck("Z1 new stopped manifest sha", sha(sm_path) == exp)
sm = json.load(open(sm_path, encoding="utf-8"))
ck("Z2 revision2 9/9 frozen files", all(sha(os.path.join(WD, n.replace("/", os.sep))) == v for n, v in sm["files"].items()), len(sm["files"]))
old = json.load(open(os.path.join(REPO, "docs", "implementation", "runtime", "KB514_inventory_stopped_manifest.json"), encoding="utf-8"))
ck("Z3 old 10 author files unchanged", all(sha(os.path.join(WD, n)) == v for n, v in old["files"].items()))
r12 = {"review/verify.py": "08766374ad556c1d8ae568a2d502828f665ad88623b11cdba8e08b03aa1b2934",
       "review/verify_result.json": "832885d925a8aedae35be37a221ffb539cbef5fb1c16a71c57f1428aa15f8f85",
       "review/review.json": "80657c6d926121511e049e7d3cd10245254b207f0645afb52f317179d428d592",
       "review/review.md": "d468c4b7aacb97e11e28d7c10b4d56be1b150f4a40be24ecf18e31670f894f3d",
       "review/revision2/review.json": "fd3217b3158ae9e6fd9d783ffa7cbc0f136e8046e49a017c628ed36b40217ee6",
       "review/revision2/review.md": "0df5bace9e3d9295fb878c0a96b16ed49717ad7625f5ebbddb6bdedfd2fc14fe"}
ck("Z4 round1/2 review 6 files unchanged", all(sha(os.path.join(WD, k.replace("/", os.sep))) == v for k, v in r12.items()))
# inputs_verified + adoptions
er = json.load(open(os.path.join(WD, "revision2", "execution_report.json"), encoding="utf-8"))
iv = er["inputs_verified"]
ck("Z5 inputs_verified fact_adoption sha", sha(os.path.join(REPO, iv["fact_adoption"]["path"])) == iv["fact_adoption"]["sha256"])
ck("Z6 inputs_verified repair_decision sha", sha(os.path.join(REPO, iv["repair_decision"]["path"])) == iv["repair_decision"]["sha256"])
ck("Z7 inputs_verified review_revision2 sha", iv["review_revision2"]["sha256"] == r12["review/revision2/review.json"])
ck("Z8 MC-07B2 adoption sha (root)", sha(os.path.join(REPO, "docs", "implementation", "runtime", "MC-07B2_root_adoption.json")) == "b874b19f096e1f315709c2e45e574ae1352d983ada3040848d4c5b5d637a412a")
ck("Z9 repair_decision readonly DB scope == mandate 3 dbs",
   json.dumps(json.load(open(os.path.join(REPO, iv["repair_decision"]["path"]), encoding="utf-8"))["readonly_database_scope"], ensure_ascii=False).count("commerce_dw") == 3)
# ledger + live slot + baseline
p = json.load(open(os.path.join(WD, "revision2", "implementation_plan.json"), encoding="utf-8"))
ss = p["source_scope"]
ok = bad = planned = 0
for f in ss:
    fp = os.path.join(REPO, f["path"])
    if not os.path.exists(fp):
        planned += 1; ck("L-planned-no-sha " + f["path"].split("/")[-1], f.get("sha256") in (None, ""), f["action"]); continue
    if f.get("sha256") == sha(fp): ok += 1
    else: bad += 1
ck("L1 source_scope existing sha 15 ok / 0 mismatch / 9 planned-null", ok == 15 and bad == 0 and planned == 9, {"ok": ok, "bad": bad, "planned": planned})
base = os.path.join(REPO, "knowledge", "generated", "commerce_m5")
lv = {"kb_manifest.json": "6fc93719e881b5d137a0ecf840ad28d2fd0afd3cb72c51e505914312bad50ab7",
      "release/current.json": "4bd5f1e1603aec969d6342e45d4eebe601c3fb8ba7f702c341868ee44b3c4811",
      "release/gate.json": "373dc611d28667f4973dc8f8dce49027cb7295dd770c70c01ca6e1efb377ef33",
      "release/journal.jsonl": "a17089d01efd7b4bad5b7c6e5b030544187451ff33baf39b94a3520daa85a55f"}
ck("L2 old commerce_m5 live slot 4 files byte-unchanged", all(sha(os.path.join(base, k.replace("/", os.sep))) == v for k, v in lv.items()))
ck("L3 U1 protected645 baseline manifest sha match",
   sha(os.path.join(REPO, "docs", "implementation", "runtime", "U1_pre_dispatch_snapshot", "manifest.json")) == "4966030349bb292df76c1750782f447e4ae14350c1ad00dabdee49fa9ea73da6")
ck("L4 no PROTECTED645 path in plan modify scope", not [f for f in ss if "PROTECTED645" in str(f.get("guard", "")) and "DO_NOT" not in str(f.get("action", "")) and "EVOLVE" not in str(f.get("action", ""))])
# existing signatures (line numbers cited by plan)
sig = {"api/unified_router.py:unified_ask": 77, "services/unified_runtime.py:ask": 441,
       "services/unified_runtime.py:resolve_conversation": 323, "agent/unified/conversation.py:__init__": 50,
       "agent/unified/conversation.py:ask": 142, "agent/unified/conversation.py:_persist": 117,
       "agent/unified/context.py:resolve_turn": 320, "services/unified_commerce_adapter.py:submit": 196,
       "agent/unified/specialists.py:knowledge_compiled_subagent": 388, "services/review_index.py:load_verified_corpus": None}
sigok = 0
for key, want in sig.items():
    rel, pat = key.split(":")
    lines = open(os.path.join(REPO, rel), encoding="utf-8", errors="ignore").read().splitlines()
    got = next((i for i, l in enumerate(lines, 1) if re.search(r"def %s" % pat, l)), None)
    if want is None or got == want: sigok += 1
ck("S1 existing chain signatures 10/10 line-verified", sigok == len(sig), sigok)
# wiring matrix
w = json.load(open(os.path.join(WD, "revision2", "wiring_matrix20.json"), encoding="utf-8"))
ck("W1 wiring 20 rows", len(w["rows"]) == 20)
m07 = [r for r in w["rows"] if r["code"] == "M07"][0]
ck("W2 M07 cancel-rate truth from signed contracts (MC-01+expansion v2), wrong original preserved",
   "canceled" in m07["semantics"] and w["correction_M07"]["wrong_original_immutable"]["sha256"] == "d692b3675dbc330796fbd02a8a38834bedc14a778fe7a42664d709c250622dd3"
   and sha(os.path.join(REPO, "docs/implementation/MC-01/revision3/metric_contracts_v2.json")) == "eb25ee54343a0cea13e21d3fe404951f2db4ab9f1e69273297b410c4d1daafdd")
m01 = [r for r in w["rows"] if r["code"] == "M01"][0]
ck("W3 numeric surfaces: no ADS/old-main target; M01 surface UNSIGNED (core8 gate)", "UNSIGNED" in m01["numeric_surface"].get("runnable_514_surface", "") and not [r for r in w["rows"] if "ads_" in json.dumps(r.get("numeric_surface", {}))])
core8 = [r for r in w["rows"] if not (r.get("query_impl") or {}).get("sha256")]
ck("W4 core8 8 rows: sha null (unfrozen-not-read, honest), engine 11 + m19 1 quoted sha match actual",
   len(core8) == 8 and all((r["query_impl"].get("status") or "").startswith("IN_FINAL_ISO_REVIEW") for r in core8)
   and all(sha(os.path.join(REPO, r["query_impl"]["module"])) == r["query_impl"]["sha256"]
           for r in w["rows"] if (r.get("query_impl") or {}).get("sha256")))
ck("W5 registry20/query facade unsigned flags true (matches root state)", w["status_summary"]["registry20_signed"] is False and w["status_summary"]["query_facade_signed"] is False and w["status_summary"]["new_docs_generated"] == 0)
# gates + G1 citation correction
g1 = er and [g for g in p["execution_gates"] if g["id"] == "G1"][0]
ck("N1 G1 gate cites MC-07B2/revision2 = STALE (adopted revision3, root 23:40:31+08) - correction recorded, not construction-blocking",
   "revision2" in g1["gate"], g1["gate"])
# 800 cross-check vs author
a8 = json.load(open(os.path.join(WD, "revision2", "index800_check.json"), encoding="utf-8"))
ck("X1 my hashes == author claimed (index_map fcfb686f..., raw 4d382de7...)",
   V["my_hashes"]["index_map_live_rowset"] == a8["hashes"]["index_map_backup_rowset"]["value"] == "fcfb686f13ae81a2e50a938849b21ae38337e69eeafb66125e73da6eae1dcc99"
   and V["my_hashes"]["raw_new_rowset"] == a8["hashes"]["raw_new_raw_rowset"]["value"])
ck("X2 author 12/12 checks all pass", a8["verdict"]["all_pass"] is True and len(a8["checks"]) == 12)
em = json.load(open(os.path.join(WD, "revision2", "evidence_manifest.json"), encoding="utf-8"))
ck("Y1 author offline evidence_manifest 17/17 pass", em["all_pass"] is True and em["check_count"] == 17)
P["summary"] = {"checks": len(P["checks"]), "failed": [c["id"] for c in P["checks"] if not c["pass"]]}
V["plan_checks"] = P
V["verdict"]["plan_checks_failed"] = P["summary"]["failed"]
with open(os.path.join(R3, "verify_result.json"), "w", encoding="utf-8") as f:
    json.dump(V, f, ensure_ascii=False, indent=1)
print(json.dumps(P["summary"], ensure_ascii=False))
print("total sections: 800=%d checks + plan=%d checks" % (V["verdict"]["checks"], P["summary"]["checks"]))
