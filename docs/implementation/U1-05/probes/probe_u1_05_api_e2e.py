# -*- coding: utf-8 -*-
"""U1-05 真实 API E2E 与生命周期（真实子进程 127.0.0.1:8774；glm-5.4 用户授权）。

段：H 健康 / L1 legacy /api/task（生成回显+后台线程真实任务）/ W WS pong+五键五名
/ D 同会话去重 / I 两客户端隔离 / U 统一 ask 三能力（knowledge/research/supervisor）
/ P 参数非法 4xx / R WS 断连重连 seq 补发 / C 取消（queued→cancelled+许可释放）
/ T 超时（真实截止） / S 真实子进程重启 interrupted+NF2 透出+零自动重放
/ O 旧8772不受影响 / F 端口干净释放（无孤儿）。

守卫语义断言（与冻结 unified_response 状态机一致）：
- guard.status ∈ {published, verification_failed}；verification_failed 仅当
  unavailable 全部为 UNAUTHORIZED_NUMBER_IN_NARRATIVE（守卫叙事扫描对 KB/网络
  文本中未经核实数字的 fail-closed 拒绝——真实且正确的行为）时视为守卫如实生效；
- guard.status == "failed" 仅出现在运行时错误回执（诚实错误面），任何 U 检查
  遇之即 FAIL。
所有段用 phase 包裹：单段异常记为 PHASE_*_no_crash FAIL 并继续（不丢后续证据）；
结果 JSON 无论成败必落盘；全部临时进程 finally 收口并校验 8774 零残留。
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
import httpx  # noqa: E402
from websockets.sync.client import connect as ws_connect  # noqa: E402

BASE = "http://127.0.0.1:8774"
CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {json.dumps(detail, ensure_ascii=False)[:320]}", flush=True)


@contextmanager
def phase(name: str):
    """单段异常隔离：记 PHASE_*_no_crash FAIL 后继续后续段（保证据分母）。"""
    try:
        yield
    except Exception as e:  # noqa: BLE001 — 记录后继续，不丢整轮证据
        check(f"PHASE_{name}_no_crash", False,
              error=f"{type(e).__name__}: {str(e)[:300]}")
        print(f"[PHASE-FAIL] {name}: {type(e).__name__}: {str(e)[:200]}", flush=True)


def port_occupied(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex(("127.0.0.1", port)) == 0


def wait_health(timeout_s: float) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            h = httpx.get(f"{BASE}/healthz", timeout=2.0)
            if h.status_code == 200:
                return h.json()
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    return {}


def guard_ok(guard: dict | None) -> bool:
    """published；或 verification_failed 且 unavailable 全为叙事扫描拒绝
    （守卫对未核实数字 fail-closed=正确行为）。failed/缺失=假。"""
    if not isinstance(guard, dict):
        return False
    st = guard.get("status")
    if st == "published":
        return True
    if st == "verification_failed":
        un = guard.get("unavailable") or []
        return bool(un) and all(
            (u.get("status_code") == "UNAUTHORIZED_NUMBER_IN_NARRATIVE")
            for u in un)
    return False


def main() -> int:
    run_id = time.strftime("%Y%m%dT%H%M%S", time.localtime())
    ev = REPO / "docs/implementation/U1-05/probes/evidence" / run_id
    (ev / "conversations").mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    model = "glm-5.4"   # 用户授权（默认 None 不变）
    server_args_base = [sys.executable, "-X", "utf8",
                         str(REPO / "api/unified_app.py"),
                         "--conversations-root", str(ev / "conversations"),
                         "--runtime-dir", str(ev / "runtime"), "--model", model]
    procs: list[subprocess.Popen] = []
    server_logs: list[str] = []

    def start_server(tag: str) -> subprocess.Popen:
        log_path = ev / f"server_{tag}.log"
        logf = open(log_path, "ab")
        p = subprocess.Popen(server_args_base, cwd=str(REPO),
                              stdout=logf, stderr=subprocess.STDOUT)
        procs.append(p)
        server_logs.append(str(log_path))
        return p

    def kill_all() -> None:
        for p in procs:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    p.kill()
                    try:
                        p.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        pass

    # 端口空闲预检（占用=fail-closed）
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        try:
            s.bind(("127.0.0.1", 8774))
            free = True
        except OSError:
            free = False
    check("PORT_8774_free_before_start", free)

    # 旧 8772 基线（占用状态快照；全程不触碰）
    old_8772_before = port_occupied(8772)
    check("LEGACY_8772_occupied_baseline", old_8772_before,
          note="旧服务在位快照（只读探测，不触碰）")

    try:
        with phase("H"):
            proc = start_server("a")
            health = wait_health(60)
            check("H_server_ready_single_process",
                  bool(health) and isinstance(health.get("pid"), int)
                  and health.get("process_count") == 1 and health.get("workers") == 1
                  and health.get("dispatcher_capacity") == 2
                  and isinstance(health.get("active_business"), int),
                  health={k: health.get(k) for k in
                          ("pid", "process_count", "workers", "dispatcher_capacity",
                           "active_business", "inflight_total", "queued_total")},
                  note="真实 pid/单进程单 worker/容量2/全局活跃业务计数")

        # ---- L1：legacy /api/task 生成回显（无 thread_id → uuid4 带连字符） ----
        with phase("L1"):
            rgen = httpx.post(f"{BASE}/api/task",
                               json={"query": "2018年7月的订单差评率是多少？"},
                               timeout=10.0)
            l1 = rgen.json()
            tid1 = l1.get("thread_id")
            check("L1_task_started_thread_id_generated",
                  rgen.status_code == 200 and l1.get("status") == "started"
                  and isinstance(tid1, str) and tid1.count("-") == 4,
                  resp=l1, note="uuid4 带连字符生成回显（legacy 语义；后台真实任务并行收口）")

        # ---- W：客户端自带 thread_id，先连 WS 后 POST（五事件可捕获） ----
        with phase("W"):
            tid_ws = f"probe-main-{run_id}"
            ws = ws_connect(f"ws://127.0.0.1:8774/ws/{tid_ws}", close_timeout=2)
            r = httpx.post(f"{BASE}/api/task",
                            json={"query": "2018年7月的订单差评率是多少？",
                                   "thread_id": tid_ws}, timeout=10.0)
            check("L1b_client_thread_id_accepted", r.status_code == 200
                  and r.json().get("thread_id") == tid_ws,
                  resp=r.json(), note="thread_id 提供时原样回显")
            ws.send("你好")
            pong_ok = False
            seen_types: list[str] = []
            envelope_keys_ok = True
            task_id1 = None
            deadline_w = time.time() + 120
            last_rest_poll = 0.0
            while time.time() < deadline_w:
                try:
                    msg = json.loads(ws.recv(timeout=2.0))
                except TimeoutError:
                    now = time.time()
                    if now - last_rest_poll > 5.0:
                        last_rest_poll = now
                        try:
                            st = httpx.get(f"{BASE}/api/unified/thread/{tid_ws}/status",
                                            timeout=5.0).json()
                            if st.get("last_task_id") and all(
                                    t["state"] in ("succeeded", "failed")
                                    for t in st["tasks"]):
                                break
                        except Exception:  # noqa: BLE001
                            pass
                    continue
                t = msg.get("type")
                if t == "pong":
                    if "你好" in str(msg.get("message")):
                        pong_ok = True
                elif t == "monitor_event":
                    if set(msg.keys()) != {"type", "event", "message", "data",
                                            "timestamp"}:
                        envelope_keys_ok = False
                    if msg.get("event") not in seen_types:
                        seen_types.append(msg.get("event"))
                    if msg.get("event") == "task_result":
                        try:
                            inner = json.loads((msg.get("data") or {}).get("result")
                                                or "{}")
                            task_id1 = inner.get("task_id")
                        except ValueError:
                            pass
                        if pong_ok:
                            break
            ws.close()
            check("W_pong_alive_during_task", pong_ok,
                  seen=seen_types, note="任务运行期间任意文本回 pong（legacy 兼容）")
            check("W_monitor_envelope_five_keys", envelope_keys_ok,
                  seen=seen_types, note="五键信封（type/event/message/data/timestamp）")
            check("W_five_event_types_real",
                  {"session_created", "assistant_call", "tool_start",
                   "task_result"} <= set(seen_types),
                  seen=seen_types, note="事件来自真实运行节点（非定时模拟）；error 仅失败时出现")

        # ---- D：同会话重复提交去重（单行+updated_at 不变=零新 SQL；同 task） ----
        with phase("D"):
            st1 = httpx.get(f"{BASE}/api/unified/thread/{tid_ws}/status",
                             timeout=5.0).json()
            task1 = st1["tasks"][0] if st1["tasks"] else {}
            r2 = httpx.post(f"{BASE}/api/task",
                             json={"query": "2018年7月的订单差评率是多少？",
                                    "thread_id": tid_ws}, timeout=10.0)
            deadline_d = time.time() + 60
            st2 = {}
            while time.time() < deadline_d:
                st2 = httpx.get(f"{BASE}/api/unified/thread/{tid_ws}/status",
                                 timeout=5.0).json()
                if st2.get("tasks") and st2["tasks"][-1].get("state") in (
                        "succeeded", "failed", "awaiting_clarification"):
                    break
                time.sleep(0.5)
            task2 = (st2.get("tasks") or [{}])[-1]
            check("D_same_conversation_dedup",
                  task1.get("task_id") == task2.get("task_id")
                  and len(st2.get("tasks") or []) == 1
                  and task1.get("updated_at_utc") == task2.get("updated_at_utc"),
                  t1=task1.get("task_id"), t2=task2.get("task_id"),
                  rows=len(st2.get("tasks") or []),
                  updated_same=task1.get("updated_at_utc") == task2.get("updated_at_utc"),
                  note="同会话同题：同 task 行、行数不增、updated_at 不变（零新 SQL 复用）")

        # ---- I：两客户端逻辑隔离（跨会话同题不同 task） ----
        with phase("I"):
            r3 = httpx.post(f"{BASE}/api/task",
                             json={"query": "2018年7月的订单差评率是多少？"},
                             timeout=10.0)
            tid3 = r3.json()["thread_id"]
            deadline_i = time.time() + 60
            st3 = {}
            while time.time() < deadline_i:
                st3 = httpx.get(f"{BASE}/api/unified/thread/{tid3}/status",
                                 timeout=5.0).json()
                if st3.get("last_task_id"):
                    break
                time.sleep(0.5)
            check("I_two_clients_isolated",
                  bool(st3.get("last_task_id"))
                  and st3["last_task_id"] != task1.get("task_id"),
                  a=task1.get("task_id"), b=st3.get("last_task_id"),
                  note="跨会话同题各自 created（独立命名空间）")

        # ---- U：统一 ask 三能力（knowledge/research/supervisor） ----
        with phase("U"):
            ak = httpx.post(f"{BASE}/api/unified/ask",
                             json={"query": "客单价这个指标是怎么算的？",
                                    "thread_id": tid_ws, "capability": "knowledge"},
                             timeout=300.0).json()
            check("U_knowledge_via_api_guarded",
                  ak.get("capability_effective") in ("knowledge", "business_knowledge_agent")
                  and bool(ak.get("answer")) and guard_ok(ak.get("guard")),
                  guard=(ak.get("guard") or {}).get("status"),
                  unavailable=[u.get("status_code")
                               for u in (ak.get("guard") or {}).get("unavailable") or []],
                  eff=ak.get("capability_effective"),
                  error=ak.get("error"),
                  answer_head=str(ak.get("answer") or "")[:120])
            ar = httpx.post(f"{BASE}/api/unified/ask",
                             json={"query": "请检索公开资料：2018年前后巴西电商物流包裹"
                                            "延迟报告，并给出真实URL与检索时间。",
                                    "thread_id": tid_ws, "capability": "research"},
                             timeout=300.0).json()
            import re as _re
            has_url = bool(_re.search(r"https?://\S+", str(ar.get("answer") or "")))
            check("U_research_via_api_guarded",
                  ar.get("capability_effective") == "web_research_agent"
                  and bool(ar.get("answer")) and has_url and guard_ok(ar.get("guard")),
                  guard=(ar.get("guard") or {}).get("status"),
                  unavailable=[u.get("status_code")
                               for u in (ar.get("guard") or {}).get("unavailable") or []],
                  has_url=has_url, error=ar.get("error"),
                  retried=bool(ar.get("retried_new_turn")),
                  answer_head=str(ar.get("answer") or "")[:120])
            asv = httpx.post(f"{BASE}/api/unified/ask",
                              json={"query": "2018年6月经营概况。", "thread_id": tid_ws,
                                     "mode": "supervisor"}, timeout=300.0).json()
            csum = asv.get("commerce_summary") or {}
            sha_ok = False
            try:
                import hashlib as _h
                rp = Path(str(csum.get("result_ref") or ""))
                if rp.is_file() and csum.get("report_sha256"):
                    sha_ok = (_h.sha256(rp.read_bytes()).hexdigest()
                              == csum.get("report_sha256"))
            except OSError:
                sha_ok = False
            gsv = asv.get("guard") or {}
            sv_guard_ok = guard_ok(gsv) and (
                gsv.get("status") != "published" or gsv.get("numbers_rows") == 3)
            check("U_supervisor_real_route_commerce",
                  asv.get("mode") == "supervisor"
                  and set(asv.get("routed") or []) == {"commerce_analysis_agent"}
                  and csum.get("state") == "succeeded"
                  and bool(csum.get("report_sha256")) and sha_ok
                  and sv_guard_ok,
                  routed=asv.get("routed"), state=csum.get("state"),
                  sha_ok=sha_ok, guard=gsv.get("status"),
                  numbers_rows=gsv.get("numbers_rows"),
                  error=asv.get("error"),
                  unavailable=[u.get("status_code")
                               for u in gsv.get("unavailable") or []],
                  note="真实 build_supervisor_for_turn 路由→真实 Graph；报告 SHA 探针侧独立复算；"
                       "guard published=核心3行 FactRef 已验证 或 verification_failed=叙事扫描"
                       "如实拒未核实数字（核心验证记录仍在 FactRef 面）")

        # ---- P：参数非法 4xx ----
        with phase("P"):
            e1 = httpx.post(f"{BASE}/api/task", json={"query": ""}, timeout=5.0)
            e2 = httpx.post(f"{BASE}/api/unified/ask",
                             json={"query": "x", "capability": "nope"}, timeout=5.0)
            e3 = httpx.post(f"{BASE}/api/unified/ask",
                             json={"query": "x", "timeout_s": 999}, timeout=5.0)
            e4 = httpx.post(f"{BASE}/api/task", json={"query": "x", "thread_id": 123},
                             timeout=5.0)
            check("P_invalid_params_4xx",
                  e1.status_code == 400 and e2.status_code == 400
                  and e3.status_code == 400 and e4.status_code == 400,
                  c1=e1.status_code, c2=e2.status_code, c3=e3.status_code,
                  c4=e4.status_code)

        # ---- R：WS 断连重连 seq 补发（无丢无重） ----
        with phase("R"):
            tid_r = task1.get("task_id") or task_id1
            ev1 = httpx.get(f"{BASE}/api/unified/events/{tid_r}",
                             timeout=5.0).json()
            full_seqs = [e["seq"] for e in ev1.get("events") or []]
            last = ev1.get("last_seq")
            ws2 = ws_connect(f"ws://127.0.0.1:8774/ws/{tid_ws}", close_timeout=2)
            ws2.send(json.dumps({"op": "replay", "task_id": tid_r, "after_seq": 0}))
            replayed = []
            deadline_r = time.time() + 15
            while time.time() < deadline_r:
                try:
                    msg = json.loads(ws2.recv(timeout=2.0))
                except TimeoutError:
                    break
                if msg.get("type") == "replay_done":
                    break
                if msg.get("type") == "monitor_event":
                    replayed.append((msg.get("data") or {}).get("seq"))
            ws2.send(json.dumps({"op": "replay", "task_id": tid_r,
                                  "after_seq": last}))
            resumed = []
            deadline_r2 = time.time() + 10
            while time.time() < deadline_r2:
                try:
                    msg = json.loads(ws2.recv(timeout=2.0))
                except TimeoutError:
                    break
                if msg.get("type") == "replay_done":
                    break
                if msg.get("type") == "monitor_event":
                    resumed.append((msg.get("data") or {}).get("seq"))
            ws2.close()
            check("R_ws_replay_seq_no_loss_no_dup",
                  replayed == full_seqs and resumed == [],
                  full=len(full_seqs), replayed=len(replayed),
                  resumed=len(resumed), last=last,
                  note="真实 EventStore seq 游标补发：断连前全量重放一致；续传零重复")

        # ---- C：取消（queued → cancelled + 许可真实收口释放） ----
        with phase("C"):
            tids_c = []
            for i in range(3):
                rc = httpx.post(f"{BASE}/api/task",
                                 json={"query": f"2018年{i + 4}月的经营概况如何？（取消测试{i}）",
                                        "thread_id": f"cancel-t{i}-{run_id}"}, timeout=10.0)
                tids_c.append(rc.json()["thread_id"])
            deadline_c = time.time() + 30
            third = None
            sc = {}
            while time.time() < deadline_c:
                sc = httpx.get(f"{BASE}/api/unified/thread/{tids_c[2]}/status",
                                timeout=5.0).json()
                lt = sc.get("last_task_id")
                if lt:
                    full = httpx.get(f"{BASE}/api/unified/task/{lt}",
                                      timeout=5.0).json()
                    if full.get("state") in ("queued", "running"):
                        third = lt
                        break
                time.sleep(0.3)
            third = third or sc.get("last_task_id")
            cc = httpx.post(f"{BASE}/api/unified/cancel/{third}",
                             timeout=15.0).json()
            final_state = cc.get("state_after")
            released = bool((cc.get("in_flight") or {}).get("released"))
            deadline_rel = time.time() + 20
            while time.time() < deadline_rel and (
                    final_state not in ("cancelled",) or not released):
                fc = httpx.get(f"{BASE}/api/unified/task/{third}",
                                timeout=5.0).json()
                final_state = fc.get("state") or final_state
                released = released or bool((fc.get("in_flight") or {}).get("released"))
                if final_state == "cancelled" and released:
                    break
                time.sleep(0.5)
            check("C_cancelled_from_queued_permit_released",
                  final_state == "cancelled" and released is True,
                  state_after=cc.get("state_after"), final_state=final_state,
                  permit=released, cancel=cc.get("cancel"),
                  note="queued→cancelled 真实取消；许可按真实收口释放"
                       "（dispatcher released 标志）")

        # ---- T：超时（真实截止；剩余等待收敛+诚实在途） ----
        with phase("T"):
            at = httpx.post(f"{BASE}/api/unified/ask",
                             json={"query": "2018年5月的订单差评率是多少？",
                                    "thread_id": tid_ws, "timeout_s": 3},
                             timeout=120.0).json()
            # cutoff：会话模式在响应顶层；supervisor 模式在 commerce_summary 内——两种面都认
            cut = at.get("cutoff") or (at.get("commerce_summary") or {}).get("cutoff")
            state_any = at.get("state") or (at.get("commerce_summary") or {}).get("state")
            check("T_timeout_honest_deadline",
                  bool(cut) and bool((cut or {}).get("cancel"))
                  and state_any is not None,
                  state=state_any, cutoff=cut, error=at.get("error"),
                  note="真实截止：等待超时→合作取消+在途如实（3s 截止对真实 Graph 为紧张窗口，"
                        "queued/running 两种取消形态与两种真实结局均如实接受）")

        # ---- S：真实子进程重启（queued/running→interrupted+NF2+零自动重放） ----
        with phase("S"):
            r_s = httpx.post(f"{BASE}/api/task",
                              json={"query": "2018年8月的经营概况如何？（重启测试）",
                                     "thread_id": f"restart-{run_id}"}, timeout=10.0)
            tid_s = r_s.json()["thread_id"]
            deadline_s = time.time() + 15
            task_s = None
            while time.time() < deadline_s:
                ss = httpx.get(f"{BASE}/api/unified/thread/{tid_s}/status",
                                timeout=5.0).json()
                if ss.get("last_task_id"):
                    task_s = ss["last_task_id"]
                    break
                time.sleep(0.3)
            pid_before = (httpx.get(f"{BASE}/healthz", timeout=5.0).json() or {}).get("pid")
            proc1 = procs[0]
            proc1.terminate()
            try:
                proc1.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc1.kill()
            proc2 = start_server("b")
            health2 = wait_health(60)
            ready2 = bool(health2)
            st_after = httpx.get(f"{BASE}/api/unified/thread/{tid_s}/status",
                                  timeout=10.0).json()
            t_after = (st_after.get("tasks") or [{}])[-1]
            check("S_restart_interrupted_nf2_no_replay",
                  ready2 and t_after.get("state") == "interrupted"
                  and bool(t_after.get("error_message_masked"))
                  and t_after.get("task_id") == task_s
                  and len(st_after.get("tasks") or []) == 1
                  and isinstance(health2.get("pid"), int)
                  and health2.get("pid") != pid_before,
                  state=t_after.get("state"),
                  err=str(t_after.get("error_message_masked"))[:200],
                  same_task=t_after.get("task_id") == task_s,
                  rows=len(st_after.get("tasks") or []),
                  pid_before=pid_before, pid_after=health2.get("pid"),
                  note="真实进程死亡→重启 interrupted；error_message_masked 透出真实原因（NF2）；"
                        "零自动重放（同 task 行，行数=1，无新任务）；新 pid=真实新进程")
            # 重启验证完成即收口第二实例（不残留）
            proc2.terminate()
            try:
                proc2.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc2.kill()

        # ---- O：旧 8772 不受影响 ----
        with phase("O"):
            after_8772 = port_occupied(8772)
            check("O_legacy_8772_untouched",
                  after_8772 == old_8772_before,
                  before=old_8772_before, after=after_8772,
                  note="全程只读探测旧端口，不重启不触碰")
    finally:
        kill_all()
        released = False
        deadline_f = time.time() + 15
        while time.time() < deadline_f:
            if not port_occupied(8774):
                released = True
                break
            time.sleep(0.5)
        check("F_unified_port_8774_released_no_orphan", released,
              note="临时统一服务全部干净退出，8774 零残留（红线验证）")

    result = {"record_type": "U1-05 real API E2E & lifecycle (real subprocess 127.0.0.1:8774; glm-5.4 user-authorized; legacy compat + three capabilities + guard + lifecycle)",
               "classification": {"real": "全部（真实子进程服务/真实 LLM/Doris/KB/Tavily/真实生命周期）",
                                   "fixture": []},
               "model": model,
               "interpreter": sys.executable,
               "interpreter_note": ".venv-commerce 实测无任何依赖（httpx/fastapi/langchain 等全部 "
                                    "ModuleNotFoundError）；本探针与被测服务实际运行于 .venv "
                                    "（完整依赖清单见 execution_report.md）",
               "server_logs": server_logs,
               "evidence_dir": str(ev),
               "ok": not FAILURES, "failures": FAILURES,
               "checks_total": len(CHECKS), "checks": CHECKS,
               "started_at_utc": started,
               "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())}
    out = Path(__file__).resolve().parent / "evidence" / f"api_e2e_{run_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "checks_total": result["checks_total"],
                       "failures": FAILURES, "evidence": str(out)}, ensure_ascii=False),
          flush=True)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
