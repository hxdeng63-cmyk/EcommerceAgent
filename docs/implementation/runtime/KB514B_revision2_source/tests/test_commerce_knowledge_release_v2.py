# -*- coding: utf-8 -*-
"""KB514B — services/commerce_knowledge_release_v2.py 单测（隔离 Temp namespace + mock RF；零 HTTP/DB）。

mock RF 只实现真实公开方法：get(path, params=) / post(path, json=) / post(path, json=None, files=[...]) / delete(path, body)
（legacy.list_* / ensure_dataset / ensure_doc 只用这些）。所有远端状态在内存 dict 中按 dataset→doc→chunk 建模。

覆盖：
  - 真实 49 draft 字节（复制到 Temp candidate/，不改原件）→ preflight/publish 在零 RF 调用前拒绝 DRAFT_NOT_PUBLISH_READY
  - 正常发布：唯一名 dataset、本版本 docs/chunks、staging+journal、current/gate 原子序号、旧 28 / 800 index 零写
  - 重复发布幂等（already_current，零远端变更）
  - foreign（旧/跨版本）chunk → 拒绝，绝不 delete；scope 外 dataset → 拒绝
  - 未知 outcome → 只读回查确证，不盲重放
  - crash_after 每步注入 → 新实例恢复；恢复不重复创建；未完成 release 不开放 gate
  - rollback：expected_current_seq CAS/ABA、路径穿越、目标未验证 → 拒；不删除数据
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_commerce_knowledge_release_v2 -v
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from commerce_knowledge_release_v2 import BundleSpec, KnowledgeReleaseV2, ReleaseRefused, chunk_content, format_header  # noqa: E402

KBV = "commerce-kb-514-v1"
H = "0123456789abcdef" * 4
IDX = {"index_version": H.replace("0123", "b80e"), "corpus_version": H.replace("0123", "9b66"), "dataset_id": "162c16d3d4de4b49b5b2ac6491170773"}
REAL_DRAFT = REPO / "knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/draft"
sha = lambda s: hashlib.sha256((s or "").encode("utf-8")).hexdigest()
sha_b = lambda b: hashlib.sha256(b).hexdigest()
canon = lambda o: json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class _Resp:
    def __init__(self, body): self._b = body
    def json(self): return self._b


class _Rf:
    """内存 RAGFlow 替身：只实现真实公开方法；记录一切调用；可注入故障。"""
    def __init__(self, *, old_datasets=True, fail_post_dataset=None, fail_post_chunk_once=None):
        self.datasets = {}
        if old_datasets:
            self.datasets["ds-old-kb"] = {"id": "ds-old-kb", "name": "commerce_m5_knowledge_v1", "document_count": 28, "chunk_count": 28, "docs": {}}
            self.datasets[IDX["dataset_id"]] = {"id": IDX["dataset_id"], "name": "m4_review_corpus_v1", "document_count": 800, "chunk_count": 800, "docs": {}}
        self.calls, self.deleted = [], []
        self._fail_ds, self._fail_chunk_once, self._seq = fail_post_dataset, fail_post_chunk_once, 0
        self.deleted_any = False

    # --- 真实公开方法 ---
    def get(self, path, params=None):
        self.calls.append(("GET", path, params))
        if path == "/datasets":
            return _Resp({"code": 0, "data": [{"id": d["id"], "name": d["name"], "document_count": d["document_count"], "chunk_count": d["chunk_count"]} for d in self.datasets.values()]})
        if path.endswith("/documents"):
            ds = self._ds(path.split("/")[2]); return _Resp({"code": 0, "data": [{"id": i, "name": d["name"]} for i, d in ds["docs"].items()]})
        if path.endswith("/chunks"):
            parts = path.split("/"); doc = self._ds(parts[2])["docs"][parts[4]]
            return _Resp({"code": 0, "data": [{"id": cid, "content": c["content"]} for cid, c in doc["chunks"].items()]})
        raise AssertionError("unexpected GET " + path)

    def post(self, path, json=None, files=None):
        self.calls.append(("POST", path, None if files else json))
        parts = path.split("/")
        if path == "/datasets":
            if self._fail_ds:
                self._fail_ds = None; raise ConnectionError("dataset create outcome unknown")
            self._seq += 1; did = "ds-new-%d" % self._seq
            self.datasets[did] = {"id": did, "name": json["name"], "document_count": 0, "chunk_count": 0, "docs": {}}
            return _Resp({"code": 0, "data": {"id": did}})
        ds = self._ds(parts[2])
        if path.endswith("/documents"):
            name = files[0][1][0]; self._seq += 1; did = "doc%d" % self._seq
            ds["docs"][did] = {"name": name, "chunks": {}}; return _Resp({"code": 0, "data": [{"id": did}]})
        if path.endswith("/chunks"):
            doc = ds["docs"][parts[4]]
            if self._fail_chunk_once:
                # 服务端已提交但回包丢失：先写入再抛
                self._seq += 1; cid = "chk%d" % self._seq; doc["chunks"][cid] = {"content": json["content"]}
                self._fail_chunk_once = False; raise ConnectionError("chunk add outcome unknown")
            self._seq += 1; cid = "chk%d" % self._seq; doc["chunks"][cid] = {"content": json["content"]}
            return _Resp({"code": 0, "data": {"id": cid}})
        raise AssertionError("unexpected POST " + path)

    def delete(self, path, body=None):
        self.calls.append(("DELETE", path, body)); self.deleted_any = True; self.deleted.append((path, body))
        return _Resp({"code": 0})

    def retrieve(self, **kw):
        self.calls.append(("RETRIEVE", kw)); return []
    # --- helpers ---
    def _ds(self, did):
        for d in self.datasets.values():
            if d["id"] == did: return d
        raise AssertionError("dataset not found " + did)
    def mine(self, spec):
        return next(d for d in self.datasets.values() if d["name"] == spec.dataset_name)
    def old_counts(self):
        return {d["name"]: (d["document_count"], d["chunk_count"]) for d in self.datasets.values() if d["name"] in ("commerce_m5_knowledge_v1", "m4_review_corpus_v1")}


def _entry(eid, ktype, body, **extra):
    return {"entry_id": eid, "ktype": ktype, "title": "t", "body": body, "content_sha256": sha(body), **extra}


class _Cand:
    """在 Temp 构造 publish_ready=true 的完整 candidate（含 provenance 指向真实已签源，使 preflight 的 source 校验真实通过）。"""
    def __init__(self, root: Path, entries=None, *, pending=0, publish_ready=True):
        self.nd = root / "commerce_kb_514"
        c = self.nd / "bundles" / KBV / "candidate"; c.mkdir(parents=True)
        self.entries = entries or [_entry("metric:expansion:m07_order_cancel_rate", "metric", "取消率：canceled / 全部订单。"),
                                   _entry("schema:dwd514:dwd_fact_order", "schema", "dwd_fact_order 列清单。")]
        self.chunks = [{"entry_id": e["entry_id"], "ktype": e["ktype"], "kb_version": KBV, "content_sha256": e["content_sha256"],
                        "content": chunk_content(e, KBV, "[commerce_kb]")} for e in self.entries]
        scope = json.loads((REPO / "docs/implementation/runtime/KB514B_scope_and_ownership.json").read_text(encoding="utf-8"))
        mc = json.loads((REPO / "docs/implementation/runtime/MC-07C_root_adoption.json").read_text(encoding="utf-8"))
        decisions = {"old_entries": [{"old_entry_id": "x%d" % i, "ktype": "schema", "decision": "REGENERATE_PENDING_IN_LATER_BATCH"} for i in range(pending)]
                     + [{"old_entry_id": "l1", "ktype": "schema", "decision": "LEGACY_ONLY_STAY_OLD"}], "merge_rule": []}
        prov = {"scope": {"path": "docs/implementation/runtime/KB514B_scope_and_ownership.json", "sha256": sha_b((REPO / "docs/implementation/runtime/KB514B_scope_and_ownership.json").read_bytes())},
                "mc07c": {"stage": "MC-07C", "registry_path": "config/metrics/commerce_metric_registry20_v1.json",
                          "registry_sha256": sha_b((REPO / "config/metrics/commerce_metric_registry20_v1.json").read_bytes()),
                          "source_sha256_map": mc["source_sha256_map"]},
                "dw514_parent": {"db": "commerce_dw_cand_g514423729791", "data_version": H.replace("0123", "5144"), "manifest_sha256": H.replace("0123", "bba3")},
                "index800_reference": dict(IDX)}
        man = {"manifest_version": "commerce-kb-514-manifest-v1", "kb_version": KBV, "entries_sha256": sha(canon(self.entries)),
               "chunks_sha256": sha(canon(self.chunks)), "counts": {"total": len(self.entries)}, "publish_ready": publish_ready,
               "released": publish_ready, "dataset_id": "pending-until-publish", "dataset_name": "commerce_kb_514_" + KBV, "index_reference": dict(IDX)}
        for n, o in (("entry_manifest.json", man), ("entries.json", self.entries), ("chunks.json", self.chunks), ("entry_decisions.json", decisions), ("provenance.json", prov)):
            (c / n).write_bytes(json.dumps(o, ensure_ascii=False, indent=1).encode("utf-8"))
        self.c = c


class TestPublisher(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _rel(self, nd, rf=None):
        return KnowledgeReleaseV2(BundleSpec(nd, KBV), rf=rf)

    # ---------------- 真实 draft：零 HTTP 拒绝 ----------------
    def test_real_49_draft_refused_before_any_rf_call(self):
        nd = self.root / "commerce_kb_514"
        shutil.copytree(REAL_DRAFT, nd / "bundles" / KBV / "candidate")       # 复制到 Temp（原件不动）
        class Poison:
            def __getattr__(self, n): raise AssertionError("RF/HTTP called: " + n)
        rel = self._rel(nd, rf=Poison())
        for fn in (rel.preflight, rel.publish):
            with self.assertRaises(ReleaseRefused) as c:
                fn()
            self.assertEqual(c.exception.code, "DRAFT_NOT_PUBLISH_READY")
            self.assertIn("11", c.exception.detail)                            # 11 条旧 schema/method 待再生成
        # 原件未被改动
        for p in REAL_DRAFT.glob("*.json"):
            self.assertEqual(sha_b(p.read_bytes()), sha_b((nd / "bundles" / KBV / "candidate" / p.name).read_bytes()))
        self.assertEqual(json.loads((REAL_DRAFT / "entry_manifest.json").read_text(encoding="utf-8"))["publish_ready"], False)

    def test_publish_ready_false_alone_refuses_even_without_pending(self):
        c = _Cand(self.root, publish_ready=False)
        with self.assertRaises(ReleaseRefused) as cc:
            self._rel(c.nd).preflight()
        self.assertEqual(cc.exception.code, "DRAFT_NOT_PUBLISH_READY")

    def test_pending_regen_refuses(self):
        c = _Cand(self.root, pending=11)
        with self.assertRaises(ReleaseRefused) as cc:
            self._rel(c.nd).preflight()
        self.assertEqual(cc.exception.code, "DRAFT_NOT_PUBLISH_READY"); self.assertIn("11", cc.exception.detail)

    def test_source_authority_drift_refuses(self):
        c = _Cand(self.root); p = c.c / "provenance.json"; d = json.loads(p.read_text()); d["mc07c"]["registry_sha256"] = "0" * 64
        p.write_text(json.dumps(d))
        with self.assertRaises(ReleaseRefused) as cc:
            self._rel(c.nd).preflight()
        self.assertEqual(cc.exception.code, "SOURCE_AUTHORITY_DRIFT")

    def test_body_drift_in_candidate_refuses(self):
        c = _Cand(self.root); p = c.c / "entries.json"; d = json.loads(p.read_text()); d[0]["body"] += " "
        p.write_text(json.dumps(d))
        with self.assertRaises(ReleaseRefused) as cc:
            self._rel(c.nd).preflight()
        self.assertEqual(cc.exception.code, "BUNDLE_CONTENT_SHA_MISMATCH")

    # ---------------- 正常发布 ----------------
    def test_publish_creates_only_own_dataset_and_never_touches_old(self):
        c = _Cand(self.root); rf = _Rf(); rel = self._rel(c.nd, rf=rf)
        pre = rel.preflight(); self.assertTrue(pre["ok"]); self.assertEqual(rf.calls, [])       # preflight 零网络
        r = rel.publish()
        self.assertEqual(r["status"], "published"); self.assertEqual(r["release_seq"], 1)
        mine = rf.mine(rel.spec); self.assertEqual(mine["name"], "commerce_kb_514_" + KBV)
        self.assertEqual(len(mine["docs"]), 2); self.assertEqual(sum(len(d["chunks"]) for d in mine["docs"].values()), 2)
        self.assertFalse(rf.deleted_any, "发布不得删除任何 chunk")
        self.assertEqual(rf.old_counts(), {"commerce_m5_knowledge_v1": (28, 28), "m4_review_corpus_v1": (800, 800)})
        for d in rf.datasets.values():
            if d["name"] not in (mine["name"],): self.assertEqual(len(d["docs"]), 0)
        cur = rel.read_current(); g = rel.read_gate()
        self.assertEqual((cur["state"], cur["gate"], cur["release_seq"], g["state"], g["release_seq"]), ("released", "open", 1, "open", 1))
        self.assertEqual(len(rel._journal()), 3)                                               # start / remote_done / activated
        # 提升后的 bundle 可被 reader 读成 released
        import commerce_knowledge_v2 as R2
        self.assertEqual(len(R2.load_bundle(c.nd)["entries"]), 2)
        self.assertEqual(json.loads((c.c / "entry_manifest.json").read_text(encoding="utf-8"))["publish_ready"], True)
        # candidate 原件未改
        self.assertEqual(json.loads((c.c / "entry_manifest.json").read_text(encoding="utf-8"))["dataset_id"], "pending-until-publish")

    def test_republish_is_idempotent_zero_remote_change(self):
        c = _Cand(self.root); rf = _Rf(); rel = self._rel(c.nd, rf=rf); rel.publish()
        n = len(rf.calls); r = rel.publish()
        self.assertEqual(r["status"], "already_current"); self.assertEqual(r["remote_mutations"], 0)
        mine = rf.mine(rel.spec); self.assertEqual(len(mine["docs"]), 2)
        self.assertLessEqual(len(rf.calls) - n, 3)                                            # 只读回查，零创建

    def test_no_create_refuses_when_dataset_absent(self):
        c = _Cand(self.root); rf = _Rf(); rel = self._rel(c.nd, rf=rf)
        with self.assertRaises(ReleaseRefused) as cc:
            rel.publish(allow_create=False)
        self.assertEqual(cc.exception.code, "CREATE_NOT_ALLOWED"); self.assertFalse([x for x in rf.calls if x[0] == "POST"])

    # ---------------- 安全：foreign / scope / unknown outcome ----------------
    def test_foreign_chunk_is_refused_never_deleted(self):
        c = _Cand(self.root); rf = _Rf(); rel = self._rel(c.nd, rf=rf)
        # 预置“旧版本”chunk 挂在本版本 doc 名下（模拟跨版本残留）：在 doc 创建后立即注入
        orig_post = rf.post
        def post(path, json=None, files=None):
            r = orig_post(path, json=json, files=files)
            if path.endswith("/documents"):
                did = r.json()["data"][0]["id"]
                rf._ds(path.split("/")[2])["docs"][did]["chunks"]["old-chunk"] = {"content": "[commerce_m5_kb] entry_id=x | ktype=metric | kb_version=commerce-m5-kb-v1 | content_sha256=" + H + "\nold"}
            return r
        rf.post = post
        with self.assertRaises(ReleaseRefused) as cc:
            rel.publish()
        self.assertEqual(cc.exception.code, "FOREIGN_CHUNK_IN_DOC")
        self.assertFalse(rf.deleted_any, "foreign chunk 绝不删除")
        self.assertIsNone(rel.read_current()); self.assertNotEqual((rel.read_gate() or {}).get("state"), "open")

    def test_dataset_out_of_scope_refused(self):
        c = _Cand(self.root); rf = _Rf(); rel = self._rel(c.nd, rf=rf)
        rf.datasets["ds-x"] = {"id": "ds-x", "name": "someone_else", "document_count": 1, "chunk_count": 1, "docs": {}}
        with self.assertRaises(ReleaseRefused) as cc:
            rel._assert_scope_dataset("ds-x", [d for d in rf.datasets.values()])
        self.assertEqual(cc.exception.code, "DATASET_OUT_OF_SCOPE")

    def test_dataset_name_must_match_version(self):
        with self.assertRaises(ReleaseRefused):
            BundleSpec(self.root / "commerce_kb_514", KBV, dataset_name="commerce_m5_knowledge_v1")
        with self.assertRaises(ReleaseRefused):
            BundleSpec(self.root / "commerce_m5", KBV)                                       # 非 kb514 namespace 拒绝
        with self.assertRaises(ReleaseRefused):
            BundleSpec(self.root / "commerce_kb_514", "../x")                                  # kb_version 路径穿越

    def test_unknown_chunk_outcome_resolved_by_readback_not_replay(self):
        c = _Cand(self.root); rf = _Rf(fail_post_chunk_once=True); rel = self._rel(c.nd, rf=rf)
        r = rel.publish()
        self.assertEqual(r["stats"]["committed_unconfirmed_resolved"], 1)
        mine = rf.mine(rel.spec); self.assertEqual(sum(len(d["chunks"]) for d in mine["docs"].values()), 2)   # 未重复创建

    def test_unknown_dataset_outcome_resolved_by_readback(self):
        c = _Cand(self.root)
        rf = _Rf()
        # 让 dataset 创建“服务端已提交但回包丢失”：先建再抛
        orig = rf.post
        def post(path, json=None, files=None):
            if path == "/datasets":
                r = orig(path, json=json, files=files); raise ConnectionError("lost")
            return orig(path, json=json, files=files)
        rf.post = post; rel = self._rel(c.nd, rf=rf)
        r = rel.publish(); self.assertEqual(r["status"], "published")
        self.assertEqual(len([d for d in rf.datasets.values() if d["name"] == rel.spec.dataset_name]), 1)

    # ---------------- 崩溃恢复（注入；本地实验，非真实断电） ----------------
    def _crash_then_recover(self, step):
        c = _Cand(self.root); rf = _Rf(); rel = self._rel(c.nd, rf=rf)
        with self.assertRaises(ReleaseRefused) as cc:
            rel.publish(crash_after=step)
        self.assertEqual(cc.exception.code, "CRASH_INJECTED")
        gate = rel.read_gate()
        self.assertNotEqual((gate or {}).get("state"), "open", "未完成 release 不得开放 gate")
        import commerce_knowledge_v2 as R2
        with self.assertRaises(R2.KnowledgeNotReady):                                         # 崩溃后 reader 不可读成 released
            R2.load_bundle(c.nd)
        created_before = sum(len(d["docs"]) for d in rf.datasets.values()), sum(len(dd["chunks"]) for d in rf.datasets.values() for dd in d["docs"].values())
        rel2 = self._rel(c.nd, rf=rf)                                                          # 新实例恢复
        r = rel2.publish()
        self.assertEqual(r["status"], "published")
        mine = rf.mine(rel.spec); self.assertEqual(len(mine["docs"]), 2); self.assertEqual(sum(len(d["chunks"]) for d in mine["docs"].values()), 2)
        self.assertEqual(rel2.read_gate()["state"], "open")
        self.assertEqual(len(R2.load_bundle(c.nd)["entries"]), 2)
        self.assertFalse(rf.deleted_any)
        return rf, created_before

    def test_crash_recovery_at_each_step(self):
        for step in ("start", "entry", "remote_done", "gate_closed", "current"):
            with self.subTest(step=step):
                t = tempfile.TemporaryDirectory(); self.root = Path(t.name)
                try:
                    self._crash_then_recover(step)
                finally:
                    t.cleanup()

    def test_recovery_after_entry_does_not_recreate_done_entry(self):
        c = _Cand(self.root, entries=[_entry("a:b", "metric", "1"), _entry("c:d", "schema", "2"), _entry("e:f", "method", "3")])
        rf = _Rf(); rel = self._rel(c.nd, rf=rf)
        with self.assertRaises(ReleaseRefused):
            rel.publish(crash_after="entry")
        n_docs = sum(len(d["docs"]) for d in rf.datasets.values())
        r = self._rel(c.nd, rf=rf).publish()
        self.assertEqual(r["release_seq"], 1)
        self.assertEqual(sum(len(d["docs"]) for d in rf.datasets.values()), n_docs + 2)        # 已完成 1 条复用，只新增 2

    # ---------------- rollback ----------------
    def _second_release(self, c, rel):
        """改 candidate 正文重新发布，得到 seq 2（新 manifest 字节）。"""
        ents = [_entry("a:b", "metric", "v2-body")]; ch = [{"entry_id": "a:b", "ktype": "metric", "kb_version": KBV, "content_sha256": ents[0]["content_sha256"], "content": chunk_content(ents[0], KBV, "[commerce_kb]")}]
        (c.c / "entries.json").write_text(json.dumps(ents)); (c.c / "chunks.json").write_text(json.dumps(ch))
        m = json.loads((c.c / "entry_manifest.json").read_text()); m.update(entries_sha256=sha(canon(ents)), chunks_sha256=sha(canon(ch)), dataset_id="x")
        (c.c / "entry_manifest.json").write_text(json.dumps(m))
        return rel.publish()["release_seq"]

    def test_rollback_cas_aba_and_path_traversal(self):
        c = _Cand(self.root, entries=[_entry("a:b", "metric", "v1")]); rf = _Rf(); rel = self._rel(c.nd, rf=rf); rel.publish()
        self.assertEqual(self._second_release(c, rel), 2)
        with self.assertRaises(ReleaseRefused) as cc:
            rel.rollback(to_release_seq=1, expected_current_seq=1)                         # ABA/并发：当前实为 2
        self.assertEqual(cc.exception.code, "ROLLBACK_CAS_FAILED")
        with self.assertRaises(ReleaseRefused) as cc:
            rel.rollback(to_release_seq=2, expected_current_seq=2)                         # 目标必须 < 当前
        self.assertEqual(cc.exception.code, "ROLLBACK_TARGET_INVALID")
        r = rel.rollback(to_release_seq=1, expected_current_seq=2)
        self.assertEqual(r["status"], "rolled_back"); self.assertEqual(r["release_seq"], 3); self.assertEqual(r["remote_mutations"], 0)
        self.assertFalse(rf.deleted_any, "回滚绝不删除数据")
        cur = rel.read_current(); self.assertEqual(cur["rolled_back_from_seq"], 2)
        self.assertEqual(len(rf.mine(rel.spec)["docs"]), 2)                                # 远端零变更
        act = [j for j in rel._journal() if j["action"] == "activated" and j["seq"] == 1][0]
        act["manifest_path"] = "../../../../etc/passwd"; jp = rel.spec.release_dir / "journal.jsonl"
        lines = jp.read_text(encoding="utf-8").splitlines()
        jp.write_text("\n".join(json.dumps(act) if json.loads(x).get("action") == "activated" and json.loads(x).get("seq") == 1 else x for x in lines) + "\n")
        with self.assertRaises(ReleaseRefused) as cc:
            rel.rollback(to_release_seq=1, expected_current_seq=3)
        self.assertIn(cc.exception.code, ("ROLLBACK_TARGET_UNVERIFIED", "PATH_ESCAPE"))

    def test_rollback_target_not_found_and_unverified(self):
        c = _Cand(self.root, entries=[_entry("a:b", "metric", "v1")]); rf = _Rf(); rel = self._rel(c.nd, rf=rf); rel.publish()
        with self.assertRaises(ReleaseRefused) as cc:
            rel.rollback(to_release_seq=1, expected_current_seq=1)
        self.assertEqual(cc.exception.code, "ROLLBACK_TARGET_INVALID")
        self.assertEqual(self._second_release(c, rel), 2)
        hist = next((rel.spec.bundle_dir / "releases").glob("0001__*.entry_manifest.json"))   # 篡改不可变历史副本（rollback 的真正验证对象）
        hist.write_text("{}")
        with self.assertRaises(ReleaseRefused) as cc:
            rel.rollback(to_release_seq=1, expected_current_seq=2)
        self.assertEqual(cc.exception.code, "ROLLBACK_TARGET_UNVERIFIED")

    def test_status_and_smoke_use_injected_rf_only(self):
        c = _Cand(self.root); rf = _Rf(); rel = self._rel(c.nd, rf=rf)
        s = rel.status(); self.assertIsNone(s["current"]); self.assertEqual(s["bundle"]["publish_ready"], True)
        rel.publish(); s = rel.status(); self.assertEqual(s["current"]["release_seq"], 1); self.assertEqual(s["journal_entries"], 3)
        sm = rel.smoke(["q1", "q2"]); self.assertTrue(sm["all_ok"]); self.assertEqual(len([x for x in rf.calls if x[0] == "RETRIEVE"]), 2)

    def test_header_format_parse_parametrized(self):
        e = _entry("a:b", "metric", "x"); h = format_header(e, KBV, "[commerce_kb]")
        self.assertTrue(h.startswith("[commerce_kb] entry_id=a:b | ktype=metric | kb_version=" + KBV))
        from commerce_knowledge_release_v2 import parse_header
        self.assertEqual(parse_header(h, "[commerce_kb]")["kb_version"], KBV)
        self.assertIsNone(parse_header(h, "[commerce_m5_kb]"))                                # 不认旧标签


if __name__ == "__main__":
    unittest.main()
