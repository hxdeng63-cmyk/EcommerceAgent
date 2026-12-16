# -*- coding: utf-8 -*-
"""U1-06 统一聊天界面 App（所有权：api/unified_ui_app.py，新文件）。

MF-9 启动 fail-closed：严格复用 api/unified_app.create_app（内部 verify_binding
SHA 校验 + lifespan 内 assert_port_free 复核）并：
- 挂载 StaticFiles(directory=REPO/"static/unified", html=True) 于 /static/unified；
- 提供 /unified 入口重定向；
- include api/unified_ui_router.ui_router（全部 U1-06 新增面）；
- main() 严格复刻 verify_binding() + assert_port_free() + uvicorn workers=1
  （单进程/单 worker；127.0.0.1:8774 绑定 SHA 漂移即拒绝启动）。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from api.unified_app import assert_port_free, create_app, verify_binding  # noqa: E402
from api.unified_ui_router import ui_router  # noqa: E402

STATIC_DIR = REPO / "static" / "unified"


def create_ui_app(*, conversations_root: str | Path, runtime_dir: str | Path,
                   model_name: str | None = None):
    """复用 U1-05 create_app（绑定校验/运行时生命周期原样）+ UI 静态资源与 UI 路由。"""
    if not STATIC_DIR.is_dir():
        raise RuntimeError(f"static/unified missing: {STATIC_DIR}"
                            "（前端资源属本阶段交付件，缺失即 fail-closed）")
    app = create_app(conversations_root=conversations_root,
                      runtime_dir=runtime_dir, model_name=model_name)
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import RedirectResponse

    app.mount("/static/unified", StaticFiles(directory=str(STATIC_DIR), html=True),
               name="unified-static")

    @app.get("/unified")
    async def unified_entry():
        return RedirectResponse("/static/unified/index.html")

    app.include_router(ui_router)
    return app


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--conversations-root", required=True)
    ap.add_argument("--runtime-dir", required=True)
    ap.add_argument("--model", default=None,
                     help="可选模型透传（默认 None；真实测试可传 glm-5.4，用户授权）")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8774)
    args = ap.parse_args()
    binding = verify_binding()
    if args.host != binding["host"] or args.port != binding["port"]:
        raise SystemExit(f"host/port must match selected_binding {binding['host']}:"
                          f"{binding['port']}（fail-closed）")
    assert_port_free(binding["host"], binding["port"])
    app = create_ui_app(conversations_root=args.conversations_root,
                         runtime_dir=args.runtime_dir, model_name=args.model)
    import uvicorn
    uvicorn.run(app, host=binding["host"], port=binding["port"], workers=1,
                 log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
