"""Outer FastAPI router exposing the Answer V2 collaboration API.

Security invariants:
1. Identity authentication via `AuthProvider` executes BEFORE JSON body parsing on
   ALL `/api/v2/*` POST/GET endpoints — missing or invalid credentials ALWAYS return
   HTTP 403 + structured `denied` JSON with ZERO downstream calls.
2. Compatible with both `dev_demo_header` (loopback `X-Demo-Role` + optional `X-Demo-Subject`)
   and `hmac_token` (`Authorization: Bearer v2.<payload>.<sig>`).
3. Exposes non-sensitive `GET /api/v2/runtime/info` for the frontend top bar (zero secrets).
4. Supports both static assembly (`create_answer_v2_router`, Stage C1 shadow app) and
   lifespan-bound lazy assembly (`create_lazy_answer_v2_router`, Stage C2 unified app),
   failing closed with HTTP 503 if accessed before lifespan startup or after shutdown.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from services.answer_v2.adapters import AsyncUnifiedV2Adapter, SyncUnifiedV2Adapter
from services.answer_v2.auth import AuthProvider, Principal
from services.answer_v2.models import make_denied_response, make_error_response


@dataclass(frozen=True)
class AnswerV2RouteBindings:
    sync_adapter: SyncUnifiedV2Adapter
    async_adapter: AsyncUnifiedV2Adapter
    auth_provider: AuthProvider
    runtime_info_provider: Callable[..., dict[str, Any]] | None = None


def _invoke_runtime_info(provider: Callable[..., dict[str, Any]], principal: Principal) -> dict[str, Any]:
    try:
        sig = inspect.signature(provider)
        params = [
            p
            for p in sig.parameters.values()
            if p.kind
            in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.VAR_POSITIONAL,
            )
        ]
        if params:
            return provider(principal)
    except (TypeError, ValueError):
        pass
    return provider()


def create_lazy_answer_v2_router(
    get_bindings: Callable[[], AnswerV2RouteBindings | None],
) -> APIRouter:
    """Create the 4-route Answer V2 router backed by a lifespan-managed binding getter."""
    router = APIRouter()

    def _client_host(request: Request) -> str | None:
        return request.client.host if request.client else None

    def _not_ready() -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content=make_error_response(
                "Answer V2 运行时尚未就绪或正在关闭。",
                scope="Answer V2 生命周期未就绪",
            ),
        )

    async def _parse_body(request: Request) -> tuple[dict[str, Any] | None, JSONResponse | None]:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return None, JSONResponse(status_code=400, content=make_error_response("请求体必须为合法 JSON 对象。"))
        if not isinstance(body, dict):
            return None, JSONResponse(status_code=400, content=make_error_response("请求体必须为 JSON 对象。"))
        return body, None

    @router.get("/api/v2/runtime/info")
    async def v2_runtime_info(request: Request) -> JSONResponse:
        bindings = get_bindings()
        if bindings is None:
            return _not_ready()
        host = _client_host(request)
        auth_res = bindings.auth_provider.authenticate(request.headers, client_host=host)
        if not auth_res.ok or auth_res.principal is None:
            await bindings.sync_adapter.audit_denial(
                {
                    "entry_channel": "runtime_info",
                    "v2_endpoint": "/api/v2/runtime/info",
                    "http_status": 403,
                    "terminal_status": "denied",
                    "permission_checked_first": True,
                }
            )
            return JSONResponse(
                status_code=403,
                headers={"Cache-Control": "no-store", "Vary": "Authorization, X-Demo-Role"},
                content=make_denied_response(
                    auth_res.error or "身份校验失败",
                    scope="角色=未认证 | 运行态信息接口权限预检拦截",
                    advice=["请提供合法身份凭据（X-Demo-Role 或 Bearer Token）后重试。"],
                ),
            )
        if bindings.runtime_info_provider is not None:
            content = _invoke_runtime_info(bindings.runtime_info_provider, auth_res.principal)
        else:
            content = {
                "runtime_mode": bindings.sync_adapter.engine.runtime_mode,
                "auth_mode": getattr(bindings.auth_provider, "mode", "unknown"),
                "role": auth_res.principal.role,
            }
            if auth_res.principal.role == "ops":
                content["allowed_categories"] = sorted(auth_res.principal.allowed_categories)
        return JSONResponse(
            status_code=200,
            headers={"Cache-Control": "no-store", "Vary": "Authorization, X-Demo-Role"},
            content=content,
        )

    @router.post("/api/v2/ask")
    async def v2_ask_direct(request: Request) -> JSONResponse:
        bindings = get_bindings()
        if bindings is None:
            return _not_ready()
        sync_adapter = bindings.sync_adapter
        auth = bindings.auth_provider
        # Identity check BEFORE parsing body -> 0 downstream calls on auth failure!
        host = _client_host(request)
        auth_res = auth.authenticate(request.headers, client_host=host)
        if not auth_res.ok or auth_res.principal is None:
            await sync_adapter.audit_denial(
                {
                    "entry_channel": "sync",
                    "v2_endpoint": "/api/v2/ask",
                    "mapped_unified_endpoint": sync_adapter.MAPPED_ENDPOINT,
                    "http_status": 403,
                    "terminal_status": "denied",
                    "permission_checked_first": True,
                    "context_loaded": False,
                    "doris_called": False,
                    "ragflow_called": False,
                    "llm_nlu_called": False,
                    "v1_delegated": False,
                }
            )
            return JSONResponse(
                status_code=403,
                content=make_denied_response(
                    auth_res.error or "身份校验失败",
                    scope="角色=未认证 | 权限预检拦截（未解析请求体/0 查库/0 检索/0 调模型/0 委托）",
                    advice=["请提供合法身份凭据（X-Demo-Role 或 Bearer Token）后重试。"],
                ),
            )
        body, err_resp = await _parse_body(request)
        if err_resp is not None or body is None:
            return err_resp  # type: ignore[return-value]
        code, payload = await sync_adapter.handle_ask(
            headers=request.headers,
            client_host=host,
            payload=body,
        )
        return JSONResponse(status_code=code, content=payload)

    @router.post("/api/v2/ask/async")
    async def v2_ask_async(request: Request) -> JSONResponse:
        bindings = get_bindings()
        if bindings is None:
            return _not_ready()
        async_adapter = bindings.async_adapter
        auth = bindings.auth_provider
        host = _client_host(request)
        auth_res = auth.authenticate(request.headers, client_host=host)
        if not auth_res.ok or auth_res.principal is None:
            await async_adapter.audit_denial(
                {
                    "entry_channel": "async",
                    "v2_endpoint": "/api/v2/ask/async",
                    "mapped_unified_endpoint": async_adapter.MAPPED_ENDPOINT,
                    "http_status": 403,
                    "terminal_status": "denied",
                    "permission_checked_first": True,
                    "context_loaded": False,
                    "doris_called": False,
                    "ragflow_called": False,
                    "llm_nlu_called": False,
                    "v1_delegated": False,
                }
            )
            return JSONResponse(
                status_code=403,
                content=make_denied_response(
                    auth_res.error or "身份校验失败",
                    scope="角色=未认证 | 异步入口权限预检拦截（未解析请求体/未创建任务）",
                    advice=["请提供合法身份凭据（X-Demo-Role 或 Bearer Token）后重试。"],
                ),
            )
        body, err_resp = await _parse_body(request)
        if err_resp is not None or body is None:
            return err_resp  # type: ignore[return-value]
        code, payload = await async_adapter.submit_async(
            headers=request.headers,
            client_host=host,
            payload=body,
        )
        return JSONResponse(status_code=code, content=payload)

    @router.get("/api/v2/result/{submission_id}")
    async def v2_get_result(submission_id: str, request: Request) -> JSONResponse:
        bindings = get_bindings()
        if bindings is None:
            return _not_ready()
        code, payload = await bindings.async_adapter.get_result(
            submission_id=submission_id,
            headers=request.headers,
            client_host=_client_host(request),
        )
        return JSONResponse(status_code=code, content=payload)

    return router


def create_answer_v2_router(
    sync_adapter: SyncUnifiedV2Adapter,
    async_adapter: AsyncUnifiedV2Adapter,
    *,
    auth_provider: AuthProvider | None = None,
    runtime_info_provider: Callable[[], dict[str, Any]] | None = None,
) -> APIRouter:
    auth = auth_provider or sync_adapter.auth_provider
    static_bindings = AnswerV2RouteBindings(
        sync_adapter=sync_adapter,
        async_adapter=async_adapter,
        auth_provider=auth,
        runtime_info_provider=runtime_info_provider,
    )
    return create_lazy_answer_v2_router(lambda: static_bindings)
