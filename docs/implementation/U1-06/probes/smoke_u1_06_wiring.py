# -*- coding: utf-8 -*-
"""U1-06 快速接线冒烟（非验收；仅验证 fail-closed 启动/静态资源/参数校验/空清单）。"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
VENV_PY = REPO / ".venv/Scripts/python.exe"
BASE = "http://127.0.0.1:8774"


def get(path, timeout=5.0):
    try:
        with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.read().decode("utf-8", "replace")
        except ValueError:
            return e.code, ""


def post(path, body, timeout=5.0):
    req = urllib.request.Request(BASE + path, method="POST",
                                  data=json.dumps(body).encode("utf-8"),
                                  headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except ValueError:
            return e.code, None


def main() -> int:
    run = REPO / "Temp/u1_06_smoke"
    (run / "conversations").mkdir(parents=True, exist_ok=True)
    (run / "runtime").mkdir(parents=True, exist_ok=True)
    logf = open(run / "server.log", "ab")
    proc = subprocess.Popen(
        [str(VENV_PY), "-X", "utf8", str(REPO / "api/unified_ui_app.py"),
         "--conversations-root", str(run / "conversations"),
         "--runtime-dir", str(run / "runtime"), "--model", "glm-5.4"],
        cwd=str(REPO), stdout=logf, stderr=subprocess.STDOUT)
    results = {}
    try:
        deadline = time.time() + 60
        up = False
        while time.time() < deadline:
            try:
                st, body = get("/healthz", 2.0)
                if st == 200:
                    up = True
                    results["health"] = json.loads(body)
                    break
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        results["server_up"] = up
        if up:
            st, body = get("/api/unified/conversations")
            results["conversations_empty"] = (st == 200 and
                                               json.loads(body) == [])
            st, body = get("/unified")
            results["unified_redirect"] = (st == 200 and
                                            "统一聊天界面" in body)
            st, body = get("/static/unified/app.js")
            results["static_js"] = (st == 200 and "ask/async" in body)
            st, body = get("/static/unified/styles.css")
            results["static_css"] = (st == 200)
            st, r = post("/api/unified/ask/async", {"query": ""})
            results["empty_query_400"] = (st == 400)
            st, r = post("/api/unified/ask/async",
                          {"query": "x", "capability": "bogus"})
            results["bad_capability_400"] = (st == 400)
            st, r = post("/api/unified/ask/async",
                          {"query": "x", "mode": "bogus"})
            results["bad_mode_400"] = (st == 400)
            st, r = post("/api/unified/ask/async",
                          {"query": "x", "timeout_s": 0})
            results["bad_timeout0_400"] = (st == 400)
            st, r = post("/api/unified/ask/async",
                          {"query": "x", "timeout_s": 181})
            results["bad_timeout181_400"] = (st == 400)
            st, r = post("/api/unified/ask/async",
                          {"query": "x", "thread_id": "bad id!"})
            results["bad_thread_400"] = (st == 400)
            st, r = post("/api/unified/ask/async",
                          {"query": "x", "thread_id": 123})
            results["bad_thread_type_400"] = (st == 400)
            st, body = get("/api/unified/conversations/conv_zzz/history")
            results["bad_conv_400"] = (st == 400)
            st, body = get("/api/unified/ui/task/not_a_task")
            results["bad_task_400"] = (st == 400)
            st, body = get("/api/unified/conversations/conv_"
                            + "0" * 32 + "/tasks/ct_" + "0" * 16
                            + "/artifacts/trace.json")
            results["trace_json_denied"] = (st in (404, 400))
            st, body = get("/api/unified/conversations/conv_"
                            + "0" * 32 + "/tasks/ct_" + "0" * 16
                            + "/artifacts/report.json")
            results["unknown_artifact_404"] = (st == 404)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()
        time.sleep(1.0)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            results["port_released"] = s.connect_ex(("127.0.0.1", 8774)) != 0
    print(json.dumps(results, ensure_ascii=False, indent=1))
    ok = (results.get("server_up") and results.get("conversations_empty")
          and results.get("unified_redirect") and results.get("static_js")
          and results.get("static_css") and results.get("empty_query_400")
          and results.get("bad_capability_400") and results.get("bad_mode_400")
          and results.get("bad_timeout0_400") and results.get("bad_timeout181_400")
          and results.get("bad_thread_400") and results.get("bad_thread_type_400")
          and results.get("bad_conv_400") and results.get("bad_task_400")
          and results.get("trace_json_denied") and results.get("unknown_artifact_404")
          and results.get("port_released"))
    print("SMOKE", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
