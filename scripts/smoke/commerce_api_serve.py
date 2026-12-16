# -*- coding: utf-8 -*-
"""M5-05 commerce API 常驻入口（所有权：scripts/smoke/commerce_api_serve.py，新文件）。

供 06 前端联调的专用入口：固定端口（默认 8765，仅 127.0.0.1）、真实 04 runner。
启动（后台 Hidden 窗口示例，DSH 终端）：
  Start-Process -WindowStyle Hidden -PassThru -FilePath "E:\\python\\code\\MultiAgent\\.venv\\Scripts\\python.exe" `
    -ArgumentList "-X utf8","E:\\python\\code\\MultiAgent\\scripts\\smoke\\commerce_api_serve.py","--port","8765"
安全停止：停止该 PID 进程（Stop-Process -Id <pid>）；完成/事件/报告持久化于
output/commerce/，重启后可读；遗留 queued/running 会被显式标 interrupted。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "services"))
sys.dont_write_bytecode = True


def main() -> int:
    ap = argparse.ArgumentParser(prog="commerce_api_serve")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--output-dir", default=None)
    ap.add_argument("--max-workers", type=int, default=2)
    a = ap.parse_args()
    from api.commerce_app import create_app
    app = create_app(data_dir=a.data_dir, output_root=a.output_dir,
                      max_workers=a.max_workers)
    print(json.dumps({"serve": "commerce_api", "host": a.host, "port": a.port,
                       "pid": __import__("os").getpid(),
                       "started_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00",
                                                        time.gmtime()),
                       "stop": f"Stop-Process -Id {__import__('os').getpid()}"},
                      ensure_ascii=False), flush=True)
    import uvicorn
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
