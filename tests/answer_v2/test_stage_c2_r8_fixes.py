"""R7 reproductions with a peer, driver dispatch and an independent WAL reader."""

from __future__ import annotations

import linecache
import socket
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from services.answer_v2.providers.doris_provider import RealDorisWarehouseAdapter
from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter
from services.commerce_bundle_runtime import KB514_NAMESPACE_DIR
from services.commerce_knowledge_v2 import CommerceKnowledgeV2
from tests.answer_v2.test_stage_c2_r5_fixes import MANAGER, OPS, PAYLOAD, Barrier, sessions
from tests.answer_v2.test_stage_c2_r5_fixes import c2_r4_env as c2_r4_env
from tests.answer_v2.test_stage_c2_r5_fixes import setup_app as setup_app


@contextmanager
def _paused_request(build, gate, trace, *, async_, headers=OPS, payload=PAYLOAD, warehouse=None):
    app = build()
    previous = threading.gettrace()
    threading.settrace(trace)
    with ThreadPoolExecutor(1) as pool:
        try:
            with TestClient(app) as client:
                adapter = app.state.v2_async_adapter
                if warehouse is not None:
                    adapter.engine.doris_adapter = warehouse
                url = "/api/v2/ask" + ("/async" if async_ else "")
                post = pool.submit(client.post, url, headers=headers, json=payload)
                assert gate.reached.wait(6)
                yield adapter
                started = time.monotonic()
            assert time.monotonic() - started < 1
            stats = app.state.v2_last_shutdown
            assert not stats["clean_drain"] and stats["still_running"] > 0
            response = post.result(2)
            if async_:
                assert response.status_code == 200
                sid = response.json()["submission_id"]
                row = adapter.store.get(sid)
                assert row["http_status"] == 503 and row["state"] == "done"
            else:
                assert response.status_code == 503
        finally:
            threading.settrace(previous)
            gate.finish()
    assert sessions(adapter) == 0
    assert not any(x.get("http_status") == 200 for x in adapter.audit_log.snapshot())
    if async_:
        assert adapter.store.get(sid) == row
        with TestClient(build()) as client:
            url = "/api/v2/result/" + sid
            for _ in range(2):
                assert client.get(url, headers=headers).status_code == 503
            assert client.get(url, headers={**headers, "X-Demo-Subject": "other"}).status_code == 403
            assert client.get(url, headers=MANAGER if headers == OPS else OPS).status_code == 403


@pytest.mark.parametrize("async_", [False, True])
@pytest.mark.parametrize("operation", ["connect", "query", "native"])
def test_mysql_before_native_call(setup_app, monkeypatch, operation, async_):
    import mysql.connector
    from mysql.connector import connection_cext as ce

    build, *_ = setup_app
    gate, calls = Barrier(), []
    warehouse = RealDorisWarehouseAdapter()
    warehouse._get_connection_factory()
    import commerce_runtime_readonly as readonly

    class Handle:
        def __init__(self, **kwargs):
            pass

        def connect(self, **kwargs):
            calls.append("connect")
            raise ConnectionError

        def query(self, *args, **kwargs):
            calls.append("query")
            raise ConnectionError

        def close(self):
            pass

    def connected(**kwargs):
        conn = ce.CMySQLConnection()
        conn._cmysql = Handle()
        conn.handle_unread_result = Mock()
        conn.cursor = lambda: Mock(execute=lambda sql: conn.cmd_query(sql))
        return conn

    if operation != "native":
        monkeypatch.setattr(ce._mysql_connector, "MySQL", Handle)
    if operation == "query":
        monkeypatch.setattr(mysql.connector, "connect", connected)

    def trace(frame, event, arg):
        if frame.f_globals.get("__name__") != ce.__name__:
            return
        if event == "line" and not gate.reached.is_set():
            line = linecache.getline(frame.f_code.co_filename, frame.f_lineno).strip()
            if line.startswith("self._cmysql." + ("query" if operation == "query" else "connect") + "("):
                gate.pause()
        return trace

    # For the real extension, count TCP accepts even if the driver never
    # finishes a handshake. No credentials or external database required.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(0.05)
        profile = dict(host="127.0.0.1", port=listener.getsockname()[1], user="", password="")
        monkeypatch.setattr(readonly, "load_profile", lambda *a, **kw: profile)
        done = threading.Event()

        def observe():
            while not done.is_set():
                try:
                    sock, _ = listener.accept()
                except TimeoutError:
                    continue
                calls.append("tcp")
                sock.close()

        peer = threading.Thread(target=observe)
        peer.start()
        try:
            with _paused_request(build, gate, trace, async_=async_, warehouse=warehouse):
                assert not calls
        finally:
            done.set()
            peer.join(2)
        assert not peer.is_alive()
    assert not calls


@pytest.mark.parametrize("async_", [False, True])
@pytest.mark.parametrize("point", ["connect", "headers", "body", "received"])
def test_retrieval_at_wire(setup_app, monkeypatch, point, async_):
    from services.m4_ragflow_transport import make_bounded_ragflow

    gate, received, accepted, headers = Barrier(), [], [], []
    peer_done = threading.Event()

    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            accepted.append(True)
            super().setup()

        def do_POST(self):
            headers.append(self.path)
            length = int(self.headers["Content-Length"])
            if len(self.rfile.read(length)) != length:
                return
            received.append(self.path)
            if point == "received":
                gate.reached.set()
                assert gate.release.wait(8)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"code":0,"data":{"chunks":[]}}')
            peer_done.set()

    def trace(frame, event, arg):
        if frame.f_code.co_name not in ("invoke", "_one"):
            return
        if event == "line" and not gate.reached.is_set():
            line = linecache.getline(frame.f_code.co_filename, frame.f_lineno).strip()
            fn = frame.f_locals.get("fn")
            if line.startswith("return next(") and isinstance(getattr(fn, "__self__", None), socket.socket):
                if fn.__name__ == "connect" and point == "connect":
                    gate.pause()
                if fn.__name__ == "send" and point in ("headers", "body"):
                    if frame.f_locals["args"][0].startswith(b"POST ") == (point == "headers"):
                        gate.pause()
            if line.startswith("return session.request(") and point != "received":
                gate.pause()
        return trace

    build, *_ = setup_app
    with HTTPServer(("127.0.0.1", 0), Endpoint) as server:
        listener = threading.Thread(target=server.serve_forever, args=(0.01,))
        listener.start()
        try:
            sdk = make_bounded_ragflow("local-only", f"http://127.0.0.1:{server.server_port}")
            reader = CommerceKnowledgeV2(KB514_NAMESPACE_DIR, rf=sdk)
            monkeypatch.setattr(RealRagflowKnowledgeAdapter, "_get_reader", lambda self: reader)
            payload = dict(PAYLOAD, query="请给出 M11 的计算公式。")
            with _paused_request(build, gate, trace, async_=async_, headers=MANAGER, payload=payload):
                assert bool(received) == (point == "received")
            if point == "received":
                assert peer_done.wait(3)
        finally:
            gate.release.set()
            server.shutdown()
            listener.join(3)
    assert received == (["/api/v1/retrieval"] if point == "received" else [])
    assert headers == (["/api/v1/retrieval"] if point in ("body", "received") else [])
    if point == "connect":
        assert not accepted


@pytest.mark.parametrize("point", ["callback", "publish"])
def test_visible_commit_before_notification(setup_app, point):
    build, _, plans, _ = setup_app
    app, gate = build(), Barrier()

    def trace(frame, event, arg):
        mod, name = frame.f_globals.get("__name__"), frame.f_code.co_name
        if event != "call" or gate.reached.is_set():
            return
        if point == "publish" and mod == "services.answer_v2.session_store" and name == "publish":
            gate.pause()
        if (
            point == "callback"
            and mod == "services.answer_v2.execution"
            and name == "<lambda>"
            and frame.f_back.f_code.co_name == "save"
            and not frame.f_locals["conn"].in_transaction
        ):
            gate.pause()

    def turns():
        with closing(sqlite3.connect(db, timeout=0.1)) as reader:
            return reader.execute("SELECT metric, turn_count FROM v2_sessions").fetchall()

    previous = threading.gettrace()
    threading.settrace(trace)
    with ThreadPoolExecutor(1) as pool:
        try:
            with TestClient(app) as client:
                adapter = app.state.v2_async_adapter
                db = adapter.engine.sessions.db_path
                job = pool.submit(client.post, "/api/v2/ask", json=PAYLOAD, headers=OPS)
                assert gate.reached.wait(6)
                assert turns() == [("M11", 1)]
            response = job.result(2)
            assert not app.state.v2_last_shutdown["clean_drain"]
        finally:
            threading.settrace(previous)
            gate.finish()
    assert not any(x.get("http_status") == 200 for x in adapter.audit_log.snapshot())
    assert adapter.audit_log._request_audit_failed.is_set()
    with TestClient(build()) as client:
        if response.status_code == 503:
            client.post("/api/v2/ask", json=PAYLOAD, headers=OPS)
        assert len(plans) == 1 and turns() == [("M11", 1)]
        assert response.status_code == 200 and response.json()["status"] == "answered"
        assert len(response.json()["rows"]) == 1
        again = client.post("/api/v2/ask", json=PAYLOAD, headers=OPS)
        assert again.status_code == 200 and len(plans) == 2 and turns() == [("M11", 2)]


def test_prior_identical_turn_is_not_proof_of_commit(setup_app, monkeypatch):
    build, _, plans, _ = setup_app
    gate = Barrier()
    with ThreadPoolExecutor(1) as pool:
        try:
            with TestClient(build()) as client:
                store = client.app.state.v2_engine.sessions
                assert client.post("/api/v2/ask", json=PAYLOAD, headers=OPS).status_code == 200
                connect = store._connect

                def paused(**kwargs):
                    conn = connect(**kwargs)
                    conn.set_trace_callback(lambda sql: gate.pause() if sql == "COMMIT" else None)
                    return conn

                monkeypatch.setattr(store, "_connect", paused)
                job = pool.submit(client.post, "/api/v2/ask", json=PAYLOAD, headers=OPS)
                assert gate.reached.wait(5)
            assert job.result(2).status_code == 503
        finally:
            gate.finish()
    with TestClient(build()) as client, closing(sqlite3.connect(store.db_path)) as db:
        assert db.execute("SELECT turn_count FROM v2_sessions").fetchall() == [(1,)]
        assert client.post("/api/v2/ask", json=PAYLOAD, headers=OPS).status_code == 200
        assert db.execute("SELECT turn_count FROM v2_sessions").fetchall() == [(2,)]
        assert len(plans) == 3
