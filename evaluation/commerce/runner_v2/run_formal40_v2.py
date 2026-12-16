# -*- coding: utf-8 -*-
"""M5-07 正式 40 runner v2（所有权：evaluation/commerce/runner_v2/run_formal40_v2.py，新文件）。

来源链：改编自已批 v1 evaluation/commerce/runner/run_formal40.py（只读旧源，零字节改动），
按 root 整改授权 M5-07_repair_v2_authorization.json 适配 v2 生产栈：
- 主/边界实例入口=cohort_v2（scripts/smoke/commerce_api_serve_cohort_v2.py：
  production_runner_v2=真实 Graph + v2 planner[prompt v2+failclosed 自检] + surface v2 投影）；
- 故障/生命周期段=evaluation/commerce/harness_v2（候选 pro28 已核采纳：每 fault 独立 store、
  原 frozen 问句、真实 barrier+实际 child kill、F-08 A/B 独立实证、模型0 恒标记）；
- 判据=evaluation/commerce/grader_v3（候选 pro27 已核采纳+B6-meta 集成）；
- 全新命名空间 output/commerce/formalrun40_v2/<run_id>；owned 端口默认 8841-8845；
  不触碰 8765/8770/共享 Doris/RAGFlow；不动 r1（output/commerce/formalrun40/r1_*）。

职责状态：本文件创建于 freeze 回合——正式 40 第二轮明令不在本回合运行（--dry-run 预检
可用；root 机械采用新 freeze 后由同一整改会话另轮执行正式 run）。
判分分离：正式 run 结束后由 evaluation/commerce/grader_v3/grader.py 独立判分（本文件不判分）。

用法：
  .venv/Scripts/python.exe -X utf8 evaluation/commerce/runner_v2/run_formal40_v2.py \
      --round 2 --port-main 8841 --port-boundary 8842 --port-fault 8843 \
      --port-f07 8844 --port-f08 8845 [--dry-run] [--phase all]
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
for p in (str(REPO / "services"), str(REPO / "scripts" / "smoke"),
           str(REPO.parent / "harness_v2") if False else str(REPO / "evaluation/commerce/harness_v2")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_fault_harness_v2 as fh2  # noqa: E402

BINDING_API = REPO / "evaluation/commerce/bindings/api_v1/binding.json"
CASES = REPO / "evaluation/commerce/cases/acceptance/cases.json"
HARNESS_RESOLUTION_V3 = REPO / "evaluation/commerce/grader_v3/harness_resolution.json"
RUN_ROOT = REPO / "output/commerce/formalrun40_v2"

MAIN_CASES = [f"ACC-V-M-{i:02d}" for i in range(1, 13)] + \
             [f"ACC-V-L-{i:02d}" for i in range(1, 13)] + \
             [f"ACC-O-{i:02d}" for i in range(1, 9)]
BOUNDARY_CASES = ["ACC-F-05", "ACC-F-06"]
FAULT_CASES = ["ACC-F-01", "ACC-F-02", "ACC-F-04", "ACC-F-03"]  # F-03 最后（flip 需 clean 起点同 v1 序）
TIMEOUTS = {"ACC-V-M": 900.0, "ACC-V-L": 900.0, "ACC-O": 300.0, "ACC-F-05": 900.0,
             "ACC-F-06": 900.0}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def port_free(port: int) -> bool:
    return fh2.port_free(port)


class ServeHandle:
    def __init__(self, name: str, proc: subprocess.Popen, port: int, data_dir: Path,
                 output_dir: Path, log_path: Path):
        self.name = name
        self.proc = proc
        self.port = port
        self.data_dir = str(data_dir)
        self.output_dir = str(output_dir)
        self.log_path = str(log_path)
        self.pid = proc.pid
        self.started_at = _now()
        self.client = fh2.Client(port)
        ok = self.client.wait_health(timeout_s=90.0)
        if not ok:
            self.stop()
            raise RuntimeError(f"serve {name} on port {port} failed health check")

    def evidence(self) -> dict:
        return {"instance": self.name, "pid": self.pid, "port": self.port,
                 "data_dir": self.data_dir, "output_dir": self.output_dir,
                 "started_at_utc": self.started_at,
                 "stop": f"Stop-Process -Id {self.pid}"}

    def stop(self) -> None:
        try:
            self.proc.terminate()
            self.proc.wait(timeout=15)
        except Exception:  # noqa: BLE001
            try:
                self.proc.kill()
            except Exception:  # noqa: BLE001
                pass


def spawn_production_serve_v2(name: str, port: int, data_dir: Path, output_dir: Path,
                               log_path: Path, serve_entry: str = "cohort_v2") -> ServeHandle:
    """生产 serve v2（正式 40 v2 主/边界实例）。cohort_v2=scripts/smoke/
    commerce_api_serve_cohort_v2.py（真实 Planner[v2 prompt]+Graph+SQL/RAG 全链 + surface v2
    投影）；approved05=已批 05 原入口（仅兼容对照）。无注入/fake。"""
    if serve_entry == "cohort_v2":
        script = REPO / "scripts/smoke/commerce_api_serve_cohort_v2.py"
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
        [sys.executable, "-X", "utf8", str(script),
         "--host", "127.0.0.1", "--port", str(port),
         "--data-dir", str(data_dir), "--output-dir", str(output_dir),
         "--max-workers", "2"],
        cwd=str(REPO), env=env, stdout=log, stderr=subprocess.STDOUT)
    return ServeHandle(name, proc, port, data_dir, output_dir, log_path)


def load_inputs() -> tuple[dict, dict, dict]:
    binding_api = json.loads(BINDING_API.read_text(encoding="utf-8"))
    cases = {c["id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))["cases"]}
    hres = json.loads(HARNESS_RESOLUTION_V3.read_text(encoding="utf-8"))
    return binding_api, cases, hres


def question_for(cid: str, binding_api: dict, hres: dict) -> tuple[str, str]:
    """(question, source)：api_v1 binding 权威；fault/lifecycle 取 grader_v3 harness_resolution 冻结 pin。"""
    cb = next((x for x in binding_api["case_bindings"] if x["id"] == cid), None)
    if cb and isinstance(cb.get("request", {}).get("body"), dict) and \
            isinstance(cb["request"]["body"].get("question"), str) and \
            not cb["request"]["body"]["question"].startswith(("正常问句", "PENDING")):
        return cb["request"]["body"]["question"], "api_v1_binding"
    pin = (hres.get("frozen_questions", {}).get("pin") or {}).get(cid) or {}
    q = pin.get("question")
    if not q:
        raise RuntimeError(f"no frozen question for {cid}")
    return q, "grader_v3_harness_resolution"


def run_normal_case(run: dict, handle: ServeHandle, cid: str, question: str, crid: str,
                    run_dir: Path) -> dict:
    cli = handle.client
    st, body = cli.post_task(question, crid)
    entry = {"id": cid, "crid": crid, "question": question,
              "question_source": run["question_sources"][cid],
              "http_status": st, "instance": handle.name,
              "request_at_utc": _now()}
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
        run["abort"] = (f"{cid}: outcome={outcome}（首轮必须 created；dedup=命名空间污染信号，"
                         "立即停止不继续）")
        return entry
    budget = next((v for k, v in TIMEOUTS.items() if cid.startswith(k)), 900.0)
    task, events = cli.wait_terminal(entry["task_id"], timeout_s=budget)
    entry["final_task_dto"] = task
    entry["finished_at_utc"] = _now()
    entry["events_summary"] = {"count": len(events),
                                "types": sorted({e.get("type") for e in events})}
    arts = cli.download_artifacts(entry["task_id"], run_dir / "artifacts" / cid)
    entry["artifacts"] = arts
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
    ap = argparse.ArgumentParser(prog="run_formal40_v2")
    ap.add_argument("--round", type=int, default=2)
    ap.add_argument("--port-main", type=int, default=8841)
    ap.add_argument("--port-boundary", type=int, default=8842)
    ap.add_argument("--port-fault", type=int, default=8843)
    ap.add_argument("--port-f07", type=int, default=8844)
    ap.add_argument("--port-f08", type=int, default=8845)
    ap.add_argument("--phase", default="all", choices=["all", "A", "B", "C"])
    ap.add_argument("--serve-entry", default="cohort_v2",
                     choices=["cohort_v2", "approved05"],
                     help="主/边界实例生产入口（v2 默认 cohort_v2=v2 planner+surface 投影；"
                           "approved05=已批原入口仅兼容对照）；故障/生命周期实例不受此参数影响")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    run_id = f"r{a.round}_{stamp}"
    run_dir = RUN_ROOT / run_id
    if run_dir.exists():
        print(json.dumps({"ok": False, "abort": f"run_dir exists: {run_dir}（不允许复用命名空间）"},
                          ensure_ascii=False))
        return 2
    for port in (a.port_main, a.port_boundary, a.port_fault, a.port_f07, a.port_f08):
        if not port_free(port):
            print(json.dumps({"ok": False, "abort": f"port {port} not free"}, ensure_ascii=False))
            return 2
    binding_api, cases, hres = load_inputs()
    question_sources = {}
    for cid in MAIN_CASES + BOUNDARY_CASES:
        question_sources[cid] = question_for(cid, binding_api, hres)[1]

    run = {"run_id": run_id, "round": a.round, "started_at_utc": _now(),
            "mode": "formal40_v2",
            "frozen_inputs": {
                "api_binding": sha256_file(BINDING_API),
                "cases": sha256_file(CASES),
                "harness_resolution_v3": sha256_file(HARNESS_RESOLUTION_V3)},
            "v2_stack_source_fingerprints": {
                "prompt_v2": sha256_file(REPO / "prompt/commerce/planner_system_v2.md"),
                "policy_v2": sha256_file(REPO / "services/commerce_planner_policy_v2.py"),
                "surface_v2": sha256_file(REPO / "services/commerce_report_surface_v2.py"),
                "launcher_v2": sha256_file(REPO / "scripts/smoke/commerce_api_serve_cohort_v2.py"),
                "grader_v3": sha256_file(REPO / "evaluation/commerce/grader_v3/grader.py"),
                "harness_v2": sha256_file(REPO / "evaluation/commerce/harness_v2/commerce_fault_harness_v2.py")},
            "question_sources": question_sources,
            "cases": {}, "harness": {}, "instances": {}, "abort": None,
            "shared_evidence_before": fh2.shared_evidence()}
    (run_dir / "artifacts").mkdir(parents=True, exist_ok=True)

    if a.dry_run:
        run["dry_run"] = True
        run["plan"] = {"main": MAIN_CASES, "boundary": BOUNDARY_CASES,
                        "fault_order": FAULT_CASES,
                        "lifecycle": ["ACC-F-07", "ACC-F-08"],
                        "ports": {"main": a.port_main, "boundary": a.port_boundary,
                                   "fault": a.port_fault, "f07": a.port_f07, "f08": a.port_f08},
                        "serve_entry": a.serve_entry,
                        "note": "dry-run 预检（本回合禁止正式执行；正式 run 由 root 采用新 freeze "
                                 "后另轮执行）"}
        (run_dir / "run_manifest.json").write_text(
            json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({"ok": True, "dry_run": True, "run_dir": str(run_dir)},
                          ensure_ascii=False))
        return 0

    handles: list[ServeHandle] = []
    try:
        # ---- Phase A：主实例（cohort_v2） ----
        hmain = spawn_production_serve_v2("normal_main", a.port_main,
                                           run_dir / "data_main", run_dir / "output_main",
                                           run_dir / "serve_main.log", serve_entry=a.serve_entry)
        handles.append(hmain)
        run["instances"]["normal_main"] = hmain.evidence()
        run["phase_a_at_utc"] = _now()

        # ---- Phase B：32 例主实例 + 2 边界例独立实例（原 frozen 问句不变） ----
        if a.phase in ("all", "B"):
            for cid in MAIN_CASES:
                q, _src = question_for(cid, binding_api, hres)
                ent = run_normal_case(run, hmain, cid, q, f"{cid}-r{a.round}", run_dir)
                run["cases"][cid] = ent
                (run_dir / "run_manifest.json").write_text(
                    json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
                if run["abort"]:
                    break
            if not run["abort"]:
                hbound = spawn_production_serve_v2("boundary", a.port_boundary,
                                                    run_dir / "data_boundary",
                                                    run_dir / "output_boundary",
                                                    run_dir / "serve_boundary.log",
                                                    serve_entry=a.serve_entry)
                handles.append(hbound)
                run["instances"]["boundary"] = hbound.evidence()
                for cid in BOUNDARY_CASES:
                    q, _src = question_for(cid, binding_api, hres)
                    ent = run_normal_case(run, hbound, cid, q, f"{cid}-r{a.round}", run_dir)
                    run["cases"][cid] = ent
                    (run_dir / "run_manifest.json").write_text(
                        json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
                    if run["abort"]:
                        break

        # ---- Phase C：harness_v2（每 fault 独立实例；F-07/F-08 独立 lifecycle） ----
        if a.phase in ("all", "C") and not run["abort"]:
            copies = fh2.prepare_copies(run_dir / "harness_work")
            run["instances"]["harness_copies"] = copies
            for cid in FAULT_CASES:
                crid = f"{cid}-r{a.round}"
                try:
                    rec = fh2.run_fault_case_v2(cid, port=a.port_fault,
                                                 workdir=run_dir / "harness_work",
                                                 crid=crid, flip=(cid == "ACC-F-03"),
                                                 copies=copies)
                except Exception as e:  # noqa: BLE001 — harness 异常=该例如实失败记录
                    rec = {"id": cid, "harness_error": type(e).__name__,
                            "detail": str(e)[:200], "checks": {}}
                rec.setdefault("checks", {})
                fh2.flavor_clean(copies)  # 例间恢复副本 pristine
                run["harness"][cid] = rec
                run["instances"][f"{cid}_instance"] = rec.get("instance")
                (run_dir / "run_manifest.json").write_text(
                    json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
            try:
                rec7 = fh2.run_f07_case_v2(port=a.port_f07,
                                            workdir=run_dir / "harness_work",
                                            crid=f"ACC-F-07-r{a.round}")
                run["harness"]["ACC-F-07"] = rec7
            except Exception as e:  # noqa: BLE001
                run["harness"]["ACC-F-07"] = {"id": "ACC-F-07",
                                               "harness_error": type(e).__name__,
                                               "detail": str(e)[:200], "checks": {}}
            (run_dir / "run_manifest.json").write_text(
                json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
            try:
                rec8 = fh2.run_f08_case_v2(port=a.port_f08,
                                            workdir=run_dir / "harness_work",
                                            crid_a=f"ACC-F-08-r{a.round}",
                                            crid_b=f"ACC-F-08B-r{a.round}")
                run["harness"]["ACC-F-08"] = rec8
            except Exception as e:  # noqa: BLE001
                run["harness"]["ACC-F-08"] = {"id": "ACC-F-08",
                                               "harness_error": type(e).__name__,
                                               "detail": str(e)[:200], "checks": {}}
            (run_dir / "run_manifest.json").write_text(
                json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        run["shared_evidence_after"] = fh2.shared_evidence()
        before = run.get("shared_evidence_before") or {}
        run["shared_unchanged"] = (before == run["shared_evidence_after"]) and bool(before)
        for cid, rec in run["harness"].items():
            if isinstance(rec, dict) and isinstance(rec.get("observation"), dict):
                inj = rec["observation"].get("injection_isolation")
                if isinstance(inj, dict) and inj.get("shared_unchanged", "x") is None:
                    inj["shared_unchanged"] = run["shared_unchanged"]
        for h in handles:
            h.stop()
        run["ended_at_utc"] = _now()
        (run_dir / "run_manifest.json").write_text(
            json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")

    aborted = bool(run["abort"])
    print(json.dumps({"ok": not aborted, "run_dir": str(run_dir),
                       "cases_recorded": len(run["cases"]),
                       "harness_recorded": len(run["harness"]),
                       "abort": run["abort"],
                       "shared_unchanged": run["shared_unchanged"]}, ensure_ascii=False))
    return 1 if aborted else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
