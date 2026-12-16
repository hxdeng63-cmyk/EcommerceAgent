# -*- coding: utf-8 -*-
"""MC-07D step6 v2: MetricPlannerRouter + BoundedChargedCommerceModel, CONTROLLED transport (synthetic, zero HTTP)."""
import json, sys, unittest.mock
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))

from agent.unified.model import BoundedChargedCommerceModel
from agent.unified.contract import TurnBudget, new_turn_id
from agent.commerce.metric_planner import MetricPlannerRouter
from commerce_facade import CommerceCancelled

posts = []
class _Resp:
    def __init__(self, body): self.status_code = 200; self._body = body
    def json(self): return self._body
class _FakeHttpx:
    queue = []
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def post(self, url, json=None, headers=None):
        posts.append(url.split("/", 3)[-1][:24])
        content = _FakeHttpx.queue.pop(0) if _FakeHttpx.queue else "not json"
        return _Resp({"choices": [{"message": {"content": content}, "finish_reason": "stop"}], "usage": {}, "model": "controlled"})

def draft(code="M07"):
    return json.dumps({"status": "ready", "metric_code": code, "window_start": "2018-06-01", "window_end": "2018-07-01",
                       "group": "scalar", "params": {}, "clarification": "", "rationale": "controlled"})

def new_model(suffix_hex):
    b = TurnBudget(new_turn_id())
    m = BoundedChargedCommerceModel(budget=b, child_task_id="ct_" + suffix_hex)
    return b, m, MetricPlannerRouter(model=m)

res = []
patcher = unittest.mock.patch("agent.unified.model.httpx.Client", _FakeHttpx)
patcher.start()
try:
    n0 = len(posts)
    # 1 deterministic zero charge
    b1, m1, r1 = new_model("0123456789abcdef")
    o1 = r1.plan_question("M01 2018年6月按月")
    res.append({"case": "deterministic_zero_charge", "ok": o1["status"] == "ready" and o1["plan"]["metric_code"] == "M01"
                and o1["plan"]["group"] == "month" and len(posts) == n0 and m1.charged_attempts == 0
                and o1["trace"]["counters"]["deterministic"] is True and b1._chat_remaining == 12})
    # 2 same injected model, charged once via real charging path (controlled transport)
    b2, m2, r2 = new_model("fedcba9876543210")
    _FakeHttpx.queue = [draft("M07")]
    o2 = r2.plan_question("M07")
    res.append({"case": "same_model_charged_once_controlled_transport", "ok": o2["status"] == "ready" and r2.model is m2
                and o2["trace"]["model_identity"] == m2.identity() and m2.charged_attempts == 1
                and len(posts) - n0 == 1 and b2._chat_remaining == 11 and o2["trace"]["counters"]["model_attempts"] == 1,
                "transport_masked": {"path": posts[-1] if len(posts) > n0 else None, "synthetic": True}})
    n2 = len(posts)
    # 3 repair bounded (fresh child: at most one repair => 2 attempts)
    b3, m3, r3 = new_model("1111111111111111")
    _FakeHttpx.queue = ["garbage", draft("M07")]
    o3 = r3.plan_question("M07")
    res.append({"case": "repair_bounded_then_ready", "ok": o3["status"] == "ready" and o3["trace"]["counters"]["repair_used"] is True
                and m3.charged_attempts == 2 and len(posts) - n2 == 2 and o3["plan"]["metric_code"] == "M07"})
    # 4 two invalid drafts -> clarify; same-child 3rd attempt refused BEFORE transport
    b4, m4, r4 = new_model("2222222222222222")
    _FakeHttpx.queue = ["garbage", "still garbage"]
    o4 = r4.plan_question("M07")
    n4 = len(posts)
    o5 = r4.plan_question("M07")
    res.append({"case": "clarify_then_same_child_budget_refused_zero_transport", "ok": o4["status"] == "clarify"
                and o4["plan"]["clarifications"][0]["code"] == "MISSING_WINDOW" and o5["status"] == "failed"
                and (o5.get("error") or {}).get("code") == "BUDGET_EXHAUSTED" and len(posts) == n4 and m4.charged_attempts == 2})
    # 5 fresh zero budget -> refused BEFORE transport
    b5 = TurnBudget(new_turn_id(), chat_total=0)
    m5 = BoundedChargedCommerceModel(budget=b5, child_task_id="ct_" + "9" * 16)
    r5 = MetricPlannerRouter(model=m5)
    n5 = len(posts)
    o6 = r5.plan_question("M07")
    res.append({"case": "zero_budget_refused_before_http", "ok": o6["status"] == "failed"
                and (o6.get("error") or {}).get("code") == "BUDGET_EXHAUSTED" and len(posts) == n5 and m5.charged_attempts == 0})
    # 6 deadline refusal BEFORE transport (synthetic deadline, labeled)
    class DeadlineExceeded(Exception):
        code = "DeadlineExceeded"
    class FakeDeadline:
        def __init__(self): self.calls = []
        def before_request(self, what=""):
            self.calls.append(what); raise DeadlineExceeded("expired (synthetic deadline)")
        def remaining_s(self): return 0.0
    b6, m6, r6 = new_model("aaaaaaaaaaaaaaaa")
    fd = FakeDeadline()
    m6.deadline = fd
    n6 = len(posts)
    o7 = r6.plan_question("M07")
    res.append({"case": "deadline_refused_before_http", "ok": o7["status"] == "failed"
                and (o7.get("error") or {}).get("code") == "DEADLINE_EXCEEDED" and len(fd.calls) >= 1
                and fd.calls[0] == "chat:commerce_analysis" and len(posts) == n6 and m6.charged_attempts == 0})
    # 7 forbidden tokens never enter plan (deterministic, zero transport)
    b7, m7, r7 = new_model("bbbbbbbbbbbbbbbb")
    n7 = len(posts)
    o8 = r7.plan_question("M05 2018-06 status_scope=all_status; select * from commerce_dw.x /etc/passwd")
    params_ok = o8["plan"]["params"] == {"status_scope": "all_status"}
    key_blacklist = {"sql", "db", "table", "path", "database", "query"}
    no_bad_keys = key_blacklist.isdisjoint(set(o8["plan"].keys())) and key_blacklist.isdisjoint(set(o8["plan"]["params"].keys()))
    res.append({"case": "forbidden_tokens_not_in_structured_fields", "ok": o8["status"] == "ready"
                and params_ok and no_bad_keys
                and o8["trace"].get("forbidden_token_ignored") is True
                and len(posts) == n7,
                "note": "question_raw echoes user text verbatim by design; structured fields carry only whitelist params"})
    # 8 model_override passthrough (no transport)
    b8 = TurnBudget(new_turn_id())
    m8 = BoundedChargedCommerceModel(budget=b8, child_task_id="ct_" + "c" * 16, model_override="override-model-x")
    res.append({"case": "model_override_passthrough", "ok": "override-model-x" in json.dumps(m8.identity())})
    # 9 router model required / duck-typing
    ok9a = ok9b = False
    try: MetricPlannerRouter(model=None)
    except ValueError: ok9a = True
    try: MetricPlannerRouter(model=object())
    except TypeError: ok9b = True
    res.append({"case": "router_model_required", "ok": ok9a and ok9b})
    # 10 cancel before model -> CommerceCancelled, zero transport
    b10, m10, r10 = new_model("dddddddddddddddd")
    r10.cancel_check = lambda: True
    n10 = len(posts)
    try:
        r10.plan_question("M07"); ok10 = False
    except CommerceCancelled:
        ok10 = True
    res.append({"case": "cancel_before_model_zero_transport", "ok": ok10 and len(posts) == n10 and m10.charged_attempts == 0})
    # 11 unsupported without legacy / delegation with legacy (zero transport)
    b11, m11, r11 = new_model("eeeeeeeeeeeeeeee")
    n11 = len(posts)
    o11 = r11.plan_question("2018年6月和7月比较哪个月好")
    class Legacy:
        def plan_question(self, q):
            return {"status": "ready", "plan": {"chain": "monthly_ops", "params": {}}, "trace": {"counters": {"model_attempts": 1}}, "error": None}
    o12 = MetricPlannerRouter(model=m11, legacy_planner=Legacy()).plan_question("2018年6月和7月比较哪个月好")
    res.append({"case": "unsupported_or_delegate_zero_charge", "ok": o11["status"] == "unsupported"
                and o12["status"] == "ready" and o12["plan"].get("chain") == "monthly_ops"
                and o12["trace"].get("metric_router", {}).get("delegated") is True and len(posts) == n11})
finally:
    patcher.stop()

with open(CWD / "results" / "06_router_budget.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
for r in res:
    print("%-48s ok=%s %s" % (r["case"], r["ok"], {k: v for k, v in r.items() if k not in ("case", "ok")} or ""))
print("ALL_OK:", all(r["ok"] for r in res))
