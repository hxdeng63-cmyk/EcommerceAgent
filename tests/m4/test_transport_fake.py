# -*- coding: utf-8 -*-
"""M4-04 传输适配器隔离 fake HTTP 测试（零真实服务/零模型调用/短超时；root 反例语义的回归面）。

覆盖：GET 重试次数与总预算、POST/变更型不暗重试（超时→TransportUnknownOutcome 且服务端恰 1 次）、
Timeout/EOF 脱敏、注册 secret 零泄露、策略上限校验。
"""
from __future__ import annotations

import json
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import m4_ragflow_transport as m4rt  # noqa: E402
import m4_llm_client as llmc  # noqa: E402


class _FakeServer:
    """最小可控行为 fake HTTP：按序弹出 (action, status, body)；action: ok|delay|abort。"""

    def __init__(self):
        self.behaviors: dict[tuple[str, str], list] = {}
        self.hits: list[tuple[str, str]] = []
        self.lock = threading.Lock()
        server = self

        class H(BaseHTTPRequestHandler):
            def _norm(self, method):
                p = self.path
                for pre in ("/api/v1", "/api/v2"):
                    if p.startswith(pre):
                        p = p[len(pre):]
                q = p.find("?")
                if q >= 0:
                    p = p[:q]
                return (method, p)

            def _pop(self, method):
                key = self._norm(method)
                with server.lock:
                    server.hits.append(key)
                    seq = server.behaviors.get(key) or [("ok", 200, '{"code":0,"data":[]}')]
                    return seq.pop(0) if len(seq) > 1 else seq[0]

            def _respond(self, method):
                action, status, body = self._pop(method)
                if action == "delay":
                    time.sleep(float(body))
                    action, status, body = "ok", 200, '{"code":0,"data":[]}'
                if action == "abort":
                    self.close_connection = True
                    try:
                        self.wfile.close()
                    except Exception:
                        pass
                    return
                payload = body.encode("utf-8")
                self.send_response(int(status))
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self):
                self._respond("GET")

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                self._respond("POST")

            def do_DELETE(self):
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                self._respond("DELETE")

            def log_message(self, *args):
                pass

        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self._srv.daemon_threads = True
        self.port = self._srv.server_address[1]
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._thread.start()

    def set(self, method: str, path: str, seq: list):
        self.behaviors[(method.upper(), path)] = list(seq)

    def hit_count(self, method: str, path: str) -> int:
        with self.lock:
            return sum(1 for m, p in self.hits if m == method.upper() and p == path)

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def close(self):
        self._srv.shutdown()
        self._srv.server_close()


def _policy(**kw) -> m4rt.TransportPolicy:
    base = dict(connect_timeout_s=0.3, read_timeout_s=0.3,
                get_max_attempts=3, get_backoff_s=(0.05, 0.05),
                get_total_budget_s=5.0)
    base.update(kw)
    return m4rt.TransportPolicy(**base)


class TestTransportFake(unittest.TestCase):
    def setUp(self):
        self.srv = _FakeServer()
        self.addCleanup(self.srv.close)
        self.rf = m4rt.make_bounded_ragflow(
            api_key="fake-key-for-tests-only", base_url=f"http://127.0.0.1:{self.srv.port}",
            policy=_policy())

    def test_get_retry_then_success_counts_two_hits(self):
        self.srv.set("GET", "/slow_then_ok", [("delay", 200, "0.6"), ("ok", 200, '{"code":0}')])
        t0 = time.monotonic()
        r = self.rf.get("/slow_then_ok")
        elapsed = time.monotonic() - t0
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.srv.hit_count("GET", "/slow_then_ok"), 2)
        self.assertLess(elapsed, 3.0)

    def test_get_retries_exhausted_then_typed_error(self):
        self.srv.set("GET", "/always_slow", [("delay", 200, "0.6")])
        t0 = time.monotonic()
        with self.assertRaises(m4rt.TransportError) as ctx:
            self.rf.get("/always_slow")
        self.assertLess(time.monotonic() - t0, 6.0)
        self.assertIn(ctx.exception.code, ("HTTP_TIMEOUT", "GET_BUDGET_EXCEEDED"))
        self.assertEqual(self.srv.hit_count("GET", "/always_slow"), 3)

    def test_get_total_budget_bounds(self):
        self.srv.set("GET", "/budget", [("delay", 200, "0.6")])
        rf = m4rt.make_bounded_ragflow(
            api_key="fake-key-for-tests-only", base_url=f"http://127.0.0.1:{self.srv.port}",
            policy=_policy(get_total_budget_s=0.5))
        t0 = time.monotonic()
        with self.assertRaises(m4rt.TransportError) as ctx:
            rf.get("/budget")
        elapsed = time.monotonic() - t0
        self.assertEqual(ctx.exception.code, "GET_BUDGET_EXCEEDED")
        self.assertLess(elapsed, 2.0)
        self.assertLess(self.srv.hit_count("GET", "/budget"), 3)

    def test_post_timeout_no_hidden_retry_unknown_outcome(self):
        self.srv.set("POST", "/mutating", [("delay", 200, "0.6")])
        t0 = time.monotonic()
        with self.assertRaises(m4rt.TransportUnknownOutcome) as ctx:
            self.rf.post("/mutating", json={"x": 1})
        elapsed = time.monotonic() - t0
        self.assertEqual(self.srv.hit_count("POST", "/mutating"), 1)  # 恰 1 次，无暗重试
        self.assertLess(elapsed, 2.0)
        self.assertIn("UNKNOWN_OUTCOME", ctx.exception.code)

    def test_delete_mutating_no_retry(self):
        self.srv.set("DELETE", "/del", [("delay", 200, "0.6")])
        with self.assertRaises(m4rt.TransportUnknownOutcome):
            self.rf.delete("/del", json={})
        self.assertEqual(self.srv.hit_count("DELETE", "/del"), 1)

    def test_eof_abort_masked_and_secret_never_leaks(self):
        llmc.register_secret("canary-secret-value-12345")
        try:
            self.srv.set("GET", "/abort", [("abort", 200, "")])
            with self.assertRaises(m4rt.TransportError) as ctx:
                self.rf.get("/abort?key=canary-secret-value-12345")
            msg = f"{ctx.exception.code}: {ctx.exception.masked}"
            self.assertNotIn("canary-secret-value-12345", msg)
            self.assertNotIn("fake-key-for-tests-only", msg)
            self.assertNotIn("Bearer", msg)
        finally:
            pass

    def test_masking_of_registered_secret_and_headers(self):
        llmc.register_secret("another-canary-98765")
        text = ("Authorization: Bearer another-canary-98765 "
                "password=plain-pw-value url=http://h/p?token=another-canary-98765")
        out = m4rt.mask_transport_detail(text)
        self.assertNotIn("another-canary-98765", out)
        self.assertNotIn("plain-pw-value", out)
        self.assertIn("***MASKED***", out)

    def test_policy_hard_cap_30s(self):
        with self.assertRaises(ValueError):
            _policy(read_timeout_s=31)
        with self.assertRaises(ValueError):
            _policy(connect_timeout_s=0)

    def test_instance_scoped_only(self):
        from ragflow_sdk import RAGFlow
        plain = RAGFlow(api_key="x", base_url="http://127.0.0.1:1")
        self.assertIs(type(plain).get, RAGFlow.get)              # 类未被改（无全局猴补）
        self.assertIs(type(self.rf).get, RAGFlow.get)            # 适配仅在实例属性层
        self.assertIn("get", self.rf.__dict__)                    # 实例覆写存在
        self.assertIsNot(self.rf.__dict__["get"], plain.get)     # plain 实例不受影响


if __name__ == "__main__":
    unittest.main()
