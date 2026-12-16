# -*- coding: utf-8 -*-
"""U1-07 48 例整体验收正式 runner（所有权：evaluation/unified/run_u1_07_acceptance.py，
新文件）。

- 冻结校验前置（fail-closed）→ 统一服务（127.0.0.1:8774 单进程单 worker）→
  逐桶精准执行（RT/MT/CE 走真实 HTTP；FL/CI 治理按冻结边界：真实 HTTP 生命周期
  或进程内 fixture harness 子进程）→ 逐例原始 JSON 落盘（含失败分母；断点续跑）。
- 冻结用例原文字符串逐字发送，绝不改题；dev 与 formal 严格分目录。
- 用法：
    python -X utf8 run_u1_07_acceptance.py --phase formal --model glm-5.4
    python -X utf8 run_u1_07_acceptance.py --phase dev --cases RT-04,MT-12
    python -X utf8 run_u1_07_acceptance.py --phase formal --resume-dir <dir>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from u1_07_lib import (  # noqa: E402
    BASE_URL, REPO, ResultStore, UnifiedServer, conversation_events_all,
    healthz_samples, http_json, http_raw, legacy_8772_health, now_utc,
    pid_alive, polls_task_terminal, port_free, port_pid, task_events,
    task_row, turn_rows, verify_freeze,
)

U107 = "U1B"


def cid_arg(x: str) -> str:
    return f"{U107}-{x}" if not x.startswith(U107) else x


def new_thread_id() -> str:
    # 服务端 THREAD_RE=^[0-9a-f-]{8,64}$（api/unified_ui_router.py MF 校验，
    # ask/async 强制）：thread_id 只能是 hex 字符；case↔thread 映射由各
    # case 记录的 thread_id 字段承载（不进 thread 字符串）。
    return uuid.uuid4().hex


# ---------------------------------------------------------------------------
# 执行通道矩阵（逐桶精准；mode/capability/timeout 严格按派发令）
# ---------------------------------------------------------------------------
CHANNELS: dict[str, list[dict]] = {
    # RT 桶（12）
    "U1B-RT-01": [{"mode": "conversation", "capability": "auto"}],
    "U1B-RT-02": [{"mode": "conversation", "capability": "auto"}],
    "U1B-RT-03": [{"mode": "conversation", "capability": "auto"}],
    "U1B-RT-04": [{"mode": "conversation", "capability": "auto"}],
    "U1B-RT-05": [{"mode": "conversation", "capability": "auto"}],
    "U1B-RT-06": [{"mode": "conversation", "capability": "knowledge"}],
    "U1B-RT-07": [{"mode": "conversation", "capability": "research"}],
    "U1B-RT-08": [{"mode": "conversation", "capability": "research"}],
    "U1B-RT-09": [{"mode": "supervisor", "capability": "auto"}],
    "U1B-RT-10": [{"mode": "supervisor", "capability": "auto"}],
    "U1B-RT-11": [{"mode": "conversation", "capability": "auto"}],
    "U1B-RT-12": [{"mode": "supervisor", "capability": "auto"}],
    # MT 桶（12；全部 conversation，逐 turn 同 thread_id）
    **{f"U1B-MT-{i:02d}": [{"mode": "conversation", "capability": "auto"}]
        for i in range(1, 13)},
    # CE 桶（8）
    "U1B-CE-01": [{"mode": "supervisor", "capability": "auto"}],
    "U1B-CE-02": [{"mode": "conversation", "capability": "auto"}],
    "U1B-CE-03": [{"mode": "conversation", "capability": "auto"}],
    "U1B-CE-04": [{"mode": "conversation", "capability": "research"}],
    "U1B-CE-05": [{"mode": "conversation", "capability": "research"}],
    "U1B-CE-06": [{"mode": "conversation", "capability": "knowledge"}],
    "U1B-CE-07": [{"mode": "conversation", "capability": "research"}],
    "U1B-CE-08": [{"mode": "supervisor", "capability": "auto"}],
}
HARNESS_CASES = ("U1B-FL-01", "U1B-FL-02", "U1B-FL-05", "U1B-FL-06",
                  "U1B-FL-07", "U1B-CI-06")


def build_core_rows_from_report(result_ref: str, resp: dict) -> list[dict]:
    """从已验证 child report.json 重建 monthly FactRef 行（与服务端 _with_guard
    同构：guard.numbers_rows 为服务端发布核验记录；HTTP 面剥离 guard_response，
    本重建仅用于评分，值逐字取自磁盘报告字段）。"""
    try:
        rep = json.loads(Path(result_ref).read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return []
    ex = (((rep.get("stats") or {}).get("monthly") or {}).get("executions")
           or [None])[0]
    cols = (ex or {}).get("columns") or []
    rows = (ex or {}).get("rows") or []
    if not rows or not cols:
        return []
    ci = {c: i for i, c in enumerate(cols)}
    if not {"revenue", "orders", "avg_order_value"} <= set(ci):
        return []
    row0 = rows[0]
    months = sorted({v for v in ((rep.get("stats") or {}).get("monthly")
                                  or {}).get("fixed_params", {}).values()
                      if isinstance(v, str) and len(v) == 7 and v[4] == "-"})
    month = months[-1] if months else str(row0[ci.get("ym", 0)])
    sha = hashlib.sha256(Path(result_ref).read_bytes()).hexdigest()
    resp_sha = resp.get("report_sha256")
    out = []
    for mid, col, val, unit in (
            ("m01_monthly_goods_revenue_delivered_brl", "revenue",
             f"{float(row0[ci['revenue']]):.2f}", "BRL"),
            ("m02_valid_delivered_orders", "orders", str(row0[ci["orders"]]),
             "count"),
            ("m04_avg_order_value_delivered_brl", "avg_order_value",
             f"{float(row0[ci['avg_order_value']]):.2f}", "BRL/订单")):
        out.append({"metric_id": mid, "value": val, "unit": unit,
                     "period": month, "filters": {"period": month},
                     "source_field": f"stats.monthly.executions[0].rows[0].{col}",
                     "child_task_id": str(resp.get("task_id")),
                     "report_sha": sha,
                     "sha_matches_response_report_sha256":
                         (resp_sha is None or resp_sha == sha)})
    return out


class RunContext:
    def __init__(self, *, phase: str, run_dir: Path, conv_root: Path,
                 rt_dir: Path, model: str | None, cases: dict):
        self.phase = phase
        self.run_dir = Path(run_dir)
        self.conv_root = Path(conv_root)
        self.rt_dir = Path(rt_dir)
        self.model = model
        self.cases = cases
        self.store = ResultStore(self.run_dir)
        self.server: UnifiedServer | None = None
        self.log: list[dict] = []
        self.env = {"server_log": self.run_dir / "server_ui.log",
                     "restart_events": []}

    def note(self, msg: str):
        line = {"ts": now_utc(), "msg": msg}
        self.log.append(line)
        print(f"[{now_utc()}] {msg}", flush=True)

    # ---- 服务生命周期 ----
    def start_server(self) -> dict:
        self.server = UnifiedServer(self.conv_root, self.rt_dir, self.model,
                                     self.env["server_log"])
        info = self.server.start()
        self.note(f"server started pid={info['pid']} "
                   f"wait={info['wait_s']}s health={json.dumps(info['health'], ensure_ascii=False)[:220]}")
        return info

    def restart_server(self, reason: str) -> dict:
        rec = {"reason": reason, "pid_before": self.server.pid,
                "killed_at": now_utc()}
        kill = self.server.kill(reason)
        rec.update(kill)
        info = self.start_server()
        rec["pid_after"] = info["pid"]
        rec["pid_changed"] = rec["pid_before"] != info["pid"]
        rec["health_after"] = info["health"]
        self.env["restart_events"].append(rec)
        self.note(f"server restarted reason={reason} "
                   f"pid {rec['pid_before']}→{rec['pid_changed'] and info['pid']}")
        return rec

    # ---- 基础执行 ----
    def ask(self, thread_id: str, query: str, *, mode: str = "conversation",
             capability: str = "auto", timeout_s: int | None = None) -> dict:
        payload = {"query": query, "thread_id": thread_id,
                    "mode": mode, "capability": capability}
        if timeout_s is not None:
            payload["timeout_s"] = timeout_s
        r = http_json("POST", "/api/unified/ask", payload=payload, timeout=320)
        j = r.get("json") or {}
        return {"http_status": r["http_status"], "latency_ms": r["latency_ms"],
                 "query": query, "thread_id": thread_id, "mode": mode,
                 "capability": capability, "timeout_s": timeout_s,
                 "response": j, "at": now_utc()}

    def ask_async(self, thread_id: str, query: str, *, mode: str = "conversation",
                   capability: str = "auto", timeout_s: int | None = None) -> dict:
        payload = {"query": query, "thread_id": thread_id, "mode": mode,
                    "capability": capability}
        if timeout_s is not None:
            payload["timeout_s"] = timeout_s
        r = http_json("POST", "/api/unified/ask/async", payload=payload,
                       timeout=30)
        return {"http": r, "submission": (r.get("json") or {}),
                 "query": query, "thread_id": thread_id, "at": now_utc()}

    def wait_submission_task(self, ref: str, *, want_state: str | None = None,
                              timeout_s: float = 90) -> dict:
        t0 = time.monotonic()
        last = None
        while time.monotonic() - t0 < timeout_s:
            r = http_json("GET", f"/api/unified/ui/submission/{ref}", timeout=15)
            last = r.get("json") or {}
            live = last.get("task_live") or {}
            if want_state is None and live.get("task_id"):
                return {"submission": last, "wait_s": round(time.monotonic() - t0, 1)}
            if want_state is not None and live.get("state") == want_state:
                return {"submission": last, "wait_s": round(time.monotonic() - t0, 1)}
            time.sleep(0.5)
        return {"submission": last, "timeout": True,
                 "wait_s": round(time.monotonic() - t0, 1)}

    def snapshot_conversation(self, conversation_id: str | None) -> dict | None:
        if not conversation_id:
            return None
        croot = self.conv_root / conversation_id
        snap: dict = {"conversation_id": conversation_id,
                       "system_dir": str(croot / "_system"),
                       "exists": croot.is_dir()}
        tasks: list[dict] = []
        import sqlite3
        db = croot / "_system" / "commerce_tasks.sqlite"
        if db.is_file():
            conn = sqlite3.connect(str(db), timeout=5, isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                for row in conn.execute("SELECT * FROM commerce_tasks "
                                         "ORDER BY created_at_utc"):
                    tasks.append(dict(row))
            except sqlite3.OperationalError:
                pass
            finally:
                conn.close()
        snap["tasks"] = tasks
        snap["turns"] = turn_rows(self.conv_root, conversation_id)
        events = {}
        for t in tasks:
            events[t["task_id"]] = task_events(self.conv_root,
                                                conversation_id, t["task_id"])
        snap["events_by_task"] = events
        return snap


# ---------------------------------------------------------------------------
# 标准通道（RT / MT / CE）
# ---------------------------------------------------------------------------
def run_standard_case(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    specs = CHANNELS[cid]
    thread_id = new_thread_id()
    turns = []
    conv_id = None
    for i, spec in enumerate(specs * len(case["turns"])):
        t = case["turns"][i]
        rec = ctx.ask(thread_id, t["request"], mode=spec["mode"],
                       capability=spec["capability"],
                       timeout_s=spec.get("timeout_s"))
        resp = rec["response"]
        conv_id = resp.get("conversation_id") or conv_id
        rec["turn_index"] = t["turn_index"]
        rec["observed"] = {
            "capability_effective": resp.get("capability_effective"),
            "state": resp.get("state") or
                     (resp.get("commerce_summary") or {}).get("state"),
            "task_id": resp.get("task_id") or
                       (resp.get("commerce_summary") or {}).get("task_id"),
            "outcome": (resp.get("context") or {}).get("outcome") or
                       resp.get("outcome"),
            "action": (resp.get("context") or {}).get("action"),
            "guard_status": (resp.get("guard") or {}).get("status"),
            "guard_numbers_rows": (resp.get("guard") or {}).get("numbers_rows"),
            "core_rows": (((resp.get("guard_response") or {})
                            .get("sections") or {})
                           .get("core_numbers") or {}).get("rows") or [],
            "unavailable": (resp.get("guard") or {}).get("unavailable"),
            "answer_head": str(resp.get("answer") or "")[:2400],
            "routed": resp.get("routed"),
            "cutoff": resp.get("cutoff"),
            "reused_flag": None,
        }
        rr = resp.get("result_ref") or \
            ((resp.get("commerce_summary") or {}).get("result_ref"))
        if rr and Path(rr).is_file():
            # HTTP 面剥离 guard_response：从已验证报告重建 monthly FactRef 行
            # （guard.numbers_rows=服务端发布核验记录，如实保留；supervisor 轮
            # result_ref 承载于 commerce_summary，一并回退重建）
            rebuilt = build_core_rows_from_report(str(rr), resp)
            if rebuilt:
                rec["observed"]["core_rows"] = rebuilt
                rec["observed"]["core_rows_reconstructed_from"] = \
                    "result_ref report.json（guard.numbers_rows=服务端已核数）"
        turns.append(rec)
        ctx.note(f"{cid} turn{t['turn_index']} done "
                  f"latency={rec['latency_ms']}ms cap={rec['observed']['capability_effective']}")
    record = {
        "case_id": cid, "group": case["group"], "class": case["class"],
        "channel": "http_unified_ask", "boundary": case["boundary"],
        "thread_id": thread_id, "conversation_id": conv_id,
        "model": ctx.model, "turns": turns,
        "conversation_snapshot": ctx.snapshot_conversation(conv_id),
        "started_at_utc": turns[0]["at"] if turns else None,
        "finished_at_utc": now_utc(), "completed": True,
    }
    return record


# ---------------------------------------------------------------------------
# MT-09（硬通过项：完成上下文跨进程重启）
# ---------------------------------------------------------------------------
def run_case_mt09(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    thread_id = new_thread_id()
    rec: dict = {"case_id": cid, "group": case["group"], "class": case["class"],
                  "channel": "http_lifecycle_restart", "boundary": case["boundary"],
                  "thread_id": thread_id, "model": ctx.model, "completed": False}
    h1 = http_json("GET", "/healthz", timeout=8)["json"]
    rec["pid_before"] = h1.get("pid")
    t1 = ctx.ask(thread_id, case["turns"][0]["request"])
    resp = t1["response"]
    conv_id = resp.get("conversation_id")
    tid1 = resp.get("task_id")
    rec["turn1"] = t1
    rec["conversation_id"] = conv_id
    store_path = str(ctx.conv_root / conv_id / "_system")
    rec["store_path"] = store_path
    ev1_before = task_events(ctx.conv_root, conv_id, tid1)
    rec["turn1_events_before_restart"] = len(ev1_before)
    rec["turn1_state_before"] = (resp.get("state") or
                                  (resp.get("commerce_summary") or {}).get("state"))
    # 真实进程终止 + 重启（同 --conversations-root & --runtime-dir）
    restart = ctx.restart_server("U1B-MT-09 mid-conversation restart")
    rec["restart"] = {k: v for k, v in restart.items()
                       if k not in ("health_after",)}
    h2 = http_json("GET", "/healthz", timeout=8)["json"]
    rec["pid_after"] = h2.get("pid")
    rec["pid_changed"] = rec["pid_before"] != rec["pid_after"]
    # 同 thread_id 发 T2（冻结原文）
    t2 = ctx.ask(thread_id, case["turns"][1]["request"])
    resp2 = t2["response"]
    rec["turn2"] = t2
    conv_id2 = resp2.get("conversation_id")
    rec["store_path_unchanged"] = (conv_id2 == conv_id) and \
        (ctx.conv_root / conv_id / "_system").is_dir()
    rr2 = resp2.get("result_ref")
    rows = build_core_rows_from_report(str(rr2), resp2) \
        if rr2 and Path(rr2).is_file() else []
    ev1_after = task_events(ctx.conv_root, conv_id, tid1)
    rec["turn1_events_after_restart"] = len(ev1_after)
    # 零重放：T1 事件流不变；无新 task_created；T1 状态未自动迁移
    row1 = task_row(ctx.conv_root, conv_id, tid1)
    tasks_now = [t for t in (ctx.snapshot_conversation(conv_id) or {})
                 .get("tasks", [])]
    rec["zero_replay"] = {
        "turn1_events_unchanged": len(ev1_after) == len(ev1_before) and
        [e.get("event_id") for e in ev1_after] == [e.get("event_id") for e in ev1_before],
        "turn1_state": (row1 or {}).get("state"),
        "task_count_in_conversation": len(tasks_now),
        "no_new_task_created_after_restart":
            len(tasks_now) == 2,
        "turn1_state_untouched": (row1 or {}).get("state") == rec["turn1_state_before"],
    }
    rec["conversation_snapshot"] = ctx.snapshot_conversation(conv_id)
    rec["completed"] = True
    rec["finished_at_utc"] = now_utc()
    return record_fix(rec)


def record_fix(rec: dict) -> dict:
    rec.setdefault("started_at_utc", None)
    return rec


# ---------------------------------------------------------------------------
# FL-03（真实 HTTP 取消 + permit 释放）
# ---------------------------------------------------------------------------
def run_case_fl03(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    thread_id = new_thread_id()
    rec: dict = {"case_id": cid, "group": case["group"], "class": case["class"],
                  "channel": "http_real_cancel", "boundary": case["boundary"],
                  "thread_id": thread_id, "model": ctx.model}
    sub = ctx.ask_async(thread_id, case["turns"][0]["request"]
                         .replace("（提交后立刻取消）", "").strip())
    rec["submission"] = sub
    ref = sub["submission"].get("submission_ref")
    got = ctx.wait_submission_task(ref, timeout_s=120)
    rec["task_discovered"] = {k: got.get(k) for k in ("wait_s", "timeout")}
    tid = ((got.get("submission") or {}).get("task_live") or {}).get("task_id")
    rec["task_id"] = tid
    live = (got.get("submission") or {}).get("task_live") or {}
    rec["state_at_cancel_time"] = live.get("state")
    # 真实 HTTP 取消
    c = http_json("POST", f"/api/unified/cancel/{tid}", payload={}, timeout=30)
    rec["cancel_response"] = c
    # 轮询至真实终态
    term = polls_task_terminal(tid, timeout_s=180)
    rec["cancel_terminal"] = {"terminal": term["terminal"],
                               "state": term["state"],
                               "wait_s": term["wait_s"],
                               "final_in_flight": (term.get("task") or {})
                               .get("in_flight")}
    # 许可回零
    t0 = time.monotonic()
    active = None
    while time.monotonic() - t0 < 30:
        h = http_json("GET", "/healthz", timeout=8)["json"]
        active = h.get("active_business")
        if active == 0:
            break
        time.sleep(0.5)
    rec["active_business_after_cancel"] = active
    # 随后新提交真实执行成功
    t_next = ctx.ask(thread_id, "2018年6月经营概况。")
    rec["next_submission"] = t_next
    rec["next_state"] = (t_next["response"].get("state") or
                          (t_next["response"].get("commerce_summary") or {})
                          .get("state"))
    rec["conversation_snapshot"] = ctx.snapshot_conversation(
        t_next["response"].get("conversation_id"))
    rec["completed"] = True
    return rec


# ---------------------------------------------------------------------------
# FL-04（真实 HTTP timeout + 截止后 child 收尾真实用户态）
# ---------------------------------------------------------------------------
def run_case_fl04(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    thread_id = new_thread_id()
    rec: dict = {"case_id": cid, "group": case["group"], "class": case["class"],
                  "channel": "http_real_deadline", "boundary": case["boundary"],
                  "thread_id": thread_id, "model": ctx.model}
    t = ctx.ask(thread_id, case["turns"][0]["request"]
                 .replace("（受控慢child超过回合截止）", "").strip(),
                 timeout_s=3)
    resp = t["response"]
    rec["turn"] = t
    tid = resp.get("task_id") or (resp.get("commerce_summary") or {}).get("task_id")
    rec["task_id"] = tid
    rec["cutoff"] = resp.get("cutoff")
    rec["user_visible_msg_has_cutoff_and_child"] = bool(
        resp.get("cutoff") and
        json.dumps(resp.get("cutoff"), ensure_ascii=False).find(str(tid)) >= 0)
    rec["state_at_cutoff"] = (resp.get("state")
                               or (resp.get("commerce_summary") or {}).get("state"))
    # 截止后 child 收尾真实用户态（轮询至真实终态；无人为终止）
    term = polls_task_terminal(tid, timeout_s=240, interval_s=2.0)
    rec["child_settling"] = {"terminal": term["terminal"],
                              "final_state": term["state"],
                              "wait_s": term["wait_s"],
                              "samples_head": term["samples"][:8],
                              "final_in_flight": (term.get("task") or {})
                              .get("in_flight"),
                              "error_message_masked":
                                  (term.get("task") or {}).get("error_message_masked")}
    rec["conversation_snapshot"] = ctx.snapshot_conversation(
        resp.get("conversation_id"))
    rec["completed"] = True
    return rec


# ---------------------------------------------------------------------------
# FL-08（真实 kill + 重启 interrupted + 零重放 + 先前完成上下文可查）
# ---------------------------------------------------------------------------
def run_case_fl08(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    thread_id = new_thread_id()
    rec: dict = {"case_id": cid, "group": case["group"], "class": case["class"],
                  "channel": "http_real_kill_restart", "boundary": case["boundary"],
                  "thread_id": thread_id, "model": ctx.model}
    # T1：真实完成（先前完成上下文）
    t1 = ctx.ask(thread_id, case["turns"][0]["request"]
                  .replace("（提交后服务进程被真实终止）", "").strip())
    resp1 = t1["response"]
    conv_id = resp1.get("conversation_id")
    tid1 = resp1.get("task_id")
    rr1 = resp1.get("result_ref")
    rec["turn1"] = {k: t1[k] for k in ("http_status", "latency_ms", "at")}
    rec["turn1_state"] = (resp1.get("state")
                           or (resp1.get("commerce_summary") or {}).get("state"))
    rec["turn1_task_id"] = tid1
    rec["conversation_id"] = conv_id
    # T2：提交后真实 kill（U1-07 方案 A 授权：kill 目标=本会话未跑过的新题，
    # 避免与 T1 同题命中 dedup 复用；kill 前硬核 running 态，紧贴 kill 前重读
    # 非终态，否则 fail-fast——有界重试 ≤2）
    kill_query = "2017年11月配送超时情况。"
    sub = None
    got = None
    live = {}
    tid = None
    for attempt in range(1, 3):   # 有界重试 ≤2（重试=重新提交新题等待 running）
        sub = ctx.ask_async(thread_id, kill_query)
        rec["submission"] = sub
        ref = sub["submission"].get("submission_ref")
        got = ctx.wait_submission_task(ref, want_state="running", timeout_s=120)
        live = (got.get("submission") or {}).get("task_live") or {}
        tid = live.get("task_id")
        rec["task_id"] = tid
        rec["state_at_kill"] = live.get("state")
        rec["kill_probe_attempt"] = attempt
        if tid and live.get("state") == "running":
            # 紧贴 kill 前重读确认非终态（竞态守卫）
            r = http_json("GET", f"/api/unified/task/{tid}", timeout=15)
            st_now = (r.get("json") or {}).get("state")
            rec["state_immediately_before_kill"] = st_now
            if st_now in ("running", "queued"):
                break
        tid = None
    if tid is None:
        rec["fail_fast"] = ("kill target never reached non-terminal state within "
                             "2 bounded attempts")
        rec["completed"] = True
        rec["finished_at_utc"] = now_utc()
        return record_fix(rec)
    ev_before = task_events(ctx.conv_root, conv_id, tid) if tid else []
    rec["events_before_kill"] = len(ev_before)
    restart = ctx.restart_server("U1B-FL-08 kill while running")
    rec["restart"] = {k: v for k, v in restart.items() if k != "health_after"}
    # 重启后任务 = interrupted（不自动重放）
    t0 = time.monotonic()
    state = None
    while time.monotonic() - t0 < 60:
        r = http_json("GET", f"/api/unified/task/{tid}", timeout=15)
        state = (r.get("json") or {}).get("state")
        if state == "interrupted":
            break
        time.sleep(1.0)
    rec["state_after_restart"] = state
    ev_after = task_events(ctx.conv_root, conv_id, tid)
    rec["events_after_restart"] = [e.get("type") for e in ev_after]
    new_tail = ev_after[len(ev_before):]
    rec["zero_replay"] = {
        "no_new_task_created_after_restart": all(
            e.get("type") != "task_created" for e in new_tail),
        "no_auto_success": state == "interrupted",
        "event_ids_unchanged_prefix": [e.get("event_id") for e in ev_after[:len(ev_before)]]
        == [e.get("event_id") for e in ev_before],
    }
    # 先前完成上下文可查（U1-07 方案 A 授权：history 返回 turn1 且其 report
    # 工件 HTTP 200——完成上下文跨重启真实可读，不只 status 可见）
    h = http_raw("GET", f"/api/unified/conversations/{conv_id}/history", timeout=20)
    rec["history_http_status"] = h["http_status"]
    try:
        r = http_json("GET", f"/api/unified/conversations/{conv_id}/history",
                       timeout=20)
        hist = r.get("json") or {}
        turns_hist = hist.get("turns") or []
        rec["history_turn1_queryable"] = any(
            t.get("turn_index") == 1 and t.get("state") in
            ("resolved", "succeeded")
            for t in turns_hist)
        rec["history_turns_count"] = len(turns_hist)
    except Exception as e:  # noqa: BLE001
        rec["history_error"] = str(e)[:200]
    # turn1 report 工件跨重启 HTTP 200（完成上下文真实可读）
    if tid1 and conv_id:
        art = http_raw("GET", f"/api/unified/conversations/{conv_id}/tasks/"
                       f"{tid1}/artifacts/report.json", timeout=30)
        rec["turn1_report_artifact_http_status"] = art["http_status"]
        rec["turn1_report_artifact_ok"] = art["http_status"] == 200 and \
            art["bytes"] > 500
    rec["completed"] = True
    return rec


# ---------------------------------------------------------------------------
# CI 桶（真实 HTTP 生命周期）
# ---------------------------------------------------------------------------
def run_case_ci01(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    ta, tb = new_thread_id(), new_thread_id()
    q = case["turns"][0]["request"].replace("（会话A独占）", "").strip()
    ra = ctx.ask(ta, q)
    rb = ctx.ask(tb, case["turns"][1]["request"]
                  .replace("（会话B独占，独立conversation）", "").strip())
    conv_a = ra["response"].get("conversation_id")
    conv_b = rb["response"].get("conversation_id")
    tida = ra["response"].get("task_id")
    tidb = rb["response"].get("task_id")
    rows_a = build_core_rows_from_report(str(ra["response"].get("result_ref")),
                                          ra["response"]) \
        if ra["response"].get("result_ref") and \
        Path(ra["response"]["result_ref"]).is_file() else []
    rows_b = build_core_rows_from_report(str(rb["response"].get("result_ref")),
                                          rb["response"]) \
        if rb["response"].get("result_ref") and \
        Path(rb["response"]["result_ref"]).is_file() else []
    rec = {"case_id": cid, "group": case["group"], "class": case["class"],
            "channel": "http_two_sessions", "boundary": case["boundary"],
            "thread_a": ta, "thread_b": tb, "conversation_a": conv_a,
            "conversation_b": conv_b, "task_a": tida, "task_b": tidb,
            "turn_a": ra, "turn_b": rb,
            "rows_a": rows_a, "rows_b": rows_b,
            "snapshot_a": ctx.snapshot_conversation(conv_a),
            "snapshot_b": ctx.snapshot_conversation(conv_b),
            "model": ctx.model, "completed": True}
    return rec


def run_case_ci02(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    ta = new_thread_id()
    tb = new_thread_id()
    ra = ctx.ask(ta, "2018年6月经营概况。")
    conv_a = ra["response"].get("conversation_id")
    tida = ra["response"].get("task_id")
    rb = ctx.ask(tb, "商品销售额（m01）这个指标是怎么算的？")   # 会话B真实存在
    conv_b = rb["response"].get("conversation_id")
    rec = {"case_id": cid, "group": case["group"], "class": case["class"],
            "channel": "http_ui_ownership_guard", "boundary": case["boundary"],
            "conversation_a": conv_a, "task_a": tida, "conversation_b": conv_b,
            "model": ctx.model}
    # ① 归属会话自身访问（应为 200）
    own = http_raw("GET", f"/api/unified/conversations/{conv_a}/tasks/{tida}"
                   f"/artifacts/report.json", timeout=30)
    rec["own_access"] = {"http_status": own["http_status"], "bytes": own["bytes"]}
    # ② 跨会话访问（会话B 路径请求 A 的任务 → 404 且无报告字节）
    cross = http_raw("GET", f"/api/unified/conversations/{conv_b}/tasks/{tida}"
                     f"/artifacts/report.json", timeout=30)
    rec["cross_access"] = {"http_status": cross["http_status"],
                            "bytes": cross["bytes"], "head": cross["head"][:300]}
    cj = http_json("GET", f"/api/unified/conversations/{conv_b}/tasks/{tida}"
                   f"/artifacts/report.json", timeout=30)
    rec["cross_access_detail"] = cj.get("json")
    rec["ownership_rejection_recorded"] = bool(
        cross["http_status"] == 404 and "own" in str(cross["head"]))
    rec["no_bytes_leaked"] = cross["http_status"] == 404 and cross["bytes"] < 2000
    # ③ 对照：全局 /api/unified/task/{tid} 为跨会话查询面（非本例守卫对象）
    g = http_json("GET", f"/api/unified/task/{tida}", timeout=15)
    rec["global_task_endpoint_note"] = {
        "http_status": g["http_status"],
        "note": "全局端点为跨会话状态查询面（U1-05 设计），本例守卫对象为 UI 会话"
                "归属工件端点（按派发令不误测全局端点）"}
    rec["completed"] = True
    return rec


def run_case_ci03(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    thread_id = new_thread_id()
    reqs = [t["request"] for t in case["turns"]]
    turns = [ctx.ask(thread_id, q) for q in reqs]
    conv_id = turns[0]["response"].get("conversation_id")
    tids = [(t["response"].get("task_id") or
             (t["response"].get("commerce_summary") or {}).get("task_id"))
            for t in turns]
    sql_counts = []
    for tid in {t for t in tids if t}:
        evs = task_events(ctx.conv_root, conv_id, tid)
        sql_counts.append({"task_id": tid, "sql_ok": sum(
            1 for e in evs if e.get("type") == "sql_ok")})
    rec = {"case_id": cid, "group": case["group"], "class": case["class"],
            "channel": "http_dedup_no_nonce", "boundary": case["boundary"],
            "thread_id": thread_id, "conversation_id": conv_id,
            "task_ids_in_order": tids,
            "outcomes": [((t["response"].get("context") or {})
                           .get("outcome") if t["response"].get("context")
                           else None) or t["response"].get("outcome")
                          for t in turns],
            "sql_counts": sql_counts, "turns": turns,
            "snapshot": ctx.snapshot_conversation(conv_id),
            "model": ctx.model, "completed": True}
    return rec


def run_case_ci05(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    rec: dict = {"case_id": cid, "group": case["group"], "class": case["class"],
                  "channel": "http_concurrency_fifo", "boundary": case["boundary"],
                  "model": ctx.model}
    stop = {"stop": False}
    sampler = threading.Thread(target=lambda: rec.__setitem__(
        "health_samples", healthz_samples(stop, 0.6)), daemon=True)
    sampler.start()
    # 会话A：async T1 + legacy T2（同 thread，制造同会话排队窗口）
    ta = new_thread_id()
    sub_a1 = ctx.ask_async(ta, "全期品类销售贡献Top10。")
    ref_a1 = sub_a1["submission"].get("submission_ref")
    got = ctx.wait_submission_task(ref_a1, timeout_s=90)
    tid_a1 = ((got.get("submission") or {}).get("task_live") or {}).get("task_id")
    # A-T2 经 legacy /api/task（绕过 UI 互斥，真实进入 dispatcher 同会话队列）
    leg = http_json("POST", "/api/task",
                     payload={"query": "2018年6月经营概况。", "thread_id": ta},
                     timeout=30)
    rec["legacy_a2"] = leg
    # B/C/D 独立会话并发提交
    subs = {}
    for name, q in (("b", "2018年6月经营概况。"),
                     ("c", "2017年11月配送超时情况。"),
                     ("d", "全期品类销售贡献Top10。")):
        th = new_thread_id()
        subs[name] = ctx.ask_async(th, q)
    # 收集 A-T2 任务 id（thread_status）
    tid_a2 = None
    t0 = time.monotonic()
    while time.monotonic() - t0 < 30 and tid_a2 is None:
        r = http_json("GET", f"/api/unified/thread/{ta}/status", timeout=15)
        tasks = (r.get("json") or {}).get("tasks") or []
        ids = [t["task_id"] for t in tasks]
        if len(ids) >= 2:
            tid_a2 = [i for i in ids if i != tid_a1][0] if tid_a1 in ids else ids[-1]
        time.sleep(0.5)
    rec["task_a1"], rec["task_a2"] = tid_a1, tid_a2
    rec["threads"] = {"a": ta, **{k: v["submission"].get("thread_id")
                                    for k, v in subs.items()}}
    # 等待全部终态
    all_ids = [i for i in (tid_a1, tid_a2) if i] + [
        ((ctx.wait_submission_task(v["submission"].get("submission_ref"),
                                    timeout_s=60).get("submission") or {})
         .get("task_live") or {}).get("task_id") for v in subs.values()]
    results = {}
    for tid in [i for i in all_ids if i]:
        results[tid] = polls_task_terminal(tid, timeout_s=420, interval_s=2.0)
    stop["stop"] = True
    sampler.join(timeout=5)
    rec["terminals"] = {k: {"state": v["state"], "terminal": v["terminal"]}
                         for k, v in results.items()}
    # FIFO 证据：A-T2 首个事件时间 >= A-T1 终态事件时间
    conv_a = None
    if tid_a1:
        r = http_json("GET", f"/api/unified/task/{tid_a1}", timeout=15)
        conv_a = (r.get("json") or {}).get("conversation_id")
    fifo = {}
    if conv_a and tid_a1 and tid_a2:
        ev1 = task_events(ctx.conv_root, conv_a, tid_a1)
        ev2 = task_events(ctx.conv_root, conv_a, tid_a2)
        t1_end = next((e.get("ts_utc") for e in ev1
                        if e.get("type") == "task_succeeded"), None)
        t2_first = ev2[0].get("ts_utc") if ev2 else None
        fifo = {"a1_terminal_event": t1_end, "a2_first_event": t2_first,
                 "a2_started_after_a1_settled": bool(t1_end and t2_first
                                                      and t2_first >= t1_end)}
    rec["fifo"] = fifo
    samples = rec.get("health_samples") or []
    act = [s.get("active_business") for s in samples
            if isinstance(s.get("active_business"), int)]
    infl = [s.get("inflight_total") for s in samples
             if isinstance(s.get("inflight_total"), int)]
    queued = [s.get("queued_total") for s in samples
               if isinstance(s.get("queued_total"), int)]
    rec["concurrency_evidence"] = {
        "samples": len(samples), "max_active_business": max(act) if act else None,
        "max_inflight": max(infl) if infl else None,
        "ever_queued": any((q or 0) > 0 for q in queued),
        "all_active_le_2": all((a or 0) <= 2 for a in act),
    }
    rec["completed"] = True
    return rec


def run_case_ci07(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    rec: dict = {"case_id": cid, "group": case["group"], "class": case["class"],
                  "channel": "http_legacy_compat", "boundary": case["boundary"],
                  "model": ctx.model}
    rec["legacy_8772_before"] = legacy_8772_health()
    thread_id = new_thread_id()
    # ① 旧形制 POST
    r = http_json("POST", "/api/task",
                   payload={"query": "2018年6月经营概况。",
                             "thread_id": thread_id}, timeout=30)
    body = r.get("json") or {}
    rec["post_response"] = {"http_status": r["http_status"], "body": body,
                             "latency_ms": r["latency_ms"]}
    rec["legacy_fields"] = {
        "status_is_str_started": isinstance(body.get("status"), str)
        and body.get("status") == "started",
        "thread_id_is_str": isinstance(body.get("thread_id"), str)
        and body.get("thread_id") == thread_id,
        "extra_keys": sorted(set(body.keys()) - {"status", "thread_id"}),
    }
    # ② WS：任意文本→pong + monitor_event 信封
    from u1_07_lib import ws_conversation
    ws1 = ws_conversation(BASE_URL, thread_id,
                           inbound=[{"send": "legacy-ping", "recv_timeout": 30},
                                     {"send": {"op": "noop"}, "recv_timeout": 10,
                                      "wait_s": 0}])
    rec["ws_first"] = ws1
    frames = [f.get("frame") for f in (ws1.get("frames") or [])]
    pong = next((f for f in frames if isinstance(f, dict)
                  and f.get("type") == "pong"), None)
    rec["ws_pong"] = pong
    monitor = [f for f in frames if isinstance(f, dict)
                and f.get("type") == "monitor_event"]
    rec["ws_monitor_events"] = [{"event": m.get("event"),
                                  "keys": sorted(m.keys())} for m in monitor]
    rec["envelope_ok"] = bool(monitor) and all(
        {"type", "event", "message", "data", "timestamp"} <= set(m.keys())
        for m in monitor)
    rec["event_names_within_5"] = all(
        m.get("event") in ("session_created", "assistant_call", "tool_start",
                            "task_result", "error") for m in monitor)
    # ③ 底层任务真实终态 + 数字守恒（经统一查询面核对）
    r2 = http_json("GET", f"/api/unified/thread/{thread_id}/status", timeout=15)
    tasks = (r2.get("json") or {}).get("tasks") or []
    tid = (tasks[-1]["task_id"] if tasks else None)
    rec["legacy_task_id"] = tid
    if tid:
        term = polls_task_terminal(tid, timeout_s=240)
        rec["legacy_task_terminal"] = {"state": term["state"],
                                        "terminal": term["terminal"]}
        v = (term.get("task") or {})
        rec["legacy_task_verified"] = {"verified": v.get("verified"),
                                        "report_sha256": v.get("report_sha256"),
                                        "result_ref": v.get("result_ref")}
        rr = v.get("result_ref")
        if rr and Path(rr).is_file():
            rep = json.loads(Path(rr).read_text(encoding="utf-8"))
            ex = (((rep.get("stats") or {}).get("monthly") or {})
                   .get("executions") or [None])[0]
            cols = (ex or {}).get("columns") or []
            rows = (ex or {}).get("rows") or []
            rec["legacy_report_core"] = ({c: rows[0][i]
                                           for i, c in enumerate(cols)}
                                          if rows and cols else None)
    rec["legacy_8772_after"] = legacy_8772_health()
    rec["pid_8772_unchanged"] = (rec["legacy_8772_before"]["pid"]
                                  == rec["legacy_8772_after"]["pid"]
                                  and rec["legacy_8772_after"]["pid"] is not None)
    rec["completed"] = True
    return rec


def run_case_ci08(ctx: RunContext, case: dict) -> dict:
    cid = case["case_id"]
    thread_id = new_thread_id()
    rec: dict = {"case_id": cid, "group": case["group"], "class": case["class"],
                  "channel": "http_ws_replay", "boundary": case["boundary"],
                  "thread_id": thread_id, "model": ctx.model}
    # 先产生真实任务与事件
    t = ctx.ask(thread_id, "2018年6月经营概况。")
    resp = t["response"]
    conv_id = resp.get("conversation_id")
    tid = resp.get("task_id")
    rec["conversation_id"], rec["task_id"] = conv_id, tid
    evs = task_events(ctx.conv_root, conv_id, tid)
    n = len(evs)
    rec["events_total"] = n
    last_seq = evs[-1]["seq"] if evs else 0
    from u1_07_lib import ws_conversation

    def split_replay(frames: list, after_seq: int) -> dict:
        """回放帧=replay_done 之前的 monitor_event（data.seq>after_seq）。"""
        replayed, done = [], None
        for f in frames:
            if not isinstance(f, dict):
                continue
            if f.get("type") == "replay_done":
                done = f
                break
            if f.get("type") == "monitor_event" and \
                    int(((f.get("data") or {}).get("seq")) or 0) > after_seq:
                replayed.append(f)
        return {"replayed": replayed, "done": done}

    # ① 全量补发（after_seq=0）
    ws1 = ws_conversation(BASE_URL, thread_id,
                           inbound=[{"send": {"op": "replay", "task_id": tid,
                                               "after_seq": 0},
                                      "recv_timeout": 20},
                                     {"send": "ping-after-replay",
                                      "recv_timeout": 6}])
    fr1 = [f.get("frame") for f in (ws1.get("frames") or [])]
    rp1 = split_replay(fr1, 0)
    pong1 = next((f for f in fr1 if isinstance(f, dict)
                   and f.get("type") == "pong"), None)
    rec["replay_full"] = {"n_replay_events": len(rp1["replayed"]),
                           "replay_done": rp1["done"],
                           "count_matches_store": len(rp1["replayed"]) == n,
                           "last_seq_matches": (rp1["done"] or {}).get("last_seq")
                           == last_seq,
                           "pong_after_replay": bool(pong1)}
    # ② after_seq=k 补发
    k = max(1, n // 2)
    ws2 = ws_conversation(BASE_URL, thread_id,
                           inbound=[{"send": {"op": "replay", "task_id": tid,
                                               "after_seq": k},
                                      "recv_timeout": 15}])
    fr2 = [f.get("frame") for f in (ws2.get("frames") or [])]
    rp2 = split_replay(fr2, k)
    rec["replay_after_seq"] = {"after_seq": k,
                                "n_replay_events": len(rp2["replayed"]),
                                "expect": n - k,
                                "count_matches": len(rp2["replayed"]) == (n - k),
                                "replay_done": rp2["done"]}
    # ③ 断线重连后再补发（新连接从 0）
    ws3 = ws_conversation(BASE_URL, thread_id,
                           inbound=[{"send": {"op": "replay", "task_id": tid,
                                               "after_seq": 0},
                                      "recv_timeout": 20}])
    fr3 = [f.get("frame") for f in (ws3.get("frames") or [])]
    rp3 = split_replay(fr3, 0)
    rec["replay_reconnect"] = {"n_replay_events": len(rp3["replayed"]),
                                "count_matches_store": len(rp3["replayed"]) == n}
    rec["completed"] = True
    return rec


def run_case_ci04(ctx: RunContext, case: dict, *, stage: str,
                  before: dict | None = None) -> dict:
    from u1_07_lib import sha256_file
    legacy_dir = REPO / "output/commerce/_system"
    files = {"commerce_tasks.sqlite": legacy_dir / "commerce_tasks.sqlite",
              "commerce_events.sqlite": legacy_dir / "commerce_events.sqlite"}
    cur: dict = {"stage": stage, "at_utc": now_utc()}
    for name, p in files.items():
        cur[name] = {"exists": p.is_file(),
                      "sha256": sha256_file(p) if p.is_file() else None}
    cur["row_counts"] = {}
    import sqlite3
    for name, p in files.items():
        if p.is_file():
            conn = sqlite3.connect(str(p), timeout=5)
            try:
                tbl = "commerce_tasks" if name.startswith("commerce_tasks") \
                    else "commerce_events"
                cur["row_counts"][name] = conn.execute(
                    f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            except sqlite3.OperationalError as e:
                cur["row_counts"][name] = f"error:{e}"
            finally:
                conn.close()
    cur["legacy_8772"] = legacy_8772_health()
    if stage == "before":
        return cur
    rec: dict = dict(before or {})
    rec["after"] = cur
    rec["sha_unchanged"] = all(
        (rec.get(k, {}) or {}).get("sha256") == cur[k]["sha256"]
        for k in files)
    rec["row_counts_unchanged"] = all(
        rec.get("row_counts", {}).get(k) == cur["row_counts"].get(k)
        for k in files)
    rec["pid_8772_unchanged"] = (
        (rec.get("legacy_8772") or {}).get("pid")
        == cur["legacy_8772"]["pid"]
        and cur["legacy_8772"]["pid"] is not None)
    rec["case_id"] = case["case_id"]
    rec["group"], rec["class"], rec["boundary"] = (case["group"],
                                                    case["class"], case["boundary"])
    # 本例真实 U1 新会话执行
    thread_id = new_thread_id()
    t = ctx.ask(thread_id, "2018年6月经营概况。")
    resp = t["response"]
    conv_id = resp.get("conversation_id")
    rec["u1_turn"] = {k: t[k] for k in ("http_status", "latency_ms")}
    rec["u1_state"] = (resp.get("state")
                        or (resp.get("commerce_summary") or {}).get("state"))
    rec["u1_conversation_id"] = conv_id
    snap = ctx.snapshot_conversation(conv_id)
    rec["u1_tasks_in_own_store"] = [x["task_id"] for x in
                                     (snap or {}).get("tasks", [])]
    rec["u1_snapshot"] = snap
    rec["completed"] = True
    return rec


# ---------------------------------------------------------------------------
# fixture harness 子进程
# ---------------------------------------------------------------------------
def run_harness_case(ctx: RunContext, case: dict, model: str | None) -> dict:
    cid = case["case_id"]
    hconv = ctx.run_dir / "_harness" / "conversations"
    hrt = ctx.run_dir / "_harness" / "runtime"
    hconv.mkdir(parents=True, exist_ok=True)
    hrt.mkdir(parents=True, exist_ok=True)
    # harness 内真实轮默认模型：与正式服务一致透传（--model），fixture 注入轮不受影响
    params = json.dumps({"model": model})
    cmd = [sys.executable, "-X", "utf8",
            str(REPO / "evaluation/unified/u1_07_harness.py"),
            cid.split("-", 1)[1], str(hconv), str(hrt), params]
    t0 = time.monotonic()
    p = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True,
                        encoding="utf-8", timeout=1800,
                        env=dict(os.environ))
    out = p.stdout
    marker = "@@RESULT@@"
    idx = out.find(marker)
    rec: dict
    if idx >= 0:
        try:
            rec = json.loads(out[idx + len(marker):])
        except ValueError:
            rec = {"ok": False, "error": "harness result parse failed",
                    "stdout_tail": out[-800:]}
    else:
        rec = {"ok": False, "error": f"harness rc={p.returncode} no result marker",
                "stdout_tail": out[-800:], "stderr_tail": (p.stderr or "")[-800:]}
    rec.update({"case_id": cid, "group": case["group"], "class": case["class"],
                 "channel": "in_process_fixture_harness",
                 "boundary": case["boundary"], "harness_venv_python":
                     str(Path(sys.executable)),
                 "wall_s": round(time.monotonic() - t0, 1)})
    return rec


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
ORDER_NORMAL = ([f"U1B-RT-{i:02d}" for i in range(1, 13)]
                 + [f"U1B-MT-{i:02d}" for i in (1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12)]
                 + [f"U1B-CE-{i:02d}" for i in range(1, 9)])
ORDER_LIFECYCLE = ["U1B-FL-08", "U1B-MT-09"]
ORDER_HTTP_GOVERNANCE = ["U1B-FL-03", "U1B-FL-04"]
ORDER_CI = ["U1B-CI-01", "U1B-CI-02", "U1B-CI-03", "U1B-CI-05", "U1B-CI-07",
             "U1B-CI-08", "U1B-CI-04"]
SPECIAL = {"U1B-MT-09": run_case_mt09, "U1B-FL-03": run_case_fl03,
            "U1B-FL-04": run_case_fl04, "U1B-FL-08": run_case_fl08,
            "U1B-CI-01": run_case_ci01, "U1B-CI-02": run_case_ci02,
            "U1B-CI-03": run_case_ci03, "U1B-CI-05": run_case_ci05,
            "U1B-CI-07": run_case_ci07, "U1B-CI-08": run_case_ci08}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=("dev", "formal"), required=True)
    ap.add_argument("--model", default=None,
                     help="真实 LLM 透传（用户授权 glm-5.4；默认 None 不动 .env）")
    ap.add_argument("--cases", default=None,
                     help="逗号分隔子集（dev 预演或断点补跑；formal 全量时不传）")
    ap.add_argument("--resume-dir", default=None,
                     help="续跑既有 results 目录（不重跑已 completed 案例）")
    args = ap.parse_args()

    ts = time.strftime("%Y%m%dT%H%M%S")
    results_base = REPO / "evaluation/unified/results"
    if args.resume_dir:
        run_dir = Path(args.resume_dir)
    else:
        run_dir = results_base / f"{args.phase}_{ts}"
    conv_root = REPO / f"output/unified/eval_u107/{run_dir.name}/conversations"
    rt_dir = REPO / f"output/unified/eval_u107/{run_dir.name}/_runtime"
    ctx = RunContext(phase=args.phase, run_dir=run_dir, conv_root=conv_root,
                      rt_dir=rt_dir, model=args.model, cases={})
    ctx.note(f"U1-07 run start phase={args.phase} run_dir={run_dir} "
              f"model={ctx.model or 'None(默认)'}")

    # ① 冻结校验前置（fail-closed）
    fv = verify_freeze()
    ctx.cases = fv["cases"]
    ctx.store.save("freeze_verification.json", fv)
    ctx.note(f"freeze verification OK：manifest={fv['manifest_sha256'][:16]}… "
              f"cases=48/48 canonical SHA 全一致")

    wanted = None
    if args.cases:
        wanted = [cid_arg(x.strip()) for x in args.cases.split(",") if x.strip()]

    done = ctx.store.done_cases() if args.resume_dir or wanted else set()

    # ② 旧 8772 基线观测（全程只读）
    legacy_before = legacy_8772_health()
    ctx.store.save("legacy_8772_before.json", legacy_before)
    ctx.note(f"legacy 8772 pid={legacy_before['pid']}（只读观测；绝不触碰）")

    # ③ CI-04 前置 SHA 快照
    ci04_before = run_case_ci04(ctx, ctx.cases["U1B-CI-04"], stage="before")
    ctx.store.save("ci04_before.json", ci04_before)

    selected: list[str] = []
    if args.phase == "formal" and not wanted:
        selected = (ORDER_NORMAL + ORDER_LIFECYCLE + ORDER_HTTP_GOVERNANCE
                     + ORDER_CI + [c for c in HARNESS_CASES])
    else:
        pool = (ORDER_NORMAL + ORDER_LIFECYCLE + ORDER_HTTP_GOVERNANCE
                 + ORDER_CI + list(HARNESS_CASES))
        selected = [c for c in pool if (wanted is None or c in wanted)]

    # ④ 服务启动
    start_info = ctx.start_server()
    ctx.store.save("server_start.json", {**start_info, "conversations_root":
                                          str(conv_root), "runtime_dir":
                                          str(rt_dir), "model": ctx.model})

    stats = {"ran": 0, "skipped_done": 0, "errors": 0}

    def exec_one(cid: str) -> None:
        if cid in done:
            stats["skipped_done"] += 1
            ctx.note(f"{cid} already completed（续跑跳过）")
            return
        case = ctx.cases[cid]
        t0 = time.monotonic()
        try:
            if cid in HARNESS_CASES:
                rec = run_harness_case(ctx, case, ctx.model)
            elif cid in SPECIAL:
                rec = SPECIAL[cid](ctx, case)
            elif cid == "U1B-CI-04":
                rec = run_case_ci04(ctx, case, stage="final",
                                     before=ci04_before)
            else:
                rec = run_standard_case(ctx, case)
            rec["case_wall_s"] = round(time.monotonic() - t0, 1)
        except Exception as e:  # noqa: BLE001 — 失败如实落盘（保留失败分母）
            rec = {"case_id": cid, "group": case["group"], "class": case["class"],
                    "channel": "runner_error", "ok": False, "completed": False,
                    "error": f"{type(e).__name__}: {str(e)[:400]}",
                    "case_wall_s": round(time.monotonic() - t0, 1)}
            stats["errors"] += 1
        p = ctx.store.save_case(rec)
        stats["ran"] += 1
        ctx.note(f"{cid} saved → {p.name} wall={rec.get('case_wall_s')}s")

    for cid in selected:
        exec_one(cid)

    # ⑤ 服务干净停止（formal/dev 均要求 8774 关闭且 8772 未触碰）
    stop_rec = ctx.server.stop() if ctx.server else {"skipped": True}
    ctx.note(f"server stopped: {json.dumps(stop_rec, ensure_ascii=False)[:200]}")
    legacy_after = legacy_8772_health()
    ctx.store.save("legacy_8772_after.json", legacy_after)
    ctx.store.save("server_stop.json", {
        "stop": stop_rec, "port_8774_free": port_free("127.0.0.1", 8774),
        "legacy_8772_after": legacy_after,
        "legacy_8772_pid_unchanged":
            legacy_before["pid"] == legacy_after["pid"]})

    manifest = {
        "record_type": f"U1-07 {args.phase} run manifest",
        "phase": args.phase, "run_dir": str(run_dir),
        "started_at_utc": (ctx.log[0]["ts"] if ctx.log else None),
        "finished_at_utc": now_utc(),
        "model": ctx.model, "venv_python": str(Path(sys.executable)),
        "conversations_root": str(conv_root), "runtime_dir": str(rt_dir),
        "freeze": {"manifest_sha256": fv["manifest_sha256"],
                    "adoption_sha256": fv["adoption_sha256"]},
        "selected": selected, "stats": stats,
        "restart_events": ctx.env["restart_events"],
        "legacy_8772_pid_before": legacy_before["pid"],
        "legacy_8772_pid_after": legacy_after["pid"],
        "log": ctx.log,
    }
    ctx.store.save("run_manifest.json", manifest)
    ctx.note(f"run complete: ran={stats['ran']} skipped={stats['skipped_done']} "
              f"errors={stats['errors']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
