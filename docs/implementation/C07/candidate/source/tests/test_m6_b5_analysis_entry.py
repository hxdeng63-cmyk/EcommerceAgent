# -*- coding: utf-8 -*-
"""M6-B5（候选）离线测试：八分析工具接统一对话（analysis_surface_v1）。

范围与约束（对应 task.txt / m00001）：
- 被测对象仅候选镜像七文件 + 候选新增模块（analysis_surface_entry / unified_analysis_projection /
  unified_analysis_fact_guard）；断言其 __file__ 来自 candidate/source；root 其他依赖只读复用。
- 禁止真实模型/HTTP/DB/RAGFlow/provider/私有配置/留出题/子代理/服务：网络与 DB 工厂默认全部拒绝；
  八工具经 fns["analysis_run_tool"] 注入 fake（记录路由与参数，返回构造 envelope）。
- 不读取任何 holdout 题面；问句为本轮新开发。

运行：python <candidate>/source/tests/test_m6_b5_analysis_entry.py -v
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.abc
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent            # <candidate>/source/tests
SRC = HERE.parent                                  # <candidate>/source
CAND = SRC.parent                                  # <candidate>
ROOT = CAND.parents[2]                             # 项目根（只读复用）
BASELINE = json.loads((CAND / "root_source_baseline.json").read_text(encoding="utf-8"))

# ---------------------------------------------------------------------------
# 导入覆盖层：候选七镜像 + 新增模块按模块名钉死到候选文件（root 模块导入时会把 ROOT/services
# 插到 sys.path[0]，仅靠 sys.path 顺序会被截胡 → 用 meta_path finder 按名精确解析）；
# 其余依赖（agent.commerce.*、analysis_surface、sql_guard…）只读复用 root。
# ---------------------------------------------------------------------------
for _p in (str(ROOT), str(ROOT / "services")):
    while _p in sys.path:
        sys.path.remove(_p)
sys.path[:0] = [str(SRC / "services"), str(SRC), str(ROOT / "services"), str(ROOT)]

_CAND_FILES = {
    "agent.unified.context": SRC / "agent" / "unified" / "context.py",
    "agent.unified.specialists": SRC / "agent" / "unified" / "specialists.py",
    "commerce_metric_entry": SRC / "services" / "commerce_metric_entry.py",
    "unified_commerce_adapter": SRC / "services" / "unified_commerce_adapter.py",
    "unified_runtime": SRC / "services" / "unified_runtime.py",
    "unified_fact_guard": SRC / "services" / "unified_fact_guard.py",
    "unified_response": SRC / "services" / "unified_response.py",
    "analysis_surface_entry": SRC / "services" / "analysis_surface_entry.py",
    # M6-B5 candidate3（B5-DEPENDENCY-01）：组合入口为新模块；生产 commerce_metric_entry 已恢复原字节
    "commerce_analysis_entry": SRC / "services" / "commerce_analysis_entry.py",
    "unified_analysis_projection": SRC / "services" / "unified_analysis_projection.py",
    "unified_analysis_fact_guard": SRC / "services" / "unified_analysis_fact_guard.py",
}


class _CandidateFinder(importlib.abc.MetaPathFinder):
    """按完整模块名把候选文件钉为唯一来源（父包 agent.unified 仍取 root 常规包）。"""

    def find_spec(self, name, path=None, target=None):   # noqa: D401
        f = _CAND_FILES.get(name)
        return importlib.util.spec_from_file_location(name, f) if f is not None else None


sys.meta_path.insert(0, _CandidateFinder())

import agent.unified as _au  # noqa: E402  (root 常规包；__init__ 只导入 contract)
import agent.unified.context as UCTX          # noqa: E402
import agent.unified.specialists as USPEC     # noqa: E402
import unified_fact_guard as UFG              # noqa: E402
import unified_response as URESP              # noqa: E402
import unified_analysis_projection as UAP     # noqa: E402
import unified_analysis_fact_guard as UAFG    # noqa: E402
import analysis_surface_entry as ASE          # noqa: E402
import commerce_metric_entry as CME           # noqa: E402
import commerce_analysis_entry as CAE          # noqa: E402  (candidate3 组合入口)
import unified_commerce_adapter as UCA        # noqa: E402
import unified_runtime as URT                 # noqa: E402
import analysis_surface as AS                 # noqa: E402  (root，只读复用；不可改)
import agent.commerce.metric_contracts as MC  # noqa: E402  (root)

CANDIDATE_MODULES = {
    "agent.unified.context": UCTX, "agent.unified.specialists": USPEC,
    "unified_fact_guard": UFG, "unified_response": URESP,
    "unified_analysis_projection": UAP, "unified_analysis_fact_guard": UAFG,
    "analysis_surface_entry": ASE, "commerce_metric_entry": CME,
    "commerce_analysis_entry": CAE,
    "unified_commerce_adapter": UCA, "unified_runtime": URT,
}
ROOT_MODULES = {"analysis_surface": AS, "agent.commerce.metric_contracts": MC,
                "agent.commerce.graph": importlib.import_module("agent.commerce.graph"),
                "agent.unified.conversation": importlib.import_module("agent.unified.conversation"),
                "agent.unified.contract": importlib.import_module("agent.unified.contract"),
                "unified_metric_projection": importlib.import_module("unified_metric_projection"),
                "unified_metric_fact_guard": importlib.import_module("unified_metric_fact_guard")}
TOOLS = list(AS.TOOLS)
PARENT = AS._verified_parent()          # 零 DB：父身份（manifest/registry 文件见证）
DEPENDENCY = AS._dependency_witnesses()  # 零 DB：依赖见证 sha
CUTOFF = "order_delivered_customer_date < as_of 00:00:00 (actual TIMESTAMP, half-open)"


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _file_sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# fakes（网络/DB 默认全部拒绝）
# ---------------------------------------------------------------------------
class RefusingConnectionFactory:
    """连接工厂占位：任何调用即失败（证明工具步未触碰真实 DB）。"""
    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise AssertionError("real connection factory must not be called in offline tests")

    def public_status(self):
        return {"available": False, "error": "OFFLINE_TEST"}


def prod_window(tool: str, P: dict) -> dict:
    """按已签 run_tool 的窗口键重建（独立于 window_request，交叉核对窗口语义）。"""
    as_of = P["as_of"]
    w = {"end_exclusive": as_of, "right_open": True, "cutoff_convention": CUTOFF}
    if tool in ("rfm_segment", "abc_product", "abc_category", "abc_seller", "logistics_compare"):
        w["requested_start"] = P["start"]
        w["effective_start"] = P["start"]
    if tool == "customer_cohort_retention":
        w.update(cohort_start=P["cohort_start"], cohort_end=P["cohort_end"],
                 max_relative_month=P["max_relative_month"], activity=P["activity"])
    if tool == "anomaly_scan":
        w.update(requested_start=P["start"], effective_start=P["start"], target_month=P["target_month"],
                 baseline_months_requested=P["baseline_months"], metric=P["metric"], k=P["k"])
    if tool == "sales_decomp":
        w["period_a"] = {"start": P["start_a"], "end_exclusive": P["end_a"]}
        w["period_b"] = {"start": P["start_b"], "end_exclusive": P["end_b"]}
    return w


def fake_env(tool: str, P: dict, status: str = "ok") -> dict:
    """构造与已签 run_tool 输出键一致的 envelope（数值为测试常量，不是真实 DW）。"""
    full = AS.validate_params(tool, dict(P))
    sql_text = f"SELECT /* offline_fake */ '{tool}' AS tool, '{full['as_of']}' AS as_of"
    sql = [{"stmt": f"{tool}_main", "sql": sql_text, "sql_sha256": _sha(sql_text),
            "guard": {"statement_type": "SELECT", "referenced_views": ["offline_fake"], "cte_names": []},
            "rows": [], "rows_sha256": _sha("[]")}]
    env = {"contract": AS.CONTRACT, "surface_version": AS.SURFACE_VERSION,
           "rule_version": AS.RULE_VERSION_BY_TOOL.get(tool, AS.RULE_VERSION), "tool": tool,
           "stage": "M6-B2" if tool in AS.B2_TOOLS else "M6-B1", "producer_session": "offline-test-session",
           "status": status, "refusal": None, "default_integration": False, "default_activation": False,
           "sql_executed": [s["stmt"] for s in sql], "connection_opened": False,
           "provenance": {"connection_factory_injected": False, "provenance_source": "OFFLINE_FAKE:not_a_DW_result",
                          **{k: PARENT.get(k) for k in ("parent_db", "parent_data_version", "parent_manifest_sha256",
                                                        "fact_binding_sha256", "parent_access")},
                          "dependency_sha256": dict(DEPENDENCY), "plan_sha256": CME.PLAN_SHA256,
                          "sql": sql, "template": {"path": f"services/sql/analysis_{tool}.sql", "sha256": "f" * 64}},
           "data_provenance": "OFFLINE_FAKE:not_a_DW_result", "params": full, "as_of": full["as_of"],
           "as_of_ts": full["as_of"] + " 00:00:00", "window": prod_window(tool, full)}
    if tool == "rfm_segment":
        env.update(populations={"population_count": 120, "n_orders_population": 400, "n_delivered_window": 300,
                                "n_orders_with_items_window": 300, "n_orders_missing_customer_window": 0,
                                "n_zero_amount_customers": 0},
                   amounts={"amount_sum_population": "20000.00", "amount_window": "12345.67"},
                   tiers={"R": {"tier_ranges": [[0, 30], [31, 60], [61, 999]]}, "F": {"tier_ranges": []}, "M": {"tier_ranges": []}},
                   tier_counts={"R": {"1": 40, "2": 40, "3": 40}, "F": {"1": 40, "2": 40, "3": 40}, "M": {"1": 40, "2": 40, "3": 40}},
                   tier_rule="tertiles_3", conservation={"ok": True}, global_anchor_check={"compared": False},
                   verification=[{"name": "amount_conservation", "ok": True}], source_facts={"rfm_grain": "order_item"},
                   rows=[{"customer": "c1", "R_days": 5, "F_orders": 9, "M_amount": "900.00", "R_tier": 1, "F_tier": 3, "M_tier": 3,
                          "segment": "R1F3M3"}])
    elif tool in ("abc_product", "abc_category", "abc_seller"):
        key = {"abc_product": "product", "abc_category": "category", "abc_seller": "seller"}[tool]
        env.update(key_name=key, amount_name="amount", unknown_sentinel="(unknown)",
                   populations={"n_keys": 10, "n_orders_window": 300, "n_orders_unknown_key": 0, "n_zero_amount_keys": 0},
                   amounts={"total_all_keys": "999.00", "total": "999.00", "amount_window_control": "999.00"},
                   tier_sums={"A": "500.00", "B": "300.00", "C": "199.00"}, tier_counts={"A": 1, "B": 2, "C": 7},
                   tier_shares={"A": 0.50, "B": 0.30, "C": 0.20}, thresholds=[80, 95], tier_rule="cum80_95",
                   conservation={"ok": True}, global_anchor_check={"compared": False},
                   verification=[{"name": "amount_conservation", "ok": True}], source_facts={"abc_control": "ok"},
                   rows=[{"key": f"{key}-1", "amount": "500.00", "cum_before": "0.00", "cum_after": "500.00",
                          "cum_share_before": 0.0, "cum_share_after": 0.50, "tier": "A"}])
    elif tool == "customer_cohort_retention":
        env.update(populations={"n_customers_full_history": 120, "n_cohorts_full_history": 8, "n_cohorts_in_window": 2,
                                "n_customers_in_window": 90, "n_orders_observable": 300},
                   conservation={"sum_cohort_sizes": 90, "n_customers_full_history": 120, "ok": True},
                   activity="cumulative_repeat", definitions={"month_zero": "cohort month", "right_censoring": "as_of"},
                   verification=[{"name": "population_conservation", "ok": True}], source_facts={"cohort_grain": "customer"},
                   rows=[{"cohort_month": full["cohort_start"][:7], "cohort_size": 50, "observable_upto_k": 7,
                          "cells": [{"k": 0, "monthly_active": 20, "cumulative_repeat": 50, "ratio_monthly_active": 0.40,
                                     "ratio_cumulative_repeat": 1.00, "observable": True, "ratio": 1.00},
                                    {"k": 1, "monthly_active": 10, "cumulative_repeat": 15, "ratio_monthly_active": 0.20,
                                     "ratio_cumulative_repeat": 0.30, "observable": True, "ratio": 0.30},
                                    {"k": 2, "monthly_active": None, "cumulative_repeat": None, "ratio_monthly_active": None,
                                     "ratio_cumulative_repeat": None, "observable": False, "ratio": None}]},
                         {"cohort_month": f"{int(full['cohort_start'][:4])}-{int(full['cohort_start'][5:7]) + 1:02d}",
                          "cohort_size": 40, "observable_upto_k": 6, "cells": [
                              {"k": 0, "monthly_active": 16, "cumulative_repeat": 40, "ratio_monthly_active": 0.40,
                               "ratio_cumulative_repeat": 1.00, "observable": True, "ratio": 1.00}]}])
    elif tool == "logistics_compare":
        env.update(populations={"on_time": {"orders_total": 100, "rated_orders": 90, "unrated_orders": 10},
                                "late": {"orders_total": 20, "rated_orders": 5, "unrated_orders": 15}},
                   groups={"on_time": {"numerator": 2, "denominator": 90, "rate": 0.0222, "wilson_lo": 0.0062, "wilson_hi": 0.0786,
                                       "orders_total": 100, "unrated_orders": 10, "bad_rate_pp": 2.22},
                           "late": {"numerator": 3, "denominator": 5, "rate": 0.60, "wilson_lo": 0.2313, "wilson_hi": 0.8824,
                                    "orders_total": 20, "unrated_orders": 15, "bad_rate_pp": 60.00}},
                   bad_rate_difference_pp=57.78, interval={"method": "wilson_score_95", "z": 1.96},
                   low_n_rule={"rule": "low_n_rule_v1", "min_rated": full["low_n"], "exploratory": True, "groups_below_min": ["late"]},
                   causality="observational association only; no causal claim",
                   verification=[{"name": "control_mismatch", "ok": True}], source_facts={"logistics_control": "ok"}, rows=[])
    elif tool == "anomaly_scan":
        env.update(populations={"target_month": full["target_month"], "target_delivered_orders": 10, "months_in_series": 6,
                                "eligible_months": 5, "baseline_months_used": ["2018-01", "2018-02", "2018-03", "2018-04", "2018-05"],
                                "baseline_pool_size": 5},
                   baseline={"requested": full["baseline_months"], "min_required": 3, "used": 5, "available": 5, "unavailable": status == "baseline_unavailable"},
                   rule={"method": "robust_z_mad_v2", "k": full["k"]}, low_sample={"flag": False, "min_target_orders": 30},
                   metrics={"delivered_orders": {"target": 10, "status": status, "anomaly": None if status != "ok" else False,
                                                 "baseline_n_valid": 5 if status == "ok" else 0, "baseline_n_dropped_none": 0,
                                                 "median": "10.0" if status == "ok" else None, "mad": "1.0" if status == "ok" else None,
                                                 "threshold": "2.5" if status == "ok" else None, "lower": "5.0" if status == "ok" else None,
                                                 "upper": "15.0" if status == "ok" else None},
                            "late_rate": {"target": 0.05, "status": status, "anomaly": None if status != "ok" else False,
                                          "baseline_n_valid": 5 if status == "ok" else 0, "baseline_n_dropped_none": 0,
                                          "median": "0.04" if status == "ok" else None, "mad": "0.01" if status == "ok" else None,
                                          "threshold": "0.025" if status == "ok" else None, "lower": "0.0" if status == "ok" else None,
                                          "upper": "0.07" if status == "ok" else None}},
                   anomalies=[], causality="observational association only; no causal claim",
                   verification=[{"name": "control_mismatch", "ok": True}], source_facts={"an_control": "ok"}, rows=[])
    elif tool == "sales_decomp":
        env.update(populations={"n_categories_a": 3, "n_categories_b": 3, "n_keys_union": 4, "orders_a": 10, "orders_b": 12,
                                "item_rows_a": 20, "item_rows_b": 24},
                   amounts={"amount_a": "1000.00", "amount_b": "1100.00", "delta": "100.00"},
                   decomposition={"volume_effect_total": "80.00", "price_effect_total": "20.00", "residual_total": "0.00",
                                  "new_category_effect_total": "0.00", "lost_category_effect_total": "0.00",
                                  "identity": "delta=volume+price+residual+new+lost", "rule": "sequential_volume_price_v1"},
                   conservation={"ok": True}, verification=[{"name": "control_mismatch", "ok": True}],
                   source_facts={"sd_control_a": "ok"}, rows=[])
    return env


class FakeRunTool:
    """fns["analysis_run_tool"]：记录路由与参数；返回构造 envelope（可按工具变异以模拟失败/漂移）。"""
    def __init__(self, mutate=None, status=None):
        self.calls: list[dict] = []
        self.mutate = mutate
        self.status = status or {}

    def __call__(self, tool, *, connection_factory=None, **params):
        self.calls.append({"tool": tool, "params": dict(params), "connection_factory": connection_factory})
        if self.mutate is not None:
            out = self.mutate(tool, params)
            if out is not None:
                return out
        return fake_env(tool, params, status=self.status.get(tool, "ok"))


class FakeModel:
    def identity(self):
        return {"model_name": "offline-fake-owner-model", "provider": "OFFLINE_FAKE"}


class FakeEntryPlanner:
    """planner_factory 注入：含 .model（同一 owner 模型对象）与 .legacy_planner；分析链不得调用旧 planner。"""
    def __init__(self):
        self.model = FakeModel()
        self.legacy_planner = SimpleNamespace(model=self.model)
        self.legacy_calls = 0

    def plan_question(self, q):
        self.legacy_calls += 1
        raise AssertionError("legacy planner must not plan an analysis question")


def refusing_fns(run_tool: FakeRunTool) -> dict:
    fns = ASE.analysis_fns(RefusingConnectionFactory())
    fns["analysis_run_tool"] = run_tool
    return fns


def run_analysis(question: str, task_id: str, out_dir: Path, run_tool: FakeRunTool, *, context=None,
                 cancel_check=None, planner=None) -> dict:
    planner = planner or ASE.AnalysisPlannerRouter(model=FakeModel(), inner=FakeEntryPlanner(), context=context)
    return ASE.analysis_runner(question, task_id, planner=planner, context=context, out_dir=str(out_dir),
                               cancel_check=cancel_check, fns=refusing_fns(run_tool))


def report_path_of(result: dict) -> Path:
    return Path(result["out_dir"]) / "report.json"


# ---------------------------------------------------------------------------
# 测试
# ---------------------------------------------------------------------------
class T00Provenance(unittest.TestCase):
    def test_candidate_modules_from_candidate_root_deps_from_root(self):
        for name, mod in CANDIDATE_MODULES.items():
            f = Path(mod.__file__).resolve()
            self.assertTrue(str(f).startswith(str(SRC)), f"{name} not from candidate: {f}")
            self.assertIn(mod, sys.modules.values())
        for name, mod in ROOT_MODULES.items():
            f = Path(mod.__file__).resolve()
            self.assertTrue(str(f).startswith(str(ROOT)) and not str(f).startswith(str(CAND)),
                            f"{name} must be read-only root dependency: {f}")
        self.assertEqual(Path(AS.__file__).resolve(), (ROOT / "services" / "analysis_surface.py").resolve())

    def test_root_production_files_untouched(self):
        # candidate3 的 root baseline 以 production_source_sha256 记录根生产文件（root 只读维护，
        # 结构与 candidate2 的 files[].source_sha256 不同）；候选 source 树的对应文件由
        # test_m6_b5_clarification_flow.T09Provenance 单独钉死/校验。
        for rel, sha in BASELINE["production_source_sha256"].items():
            self.assertEqual(_file_sha(ROOT / rel), sha, f"root production file changed: {rel}")
        self.assertEqual(_file_sha(ROOT / "services" / "analysis_surface.py"), BASELINE["analysis_surface_sha256"])
        self.assertEqual(AS.__file__, str(ROOT / "services" / "analysis_surface.py"))

    def test_sql_templates_not_modified_and_referenced_from_root(self):
        for tool in TOOLS:
            rel = AS.TEMPLATES[tool]
            rel = rel["rel"] if isinstance(rel, dict) else rel
            p = ROOT / rel
            self.assertTrue(p.is_file(), rel)
            self.assertTrue(str(p.resolve()).startswith(str(ROOT)))   # 模板仍由 root analysis_surface 解析（候选无副本）


class T01Routing(unittest.TestCase):
    """三旧路径 + 20 指标 + 8 工具分流（classify_analysis 与 classify 两层）。"""

    def test_explicit_metric_codes_win_over_analysis(self):
        for i in range(1, 21):
            code = f"M{i:02d}"
            self.assertIsNone(ASE.classify_analysis(f"{code} 2018年6月 口径 rfm_segment"), code)
            self.assertIsNone(ASE.classify_analysis(f"解释 {code} 与 anomaly_scan 的区别"), code)
        reg = importlib.import_module("services.commerce_metric_expansion.registry20").load_registry20()
        codes = sorted(set(re.findall(r"\b(M(?:0[1-9]|1\d|20))\b", json.dumps(reg, ensure_ascii=False)))) or [f"M{i:02d}" for i in range(1, 21)]
        self.assertEqual(len(codes), 20, codes)
        for code in codes:
            self.assertEqual(CME.classify(f"{code} 2018年6月", owner_namespace=None), "metric", code)

    def test_rt03_top10_stays_legacy_unless_explicit_abc(self):
        for q in ("品类贡献前十", "品类贡献 top 10 2018年6月", "按品类看销售额贡献前五", "品类销售贡献排名 2018年6月"):
            self.assertIsNone(ASE.classify_analysis(q), q)
            self.assertIn(CME.classify(q, owner_namespace=None), ("legacy", "metric"))
        cls = ASE.classify_analysis("品类贡献前十 做品类ABC分级 2018-01-01 2018-08-01")
        self.assertEqual((cls["kind"], cls["tool"]), ("tool", "abc_category"))
        amb = ASE.classify_analysis("品类贡献前十 做商品ABC分级")
        self.assertEqual(amb["code"], "ANALYSIS_INTENT_CONFLICT")

    def test_mt04_cohort_union_stays_legacy(self):
        for q in ("跨品类订单去重数", "品类并集订单数 2018年6月", "a+b 品类订单并集 去重"):
            self.assertIsNone(ASE.classify_analysis(q), q)
        self.assertEqual(ASE.classify_analysis("跨品类订单去重 和 留存")["code"], "COHORT_INTENT_REQUIRED")
        cls = ASE.classify_analysis("customer_cohort_retention cohort_start=2018-01-01 cohort_end=2018-03-01 as_of=2018-08-01")
        self.assertEqual(cls["tool"], "customer_cohort_retention")

    def test_ce03_monthly_category_stays_legacy(self):
        for q in ("月度品类分析", "逐月品类经营分析 2018年6月", "按月看各品类商品金额"):
            self.assertIsNone(ASE.classify_analysis(q), q)
        self.assertEqual(ASE.classify_analysis("月度品类分析 做商品ABC分级")["code"], "ANALYSIS_INTENT_CONFLICT")
        self.assertEqual(ASE.classify_analysis("月度品类分析 做 anomaly_scan target_month=2018-06 start=2018-01-01 as_of=2018-08-01")["tool"], "anomaly_scan")
        self.assertEqual(ASE.classify_analysis("月度品类分析 销售额变化量价分解 2018-05 2018-06 as_of=2018-08-01")["tool"], "sales_decomp")

    def test_eight_tools_explicit(self):
        cases = {"rfm_segment": "做 RFM 客户分层 start=2018-01-01 as_of=2018-08-01",
                 "customer_cohort_retention": "customer_cohort_retention cohort_start=2018-01-01 cohort_end=2018-03-01 as_of=2018-08-01",
                 "abc_product": "商品 ABC 分级 2018-01-01 2018-08-01",
                 "abc_category": "品类ABC分级 start=2018-01-01 as_of=2018-08-01",
                 "abc_seller": "卖家 abc 分级 start=2018-01-01 as_of=2018-08-01",
                 "logistics_compare": "logistics_compare 准时与超时订单差评率对比 start=2018-01-01 as_of=2018-08-01",
                 "anomaly_scan": "anomaly_scan 异常扫描 target_month=2018-06 start=2018-01-01 as_of=2018-08-01",
                 "sales_decomp": "sales_decomp 量价分解 2018-05 2018-06 as_of=2018-08-01"}
        for tool, q in cases.items():
            cls = ASE.classify_analysis(q)
            self.assertEqual((cls["kind"], cls["tool"]), ("tool", tool), q)
            # fixture 调整（B5-DEPENDENCY-01）：组合预分类改由 candidate3 新模块 CAE 承担
            # （生产 CME 已恢复原字节、不接受 context 参数；metric/legacy 判定仍零改动委托 CME）
            self.assertEqual(CAE.classify(q, owner_namespace="kb514"), "analysis", q)
            self.assertEqual(CAE.classify(q, owner_namespace="legacy"), "analysis", q)

    def test_ambiguous_or_weak_intent_clarifies(self):
        self.assertEqual(ASE.classify_analysis("rfm 分层 和 商品ABC分级 2018-01-01 2018-08-01")["code"], "AMBIGUOUS_ANALYSIS_INTENT")
        self.assertEqual(ASE.classify_analysis("做 ABC 分级 2018-01-01 2018-08-01")["code"], "ANALYSIS_SCOPE_REQUIRED")
        self.assertEqual(ASE.classify_analysis("看一下留存")["code"], "COHORT_INTENT_REQUIRED")
        self.assertEqual(ASE.classify_analysis("最近有没有异常")["code"], "ANOMALY_INTENT_REQUIRED")

    def test_legacy_hint_with_tool_word_is_not_context_followup(self):
        ctx = {"tool": "rfm_segment", "params": {"start": "2018-01-01", "as_of": "2018-08-01"}}
        self.assertIsNone(ASE.classify_analysis("M04 2018年6月 客单价怎么算", ctx))
        self.assertIsNone(ASE.classify_analysis("2018年6月 经营概况", ctx))


class T02Params(unittest.TestCase):
    def test_build_params_positive_and_sources(self):
        P, S = ASE.build_params("rfm_segment", "rfm_segment start=2018-01-01 as_of=2018-08-01 lookback_days=90")
        self.assertEqual((P["start"], P["as_of"], P["lookback_days"], P["tiers"]), ("2018-01-01", "2018-08-01", 90, "tertiles_3"))
        self.assertEqual(S["lookback_days"], "explicit_kv")
        P2, S2 = ASE.build_params("abc_product", "商品 ABC 分级 2018-01-01 2018-08-01")
        self.assertEqual((P2["start"], P2["as_of"]), ("2018-01-01", "2018-08-01"))
        self.assertEqual(S2["start"], "explicit_date_pair")
        P3, S3 = ASE.build_params("anomaly_scan", "anomaly_scan 2018-06 start=2018-01-01 as_of=2018-08-01")
        self.assertEqual((P3["target_month"], S3["target_month"]), ("2018-06", "explicit_month_token"))
        P4, S4 = ASE.build_params("sales_decomp", "sales_decomp 2018-05 2018-06 as_of=2018-08-01")
        self.assertEqual((P4["start_a"], P4["end_a"], P4["start_b"], P4["end_b"]), ("2018-05-01", "2018-06-01", "2018-06-01", "2018-07-01"))
        self.assertEqual(S4["end_b"], "explicit_month_pair")
        self.assertEqual(AS.validate_params("sales_decomp", P4), P4)       # 白名单（零 DB）

    def test_missing_params_clarify_without_guessing(self):
        with self.assertRaises(ASE.AnalysisClarify) as cm:
            ASE.build_params("rfm_segment", "做 RFM 分层")
        self.assertEqual(cm.exception.code, "ANALYSIS_PARAM_MISSING")
        self.assertIn("未应用", cm.exception.message)                     # 示例只说明、不应用
        self.assertIn("start", cm.exception.message)
        with self.assertRaises(ASE.AnalysisClarify) as cm1:
            ASE.build_params("rfm_segment", "做 RFM 分层 2018-01-01")  # 单裸日期：角色不明 → 不猜
        self.assertEqual(cm1.exception.code, "ANALYSIS_PARAM_AMBIGUOUS")
        with self.assertRaises(ASE.AnalysisClarify) as cm3:
            ASE.build_params("anomaly_scan", "anomaly_scan start=2018-01-01 as_of=2018-08-01")
        self.assertEqual(cm3.exception.code, "ANALYSIS_PARAM_MISSING")
        self.assertIn("target_month", cm3.exception.message)

    def test_single_bare_date_is_ambiguous(self):
        with self.assertRaises(ASE.AnalysisClarify) as cm:
            ASE.build_params("abc_seller", "卖家 abc 分级 start=2018-01-01 2018-08-01 2018-09-01")
        self.assertEqual(cm.exception.code, "ANALYSIS_PARAM_AMBIGUOUS")

    def test_invalid_enum_unknown_param_and_window(self):
        with self.assertRaises(ASE.AnalysisRefused) as cm:
            ASE.build_params("rfm_segment", "rfm_segment start=2018-01-01 as_of=2018-08-01 tiers=quartiles_4")
        self.assertEqual(cm.exception.code, "ANALYSIS_PARAM_INVALID")
        with self.assertRaises(ASE.AnalysisRefused) as cm2:
            ASE.build_params("rfm_segment", "rfm_segment start=2018-01-01 as_of=2018-08-01 foo=1")
        self.assertEqual(cm2.exception.code, "ANALYSIS_PARAM_UNKNOWN")
        for tool, q, code in (("rfm_segment", "rfm_segment start=2018-08-01 as_of=2018-01-01", "as_of_before_start"),
                              ("rfm_segment", "rfm_segment start=2018/01/01 as_of=2018-08-01", "window_invalid"),
                              ("customer_cohort_retention", "customer_cohort_retention cohort_start=2018-01-15 cohort_end=2018-03-01 as_of=2018-08-01", "cohort_window_not_month_aligned"),
                              ("anomaly_scan", "anomaly_scan target_month=2018-13 start=2018-01-01 as_of=2018-08-01", "target_month_invalid"),
                              ("anomaly_scan", "anomaly_scan target_month=2018-08 start=2018-01-01 as_of=2018-08-01", "target_month_not_fully_observable"),
                              ("sales_decomp", "sales_decomp start_a=2018-05-01 end_a=2018-07-01 start_b=2018-06-01 end_b=2018-08-01 as_of=2018-08-01", "period_window_invalid"),
                              ("sales_decomp", "sales_decomp start_a=2018-05-01 end_a=2018-06-01 start_b=2018-06-01 end_b=2018-09-01 as_of=2018-08-01", "as_of_before_period_end")):
            with self.assertRaises(ASE.AnalysisClarify, msg=f"{tool}:{q}") as cm3:
                ASE.build_params(tool, q)
            self.assertEqual(cm3.exception.code, "ANALYSIS_WINDOW_INVALID")
            # 具体拒绝码由已签 run_tool 同一校验给出（validate_params 只管白名单/枚举；日期形态由 _date/check_window 把关）
            if code == "window_invalid":
                with self.assertRaises(AS.SurfaceRefused) as sr:
                    AS._date("2018", "start")
                self.assertEqual(sr.exception.code, code)
            P = ASE._parse_kv(q)
            self.assertEqual(ASE.check_window(tool, AS.validate_params(tool, P)), code)

    def test_context_followup_and_dimension_switch(self):
        ctx = {"tool": "rfm_segment", "params": {"start": "2018-01-01", "as_of": "2018-08-01", "lookback_days": None, "r_unit": "natural_day", "tiers": "tertiles_3"},
               "child_task_id": "t_prev", "report_sha256": "a" * 64}
        cls = ASE.classify_analysis("那 as_of=2018-09-01 呢", ctx)
        self.assertEqual((cls["kind"], cls["source"]), ("tool", "context_followup"))
        P, S = ASE.build_params("rfm_segment", "那 as_of=2018-09-01 呢", ctx)
        self.assertEqual((P["as_of"], P["start"]), ("2018-09-01", "2018-01-01"))
        self.assertEqual((S["as_of"], S["start"]), ("explicit_kv", "context"))
        self.assertIsNone(ASE.classify_analysis("那 as_of=2018-09-01 呢"))          # 无上下文 → 不猜
        abc_ctx = {"tool": "abc_category", "params": {"start": "2018-01-01", "as_of": "2018-08-01"}}
        sw = ASE.classify_analysis("那卖家呢", abc_ctx)
        self.assertEqual((sw["tool"], sw["source"]), ("abc_seller", "context_switch"))
        P2, _ = ASE.build_params("abc_seller", "那卖家呢", abc_ctx)
        self.assertEqual((P2["start"], P2["as_of"]), ("2018-01-01", "2018-08-01"))
        self.assertEqual(ASE.classify_analysis("那商品呢", abc_ctx)["tool"], "abc_product")
        self.assertIsNone(ASE.classify_analysis("那卖家呢", {"tool": "rfm_segment", "params": {}}))   # 非 ABC 家族不切换
        an_ctx = {"tool": "anomaly_scan", "params": {"start": "2018-01-01", "as_of": "2018-08-01", "target_month": "2018-06"}}
        P3, S3 = ASE.build_params("anomaly_scan", "换成7月", an_ctx)
        self.assertEqual((P3["target_month"], S3["target_month"]), ("2018-07", "context_year+bare_month"))
        P4, S4 = ASE.build_params("anomaly_scan", "anomaly_scan 2018年7月", an_ctx)
        self.assertEqual((P4["target_month"], S4["target_month"]), ("2018-07", "explicit_month_token"))
        self.assertEqual((P4["start"], P4["as_of"]), ("2018-01-01", "2018-08-01"))

    def test_explicit_switch_back_to_metric_and_legacy(self):
        ctx = {"tool": "anomaly_scan", "params": {"start": "2018-01-01", "as_of": "2018-08-01", "target_month": "2018-06"}}
        # fixture 调整（B5-DEPENDENCY-01）：带 context 的组合预分类改由 CAE 承担（CME 原字节无 context 形参）
        self.assertEqual(CAE.classify("M04 2018年6月 客单价", owner_namespace=None, context=ctx), "metric")
        self.assertEqual(CAE.classify("品类贡献前十", owner_namespace=None, context=ctx), "legacy")
        self.assertEqual(CAE.classify("anomaly_scan 2018年7月", owner_namespace=None, context=ctx), "analysis")
        pl = ASE.AnalysisPlannerRouter(model=FakeModel(), context=ctx)
        self.assertEqual(pl.plan_question("M04 2018年6月")["status"], "unsupported")
        self.assertEqual(pl.plan_question("anomaly_scan 2018年7月")["status"], "ready")
        self.assertEqual(pl.plan_question("那 as_of=2018-09-01 呢")["plan"]["param_sources"]["as_of"], "explicit_kv")

    def test_turn_context_resolution_keeps_kv_followup(self):
        hist = [UCTX.TurnContext(turn_index=0, raw_question="rfm_segment start=2018-01-01 as_of=2018-08-01",
                                 resolved_question="rfm_segment start=2018-01-01 as_of=2018-08-01", action="commerce",
                                 explicit_filters={"period": []}, inherited_filters={}, pending_clarification=None,
                                 verified_result_refs=[{"child_task_id": "t0", "result_ref": "x/report.json", "report_sha256": "a" * 64, "state": "succeeded"}],
                                 clarify_pending=False, detail={})]
        t1 = UCTX.resolve_turn(hist, "那 as_of=2018-09-01 呢", turn_index=1)
        self.assertEqual((t1.action, t1.resolved_question), ("commerce", "那 as_of=2018-09-01 呢"))
        t2 = UCTX.resolve_turn(hist, "那卖家呢", turn_index=2)
        self.assertEqual((t2.action, t2.resolved_question), ("commerce", "那卖家呢"))
        t3 = UCTX.resolve_turn(hist, "换成2018年7月 做 anomaly_scan", turn_index=3)
        self.assertEqual(t3.resolved_question, "换成2018年7月 做 anomaly_scan")
        self.assertEqual(ASE.classify_analysis(t1.resolved_question, {"tool": "rfm_segment", "params": {}})["tool"], "rfm_segment")
        legacy_hist = [UCTX.TurnContext(turn_index=0, raw_question="2018年6月 经营概况", resolved_question="2018年6月 经营概况", action="commerce",
                                        explicit_filters={"period": ["2018-06"]}, inherited_filters={}, pending_clarification=None,
                                        verified_result_refs=[{"child_task_id": "t0", "result_ref": "y/report.json", "report_sha256": "b" * 64, "state": "succeeded"}],
                                        clarify_pending=False, detail={})]
        t4 = UCTX.resolve_turn(legacy_hist, "那2018年7月呢", turn_index=1)
        self.assertEqual(t4.resolved_question, "2018年7月 经营概况")        # 旧行为不变


class T03Graph(unittest.TestCase):
    """八工具正例：真实图（planner→analysis_tool→validate→report）+ fake run_tool + 拒绝连接工厂。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="b5_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_eight_tools_positive(self):
        cases = {"rfm_segment": "rfm_segment start=2018-01-01 as_of=2018-08-01",
                 "customer_cohort_retention": "customer_cohort_retention cohort_start=2018-01-01 cohort_end=2018-03-01 as_of=2018-08-01",
                 "abc_product": "商品 ABC 分级 2018-01-01 2018-08-01",
                 "abc_category": "品类ABC分级 start=2018-01-01 as_of=2018-08-01",
                 "abc_seller": "卖家 abc 分级 start=2018-01-01 as_of=2018-08-01",
                 "logistics_compare": "logistics_compare start=2018-01-01 as_of=2018-08-01",
                 "anomaly_scan": "anomaly_scan target_month=2018-06 start=2018-01-01 as_of=2018-08-01",
                 "sales_decomp": "sales_decomp 2018-05 2018-06 as_of=2018-08-01"}
        for tool, q in cases.items():
            with self.subTest(tool=tool):
                rt = FakeRunTool()
                res = run_analysis(q, f"task_{tool}", self.tmp / tool, rt)
                dec = res["decision"]
                self.assertIn(dec["status"], ("complete_verified", "partial_with_limitations"), dec)
                self.assertEqual((dec["chain"], dec["intent"]), (ASE.CHAIN, ASE.INTENT))
                self.assertEqual(len(rt.calls), 1)
                self.assertEqual(rt.calls[0]["tool"], tool)
                self.assertIsNotNone(rt.calls[0]["connection_factory"])    # 拒绝工厂占位（未被调用）
                self.assertIsInstance(rt.calls[0]["connection_factory"], RefusingConnectionFactory)
                rep = json.loads(report_path_of(res).read_text(encoding="utf-8"))
                self.assertEqual(rep["chain"], ASE.CHAIN)
                self.assertEqual(rep["analysis_surface"]["tool"], tool)
                self.assertEqual(rep["analysis_plan"]["tool_params"], rt.calls[0]["params"])
                self.assertEqual(rep["stats"]["analysis"]["tool"], tool)
                self.assertTrue(rep["sql_refs"] and all(re.fullmatch(r"[0-9a-f]{64}", r["sha256"]) for r in rep["sql_refs"]))
                self.assertIn("as_of=2018-08-01", " ".join(rep["limitations"]))
                self.assertIn("因果", " ".join(rep["limitations"]))                 # 相关非因果表述保留
                files = sorted(p.name for p in (self.tmp / tool).iterdir())
                self.assertIn("report.json", files)
                self.assertIn("events.json", files)
                self.assertEqual(dec["error"], None)

    def test_logistics_low_sample_and_anomaly_baseline_unavailable_are_exploratory(self):
        rt = FakeRunTool()
        res = run_analysis("logistics_compare start=2018-01-01 as_of=2018-08-01", "t_log", self.tmp / "log", rt)
        rep = json.loads(report_path_of(res).read_text(encoding="utf-8"))
        self.assertEqual(res["decision"]["status"], "partial_with_limitations")
        self.assertTrue(any("探索性" in x or "低样本" in x for x in rep["limitations"]))
        facts = UAP.project_analysis_facts(report_path_of(res))["fact_objects"]
        for f in facts:
            self.assertTrue(f.filters.get("exploratory"))
            self.assertEqual(UFG.verify_fact(f).code, "OK")
        rt2 = FakeRunTool(status={"anomaly_scan": "baseline_unavailable"})
        res2 = run_analysis("anomaly_scan target_month=2018-06 start=2018-01-01 as_of=2018-08-01", "t_an", self.tmp / "an", rt2)
        rep2 = json.loads(report_path_of(res2).read_text(encoding="utf-8"))
        self.assertEqual(res2["decision"]["status"], "partial_with_limitations")
        self.assertTrue(any("不可判定" in x for x in rep2["limitations"]))
        facts2 = UAP.project_analysis_facts(report_path_of(res2))["fact_objects"]
        self.assertTrue(facts2)
        self.assertTrue(all(f.filters.get("exploratory") for f in facts2))     # 基线不足 → 不可判定/探索性语义随事实携带
        self.assertIn("anomaly_target_delivered_orders", {f.metric_id for f in facts2})   # 样本量仍可如实引用
        self.assertTrue(all(UFG.verify_fact(f).ok for f in facts2))

    def test_projection_and_verifier_positive(self):
        for tool, q in (("rfm_segment", "rfm_segment start=2018-01-01 as_of=2018-08-01"),
                        ("abc_category", "品类ABC分级 start=2018-01-01 as_of=2018-08-01"),
                        ("customer_cohort_retention", "customer_cohort_retention cohort_start=2018-01-01 cohort_end=2018-03-01 as_of=2018-08-01"),
                        ("sales_decomp", "sales_decomp 2018-05 2018-06 as_of=2018-08-01")):
            with self.subTest(tool=tool):
                rt = FakeRunTool()
                res = run_analysis(q, f"t_{tool}", self.tmp / tool, rt)
                rp = report_path_of(res)
                sha = _file_sha(rp)
                proj = UAP.project_analysis_facts(rp, expect_task_id=f"t_{tool}", expect_sha=sha)
                self.assertGreater(proj["n"], 0)
                self.assertEqual(proj["facts"][0]["report_sha"], sha)
                self.assertTrue(all(f.source_field.startswith(ASE.ANALYSIS_NS) for f in proj["fact_objects"]))
                self.assertTrue(all(f.value != "null" for f in proj["fact_objects"]))
                for f in proj["fact_objects"]:
                    vr = UFG.verify_fact(f)                      # 旧入口 → 窄委托 verify_analysis_fact
                    self.assertTrue(vr.ok, f"{f.metric_id}: {vr.code} {vr.detail}")
                    self.assertEqual(UAFG.verify_analysis_fact(f).code, "OK")
                by_id = {f.metric_id: f for f in proj["fact_objects"]}
                if tool == "rfm_segment":
                    self.assertEqual(by_id["rfm_population_count"].value, "120")
                    self.assertEqual(by_id["rfm_population_count"].unit, "count")
                    self.assertEqual(by_id["rfm_amount_window"].unit, "BRL")
                    tiers = [f for f in proj["fact_objects"] if f.metric_id == "rfm_tier_count"]
                    self.assertEqual(len(tiers), 9)
                    self.assertEqual({(f.filters["dim"], f.filters["tier"], f.category) for f in tiers},
                                     {(d, t, f"{d}{t}") for d in "RFM" for t in "123"})
                    self.assertIn("window[2018-01-01,2018-08-01)", {f.period for f in proj["fact_objects"]})
                if tool == "abc_category":
                    self.assertEqual(by_id["abc_tier_share"].unit, "share")
                    self.assertIn("BRL", {f.unit for f in proj["fact_objects"]})
                    self.assertEqual(by_id["abc_n_keys"].value, "10")
                if tool == "customer_cohort_retention":
                    self.assertEqual({f.value for f in proj["fact_objects"] if f.metric_id == "cohort_cohort_size"}, {"50", "40"})
                    act = [f for f in proj["fact_objects"] if f.metric_id == "cohort_ratio_monthly_active"]
                    self.assertEqual({(f.category, f.filters["k"]) for f in act}, {("2018-01", 0), ("2018-01", 1), ("2018-02", 0)})
                    self.assertEqual(sum(1 for f in act if f.filters["k"] == 2), 0)   # 右删失：k=2（不可观察）未发布
                    self.assertTrue(all(f.filters["denominator"] in (50, 40) for f in act))
                if tool == "sales_decomp":
                    self.assertEqual(by_id["sales_volume_effect_total"].value, "80.00")
                    self.assertIn("因果", " ".join(json.loads(rp.read_text(encoding='utf-8'))["limitations"]))

    def test_validate_node_drift_fails_closed(self):
        base = {"parent_data_version": "PARENT_IDENTITY_MISMATCH", "dependency_sha256": "DEPENDENCY_DRIFT"}
        for key, code in base.items():
            with self.subTest(key=key):
                def mut(tool, params, _k=key):
                    env = fake_env(tool, params)
                    env["provenance"][_k] = "0" * 64 if _k == "dependency_sha256" else "deadbeef"
                    return env
                rt = FakeRunTool(mutate=mut)
                res = run_analysis("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_drift", self.tmp / key, rt)
                self.assertEqual(res["decision"]["status"], "failed")
                self.assertEqual(res["decision"]["error"]["code"], code)
                self.assertFalse(report_path_of(res).exists())

        def mut_sql(tool, params):
            env = fake_env(tool, params)
            env["provenance"]["sql"][0]["sql_sha256"] = "0" * 64
            return env
        res = run_analysis("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_sql", self.tmp / "sql", FakeRunTool(mutate=mut_sql))
        self.assertEqual(res["decision"]["error"]["code"], "SQL_FINGERPRINT_MISMATCH")

        def mut_rule(tool, params):
            env = fake_env(tool, params)
            env["rule_version"] = "analysis_rules_v9"
            return env
        res = run_analysis("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_rule", self.tmp / "rule", FakeRunTool(mutate=mut_rule))
        self.assertEqual(res["decision"]["error"]["code"], "RULE_VERSION_MISMATCH")

        def mut_win(tool, params):
            env = fake_env(tool, params)
            env["window"]["end_exclusive"] = "2018-09-01"
            return env
        res = run_analysis("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_win", self.tmp / "win", FakeRunTool(mutate=mut_win))
        self.assertEqual(res["decision"]["error"]["code"], "WINDOW_MISMATCH")

    def test_tool_refusal_or_exception_not_published(self):
        rt = FakeRunTool(mutate=lambda t, p: {"contract": AS.CONTRACT, "tool": t, "status": "refused",
                                              "refusal": {"code": "as_of_before_start", "detail": "x"}, "provenance": {}, "params": p})
        res = run_analysis("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_ref", self.tmp / "ref", rt)
        self.assertEqual(res["decision"]["status"], "failed")
        self.assertEqual(res["decision"]["error"]["code"], "as_of_before_start")
        self.assertFalse((self.tmp / "ref" / "report.json").exists())
        rt2 = FakeRunTool(mutate=lambda t, p: (_ for _ in ()).throw(RuntimeError("db down")))
        res2 = run_analysis("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_exc", self.tmp / "exc", rt2)
        self.assertEqual(res2["decision"]["status"], "failed")
        self.assertEqual(res2["decision"]["error"]["code"], "RuntimeError")
        self.assertFalse((self.tmp / "exc" / "report.json").exists())
        for d in ("ref", "exc"):
            dec = json.loads((self.tmp / d / "decision.json").read_text(encoding="utf-8"))
            self.assertEqual(dec["status"], "failed")
            self.assertFalse((self.tmp / d / "report.json").exists())

    def test_clarify_and_unsupported_do_not_run_tool(self):
        rt = FakeRunTool()
        res = run_analysis("做 RFM 分层 2018-01-01", "t_cl", self.tmp / "cl", rt)
        self.assertEqual(res["decision"]["status"], "clarify")
        self.assertEqual(res["final_state"]["plan"]["clarifications"][0]["code"], "ANALYSIS_PARAM_AMBIGUOUS")
        self.assertEqual(rt.calls, [])
        self.assertFalse((self.tmp / "cl" / "report.json").exists())
        res1b = run_analysis("做 RFM 分层", "t_cl2", self.tmp / "cl2", FakeRunTool())
        self.assertEqual(res1b["decision"]["status"], "clarify")
        self.assertEqual(res1b["final_state"]["plan"]["clarifications"][0]["code"], "ANALYSIS_PARAM_MISSING")
        res2 = run_analysis("rfm 分层 和 商品ABC分级", "t_amb", self.tmp / "amb", FakeRunTool())
        self.assertEqual(res2["decision"]["status"], "clarify")
        res3 = run_analysis("M04 2018年6月", "t_m", self.tmp / "m", FakeRunTool())
        self.assertEqual(res3["decision"]["status"], "unsupported")
        self.assertEqual(res3["decision"]["planner_error"], None)

    def test_cancel_before_tool(self):
        calls = {"n": 0}

        def cancel_check():
            calls["n"] += 1
            return calls["n"] >= 2                      # planner 检查点放行，工具节点检查点取消 → 工具不执行
        rt = FakeRunTool()
        res = run_analysis("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_cancel", self.tmp / "cancel", rt, cancel_check=cancel_check)
        self.assertEqual(res["decision"]["status"], "cancelled")
        self.assertEqual(rt.calls, [])
        self.assertFalse((self.tmp / "cancel" / "report.json").exists())

    def test_planner_must_be_analysis_router_and_model_required(self):
        with self.assertRaises(ASE.AnalysisRefused) as cm:
            ASE.analysis_runner("rfm_segment start=2018-01-01 as_of=2018-08-01", "t", planner=FakeEntryPlanner())
        self.assertEqual(cm.exception.code, "PLANNER_TYPE_INVALID")
        with self.assertRaises(ValueError):
            ASE.AnalysisPlannerRouter(model=None)
        with self.assertRaises(ASE.AnalysisRefused):
            ASE.analysis_runner("x", "t", planner=None)


class T04Adapter(unittest.TestCase):
    """owner/DW 漂移与真实入口链（adapter._effective_runner → entry_runner → analysis_runner）。"""
    DV514 = importlib.import_module("services.commerce_metric_expansion.registry20").ROOT_ADOPTED["parent_514"]["data_version"]

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="b5_ad_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _cap(self, planner_factory=None):
        cap = UCA.CommerceAnalysisCapability(self.tmp / "conv", dispatcher=SimpleNamespace(enqueue=lambda *a, **k: None, observation=lambda t: None),
                                             planner_factory=planner_factory, recover_on_open=False, require_turn_budget=False)
        return cap

    def _bind(self, cap, task_id, dv, analysis_context=None):
        with cap._binding_lock:
            cap._owner_bindings[task_id] = {"budget": None, "deadline": None, "owner_call_id": "c1", "owner_turn_id": "turn_1",
                                            "conversation_id": "conv_x", "outcome_first": "created",
                                            "bundle_snapshot": SimpleNamespace(namespace="kb514", pin={"dw": {"data_version": dv}}),
                                            "analysis_context": analysis_context}

    def test_dw_owner_mismatch_blocks_before_tool(self):
        cap = self._cap(lambda: FakeEntryPlanner())
        self._bind(cap, "t_mis", "0" * 64)
        rt = FakeRunTool()
        from commerce_bundle_runtime import BundleNotReady
        with mock.patch.object(AS, "run_tool", rt):
            with self.assertRaises(BundleNotReady) as cm:
                cap._effective_runner("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_mis", fns={"analysis_run_tool": rt}, out_dir=str(self.tmp / "mis"))
        self.assertEqual(cm.exception.code, "DW_OWNER_MISMATCH")
        self.assertEqual(rt.calls, [])

    def test_real_entry_chain_runs_analysis_with_fake_tool(self):
        fp = FakeEntryPlanner()
        cap = self._cap(lambda: fp)
        self._bind(cap, "t_ok", self.DV514)
        rt = FakeRunTool()
        with mock.patch.object(AS, "run_tool", rt):
            res = cap._effective_runner("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_ok", fns={"analysis_run_tool": rt, "analysis_connection_factory": RefusingConnectionFactory()}, out_dir=str(self.tmp / "ok"))
        self.assertIn(res["decision"]["status"], ("complete_verified", "partial_with_limitations"))
        self.assertEqual(res["decision"]["chain"], ASE.CHAIN)
        self.assertEqual([c["tool"] for c in rt.calls], ["rfm_segment"])
        self.assertEqual(rt.calls[0]["params"], {"start": "2018-01-01", "as_of": "2018-08-01", "lookback_days": None, "r_unit": "natural_day", "tiers": "tertiles_3"})
        self.assertTrue((self.tmp / "ok" / "report.json").is_file())
        self.assertEqual(fp.legacy_calls, 0)                             # 分析问句不进旧 planner

    def test_missing_owner_model_fails_closed(self):
        cap = self._cap(None)                      # U1-01 冻结默认 planner 路径（planner None）
        self._bind(cap, "t_nopl", self.DV514)
        with self.assertRaises(ValueError) as cm:
            cap._effective_runner("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_nopl")
        self.assertIn("MODEL_REQUIRED", str(cm.exception))

    def test_analysis_context_bound_per_task_and_immutable(self):
        cap = self._cap(lambda: FakeEntryPlanner())
        self._bind(cap, "t_ctx", self.DV514, analysis_context={"tool": "rfm_segment", "params": {"start": "2018-01-01", "as_of": "2018-08-01"}})
        rt = FakeRunTool()
        with mock.patch.object(AS, "run_tool", rt):
            res = cap._effective_runner("那 as_of=2018-09-01 呢", "t_ctx", fns={"analysis_run_tool": rt}, out_dir=str(self.tmp / "ctx"))
        self.assertEqual(res["decision"]["status"], "complete_verified")
        self.assertEqual(rt.calls[0]["params"]["as_of"], "2018-09-01")
        self.assertEqual(rt.calls[0]["params"]["start"], "2018-01-01")
        self.assertEqual(res["final_state"]["plan"]["context_source"]["tool"], "rfm_segment")

    def test_submit_signature_carries_analysis_context(self):
        import inspect
        sig = inspect.signature(UCA.CommerceAnalysisCapability.submit)
        self.assertIn("analysis_context", sig.parameters)
        self.assertIsNone(sig.parameters["analysis_context"].default)   # 旧调用面（不传）行为不变
        for legacy_key in ("conversation_id", "turn_id", "user_utterance", "resolved_question", "parent_task_id",
                           "capability_call_id", "turn_budget", "turn_deadline"):
            self.assertIn(legacy_key, sig.parameters)


class T05Specialists(unittest.TestCase):
    """取消/deadline：commerce 子代理在 deadline 已超/等待超时时请求合作取消；上下文仅来自已验证分析报告。"""

    class _Cap:
        def __init__(self, wait=None):
            self.submits = []
            self.cancels = []
            self.rows = {}
            self.wait = wait

        def submit(self, **kw):
            self.submits.append(kw)
            return {"task_id": "t_" + str(len(self.submits)), "outcome": "created", "state": "queued"}

        def get(self, conv, task_id):
            return {"state": "queued", "error_code": None}

        def wait_settled(self, conv, task_id, timeout_s=300):
            if self.wait:
                return self.wait(conv, task_id, timeout_s)
            return "succeeded"

        def cancel(self, conv, task_id):
            self.cancels.append(task_id)
            return {"ok": True}

        def verified_result_ref(self, conv, task_id):
            return {"state": "succeeded", "result_ref": None, "report_sha256": None}

    def _run(self, cap, question, deadline, tq=None, budget=None):
        from langchain_core.messages import HumanMessage
        sub = USPEC.commerce_compiled_subagent(cap, default_budget=budget, default_deadline=deadline)
        cfg = {"configurable": {"u1_budget": budget or SimpleNamespace(turn_id="turn_b5"), "u1_deadline": deadline,
                                "u1_conversation_id": "conv_b5", "u1_turn_questions": tq}}
        out = sub["runnable"].invoke({"messages": [HumanMessage(question)]}, cfg)
        return json.loads(out["messages"][-1].content)

    def test_deadline_already_exceeded_cancels_without_waiting(self):
        cap = self._Cap()
        s = self._run(cap, "rfm_segment start=2018-01-01 as_of=2018-08-01", SimpleNamespace(remaining_s=lambda: 0.5))
        self.assertEqual(len(cap.submits), 1)
        self.assertEqual(cap.cancels, ["t_1"])
        self.assertEqual(s["cutoff"]["reason"], "deadline_already_exceeded")
        self.assertFalse(s["verified"])

    def test_wait_timeout_cancels(self):
        def _timeout(conv, task_id, timeout_s):
            raise TimeoutError()
        cap = self._Cap(wait=_timeout)
        s = self._run(cap, "rfm_segment start=2018-01-01 as_of=2018-08-01", SimpleNamespace(remaining_s=lambda: 120))
        self.assertEqual(s["cutoff"]["reason"], "turn_deadline_wait_timeout")
        self.assertEqual(cap.cancels, ["t_1"])

    def test_analysis_context_only_from_verified_analysis_report(self):
        tmp = Path(tempfile.mkdtemp(prefix="b5_sp_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        rt = FakeRunTool()
        res = run_analysis("abc_category 分级 start=2018-01-01 as_of=2018-08-01", "t_prev", tmp / "prev", rt)
        rp = report_path_of(res)
        sha = _file_sha(rp)
        good = {"child_task_id": "t_prev", "result_ref": str(rp), "report_sha256": sha, "state": "succeeded"}
        cap = self._Cap()
        tq = {"raw_question": "那卖家呢", "commerce_question": None, "context": {"action": "commerce", "verified_result_refs": [good]}}
        s = self._run(cap, "那卖家呢", None, tq=tq)
        self.assertEqual(cap.submits[0]["analysis_context"]["tool"], "abc_category")
        self.assertEqual(cap.submits[0]["analysis_context"]["params"]["as_of"], "2018-08-01")
        self.assertEqual(cap.submits[0]["resolved_question"], "那卖家呢")
        bad = dict(good, report_sha256="0" * 64)
        cap2 = self._Cap()
        tq2 = {"raw_question": "那卖家呢", "commerce_question": None, "context": {"action": "commerce", "verified_result_refs": [bad]}}
        self._run(cap2, "那卖家呢", None, tq=tq2)
        self.assertNotIn("analysis_context", cap2.submits[0])            # SHA 不符 → 不作上下文
        cap3 = self._Cap()
        self._run(cap3, "rfm_segment start=2018-01-01 as_of=2018-08-01", None, tq=None)
        self.assertNotIn("analysis_context", cap3.submits[0])           # 旧路径 submit 关键字面不变
        self.assertEqual(set(cap3.submits[0]), {"conversation_id", "turn_id", "user_utterance", "resolved_question", "parent_task_id",
                                                "capability_call_id", "turn_budget", "turn_deadline"})


class T06Guard(unittest.TestCase):
    """_with_guard：失败不发布；新旧 fact 篡改各自由窄 verifier 拒绝；响应文字显示真实工具名/单位/窗口/as_of。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="b5_g_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.rt = URT.UnifiedRuntime.__new__(URT.UnifiedRuntime)       # 不构造运行时（零调度/零服务）

    def _run(self, q, task_id, rt=None, status=None):
        rt = rt or FakeRunTool(status=status)
        res = run_analysis(q, task_id, self.tmp / task_id, rt)
        rp = report_path_of(res)
        return res, rp, (_file_sha(rp) if rp.exists() else None)

    def _guard(self, rp, sha, task_id, answer="根据报告："):
        summary = {"task_id": task_id, "result_ref": str(rp), "report_sha256": sha, "verified": True}
        out = {"commerce_summary": summary, "model_answer_text": answer, "answer": answer, "task_state": "succeeded",
               "mixed_parts": None, "research_pack": None, "knowledge": None, "state": "succeeded"}
        return self.rt._with_guard(out, "conv_b5", summary)

    def test_published_with_analysis_facts_and_delivery_lines(self):
        res, rp, sha = self._run("logistics_compare start=2018-01-01 as_of=2018-08-01", "t_pub")
        out = self._guard(rp, sha, "t_pub")
        self.assertEqual(out["guard"]["status"], "published")
        rows = out["guard_response"]["sections"]["core_numbers"]["rows"]
        self.assertTrue(rows)
        self.assertTrue(all(r["verification"]["ok"] for r in rows))
        self.assertTrue(all(r["source_field"].startswith(ASE.ANALYSIS_NS) for r in rows))
        text = out["answer"]
        self.assertIn("logistics_compare", text)
        self.assertIn("as_of=2018年08月01日", text)                       # 观察截止如实显示
        self.assertIn("窗口 [2018年01月01日,2018年08月01日)", text)        # 有效窗口（半开）
        self.assertIn("个百分点", text)
        self.assertIn("有评分订单数（分母）", text)                            # 订单分母以真实工具名+分母事实交付
        self.assertIn("90 单", text)
        self.assertIn("on_time", text)                                      # 分组标签来自报告 groups 键
        self.assertIn("late", text)
        self.assertIn("探索性", text)                                     # 低样本语义保留
        self.assertNotIn("导致", text)
        res2, rp2, sha2 = self._run("sales_decomp 2018-05 2018-06 as_of=2018-08-01", "t_pub2")
        out2 = self._guard(rp2, sha2, "t_pub2")
        self.assertEqual(out2["guard"]["status"], "published")
        self.assertIn("sales_decomp", out2["answer"])
        self.assertIn("BRL", out2["answer"])
        self.assertIn("A 期 [2018年05月01日,2018年06月01日) vs B 期 [2018年06月01日,2018年07月01日)", out2["answer"])
        self.assertNotIn("导致", out2["answer"])
        self.assertTrue(any("因果" in x for x in json.loads(rp2.read_text(encoding="utf-8"))["limitations"]))

    def test_tampered_report_not_published(self):
        res, rp, sha = self._run("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_tamper")
        rep = json.loads(rp.read_text(encoding="utf-8"))
        rep["analysis_surface"]["populations"]["population_count"] = 999999
        rp.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")     # SHA 不再等于 summary
        out = self._guard(rp, sha, "t_tamper")
        self.assertEqual(out["guard"]["status"], "verification_failed")
        self.assertEqual(out["guard_response"]["sections"]["core_numbers"]["rows"], [])
        self.assertNotIn("999999", out["answer"])
        self.assertNotIn("120", out["answer"])

    def test_fact_tampering_codes(self):
        res, rp, sha = self._run("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_f")
        facts = UAP.project_analysis_facts(rp, expect_task_id="t_f", expect_sha=sha)["fact_objects"]
        f0 = next(f for f in facts if f.metric_id == "rfm_population_count")
        self.assertEqual(UFG.verify_fact(f0).code, "OK")

        def mut(**kw):
            d = f0.as_dict()
            d.update(kw)
            return UFG.FactRef(**d)
        self.assertEqual(UFG.verify_fact(mut(value="121")).code, "VALUE_TAMPERED")
        self.assertEqual(UFG.verify_fact(mut(source_field=ASE.ANALYSIS_NS + "populations.nope")).code, "LOCATOR_NOT_ALLOWED")
        self.assertEqual(UFG.verify_fact(mut(unit="count_x")).code, "UNIT_MISMATCH")
        self.assertEqual(UFG.verify_fact(mut(period="全期")).code, "PERIOD_MISMATCH")
        self.assertEqual(UFG.verify_fact(mut(filters={**f0.filters, "tool": "abc_product"})).code, "FILTER_MISMATCH")
        self.assertEqual(UFG.verify_fact(mut(filters={**f0.filters, "bogus": 1})).code, "FILTER_NOT_ALLOWED")
        self.assertEqual(UFG.verify_fact(mut(child_task_id="t_other")).code, "TASK_ID_MISMATCH")
        self.assertEqual(UFG.verify_fact(mut(report_sha="0" * 64)).code, "REPORT_SHA_MISMATCH")
        self.assertEqual(UFG.verify_fact(mut(report_path=str(rp) + ".missing")).code, "WRONG_CHILD_TASK_ID")
        self.assertEqual(UFG.verify_fact(mut(claim_type="causal_conclusion")).code, "CLAIM_TYPE_NOT_ALLOWED")
        self.assertEqual(UFG.verify_fact(mut(metric_id="rfm_amount_window")).code, "LOCATOR_NOT_ALLOWED")   # 目录绑定路径
        ft = next(f for f in facts if f.metric_id == "rfm_tier_count")
        d_t = ft.as_dict()
        d_t["category"] = "Z"
        self.assertEqual(UFG.verify_fact(UFG.FactRef(**d_t)).code, "CATEGORY_MISMATCH")
        d_t2 = ft.as_dict()
        d_t2["filters"] = {**d_t2["filters"], "tier": "9"}
        self.assertEqual(UFG.verify_fact(UFG.FactRef(**d_t2)).code, "FILTER_MISMATCH")

    def test_surface_witness_tampering_in_report(self):
        res, rp, sha = self._run("rfm_segment start=2018-01-01 as_of=2018-08-01", "t_w")
        rep = json.loads(rp.read_text(encoding="utf-8"))
        rep["analysis_surface"]["params"]["lookback_days"] = 90             # plan↔surface 参数不一致（且与白名单默认不符）
        rp.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
        sha2 = _file_sha(rp)
        facts = UAP.project_analysis_facts(rp, expect_task_id="t_w", expect_sha=sha2)["fact_objects"]
        self.assertTrue(facts)
        self.assertTrue(all(UFG.verify_fact(f).code == "PARAM_TAMPERED" for f in facts))
        out = self._guard(rp, sha2, "t_w")
        self.assertEqual(out["guard"]["status"], "verification_failed")

    def test_old_metric_namespace_not_relaxed(self):
        import unified_metric_fact_guard as UMFG
        seen = {}

        def fake_verify(ref, **kw):
            seen["ref"] = ref
            r = UFG.VerifyResult(True, "OK", "fake")
            return r
        with mock.patch.object(UMFG, "verify_metric_fact", side_effect=fake_verify):
            old = UFG.FactRef(metric_id="m04", value="120.50", unit="BRL/订单", period="2018-06", filters={},
                              source_field="metric_surface_v1.rows[0].value", child_task_id="t_old", report_sha="a" * 64)
            self.assertTrue(UFG.verify_fact(old).ok)
            self.assertEqual(seen["ref"].source_field, "metric_surface_v1.rows[0].value")
            new = UFG.FactRef(metric_id="rfm_population_count", value="120", unit="count", period="x", filters={},
                              source_field=ASE.ANALYSIS_NS + "populations.population_count", child_task_id="t_new", report_sha="a" * 64)
            self.assertEqual(UFG.verify_fact(new).code, "WRONG_CHILD_TASK_ID")        # 新 ns 不进旧 verifier
            legacy = UFG.FactRef(metric_id="m01", value="1", unit="BRL", period="全期", filters={}, source_field="stats.monthly.executions[0].rows[0].revenue",
                                 child_task_id="t_l", report_sha="a" * 64, report_path=str(self.tmp / "nope.json"))
            self.assertEqual(UFG.verify_fact(legacy).code, "WRONG_CHILD_TASK_ID")
        seen_old = {}

        def fake_old(ref, **kw):
            seen_old["ref"] = ref
            return UFG.VerifyResult(True, "OK", "fake-old")
        # 新 ns 被阻断时，旧 metric ns 仍由旧 verifier（unified_metric_fact_guard）处理——注册新 namespace 不放宽旧路径
        with mock.patch.object(UMFG, "verify_metric_fact", side_effect=fake_old), \
             mock.patch.object(UAFG, "verify_analysis_fact", side_effect=AssertionError("must not be reached")):
            self.assertTrue(UFG.verify_fact(old).ok)
            self.assertEqual(seen_old["ref"].source_field, "metric_surface_v1.rows[0].value")
        # 旧 legacy ns（stats.monthly…）仍走 unified_fact_guard 原路径（无报告 → 既有拒绝码）
        with mock.patch.object(UAFG, "verify_analysis_fact", side_effect=AssertionError("must not be reached")):
            self.assertEqual(UFG.verify_fact(legacy).code, "WRONG_CHILD_TASK_ID")

    def test_unverifiable_summary_falls_back_closed(self):
        out = self.rt._with_guard({"answer": "无报告", "model_answer_text": "无报告"}, "conv_b5",
                                  {"task_id": "t_none", "result_ref": str(self.tmp / "none" / "report.json"), "report_sha256": "a" * 64, "verified": True})
        self.assertNotIn("999999", out["answer"])


class T07Response(unittest.TestCase):
    def test_delivery_line_content(self):
        env = fake_env("abc_category", AS.validate_params("abc_category", {"start": "2018-01-01", "as_of": "2018-08-01"}))
        row = {"metric_id": "abc_amount_total", "value": "999.00", "unit": "BRL", "category": "A", "filters": {"tool": "abc_category"}}
        line = URESP.delivery_line(row)
        self.assertIn("abc_category", line)
        self.assertIn("BRL", line)
        self.assertNotIn("导致", line)


if __name__ == "__main__":
    unittest.main(verbosity=2)
