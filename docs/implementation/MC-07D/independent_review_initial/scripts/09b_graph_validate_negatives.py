# -*- coding: utf-8 -*-
"""MC-07D step9b: graph validate_metric_surface pure-function negatives on real surfaces."""
import copy, json, sys
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
import commerce_metric_bridge as bridge
from agent.commerce.metric_graph import validate_metric_surface

live = bridge.verify_live_binding()

def load(task):
    rep = json.loads((CWD / "o" / task / "report.json").read_text(encoding="utf-8"))
    s = rep["metric_surface"]
    env = s["raw_query20_envelope"]
    plan = json.loads((CWD / "o" / task / "plan.json").read_text(encoding="utf-8")) if (CWD / "o" / task / "plan.json").is_file() else (rep.get("final_state") or {}).get("plan")
    if not isinstance(plan, dict) or not plan.get("metric_code"):
        plan = {"plan_id": s["plan"]["plan_id"], "chain": s["plan"]["chain"], "intent": s["plan"].get("intent"),
                "metric_code": s["plan"]["metric_code"], "metric_id": s["plan"]["metric_id"],
                "window": {"start": s["window"]["start"], "end": s["window"]["end"]},
                "group": s["grain"], "params": s["params"]}
    return plan, env, s

res = []
def neg(name, task, mutate_surface=None, mutate_env=None, mutate_plan=None, expect=None):
    plan, env, s = load(task)
    p, e, sf = copy.deepcopy(plan), copy.deepcopy(env), copy.deepcopy(s)
    if mutate_plan: mutate_plan(p)
    if mutate_env: mutate_env(e)
    if mutate_surface: mutate_surface(sf)
    problems = validate_metric_surface(task, p, e, sf, live_binding=live)
    codes = [x["code"] for x in problems]
    res.append({"case": name, "ok": bool(problems) and (expect in codes), "codes": codes[:3], "expect": expect})

def ok_case(name, task):
    plan, env, s = load(task)
    problems = validate_metric_surface(task, copy.deepcopy(plan), copy.deepcopy(env), copy.deepcopy(s), live_binding=live)
    res.append({"case": name, "ok": not problems, "codes": [x["code"] for x in problems][:3]})

ok_case("validate_clean_m19_passes", "t_m19")
ok_case("validate_clean_m10_passes", "t_m10")

def sm_m19source(sf): sf["m19"]["source"] = "human_gold"
neg("m19_source_tamper", "t_m19", mutate_surface=sm_m19source, expect="M19_SOURCE_IDENTITY_INVALID")

def sm_cov(sf): sf["coverage"] = {"labelled": 1, "eligible": 1, "coverage": 1.0}
neg("m19_coverage_mismatch", "t_m19c", mutate_surface=sm_cov, expect="M19_SOURCE_IDENTITY_INVALID")

def mp_window(p): p["window"]["start"] = "2018-05-01"
neg("plan_window_tamper", "t_m19", mutate_plan=mp_window, expect="PLAN_ENVELOPE_MISMATCH")

def me_params(e): e["params"] = dict(e.get("params") or {}, theme="embalagem")
neg("envelope_params_tamper", "t_m19", mutate_env=me_params, expect="PLAN_ENVELOPE_MISMATCH")

def me_reg(e): e["registry_sha256"] = "d" * 64
neg("envelope_registry_drift", "t_m19", mutate_env=me_reg, expect="BINDING_DRIFT")

def sm_m10policy(sf): sf["m10"]["policy"] = "some-other-policy"
neg("m10_policy_tamper", "t_m10", mutate_surface=sm_m10policy, expect="M10_POLICY_MISMATCH")

def sm_display(sf): sf["display"]["ratio_is_percent"] = True
neg("display_percent_tamper", "t_m10", mutate_surface=sm_display, expect="DISPLAY_POLICY_INVALID")

with open(CWD / "results" / "09b_graph_validate.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
for r in res:
    print("%-34s ok=%s codes=%s" % (r["case"], r["ok"], r["codes"]))
print("ALL_OK:", all(r["ok"] for r in res))
