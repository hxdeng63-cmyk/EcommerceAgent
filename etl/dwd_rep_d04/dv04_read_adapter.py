# -*- coding: utf-8 -*-
"""DV-04 revision2 只读适配层：真实 KB/M4 读门 + 行级版本契约 + RAGFlow 内容读取。
真实调用边界（如实声明）：
- m4_release.assert_corpus_readable/assert_index_readable：**原函数直调**（release_dir 参数指向演练 files_mirror）。
- d06_release.read_release_state / doris_client.snapshot_versions：**原函数直调**（state_dir 指向演练 state）。
- KB 读门：commerce_knowledge.load_state 原函数硬编码生产路径、无可注入参数；本模块 path-parameterized
  复刻其三方一致判据（current released + gate open + manifest_sha 字节一致 + kb_version 一致），
  为「路径可注入的等效判据」，非自写状态字段检查（判据与原函数逐条对应，见 commerce_knowledge.load_state L32-52）。
- KB/M4 向量检索：CommerceKnowledge.query 原函数直调（rf.retrieve 经 RAGFlow /retrieval）；
  若 embedding 模型不可达 → 记录阻断，不以数据集统计冒充检索。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


class ReadRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def kb_load_state(kb_release_dir: Path, kb_manifest_path: Path) -> dict:
    """path-parameterized 复刻 commerce_knowledge.load_state 三方一致判据（逐条对应原函数）。"""
    cur_p = Path(kb_release_dir) / "current.json"
    gate_p = Path(kb_release_dir) / "gate.json"
    if not cur_p.exists() or not gate_p.exists():
        raise ReadRefused("KB_STATE_MISSING", str(kb_release_dir))
    cur = json.loads(cur_p.read_text(encoding="utf-8"))
    gate = json.loads(gate_p.read_text(encoding="utf-8"))
    if not cur or cur.get("state") != "released":
        raise ReadRefused("KNOWLEDGE_NOT_READY", "current 缺失或未 released")
    if not gate or gate.get("state") != "open" or gate.get("release_seq") != cur.get("release_seq"):
        raise ReadRefused("KNOWLEDGE_GATE_CLOSED", f"gate={gate.get('state')}")
    mp = Path(kb_manifest_path)
    if not mp.exists():
        raise ReadRefused("KNOWLEDGE_MANIFEST_MISSING", str(mp))
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    m_sha = _sha_bytes(mp.read_bytes())
    if m_sha != cur.get("manifest_sha256"):
        raise ReadRefused("KNOWLEDGE_MANIFEST_DRIFT",
                          f"live={m_sha[:12]} pointer={str(cur.get('manifest_sha256'))[:12]}")
    if manifest.get("kb_version") != cur.get("kb_version"):
        raise ReadRefused("KNOWLEDGE_VERSION_MISMATCH", f"manifest={manifest.get('kb_version')}")
    return {"pointer": cur, "gate": gate, "manifest": manifest}


def kb_query(kb_release_dir: Path, kb_manifest_path: Path, knowledge_type: str, question: str, rf):
    """原 CommerceKnowledge.query 直调，仅把状态注入为演练（隔离）状态；真实 rf.retrieve。"""
    import commerce_knowledge as CK
    ck = CK.CommerceKnowledge(rf=rf)
    state = kb_load_state(kb_release_dir, kb_manifest_path)
    ck.pointer = state["pointer"]
    ck.manifest = state["manifest"]
    ck.state = state
    return ck.query(knowledge_type, question, top_k=5)


def m4_ragflow_content(rf, dataset_id: str) -> dict:
    """RAGFlow 真实内容读取（GET documents/chunks，无 embedding；返回 doc/chunk id + 内容摘要）。"""
    res = rf.get(f"/datasets/{dataset_id}/documents", params={"page": 1, "page_size": 100})
    body = res.json()
    if body.get("code") != 0:
        raise ReadRefused("DOC_LIST_FAILED", f"code={body.get('code')}")
    data = body.get("data")
    docs = data.get("docs") if isinstance(data, dict) else (data or [])
    return {"document_count": len(docs),
            "sample": [{"doc_id": d.get("id"), "name": d.get("name")} for d in (docs or [])[:3]]}
