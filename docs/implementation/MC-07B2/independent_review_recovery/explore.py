# -*- coding: utf-8 -*-
"""复审方自有机读探针（SELECT/SHOW only；python -B；不输出凭据；结果只落本目录）。"""
import datetime as _dt
import json
import sys
from pathlib import Path

REPO = Path("E:/python/code/MultiAgent")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
from services.commerce_metric_expansion import core8_cand_adapter as C8  # noqa: E402

out = {}


def iso(s):
    try:
        return _dt.date.fromisoformat(s).isoformat()
    except ValueError:
        return "REFUSED"


out["fromisoformat"] = {s: iso(s) for s in (
    "2018-06-01", "20180601", "2018-W23-1", "2018-W23", "2018-06-01T00:00:00",
    "2018-06-01 00:00:00", "2018-6-1", "2018061", "2018-06-01'", "２０１８-０６-０１", "+2018-06-01")}

par = C8._verified_parent()
db = par["db"]
conn = C8._real_connect(db)
cur = conn.cursor()


def q(sql):
    cur.execute(sql)
    cols = [d[0] for d in cur.description]
    return cols, [list(r) for r in cur.fetchall()]


out["db_identity"] = {"database()": q("SELECT DATABASE()")[1][0][0], "version": q("SELECT VERSION()")[1][0][0],
                      "select1": q("SELECT 1")[1][0][0], "parent_db": db, "dv12_in_db_name": par["data_version"][:12] in db}
out["tables"] = sorted(r[0] for r in q(f"SHOW TABLES FROM `{db}`")[1])
out["cand_databases"] = [r[0] for r in q("SHOW DATABASES")[1] if str(r[0]).startswith("commerce_dw")]
for t in ("m4_v_order_scope", "dwd_fact_order", "dwd_fact_order_item", "bridge_order_category", "dws_sales_monthly_v1"):
    out[f"columns:{t}"] = [[r[0], r[1]] for r in q(f"SHOW COLUMNS FROM `{db}`.`{t}`")[1]]
out["ts_range"] = q(f"SELECT MIN(order_purchase_timestamp), MAX(order_purchase_timestamp), COUNT(*) FROM `{db}`.`dwd_fact_order`")[1]
out["price_valid_def"] = q(f"SELECT price_valid, COUNT(*), SUM(price IS NULL), SUM(price <= 0), SUM(price > 0) "
                           f"FROM `{db}`.`dwd_fact_order_item` GROUP BY price_valid")[1]
cur.execute(f"SELECT SUM(i.price), COUNT(DISTINCT o.order_id) FROM `{db}`.`dwd_fact_order_item` i JOIN `{db}`.`dwd_fact_order` o "
            f"ON o.order_id=i.order_id WHERE o.order_status='delivered' AND i.price_valid=1")
r = cur.fetchone()
out["m01_raw"] = [type(r[0]).__name__, str(r[0]), type(r[1]).__name__, str(r[1])]
cats = q(f"SELECT category, MIN(translated_flag), MAX(translated_flag), COUNT(*) FROM `{db}`.`bridge_order_category` GROUP BY category ORDER BY category")[1]
out["categories_n"] = len(cats)
out["categories_regex_violations"] = [c[0] for c in cats if not C8.CATEGORY_RE.fullmatch(c[0])]
out["categories_translated_flag_hist"] = {str(f): sum(1 for c in cats if c[1] == f and c[2] == f) for f in (-1, 0, 1)}
out["categories_flag_mixed"] = [c[0] for c in cats if c[1] != c[2]]
out["bridge_cols_sample_types"] = out["columns:bridge_order_category"]
conn.close()
(HERE / "explore_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
