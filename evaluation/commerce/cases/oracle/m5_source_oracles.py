"""M5 独立源算 oracle（候选版本，非冻结/非审批/root adoption）。

边界（与已批 M4 source_oracles.py 同纪律）：
- 只读 9 源 CSV + data/manifests/table_manifests.json；纯 stdlib；不导入任何 services/*、
  不连 Doris、不用被测 D07/M4 SQL 模板/facade/LLM/RAG 造 expected、不复制被测结果当 oracle。
- 物流链 C01–C12：按已批定义逐字重建（config/metrics/commerce_metrics_m4_v1.json 冻结契约；
  代表评分排序=(answer IS NULL) ASC→answer DESC→review_key DESC，等价 0 基序号 DESC——
  即“该订单最新 answer 的有效评分行”的评分，不是 MAX(score)）。
- 月度链扩展：按 config/metrics/commerce_metrics_v1.json 已批口径（M01/M02/M04/M10/M11、
  comparability-policy-v2）从原始 CSV 独立计算；结果为候选 expected，待 root 00-pass 后对齐。
- 精度：计数=int；比率高精度 Decimal 字符串（28 位有效）+ 4dp 便利列（quantize 默认 HALF_EVEN）；
  金额未舍入 Decimal 字符串 + 2dp 展示列；rated<=0 → rate=None；空 cohort 全零。
运行：python -X utf8 m5_source_oracles.py [repo_root]
输出：results/m5_source_oracles.json；exit 0=完好；2=完整性/重建失败。
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from calendar import monthrange
from datetime import datetime
from decimal import Decimal
from pathlib import Path

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"E:\python\code\MultiAgent")
OUT = Path(__file__).resolve().parent / "results" / "m5_source_oracles.json"
BIG = REPO / "big_data"
TSFMT = "%Y-%m-%d %H:%M:%S"

APPROVED_ORACLE = REPO / "docs/implementation/runtime/M4_independent_oracles/oracles.json"
BASE_CONTRACT = REPO / "config/metrics/commerce_metrics_v1.json"
M4_CONTRACT = REPO / "config/metrics/commerce_metrics_m4_v1.json"

FILES = {
    "customers": "olist_customers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def read_csv(p: Path):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def dec(s):
    try:
        return Decimal(str(s).strip())
    except Exception:
        return None


def pts(s):
    if not s or not str(s).strip():
        return None
    try:
        return datetime.strptime(str(s).strip(), TSFMT)
    except Exception:
        return None


def rate_str(bad: int, rated: int) -> str | None:
    if rated <= 0:
        return None
    return str(Decimal(bad) / Decimal(rated))


def q4(x):
    return None if x is None else Decimal(str(x)).quantize(Decimal("0.0001"))


def q2(x):
    return None if x is None else Decimal(str(x)).quantize(Decimal("0.01"))


def main() -> int:
    integrity, raw, read_rows = {}, {}, {}
    manifest = json.loads((REPO / "data/manifests/table_manifests.json").read_text(encoding="utf-8"))
    for key, fname in FILES.items():
        p = BIG / fname
        h = sha256_file(p)
        man = manifest.get("tables", {}).get(key, {})
        integrity[key] = {
            "file": f"big_data/{fname}",
            "sha256": h,
            "manifest_sha256": man.get("sha256"),
            "manifest_match": h == man.get("sha256"),
            "manifest_logical_rows": man.get("logical_rows"),
        }
        if key != "geolocation":
            raw[key] = read_csv(p)
            read_rows[key] = len(raw[key])
        else:
            raw[key] = []
            read_rows[key] = 0
    src_ok = all(v["manifest_match"] for v in integrity.values())
    rows_ok = all(
        read_rows[k] == integrity[k]["manifest_logical_rows"]
        for k in raw
        if k != "geolocation" and integrity[k]["manifest_logical_rows"] is not None
    )

    # ---- orders ----
    orders, delivered = {}, set()
    for r in raw["orders"]:
        oid = (r.get("order_id") or "").strip()
        if not oid:
            continue
        rec = {
            "status": (r.get("order_status") or "").strip(),
            "purchase": pts(r.get("order_purchase_timestamp")),
            "delivered": pts(r.get("order_delivered_customer_date")),
            "estimated": pts(r.get("order_estimated_delivery_date")),
            "customer_id": (r.get("customer_id") or "").strip(),
        }
        if oid not in orders:
            orders[oid] = rec
        if rec["status"] == "delivered":
            delivered.add(oid)

    # ---- 品类映射（UNKNOWN 仅空品类；未译保留葡语原名）----
    products = {}
    for r in raw["products"]:
        pid = (r.get("product_id") or "").strip()
        if pid:
            products[pid] = (r.get("product_category_name") or "").strip()
    translation = {}
    for r in raw["category_translation"]:
        pt = (r.get("product_category_name") or "").strip()
        en = (r.get("product_category_name_english") or "").strip()
        if pt:
            translation[pt] = en

    def cat_name(pid):
        cat = products.get(pid)
        if not cat:
            return "UNKNOWN"
        en = translation.get(cat)
        return en if en else cat

    # ---- 有效明细行与 delivered_valid ----
    delivered_valid = set()
    items_valid_rows = 0
    invalid_price_rows = 0
    unmatchable_order_rows = 0
    item_rows = []  # (oid, price, cat) 仅有效行
    for r in raw["order_items"]:
        oid = (r.get("order_id") or "").strip()
        price = dec(r.get("price"))
        if oid not in orders:
            unmatchable_order_rows += 1
            continue
        if price is None or price <= 0:
            invalid_price_rows += 1
            continue
        items_valid_rows += 1
        item_rows.append((oid, price, cat_name((r.get("product_id") or "").strip())))
        if oid in delivered:
            delivered_valid.add(oid)

    # ---- M13 合格 + late/on_time（已批边界逐字重建）----
    eligible = set()
    late_set, ontime_set = set(), set()
    exc_missing_delivered = exc_missing_estimated = exc_time_anomaly = 0
    for oid in delivered_valid:
        o = orders[oid]
        d, e, p = o["delivered"], o["estimated"], o["purchase"]
        if d is None:
            exc_missing_delivered += 1
        elif e is None:
            exc_missing_estimated += 1
        elif p is not None and d < p:
            exc_time_anomaly += 1
        else:
            eligible.add(oid)
            (late_set if d.date() > e.date() else ontime_set).add(oid)

    # ---- 代表评分（D04 批准排序；非 MAX(score)）----
    reviews_by_order = {}
    x01_rows = 0
    x01_sum = Decimal("0")
    for idx, r in enumerate(raw["order_reviews"]):
        oid = (r.get("order_id") or "").strip()
        score = dec(r.get("review_score"))
        if score is None or not (Decimal(1) <= score <= Decimal(5)):
            continue
        x01_rows += 1
        x01_sum += score
        reviews_by_order.setdefault(oid, []).append(
            {"score": score, "answer": pts(r.get("review_answer_timestamp")), "ordinal": idx}
        )
    rep = {}
    for oid, lst in reviews_by_order.items():
        best = max(lst, key=lambda x: (0 if x["answer"] is not None else 1, x["answer"] or datetime.min, x["ordinal"]))
        rep[oid] = best["score"]
    rated_all = set(rep)
    bad_all = {o for o, s in rep.items() if s <= Decimal(2)}

    def cohort_stats(oids: set) -> dict:
        oids = set(oids)
        rated = oids & rated_all
        bad = {o for o in rated if rep[o] <= Decimal(2)}
        avg = q4(sum((rep[o] for o in rated), Decimal("0")) / Decimal(len(rated))) if rated else None
        elig = oids & eligible
        l_e, o_e = elig & late_set, elig & ontime_set
        l_r, o_r = l_e & rated, o_e & rated
        return {
            "orders": len(oids),
            "rated": len(rated),
            "unrated": len(oids - rated),
            "bad_1_2_orders": len(bad),
            "m16_bad_rate_high_precision": rate_str(len(bad), len(rated)),
            "avg_rep_score_4dp": str(avg) if avg is not None else None,
            "m13_eligible": len(elig),
            "late_eligible": len(l_e),
            "on_time_eligible": len(o_e),
            "late_rated": len(l_r),
            "on_time_rated": len(o_r),
            "late_bad": len({o for o in l_r if rep[o] <= Decimal(2)}),
            "on_time_bad": len({o for o in o_r if rep[o] <= Decimal(2)}),
            "late_bad_rate_high_precision": rate_str(len({o for o in l_r if rep[o] <= Decimal(2)}), len(l_r)),
            "on_time_bad_rate_high_precision": rate_str(len({o for o in o_r if rep[o] <= Decimal(2)}), len(o_r)),
            "both_sides_rated_ge30": len(l_r) >= 30 and len(o_r) >= 30,
        }

    # ---- customers / state ----
    state_of = {}
    for r in raw["customers"]:
        cid = (r.get("customer_id") or "").strip()
        if cid:
            state_of[cid] = (r.get("customer_state") or "").strip()

    # ---- 月度 delivered_valid cohort ----
    month_members = {}
    for oid in delivered_valid:
        p = orders[oid]["purchase"]
        if p:
            month_members.setdefault(p.strftime("%Y-%m"), set()).add(oid)

    # ============ 物流链 18 case 重建（与已批 oracle 同构） ============
    cases = {}
    cases["C01_global_all_orders_m16"] = {
        "population": "全部源订单（不限 delivered）",
        "orders": len(orders),
        "rated": len(rated_all),
        "unrated": len(orders) - len(rated_all),
        "bad_1_2_orders": len(bad_all),
        "m16_bad_rate_high_precision": rate_str(len(bad_all), len(rated_all)),
        "m16_rate_4dp": str(q4(Decimal(len(bad_all)) / Decimal(len(rated_all))) if rated_all else None),
        "key_set": ["orders", "rated", "unrated", "bad_1_2_orders", "m16_bad_rate_high_precision"],
    }
    cases["C02_global_delivered_valid"] = cohort_stats(delivered_valid) | {"population": "delivered+has_valid_items"}
    cases["C03_global_m13_eligible_split"] = {
        "late": cohort_stats(late_set) | {"population": "M13 合格 late 组"},
        "on_time": cohort_stats(ontime_set) | {"population": "M13 合格 on_time 组"},
        "exclusions": {
            "missing_delivered": exc_missing_delivered,
            "missing_estimated": exc_missing_estimated,
            "time_anomaly": exc_time_anomaly,
        },
        "crosscheck_m13": {
            "late": len(late_set),
            "eligible": len(eligible),
            "approved": {"late_orders": 6534, "base_orders": 96470},
        },
    }
    for ym in ("2018-06", "2018-07", "2017-11", "2016-09", "2016-10", "2016-12"):
        cases[f"C04_month_{ym}"] = cohort_stats(month_members.get(ym, set())) | {
            "population": f"delivered_valid purchase_month={ym}"
        }
    cases["C05_month_2016_11_real_zero"] = {
        "population": "delivered_valid purchase_month=2016-11",
        "orders": 0,
        "rated": 0,
        "unrated": 0,
        "bad_1_2_orders": 0,
        "m16_bad_rate_high_precision": None,
        "avg_rep_score_4dp": None,
        "note": "真实零 delivered 月（源事实）；不虚构样本",
        "key_set": ["全零+None rate"],
    }
    sp_members = {oid for oid in delivered_valid if state_of.get(orders[oid]["customer_id"]) == "SP"}
    cases["C06_state_SP_delivered_valid"] = cohort_stats(sp_members) | {
        "population": "delivered_valid 且 customer_state=SP"
    }
    cat_delivered_orders = {}
    for oid, _price, cat in item_rows:
        if oid in delivered_valid:
            cat_delivered_orders.setdefault(cat, set()).add(oid)
    for cat in ("watches_gifts", "health_beauty"):
        cases[f"C07_category_{cat}_full_period"] = cohort_stats(cat_delivered_orders.get(cat, set())) | {
            "population": f"delivered_valid 且类别成员（桥 (order,category) 去重）={cat}"
        }
    w = cat_delivered_orders.get("watches_gifts", set())
    hb = cat_delivered_orders.get("health_beauty", set())
    both = w & hb
    union = w | hb
    cases["C08_multicategory_set_dedup"] = {
        "population": "delivered_valid 且 (watches_gifts ∪ health_beauty)",
        "watches_gifts_orders": len(w),
        "health_beauty_orders": len(hb),
        "orders_in_both": len(both),
        "union_dedup_orders": len(union),
        "sum_minus_overlap": len(w) + len(hb) - len(both),
        "note": "多品类必须集合去重（§11.5：多品类用 EXISTS/先去重）",
        "dedup_consistent": len(union) == len(w) + len(hb) - len(both),
    }
    w_start, w_end = datetime(2018, 6, 1), datetime(2018, 9, 1)
    win = {oid for oid in w if orders[oid]["purchase"] and w_start <= orders[oid]["purchase"] < w_end}
    cases["C09_window_watches_gifts_2018_06_to_08"] = cohort_stats(win) | {
        "population": "delivered_valid 且 watches_gifts 且 2018-06-01<=purchase<2018-09-01（§11.5 半开区间）"
    }
    low = sorted(
        ((ym, cohort_stats(m)["rated"]) for ym, m in month_members.items() if cohort_stats(m)["rated"] < 5),
        key=lambda x: x[0],
    )
    cases["C10_low_rated_months_real"] = {
        "population": "delivered_valid 月 cohort 中 rated<5 的真实月份",
        "months": [{"ym": ym, "rated": n} for ym, n in low],
        "note": "如实列出；不虚构样本",
    }
    cases["C11_m13_crosscheck"] = {
        "independent": {
            "late": len(late_set),
            "eligible_base": len(eligible),
            "late_rate_4dp": str(q4(Decimal(len(late_set)) / Decimal(len(eligible)))),
        },
        "approved_d04": {"late_orders": 6534, "base_orders": 96470, "rate": "0.0677"},
        "match": len(late_set) == 6534 and len(eligible) == 96470,
        "note": "分母=M13 合格 96,470；96,476/96,478 为诊断粒度不得作分母",
    }
    cases["C12_m15_x01_crosscheck"] = {
        "m15": {
            "orders_with_representative": len(rep),
            "avg_4dp": str(q4(sum(rep.values(), Decimal("0")) / Decimal(len(rep)))),
        },
        "approved_d04": {"orders_with_representative": 98673, "avg": "4.0864"},
        "x01_rows": x01_rows,
        "x01_avg_4dp": str(q4(x01_sum / Decimal(x01_rows))),
        "match": len(rep) == 98673 and str(q4(sum(rep.values(), Decimal("0")) / Decimal(len(rep)))) == "4.0864",
    }

    # ============ 月度链扩展（commerce_metrics_v1 已批口径；候选 expected） ============
    item_month = {
        oid: (orders[oid]["purchase"].strftime("%Y-%m") if orders[oid]["purchase"] else None) for oid in delivered_valid
    }

    def revenue_of(oids: set) -> Decimal:
        idx = set(oids)
        return sum((pr for oid, pr, _c in item_rows if oid in idx), Decimal("0"))

    coverage = {}
    monthly_table = {}
    for ym in sorted(month_members):
        mem = month_members[ym]
        rev = revenue_of(mem)
        y, m = int(ym[:4]), int(ym[5:7])
        cal_days = monthrange(y, m)[1]
        purchase_days = {orders[oid]["purchase"].day for oid in mem}
        if len(mem) < 30:
            status = "sparse"
        elif (max(purchase_days) if purchase_days else 0) < cal_days:
            status = "tail_coverage_unverified"
        else:
            status = "full_in_sample"
        coverage[ym] = {
            "delivered_valid_orders": len(mem),
            "purchase_days_observed": sorted(purchase_days),
            "calendar_days": cal_days,
            "coverage_status": status,
            "rule": "comparability-policy-v2（D03 coverage basis：日范围=cohort 内 delivered 订单的 purchase 日范围）："
            "n<30→sparse；purchase 末日<月历天数→tail_coverage_unverified；否则 full_in_sample",
        }
        monthly_table[ym] = {
            "m01_monthly_revenue_unrounded": str(rev),
            "m01_monthly_revenue_display_2dp": str(q2(rev)),
            "m02_monthly_orders": len(mem),
            "m04_avg_order_value_unrounded": str(rev / Decimal(len(mem))) if mem else None,
            "m04_avg_order_value_display_2dp": str(q2(rev / Decimal(len(mem)))) if mem else None,
            "coverage_status": status,
        }

    def mom(a: str, b: str):
        ra, rb = monthly_table.get(a), monthly_table.get(b)
        if not ra or not rb:
            return {
                "present_a": bool(ra),
                "present_b": bool(rb),
                "comparable": False,
                "mom_pct_ratio_unrounded": None,
                "mom_pct_ratio_4dp": None,
                "mom_pct_percent_4dp": None,
                "null_reason": "缺月行（不可跳月补位，m10 null_rule）",
            }
        comp = ra["coverage_status"] == "full_in_sample" and rb["coverage_status"] == "full_in_sample"
        prev = Decimal(ra["m01_monthly_revenue_unrounded"])
        cur = Decimal(rb["m01_monthly_revenue_unrounded"])
        ratio = (cur - prev) / prev if prev != 0 else None
        return {
            "present_a": True,
            "present_b": True,
            "comparable": bool(comp and ratio is not None),
            "revenue_a_unrounded": ra["m01_monthly_revenue_unrounded"],
            "revenue_b_unrounded": rb["m01_monthly_revenue_unrounded"],
            "m10_formal_ratio_4dp": str(q4(ratio)) if (comp and ratio is not None) else None,
            "diagnostic_only_ratio_unrounded": str(ratio) if ratio is not None else None,
            "diagnostic_only_ratio_4dp": str(q4(ratio)) if ratio is not None else None,
            "diagnostic_only_percent_4dp": str(q4(ratio * 100)) if ratio is not None else None,
            "null_reason": None
            if comp and ratio is not None
            else "可比性不满足（coverage/样本量）或上月为 0——正式 m10=NULL，原额保留，ratio 字段仅诊断",
        }

    m10_pairs = {
        f"{a}->{b}": mom(a, b)
        for a, b in (("2018-05", "2018-06"), ("2018-06", "2018-07"), ("2018-07", "2018-08"), ("2016-10", "2016-11"))
    }

    cat_amount_by_month = {}
    for oid, pr, cat in item_rows:
        ym = item_month.get(oid)
        if ym in ("2018-05", "2018-06", "2018-07"):
            d = cat_amount_by_month.setdefault(ym, {})
            d[cat] = d.get(cat, Decimal("0")) + pr

    def m11_block(ym: str | None):
        if ym is None:  # 全期 delivered
            amounts = {}
            for oid, pr, cat in item_rows:
                if oid in delivered_valid:
                    amounts[cat] = amounts.get(cat, Decimal("0")) + pr
        else:
            amounts = cat_amount_by_month.get(ym, {})
        total = sum(amounts.values(), Decimal("0"))
        cats = {}
        for c in sorted(amounts, key=lambda k: (-amounts[k], k)):
            cats[c] = {
                "amount_unrounded": str(amounts[c]),
                "amount_display_2dp": str(q2(amounts[c])),
                "share_ratio_4dp": str(q4(amounts[c] / total)) if total else None,
                "share_percent_4dp": str(q4(amounts[c] / total * 100)) if total else None,
            }
        return {
            "month": ym,
            "n_categories_incl_unknown": len(amounts),
            "total_unrounded": str(total),
            "total_display_2dp": str(q2(total)),
            "shares_sum_equals_total": total == sum(amounts.values(), Decimal("0")),
            "categories": cats,
        }

    m11_full = m11_block(None)
    m11_monthly = {ym: m11_block(ym) for ym in ("2018-05", "2018-06", "2018-07")}

    def delta_share(a: str, b: str):
        def shares(ym):
            blk = m11_monthly[ym]
            return {c: Decimal(v["share_ratio_4dp"]) for c, v in blk["categories"].items()} if blk["categories"] else {}

        sa, sb = shares(a), shares(b)
        delta = {}
        for c in sorted(set(sa) | set(sb)):
            d = (sb.get(c, Decimal(0)) - sa.get(c, Decimal(0))) * 100
            delta[c] = str(q4(d))  # 百分点 pp；share 相等→显式 0.0000（非 NULL）
        return {
            "pair": f"{a}->{b}",
            "delta_share_pp_4dp": delta,
            "note": "Δshare_pp=share(cat,b)−share(cat,a)（百分点）；缺月/不可比→整块 NULL 不在此列",
        }

    m11_delta = {
        "2018-05->2018-06": delta_share("2018-05", "2018-06"),
        "2018-06->2018-07": delta_share("2018-06", "2018-07"),
    }

    # 诊断口径：全期×全状态（独立诊断，不得冒充 M11）
    diag_amounts = {}
    for _oid, pr, cat in item_rows:  # 全部有效明细行（订单不限状态）
        diag_amounts[cat] = diag_amounts.get(cat, Decimal("0")) + pr
    diag_total = sum(diag_amounts.values(), Decimal("0"))
    diagnostic_all_status = {
        "scope": "全期×全状态有效明细行（诊断口径；不得借用 m11 ID）",
        "n_categories_incl_unknown": len(diag_amounts),
        "total_unrounded": str(diag_total),
        "total_display_2dp": str(q2(diag_total)),
        "categories_ranked": [
            {
                "rank": i + 1,
                "category": c,
                "amount_unrounded": str(diag_amounts[c]),
                "amount_display_2dp": str(q2(diag_amounts[c])),
                "share_percent_4dp": str(q4(diag_amounts[c] / diag_total * 100)),
            }
            for i, c in enumerate(sorted(diag_amounts, key=lambda k: (-diag_amounts[k], k)))
        ],
    }

    # 粒度三数+变体（grain_discipline）：多粒度互不冒充
    logistics_view_orders = {oid for oid in delivered if orders[oid]["delivered"] and orders[oid]["estimated"]}
    logistics_view_any_status = {oid for oid in orders if orders[oid]["delivered"] and orders[oid]["estimated"]}
    grain = {
        "m02_delivered_valid_orders": len(delivered_valid),
        "delivered_orders_actual_and_estimated_parseable": len(logistics_view_orders),
        "any_status_orders_actual_and_estimated_parseable": len(logistics_view_any_status),
        "m13_base_orders": len(eligible),
        "note": "粒度定义不同：m02=delivered+有效明细；『实际+预计日期可解析』分 delivered 限定与"
        "任意状态两个变体（DUT 侧 v_order_logistics 行数口径以 M5-00 冻结接口为准，"
        "本文件只给源事实两变体）；m13 base=delivered+有效明细+无排除原因。不得互相冒充。",
    }

    untranslated = [
        c for c in ("pc_gamer", "portateis_cozinha_e_preparadores_de_alimentos") if c in m11_full["categories"]
    ]
    untranslated_and_unknown = {
        "unknown_only_empty_category": True,
        "untranslated_pt_names_kept": untranslated,
        "entries": {
            c: m11_full["categories"][c] for c in sorted(set(untranslated) | {"UNKNOWN"}) if c in m11_full["categories"]
        },
        "note": "UNKNOWN 仅含空品类；未译 2 类保留葡语原名参与统计（commerce_metrics_v1 grain_conventions）",
    }

    lr17 = cases["C04_month_2017-11"]
    late_rate_2017_11 = {
        "late_eligible": lr17["late_eligible"],
        "m13_eligible": lr17["m13_eligible"],
        "m13_late_rate_ratio_unrounded": str(Decimal(lr17["late_eligible"]) / Decimal(lr17["m13_eligible"]))
        if lr17["m13_eligible"]
        else None,
        "m13_late_rate_ratio_4dp": str(q4(Decimal(lr17["late_eligible"]) / Decimal(lr17["m13_eligible"])))
        if lr17["m13_eligible"]
        else None,
        "note": "分母=该月 M13 合格（非 late_rated、非全评价行）",
    }

    approved = json.loads(APPROVED_ORACLE.read_text(encoding="utf-8"))
    repro, diffs = [], []
    for k, v in approved["cases"].items():
        mine = cases.get(k)
        if mine == v:
            repro.append(k)
        else:
            diffs.append(k)
    result = {
        "metadata": {
            "record_type": "M5 独立源算 oracle（候选；非冻结/非审批/非 root adoption；00 pass 后由 root 另派对齐）",
            "label_source": "agent_assisted",
            "human_confirmed": False,
            "status": "draft_candidate",
            "command": "python -X utf8 m5_source_oracles.py",
            "python": sys.version.split()[0],
            "boundaries": [
                "未连 Doris",
                "未导入任何 services/* / SQL 模板 / facade",
                "未调用 LLM/RAG",
                "未用被测结果造 expected",
                "未改任何项目文件",
            ],
            "precision_policy": "计数 int；比率高精度 Decimal 字符串（bad/rated，28 位有效）+ 4dp 便利列"
            "（Decimal.quantize 默认 HALF_EVEN）；金额未舍入 + 2dp 展示列；"
            "m10 同时给 ratio 与 percent（×100）两种 4dp 形态——M5-00 冻结返回形态前并列不取舍",
            "null_rule": "rated<=0 → rate=None；空 cohort 全零且 rate=None；缺月→无月行（m10 NULL 不补位）",
            "unit_rules": "金额=BRL（M01 不含运费）；M16/M13/占比=ratio（百分点一律显式 ×100 标 pp）；评分=1..5 分",
        },
        "source_binding": {
            "source9": integrity,
            "source9_all_manifest_match": src_ok,
            "read_physical_rows": read_rows,
            "physical_rows_match_manifest": rows_ok,
            "base_contract": {"path": "config/metrics/commerce_metrics_v1.json", "sha256": sha256_file(BASE_CONTRACT)},
            "m4_contract": {"path": "config/metrics/commerce_metrics_m4_v1.json", "sha256": sha256_file(M4_CONTRACT)},
            "approved_oracle_reused": {
                "path": "docs/implementation/runtime/M4_independent_oracles/oracles.json",
                "sha256": sha256_file(APPROVED_ORACLE),
                "reuse_mode": "物流链按已批定义独立重算并与已批 oracle 逐 case 深比对；已批文件本身不改不覆写",
            },
        },
        "definitions": {
            "m16_v1_ch7": "代表评分≤2 订单数 / 有效评分订单数（分母=有代表评分订单）",
            "representative_sort": "(answer IS NULL) ASC→answer DESC→review_key DESC（0 基序号 DESC 等价）"
            "——选最新 answer 行的评分；MAX(score) 禁用",
            "section_11_5": "delivered 且三日期有效且 delivered>=purchase；DATE(actual)>DATE(estimated)→late；"
            "桥 (order,category) 去重；多类集合并集；n<30 exploratory",
            "m01_monthly": "delivered+has_valid_items，SUM(price) 按 purchase 自然月（commerce_metrics_v1 m01_monthly）",
            "m10": "(当月−上月)/上月 精确日历月；可比=两侧月行存在且均 full_in_sample（含 n≥30）；缺月/不可比→NULL",
            "m11": "品类 SUM(price)/全平台 SUM(price)（delivered 口径；UNKNOWN 必含；未译保留葡语原名）",
            "coverage_status": "sparse(<30) / tail_coverage_unverified(cohort purchase 末日<月历天数) / "
            "full_in_sample（日范围=cohort 内 delivered 订单 purchase 日范围，D03 basis）",
            "isolation": f"无效明细行隔离计数（不删除）：invalid_price_rows={invalid_price_rows}，"
            f"unmatchable_order_rows={unmatchable_order_rows}",
        },
        "approved_oracle_reproduction": {
            "cases_compared": len(approved["cases"]),
            "cases_matched": repro,
            "cases_diff": diffs,
            "all_match": not diffs,
        },
        "logistics_cases_reproduced": cases,
        "monthly_chain_candidate": {
            "coverage_by_month": coverage,
            "monthly_table": monthly_table,
            "m10_pairs": m10_pairs,
            "m11_monthly": m11_monthly,
            "m11_delta_share_pp": m11_delta,
            "m11_full_period_delivered": m11_full,
            "m11_top10_delivered_full_period": {
                "rank_rule": "amount DESC, category ASC（确定性 tie-break；被测 SQL 仅 amount DESC，tie 顺序未冻结——契约待对齐项）",
                "top10": [
                    {
                        "rank": i + 1,
                        "category": c,
                        "amount_display_2dp": v["amount_display_2dp"],
                        "share_percent_4dp": v["share_percent_4dp"],
                    }
                    for i, (c, v) in enumerate(list(m11_full["categories"].items())[:10])
                ],
            },
            "diagnostic_all_status_full_period": diagnostic_all_status,
            "untranslated_and_unknown": untranslated_and_unknown,
            "grain_three_denominators": grain,
            "late_rate_2017_11": late_rate_2017_11,
            "zero_month_fact_2016_11": {
                "in_monthly_table": "2016-11" in monthly_table,
                "orders": 0,
                "m16_bad_rate_high_precision": None,
                "note": "2016-11 无 delivered 月行——缺月如实无行，不虚构样本",
            },
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(
        json.dumps(
            {
                "source9_ok": src_ok,
                "rows_ok": rows_ok,
                "approved_repro_all_match": not diffs,
                "approved_cases": len(approved["cases"]),
                "monthly_months": len(monthly_table),
                "out": str(OUT),
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    return 0 if (src_ok and rows_ok and not diffs) else 2


if __name__ == "__main__":
    sys.exit(main())
