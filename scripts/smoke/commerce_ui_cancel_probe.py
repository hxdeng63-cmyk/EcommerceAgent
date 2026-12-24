"""M5-06 UI 取消生命周期探针服务（注入面：仅供浏览器真实点击取消验证；非真实业务）。

- 复用已批 api.commerce_app.create_app(runner=可取消慢 runner)；不改任何后端源码。
- 专用 loopback 端口（默认 8767）+ 全新 Temp 数据/输出命名空间；不触碰 8765/Doris/RAGFlow。
- runner 协议同 Temp/m5_api_clarify_handoff/probe.py 实测形状：question_raw/task_id/
  observer/cancel_check/out_dir；本 runner 慢速（≤60s 分片睡眠）且尊重 cancel_check，
  取消即返回 status=cancelled（节点边界语义）。
- 启动后写 ready 文件（PID/port），由调用方以该 PID 停止本进程。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.dont_write_bytecode = True


def make_slow_runner():
    def runner(
        question_raw: str,
        task_id: str,
        *,
        checkpointer=None,
        thread_id=None,
        observer=None,
        cancel_check=None,
        out_dir=None,
        **kw,
    ):
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        now = lambda: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())  # noqa: E731
        observer(
            {
                "contract": "commerce_m5/task_event@1",
                "event_id": "ce_canxprobe" + task_id[-12:] + "01",
                "task_id": task_id,
                "ts_utc": now(),
                "node": "planner",
                "type": "plan_ok",
                "payload_summary": {
                    "probe_only": True,
                    "chain": "monthly_ops",
                    "intent": "month_overview",
                    "status": "ready",
                },
            }
        )
        # 慢速执行：0.5s 分片睡眠，尊重 cancel_check（节点边界语义）
        for _i in range(120):
            if cancel_check and cancel_check():
                return {
                    "status": "cancelled",
                    "task_id": task_id,
                    "decision": {
                        "status": "cancelled",
                        "task_id": task_id,
                        "chain": "monthly_ops",
                        "intent": "month_overview",
                        "report_status": None,
                        "error": None,
                    },
                    "final_state": {"task_id": task_id, "question_raw": question_raw, "plan_status": "cancelled"},
                    "events": [],
                    "out_dir": str(out),
                }
            time.sleep(0.5)
        plan = {
            "contract": "commerce_m5/query_plan@1",
            "plan_id": "qp_canxprobe" + task_id[-8:],
            "chain": "monthly_ops",
            "intent": "month_overview",
            "status": "ready",
            "question_raw": question_raw,
            "params": {},
            "clarifications": [],
            "rejected_reason": None,
            "probe_only": True,
        }
        (out / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "decision.json").write_text(
            json.dumps(
                {
                    "status": "ready",
                    "task_id": task_id,
                    "plan_id": plan["plan_id"],
                    "chain": "monthly_ops",
                    "intent": "month_overview",
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        return {
            "status": "ready",
            "task_id": task_id,
            "decision": {
                "status": "ready",
                "task_id": task_id,
                "plan_id": plan["plan_id"],
                "chain": "monthly_ops",
                "intent": "month_overview",
                "report_status": None,
                "error": None,
            },
            "final_state": {"plan": plan, "plan_status": "ready", "task_id": task_id, "question_raw": question_raw},
            "events": [],
            "out_dir": str(out),
        }

    return runner


def main() -> int:
    ap = argparse.ArgumentParser(prog="commerce_ui_cancel_probe")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--ready", required=True, help="ready 文件路径（写 PID/port）")
    a = ap.parse_args()

    data_dir = Path(r"E:\python\code\MultiAgent\Temp\m5_06_work\cancel_probe_data")
    out_root = Path(r"E:\python\code\MultiAgent\Temp\m5_06_work\cancel_probe_output")
    data_dir.mkdir(parents=True, exist_ok=True)
    out_root.mkdir(parents=True, exist_ok=True)

    import os

    import uvicorn

    from api.commerce_app import create_app

    app = create_app(data_dir=data_dir, output_root=out_root, runner=make_slow_runner(), max_workers=1)
    ready = Path(a.ready)
    ready.parent.mkdir(parents=True, exist_ok=True)
    ready.write_text(
        json.dumps(
            {
                "pid": os.getpid(),
                "port": a.port,
                "kind": "ui_cancel_probe (injected slow runner; probe_only)",
                "started_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
