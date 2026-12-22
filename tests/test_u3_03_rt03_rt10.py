"""U3-03（RT-03 / RT-10）回归：全期品类 Top-N 投影与时期依据、M13 投影与绑定守卫、
确定性交付摘要（控制性；非实库成绩）。

真实报告形态来源（只读、不改原件）：U2 正式运行的 RT-03 / RT-10 report.json——
仅作为「报告结构夹具」读入并替换 task_id 后写入临时会话；数值断言对照独立 oracle
期望（top1 1233131.72；M13 904/7288/0.1240），不以 mock 冒充当前实测。
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_fact_guard import FactRef, verify_fact  # noqa: E402
from unified_report_projection import project_category_factrefs, project_m13_factrefs  # noqa: E402
from unified_response import compose_response, verify_response  # noqa: E402

U2 = REPO / "output/unified/eval_u107/formal_20261212T131922/conversations"
RT03 = U2 / "conv_37796dc52c1643d5be6b685541bcf407/tasks/ct_41723ab76d3c474b/report.json"
RT10 = U2 / "conv_28fcbe93599f414bbb5cbb2334d099d7/tasks/ct_3b2c8d36f13246fa/report.json"


def _load(src: Path, tmp: Path, task_id: str, mutate=None):
    rep = json.loads(src.read_text(encoding="utf-8"))
    rep["task_id"] = task_id
    if mutate:
        mutate(rep)
    p = tmp / "report.json"
    p.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    return rep, p, hashlib.sha256(p.read_bytes()).hexdigest()


class TestFullPeriodTopN(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="u303_rt03_"))
        self.rep, self.path, self.sha = _load(RT03, self.tmp, "ct_" + "a" * 16)

    def _proj(self):
        return project_category_factrefs(
            self.rep,
            requested_period=None,
            child_task_id=self.rep["task_id"],
            report_sha=self.sha,
            report_path=str(self.path),
        )

    def test_real_shape_binds_full_period_rows(self):
        p = self._proj()
        self.assertTrue(p.extraction_ok)
        self.assertIsNone(p.conservation_ok)  # Top-N 不做求和守恒（如实）
        self.assertEqual(p.conservation_detail["kind"], "full_period_category_top_n")
        self.assertFalse(p.scope_expanded)
        self.assertEqual(len(p.core), 20)
        amts = [r for r in p.core if r.unit == "BRL"]
        self.assertEqual(amts[0].category, "health_beauty")
        self.assertEqual(amts[0].value, "1233131.72")  # 独立 oracle top1 期望
        self.assertEqual(amts[0].period, "full_period")
        shares = [r for r in p.core if r.unit == "ratio"]
        self.assertEqual(shares[0].value, "0.0933")
        self.assertGreaterEqual(len(amts), 5)
        for r in p.core:
            self.assertTrue(verify_fact(r).ok, (r.category, r.unit, verify_fact(r).code))

    def test_period_unit_category_tamper_rejected(self):
        p = self._proj()
        r0 = p.core[0]
        self.assertEqual(verify_fact(dataclasses.replace(r0, period="2018-09")).code, "PERIOD_TAMPERED")
        self.assertEqual(
            verify_fact(dataclasses.replace(r0, period="2018-06")).code, "PERIOD_TAMPERED"
        )  # 不得退回最大月份
        self.assertFalse(verify_fact(dataclasses.replace(r0, unit="ratio")).ok)
        self.assertFalse(verify_fact(dataclasses.replace(r0, category="toys")).ok)
        self.assertFalse(verify_fact(dataclasses.replace(r0, value="1.00")).ok)
        self.assertFalse(verify_fact(dataclasses.replace(r0, filters={"period": "2018-06"})).ok)

    def test_missing_or_month_metadata_not_inferred_full_period(self):
        # fixed_params 缺失：不得推断全期（投影不出行；伪造引用时期不可验证）
        def drop_fp(rep):
            rep["stats"]["monthly"].pop("fixed_params")

        rep2, path2, sha2 = _load(RT03, self.tmp, "ct_" + "b" * 16, drop_fp)
        self.assertEqual(
            project_category_factrefs(
                rep2, requested_period=None, child_task_id=rep2["task_id"], report_sha=sha2, report_path=str(path2)
            ).core,
            [],
        )
        forged = FactRef(
            "m11_category_sales_contribution",
            "1233131.72",
            "BRL",
            "full_period",
            {},
            "stats.monthly.executions[0].rows[0].amount",
            rep2["task_id"],
            sha2,
            str(path2),
            category="health_beauty",
        )
        self.assertEqual(verify_fact(forged).code, "PERIOD_UNVERIFIABLE")

        # fixed_params 含月份：不是全期块（既有月度/跨月语义保持）
        def with_month(rep):
            rep["stats"]["monthly"]["fixed_params"] = {"a": "2018-06", "n": 10}

        rep3, path3, sha3 = _load(RT03, self.tmp, "ct_" + "c" * 16, with_month)
        self.assertEqual(
            project_category_factrefs(
                rep3, requested_period=None, child_task_id=rep3["task_id"], report_sha=sha3, report_path=str(path3)
            ).core,
            [],
        )
        forged3 = FactRef(
            "m11_category_sales_contribution",
            "1233131.72",
            "BRL",
            "full_period",
            {},
            "stats.monthly.executions[0].rows[0].amount",
            rep3["task_id"],
            sha3,
            str(path3),
            category="health_beauty",
        )
        self.assertFalse(verify_fact(forged3).ok)


class TestM13(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="u303_rt10_"))
        self.rep, self.path, self.sha = _load(RT10, self.tmp, "ct_" + "d" * 16)

    def _m13(self, rep=None, path=None, sha=None):
        return project_m13_factrefs(
            rep or self.rep,
            child_task_id=(rep or self.rep)["task_id"],
            report_sha=sha or self.sha,
            report_path=str(path or self.path),
        )

    def test_real_shape_numerator_denominator_rate(self):
        m = self._m13()
        self.assertTrue(m.extraction_ok)
        self.assertEqual(
            [(r.component, r.value, r.unit, r.period) for r in m.core],
            [
                ("numerator", "904", "count", "2017-11"),
                ("denominator", "7288", "count", "2017-11"),
                ("", "0.1240", "ratio", "2017-11"),
            ],
        )  # 独立 oracle 904/7288/0.1240
        self.assertEqual(m.core[2].source_field, "stats.monthly.executions[0].rows[0].late_rate_raw")
        self.assertEqual(m.core[2].filters, {"period": "2017-11"})
        for r in m.core:
            self.assertTrue(verify_fact(r).ok, verify_fact(r).code)

    def test_wrong_shapes_and_sources_rejected(self):
        m = self._m13()
        num, den, rate = m.core
        cases = {
            "rate_as_count": dataclasses.replace(rate, unit="count"),
            "numerator_on_rate_field": dataclasses.replace(num, source_field=rate.source_field),
            "numerator_on_denominator_field": dataclasses.replace(num, source_field=den.source_field, value="7288"),
            "denominator_as_rated_orders_cohort": dataclasses.replace(
                den, source_field="stats.cohort.rated_orders", value="8601"
            ),
            "noncohort_decoy": dataclasses.replace(num, source_field="stats.decoy.x", value="9"),
            "value_tampered": dataclasses.replace(rate, value="0.1241"),
            "period_tampered": dataclasses.replace(rate, period="2018-06", filters={"period": "2018-06"}),
            "higher_precision_forged": dataclasses.replace(rate, value="0.1240395170"),
            "scope_extra_state": dataclasses.replace(rate, filters={"period": "2017-11", "states": ["SP"]}),
            "m16_identity_on_m13_field": dataclasses.replace(num, metric_id="m16_order_bad_review_rate"),
        }
        for name, ref in cases.items():
            with self.subTest(name=name):
                self.assertFalse(verify_fact(ref).ok, name)

    def test_zero_denominator_honest_and_independent_of_m16(self):
        def zero(rep):
            rep["stats"]["monthly"]["executions"][0]["rows"] = [["2017-11", "0", "0", "0.0000"]]

        rep2, path2, sha2 = _load(RT10, Path(tempfile.mkdtemp(prefix="u303_zero_")), "ct_" + "e" * 16, zero)
        m = self._m13(rep2, path2, sha2)
        self.assertEqual(m.core, [])
        self.assertFalse(m.extraction_ok)
        self.assertEqual(m.detail["zero_denominators"], [{"ym": "2017-11", "base_orders": "0"}])
        # M13 工件不含任何 M16 字段仍全部通过；M16-only 的 cohort 工件不受 M13 规则影响
        self.assertNotIn("cohort", self.rep["stats"])
        self.assertTrue(all(verify_fact(r).ok for r in self._m13().core))


class TestDeliverySummary(unittest.TestCase):
    def _compose(self, refs, draft, **kw):
        return compose_response(
            request_id="u303:test",
            core_factrefs=refs,
            main_sections={"intro": "统一 API 组装回复。", "narrative": draft, "background": ""},
            deterministic_summary=True,
            delivery=kw.pop("delivery", None),
            **kw,
        )

    def test_summary_replaces_wrong_model_draft(self):
        tmp = Path(tempfile.mkdtemp(prefix="u303_sum_"))
        rep, path, sha = _load(RT10, tmp, "ct_" + "f" * 16)
        refs = project_m13_factrefs(rep, child_task_id=rep["task_id"], report_sha=sha, report_path=str(path)).core
        draft = "子任务未包含报表的具体数值内容，无法转述指标数字。报告见 output/conversations/x/report.json"
        resp = self._compose(refs, draft, delivery={"task_state": "succeeded"})
        self.assertEqual(resp["status"], "published")
        text = resp["sections"]["main_agent_text"]["narrative"]
        self.assertIn("【已交付】", text)
        self.assertIn("配送超时率（M13，按自然日）", text)
        self.assertIn("0.1240", text)
        self.assertIn("904", text)
        self.assertIn("7288", text)
        self.assertIn("2017年11月", text)
        for bad in ("无法转述", "未包含", "output/conversations"):
            self.assertNotIn(bad, text)
        self.assertEqual(resp["sections"]["main_agent_text"]["model_narrative_draft"], draft)
        self.assertTrue(verify_response(resp)["ok"])

    def test_summary_is_honest_for_failed_and_partial(self):
        tmp = Path(tempfile.mkdtemp(prefix="u303_sum2_"))
        rep, path, sha = _load(RT03, tmp, "ct_" + "0" * 16)
        refs = project_category_factrefs(
            rep, requested_period=None, child_task_id=rep["task_id"], report_sha=sha, report_path=str(path)
        ).core
        bad = dataclasses.replace(refs[0], report_sha="0" * 64)
        resp = self._compose([bad], "全部成功！", numeric_expected=True)
        self.assertEqual(resp["status"], "verification_failed")
        text = resp["sections"]["main_agent_text"]["narrative"]
        self.assertIn("【未发布数字】", text)
        self.assertNotIn("1233131.72", text)
        self.assertEqual(resp["sections"]["core_numbers"]["rows"], [])
        resp2 = self._compose(
            refs,
            "x",
            mixed_parts=[
                {
                    "part_id": "part_research",
                    "kind": "web",
                    "required": True,
                    "evidence_ok": False,
                    "fail_reason": "sublayer_failed_honestly",
                }
            ],
            delivery={"task_state": "succeeded", "has_sources": False, "sources_failed": True},
        )
        self.assertEqual(resp2["status"], "partial_failure")
        self.assertIn("【部分交付】", resp2["sections"]["main_agent_text"]["narrative"])
        self.assertIn("部分分部未交付可核来源", resp2["sections"]["main_agent_text"]["narrative"])
        resp3 = self._compose(refs, "x", delivery={"task_state": "awaiting_clarification"})
        self.assertIn("经营分析子任务状态：awaiting_clarification", resp3["sections"]["main_agent_text"]["narrative"])


class TestCandidate2Regressions(unittest.TestCase):
    """U3-03 候选2（正式审批三项阻断 + root 补充验收的回归）。控制性；非实库成绩。"""

    def test_m13_identity_rejects_decoy_and_cohort_even_with_equal_value(self):
        tmp = Path(tempfile.mkdtemp(prefix="u303_c2_"))

        def add_decoy(rep):
            rep["stats"]["decoy"] = {"rate": "0.1240395170"}
            rep["stats"]["cohort"] = {"m16_overall": {"rate_4dp": "0.1240"}}

        rep, path, sha = _load(RT10, tmp, "ct_" + "1" * 16, add_decoy)
        m = project_m13_factrefs(rep, child_task_id=rep["task_id"], report_sha=sha, report_path=str(path))
        rate = m.core[2]
        self.assertTrue(verify_fact(rate).ok)  # 合法 M13 通过
        for loc, val in (("stats.decoy.rate", "0.1240395170"), ("stats.cohort.m16_overall.rate_4dp", "0.1240")):
            with self.subTest(locator=loc):
                vr = verify_fact(dataclasses.replace(rate, source_field=loc, value=val))
                self.assertEqual(vr.code, "M13_SOURCE_DOMAIN_TAMPERED")
        for comp in ("numerator", "denominator"):
            vr = verify_fact(
                dataclasses.replace(
                    rate, component=comp, unit="count", source_field="stats.cohort.rated_orders", value="8601"
                )
            )
            self.assertEqual(vr.code, "M13_SOURCE_DOMAIN_TAMPERED")
        # 合法 M16 不受 M13 规则影响（真实 U3-02 cohort 工件）
        u302 = (
            REPO / "output/u3_02/v2/conversations/conv_1ea10e331e2a4a9f93894050e0b57325"
            "/tasks/ct_fa09e212689a4ade/report.json"
        )
        if u302.is_file():
            rep2 = json.loads(u302.read_text(encoding="utf-8"))
            sha2 = hashlib.sha256(u302.read_bytes()).hexdigest()
            cp = project_category_factrefs  # noqa: F841 — 仅确认导入面
            from unified_report_projection import project_cohort_factrefs

            for r in project_cohort_factrefs(
                rep2, child_task_id=rep2["task_id"], report_sha=sha2, report_path=str(u302)
            ).core:
                self.assertTrue(verify_fact(r).ok, (r.metric_id, r.component, verify_fact(r).code))

    def test_full_period_requires_exact_params_and_sql_identity(self):
        tmp = Path(tempfile.mkdtemp(prefix="u303_c2b_"))
        base = json.loads(RT03.read_text(encoding="utf-8"))
        ex0 = base["stats"]["monthly"]["executions"][0]

        def check(mutate):
            rep, path, sha = _load(RT03, Path(tempfile.mkdtemp(prefix="u303_fp_")), "ct_" + "2" * 16, mutate)
            from unified_fact_guard import is_full_period_category_block

            ok = is_full_period_category_block(rep, rep["stats"]["monthly"]["executions"][0])
            p = project_category_factrefs(
                rep, requested_period=None, child_task_id=rep["task_id"], report_sha=sha, report_path=str(path)
            )
            forged = FactRef(
                "m11_category_sales_contribution",
                "1233131.72",
                "BRL",
                "full_period",
                {},
                "stats.monthly.executions[0].rows[0].amount",
                rep["task_id"],
                sha,
                str(path),
                category="health_beauty",
            )
            return ok, len(p.core), verify_fact(forged).code

        self.assertEqual(check(lambda r: None), (True, 20, "OK"))  # 真实全期正例
        cases = {
            "window": lambda r: r["stats"]["monthly"]["fixed_params"].update(
                {"window": {"start": "2018-05-01", "end_exclusive": "2018-06-01"}}
            ),
            "months": lambda r: r["stats"]["monthly"]["fixed_params"].update({"months": ["2018-06"]}),
            "nested_month": lambda r: r["stats"]["monthly"]["fixed_params"].update({"a": "2018-06"}),
            "states": lambda r: r["stats"]["monthly"]["fixed_params"].update({"states": ["SP"]}),
            "category": lambda r: r["stats"]["monthly"]["fixed_params"].update({"category": "toys"}),
            "n_missing": lambda r: r["stats"]["monthly"]["fixed_params"].pop("n"),
            "n_string": lambda r: r["stats"]["monthly"]["fixed_params"].update({"n": "10"}),
            "fp_missing": lambda r: r["stats"]["monthly"].pop("fixed_params"),
            "sql_token_missing": lambda r: r["stats"]["monthly"]["executions"][0].pop("sql_sha256"),
            "sql_token_tampered": lambda r: r["stats"]["monthly"]["executions"][0].update({"sql_sha256": "0" * 64}),
            "sql_refs_missing": lambda r: r.pop("sql_refs"),
            "sql_refs_contradict": lambda r: r["sql_refs"].clear(),
            "sql_refs_other": lambda r: r["sql_refs"].append({"ref": "x", "sha256": "1" * 64}) or r["sql_refs"].pop(0),
        }
        for name, mut in cases.items():
            with self.subTest(name=name):
                ok, rows, code = check(mut)
                self.assertFalse(ok, name)
                self.assertEqual(rows, 0, name)
                # 含月份参数的变体按既有月度规则给出具体时期（full_period 声明=时期篡改）；
                # 其余元数据不足者=时期不可验证。两者都必须拒绝。
                self.assertIn(code, ("PERIOD_UNVERIFIABLE", "PERIOD_TAMPERED"), (name, code))

    def test_research_facts_section_labels_and_limits(self):
        from services.unified_runtime import _research_facts_section

        src = [
            {
                "kind": "local_verified",
                "publisher": "IBGE",
                "doc_id": "ibge_pms_maio_2018",
                "original_url": "https://agenciadenoticias.ibge.gov.br/x",
                "published_at": "2018-07-13",
                "event_period": "2018-05",
                "limitations": "",
                "facts": [{"fact": "2018年5月巴西服务业环比变化", "value": "-3.8", "unit": "%"}],
            },
            {
                "kind": "local_verified",
                "publisher": "ABIN",
                "doc_id": "br_truck_strike_2018_start",
                "original_url": None,
                "archive_url": None,
                "published_at": "2024-12-23",
                "event_period": "2018-05至2018-12（回顾）",
                "limitations": "回顾性出版物（2024发布）",
                "facts": [{"fact": "罢工始于", "value": "2018-05-21", "unit": "date"}],
            },
            {"kind": "web", "title": "某网页", "url": "https://example.invalid/a", "published_date": None},
        ]
        text, n = _research_facts_section(src, parts_failed=True)
        self.assertEqual(n, 3)
        self.assertIn("IBGE｜来源 https://agenciadenoticias.ibge.gov.br/x｜事件期 2018-05｜发布 2018-07-13", text)
        self.assertIn("2018年5月巴西服务业环比变化：-3.8 %", text)
        self.assertIn("回顾性资料，非同期", text)
        self.assertIn("局限：回顾性出版物", text)
        self.assertIn("本地已核文档 doc_id=br_truck_strike_2018_start", text)
        self.assertIn("无发布日期（不作同期依据）", text)
        self.assertIn("非平台数据口径", text)
        self.assertIn("部分研究分部未交付可核来源", text)
        for w in ("导致", "造成了", "归因于"):
            self.assertNotIn(w, text)
        none, n0 = _research_facts_section([], parts_failed=False)
        self.assertEqual(n0, 0)
        self.assertIn("未返回可核的结构化来源", none)
        self.assertNotIn("不完整", none)

    def test_source_headings_are_neutral_not_truncated(self):
        """U3-03 候选3：总标题/总引导不得统称「已核/同期」；检查针对完整行（旧 40 字截断
        会漏掉标题后段的「仅作同期背景」）。条目里的「非同期/不作同期依据」是正确标注。"""
        from evaluation.unified.u3_03_real_e2e import heading_lines, headings_are_neutral

        old = (
            "【已交付】经营分析报告已完成。\n背景与研究来源：见文末「已核来源引用」（研究子层交付；"
            "与经营数字相互独立，仅作同期背景，不作因果结论）。\n"
            "【背景与研究事实（研究子层已核来源；公开资料，非平台数据口径；"
            "与上述经营数字相互独立，仅作同期背景，不作因果结论）】\n- ABIN｜doc_id=x｜（回顾性资料，非同期）"
        )
        self.assertFalse(headings_are_neutral(old))  # 旧标题/旧引导被完整行检查命中
        old_heading_too_long_for_40 = (
            "【背景与研究事实（研究子层返回的来源：本地已核文档与网页片段分列标注；"
            "公开资料，非平台数据口径；" + "说明" * 30 + "；仅作同期背景，不作因果结论）】"
        )
        self.assertFalse(headings_are_neutral(old_heading_too_long_for_40))  # 截断之外的统称同样命中
        new = (
            "背景与研究来源：见下方研究事实段与文末来源引用（研究子层交付；与经营数字相互独立，"
            "是否同期及时效见各条目标注，不作因果结论）。\n"
            "【背景与研究事实（研究子层返回的来源：本地已核文档与网页片段分列标注；公开资料，"
            "非平台数据口径；与上述经营数字相互独立，不作因果结论）】\n"
            "【系统附：来源引用（本请求结构化 sources 原样发布；local_verified=已核本地文档，web=网页片段）】\n"
            "- ABIN｜doc_id=x｜发布 2024-12-23（回顾性资料，非同期）\n- 网页《y》｜https://e.invalid｜无发布日期（不作同期依据）"
        )
        self.assertEqual(len(heading_lines(new)), 3)
        self.assertTrue(headings_are_neutral(new))  # 条目里的「非同期/不作同期依据」不误拒
        self.assertFalse(headings_are_neutral("无标题正文"))

    def test_page_keeps_row_category_identity(self):
        js = (REPO / "static/unified/app.js").read_text(encoding="utf-8")
        self.assertIn('"品类（行）"', js)
        self.assertIn("r.category ? String(r.category)", js)
        self.assertIn('"品类集合（筛选）"', js)


class TestRuntimeIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import agent.unified.specialists as spec
        import agent.unified.supervisor as sup
        from services.unified_runtime import UnifiedRuntime
        from tests.test_u3_01_default_entry import WEB_ENV, ScriptedModel

        cls.WEB_ENV = WEB_ENV
        cls.ScriptedModel = ScriptedModel
        cls.calls = []

        def runner(question_raw, task_id, **kw):
            cls.calls.append(question_raw)
            d = Path(kw["out_dir"])
            d.mkdir(parents=True, exist_ok=True)
            if "超时" in question_raw:
                rep = json.loads(RT10.read_text(encoding="utf-8"))
            else:
                rep = json.loads(RT03.read_text(encoding="utf-8"))
            rep["task_id"] = task_id
            (d / "report.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
            return {"status": "complete_verified", "decision": {"status": "complete_verified"}}

        real_build, real_subs = sup.build_supervisor_for_turn, spec.build_turn_subagents
        cls._model = None

        def fake_build(**kw):
            ScriptedModel.calls = 0
            return real_build(**({**kw, "model": cls._model} if cls._model is not None else kw))

        def fake_subs(*, capability, budget, deadline=None, model_name=None):
            subs = real_subs(capability=capability, budget=budget, deadline=deadline, model_name=model_name)
            out = []
            for s in subs:
                if s["name"] == "web_research_agent":
                    out.append(
                        {
                            **s,
                            "runnable": __import__(
                                "langchain_core.runnables", fromlist=["RunnableLambda"]
                            ).RunnableLambda(
                                lambda state, config=None: {
                                    "messages": [
                                        __import__("langchain_core.messages", fromlist=["AIMessage"]).AIMessage(
                                            content=json.dumps(WEB_ENV, ensure_ascii=False)
                                        )
                                    ]
                                }
                            ),
                        }
                    )
                else:
                    out.append(s)
            return out

        cls.patches = [
            mock.patch.object(sup, "build_supervisor_for_turn", fake_build),
            mock.patch.object(spec, "build_turn_subagents", fake_subs),
        ]
        for p_ in cls.patches:
            p_.start()
        cls.rt = UnifiedRuntime(
            Path(tempfile.mkdtemp(prefix="u303_conv_")), Path(tempfile.mkdtemp(prefix="u303_rt_")), runner=runner
        )

    @classmethod
    def tearDownClass(cls):
        for p_ in cls.patches:
            p_.stop()
        cls.rt.shutdown()

    def test_rt03_rt10_default_api_publishes_numbers_and_summary(self):
        a = self.rt.ask("全期品类销售贡献Top10", thread_id=None)
        self.assertEqual((a["state"], a["guard"]["status"]), ("succeeded", "published"), a["guard"]["unavailable"])
        self.assertGreaterEqual(a["guard"]["numbers_rows"], 20)
        top = {(r["metric_id"], r["unit"], r["category"]): r["value"] for r in a["guard"]["core_numbers"]}
        self.assertEqual(top[("m11_category_sales_contribution", "BRL", "health_beauty")], "1233131.72")
        self.assertTrue(all(r["period"] == "full_period" for r in a["guard"]["core_numbers"]))
        self.assertTrue(a.get("answer_is_deterministic_delivery_summary"))
        self.assertIn("全期", a["answer"])
        self.assertIn("1233131.72", a["answer"])
        b = self.rt.ask("2017年11月配送超时情况", thread_id=a["thread_id"])
        self.assertEqual((b["state"], b["guard"]["status"]), ("succeeded", "published"))
        got = {(r["metric_id"], r.get("component")): (r["value"], r["unit"]) for r in b["guard"]["core_numbers"]}
        self.assertEqual(got[("m13_delivery_late_rate_naturaldays", "numerator")], ("904", "count"))
        self.assertEqual(got[("m13_delivery_late_rate_naturaldays", "denominator")], ("7288", "count"))
        self.assertEqual(got[("m13_delivery_late_rate_naturaldays", None)], ("0.1240", "ratio"))
        self.assertIn("配送超时率（M13，按自然日）", b["answer"])
        self.assertIn("0.1240", b["answer"])
        self.assertNotIn("无法转述", b["answer"])

    def test_mixed_turn_summary_keeps_sources_and_demotes_draft(self):
        from tests.test_u3_01_default_entry import _parent_model_for

        type(self)._model = _parent_model_for([("commerce_analysis_agent", "x"), ("web_research_agent", "y")])
        try:
            # 让父模型合成文本含错误草稿（脚本模型最后一条消息）
            self._model.script[-1] = "报表未包含数字，无法转述；见 output/conversations/a/report.json"
            o = self.rt.ask(
                "2017年11月配送超时情况；另外补充同期巴西物流行业背景。", thread_id="mx-" + uuid.uuid4().hex
            )
        finally:
            type(self)._model = None
        self.assertIn(o["context"]["action"], ("mixed", "commerce"))
        self.assertEqual(o["state"], "succeeded")
        self.assertEqual(o["guard"]["status"], "published", o["guard"].get("unavailable"))
        self.assertIn("0.1240", o["answer"])
        for bad in ("无法转述", "未包含", "output/conversations"):
            self.assertNotIn(bad, o["answer"])
        self.assertIn(o["sources"][0]["url"], o["answer"])  # 真实来源 URL 保留
        # U3-03 候选2：混合问题必须回答研究子问题（可读事实段，非仅原始字段）
        self.assertIn("【背景与研究事实", o["answer"])
        # U3-03 候选3：总标题/引导中性（不统称已核/同期）
        from evaluation.unified.u3_03_real_e2e import headings_are_neutral

        self.assertTrue(headings_are_neutral(o["answer"]), o["answer"][:600])
        self.assertNotIn("仅作同期背景", o["answer"])
        self.assertNotIn("研究子层已核来源", o["answer"])
        self.assertIn("网页《", o["answer"])
        self.assertIn("发布日期 2018-07-13", o["answer"])  # 测试桩 web 来源自带日期
        self.assertIn("不作因果结论", o["answer"])
        self.assertEqual(o["research_facts"]["sources_shown"], 1)
        self.assertIn("model_narrative_draft", o)
        self.assertIn("不作因果结论", o["answer"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
