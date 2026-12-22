"""M5-07 正式 40 runner（所有权：evaluation/commerce/runner/run_formal40.py，新文件）。

职责（正式运行轮执行；本文件创建于 freeze 回合，正式 40 明令不在 freeze 回合运行）：
- 全新自有命名空间守卫：output/commerce/formalrun40/<run_id> 不存在才可开跑；
  独立 data-dir/output-dir/owned port；不清空 demo 8765 数据；不改全局 provider。
- 逐例 POST（question=冻结原样；crid={case_id}-r{round}）→ 断言 outcome=created
  （dedup_existing=命名空间污染即停，不重试未知 POST）。
- 34 正常 transport 例（24 业务+8 澄清 在主实例；2 边界 F-05/F-06 在独立 boundary 实例，
  避免 F-05 与 L-12 同问句 dedup 污染）+ 6 harness 例（fault 实例+2 lifecycle 实例，经
  evaluation/commerce/harness/）。
- 证据束：<run_dir>/run_manifest.json + artifacts/<cid>/；判分交 grader_v1（分离）。

用法：
  .venv/Scripts/python.exe -X utf8 evaluation/commerce/runner/run_formal40.py \
      --round 1 --port-main 8801 --port-boundary 8802 --port-fault 8803 \
      --port-f07 8804 --port-f08 8805 [--dry-run] [--phase all]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
for p in (str(REPO / "services"), str(REPO / "scripts" / "smoke"), str(HERE.parent / "harness")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_fault_harness as fh  # noqa: E402

BINDING_API = REPO / "evaluation/commerce/bindings/api_v1/binding.json"
CASES = REPO / "evaluation/commerce/cases/acceptance/cases.json"
HARNESS_RESOLUTION = REPO / "evaluation/commerce/bindings/grader_v1/harness_resolution.json"
RUN_ROOT = REPO / "output/commerce/formalrun40"

MAIN_CASES = (
    [f"ACC-V-M-{i:02d}" for i in range(1, 13)]
    + [f"ACC-V-L-{i:02d}" for i in range(1, 13)]
    + [f"ACC-O-{i:02d}" for i in range(1, 9)]
)
BOUNDARY_CASES = ["ACC-F-05", "ACC-F-06"]
FAULT_CASES = ["ACC-F-01", "ACC-F-02", "ACC-F-04", "ACC-F-03"]  # 先 entry 失败后 drift（connect 包装一次性）
LIFECYCLE_CASES = ["ACC-F-07", "ACC-F-08"]
TIMEOUTS = {"ACC-V-M": 900.0, "ACC-V-L": 900.0, "ACC-O": 300.0, "ACC-F-05": 900.0, "ACC-F-06": 900.0}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex(("127.0.0.1", port)) != 0


class ServeHandle:
    def __init__(self, name: str, proc: subprocess.Popen, port: int, data_dir: Path, output_dir: Path, log_path: Path):
        self.name = name
        self.proc = proc
        self.port = port
        self.data_dir = str(data_dir)
        self.output_dir = str(output_dir)
        self.log_path = str(log_path)
        self.pid = proc.pid
        self.started_at = _now()
        from commerce_fault_harness import Client

        self.client = Client(port)
        ok = self.client.wait_health(timeout_s=90.0)
        if not ok:
            self.stop()
            raise RuntimeError(f"serve {name} on port {port} failed health check")

    def evidence(self) -> dict:
        return {
            "instance": self.name,
            "pid": self.pid,
            "port": self.port,
            "data_dir": self.data_dir,
            "output_dir": self.output_dir,
            "started_at_utc": self.started_at,
            "stop": f"Stop-Process -Id {self.pid}",
        }

    def stop(self) -> None:
        try:
            self.proc.terminate()
            self.proc.wait(timeout=15)
        except Exception:  # noqa: BLE001
            try:
                self.proc.kill()
            except Exception:  # noqa: BLE001
                pass


def spawn_production_serve(
    name: str, port: int, data_dir: Path, output_dir: Path, log_path: Path, serve_entry: str = "cohort_v1"
) -> ServeHandle:
    """生产 serve（正式 40 主/边界实例）：按 serve_entry 选择入口。

    - cohort_v1（v2 real mode 默认）：scripts/smoke/commerce_api_serve_cohort_v1.py
      （生产 runner 注入报告面投影 fns；真实 Planner/Graph/SQL/RAG 全链不变）；
    - approved05：scripts/smoke/commerce_api_serve.py（已批 05 原入口，仅兼容对照用）。
    两者均为真实生产入口（无注入/fake）；故障/生命周期实例不走此函数。"""
    if serve_entry == "cohort_v1":
        script = REPO / "scripts/smoke/commerce_api_serve_cohort_v1.py"
    elif serve_entry == "approved05":
        script = REPO / "scripts/smoke/commerce_api_serve.py"
    else:
        raise ValueError(f"unknown serve_entry: {serve_entry}")
    data_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    env = dict(__import__("os").environ)
    env["PYTHONUTF8"] = "1"
    log = open(log_path, "ab")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-X",
            "utf8",
            str(script),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--data-dir",
            str(data_dir),
            "--output-dir",
            str(output_dir),
            "--max-workers",
            "2",
        ],
        cwd=str(REPO),
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    return ServeHandle(name, proc, port, data_dir, output_dir, log_path)


def load_inputs() -> tuple[dict, dict, dict]:
    binding_api = json.loads(BINDING_API.read_text(encoding="utf-8"))
    cases = {c["id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))["cases"]}
    hres = json.loads(HARNESS_RESOLUTION.read_text(encoding="utf-8"))
    return binding_api, cases, hres


def question_for(cid: str, binding_api: dict, cases: dict, hres: dict) -> tuple[str, str]:
    """返回 (question, source)。api_v1 binding 权威；harness/boundary 案例取 harness_resolution 冻结 pin。"""
    cb = next((x for x in binding_api["case_bindings"] if x["id"] == cid), None)
    if (
        cb
        and isinstance(cb.get("request", {}).get("body"), dict)
        and isinstance(cb["request"]["body"].get("question"), str)
        and not cb["request"]["body"]["question"].startswith(("正常问句", "PENDING"))
    ):
        return cb["request"]["body"]["question"], "api_v1_binding"
    pin = (hres.get("frozen_questions", {}).get("pin") or {}).get(cid) or {}
    q = pin.get("question")
    if not q:
        raise RuntimeError(f"no frozen question for {cid}")
    return q, "harness_resolution"


def run_normal_case(run: dict, handle: ServeHandle, cid: str, question: str, crid: str, run_dir: Path) -> dict:
    cli = handle.client
    st, body = cli.post_task(question, crid)
    entry = {
        "id": cid,
        "crid": crid,
        "question": question,
        "question_source": run["question_sources"][cid],
        "http_status": st,
        "instance": handle.name,
        "request_at_utc": _now(),
    }
    if st != 202:
        entry["outcome"] = f"unexpected_http_{st}"
        entry["response"] = body
        run["abort"] = f"{cid}: POST status={st}（不盲重放，如实记录并停止）"
        return entry
    outcome = body.get("outcome")
    entry["outcome"] = outcome
    task0 = body.get("task") or {}
    entry["task_id"] = task0.get("task_id")
    entry["created_at_utc"] = task0.get("created_at_utc")
    if outcome != "created":
        run["abort"] = f"{cid}: outcome={outcome}（首轮必须 created；dedup=命名空间污染信号，立即停止不继续）"
        return entry
    budget = next((v for k, v in TIMEOUTS.items() if cid.startswith(k)), 900.0)
    task, events = cli.wait_terminal(entry["task_id"], timeout_s=budget)
    entry["final_task_dto"] = task
    entry["finished_at_utc"] = _now()
    entry["events_summary"] = {"count": len(events), "types": sorted({e.get("type") for e in events})}
    arts = cli.download_artifacts(entry["task_id"], run_dir / "artifacts" / cid)
    entry["artifacts"] = arts
    # 模型身份与计数（trace.json artifact；只读解析）
    tp = run_dir / "artifacts" / cid / "trace.json"
    if tp.exists():
        try:
            trace = json.loads(tp.read_text(encoding="utf-8"))
            pt = ((trace.get("run_record") or {}).get("planner_trace")) or {}
            entry["model_identity"] = pt.get("model_identity")
            entry["counters"] = pt.get("counters")
        except Exception as e:  # noqa: BLE001
            entry["trace_parse_error"] = type(e).__name__
    return entry


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="run_formal40")
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--port-main", type=int, default=8801)
    ap.add_argument("--port-boundary", type=int, default=8802)
    ap.add_argument("--port-fault", type=int, default=8803)
    ap.add_argument("--port-f07", type=int, default=8804)
    ap.add_argument("--port-f08", type=int, default=8805)
    ap.add_argument("--phase", default="all", choices=["all", "A", "B", "C"])  # D=manifest 落盘（all 含）
    ap.add_argument(
        "--serve-entry",
        default="cohort_v1",
        choices=["cohort_v1", "approved05"],
        help="主/边界实例生产入口（v2 real mode 默认 cohort_v1=投影变体；"
        "approved05=已批原入口仅兼容对照）；故障/生命周期实例不受此参数影响",
    )
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    # ---- namespace guard ----
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    run_id = f"r{a.round}_{stamp}"
    run_dir = RUN_ROOT / run_id
    if run_dir.exists():
        print(
            json.dumps({"ok": False, "abort": f"run_dir exists: {run_dir}（不允许复用命名空间）"}, ensure_ascii=False)
        )
        return 2
    for port in (a.port_main, a.port_boundary, a.port_fault, a.port_f07, a.port_f08):
        if not port_free(port):
            print(json.dumps({"ok": False, "abort": f"port {port} not free"}, ensure_ascii=False))
            return 2
    binding_api, cases, hres = load_inputs()
    question_sources = {}
    for cid in MAIN_CASES + BOUNDARY_CASES:
        question_sources[cid] = question_for(cid, binding_api, cases, hres)[1]

    run = {
        "run_id": run_id,
        "round": a.round,
        "started_at_utc": _now(),
        "mode": "formal40",
        "frozen_inputs": {
            "api_binding": sha256_file(BINDING_API),
            "cases": sha256_file(CASES),
            "harness_resolution": sha256_file(HARNESS_RESOLUTION),
        },
        "question_sources": question_sources,
        "cases": {},
        "harness": {},
        "instances": {},
        "abort": None,
        "shared_evidence_before": fh.shared_evidence(),
    }
    (run_dir / "artifacts").mkdir(parents=True, exist_ok=True)

    if a.dry_run:
        run["dry_run"] = True
        run["plan"] = {
            "main": MAIN_CASES,
            "boundary": BOUNDARY_CASES,
            "fault_order": FAULT_CASES,
            "lifecycle": LIFECYCLE_CASES,
            "ports": {
                "main": a.port_main,
                "boundary": a.port_boundary,
                "fault": a.port_fault,
                "f07": a.port_f07,
                "f08": a.port_f08,
            },
        }
        (run_dir / "run_manifest.json").write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({"ok": True, "dry_run": True, "run_dir": str(run_dir)}, ensure_ascii=False))
        return 0

    handles: list[ServeHandle] = []
    try:
        # ---- Phase A：主实例 ----
        hmain = spawn_production_serve(
            "normal_main",
            a.port_main,
            run_dir / "data_main",
            run_dir / "output_main",
            run_dir / "serve_main.log",
            serve_entry=a.serve_entry,
        )
        handles.append(hmain)
        run["instances"]["normal_main"] = hmain.evidence()
        run["phase_a_at_utc"] = _now()

        # ---- Phase B：32 例主实例 + 2 边界例独立实例 ----
        if a.phase in ("all", "B"):
            for cid in MAIN_CASES:
                q, _src = question_for(cid, binding_api, cases, hres)
                ent = run_normal_case(run, hmain, cid, q, f"{cid}-r{a.round}", run_dir)
                run["cases"][cid] = ent
                (run_dir / "run_manifest.json").write_text(
                    json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8"
                )
                if run["abort"]:
                    break
            if not run["abort"]:
                hbound = spawn_production_serve(
                    "boundary",
                    a.port_boundary,
                    run_dir / "data_boundary",
                    run_dir / "output_boundary",
                    run_dir / "serve_boundary.log",
                    serve_entry=a.serve_entry,
                )
                handles.append(hbound)
                run["instances"]["boundary"] = hbound.evidence()
                for cid in BOUNDARY_CASES:
                    q, _src = question_for(cid, binding_api, cases, hres)
                    ent = run_normal_case(run, hbound, cid, q, f"{cid}-r{a.round}", run_dir)
                    run["cases"][cid] = ent
                    (run_dir / "run_manifest.json").write_text(
                        json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8"
                    )
                    if run["abort"]:
                        break

        # ---- Phase C：6 harness 例（真实 app 全链；副本注入/自有进程重启） ----
        if a.phase in ("all", "C") and not run["abort"]:
            copies = fh.prepare_copies(run_dir / "harness_work")
            hfault = fh.spawn_serve(
                port=a.port_fault,
                data_dir=run_dir / "data_fault",
                output_dir=run_dir / "output_fault",
                copies=copies,
                flip=True,
                log_path=run_dir / "serve_fault.log",
            )
            handles.append(
                ServeHandle(
                    "fault",
                    hfault["proc"],
                    a.port_fault,
                    run_dir / "data_fault",
                    run_dir / "output_fault",
                    run_dir / "serve_fault.log",
                )
            )
            run["instances"]["fault"] = handles[-1].evidence()
            run["instances"]["fault"]["copies"] = copies
            try:
                for cid in FAULT_CASES:
                    q = fh.HARNESS_QUESTIONS[cid]
                    crid = f"{cid}-r{a.round}"
                    try:
                        if cid == "ACC-F-03":
                            rec = fh.run_state_drift_case(
                                cid,
                                port=a.port_fault,
                                handle=hfault,
                                copies=copies,
                                workdir=run_dir / "harness_work",
                                crid=crid,
                            )
                        else:
                            rec = fh.run_fault_case(
                                cid,
                                port=a.port_fault,
                                handle=hfault,
                                copies=copies,
                                workdir=run_dir / "harness_work",
                                crid=crid,
                            )
                    except Exception as e:  # noqa: BLE001 — harness 异常=该例如实失败记录
                        rec = {"harness_error": type(e).__name__, "detail": str(e)[:200]}
                    rec["id"] = cid
                    rec["crid"] = crid
                    rec["question"] = q
                    run["harness"][cid] = rec
                    (run_dir / "run_manifest.json").write_text(
                        json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8"
                    )
                    fh.flavor_clean(copies)  # 例间恢复副本干净态
            finally:
                fh.stop_serve(hfault)
            # lifecycle（各自独立实例；函数内部自行 spawn/stop）
            try:
                lc = fh.run_lifecycle_flow(
                    LIFECYCLE_CASES,
                    port_f7=a.port_f07,
                    port_f8=a.port_f08,
                    workdir=run_dir / "harness_work",
                    crids={cid: f"{cid}-r{a.round}" for cid in LIFECYCLE_CASES},
                )
                run["harness"].update(lc)
            except Exception as e:  # noqa: BLE001
                for cid in LIFECYCLE_CASES:
                    run["harness"].setdefault(cid, {"harness_error": type(e).__name__, "detail": str(e)[:200]})
            (run_dir / "run_manifest.json").write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        run["shared_evidence_after"] = fh.shared_evidence()
        before = run.get("shared_evidence_before") or {}
        run["shared_unchanged"] = (before == run["shared_evidence_after"]) and bool(before)
        for h in handles:
            h.stop()
        run["ended_at_utc"] = _now()
        (run_dir / "run_manifest.json").write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")

    aborted = bool(run["abort"])
    print(
        json.dumps(
            {
                "ok": not aborted,
                "run_dir": str(run_dir),
                "cases_recorded": len(run["cases"]),
                "harness_recorded": len(run["harness"]),
                "abort": run["abort"],
                "shared_unchanged": run["shared_unchanged"],
            },
            ensure_ascii=False,
        )
    )
    return 1 if aborted else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
