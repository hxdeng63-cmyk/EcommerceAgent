"""commerce cohort_v2 生产启动入口（所有权：scripts/smoke/commerce_api_serve_cohort_v2.py，新文件）。

授权：docs/implementation/runtime/M5-07_repair_v2_authorization.json（root 版本化整改授权）。
与已批 cohort_v1 入口（scripts/smoke/commerce_api_serve_cohort_v1.py，8770）并存的新版本化
变体入口——不修改、不停止任何已批服务（8765 demo / 8770 v1 / 共享 Doris/RAGFlow 全不动）。

差异（其余与 v1 入口一致）：
- 注入生产 runner=commerce_report_surface_v2.production_runner_v2：真实 Graph/事件/checkpoint
  全链不变；v2 planner（prompt v2 + failclosed 注册自检，commerce_planner_policy_v2）+ 报告面
  投影增量（月度链截断元数据/标题、logistics 链复用已批 v1 投影）；
- 默认独立持久命名空间：--port 8771、--data-dir output/commerce_cohort_v2/_system、
  --output-dir output/commerce_cohort_v2；
- 启动即打印 JSON {serve:"commerce_api_cohort_v2",host,port,pid,started_at_utc,stop}
  （pid=本进程实际 os.getpid()，即监听进程；.venv redirector 父 PID 与此不同属正常）。

正式 run 使用另外 fresh 命名空间/owned 端口（--data-dir/--output-dir 显式传入），不复用本默认目录。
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
sys.path.insert(0, str(REPO / "scripts" / "smoke"))
sys.dont_write_bytecode = True

from commerce_report_surface_v2 import DEFAULT_DATA_DIR, DEFAULT_OUTPUT_DIR, VARIANT  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="commerce_api_serve_cohort_v2")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    ap.add_argument("--max-workers", type=int, default=2)
    a = ap.parse_args()
    import os

    from commerce_report_surface_v2 import production_runner_v2

    from api.commerce_app import create_app

    app = create_app(
        data_dir=a.data_dir, output_root=a.output_dir, runner=production_runner_v2, max_workers=a.max_workers
    )
    print(
        json.dumps(
            {
                "serve": VARIANT,
                "host": a.host,
                "port": a.port,
                "pid": os.getpid(),
                "started_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
                "stop": f"Stop-Process -Id {os.getpid()}",
                "data_dir": a.data_dir,
                "output_dir": a.output_dir,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    import uvicorn

    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
