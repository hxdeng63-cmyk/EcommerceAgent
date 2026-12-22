"""MC-07F revision2：ops CLI 重写（F-B3 grant schema 校验 / F-B5 跨进程原子 CAS / F-N4 受信根与干净拒绝）。
子命令：inventory（幂等：已有 marker 字节相同→不覆盖；不同→拒并提示 --reinventory）/ dry-run / status / activate / recover。
CAS：同一 config 旁的 .lock 文件（OS 级独占创建，阻塞重试）+ 锁内 read-compare-write + 进程唯一 tmp + os.replace；
stale writer（锁外先读到旧 sha）→ 锁内比较失败 → CAS 拒；不共享 .tmp；不存在 FileNotFound 伪 CAS。recover 同机制且不改 pin/history。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
PID_FILE = REPO / "ops/unified/.unified_8774.pid"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _die(obj: dict) -> int:
    print(json.dumps(obj, ensure_ascii=False))
    return 1


def _port_listening(p: int = 8774) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", p)) == 0


def _trusted_roots(conversations_root: str, runtime_dir: str) -> tuple[Path, Path] | None:
    """F-N4：只接受 repo 内（或 scope 批准的独立 C 工作根）的受信 roots；其它 → None（干净拒绝，不抛 ValueError）。"""
    c = Path(conversations_root).resolve()
    r = Path(runtime_dir).resolve() if runtime_dir else c.parent / "_runtime"
    approved_c = Path(
        "C:/Users/Administrator/.codex/visualizations/2026/12/02/01a234d9-68b8-72f3-9b26-3458367cb12e/mc07f_pro_review_r2"
    ).resolve()
    for base in (REPO, approved_c):
        try:
            c.relative_to(base)
            r.relative_to(base)
            return c, r
        except ValueError:
            continue
    return None


def _trusted_config(config: str | None, roots: Path | None):
    import commerce_default_bundle_policy as P

    if config is None:
        return P.DEFAULT_CONFIG
    p = Path(config).resolve()
    for base in (REPO, roots):
        if base is not None:
            try:
                p.relative_to(base)
                return p
            except ValueError:
                continue
    return None


class ConfigCas:
    """F-B5：跨进程原子 CAS（独占锁 + 锁内 read-compare-write + 进程唯一 tmp + os.replace）。
    revision3 锁恢复：**不仅按 mtime>60s 删锁**（可能误删仍存活持有者）——锁文件记录持有者 pid+主机启动标记；陈旧判定 =
    （mtime 超过 STALE_S **且** 持有者 pid 已不存在/不可证存活）才回收；活持有者即使 mtime 旧也不删（反例测试覆盖）。"""

    STALE_S = 60

    def __init__(self, path: Path):
        self.path = path
        self.lock = path.with_suffix(path.suffix + ".lock")
        self.tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.{time.time_ns()}.tmp")

    @staticmethod
    def _pid_alive(pid: int) -> bool:
        if os.name == "nt":
            try:
                import ctypes

                h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
                if not h:
                    return False
                try:
                    code = ctypes.c_ulong()
                    ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
                    return code.value == 259  # STILL_ACTIVE
                finally:
                    ctypes.windll.kernel32.CloseHandle(h)
            except Exception:  # noqa: BLE001
                return True  # 不可证死 → 保守视为存活（不删）
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    def _stale(self) -> bool:
        """保守陈旧判定：mtime 超 STALE_S ∧ 持有者 pid 不可证存活。无 pid 记录 → 仅超时（保守 2×STALE_S）。"""
        try:
            age = time.time() - self.lock.stat().st_mtime
        except OSError:
            return False
        if age < self.STALE_S:
            return False
        try:
            body = json.loads(self.lock.read_text(encoding="utf-8") or "{}")
            pid = int(body.get("pid") or 0)
        except (ValueError, OSError):
            return age > 2 * self.STALE_S
        return not (pid and self._pid_alive(pid))

    def __enter__(self):
        deadline = time.monotonic() + 30
        while True:
            try:
                self._fd = os.open(str(self.lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self._fd, json.dumps({"pid": os.getpid(), "ts": time.time()}).encode())
                break
            except FileExistsError:
                if self._stale():
                    try:
                        self.lock.unlink(missing_ok=True)
                    except OSError:
                        pass
                    continue
                if time.monotonic() > deadline:
                    raise SystemExit(_die({"ok": False, "error": "CONFIG_CAS_LOCK_TIMEOUT", "lock": str(self.lock)}))
                time.sleep(0.05)
        return self

    def __exit__(self, *a):
        try:
            os.close(self._fd)
        except OSError:
            pass
        try:
            self.lock.unlink(missing_ok=True)
        except OSError:
            pass
        return False

    def write_if(self, expected_sha: str, mutate) -> dict:
        cur = _sha(self.path) if self.path.is_file() else None
        if cur is None:
            raise SystemExit(
                _die({"ok": False, "error": "CONFIG_CAS_FAILED: config missing (no FileNotFound pseudo-CAS)"})
            )
        if cur != expected_sha:  # 锁内比较：stale writer 在此被拒（lost update 不可能）
            raise SystemExit(
                _die(
                    {
                        "ok": False,
                        "error": f"CONFIG_CAS_FAILED: current {cur[:12]} != expected {expected_sha[:12]}",
                        "code": "PIN_CAS_FAILED",
                    }
                )
            )
        cfg = json.loads(self.path.read_text(encoding="utf-8"))
        cfg = mutate(cfg)
        for k in ("_config_path", "_config_sha256", "_grant_info"):
            cfg.pop(k, None)
        self.tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(self.tmp, self.path)  # 原子提交；tmp 进程唯一，不共享
        return {"ok": True, "config": str(self.path), "new_sha256": _sha(self.path)}


def cmd_inventory(a) -> int:
    roots = _trusted_roots(a.conversations_root, a.runtime_dir)
    if roots is None:
        return _die({"ok": False, "error": "ROOTS_UNTRUSTED: 须为 repo 内或 scope 批准的 C 工作根（干净拒绝）"})
    conv_root, rt = roots
    if _port_listening():
        return _die({"ok": False, "error": "SERVICE_RUNNING: 8774 listening; inventory 须在服务停写时执行（不杀进程）"})
    marker_p = rt / "default_bundle_cutover.json"
    alias_db = rt / "unified_thread_alias.sqlite"
    convs, alias_convs = [], []
    for d in sorted(conv_root.glob("conv_*")):
        t_turns = d / "_system" / "unified_turns.sqlite"
        t_tasks = d / "_system" / "commerce_tasks.sqlite"
        rec = {
            "conversation_dir": d.name,
            "turns_db_exists": t_turns.exists(),
            "turns_count": 0,
            "bundle_record_count": 0,
            "history_count": 0,
            "tasks_db_exists": t_tasks.exists(),
            "tasks_db_bundle_records": 0,
            "tasks_db_history_records": 0,
        }
        for db, tbls in (
            (t_turns, ("turns_count",)),
            (t_tasks, ("tasks_db_bundle_records", "tasks_db_history_records")),
        ):
            if db.exists():
                c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
                tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "unified_turns" in tabs and tbls == ("turns_count",):
                    rec["turns_count"] = c.execute("SELECT COUNT(*) FROM unified_turns").fetchone()[0]
                if "conversation_bundle" in tabs:
                    rec["tasks_db_bundle_records"] = c.execute("SELECT COUNT(*) FROM conversation_bundle").fetchone()[0]
                if "conversation_bundle_history" in tabs:
                    rec["tasks_db_history_records"] = c.execute(
                        "SELECT COUNT(*) FROM conversation_bundle_history"
                    ).fetchone()[0]
                c.close()
        files_sum = "".join(_sha(p) for p in sorted(d.rglob("*")) if p.is_file())
        rec["files_sha256_sum"] = hashlib.sha256(files_sum.encode()).hexdigest()
        convs.append(rec)
    if alias_db.exists():
        c = sqlite3.connect(f"file:{alias_db}?mode=ro", uri=True)
        alias_convs = sorted(r[0] for r in c.execute("SELECT conversation_id FROM thread_alias"))
        c.close()
    marker = {
        "marker_version": "default-bundle-cutover-v1",
        "created_at_utc": _now(),
        "conversations_root": str(conv_root),
        "runtime_dir": str(rt),
        "alias_db_sha256": _sha(alias_db) if alias_db.exists() else None,
        "conversation_ids": [r["conversation_dir"] for r in convs],
        "alias_conversation_ids": alias_convs,
        "conversations": convs,
        "turns_total": sum(r["turns_count"] for r in convs),
        "bundle_records_total": sum(r["tasks_db_bundle_records"] for r in convs),
        "note": "cutover 前已存在的全部会话（有/无 pin）恒保留原完整 tuple；absence-of-pin 不是新会话证据；pin/history 在 commerce_tasks.sqlite；turns 在 unified_turns.sqlite；不删改 aliases/turns/events",
    }
    if marker_p.exists():
        existing = json.loads(marker_p.read_text(encoding="utf-8"))
        same = (
            existing.get("conversation_ids") == marker["conversation_ids"]
            and existing.get("alias_conversation_ids") == marker["alias_conversation_ids"]
            and existing.get("alias_db_sha256") == marker["alias_db_sha256"]
            and existing.get("conversations_root") == marker["conversations_root"]
        )
        if same and not a.reinventory:
            v1_note = "既有 v1 marker 内容等价，未覆盖"  # 不 return：继续确保谱系 v2（缺失则重建）
        elif not a.reinventory:
            return _die(
                {
                    "ok": False,
                    "error": "CUTOVER_MARKER_EXISTS_DIFFERENT: 既有 marker 与当前盘点不同（不覆盖）；确认后用 --reinventory 在停写时重盘点",
                    "existing_sha256": _sha(marker_p),
                }
            )
        else:
            # --reinventory：显式重盘点（停写时）；旧 marker 字节留档（.prev-<sha8>），不静默丢失
            marker_p.replace(marker_p.with_name(f"default_bundle_cutover.prev-{_sha(marker_p)[:8]}.json"))
            v1_note = "v1 已重盘点（旧字节留档 .prev-*）"
    else:
        v1_note = None
    marker_p.parent.mkdir(parents=True, exist_ok=True)
    if not marker_p.exists():  # v1 仅在不存在时写（冻结件永不覆盖）
        tmp = marker_p.with_suffix(f".json.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(marker, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, marker_p)
    # revision3 F-B4r：谱系 marker v2（独立命名；旧 alias 映射快照；新增 alias 允许）
    from commerce_bundle_runtime import (
        BundleNotReady,
        build_lineage_marker,
        lineage_marker_path,
        validate_lineage_marker,
    )

    lp = lineage_marker_path(conv_root)
    lineage_new = build_lineage_marker(
        conv_root,
        v1_marker_sha256=_sha(marker_p) if marker_p.exists() else None,
        note="cutover 谱系快照（inventory 生成）",
    )
    if lp.exists():
        try:
            old_lineage = validate_lineage_marker(conv_root, policy_config=None, require=False)
        except BundleNotReady:
            old_lineage = None
        if old_lineage is not None and not a.reinventory:
            # 旧映射全部仍在 → 幂等（不重写 v2，新增 alias 不要求重盘点）；旧映射已变 → 拒（必须人工核对）
            try:
                validate_lineage_marker(conv_root, policy_config=None, require=True)
            except BundleNotReady as e:
                return _die({"ok": False, "error": f"LINEAGE_{e.code}", "detail": e.detail[:120]})
            print(
                json.dumps(
                    {
                        "ok": True,
                        "idempotent": True,
                        "lineage_marker": str(lp),
                        "lineage_sha256": _sha(lp),
                        "v1_marker": str(marker_p) if marker_p.exists() else None,
                        "conversations": len(convs),
                        "aliases": len(alias_convs),
                        "turns_total": marker["turns_total"],
                        "note": "谱系 v2 已存在且旧映射完整；未重写",
                    },
                    ensure_ascii=False,
                )
            )
            return 0
    tmp2 = lp.with_suffix(f".json.{os.getpid()}.tmp")
    tmp2.write_text(json.dumps(lineage_new, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp2, lp)
    print(
        json.dumps(
            {
                "ok": True,
                "marker": str(marker_p) if marker_p.exists() else None,
                "lineage_marker": str(lp),
                "lineage_sha256": _sha(lp),
                "marker_sha256": _sha(marker_p) if marker_p.exists() else None,
                "conversations": len(convs),
                "aliases": len(alias_convs),
                "turns_total": marker["turns_total"],
                "old_alias_lineage_n": len(lineage_new["alias_lineage"]),
            },
            ensure_ascii=False,
        )
    )
    return 0


def _load(a):
    import commerce_default_bundle_policy as P

    roots = _trusted_roots(a.conversations_root, a.runtime_dir)
    if roots is None:
        raise SystemExit(_die({"ok": False, "error": "ROOTS_UNTRUSTED"}))
    cfg_path = _trusted_config(a.config, roots[0].parent if roots else None)
    if cfg_path is None:
        raise SystemExit(_die({"ok": False, "error": "CONFIG_PATH_UNTRUSTED"}))
    return P, cfg_path, roots


def cmd_dry_run(a) -> int:
    P, cfg_path, (conv_root, rt) = _load(a)
    cfg = P.load_policy(cfg_path)
    out = {"config": str(cfg_path), "config_sha256": _sha(cfg_path), "activation_flag": cfg["activation"]}
    try:
        pin = P.default_pin()
        out["default_tuple_ok"] = True
        out["default_pin"] = {"dw": pin["dw"]["data_version"][:16], "kb": pin["kb"]["kb_version"]}
    except P.PolicyRefused as e:
        out["default_tuple_ok"] = False
        out["default_tuple_error"] = f"{e.code}: {e.detail}"
    out["readonly_ready"] = P.readonly_ready()
    out["default_active_for_new_conversations"] = P.default_active_for_new_conversation(cfg)
    from commerce_bundle_runtime import BundleNotReady, lineage_marker_path, validate_lineage_marker

    try:
        m = validate_lineage_marker(
            conv_root,
            policy_config=cfg if out["default_active_for_new_conversations"] else None,
            require=out["default_active_for_new_conversations"],
        )
        out["cutover_marker"] = {
            "ok": m is not None,
            "version": "lineage_v2",
            "path": str(lineage_marker_path(conv_root)),
            "old_conversations": len((m or {}).get("conversation_ids", [])),
            "old_alias_lineage": len((m or {}).get("alias_lineage", {})),
        }
    except BundleNotReady as e:
        out["cutover_marker"] = {"ok": False, "error": e.code, "detail": e.detail[:120]}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def cmd_status(a) -> int:
    P, cfg_path, _ = _load(a)
    print(json.dumps(P.status(cfg_path), ensure_ascii=False, indent=1))
    return 0


def cmd_activate(a) -> int:
    P, cfg_path, (conv_root, rt) = _load(a)
    grant_p = Path(a.root_grant).resolve()
    if REPO not in grant_p.parents or not grant_p.is_file():
        return _die({"ok": False, "error": "ROOT_GRANT_UNTRUSTED"})
    want = "final_default_adoption" if a.final else "candidate_execution_grant"
    try:
        info = P.validate_grant(
            grant_p, a.expected_sha256, require_kind=want, check_sources=True
        )  # F-B3：解析 body+schema+flags+bindings
    except P.PolicyRefused as e:
        return _die({"ok": False, "error": f"GRANT_{e.code}", "detail": e.detail})
    cfg_before = _sha(cfg_path)
    cfg = P.load_policy(cfg_path)
    if cfg["activation"] == "active":
        return _die({"ok": False, "error": "ALREADY_ACTIVE: 不覆盖（recover 后再 activate）"})
    try:
        P.default_pin()
    except P.PolicyRefused as e:
        return _die({"ok": False, "error": f"DEFAULT_PIN_NOT_READY: {e.code}"})
    if not P.readonly_ready():
        return _die({"ok": False, "error": "READONLY_PROFILE_NOT_READY"})
    from commerce_bundle_runtime import BundleNotReady, lineage_marker_path, validate_lineage_marker

    try:
        validate_lineage_marker(
            conv_root, policy_config=None, require=True
        )  # revision3：active 须有受验**谱系 v2**（旧映射完整/roots/旧 conv 存在）
    except BundleNotReady as e:
        return _die({"ok": False, "error": f"CUTOVER_{e.code}", "detail": e.detail[:120]})
    marker_p = lineage_marker_path(conv_root)  # 绑定 v2 字节（v1 仅历史）

    def mutate(c):
        c["activation"] = "active"
        c["grant_kind"] = info["kind"]
        c["root_grant"] = {"path": str(grant_p.relative_to(REPO)).replace("\\", "/"), "sha256": info["sha256"]}
        c["cutover_marker"] = {
            "path": str(marker_p.relative_to(REPO)).replace("\\", "/") if REPO in marker_p.parents else str(marker_p),
            "sha256": _sha(marker_p),
        }
        c["activated_at_utc"] = _now()
        c.pop("recovered_at_utc", None)
        c.pop("recover_reason", None)
        return c

    with ConfigCas(cfg_path) as cas:  # F-B5：锁内 CAS
        res = cas.write_if(cfg_before, mutate)
    res.update({"activated": True, "grant_kind": info["kind"], "final": info["kind"] == "final"})
    print(json.dumps(res, ensure_ascii=False))
    return 0


def cmd_recover(a) -> int:
    P, cfg_path, _ = _load(a)
    if not cfg_path.is_file():
        return _die({"ok": False, "error": "CONFIG_CAS_FAILED: config missing"})
    before = _sha(cfg_path)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if cfg.get("activation") != "active":
        print(json.dumps({"ok": True, "recovered": False, "note": "already inactive; no change"}, ensure_ascii=False))
        return 0

    def mutate(c):
        c["activation"] = "inactive"
        c["recovered_at_utc"] = _now()
        c["recover_reason"] = a.reason or "candidate_qualification_failed"
        c["root_grant"] = None
        c["grant_kind"] = None
        c.pop("activated_at_utc", None)
        return c

    with ConfigCas(cfg_path) as cas:
        res = cas.write_if(before, mutate)
    res.update(
        {
            "recovered": True,
            "pins_rewritten": 0,
            "history_deleted": 0,
            "note": "仅回 inactive；不重写任何 pin/别名/历史",
        }
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="default_bundle_cutover")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("inventory")
    i.add_argument("--conversations-root", default="output/unified/conversations")
    i.add_argument("--runtime-dir", default="output/unified/_runtime")
    i.add_argument("--reinventory", action="store_true")
    i.set_defaults(fn=cmd_inventory)
    for name, fn in (("dry-run", cmd_dry_run), ("status", cmd_status)):
        s = sub.add_parser(name)
        s.add_argument("--config", default=None)
        s.add_argument("--conversations-root", default="output/unified/conversations")
        s.add_argument("--runtime-dir", default="output/unified/_runtime")
        s.set_defaults(fn=fn)
    ac = sub.add_parser("activate")
    ac.add_argument("--root-grant", required=True)
    ac.add_argument("--expected-sha256", required=True)
    ac.add_argument("--final", action="store_true", help="仅 final_default_adoption 可用")
    ac.add_argument("--config", default=None)
    ac.add_argument("--conversations-root", default="output/unified/conversations")
    ac.add_argument("--runtime-dir", default="output/unified/_runtime")
    ac.set_defaults(fn=cmd_activate)
    rc = sub.add_parser("recover")
    rc.add_argument("--config", default=None)
    rc.add_argument("--reason", default=None)
    rc.add_argument("--conversations-root", default="output/unified/conversations")
    rc.add_argument("--runtime-dir", default="output/unified/_runtime")
    rc.set_defaults(fn=cmd_recover)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
