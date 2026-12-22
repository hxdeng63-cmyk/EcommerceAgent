"""MC-07C registry20 测试：零 DB（import/装载/列表不触驱动）；20 唯一项与形状；root 常量钉死；隔离副本篡改拒绝。
fixture 仅 Temp/mc_author/MC-07C/testfixture_registry（合成副本，不改真件）。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.commerce_metric_expansion.test_registry20 -v
"""

from __future__ import annotations

import builtins
import json
import shutil
import sys
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from services.commerce_metric_expansion import registry20 as R20  # noqa: E402

FIXTURE = REPO / "Temp/mc_author/MC-07C/testfixture_registry"
W = ("2018-06-01", "2018-07-01")


class TestRegistry20Load(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = R20.load_registry20()

    def test_load_and_list_do_not_touch_db_driver(self):
        real_import = builtins.__import__

        def guard(name, *a, **k):
            if name.split(".", 1)[0] in ("mysql", "socket", "requests", "http"):
                raise AssertionError(f"DB/network import during registry load: {name}")
            return real_import(name, *a, **k)

        with unittest.mock.patch(
            "services.commerce_metric_expansion.engine.default_connection_factory",
            side_effect=AssertionError("factory must not be called"),
        ):
            with unittest.mock.patch("builtins.__import__", side_effect=guard):
                reg = R20.load_registry20()
                codes = R20.list_codes(reg)
        self.assertEqual(len(codes), 20)

    def test_exactly_20_unique_codes_and_backend_counts(self):
        codes = [m["code"] for m in self.reg["metrics"]]
        self.assertEqual(codes, [f"M{i:02d}" for i in range(1, 21)])
        self.assertEqual(len({m["metric_id"] for m in self.reg["metrics"]}), 20)
        counts = {}
        for m in self.reg["metrics"]:
            counts[m["backend"]] = counts.get(m["backend"], 0) + 1
        self.assertEqual(counts, {"core8_cand_adapter": 8, "engine_v4": 11, "m19_query": 1})
        by = {m["code"]: m["backend"] for m in self.reg["metrics"]}
        self.assertEqual(
            [c for c, b in by.items() if b == "core8_cand_adapter"],
            ["M01", "M02", "M04", "M10", "M11", "M13", "M15", "M16"],
        )
        self.assertEqual(by["M19"], "m19_query")

    def test_every_entry_shape_and_defaults(self):
        for m in self.reg["metrics"]:
            for k in (
                "code",
                "metric_id",
                "name",
                "backend",
                "groups_allowed",
                "default_group",
                "unit",
                "value_kind",
                "multi_row",
                "params",
                "time_attribution",
                "window_contract",
                "null_conventions",
                "caliber_refs",
            ):
                self.assertIn(k, m, f"{m['code']}:{k}")
            self.assertTrue(m["metric_id"].startswith(m["code"].lower() + "_"), m["code"])
            self.assertTrue(
                set(m["groups_allowed"]) <= {"scalar", "month"} and m["default_group"] in m["groups_allowed"]
            )
            for ref in m["caliber_refs"]:
                self.assertEqual(len(ref["sha256"]), 64)
        by = {m["code"]: m for m in self.reg["metrics"]}
        self.assertEqual((by["M10"]["default_group"], by["M11"]["default_group"]), ("month", "month"))
        self.assertEqual((by["M15"]["groups_allowed"], by["M16"]["groups_allowed"]), (["scalar"], ["scalar"]))
        self.assertTrue(by["M18"]["multi_row"] and by["M18"]["default_group"] == "scalar")
        self.assertEqual(by["M07"]["metric_id"], "m07_order_cancel_rate")  # 取消率，非 state 分布
        self.assertEqual(by["M11"]["metric_id"], "m11_category_sales_contribution")
        pm = R20.param_spec(by["M19"])
        self.assertEqual(pm["measure"]["enum"], ["theme_share", "coverage"])
        self.assertEqual(pm["source"]["enum"], ["rules_v2"])
        self.assertEqual(pm["source"]["unavailable"], ["rules_v1", "human_gold"])
        self.assertEqual(len(pm["theme"]["enum"]), 8)
        self.assertEqual(list(R20.param_spec(by["M11"])), ["category"])
        for code, name in (
            ("M05", "status_scope"),
            ("M18", "status_scope"),
            ("M06", "freight_caliber"),
            ("M12", "duration_caliber"),
            ("M20", "text_caliber"),
        ):
            self.assertEqual(list(R20.param_spec(by[code])), [name])

    def test_root_adopted_constants_match_live_bytes(self):
        v = self.reg["_verified"]
        for name, pin in R20.ROOT_ADOPTED["backends"].items():
            self.assertEqual(v["backends"][name]["sha256"], pin["sha256"])
            self.assertEqual(R20.sha256_file(REPO / pin["path"]), pin["sha256"], name)
        self.assertEqual(v["parent_manifest"]["sha256"], R20.ROOT_ADOPTED["parent_514"]["manifest_sha256"])
        self.assertEqual(v["binding_themes"], sorted(R20.param_spec(R20.get_entry(self.reg, "M19"))["theme"]["enum"]))
        self.assertEqual(v["scope"]["sha256"], R20.ROOT_ADOPTED["scope"]["sha256"])

    def test_get_entry_exact_code_or_metric_id_only(self):
        self.assertEqual(R20.get_entry(self.reg, "M19")["code"], "M19")
        self.assertEqual(R20.get_entry(self.reg, "m19_complaint_theme_share")["code"], "M19")
        for bad in ("m19", "M1", "M21", "m19_complaint_theme_share ", ""):
            with self.assertRaises(R20.Registry20Error) as ei:
                R20.get_entry(self.reg, bad)
            self.assertEqual(ei.exception.code, "metric_code_invalid")


class TestRegistry20TamperIsolated(unittest.TestCase):
    """篡改只作用于 Temp 隔离副本；信任根为代码常量，副本自称 SHA 不被信任。"""

    def setUp(self):
        self.dir = FIXTURE / self.id().rsplit(".", 1)[-1]
        self.dir.mkdir(parents=True, exist_ok=True)
        self.base = json.loads((REPO / R20.REGISTRY_REL).read_text(encoding="utf-8"))

    def tearDown(self):
        shutil.rmtree(FIXTURE, ignore_errors=True)

    def _write(self, reg):
        p = self.dir / "registry_copy.json"
        p.write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
        return p

    def test_self_declared_sha_not_trusted(self):
        reg = json.loads(json.dumps(self.base))
        reg["root_adopted"]["backends"]["core8_cand_adapter"]["sha256"] = "0" * 64
        with self.assertRaises(R20.Registry20Error) as ei:
            R20.load_registry20(self._write(reg))
        self.assertEqual(ei.exception.code, "backend_declaration_mismatch")

    def test_count_19_refused(self):
        reg = json.loads(json.dumps(self.base))
        reg["metrics"].pop()
        reg["count"] = 19
        with self.assertRaises(R20.Registry20Error) as ei:
            R20.load_registry20(self._write(reg))
        self.assertEqual(ei.exception.code, "registry_count_not_20")

    def test_m07_relabelled_as_state_distribution_refused(self):
        reg = json.loads(json.dumps(self.base))
        m07 = next(m for m in reg["metrics"] if m["code"] == "M07")
        m07["metric_id"] = "m07_customer_state_distribution"
        with self.assertRaises(R20.Registry20Error) as ei:
            R20.load_registry20(self._write(reg))
        self.assertEqual(ei.exception.code, "engine_v4_set_drift")

    def test_m19_source_widened_to_human_gold_refused(self):
        reg = json.loads(json.dumps(self.base))
        m19 = next(m for m in reg["metrics"] if m["code"] == "M19")
        src = next(p for p in m19["params"] if p["name"] == "source")
        src["enum"] = ["rules_v2", "human_gold"]
        with self.assertRaises(R20.Registry20Error) as ei:
            R20.load_registry20(self._write(reg))
        self.assertEqual(ei.exception.code, "param_enum_drift")

    def test_m15_month_allowed_refused(self):
        reg = json.loads(json.dumps(self.base))
        m15 = next(m for m in reg["metrics"] if m["code"] == "M15")
        m15["groups_allowed"] = ["scalar", "month"]
        with self.assertRaises(R20.Registry20Error) as ei:
            R20.load_registry20(self._write(reg))
        self.assertEqual(ei.exception.code, "groups_invalid")

    def test_backend_source_bytes_drift_refused_via_isolated_repo(self):
        # 隔离仓：scope 原字节副本 + core8 副本改一字节 → backend sha mismatch（不触真件）
        src_scope = REPO / R20.ROOT_ADOPTED["scope"]["path"]
        (self.dir / R20.ROOT_ADOPTED["scope"]["path"]).parent.mkdir(parents=True, exist_ok=True)
        (self.dir / R20.ROOT_ADOPTED["scope"]["path"]).write_bytes(src_scope.read_bytes())
        core8_dst = self.dir / R20.ROOT_ADOPTED["backends"]["core8_cand_adapter"]["path"]
        core8_dst.parent.mkdir(parents=True, exist_ok=True)
        core8_dst.write_bytes(
            (REPO / R20.ROOT_ADOPTED["backends"]["core8_cand_adapter"]["path"]).read_bytes() + b"\n# drift\n"
        )
        with unittest.mock.patch.object(R20, "REPO", self.dir):
            with self.assertRaises(R20.Registry20Error) as ei:
                R20.load_registry20(REPO / R20.REGISTRY_REL)
        self.assertEqual(ei.exception.code, "backend_core8_cand_adapter_sha_mismatch")


if __name__ == "__main__":
    unittest.main()
