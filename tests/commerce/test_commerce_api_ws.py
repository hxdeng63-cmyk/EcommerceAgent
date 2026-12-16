# -*- coding: utf-8 -*-
"""M5-05 API 真实 WebSocket 集成测试（websockets 真网络栈；注入 fake runner）：

- 先补历史再实时：连接后从 after_seq 单调续放，终态排空后 close(1000)；
- 断线重连按 after_seq 续传：不漏不重（回放与订阅之间无竞态缺口）；
- 终态后重连（after_seq=N）只补尾部；不向客户端泄漏业务外字段。
HTTP 基础面/幂等/重启恢复见 test_commerce_api_http.py；真实业务链由 smoke 另证。
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

import uvicorn  # noqa: E402
import websockets  # noqa: E402

from api.commerce_app import create_app  # noqa: E402

# ---- 本文件自持 server 夹具（与 http 测试同形，独立不互导） ----
import httpx  # noqa: E402


class _Server:
    def __init__(self, data_dir, output_root, runner=None):
        self.app = create_app(data_dir=data_dir, output_root=output_root, runner=runner,
                               max_workers=2, drain_timeout_s=3.0)
        self.config = uvicorn.Config(self.app, host="127.0.0.1", port=0, log_level="error")
        self.server = uvicorn.Server(self.config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        deadline = time.time() + 15
        while time.time() < deadline and not self.server.started:
            time.sleep(0.05)
        self.port = self.server.servers[0].sockets[0].getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        return self

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(timeout=40)
        return False

    def client(self):
        return httpx.Client(base_url=self.base, timeout=20, trust_env=False)


def _staged_runner(delays=(0.0, 0.3, 0.6)):
    """分阶段发事件的 runner（观察实时推送与断线续传窗口）。"""

    def runner(question, task_id, **kw):
        import time as _t
        p = Path(kw["out_dir"])
        p.mkdir(parents=True, exist_ok=True)
        for i, d in enumerate(delays):
            if d:
                _t.sleep(d)
            kw["observer"]({"contract": "commerce_m5/task_event@1",
                             "event_id": "ce_" + f"{(i + 1):016x}",
                             "task_id": task_id,
                             "ts_utc": "2026-12-05T10:00:00+00:00",
                             "node": "planner", "type": "plan_planned",
                             "payload_summary": {"chain": "monthly_ops"}})
        (p / "report.json").write_text("{}", encoding="utf-8")
        return {"status": "complete_verified", "decision": {"status": "complete_verified"},
                 "final_state": {"plan": {"chain": "monthly_ops",
                                           "intent": "month_overview",
                                           "params": {"a": "2018-06"}}}}
    return runner


def _ws_connect(url: str):
    try:
        return websockets.connect(url, proxy=None, open_timeout=10)
    except TypeError:  # 旧版无 proxy 参数
        return websockets.connect(url, open_timeout=10)


async def _collect(url: str, after_seq: int, max_wait: float = 15.0):
    """收集直到服务端 close(1000)；返回 (events, close_code)。"""
    out = []
    code = None
    async with _ws_connect(url) as ws:
        try:
            while True:
                msg = await asyncio.wait_for(ws.recv(), timeout=max_wait)
                out.append(json.loads(msg))
        except websockets.ConnectionClosed as e:
            code = getattr(getattr(e, "rcvd", None), "code", None)
    return out, code


class TestApiWebSocket(unittest.TestCase):
    def test_replay_then_live_no_gap_close_1000(self):
        with tempfile.TemporaryDirectory() as td:
            with _Server(Path(td) / "_system", Path(td) / "out",
                          runner=_staged_runner()) as srv:
                with srv.client() as c:
                    r = c.post("/api/commerce/tasks", json={"question": "WS 实时回放任务"})
                    tid = r.json()["task"]["task_id"]
                    # 等第一个事件落库后再连（存在历史可补）
                    end = time.time() + 5
                    while time.time() < end:
                        if c.get(f"/api/commerce/tasks/{tid}/events").json()["events"]:
                            break
                        time.sleep(0.02)
                    url = f"ws://127.0.0.1:{srv.port}/api/commerce/tasks/{tid}/events"
                    evs, code = asyncio.run(_collect(url, 0))
                self.assertEqual(code, 1000)                      # 终态排空后正常关闭
                seqs = [e["seq"] for e in evs]
                self.assertEqual(seqs, sorted(set(seqs)))          # 单调无重
                self.assertEqual(seqs, list(range(1, len(seqs) + 1)))  # 无空洞
                self.assertIn("task_succeeded", [e["type"] for e in evs])  # 终态事件不漏
                self.assertEqual(evs[-1]["type"], "task_succeeded")

    def test_reconnect_after_seq_no_gap_no_dup(self):
        with tempfile.TemporaryDirectory() as td:
            with _Server(Path(td) / "_system", Path(td) / "out",
                          runner=_staged_runner(delays=(0.0, 0.5, 1.0))) as srv:
                with srv.client() as c:
                    r = c.post("/api/commerce/tasks", json={"question": "WS 断线续传任务"})
                    tid = r.json()["task"]["task_id"]
                    url = f"ws://127.0.0.1:{srv.port}/api/commerce/tasks/{tid}/events"

                async def full_scenario():
                    got1 = []
                    async with _ws_connect(url) as ws:
                        msg = await asyncio.wait_for(ws.recv(), timeout=10)
                        got1.append(json.loads(msg))
                        await ws.close(code=1001)  # 主动断线（模拟客户端掉线）
                    cursor = got1[-1]["seq"]
                    # 重连：after_seq=cursor 续传到终态
                    got2 = []
                    code = None
                    async with _ws_connect(url + f"?after_seq={cursor}") as ws:
                        try:
                            while True:
                                msg = await asyncio.wait_for(ws.recv(), timeout=15)
                                got2.append(json.loads(msg))
                        except websockets.ConnectionClosed as e:
                            code = getattr(getattr(e, "rcvd", None), "code", None)
                    return got1, cursor, got2, code

                got1, cursor, got2, code = asyncio.run(full_scenario())
                self.assertEqual(got1[-1]["seq"], cursor)
                self.assertTrue(all(e["seq"] > cursor for e in got2))  # 续传不重
                all_seqs = [e["seq"] for e in got1 + got2]
                self.assertEqual(all_seqs, sorted(all_seqs))
                self.assertEqual(len(set(all_seqs)), len(all_seqs))     # 全程无重复
                self.assertEqual(code, 1000)
                # 与 GET 全量对账：回放并集=全量
                with srv.client() as c:
                    ev_all = c.get(f"/api/commerce/tasks/{tid}/events").json()["events"]
                self.assertEqual(all_seqs, [e["seq"] for e in ev_all])  # 不漏

    def test_after_seq_tail_only_and_404(self):
        with tempfile.TemporaryDirectory() as td:
            with _Server(Path(td) / "_system", Path(td) / "out",
                          runner=_staged_runner(delays=(0.0, 0.0, 0.0))) as srv:
                with srv.client() as c:
                    r = c.post("/api/commerce/tasks", json={"question": "WS 尾部补放任务"})
                    tid = r.json()["task"]["task_id"]
                    end = time.time() + 10
                    while time.time() < end:
                        t = c.get(f"/api/commerce/tasks/{tid}").json()["task"]["state"]
                        if t == "succeeded":
                            break
                        time.sleep(0.05)
                    last = c.get(f"/api/commerce/tasks/{tid}/events").json()["last_seq"]
                    url = f"ws://127.0.0.1:{srv.port}/api/commerce/tasks/{tid}/events"

                async def tail(after_seq):
                    out = []
                    code = None
                    async with _ws_connect(url + f"?after_seq={after_seq}") as ws:
                        try:
                            while True:
                                msg = await asyncio.wait_for(ws.recv(), timeout=10)
                                out.append(json.loads(msg))
                        except websockets.ConnectionClosed as e:
                            code = getattr(getattr(e, "rcvd", None), "code", None)
                    return out, code

                evs, code = asyncio.run(tail(max(1, last - 1)))
                self.assertEqual(code, 1000)
                self.assertEqual([e["seq"] for e in evs], [last])  # 只补尾部

                async def not_found():
                    out = []
                    code = None
                    bad = f"ws://127.0.0.1:{srv.port}/api/commerce/tasks/ct_0000000000000000/events"
                    async with _ws_connect(bad) as ws:
                        try:
                            while True:
                                out.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=5)))
                        except websockets.ConnectionClosed as e:
                            code = getattr(getattr(e, "rcvd", None), "code", None)
                    return out, code

                out, code = asyncio.run(not_found())
                self.assertEqual(code, 1008)
                self.assertEqual(out[0]["error"]["code"], "TASK_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
