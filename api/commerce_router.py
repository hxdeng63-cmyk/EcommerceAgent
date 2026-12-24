"""M5-05 commerce API 路由（所有权：api/commerce_router.py，新文件）。

00 契约兼容 + HTTP envelope（新增契约文件 config/contracts/commerce_m5/api_envelope.contract.json，
不改 00 原三份）。固定给 06 的接口面：
- POST /api/commerce/tasks           → 202 {"task", "outcome"}；200 replay；409 crid 冲突
- GET  /api/commerce/tasks/{id}      → 200 {"task"} | 404
- GET  /api/commerce/tasks/{id}/events?after_seq=&limit= → 200 {"task_id","events","last_seq","has_more"}
- WS   /api/commerce/tasks/{id}/events?after_seq= → 先补历史再实时（单调轮询游标，无竞态缺口），
  终态且排空后以 1000 正常关闭；慢消费者发送超时即断开（客户端按 after_seq 续传）
- POST /api/commerce/tasks/{id}/cancel → 202 {"task"} | 409 TASK_TERMINAL | 404
- GET  /api/commerce/tasks/{id}/artifacts → 200 {"task_id","artifacts":[{artifact_id,bytes,sha256,media_type}]}
- GET  /api/commerce/tasks/{id}/artifacts/{artifact_id} → 产物文件（白名单映射；防路径逃逸）
- GET  /api/commerce/health          → 200 {"status":"ok"}
错误结构统一 {"error": {"code": <白名单>, "message_masked": str}}；无 key/headers/栈。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO / "services"), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

from commerce_tasks import ARTIFACT_WHITELIST, ClientRequestIdConflict, TaskStore, normalize_question, task_dto  # noqa: E402
from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402

router = APIRouter(prefix="/api/commerce")

QUESTION_MAX = 500
CREATED_CODE = "INVALID_QUESTION"
WS_SEND_TIMEOUT_S = 5.0
WS_POLL_INTERVAL_S = 0.15
WS_PAGE_LIMIT = 200


def _stores(request: Request) -> tuple[TaskStore, object, object]:
    return request.app.state.task_store, request.app.state.event_store, request.app.state.worker


def _err(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message_masked": message[:300]}})


@router.get("/health")
def health():
    return {"status": "ok"}


@router.post("/tasks")
def create_task(body: dict, request: Request):
    task_store, _events, worker = _stores(request)
    question = body.get("question")
    crid = body.get("client_request_id")
    if not isinstance(question, str) or not normalize_question(question):
        return _err(CREATED_CODE, "question 必须为非空自然语言问句", 422)
    if len(question) > QUESTION_MAX:
        return _err("QUESTION_TOO_LONG", f"question 超过 {QUESTION_MAX} 字符上限", 422)
    if crid is not None and (not isinstance(crid, str) or not (1 <= len(crid) <= 128)):
        return _err("INVALID_CLIENT_REQUEST_ID", "client_request_id 须为 1..128 字符字符串", 422)
    body_hash = hashlib.sha256(
        json.dumps(
            {"question": normalize_question(question), "client_request_id": crid}, sort_keys=True, ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()
    try:
        res = task_store.create_or_reuse(question, body_hash=body_hash, client_request_id=crid)
    except ClientRequestIdConflict as e:
        return _err("CLIENT_REQUEST_ID_CONFLICT", f"client_request_id 已绑定其他请求体（原任务 {e.task_id}）", 409)
    row = res["row"]
    outcome = res["outcome"]
    if outcome == "created":
        worker.submit(row["task_id"], question)
        return JSONResponse(
            status_code=202, content={"task": task_dto(task_store.get(row["task_id"])), "outcome": "created"}
        )
    if outcome == "dedup_existing":
        return JSONResponse(
            status_code=202,
            content={
                "task": task_dto(row),
                "outcome": "dedup_existing",
                "reuse_note": (
                    "同规范化问句按 00 幂等返回原任务（含 failed/interrupted 终态）；"
                    "当前无原问句强制重跑入口；补充或改写问句=新请求（非原任务恢复）；"
                    "更换 client_request_id 不会绕过去重"
                ),
            },
        )
    return JSONResponse(status_code=200, content={"task": task_dto(row), "outcome": "client_request_id_replay"})


@router.get("/tasks/{task_id}")
def get_task(task_id: str, request: Request):
    task_store, _events, _worker = _stores(request)
    row = task_store.get(task_id)
    if row is None:
        return _err("TASK_NOT_FOUND", "任务不存在", 404)
    return {"task": task_dto(row)}


@router.get("/tasks/{task_id}/events")
def get_events(task_id: str, request: Request, after_seq: int = 0, limit: int = 200):
    task_store, events, _worker = _stores(request)
    if task_store.get(task_id) is None:
        return _err("TASK_NOT_FOUND", "任务不存在", 404)
    after_seq = max(0, int(after_seq))
    limit = min(max(1, int(limit)), 1000)
    rows = events.query(task_id, after_seq=after_seq, limit=limit)
    last = events.last_seq(task_id)
    has_more = bool(rows) and rows[-1]["seq"] < last
    return {"task_id": task_id, "events": rows, "last_seq": last, "has_more": has_more}


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: str, request: Request):
    task_store, events, worker = _stores(request)
    atomic = request.app.state.atomic
    row = task_store.get(task_id)
    if row is None:
        return _err("TASK_NOT_FOUND", "任务不存在", 404)
    # queued/awaiting_clarification：状态+task_cancelled 事件单事务原子
    if atomic.cancel_terminal(
        task_id,
        {
            "contract": "commerce_m5/task_event@1",
            "event_id": "ce_"
            + hashlib.sha256(f"{task_id}:task_cancelled:queued:{row['updated_at_utc']}".encode()).hexdigest()[:16],
            "task_id": task_id,
            "ts_utc": _now(),
            "node": "lifecycle",
            "type": "task_cancelled",
        },
    ):
        return JSONResponse(status_code=202, content={"task": task_dto(task_store.get(task_id))})
    result = task_store.request_cancel(task_id)  # running→标志 / 终态→terminal
    if result == "terminal":
        return _err("TASK_TERMINAL", f"任务已终态（state={row['state']}，不可取消）", 409)
    return JSONResponse(status_code=202, content={"task": task_dto(task_store.get(task_id))})


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


@router.get("/tasks/{task_id}/artifacts")
def list_artifacts(task_id: str, request: Request):
    task_store, _events, _worker = _stores(request)
    row = task_store.get(task_id)
    if row is None:
        return _err("TASK_NOT_FOUND", "任务不存在", 404)
    task_dir = Path(request.app.state.output_root) / task_id
    arts = []
    for name in sorted(ARTIFACT_WHITELIST):
        p = task_store.artifact_path(task_dir, name)
        if p is not None:
            data = p.read_bytes()
            arts.append(
                {
                    "artifact_id": name,
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "media_type": ARTIFACT_WHITELIST[name],
                }
            )
    return {"task_id": task_id, "artifacts": arts}


@router.get("/tasks/{task_id}/artifacts/{artifact_id}")
def download_artifact(task_id: str, artifact_id: str, request: Request):
    task_store, _events, _worker = _stores(request)
    row = task_store.get(task_id)
    if row is None:
        return _err("TASK_NOT_FOUND", "任务不存在", 404)
    task_dir = Path(request.app.state.output_root) / task_id
    p = task_store.artifact_path(task_dir, artifact_id)
    if p is None:
        return _err("ARTIFACT_NOT_FOUND", "artifact_id 不在本任务登记产物白名单或不存在", 404)
    return FileResponse(str(p), media_type=ARTIFACT_WHITELIST[artifact_id], filename=artifact_id)


@router.websocket("/tasks/{task_id}/events")
async def ws_events(ws: WebSocket, task_id: str, after_seq: int = 0):
    await ws.accept()
    task_store = ws.app.state.task_store
    events = ws.app.state.event_store
    if task_store.get(task_id) is None:
        await ws.send_text('{"error":{"code":"TASK_NOT_FOUND","message_masked":"任务不存在"}}')
        await ws.close(code=1008)
        return
    cursor = max(0, int(after_seq))
    try:
        while True:
            rows = await asyncio.to_thread(events.query, task_id, cursor, WS_PAGE_LIMIT)
            for ev in rows:
                await asyncio.wait_for(ws.send_text(_dump(ev)), timeout=WS_SEND_TIMEOUT_S)
                cursor = ev["seq"]
            row = await asyncio.to_thread(task_store.get, task_id)
            terminal = row is not None and row["state"] in (
                "succeeded",
                "failed",
                "cancelled",
                "interrupted",
                "awaiting_clarification",
            )
            if terminal and cursor >= events.last_seq(task_id):
                # ROOT-M5-05-TERMINAL-EVENT-ATOMIC：终态状态与终态事件同事务原子落库，
                # 无需固定等待长度猜测另一次写入——此刻排空即完整。
                await ws.close(code=1000)  # 终态且排空：正常关闭（客户端可按 seq 复核）
                return
            await asyncio.sleep(WS_POLL_INTERVAL_S)
    except (TimeoutError, WebSocketDisconnect, RuntimeError):
        try:
            await ws.close()
        except Exception:  # noqa: BLE001 — 已断开
            pass
        return  # 断线/慢消费超时：客户端以 after_seq=已收最大 seq 重连续传（不漏不重）


def _dump(ev: dict) -> str:
    import json

    return json.dumps(ev, ensure_ascii=False)
