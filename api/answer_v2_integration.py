"""Stage C2 in-process Answer V2 assembly for `api/unified_ui_app.py`.

Design invariants (Stage C2 decision):
- Controlled solely by `COMMERCE_ENABLE_V2` (default `0`; only imported/invoked when `1`).
- Preserves `api/unified_app.create_app` binding verification, port guard, single worker,
  V1 routes (`/api/unified/*`, `/api/task`, `/ws/*`, `/healthz`), and `static/unified/`.
- Mounts ONLY `/v2`, `/static/v2`, and the 4 existing `/api/v2/*` endpoints
  (`/api/v2/ask`, `/api/v2/ask/async`, `/api/v2/result/{submission_id}`,
  `/api/v2/runtime/info`). NEVER mounts root path `/`.
- Lifespan ordering:
  1. Startup: enter base V1 lifespan first (`assert_port_free` + `UnifiedRuntime` ->
     `app.state.runtime`), then initialize V2 state & `InProcessV1Delegate(app.state.runtime)`.
     If base startup fails, zero V2 state files/directories are created.
  2. Shutdown: stop & drain V2 async workers and cancel in-flight V1 tasks first while
     `app.state.runtime` is still live, then exit base V1 lifespan (`runtime.shutdown()`).
- Isolated state under `<runtime_dir>/v2_state/` (`v2_sessions.sqlite`,
  `v2_async_submissions.sqlite`, `v2_audit.jsonl`).
- Retains all C1 security boundaries: pre-body auth, `(subject_id, role, scope)` ownership
  verification, M11 column stripping & evidence filtering, loopback `dev_demo_header`
  default (+ optional `hmac_token`), configurable `COMMERCE_V2_OPS_ALLOWED_CATEGORIES`,
  and hard-disabled `SyntheticPublicCorpus`.
- V1 original endpoints remain default-compatible without extra forced login; this
  known compatibility boundary is explicitly documented.
"""

from __future__ import annotations

import os
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anyio
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from api.answer_v2_router import AnswerV2RouteBindings, create_lazy_answer_v2_router
from services.answer_v2.adapters import (
    AsyncSubmissionStore,
    AsyncUnifiedV2Adapter,
    SyncUnifiedV2Adapter,
    V2AuditLog,
)
from services.answer_v2.auth import (
    AuthProvider,
    Principal,
    build_auth_provider,
    parse_ops_allowed_categories,
)
from services.answer_v2.engine import AnswerV2Engine
from services.answer_v2.nlu_llm import BoundedNluLlmClient
from services.answer_v2.providers.doris_provider import RealDorisWarehouseAdapter
from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter
from services.answer_v2.providers.v1_delegate import InProcessV1Delegate, V1DelegateBackend
from services.answer_v2.session_store import SessionContextStore

ALLOWED_REAL_PUBLIC_SOURCES = frozenset({"disabled", "v1_web_research"})


@dataclass
class V2MountedBundle:
    engine: AnswerV2Engine
    sync_adapter: SyncUnifiedV2Adapter
    async_adapter: AsyncUnifiedV2Adapter
    audit_log: V2AuditLog
    auth_provider: AuthProvider
    v1_delegate: V1DelegateBackend
    state_dir: Path
    route_bindings: AnswerV2RouteBindings

    def shutdown(self, *, wait_timeout_s: float = 10.0) -> dict[str, Any]:
        deadline = time.monotonic() + max(0.0, float(wait_timeout_s))
        # Signal both sync and async adapters immediately so all in-flight work aborts concurrently.
        self.async_adapter.begin_shutdown()
        self.sync_adapter.begin_shutdown()
        async_stats = self.async_adapter.shutdown(
            wait_timeout_s=max(0.0, deadline - time.monotonic()),
            emit_audit=False,
        )
        sync_stats = self.sync_adapter.wait_shutdown(deadline=deadline)
        combined_still_running = int(async_stats.get("still_running", 0)) + int(
            sync_stats.get("sync_still_running", 0)
        )
        db_ok = bool(async_stats.get("db_cleanup_ok", False))
        rem_pending = async_stats.get("remaining_pending_db")
        clean_drain = combined_still_running == 0 and db_ok and rem_pending == 0
        combined = {
            **async_stats,
            **sync_stats,
            "still_running": combined_still_running,
            "clean_drain": clean_drain,
        }
        self.audit_log.finish_shutdown(combined, deadline)
        return combined


def _validate_public_source(public_source: str | None) -> str:
    eff = (
        public_source
        if public_source is not None
        else os.environ.get("COMMERCE_V2_PUBLIC_SOURCE", "disabled")
    ).strip().lower()
    if eff not in ALLOWED_REAL_PUBLIC_SOURCES:
        raise ValueError(
            f"Unsupported COMMERCE_V2_PUBLIC_SOURCE={eff!r} in real mode "
            f"(expected one of {sorted(ALLOWED_REAL_PUBLIC_SOURCES)}; synthetic corpus is forbidden)."
        )
    return eff


def mount_answer_v2_into_ui_app(
    app: FastAPI,
    *,
    runtime_dir: str | Path,
    static_v2_dir: str | Path,
    model_name: str | None = None,
    state_dir: str | Path | None = None,
    auth_mode: str | None = None,
    ops_allowed_categories: frozenset[str] | None = None,
    public_source: str | None = None,
    doris_adapter: RealDorisWarehouseAdapter | None = None,
    ragflow_adapter: RealRagflowKnowledgeAdapter | None = None,
    nlu_llm: BoundedNluLlmClient | None = None,
    v1_backend: V1DelegateBackend | None = None,
    auth_provider: AuthProvider | None = None,
    enable_nlu_llm: bool = True,
    enable_v1_l3_llm: bool = True,
    qualitative_capability: bool = False,
    probe_dependencies: bool = False,
    shutdown_wait_timeout_s: float = 10.0,
) -> None:
    """Mount Answer V2 into `unified_ui_app` with ordered lifespan & in-process V1 delegation."""
    sd = Path(static_v2_dir).resolve()
    if not sd.is_dir() or not (sd / "index.html").is_file():
        raise RuntimeError(f"static/v2 missing or incomplete: {sd}（COMMERCE_ENABLE_V2=1 缺失前端资源即 fail-closed）")

    # Validate security config upfront (fail-closed BEFORE lifespan / port bind, zero state written yet)
    eff_ops_cats = (
        frozenset(ops_allowed_categories)
        if ops_allowed_categories is not None
        else parse_ops_allowed_categories(runtime_mode="real")
    )
    eff_auth = auth_provider or build_auth_provider(
        auth_mode=auth_mode,
        runtime_mode="real",
        ops_allowed_categories=eff_ops_cats,
    )
    eff_public_source = _validate_public_source(public_source)
    v2_state_path = (
        Path(state_dir).resolve()
        if state_dir is not None
        else (Path(runtime_dir).resolve() / "v2_state")
    )

    active: dict[str, V2MountedBundle | None] = {"bundle": None}

    def _get_bindings() -> AnswerV2RouteBindings | None:
        bundle = active["bundle"]
        return bundle.route_bindings if bundle is not None else None

    # 1. Mount the 4 existing Answer V2 API routes FIRST (never masked by static files)
    app.include_router(create_lazy_answer_v2_router(_get_bindings))

    # 2. Mount V2 static assets at /static/v2 and /v2 (NEVER mount root "/")
    app.mount("/static/v2", StaticFiles(directory=str(sd), html=True), name="v2-static")

    @app.get("/v2")
    async def v2_entry():
        return RedirectResponse("/static/v2/index.html")

    # 3. Wrap base lifespan: V1 runtime starts first, V2 starts second; V2 stops first, V1 stops second.
    base_lifespan = app.router.lifespan_context

    def _start_bundle(runtime: Any) -> V2MountedBundle:
        state_dir_existed = v2_state_path.exists()
        v2_state_path.mkdir(parents=True, exist_ok=True)
        sessions_db_path = v2_state_path / "v2_sessions.sqlite"
        async_db_path = v2_state_path / "v2_async_submissions.sqlite"
        audit_log_path = v2_state_path / "v2_audit.jsonl"
        sessions_existed = sessions_db_path.exists()
        async_existed = async_db_path.exists()
        audit_existed = audit_log_path.exists()
        eff_model = str(model_name or getattr(runtime, "model_name", None) or "glm-5.4")
        eff_doris = doris_adapter or RealDorisWarehouseAdapter()
        eff_ragflow = ragflow_adapter or RealRagflowKnowledgeAdapter()
        eff_nlu = (
            nlu_llm
            if nlu_llm is not None
            else BoundedNluLlmClient(model=eff_model, enabled=enable_nlu_llm)
        )
        eff_v1: V1DelegateBackend = (
            v1_backend
            if v1_backend is not None
            else InProcessV1Delegate(
                runtime,
                enable_l3_llm=enable_v1_l3_llm,
                qualitative_capability=qualitative_capability,
            )
        )

        doris_probe: dict[str, Any] = {"ok": False, "current_user": None, "error_code": "NOT_PROBED"}
        if probe_dependencies:
            probe_fn = getattr(eff_doris, "probe_readonly_identity", None)
            doris_probe = (
                probe_fn()
                if callable(probe_fn)
                else {"ok": False, "current_user": None, "error_code": "PROBE_UNSUPPORTED"}
            )

        try:
            session_store = SessionContextStore(sessions_db_path)
            async_store = AsyncSubmissionStore(async_db_path)
            audit_log = V2AuditLog(jsonl_path=audit_log_path)
        except Exception:
            for p, existed in (
                (sessions_db_path, sessions_existed),
                (async_db_path, async_existed),
                (audit_log_path, audit_existed),
            ):
                if existed:
                    continue
                for candidate in (p, Path(f"{p}-wal"), Path(f"{p}-shm")):
                    if candidate.is_file():
                        try:
                            candidate.unlink()
                        except OSError:
                            pass
            if not state_dir_existed:
                try:
                    v2_state_path.rmdir()
                except OSError:
                    pass
            raise

        engine = AnswerV2Engine(
            session_store,
            runtime_mode="real",
            public_source=eff_public_source,
            doris_adapter=eff_doris,
            ragflow_adapter=eff_ragflow,
            nlu_llm=eff_nlu,
            v1_backend=eff_v1,
        )
        closing = threading.Event()
        sync_adapter = SyncUnifiedV2Adapter(engine, audit_log, auth_provider=eff_auth, closing=closing)
        async_adapter = AsyncUnifiedV2Adapter(engine, async_store, audit_log, auth_provider=eff_auth, closing=closing)

        def _runtime_info(principal: Principal | None = None) -> dict[str, Any]:
            kb_ready, _kb_caps = eff_ragflow.is_ready()
            payload: dict[str, Any] = {
                "stage": "C2",
                "runtime_mode": engine.runtime_mode,
                "model": eff_model,
                "auth_mode": getattr(eff_auth, "mode", "unknown"),
                "doris_remote_verified": bool(doris_probe.get("ok")),
                "kb514_local_ready": kb_ready,
            }
            if principal is not None:
                payload["role"] = principal.role
                if principal.role == "ops":
                    payload["allowed_categories"] = sorted(principal.allowed_categories)
            return payload

        route_bindings = AnswerV2RouteBindings(
            sync_adapter=sync_adapter,
            async_adapter=async_adapter,
            auth_provider=eff_auth,
            runtime_info_provider=_runtime_info,
        )
        return V2MountedBundle(
            engine=engine,
            sync_adapter=sync_adapter,
            async_adapter=async_adapter,
            audit_log=audit_log,
            auth_provider=eff_auth,
            v1_delegate=eff_v1,
            state_dir=v2_state_path,
            route_bindings=route_bindings,
        )

    @asynccontextmanager
    async def c2_lifespan(app_inst: FastAPI):
        async with base_lifespan(app_inst):
            runtime = getattr(app_inst.state, "runtime", None)
            if runtime is None:
                raise RuntimeError("COMMERCE_ENABLE_V2=1 requires app.state.runtime initialized by base lifespan")
            bundle = _start_bundle(runtime)
            active["bundle"] = bundle
            app_inst.state.v2_enabled = True
            app_inst.state.v2_engine = bundle.engine
            app_inst.state.v2_sync_adapter = bundle.sync_adapter
            app_inst.state.v2_async_adapter = bundle.async_adapter
            app_inst.state.v2_audit_log = bundle.audit_log
            app_inst.state.v2_auth_provider = bundle.auth_provider
            app_inst.state.v2_v1_delegate = bundle.v1_delegate
            app_inst.state.v2_state_dir = str(bundle.state_dir)
            app_inst.state.static_v2_dir = str(sd)
            try:
                yield
            finally:
                active["bundle"] = None
                try:
                    # Start the budget and revoke work before scheduling drain.
                    # Shutdown has its own token even with a saturated request pool.
                    deadline = time.monotonic() + max(0.0, shutdown_wait_timeout_s)
                    bundle.async_adapter.begin_shutdown()
                    bundle.sync_adapter.begin_shutdown()
                    stats = await anyio.to_thread.run_sync(
                        lambda: bundle.shutdown(wait_timeout_s=max(0.0, deadline - time.monotonic())),
                        limiter=anyio.CapacityLimiter(1),
                    )
                    app_inst.state.v2_last_shutdown = stats
                    app_inst.state.v2_shutdown_clean = bool(stats.get("clean_drain"))
                finally:
                    for attr in (
                        "v2_engine",
                        "v2_sync_adapter",
                        "v2_async_adapter",
                        "v2_audit_log",
                        "v2_auth_provider",
                        "v2_v1_delegate",
                    ):
                        if hasattr(app_inst.state, attr):
                            delattr(app_inst.state, attr)

    app.router.lifespan_context = c2_lifespan
