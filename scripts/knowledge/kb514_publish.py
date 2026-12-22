"""KB514B — 新 namespace 发布/会话 pin CLI（真实参数；不接自由 SQL/任意库表）。

本批权限：--help / status / preflight / pin 子命令本地可测；任何真实 publish/smoke 需显式调用并注入真实客户端，
本批未执行（无 HTTP 权限）。import 与 --help 不连网络。

子命令：
  status      --namespace <dir> --kb-version <v>
  preflight   --namespace <dir> --kb-version <v>            （零网络；draft → 拒绝）
  publish     --namespace <dir> --kb-version <v> [--no-create] [--rf-module m]   （真实模式：构造既有有界客户端；本批禁用）
  rollback    --namespace <dir> --kb-version <v> --to-seq N --expected-current-seq N
  smoke       --namespace <dir> --kb-version <v> --question Q [--question Q ...]  （真实检索；本批禁用）
  pin-resolve --conversations-root <dir> --conversation-id conv_<32hex> [--requested legacy|kb514] [--namespace <dir> --kb-version <v>]
  pin-switch  --conversations-root <dir> --conversation-id … --to kb514 --namespace <dir> --kb-version <v> --expected-pin-sha256 <64hex> --reason "<why>"
  pin-rollback --conversations-root <dir> --conversation-id … --to-seq N --expected-current-seq N
所有子命令均不访问数据库；pin 子命令只操作指定 conversations_root 下的会话 sqlite（本批仅 Temp）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _out(obj: dict, code: int = 0) -> int:
    print(json.dumps(obj, ensure_ascii=False, indent=1))
    return code


def _refused(kind: str, e: Exception) -> int:
    return _out(
        {
            "refused": True,
            "kind": kind,
            "code": getattr(e, "code", type(e).__name__),
            "detail": str(getattr(e, "detail", ""))[:240],
        },
        2,
    )


def _legacy_pin_from_disk() -> dict:
    """LEGACY pin 的磁盘真值（不内嵌猜测）：D06 active pointer、旧 KB current、M4 index pointer。"""
    rel = json.loads((REPO / "knowledge/generated/commerce_m5/release/current.json").read_text(encoding="utf-8"))
    idx = json.loads((REPO / "knowledge/generated/m4/release/index_pointer.json").read_text(encoding="utf-8"))
    return {
        "dw": {"db": idx["d6_physical_db"], "data_version": rel["data_version"]},
        "kb": {
            "namespace": "legacy",
            "kb_version": rel["kb_version"],
            "release_seq": rel["release_seq"],
            "manifest_sha256": rel["manifest_sha256"],
        },
        "index": {"index_version": idx["index_version"], "corpus_version": idx["corpus_version"], "dataset_id": None},
    }


def _kb514_pin(namespace_dir: Path, kb_version: str) -> dict:
    """kb514 pin 从 reader 已核 released state + 固定受信权威派生（authoritative_tuple）；不内嵌猜测。"""
    import commerce_knowledge_v2 as R2

    t = R2.authoritative_tuple(namespace_dir, repo=REPO)
    return {"namespace": "kb514", "dw": dict(t["dw"]), "kb": dict(t["kb"]), "index": dict(t["index"])}


def strong_verify(namespace_dir: Path):
    """产品级强 verifier（CLI 与应用共用）：verify_pin_strong 逐项比对 DW/KB/index 并返回权威 tuple。
    selector 消费该返回值（no-op/None/缺字段 → PIN_VERIFY_FAILED）。可信边界：进程内产品函数，非外部输入。"""

    def verify(pin: dict) -> dict:
        import commerce_knowledge_v2 as R2

        return R2.verify_pin_strong(pin, namespace_dir, repo=REPO)

    return verify


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="kb514_publish", description="commerce_kb_514 namespace release/pin CLI（本批无真实发布权限）"
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    def ns(a, need_kb=True):
        a.add_argument("--namespace", required=True, help="commerce_kb_514 namespace 目录")
        if need_kb:
            a.add_argument("--kb-version", required=True)

    ns(sub.add_parser("status"))
    ns(sub.add_parser("preflight"))
    p = sub.add_parser("publish")
    ns(p)
    p.add_argument("--no-create", action="store_true")
    p.add_argument("--rf-module", default=None, help="可选：提供 make_client() 的模块（默认既有有界客户端）")
    r = sub.add_parser("rollback")
    ns(r)
    r.add_argument("--to-seq", type=int, required=True)
    r.add_argument("--expected-current-seq", type=int, required=True)
    s = sub.add_parser("smoke")
    ns(s)
    s.add_argument("--question", action="append", required=True)
    pr = sub.add_parser("pin-resolve")
    pr.add_argument("--conversations-root", required=True)
    pr.add_argument("--conversation-id", required=True)
    pr.add_argument("--requested", choices=["legacy", "kb514"])
    ns(pr, need_kb=False)
    pr.add_argument("--kb-version", default=None)
    ps = sub.add_parser("pin-switch")
    ps.add_argument("--conversations-root", required=True)
    ps.add_argument("--conversation-id", required=True)
    ps.add_argument("--to", choices=["legacy", "kb514"], required=True)
    ps.add_argument("--namespace")
    ps.add_argument("--kb-version")
    ps.add_argument("--expected-pin-sha256", required=True)
    ps.add_argument("--reason", required=True)
    pb = sub.add_parser("pin-rollback")
    pb.add_argument("--conversations-root", required=True)
    pb.add_argument("--conversation-id", required=True)
    pb.add_argument("--to-seq", type=int, required=True)
    pb.add_argument("--expected-current-seq", type=int, required=True)
    pb.add_argument("--namespace", default=None, help="若回滚目标可能为 kb514 pin，须给出以校验其仍 released")
    a = ap.parse_args(argv)

    if a.cmd in ("status", "preflight", "publish", "rollback", "smoke"):
        from commerce_knowledge_release_v2 import BundleSpec, KnowledgeReleaseV2, ReleaseRefused

        try:
            spec = BundleSpec(Path(a.namespace), a.kb_version)
            rel = KnowledgeReleaseV2(spec)
            if a.cmd == "status":
                return _out({"cmd": "status", **rel.status()})
            if a.cmd == "preflight":
                try:
                    return _out({"cmd": "preflight", **rel.preflight()})
                except ReleaseRefused as e:
                    return _refused("preflight", e)
            if a.cmd == "rollback":
                try:
                    return _out(
                        {
                            "cmd": "rollback",
                            **rel.rollback(to_release_seq=a.to_seq, expected_current_seq=a.expected_current_seq),
                        }
                    )
                except ReleaseRefused as e:
                    return _refused("rollback", e)
            if a.cmd == "smoke":
                rf = rel._rf()
                try:
                    return _out({"cmd": "smoke", **rel.smoke(a.question)})
                except Exception as e:
                    return _refused("smoke", e)
            # publish：真实模式——本批无权限，显式要求调用方确认
            return _out(
                {
                    "refused": True,
                    "kind": "publish",
                    "code": "PUBLISH_NOT_AUTHORIZED_IN_THIS_BATCH",
                    "detail": "真实发布需 root 另行授权并注入真实客户端；本 CLI 仅在授权后以显式调用执行",
                },
                3,
            )
        except Exception as e:
            return _refused(a.cmd, e)

    # ---- pin 子命令（只操作指定 conversations_root 下的会话 sqlite；本批仅 Temp）----
    from knowledge_bundle_selector import (
        legacy_pin,
        resolve_bundle_pin,
        rollback_bundle_pin,
        switch_bundle_pin,
    )

    try:
        if a.cmd == "pin-resolve":
            legacy = _legacy_pin_from_disk()
            if a.requested == "kb514":
                return _out(
                    {
                        "refused": True,
                        "kind": "pin-resolve",
                        "code": "KB514_FIRST_PIN_REQUIRES_PIN_SWITCH",
                        "detail": "首 pin 请用 pin-switch --to kb514（携完整校验）",
                    },
                    2,
                )
            return _out(
                {
                    "cmd": "pin-resolve",
                    **resolve_bundle_pin(a.conversation_id, a.conversations_root, requested=a.requested, legacy=legacy),
                }
            )
        if a.cmd == "pin-switch":
            if a.to == "kb514":
                if not a.namespace or not a.kb_version:
                    return _out(
                        {
                            "refused": True,
                            "kind": "pin-switch",
                            "code": "ARGS_REQUIRED",
                            "detail": "--to kb514 需 --namespace 与 --kb-version",
                        },
                        2,
                    )
                nd = Path(a.namespace)
                pin = _kb514_pin(nd, a.kb_version)
                verify = strong_verify(nd)
            else:
                pin = legacy_pin(**_legacy_pin_from_disk())
                verify = None
            return _out(
                {
                    "cmd": "pin-switch",
                    **switch_bundle_pin(
                        a.conversation_id,
                        a.conversations_root,
                        pin,
                        expected_pin_sha256=a.expected_pin_sha256,
                        reason=a.reason,
                        verify=verify,
                    ),
                }
            )
        if a.cmd == "pin-rollback":
            verify = strong_verify(Path(a.namespace)) if a.namespace else None
            return _out(
                {
                    "cmd": "pin-rollback",
                    **rollback_bundle_pin(
                        a.conversation_id,
                        a.conversations_root,
                        to_seq=a.to_seq,
                        expected_current_seq=a.expected_current_seq,
                        verify=verify,
                    ),
                }
            )
    except Exception as e:
        return _refused(a.cmd, e)
    return 1


if __name__ == "__main__":
    sys.exit(main())
