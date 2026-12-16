# -*- coding: utf-8 -*-
"""M4 自有 corpus 发布状态（03/04/05 读者协议 + operator 写侧；不动 D6 release）。

镜像 etl/d06_release.py 的 fail-closed 语义（temp+os.replace 原子写；损坏/半切换/矛盾拒绝），
但状态目录独立：knowledge/generated/m4/release/（M4 自有失效域，与 D6 gate 无共享文件）。

三件套（corpus 侧；index 侧 04 另建同构文件）：
- corpus_gate.json    {gate_state, bound_release_seq, bound_manifest_sha256, d6_data_version, updated_at, reason}
- corpus_pointer.json {pointer_version, release_seq(单调永不复用), kind, corpus_version, d6_data_version,
                       d6_physical_db, manifest_sha256, expected_counts{...}, released_at, journal}
- corpus_journal.json {state(idle|switching|released|rolled_back|failed), started_at, updated_at, steps[]}

读者协议（固定序）：gate → journal → pointer + 绑定互核 + D6 前后快照；
- gate≠open / journal≠released / 绑定不符 / 文件损坏 → 拒（fail-closed，禁止降级输出）。
- release_seq 进 pointer 字节 ⇒ before/after sha 相等 ⇔ 同一发布（ABA 防线）；回滚发新 seq tombstone。
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RELEASE_DIR = REPO / "knowledge/generated/m4/release"

GATE_F = "corpus_gate.json"
POINTER_F = "corpus_pointer.json"
JOURNAL_F = "corpus_journal.json"

POINTER_VERSION = "m4-corpus-pointer-v1"


class ReleaseRefused(Exception):
    """M4 corpus 发布态拒绝（fail-closed；code + detail）。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _sha_obj(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     default=str).encode("utf-8")).hexdigest()


def atomic_write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReleaseRefused("RELEASE_FILE_MISSING", path.name) from None
    except Exception as e:
        raise ReleaseRefused("RELEASE_FILE_CORRUPT", f"{path.name}:{type(e).__name__}") from None


# ---------------------------------------------------------------- 读侧（读者协议）


def read_corpus_state(release_dir: Path | None = None) -> dict:
    """固定序读 gate→journal→pointer + 绑定互核；任一损坏/矛盾即抛 ReleaseRefused。"""
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    gate = _read_json(rd / GATE_F)
    journal = _read_json(rd / JOURNAL_F)
    pointer = _read_json(rd / POINTER_F)
    if gate.get("gate_state") not in ("open", "closed"):
        raise ReleaseRefused("GATE_STATE_INVALID", str(gate.get("gate_state")))
    if pointer.get("kind") != "corpus":
        raise ReleaseRefused("POINTER_KIND_INVALID", str(pointer.get("kind")))
    if pointer.get("pointer_version") != POINTER_VERSION:
        raise ReleaseRefused("POINTER_VERSION_INVALID", str(pointer.get("pointer_version")))
    seq_p = pointer.get("release_seq")
    if not isinstance(seq_p, int) or seq_p < 1:
        raise ReleaseRefused("POINTER_SEQ_INVALID", str(seq_p))
    # 绑定互核：半旧半新（gate 与 pointer 不同步）→ 拒
    if gate.get("gate_state") == "open":
        if gate.get("bound_release_seq") != seq_p:
            raise ReleaseRefused("M4_MIXED_STATE",
                                 f"gate.bound_release_seq={gate.get('bound_release_seq')} "
                                 f"pointer.release_seq={seq_p}")
        if gate.get("bound_manifest_sha256") != pointer.get("manifest_sha256"):
            raise ReleaseRefused("M4_MIXED_STATE", "gate.bound_manifest != pointer.manifest_sha256")
    if gate.get("gate_state") == "open" and gate.get("d6_data_version") != pointer.get("d6_data_version"):
        raise ReleaseRefused("M4_MIXED_STATE", "gate.d6_dv != pointer.d6_dv")
    return {"release_dir": str(rd), "gate": gate, "journal": journal, "pointer": pointer,
            "sha": {GATE_F: _sha_obj(gate), JOURNAL_F: _sha_obj(journal),
                    POINTER_F: _sha_obj(pointer)}}


def corpus_snapshot(release_dir: Path | None = None) -> dict:
    st = read_corpus_state(release_dir)
    return {"gate_sha256": st["sha"][GATE_F], "journal_sha256": st["sha"][JOURNAL_F],
            "pointer_sha256": st["sha"][POINTER_F],
            "release_seq": st["pointer"]["release_seq"],
            "corpus_version": st["pointer"].get("corpus_version"),
            "d6_data_version": st["pointer"].get("d6_data_version")}


def assert_corpus_readable(release_dir: Path | None = None,
                           d6_snapshot: dict | None = None) -> dict:
    """读者入口：gate=open ∧ journal=released ∧ 绑定互核 ∧ D6 可查询一致。

    d6_snapshot=None 时实时取 D6 断言（import doris_client.assert_queryable）；
    测试可注入固定快照（离线单测），生产路径绝不绕过。
    """
    st = read_corpus_state(release_dir)
    gate, journal, pointer = st["gate"], st["journal"], st["pointer"]
    if gate.get("gate_state") != "open":
        raise ReleaseRefused("GATE_NOT_OPEN", str(gate.get("gate_state")))
    if journal.get("state") not in ("released", "rolled_back"):
        raise ReleaseRefused("JOURNAL_NOT_CLOSED", str(journal.get("state")))
    if pointer.get("state") == "empty":
        raise ReleaseRefused("POINTER_TOMBSTONE", f"seq={pointer.get('release_seq')}")
    if d6_snapshot is None:
        import sys
        sys.path.insert(0, str(REPO / "services"))
        from doris_client import assert_queryable  # noqa: E402
        snap = assert_queryable()
        d6_snapshot = {"active_data_version": snap.active_data_version,
                       "physical_db": snap.physical_db}
    if pointer.get("d6_data_version") != d6_snapshot.get("active_data_version"):
        raise ReleaseRefused("D6_DV_MISMATCH",
                             f"pointer={pointer.get('d6_data_version')} "
                             f"d6={d6_snapshot.get('active_data_version')}")
    if pointer.get("d6_physical_db") != d6_snapshot.get("physical_db"):
        raise ReleaseRefused("D6_DB_MISMATCH",
                             f"pointer={pointer.get('d6_physical_db')} "
                             f"d6={d6_snapshot.get('physical_db')}")
    out = corpus_snapshot(release_dir)
    out["manifest_sha256"] = pointer.get("manifest_sha256")
    out["expected_counts"] = pointer.get("expected_counts")
    return out


def before_after_drift(before: dict, after: dict) -> None:
    """查询前后 corpus 发布态必须全等；否则抛 ReleaseRefused（结果丢弃语义由调用方执行）。"""
    for k in ("gate_sha256", "journal_sha256", "pointer_sha256", "release_seq"):
        if before.get(k) != after.get(k):
            raise ReleaseRefused("M4_STATE_DRIFT",
                                 f"{k}: {before.get(k)} != {after.get(k)}")


# ---------------------------------------------------------------- 写侧（operator 专用；03/04 装载脚本调用）


def gate_write(state: str, *, reason: str, release_dir: Path | None = None,
               bound_release_seq=None, bound_manifest_sha256=None,
               d6_data_version=None) -> dict:
    if state not in ("open", "closed"):
        raise ReleaseRefused("GATE_STATE_INVALID", state)
    gate = {"gate_state": state, "bound_release_seq": bound_release_seq,
            "bound_manifest_sha256": bound_manifest_sha256,
            "d6_data_version": d6_data_version, "reason": reason,
            "updated_at": _now_iso()}
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    atomic_write_json(rd / GATE_F, gate)
    return gate


def journal_write(state: str, *, release_dir: Path | None = None, steps: list | None = None,
                  extra: dict | None = None) -> dict:
    if state not in ("idle", "switching", "released", "rolled_back", "failed"):
        raise ReleaseRefused("JOURNAL_STATE_INVALID", state)
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    prev = {}
    jp = rd / JOURNAL_F
    if jp.exists():
        try:
            prev = json.loads(jp.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    jr = {"state": state, "started_at": prev.get("started_at") or _now_iso(),
          "updated_at": _now_iso(), "steps": steps if steps is not None else prev.get("steps", [])}
    if extra:
        jr.update(extra)
    atomic_write_json(jp, jr)
    return jr


def pointer_write(*, release_seq: int, corpus_version: str, d6_data_version: str,
                  d6_physical_db: str, manifest_sha256: str, expected_counts: dict,
                  released_at: str, tombstone: bool = False,
                  release_dir: Path | None = None) -> dict:
    if not isinstance(release_seq, int) or release_seq < 1:
        raise ReleaseRefused("POINTER_SEQ_INVALID", str(release_seq))
    pointer = {"pointer_version": POINTER_VERSION, "release_seq": release_seq,
               "kind": "corpus", "state": "empty" if tombstone else "released",
               "corpus_version": corpus_version, "d6_data_version": d6_data_version,
               "d6_physical_db": d6_physical_db, "manifest_sha256": manifest_sha256,
               "expected_counts": expected_counts, "released_at": released_at,
               "journal": JOURNAL_F}
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    atomic_write_json(rd / POINTER_F, pointer)
    return pointer


def read_pointer_seq(release_dir: Path | None = None) -> int:
    """当前 pointer.release_seq（无 pointer=0）；发布序号单调约束用。"""
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    p = rd / POINTER_F
    if not p.exists():
        return 0
    pointer = _read_json(p)
    seq = pointer.get("release_seq")
    if not isinstance(seq, int) or seq < 1:
        raise ReleaseRefused("POINTER_SEQ_INVALID", str(seq))
    return seq


def enforce_seq_monotonic(new_seq: int, release_dir: Path | None = None) -> None:
    cur = read_pointer_seq(release_dir)
    if new_seq <= cur:
        raise ReleaseRefused("SEQ_NOT_MONOTONIC",
                             f"new={new_seq} current={cur}（发布序号单调增加，世代/seq 不复用）")
