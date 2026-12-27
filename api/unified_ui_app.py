"""U1-06 统一聊天界面 App（所有权：api/unified_ui_app.py，新文件）+ Stage C2 可切换集成。

MF-9 启动 fail-closed：严格复用 api/unified_app.create_app（内部 verify_binding
SHA 校验 + lifespan 内 assert_port_free 复核）并：
- 单一特性开关 `COMMERCE_ENABLE_V2`（默认 `0`）：
  - `0`（关）：零导入/零初始化 V2 依赖与状态，不提供 `/v2`、`/static/v2`、`/api/v2/*`；
    维持 V1 原 `/unified` -> `/static/unified/index.html`、`/static/unified/*`、
    `/healthz` 与全部 `/api/unified/*` 原有行为。
  - `1`（开）：保留 `/static/unified` 静态文件与 V1 原有 API（默认兼容不额外强制登录），
    `/unified` 与 `/v2` 直接进入新版工作台 `/static/v2/index.html`，挂载 `/static/v2`
    与现有 4 个 `/api/v2/*` 路由（`/api/v2/ask`、`/api/v2/ask/async`、
    `/api/v2/result/{submission_id}`、`/api/v2/runtime/info`），不挂根路径 `/`，
    在 lifespan 内复用 `app.state.runtime` 构造 `InProcessV1Delegate`（无 HTTP 回调/自循环）。
- main() 严格复刻 verify_binding() + assert_port_free() + uvicorn workers=1
  （单进程/单 worker；127.0.0.1:8774 绑定 SHA 漂移即拒绝启动）。
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from api.unified_app import assert_port_free, create_app, verify_binding  # noqa: E402
from api.unified_ui_router import ui_router  # noqa: E402

STATIC_DIR = REPO / "static" / "unified"
STATIC_V2_DIR = REPO / "static" / "v2"


def _parse_enable_v2(enable_v2: bool | None = None) -> bool:
    """Parse single feature flag COMMERCE_ENABLE_V2 (default 0; fail-closed on invalid values)."""
    if enable_v2 is not None:
        return bool(enable_v2)
    raw = os.environ.get("COMMERCE_ENABLE_V2", "").strip()
    if raw in ("", "0"):
        return False
    if raw == "1":
        return True
    raise ValueError(f"Invalid COMMERCE_ENABLE_V2={raw!r}: expected '0' or '1' (fail-closed)")


def create_ui_app(
    *,
    conversations_root: str | Path,
    runtime_dir: str | Path,
    model_name: str | None = None,
    enable_v2: bool | None = None,
    v2_options: dict[str, Any] | None = None,
):
    """复用 U1-05 create_app（绑定校验/运行时生命周期原样）+ UI 静态资源、UI 路由与可选 C2 V2 挂载。"""
    if not STATIC_DIR.is_dir():
        raise RuntimeError(f"static/unified missing: {STATIC_DIR}（前端资源属本阶段交付件，缺失即 fail-closed）")
    v2_enabled = _parse_enable_v2(enable_v2)

    app = create_app(conversations_root=conversations_root, runtime_dir=runtime_dir, model_name=model_name)
    from fastapi.responses import RedirectResponse
    from fastapi.staticfiles import StaticFiles

    app.include_router(ui_router)
    app.mount("/static/unified", StaticFiles(directory=str(STATIC_DIR), html=True), name="unified-static")

    if not v2_enabled:

        @app.get("/unified")
        async def unified_entry():
            return RedirectResponse("/static/unified/index.html")

        return app

    # Lazy import only when COMMERCE_ENABLE_V2=1 so V2=0 loads zero V2 modules/state.
    from api.answer_v2_integration import mount_answer_v2_into_ui_app

    opts = dict(v2_options or {})
    static_v2 = opts.pop("static_v2_dir", STATIC_V2_DIR)
    mount_answer_v2_into_ui_app(
        app,
        runtime_dir=runtime_dir,
        static_v2_dir=static_v2,
        model_name=model_name,
        **opts,
    )

    @app.get("/unified")
    async def unified_entry():
        return RedirectResponse("/static/v2/index.html")

    return app


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--conversations-root", required=True)
    ap.add_argument("--runtime-dir", required=True)
    ap.add_argument("--model", default=None, help="可选模型透传（默认 None；真实测试可传 glm-5.4，用户授权）")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8774)
    args = ap.parse_args()
    binding = verify_binding()
    if args.host != binding["host"] or args.port != binding["port"]:
        raise SystemExit(f"host/port must match selected_binding {binding['host']}:{binding['port']}（fail-closed）")
    assert_port_free(binding["host"], binding["port"])
    v2_enabled = _parse_enable_v2()
    v2_opts = {"probe_dependencies": True} if v2_enabled else None
    app = create_ui_app(
        conversations_root=args.conversations_root,
        runtime_dir=args.runtime_dir,
        model_name=args.model,
        enable_v2=v2_enabled,
        v2_options=v2_opts,
    )
    import uvicorn

    uvicorn.run(app, host=binding["host"], port=binding["port"], workers=1, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
