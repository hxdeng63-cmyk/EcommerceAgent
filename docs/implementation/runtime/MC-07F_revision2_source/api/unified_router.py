# -*- coding: utf-8 -*-
"""U1-05 统一路由（所有权：api/unified_router.py，新文件）。

- legacy POST /api/task：{query, thread_id?} → 后台线程启动真实任务并立即返回
  {"status":"started","thread_id":…}（任务运行期间 WS pong 存活）；
- 统一面：ask（anyio.to_thread 执行同步运行时，绝不阻塞事件循环）、任务状态
  （NF2 error_message_masked 透出）、取消、事件 REST 补发（EventStore seq 游标）、
  健康（真实 pid/process_count=1/workers=1/全局活跃业务计数）；
- 参数非法一律 4xx。
"""
from __future__ import annotations

import uuid as _uuid

import anyio
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from api.unified_events import (EventHub, WsClient, legacy_pong, parse_inbound_json,
                                 replay_store_events)

router = APIRouter()
hub = EventHub()


def _runtime():
    rt = getattr(router, "app_ref", None) and getattr(router.app_ref.state,
                                                       "runtime", None)
    if rt is None:
        raise HTTPException(status_code=503, detail="runtime not ready")
    return rt


def _store_for(rt, task_id: str):
    import sqlite3 as _sq
    for conv in rt._known_conversations():
        session = rt._session(conv)
        conn = None
        try:
            conn = _sq.connect(str(session.space.events_db))
            n = conn.execute("SELECT COUNT(*) FROM commerce_events WHERE task_id=?",
                              (task_id,)).fetchone()[0]
            if n:
                return session.space.events
        except _sq.OperationalError:
            continue
        finally:
            if conn is not None:
                conn.close()
    return None


# ---------------------------------------------------------------------------
# legacy /api/task（兼容语义；contract_legacy_compat）
# ---------------------------------------------------------------------------
@router.post("/api/task")
async def legacy_task(payload: dict):
    query = payload.get("query")
    thread_id = payload.get("thread_id")
    if not isinstance(query, str) or not query.strip():
        raise HTTPException(status_code=400, detail="query must be non-empty string")
    if thread_id is not None and (not isinstance(thread_id, str)
                                   or not thread_id.strip()):
        raise HTTPException(status_code=400, detail="thread_id must be string")
    rt = _runtime()
    tid = thread_id if thread_id else str(_uuid.uuid4())
    result = await anyio.to_thread.run_sync(
        lambda: rt.submit_task_background(query.strip(), tid,
                                           on_event=hub.runtime_emitter()))
    return {"status": "started", "thread_id": result["thread_id"],
             "conversation_id": result["conversation_id"]}


# ---------------------------------------------------------------------------
# 统一 ask（同步运行时经 anyio.to_thread；绝不阻塞事件循环）
# ---------------------------------------------------------------------------
@router.post("/api/unified/ask")
async def unified_ask(payload: dict):
    query = payload.get("query")
    if not isinstance(query, str) or not query.strip():
        raise HTTPException(status_code=400, detail="query must be non-empty string")
    capability = payload.get("capability", "auto")
    mode = payload.get("mode", "conversation")
    timeout_s = payload.get("timeout_s")
    if capability not in ("auto", "commerce", "knowledge", "research"):
        raise HTTPException(status_code=400, detail=f"unknown capability {capability!r}")
    if mode not in ("conversation", "supervisor"):
        raise HTTPException(status_code=400, detail=f"unknown mode {mode!r}")
    if timeout_s is not None and (not isinstance(timeout_s, int)
                                   or not 1 <= timeout_s <= 180):
        raise HTTPException(status_code=400, detail="timeout_s must be int 1..180")
    thread_id = payload.get("thread_id")
    if thread_id is not None and (not isinstance(thread_id, str)
                                   or not thread_id.strip()):
        # U3-01：非法 thread_id 显式 4xx（缺省时回显服务端绑定的真实 thread_id）
        raise HTTPException(status_code=400, detail="thread_id must be string")
    # MC-07E：bundle 参数只接受枚举 legacy/kb514（不接受 db/path/source SHA 等自由字段）；
    # 已 pin 会话由 selector 忽略 requested（响应面 requested_ignored）；kb514 未发布 → 结构化 BUNDLE_NOT_READY（非 500）
    requested = payload.get("requested")
    if requested is not None and requested not in ("legacy", "kb514"):
        raise HTTPException(status_code=400, detail=f"unknown requested {requested!r} (legacy|kb514)")
    for _forbidden in ("db", "database", "table", "sql", "path", "source_sha", "source_sha256", "data_version", "kb_version"):
        if _forbidden in payload:
            raise HTTPException(status_code=400, detail=f"bundle field {_forbidden!r} not accepted (pin via selector only)")
    rt = _runtime()
    result = await anyio.to_thread.run_sync(
        lambda: rt.ask(query.strip(), thread_id=thread_id,
                        capability=capability, mode=mode,
                        deadline_seconds=timeout_s, requested=requested))
    return {k: v for k, v in result.items() if k != "guard_response"}


@router.get("/api/unified/metrics")
async def unified_metrics():
    """MC-07E 只读面 + MC-07F default_bundle 真实状态（registered20 / candidate 资格 / 最终 root 激活分开；
    由政策模块从批准组合与运行状态推导，不把 registered20 当可用 20，不把 false 硬翻 true）。"""
    from commerce_bundle_runtime import metrics_status
    base = await anyio.to_thread.run_sync(metrics_status)
    try:
        import commerce_default_bundle_policy as P
        base["default_bundle"] = await anyio.to_thread.run_sync(P.status)
    except Exception as e:  # noqa: BLE001 — 政策不可读/不可信 → 如实（不 500，不伪就绪）
        base["default_bundle"] = {"error": "DEFAULT_POLICY_UNAVAILABLE", "code": getattr(e, "code", type(e).__name__), "default_active_for_new_conversations": False}
    return base


@router.get("/api/unified/thread/{thread_id}/status")
async def thread_status(thread_id: str):
    rt = _runtime()
    return await anyio.to_thread.run_sync(lambda: rt.thread_status(thread_id))


# ---------------------------------------------------------------------------
# 任务状态 / 取消 / 事件补发
# ---------------------------------------------------------------------------
@router.get("/api/unified/task/{task_id}")
async def task_status(task_id: str):
    if not task_id.startswith(("ct_", "ut_")):
        raise HTTPException(status_code=400, detail="invalid task id")
    rt = _runtime()
    return await anyio.to_thread.run_sync(lambda: rt.task_status(task_id))


@router.post("/api/unified/cancel/{task_id}")
async def cancel_task(task_id: str):
    rt = _runtime()
    return await anyio.to_thread.run_sync(lambda: rt.cancel_task(task_id))


@router.get("/api/unified/events/{task_id}")
async def task_events(task_id: str, after_seq: int = 0):
    rt = _runtime()
    store = _store_for(rt, task_id)
    if store is None:
        raise HTTPException(status_code=404, detail="task store not found")
    rows = await anyio.to_thread.run_sync(lambda: store.query(task_id, after_seq, 200))
    return {"task_id": task_id, "after_seq": after_seq,
             "last_seq": (rows[-1]["seq"] if rows else after_seq), "events": rows}


# ---------------------------------------------------------------------------
# WebSocket：/ws/{thread_id}（legacy pong + monitor_event 推送 + seq 补发）
# 单事件循环内 wait(FIRST_COMPLETED) 汇合「入站接收」与「跨线程推送队列」，
# 绝不跨任务并发写同一 WS。
# ---------------------------------------------------------------------------
@router.websocket("/ws/{thread_id}")
async def legacy_ws(ws: WebSocket, thread_id: str):
    await ws.accept()
    import asyncio as _aio
    client = WsClient(ws=ws, thread_id=thread_id,
                       loop=_aio.get_running_loop())
    hub.connect(client)
    last_seq = 0
    recv_task = _aio.ensure_future(ws.receive_text())
    aq_task = _aio.ensure_future(client.aq.get())
    try:
        while True:
            done, _pending = await _aio.wait({recv_task, aq_task},
                                              return_when=_aio.FIRST_COMPLETED)
            if recv_task in done:
                try:
                    text = recv_task.result()
                except WebSocketDisconnect:
                    break
                cmd = parse_inbound_json(text)
                if cmd and cmd.get("op") == "replay":
                    task_id = str(cmd.get("task_id") or "")
                    after = int(cmd.get("after_seq") or 0)
                    store = _store_for(_runtime(), task_id)
                    if store is not None:
                        last_seq = await replay_store_events(ws, store.query,
                                                              task_id, after)
                    await ws.send_json({"type": "replay_done", "task_id": task_id,
                                         "last_seq": last_seq})
                else:
                    await ws.send_json(legacy_pong(text))   # 任意文本回 pong（兼容）
                recv_task = _aio.ensure_future(ws.receive_text())
            if aq_task in done:
                envelope = aq_task.result()
                await ws.send_json(envelope)
                aq_task = _aio.ensure_future(client.aq.get())
    except (WebSocketDisconnect, RuntimeError):
        pass   # 客户端断连/已关闭连接上的 send（Starlette RuntimeError 面）
    finally:
        hub.disconnect(client)
        recv_task.cancel()
        aq_task.cancel()


# ---------------------------------------------------------------------------
# 健康/状态
# ---------------------------------------------------------------------------
@router.get("/healthz")
async def healthz():
    rt = _runtime()
    return await anyio.to_thread.run_sync(rt.health)
