"""U3-02（MT-04）多品类并集回归：解析泛化 / Planner 集合能力说明 / cohort 投影与守卫 /
运行时幂等与隔离（控制性 fixture，非实库成绩；真实 Doris 成绩见执行报告）。

fixture 边界：commerce runner=受控 runner（写 cohort 形态 report.json，数值取自
M4 独立 oracle 的集合口径，仅用于绑定/守恒/幂等校验，不冒充当前实测）；
解析、TaskStore、links、guard、compose_response 均为真实代码。
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
import sqlite3
import sys
import tempfile
import unittest
import uuid
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_fact_guard import FactRef, verify_fact  # noqa: E402
from unified_report_projection import project_cohort_factrefs  # noqa: E402

from agent.unified.context import resolve_turn  # noqa: E402
from services.unified_commerce_adapter import SET_CAPABILITY_NOTE, _with_set_capability_note  # noqa: E402

T1 = "钟表礼品类（watches_gifts）的订单差评率是多少？"
T2 = "把美妆健康类（health_beauty）也加进来一起算。"
T2_RESOLVED = "钟表礼品类（watches_gifts）与美妆健康类（health_beauty）合并（并集去重）的订单差评率是多少？"
REAL_REPORT = (
    REPO
    / "output/unified/eval_u107/formal_20261212T131922/conversations"
    / "conv_1f61288eabfa480da15f372f71c3fc03/tasks/ct_24114d11f3ed4a70/report.json"
)

# 受控数值（单类/并集/交集集合关系；非当前实测）
COHORT = {
    ("watches_gifts",): (5495, 5460, 35, 610),
    ("health_beauty",): (8647, 8601, 46, 985),
    ("health_beauty", "watches_gifts"): (14139, 14061, 78, 1595),  # 5495+8647-3
    ("furniture_decor", "health_beauty", "watches_gifts"): (20000, 19900, 100, 1800),
}


def _rate(bad, rated):
    return str((Decimal(bad) / Decimal(rated)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def _cohort_report(task_id, cats):
    pop, rated, unrated, bad = COHORT[tuple(sorted(cats))]
    return {
        "contract": "commerce_m5/report_chart@1",
        "task_id": task_id,
        "chain": "logistics_bad_review",
        "status": "complete_verified",
        "fixture": True,
        "note": "U3-02 控制性测试报告，非实库成绩",
        "data_versions": {"kb_version": "commerce-m5-kb-v1"},
        "sql_refs": [],
        "evidence": {"review_citations": [], "coverage": {}},
        "limitations": [],
        "stats": {
            "_filters": {
                "requested": {"categories": sorted(cats), "months": []},
                "applied": {"categories": sorted(cats), "months": []},
                "rejected": [],
            },
            "cohort": {
                "delivered_valid_orders": pop,
                "m13_eligible_orders": pop,
                "rated_orders": rated,
                "unrated_orders": unrated,
                "bad_1_2_orders": bad,
                "m16_overall": {
                    "rated": rated,
                    "bad": bad,
                    "unrated": unrated,
                    "rate_raw": str(Decimal(bad) / Decimal(rated)),
                    "rate_4dp": _rate(bad, rated),
                    "exploratory_low_n": False,
                },
            },
        },
    }


def _done(c, action="commerce"):
    c.action = action
    c.verified_result_refs = [{"child_task_id": "ct_x"}]
    return c


class TestCategoryUnionResolve(unittest.TestCase):
    def test_frozen_mt04_t2_phrasing_identical(self):
        t2 = resolve_turn([_done(resolve_turn([], T1))], T2)
        self.assertEqual(t2.resolved_question, T2_RESOLVED)  # 与 U2 正式运行逐字相同
        self.assertEqual(t2.explicit_filters, {"category": ["watches_gifts", "health_beauty"], "mode": "union_dedup"})
        self.assertEqual(t2.inherited_filters, {"category": "watches_gifts", "source_turn": 1})
        self.assertEqual(t2.raw_question, T2)
        self.assertEqual(t2.detail["rule"], "category_union")

    def test_swap_order_repeat_and_third_category(self):
        h = _done(resolve_turn([], "美妆健康类（health_beauty）的订单差评率是多少？"))
        s = resolve_turn([h], "把钟表礼品类（watches_gifts）也加进来一起算。")
        self.assertEqual(s.explicit_filters["category"], ["health_beauty", "watches_gifts"])
        self.assertEqual(
            s.resolved_question,
            "美妆健康类（health_beauty）与钟表礼品类（watches_gifts）合并（并集去重）的订单差评率是多少？",
        )
        w = _done(resolve_turn([], T1))
        t2 = _done(resolve_turn([w], T2))
        dup = resolve_turn([w, t2], "把美妆健康类（health_beauty）也加进来。")
        self.assertEqual(dup.resolved_question, T2_RESOLVED)  # 同语义→同题→可幂等
        self.assertEqual(dup.raw_question, "把美妆健康类（health_beauty）也加进来。")
        t3 = _done(resolve_turn([w, t2], "再把家具装饰类（furniture_decor）也加进来一起算。"))
        self.assertEqual(t3.explicit_filters["category"], ["watches_gifts", "health_beauty", "furniture_decor"])
        self.assertIn("家具装饰类（furniture_decor）", t3.resolved_question)
        self.assertTrue(t3.resolved_question.startswith("钟表礼品类（watches_gifts）与美妆健康类（health_beauty）与"))
        t4 = resolve_turn([w, t2, t3], "将玩具类（toys）一起算。")
        self.assertEqual(t4.explicit_filters["category"], ["watches_gifts", "health_beauty", "furniture_decor", "toys"])

    def test_rejects_limit_and_illegal(self):
        w = _done(resolve_turn([], T1))
        many = "".join(f"把品类{i}类（cat_{i}）也加进来一起算。" for i in range(8))
        lim = resolve_turn([w], many)
        self.assertEqual((lim.action, lim.detail["rule"]), ("unsupported", "category_limit_exceeded"))
        self.assertIn("9", lim.detail["reason"])
        bad = resolve_turn([w], "把美妆健康类（Health-Beauty）也加进来一起算。")
        self.assertEqual((bad.action, bad.detail["rule"]), ("unsupported", "category_union_unparseable"))
        eight = "".join(f"把品类{i}类（cat_{i}）也加进来一起算。" for i in range(7))
        self.assertEqual(len(resolve_turn([w], eight).explicit_filters["category"]), 8)
        # 既有 MT-03 品类覆盖语义不变
        self.assertEqual(resolve_turn([w], "那美妆健康类（health_beauty）呢").detail["rule"], "category_override")


class _FakePlanner:
    def capability_context(self, kb_block):
        return "BASE CONTEXT\n" + kb_block


class TestPlannerSetCapabilityNote(unittest.TestCase):
    def test_note_appended_without_touching_prompt_or_model(self):
        from commerce_planner_policy_v3 import PROMPT_V3_PATH

        from agent.commerce.planner import CommercePlanner

        sha_before = hashlib.sha256(PROMPT_V3_PATH.read_bytes()).hexdigest()
        p = CommercePlanner(model=object(), knowledge=None, prompt_path=PROMPT_V3_PATH)
        plain = p.capability_context("kb")
        p2 = _with_set_capability_note(p)
        self.assertIs(p2, p)
        out = p2.capability_context("kb")
        self.assertTrue(out.startswith(plain))
        self.assertTrue(out.endswith(SET_CAPABILITY_NOTE))
        self.assertIn("按订单去重统计并集", out)
        self.assertIn("分母=有评分订单", out)
        self.assertIs(_with_set_capability_note(p2), p2)  # 幂等
        self.assertEqual(hashlib.sha256(PROMPT_V3_PATH.read_bytes()).hexdigest(), sha_before)
        self.assertIsNone(_with_set_capability_note(None))

    def test_system_prompt_built_with_note(self):
        from commerce_planner_policy_v3 import PROMPT_V3_PATH

        from agent.commerce.planner import CommercePlanner

        p = _with_set_capability_note(CommercePlanner(model=object(), knowledge=None, prompt_path=PROMPT_V3_PATH))
        system = p.prompt_template.replace("{capability_context}", p.capability_context("kb"))
        self.assertIn(SET_CAPABILITY_NOTE, system)
        self.assertNotIn("{capability_context}", system)


class TestCohortProjectionAndGuard(unittest.TestCase):
    def _refs(self, rep, task_id, path, sha):
        return project_cohort_factrefs(rep, child_task_id=task_id, report_sha=sha, report_path=str(path))

    def test_real_u2_report_binds_and_verifies(self):
        rep = json.loads(REAL_REPORT.read_text(encoding="utf-8"))
        sha = hashlib.sha256(REAL_REPORT.read_bytes()).hexdigest()
        cp = self._refs(rep, rep["task_id"], REAL_REPORT, sha)
        self.assertTrue(cp.extraction_ok and cp.conservation_ok)
        self.assertEqual(
            [r.metric_id for r in cp.core],
            [
                "cohort_delivered_valid_orders",
                "rated_orders",
                "unrated_orders",
                "m16_order_bad_review_rate",
                "m16_order_bad_review_rate",
                "m16_order_bad_review_rate",
            ],
        )
        for r in cp.core:
            vr = verify_fact(r)
            self.assertTrue(vr.ok, (r.metric_id, r.component, vr.code, vr.detail))
        by = {(r.metric_id, r.component): r for r in cp.core}
        self.assertEqual(by[("cohort_delivered_valid_orders", "")].value, "8647")
        self.assertEqual(by[("m16_order_bad_review_rate", "numerator")].value, "985")
        self.assertEqual(by[("m16_order_bad_review_rate", "denominator")].value, "8601")
        self.assertEqual(by[("m16_order_bad_review_rate", "")].value, "0.1145")
        self.assertEqual(by[("m16_order_bad_review_rate", "")].filters, {"categories": ["health_beauty"]})
        self.assertNotIn("m02_valid_delivered_orders", [r.metric_id for r in cp.core])

    def _mk(self, tmp):
        rep = _cohort_report("ct_" + "a" * 16, ["watches_gifts", "health_beauty"])
        d = Path(tmp)
        (d / "report.json").write_text(json.dumps(rep), encoding="utf-8")
        sha = hashlib.sha256((d / "report.json").read_bytes()).hexdigest()
        cp = self._refs(rep, rep["task_id"], d / "report.json", sha)
        return rep, cp, d / "report.json", sha

    def test_count_ratio_shape_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            rep, cp, path, sha = self._mk(tmp)
            self.assertEqual(cp.core[0].value, "14139")
            self.assertEqual(cp.core[5].value, _rate(1595, 14061))
            self.assertNotEqual(Decimal(cp.core[5].value), Decimal("1595") / Decimal("14139"))
            good = {(r.metric_id, r.component): r for r in cp.core}
            cases = {
                "rate_as_count": FactRef(
                    "m16_order_bad_review_rate",
                    cp.core[5].value,
                    "count",
                    "full_period",
                    {"categories": ["health_beauty", "watches_gifts"]},
                    "stats.cohort.m16_overall.rate_4dp",
                    rep["task_id"],
                    sha,
                    str(path),
                    component="",
                ),
                "m16_ratio_on_count_field": FactRef(
                    "m16_order_bad_review_rate",
                    "1595",
                    "ratio",
                    "full_period",
                    {"categories": ["health_beauty", "watches_gifts"]},
                    "stats.cohort.bad_1_2_orders",
                    rep["task_id"],
                    sha,
                    str(path),
                    component="numerator",
                ),
                "numerator_wrong_field": FactRef(
                    "m16_order_bad_review_rate",
                    "14061",
                    "count",
                    "full_period",
                    {"categories": ["health_beauty", "watches_gifts"]},
                    "stats.cohort.rated_orders",
                    rep["task_id"],
                    sha,
                    str(path),
                    component="numerator",
                ),
                "population_as_m02": FactRef(
                    "m02_valid_delivered_orders",
                    "14139",
                    "count",
                    "full_period",
                    {"categories": ["health_beauty", "watches_gifts"]},
                    "stats.cohort.delivered_valid_orders",
                    rep["task_id"],
                    sha,
                    str(path),
                ),
                "category_set_tampered": FactRef(
                    "cohort_delivered_valid_orders",
                    "14139",
                    "count",
                    "full_period",
                    {"categories": ["watches_gifts"]},
                    "stats.cohort.delivered_valid_orders",
                    rep["task_id"],
                    sha,
                    str(path),
                ),
                "value_tampered": FactRef(
                    "cohort_delivered_valid_orders",
                    "14142",
                    "count",
                    "full_period",
                    {"categories": ["health_beauty", "watches_gifts"]},
                    "stats.cohort.delivered_valid_orders",
                    rep["task_id"],
                    sha,
                    str(path),
                ),
                "period_tampered": FactRef(
                    "cohort_delivered_valid_orders",
                    "14139",
                    "count",
                    "2018-06",
                    {"categories": ["health_beauty", "watches_gifts"]},
                    "stats.cohort.delivered_valid_orders",
                    rep["task_id"],
                    sha,
                    str(path),
                ),
                "arbitrary_cohort_field": FactRef(
                    "cohort_delivered_valid_orders",
                    "78",
                    "count",
                    "full_period",
                    {"categories": ["health_beauty", "watches_gifts"]},
                    "stats.cohort.m13_eligible_orders",
                    rep["task_id"],
                    sha,
                    str(path),
                ),
            }
            for name, ref in cases.items():
                with self.subTest(name=name):
                    vr = verify_fact(ref)
                    self.assertFalse(vr.ok, (name, vr.code))
                    self.assertTrue(
                        vr.code.endswith(
                            ("TAMPERED", "CONSERVATION_FAILED", "NOT_ALLOWED", "NOT_IN_REPORT", "INCOMPLETE")
                        ),
                        vr.code,
                    )
            self.assertTrue(all(verify_fact(r).ok for r in cp.core))

    def test_noncohort_source_domain_rejected_for_cohort_identities(self):
        """U3-02 v3：cohort 专属指标/组件不得靠改 source 前缀绕出来源白名单。"""
        with tempfile.TemporaryDirectory() as tmp:
            rep, cp, path, sha = self._mk(tmp)
            rep["stats"]["decoy"] = {f"v{i}": ("0.7770" if i == 5 else "777") for i in range(6)}
            rep["stats"]["all_orders_global"] = {"row": {"rated_orders": 98673}}
            path.write_text(json.dumps(rep), encoding="utf-8")
            sha2 = hashlib.sha256(path.read_bytes()).hexdigest()
            for i, ref in enumerate(cp.core):
                with self.subTest(metric=ref.metric_id, component=ref.component):
                    good = dataclasses.replace(ref, report_sha=sha2)
                    self.assertTrue(verify_fact(good).ok)
                    for loc, val in (
                        (f"stats.decoy.v{i}", rep["stats"]["decoy"][f"v{i}"]),
                        ("stats.all_orders_global.row.rated_orders", "98673"),
                    ):
                        forged = dataclasses.replace(ref, report_sha=sha2, source_field=loc, value=val)
                        vr = verify_fact(forged)
                        self.assertEqual(vr.code, "COHORT_SOURCE_DOMAIN_TAMPERED")
            # 非 cohort 指标带 component 仍拒绝；其它指标合法路径不受影响
            odd = FactRef(
                "m01_monthly_goods_revenue_delivered_brl",
                "1",
                "count",
                "full_period",
                {},
                "stats.cohort.rated_orders",
                rep["task_id"],
                sha2,
                str(path),
                component="numerator",
            )
            self.assertFalse(verify_fact(odd).ok)
            monthly = (
                REPO / "output/u3_01/v2/conversations/conv_b64a5644d8d6493fa35b41fa059bef77"
                "/tasks/ct_a9f8361449a14f8e/report.json"
            )
            if monthly.is_file():
                msha = hashlib.sha256(monthly.read_bytes()).hexdigest()
                ok_ref = FactRef(
                    "m01_monthly_goods_revenue_delivered_brl",
                    "856077.86",
                    "BRL",
                    "2018-06",
                    {"period": "2018-06"},
                    "stats.monthly.executions[0].rows[0].revenue",
                    "ct_a9f8361449a14f8e",
                    msha,
                    str(monthly),
                )
                self.assertTrue(verify_fact(ok_ref).ok)  # 既有 monthly 合法路径保持通过

    def test_conservation_failure_publishes_nothing(self):
        rep = _cohort_report("ct_" + "b" * 16, ["watches_gifts"])
        rep["stats"]["cohort"]["m16_overall"]["bad"] = 999  # 分子不守恒
        cp = self._refs(rep, rep["task_id"], "x", "0" * 64)
        self.assertFalse(cp.extraction_ok)
        self.assertEqual(cp.core, [])
        self.assertFalse(cp.conservation_detail["checks"]["m16_bad_equals_bad"])
        rep2 = _cohort_report("ct_" + "c" * 16, ["watches_gifts"])
        rep2["stats"]["cohort"]["delivered_valid_orders"] = 5496
        self.assertFalse(self._refs(rep2, rep2["task_id"], "x", "0" * 64).extraction_ok)


class TestScopeAndCanonicalBoundaries(unittest.TestCase):
    """U3-02 root 预检三项边界的回归（count10/rated8/bad2 为控制性数据，非业务结果）。"""

    def _proj(self, applied):
        rep = {
            "task_id": "ct_0123456789abcdef",
            "chain": "logistics_bad_review",
            "stats": {
                "_filters": {"applied": applied},
                "cohort": {
                    "delivered_valid_orders": 10,
                    "rated_orders": 8,
                    "unrated_orders": 2,
                    "bad_1_2_orders": 2,
                    "m16_overall": {"bad": 2, "rated": 8, "unrated": 2, "rate_4dp": "0.2500"},
                },
            },
        }
        tmp = Path(tempfile.mkdtemp(prefix="u302_scope_"))
        (tmp / "report.json").write_text(json.dumps(rep), encoding="utf-8")
        sha = hashlib.sha256((tmp / "report.json").read_bytes()).hexdigest()
        cp = project_cohort_factrefs(
            rep, child_task_id=rep["task_id"], report_sha=sha, report_path=str(tmp / "report.json")
        )
        return cp

    def test_state_scope_carried_and_required(self):
        applied = {
            "months": [],
            "categories": ["health_beauty", "watches_gifts"],
            "states": ["SP"],
            "window": {"start": None, "end_exclusive": None},
        }
        cp = self._proj(applied)
        self.assertEqual(cp.core[0].filters, {"categories": ["health_beauty", "watches_gifts"], "states": ["SP"]})
        self.assertTrue(verify_fact(cp.core[0]).ok)
        miss = dict(cp.core[0].filters)
        miss.pop("states")
        self.assertEqual(verify_fact(dataclasses.replace(cp.core[0], filters=miss)).code, "COHORT_SCOPE_INCOMPLETE")
        self.assertEqual(verify_fact(dataclasses.replace(cp.core[0], filters={})).code, "COHORT_SCOPE_INCOMPLETE")
        wrong = dataclasses.replace(cp.core[0], filters={**miss, "states": ["RJ"]})
        self.assertFalse(verify_fact(wrong).ok)

    def test_window_scope_is_not_full_period(self):
        applied = {
            "months": [],
            "categories": ["health_beauty", "watches_gifts"],
            "states": [],
            "window": {"start": "2018-04-30", "end_exclusive": "2018-05-08"},
        }
        cp = self._proj(applied)
        ref = cp.core[0]
        self.assertEqual(ref.filters["window"], applied["window"])
        self.assertEqual(ref.period, "window[2018-04-30,2018-05-08)")  # 半开区间
        self.assertNotEqual(ref.period, "full_period")
        self.assertTrue(verify_fact(ref).ok)
        miss = dict(ref.filters)
        miss.pop("window")
        self.assertEqual(verify_fact(dataclasses.replace(ref, filters=miss)).code, "COHORT_SCOPE_INCOMPLETE")
        self.assertFalse(verify_fact(dataclasses.replace(ref, filters={})).ok)
        self.assertFalse(
            verify_fact(
                dataclasses.replace(
                    ref, filters={**ref.filters, "window": {"start": "2018-04-30", "end_exclusive": "2018-05-09"}}
                )
            ).ok
        )

    def test_month_scope_period_and_extra_axis_rejected(self):
        applied = {
            "months": ["2018-06"],
            "categories": ["watches_gifts"],
            "states": [],
            "window": {"start": None, "end_exclusive": None},
            "logistics_groups": ["late", "on_time"],
        }
        cp = self._proj(applied)
        self.assertEqual(cp.core[0].filters, {"categories": ["watches_gifts"], "period": "2018-06"})
        self.assertEqual(cp.core[0].period, "2018-06")
        self.assertTrue(verify_fact(cp.core[0]).ok)
        extra = {**cp.core[0].filters, "states": ["SP"]}
        self.assertEqual(verify_fact(dataclasses.replace(cp.core[0], filters=extra)).code, "COHORT_SCOPE_INCOMPLETE")

    def test_same_turn_reverse_additions_canonical(self):
        q0 = T1
        base = resolve_turn([], q0)
        base.verified_result_refs = [{"child_task_id": "ct_0123456789abcdef"}]
        a = resolve_turn([base], "把美妆健康类（health_beauty）与玩具类（toys）也加进来一起算。")
        b = resolve_turn([base], "把玩具类（toys）与美妆健康类（health_beauty）也加进来一起算。")
        self.assertEqual(a.resolved_question, b.resolved_question)
        self.assertEqual(a.explicit_filters, b.explicit_filters)
        self.assertEqual(a.explicit_filters["category"], ["watches_gifts", "health_beauty", "toys"])
        self.assertNotEqual(a.raw_question, b.raw_question)  # 原话各自保真
        self.assertEqual(a.inherited_filters, {"category": "watches_gifts", "source_turn": 1})
        again = resolve_turn([_done(a)], "把玩具类（toys）与美妆健康类（health_beauty）也加进来。")
        self.assertEqual(again.resolved_question, a.resolved_question)  # 保留原问句→可复用任务
        # 冻结 MT-04 T2 基线顺序逐字不变
        self.assertEqual(resolve_turn([base], T2).resolved_question, T2_RESOLVED)

    def test_planner_note_narrowed(self):
        self.assertIn("不扩大能力边界", SET_CAPABILITY_NOTE)
        self.assertIn("利润", SET_CAPABILITY_NOTE)
        self.assertIn("仍按原规则如实 clarify 或 unsupported，不得改为 ready", SET_CAPABILITY_NOTE)
        self.assertNotIn("仅当品类本身", SET_CAPABILITY_NOTE)


class TestRuntimeIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from services.unified_runtime import UnifiedRuntime

        cls.tmp = Path(tempfile.mkdtemp(prefix="u302_conv_"))
        cls.calls = []

        def runner(question_raw, task_id, **kw):
            cls.calls.append(question_raw)
            d = Path(kw["out_dir"])
            d.mkdir(parents=True, exist_ok=True)
            cats = sorted(set(re.findall(r"[（(]([a-z][a-z0-9_]+)[)）]", question_raw)))
            (d / "report.json").write_text(
                json.dumps(_cohort_report(task_id, cats), ensure_ascii=False), encoding="utf-8"
            )
            return {"status": "complete_verified", "decision": {"status": "complete_verified"}}

        cls.rt = UnifiedRuntime(cls.tmp, Path(tempfile.mkdtemp(prefix="u302_rt_")), runner=runner)

    @classmethod
    def tearDownClass(cls):
        cls.rt.shutdown()

    def _rows(self, conv, db, sql):
        c = sqlite3.connect(str(self.rt.root / conv / "_system" / db))
        c.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in c.execute(sql).fetchall()]
        finally:
            c.close()

    def test_full_mt04_flow_dedup_and_isolation(self):
        a = self.rt.ask(T1, thread_id=None)
        tid = a["thread_id"]
        conv = a["conversation_id"]
        self.assertEqual(a["state"], "succeeded")
        self.assertEqual(a["guard"]["status"], "published", a["guard"]["unavailable"])
        n0 = {(r["metric_id"], r.get("component")): r["value"] for r in a["guard"]["core_numbers"]}
        self.assertEqual(n0[("cohort_delivered_valid_orders", None)], "5495")
        b = self.rt.ask(T2, thread_id=tid)
        self.assertEqual(b["state"], "succeeded")
        self.assertEqual(b["context"]["resolved_question"], T2_RESOLVED)
        self.assertEqual(b["guard"]["status"], "published")
        self.assertEqual(b["cohort_projection"]["categories"], ["health_beauty", "watches_gifts"])
        rows = {(r["metric_id"], r.get("component")): r["value"] for r in b["guard"]["core_numbers"]}
        self.assertEqual(rows[("cohort_delivered_valid_orders", None)], "14139")
        self.assertEqual(rows[("m16_order_bad_review_rate", "numerator")], "1595")
        self.assertEqual(rows[("m16_order_bad_review_rate", "denominator")], "14061")
        self.assertEqual(rows[("m16_order_bad_review_rate", None)], _rate(1595, 14061))
        self.assertTrue(all(r["verification_ok"] for r in b["guard"]["core_numbers"]))
        # 同语义重复请求：同 task、零新增 runner/SQL
        n = len(self.calls)
        d = self.rt.ask("把美妆健康类（health_beauty）也加进来。", thread_id=tid)
        self.assertEqual(d["outcome"], "dedup_existing")
        self.assertEqual(d["task_id"], b["task_id"])
        self.assertEqual(len(self.calls), n)
        self.assertEqual(len(self._rows(conv, "commerce_tasks.sqlite", "SELECT task_id FROM commerce_tasks")), 2)
        links = self._rows(
            conv, "unified_links.sqlite", "SELECT user_utterance, resolved_question FROM unified_capability_calls"
        )
        self.assertEqual([l["resolved_question"] for l in links], [T1, T2_RESOLVED, T2_RESOLVED])
        self.assertEqual(links[1]["user_utterance"], T2)
        # 第三类与换月/缺月兼容
        e = self.rt.ask("再把家具装饰类（furniture_decor）也加进来一起算。", thread_id=tid)
        self.assertEqual(
            {(r["metric_id"], r.get("component")): r["value"] for r in e["guard"]["core_numbers"]}[
                ("cohort_delivered_valid_orders", None)
            ],
            "20000",
        )
        # 不同会话隔离：新 thread 的 T2 无基线 → 不继承 A 的品类
        iso = self.rt.ask(T2, thread_id="iso-" + uuid.uuid4().hex)
        self.assertNotEqual(iso["conversation_id"], conv)
        self.assertNotIn("watches_gifts", iso["context"].get("explicit_filters", {}).get("category", []))
        # 换月：单类基线 + 「2018年6月的呢」类月份覆盖仍走 commerce（planner 侧澄清/执行）
        self.assertEqual(resolve_turn([_done(resolve_turn([], T1))], "换成7月呢").detail["rule"], "month_override")


if __name__ == "__main__":
    unittest.main(verbosity=2)
