# -*- coding: utf-8 -*-
"""U1-01 核心调度机制探针 rev2（fixture 调度；零业务 LLM/SQL/RAG/外网）。

rev2（U1-01-PRE-B1/B2 修复后回归）：保留原27项断言（按新生产接线调整的仅
T10 的验证方式——补偿改由调度器自动持久完成，不再经 wait_settled 修状态）；
C5 反例负控/正控另见 probe_u1_01_closure_control.py。

覆盖任务书实测项 (a)-(d) 与补充令回归：
T1 两会话同规范化问句→不同task_id+各自报告绑定；T2 同会话复用同task_id零新执行；
T3 store路径固定/重启恢复/与旧M5库并存；T4 竞争容量≤2+FIFO+许可无泄漏；
T5 取消（running标志/queued原子终态）许可不泄漏不双释放；T6 两个澄清收口任务后
仍可提交（容量不泄漏/FIFO不被挂起锁死/不自动取消）；T7 重启queued/running→
interrupted不重放；T8 跨会话访问拒绝；T9 事件库=同_system下commerce_events.sqlite；
T10 提交异常调度器自动持久补偿+安全释放。

真实Graph桥接另见 probe_u1_01_real_bridge.py 与 probe_u1_01_real_two_conversations.py。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_commerce_adapter import CommerceAnalysisCapability  # noqa: E402
from unified_dispatcher import GlobalExecutionDispatcher  # noqa: E402
from unified_tasks import UnifiedTaskSpace  # noqa: E402

from agent.unified.contract import (  # noqa: E402
    GLOBAL_GRAPH_CAPACITY,
    TurnFifoRule,
    validate_id,
)

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name: str, ok: bool, **detail) -> None:
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {detail}")


def sha_file(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


class FixtureRunner:
    """fixture 调度 runner（脚本化行为；零业务；报告文件写临时 out_dir）。"""

    def __init__(self):
        self._lock = threading.Lock()
        self.entries: list[dict] = []

    def _record(self, **kw):
        with self._lock:
            self.entries.append(kw)

    def count_for(self, task_id: str) -> int:
        with self._lock:
            return sum(1 for e in self.entries if e["task_id"] == task_id)

    def __call__(self, question_raw: str, task_id: str, **kw):
        self._record(task_id=task_id, question_raw=question_raw, phase="entered",
                      thread=threading.current_thread().name, at=time.monotonic())
        try:
            q = question_raw.strip()
            out_dir = Path(kw["out_dir"])
            if q.startswith("澄清问题"):
                kw["observer"]({"type": "plan_clarify", "event_id": "ev_" + task_id,
                                 "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00",
                                                          time.gmtime()),
                                 "node": "clarify", "payload_summary": {}})
                time.sleep(0.15)
                return {"status": "clarify",
                        "decision": {"status": "clarify"},
                        "final_state": {"plan": {"clarifications": [
                            {"message": "请补充年份与月份"}]}}}
            if q == "长任务可取消":
                deadline = time.monotonic() + 3.0
                while time.monotonic() < deadline:
                    if kw["cancel_check"]():
                        return {"status": "cancelled",
                                "decision": {"status": "cancelled"}}
                    time.sleep(0.05)
            else:
                time.sleep(0.35)
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "report.json").write_text(
                json.dumps({"question": q, "fact": 42, "task_id": task_id},
                            ensure_ascii=False), encoding="utf-8")
            return {"status": "succeeded",
                    "decision": {"status": "complete_verified"},
                    "final_state": {"plan": {"chain": "monthly_ops"}}}
        finally:
            self._record(task_id=task_id, phase="exited",
                          thread=threading.current_thread().name,
                          at=time.monotonic())


def wait_state(cap, conv, tid, states, timeout_s: float = 15.0) -> str:
    deadline = time.monotonic() + timeout_s
    st = None
    while time.monotonic() < deadline:
        st = cap.get(conv, tid)["state"]
        if st in states:
            return st
        time.sleep(0.02)
    raise TimeoutError(f"{tid} not in {states} within {timeout_s}s (last={st})")


def wait_release(disp, tid, timeout_s: float = 3.0) -> dict | None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        obs = disp.observation(tid)
        if obs is not None and obs.get("released"):
            return obs
        time.sleep(0.02)
    return disp.observation(tid)


def wait_slots(disp, expected: int, timeout_s: float = 3.0) -> int:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if disp.available_slots() == expected:
            return expected
        time.sleep(0.02)
    return disp.available_slots()


def dump_obs(disp) -> list[dict]:
    with disp._cv:
        recs = [{k: v for k, v in rec.items() if k != "space"}
                for rec in disp._observations.values()]
    return sorted(recs, key=lambda r: r["submit_seq"])


def max_concurrency(entries: list[dict]) -> int:
    events = []
    for e in entries:
        if e["phase"] == "entered":
            events.append((e["at"], 1))
        else:
            events.append((e["at"], -1))
    events.sort(key=lambda x: (x[0], x[1]))
    cur = mx = 0
    for _, d in events:
        cur += d
        mx = max(mx, cur)
    return mx


def main() -> int:
    fixture = FixtureRunner()
    tmp = Path(tempfile.mkdtemp(prefix="u1_01_core_"))
    root = tmp / "conversations"
    old_m5 = REPO / "output/commerce/_system/commerce_tasks.sqlite"
    old_m5_sha_before = sha_file(old_m5)
    t0 = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())

    c1 = "conv_" + hashlib.sha256(b"c1").hexdigest()[:32]
    c2 = "conv_" + hashlib.sha256(b"c2").hexdigest()[:32]
    disp = GlobalExecutionDispatcher(worker_idle_shutdown_s=0.4)
    cap = CommerceAnalysisCapability(root, runner=fixture, dispatcher=disp)

    # ---- T1 两会话同规范化问句 → 不同 task_id + 各自报告绑定（实测 a） ----
    r1 = cap.submit(conversation_id=c1, turn_id="turn_" + "a" * 32,
                     user_utterance="2018年6月经营情况如何？（原话一）",
                     resolved_question="跨会话同题  ")  # 尾部空格→normalize 后与下者同
    r2 = cap.submit(conversation_id=c2, turn_id="turn_" + "b" * 32,
                     user_utterance="帮我看看2018年6月经营（原话二）",
                     resolved_question="跨会话同题")
    s1 = cap.wait_settled(c1, r1["task_id"], timeout_s=20)
    s2 = cap.wait_settled(c2, r2["task_id"], timeout_s=20)
    check("T1_distinct_task_ids_across_conversations",
          r1["task_id"] != r2["task_id"] and s1 == s2 == "succeeded",
          t1=r1["task_id"], t2=r2["task_id"], s1=s1, s2=s2)
    v1 = cap.verified_result_ref(c1, r1["task_id"])
    v2 = cap.verified_result_ref(c2, r2["task_id"])
    check("T1_each_own_report_binding",
          v1["result_ref"] != v2["result_ref"]
          and str(c1) in v1["result_ref"] and str(c2) in v2["result_ref"]
          and v1["verified"] and v2["verified"]
          and v1["report_sha256"] == sha_file(Path(v1["result_ref"]))
          and v2["report_sha256"] == sha_file(Path(v2["result_ref"])),
          ref1=v1["result_ref"], ref2=v2["result_ref"],
          sha1=v1["report_sha256"], sha2=v2["report_sha256"])
    check("T1_five_id_mapping_traceable",
          v1["parent_task_id"].startswith("ut_") and len(v1["parent_task_id"]) == 19
          and validate_id("turn_id", v1["turn_id"])
          and validate_id("capability_call_id", v1["capability_call_id"])
          and v1["conversation_id"] == c1 and v1["child_task_id"] == r1["task_id"],
          mapping={k: v1[k] for k in ("child_task_id", "conversation_id",
                                       "parent_task_id", "turn_id", "capability_call_id")})

    # ---- T2 同会话重复 resolved_question → 同 task_id 且零新执行（实测 b） ----
    sp1 = cap.space(c1)
    ev_before = sp1.events.count(r1["task_id"])
    acq_before = sum(1 for x in disp.ledger_snapshot() if x["kind"] == "acquire")
    entries_before = fixture.count_for(r1["task_id"])
    r1b = cap.submit(conversation_id=c1, turn_id="turn_" + "c" * 32,
                      user_utterance="换个说法再问一次（原话三）",
                      resolved_question="跨会话同题")
    st_after = cap.get(c1, r1b["task_id"])["state"]
    acq_after = sum(1 for x in disp.ledger_snapshot() if x["kind"] == "acquire")
    check("T2_same_conversation_reuse",
          r1b["outcome"] == "dedup_existing" and r1b["task_id"] == r1["task_id"]
          and st_after == "succeeded",
          outcome=r1b["outcome"], task_id=r1b["task_id"], state=st_after)
    check("T2_no_new_execution_no_new_events_no_new_permit",
          fixture.count_for(r1["task_id"]) == entries_before
          and sp1.events.count(r1["task_id"]) == ev_before
          and acq_after == acq_before,
          events_before=ev_before, events_after=sp1.events.count(r1["task_id"]),
          fixture_entries=fixture.count_for(r1["task_id"]),
          acquires_before=acq_before, acquires_after=acq_after)

    # ---- T3 store 路径固定 + 旧 M5 库并存零触碰（实测 c） ----
    sp1_reopen = UnifiedTaskSpace(root, c1, recover=True)
    check("T3_store_path_fixed_across_reopen",
          sp1_reopen.tasks_db == sp1.tasks_db
          and sp1_reopen.events_db == sp1.events_db
          and sp1_reopen.tasks_db.name == "commerce_tasks.sqlite"
          and sp1_reopen.events_db.name == "commerce_events.sqlite"
          and sp1_reopen.tasks_db.parent == sp1_reopen.events_db.parent
          and sp1_reopen.interrupted_on_recover == [],
          tasks_db=str(sp1_reopen.tasks_db), events_db=str(sp1_reopen.events_db))
    if old_m5.is_file():
        check("T3_old_m5_store_untouched", sha_file(old_m5) == old_m5_sha_before
              and sp1.tasks_db != old_m5,
              old_m5_sha_before=old_m5_sha_before, old_m5_sha_after=sha_file(old_m5))
    else:
        check("T3_old_m5_store_absent_recorded", True, note="old M5 store not present")

    # ---- T9 事件库=同 _system 下 commerce_events.sqlite（AtomicStore 实际约定路径） ----
    check("T9_events_db_same_system_dir_real_rows",
          sp1.events_db.name == "commerce_events.sqlite"
          and sp1.events_db.parent == sp1.tasks_db.parent
          and sp1.events.count(r1["task_id"]) >= 2,
          events_dir=str(sp1.events_db.parent),
          event_count=sp1.events.count(r1["task_id"]))

    # ---- T4 竞争：容量≤2 + 同会话 FIFO + 许可全释放（实测 d） ----
    disp2 = GlobalExecutionDispatcher(worker_idle_shutdown_s=0.4)
    cap2 = CommerceAnalysisCapability(root, runner=fixture, dispatcher=disp2)
    ca = "conv_" + hashlib.sha256(b"ca").hexdigest()[:32]
    cb = "conv_" + hashlib.sha256(b"cb").hexdigest()[:32]
    ra = [cap2.submit(conversation_id=ca,
                       turn_id=f"turn_{i:032d}",
                       user_utterance=f"ut{i}", resolved_question=f"FIFO-{i}")
          for i in (1, 2, 3)]
    rb = cap2.submit(conversation_id=cb, turn_id="turn_" + "f" * 32,
                      user_utterance="ub", resolved_question="FIFO-B")
    for r in ra:
        cap2.wait_settled(ca, r["task_id"], timeout_s=25)
    cap2.wait_settled(cb, rb["task_id"], timeout_s=25)
    wait_slots(disp2, 2)
    obs2 = dump_obs(disp2)
    ids_a = {r["task_id"] for r in ra}
    recs_a = sorted([o for o in obs2 if o["task_id"] in ids_a],
                    key=lambda o: o["submit_seq"])
    fifo_ok = all(recs_a[i]["runner_entered_at"] < recs_a[i + 1]["runner_entered_at"]
                  for i in range(len(recs_a) - 1))
    one_inflight_ok = all(
        recs_a[i + 1]["runner_entered_at"] >= (recs_a[i]["runner_exited_at"] or 0)
        for i in range(len(recs_a) - 1))
    ids_all = ids_a | {rb["task_id"]}
    mc = max_concurrency([e for e in fixture.entries if e["task_id"] in ids_all])
    led2 = disp2.ledger_snapshot()
    acq = [x for x in led2 if x["kind"] == "acquire"]
    rel = [x for x in led2 if x["kind"] == "release"]
    check("T4_fifo_start_order_same_conversation", fifo_ok,
          order=[(o["task_id"], round(o["runner_entered_at"] or 0, 4)) for o in recs_a])
    check("T4_one_inflight_per_conversation", one_inflight_ok)
    check("T4_global_capacity_le_2", mc <= 2, max_concurrent=mc)
    check("T4_permits_no_leak_all_released",
          len(acq) == 4 and len(rel) == 4
          and all(x["reason"] == "execution_settled" for x in rel)
          and disp2.available_slots() == 2
          and not any(x["kind"] == "scheduler_error" for x in led2),
          acq=len(acq), rel=len(rel), available=disp2.available_slots())
    check("T4_worker_thread_evidence",
          all(o["runner_thread"] and o["runner_thread"].startswith("commerce-worker")
              for o in obs2 if o["runner_entered"]),
          threads=sorted({o["runner_thread"] for o in obs2 if o["runner_entered"]}))

    # ---- T5 取消：running 标志不提前释放 + queued 原子终态；不泄漏不双释放 ----
    disp3 = GlobalExecutionDispatcher(worker_idle_shutdown_s=0.4)
    cap3 = CommerceAnalysisCapability(root, runner=fixture, dispatcher=disp3)
    cc = "conv_" + hashlib.sha256(b"cc").hexdigest()[:32]
    r_long = cap3.submit(conversation_id=cc, turn_id="turn_" + "1" * 32,
                          user_utterance="ul", resolved_question="长任务可取消")
    wait_state(cap3, cc, r_long["task_id"], {"running"})
    slot_during_run = disp3.available_slots()
    cancel_res = cap3.cancel(cc, r_long["task_id"])
    slot_after_flag = disp3.available_slots()
    st = cap3.wait_settled(cc, r_long["task_id"], timeout_s=20)
    wait_release(disp3, r_long["task_id"])
    obs_long = disp3.observation(r_long["task_id"])
    check("T5_running_cancel_flag_not_early_release",
          cancel_res["action"] == "cancel_requested_flag"
          and slot_during_run == 1 and slot_after_flag == 1 and st == "cancelled",
          slot_during_run=slot_during_run, slot_after_flag=slot_after_flag,
          state=st, action=cancel_res["action"])
    check("T5_release_only_after_runner_exit",
          obs_long["release_reason"] == "execution_settled"
          and obs_long["runner_exited"] and obs_long["runner_entered"]
          and obs_long["released_at_mono"] >= (obs_long["runner_exited_at"] or 0),
          release_reason=obs_long["release_reason"])
    # 排队中取消：先让 FIFO-3 占住会话在途位，FIFO-2 停在调度队列，再取消之
    r_n = cap3.submit(conversation_id=cc, turn_id="turn_" + "3" * 32,
                       user_utterance="un", resolved_question="FIFO-3")
    wait_state(cap3, cc, r_n["task_id"], {"running"})
    r_q = cap3.submit(conversation_id=cc, turn_id="turn_" + "2" * 32,
                       user_utterance="uq", resolved_question="FIFO-2")
    cancel_q = cap3.cancel(cc, r_q["task_id"])
    st_n = cap3.wait_settled(cc, r_n["task_id"], timeout_s=20)
    wait_slots(disp3, 2)
    obs_q = disp3.observation(r_q["task_id"])
    check("T5_queued_cancel_terminal_before_dispatch",
          cancel_q["action"] == "cancel_terminal_from_queued"
          and cancel_q["state_after"] == "cancelled"
          and obs_q["release_reason"] == "cancelled_before_dispatch"
          and obs_q["runner_entered"] is False and st_n == "succeeded",
          action=cancel_q["action"], state_after=cancel_q["state_after"],
          release_reason=obs_q["release_reason"], running_task_state=st_n)
    led3 = disp3.ledger_snapshot()
    rel_long = [x for x in led3 if x["kind"] == "release"
                and x["task_id"] == r_long["task_id"]]
    qr = [x for x in led3 if x["kind"] == "queue_removal"
          and x["task_id"] == r_q["task_id"]]
    rel_n = [x for x in led3 if x["kind"] == "release"
             and x["task_id"] == r_n["task_id"]]
    check("T5_no_double_release_no_leak",
          len(rel_long) == 1 and len(qr) == 1 and len(rel_n) == 1
          and disp3.available_slots() == 2,
          releases_long=len(rel_long), queue_removals=len(qr),
          releases_normal=len(rel_n), available=disp3.available_slots())
    ev_types = [ev["type"] for ev in cap3.space(cc).events.query(r_long["task_id"])]
    check("T5_cancel_terminal_event_persisted",
          "task_cancelled" in ev_types and "task_created" in ev_types,
          events=ev_types)

    # ---- T6 两个澄清收口任务后仍可提交（容量回归/FIFO 不锁死/不自动取消） ----
    disp4 = GlobalExecutionDispatcher(worker_idle_shutdown_s=0.4)
    cap4 = CommerceAnalysisCapability(root, runner=fixture, dispatcher=disp4)
    cd = "conv_" + hashlib.sha256(b"cd").hexdigest()[:32]
    rc1 = cap4.submit(conversation_id=cd, turn_id="turn_" + "a" * 32,
                       user_utterance="u1", resolved_question="澄清问题一")
    st1 = cap4.wait_settled(cd, rc1["task_id"], timeout_s=20)
    obs_c1 = wait_release(disp4, rc1["task_id"])
    check("T6_first_clarification_settled_releases_permit",
          st1 == "awaiting_clarification"
          and obs_c1["release_reason"] == "execution_settled"
          and obs_c1["runner_exited"] and wait_slots(disp4, 2) == 2,
          state=st1, reason=obs_c1["release_reason"])
    rc2 = cap4.submit(conversation_id=cd, turn_id="turn_" + "b" * 32,
                       user_utterance="u2", resolved_question="澄清问题二")
    st2 = cap4.wait_settled(cd, rc2["task_id"], timeout_s=20)
    wait_release(disp4, rc2["task_id"])
    check("T6_second_clarification_released_fifo_admits",
          st2 == "awaiting_clarification"
          and disp4.observation(rc2["task_id"])["release_reason"] == "execution_settled"
          and wait_slots(disp4, 2) == 2
          and cap4.may_admit_next_reply(cd, rc1["task_id"])
          and TurnFifoRule.may_admit_next_reply(st2, True),
          state=st2, available=wait_slots(disp4, 2))
    rc3 = cap4.submit(conversation_id=cd, turn_id="turn_" + "d" * 32,
                       user_utterance="u3", resolved_question="FIFO-1")
    st3 = cap4.wait_settled(cd, rc3["task_id"], timeout_s=20)
    g1 = cap4.get(cd, rc1["task_id"])["state"]
    g2 = cap4.get(cd, rc2["task_id"])["state"]
    check("T6_capacity_regression_after_two_clarifications",
          st3 == "succeeded" and g1 == "awaiting_clarification"
          and g2 == "awaiting_clarification",
          third_state=st3, clar1_state=g1, clar2_state=g2,
          note="两澄清收口后容量仍可提交；挂起未被自动取消/改写（假收口禁止项）")

    # ---- T7 重启：queued/running → interrupted 不重放；awaiting 不动 ----
    ce = "conv_" + hashlib.sha256(b"ce").hexdigest()[:32]
    spE = UnifiedTaskSpace(root, ce, recover=False)
    eq1 = spE.tasks.create_or_reuse("重启恢复-排队", body_hash="bh1")["row"]["task_id"]
    eq2 = spE.tasks.create_or_reuse("重启恢复-运行中", body_hash="bh2")["row"]["task_id"]
    spE.tasks.transition(eq2, "running")
    spE2 = UnifiedTaskSpace(root, ce, recover=True)
    st_e1 = spE2.tasks.get(eq1)["state"]
    st_e2 = spE2.tasks.get(eq2)["state"]
    ev_e1 = [ev["type"] for ev in spE2.events.query(eq1)]
    check("T7_restart_marks_interrupted_no_replay",
          sorted(spE2.interrupted_on_recover) == sorted([eq1, eq2])
          and st_e1 == "interrupted" and st_e2 == "interrupted"
          and "task_interrupted" in ev_e1 and fixture.count_for(eq1) == 0
          and fixture.count_for(eq2) == 0,
          recovered=sorted(spE2.interrupted_on_recover), s1=st_e1, s2=st_e2,
          events=ev_e1, fixture_entries=[fixture.count_for(eq1), fixture.count_for(eq2)])
    spD = UnifiedTaskSpace(root, cd, recover=True)
    check("T7_awaiting_not_touched_on_recover",
          spD.interrupted_on_recover == []
          and spD.tasks.get(rc1["task_id"])["state"] == "awaiting_clarification",
          recovered=spD.interrupted_on_recover)

    # ---- T8 跨会话访问拒绝（全部任务访问先查归属） ----
    rejected = []
    for fn in (lambda: cap.get(c1, r2["task_id"]),
               lambda: cap.verified_result_ref(c1, r2["task_id"]),
               lambda: cap.cancel(c1, r2["task_id"])):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            rejected.append(type(e).__name__)
    check("T8_cross_conversation_access_rejected",
          len(rejected) == 3 and all(x == "TaskNotInConversation" for x in rejected),
          exceptions=rejected)

    # ---- T10 提交异常：安全释放不泄漏 ----
    box = {"calls": 0}

    def failing_hook(submit):
        def wrapped(tid, q):
            box["calls"] += 1
            raise RuntimeError("injected submit failure (fixture)")
        return wrapped

    disp5 = GlobalExecutionDispatcher(worker_idle_shutdown_s=0.5, submit_hook=failing_hook)
    cap5 = CommerceAnalysisCapability(root, runner=fixture, dispatcher=disp5)
    cf = "conv_" + hashlib.sha256(b"cf").hexdigest()[:32]
    rf = cap5.submit(conversation_id=cf, turn_id="turn_" + "9" * 32,
                      user_utterance="uf", resolved_question="FIFO-1")
    # B2 rev2：不调用 wait_settled——仅 submit/get 轮询必须自动看到持久终态与错误原因
    st_f = None
    g_final = None
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        g_final = cap5.get(cf, rf["task_id"])
        if g_final["state"] in ("interrupted", "succeeded", "failed", "cancelled",
                                 "awaiting_clarification"):
            st_f = g_final["state"]
            break
        time.sleep(0.02)
    obs_f = disp5.observation(rf["task_id"])
    check("T10_submit_exception_auto_compensation",
          st_f == "interrupted" and box["calls"] == 1
          and obs_f["release_reason"] == "submit_exception_safe_release"
          and obs_f["compensation"] == "persisted_interrupted"
          and disp5.available_slots() == 2
          and g_final["error_code"] == "INTERRUPTED_ON_STARTUP",
          state=st_f, reason=obs_f["release_reason"],
          compensation=obs_f["compensation"],
          available=disp5.available_slots(), hook_calls=box["calls"],
          error_code=g_final["error_code"],
          note="调度器自动持久补偿；wait_settled 未参与修状态")

    # ---- 收尾 ----
    for c in (cap, cap2, cap3, cap4, cap5):
        c.shutdown()
    for d in (disp, disp2, disp3, disp4, disp5):
        d.shutdown()
    check("T_final_capacity_restored",
          all(d.available_slots() == 2 for d in (disp, disp2, disp3, disp4, disp5)),
          capacity=GLOBAL_GRAPH_CAPACITY)
    if old_m5.is_file():
        check("T_final_old_m5_untouched", sha_file(old_m5) == old_m5_sha_before)

    result = {
        "record_type": "U1-01 core scheduling mechanism probe (fixture dispatch; zero business LLM/SQL/RAG/network; frozen TaskStore/CommerceWorker/AtomicStore exercised unmodified)",
        "ok": not FAILURES,
        "failures": FAILURES,
        "checks_total": len(CHECKS),
        "checks": CHECKS,
        "capacity": GLOBAL_GRAPH_CAPACITY,
        "started_at_utc": t0,
        "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "tmp_root": str(tmp),
        "fixture_entries": fixture.entries,
        "dispatcher_observations": {"disp2": dump_obs(disp2), "disp3": dump_obs(disp3),
                                     "disp4": dump_obs(disp4), "disp5": dump_obs(disp5)},
        "dispatcher_ledgers": {"disp2": disp2.ledger_snapshot(),
                                "disp3": disp3.ledger_snapshot(),
                                "disp4": disp4.ledger_snapshot(),
                                "disp5": disp5.ledger_snapshot()},
        "old_m5_store": {"path": str(old_m5), "present": old_m5.is_file(),
                          "sha_before": old_m5_sha_before, "sha_after": sha_file(old_m5)},
    }
    out = Path(__file__).resolve().parent / "evidence" / "u1_regression_core_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps({"ok": result["ok"], "checks_total": result["checks_total"],
                       "failures": FAILURES}, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
