# -*- coding: utf-8 -*-
"""Stage C1 Independent Shadow Server for CommerceAgent Answer V2 (`127.0.0.1:8776`).

Architecture Decisions enforced here (see V2_MERGE_ARCHITECTURE_PROPOSAL.md):
- D1 (Two-Stage Progressive Merge — Stage C1):
  Runs on independent loopback port `127.0.0.1:8776` with isolated state directory
  `output/unified_v2_shadow/_runtime/v2_state/`. Does NOT touch `api/unified_ui_app.py`,
  any existing V1 file, or the live `127.0.0.1:8774` service.
- D2 (AuthProvider + Principal):
  Default `dev_demo_header` on loopback (`X-Demo-Role: ops | manager | analyst`), with full
  `hmac_token` backend ready via `COMMERCE_V2_AUTH_MODE=hmac_token` + `COMMERCE_V2_TOKEN_SECRET`.
- D3 (Real Doris 3-Stage RBAC):
  Reuses signed `commerce_metric_entry.readonly_factory()` (`commerce_dev514_ro`),
  `commerce_metric_bridge`, and `query20` with pre-query gate, M11 parameter pushdown,
  post-query column stripping (`month_total`/`share`/`denominator`/`value` removed for `ops`),
  and configurable `COMMERCE_V2_OPS_ALLOWED_CATEGORIES` (default: `bed_bath_table,housewares`).
- D4a (SyntheticPublicCorpus Hard-Disabled):
  `runtime_mode="real"` + `COMMERCE_V2_PUBLIC_SOURCE=disabled` default; synthetic corpus
  is strictly rejected at engine construction.
- D4b (Frontend Mount without Masking `/api/*`):
  Mounts `static/v2` at `/static/v2` with explicit `@app.get("/v2")` and `@app.get("/")`
  redirects — NEVER `app.mount("/")`!

Stage C2 Cutover Note (Future — requires separate user approval):
  In Stage C2, `services/answer_v2/` + `api/answer_v2_router.py` + `static/v2/` will be
  mounted into `api/unified_ui_app.py` behind feature flag `COMMERCE_ENABLE_V2=0|1`
  using `InProcessV1Delegate(app.state.runtime)`, preserving `static/unified/` and
  `/unified` (or switchable flag) for one-click rollback.
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi import FastAPI  # noqa: E402
from fastapi.responses import JSONResponse, RedirectResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from api.answer_v2_router import create_answer_v2_router  # noqa: E402
from services.answer_v2.adapters import (  # noqa: E402
    AsyncSubmissionStore,
    AsyncUnifiedV2Adapter,
    SyncUnifiedV2Adapter,
    V2AuditLog,
)
from services.answer_v2.auth import (  # noqa: E402
    AuthProvider,
    build_auth_provider,
    parse_ops_allowed_categories,
)
from services.answer_v2.engine import AnswerV2Engine  # noqa: E402
from services.answer_v2.nlu_llm import BoundedNluLlmClient  # noqa: E402
from services.answer_v2.providers.doris_provider import RealDorisWarehouseAdapter  # noqa: E402
from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter  # noqa: E402
from services.answer_v2.providers.v1_delegate import (  # noqa: E402
    HttpLoopbackV1Delegate,
    V1DelegateBackend,
)
from services.answer_v2.session_store import SessionContextStore  # noqa: E402

DEFAULT_SHADOW_HOST = "127.0.0.1"
DEFAULT_SHADOW_PORT = 8776
DEFAULT_SHADOW_STATE_DIR = REPO / "output" / "unified_v2_shadow" / "_runtime" / "v2_state"
DEFAULT_STATIC_V2_DIR = REPO / "static" / "v2"
SHADOW_RESERVED_LIVE_PORTS = frozenset({8774, 8772})
ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})


def assert_shadow_bind(host: str, port: int) -> tuple[str, int]:
    h = str(host or "").strip()
    if h not in ALLOWED_LOOPBACK_HOSTS:
        raise ValueError(f"Shadow server only allows loopback hosts {sorted(ALLOWED_LOOPBACK_HOSTS)}; got {h!r}")
    p = int(port)
    if p in SHADOW_RESERVED_LIVE_PORTS:
        raise ValueError(f"Port {p} belongs to existing V1 live services and is refused by shadow launcher")
    if p < 1 or p > 65535:
        raise ValueError(f"Invalid port: {p}")
    return h, p


def assert_port_free(host: str, port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError as exc:
            raise RuntimeError(f"PORT_CONFLICT: {host}:{port} already in use ({exc})") from exc


def create_v2_shadow_app(
    *,
    state_dir: str | Path | None = None,
    static_v2_dir: str | Path | None = None,
    model_name: str = "glm-5.4",
    auth_mode: str | None = None,
    ops_allowed_categories: frozenset[str] | None = None,
    public_source: str | None = None,
    v1_base_url: str = "http://127.0.0.1:8774",
    doris_adapter: RealDorisWarehouseAdapter | None = None,
    ragflow_adapter: RealRagflowKnowledgeAdapter | None = None,
    nlu_llm: BoundedNluLlmClient | None = None,
    v1_backend: V1DelegateBackend | None = None,
    auth_provider: AuthProvider | None = None,
    enable_nlu_llm: bool = True,
) -> FastAPI:
    """Assemble the Stage C1 independent shadow FastAPI app with real dependencies."""
    v2_state_path = Path(state_dir).resolve() if state_dir is not None else DEFAULT_SHADOW_STATE_DIR.resolve()
    v2_state_path.mkdir(parents=True, exist_ok=True)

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
    eff_doris = doris_adapter or RealDorisWarehouseAdapter()
    eff_ragflow = ragflow_adapter or RealRagflowKnowledgeAdapter()
    eff_nlu = nlu_llm if nlu_llm is not None else BoundedNluLlmClient(model=model_name, enabled=enable_nlu_llm)
    eff_v1 = v1_backend if v1_backend is not None else HttpLoopbackV1Delegate(base_url=v1_base_url)

    session_store = SessionContextStore(v2_state_path / "v2_sessions.sqlite")
    async_store = AsyncSubmissionStore(v2_state_path / "v2_async_submissions.sqlite")
    audit_log = V2AuditLog(jsonl_path=v2_state_path / "v2_audit.jsonl")

    engine = AnswerV2Engine(
        session_store,
        runtime_mode="real",
        public_source=public_source,
        doris_adapter=eff_doris,
        ragflow_adapter=eff_ragflow,
        nlu_llm=eff_nlu,
        v1_backend=eff_v1,
    )
    sync_adapter = SyncUnifiedV2Adapter(engine, audit_log, auth_provider=eff_auth)
    async_adapter = AsyncUnifiedV2Adapter(engine, async_store, audit_log, auth_provider=eff_auth)

    def _runtime_info() -> dict[str, Any]:
        kb_ready, kb_caps = eff_ragflow.is_ready()
        return {
            "service": "commerce-agent-answer-v2-shadow",
            "stage": "C1",
            "runtime_mode": engine.runtime_mode,
            "auth_mode": getattr(eff_auth, "mode", "unknown"),
            "public_source": engine.public_source,
            "ops_allowed_categories": sorted(eff_ops_cats),
            "model": model_name,
            "doris_readonly_account": "commerce_dev514_ro",
            "kb514_ready": kb_ready,
            "kb514_version": kb_caps.get("kb_version"),
            "kb514_entry_count": kb_caps.get("entry_count"),
            "state_dir": str(v2_state_path),
        }

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            async_adapter.shutdown()

    app = FastAPI(
        title="commerce-agent-answer-v2-shadow",
        version="2.0.0-stage-c1",
        lifespan=lifespan,
    )
    app.state.v2_engine = engine
    app.state.v2_sync_adapter = sync_adapter
    app.state.v2_async_adapter = async_adapter
    app.state.v2_audit_log = audit_log
    app.state.v2_auth_provider = eff_auth
    app.state.state_dir = str(v2_state_path)

    @app.get("/healthz")
    async def healthz() -> JSONResponse:
        info = _runtime_info()
        return JSONResponse(
            status_code=200,
            content={
                "ok": True,
                "pid": os.getpid(),
                "workers": 1,
                **info,
            },
        )

    # 1. API routes mounted FIRST (never masked by static files)
    app.include_router(
        create_answer_v2_router(
            sync_adapter,
            async_adapter,
            auth_provider=eff_auth,
            runtime_info_provider=_runtime_info,
        )
    )

    # 2. Frontend static mount at /static/v2 + explicit /v2 and / redirects (NEVER app.mount("/")!)
    sd = Path(static_v2_dir).resolve() if static_v2_dir is not None else DEFAULT_STATIC_V2_DIR.resolve()
    if sd.is_dir():
        app.state.static_v2_dir = str(sd)
        app.mount("/static/v2", StaticFiles(directory=str(sd), html=True), name="v2-static")

        @app.get("/v2")
        async def v2_entry():
            return RedirectResponse("/static/v2/index.html")

        @app.get("/")
        async def root_redirect():
            return RedirectResponse("/v2")

    return app


def main() -> int:
    ap = argparse.ArgumentParser(description="CommerceAgent Answer V2 Stage C1 Shadow Server (127.0.0.1:8776)")
    ap.add_argument("--host", default=DEFAULT_SHADOW_HOST)
    ap.add_argument("--port", type=int, default=DEFAULT_SHADOW_PORT)
    ap.add_argument("--state-dir", default=str(DEFAULT_SHADOW_STATE_DIR))
    ap.add_argument("--static-v2-dir", default=str(DEFAULT_STATIC_V2_DIR))
    ap.add_argument("--model", default="glm-5.4")
    ap.add_argument("--auth-mode", default=None, help="dev_demo_header (default) or hmac_token")
    ap.add_argument("--v1-base-url", default="http://127.0.0.1:8774")
    ap.add_argument("--log-level", default="warning")
    args = ap.parse_args()

    host, port = assert_shadow_bind(args.host, args.port)
    assert_port_free(host, port)

    app = create_v2_shadow_app(
        state_dir=args.state_dir,
        static_v2_dir=args.static_v2_dir,
        model_name=args.model,
        auth_mode=args.auth_mode,
        v1_base_url=args.v1_base_url,
    )

    import uvicorn

    uvicorn.run(app, host=host, port=port, workers=1, log_level=args.log_level)
    return 0


if __name__ == "__main__":
    sys.exit(main())
