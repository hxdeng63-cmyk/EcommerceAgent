"""Run the repository's native V1 session, guard, task store and UI projection offline."""

import json
import socket
import time
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.answer_v2.providers.v1_delegate import HttpLoopbackV1Delegate
from tests.answer_v2.test_fix_r1_review import _patch_v1_http, _principal
from tests.answer_v2.test_fix_r2 import REVIEW, both
from tests.answer_v2.test_stage_c1_real_adapters import _build_spy_stack, _SpyTracker


@pytest.fixture
def stack(tmp_path):
    spy = _SpyTracker()
    app, _ = _build_spy_stack(str(tmp_path), spy)
    with TestClient(app) as client:
        yield client, spy


@pytest.fixture
def native(tmp_path, monkeypatch, stack):
    import commerce_bundle_runtime

    from api import unified_router as router
    from api import unified_ui_router as ui
    from services.unified_runtime import UnifiedRuntime

    client, spy = stack
    original_connect = socket.socket.connect

    def offline(sock, address):
        if isinstance(address, tuple) and address[0] not in {"::1", "127.0.0.1"}:
            raise AssertionError("non-local network access")
        return original_connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", offline)
    rt = UnifiedRuntime(tmp_path / "conversations", tmp_path / "runtime")
    app = FastAPI()
    app.include_router(router.router)
    app.include_router(ui.ui_router)
    app.state.runtime = rt
    monkeypatch.setattr(router.router, "app_ref", app, raising=False)
    monkeypatch.setattr(ui, "_STATE", ui.UIState(rt))
    monkeypatch.setattr(ui.hub, "publish", lambda *a, **kw: None)
    monkeypatch.setattr(commerce_bundle_runtime, "resolve_turn_snapshot", lambda *a, **kw: None)
    monkeypatch.setenv("INTENT_L3_LLM_ENABLED", "0")
    backend = HttpLoopbackV1Delegate("http://127.0.0.1:1", qualitative_capability=False)
    client.app.state.v2_engine.v1_backend = backend
    probe = SimpleNamespace(
        runtime=rt,
        amounts={},
        backend=backend,
        client=client,
        spy=spy,
        numeric=True,
        receipts=[],
        calls=[],
        mutate=None,
        reports=[],
        change_history=None,
        turns=[],
    )

    def execute(space, task, question):
        assert space.tasks.transition(task, "running")
        report = {
            "task_id": task,
            "chain": "monthly_ops",
            "status": "complete_verified",
            "stats": {},
            "review_summary": "评论反映包装破损。",
        }
        if probe.numeric:
            report["stats"]["monthly"] = {
                "executions": [
                    {
                        "columns": ["ym", "revenue"],
                        "rows": [["2018-06", probe.amounts.get(question, "123.45")]],
                        "sql_sha256": "a" * 64,
                    }
                ],
                "fixed_params": {"a": "2018-06"},
            }
        path = space.output_root / task / "report.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report), encoding="utf8")
        probe.reports.append(report)
        assert space.tasks.transition(task, "succeeded", result_ref=str(path), chain="monthly_ops")

    monkeypatch.setattr(rt.dispatcher, "enqueue", execute)
    finalize = ui._finalize_submission

    def capture(state, runtime, sub, out, since, stop):
        probe.turns.append(out)
        finalize(state, runtime, sub, out, since, stop)

    monkeypatch.setattr(ui, "_finalize_submission", capture)
    with TestClient(app) as local:

        def forward(request):
            path = request.url.path
            probe.calls.append(path)
            response = local.request(request.method, path, content=request.content)
            # The FileResponse is hash-bound. Re-encoding JSON here changes its bytes.
            if path.endswith("/artifacts/report.json"):
                return httpx.Response(response.status_code, content=response.content)
            data = response.json()
            if path.endswith("/ask") or data.get("status") == "resolved":
                probe.receipts.append(data)
                if probe.mutate:
                    probe.mutate(data)
            if path.endswith("/history") and probe.change_history:
                probe.change_history(data)
            return httpx.Response(response.status_code, json=data)

        with _patch_v1_http(forward):
            yield probe
    rt.shutdown()


UNCHANGED = "评论里买家主要反馈哪些问题"


def api_pair(client, role, query, thread):
    headers = {"X-Demo-Subject": "one", "X-Demo-Role": role}
    body = {"query": query, "thread_id": thread}
    sync = client.post("/api/v2/ask", json=body, headers=headers)
    assert sync.status_code == 200
    ref = client.post("/api/v2/ask/async", json=body, headers=headers).json()["submission_id"]
    url = "/api/v2/result/" + ref
    for diff in [{"X-Demo-Subject": "two"}, {"X-Demo-Role": "manager" if role != "manager" else "analyst"}]:
        assert client.get(url, headers=headers | diff).status_code == 403
    for _ in range(500):
        poll = client.get(url, headers=headers).json()
        if poll.get("status") != "pending":
            return sync.json(), poll
        time.sleep(0.01)
    raise AssertionError("poll timed out")


def test_native_first_poll(native):
    result = native.backend.delegate_async(
        principal=_principal("analyst"), scoped_thread_id=uuid4().hex, query=UNCHANGED
    )
    data = native.receipts[-1]
    assert data["task_live"]["error_message_masked"] == "state=succeeded"
    assert result.ok and result.core_numbers


def test_native_reuse(native):
    args = dict(principal=_principal("analyst"), scoped_thread_id=uuid4().hex, query=UNCHANGED)
    first = native.backend.delegate_sync(**args)
    repeat = native.backend.delegate_sync(**args)
    original, current = native.receipts
    assert first.ok and first.core_numbers
    assert original["guard"]["verify"]["ok"] is current["guard"]["verify"]["ok"] is True
    assert current["outcome"] == "dedup_existing"
    assert current["owner_turn_id"] == original["turn_id"] != current["turn_id"]
    assert repeat.ok and repeat.core_numbers == first.core_numbers


def args():
    return dict(principal=_principal("analyst"), scoped_thread_id=uuid4().hex, query=UNCHANGED)


@pytest.mark.parametrize("first", ["sync", "async"])
def test_native_mixed_channels(native, first):
    req = args()
    for channel in [first, "sync", "async", "sync"]:
        result = getattr(native.backend, "delegate_" + channel)(**req)
        assert result.ok and result.core_numbers
    assert len(native.reports) == 1
    assert len({r["turn_id"] for r in native.receipts}) == 4
    for raw in native.turns:
        assert raw["guard"]["verify"] == {"ok": True, "problems": []}
    for view in native.receipts:
        if "submission_ref" in view:
            assert "guard" not in view and view["guard_status"] == "published"


def test_native_reject_unobserved_or_wrong_scope(native):
    req = args()
    assert native.backend.delegate_sync(**req).ok
    first = native.receipts[0]
    foreign = replace(req["principal"], subject_id="other")
    changed = native.backend.delegate_sync(**(req | {"principal": foreign}))
    assert (not changed.ok) or native.receipts[-1].get("task_id") != first["task_id"]
    assert not native.backend.delegate_sync(**(req | {"capability": "commerce"})).ok
    fresh = HttpLoopbackV1Delegate("http://127.0.0.1:1", qualitative_capability=False)
    assert not fresh.delegate_sync(**req).ok


@pytest.mark.parametrize(
    "change",
    [
        {"error_message_masked": "state=succeeded | detail=PRIVATE_SENTINEL"},
        {"error_message_masked": "state=failed"},
        {"error_code": "PRIVATE_SENTINEL"},
        {"report_sha256": "PRIVATE_SENTINEL"},
    ],
)
def test_failure_diagnostics_not_released(native, change):
    native.mutate = lambda data: data["task_live"].update(change)
    result = native.backend.delegate_async(**args())
    assert native.turns[-1]["guard"]["verify"]["ok"] is True
    assert not result.ok and "PRIVATE_SENTINEL" not in repr(result)
    assert not result.to_evidence_items()


def test_missing_sync_verify(native):
    native.mutate = lambda data: data["guard"].pop("verify")
    assert not native.backend.delegate_sync(**args()).ok


@pytest.mark.parametrize("role", ["ops", "manager", "analyst"])
def test_native_unavailable_before_dispatch(native, role):
    assert native.backend.qualitative_capability is False
    for question in [UNCHANGED, "用户评价原文"]:
        for item in api_pair(native.client, role, question, uuid4().hex):
            assert item["status"] == "fallback" and "评论" in item["answer"]
            assert not item["evidence"] and not item["rows"]
    for item in api_pair(native.client, role, "火星用品评论里买家吐槽什么？", uuid4().hex):
        assert item["status"] == "denied"
    assert not native.calls and not any(vars(native.spy).values())


@pytest.mark.parametrize("phrase", ["多少单", "多少笔订单"])
def test_order_count_span(stack, phrase):
    client, spy = stack
    for prefix in ["", "有"]:
        both(client, "analyst", "2018年7月" + prefix + phrase + "？")
    assert len(spy.doris_plans) == 4
    assert all(p["metric_code"] == "M02" and p["params"] == spy.doris_plans[0]["params"] for p in spy.doris_plans)


@pytest.mark.parametrize(
    "query",
    [
        "上个月有多少单",
        "2018年7月火星用品有多少单",
        "圣保罗州有多少单",
        "M11 art 和品类",
        "M11 art 以及类目",
        "M11 art and 品类",
        "M11 art 与 及 家居用品",
    ],
)
def test_incomplete_scope(stack, query):
    client, spy = stack
    assert all(x["status"] in {"clarify", "denied"} for x in both(client, "analyst", query))
    assert not any(vars(spy).values())


@pytest.mark.parametrize("query", [REVIEW, "买家吐槽什么"])
def test_native_async_intent_rewrite_is_not_original_scope(native, query):
    # The UI view echoes the input, while the session actually received a metric.
    result = native.backend.delegate_async(**(args() | {"query": query}))
    assert native.receipts[0]["query"] == query
    assert native.turns[0]["context"]["resolved_question"] == query + " M19"
    assert not result.ok and not result.v1_answer and not result.to_evidence_items()
