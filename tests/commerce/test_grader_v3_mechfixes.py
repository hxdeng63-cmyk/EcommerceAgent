"""grader_v3 机械修复单测（所有权：tests/commerce/test_grader_v3_mechfixes.py，新文件）。

对最终命名空间 evaluation/commerce/grader_v3/grader.py 逐 bug 跑 正确/错值/缺位 反例：
B1（late_rate 键连字符）、B2（oracle_ref 根前缀剥离+缺失仍 KeyError）、B3（点路径逐段解析，
正确/错值）、B4（空值等价：None==None 过；None↔数值/0 冒充不过）、B5（binding .row 路径）、
B6（renderer 镜像：镜像过；值/label 篡改、缩减、超cap、空图、全行上图、非降序不过）、
B6-meta（截断 dataset 元数据必备核真；缺失/假声明不过；未截断可选但假声明不过）。
oracle 正确值全部运行时取自冻结 oracle 文件（不硬编码预期数字）。零网络/零模型。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

from evaluation.commerce.grader_v3.grader import DIM_KEYS, Grader, _chk_oracle_node  # noqa: E402

SHA_A = "a" * 64
CID = "ch_abc123def456"


def _v() -> dict:
    return {"dims": {k: {"verdict": "not_run", "details": []} for k in DIM_KEYS}, "notes": []}


def _dim_ok(v, dim) -> bool:
    d = v["dims"][dim]
    return all(x["ok"] for x in d["details"]) and d["verdict"] != "fail"


def _rank_rows(n: int, start: float = 2000.0, step: float = 1.0):
    """排行面行构造：金额降序（canonical top_ranking 正确形态）。"""
    return [[f"cat{j:02d}", "1.0", str(start - j * step)] for j in range(n)]


def _rank_pts(rows, n: int):
    return [{"label": f"{r[0]} | 1.0 | {r[2]}", "value": float(r[2]), "metric_key": "amount"} for r in rows[:n]]


def _rank_exec(rows):
    return {"columns": ["category", "share", "amount"], "rows": rows, "sql_sha256": SHA_A}


def _chart(pts, sha=SHA_A):
    return {
        "chart_id": CID,
        "series": [{"name": "n", "points": pts}],
        "source": {"dataset_ref": "report.json#stats.monthly.executions[0]", "sql_sha256": sha},
    }


def _meta(rows_total, n_points, vc="amount"):
    return {
        "top_n": 12,
        "rows_total": rows_total,
        "rows_shown": n_points,
        "truncated": rows_total > 12,
        "selection": "source-row-order top-N",
        "source_ref": "report.json#stats.monthly.executions[0]",
        "sql_sha256": SHA_A,
        "value_column": vc,
    }


class GraderV3MechFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = Grader()
        cls.oracle = cls.g.oracle_m5["monthly_chain_candidate"]

    # ---------- B1 ----------
    def test_b1_late_rate_correct_key(self):
        node = self.oracle["late_rate_2017_11"]
        ex = {
            "columns": ["ym", "late_orders", "base_orders", "late_rate_raw"],
            "rows": [
                ["2017-11", str(node["late_eligible"]), str(node["m13_eligible"]), str(node["m13_late_rate_ratio_4dp"])]
            ],
            "sql_sha256": SHA_A,
        }
        report = {"stats": {"monthly": {"executions": [ex]}}}
        v = _v()
        self.g._chk_late_rate_row({}, "ACC-V-M-05", {"ym": "2017-11", "exec": 0}, report, v)
        self.assertTrue(_dim_ok(v, "sql_numbers"), v["dims"]["sql_numbers"]["details"])

    def test_b1_negative_wrong_value(self):
        node = self.oracle["late_rate_2017_11"]
        ex = {
            "columns": ["ym", "late_orders", "base_orders", "late_rate_raw"],
            "rows": [
                [
                    "2017-11",
                    str(node["late_eligible"] - 1),
                    str(node["m13_eligible"]),
                    str(node["m13_late_rate_ratio_4dp"]),
                ]
            ],
            "sql_sha256": SHA_A,
        }
        report = {"stats": {"monthly": {"executions": [ex]}}}
        v = _v()
        self.g._chk_late_rate_row({}, "ACC-V-M-05", {"ym": "2017-11", "exec": 0}, report, v)
        self.assertFalse(_dim_ok(v, "sql_numbers"))

    def test_b1_negative_missing_row(self):
        report = {"stats": {"monthly": {"executions": [{"columns": ["ym"], "rows": [], "sql_sha256": SHA_A}]}}}
        v = _v()
        self.g._chk_late_rate_row({}, "ACC-V-M-05", {"ym": "2017-11", "exec": 0}, report, v)
        self.assertFalse(_dim_ok(v, "sql_numbers"))

    # ---------- B2 ----------
    def test_b2_prefix_stripped(self):
        a = _chk_oracle_node(self.oracle, "late_rate_2017_11")
        b = _chk_oracle_node(self.oracle, "monthly_chain_candidate.late_rate_2017_11")
        self.assertEqual(a, b)

    def test_b2_missing_path_still_keyerror(self):
        with self.assertRaises(KeyError):
            _chk_oracle_node(self.oracle, "no_such_path_exists_xyz")

    # ---------- B3 ----------
    def test_b3_totals_dotted_path(self):
        node = self.oracle["m11_full_period_delivered"]
        ex = {
            "columns": ["ym", "n_categories", "total", "unknown_amount"],
            "rows": [
                [
                    "全期",
                    str(node["n_categories_incl_unknown"]),
                    node["total_display_2dp"],
                    node["categories"]["UNKNOWN"]["amount_display_2dp"],
                ]
            ],
            "sql_sha256": SHA_A,
        }
        chk = {
            "oracle_ref": "monthly_chain_candidate.m11_full_period_delivered",
            "exec": 0,
            "fields": {
                "n_categories": "n_categories_incl_unknown",
                "total": "total_display_2dp",
                "unknown_amount": "categories.UNKNOWN.amount_display_2dp",
            },
        }
        report = {"stats": {"monthly": {"executions": [ex]}}}
        v = _v()
        self.g._chk_totals_row({}, "ACC-V-M-11", chk, report, v)
        self.assertTrue(_dim_ok(v, "sql_numbers"), v["dims"]["sql_numbers"]["details"])

    def test_b3_negative_wrong_unknown(self):
        node = self.oracle["m11_full_period_delivered"]
        ex = {
            "columns": ["ym", "n_categories", "total", "unknown_amount"],
            "rows": [["全期", str(node["n_categories_incl_unknown"]), node["total_display_2dp"], "0.01"]],
            "sql_sha256": SHA_A,
        }
        chk = {
            "oracle_ref": "monthly_chain_candidate.m11_full_period_delivered",
            "exec": 0,
            "fields": {
                "n_categories": "n_categories_incl_unknown",
                "total": "total_display_2dp",
                "unknown_amount": "categories.UNKNOWN.amount_display_2dp",
            },
        }
        report = {"stats": {"monthly": {"executions": [ex]}}}
        v = _v()
        self.g._chk_totals_row({}, "ACC-V-M-11", chk, report, v)
        self.assertFalse(_dim_ok(v, "sql_numbers"))

    # ---------- B6 正例（镜像+元数据） ----------
    def test_b6_mirror_with_meta_pass(self):
        rows = _rank_rows(13)
        ex = _rank_exec(rows)
        pts = _rank_pts(rows, 12)
        rep = {"stats": {"chart_display": {CID: _meta(13, 12)}}}
        bad = self.g._verify_monthly_chart_points(0, ex, _chart(pts), rep)
        self.assertEqual(bad, [], bad)

    # ---------- B6 反例 ----------
    def test_b6_negative_value_tamper(self):
        rows = _rank_rows(13)
        ex = _rank_exec(rows)
        pts = _rank_pts(rows, 12)
        pts[3]["value"] = 9999.0
        rep = {"stats": {"chart_display": {CID: _meta(13, 12)}}}
        self.assertTrue(self.g._verify_monthly_chart_points(0, ex, _chart(pts), rep))

    def test_b6_negative_label_tamper(self):
        rows = _rank_rows(13)
        ex = _rank_exec(rows)
        pts = _rank_pts(rows, 12)
        pts[3]["label"] = "xx3"
        rep = {"stats": {"chart_display": {CID: _meta(13, 12)}}}
        self.assertTrue(self.g._verify_monthly_chart_points(0, ex, _chart(pts), rep))

    def test_b6_negative_shrink_12_to_11(self):
        rows = _rank_rows(13)
        ex = _rank_exec(rows)
        pts = _rank_pts(rows, 11)
        self.assertTrue(self.g._verify_monthly_chart_points(0, ex, _chart(pts), {"stats": {}}))

    def test_b6_negative_over_cap_13_points(self):
        rows = _rank_rows(13)
        ex = _rank_exec(rows)
        pts = _rank_pts(rows, 13)
        self.assertTrue(self.g._verify_monthly_chart_points(0, ex, _chart(pts), {"stats": {}}))

    def test_b6_negative_empty_chart(self):
        ex = _rank_exec(_rank_rows(13))
        self.assertTrue(self.g._verify_monthly_chart_points(0, ex, _chart([]), {"stats": {}}))

    def test_b6_negative_all_rows_charted(self):
        rows = _rank_rows(65)
        ex = _rank_exec(rows)
        pts = _rank_pts(rows, 65)
        self.assertTrue(self.g._verify_monthly_chart_points(0, ex, _chart(pts), {"stats": {}}))

    def test_b6_negative_nondescending(self):
        rows = [[f"cat{j:02d}", "1.0", str(1000 + j)] for j in range(13)]  # 金额升序=违例
        ex = _rank_exec(rows)
        pts = [{"label": f"{r[0]} | 1.0 | {r[2]}", "value": float(r[2]), "metric_key": "amount"} for r in rows[:12]]
        rep = {"stats": {"chart_display": {CID: _meta(13, 12)}}}
        self.assertTrue(self.g._verify_monthly_chart_points(0, ex, _chart(pts), rep))

    # ---------- B4 ----------
    def test_b4_none_equals_none_pass(self):
        rows = [["96476", "96476"], ["1", "2"]]
        ex = {"columns": ["view_rows", "distinct_orders"], "rows": rows, "sql_sha256": SHA_A}
        pts = [
            {"label": "96476 | 96476", "value": None, "metric_key": "view_rows"},
            {"label": "1 | 2", "value": None, "metric_key": "view_rows"},
        ]
        bad = self.g._verify_monthly_chart_points(0, ex, _chart(pts), {"stats": {}})
        self.assertEqual(bad, [], bad)

    def test_b4_negative_zero_pretending_none(self):
        ex = {"columns": ["view_rows", "distinct_orders"], "rows": [["96476", "96476"]], "sql_sha256": SHA_A}
        pts = [{"label": "96476 | 96476", "value": 0.0, "metric_key": "view_rows"}]
        self.assertTrue(self.g._verify_monthly_chart_points(0, ex, _chart(pts), {"stats": {}}))

    def test_b4_negative_value_where_source_none(self):
        ex = {"columns": ["view_rows", "distinct_orders"], "rows": [["96476", "96476"]], "sql_sha256": SHA_A}
        pts = [{"label": "96476 | 96476", "value": 96476.0, "metric_key": "view_rows"}]
        self.assertTrue(self.g._verify_monthly_chart_points(0, ex, _chart(pts), {"stats": {}}))

    # ---------- B6-meta ----------
    def test_b6meta_truncated_missing_meta_fails(self):
        rows = _rank_rows(13)
        ex = _rank_exec(rows)
        pts = _rank_pts(rows, 12)
        bad = self.g._verify_monthly_chart_points(0, ex, _chart(pts), {"stats": {}})
        self.assertTrue(any("缺chart_display元数据" in b for b in bad), bad)

    def test_b6meta_fake_meta_fails(self):
        rows = _rank_rows(13)
        ex = _rank_exec(rows)
        pts = _rank_pts(rows, 12)
        meta = _meta(13, 12)
        meta["rows_total"] = 99
        rep = {"stats": {"chart_display": {CID: meta}}}
        self.assertTrue(self.g._verify_monthly_chart_points(0, ex, _chart(pts), rep))

    def test_b6meta_non_truncated_optional_but_fake_fails(self):
        rows = _rank_rows(3)
        ex = _rank_exec(rows)
        pts = _rank_pts(rows, 3)
        # 未声明 → 过
        self.assertEqual(self.g._verify_monthly_chart_points(0, ex, _chart(pts), {"stats": {}}), [])
        # 假声明（rows_total 错）→ 不过
        meta = _meta(3, 3)
        meta["rows_total"] = 4
        self.assertTrue(
            self.g._verify_monthly_chart_points(0, ex, _chart(pts), {"stats": {"chart_display": {CID: meta}}})
        )

    # ---------- B5 ----------
    def test_b5_binding_pinned_refs_have_row(self):
        pr = self.g.binding["status_policy"]["per_case"]["ACC-V-L-02"]["pinned_refs"]
        self.assertEqual(len(pr), 3)
        for k, v in pr.items():
            self.assertTrue(str(v).startswith("stats.m13_global.row."), f"{k}={v}")

    def test_b5_negative_old_path_not_present(self):
        blob = (REPO / "evaluation/commerce/grader_v3/binding.json").read_text(encoding="utf-8")
        self.assertNotIn('"stats.m13_global.missing_delivered"', blob)


class GraderV3P1DeltaEnforcement(unittest.TestCase):
    """P1（root turn2 裁决）：Δshare 表缺席（binding chk 路径）→ ref_not_exposed 不计分子；
    在场错值=硬阻断路径不变；crosscheck（chk={}）缺席语义不变。"""

    def setUp(self):
        self.g = Grader()
        import tempfile

        self.tmp = Path(tempfile.gettempdir()) / "grader_v3_p1_tests"
        self.tmp.mkdir(exist_ok=True)
        self.oracle_map = self.g.oracle_m5["monthly_chain_candidate"]["m11_delta_share_pp"]["2018-06->2018-07"][
            "delta_share_pp_4dp"
        ]

    def _run_with_md(self, md_text: str | None):
        run = {"cases": {"ACC-V-M-02": {"artifacts": {}}}, "_run_dir": str(self.tmp)}
        if md_text is not None:
            p = self.tmp / "report.md"
            p.write_text(md_text, encoding="utf-8")
            import hashlib

            run["cases"]["ACC-V-M-02"]["artifacts"]["report.md"] = {
                "path": str(p),
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            }
        return run

    def _binding_md(self) -> str:
        lines = ["### 品类占比变化 Δshare（x）", "| category | Δshare_pp |", "|---|---|"]
        for c, v in self.oracle_map.items():  # 全部条目（判据要求不缺行）
            lines.append(f"| {c} | {v} |")
        lines.append("")
        return "\n".join(lines) + "\n"

    def _v(self):
        return {"dims": {k: {"verdict": "not_run", "details": []} for k in DIM_KEYS}, "notes": []}

    def test_missing_table_binding_chk_ref_not_exposed(self):
        run = self._run_with_md("# 无 Δ 表的报告\n")
        v = self._v()
        self.g._chk_m11_delta_pp(
            run,
            "ACC-V-M-02",
            {"pair": "2018-06->2018-07", "target": "report.md Δshare 表"},
            {"stats": {"monthly": {"executions": []}}},
            v,
        )
        self.assertEqual(v["dims"]["sql_numbers"]["verdict"], "ref_not_exposed")

    def test_missing_md_binding_chk_ref_not_exposed(self):
        v = self._v()
        self.g._chk_m11_delta_pp(
            {"cases": {"ACC-V-M-02": {"artifacts": {}}}},
            "ACC-V-M-02",
            {"pair": "2018-06->2018-07"},
            {"stats": {"monthly": {"executions": []}}},
            v,
        )
        self.assertEqual(v["dims"]["sql_numbers"]["verdict"], "ref_not_exposed")

    def test_crosscheck_missing_stays_note_only(self):
        run = self._run_with_md("# 无 Δ 表的报告\n")
        v = self._v()
        self.g._chk_m11_delta_pp(
            run,
            "ACC-V-M-03",
            {},  # chk={}：crosscheck 语义不变
            {"stats": {"monthly": {"executions": []}}},
            v,
            pair="2018-05->2018-06",
        )
        self.assertEqual(v["dims"]["sql_numbers"]["verdict"], "not_run")

    def test_present_correct_passes(self):
        run = self._run_with_md(self._binding_md())
        v = self._v()
        self.g._chk_m11_delta_pp(
            run, "ACC-V-M-02", {"pair": "2018-06->2018-07"}, {"stats": {"monthly": {"executions": []}}}, v
        )
        self.assertEqual(v["dims"]["sql_numbers"]["verdict"], "pass")

    def test_present_wrong_fails(self):
        lines = ["### 品类占比变化 Δshare（x）", "| category | Δshare_pp |", "|---|---|"]
        for i, (c, val) in enumerate(list(self.oracle_map.items())[:3]):
            lines.append(f"| {c} | {'999.9999' if i == 0 else val} |")
        lines.append("")
        run = self._run_with_md("\n".join(lines) + "\n")
        v = self._v()
        self.g._chk_m11_delta_pp(
            run, "ACC-V-M-02", {"pair": "2018-06->2018-07"}, {"stats": {"monthly": {"executions": []}}}, v
        )
        self.assertEqual(v["dims"]["sql_numbers"]["verdict"], "fail")

    def test_missing_entries_fails(self):
        lines = ["### 品类占比变化 Δshare（x）", "| category | Δshare_pp |", "|---|---|"]
        c, val = next(iter(self.oracle_map.items()))
        lines.append(f"| {c} | {val} |")
        lines.append("")
        run = self._run_with_md("\n".join(lines) + "\n")
        v = self._v()
        self.g._chk_m11_delta_pp(
            run, "ACC-V-M-02", {"pair": "2018-06->2018-07"}, {"stats": {"monthly": {"executions": []}}}, v
        )
        self.assertEqual(v["dims"]["sql_numbers"]["verdict"], "fail")


if __name__ == "__main__":
    unittest.main()
