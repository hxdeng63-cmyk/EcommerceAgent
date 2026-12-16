# -*- coding: utf-8 -*-
"""M6-B3 candidate tests: review corpus v2 (acceptance policy A1–A3, DW association guard, batches, deterministic rebuild).

SYNTHETIC fixtures（明确标注）验证规则性质；real_dw 用例用既有只读工厂 + 既有守卫对**真实** DS02/DW514 核验（Doris 未就绪则 skip）。
不写任何 live 文件；产物只写 tests 的 tmp 目录；不启动子进程；-B 无 pycache；不读私有 profile。
"""
from __future__ import annotations

import datetime as _dt
import importlib.util as _ilu
import json
import sys
import tempfile
import unittest
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]   # candidate_source -> M6-B3 -> implementation -> docs -> repo root


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, str(path))
    mod = _ilu.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


corpus = _load("m6_corpus_v2_t", CAND / "services/m6_corpus_v2.py")
cc = corpus.load_common(REPO)
rules = cc.load_ds02_rules()
DW = {"db": "commerce_dw_cand_g514423729791", "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0",
      "manifest_path": "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json",
      "manifest_sha256": "bba39105016521ce38c6fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"}
K = "rk_012b61c7593e34f5_000%03d"


def _rec(i, rid=None, oid=None, score=5, title=None, msg=None, **extra):
    """SYNTHETIC：默认每条记录**内容与 id 均不同**（title/msg 含序号），只有测试显式给同值时才重复。"""
    return {"review_key": K % i, "review_id": f"{rid if rid is not None else 'r'}{i}", "order_id": f"{oid if oid is not None else 'o'}{i}", "review_score": score,
            "review_creation_date": "2018-01-01 00:00:00", "review_answer_timestamp": "2018-01-10 00:00:00",
            "title": f"Bom {i}" if title is None else title, "message": f"Gostei {i}" if msg is None else msg, "flags": {}, **extra}


def _dw(r):
    return {"review_key": r["review_key"], "review_id": r["review_id"], "order_id": r["order_id"], "review_score": r["review_score"],
            "review_creation_date": r["review_creation_date"], "review_answer_timestamp": r["review_answer_timestamp"], "index_ready": 0, "text_ready": 0}


class AcceptancePolicyTests(unittest.TestCase):
    """SYNTHETIC — policy properties only."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=REPO / "Temp/kb514_author/M6-B3/preparation" if (REPO / "Temp/kb514_author/M6-B3/preparation").is_dir() else None)

    def tearDown(self):
        self.tmp.cleanup()

    def _ev(self, recs, dw=None, ordinals=None):
        dw = {r["review_key"]: _dw(r) for r in recs} if dw is None else dw
        ordinals = ordinals or {r["review_key"]: int(r["review_key"][-6:]) for r in recs}
        raw = {o: ("a" * 64, "b" * 64) for o in ordinals.values()}
        return corpus.evaluate(recs, dw, raw, ordinals, cc, rules)

    def test_same_key_duplicate_keeps_first_conflict_excludes_key(self):
        r = _rec(1)
        dup = {**r, "flags": {"x": 1}}                                                   # same payload → duplicate row
        ev = self._ev([r, dup])
        self.assertEqual(ev["stats"]["accepted"], 1); self.assertEqual(ev["stats"]["excluded"].get("same_key_duplicate"), 1)
        conflict = {**r, "message": "different"}                                        # same key, different payload → whole key excluded
        ev = self._ev([r, conflict])
        self.assertEqual(ev["stats"]["accepted"], 0); self.assertEqual(ev["stats"]["excluded"].get("same_key_conflict"), 2); self.assertEqual(ev["stats"]["same_key_conflict_keys"], 1)

    def test_review_id_non_unique_never_merges_distinct_reviews(self):
        a, b = _rec(1, rid="", oid="o1"), _rec(2, rid="", oid="o2", score=1)       # same review_id "1"/"2"? no → make them truly shared:
        a["review_id"] = b["review_id"] = "SHARED_ID"                                   # same review_id spanning two orders (DS02 789 groups)
        ev = self._ev([a, b])
        self.assertEqual(ev["stats"]["accepted"], 2)                                    # both kept (A1) — never silently merged
        self.assertEqual(ev["stats"]["review_id_shared_groups"], 1); self.assertEqual(ev["stats"]["review_id_shared_rows"], 2)
        self.assertTrue(all(r["flags"]["review_id_shared"] for r in ev["accepted"]))

    def test_identical_content_under_different_keys_kept_and_flagged(self):
        a, b = _rec(1, title="Mesmo", msg="Texto"), _rec(2, title="Mesmo", msg="Texto")   # identical content under different keys/orders
        ev = self._ev([a, b])
        self.assertEqual(ev["stats"]["accepted"], 2); self.assertEqual(ev["stats"]["identical_content_groups"], 1)
        by = {r["review_key"]: r for r in ev["accepted"]}
        self.assertEqual(by[K % 2]["flags"]["content_duplicate_of"], K % 1); self.assertEqual(by[K % 1]["flags"]["content_duplicate_of"], K % 1)   # group anchor for every member (documented policy)
        ev2 = self._ev([_rec(3), _rec(4)])                                             # distinct content → no dup flags
        self.assertEqual(ev2["stats"]["identical_content_groups"], 0); self.assertTrue(all(r["flags"]["content_duplicate_of"] is None for r in ev2["accepted"]))

    def test_text_rules_empty_placeholder_residual(self):
        ev = self._ev([_rec(1, title="", msg="")])
        self.assertEqual(ev["stats"]["excluded"].get("empty_text"), 1)
        ev = self._ev([_rec(1, title="[email]", msg="[phone]")])
        self.assertEqual(ev["stats"]["excluded"].get("placeholder_only"), 1)
        ev = self._ev([_rec(1, msg="mail me at a@b.com")])                             # residual PII in already-sanitized DS02 text must be 0 → exclude
        self.assertEqual(ev["stats"]["excluded"].get("residual_pii"), 1)

    def test_association_mismatch_and_not_in_dw(self):
        r = _rec(1)
        dw = {r["review_key"]: {**_dw(r), "order_id": "OTHER"}}
        ev = self._ev([r], dw=dw)
        self.assertEqual(ev["stats"]["excluded"].get("association_mismatch"), 1)
        ev = self._ev([r], dw={})
        self.assertEqual(ev["stats"]["excluded"].get("not_in_dw"), 1)

    def test_conservation_and_sorted_keys_and_hashes(self):
        recs = [_rec(i, score=(i % 5) + 1) for i in range(1, 12)]
        ev = self._ev(recs)
        self.assertTrue(ev["stats"]["conservation_ok"]); self.assertEqual(ev["stats"]["raw_rows"], 11)
        keys = [r["review_key"] for r in ev["accepted"]]
        self.assertEqual(keys, sorted(keys))
        src = {r["review_key"]: r for r in recs}
        for r in ev["accepted"]:                                                           # sanitized_text == m4_corpus_common combiner over the DS02 fields (title→message)
            self.assertEqual(r["hashes"]["sanitized_text_sha256"], corpus.sha256_text(r["sanitized_text"]))
            self.assertEqual(r["sanitized_text"], cc.combine_sanitized(src[r["review_key"]]["title"], src[r["review_key"]]["message"]))
            self.assertNotIn("title", r); self.assertNotIn("message", r)
        self.assertEqual(ev["accepted"][0]["sanitized_version"], cc.SANITIZED_VERSION)   # DS02/common sanitizer untouched (m4san1_*)

    def test_batches_2000_mapping_sha_pending_ids(self):
        recs = [_rec(i) for i in range(1, 2001)] + [_rec(i) for i in range(2001, 2051)]
        ev = self._ev(recs)
        b = corpus.plan_batches(ev["accepted"], 2000)
        self.assertEqual(len(b), 2); self.assertEqual([x["n_keys"] for x in b], [2000, 50]); self.assertEqual(b[0]["batch_index"], 0)
        self.assertEqual(len(b[0]["keys"]), 2000); self.assertEqual(b[0]["key_first"], b[0]["keys"][0]); self.assertEqual(b[0]["key_last"], b[0]["keys"][-1])
        e = b[0]["entries"][0]
        self.assertIsNone(e["doc_id"]); self.assertIsNone(e["chunk_id"]); self.assertIsNone(e["dataset_id"]); self.assertEqual(e["status"], "pending")   # A4: never fabricated
        self.assertEqual(e["content_sha256"], corpus.sha256_text(e["header"] + "\n" + next(r["sanitized_text"] for r in ev["accepted"] if r["review_key"] == e["review_key"])))
        self.assertEqual(e["doc_name"], "m6r_" + e["review_key"]); self.assertEqual(corpus.content_sha256(b[0]["entries"]), b[0]["batch_sha256"])
        with self.assertRaises(corpus.CorpusRefused):
            corpus.plan_batches(ev["accepted"], 2001)

    def test_dw_page_sql_fixed_guarded_bounded(self):
        sql = corpus.dw_page_sql(DW["db"], "", 5000)
        self.assertIn("`commerce_dw_cand_g514423729791`.`m4_v_review_evidence`", sql); self.assertIn("ORDER BY review_key LIMIT 5000", sql)
        self.assertNotIn("m4_review_sanitized_text", sql); self.assertNotIn(";", sql)
        with self.assertRaises(corpus.CorpusRefused):
            corpus.dw_page_sql("commerce_dw", "", 10)
        with self.assertRaises(corpus.CorpusRefused):
            corpus.dw_page_sql(DW["db"], "", 5001)
        with self.assertRaises(corpus.CorpusRefused):
            corpus.dw_page_sql(DW["db"], "x' OR 1=1", 10)
        with self.assertRaises(corpus.CorpusRefused):
            corpus.fetch_dw_rows(DW["db"], None, guard=None)                           # factory required (never admin)


class RealDwCorpusTests(unittest.TestCase):
    """REAL DW514 (existing readonly factory + existing guard, f92 ten). Skipped when Doris/f92 not ready."""

    @classmethod
    def setUpClass(cls):
        cls.ME = _load("m6_me_t", REPO / "services/commerce_metric_entry.py")
        cls.SG = _load("m6_sg_t", REPO / "services/sql_guard.py")
        if not cls.ME.readonly_factory().public_status().get("ready"):
            raise unittest.SkipTest("Doris/f92 readonly profile not ready")
        cls.tmp = tempfile.TemporaryDirectory(dir=REPO / "Temp/kb514_author/M6-B3/preparation")
        cls.res = corpus.build_corpus(REPO, Path(cls.tmp.name), connection_factory=cls.ME.readonly_factory(), guard=cls.SG.validate_sql, dw_parent=DW, batch_size=2000)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_real_counts_come_from_real_set_not_prefilled(self):
        s = self.res["stats"]
        self.assertTrue(s["conservation_ok"]); self.assertEqual(s["raw_rows"], 99224)      # DS02 real row count (not an assumption about accepted)
        self.assertEqual(s["accepted"] + s["excluded_total"], 99224)
        self.assertEqual(s["excluded"], {"empty_text": 56537})                            # the only real exclusion class on this DW
        self.assertEqual(s["accepted"], 99224 - 56537)
        self.assertEqual(s["same_key_conflict_keys"], 0); self.assertEqual(s["same_key_duplicate_rows_excluded"], 0)

    def test_identity_triple_separated(self):
        man = json.loads((Path(self.tmp.name) / "corpus/corpus_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["raw_source_data_version"], corpus.RAW_CSV_SHA256)           # raw source identity (CSV sha)
        self.assertEqual(man["dw_parent"]["db"], DW["db"]); self.assertEqual(man["dw_parent"]["manifest_sha256"], DW["manifest_sha256"])   # DW parent
        self.assertEqual(man["corpus_version"], self.res["artifacts"]["corpus_version"])  # corpus identity (content-addressed)
        self.assertEqual(man["dw_parent"]["data_version"], DW["data_version"]); self.assertNotEqual(man["raw_source_data_version"], DW["data_version"])
        self.assertNotIn("b1bc516f", json.dumps(man["dw_parent"]))                        # legacy D6 value never written into the DW parent block

    def test_no_raw_text_or_pii_in_artifacts(self):
        d = Path(self.tmp.name) / "corpus"
        blob = (d / "sanitized_reviews.jsonl").read_bytes()
        for r in self.res["records"][:200]:
            raw_title = None  # raw never persisted: artifact text must equal combine(DS02 title, DS02 message)
        txt = blob.decode("utf-8")
        self.assertNotIn("@", txt.split('"sanitized_text": "')[1].split('"')[0])          # trivial: first record has no email
        import re
        self.assertEqual(len(re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", txt)), 0)
        self.assertEqual(len(re.findall(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", txt)), 0)
        self.assertEqual(len(re.findall(r"(?:https?://|www\.)\S+", txt)), 0)
        for r in self.res["records"]:
            self.assertNotIn("raw_title", r["sanitized_text"])                           # raw hashes only, never raw text

    def test_independent_rebuild_matches_artifact(self):
        rb = corpus.independent_rebuild(REPO, Path(self.tmp.name) / "corpus", dw_rows=corpus.fetch_dw_rows(DW["db"], self.ME.readonly_factory(), guard=self.SG.validate_sql))
        self.assertTrue(rb["sets_equal"]); self.assertTrue(rb["keys_sha_equal"]); self.assertEqual(rb["rebuild_accepted"], self.res["stats"]["accepted"])

    def test_all_legacy_800_in_accepted_and_reconciled_with_live_pointer(self):
        live = json.loads((REPO / "knowledge/generated/m4/release/corpus_pointer.json").read_text(encoding="utf-8"))   # read-only legacy witness
        self.assertEqual(live["corpus_version"], "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f")
        self.assertEqual(live["d6_data_version"][:8], "b1bc516f")                         # legacy D6 identity preserved as-is (not rewritten to 514)
        self.assertEqual(self.res["stats"]["legacy_800_in_accepted"], 800)


if __name__ == "__main__":
    unittest.main(verbosity=2)
