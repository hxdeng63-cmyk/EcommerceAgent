"""DV-02 版本化转换：在候选库内重建 14 个 DIM/DWD/桥/DWS 对象。

- 13 条 INSERT 语句从冻结 etl/d06_transform_dq.py 以 AST 提取、逐字节复用（记 SHA）；
- 仅 dwd_fact_order 的 INSERT 由本阶段 D04 实现替换：
    rep_review_score     = D04 代表评分（score_valid=1 → NULL-answer-last → answer DESC → review_key DESC）
    rep_review_score_max = MAX(review_score)（旧口径，显式诊断列）
  其余列/谓词/关联与冻结 INSERT 逐字相同（只把 rev 子查询的两列与 INSERT 列表各加一项）。
- dim_date 的日期值序列与冻结实现相同（2016-09-01..2018-10-31）。
- 目标三元组来自 --manifest，经 verify_manifest_ext 重新校验（目标/九源/语义键/实现 SHA/落表）
  后才连接；不调用 d06_transform_dq.main / resolve_loaded_target；不猴补。
- TRUNCATE 仅作用于候选库内的 14 个派生对象（ODS 不清）；候选库由 verify 保证 != active/主库。
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = Path(__file__).resolve().parent
for _p in (str(REPO / "etl"), str(PKG), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import dwd_rep_d04.identity_ext as X  # noqa: E402

D04_REP_SQL = """
INSERT INTO dwd_fact_order
    (order_id, customer_id, order_status, order_purchase_timestamp, order_delivered_customer_date,
     order_estimated_delivery_date, item_amount_sum, freight_amount_sum, payment_amount_sum,
     item_rows, payment_rows, review_rows, rep_review_score, rep_review_score_max, has_items, has_payments, has_reviews,
     quality_flags, late_flag, delivery_duration_days, m13_excluded_reason)
    SELECT o.order_id, o.customer_id, o.order_status, o.order_purchase_timestamp,
           o.order_delivered_customer_date, o.order_estimated_delivery_date,
           agg.amt, agg.frt, pay.pv, COALESCE(agg.n,0), COALESCE(pay.n,0), COALESCE(rev.n,0),
           rev.rep_d04, rev.rep_max, CASE WHEN agg.n>0 THEN 1 ELSE 0 END, CASE WHEN pay.n>0 THEN 1 ELSE 0 END,
           CASE WHEN rev.n>0 THEN 1 ELSE 0 END,
           CONCAT_WS(',', CASE WHEN COALESCE(agg.n,0)=0 THEN 'no_items' END,
                    CASE WHEN COALESCE(pay.n,0)=0 THEN 'no_payments' END,
                    CASE WHEN COALESCE(rev.n,0)=0 THEN 'no_reviews' END,
                    CASE WHEN o.order_delivered_customer_date IS NOT NULL
                          AND o.order_delivered_customer_date<o.order_purchase_timestamp
                         THEN 'time_anomaly' END),
           CASE WHEN o.order_delivered_customer_date IS NOT NULL
                AND o.order_estimated_delivery_date IS NOT NULL
                AND DATE(o.order_delivered_customer_date)>DATE(o.order_estimated_delivery_date)
               THEN 1 ELSE 0 END,
           CASE WHEN o.order_delivered_customer_date IS NOT NULL
                THEN DATEDIFF(DATE(o.order_delivered_customer_date), DATE(o.order_purchase_timestamp)) END,
           CASE WHEN o.order_estimated_delivery_date IS NULL THEN 'missing_estimated_date'
                WHEN o.order_delivered_customer_date IS NULL THEN 'missing_delivered_date'
                WHEN o.order_delivered_customer_date<o.order_purchase_timestamp THEN 'time_anomaly' END
    FROM ods_orders o
    LEFT JOIN (SELECT order_id, SUM(price) amt, SUM(freight_value) frt, COUNT(*) n
                 FROM dwd_fact_order_item WHERE price_valid=1 GROUP BY order_id) agg ON agg.order_id=o.order_id
    LEFT JOIN (SELECT order_id, SUM(payment_value) pv, COUNT(*) n
                 FROM dwd_fact_payment WHERE payment_value_valid=1 GROUP BY order_id) pay ON pay.order_id=o.order_id
    LEFT JOIN (SELECT order_id, COUNT(*) n, MAX(review_score) rep_max,
                      MAX(CASE WHEN rn = 1 THEN review_score END) rep_d04
                 FROM (SELECT order_id, review_score,
                              ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY
                                CASE WHEN review_answer_timestamp IS NULL THEN 1 ELSE 0 END ASC,
                                review_answer_timestamp DESC, review_key DESC) AS rn
                         FROM dwd_fact_review WHERE score_valid = 1) r
                 GROUP BY order_id) rev ON rev.order_id=o.order_id
""".strip()

DERIVED_14 = (
    "dim_date",
    "dim_category",
    "dim_product",
    "dim_customer",
    "dim_seller",
    "dim_geo_zip_state",
    "dwd_fact_order",
    "dwd_fact_order_item",
    "dwd_fact_payment",
    "dwd_fact_review",
    "bridge_order_category",
    "bridge_order_seller",
    "dws_sales_monthly_v1",
    "dws_logistics_monthly_v1",
)


class TransformExtError(Exception):
    pass


def build_statements() -> list[dict]:
    """按冻结顺序返回 14 条语句：13 条复用（sha 记录）+ 1 条 D04 替换。"""
    ins = X.frozen_inserts()
    # 冻结调用的实参契约：(BATCH_ID,) 三条 / vals 一条 / 其余无参——复用时逐条同绑定
    contract = {
        "dim_date": ["vals"],
        "dwd_fact_order_item": ["(BATCH_ID,)"],
        "dwd_fact_payment": ["(BATCH_ID,)"],
        "dwd_fact_review": ["(BATCH_ID,)"],
    }
    for _i in ins:
        _exp = contract.get(_i["target"], [])
        if _i.get("params") != _exp:
            raise TransformExtError(f"冻结 INSERT 实参契约变化 {_i['target']}: {_i.get('params')} != {_exp}")
    if len(ins) != 14 or [i["target"] for i in ins] != [
        "dim_date",
        "dim_category",
        "dim_product",
        "dim_customer",
        "dim_seller",
        "dim_geo_zip_state",
        "dwd_fact_order_item",
        "dwd_fact_payment",
        "dwd_fact_review",
        "dwd_fact_order",
        "bridge_order_category",
        "bridge_order_seller",
        "dws_sales_monthly_v1",
        "dws_logistics_monthly_v1",
    ]:
        raise TransformExtError("冻结 INSERT 序列形态变化——拒绝（须人工复核）")
    out = []
    for i in ins:
        if i["target"] == "dwd_fact_order":
            out.append(
                {
                    "target": "dwd_fact_order",
                    "method": "execute",
                    "sql": D04_REP_SQL,
                    "sha256": X._sha_bytes(D04_REP_SQL.encode("utf-8")),
                    "origin": "dwd_rep_d04",
                    "params": [],
                }
            )
        else:
            out.append({**i, "origin": "frozen"})
    return out


def dim_date_values() -> list[tuple]:
    d = datetime(2016, 9, 1)
    end = datetime(2018, 10, 31)
    vals = []
    while d <= end:
        vals.append((d.date().isoformat(), d.strftime("%Y-%m"), d.strftime("%Y-%m-01")))
        d = datetime.fromordinal(d.toordinal() + 1)
    return vals


M10_COVERAGE_UPDATE = "UPDATE dws_sales_monthly_v1 SET coverage_status=%s, comparable=0, mom_pct=NULL WHERE ym=%s"
M10_MOM_UPDATE = "UPDATE dws_sales_monthly_v1 SET comparable=1, mom_pct=%s WHERE ym=%s"


def apply_m10_policy(cur, db: str) -> dict:
    """与冻结 etl/d06_transform_dq.py L652–673 逐字同逻辑：coverage_status 取
    docs/implementation/D04/monthly_coverage_status.json（policy-v2-conservative-tail；
    该文件 SHA 已在 identity 的 coverage_status_sha256），comparable/mom_pct 按
    cov_ok(full_in_sample×2) 且 orders≥30×2 且 revenue≠0 计算，10 位小数。"""
    from decimal import Decimal

    pol = json.loads((REPO / "docs/implementation/D04/monthly_coverage_status.json").read_text(encoding="utf-8"))
    cur.execute(f"SELECT ym, revenue, orders FROM {db}.dws_sales_monthly_v1 ORDER BY ym")
    rows = [{"ym": str(a), "revenue": str(b), "orders": int(c)} for a, b, c in cur.fetchall()]
    for r in rows:
        cov = pol.get("months", {}).get(r["ym"], {}).get("coverage_status", "sparse")
        cur.execute(M10_COVERAGE_UPDATE, (cov, r["ym"]))
    bym = {r["ym"]: r for r in rows}
    n_mom = 0
    for r in rows:
        ym = r["ym"]
        y, mo = int(ym[:4]), int(ym[5:7])
        prev = f"{y - 1}-12" if mo == 1 else f"{y}-{mo - 1:02d}"
        prow = bym.get(prev)
        if not prow:
            continue
        cov_ok = (
            pol["months"].get(ym, {}).get("coverage_status") == "full_in_sample"
            and pol["months"].get(prev, {}).get("coverage_status") == "full_in_sample"
        )
        n_ok = int(r["orders"]) >= 30 and int(prow["orders"]) >= 30
        if cov_ok and n_ok and Decimal(r["revenue"]) != 0:
            mom = (Decimal(r["revenue"]) - Decimal(prow["revenue"])) / Decimal(prow["revenue"])
            cur.execute(M10_MOM_UPDATE, (str(mom.quantize(Decimal("0.0000000001"))), ym))
            n_mom += 1
    return {
        "months": len(rows),
        "comparable_mom_set": n_mom,
        "policy_file_sha256": X._sha_file(REPO / "docs/implementation/D04/monthly_coverage_status.json"),
    }


def _live_cur_factory():
    """G9/G10 用：主库连接的游标（保持连接强引用）。"""
    import d06_load_doris as L
    import mysql.connector

    cfg = L.cfg_read()
    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        connection_timeout=20,
    )
    cur = conn.cursor()
    cur._dv02_conn = conn
    return cur


def run(manifest_path: str, *, connect=None, log=print) -> dict:
    """连接前：verify_manifest_ext；连接后：TRUNCATE 14 派生对象 → 14 条语句（候选库）。"""
    from dwd_rep_d04.verify_manifest_ext import verify_manifest_ext

    v = verify_manifest_ext(REPO, manifest_path, cur_factory=_live_cur_factory)
    import d06_load_doris as L  # noqa: E402 — 复用 cfg_read（只读函数）
    import mysql.connector

    cfg = L.cfg_read()
    if connect is None:

        def connect():
            return mysql.connector.connect(
                host=cfg["DORIS_HOST"],
                port=int(cfg["DORIS_QUERY_PORT"]),
                user="root",
                password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                database=v.db,
                connection_timeout=30,
            )

    conn = connect()
    cur = conn.cursor()
    batch_id = v.manifest.get("batch_id")
    report = {
        "db": v.db,
        "data_version": v.dv_ext,
        "generation": v.generation,
        "batch_id": v.manifest.get("batch_id"),
        "run_id": v.manifest.get("run_id"),
        "statements": [],
        "truncated": [],
        "dim_date_rows": 0,
    }
    try:
        for t in DERIVED_14:
            cur.execute(f"TRUNCATE TABLE {v.db}.{t}")
            report["truncated"].append(t)
        stmts = build_statements()
        for st in stmts:
            if st["target"] == "dim_date":
                vals = dim_date_values()
                cur.executemany(st["sql"], vals)
                report["dim_date_rows"] = len(vals)
            elif st.get("params") == ["(BATCH_ID,)"]:
                cur.execute(st["sql"], (batch_id,))  # 与冻结调用同绑定：manifest.batch_id
            else:
                cur.execute(st["sql"])
            report["statements"].append(
                {"target": st["target"], "origin": st["origin"], "sha256": st["sha256"], "params": st.get("params", [])}
            )
        report["m10_policy"] = apply_m10_policy(cur, v.db)
        # 行数核对（候选库）
        cur.execute(f"SELECT COUNT(*) FROM {v.db}.dwd_fact_order")
        report["dwd_fact_order_rows"] = int(cur.fetchone()[0])
        cur.execute(f"SELECT COUNT(*) FROM {v.db}.dwd_fact_order WHERE rep_review_score IS NOT NULL")
        report["rep_not_null"] = int(cur.fetchone()[0])
        cur.execute(
            f"SELECT COUNT(*) FROM {v.db}.dwd_fact_order WHERE rep_review_score IS NOT NULL "
            f"AND rep_review_score <> rep_review_score_max"
        )
        report["rep_ne_max_in_candidate_dwd"] = int(cur.fetchone()[0])
    finally:
        try:
            conn.close()
        except Exception:
            pass
    return report


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if "--manifest" not in argv:
        print("usage: transform_dwd_rep_d04.py --manifest <path>", file=sys.stderr)
        return 2
    try:
        rep = run(argv[argv.index("--manifest") + 1])
    except SystemExit as e:
        print(json.dumps({"status": "refused", "reason": str(e)[:300]}, ensure_ascii=False))
        return 2
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"status": "failed", "error_type": type(e).__name__}, ensure_ascii=False))
        return 4
    print(json.dumps({"status": "ok", **rep}, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
