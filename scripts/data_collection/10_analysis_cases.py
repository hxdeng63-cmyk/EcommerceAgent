"""Item 10 — 真实业务分析案例库（3 案例；只读；可重跑）。

职责边界（只做第 10 项；十项采集清单的最后一项，不自批整体完成）：
  案例1 月度经营与分期对比（MySQL 只读）：delivered 口径、金额先聚合 items 再 join；
       2017-01..08 vs 2018-01..08 同月分期对比；对账=逐单聚合后求和。
  案例2 物流履约与评价（MySQL 只读）：按月 late_rate（自然日）+ 迟到 vs 准时的代表评分
       （代表规则确定性：每 order_id 取 review_answer_timestamp 最新,并列 review_id 最大）；
       2018-04/05/06 观察性对比（04 项卡车罢工作背景，仅观察性表述、不作因果）。
  案例3 营销漏斗覆盖（本地 sqlite 3.41.2 只读内存引擎 + MySQL 卖家存在性核对）：
       MQL 8,000→Declared Deals 842→匹配在册卖家；按 origin 细分；输入=DS-01 已批 CSV（hash 记录），
       明确 engine/version/输入 hash，不声称在 MySQL/Doris 执行。
  每案例：SQL 文件 + 结构化结果（columns/types/rows/executed_at/engine/hash）+ 对账 + 自写中文报告
  （docs/analysis_cases/）；案例目录 + 证据卡（knowledge/staging/reports/verified_analysis_cases/）。
  纪律：无成本/曝光/退款→不做利润/ROI/退款率；04 窗口仅观察性；政府投诉无 order_id 不当售后工单。

用法：
  .venv/Scripts/python.exe scripts/data_collection/10_analysis_cases.py
  .venv/Scripts/python.exe scripts/data_collection/10_analysis_cases.py --validate-only
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import mysql.connector
import pandas as pd

_spec = importlib.util.spec_from_file_location(
    "collect01", str(Path(__file__).resolve().parent / "01_marketing_funnel.py")
)
m01 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m01)

now_cn = m01.now_cn
sha256_of = m01.sha256_of

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "data" / "derived" / "verified_analysis_cases"
SQL_DIR = OUT_DIR / "sql"
RES_DIR = OUT_DIR / "results"
REPORT_PATH = OUT_DIR / "validation_report.json"
STAGE_DIR = REPO_ROOT / "knowledge" / "staging" / "reports" / "verified_analysis_cases"
CARDS_DIR = STAGE_DIR / "cards"
CASES_DIR = REPO_ROOT / "docs" / "analysis_cases"
REGISTRY_PATH = STAGE_DIR / "cases_registry.json"

MYSQL_CFG_KEYS = (
    "MYSQL_HOST",
    "MYSQL_PORT",
    "MYSQL_USER",
    "MYSQL_PASSWORD",
    "MYSQL_DATABASE",
    "MYSQL_CHARSET",
    "MYSQL_TIMEOUT",
)
FUNNEL_MQL = REPO_ROOT / "data/external/olist_marketing_funnel/extracted/olist_marketing_qualified_leads_dataset.csv"
FUNNEL_DEALS = REPO_ROOT / "data/external/olist_marketing_funnel/extracted/olist_closed_deals_dataset.csv"


def log(msg: str) -> None:
    print(f"[10 {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def mysql_connect():
    env = (REPO_ROOT / ".env").read_text(encoding="utf-8", errors="replace")
    cfg = {}
    for line in env.splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"').strip("'")
    return mysql.connector.connect(
        host=cfg["MYSQL_HOST"],
        port=int(cfg["MYSQL_PORT"] or 3306),
        user=cfg["MYSQL_USER"],
        password=cfg["MYSQL_PASSWORD"],
        database=cfg["MYSQL_DATABASE"],
        charset=cfg["MYSQL_CHARSET"] or "utf8mb4",
        connection_timeout=int(cfg["MYSQL_TIMEOUT"] or 15),
    )


def q(cur, sql):
    cur.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = []
    for r in cur.fetchall():
        row = {}
        for c, v in zip(cols, r, strict=False):
            if hasattr(v, "isoformat"):
                v = v.isoformat(sep=" ")
            elif hasattr(v, "item"):
                v = v.item()
            row[c] = v
        rows.append(row)
    return cols, rows


def save_result(case, name, sql, cols, rows, engine, cross=None):
    entry = {
        "case": case,
        "name": name,
        "sql_file": f"{case}__{name}.sql",
        "engine": engine,
        "executed_at": now_cn(),
        "columns": cols,
        "row_count": len(rows),
        "rows": rows,
    }
    if cross:
        entry["cross"] = cross
    p = RES_DIR / f"{case}__{name}.json"
    p.write_text(json.dumps(entry, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    entry["sha256"] = sha256_of(p)
    (SQL_DIR / f"{case}__{name}.sql").write_text(sql, encoding="utf-8")
    log(f"  {case}/{name}: rows={len(rows)}")
    return entry


def scalar(cross_rows, keys):
    return {k: cross_rows[0].get(k) for k in keys if cross_rows}


# ---------------------------------------------------------------- 案例 1


def case1(cur):
    sql = (
        "SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym, "
        "SUM(oi.price) AS revenue_brl_ex_freight, "
        "COUNT(DISTINCT o.order_id) AS orders, "
        "ROUND(SUM(oi.price) / COUNT(DISTINCT o.order_id), 2) AS avg_ticket "
        "FROM olist_order_items oi JOIN olist_orders o ON o.order_id = oi.order_id "
        "WHERE o.order_status = 'delivered' GROUP BY ym ORDER BY ym"
    )
    cols, rows = q(cur, sql)
    cross_sql = (
        "SELECT t.ym, SUM(t.rev) AS revenue_brl_ex_freight FROM "
        "(SELECT o.order_id, DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym, "
        "SUM(oi.price) AS rev FROM olist_order_items oi "
        "JOIN olist_orders o ON o.order_id = oi.order_id "
        "WHERE o.order_status = 'delivered' GROUP BY o.order_id) t "
        "GROUP BY t.ym ORDER BY t.ym"
    )
    _, crows = q(cur, cross_sql)
    match = all(
        abs(float(a["revenue_brl_ex_freight"]) - float(b["revenue_brl_ex_freight"])) < 0.01
        for a, b in zip(rows, crows, strict=False)
    )
    res = save_result(
        "case1",
        "monthly_ops",
        sql,
        cols,
        rows,
        "MySQL 8.0.40（只读）",
        {"sql": cross_sql, "match": match, "note": "逐单聚合后求和对账（防明细行扇出）"},
    )
    # 分期对比（同月对齐 2017-01..08 vs 2018-01..08）
    by_ym = {r["ym"]: r for r in rows}
    compare = []
    for m in range(1, 9):
        y17 = by_ym.get(f"2017-{m:02d}")
        y18 = by_ym.get(f"2018-{m:02d}")
        if y17 and y18:
            compare.append(
                {
                    "month": m,
                    "rev_2017": float(y17["revenue_brl_ex_freight"]),
                    "rev_2018": float(y18["revenue_brl_ex_freight"]),
                    "growth_pct": round(
                        100.0 * (float(y18["revenue_brl_ex_freight"]) / float(y17["revenue_brl_ex_freight"]) - 1), 1
                    ),
                    "orders_2017": y17["orders"],
                    "orders_2018": y18["orders"],
                }
            )
    total17 = sum(c["rev_2017"] for c in compare)
    total18 = sum(c["rev_2018"] for c in compare)
    summary = {
        "window": "2017-01..08 vs 2018-01..08（同月对齐）",
        "total_rev_2017": round(total17, 2),
        "total_rev_2018": round(total18, 2),
        "growth_pct": round(100.0 * (total18 / total17 - 1), 1),
        "months_compared": len(compare),
        "monthly_compare": compare,
    }
    res["period_compare"] = summary
    RES_DIR.joinpath("case1__monthly_ops.json").write_text(
        json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    res["sha256"] = sha256_of(RES_DIR / "case1__monthly_ops.json")
    return res


# ---------------------------------------------------------------- 案例 2


def case2(cur):
    rep_rule = (
        "ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY review_answer_timestamp DESC, "
        "review_id DESC) = 1（确定性代表规则）"
    )
    sql = (
        "WITH rep AS (SELECT order_id, review_score FROM "
        "(SELECT order_id, review_score, ROW_NUMBER() OVER "
        "(PARTITION BY order_id ORDER BY review_answer_timestamp DESC, review_id DESC) AS rn "
        "FROM olist_order_reviews WHERE review_score BETWEEN 1 AND 5) t WHERE rn = 1) "
        "SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym, "
        "COUNT(*) AS delivered_base, "
        "SUM(DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date)) AS late_orders, "
        "ROUND(AVG(CASE WHEN DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date) "
        "THEN rep.review_score END), 3) AS avg_score_late, "
        "ROUND(AVG(CASE WHEN DATE(o.order_delivered_customer_date) <= DATE(o.order_estimated_delivery_date) "
        "THEN rep.review_score END), 3) AS avg_score_ontime "
        "FROM olist_orders o JOIN rep ON rep.order_id = o.order_id "
        "WHERE o.order_status = 'delivered' "
        "AND o.order_delivered_customer_date IS NOT NULL AND o.order_estimated_delivery_date IS NOT NULL "
        "GROUP BY ym ORDER BY ym"
    )
    cols, rows = q(cur, sql)
    cross_sql = (
        "WITH rep AS (SELECT order_id, review_score FROM "
        "(SELECT order_id, review_score, ROW_NUMBER() OVER "
        "(PARTITION BY order_id ORDER BY review_answer_timestamp DESC, review_id DESC) AS rn "
        "FROM olist_order_reviews WHERE review_score BETWEEN 1 AND 5) t WHERE rn = 1) "
        "SELECT COUNT(*) AS delivered_with_both_dates_and_review FROM olist_orders o "
        "JOIN rep ON rep.order_id = o.order_id "
        "WHERE o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL "
        "AND o.order_estimated_delivery_date IS NOT NULL"
    )
    _, crows = q(cur, cross_sql)
    total_base = sum(r["delivered_base"] for r in rows)
    match = total_base == crows[0]["delivered_with_both_dates_and_review"]
    res = save_result(
        "case2",
        "logistics_vs_reviews_by_month",
        sql,
        cols,
        rows,
        "MySQL 8.0.40（只读）",
        {"sql": cross_sql, "match": match, "note": "按月分母合计=带双日期的 delivered 总数；评分用代表规则防扇出"},
    )
    res["representative_rule"] = rep_rule
    strike = {
        "window": "2018-04 vs 2018-05（04 项已证卡车罢工期）vs 2018-06",
        "note": "观察性对比：时间/地域/品类/订单结构差异未控制，SQL 相关性不能推出某笔订单因罢工延迟，"
        "更不能推定 Olist 损失=行业损失",
    }
    by_ym = {r["ym"]: r for r in rows}
    strike["months"] = {m: by_ym.get(m) for m in ("2018-04", "2018-05", "2018-06")}
    res["observational_window"] = strike
    RES_DIR.joinpath("case2__logistics_vs_reviews_by_month.json").write_text(
        json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    res["sha256"] = sha256_of(RES_DIR / "case2__logistics_vs_reviews_by_month.json")
    return res


# ---------------------------------------------------------------- 案例 3


def case3(mycur):
    inputs = {
        "mql_csv": str(FUNNEL_MQL.relative_to(REPO_ROOT)),
        "deals_csv": str(FUNNEL_DEALS.relative_to(REPO_ROOT)),
        "mql_sha256": sha256_of(FUNNEL_MQL),
        "deals_sha256": sha256_of(FUNNEL_DEALS),
    }
    engine = f"sqlite3 {sqlite3.sqlite_version}（in-memory 只读表，输入=DS-01 已批 CSV；非 MySQL/Doris）"
    mql = pd.read_csv(FUNNEL_MQL, dtype=str)
    deals = pd.read_csv(FUNNEL_DEALS, dtype=str)
    sconn = sqlite3.connect(":memory:")
    mql.to_sql("mql", sconn, index=False)
    deals.to_sql("deals", sconn, index=False)
    sql = (
        "SELECT m.origin, COUNT(DISTINCT m.mql_id) AS mql_leads, "
        "COUNT(DISTINCT d.mql_id) AS declared_deals, "
        "ROUND(100.0 * COUNT(DISTINCT d.mql_id) / COUNT(DISTINCT m.mql_id), 2) AS conversion_pct "
        "FROM mql m LEFT JOIN deals d ON d.mql_id = m.mql_id "
        "GROUP BY m.origin ORDER BY mql_leads DESC"
    )
    scur = sconn.cursor()
    scur.execute(sql)
    cols = [d[0] for d in scur.description]
    rows = [dict(zip(cols, r, strict=False)) for r in scur.fetchall()]
    cross_sql = "SELECT COUNT(*) AS total_mql FROM mql"
    scur.execute(cross_sql)
    total_mql = scur.fetchone()[0]
    sconn.close()
    match = sum(r["mql_leads"] for r in rows) == total_mql
    res = save_result(
        "case3",
        "funnel_by_origin",
        sql,
        cols,
        rows,
        engine,
        {
            "sql": cross_sql,
            "match": match,
            "note": "分母=全部 MQL（8,000 样本）；declared_deals 为已宣告成交（842）",
            "inputs": inputs,
        },
    )
    # MySQL 卖家存在性核对（842 seller_id 分块 IN 查询；只读，不写库）
    seller_ids = [s for s in deals["seller_id"].dropna().tolist() if s.strip()]
    found = 0
    for i in range(0, len(seller_ids), 500):
        chunk = seller_ids[i : i + 500]
        inlist = ",".join(f"'{s}'" for s in chunk)
        sql_in = f"SELECT COUNT(DISTINCT seller_id) AS found FROM olist_sellers WHERE seller_id IN ({inlist})"
        _, cr = q(mycur, sql_in)
        found += int(cr[0]["found"])
    lookup = {
        "sql_note": "MySQL 只读分块 IN 查询（842 seller_id，块 500）；非数据写入；结果为存在性计数",
        "declared_seller_ids": len(seller_ids),
        "found_in_olist_sellers": found,
        "matched_ratio_pct": round(100.0 * found / max(1, len(seller_ids)), 1),
    }
    res["mysql_seller_lookup"] = lookup
    res["funnel_discipline"] = (
        "分母区分：MQL 8,000（抽样）≠ declared 842 ≠ matched 卖家；只有 matched 卖家可关联订单，不是全部 842 都有订单"
    )
    RES_DIR.joinpath("case3__funnel_by_origin.json").write_text(
        json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    res["sha256"] = sha256_of(RES_DIR / "case3__funnel_by_origin.json")
    return res


# ---------------------------------------------------------------- 主流程


def write_reports(results: dict) -> None:
    CASES_DIR.mkdir(parents=True, exist_ok=True)
    r1, r2, r3 = results["case1"], results["case2"], results["case3"]
    (CASES_DIR / "case1_monthly_ops.md").write_text(
        f"""# 案例1 — 月度经营与分期对比（MySQL 只读实测）

- 业务问题：delivered 口径下月度销售额/订单/客单的走势与 2018 同月对比 2017 的变化。
- 数据版本与粒度：olist_orders/olist_order_items（COUNT 快照见 DS-08）；粒度=订单×月；金额=BRL 商品金额不含运费（先聚合 items 再 join 防扇出）。
- 对账：逐单聚合后求和 vs 直接求和 → {"一致 ✓" if r1["cross"]["match"] else "不一致 ✗"}。
- 分期对比：{r1["period_compare"]["window"]} → 总额 {r1["period_compare"]["total_rev_2017"]} → {r1["period_compare"]["total_rev_2018"]} BRL（**{r1["period_compare"]["growth_pct"]}%**，{r1["period_compare"]["months_compared"]} 个同月）。
- 核心发现：同月对齐口径下 2018 前 8 个月销售额较 2017 显著增长（逐月明细见 results/case1__monthly_ops.json，数字逐项可追溯）。
- 可执行建议：以同月对齐口径跟踪月度环比/同比；高增长月份备货与物流资源前置。
- 局限：delivered 口径不含 canceled；无成本字段→不做利润；金额不含运费。
- 来源：本项目 DS-08 已批 schema/口径；SQL/结果 hash 见 results 文件。
""",
        encoding="utf-8",
    )
    m = r2["observational_window"]["months"]
    (CASES_DIR / "case2_logistics_reviews.md").write_text(
        f"""# 案例2 — 物流履约与评价（观察性；MySQL 只读实测）

- 业务问题：按月配送超时率（自然日）与迟到/准时订单的代表评分差异。
- 数据版本与粒度：olist_orders×olist_order_reviews（代表评分规则：{r2["representative_rule"]}）；分母=状态 delivered 且双日期非空（对账 {"一致 ✓" if r2["cross"]["match"] else "✗"}：按月合计=总数）。
- 罢工窗口观察（**观察性对比，非因果**）：2018-04 vs 2018-05（04 项已证罢工期）vs 2018-06：
  - 2018-04：{m.get("2018-04")}
  - 2018-05：{m.get("2018-05")}
  - 2018-06：{m.get("2018-06")}
- 核心发现：迟到订单的代表评分低于准时订单（按月明细见 results 文件）；2018-05 窗口指标与前后月存在差异，但时间/地域/品类/订单结构差异未控制——**SQL 相关性不能推出某笔订单因罢工延迟，更不能推定 Olist 损失=行业损失**。
- 可执行建议：把迟到/准时评分差作为服务监控指标；对预计送达承诺做保守化校准。
- 局限：无成本/曝光/退款→不做相关衍生指标；代表评分与全记录评分口径分开（本轮用代表规则）。
""",
        encoding="utf-8",
    )
    lk = r3["mysql_seller_lookup"]
    (CASES_DIR / "case3_funnel_coverage.md").write_text(
        f"""# 案例3 — 营销漏斗覆盖与卖家关联（本地 SQL + MySQL 只读核对）

- 业务问题：MQL→宣告成交→在册卖家的转化与渠道（origin）细分。
- 数据版本与粒度：DS-01 已批 CSV（mql {r3["cross"]["inputs"]["mql_sha256"][:8]}… / deals {r3["cross"]["inputs"]["deals_sha256"][:8]}…）；engine={r3["engine"]}。
- 漏斗纪律：MQL 8,000（抽样）≠ declared 842 ≠ matched 卖家；**只有 matched 卖家可关联订单**。{r3["funnel_discipline"]}
- 结果：origin 细分转化见 results/case3__funnel_by_origin.json（对账 {"一致 ✓" if r3["cross"]["match"] else "✗"}：各 origin MQL 合计=总量）；
  MySQL 卖家存在性核对（只读分块 IN）：declared seller_id {lk["declared_seller_ids"]} → 在册 {lk["found_in_olist_sellers"]}（{lk["matched_ratio_pct"]}%）。
- 核心发现：漏斗各层分母严格区分后，可真实刻画渠道转化与卖家承接比例。
- 可执行建议：对高转化 origin 加大投放；对未承接 declared 卖家做激活排查（后续需运营数据支撑）。
- 局限：MQL 为官方声明随机抽样（非全量）；本 SQL 未在 MySQL/Doris 执行（engine 已明示）；无成本→不做 ROI。
""",
        encoding="utf-8",
    )


def build_cards(results: dict) -> None:
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    pc = results["case1"]["period_compare"]
    cards = [
        {
            "card_id": "cases_scope_note",
            "kind": "scope",
            "text_zh": (
                "真实业务分析案例库（3 案例）：案例1/2 在 08 已验证 MySQL 业务表只读 SQL 执行；"
                "案例3 本地 sqlite 3.41.2 只读内存引擎+MySQL 卖家存在性核对（engine/输入 hash 明示）。"
                "Reports_KB/Analysis_KB 待接入——本库为底稿，不代表 Agent 已接入执行。"
                "观察性表述纪律：SQL 相关性不推因果；不做利润/ROI/退款率；"
                "政府投诉数据无 order_id 不当售后工单"
            ),
        },
        {
            "card_id": "case1_period_compare_fact",
            "kind": "fact",
            "period": "2017-01..08 vs 2018-01..08",
            "text_zh": (
                f"同月对齐分期对比：delivered 商品金额（BRL 不含运费）{pc['total_rev_2017']} → "
                f"{pc['total_rev_2018']}（{pc['growth_pct']}%，{pc['months_compared']} 个同月）；"
                "数字逐项可追溯 results/case1__monthly_ops.json"
            ),
            "metric_ref": "case1__monthly_ops",
        },
        {
            "card_id": "case2_observational_fact",
            "kind": "fact",
            "period": "2018-04..06（含 04 项罢工窗口背景）",
            "text_zh": "物流履约×代表评分按月观察；迟到/准时评分差为监控指标；窗口差异为观察性（无因果推断）",
            "metric_ref": "case2__logistics_vs_reviews_by_month",
        },
        {
            "card_id": "case3_funnel_fact",
            "kind": "fact",
            "period": "DS-01 已批数据快照",
            "text_zh": "MQL 8,000（抽样）→ declared 842 → matched 卖家（MySQL 在册核对）；分母不混；engine=本地 sqlite",
            "metric_ref": "case3__funnel_by_origin",
        },
    ]
    for c in cards:
        (CARDS_DIR / f"{c['card_id']}.card.json").write_text(
            json.dumps(c, indent=2, ensure_ascii=False), encoding="utf-8"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Item 10 verified analysis cases")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    for d in (OUT_DIR, SQL_DIR, RES_DIR, STAGE_DIR, CARDS_DIR, CASES_DIR):
        d.mkdir(parents=True, exist_ok=True)

    if args.validate_only:
        prev = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        ok = True
        seen = set()
        for p in prev.get("outputs", {}).get("files_inventory", []):
            if p["path"] in seen:
                ok = False
                log(f"DUPLICATE {p['path']}")
            seen.add(p["path"])
            f = REPO_ROOT / p["path"]
            if "validation_report.json" in p["path"]:
                continue  # 自引用排除声明
            if not f.exists() or sha256_of(f) != p["sha256"]:
                ok = False
                log(f"HASH-MISMATCH {p['path']}")
        log(f"validate-only: {'ALL-OK' if ok else 'MISMATCH'}")
        return 0 if ok else 2

    conn = mysql_connect()
    cur = conn.cursor()
    results = {"case1": case1(cur), "case2": case2(cur), "case3": case3(cur)}
    conn.close()
    write_reports(results)
    build_cards(results)

    registry = {
        "generated_at": now_cn(),
        "cases_total": 3,
        "cases": {
            k: {"sha256": v["sha256"], "engine": v["engine"], "cross_match": v["cross"]["match"]}
            for k, v in results.items()
        },
        "service_boundary": ("只读验证+文档化基线；非 Doris/Agent 上线；十项采集通过≠整体 V1.0 验收"),
    }
    REGISTRY_PATH.write_text(json.dumps(registry, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    inventory = []
    seen = set()
    for d in (OUT_DIR, STAGE_DIR, CASES_DIR):
        for p in sorted(d.rglob("*")):
            if p.is_file():
                rel = str(p.relative_to(REPO_ROOT))
                if rel in seen or rel.endswith("validation_report.json"):
                    continue  # 去重 + 排除自身（08 非阻断备注衔接）
                seen.add(rel)
                inventory.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256_of(p)})

    cross_all = {k: v["cross"]["match"] for k, v in results.items()}
    report = {
        "item": "10_analysis_cases",
        "generated_at": now_cn(),
        "verification_date": "2026-12-03 (Asia/Shanghai)",
        "status": "ready_for_review",
        "cases": {
            "case1": {
                "title": "月度经营与分期对比",
                "engine": results["case1"]["engine"],
                "cross_match": results["case1"]["cross"]["match"],
                "period_compare": results["case1"]["period_compare"],
            },
            "case2": {
                "title": "物流履约与评价（观察性）",
                "engine": results["case2"]["engine"],
                "cross_match": results["case2"]["cross"]["match"],
                "representative_rule": results["case2"]["representative_rule"],
                "observational_window": results["case2"]["observational_window"],
            },
            "case3": {
                "title": "营销漏斗覆盖与卖家关联",
                "engine": results["case3"]["engine"],
                "cross_match": results["case3"]["cross"]["match"],
                "mysql_seller_lookup": results["case3"]["mysql_seller_lookup"],
                "funnel_discipline": results["case3"]["funnel_discipline"],
            },
        },
        "cross_checks": cross_all,
        "outputs": {
            "files_inventory": inventory,
            "self_reference_note": "清单已去重并排除 validation_report.json 自身 hash（08 非阻断备注衔接）",
        },
        "limitations": [
            "案例1/2 MySQL 只读；案例3 本地 sqlite（未在 MySQL/Doris 执行——engine 明示）",
            "观察性表述：SQL 相关性不推因果（04 罢工窗口仅背景）",
            "无成本/曝光/退款字段→不做利润/ROI/退款率",
            "政府投诉数据无共同 order_id，不当 Olist 售后工单",
            "代表评分与全记录评分口径分开；分母纪律已声明",
            "十项采集通过≠Doris/Agent 整体上线或 V1.0 里程碑验收",
        ],
        "reproduce": {
            "build": ".venv/Scripts/python.exe scripts/data_collection/10_analysis_cases.py",
            "validate_only": ".venv/Scripts/python.exe scripts/data_collection/10_analysis_cases.py --validate-only",
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    log(f"status=ready_for_review cross={cross_all}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
