# -*- coding: utf-8 -*-
"""core8 候选只读适配器（MC-07B2）：M01/M02/M04/M10/M11/M13/M15/M16 @514 候选。

公开接口（供后续 engine/metric graph 装配）：
    query_core8(metric: "M01"|"M02"|"M04"|"M10"|"M11"|"M13"|"M15"|"M16",
                start="YYYY-MM-DD", end="YYYY-MM-DD",
                group="scalar"|"month"（按指标许可）, category=None（仅 M11）,
                connect_fn=None) -> dict

口径来源（不发明）：
- M01 delivered 且有效明细收入：item×price_valid=1 ∩ order delivered（已签锚 13221498.11；
  order 级 item_amount_sum 与桥表合计三方一致——equivalence_probe 实证）；
- M02 同口径订单数（96478）；M04=M01/M02（先聚合再除，137.041586 锚）；
- M10 仅 month：真实 M01 月序列 + comparability-policy-v2-conservative-tail
  （日历相邻 ∧ 两侧有效订单≥30 ∧ full_in_sample；非可比 mom_pct=NULL）——
  full_in_sample 在候选=DV-02 全量构建恒真（映射声明，非新阈值）；
- M11 仅 month：services/sql/d07_category_monthly.sql 已签语义（桥表 price_valid 去重明细
  ∩ delivered 订单，(order_id,category) 粒度无 fanout；UNKNOWN/未译 PT 保留）；
  share 分母=同月全体品类金额（category 过滤只筛行不缩分母）；
- M13：m4_m13_global 已签模板语义（base=SUM(m13_eligible) 96470/排除分解；rate=late/base）；
- M15：m4_m15_global（score_rated=1 的代表评分均值）；M16：m4_stats_global_all
  （全状态对照 cohort：bad_1_2/eligible）。
时间归属：order_purchase_timestamp（[start,end) 右开；月键 'YYYY-MM'）。
守卫：连接前校验 root 绑定（父 db/DV/manifest 物理+内容）与参数白名单；
不收任意 SQL/db/table/路径；lineage 无关（纯父库只读聚合）。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

BINDING_REL = "docs/implementation/runtime/M19_ADOPTED_FACT_BINDING_V1.json"
BINDING_SHA_EXPECTED = "67078697857974f39598932fb77834e507d11fbf6c79ead06ceb2e9efd595b32"
METRICS = ("M01", "M02", "M04", "M10", "M11", "M13", "M15", "M16")
GROUP_OK = {"M01": ("scalar", "month"), "M02": ("scalar", "month"),
             "M04": ("scalar", "month"), "M10": ("month",), "M11": ("month",),
             "M13": ("scalar", "month"), "M15": ("scalar",), "M16": ("scalar",)}
UNIT = {"M01": "BRL", "M02": "orders", "M04": "BRL_per_order", "M10": "mom_pct_or_null",
         "M11": "share_of_month_category_amount", "M13": "late_rate",
         "M15": "avg_representative_score", "M16": "bad_review_rate"}
M10_MIN_ORDERS = 30  # comparability-policy-v2-conservative-tail 已批阈值（非新设）


class Core8Refused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}:{detail}")
        self.code, self.detail = code, detail


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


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
    if _sha_file(mp) != par["manifest_sha256"]:
        raise Core8Refused("parent_manifest_sha_mismatch", "")
    man = json.loads(mp.read_text(encoding="utf-8"))
    if man.get("db") != par["db"] or man.get("data_version") != par["data_version"]:
        raise Core8Refused("parent_manifest_content_mismatch", f"db={man.get('db')}")
    return par


def _validate(metric, start, end, group, category) -> None:
    if not isinstance(metric, str) or metric not in METRICS:
        raise Core8Refused("metric_invalid", repr(metric)[:60])
    if not isinstance(group, str) or group not in GROUP_OK[metric]:
        raise Core8Refused("group_not_supported_for_metric",
                            f"{metric}:{repr(group)[:40]}")
    for name, v in (("start", start), ("end", end)):
        if isinstance(v, Path) or not isinstance(v, str):
            raise Core8Refused("window_invalid", f"{name}={v!r}")
        try:
            _dt.date.fromisoformat(v)
        except ValueError:
            raise Core8Refused("window_invalid", f"{name}={v}") from None
    if not (_dt.date.fromisoformat(start) < _dt.date.fromisoformat(end)):
        raise Core8Refused("calendar_invalid", f"{start}..{end}")
    if category is not None:
        if not isinstance(category, str) or not category.strip() or "'" in category:
            raise Core8Refused("category_invalid", repr(category)[:60])
        if metric != "M11":
            raise Core8Refused("category_not_supported_for_metric", metric)


def _real_connect():
    import mysql.connector
    cfg = {}
    for envf in (REPO / "deploy/doris/.env.local", REPO / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return mysql.connector.connect(host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]),
                                    user="root", password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                                    connection_timeout=30, charset="utf8mb4")


def _sha_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _month_expr(alias: str) -> str:
    return f"SUBSTR(CAST({alias}.order_purchase_timestamp AS CHAR), 1, 7)"


def _build_sql(par: dict, metric: str, group: str, start: str, end: str,
                category: str | None) -> str:
    P = f"`{par['db']}`"
    win = (f"o.order_purchase_timestamp >= '{start}' "
            f"AND o.order_purchase_timestamp < '{end}'")
    mk = _month_expr("o")
    msel = f", {mk} AS ym" if group == "month" else ""
    mgrp = f", {mk}" if group == "month" else ""
    if metric in ("M01", "M02", "M04"):
        sql = (f"SELECT SUM(i.price) AS revenue{msel}, COUNT(DISTINCT o.order_id) AS orders "
                f"FROM {P}.`dwd_fact_order_item` i "
                f"JOIN {P}.`dwd_fact_order` o ON o.order_id = i.order_id "
                f"WHERE o.order_status = 'delivered' AND i.price_valid = 1 AND {win}"
                + (f" GROUP BY {mk} ORDER BY {mk}" if group == "month" else ""))
        return sql
    if metric == "M11":
        cat_f = f" AND b.category = '{category}'" if category else ""
        sql = (f"WITH base AS (SELECT {mk} AS ym, b.category AS category, "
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
        return sql
    # M13/M15/M16：候选内已建 m4_v_order_scope（3 M4 视图之一）
    V = f"{P}.`m4_v_order_scope`"
    if metric == "M13":
        sql = (f"SELECT SUM(o.m13_eligible) AS base_orders, COUNT(*) AS delivered_total, "                f"SUM(CASE WHEN o.late_group = 'late' THEN 1 ELSE 0 END) AS late_orders, "
                f"SUM(CASE WHEN o.m13_eligible = 0 AND o.m13_excluded_reason = "
                f"'missing_delivered_date' THEN 1 ELSE 0 END) AS missing_delivered, "
                f"SUM(CASE WHEN o.m13_eligible = 0 AND o.m13_excluded_reason = "
                f"'missing_estimated_date' THEN 1 ELSE 0 END) AS missing_estimated"
                f"{msel} FROM {V} o WHERE o.is_delivered = 1 AND {win}"
                + (f" GROUP BY {mk} ORDER BY {mk}" if group == "month" else ""))
        return sql
    if metric == "M15":
        sql = (f"SELECT COUNT(*) AS orders_with_representative, "
                f"AVG(o.rep_review_score_d04) AS avg_rep_score_raw{msel} "
                f"FROM {V} o WHERE o.score_rated = 1 AND {win}"
                + (f" GROUP BY {mk} ORDER BY {mk}" if group == "month" else ""))
        return sql
    sql = (f"SELECT COUNT(*) AS eligible_orders, SUM(o.score_rated) AS rated_orders, "
            f"SUM(CASE WHEN o.rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) "
            f"AS bad_1_2_orders{msel} FROM {V} o WHERE {win}"
            + (f" GROUP BY {mk} ORDER BY {mk}" if group == "month" else ""))
    return sql


def _run(cur, sql: str):
    cur.execute(sql)
    cols = [d[0] for d in cur.description] if cur.description else []
    return cols, [list(r) for r in cur.fetchall()]


def _m10_from_series(rows_m01: list) -> list[dict]:
    """M10：已批 comparability-policy-v2-conservative-tail（复用逻辑，非简单 LAG）。

    可比 = 日历相邻（ym+1）∧ 两侧有效订单≥30 ∧ full_in_sample（候选=DV-02 全量构建恒真
    ——映射声明）；非可比 mom_pct=NULL 但两侧金额原样保留。
    """
    series = sorted({str(r[0]) for r in rows_m01})
    by = {str(r[0]): r for r in rows_m01}
    out = []
    for ym in series:
        prev_ym = None
        y, m = int(ym[:4]), int(ym[5:7])
        if m == 1:
            prev_ym = f"{y - 1}-12"
        elif m > 1:
            prev_ym = f"{y}-{m - 1:02d}"
        cur = by.get(ym)
        prev = by.get(prev_ym) if prev_ym else None
        comparable = False
        mom = None
        prev_amount = None
        if prev is not None and cur is not None:
            prev_amount = float(prev[1]) if prev[1] is not None else None
            cur_amount = float(cur[1]) if cur[1] is not None else None
            prev_orders = int(prev[2]) if prev[2] is not None else 0
            cur_orders = int(cur[2]) if cur[2] is not None else 0
            if (prev_amount not in (None, 0.0) and cur_amount is not None
                    and prev_orders >= M10_MIN_ORDERS and cur_orders >= M10_MIN_ORDERS):
                comparable = True
                mom = (cur_amount - prev_amount) / prev_amount
        out.append({"ym": ym, "amount": (float(cur[1]) if cur and cur[1] is not None else None),
                     "prev_ym": prev_ym, "prev_amount": prev_amount,
                     "orders": (int(cur[2]) if cur and cur[2] is not None else None),
                     "comparable": comparable, "mom_pct": mom})
    return out


def query_core8(metric: str, start: str, end: str, group: str = "scalar",
                 category: str | None = None, connect_fn=None) -> dict:
    """core8 只读查询主入口。返回 JSON 可序列化 dict（rows+provenance）。"""
    par = _verified_parent()
    _validate(metric, start, end, group, category)
    sql = _build_sql(par, metric, group, start, end, category)
    cols: list = []
    rows: list = []
    if metric != "M10":  # M10 无主 SQL——基于 M01 月序列计算（下方 series 分支）
        conn = (connect_fn() if connect_fn is not None else _real_connect())
        try:
            cur = conn.cursor()
            cols, rows = _run(cur, sql)
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def num(v):
        if v is None:
            return None
        return float(v) if isinstance(v, float) else int(v)

    out_rows: list[dict] = []
    extra: dict = {}
    if metric == "M10":
        # M10 基于真实 M01 序列（金额+订单）计算——序列本身来自同一 SQL 层
        series_sql = _build_sql(par, "M01", "month", start, end, None)
        conn2 = (connect_fn() if connect_fn is not None else _real_connect())
        try:
            cur2 = conn2.cursor()
            _, srows = _run(cur2, series_sql)
        finally:
            try:
                conn2.close()
            except Exception:
                pass
        out_rows = _m10_from_series(srows)
        extra = {"series_sql": series_sql, "series_sql_sha256": _sha_text(series_sql),
                  "policy": "comparability-policy-v2-conservative-tail",
                  "min_orders_both_sides": M10_MIN_ORDERS,
                  "full_in_sample_mapping": "候选=DV-02 全量构建（无抽样）→恒真（映射声明）"}
    elif metric == "M04":
        for r in rows:
            d = dict(zip(cols, r))
            rev, ords = d.get("revenue"), d.get("orders")
            aov = None if (rev is None or not ords) else float(rev) / int(ords)
            row = {"revenue": num(rev), "orders": num(ords), "aov": aov,
                    "numerator": num(rev), "denominator": num(ords)}
            if group == "month":
                row["ym"] = str(d.get("ym"))
            out_rows.append(row)
    elif metric == "M13":
        for i, r in enumerate(rows):
            d = dict(zip(cols, r))
            base, late = d.get("base_orders"), d.get("late_orders")
            rate = None if (not base or late is None) else float(late) / int(base)
            row = {"result_index": i, "base_orders": num(base),
                    "delivered_total": num(d.get("delivered_total")),
                    "late_orders": num(late), "missing_delivered": num(d.get("missing_delivered")),
                    "missing_estimated": num(d.get("missing_estimated")),
                    "numerator": num(late), "denominator": num(base), "late_rate": rate}
            if group == "month":
                row["ym"] = str(d.get("ym"))
            out_rows.append(row)
    elif metric == "M16":
        for i, r in enumerate(rows):
            d = dict(zip(cols, r))
            elig, bad = d.get("eligible_orders"), d.get("bad_1_2_orders")
            rate = None if (not elig or bad is None) else float(bad) / int(elig)
            out_rows.append({"result_index": i, "eligible_orders": num(elig),
                              "rated_orders": num(d.get("rated_orders")),
                              "bad_1_2_orders": num(bad),
                              "numerator": num(bad), "denominator": num(elig),
                              "bad_review_rate": rate})
    else:
        for i, r in enumerate(rows):
            d = dict(zip(cols, r))
            row = {"result_index": i, **{k: num(v) for k, v in d.items()}}
            if group == "month" and "ym" in d:
                row["ym"] = str(d["ym"])
            out_rows.append(row)
    prov = {
        "parent_db": par["db"], "parent_data_version": par["data_version"],
        "parent_manifest_sha256": par["manifest_sha256"],
        "binding_sha256": BINDING_SHA_EXPECTED,
        "metric": metric, "grain": group,
        "window": {"start": start, "end": end, "right_open": True},
        "time_attribution": "order_purchase_timestamp",
        "filters": {"category": category},
        "unit": UNIT[metric], "sql": sql, "sql_sha256": _sha_text(sql),
        "null_conventions": {"zero_or_missing_denominator": "NULL",
                              "m10_not_comparable_mom_null": metric == "M10"},
        "calibers": {"M01": "delivered∩price_valid=1 明细收入（锚 13221498.11=order 级与桥表三方一致）",
                      "M13": "m4_m13_global 已签模板语义（base 96470/排除分解）",
                      "M15": "score_rated=1 代表评分均值（m4_m15_global）",
                      "M16": "全状态对照 cohort bad_1_2/eligible（m4_stats_global_all）",
                      "M11": "d07_category_monthly 已签语义（桥表去重明细；UNKNOWN/未译 PT 保留；"
                              "share 分母=同月全体品类）"} if metric in ("M01", "M13", "M15", "M16", "M11") else {},
        "readonly": True}
    out = {"metric": metric, "group": group, "window": {"start": start, "end": end},
            "rows": out_rows, "provenance": prov, **extra}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="core8_cand_adapter",
                                 description="core8 候选只读适配（514 绑定）")
    ap.add_argument("--metric", required=True, choices=list(METRICS))
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--group", default=None)
    ap.add_argument("--category", default=None)
    args = ap.parse_args(argv)
    group = args.group or ("month" if args.metric in ("M10", "M11") else "scalar")
    try:
        res = query_core8(args.metric, args.start, args.end, group, args.category)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    except Core8Refused as r:
        print(json.dumps({"refused": True, "code": r.code, "detail": r.detail},
                          ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
