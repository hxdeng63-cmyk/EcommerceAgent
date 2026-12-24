"""U3-04 真实全量回归 runner（版本 u3_04_v1）。

- 只读复用旧 run_u1_07_acceptance.RunContext / run_standard_case / SPECIAL / run_harness_case
  / u1_07_lib.UnifiedServer，但**数据面全新**：output/u3_04/<run>/conversations、runtime。
- 源冻结：启动前绑定生产 + 新 overlay/runner/scorer/harness/test 的 SHA 到 source_bind.json，
  运行结束后复核未变。
- IO 观测：统一服务子进程与 harness 子进程经 PYTHONPATH+sitecustomize 外置安装观测
  （u3_04/io_bootstrap），日志写 output/u3_04/<run>/io/server.jsonl|<case>.jsonl；
  runner 记录每个 HTTP turn 的时间窗用于归类。
- 不重跑已 completed 案例；采集失败如实落盘，不覆盖。

用法：
  python evaluation/unified/run_u3_04_v1.py <version_dir> --model glm-5.4 [--cases A,B] [--resume]
  其中 version_dir 如 output/u3_04/formal_v1（相对仓库根）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "evaluation/unified")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import run_u1_07_acceptance as R  # noqa: E402 — 只读复用
import u1_07_lib as L  # noqa: E402
import u3_04_io_harness as IO  # noqa: E402

NEW_SOURCES = [
    "evaluation/unified/cases/u3_04_v1.json",
    "evaluation/unified/score_u3_04_v1.py",
    "evaluation/unified/run_u3_04_v1.py",
    "evaluation/unified/u3_04_io_harness.py",
    "evaluation/unified/u3_04_build_overlay.py",
    "evaluation/unified/u3_04/io_bootstrap/u3_04_io_observer.py",
    "evaluation/unified/u3_04/io_bootstrap/sitecustomize.py",
    "tests/test_u3_04_scoring.py",
    "tests/test_u3_04_io_evidence.py",
    "services/unified_fact_guard.py",
    "services/unified_report_projection.py",
    "services/unified_runtime.py",
    "services/unified_response.py",
    "agent/unified/tool_policy.py",
    "agent/unified/specialists.py",
    "services/unified_commerce_adapter.py",
    "services/unified_tasks.py",
    "services/doris_client.py",
    "services/monthly_analysis.py",
    "static/unified/app.js",
    "api/unified_app.py",
    "evaluation/unified/run_u1_07_acceptance.py",
    "evaluation/unified/score_u1_07.py",
    "evaluation/unified/u1_07_lib.py",
    "evaluation/unified/u1_07_harness.py",
    "evaluation/unified/cases/cases.json",
    "evaluation/unified/cases/freeze_manifest.json",
]
PROD_PREFIXES = (
    "services/",
    "agent/",
    "api/",
    "static/",
    "evaluation/unified/run_u1_07",
    "evaluation/unified/score_u1_07",
    "evaluation/unified/u1_07",
    "evaluation/unified/cases/",
)


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def bind_sources() -> list:
    return [{"path": p, "sha256": sha(REPO / p)} for p in NEW_SOURCES if (REPO / p).is_file()]


class ObservedServer(L.UnifiedServer):
    """给统一服务子进程注入 IO 观测 bootstrap（PYTHONPATH + U3_04_IO_LOG）。"""

    def __init__(self, *a, io_log: Path, **k):
        super().__init__(*a, **k)
        self.io_log = io_log

    def start(self, timeout_s: float = 150.0) -> dict:
        if not L.port_free(L.HOST, L.PORT):
            raise RuntimeError(f"PORT_CONFLICT: {L.HOST}:{L.PORT} occupied")
        self.conversations_root.mkdir(parents=True, exist_ok=True)
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(L.VENV_PY),
            "-X",
            "utf8",
            str(L.SERVER_ENTRY),
            "--conversations-root",
            str(self.conversations_root),
            "--runtime-dir",
            str(self.runtime_dir),
            "--host",
            L.HOST,
            "--port",
            str(L.PORT),
        ]
        if self.model:
            cmd += ["--model", self.model]
        env = IO.child_env(self.io_log, {"PYTHONIOENCODING": "utf-8"})
        logf = open(self.log_path, "ab", buffering=0)
        self.proc = subprocess.Popen(
            cmd, cwd=str(REPO), stdout=logf, stderr=logf, env=env, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP
        )
        self.launcher_pid = self.proc.pid
        self.started_at = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        t0 = time.time()
        last = None
        while time.time() - t0 < timeout_s:
            if self.proc.poll() is not None:
                raise RuntimeError(f"server exited rc={self.proc.returncode}; log tail: {self.log_tail(2000)}")
            try:
                h = L.http_json("GET", "/healthz", timeout=8)
                hp = (h.get("json") or {}).get("pid")
                owner = L.port_pid(L.PORT)
                if hp and owner == hp:
                    self.pid = int(hp)
                    return {
                        "pid": self.pid,
                        "launcher_pid": self.launcher_pid,
                        "health": h["json"],
                        "wait_s": round(time.time() - t0, 1),
                    }
                last = {"healthz_pid": hp, "port_owner": owner}
            except Exception as e:  # noqa: BLE001
                last = f"{type(e).__name__}: {e}"
            time.sleep(1.0)
        raise RuntimeError(f"healthz not ready in {timeout_s}s; last={last}")


class U3RunContext(R.RunContext):
    def __init__(self, *, phase, run_dir, conv_root, rt_dir, model, cases, io_dir):
        super().__init__(phase=phase, run_dir=run_dir, conv_root=conv_root, rt_dir=rt_dir, model=model, cases=cases)
        self.io_dir = Path(io_dir)

    def start_server(self) -> dict:
        self.io_dir.mkdir(parents=True, exist_ok=True)
        self.server = ObservedServer(
            self.conv_root, self.rt_dir, self.model, self.env["server_log"], io_log=self.io_dir / "server.jsonl"
        )
        info = self.server.start()
        self.note(
            f"server started pid={info['pid']} wait={info['wait_s']}s "
            f"health={json.dumps(info['health'], ensure_ascii=False)[:200]}"
        )
        return info

    def ask(self, thread_id, query, *, mode="conversation", capability="auto", timeout_s=None):
        rec = super().ask(thread_id, query, mode=mode, capability=capability, timeout_s=timeout_s)
        # 把 HTTP 往返时间窗写进记录，供 IO 归类
        t1 = time.time()
        t0 = t1 - rec["latency_ms"] / 1000.0
        rec["win"] = {"t0": t0, "t1": t1, "pid": self.server.pid if self.server else None}
        return rec


def run_harness_observed(ctx: U3RunContext, case: dict, model):
    cid = case["case_id"]
    hconv = ctx.run_dir / "_harness" / "conversations"
    hrt = ctx.run_dir / "_harness" / "runtime"
    hconv.mkdir(parents=True, exist_ok=True)
    hrt.mkdir(parents=True, exist_ok=True)
    io_log = ctx.io_dir / f"{cid}.jsonl"
    params = json.dumps({"model": model})
    cmd = [
        sys.executable,
        "-X",
        "utf8",
        str(REPO / "evaluation/unified/u1_07_harness.py"),
        cid.split("-", 1)[1],
        str(hconv),
        str(hrt),
        params,
    ]
    env = IO.child_env(io_log)
    t0 = time.time()
    p = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", timeout=1800, env=env)
    t1 = time.time()
    out = p.stdout
    marker = "@@RESULT@@"
    idx = out.find(marker)
    if idx >= 0:
        try:
            rec = json.loads(out[idx + len(marker) :])
        except ValueError:
            rec = {"ok": False, "error": "harness result parse failed", "stdout_tail": out[-800:]}
    else:
        rec = {
            "ok": False,
            "error": f"harness rc={p.returncode} no result marker",
            "stdout_tail": out[-800:],
            "stderr_tail": (p.stderr or "")[-800:],
        }
    hp = _harness_pid(io_log)
    rec.update(
        {
            "case_id": cid,
            "group": case["group"],
            "class": case["class"],
            "channel": "in_process_fixture_harness",
            "boundary": case["boundary"],
            "harness_venv_python": str(Path(sys.executable)),
            "wall_s": round(t1 - t0, 1),
            "case_win": {"t0": t0, "t1": t1, "pid": hp},
        }
    )
    return rec


def _harness_pid(io_log: Path):
    """从 harness 子进程 IO 日志的 inst 记录取其真实 pid（子进程已退出，无法从 Popen 取）。"""
    try:
        import u3_04_io_harness as _H

        for e in _H.read_events(io_log):
            if e.get("kind") == "inst":
                return e.get("pid")
    except Exception:  # noqa: BLE001
        pass
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("version_dir")
    ap.add_argument("--model", default=None)
    ap.add_argument("--cases", default=None)
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    run_dir = (REPO / a.version_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    conv_root = run_dir / "conversations"
    rt_dir = run_dir / "runtime"
    io_dir = run_dir / "io"
    ctx = U3RunContext(
        phase="u3_04_formal",
        run_dir=run_dir,
        conv_root=conv_root,
        rt_dir=rt_dir,
        model=a.model,
        cases={},
        io_dir=io_dir,
    )
    ctx.note(f"U3-04 run start run_dir={run_dir} model={a.model or 'None(默认)'}")
    fv = L.verify_freeze()
    ctx.cases = fv["cases"]
    ctx.store.save("freeze_verification.json", fv)
    before = bind_sources()
    ctx.store.save("source_bind.json", {"taken_utc": L.now_utc(), "files": before})
    wanted = [R.cid_arg(x.strip()) for x in a.cases.split(",")] if a.cases else None
    done = ctx.store.done_cases() if a.resume or wanted else set()
    legacy_before = L.legacy_8772_health()
    ctx.store.save("legacy_8772_before.json", legacy_before)
    ci04_before = R.run_case_ci04(ctx, ctx.cases["U1B-CI-04"], stage="before")
    ctx.store.save("ci04_before.json", ci04_before)
    pool = R.ORDER_NORMAL + R.ORDER_LIFECYCLE + R.ORDER_HTTP_GOVERNANCE + R.ORDER_CI + list(R.HARNESS_CASES)
    selected = [c for c in pool if (wanted is None or c in wanted)]
    start_info = ctx.start_server()
    ctx.store.save(
        "server_start.json",
        {**start_info, "conversations_root": str(conv_root), "runtime_dir": str(rt_dir), "model": a.model},
    )
    stats = {"ran": 0, "skipped_done": 0, "errors": 0}
    pc = IO.positive_control(run_dir / "_io_positive_control", io_dir / "positive_control.jsonl")
    ctx.store.save("io_positive_control.json", pc)
    ctx.note(f"IO positive control all_ok={pc['all_checks_ok']}")
    for cid in selected:
        if cid in done:
            stats["skipped_done"] += 1
            ctx.note(f"{cid} already completed（续跑跳过）")
            continue
        case = ctx.cases[cid]
        t0 = time.time()
        try:
            if cid in R.HARNESS_CASES:
                rec = run_harness_observed(ctx, case, a.model)
            elif cid in R.SPECIAL:
                rec = R.SPECIAL[cid](ctx, case)
            elif cid == "U1B-CI-04":
                rec = R.run_case_ci04(ctx, case, stage="final", before=ci04_before)
            else:
                rec = R.run_standard_case(ctx, case)
            rec["case_wall_s"] = round(time.time() - t0, 1)
        except Exception as e:  # noqa: BLE001
            rec = {
                "case_id": cid,
                "group": case["group"],
                "class": case["class"],
                "channel": "runner_error",
                "ok": False,
                "completed": False,
                "error": f"{type(e).__name__}: {str(e)[:400]}",
                "case_wall_s": round(time.time() - t0, 1),
            }
            stats["errors"] += 1
        ctx.store.save_case(rec)
        stats["ran"] += 1
        ctx.note(f"{cid} saved wall={rec.get('case_wall_s')}s")
    stop_rec = ctx.server.stop() if ctx.server else {"skipped": True}
    legacy_after = L.legacy_8772_health()
    ctx.store.save("legacy_8772_after.json", legacy_after)
    ctx.store.save(
        "server_stop.json",
        {
            "stop": stop_rec,
            "port_8774_free": L.port_free("127.0.0.1", 8774),
            "legacy_8772_after": legacy_after,
            "legacy_8772_pid_unchanged": legacy_before["pid"] == legacy_after["pid"],
        },
    )
    after = bind_sources()
    drift = [b["path"] for b, a_ in zip(before, after, strict=False) if b["sha256"] != a_["sha256"]]
    ctx.store.save("source_bind_after.json", {"taken_utc": L.now_utc(), "files": after, "drift": drift})
    manifest = {
        "record_type": "U3-04 formal run manifest",
        "run_dir": str(run_dir),
        "started_at_utc": ctx.log[0]["ts"] if ctx.log else None,
        "finished_at_utc": L.now_utc(),
        "model": a.model,
        "conversations_root": str(conv_root),
        "runtime_dir": str(rt_dir),
        "io_dir": str(io_dir),
        "freeze": {"manifest_sha256": fv["manifest_sha256"], "adoption_sha256": fv["adoption_sha256"]},
        "selected": selected,
        "stats": stats,
        "restart_events": ctx.env["restart_events"],
        "legacy_8772_pid_before": legacy_before["pid"],
        "legacy_8772_pid_after": legacy_after["pid"],
        "source_drift_during_run": drift,
        "log": ctx.log,
    }
    ctx.store.save("run_manifest.json", manifest)
    ctx.note(f"run complete: ran={stats['ran']} skipped={stats['skipped_done']} errors={stats['errors']} drift={drift}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
