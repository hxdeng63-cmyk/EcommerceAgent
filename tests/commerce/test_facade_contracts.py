# -*- coding: utf-8 -*-
"""M5-02 facade 离线单测：契约规则正反例/忽略参数风险/fingerprint/取消与观察者/审计失败不出成功报告。

零 DB/LLM/网络（DB 面 stub 注入）；真实数字链路由 CLI 实跑另证。
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import commerce_contracts as cc  # noqa: E402
import commerce_facade as cf  # noqa: E402
from commerce_contracts import CommerceRefused  # noqa: E402


def _ep():
    return dict(cc.EVIDENCE_POLICY)


def _plan(**kw):
    d = {"contract": "commerce_m5/query_plan@1", "plan_id": "qp_000000000000",
          "chain": "logistics_bad_review", "intent": "logistics_late_vs_on_time_bad_review",
          "question_raw": "分析 SP 州 2018-07 延迟 vs 准时差评率并给评论证据",
          "status": "ready",
          "params": {"months": ["2018-07"], "states": ["SP"],
                      "metrics_logistics": ["bad_review_rate_m16_d04", "rated_orders"],
                      "compare": {"group_a": {"logistics": "late"},
                                    "group_b": {"logistics": "on_time"}},
                      "needs_reviews": True,
                      "window": {"start": "2018-07-01", "end_exclusive": "2018-08-01"}},
          "evidence_policy": _ep()}
    d["params"].update(kw.pop("params", {}) or {})
    d.update(kw)
    return d


class TestValidateReadyLogistics(unittest.TestCase):
    def test_valid_ready_passes(self):
        out = cc.validate_query_plan(_plan())
        self.assertEqual(out["status"], "ready")

    def test_ignore_states_param_rejected_monthly(self):
        """monthly 链用户带 states → 显式拒绝（不静默全量冒充过滤结果）。"""
        p = {"contract": "commerce_m5/query_plan@1", "plan_id": "qp_000000000000",
              "chain": "monthly_ops", "intent": "month_pair_compare",
              "question_raw": "比较 2018-06 与 2018-07，只要 SP 州",
              "status": "ready",
              "params": {"d07_question_key": "compare_2018_06_07", "states": ["SP"]},
              "evidence_policy": _ep()}
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p)
        self.assertEqual(ctx.exception.code, "CHAIN_PARAM_MISMATCH")

    def test_monthly_key_intent_mismatch_refused(self):
        km = cc.key_intent_map()
        wrong_intent = next(v for k, v in km.items() if v != km["compare_2018_06_07"])
        key2 = next(k for k, v in km.items() if v == wrong_intent)
        p = {"contract": "commerce_m5/query_plan@1", "plan_id": "qp_000000000000",
              "chain": "monthly_ops", "intent": km["compare_2018_06_07"],
              "question_raw": "q", "status": "ready",
              "params": {"d07_question_key": key2}, "evidence_policy": _ep()}
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p, key_map=km)
        self.assertEqual(ctx.exception.code, "KEY_INTENT_MISMATCH")

    def test_logistics_months_two_refused_single_month_semantics(self):
        p = _plan(params={"months": ["2018-06", "2018-07"]})
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p)
        self.assertEqual(ctx.exception.code, "COHORT_MONTHS_ARRAY_UNSUPPORTED")


    def test_ready_needs_reviews_missing_refused(self):
        p = _plan()
        p['params'].pop('needs_reviews')
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p)
        self.assertEqual(ctx.exception.code, 'NEEDS_REVIEWS_REQUIRED')

    def test_ready_needs_reviews_false_refused(self):
        p = _plan(params={'needs_reviews': False})
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p)
        self.assertEqual(ctx.exception.code, 'NEEDS_REVIEWS_REQUIRED')

    def test_stats_only_not_legal_ready_logistics(self):
        p = _plan(params={'needs_reviews': False})
        with self.assertRaises(CommerceRefused):
            cc.validate_query_plan(p)

    def _plan_m(self):
        return {'contract': 'commerce_m5/query_plan@1', 'plan_id': 'qp_000000000000',
                 'chain': 'monthly_ops', 'intent': 'month_pair_compare',
                 'question_raw': '比较 2018 年 6 月与 7 月销售额和品类贡献', 'status': 'ready',
                 'params': {'d07_question_key': 'compare_2018_06_07'},
                 'evidence_policy': _ep()}

    def test_monthly_metrics_subset_allowed(self):
        p = self._plan_m()
        p['params']['metrics_monthly'] = ['revenue_month', 'category_share']
        out = cc.validate_query_plan(p)
        self.assertEqual(out['status'], 'ready')

    def test_monthly_metrics_revenue_only_allowed(self):
        p = self._plan_m()
        p['params']['metrics_monthly'] = ['revenue_month']
        out = cc.validate_query_plan(p)
        self.assertEqual(out['status'], 'ready')

    def test_monthly_overview_orders_aov_allowed(self):
        km = cc.key_intent_map()
        key = next(k for k, v in km.items() if v == 'month_overview')
        p = self._plan_m()
        p['intent'] = 'month_overview'
        p['params'] = {'d07_question_key': key,
                        'metrics_monthly': ['orders_month', 'aov_month']}
        out = cc.validate_query_plan(p, key_map=km)
        self.assertEqual(out['status'], 'ready')

    def test_monthly_metrics_unknown_alias_refused(self):
        p = self._plan_m()
        p['params']['metrics_monthly'] = ['profit_margin']
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p)
        self.assertIn(ctx.exception.code, ('SCHEMA_CONFORMANCE', 'BAD_METRICS_MONTHLY'))

    def test_monthly_metrics_internal_id_refused(self):
        p = self._plan_m()
        p['params']['metrics_monthly'] = ['m01_monthly_goods_revenue_delivered_brl']
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p)
        self.assertIn(ctx.exception.code, ('SCHEMA_CONFORMANCE', 'BAD_METRICS_MONTHLY'))

    def test_monthly_category_top_orders_refused(self):
        km = cc.key_intent_map()
        key = next(k for k, v in km.items() if v == 'category_top')
        p = self._plan_m()
        p['intent'] = 'category_top'
        p['params'] = {'d07_question_key': key, 'metrics_monthly': ['orders_month']}
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p, key_map=km)
        self.assertEqual(ctx.exception.code, 'METRIC_NOT_AVAILABLE')

    def test_window_wired_into_spec(self):
        p = _plan(params={'window': {'start': '2018-07-01', 'end_exclusive': '2018-08-01'}})
        out = cc.validate_query_plan(p)
        self.assertEqual(out['status'], 'ready')
        # 直接经 facade spec 接线校验
        plan_ready = out
        spec2 = cf.logistics_spec(plan_ready)
        self.assertEqual(spec2.window_start, '2018-07-01')
        self.assertEqual(spec2.window_end, '2018-08-01')
        clauses = spec2.business_clauses()
        self.assertTrue(any('purchase_ts >= ' + chr(39) + '2018-07-01' in cl for cl in clauses))
        self.assertTrue(any('purchase_ts < ' + chr(39) + '2018-08-01' in cl for cl in clauses))

    def test_normalized_plan_no_unexecuted_filter_keys(self):
        p = _plan()
        out = cc.validate_query_plan(p)
        applied = cf.report_filters(out)
        self.assertEqual(applied['applied']['window']['start'], '2018-07-01')
        self.assertEqual(applied['rejected'], [])

    def test_metrics_logistics_unknown_refused(self):
        p = _plan(params={"metrics_logistics": ["profit_margin"]})
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p)
        self.assertIn(ctx.exception.code, ("SCHEMA_CONFORMANCE", "BAD_METRICS_LOGISTICS"))

    def test_window_half_open_refused(self):
        p = _plan(params={"window": {"start": "2018-07-01", "end_exclusive": "2018-07-01"}})
        with self.assertRaises(CommerceRefused):
            cc.validate_query_plan(p)

    def test_key_and_months_mutex(self):
        p = _plan(params={"d07_question_key": "compare_2018_06_07"})
        p["chain"] = "monthly_ops"
        p["intent"] = "month_pair_compare"
        p["params"]["months"] = ["2018-06"]
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p)
        self.assertEqual(ctx.exception.code, "CONFLICT_KEY_AND_MONTHS")

    def test_clarify_cross_chain_intent_refused(self):
        p = _plan(status="clarify", intent="month_pair_compare",
                   clarifications=[{"code": "MISSING_MONTH", "message": "m"}])
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p)
        self.assertEqual(ctx.exception.code, "CHAIN_INTENT_MISMATCH")

    def test_unsupported_requires_reason(self):
        p = _plan(status="unsupported", intent="unsupported")
        p["params"] = {}
        with self.assertRaises(CommerceRefused) as ctx:
            cc.validate_query_plan(p)
        self.assertEqual(ctx.exception.code, "UNSUPPORTED_REQUIRES_REASON")


class TestFingerprintIdempotency(unittest.TestCase):
    def test_same_semantics_same_fingerprint(self):
        a = _plan(); a["plan_id"] = "qp_aaaaaaaaaaaa"
        b = _plan(); b["plan_id"] = "qp_bbbbbbbbbbbb"
        na = cc.validate_query_plan(a)
        nb = cc.validate_query_plan(b)
        self.assertEqual(cc.plan_fingerprint(na), cc.plan_fingerprint(nb))

    def test_different_params_different_fingerprint(self):
        a = cc.validate_query_plan(_plan())
        b = cc.validate_query_plan(_plan(params={"states": ["RJ"]}))
        self.assertNotEqual(cc.plan_fingerprint(a), cc.plan_fingerprint(b))


def _stub_runtime():
    corpus = {"records": {}, "rows": {}, "source_data_version": "dv", "sanitized_version": "sv"}
    retriever = SimpleNamespace(mapping_state={"mapping": {}, "index_version": "iv",
                                                "dataset_id": "ds", "corpus_version": "cv",
                                                "active": True},
                                 search=lambda *a, **k: {"request_sent": False,
                                                          "chunks": [], "coverage": {},
                                                          "reason": "候选为空或候选均未索引——本地短路"})
    return SimpleNamespace(analyzer=None, retriever=retriever, corpus=corpus,
                            key_map=cc.key_intent_map(), kb_state={"kb_version": "kb1"})


class TestFacadeStepsOffline(unittest.TestCase):
    def _stats_step(self):
        cohort = {"m16_late": {"rated": 35, "bad": 14, "rate_raw": 0.4, "rate_4dp": "0.4000",
                                 "exploratory_low_n": False},
                   "m16_on_time": {"rated": 145, "bad": 16, "rate_raw": 0.1103,
                                     "rate_4dp": "0.1103", "exploratory_low_n": False},
                   "late_unrated": 5, "on_time_unrated": 15,
                   "late_minus_on_time_percentage_points": "28.9655",
                   "exploratory_groups": [], "empty_cohort": False,
                   "late_orders_full": 40, "on_time_orders_full": 160,
                   "sql": "SELECT 1"}
        counts = {"counts": {"candidate_reviews_total": 10,
                              "loaded_sanitized_nonempty": 3,
                              "candidate_reviews_indexed": 2},
                   "coverage_indexed_over_total_raw": "2/10",
                   "full_source_nonempty_count": None,
                   "counting_note": "stub"}
        return cf.StepResult(step="sql", ok=True, payload={"cohort": cohort, "counts": counts})

    def test_observer_events_and_cancel(self):
        events: list[dict] = []
        ctx = cf.FacadeContext("ct_x", {}, observer=events.append,
                                 cancel_check=lambda: len(events) >= 1)
        ctx.emit("lifecycle", "task_created")
        with self.assertRaises(cf.CommerceCancelled):
            ctx.checkpoint("sql")
        self.assertEqual(len(events), 2)
        self.assertEqual(events[-1]["type"], "task_cancelled")

    def test_analysis_math_and_units(self):
        st = self._stats_step()
        an = cf.logistics_analysis(st)
        self.assertAlmostEqual(an.payload["late"]["rate_raw"], 0.4)
        self.assertEqual(an.payload["unrated"], {"late": 5, "on_time": 15})
        self.assertEqual(an.payload["percentage_points_late_minus_on_time"], "28.9655")

    def test_report_needs_reviews_without_citations_is_partial(self):
        st = self._stats_step()
        an = cf.logistics_analysis(st)
        steps = {"stats": st, "analysis": an}
        plan = _plan()
        runtime = _stub_runtime()
        rep = cf.build_logistics_report("ct_x", plan, steps, runtime,
                                         {"kb_version": "kb1", "corpus_version": "c",
                                           "index_version": "i"}, citations=[])
        self.assertEqual(rep.status, "partial_with_limitations")
        joined = json.dumps(rep.to_dict(), ensure_ascii=False)
        self.assertIn("未取得评论证据", joined)

    def test_report_with_citations_complete_verified(self):
        st = self._stats_step()
        an = cf.logistics_analysis(st)
        steps = {"stats": st, "analysis": an}
        plan = _plan()
        runtime = _stub_runtime()
        cit = {"review_key": "rk_x", "order_id": "o", "doc_id": "d", "chunk_id": "c",
                "content_sha256": "0" * 64, "text_pt": "texto", "similarity": 0.5}
        rep = cf.build_logistics_report("ct_x", plan, steps, runtime,
                                         {"kb_version": "kb1", "corpus_version": "c",
                                           "index_version": "i"}, citations=[cit])
        self.assertEqual(rep.status, "complete_verified")
        charts = __import__("commerce_reports").build_charts(rep)
        self.assertTrue(charts)
        md = __import__("commerce_reports").render_markdown(rep, charts)
        self.assertIn("texto", md)  # PT 原文原样

    def test_stepresult_serializable(self):
        st = self._stats_step()
        s = json.dumps(st.to_dict(), ensure_ascii=False)
        self.assertIn("cohort", s)


class TestNoFrozenRouterImports(unittest.TestCase):
    def test_facade_source_has_no_frozen_entrypoints(self):
        import ast as _ast
        tree = _ast.parse(Path(cf.__file__).read_text(encoding="utf-8"))
        names = set()
        for node in _ast.walk(tree):
            if isinstance(node, _ast.ImportFrom):
                names.update(a.name for a in node.names)
            elif isinstance(node, _ast.Import):
                names.update(a.name.split('.')[0] for a in node.names)
            elif isinstance(node, _ast.Call) and isinstance(node.func, _ast.Name):
                names.add(node.func.id)
        for bad in ('load_frozen_cases', 'run_case', 'run_boundaries', 'run_report'):
            self.assertNotIn(bad, names)


class TestSchemaGateVariants(unittest.TestCase):
    """12 类结构变体逐条拒绝 + 与 00 validator 判定一致（B03）。"""
    def _base(self, **kw):
        d = json.loads(json.dumps(_plan()))
        params = kw.pop('params', None)
        if params is not None:
            d['params'].update(params)
        d.update(kw)
        return d

    def _neg(self, plan):
        with self.assertRaises(cc.CommerceRefused) as ctx:
            cc.validate_query_plan(plan)
        self.assertEqual(ctx.exception.code, 'SCHEMA_CONFORMANCE')
        # 与 00 validator 判定一致
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'v00', REPO / 'docs/implementation/M5-00/tools/validate_contracts.py')
        v00 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(v00)
        qp = json.loads((REPO / 'config/contracts/commerce_m5/query_plan.contract.json')
                          .read_text(encoding='utf-8'))
        errs = []
        v00._check(plan, qp, 'plan', errs)
        self.assertTrue(errs)

    def test_v01_compare_group_extra_key(self):
        p = self._base(); p['params']['compare']['group_a']['score_band'] = [1, 2]
        self._neg(p)

    def test_v01b_compare_extra_group(self):
        p = self._base(); p['params']['compare']['group_c'] = {}
        self._neg(p)

    def test_v02_window_extra_key(self):
        p = self._base(); p['params']['window']['inclusive'] = True
        self._neg(p)

    def test_v03_clarification_extra_key(self):
        p = self._base(status='clarify', intent='logistics_late_vs_on_time_bad_review')
        p['params'] = {}
        p['clarifications'] = [{'code': 'MISSING_MONTH', 'message': 'm', 'hint': 'h'}]
        self._neg(p)

    def test_v04_clarification_code_not_enum(self):
        p = self._base(status='clarify', intent='logistics_late_vs_on_time_bad_review')
        p['params'] = {}
        p['clarifications'] = [{'code': 'NOT_A_CODE', 'message': 'm'}]
        self._neg(p)

    def test_v05_evidence_policy_const_wrong(self):
        p = self._base()
        p['evidence_policy'] = dict(p['evidence_policy']); p['evidence_policy']['statistics_cohort'] = 'wrong'
        self._neg(p)

    def test_v06_evidence_policy_extra_key(self):
        p = self._base()
        p['evidence_policy'] = dict(p['evidence_policy']); p['evidence_policy']['extra'] = 1
        self._neg(p)

    def test_v07_needs_reviews_string(self):
        p = self._base(); p['params']['needs_reviews'] = 'true'
        self._neg(p)

    def test_v08_params_null(self):
        p = self._base(); p['params'] = None
        self._neg(p)

    def test_v09_question_raw_576_chars(self):
        p = self._base(); p['question_raw'] = 'x' * 576
        self._neg(p)

    def test_v10_top_level_unknown_field(self):
        p = self._base(); p['debug_trace'] = True
        self._neg(p)

    def test_v11_plan_id_bad_format(self):
        p = self._base(); p['plan_id'] = 'qp_ZZZZ'
        self._neg(p)

    def test_v12_rejected_reason_not_enum(self):
        p = self._base(status='unsupported', intent='unsupported', rejected_reason='WHY_NOT')
        p['params'] = {}
        self._neg(p)

    def test_x1_question_raw_non_string(self):
        p = self._base(); p['question_raw'] = 123
        self._neg(p)


def _v00_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'v00_invariants', REPO / 'docs/implementation/M5-00/tools/validate_contracts.py')
    v00 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v00)
    return v00


def _v00_full_check(plan) -> list:
    """00 已批验证器全量复核（schema + x-if-then + 链-意图 + 跨字段）。"""
    v00 = _v00_module()
    qp = json.loads((REPO / 'config/contracts/commerce_m5/query_plan.contract.json')
                      .read_text(encoding='utf-8'))
    errs: list = []
    v00._check(plan, qp, '$', errs)
    v00.check_x_if_then(plan, qp.get('x-if-then', []), errs, '$: ')
    v00.check_chain_intent(plan, errs, '$: ')
    v00.check_cross_field(plan, cc.key_intent_map(), errs, '$: ')
    return errs


def _00_example(name):
    p = (REPO / 'config/contracts/commerce_m5/examples'
          / ('query_plan.%s.example.json' % name))
    return json.loads(p.read_text(encoding='utf-8'))


class TestNormalizedPlanInvariants(unittest.TestCase):
    """B6 双不变量：normalize(valid) 过 00 已批验证器；normalize(normalize(valid))
    成功且业务字段等价（回灌自洽）。00 monthly_compare 原样例必须双次接受。"""

    def _biz_fields(self, plan):
        return {k: plan.get(k) for k in ('contract', 'plan_id', 'chain', 'intent',
                                          'question_raw', 'status', 'params',
                                          'evidence_policy')}

    def test_b6_i1_monthly_compare_official_normalized_legal(self):
        """不变量1：00 官方 monthly_compare 原样例 normalize 后过 00 验证器（含 metrics 字段）。"""
        src = _00_example('monthly_compare')
        km = cc.key_intent_map()
        norm = cc.validate_query_plan(json.loads(json.dumps(src)), key_map=km)
        self.assertNotIn('metrics_monthly_resolved', norm['params'])  # 不再注入
        errs = _v00_full_check(norm)
        self.assertEqual(errs, [])

    def test_b6_i2_monthly_compare_official_reingest_equivalent(self):
        """不变量2：normalize(normalize(原样例)) 成功且业务字段等价；输入不被改写。"""
        src = _00_example('monthly_compare')
        before = json.loads(json.dumps(src))
        km = cc.key_intent_map()
        n1 = cc.validate_query_plan(src, key_map=km)
        n2 = cc.validate_query_plan(n1, key_map=km)
        self.assertEqual(self._biz_fields(n1), self._biz_fields(n2))
        self.assertEqual(src, before)  # 输入零改写

    def test_b6_i1_alias_revenue_only_normalized_legal(self):
        """合法 alias 子集（revenue-only）：normalize 合法 + 回灌自洽。"""
        src = _00_example('monthly_compare')
        src['params']['metrics_monthly'] = ['revenue_month']
        km = cc.key_intent_map()
        n1 = cc.validate_query_plan(src, key_map=km)
        self.assertEqual(_v00_full_check(n1), [])
        n2 = cc.validate_query_plan(n1, key_map=km)
        self.assertEqual(self._biz_fields(n1), self._biz_fields(n2))

    def test_b6_i1_alias_pair_normalized_legal(self):
        """00 原样例 alias 对（revenue+category_share）：normalize 合法 + 回灌自洽。"""
        src = _00_example('monthly_compare')  # 原样例本身即 revenue_month+category_share
        km = cc.key_intent_map()
        n1 = cc.validate_query_plan(json.loads(json.dumps(src)), key_map=km)
        self.assertEqual(_v00_full_check(n1), [])
        n2 = cc.validate_query_plan(n1, key_map=km)
        self.assertEqual(self._biz_fields(n1), self._biz_fields(n2))

    def test_b6_logistics_official_normalized_legal_reingest(self):
        """logistics 官方样例（needs_reviews=true）：normalize 合法 + 回灌自洽。"""
        src = _00_example('logistics_compare')
        km = cc.key_intent_map()
        n1 = cc.validate_query_plan(json.loads(json.dumps(src)), key_map=km)
        self.assertEqual(_v00_full_check(n1), [])
        n2 = cc.validate_query_plan(n1, key_map=km)
        self.assertEqual(self._biz_fields(n1), self._biz_fields(n2))

    def test_b6_resolved_mapping_matches_report_triple(self):
        """同一可信映射：validate 拒绝面与 facade 报告三列解析结果一致。"""
        src = _00_example('monthly_compare')
        src['params']['metrics_monthly'] = ['revenue_month', 'category_share']
        km = cc.key_intent_map()
        norm = cc.validate_query_plan(src, key_map=km)
        mapped = cc.resolve_monthly_metrics(norm['params']['metrics_monthly'],
                                             norm['intent'])
        self.assertEqual(set(mapped.values()),
                          {'m01_monthly_goods_revenue_delivered_brl',
                            'm11_category_sales_contribution'})
        self.assertTrue(set(mapped.values()) <= set(
            __import__('monthly_analysis').METRIC_BY_INTENT[norm['intent']]))


if __name__ == "__main__":
    unittest.main()


