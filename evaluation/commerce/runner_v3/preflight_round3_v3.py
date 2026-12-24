"""round3 v3 端到端预检（所有权：evaluation/commerce/runner_v3/preflight_round3_v3.py，新文件）。

授权：M5-07_repair_round3_authorization.json（stop_boundary：最多 2 个 generic 真实模型
端到端预检；非正式成绩；不反复对 40 刷模型）。
- P1 明确不支持业务（generic，无 caseID 路由）：期望 v3 哨兵信封——plan.status=unsupported、
  chain 非 null（monthly_ops 信封）、intent=哨兵 "unsupported"、rejected_reason 在场、
  无编造 intent；task 终态如实记录。
- P2 合法 monthly（generic 双月金额对比）：期望 ready month_pair_compare 且 params 无
  compare/needs_reviews/metrics_logistics（BF-05 链反约束经真实模型遵守）；真实 Doris
  执行 → report.status=complete_verified。
- 链路：cohort_v3 serve（production_runner_v3=v3 planner + surface v2 全套）fresh 目录
  owned 端口 8772；每问至多 1 次 POST（created 断言；不盲重试）；结束停自有 serve。
若形状继续失败：保留 trace 诊断（不增预算/不换 provider/不静默 retry），回合结束交 root。
"""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PORT = 8772
PREFLIGHTS = [
    {
        "pid": "P1-unsupported-envelope",
        "q": "店铺的营销活动ROI是多少？",
        "expect": {
            "plan_status": "unsupported",
            "intent": "unsupported",
            "chain_non_null": True,
            "rejected_reason_present": True,
        },
    },
    {
        "pid": "P2-legal-monthly",
        "q": "比较2018年5月与6月的商品金额",
        "expect": {
            "plan_status": "ready",
            "intent": "month_pair_compare",
            "forbidden_params": ["compare", "needs_reviews", "metrics_logistics"],
        },
    },
]


def main() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            print(json.dumps({"ok": False, "abort": f"port {PORT} not free"}, ensure_ascii=False))
            return 2
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    run_dir = REPO / "output/commerce/preflight_round3_v3" / stamp
    (run_dir / "artifacts").mkdir(parents=True, exist_ok=True)
    data_dir, out_dir = run_dir / "data", run_dir / "output"
    data_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    log = open(run_dir / "serve.log", "ab")
    import os

    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-X",
            "utf8",
            str(REPO / "scripts/smoke/commerce_api_serve_cohort_v3.py"),
            "--host",
            "127.0.0.1",
            "--port",
            str(PORT),
            "--data-dir",
            str(data_dir),
            "--output-dir",
            str(out_dir),
            "--max-workers",
            "1",
        ],
        cwd=str(REPO),
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{PORT}"
    result = {
        "record_type": "round3 v3 端到端预检（≤2 generic 真实模型；非正式成绩）",
        "started_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "run_dir": str(run_dir),
        "preflights": [],
    }
    ok_all = True
    try:
        deadline = time.monotonic() + 90
        healthy = False
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(base + "/api/commerce/health", timeout=5) as r:
                    if r.status == 200:
                        healthy = True
                        break
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        if not healthy:
            raise RuntimeError("serve health timeout")

        def req(method: str, path: str, body=None):
            data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
            r = urllib.request.Request(
                base + path, data=data, method=method, headers={"Content-Type": "application/json"} if data else {}
            )
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        for pf in PREFLIGHTS:
            st, body = req(
                "POST", "/api/commerce/tasks", {"question": pf["q"], "client_request_id": f"PRE-R3-{pf['pid']}-{stamp}"}
            )
            entry = {"pid": pf["pid"], "question": pf["q"], "http_status": st, "post_outcome": body.get("outcome")}
            if st != 202 or body.get("outcome") != "created":
                entry["ok"] = False
                entry["error"] = f"outcome={body.get('outcome')}（不盲重试）"
                result["preflights"].append(entry)
                ok_all = False
                continue
            tid = body["task"]["task_id"]
            t0 = time.monotonic()
            task = {}
            while time.monotonic() - t0 < 900:
                _, tb = req("GET", f"/api/commerce/tasks/{tid}")
                task = tb.get("task") or {}
                if task.get("state") in ("succeeded", "failed", "cancelled", "awaiting_clarification", "interrupted"):
                    break
                time.sleep(2.0)
            entry["task_state"] = task.get("state")
            # plan.json 读取（终态任务产物面）
            try:
                with urllib.request.urlopen(
                    base + f"/api/commerce/tasks/{tid}/artifacts/plan.json", timeout=15
                ) as resp:
                    plan = json.loads(resp.read().decode("utf-8"))
            except Exception as e:  # noqa: BLE001
                plan = None
                entry["plan_read_error"] = type(e).__name__
            checks = {}
            exp = pf["expect"]
            if plan is not None:
                checks["plan_status"] = plan.get("status") == exp.get("plan_status")
                if "intent" in exp:
                    checks["intent"] = plan.get("intent") == exp["intent"]
                if exp.get("chain_non_null"):
                    checks["chain_non_null"] = plan.get("chain") in ("monthly_ops", "logistics_bad_review")
                if exp.get("rejected_reason_present"):
                    checks["rejected_reason_present"] = bool(plan.get("rejected_reason"))
                params = plan.get("params") or {}
                for bad_field in exp.get("forbidden_params", []):
                    checks[f"no_{bad_field}"] = not params.get(bad_field)
            else:
                checks["plan_artifact"] = False
            entry["observed"] = {
                "status": (plan or {}).get("status"),
                "chain": (plan or {}).get("chain"),
                "intent": (plan or {}).get("intent"),
                "rejected_reason": (plan or {}).get("rejected_reason"),
                "params": {
                    k: v
                    for k, v in ((plan or {}).get("params") or {}).items()
                    if k
                    in (
                        "d07_question_key",
                        "months",
                        "compare",
                        "needs_reviews",
                        "metrics_monthly",
                        "metrics_logistics",
                    )
                },
            }
            entry["checks"] = checks
            entry["ok"] = all(checks.values()) if checks else False
            ok_all = ok_all and entry["ok"]
            result["preflights"].append(entry)
            print(
                json.dumps(
                    {"pid": pf["pid"], "task_state": entry.get("task_state"), "ok": entry["ok"], "checks": checks},
                    ensure_ascii=False,
                ),
                flush=True,
            )
        result["verdict_pass"] = ok_all
    except Exception as e:  # noqa: BLE001
        result["error"] = {"type": type(e).__name__, "detail": str(e)[:300]}
        result["verdict_pass"] = False
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=15)
        except Exception:  # noqa: BLE001
            proc.kill()
        log.close()
        result["ended_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        (run_dir / "preflight_result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    print(json.dumps({"ok": result.get("verdict_pass"), "run_dir": str(run_dir)}, ensure_ascii=False))
    return 0 if result.get("verdict_pass") else 1


if __name__ == "__main__":
    sys.exit(main())
