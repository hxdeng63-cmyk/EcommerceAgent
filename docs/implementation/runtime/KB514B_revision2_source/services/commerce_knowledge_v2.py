# -*- coding: utf-8 -*-
"""KB514B — 新命名空间知识 reader v2（新模块；不改 services/commerce_knowledge.py 等既有受管文件）。

只消费本新 namespace（knowledge/generated/commerce_kb_514/）内已 released 的不可变 bundle：
  <namespace_dir>/bundles/<kb_version>/{entry_manifest.json, entries.json, chunks.json}
  <namespace_dir>/release/{current.json, gate.json, journal.jsonl}

load_bundle(namespace_dir) — 读前全链校验（任一不符 → KnowledgeNotReady，fail-closed）：
  current.state=released ∧ gate.state=open ∧ gate.release_seq==current.release_seq ∧ current.kb_version 相等
  ∧ manifest 文件字节 sha==current.manifest_sha256 ∧ manifest.publish_ready is True ∧ manifest.released is True
  ∧ dataset_id/name 一致 ∧ entry_count==len(entries) ∧ entries_sha256/chunks_sha256 复算相等
  ∧ index_reference（index_version/corpus_version/dataset_id）与 current 一致。
  draft（publish_ready=false）或无 release 文件 → 不可读成 released。

CommerceKnowledgeV2(namespace_dir, rf=None).query(knowledge_type, question, *, top_k=5, similarity_threshold=0.2)
  — 仅本 dataset + 按 ktype 绑定的 docs；逐 chunk 回核头四重判据（entry_id/ktype/kb_version/content_sha256）
  ∧ body sha == manifest content_sha256 ∧ chunk 属于该 entry 绑定的 doc；任一违例 fail-closed。
  query 后再次 load 全链（磁盘状态漂移 → 丢弃结果）。网络错误原样保留失败（不空成功）。
  真实 RF 接口签名来自既有 commerce_knowledge.py：rf.retrieve(dataset_ids, question, document_ids, top_k,
  page, page_size, similarity_threshold, vector_similarity_weight)；chunk 对象 .id/.document_id/.content/.similarity。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

KTYPES = ("schema", "metric", "method")
MAX_TOP_K = 30
POINTER_VERSION = "commerce-kb-pointer-v2"
MANIFEST_VERSION_PREFIX = "commerce-kb-514-"
_HEX64 = frozenset("0123456789abcdef")


class KnowledgeNotReady(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail = code, detail


def _sha(t: str) -> str:
    return hashlib.sha256((t or "").encode("utf-8")).hexdigest()


def _sha_b(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _is_hex64(s) -> bool:
    return isinstance(s, str) and len(s) == 64 and all(c in _HEX64 for c in s)


def _read_json(p: Path, what: str) -> dict:
    if not p.is_file():
        raise KnowledgeNotReady("FILE_MISSING", what)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise KnowledgeNotReady("FILE_CORRUPT", f"{what}:{type(e).__name__}") from None


def _safe_child(base: Path, rel: str) -> Path:
    """命名空间内路径：kb_version 只允许 [a-z0-9-]，杜绝路径穿越。"""
    p = (base / rel).resolve()
    if not str(p).startswith(str(base.resolve())):
        raise KnowledgeNotReady("PATH_ESCAPE", rel)
    return p


_KBVER_OK = __import__("re").compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def load_bundle(namespace_dir) -> dict:
    """读侧全链校验；返回 {pointer, gate, manifest, entries, entry_by_id, bindings, namespace_dir}。"""
    nd = Path(namespace_dir).resolve()
    if not nd.is_dir():
        raise KnowledgeNotReady("NAMESPACE_DIR_INVALID", nd.name)
    cur = _read_json(nd / "release" / "current.json", "current.json")
    gate = _read_json(nd / "release" / "gate.json", "gate.json")
    if cur.get("pointer_version") != POINTER_VERSION:
        raise KnowledgeNotReady("POINTER_VERSION_INVALID", str(cur.get("pointer_version")))
    if cur.get("state") != "released" or cur.get("gate") != "open":
        raise KnowledgeNotReady("KNOWLEDGE_NOT_READY", f"state={cur.get('state')} gate={cur.get('gate')}")
    if gate.get("state") != "open" or gate.get("release_seq") != cur.get("release_seq"):
        raise KnowledgeNotReady("KNOWLEDGE_GATE_CLOSED", f"gate={gate.get('state')} seq={gate.get('release_seq')}")
    if not _is_hex64(cur.get("manifest_sha256")):
        raise KnowledgeNotReady("POINTER_SHAPE_INVALID", "manifest_sha256 必须 64hex")
    kb_version = cur.get("kb_version") or ""
    if not _KBVER_OK.fullmatch(kb_version):
        raise KnowledgeNotReady("KB_VERSION_INVALID", kb_version)
    bdir = _safe_child(nd / "bundles", kb_version)
    manifest = _read_json(bdir / "entry_manifest.json", "entry_manifest.json")
    if _sha_b((bdir / "entry_manifest.json").read_bytes()) != cur.get("manifest_sha256"):
        raise KnowledgeNotReady("KNOWLEDGE_MANIFEST_DRIFT", "manifest 字节 sha != current.manifest_sha256")
    if manifest.get("kb_version") != kb_version:
        raise KnowledgeNotReady("KNOWLEDGE_VERSION_MISMATCH", f"{manifest.get('kb_version')} != {kb_version}")
    if manifest.get("publish_ready") is not True or manifest.get("released") is not True:
        raise KnowledgeNotReady("DRAFT_NOT_READABLE", "publish_ready/released 不为 true（draft 不可读成 released）")
    if manifest.get("manifest_version") != MANIFEST_VERSION_PREFIX + "manifest-v1":
        raise KnowledgeNotReady("MANIFEST_VERSION_INVALID", str(manifest.get("manifest_version")))
    if manifest.get("dataset_id") != cur.get("dataset_id") or manifest.get("dataset_name") != cur.get("dataset_name"):
        raise KnowledgeNotReady("DATASET_BINDING_MISMATCH", "manifest vs current dataset")
    if not cur.get("dataset_id") or not cur.get("dataset_name"):
        raise KnowledgeNotReady("DATASET_BINDING_MISSING", "current 缺 dataset_id/name")
    entries = _read_json(bdir / "entries.json", "entries.json")
    chunks = _read_json(bdir / "chunks.json", "chunks.json")
    if not isinstance(entries, list) or not isinstance(chunks, list):
        raise KnowledgeNotReady("ENTRIES_SHAPE_INVALID", "entries/chunks 必须为 list")
    if manifest.get("entries_sha256") != _sha(json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":"))):
        raise KnowledgeNotReady("ENTRIES_SHA_MISMATCH", "entries.json 规范 sha != manifest")
    if manifest.get("chunks_sha256") != _sha(json.dumps(chunks, ensure_ascii=False, sort_keys=True, separators=(",", ":"))):
        raise KnowledgeNotReady("CHUNKS_SHA_MISMATCH", "chunks.json 规范 sha != manifest")
    if cur.get("entry_count") != len(entries) or manifest.get("counts", {}).get("total") != len(entries):
        raise KnowledgeNotReady("ENTRY_COUNT_MISMATCH", f"current={cur.get('entry_count')} manifest={manifest.get('counts', {}).get('total')} actual={len(entries)}")
    idx = manifest.get("index_reference") or {}
    for k in ("index_version", "corpus_version"):
        if not _is_hex64(idx.get(k)) or idx.get(k) != (cur.get("index_reference") or {}).get(k):
            raise KnowledgeNotReady("INDEX_REFERENCE_MISMATCH", k)
    if idx.get("dataset_id") != cur.get("index_reference", {}).get("dataset_id"):
        raise KnowledgeNotReady("INDEX_REFERENCE_MISMATCH", "index dataset_id")
    by_id = {}
    for e in entries:
        eid = e.get("entry_id")
        if not eid or eid in by_id:
            raise KnowledgeNotReady("ENTRY_ID_INVALID_OR_DUP", str(eid))
        if e.get("ktype") not in KTYPES:
            raise KnowledgeNotReady("KTYPE_INVALID", f"{eid}:{e.get('ktype')}")
        if not _is_hex64(e.get("content_sha256")):
            raise KnowledgeNotReady("CONTENT_SHA_INVALID", eid)
        if _sha(e.get("body")) != e["content_sha256"]:
            raise KnowledgeNotReady("BODY_SHA_MISMATCH", eid)
        by_id[eid] = e
    bindings = cur.get("bindings") or {}
    if set(bindings) != set(by_id):
        raise KnowledgeNotReady("BINDING_KEYSET_MISMATCH", "bindings != entries")
    for eid, b in bindings.items():
        if not b.get("doc_id") or not b.get("chunk_id") or b.get("content_sha256") != by_id[eid]["content_sha256"] or b.get("ktype") != by_id[eid]["ktype"]:
            raise KnowledgeNotReady("BINDING_INVALID", eid)
    chunk_by_id = {c.get("entry_id"): c for c in chunks if isinstance(c, dict)}
    for eid, e in by_id.items():
        c = chunk_by_id.get(eid)
        if c is None or c.get("content_sha256") != e["content_sha256"]:
            raise KnowledgeNotReady("CHUNK_MISSING_FOR_ENTRY", eid)
        first, _, body = (c.get("content") or "").partition("\n")
        head = parse_header(first)
        if head is None or head.get("entry_id") != eid or head.get("kb_version") != kb_version \
                or head.get("content_sha256") != e["content_sha256"] or head.get("ktype") != e["ktype"] or _sha(body) != e["content_sha256"]:
            raise KnowledgeNotReady("CHUNK_LOCAL_VERIFY_FAILED", eid)
    return {"pointer": cur, "gate": gate, "manifest": manifest, "entries": entries, "entry_by_id": by_id,
            "bindings": bindings, "namespace_dir": nd, "kb_version": kb_version}


def parse_header(first_line: str) -> dict | None:
    """头行：'[commerce_kb] entry_id=… | ktype=… | kb_version=… | content_sha256=…'；非本格式 → None。"""
    first = (first_line or "").strip()
    if not first.startswith("[commerce_kb]"):
        return None
    out = {}
    for part in first[len("[commerce_kb]"):].split("|"):
        if "=" not in part:
            return None
        k, v = part.strip().split("=", 1)
        out[k.strip()] = v.strip()
    for k in ("entry_id", "ktype", "kb_version", "content_sha256"):
        if k not in out:
            return None
    return out


class CommerceKnowledgeV2:
    """新命名空间知识查询：只读 released bundle；来源可追溯；fail-closed。"""

    def __init__(self, namespace_dir, rf=None):
        self.state = load_bundle(namespace_dir)
        self.namespace_dir = self.state["namespace_dir"]
        self.pointer = self.state["pointer"]
        self.rf = rf                                       # 注入客户端（离线单测）；缺省延迟构造真实有界客户端

    def _rf(self):
        if self.rf is None:
            from commerce_knowledge_release import make_client   # 既有已核有界 transport（只在真实检索时构造）
            self.rf = make_client()
        return self.rf

    def capabilities(self) -> dict:
        by_type = {}
        for e in self.state["entries"]:
            by_type.setdefault(e["ktype"], []).append(e["entry_id"])
        return {"kb_version": self.pointer["kb_version"], "release_seq": self.pointer["release_seq"],
                "dataset_id": self.pointer["dataset_id"], "knowledge_types": sorted(by_type),
                "entry_count": len(self.state["entries"]), "namespace": "kb514",
                "note": "知识仅为语义参考；不替代注册表/参数白名单/受控执行面"}

    def _doc_ids_for(self, ktype: str | None) -> list[str]:
        b = self.state["bindings"]
        if ktype in (None, "all"):
            return [x["doc_id"] for x in b.values()]
        return [x["doc_id"] for x in b.values() if x["ktype"] == ktype]

    def query(self, knowledge_type: str, question: str, *, top_k: int = 5, similarity_threshold: float = 0.2) -> dict:
        if knowledge_type not in KTYPES + ("all",):
            raise KnowledgeNotReady("BAD_KNOWLEDGE_TYPE", str(knowledge_type))
        if not question or not str(question).strip():
            raise KnowledgeNotReady("EMPTY_QUESTION", "question 为空")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
            raise KnowledgeNotReady("BAD_TOP_K", f"{top_k!r}; 1..{MAX_TOP_K}")
        try:
            st = float(similarity_threshold)
        except (TypeError, ValueError):
            raise KnowledgeNotReady("BAD_THRESHOLD", repr(similarity_threshold)) from None
        if not (0.0 <= st <= 1.0):
            raise KnowledgeNotReady("BAD_THRESHOLD", f"{st}; 0..1")
        p = self.pointer
        doc_ids = self._doc_ids_for(knowledge_type)
        prov = {"kb_version": p["kb_version"], "release_seq": p["release_seq"], "dataset_id": p["dataset_id"],
                "manifest_sha256": p["manifest_sha256"], "namespace": "kb514",
                "index_reference": {k: p.get("index_reference", {}).get(k) for k in ("index_version", "corpus_version", "dataset_id")},
                "scope_statement": "仅本 KB dataset 检索；不回查旧 commerce_m5 KB / M4 评论语料"}
        if not doc_ids:
            return {"status": "ok", "knowledge_type": knowledge_type, "entries": [], "failure": None,
                    "note": "该知识类型无条目（本地空条件，未发送请求）", "provenance": prov}
        by_doc = {b["doc_id"]: eid for eid, b in self.state["bindings"].items()}
        try:
            chunks = self._rf().retrieve(dataset_ids=[p["dataset_id"]], question=question, document_ids=doc_ids,
                                         top_k=int(top_k), page=1, page_size=int(top_k),
                                         similarity_threshold=st, vector_similarity_weight=0.3)
        except KnowledgeNotReady:
            raise
        except Exception as e:                                  # 网络错误：保留失败，不空成功
            raise KnowledgeNotReady("RETRIEVE_FAILED", f"{type(e).__name__}: {str(e)[:120]}") from None
        # 查询后全链重校验：磁盘状态漂移 → 丢弃结果
        after = load_bundle(self.namespace_dir)
        if after["pointer"] != self.state["pointer"] or after["manifest"] != self.state["manifest"]:
            raise KnowledgeNotReady("KB_DRIFT_DURING_QUERY", "query 期间 bundle 指针/manifest 变化；结果已丢弃")
        entries_by_id = self.state["entry_by_id"]
        out, violations = [], []
        for c in chunks or []:
            doc_id = getattr(c, "document_id", None)
            cid = getattr(c, "id", None)
            content = getattr(c, "content", "") or ""
            eid = by_doc.get(doc_id)
            if eid is None:
                violations.append({"kind": "unknown_document", "chunk_id": cid}); continue
            first, _, body = content.partition("\n")
            head = parse_header(first)
            if head is None:
                violations.append({"kind": "chunk_header_invalid", "chunk_id": cid}); continue
            entry = entries_by_id.get(head.get("entry_id"))
            if entry is None:
                violations.append({"kind": "entry_not_in_manifest", "chunk_id": cid, "entry_id": head.get("entry_id")}); continue
            if head.get("entry_id") != eid:
                violations.append({"kind": "chunk_entry_doc_mismatch", "chunk_id": cid, "entry_id": head.get("entry_id")}); continue
            if head.get("kb_version") != p["kb_version"] or head.get("content_sha256") != entry["content_sha256"] \
                    or _sha(body) != entry["content_sha256"] or head.get("ktype") != entry["ktype"]:
                violations.append({"kind": "content_or_version_mismatch", "chunk_id": cid, "entry_id": eid}); continue
            out.append({"entry_id": eid, "ktype": entry["ktype"], "title": entry.get("title"),
                        "content_sha256": entry["content_sha256"], "text": body,
                        "code": entry.get("code"), "metric_id": entry.get("metric_id"),
                        "backend": entry.get("backend"), "backend_sha256": entry.get("backend_sha256"),
                        "similarity": getattr(c, "similarity", None)})
        if violations:
            raise KnowledgeNotReady("KNOWLEDGE_EVIDENCE_FAILCLOSED", f"{len(violations)} violations, first={violations[0]}")
        result = {"status": "ok", "knowledge_type": knowledge_type, "entries": out, "failure": None, "provenance": prov}
        if not out:
            result["note"] = "无命中（诚实空结果；不回退其他知识源）"
        return result
