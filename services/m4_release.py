# -*- coding: utf-8 -*-
"""M4 自有 corpus/index 发布状态（03/04/05 读者协议 + operator 写侧；不动 D6 release）。

v2（M4-04 所有权升级；v1 原字节已归档 docs/implementation/M4-04/superseded_M4-03/ 并逐件校 SHA）：
- NB02 收口：读侧实读归档 manifest 字节，实算 SHA256 与 pointer.manifest_sha256 核对；
  归档文件名前缀必须等于 pointer.corpus_version[:8]；归档内 corpus_version 与 pointer 互核；
  identity 内容 hash 自证 == corpus_version；missing/corrupt/drift/路径形态非法一律 ReleaseRefused
  （文件名仅由 hex 前缀构造 + 正则白名单，拒绝任何路径形态逃逸）。
- NB03 收口：gate 若携带 bound_corpus_version 则必须等于 pointer.corpus_version（M4_MIXED_STATE）；
  同时经 NB02 链（pointer.manifest_sha256→归档字节→corpus_version）实现 pointer 单点漂移必拒。
  03 已发布的 corpus_gate.json 不含该字段 → 读侧按存在才校验（向后兼容，如实记录）；
  04 起新发布的 gate 一律携带 bound_corpus_version。
- 新增 index 侧同构状态机（index_pointer/index_gate/index_journal；kind="index"），
  binding manifest（后生成 ID 绑定）由 04 建库脚本写、经 pointer.binding_sha256 引用，
  不进入建库前 content identity。

镜像 etl/d06_release.py 的 fail-closed 语义（temp+os.replace 原子写；损坏/半切换/矛盾拒绝），
状态目录独立：knowledge/generated/m4/release/（M4 自有失效域，与 D6 gate 无共享文件）。
release_seq 单调永不复用；回滚发新 seq tombstone（ABA 防线）。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RELEASE_DIR = REPO / "knowledge/generated/m4/release"

KINDS = ("corpus", "index")
_FILES = {
    "corpus": {"gate": "corpus_gate.json", "pointer": "corpus_pointer.json",
                "journal": "corpus_journal.json", "archive_prefix": "corpus"},
    "index": {"gate": "index_gate.json", "pointer": "index_pointer.json",
               "journal": "index_journal.json", "archive_prefix": "index"},
}
POINTER_VERSION = "m4-release-pointer-v1"
# 03 已发布的 corpus pointer 使用 m4-corpus-pointer-v1（读侧兼容，两种版本串均合法）
POINTER_VERSIONS_OK = {"m4-corpus-pointer-v1", "m4-release-pointer-v1"}

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_ARCHIVE_NAME_RE = re.compile(r"^[a-z]+__[0-9a-f]{8}\.json$")


class ReleaseRefused(Exception):
    """M4 发布态拒绝（fail-closed；code + detail）。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _sha_obj(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     default=str).encode("utf-8")).hexdigest()


def canonical_content_sha256(obj) -> str:
    """与 scripts/data_collection/m4_corpus_common.canonical_json 完全一致的规范序列化 hash。"""
    body = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      default=str).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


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


def _files_of(kind: str) -> dict:
    if kind not in KINDS:
        raise ReleaseRefused("RELEASE_KIND_INVALID", kind)
    return _FILES[kind]


# ---------------------------------------------------------------- NB02：归档 manifest 自证


def verify_archived_manifest(pointer: dict, release_dir: Path, kind: str = "corpus") -> dict:
    """实读归档 manifest 字节并全链自证（NB02/NB03）：
    ①pointer.manifest_sha256 / corpus_version 均为 64hex；
    ②文件名 = {kind}__{corpus_version[:8]}.json（正则白名单 + 目录逃逸防御）——
      文件名前缀与 corpus_version 前缀强绑定（NB02 要求）；
    ③实算文件字节 SHA256 == pointer.manifest_sha256（归档内容漂移必拒）；
    ④归档内 corpus_version == pointer.corpus_version；
    ⑤归档 identity 内容 hash 自证 == corpus_version（identity 任何改动 ⇒ hash 变 ⇒ 拒）。
    任一不过 → ReleaseRefused（fail-closed）。pointer.corpus_version 单点漂移会同时破坏
    ②④⑤ ⇒ 必拒（NB03）。"""
    fs = _files_of(kind)
    sha_p = pointer.get("manifest_sha256") or ""
    if not _HEX64_RE.match(sha_p):
        raise ReleaseRefused("POINTER_MANIFEST_SHA_INVALID", str(sha_p)[:12] + "…")
    cv_p = pointer.get("corpus_version") or ""
    if not _HEX64_RE.match(cv_p):
        raise ReleaseRefused("POINTER_CORPUS_VERSION_INVALID", str(cv_p)[:12] + "…")
    # 版本-文件名绑定：corpus 用 corpus_version；index 用 index_version（identity 内容 hash）
    name_ver = cv_p if kind == "corpus" else (pointer.get("index_version") or "")
    if not _HEX64_RE.match(name_ver):
        raise ReleaseRefused("POINTER_INDEX_VERSION_INVALID", str(name_ver)[:12] + "…")
    name = f"{fs['archive_prefix']}__{name_ver[:8]}.json"
    if not _ARCHIVE_NAME_RE.match(name):
        raise ReleaseRefused("ARCHIVE_NAME_INVALID", name)
    arch_dir = (Path(release_dir) / "manifests").resolve()
    arch_p = (arch_dir / name).resolve()
    if arch_p.parent != arch_dir:
        raise ReleaseRefused("ARCHIVE_PATH_ESCAPE", name)
    if not arch_p.exists():
        raise ReleaseRefused("ARCHIVE_MANIFEST_MISSING", name)
    import hashlib
    got = hashlib.sha256(arch_p.read_bytes()).hexdigest()
    if got != sha_p:
        raise ReleaseRefused("ARCHIVE_MANIFEST_DRIFT",
                             f"archived_sha={got[:12]}… pointer={sha_p[:12]}…")
    archived = _read_json(arch_p)
    identity = archived.get("identity")
    if not isinstance(identity, dict):
        raise ReleaseRefused("ARCHIVE_IDENTITY_MISSING", name)
    recomputed = canonical_content_sha256(identity)
    if kind == "corpus":
        if archived.get("corpus_version") != cv_p:
            raise ReleaseRefused("M4_CORPUS_VERSION_DRIFT",
                                 f"archived={str(archived.get('corpus_version'))[:12]}… "
                                 f"pointer={cv_p[:12]}…")
        if recomputed != cv_p:
            raise ReleaseRefused("ARCHIVE_IDENTITY_HASH_MISMATCH",
                                 f"identity_sha={recomputed[:12]}… corpus_version={cv_p[:12]}…")
    else:
        # index manifest：identity 内容 hash == index_version；identity 内 corpus_version == pointer
        if archived.get("index_version") != name_ver or recomputed != name_ver:
            raise ReleaseRefused("ARCHIVE_IDENTITY_HASH_MISMATCH",
                                 f"identity_sha={recomputed[:12]}… index_version={name_ver[:12]}…")
        if identity.get("corpus_version") != cv_p:
            raise ReleaseRefused("M4_CORPUS_VERSION_DRIFT",
                                 f"index_identity.corpus_version="
                                 f"{str(identity.get('corpus_version'))[:12]}… pointer={cv_p[:12]}…")
    return {"archive_path": str(arch_p), "archive_sha256": got, "corpus_version": cv_p,
             "version": name_ver, "identity_keys": sorted(identity.keys())}


# ---------------------------------------------------------------- 读侧（读者协议）


def read_release_state(kind: str = "corpus", release_dir: Path | None = None) -> dict:
    """固定序读 gate→journal→pointer + 绑定互核 + 归档自证；任一损坏/矛盾即抛 ReleaseRefused。"""
    fs = _files_of(kind)
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    gate = _read_json(rd / fs["gate"])
    journal = _read_json(rd / fs["journal"])
    pointer = _read_json(rd / fs["pointer"])
    if gate.get("gate_state") not in ("open", "closed"):
        raise ReleaseRefused("GATE_STATE_INVALID", str(gate.get("gate_state")))
    if pointer.get("kind") != kind:
        raise ReleaseRefused("POINTER_KIND_INVALID", str(pointer.get("kind")))
    if pointer.get("pointer_version") not in POINTER_VERSIONS_OK:
        raise ReleaseRefused("POINTER_VERSION_INVALID", str(pointer.get("pointer_version")))
    seq_p = pointer.get("release_seq")
    if not isinstance(seq_p, int) or seq_p < 1:
        raise ReleaseRefused("POINTER_SEQ_INVALID", str(seq_p))
    # NB03：gate 显式绑定 corpus_version 时必须与 pointer 一致（03 旧 gate 无此字段 → 经归档链自证）
    gcv = gate.get("bound_corpus_version")
    if gcv is not None and gcv != pointer.get("corpus_version"):
        raise ReleaseRefused("M4_MIXED_STATE",
                             f"gate.bound_corpus_version={str(gcv)[:12]}… "
                             f"pointer.corpus_version={str(pointer.get('corpus_version'))[:12]}…")
    # 绑定互核：半旧半新（gate 与 pointer 不同步）→ 拒
    if gate.get("gate_state") == "open":
        if gate.get("bound_release_seq") != seq_p:
            raise ReleaseRefused("M4_MIXED_STATE",
                                 f"gate.bound_release_seq={gate.get('bound_release_seq')} "
                                 f"pointer.release_seq={seq_p}")
        if gate.get("bound_manifest_sha256") != pointer.get("manifest_sha256"):
            raise ReleaseRefused("M4_MIXED_STATE", "gate.bound_manifest != pointer.manifest_sha256")
        if gate.get("d6_data_version") != pointer.get("d6_data_version"):
            raise ReleaseRefused("M4_MIXED_STATE", "gate.d6_dv != pointer.d6_dv")
    # NB02/NB03：归档 manifest 字节级自证（pointer 单点漂移必拒）
    verify_archived_manifest(pointer, rd, kind)
    return {"release_dir": str(rd), "kind": kind, "gate": gate, "journal": journal,
            "pointer": pointer,
            "sha": {fs["gate"]: _sha_obj(gate), fs["journal"]: _sha_obj(journal),
                    fs["pointer"]: _sha_obj(pointer)}}


# ---- 兼容 API（03 既有调用面；corpus 语义不变，仅增强归档自证） ----


def read_corpus_state(release_dir: Path | None = None) -> dict:
    st = read_release_state("corpus", release_dir)
    st.pop("kind", None)
    return st


def corpus_snapshot(release_dir: Path | None = None) -> dict:
    st = read_corpus_state(release_dir)
    return {"gate_sha256": st["sha"]["corpus_gate.json"],
            "journal_sha256": st["sha"]["corpus_journal.json"],
            "pointer_sha256": st["sha"]["corpus_pointer.json"],
            "release_seq": st["pointer"]["release_seq"],
            "corpus_version": st["pointer"].get("corpus_version"),
            "d6_data_version": st["pointer"].get("d6_data_version")}


def index_snapshot(release_dir: Path | None = None) -> dict:
    st = read_release_state("index", release_dir)
    fs = _FILES["index"]
    return {"gate_sha256": st["sha"][fs["gate"]],
            "journal_sha256": st["sha"][fs["journal"]],
            "pointer_sha256": st["sha"][fs["pointer"]],
            "release_seq": st["pointer"]["release_seq"],
            "index_version": st["pointer"].get("index_version"),
            "corpus_version": st["pointer"].get("corpus_version"),
            "binding_sha256": st["pointer"].get("binding_sha256"),
            "d6_data_version": st["pointer"].get("d6_data_version")}


def assert_corpus_readable(release_dir: Path | None = None,
                           d6_snapshot: dict | None = None) -> dict:
    """读者入口：gate=open ∧ journal=released ∧ 绑定互核 ∧ 归档自证 ∧ D6 可查询一致。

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


def assert_index_readable(release_dir: Path | None = None,
                          d6_snapshot: dict | None = None) -> dict:
    """index 读者入口（04/05）：gate=open ∧ journal=released ∧ 绑定互核 ∧ 归档自证 ∧ D6 一致。"""
    st = read_release_state("index", release_dir)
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
    out = index_snapshot(release_dir)
    out["manifest_sha256"] = pointer.get("manifest_sha256")
    out["expected_counts"] = pointer.get("expected_counts")
    return out


def before_after_drift(before: dict, after: dict) -> None:
    """查询前后发布态必须全等；否则抛 ReleaseRefused（结果丢弃语义由调用方执行）。"""
    for k in ("gate_sha256", "journal_sha256", "pointer_sha256", "release_seq"):
        if before.get(k) != after.get(k):
            raise ReleaseRefused("M4_STATE_DRIFT",
                                 f"{k}: {before.get(k)} != {after.get(k)}")


# ---------------------------------------------------------------- 写侧（operator 专用）


def gate_write(state: str, *, reason: str, release_dir: Path | None = None,
               kind: str = "corpus", bound_release_seq=None, bound_manifest_sha256=None,
               bound_corpus_version=None, d6_data_version=None) -> dict:
    if state not in ("open", "closed"):
        raise ReleaseRefused("GATE_STATE_INVALID", state)
    gate = {"gate_state": state, "bound_release_seq": bound_release_seq,
            "bound_manifest_sha256": bound_manifest_sha256,
            "bound_corpus_version": bound_corpus_version,
            "d6_data_version": d6_data_version, "reason": reason,
            "updated_at": _now_iso()}
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    atomic_write_json(rd / _files_of(kind)["gate"], gate)
    return gate


def journal_write(state: str, *, release_dir: Path | None = None, kind: str = "corpus",
                  steps: list | None = None, extra: dict | None = None) -> dict:
    if state not in ("idle", "switching", "released", "rolled_back", "failed"):
        raise ReleaseRefused("JOURNAL_STATE_INVALID", state)
    fs = _files_of(kind)
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    prev = {}
    jp = rd / fs["journal"]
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


def pointer_write(*, release_seq: int, d6_data_version: str, d6_physical_db: str,
                  manifest_sha256: str, expected_counts: dict, released_at: str,
                  kind: str = "corpus", corpus_version: str | None = None,
                  index_version: str | None = None, binding_sha256: str | None = None,
                  tombstone: bool = False, release_dir: Path | None = None) -> dict:
    if not isinstance(release_seq, int) or release_seq < 1:
        raise ReleaseRefused("POINTER_SEQ_INVALID", str(release_seq))
    cv = corpus_version or index_version
    if not cv or not _HEX64_RE.match(cv):
        raise ReleaseRefused("POINTER_CONTENT_VERSION_INVALID", str(cv)[:12] + "…")
    pointer = {"pointer_version": POINTER_VERSION, "release_seq": release_seq,
               "kind": kind, "state": "empty" if tombstone else "released",
               "corpus_version": cv if kind == "corpus" else corpus_version,
               "index_version": index_version if kind == "index" else None,
               "binding_sha256": binding_sha256 if kind == "index" else None,
               "d6_data_version": d6_data_version, "d6_physical_db": d6_physical_db,
               "manifest_sha256": manifest_sha256, "expected_counts": expected_counts,
               "released_at": released_at, "journal": _files_of(kind)["journal"]}
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    atomic_write_json(rd / _files_of(kind)["pointer"], pointer)
    return pointer


def read_pointer_seq(kind: str = "corpus", release_dir: Path | None = None) -> int:
    """当前 pointer.release_seq（无 pointer=0）；发布序号单调约束用。"""
    fs = _files_of(kind)
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    p = rd / fs["pointer"]
    if not p.exists():
        return 0
    pointer = _read_json(p)
    seq = pointer.get("release_seq")
    if not isinstance(seq, int) or seq < 1:
        raise ReleaseRefused("POINTER_SEQ_INVALID", str(seq))
    return seq


def enforce_seq_monotonic(new_seq: int, release_dir: Path | None = None,
                          kind: str = "corpus") -> None:
    cur = read_pointer_seq(kind, release_dir)
    if new_seq <= cur:
        raise ReleaseRefused("SEQ_NOT_MONOTONIC",
                             f"new={new_seq} current={cur}（发布序号单调增加，世代/seq 不复用）")
