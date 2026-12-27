"""Exercise cancellation where native code consumes a Python callback or call."""

from __future__ import annotations

import asyncio
import json
import linecache
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import anyio
import httpx
import pytest
from fastapi.testclient import TestClient

from tests.answer_v2.test_stage_c2_r5_fixes import (
    MANAGER,
    OPS,
    PAYLOAD,
    Barrier,
    _poll_v2_async,
    sessions,
    submit,
)
from tests.answer_v2.test_stage_c2_r5_fixes import c2_r4_env as c2_r4_env
from tests.answer_v2.test_stage_c2_r5_fixes import setup_app as setup_app


@pytest.mark.parametrize("point", ["save", "complete_if_pending", "create", "sync", "plan", "audit"])
def test_revoke_before_native_consumption(setup_app, point):
    build, dw, plans, _ = setup_app
    app = build()
    gate = Barrier()
    steps = []
    ids = []
    target = "save" if point == "sync" else point
    old_profile, old_trace = threading.getprofile(), threading.gettrace()

    def profile(frame, event, value):
        mod, name = frame.f_globals.get("__name__"), frame.f_code.co_name
        if mod == "services.answer_v2.adapters" and name == "create" and event == "call":
            ids.append(frame.f_locals["submission_id"])
        if (
            mod == "services.answer_v2.execution"
            and name == "<lambda>"
            and event == "return"
            and frame.f_back.f_code.co_name == target
            and frame.f_locals["conn"].in_transaction
        ):
            steps.append(bool(value))
            # The second COMMIT callback is the last in-transaction one on SQLite 3.41.
            if len(steps) == 2:
                gate.pause()

    def trace(frame, event, arg):
        if frame.f_code.co_name not in ("append", "call_if_active", "invoke"):
            return
        if event == "line" and not gate.reached.is_set():
            line = linecache.getline(frame.f_code.co_filename, frame.f_lineno).strip()
            fn = frame.f_locals.get("fn")
            if point == "plan" and fn is dw._execute_plan_fn and line.startswith(("return fn(", "return next(")):
                gate.pause()
            if point == "audit" and (
                (line.startswith("fh.write(") and frame.f_locals["rec"].get("http_status") == 200)
                or (line.startswith("return next(") and getattr(fn, "__name__", "") == "write")
            ):
                gate.pause()
        return trace

    async def cancel_request():
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1234))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            url = "/api/v2/ask" + ("/async" if point == "create" else "")
            job = asyncio.create_task(c.post(url, json=PAYLOAD, headers=OPS))
            assert await asyncio.to_thread(gate.reached.wait, 5)
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job

    threading.setprofile(profile)
    if point in ("plan", "audit"):
        threading.settrace(trace)
    try:
        with TestClient(app) as client:
            adapter = app.state.v2_async_adapter
            if point in ("create", "sync"):
                asyncio.run(cancel_request())
            else:
                assert submit(client) == ids[0]
                assert gate.reached.wait(5)
            start = time.monotonic()
        assert time.monotonic() - start < 0.6
        stats = app.state.v2_last_shutdown
        assert not stats["clean_drain"] and stats["still_running"] > 0
        row = adapter.store.get(ids[0]) if ids else None
        count = sessions(adapter)
        if point == "complete_if_pending":
            assert row["state"] == "pending" and stats["remaining_pending_db"] == 1
        if point == "audit":
            assert row["http_status"] == 200 and not stats["shutdown_audit_written"]
    finally:
        threading.settrace(old_trace)
        threading.setprofile(old_profile)
        gate.finish()
    if point == "plan":
        assert not plans
    assert sessions(adapter) == count == int(point in ("complete_if_pending", "audit"))
    if ids:
        assert adapter.store.get(ids[0]) == row
    if point == "create":
        assert row is None and not plans
    log = adapter.audit_log
    entries = [json.loads(line) for line in log._jsonl_path.read_text("utf8").splitlines()]
    assert entries == log.snapshot() and not any(r.get("http_status") == 200 for r in entries)
    with TestClient(build()) as client:
        a = client.app.state.v2_async_adapter
        assert a.recovered_on_startup == int(point == "complete_if_pending")
        assert sessions(a) == count
        if row:
            url = "/api/v2/result/" + ids[0]
            for _ in range(2):
                assert client.get(url, headers=OPS).status_code == (200 if point == "audit" else 503)
            assert client.get(url, headers=MANAGER).status_code == 403


@pytest.mark.parametrize("spare", [1, 0])
def test_lifespan_independent_of_request_capacity(setup_app, monkeypatch, spare):
    build, _, plans, _ = setup_app
    app = build()
    release, ready = threading.Event(), threading.Event()
    workers = set()

    async def capacity():
        return anyio.to_thread.current_default_thread_limiter().total_tokens

    with ThreadPoolExecutor(40) as pool:
        try:
            with TestClient(app) as client:
                assert client.portal.call(capacity) == 40
                count = 40 - spare
                engine = app.state.v2_engine
                execute = engine.execute

                def hold(**kwargs):
                    workers.add(threading.current_thread())
                    if len(workers) == count:
                        ready.set()
                    assert release.wait(8)
                    return execute(**kwargs)

                monkeypatch.setattr(engine, "execute", hold)
                jobs = [
                    pool.submit(client.post, "/api/v2/ask", headers=OPS, json=dict(PAYLOAD, thread_id=str(i)))
                    for i in range(count)
                ]
                assert ready.wait(6)
                timer = threading.Timer(1.25, release.set)
                timer.start()
                start = time.monotonic()
            assert time.monotonic() - start < 0.6 and not release.is_set()
            stats = app.state.v2_last_shutdown
            assert not stats["clean_drain"] and stats["sync_still_running"] == count
        finally:
            release.set()
            if ready.is_set():
                timer.cancel()
                timer.join()
        assert [j.result(3).status_code for j in jobs] == [503] * count
        for worker in workers:
            worker.join(3)
            assert not worker.is_alive()
        assert not plans


def test_poll_denial_audit_never_holds_loop_during_shutdown(setup_app, monkeypatch):
    build, _, _, _ = setup_app
    app = build()
    reached = threading.Event()
    with ThreadPoolExecutor(1) as pool:
        with TestClient(app) as client:
            sid = submit(client)
            assert _poll_v2_async(client, sid, OPS)[0] == 200
            a = app.state.v2_async_adapter
            log = a.audit_log
            append = log.append

            def record(rec, **kwargs):
                if rec.get("ownership_denied"):
                    reached.set()
                return append(rec, **kwargs)

            monkeypatch.setattr(log, "append", record)
            log._lock.acquire()
            timer = threading.Timer(1.3, log._lock.release)
            timer.start()
            job = pool.submit(client.get, "/api/v2/result/" + sid, headers=MANAGER)
            assert reached.wait(5)
            start = time.monotonic()
        try:
            assert time.monotonic() - start < 0.6
            assert job.result(2).status_code == 403
            stats = app.state.v2_last_shutdown
            assert not stats["clean_drain"] and not stats["shutdown_audit_written"]
        finally:
            timer.cancel()
            timer.join()
            if log._lock.locked():
                log._lock.release()
        assert a.store.get(sid)["http_status"] == 200
        assert [r.get("http_status") for r in log.snapshot()] == [200]
        assert [json.loads(s) for s in log._jsonl_path.read_text("utf8").splitlines()] == log.snapshot()


@pytest.mark.parametrize("async_", [False, True])
def test_manager_definition_language_and_value_boundary(setup_app, monkeypatch, async_):
    build, dw, plans, searches = setup_app
    with TestClient(build()) as client:
        engine = client.app.state.v2_engine

        def ask(query, tid="ctx"):
            url = "/api/v2/ask" + ("/async" if async_ else "")
            res = client.post(url, json={"thread_id": tid, "query": query}, headers=MANAGER)
            assert res.status_code == 200
            if async_:
                status, body = _poll_v2_async(client, res.json()["submission_id"], MANAGER)
                assert status == 200
                return body
            return res.json()

        for i, text in enumerate(
            (
                "请用一句话解释 M11 的定义。",
                "能告诉我 M11 的计算公式吗？",
                "M11 的公式是怎样的？",
                "M11 具体是怎么算的？",
                "M11 的分子和分母分别是什么？",
                "M11 的公式怎么写？",
                "能不能简要说明一下 M11 的定义？",
                "可以用一句话讲讲 M11 是怎样计算的吗？",
                "M11 的分子、分母各指什么？",
                "麻烦再说一下 M11 的公式如何写。",
            )
        ):
            body = ask(text, str(i))
            assert body["status"] == "answered" and not body["rows"] and len(body["evidence"]) == 1, text
        for text in (
            "请说明 M11 的定义。",
            "能再解释一下这个指标的计算公式吗？",
            "刚才说的这个指标怎么计算？",
            "能否简短解释一下它的定义？",
            "上面提到的这个指标的公式怎么写？",
        ):
            body = ask(text)
            assert body["status"] == "answered" and not body["rows"] and len(body["evidence"]) == 1, text
        assert not plans
        spies = []
        for obj, method in (
            (dw, "query_metric"),
            (engine.ragflow_adapter, "search"),
            (engine.nlu_llm, "classify"),
            (engine.v1_backend, "delegate_sync"),
            (engine.v1_backend, "delegate_async"),
            (engine.sessions, "save"),
        ):
            if obj is not None:
                spy = Mock(side_effect=AssertionError(method))
                monkeypatch.setattr(obj, method, spy)
                spies.append(spy)
        for text in (
            "能告诉我 M11 的计算公式和本月占比吗？",
            "M11 分子和分母分别是多少？",
            "刚才说的这个指标怎么计算？再给出实际金额。",
            "能再解释一下这个指标的计算公式和全站占比吗？",
            "它的分母是多少？",
            "给我 M11 的分子和分母。",
            "能告诉我它的定义，并给出同期销售额吗？",
            "能不能简要说明 M11 的定义，顺便列出 M02 订单数？",
            "这个月的呢？",
        ):
            body = ask(text)
            assert body["status"] == "denied" and not body["rows"] and not body["evidence"], text
            for spy in spies:
                spy.assert_not_called()
