# -*- coding: utf-8 -*-
"""MC-07D 专用事实守卫测试（合成 fixture：Temp/mc_author/MC-07D/testfixture_guard；零 DB/零 HTTP）。

合成报告的 registry/parent/backends/binding 取自真实已签常量（bridge.verify_live_binding），其余为明确合成数据
（surface.fixture="synthetic"）；每类身份/字段值/单位/时期/参数/行域/DV/来源/reportSHA/task/NULL/零母体/多行/
非法 source 逐项负向；旧命名空间原样委托旧 verify_fact。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_metric_fact_guard -v
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_metric_bridge as bridge  # noqa: E402
from services.commerce_metric_expansion import registry20 as R20  # noqa: E402
from unified_fact_guard import FactRef  # noqa: E402
from unified_metric_fact_guard import (verify_fact_dispatch, verify_metric_fact,  # noqa: E402
                                       verify_metric_report)
from unified_metric_projection import project_metric_facts  # noqa: E402

FIXTURE = REPO / "Temp/mc_author/MC-07D/testfixture_guard"
BINDING = None
REG = None


def synth_surface(code="M04", task_id="t_syn", rows=None, grain="scalar", params=None, coverage=None,
                  window=("2018-06-01", "2018-07-01")) -> dict:
    """合成 metric_surface（fixture 标记；身份字段取自已签常量）。"""
    entry = R20.get_entry(REG, code)
    rows = rows if rows is not None else [{"result_index": 0, "revenue": 856077.86, "orders": 6099, "aov": 140.36364322020003,
                                           "value": 140.36364322020003, "numerator": 856077.86, "denominator": 6099}]
    env = {"metric_code": code, "metric_id": entry["metric_id"], "backend": entry["backend"], "registry_version": "v1",
           "registry_path": R20.REGISTRY_REL, "registry_sha256": REG["_registry_sha256"], "grain": grain,
           "window": {"start": window[0], "end": window[1], "right_open": True, "contract": entry["window_contract"]},
           "params": params or {}, "unit": entry["unit"], "value_kind": entry["value_kind"], "multi_row": entry["multi_row"],
           "row_count": len(rows), "rows": rows, "summary": {"row_count": len(rows), "backend_summary": None, "backend_coverage": coverage},
           "raw_backend_result": {"rows": rows, "provenance": {"sql_sha256": "a" * 64, "source": "rules_v2" if code == "M19" else None,
                                                                 "binding_sha256": R20.ROOT_ADOPTED["fact_binding"]["sha256"] if code == "M19" else None}}}
    return {"version": "metric_surface_v1", "fixture": "synthetic", "task_id": task_id, "chain": "metric_registry20",
            "report_id": "ms_synthetic", "plan": {"plan_id": "mp_syn", "metric_code": code, "metric_id": entry["metric_id"]},
            "metric_code": code, "metric_id": entry["metric_id"], "backend": entry["backend"], "grain": grain,
            "window": env["window"], "params": env["params"], "unit": entry["unit"], "value_kind": entry["value_kind"],
            "multi_row": entry["multi_row"], "row_count": len(rows), "rows": rows, "coverage": coverage,
            "display": {"ratio_is_percent": False, "null_literal": "null"}, "sql_sha256": "a" * 64,
            "registry": {"version": "v1", "sha256": REG["_registry_sha256"], "root_scope": copy.deepcopy(BINDING["root_scope"]),
                         "backends": copy.deepcopy(BINDING["backends"]), "adoptions": copy.deepcopy(BINDING["adoptions"])},
            "parent": copy.deepcopy(BINDING["parent"]), "fact_binding": copy.deepcopy(BINDING["fact_binding"]),
            "binding_surface": BINDING["surface"], "raw_query20_envelope": env}


def synth_report(surface: dict, task_id="t_syn") -> dict:
    return {"contract": "commerce_m5/report_chart@1", "task_id": task_id, "chain": "metric_registry20",
            "status": "complete_verified", "data_versions": {}, "sql_refs": [{"sha256": "a" * 64}], "stats": {}, "evidence": {},
            "limitations": [], "metric_surface": surface}


class _Base(unittest.TestCase):
    def setUp(self):
        global BINDING, REG
        if BINDING is None:
            BINDING = bridge.verify_live_binding()
            REG = R20.load_registry20()
        self.dir = FIXTURE / self.id().rsplit(".", 1)[-1]
        self.dir.mkdir(parents=True, exist_ok=True)
        self.n = 0

    def tearDown(self):
        shutil.rmtree(FIXTURE, ignore_errors=True)

    def write(self, report: dict):
        self.n += 1
        p = self.dir / f"report_{self.n}.json"
        p.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        return p, hashlib.sha256(p.read_bytes()).hexdigest()

    def facts(self, report):
        p, sha = self.write(report)
        proj = project_metric_facts(p, expect_task_id=report["task_id"])
        return proj["fact_objects"], p, sha

    def code_of(self, ref):
        return verify_metric_fact(ref).code


class TestPositive(_Base):
    def test_scalar_m04_and_multiline_m18_and_m19_coverage_and_m11_category(self):
        facts, p, sha = self.facts(synth_report(synth_surface()))
        self.assertEqual([f.source_field.split(".")[-1] for f in facts], ["value", "numerator", "denominator"])
        self.assertTrue(all(verify_metric_fact(f).ok for f in facts))
        m18 = synth_surface("M18", rows=[{"month_start": None, "payment_type": "boleto", "numerator_amount": "100.5", "denominator_amount": "669.0", "value": "0.1502245134793653074643469694"},
                                         {"month_start": None, "payment_type": "credit_card", "numerator_amount": "568.5", "denominator_amount": "669.0", "value": "0.8507754865206346925356530306"}])
        f18, _, _ = self.facts(synth_report(m18))
        self.assertEqual((len(f18), {f.category for f in f18}), (6, {"boleto", "credit_card"}))
        self.assertTrue(all(verify_metric_fact(f).ok for f in f18))
        m19 = synth_surface("M19", rows=[], coverage={"result_index": 0, "labelled": 278, "eligible": 2672, "coverage": 0.10404191616766467},
                            params={"measure": "coverage", "theme": None, "source": "rules_v2"})
        f19, _, _ = self.facts(synth_report(m19))
        self.assertEqual([(f.component, f.source_field.split(".")[-1]) for f in f19], [("", "coverage"), ("numerator", "labelled"), ("denominator", "eligible")])
        self.assertTrue(all(verify_metric_fact(f).ok for f in f19))
        m11 = synth_surface("M11", grain="month", rows=[{"result_index": 0, "ym": "2018-06", "category": "UNKNOWN", "translated_flag": -1,
                                                           "amount": 2387.13, "month_total": 856077.86, "share": 0.0027884496, "value": 0.0027884496,
                                                           "numerator": 2387.13, "denominator": 856077.86}], params={})
        f11, p11, _ = self.facts(synth_report(m11))
        self.assertEqual({(f.category, f.period) for f in f11}, {("UNKNOWN", "2018-06")})
        self.assertTrue(all(verify_metric_fact(f).ok for f in f11))
        self.assertEqual(verify_metric_report(p11, expect_task_id="t_syn")["ok"], len(f11))


class TestNegatives(_Base):
    def setUp(self):
        super().setUp()
        self.facts0, self.path, self.sha = self.facts(synth_report(synth_surface()))
        self.f0 = self.facts0[0]

    def V(self, base=None, **kw):
        d = (base or self.f0).as_dict()
        d.update(kw)
        return FactRef(**d)

    def test_identity_task_sha_metric_claim(self):
        self.assertEqual(self.code_of(self.V(child_task_id="t_other")), "TASK_ID_MISMATCH")
        self.assertEqual(self.code_of(self.V(report_sha="0" * 64)), "REPORT_SHA_MISMATCH")
        self.assertEqual(self.code_of(self.V(metric_id="m02_valid_delivered_orders")), "METRIC_IDENTITY_MISMATCH")
        self.assertEqual(self.code_of(self.V(claim_type="causal_conclusion")), "CLAIM_TYPE_NOT_ALLOWED")
        self.assertEqual(verify_metric_fact(self.V(report_path=str(self.dir / "nope.json"))).code, "WRONG_CHILD_TASK_ID")

    def test_component_locator_and_multirow(self):
        self.assertEqual(self.code_of(self.V(source_field="metric_surface_v1.rows[0].numerator", component="")), "COMPONENT_FIELD_MISMATCH")
        self.assertEqual(self.code_of(self.V(source_field="metric_surface_v1.rows[0].aov", component="")), "COMPONENT_FIELD_MISMATCH")
        self.assertEqual(self.code_of(self.V(source_field="metric_surface_v1.rows[7].value")), "LOCATOR_INDEX_MISSING")
        self.assertEqual(self.code_of(self.V(source_field="metric_surface_v1.rows.value")), "LOCATOR_ROW_INDEX_REQUIRED")
        self.assertEqual(self.code_of(self.V(source_field="metric_surface_v1.rows[0]")), "BAD_LOCATOR")
        self.assertEqual(self.code_of(self.V(source_field="metric_surface_v1.coverage.coverage")), "LOCATOR_MISSING")  # M04 无 coverage 块
        self.assertEqual(self.code_of(self.V(source_field="metric_surface_v2.rows[0].value")), "NOT_METRIC_SOURCE_FIELD")

    def test_unit_period_filters_category(self):
        self.assertEqual(self.code_of(self.V(unit="orders")), "UNIT_MISMATCH")
        self.assertEqual(self.code_of(self.V(period="2018-06")), "PERIOD_MISMATCH")            # 标量行时期=window[...]
        self.assertEqual(self.code_of(self.V(period="window[2018-05-01,2018-07-01)")), "PERIOD_MISMATCH")
        self.assertEqual(self.code_of(self.V(filters={"group": "month", "window": self.f0.filters["window"]})), "FILTER_MISMATCH")
        self.assertEqual(self.code_of(self.V(filters={"group": "scalar", "window": {"start": "2018-05-01", "end": "2018-07-01"}})), "FILTER_MISMATCH")
        self.assertEqual(self.code_of(self.V(filters={**self.f0.filters, "status_scope": "delivered"})), "FILTER_NOT_ALLOWED")
        self.assertEqual(self.code_of(self.V(category="health_beauty")), "CATEGORY_NOT_ALLOWED")
        m11 = synth_surface("M11", grain="month", rows=[{"result_index": 0, "ym": "2018-06", "category": "UNKNOWN", "amount": 1.0, "month_total": 2.0, "share": 0.5, "value": 0.5, "numerator": 1.0, "denominator": 2.0}])
        f11, _, _ = self.facts(synth_report(m11))
        self.assertEqual(self.code_of(self.V(base=f11[0], category="health_beauty")), "CATEGORY_MISMATCH")
        self.assertEqual(self.code_of(self.V(base=f11[0], period="window[2018-06-01,2018-07-01)")), "PERIOD_MISMATCH")  # 月行时期=YYYY-MM

    def test_null_zero_denominator_display(self):
        zero = synth_surface("M04", rows=[{"result_index": 0, "revenue": None, "orders": 0, "aov": None, "value": None, "numerator": None, "denominator": 0}])
        fz, _, _ = self.facts(synth_report(zero))
        by = {f.component: f for f in fz}
        self.assertEqual(self.code_of(by[""]), "OK")                                   # NULL 声明为 null 合法
        self.assertEqual(self.code_of(self.V(base=by[""], value="0")), "NULL_AS_VALUE")  # NULL 伪造为 0 → 拒
        self.assertEqual(self.code_of(self.V(base=by["numerator"], value="0.0")), "NULL_AS_VALUE")
        self.assertEqual(self.code_of(self.V(base=by["denominator"], value="null")), "NULL_DECLARED_FOR_VALUE")  # 真实 0 不得声明为 null
        self.assertEqual(self.code_of(self.V(value="140.36")), "VALUE_TAMPERED")        # 改两位小数即拒
        self.assertEqual(self.code_of(self.V(value="140.3636", display="dp4")), "OK")
        self.assertEqual(self.code_of(self.V(value="14036.3643", display="pct")), "DISPLAY_NOT_ALLOWED")  # ratio 不是百分数

    def test_dv_registry_backend_binding_tamper(self):
        s = synth_surface()
        s["parent"]["data_version"] = "0" * 64
        f, _, _ = self.facts(synth_report(s))
        self.assertEqual({self.code_of(x) for x in f}, {"PARENT_IDENTITY_MISMATCH"})
        s = synth_surface()
        s["registry"]["sha256"] = "b" * 64
        f, _, _ = self.facts(synth_report(s))
        self.assertEqual({self.code_of(x) for x in f}, {"REGISTRY_SHA_MISMATCH"})
        s = synth_surface()
        s["registry"]["backends"]["engine_v4"]["sha256"] = "c" * 64
        f, _, _ = self.facts(synth_report(s))
        self.assertEqual({self.code_of(x) for x in f}, {"BACKEND_SOURCE_MISMATCH"})
        s = synth_surface()
        s["registry"]["backends"]["catalog"]["sha256"] = "c" * 64
        f, _, _ = self.facts(synth_report(s))
        self.assertEqual({self.code_of(x) for x in f}, {"BACKEND_SOURCE_MISMATCH"})
        s = synth_surface("M19", rows=[], coverage={"result_index": 0, "labelled": 1, "eligible": 2, "coverage": 0.5}, params={"measure": "coverage", "theme": None, "source": "rules_v2"})
        s["fact_binding"]["sha256"] = "d" * 64
        f, _, _ = self.facts(synth_report(s))
        self.assertEqual({self.code_of(x) for x in f}, {"M19_BINDING_MISMATCH"})
        s = synth_surface()
        s["raw_query20_envelope"]["raw_backend_result"]["rows"] = copy.deepcopy(s["rows"])
        s["raw_query20_envelope"]["raw_backend_result"]["rows"][0]["value"] = 1.0   # 展示行与原始行不一致
        f, _, _ = self.facts(synth_report(s))
        self.assertEqual({self.code_of(x) for x in f}, {"PROVENANCE_NOT_CONSERVED"})
        s = synth_surface()
        s["version"] = "metric_surface_v2"
        with self.assertRaises(ValueError):
            self.facts(synth_report(s))

    def test_old_namespace_delegates_to_old_guard_and_live_binding(self):
        old = FactRef(metric_id="m13_delivery_late_rate_naturaldays", value="0.5", unit="ratio", period="2018-06",
                      source_field="stats.cohort.foo", child_task_id="t_syn", report_sha=self.sha, report_path=str(self.path))
        r = verify_fact_dispatch(old)
        self.assertEqual(r.code, "M13_SOURCE_DOMAIN_TAMPERED")   # 旧 verify_fact 原样裁决（非本校验器）
        with unittest.mock.patch.object(bridge, "verify_live_binding", side_effect=bridge.MetricBridgeRefused("BINDING_DRIFT", "x")):
            self.assertEqual(self.code_of(self.f0), "BINDING_DRIFT")                   # 实际字节漂移 → 拒
            self.assertEqual(verify_metric_fact(self.f0, check_live=False).code, "OK")  # 仅常量核对路径
        self.assertFalse(verify_fact_dispatch(self.V(value="1")).ok)


import unittest.mock  # noqa: E402  (置于尾部以保持模块顶部干净；仅测试使用)

if __name__ == "__main__":
    unittest.main()
