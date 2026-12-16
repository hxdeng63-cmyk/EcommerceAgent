# -*- coding: utf-8 -*-
"""U1-00 探针 P6-P10：注入接缝/预算/namespace/传输/许可（所有权：
docs/implementation/U1-00/probes/，A）。

P6  契约常量一致性 + TurnBudget 角色分桶（rev2，U1-00-PRE-B1 修复口径）：
    TaskState/迁移 == services/commerce_tasks.py 实际常量；Turn.deadline_s == TURN_DEADLINE_S；
    真实角色分布 supervisor4+knowledge2+research2+commerce子任务2×2 = 全turn12：
    角色单独超限（第5次 supervisor 而全局尚有余额）被拒；两个不同真实子任务各2、各第3被拒；
    第3个不同子任务被拒；跨线程竞争恰4过不超限；失败已扣不退（无退款API）；
    未知role/缺child_id/nonce变体显式ValueError拒绝；所有拒绝零副作用（余额/分桶/台账不变、
    不触发传输）。rev1『同key连调12』口径已废弃（原证据 seams_probe_result.json 保留不覆盖）；
P7  v3 注入接缝（真实代码、离线）：build_v3_planner(model=<FIXTURE>) 返回携带 fixture
    模型与 policy_v3 元数据的真实 CommercePlanner，经 plan_question 离线产出契约合法
    unsupported 哨兵 plan（FIXTURE draft，无真实 LLM）；production_runner_v3(planner=…)
    接缝=源级机械核验（kw.pop('planner')→surface_v2 转调行在场+签名核验；不实际执行
    业务链，避免 U1-00 越阶段施工）；
P8  conversation namespace 隔离（真实 TaskStore/EventStore/AtomicStore，临时目录）：
    每会话固定独占 tasks+events 两库（同 _system 目录）；同库同题 dedup_existing、
    跨库同题各自新建 task_id（互不可见=隔离）；AtomicStore 终态+事件单事务；
P9  自持 HTTP 传输边界（R2-N2）：FIXTURE adapter 自建 httpx.Client(trust_env=False,
    Timeout(30.0, connect=5.0))；契约常量 connect<=5/read<=30 断言；本地回环 fixture
    HTTP 服务器验证：请求前扣账→真实请求；probe 级短读界触发 ReadTimeout→记
    MODEL_UNAVAILABLE（不重标成功）；全程无全局 monkeypatch（httpx 默认超时前后一致）；
P10 许可观测（R2-N3）：真实 TaskStore 行状态驱动 fixture PermitLedger（容量=2）：
    running+cancel_requested=1 → 不释放；runner 真实退出+持久终态 → 释放；未启动提交
    异常 → 独立安全释放；容量 2 全占时第三申请被拒。

全部 FIXTURE 元素在 evidence JSON 中逐节标注（fixture_elements / real_code_paths）。
退出码 0=全部断言过。探针零外网、零业务 SQL/RAG/真实模型调用。
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for p in (str(REPO / "services"), str(REPO), str(REPO / "agent")):
    if p not in sys.path:
        sys.path.insert(0, p)

import httpx  # noqa: E402

from agent.unified import contract as C  # noqa: E402

EVIDENCE_DIR = Path(__file__).resolve().parent / "evidence"


# ---------------------------------------------------------------------------
# P6
# ---------------------------------------------------------------------------
def p6_contract_and_budget(result: dict, failures: list, ck) -> None:
    import commerce_tasks as ct5  # 真实 M5 任务存储模块（只读常量比对）

    sec: dict = {"fixture_elements": ["TurnBudget 调用方为探针模拟路径（真实角色分布）"],
                  "real_code_paths": ["services/commerce_tasks.py 常量",
                                       "agent/unified/contract.py TurnBudget（唯一权威实现）"],
                  "rev2_note": "rev1 的『同 key 连调 12 次』口径在 U1-00-PRE-B1 修复后不再正确："
                                "chat 预算现强制角色分桶（supervisor4/knowledge2/research2/"
                                "commerce每子任务2，分桶键=commerce_analysis:<真实child_task_id>）"
                                "+全turn总额12。旧证据 seams_probe_result.json 原样保留（root 已封存），"
                                "本 rev2 以真实角色分布 4+2+2+2+2 重写断言。"}
    # 常量一致性
    ok_term = set(ct5.TERMINAL_STATES) == set(C.TaskState.TERMINAL)
    ok_trans = {k: list(v) for k, v in ct5._TRANSITIONS.items()} == \
        {k: list(v) for k, v in C.TaskState.TRANSITIONS.items()}
    deadline_eq = (C.TURN_DEADLINE_S == 180.0 and C.Turn("turn_" + "0" * 32,
                   conversation_id="conv_" + "0" * 32, seq=1, user_utterance="u").deadline_s
                   == C.TURN_DEADLINE_S)
    ck(ok_term, "P6 TaskState.TERMINAL 与 commerce_tasks 不一致")
    ck(ok_trans, "P6 TaskState.TRANSITIONS 与 commerce_tasks._TRANSITIONS 不一致")
    ck(deadline_eq, "P6 Turn.deadline_s 与 TURN_DEADLINE_S 不一致")
    ck(C.CONNECT_TIMEOUT_S <= 5.0 and C.READ_TIMEOUT_S <= 30.0,
        "P6 传输常量不满足 connect<=5/read<=30")
    ck(C.GLOBAL_GRAPH_CAPACITY == 2, "P6 全局容量!=2")
    ck(C.CHAT_BUDGET_BY_ROLE == {"supervisor": 4, "business_knowledge": 2,
                                  "web_research": 2, "commerce_analysis": 2},
        "P6 CHAT_BUDGET_BY_ROLE 值与方案§3.4不符")
    ck(C.COMMERCE_CHILDREN_PER_TURN == 2, "P6 Commerce 子任务上限!=2")
    sec["task_state_consistent"] = ok_term and ok_trans
    sec["deadline_consistent"] = deadline_eq
    sec["budget_constants"] = {
        "capability_submit": C.CAPABILITY_SUBMIT_BUDGET_PER_TURN,
        "tool_total": C.TOOL_CALL_BUDGET_PER_TURN,
        "chat_total": C.CHAT_REQUEST_BUDGET_PER_TURN,
        "chat_by_role": C.CHAT_BUDGET_BY_ROLE,
        "commerce_children_per_turn": C.COMMERCE_CHILDREN_PER_TURN,
        "connect_s": C.CONNECT_TIMEOUT_S, "read_s": C.READ_TIMEOUT_S,
        "turn_deadline_s": C.TURN_DEADLINE_S, "global_capacity": C.GLOBAL_GRAPH_CAPACITY}

    # ---- 真实角色分布 4+2+2+2+2 = 12（B1 修复口径） ----
    turn_id = C.new_turn_id()
    budget = C.TurnBudget.register(C.TurnBudget(turn_id))
    b2 = C.TurnBudget.for_turn(turn_id)
    ck(b2 is budget, "P6 TurnBudget.for_turn 未取到注册的同一对象")
    child1, child2 = "ct_" + "a" * 16, "ct_" + "b" * 16
    transport_calls = {"supervisor": 0, "business_knowledge": 0, "web_research": 0,
                        "commerce_analysis": 0}

    def http_path(role, child=None):
        budget.charge_chat(role, child_task_id=child)   # ①发起前原子扣账
        transport_calls[role] += 1                       # ②（模拟）真实 HTTP

    def expect_reject(role, child, why):
        """拒绝必须零副作用：余额/分桶/台账不变、不触发传输。"""
        before = budget.snapshot()
        ledger_n = len(budget.ledger)
        raised = False
        try:
            http_path(role, child)
        except C.BudgetExhausted:
            raised = True
        except ValueError:
            raised = True
        after = budget.snapshot()
        ck(raised, f"P6 拒绝未抛出: {why}")
        ck(after["chat_remaining"] == before["chat_remaining"] and
            after["chat_role_used"] == before["chat_role_used"] and
            len(budget.ledger) == ledger_n,
            f"P6 拒绝产生副作用: {why}")
        return raised

    # ① supervisor x4（桶满）
    for _ in range(4):
        http_path("supervisor")
    # ② 第5次 supervisor：全局尚有余额(8)但分桶超限 → 拒绝（PRE-B1 核心断言）
    expect_reject("supervisor", None, "supervisor 第5次应因分桶超限被拒（全局仍有余额）")
    ck(transport_calls["supervisor"] == 4, "P6 supervisor 分桶拒绝后传输仍被调用")
    ck(budget.chat_bucket_state("supervisor")["used"] == 4, "P6 supervisor 桶计数异常")
    # ③ knowledge x2；第3次拒绝
    for _ in range(2):
        http_path("business_knowledge")
    expect_reject("business_knowledge", None, "knowledge 第3次应被拒")
    # ④ research x2；第3次拒绝
    for _ in range(2):
        http_path("web_research")
    expect_reject("web_research", None, "research 第3次应被拒")
    # ⑤ 两个不同真实子任务各2；各第3次拒绝；第3个子任务被拒
    for child in (child1, child2):
        for _ in range(2):
            http_path("commerce_analysis", child)
        expect_reject("commerce_analysis", child, f"{child} 第3次应被拒")
    child3 = "ct_" + "c" * 16
    expect_reject("commerce_analysis", child3, "第3个 Commerce 子任务应被拒")
    # ⑥ 全局恰 12 用尽；此后任何角色再拒（分桶+总额双因）
    snap = budget.snapshot()
    ck(snap["chat_remaining"] == 0, "P6 真实角色分布后全局余量应=0")
    ck(sum(snap["chat_role_used"].values()) == 12, "P6 分桶合计!=12")
    expect_reject("supervisor", None, "全局耗尽后 supervisor 再拒")
    expect_reject("commerce_analysis", child1, "全局耗尽后 commerce 再拒")
    keys = [rec.key for rec in budget.ledger]
    ck(keys.count("supervisor") == 4 and keys.count("business_knowledge") == 2
        and keys.count("web_research") == 2
        and keys.count(f"commerce_analysis:{child1}") == 2
        and keys.count(f"commerce_analysis:{child2}") == 2,
        "P6 台账分桶分布!=4+2+2+2+2")
    sec["role_distribution_4_2_2_2_2"] = {
        "transport_calls": transport_calls,
        "global_remaining_after": snap["chat_remaining"],
        "role_used": snap["chat_role_used"],
        "commerce_children_registered": snap["commerce_children"],
        "ledger_len": len(budget.ledger),
        "supervisor_5th_rejected_with_global_balance": True,
        "third_commerce_child_rejected": True,
        "rejection_zero_side_effect": True}

    # ---- 未知 role / 缺 child_id / nonce 变体：显式拒绝，不创建无限桶 ----
    bad_api = 0
    for role, child in (("unknown_role", None), ("commerce_analysis", None),
                         ("commerce_analysis", "ct_SHORT"), ("commerce_analysis", "nonce_1")):
        try:
            budget.charge_chat(role, child_task_id=child)
        except ValueError:
            bad_api += 1
        except C.BudgetExhausted:
            pass  # 不应走到这里
    ck(bad_api == 4, f"P6 未知role/缺child/nonce 变体未全部显式拒绝 ({bad_api}/4)")
    sec["api_misuse_rejected"] = bad_api

    # ---- 失败已计数（扣后不退；无退款 API） ----
    ck(not hasattr(budget, "refund_chat") and not hasattr(budget, "refund"),
        "P6 出现退款 API（违反失败已计数语义）")
    turn_id2 = C.new_turn_id()
    b2 = C.TurnBudget.register(C.TurnBudget(turn_id2))
    b2.charge_chat("supervisor")           # 扣账成功
    transport_failed = True                 # （模拟）传输失败/未发出
    snap2 = b2.snapshot()
    ck(transport_failed and snap2["chat_remaining"] == C.CHAT_REQUEST_BUDGET_PER_TURN - 1
        and len(b2.ledger) == 1, "P6 失败后预算被退回（应保持已扣）")
    C.TurnBudget.release_turn(turn_id2)

    # ---- 跨线程竞争不超限（supervisor 桶 4 / 总额 12 双重约束） ----
    turn_id3 = C.new_turn_id()
    b3 = C.TurnBudget.register(C.TurnBudget(turn_id3))
    results = {"ok": 0, "rejected": 0}
    lock = threading.Lock()

    def race_worker():
        for _ in range(3):
            try:
                b3.charge_chat("supervisor")
                with lock:
                    results["ok"] += 1
            except C.BudgetExhausted:
                with lock:
                    results["rejected"] += 1

    threads = [threading.Thread(target=race_worker) for _ in range(8)]  # 24次尝试
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    snap3 = b3.snapshot()
    ck(results["ok"] == 4 and results["rejected"] == 20,
        f"P6 跨线程竞争超限: ok={results['ok']} rejected={results['rejected']}（应恰4过）")
    ck(snap3["chat_role_used"].get("supervisor") == 4 and
        snap3["chat_remaining"] == C.CHAT_REQUEST_BUDGET_PER_TURN - 4,
        "P6 竞争后余额/分桶不一致（出现负余额或超扣）")
    sec["cross_thread_race"] = {"attempts": 24, "ok": results["ok"],
                                 "rejected": results["rejected"],
                                 "final_remaining": snap3["chat_remaining"],
                                 "no_negative_balance": snap3["chat_remaining"] >= 0}
    C.TurnBudget.release_turn(turn_id3)
    C.TurnBudget.release_turn(turn_id)
    result["p6"] = sec


# ---------------------------------------------------------------------------
# P7
# ---------------------------------------------------------------------------
class FixturePlannerModel:
    """FIXTURE CommerceModel 形状对象（duck-typing；无网络）。
    每次调用前扣同一 TurnBudget 的 commerce_analysis:<child_task_id> 分桶（rev2 B1 口径：
    “统一层 BaseChatModel 与 Commerce Planner 两条 HTTP 路径扣同一 turn 账”且受单子任务
    <=2 约束）。"""

    def __init__(self, budget: C.TurnBudget, child_task_id: str):
        self.budget = budget
        self.child_task_id = child_task_id
        self.calls = 0

    def identity(self) -> dict:
        return {"model": "fixture://u1p-static-draft", "transport": "none(fixture)",
                 "timeout_s": C.READ_TIMEOUT_S}

    def draft_with_repair(self, messages, validate, *, temperature=0.0, max_tokens=0):
        self.budget.charge_chat("commerce_analysis",                    # 发起前预扣
                                 child_task_id=self.child_task_id)       # （接缝语义）
        self.calls += 1
        parsed = {"status": "unsupported", "chain": "monthly_ops",
                   "intent": "unsupported", "rejected_reason": "UNSUPPORTED_INTENT",
                   "rationale": "fixture draft (U1-00 probe)"}
        fb = validate(parsed)
        return {"status": "ok" if fb is None else "invalid", "parsed": parsed,
                 "content": "{}", "calls": [{"attempt_no": 1, "ok": True}],
                 "attempt_count": 1, "instance_attempt_total": self.calls,
                 "repair_used": False}


def p7_v3_seam(result: dict, failures: list, ck) -> None:
    sec: dict = {"fixture_elements": ["FixturePlannerModel（静态 unsupported draft）"],
                  "real_code_paths": ["services/commerce_planner_policy_v3.build_v3_planner",
                                       "agent/commerce/planner.CommercePlanner",
                                       "services/commerce_production_v3.production_runner_v3",
                                       "services/commerce_contracts.validate_query_plan"]}
    import inspect

    import commerce_production_v3 as prod3  # noqa: E402
    import commerce_planner_policy_v3 as pol3  # noqa: E402

    turn_id = C.new_turn_id()
    budget = C.TurnBudget.register(C.TurnBudget(turn_id))
    fixture_child = "ct_" + "d" * 16  # 真实 child_task_id 形状（fixture 值）

    planner = pol3.build_v3_planner(model=FixturePlannerModel(budget, fixture_child))
    ck(type(planner).__name__ == "CommercePlanner", "P7 build_v3_planner 返回类型异常")
    ck(planner.model is not None and getattr(planner.model, "calls", 0) == 0,
        "P7 注入模型未生效")
    ck(bool(getattr(planner, "policy_v3", None)) and
        planner.policy_v3.get("policy_id") == "commerce_planner_policy_v3",
        "P7 policy_v3 元数据缺失")
    policy_registry_ok = bool(planner.policy_v3.get("prompt_registry_check", {}).get("ok"))
    ck(policy_registry_ok, "P7 prompt/registry 一致性自检未通过")

    out = planner.plan_question("这是一个 U1-00 探针问题（fixture，不路由真实业务）")
    ck(out.get("status") == "unsupported",
        f"P7 离线 plan_question 状态异常: {out.get('status')}")
    plan = out.get("plan") or {}
    ck(plan.get("chain") == "monthly_ops" and plan.get("intent") == "unsupported",
        "P7 哨兵 plan 形状异常")
    ck(bool(plan.get("plan_id")) and plan.get("contract") == "commerce_m5/query_plan@1",
        "P7 plan 未过 00 契约闸")
    ck(planner.model.calls == 1, "P7 fixture 模型调用次数异常")
    ck(planner.model.budget is budget, "P7 planner 侧未扣同一 turn 预算对象")
    ledger_keys = [r.key for r in budget.ledger]
    ck(f"commerce_analysis:{fixture_child}" in ledger_keys,
        "P7 预扣台账缺 commerce_analysis:<child_task_id> 复合桶")

    # production_runner_v3 接缝（源级机械核验；不实际执行业务链）
    src = Path(prod3.__file__).read_text(encoding="utf-8")
    seam_pop = 'planner = kw.pop("planner", None)' in src
    seam_forward = "s2.production_runner_v2(question_raw, task_id, planner=planner, **kw)" in src
    seam_default = "policy3.build_v3_planner(knowledge=knowledge)" in src
    sig = inspect.signature(prod3.production_runner_v3)
    has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD
                  for p in sig.parameters.values())
    ck(seam_pop, "P7 production_runner_v3 缺 planner kw.pop 接缝")
    ck(seam_forward, "P7 production_runner_v3 未向 surface_v2 转调 planner")
    ck(seam_default, "P7 production_runner_v3 默认分支未走 build_v3_planner")
    ck(has_kw, "P7 production_runner_v3 签名无 **kw")

    sec["build_v3_planner"] = {
        "returns_commerce_planner": type(planner).__name__ == "CommercePlanner",
        "model_injected": True, "policy_v3_ok": policy_registry_ok,
        "offline_plan_status": out.get("status"),
        "plan_contract": plan.get("contract"),
        "fixture_model_calls": planner.model.calls}
    sec["production_runner_v3_seam"] = {
        "planner_kw_pop_present": seam_pop, "planner_forwarded": seam_forward,
        "default_build_v3_planner": seam_default, "var_kw_signature": has_kw,
        "not_executed_reason": "U1-00 不做业务链执行（避免越阶段施工）"}
    C.TurnBudget.release_turn(turn_id)
    result["p7"] = sec


# ---------------------------------------------------------------------------
# P8
# ---------------------------------------------------------------------------
def p8_namespace_isolation(result: dict, failures: list, ck) -> None:
    from commerce_events import EventStore  # noqa: E402
    from commerce_tasks import TaskStore  # noqa: E402
    from commerce_tx import AtomicStore  # noqa: E402

    sec: dict = {"fixture_elements": ["两个 fixture conversation（临时目录，无业务执行）"],
                  "real_code_paths": ["services/commerce_tasks.TaskStore",
                                       "services/commerce_events.EventStore",
                                       "services/commerce_tx.AtomicStore",
                                       "agent/unified/contract 路径整形函数"]}
    with tempfile.TemporaryDirectory(prefix="u1p00_ns_") as td:
        root = Path(td)
        cid_a, cid_b = C.new_conversation_id(), C.new_conversation_id()
        # ID 格式校验即路径安全锚
        try:
            C.conversation_tasks_db_path(root, "../../evil")
            traversal_blocked = False
        except C.IdFormatError:
            traversal_blocked = True
        ck(traversal_blocked, "P8 非法 conversation_id 未被路径整形函数拒绝")

        def mk_pair(cid: str):
            tasks = TaskStore(C.conversation_tasks_db_path(root, cid))
            events = EventStore(C.conversation_events_db_path(root, cid))
            atomic = AtomicStore(C.conversation_tasks_db_path(root, cid),
                                  C.conversation_events_db_path(root, cid))
            return tasks, events, atomic

        ta, ea, aa = mk_pair(cid_a)
        tb, eb, ab = mk_pair(cid_b)
        q = "2018年6月经营情况（U1-00 P8 隔离探针）"

        r1 = ta.create_or_reuse(q, body_hash="bh-a1")
        r2 = ta.create_or_reuse(q, body_hash="bh-a1")
        rb = tb.create_or_reuse(q, body_hash="bh-b1")
        ck(r1["outcome"] == "created", "P8 首次提交应 created")
        ck(r2["outcome"] == "dedup_existing" and
            r2["row"]["task_id"] == r1["row"]["task_id"],
            "P8 同会话同题未去重复用")
        ck(rb["outcome"] == "created" and rb["row"]["task_id"] != r1["row"]["task_id"],
            "P8 跨会话同题未各自新建（隔离破坏）")
        ck(ta.get(rb["row"]["task_id"]) is None and tb.get(r1["row"]["task_id"]) is None,
            "P8 跨会话任务互相可见（隔离破坏）")

        # AtomicStore：task_created + 终态 单事务配对
        aa.submit_created(r1["row"]["task_id"], {
            "contract": "commerce_m5/task_event@1", "event_id": "ce_p8_created",
            "task_id": r1["row"]["task_id"], "ts_utc": ct_now(), "node": "lifecycle",
            "type": "task_created"})
        ta.transition(r1["row"]["task_id"], "running")
        ok, seq = aa.finish_task(
            r1["row"]["task_id"], to_state="succeeded",
            event={"contract": "commerce_m5/task_event@1", "event_id": "ce_p8_succeeded",
                    "task_id": r1["row"]["task_id"], "ts_utc": ct_now(), "node": "lifecycle",
                    "type": "task_succeeded"},
            error=None, result_ref=None)
        ck(ok and ea.count(r1["row"]["task_id"]) == 2,
            "P8 AtomicStore 终态+事件配对/原子性异常")
        row = ta.get(r1["row"]["task_id"])
        ck(row["state"] == "succeeded" and row["progress_last_seq"] == seq,
            "P8 终态行与事件 seq 未配对")

        sec["conversation_a"] = {"tasks_db": str(C.conversation_tasks_db_path(root, cid_a)),
                                  "events_db": str(C.conversation_events_db_path(root, cid_a))}
        sec["isolation"] = {
            "same_conv_dedup": r2["outcome"] == "dedup_existing",
            "cross_conv_new_task": rb["row"]["task_id"] != r1["row"]["task_id"],
            "cross_visibility_none": True,
            "atomic_terminal_event_paired": bool(ok) and seq is not None,
            "traversal_blocked": traversal_blocked}
    result["p8"] = sec


def ct_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


# ---------------------------------------------------------------------------
# P9
# ---------------------------------------------------------------------------
class _Handler(BaseHTTPRequestHandler):
    delay = 0.0

    def do_POST(self):  # noqa: N802
        if _Handler.delay > 0:
            time.sleep(_Handler.delay)
        body = json.dumps({"ok": True}).encode("utf-8")
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (ConnectionError, OSError):
            pass  # 探针级短读界客户端主动断开（预期；无需噪声）

    def log_message(self, *a):  # noqa: N802
        pass


class BoundedFixtureAdapter:
    """FIXTURE 自持传输 adapter（R2-N2 语义）：自建 httpx.Client、trust_env=False、
    显式 Timeout；HTTP 发起前扣 TurnBudget；无 SDK 重试。"""

    def __init__(self, budget: C.TurnBudget, base_url: str, *,
                 connect_s: float | None = None, read_s: float | None = None):
        cs = C.CONNECT_TIMEOUT_S if connect_s is None else connect_s
        rs = C.READ_TIMEOUT_S if read_s is None else read_s
        self.timeout = httpx.Timeout(rs, connect=cs)
        self._client = httpx.Client(trust_env=False, timeout=self.timeout)
        self._budget = budget
        self._base_url = base_url
        self.transport_calls = 0
        self.outcomes: list[str] = []

    def chat_once(self, key: str) -> str:
        self._budget.charge_chat(key)          # ①发起前预扣
        self.transport_calls += 1               # ②真实 HTTP
        try:
            resp = self._client.post(self._base_url + "/v1/chat",
                                      json={"model": "fixture"})
            resp.raise_for_status()
            self.outcomes.append("ok")
            return "ok"
        except httpx.ReadTimeout:
            self.outcomes.append("MODEL_UNAVAILABLE")  # 真实传输失败保留原因
            return "MODEL_UNAVAILABLE"

    def close(self):
        self._client.close()


def p9_transport(result: dict, failures: list, ck) -> None:
    sec: dict = {"fixture_elements": ["本地回环 fixture HTTP 服务器（无外网）",
                                        "BoundedFixtureAdapter（静态成功响应）"],
                  "real_code_paths": ["httpx 0.28.1 真实 Timeout/ReadTimeout 语义",
                                       "agent/unified/contract 常量"]}
    default_before = httpx.Client().timeout
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        turn_id = C.new_turn_id()
        budget = C.TurnBudget.register(C.TurnBudget(turn_id))
        ad = BoundedFixtureAdapter(budget, f"http://127.0.0.1:{port}")
        ck(ad.timeout.connect == 5.0 and ad.timeout.read == 30.0,
            "P9 自持传输超时边界不符 connect=5/read=30")
        out1 = ad.chat_once("supervisor")
        ck(out1 == "ok" and ad.transport_calls == 1, "P9 有界成功路径异常")
        keys = [r.key for r in budget.ledger]
        ck(keys.count("supervisor") == 1, "P9 成功调用未预扣预算")

        # probe 级短读界触发真实 ReadTimeout（机制核验；生产界仍为常量 5/30）
        slow = BoundedFixtureAdapter(budget, f"http://127.0.0.1:{port}",
                                      connect_s=2.0, read_s=0.3)
        _Handler.delay = 1.0
        out2 = slow.chat_once("supervisor")
        _Handler.delay = 0.0
        ck(out2 == "MODEL_UNAVAILABLE", "P9 读超时未被记录为 MODEL_UNAVAILABLE")
        ck("MODEL_UNAVAILABLE" in slow.outcomes and "ok" not in slow.outcomes[1:],
            "P9 读超时被误标成功")
        remaining_after = budget.snapshot()["chat_remaining"]
        ck(remaining_after == C.CHAT_REQUEST_BUDGET_PER_TURN - 2,
            "P9 失败调用未按发起前扣账口径扣减（应为已扣）")

        default_after = httpx.Client().timeout
        ck(default_before == default_after, "P9 httpx 全局默认超时被修改（monkeypatch 痕迹）")
        sec["bounds"] = {"connect_s": ad.timeout.connect, "read_s": ad.timeout.read,
                          "contract_connect_s": C.CONNECT_TIMEOUT_S,
                          "contract_read_s": C.READ_TIMEOUT_S}
        sec["paths"] = {"success_after_preflight_charge": out1 == "ok",
                         "read_timeout_recorded_model_unavailable": out2 == "MODEL_UNAVAILABLE",
                         "budget_charged_on_failure_too": remaining_after ==
                         C.CHAT_REQUEST_BUDGET_PER_TURN - 2,
                         "no_global_monkeypatch": default_before == default_after,
                         "httpx_default_timeout_repr": str(default_after)}
        ad.close()
        slow.close()
        C.TurnBudget.release_turn(turn_id)
    finally:
        srv.shutdown()
        srv.server_close()
    result["p9"] = sec


# ---------------------------------------------------------------------------
# P10
# ---------------------------------------------------------------------------
class PermitLedger:
    """FIXTURE 许可台账（容量 2；释放观测=契约 PermitReleaseRule）。"""

    def __init__(self, capacity: int = C.GLOBAL_GRAPH_CAPACITY):
        self.capacity = capacity
        self.active: dict[str, str] = {}
        self.exception_released: list[str] = []
        self.events: list[dict] = []

    def acquire(self, task_id: str) -> bool:
        if len(self.active) >= self.capacity:
            self.events.append({"op": "acquire_denied", "task_id": task_id})
            return False
        self.active[task_id] = "running"
        self.events.append({"op": "acquire", "task_id": task_id})
        return True

    def try_release(self, task_id: str, task_state: str, runner_exited: bool) -> str:
        if task_id not in self.active:
            return "not_held"
        if C.PermitReleaseRule.may_release(task_state, runner_exited):
            self.active.pop(task_id)
            self.events.append({"op": "released_terminal", "task_id": task_id})
            return "released"
        self.events.append({"op": "held", "task_id": task_id,
                             "state": task_state, "runner_exited": runner_exited})
        return "held"

    def release_submit_exception(self, task_id: str) -> bool:
        if task_id not in self.active:
            return False
        self.active.pop(task_id)
        self.exception_released.append(task_id)
        self.events.append({"op": "released_submit_exception", "task_id": task_id})
        return True


def p10_permit(result: dict, failures: list, ck) -> None:
    from commerce_tasks import TaskStore  # noqa: E402
    from commerce_tx import AtomicStore  # noqa: E402

    sec: dict = {"fixture_elements": ["PermitLedger（fixture 台账）+ 临时目录 TaskStore 行"],
                  "real_code_paths": ["services/commerce_tasks.TaskStore",
                                       "services/commerce_tx.AtomicStore",
                                       "agent/unified/contract.PermitReleaseRule"]}
    with tempfile.TemporaryDirectory(prefix="u1p00_permit_") as td:
        root = Path(td)
        cid = C.new_conversation_id()
        tasks = TaskStore(C.conversation_tasks_db_path(root, cid))
        from commerce_events import EventStore  # noqa: E402
        EventStore(C.conversation_events_db_path(root, cid))  # 建表（AtomicStore 依赖）
        atomic = AtomicStore(C.conversation_tasks_db_path(root, cid),
                              C.conversation_events_db_path(root, cid))
        ledger = PermitLedger()

        ids = []
        for i in range(3):
            r = tasks.create_or_reuse(f"U1-00 P10 permit case {i}（不同题）",
                                       body_hash=f"bh-{i}")
            ids.append(r["row"]["task_id"])
        got = [ledger.acquire(t) for t in ids]
        ck(got == [True, True, False], "P10 容量2限制异常")

        t0 = ids[0]
        tasks.transition(t0, "running")
        tasks.request_cancel(t0)  # 仅取消标志/事件，仍在 running
        held = ledger.try_release(t0, tasks.get(t0)["state"], runner_exited=False)
        ck(held == "held", "P10 仅凭 cancelled 请求即释放许可（违反 R2-N3）")

        ok, _ = atomic.finish_task(
            t0, to_state="cancelled",
            event={"contract": "commerce_m5/task_event@1", "event_id": "ce_p10_cancel",
                    "task_id": t0, "ts_utc": ct_now(), "node": "lifecycle",
                    "type": "task_cancelled"},
            error={"code": "CANCELLED", "message_masked": "probe"}, result_ref=None)
        ck(ok and tasks.get(t0)["state"] == "cancelled", "P10 持久终态未落库")
        released_while_runner_running = ledger.try_release(
            t0, tasks.get(t0)["state"], runner_exited=False)
        ck(released_while_runner_running == "held",
            "P10 终态但 runner 未退出即释放（违反 R2-N3 双条件）")
        released = ledger.try_release(t0, tasks.get(t0)["state"], runner_exited=True)
        ck(released == "released", "P10 终态+runner 退出未释放")

        # 提交异常路径：重新取得许可后、启动前异常 → 独立安全释放（不依赖终态）
        ck(ledger.acquire(ids[2]), "P10 释放后重新申请应成功")
        exc_ok = ledger.release_submit_exception(ids[2])
        ck(exc_ok, "P10 提交异常安全释放失败")
        ids3_row = tasks.create_or_reuse("U1-00 P10 capacity recovery case（第四题）",
                                          body_hash="bh-3")
        got_recovered = ledger.acquire(ids3_row["row"]["task_id"])
        ck(got_recovered, "P10 异常释放后容量未恢复")

        # 终态不可倒退核验（真实存储行为）
        retro = tasks.transition(t0, "running")
        ck(retro is False, "P10 终态被倒退（存储状态机失效）")

        sec["events"] = ledger.events
        sec["rules"] = {
            "cancel_flag_alone_holds": held == "held",
            "terminal_without_runner_exit_holds": released_while_runner_running == "held",
            "terminal_plus_runner_exit_releases": released == "released",
            "submit_exception_safe_release": exc_ok and got_recovered,
            "terminal_irreversible": retro is False,
            "capacity_denied_at_full": got == [True, True, False]}
    result["p10"] = sec


# ---------------------------------------------------------------------------
def main() -> int:
    failures: list[str] = []
    checks = 0

    def ck(cond: bool, msg: str):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(msg)

    result: dict = {"probe": "P6-P10_seams_budget_namespace_transport_permit",
                     "revision": "rev2 (U1-00-PRE-B1 role buckets + ROOT-U1-00-CLARIFY-PERMIT "
                                  "contract refinement)",
                     "no_external_network": True, "no_business_execution": True}
    p6_contract_and_budget(result, failures, ck)
    p7_v3_seam(result, failures, ck)
    p8_namespace_isolation(result, failures, ck)
    p9_transport(result, failures, ck)
    p10_permit(result, failures, ck)
    result["ok"] = not failures
    result["failures"] = failures
    result["checks_total"] = checks
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    # rev2 证据落新文件；rev1 原始证据 seams_probe_result.json 不覆盖（root 已封存）
    (EVIDENCE_DIR / "seams_probe_result.rev2.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    summary = {k: (v.get("rules") or v.get("isolation") or v.get("paths") or
                    {kk: vv for kk, vv in v.items() if not kk.startswith("fixture")
                     and kk != "real_code_paths" and kk != "budget_constants"} or v)
                for k, v in result.items() if k.startswith("p") and isinstance(v, dict)}
    print(json.dumps({"ok": result["ok"], "checks": checks,
                       "failures": failures, "summary": summary},
                      ensure_ascii=False, indent=1)[:4000])
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
