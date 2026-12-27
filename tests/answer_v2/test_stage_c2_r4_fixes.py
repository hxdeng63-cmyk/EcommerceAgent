"""Persistent deterministic regression tests for Stage C2 Independent Review R3 blockers.

Covers every blocker and adjacent timing/multi-turn window from C2_REVIEW_R3.md:
1. Lifecycle, lock contention, sync cancellation, and SQLite COMMIT-boundary safety:
   - Submission DB write lock held across shutdown NEVER commits late 200 or success audit,
     reports honest remaining_pending_db (>0, not fake 0) and clean_drain=False, and recovers to 503 on restart.
   - Sustained submission DB write lock failing both 200 and 500 writes reconciles at runtime on next
     authorized poll (NEVER stuck forever pending), keeping cross-identity 403 and restart stability.
   - Session store & submission store pre-COMMIT pause across shutdown blocked at SQLite authorizer layer.
   - Sync /api/v2/ask cancellation under session write lock aborts without late session write;
     slow non-interruptible sync work across bounded shutdown reports sync_still_running>=1 & clean_drain=False.
   - Paused executor.submit across shutdown stays bounded near wait_timeout_s (never blocked on global lock).
   - Cancelling async submit under submission DB write lock NEVER blocks the asyncio event loop.
2. Register-before-execute & concurrent overlapping adapter initialization:
   - Worker thread cannot enter engine.execute before registration completes; cancel or submit fault before
     registration executes ZERO Doris plans and ZERO session writes, keeping 503 and cross-identity 403.
   - Aborted in-flight engine NEVER starts new Doris, RAGFlow, or V1 delegate calls.
   - Concurrent overlapping adapter initialization (new adapter registers after first adapter took initial
     snapshot but before BEGIN IMMEDIATE) NEVER kills the newly registered adapter's active pending task.
   - Startup recovery exception cleans up _LIVE_ADAPTERS without leaking stale instance IDs.
3. User-finalized Manager M11 policy (pure definitions/formulas vs contextual mixed follow-ups):
   - Natural pure definition/formula variants ("请给出/请说明/请列出/请问/如何计算/品类销售贡献...") and
     pure contextual follow-ups ("请解释它的计算公式。", "它的计算公式是什么？") -> answered (0 rows, 1 evidence).
   - Direct mixed and contextual anaphoric mixed follow-ups ("请解释它的计算公式，并告诉我同期占比有多大。",
     "请解释它的公式，同时报出同期占比。", "那它的实际值和同期 M01 商品销售额是多少？", etc.) ->
     explicit denied with ZERO KB reader calls, ZERO Doris plans, ZERO session mutations on both sync & async.
   - Clean switch back to M01/M02, ops M11 (no whole-site share/total), analyst full access, cross-identity 403,
     and minimal role-scoped /api/v2/runtime/info all preserved.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from api import unified_app, unified_ui_app, unified_ui_router
from services.answer_v2.adapters import _LIVE_ADAPTERS, AsyncSubmissionStore, AsyncUnifiedV2Adapter, _db_registry_key
from services.answer_v2.nlu_llm import BoundedNluLlmClient
from services.answer_v2.permissions import is_pure_real_concept_query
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
def c2_r4_env(monkeypatch, tmp_path):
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


def _make_m11_spy_kb() -> tuple[RealRagflowKnowledgeAdapter, list[str]]:
    release = load_bundle(KB514_NAMESPACE_DIR)
    m11_entry = next(
        e for e in release["entry_by_id"].values() if e.get("code") == "M11" and e.get("ktype") == "metric"
    )
    reader_queries: list[str] = []

    class _SpyLocalReader:
        def capabilities(self) -> dict[str, Any]:
            return {"kb_version": release["pointer"]["kb_version"], "entry_count": len(release["entry_by_id"])}

        def query(self, ktype: str, question: str, *, top_k: int = 5, similarity_threshold: float = 0.2):
            reader_queries.append(question)
            return {
                "entries": [dict(m11_entry, text=m11_entry["body"])],
                "provenance": release["pointer"],
            }

    return RealRagflowKnowledgeAdapter(kb_reader_factory=lambda: _SpyLocalReader()), reader_queries


# ---------------------------------------------------------------------------
# 1. Submission DB & Session DB Lock Contention, COMMIT Authorizer, Sync Cancel
# ---------------------------------------------------------------------------


def test_submission_db_lock_across_shutdown_blocks_late_200_and_success_audit(c2_r4_env):
    conv_root, rt_dir = c2_r4_env
    dw, _ = _make_fake_doris()
    ready = threading.Event()
    release = threading.Event()
    writing = threading.Event()

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": dw,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "shutdown_wait_timeout_s": 0.12,
        },
    )

    def _profile(frame, event, arg):
        if (
            event == "call"
            and frame.f_code.co_name == "complete_if_pending"
            and frame.f_globals.get("__name__") == "services.answer_v2.adapters"
            and frame.f_locals.get("http_status") == 200
        ):
            ready.set()
            assert release.wait(timeout=5.0)
            writing.set()

    hdr_ops = {"X-Demo-Role": "ops", "X-Demo-Subject": "ops-busy"}
    hdr_other = {"X-Demo-Role": "ops", "X-Demo-Subject": "other-busy"}
    hdr_mgr = {"X-Demo-Role": "manager", "X-Demo-Subject": "ops-busy"}
    lock_conn = None
    threading.setprofile(_profile)
    try:
        with TestClient(app) as client:
            adapter = app.state.v2_async_adapter
            sub_id = client.post(
                "/api/v2/ask/async",
                json={"query": METRIC_M11_OPS_Q, "thread_id": "t-busy-1"},
                headers=hdr_ops,
            ).json()["submission_id"]
            assert ready.wait(timeout=4.0)
            lock_conn = sqlite3.connect(str(adapter.store.db_path), isolation_level=None)
            lock_conn.execute("BEGIN IMMEDIATE")
            release.set()
            assert writing.wait(timeout=3.0)
            time.sleep(0.1)
            t0 = time.perf_counter()
        elapsed = time.perf_counter() - t0
    finally:
        threading.setprofile(None)

    stats = app.state.v2_last_shutdown
    assert elapsed < 0.8, f"Shutdown exceeded bounded budget: {elapsed:.3f}s"
    assert stats["db_cleanup_ok"] is False
    assert stats["remaining_pending_db"] == 1
    assert stats["clean_drain"] is False
    assert (
        sum(e.get("http_status") == 200 and e.get("submission_id") == sub_id for e in adapter.audit_log.snapshot()) == 0
    )

    assert lock_conn is not None
    lock_conn.close()
    time.sleep(0.25)

    # Late worker MUST NOT have written 200 or success audit after lock release!
    row = adapter.store.get(sub_id)
    assert row is not None and row["http_status"] != 200
    assert (
        sum(e.get("http_status") == 200 and e.get("submission_id") == sub_id for e in adapter.audit_log.snapshot()) == 0
    )

    # Restart MUST recover orphaned pending row to 503 while preserving cross-identity 403
    app2 = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": dw,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    with TestClient(app2) as c2:
        assert c2.app.state.v2_async_adapter.recovered_on_startup == 1
        r_own = c2.get(f"/api/v2/result/{sub_id}", headers=hdr_ops)
        r_other = c2.get(f"/api/v2/result/{sub_id}", headers=hdr_other)
        r_mgr = c2.get(f"/api/v2/result/{sub_id}", headers=hdr_mgr)
        assert r_own.status_code == 503 and r_own.json()["status"] == "error"
        assert r_other.status_code == 403 and r_mgr.status_code == 403


def test_submission_db_lock_until_both_writes_fail_reconciles_at_runtime(c2_r4_env):
    conv_root, rt_dir = c2_r4_env
    dw, _ = _make_fake_doris()
    ready = threading.Event()
    release = threading.Event()

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": dw,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    hdr_ops = {"X-Demo-Role": "ops", "X-Demo-Subject": "ops-orphan"}
    hdr_other = {"X-Demo-Role": "ops", "X-Demo-Subject": "other-orphan"}
    hdr_mgr = {"X-Demo-Role": "manager", "X-Demo-Subject": "ops-orphan"}

    with TestClient(app) as client:
        adapter = app.state.v2_async_adapter
        orig_complete = adapter.store.complete_if_pending

        def _short_timeout_complete(sid, **kw):
            if kw.get("http_status") == 200 and not ready.is_set():
                ready.set()
                assert release.wait(timeout=5.0)
            # Keep real SQLite write lock semantics while finishing deterministically fast
            kw["busy_timeout_ms"] = min(int(kw.get("busy_timeout_ms", 5000)), 180)
            return orig_complete(sid, **kw)

        lock_conn = None
        try:
            with patch.object(adapter.store, "complete_if_pending", _short_timeout_complete):
                sub_id = client.post(
                    "/api/v2/ask/async",
                    json={"query": METRIC_M11_OPS_Q, "thread_id": "t-orphan"},
                    headers=hdr_ops,
                ).json()["submission_id"]
                assert ready.wait(timeout=4.0)
                lock_conn = sqlite3.connect(str(adapter.store.db_path), isolation_level=None)
                lock_conn.execute("BEGIN IMMEDIATE")
                release.set()
                t0 = time.perf_counter()
                while adapter._active_futures and time.perf_counter() - t0 < 5.0:
                    time.sleep(0.02)
                assert not adapter._active_futures
        finally:
            if lock_conn is not None:
                lock_conn.close()

        # Once DB lock is released at runtime, owner poll MUST reconcile to terminal 500/error (NEVER forever pending!)
        assert client.get(f"/api/v2/result/{sub_id}", headers=hdr_other).status_code == 403
        assert client.get(f"/api/v2/result/{sub_id}", headers=hdr_mgr).status_code == 403
        r_own = client.get(f"/api/v2/result/{sub_id}", headers=hdr_ops)
        assert r_own.status_code == 500 and r_own.json()["status"] == "error"
        r_again = client.get(f"/api/v2/result/{sub_id}", headers=hdr_ops)
        assert r_again.status_code == 500 and r_again.json()["status"] == "error"

    assert app.state.v2_last_shutdown["clean_drain"] is True
    assert app.state.v2_last_shutdown["remaining_pending_db"] == 0


def test_session_pre_commit_pause_across_shutdown_blocked_by_sqlite_authorizer(c2_r4_env):
    conv_root, rt_dir = c2_r4_env
    dw, _ = _make_fake_doris()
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
    import services.answer_v2.session_store as ss_mod

    commit_lineno = next(
        idx
        for idx, line in enumerate(Path(ss_mod.__file__).read_text("utf-8-sig").splitlines(), 1)
        if 'conn.execute("COMMIT")' in line
    )
    entered = threading.Event()
    leave = threading.Event()

    def _trace(frame, event, arg):
        if (
            event == "line"
            and frame.f_code.co_name == "save"
            and frame.f_globals.get("__name__") == "services.answer_v2.session_store"
            and frame.f_lineno == commit_lineno
        ):
            entered.set()
            assert leave.wait(timeout=6.0)
        return _trace if frame.f_globals.get("__name__") == "services.answer_v2.session_store" else None

    sess_db = rt_dir / "v2_state" / "v2_sessions.sqlite"
    threading.settrace(_trace)
    try:
        with TestClient(app) as client:
            adapter = app.state.v2_async_adapter
            sub_id = client.post(
                "/api/v2/ask/async",
                json={"query": METRIC_M11_OPS_Q, "thread_id": "t-pre-commit"},
                headers={"X-Demo-Role": "ops", "X-Demo-Subject": "ops-pc"},
            ).json()["submission_id"]
            assert entered.wait(timeout=4.0)
        stats = app.state.v2_last_shutdown
        assert stats["still_running"] >= 1 and stats["clean_drain"] is False
        assert adapter.store.get(sub_id)["http_status"] == 503
        leave.set()
        for _ in range(100):
            if not adapter._active_futures:
                break
            time.sleep(0.02)
    finally:
        leave.set()
        threading.settrace(None)

    with sqlite3.connect(str(sess_db)) as db:
        assert db.execute("SELECT COUNT(*) FROM v2_sessions").fetchone()[0] == 0
    assert adapter.store.get(sub_id)["http_status"] == 503


def test_sync_cancel_under_session_lock_and_slow_sync_shutdown_tracking(c2_r4_env):
    conv_root, rt_dir = c2_r4_env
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
            "shutdown_wait_timeout_s": 0.1,
        },
    )

    def _watch(frame, event, arg):
        if (
            event == "call"
            and frame.f_code.co_name == "save"
            and frame.f_globals.get("__name__") == "services.answer_v2.session_store"
        ):
            entered_save.set()

    sess_db = rt_dir / "v2_state" / "v2_sessions.sqlite"
    lock_conn = None
    threading.setprofile(_watch)
    try:
        with TestClient(app):
            lock_conn = sqlite3.connect(str(sess_db), isolation_level=None)
            lock_conn.execute("BEGIN IMMEDIATE")

            async def _run_cancel():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 3333)),
                    base_url="http://test.invalid",
                ) as ac:
                    job = asyncio.create_task(
                        ac.post(
                            "/api/v2/ask",
                            headers={"X-Demo-Role": "ops", "X-Demo-Subject": "ops-sync-lock"},
                            json={"query": METRIC_M11_OPS_Q, "thread_id": "t-sync-lock"},
                        )
                    )
                    for _ in range(300):
                        if entered_save.is_set():
                            break
                        await asyncio.sleep(0.01)
                    assert entered_save.is_set()
                    job.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await job
                    await asyncio.sleep(0.12)

            asyncio.run(_run_cancel())
    finally:
        threading.setprofile(None)
        if lock_conn is not None:
            lock_conn.close()

    time.sleep(0.2)
    with sqlite3.connect(str(sess_db)) as db:
        assert db.execute("SELECT COUNT(*) FROM v2_sessions").fetchone()[0] == 0

    # Part B: Slow non-interruptible sync request held past shutdown deadline MUST report sync_still_running>=1
    in_doris = threading.Event()
    release_doris = threading.Event()
    orig_query_metric = dw.query_metric

    def _slow_query_metric(*a, **kw):
        in_doris.set()
        assert release_doris.wait(timeout=6.0)
        return orig_query_metric(*a, **kw)

    app_slow = unified_ui_app.create_ui_app(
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
    try:
        with patch.object(dw, "query_metric", _slow_query_metric):
            with TestClient(app_slow):
                audit_ref = app_slow.state.v2_audit_log

                async def _cancel_slow_sync():
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=app_slow, client=("127.0.0.1", 3334)),
                        base_url="http://test.invalid",
                    ) as ac:
                        job = asyncio.create_task(
                            ac.post(
                                "/api/v2/ask",
                                headers={"X-Demo-Role": "ops", "X-Demo-Subject": "ops-sync-slow"},
                                json={"query": METRIC_M11_OPS_Q, "thread_id": "t-sync-slow"},
                            )
                        )
                        for _ in range(300):
                            if in_doris.is_set():
                                break
                            await asyncio.sleep(0.01)
                        assert in_doris.is_set()
                        job.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await job

                asyncio.run(_cancel_slow_sync())
        stats = app_slow.state.v2_last_shutdown
        assert stats["sync_still_running"] == 1
        assert stats["still_running"] >= 1
        assert stats["clean_drain"] is False
        shutdown_audits = [e for e in audit_ref.snapshot() if e.get("event") == "v2_shutdown"]
        assert shutdown_audits and shutdown_audits[-1]["sync_still_running"] == 1
        assert shutdown_audits[-1]["clean_drain"] is False
    finally:
        release_doris.set()
        time.sleep(0.15)

    with sqlite3.connect(str(sess_db)) as db:
        assert db.execute("SELECT COUNT(*) FROM v2_sessions").fetchone()[0] == 0


def test_paused_executor_submit_shutdown_stays_bounded(c2_r4_env):
    conv_root, rt_dir = c2_r4_env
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
    entered = threading.Event()
    leave = threading.Event()
    ids: list[str] = []

    with TestClient(app):
        adapter = app.state.v2_async_adapter
        orig_create = adapter.store.create
        orig_submit = adapter._executor.submit

        def _rec_create(**kw):
            ids.append(kw["submission_id"])
            return orig_create(**kw)

        def _hold_submit(*args):
            entered.set()
            assert leave.wait(timeout=6.0)
            return orig_submit(*args)

        async def _launch():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 3131)),
                base_url="http://test.invalid",
            ) as ac:
                job = asyncio.create_task(
                    ac.post(
                        "/api/v2/ask/async",
                        headers={"X-Demo-Role": "ops", "X-Demo-Subject": "ops-sub-hold"},
                        json={"query": METRIC_M11_OPS_Q, "thread_id": "t-sub-hold"},
                    )
                )
                for _ in range(300):
                    if entered.is_set():
                        break
                    await asyncio.sleep(0.01)
                assert entered.is_set()
                job.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await job

        with (
            patch.object(adapter.store, "create", _rec_create),
            patch.object(adapter._executor, "submit", _hold_submit),
        ):
            asyncio.run(_launch())
        t0 = time.perf_counter()
    elapsed = time.perf_counter() - t0
    leave.set()
    time.sleep(0.2)

    assert elapsed < 0.5, f"Shutdown blocked waiting on paused executor.submit: {elapsed:.3f}s"
    stats = app.state.v2_last_shutdown
    assert stats["inflight_submits_remaining"] == 1
    assert stats["still_running"] >= 1
    assert stats["clean_drain"] is False
    assert plans == []
    assert adapter.store.get(ids[0])["http_status"] == 503


def test_cancel_under_submission_db_lock_does_not_block_event_loop(c2_r4_env):
    conv_root, rt_dir = c2_r4_env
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
        },
    )
    entered_create = threading.Event()
    ids: list[str] = []

    with TestClient(app) as client:
        adapter = app.state.v2_async_adapter
        orig_create = adapter.store.create

        def _watch_create(**kw):
            ids.append(kw["submission_id"])
            entered_create.set()
            return orig_create(**kw)

        lock_conn = sqlite3.connect(str(adapter.store.db_path), isolation_level=None, check_same_thread=False)
        lock_conn.execute("BEGIN IMMEDIATE")
        metrics: dict[str, Any] = {}
        try:

            async def _trial():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 3300)),
                    base_url="http://test.invalid",
                ) as ac:
                    t0 = 0.0

                    async def _health_probe():
                        await asyncio.sleep(0.025)
                        metrics["wakeup"] = time.perf_counter() - t0
                        z = await ac.get("/healthz")
                        metrics["health_status"] = z.status_code
                        metrics["health_elapsed"] = time.perf_counter() - t0

                    job = asyncio.create_task(
                        ac.post(
                            "/api/v2/ask/async",
                            headers={"X-Demo-Role": "ops", "X-Demo-Subject": "ops-loop"},
                            json={"query": METRIC_M11_OPS_Q, "thread_id": "t-loop"},
                        )
                    )
                    for _ in range(500):
                        if entered_create.is_set():
                            break
                        await asyncio.sleep(0.002)
                    assert entered_create.is_set()
                    timer = threading.Timer(1.0, lock_conn.close)
                    timer.start()
                    t0 = time.perf_counter()
                    probe = asyncio.create_task(_health_probe())
                    await asyncio.sleep(0)
                    job.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await job
                    metrics["cancelled"] = time.perf_counter() - t0
                    await probe
                    timer.join(timeout=2.0)

            with patch.object(adapter.store, "create", _watch_create):
                asyncio.run(_trial())
        finally:
            try:
                lock_conn.close()
            except Exception:
                pass

        assert metrics["health_status"] == 200
        assert metrics["wakeup"] < 0.35, f"Event loop blocked on cancel: {metrics}"
        assert metrics["health_elapsed"] < 0.45, f"/healthz delayed by cancel: {metrics}"
        assert plans == []
        r = client.get(
            f"/api/v2/result/{ids[0]}",
            headers={"X-Demo-Role": "ops", "X-Demo-Subject": "ops-loop"},
        )
        assert r.status_code == 404


# ---------------------------------------------------------------------------
# 2. Register-Before-Execute & Concurrent Overlapping Adapter Initialization
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["cancel_before_register", "raise_before_register"])
def test_register_before_execute_prevents_pre_registration_work(c2_r4_env, mode):
    conv_root, rt_dir = c2_r4_env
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
        },
    )
    worker_started = threading.Event()
    engine_entered = threading.Event()
    release_submit = threading.Event()
    ids: list[str] = []
    hdr = {"X-Demo-Role": "ops", "X-Demo-Subject": f"ops-rbe-{mode}"}

    with TestClient(app) as client:
        adapter = app.state.v2_async_adapter
        orig_create = adapter.store.create
        orig_submit = adapter._executor.submit
        orig_run = adapter._run_worker
        orig_execute = adapter.engine.execute

        def _create(**kw):
            ids.append(kw["submission_id"])
            return orig_create(**kw)

        def _worker(*args):
            worker_started.set()
            return orig_run(*args)

        def _execute(*args, **kw):
            engine_entered.set()
            return orig_execute(*args, **kw)

        def _submit(*args):
            fut = orig_submit(*args)
            assert worker_started.wait(timeout=4.0)
            # Even after worker thread is actively running, it MUST NOT enter engine.execute before registration!
            time.sleep(0.08)
            assert not engine_entered.is_set(), "Worker entered engine.execute before registration completed!"
            if mode == "raise_before_register":
                raise RuntimeError("synthetic-r4-submit-fault")
            assert release_submit.wait(timeout=5.0)
            return fut

        async def _run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 3335), raise_app_exceptions=False),
                base_url="http://test.invalid",
            ) as ac:
                job = asyncio.create_task(
                    ac.post("/api/v2/ask/async", headers=hdr, json={"query": METRIC_M11_OPS_Q, "thread_id": "t-rbe"})
                )
                if mode == "cancel_before_register":
                    for _ in range(300):
                        if worker_started.is_set():
                            break
                        await asyncio.sleep(0.01)
                    assert worker_started.is_set()
                    job.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await job
                    release_submit.set()
                else:
                    resp = await job
                    assert resp.status_code == 503
                    assert "synthetic-r4-submit-fault" not in resp.text

        with (
            patch.object(adapter.store, "create", _create),
            patch.object(adapter._executor, "submit", _submit),
            patch.object(adapter, "_run_worker", _worker),
            patch.object(adapter.engine, "execute", _execute),
        ):
            asyncio.run(_run())

        for _ in range(100):
            if not adapter._active_futures and not adapter._inflight_submits:
                break
            time.sleep(0.02)

        assert not engine_entered.is_set()
        assert plans == []
        with sqlite3.connect(str(rt_dir / "v2_state" / "v2_sessions.sqlite")) as db:
            assert db.execute("SELECT COUNT(*) FROM v2_sessions").fetchone()[0] == 0
        assert client.get(f"/api/v2/result/{ids[0]}", headers=hdr).status_code == 503
        assert (
            client.get(
                f"/api/v2/result/{ids[0]}", headers={"X-Demo-Role": "ops", "X-Demo-Subject": "other"}
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v2/result/{ids[0]}", headers={"X-Demo-Role": "manager", "X-Demo-Subject": hdr["X-Demo-Subject"]}
            ).status_code
            == 403
        )


def test_concurrent_overlapping_adapter_init_never_kills_newly_registered_adapter(c2_r4_env):
    conv_root, rt_dir = c2_r4_env
    gate = threading.Event()
    resume = threading.Event()
    entered_kb = threading.Event()
    release_kb = threading.Event()

    class _SlowKb:
        def capabilities(self):
            return {"kb_version": "commerce-kb-514-v1", "entry_count": 53}

        def query(self, *a, **kw):
            entered_kb.set()
            assert release_kb.wait(timeout=15.0)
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
    hdr_an = {"X-Demo-Role": "analyst", "X-Demo-Subject": "an-concurrent"}
    hdr_ops = {"X-Demo-Role": "ops", "X-Demo-Subject": "an-concurrent"}
    hdr_other = {"X-Demo-Role": "analyst", "X-Demo-Subject": "other"}

    with TestClient(app) as client:
        a = app.state.v2_async_adapter
        db_path = a.store.db_path
        b_store = AsyncSubmissionStore(db_path)
        prev_fail = b_store.fail_all_pending

        def _gated_fail(**kw):
            if "exclude_instance_ids" in kw:
                gate.set()
                assert resume.wait(timeout=8.0)
            return prev_fail(**kw)

        def _spawn(st):
            return AsyncUnifiedV2Adapter(a.engine, st, a.audit_log, auth_provider=app.state.v2_auth_provider)

        with patch.object(b_store, "fail_all_pending", _gated_fail), ThreadPoolExecutor(1) as pool:
            fut = pool.submit(_spawn, b_store)
            assert gate.wait(timeout=4.0)
            # Register Adapter C AFTER Adapter B already took its initial snapshot, then submit active job!
            other = _spawn(AsyncSubmissionStore(db_path))
            try:
                st, body = asyncio.run(
                    other.submit_async(
                        headers=hdr_an,
                        client_host="127.0.0.1",
                        payload={"query": "请解释 M11 的计算公式。", "thread_id": "t-conc"},
                    )
                )
                assert st == 200
                sid = body["submission_id"]
                assert entered_kb.wait(timeout=4.0)

                resume.set()
                b = fut.result(timeout=5.0)
                try:
                    # Adapter B MUST read live set AFTER BEGIN IMMEDIATE and NOT kill Adapter C's active row!
                    assert b.recovered_on_startup == 0
                    assert client.get(f"/api/v2/result/{sid}", headers=hdr_an).json()["status"] == "pending"
                    assert client.get(f"/api/v2/result/{sid}", headers=hdr_ops).status_code == 403
                    assert client.get(f"/api/v2/result/{sid}", headers=hdr_other).status_code == 403

                    release_kb.set()
                    code, res = _poll_v2_async(client, sid, hdr_an)
                    assert code == 200 and res["status"] == "fallback"
                finally:
                    b.shutdown()
            finally:
                release_kb.set()
                other.shutdown()

        # Startup recovery failure MUST clean up _LIVE_ADAPTERS without leaking stale instance ID
        db_key = _db_registry_key(db_path)
        before_ids = set(_LIVE_ADAPTERS.get(db_key, ()))
        bad_store = AsyncSubmissionStore(db_path)
        with patch.object(bad_store, "fail_all_pending", side_effect=sqlite3.OperationalError("locked")):
            with pytest.raises(sqlite3.OperationalError):
                AsyncUnifiedV2Adapter(a.engine, bad_store, a.audit_log, auth_provider=app.state.v2_auth_provider)
        assert set(_LIVE_ADAPTERS.get(db_key, ())) == before_ids


# ---------------------------------------------------------------------------
# 3. Manager M11 Policy: Pure Variants Allowed, Contextual Mixed Denied Before KB
# ---------------------------------------------------------------------------


def test_manager_m11_pure_variants_and_contextual_mixed_followups_zero_kb_leak(c2_r4_env):
    conv_root, rt_dir = c2_r4_env
    dw, plans = _make_fake_doris()
    kb, reader_queries = _make_m11_spy_kb()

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
    mgr = {"X-Demo-Role": "manager", "X-Demo-Subject": "mgr-r4"}
    ops = {"X-Demo-Role": "ops", "X-Demo-Subject": "ops-r4"}
    an = {"X-Demo-Role": "analyst", "X-Demo-Subject": "an-r4"}

    def _ask_both(client: TestClient, query: str, headers: dict[str, str], tid: str):
        r_sync = client.post("/api/v2/ask", json={"query": query, "thread_id": f"{tid}-s"}, headers=headers)
        assert r_sync.status_code == 200
        sub = client.post("/api/v2/ask/async", json={"query": query, "thread_id": f"{tid}-a"}, headers=headers).json()[
            "submission_id"
        ]
        st, r_async = _poll_v2_async(client, sub, headers)
        assert st == 200
        return r_sync.json(), r_async

    with TestClient(app) as client:
        # 1. Pure definition & formula variants (including previously over-blocked phrasings) -> answered
        pure_queries = [
            "请给出 M11 的计算公式。",
            "请说明 M11 的定义。",
            "请列出 M11 的计算公式。",
            "请问 M11 的计算公式是什么？",
            "M11 如何计算？",
            "M11 计算公式是什么？",
            "M11 的定义是什么？",
            "M11 的定义和计算公式是什么？",
            "请解释 M11 的计算公式。",
            "品类销售贡献的计算公式是什么？",
        ]
        for idx, q in enumerate(pure_queries):
            assert is_pure_real_concept_query(q) is True, q
            plans.clear()
            reader_queries.clear()
            s, a = _ask_both(client, q, mgr, f"pure-{idx}")
            assert s["status"] == a["status"] == "answered", (q, s["status"], a["status"])
            assert not s["rows"] and not a["rows"]
            assert len(s["evidence"]) == len(a["evidence"]) == 1
            assert "类别商品金额 / 全平台商品金额" in s["answer"]
            assert "类别商品金额 / 全平台商品金额" in a["answer"]
            assert plans == [] and len(reader_queries) == 2

        # 2. Direct mixed queries -> explicit denied with ZERO KB reader calls and ZERO Doris plans
        direct_mixed = [
            "请解释 M11 的公式和同期实际占比。",
            "M11 计算公式及同期销售额",
            "M11 的计算公式和同期 M02 订单数",
            "给出2018年7月 M11 金额及同期 M01 商品销售额",
            "M11 的计算公式和实际销售额",
            "请解释 M11 的公式，并列出同期品类占比",
            "请解释 M11 的公式和占比",
            "请解释 M11 的公式及品类实绩。",
        ]
        for idx, q in enumerate(direct_mixed):
            assert is_pure_real_concept_query(q) is False, q
            plans.clear()
            reader_queries.clear()
            s, a = _ask_both(client, q, mgr, f"dmix-{idx}")
            assert s["status"] == a["status"] == "denied", (q, s["status"], a["status"])
            assert not s["rows"] and not s["evidence"] and not a["rows"] and not a["evidence"]
            assert plans == [] and reader_queries == []

        # 3. Multi-turn (M01 -> M11 formula -> follow-up):
        #    - Pure contextual formula follow-ups -> answered
        #    - Contextual mixed/anaphoric value follow-ups -> explicit denied, ZERO KB reader calls!
        #    - Clean whole-site switches (M01 / M02) -> answered!
        def _seed_context(tid: str) -> None:
            for suffix, is_async in (("-s", False), ("-a", True)):
                for seed_q in (METRIC_M01_Q, "M11 的计算公式是什么？"):
                    if not is_async:
                        r = client.post(
                            "/api/v2/ask", json={"query": seed_q, "thread_id": f"{tid}{suffix}"}, headers=mgr
                        )
                        assert r.status_code == 200 and r.json()["status"] == "answered"
                    else:
                        sid = client.post(
                            "/api/v2/ask/async", json={"query": seed_q, "thread_id": f"{tid}{suffix}"}, headers=mgr
                        ).json()["submission_id"]
                        st, body = _poll_v2_async(client, sid, mgr)
                        assert st == 200 and body["status"] == "answered"

        for idx, q in enumerate(["请解释它的计算公式。", "它的计算公式是什么？", "请给出 M11 的计算公式。"]):
            tid = f"ctx-ok-{idx}"
            _seed_context(tid)
            assert is_pure_real_concept_query(q) is True, q
            plans.clear()
            reader_queries.clear()
            s, a = _ask_both(client, q, mgr, tid)
            assert s["status"] == a["status"] == "answered", (q, s, a)
            assert not s["rows"] and not a["rows"] and plans == [] and len(reader_queries) == 2

        contextual_mixed_denied = [
            "请解释它的计算公式，并告诉我同期占比是多少？",
            "请解释它的计算公式，并告诉我同期占比有多大。",
            "请解释它的计算公式，并告诉我同期占比。",
            "请解释它的公式，同时报出同期占比。",
            "请解释它的公式，顺便报出同期的百分比。",
            "那它的实际值和同期 M01 商品销售额是多少？",
            "那同期金额和全站订单数呢？",
            "它的实际值和 M02 同期订单数是多少？",
            "那它的实际销售额和同期 M01 呢？",
            "请解释它的公式，并给出上期实值。",
            "那它的公式和同期实绩呢？",
            "它的公式和占比",
        ]
        for idx, q in enumerate(contextual_mixed_denied):
            tid = f"ctx-den-{idx}"
            _seed_context(tid)
            assert is_pure_real_concept_query(q) is False, q
            plans.clear()
            reader_queries.clear()
            s, a = _ask_both(client, q, mgr, tid)
            assert s["status"] == a["status"] == "denied", (q, s["status"], a["status"])
            assert not s["rows"] and not s["evidence"] and not a["rows"] and not a["evidence"]
            assert plans == [] and reader_queries == [], f"Restricted mixed follow-up reached downstream: {q}"

        # Clean switches to authorized whole-site metrics after M11 formula still succeed
        for idx, (q, expected_code) in enumerate([("2018年7月 M02 有效订单数是多少？", "M02"), (METRIC_M01_Q, "M01")]):
            tid = f"ctx-sw-{idx}"
            _seed_context(tid)
            plans.clear()
            s, a = _ask_both(client, q, mgr, tid)
            assert s["status"] == a["status"] == "answered"
            assert len(s["rows"]) == len(a["rows"]) == 1
            assert [p["metric_code"] for p in plans] == [expected_code, expected_code]

        # Controls: ops authorized M11 (no whole-site total/share), analyst M11+M01, ops M01 denied
        plans.clear()
        s_ops, a_ops = _ask_both(client, METRIC_M11_OPS_Q, ops, "ctrl-ops-m11")
        assert s_ops["status"] == a_ops["status"] == "answered" and len(s_ops["rows"]) == 1
        assert "month_total" not in json.dumps(s_ops) and "share" not in s_ops["rows"][0]
        assert [p["params"]["category"] for p in plans] == ["housewares", "housewares"]

        s_ops_m01, a_ops_m01 = _ask_both(client, METRIC_M01_Q, ops, "ctrl-ops-m01")
        assert s_ops_m01["status"] == a_ops_m01["status"] == "denied"

        s_an_m11, a_an_m11 = _ask_both(client, METRIC_M11_OPS_Q, an, "ctrl-an-m11")
        assert s_an_m11["status"] == a_an_m11["status"] == "answered"


def test_submission_pre_commit_pause_across_shutdown_blocked_by_sqlite_authorizer(c2_r4_env):
    conv_root, rt_dir = c2_r4_env
    dw, _ = _make_fake_doris()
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
    import services.answer_v2.adapters as adapters_mod

    lines = Path(adapters_mod.__file__).read_text("utf-8-sig").splitlines()
    in_complete = False
    commit_lineno = -1
    for idx, line in enumerate(lines, 1):
        if "def complete_if_pending(" in line:
            in_complete = True
        elif in_complete and 'conn.execute("COMMIT")' in line:
            commit_lineno = idx
            break
    assert commit_lineno > 0

    entered = threading.Event()
    leave = threading.Event()

    def _trace(frame, event, arg):
        if (
            event == "line"
            and frame.f_code.co_name == "complete_if_pending"
            and frame.f_globals.get("__name__") == "services.answer_v2.adapters"
            and frame.f_lineno == commit_lineno
            and frame.f_locals.get("http_status") == 200
        ):
            entered.set()
            assert leave.wait(timeout=6.0)
        return _trace if frame.f_globals.get("__name__") == "services.answer_v2.adapters" else None

    hdr = {"X-Demo-Role": "ops", "X-Demo-Subject": "ops-sub-pc"}
    threading.settrace(_trace)
    try:
        with TestClient(app) as client:
            adapter = app.state.v2_async_adapter
            sub_id = client.post(
                "/api/v2/ask/async",
                json={"query": METRIC_M11_OPS_Q, "thread_id": "t-sub-pc"},
                headers=hdr,
            ).json()["submission_id"]
            assert entered.wait(timeout=4.0)
        stats = app.state.v2_last_shutdown
        assert stats["clean_drain"] is False
        leave.set()
        for _ in range(100):
            if not adapter._active_futures:
                break
            time.sleep(0.02)
    finally:
        leave.set()
        threading.settrace(None)

    row = adapter.store.get(sub_id)
    assert row is not None and row["http_status"] != 200
    assert (
        sum(e.get("http_status") == 200 and e.get("submission_id") == sub_id for e in adapter.audit_log.snapshot()) == 0
    )


def test_aborted_in_flight_engine_never_starts_new_downstream_calls(c2_r4_env):
    conv_root, rt_dir = c2_r4_env
    dw, plans = _make_fake_doris()
    kb, reader_queries = _make_m11_spy_kb()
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
    with TestClient(app):
        engine = app.state.v2_engine
        aborted = threading.Event()
        aborted.set()
        code1, resp1, audit1 = engine.execute(
            role_header="ops",
            query=METRIC_M11_OPS_Q,
            thread_id="t-abort-dw",
            should_abort=aborted.is_set,
        )
        assert code1 == 503 and resp1["status"] == "error" and audit1.get("aborted") is True
        code2, resp2, audit2 = engine.execute(
            role_header="manager",
            query="请给出 M11 的计算公式。",
            thread_id="t-abort-kb",
            should_abort=aborted.is_set,
        )
        assert code2 == 503 and resp2["status"] == "error" and audit2.get("aborted") is True
        assert plans == [] and reader_queries == []


@pytest.mark.parametrize("when", ["raise_before", "raise_after"])
def test_store_create_exception_never_swallowed_and_compensates_post_commit(c2_r4_env, when):
    conv_root, rt_dir = c2_r4_env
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
        },
    )
    ids: list[str] = []
    hdr = {"X-Demo-Role": "ops", "X-Demo-Subject": f"ops-exc-{when}"}
    with TestClient(app, raise_server_exceptions=False) as client:
        adapter = app.state.v2_async_adapter
        orig_create = adapter.store.create

        def _fault_create(**kw):
            ids.append(kw["submission_id"])
            if when == "raise_before":
                raise RuntimeError("synthetic-db-fault")
            orig_create(**kw)
            raise RuntimeError("synthetic-db-fault")

        with patch.object(adapter.store, "create", _fault_create):
            resp = client.post(
                "/api/v2/ask/async",
                headers=hdr,
                json={"query": METRIC_M11_OPS_Q, "thread_id": "t-exc"},
            )
        assert resp.status_code == 500
        assert "synthetic-db-fault" not in resp.text
        assert plans == []
        poll = client.get(f"/api/v2/result/{ids[0]}", headers=hdr)
        if when == "raise_before":
            assert poll.status_code == 404
        else:
            assert poll.status_code == 503 and poll.json()["status"] == "error"
