"""M4-03 抽样/清洗文本组合/交叉核对 离线单测（纯函数；零 DB 零网络）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import m4_corpus_common as cc  # noqa: E402


def _pool(n: int = 900) -> list[dict]:
    """合成 pool：review_key 决定 strata，保证各格/各州/对照组均有成员。"""
    bands = ["bad", "mid", "good"]
    logis = ["late", "on_time", "other"]
    states = [f"S{i:02d}" for i in range(10)]
    pool = []
    for i in range(n):
        score = {"bad": 1, "mid": 3, "good": 5}[bands[i % 3]]
        m13, lg = (1, logis[(i // 3) % 3]) if (i // 3) % 3 < 2 else (0, None)
        pool.append(
            {
                "review_key": f"rk_{'0123456789abcdef'}_{i:06d}",
                "review_score": score,
                "m13_eligible": m13,
                "late_group": lg,
                "customer_state": states[i % 10],
            }
        )
    return pool


class TestSelection(unittest.TestCase):
    def test_deterministic_rerun_same_sample(self):
        a = cc.select_sample(_pool())
        b = cc.select_sample(_pool())
        self.assertEqual(a["selected"], b["selected"])
        self.assertEqual(a["phases"], b["phases"])

    def test_n_target_and_bounds(self):
        out = cc.select_sample(_pool(2000))
        self.assertEqual(len(out["selected"]), cc.N_TARGET)
        self.assertTrue(cc.N_MIN <= cc.N_TARGET <= cc.N_MAX)

    def test_cell_coverage_floor(self):
        out = cc.select_sample(_pool(900))
        per_cell = {}
        bands = ["bad", "mid", "good"]
        logis = ["late", "on_time", "other"]
        sel = set(out["selected"])
        for i in range(900):
            k = f"rk_0123456789abcdef_{i:06d}"
            if k in sel:
                per_cell[(bands[i % 3], logis[(i // 3) % 3])] = per_cell.get((bands[i % 3], logis[(i // 3) % 3]), 0) + 1
        for cell, cnt in per_cell.items():
            self.assertLessEqual(cc.P1_CELL_QUOTA, cnt, f"cell {cell} 未达覆盖下限")

    def test_control_target(self):
        pool = _pool(3000)
        out = cc.select_sample(pool)
        ctrl = set()
        for i in range(3000):
            ctrl.add(f"rk_0123456789abcdef_{i:06d}")
        sel = set(out["selected"])
        n_ctrl = sum(1 for k in sel if int(k[-6:]) % 3 == 2 and ((int(k[-6:]) // 3) % 3) == 1)
        self.assertGreaterEqual(n_ctrl, cc.P3_CONTROL_TARGET)

    def test_seed_changes_ranking(self):
        a = cc.select_sample(_pool(1500), seed="s1")
        b = cc.select_sample(_pool(1500), seed="s2")
        self.assertNotEqual(a["selected"], b["selected"])

    def test_pool_too_small_fills_all(self):
        out = cc.select_sample(_pool(120))
        self.assertEqual(len(out["selected"]), 120)


class TestStrataAndText(unittest.TestCase):
    def test_score_band_boundaries(self):
        self.assertEqual(cc.score_band_of(1), "bad")
        self.assertEqual(cc.score_band_of(2), "bad")
        self.assertEqual(cc.score_band_of(3), "mid")
        self.assertEqual(cc.score_band_of(5), "good")
        self.assertIsNone(cc.score_band_of(0))
        self.assertIsNone(cc.score_band_of(None))

    def test_logistics_group(self):
        self.assertEqual(cc.logistics_group_of(1, "late"), "late")
        self.assertEqual(cc.logistics_group_of(1, "on_time"), "on_time")
        self.assertEqual(cc.logistics_group_of(0, None), "other")
        self.assertEqual(cc.logistics_group_of(1, None), "other")

    def test_combine_sanitized(self):
        self.assertEqual(cc.combine_sanitized("T", "M"), "T\nM")
        self.assertEqual(cc.combine_sanitized(None, "M"), "M")
        self.assertEqual(cc.combine_sanitized("T", None), "T")
        self.assertEqual(cc.combine_sanitized("", ""), "")
        self.assertNotEqual(cc.SANITIZED_VERSION, "")
        self.assertLessEqual(len(cc.SANITIZED_VERSION), 64)

    def test_pii_scan_residual_and_tokens(self):
        rules = cc.load_ds02_rules()
        clean = "produto ótimo [url] chegou [phone]"
        scan = cc.pii_scan(clean, rules)
        self.assertEqual(
            scan["residual_url"] + scan["residual_email"] + scan["residual_cpf"] + scan["residual_phone"], 0
        )
        self.assertEqual(scan["mask_tokens"]["url"], 1)
        self.assertEqual(scan["mask_tokens"]["phone"], 1)
        leak = "ligue 11 91234-5678 ou a@b.com"
        scan2 = cc.pii_scan(leak, rules)
        self.assertGreater(scan2["residual_phone"] + scan2["residual_email"], 0)


class TestCrosscheck(unittest.TestCase):
    def test_equal_rows_pass(self):
        cand = {
            "review_id": "r1",
            "order_id": "o1",
            "review_score": 4,
            "review_creation_date": "2027-01-01 10:00:00",
            "review_answer_timestamp": "2027-01-02 09:00:00",
        }
        ds02 = dict(cand)
        self.assertEqual(cc.crosscheck_fields(cand, ds02), [])

    def test_mismatches_detected(self):
        cand = {
            "review_id": "r1",
            "order_id": "o1",
            "review_score": 4,
            "review_creation_date": "2027-01-01 10:00:00",
            "review_answer_timestamp": "2027-01-02 09:00:00",
        }
        ds02 = {
            "review_id": "rX",
            "order_id": "o1",
            "review_score": 5,
            "review_creation_date": "2027-01-01 10:00:01",
            "review_answer_timestamp": None,
        }
        bad = cc.crosscheck_fields(cand, ds02)
        self.assertIn("review_id", bad)
        self.assertIn("review_score", bad)
        self.assertIn("review_creation_date", bad)
        self.assertIn("review_answer_timestamp", bad)

    def test_ts_norm_truncates_fractional(self):
        self.assertEqual(cc._norm_ts("2027-01-01 10:00:00.500"), "2027-01-01 10:00:00")
        self.assertIsNone(cc._norm_ts(None))


if __name__ == "__main__":
    unittest.main()
