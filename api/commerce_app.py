# -*- coding: utf-8 -*-
"""M5-05 commerce 独立 FastAPI 应用（所有权：api/commerce_app.py，新文件）。

- 启动不导入旧 main_agent/MySQL 工具（业务栈由 worker 懒加载 04 公开入口）；
- async 资源由 lifespan 明确创建/关闭：TaskStore/EventStore（独立 SQLite commerce
  命名空间）+ 有界 worker 池；启动时遗留 queued/running 显式 interrupted（不自动重放）；
- 仅绑定 loopback（无 auth 单机 MVP；不宣称生产多用户隔离）；
- 预挂载 /static/commerce 静态目录（api/static/commerce/，可暂空，允许 06 只改资产）。
入口：python -X utf8 api/commerce_app.py --port 8765（默认 127.0.0.1；安全停止=进程信号
或管理进程终止；断电恢复语义见 00 x-rules 与本报告）。
"""
from __future__ import annotations

import argparse
import contextlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (str(REPO / "services"), str(REPO), str(REPO / "api")):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import FastAPI  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from commerce_events import EventStore  # noqa: E402
from commerce_router import router  # noqa: E402
from commerce_tasks import TaskStore  # noqa: E402
from commerce_worker import CommerceWorker  # noqa: E402

DEFAULT_DATA_DIR = REPO / "output/commerce/_system"
DEFAULT_OUTPUT_ROOT = REPO / "output/commerce"
STATIC_DIR = REPO / "api/static/commerce"


def create_app(*, data_dir: str | Path | None = None, output_root: str | Path | None = None,
                runner=None, max_workers: int = 2,
                drain_timeout_s: float = 15.0) -> FastAPI:
    data = Path(data_dir) if data_dir else DEFAULT_DATA_DIR
    out_root = Path(output_root) if output_root else DEFAULT_OUTPUT_ROOT
    app = FastAPI(title="commerce m5 task api", version="m5-05",
                   lifespan=_make_lifespan(data, out_root, runner, max_workers,
                                            drain_timeout_s))
    app.include_router(router)
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/static/commerce", StaticFiles(directory=str(STATIC_DIR)), name="commerce_static")
    app.state.data_dir = data
    app.state.output_root = out_root
    return app


def _make_lifespan(data: Path, out_root: Path, runner, max_workers: int,
                   drain_timeout_s: float):
    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        # async/共享资源在 lifespan 创建：两个独立 SQLite 命名空间 + 跨库原子事务层 + 有界 worker 池
        task_store = TaskStore(data / "commerce_tasks.sqlite")
        event_store = EventStore(data / "commerce_events.sqlite")
        from commerce_tx import AtomicStore
        atomic = AtomicStore(data / "commerce_tasks.sqlite", data / "commerce_events.sqlite")
        # 启动恢复：queued/running → interrupted（状态+task_interrupted 事件同事务原子；
        # 不自动重放任何业务）
        interrupted: list[str] = []
        for tid in task_store.list_unfinished_ids():
            if atomic.mark_interrupted(tid, {
                    "contract": "commerce_m5/task_event@1",
                    "event_id": "ce_" + __import__("hashlib").sha256(
                        f"{tid}:task_interrupted:startup".encode()).hexdigest()[:16],
                    "task_id": tid, "ts_utc": __import__("time").strftime(
                        "%Y-%m-%dT%H:%M:%S+00:00", __import__("time").gmtime()),
                    "node": "lifecycle", "type": "task_interrupted"},
                    note_masked="service restart：遗留 queued/running 显式 interrupted"
                                "（不自动重放业务）"):
                interrupted.append(tid)
        worker = CommerceWorker(task_store=task_store, event_store=event_store,
                                 output_root=out_root, max_workers=max_workers,
                                 runner=runner, drain_timeout_s=drain_timeout_s,
                                 atomic=atomic)
        worker.start()
        app.state.task_store = task_store
        app.state.event_store = event_store
        app.state.atomic = atomic
        app.state.worker = worker
        app.state.interrupted_on_startup = interrupted
        yield
        worker.shutdown(wait=True)  # 有界收尾（drain_timeout_s 于 worker 构造时设定）
        # SQLite stores 每操作独立连接，无共享连接需关闭
    return lifespan


def main() -> int:
    ap = argparse.ArgumentParser(prog="commerce_api")
    ap.add_argument("--host", default="127.0.0.1", help="仅 loopback（MVP 无 auth）")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--output-dir", default=None)
    ap.add_argument("--max-workers", type=int, default=2)
    a = ap.parse_args()
    import uvicorn
    app = create_app(data_dir=a.data_dir, output_root=a.output_dir,
                      max_workers=a.max_workers)
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
