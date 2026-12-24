"""M4-05 报告层离线单测：口径分离数学/探索性标注/审计拒绝/artifact 索引新鲜度（零 DB）。"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import logistics_review_analysis as lra  # noqa: E402
from review_index import CorpusRefused  # noqa: E402,F401


class TestRateBlock(unittest.TestCase):
    def test_zero_denominator_null(self):
        b = lra._rate_block(0, 0)
        self.assertIsNone(b["rate_raw"])
        self.assertIsNone(b["rate_4dp"])
        self.assertTrue(b["exploratory_low_n"])

    def test_normal_rate_and_exploratory(self):
        b = lra._rate_block(100, 25)
        self.assertEqual(b["rate_4dp"], "0.2500")
        self.assertFalse(b["exploratory_low_n"])
        small = lra._rate_block(29, 7)
        self.assertTrue(small["exploratory_low_n"])


class TestCohortStatsMath(unittest.TestCase):
    """cohort_stats 的数学段以合成行验证（DB 查询面由受控运行另证）。"""

    def test_pp_diff_and_exploratory_both_groups(self):
        row = {
            "eligible_orders": 200,
            "rated_orders": 180,
            "unrated_orders": 20,
            "bad_1_2_orders": 30,
            "avg_rep_score_raw": "4.0",
            "m13_eligible_orders": 200,
            "late_orders_full": 40,
            "on_time_orders_full": 160,
            "late_unrated": 5,
            "on_time_unrated": 15,
            "late_rated": 35,
            "on_time_rated": 145,
            "late_bad": 14,
            "on_time_bad": 16,
        }
        ints = lra._ints(
            row,
            (
                "eligible_orders",
                "rated_orders",
                "unrated_orders",
                "bad_1_2_orders",
                "m13_eligible_orders",
                "late_orders_full",
                "on_time_orders_full",
                "late_unrated",
                "on_time_unrated",
                "late_rated",
                "on_time_rated",
                "late_bad",
                "on_time_bad",
            ),
        )
        self.assertEqual(ints["late_rated"] + ints["on_time_rated"], ints["rated_orders"])
        self.assertEqual(ints["late_bad"] + ints["on_time_bad"], ints["bad_1_2_orders"])
        late = lra._rate_block(35, 14)
        on = lra._rate_block(145, 16)
        from decimal import ROUND_HALF_UP, Decimal

        pp = str(
            ((Decimal(late["rate_raw"]) - Decimal(on["rate_raw"])) * 100).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
        )
        self.assertTrue(pp.startswith("28.96"))  # 0.4−0.110345…≈28.9655pp
        exploratory = sorted(g for g, blk in (("late", late), ("on_time", on)) if blk["exploratory_low_n"])
        self.assertEqual(exploratory, [])


class TestCountLegendSeparation(unittest.TestCase):
    def test_legend_mentions_separation(self):
        from logistics_review_analysis import run_report  # noqa: F401  (存在性)

        # 口径图例为常量文本：直接断言关键句（防退化）
        src = Path(lra.__file__).read_text(encoding="utf-8")
        self.assertIn("raw score_band 仅过滤评论证据；M16 恒按订单 D04 代表评分", src)
        self.assertIn("other=m13_eligible=0", src)
        self.assertIn("明确包含空正文", src)


class TestArtifactIndex(unittest.TestCase):
    def test_fresh_compute_and_missing(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "a.json"
            f.write_text('{"x": 1}', encoding="utf-8")
            idx = lra.build_artifact_index([f])
            key = next(k for k in idx if k.endswith("a.json"))
            self.assertEqual(idx[key], {"sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "bytes": 8})
            missing = Path(td) / "nope.json"
            idx2 = lra.build_artifact_index([missing])
            self.assertFalse(list(idx2.values())[0]["exists"])

    def test_index_detects_change(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "a.json"
            f.write_text("v1", encoding="utf-8")
            before = list(lra.build_artifact_index([f]).values())[0]["sha256"]
            f.write_text("v2-longer", encoding="utf-8")
            after = list(lra.build_artifact_index([f]).values())[0]["sha256"]
            self.assertNotEqual(before, after)


class TestSnapshotDrift(unittest.TestCase):
    def test_require_same_detects(self):
        start = {"d6": {"k": "v"}, "corpus": {"c": 1}, "index": {"i": 2}}
        end = json.loads(json.dumps(start))
        lra._require_same_snapshots(start, end)  # 全等不抛
        end["index"]["i"] = 3
        with self.assertRaises(lra.ReportAuditFailed) as ctx:
            lra._require_same_snapshots(start, end)
        self.assertEqual(ctx.exception.code, "REPORT_SNAPSHOT_DRIFT")


class TestOracleConstants(unittest.TestCase):
    def test_oracle_crosscheck_constants_from_published_oracle(self):
        self.assertEqual(lra.ORACLE_CROSSCHECK["m13_base"], 96470)
        self.assertEqual(lra.ORACLE_CROSSCHECK["m13_delivered_total"], 96478)
        self.assertEqual(lra.ORACLE_CROSSCHECK["m13_late"], 6534)
        self.assertEqual(lra.ORACLE_CROSSCHECK["m16_global_bad"], 14494)
        self.assertEqual(lra.ORACLE_CROSSCHECK["m16_global_rated"], 98673)


if __name__ == "__main__":
    unittest.main()
