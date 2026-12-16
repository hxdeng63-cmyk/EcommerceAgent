# -*- coding: utf-8 -*-
"""core8 候选只读适配器（MC-07B2）：M01/M02/M04/M10/M11/M13/M15/M16 @514 候选。

公开接口（供后续 engine/metric graph 装配）：
    query_core8(metric: "M01"|"M02"|"M04"|"M10"|"M11"|"M13"|"M15"|"M16",
                start="YYYY-MM-DD", end="YYYY-MM-DD"（右开）,
                group="scalar"|"month"（按指标许可）, category=None（仅 M11）,
                connect_fn=None) -> dict（rows + provenance；JSON 可序列化）

口径来源（不发明）：
- M01 delivered 且有效明细收入：item×price_valid=1 ∩ order delivered（已签锚 13221498.11）；
  M02 同口径订单数（96478）；M04=M01/M02（先聚合再除，137.041586 锚）；
- M10 仅 month、窗须月对齐：真实 M01 月序列（基期=首月前一自然月，窗额外读取一月，
  输出仅窗内月）+ comparability-policy-v2-conservative-tail 逐字复用
  warehouse/sql/reference_mysql/v1/m10_sales_mom_pct_comparable.sql：
  coverage_status = sparse(订单<30) / tail_coverage_unverified(该月 delivered 最大下单日<当月天数)
  / full_in_sample；可比 = 日历相邻 ∧ prev 非 NULL/0 ∧ 两侧订单≥30 ∧ 两侧 full_in_sample；
  非可比 mom_pct=NULL、金额原样保留；
- M11 仅 month、窗须月对齐：services/sql/d07_category_monthly.sql 已签语义（桥表去重明细
  ∩ delivered 订单，(order_id,category) 粒度无 fanout）；UNKNOWN/未译 PT 保留；
  share 分母=同月全体品类金额（category 过滤只筛行不缩分母）；
- M13/M15/M16：直接渲染 services/sql/cand/m4_m13_global|m4_m15_global|m4_stats_global_all.sql
  已批模板（{CAND_DB}→父库；仅追加窗谓词 o.purchase_ts 与 month 分组 o.purchase_ym——
  列名取自 cand/m4_order_scope.sql 视图定义）。
时间归属：order_purchase_timestamp（[start,end) 右开；月键 'YYYY-MM'）。
守卫：连接前校验 root 绑定（父 db/DV/manifest 物理+内容）；参数白名单；每条 SQL 经
services/sql_guard.validate_sql（allowed_views=候选内 4 个只读对象，app_db=父库；生产
APPROVED_VIEWS 不改）。不收任意 SQL/db/table/路径。
"""
from __future__ import annotations

import argparse
import calendar
import datetime as _dt
import hashlib
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "services") not in sys.path:
    sys.path.insert(0, str(REPO / "services"))

from sql_guard import SqlGuardError, validate_sql  # noqa: E402  已批只读守卫（不改）

BINDING_REL = "docs/implementation/runtime/M19_ADOPTED_FACT_BINDING_V1.json"
BINDING_SHA_EXPECTED = "67078697857974f39598932fb77834e507d11fbf6c79ead06ceb2e9efd595b32"
METRICS = ("M01", "M02", "M04", "M10", "M11", "M13", "M15", "M16")
GROUP_OK = {"M01": ("scalar", "month"), "M02": ("scalar", "month"),
            "M04": ("scalar", "month"), "M10": ("month",), "M11": ("month",),
            "M13": ("scalar", "month"), "M15": ("scalar",), "M16": ("scalar",)}
MONTH_ONLY = ("M10", "M11")
UNIT = {"M01": "BRL", "M02": "orders", "M04": "BRL_per_order", "M10": "mom_pct_or_null",
        "M11": "share_of_month_category_amount", "M13": "late_rate",
        "M15": "avg_representative_score", "M16": "bad_review_rate"}
# 候选库内 core8 只读对象白名单（基表/桥/M4 视图；生产 APPROVED_VIEWS 不动）
CORE8_OBJECTS = frozenset({"dwd_fact_order", "dwd_fact_order_item",
                           "bridge_order_category", "m4_v_order_scope"})
M4_TEMPLATES = {"M13": "services/sql/cand/m4_m13_global.sql",
                "M15": "services/sql/cand/m4_m15_global.sql",
                "M16": "services/sql/cand/m4_stats_global_all.sql"}
M10_POLICY_REF = "warehouse/sql/reference_mysql/v1/m10_sales_mom_pct_comparable.sql"
M10_POLICY = "comparability-policy-v2-conservative-tail"
M11_D07_REF = "services/sql/d07_category_monthly.sql"
M10_MIN_ORDERS = 30  # 原 policy 已批阈值（非新设）
CATEGORY_RE = re.compile(r"^(UNKNOWN|[a-z0-9_]{1,64})$")  # 格式白名单：无引号/空白/大小写漂移


class Core8Refused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}:{detail}")
        self.code, self.detail = code, detail


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _sha_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _repo_rel(target: str, what: str) -> Path:
    if not isinstance(target, str) or not target.strip():
        raise Core8Refused(f"{what}_invalid", repr(target)[:80])
    q = Path(target)
    if q.is_absolute() or ".." in q.parts:
        raise Core8Refused(f"{what}_invalid", target)
    p = (REPO / q).resolve(strict=False)
    if REPO.resolve(strict=False) not in p.parents:
        raise Core8Refused(f"{what}_invalid", target)
    return p


def _verified_parent() -> dict:
    """父身份：从唯一 root 绑定取 db/DV/manifest 并核物理+内容（连接前）。"""
    bp = _repo_rel(BINDING_REL, "binding_path")
    if not bp.is_file():
        raise Core8Refused("binding_missing", str(bp))
    if _sha_file(bp) != BINDING_SHA_EXPECTED:
        raise Core8Refused("binding_sha_mismatch", "")
    b = json.loads(bp.read_text(encoding="utf-8"))
    par = b["parent"]
    mp = _repo_rel(par["manifest"], "parent_manifest_path")
    if not mp.is_file():
        raise Core8Refused("parent_manifest_missing", str(mp))
    if _sha_file(mp) != par["manifest_sha256"]:
        raise Core8Refused("parent_manifest_sha_mismatch", "")
    man = json.loads(mp.read_text(encoding="utf-8"))
    if man.get("db") != par["db"] or man.get("data_version") != par["data_version"]:
        raise Core8Refused("parent_manifest_content_mismatch", f"db={man.get('db')}")
    if par.get("access") != "readonly":
        raise Core8Refused("parent_access_not_readonly", repr(par.get("access")))
    return par


def _prev_ym(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def _validate(metric, start, end, group, category) -> None:
    """参数守卫（连接前）。窗仅接受规范 ASCII YYYY-MM-DD；其余 ISO 形式一律 window_invalid。

    Python>=3.11 的 date.fromisoformat 另接受 YYYYMMDD 与星期日期 YYYY-Www / YYYY-Www-D；
    这些串若放行会原样拼入 SQL（_win/_m10_series_sql）：Doris 不可转换→谓词 NULL→静默
    返回空/NULL（与合法空窗的合同 NULL 无法区分），星期日恰为月初时还会绕过月对齐并在
    _prev_ym 泄漏 ValueError。故在 fromisoformat 之前以完整 ASCII 形式强制拒绝（不改 SQL 生成器）。
    """
    if not isinstance(metric, str) or metric not in METRICS:
        raise Core8Refused("metric_invalid", repr(metric)[:60])
    if not isinstance(group, str) or group not in GROUP_OK[metric]:
        raise Core8Refused("group_not_supported_for_metric",
                            f"{metric}:{repr(group)[:40]}")
    for name, v in (("start", start), ("end", end)):
        if isinstance(v, Path) or not isinstance(v, str):
            raise Core8Refused("window_invalid", f"{name}={v!r}")
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v) is None:
            raise Core8Refused("window_invalid", f"{name}={v!r}")
        try:
            _dt.date.fromisoformat(v)
        except ValueError:
            raise Core8Refused("window_invalid", f"{name}={v}") from None
    s, e = _dt.date.fromisoformat(start), _dt.date.fromisoformat(end)
    if not (s < e):
        raise Core8Refused("calendar_invalid", f"{start}..{end}")
    if metric in MONTH_ONLY and (s.day != 1 or e.day != 1):
        # D07 合同为整自然月（dws_sales_monthly/ads_v_category_monthly_d07）：
        # 非月对齐窗会产生半月金额/半月分母——明确拒绝而非静默重解释
        raise Core8Refused("window_not_month_aligned", f"{metric}:{start}..{end}")
    if category is not None:
        if not isinstance(category, str) or not CATEGORY_RE.fullmatch(category):
            raise Core8Refused("category_invalid", repr(category)[:60])
        if metric != "M11":
            raise Core8Refused("category_not_supported_for_metric", metric)


def _real_connect(db: str):
    """复用 DV-02 候选只读客户端的配置读取（d06 cfg_read 键集）；root 只读 SELECT。"""
    from m4_doris_client_cand import read_cfg
    import mysql.connector
    cfg = read_cfg()
    return mysql.connector.connect(host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]),
                                   user="root", password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                                   database=db, connection_timeout=30, charset="utf8mb4")


def _month_expr(alias: str, col: str = "order_purchase_timestamp") -> str:
    return f"SUBSTR(CAST({alias}.{col} AS CHAR), 1, 7)"


def _win(alias: str, col: str, start: str, end: str) -> str:
    return f"{alias}.{col} >= '{start}' AND {alias}.{col} < '{end}'"


def _build_sql(par: dict, metric: str, group: str, start: str, end: str,
               category: str | None) -> str:
    """M01/M02/M04（基表映射）与 M11（d07_category_monthly 已签语义 CTE 化）。"""
    P = f"`{par['db']}`"
    win = _win("o", "order_purchase_timestamp", start, end)
    mk = _month_expr("o")
    msel = f", {mk} AS ym" if group == "month" else ""
    if metric in ("M01", "M02", "M04"):
        return (f"SELECT SUM(i.price) AS revenue{msel}, COUNT(DISTINCT o.order_id) AS orders "
                f"FROM {P}.`dwd_fact_order_item` i "
                f"JOIN {P}.`dwd_fact_order` o ON o.order_id = i.order_id "
                f"WHERE o.order_status = 'delivered' AND i.price_valid = 1 AND {win}"
                + (f" GROUP BY {mk} ORDER BY {mk}" if group == "month" else ""))
    if metric == "M11":
        # 过滤作用于外层 base 行（CTE 内桥表别名 b 在外层不可见）；mt 先于过滤聚合→分母不缩
        cat_f = f" AND base.category = '{category}'" if category else ""
        return (f"WITH base AS (SELECT {mk} AS ym, b.category AS category, "
                f"MAX(b.translated_flag) AS translated_flag, SUM(b.item_amount) AS amount "
                f"FROM {P}.`bridge_order_category` b "
                f"JOIN {P}.`dwd_fact_order` o ON o.order_id = b.order_id "
                f"WHERE o.order_status = 'delivered' AND {win} GROUP BY {mk}, b.category), "
                f"mt AS (SELECT ym, SUM(amount) AS month_total FROM base GROUP BY ym) "
                f"SELECT base.ym, base.category, base.translated_flag, base.amount, "
                f"mt.month_total, CASE WHEN mt.month_total = 0 THEN NULL "
                f"ELSE base.amount / mt.month_total END AS share "
                f"FROM base JOIN mt ON mt.ym = base.ym{cat_f} "
                f"ORDER BY base.ym, base.category")
    raise Core8Refused("metric_invalid", metric)


def _m10_series_sql(par: dict, start: str, end: str) -> tuple[str, str]:
    """M01 月序列 + delivered_max_day；窗自首月前一自然月起（基期），止于 end（右开）。"""
    P = f"`{par['db']}`"
    base_start = f"{_prev_ym(start[:7])}-01"
    mk = _month_expr("o")
    sql = (f"SELECT {mk} AS ym, SUM(i.price) AS revenue, COUNT(DISTINCT o.order_id) AS orders, "
           f"MAX(DAY(o.order_purchase_timestamp)) AS delivered_max_day "
           f"FROM {P}.`dwd_fact_order_item` i "
           f"JOIN {P}.`dwd_fact_order` o ON o.order_id = i.order_id "
           f"WHERE o.order_status = 'delivered' AND i.price_valid = 1 "
           f"AND {_win('o', 'order_purchase_timestamp', base_start, end)} "
           f"GROUP BY {mk} ORDER BY {mk}")
    return sql, base_start


def _template_sql(par: dict, metric: str, group: str, start: str, end: str) -> tuple[str, dict]:
    """渲染 services/sql/cand 已批模板：{CAND_DB}→父库；仅追加窗谓词与 month 分组。"""
    rel = M4_TEMPLATES[metric]
    p = _repo_rel(rel, "template_path")
    raw = p.read_text(encoding="utf-8")
    body = " ".join(ln.strip() for ln in raw.splitlines()
                    if ln.strip() and not ln.strip().startswith("--")).strip().rstrip(";")
    body = body.replace("{CAND_DB}", f"`{par['db']}`")
    win = _win("o", "purchase_ts", start, end)
    if " WHERE " in body:
        body = body.replace(" WHERE ", f" WHERE {win} AND ", 1)
    else:
        body = f"{body} WHERE {win}"
    if group == "month":
        body = body.replace(" FROM ", ", o.purchase_ym AS ym FROM ", 1) \
                   + " GROUP BY o.purchase_ym ORDER BY o.purchase_ym"
    return body, {"template": rel, "template_sha256": _sha_file(p)}


def _run(cur, sql: str, db: str):
    """每条 SQL 先过已批 sql_guard（AST 只读 + 对象白名单 + app_db=父库），再执行。"""
    g = validate_sql(sql, allowed_views=CORE8_OBJECTS, app_db=db)
    cur.execute(sql)
    cols = [d[0] for d in cur.description] if cur.description else []
    return cols, [list(r) for r in cur.fetchall()], {
        "statement_type": g.statement_type, "referenced_views": g.referenced_views,
        "cte_names": g.cte_names, "allowed_objects": sorted(CORE8_OBJECTS)}


def _num(v):
    """Doris DECIMAL(Decimal)→float（不截断）；int/float 原型；None/str/bool 透传。"""
    if v is None or isinstance(v, (bool, str, bytes)):
        return v
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, int):
        return int(v)
    if isinstance(v, float):
        return float(v)
    return str(v)


def _coverage_status(ym: str, orders, delivered_max_day) -> tuple[str, int]:
    """原 policy：sparse(<30) / tail_coverage_unverified(max_day<当月天数) / full_in_sample。"""
    days = calendar.monthrange(int(ym[:4]), int(ym[5:7]))[1]
    if orders is None or orders < M10_MIN_ORDERS:
        return "sparse", days
    if delivered_max_day is None or delivered_max_day < days:
        return "tail_coverage_unverified", days
    return "full_in_sample", days


def _m10_rows(series: list[dict], start: str, end: str) -> list[dict]:
    """逐字复用 comparability-policy-v2-conservative-tail 的 CASE 判定序。"""
    first_ym, last_ym = start[:7], (_dt.date.fromisoformat(end) - _dt.timedelta(days=1)).isoformat()[:7]
    by = {r["ym"]: r for r in series}
    out = []
    for ym in sorted(by):
        if not (first_ym <= ym <= last_ym):
            continue  # 基期月仅作分母，不输出
        cur = by[ym]
        pym = _prev_ym(ym)
        prev = by.get(pym)
        cur_st, days = _coverage_status(ym, cur["orders"], cur["delivered_max_day"])
        prev_st = _coverage_status(pym, prev["orders"], prev["delivered_max_day"])[0] if prev else None
        prev_rev = prev["revenue"] if prev else None
        if prev is None:
            why = "missing_prev_month"
        elif prev_rev is None or prev_rev == 0:
            why = "prev_zero_or_null"
        elif cur["orders"] < M10_MIN_ORDERS:
            why = "cur_sparse_below_threshold"
        elif prev["orders"] < M10_MIN_ORDERS:
            why = "prev_sparse_below_threshold"
        elif cur_st != "full_in_sample":
            why = f"cur_{cur_st}"
        elif prev_st != "full_in_sample":
            why = f"prev_{prev_st}"
        else:
            why = "comparable"
        comparable = why == "comparable"
        mom = (cur["revenue"] - prev_rev) / prev_rev if comparable else None
        out.append({"ym": ym, "amount": cur["revenue"], "orders": cur["orders"],
                    "prev_ym": pym, "prev_amount": prev_rev,
                    "prev_orders": (prev["orders"] if prev else None),
                    "delivered_max_day": cur["delivered_max_day"], "days_in_month": days,
                    "coverage_status": cur_st, "prev_coverage_status": prev_st,
                    "full_in_sample": cur_st == "full_in_sample",
                    "comparable": comparable, "comparability": why,
                    "value": mom, "mom_pct": mom,
                    "numerator": (cur["revenue"] - prev_rev) if comparable else None,
                    "denominator": prev_rev if comparable else None})
    return out


def _shape(metric: str, group: str, cols: list, rows: list, start: str, end: str) -> list[dict]:
    recs = [dict(zip(cols, (_num(v) for v in r))) for r in rows]
    if metric == "M10":
        return _m10_rows(recs, start, end)
    out = []
    for i, d in enumerate(recs):
        row = {"result_index": i}
        if group == "month":
            row["ym"] = str(d["ym"])
        if metric in ("M01", "M02"):
            val = d["revenue"] if metric == "M01" else d["orders"]
            row.update(revenue=d["revenue"], orders=d["orders"], value=val,
                       numerator=val, denominator=None)
        elif metric == "M04":
            rev, ords = d["revenue"], d["orders"]
            aov = None if (rev is None or not ords) else rev / ords
            row.update(revenue=rev, orders=ords, aov=aov, value=aov,
                       numerator=rev, denominator=ords)
        elif metric == "M11":
            row.update(category=d["category"], translated_flag=d["translated_flag"],
                       amount=d["amount"], month_total=d["month_total"], share=d["share"],
                       value=d["share"], numerator=d["amount"], denominator=d["month_total"])
        elif metric == "M13":
            base, late = d["base_orders"], d["late_orders"]
            excl = (d["missing_delivered"] or 0) + (d["missing_estimated"] or 0) + (d["time_anomaly"] or 0)
            row.update(base_orders=base, delivered_total=d["delivered_total"],
                       late_orders=late, missing_delivered=d["missing_delivered"],
                       missing_estimated=d["missing_estimated"], time_anomaly=d["time_anomaly"],
                       exclusion_identity_ok=(base or 0) + excl == (d["delivered_total"] or 0),
                       value=None if (not base or late is None) else late / base,
                       numerator=late, denominator=base)
            row["late_rate"] = row["value"]
        elif metric == "M15":
            row.update(orders_with_representative=d["orders_with_representative"],
                       avg_rep_score_raw=d["avg_rep_score_raw"], value=d["avg_rep_score_raw"],
                       numerator=None, denominator=d["orders_with_representative"])
        elif metric == "M16":
            elig, bad = d["eligible_orders"], d["bad_1_2_orders"]
            row.update(eligible_orders=elig, rated_orders=d["rated_orders"],
                       unrated_orders=d["unrated_orders"], bad_1_2_orders=bad,
                       avg_rep_score_raw=d["avg_rep_score_raw"],
                       value=None if (not elig or bad is None) else bad / elig,
                       numerator=bad, denominator=elig)
            row["bad_review_rate"] = row["value"]
        out.append(row)
    return out


def query_core8(metric: str, start: str, end: str, group: str = "scalar",
                 category: str | None = None, connect_fn=None) -> dict:
    """core8 只读查询主入口。返回 JSON 可序列化 dict（rows+provenance）。"""
    par = _verified_parent()                      # 身份：连接前
    _validate(metric, start, end, group, category)  # 参数：连接前
    meta: dict = {}
    if metric == "M10":
        sql, base_start = _m10_series_sql(par, start, end)
        role = "m01_month_series_plus_base_period"
        meta = {"series_window": {"start": base_start, "end": end, "right_open": True},
                "base_period_ym": _prev_ym(start[:7])}
    elif metric in M4_TEMPLATES:
        sql, tmeta = _template_sql(par, metric, group, start, end)
        role = "cand_template_plus_window"
        meta = {**tmeta, "window_column": "o.purchase_ts", "month_key_column": "o.purchase_ym"}
    else:
        sql = _build_sql(par, metric, group, start, end, category)
        role = "base_table_readonly_mapping"
    conn = (connect_fn() if connect_fn is not None else _real_connect(par["db"]))
    try:
        cols, rows, guard = _run(conn.cursor(), sql, par["db"])
    finally:
        try:
            conn.close()
        except Exception:
            pass
    out_rows = _shape(metric, group, cols, rows, start, end)
    prov = {
        "parent_db": par["db"], "parent_data_version": par["data_version"],
        "parent_manifest": par["manifest"], "parent_manifest_sha256": par["manifest_sha256"],
        "binding": BINDING_REL, "binding_sha256": BINDING_SHA_EXPECTED,
        "metric": metric, "grain": group, "unit": UNIT[metric],
        "window": {"start": start, "end": end, "right_open": True},
        "window_contract": ("month_aligned_whole_months" if metric in MONTH_ONLY
                            else "right_open_filter"),
        "time_attribution": "order_purchase_timestamp",
        "filters": {"category": category},
        "sql_role": role, "sql": sql, "sql_sha256": _sha_text(sql),
        "guard": guard,
        "null_conventions": {"zero_or_missing_denominator": "NULL",
                             "m10_not_comparable_mom_null": metric == "M10",
                             "m11_zero_month_total_share_null": metric == "M11"},
        **meta,
        "readonly": True}
    if metric == "M10":
        prov.update(policy=M10_POLICY, policy_reference=M10_POLICY_REF,
                    policy_reference_sha256=_sha_file(_repo_rel(M10_POLICY_REF, "policy_path")),
                    min_orders_both_sides=M10_MIN_ORDERS,
                    coverage_rule="sparse(<30)/tail_coverage_unverified(max delivered day<days_in_month)/full_in_sample")
    if metric == "M11":
        prov.update(d07_reference=M11_D07_REF,
                    d07_reference_sha256=_sha_file(_repo_rel(M11_D07_REF, "d07_path")),
                    denominator="same-month all-category amount (category filter does not shrink)")
    return {"metric": metric, "group": group, "window": {"start": start, "end": end},
            "rows": out_rows, "provenance": prov}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="core8_cand_adapter",
                                 description="core8 候选只读适配（514 绑定）")
    ap.add_argument("--metric", required=True, choices=list(METRICS))
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--group", default=None)
    ap.add_argument("--category", default=None)
    args = ap.parse_args(argv)
    group = args.group or ("month" if args.metric in MONTH_ONLY else "scalar")
    try:
        res = query_core8(args.metric, args.start, args.end, group, args.category)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    except Core8Refused as r:
        print(json.dumps({"refused": True, "code": r.code, "detail": r.detail},
                          ensure_ascii=False))
        return 2
    except SqlGuardError as r:
        print(json.dumps({"refused": True, "code": f"sql_guard:{r.code}", "detail": r.detail},
                          ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
