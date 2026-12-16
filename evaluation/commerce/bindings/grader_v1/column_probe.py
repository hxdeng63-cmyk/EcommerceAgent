# -*- coding: utf-8 -*-
"""M5-07 grader_v1 冻结前列形状探针（所有权：evaluation/commerce/bindings/grader_v1/，新文件）。

目的：把 grader 绑定的 12 个月度目录键 execution 列形状从「模板静态推导」升级为
「真实引擎实返证据」——首轮正式执行前消除列形状映射风险（C17 v2 遗留步骤）。

纪律：
- 只读：经已批 doris_client.execute_approved（guard+版本治理+app 账户），read 超时 30s；
- SQL 文本全部 import services/monthly_analysis 固定模板常量（零复制、零改写、零拼接用户输入）；
- 参数 substitution 与 MonthlyAnalyzer.answer 逐 intent 一致（同常量同 % 填充）；
- 每查询 LIMIT ≤2，row_cap=2；输出仅列名/row0/耗时/数据版本——不导出业务数据集；
- 本文件+证据 JSON 进 freeze manifest；正式 runner 首轮仍逐例复核实际 columns 与证据一致
  （漂移→该例 sql_numbers 映射失效，如实记录，不静默改映射）。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
for p in (str(REPO / "services"), str(REPO / "etl")):
    if p not in sys.path:
        sys.path.insert(0, p)

import monthly_analysis as ma  # noqa: E402
from doris_client import ClientRefused, execute_approved  # noqa: E402

# 与 monthly_analysis.MonthlyAnalyzer.answer 完全一致的 intent→(SQL, row_cap) 序列
PROBE_PLAN = {
    "compare_2018_06_07": [("SQL_MONTH_PAIR", {"a": "'2018-06'", "b": "'2018-07'"}, 10),
                            ("SQL_CATEGORY_MONTH", {"a": "'2018-06'"}, 200),
                            ("SQL_CATEGORY_MONTH", {"a": "'2018-07'"}, 200)],
    "month_overview_2018_06": [("SQL_MONTH_OVERVIEW", {"a": "'2018-06'"}, 2)],
    "late_rate_2017_11": [("SQL_LATE_MONTH", {"a": "'2017-11'"}, 2)],
    "category_top10": [("SQL_CATEGORY_FULL", {"n": "10"}, 10)],
    "untranslated_and_unknown": [("SQL_CATEGORY_NAMED", {}, 10)],
    "category_totals_m11": [("SQL_CATEGORY_TOTALS", {}, 2)],
    "category_ranking_diagnostic": [("SQL_DIAG_RANKING_ALLSTATUS", {"n": "10"}, 10)],
    "grain_orders_vs_logistics_view": [("SQL_GRAIN_CHECK", {}, 2),
                                        ("SQL_MONTH_PAIR", {"a": "'2018-06'", "b": "'2018-07'"}, 10)],
    "why_2018_08_not_comparable": [("SQL_MONTH_PAIR", {"a": "'2018-07'", "b": "'2018-08'"}, 10),
                                    ("SQL_CATEGORY_MONTH", {"a": "'2018-07'"}, 200),
                                    ("SQL_CATEGORY_MONTH", {"a": "'2018-08'"}, 200)],
    "sparse_month_2016_09": [("SQL_MONTH_OVERVIEW", {"a": "'2016-09'"}, 2)],
    "missing_month_2016_11_mom": [("SQL_MONTH_PAIR", {"a": "'2016-10'", "b": "'2016-11'"}, 10),
                                   ("SQL_CATEGORY_MONTH", {"a": "'2016-10'"}, 200),
                                   ("SQL_CATEGORY_MONTH", {"a": "'2016-11'"}, 200)],
    "compare_2018_05_06": [("SQL_MONTH_PAIR", {"a": "'2018-05'", "b": "'2018-06'"}, 10),
                            ("SQL_CATEGORY_MONTH", {"a": "'2018-05'"}, 200),
                            ("SQL_CATEGORY_MONTH", {"a": "'2018-06'"}, 200)],
}


def main(out_path: Path) -> int:
    evidence = {"record_type": "M5-07 grader_v1 冻结前列形状探针（真实只读执行；LIMIT≤2/row_cap=2）",
                 "probe_source": "evaluation/commerce/bindings/grader_v1/column_probe.py",
                 "sql_template_source": "services/monthly_analysis.py 固定模板常量（import 复用，零复制）",
                 "captured_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
                 "intents": {}}
    failures = []
    for key, plan in PROBE_PLAN.items():
        intent = ma.QUESTION_CATALOG[key]["intent"]
        execs = []
        for tpl_name, params, cap in plan:
            sql = getattr(ma, tpl_name) % params
            t0 = time.perf_counter()
            try:
                r = execute_approved(sql, row_cap=cap, timeout_s=30)
            except ClientRefused as e:
                failures.append({"key": key, "tpl": tpl_name, "code": e.code})
                execs.append({"template": tpl_name, "error_code": e.code})
                continue
            execs.append({"template": tpl_name,
                           "columns": list(r.columns),
                           "row_count_capped": len(r.rows),
                           "row0": [None if c is None else str(c) for c in (r.rows[0] if r.rows else [])],
                           "elapsed_ms": int((time.perf_counter() - t0) * 1000),
                           "data_version": r.registry_used.get("data_version")})
        evidence["intents"][key] = {"intent": intent, "executions": execs}
    evidence["failures"] = failures
    evidence["ok"] = not failures
    out_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": evidence["ok"], "intents": len(evidence["intents"]),
                       "failures": len(failures), "out": str(out_path)}, ensure_ascii=False))
    return 0 if evidence["ok"] else 1


if __name__ == "__main__":
    out = HERE / "column_shapes_evidence.json"
    if out.exists():
        raise SystemExit(f"refusing to overwrite existing evidence: {out}")
    sys.exit(main(out))
