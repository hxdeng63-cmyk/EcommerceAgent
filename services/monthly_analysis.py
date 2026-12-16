# -*- coding: utf-8 -*-
"""D07 受控月度经营问答：固定意图→指标模板→治理执行→Markdown 证据报告。

纪律：
- 模板 SQL 全部由本模块固定文本给出（不拼接用户输入的 SQL）；参数仅允许白名单形态
  （ym 正则 ^\\d{4}-\\d{2}$、非负整数 limit_n），否则拒绝；
- 只读保护 = sql_guard AST/白名单 + app 账户 GRANT + doris_client 版本治理三层，LIMIT 不充当只读保护；
- 品类贡献端点 = ads_v_category_ranking（全期聚合）：逐月品类贡献不在当前批准端点集内，
  报告显式列边界（不冒称已支持）；
- 模型不参与本模块（model_invoked=False，调用链显式记录）；自然语言理解测试独立分列
  （scripts/smoke/monthly_query.py --nl-eval，失败/未配置如实记录，不并入金标门禁）；
- 期望值纪律：金标对比源为已批工件（docs/implementation/D06/d06_results.json 等），
  绝不由被测模板生成期望。
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "etl"))

import doris_client  # noqa: E402
from doris_client import (ClientRefused, VersionDrift, execute_approved,  # noqa: E402
                          load_registries)
from sql_guard import APPROVED_VIEWS  # noqa: E402

D06_DIR = REPO / "docs/implementation/D06"
UNTRANSLATED_PT = ("pc_gamer", "portateis_cozinha_e_preparadores_de_alimentos")
YM_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

SCOPE_NOTES = {
    "view_scope": "端点=当前发布态 5 个批准稳定视图 + D07 自有只读投影 ads_v_category_monthly_d07（root 授权唯一新增，delivered 口径 M11）；候选物理库/主库基表/历史库不可见也不可查。",
    "category_monthly": "逐月/delivered 品类贡献由 D07 自有投影 ads_v_category_monthly_d07 提供（已批 M11 口径：delivered+price_valid 经去重 category 桥，按购买月聚合；UNKNOWN/未译 PT 保留）；该视图映射当前 D06 active 物理库，数据版本变化即 fail-closed 需重新生成映射。",
    "ranking_diagnostic": "ads_v_category_ranking 为全期×全状态聚合（合计=DQ03 full 13591643.70）：仅独立诊断指标，不得借用 m11 ID；delivered 全期品类合计=13221498.11（M01 口径）。",
    "grain_orders": "已交付有效订单数（m02=SUM(dws_sales_monthly.orders)，96478）与 v_order_logistics 行数（有实际+预计送达日期的订单，96476）与 m13 base（delivered+有效明细+双日期，96470）粒度不同：视图各自按其定义过滤，不互相冒充。",
    "excluded_8": "m13 排除 8 单为实际签收日期缺失（order_delivered_customer_date NULL；预计日期缺失 0、时间异常 0）。",
    "untranslated": "pc_gamer / portateis_cozinha_e_preparadores_de_alimentos 为未翻译葡语原名（translated_flag=0，保留原名参与统计，不并入 UNKNOWN、不虚构译名）；UNKNOWN flag=-1 仅含空品类。",
    "m10_policy": "环比口径=comparability-policy-v2-conservative-tail：可比=日历相邻两侧均有 delivered 月行且两侧有效订单≥30 且两侧 coverage_status=full_in_sample（样本量条件非完整性证明）；非可比月金额原样保留、mom_pct=NULL。",
    "avg_order_value_raw": "ads_v_sales_overview.avg_order_value=revenue/orders 原始比值（未舍入）；m04 注册展示精度 2 位（137.04），对账 oracle 值 137.041586。",
}


def _ym(v: str) -> str:
    if not isinstance(v, str) or not YM_RE.fullmatch(v):
        raise ClientRefused("BAD_PARAM_YM", repr(v))
    return v


def _lim(v: int, cap: int = 200) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not (1 <= v <= cap):
        raise ClientRefused("BAD_PARAM_LIMIT", repr(v))
    return v


# ---------------- 模板 SQL（固定文本；仅批准视图；全部带 LIMIT） ----------------

SQL_MONTH_PAIR = ("SELECT ym, revenue, orders, coverage_status, comparable, mom_pct, "
                  "policy_version FROM commerce_dw.dws_sales_monthly "
                  "WHERE ym IN (%(a)s, %(b)s) ORDER BY ym LIMIT 10")
SQL_MONTH_OVERVIEW = ("SELECT o.ym, o.revenue, o.orders, o.coverage_status, o.comparable, "
                      "o.m10_mom_pct, o.avg_order_value, o.policy_version "
                      "FROM commerce_dw.ads_v_sales_overview o WHERE o.ym = %(a)s LIMIT 2")
SQL_LATE_MONTH = ("SELECT ym, late_orders, base_orders, late_rate_raw "
                  "FROM commerce_dw.dws_logistics_monthly WHERE ym = %(a)s LIMIT 2")
SQL_CATEGORY_MONTH = ("SELECT category, translated_flag, amount, month_total, share "
                      "FROM commerce_dw.ads_v_category_monthly_d07 WHERE ym = %(a)s "
                      "ORDER BY amount DESC LIMIT 100")
SQL_CATEGORY_FULL = ("SELECT category, MAX(translated_flag) flag, SUM(amount) amount, "
                     "SUM(amount) / SUM(SUM(amount)) OVER () AS share "
                     "FROM commerce_dw.ads_v_category_monthly_d07 GROUP BY category "
                     "ORDER BY amount DESC LIMIT %(n)s")
SQL_CATEGORY_TOTALS = ("SELECT COUNT(DISTINCT category) n_categories, ROUND(SUM(amount), 2) total, "
                       "ROUND(SUM(CASE WHEN category = 'UNKNOWN' THEN amount ELSE 0 END), 2) unknown_amount "
                       "FROM commerce_dw.ads_v_category_monthly_d07 LIMIT 2")
SQL_CATEGORY_NAMED = ("SELECT category, translated_flag, SUM(amount) amount "
                      "FROM commerce_dw.ads_v_category_monthly_d07 "
                      "WHERE category IN ('pc_gamer', "
                      "'portateis_cozinha_e_preparadores_de_alimentos', 'UNKNOWN') "
                      "GROUP BY category, translated_flag ORDER BY amount DESC LIMIT 10")
SQL_GRAIN_CHECK = ("SELECT COUNT(*) AS view_rows, COUNT(DISTINCT order_id) AS distinct_orders "
                   "FROM commerce_dw.v_order_logistics LIMIT 2")
SQL_MONTHS_LISTED = ("SELECT ym, coverage_status, comparable FROM commerce_dw.dws_sales_monthly "
                     "ORDER BY ym LIMIT 30")
# 独立诊断（全期×全状态，非 M11）：仅诊断入口使用，绝不映射 m11 指标 ID
SQL_DIAG_RANKING_ALLSTATUS = ("SELECT category, amount, share, rnk FROM commerce_dw.ads_v_category_ranking "
                              "ORDER BY rnk LIMIT %(n)s")


# ---------------- 受控问题目录（question → intent + 参数） ----------------

QUESTION_CATALOG: dict[str, dict] = {
    "compare_2018_06_07": {
        "question": "比较2018年6月与7月商品金额、环比和品类贡献",
        "intent": "month_pair_compare", "params": {"a": "2018-06", "b": "2018-07"},
    },
    "why_2018_08_not_comparable": {
        "question": "2018年8月的环比为什么不可比？金额是多少？",
        "intent": "month_pair_compare", "params": {"a": "2018-07", "b": "2018-08"},
    },
    "month_overview_2018_06": {
        "question": "2018年6月经营概况：金额、订单数、客单价",
        "intent": "month_overview", "params": {"a": "2018-06"},
    },
    "late_rate_2017_11": {
        "question": "2017年11月配送超时情况",
        "intent": "late_rate_month", "params": {"a": "2017-11"},
    },
    "category_top10": {
        "question": "全期品类销售贡献Top10",
        "intent": "category_top", "params": {"n": 10},
    },
    "grain_orders_vs_logistics_view": {
        "question": "订单数为什么和物流视图行数不一样？",
        "intent": "grain_discipline", "params": {},
    },
    "sparse_month_2016_09": {
        "question": "2016年9月（稀疏月）商品金额",
        "intent": "month_overview", "params": {"a": "2016-09"},
    },
    "missing_month_2016_11_mom": {
        "question": "2016年10月到11月的环比",
        "intent": "month_pair_compare", "params": {"a": "2016-10", "b": "2016-11"},
    },
    "untranslated_and_unknown": {
        "question": "未翻译品类和UNKNOWN怎么处理？",
        "intent": "category_named", "params": {},
    },
    "category_totals_m11": {
        "question": "delivered口径全期品类总数与UNKNOWN金额",
        "intent": "category_share_sum", "params": {},
    },
    "category_ranking_diagnostic": {
        "question": "诊断口径（全状态）全期品类金额排名Top10",
        "intent": "category_diagnostic_allstatus", "params": {"n": 10},
    },
    "compare_2018_05_06": {
        "question": "比较2018年5月与6月商品金额和环比",
        "intent": "month_pair_compare", "params": {"a": "2018-05", "b": "2018-06"},
    },
}

METRIC_BY_INTENT = {
    "month_pair_compare": ["m01_monthly_goods_revenue_delivered_brl",
                           "m10_sales_mom_pct_goods_revenue",
                           "m11_category_sales_contribution"],
    "month_overview": ["m01_monthly_goods_revenue_delivered_brl", "m02_valid_delivered_orders",
                       "m04_avg_order_value_delivered_brl",
                       "m10_sales_mom_pct_goods_revenue"],
    "late_rate_month": ["m13_delivery_late_rate_naturaldays"],
    "category_top": ["m11_category_sales_contribution"],
    "category_named": ["m11_category_sales_contribution"],
    "category_share_sum": ["m11_category_sales_contribution"],
    "category_diagnostic_allstatus": [],  # 诊断口径：不映射 M11 指标 ID
    "grain_discipline": ["m02_valid_delivered_orders", "m13_delivery_late_rate_naturaldays"],
}


@dataclass
class AnalysisResult:
    question_key: str
    question: str
    intent: str
    params: dict
    executions: list = field(default_factory=list)  # each: {sql, guard, columns, rows, elapsed_ms}
    metrics_used: list = field(default_factory=list)
    versions: dict = field(default_factory=dict)
    registry_used: dict = field(default_factory=dict)
    exclusions: list = field(default_factory=list)
    model_invoked: bool = False
    call_chain: list = field(default_factory=list)


class MonthlyAnalyzer:
    def __init__(self, registry_dir: Path | None = None, state_dir: Path | None = None):
        self.registry_dir = registry_dir
        self.state_dir = state_dir
        self.reg = load_registries(registry_dir, state_dir)
        self.call_chain = ["MonthlyAnalyzer.load_registries(doris_client.load_registries)",
                           "doris_client.execute_approved(sql_guard.validate_sql→app账户执行)",
                           "doris_client.snapshot_versions(before/after)"]

    def _run(self, result: AnalysisResult, sql: str, row_cap: int = 2000) -> dict:
        r = execute_approved(sql, row_cap=row_cap, registry_dir=self.registry_dir,
                             state_dir=self.state_dir)
        result.executions.append({"sql": sql, "guard": r.guard, "columns": r.columns,
                                  "rows": [list(map(lambda x: str(x) if x is not None else None, row))
                                           for row in r.rows],
                                  "elapsed_ms": r.elapsed_ms})
        result.versions = {"before": r.versions["before"], "after": r.versions["after"]}
        result.registry_used = r.registry_used
        return r

    def answer(self, question_key: str) -> AnalysisResult:
        q = QUESTION_CATALOG.get(question_key)
        if q is None:
            raise ClientRefused("QUESTION_NOT_IN_CATALOG", question_key)
        res = AnalysisResult(question_key=question_key, question=q["question"],
                             intent=q["intent"], params=dict(q["params"]))
        res.metrics_used = METRIC_BY_INTENT.get(q["intent"], [])
        res.call_chain = list(self.call_chain)
        intent = q["intent"]
        p = q["params"]
        if intent == "month_pair_compare":
            a, b = _ym(p["a"]), _ym(p["b"])
            self._run(res, SQL_MONTH_PAIR % {"a": f"'{a}'", "b": f"'{b}'"})
            self._run(res, SQL_CATEGORY_MONTH % {"a": f"'{a}'"}, row_cap=200)
            self._run(res, SQL_CATEGORY_MONTH % {"a": f"'{b}'"}, row_cap=200)
            res.exclusions += [SCOPE_NOTES["m10_policy"], SCOPE_NOTES["category_monthly"],
                               SCOPE_NOTES["view_scope"], SCOPE_NOTES["untranslated"],
                               SCOPE_NOTES["ranking_diagnostic"]]
        elif intent == "month_overview":
            a = _ym(p["a"])
            self._run(res, SQL_MONTH_OVERVIEW % {"a": f"'{a}'"})
            res.exclusions += [SCOPE_NOTES["m10_policy"], SCOPE_NOTES["avg_order_value_raw"],
                               SCOPE_NOTES["view_scope"], SCOPE_NOTES["grain_orders"]]
        elif intent == "late_rate_month":
            a = _ym(p["a"])
            self._run(res, SQL_LATE_MONTH % {"a": f"'{a}'"})
            res.exclusions += [SCOPE_NOTES["excluded_8"], SCOPE_NOTES["grain_orders"],
                               SCOPE_NOTES["view_scope"]]
        elif intent == "category_top":
            n = _lim(int(p["n"]))
            self._run(res, SQL_CATEGORY_FULL % {"n": n})
            res.exclusions += [SCOPE_NOTES["category_monthly"], SCOPE_NOTES["untranslated"],
                               SCOPE_NOTES["view_scope"], SCOPE_NOTES["ranking_diagnostic"]]
        elif intent == "category_named":
            self._run(res, SQL_CATEGORY_NAMED)
            res.exclusions += [SCOPE_NOTES["untranslated"], SCOPE_NOTES["category_monthly"]]
        elif intent == "category_share_sum":
            self._run(res, SQL_CATEGORY_TOTALS)
            res.exclusions += [SCOPE_NOTES["category_monthly"], SCOPE_NOTES["ranking_diagnostic"]]
        elif intent == "category_diagnostic_allstatus":
            n = _lim(int(p.get("n", 10)))
            self._run(res, SQL_DIAG_RANKING_ALLSTATUS % {"n": n})
            res.exclusions += [SCOPE_NOTES["ranking_diagnostic"], SCOPE_NOTES["untranslated"]]
        elif intent == "grain_discipline":
            self._run(res, SQL_GRAIN_CHECK)
            self._run(res, SQL_MONTH_PAIR % {"a": "'2018-06'", "b": "'2018-07'"})
            res.exclusions += [SCOPE_NOTES["grain_orders"], SCOPE_NOTES["excluded_8"],
                               SCOPE_NOTES["view_scope"]]
        else:
            raise ClientRefused("INTENT_TEMPLATE_MISSING", intent)
        return res

    def render_markdown(self, res: AnalysisResult) -> str:
        ru = res.registry_used
        v = res.versions.get("before", {})
        lines = [f"# 受控经营问答：{res.question}", "",
                 f"- question_key：`{res.question_key}`；intent：`{res.intent}`；model_invoked："
                 f"`{res.model_invoked}`（固定模板，无模型参与；调用链：{' → '.join(res.call_chain)}）",
                 f"- 数据版本：`{v.get('active_data_version')}`；物理库：`{v.get('physical_db')}`；"
                 f"gate：`{v.get('gate_state')}`/journal：`{v.get('journal_state')}`（查询前后快照一致）",
                 f"- Schema 注册表：`{(ru.get('schema_registry_sha256') or '')[:16]}…`；Metrics 注册表："
                 f"`{(ru.get('metrics_registry_sha256') or '')[:16]}…`；指标契约 sha："
                 f"`{(ru.get('metrics_config_sha256') or '')[:16]}…`；解析器：sqlglot "
                 f"{res.executions[0]['guard']['guard_version']}",
                 f"- 使用指标：{', '.join('`%s`' % m for m in res.metrics_used)}", "", "## SQL 与结果", ""]
        for e in res.executions:
            lines += ["```sql", e["sql"], "```", ""]
            hdr = "| " + " | ".join(e["columns"]) + " |"
            sep = "|" + "|".join(["---"] * len(e["columns"])) + "|"
            lines.append(hdr)
            lines.append(sep)
            for row in e["rows"]:
                lines.append("| " + " | ".join("NULL" if c is None else str(c) for c in row) + " |")
            lines.append("")
        if (res.intent == "month_pair_compare" and len(res.executions) >= 3
                and res.executions[1]["columns"]
                and "category" in res.executions[1]["columns"]):
            # 展示层：由两月已查询结果计算的品类占比变化（display-only；金标不依赖）
            ca = {r[res.executions[1]["columns"].index("category")]:
                  Decimal(r[res.executions[1]["columns"].index("share")]) for r in res.executions[1]["rows"]}
            cb = {r[res.executions[2]["columns"].index("category")]:
                  Decimal(r[res.executions[2]["columns"].index("share")]) for r in res.executions[2]["rows"]}
            delta = sorted(((c, (cb.get(c, Decimal(0)) - ca.get(c, Decimal(0))) * 100)
                            for c in set(ca) | set(cb)),
                           key=lambda kv: abs(kv[1]), reverse=True)[:10]
            lines += ["### 品类占比变化 Δshare（百分点；display-only，由两月查询结果计算）", "",
                      "| category | Δshare_pp |", "|---|---|"]
            for c, d in delta:
                lines.append(f"| {c} | {d.quantize(Decimal('0.0001'))} |")
            lines.append("")
        lines += ["## 口径与排除说明", ""]
        for x in res.exclusions:
            lines.append(f"- {x}")
        lines.append("")
        lines.append("> 本报告由固定模板真实执行 Doris 生成；数字以当前 active 数据版本为准；"
                     "期望值对账见 tests/monthly_analysis（金标源=已批工件，非模板自产）。")
        return "\n".join(lines) + "\n"


def catalog() -> dict:
    return {k: {"question": v["question"], "intent": v["intent"]} for k, v in QUESTION_CATALOG.items()}
