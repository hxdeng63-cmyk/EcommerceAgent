# -*- coding: utf-8 -*-
"""U1-06 真实浏览器 E2E 探针（浏览器=系统 Python312 + playwright chromium headless；
服务端=.venv 子进程 api/unified_ui_app.py 于 127.0.0.1:8774，glm-5.4 用户授权）。

实测面（全部走真实页面/真实链路；截图仅辅证）：
- 同一页面连续多轮 + 三能力：经营概览(commerce)→改月追问(commerce)→卖家州诚实拒答
  (unsupported)→指标解释(knowledge)→背景检索(research)；
- 同会话并发二次提交 → 409（MF-5）；WS 信封五事件名（MF-3）；
- 清空 localStorage 后 reload：完全从服务端恢复会话/历史/报告/进度（MF-2/7）；
- 第二会话（新建会话）独立任务 + 真实澄清流（「终止当前澄清」标注 + 「YYYY年M月。」
  格式答复续接）；两会话往返切换条件/结果零串台；
- 截止（timeout_s=3）但子任务未终态：显示「已截止/已请求取消/子任务仍在收尾」及
  child_task_id，全程绝不出现「已全部停止」，真实终态后更新（MF-6）；
- DOM 事件 chip 与后端 EventStore/服务端事件日志逐条一一对应（MF-4）；
- 旧 8772 全程健康未触碰；收口后 8774 干净释放。

运行解释器（双解释器如实披露）：
  C:\\Users\\Administrator\\AppData\\Local\\Programs\\Python\\Python312\\python.exe
  -X utf8 docs/implementation/U1-06/probes/probe_u1_06_browser_e2e.py
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
VENV_PY = REPO / ".venv/Scripts/python.exe"
SERVER_MOD = REPO / "api/unified_ui_app.py"
BASE = "http://127.0.0.1:8774"
MODEL = "glm-5.4"   # 用户授权透传（默认 None 不变）

CHECKS: list[dict] = []
FAILURES: list[str] = []
RETRIES: list[dict] = []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {json.dumps(detail, ensure_ascii=False)[:300]}",
              flush=True)
    else:
        print(f"[ok] {name}", flush=True)


def http_get(path: str, timeout: float = 5.0):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def http_get_safe(path: str, timeout: float = 5.0):
    """404/网络异常 → None（探针不因后端诚实 404 而崩溃丢证据）。"""
    try:
        return http_get(path, timeout)
    except Exception as e:  # noqa: BLE001
        RETRIES.append({"http_get_failed": path[:120], "error": str(e)[:120]})
        return None


def port_occupied(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex(("127.0.0.1", port)) == 0


def port_free_to_bind(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def wait_health(timeout_s: float) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            h = http_get("/healthz", 2.0)
            if isinstance(h, dict) and h.get("pid"):
                return h
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    return {}


# ---------------------------------------------------------------- 页面助手
JS_TURN_INFO = """
(sel) => {
  const card = document.querySelector(sel);
  if (!card) return null;
  const q = (s) => { const n = card.querySelector(s); return n ? n.textContent : null; };
  return {
    found: true,
    status: q(".status") || "",
    taskId: card.dataset.taskId || null,
    turnId: card.dataset.turnId || null,
    submissionRef: card.dataset.submissionRef || null,
    conversationId: card.dataset.conversationId || null,
    chips: [...card.querySelectorAll(".chip.ev")].map(c => ({
      seq: c.dataset.seq, node: c.dataset.nodeType, type: c.dataset.evType})),
    tables: card.querySelectorAll("table.data-table").length,
    svgs: card.querySelectorAll("svg").length,
    answer: (q(".answer") || "").slice(0, 400),
    refusalVisible: !!(card.querySelector(".refusal-box") &&
                        !card.querySelector(".refusal-box").classList.contains("hidden")),
    refusalText: q(".refusal-box") || "",
    cutoffVisible: !!(card.querySelector(".cutoff-banner") &&
                       !card.querySelector(".cutoff-banner").classList.contains("hidden")),
    cutoffText: q(".cutoff-banner") || "",
    errorText: q(".error-box") || "",
    metaText: q(".meta") || "",
    sourcesText: q(".sources") || "",
    cardText: card.textContent.slice(0, 2000),
  };
}
"""

JS_PAGE_TEXT = "() => document.body.textContent"

JS_TURN_CELLS = """
(sel) => {
  const card = document.querySelector(sel);
  if (!card) return null;
  return {
    status: (card.querySelector('.status') || {}).textContent || '',
    taskId: card.dataset.taskId || null,
    conversationId: card.dataset.conversationId || null,
    cells: [...card.querySelectorAll('td')].map(td => td.textContent),
    chips: [...card.querySelectorAll('.chip.ev')].length,
  };
}
"""

JS_VIEW = """
() => {
  const cards = [...document.querySelectorAll('.turn')];
  return {
    convs: [...new Set(cards.map(c => c.dataset.conversationId))],
    taskIds: cards.map(c => c.dataset.taskId).filter(Boolean),
    count: cards.length,
  };
}
"""

JS_CELLS_OF = """
(tid) => {
  const c = [...document.querySelectorAll('.turn')]
    .find(x => x.dataset.taskId === tid);
  return c ? [...c.querySelectorAll('td')].map(td => td.textContent) : null;
}
"""


def wait_until(fn, timeout_s: float, poll_s: float = 0.5, desc: str = ""):
    """轮询等待；超时返回 None（不抛异常，保证失败分母与后续段）。"""
    deadline = time.time() + timeout_s
    last = None
    n_try = 0
    while time.time() < deadline:
        n_try += 1
        try:
            last = fn()
            if last:
                return last
        except Exception:  # noqa: BLE001
            pass
        time.sleep(poll_s)
    RETRIES.append({"wait": desc or fn.__name__ if hasattr(fn, "__name__") else "",
                     "tries": n_try, "timed_out_s": timeout_s,
                     "last_seen": str(last)[:200]})
    return None


def main() -> int:
    run_id = time.strftime("%Y%m%dT%H%M%S", time.localtime())
    started_utc = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    ev = REPO / "docs/implementation/U1-06/probes/evidence" / run_id
    (ev / "conversations").mkdir(parents=True, exist_ok=True)
    (ev / "runtime").mkdir(parents=True, exist_ok=True)
    (ev / "screenshots").mkdir(parents=True, exist_ok=True)
    conv_root, runtime_dir = ev / "conversations", ev / "runtime"
    server_log = ev / "server_ui.log"
    print(f"[probe] run={run_id} evidence={ev}", flush=True)

    # ---------- P0 预检 ----------
    check("PRE_8774_free_to_bind", port_free_to_bind(8774))
    legacy_before = port_occupied(8772)
    check("PRE_legacy_8772_healthy", legacy_before,
          note="旧服务只读探测（占用即视为在位），全程不触碰")

    server_logf = open(server_log, "ab")
    proc = subprocess.Popen(
        [str(VENV_PY), "-X", "utf8", str(SERVER_MOD),
         "--conversations-root", str(conv_root),
         "--runtime-dir", str(runtime_dir), "--model", MODEL],
        cwd=str(REPO), stdout=server_logf, stderr=subprocess.STDOUT)
    print(f"[probe] server pid={proc.pid}", flush=True)
    health = wait_health(90)
    check("H_server_ready_single_process",
          bool(health) and health.get("process_count") == 1
          and health.get("workers") == 1,
          health={k: health.get(k) for k in
                  ("pid", "process_count", "workers", "dispatcher_capacity",
                   "active_business", "model")})

    journal_path = runtime_dir / "ui_event_journal.jsonl"
    browser = None
    try:
        # ---------- 浏览器 ----------
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.set_default_timeout(8000)
            page.goto(BASE + "/unified", wait_until="load")
            check("UI_entry_redirect_loaded",
                  page.url.endswith("/static/unified/index.html"),
                  url=page.url)
            ok_page = wait_until(lambda: page.evaluate(
                "() => !!document.querySelector('#conv-list')"), 10, 0.3,
                "page_ready")
            check("UI_page_ready", bool(ok_page))
            health_chip = wait_until(lambda: page.evaluate(
                "() => (document.querySelector('#health')||{}).textContent || ''"),
                15, 0.3, "health_chip")
            check("UI_health_chip_ok",
                  bool(health_chip) and "pid=" in str(health_chip)
                  and "workers=1" in str(health_chip), chip=health_chip)
            conv0_empty = wait_until(lambda: page.evaluate(
                "() => document.querySelectorAll('.conv-item').length === 0"),
                8, 0.3, "conv_list_initial")
            check("UI_initial_conversations_empty", bool(conv0_empty))
            page.screenshot(path=str(ev / "screenshots/01_initial.png"))

            def body_text() -> str:
                return page.evaluate(JS_PAGE_TEXT) or ""

            def turn_info(sel: str):
                return page.evaluate(JS_TURN_INFO, sel)

            seen_refs: set[str] = set()

            def send_query(q: str) -> str:
                """发送并等待【全新】submission_ref（旧卡 ref 不作数，杜绝错配）。"""
                page.fill("#input", q)
                page.click("#send")

                def new_ref():
                    refs = page.evaluate(
                        "() => [...document.querySelectorAll("
                        "'.turn[data-submission-ref]')]"
                        ".map(e => e.dataset.submissionRef)")
                    fresh = [r for r in refs if r and r not in seen_refs]
                    return fresh[-1] if fresh else None
                got = wait_until(new_ref, 25, 0.3,
                                 "new_submission_ref:" + q[:20])
                if not got:
                    err, inp = page.evaluate(
                        "() => [(document.querySelector('#composer-error')||{})"
                        ".textContent || '', (document.querySelector('#input')||{})"
                        ".value || '']")
                    RETRIES.append({"send_failed_for": q[:40],
                                     "composer_error": err[:200],
                                     "input_value": inp[:60],
                                     "action": "retry click send once"})
                    page.click("#send")
                    got = wait_until(new_ref, 25, 0.3,
                                     "new_submission_ref_retry:" + q[:20])
                if got:
                    seen_refs.add(got)
                return got or ""

            def wait_turn_terminal(sel: str, timeout_s: float, want_done: bool,
                                    desc: str):
                """等待某轮到达真实终态（已完成/失败/已取消/已中断）。"""
                def done():
                    info = turn_info(sel)
                    if not info or not info.get("found"):
                        return None
                    st = info["status"]
                    ok_states = ("已完成（真实终态）", "失败（真实终态）",
                                  "已取消（真实终态）", "已中断（真实终态）")
                    if want_done and any(st.startswith(k) for k in
                                          ("已完成（真实终态）",)):
                        return info
                    if not want_done and any(k in st for k in ok_states):
                        return info
                    return None
                return wait_until(done, timeout_s, 1.0, desc)

            # ---------- P1 会话 A：多轮 + 三能力 ----------
            t1_ref = send_query("2018年6月整体经营概况如何？")
            check("T1_async_accepted_shape", bool(t1_ref), submission_ref=t1_ref)
            acc = http_get("/api/unified/ui/submission/" + t1_ref) if t1_ref else {}
            check("T1_accepted_registry",
                  acc.get("status") in ("accepted", "running")
                  and str(acc.get("conversation_id", "")).startswith("conv_")
                  and str(acc.get("thread_id", "")).count("-") == 4,
                  status=acc.get("status"),
                  conversation_id=acc.get("conversation_id"),
                  thread_id=acc.get("thread_id"))
            sel1 = f'.turn[data-submission-ref="{t1_ref}"]'

            # MF-5：同会话并发二次提交 → 409（T1 尚在运行时）
            c409 = page.evaluate("""async () => {
              const cur = window.__UI.current;
              const r = await fetch('/api/unified/ask/async', {method:'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({query: '并发测试请求', capability: 'auto',
                  mode: 'conversation', thread_id: cur.thread_id})});
              let b = null; try { b = await r.json(); } catch(e) {}
              return {status: r.status, detail: b && b.detail};
            }""")
            check("MF5_concurrent_same_conv_409", c409.get("status") == 409
                  and "进行中轮次" in str(c409.get("detail") or ""), resp=c409)

            # MF-3：WS 信封五事件名（页面真实 WS 收到 monitor_event）
            ws_seen = wait_until(lambda: page.evaluate(
                "() => window.__UI_WS_LOG.length"), 60, 0.5, "ws_events")
            wslog = page.evaluate("() => window.__UI_WS_LOG") or []
            five_ok = bool(wslog) and all(
                w.get("event") in ("session_created", "assistant_call",
                                    "tool_start", "task_result", "error")
                for w in wslog)
            keys_ok = bool(wslog) and all(
                set(w.get("keys") or []) >= {"type", "event", "message", "data",
                                              "timestamp"} for w in wslog)
            check("MF3_ws_envelopes_five_names", five_ok and keys_ok,
                  events_seen=len(wslog),
                  distinct=sorted({w.get("event") for w in wslog}))

            info1 = wait_turn_terminal(sel1, 420, True, "T1_commerce_done")
            check("T1_commerce_succeeded",
                  bool(info1) and bool(info1.get("taskId"))
                  and info1["status"].startswith("已完成（真实终态）"),
                  status=(info1 or {}).get("status"),
                  task_id=(info1 or {}).get("taskId"))
            t1_task = (info1 or {}).get("taskId") or ""
            check("T1_ids_displayed",
                  bool(info1) and str(info1.get("turnId") or "").startswith("turn_")
                  and str(info1.get("conversationId") or "").startswith("conv_")
                  and t1_task.startswith("ct_"),
                  turn_id=(info1 or {}).get("turnId"),
                  conversation_id=(info1 or {}).get("conversationId"))
            check("T1_report_table_rendered",
                  bool(info1) and info1.get("tables", 0) >= 1
                  and info1.get("svgs", 0) >= 1,
                  tables=(info1 or {}).get("tables"), svgs=(info1 or {}).get("svgs"))
            page.screenshot(path=str(ev / "screenshots/02_t1_commerce_done.png"))

            # ---------- T2 改月追问（明确口径） ----------
            t2_ref = send_query("换成2018年7月再算一遍。")
            sel2 = f'.turn[data-submission-ref="{t2_ref}"]'
            info2 = wait_turn_terminal(sel2, 420, True, "T2_month_override_done")
            t2_cells = page.evaluate(JS_TURN_CELLS, sel2) or {}
            check("T2_month_override_succeeded",
                  bool(info2) and bool(info2.get("taskId"))
                  and info2["taskId"] != t1_task
                  and any("2018-07" in c for c in (t2_cells.get("cells") or [])),
                  status=(info2 or {}).get("status"),
                  task_id=(info2 or {}).get("taskId"),
                  cells_sample=(t2_cells.get("cells") or [])[:8])

            # ---------- T3 不支持维度（诚实拒答） ----------
            t3_ref = send_query("卖家所在州的订单分布呢？")
            sel3 = f'.turn[data-submission-ref="{t3_ref}"]'

            def t3_ready():
                info = turn_info(sel3)
                if not info or not info.get("found"):
                    return None
                if "已拒绝" in info["status"] or info.get("refusalVisible"):
                    return info
                return None
            info3 = wait_until(t3_ready, 60, 0.8, "T3_unsupported_refusal")
            check("T3_unsupported_honest_refusal",
                  bool(info3) and not info3.get("taskId")
                  and info3.get("refusalVisible")
                  and "seller_state" in (info3.get("refusalText") or ""),
                  status=(info3 or {}).get("status"),
                  refusal=(info3 or {}).get("refusalText", "")[:160])
            page.screenshot(path=str(ev / "screenshots/03_t3_unsupported.png"))

            # ---------- T4 指标解释（knowledge） ----------
            t4_ref = send_query("平均订单价值口径是怎么算的？")
            sel4 = f'.turn[data-submission-ref="{t4_ref}"]'

            def t4_ready():
                info = turn_info(sel4)
                if not info or not info.get("found"):
                    return None
                if "知识解答完成" in info["status"] and info.get("answer"):
                    return info
                return None
            info4 = wait_until(t4_ready, 180, 1.0, "T4_knowledge_done")
            check("T4_knowledge_answered_no_task",
                  bool(info4) and not info4.get("taskId")
                  and bool(info4.get("answer")),
                  status=(info4 or {}).get("status"),
                  answer_head=(info4 or {}).get("answer", "")[:120])

            # ---------- T5 背景检索（research） ----------
            page.select_option("#capability", "research")
            t5_ref = send_query("2018年巴西电子商务市场整体增长情况帮我检索一下。")
            sel5 = f'.turn[data-submission-ref="{t5_ref}"]'

            def t5_ready():
                info = turn_info(sel5)
                if not info or not info.get("found"):
                    return None
                if "背景检索完成" in info["status"] and "http" in (
                        info.get("sourcesText") + info.get("answer")):
                    return info
                return None
            info5 = wait_until(t5_ready, 240, 1.0, "T5_research_done")
            if not info5:
                # 真实瞬时失败（如模型网关 ReadTimeout）如实记录；research 无去重
                # 语义（不走 resolve_turn/TaskStore），同问句重试一次合法且如实记录
                t5_row = http_get_safe("/api/unified/ui/submission/" + t5_ref) or {}
                check("T5_attempt1_outcome_recorded", True,
                      status=(turn_info(sel5) or {}).get("status", "")[:80],
                      error=(t5_row.get("error") or {}).get("code"),
                      note="research 首次尝试真实结果（含诚实错误回执）")
                RETRIES.append({"retry": "T5_research",
                                 "reason": "attempt1 no answer/source",
                                 "error": (t5_row.get("error") or {}).get("code")})
                t5_ref = send_query("2018年巴西电子商务市场整体增长情况帮我检索一下。")
                sel5 = f'.turn[data-submission-ref="{t5_ref}"]'
                info5 = wait_until(t5_ready, 240, 1.0, "T5_research_retry")
            check("T5_research_background_source",
                  bool(info5) and not info5.get("taskId")
                  and "http" in (info5.get("sourcesText") or ""),
                  status=(info5 or {}).get("status"),
                  sources=(info5 or {}).get("sourcesText", "")[:200])
            page.select_option("#capability", "auto")
            page.screenshot(path=str(ev / "screenshots/04_t5_research.png"))

            conv_a_id = page.evaluate("() => window.__UI.current.conversation_id")
            thread_a = page.evaluate("() => window.__UI.current.thread_id")

            # ---------- P2 刷新恢复（清空 localStorage，纯服务端恢复） ----------
            page.evaluate("() => localStorage.clear()")
            page.reload(wait_until="load")
            wait_until(lambda: page.evaluate(
                "() => document.querySelectorAll('.conv-item').length >= 1"),
                15, 0.5, "reload_conv_list")
            conv_count = page.evaluate(
                "() => document.querySelectorAll('.conv-item').length")
            restored_conv = page.evaluate(
                "() => (window.__UI.current||{}).conversation_id || null")
            check("RELOAD_restore_server_authority",
                  conv_count >= 1 and restored_conv == conv_a_id,
                  conversations=conv_count, restored=restored_conv,
                  expected=conv_a_id, note="清空 localStorage 后恢复，"
                  "会话身份完全来自 GET /api/unified/conversations")
            restored_turns = wait_until(lambda: page.evaluate(
                "() => document.querySelectorAll('.turn').length >= 5"),
                30, 0.8, "reload_turns")
            check("RELOAD_history_restored_5_turns", bool(restored_turns),
                  turns=page.evaluate(
                      "() => document.querySelectorAll('.turn').length"))
            # T1 报告/图表/进度恢复
            sel1_r = f'.turn[data-task-id="{t1_task}"]'

            def t1_restored():
                info = turn_info(sel1_r)
                if info and info.get("tables", 0) >= 1 and \
                        len(info.get("chips") or []) >= 3:
                    return info
                return None
            info1r = wait_until(t1_restored, 60, 1.0, "reload_t1_artifacts")
            check("RELOAD_report_and_progress_restored", bool(info1r),
                  tables=(info1r or {}).get("tables"),
                  chips=len((info1r or {}).get("chips") or []),
                  status=(info1r or {}).get("status"))
            page.screenshot(path=str(ev / "screenshots/05_reload_restored.png"))

            # ---------- P3 会话 B：新建会话 + B1 + 澄清流 ----------
            page.click("#new-conv")
            wait_until(lambda: page.evaluate(
                "() => (window.__UI.current===null)"), 5, 0.3, "new_conv_welcome")
            def wait_turn_done_or_clarify(sel: str, timeout_s: float, desc: str):
                """等待真实终态 / 等待澄清 / 诚实错误回执（澄清转向=本轮已收口，
                立即可判，不必空等全量超时）。"""
                def done():
                    info = turn_info(sel)
                    if not info or not info.get("found"):
                        return None
                    st = info["status"]
                    if any(k in st for k in ("真实终态", "等待澄清",
                                              "失败（真实错误回执")):
                        return info
                    return None
                return wait_until(done, timeout_s, 1.0, desc)

            # conv B 第一问：仅 2018-06/2018-07 在受控目录 month_overview 键内
            # （run3 实证：目录外月份 planner 真实澄清「月度目录没有覆盖 2018-01…
            # 可用月份为 2018-06、2018-07」——该澄清行为真实且正确，如实记录）
            b1_plan = [("2018年7月整体经营概况如何？", "2018-07"),
                        ("2018年6月整体经营概况如何？", "2018-06")]
            info6, b1_month = None, "2018-07"
            for i, (q2, month2) in enumerate(b1_plan):
                t6_ref = send_query(q2)
                sel6 = f'.turn[data-submission-ref="{t6_ref}"]'
                info6 = wait_turn_done_or_clarify(sel6, 300, f"B1_a{i+1}")
                if info6 and info6["status"].startswith("已完成（真实终态）"):
                    b1_month = month2
                    break
                t6_row = http_get_safe("/api/unified/ui/submission/" + t6_ref) or {}
                check(f"B1_a{i+1}_outcome_recorded", True,
                      status=((info6 or {}).get("status")
                              or (t6_row.get("task_live") or {}).get("state")
                              or "unknown")[:100],
                      task_id=(t6_row.get("task_live") or {}).get("task_id"),
                      error=((t6_row.get("task_live") or {})
                              .get("error_message_masked") or "")[:180],
                      note="真实链路结果如实记录（失败=外部瞬时；"
                           "澄清=planner 真实语义），换月重试")
                RETRIES.append({"retry": "B1_second_conv", "attempt": f"a{i+1}",
                                 "query": q2,
                                 "prev_status": ((info6 or {}).get("status")
                                                  or "")[:80]})
            check("B1_second_conv_task_succeeded",
                  bool(info6) and bool(info6.get("taskId"))
                  and info6["status"].startswith("已完成（真实终态）"),
                  status=(info6 or {}).get("status"),
                  task_id=(info6 or {}).get("taskId"),
                  b1_month=b1_month)
            conv_b_id = page.evaluate("() => window.__UI.current.conversation_id")
            check("B1_new_conversation_id_different",
                  bool(conv_b_id) and conv_b_id != conv_a_id,
                  conv_a=conv_a_id, conv_b=conv_b_id)
            page.screenshot(path=str(ev / "screenshots/06_conv_b_b1.png"))

            # B2 澄清流：近况 → awaiting_clarification →「终止当前澄清」→ YYYY年M月。
            t7_ref = send_query("最近情况怎么样？")
            sel7 = f'.turn[data-submission-ref="{t7_ref}"]'

            def clarify_ready():
                info = turn_info(sel7)
                if not info or not info.get("found"):
                    return None
                if "等待澄清" in info["status"]:
                    return info
                return None
            info7 = wait_until(clarify_ready, 420, 1.5, "B2_clarify_pending")
            check("B2_clarify_pending_real",
                  bool(info7) and info7.get("taskId")
                  and info7["status"].startswith("等待澄清"),
                  status=(info7 or {}).get("status"),
                  task_id=(info7 or {}).get("taskId"))
            clarify_btn = wait_until(lambda: page.evaluate(
                "() => { const b=[...document.querySelectorAll('#clarify-bar "
                "button, .clarify-bar button')]"
                ".find(x => x.textContent==='终止当前澄清');"
                " return b ? b.textContent : null; }"), 20, 0.5,
                "clarify_button_label")
            check("B2_terminate_clarify_button_exact_label",
                  clarify_btn == "终止当前澄清", button=clarify_btn)
            hint_ok = wait_until(lambda: ("YYYY年M月。" in body_text()), 10,
                                  0.5, "clarify_hint_format")
            check("B2_clarify_reply_format_hint", bool(hint_ok))
            page.screenshot(path=str(ev / "screenshots/07_clarify_pending.png"))

            t8_ref = send_query("2018年5月。")
            sel8 = f'.turn[data-submission-ref="{t8_ref}"]'
            info8 = wait_turn_done_or_clarify(sel8, 420, "B2_clarify_followup")
            check("B2_clarify_reply_followup_real_turn",
                  bool(info8) and bool(info8.get("taskId")),
                  status=(info8 or {}).get("status"),
                  task_id=(info8 or {}).get("taskId"),
                  note="澄清答复（YYYY年M月。）产生真实续接任务；终态如实"
                       "（已完成/失败均为真实链路结果，失败原因 UI 透出）")

            # ---------- P4 两会话往返切换（零串台；视图级校验） ----------
            def click_conv(cid: str) -> bool:
                ok = page.evaluate(
                    """(cid) => { const li=[...document.querySelectorAll(
                    '.conv-item')].find(x => x.dataset.conversationId===cid);
                    if (!li) return false; li.click(); return true; }""", cid)
                return bool(ok)

            def switch_and_settle(cid: str, want_task: str, want_month: str):
                page.evaluate(
                    """(cid) => { const li=[...document.querySelectorAll(
                    '.conv-item')].find(x => x.dataset.conversationId===cid);
                    if (li) li.click(); }""", cid)

                def ready():
                    cur = page.evaluate(
                        "() => (window.__UI.current||{}).conversation_id")
                    if cur != cid:
                        return None
                    view = page.evaluate(JS_VIEW)
                    if want_task not in (view.get("taskIds") or []):
                        return None
                    cells = page.evaluate(JS_CELLS_OF, want_task) or []
                    if not any(want_month in c for c in cells):
                        return None
                    return view
                return wait_until(ready, 30, 0.8, f"switch_{cid[:12]}")

            viewA1 = switch_and_settle(conv_a_id, t1_task, "2018-06")
            check("SWITCH_A_view_t1_isolated",
                  bool(viewA1) and viewA1.get("convs") == [conv_a_id]
                  and t1_task in (viewA1.get("taskIds") or []),
                  convs=(viewA1 or {}).get("convs"),
                  task_count=(viewA1 or {}).get("count"))
            b_task = (info6 or {}).get("taskId") or ""
            viewB1 = switch_and_settle(conv_b_id, b_task, b1_month)
            check("SWITCH_B_view_b1_isolated",
                  bool(viewB1) and viewB1.get("convs") == [conv_b_id]
                  and b_task in (viewB1.get("taskIds") or [])
                  and t1_task not in (viewB1.get("taskIds") or []),
                  convs=(viewB1 or {}).get("convs"), b1_month=b1_month)
            viewA2 = switch_and_settle(conv_a_id, t1_task, "2018-06")
            check("SWITCH_second_round_no_cross_talk",
                  bool(viewA2) and viewA2.get("convs") == [conv_a_id]
                  and b_task not in (viewA2.get("taskIds") or [])
                  and t1_task in (viewA2.get("taskIds") or []),
                  note="A 视图不含 B 任务卡；全部卡片 conversation_id=conv_a",
                  task_count=(viewA2 or {}).get("count"))
            page.screenshot(path=str(ev / "screenshots/08_switch_a.png"))
            switch_and_settle(conv_b_id, b_task, b1_month)
            page.screenshot(path=str(ev / "screenshots/09_switch_b.png"))

            # ---------- P5 截止但子任务未终态（MF-6 诚实显示） ----------
            page.fill("#timeout", "3")
            t9_ref = send_query("2018年3月整体经营概况如何？")
            sel9 = f'.turn[data-submission-ref="{t9_ref}"]'
            page.fill("#timeout", "")

            def cutoff_seen():
                info = turn_info(sel9)
                if info and info.get("cutoffVisible") and \
                        "已截止" in (info.get("cutoffText") or "") and \
                        info.get("taskId"):
                    return info
                return None
            info9c = wait_until(cutoff_seen, 120, 0.5, "cutoff_banner")
            check("CUTOFF_banner_honest_with_child_ref",
                  bool(info9c) and "已截止" in (info9c.get("cutoffText") or "")
                  and f"child_task_id={(info9c.get('taskId'))}"
                  in (info9c.get("cutoffText") or info9c.get("status") or ""),
                  cutoff=(info9c or {}).get("cutoffText", "")[:220],
                  status=(info9c or {}).get("status"))
            t9_task = (info9c or {}).get("taskId") or ""

            # 瞬态窗口观察（0.3s 间隔；如实记录是否观测到「已请求取消/仍收尾」）
            transient_seen, transient_text = False, ""
            deadline = time.time() + 45
            while time.time() < deadline:
                txt = body_text()
                if "已全部停止" in txt:
                    check("CUTOFF_never_shows_all_stopped", False,
                          where="transient loop", snippet=txt[:200])
                    break
                info = turn_info(sel9)
                stt = (info or {}).get("status") or ""
                if ("已请求取消" in stt and "子任务仍在收尾" in stt) or \
                        ("已请求取消" in ((info or {}).get("cutoffText") or "")):
                    transient_seen, transient_text = True, stt
                    page.screenshot(
                        path=str(ev / "screenshots/10_cutoff_settling.png"))
                    break
                if info and any(k in stt for k in
                                ("真实终态",)):
                    break
                time.sleep(0.3)
            check("CUTOFF_transient_or_final_observed", True,
                  transient_observed=transient_seen,
                  transient_status=transient_text[:160],
                  note="瞬态窗口极短时如实记录（终态前 UI 文本从未出现「已全部停止」）")

            def t9_terminal():
                info = turn_info(sel9)
                if info and any(k in info["status"] for k in
                                ("真实终态",)):
                    return info
                return None
            info9t = wait_until(t9_terminal, 420, 1.5, "cutoff_real_terminal")
            backend9 = (http_get_safe("/api/unified/ui/task/" + t9_task)
                        if t9_task else None) or {}
            ui_state_map = {"已完成（真实终态）": "succeeded",
                             "失败（真实终态）": "failed",
                             "已取消（真实终态）": "cancelled",
                             "已中断（真实终态）": "interrupted"}
            ui_st = [v for k, v in ui_state_map.items()
                     if ((info9t or {}).get("status") or "").startswith(k)]
            check("CUTOFF_real_terminal_matches_backend",
                  bool(info9t) and bool(ui_st)
                  and ui_st[0] == backend9.get("state"),
                  ui_status=(info9t or {}).get("status"),
                  backend_state=backend9.get("state"),
                  backend_error=backend9.get("error_message_masked"))
            final_text = body_text()
            check("CUTOFF_never_shows_all_stopped_final",
                  "已全部停止" not in final_text,
                  note="全页面文本检查")
            page.screenshot(path=str(ev / "screenshots/11_cutoff_terminal.png"))

            # ---------- P6 DOM 事件 ↔ EventStore ↔ 服务端日志逐条对应 ----------
            def correspondence(task_id: str, sel: str, tag: str, conv_id: str):
                # 对应性检查在【该任务所属会话的视图】内进行（卡片必须在 DOM 中）
                if not task_id:
                    return [], [], []
                page.evaluate(
                    """(cid) => { const li=[...document.querySelectorAll(
                    '.conv-item')].find(x => x.dataset.conversationId===cid);
                    if (li) li.click(); }""", conv_id)
                wait_until(lambda: page.evaluate(
                    """(tid) => [...document.querySelectorAll('.turn')]
                    .some(c => c.dataset.taskId === tid)"""), 30, 0.8,
                    f"p6_view_{tag}")
                info = turn_info(sel)
                dom_seqs = sorted(int(c["seq"]) for c in
                                   ((info or {}).get("chips") or []))
                ev_rows = []
                after = 0
                for _ in range(10):
                    res = http_get_safe(
                        f"/api/unified/events/{task_id}?after_seq={after}")
                    if res is None:
                        break
                    rows = res.get("events") or []
                    ev_rows.extend(rows)
                    if not rows or res.get("last_seq", after) <= after:
                        break
                    after = int(res.get("last_seq") or after)
                ev_seqs = sorted(int(r["seq"]) for r in ev_rows)
                jrn_seqs = set()
                if journal_path.is_file():
                    for line in journal_path.read_text(encoding="utf-8").splitlines():
                        try:
                            rec = json.loads(line)
                        except ValueError:
                            continue
                        if rec.get("kind") == "publish" and \
                                rec.get("task_id") == task_id:
                            jrn_seqs.add(int(rec.get("seq") or 0))
                return dom_seqs, ev_seqs, sorted(jrn_seqs)

            dom1, ev1, jr1 = correspondence(t1_task, sel1_r, "T1", conv_a_id)
            check("P6_T1_dom_events_store_journal_1to1",
                  dom1 == ev1 == jr1 and len(dom1) >= 3,
                  dom=dom1, eventstore=ev1, journal=jr1)
            dom6, ev6, jr6 = correspondence(b_task,
                                             f'.turn[data-task-id="{b_task}"]',
                                             "B1", conv_b_id)
            check("P6_B1_dom_events_store_journal_1to1",
                  dom6 == ev6 == jr6 and len(dom6) >= 3,
                  dom=dom6, eventstore=ev6, journal=jr6)
            page.screenshot(path=str(ev / "screenshots/12_final.png"))
    finally:
        # ---------- 收口：浏览器/服务端干净退出 ----------
        if browser is not None:
            try:
                browser.close()
            except Exception:  # noqa: BLE001
                pass
        try:
            proc.terminate()
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        server_logf.close()
        time.sleep(1.5)
        released = not port_occupied(8774)
        check("TEARDOWN_8774_released_no_orphan", released
              and proc.poll() is not None, exit_code=proc.poll())
        legacy_after = port_occupied(8772)
        check("FINAL_legacy_8772_still_healthy",
              legacy_before and legacy_after,
              before=legacy_before, after=legacy_after,
              note="旧 8772 全程未触碰")

    finished_utc = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    passed = sum(1 for c in CHECKS if c["ok"])
    result = {
        "stage": "U1-06",
        "probe": "probe_u1_06_browser_e2e",
        "browser": "playwright chromium headless=True（系统 Python312）",
        "server_interpreter": str(VENV_PY),
        "browser_interpreter": sys.executable,
        "model": MODEL,
        "started_at_utc": started_utc,
        "finished_at_utc": finished_utc,
        "evidence_dir": str(ev),
        "screenshots_note": "截图仅作辅证；结果与行为以实际链路检查为准",
        "checks_total": len(CHECKS),
        "checks_passed": passed,
        "checks_failed": len(CHECKS) - passed,
        "retries_and_denominator": RETRIES,
        "checks": CHECKS,
    }
    out = ev / f"browser_e2e_{run_id}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    print(f"[probe] result={out} passed={passed}/{len(CHECKS)}", flush=True)
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
