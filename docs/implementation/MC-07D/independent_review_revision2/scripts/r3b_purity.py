# -*- coding: utf-8 -*-
"""MC-07D-r2 step r3b: validator purity — snapshot AFTER attack injection, call, compare."""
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
    return copy.deepcopy(plan), copy.deepcopy(env), copy.deepcopy(s)

cases = []
def check(name, task, mutate_surf=None, mutate_env=None):
    plan, env, surf = load(task)
    if mutate_surf: mutate_surf(surf)
    if mutate_env: mutate_env(env)
    snap = json.dumps({"p": plan, "e": env, "s": surf}, sort_keys=True, default=str)
    validate_metric_surface(task, plan, env, surf, live_binding=live)
    after = json.dumps({"p": plan, "e": env, "s": surf}, sort_keys=True, default=str)
    cases.append({"case": name, "unmutated": snap == after})

check("pure_clean_m19", "t_m19")
check("pure_clean_m10", "t_m10")
check("pure_clean_m11", "t_m11")
check("pure_attack_m19_source", "t_m19", mutate_surf=lambda s: s["m19"].__setitem__("source", "human_gold"))
check("pure_attack_m10_policy", "t_m10", mutate_surf=lambda s: s["m10"].__setitem__("policy", "x"))
check("pure_attack_m10_block_missing", "t_m10", mutate_surf=lambda s: s.__setitem__("m10", None))
check("pure_attack_m19_env_prov", "t_m19", mutate_env=lambda e: e["raw_backend_result"]["provenance"].__setitem__("source", "human_gold"))
check("pure_attack_fake_block_m01", "t_m01", mutate_surf=lambda s: s.__setitem__("m19", {"fake": True}))
check("pure_attack_rows_tamper", "t_m19", mutate_surf=lambda s: s["rows"][0].__setitem__("ratio", 9.9))

with open(CWD / "revision2" / "results" / "r3b_purity.json", "w", encoding="utf-8") as f:
    json.dump(cases, f, ensure_ascii=False, indent=2)
print("purity cases:", len(cases), "| all unmutated:", all(c["unmutated"] for c in cases))
