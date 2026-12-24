"""KB514A — scripts/knowledge/kb514_build_entries.py 单测（隔离 fixture；零 DB、零网络、零 embedding）。

fixture：把已签源文件按 scope witness 的 SHA 复制进 Temp 仓副本（只复制构建器实际读取的文件），
输出到副本的 draft 前缀下——真实仓库的 draft 目录不被测试触碰。
正向：20 metric 唯一 M01..M20、后端 SHA=已签、M07=取消率、M19 四项限定、复用正文 sha==已签、旧 28 去向完整、
      两次构建内容 SHA 相同（确定性）、flags publish_ready/released=false。
负向：重复 ID、依赖 SHA 漂移、依赖缺失、写域外路径/路径穿越、非 20 唯一。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_kb514_build_entries -v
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
for _p in (str(REPO), str(REPO / "services"), str(REPO / "etl"), str(REPO / "scripts/knowledge")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import kb514_build_entries as B  # noqa: E402

SCOPE = json.loads((REPO / B.SCOPE_REL).read_text(encoding="utf-8"))
W = SCOPE["immutable_source_witnesses"]
# 构建器实际读取的全部文件（相对路径 → 期望 SHA；None=由 scope adoption sha 在运行时校验）
DEPS = {
    B.SCOPE_REL: hashlib.sha256((REPO / B.SCOPE_REL).read_bytes()).hexdigest(),
    "config/metrics/commerce_metric_registry20_v1.json": W["config/metrics/commerce_metric_registry20_v1.json"],
    "docs/implementation/runtime/MC-07C_root_adoption.json": SCOPE["metric_facade_adoption_sha256"],
    "docs/implementation/runtime/KB514_plan_revision2_root_adoption.json": SCOPE["plan_adoption_sha256"],
    "docs/implementation/runtime/MC-07B2_root_adoption.json": "b874b19f096e1f315709c2e45e574ae1352d983ada3040848d4c5b5d637a412a",
    "docs/implementation/MC-01/revision3/metric_contracts_v2.json": W[
        "docs/implementation/MC-01/revision3/metric_contracts_v2.json"
    ],
    "config/metrics/commerce_metrics_v1.json": W["config/metrics/commerce_metrics_v1.json"],
    "config/metrics/commerce_metrics_m4_v1.json": W["config/metrics/commerce_metrics_m4_v1.json"],
    "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json": "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2",  # 父 manifest SHA（registry20 ROOT_ADOPTED.parent_514 所签）
    "docs/implementation/DV-02/revision2/ddl_sidecar/ddl_plan_514423729791.json": "b0a85c6b7464b0c3eebec3b9c02a9539bed16f1cbe8c73cc577e56b80e87bbef",
    "knowledge/generated/commerce_m5/kb_manifest.json": W["knowledge/generated/commerce_m5/kb_manifest.json"],
    "docs/implementation/KB514/inventory-v1/compatibility_matrix.json": "21b5e73a8002abae4af8566a586d9ab4ff90e81ad11aabbcb619b81279fd2626",
    "knowledge/generated/m4/release/index_pointer.json": W["knowledge/generated/m4/release/index_pointer.json"],
    "knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json": W[
        "knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json"
    ],
    "knowledge/generated/m4/release/manifests/index__b80e9cc0.json": W[
        "knowledge/generated/m4/release/manifests/index__b80e9cc0.json"
    ],
    "knowledge/generated/m4/release/manifests/corpus__9b660bc6.json": W[
        "knowledge/generated/m4/release/manifests/corpus__9b660bc6.json"
    ],
}


def _mk_repo(root: Path) -> Path:
    for rel in DEPS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, dst)
    return root


class TestBuilder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = _mk_repo(Path(self.tmp.name) / "repo")

    def tearDown(self):
        self.tmp.cleanup()

    def _build(self, **kw):
        return B.build(repo=self.repo, **kw)

    # ---------------- positive ----------------
    def test_20_metric_docs_unique_and_signed_backends(self):
        r = self._build(check_only=True)
        self.assertEqual(r["counts"]["metric"], 20)
        m = self._build(out=B.DRAFT_PREFIX + "/_t")
        ents = json.loads((Path(m["out_dir"]) / "entries.json").read_text(encoding="utf-8"))
        docs = [e for e in ents if e["ktype"] == "metric"]
        self.assertEqual(sorted(d["code"] for d in docs), [f"M{i:02d}" for i in range(1, 21)])
        self.assertEqual(len({d["entry_id"] for d in docs}), 20)
        for d in docs:  # 每项真实接口来源可审：路径+已签 SHA
            self.assertEqual(hashlib.sha256((REPO / d["backend_path"]).read_bytes()).hexdigest(), d["backend_sha256"])
            self.assertIn("callable:", d["body"])
        self.assertEqual({d["backend"] for d in docs}, {"core8_cand_adapter", "engine_v4", "m19_query"})
        self.assertFalse(m["publish_ready"])
        self.assertFalse(m["released"])
        self.assertFalse(m["runtime_compatibility_approved"])
        self.assertEqual(m["default_chat20"], "8/20")

    def test_m07_is_cancel_rate_and_m19_constraints(self):
        m = self._build(out=B.DRAFT_PREFIX + "/_t")
        ents = {e.get("code"): e for e in json.loads((Path(m["out_dir"]) / "entries.json").read_text(encoding="utf-8"))}
        b7 = ents["M07"]["body"]
        self.assertIn("order_status='canceled'", b7)
        self.assertIn("全部下单", b7)
        self.assertIn("非 state 分布", b7)
        self.assertIn("MC-07A/revision3", b7)  # 错误原件声明保留
        b19 = ents["M19"]["body"]
        for s in ("rules_v2 only", "不是投诉率", "无人工 gold", "多标签非互斥", "human_gold", "coverage"):
            self.assertIn(s, b19)
        b10 = ents["M10"]["body"]
        for s in ("ratio", "基期", "min_orders_both_sides=30", "不可比"):
            self.assertIn(s, b10)
        self.assertIn("不缩分母", ents["M11"]["body"])
        self.assertIn("scalar 为多行", ents["M18"]["body"])

    def test_no_d07_ads_endpoint_copied_into_metric_docs(self):
        m = self._build(out=B.DRAFT_PREFIX + "/_t")
        ents = json.loads((Path(m["out_dir"]) / "entries.json").read_text(encoding="utf-8"))
        for d in (e for e in ents if e["ktype"] == "metric"):
            self.assertNotIn("commerce_dw.ads_v_sales_overview", d["body"])  # 目标 514 不存在的 ADS 不作为端点
            self.assertIn("NOT deployed as a chat endpoint", d["body"])

    def test_reused_method_body_is_signed_bytes(self):
        m = self._build(out=B.DRAFT_PREFIX + "/_t")
        ents = json.loads((Path(m["out_dir"]) / "entries.json").read_text(encoding="utf-8"))
        old = {
            e["entry_id"]: e
            for e in json.loads(
                (self.repo / "knowledge/generated/commerce_m5/kb_manifest.json").read_text(encoding="utf-8-sig")
            )["entries"]
        }
        ms = [e for e in ents if e["ktype"] == "method"]
        self.assertEqual(len(ms), 3)  # 只携带 3 条 REUSE_EXACT；2 条 REGENERATE 不迁入
        for e in ms:
            o = old[e["reused_from"]]
            self.assertEqual(e["content_sha256"], o["content_sha256"])
            self.assertEqual(e["body"], "\n".join(o["body_lines"]))
            self.assertTrue(e["reused_body_sha256_verified"])

    def test_old_28_all_have_decision(self):
        m = self._build(out=B.DRAFT_PREFIX + "/_t")
        dec = json.loads((Path(m["out_dir"]) / "entry_decisions.json").read_text(encoding="utf-8"))
        old_ids = {
            e["entry_id"]
            for e in json.loads(
                (self.repo / "knowledge/generated/commerce_m5/kb_manifest.json").read_text(encoding="utf-8-sig")
            )["entries"]
        }
        self.assertEqual(dec["old_total"], 28)
        self.assertEqual({r["old_entry_id"] for r in dec["old_entries"]}, old_ids)
        self.assertEqual(dec["disposition_counts"], {"REUSE_EXACT": 11, "REGENERATE": 14, "LEGACY_ONLY": 3})
        self.assertTrue(all(r["decision"] for r in dec["old_entries"]))
        self.assertEqual(len(dec["merge_rule"]), 20)  # 逐 code 合并/替换，不假设净增 12
        self.assertFalse(dec["merge_rule"][0]["rule"].startswith("net"))

    def test_determinism_same_inputs_same_content_sha(self):
        a = self._build(out=B.DRAFT_PREFIX + "/_d1")
        b = self._build(out=B.DRAFT_PREFIX + "/_d2")
        for k in ("entries_sha256", "chunks_sha256", "entry_decisions_sha256", "provenance_sha256"):
            self.assertEqual(a[k], b[k], k)
        for f in ("entries.json", "chunks.json", "entry_decisions.json", "provenance.json"):
            self.assertEqual((Path(a["out_dir"]) / f).read_bytes(), (Path(b["out_dir"]) / f).read_bytes(), f)
        ma = json.loads((Path(a["out_dir"]) / "entry_manifest.json").read_text(encoding="utf-8"))
        mb = json.loads((Path(b["out_dir"]) / "entry_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(ma["manifest_content_sha256"], mb["manifest_content_sha256"])  # manifest 内容 hash 不含墙钟
        self.assertIn("generated_at_utc", ma["generation"])  # 墙钟只在 generation；不在 content hash 内
        self.assertNotIn("generated_at_utc", json.dumps({k: v for k, v in ma.items() if k != "generation"}))

    def test_real_draft_not_touched_by_tests(self):
        real = REPO / B.DRAFT_PREFIX
        before = {p.name: p.read_bytes() for p in real.glob("*.json")}
        self._build(out=B.DRAFT_PREFIX + "/_t")
        self.assertEqual({p.name: p.read_bytes() for p in real.glob("*.json")}, before)

    # ---------------- negative ----------------
    def test_refuse_dependency_sha_drift(self):
        p = self.repo / "config/metrics/commerce_metric_registry20_v1.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["metrics"][0]["name"] += " "
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(B.BuildRefused) as c:
            self._build(check_only=True)
        self.assertEqual(c.exception.code, "DEPENDENCY_SHA_DRIFT")

    def test_refuse_dependency_missing(self):
        (self.repo / "docs/implementation/MC-01/revision3/metric_contracts_v2.json").unlink()
        with self.assertRaises(B.BuildRefused) as c:
            self._build(check_only=True)
        self.assertEqual(c.exception.code, "DEPENDENCY_MISSING")

    def test_refuse_out_of_write_scope_even_on_check(self):
        for bad in (
            "knowledge/generated/commerce_m5/x",
            B.BUNDLE_DIR + "/release",
            B.BUNDLE_DIR + "/draft/../release/current.json",
        ):
            with self.subTest(bad=bad), self.assertRaises(B.BuildRefused) as c:
                self._build(check_only=True, out=bad)
            self.assertEqual(c.exception.code, "OUT_OF_WRITE_SCOPE")

    def test_refuse_duplicate_entry_id(self):
        orig = B._metric_docs

        def dup(reg, contracts, base, m4, adoption, w):
            d = orig(reg, contracts, base, m4, adoption, w)
            d.append(dict(d[0]))
            return d

        B._metric_docs = dup
        try:
            with self.assertRaises(B.BuildRefused) as c:
                self._build(check_only=True)
            self.assertEqual(c.exception.code, "METRIC_DOCS_NOT_20_UNIQUE")
        finally:
            B._metric_docs = orig

    def test_refuse_parent_identity_mismatch(self):
        p = (
            self.repo
            / "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json"
        )
        d = json.loads(p.read_text(encoding="utf-8"))
        d["data_version"] = "0" * 64
        p.write_text(json.dumps(d), encoding="utf-8")
        with self.assertRaises(B.BuildRefused) as c:
            self._build(check_only=True)
        self.assertEqual(c.exception.code, "DEPENDENCY_SHA_DRIFT")  # 父 manifest 字节先被 SHA 拦截

    def test_entry_id_shape(self):
        with self.assertRaises(B.BuildRefused):
            B._entry("metric:../x", "metric", "t", ["a"])
        with self.assertRaises(B.BuildRefused):
            B._entry("Metric:ok", "metric", "t", ["a"])

    def test_draft_output_has_no_release_pointer_files(self):
        m = self._build(out=B.DRAFT_PREFIX + "/_t")
        names = {p.name for p in Path(m["out_dir"]).iterdir()}
        self.assertEqual(
            names, {"entries.json", "chunks.json", "entry_decisions.json", "provenance.json", "entry_manifest.json"}
        )
        self.assertNotIn("current.json", names)
        self.assertNotIn("gate.json", names)


if __name__ == "__main__":
    unittest.main()
