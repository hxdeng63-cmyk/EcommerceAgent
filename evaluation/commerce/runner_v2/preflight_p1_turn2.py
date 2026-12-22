"""P1 turn2 端到端 preflight（所有权：evaluation/commerce/runner_v2/preflight_p1_turn2.py，新文件）。

目的：证明生产 v2 对 M-02 问句（比较2018年6月与7月商品金额、环比和品类贡献——通用
month_pair_compare 问句，非新造语义）真实输出 category_delta（Δshare 表）且 grader_v3
在 P1 判据下判 correct（生产出表→判据识别→计分子链路贯通）。
- 真实链：cohort_v2 serve（v2 planner[prompt v2] + 真实 Graph + 真实 Doris + surface v2 投影）；
  全新 fresh 目录 + owned 端口 8851；单问句；非正式 40（formal-2 明令禁止）；
- 核对：report.stats.category_delta 与冻结 oracle m11_delta_share_pp 逐条机械对照（preflight
  验证侧；生产链路本体零 oracle 读取）；MD 表与判据解析器格式兼容；
- 判分：grader_v3 对单例 bundle（M-02 全部冻结判据）独立进程判分，期望 outcome=correct。
凭据只从既有私有配置内存读取；不打印任何密钥；有界等待；不盲重试 POST。
"""

from __future__ import annotations

import hashlib
import json
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
for p in (str(REPO / "services"), str(REPO / "scripts" / "smoke")):
    if p not in sys.path:
        sys.path.insert(0, p)

PORT = 8851
QUESTION = "比较2018年6月与7月商品金额、环比和品类贡献"
CRID = "PREFLIGHT-P1-T2-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
RUN_DIR = REPO / "output/commerce/preflight_p1_turn2" / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def sha_bytes(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def main() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            print(json.dumps({"ok": False, "abort": f"port {PORT} not free"}, ensure_ascii=False))
            return 2
    (RUN_DIR / "artifacts").mkdir(parents=True, exist_ok=True)
    data_dir, out_dir = RUN_DIR / "data", RUN_DIR / "output"
    data_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    log = open(RUN_DIR / "serve.log", "ab")
    import os

    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-X",
            "utf8",
            str(REPO / "scripts/smoke/commerce_api_serve_cohort_v2.py"),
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
        "record_type": "P1 turn2 端到端 preflight（真实链单例；非正式成绩）",
        "question": QUESTION,
        "crid": CRID,
        "run_dir": str(RUN_DIR),
        "started_at_utc": _now(),
    }
    ok = False
    try:
        # health 等待（有界）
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

        st, body = req("POST", "/api/commerce/tasks", {"question": QUESTION, "client_request_id": CRID})
        result["post"] = {"http_status": st, "outcome": body.get("outcome")}
        if st != 202 or body.get("outcome") != "created":
            raise RuntimeError(f"POST outcome={body.get('outcome')}（dedup/异常即停不重试）")
        tid = body["task"]["task_id"]
        # 有界轮询至终态
        t0 = time.monotonic()
        while time.monotonic() - t0 < 900:
            _, tb = req("GET", f"/api/commerce/tasks/{tid}")
            task = tb.get("task") or {}
            if task.get("state") in ("succeeded", "failed", "cancelled", "awaiting_clarification", "interrupted"):
                break
            time.sleep(2.0)
        result["final_state"] = task.get("state")
        if task.get("state") != "succeeded":
            raise RuntimeError(f"task state={task.get('state')}（如实失败）")
        # 产物下载
        _, ab = req("GET", f"/api/commerce/tasks/{tid}/artifacts")
        arts = {}
        for a in ab.get("artifacts") or []:
            aid = a["artifact_id"]
            with urllib.request.urlopen(
                urllib.request.Request(base + f"/api/commerce/tasks/{tid}/artifacts/{aid}"), timeout=30
            ) as resp:
                data = resp.read()
            p = RUN_DIR / "artifacts" / aid
            p.write_bytes(data)
            arts[aid] = {"path": str(p), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        # category_delta 逐条核对冻结 oracle（preflight 验证侧）
        report = json.loads((RUN_DIR / "artifacts" / "report.json").read_text(encoding="utf-8"))
        delta = report.get("stats", {}).get("category_delta")
        if not delta or not delta.get("rows"):
            raise RuntimeError("report.stats.category_delta 缺失（生产未投影）")
        oracle = json.loads(
            (REPO / "evaluation/commerce/cases/oracle/results/m5_source_oracles.json").read_text(encoding="utf-8")
        )
        want = oracle["monthly_chain_candidate"]["m11_delta_share_pp"]["2018-06->2018-07"]["delta_share_pp_4dp"]
        got = {r["category"]: r["delta_share_pp"] for r in delta["rows"]}
        mism = sorted(c for c in set(want) | set(got) if str(want.get(c)) != str(got.get(c)))
        md_text = (RUN_DIR / "artifacts" / "report.md").read_text(encoding="utf-8")
        m = re.search(r"### 品类占比变化 Δshare[^\n]*\n[^\n]*\n\|---\|---\|\n(.*?)\n\n", md_text, re.S)
        plan = json.loads((RUN_DIR / "artifacts" / "plan.json").read_text(encoding="utf-8"))
        result["production"] = {
            "intent": plan.get("intent"),
            "key": (plan.get("params") or {}).get("d07_question_key"),
            "status": plan.get("status"),
            "delta_rows": delta.get("rows_total"),
            "delta_source_dataset_ref": delta.get("source", {}).get("dataset_ref"),
            "delta_sql_sha256": delta.get("source", {}).get("sql_sha256"),
            "delta_vs_oracle_mismatches": len(mism),
            "delta_mismatch_sample": mism[:5],
            "md_table_parse_ok": m is not None,
            "md_business_name_ok": bool(m) and ("贡献占比变化" in md_text and "百分点" in md_text),
            "report_status": report.get("status"),
        }
        # 单例 bundle + 独立判分（grader_v3 子进程）
        entry = {
            "id": "ACC-V-M-02",
            "crid": CRID,
            "question": QUESTION,
            "question_source": "generic month_pair_compare（preflight）",
            "http_status": st,
            "instance": "preflight_cohort_v2",
            "request_at_utc": result["started_at_utc"],
            "outcome": "created",
            "task_id": tid,
            "final_task_dto": task,
            "finished_at_utc": _now(),
            "artifacts": arts,
        }
        run_manifest = {
            "run_id": RUN_DIR.name,
            "mode": "preflight_p1_single_case",
            "started_at_utc": result["started_at_utc"],
            "cases": {"ACC-V-M-02": entry},
            "harness": {},
            "_run_dir": str(RUN_DIR),
        }
        (RUN_DIR / "run_manifest.json").write_text(
            json.dumps(run_manifest, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        gout = RUN_DIR / "grader_verdicts.json"
        g = subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                "-B",
                str(REPO / "evaluation/commerce/grader_v3/grader.py"),
                "--run-dir",
                str(RUN_DIR),
                "--out",
                str(gout),
            ],
            cwd=str(REPO),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=300,
        )
        result["grader_exit_code"] = g.returncode
        verd = json.loads(gout.read_text(encoding="utf-8"))
        m02 = next(v for v in verd["per_case"] if v["id"] == "ACC-V-M-02")
        result["grader_m02"] = {
            "outcome_class": m02.get("outcome_class"),
            "numerator_counted": m02.get("numerator_counted"),
            "hard_block": m02.get("hard_block"),
            "dims": {k: v2["verdict"] for k, v2 in m02["dims"].items()},
        }
        prod = result["production"]
        ok = (
            result["final_state"] == "succeeded"
            and prod["delta_rows"] == 69
            and prod["delta_vs_oracle_mismatches"] == 0
            and prod["md_table_parse_ok"]
            and prod["md_business_name_ok"]
            and m02.get("outcome_class") == "correct"
            and m02.get("numerator_counted") is True
            and not m02.get("hard_block")
        )
        result["verdict_pass"] = ok
    except Exception as e:  # noqa: BLE001 — preflight 失败如实记录
        result["error"] = {"type": type(e).__name__, "detail": str(e)[:300]}
        result["verdict_pass"] = False
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=15)
        except Exception:  # noqa: BLE001
            proc.kill()
        log.close()
        result["ended_at_utc"] = _now()
        (RUN_DIR / "preflight_result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    print(json.dumps(result, ensure_ascii=False)[:2000])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
