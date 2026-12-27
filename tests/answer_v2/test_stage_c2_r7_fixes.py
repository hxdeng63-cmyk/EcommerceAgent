"""Observe shutdown at the actual downstream operation and at HTTP handoff."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient

from services.answer_v2.auth import Principal
from services.answer_v2.execution import Cancellation, RequestAborted, current_abort
from services.answer_v2.nlu_llm import BoundedNluLlmClient
from services.answer_v2.providers.doris_provider import RealDorisWarehouseAdapter
from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter
from services.answer_v2.providers.v1_delegate import HttpLoopbackV1Delegate
from services.commerce_bundle_runtime import KB514_NAMESPACE_DIR
from services.commerce_knowledge_v2 import CommerceKnowledgeV2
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


@pytest.mark.parametrize("point", ["factory", "cursor", "execute", "fetch", "retrieve", "post", "alternate"])
def test_no_new_io_after_seal(setup_app, monkeypatch, point):
    build, _, _, _ = setup_app
    app = build()
    gate = Barrier()
    calls = []

    class Connection:
        description = ()

        def cursor(self):
            calls.append("cursor")
            if point == "execute":
                gate.pause()
            return self

        def execute(self, *args):
            calls.append("execute")
            if point == "fetch":
                gate.pause()

        def fetchall(self):
            calls.append("fetch")
            return []

        def close(self):
            calls.append("close")

        def retrieve(self, **kwargs):
            calls.append("retrieve")
            if point == "post":
                gate.pause()
                self.post()
            return []

        def post(self):
            calls.append("post")

    def connect():
        calls.append("factory")
        if point == "cursor":
            gate.pause()
        return Connection()

    def alternate(plan, *, connection_factory):
        gate.pause()
        connection_factory().close()
        return {}

    try:
        with TestClient(app) as client:
            a = app.state.v2_async_adapter
            a.engine.doris_adapter = RealDorisWarehouseAdapter(
                connection_factory=connect, execute_plan_fn=alternate if point == "alternate" else None
            )
            if point == "factory":
                from services.commerce_metric_expansion import query20

                dispatch = query20._dispatch

                def paused(*args, **kwargs):
                    gate.pause()
                    return dispatch(*args, **kwargs)

                monkeypatch.setattr(query20, "_dispatch", paused)
            if point in ("retrieve", "post"):
                reader = CommerceKnowledgeV2(KB514_NAMESPACE_DIR, rf=Connection())
                docs = reader._doc_ids_for

                def before_retrieve(kind):
                    gate.pause()
                    return docs(kind)

                if point == "retrieve":
                    monkeypatch.setattr(reader, "_doc_ids_for", before_retrieve)
                a.engine.ragflow_adapter = RealRagflowKnowledgeAdapter(kb_reader_factory=lambda: reader)
                sid = client.post(
                    "/api/v2/ask/async", headers=MANAGER, json=dict(PAYLOAD, query="请给出 M11 的计算公式。")
                ).json()["submission_id"]
            else:
                sid = submit(client)
            assert gate.reached.wait(5)
            before = calls[:]
        assert a.store.get(sid)["http_status"] == 503
        assert not app.state.v2_last_shutdown["clean_drain"]
    finally:
        gate.finish()
    assert calls == before + (["close"] if "factory" in before else [])
    assert sessions(a) == 0
    with TestClient(build()) as client:
        owner = MANAGER if point in ("retrieve", "post") else OPS
        assert client.get("/api/v2/result/" + sid, headers=owner).status_code == 503


@pytest.mark.parametrize(
    "point", ["_run_sync_task", "_create_and_dispatch", "grant_permit", "append", "save", "commit"]
)
def test_committed_receipt_survives_waiter_shutdown(setup_app, point):
    build, _, plans, _ = setup_app
    app = build()
    gate = Barrier()
    written = threading.Event()
    async_ = point in ("_create_and_dispatch", "grant_permit")

    def profile(frame, event, value):
        if event != "return":
            return
        name = frame.f_code.co_name
        mod = frame.f_globals.get("__name__")
        if (
            point == "commit"
            and name == "<lambda>"
            and mod == "services.answer_v2.execution"
            and frame.f_back.f_code.co_name == "save"
            and not frame.f_locals["conn"].in_transaction
        ):
            gate.pause()
        if not value:
            return
        if mod == "services.answer_v2.adapters" and name == "append":
            if frame.f_locals["rec"].get("http_status") != 200:
                return
            written.set()
        if name == point and mod == "services.answer_v2." + ("session_store" if point == "save" else "adapters"):
            gate.pause()

    prev = threading.getprofile()
    threading.setprofile(profile)
    with ThreadPoolExecutor(1) as pool:
        try:
            with TestClient(app) as client:
                a = app.state.v2_async_adapter
                url = "/api/v2/ask" + ("/async" if async_ else "")
                job = pool.submit(client.post, url, json=PAYLOAD, headers=OPS)
                assert gate.reached.wait(5)
                if point not in ("save", "commit"):
                    assert written.wait(5)
                assert sessions(a) == 1
            response = job.result(2)
            assert not app.state.v2_last_shutdown["clean_drain"]
        finally:
            threading.setprofile(prev)
            gate.finish()
    assert response.status_code == 200 and len(plans) == 1 and sessions(a) == 1
    records = [r for r in a.audit_log.snapshot() if r.get("http_status")]
    if point not in ("save", "commit"):
        assert [r["http_status"] for r in records] == [200]
    else:
        assert not records
    if async_:
        sid = response.json()["submission_id"]
        assert records[0]["submission_id"] == sid
        with TestClient(build()) as client:
            assert _poll_v2_async(client, sid, OPS)[1]["status"] == "answered"
            for other in (MANAGER, dict(OPS, **{"X-Demo-Subject": "other"})):
                assert client.get("/api/v2/result/" + sid, headers=other).status_code == 403
    else:
        assert response.json()["status"] == "answered"


@pytest.mark.parametrize("async_", [False, True])
def test_audit_failure_visible_even_if_workers_drained(setup_app, monkeypatch, async_):
    build, _, _, _ = setup_app
    app = build()
    with TestClient(app) as client:
        a = app.state.v2_async_adapter
        path = a.audit_log._jsonl_path
        failed = threading.Event()
        append = a.audit_log.append

        def observe(record, **kwargs):
            ok = append(record, **kwargs)
            if not ok:
                failed.set()
            return ok

        monkeypatch.setattr(a.audit_log, "append", observe)
        path.mkdir()
        if async_:
            sid = submit(client)
            assert _poll_v2_async(client, sid, OPS)[1]["status"] == "answered"
        else:
            assert client.post("/api/v2/ask", headers=OPS, json=PAYLOAD).json()["status"] == "answered"
        assert failed.wait(3)
        path.rmdir()
    stats = app.state.v2_last_shutdown
    assert stats["still_running"] == 0 and stats["shutdown_audit_written"]
    assert stats["request_audit_failed"] and not stats["clean_drain"]
    assert json.loads(path.read_text("utf8"))["request_audit_failed"]


@pytest.mark.parametrize("async_", [False, True])
def test_manager_definition_variations_and_residual_value_requests(setup_app, monkeypatch, async_):
    build, dw, plans, searches = setup_app
    with TestClient(build()) as client:
        engine = client.app.state.v2_engine

        def ask(q):
            url = "/api/v2/ask" + ("/async" if async_ else "")
            res = client.post(url, headers=MANAGER, json=dict(PAYLOAD, query=q))
            assert res.status_code == 200
            if async_:
                status, body = _poll_v2_async(client, res.json()["submission_id"], MANAGER)
                assert status == 200
                return body
            return res.json()

        for q in (
            "请给我 M11 的定义。",
            "请告诉我 M11 是什么意思？",
            "能否给我 M11 的计算公式？",
            "M11 的定义是啥？",
            "请问 M11 指的是什么？",
            "请问 M11 的计算方法是什么？",
            "能再讲一遍 M11 的计算公式吗？",
            "刚提到的指标如何计算？",
            "M11 的计算方式是啥？",
            "麻烦给我讲讲 M11 的含义。",
            "刚刚说的指标是啥意思？",
            "能否再说一遍它的算法？",
            "这个指标代表什么？",
            "请解释一下该指标的计算规则。",
            "它的分子与分母各自表示什么意思？",
            "我想了解 M11 是什么？",
            "请问 M11 的意义是什么？",
            "这个指标怎么理解？",
        ):
            body = ask(q)
            assert body["status"] == "answered" and not body["rows"] and len(body["evidence"]) == 1, q
            assert "类别商品金额 / 全平台商品金额" in body["answer"]
        assert not plans and len(searches) == 18
        spies = []
        for obj, name in (
            (dw, "query_metric"),
            (engine.ragflow_adapter, "search"),
            (engine.nlu_llm, "classify"),
            (engine.v1_backend, "delegate_sync"),
            (engine.v1_backend, "delegate_async"),
            (engine.sessions, "save"),
        ):
            if obj is not None:
                spy = Mock(side_effect=AssertionError(name))
                monkeypatch.setattr(obj, name, spy)
                spies.append(spy)
        for q in (
            "请给我 M11 的定义和实际值。",
            "M11 的分母是啥数？",
            "请给我 M11 的计算方式及本月金额。",
            "刚刚说的指标占几成？",
            "能再说一遍它的公式和上月占比吗？",
            "它代表什么，分母是多少？",
            "给我这个指标和 M02 的定义。",
            "请给我它的分子与分母。",
            "请告诉我 M11 是什么意思，再算一下。",
            "刚提到的指标如何计算，七月呢？",
            "它的定义和同期实际表现。",
            "给我 M11 的计算公式和金额。",
        ):
            body = ask(q)
            assert body["status"] == "denied" and not body["rows"] and not body["evidence"], q
            assert "权限" in body["answer"]
            for spy in spies:
                spy.assert_not_called()


def test_shutdown_during_signed_profile_check_blocks_driver(monkeypatch):
    import mysql.connector

    factory = RealDorisWarehouseAdapter()._get_connection_factory()
    import commerce_runtime_readonly as readonly

    stop = Cancellation(lambda: False)
    driver = Mock(side_effect=AssertionError("late connection"))

    def profile(*args, **kwargs):
        stop.cancel()
        return dict(host="invalid", port=1, user="", password="")

    monkeypatch.setattr(readonly, "load_profile", profile)
    monkeypatch.setattr(mysql.connector, "connect", driver)
    token = current_abort.set(stop)
    try:
        with pytest.raises(readonly.ReadonlyRefused):
            factory()
        driver.assert_not_called()
    finally:
        current_abort.reset(token)


def test_cancel_after_driver_execute_before_command(monkeypatch):
    import mysql.connector

    factory = RealDorisWarehouseAdapter()._get_connection_factory()
    import commerce_runtime_readonly as readonly

    stop = Cancellation(lambda: False)
    command = Mock()

    class Driver:
        cmd_query = command

        def execute(self):
            stop.cancel()
            self.cmd_query()

    monkeypatch.setattr(readonly, "load_profile", lambda *a, **kw: dict(host="invalid", port=1, user="", password=""))
    monkeypatch.setattr(mysql.connector, "connect", lambda **kw: Driver())
    token = current_abort.set(stop)
    try:
        with pytest.raises(RequestAborted):
            factory().execute()
        command.assert_not_called()
    finally:
        current_abort.reset(token)


def test_cancelled_nlu_and_v1_stop_before_next_send(monkeypatch):
    stop = Cancellation(lambda: False)
    client = MagicMock()
    client.__enter__.return_value = client
    monkeypatch.setattr("httpx.Client", Mock(return_value=client))
    principal = Principal("caller", "analyst", frozenset(), "dev_demo_header")
    accepted = dict(
        status="accepted", submission_ref="sub_" + "a" * 24, thread_id="t", conversation_id="conv_" + "b" * 32
    )
    client.post.return_value.status_code = 200
    client.post.return_value.json.return_value = accepted

    def poll(url):
        stop.cancel()
        return Mock(status_code=200, json=lambda: {**accepted, "status": "pending"})

    client.get.side_effect = poll
    token = current_abort.set(stop)
    try:
        delegate = HttpLoopbackV1Delegate("http://127.0.0.1:1")
        result = delegate.delegate_async(principal=principal, scoped_thread_id="t", query="test", timeout_s=5)
        assert not result.ok
        client.get.assert_called_once()
        client.post.assert_called_once()
        model = BoundedNluLlmClient(post_fn=Mock())
        with pytest.raises(RequestAborted):
            model._bounded_http_call(base_url="", model="", api_key="", messages=[])
        model._post_fn.assert_not_called()
    finally:
        current_abort.reset(token)
