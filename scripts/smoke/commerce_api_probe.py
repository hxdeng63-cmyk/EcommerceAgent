# -*- coding: utf-8 -*-
"""M5-05 commerce API 真实业务链探针 CLI（所有权：scripts/smoke/commerce_api_probe.py，新文件）。

向运行中的 commerce_api 提交真实问句并轮询至终态，拉取事件/产物摘要落盘。
仅用于真实链证据采集；不注入任何 fake。用法：
  python -X utf8 scripts/smoke/commerce_api_probe.py --base http://127.0.0.1:8765 \
      --question "..." [--client-request-id X] [--task-id-out PATH] [--evidence PATH]
exit 0=终态 succeeded；2=终态非 succeeded（clarify/failed/cancelled 等如实）；1=异常。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True


def main() -> int:
    ap = argparse.ArgumentParser(prog="commerce_api_probe")
    ap.add_argument("--base", default="http://127.0.0.1:8765")
    ap.add_argument("--question", required=True)
    ap.add_argument("--client-request-id", default=None)
    ap.add_argument("--timeout-s", type=float, default=600.0)
    ap.add_argument("--evidence", default=None, help="证据 JSON 落盘路径")
    a = ap.parse_args()

    import httpx
    c = httpx.Client(base_url=a.base, timeout=30, trust_env=False)
    body = {"question": a.question}
    if a.client_request_id:
        body["client_request_id"] = a.client_request_id
    r = c.post("/api/commerce/tasks", json=body)
    if r.status_code not in (200, 202):
        print(json.dumps({"probe": "submit_failed", "status": r.status_code,
                           "error": r.json().get("error")}, ensure_ascii=False))
        return 1
    task = r.json()["task"]
    tid = task["task_id"]
    outcome = r.json()["outcome"]
    t0 = time.time()
    final = task
    while time.time() - t0 < a.timeout_s:
        final = c.get(f"/api/commerce/tasks/{tid}").json()["task"]
        if final["state"] in ("succeeded", "failed", "cancelled", "interrupted",
                               "awaiting_clarification"):
            break
        time.sleep(1.0)
    ev = c.get(f"/api/commerce/tasks/{tid}/events", params={"limit": 1000}).json()
    arts = c.get(f"/api/commerce/tasks/{tid}/artifacts").json()
    ev_digest = [{"seq": e["seq"], "node": e["node"], "type": e["type"],
                   "versions": e.get("versions")} for e in ev["events"]]
    evidence = {"probe": "ok", "submit_status": r.status_code, "outcome": outcome,
                 "task_id": tid, "final_state": final["state"], "chain": final["chain"],
                 "plan_fingerprint": final.get("plan_fingerprint"),
                 "progress": final.get("progress"), "result_ref": final.get("result_ref"),
                 "error": final.get("error"), "event_count": len(ev_digest),
                 "event_digest": ev_digest,
                 "artifacts": arts.get("artifacts"),
                 "elapsed_s": round(time.time() - t0, 1),
                 "body_hash_head": hashlib.sha256(a.question.encode("utf-8"))
                                    .hexdigest()[:16]}
    if a.evidence:
        p = Path(a.evidence)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(evidence, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: evidence[k] for k in ("probe", "task_id", "final_state", "chain",
                                                "outcome", "event_count", "elapsed_s")},
                      ensure_ascii=False))
    return 0 if evidence["final_state"] == "succeeded" else 2


if __name__ == "__main__":
    sys.exit(main())
