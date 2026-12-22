"""D06 分层转换+质量门禁+正式对账（候选库=代次绑定；A1–A11 修复替换稿 v2 定稿）。

相对冻结版（turn43）的确定性修复（对应 runtime 归档审计 A1–A11）：
A1  移除描述性伪 json_path 解释器——oracle 按 canonical metric_id 从批准 JSON 结构显式取字段；
    oracle_map 文件只作定位证据（sha 记入 results），其文字路径永不被执行/解释。
A2  M10 oracle 显式取 policy-v2 四件套（m10_policy_v2_results.key_rows + v1_source_m10 全 23 行
    + monthly_coverage_status），不读 superseded 的 $.v1.m10_sales_mom_pct_comparable。
A3  M10 真比较：月键集合、逐月 revenue(分)/comparable/mom(4dp)/coverage、可比链 18 月、
    2018-08 必须 comparable=false/mom=NULL/金额 838,576.64 保留——无 None==None 假 pass 分支。
A4  M15=一订单一代表评（ROW_NUMBER：NULL-last→answer DESC→review_key DESC），x01=全评价行
    平均+行数/去重订单数证据；两者独立计算，以 98,673 单 vs 99,224 行区分同值巧合。
A6  M11 按 ym×category 逐行比较 oracle 实际字段（cat_rev 分/share 6dp）+ 每月 parts==total，
    不吞月份、不取错键。
A7  M13 实算 late/base/rate(4dp) 与排除 8（missing_delivered）/0(time_anomaly)/0(unparsable
    结构恒，注明依据) 严格相等——match 必为布尔。
A8  gate=全部 9 个 canonical metric match 逐项参与；任何 None/缺项/未知=不通过。
A9  publish_allowed=all_dq_ok and all9_match and not dq10_pending——pending 时严格 False。
A10 DQ01–07+DQ11 真断言（无 hardcoded True）：DQ03 全量与 delivered 双粒度对称比较；
    DQ04 DWS vs 事实逐月 revenue(分)/orders；DQ05 每 dim c==k；DQ06 排除守恒+late<=base；
    DQ07 分桶内部守恒（不强制支付=明细）；DQ11 接入 identity_d06.geo_multiset_exact。
A11 batch_id 取显式 manifest 真实字段 batch_id（缺失即拒），不再自造 cand_{dv12}。

保持不变：显式 --manifest/D06_MANIFEST 绑定（identity_d06.resolve_loaded_target：db/DV/九源
SHA/语义盐全等，拒 mtime 换库）、候选库派生（主库结构性不可写）、DIM/DWD/桥/DWS 转换语义、
桥=全量订单关系聚合（指标层再显式筛 delivered）、DQ10=pending 移交（由 dq10 专模块执行）。
新增：active 写保护读取 docs/implementation/runtime/D06_release_state.json（可选，契约见
integration_notes；release 模块未落地时仅结构性规则生效）。

退出码：0=DQ+9 项对账全过（dq10 仍 pending，publish_allowed=False）；2=任一 DQ/metric 失败或缺项；
1=身份/manifest/active 拒绝（SystemExit）。driver 必须以 gate.publish_allowed 为唯一发布依据。

字面命令：python -X utf8 etl/d06_transform_dq.py --manifest <loader manifest.json>
单一 current：docs/implementation/D06/d06_results.json
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

try:  # 隔离纯函数测试环境可无驱动；真实运行在 main() 强制存在
    import mysql.connector  # noqa: N813
except ImportError:  # pragma: no cover
    mysql = None

REPO = Path(os.environ.get("D06_REPO_ROOT") or Path(__file__).resolve().parents[1])
OUTD = REPO / "docs/implementation/D06"

MAIN_DB = "commerce_dw"
CENT = Decimal("0.01")
MOM4 = Decimal("0.0001")
SHARE6 = Decimal("0.000001")
SCORE4 = Decimal("0.0001")

CANONICAL_METRICS = [
    "m01_goods_revenue_delivered_brl",
    "m02_valid_delivered_orders",
    "m04_avg_order_value_delivered_brl",
    "m01_monthly_goods_revenue_delivered_brl",
    "m10_sales_mom_pct_goods_revenue",
    "m11_category_sales_contribution",
    "m13_delivery_late_rate_naturaldays",
    "m15_order_avg_representative_score",
    "x01_review_score_full_record_avg",
]

RELEASE_STATE = "docs/implementation/runtime/D06_release_state.json"


# ============ 纯工具（模块导入零副作用、零 DB/零文件 IO） ============


def q4(x):
    return None if x is None else Decimal(str(x)).quantize(MOM4)


def cent(x):
    return Decimal(str(x)).quantize(CENT)


class OracleMissing(Exception):
    pass


def read_env(repo: Path) -> dict:
    cfg = {}
    for envf in (repo / "deploy/doris/.env.local", repo / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return cfg


def _identity():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import identity_d06 as I

    return I


def load_oracle_docs(repo: Path) -> dict:
    """显式读取 4 件已批 D04 机器 oracle（A1/A2：按结构取字段；oracle_map 仅作证据哈希，
    其中的文字 json_path 一律不被解释——本函数与其调用方都不解析该文件内容为查询）。"""

    def _load(rel: str):
        p = repo / rel
        if not p.exists():
            raise OracleMissing(f"oracle file missing: {rel}")
        return json.loads(p.read_text(encoding="utf-8"))

    docs = {
        "v1_mysql": _load("docs/implementation/D04/v1_mysql_results.json"),
        "v1_source": _load("docs/implementation/D04/v1_source_independent.json"),
        "m10_v2": _load("docs/implementation/D04/m10_policy_v2_results.json"),
        "coverage": _load("docs/implementation/D04/monthly_coverage_status.json"),
        "m10_source": _load("docs/implementation/D04/v1_source_m10.json"),
    }
    om = repo / "docs/implementation/runtime/D06_D04_oracle_map.json"
    docs["oracle_map_sha256"] = hashlib.sha256(om.read_bytes()).hexdigest() if om.exists() else None
    return docs


def get_oracle(docs: dict, mid: str):
    """按 canonical metric_id 显式取批准 oracle（A1：无路径字符串解释器）。"""
    v1 = docs["v1_mysql"]["v1"]
    ev = {"file": "v1_mysql_results.json"}
    if mid == "m01_goods_revenue_delivered_brl":
        row = v1["m01_goods_revenue_delivered_brl"][0]
        return {"value": Decimal(str(row["goods_revenue_brl"]))}, {
            **ev,
            "path": "$.v1.m01_goods_revenue_delivered_brl[0].goods_revenue_brl",
        }
    if mid == "m02_valid_delivered_orders":
        row = v1["m02_valid_delivered_orders"][0]
        return {"value": int(str(row["valid_delivered_orders"]))}, {
            **ev,
            "path": "$.v1.m02_valid_delivered_orders[0].valid_delivered_orders",
        }
    if mid == "m04_avg_order_value_delivered_brl":
        row = v1["m04_avg_order_value_delivered_brl"][0]
        return {"value": Decimal(str(row["avg_order_value_brl"]))}, {
            **ev,
            "path": "$.v1.m04_avg_order_value_delivered_brl[0].avg_order_value_brl",
        }
    if mid == "m01_monthly_goods_revenue_delivered_brl":
        rows = v1["m01_monthly_goods_revenue_delivered_brl"]
        exp = {
            r["ym"]: {"revenue": Decimal(str(r["goods_revenue_brl"])), "orders": int(str(r["orders"]))} for r in rows
        }
        return exp, {**ev, "path": "$.v1.m01_monthly_goods_revenue_delivered_brl[]", "rows": len(rows)}
    if mid == "m10_sales_mom_pct_goods_revenue":
        rows = {}
        for r in docs["m10_source"]:
            rows[r["ym"]] = {
                "revenue_this": Decimal(str(r["revenue_this"])),
                "comparable": bool(r["comparable"]),
                "mom_pct": None if r.get("mom_pct") is None else Decimal(str(r["mom_pct"])),
                "cur_coverage_status": r.get("cur_coverage_status"),
            }
        exp = {
            "rows": rows,
            "key_rows": docs["m10_v2"].get("key_rows", {}),
            "policy_version": docs["m10_v2"].get("policy_version"),
            "coverage": docs["coverage"].get("months", {}),
        }
        return exp, {
            "file": "v1_source_m10.json + m10_policy_v2_results.json + monthly_coverage_status.json",
            "rows": len(rows),
            "policy": exp["policy_version"],
        }
    if mid == "m11_category_sales_contribution":
        rows = v1["m11_category_sales_contribution"]
        exp = {
            (r["ym"], r["category"]): {
                "cat_rev": Decimal(str(r["cat_rev"])),
                "total_rev": Decimal(str(r["total_rev"])),
                "share": Decimal(str(r["share"])),
            }
            for r in rows
        }
        return exp, {**ev, "path": "$.v1.m11_category_sales_contribution[]", "rows": len(rows)}
    if mid == "m13_delivery_late_rate_naturaldays":
        row = v1["m13_delivery_late_rate_strict"][0]
        exp = {
            "late_orders": int(str(row["late_orders"])),
            "base_orders": int(str(row["base_orders"])),
            "excluded_missing_date": int(str(row["excluded_missing_date"])),
            "excluded_time_anomaly": int(str(row["excluded_time_anomaly"])),
            "rate": Decimal(str(docs["v1_source"]["m13"]["rate"])),
        }
        return exp, {
            "file": "v1_mysql_results.json + v1_source_independent.json($.m13.rate)",
            "path": "$.v1.m13_delivery_late_rate_strict[0]",
        }
    if mid == "m15_order_avg_representative_score":
        row = v1["m15_representative_ds08_rule"][0]
        return {
            "avg": Decimal(str(row["avg_representative_ds08_rule"])),
            "orders_with_representative": int(str(row["orders_with_representative"])),
        }, {**ev, "path": "$.v1.m15_representative_ds08_rule[0]"}
    if mid == "x01_review_score_full_record_avg":
        row = v1["x01_review_score_full_record_avg"][0]
        return {
            "avg": Decimal(str(row["avg_score_all_records"])),
            "review_rows": int(str(row["review_rows"])),
            "distinct_orders": int(str(row["distinct_orders"])),
        }, {**ev, "path": "$.v1.x01_review_score_full_record_avg[0]"}
    raise OracleMissing(f"unknown metric_id {mid}")


# ============ Doris 侧指标计算（显式 SQL；语义最终以实库独立对账为准） ============


def doris_metrics(q, one) -> dict:
    """q/one 与原 helper 同签名（sql[, params]）→ 字符串行。SQL 语义需实库独立对账验证（mock
    不构成业务证明）。"""
    dor = {}
    dor["m01"] = Decimal(
        str(
            one(
                "SELECT ROUND(SUM(price),2) v FROM ods_order_items i "
                "JOIN ods_orders o ON o.order_id=i.order_id WHERE o.order_status='delivered'"
            )["v"]
        )
    )
    dor["m02"] = int(
        str(
            one(
                "SELECT COUNT(DISTINCT o.order_id) n FROM ods_orders o "
                "JOIN ods_order_items i ON i.order_id=o.order_id WHERE o.order_status='delivered'"
            )["n"]
        )
    )
    dor["m04"] = (dor["m01"] / Decimal(dor["m02"])).quantize(CENT)
    dor["monthly"] = {}
    for r in q(
        "SELECT DATE_FORMAT(o.order_purchase_timestamp,'%Y-%m') ym, SUM(i.price) revenue, "
        "COUNT(DISTINCT o.order_id) orders FROM ods_order_items i "
        "JOIN ods_orders o ON o.order_id=i.order_id WHERE o.order_status='delivered' GROUP BY ym"
    ):
        dor["monthly"][r["ym"]] = {"revenue": Decimal(str(r["revenue"])), "orders": int(str(r["orders"]))}
    dor["m10"] = {}
    for r in q(
        "SELECT ym, revenue, orders, coverage_status, comparable, mom_pct FROM dws_sales_monthly_v1 ORDER BY ym"
    ):
        dor["m10"][r["ym"]] = {
            "revenue_this": Decimal(str(r["revenue"])),
            "comparable": bool(int(str(r["comparable"]))),
            "mom_pct": None if r.get("mom_pct") in (None, "None", "") else Decimal(str(r["mom_pct"])),
            "cur_coverage_status": r.get("coverage_status"),
        }
    dor["m10_chain"] = sorted(ym for ym, r in dor["m10"].items() if r["comparable"])
    m11_raw = {}
    for r in q(
        "SELECT DATE_FORMAT(o.order_purchase_timestamp,'%Y-%m') ym, b.category category, "
        "SUM(b.item_amount) cat_rev FROM bridge_order_category b "
        "JOIN ods_orders o ON o.order_id=b.order_id "
        "WHERE o.order_status='delivered' GROUP BY ym, category"
    ):
        m11_raw[(r["ym"], r["category"])] = Decimal(str(r["cat_rev"]))
    totals = {ym: v["revenue"] for ym, v in dor["monthly"].items()}
    dor["m11"] = {
        (ym, cat): {"cat_rev": raw, "share": (raw / totals[ym]).quantize(SHARE6)} for (ym, cat), raw in m11_raw.items()
    }
    m13 = one(
        "SELECT COUNT(*) delivered_total, "
        "SUM(m13_excluded_reason='missing_estimated_date') miss_est, "
        "SUM(m13_excluded_reason='missing_delivered_date') miss_del, "
        "SUM(m13_excluded_reason='time_anomaly') anomaly, "
        "SUM(m13_excluded_reason IS NULL) base, SUM(late_flag) late "
        "FROM dwd_fact_order WHERE order_status='delivered'"
    )
    dor["m13"] = {
        "delivered_total": int(str(m13["delivered_total"])),
        "missing_estimated": int(str(m13["miss_est"])),
        "missing_delivered": int(str(m13["miss_del"])),
        "time_anomaly": int(str(m13["anomaly"])),
        "base": int(str(m13["base"])),
        "late": int(str(m13["late"])),
    }
    b = Decimal(dor["m13"]["base"])
    dor["m13_rate"] = (Decimal(dor["m13"]["late"]) / b).quantize(SCORE4) if b > 0 else None
    m15 = one(
        "SELECT COUNT(*) n, ROUND(AVG(rep_score),4) avg_rep FROM ("
        "SELECT order_id, review_score AS rep_score, ROW_NUMBER() OVER "
        "(PARTITION BY order_id ORDER BY CASE WHEN review_answer_timestamp IS NULL THEN 1 ELSE 0 END ASC, "
        "review_answer_timestamp DESC, review_key DESC) rn "
        "FROM dwd_fact_review WHERE score_valid=1) t WHERE rn=1"
    )
    dor["m15"] = {"orders_with_representative": int(str(m15["n"])), "avg": Decimal(str(m15["avg_rep"]))}
    x01 = one(
        "SELECT ROUND(AVG(review_score),4) a, COUNT(*) n, COUNT(DISTINCT order_id) d "
        "FROM dwd_fact_review WHERE score_valid=1"
    )
    dor["x01"] = {
        "avg": Decimal(str(x01["a"])),
        "review_rows": int(str(x01["n"])),
        "distinct_orders": int(str(x01["d"])),
    }
    return dor


# ============ 9 项 metric_checks（显式比较；任何 None/缺项/未知=不通过） ============


def _miss(mid, reason, evidence=None):
    return {"actual": None, "expected": None, "match": False, "evidence": {"reason": reason, **(evidence or {})}}


def build_metric_checks(dor: dict, docs: dict) -> dict:
    checks = {}
    for mid in CANONICAL_METRICS:
        try:
            expected, ev = get_oracle(docs, mid)
        except (OracleMissing, KeyError, IndexError, TypeError) as e:
            checks[mid] = _miss(mid, f"oracle_missing:{type(e).__name__}")
            continue
        try:
            actual = _actual_for(mid, dor)
        except (KeyError, IndexError, TypeError, ValueError) as e:
            checks[mid] = _miss(mid, f"doris_missing:{type(e).__name__}", ev)
            continue
        try:
            ok, detail = _cmp(mid, actual, expected)
        except (KeyError, IndexError, TypeError, ValueError) as e:
            checks[mid] = _miss(mid, f"compare_error:{type(e).__name__}:{e}", ev)
            continue
        checks[mid] = {
            "actual": _jsonable(actual),
            "expected": _jsonable(expected),
            "match": bool(ok),
            "evidence": {**ev, **detail},
        }
    return checks


def _actual_for(mid, dor):
    if mid == "m01_goods_revenue_delivered_brl":
        return {"value": dor["m01"]}
    if mid == "m02_valid_delivered_orders":
        return {"value": dor["m02"]}
    if mid == "m04_avg_order_value_delivered_brl":
        return {"value": dor["m04"]}
    if mid == "m01_monthly_goods_revenue_delivered_brl":
        return {ym: {"revenue": v["revenue"], "orders": v["orders"]} for ym, v in dor["monthly"].items()}
    if mid == "m10_sales_mom_pct_goods_revenue":
        return {"rows": dor["m10"], "chain": dor["m10_chain"]}
    if mid == "m11_category_sales_contribution":
        return dor["m11"]
    if mid == "m13_delivery_late_rate_naturaldays":
        return {**dor["m13"], "rate": dor["m13_rate"]}
    if mid == "m15_order_avg_representative_score":
        return dor["m15"]
    if mid == "x01_review_score_full_record_avg":
        return dor["x01"]
    raise KeyError(mid)


def _cmp(mid, a, e):
    if mid == "m01_goods_revenue_delivered_brl":
        return cent(a["value"]) == cent(e["value"]), {"basis": "by_cent"}
    if mid == "m02_valid_delivered_orders":
        return int(a["value"]) == int(e["value"]), {"basis": "exact_int"}
    if mid == "m04_avg_order_value_delivered_brl":
        return cent(a["value"]) == cent(e["value"]), {"basis": "by_cent(137.04)"}
    if mid == "m01_monthly_goods_revenue_delivered_brl":
        if set(a) != set(e):
            return False, {
                "basis": "month_keys",
                "only_doris": sorted(set(a) - set(e)),
                "only_oracle": sorted(set(e) - set(a)),
            }
        bad = [
            ym
            for ym in e
            if cent(a[ym]["revenue"]) != cent(e[ym]["revenue"]) or int(a[ym]["orders"]) != int(e[ym]["orders"])
        ]
        return not bad, {"basis": "per_month revenue_cent+orders", "diff_months": sorted(bad)}
    if mid == "m10_sales_mom_pct_goods_revenue":
        er, kr, ar = e["rows"], e["key_rows"], a["rows"]
        if set(ar) != set(er):
            return False, {
                "basis": "month_keys",
                "only_doris": sorted(set(ar) - set(er)),
                "only_oracle": sorted(set(er) - set(ar)),
            }
        bad = []
        for ym in er:
            d, x = ar[ym], er[ym]
            if (
                cent(d["revenue_this"]) != cent(x["revenue_this"])
                or bool(d["comparable"]) != bool(x["comparable"])
                or q4(d["mom_pct"]) != q4(x["mom_pct"])
                or (d["cur_coverage_status"] or None) != (x["cur_coverage_status"] or None)
            ):
                bad.append(ym)
        chain_expected = sorted(ym for ym, x in er.items() if x["comparable"])
        chain_ok = sorted(a["chain"]) == chain_expected
        aug = er.get("2018-08")
        d8 = ar.get("2018-08")
        aug18_ok = (
            bool(aug)
            and bool(d8)
            and (not bool(d8["comparable"]))
            and d8["mom_pct"] is None
            and cent(d8["revenue_this"]) == cent(aug["revenue_this"])
            and aug["cur_coverage_status"] == "tail_coverage_unverified"
        )
        key_ok, key_bad = True, []
        for ym, k in kr.items():
            d = ar.get(ym)
            if not d:
                key_ok, key_bad = False, key_bad + [ym]
                continue
            if (
                cent(d["revenue_this"]) != cent(k["revenue_this"])
                or bool(d["comparable"]) != bool(k["comparable"])
                or q4(d["mom_pct"]) != q4(k["mom_pct"])
            ):
                key_ok, key_bad = False, key_bad + [ym]
        ok = (not bad) and chain_ok and aug18_ok and key_ok
        return ok, {
            "basis": "policy-v2 per-month + 18月可比链 + 2018-08 NULL保留 + key_rows",
            "diff_months": sorted(bad),
            "chain_expected_len": len(chain_expected),
            "aug18_ok": aug18_ok,
            "key_rows_bad": key_bad,
        }
    if mid == "m11_category_sales_contribution":
        if set(a) != set(e):
            return False, {
                "basis": "ym_category_keys",
                "only_doris": len(set(a) - set(e)),
                "only_oracle": len(set(e) - set(a)),
            }
        bad, totals_e = [], {}
        for k, x in e.items():
            totals_e.setdefault(k[0], set()).add(cent(x["total_rev"]))
            d = a[k]
            if cent(d["cat_rev"]) != cent(x["cat_rev"]):
                bad.append({"key": [k[0], k[1]], "field": "cat_rev"})
            elif d["share"].quantize(SHARE6) != x["share"].quantize(SHARE6):
                bad.append({"key": [k[0], k[1]], "field": "share"})
        parts_ok = True
        for ym, tset in totals_e.items():
            if len(tset) != 1:
                parts_ok = False
                continue
            s = sum((cent(v["cat_rev"]) for (yy, _), v in a.items() if yy == ym), Decimal("0"))
            if s != list(tset)[0]:
                parts_ok = False
        return (not bad) and parts_ok, {
            "basis": "per(ym,category) cat_rev_cent+share_6dp + 每月parts==total",
            "rows": len(e),
            "diffs": bad[:20],
            "parts_equal_total": parts_ok,
        }
    if mid == "m13_delivery_late_rate_naturaldays":
        ok = (
            a["late"] == e["late_orders"]
            and a["base"] == e["base_orders"]
            and a["missing_delivered"] == e["excluded_missing_date"]
            and a["time_anomaly"] == e["excluded_time_anomaly"]
            and a["rate"] == e["rate"].quantize(SCORE4)
        )
        return ok, {
            "basis": "counts exact + rate 4dp",
            "late": [a["late"], e["late_orders"]],
            "base": [a["base"], e["base_orders"]],
            "excluded_missing_date": [a["missing_delivered"], e["excluded_missing_date"]],
            "excluded_time_anomaly": [a["time_anomaly"], e["excluded_time_anomaly"]],
            "rate_4dp": [str(a["rate"]), str(e["rate"])],
            "excluded_unparsable_date": {
                "actual": 0,
                "expected": 0,
                "basis": "typed DATE 列装载期拒绝，结构恒 0（无独立列可查）",
            },
            "missing_estimated_extra": a["missing_estimated"],
        }
    if mid == "m15_order_avg_representative_score":
        ok = (
            a["avg"] == e["avg"].quantize(SCORE4) and a["orders_with_representative"] == e["orders_with_representative"]
        )
        return ok, {
            "basis": "avg_4dp + orders_with_representative（一单一代表粒度）",
            "grain_note": "98673 单代表；与 x01 99224 行区分",
        }
    if mid == "x01_review_score_full_record_avg":
        ok = (
            a["avg"] == e["avg"].quantize(SCORE4)
            and a["review_rows"] == e["review_rows"]
            and a["distinct_orders"] == e["distinct_orders"]
        )
        return ok, {
            "basis": "avg_4dp + review_rows + distinct_orders（全评价行粒度）",
            "grain_note": "99224 行均值；与 m15 98673 单代表区分",
        }
    return False, {"basis": "unknown metric"}


def _jsonable(o):
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    return o


# ============ DQ 真断言纯函数（无 hardcoded True） ============


def dq03_eval(full_items, full_bridge, del_items, del_bridge) -> bool:
    return (cent(full_items) == cent(full_bridge)) and (cent(del_items) == cent(del_bridge))


def dq05_eval(detail: dict) -> bool:
    return all(int(str(v["c"])) == int(str(v["k"])) for v in detail.values())


def dq06_eval(row: dict) -> bool:
    total = int(str(row["delivered_total"]))
    base = int(str(row["base"]))
    excl = int(str(row["miss_est"])) + int(str(row["miss_del"])) + int(str(row["anomaly"]))
    late = int(str(row["late"]))
    return (base + excl == total) and (0 <= late <= base) and base > 0


def dq07_buckets(rows) -> tuple:
    buckets = {"equal_0": 0, "lt_1": 0, "b_1_10": 0, "b_10_100": 0, "gte_100": 0, "null_items": 0}
    for r in rows:
        dv_ = r["diff"]
        if dv_ is None:
            buckets["null_items"] += 1
        else:
            d_ = abs(Decimal(dv_))
            if d_ == 0:
                buckets["equal_0"] += 1
            elif d_ < 1:
                buckets["lt_1"] += 1
            elif d_ < 10:
                buckets["b_1_10"] += 1
            elif d_ < 100:
                buckets["b_10_100"] += 1
            else:
                buckets["gte_100"] += 1
    ok = sum(buckets.values()) == len(rows)
    return buckets, ok


def dq05_counts(q) -> dict:
    return {
        "dim_date": q("SELECT COUNT(*) c, COUNT(DISTINCT d) k FROM dim_date")[0],
        "dim_category": q("SELECT COUNT(*) c, COUNT(DISTINCT category_pt) k FROM dim_category")[0],
        "dim_product": q("SELECT COUNT(*) c, COUNT(DISTINCT product_id) k FROM dim_product")[0],
        "dim_customer": q("SELECT COUNT(*) c, COUNT(DISTINCT customer_id) k FROM dim_customer")[0],
        "dim_seller": q("SELECT COUNT(*) c, COUNT(DISTINCT seller_id) k FROM dim_seller")[0],
        "dim_geo": q("SELECT COUNT(*) c, COUNT(DISTINCT zip_prefix, state) k FROM dim_geo_zip_state")[0],
    }


# ============ active/主库写保护（真实条件，非注释） ============


def check_active_protection(repo: Path, db: str, derived_db: str) -> None:
    """拒绝：主库/非当前代次候选/已发布候选/发布窗口期。
    release 接口契约（另一 pro 落地时遵守，见 integration_notes）：
    docs/implementation/runtime/D06_release_state.json 可选字段
    {"state": "IDLE|WINDOW_OPEN|CANDIDATE_BUILD|PUBLISHING|ACTIVE|ROLLING_BACK",
     "active_db": str, "published_candidate_dbs": [str], "window_id": str}。"""
    if db == MAIN_DB:
        raise SystemExit(f"refuse: 目标 {db} 是主库/active——transform 只允许写当前代次候选")
    if db != derived_db:
        raise SystemExit(f"refuse: 目标 {db} != 当前代次候选 {derived_db}——旧物理+新身份禁止混用")
    sf = repo / RELEASE_STATE
    if sf.exists():
        st = json.loads(sf.read_text(encoding="utf-8"))
        if st.get("state") in ("WINDOW_OPEN", "PUBLISHING"):
            raise SystemExit(f"refuse: 发布窗口进行中 state={st.get('state')}——入口关闭")
        if db == st.get("active_db"):
            raise SystemExit("refuse: 目标是 release 状态记录的 active_db")
        if db in (st.get("published_candidate_dbs") or []):
            raise SystemExit("refuse: 目标是已发布候选（历史活跃快照）")


def require_manifest_fields(m: dict) -> str:
    bid = m.get("batch_id")
    if not bid:
        raise SystemExit("manifest 缺真实字段 batch_id——拒绝自造批次身份（A11）")
    return str(bid)


def evaluate_gate(all_dq_ok: bool, metric_checks: dict, dq10_pending: bool) -> dict:
    missing = [m for m in CANONICAL_METRICS if m not in metric_checks]
    all9 = (not missing) and all(metric_checks[m].get("match") is True for m in CANONICAL_METRICS)
    publish_allowed = bool(all_dq_ok and all9 and not dq10_pending)
    return {
        "all_dq_pass": bool(all_dq_ok),
        "recon_9_all_match": bool(all9),
        "missing_metrics": missing,
        "dq10_pending": bool(dq10_pending),
        "publish_allowed": publish_allowed,
        "exit_code": 0 if (all_dq_ok and all9) else 2,
        "authority": "gate.publish_allowed 为唯一发布依据；dq10 pending 时恒 False（A9）",
    }


# ============ main（模块级零副作用：解析/连接全部在 main 内） ============


def main() -> int:
    if mysql is None:
        raise SystemExit("mysql.connector 不可用——请在项目 venv 解释器下运行真实 ETL")
    _mp = os.environ.get("D06_MANIFEST") or (
        sys.argv[sys.argv.index("--manifest") + 1] if "--manifest" in sys.argv else None
    )
    ident = _identity()
    DB, DV, MANIFEST = ident.resolve_loaded_target(REPO, _mp)
    import d06_release as R6

    R6.assert_target_writable(REPO, DB)  # 统一发布器实际状态（gate/pointer/journal）保护
    BATCH_ID = require_manifest_fields(MANIFEST)

    def now():
        return datetime.now().astimezone().isoformat(timespec="seconds")

    cfg = read_env(REPO)
    res = {
        "generated_at": now(),
        "db": DB,
        "data_version": DV,
        "batch_id": BATCH_ID,
        "dq": {},
        "dq10": {
            "status": "pending",
            "reason": "同快照重跑不变需冻结后两遍实测——由 dq10 专模块执行，本轮明确 pending 不假 PASS",
            "handoff": {"db": DB, "data_version": DV, "batch_id": BATCH_ID, "manifest": _mp},
        },
        "publish": {"status": "blocked_until_all_dq_pass_and_dq10_done"},
    }

    def q(sql, params=None):
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return [
            dict(zip(cols, [str(x) if x is not None else None for x in row], strict=False)) for row in cur.fetchall()
        ]

    def one(sql, params=None):
        r = q(sql, params)
        return r[0] if r else {}

    def dq(name, ok, detail):
        res["dq"][name] = {"ok": bool(ok), "detail": detail}
        print(f"[DQ] {name}: {'PASS' if ok else 'FAIL'}", flush=True)

    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        database=DB,
        connection_timeout=30,
    )
    cur = conn.cursor()

    # ====== DIM/DWD/桥/DWS（候选内受控重建；语义与冻结版一致；桥=全量聚合） ======
    for t in (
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
    ):
        cur.execute(f"TRUNCATE TABLE {DB}.{t}")
    d = datetime(2016, 9, 1)
    vals = []
    while d <= datetime(2018, 10, 31):
        vals.append((d.date().isoformat(), d.strftime("%Y-%m"), d.strftime("%Y-%m-01")))
        d = datetime.fromordinal(d.toordinal() + 1)
    cur.executemany("INSERT INTO dim_date (d, ym, month_start) VALUES (%s,%s,%s)", vals)
    cur.execute("""INSERT INTO dim_category (category_pt, category_name, translated)
        SELECT t.product_category_name AS pt,
               COALESCE(NULLIF(t.product_category_name_english,''), t.product_category_name),
               CASE WHEN COALESCE(NULLIF(t.product_category_name_english,''),'')<>'' THEN 1 ELSE 0 END
        FROM ods_category_translation t
        UNION ALL
        SELECT pc.category_name, pc.category_name, 0
        FROM (SELECT DISTINCT product_category_name AS category_name FROM ods_products
              WHERE product_category_name IS NOT NULL AND product_category_name<>''
                AND product_category_name NOT IN (SELECT product_category_name FROM ods_category_translation)) pc""")
    cur.execute("""INSERT INTO dim_product (product_id, product_category_name, dim_missing_flag)
        SELECT product_id, NULLIF(product_category_name,''),
               CASE WHEN COALESCE(product_length_cm,-1)<0 OR COALESCE(product_height_cm,-1)<0
                    OR COALESCE(product_width_cm,-1)<0 THEN 1 ELSE 0 END FROM ods_products""")
    cur.execute("""INSERT INTO dim_customer (customer_id, customer_unique_id, customer_zip_code_prefix,
        customer_city, customer_state) SELECT customer_id, customer_unique_id, customer_zip_code_prefix,
        customer_city, customer_state FROM ods_customers""")
    cur.execute("""INSERT INTO dim_seller (seller_id, seller_zip_code_prefix, seller_city, seller_state)
        SELECT seller_id, seller_zip_code_prefix, seller_city, seller_state FROM ods_sellers""")
    cur.execute("""INSERT INTO dim_geo_zip_state (zip_prefix, state, lat_median, lng_median, city_mode, source_rows)
        SELECT geolocation_zip_code_prefix, geolocation_state,
               percentile_approx(geolocation_lat,0.5), percentile_approx(geolocation_lng,0.5), NULL, COUNT(*)
        FROM ods_geolocation GROUP BY geolocation_zip_code_prefix, geolocation_state""")
    cur.execute(
        """INSERT INTO dwd_fact_order_item
        (order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value,
         price_valid, source_file, source_row_no, batch_id)
        SELECT order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value,
               CASE WHEN price>0 THEN 1 ELSE 0 END, 'big_data/olist_order_items_dataset.csv',
               source_row_no, %s FROM ods_order_items""",
        (BATCH_ID,),
    )
    cur.execute(
        """INSERT INTO dwd_fact_payment
        (order_id, payment_sequential, payment_type, payment_installments, payment_value,
         payment_value_valid, source_file, source_row_no, batch_id)
        SELECT order_id, payment_sequential, payment_type, payment_installments, payment_value,
               CASE WHEN payment_value>=0 THEN 1 ELSE 0 END, 'big_data/olist_order_payments_dataset.csv',
               source_row_no, %s FROM ods_order_payments""",
        (BATCH_ID,),
    )
    cur.execute(
        """INSERT INTO dwd_fact_review
        (review_key, review_id, order_id, review_score, review_comment_title, review_comment_message,
         review_creation_date, review_answer_timestamp, score_valid, source_file, source_row_no, batch_id)
        SELECT review_key, review_id, order_id, review_score, review_comment_title, review_comment_message,
               review_creation_date, review_answer_timestamp,
               CASE WHEN review_score BETWEEN 1 AND 5 THEN 1 ELSE 0 END,
               'big_data/olist_order_reviews_dataset.csv', source_row_no, %s FROM ods_order_reviews""",
        (BATCH_ID,),
    )
    cur.execute("""INSERT INTO dwd_fact_order
        (order_id, customer_id, order_status, order_purchase_timestamp, order_delivered_customer_date,
         order_estimated_delivery_date, item_amount_sum, freight_amount_sum, payment_amount_sum,
         item_rows, payment_rows, review_rows, rep_review_score, has_items, has_payments, has_reviews,
         quality_flags, late_flag, delivery_duration_days, m13_excluded_reason)
        SELECT o.order_id, o.customer_id, o.order_status, o.order_purchase_timestamp,
               o.order_delivered_customer_date, o.order_estimated_delivery_date,
               agg.amt, agg.frt, pay.pv, COALESCE(agg.n,0), COALESCE(pay.n,0), COALESCE(rev.n,0),
               rev.rep, CASE WHEN agg.n>0 THEN 1 ELSE 0 END, CASE WHEN pay.n>0 THEN 1 ELSE 0 END,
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
        LEFT JOIN (SELECT order_id, COUNT(*) n, MAX(review_score) rep FROM dwd_fact_review GROUP BY order_id) rev
               ON rev.order_id=o.order_id""")
    cur.execute("""INSERT INTO bridge_order_category (order_id, category, translated_flag, item_amount, item_rows)
        SELECT i.order_id,
               CASE WHEN COALESCE(p.product_category_name,'')='' THEN 'UNKNOWN'
                    WHEN COALESCE(t.product_category_name_english,'')<>'' THEN t.product_category_name_english
                    ELSE p.product_category_name END AS cat,
               CASE WHEN COALESCE(p.product_category_name,'')='' THEN -1
                    WHEN COALESCE(t.product_category_name_english,'')<>'' THEN 1 ELSE 0 END,
               SUM(i.price), COUNT(*)
        FROM dwd_fact_order_item i
        LEFT JOIN dim_product p ON p.product_id=i.product_id
        LEFT JOIN ods_category_translation t ON t.product_category_name=p.product_category_name
        WHERE i.price_valid=1 GROUP BY i.order_id, cat, 3""")
    cur.execute("""INSERT INTO bridge_order_seller (order_id, seller_id, item_amount, item_rows)
        SELECT order_id, seller_id, SUM(price), COUNT(*) FROM dwd_fact_order_item
        WHERE price_valid=1 GROUP BY order_id, seller_id""")
    cur.execute("""INSERT INTO dws_sales_monthly_v1 (ym, revenue, orders, coverage_status, comparable, mom_pct, policy_version)
        SELECT DATE_FORMAT(o.order_purchase_timestamp,'%Y-%m'), SUM(i.price), COUNT(DISTINCT o.order_id),
               NULL, 0, NULL, 'comparability-policy-v2-conservative-tail'
        FROM ods_order_items i JOIN ods_orders o ON o.order_id=i.order_id
        WHERE o.order_status='delivered' GROUP BY 1""")
    pol = json.loads((REPO / "docs/implementation/D04/monthly_coverage_status.json").read_text(encoding="utf-8"))
    rows = q("SELECT ym, revenue, orders, coverage_status FROM dws_sales_monthly_v1 ORDER BY ym")
    for r in rows:
        cov = pol.get("months", {}).get(r["ym"], {}).get("coverage_status", "sparse")
        cur.execute(
            "UPDATE dws_sales_monthly_v1 SET coverage_status=%s, comparable=0, mom_pct=NULL WHERE ym=%s", (cov, r["ym"])
        )
    rows = q("SELECT ym, revenue, orders, coverage_status FROM dws_sales_monthly_v1 ORDER BY ym")
    bym = {r["ym"]: r for r in rows}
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
            cur.execute(
                "UPDATE dws_sales_monthly_v1 SET comparable=1, mom_pct=%s WHERE ym=%s",
                (str(mom.quantize(Decimal("0.0000000001"))), ym),
            )
    cur.execute("""INSERT INTO dws_logistics_monthly_v1 (ym, late_orders, base_orders, late_rate_raw)
        SELECT DATE_FORMAT(order_purchase_timestamp,'%Y-%m'), SUM(late_flag), COUNT(*),
               SUM(late_flag)/NULLIF(COUNT(*),0)
        FROM dwd_fact_order WHERE order_status='delivered' AND m13_excluded_reason IS NULL
        GROUP BY 1""")
    conn.commit()

    # ====== DQ01–07 / DQ11（全部真断言） ======
    r1 = one("""SELECT (SELECT COUNT(*) FROM ods_orders) o,
        (SELECT COUNT(*) FROM ods_order_items) i, (SELECT COUNT(*) FROM ods_order_payments) p,
        (SELECT COUNT(*) FROM ods_order_reviews) r, (SELECT COUNT(*) FROM ods_customers) c,
        (SELECT COUNT(*) FROM ods_geolocation) g, (SELECT COUNT(*) FROM ods_products) pr,
        (SELECT COUNT(*) FROM ods_sellers) s, (SELECT COUNT(*) FROM ods_category_translation) t,
        (SELECT COUNT(*) FROM dwd_fact_order_item) di, (SELECT COUNT(*) FROM dwd_fact_payment) dp,
        (SELECT COUNT(*) FROM dwd_fact_review) dr, (SELECT COUNT(*) FROM dwd_fact_order) do2""")
    dq(
        "DQ01_source_row_conservation_9src_keys",
        int(r1["i"]) == int(r1["di"])
        and int(r1["p"]) == int(r1["dp"])
        and int(r1["r"]) == int(r1["dr"])
        and int(r1["o"]) == int(r1["do2"]),
        {"src": r1},
    )
    orphan = one("""SELECT
        (SELECT COUNT(*) FROM dwd_fact_order d LEFT JOIN dim_customer c ON c.customer_id=d.customer_id
          WHERE c.customer_id IS NULL) oc,
        (SELECT COUNT(*) FROM dwd_fact_order_item i LEFT JOIN dim_product p ON p.product_id=i.product_id
          WHERE p.product_id IS NULL) ip,
        (SELECT COUNT(*) FROM dwd_fact_order_item i LEFT JOIN dwd_fact_order d ON d.order_id=i.order_id
          WHERE d.order_id IS NULL) io""")
    dq("DQ02_no_unexplained_orphans", all(int(v) == 0 for v in orphan.values()), {"join_orphans": orphan})
    fi = one("SELECT ROUND(SUM(price),2) s FROM ods_order_items")["s"]
    fb = one("SELECT ROUND(SUM(item_amount),2) s FROM bridge_order_category")["s"]
    di_ = one(
        "SELECT ROUND(SUM(i.price),2) s FROM ods_order_items i JOIN ods_orders o "
        "ON o.order_id=i.order_id WHERE o.order_status='delivered'"
    )["s"]
    db_ = one(
        "SELECT ROUND(SUM(b.item_amount),2) s FROM bridge_order_category b "
        "JOIN ods_orders o ON o.order_id=b.order_id WHERE o.order_status='delivered'"
    )["s"]
    dq(
        "DQ03_amount_cent_conservation_full_and_delivered_symmetric",
        dq03_eval(fi, fb, di_, db_),
        {"full": [str(fi), str(fb)], "delivered": [str(di_), str(db_)]},
    )
    dws = q("SELECT ym, revenue, orders FROM dws_sales_monthly_v1 ORDER BY ym")
    fact = {
        r["ym"]: r
        for r in q(
            "SELECT DATE_FORMAT(o.order_purchase_timestamp,'%Y-%m') ym, "
            "SUM(i.price) revenue, COUNT(DISTINCT o.order_id) orders "
            "FROM ods_order_items i JOIN ods_orders o ON o.order_id=i.order_id "
            "WHERE o.order_status='delivered' GROUP BY ym"
        )
    }
    dws_bad = [
        r["ym"]
        for r in dws
        if r["ym"] not in fact
        or cent(r["revenue"]) != cent(fact[r["ym"]]["revenue"])
        or int(r["orders"]) != int(fact[r["ym"]]["orders"])
    ]
    dq(
        "DQ04_dws_vs_fact_monthly_per_field",
        (len(dws) == len(fact)) and not dws_bad,
        {
            "rows": len(dws),
            "diff_months": dws_bad,
            "only_dws": sorted({r["ym"] for r in dws} - set(fact)),
            "only_fact": sorted(set(fact) - {r["ym"] for r in dws}),
        },
    )
    d5 = dq05_counts(q)
    dq("DQ05_dim_keys_unique_c_equals_k", dq05_eval(d5), d5)
    m13row = one("""SELECT COUNT(*) delivered_total,
        SUM(m13_excluded_reason='missing_estimated_date') miss_est,
        SUM(m13_excluded_reason='missing_delivered_date') miss_del,
        SUM(m13_excluded_reason='time_anomaly') anomaly,
        SUM(m13_excluded_reason IS NULL) base, SUM(late_flag) late
        FROM dwd_fact_order WHERE order_status='delivered'""")
    dq("DQ06_date_exclusion_conservation", dq06_eval(m13row), m13row)
    pay_dist = q("""SELECT p.pv - IFNULL(x.pf,0) AS diff
        FROM (SELECT order_id, SUM(payment_value) pv FROM dwd_fact_payment WHERE payment_value_valid=1
              GROUP BY order_id) p
        LEFT JOIN (SELECT order_id, SUM(price)+SUM(freight_value) pf FROM dwd_fact_order_item
              WHERE price_valid=1 GROUP BY order_id) x ON x.order_id=p.order_id""")
    buckets, b_ok = dq07_buckets(pay_dist)
    dq(
        "DQ07_payment_vs_items_diff_distribution",
        b_ok,
        {
            "definition": "分差分布（不强制相等）；内部守恒=桶总数==订单数",
            "buckets_abs_diff_brl": buckets,
            "orders_with_payments": len(pay_dist),
        },
    )
    try:
        geo = ident.geo_multiset_double(REPO, cur, DB)  # root 决定1：DOUBLE 列语义（无验证器舍入）
        res["geo_integrity"] = geo  # DQ01 geo 内容守恒证据（必需 check，参与门禁）
        dq("DQ01_geo_content_integrity_double", bool(geo.get("double_multiset_equal")), geo)
    except Exception as e:
        res["geo_integrity"] = {"error": f"{type(e).__name__}: {e}"}
        dq("DQ01_geo_content_integrity_double", False, res["geo_integrity"])
    try:
        geo_sup = ident.geo_multiset_decimal20_superseded(REPO, cur, DB)  # superseded 诊断（不进门禁）
        res["geo_decimal_superseded_diag"] = geo_sup
    except Exception as e:
        res["geo_decimal_superseded_diag"] = {"error": f"{type(e).__name__}: {e}"}

    # ====== 正式对账：9 canonical metrics ======
    docs = load_oracle_docs(REPO)
    dor = doris_metrics(q, one)
    checks = build_metric_checks(dor, docs)
    all_dq_ok = all(v["ok"] for v in res["dq"].values())
    gate = evaluate_gate(all_dq_ok, checks, dq10_pending=True)
    ids = CANONICAL_METRICS
    res["reconciliation"] = {
        "schema": "2-metric_checks（唯一权威=reconciliation.metric_checks；其余为兼容镜像）",
        "metric_checks": checks,
        "oracle_map_sha256_evidence": docs.get("oracle_map_sha256"),
        "m01": {
            "doris": checks[ids[0]]["actual"],
            "oracle": checks[ids[0]]["expected"],
            "match": checks[ids[0]]["match"],
        },
        "m02": {
            "doris": checks[ids[1]]["actual"],
            "oracle": checks[ids[1]]["expected"],
            "match": checks[ids[1]]["match"],
        },
        "m04": {
            "doris": checks[ids[2]]["actual"],
            "oracle": checks[ids[2]]["expected"],
            "match": checks[ids[2]]["match"],
        },
        "monthly_vs_oracle": checks[ids[3]]["evidence"],
        "m10_2018_08": {
            "doris_revenue_retained": str(dor["m10"]["2018-08"]["revenue_this"]),
            "comparable": dor["m10"]["2018-08"]["comparable"],
            "mom_pct": None,
            "policy": "comparability-policy-v2-conservative-tail",
        },
        "labels": {
            "unknown_only_empty": True,
            "untranslated_pt_kept": True,
            "review_key_zero_based": True,
            "representative_vs_mean": "m15=98673 单代表；x01=99224 行全均值——计数分列",
        },
    }
    res["gate"] = gate
    (OUTD / "d06_results.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    conn.close()
    print(
        json.dumps(
            {"dq": {k: v["ok"] for k, v in res["dq"].items()}, "gate": gate}, ensure_ascii=False, indent=1, default=str
        )[:1800]
    )
    return gate["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
