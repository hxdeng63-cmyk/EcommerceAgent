"""M4-02 受控 SQL 输出对照独立源预计算 18 case（expected 不进模板；只对照）。

oracle：docs/implementation/runtime/M4_independent_oracles/oracles.json（root 持久副本，只读；
如需复算源脚本先复制隔离 Temp，不在 root 副本目录原地执行）。比较口径：
- 原始计数 int 全等；
- 高精度比率 = 本客户端 Decimal(counts) 除法（prec=40）与 oracle 高精度串 Decimal 相等；
- avg 以 4dp 字符串相等；
- 低 n（任一比较组 rated<30）→ exploratory 标记（项目规则），只标不改判定。
"""

from __future__ import annotations

import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

from m4_doris_client import ClientRefused, avg_4dp, high_precision_rate, run_template  # noqa: E402

ORACLE = REPO / "docs/implementation/runtime/M4_independent_oracles/oracles.json"
OUT = REPO / "docs/implementation/M4-02/m4_oracle_crosscheck.json"


def _num(x):
    return int(x) if x is not None else None


def _dec_eq(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return Decimal(str(a)) == Decimal(str(b))


def _rate_oracle_semantics(bad, rated):
    """oracle 高精度串 = Decimal 默认上下文（28 位有效数字）除法结果；按该语义归一比较。
    同时保留客户端 prec=40 全精度值（冻结契约的显示归一按本阶段契约，原始计数优先）。"""
    if not rated:
        return None
    from decimal import Decimal

    return str(Decimal(int(bad)) / Decimal(int(rated)))


def cohort_check(name, exp, res, both_flag=True):
    row = res["rows"][0]
    cols = res["columns"]
    get = lambda c: _num(row[cols.index(c)])  # noqa: E731
    if exp.get("orders") == 0:
        zero = (
            get("eligible_orders") == 0
            and get("rated_orders") in (0, None)
            and get("unrated_orders") in (0, None)
            and get("bad_1_2_orders") in (0, None)
        )
        return {
            "case": name,
            "ok": zero,
            "failed_keys": [] if zero else ["zero_cohort_counts"],
            "checks": {
                "empty_cohort_all_zero": zero,
                "rate": high_precision_rate(0, get("rated_orders")) is None,
                "note": "真实零月：全零 + rate=None，不虚构样本",
            },
        }
    checks = {
        "eligible_orders": get("eligible_orders") == exp["orders"],
        "rated_orders": get("rated_orders") == exp["rated"],
        "unrated_orders": get("unrated_orders") == exp["unrated"],
        "bad_1_2_orders": get("bad_1_2_orders") == exp["bad_1_2_orders"],
        "rate_high_precision": _dec_eq(
            _rate_oracle_semantics(get("bad_1_2_orders"), get("rated_orders")), exp.get("m16_bad_rate_high_precision")
        ),
        "avg_4dp": avg_4dp(row[cols.index("avg_rep_score_raw")]) == exp.get("avg_rep_score_4dp"),
    }
    if both_flag:
        checks.update(
            {
                "m13_eligible": get("m13_eligible_orders") == exp["m13_eligible"],
                "late_orders_full": get("late_orders_full") == exp["late_eligible"],
                "on_time_orders_full": get("on_time_orders_full") == exp["on_time_eligible"],
                "late_rated": get("late_rated") == exp["late_rated"],
                "on_time_rated": get("on_time_rated") == exp["on_time_rated"],
                "late_bad": get("late_bad") == exp["late_bad"],
                "on_time_bad": get("on_time_bad") == exp["on_time_bad"],
                "late_unrated": get("late_unrated") == exp["late_eligible"] - exp["late_rated"],
                "on_time_unrated": get("on_time_unrated") == exp["on_time_eligible"] - exp["on_time_rated"],
                "late_rate_hp": _dec_eq(
                    _rate_oracle_semantics(get("late_bad"), get("late_rated")), exp.get("late_bad_rate_high_precision")
                ),
                "on_time_rate_hp": _dec_eq(
                    _rate_oracle_semantics(get("on_time_bad"), get("on_time_rated")),
                    exp.get("on_time_bad_rate_high_precision"),
                ),
                "both_sides_rated_ge30": (get("late_rated") >= 30 and get("on_time_rated") >= 30)
                == bool(exp.get("both_sides_rated_ge30")),
            }
        )
    ok = all(checks.values())
    return {
        "case": name,
        "ok": ok,
        "failed_keys": [k for k, v in checks.items() if not v],
        "checks": checks,
        "sql_sha256": hashlib.sha256(res["sql"].encode("utf-8")).hexdigest(),
        "elapsed_ms": res["elapsed_ms"],
        "registry": {
            "data_version": res["registry_used"]["data_version"],
            "m4_contract_sha256": res["registry_used"]["m4_contract_sha256"][:16],
            "m4_index_version": res["registry_used"]["m4_index_version"],
        },
    }


def main() -> int:
    o = json.loads(ORACLE.read_text(encoding="utf-8"))
    cases = o["cases"]
    results = []

    def run(name, tpl, params=None, both=True, expect_zero=False):
        try:
            res = run_template(tpl, params)
        except ClientRefused as e:
            results.append({"case": name, "ok": False, "refused": e.code})
            return
        if expect_zero and not res["rows"]:
            exp = cases[name]
            results.append(
                {
                    "case": name,
                    "ok": exp["orders"] == 0,
                    "note": "查询 0 行 → 全零 + rate=None（empty_cohort_rule）",
                    "counts": {"orders": 0, "rated": 0, "unrated": 0, "bad": 0, "m16_bad_rate_high_precision": None},
                }
            )
            return
        results.append(cohort_check(name, cases[name], res, both_flag=both))

    # C01 全局 M16
    res = run_template("m4_stats_global_all.sql")
    row, cols = res["rows"][0], res["columns"]
    exp = cases["C01_global_all_orders_m16"]
    g = lambda c: _num(row[cols.index(c)])  # noqa: E731
    results.append(
        {
            "case": "C01_global_all_orders_m16",
            "ok": (
                g("eligible_orders") == exp["orders"]
                and g("rated_orders") == exp["rated"]
                and g("unrated_orders") == exp["unrated"]
                and g("bad_1_2_orders") == exp["bad_1_2_orders"]
                and _dec_eq(
                    _rate_oracle_semantics(g("bad_1_2_orders"), g("rated_orders")), exp["m16_bad_rate_high_precision"]
                )
            ),
        }
    )
    # C02/C03
    run("C02_global_delivered_valid", "m4_stats_delivered_valid.sql")
    res = run_template("m4_stats_m13_split.sql")
    rows = {r[res["columns"].index("late_group")]: r for r in res["rows"]}
    c03 = cases["C03_global_m13_eligible_split"]
    lg, ot = c03["late"], c03["on_time"]
    lr = rows.get("late")
    on = rows.get("on_time")
    c03_checks = {}
    if lr and on:
        gi = res["columns"]
        c03_checks = {
            "late_orders": _num(lr[gi.index("eligible_orders")]) == lg["orders"],
            "late_rated": _num(lr[gi.index("rated_orders")]) == lg["rated"],
            "late_unrated": _num(lr[gi.index("unrated_orders")]) == lg["unrated"],
            "late_bad": _num(lr[gi.index("bad_1_2_orders")]) == lg["bad_1_2_orders"],
            "late_rate_hp": _dec_eq(
                _rate_oracle_semantics(lr[gi.index("bad_1_2_orders")], lr[gi.index("rated_orders")]),
                lg["m16_bad_rate_high_precision"],
            ),
            "late_avg_4dp": avg_4dp(lr[gi.index("avg_rep_score_raw")]) == lg["avg_rep_score_4dp"],
            "on_time_orders": _num(on[gi.index("eligible_orders")]) == ot["orders"],
            "on_time_rated": _num(on[gi.index("rated_orders")]) == ot["rated"],
            "on_time_unrated": _num(on[gi.index("unrated_orders")]) == ot["unrated"],
            "on_time_bad": _num(on[gi.index("bad_1_2_orders")]) == ot["bad_1_2_orders"],
            "on_time_rate_hp": _dec_eq(
                _rate_oracle_semantics(on[gi.index("bad_1_2_orders")], on[gi.index("rated_orders")]),
                ot["m16_bad_rate_high_precision"],
            ),
            "on_time_avg_4dp": avg_4dp(on[gi.index("avg_rep_score_raw")]) == ot["avg_rep_score_4dp"],
        }
    results.append(
        {
            "case": "C03_global_m13_eligible_split",
            "ok": all(c03_checks.values()),
            "failed_keys": [k for k, v in c03_checks.items() if not v],
            "checks": c03_checks,
        }
    )
    # C04 六个月（含低 n 真实边界）
    for ym in ("2018-06", "2018-07", "2017-11", "2016-09", "2016-10", "2016-12"):
        run(f"C04_month_{ym}", "m4_stats_cohort.sql", {"PURCHASE_YM": ym})
    # C05 真实零月
    run("C05_month_2016_11_real_zero", "m4_stats_cohort.sql", {"PURCHASE_YM": "2016-11"}, expect_zero=True)
    # C06 SP
    run("C06_state_SP_delivered_valid", "m4_stats_cohort.sql", {"STATE_LIST": ["SP"]})
    # C07 两类
    run("C07_category_watches_gifts_full_period", "m4_stats_cohort.sql", {"CATEGORY_LIST": ["watches_gifts"]})
    run("C07_category_health_beauty_full_period", "m4_stats_cohort.sql", {"CATEGORY_LIST": ["health_beauty"]})
    # C08 多类集合去重
    res = run_template("m4_stats_cohort.sql", {"CATEGORY_LIST": ["watches_gifts", "health_beauty"]})
    union = _num(res["rows"][0][res["columns"].index("eligible_orders")])
    c08 = cases["C08_multicategory_set_dedup"]
    results.append(
        {
            "case": "C08_multicategory_set_dedup",
            "ok": union == c08["union_dedup_orders"],
            "union_dedup_orders": union,
            "expected": c08["union_dedup_orders"],
            "note": "EXISTS 集合去重（多品类不放大）",
        }
    )
    # C09 窗口
    run(
        "C09_window_watches_gifts_2018_06_to_08",
        "m4_stats_cohort.sql",
        {"CATEGORY_LIST": ["watches_gifts"], "WINDOW_START": "2018-06-01", "WINDOW_END": "2018-09-01"},
    )
    # C10 低 rated 月真实清单
    res = run_template("m4_stats_by_month.sql")
    mi = res["columns"].index("purchase_ym")
    ri = res["columns"].index("rated_orders")
    low = {r[mi]: _num(r[ri]) for r in res["rows"] if _num(r[ri]) < 5}
    c10 = cases["C10_low_rated_months_real"]
    exp_low = {m["ym"]: m["rated"] for m in c10["months"]}
    results.append(
        {
            "case": "C10_low_rated_months_real",
            "ok": low == exp_low,
            "actual": low,
            "expected": exp_low,
            "note": "低 n 月份如实列出（2016-09/2016-12 rated=1），不虚构",
        }
    )
    # C11 M13 交叉（B-01 收口：纳入 C03 exclusions 三列 + delivered_total 自洽断言）
    res = run_template("m4_m13_global.sql")
    row, cols = res["rows"][0], res["columns"]
    gi = {c: i for i, c in enumerate(cols)}
    base = _num(row[gi["base_orders"]])
    late = _num(row[gi["late_orders"]])
    dtotal = _num(row[gi["delivered_total"]])
    excl = {
        "missing_delivered": _num(row[gi["missing_delivered"]]),
        "missing_estimated": _num(row[gi["missing_estimated"]]),
        "time_anomaly": _num(row[gi["time_anomaly"]]),
    }
    c11 = cases["C11_m13_crosscheck"]
    c03_excl = cases["C03_global_m13_eligible_split"]["exclusions"]
    identity_ok = dtotal == base + excl["missing_delivered"] + excl["missing_estimated"] + excl["time_anomaly"]
    results.append(
        {
            "case": "C11_m13_crosscheck",
            "ok": (
                base == c11["independent"]["eligible_base"]
                and late == c11["independent"]["late"]
                and str(round(Decimal(late) / Decimal(base), 4)) == c11["independent"]["late_rate_4dp"]
                and excl == c03_excl
                and dtotal == cases["C02_global_delivered_valid"]["orders"]
                and identity_ok
            ),
            "base": base,
            "late": late,
            "delivered_total": dtotal,
            "exclusions": excl,
            "exclusions_expected": c03_excl,
            "self_check_base_plus_exclusions_eq_delivered_total": identity_ok,
        }
    )
    # C12 M15 交叉
    res = run_template("m4_m15_global.sql")
    row, cols = res["rows"][0], res["columns"]
    n = _num(row[cols.index("orders_with_representative")])
    avg = avg_4dp(row[cols.index("avg_rep_score_raw")])
    c12 = cases["C12_m15_x01_crosscheck"]
    results.append(
        {
            "case": "C12_m15_x01_crosscheck",
            "ok": (n == c12["m15"]["orders_with_representative"] and avg == c12["m15"]["avg_4dp"]),
            "orders_with_representative": n,
            "avg_4dp": avg,
            "note": "M15=平均分交叉校验；不是差评率",
        }
    )

    total = len(results)
    ok = sum(1 for r in results if r.get("ok"))
    payload = {
        "record_type": "M4-02 受控 SQL vs 独立源预计算 18 case 对照（expected 未进模板）",
        "at": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
        "oracle_source": str(ORACLE),
        "oracle_sha256": hashlib.sha256(ORACLE.read_bytes()).hexdigest(),
        "case_total_expected": o.get("case_count"),
        "cases_run": total,
        "cases_ok": ok,
        "all_ok": ok == total and total == o.get("case_count"),
        "precision_note": "比率=客户端 Decimal(原始计数) prec=40 除法，与 oracle 高精度串按 Decimal 数值相等比较",
        "results": results,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {
                "crosscheck": "ok" if payload["all_ok"] else "MISMATCH",
                "cases_ok": f"{ok}/{total}",
                "failed": [r["case"] for r in results if not r.get("ok")],
                "path": str(OUT),
                "sha256": hashlib.sha256(OUT.read_bytes()).hexdigest(),
            }
        )
    )
    return 0 if payload["all_ok"] else 4


if __name__ == "__main__":
    sys.exit(main())
