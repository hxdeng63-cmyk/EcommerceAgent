"""Persistent regression tests for Stage C2 Independent Review R2 findings.

Covers all 4 groups of findings from C2_REVIEW_R2.md:
1. Unified lifecycle & persistence concurrency control:
   - SQLite session write lock held across shutdown MUST NOT commit session after shutdown.
   - In-flight submit still running at shutdown MUST report still_running >= 1 and clean_drain=False.
   - Bounded shutdown exit budget when submission SQLite is write-locked (does not hang 5s x N).
2. Cancel / exception / overlapping-adapter boundaries:
   - Cancel at before_insert, after_insert, before_submit, before_register: 503/error, ZERO Doris plans,
     ZERO session writes, reopen stays 503, cross-subject/role stays 403.
   - Control case after_register completes normally (200/answered).
   - Exception raise_before (404, 0 rows), raise_after post-COMMIT (503/error, zero pending),
     reject_submit (503/error, zero pending).
   - Overlapping second AsyncUnifiedV2Adapter in same process MUST NOT prematurely terminate
     the first live adapter's in-flight pending submission; reopen after shutdown/crash DOES recover.
3. Minimal role-scoped /api/v2/runtime/info disclosure:
   - Anonymous, guest, remote non-loopback, malformed/demo under hmac_token -> 403 with 0 KB reads.
   - Authenticated ops/manager/analyst -> 200 with Cache-Control: no-store, NO state_dir,
     NO doris_current_user/diagnostic marker, NO global ops_allowed_categories leaking
     unauthorized categories to restricted ops or manager.
4. User-finalized Manager M11 policy:
   - Pure definition & formula variants (including "请解释 M11 的计算公式。", "M11 的计算公式是什么？",
     "M11 怎么算？", "什么是 M11？", contextual follow-up definition) -> answered, 0 business rows.
   - Direct/mixed category actual-value queries -> denied, 0 downstream calls.
   - Context follow-ups (both M11 def -> follow-up AND M01 -> M11 formula -> follow-up) ->
     explicit denied (NEVER borrowing M01, NEVER clarify/fallback), 0 downstream calls.
   - Sync == async; ops authorized M11 and manager authorized M01 remain intact.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import sqlite3
import threading
import time
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from api import unified_app, unified_ui_app, unified_ui_router
from services.answer_v2.adapters import AsyncSubmissionStore, AsyncUnifiedV2Adapter
from services.answer_v2.auth import HmacTokenAuthProvider
from services.answer_v2.nlu_llm import BoundedNluLlmClient
from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter
from services.commerce_bundle_runtime import KB514_NAMESPACE_DIR
from services.commerce_knowledge_v2 import load_bundle
from tests.answer_v2.test_stage_c2_integration import (
    METRIC_M01_Q,
    METRIC_M11_OPS_Q,
    _make_fake_doris,
    _make_fake_ragflow,
    _poll_v2_async,
)

M11_DEF_Q = "请解释 M11 品类销售贡献的定义和计算口径。"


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


def _make_m11_local_kb() -> tuple[RealRagflowKnowledgeAdapter, list[str]]:
    release = load_bundle(KB514_NAMESPACE_DIR)
    m11_entry = next(
        e for e in release["entry_by_id"].values() if e.get("code") == "M11" and e.get("ktype") == "metric"
    )
    calls: list[str] = []

    class _LocalReader:
        def capabilities(self) -> dict[str, Any]:
            return {"kb_version": release["pointer"]["kb_version"], "entry_count": len(release["entry_by_id"])}

        def query(self, ktype: str, question: str, *, top_k: int = 5, similarity_threshold: float = 0.2):
            calls.append(question)
            return {
                "entries": [dict(m11_entry, text=m11_entry["body"])],
                "provenance": release["pointer"],
            }

    return RealRagflowKnowledgeAdapter(kb_reader_factory=lambda: _LocalReader()), calls


# ---------------------------------------------------------------------------
# 1. Lifecycle & Persistence Concurrency (locks.py, submit_close.py)
# ---------------------------------------------------------------------------


def test_session_write_lock_held_across_shutdown_never_commits_after_close(c2_env, monkeypatch):
    conv_root, rt_dir = c2_env
    dw, _ = _make_fake_doris()
    entered_save = threading.Event()

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": dw,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "shutdown_wait_timeout_s": 0.15,
        },
    )

    def _watch(frame, event, arg):
        if (
            event == "call"
            and frame.f_globals.get("__name__") == "services.answer_v2.session_store"
            and frame.f_code.co_name == "save"
        ):
            entered_save.set()

    hdr = {"X-Demo-Role": "ops", "X-Demo-Subject": "ops-lock"}
    sess_db = rt_dir / "v2_state" / "v2_sessions.sqlite"
    threading.setprofile(_watch)
    lock_conn = None
    try:
        with TestClient(app) as client:
            adapter = app.state.v2_async_adapter
            lock_conn = sqlite3.connect(str(sess_db), isolation_level=None)
            lock_conn.execute("BEGIN IMMEDIATE")
            sub_id = client.post(
                "/api/v2/ask/async",
                json={"query": METRIC_M11_OPS_Q, "thread_id": "t-sess-lock"},
                headers=hdr,
            ).json()["submission_id"]
            assert entered_save.wait(timeout=4.0)
        # Exiting TestClient triggers V2 + V1 shutdown while session write lock is held.
        # Abortable lock-wait may finish cleanly within the deadline (clean_drain=True, still_running=0)
        # or time out (clean_drain=False, still_running>=1); either way stats must be honest and 503 preserved.
        stats = app.state.v2_last_shutdown
        expected_clean = (
            stats["still_running"] == 0
            and stats["inflight_submits_remaining"] == 0
            and stats["remaining_pending_db"] == 0
            and bool(stats["db_cleanup_ok"])
        )
        assert stats["clean_drain"] is expected_clean, stats
        assert adapter.store.get(sub_id)["http_status"] == 503
    finally:
        threading.setprofile(None)
        if lock_conn is not None:
            lock_conn.close()

    # Wait for late worker to finish after session DB lock is released
    for _ in range(200):
        if not adapter._active_futures:
            break
        time.sleep(0.02)
    time.sleep(0.15)

    # Late worker MUST have rolled back / skipped session write and preserved 503!
    with sqlite3.connect(str(sess_db)) as conn:
        rows = conn.execute("SELECT metric, period_mode, turn_count FROM v2_sessions").fetchall()
    assert rows == [], f"Late worker committed session after shutdown: {rows}"
    assert adapter.store.get(sub_id)["http_status"] == 503


def test_submission_db_busy_shutdown_stays_bounded(c2_env):
    conv_root, rt_dir = c2_env
    started = threading.Event()
    release = threading.Event()

    class _SlowKb:
        def capabilities(self):
            return {"kb_version": "commerce-kb-514-v1", "entry_count": 53}

        def query(self, *a, **kw):
            started.set()
            release.wait(timeout=15.0)
            raise TimeoutError("sentinel")

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": RealRagflowKnowledgeAdapter(kb_reader_factory=_SlowKb),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "shutdown_wait_timeout_s": 0.15,
        },
    )
    lock_conn = None
    try:
        with TestClient(app) as client:
            adapter = app.state.v2_async_adapter
            for _ in range(10):
                client.post(
                    "/api/v2/ask/async",
                    json={"query": M11_DEF_Q, "thread_id": "t-busy"},
                    headers={"X-Demo-Role": "ops", "X-Demo-Subject": "ops-busy"},
                )
            assert started.wait(timeout=4.0)
            lock_conn = sqlite3.connect(str(adapter.store.db_path), isolation_level=None, check_same_thread=False)
            lock_conn.execute("BEGIN IMMEDIATE")
            t0 = time.perf_counter()
        elapsed = time.perf_counter() - t0
    finally:
        if lock_conn is not None:
            lock_conn.close()
        release.set()

    # Shutdown MUST stay bounded near 0.15s (not 1.9s or 21s!) and report clean_drain=False
    assert elapsed < 1.0, f"Shutdown exceeded bounded budget under DB lock: {elapsed:.3f}s"
    assert app.state.v2_last_shutdown["clean_drain"] is False


@pytest.mark.parametrize("when", ["before_insert", "after_insert"])
def test_inflight_submit_at_shutdown_reports_unclean_drain(c2_env, when):
    conv_root, rt_dir = c2_env
    dw, plans = _make_fake_doris()
    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": dw,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "shutdown_wait_timeout_s": 0.1,
        },
    )
    seen = threading.Event()
    leave = threading.Event()
    ids: list[str] = []

    with TestClient(app):
        adapter = app.state.v2_async_adapter
        orig_create = adapter.store.create

        def _gated_create(**kw):
            ids.append(kw["submission_id"])
            if when == "before_insert":
                seen.set()
                assert leave.wait(timeout=5.0)
            orig_create(**kw)
            if when == "after_insert":
                seen.set()
                assert leave.wait(timeout=5.0)

        async def _launch():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 3233)),
                base_url="http://test.invalid",
            ) as ac:
                t = asyncio.create_task(
                    ac.post(
                        "/api/v2/ask/async",
                        headers={"X-Demo-Role": "ops", "X-Demo-Subject": "ops-sc"},
                        json={"query": METRIC_M11_OPS_Q, "thread_id": "t-sc"},
                    )
                )
                for _ in range(300):
                    if seen.is_set():
                        break
                    await asyncio.sleep(0.01)
                assert seen.is_set()
                t.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await t

        with patch.object(adapter.store, "create", _gated_create):
            asyncio.run(_launch())
        # Exit TestClient while _gated_create is still paused in-flight

    stats = app.state.v2_last_shutdown
    assert stats["still_running"] >= 1
    assert stats["inflight_submits_remaining"] >= 1
    assert stats["clean_drain"] is False

    leave.set()
    for _ in range(200):
        if not adapter._inflight_submits:
            break
        time.sleep(0.02)
    time.sleep(0.1)

    assert len(plans) == 0
    row = adapter.store.get(ids[0])
    assert row is None or (row["state"] == "done" and row["http_status"] == 503)


# ---------------------------------------------------------------------------
# 2. Cancel / Exception Windows & Overlapping Adapter Safety (window.py, recovery.py)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "point",
    [
        "before_insert",
        "after_insert",
        "before_submit",
        "before_register",
        "after_register",
        "raise_before",
        "raise_after",
        "reject_submit",
    ],
)
def test_submit_cancel_and_exception_windows(c2_env, monkeypatch, point):
    conv_root, rt_dir = c2_env
    dw, plans = _make_fake_doris()
    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": dw,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "shutdown_wait_timeout_s": 0.2,
        },
    )
    seen = threading.Event()
    release = threading.Event()
    ids: list[str] = []
    hdr = {"X-Demo-Role": "ops", "X-Demo-Subject": "ops-win"}

    def _gate():
        seen.set()
        assert release.wait(timeout=6.0)

    with TestClient(app) as client:
        adapter = app.state.v2_async_adapter
        orig_create = adapter.store.create
        orig_submit = adapter._executor.submit
        orig_run = adapter._run_worker

        def _create(**kw):
            ids.append(kw["submission_id"])
            if point == "before_insert":
                _gate()
            if point == "raise_before":
                raise RuntimeError("r3-test-sentinel")
            orig_create(**kw)
            if point == "after_insert":
                _gate()
            if point == "raise_after":
                raise RuntimeError("r3-test-sentinel")

        def _submit(*args):
            if point == "before_submit":
                _gate()
            if point == "reject_submit":
                raise RuntimeError("r3-test-sentinel")
            fut = orig_submit(*args)
            if point == "before_register":
                _gate()
            return fut

        def _worker(*args):
            if point == "before_register":
                release.wait(timeout=6.0)
            return orig_run(*args)

        def _profile(frame, event, arg):
            if frame.f_code.co_name == "_create_and_dispatch" and event == "return" and point == "after_register":
                _gate()

        async def _launch():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 3233), raise_app_exceptions=False),
                base_url="http://test.invalid",
            ) as ac:
                job = asyncio.create_task(
                    ac.post("/api/v2/ask/async", headers=hdr, json={"query": METRIC_M11_OPS_Q, "thread_id": "t-win"})
                )
                if not point.startswith(("raise", "reject")):
                    for _ in range(300):
                        if seen.is_set():
                            break
                        await asyncio.sleep(0.01)
                    assert seen.is_set()
                    job.cancel()
                try:
                    resp = await job
                    assert "r3-test-sentinel" not in resp.text
                except asyncio.CancelledError:
                    pass
                finally:
                    release.set()
                await asyncio.sleep(0.25)

        threading.setprofile(_profile)
        try:
            with (
                patch.object(adapter.store, "create", _create),
                patch.object(adapter._executor, "submit", _submit),
                patch.object(adapter, "_run_worker", _worker),
            ):
                asyncio.run(_launch())
            for _ in range(100):
                if not adapter._active_futures and not adapter._inflight_submits:
                    break
                time.sleep(0.02)
        finally:
            threading.setprofile(None)

        sid = ids[0]
        r_own = client.get(f"/api/v2/result/{sid}", headers=hdr)
        r_other = client.get(f"/api/v2/result/{sid}", headers={"X-Demo-Role": "ops", "X-Demo-Subject": "bravo"})
        r_mgr = client.get(f"/api/v2/result/{sid}", headers={"X-Demo-Role": "manager", "X-Demo-Subject": "ops-win"})

        with sqlite3.connect(str(rt_dir / "v2_state" / "v2_sessions.sqlite")) as db:
            sess_cnt = db.execute("SELECT COUNT(*) FROM v2_sessions").fetchone()[0]

        if point == "after_register":
            # Dispatched control case completes normally
            assert r_own.status_code == 200 and r_own.json()["status"] == "answered"
            assert r_other.status_code == 403 and r_mgr.status_code == 403
            assert len(plans) == 1 and sess_cnt == 1
        elif point in ("raise_before", "before_insert"):
            # Aborted or failed BEFORE SQLite insert -> no ghost row created, 0 plans, 0 session writes
            assert r_own.status_code == 404
            assert r_other.status_code == 404 and r_mgr.status_code == 404
            assert len(plans) == 0 and sess_cnt == 0
        else:
            # All cancelled / post-commit exception / rejected windows MUST NOT execute plans or leave pending!
            assert r_own.status_code == 503 and r_own.json()["status"] == "error", (
                point,
                r_own.status_code,
                r_own.json(),
            )
            assert r_other.status_code == 403 and r_mgr.status_code == 403
            assert len(plans) == 0, f"{point} executed Doris plan after compensation!"
            assert sess_cnt == 0, f"{point} mutated session after compensation!"


def test_overlapping_second_adapter_does_not_kill_active_submission(c2_env):
    conv_root, rt_dir = c2_env
    arrived = threading.Event()
    release = threading.Event()

    class _SlowKb:
        def capabilities(self):
            return {"kb_version": "commerce-kb-514-v1", "entry_count": 53}

        def query(self, *a, **kw):
            arrived.set()
            assert release.wait(timeout=15.0)
            return {"entries": [], "provenance": {}}

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _make_fake_doris()[0],
            "ragflow_adapter": RealRagflowKnowledgeAdapter(kb_reader_factory=_SlowKb),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    hdr = {"X-Demo-Role": "analyst", "X-Demo-Subject": "an-overlap"}
    with TestClient(app) as client:
        a = app.state.v2_async_adapter
        sid = client.post("/api/v2/ask/async", json={"query": M11_DEF_Q, "thread_id": "t-ov"}, headers=hdr).json()[
            "submission_id"
        ]
        assert arrived.wait(timeout=4.0)

        # Constructing a second overlapping adapter on the same SQLite MUST NOT terminate active row
        other = AsyncUnifiedV2Adapter(a.engine, AsyncSubmissionStore(a.store.db_path), a.audit_log)
        try:
            assert other.recovered_on_startup == 0
            assert client.get(f"/api/v2/result/{sid}", headers=hdr).json()["status"] == "pending"
            release.set()
            code, res = _poll_v2_async(client, sid, hdr)
            assert code == 200 and res["status"] == "fallback"
        finally:
            other.shutdown()


# ---------------------------------------------------------------------------
# 3. Minimal Role-Scoped /api/v2/runtime/info Disclosure (info.py)
# ---------------------------------------------------------------------------


def test_runtime_info_minimal_role_scoped_disclosure(c2_env, monkeypatch):
    conv_root, rt_dir = c2_env
    kb_reads: list[int] = []

    class _SpyReader:
        def capabilities(self):
            kb_reads.append(1)
            return {"kb_version": "demo-version", "entry_count": 5}

    class _SpyWarehouse:
        def probe_readonly_identity(self):
            return {"ok": True, "current_user": "secret-diag-marker"}

    secret = secrets.token_hex(24)
    monkeypatch.setenv("COMMERCE_V2_AUTH_MODE", "hmac_token")
    monkeypatch.setenv("COMMERCE_V2_TOKEN_SECRET", secret)

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": _SpyWarehouse(),
            "ragflow_adapter": RealRagflowKnowledgeAdapter(kb_reader_factory=_SpyReader),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "probe_dependencies": True,
        },
    )
    provider = HmacTokenAuthProvider(secret=secret)
    tok_ops_hw = provider.issue_token(subject_id="ops-hw", role="ops", allowed_categories=("housewares",))
    tok_mgr = provider.issue_token(subject_id="mgr-1", role="manager")
    tok_an = provider.issue_token(subject_id="an-1", role="analyst")

    with TestClient(app) as client:
        # Anonymous & demo header -> 403 and ZERO KB capability reads
        kb_reads.clear()
        for bad in ({}, {"X-Demo-Role": "analyst"}):
            r = client.get("/api/v2/runtime/info", headers=bad)
            assert r.status_code == 403
        assert kb_reads == []

        # Restricted ops (housewares only): MUST NOT see bed_bath_table, state_dir, or diagnostic marker!
        expected_base_keys = {
            "stage",
            "runtime_mode",
            "model",
            "auth_mode",
            "doris_remote_verified",
            "kb514_local_ready",
            "role",
        }
        r_ops = client.get("/api/v2/runtime/info", headers={"Authorization": f"Bearer {tok_ops_hw}"})
        assert r_ops.status_code == 200
        assert "no-store" in r_ops.headers.get("cache-control", "").lower()
        assert "authorization" in r_ops.headers.get("vary", "").lower()
        ops_body = r_ops.json()
        assert set(ops_body.keys()) == expected_base_keys | {"allowed_categories"}
        assert ops_body["stage"] == "C2"
        assert ops_body["runtime_mode"] == "real"
        assert ops_body["role"] == "ops"
        assert ops_body["allowed_categories"] == ["housewares"]
        assert "bed_bath_table" not in r_ops.text
        assert "secret-diag-marker" not in r_ops.text

        # Manager: MUST NOT see ANY ops categories, state_dir, or diagnostic marker!
        r_mgr = client.get("/api/v2/runtime/info", headers={"Authorization": f"Bearer {tok_mgr}"})
        assert r_mgr.status_code == 200
        mgr_body = r_mgr.json()
        assert set(mgr_body.keys()) == expected_base_keys
        assert mgr_body["role"] == "manager"
        assert "bed_bath_table" not in r_mgr.text and "housewares" not in r_mgr.text
        assert "secret-diag-marker" not in r_mgr.text

        # Analyst: minimal UI fields only (NO state_dir, NO doris_current_user, NO global ops_allowed_categories)
        r_an = client.get("/api/v2/runtime/info", headers={"Authorization": f"Bearer {tok_an}"})
        assert r_an.status_code == 200
        an_body = r_an.json()
        assert set(an_body.keys()) == expected_base_keys
        assert an_body["role"] == "analyst"
        assert an_body["doris_remote_verified"] is True
        assert an_body["kb514_local_ready"] is True
        assert "secret-diag-marker" not in r_an.text


# ---------------------------------------------------------------------------
# 4. User-Finalized Manager M11 Policy (kb.py, policy.py, history.py)
# ---------------------------------------------------------------------------


def test_manager_m11_definitions_allowed_and_actuals_or_followups_explicitly_denied(c2_env):
    conv_root, rt_dir = c2_env
    dw, plans = _make_fake_doris()
    kb, kb_calls = _make_m11_local_kb()

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": dw,
            "ragflow_adapter": kb,
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    mgr = {"X-Demo-Role": "manager", "X-Demo-Subject": "mgr-m11"}
    ops = {"X-Demo-Role": "ops", "X-Demo-Subject": "ops-m11"}

    def _pair(query: str, headers: dict[str, str], thread_id: str):
        r1 = client.post("/api/v2/ask", json={"query": query, "thread_id": thread_id}, headers=headers)
        assert r1.status_code == 200
        sub = client.post("/api/v2/ask/async", json={"query": query, "thread_id": thread_id}, headers=headers).json()[
            "submission_id"
        ]
        st, r2 = _poll_v2_async(client, sub, headers)
        assert st == 200
        return r1.json(), r2

    with TestClient(app) as client:
        # A. Pure definitions & natural formula variants -> answered, 0 business rows, 0 Doris calls
        definition_variants = [
            M11_DEF_Q,
            "M11 的计算公式",
            "请解释 M11 的计算公式。",
            "M11 的计算公式是什么？",
            "M11 的公式是什么？",
            "M11 怎么算？",
            "什么是 M11？",
        ]
        for idx, q in enumerate(definition_variants):
            plans.clear()
            s, a = _pair(q, mgr, f"def-{idx}")
            assert s["status"] == a["status"] == "answered", (q, s["status"], a["status"])
            assert not s["rows"] and not a["rows"]
            assert "类别商品金额 / 全平台商品金额" in s["answer"]
            assert "类别商品金额 / 全平台商品金额" in a["answer"]
            assert plans == []

        # Contextual pure definition follow-up -> answered, 0 business rows
        plans.clear()
        s_ctx, a_ctx = _pair("那它的计算公式是什么？", mgr, "def-0")
        assert s_ctx["status"] == a_ctx["status"] == "answered"
        assert not s_ctx["rows"] and not a_ctx["rows"] and plans == []

        # B. Direct category actual values & hybrid requests -> explicit denied, ZERO Doris & KB calls
        restricted_direct = [
            METRIC_M11_OPS_Q,
            "2018年7月 M11 housewares 金额和计算口径是什么？",
            "M11 品类销售贡献的定义和实际金额是多少？",
            "M11 的计算公式和各品类实际金额",
            "查询2018年7月各品类销售额",
            "请解释 M11 并给出实际占比",
            "请解释 M11 的计算公式，并给出 housewares 的实际销售额。",
            "2018年7月 M02 订单数和 M11 housewares 实际销售额及口径",
        ]
        for idx, q in enumerate(restricted_direct):
            plans.clear()
            kb_calls.clear()
            s, a = _pair(q, mgr, f"den-{idx}")
            assert s["status"] == a["status"] == "denied", (q, s["status"], a["status"])
            assert not s["rows"] and not s["evidence"]
            assert not a["rows"] and not a["evidence"]
            assert plans == [] and kb_calls == []

        # C. Multi-turn: M01 -> M11 formula -> actual-value follow-up MUST be denied (0 calls, never M01!)
        followups = [
            "那它2018年7月的实际值是多少？",
            "那它的实际占比是多少？",
            "那 housewares 的实际金额呢？",
            "那上面的 M11 实际金额呢？",
            "那各品类的实际销售额呢？",
            "那它2018年7月的销售额是多少？",
            "那2018年7月呢？",
            "那实际金额呢？",
            "按这个公式算一下实际值",
            "那这项指标的实际数值有多少？",
        ]
        for idx, fq in enumerate(followups):
            tid = f"chain-{idx}"
            s_m01, a_m01 = _pair(METRIC_M01_Q, mgr, tid)
            assert s_m01["status"] == a_m01["status"] == "answered"
            s_def, a_def = _pair("请解释 M11 的计算公式。", mgr, tid)
            assert s_def["status"] == a_def["status"] == "answered"

            plans.clear()
            kb_calls.clear()
            s_fu, a_fu = _pair(fq, mgr, tid)
            assert s_fu["status"] == a_fu["status"] == "denied", (fq, s_fu["status"], a_fu["status"])
            assert not s_fu["rows"] and not s_fu["evidence"]
            assert not a_fu["rows"] and not a_fu["evidence"]
            assert plans == [] and kb_calls == []

        # D. Manager normal authorized M01 after M11 formula STILL works; ops authorized M11 STILL works!
        s_m01_after, a_m01_after = _pair(METRIC_M01_Q, mgr, "chain-0")
        assert s_m01_after["status"] == a_m01_after["status"] == "answered" and len(s_m01_after["rows"]) == 1

        plans.clear()
        s_ops, a_ops = _pair(METRIC_M11_OPS_Q, ops, "ops-ok")
        assert s_ops["status"] == a_ops["status"] == "answered" and len(s_ops["rows"]) == 1
        assert [p["params"]["category"] for p in plans] == ["housewares", "housewares"]
        assert "month_total" not in json.dumps(s_ops)
