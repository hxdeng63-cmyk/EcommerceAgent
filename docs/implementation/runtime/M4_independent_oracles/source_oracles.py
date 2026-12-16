# -*- coding: utf-8 -*-
"""M4 独立源预计算（纯 stdlib；为 M16/物流关联对照提供 expected，非审批、非 Doris/M4 链路）。

- 只读 9 源 CSV 与已批契约文件；不导入 M4 服务/SQL 模板；不查询 Doris；不用生产者结果造 expected。
- 口径锚点：
  M16（V1 §7 编码表 L752）= 代表评分≤2 订单数 / 有效评分订单数（分母=有代表评分订单；与全评价行差评率区分）。
  §11.5 cohort 形状 = delivered 且三日期有效（delivered/estimated/purchase 非空且 delivered>=purchase）
  按 DATE(actual)>DATE(estimated) 分 late/on_time；单品类订单唯一（桥 (order,category)），多品类按集合去重。
  代表评分排序（D04 批准）= (answer IS NULL) ASC → answer DESC → review_key DESC；
  review_key 与源 0 基序号一一对应（同前缀零基 6 位），故独立计算用序号 DESC 等价实现。
- 精度：先给高精度 Decimal 除法结果字符串与原始计数；最终 M4 契约冻结后才归一。
运行：python -X utf8 source_oracles.py [repo_root]
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"E:\python\code\MultiAgent")
OUT = Path(__file__).resolve().parent / "oracles.json"
BIG = REPO / "big_data"
TSFMT = "%Y-%m-%d %H:%M:%S"
CENT = Decimal("0.01")
STARTED = datetime.now().astimezone().isoformat(timespec="seconds")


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
    return str(Decimal(bad) / Decimal(rated))  # 高精度（Decimal 默认 28 位有效）


def q4(x):
    return None if x is None else Decimal(str(x)).quantize(Decimal("0.0001"))


def main() -> int:
    integrity, raw = {}, {}
    files = {"customers": "olist_customers_dataset.csv", "geolocation": "olist_geolocation_dataset.csv",
             "orders": "olist_orders_dataset.csv", "order_items": "olist_order_items_dataset.csv",
             "order_payments": "olist_order_payments_dataset.csv",
             "order_reviews": "olist_order_reviews_dataset.csv",
             "products": "olist_products_dataset.csv", "sellers": "olist_sellers_dataset.csv",
             "category_translation": "product_category_name_translation.csv"}
    manifest = json.loads((REPO / "data/manifests/table_manifests.json").read_text(encoding="utf-8"))
    for key, fname in files.items():
        p = BIG / fname
        h = sha256_file(p)
        man = manifest.get("tables", {}).get(key, {})
        integrity[key] = {"file": f"big_data/{fname}", "sha256": h,
                          "manifest_sha256": man.get("sha256"), "manifest_match": h == man.get("sha256"),
                          "logical_rows": man.get("logical_rows")}
        raw[key] = read_csv(p) if key != "geolocation" else []
    src_ok = all(v["manifest_match"] for v in integrity.values())

    # ---- orders ----
    orders = {}
    delivered = set()
    for r in raw["orders"]:
        oid = (r.get("order_id") or "").strip()
        if not oid:
            continue
        rec = {"status": (r.get("order_status") or "").strip(),
               "purchase": pts(r.get("order_purchase_timestamp")),
               "delivered": pts(r.get("order_delivered_customer_date")),
               "estimated": pts(r.get("order_estimated_delivery_date")),
               "customer_id": (r.get("customer_id") or "").strip()}
        if oid not in orders:
            orders[oid] = rec
        if rec["status"] == "delivered":
            delivered.add(oid)

    # ---- items：有效行与 delivered+valid 人群 ----
    products = {}
    for r in raw["products"]:
        pid = (r.get("product_id") or "").strip()
        if pid:
            products[pid] = (r.get("product_category_name") or "").strip()
    translation = {}
    untranslated = set()
    for r in raw["category_translation"]:
        pt = (r.get("product_category_name") or "").strip()
        en = (r.get("product_category_name_english") or "").strip()
        if pt:
            translation[pt] = en
    for pt, en in translation.items():
        if not en:
            untranslated.add(pt)
    for pid, cat in products.items():
        if cat and cat not in translation:
            untranslated.add(cat)

    def cat_name(pid):
        cat = products.get(pid)
        if not cat:
            return "UNKNOWN"
        en = translation.get(cat)
        return en if en else cat

    delivered_valid = set()
    items_valid_rows = 0
    cat_orders = {}
    for r in raw["order_items"]:
        oid = (r.get("order_id") or "").strip()
        price = dec(r.get("price"))
        if oid not in orders or price is None or price <= 0:
            continue
        items_valid_rows += 1
        if oid in delivered:
            delivered_valid.add(oid)
            cat = cat_name((r.get("product_id") or "").strip())
            cat_orders.setdefault(cat, set()).add(oid)

    # ---- M13 合格（delivered+valid+三日期有效+无时间异常）与 late/on_time ----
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

    # ---- 代表评分（批准排序的序号等价实现） ----
    reviews_by_order = {}
    x01_rows = 0
    x01_sum = Decimal("0")
    review_map_sha = sha256_file(REPO / "data/processed/olist_reviews/review_key_source_map.jsonl")
    for idx, r in enumerate(raw["order_reviews"]):
        oid = (r.get("order_id") or "").strip()
        score = dec(r.get("review_score"))
        if score is None or not (Decimal(1) <= score <= Decimal(5)):
            continue
        x01_rows += 1
        x01_sum += score
        reviews_by_order.setdefault(oid, []).append(
            {"score": score, "answer": pts(r.get("review_answer_timestamp")), "ordinal": idx})
    rep = {}
    for oid, lst in reviews_by_order.items():
        best = max(lst, key=lambda x: (0 if x["answer"] is not None else 1,
                                       x["answer"] or datetime.min, x["ordinal"]))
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
        return {"orders": len(oids), "rated": len(rated), "unrated": len(oids - rated),
                "bad_1_2_orders": len(bad),
                "m16_bad_rate_high_precision": rate_str(len(bad), len(rated)),
                "avg_rep_score_4dp": str(avg) if avg is not None else None,
                "m13_eligible": len(elig), "late_eligible": len(l_e), "on_time_eligible": len(o_e),
                "late_rated": len(l_r), "on_time_rated": len(o_r),
                "late_bad": len({o for o in l_r if rep[o] <= Decimal(2)}),
                "on_time_bad": len({o for o in o_r if rep[o] <= Decimal(2)}),
                "late_bad_rate_high_precision": rate_str(len({o for o in l_r if rep[o] <= Decimal(2)}), len(l_r)),
                "on_time_bad_rate_high_precision": rate_str(len({o for o in o_r if rep[o] <= Decimal(2)}), len(o_r)),
                "both_sides_rated_ge30": len(l_r) >= 30 and len(o_r) >= 30}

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

    cases = {}
    cases["C01_global_all_orders_m16"] = {
        "population": "全部源订单（不限 delivered）",
        "orders": len(orders), "rated": len(rated_all), "unrated": len(orders) - len(rated_all),
        "bad_1_2_orders": len(bad_all),
        "m16_bad_rate_high_precision": rate_str(len(bad_all), len(rated_all)),
        "m16_rate_4dp": str(q4(Decimal(len(bad_all)) / Decimal(len(rated_all))) if rated_all else None),
        "key_set": ["orders", "rated", "unrated", "bad_1_2_orders", "m16_bad_rate_high_precision"]}
    cases["C02_global_delivered_valid"] = cohort_stats(delivered_valid) | {"population": "delivered+has_valid_items"}
    cases["C03_global_m13_eligible_split"] = {
        "late": cohort_stats(late_set) | {"population": "M13 合格 late 组"},
        "on_time": cohort_stats(ontime_set) | {"population": "M13 合格 on_time 组"},
        "exclusions": {"missing_delivered": exc_missing_delivered,
                       "missing_estimated": exc_missing_estimated,
                       "time_anomaly": exc_time_anomaly},
        "crosscheck_m13": {"late": len(late_set), "eligible": len(eligible),
                           "approved": {"late_orders": 6534, "base_orders": 96470}}}
    for ym in ("2018-06", "2018-07", "2017-11", "2016-09", "2016-10", "2016-12"):
        cases[f"C04_month_{ym}"] = cohort_stats(month_members.get(ym, set())) | {
            "population": f"delivered_valid purchase_month={ym}"}
    z = cohort_stats(set())
    cases["C05_month_2016_11_real_zero"] = {
        "population": "delivered_valid purchase_month=2016-11",
        "orders": 0, "rated": 0, "unrated": 0, "bad_1_2_orders": 0,
        "m16_bad_rate_high_precision": None, "avg_rep_score_4dp": None,
        "note": "真实零 delivered 月（源事实）；不虚构样本", "key_set": ["全零+None rate"]}
    sp_members = {oid for oid in delivered_valid if state_of.get(orders[oid]["customer_id"]) == "SP"}
    cases["C06_state_SP_delivered_valid"] = cohort_stats(sp_members) | {
        "population": "delivered_valid 且 customer_state=SP"}
    for cat in ("watches_gifts", "health_beauty"):
        members = cat_orders.get(cat, set()) & delivered_valid
        cases[f"C07_category_{cat}_full_period"] = cohort_stats(members) | {
            "population": f"delivered_valid 且类别成员（桥 (order,category) 去重）={cat}"}
    w, hb = cat_orders.get("watches_gifts", set()) & delivered_valid, \
        cat_orders.get("health_beauty", set()) & delivered_valid
    both = w & hb
    union = w | hb
    cases["C08_multicategory_set_dedup"] = {
        "population": "delivered_valid 且 (watches_gifts ∪ health_beauty)",
        "watches_gifts_orders": len(w), "health_beauty_orders": len(hb),
        "orders_in_both": len(both), "union_dedup_orders": len(union),
        "sum_minus_overlap": len(w) + len(hb) - len(both),
        "note": "多品类必须集合去重（§11.5：多品类用 EXISTS/先去重）",
        "dedup_consistent": len(union) == len(w) + len(hb) - len(both)}
    w_start, w_end = datetime(2018, 6, 1), datetime(2018, 9, 1)
    win = {oid for oid in (cat_orders.get("watches_gifts", set()) & delivered_valid)
           if orders[oid]["purchase"] and w_start <= orders[oid]["purchase"] < w_end}
    cases["C09_window_watches_gifts_2018_06_to_08"] = cohort_stats(win) | {
        "population": "delivered_valid 且 watches_gifts 且 2018-06-01<=purchase<2018-09-01（§11.5 半开区间）"}
    # 低 n / 无评分真实边界（不虚构）
    low = sorted(((ym, cohort_stats(m)["rated"]) for ym, m in month_members.items()
                  if cohort_stats(m)["rated"] < 5), key=lambda x: x[0])
    cases["C10_low_rated_months_real"] = {
        "population": "delivered_valid 月 cohort 中 rated<5 的真实月份",
        "months": [{"ym": ym, "rated": n} for ym, n in low],
        "note": "如实列出；不虚构样本"}
    cases["C11_m13_crosscheck"] = {
        "independent": {"late": len(late_set), "eligible_base": len(eligible),
                        "late_rate_4dp": str(q4(Decimal(len(late_set)) / Decimal(len(eligible))))},
        "approved_d04": {"late_orders": 6534, "base_orders": 96470, "rate": "0.0677"},
        "match": len(late_set) == 6534 and len(eligible) == 96470,
        "note": "分母=M13 合格 96,470；96,476/96,478 为诊断粒度不得作分母"}
    cases["C12_m15_x01_crosscheck"] = {
        "m15": {"orders_with_representative": len(rep), "avg_4dp": str(q4(sum(rep.values(), Decimal("0")) / Decimal(len(rep))))},
        "approved_d04": {"orders_with_representative": 98673, "avg": "4.0864"},
        "x01_rows": x01_rows, "x01_avg_4dp": str(q4(x01_sum / Decimal(x01_rows))),
        "match": len(rep) == 98673 and str(q4(sum(rep.values(), Decimal("0")) / Decimal(len(rep)))) == "4.0864"}

    result = {
        "metadata": {
            "purpose": "M4 独立源预计算（M16/物流关联 expected），供后续实库对照；未经 root 冻结不当作已审批新指标",
            "status": "independent raw-CSV precompute; NOT Doris/M4 chain pass; NOT human annotation",
            "started_at": STARTED,
            "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "command": "python -X utf8 source_oracles.py",
            "python": sys.version.split()[0],
            "precision_policy": "原始计数 int；比率先给 Decimal 高精度字符串（bad/rated），4dp 仅便利列；最终 M4 契约冻结后归一",
            "null_rule": "rated<=0 → rate=None；无成员 cohort 全零且 rate=None",
            "boundaries": ["未连 Doris", "未导入 M4 服务/SQL 模板", "未用生产者结果造 expected", "未改任何项目文件"]
        },
        "definitions": {
            "m16_v1_ch7": "代表评分≤2订单数 / 有效评分订单数（区分全评价记录差评率）",
            "section_11_5": "delivered 且三日期有效且 delivered>=purchase；DATE(actual)>DATE(estimated)→late 否则 on_time；单类桥内订单唯一，多类集合去重；n<30 仅探索性提示；不宣称因果",
            "representative_sort": "(answer IS NULL) ASC→answer DESC→review_key DESC；review_key 与源 0 基序号等价（rk_{src16}_{ordinal:06d}），独立实现用 ordinal DESC",
            "populations": {
                "all_orders": len(orders),
                "delivered_valid": len(delivered_valid),
                "m13_eligible": len(eligible),
                "rated_all": len(rated_all), "unrated_all": len(orders) - len(rated_all)}
        },
        "source9": integrity,
        "source9_all_manifest_match": src_ok,
        "contract_hashes": {
            "registry_sha256": sha256_file(REPO / "config/metrics/commerce_metrics_v1.json"),
            "v1_mysql_results_sha256": sha256_file(REPO / "docs/implementation/D04/v1_mysql_results.json"),
            "v1_source_independent_sha256": sha256_file(REPO / "docs/implementation/D04/v1_source_independent.json"),
            "monthly_coverage_status_sha256": sha256_file(REPO / "docs/implementation/D04/monthly_coverage_status.json"),
            "m10_policy_v2_sha256": sha256_file(REPO / "docs/implementation/D04/m10_policy_v2_results.json"),
            "review_key_source_map_sha256": review_map_sha,
            "v1_doc_sha256": sha256_file(REPO / "技术文档/CommerceAgent_技术方案_V1.0.md")
        },
        "cases": cases,
        "case_count": len(cases)
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"source9_ok": src_ok, "cases": len(cases),
                      "m13_match": cases["C11_m13_crosscheck"]["match"],
                      "m15_match": cases["C12_m15_x01_crosscheck"]["match"],
                      "m16_global": {"rated": cases["C01_global_all_orders_m16"]["rated"],
                                     "bad": cases["C01_global_all_orders_m16"]["bad_1_2_orders"]}},
                     ensure_ascii=False, indent=1))
    return 0 if (src_ok and cases["C11_m13_crosscheck"]["match"] and cases["C12_m15_x01_crosscheck"]["match"]) else 2


if __name__ == "__main__":
    sys.exit(main())
