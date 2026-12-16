# -*- coding: utf-8 -*-
"""MC-07F 默认 bundle cutover 操作 CLI（所有权：ops/unified/default_bundle_cutover.py；新文件）。

子命令（全部仅本项目开发进程/目录；不碰 8772/Mihomo/Clash/DNS/系统代理/生产机）：
  inventory  --conversations-root --runtime-dir
      服务**停写时**盘点实际选中 roots（aliases / 会话目录 / turns/bundle/history 行数 / 文件 SHA 汇总），
      写稳定 cutover marker：<runtime-dir>/default_bundle_cutover.json（含 conversation_ids + alias_conversation_ids）。
      旧会话（有 pin 或无 pin）恒保留原 tuple：marker 内的 conv 在新默认下走 legacy 首 pin（不迁 514）。
  dry-run    [--config PATH]              解析政策/tuple/readonly/marker 并打印将发生的行为（零写入）。
  status     [--config PATH]              真实状态（registered20 / candidate 资格 / 最终 root 激活 分开）。
  activate   --root-grant PATH --expected-sha256 SHA [--config PATH]
      最终激活（由 root 执行）：校验 root grant 文件字节 == expected；校验 MC-07E 最终 adoption 与 ADOPTED tuple 字节未漂移；
      校验默认 tuple 可构造且 verify_pin_strong 通过、readonly f92 ready；**CAS** 写 config（activation inactive→active，
      附 root_grant path+sha、cutover_marker 路径+sha、activated_at）；config 已 active 且 grant 不同 → 拒（不覆盖）。
  recover    --config PATH [--reason TEXT]
      恢复：activation active→inactive（CAS on expected current sha）；**不批量重写/删除任何 pin、历史、别名**；
      仅影响无 pin 的新会话回到今日 legacy 行为。用于候选资格失败回退。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ro(db: Path):
    return sqlite3.connect(f"file:{db}?mode=ro", uri=True)


def cmd_inventory(a) -> int:
    conv_root, rt = Path(a.conversations_root).resolve(), Path(a.runtime_dir).resolve()
    alias_db = rt / "unified_thread_alias.sqlite"
    marker_p = rt / "default_bundle_cutover.json"
    pid = REPO / "ops/unified/.unified_8774.pid"
    if pid.exists():
        try:
            body = json.loads(pid.read_text(encoding="utf-8"))
            if body.get("pid") and os.path.exists(f"/proc/{body['pid']}") if os.name == "posix" else body.get("pid"):
                # Windows: 无法便携判定进程存活；以端口占用为停写判据
                pass
        except ValueError:
            pass
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", 8774)) == 0:
            print(json.dumps({"ok": False, "error": "SERVICE_RUNNING: 8774 listening; inventory 须在服务停写时执行（不杀进程；请先停止本项目服务）"}, ensure_ascii=False))
            return 2
    convs, alias_convs = [], []
    files_sum = []
    for d in sorted(conv_root.glob("conv_*")):
        t = d / "_system" / "unified_turns.sqlite"
        rec = {"conversation_dir": d.name, "turns_db_exists": t.exists(), "turns_count": 0, "bundle_record_count": 0, "history_count": 0}
        if t.exists():
            c = _ro(t)
            tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "unified_turns" in tabs:
                rec["turns_count"] = c.execute("SELECT COUNT(*) FROM unified_turns").fetchone()[0]
            if "conversation_bundle" in tabs:
                rec["bundle_record_count"] = c.execute("SELECT COUNT(*) FROM conversation_bundle").fetchone()[0]
            if "conversation_bundle_history" in tabs:
                rec["history_count"] = c.execute("SELECT COUNT(*) FROM conversation_bundle_history").fetchone()[0]
            c.close()
        for p in sorted(d.rglob("*")):
            if p.is_file():
                files_sum.append(_sha(p))
        rec["files_sha256_sum"] = hashlib.sha256("".join(files_sum).encode()).hexdigest()[-16:]
        convs.append(rec)
    if alias_db.exists():
        c = _ro(alias_db)
        alias_convs = sorted(r[0] for r in c.execute("SELECT conversation_id FROM thread_alias"))
        c.close()
    marker = {"marker_version": "default-bundle-cutover-v1", "created_at_utc": _now(), "conversations_root": str(conv_root), "runtime_dir": str(rt),
              "alias_db_sha256": _sha(alias_db) if alias_db.exists() else None,
              "conversation_ids": [r["conversation_dir"] for r in convs], "alias_conversation_ids": alias_convs,
              "conversations": convs, "turns_total": sum(r["turns_count"] for r in convs), "bundle_records_total": sum(r["bundle_record_count"] for r in convs),
              "note": "cutover 前已存在的全部会话（有/无 pin）恒保留原完整 tuple；absence-of-pin 不是新会话证据；不删改 aliases/turns/events"}
    marker_p.parent.mkdir(parents=True, exist_ok=True)
    marker_p.write_text(json.dumps(marker, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": True, "marker": str(marker_p), "marker_sha256": _sha(marker_p), "conversations": len(convs), "aliases": len(alias_convs), "turns_total": marker["turns_total"]}, ensure_ascii=False))
    return 0


def cmd_dry_run(a) -> int:
    import commerce_default_bundle_policy as P
    cfg = P.load_policy(Path(a.config) if a.config else None)
    out = {"config": cfg["_config_path"], "config_sha256": cfg["_config_sha256"], "activation_flag": cfg["activation"]}
    try:
        pin = P.default_pin(); out["default_tuple_ok"] = True; out["default_pin"] = {"dw": pin["dw"]["data_version"][:16], "kb": pin["kb"]["kb_version"], "kb_manifest": pin["kb"]["manifest_sha256"][:16]}
    except P.PolicyRefused as e:
        out["default_tuple_ok"] = False; out["default_tuple_error"] = f"{e.code}: {e.detail}"
    out["readonly_ready"] = P.readonly_ready()
    out["default_active_for_new_conversations"] = P.default_active_for_new_conversation(cfg)
    conv_root, rt = Path(a.conversations_root).resolve(), Path(a.runtime_dir).resolve()
    mp = rt / "default_bundle_cutover.json"
    out["cutover_marker"] = {"exists": mp.is_file(), "sha256": _sha(mp) if mp.is_file() else None,
                             "old_conversations": len(json.loads(mp.read_text(encoding="utf-8")).get("conversation_ids", [])) if mp.is_file() else 0}
    out["behavior"] = ("new conversations (no pin, not in marker) → kb514 first pin; old conversations in marker → legacy first pin (原 tuple)" if out["default_active_for_new_conversations"]
                       else "policy inactive → new conversations legacy_unpersisted (今日行为)")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def cmd_status(a) -> int:
    import commerce_default_bundle_policy as P
    print(json.dumps(P.status(), ensure_ascii=False, indent=1))
    return 0


def _cas_write_config(path: Path, expected_sha: str, mutate) -> dict:
    cur = _sha(path)
    if cur != expected_sha:
        raise SystemExit(json.dumps({"ok": False, "error": f"CONFIG_CAS_FAILED: current {cur[:12]} != expected {expected_sha[:12]}"}, ensure_ascii=False))
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg = mutate(cfg)
    cfg.pop("_config_path", None); cfg.pop("_config_sha256", None)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return {"ok": True, "config": str(path), "new_sha256": _sha(path)}


def cmd_activate(a) -> int:
    import commerce_default_bundle_policy as P
    grant = Path(a.root_grant).resolve()
    if REPO not in grant.parents or not grant.is_file():
        raise SystemExit(json.dumps({"ok": False, "error": "ROOT_GRANT_UNTRUSTED"}, ensure_ascii=False))
    if _sha(grant) != a.expected_sha256:
        raise SystemExit(json.dumps({"ok": False, "error": f"ROOT_GRANT_SHA_MISMATCH: {_sha(grant)[:16]} != {a.expected_sha256[:16]}"}, ensure_ascii=False))
    cfg_path = Path(a.config).resolve() if a.config else P.DEFAULT_CONFIG
    cfg_before = _sha(cfg_path)
    cfg = P.load_policy(cfg_path)                                 # schema/semantics/adopted ref 全核
    if cfg["activation"] == "active":
        raise SystemExit(json.dumps({"ok": False, "error": "ALREADY_ACTIVE: 不覆盖（recover 后再 activate）"}, ensure_ascii=False))
    try:
        pin = P.default_pin()                                      # tuple 构造 + verify_pin_strong + ADOPTED 逐项
    except P.PolicyRefused as e:
        raise SystemExit(json.dumps({"ok": False, "error": f"DEFAULT_PIN_NOT_READY: {e.code}: {e.detail}"}, ensure_ascii=False))
    if not P.readonly_ready():
        raise SystemExit(json.dumps({"ok": False, "error": "READONLY_PROFILE_NOT_READY"}, ensure_ascii=False))
    marker = Path(a.conversations_root).resolve().parent / "_runtime" / "default_bundle_cutover.json" if a.conversations_root else (REPO / "output/unified/_runtime/default_bundle_cutover.json")
    if not marker.is_file():
        raise SystemExit(json.dumps({"ok": False, "error": "CUTOVER_MARKER_MISSING: 先在停写时 inventory"}, ensure_ascii=False))
    def mutate(c):
        c["activation"] = "active"
        c["root_grant"] = {"path": str(grant.relative_to(REPO)).replace("\\", "/"), "sha256": a.expected_sha256}
        c["cutover_marker"] = {"path": str(marker.relative_to(REPO)).replace("\\", "/"), "sha256": _sha(marker)}
        c["activated_at_utc"] = _now()
        return c
    res = _cas_write_config(cfg_path, cfg_before, mutate)
    res.update({"activated": True, "dw": pin["dw"]["data_version"][:16], "kb": pin["kb"]["kb_version"], "root_grant_sha256": a.expected_sha256[:16]})
    print(json.dumps(res, ensure_ascii=False))
    return 0


def cmd_recover(a) -> int:
    import commerce_default_bundle_policy as P
    cfg_path = Path(a.config).resolve() if a.config else P.DEFAULT_CONFIG
    before = _sha(cfg_path)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if cfg.get("activation") != "active":
        print(json.dumps({"ok": True, "recovered": False, "note": "already inactive; no change"}, ensure_ascii=False)); return 0
    def mutate(c):
        c["activation"] = "inactive"; c["recovered_at_utc"] = _now(); c["recover_reason"] = a.reason or "candidate_qualification_failed"
        c.pop("root_grant", None); c["root_grant"] = None; c.pop("activated_at_utc", None)
        return c
    res = _cas_write_config(cfg_path, before, mutate)
    res.update({"recovered": True, "pins_rewritten": 0, "history_deleted": 0, "note": "仅回 inactive；不重写任何 pin/别名/历史"})
    print(json.dumps(res, ensure_ascii=False))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="default_bundle_cutover")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("inventory"); i.add_argument("--conversations-root", default="output/unified/conversations"); i.add_argument("--runtime-dir", default="output/unified/_runtime"); i.set_defaults(fn=cmd_inventory)
    for name, fn in (("dry-run", cmd_dry_run), ("status", cmd_status)):
        s = sub.add_parser(name); s.add_argument("--config", default=None); s.add_argument("--conversations-root", default="output/unified/conversations"); s.add_argument("--runtime-dir", default="output/unified/_runtime"); s.set_defaults(fn=fn)
    ac = sub.add_parser("activate"); ac.add_argument("--root-grant", required=True); ac.add_argument("--expected-sha256", required=True); ac.add_argument("--config", default=None); ac.add_argument("--conversations-root", default="output/unified/conversations"); ac.set_defaults(fn=cmd_activate)
    rc = sub.add_parser("recover"); rc.add_argument("--config", default=None); rc.add_argument("--reason", default=None); rc.set_defaults(fn=cmd_recover)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
