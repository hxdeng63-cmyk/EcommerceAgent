# -*- coding: utf-8 -*-
"""U1-05 统一事件面（所有权：api/unified_events.py，新文件）。

- monitor_event 信封五键（type/event/message/data/timestamp）与五事件类型
  session_created/assistant_call/tool_start/task_result/error——严格对照
  agent/unified/contract_legacy_compat.py（绝不泄露密钥/私有思维链/SDK 对象）；
- 事件来自真实运行：后台任务真实提交/收口回调 + 真实 EventStore
  query(task_id, after_seq) 按 seq 游标补发（断连重连无丢无重，绝不用静态
  定时器模拟进度）；
- 跨线程推送：后台业务线程 → loop.call_soon_threadsafe(asyncio.Queue.put_nowait)
  （loop 绑定队列；与 WS 接收在同一事件循环内经 wait(FIRST_COMPLETED) 汇合，
  不做跨任务并发写同一 WS）；
- 任意文本入站回 pong（type='pong'）兼容 legacy WS 语义。
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from dataclasses import dataclass, field

from fastapi import WebSocket


@dataclass
class WsClient:
    ws: WebSocket
    thread_id: str
    loop: asyncio.AbstractEventLoop
    aq: asyncio.Queue = field(default_factory=asyncio.Queue)
    closed: bool = False


class EventHub:
    """线程安全事件枢纽：后台线程 publish（call_soon_threadsafe）→ 客户端
    asyncio.Queue → WS 处理协程统一汇合发送。"""

    def __init__(self):
        self._clients: dict[str, list[WsClient]] = {}
        self._lock = threading.Lock()

    def connect(self, client: WsClient) -> None:
        with self._lock:
            self._clients.setdefault(client.thread_id, []).append(client)

    def disconnect(self, client: WsClient) -> None:
        client.closed = True
        with self._lock:
            lst = self._clients.get(client.thread_id) or []
            if client in lst:
                lst.remove(client)

    def publish(self, thread_id: str, event_type: str, data: dict) -> None:
        envelope = {"type": "monitor_event", "event": event_type,
                     "message": str((data or {}).get("message") or event_type),
                     "data": data or {},
                     "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        with self._lock:
            clients = list(self._clients.get(thread_id) or [])
        for c in clients:
            try:
                c.loop.call_soon_threadsafe(c.aq.put_nowait, envelope)
            except RuntimeError:   # loop closed
                pass

    def runtime_emitter(self):
        """供 unified_runtime.submit_task_background(on_event=…) 使用。"""

        class _Emitter:
            def __init__(self, hub: "EventHub"):
                self._hub = hub

            def __call__(self, thread_id: str, event_type: str, data: dict) -> None:
                self._hub.publish(thread_id, event_type, data or {})

        return _Emitter(self)


def legacy_pong(text: str) -> dict:
    """legacy WS：任意文本入站 → pong（兼容语义，contract_legacy_compat）。"""
    return {"type": "pong", "message": f"服务端已收到: {text}"}


def event_envelope_from_store_row(row: dict) -> dict:
    """真实 EventStore 行 → monitor_event 信封（五键五名映射；不泄露私有内容）。"""
    node = str(row.get("node") or "")
    etype = str(row.get("type") or "")
    if etype.endswith("_fail") or etype == "task_failed":
        name = "error"
    elif node in ("sql", "report", "retrieve", "planner") and \
            etype.endswith(("_start", "_ok")):
        name = "tool_start"
    elif etype in ("task_created", "task_accepted"):
        name = "session_created"
    elif etype == "task_done" or etype.endswith("_settle"):
        name = "task_result"
    else:
        name = "tool_start"
    return {"type": "monitor_event", "event": name,
             "message": f"{node}:{etype}",
             "data": {"task_id": row.get("task_id"), "seq": row.get("seq"),
                       "node": node, "type": etype},
             "timestamp": str(row.get("ts_utc") or "")}


async def replay_store_events(ws: WebSocket, store_query, task_id: str,
                               after_seq: int) -> int:
    """断连重连补发：真实 EventStore query(task_id, after_seq) → 逐条信封下发；
    返回最后 seq（客户端下次带 after_seq=last 续传，无丢无重）。"""
    rows = await asyncio.to_thread(store_query, task_id, after_seq, 200)
    last = after_seq
    for row in rows:
        await ws.send_json(event_envelope_from_store_row(row))
        last = int(row.get("seq") or last)
    return last


def parse_inbound_json(text: str) -> dict | None:
    """入站 JSON 指令解析（非 JSON → None → legacy pong 路径）。"""
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except ValueError:
        return None
