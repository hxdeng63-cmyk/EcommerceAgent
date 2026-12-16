# -*- coding: utf-8 -*-
"""D07 独立 expected oracle 计算（纯 stdlib，从 D03 已批 9 类 CSV 直接计算）。

- 不导入/不调用 D07 实现、模板、SQL 生成器；不查询数据库；不联网。
- 口径全部取自已批文件：config/metrics/commerce_metrics_v1.json（§7 编码映射）、
  D04 monthly_coverage_status / m10_policy_v2 / v1_mysql_results / v1_source_independent。
- 输出 oracles.json：9 源 hash/行数、registry/policy hash、逐 case expected、与 D04 批准值
  交叉核对结果（不符先自检算法，如实报告，不改基线）。
运行：python -X utf8 source_oracles.py [repo_root]
"""
from __future__ import annotations

import calendar
import csv
import hashlib
import json
import sys
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"E:\python\code\MultiAgent")
OUT = Path(__file__).resolve().parent / "oracles.json"
BIG = REPO / "big_data"
TSFMT = "%Y-%m-%d %H:%M:%S"
CENT = Decimal("0.01")
Q4 = Decimal("0.0001")
Q6 = Decimal("0.000001")

STARTED = datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def read_csv(p: Path):
    with open(p, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        rows = list(rd)
    return rows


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


def q(x, exp):
    return Decimal(str(x)).quantize(Decimal(exp), rounding=ROUND_HALF_UP)


def main() -> int:
    integrity = {}
    src9 = ["customers", "geolocation", "orders", "order_items", "order_payments",
            "order_reviews", "products", "sellers", "category_translation"]
    manifest = json.loads((REPO / "data/manifests/table_manifests.json").read_text(encoding="utf-8"))
    man_tables = manifest.get("tables", {})
    raw_rows = {}
    for key in src9:
        fname = {
            "customers": "olist_customers_dataset.csv", "geolocation": "olist_geolocation_dataset.csv",
            "orders": "olist_orders_dataset.csv", "order_items": "olist_order_items_dataset.csv",
            "order_payments": "olist_order_payments_dataset.csv", "order_reviews": "olist_order_reviews_dataset.csv",
            "products": "olist_products_dataset.csv", "sellers": "olist_sellers_dataset.csv",
            "category_translation": "product_category_name_translation.csv"}[key]
        p = BIG / fname
        h = sha256_file(p)
        man_sha = (man_tables.get(key) or {}).get("sha256")
        raw_rows[key] = read_csv(p) if key != "geolocation" else []
        integrity[key] = {"file": f"big_data/{fname}", "sha256": h,
                          "manifest_sha256": man_sha, "manifest_match": (h == man_sha),
                          "logical_rows": (len(raw_rows[key]) if key != "geolocation"
                                           else (man_tables.get(key) or {}).get("logical_rows"))}
    src_ok = all(v["manifest_match"] for v in integrity.values())

    # ---- orders ----
    orders = {}
    delivered = set()
    unparsable_dates = 0
    for r in raw_rows["orders"]:
        oid = (r.get("order_id") or "").strip()
        if not oid:
            continue
        p_ts = pts(r.get("order_purchase_timestamp"))
        d_ts = pts(r.get("order_delivered_customer_date"))
        e_ts = pts(r.get("order_estimated_delivery_date"))
        if r.get("order_purchase_timestamp") and p_ts is None:
            unparsable_dates += 1
        rec = {"status": (r.get("order_status") or "").strip(), "purchase": p_ts,
               "delivered": d_ts, "estimated": e_ts}
        if oid not in orders:
            orders[oid] = rec
        if rec["status"] == "delivered":
            delivered.add(oid)

    # ---- items / valid 行 / 月聚合 ----
    items_valid_rows = 0
    items_invalid_price = 0
    unmatchable_items = 0
    m01_full_all_status = Decimal("0")
    monthly_rev, monthly_orders = {}, {}
    order_items_agg = {}
    m11_raw = {}
    unknown_full = Decimal("0")
    untranslated_names = set()
    products = {}
    for r in raw_rows["products"]:
        pid = (r.get("product_id") or "").strip()
        if pid:
            products[pid] = (r.get("product_category_name") or "").strip()
    translation = {}
    for r in raw_rows["category_translation"]:
        pt = (r.get("product_category_name") or "").strip()
        en = (r.get("product_category_name_english") or "").strip()
        if pt:
            translation[pt] = en
    for pt, en in translation.items():
        if not en and pt:
            untranslated_names.add(pt)
    for pid, cat in products.items():
        if cat and cat not in translation:
            untranslated_names.add(cat)

    for r in raw_rows["order_items"]:
        oid = (r.get("order_id") or "").strip()
        price = dec(r.get("price"))
        if oid not in orders:
            unmatchable_items += 1
            continue
        if price is None or price <= 0:
            items_invalid_price += 1
            continue
        items_valid_rows += 1
        m01_full_all_status += price
        o = orders[oid]
        order_items_agg.setdefault(oid, Decimal("0"))
        order_items_agg[oid] += price
        if o["status"] != "delivered":
            continue
        ym = o["purchase"].strftime("%Y-%m") if o["purchase"] else None
        if ym is None:
            continue
        monthly_rev[ym] = monthly_rev.get(ym, Decimal("0")) + price
        monthly_orders.setdefault(ym, set()).add(oid)
        pid = (r.get("product_id") or "").strip()
        cat = products.get(pid)
        if not cat:
            cname, flag = "UNKNOWN", -1
        else:
            en = translation.get(cat)
            if en:
                cname, flag = en, 1
            else:
                cname, flag = cat, 0
        if cname == "UNKNOWN":
            unknown_full += price
        key = (ym, cname)
        m11_raw[key] = m11_raw.get(key, Decimal("0")) + price

    m01 = sum((v for oid, v in order_items_agg.items()
               if orders[oid]["status"] == "delivered"), Decimal("0"))
    m02 = sum(1 for oid in order_items_agg if orders[oid]["status"] == "delivered")
    m04 = q(m01 / Decimal(m02), "0.01") if m02 else None

    monthly = {}
    for ym in sorted(monthly_rev):
        oids = monthly_orders[ym]
        n = len(oids)
        max_day = max(orders[o]["purchase"].day for o in oids)
        dim = calendar.monthrange(int(ym[:4]), int(ym[5:7]))[1]
        status = "sparse" if n < 30 else ("tail_coverage_unverified" if max_day < dim else "full_in_sample")
        monthly[ym] = {"revenue": q(monthly_rev[ym], "0.01"), "orders": n,
                       "max_purchase_day": max_day, "days_in_month": dim, "coverage_status": status}

    # ---- M10（policy-v2） ----
    m10 = {}
    months = sorted(monthly)
    for ym in months:
        y, mo = int(ym[:4]), int(ym[5:7])
        prev = f"{y-1}-12" if mo == 1 else f"{y}-{mo-1:02d}"
        prow = monthly.get(prev)
        comparable = False
        mom = None
        reason = None
        if prow is None:
            reason = "missing_prev_month"
        elif monthly[prev]["coverage_status"] != "full_in_sample":
            reason = "prev_sparse_below_threshold" if monthly[prev]["coverage_status"] == "sparse" \
                else f"prev_{monthly[prev]['coverage_status']}"
        elif monthly[ym]["coverage_status"] != "full_in_sample":
            reason = f"cur_{monthly[ym]['coverage_status']}"
        elif monthly[ym]["orders"] < 30 or prow["orders"] < 30:
            reason = "sample_below_threshold"
        elif monthly[ym]["revenue"] == 0 or prow["revenue"] == 0:
            reason = "zero_denominator"
        else:
            comparable = True
            mom = q((monthly[ym]["revenue"] - prow["revenue"]) / prow["revenue"], "0.0001")
        m10[ym] = {"revenue_this": monthly[ym]["revenue"],
                   "revenue_prev": None if prow is None else prow["revenue"],
                   "comparable": comparable, "mom_pct": mom, "reason": reason}
    chain = sorted(ym for ym, r in m10.items() if r["comparable"])

    # ---- M11（ym×category，含 UNKNOWN；月度与全期） ----
    m11 = {}
    for (ym, cat), s in m11_raw.items():
        total = monthly[ym]["revenue"]
        m11[ym] = m11.get(ym, [])
        m11[ym].append({"category": cat, "cat_rev": q(s, "0.01"),
                        "share": (s / monthly_rev[ym]).quantize(Q6, rounding=ROUND_HALF_UP)})
    for ym in m11:
        m11[ym].sort(key=lambda r: (-r["cat_rev"], r["category"]))

    # ---- M13 ----
    late = base = 0
    exc_missing_delivered = exc_missing_estimated = exc_time_anomaly = 0
    for oid in delivered:
        o = orders[oid]
        if oid not in order_items_agg:
            continue  # 无有效明细不在 M01 口径
        d, e, p = o["delivered"], o["estimated"], o["purchase"]
        if d is None:
            exc_missing_delivered += 1
        elif e is None:
            exc_missing_estimated += 1
        elif p is not None and d < p:
            exc_time_anomaly += 1
        else:
            base += 1
            if d.date() > e.date():
                late += 1
    m13_rate = q(Decimal(late) / Decimal(base), "0.0001") if base else None

    # ---- M15 / x01 ----
    reviews_by_order = {}
    score_rows = 0
    score_sum = Decimal("0")
    invalid_score_rows = 0
    review_src16 = integrity["order_reviews"]["sha256"][:16]
    for idx, r in enumerate(raw_rows["order_reviews"]):
        oid = (r.get("order_id") or "").strip()
        score = dec(r.get("review_score"))
        ans = pts(r.get("review_answer_timestamp"))
        if score is None or not (Decimal(1) <= score <= Decimal(5)):
            invalid_score_rows += 1
            continue
        score_rows += 1
        score_sum += score
        reviews_by_order.setdefault(oid, []).append(
            {"score": score, "answer": ans, "ordinal": idx})
    rep_scores = []
    for oid, lst in reviews_by_order.items():
        best = max(lst, key=lambda x: (0 if x["answer"] is not None else 1,
                                       x["answer"] or datetime.min, x["ordinal"]))
        rep_scores.append(best["score"])
    m15_avg = q(sum(rep_scores) / Decimal(len(rep_scores)), "0.0001") if rep_scores else None
    x01_avg = q(score_sum / Decimal(score_rows), "0.0001") if score_rows else None

    # ---- 与 D04 批准值交叉核对 ----
    v1 = json.loads((REPO / "docs/implementation/D04/v1_mysql_results.json").read_text(encoding="utf-8"))["v1"]
    cov_doc = json.loads((REPO / "docs/implementation/D04/monthly_coverage_status.json").read_text(encoding="utf-8"))
    m10v2 = json.loads((REPO / "docs/implementation/D04/m10_policy_v2_results.json").read_text(encoding="utf-8"))
    m10src = json.loads((REPO / "docs/implementation/D04/v1_source_m10.json").read_text(encoding="utf-8"))
    diffs = []

    def cmp(name, a, e):
        if a != e:
            diffs.append({"check": name, "computed": str(a), "approved": str(e)})

    cmp("m01", str(q(m01, "0.01")), str(v1["m01_goods_revenue_delivered_brl"][0]["goods_revenue_brl"]))
    cmp("m02", str(m02), str(v1["m02_valid_delivered_orders"][0]["valid_delivered_orders"]))
    cmp("m04", str(m04), str(Decimal(str(v1["m04_avg_order_value_delivered_brl"][0]["avg_order_value_brl"])).quantize(CENT, rounding=ROUND_HALF_UP)))
    om13 = v1["m13_delivery_late_rate_strict"][0]
    cmp("m13.late", str(late), om13["late_orders"])
    cmp("m13.base", str(base), om13["base_orders"])
    cmp("m13.excl_missing_delivered", str(exc_missing_delivered), om13["excluded_missing_date"])
    cmp("m13.excl_time_anomaly", str(exc_time_anomaly), om13["excluded_time_anomaly"])
    cmp("m13.rate", str(m13_rate), str(Decimal("0.0677")))
    om15 = v1["m15_representative_ds08_rule"][0]
    cmp("m15.avg", str(m15_avg), om15["avg_representative_ds08_rule"])
    cmp("m15.orders", str(len(rep_scores)), om15["orders_with_representative"])
    ox = v1["x01_review_score_full_record_avg"][0]
    cmp("x01.avg", str(x01_avg), ox["avg_score_all_records"])
    cmp("x01.rows", str(score_rows), ox["review_rows"])
    cmp("x01.distinct_orders", str(len(reviews_by_order)), ox["distinct_orders"])
    omon = {r["ym"]: r for r in v1["m01_monthly_goods_revenue_delivered_brl"]}
    cmp("monthly.keys", ",".join(sorted(monthly)), ",".join(sorted(omon)))
    for ym, r in omon.items():
        mine = monthly.get(ym)
        cmp(f"monthly[{ym}].rev", str(mine["revenue"]) if mine else None, r["goods_revenue_brl"])
        cmp(f"monthly[{ym}].orders", str(mine["orders"]) if mine else None, r["orders"])
    ocov = cov_doc["months"]
    for ym, r in ocov.items():
        mine = monthly.get(ym)
        cmp(f"coverage[{ym}].status", mine["coverage_status"] if mine else None, r["coverage_status"])
        cmp(f"coverage[{ym}].delivered_orders", str(mine["orders"]) if mine else None, str(r["delivered_orders"]))
        cmp(f"coverage[{ym}].max_day", str(mine["max_purchase_day"]) if mine else None, str(r["delivered_max_day"]))
    osrc = {r["ym"]: r for r in m10src}
    cmp("m10.keys", ",".join(sorted(m10)), ",".join(sorted(osrc)))
    for ym, r in osrc.items():
        mine = m10.get(ym)
        cmp(f"m10[{ym}].rev", str(mine["revenue_this"]) if mine else None, r["revenue_this"])
        cmp(f"m10[{ym}].comparable",
            None if mine is None else str(bool(mine["comparable"])).lower(),
            str(bool(r["comparable"])).lower())
        cmp(f"m10[{ym}].mom", str(mine["mom_pct"]) if mine and mine["mom_pct"] is not None else None,
            str(r["mom_pct"]) if r.get("mom_pct") is not None else None)
        cmp(f"m10[{ym}].coverage", monthly[ym]["coverage_status"] if ym in monthly else None,
            r.get("cur_coverage_status"))
    okey = m10v2.get("key_rows", {})
    for ym, k in okey.items():
        mine = m10.get(ym)
        cmp(f"m10.key[{ym}].rev", str(mine["revenue_this"]) if mine else None, k.get("revenue_this"))
        cmp(f"m10.key[{ym}].mom", str(mine["mom_pct"]) if mine and mine["mom_pct"] is not None else None,
            str(k["mom_pct"]) if k.get("mom_pct") is not None else None)
    om11 = v1["m11_category_sales_contribution"]
    om11_map = {(r["ym"], r["category"]): r for r in om11}
    for (ym, cat), r in om11_map.items():
        mine = next((x for x in m11.get(ym, []) if x["category"] == cat), None)
        cmp(f"m11[{ym}|{cat}].cat_rev", str(mine["cat_rev"]) if mine else None, r["cat_rev"])
    cmp("m11.unknown_full_cent", str(q(unknown_full, "0.01")), "170726.63")

    # ---- cases ----
    cases = {}
    cases["C01_june2018_headline"] = {
        "ym": "2018-06", "revenue_cent": str(monthly["2018-06"]["revenue"]),
        "valid_orders": monthly["2018-06"]["orders"],
        "aov_cent": str(q(monthly["2018-06"]["revenue"] / Decimal(monthly["2018-06"]["orders"]), "0.01")),
        "m10_mom_pct_4dp": str(m10["2018-06"]["mom_pct"]), "m10_comparable": True,
        "coverage_status": monthly["2018-06"]["coverage_status"],
        "max_purchase_day": monthly["2018-06"]["max_purchase_day"],
        "days_in_month": monthly["2018-06"]["days_in_month"]}
    cases["C02_july2018_headline"] = {
        "ym": "2018-07", "revenue_cent": str(monthly["2018-07"]["revenue"]),
        "valid_orders": monthly["2018-07"]["orders"],
        "aov_cent": str(q(monthly["2018-07"]["revenue"] / Decimal(monthly["2018-07"]["orders"]), "0.01")),
        "m10_mom_pct_4dp": str(m10["2018-07"]["mom_pct"]), "m10_comparable": True,
        "coverage_status": monthly["2018-07"]["coverage_status"],
        "max_purchase_day": monthly["2018-07"]["max_purchase_day"],
        "days_in_month": monthly["2018-07"]["days_in_month"]}
    cases["C03_aug2018_amount_retained_m10_null"] = {
        "ym": "2018-08", "revenue_cent": str(monthly["2018-08"]["revenue"]),
        "valid_orders": monthly["2018-08"]["orders"],
        "m10_mom_pct": None, "m10_comparable": False,
        "m10_reason": m10["2018-08"]["reason"],
        "coverage_status": monthly["2018-08"]["coverage_status"],
        "max_purchase_day": monthly["2018-08"]["max_purchase_day"],
        "days_in_month": monthly["2018-08"]["days_in_month"],
        "note": "尾月履约未走完（样本内），M10=NULL、原额保留"}
    cases["C04_first_valid_month_no_prev"] = {
        "ym": "2016-09", "revenue_cent": str(monthly["2016-09"]["revenue"]),
        "valid_orders": monthly["2016-09"]["orders"],
        "m10_mom_pct": None, "m10_comparable": False, "m10_reason": m10["2016-09"]["reason"],
        "coverage_status": monthly["2016-09"]["coverage_status"],
        "note": "首有效月无前月分母→M10 NULL"}
    cases["C05_zero_sales_month_2016_11"] = {
        "ym": "2016-11",
        "delivered_orders_any_in_source": sum(1 for o in orders.values()
                                              if o["status"] == "delivered" and o["purchase"]
                                              and o["purchase"].strftime("%Y-%m") == "2016-11"),
        "monthly_row_exists": "2016-11" in monthly,
        "m10_2016_12_reason": m10["2016-12"]["reason"], "m10_2016_12_mom": None,
        "note": "真实无有效销售月（无 delivered 月行）；2016-12 前月缺失→M10 NULL；不虚构数据"}
    cases["C06_sparse_2016_10_tail"] = {
        "ym": "2016-10", "revenue_cent": str(monthly["2016-10"]["revenue"]),
        "valid_orders": monthly["2016-10"]["orders"],
        "coverage_status": monthly["2016-10"]["coverage_status"],
        "m10_2016_10_mom": None, "m10_2016_10_reason": m10["2016-10"]["reason"],
        "note": "尾覆盖未验证月（max_day<days_in_month）；其后相邻对 prev 为 tail 亦不可比"}
    cases["C07_global_scalars"] = {
        "m01_cent": str(q(m01, "0.01")), "m02": m02, "m04_cent": str(m04),
        "filters": "order_status='delivered' AND has_valid_items（price>0 且可关联订单）",
        "excludes": "运费不含；非 delivered 不含；无有效明细订单不含"}
    cases["C08_m13"] = {
        "late_orders": late, "base_orders": base,
        "excluded_missing_delivered": exc_missing_delivered,
        "excluded_missing_estimated": exc_missing_estimated,
        "excluded_time_anomaly": exc_time_anomaly,
        "excluded_unparsable": unparsable_dates,
        "rate_4dp": str(m13_rate),
        "grain": "订单（delivered+has_valid_items）；自然日 DATE(actual)>DATE(estimated)"}
    cases["C09_m15_representative"] = {
        "avg_4dp": str(m15_avg), "orders_with_representative": len(rep_scores),
        "rule": "(answer IS NULL) ASC→answer DESC→review_key(=源0基序号) DESC",
        "note": "review_key 字典序 DESC == 源序号 DESC（同前缀零基 6 位）"}
    cases["C10_x01_full_record"] = {
        "avg_4dp": str(x01_avg), "review_rows": score_rows,
        "distinct_orders": len(reviews_by_order),
        "invalid_score_rows": invalid_score_rows,
        "review_src16": review_src16,
        "note": "全评价行均值，与 M15 计数粒度分列"}
    cases["C11_june2018_categories"] = {
        "ym": "2018-06", "rows": m11.get("2018-06", []),
        "categories_count": len(m11.get("2018-06", [])),
        "unknown_cent": str(q(sum((r["cat_rev"] for r in m11.get("2018-06", [])
                                   if r["category"] == "UNKNOWN"), Decimal("0")), "0.01"))}
    cases["C12_july2018_categories"] = {
        "ym": "2018-07", "rows": m11.get("2018-07", []),
        "categories_count": len(m11.get("2018-07", [])),
        "unknown_cent": str(q(sum((r["cat_rev"] for r in m11.get("2018-07", [])
                                   if r["category"] == "UNKNOWN"), Decimal("0")), "0.01"))}
    cases["C13_unknown_and_untranslated_full"] = {
        "unknown_full_cent": str(q(unknown_full, "0.01")),
        "untranslated_pt_names_flag0": sorted(untranslated_names),
        "rule": "UNKNOWN 仅空品类；未译 PT 保留原名 flag=0；有官方英文名用英文名 flag=1"}
    cases["C14_m10_chain_18"] = {
        "comparable_chain": chain, "chain_len": len(chain),
        "non_comparable": {ym: {"reason": r["reason"], "mom": None}
                           for ym, r in m10.items() if not r["comparable"]},
        "note": "2018-06/07 仅样本内可比观察月对，非企业同期全量"}
    cases["C15_coverage_23_months"] = {
        ym: {"delivered_orders": r["orders"], "max_purchase_day": r["max_purchase_day"],
             "days_in_month": r["days_in_month"], "coverage_status": r["coverage_status"]}
        for ym, r in monthly.items()}
    cases["C16_antifanout_preagg_baseline"] = {
        "items_valid_rows": items_valid_rows, "items_invalid_price_rows": items_invalid_price,
        "items_unmatchable_order_rows": unmatchable_items,
        "orders_with_items_all_status": len(order_items_agg),
        "sum_price_all_status_cent": str(q(m01_full_all_status, "0.01")),
        "sum_price_delivered_valid_cent": str(q(m01, "0.01")),
        "monthly_preagg_equals_direct": all(
            q(sum((order_items_agg[o] for o in monthly_orders[ym] if o in order_items_agg),
                  Decimal("0")), "0.01") == monthly[ym]["revenue"] for ym in monthly),
        "payments_rows": len(raw_rows["order_payments"]),
        "payments_valid_rows": sum(1 for r in raw_rows["order_payments"]
                                   if (dec(r.get("payment_value")) is not None
                                       and dec(r.get("payment_value")) >= 0)),
        "payments_sum_all_cent": str(q(sum((dec(r.get("payment_value")) or Decimal("0"))
                                           for r in raw_rows["order_payments"]), "0.01")),
        "review_rows_total": len(raw_rows["order_reviews"]),
        "note": "先按订单聚合再月聚合 == 直接月聚合（防 fanout 基准）；金额均为商品价款 price，不含运费"}

    result = {
        "metadata": {
            "purpose": "D07 独立 expected oracle（纯 stdlib 源计算，非 D07 实现、非 DB）",
            "status": "independent source computation only; 不自批 D07；不宣称链路完成",
            "started_at": STARTED,
            "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "command": "python -X utf8 source_oracles.py",
            "python": sys.version.split()[0],
            "d06_status_ref": "runtime/sequential_status.json：approved_stages 含 D06（root 放行），current_stage=D07 dispatching",
            "boundaries": ["未连 DB", "未导入/调用 D07 实现", "未运行测试外任何代码", "未修改任何仓库文件"],
            "rounding": "quantize ROUND_HALF_UP（mom 4dp/rate 4dp/avg 4dp/share 6dp/金额分）",
            "crosscheck_policy": "与 D04 批准文件逐项核对；不符先自检算法并如实报告 diffs（不改基线）"
        },
        "source9": integrity,
        "source9_all_manifest_match": src_ok,
        "approved_hashes": {
            "registry_sha256": sha256_file(REPO / "config/metrics/commerce_metrics_v1.json"),
            "monthly_coverage_status_sha256": sha256_file(REPO / "docs/implementation/D04/monthly_coverage_status.json"),
            "m10_policy_v2_sha256": sha256_file(REPO / "docs/implementation/D04/m10_policy_v2_results.json"),
            "v1_mysql_results_sha256": sha256_file(REPO / "docs/implementation/D04/v1_mysql_results.json"),
            "v1_source_independent_sha256": sha256_file(REPO / "docs/implementation/D04/v1_source_independent.json")
        },
        "cases": cases,
        "crosscheck_vs_d04": {
            "diff_count": len(diffs),
            "diffs": diffs[:80],
            "note": "diff_count==0 表示独立源计算与 D04 批准 oracle 全一致；否则逐条如实列出"
        }
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"source9_ok": src_ok, "cases": len(cases),
                      "crosscheck_diff_count": len(diffs),
                      "diffs_sample": diffs[:6]}, ensure_ascii=False, indent=1))
    return 0 if (src_ok and len(diffs) == 0) else 2


if __name__ == "__main__":
    sys.exit(main())
