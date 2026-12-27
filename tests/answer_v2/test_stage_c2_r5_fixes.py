"""Deterministic barriers at the submission, provider and SQLite ownership boundaries."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
import time
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from api import unified_ui_app
from services.answer_v2.adapters import _SubmissionHandle
from tests.answer_v2.test_stage_c2_integration import (
    METRIC_M01_Q,
    METRIC_M11_OPS_Q,
    _make_fake_doris,
    _poll_v2_async,
)
from tests.answer_v2.test_stage_c2_r4_fixes import _make_m11_spy_kb
from tests.answer_v2.test_stage_c2_r4_fixes import c2_r4_env as c2_r4_env

OPS = {"X-Demo-Role": "ops", "X-Demo-Subject": "r5"}
MANAGER = {"X-Demo-Role": "manager", "X-Demo-Subject": "r5"}
PAYLOAD = {"thread_id": "r5", "query": METRIC_M11_OPS_Q}


@pytest.fixture
def setup_app(c2_r4_env):
    conv, rt = c2_r4_env
    dw, plans = _make_fake_doris()
    kb, searches = _make_m11_spy_kb()

    def build():
        return unified_ui_app.create_ui_app(
            conversations_root=conv,
            runtime_dir=rt,
            model_name="glm-5.4",
            v2_options={
                "doris_adapter": dw,
                "ragflow_adapter": kb,
                "enable_nlu_llm": False,
                "enable_v1_l3_llm": False,
                "shutdown_wait_timeout_s": 0.10,
            },
        )

    return build, dw, plans, searches


class Barrier:
    def __init__(self):
        self.reached = threading.Event()
        self.release = threading.Event()
        self.worker = None

    def pause(self):
        self.worker = threading.current_thread()
        self.reached.set()
        assert self.release.wait(8)

    def finish(self):
        self.release.set()
        if self.worker:
            self.worker.join(5)
            assert not self.worker.is_alive()


def submit(client):
    return client.post("/api/v2/ask/async", json=PAYLOAD, headers=OPS).json()["submission_id"]


def sessions(adapter):
    with sqlite3.connect(adapter.engine.sessions.db_path) as db:
        return db.execute("SELECT COUNT(*) FROM v2_sessions").fetchone()[0]


@pytest.mark.parametrize("point", ["session", "result", "audit", "provider"])
def test_shutdown_at_side_effect_boundary(setup_app, monkeypatch, point):
    build, dw, plans, _ = setup_app
    gate = Barrier()
    app = build()
    try:
        with TestClient(app) as client:
            a = app.state.v2_async_adapter
            if point in ("session", "result"):
                store = a.engine.sessions if point == "session" else a.store
                connect = store._connect

                def guarded(*args, **kwargs):
                    conn = connect(*args, **kwargs)
                    target = point == "session"

                    def trace(sql):
                        nonlocal target
                        if sql.lstrip().startswith("UPDATE") and "http_status=200" in sql:
                            target = True
                        if target and sql == "COMMIT":
                            gate.pause()

                    conn.set_trace_callback(trace)
                    return conn

                monkeypatch.setattr(store, "_connect", guarded)
            elif point == "audit":
                append = a.audit_log.append

                def audit(rec, **kwargs):
                    if rec.get("http_status") == 200:
                        gate.pause()
                    return append(rec, **kwargs)

                monkeypatch.setattr(a.audit_log, "append", audit)
            else:
                query = dw.query_metric

                def lookup(_self):
                    gate.pause()
                    return query

                monkeypatch.setattr(type(dw), "query_metric", property(lookup))

            sid = submit(client)
            assert gate.reached.wait(5)
            if point == "result":
                assert a.store.get(sid)["state"] == "pending"
            if point == "session":
                assert sessions(a) == 0
            start = time.monotonic()
        assert time.monotonic() - start < 0.6
        stats = app.state.v2_last_shutdown
        assert not stats["clean_drain"] and stats["still_running"] >= 1
        if point == "result":
            assert not stats["db_cleanup_ok"] and stats["remaining_pending_db"] == 1
    finally:
        gate.finish()

    assert not any(r.get("http_status") == 200 for r in a.audit_log.snapshot())
    if point == "provider":
        assert not plans
    if point in ("session", "provider"):
        assert sessions(a) == 0
    if point == "result":
        assert a.store.get(sid)["state"] == "pending"
    with TestClient(build()) as client:
        if point == "result":
            assert client.app.state.v2_async_adapter.recovered_on_startup == 1
        status, _ = _poll_v2_async(client, sid, OPS)
        assert status == (200 if point == "audit" else 503)
        assert client.get("/api/v2/result/" + sid, headers=MANAGER).status_code == 403


@pytest.mark.parametrize("point", ["registration", "worker"])
def test_cancellation_before_handoff_tracks_even_unreturned_future(setup_app, monkeypatch, point):
    build, _, plans, _ = setup_app
    app = build()
    gate = Barrier()
    cancelled = threading.Event()
    try:
        with TestClient(app):
            a = app.state.v2_async_adapter
            if point == "registration":

                class Index(dict):
                    def __setitem__(self, key, value):
                        gate.pause()
                        super().__setitem__(key, value)

                monkeypatch.setattr(a, "_active_futures", Index())
            else:
                wait = _SubmissionHandle.wait_for_permit
                enqueue = a._executor.submit

                def parked(self, closing):
                    gate.pause()
                    return wait(self, closing)

                def submit_and_fail(*args):
                    enqueue(*args)
                    assert cancelled.wait(5)
                    raise RuntimeError("executor failed after enqueue")

                monkeypatch.setattr(_SubmissionHandle, "wait_for_permit", parked)
                monkeypatch.setattr(a._executor, "submit", submit_and_fail)

            async def cancel():
                transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
                    job = asyncio.create_task(c.post("/api/v2/ask/async", json=PAYLOAD, headers=OPS))
                    assert await asyncio.to_thread(gate.reached.wait, 5)
                    handle = next(iter(a._inflight_submits.values()))
                    job.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await job
                    cancelled.set()
                    if point == "registration":
                        assert not handle.permit_event.is_set() or handle.cancel_event.is_set()
                    else:
                        assert await asyncio.to_thread(handle.submit_done.wait, 5)
                    return handle.submission_id

            sid = asyncio.run(cancel())
            start = time.monotonic()
        assert time.monotonic() - start < 0.6
        stats = app.state.v2_last_shutdown
        assert stats["still_running"] >= 1 and not stats["clean_drain"]
    finally:
        cancelled.set()
        gate.finish()
    assert not plans and sessions(a) == 0
    assert a.store.get(sid)["http_status"] == 503


def test_sync_cancel_after_sql_authorization(setup_app, monkeypatch):
    build, _, _, _ = setup_app
    gate = Barrier()
    app = build()
    try:
        with TestClient(app):
            a = app.state.v2_sync_adapter
            connect = a.engine.sessions._connect

            def guarded(*args, **kwargs):
                conn = connect(*args, **kwargs)
                conn.set_trace_callback(lambda sql: gate.pause() if sql == "COMMIT" else None)
                return conn

            monkeypatch.setattr(a.engine.sessions, "_connect", guarded)

            async def cancel():
                transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
                    job = asyncio.create_task(c.post("/api/v2/ask", json=PAYLOAD, headers=OPS))
                    assert await asyncio.to_thread(gate.reached.wait, 5)
                    job.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await job

            asyncio.run(cancel())
            assert sessions(a) == 0
        assert app.state.v2_last_shutdown["sync_still_running"] == 1
    finally:
        gate.finish()
    assert sessions(a) == 0


def test_handoff_requires_both_indexes_and_survives_submitter_exit(setup_app, monkeypatch):
    build, _, plans, _ = setup_app
    with TestClient(build()) as client:
        a = client.app.state.v2_async_adapter
        original = _SubmissionHandle.grant_permit
        observed = []

        def grant(handle, future, closing):
            sid = handle.submission_id
            observed.append((a._active_handles.get(sid) is handle, a._active_futures.get(sid, (None,))[0] is future))
            return original(handle, future, closing)

        monkeypatch.setattr(_SubmissionHandle, "grant_permit", grant)
        sid = submit(client)
        assert _poll_v2_async(client, sid, OPS)[0] == 200
        assert observed == [(True, True)] and len(plans) == 1


def test_lifespan_releases_submit_waiter_while_index_is_stalled(setup_app, monkeypatch):
    build, _, plans, _ = setup_app
    app = build()
    gate = Barrier()
    statuses = []

    class Index(dict):
        def __setitem__(self, key, value):
            gate.pause()
            super().__setitem__(key, value)

    with TestClient(app) as client:
        a = app.state.v2_async_adapter
        monkeypatch.setattr(a, "_active_futures", Index())

        def post():
            statuses.append(client.post("/api/v2/ask/async", json=PAYLOAD, headers=OPS).status_code)

        poster = threading.Thread(target=post)
        poster.start()
        assert gate.reached.wait(5)
        sid = next(iter(a._inflight_submits))
        timer = threading.Timer(1.5, gate.release.set)
        timer.start()
        start = time.monotonic()
    try:
        assert time.monotonic() - start < 0.6
        assert not app.state.v2_last_shutdown["clean_drain"]
        assert a.store.get(sid)["http_status"] == 503
    finally:
        timer.cancel()
        timer.join()
        gate.finish()
        poster.join(5)
    assert statuses == [503] and not plans


@pytest.mark.parametrize("lock", ["_futures_lock", "audit"])
def test_one_shutdown_budget_even_under_lock(setup_app, lock):
    build, _, _, _ = setup_app
    app = build()
    with TestClient(app):
        a = app.state.v2_async_adapter
        held = a.audit_log._lock if lock == "audit" else a._futures_lock
        held.acquire()
        timer = threading.Timer(1.5, held.release)
        timer.start()
        try:
            start = time.monotonic()
            stats = a.shutdown(wait_timeout_s=0.10)
            assert time.monotonic() - start < 0.6
            assert not stats["clean_drain"]
        finally:
            timer.cancel()
            timer.join()
            if held.locked():
                held.release()


@pytest.mark.parametrize("async_", [False, True])
def test_m11_mixed_followups_never_enter_providers(setup_app, monkeypatch, async_):
    build, dw, plans, searches = setup_app
    with TestClient(build()) as client:
        engine = client.app.state.v2_async_adapter.engine

        def ask(query):
            url = "/api/v2/ask" + ("/async" if async_ else "")
            res = client.post(url, json={"thread_id": "ctx", "query": query}, headers=MANAGER)
            assert res.status_code == 200
            if async_:
                status, body = _poll_v2_async(client, res.json()["submission_id"], MANAGER)
                assert status == 200
                return body
            return res.json()

        assert ask(METRIC_M01_Q)["status"] == "answered"
        assert ask("请说明 M11 的定义。")["status"] == "answered"
        plans.clear()
        searches.clear()
        with monkeypatch.context() as patch:
            spies = []
            for obj, method in (
                (dw, "query_metric"),
                (engine.ragflow_adapter, "search"),
                (engine.v1_backend, "delegate_sync"),
                (engine.v1_backend, "delegate_async"),
                (engine.nlu_llm, "classify"),
                (engine.sessions, "save"),
            ):
                if obj is not None:
                    spy = Mock(side_effect=AssertionError(method))
                    patch.setattr(obj, method, spy)
                    spies.append(spy)
            for text in (
                "请解释这个指标的公式，还要看全站占比。",
                "这个指标的计算公式和全站占比。",
                "请解释这个指标的计算公式，再告诉我占全站的比例。",
                "请解释这个指标的公式，还要看占全站的比重。",
                "这个指标的实际值是多少？同时给出同期 M02 订单数。",
                "该项的计算公式，顺便给出全站的比例。",
                "这项占了全站几成？",
                "刚才那个的金额和 M01 销售额呢？",
                "公式和占全店的比重呢？",
                "请给出 M11 的计算公式及占全店的比重。",
                "上一个指标的比率以及全站有效订单数呢？",
                "请解释 M11 的计算公式，再给出品类销售额。",
                "该项定义和品类占全站的比重呢？",
            ):
                body = ask(text)
                assert body["status"] == "denied" and not body["rows"] and not body["evidence"], text
                for spy in spies:
                    spy.assert_not_called()
        assert not plans and not searches
        for text in ("请解释这个指标的计算公式。", "该项如何计算？", "请说明这项的定义。"):
            body = ask(text)
            assert body["status"] == "answered" and len(body["evidence"]) == 1 and not body["rows"]
        assert ask("2018年7月 M02 有效订单数是多少？")["status"] == "answered"
        assert [p["metric_code"] for p in plans] == ["M02"]
