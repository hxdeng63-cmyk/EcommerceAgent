"""U1-06 统一聊天界面 API 扩展（所有权：api/unified_ui_router.py，新文件）。

Must-Fix 落地面（本文件全部为新增；零改动冻结件）：
- MF-1 诚实异步：POST /api/unified/ask/async 预生成 thread_id（uuid4，如未传）与
  submission_ref，立即返回 {conversation_id, thread_id, submission_ref,
  status:"accepted"}；后台线程真实运行 rt.ask(...) 后把真实 turn_id/task_id
  （仅 commerce 有 task_id；knowledge/research/unsupported 无）与结果/状态写入
  服务端内存+持久化（ui_submissions.sqlite + 事件日志）并推 WS/REST。
- MF-2 显式 thread_id：thread_id 在受理时即经 rt.resolve_conversation 登记别名
  （持久 sqlite），前端显式持有传入；服务端历史以 GET /api/unified/conversations
  为恢复权威，浏览器本地残值不作持久化证据。
- MF-3 hub 单例：直接 from api.unified_router import hub（绝不另建 EventHub）；
  推送事件名严格限于 session_created/assistant_call/tool_start/task_result/error
  五名，扩展进度字段全部放 data 内。
- MF-4 真实进度源：进度只取自 EventStore 节点完成投影（commerce_worker.PROJECT_MAP
  事件：plan_ok/plan_clarify/sql_ok/retrieve_ok/analysis_ok/validate_ok|fail/
  report_ok/task_cancelled + lifecycle）与 commerce_tasks 行 progress_node/
  progress_last_seq；绝不虚构 *_start；前端按 GET /api/unified/events/{task_id}
  ?after_seq= 以 last_seq 循环续传；task_id 产生前诚实「受理中」。
- MF-5 会话串行化：每 conversation_id 一把互斥锁，进行中再提交返回 409（明确提示
  「当前会话有进行中轮次」）；不同会话天然并行；杜绝 turn_index 撞车与 sqlite busy。
- MF-6 任务详情只读面：GET /api/unified/ui/task/{task_id} 透出 commerce_tasks 行
  cancel_requested/progress_node/progress_last_seq/state/error_message_masked 与
  in_flight（released/worker_future_done 等 dispatcher 观测白名单投影）；截止或
  已请求取消而子任务未终态时由 UI 明示「已截止/已请求取消/子任务仍在收尾」及
  child_task_id 引用，持续轮询到真实终态，绝不显示「已全部停止」。
- MF-7 服务端历史与 ID 校验：GET /api/unified/conversations 列服务端持久化会话；
  GET /api/unified/conversations/{cid}/history 直读 unified_turns（只读）并合并
  本文件登记的 turn_id/answer_summary；conversation_id（^conv_[0-9a-f]{32}$）与
  task_id（^ct_[0-9a-f]{16}$）严格正则校验。
- MF-8 Artifacts 严收白名单：GET /api/unified/conversations/{cid}/tasks/{tid}/
  artifacts/{filename} 先过会话归属与路径防穿越，白名单仅 report.json/charts.json/
  report.md/plan.json/decision.json；trace.json/events.json/checkpoint.sqlite/
  graph_structure.json 一律拒绝。
- MF-9 参数校验：ask/async 校验 capability∈{auto,commerce,knowledge,research}、
  mode∈{conversation,supervisor}、timeout_s 为 1..180 整数（app 侧见
  api/unified_ui_app.py）。
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import time
import uuid

import anyio
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

# MF-3：复用 U1-05 已批 EventHub 单例与运行时取用助手（绝不另建 EventHub()）
from api.unified_events import event_envelope_from_store_row
from api.unified_router import _runtime, hub

ui_router = APIRouter()

CONV_RE = re.compile(r"^conv_[0-9a-f]{32}$")
TASK_RE = re.compile(r"^ct_[0-9a-f]{16}$")
SUB_RE = re.compile(r"^sub_[0-9a-f]{24}$")
THREAD_RE = re.compile(r"^[0-9a-f-]{8,64}$")
TURN_ID_RE = re.compile(r"^turn_[0-9a-f]{32}$")

CAPABILITIES = ("auto", "commerce", "knowledge", "research")
MODES = ("conversation", "supervisor")
TERMINAL_STATES = ("succeeded", "failed", "cancelled", "interrupted")
SETTLED_STATES = TERMINAL_STATES + ("awaiting_clarification",)
ACTIVE_STATES = ("queued", "running")

# MF-8：UI 工件白名单（严收；冻结 TaskStore.ARTIFACT_WHITELIST 更宽，UI 面更窄）
UI_ARTIFACT_WHITELIST = {
    "report.json": "application/json",
    "charts.json": "application/json",
    "report.md": "text/markdown; charset=utf-8",
    "plan.json": "application/json",
    "decision.json": "application/json",
}
_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

BUSY_TIMEOUT_MS = 5000
_TURN_TABLE = "unified_turns"
_EVENTS_TABLE = "commerce_events"
_TASKS_TABLE = "commerce_tasks"


def _now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def _conn(db_path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=BUSY_TIMEOUT_MS / 1000, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    return conn


# ---------------------------------------------------------------------------
# 提交登记（服务端内存 + 持久化；MF-1）
# ---------------------------------------------------------------------------
class SubmissionStore:
    """ui_submissions 持久库（runtime_dir 下；每操作独立连接；重启可续）。"""

    def __init__(self, db_path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = _conn(self.db_path)
        try:
            conn.execute("""CREATE TABLE IF NOT EXISTS ui_submissions (
                submission_ref TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                thread_id TEXT NOT NULL,
                mode TEXT NOT NULL,
                capability TEXT NOT NULL,
                timeout_s INTEGER,
                query TEXT NOT NULL,
                status TEXT NOT NULL,
                turn_id TEXT,
                turn_index INTEGER,
                task_id TEXT,
                turn_state TEXT,
                capability_effective TEXT,
                guard_status TEXT,
                answer_summary TEXT,
                error_json TEXT,
                cutoff_json TEXT,
                routed_json TEXT,
                background_json TEXT,
                core_numbers_json TEXT,
                progress_node TEXT,
                progress_last_seq INTEGER,
                retried_new_turn INTEGER,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL)""")
        finally:
            conn.close()

    def create(self, rec: dict) -> None:
        cols = (
            "submission_ref",
            "conversation_id",
            "thread_id",
            "mode",
            "capability",
            "timeout_s",
            "query",
            "status",
            "created_at_utc",
            "updated_at_utc",
        )
        conn = _conn(self.db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                f"INSERT INTO ui_submissions({', '.join(cols)}) VALUES({', '.join('?' for _ in cols)})",
                tuple(rec[c] for c in cols),
            )
            conn.execute("COMMIT")
        finally:
            conn.close()

    def update(self, ref: str, **fields) -> None:
        if not fields:
            return
        fields["updated_at_utc"] = _now_utc()
        sets = ", ".join(f"{k}=?" for k in fields)
        conn = _conn(self.db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(f"UPDATE ui_submissions SET {sets} WHERE submission_ref=?", tuple(fields.values()) + (ref,))
            conn.execute("COMMIT")
        finally:
            conn.close()

    def get(self, ref: str) -> dict | None:
        conn = _conn(self.db_path)
        try:
            row = conn.execute("SELECT * FROM ui_submissions WHERE submission_ref=?", (ref,)).fetchone()
            return dict(row) if row is not None else None
        finally:
            conn.close()

    def list_for_conversation(self, cid: str) -> list[dict]:
        conn = _conn(self.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM ui_submissions WHERE conversation_id=? ORDER BY created_at_utc, submission_ref", (cid,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def turn_map(self, cid: str) -> dict[int, dict]:
        """turn_index → 登记记录（历史合并 turn_id/answer_summary 用）。"""
        out: dict[int, dict] = {}
        for rec in self.list_for_conversation(cid):
            ti = rec.get("turn_index")
            if isinstance(ti, int) and ti not in out:
                out[ti] = rec
        return out


class UIState:
    """进程内 UI 状态：提交登记 + 会话互斥锁 + 事件推送日志 + tail 游标。"""

    # MF-6/观测白名单投影键（绝不把内部 space/SDK 对象泄进 API 响应）
    _IN_FLIGHT_KEYS = (
        "released",
        "worker_future_done",
        "runner_exited",
        "dispatched",
        "release_reason",
        "state_at_release",
    )

    def __init__(self, rt):
        self.rt = rt
        self.store = SubmissionStore(rt.runtime_dir / "unified_ui_submissions.sqlite")
        self.journal_path = rt.runtime_dir / "ui_event_journal.jsonl"
        self._journal_lock = threading.Lock()
        self._busy: set[str] = set()
        self._busy_lock = threading.Lock()
        self._tail: dict[str, int] = {}
        self._tail_lock = threading.Lock()

    # ---- MF-5：每会话互斥（进行中拒绝二次并发提交） ----
    def try_acquire(self, conversation_id: str) -> bool:
        with self._busy_lock:
            if conversation_id in self._busy:
                return False
            self._busy.add(conversation_id)
            return True

    def release(self, conversation_id: str) -> None:
        with self._busy_lock:
            self._busy.discard(conversation_id)

    # ---- 服务端事件日志（WS 推送与登记变更逐条落盘；供逐条核对） ----
    def journal(self, kind: str, payload: dict) -> None:
        rec = {"ts_utc": _now_utc(), "kind": kind, **payload}
        line = json.dumps(rec, ensure_ascii=False)
        with self._journal_lock:
            with open(self.journal_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")

    # ---- tail 游标：同任务多线程尾随时逐条认领（无重无漏） ----
    def claim_seqs(self, task_id: str, rows: list[dict]) -> list[dict]:
        with self._tail_lock:
            last = self._tail.get(task_id, 0)
            new = [r for r in rows if int(r.get("seq") or 0) > last]
            if new:
                self._tail[task_id] = int(new[-1]["seq"])
            return new

    @staticmethod
    def in_flight_view(obs: dict | None) -> dict | None:
        if not obs:
            return None
        return {k: obs[k] for k in UIState._IN_FLIGHT_KEYS if k in obs}


_STATE: UIState | None = None
_STATE_LOCK = threading.Lock()


def _ui_state(rt) -> UIState:
    global _STATE
    if _STATE is None:
        with _STATE_LOCK:
            if _STATE is None:
                _STATE = UIState(rt)
    return _STATE


# ---------------------------------------------------------------------------
# 只读磁盘助手（绝不构造非归属会话的 Session，避免触发 recover 语义）
# ---------------------------------------------------------------------------
def _disk_conversations(rt) -> list[str]:
    root = rt.root
    out: list[str] = []
    if not root.is_dir():
        return out
    for d in sorted(root.iterdir()):
        if d.is_dir() and CONV_RE.match(d.name) and (d / "_system").is_dir():
            out.append(d.name)
    return out


def _alias_map(rt) -> dict[str, str]:
    """conversation_id → thread_id（持久别名库只读）。"""
    out: dict[str, str] = {}
    if not rt._alias_db.is_file():
        return out
    conn = _conn(rt._alias_db)
    try:
        for r in conn.execute("SELECT thread_id, conversation_id FROM thread_alias"):
            out[r["conversation_id"]] = r["thread_id"]
    except sqlite3.OperationalError:
        pass
    finally:
        conn.close()
    return out


def _tasks_db(rt, cid: str):
    return rt.root / cid / "_system" / "commerce_tasks.sqlite"


def _turns_db(rt, cid: str):
    return rt.root / cid / "_system" / "unified_turns.sqlite"


def _task_row_raw(rt, cid: str, task_id: str) -> dict | None:
    db = _tasks_db(rt, cid)
    if not db.is_file():
        return None
    conn = _conn(db)
    try:
        row = conn.execute(f"SELECT * FROM {_TASKS_TABLE} WHERE task_id=?", (task_id,)).fetchone()
        return dict(row) if row is not None else None
    except sqlite3.OperationalError:
        return None
    finally:
        conn.close()


def _newest_task_after(rt, cid: str, since_iso: str) -> dict | None:
    """提交窗口内（created_at_utc>=since）最新任务行（会话已串行化，归属确定）。"""
    db = _tasks_db(rt, cid)
    if not db.is_file():
        return None
    conn = _conn(db)
    try:
        row = conn.execute(
            f"SELECT task_id, state, created_at_utc FROM {_TASKS_TABLE}"
            " WHERE created_at_utc>=? ORDER BY created_at_utc DESC, rowid DESC"
            " LIMIT 1",
            (since_iso,),
        ).fetchone()
        return dict(row) if row is not None else None
    except sqlite3.OperationalError:
        return None
    finally:
        conn.close()


def _events_rows_raw(rt, cid: str, task_id: str, after_seq: int, limit: int = 200) -> list[dict]:
    db = rt.root / cid / "_system" / "commerce_events.sqlite"
    if not db.is_file():
        return []
    conn = _conn(db)
    try:
        rows = conn.execute(
            f"SELECT seq, payload_json FROM {_EVENTS_TABLE} WHERE task_id=? AND seq>? ORDER BY seq LIMIT ?",
            (task_id, int(after_seq), int(limit)),
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
    out = []
    for seq, pj in rows:
        ev = json.loads(pj)
        ev["seq"] = int(seq)
        out.append(ev)
    return out


def _owned_task_conversation(rt, task_id: str) -> tuple[str | None, dict | None]:
    """跨会话定位任务归属（raw 扫描；归属以 links 库为准）。"""
    for cid in _disk_conversations(rt):
        row = _task_row_raw(rt, cid, task_id)
        if row is None:
            continue
        links = rt.root / cid / "_system" / "unified_links.sqlite"
        if links.is_file():
            conn = _conn(links)
            try:
                call = conn.execute(
                    "SELECT turn_id, capability, parent_task_id, capability_call_id"
                    " FROM unified_capability_calls WHERE child_task_id=?"
                    " AND conversation_id=? ORDER BY created_at_utc LIMIT 1",
                    (task_id, cid),
                ).fetchone()
            except sqlite3.OperationalError:
                call = None
            finally:
                conn.close()
            if call is not None:
                return cid, {"call": dict(call), "row": row}
        return cid, {"call": None, "row": row}
    return None, None


def _error_masked_raw(rt, cid: str, row: dict) -> str | None:
    """脱敏真实原因（与 runtime._error_message_masked 同源口径；raw 只读实现）。"""
    parts = []
    if row.get("state"):
        parts.append(f"state={row['state']}")
    if row.get("error_code"):
        parts.append(f"code={row['error_code']}")
    if row.get("error_message_masked"):
        parts.append(f"detail={str(row['error_message_masked'])[:200]}")
    if not parts:
        return None
    dec = rt.root / cid / "tasks" / str(row["task_id"]) / "decision.json"
    if dec.is_file():
        try:
            d = json.loads(dec.read_text(encoding="utf-8"))
            pe = d.get("planner_error") or {}
            if pe.get("code"):
                parts.append(f"planner={pe['code']}:{str(pe.get('detail_masked') or '')[:160]}")
        except ValueError:
            pass
    return " | ".join(parts)[:400]


def _tail_publish(state: UIState, rt, cid: str, thread_id: str, ref: str, task_id: str) -> int:
    """EventStore 尾随 → hub 推送（五事件名；进度字段在 data）+ 日志 + 登记进度。"""
    with state._tail_lock:
        last = state._tail.get(task_id, 0)
    rows = _events_rows_raw(rt, cid, task_id, last, 200)
    new = state.claim_seqs(task_id, rows)
    published = 0
    for row in new:
        env = event_envelope_from_store_row(row)  # 五名映射（U1-05 已批语义）
        data = dict(env.get("data") or {})
        data.update(
            {"submission_ref": ref, "conversation_id": cid, "thread_id": thread_id, "message": env.get("message")}
        )
        hub.publish(thread_id, env["event"], data)
        state.journal(
            "publish",
            {
                "thread_id": thread_id,
                "event": env["event"],
                "submission_ref": ref,
                "conversation_id": cid,
                "task_id": task_id,
                "seq": row["seq"],
                "node": row.get("node"),
                "type": row.get("type"),
            },
        )
        published += 1
    if new:
        state.store.update(ref, progress_node=str(new[-1].get("node") or ""), progress_last_seq=int(new[-1]["seq"]))
    return published


def _drain_all(state: UIState, rt, cid: str, thread_id: str, ref: str, task_id: str) -> None:
    """收口前清空尾随（循环至无新行；有界迭代）。"""
    for _ in range(20):
        if _tail_publish(state, rt, cid, thread_id, ref, task_id) == 0:
            break
        time.sleep(0.15)


def _watch_progress(state: UIState, rt, sub: dict, since_iso: str, stop: threading.Event) -> None:
    """受理中→task_id 出现→EventStore 实时尾随（真实进度源；绝不虚构）。"""
    ref, cid, thread_id = sub["submission_ref"], sub["conversation_id"], sub["thread_id"]
    limit_s = (sub.get("timeout_s") or 180) + 150
    deadline = time.time() + limit_s
    task_id = None
    while not stop.is_set() and time.time() < deadline:
        try:
            if task_id is None:
                row = _newest_task_after(rt, cid, since_iso)
                if row is not None:
                    task_id = row["task_id"]
                    state.store.update(ref, task_id=task_id)
                    state.journal(
                        "task_discovered", {"submission_ref": ref, "conversation_id": cid, "task_id": task_id}
                    )
            if task_id is not None:
                _tail_publish(state, rt, cid, thread_id, ref, task_id)
                trow = _task_row_raw(rt, cid, task_id)
                if trow is not None:
                    state.store.update(ref, turn_state=trow["state"])
                    if trow["state"] in SETTLED_STATES:
                        return
        except Exception:  # noqa: BLE001 — 观察线程失败不反噬业务（诚实留 REST 兜底）
            pass
        stop.wait(0.3)


# ---------------------------------------------------------------------------
# MF-1：POST /api/unified/ask/async（诚实异步受理）
# ---------------------------------------------------------------------------
@ui_router.post("/api/unified/ask/async")
async def ask_async(payload: dict):
    query = payload.get("query")
    if not isinstance(query, str) or not query.strip():
        raise HTTPException(status_code=400, detail="query must be non-empty string")
    capability = payload.get("capability", "auto")
    mode = payload.get("mode", "conversation")
    timeout_s = payload.get("timeout_s")
    similarity_threshold = payload.get("similarity_threshold")
    if capability not in CAPABILITIES:
        raise HTTPException(status_code=400, detail=f"unknown capability {capability!r}")
    if mode not in MODES:
        raise HTTPException(status_code=400, detail=f"unknown mode {mode!r}")
    if timeout_s is not None and (not isinstance(timeout_s, int) or not 1 <= timeout_s <= 180):
        raise HTTPException(status_code=400, detail="timeout_s must be int 1..180")
    if similarity_threshold is not None:
        if (
            isinstance(similarity_threshold, bool)
            or not isinstance(similarity_threshold, (int, float))
            or not 0.05 <= float(similarity_threshold) <= 0.95
        ):
            raise HTTPException(
                status_code=400,
                detail="similarity_threshold must be float 0.05..0.95",
            )
        similarity_threshold = round(float(similarity_threshold), 4)
    thread_id = payload.get("thread_id")
    if thread_id is None:
        thread_id = str(uuid.uuid4())  # 预生成 uuid4（带连字符，legacy 同构）
    elif not isinstance(thread_id, str) or not THREAD_RE.match(thread_id.strip()):
        raise HTTPException(status_code=400, detail="thread_id must be string")
    thread_id = thread_id.strip()

    rt = _runtime()
    state = _ui_state(rt)
    # MF-2：受理时即登记持久别名（返回的 thread_id 一定是服务端已登记值）
    conv, _created = await anyio.to_thread.run_sync(lambda: rt.resolve_conversation(thread_id))
    # MF-5：同会话串行化（进行中拒绝二次并发提交；不同会话并行）
    if not state.try_acquire(conv):
        raise HTTPException(
            status_code=409, detail="当前会话有进行中轮次，请等待本轮完成后再提交（conversation=" + conv + "）"
        )
    ref = "sub_" + uuid.uuid4().hex[:24]
    rec = {
        "submission_ref": ref,
        "conversation_id": conv,
        "thread_id": thread_id,
        "mode": mode,
        "capability": capability,
        "timeout_s": timeout_s,
        "similarity_threshold": similarity_threshold,
        "query": query.strip(),
        "status": "accepted",
        "created_at_utc": _now_utc(),
        "updated_at_utc": _now_utc(),
    }
    state.store.create(rec)
    state.journal(
        "submission_accepted",
        {
            "submission_ref": ref,
            "conversation_id": conv,
            "thread_id": thread_id,
            "capability": capability,
            "mode": mode,
        },
    )
    hub.publish(
        thread_id,
        "session_created",
        {
            "message": "submission accepted",
            "submission_ref": ref,
            "conversation_id": conv,
            "thread_id": thread_id,
            "capability": capability,
            "mode": mode,
            "stage": "accepted",
        },
    )
    threading.Thread(
        target=_run_submission, args=(state, rt, dict(rec)), daemon=True, name=f"u106-ask-{ref[:16]}"
    ).start()
    return {"conversation_id": conv, "thread_id": thread_id, "submission_ref": ref, "status": "accepted"}


def _recent_turns_for_intent(rt, cid: str, limit: int = 4) -> list[dict]:
    """Read-only fetch of recent turns for multi-turn context resolution."""
    turns_db = _turns_db(rt, cid)
    if not turns_db.is_file():
        return []
    conn = _conn(turns_db)
    try:
        rows = conn.execute(
            "SELECT turn_index, raw_question, action, state, clarify_pending"
            " FROM unified_turns ORDER BY turn_index DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [
            {
                "turn_index": r["turn_index"],
                "raw_question": r["raw_question"],
                "action": r["action"],
                "state": "awaiting_clarification" if r["clarify_pending"] else r["state"],
            }
            for r in reversed(rows)
        ]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def _run_submission(state: UIState, rt, sub: dict) -> None:
    ref = sub["submission_ref"]
    cid, thread_id = sub["conversation_id"], sub["thread_id"]
    since_iso = _now_utc()
    stop = threading.Event()
    watcher = threading.Thread(
        target=_watch_progress, args=(state, rt, sub, since_iso, stop), daemon=True, name=f"u106-watch-{ref[:16]}"
    )
    watcher.start()
    sim_token = None
    dec_token = None
    try:
        state.store.update(ref, status="running")
        state.journal("submission_running", {"submission_ref": ref})
        from services.intent_context_bridge import (
            install_runtime_threshold_hook,
            reset_turn_intent_decision,
            reset_turn_similarity_threshold,
            set_turn_intent_decision,
            set_turn_similarity_threshold,
        )
        from services.intent_pipeline_v2 import analyze_intent

        install_runtime_threshold_hook()

        history = _recent_turns_for_intent(rt, cid, limit=4)
        decision = analyze_intent(
            sub["query"],
            capability=sub["capability"],
            mode=sub["mode"],
            history=history,
            similarity_threshold=sub.get("similarity_threshold"),
            enable_l3_llm=True,
        )
        sim_token = set_turn_similarity_threshold(sub.get("similarity_threshold"))
        dec_token = set_turn_intent_decision(decision.to_dict())
        state.journal(
            "intent_decision_v2",
            {
                "submission_ref": ref,
                "conversation_id": cid,
                **decision.to_dict(),
            },
        )
        if decision.primary_route == "unsupported_dimension":
            guidance = decision.boundary_guidance or {
                "title": "当前问题超出了已认证经营数仓的支持维度",
                "reason": decision.reasoning or "当前问题涉及经营数仓暂不支持的拆解维度或未定义指标，已诚实拦截。",
                "alternatives": [
                    "2018年8月每个商品分类的销售额",
                    "2018年8月平均评分是多少",
                    "2018年8月订单差评率是多少",
                ],
            }
            routed_payload = {
                "primary_route": decision.primary_route,
                "router_layer": decision.router_layer,
                "unsupported_dimensions": decision.unsupported_dimensions,
                "boundary_guidance": guidance,
            }
            state.store.update(
                ref,
                status="resolved",
                turn_state="unsupported_boundary",
                capability_effective="boundary_guard",
                guard_status="refused_boundary",
                answer_summary=str(guidance.get("reason") or "")[:400],
                routed_json=json.dumps(routed_payload, ensure_ascii=False),
            )
            state.journal(
                "submission_boundary_short_circuit",
                {
                    "submission_ref": ref,
                    "conversation_id": cid,
                    "unsupported_dimensions": decision.unsupported_dimensions,
                    "title": guidance.get("title"),
                },
            )
            hub.publish(
                thread_id,
                "task_result",
                {
                    "message": "boundary guard short-circuit",
                    "submission_ref": ref,
                    "conversation_id": cid,
                    "thread_id": thread_id,
                    "turn_state": "unsupported_boundary",
                    "guard_status": "refused_boundary",
                    "routed": routed_payload,
                    "answer_summary": str(guidance.get("reason") or "")[:400],
                },
            )
            return
        out = rt.ask(
            decision.effective_query,
            thread_id=thread_id,
            capability=decision.effective_capability,
            mode=decision.effective_mode,
            deadline_seconds=sub.get("timeout_s"),
        )
        _finalize_submission(state, rt, sub, out, since_iso, stop)
    except Exception as e:  # noqa: BLE001 — 后台线程意外失败如实登记+推送（不 500 包装）
        state.store.update(
            ref,
            status="error",
            error_json=json.dumps({"code": type(e).__name__, "detail_masked": str(e)[:240]}, ensure_ascii=False),
        )
        state.journal("submission_error", {"submission_ref": ref, "error": f"{type(e).__name__}: {str(e)[:160]}"})
        hub.publish(
            thread_id,
            "error",
            {
                "message": "submission failed",
                "submission_ref": ref,
                "conversation_id": cid,
                "thread_id": thread_id,
                "error": f"{type(e).__name__}: {str(e)[:200]}",
            },
        )
    finally:
        if dec_token is not None:
            try:
                from services.intent_context_bridge import reset_turn_intent_decision

                reset_turn_intent_decision(dec_token)
            except Exception:
                pass
        if sim_token is not None:
            try:
                from services.intent_context_bridge import reset_turn_similarity_threshold

                reset_turn_similarity_threshold(sim_token)
            except Exception:
                pass
        stop.set()
        state.release(cid)  # MF-5：收口释放会话互斥


def _finalize_submission(state: UIState, rt, sub: dict, out: dict, since_iso: str, stop: threading.Event) -> None:
    ref = sub["submission_ref"]
    cid, thread_id = sub["conversation_id"], sub["thread_id"]
    ctx = out.get("context") or {}
    summary = out.get("commerce_summary") or {}
    task_id = out.get("task_id") or summary.get("task_id")
    turn_state = out.get("state") or summary.get("state")
    error = out.get("error")
    cutoff = out.get("cutoff")
    guard = out.get("guard") or {}
    gr = out.get("guard_response") or {}
    sections = gr.get("sections") or {}
    background = sections.get("evidence") or []
    core_numbers = (sections.get("core_numbers") or {}).get("rows") or []
    cap_eff = out.get("capability_effective") or summary.get("capability_effective")
    routed = out.get("routed")
    answer = str(out.get("answer") or "")[:2000]

    updates = {
        "turn_id": out.get("turn_id"),
        "turn_index": ctx.get("turn_index"),
        "task_id": task_id,
        "turn_state": turn_state,
        "capability_effective": cap_eff,
        "guard_status": guard.get("status"),
        "answer_summary": answer[:400] or None,
        "error_json": json.dumps(error, ensure_ascii=False) if error else None,
        "cutoff_json": json.dumps(cutoff, ensure_ascii=False) if cutoff else None,
        "routed_json": json.dumps(routed, ensure_ascii=False) if routed else None,
        "background_json": json.dumps(background, ensure_ascii=False) if background else None,
        "core_numbers_json": json.dumps(core_numbers, ensure_ascii=False) if core_numbers else None,
        "retried_new_turn": 1 if out.get("retried_new_turn") else None,
    }
    updates = {
        k: v
        for k, v in updates.items()
        if v is not None
        or k
        in (
            "turn_id",
            "turn_index",
            "task_id",
            "turn_state",
            "capability_effective",
            "error_json",
            "cutoff_json",
            "routed_json",
            "background_json",
            "core_numbers_json",
            "answer_summary",
            "retried_new_turn",
        )
    }
    state.store.update(ref, **updates)
    state.journal(
        "submission_resolved",
        {
            "submission_ref": ref,
            "conversation_id": cid,
            "turn_id": out.get("turn_id"),
            "turn_index": ctx.get("turn_index"),
            "task_id": task_id,
            "turn_state": turn_state,
            "capability_effective": cap_eff,
        },
    )
    # Defense-in-depth: audit warning if non-sales query ever lands on M11 category sales
    raw_q_audit = str(sub.get("query") or "")
    has_m11_res = any(
        isinstance(r, dict) and str(r.get("metric_id") or "") == "m11_category_sales_contribution" for r in core_numbers
    )
    if (
        has_m11_res
        and re.search(r"好评|评分|差评|客单价|配送|取消率|复购", raw_q_audit)
        and not re.search(r"销售额|商品收入|GMV|成交额|销售贡献|销售占比", raw_q_audit)
    ):
        state.journal(
            "semantic_mismatch_warning",
            {
                "submission_ref": ref,
                "conversation_id": cid,
                "task_id": task_id,
                "raw_query": raw_q_audit[:200],
                "executed_metric_id": "m11_category_sales_contribution",
            },
        )
    # 收口前清空尾随（真实事件补齐推送；与 EventStore 逐条一致）
    if task_id:
        _drain_all(state, rt, cid, thread_id, ref, str(task_id))
        trow = _task_row_raw(rt, cid, str(task_id))
        if trow is not None:
            state.store.update(
                ref,
                progress_node=str(trow["progress_node"] or ""),
                progress_last_seq=int(trow["progress_last_seq"] or 0),
                turn_state=trow["state"],
            )
    stop.set()
    # 五事件名收口推送（真实结果；assistant_name=实际专业能力/真实路由子代理）
    assistant_name = cap_eff or (("supervisor:" + ",".join(routed)) if routed else sub["capability"])
    hub.publish(
        thread_id,
        "assistant_call",
        {
            "message": f"assistant resolved: {assistant_name}",
            "submission_ref": ref,
            "conversation_id": cid,
            "thread_id": thread_id,
            "turn_id": out.get("turn_id"),
            "task_id": task_id,
            "assistant_name": assistant_name,
            "requested_capability": sub["capability"],
            "mode": sub["mode"],
        },
    )
    if error:
        hub.publish(
            thread_id,
            "error",
            {
                "message": "turn error receipt",
                "submission_ref": ref,
                "conversation_id": cid,
                "thread_id": thread_id,
                "turn_id": out.get("turn_id"),
                "task_id": task_id,
                "error": f"{error.get('code')}: {str(error.get('detail_masked') or '')[:200]}",
            },
        )
    else:
        hub.publish(
            thread_id,
            "task_result",
            {
                "message": f"turn settled: {turn_state}",
                "submission_ref": ref,
                "conversation_id": cid,
                "thread_id": thread_id,
                "turn_id": out.get("turn_id"),
                "turn_index": ctx.get("turn_index"),
                "task_id": task_id,
                "state": turn_state,
                "guard_status": guard.get("status"),
                "cutoff": cutoff,
                "answer_head": answer[:300],
            },
        )
    state.store.update(ref, status="resolved")


# ---------------------------------------------------------------------------
# 提交查询（REST 轮询面）
# ---------------------------------------------------------------------------
def _submission_view(state: UIState, rt, rec: dict) -> dict:
    out = dict(rec)
    for k in ("error_json", "cutoff_json", "routed_json", "background_json", "core_numbers_json"):
        if rec.get(k):
            try:
                out[k[:-5]] = json.loads(rec[k])
            except ValueError:
                out[k[:-5]] = None
        out.pop(k, None)
    tid = rec.get("task_id")
    cid = rec.get("conversation_id")
    if tid and cid:
        trow = _task_row_raw(rt, cid, tid)
        if trow is not None:
            out["task_live"] = {
                "task_id": tid,
                "child_task_id": tid,
                "state": trow["state"],
                "cancel_requested": bool(trow["cancel_requested"]),
                "progress_node": trow["progress_node"],
                "progress_last_seq": int(trow["progress_last_seq"] or 0),
                "chain": trow["chain"],
                "error_message_masked": _error_masked_raw(rt, cid, trow),
                "result_ref": trow["result_ref"],
                "in_flight": UIState.in_flight_view(rt.dispatcher.observation(tid)),
            }
            rr = trow["result_ref"]
            if rr:
                p = None
                try:
                    from pathlib import Path as _P

                    p = _P(rr)
                except (OSError, ValueError):
                    p = None
                out["task_live"]["report_sha256"] = (
                    hashlib.sha256(p.read_bytes()).hexdigest() if p is not None and p.is_file() else None
                )
    return out


@ui_router.get("/api/unified/ui/submission/{submission_ref}")
async def get_submission(submission_ref: str):
    if not SUB_RE.match(submission_ref):
        raise HTTPException(status_code=400, detail="invalid submission_ref")
    rt = _runtime()
    state = _ui_state(rt)
    rec = state.store.get(submission_ref)
    if rec is None:
        raise HTTPException(status_code=404, detail="submission not found")
    return await anyio.to_thread.run_sync(lambda: _submission_view(state, rt, rec))


@ui_router.get("/api/unified/ui/submissions")
async def list_submissions(conversation_id: str = ""):
    rt = _runtime()
    state = _ui_state(rt)
    if conversation_id:
        if not CONV_RE.match(conversation_id):
            raise HTTPException(status_code=400, detail="invalid conversation_id")
        recs = state.store.list_for_conversation(conversation_id)
    else:
        recs = []
        for cid in _disk_conversations(rt):
            recs.extend(state.store.list_for_conversation(cid))
    views = []
    for rec in recs:
        views.append(await anyio.to_thread.run_sync(lambda r=rec: _submission_view(state, rt, r)))
    return {"submissions": views}


# ---------------------------------------------------------------------------
# MF-7：服务端会话清单与历史
# ---------------------------------------------------------------------------
def _conversation_summaries(rt) -> list[dict]:
    alias = _alias_map(rt)
    convs = sorted(set(_disk_conversations(rt)) | set(alias.keys()))
    out = []
    for cid in convs:
        turns_db = _turns_db(rt, cid)
        last_turn = None
        turns_count = 0
        if turns_db.is_file():
            conn = _conn(turns_db)
            try:
                cnt = conn.execute("SELECT COUNT(*) c FROM unified_turns").fetchone()
                turns_count = int(cnt["c"])
                row = conn.execute("SELECT * FROM unified_turns ORDER BY turn_index DESC LIMIT 1").fetchone()
                if row is not None:
                    last_turn = {
                        "turn_index": row["turn_index"],
                        "raw_question": row["raw_question"],
                        "action": row["action"],
                        "state": row["state"],
                        "task_id": row["task_id"],
                        "clarify_pending": bool(row["clarify_pending"]),
                        "created_at_utc": row["created_at_utc"],
                    }
            except sqlite3.OperationalError:
                pass
            finally:
                conn.close()
        latest_task = None
        tdb = _tasks_db(rt, cid)
        if tdb.is_file():
            conn = _conn(tdb)
            try:
                row = conn.execute(
                    "SELECT task_id, state, updated_at_utc FROM commerce_tasks ORDER BY updated_at_utc DESC LIMIT 1"
                ).fetchone()
                if row is not None:
                    latest_task = dict(row)
            except sqlite3.OperationalError:
                pass
            finally:
                conn.close()
        clarify_pending = bool(last_turn and last_turn["clarify_pending"])
        if latest_task and latest_task["state"] == "awaiting_clarification":
            clarify_pending = True
        out.append(
            {
                "conversation_id": cid,
                "thread_id": alias.get(cid),
                "continuable": alias.get(cid) is not None,
                "turns_count": turns_count,
                "last_turn": last_turn,
                "latest_task": latest_task,
                "clarify_pending": clarify_pending,
                "last_activity_utc": (
                    (last_turn or {}).get("created_at_utc") or (latest_task or {}).get("updated_at_utc") or ""
                ),
            }
        )
    out.sort(key=lambda x: x["last_activity_utc"], reverse=True)
    return out


@ui_router.get("/api/unified/conversations")
async def list_conversations():
    rt = _runtime()
    return await anyio.to_thread.run_sync(lambda: _conversation_summaries(rt))


@ui_router.get("/api/unified/conversations/{conversation_id}/history")
async def conversation_history(conversation_id: str):
    # MF-7：conversation_id 严格正则校验
    if not CONV_RE.match(conversation_id):
        raise HTTPException(status_code=400, detail="invalid conversation_id")
    rt = _runtime()
    state = _ui_state(rt)

    def _build() -> dict:
        tdb = _turns_db(rt, conversation_id)
        turns: list[dict] = []
        tmap = state.store.turn_map(conversation_id)
        if tdb.is_file():
            conn = _conn(tdb)
            try:
                rows = conn.execute("SELECT * FROM unified_turns ORDER BY turn_index").fetchall()
            except sqlite3.OperationalError:
                rows = []
            finally:
                conn.close()
            for r in rows:
                detail = json.loads(r["detail_json"] or "{}")
                reg = tmap.get(r["turn_index"]) or {}
                turns.append(
                    {
                        "turn_id": reg.get("turn_id"),
                        "turn_index": r["turn_index"],
                        "raw_question": r["raw_question"],
                        "resolved_question": r["resolved_question"],
                        "capability": r["action"],
                        "state": r["state"],
                        "task_id": r["task_id"],
                        "clarify_pending": bool(r["clarify_pending"]),
                        "pending_clarification": json.loads(r["pending_json"]) if r["pending_json"] else None,
                        "explicit": json.loads(r["explicit_json"] or "{}"),
                        "inherited": json.loads(r["inherited_json"] or "{}"),
                        "refusal": detail if r["action"] == "unsupported" else None,
                        "verified_result_refs": json.loads(r["refs_json"] or "[]"),
                        "answer_summary": reg.get("answer_summary"),
                        "submission_ref": reg.get("submission_ref"),
                        "created_at_utc": r["created_at_utc"],
                    }
                )
        return {"conversation_id": conversation_id, "turns": turns}

    return await anyio.to_thread.run_sync(_build)


# ---------------------------------------------------------------------------
# MF-6：只读任务状态详情
# ---------------------------------------------------------------------------
@ui_router.get("/api/unified/ui/task/{task_id}")
async def ui_task_detail(task_id: str):
    if not TASK_RE.match(task_id):
        raise HTTPException(status_code=400, detail="invalid task id")
    rt = _runtime()
    _ui_state(rt)

    def _build() -> dict:
        cid, found = _owned_task_conversation(rt, task_id)
        if cid is None or found is None:
            raise LookupError("task not found")
        row = found["row"]
        obs = rt.dispatcher.observation(task_id)
        result_ref = row["result_ref"]
        report_sha = None
        if result_ref:
            from pathlib import Path as _P

            p = _P(result_ref)
            if p.is_file():
                report_sha = hashlib.sha256(p.read_bytes()).hexdigest()
        return {
            "task_id": task_id,
            "child_task_id": task_id,
            "conversation_id": cid,
            "call": found["call"],
            "state": row["state"],
            "cancel_requested": bool(row["cancel_requested"]),
            "progress_node": row["progress_node"],
            "progress_last_seq": int(row["progress_last_seq"] or 0),
            "chain": row["chain"],
            "error_code": row["error_code"],
            "error_message_masked": _error_masked_raw(rt, cid, row),
            "result_ref": result_ref,
            "report_sha256": report_sha,
            "created_at_utc": row["created_at_utc"],
            "updated_at_utc": row["updated_at_utc"],
            "in_flight": UIState.in_flight_view(obs),
            "is_terminal": row["state"] in TERMINAL_STATES,
            "is_settled": row["state"] in SETTLED_STATES,
        }

    try:
        return await anyio.to_thread.run_sync(_build)
    except LookupError:
        raise HTTPException(status_code=404, detail="task not found") from None


# ---------------------------------------------------------------------------
# MF-8：Artifacts 严收白名单
# ---------------------------------------------------------------------------
@ui_router.get("/api/unified/conversations/{conversation_id}/tasks/{task_id}/artifacts/{filename}")
async def conversation_task_artifact(conversation_id: str, task_id: str, filename: str):
    if not CONV_RE.match(conversation_id):
        raise HTTPException(status_code=400, detail="invalid conversation_id")
    if not TASK_RE.match(task_id):
        raise HTTPException(status_code=400, detail="invalid task id")
    if not _FILENAME_RE.match(filename) or filename not in UI_ARTIFACT_WHITELIST:
        raise HTTPException(
            status_code=404,
            detail="artifact not allowed（白名单仅 report.json/charts.json/report.md/plan.json/decision.json）",
        )
    rt = _runtime()

    def _resolve():
        from pathlib import Path as _P

        # ① 会话归属校验（links 库；raw 只读，不构造 Session）
        links = rt.root / conversation_id / "_system" / "unified_links.sqlite"
        if not links.is_file():
            raise LookupError("conversation not found")
        conn = _conn(links)
        try:
            call = conn.execute(
                "SELECT capability_call_id FROM unified_capability_calls"
                " WHERE child_task_id=? AND conversation_id=? LIMIT 1",
                (task_id, conversation_id),
            ).fetchone()
        except sqlite3.OperationalError:
            call = None
        finally:
            conn.close()
        if call is None:
            raise LookupError("task not owned by conversation")
        # ② 路径防穿越（单段白名单名 + resolve 后必须仍在任务目录内）
        base = (_P(rt.root) / conversation_id / "tasks" / task_id).resolve()
        target = (base / filename).resolve()
        if target.parent != base or not target.is_file():
            raise LookupError("artifact not found")
        return target

    try:
        target = await anyio.to_thread.run_sync(_resolve)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    return FileResponse(str(target), media_type=UI_ARTIFACT_WHITELIST[filename], filename=filename)
