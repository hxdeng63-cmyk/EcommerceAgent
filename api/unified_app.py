# -*- coding: utf-8 -*-
"""U1-05 统一 App（所有权：api/unified_app.py，新文件）。

启动严格校验（fail-closed）：
- docs/implementation/U1-00/selected_binding.json 当前 SHA ==
  a8a6c578a1043165c86727c4ed9f995f31d5661c2df63d4e8e5c99e93b55e65b（turn15 复核；
  SHA 漂移=拒绝启动，须回报告流程而非静默换端口/换绑定）；
- final_binding.host/port == 127.0.0.1/8774 且 startup_form ==
  single_process_single_worker；启动前实测端口空闲（冲突 fail-closed）；
- 单进程/单 worker（uvicorn workers=1）；旧 8772 不触碰。

生命周期：每次 turn begin_turn_budget/end_turn_budget 严格配对（unified_runtime.ask
内部 try/finally）；关闭时 dispatcher.shutdown 干净收尾。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import socket
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from contextlib import asynccontextmanager

from fastapi import FastAPI  # noqa: E402

from api.unified_router import router  # noqa: E402
from services.unified_runtime import UnifiedRuntime  # noqa: E402

BINDING_PATH = REPO / "docs/implementation/U1-00/selected_binding.json"
BINDING_SHA_EXPECTED = "a8a6c578a1043165c86727c4ed9f995f31d5661c2df63d4e8e5c99e93b55e65b"


def verify_binding() -> dict:
    """启动前严格校验绑定文件（SHA+内容；fail-closed）。"""
    if not BINDING_PATH.is_file():
        raise RuntimeError(f"selected_binding.json missing: {BINDING_PATH}")
    sha = hashlib.sha256(BINDING_PATH.read_bytes()).hexdigest()
    if sha != BINDING_SHA_EXPECTED:
        raise RuntimeError(f"selected_binding.json SHA drift: {sha} != "
                            f"{BINDING_SHA_EXPECTED}（回本阶段报告流程，不静默换绑定）")
    binding = json.loads(BINDING_PATH.read_text(encoding="utf-8"))
    fb = binding.get("final_binding") or {}
    if fb.get("host") != "127.0.0.1" or int(fb.get("port")) != 8774:
        raise RuntimeError(f"unexpected binding: {fb}")
    if binding.get("startup_form") != "single_process_single_worker":
        raise RuntimeError(f"unexpected startup_form: {binding.get('startup_form')}")
    return {"sha256": sha, "host": fb["host"], "port": int(fb["port"]),
             "startup_form": binding["startup_form"]}


def assert_port_free(host: str, port: int) -> None:
    """启动前实测端口空闲（占用=fail-closed，不静默换端口）。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        try:
            s.bind((host, port))
        except OSError as e:
            raise RuntimeError(f"PORT_CONFLICT: {host}:{port} occupied ({e})——"
                                "按绑定纪律 fail-closed，不静默换端口") from None


def create_app(*, conversations_root: str | Path, runtime_dir: str | Path,
                model_name: str | None = None) -> FastAPI:
    binding = verify_binding()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        assert_port_free(binding["host"], binding["port"])  # 绑定前复核（占用=fail-closed）
        runtime = UnifiedRuntime(conversations_root, runtime_dir,
                                  model_name=model_name)
        app.state.runtime = runtime
        router.app_ref = app
        try:
            yield
        finally:
            runtime.shutdown()   # dispatcher 干净收尾（工作池/调度线程）

    app = FastAPI(title="unified-api-u105", version="U1-05", lifespan=lifespan)
    app.include_router(router)
    app.state.binding = binding
    router.app_ref = app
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
    app = create_app(conversations_root=args.conversations_root,
                      runtime_dir=args.runtime_dir, model_name=args.model)
    import uvicorn
    uvicorn.run(app, host=binding["host"], port=binding["port"], workers=1,
                 log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
