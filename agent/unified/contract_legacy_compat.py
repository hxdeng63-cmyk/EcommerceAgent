# -*- coding: utf-8 -*-
"""U1-00 旧 /api/task 与 WebSocket 实际字段/事件契约圈定（所有权：agent/unified/
contract_legacy_compat.py，A 新增）。

来源=冻结源码实读（不是推测）：api/server.py（SHA=7e2167aa…，U1 pre-dispatch snapshot
绑定值）、api/monitor.py、agent/main_agent.py（SHA=4dd3003d…）。逐字段/逐事件列举；
U1-05 兼容范围=本文件声明的集合；不在集合内的旧端点不属于本批兼容义务。

兼容语义（方案 §2）：新增独立统一 API 兼容旧 /api/task 的 query/thread_id 与经 U1-00
核对的必要 WebSocket 字段/语义；旧 8772 保留回退，不迁移不借用。
"""
from __future__ import annotations

LEGACY_COMPAT_CONTRACT_ID = "commerce_u1/legacy_compat@1"

# ---- 来源文件指纹（U1 pre-dispatch snapshot 绑定，只读引用） ----
SOURCE_EVIDENCE = {
    "api/server.py": "7e2167aaa6f32f3620b5780750339a1e23472e1712cf05139f6c8bcc79da6a3b",
    "api/monitor.py": "<not-in-snapshot; source read at U1-00; see execution_report>",
    "agent/main_agent.py": "4dd3003d2dfb02e5c9cf28ccae77531950c6e4b55576abcc76a717e4ffdbfdb4",
}

# ---- POST /api/task（server.py L67-92 实读） ----
LEGACY_TASK_API = {
    "method": "POST",
    "path": "/api/task",
    "request_json_fields": {
        "query": {"type": "str", "required": True},
        "thread_id": {"type": "str|None", "required": False, "default": None},
    },
    "response_json": {"status": "started", "thread_id": "<given or uuid4 hex-with-dashes>"},
    "semantics": "fire-and-forget：asyncio.create_task(run_deep_agent(query, thread_id))，"
                  "立即返回；无持久任务行、无状态查询接口",
    "thread_id_generation": "request.thread_id or str(uuid.uuid4())",
}

# ---- WebSocket /ws/{thread_id}（server.py L226-270 实读） ----
LEGACY_WEBSOCKET = {
    "path": "/ws/{thread_id}",
    "on_connect": "accept + manager.connect(ws, thread_id)（单连接/会话，后连覆盖字典同键）",
    "inbound": {"any_text": True},
    "reply_on_any_inbound_text": {"type": "pong", "message": "服务端已收到: <原文本>"},
    "disconnect": "WebSocketDisconnect → manager.disconnect",
}

# ---- 服务端推送事件信封（monitor.py ToolMonitor._emit L47-113 实读） ----
LEGACY_WS_EVENT_ENVELOPE = {
    "type": "monitor_event",
    "event": "<event_type>",
    "message": "<str>",
    "data": "<dict，可为空>",
    "timestamp": "<datetime.now().isoformat() 本地时区>",
}
LEGACY_WS_EVENT_TYPES = {
    "session_created": {"data_keys": ["path"], "emitted_at": "run_deep_agent 开始（session_dir 建立后）"},
    "assistant_call": {"data_keys": ["assistant_name", "args"], "emitted_at":
                        "主模型节点流输出中 tool_call.name=='task' 时（main_agent.py L177-180）"},
    "tool_start": {"data_keys": ["tool_name", "args"], "emitted_at": "工具埋点上报（monitor.report_tool）"},
    "task_result": {"data_keys": ["result"], "emitted_at":
                     "主模型节点无 tool_call 且有 content（最终结果），或异常兜底"
                     "（main_agent.py L181-189）"},
    "error": {"data_keys": [], "emitted_at": "执行异常（monitor._emit('error', …)）"},
}

# ---- U1-05 兼容范围圈定 ----
COMPAT_REQUIREMENTS = [
    "POST /api/task 请求字段 {query, thread_id?} 语义兼容：thread_id 缺省由服务端生成并回显",
    "立即返回 status=started 语义（统一层允许映射为持久 queued 任务的受理回执，"
    "但响应字段名/类型不得破坏 {status:str, thread_id:str}）",
    "WebSocket /ws/{thread_id} 路由形态与 thread_id 绑定语义",
    "入站任意文本回 pong（type='pong'）行为兼容",
    "服务端 monitor_event 信封五键（type/event/message/data/timestamp）与五事件类型"
    " session_created/assistant_call/tool_start/task_result/error 语义保留"
    "（统一层允许在 data 内追加字段，不得删除既有键）",
]
OUT_OF_COMPAT_SCOPE = [
    "POST /api/upload（multipart 上传；方案明示 PDF/上传兼容不纳入本批）",
    "GET /api/download?path=（旧输出目录下载面）",
    "GET /api/files?path=（旧文件列表面）",
    "静态挂载 /static 与 /output 的旧页面资产（统一页为新增独立页面）",
]
