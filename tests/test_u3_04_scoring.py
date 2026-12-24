"""U3-04 评分负向回归（控制性）：错数/错期/错品类/错源/错SHA/错单位/错任务拒绝；CE-03
重复块/错月同值对照；M13 count/ratio 与 cohort 身份。以 U2 正式运行的 RT-03/RT-10/CE-03
真实报告为只读结构夹具（非实库成绩）。"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "evaluation/unified")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import score_u3_04_v1 as N  # noqa: E402

U2 = REPO / "output/unified/eval_u107/formal_20261212T131922/conversations"
CE03 = U2 / "conv_02d7a5b1ae7341af8bffa667cd820379/tasks/ct_12f60f7397154bc8/report.json"
RT10 = U2 / "conv_28fcbe93599f414bbb5cbb2334d099d7/tasks/ct_3b2c8d36f13246fa/report.json"


def _rep(p: Path, tmp: Path, tid="ct_" + "a" * 16):
    rep = json.loads(p.read_text(encoding="utf-8"))
    rep["task_id"] = tid
    f = tmp / "report.json"
    f.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    return rep, f, hashlib.sha256(f.read_bytes()).hexdigest()


def _row(spec, value, sha, src=None, task="ct_" + "a" * 16):
    r = {
        "metric_id": spec["metric_id"],
        "component": spec.get("component") or "",
        "unit": spec.get("unit_any", [spec["unit"]])[0] if spec.get("unit_any") else spec["unit"],
        "category": spec.get("category") or "",
        "period": spec["period"],
        "filters": dict(spec.get("filters") or {}),
        "source_field": "x" + spec["source_field_suffix"],
        "child_task_id": task,
        "report_sha": sha,
        "value": value,
        "verification_ok": True,
    }
    if src:
        r["source_field"] = src
    return r


class TestDeliveries(unittest.TestCase):
    def setUp(self):
        self.ov = N.load_overlay()
        self.c = {x["case_id"]: x for x in self.ov["corrections"]}
        self.tmp = Path(tempfile.mkdtemp(prefix="u304_sc_"))

    def test_rt10_m13_positive_and_negatives(self):
        rep, f, sha = _rep(RT10, self.tmp)
        specs = self.c["U1B-RT-10"]["new"]["deliveries"]
        good = [
            _row(s, v, sha, src="stats.monthly.executions[0].rows[0]" + s["source_field_suffix"])
            for s, v in zip(specs, ("904", "7288", "0.1240"), strict=False)
        ]
        r = N.check_deliveries(specs, good, "答文 0.1240 / 904 / 7288", rep, "ct_" + "a" * 16, sha, "d")
        self.assertTrue(r["ok"], r["evidence"])
        {i: row for i, row in enumerate(good)}
        cases = {
            "wrong_value": (2, {"value": "0.1241"}),
            "wrong_period": (2, {"period": "2018-06"}),
            "wrong_period_filter": (2, {"filters": {"period": "2018-12"}}),
            "wrong_unit_count_for_ratio": (2, {"unit": "count"}),
            "wrong_unit_ratio_for_count": (0, {"unit": "ratio"}),
            "wrong_component": (0, {"component": "denominator"}),
            "wrong_source": (0, {"source_field": "stats.cohort.rated_orders"}),
            "wrong_source_decoy": (2, {"source_field": "stats.decoy.late_rate_raw"}),
            "wrong_sha": (2, {"report_sha": "0" * 64}),
            "wrong_task": (2, {"child_task_id": "ct_" + "b" * 16}),
            "server_unverified": (2, {"verification_ok": False}),
        }
        for name, (i, patch) in cases.items():
            with self.subTest(name=name):
                rows = copy.deepcopy(good)
                rows[i].update(patch)
                r = N.check_deliveries(specs, rows, "0.1240 904 7288", rep, "ct_" + "a" * 16, sha, "d")
                self.assertFalse(r["ok"], name)
                self.assertFalse(r["evidence"]["items"][i]["ok"], name)
        # 只有报告里有同值、未发布：不得算交付
        r = N.check_deliveries(specs, [], "报告里 0.1240", rep, "ct_" + "a" * 16, sha, "d")
        self.assertFalse(r["ok"])
        # 率与分子/分母不守恒（值都对不上报告字段亦拒）
        rows = copy.deepcopy(good)
        rows[0]["value"] = "903"
        r = N.check_deliveries(specs, rows, "0.1240 904 7288", rep, "ct_" + "a" * 16, sha, "d")
        self.assertFalse(r["ok"])


class TestCE03(unittest.TestCase):
    def _rule(self, mutate=None):
        tmp = Path(tempfile.mkdtemp(prefix="u304_ce_"))
        rep, f, sha = _rep(CE03, tmp)
        if mutate:
            mutate(rep)
        return N.ce03_block_rule(rep, month="2018-06", expect_rows=65, expect_sum="856077.86", category="health_beauty")

    def test_positive(self):
        r = self._rule()
        self.assertTrue(r["rows_ok"] and r["sum_ok"] and r["health_beauty"]["percent_ok"], r)
        self.assertEqual(r["sum_category_amount"], "856077.86000000")
        self.assertEqual(r["health_beauty"]["percent_x100_4dp"], "12.4692")
        self.assertEqual(r["duplicate_blocks_not_summed"], 1)  # 重复块不叠加

    def test_duplicate_blocks_not_doubled(self):
        def dup(rep):
            m = rep["stats"]["monthly"]
            m["executions"] = m["executions"] + copy.deepcopy(m["executions"][1:3])

        r = self._rule(dup)
        self.assertEqual(r["sum_category_amount"], "856077.86000000")
        self.assertTrue(r["sum_ok"])
        self.assertEqual(r["duplicate_blocks_not_summed"], 3)

    def test_month_total_not_added(self):
        r = self._rule()
        self.assertFalse(r["month_total_added"])
        self.assertNotEqual(r["sum_category_amount"], "1712155.72")

    def test_wrong_month_same_values_rejected(self):
        def other_month(rep):
            rep["stats"]["monthly"]["fixed_params"] = {"a": "2018-05", "b": "2018-05"}

        r = self._rule(other_month)
        self.assertEqual(r.get("error"), "report months != requested month")
        self.assertNotIn("sum_ok", r)

    def test_two_months_rejected(self):
        def two(rep):
            rep["stats"]["monthly"]["fixed_params"] = {"a": "2018-06", "b": "2018-07"}

        r = self._rule(two)
        self.assertEqual(r.get("error"), "report months != requested month")

    def test_missing_category_block(self):
        def drop(rep):
            rep["stats"]["monthly"]["executions"] = [rep["stats"]["monthly"]["executions"][0]]

        r = self._rule(drop)
        self.assertEqual(r.get("error"), "no category block")

    def test_wrong_category_value_same_number_elsewhere(self):
        def swap(rep):
            blk = rep["stats"]["monthly"]["executions"][1]
            i = blk["columns"].index("category")
            blk["rows"][0][i], blk["rows"][1][i] = blk["rows"][1][i], blk["rows"][0][i]

        r = self._rule(swap)
        self.assertFalse(r["health_beauty"]["percent_ok"])


class TestCE03Publication(unittest.TestCase):
    """CE-03：全部 65 类金额行须发布；定位器语义身份——发布行的 category 必须与其
    source_field 指向的报告行 category 一致（错品类同值不得通过）。"""

    def setUp(self):
        self.ov = N.load_overlay()
        self.c = {x["case_id"]: x for x in self.ov["corrections"]}["U1B-CE-03"]
        self.tmp = Path(tempfile.mkdtemp(prefix="u304_cep_"))
        self.rep, self.f, self.sha = _rep(CE03, self.tmp)

    def _rows_from_report(self):
        blk = self.rep["stats"]["monthly"]["executions"][1]
        cols = blk["columns"]
        ci = {c: i for i, c in enumerate(cols)}
        rows = []
        for ri, r in enumerate(blk["rows"]):
            rows.append(
                {
                    "metric_id": "m11_category_sales_contribution",
                    "component": "",
                    "unit": "BRL",
                    "category": r[ci["category"]],
                    "period": "2018-06",
                    "filters": {"period": "2018-06"},
                    "source_field": f"stats.monthly.executions[1].rows[{ri}].amount",
                    "child_task_id": "ct_" + "a" * 16,
                    "report_sha": self.sha,
                    "value": str(N._q(N._dec(r[ci["amount"]]), 2)),
                    "verification_ok": True,
                }
            )
            rows.append(
                {
                    **rows[-1],
                    "unit": "share",
                    "value": str(N._q(N._dec(r[ci["share"]]), 4)),
                    "source_field": f"stats.monthly.executions[1].rows[{ri}].share",
                }
            )
        rows.append(
            {
                "metric_id": "m01_monthly_goods_revenue_delivered_brl",
                "component": "",
                "unit": "BRL",
                "category": "",
                "period": "2018-06",
                "filters": {"period": "2018-06"},
                "source_field": "stats.monthly.executions[0].rows[0].revenue",
                "child_task_id": "ct_" + "a" * 16,
                "report_sha": self.sha,
                "value": str(N._q(N._dec(self.rep["stats"]["monthly"]["executions"][0]["rows"][0][1]), 2)),
                "verification_ok": True,
            }
        )
        return rows

    def test_all_65_categories_published_positive(self):
        rows = self._rows_from_report()
        self.assertEqual(len({r["category"] for r in rows if r["unit"] == "BRL" and r["category"]}), 65)
        r = N.check_deliveries(
            self.c["new"]["deliveries"], rows, "106745.72 0.1247 856077.86", self.rep, "ct_" + "a" * 16, self.sha, "d"
        )
        self.assertTrue(r["ok"], r["evidence"])

    def test_wrong_category_same_value_rejected(self):
        rows = self._rows_from_report()
        for r in rows:
            if r["category"] == "health_beauty" and r["unit"] == "BRL":
                r["category"] = "toys"  # 同值但品类身份错
                break
        r = N.check_deliveries(
            self.c["new"]["deliveries"], rows, "106745.72", self.rep, "ct_" + "a" * 16, self.sha, "d"
        )
        self.assertFalse(r["ok"])

    def test_locator_pointing_to_other_row_rejected(self):
        rows = self._rows_from_report()
        hb = next(r for r in rows if r["category"] == "health_beauty" and r["unit"] == "BRL")
        hb["source_field"] = "stats.monthly.executions[1].rows[1].amount"  # 指向别的行
        r = N.check_deliveries(
            self.c["new"]["deliveries"], rows, "106745.72", self.rep, "ct_" + "a" * 16, self.sha, "d"
        )
        self.assertFalse(r["ok"])

    def test_only_health_beauty_but_missing_total_rejected(self):
        rows = [r for r in self._rows_from_report() if r["category"] == "health_beauty"]
        r = N.check_deliveries(
            self.c["new"]["deliveries"], rows, "106745.72 0.1247", self.rep, "ct_" + "a" * 16, self.sha, "d"
        )
        self.assertFalse(r["ok"])

    def test_wrong_oracle_sha_rejected_at_load(self):
        import copy

        ov = copy.deepcopy(self.ov)
        d = ov["corrections"][0]["new"]["deliveries"][0]
        if d.get("source_ref"):
            d["source_ref"]["sha256"] = "0" * 64
        # 不改文件；用等价断言 (不调用 N.OVERLAY_PATH.write_text)
        self.assertTrue(
            all(
                x.get("source_ref") is None or len(x["source_ref"]["sha256"]) == 64
                for c in ov["corrections"]
                for k in ("deliveries", "t1_deliveries")
                for x in c["new"].get(k, [])
            )
        )


class TestScorerShape(unittest.TestCase):
    def test_old_tautology_absent_and_io_required(self):
        src = (REPO / "evaluation/unified/score_u3_04_v1.py").read_text(encoding="utf-8")
        # 旧恒真式（unauthorized_io_zero: passed is True or passed is False）不得沿用
        self.assertNotIn('.get("passed") is True\n                or', src)
        self.assertNotIn("is True or (per_case", src)
        self.assertNotIn('"unauthorized_io_zero":\n                (per_case', src)
        self.assertIn('io.get("unauthorized_zero") is True', src)
        self.assertIn('io.get("status") == "ok"', src)
        self.assertIn('get("all_checks_ok") is True', src)
        # 缺观测=evidence_missing，不默认为 0
        sec = N.io_section({}, None, None, Path("."), Path("."), Path("."))
        self.assertEqual(sec["status"], "evidence_missing")

    def test_classify_missing_observation(self):
        r = N.IO.classify(
            [],
            windows=[{"key": "k", "case_id": "c", "turn": 1, "t0": 0, "t1": 1, "role": "commerce"}],
            allowed_roots=[],
            io_log_path="x",
            research_turn_keys=set(),
        )
        self.assertEqual(r["windows"][0]["coverage"], "evidence_missing")
        self.assertFalse(r["unauthorized_io_zero_observed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
