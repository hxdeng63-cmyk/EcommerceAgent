"""Persistent regression tests for Stage C2 Independent Review R1 findings.

Covers all 4 blocking/medium findings from C2_REVIEW_R1.md:
1. Late completion / slow retrieval / >8 queued race on shutdown:
   - Atomic pending -> done transitions prevent late workers from overwriting 503.
   - Late workers cannot append normal 200 audit entries or mutate session store after shutdown.
   - Reopening the same state directory preserves 503/error (never flips to 200/answered).
   - Shutdown rejects new submissions, cancels queued tasks, drains boundedly, and reports
     still_running accurately when undrained.
2. Cancellation / exception between AsyncSubmissionStore.create and worker dispatch + reopen:
   - Cancelling the ASGI task right after store.create commits never leaves permanent pending;
     same owner reads 503/error immediately and after reopen; cross-subject/role stays 403.
   - Exception during executor.submit compensates to done/503.
   - Process reopen recovers any stale pending rows from an unclean previous exit to done/503
     while preserving (subject_id, role, scope) ownership checks.
3. Optional v1_web_research pre-delegation RBAC gate:
   - ops and manager are denied BEFORE any V1 delegation (0 delegate_sync/async, 0 runtime.ask,
     0 _ask_research, 0 web_research_pack) on both sync and async channels.
   - analyst succeeds on both sync and async channels.
4. Consistent authentication on GET /api/v2/runtime/info:
   - Anonymous, unknown role, non-loopback demo header, and demo header under hmac_token all
     return HTTP 403 without leaking diagnostic fields (state_dir, ops_allowed_categories,
     model, auth_mode, doris_current_user, kb514_version).
   - Valid loopback demo role (ops/manager/analyst) and valid HMAC Bearer token return HTTP 200.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
import threading
import time
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from api import unified_app, unified_ui_app, unified_ui_router
from services.answer_v2.adapters import AsyncSubmissionStore, AsyncUnifiedV2Adapter
from services.answer_v2.auth import HmacTokenAuthProvider
from services.answer_v2.nlu_llm import BoundedNluLlmClient
from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter
from tests.answer_v2.test_stage_c2_integration import (
    _make_fake_doris,
    _make_fake_ragflow,
    _poll_v2_async,
)

PUBLIC_TREND_Q = "外部市场报告里巴西电商行业趋势如何？"
PUBLIC_FULLTEXT_Q = "请提供巴西电商外部市场报告全文"
M11_DEF_Q = "请解释 M11 品类销售贡献的定义和计算口径。"
DIAGNOSTIC_KEYS = (
    "state_dir",
    "ops_allowed_categories",
    "model",
    "auth_mode",
    "doris_current_user",
    "kb514_version",
)


@pytest.fixture
def c2_env(monkeypatch, tmp_path):
    monkeypatch.setattr(unified_app, "assert_port_free", lambda host, port: None)
    monkeypatch.setattr(unified_ui_router, "_STATE", None)
    monkeypatch.setattr(unified_ui_router.hub, "publish", lambda *a, **kw: None)
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")
    monkeypatch.setenv("INTENT_L3_LLM_ENABLED", "0")
    monkeypatch.delenv("COMMERCE_V2_OPS_ALLOWED_CATEGORIES", raising=False)
    monkeypatch.delenv("COMMERCE_V2_PUBLIC_SOURCE", raising=False)
    monkeypatch.delenv("COMMERCE_V2_AUTH_MODE", raising=False)
    monkeypatch.delenv("COMMERCE_V2_TOKEN_SECRET", raising=False)
    return tmp_path / "conversations", tmp_path / "runtime"


def _row_state(store: AsyncSubmissionStore, sub_id: str) -> tuple[str, int | None, str | None]:
    row = store.get(sub_id)
    assert row is not None
    res = json.loads(row["result_json"] or "{}")
    return row["state"], row["http_status"], res.get("status")


# ---------------------------------------------------------------------------
# Finding 1: Late worker / slow retrieval / >8 queued race on shutdown
# ---------------------------------------------------------------------------


def test_late_worker_cannot_overwrite_503_or_mutate_session_after_shutdown(c2_env, monkeypatch):
    import commerce_bundle_runtime
    from langchain_core.messages import AIMessage

    conv_root, rt_dir = c2_env
    monkeypatch.setenv("COMMERCE_V2_PUBLIC_SOURCE", "v1_web_research")
    monkeypatch.setattr(commerce_bundle_runtime, "resolve_turn_snapshot", lambda *a, **kw: None)

    entered = threading.Event()
    release = threading.Event()

    class _SlowResearchRunnable:
        def invoke(self, state, config=None):
            entered.set()
            assert release.wait(timeout=15.0)
            env = {
                "capability": "web_research_agent",
                "answer": "由于版权限制，无法提供完整外部市场报告全文。",
                "sources": [
                    {
                        "kind": "web",
                        "title": "Public Note",
                        "url": "https://example.invalid/note",
                        "published_date": "2026-01-01",
                    }
                ],
            }
            return {
                "messages": [AIMessage(content=json.dumps(env, ensure_ascii=False))],
                "research_pack": {"results": env["sources"]},
            }

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "shutdown_wait_timeout_s": 0.25,
        },
    )
    hdr = {"X-Demo-Role": "analyst", "X-Demo-Subject": "an-late"}
    with TestClient(app) as client:
        monkeypatch.setattr(app.state.runtime, "_research_runnable", lambda b, d: _SlowResearchRunnable())
        adapter = app.state.v2_async_adapter
        store = adapter.store
        audit = app.state.v2_audit_log
        sub_id = client.post(
            "/api/v2/ask/async",
            json={"query": PUBLIC_FULLTEXT_Q, "thread_id": "t-late"},
            headers=hdr,
        ).json()["submission_id"]
        assert entered.wait(timeout=5.0)
        assert _row_state(store, sub_id) == ("pending", None, None)
        # Exiting TestClient triggers bounded shutdown (0.25s) while worker is still blocked

    # Shutdown MUST record undrained worker accurately and persist 503/error
    last_shutdown = getattr(app.state, "v2_last_shutdown", None)
    assert isinstance(last_shutdown, dict)
    assert last_shutdown["still_running"] >= 1
    assert last_shutdown["clean_drain"] is False
    assert _row_state(store, sub_id) == ("done", 503, "error")

    # Release the late worker AFTER shutdown completed
    audit_count_at_exit = len(audit.snapshot())
    release.set()
    for _ in range(150):
        if not adapter._active_futures:
            break
        time.sleep(0.02)
    time.sleep(0.1)

    # Late worker MUST NOT overwrite 503 with 200/answered or append a normal 200 audit record
    assert _row_state(store, sub_id) == ("done", 503, "error")
    late_audits = audit.snapshot()[audit_count_at_exit:]
    assert not any(e.get("http_status") == 200 and e.get("submission_id") == sub_id for e in late_audits), (
        f"Late worker appended success audit after shutdown: {late_audits}"
    )

    # Late worker MUST NOT have mutated v2_sessions.sqlite after shutdown
    sess_db = rt_dir / "v2_state" / "v2_sessions.sqlite"
    conn = sqlite3.connect(str(sess_db))
    try:
        sess_rows = conn.execute("SELECT COUNT(*) FROM v2_sessions").fetchone()[0]
    finally:
        conn.close()
    assert sess_rows == 0, f"Late worker mutated session store after shutdown: {sess_rows}"

    # Reopen the same runtime_dir -> polling same submission_id MUST STILL return 503/error
    monkeypatch.setattr(unified_ui_router, "_STATE", None)
    app2 = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    with TestClient(app2) as client2:
        code, body = _poll_v2_async(client2, sub_id, hdr)
        assert code == 503 and body["status"] == "error"
        assert (
            client2.get(
                f"/api/v2/result/{sub_id}",
                headers={"X-Demo-Role": "analyst", "X-Demo-Subject": "other"},
            ).status_code
            == 403
        )


def test_slow_kb_ten_queued_submissions_drain_and_never_overwrite_503(c2_env, monkeypatch):
    conv_root, rt_dir = c2_env
    started = threading.Event()
    release = threading.Event()

    class _SlowKb:
        def capabilities(self) -> dict[str, Any]:
            return {"kb_version": "commerce-kb-514-v1", "entry_count": 53}

        def query(self, *a, **k):
            started.set()
            assert release.wait(timeout=15.0)
            raise TimeoutError("isolated-r2-sentinel")

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": RealRagflowKnowledgeAdapter(kb_reader_factory=_SlowKb),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "shutdown_wait_timeout_s": 0.3,
        },
    )
    hdr = {"X-Demo-Role": "ops", "X-Demo-Subject": "ops-drain"}
    ids: list[str] = []
    with TestClient(app) as client:
        adapter = app.state.v2_async_adapter
        store = adapter.store
        # Submit 10 requests (> 8 executor workers) so at least 2 are truly queued
        for _ in range(10):
            resp = client.post(
                "/api/v2/ask/async",
                json={"query": M11_DEF_Q, "thread_id": "slow-thr"},
                headers=hdr,
            )
            assert resp.status_code == 200
            ids.append(resp.json()["submission_id"])
        assert started.wait(timeout=5.0)
        assert client.get("/healthz").status_code == 200
        queued_before_shutdown = sum(not fut.running() for fut, _ in adapter._active_futures.values())
        assert queued_before_shutdown >= 2

    # At exit, ALL 10 rows MUST be done/503/error and zero sentinel leaked
    at_exit = [_row_state(store, i) for i in ids]
    assert at_exit == [("done", 503, "error")] * 10
    assert app.state.v2_last_shutdown["cancelled_queued"] >= 2
    assert app.state.v2_last_shutdown["clean_drain"] is False

    # Post-shutdown submit MUST be rejected with 503
    post_code, post_body = asyncio.run(
        adapter.submit_async(headers=hdr, payload={"query": M11_DEF_Q, "thread_id": "after-stop"})
    )
    assert post_code == 503 and post_body["status"] == "error"

    # Release slow KB -> NONE of the 10 rows may mutate from 503 to 200/error
    release.set()
    for _ in range(150):
        if not adapter._active_futures:
            break
        time.sleep(0.02)
    time.sleep(0.1)

    after_release = [_row_state(store, i) for i in ids]
    assert after_release == [("done", 503, "error")] * 10
    for i in ids:
        assert "isolated-r2-sentinel" not in str(store.get(i))


# ---------------------------------------------------------------------------
# Finding 2: Cancel between store.create and dispatch + submit error + reopen
# ---------------------------------------------------------------------------


def test_async_submit_cancel_after_store_create_never_leaves_pending(c2_env, monkeypatch):
    conv_root, rt_dir = c2_env
    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    hdr = {"X-Demo-Role": "analyst", "X-Demo-Subject": "an-cancel"}
    gate = threading.Event()
    release = threading.Event()
    captured_ids: list[str] = []
    worker_calls: list[str] = []

    def _watch(frame, event, arg):
        mod = frame.f_globals.get("__name__")
        name = frame.f_code.co_name
        if event == "call" and mod == "services.answer_v2.adapters" and name == "_run_worker":
            worker_calls.append(frame.f_locals.get("submission_id", ""))
        if event == "return" and mod == "services.answer_v2.adapters" and name == "create":
            captured_ids.append(frame.f_locals["submission_id"])
            gate.set()
            release.wait(timeout=5.0)

    async def _run_cancelled_submit():
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 7000))
        async with httpx.AsyncClient(transport=transport, base_url="http://test.invalid") as ac:
            job = asyncio.create_task(
                ac.post(
                    "/api/v2/ask/async",
                    json={"query": M11_DEF_Q, "thread_id": "t-cancel"},
                    headers=hdr,
                )
            )
            for _ in range(300):
                if gate.is_set():
                    break
                await asyncio.sleep(0.01)
            assert gate.is_set(), "Did not hit store.create return gate"
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job
            release.set()
            await asyncio.sleep(0.25)

    threading.setprofile(_watch)
    sys.setprofile(_watch)
    try:
        with TestClient(app) as client:
            adapter = app.state.v2_async_adapter
            asyncio.run(_run_cancelled_submit())
            assert len(captured_ids) == 1
            sid = captured_ids[0]
            assert not worker_calls, f"Cancelled submit unexpectedly ran worker: {worker_calls}"
            assert len(adapter._active_futures) == 0

            # Immediate read by owner MUST be 503/error (NOT 200/pending!)
            r_own = client.get(f"/api/v2/result/{sid}", headers=hdr)
            assert r_own.status_code == 503 and r_own.json()["status"] == "error"

            # Cross-subject and cross-role MUST STILL be 403
            assert (
                client.get(
                    f"/api/v2/result/{sid}",
                    headers={"X-Demo-Role": "analyst", "X-Demo-Subject": "other"},
                ).status_code
                == 403
            )
            assert (
                client.get(
                    f"/api/v2/result/{sid}",
                    headers={"X-Demo-Role": "ops", "X-Demo-Subject": "an-cancel"},
                ).status_code
                == 403
            )
    finally:
        threading.setprofile(None)
        sys.setprofile(None)

    assert adapter.store.get(sid)["state"] == "done"

    # Reopen the same runtime_dir -> MUST STILL be 503/error (never pending)
    monkeypatch.setattr(unified_ui_router, "_STATE", None)
    app2 = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    with TestClient(app2) as client2:
        r_reopen = client2.get(f"/api/v2/result/{sid}", headers=hdr)
        assert r_reopen.status_code == 503 and r_reopen.json()["status"] == "error"


def test_reopen_recovers_stale_pending_row_and_preserves_ownership(c2_env, monkeypatch):
    conv_root, rt_dir = c2_env
    # Simulate an unclean crash leaving a raw pending row in SQLite before startup
    v2_state = rt_dir / "v2_state"
    store = AsyncSubmissionStore(v2_state / "v2_async_submissions.sqlite")
    stale_id = "v2sub_" + "a" * 24
    store.create(
        submission_id=stale_id,
        owner_subject_id="ops-owner",
        owner_role="ops",
        owner_scope='["dev_demo_header",["bed_bath_table","housewares"]]',
        thread_id="t-stale",
        scenario="real",
        query=M11_DEF_Q,
        mapped_unified_endpoint="/api/unified/ask/async",
    )
    assert store.get(stale_id)["state"] == "pending"

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    with TestClient(app) as client:
        # Owner gets recovered 503/error (never permanent pending)
        r_own = client.get(
            f"/api/v2/result/{stale_id}",
            headers={"X-Demo-Role": "ops", "X-Demo-Subject": "ops-owner"},
        )
        assert r_own.status_code == 503 and r_own.json()["status"] == "error"

        # Wrong subject or role STILL gets 403
        assert (
            client.get(
                f"/api/v2/result/{stale_id}",
                headers={"X-Demo-Role": "ops", "X-Demo-Subject": "intruder"},
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v2/result/{stale_id}",
                headers={"X-Demo-Role": "analyst", "X-Demo-Subject": "ops-owner"},
            ).status_code
            == 403
        )


def test_executor_submit_exception_compensates_pending_row(c2_env, monkeypatch):
    conv_root, rt_dir = c2_env
    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    with TestClient(app) as client:
        adapter: AsyncUnifiedV2Adapter = app.state.v2_async_adapter
        monkeypatch.setattr(
            adapter._executor,
            "submit",
            lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("injected executor failure")),
        )
        resp = client.post(
            "/api/v2/ask/async",
            json={"query": M11_DEF_Q, "thread_id": "t-err"},
            headers={"X-Demo-Role": "analyst", "X-Demo-Subject": "an-err"},
        )
        assert resp.status_code == 503 and resp.json()["status"] == "error"
        conn = sqlite3.connect(str(rt_dir / "v2_state" / "v2_async_submissions.sqlite"))
        try:
            pending_cnt = conn.execute("SELECT COUNT(*) FROM v2_async_submissions WHERE state='pending'").fetchone()[0]
        finally:
            conn.close()
        assert pending_cnt == 0


# ---------------------------------------------------------------------------
# Finding 3: Optional v1_web_research pre-delegation RBAC gate (zero calls!)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("query", [PUBLIC_TREND_Q, PUBLIC_FULLTEXT_Q])
def test_v1_web_research_restricted_roles_zero_downstream_calls_both_channels(c2_env, monkeypatch, query):
    import commerce_bundle_runtime
    from langchain_core.messages import AIMessage

    conv_root, rt_dir = c2_env
    monkeypatch.setenv("COMMERCE_V2_PUBLIC_SOURCE", "v1_web_research")
    monkeypatch.setattr(commerce_bundle_runtime, "resolve_turn_snapshot", lambda *a, **kw: None)

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    calls: list[str] = []

    class _CountingResearchRunnable:
        def invoke(self, state, config=None):
            calls.append("research_runnable.invoke")
            env = {
                "capability": "web_research_agent",
                "answer": "巴西电商行业公开参考显示，家居类目处于温和增长态势。",
                "sources": [
                    {
                        "kind": "web",
                        "title": "Report",
                        "url": "https://example.invalid/r",
                        "published_date": "2026-01-01",
                    }
                ],
            }
            return {
                "messages": [AIMessage(content=json.dumps(env, ensure_ascii=False))],
                "research_pack": {"results": env["sources"]},
            }

    with TestClient(app) as client:
        delegate = app.state.v2_v1_delegate
        orig_sync = delegate.delegate_sync
        orig_async = delegate.delegate_async
        orig_ask = app.state.runtime.ask

        def _spy_sync(*a, **kw):
            calls.append("delegate_sync")
            return orig_sync(*a, **kw)

        def _spy_async(*a, **kw):
            calls.append("delegate_async")
            return orig_async(*a, **kw)

        def _spy_ask(*a, **kw):
            calls.append("runtime.ask")
            return orig_ask(*a, **kw)

        monkeypatch.setattr(delegate, "delegate_sync", _spy_sync)
        monkeypatch.setattr(delegate, "delegate_async", _spy_async)
        monkeypatch.setattr(app.state.runtime, "ask", _spy_ask)
        monkeypatch.setattr(app.state.runtime, "_research_runnable", lambda b, d: _CountingResearchRunnable())

        # Restricted roles (ops, manager): MUST be denied BEFORE delegation with ZERO calls!
        for role in ("ops", "manager"):
            hdr = {"X-Demo-Role": role, "X-Demo-Subject": f"u-{role}"}
            r_sync = client.post("/api/v2/ask", json={"query": query, "thread_id": f"ts-{role}"}, headers=hdr)
            assert r_sync.status_code == 200
            b_sync = r_sync.json()
            assert b_sync["status"] == "denied" and not b_sync["rows"] and not b_sync["evidence"]

            sub_id = client.post(
                "/api/v2/ask/async", json={"query": query, "thread_id": f"ta-{role}"}, headers=hdr
            ).json()["submission_id"]
            st_code, b_async = _poll_v2_async(client, sub_id, hdr)
            assert st_code == 200
            assert b_async["status"] == "denied" and not b_async["rows"] and not b_async["evidence"]

        assert calls == [], f"Restricted roles triggered downstream calls: {calls}"

        # Positive case: analyst MUST reach real in-process V1 research on BOTH sync and async!
        an_hdr = {"X-Demo-Role": "analyst", "X-Demo-Subject": "u-analyst"}
        r_an_sync = client.post("/api/v2/ask", json={"query": query, "thread_id": "ts-an"}, headers=an_hdr)
        assert r_an_sync.status_code == 200 and r_an_sync.json()["status"] == "answered"
        assert any(ev["id"].startswith("V1-REF-turn_") for ev in r_an_sync.json()["evidence"])

        an_sub = client.post("/api/v2/ask/async", json={"query": query, "thread_id": "ta-an"}, headers=an_hdr).json()[
            "submission_id"
        ]
        an_code, an_async = _poll_v2_async(client, an_sub, an_hdr)
        assert an_code == 200 and an_async["status"] == "answered"
        assert any(ev["id"].startswith("V1-REF-turn_") for ev in an_async["evidence"])
        assert "delegate_sync" in calls and "delegate_async" in calls and calls.count("runtime.ask") == 2


# ---------------------------------------------------------------------------
# Finding 4: Consistent auth on GET /api/v2/runtime/info (demo + remote + HMAC)
# ---------------------------------------------------------------------------


def test_runtime_info_enforces_consistent_auth_and_hides_diagnostics(c2_env, monkeypatch):
    conv_root, rt_dir = c2_env

    # --- A. dev_demo_header mode ---
    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    with TestClient(app) as client:
        # Anonymous & invalid role -> 403 and ZERO diagnostic keys leaked
        for bad_headers in ({}, {"X-Demo-Role": "guest"}, {"X-Demo-Role": ""}):
            r = client.get("/api/v2/runtime/info", headers=bad_headers)
            assert r.status_code == 403
            body = r.json()
            assert body["status"] == "denied"
            assert not any(k in body for k in DIAGNOSTIC_KEYS)

        # Simulated non-loopback client host -> 403 even with X-Demo-Role
        async def _remote_check():
            transport = httpx.ASGITransport(app=app, client=("192.0.2.1", 3101))
            async with httpx.AsyncClient(transport=transport, base_url="http://offline") as ac:
                r_rem = await ac.get("/api/v2/runtime/info", headers={"X-Demo-Role": "analyst"})
                return r_rem.status_code, r_rem.json()

        rem_code, rem_body = asyncio.run(_remote_check())
        assert rem_code == 403 and rem_body["status"] == "denied"
        assert not any(k in rem_body for k in DIAGNOSTIC_KEYS)

        # Valid loopback roles (ops, manager, analyst) -> 200
        for role in ("ops", "manager", "analyst"):
            r_ok = client.get("/api/v2/runtime/info", headers={"X-Demo-Role": role})
            assert r_ok.status_code == 200
            info = r_ok.json()
            assert info["stage"] == "C2" and info["runtime_mode"] == "real"

    # --- B. hmac_token mode ---
    monkeypatch.setenv("COMMERCE_V2_AUTH_MODE", "hmac_token")
    monkeypatch.setenv("COMMERCE_V2_TOKEN_SECRET", "test-c2-r2-secret-not-prod")
    monkeypatch.setattr(unified_ui_router, "_STATE", None)
    app_hmac = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    provider = HmacTokenAuthProvider(secret="test-c2-r2-secret-not-prod")
    tok = provider.issue_token(subject_id="an-hmac", role="analyst")
    with TestClient(app_hmac) as client:
        for bad_headers in ({}, {"X-Demo-Role": "analyst"}, {"Authorization": "Bearer v2.bad.sig"}):
            r = client.get("/api/v2/runtime/info", headers=bad_headers)
            assert r.status_code == 403
            body = r.json()
            assert body["status"] == "denied"
            assert not any(k in body for k in DIAGNOSTIC_KEYS)

        r_ok = client.get("/api/v2/runtime/info", headers={"Authorization": f"Bearer {tok}"})
        assert r_ok.status_code == 200
        assert r_ok.json()["auth_mode"] == "hmac_token"
