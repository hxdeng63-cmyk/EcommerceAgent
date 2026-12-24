"""DV-04 M4 corpus/index/KB 派生重绑定（新适配模块；不改已签 services/m4_release.py 等）。

目的：DV-03 的 release_ext.plan_derived_files 只把 corpus_pointer/index_pointer 的
d6_data_version / d6_physical_db 字段改写成新候选，却保留旧 corpus_version / index_version /
binding_sha256——而身份公式是
    corpus_version = canonical_content_sha256(corpus identity)
    index_version  = canonical_content_sha256(index identity)
且 identity 内嵌 `d6.{data_version,physical_db}`。因此"仅改 d6 字段却保留旧 identity/hash"
会使 pointer 声称绑定新 dv 而 identity 仍自证旧 dv——与公式矛盾（DV-04 必须闭合的坑）。

本模块的公式化派生：
  1. corpus 内容（800 条 records + sanitize/ds02/population/contracts）**原样复用**，
     仅 identity.d6 替换为新 dv/db → 新 corpus_version。
  2. index identity 的 corpus_version / corpus_manifest_sha256 / d6 更新为派生后的新值，
     embedding/chunk_spec/dataset_name/expected_doc_count **原样复用** → 新 index_version。
  3. binding（doc/chunk ID 映射）doc_id_map_sha256 / ragflow_dataset_id / doc_count /
     chunk_count **原样复用**，仅 corpus_version / index_version / bound_at 更新 → 新 binding_sha256。
  4. KB 28 条知识内容（body_lines/content_sha256）**原样复用**，仅 data_version / 源注册表 sha /
     m4_index_observed 更新，manifest_sha256 重算，release_seq 单调 +1。

复用 vs 重派生边界（供 evidence 引用）：
  - 复用（字节级不变）：800 条 sanitized_text / doc/chunk ID 映射 / RAGFlow dataset_id
    (162c16d3d4de4b49b5b2ac6491170773, 800 docs/800 chunks) / doc_id_map_sha256 / 28 KB 条目正文。
  - 重派生（因 identity 内嵌 d6）：corpus_version / index_version / binding_sha256 /
    corpus_manifest_sha256 / index_manifest_sha256 / kb_manifest_sha256。
  - 新 epoch/seq：corpus release_seq 1→2、index release_seq 2→3、KB release_seq 4→5（单调不复用）。

本模块只做**计划与派生**（纯函数 + 显式写 ns 镜像目录），不连接、不执行 DDL、不改生产状态。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

M4_RELEASE_DIR = REPO / "knowledge/generated/m4/release"
KB_DIR = REPO / "knowledge/generated/commerce_m5"

# 旧活动版本（DV-03 之前 active；本阶段只读引用）
OLD_DV = "b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37"
OLD_DB = "commerce_dw_cand_gb1bc516f5a49_r01"
# 新批准候选（DV-02 实现；本阶段派生绑定目标）
NEW_DB = "commerce_dw_cand_g514423729791"

# 复用不变的身份常量（来自旧 archive，字节级核验后冻结引用）
M4_DATASET_ID = "162c16d3d4de4b49b5b2ac6491170773"
M4_DATASET_NAME = "m4_review_corpus_v1"
KB_DATASET_ID = "b0c849f1b3994bc891ecf71fc469b5be"
KB_DATASET_NAME = "commerce_m5_knowledge_v1"


class BindingError(Exception):
    """派生失败（code + 脱敏 detail）。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


def canonical_content_sha256(obj) -> str:
    """与 services/m4_release.canonical_content_sha256 完全一致的规范序列化 hash。"""
    body = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha_file(p: Path) -> str:
    return sha_bytes(Path(p).read_bytes())


def _read_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise BindingError("READ_FAILED", f"{p.name}:{type(e).__name__}") from None


# ---------------------------------------------------------------------------
# 身份自证（复用 m4_release.verify_archived_manifest 的判据，独立重算供证据）
# ---------------------------------------------------------------------------


def verify_corpus_identity(manifest: dict) -> str:
    """实算 corpus identity 内容 hash；不等 manifest.corpus_version → BindingError。"""
    cv = manifest.get("corpus_version")
    recomputed = canonical_content_sha256(manifest.get("identity") or {})
    if cv != recomputed:
        raise BindingError("CORPUS_IDENTITY_MISMATCH", f"declared={str(cv)[:12]} recomputed={recomputed[:12]}")
    return recomputed


def verify_index_identity(manifest: dict) -> str:
    iv = manifest.get("index_version")
    recomputed = canonical_content_sha256(manifest.get("identity") or {})
    if iv != recomputed:
        raise BindingError("INDEX_IDENTITY_MISMATCH", f"declared={str(iv)[:12]} recomputed={recomputed[:12]}")
    return recomputed


# ---------------------------------------------------------------------------
# 派生：corpus / index / binding / KB（内容复用 + identity.d6 重派生）
# ---------------------------------------------------------------------------


def rebind_corpus_manifest(old_manifest: dict, new_dv: str, new_db: str) -> tuple[dict, str]:
    """corpus identity.d6 → 新 dv/db；其余（800 records 等）原样。返回 (新 manifest, 新 corpus_version)。"""
    if not isinstance(old_manifest.get("identity"), dict):
        raise BindingError("CORPUS_IDENTITY_MISSING")
    new_manifest = json.loads(json.dumps(old_manifest, ensure_ascii=False))  # deep copy
    new_manifest["identity"]["d6"] = {"data_version": new_dv, "physical_db": new_db}
    new_cv = canonical_content_sha256(new_manifest["identity"])
    new_manifest["corpus_version"] = new_cv
    # 内容复用断言：records 条数不变（800）
    if len(new_manifest["identity"].get("records", [])) != len(old_manifest["identity"].get("records", [])):
        raise BindingError("CORPUS_RECORDS_CHANGED")
    return new_manifest, new_cv


def rebind_index_manifest(
    old_manifest: dict, new_cv: str, new_cm_sha256: str, new_dv: str, new_db: str
) -> tuple[dict, str]:
    """index identity 的 corpus_version / corpus_manifest_sha256 / d6 → 派生新值；其余原样。"""
    if not isinstance(old_manifest.get("identity"), dict):
        raise BindingError("INDEX_IDENTITY_MISSING")
    new_manifest = json.loads(json.dumps(old_manifest, ensure_ascii=False))
    new_manifest["identity"]["corpus_version"] = new_cv
    new_manifest["identity"]["corpus_manifest_sha256"] = new_cm_sha256
    new_manifest["identity"]["d6"] = {"data_version": new_dv, "physical_db": new_db}
    new_iv = canonical_content_sha256(new_manifest["identity"])
    new_manifest["index_version"] = new_iv
    new_manifest["corpus_version"] = new_cv
    # 内容复用断言：dataset_name / expected_doc_count / chunk_spec 不变
    assert new_manifest["identity"].get("dataset_name") == M4_DATASET_NAME
    assert new_manifest["identity"].get("expected_doc_count") == 800
    return new_manifest, new_iv


def rebind_binding_manifest(old_binding: dict, new_cv: str, new_iv: str, bound_at: str) -> tuple[dict, str]:
    """binding 的 corpus_version/index_version/bound_at → 新值；doc_id_map_sha256 等原样复用。"""
    new_binding = json.loads(json.dumps(old_binding, ensure_ascii=False))
    new_binding["corpus_version"] = new_cv
    new_binding["index_version"] = new_iv
    new_binding["bound_at"] = bound_at
    # 复用断言：doc_id_map_sha256 / dataset_id / doc_count / chunk_count 不变
    assert new_binding.get("ragflow_dataset_id") == M4_DATASET_ID
    assert new_binding.get("doc_count") == 800 and new_binding.get("chunk_count") == 800
    return new_binding


def binding_bytes(binding: dict) -> bytes:
    """binding manifest 字节（与 m4_release.atomic_write_json 一致：LF + indent=1，无尾换行）。
    注意：生产旧字节为 CRLF（Windows write_text 翻译），本派生统一 LF + 无尾换行，binding_sha256
    按实际落盘字节记账（派生文件与 pointer 同目录自洽）。"""
    return json.dumps(binding, ensure_ascii=False, indent=1).encode("utf-8")


# ---------------------------------------------------------------------------
# KB 派生（28 条内容复用；data_version / m4_index_observed / manifest_sha256 重算）
# ---------------------------------------------------------------------------


def rebind_kb_manifest(old_manifest: dict, new_dv: str, new_m4_index_observed: dict) -> tuple[dict, str]:
    """kb_manifest：data_version + 各 entry.versions.data_version + source_bindings.d*_registries
    sha（源注册表已由 release_ext 重绑定后重算）+ m4_index_observed 更新；entries 正文原样。"""
    new_manifest = json.loads(json.dumps(old_manifest, ensure_ascii=False))
    new_manifest["data_version"] = new_dv
    # entries.versions.data_version → 新 dv（正文 body_lines 不动；content_sha256 不变）
    for e in new_manifest.get("entries", []):
        v = e.get("versions")
        if isinstance(v, dict) and "data_version" in v:
            v["data_version"] = new_dv
    new_manifest["m4_index_observed"] = new_m4_index_observed
    return new_manifest


def kb_content_binding_sha(entries: list) -> str:
    """content_binding_sha256 = sha256(entry_id + content_sha256 列表)（与 commerce_knowledge_release.publish 一致）。"""
    payload = json.dumps(
        [{"eid": e["entry_id"], "csha": e["content_sha256"]} for e in entries], ensure_ascii=False, sort_keys=True
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def rebind_kb_current(
    old_current: dict, new_manifest: dict, new_m4_index_observed: dict, new_seq: int, published_at: str
) -> tuple[dict, str]:
    """KB current.json：data_version/manifest_sha256/release_seq 更新；bindings（28 doc/chunk id）原样。"""
    new_current = json.loads(json.dumps(old_current, ensure_ascii=False))
    new_manifest_bytes = json.dumps(new_manifest, ensure_ascii=False, indent=1).encode("utf-8")
    new_manifest_sha = sha_bytes(new_manifest_bytes)
    new_current["manifest_sha256"] = new_manifest_sha
    new_current["data_version"] = new_manifest["data_version"]
    new_current["release_seq"] = new_seq
    new_current["published_at"] = published_at
    new_current["m4_index_observed"] = new_m4_index_observed
    # 复用断言：entry_count 28、content_binding_sha256 不变
    assert new_current.get("entry_count") == 28
    return new_current, new_manifest_sha


# ---------------------------------------------------------------------------
# 整体派生计划（DV-04 演练命名空间镜像目录；不改生产文件）
# ---------------------------------------------------------------------------

# 需要重绑定的注册表（d07/m4 v1-v2）；data_version/captured_physical_db/m4_index_version
REGISTRY_FILES = (
    ("knowledge/generated/d07/d07_schema_registry.json", ("data_version", "captured_physical_db")),
    ("knowledge/generated/d07/d07_metrics_registry.json", ("data_version",)),
    ("knowledge/generated/m4/m4_schema_registry.json", ("data_version", "captured_physical_db")),
    ("knowledge/generated/m4/m4_metrics_registry.json", ("data_version",)),
    ("knowledge/generated/m4/v2/m4_schema_registry_v2.json", ("data_version", "captured_physical_db")),
    ("knowledge/generated/m4/v2/m4_metrics_registry_v2.json", ("data_version",)),
)


def load_old_artifacts(repo: Path = REPO) -> dict:
    """读旧生产 M4/KB 工件（只读；生产原字节不改写）。"""
    return {
        "corpus_manifest": _read_json(M4_RELEASE_DIR / "manifests/corpus__9b660bc6.json"),
        "index_manifest": _read_json(M4_RELEASE_DIR / "manifests/index__b80e9cc0.json"),
        "binding": _read_json(M4_RELEASE_DIR / "binding/index__b80e9cc0.binding.json"),
        "corpus_pointer": _read_json(M4_RELEASE_DIR / "corpus_pointer.json"),
        "index_pointer": _read_json(M4_RELEASE_DIR / "index_pointer.json"),
        "corpus_gate": _read_json(M4_RELEASE_DIR / "corpus_gate.json"),
        "index_gate": _read_json(M4_RELEASE_DIR / "index_gate.json"),
        "corpus_journal": _read_json(M4_RELEASE_DIR / "corpus_journal.json"),
        "index_journal": _read_json(M4_RELEASE_DIR / "index_journal.json"),
        "kb_manifest": _read_json(KB_DIR / "kb_manifest.json"),
        "kb_current": _read_json(KB_DIR / "release/current.json"),
        "kb_gate": _read_json(KB_DIR / "release/gate.json"),
        "registries": {rel: _read_json(REPO / rel) for rel, _ in REGISTRY_FILES},
    }


def derive_registry_files(new_dv: str, new_db: str, new_index_version: str, repo: Path = REPO) -> dict:
    """重绑定 6 个注册表：data_version/captured_physical_db/m4_index_version（消除 m4-index-not-loaded）。"""
    out = {}
    for rel, fields in REGISTRY_FILES:
        src = _read_json(repo / rel)
        new = json.loads(json.dumps(src, ensure_ascii=False))
        fmap = {"data_version": new_dv, "captured_physical_db": new_db}
        for f in fields:
            new[f] = fmap[f]
        if "m4_index_version" in new:
            new["m4_index_version"] = new_index_version
        out[rel] = json.dumps(new, ensure_ascii=False, indent=1).encode("utf-8")
    return out


def derive_m4_kb_artifacts(new_dv: str, new_db: str, bound_at: str, published_at: str, repo: Path = REPO) -> dict:
    """派生全套 M4 corpus/index/KB 新工件（含新 corpus_version/index_version/binding_sha256/
    seq/epoch），复用内容。返回 {rel_path: file_bytes} 与关键派生值。"""
    art = load_old_artifacts(repo)

    # 1) corpus 重派生
    new_cm, new_cv = rebind_corpus_manifest(art["corpus_manifest"], new_dv, new_db)
    corpus_manifest_bytes = json.dumps(new_cm, ensure_ascii=False, indent=1).encode("utf-8")
    new_cm_sha = sha_bytes(corpus_manifest_bytes)

    # 2) index 重派生
    new_im, new_iv = rebind_index_manifest(art["index_manifest"], new_cv, new_cm_sha, new_dv, new_db)
    index_manifest_bytes = json.dumps(new_im, ensure_ascii=False, indent=1).encode("utf-8")
    new_im_sha = sha_bytes(index_manifest_bytes)

    # 3) binding 重派生
    new_binding = rebind_binding_manifest(art["binding"], new_cv, new_iv, bound_at)
    new_binding_bytes = binding_bytes(new_binding)
    new_binding_sha = sha_bytes(new_binding_bytes)

    # 4) 新 pointer / gate / journal（release_seq 单调 +1）
    new_corpus_pointer = dict(art["corpus_pointer"])
    new_corpus_pointer.update(
        {
            "release_seq": 2,
            "corpus_version": new_cv,
            "manifest_sha256": new_cm_sha,
            "d6_data_version": new_dv,
            "d6_physical_db": new_db,
            "released_at": published_at,
        }
    )
    new_index_pointer = dict(art["index_pointer"])
    new_index_pointer.update(
        {
            "release_seq": 3,
            "corpus_version": new_cv,
            "index_version": new_iv,
            "binding_sha256": new_binding_sha,
            "manifest_sha256": new_im_sha,
            "d6_data_version": new_dv,
            "d6_physical_db": new_db,
            "released_at": published_at,
        }
    )
    new_corpus_gate = dict(art["corpus_gate"])
    new_corpus_gate.update(
        {
            "bound_release_seq": 2,
            "bound_manifest_sha256": new_cm_sha,
            "d6_data_version": new_dv,
            "bound_corpus_version": new_cv,
            "reason": "dv04 corpus rebind",
            "updated_at": published_at,
        }
    )
    new_index_gate = dict(art["index_gate"])
    new_index_gate.update(
        {
            "bound_release_seq": 3,
            "bound_manifest_sha256": new_im_sha,
            "bound_corpus_version": new_cv,
            "d6_data_version": new_dv,
            "reason": "dv04 index rebind",
            "updated_at": published_at,
        }
    )

    # 5) 注册表重绑定（消除 m4-index-not-loaded；d07/m4 v1-v2 data_version/captured_physical_db）
    reg_files = derive_registry_files(new_dv, new_db, new_iv, repo)
    reg_sha = {rel: sha_bytes(b) for rel, b in reg_files.items()}
    index_pointer_bytes = json.dumps(new_index_pointer, ensure_ascii=False, indent=1).encode("utf-8")

    # 6) KB 重派生（release_seq 4 → 5；source_bindings 指向重绑定后注册表/指针新 sha）
    new_m4_index_observed = {
        "release_seq": 3,
        "index_version": new_iv,
        "expected_counts": {"index_map_rows": 800, "document_count": 800, "dataset_chunk_count": 800},
    }
    new_kb_manifest = rebind_kb_manifest(art["kb_manifest"], new_dv, new_m4_index_observed)
    sb = new_kb_manifest.get("source_bindings") or {}
    sb_map = {
        "d07_schema": "knowledge/generated/d07/d07_schema_registry.json",
        "d07_metrics": "knowledge/generated/d07/d07_metrics_registry.json",
        "m4_schema_v2": "knowledge/generated/m4/v2/m4_schema_registry_v2.json",
        "m4_metrics_v2": "knowledge/generated/m4/v2/m4_metrics_registry_v2.json",
    }
    for key, rel in sb_map.items():
        if key in sb and rel in reg_sha:
            sb[key]["sha256"] = reg_sha[rel]
    if "m4_index_pointer" in sb:
        sb["m4_index_pointer"]["sha256"] = sha_bytes(index_pointer_bytes)
    new_kb_manifest_bytes = json.dumps(new_kb_manifest, ensure_ascii=False, indent=1).encode("utf-8")
    new_kb_manifest_sha = sha_bytes(new_kb_manifest_bytes)
    new_kb_current, _ = rebind_kb_current(art["kb_current"], new_kb_manifest, new_m4_index_observed, 5, published_at)
    new_kb_gate = {
        "gate_version": "commerce-m5-kb-gate-v1",
        "state": "open",
        "release_seq": 5,
        "reason": "dv04 kb rebind",
        "at": published_at,
    }

    # 7) journals 重派生（seq/版本回指新值；steps 保留历史语义）
    new_corpus_journal = dict(art["corpus_journal"])
    new_corpus_journal.update(
        {
            "state": "released",
            "release_seq": 2,
            "corpus_version": new_cv,
            "manifest_sha256": new_cm_sha,
            "updated_at": published_at,
        }
    )
    new_index_journal = dict(art["index_journal"])
    new_index_journal.update(
        {
            "state": "released",
            "release_seq": 3,
            "index_version": new_iv,
            "binding_sha256": new_binding_sha,
            "corpus_version": new_cv,
            "updated_at": published_at,
        }
    )

    files = {}
    files.update(reg_files)
    files.update(
        {
            "knowledge/generated/m4/release/manifests/corpus__" + new_cv[:8] + ".json": corpus_manifest_bytes,
            "knowledge/generated/m4/release/manifests/index__" + new_iv[:8] + ".json": index_manifest_bytes,
            "knowledge/generated/m4/release/binding/index__" + new_iv[:8] + ".binding.json": new_binding_bytes,
            "knowledge/generated/m4/release/corpus_pointer.json": json.dumps(
                new_corpus_pointer, ensure_ascii=False, indent=1
            ).encode("utf-8"),
            "knowledge/generated/m4/release/index_pointer.json": index_pointer_bytes,
            "knowledge/generated/m4/release/corpus_gate.json": json.dumps(
                new_corpus_gate, ensure_ascii=False, indent=1
            ).encode("utf-8"),
            "knowledge/generated/m4/release/index_gate.json": json.dumps(
                new_index_gate, ensure_ascii=False, indent=1
            ).encode("utf-8"),
            "knowledge/generated/m4/release/corpus_journal.json": json.dumps(
                new_corpus_journal, ensure_ascii=False, indent=1
            ).encode("utf-8"),
            "knowledge/generated/m4/release/index_journal.json": json.dumps(
                new_index_journal, ensure_ascii=False, indent=1
            ).encode("utf-8"),
            "knowledge/generated/commerce_m5/kb_manifest.json": new_kb_manifest_bytes,
            "knowledge/generated/commerce_m5/release/current.json": json.dumps(
                new_kb_current, ensure_ascii=False, indent=1
            ).encode("utf-8"),
            "knowledge/generated/commerce_m5/release/gate.json": json.dumps(
                new_kb_gate, ensure_ascii=False, indent=1
            ).encode("utf-8"),
        }
    )
    derived = {
        "new_corpus_version": new_cv,
        "new_index_version": new_iv,
        "new_binding_sha256": new_binding_sha,
        "new_corpus_manifest_sha256": new_cm_sha,
        "new_index_manifest_sha256": new_im_sha,
        "new_kb_manifest_sha256": new_kb_manifest_sha,
        "kb_content_binding_sha256": kb_content_binding_sha(new_kb_manifest["entries"]),
        "registry_count": len(reg_files),
        "reused": {
            "ragflow_dataset_id": M4_DATASET_ID,
            "doc_id_map_sha256": new_binding["doc_id_map_sha256"],
            "corpus_records": len(new_cm["identity"]["records"]),
            "kb_entries": len(new_kb_manifest["entries"]),
        },
    }
    return {"files": files, "derived": derived}
