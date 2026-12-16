# -*- coding: utf-8 -*-
"""U1-05 失败点聚焦复现（真实 8774 子进程；仅诊断用，不算验收证据）。
复现 U_research 与 T_timeout 两类诚实错误回执，输出完整响应 JSON 定位根因。
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
import httpx  # noqa: E402

BASE = "http://127.0.0.1:8774"


def main() -> int:
    run_id = time.strftime("%Y%m%dT%H%M%S", time.localtime())
    ev = REPO / "docs/implementation/U1-05/probes/evidence" / f"repro_{run_id}"
    (ev / "conversations").mkdir(parents=True, exist_ok=True)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        s.bind(("127.0.0.1", 8774))
    logf = open(ev / "server.log", "ab")
    proc = subprocess.Popen(
        [sys.executable, "-X", "utf8", str(REPO / "api/unified_app.py"),
         "--conversations-root", str(ev / "conversations"),
         "--runtime-dir", str(ev / "runtime"), "--model", "glm-5.4"],
        cwd=str(REPO), stdout=logf, stderr=subprocess.STDOUT)
    try:
        deadline = time.time() + 60
        while time.time() < deadline:
            try:
                if httpx.get(f"{BASE}/healthz", timeout=2.0).status_code == 200:
                    break
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        tid = f"repro-{run_id}"
        ar = httpx.post(f"{BASE}/api/unified/ask",
                         json={"query": "请检索公开资料：2018年前后巴西电商物流包裹延迟报告，"
                                        "并给出真实URL与检索时间。",
                                "thread_id": tid, "capability": "research"},
                         timeout=300.0).json()
        print("=== RESEARCH RESPONSE ===")
        print(json.dumps({k: v for k, v in ar.items() if k != "guard_response"},
                          ensure_ascii=False, indent=2)[:3000])
        at = httpx.post(f"{BASE}/api/unified/ask",
                         json={"query": "2018年5月的订单差评率是多少？",
                                "thread_id": tid, "timeout_s": 3},
                         timeout=120.0).json()
        print("=== TIMEOUT RESPONSE ===")
        print(json.dumps({k: v for k, v in at.items() if k != "guard_response"},
                          ensure_ascii=False, indent=2)[:3000])
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
