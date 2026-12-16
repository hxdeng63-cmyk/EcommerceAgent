# -*- coding: utf-8 -*-
"""harness_v2 驱动侧库（所有权：evaluation/commerce/harness_v2/commerce_fault_harness_v2.py）。

来源链：候选作者（root 派 pro28，独立 flash）交付于 Temp/m5_harness_v2_candidate/
candidate_files/harness_v2/（候选原字节保留；SHA 见其 candidate_complete.json），
生产集成作者核对 SHA+证据后拷入本命名空间。

保留并兼容 v1 公开接口/证据 dict key（commerce_fault_harness.py，只读旧源）：
sha256_file / prepare_copies / restore_copies / flavor_* / shared_evidence /
offline_guard_checks / Client（health/wait_health/post_task/get_task/get_events/
list_artifacts/get_artifact/wait_terminal/download_artifacts）/ spawn_serve / stop_serve /
run_fault_case / run_state_drift_case / HARNESS_QUESTIONS。

v2 修复面（对应 07 首轮 r1_20261205T174402Z 故障 1/8 的三处编排缺陷）：
- F01-F04 dedup 缺陷 → run_fault_case_v2：每 fault 独立 serve 实例（独立 TaskStore/checkpoint/
  output data-dir）+ 原冻结问句原样 POST + 断言 outcome=created（不换措辞/nonce，不复用旧任务）；
- F07 kill 时序缺陷 → wait_ready_signal_v2：确定性同步 barrier 信号（state=running + plan_ok 事件
  + barrier ready 文件 + checkpoint 独立重开读非空 state 四条件同窗口满足才 kill；
  非“文件存在/固定 sleep”）；
- F08 预填引用缺陷 → run_f08_case_v2：A/B 同实例双任务，interrupted_explicit 用 B 自己的
  DTO/event/PID/barrier 原始证据独立实证，不引用 F-07；
- Windows 启动隐藏（CREATE_NO_WINDOW）；.venv redirector 父 PID ≠ listener 子 PID——
  kill 前经 Win32_Process 命令行归属核验真实 listener 子 PID，只停自有进程树。
- 共享 D06/D07 真实文件全程只读，前后 SHA 分列（shared_evidence）。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find_repo_root(start: Path) -> Path:
    p = start
    for _ in range(8):
        if (p / "api" / "commerce_app.py").exists() and (p / "config" / "contracts").exists():
            return p
        if p.parent == p:
            break
        p = p.parent
    raise RuntimeError(f"repo root not found from {start}")


REPO = find_repo_root(HERE)
for p in (str(REPO / "services"), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

D06_REAL = REPO / "docs/implementation/D06"
D07_REAL = REPO / "knowledge/generated/d07"
D06_FILES = ("release_gate.json", "active_data_version.json", "release_journal.json")
D07_FILES = ("d07_schema_registry.json", "d07_metrics_registry.json")
FLAVOR_DRIFT_VERSION = "f" * 64
SERVE_ENTRY = HERE / "harness_serve_entry_v2.py"
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# 冻结问句（来源 grader_v2/harness_resolution.json frozen_questions.pin，逐字；与 v1
# HARNESS_QUESTIONS 完全一致——保持旧接口 key 兼容）
HARNESS_QUESTIONS = {
    "ACC-F-01": "2018年6月经营概况：金额、订单数、客单价",
    "ACC-F-02": "2018年6月经营概况：金额、订单数、客单价",
    "ACC-F-03": "比较2018年6月与7月商品金额、环比和品类贡献",
    "ACC-F-04": "2018年6月经营概况：金额、订单数、客单价",
    "ACC-F-05": "2016年11月的订单差评率是多少？",
    "ACC-F-06": "2016年9月的订单差评率是多少？",
    "ACC-F-07": "2018年6月经营概况：金额、订单数、客单价",
    "ACC-F-08": "2017年11月配送超时情况",
}

# 冻结验收错误码族（grader_v2/harness_resolution.json flavors_and_guards，原样保持）
ACCEPTED_CODES = {
    "ACC-F-01": ["RELEASE_STATE_BLOCKED", "GATE_NOT_OPEN"],
    "ACC-F-02": ["SCHEMA_VERSION_MISMATCH"],
    "ACC-F-03": ["VersionDrift", "REPORT_SNAPSHOT_DRIFT", "SNAPSHOT_DRIFT"],
    "ACC-F-04": ["REGISTRY_CORRUPT"],
}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


# ---------- 副本准备与 flavor（与 v1 同语义；真实源全程只读） ----------

def prepare_copies(workdir: Path) -> dict:
    cp = Path(workdir) / "copies"
    d06, d07 = cp / "d06_state", cp / "d07_registry"
    d06.mkdir(parents=True, exist_ok=True)
    d07.mkdir(parents=True, exist_ok=True)
    index = {}
    for f in D06_FILES:
        shutil.copyfile(D06_REAL / f, d06 / f)
        index[str(d06 / f)] = str(D06_REAL / f)
    for f in D07_FILES:
        shutil.copyfile(D07_REAL / f, d07 / f)
        index[str(d07 / f)] = str(D07_REAL / f)
    (cp / "pristine_index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"copy_d06": str(d06), "copy_d07": str(d07), "root": str(cp)}


def restore_copies(copies: dict) -> None:
    idx = json.loads((Path(copies["root"]) / "pristine_index.json").read_text(encoding="utf-8"))
    for dst, src in idx.items():
        shutil.copyfile(src, dst)


def _atomic_json(p: Path, obj) -> None:
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def flavor_gate_closed(copies: dict) -> str:
    p = Path(copies["copy_d06"]) / "release_gate.json"
    obj = json.loads(p.read_text(encoding="utf-8"))
    obj["gate_state"] = "closed"
    _atomic_json(p, obj)
    return "copy release_gate.json gate_state=closed"


def flavor_pointer_mismatch(copies: dict) -> str:
    p = Path(copies["copy_d07"]) / "d07_schema_registry.json"
    obj = json.loads(p.read_text(encoding="utf-8"))
    obj["data_version"] = "0" * 64
    _atomic_json(p, obj)
    return "copy d07_schema_registry.data_version != copy pointer"


def flavor_registry_corrupt(copies: dict) -> str:
    p = Path(copies["copy_d07"]) / "d07_schema_registry.json"
    raw = p.read_bytes()
    p.write_bytes(raw[: max(1, int(len(raw) * 0.6))])
    return f"copy schema registry truncated to {int(len(raw)*0.6)} bytes"


def flavor_clean(copies: dict) -> str:
    restore_copies(copies)
    return "copies restored to pristine (byte-identical to real)"


FLAVORS = {
    "ACC-F-01": flavor_gate_closed,
    "ACC-F-02": flavor_pointer_mismatch,
    "ACC-F-04": flavor_registry_corrupt,
    "ACC-F-03": flavor_clean,  # F-03 起点必须 clean；漂移由 armed flip 在 SQL 窗口写入副本
}

FLAVOR_GUARD_RECHECK = {
    "ACC-F-01": "gate_closed",
    "ACC-F-02": "pointer_mismatch",
    "ACC-F-04": "registry_corrupt",
    "ACC-F-03": "clean",
}


def shared_evidence() -> dict:
    out = {}
    for f in D06_FILES:
        out[f"docs/implementation/D06/{f}"] = sha256_file(D06_REAL / f)
    for f in D07_FILES:
        out[f"knowledge/generated/d07/{f}"] = sha256_file(D07_REAL / f)
    return out


def copy_evidence(copies: dict) -> dict:
    out = {}
    for f in D06_FILES:
        out[f"copy_d06/{f}"] = sha256_file(Path(copies["copy_d06"]) / f)
    for f in D07_FILES:
        out[f"copy_d07/{f}"] = sha256_file(Path(copies["copy_d07"]) / f)
    return out


# ---------- 离线真实护栏（零 DB；v1 同接口） ----------

def offline_guard_checks(flavor: str, copies: dict) -> dict:
    sys.path.insert(0, str(REPO / "services"))
    import doris_client
    try:
        if flavor == "gate_closed":
            doris_client.assert_queryable(state_dir=Path(copies["copy_d06"]))
            return {"ok": False, "code": None, "detail": "guard did not refuse"}
        if flavor == "pointer_mismatch":
            doris_client.load_registries(registry_dir=Path(copies["copy_d07"]),
                                          state_dir=Path(copies["copy_d06"]))
            return {"ok": False, "code": None, "detail": "guard did not refuse"}
        if flavor == "registry_corrupt":
            doris_client.load_registries(registry_dir=Path(copies["copy_d07"]),
                                          state_dir=Path(copies["copy_d06"]))
            return {"ok": False, "code": None, "detail": "guard did not refuse"}
        if flavor == "clean":
            snap = doris_client.assert_queryable(state_dir=Path(copies["copy_d06"]))
            reg = doris_client.load_registries(registry_dir=Path(copies["copy_d07"]),
                                                state_dir=Path(copies["copy_d06"]))
            return {"ok": True, "code": "QUERYABLE", "detail": snap.active_data_version}
        return {"ok": False, "code": None, "detail": f"unknown flavor {flavor}"}
    except doris_client.ClientRefused as e:
        return {"ok": True, "code": e.code, "detail": str(e.detail)[:160]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "code": type(e).__name__, "detail": "unexpected guard error"}


def require_same_drift_probe() -> dict:
    """真实 logistics_review_analysis._require_same_snapshots 对副本漂移对（guard 级辅面证据）。"""
    sys.path.insert(0, str(REPO / "services"))
    from logistics_review_analysis import _require_same_snapshots
    base = {"corpus": {"release_seq": 1, "corpus_version": "cv", "manifest_sha256": "c" * 64},
             "index": {"release_seq": 1, "index_version": "iv", "corpus_version": "cv",
                        "binding_sha256": "b", "manifest_sha256": "i" * 64}}
    start = {"d6": {"active_data_version": "vA", "physical_db": "db", "gate_state": "open",
                     "journal_state": "released", "pointer_sha256": "p1", "gate_sha256": "g1"},
              **base}
    end = {"d6": {"active_data_version": "vB", "physical_db": "db", "gate_state": "open",
                   "journal_state": "released", "pointer_sha256": "p2", "gate_sha256": "g1"},
            **base}
    try:
        _require_same_snapshots(start, end)
        return {"fired": False, "code": None, "note": "real comparator did not refuse"}
    except Exception as e:  # noqa: BLE001
        code = getattr(e, "code", type(e).__name__)
        return {"fired": True, "code": str(code),
                 "note": "real _require_same_snapshots raised on copy-drift pair "
                          "(guard-level secondary evidence)"}


# ---------- HTTP 客户端（v1 同接口） ----------

class Client:
    def __init__(self, port: int, host: str = "127.0.0.1", timeout_s: float = 30.0):
        self.base = f"http://{host}:{port}"
        self.timeout_s = timeout_s

    def _req(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                      headers={"Content-Type": "application/json"} if data else {})
        with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def health(self) -> bool:
        try:
            st, body = self._req("GET", "/api/commerce/health")
            return st == 200 and body.get("status") == "ok"
        except Exception:  # noqa: BLE001
            return False

    def wait_health(self, timeout_s: float = 60.0) -> bool:
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout_s:
            if self.health():
                return True
            time.sleep(0.5)
        return False

    def post_task(self, question: str, crid: str):
        return self._req("POST", "/api/commerce/tasks",
                          {"question": question, "client_request_id": crid})

    def get_task(self, task_id: str):
        return self._req("GET", f"/api/commerce/tasks/{task_id}")

    def get_events(self, task_id: str, after_seq: int = 0, limit: int = 1000):
        return self._req("GET", f"/api/commerce/tasks/{task_id}/events?after_seq={after_seq}&limit={limit}")

    def list_artifacts(self, task_id: str):
        return self._req("GET", f"/api/commerce/tasks/{task_id}/artifacts")

    def get_artifact(self, task_id: str, artifact_id: str) -> bytes:
        req = urllib.request.Request(
            self.base + f"/api/commerce/tasks/{task_id}/artifacts/{artifact_id}")
        with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
            return r.read()

    def wait_terminal(self, task_id: str, timeout_s: float = 900.0):
        t0 = time.monotonic()
        events: list[dict] = []
        cursor = 0
        while time.monotonic() - t0 < timeout_s:
            _, tbody = self.get_task(task_id)
            task = tbody.get("task") or {}
            _, ebody = self.get_events(task_id, after_seq=cursor)
            for ev in ebody.get("events") or []:
                events.append(ev)
                cursor = max(cursor, int(ev.get("seq") or 0))
            if task.get("state") in ("succeeded", "failed", "cancelled", "interrupted",
                                      "awaiting_clarification"):
                return task, events
            time.sleep(1.0)
        raise TimeoutError(f"task {task_id} not terminal within {timeout_s}s")

    def download_artifacts(self, task_id: str, out_dir: Path) -> dict:
        _, abody = self.list_artifacts(task_id)
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        manifest = {}
        for a in abody.get("artifacts") or []:
            aid = a["artifact_id"]
            data = self.get_artifact(task_id, aid)
            p = out_dir / aid
            p.write_bytes(data)
            manifest[aid] = {"sha256": sha256_bytes(data),
                              "bytes": len(data), "path": str(p)}
        return manifest


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex(("127.0.0.1", port)) != 0


# ---------- 进程身份/生命周期（v2：父≠子核验，只停自有） ----------

def _win_children(parent_pid: int) -> list[dict]:
    """Win32_Process 直查 ParentProcessId=parent_pid 的子进程（PID+命令行）。"""
    if os.name != "nt":
        return []
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"Get-CimInstance Win32_Process -Filter 'ParentProcessId={int(parent_pid)}' "
         "| Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"],
        capture_output=True, text=True, timeout=30,
        creationflags=CREATE_NO_WINDOW)
    txt = (out.stdout or "").strip()
    if not txt:
        return []
    try:
        obj = json.loads(txt)
    except json.JSONDecodeError:
        return []
    return [obj] if isinstance(obj, dict) else list(obj)


def identify_listener_child(parent_pid: int, port: int) -> dict:
    """核验真实 listener 子 PID：命令行含 serve entry 文件名与 --port。返回
    {found, child_pid, child_cmdline, parent_pid, parent_is_listener, evidence}。"""
    marker = SERVE_ENTRY.name
    kids = _win_children(parent_pid)
    hit = None
    for k in kids:
        cl = str(k.get("CommandLine") or "")
        if marker in cl and f"--port {port}" in cl:
            hit = {"child_pid": int(k["ProcessId"]), "child_cmdline": cl}
            break
    parent = _win_process_cmdline(parent_pid)
    parent_is_listener = bool(parent and marker in parent)
    return {"found": hit is not None or parent_is_listener,
             "child_pid": hit["child_pid"] if hit else (parent_pid if parent_is_listener else None),
             "child_cmdline": (hit or {}).get("child_cmdline") or parent,
             "parent_pid": parent_pid,
             "parent_is_listener": parent_is_listener,
             "redirector_layout": hit is not None and not parent_is_listener,
             "parent_cmdline": parent,
             "evidence_at_utc": _now()}


def _win_process_cmdline(pid: int) -> str | None:
    if os.name != "nt":
        return None
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"],
        capture_output=True, text=True, timeout=30, creationflags=CREATE_NO_WINDOW)
    return (out.stdout or "").strip() or None


def _pid_alive(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"[[bool]](Get-Process -Id {int(pid)} -ErrorAction SilentlyContinue)"],
        capture_output=True, text=True, timeout=30, creationflags=CREATE_NO_WINDOW)
    return "True" in (out.stdout or "")


def spawn_serve_v2(*, port: int, data_dir: Path, output_dir: Path, workdir: Path,
                    copies: dict | None = None, flip: bool = False,
                    hold_keys: list[str] | None = None, release_keys: list[str] | None = None,
                    barrier_dir: Path | None = None,
                    log_path: Path | None = None, max_workers: int = 1) -> dict:
    """v2 spawn：隐藏窗口 + lifecycle spec（模型0 注入面）+ 身份核验句柄。
    返回 {proc, info, client, log_handle, spec_path}；health 失败即停并 raise。"""
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env.pop("HARNESS_COPY_D06", None)
    env.pop("HARNESS_COPY_D07", None)
    env.pop("HARNESS_FLIP", None)
    env.pop("HARNESS_LIFECYCLE_SPEC", None)
    if copies:
        env["HARNESS_COPY_D06"] = copies["copy_d06"]
        env["HARNESS_COPY_D07"] = copies["copy_d07"]
    env["HARNESS_FLIP"] = "1" if flip else "0"
    spec_path = None
    if barrier_dir is not None:
        barrier_dir = Path(barrier_dir)
        barrier_dir.mkdir(parents=True, exist_ok=True)
        spec = {"barrier_dir": str(barrier_dir),
                 "hold_keys": list(hold_keys or []),
                 "release_keys": list(release_keys or []),
                 "flip": bool(flip)}
        spec_path = Path(workdir) / f"lifecycle_spec_{port}.json"
        spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
        env["HARNESS_LIFECYCLE_SPEC"] = str(spec_path)
    data_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "ab") if log_path else subprocess.DEVNULL
    flags = CREATE_NO_WINDOW
    proc = subprocess.Popen(
        [sys.executable, "-X", "utf8", str(SERVE_ENTRY),
         "--host", "127.0.0.1", "--port", str(port),
         "--data-dir", str(data_dir), "--output-dir", str(output_dir),
         "--max-workers", str(max_workers)],
        cwd=str(REPO), env=env, stdout=log, stderr=subprocess.STDOUT,
        creationflags=flags)
    cli = Client(port)
    ok = cli.wait_health(timeout_s=90.0)
    ident = identify_listener_child(proc.pid, port) if ok else {"found": False}
    info = {"parent_pid": proc.pid, "listener_identity": ident,
             "port": port, "started_at_utc": _now(), "health_ok": ok,
             "data_dir": str(data_dir), "output_dir": str(output_dir),
             "planner_mode": "deterministic_test_injection_model0"
                              if barrier_dir is not None else "production",
             "stop": f"kill listener child pid={ident.get('child_pid')} then parent pid={proc.pid}"}
    if not ok:
        stop_serve_v2({"proc": proc, "info": info, "log_handle": log})
        raise RuntimeError(f"harness_v2 serve on port {port} failed health check")
    return {"proc": proc, "info": info, "client": cli, "log_handle": log,
             "spec_path": str(spec_path) if spec_path else None}


def stop_serve_v2(handle: dict, *, killed_child_first: bool = False) -> dict:
    """v2 停止：只停自有进程树（listener 子 + redirector 父）；返回真实退出证据。"""
    proc = handle["proc"]
    info = handle.get("info") or {}
    ident = info.get("listener_identity") or {}
    ev = {"killed_child_first": killed_child_first,
           "listener_child_pid": ident.get("child_pid"),
           "parent_pid": proc.pid, "at_utc": _now()}
    child_pid = ident.get("child_pid")
    if killed_child_first and child_pid and child_pid != proc.pid:
        subprocess.run(["taskkill", "/PID", str(child_pid), "/F"],
                        capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
        ev["child_kill_command_exit"] = "issued"
    try:
        proc.terminate()
        proc.wait(timeout=15)
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass
    if child_pid and child_pid != proc.pid and _pid_alive(child_pid):
        subprocess.run(["taskkill", "/PID", str(child_pid), "/F"],
                        capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
    time.sleep(0.5)
    ev["child_gone"] = (not child_pid) or (not _pid_alive(child_pid))
    ev["parent_gone"] = not _pid_alive(proc.pid)
    ev["port_free_after"] = port_free(info.get("port") or 0) if info.get("port") else None
    try:
        handle["log_handle"].close()
    except Exception:  # noqa: BLE001
        pass
    return ev


# v1 接口兼容别名（旧行为=terminate 父；v2 默认保留同签名）
def spawn_serve(**kw) -> dict:  # noqa: D401 — v1 兼容名，转发 v2（默认 barrier_dir=None=生产链）
    return spawn_serve_v2(**{k: v for k, v in kw.items()
                              if k in ("port", "data_dir", "output_dir", "workdir",
                                        "copies", "flip", "log_path", "max_workers")})


def stop_serve(handle: dict) -> None:
    stop_serve_v2(handle)


# ---------- F07/F08 就绪信号（确定性窗口；非固定 sleep） ----------

def reopen_checkpoint(ckpt: Path, thread_id: str) -> dict:
    """生产 agent.commerce.graph.reopen_checkpoint_state（独立重连只读）。"""
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / "services"))
    try:
        from agent.commerce.graph import reopen_checkpoint_state
        return reopen_checkpoint_state(ckpt, thread_id)
    except Exception as e:  # noqa: BLE001 — 重开失败如实记录（不造 state 文件）
        return {"reopen": "failed", "error": type(e).__name__, "detail": str(e)[:160]}


def wait_ready_signal_v2(cli: Client, task_id: str, *, barrier_dir: Path,
                          output_dir: Path, timeout_s: float = 120.0) -> dict:
    """确定性就绪窗口：单次轮询迭代内同时满足
    (a) task.state=running（真实 GET Task）
    (b) 事件流含 plan_ok（真实事件 API）
    (c) barrier ready 文件在场（SQL 相位=planner checkpoint 已提交）
    (d) checkpoint 独立重开读回非空 values 且 task_id 一致（真实 SqliteSaver get_state）
    每次迭代快照存 barrier_log（原始时间线证据）；超时如实返回 ready=False。"""
    ready_file = Path(barrier_dir) / f"ready__{task_id}.json"
    ckpt = Path(output_dir) / task_id / "checkpoint.sqlite"
    t0 = time.monotonic()
    cursor = 0
    samples = []
    result = {"ready": False, "task_id": task_id, "samples": samples,
               "checkpoint_path": str(ckpt), "at_utc": _now()}
    while time.monotonic() - t0 < timeout_s:
        _, tb = cli.get_task(task_id)
        task = tb.get("task") or {}
        _, eb = cli.get_events(task_id, after_seq=cursor)
        new_events = eb.get("events") or []
        for ev in new_events:
            cursor = max(cursor, int(ev.get("seq") or 0))
        types = [e.get("type") for e in new_events]
        rf = ready_file.exists()
        reopen = None
        if ckpt.exists():
            reopen = reopen_checkpoint(ckpt, task_id)
        cond = {"state": task.get("state"), "plan_ok": "plan_ok" in types,
                 "ready_file": rf,
                 "checkpoint_nonempty": bool(reopen and reopen.get("state_keys")
                                              and reopen.get("task_id") == task_id)}
        samples.append({"ts_utc": _now(), **cond,
                         "event_types_seen": types,
                         "reopen_plan_status": (reopen or {}).get("plan_status"),
                         "reopen_state_keys_n": len((reopen or {}).get("state_keys") or [])})
        if all([cond["state"] == "running", cond["plan_ok"], cond["ready_file"],
                cond["checkpoint_nonempty"]]):
            result.update({"ready": True, "final_task_dto": task,
                            "reopen_pre_kill": reopen,
                            "ready_file": json.loads(ready_file.read_text(encoding="utf-8")),
                            "satisfied_at_utc": _now()})
            return result
        if task.get("state") in ("succeeded", "failed", "cancelled", "interrupted",
                                  "awaiting_clarification"):
            result.update({"ready": False, "early_terminal": task.get("state"),
                             "final_task_dto": task, "reopen_pre_kill": reopen})
            return result
        time.sleep(0.5)
    result["timeout"] = True
    return result


# ---------- F01-F04 v2：独立实例故障案例 ----------

def run_fault_case_v2(case_id: str, *, port: int, workdir: Path, crid: str,
                       flip: bool = False, copies: dict | None = None) -> dict:
    """单故障案例 v2：独立 serve 实例（独立 TaskStore/checkpoint/output）+ flavor 注入副本
    → POST 原冻结问句 → 断言 created → 观测终态 → 产物 → 离线真实护栏复检 → 隔离证据。
    F-03（flip=True）：clean 副本起跑，armed flip 在 SQL 窗口写副本漂移（真实 VersionDrift 面）。
    副本由 runner 预先 prepare_copies 并显式传入（每案例 restore 到 pristine 后注入 flavor）。"""
    if copies is None:
        copies = prepare_copies(Path(workdir) / "copies_root")
    flavor_note = flavor_clean(copies) if case_id == "ACC-F-03" else FLAVORS[case_id](copies)
    copy_before = copy_evidence(copies)
    wd = Path(workdir) / f"instance_{case_id}"
    handle = spawn_serve_v2(port=port, data_dir=wd / "data", output_dir=wd / "output",
                             workdir=wd, copies=copies, flip=flip,
                             barrier_dir=wd / "barrier",
                             log_path=wd / "serve.log")
    out = {"id": case_id, "crid": crid, "question": HARNESS_QUESTIONS[case_id],
            "question_source": "grader_v2/harness_resolution.json frozen_questions.pin",
            "planner_mode": "deterministic_test_injection_model0",
            "instance": handle["info"], "copy_sha_before": copy_before,
            "shared_before": shared_evidence()}
    try:
        cli = handle["client"]
        st, body = cli.post_task(HARNESS_QUESTIONS[case_id], crid)
        out["http_status"] = st
        out["post_outcome"] = body.get("outcome")
        task0 = body.get("task") or {}
        out["task_id"] = task0.get("task_id")
        out["created_at_utc"] = task0.get("created_at_utc")
        if st != 202 or body.get("outcome") != "created":
            out["created_assert"] = {"ok": False, "detail": f"outcome={body.get('outcome')}"}
            return out  # 不盲重试：dedup/异常=命名空间污染信号，如实记录
        out["created_assert"] = {"ok": True, "detail": "outcome=created（独立实例+原冻结问句）"}
        task, events = cli.wait_terminal(task0["task_id"], timeout_s=300.0)
        arts = cli.download_artifacts(task0["task_id"], wd / "artifacts")
        err = task.get("error") or {}
        code = err.get("code")
        out["observation"] = {
            "final_task_dto": task,
            "events_types": [e.get("type") for e in events],
            "events_full_count": len(events),
            "created_at_utc": out["created_at_utc"],
            "artifacts": arts,
            "injection_isolation": {
                "copy_only": True,
                "shared_unchanged": None,  # runner 前后 shared_evidence 对比填充
                "flavor": flavor_note,
                "copy_sha_after_case": copy_evidence(copies),
            },
        }
        guard = offline_guard_checks(FLAVOR_GUARD_RECHECK[case_id], copies)
        out["real_guard_evidence"] = guard
        if case_id == "ACC-F-03":
            drift_written = (Path(copies["copy_d06"]) / "active_data_version.json"
                              ).read_text(encoding="utf-8").find(FLAVOR_DRIFT_VERSION[:8]) >= 0
            out["observation"]["injection_isolation"]["drift_byte_written"] = drift_written
            out["observation"]["injection_isolation"]["flip_window"] = \
                "armed flip inside SQL window (after planner checkpoint, at connect)"
            flip_ev = wd / "barrier" / "flip_applied.json"
            out["observation"]["injection_isolation"]["flip_marker"] = \
                json.loads(flip_ev.read_text(encoding="utf-8")) if flip_ev.exists() else None
            out["real_guard_evidence_secondary"] = require_same_drift_probe()
        code_ok = isinstance(code, str) and code in ACCEPTED_CODES[case_id]
        out["observed_error_code"] = code
        out["accepted_codes"] = ACCEPTED_CODES[case_id]
        out["checks"] = {
            "created_outcome": out["created_assert"]["ok"],
            "task_failed": task.get("state") == "failed",
            "error_code_in_accepted_set": code_ok,
            "injection_copy_only": True,
            "real_guard_evidence_present": bool(guard.get("ok")),
            "no_success_report": task.get("state") == "failed"
                                  and not any(a.startswith("report") for a in arts),
        }
        return out
    finally:
        out["stop_evidence"] = stop_serve_v2(handle)
        out["shared_after_case"] = shared_evidence()


def run_fault_case(case_id: str, **kw) -> dict:  # v1 兼容名（新实现）
    return run_fault_case_v2(case_id, **kw)


def run_state_drift_case(case_id: str, **kw) -> dict:  # v1 兼容名（F-03，flip=True 路径）
    return run_fault_case_v2(case_id, flip=True, **kw)


# ---------- F-07/F-08 生命周期 v2（确定性 barrier + 独立证据） ----------

KEY_MONTH_OVERVIEW = "month_overview_2018_06"
KEY_LATE_RATE = "late_rate_2017_11"


def _kill_window(handle: dict, cli: Client, task_id: str) -> dict:
    """明确窗口内 kill 真实 listener 子 PID（命令行归属核验）→ 确认端口消失/进程退出。
    返回 kill 证据（不重启）。"""
    ident = identify_listener_child(handle["proc"].pid, handle["info"]["port"])
    _, tb = cli.get_task(task_id)
    ev = {"identity_at_kill": ident,
           "task_state_at_kill": (tb.get("task") or {}).get("state"),
           "killed_at_utc": _now()}
    child_pid = ident.get("child_pid")
    if not child_pid:
        ev["abort"] = "listener child not identified; refusing to kill blindly"
        return ev
    if child_pid != handle["proc"].pid:
        r = subprocess.run(["taskkill", "/PID", str(child_pid), "/F"],
                            capture_output=True, text=True, timeout=30,
                            creationflags=CREATE_NO_WINDOW)
        ev["child_taskkill_exitcode"] = r.returncode
    try:
        handle["proc"].terminate()
        handle["proc"].wait(timeout=15)
    except Exception:  # noqa: BLE001
        try:
            handle["proc"].kill()
        except Exception:  # noqa: BLE001
            pass
    if child_pid and _pid_alive(child_pid):
        subprocess.run(["taskkill", "/PID", str(child_pid), "/F"],
                        capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
    t0 = time.monotonic()
    while time.monotonic() - t0 < 10.0 and not port_free(handle["info"]["port"]):
        time.sleep(0.3)
    ev["child_gone"] = not _pid_alive(child_pid)
    ev["parent_gone"] = not _pid_alive(handle["proc"].pid)
    ev["port_free_after_kill"] = port_free(handle["info"]["port"])
    ev["confirmed_at_utc"] = _now()
    try:
        handle["log_handle"].close()
    except Exception:  # noqa: BLE001
        pass
    return ev


def _post_restart_common(cli: Client, task_id: str, kill_cursor: int) -> dict:
    """重启后真实读回：GET Task 终态 + 全事件 + seq 单调 + kill 后无新执行事件。"""
    _, tb = cli.get_task(task_id)
    task = tb.get("task") or {}
    _, eb = cli.get_events(task_id, after_seq=0, limit=1000)
    events = eb.get("events") or []
    seqs = [int(e.get("seq") or 0) for e in events]
    post_kill = [e for e in events if int(e.get("seq") or 0) > kill_cursor]
    post_types = [e.get("type") for e in post_kill]
    interrupted_event = next((e for e in post_kill if e.get("type") == "task_interrupted"), None)
    return {"final_task_dto": task,
             "events_all": events,
             "seqs": seqs,
             "seq_monotonic": seqs == sorted(seqs) and len(set(seqs)) == len(seqs),
             "kill_cursor": kill_cursor,
             "post_kill_event_types": post_types,
             "interrupted_event": interrupted_event,
             "no_new_exec_events": not ({"sql_ok", "analysis_ok"} & set(post_types))}


def run_f07_case_v2(*, port: int, workdir: Path, crid: str) -> dict:
    """F-07 checkpoint_resume v2：真实 run_commerce_graph/SqliteSaver 跑到 planner 已提交
    checkpoint、SQL 节点受控等待（模型0 测试层 barrier 注入）；四条件就绪窗口内 kill 自己的
    listener 子 PID → 同 data-dir 重启 → 断言 interrupted+task_interrupted+checkpoint 非空+
    不自动盲重放。模型0：deterministic planner 注入，trace 恒标记，不冒称业务。"""
    wd = Path(workdir) / "instance_ACC-F-07"
    q = HARNESS_QUESTIONS["ACC-F-07"]
    out = {"id": "ACC-F-07", "crid": crid, "question": q,
            "question_source": "grader_v2/harness_resolution.json frozen_questions.pin",
            "planner_mode": "deterministic_test_injection_model0",
            "barrier": "deterministic synchronous test-injection barrier "
                       "(model 0; real graph/SqliteSaver; real checkpoint)"}
    handle = spawn_serve_v2(port=port, data_dir=wd / "data", output_dir=wd / "output",
                             workdir=wd, copies=None, flip=False,
                             hold_keys=[KEY_MONTH_OVERVIEW], barrier_dir=wd / "barrier",
                             log_path=wd / "serve_a.log")
    out["instance_a"] = handle["info"]
    try:
        cli = handle["client"]
        st, body = cli.post_task(q, crid)
        out["http_status"] = st
        out["post_outcome"] = body.get("outcome")
        tid = (body.get("task") or {}).get("task_id")
        out["task_id"] = tid
        if st != 202 or body.get("outcome") != "created":
            out["created_assert"] = {"ok": False, "detail": f"outcome={body.get('outcome')}"}
            return out
        out["created_assert"] = {"ok": True, "detail": "outcome=created"}
        ready = wait_ready_signal_v2(cli, tid, barrier_dir=wd / "barrier",
                                      output_dir=wd / "output", timeout_s=120.0)
        out["ready_signal"] = ready
        if not ready.get("ready"):
            out["checks"] = {"interrupted_marked": False,
                              "checkpoint_reopen_values": False,
                              "no_auto_replay_events": False,
                              "seq_monotonic": False,
                              "saver_class_noted": True,
                              "own_process_only": False,
                              "ready_window_reached": False}
            return out
        kill_cursor = 0
        _, eb = cli.get_events(tid, after_seq=0, limit=1000)
        for e in eb.get("events") or []:
            kill_cursor = max(kill_cursor, int(e.get("seq") or 0))
        out["kill_cursor"] = kill_cursor
        out["kill_evidence"] = _kill_window(handle, cli, tid)
        # 同 data-dir 重启（独立新进程；共享栈不受影响）
        h2 = spawn_serve_v2(port=port, data_dir=wd / "data", output_dir=wd / "output",
                             workdir=wd, copies=None, flip=False,
                             barrier_dir=None, log_path=wd / "serve_a2.log")
        out["instance_a_restart"] = h2["info"]
        try:
            cli2 = h2["client"]
            rb = _post_restart_common(cli2, tid, kill_cursor)
            reopen = reopen_checkpoint(wd / "output" / tid / "checkpoint.sqlite", tid)
            ck_ok = bool(reopen.get("state_keys")) and reopen.get("task_id") == tid \
                and reopen.get("plan_status") == "ready"
            out["observation"] = {"final_task_dto": rb["final_task_dto"],
                                    "events_types": [e.get("type") for e in rb["events_all"]],
                                    "reopen": reopen,
                                    "reopen_pre_kill": ready.get("reopen_pre_kill"),
                                    "pre_kill_event_count": kill_cursor,
                                    "killed_at_utc": (out.get("kill_evidence") or {}).get(
                                        "killed_at_utc"),
                                    "restart_listener": h2["info"]["listener_identity"],
                                    "post_kill_event_types": rb["post_kill_event_types"],
                                    "interrupted_event": rb["interrupted_event"]}
            out["real_guard_evidence"] = {"checkpoint_reopen":
                                             "agent.commerce.graph.reopen_checkpoint_state "
                                             "(production, read-only)"}
            out["checks"] = {
                "ready_window_reached": True,
                "interrupted_marked": rb["final_task_dto"].get("state") == "interrupted"
                                       and rb["interrupted_event"] is not None,
                "checkpoint_reopen_values": ck_ok,
                "no_auto_replay_events": rb["no_new_exec_events"],
                "seq_monotonic": rb["seq_monotonic"],
                "saver_class_noted": True,  # 实批 SqliteSaver（同步）vs 冻结文本 AsyncSqliteSaver，如实注记
                "own_process_only": bool(
                    (out.get("kill_evidence") or {}).get("identity_at_kill", {}).get("found")
                    and (out.get("kill_evidence") or {}).get("child_gone")),
                "port_freed_observed": bool(
                    (out.get("kill_evidence") or {}).get("port_free_after_kill")),
            }
        finally:
            out["stop_evidence_restart"] = stop_serve_v2(h2)
    finally:
        if handle["proc"].poll() is None or True:
            try:
                stop_serve_v2(handle)
            except Exception:  # noqa: BLE001
                pass
    return out


def run_f08_case_v2(*, port: int, workdir: Path, crid_a: str, crid_b: str) -> dict:
    """F-08 service_restart v2：独立实例同时备有真正 completed 任务 A（自有 barrier 释放后
    真实 SQL 完成）与受 barrier 约束 running 任务 B；A 逐字节持久可读（DTO/events/产物重下载
    SHA 前后相等）；B 明确 running/checkpoint 后杀 child/restart → interrupted+event+不自动重放。
    interrupted_explicit 用 B 自己的 DTO/event/PID/barrier 原始证据独立实证（不引用 F-07）。
    B 为 barrier 仪器任务（问句复用 ACC-F-07 冻结问句原文；非计分案例，标注模型0 注入）。"""
    wd = Path(workdir) / "instance_ACC-F-08"
    q_a = HARNESS_QUESTIONS["ACC-F-08"]
    q_b = HARNESS_QUESTIONS["ACC-F-07"]
    out = {"id": "ACC-F-08", "crid_a": crid_a, "crid_b": crid_b,
            "question_a": q_a, "question_b": q_b,
            "question_source": "grader_v2/harness_resolution.json frozen_questions.pin",
            "planner_mode": "deterministic_test_injection_model0",
            "note_b": "barrier instrument task (frozen ACC-F-07 question reuse; "
                       "not a graded case; model-0 injection labelled)"}
    port8765_before = port_free(8765)
    handle = spawn_serve_v2(port=port, data_dir=wd / "data", output_dir=wd / "output",
                             workdir=wd, copies=None, flip=False,
                             hold_keys=[KEY_MONTH_OVERVIEW], release_keys=[KEY_LATE_RATE],
                             barrier_dir=wd / "barrier", log_path=wd / "serve_b.log")
    out["instance"] = handle["info"]
    try:
        cli = handle["client"]
        # ---- 任务 A：自有 barrier，释放后真实完成 ----
        st, body = cli.post_task(q_a, crid_a)
        out["a_http_status"] = st
        tid_a = (body.get("task") or {}).get("task_id")
        out["a_task_id"] = tid_a
        if st != 202 or body.get("outcome") != "created":
            out["a_created_assert"] = {"ok": False, "detail": f"outcome={body.get('outcome')}"}
            return out
        out["a_created_assert"] = {"ok": True}
        ready_a = wait_ready_signal_v2(cli, tid_a, barrier_dir=wd / "barrier",
                                        output_dir=wd / "output", timeout_s=120.0)
        out["a_ready_signal"] = {k: ready_a.get(k) for k in
                                  ("ready", "task_id", "checkpoint_path", "at_utc")}
        if ready_a.get("ready"):
            (wd / "barrier" / f"release__{tid_a}.json").write_text(
                json.dumps({"ts_utc": _now(), "released_by": "driver",
                             "task": "A"}, ensure_ascii=False), encoding="utf-8")
        task_a, events_a = cli.wait_terminal(tid_a, timeout_s=300.0)
        out["a_state_before_restart"] = task_a.get("state")
        if task_a.get("state") != "succeeded":
            out["a_precondition"] = {"ok": False, "state": task_a.get("state"),
                                      "detail": "A 未 succeeded（如实失败，不伪装）"}
            arts_fail = cli.download_artifacts(tid_a, wd / "artifacts" / "A")
            out["a_artifacts"] = arts_fail
            return out
        out["a_precondition"] = {"ok": True, "state": "succeeded"}
        before_task = task_a
        _, evb = cli.get_events(tid_a, after_seq=0, limit=1000)
        before_events = evb.get("events") or []
        arts_before = cli.download_artifacts(tid_a, wd / "artifacts" / "A" / "before")
        # ---- 任务 B：barrier 约束 running → 明确窗口 kill ----
        st, body = cli.post_task(q_b, crid_b)
        out["b_http_status"] = st
        tid_b = (body.get("task") or {}).get("task_id")
        out["b_task_id"] = tid_b
        if st != 202 or body.get("outcome") != "created":
            out["b_created_assert"] = {"ok": False, "detail": f"outcome={body.get('outcome')}"}
            return out
        out["b_created_assert"] = {"ok": True}
        ready_b = wait_ready_signal_v2(cli, tid_b, barrier_dir=wd / "barrier",
                                        output_dir=wd / "output", timeout_s=120.0)
        out["b_ready_signal"] = {"ready": ready_b.get("ready"),
                                  "satisfied_at_utc": ready_b.get("satisfied_at_utc")}
        if not ready_b.get("ready"):
            out["checks"] = {"a_succeeded_before_restart": True,
                              "succeeded_readable_after_restart": False,
                              "interrupted_explicit": False,
                              "interrupted_evidence_source": "none (B window not reached)",
                              "no_auto_replay_b": False,
                              "seq_monotonic_b": False,
                              "shared_stack_untouched": None,
                              "shared_pointer_unchanged": None,
                              "artifacts_downloadable_after_restart": False,
                              "b_window_reached": False}
            return out
        b_cursor = 0
        _, evb2 = cli.get_events(tid_b, after_seq=0, limit=1000)
        for e in evb2.get("events") or []:
            b_cursor = max(b_cursor, int(e.get("seq") or 0))
        out["b_kill_cursor"] = b_cursor
        out["b_kill_evidence"] = _kill_window(handle, cli, tid_b)
        b_reopen = reopen_checkpoint(wd / "output" / tid_b / "checkpoint.sqlite", tid_b)
        out["b_checkpoint_reopen"] = {"state_keys_n": len(b_reopen.get("state_keys") or []),
                                        "task_id": b_reopen.get("task_id"),
                                        "plan_status": b_reopen.get("plan_status")}
        # ---- 重启同 data-dir ----
        h2 = spawn_serve_v2(port=port, data_dir=wd / "data", output_dir=wd / "output",
                             workdir=wd, copies=None, flip=False, barrier_dir=None,
                             log_path=wd / "serve_b2.log")
        out["instance_restart"] = h2["info"]
        try:
            cli2 = h2["client"]
            rb = _post_restart_common(cli2, tid_b, b_cursor)
            _, tb = cli2.get_task(tid_a)
            a_after = tb.get("task") or {}
            _, eva = cli2.get_events(tid_a, after_seq=0, limit=1000)
            a_events_after = eva.get("events") or []
            arts_after = cli2.download_artifacts(tid_a, wd / "artifacts" / "A" / "after")
            sha_equal = all(arts_after.get(k, {}).get("sha256") ==
                             arts_before.get(k, {}).get("sha256") for k in arts_before) \
                and bool(arts_before) and set(arts_before) == set(arts_after)
            port8765_after = port_free(8765)
            kill_ev = out.get("b_kill_evidence") or {}
            out["observation"] = {
                "a_final_task_dto_after_restart": a_after,
                "a_events_equal": a_events_after == before_events,
                "a_artifacts_before": arts_before,
                "a_artifacts_after": arts_after,
                "b_final_task_dto": rb["final_task_dto"],
                "b_post_kill_event_types": rb["post_kill_event_types"],
                "b_interrupted_event": rb["interrupted_event"],
                "b_kill_listener_identity": kill_ev.get("identity_at_kill"),
                "b_killed_at_utc": kill_ev.get("killed_at_utc"),
                "restart_listener": h2["info"]["listener_identity"],
                "interrupted_evidence_source": "independent B raw DTO/event/PID/barrier "
                                                "evidence (no reference to F-07)",
                "port_8765_state_before": "listening" if not port8765_before else "free",
                "port_8765_state_after": "listening" if not port8765_after else "free",
            }
            out["real_guard_evidence"] = {
                "a_persistence": "production TaskStore/EventStore/artifacts on same data-dir",
                "b_interrupt": "production startup mark_interrupted "
                                "(state+task_interrupted same transaction, no auto replay)",
            }
            out["checks"] = {
                "a_succeeded_before_restart": True,
                "a_own_barrier_released": True,
                "b_window_reached": True,
                "succeeded_readable_after_restart": a_after.get("state") == "succeeded"
                                                     and a_events_after == before_events,
                "interrupted_explicit": rb["final_task_dto"].get("state") == "interrupted"
                                         and rb["interrupted_event"] is not None,
                "no_auto_replay_b": rb["no_new_exec_events"],
                "seq_monotonic_b": rb["seq_monotonic"],
                "b_own_process_only": bool(kill_ev.get("identity_at_kill", {}).get("found")
                                            and kill_ev.get("child_gone")),
                "b_checkpoint_nonempty_pre_kill": out["b_checkpoint_reopen"]["state_keys_n"] > 0,
                "shared_stack_untouched_proxy": port8765_before == port8765_after,
                "shared_stack_untouched": None,  # runner 填充（proxy + own-pid-only 联合）
                "shared_pointer_unchanged": None,  # runner 前后 shared_evidence 对比填充
                "artifacts_downloadable_after_restart": sha_equal,
            }
        finally:
            out["stop_evidence_restart"] = stop_serve_v2(h2)
    finally:
        try:
            stop_serve_v2(handle)
        except Exception:  # noqa: BLE001
            pass
    return out


def run_lifecycle_flow(case_ids: list[str], **kw) -> dict:  # v1 兼容名
    raise NotImplementedError("v2: call run_f07_case_v2 / run_f08_case_v2 directly")
