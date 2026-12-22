"""Item 08 — MySQL 临时验证 Schema 与核心指标文档化（只读；可重跑）。

职责边界（只做第 08 项；用户已确认「先记录现有 MySQL 临时验证结果，标注 Doris 待实施」）：
  1. 只读连接既有本机 MySQL（凭据仅运行时读 .env，绝不打印/落盘）；验证 server 版本/时间/库名。
  2. 表分类：业务表 vs 临时/备份表（正则排除），geolocation 未建如实记缺（不把 CSV 当表存在）。
  3. 逐业务表：information_schema 列（类型/null/default/key/字符集）、索引、SHOW CREATE TABLE 导出、
     精确 COUNT(*)（不用 table_rows 估算）、实际声明的外键与关系推断分开。
  4. 核心指标 ≥6（只读 SQL 执行 + 独立对账查询）：
     交付订单数 / 商品金额 BRL 不含运费（先聚合 items）/ 客单价 / 月度销售 / 配送超时率（自然日）/
     代表订单评分（确定性规则：每 order_id 取 review_answer_timestamp 最新，并列取 review_id 最大）
     与全记录评分（两种粒度分列）。
  5. 产物：data/derived/mysql_schema_metrics/（DDL/列字典/计数/查询结果+hash）；
     docs/data_sources/generated/mysql_schema_metrics/（机器可读指标注册表 + 人读文档）。
     设计目标（Doris ODS/DWD/DIM/DWS/ADS）仅作为待实施目标列出，不冒充实库。
  6. --validate-only：离线核对已存产物 hash 与注册表一致性。

用法：
  .venv/Scripts/python.exe scripts/data_collection/08_schema_metrics.py
  .venv/Scripts/python.exe scripts/data_collection/08_schema_metrics.py --validate-only
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import mysql.connector

_spec = importlib.util.spec_from_file_location(
    "collect01", str(Path(__file__).resolve().parent / "01_marketing_funnel.py")
)
m01 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m01)

now_cn = m01.now_cn
sha256_of = m01.sha256_of

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "data" / "derived" / "mysql_schema_metrics"
DDL_DIR = OUT_DIR / "ddl"
QR_DIR = OUT_DIR / "query_results"
REPORT_PATH = OUT_DIR / "validation_report.json"
GEN_DIR = REPO_ROOT / "docs" / "data_sources" / "generated" / "mysql_schema_metrics"
REGISTRY_PATH = GEN_DIR / "metrics_registry.json"
DOC_PATH = GEN_DIR / "metrics_doc.md"

# 业务实体白名单（表名发现用；geolocation 允许缺失）
ENTITY_PATTERNS = {
    "orders": r"^olist_orders$|^olist_orders_dataset$|^orders$",
    "order_items": r"^olist_order_items$|^olist_order_items_dataset$|^order_items$",
    "order_payments": r"^olist_order_payments$|^olist_order_payments_dataset$|^order_payments$",
    "order_reviews": r"^olist_order_reviews$|^olist_order_reviews_dataset$|^order_reviews$",
    "products": r"^olist_products$|^olist_products_dataset$|^products$",
    "sellers": r"^olist_sellers$|^olist_sellers_dataset$|^sellers$",
    "customers": r"^olist_customers$|^olist_customers_dataset$|^customers$",
    "product_category_name_translation": r"^olist_category_translation$|^product_category_name_translation$",
    "geolocation": r"^olist_geolocation$|^olist_geolocation_dataset$|^geolocation$",
}
TEMP_BACKUP_RE = re.compile(r"^(demo_|.*_backup.*|_olist_backup.*|.*_tmp.*|temp_.*)$", re.I)


def log(msg: str) -> None:
    print(f"[08 {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def load_cfg() -> dict:
    env = (REPO_ROOT / ".env").read_text(encoding="utf-8", errors="replace")
    cfg = {}
    for line in env.splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"').strip("'")
    return {
        k: cfg.get(k)
        for k in (
            "MYSQL_HOST",
            "MYSQL_PORT",
            "MYSQL_USER",
            "MYSQL_PASSWORD",
            "MYSQL_DATABASE",
            "MYSQL_CHARSET",
            "MYSQL_TIMEOUT",
        )
    }


def connect():
    c = load_cfg()
    return mysql.connector.connect(
        host=c["MYSQL_HOST"],
        port=int(c["MYSQL_PORT"] or 3306),
        user=c["MYSQL_USER"],
        password=c["MYSQL_PASSWORD"],
        database=c["MYSQL_DATABASE"],
        charset=c["MYSQL_CHARSET"] or "utf8mb4",
        connection_timeout=int(c["MYSQL_TIMEOUT"] or 15),
    )


def q(cursor, sql: str, params=None):
    """执行只读 SQL 并返回 (columns, rows[dict])。"""
    cursor.execute(sql, params or ())
    cols = [d[0] for d in cursor.description]
    rows = [dict(zip(cols, r, strict=False)) for r in cursor.fetchall()]
    return cols, rows


def dec(v):
    if isinstance(v, Decimal):
        return str(v)
    if v is None:
        return None
    if isinstance(v, (bytes, bytearray)):
        return v.decode("utf-8", "replace")
    return v


def rowify(rows):
    return [{k: dec(v) for k, v in r.items()} for r in rows]


# ---------------------------------------------------------------- 主流程


def collect_online() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    DDL_DIR.mkdir(parents=True, exist_ok=True)
    QR_DIR.mkdir(parents=True, exist_ok=True)

    conn = connect()
    cur = conn.cursor()
    server = {}
    _, rows = q(cur, "SELECT VERSION() AS version, CURRENT_TIMESTAMP AS server_time, DATABASE() AS db")
    server = {k: dec(v) for k, v in rows[0].items()}
    log(f"server: version={server['version']} db={server['db']} time={server['server_time']}")

    # 表分类
    _, rows = q(
        cur, "SELECT table_name FROM information_schema.tables WHERE table_schema = DATABASE() ORDER BY table_name"
    )
    all_tables = [r["table_name"] if "table_name" in r else list(r.values())[0] for r in rows]
    all_tables = [t if isinstance(t, str) else dec(t) for t in all_tables]
    business = {}
    for t in all_tables:
        for ent, pat in ENTITY_PATTERNS.items():
            if re.match(pat, t):
                business.setdefault(ent, t)
    temp_tables = [t for t in all_tables if TEMP_BACKUP_RE.match(t)]
    other_tables = [t for t in all_tables if t not in business.values() and t not in temp_tables]

    # 逐业务表：COUNT(*)/列/索引/DDL/外键（列/索引/外键用 q() 得 dict 行）
    tables_out = {}
    for ent in sorted(business):
        t = business[ent]
        cur.execute(f"SELECT COUNT(*) AS c FROM `{t}`")
        count = int(list(cur.fetchone())[0])
        _, cols = q(
            cur,
            (
                "SELECT column_name, ordinal_position, column_type, is_nullable, column_default, "
                "column_key, character_set_name, collation_name, extra "
                "FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = %s "
                "ORDER BY ordinal_position"
            ),
            (t,),
        )
        _, idx = q(
            cur,
            (
                "SELECT index_name, non_unique, GROUP_CONCAT(column_name ORDER BY seq_in_index) AS cols "
                "FROM information_schema.statistics WHERE table_schema = DATABASE() AND table_name = %s "
                "GROUP BY index_name, non_unique ORDER BY index_name"
            ),
            (t,),
        )
        cur.execute(f"SHOW CREATE TABLE `{t}`")
        ddl_row = cur.fetchone()
        ddl = dec(ddl_row[1]) if ddl_row and len(ddl_row) > 1 else None
        ddl_p = DDL_DIR / f"{t}.sql"
        ddl_p.write_text(ddl or "", encoding="utf-8")
        _, fks = q(
            cur,
            (
                "SELECT constraint_name, column_name, referenced_table_name, referenced_column_name "
                "FROM information_schema.key_column_usage WHERE table_schema = DATABASE() AND table_name = %s "
                "AND referenced_table_name IS NOT NULL"
            ),
            (t,),
        )
        tables_out[t] = {
            "entity": ent,
            "count_exact": count,
            "columns": cols,
            "indexes": idx,
            "foreign_keys_declared": fks,
            "ddl_path": str(ddl_p.relative_to(REPO_ROOT)),
            "ddl_sha256": sha256_of(ddl_p),
        }
        log(f"  {t}: rows={count} cols={len(cols)} fks={len(fks)}")

    conn.close()

    server_out = {
        "server_version": server.get("version"),
        "server_time": server.get("server_time"),
        "database": server.get("db"),
        "tables_all": all_tables,
        "business_tables": business,
        "temp_backup_tables": temp_tables,
        "other_tables": other_tables,
        "geolocation_present": "geolocation" in business,
        "geolocation_note": (
            "缺失：geolocation 未建表（源 CSV big_data/olist_geolocation_dataset.csv 存在但未导入）"
            if "geolocation" not in business
            else "已建"
        ),
    }
    return {"server": server_out, "tables": tables_out}


# ---------------------------------------------------------------- 指标（只读 SQL + 独立对账）


def run_metrics(entity_map: dict) -> dict:
    t_ord = entity_map["orders"]
    t_it = entity_map["order_items"]
    t_rev = entity_map["order_reviews"]
    conn = connect()
    cur = conn.cursor()
    out: dict[str, dict] = {}

    def run(metric_id, sql, cross_sql=None):
        cols, rows = q(cur, sql)
        rows = rowify(rows)
        entry = {
            "metric_id": metric_id,
            "sql": sql,
            "columns": cols,
            "rows": rows,
            "row_count": len(rows),
            "executed_at": now_cn(),
        }
        if cross_sql:
            _, crows = q(cur, cross_sql)
            entry["cross_sql"] = cross_sql
            entry["cross_rows"] = rowify(crows)

            # 对账=值包含检查（标量 str 归一化；列名/列数可不同，类型 str/int 归一）
            def _vals(rs):
                return {str(v) for r in rs for v in r.values()}

            entry["cross_match"] = _vals(entry["cross_rows"]).issubset(_vals(rows))
        QR_DIR.joinpath(f"{metric_id}.json").write_text(
            json.dumps(entry, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
        )
        entry["result_sha256"] = sha256_of(QR_DIR / f"{metric_id}.json")
        out[metric_id] = entry
        log(f"  {metric_id}: rows={len(rows)} cross={'match' if entry.get('cross_match') else '-'}")
        return entry

    run(
        "M01_delivered_orders",
        f"SELECT COUNT(*) AS delivered_orders FROM `{t_ord}` WHERE order_status = 'delivered'",
        f"SELECT COUNT(order_id) AS delivered_orders FROM `{t_ord}` WHERE order_status IN ('delivered')",
    )

    run(
        "M02_revenue_items_delivered_brl",
        f"SELECT SUM(oi.price) AS revenue_brl_ex_freight "
        f"FROM `{t_it}` oi JOIN `{t_ord}` o ON o.order_id = oi.order_id "
        f"WHERE o.order_status = 'delivered'",
        f"SELECT SUM(t.rev) AS revenue_brl_ex_freight FROM "
        f"(SELECT o.order_id, SUM(oi.price) AS rev FROM `{t_it}` oi "
        f"JOIN `{t_ord}` o ON o.order_id = oi.order_id "
        f"WHERE o.order_status = 'delivered' GROUP BY o.order_id) t",
    )

    run(
        "M03_avg_ticket_delivered",
        f"SELECT SUM(oi.price) / COUNT(DISTINCT o.order_id) AS avg_ticket_brl_ex_freight "
        f"FROM `{t_it}` oi JOIN `{t_ord}` o ON o.order_id = oi.order_id "
        f"WHERE o.order_status = 'delivered'",
    )

    run(
        "M04_monthly_revenue_delivered",
        f"SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS ym, "
        f"SUM(oi.price) AS revenue_brl_ex_freight, COUNT(DISTINCT o.order_id) AS delivered_orders, "
        f"SUM(oi.order_item_id IS NOT NULL) AS item_rows "
        f"FROM `{t_it}` oi JOIN `{t_ord}` o ON o.order_id = oi.order_id "
        f"WHERE o.order_status = 'delivered' GROUP BY ym ORDER BY ym",
    )

    run(
        "M05_delivery_late_rate_naturaldays",
        f"SELECT SUM(DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date)) AS late_orders, "
        f"SUM(o.order_delivered_customer_date IS NOT NULL AND o.order_estimated_delivery_date IS NOT NULL) AS base_orders, "
        f"ROUND(SUM(DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date)) / "
        f"SUM(o.order_delivered_customer_date IS NOT NULL AND o.order_estimated_delivery_date IS NOT NULL), 4) AS late_rate "
        f"FROM `{t_ord}` o WHERE o.order_status = 'delivered'",
        f"SELECT SUM(DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date)) AS late_orders, "
        f"COUNT(*) AS base_orders FROM `{t_ord}` o "
        f"WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL "
        f"AND o.order_estimated_delivery_date IS NOT NULL",
    )

    run(
        "M06a_reviews_full_record",
        f"SELECT AVG(review_score) AS avg_score_all_records, COUNT(*) AS review_rows, "
        f"COUNT(DISTINCT order_id) AS distinct_orders_with_reviews FROM `{t_rev}` "
        f"WHERE review_score BETWEEN 1 AND 5",
    )

    run(
        "M06b_reviews_representative_per_order",
        f"SELECT AVG(review_score) AS avg_score_representative, COUNT(*) AS orders_with_representative_review "
        f"FROM (SELECT order_id, review_score, ROW_NUMBER() OVER "
        f"(PARTITION BY order_id ORDER BY review_answer_timestamp DESC, review_id DESC) AS rn "
        f"FROM `{t_rev}` WHERE review_score BETWEEN 1 AND 5) t WHERE rn = 1",
        f"SELECT COUNT(DISTINCT order_id) AS distinct_orders_with_reviews FROM `{t_rev}` "
        f"WHERE review_score BETWEEN 1 AND 5",
    )

    conn.close()
    return out


# ---------------------------------------------------------------- 注册表/文档


def build_registry(entity_map: dict, tables: dict, metrics: dict) -> dict:
    t_ord = entity_map["orders"]
    t_it = entity_map["order_items"]
    t_rev = entity_map["order_reviews"]

    def m(metric_id, name_zh, grain, filters, date_field, num, den, unit, note, limitations):
        e = metrics[metric_id]
        return {
            "metric_id": metric_id,
            "name_zh": name_zh,
            "grain": grain,
            "filters": filters,
            "date_field": date_field,
            "numerator": num,
            "denominator": den,
            "unit": unit,
            "sql": e["sql"],
            "executed_at": e["executed_at"],
            "result": e["rows"],
            "cross_check": ({"sql": e["cross_sql"], "match": e["cross_match"]} if e.get("cross_sql") else None),
            "result_sha256": e["result_sha256"],
            "source_tables": {
                t: tables[t]["count_exact"]
                for t in (t_ord, t_it, t_rev)
                if t in tables and any(t in v for v in [metric_id])
            }
            or None,
            "note": note,
            "limitations": limitations,
        }

    registry = {
        "baseline_note": "本轮为 MySQL 临时验证基线文档化；Doris ODS/DWD/DIM/DWS/ADS 设计目标尚未实施；"
        "Agent 未接入执行——本注册表仅文档化当前实库可验证口径",
        "generated_at": now_cn(),
        "source_tables_snapshot": {
            t: {"rows_exact": v["count_exact"], "ddl_sha256": v["ddl_sha256"]} for t, v in tables.items()
        },
        "metrics": [
            m(
                "M01_delivered_orders",
                "交付订单数",
                "订单",
                "order_status='delivered'",
                "order_status（状态字段）",
                "COUNT(*)",
                "—",
                "orders",
                "默认口径 delivered；不含 canceled/shipped 等",
                "无日期缺失问题；状态枚举以实库为准",
            ),
            m(
                "M02_revenue_items_delivered_brl",
                "商品金额（BRL 不含运费）",
                "订单明细聚合→订单",
                "order_status='delivered'；金额取 items.price（不含 freight_value）",
                "order_purchase_timestamp（未用于过滤，仅口径说明）",
                "SUM(oi.price)",
                "—",
                "BRL",
                "金额先聚合 items 再 join（防扇出）；cross_sql 为逐单聚合后求和对账",
                "无 items 的 delivered 订单不计入金额（无明细行）",
            ),
            m(
                "M03_avg_ticket_delivered",
                "客单价（BRL 不含运费）",
                "订单",
                "同 M02",
                "同 M02",
                "SUM(oi.price)/COUNT(DISTINCT order_id)",
                "—",
                "BRL",
                "分母=有明细行的 delivered 订单数",
                "无 items 订单不在分母",
            ),
            m(
                "M04_monthly_revenue_delivered",
                "月度销售（BRL 不含运费）",
                "订单×月",
                "order_status='delivered'",
                "order_purchase_timestamp（DATE_FORMAT %Y-%m）",
                "SUM(oi.price) 按月",
                "—",
                "BRL/月",
                "行数=有 delivered 明细的月份；另含 delivered_orders 与 item_rows 列",
                "空月份（无销售）不产出行，属排除并已声明",
            ),
            m(
                "M05_delivery_late_rate_naturaldays",
                "配送超时率（自然日）",
                "订单",
                "order_status='delivered' AND 两日期均非空",
                "order_delivered_customer_date / order_estimated_delivery_date",
                "DATE(实际送达)>DATE(预计送达) 的订单数",
                "两日期均非空的 delivered 订单数",
                "ratio",
                "自然日比较（DATE() 截断时分秒）；缺失日期订单不计入分母并已单列 base_orders",
                "时分秒差异被 DATE() 忽略，属口径定义",
            ),
            m(
                "M06a_reviews_full_record",
                "全记录评分（评价行粒度）",
                "评价行",
                "review_score BETWEEN 1 AND 5",
                "review_creation_date（未用于过滤）",
                "AVG(review_score)",
                "—",
                "score 1..5",
                "全记录口径：一单多条评价全部计入",
                "与代表口径数值不同，二者不可混用",
            ),
            m(
                "M06b_reviews_representative_per_order",
                "代表订单评分（订单粒度）",
                "订单",
                "review_score BETWEEN 1 AND 5",
                "review_answer_timestamp",
                "AVG(代表评分)；代表=每 order_id 取 review_answer_timestamp 最新，并列取 review_id 最大（确定性规则）",
                "—",
                "score 1..5",
                "代表口径：一单一代表评分；cross 核对 distinct orders",
                "并列规则确定性已声明；不代表全记录口径",
            ),
        ],
    }
    return registry


def build_doc(registry: dict, tables: dict, server: dict) -> str:
    lines = [
        "# MySQL 临时验证 Schema 与核心指标文档（基线）",
        "",
        f"> 生成 {now_cn()}；server {server['server_version']}；db {server['database']}；"
        "状态：MySQL 临时验证已据实文档化，**Doris ODS/DWD/DIM/DWS/ADS 待实施**（设计目标非实库）",
        "",
    ]
    lines += [
        "## 业务表（实库实测）",
        "",
        "| 实体 | 表名 | 精确行数 COUNT(*) | 列数 | DDL |",
        "|---|---|---:|---:|---|",
    ]
    for t, v in sorted(tables.items()):
        lines.append(f"| {v['entity']} | `{t}` | {v['count_exact']} | {len(v['columns'])} | ddl/{t}.sql |")
    lines += [
        "",
        f"- 临时/备份表（排除在业务口径外）：{', '.join(server['temp_backup_tables']) or '—'}",
        f"- 其他表：{', '.join(server['other_tables']) or '—'}",
        f"- geolocation：{server['geolocation_note']}",
        "",
        "外键：实库实际声明的外键见 validation_report.tables[t].foreign_keys_declared；"
        "orders↔items 等业务关系为基于键名/数值的推断关系（未声明 FK），文档不混淆二者。",
        "",
    ]
    lines += ["## 核心指标注册表（只读 SQL 实测）", ""]
    for m in registry["metrics"]:
        lines.append(f"### {m['metric_id']} — {m['name_zh']}")
        lines.append(f"- 粒度：{m['grain']}；过滤：{m['filters']}")
        lines.append(f"- 分子：{m['numerator']}；分母：{m['denominator']}；单位：{m['unit']}")
        lines.append(f"- 实测：{json.dumps(m['result'], ensure_ascii=False, default=str)[:200]}")
        if m["cross_check"]:
            lines.append(
                f"- 对账：{'一致 ✓' if m['cross_check']['match'] else '不一致 ✗'}（{m['cross_check']['sql'][:60]}…）"
            )
        lines.append(f"- 局限：{m['limitations']}")
        lines.append("")
    lines += [
        "## 未实施/不可得",
        "",
        "- Doris 分层（ODS/DWD/DIM/DWS/ADS）设计目标表名未建：ods_/dwd_/dim_/dws_/ads_ 前缀目标仅列于此作为设计参照",
        "- 成本/库存/曝光点击/退款明细等字段实库不存在，相关指标不编造",
        "- 本注册表非 Agent 执行接入证明，非 Doris 语义层",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Item 08 MySQL schema & metrics doc")
    parser.add_argument("--validate-only", action="store_true", help="离线核对已存产物 hash")
    args = parser.parse_args()

    for d in (OUT_DIR, DDL_DIR, QR_DIR, GEN_DIR):
        d.mkdir(parents=True, exist_ok=True)

    if args.validate_only:
        prev = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        ok = True
        for p in prev.get("outputs", {}).get("files_inventory", []):
            f = REPO_ROOT / p["path"]
            if not f.exists() or sha256_of(f) != p["sha256"]:
                ok = False
                log(f"HASH-MISMATCH {p['path']}")
        log(f"validate-only: {'ALL-HASH-OK' if ok else 'MISMATCH'}")
        return 0 if ok else 2

    data = collect_online()
    tables, server = data["tables"], data["server"]
    entity_map = {v["entity"]: k for k, v in tables.items()}  # entity -> table_name
    metrics = run_metrics(entity_map)
    registry = build_registry(entity_map, tables, metrics)
    doc = build_doc(registry, tables, server)
    DOC_PATH.write_text(doc, encoding="utf-8")
    REGISTRY_PATH.write_text(json.dumps(registry, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    inventory = []
    for d in (OUT_DIR, DDL_DIR, QR_DIR):
        for p in sorted(d.rglob("*")):
            if p.is_file():
                inventory.append(
                    {"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)}
                )
    for p in (REGISTRY_PATH, DOC_PATH):
        inventory.append({"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)})

    cross_summary = {k: v.get("cross_match") for k, v in metrics.items() if "cross_match" in v}
    report = {
        "item": "08_schema_metrics",
        "generated_at": now_cn(),
        "verification_date": "2026-12-02 (Asia/Shanghai)",
        "status": "ready_for_review",
        "server": server,
        "tables_detail": tables,
        "metrics_cross_check": cross_summary,
        "outputs": {
            "files_inventory": inventory,
            "self_reference_note": "清单不含 validation_report.json 自身 hash",
        },
        "doris_status": "Doris ODS/DWD/DIM/DWS/ADS 设计目标未实施（用户确认：先记录 MySQL 临时验证，标注 Doris 待实施）",
        "design_target_tables": "设计 DDL 的目标表名（ods_/dwd_ 等）仅列于 generated 文档，不冒充实库表名",
        "license_status": "数据库内容为项目自有临时验证数据；DDL/查询结果为本项目产物",
        "limitations": [
            "只读验证：未导入/建删表/清备份；连接凭据未打印未落盘",
            "精确计数用 COUNT(*)；table_rows 估算未采用",
            "geolocation 未建表如实记录；临时/备份表排除在业务口径外",
            "指标为本轮文档化基线；不代表 Agent 已接入执行或 Doris 语义层已部署",
            "M05 自然日口径忽略时分秒；缺失日期订单排除出分母并单列",
            "金额不含运费；先聚合 items 再 join 防扇出；无明细行订单不计入金额",
        ],
        "reproduce": {
            "build": ".venv/Scripts/python.exe scripts/data_collection/08_schema_metrics.py",
            "validate_only": ".venv/Scripts/python.exe scripts/data_collection/08_schema_metrics.py --validate-only",
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    log(f"status={report['status']} | cross: {cross_summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
