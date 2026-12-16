# -*- coding: utf-8 -*-
"""commerce_m5 知识 Reader（M5-01 所有权）：Planner 可用的版本可核业务知识查询接口。

- 只读消费 knowledge/generated/commerce_m5/release（current/gate/manifest 独立状态；不碰 M4 路径）。
- 检索 = 候选约束（仅本 KB dataset + ktype 映射 docs），逐 chunk 回核头行四重判据 +
  manifest 条目一致 + body sha；越界/错版/漂移一律 fail-closed，绝不静默回查旧"电商"库。
- 知识不替代实际注册表/参数白名单：返回条目仅为语义参考，数值一律以受控执行面为准。
"""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
KB_RELEASE = REPO / "knowledge/generated/commerce_m5/release"
KB_MANIFEST = REPO / "knowledge/generated/commerce_m5/kb_manifest.json"
KTYPES = ("schema", "metric", "method")


class KnowledgeNotReady(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _sha(t: str) -> str:
    import hashlib
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def load_state() -> dict:
    """current+gate+manifest 三方一致才返回；任一缺失/错版/漂移 → KnowledgeNotReady。"""
    import commerce_knowledge_release as rel
    cur = rel.read_current()
    gate = rel.read_gate()
    if not cur or cur.get("state") != "released":
        raise KnowledgeNotReady("KNOWLEDGE_NOT_READY", "current 缺失或未 released")
    if not gate or gate.get("state") != "open" or gate.get("release_seq") != cur.get("release_seq"):
        raise KnowledgeNotReady("KNOWLEDGE_GATE_CLOSED", f"gate={gate}")
    if not KB_MANIFEST.exists():
        raise KnowledgeNotReady("KNOWLEDGE_MANIFEST_MISSING", "kb_manifest.json 缺失")
    manifest = json.loads(KB_MANIFEST.read_text(encoding="utf-8"))
    import hashlib
    m_sha = hashlib.sha256(KB_MANIFEST.read_bytes()).hexdigest()  # 字节级：与 manifest_file_sha256 同源
    if m_sha != cur.get("manifest_sha256"):
        raise KnowledgeNotReady("KNOWLEDGE_MANIFEST_DRIFT",
                                 f"live={m_sha[:12]}… pointer={str(cur.get('manifest_sha256'))[:12]}…")
    if manifest.get("kb_version") != cur.get("kb_version"):
        raise KnowledgeNotReady("KNOWLEDGE_VERSION_MISMATCH",
                                 f"manifest={manifest.get('kb_version')} pointer={cur.get('kb_version')}")
    return {"pointer": cur, "gate": gate, "manifest": manifest}


def _rf():
    import commerce_knowledge_release as rel
    return rel.make_client()


class CommerceKnowledge:
    """Planner 面向的知识查询：query(knowledge_type, question) → entries+provenance/failure。"""

    def __init__(self, rf=None):
        self.state = load_state()
        self.pointer = self.state["pointer"]
        self.manifest = self.state["manifest"]
        self.rf = rf  # 延迟连接（离线单测注入）

    def capabilities(self) -> dict:
        by_type = {}
        for e in self.manifest["entries"]:
            by_type.setdefault(e["ktype"], []).append(e["entry_id"])
        return {"kb_version": self.pointer["kb_version"], "release_seq": self.pointer["release_seq"],
                 "dataset_id": self.pointer["dataset_id"], "knowledge_types": sorted(by_type),
                 "entry_count": len(self.manifest["entries"]),
                 "data_version": self.pointer.get("data_version"),
                 "note": "知识仅为语义参考；不替代注册表/参数白名单/受控执行面"}

    def _doc_ids_for(self, ktype: str | None) -> list[str]:
        bindings = self._bindings()
        if ktype in (None, "all"):
            return [b["doc_id"] for b in bindings.values()]
        return [b["doc_id"] for b in bindings.values() if b["ktype"] == ktype]

    def _bindings(self) -> dict:
        return self.pointer.get("bindings") or {}

    def query(self, knowledge_type: str, question: str, *, top_k: int = 5,
               similarity_threshold: float = 0.2) -> dict:
        if knowledge_type not in KTYPES + ("all",):
            raise KnowledgeNotReady("BAD_KNOWLEDGE_TYPE", knowledge_type)
        if not question or not question.strip():
            raise KnowledgeNotReady("EMPTY_QUESTION", "question 为空")
        if not (1 <= int(top_k) <= 30):
            raise KnowledgeNotReady("BAD_TOP_K", str(top_k))
        doc_ids = self._doc_ids_for(knowledge_type)
        if not doc_ids:
            return self._empty(knowledge_type, "该知识类型无条目（本地空条件，未发送请求）")
        entries_by_id = {e["entry_id"]: e for e in self.manifest["entries"]}
        if self.rf is None:
            self.rf = _rf()
        chunks = self.rf.retrieve(dataset_ids=[self.pointer["dataset_id"]], question=question,
                                   document_ids=doc_ids, top_k=int(top_k), page=1,
                                   page_size=int(top_k),
                                   similarity_threshold=float(similarity_threshold),
                                   vector_similarity_weight=0.3)
        bindings = self._bindings()
        by_doc = {b["doc_id"]: eid for eid, b in bindings.items()}
        out, violations = [], []
        for c in chunks or []:
            doc_id = getattr(c, "document_id", None)
            cid = getattr(c, "id", None)
            content = getattr(c, "content", "") or ""
            eid = by_doc.get(doc_id)
            if eid is None:
                violations.append({"kind": "unknown_document", "chunk_id": cid})
                continue
            first, _, body = content.partition("\n")
            head = commerce_header_parse(first)
            if head is None:
                violations.append({"kind": "chunk_header_invalid", "chunk_id": cid})
                continue
            entry = entries_by_id.get(head.get("entry_id"))
            if entry is None:
                violations.append({"kind": "entry_not_in_manifest", "chunk_id": cid,
                                    "entry_id": head.get("entry_id")})
                continue
            if head.get("kb_version") != self.pointer["kb_version"] \
                    or head.get("content_sha256") != entry["content_sha256"] \
                    or _sha(body) != entry["content_sha256"] \
                    or head.get("ktype") != entry["ktype"]:
                violations.append({"kind": "content_or_version_mismatch", "chunk_id": cid,
                                    "entry_id": head.get("entry_id")})
                continue
            out.append({"entry_id": entry["entry_id"], "ktype": entry["ktype"],
                         "title": entry.get("title"),
                         "content_sha256": entry["content_sha256"],
                         "text": body,
                         "logical_source_id": entry.get("logical_source_id"),
                         "source_path": entry.get("source_path"),
                         "versions": entry.get("versions"),
                         "similarity": getattr(c, "similarity", None)})
        if violations:
            raise KnowledgeNotReady("KNOWLEDGE_EVIDENCE_FAILCLOSED",
                                     f"{len(violations)} violations, first={violations[0]}")
        result = {"status": "ok", "knowledge_type": knowledge_type,
                   "entries": out, "failure": None,
                   "provenance": {"kb_version": self.pointer["kb_version"],
                                   "release_seq": self.pointer["release_seq"],
                                   "dataset_id": self.pointer["dataset_id"],
                                   "manifest_sha256": self.pointer["manifest_sha256"],
                                   "data_version": self.pointer.get("data_version"),
                                   "scope_statement": "仅本 KB dataset 检索；不回查旧 KB/评测语料"}}
        if not out:
            result["note"] = "无命中（诚实空结果；不回退其他知识源）"
        return result

    def _empty(self, ktype: str, note: str) -> dict:
        return {"status": "ok", "knowledge_type": ktype, "entries": [], "failure": None,
                 "note": note,
                 "provenance": {"kb_version": self.pointer["kb_version"],
                                 "release_seq": self.pointer["release_seq"],
                                 "dataset_id": self.pointer["dataset_id"],
                                 "manifest_sha256": self.pointer["manifest_sha256"],
                                 "data_version": self.pointer.get("data_version"),
                                 "scope_statement": "本地空条件；未发送请求"}}


def commerce_header_parse(first_line: str) -> dict | None:
    import commerce_knowledge_release as rel
    return rel.parse_chunk_header(first_line or "")
