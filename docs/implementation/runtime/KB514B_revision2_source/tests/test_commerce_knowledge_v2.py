# -*- coding: utf-8 -*-
"""KB514B — services/commerce_knowledge_v2.py 单测（隔离 Temp namespace；零 HTTP）。

fixture：在 Temp 构造完整“已 released”namespace（release/current+gate、bundles/<kb_version>/{entry_manifest,entries,chunks}），
条目正文与 chunk 头（[commerce_kb] entry_id|ktype|kb_version|content_sha256 + body）按真实约定生成。
mock rf 只实现真实公开方法 retrieve(dataset_ids, question, document_ids, top_k, page, page_size, similarity_threshold,
vector_similarity_weight)，chunk 对象只带 .id/.document_id/.content/.similarity——不发明假客户端特有方法。
负向：draft 不可读 / 缺 release 文件 / gate closed / manifest 漂移 / publish_ready=false / 旧头 [commerce_m5_kb] /
跨 dataset / body 漂移 / 重复或缺失绑定 / 不合法 type / top_k·threshold 越界 / query 中途漂移 / 网络错误不空成功。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_commerce_knowledge_v2 -v
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_knowledge_v2 as R2  # noqa: E402
from commerce_knowledge_release_v2 import chunk_content, format_header  # noqa: E402

KBV = "commerce-kb-514-v1"
H = "0123456789abcdef" * 4
IDX = {"index_version": H.replace("0123", "b80e"), "corpus_version": H.replace("0123", "9b66"), "dataset_id": "162c16d3d4de4b49b5b2ac6491170773"}
DS = "ds-kb514-test"
sha = lambda s: hashlib.sha256((s or "").encode("utf-8")).hexdigest()
canon = lambda o: json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _entry(eid, ktype, body, **extra):
    return {"entry_id": eid, "ktype": ktype, "title": "t-" + eid, "body": body, "content_sha256": sha(body), **extra}


class _Rf:
    """真实 RF 公开 retrieve 签名的 mock；记录调用参数；可注入异常/伪造 chunk。
    rogue_ids：即使 document_id 不在请求的 document_ids 内也返回（模拟越界回包，用于检验 reader 的 unknown_document 防御）。"""
    def __init__(self, table: dict, fail=None, rogue_ids=()):
        self.table, self.fail, self.calls, self.rogue_ids = table, fail, [], set(rogue_ids)

    def retrieve(self, *, dataset_ids, question, document_ids, top_k, page, page_size, similarity_threshold, vector_similarity_weight):
        self.calls.append(dict(dataset_ids=list(dataset_ids), document_ids=list(document_ids), top_k=top_k, page=page, page_size=page_size,
                               similarity_threshold=similarity_threshold, vector_similarity_weight=vector_similarity_weight, question=question))
        if self.fail:
            raise self.fail
        out = [c for c in self.table.values() if c.document_id in document_ids or c.id in self.rogue_ids]
        return out[:top_k]


def _chunk(cid, doc_id, content, sim=0.9):
    return SimpleNamespace(id=cid, document_id=doc_id, content=content, similarity=sim)


class _NS:
    """构造隔离的已 released namespace（每次调用用独立子目录，避免同测试内多次构造互相残留）。"""
    _n = 0
    def __init__(self, root: Path, entries=None, *, publish_ready=True, gate_open=True, drift=None, write_release=True, bindings_override=None):
        _NS._n += 1
        self.nd = root / ("commerce_kb_514_%d" % _NS._n)
        b = self.nd / "bundles" / KBV; (self.nd / "release").mkdir(parents=True, exist_ok=True); b.mkdir(parents=True, exist_ok=True)
        self.entries = entries or [_entry("metric:expansion:m07_order_cancel_rate", "metric", "取消率口径：canceled / 全部订单。"),
                                   _entry("schema:dwd514:dwd_fact_order", "schema", "候选 514 订单事实表列清单。")]
        self.chunks = [{"entry_id": e["entry_id"], "ktype": e["ktype"], "kb_version": KBV, "content_sha256": e["content_sha256"],
                        "content": chunk_content(e, KBV, "[commerce_kb]")} for e in self.entries]
        self.table = {}
        bindings = {}
        for i, e in enumerate(self.entries):
            doc, cid = "doc%d" % i, "chk%d" % i
            bindings[e["entry_id"]] = {"doc_id": doc, "doc_name": "kb514_%s.md" % e["entry_id"].replace(":", "__"), "chunk_id": cid,
                                       "content_sha256": e["content_sha256"], "ktype": e["ktype"]}
            self.table[cid] = _chunk(cid, doc, self.chunks[i]["content"])
        man = {"manifest_version": "commerce-kb-514-manifest-v1", "kb_version": KBV, "entries_sha256": sha(canon(self.entries)),
               "chunks_sha256": sha(canon(self.chunks)), "counts": {"total": len(self.entries)}, "publish_ready": publish_ready,
               "released": publish_ready, "dataset_id": DS, "dataset_name": "commerce_kb_514_" + KBV, "index_reference": dict(IDX)}
        (b / "entries.json").write_bytes(json.dumps(self.entries, ensure_ascii=False, indent=1).encode("utf-8"))
        (b / "chunks.json").write_bytes(json.dumps(self.chunks, ensure_ascii=False, indent=1).encode("utf-8"))
        (b / "entry_manifest.json").write_bytes(json.dumps(man, ensure_ascii=False, indent=1).encode("utf-8"))
        self.man = man
        if write_release:
            msha = hashlib.sha256((b / "entry_manifest.json").read_bytes()).hexdigest()
            if drift == "manifest_sha":
                msha = "f" * 64
            cur = {"pointer_version": "commerce-kb-pointer-v2", "release_seq": 1, "kind": "commerce_kb_514_knowledge", "kb_version": KBV,
                   "manifest_sha256": msha, "dataset_id": DS, "dataset_name": "commerce_kb_514_" + KBV, "entry_count": len(self.entries),
                   "bindings": bindings if bindings_override is None else bindings_override, "index_reference": dict(IDX), "state": "released", "gate": "open"}
            (self.nd / "release" / "current.json").write_bytes(json.dumps(cur).encode("utf-8"))
            (self.nd / "release" / "gate.json").write_bytes(json.dumps({"gate_version": "commerce-kb-514-gate-v1", "state": "open" if gate_open else "closed", "release_seq": 1}).encode("utf-8"))


class TestReader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_bundle_ok_and_capabilities(self):
        ns = _NS(self.root); b = R2.load_bundle(ns.nd)
        self.assertEqual(b["kb_version"], KBV); self.assertEqual(len(b["entries"]), 2)
        k = R2.CommerceKnowledgeV2(ns.nd, rf=_Rf(ns.table))
        c = k.capabilities(); self.assertEqual(c["knowledge_types"], ["metric", "schema"]); self.assertEqual(c["entry_count"], 2)

    def test_query_metric_filters_docs_and_returns_traceable_provenance(self):
        ns = _NS(self.root); rf = _Rf(ns.table); k = R2.CommerceKnowledgeV2(ns.nd, rf=rf)
        r = k.query("metric", "取消率怎么算")
        self.assertEqual(r["status"], "ok"); self.assertEqual(len(r["entries"]), 1)
        e = r["entries"][0]; self.assertIn("取消率", e["text"]); self.assertEqual(e["content_sha256"], sha(e["text"]))
        p = r["provenance"]; self.assertEqual(p["kb_version"], KBV); self.assertEqual(p["release_seq"], 1)
        self.assertEqual(p["index_reference"]["index_version"], IDX["index_version"])
        self.assertEqual(rf.calls[0]["dataset_ids"], [DS]); self.assertEqual(rf.calls[0]["document_ids"], ["doc0"])   # 仅本 dataset + ktype 绑定 docs
        self.assertEqual(rf.calls[0]["vector_similarity_weight"], 0.3)

    def test_query_all_uses_all_docs_and_unknown_type_empty_behavior(self):
        ns = _NS(self.root); rf = _Rf(ns.table); k = R2.CommerceKnowledgeV2(ns.nd, rf=rf)
        self.assertEqual(len(k.query("all", "x")["entries"]), 2)
        r = k.query("method", "x")                               # 无该类型条目：本地空条件，不发请求
        self.assertEqual(r["entries"], []); self.assertIn("未发送请求", r["note"]); self.assertEqual(len(rf.calls), 1)
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            k.query("review", "x")
        self.assertEqual(c.exception.code, "BAD_KNOWLEDGE_TYPE")
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            k.query("metric", "   ")
        self.assertEqual(c.exception.code, "EMPTY_QUESTION")

    def test_top_k_and_threshold_bounds_and_zero_hits(self):
        ns = _NS(self.root); rf = _Rf(table={}); k = R2.CommerceKnowledgeV2(ns.nd, rf=rf)
        r = k.query("metric", "q"); self.assertIn("无命中", r["note"]); self.assertEqual(r["entries"], [])   # 诚实空结果
        for bad in (0, 31, True, "5", 2.0):
            with self.subTest(top_k=bad), self.assertRaises(R2.KnowledgeNotReady) as c:
                k.query("metric", "q", top_k=bad)
            self.assertEqual(c.exception.code, "BAD_TOP_K")
        for bad in (-0.1, 1.1, "x", None):
            with self.subTest(th=bad), self.assertRaises(R2.KnowledgeNotReady) as c:
                k.query("metric", "q", similarity_threshold=bad)
            self.assertEqual(c.exception.code, "BAD_THRESHOLD")
        self.assertEqual(k.query("metric", "q", top_k=30, similarity_threshold=1.0)["status"], "ok")

    def test_draft_not_readable_as_released(self):
        ns = _NS(self.root, publish_ready=False)
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.load_bundle(ns.nd)
        self.assertEqual(c.exception.code, "DRAFT_NOT_READABLE")

    def test_missing_release_files_refused(self):
        ns = _NS(self.root, write_release=False)
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.load_bundle(ns.nd)
        self.assertEqual(c.exception.code, "FILE_MISSING")

    def test_gate_closed_or_seq_mismatch_refused(self):
        ns = _NS(self.root, gate_open=False)
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.load_bundle(ns.nd)
        self.assertEqual(c.exception.code, "KNOWLEDGE_GATE_CLOSED")
        ns = _NS(self.root)
        g = ns.nd / "release" / "gate.json"; d = json.loads(g.read_text()); d["release_seq"] = 2; g.write_text(json.dumps(d))
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.load_bundle(ns.nd)
        self.assertEqual(c.exception.code, "KNOWLEDGE_GATE_CLOSED")

    def test_manifest_byte_drift_refused(self):
        ns = _NS(self.root, drift="manifest_sha")
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.load_bundle(ns.nd)
        self.assertEqual(c.exception.code, "KNOWLEDGE_MANIFEST_DRIFT")

    def test_entries_tamper_after_manifest_refused(self):
        ns = _NS(self.root); p = ns.nd / "bundles" / KBV / "entries.json"; d = json.loads(p.read_text()); d[0]["title"] = "tampered"
        p.write_text(json.dumps(d))
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.load_bundle(ns.nd)
        self.assertEqual(c.exception.code, "ENTRIES_SHA_MISMATCH")

    def test_binding_keyset_mismatch_refused(self):
        ns = _NS(self.root, bindings_override={})
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.load_bundle(ns.nd)
        self.assertEqual(c.exception.code, "BINDING_KEYSET_MISMATCH")

    def test_duplicate_or_invalid_entry_refused(self):
        e = _entry("metric:x", "metric", "a")
        ns = _NS(self.root, entries=[e, dict(e)])                 # 重复 entry_id（_NS 只造文件；load_bundle 才判）
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.load_bundle(ns.nd)
        self.assertEqual(c.exception.code, "ENTRY_ID_INVALID_OR_DUP")
        ns = _NS(self.root, entries=[_entry("metric:y", "review", "a")])
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.load_bundle(ns.nd)
        self.assertEqual(c.exception.code, "KTYPE_INVALID")

    def test_refuse_old_header_tag_and_cross_version_chunk(self):
        ns = _NS(self.root); e = ns.entries[0]
        old = "[commerce_m5_kb] entry_id=%s | ktype=%s | kb_version=commerce-m5-kb-v1 | content_sha256=%s\n%s" % (e["entry_id"], e["ktype"], e["content_sha256"], e["body"])
        ns.table["chk0"] = _chunk("chk0", "doc0", old)
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.CommerceKnowledgeV2(ns.nd, rf=_Rf(ns.table)).query("metric", "q")
        self.assertEqual(c.exception.code, "KNOWLEDGE_EVIDENCE_FAILCLOSED"); self.assertIn("chunk_header_invalid", c.exception.detail)
        ns = _NS(self.root); cross = ns.chunks[0]["content"].replace("kb_version=" + KBV, "kb_version=commerce-kb-514-v2")
        ns.table["chk0"] = _chunk("chk0", "doc0", cross)
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.CommerceKnowledgeV2(ns.nd, rf=_Rf(ns.table)).query("metric", "q")
        self.assertIn("content_or_version_mismatch", c.exception.detail)

    def test_refuse_body_drift_and_unknown_document_and_entry_doc_mismatch(self):
        ns = _NS(self.root); e = ns.entries[0]
        ns.table["chk0"] = _chunk("chk0", "doc0", format_header(e, KBV, "[commerce_kb]") + "\ntampered body")
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.CommerceKnowledgeV2(ns.nd, rf=_Rf(ns.table)).query("metric", "q")
        self.assertIn("content_or_version_mismatch", c.exception.detail)
        ns = _NS(self.root); ns.table["chkX"] = _chunk("chkX", "doc-elsewhere", ns.chunks[0]["content"])
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.CommerceKnowledgeV2(ns.nd, rf=_Rf(ns.table, rogue_ids={"chkX"})).query("all", "q")   # 服务端越界回包 → 拒
        self.assertIn("unknown_document", c.exception.detail)
        ns = _NS(self.root); ns.table["chk0"] = _chunk("chk0", "doc0", ns.chunks[1]["content"])   # chunk 内容是 entry1，却挂在 entry0 的 doc
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.CommerceKnowledgeV2(ns.nd, rf=_Rf(ns.table)).query("all", "q")
        self.assertIn("chunk_entry_doc_mismatch", c.exception.detail)

    def test_network_error_is_preserved_not_empty_success(self):
        ns = _NS(self.root); rf = _Rf(ns.table, fail=ConnectionError("boom"))
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.CommerceKnowledgeV2(ns.nd, rf=rf).query("metric", "q")
        self.assertEqual(c.exception.code, "RETRIEVE_FAILED"); self.assertIn("ConnectionError", c.exception.detail)

    def test_drift_during_query_discards_result(self):
        ns = _NS(self.root)
        class _Drift(_Rf):
            def retrieve(self, **kw):
                p = ns.nd / "release" / "gate.json"; d = json.loads(p.read_text()); d["state"] = "closed"; p.write_text(json.dumps(d))   # 查询中途磁盘漂移
                return super().retrieve(**kw)
        with self.assertRaises(R2.KnowledgeNotReady) as c:
            R2.CommerceKnowledgeV2(ns.nd, rf=_Drift(ns.table)).query("metric", "q")
        self.assertEqual(c.exception.code, "KNOWLEDGE_GATE_CLOSED")

    def test_header_parser(self):
        ok = "[commerce_kb] entry_id=a:b | ktype=metric | kb_version=v | content_sha256=" + H
        self.assertEqual(R2.parse_header(ok)["entry_id"], "a:b")
        self.assertIsNone(R2.parse_header("[commerce_m5_kb] entry_id=a"))     # 旧头
        self.assertIsNone(R2.parse_header("[commerce_kb] entry_id=a"))        # 缺字段
        self.assertIsNone(R2.parse_header(""))                                 # 空头

    def test_no_legacy_import_side_effect_or_network_on_construct(self):
        ns = _NS(self.root)
        R2.CommerceKnowledgeV2(ns.nd, rf=_Rf(ns.table))       # 构造零网络（注入 rf；缺省延迟）
        self.assertEqual(len(R2.CommerceKnowledgeV2(ns.nd, rf=_Rf(ns.table)).capabilities()), 7)


if __name__ == "__main__":
    unittest.main()
