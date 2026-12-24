"""KB514C — scripts/knowledge/kb514_finalize_candidate.py 单测（隔离仓副本；不触碰真实 candidate/draft）。

fixture：把 finalizer 实际读取的已签源（49 draft 五文件、旧 manifest、M4 pointer/binding、registry20、schema snapshot）
按 pinned SHA 复制进 Temp 仓副本；输出到副本的 candidate 前缀子目录。
覆盖：28 逐 ID 无 pending 且每条有证据 / LEGACY 恰 3 / 已签 REGENERATE 不得被判 LEGACY / 20 metric 唯一 + M07 取消率 /
      3 method 逐字节复用（sha==旧已签）/ 头为 [commerce_kb] 产品格式 / body 字节==entry.body / counts 按实 /
      candidate publish_ready=true released=false dataset_id=None / 确定性（两次构建内容 SHA 相同，generation 单列）/
      负向：自由路径、重复 id、坏/旧头、body 漂移、跨 type、未解决去向、源 SHA 漂移。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_kb514_finalize_candidate -v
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
for _p in (str(REPO), str(REPO / "services"), str(REPO / "scripts/knowledge")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import kb514_finalize_candidate as F  # noqa: E402
from commerce_knowledge_release_v2 import parse_header  # noqa: E402 — 已签产品解析器

DEPS = {
    **{f"{F.DRAFT}/{n}": s for n, s in F.DRAFT_WITNESS.items()},
    F.OLD_MANIFEST: F.OLD_MANIFEST_SHA,
    F.M4_POINTER: F.M4_POINTER_SHA,
    F.M4_BINDING: F.M4_BINDING_SHA,
    F.REGISTRY: F.REGISTRY_SHA,
    F.SNAPSHOT: F.SNAPSHOT_SHA,
}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _repo(root: Path) -> Path:
    for rel in DEPS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, dst)
    return root


class TestFinalizer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = _repo(Path(self.tmp.name) / "repo")

    def tearDown(self):
        self.tmp.cleanup()

    def _build(self, **kw):
        kw.setdefault("out", F.CANDIDATE_PREFIX + "/_t")
        return F.build(repo=self.repo, **kw)

    def _files(self, r):
        o = Path(r["out_dir"])
        return {
            n: json.loads((o / (n + ".json")).read_text(encoding="utf-8"))
            for n in ("entries", "chunks", "entry_decisions", "provenance", "entry_manifest")
        }

    # ---------------- content ----------------
    def test_old28_all_resolved_with_evidence_and_legacy_exactly_3(self):
        f = self._files(self._build())
        dec = f["entry_decisions"]
        self.assertEqual(dec["old_total"], 28)
        self.assertEqual(dec["old_pending"], 0)
        self.assertEqual(dec["signed_classification_counts"], {"REUSE_EXACT": 11, "REGENERATE": 14, "LEGACY_ONLY": 3})
        self.assertEqual(dec["byte_reuse_actual"], 3)  # 分类 11 ≠ 字节复用 3（如实）
        self.assertEqual(
            sorted(r["old_entry_id"] for r in dec["old_entries"] if r["decision"] == "LEGACY_ONLY_STAY_OLD"),
            [
                "schema:m4:m4_review_index_map",
                "schema:m4:m4_review_sanitized_text",
                "schema:m4:m4_v_review_evidence_v2",
            ],
        )
        ents = {e["entry_id"] for e in f["entries"]}
        for r in dec["old_entries"]:
            self.assertTrue(r["evidence"], r["old_entry_id"])
            self.assertNotEqual(r["decision"], "REGENERATE_PENDING_IN_LATER_BATCH")
            if r["new_entry_id"]:
                self.assertIn(r["new_entry_id"], ents, r["old_entry_id"])
        # 已签 REGENERATE 的 11 条原 pending 全部有真实去向（非改名/删除）
        for oid in (
            "schema:d07:ads_v_category_monthly_d07",
            "schema:d07:ads_v_category_ranking",
            "schema:d07:dws_logistics_monthly",
            "schema:d07:dws_sales_monthly",
            "schema:d07:v_order_logistics",
            "schema:m4:m4_v_category_member",
            "schema:m4:m4_v_order_scope",
            "schema:m4:m4_v_review_evidence",
            "metric:m4:m4_review_evidence_readiness",
            "method:monthly_catalog_boundary",
            "method:kb_scope_and_limits",
        ):
            row = next(r for r in dec["old_entries"] if r["old_entry_id"] == oid)
            self.assertIn(
                row["decision"],
                (
                    "MAPPED_LEGACY_ENDPOINT_DOC",
                    "MAPPED_TO_CANDIDATE_SCHEMA_DOC",
                    "REGENERATED_FROM_CURRENT_IMPLEMENTATION",
                ),
                oid,
            )
            self.assertIn(row["new_entry_id"], ents)

    def test_ads_v_sales_overview_retired_not_published_with_stale_endpoint(self):
        f = self._files(self._build())
        row = next(
            r for r in f["entry_decisions"]["old_entries"] if r["old_entry_id"] == "schema:d07:ads_v_sales_overview"
        )
        self.assertEqual(row["decision"], "RETIRED_ENDPOINT_MAPPING_DOC")
        self.assertFalse(
            any(e["entry_id"] == "schema:d07:ads_v_sales_overview" for e in f["entries"])
        )  # 不迁入旧失真正文
        m = next(e for e in f["entries"] if e["entry_id"] == "schema:kb514:legacy_d07_endpoint_mapping")
        self.assertIn("不存在", m["body"])
        self.assertIn("不新增任何 view/DDL", m["body"])
        self.assertIn("退役", m["body"])

    def test_20_metrics_unique_m07_truth_and_semantics_kept(self):
        f = self._files(self._build())
        by = {e.get("code"): e for e in f["entries"] if e["ktype"] == "metric" and e.get("code")}
        self.assertEqual(sorted(by), [f"M{i:02d}" for i in range(1, 21)])
        self.assertIn("order_status='canceled'", by["M07"]["body"])
        self.assertIn("全部下单", by["M07"]["body"])
        self.assertIn("min_orders_both_sides=30", by["M10"]["body"])
        self.assertIn("不缩分母", by["M11"]["body"])
        self.assertIn("scalar 为多行", by["M18"]["body"])
        for s in ("rules_v2 only", "不是投诉率", "无人工 gold", "多标签非互斥"):
            self.assertIn(s, by["M19"]["body"])
        self.assertEqual(
            f["entry_manifest"]["counts"], {"metric": 21, "schema": 27, "method": 5, "total": 53}
        )  # 按实际覆盖，非拍脑袋

    def test_three_methods_reused_byte_exact_and_headers_are_product_format(self):
        f = self._files(self._build())
        old = json.loads((self.repo / F.OLD_MANIFEST).read_text(encoding="utf-8-sig"))
        om = {e["entry_id"]: e for e in old["entries"]}
        cb = {c["entry_id"]: c for c in f["chunks"]}
        for old_id, new_id in F.OLD_METHOD_REUSE.items():
            e = next(x for x in f["entries"] if x["entry_id"] == new_id)
            self.assertEqual(e["body"], "\n".join(om[old_id]["body_lines"]))
            self.assertEqual(e["content_sha256"], om[old_id]["content_sha256"])
        for e in f["entries"]:  # 每条头=产品格式；body==entry.body；ktype 一致
            first, _, body = cb[e["entry_id"]]["content"].partition("\n")
            h = parse_header(first, "[commerce_kb]")
            self.assertIsNotNone(h, e["entry_id"])
            self.assertEqual(h["entry_id"], e["entry_id"])
            self.assertEqual(h["ktype"], e["ktype"])
            self.assertEqual(h["kb_version"], F.KB_VERSION)
            self.assertEqual(h["content_sha256"], e["content_sha256"])
            self.assertEqual(body, e["body"])
            self.assertEqual(hashlib.sha256(body.encode()).hexdigest(), e["content_sha256"])
        self.assertTrue(all(c["content"].startswith("[commerce_kb] ") for c in f["chunks"]))
        self.assertFalse(any(c["content"].startswith("entry_id: ") for c in f["chunks"]))  # 旧无标签头已全部转换

    def test_regenerated_docs_cite_real_facts_and_boundaries(self):
        f = self._files(self._build())
        by = {e["entry_id"]: e for e in f["entries"]}
        r = by["metric:kb514:review_evidence_readiness"]["body"]
        for s in (F.M4_POINTER_SHA, "index_ready=800", "text_ready=800", "LEGACY_ONLY", "pending"):
            self.assertIn(s, r)
        s = by["method:kb514:kb_scope_and_limits"]["body"]
        for t in ("8/20", "六类知识覆盖未齐", "800 条子集", "RFM / Cohort / ABC", "不得宣称可执行", "fail-closed"):
            self.assertIn(t, s)
        c = by["method:kb514:query_catalog_boundary"]["body"]
        for t in ("M01..M20", "mom_pct=NULL", "已被 registry20 取代", "不缩分母"):
            self.assertIn(t, c)

    def test_candidate_state_truthful_and_candidate_not_marked_released(self):
        m = self._files(self._build())["entry_manifest"]
        self.assertTrue(m["publish_ready"])
        self.assertFalse(m["released"])
        self.assertIsNone(m["dataset_id"])
        self.assertEqual(m["dataset_name"], "commerce_kb_514_" + F.KB_VERSION)
        self.assertTrue(m["ready_for_independent_review"])
        self.assertFalse(m["actual_published"])
        self.assertFalse(m["runtime_compatibility_approved"])
        self.assertFalse(m["local_release"])
        self.assertEqual(m["default_chat20"], "8/20")
        for k in ("dw514_parent", "index_reference"):
            self.assertIn(k, m)

    def test_determinism_and_generation_isolated(self):
        a = self._build(out=F.CANDIDATE_PREFIX + "/_d1")
        b = self._build(out=F.CANDIDATE_PREFIX + "/_d2")
        for k in (
            "entries_sha256",
            "chunks_sha256",
            "entry_decisions_sha256",
            "provenance_sha256",
            "manifest_content_sha256",
        ):
            self.assertEqual(a[k], b[k], k)
        for n in ("entries.json", "chunks.json", "entry_decisions.json", "provenance.json"):
            self.assertEqual((Path(a["out_dir"]) / n).read_bytes(), (Path(b["out_dir"]) / n).read_bytes(), n)
        ma = json.loads((Path(a["out_dir"]) / "entry_manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn(
            "generated_at_utc", json.dumps({k: v for k, v in ma.items() if k != "generation"})
        )  # 墙钟只在 generation

    def test_draft_originals_not_modified_and_check_only_writes_nothing(self):
        before = {n: sha(self.repo / f"{F.DRAFT}/{n}") for n in F.DRAFT_WITNESS}
        r = F.build(repo=self.repo, check_only=True)
        self.assertTrue(r["check_only"])
        self.assertFalse((self.repo / F.CANDIDATE_PREFIX).exists())
        self._build()
        self.assertEqual(before, {n: sha(self.repo / f"{F.DRAFT}/{n}") for n in F.DRAFT_WITNESS})

    # ---------------- negatives ----------------
    def test_refuse_out_of_scope_or_traversal_path(self):
        for bad in (
            "knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/draft",
            "knowledge/generated/commerce_kb_514/release",
            F.CANDIDATE_PREFIX + "/../release/current.json",
            F.CANDIDATE_PREFIX + "/_t/../../x",
        ):
            with self.subTest(bad=bad), self.assertRaises(F.FinalizeRefused) as c:
                self._build(out=bad, check_only=True)
            self.assertEqual(c.exception.code, "OUT_OF_WRITE_SCOPE")

    def test_refuse_source_sha_drift(self):
        p = self.repo / F.REGISTRY
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        d["metrics"][0]["name"] += " "
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(F.FinalizeRefused) as c:
            F.build(repo=self.repo, check_only=True)
        self.assertEqual(c.exception.code, "SOURCE_SHA_DRIFT")

    def _mutate_draft(self, fn):
        p = self.repo / f"{F.DRAFT}/entries.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        fn(d)
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        m = self.repo / f"{F.DRAFT}/entry_manifest.json"
        md = json.loads(m.read_text(encoding="utf-8"))
        md["entries_sha256"] = F._sha_t(F._canon(json.loads(p.read_text(encoding="utf-8"))))
        m.write_text(json.dumps(md, ensure_ascii=False), encoding="utf-8")
        F.DRAFT_WITNESS["entries.json"] = sha(p)
        F.DRAFT_WITNESS["entry_manifest.json"] = sha(m)

    def test_refuse_body_drift_duplicate_id_cross_type_and_missing_metric(self):
        orig = dict(F.DRAFT_WITNESS)
        try:

            def case(fn, code):
                self.setUp()
                try:
                    self._mutate_draft(fn)
                    with self.assertRaises(F.FinalizeRefused) as c:
                        F.build(repo=self.repo, check_only=True)
                    self.assertEqual(c.exception.code, code)
                finally:
                    F.DRAFT_WITNESS.clear()
                    F.DRAFT_WITNESS.update(orig)

            case(lambda d: d[0].__setitem__("body", d[0]["body"] + " "), "BODY_SHA_MISMATCH")
            case(
                lambda d: d.append(dict(next(e for e in d if e["ktype"] == "method"))), "DUPLICATE_ENTRY_ID"
            )  # 重复非 metric → 撞重复检查
            case(
                lambda d: d.append(dict(d[0])), "METRIC_DOCS_NOT_20_UNIQUE"
            )  # 重复 metric → 先撞 20 唯一规则（同为 fail-closed）
            case(
                lambda d: d.remove(next(e for e in d if e["ktype"] == "metric" and e.get("code") == "M07")),
                "METRIC_DOCS_NOT_20_UNIQUE",
            )
            case(
                lambda d: next(e for e in d if e["ktype"] == "method").__setitem__("ktype", "review"),
                "ENTRY_SHAPE_INVALID",
            )  # 跨 ktype（非 metric，避免先撞 20 唯一规则）
        finally:
            F.DRAFT_WITNESS.clear()
            F.DRAFT_WITNESS.update(orig)

    def test_refuse_bad_reused_body(self):
        orig = dict(F.DRAFT_WITNESS)
        try:

            def fn(d):
                for e in d:
                    if e["entry_id"] == "method:kb514:m16_cohort_caliber":
                        e["body"] = "tampered"
                        e["content_sha256"] = F._sha_t("tampered")

            self._mutate_draft(fn)
            with self.assertRaises(F.FinalizeRefused) as c:
                F.build(repo=self.repo, check_only=True)
            self.assertEqual(c.exception.code, "REUSED_BODY_SHA_MISMATCH")
        finally:
            F.DRAFT_WITNESS.clear()
            F.DRAFT_WITNESS.update(orig)

    def test_unresolved_or_misclassified_old_entry_refused(self):
        # 把一个已签 REGENERATE 的旧 id 的真实去向映射删掉 → 必须拒（LEGACY_MISCLASSIFIED），不得静默当 legacy
        orig = set(F.OLD_D07_TO_MAPPING)
        orig_map = dict(F.OLD_METRIC_TO_NEW)
        try:
            F.OLD_D07_TO_MAPPING.discard("schema:d07:dws_sales_monthly")
            with self.assertRaises(F.FinalizeRefused) as c:
                F.build(repo=self.repo, check_only=True)
            self.assertEqual(c.exception.code, "LEGACY_MISCLASSIFIED")
        finally:
            F.OLD_D07_TO_MAPPING.clear()
            F.OLD_D07_TO_MAPPING.update(orig)
            F.OLD_METRIC_TO_NEW.clear()
            F.OLD_METRIC_TO_NEW.update(orig_map)

    def test_finalizer_does_not_write_approvals_or_release(self):
        r = self._build()
        self.assertEqual(
            {p.name for p in Path(r["out_dir"]).iterdir()},
            {"entries.json", "chunks.json", "entry_decisions.json", "provenance.json", "entry_manifest.json"},
        )
        self.assertFalse((self.repo / "knowledge/generated/commerce_kb_514/approvals").exists())
        self.assertFalse((self.repo / "knowledge/generated/commerce_kb_514/release").exists())


if __name__ == "__main__":
    unittest.main()
