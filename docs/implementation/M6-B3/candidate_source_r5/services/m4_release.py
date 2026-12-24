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
# ---- M6-B3 candidate change (A6/A9): no implicit live release dir -------------------------------------------
# live 原件默认 knowledge/generated/m4/release；候选代码**绝不**隐式读写 live 指针树：release_dir 必须显式传入，
# 否则 ReleaseRefused("RELEASE_DIR_REQUIRED")。live 目录名出现在传入路径中也拒绝（只读 app 仍用 live 原件，不经本模块）。
_LIVE_RELEASE_PARTS = ("knowledge/generated/m4/release", "knowledge/generated/commerce_kb_514/release", "output/unified")
RELEASE_DIR = None   # explicit release_dir required


def _require_release_dir(release_dir: Path | None) -> Path:
    if release_dir is None:
        raise ReleaseRefused("RELEASE_DIR_REQUIRED", "candidate m4_release never touches the live release tree implicitly")
    rd = Path(release_dir).resolve(strict=False)
    norm = str(rd).replace("\\", "/").lower()
    for part in _LIVE_RELEASE_PARTS:                       # 子串匹配（规范化字符串），不按单段精确匹配——嵌套 live 路径同样拒绝
        if part in norm:
            raise ReleaseRefused("LIVE_RELEASE_DIR_FORBIDDEN", str(rd)[-60:])
    return rd


KINDS = ("corpus", "index")
_FILES = {
    "corpus": {"gate": "corpus_gate.json", "pointer": "corpus_pointer.json",
                "journal": "corpus_journal.json", "archive_prefix": "corpus"},
    "index": {"gate": "index_gate.json", "pointer": "index_pointer.json",
               "journal": "index_journal.json", "archive_prefix": "index"},
}
POINTER_VERSION = "m4-release-pointer-v1"
_LIVE_REPO_FOR_D6_BRIDGE = [None]   # IC8: explicit live repo for the D6 snapshot bridge (no sys.path insertion)


def _bind_live_repo_for_d6_bridge(repo) -> Path:
    rp = Path(repo).resolve(strict=True)
    if not (rp / "services/doris_client.py").is_file():
        raise ReleaseRefused("LIVE_REPO_INVALID", "services/doris_client.py not found")
    _LIVE_REPO_FOR_D6_BRIDGE[0] = rp
    return rp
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
    rd = _require_release_dir(release_dir)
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
        # IC8（revision3）：候选不再向 sys.path 插入 live services（NB-R2-2）。D6 快照须由调用方显式传入（d6_snapshot=...），
        # 或显式给出 live_repo 由本模块按文件路径装载既有 doris_client.assert_queryable（legacy bridge，仅自有进程）。
        live_repo = _LIVE_REPO_FOR_D6_BRIDGE[0]
        if live_repo is None:
            raise ReleaseRefused("D6_SNAPSHOT_REQUIRED", "candidate m4_release needs d6_snapshot=... (or _bind_live_repo_for_d6_bridge(repo)) — no sys.path insertion")
        import importlib.util as _ilu
        _p = Path(live_repo) / "services/doris_client.py"
        _spec = _ilu.spec_from_file_location("m6_live_doris_client_for_d6_bridge", str(_p))
        _mod = _ilu.module_from_spec(_spec); sys.modules[_spec.name] = _mod; _spec.loader.exec_module(_mod)
        snap = _mod.assert_queryable()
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
        # IC8（revision3）：候选不再向 sys.path 插入 live services（NB-R2-2）。D6 快照须由调用方显式传入（d6_snapshot=...），
        # 或显式给出 live_repo 由本模块按文件路径装载既有 doris_client.assert_queryable（legacy bridge，仅自有进程）。
        live_repo = _LIVE_REPO_FOR_D6_BRIDGE[0]
        if live_repo is None:
            raise ReleaseRefused("D6_SNAPSHOT_REQUIRED", "candidate m4_release needs d6_snapshot=... (or _bind_live_repo_for_d6_bridge(repo)) — no sys.path insertion")
        import importlib.util as _ilu
        _p = Path(live_repo) / "services/doris_client.py"
        _spec = _ilu.spec_from_file_location("m6_live_doris_client_for_d6_bridge", str(_p))
        _mod = _ilu.module_from_spec(_spec); sys.modules[_spec.name] = _mod; _spec.loader.exec_module(_mod)
        snap = _mod.assert_queryable()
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
    rd = _require_release_dir(release_dir)
    atomic_write_json(rd / _files_of(kind)["gate"], gate)
    return gate


def journal_write(state: str, *, release_dir: Path | None = None, kind: str = "corpus",
                  steps: list | None = None, extra: dict | None = None) -> dict:
    if state not in ("idle", "switching", "released", "rolled_back", "failed"):
        raise ReleaseRefused("JOURNAL_STATE_INVALID", state)
    fs = _files_of(kind)
    rd = _require_release_dir(release_dir)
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
    rd = _require_release_dir(release_dir)
    atomic_write_json(rd / _files_of(kind)["pointer"], pointer)
    return pointer


def read_pointer_seq(kind: str = "corpus", release_dir: Path | None = None) -> int:
    """当前 pointer.release_seq（无 pointer=0）；发布序号单调约束用。"""
    fs = _files_of(kind)
    rd = _require_release_dir(release_dir)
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

# ======================================================================================
# M6-B3 candidate addition (scope file: services/m4_release.py) — version-specific pointer/manifest/binding + root authority chain.
# 既有 m4_release 函数（live 签名）保持不变且需显式 release_dir；以下为新增的按版本隔离 API（A6/A7/A9）：每版本独立目录，无可变全局 pointer；
# authority 必须由 root 签发并绑定 corpus/index/dataset/target；自洽但未根批准的版本文件一律拒绝；live 发布树拒绝。
# ======================================================================================



M6_POINTER_VERSION = "m6-release-pointer-v2"
KINDS = ("corpus", "index")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
VER8 = re.compile(r"^[0-9a-f]{8}$")
_VERSION_DIR = re.compile(r"^(corpus|index)__[0-9a-f]{8}$")
LEGACY_RELEASE_DIR_PARTS = ("knowledge/generated/m4/release", "knowledge/generated/commerce_kb_514/release", "output/unified")




def _m6_sha_obj(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


def _m6_read_json(p: Path, what: str) -> dict:
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReleaseRefused(f"{what}_missing", Path(p).name) from None
    except (OSError, ValueError) as e:
        raise ReleaseRefused(f"{what}_corrupt", type(e).__name__) from None


def _refuse_live_dir(release_dir) -> Path:
    """live 发布树（按规范化字符串子串）一律拒绝——在任何存在性探测之前。"""
    rd = Path(release_dir).resolve(strict=False)
    norm = str(rd).replace("\\", "/").lower()
    for part in LEGACY_RELEASE_DIR_PARTS:
        if part in norm:
            raise ReleaseRefused("legacy_release_dir_forbidden", str(rd)[-60:])
    return rd


def _safe_version_dir(release_dir: Path, kind: str, version: str) -> Path:
    """m6 版本目录 = versions/<kind>__<full64>/（r4：不再截成 8 位前缀目录——两个不同 full 版本共享 8 位前缀会碰撞）。"""
    if kind not in KINDS:
        raise ReleaseRefused("kind_invalid", str(kind)[:20])
    if not HEX64.fullmatch(version or ""):
        raise ReleaseRefused("version_invalid", str(version)[:70])
    rd = _refuse_live_dir(release_dir)
    d = (rd / "versions" / f"{kind}__{version}").resolve(strict=False)
    if rd not in d.parents:
        raise ReleaseRefused("path_escape", str(d)[-60:])
    return d


def _v8(version: str) -> str:
    return version[:8]


def _publish_immutable(vdir: Path, files: dict) -> dict:
    """r4：独占 staging 目录 → 写入 + fsync → 原子 rename；目标已存在：同字节幂等 / 不同字节 version_dir_immutable（绝不覆盖）；
    8 位前缀相同但 full 不同的既有目录 → prefix_collision 拒绝；失败清理 staging，旧版本目录保留。"""
    import secrets as _secrets
    kind_full = vdir.name.split("__", 1)
    full_version = kind_full[1] if len(kind_full) == 2 else vdir.name
    versions_root = vdir.parent
    for existing in versions_root.glob(f"{vdir.name.split('__', 1)[0]}__*") if versions_root.is_dir() else []:
        other = existing.name.split("__", 1)[1] if "__" in existing.name else existing.name
        if other != full_version and (other.startswith(full_version[:8]) or full_version.startswith(other[:8])):
            raise ReleaseRefused("prefix_collision", f"{existing.name} shares the 8-char prefix with {vdir.name} (full64 identity required)")
    if vdir.exists():
        same = all((vdir / n).is_file() and (vdir / n).read_bytes() == b for n, b in files.items()) and len(list(vdir.iterdir())) == len(files)
        if same:
            return "idempotent_same_bytes"
        raise ReleaseRefused("version_dir_immutable", "a published version directory cannot be overwritten with different bytes")
    versions_root.mkdir(parents=True, exist_ok=True)
    staging = versions_root / f".staging-{vdir.name}-{_secrets.token_hex(4)}"
    staging.mkdir(exist_ok=False)
    try:
        for n, b in files.items():
            with open(staging / n, "wb") as f:
                f.write(b); f.flush(); os.fsync(f.fileno())
        os.replace(staging, vdir)
    except Exception:
        for p in staging.rglob("*") if staging.exists() else []:
            p.unlink()
        if staging.exists():
            staging.rmdir()
        raise
    return "published"


# --------------------------------------------------------------------------------------
# authority 链（root 签发；绑定版本/数据集/目标）
# --------------------------------------------------------------------------------------
AUTHORITY_FIELDS = ("record_type", "authority", "stage", "kind", "corpus_version", "index_version", "dataset_name", "target", "expires_at")




def issue_authority(*, kind: str, corpus_version: str, index_version: str | None, dataset_name: str | None, target: dict, expires_at: str) -> dict:
    """**形态函数**（不签发信任）：产出的对象只是记录草案；是否被信任由 root 锚定策略决定（见 verify_authority）。
    候选代码/作者/CLI caller 都不能让它成为 authority；本阶段 root 策略批准列表为空 → 任何草案都不被信任。"""
    a = {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": kind, "corpus_version": corpus_version,
         "index_version": index_version, "dataset_name": dataset_name, "target": target, "expires_at": expires_at}
    return a


def authority_sha256(authority: dict) -> str:
    return _m6_sha_obj(authority)


def verify_authority(authority: dict, *, kind: str, corpus_version: str, index_version: str | None = None, dataset_name: str | None = None,
                     target: dict | None = None, trust=None, now=None) -> str:
    """RC3/RC4（B-3/B-4）：authority 被接受 iff
       ① 形状完整（AUTHORITY_FIELDS）且 record_type/stage 正确；
       ② 其记录字节 SHA256 出现在 **trust**（root 锚定策略视图）的 approved_release_authorities，tuple 与请求一致；
       ③ expires_at 带时区可解析且 now < expiry（UTC instants；now >= expiry 拒绝；legacy 非过期读仅当策略显式列出——当前为空）。
       'authority == "root"' 只是形状，不是信任。trust 缺失 → trusted_root_required（生产 CLI 必须传 production_trust()）。"""
    missing = [k for k in AUTHORITY_FIELDS if k not in (authority or {})]
    if missing:
        raise ReleaseRefused("authority_invalid", "missing=" + ",".join(missing))
    if authority.get("record_type") != "m6-release-authority" or authority.get("stage") != "M6-B3":
        raise ReleaseRefused("authority_invalid", "record_type/stage")
    if kind is not None and authority.get("kind") != kind:
        raise ReleaseRefused("authority_version_mismatch", f"kind={authority.get('kind')}")
    if corpus_version is not None and authority.get("corpus_version") != corpus_version:
        raise ReleaseRefused("authority_version_mismatch", "corpus_version")
    if index_version is not None and authority.get("index_version") != index_version:
        raise ReleaseRefused("authority_version_mismatch", "index_version")
    if dataset_name is not None and authority.get("dataset_name") != dataset_name:
        raise ReleaseRefused("authority_dataset_mismatch", str(authority.get("dataset_name"))[:40])
    if target is not None and (authority.get("target") or {}) != target:
        raise ReleaseRefused("authority_target_mismatch", "target")
    if trust is None:
        raise ReleaseRefused("trusted_root_required", "verify_authority needs the anchored root trust policy view (production_trust()); 'root' label is not trust")
    try:
        return trust.approve_authority(authority, now=now)
    except Exception as e:  # noqa: BLE001 — TrustRefused（任何模块实例）→ 受控拒绝码
        if type(e).__name__ == "TrustRefused":
            raise ReleaseRefused(e.code, e.detail) from None
        raise


# --------------------------------------------------------------------------------------
# manifest / pointer / binding（版本目录内）
# --------------------------------------------------------------------------------------
def write_version(release_dir: Path, *, kind: str, version: str, manifest: dict, authority: dict, binding: dict | None = None, trust=None, now=None) -> dict:
    """写 <release_dir>/versions/<kind>__<full64>/{manifest.json,pointer.json,binding.json}（候选/fixture 目录；r4：独占 staging → 原子 rename；不可覆盖）。
    RC3：authority 必须先经 verify_authority（锚定策略记录 + tuple + expiry）；未信任的 root-labelled 草案在写前即拒绝。
    r4：authority 若绑定 release_payload_sha256，则 manifest（与 binding）必须携带同一摘要且**从 manifest+binding 重建的 payload 摘要**必须等于它（写侧也核；读者侧同样核）。"""
    verify_authority(authority, kind=kind, corpus_version=manifest.get("corpus_version"), index_version=manifest.get("index_version"),
                     dataset_name=manifest.get("dataset_name"), target=manifest.get("target"), trust=trust, now=now)
    d = _safe_version_dir(release_dir, kind, version)
    if manifest.get("kind") != kind or manifest.get("version") != version:
        raise ReleaseRefused("manifest_mismatch", f"kind={manifest.get('kind')}")
    m = {**manifest, "auth_sha256": authority_sha256(authority), "pointer_version": M6_POINTER_VERSION}
    m["manifest_sha256"] = _m6_sha_obj({k: v for k, v in m.items() if k != "manifest_sha256"})
    ptr = {"pointer_version": M6_POINTER_VERSION, "kind": kind, "version": version, "manifest_sha256": m["manifest_sha256"], "auth_sha256": m["auth_sha256"], "state": "released"}
    files = {"manifest.json": json.dumps(m, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8")}
    if binding is not None:
        b = {**binding, "binding_sha256": _m6_sha_obj({k: v for k, v in binding.items() if k != "binding_sha256"})}
        ptr["binding_sha256"] = b["binding_sha256"]
        files["binding.json"] = json.dumps(b, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8")
    files["pointer.json"] = json.dumps(ptr, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8")
    _verify_payload_binding(authority, m, binding if binding is not None else None)
    status = _publish_immutable(d, files)
    return {"dir": str(d), "manifest_sha256": m["manifest_sha256"], "pointer": ptr, "status": status}


_PAYLOAD_FIELDS = ("dataset_id", "docs", "chunks", "metadata_binding", "source_binding")


def payload_digest_of(manifest: dict, binding: dict | None) -> str:
    """从版本目录文件重建 release payload 的 canonical digest（规则与 m6_review_execution_v2.release_payload/reconstruct_release_payload 完全一致：
    rule/corpus_version/index_version/dw_parent/dataset_id/docs/chunks/metadata_binding/source_binding；auth envelope 字段不参与）。"""
    if not isinstance(binding, dict) or not binding:
        raise ReleaseRefused("binding_required", "release needs the binding manifest (actual IDs)")
    payload = {"rule": "m6-release-payload@1", "corpus_version": str(manifest["corpus_version"]), "index_version": str(manifest["index_version"]),
               "dw_parent": dict(sorted((manifest.get("dw_parent") or binding.get("dw_parent") or {}).items())), "dataset_id": str(binding["dataset_id"]),
               "docs": {str(k): str(v) for k, v in (binding.get("docs") or {}).items()}, "chunks": {str(k): str(v) for k, v in (binding.get("chunks") or {}).items()},
               "metadata_binding": dict(sorted((binding.get("metadata_binding") or {}).items())), "source_binding": dict(sorted((binding.get("source_binding") or {}).items()))}
    return _m6_sha_obj(payload)


def _verify_payload_binding(authority: dict, manifest: dict, binding: dict | None) -> None:
    """root 批准锁**实际 payload**：authority.release_payload_sha256 必须等于 manifest/binding 携带的摘要，且等于从 manifest+binding **重建**的摘要。
    被替换的 dataset_id / binding 内容即使 pointer/manifest 自洽也会改变重建摘要 → 拒绝（root artifact-binding replay）。"""
    bound = authority.get("release_payload_sha256")
    if bound is None:
        return                                                       # 无 payload 绑定的 authority（legacy tuple-only）不受本检查保护；生产 registry 记录必须绑定
    if manifest.get("release_payload_sha256") != bound or (binding is not None and binding.get("release_payload_sha256") != bound):
        raise ReleaseRefused("release_payload_mismatch", "manifest/binding must carry the authority-bound payload digest")
    if payload_digest_of(manifest, binding) != bound:
        raise ReleaseRefused("release_payload_mismatch", "payload reconstructed from manifest/binding != authority-bound digest (substituted dataset/binding)")


def read_version(release_dir: Path, *, kind: str, version: str, expect_corpus_version: str | None = None, expect_index_version: str | None = None,
                 expect_dataset_name: str | None = None, expect_target: dict | None = None) -> dict:
    """按 pin 显式读取某版本：pointer ↔ manifest ↔ authority 三方一致；跨版本/错 pin/漂移/损坏 → 拒绝。"""
    d = _safe_version_dir(release_dir, kind, version)
    ptr = _m6_read_json(d / "pointer.json", "pointer")
    man = _m6_read_json(d / "manifest.json", "manifest")
    if ptr.get("pointer_version") != M6_POINTER_VERSION or ptr.get("kind") != kind or ptr.get("version") != version:
        raise ReleaseRefused("pointer_mismatch", f"{ptr.get('pointer_version')}/{ptr.get('version')}")
    if ptr.get("manifest_sha256") != man.get("manifest_sha256"):
        raise ReleaseRefused("pointer_manifest_drift", "manifest sha differs from pointer")
    recomputed = _m6_sha_obj({k: v for k, v in man.items() if k != "manifest_sha256"})
    if recomputed != man.get("manifest_sha256"):
        raise ReleaseRefused("manifest_corrupt", "recomputed sha differs")
    if man.get("kind") != kind or man.get("version") != version:
        raise ReleaseRefused("manifest_mismatch", f"{man.get('kind')}/{man.get('version')}")
    if expect_corpus_version is not None and man.get("corpus_version") != expect_corpus_version:
        raise ReleaseRefused("pin_corpus_mismatch", str(man.get("corpus_version"))[:16])
    if expect_index_version is not None and man.get("index_version") != expect_index_version:
        raise ReleaseRefused("pin_index_mismatch", str(man.get("index_version"))[:16])
    if expect_dataset_name is not None and man.get("dataset_name") != expect_dataset_name:
        raise ReleaseRefused("pin_dataset_mismatch", str(man.get("dataset_name"))[:40])
    if expect_target is not None and (man.get("target") or {}) != expect_target:
        raise ReleaseRefused("pin_target_mismatch", "target")
    if not ptr.get("auth_sha256") or man.get("auth_sha256") != ptr.get("auth_sha256"):
        raise ReleaseRefused("authority_unbound", "pointer/manifest authority sha differ")
    return {"dir": str(d), "pointer": ptr, "manifest": man, "binding": (_m6_read_json(d / "binding.json", "binding") if (d / "binding.json").is_file() else None)}


def read_version_with_authority(release_dir: Path, authority: dict, *, trust=None, now=None, **kw) -> dict:
    """RC3：显式 authority 对象 + 锚定 trust 视图 + 版本目录：authority 先经 verify_authority（策略记录 + tuple + expiry），
    再核 manifest.auth_sha256 == authority_sha256（独立于任何可变 pointer）。无 trust → trusted_root_required。"""
    v = read_version(release_dir, **kw)
    if authority_sha256(authority) != v["manifest"].get("auth_sha256"):
        raise ReleaseRefused("authority_forged", "provided authority != manifest.auth_sha256")
    verify_authority(authority, kind=kw.get("kind"), corpus_version=v["manifest"].get("corpus_version"), index_version=v["manifest"].get("index_version"),
                     dataset_name=v["manifest"].get("dataset_name"), target=v["manifest"].get("target"), trust=trust, now=now)
    _verify_payload_binding(authority, v["manifest"], v["binding"])       # r4：读者侧重放——替换 dataset/binding（即使本地 hash 自洽）→ 拒绝
    return v


def read_current(release_dir: Path, *, kind: str) -> dict:
    """兼容旧无参入口语义：仅当调用方显式 release_dir 内存在 current.json（由受批准的发布步骤写）时读取；否则拒绝。"""
    rd = _refuse_live_dir(release_dir)
    cur = _m6_read_json(rd / f"current_{kind}.json", "current")
    if cur.get("pointer_version") != M6_POINTER_VERSION:
        raise ReleaseRefused("pointer_mismatch", str(cur.get("pointer_version")))
    return read_version(rd, kind=kind, version=cur.get("version"))


def move_current(release_dir: Path, *, kind: str, version: str, authority: dict, trust=None, now=None) -> dict:
    """仅受批准发布步骤调用：先完整校验目标版本（含锚定 trust 的 authority + expiry），再原子替换 current_<kind>.json（fixture/候选目录）。"""
    rd = _refuse_live_dir(release_dir)
    v = read_version_with_authority(rd, authority, kind=kind, version=version, trust=trust, now=now)
    tmp = rd / f".current_{kind}.json.tmp"
    tmp.write_text(json.dumps({"pointer_version": M6_POINTER_VERSION, "kind": kind, "version": version, "manifest_sha256": v["pointer"]["manifest_sha256"],
                               "auth_sha256": v["pointer"]["auth_sha256"]}, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(rd / f"current_{kind}.json")
    return {"current": str(rd / f"current_{kind}.json"), "version": version, "manifest_sha256": v["pointer"]["manifest_sha256"]}


def m6_before_after_drift(before: dict, after: dict) -> list:
    """发布前后 live 原件见证必须逐字相等（调用方传入 {path: sha}）；返回漂移项（空=无漂移）。"""
    return sorted(k for k in before if before[k] != after.get(k))


__all__ = ["M6_POINTER_VERSION", "KINDS", "LEGACY_RELEASE_DIR_PARTS", "ReleaseRefused", "issue_authority", "authority_sha256", "verify_authority", "payload_digest_of",
           "write_version", "read_version", "read_version_with_authority", "read_current", "move_current", "before_after_drift"]
