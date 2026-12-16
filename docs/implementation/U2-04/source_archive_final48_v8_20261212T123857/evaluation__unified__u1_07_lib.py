# -*- coding: utf-8 -*-
"""U1-07 验收共享库（所有权：evaluation/unified/u1_07_lib.py，新文件）。

职责：
- 冻结校验（前置 fail-closed）：adoption/manifest/11 冻结文件/48 例 canonical SHA
  与 oracle 引用文件 SHA 逐项实算比对；
- 统一服务进程管理（严格绑定 selected_binding 127.0.0.1:8774，单进程单 worker；
  绝不触碰旧 8772）；
- HTTP/WS 客户端助手与逐例原始记录落盘；
- 本文件只新增、不改任何冻结件/保护文件。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CASES_DIR = REPO / "evaluation/unified/cases"
ADOPTION_PATH = REPO / "docs/implementation/runtime/U1_case_freeze_adoption.json"
MANIFEST_PATH = CASES_DIR / "freeze_manifest.json"
BINDING_PATH = REPO / "docs/implementation/U1-00/selected_binding.json"
BINDING_SHA_EXPECTED = ("a8a6c578a1043165c86727c4ed9f995f31d5661c2df63d4e8e5c"
                        "99e93b55e65b")
HOST, PORT = "127.0.0.1", 8774
LEGACY_PORT = 8772
SERVER_ENTRY = REPO / "api/unified_ui_app.py"
VENV_PY = REPO / ".venv/Scripts/python.exe"
BASE_URL = f"http://{HOST}:{PORT}"


# ---------------------------------------------------------------------------
# SHA / 冻结校验
# ---------------------------------------------------------------------------
def sha256_file(p: str | Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_case_hash(case: dict) -> str:
    raw = json.dumps(case, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def pointer_get(doc, pointer: str):
    """RFC6901 子集：/a/b/0 形式（oracle 指针）。"""
    cur = doc
    if pointer in ("", "/"):
        return cur
    for tok in pointer.lstrip("/").split("/"):
        tok = tok.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            cur = cur[int(tok)]
        else:
            cur = cur[tok]
    return cur


def verify_freeze() -> dict:
    """冻结校验（前置；任何不一致 raise）。返回逐项记录。"""
    rec: dict = {"checks": [], "ok": True}

    def chk(name, expect, actual):
        ok = (expect == actual)
        rec["checks"].append({"item": name, "expect": expect, "actual": actual,
                               "ok": ok})
        if not ok:
            rec["ok"] = False
        return ok

    adoption = json.loads(ADOPTION_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    rec["adoption_sha256"] = sha256_file(ADOPTION_PATH)
    rec["manifest_sha256"] = sha256_file(MANIFEST_PATH)
    chk("adoption.manifest_sha256", adoption["manifest_sha256"],
        rec["manifest_sha256"])
    chk("adoption.support_report_sha256", adoption["support_report_sha256"],
        sha256_file(REPO / adoption["support_report"]))
    chk("adoption.validation_sha256", adoption["validation_sha256"],
        sha256_file(REPO / adoption["validation"]))
    chk("manifest.support_report_sha256", manifest["support_report_sha256"],
        sha256_file(REPO / manifest["support_report"]))

    # 11 个冻结文件
    for ent in manifest["files"]:
        p = REPO / ent["path"]
        chk(f"file:{ent['path']}", ent["sha256"], sha256_file(p))

    # 48 例 canonical SHA
    cases_doc = json.loads((CASES_DIR / "cases.json").read_text(encoding="utf-8"))
    cases = {c["case_id"]: c for c in cases_doc["cases"]}
    if len(cases) != 48 or set(cases) != set(manifest["case_fingerprints"]):
        raise RuntimeError("case id set mismatch vs freeze_manifest")
    for cid, fp in manifest["case_fingerprints"].items():
        chk(f"case:{cid}", fp, canonical_case_hash(cases[cid]))

    # oracle 引用文件（cases.json 内全部 path+sha256 引用 + oracle_bindings 一致性）
    bindings = json.loads(
        (CASES_DIR / "oracle/oracle_bindings.json").read_text(encoding="utf-8"))
    rec["oracle_bindings_sha256"] = sha256_file(
        CASES_DIR / "oracle/oracle_bindings.json")
    rec["semantic_mapping_sha256"] = sha256_file(
        CASES_DIR / "oracle/semantic_status_mapping.json")
    ref_files: dict[str, str] = {}

    def collect(obj):
        if isinstance(obj, dict):
            if isinstance(obj.get("path"), str) and \
                    isinstance(obj.get("sha256"), str) and \
                    not str(obj["path"]).endswith(".py"):
                ref_files[obj["path"]] = obj["sha256"]
            for v in obj.values():
                collect(v)
        elif isinstance(obj, list):
            for v in obj:
                collect(v)

    collect(cases_doc)
    collect(bindings)
    rec["oracle_ref_files"] = {}
    for rel, expect in sorted(ref_files.items()):
        p = REPO / rel
        if not p.is_file():
            rec["checks"].append({"item": f"oracle_ref:{rel}", "expect": expect,
                                   "actual": "MISSING", "ok": False})
            rec["ok"] = False
            continue
        actual = sha256_file(p)
        rec["oracle_ref_files"][rel] = actual
        if actual != expect:
            rec["checks"].append({"item": f"oracle_ref:{rel}", "expect": expect,
                                   "actual": actual, "ok": False})
            rec["ok"] = False

    # contract.py / legacy compat 快照与当前源码一致（semantic_compatibility 承诺；
    # source_resolution_map 路径以 cases/ 目录为基）
    snap_map = manifest.get("source_resolution_map") or {}
    for src, snap in snap_map.items():
        snap_path = CASES_DIR / snap
        if not snap_path.is_file():
            snap_path = REPO / snap
        chk(f"snapshot:{src}", sha256_file(snap_path), sha256_file(REPO / src))
    chk("binding_sha", BINDING_SHA_EXPECTED, sha256_file(BINDING_PATH))
    if not rec["ok"]:
        bad = [c for c in rec["checks"] if not c["ok"]]
        raise RuntimeError(f"freeze verification FAILED: {json.dumps(bad, ensure_ascii=False)[:2000]}")
    rec["cases"] = cases
    rec["manifest"] = manifest
    return rec


# ---------------------------------------------------------------------------
# 端口 / 进程
# ---------------------------------------------------------------------------
def port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def port_pid(port: int) -> int | None:
    """Get-NetTCPConnection 查监听进程（仅观测，不触碰）。"""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-NetTCPConnection -LocalPort {port} -State Listen "
             f"-ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess"],
            capture_output=True, text=True, timeout=20).stdout.strip()
        return int(out) if out.isdigit() else None
    except Exception:
        return None


def pid_alive(pid: int) -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"],
                              capture_output=True, text=True, timeout=20).stdout
        return str(pid) in out
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 统一服务（8774）生命周期
# ---------------------------------------------------------------------------
class UnifiedServer:
    """单进程/单 worker 统一服务管理（绝不触碰 8772）。"""

    def __init__(self, conversations_root: str | Path, runtime_dir: str | Path,
                 model: str | None, log_path: str | Path):
        self.conversations_root = Path(conversations_root)
        self.runtime_dir = Path(runtime_dir)
        self.model = model
        self.log_path = Path(log_path)
        self.proc: subprocess.Popen | None = None
        self.pid: int | None = None          # 真实服务进程 pid（healthz∩端口属主实核）
        self.launcher_pid: int | None = None  # venv 启动器 pid（Popen 直返）
        self.started_at: str | None = None

    def start(self, timeout_s: float = 150.0) -> dict:
        if not port_free(HOST, PORT):
            raise RuntimeError(f"PORT_CONFLICT: {HOST}:{PORT} occupied "
                               f"(pid={port_pid(PORT)})——fail-closed")
        self.conversations_root.mkdir(parents=True, exist_ok=True)
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        cmd = [str(VENV_PY), "-X", "utf8", str(SERVER_ENTRY),
               "--conversations-root", str(self.conversations_root),
               "--runtime-dir", str(self.runtime_dir),
               "--host", HOST, "--port", str(PORT)]
        if self.model:
            cmd += ["--model", self.model]
        env = dict(os.environ)
        env.setdefault("PYTHONIOENCODING", "utf-8")
        logf = open(self.log_path, "ab", buffering=0)
        self.proc = subprocess.Popen(
            cmd, cwd=str(REPO), stdout=logf, stderr=logf, env=env,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        self.launcher_pid = self.proc.pid
        self.started_at = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        t0 = time.time()
        last = None
        while time.time() - t0 < timeout_s:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"server exited rc={self.proc.returncode}；log tail: "
                    f"{self.log_tail(2000)}")
            try:
                h = http_json("GET", "/healthz", timeout=8)
                hp = (h.get("json") or {}).get("pid")
                owner = port_pid(PORT)
                if hp and owner == hp:
                    # 真实服务进程（venv 启动器会派生基础解释器子进程；
                    # pid 以 healthz∩端口属主双重实核为准）
                    self.pid = int(hp)
                    return {"pid": self.pid, "launcher_pid": self.launcher_pid,
                             "health": h["json"],
                             "wait_s": round(time.time() - t0, 1)}
                last = {"healthz_pid": hp, "port_owner": owner}
            except Exception as e:
                last = f"{type(e).__name__}: {e}"
            time.sleep(1.0)
        raise RuntimeError(f"healthz not ready in {timeout_s}s; last={last}")

    def log_tail(self, n: int = 2000) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8",
                                            errors="replace")[-n:]
        except Exception:
            return "<no log>"

    def kill(self, reason: str = "") -> dict:
        """真实进程终止（FL-08/MT-09 重启链路用；仅限本服务进程树）。"""
        pid = self.pid
        out = {"pid": pid, "launcher_pid": self.launcher_pid, "reason": reason,
               "alive_before": pid_alive(pid) if pid else False}
        targets = [p for p in {pid, self.launcher_pid} if p]
        for t in targets:
            if pid_alive(t):
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(t)],
                                capture_output=True, text=True, timeout=30)
        deadline = time.time() + 30
        while time.time() < deadline and (pid_alive(pid) or
                                           (self.launcher_pid and
                                            pid_alive(self.launcher_pid))):
            time.sleep(0.3)
        out["alive_after"] = pid_alive(pid) if pid else False
        out["port_free_after"] = port_free(HOST, PORT)
        self.proc = None
        self.pid = None
        self.launcher_pid = None
        return out

    def stop(self, timeout_s: float = 40.0) -> dict:
        """干净停止：CTRL_BREAK（优雅尝试）→ 兜底 taskkill 树；端口释放核验；
        绝不触碰 8772（目标仅限本服务 pid/launcher）。"""
        out: dict = {"pid": self.pid, "launcher_pid": self.launcher_pid}
        graceful = False
        if self.proc is not None and self.proc.poll() is None:
            try:
                import signal
                self.proc.send_signal(signal.CTRL_BREAK_EVENT)
                t0 = time.time()
                while time.time() - t0 < min(12.0, timeout_s):
                    if self.proc.poll() is not None:
                        graceful = True
                        break
                    time.sleep(0.3)
            except Exception:
                pass
        targets = [p for p in {self.pid, self.launcher_pid} if p]
        for t in targets:
            if pid_alive(t):
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(t)],
                                capture_output=True, text=True, timeout=30)
        deadline = time.time() + 20
        while time.time() < deadline:
            if not any(pid_alive(t) for t in targets):
                break
            time.sleep(0.3)
        try:
            if self.proc is not None:
                self.proc.wait(timeout=5)
        except Exception:
            pass
        out["graceful_ctrl_break"] = graceful
        out["port_free_after"] = port_free(HOST, PORT)
        out["pid_alive_after"] = any(pid_alive(t) for t in targets) \
            if targets else False
        self.proc = None
        self.pid = None
        self.launcher_pid = None
        return out


# ---------------------------------------------------------------------------
# HTTP / WS
# ---------------------------------------------------------------------------
def http_json(method: str, path: str, *, payload=None, timeout: float = 260,
              base: str = BASE_URL) -> dict:
    url = base + path
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            latency_ms = int((time.monotonic() - t0) * 1000)
            try:
                parsed = json.loads(body.decode("utf-8"))
            except ValueError:
                parsed = {"_raw_head": body[:400].decode("utf-8", "replace")}
            return {"http_status": resp.status, "latency_ms": latency_ms,
                     "json": parsed}
    except urllib.error.HTTPError as e:
        body = e.read()
        latency_ms = int((time.monotonic() - t0) * 1000)
        try:
            parsed = json.loads(body.decode("utf-8"))
        except ValueError:
            parsed = {"_raw_head": body[:400].decode("utf-8", "replace")}
        return {"http_status": e.code, "latency_ms": latency_ms, "json": parsed}


def http_raw(method: str, path: str, *, timeout: float = 60,
             base: str = BASE_URL) -> dict:
    req = urllib.request.Request(base + path, method=method)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            return {"http_status": resp.status,
                     "latency_ms": int((time.monotonic() - t0) * 1000),
                     "bytes": len(body),
                     "head": body[:600].decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        body = e.read()
        return {"http_status": e.code,
                 "latency_ms": int((time.monotonic() - t0) * 1000),
                 "bytes": len(body),
                 "head": body[:600].decode("utf-8", "replace")}


def legacy_8772_health() -> dict:
    """旧 8772 只读健康观测（绝不写、绝不重启）。"""
    pid = port_pid(LEGACY_PORT)
    out: dict = {"port": LEGACY_PORT, "pid": pid, "pid_alive": None,
                  "http_health": None}
    if pid:
        out["pid_alive"] = pid_alive(pid)
    try:
        r = http_json("GET", "/healthz", timeout=8, base=f"http://127.0.0.1:{LEGACY_PORT}")
        out["http_health"] = {"http_status": r["http_status"],
                               "keys": sorted(r["json"].keys())[:12]
                               if isinstance(r["json"], dict) else None}
    except Exception as e:
        out["http_health"] = {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    return out


def ws_conversation(base: str, thread_id: str, *, inbound: list[dict],
                    recv_timeout: float = 20.0, max_frames: int = 200) -> dict:
    """WS 客户端（websockets.sync；真实连接/断线重连由调用方编排）。"""
    from websockets.sync.client import connect
    ws_url = base.replace("http://", "ws://") + f"/ws/{thread_id}"
    frames: list[dict] = []
    try:
        with connect(ws_url, open_timeout=10, close_timeout=5) as ws:
            for item in inbound:
                if item.get("wait_s"):
                    _ws_drain(ws, frames, item["wait_s"], max_frames)
                ws.send(json.dumps(item["send"], ensure_ascii=False))
                _ws_drain(ws, frames, item.get("recv_timeout", recv_timeout),
                           max_frames)
        return {"ok": True, "frames": frames[:max_frames], "n_frames": len(frames)}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}",
                 "frames": frames[:max_frames], "n_frames": len(frames)}


def _ws_drain(ws, frames: list, seconds: float, max_frames: int) -> None:
    t0 = time.time()
    while time.time() - t0 < seconds and len(frames) < max_frames:
        try:
            msg = ws.recv(timeout=max(0.05, seconds - (time.time() - t0)))
        except Exception:
            return
        if msg is None:
            return
        try:
            frames.append({"t_offset_ms": int((time.time() - t0) * 1000),
                            "frame": json.loads(msg)})
        except ValueError:
            frames.append({"t_offset_ms": int((time.time() - t0) * 1000),
                            "frame_raw": str(msg)[:300]})


# ---------------------------------------------------------------------------
# 记录
# ---------------------------------------------------------------------------
def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


class ResultStore:
    """逐例 JSON 原始记录（增量落盘；断点续跑感知）。"""

    def __init__(self, run_dir: str | Path):
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)

    def path_case(self, case_id: str) -> Path:
        return self.run_dir / f"case_{case_id}.json"

    def done_cases(self) -> set[str]:
        out = set()
        for p in self.run_dir.glob("case_U1B-*.json"):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                if d.get("completed"):
                    out.add(d["case_id"])
            except Exception:
                pass
        return out

    def save_case(self, record: dict) -> Path:
        p = self.path_case(record["case_id"])
        p.write_text(json.dumps(record, ensure_ascii=False, indent=1),
                     encoding="utf-8")
        return p

    def save(self, name: str, obj) -> Path:
        p = self.run_dir / name
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=1),
                     encoding="utf-8")
        return p


CONV_RE = re.compile(r"^conv_[0-9a-f]{32}$")


def task_row(run_root: Path, conversation_id: str, task_id: str) -> dict | None:
    db = run_root / conversation_id / "_system" / "commerce_tasks.sqlite"
    if not db.is_file():
        return None
    conn = sqlite3.connect(str(db), timeout=5, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM commerce_tasks WHERE task_id=?",
                            (task_id,)).fetchone()
        return dict(row) if row else None
    except sqlite3.OperationalError:
        return None
    finally:
        conn.close()


def task_events(run_root: Path, conversation_id: str, task_id: str) -> list[dict]:
    db = run_root / conversation_id / "_system" / "commerce_events.sqlite"
    if not db.is_file():
        return []
    conn = sqlite3.connect(str(db), timeout=5, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT seq, payload_json FROM commerce_events "
                             "WHERE task_id=? ORDER BY seq", (task_id,)).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
    out = []
    for seq, pj in rows:
        try:
            ev = json.loads(pj)
        except ValueError:
            continue
        ev["seq"] = seq
        out.append(ev)
    return out


def conversation_events_all(run_root: Path, conversation_id: str) -> list[dict]:
    db = run_root / conversation_id / "_system" / "commerce_events.sqlite"
    if not db.is_file():
        return []
    conn = sqlite3.connect(str(db), timeout=5, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT seq, task_id, payload_json FROM commerce_events "
                             "ORDER BY seq").fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
    out = []
    for seq, tid, pj in rows:
        try:
            ev = json.loads(pj)
        except ValueError:
            continue
        ev["seq"] = seq
        ev["task_id"] = tid
        out.append(ev)
    return out


def turn_rows(run_root: Path, conversation_id: str) -> list[dict]:
    db = run_root / conversation_id / "_system" / "unified_turns.sqlite"
    if not db.is_file():
        return []
    conn = sqlite3.connect(str(db), timeout=5, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM unified_turns ORDER BY turn_index").fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
    return [dict(r) for r in rows]


def polls_task_terminal(task_id: str, *, timeout_s: float = 200,
                         interval_s: float = 2.0) -> dict:
    """REST 轮询任务直至终态（观测面）。"""
    t0 = time.monotonic()
    samples = []
    last = None
    while time.monotonic() - t0 < timeout_s:
        r = http_json("GET", f"/api/unified/task/{task_id}", timeout=15)
        last = r["json"]
        samples.append({"t_s": round(time.monotonic() - t0, 1),
                         "state": (last or {}).get("state"),
                         "in_flight": (last or {}).get("in_flight")})
        st = (last or {}).get("state")
        if st in ("succeeded", "failed", "cancelled", "interrupted"):
            return {"terminal": True, "state": st, "task": last,
                     "samples": samples, "wait_s": round(time.monotonic() - t0, 1)}
        time.sleep(interval_s)
    return {"terminal": False, "state": (last or {}).get("state"),
             "task": last, "samples": samples,
             "wait_s": round(time.monotonic() - t0, 1)}


def healthz_samples(stop_flag: dict, interval_s: float = 0.6) -> list[dict]:
    """并发窗口健康采样（inflight/queued ≤2 证据）。"""
    out = []
    t0 = time.monotonic()
    while not stop_flag.get("stop"):
        try:
            h = http_json("GET", "/healthz", timeout=5)
            j = h["json"]
            out.append({"t_s": round(time.monotonic() - t0, 2),
                         "active_business": j.get("active_business"),
                         "inflight_total": j.get("inflight_total"),
                         "queued_total": j.get("queued_total"),
                         "capacity": j.get("dispatcher_capacity")})
        except Exception as e:
            out.append({"t_s": round(time.monotonic() - t0, 2),
                         "error": str(e)[:120]})
        time.sleep(interval_s)
    return out
