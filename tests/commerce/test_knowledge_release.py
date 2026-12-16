# -*- coding: utf-8 -*-
"""M5-01 离线测试：发布器 caller 级故障/幂等 + Reader 负例（零真实网络/零真实服务）。

fake rf 模式同 M4-04 root probe：进程内合成对象 + TransportUnknownOutcome 注入。
运行：.venv/Scripts/python.exe -m pytest tests/commerce/test_knowledge_release.py -q
     或直接 python tests/commerce/test_knowledge_release.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import commerce_knowledge_release as rel  # noqa: E402
from m4_ragflow_transport import TransportUnknownOutcome  # noqa: E402

KEY = "metric:m16_order_bad_review_rate"


def make_entry(entry_id=KEY, ktype="metric", csha=None, body=None):
    body = body or ["定义：测试条目。", "禁止：MAX(score)。"]
    body = [b for b in body]
    import hashlib
    csha = csha or hashlib.sha256("\n".join(body).encode("utf-8")).hexdigest()
    return {"entry_id": entry_id, "ktype": ktype, "content_sha256": csha,
             "body_lines": body}


class Chunk:
    def __init__(self, cid, content):
        self.id, self.content = cid, content


class FakeRF:
    """可编程 fake：POST 结果可选 commit 行为；记录事件/计数。"""

    def __init__(self, mode="normal"):
        self.mode = mode
        self.events, self.adds, self.dataset_posts, self.doc_posts = [], 0, 0, 0
        self.datasets = [{"id": "ds-old-1", "name": "电商", "document_count": 13, "chunk_count": 217068}]
        self.docs = {}
        self.next_id = 100

    def _id(self):
        self.next_id += 1
        return f"syn-{self.next_id}"

    def get(self, path, params=None):
        self.events.append("GET " + path)
        if path == "/datasets":
            return types.SimpleNamespace(json=lambda: {"code": 0, "data": list(self.datasets)})
        if path.startswith("/datasets/") and path.endswith("/documents"):
            ds = path.split("/")[2]
            docs = self.docs.get(ds, [])
            return types.SimpleNamespace(json=lambda: {"code": 0, "data": {"docs": list(docs)}})
        if "/chunks" in path:
            ds, doc = path.split("/")[2], path.split("/")[4]
            chunks = self.docs.get(ds + "/" + doc, [])
            payload = [{"id": c.id, "content": c.content} for c in chunks]
            return types.SimpleNamespace(json=lambda: {"code": 0, "data": {"chunks": payload}})
        raise AssertionError("unexpected GET " + path)

    def post(self, path, json=None, stream=False, files=None):
        self.events.append("POST " + path)
        if path == "/datasets":
            self.dataset_posts += 1
            if self.mode == "dataset_unknown_then_committed":
                ds = {"id": self._id(), "name": rel.DATASET_NAME,
                       "document_count": 0, "chunk_count": 0}
                self.datasets.append(ds)
                raise TransportUnknownOutcome("POST_UNKNOWN", "synthetic lost response")
            if self.mode == "dataset_unknown_not_committed":
                raise TransportUnknownOutcome("POST_UNKNOWN", "synthetic lost response")
            ds = {"id": self._id(), "name": json["name"], "document_count": 0, "chunk_count": 0}
            self.datasets.append(ds)
            return types.SimpleNamespace(json=lambda: {"code": 0, "data": {"id": ds["id"]}})
        if path.endswith("/documents"):
            self.doc_posts += 1
            ds = path.split("/")[2]
            name = files[0][1][0] if files else (json or {}).get("name")
            doc = {"id": self._id(), "name": name}
            self.docs.setdefault(ds, []).append(doc)
            self.docs.setdefault(ds + "/" + doc["id"], [])
            return types.SimpleNamespace(json=lambda: {"code": 0, "data": {"list": [doc]}})
        if path.endswith("/chunks"):
            self.adds += 1
            ds, doc = path.split("/")[2], path.split("/")[4]
            store = self.docs.setdefault(ds + "/" + doc, [])
            content = json["content"]
            commit = not (self.mode == "chunk_unknown_not_committed")
            if commit:
                store.append(Chunk(f"chk-{self.adds}", content))
            if self.adds == 1 and self.mode in ("chunk_unknown_lost_response",
                                                  "chunk_unknown_not_committed"):
                raise TransportUnknownOutcome("POST_UNKNOWN", "synthetic lost response")
            return types.SimpleNamespace(json=lambda: {"code": 0})
        raise AssertionError("unexpected POST " + path)

    def delete(self, path, json):
        self.events.append("DELETE " + path)
        ds, doc = path.split("/")[2], path.split("/")[4]
        ids = (json or {}).get("chunk_ids", []) if isinstance(json, dict) else (json or [])
        store = self.docs.setdefault(ds + "/" + doc, [])
        store[:] = [c for c in store if c.id not in ids]
        return types.SimpleNamespace(json=lambda: {"code": 0})

    def retrieve(self, **kw):
        raise AssertionError("retrieve not expected in release tests")


def _manifest(tmp: Path) -> Path:
    entry = make_entry()
    m = {"manifest_version": "commerce-m5-kb-manifest-v1", "kb_version": rel.KB_VERSION,
          "built_at_utc": "test", "data_version": "dv", "entries": [entry]}
    p = tmp / "kb_manifest.json"
    p.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def _release_paths(tmp: Path):
    rel.MANIFEST_PATH = _manifest(tmp)
    rel.CURRENT_PATH = tmp / "current.json"
    rel.GATE_PATH = tmp / "gate.json"
    rel.JOURNAL_PATH = tmp / "journal.jsonl"
    rel.PRE_PUBLISH_BASELINE = tmp / "pre_datasets.json"
    rel.RELEASE_DIR = tmp


# ---------- 发布器故障/幂等 ----------

def test_dataset_unknown_outcome_reconciles_without_blind_retry():
    rf = FakeRF(mode="dataset_unknown_then_committed")
    ds_id = rel.ensure_dataset(rf, rel.DATASET_NAME)
    assert rf.dataset_posts == 1, "未知 outcome 后必须回读复用，不得二次 POST"
    assert any(d["id"] == ds_id for d in rf.datasets)


def test_dataset_unknown_not_committed_fails_closed():
    rf = FakeRF(mode="dataset_unknown_not_committed")
    try:
        rel.ensure_dataset(rf, rel.DATASET_NAME)
        raise AssertionError("必须 fail-closed")
    except rel.KnowledgeReleaseError as e:
        assert e.code == "DATASET_CREATE_UNKNOWN"
    assert rf.dataset_posts == 1


def test_chunk_commit_then_response_loss_reuses_single_good():
    rf = FakeRF(mode="chunk_unknown_lost_response")
    entry = make_entry()
    rf.post("/datasets/ds-x/documents", json={"name": "d.md"})
    doc_id = rf.docs["ds-x"][0]["id"]
    stats = {"chunks_added": 0, "stray_deleted": 0, "committed_unconfirmed_resolved": 0}
    cid = rel.ensure_chunk(rf, "ds-x", doc_id, entry, stats)
    assert rf.adds == 1, "提交态未知必须回读复用，禁止盲重发"
    assert stats["committed_unconfirmed_resolved"] == 1
    assert cid.startswith("chk-")


def test_chunk_unknown_not_committed_fails_closed():
    rf = FakeRF(mode="chunk_unknown_not_committed")
    entry = make_entry()
    rf.post("/datasets/ds-x/documents", json={"name": "d.md"})
    doc_id = rf.docs["ds-x"][0]["id"]
    stats = {"chunks_added": 0, "stray_deleted": 0, "committed_unconfirmed_resolved": 0}
    try:
        rel.ensure_chunk(rf, "ds-x", doc_id, entry, stats)
        raise AssertionError("必须 fail-closed")
    except rel.KnowledgeReleaseError as e:
        assert e.code == "CHUNK_ADD_UNKNOWN_OUTCOME"
    assert rf.adds == 1


def test_stray_deleted_then_created_and_idempotent_republish():
    rf = FakeRF(mode="normal")
    entry = make_entry()
    rf.post("/datasets/ds-x/documents", json={"name": "d.md"})
    doc_id = rf.docs["ds-x"][0]["id"]
    store = rf.docs["ds-x/" + doc_id]
    store.append(Chunk("chk-stray", Chunk("x", "").content or "junk"))
    stats = {"chunks_added": 0, "stray_deleted": 0, "committed_unconfirmed_resolved": 0}
    cid = rel.ensure_chunk(rf, "ds-x", doc_id, entry, stats)
    assert stats["stray_deleted"] == 1 and rf.adds == 1
    # 幂等重跑：不再 POST、不再删（fresh 计数器）
    stats2 = {"chunks_added": 0, "stray_deleted": 0, "committed_unconfirmed_resolved": 0}
    cid2 = rel.ensure_chunk(rf, "ds-x", doc_id, entry, stats2)
    assert rf.adds == 1 and stats2["stray_deleted"] == 0 and stats2["chunks_added"] == 0 and cid2 == cid


def test_publish_idempotent_short_circuit_and_old_kbs_guard():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        _release_paths(tmp)
        rf = FakeRF(mode="normal")
        rf.datasets[0] = {"id": rel.M4_DATASET_ID, "name": "m4_review_corpus_v1",
                           "document_count": 800, "chunk_count": 800}
        r1 = rel.publish(rf)
        assert r1["status"] == "published" and r1["release_seq"] == 1
        adds_after_first = rf.adds
        assert adds_after_first == 1
        r2 = rel.publish(rf)
        assert r2["status"] == "already_current" and rf.adds == adds_after_first, "同内容重发布必须零远端变更"


# ---------- Reader 负例 ----------

def _seed_state(tmp: Path, *, manifest_kb_version=rel.KB_VERSION,
                 pointer_kb_version=rel.KB_VERSION, gate="open"):
    entry = make_entry()
    manifest = {"manifest_version": "v", "kb_version": manifest_kb_version,
                 "entries": [entry]}
    mp = tmp / "kb_manifest.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    import hashlib
    m_sha = hashlib.sha256(mp.read_bytes()).hexdigest()
    cur = {"pointer_version": "v", "release_seq": 1, "state": "released", "gate": gate,
            "kb_version": pointer_kb_version, "manifest_sha256": m_sha,
            "dataset_id": "ds-kb", "bindings": {entry["entry_id"]: {
                "doc_id": "doc-1", "doc_name": "d.md", "chunk_id": "chk-1",
                "content_sha256": entry["content_sha256"], "ktype": entry["ktype"]}},
            "data_version": "dv"}
    (tmp / "current.json").write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    (tmp / "gate.json").write_text(json.dumps({"state": gate, "release_seq": 1}, ensure_ascii=False), encoding="utf-8")
    return entry, cur


class RetrieveRF:
    def __init__(self, chunks):
        self.chunks = chunks

    def retrieve(self, **kw):
        return self.chunks


def test_reader_happy_path_verifies_sha():
    import commerce_knowledge as ck
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        rel.MANIFEST_PATH = tmp / "kb_manifest.json"
        rel.CURRENT_PATH = tmp / "current.json"
        rel.GATE_PATH = tmp / "gate.json"
        ck.KB_MANIFEST = tmp / "kb_manifest.json"
        entry, cur = _seed_state(tmp)
        body = "\n".join(entry["body_lines"])
        header = (f"{rel.HEADER_TAG} entry_id={entry['entry_id']} | ktype={entry['ktype']}"
                   f" | kb_version={rel.KB_VERSION} | content_sha256={entry['content_sha256']}")
        rf = RetrieveRF([types.SimpleNamespace(document_id="doc-1", id="chk-1",
                                                content=header + "\n" + body, similarity=0.9)])
        k = ck.CommerceKnowledge(rf=rf)
        r = k.query("metric", "M16 分母口径是什么？", top_k=3)
        assert r["status"] == "ok" and r["entries"][0]["entry_id"] == entry["entry_id"]
        assert r["provenance"]["kb_version"] == rel.KB_VERSION


def test_reader_version_mismatch_rejected():
    import commerce_knowledge as ck
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        rel.MANIFEST_PATH = tmp / "kb_manifest.json"
        rel.CURRENT_PATH = tmp / "current.json"
        rel.GATE_PATH = tmp / "gate.json"
        ck.KB_MANIFEST = tmp / "kb_manifest.json"
        _seed_state(tmp, manifest_kb_version="commerce-m5-kb-v-OTHER",
                     pointer_kb_version=rel.KB_VERSION)
        try:
            ck.CommerceKnowledge()
            raise AssertionError("错版必须拒绝")
        except ck.KnowledgeNotReady as e:
            assert e.code == "KNOWLEDGE_VERSION_MISMATCH"


def test_reader_gate_closed_rejected():
    import commerce_knowledge as ck
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        rel.MANIFEST_PATH = tmp / "kb_manifest.json"
        rel.CURRENT_PATH = tmp / "current.json"
        rel.GATE_PATH = tmp / "gate.json"
        ck.KB_MANIFEST = tmp / "kb_manifest.json"
        _seed_state(tmp, gate="closed")
        try:
            ck.CommerceKnowledge()
            raise AssertionError("gate closed 必须拒绝")
        except ck.KnowledgeNotReady as e:
            assert e.code == "KNOWLEDGE_GATE_CLOSED"


def test_reader_unknown_document_fail_closed():
    import commerce_knowledge as ck
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        rel.MANIFEST_PATH = tmp / "kb_manifest.json"
        rel.CURRENT_PATH = tmp / "current.json"
        rel.GATE_PATH = tmp / "gate.json"
        ck.KB_MANIFEST = tmp / "kb_manifest.json"
        entry, cur = _seed_state(tmp)
        rf = RetrieveRF([types.SimpleNamespace(document_id="ghost-doc", id="chk-x",
                                                content="junk", similarity=0.9)])
        k = ck.CommerceKnowledge(rf=rf)
        try:
            k.query("metric", "q")
            raise AssertionError("未知 doc 必须 fail-closed")
        except ck.KnowledgeNotReady as e:
            assert e.code == "KNOWLEDGE_EVIDENCE_FAILCLOSED"


def test_reader_empty_ktype_local_short_circuit():
    import commerce_knowledge as ck
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        rel.MANIFEST_PATH = tmp / "kb_manifest.json"
        rel.CURRENT_PATH = tmp / "current.json"
        rel.GATE_PATH = tmp / "gate.json"
        ck.KB_MANIFEST = tmp / "kb_manifest.json"
        _seed_state(tmp)
        k = ck.CommerceKnowledge(rf=RetrieveRF([]))
        r = k.query("schema", "q")  # 绑定只有 metric 条目 → 本地空条件
        assert r["status"] == "ok" and r["entries"] == [] and "本地空条件" in r["note"]


def test_multiple_good_chunks_fail_closed_without_delete():
    rf = FakeRF(mode="normal")
    entry = make_entry()
    rf.post("/datasets/ds-x/documents", json={"name": "d.md"})
    doc_id = rf.docs["ds-x"][0]["id"]
    content = rel.format_chunk_content(entry)
    rf.docs["ds-x/" + doc_id] = [Chunk("chk-a", content), Chunk("chk-b", content)]
    stats = {"chunks_added": 0, "stray_deleted": 0, "committed_unconfirmed_resolved": 0}
    try:
        rel.ensure_chunk(rf, "ds-x", doc_id, entry, stats)
        raise AssertionError("多 good chunk 必须 fail-closed")
    except rel.KnowledgeReleaseError as e:
        assert e.code == "CHUNK_RECONCILE_FAILED"
    assert rf.adds == 0, "fail-closed 路径不得再创建"
    assert len(rf.docs["ds-x/" + doc_id]) == 2, "不得删除既有对象（人工处置语义）"


ALL_TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_")]


def main() -> int:
    failed = []
    for t in ALL_TESTS:
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed.append((t.__name__, f"{type(exc).__name__}: {exc}"))
            print(f"FAIL {t.__name__}: {type(exc).__name__}: {exc}")
    print(json.dumps({"total": len(ALL_TESTS), "failed": len(failed)}, ensure_ascii=False))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
