"""Stage C2 integration test suite for `api/unified_ui_app.py` + `api/answer_v2_integration.py`.

Covers:
1. Single feature flag `COMMERCE_ENABLE_V2` (default 0, toggle 0 -> 1 -> 0, invalid fail-closed).
2. V2=0 exact V1 compatibility (zero V2 imports/routes/state writes, `/unified` -> `/static/unified/index.html`).
3. V2=1 mount contract (`/unified` & `/v2` -> `/static/v2/index.html`, `/static/unified` preserved,
   root `/` NOT mounted, exact 4 `/api/v2/*` routes, V1 API default-compatible without extra login).
4. Binding (`verify_binding`) & port guard (`assert_port_free`) preserved fail-closed.
5. Lifespan startup/shutdown ordering (`V1 start -> V2 start -> yield -> V2 shutdown -> V1 shutdown`).
6. Real isolated `UnifiedRuntime` + `InProcessV1Delegate` reachable paths (no HTTP callbacks,
   no self-loop): boundary short-circuit, real commerce report delivery sync/async/reuse/tamper,
   `v1_web_research` reachable path, qualitative default pre-dispatch fallback.
7. Concurrency, non-blocking `/healthz`, cancellation & shutdown cleanup (zero orphan `pending`).
8. C1 security invariants preserved in C2 (auth pre-body 403, ownership 403, ops M11 column
   stripping, configurable ops categories, synthetic corpus hard-disabled, hmac_token mode).
9. V1 route baseline comparison between V2=0 and V2=1.
"""

from __future__ import annotations

import json
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from api import unified_app, unified_ui_app, unified_ui_router
from services.answer_v2.auth import HmacTokenAuthProvider
from services.answer_v2.nlu_llm import BoundedNluLlmClient
from services.answer_v2.providers.doris_provider import RealDorisWarehouseAdapter
from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter
from services.answer_v2.providers.v1_delegate import InProcessV1Delegate

REPO = Path(__file__).resolve().parents[2]
REVIEW_Q = "评论里买家主要反馈哪些问题"
METRIC_M11_OPS_Q = "查询 2018年7月 M11 housewares 品类销售额。"
METRIC_M01_Q = "2018年7月 M01 商品销售额是多少？"


def _make_fake_doris() -> tuple[RealDorisWarehouseAdapter, list[dict[str, Any]]]:
    plans: list[dict[str, Any]] = []
    snapshot = {
        "registry_sha256": "c5828d11e498d56bd114b0ae9bbe70058030e39a71a500685866a927e12a7e8b",
        "parent": {
            "db": "commerce_dw_cand_g514423729791",
            "data_version": "514423729791a8eb73e88c7bbfca4795",
            "manifest_sha256": "bba39105016521ce3846fc10e0b9511d",
        },
    }

    def _exec(plan: dict[str, Any], *, connection_factory=None) -> dict[str, Any]:
        plans.append(dict(plan))
        code = plan["metric_code"]
        params = plan.get("params") or {}
        if code == "M11":
            cat = params.get("category") or "housewares"
            return {
                "metric_code": "M11",
                "rows": [
                    {
                        "result_index": 0,
                        "ym": "2018-07",
                        "category": cat,
                        "translated_flag": 1,
                        "amount": 62583.30,
                        "month_total": 867953.46,
                        "share": 0.072104,
                        "value": 0.072104,
                        "numerator": 62583.30,
                        "denominator": 867953.46,
                    }
                ],
            }
        return {
            "metric_code": code,
            "rows": [{"result_index": 0, "revenue": 867953.46, "orders": 6159, "value": 867953.46}],
        }

    adapter = RealDorisWarehouseAdapter(
        connection_factory=lambda: object(),
        execute_plan_fn=_exec,
        binding_snapshot_fn=lambda: snapshot,
        require_same_fn=lambda a, b: None,
    )
    return adapter, plans


def _make_fake_ragflow() -> RealRagflowKnowledgeAdapter:
    class _FakeReader:
        def capabilities(self) -> dict[str, Any]:
            return {"kb_version": "commerce-kb-514-v1", "entry_count": 53}

        def query(self, ktype: str, question: str, *, top_k: int = 5, similarity_threshold: float = 0.2):
            return {
                "entries": [],
                "provenance": {"namespace": "kb514", "kb_version": "commerce-kb-514-v1", "release_seq": 1},
            }

    return RealRagflowKnowledgeAdapter(kb_reader_factory=lambda: _FakeReader())


def _poll_v2_async(client: TestClient, sub_id: str, headers: dict[str, str], *, max_polls: int = 400):
    for _ in range(max_polls):
        resp = client.get(f"/api/v2/result/{sub_id}", headers=headers)
        if resp.status_code != 200:
            return resp.status_code, resp.json()
        data = resp.json()
        if data.get("status") != "pending":
            return resp.status_code, data
        time.sleep(0.01)
    raise AssertionError(f"V2 async submission {sub_id} timed out")


@pytest.fixture
def isolated_env(monkeypatch, tmp_path):
    """Allow isolated ASGI TestClient startup without touching live 8774 port."""
    monkeypatch.setattr(unified_app, "assert_port_free", lambda host, port: None)
    monkeypatch.setattr(unified_ui_router, "_STATE", None)
    monkeypatch.setattr(unified_ui_router.hub, "publish", lambda *a, **kw: None)
    monkeypatch.delenv("COMMERCE_ENABLE_V2", raising=False)
    monkeypatch.delenv("COMMERCE_V2_OPS_ALLOWED_CATEGORIES", raising=False)
    monkeypatch.delenv("COMMERCE_V2_PUBLIC_SOURCE", raising=False)
    monkeypatch.delenv("COMMERCE_V2_AUTH_MODE", raising=False)
    monkeypatch.delenv("COMMERCE_V2_TOKEN_SECRET", raising=False)
    monkeypatch.setenv("INTENT_L3_LLM_ENABLED", "0")
    return tmp_path / "conversations", tmp_path / "runtime"


def _route_signatures(app) -> set[tuple[str, tuple[str, ...]]]:
    sigs: set[tuple[str, tuple[str, ...]]] = set()
    for route in app.routes:
        path = getattr(route, "path", "")
        methods = tuple(sorted(getattr(route, "methods", None) or ()))
        sigs.add((path, methods))
    return sigs


# ---------------------------------------------------------------------------
# 1. Single Toggle 0 -> 1 -> 0, V1 Compatibility & Route Baseline Comparison
# ---------------------------------------------------------------------------


def test_toggle_0_1_0_and_v1_route_baseline(isolated_env, monkeypatch):
    conv_root, rt_dir = isolated_env
    doris, _ = _make_fake_doris()
    ragflow = _make_fake_ragflow()
    nlu = BoundedNluLlmClient(model="glm-5.4", enabled=False)

    # --- Phase A: COMMERCE_ENABLE_V2 unset (default 0) ---
    app_off_1 = unified_ui_app.create_ui_app(conversations_root=conv_root, runtime_dir=rt_dir, model_name="glm-5.4")
    routes_v1 = _route_signatures(app_off_1)
    with TestClient(app_off_1) as client:
        assert client.get("/").status_code == 404
        r_uni = client.get("/unified", follow_redirects=False)
        assert r_uni.status_code == 307 and r_uni.headers["location"] == "/static/unified/index.html"
        assert client.get("/static/unified/index.html").status_code == 200
        assert client.get("/static/unified/app.js").status_code == 200
        assert client.get("/static/unified/styles.css").status_code == 200

        # V2 routes & static MUST NOT exist when OFF
        assert client.get("/v2", follow_redirects=False).status_code == 404
        assert client.get("/static/v2/index.html").status_code == 404
        assert client.get("/api/v2/runtime/info").status_code == 404
        assert client.post("/api/v2/ask", json={"query": "x", "thread_id": "t"}).status_code == 404
        assert client.post("/api/v2/ask/async", json={"query": "x", "thread_id": "t"}).status_code == 404
        assert client.get("/api/v2/result/v2sub_none").status_code == 404

        # V1 health & APIs intact
        hz = client.get("/healthz")
        assert hz.status_code == 200
        hz_json = hz.json()
        assert hz_json["workers"] == 1 and hz_json["process_count"] == 1 and hz_json["active_business"] == 0
        assert client.get("/api/unified/conversations").status_code == 200
        assert not hasattr(app_off_1.state, "v2_enabled")
        assert not hasattr(app_off_1.state, "v2_engine")

    assert not (rt_dir / "v2_state").exists()

    # --- Phase B: COMMERCE_ENABLE_V2=1 ---
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")
    monkeypatch.setattr(unified_ui_router, "_STATE", None)
    app_on = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": doris,
            "ragflow_adapter": ragflow,
            "nlu_llm": nlu,
            "enable_v1_l3_llm": False,
        },
    )
    routes_v2 = _route_signatures(app_on)
    # Exact route diff: ALL V1 routes preserved; ONLY the 6 C2 additions exist; NO "/" root mount!
    assert routes_v1 <= routes_v2
    added_paths = {p for p, _ in (routes_v2 - routes_v1)}
    assert added_paths == {
        "/v2",
        "/static/v2",
        "/api/v2/ask",
        "/api/v2/ask/async",
        "/api/v2/result/{submission_id}",
        "/api/v2/runtime/info",
    }
    assert not any(p == "/" for p, _ in routes_v2)

    with TestClient(app_on) as client:
        assert client.get("/").status_code == 404
        r_uni = client.get("/unified", follow_redirects=False)
        assert r_uni.status_code == 307 and r_uni.headers["location"] == "/static/v2/index.html"
        r_v2 = client.get("/v2", follow_redirects=False)
        assert r_v2.status_code == 307 and r_v2.headers["location"] == "/static/v2/index.html"
        assert client.get("/static/v2/index.html").status_code == 200
        # Original static files preserved!
        assert client.get("/static/unified/index.html").status_code == 200
        assert client.get("/static/unified/app.js").status_code == 200
        assert client.get("/static/unified/styles.css").status_code == 200

        # Runtime info contract (anonymous 403, authenticated 200 minimal role-scoped)
        assert client.get("/api/v2/runtime/info").status_code == 403
        info_resp = client.get("/api/v2/runtime/info", headers={"X-Demo-Role": "analyst"})
        assert info_resp.status_code == 200
        assert "no-store" in info_resp.headers.get("cache-control", "").lower()
        info = info_resp.json()
        assert info["stage"] == "C2"
        assert info["runtime_mode"] == "real"
        assert info["auth_mode"] == "dev_demo_header"
        assert info["role"] == "analyst"
        assert "state_dir" not in info
        assert "ops_allowed_categories" not in info
        assert "doris_current_user" not in info
        info_ops = client.get("/api/v2/runtime/info", headers={"X-Demo-Role": "ops"}).json()
        assert info_ops["role"] == "ops"
        assert info_ops["allowed_categories"] == ["bed_bath_table", "housewares"]
        assert Path(app_on.state.v2_state_dir) == (rt_dir / "v2_state").resolve()

        # V1 original APIs still accessible without extra forced login
        assert client.get("/healthz").status_code == 200
        assert client.get("/api/unified/conversations").status_code == 200

        # V2 state isolated under runtime_dir/v2_state/
        assert (rt_dir / "v2_state" / "v2_sessions.sqlite").is_file()
        assert (rt_dir / "v2_state" / "v2_async_submissions.sqlite").is_file()
        assert isinstance(app_on.state.v2_v1_delegate, InProcessV1Delegate)
        assert app_on.state.v2_v1_delegate.runtime is app_on.state.runtime

        # Quick V2 sync + async smoke
        hdr = {"X-Demo-Role": "ops", "X-Demo-Subject": "ops-u1"}
        r_sync = client.post("/api/v2/ask", json={"query": METRIC_M11_OPS_Q, "thread_id": "t-c2"}, headers=hdr)
        assert r_sync.status_code == 200
        assert r_sync.json()["status"] == "answered"
        assert "month_total" not in json.dumps(r_sync.json())
        sub_id = client.post(
            "/api/v2/ask/async", json={"query": METRIC_M11_OPS_Q, "thread_id": "t-c2"}, headers=hdr
        ).json()["submission_id"]
        st_code, async_res = _poll_v2_async(client, sub_id, hdr)
        assert st_code == 200 and async_res["status"] == "answered"

    # --- Phase C: Rollback back to COMMERCE_ENABLE_V2=0 ---
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "0")
    monkeypatch.setattr(unified_ui_router, "_STATE", None)
    app_off_2 = unified_ui_app.create_ui_app(conversations_root=conv_root, runtime_dir=rt_dir, model_name="glm-5.4")
    assert _route_signatures(app_off_2) == routes_v1
    with TestClient(app_off_2) as client:
        r_uni = client.get("/unified", follow_redirects=False)
        assert r_uni.status_code == 307 and r_uni.headers["location"] == "/static/unified/index.html"
        assert client.get("/v2", follow_redirects=False).status_code == 404
        assert client.get("/static/v2/index.html").status_code == 404
        assert client.get("/api/v2/runtime/info").status_code == 404
        assert client.get("/healthz").status_code == 200
        assert client.get("/api/unified/conversations").status_code == 200


def test_v2_off_imports_zero_v2_modules_in_clean_subprocess(tmp_path):
    """Prove COMMERCE_ENABLE_V2=0 does not import any services.answer_v2 or api.answer_v2_* module."""
    code = (
        "import os, sys; "
        "os.environ['COMMERCE_ENABLE_V2'] = '0'; "
        "from api import unified_ui_app; "
        f"app = unified_ui_app.create_ui_app(conversations_root={str(tmp_path / 'c')!r}, "
        f"runtime_dir={str(tmp_path / 'r')!r}); "
        "bad = [m for m in sys.modules if 'answer_v2' in m]; "
        "assert not bad, f'V2 modules imported when disabled: {bad}'; "
        f"assert not (unified_ui_app.Path({str(tmp_path / 'r')!r}) / 'v2_state').exists(); "
        "print('ZERO_V2_IMPORTS_OK')"
    )
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert "ZERO_V2_IMPORTS_OK" in proc.stdout


@pytest.mark.parametrize("bad_val", ["true", "false", "yes", "2", "on"])
def test_invalid_toggle_value_fails_closed(isolated_env, monkeypatch, bad_val):
    conv_root, rt_dir = isolated_env
    monkeypatch.setenv("COMMERCE_ENABLE_V2", bad_val)
    with pytest.raises(ValueError, match="COMMERCE_ENABLE_V2"):
        unified_ui_app.create_ui_app(conversations_root=conv_root, runtime_dir=rt_dir)


def test_invalid_v2_configs_fail_closed_before_state_write(isolated_env, monkeypatch, tmp_path):
    conv_root, rt_dir = isolated_env
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")

    # 1. Invalid ops categories
    monkeypatch.setenv("COMMERCE_V2_OPS_ALLOWED_CATEGORIES", "bad-cat!")
    with pytest.raises(ValueError, match="COMMERCE_V2_OPS_ALLOWED_CATEGORIES"):
        unified_ui_app.create_ui_app(conversations_root=conv_root, runtime_dir=rt_dir)
    monkeypatch.delenv("COMMERCE_V2_OPS_ALLOWED_CATEGORIES")

    # 2. Forbidden synthetic public source
    monkeypatch.setenv("COMMERCE_V2_PUBLIC_SOURCE", "synthetic")
    with pytest.raises(ValueError, match="COMMERCE_V2_PUBLIC_SOURCE"):
        unified_ui_app.create_ui_app(conversations_root=conv_root, runtime_dir=rt_dir)
    monkeypatch.delenv("COMMERCE_V2_PUBLIC_SOURCE")

    # 3. Missing static/v2 directory
    with pytest.raises(RuntimeError, match="static/v2"):
        unified_ui_app.create_ui_app(
            conversations_root=conv_root,
            runtime_dir=rt_dir,
            v2_options={"static_v2_dir": tmp_path / "nonexistent_v2"},
        )

    assert not (rt_dir / "v2_state").exists()


# ---------------------------------------------------------------------------
# 2. Real Binding & Port Protection Preserved Fail-Closed
# ---------------------------------------------------------------------------


def test_real_binding_and_port_guard_preserved(tmp_path, monkeypatch):
    # Real selected_binding.json passes unchanged
    binding = unified_app.verify_binding()
    assert binding["host"] == "127.0.0.1"
    assert binding["port"] == 8774
    assert binding["startup_form"] == "single_process_single_worker"

    # Real assert_port_free refuses an occupied ephemeral loopback port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen(1)
        busy_port = occupied.getsockname()[1]
        with pytest.raises(RuntimeError, match="PORT_CONFLICT"):
            unified_app.assert_port_free("127.0.0.1", busy_port)

    # When port check fails inside lifespan with COMMERCE_ENABLE_V2=1, ZERO v2_state is created!
    conv_root, rt_dir = tmp_path / "c", tmp_path / "r"
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")
    monkeypatch.setattr(
        unified_app,
        "assert_port_free",
        lambda host, port: (_ for _ in ()).throw(RuntimeError("PORT_CONFLICT: simulated")),
    )
    app = unified_ui_app.create_ui_app(conversations_root=conv_root, runtime_dir=rt_dir)
    with pytest.raises(RuntimeError, match="PORT_CONFLICT"):
        with TestClient(app):
            pass
    assert not (rt_dir / "v2_state").exists()


# ---------------------------------------------------------------------------
# 3. Lifespan Ordering & Resource Cleanup Guarantees
# ---------------------------------------------------------------------------


def test_lifespan_startup_and_shutdown_order(isolated_env, monkeypatch):
    conv_root, rt_dir = isolated_env
    events: list[str] = []

    orig_runtime_cls = unified_app.UnifiedRuntime

    class _TrackedRuntime(orig_runtime_cls):
        def __init__(self, *a, **kw):
            events.append("v1_runtime_start")
            super().__init__(*a, **kw)

        def shutdown(self) -> None:
            events.append("v1_runtime_shutdown")
            super().shutdown()

    monkeypatch.setattr(unified_app, "UnifiedRuntime", _TrackedRuntime)
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")

    orig_async_shutdown = None

    from services.answer_v2 import adapters as v2_adapters

    orig_async_shutdown = v2_adapters.AsyncUnifiedV2Adapter.shutdown

    def _tracked_v2_shutdown(self, **kw):
        events.append("v2_adapter_shutdown")
        return orig_async_shutdown(self, **kw)

    monkeypatch.setattr(v2_adapters.AsyncUnifiedV2Adapter, "shutdown", _tracked_v2_shutdown)

    doris, _ = _make_fake_doris()
    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        v2_options={
            "doris_adapter": doris,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )
    with TestClient(app) as client:
        events.append("serving")
        assert client.get("/api/v2/runtime/info", headers={"X-Demo-Role": "analyst"}).status_code == 200
        assert app.state.v2_v1_delegate.runtime is app.state.runtime

    assert events == [
        "v1_runtime_start",
        "serving",
        "v2_adapter_shutdown",
        "v1_runtime_shutdown",
    ]


def test_v2_startup_failure_still_shuts_down_v1_runtime(isolated_env, monkeypatch):
    conv_root, rt_dir = isolated_env
    shutdown_called = {"count": 0}
    orig_runtime_cls = unified_app.UnifiedRuntime

    class _TrackedRuntime(orig_runtime_cls):
        def shutdown(self) -> None:
            shutdown_called["count"] += 1
            super().shutdown()

    monkeypatch.setattr(unified_app, "UnifiedRuntime", _TrackedRuntime)
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")

    from api import answer_v2_integration

    monkeypatch.setattr(
        answer_v2_integration,
        "SessionContextStore",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("simulated_v2_init_failure")),
    )
    app = unified_ui_app.create_ui_app(conversations_root=conv_root, runtime_dir=rt_dir)
    with pytest.raises(RuntimeError, match="simulated_v2_init_failure"):
        with TestClient(app):
            pass
    assert shutdown_called["count"] == 1


def test_v2_routes_return_503_before_lifespan(isolated_env, monkeypatch):
    """Directly exercising ASGI without lifespan must fail closed with 503 (never 500)."""
    conv_root, rt_dir = isolated_env
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")
    app = unified_ui_app.create_ui_app(conversations_root=conv_root, runtime_dir=rt_dir)

    import asyncio

    async def _call_without_lifespan():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as ac:
            r1 = await ac.get("/api/v2/runtime/info")
            r2 = await ac.post(
                "/api/v2/ask", json={"query": "hi", "thread_id": "t1"}, headers={"X-Demo-Role": "analyst"}
            )
            r3 = await ac.post(
                "/api/v2/ask/async", json={"query": "hi", "thread_id": "t1"}, headers={"X-Demo-Role": "analyst"}
            )
            r4 = await ac.get("/api/v2/result/v2sub_none", headers={"X-Demo-Role": "analyst"})
            return [r1.status_code, r2.status_code, r3.status_code, r4.status_code]

    codes = asyncio.run(_call_without_lifespan())
    assert codes == [503, 503, 503, 503]


# ---------------------------------------------------------------------------
# 4. Real Isolated UnifiedRuntime + InProcessV1Delegate (Zero HTTP, Zero Self-Loop)
# ---------------------------------------------------------------------------


def _patch_isolated_real_runtime(monkeypatch, rt, *, amounts: dict[str, str] | None = None, delay_s: float = 0.0):
    """Attach isolated controlled commerce dispatcher onto a real UnifiedRuntime (zero external DB/HTTP)."""
    import commerce_bundle_runtime

    monkeypatch.setattr(commerce_bundle_runtime, "resolve_turn_snapshot", lambda *a, **kw: None)
    reports: list[dict[str, Any]] = []
    started = threading.Event()
    release = threading.Event()
    if delay_s <= 0:
        release.set()

    def _execute(space, task, question):
        assert space.tasks.transition(task, "running")
        started.set()
        if delay_s > 0:
            release.wait(timeout=delay_s)
            row = space.tasks.get(task)
            if row and row["cancel_requested"]:
                space.tasks.transition(task, "cancelled")
                return
        val = (amounts or {}).get(question, "123.45")
        report = {
            "task_id": task,
            "chain": "monthly_ops",
            "status": "complete_verified",
            "stats": {
                "monthly": {
                    "executions": [
                        {
                            "columns": ["ym", "revenue"],
                            "rows": [["2018-06", val]],
                            "sql_sha256": "a" * 64,
                        }
                    ],
                    "fixed_params": {"a": "2018-06"},
                }
            },
            "review_summary": "评论反映包装破损。",
        }
        path = space.output_root / task / "report.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report), encoding="utf-8")
        reports.append(report)
        assert space.tasks.transition(task, "succeeded", result_ref=str(path), chain="monthly_ops")

    def _enqueue(space, task, question):
        if delay_s > 0:
            t = threading.Thread(target=_execute, args=(space, task, question), daemon=True)
            t.start()
        else:
            _execute(space, task, question)

    monkeypatch.setattr(rt.dispatcher, "enqueue", _enqueue)
    return reports, started, release


def test_inprocess_v1_delegate_reachable_paths_no_http_no_self_loop(isolated_env, monkeypatch):
    conv_root, rt_dir = isolated_env
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")

    # Prove ZERO outbound network HTTP callbacks via httpx during V2 -> InProcessV1Delegate!
    # (Patch HTTPTransport rather than httpx.Client so Starlette TestClient keeps working.)
    def _forbid_http(*a, **kw):
        raise AssertionError("HTTP callback is forbidden in Stage C2 InProcessV1Delegate")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _forbid_http)

    doris, _ = _make_fake_doris()
    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": doris,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "qualitative_capability": False,
        },
    )

    with TestClient(app) as client:
        reports, _, _ = _patch_isolated_real_runtime(
            monkeypatch, app.state.runtime, amounts={REVIEW_Q: "43.21", "用户评价原文": "65.43"}
        )
        hdr = {"X-Demo-Role": "analyst", "X-Demo-Subject": "an-1"}

        # Path 1: Default qualitative_capability=False degrades before dispatch (0 runtime reports)
        r_deg = client.post("/api/v2/ask", json={"query": REVIEW_Q, "thread_id": "t-deg"}, headers=hdr)
        assert r_deg.status_code == 200
        assert r_deg.json()["status"] == "fallback"
        assert not reports

        # Path 2: Enable qualitative_capability=True -> reaches real isolated UnifiedRuntime in-process!
        app.state.v2_v1_delegate.qualitative_capability = True
        tid = uuid4().hex
        r_sync = client.post("/api/v2/ask", json={"query": REVIEW_Q, "thread_id": tid}, headers=hdr)
        assert r_sync.status_code == 200
        sync_body = r_sync.json()
        assert sync_body["status"] == "answered"
        assert "43.21" in sync_body["answer"]
        assert any(ev["id"].startswith("V1-REF-turn_") for ev in sync_body["evidence"])

        # Async on the SAME thread reuses the verified turn via InProcessV1Delegate (still 1 report!)
        sub_id = client.post("/api/v2/ask/async", json={"query": REVIEW_Q, "thread_id": tid}, headers=hdr).json()[
            "submission_id"
        ]
        code, async_body = _poll_v2_async(client, sub_id, hdr)
        assert code == 200 and async_body["status"] == "answered"
        assert "43.21" in async_body["answer"]
        assert len(reports) == 1

        # Cross-subject & cross-role result access MUST return 403
        assert (
            client.get(
                f"/api/v2/result/{sub_id}", headers={"X-Demo-Role": "analyst", "X-Demo-Subject": "other"}
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v2/result/{sub_id}", headers={"X-Demo-Role": "manager", "X-Demo-Subject": "an-1"}
            ).status_code
            == 403
        )

        # Tampering with answer on in-process delegate MUST be rejected with error & zero evidence
        orig_ask = app.state.runtime.ask

        def _tampered_ask(*a, **kw):
            out = orig_ask(*a, **kw)
            out["answer"] = out["answer"].replace("43.21", "999.99")
            return out

        monkeypatch.setattr(app.state.runtime, "ask", _tampered_ask)
        r_bad = client.post("/api/v2/ask", json={"query": REVIEW_Q, "thread_id": tid}, headers=hdr)
        assert r_bad.status_code == 200
        bad_body = r_bad.json()
        assert bad_body["status"] == "error" and not bad_body["evidence"] and "999.99" not in str(bad_body)
        monkeypatch.setattr(app.state.runtime, "ask", orig_ask)

        # Path 3: Unsupported dimension boundary short-circuit via InProcessV1Delegate
        an_principal = app.state.v2_auth_provider.authenticate(hdr, client_host="127.0.0.1").principal
        boundary_res = app.state.v2_v1_delegate.delegate_sync(
            principal=an_principal,
            scoped_thread_id=uuid4().hex,
            query="查一下当前实时库存和抖音直播间销量",
        )
        assert boundary_res.ok
        assert boundary_res.v1_state == "unsupported_boundary"
        assert boundary_res.guard_status == "refused_boundary"
        assert boundary_res.valid_receipt() is True
        assert boundary_res.to_evidence_items() == []
        mapped_boundary = app.state.v2_engine._map_real_v1_result(an_principal, boundary_res)
        assert mapped_boundary["status"] == "fallback" and not mapped_boundary["evidence"]


def test_inprocess_v1_delegate_research_path(isolated_env, monkeypatch):
    """Verify COMMERCE_V2_PUBLIC_SOURCE=v1_web_research reaches UnifiedRuntime._ask_research in-process."""
    import commerce_bundle_runtime
    from langchain_core.messages import AIMessage

    conv_root, rt_dir = isolated_env
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")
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

    class _FakeResearchRunnable:
        def invoke(self, state, config=None):
            envelope = {
                "capability": "web_research_agent",
                "answer": "巴西电商行业公开参考显示，家居类目处于温和增长态势。",
                "sources": [
                    {
                        "kind": "web",
                        "title": "Brazil E-commerce Industry Report",
                        "url": "https://example.invalid/report",
                        "published_date": "2026-01-01",
                    }
                ],
            }
            return {
                "messages": [AIMessage(content=json.dumps(envelope, ensure_ascii=False))],
                "research_pack": {"results": envelope["sources"]},
            }

    with TestClient(app) as client:
        monkeypatch.setattr(app.state.runtime, "_research_runnable", lambda budget, dl: _FakeResearchRunnable())

        # Analyst reaches in-process research path
        an_hdr = {"X-Demo-Role": "analyst", "X-Demo-Subject": "an-res"}
        q = "外部市场报告里巴西电商行业趋势如何？"
        r_sync = client.post("/api/v2/ask", json={"query": q, "thread_id": "t-res"}, headers=an_hdr)
        assert r_sync.status_code == 200
        body = r_sync.json()
        assert body["status"] == "answered"
        assert "巴西电商" in body["answer"]
        assert any(ev["id"].startswith("V1-REF-turn_") for ev in body["evidence"])

        # ops/manager MUST be blocked pre-delegation (0 research calls)
        for role in ("ops", "manager"):
            r_den = client.post(
                "/api/v2/ask",
                json={"query": q, "thread_id": f"t-{role}"},
                headers={"X-Demo-Role": role, "X-Demo-Subject": f"u-{role}"},
            )
            assert r_den.status_code == 200 and r_den.json()["status"] == "denied"


# ---------------------------------------------------------------------------
# 5. Concurrency, Non-Blocking /healthz, Cancellation & Shutdown Cleanup
# ---------------------------------------------------------------------------


def test_concurrent_requests_and_non_blocking_healthz(isolated_env, monkeypatch):
    conv_root, rt_dir = isolated_env
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")
    doris, _ = _make_fake_doris()

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": doris,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "qualitative_capability": True,
        },
    )

    with TestClient(app) as client:
        _, started, release = _patch_isolated_real_runtime(monkeypatch, app.state.runtime, delay_s=3.0)
        hdr_a = {"X-Demo-Role": "analyst", "X-Demo-Subject": "an-a"}
        hdr_b = {"X-Demo-Role": "ops", "X-Demo-Subject": "ops-b"}

        # Start a slow V1-delegated async task on thread A
        sub_a = client.post("/api/v2/ask/async", json={"query": REVIEW_Q, "thread_id": "thr-a"}, headers=hdr_a).json()[
            "submission_id"
        ]
        assert started.wait(timeout=3.0)

        # While thread A is busy inside InProcessV1Delegate, /healthz AND thread B MUST respond fast!
        t0 = time.monotonic()
        hz = client.get("/healthz")
        r_b = client.post("/api/v2/ask", json={"query": METRIC_M11_OPS_Q, "thread_id": "thr-b"}, headers=hdr_b)
        elapsed = time.monotonic() - t0
        assert hz.status_code == 200
        assert r_b.status_code == 200 and r_b.json()["status"] == "answered"
        assert elapsed < 2.0

        # Release thread A and confirm clean completion
        release.set()
        code, res_a = _poll_v2_async(client, sub_a, hdr_a)
        assert code == 200 and res_a["status"] == "answered"


def test_shutdown_cancels_inflight_v1_task_and_queued_submissions(isolated_env, monkeypatch):
    conv_root, rt_dir = isolated_env
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")
    doris, _ = _make_fake_doris()

    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": doris,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
            "qualitative_capability": True,
            "shutdown_wait_timeout_s": 5.0,
        },
    )

    cancel_calls: list[str] = []
    sub_ids: list[str] = []

    with TestClient(app) as client:
        _, started, _release = _patch_isolated_real_runtime(monkeypatch, app.state.runtime, delay_s=10.0)
        orig_cancel = app.state.runtime.cancel_task

        def _spy_cancel(task_id: str):
            cancel_calls.append(task_id)
            res = orig_cancel(task_id)
            _release.set()
            return res

        monkeypatch.setattr(app.state.runtime, "cancel_task", _spy_cancel)
        hdr = {"X-Demo-Role": "analyst", "X-Demo-Subject": "an-cancel"}
        # Submit 2 requests on the SAME thread: #1 runs & blocks in V1, #2 queues behind session lock
        sub1 = client.post(
            "/api/v2/ask/async", json={"query": REVIEW_Q, "thread_id": "thr-cancel"}, headers=hdr
        ).json()["submission_id"]
        assert started.wait(timeout=3.0)
        sub2 = client.post(
            "/api/v2/ask/async", json={"query": REVIEW_Q, "thread_id": "thr-cancel"}, headers=hdr
        ).json()["submission_id"]
        sub_ids.extend([sub1, sub2])
        # Exiting TestClient triggers lifespan shutdown -> V2 shutdown cancels in-flight V1 task & queued work!

    assert cancel_calls, "Expected InProcessV1Delegate.begin_shutdown() to call runtime.cancel_task()"

    # Verify zero orphan `pending` rows remain in v2_async_submissions.sqlite after shutdown
    db_path = rt_dir / "v2_state" / "v2_async_submissions.sqlite"
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT submission_id, state, http_status FROM v2_async_submissions ORDER BY created_at_utc"
        ).fetchall()
    finally:
        conn.close()
    assert len(rows) == 2
    assert all(r[1] == "done" for r in rows), f"Orphan pending rows after shutdown: {rows}"


# ---------------------------------------------------------------------------
# 6. Security Controls Preserved in C2 (Custom Ops Categories, Auth, HMAC)
# ---------------------------------------------------------------------------


def test_c2_security_controls_custom_ops_and_hmac(isolated_env, monkeypatch):
    conv_root, rt_dir = isolated_env
    monkeypatch.setenv("COMMERCE_ENABLE_V2", "1")
    monkeypatch.setenv("COMMERCE_V2_OPS_ALLOWED_CATEGORIES", "health_beauty")
    monkeypatch.setenv("COMMERCE_V2_AUTH_MODE", "hmac_token")
    monkeypatch.setenv("COMMERCE_V2_TOKEN_SECRET", "test-c2-secret-value-not-prod")

    doris, plans = _make_fake_doris()
    app = unified_ui_app.create_ui_app(
        conversations_root=conv_root,
        runtime_dir=rt_dir,
        model_name="glm-5.4",
        v2_options={
            "doris_adapter": doris,
            "ragflow_adapter": _make_fake_ragflow(),
            "nlu_llm": BoundedNluLlmClient(enabled=False),
            "enable_v1_l3_llm": False,
        },
    )

    provider = HmacTokenAuthProvider(
        secret="test-c2-secret-value-not-prod",
        default_ops_categories=frozenset({"health_beauty"}),
    )
    ops_tok = provider.issue_token(subject_id="ops-hb", role="ops")
    mgr_tok = provider.issue_token(subject_id="mgr-1", role="manager")

    with TestClient(app) as client:
        assert client.get("/api/v2/runtime/info").status_code == 403
        assert client.get("/api/v2/runtime/info", headers={"X-Demo-Role": "analyst"}).status_code == 403
        info = client.get("/api/v2/runtime/info", headers={"Authorization": f"Bearer {ops_tok}"}).json()
        assert info["auth_mode"] == "hmac_token"
        assert info["role"] == "ops"
        assert info["allowed_categories"] == ["health_beauty"]
        assert "state_dir" not in info and "ops_allowed_categories" not in info

        # Plain X-Demo-Role MUST be rejected in hmac_token mode with 403 & 0 Doris calls
        r_forged = client.post(
            "/api/v2/ask",
            json={"query": METRIC_M01_Q, "thread_id": "t-f"},
            headers={"X-Demo-Role": "analyst"},
        )
        assert r_forged.status_code == 403 and not plans

        # ops with configured health_beauty allowed -> M11 health_beauty works, housewares denied (0 Doris)
        r_den = client.post(
            "/api/v2/ask",
            json={"query": METRIC_M11_OPS_Q, "thread_id": "t-o1"},
            headers={"Authorization": f"Bearer {ops_tok}"},
        )
        assert r_den.status_code == 200 and r_den.json()["status"] == "denied" and not plans

        r_ok = client.post(
            "/api/v2/ask",
            json={"query": "查询 2018年7月 M11 health_beauty 品类销售额。", "thread_id": "t-o2"},
            headers={"Authorization": f"Bearer {ops_tok}"},
        )
        assert r_ok.status_code == 200 and r_ok.json()["status"] == "answered"
        assert [p["params"]["category"] for p in plans] == ["health_beauty"]
        assert "month_total" not in json.dumps(r_ok.json())

        # manager asking M11 denied with 0 additional Doris calls
        plans.clear()
        r_mgr_den = client.post(
            "/api/v2/ask",
            json={"query": METRIC_M11_OPS_Q, "thread_id": "t-m1"},
            headers={"Authorization": f"Bearer {mgr_tok}"},
        )
        assert r_mgr_den.status_code == 200 and r_mgr_den.json()["status"] == "denied" and not plans
