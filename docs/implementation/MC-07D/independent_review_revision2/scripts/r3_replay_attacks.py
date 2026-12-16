# -*- coding: utf-8 -*-
"""MC-07D-r2 step r3: replay & extend the NB-3 attack matrix on the FIXED validate_metric_surface.
Deep-copy hygiene: surface/env/plan mutated independently; real first-review surfaces used as bases."""
import copy, json, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
import commerce_metric_bridge as bridge
from agent.commerce.metric_graph import validate_metric_surface

O = CWD / "o"
live = bridge.verify_live_binding()

def load(task):
    rep = json.loads((O / task / "report.json").read_text(encoding="utf-8"))
    s = rep["metric_surface"]
    env = s["raw_query20_envelope"]
    plan = {"plan_id": s["plan"]["plan_id"], "chain": s["plan"]["chain"],
            "metric_code": s["plan"]["metric_code"], "metric_id": s["plan"]["metric_id"],
            "window": {"start": s["window"]["start"], "end": s["window"]["end"]},
            "group": s["grain"], "params": copy.deepcopy(s["params"])}
    return plan, env, s

results = []
def run_case(name, task, expect_any=None, expect_none=False, mut_surf=None, mut_env=None, mut_plan=None):
    plan, env, surf = load(task)
    p, e, sf = copy.deepcopy(plan), copy.deepcopy(env), copy.deepcopy(surf)
    pre = json.dumps({"p": p, "e": e, "s": sf}, sort_keys=True, default=str)
    if mut_surf: mut_surf(sf)
    if mut_env: mut_env(e)
    if mut_plan: mut_plan(p)
    problems = validate_metric_surface(task, p, e, sf, live_binding=live)
    codes = [x["code"] for x in problems]
    post = json.dumps({"p": p, "e": e, "s": sf}, sort_keys=True, default=str)
    if expect_none:
        ok = not problems
    elif expect_any:
        ok = bool(problems) and any(c in codes for c in expect_any)
    else:
        ok = bool(problems)
    results.append({"case": name, "task": task, "ok": ok, "codes": codes[:4],
                    "expect": expect_any or ("NONE" if expect_none else "ANY_REFUSAL"),
                    "inputs_mutated_by_validator": pre != post})

# ---- positive controls: real shapes (theme None allowed; non-corresponding None allowed) must pass ----
for t in ("t_m19", "t_m19c", "t_m10", "t_m10null", "t_m11", "t_m01", "t_m18", "t_m07", "t_m05"):
    run_case("clean_pass_" + t, t, expect_none=True)

# ---- M19 surface block attacks (real t_m19 base) ----
def ms(fn):
    def _m(sf): fn(sf["m19"])
    return _m
run_case("m19_source_human_gold", "t_m19", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=ms(lambda b: b.__setitem__("source", "human_gold")))
run_case("m19_source_rules_v1", "t_m19", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=ms(lambda b: b.__setitem__("source", "rules_v1")))
run_case("m19_measure_coverage", "t_m19", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=ms(lambda b: b.__setitem__("measure", "coverage")))
run_case("m19_theme_set", "t_m19", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=ms(lambda b: b.__setitem__("theme", "atraso_entrega")))
run_case("m19_rules_sha_tamper", "t_m19", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=ms(lambda b: b.__setitem__("rules_sha256", "f" * 64)))
run_case("m19_run_id_tamper", "t_m19", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=ms(lambda b: b.__setitem__("run_id", "fake_run")))
run_case("m19_binding_sha_tamper", "t_m19", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=ms(lambda b: b.__setitem__("binding_sha256", "e" * 64)))
run_case("m19_multilabel_false", "t_m19", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=ms(lambda b: b.__setitem__("multi_label_sum_may_exceed_one", False)))
run_case("m19_statement_tamper", "t_m19", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=ms(lambda b: b.__setitem__("statement", "human gold acceptable")))
run_case("m19_block_missing", "t_m19", expect_any=["DESC_BLOCK_MISSING"], mut_surf=lambda sf: sf.__setitem__("m19", None))
run_case("m19_key_missing", "t_m19", expect_any=["DESC_BLOCK_MISSING_KEY"], mut_surf=ms(lambda b: b.pop("binding_sha256")))
run_case("m19_key_extra", "t_m19", expect_any=["DESC_BLOCK_UNKNOWN_KEY"], mut_surf=ms(lambda b: b.__setitem__("gold_note", "x")))
# env-side provenance attacks
def me_m19prov(e):
    e["raw_backend_result"]["provenance"]["source"] = "human_gold"
run_case("m19_env_prov_source_human_gold", "t_m19", expect_any=["M19_PROVENANCE_IDENTITY_INVALID", "M19_SOURCE_IDENTITY_INVALID", "PROVENANCE_NOT_CONSERVED"], mut_env=me_m19prov)
def me_m19rules(e):
    e["raw_backend_result"]["provenance"]["rules_sha256"] = "f" * 64
run_case("m19_env_prov_rules_tamper", "t_m19", expect_any=["M19_PROVENANCE_IDENTITY_INVALID", "PROVENANCE_NOT_CONSERVED"], mut_env=me_m19rules)

# ---- M10 surface block attacks (real t_m10 base) ----
run_case("m10_policy_tamper", "t_m10", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=lambda sf: sf["m10"].__setitem__("policy", "some-other-policy"))
run_case("m10_base_period_tamper", "t_m10", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=lambda sf: sf["m10"].__setitem__("base_period_ym", "2018-04"))
run_case("m10_series_window_tamper", "t_m10", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=lambda sf: sf["m10"].__setitem__("series_window", {"start": "2018-04-01", "end": "2018-07-01", "right_open": True}))
run_case("m10_min_orders_tamper", "t_m10", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=lambda sf: sf["m10"].__setitem__("min_orders_both_sides", 999))
run_case("m10_block_missing", "t_m10", expect_any=["DESC_BLOCK_MISSING"], mut_surf=lambda sf: sf.__setitem__("m10", None))
run_case("m10_key_missing", "t_m10", expect_any=["DESC_BLOCK_MISSING_KEY"], mut_surf=lambda sf: sf["m10"].pop("base_period_ym"))
run_case("m10_key_extra", "t_m10", expect_any=["DESC_BLOCK_UNKNOWN_KEY"], mut_surf=lambda sf: sf["m10"].__setitem__("note", "x"))
def me_m10prov(e):
    e["raw_backend_result"]["provenance"]["policy"] = "drifted-policy"
run_case("m10_env_prov_policy_tamper", "t_m10", expect_any=["M10_PROVENANCE_IDENTITY_INVALID", "M10_POLICY_MISMATCH", "PROVENANCE_NOT_CONSERVED"], mut_env=me_m10prov)

# ---- M11 same-class conservation ----
run_case("m11_denominator_tamper", "t_m11", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=lambda sf: sf["m11"].__setitem__("denominator", 1))
run_case("m11_d07_sha_tamper", "t_m11", expect_any=["DESC_BLOCK_MISMATCH"], mut_surf=lambda sf: sf["m11"].__setitem__("d07_reference_sha256", "d" * 64))
run_case("m11_key_extra", "t_m11", expect_any=["DESC_BLOCK_UNKNOWN_KEY"], mut_surf=lambda sf: sf["m11"].__setitem__("note", "x"))
def me_m11prov(e):
    e["raw_backend_result"]["provenance"]["d07_reference_sha256"] = "d" * 64
run_case("m11_env_prov_d07_tamper", "t_m11", expect_any=["M11_PROVENANCE_IDENTITY_INVALID", "PROVENANCE_NOT_CONSERVED"], mut_env=me_m11prov)

# ---- non-corresponding metric fake blocks ----
for blk in ("m19", "m10", "m11"):
    run_case("fake_block_%s_on_M01" % blk, "t_m01", expect_any=["DESC_BLOCK_NOT_ALLOWED_FOR_METRIC"],
             mut_surf=lambda sf, blk=blk: sf.__setitem__(blk, {"fake": True}))
run_case("fake_m10_on_M19", "t_m19", expect_any=["DESC_BLOCK_NOT_ALLOWED_FOR_METRIC"],
         mut_surf=lambda sf: sf.__setitem__("m10", {"policy": "x"}))
run_case("fake_m11_on_M10", "t_m10", expect_any=["DESC_BLOCK_NOT_ALLOWED_FOR_METRIC"],
         mut_surf=lambda sf: sf.__setitem__("m11", {"denominator": 1}))

# ---- pins not weakened (original checks intact) ----
run_case("pin_env_params_source_human_gold", "t_m19", expect_any=["M19_SOURCE_IDENTITY_INVALID"],
         mut_env=lambda e: e["params"].__setitem__("source", "human_gold"))
run_case("pin_surface_registry_sha", "t_m19", expect_any=["BINDING_DRIFT"],
         mut_surf=lambda sf: sf["registry"].__setitem__("sha256", "f" * 64))
run_case("pin_rows_tamper", "t_m19", expect_any=["PROVENANCE_NOT_CONSERVED"],
         mut_surf=lambda sf: sf["rows"][0].__setitem__("ratio", 9.9))

with open(CWD / "revision2" / "results" / "r3_replay_attacks.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
fails = [r for r in results if not r["ok"]]
mut = [r["case"] for r in results if r.get("inputs_mutated_by_validator")]
print("cases:", len(results), "| failed:", len(fails), "| validator_mutated_inputs:", mut or "none")
for r in fails:
    print("FAIL", r["case"], "task=", r["task"], "codes=", r["codes"], "expect=", r["expect"])
print("ALL_OK:", not fails)
