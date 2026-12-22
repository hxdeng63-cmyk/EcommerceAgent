"""D05 模型冒烟（可复跑入口）：commerce_dw 小样装载+验证（幂等两轮）。

字面命令：python -X utf8 scripts/smoke/doris_model_smoke.py
认证：仅从 deploy/doris/.env.local 读取（ignored），不入 argv/产物。
范围：仅 D05 自有样本表 TRUNCATE 重建；不触他人对象/D02 探针/库外对象。
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import mysql.connector

REPO = Path(__file__).resolve().parents[2]
BIG = REPO / "big_data"
OUTD = REPO / "docs/implementation/D04"
OUTD5 = REPO / "docs/implementation/D05"
SQLD = REPO / "warehouse/sql/doris"
POLICY_STATUS = json.loads((REPO / "docs/implementation/D04/monthly_coverage_status.json").read_text(encoding="utf-8"))
POLICY_VERSION = POLICY_STATUS["policy_version"]
THRESH = 30
SRC16 = "012b61c7593e34f5"
SOURCE_FILES = {
    "items": "big_data/olist_order_items_dataset.csv",
    "payments": "big_data/olist_order_payments_dataset.csv",
    "reviews": "big_data/olist_order_reviews_dataset.csv",
    "customers": "big_data/olist_customers_dataset.csv",
    "products": "big_data/olist_products_dataset.csv",
    "sellers": "big_data/olist_sellers_dataset.csv",
    "geolocation": "big_data/olist_geolocation_dataset.csv",
}
BATCH_ID = "d05_sample_round"

# ---------------- 样本（真实存在） ----------------
SAMPLE = json.loads(Path(r"C:\Users\Administrator\AppData\Local\Temp\d05_sample.json").read_text(encoding="utf-8"))
EMPTY_CAT_ORDER = "0046e1d57f4c07c8c92ab26be8c3dfc0"  # 空品类真实订单（round2 新增，源推导；delivered）
SAMPLE_ORDERS = sorted(
    set(SAMPLE["multi"] + SAMPLE["untranslated"] + SAMPLE["no_pay"] + SAMPLE["leading_zero"] + [EMPTY_CAT_ORDER])
)


def esc(s):
    return None if s is None or s == "" else s


def load_source():
    d = defaultdict(list)
    orders, pur10, status_of, delivered = [], {}, {}, set()
    with open(BIG / "olist_orders_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ix = {c: i for i, c in enumerate(h)}
        for c in rd:
            pur10[c[ix["order_id"]]] = c[ix["order_purchase_timestamp"]]
            status_of[c[ix["order_id"]]] = c[ix["order_status"]]
            if c[ix["order_id"]] in SAMPLE_ORDERS:
                orders.append(
                    (
                        c[ix["order_id"]],
                        c[ix["customer_id"]],
                        c[ix["order_status"]],
                        esc(c[ix["order_purchase_timestamp"]]),
                        esc(c[ix["order_approved_at"]]),
                        esc(c[ix["order_delivered_carrier_date"]]),
                        esc(c[ix["order_delivered_customer_date"]]),
                        esc(c[ix["order_estimated_delivery_date"]]),
                    )
                )
            if c[ix["order_status"]] == "delivered":
                delivered.add(c[ix["order_id"]])
    items, pay, rev, cust, prod, sell = [], [], [], [], [], []
    sel_prod, sel_sell, sel_cust = set(), set(), set()
    with open(BIG / "olist_order_items_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ix = {c: i for i, c in enumerate(h)}
        for ordinal, c in enumerate(rd):  # 0 基逻辑记录序号（csv 解析器计数，非物理行）
            if c[ix["order_id"]] in SAMPLE_ORDERS:
                try:
                    pv = Decimal(c[ix["price"]])
                    valid = 1 if pv > 0 else 0
                except Exception:
                    pv, valid = None, 0
                items.append(
                    {
                        "order_id": c[ix["order_id"]],
                        "order_item_id": int(c[ix["order_item_id"]]),
                        "product_id": esc(c[ix["product_id"]]),
                        "seller_id": esc(c[ix["seller_id"]]),
                        "shipping_limit_date": esc(c[ix["shipping_limit_date"]]),
                        "price": (str(pv) if pv is not None else None),
                        "freight_value": esc(c[ix["freight_value"]]),
                        "price_valid": valid,
                        "source_file": SOURCE_FILES["items"],
                        "source_row_no": ordinal,
                        "batch_id": f"{BATCH_ID}",
                    }
                )
                sel_prod.add(c[ix["product_id"]])
                sel_sell.add(c[ix["seller_id"]])
    with open(BIG / "olist_order_payments_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ix = {c: i for i, c in enumerate(h)}
        for ordinal, c in enumerate(rd):
            if c[ix["order_id"]] in SAMPLE_ORDERS:
                try:
                    pv = Decimal(c[ix["payment_value"]])
                    valid = 1 if pv >= 0 else 0
                except Exception:
                    pv, valid = None, 0
                pay.append(
                    {
                        "order_id": c[ix["order_id"]],
                        "payment_sequential": int(c[ix["payment_sequential"]]),
                        "payment_type": esc(c[ix["payment_type"]]),
                        "payment_installments": int(c[ix["payment_installments"]]),
                        "payment_value": (str(pv) if pv is not None else None),
                        "payment_value_valid": valid,
                        "source_file": SOURCE_FILES["payments"],
                        "source_row_no": ordinal,
                        "batch_id": f"{BATCH_ID}",
                    }
                )
    with open(BIG / "olist_order_reviews_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ix = {c: i for i, c in enumerate(h)}
        for ordinal, c in enumerate(rd):  # 0 基逻辑序号=已批 source_ordinal（含内嵌换行由解析器计数）
            if c[ix["order_id"]] in SAMPLE_ORDERS:
                try:
                    sc = int(c[ix["review_score"]])
                    valid = 1
                except Exception:
                    sc, valid = None, 0
                rev.append(
                    {
                        "review_key": f"rk_{SRC16}_{ordinal:06d}",
                        "review_id": esc(c[ix["review_id"]]),
                        "order_id": esc(c[ix["order_id"]]),
                        "review_score": sc,
                        "review_comment_title": esc(c[ix["review_comment_title"]]),
                        "review_comment_message": esc(c[ix["review_comment_message"]]),
                        "review_creation_date": esc(c[ix["review_creation_date"]]),
                        "review_answer_timestamp": esc(c[ix["review_answer_timestamp"]]),
                        "score_valid": valid,
                        "source_file": SOURCE_FILES["reviews"],
                        "source_row_no": ordinal,
                        "batch_id": f"{BATCH_ID}",
                    }
                )
    with open(BIG / "olist_customers_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ix = {c: i for i, c in enumerate(h)}
        for c in rd:
            if c[ix["customer_id"]] in {r[1] for r in orders}:
                cust.append(
                    (
                        c[ix["customer_id"]],
                        esc(c[ix["customer_unique_id"]]),
                        esc(c[ix["customer_zip_code_prefix"]]),
                        esc(c[ix["customer_city"]]),
                        esc(c[ix["customer_state"]]),
                    )
                )
                sel_cust.add(c[ix["customer_zip_code_prefix"]])
    prod_cat = {}
    with open(BIG / "olist_products_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ix = {c: i for i, c in enumerate(h)}
        rn = 0
        for c in rd:
            rn += 1
            if c[ix["product_id"]] in sel_prod:
                raw = c[ix["product_category_name"]].strip()
                prod_cat[c[ix["product_id"]]] = raw
                dim_missing = (
                    1
                    if any(
                        c[ix[k]].strip() == "" for k in ("product_length_cm", "product_height_cm", "product_width_cm")
                    )
                    else 0
                )
                prod.append((c[ix["product_id"]], (raw or None), dim_missing, SOURCE_FILES["products"], rn, BATCH_ID))
    with open(BIG / "olist_sellers_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ix = {c: i for i, c in enumerate(h)}
        for c in rd:
            if c[ix["seller_id"]] in sel_sell:
                sell.append(
                    (
                        c[ix["seller_id"]],
                        esc(c[ix["seller_zip_code_prefix"]]),
                        esc(c[ix["seller_city"]]),
                        esc(c[ix["seller_state"]]),
                    )
                )
    trans = {}
    with open(BIG / "product_category_name_translation.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        next(rd)
        for c in rd:
            trans[c[0]] = c[1]
    geo_rows, geo_expected = [], defaultdict(list)
    zips = {c[2] for c in cust} | {c[1] for c in sell}
    with open(BIG / "olist_geolocation_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ix = {c: i for i, c in enumerate(h)}
        rn = 0
        for c in rd:
            rn += 1
            if c[ix["geolocation_zip_code_prefix"]] in zips:
                geo_rows.append(
                    (
                        c[ix["geolocation_zip_code_prefix"]],
                        float(c[ix["geolocation_lat"]]),
                        float(c[ix["geolocation_lng"]]),
                        esc(c[ix["geolocation_city"]]),
                        esc(c[ix["geolocation_state"]]),
                        SOURCE_FILES["geolocation"],
                        rn,
                        BATCH_ID,
                    )
                )
                geo_expected[(c[ix["geolocation_zip_code_prefix"]], c[ix["geolocation_state"]])].append(
                    (float(c[ix["geolocation_lat"]]), float(c[ix["geolocation_lng"]]))
                )
    geo_dim = []
    for (z, st), coords in sorted(geo_expected.items()):
        lats = sorted(x[0] for x in coords)
        lngs = sorted(x[1] for x in coords)
        n = len(coords)
        med = lambda s: s[(n - 1) // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
        city = Counter(c[3] for c in geo_rows if c[0] == z and c[4] == st).most_common(1)[0][0]
        geo_dim.append((z, st, round(med(lats), 6), round(med(lngs), 6), city, n))
    return {
        "orders": orders,
        "items": items,
        "pay": pay,
        "rev": rev,
        "cust": cust,
        "prod": prod,
        "sell": sell,
        "geo_rows": geo_rows,
        "geo_dim": geo_dim,
        "trans": trans,
        "prod_cat": prod_cat,
        "pur10": pur10,
        "delivered": delivered,
        "geo_expected_groups": len(geo_expected),
    }


def dwd_derive(S):
    """dwd_fact_order 行 + 三类 DWD（已在装载行基础上派生/核对）。"""
    rev_by_order = defaultdict(list)
    for r in S["rev"]:
        rev_by_order[r["order_id"]].append(r)
    dwd = []
    for r in S["orders"]:
        oid, cid, st, pur, ddel, est = r[0], r[1], r[2], r[3], r[6], r[7]
        it = [x for x in S["items"] if x["order_id"] == oid]
        ps = [x for x in S["pay"] if x["order_id"] == oid]
        rv = rev_by_order.get(oid, [])
        amt = sum((Decimal(x["price"]) for x in it if x["price"] is not None and x["price_valid"] == 1), Decimal("0"))
        fr = sum((Decimal(x["freight_value"]) for x in it if x["freight_value"] is not None), Decimal("0"))
        pay = sum(
            (
                Decimal(x["payment_value"])
                for x in ps
                if x["payment_value"] is not None and x["payment_value_valid"] == 1
            ),
            Decimal("0"),
        )
        rep = None
        if rv:
            rep = int(
                max(
                    rv,
                    key=lambda x: (
                        0 if x["review_answer_timestamp"] else 1,
                        x["review_answer_timestamp"] or "",
                        x["review_key"],
                    ),
                )["review_score"]
            )
        dmax_d = ddel[:10] if ddel else None
        late_flag = 1 if (dmax_d and est and dmax_d[:10] > est[:10]) else 0
        dur_anomaly = 0
        dur_days = None
        if dmax_d:
            try:
                dd = (datetime.strptime(dmax_d, "%Y-%m-%d") - datetime.strptime(pur[:10], "%Y-%m-%d")).days
                dur_days = dd
                dur_anomaly = 1 if dd < 0 else 0
            except ValueError:
                pass
        m13_reason = None
        if not ddel or not est:
            m13_reason = "missing_date"
        elif dur_anomaly:
            m13_reason = "time_anomaly"
        flags = ",".join(
            f
            for f, bad in (
                ("no_items", not it),
                ("no_payments", not ps),
                ("no_reviews", not rv),
                ("time_anomaly", bool(dur_anomaly)),
            )
            if bad
        )
        dwd.append(
            (
                oid,
                cid,
                st,
                pur,
                (ddel or None),
                (est or None),
                str(amt.quantize(Decimal("0.00000001"))) if it else None,
                str(fr.quantize(Decimal("0.00000001"))) if it else None,
                (str(pay.quantize(Decimal("0.00000001"))) if ps else None),
                len(it),
                len(ps),
                len(rv),
                rep,
                1 if it else 0,
                1 if ps else 0,
                1 if rv else 0,
                flags or None,
                late_flag,
                dur_days,
                (m13_reason or None),
            )
        )
    return dwd


DDL_EXTRA = [
    "DROP VIEW IF EXISTS commerce_dw.ads_v_sales_overview",
    "DROP TABLE IF EXISTS commerce_dw.dwd_fact_order_item",
    "DROP TABLE IF EXISTS commerce_dw.dwd_fact_payment",
    "DROP TABLE IF EXISTS commerce_dw.dwd_fact_review",
    "DROP TABLE IF EXISTS commerce_dw.dim_category",
    """CREATE TABLE IF NOT EXISTS commerce_dw.dim_category (category_pt VARCHAR(64) NOT NULL,
        category_name VARCHAR(64) NOT NULL, translated TINYINT NOT NULL)
        ENGINE=OLAP DUPLICATE KEY(category_pt) DISTRIBUTED BY HASH(`category_pt`)
        BUCKETS 3 PROPERTIES('replication_num'='1')""",
    "DROP VIEW IF EXISTS commerce_dw.dws_sales_monthly",
    "DROP TABLE IF EXISTS commerce_dw.dws_sales_monthly_v1",
    """CREATE TABLE IF NOT EXISTS commerce_dw.dws_sales_monthly_v1 (
        ym VARCHAR(7) NOT NULL, revenue DECIMAL(38,8), orders INT,
        coverage_status VARCHAR(32), comparable TINYINT, mom_pct DECIMAL(38,10),
        policy_version VARCHAR(64))
        ENGINE=OLAP UNIQUE KEY(ym) DISTRIBUTED BY HASH(`ym`) BUCKETS 3
        PROPERTIES('replication_num'='1')""",
    """CREATE OR REPLACE VIEW commerce_dw.dws_sales_monthly AS
        SELECT ym, revenue, orders, coverage_status, comparable, mom_pct, policy_version
        FROM commerce_dw.dws_sales_monthly_v1""",
    """CREATE OR REPLACE VIEW commerce_dw.ads_v_sales_overview AS
        SELECT ym, revenue, orders, coverage_status, comparable, mom_pct AS m10_mom_pct, policy_version,
               revenue / NULLIF(orders, 0) AS avg_order_value
        FROM commerce_dw.dws_sales_monthly
        ORDER BY ym""",
    """CREATE TABLE IF NOT EXISTS commerce_dw.dwd_fact_order_item (
        order_id VARCHAR(64) NOT NULL, order_item_id INT NOT NULL, product_id VARCHAR(64),
        seller_id VARCHAR(64), shipping_limit_date DATETIME, price DECIMAL(10,2), freight_value DECIMAL(10,2),
        price_valid TINYINT, source_file VARCHAR(128) NOT NULL, source_row_no INT NOT NULL,
        batch_id VARCHAR(32) NOT NULL)
        ENGINE=OLAP DUPLICATE KEY(order_id, order_item_id) DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
        PROPERTIES('replication_num'='1')""",
    """CREATE TABLE IF NOT EXISTS commerce_dw.dwd_fact_payment (
        order_id VARCHAR(64) NOT NULL, payment_sequential INT NOT NULL, payment_type VARCHAR(32),
        payment_installments INT, payment_value DECIMAL(10,2), payment_value_valid TINYINT,
        source_file VARCHAR(64), source_row_no INT, batch_id VARCHAR(32))
        ENGINE=OLAP DUPLICATE KEY(order_id, payment_sequential) DISTRIBUTED BY HASH(`order_id`) BUCKETS 3
        PROPERTIES('replication_num'='1')""",
    """CREATE TABLE IF NOT EXISTS commerce_dw.dwd_fact_review (
        review_key VARCHAR(64) NOT NULL, review_id VARCHAR(64), order_id VARCHAR(64),
        review_score INT NULL, review_comment_title VARCHAR(255), review_comment_message TEXT,
        review_creation_date DATETIME, review_answer_timestamp DATETIME, score_valid TINYINT,
        source_file VARCHAR(64), source_row_no INT, batch_id VARCHAR(32))
        ENGINE=OLAP DUPLICATE KEY(review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 3
        PROPERTIES('replication_num'='1')""",
    """ALTER TABLE commerce_dw.dwd_fact_order ADD COLUMN late_flag TINYINT NULL""",
    """ALTER TABLE commerce_dw.dwd_fact_order ADD COLUMN delivery_duration_days INT NULL""",
    """ALTER TABLE commerce_dw.dwd_fact_order ADD COLUMN m13_excluded_reason VARCHAR(32) NULL""",
]

OWN_TABLES = [
    "ods_orders",
    "ods_order_items",
    "ods_order_payments",
    "ods_order_reviews",
    "ods_customers",
    "ods_products",
    "ods_sellers",
    "ods_geolocation",
    "ods_category_translation",
    "dwd_fact_order",
    "dwd_fact_order_item",
    "dwd_fact_payment",
    "dwd_fact_review",
    "dim_date",
    "dim_category",
    "dim_product",
    "dim_customer",
    "dim_seller",
    "dim_geo_zip_state",
    "bridge_order_category",
    "bridge_order_seller",
    "dws_sales_monthly_v1",
    "dws_logistics_monthly_v1",
]


def load_round(cur, S, round_no):
    for t in OWN_TABLES:
        cur.execute(f"TRUNCATE TABLE commerce_dw.{t}")
    batch = f"{BATCH_ID}{round_no}"

    def ins(table, cols, rows):
        if not rows:
            return 0
        sql = f"INSERT INTO commerce_dw.{table} ({','.join(cols)}) VALUES " + "(" + ",".join(["%s"] * len(cols)) + ")"
        data = [tuple(v for v in r) for r in rows]
        for i in range(0, len(data), 500):
            cur.executemany(sql, data[i : i + 500])
        return len(data)

    n = {}
    n["ods_orders"] = ins(
        "ods_orders",
        [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
        S["orders"],
    )
    n["ods_order_items"] = ins(
        "ods_order_items",
        ["order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_date", "price", "freight_value"],
        [
            (
                r["order_id"],
                r["order_item_id"],
                r["product_id"],
                r["seller_id"],
                r["shipping_limit_date"],
                r["price"],
                r["freight_value"],
            )
            for r in S["items"]
        ],
    )
    n["ods_order_payments"] = ins(
        "ods_order_payments",
        ["order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value"],
        [
            (r["order_id"], r["payment_sequential"], r["payment_type"], r["payment_installments"], r["payment_value"])
            for r in S["pay"]
        ],
    )
    n["ods_order_reviews"] = ins(
        "ods_order_reviews",
        [
            "review_key",
            "review_id",
            "order_id",
            "review_score",
            "review_comment_title",
            "review_comment_message",
            "review_creation_date",
            "review_answer_timestamp",
        ],
        [
            (
                r["review_key"],
                r["review_id"],
                r["order_id"],
                r["review_score"],
                r["review_comment_title"],
                r["review_comment_message"],
                r["review_creation_date"],
                r["review_answer_timestamp"],
            )
            for r in S["rev"]
        ],
    )
    n["ods_customers"] = ins(
        "ods_customers",
        ["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city", "customer_state"],
        S["cust"],
    )
    n["ods_products"] = ins(
        "ods_products", ["product_id", "product_category_name"], [(a, b) for (a, b, *r) in S["prod"]]
    )
    n["ods_sellers"] = ins(
        "ods_sellers", ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"], S["sell"]
    )
    n["ods_geolocation"] = ins(
        "ods_geolocation",
        ["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng", "geolocation_city", "geolocation_state"],
        [(a, b, c2, d, e) for (a, b, c2, d, e, *r) in S["geo_rows"]],
    )
    n["ods_category_translation"] = ins(
        "ods_category_translation",
        ["product_category_name", "product_category_name_english"],
        [list(t) for t in S["trans"].items()],
    )
    # dims（TRUNCATE 后单次插入）
    d0, d1 = datetime(2016, 9, 1), datetime(2018, 10, 31)
    dd = []
    dcur = d0
    while dcur <= d1:
        dd.append((dcur.date().isoformat(), dcur.strftime("%Y-%m"), dcur.strftime("%Y-%m-01")))
        dcur += timedelta(days=1)
    n["dim_date"] = ins("dim_date", ["d", "ym", "month_start"], dd)
    translated = set(S["trans"].keys())  # 葡语原名集合（成员判定；英文名经 S["trans"].get 取得）
    cat_rows = [(en, 1) for (pt, en) in S["trans"].items()] + [
        (nm, 0) for nm in ("pc_gamer", "portateis_cozinha_e_preparadores_de_alimentos")
    ]
    n["dim_category"] = ins(
        "dim_category",
        ["category_pt", "category_name", "translated"],
        [(pt, en, 1) for (pt, en) in S["trans"].items()]
        + [(nm, nm, 0) for nm in ("pc_gamer", "portateis_cozinha_e_preparadores_de_alimentos")],
    )
    n["dim_product"] = ins(
        "dim_product",
        ["product_id", "product_category_name", "dim_missing_flag"],
        [(a, b, c2) for (a, b, c2, *r) in S["prod"]],
    )
    n["dim_customer"] = ins(
        "dim_customer",
        ["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city", "customer_state"],
        S["cust"],
    )
    n["dim_seller"] = ins(
        "dim_seller", ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"], S["sell"]
    )
    n["dim_geo_zip_state"] = ins(
        "dim_geo_zip_state",
        ["zip_prefix", "state", "lat_median", "lng_median", "city_mode", "source_rows"],
        S["geo_dim"],
    )
    # 三类 DWD
    item_cols = [
        "order_id",
        "order_item_id",
        "product_id",
        "seller_id",
        "shipping_limit_date",
        "price",
        "freight_value",
        "price_valid",
        "source_file",
        "source_row_no",
        "batch_id",
    ]
    n["dwd_fact_order_item"] = ins(
        "dwd_fact_order_item", item_cols, [tuple(r[c] for c in item_cols) for r in S["items"]]
    )
    pay_cols = [
        "order_id",
        "payment_sequential",
        "payment_type",
        "payment_installments",
        "payment_value",
        "payment_value_valid",
        "source_file",
        "source_row_no",
        "batch_id",
    ]
    n["dwd_fact_payment"] = ins("dwd_fact_payment", pay_cols, [tuple(r[c] for c in pay_cols) for r in S["pay"]])
    rev_cols = [
        "review_key",
        "review_id",
        "order_id",
        "review_score",
        "review_comment_title",
        "review_comment_message",
        "review_creation_date",
        "review_answer_timestamp",
        "score_valid",
        "source_file",
        "source_row_no",
        "batch_id",
    ]
    n["dwd_fact_review"] = ins("dwd_fact_review", rev_cols, [tuple(r[c] for c in rev_cols) for r in S["rev"]])
    # dwd_fact_order
    dwd = dwd_derive(S)
    n["dwd_fact_order"] = ins(
        "dwd_fact_order",
        [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
            "item_amount_sum",
            "freight_amount_sum",
            "payment_amount_sum",
            "item_rows",
            "payment_rows",
            "review_rows",
            "rep_review_score",
            "has_items",
            "has_payments",
            "has_reviews",
            "quality_flags",
            "late_flag",
            "delivery_duration_days",
            "m13_excluded_reason",
        ],
        dwd,
    )
    # 桥
    bridge_cat, bridge_sell = [], []
    translated = set(S["trans"].keys())  # 葡语原名集合（成员判定；英文名经 S["trans"].get 取得）
    prod_cat = S["prod_cat"]
    for r in S["items"]:
        oid = r["order_id"]
        raw = prod_cat.get(r["product_id"], "")
        price = Decimal(r["price"]) if r["price"] is not None and r["price_valid"] == 1 else Decimal("0")
        if raw == "":
            cat, flag = "UNKNOWN", -1
        elif raw in translated:
            cat, flag = S["trans"].get(raw, raw), 1
        else:
            cat, flag = raw, 0
        bridge_cat.append((oid, cat, flag, str(price.quantize(Decimal("0.00000001"))), 1))
        bridge_sell.append((oid, r["seller_id"], str(price.quantize(Decimal("0.00000001"))), 1))
    agg_cat = defaultdict(Decimal)
    agg_cat_n = defaultdict(int)
    flg = {}
    for oid, cat, flag, amt, rn2 in bridge_cat:
        agg_cat[(oid, cat)] += Decimal(amt)
        agg_cat_n[(oid, cat)] += rn2
        flg[(oid, cat)] = flag
    bridge_cat = [
        (oid, cat, flg[(oid, cat)], str(v.quantize(Decimal("0.00000001"))), agg_cat_n[(oid, cat)])
        for (oid, cat), v in sorted(agg_cat.items())
    ]
    agg_s = defaultdict(Decimal)
    agg_s_n = defaultdict(int)
    for oid, s, amt, rn2 in bridge_sell:
        agg_s[(oid, s)] += Decimal(amt)
        agg_s_n[(oid, s)] += rn2
    bridge_sell = [
        (oid, s, str(v.quantize(Decimal("0.00000001"))), agg_s_n[(oid, s)]) for (oid, s), v in sorted(agg_s.items())
    ]
    n["bridge_order_category"] = ins(
        "bridge_order_category", ["order_id", "category", "translated_flag", "item_amount", "item_rows"], bridge_cat
    )
    n["bridge_order_seller"] = ins(
        "bridge_order_seller", ["order_id", "seller_id", "item_amount", "item_rows"], bridge_sell
    )
    # DWS v2（policy 字段：从 D04 全源月状态取；样本月）
    cur.execute(
        """INSERT INTO commerce_dw.dws_sales_monthly_v1 (ym, revenue, orders, coverage_status,
        comparable, mom_pct, policy_version)
        SELECT DATE_FORMAT(order_purchase_timestamp, '%Y-%m'), SUM(item_amount_sum), COUNT(DISTINCT order_id),
               NULL, NULL, NULL, %s
        FROM commerce_dw.dwd_fact_order WHERE order_status='delivered' AND has_items=1
        GROUP BY DATE_FORMAT(order_purchase_timestamp, '%Y-%m')""",
        (POLICY_VERSION,),
    )
    n["dws_sales_monthly_v1"] = cur.rowcount
    # 回填 coverage/comparable（依 D04 policy-v2 全源状态；Doris UPDATE 不支持 JOIN → 单表逐行）
    rows_now = cur.execute("SELECT ym, revenue, orders, coverage_status FROM commerce_dw.dws_sales_monthly_v1") or []
    cols = [d[0] for d in cur.description]
    rows_now = [dict(zip(cols, r)) for r in cur.fetchall()]
    ymset = {r["ym"] for r in rows_now}
    for r in rows_now:
        ym = r["ym"]
        cov = POLICY_STATUS["months"].get(ym, {}).get("coverage_status", "sparse")
        cur.execute(
            "UPDATE commerce_dw.dws_sales_monthly_v1 SET coverage_status=%s, comparable=0, mom_pct=NULL WHERE ym=%s",
            (cov, ym),
        )
        y, mo = int(ym[:4]), int(ym[5:7])
        py, pm = (y - 1, 12) if mo == 1 else (y, mo - 1)
        prev = f"{py:04d}-{pm:02d}"
        prow = next((x for x in rows_now if x["ym"] == prev), None)
        comp = False
        mom = None
        if (
            prow is not None
            and Decimal(prow["revenue"]) != 0
            and cov == "full_in_sample"
            and prow["coverage_status"] == "full_in_sample"
            and int(r["orders"]) >= THRESH
            and int(prow["orders"]) >= THRESH
        ):
            comp = True
            mom = (Decimal(r["revenue"]) - Decimal(prow["revenue"])) / Decimal(prow["revenue"])
        cur.execute(
            "UPDATE commerce_dw.dws_sales_monthly_v1 SET comparable=%s, mom_pct=%s WHERE ym=%s",
            (
                1 if comp else 0,
                (str(mom.quantize(Decimal("0.0000000001"), rounding=ROUND_HALF_UP)) if mom is not None else None),
                ym,
            ),
        )
    n["dws_sales_monthly_v1"] = len(rows_now)
    cur.execute("""INSERT INTO commerce_dw.dws_logistics_monthly_v1 (ym, late_orders, base_orders, late_rate_raw)
        SELECT DATE_FORMAT(order_purchase_timestamp, '%Y-%m'),
               SUM(late_flag), COUNT(*),
               SUM(late_flag)/NULLIF(COUNT(*),0)
        FROM commerce_dw.dwd_fact_order
        WHERE order_status='delivered' AND has_items=1 AND m13_excluded_reason IS NULL
        GROUP BY DATE_FORMAT(order_purchase_timestamp, '%Y-%m')""")
    n["dws_logistics_monthly_v1"] = cur.rowcount
    return n


def verify(conn, cur, S, dwd):
    v = {}
    print("[verify] len(S.items)=", len(S["items"]), flush=True)

    def one(sql):
        for attempt in range(3):
            try:
                conn.ping(reconnect=True, attempts=3, delay=2)
                cur.execute(sql)
                break
            except mysql.connector.OperationalError:
                if attempt == 2:
                    raise
                import time

                time.sleep(2)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, [str(x) if x is not None else None for x in row])) for row in cur.fetchall()]

    counts = {}
    for t in OWN_TABLES:
        counts[t] = int(one(f"SELECT COUNT(*) AS n FROM commerce_dw.{t}")[0]["n"])
    v["counts_db_actual"] = counts
    v["counts_expected"] = {
        "ods_orders": len(S["orders"]),
        "ods_order_items": len(S["items"]),
        "ods_order_payments": len(S["pay"]),
        "ods_order_reviews": len(S["rev"]),
        "ods_customers": len(S["cust"]),
        "ods_products": len(S["prod"]),
        "ods_sellers": len(S["sell"]),
        "ods_geolocation": len(S["geo_rows"]),
        "ods_category_translation": len(S["trans"]),
        "dwd_fact_order": len(dwd),
        "dwd_fact_order_item": len(S["items"]),
        "dwd_fact_payment": len(S["pay"]),
        "dwd_fact_review": len(S["rev"]),
        "dim_date": 791,
        "dim_category": 73,
        "dim_product": len(S["prod"]),
        "dim_customer": len(S["cust"]),
        "dim_seller": len(S["sell"]),
        "dim_geo_zip_state": S["geo_expected_groups"],
        "bridge_order_category": len(
            {
                (
                    r["order_id"],
                    (
                        "UNKNOWN"
                        if not S["prod_cat"].get(r["product_id"], "").strip()
                        else S["trans"].get(
                            S["prod_cat"].get(r["product_id"], ""), S["prod_cat"].get(r["product_id"], "")
                        )
                    ),
                )
                for r in S["items"]
            }
        ),
        "bridge_order_seller": len({(r["order_id"], r["seller_id"]) for r in S["items"]}),
        "dws_sales_monthly_v1": len(
            {
                S["pur10"][o][:7]
                for o in S["delivered"]
                if any(x["order_id"] == o and x["price_valid"] == 1 for x in S["items"])
            }
        ),
        "dws_logistics_monthly_v1": len(
            {
                S["pur10"][o][:7]
                for o in S["delivered"]
                if any(x["order_id"] == o and x["price_valid"] == 1 for x in S["items"])
                and next((x for x in S["orders"] if x[0] == o), (None,) * 8)[6] is not None
                and next((x for x in S["orders"] if x[0] == o), (None,) * 8)[7] is not None
            }
        ),
    }
    v["counts_match"] = {t: (counts[t] == v["counts_expected"][t]) for t in counts}
    v["distinct_vs_total"] = {
        t: {"distinct": int(one(f"SELECT COUNT(DISTINCT {k}) AS n FROM commerce_dw.{t}")[0]["n"]), "total": counts[t]}
        for t, k in (
            ("dim_date", "d"),
            ("dim_category", "category_name"),
            ("dim_product", "product_id"),
            ("dim_customer", "customer_id"),
            ("dim_seller", "seller_id"),
            ("dim_geo_zip_state", "zip_prefix, state"),
        )
    }
    v["dims_unique"] = all(x["distinct"] == x["total"] for x in v["distinct_vs_total"].values())
    amt = one("SELECT SUM(item_amount_sum) AS s, SUM(freight_amount_sum) AS f FROM commerce_dw.dwd_fact_order")[0]
    exp_amt = sum(
        Decimal(r["price"])
        for r in S["items"]
        if r["price"] is not None and r["price_valid"] == 1 and r["order_id"] in S["delivered"]
    )
    v["amounts"] = {
        "m01_sample_by_cent": str(exp_amt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "dwd_item_amount_sum": str(Decimal(amt["s"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "match": str(exp_amt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        == str(Decimal(amt["s"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
    }
    joins = {}
    for name, sql in (
        (
            "items_product",
            "SELECT COUNT(*) AS n FROM commerce_dw.ods_order_items i JOIN commerce_dw.dim_product p ON p.product_id=i.product_id",
        ),
        (
            "items_seller",
            "SELECT COUNT(*) AS n FROM commerce_dw.ods_order_items i JOIN commerce_dw.dim_seller s ON s.seller_id=i.seller_id",
        ),
        (
            "items_category_via_product",
            "SELECT COUNT(*) AS n FROM commerce_dw.ods_order_items i JOIN commerce_dw.dim_product p ON p.product_id=i.product_id JOIN commerce_dw.dim_category c ON c.category_pt=p.product_category_name",
        ),
        (
            "order_customer",
            "SELECT COUNT(*) AS n FROM commerce_dw.dwd_fact_order d JOIN commerce_dw.dim_customer c ON c.customer_id=d.customer_id",
        ),
        (
            "order_date_unique_day_key",
            "SELECT COUNT(*) AS n FROM commerce_dw.dwd_fact_order d JOIN commerce_dw.dim_date dd ON dd.d=DATE(d.order_purchase_timestamp)",
        ),
        (
            "order_geo_zip_state",
            "SELECT COUNT(*) AS n FROM commerce_dw.dwd_fact_order d JOIN commerce_dw.dim_customer c ON c.customer_id=d.customer_id JOIN commerce_dw.dim_geo_zip_state g ON g.zip_prefix=c.customer_zip_code_prefix AND g.state=c.customer_state",
        ),
        (
            "payment_order",
            "SELECT COUNT(*) AS n FROM commerce_dw.dwd_fact_payment p JOIN commerce_dw.dwd_fact_order d ON d.order_id=p.order_id",
        ),
        (
            "review_order",
            "SELECT COUNT(*) AS n FROM commerce_dw.dwd_fact_review r JOIN commerce_dw.dwd_fact_order d ON d.order_id=r.order_id",
        ),
    ):
        joins[name] = {"rows": int(one(sql)[0]["n"])}
    base = {
        "items_product": len(S["items"]),
        "items_seller": len(S["items"]),
        "items_category_via_product": sum(
            1 for r in S["items"] if S["prod_cat"].get(r["product_id"], "").strip() != ""
        ),
        "order_customer": len(S["orders"]),
        "order_date_unique_day_key": len(S["orders"]),
        "order_geo_zip_state": len(S["orders"]),
        "payment_order": len(S["pay"]),
        "review_order": len(S["rev"]),
    }
    empty_cat_rows = len(S["items"]) - base["items_category_via_product"]
    v["fanout"] = {
        k: {"join_rows": x["rows"], "expected": base[k], "no_fanout": x["rows"] == base[k]} for k, x in joins.items()
    }
    v["fanout"]["items_category_via_product"]["expected_note"] = (
        f"非空品类行数 {base['items_category_via_product']}（独立源推导）；空品类行 {empty_cat_rows} 行"
        "不经 dim_category（UNKNOWN 经 bridge_order_category 覆盖）——dim_cat join 少 1 行非扇出"
    )
    # ---- 全量守恒守卫（root 衔接）：全体明细→product→category LEFT JOIN+COALESCE UNKNOWN ----
    full = one("""SELECT COUNT(*) AS n, SUM(COALESCE(i.price,0)) AS sum_price,
        COALESCE(MAX(CASE WHEN c.category_pt IS NULL AND (p.product_category_name IS NULL OR p.product_category_name='') THEN 'UNKNOWN' END),'no_unknown') AS has_unknown,
        COUNT(DISTINCT CASE WHEN c.translated=0 THEN c.category_pt END) AS untranslated_names
        FROM commerce_dw.ods_order_items i
        LEFT JOIN commerce_dw.dim_product p ON p.product_id = i.product_id
        LEFT JOIN commerce_dw.dim_category c ON c.category_pt = p.product_category_name""")
    exp_full_sum = sum(Decimal(r["price"]) for r in S["items"] if r["price"] is not None)
    v["full_left_join_guard"] = {
        "rows": int(full[0]["n"]),
        "expected_rows": len(S["items"]),
        "rows_all_preserved": int(full[0]["n"]) == len(S["items"]),
        "sum_price": str(Decimal(full[0]["sum_price"]).quantize(Decimal("0.00000001"))),
        "expected_sum_price": str(exp_full_sum.quantize(Decimal("0.00000001"))),
        "sum_exact": str(Decimal(full[0]["sum_price"]).quantize(Decimal("0.00000001")))
        == str(exp_full_sum.quantize(Decimal("0.00000001"))),
        "unknown_mapped_for_empty_category": full[0]["has_unknown"] == "UNKNOWN",
        "untranslated_original_names": int(full[0]["untranslated_names"]),
        "no_distinct_no_row_drop": "LEFT JOIN 全行保留；未译原名保留；UNKNOWN 仅空品类（policy-b）",
    }
    # ---- staging 重复不被吞（源重复=事实；Duplicate 全行保留+查询暴露） ----
    dup_geo = one("""SELECT COUNT(*) AS dup_groups FROM (
        SELECT geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state, COUNT(*) AS c
        FROM commerce_dw.ods_geolocation GROUP BY 1,2,3,4,5 HAVING c > 1) t""")[0]["dup_groups"]
    dup_rev = one("""SELECT COUNT(*) AS dup_groups FROM (
        SELECT review_id, COUNT(*) AS c FROM commerce_dw.ods_order_reviews GROUP BY review_id HAVING c > 1) t""")[0][
        "dup_groups"
    ]
    v["staging_dup_not_silently_merged"] = {
        "geo_dup_groups_in_sample": int(dup_geo),
        "review_id_dup_groups_in_sample": int(dup_rev),
        "model": "Duplicate Key 全行保留；静默合并=0（表模型不掩盖源重复）",
    }
    # ---- B-08 oracle：已批映射（0 基 source_ordinal）↔ Doris 键↔源行 一一对应 ----
    oracle = {}
    map_path = REPO / "data/processed/olist_reviews/review_key_source_map.jsonl"
    with open(map_path, encoding="utf-8") as f:
        for line in f:
            m = json.loads(line)
            oracle[int(m["source_ordinal"])] = (m["review_key"], m["review_id"], m["order_id"])
    assert 0 in oracle and oracle[0][0].endswith("_000000"), "边界断言：ordinal=0 不得被视为缺失"

    def key_oracle_check(table):
        rows = one(f"SELECT review_key, review_id, order_id FROM commerce_dw.{table}")
        bad = []
        for r in rows:
            ordn = int(r["review_key"].rsplit("_", 1)[1])
            o = oracle.get(ordn)
            if o is None or o[0] != r["review_key"] or o[1] != r["review_id"] or o[2] != r["order_id"]:
                bad.append({"review_key": r["review_key"], "ordinal": ordn})
        return {"rows": len(rows), "mismatches": bad, "all_match": not bad, "ordinal0_boundary_in_map": True}

    v["review_key_oracle"] = {
        "dwd_fact_review": key_oracle_check("dwd_fact_review"),
        "ods_order_reviews": key_oracle_check("ods_order_reviews"),
        "rule": "review_key=已批 0 基 source_ordinal（review_key_source_map.jsonl oracle）",
    }
    # ---- B-10：item 源定位（13 行逐行 (order_id,item_id)→source_row_no 与源一致；非空/非负/唯一） ----
    exp_item_pos = {(r["order_id"], r["order_item_id"]): r["source_row_no"] for r in S["items"]}
    got = one(
        "SELECT order_id, order_item_id, source_row_no, source_file, batch_id FROM commerce_dw.dwd_fact_order_item"
    )
    item_bad = [
        r
        for r in got
        if r["source_row_no"] is None
        or int(r["source_row_no"]) < 0
        or exp_item_pos.get((r["order_id"], int(r["order_item_id"]))) != int(r["source_row_no"])
    ]
    rn_list = [int(r["source_row_no"]) for r in got]
    v["item_source_trace"] = {
        "rows": len(got),
        "null_row_no": sum(1 for r in got if r["source_row_no"] is None),
        "unique_row_no": len(set(rn_list)) == len(rn_list),
        "all_match_source_position": not item_bad,
        "source_file_sample": got[0]["source_file"] if got else None,
        "batch_id_sample": got[0]["batch_id"] if got else None,
        "bad": item_bad[:3],
    }
    print(
        "[verify] base.items_category=",
        base["items_category_via_product"],
        "| len(S.items) again=",
        len(S["items"]),
        flush=True,
    )
    v["m13_exclusions"] = one("""SELECT
        SUM(CASE WHEN m13_excluded_reason='missing_date' THEN 1 ELSE 0 END) AS excluded_missing_date,
        SUM(CASE WHEN m13_excluded_reason='time_anomaly' THEN 1 ELSE 0 END) AS excluded_time_anomaly,
        SUM(late_flag) AS late_orders,
        SUM(CASE WHEN m13_excluded_reason IS NULL THEN 1 ELSE 0 END) AS base_orders
        FROM commerce_dw.dwd_fact_order WHERE order_status='delivered' AND has_items=1""")
    v["dws_sales"] = one(
        "SELECT ym, revenue, orders, coverage_status, comparable, mom_pct, policy_version "
        "FROM commerce_dw.dws_sales_monthly ORDER BY ym"
    )
    v["dws_logistics"] = one(
        "SELECT ym, late_orders, base_orders, late_rate_raw FROM commerce_dw.dws_logistics_monthly ORDER BY ym"
    )
    v["ads_ranking"] = one("SELECT category, amount, share, rnk FROM commerce_dw.ads_v_category_ranking ORDER BY rnk")
    v["unknown_present"] = any(r["category"] == "UNKNOWN" for r in v["ads_ranking"])
    v["untranslated_original_names_present"] = any(
        r["category"] in ("pc_gamer", "portateis_cozinha_e_preparadores_de_alimentos") for r in v["ads_ranking"]
    )
    v["unknown_definition_note"] = "UNKNOWN 仅空品类（本轮真实空品类订单在样）；未译 2 类保留原名（policy b）"
    v["n05_answer_null_note"] = "源 answer NULL=0（D04 实测）——本样本未覆盖该防御分支，仅保留规则"
    return v


def main():
    S = load_source()
    dwd = dwd_derive(S)
    cfg = {}
    for envf in (REPO / "deploy/doris/.env.local", REPO / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        database="commerce_dw",
        connection_timeout=20,
    )
    cur = conn.cursor()
    for sql in DDL_EXTRA:
        try:
            cur.execute(sql)
        except Exception:
            pass  # 已存在（幂等）
    rounds = []
    for rn in (1, 2):
        n = load_round(cur, S, rn)
        v = verify(conn, cur, S, dwd)
        rounds.append({"round": rn, "insert": n, "verify": v})
        print(
            f"[round{rn}] counts_match_all={all(v['counts_match'].values())} "
            f"dims_unique={v['dims_unique']} fanout_ok={all(x['no_fanout'] for x in v['fanout'].values())}",
            flush=True,
        )
    idem = {
        "rounds_equal_counts": rounds[0]["verify"]["counts_db_actual"] == rounds[1]["verify"]["counts_db_actual"],
        "rounds_equal_amounts": rounds[0]["verify"]["amounts"] == rounds[1]["verify"]["amounts"],
        "rounds_equal_dims_unique": rounds[0]["verify"]["dims_unique"] == rounds[1]["verify"]["dims_unique"],
    }
    conn.close()
    res = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "policy_version": POLICY_VERSION,
        "sample_orders": SAMPLE_ORDERS,
        "empty_cat_order": EMPTY_CAT_ORDER,
        "rounds": rounds,
        "idempotency": idem,
        "current_pointer": {"model_results": "docs/implementation/D05/d05_model_results.json（本轮重建）"},
    }
    (OUTD5 / "d05_model_results.json").write_text(
        json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    print("IDEMPOTENT:", idem)
    print(
        "OVERALL:",
        "PASS"
        if (
            idem["rounds_equal_counts"]
            and idem["rounds_equal_amounts"]
            and rounds[-1]["verify"]["dims_unique"]
            and all(x["no_fanout"] for x in rounds[-1]["verify"]["fanout"].values())
            and all(rounds[-1]["verify"]["counts_match"].values())
        )
        else "FAIL",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
