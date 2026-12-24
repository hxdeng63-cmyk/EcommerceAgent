#!/usr/bin/env python3
"""D05 人读文档生成器（B-06 闭环用）。

从当前机器工件确定性地生成三份文本（同输入 → 同字节，无实时时间戳、无自引用 hash）：
  输入：
    docs/implementation/D05/d05_model_results.json   唯一 current 权威（counts_db_actual / verify / rounds[-1]）
    docs/implementation/D05/execution_report.json    报告元数据（round / status / this_round / commands / not_executed / boundary）
    warehouse/sql/doris/show_create_actual.json      实库 SHOW CREATE 导出（字段 / 键模型 / 视图列）
  输出：
    docs/implementation/D05/model_dictionary.md
    docs/implementation/D05/execution_report.md
    warehouse/sql/doris/d05_verify.sql（仅期望值注释 + 追加 round3 两条断言；业务 SQL 与 smoke verify 段一致）

用法：
  python -X utf8 scripts/docs/generate_d05_model_docs.py          # 生成/覆盖三份输出
  python -X utf8 scripts/docs/generate_d05_model_docs.py --check  # 校验工作区与再生成结果零差异（漂移则 exit 1）

纪律：输入一致性断言失败即报错退出，不产出半成品；不写单测（--check 即回归）。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RESULTS = ROOT / "docs/implementation/D05/d05_model_results.json"
REPORT = ROOT / "docs/implementation/D05/execution_report.json"
SCHEMA = ROOT / "warehouse/sql/doris/show_create_actual.json"

OUT_DICT = ROOT / "docs/implementation/D05/model_dictionary.md"
OUT_REPORT_MD = ROOT / "docs/implementation/D05/execution_report.md"
OUT_VERIFY = ROOT / "warehouse/sql/doris/d05_verify.sql"

ODS_TABLES = [
    "ods_orders",
    "ods_order_items",
    "ods_order_payments",
    "ods_order_reviews",
    "ods_customers",
    "ods_products",
    "ods_sellers",
    "ods_geolocation",
    "ods_category_translation",
]
DIM_TABLES = ["dim_date", "dim_category", "dim_product", "dim_customer", "dim_seller", "dim_geo_zip_state"]
DWD_TABLES = ["dwd_fact_order", "dwd_fact_order_item", "dwd_fact_payment", "dwd_fact_review"]
BRIDGE_TABLES = ["bridge_order_category", "bridge_order_seller"]
DWS_TABLES = ["dws_sales_monthly_v1", "dws_logistics_monthly_v1"]
VIEWS = [
    "dws_sales_monthly",
    "dws_logistics_monthly",
    "ads_v_category_ranking",
    "ads_v_sales_overview",
    "v_order_logistics",
]

COL_RE = re.compile(r"`(\w+)`\s+([A-Za-z]+(?:\([^)]*\))?)")
KEY_RE = re.compile(r"(UNIQUE|DUPLICATE) KEY\s*\(([^)]*)\)")
DIST_RE = re.compile(r"DISTRIBUTED BY HASH\s*\(([^)]*)\)")
VIEW_RE = re.compile(r"CREATE VIEW `(\w+)`\s*\n\(([^)]*)\)")


def load_json(p: Path):
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def parse_table(ddl: str):
    cols = []
    for line in ddl.splitlines():
        s = line.strip()
        if s.startswith(") ENGINE"):
            break
        if s.startswith("`"):
            m = COL_RE.match(s)
            if m:
                cols.append((m.group(1), m.group(2)))
    key = KEY_RE.search(ddl)
    dist = DIST_RE.search(ddl)
    key_model = f"{key.group(1)} KEY({key.group(2).replace('`', '')})" if key else "DUPLICATE(无键声明)"
    key_cols = [c.strip().replace("`", "") for c in key.group(2).split(",")] if key else []
    dist_cols = [c.strip().replace("`", "") for c in dist.group(1).split(",")] if dist else []
    return {"cols": cols, "key_model": key_model, "key_cols": key_cols, "dist_cols": dist_cols}


def parse_view(ddl: str):
    m = VIEW_RE.match(ddl)
    if not m:
        raise SystemExit(f"视图列解析失败: {ddl[:80]}")
    cols = [c.strip().replace("`", "") for c in m.group(2).split(",")]
    return {"cols": cols}


def assert_inputs(rep, res, schema):
    last = res["rounds"][-1]
    v = last["verify"]
    ce, ca, cm = v["counts_expected"], v["counts_db_actual"], v["counts_match"]
    if set(ce) != set(ca) or any(ce[k] != ca[k] for k in ce):
        raise SystemExit("断言失败: counts_expected != counts_db_actual")
    if not all(cm.values()):
        raise SystemExit("断言失败: counts_match 存在 false")
    idem = res["idempotency"]
    if not (
        idem.get("rounds_equal_counts") and idem.get("rounds_equal_amounts") and idem.get("rounds_equal_dims_unique")
    ):
        raise SystemExit("断言失败: 幂等标记不为全 True")
    for t, d in v["distinct_vs_total"].items():
        if d["distinct"] != d["total"]:
            raise SystemExit(f"断言失败: {t} distinct != total")
    if not v.get("dims_unique"):
        raise SystemExit("断言失败: dims_unique != true")
    for name, f in v["fanout"].items():
        if not f.get("no_fanout") or f.get("join_rows") != f.get("expected"):
            raise SystemExit(f"断言失败: 扇出断言不成立 {name}")
    g = v["full_left_join_guard"]
    if not (g["rows_all_preserved"] and g["sum_exact"] and g["rows"] == g["expected_rows"]):
        raise SystemExit("断言失败: LEFT JOIN 守卫不成立")
    for side in ("dwd_fact_review", "ods_order_reviews"):
        o = v["review_key_oracle"][side]
        if not (o["all_match"] and not o["mismatches"]):
            raise SystemExit(f"断言失败: review_key oracle {side}")
    it = v["item_source_trace"]
    if not (it["null_row_no"] == 0 and it["unique_row_no"] and it["all_match_source_position"]):
        raise SystemExit("断言失败: item 源追踪不成立")
    tables, views = schema["tables"], schema["views"]
    expected_tables = set(ODS_TABLES + DIM_TABLES + DWD_TABLES + BRIDGE_TABLES + DWS_TABLES)
    if set(tables) != expected_tables:
        raise SystemExit(f"断言失败: 基表集合与预期不一致 diff={set(tables) ^ expected_tables}")
    if set(views) != set(VIEWS):
        raise SystemExit(f"断言失败: 视图集合与预期不一致 diff={set(views) ^ set(VIEWS)}")
    if schema.get("d05_object_count") != len(tables) + len(views):
        raise SystemExit("断言失败: d05_object_count != 基表+视图")
    for vn in ("ads_v_category_ranking", "ads_v_sales_overview"):
        if "mom_rate" in parse_view(views[vn])["cols"]:
            raise SystemExit(f"断言失败: {vn} 出现不存在的 mom_rate 列")
    if not any(r["ym"] == "2018-08" for r in v["dws_sales"]):
        raise SystemExit("断言失败: dws_sales 缺 2018-08 行")


def fnum(x) -> str:
    return f"{x:,}" if isinstance(x, int) and x >= 1000 else str(x)


def build_dictionary(rep, res, schema) -> str:
    last = res["rounds"][-1]
    v = last["verify"]
    c = v["counts_db_actual"]
    geo = v["staging_dup_not_silently_merged"]
    guard = v["full_left_join_guard"]
    oracle = v["review_key_oracle"]
    trace = v["item_source_trace"]
    m13 = v["m13_exclusions"][0]
    dws = {r["ym"]: r for r in v["dws_sales"]}
    r80 = dws["2018-08"]
    yms = ", ".join(r["ym"] for r in v["dws_sales"])
    ads = v["ads_ranking"]
    unk = next(r for r in ads if r["category"] == "UNKNOWN")
    share_sum = sum((Decimal(r["share"]) for r in ads), Decimal(0))
    trans = c["ods_category_translation"]
    dimcat = c["dim_category"]
    untrans = dimcat - trans
    b04 = rep["b_fixes_summary"]["B-04"]
    tables = {k: parse_table(d) for k, d in schema["tables"].items()}
    views = {k: parse_view(d) for k, d in schema["views"].items()}

    L: list[str] = []
    A = L.append
    A("# D05 模型字典（commerce_dw·小样实测）")
    A("")
    A(
        f"> 唯一权威数据：`docs/implementation/D05/d05_model_results.json`（generated_at {res['generated_at']}；rounds[-1]=装载第 2 轮，与第 1 轮 counts/金额/维度唯一性逐项相等）。"
    )
    A(
        f"> Schema 来源：`warehouse/sql/doris/show_create_actual.json`（实库导出，与实库逐列 0 差异；{len(tables)} 基表 + {len(views)} 视图 = {schema['d05_object_count']} 个 D05 对象，另 6 张 D02 探针表单列排除、不属本阶段交付）。"
    )
    A(
        "> 本文件由 `scripts/docs/generate_d05_model_docs.py` 从上述机器工件生成——勿手改；复查命令：`python -X utf8 scripts/docs/generate_d05_model_docs.py --check`。"
    )
    A(
        "> 版本分列（N-10）：产品版本=Apache Doris fe/be **4.1.5**（`doris-4.1.5-release-917b20be838`，SHOW FRONTENDS/BACKENDS 实测，D02 锁定）；`SELECT VERSION()`=5.7.99 仅为 MySQL 协议兼容串（show_create_actual.json 的 doris_version 字段即此来源），**不是** Doris 产品版本。单 BE replication_num=1（开发配置，非生产承诺）。"
    )
    A("")
    A("## 计数总表（counts_db_actual = counts_expected 独立推导，逐项相等；装载两轮幂等）")
    A("")
    A("| 层 | 表 | 小样行数 |")
    A("|---|---|---|")
    for t in ODS_TABLES:
        A(f"| ODS | `{t}` | {c[t]} |")
    for t in DIM_TABLES:
        A(f"| DIM | `{t}` | {c[t]} |")
    for t in DWD_TABLES:
        A(f"| DWD | `{t}` | {c[t]} |")
    for t in BRIDGE_TABLES:
        A(f"| 桥 | `{t}` | {c[t]} |")
    for t in DWS_TABLES:
        A(f"| DWS | `{t}` | {c[t]} |")
    A("")
    A("## 六维键唯一（total == distinct）")
    A("")
    A("| 维度表 | 键 | distinct/total |")
    A("|---|---|---|")
    key_alias = {
        "dim_date": "d",
        "dim_category": "category_pt",
        "dim_product": "product_id",
        "dim_customer": "customer_id",
        "dim_seller": "seller_id",
        "dim_geo_zip_state": "(zip_prefix, state)",
    }
    for t in DIM_TABLES:
        d = v["distinct_vs_total"][t]
        A(f"| `{t}` | {key_alias[t]} | {d['distinct']}/{d['total']} |")
    A("")

    def layer_rows(names, notes):
        A("| 表 | 键模型 | 实际字段 | 小样行数 | 说明 |")
        A("|---|---|---|---|---|")
        for t in names:
            p = tables[t]
            cols = ", ".join(n for n, _ in p["cols"])
            note = notes.get(t, "—")
            A(f"| `{t}` | {p['key_model']} | {cols} | {c.get(t, '视图')} | {note} |")
        A("")

    A("## ODS（9 张，全部 DUPLICATE KEY——源重复全行保留）")
    A("")
    ods_notes = {
        "ods_order_items": f"{c['ods_order_items']} 明细 / {c['ods_orders']} 单（含一单多明细）",
        "ods_order_payments": f"{c['ods_order_payments']} 支付行 / {c['ods_orders']} 单（行数>订单数 ⇒ 含一单多支付）",
        "ods_order_reviews": (
            f"review_key=已批 0 基 ordinal（rk_{{sha16}}_{{ordinal:06d}}，DS02 规则）；"
            f"review_id 重复组 {geo['review_id_dup_groups_in_sample']}（不合并）"
        ),
        "ods_products": "含空品类（dim_missing_flag 标志；空品类订单经 UNKNOWN 归集）",
        "ods_geolocation": f"源重复全保留：{c['ods_geolocation']} 行 / {geo['geo_dup_groups_in_sample']} 个完全重复组",
        "ods_category_translation": f"葡→英译名源 {trans} 行",
    }
    layer_rows(ODS_TABLES, ods_notes)
    A("## DIM（6 张）")
    A("")
    dim_notes = {
        "dim_date": "唯一日键 d 关联（ym 非键）",
        "dim_category": f"category_pt 主键；translated=1 共 {trans}（=ods 译名行）、translated=0 共 {untrans}（未译保留原名，不虚构译名）",
        "dim_product": "含空品类 dim_missing_flag 标志",
        "dim_geo_zip_state": (
            f"(zip_prefix,state) 粒度；{c['dim_geo_zip_state']}={c['dim_geo_zip_state']} distinct zip；"
            f"样本跨州 zip={b04.get('cross_state_in_sample', 0)}；"
            f"源 {c['ods_geolocation']} 行/{geo['geo_dup_groups_in_sample']} 重复组全保留；先规范后关联"
        ),
    }
    layer_rows(DIM_TABLES, dim_notes)
    A("## DWD（4 类事实，键唯一、与订单关联无扇出）")
    A("")
    dwd_notes = {
        "dwd_fact_order": "订单粒度预聚合（item/freight/payment SUM DECIMAL(38,8) 未舍入）+ rep_review_score（answer 非空优先→answer DESC→review_key DESC）+ has_* / quality_flags（缺失保留 NULL 不填充）+ late_flag / delivery_duration_days / m13_excluded_reason",
        "dwd_fact_order_item": "明细行粒度；source_file/source_row_no/batch_id NOT NULL 源追踪",
        "dwd_fact_payment": "支付行粒度（order_id,payment_sequential）+ 源追踪列",
        "dwd_fact_review": "评价行粒度；review_key=已批 0 基 source_ordinal（不重编）+ 源追踪列",
    }
    layer_rows(DWD_TABLES, dwd_notes)
    A("## 桥接（2 张）")
    A("")
    layer_rows(
        BRIDGE_TABLES,
        {
            "bridge_order_category": "category=英文名/未译原名/UNKNOWN；translated_flag 1=译名 / 0=未译原名 / -1=空品类→UNKNOWN",
            "bridge_order_seller": "订单×商家 金额/行数",
        },
    )
    A("**订单关联数不可跨类别/商家求和**（D04 契约；金额可加）。")
    A("")
    A("## DWS（物理 _v1 + 稳定视图指针，V1.0 §7.3 未舍入原则）")
    A("")
    layer_rows(
        DWS_TABLES,
        {
            "dws_sales_monthly_v1": "revenue 未舍入 + orders（AOV 分母原值）+ policy-v2 门禁四字段；视图 `dws_sales_monthly` 指向它",
            "dws_logistics_monthly_v1": "late_orders/base_orders/late_rate_raw DECIMAL(38,10)（分子分母+原值保留）；视图 `dws_logistics_monthly` 指向它",
        },
    )
    A(f"- dws_sales_monthly_v1 现载 {len(v['dws_sales'])} 个月：{yms}。")
    A(
        f"- M10 policy-v2（`{res['policy_version']}`）：{r80['ym']} = {r80['coverage_status']} → comparable={r80['comparable']}、mom_pct=NULL、原额 {Decimal(r80['revenue'])} 保留；样本各月 delivered 订单 1-2 < 阈值 30 ⇒ 全部不可比、mom_pct 全 NULL（保守，符合已批策略；D06 全量自然解除）。"
    )
    A("")
    A("## ADS（视图，非物化）")
    A("")
    A(
        f"- `ads_v_category_ranking`：{', '.join(views['ads_v_category_ranking']['cols'])}；现载 {len(ads)} 类别、Σshare={share_sum}（按分守恒）。"
    )
    A(
        f"- `ads_v_sales_overview`：{', '.join(views['ads_v_sales_overview']['cols'])} —— **无 mom_rate 列**（round2 旧字典笔误，已归档 superseded）。"
    )
    A(
        "- UNKNOWN 仅空品类（本轮真实空品类订单在样：{}，{} BRL，rnk {}）；未译 2 类保留原名、不并入 UNKNOWN（policy-b）。".format(
            unk["category"], Decimal(unk["amount"]), unk["rnk"]
        )
    )
    A("")
    A("## 机器断言（rounds[-1].verify，全部通过）")
    A("")
    for name, f in v["fanout"].items():
        note = f"（{f.get('expected_note', '')}）" if f.get("expected_note") else ""
        A(f"- 扇出 {name}：{f['join_rows']}/{f['expected']}{note}")
    A(
        f"- review_key oracle：dwd {oracle['dwd_fact_review']['rows']} 行 / ods {oracle['ods_order_reviews']['rows']} 行全匹配已批 0 基 map（mismatch 0；map 边界 ordinal 0 在案）。规则：{oracle['rule']}。"
    )
    A(
        f"- 明细源追踪：{trace['rows']} 行 source_row_no 非空且互异、与源位置全匹配（source_file={trace['source_file_sample']}，batch_id={trace['batch_id_sample']}）。"
    )
    A(
        f"- LEFT JOIN 全体明细守卫：{guard['rows']} 行全保留、Σprice={Decimal(guard['sum_price'])} 与源精确一致；UNKNOWN 仅空品类；未译原名 {guard['untranslated_original_names']} 类保留。{guard['no_distinct_no_row_drop']}。"
    )
    A(
        f"- 源重复不吞：geo {geo['geo_dup_groups_in_sample']} 重复组全保留、review_id 重复组 {geo['review_id_dup_groups_in_sample']}。{geo['model']}。"
    )
    A(
        f"- M13 排除真实计数：missing_date={m13['excluded_missing_date']} / time_anomaly={m13['excluded_time_anomaly']}、late={m13['late_orders']} / base={m13['base_orders']}。N-04 已批口径：delivery_duration_days=actual−purchase（负=异常标记）；late_lag=actual−estimated（负=合法提前，保留不排除不删除）。"
    )
    A(f"- N-05：{v['n05_answer_null_note']}")
    A(f"- UNKNOWN 语义：{v['unknown_definition_note']}")
    A("")
    A("## 归档（仅历史，非 current）")
    A("")
    A(
        "- round2 旧字典与旧报告：`review2_superseded/`；round3 退修前现役副本（与 round2 字节相同，即 B-06 缺陷本体）：`review3_superseded/`（含 superseded_marker.json，sha/bytes 在案）。"
    )
    A("- 旧值（274/16 组/mom_rate/13/10/9/7 单等）仅存在于上述归档与其 marker，不再出现于任何 current 文档。")
    return "\n".join(L) + "\n"


def build_report_md(rep, res, schema) -> str:
    last = res["rounds"][-1]
    v = last["verify"]
    c = v["counts_db_actual"]
    geo = v["staging_dup_not_silently_merged"]
    guard = v["full_left_join_guard"]
    oracle = v["review_key_oracle"]
    trace = v["item_source_trace"]
    m13 = v["m13_exclusions"][0]
    r80 = next(r for r in v["dws_sales"] if r["ym"] == "2018-08")
    ads = v["ads_ranking"]
    unk = next(r for r in ads if r["category"] == "UNKNOWN")
    share_sum = sum((Decimal(r["share"]) for r in ads), Decimal(0))
    dims = v["distinct_vs_total"]
    views = {k: parse_view(d) for k, d in schema["views"].items()}
    ads_cols = ", ".join(views["ads_v_sales_overview"]["cols"])

    L: list[str] = []
    A = L.append
    A(f"# D05 执行报告（round {rep['round']}）— D05-review-3（B-06）定点退修：人读文档机器重生成")
    A("")
    A(f"> 状态：`{rep['status']}`（停等同一独立审查者复审；不自批、不自行派审、不启动 D06）。")
    A(f"> 本轮范围：{rep['prior_review']['this_round']}")
    for cmd in rep["commands_executed"]:
        A(f"> 模型字面命令：`{cmd}`")
    A(
        "> 文档字面命令：`python -X utf8 scripts/docs/generate_d05_model_docs.py`（生成）与 `python -X utf8 scripts/docs/generate_d05_model_docs.py --check`（复查零差异）。**本轮零模型重跑、零 DDL/库改动。**"
    )
    A("")
    A("## 机器事实（rounds[-1] = 装载第 2 轮；两轮幂等逐项相等）")
    A("")
    A(
        f"- 小样计数：订单 {c['dwd_fact_order']} / 明细 {c['dwd_fact_order_item']} / 支付 {c['dwd_fact_payment']} / 评价 {c['dwd_fact_review']}；geo {c['ods_geolocation']} 行 / 译名 {c['ods_category_translation']}；桥 {c['bridge_order_category']}/{c['bridge_order_seller']}；DWS 销售 {c['dws_sales_monthly_v1']} / 物流 {c['dws_logistics_monthly_v1']}。"
    )
    A(
        f"- 六维 total==distinct：{dims['dim_date']['total']}/{dims['dim_category']['total']}/{dims['dim_product']['total']}/{dims['dim_customer']['total']}/{dims['dim_seller']['total']}/{dims['dim_geo_zip_state']['total']}（d / category_pt / product_id / customer_id / seller_id / (zip_prefix,state)）；dim_geo {c['dim_geo_zip_state']} 组、样本跨州 zip {rep['b_fixes_summary']['B-04']['cross_state_in_sample']}；源重复保留：geo {geo['geo_dup_groups_in_sample']} 完全重复组、review_id 重复组 {geo['review_id_dup_groups_in_sample']}。"
    )
    A(
        f"- review_key=已批 0 基 source_ordinal（oracle：dwd {oracle['dwd_fact_review']['rows']} 行、ods {oracle['ods_order_reviews']['rows']} 行对已批 map 全匹配、mismatch 0）。"
    )
    A(
        f"- 明细源追踪：{trace['rows']} 行 source_row_no 非空且互异、与源位置全匹配（source_file={trace['source_file_sample']}，batch_id={trace['batch_id_sample']}）。"
    )
    A(
        f"- 金额守恒：m01 按分复核 {v['amounts']['m01_sample_by_cent']} = dwd 明细合计；LEFT JOIN 守卫 {guard['rows']} 行全保留、Σprice={Decimal(guard['sum_price'])} 精确一致；UNKNOWN 仅空品类（{Decimal(unk['amount'])} BRL，rnk {unk['rnk']}）；未译 {guard['untranslated_original_names']} 类保留原名（translated_flag 1/0/-1）。"
    )
    A(
        f"- M13 排除真实计数：missing_date={m13['excluded_missing_date']} / time_anomaly={m13['excluded_time_anomaly']}、late={m13['late_orders']} / base={m13['base_orders']}；late_lag=actual−estimated 负=合法提前（保留不排除）；delivery_duration_days=actual−purchase 负=异常标记（N-04 已批口径，未改）。"
    )
    A(
        f"- M10 policy-v2（`{res['policy_version']}`）：2018-08={r80['coverage_status']} → comparable={r80['comparable']}、m10_mom_pct=NULL、原额 {Decimal(r80['revenue'])} 保留；样本各月 delivered 1-2 单 < 阈值 30 ⇒ mom_pct 全 NULL（保守；D06 全量自然解除）。"
    )
    A(
        f"- ADS 实际字段（ads_v_sales_overview）：{ads_cols} —— **无 mom_rate 列**（round2 旧字典笔误，已归档 superseded）。"
    )
    A(f"- ads_v_category_ranking：{len(ads)} 类别、Σshare={share_sum}（按分守恒）。")
    A("")
    A("## B-06 修复对照（左列旧值均已归档，仅作历史）")
    A("")
    A("| 项 | 旧值（已归档 review3_superseded/，仅历史） | 现值（机器工件） |")
    A("|---|---|---|")
    A(
        f"| 六维行数 | 791/73/9/7/9/16 | {dims['dim_date']['total']}/{dims['dim_category']['total']}/{dims['dim_product']['total']}/{dims['dim_customer']['total']}/{dims['dim_seller']['total']}/{dims['dim_geo_zip_state']['total']} |"
    )
    A(
        f"| geo 分组 | 16 组 (zip,state)、重复组 274 | {c['dim_geo_zip_state']} 组、重复组 {geo['geo_dup_groups_in_sample']} |"
    )
    A(
        f"| 三类 DWD（item/payment/review） | 13/10/9 | {c['dwd_fact_order_item']}/{c['dwd_fact_payment']}/{c['dwd_fact_review']} |"
    )
    A(
        f"| 小样叙述 | 7 单/12 明细/10 支付/9 评价/geo 2,525 | {c['dwd_fact_order']}/{c['dwd_fact_order_item']}/{c['dwd_fact_payment']}/{c['dwd_fact_review']}/{c['ods_geolocation']:,} |"
    )
    A(f"| ADS 字段 | 含不存在的 mom_rate | {ads_cols} |")
    A("| 文件状态 | 现役文件=round2 归档副本（字节相同） | 由生成器重生成；旧件归档并标 superseded |")
    A("")
    A("## 审批边界")
    A("")
    A("- 本报告为**执行自测 + 机器工件核对**；等待同一独立审查者复审；未自行派审、未修改 reviews、未启动 D06。")
    A(
        "- 本轮（文档订正）未执行：重跑装载/清空/重建/全量测试；修改 d05_model_results.json、装载脚本、DDL/实际结构工件、数据库、deploy 配置、DS02/D03/D04、reviews、全局 HANDOFF/catalog。"
    )
    A("")
    A("## 边界")
    A("")
    A(rep["boundary"])
    A("")
    A(
        "> 交付与归档的 hash/bytes 证据见 `execution_report.json` 的 `deliverables_files` 与 `doc_regen_b06_round4` 段（本 MD 不载 hash，避免自引用循环）。"
    )
    return "\n".join(L) + "\n"


def build_verify_sql(rep, res) -> str:
    last = res["rounds"][-1]
    v = last["verify"]
    c = v["counts_expected"]  # 期望值取独立源 expected（生成器已断言 == counts_db_actual），非 DB actual 反推
    geo = v["staging_dup_not_silently_merged"]
    guard = v["full_left_join_guard"]
    trace = v["item_source_trace"]
    oracle = v["review_key_oracle"]
    m13 = v["m13_exclusions"][0]
    r80 = next(r for r in v["dws_sales"] if r["ym"] == "2018-08")
    ads = v["ads_ranking"]
    unk = next(r for r in ads if r["category"] == "UNKNOWN")
    share_sum = sum((Decimal(r["share"]) for r in ads), Decimal(0))
    fan = v["fanout"]
    dims = {t: {"distinct": c[t], "total": c[t]} for t in DIM_TABLES}  # 期望：键唯一 ⇒ distinct==total==expected

    L: list[str] = []
    A = L.append
    A(
        "-- D05 验证查询（业务语句与 doris_model_smoke.py verify 段一致；期望值注释由 scripts/docs/generate_d05_model_docs.py"
    )
    A("--   从 d05_model_results.json（expected 独立源，非 DB actual 反推）自动生成——勿手改期望值；复查：--check）")
    A(f"SELECT COUNT(*) FROM commerce_dw.ods_orders;            -- 期望 {c['ods_orders']}")
    A(f"SELECT COUNT(*) FROM commerce_dw.ods_order_items;       -- 期望 {c['ods_order_items']}")
    A(f"SELECT COUNT(*) FROM commerce_dw.ods_order_payments;    -- 期望 {c['ods_order_payments']}")
    A(f"SELECT COUNT(*) FROM commerce_dw.ods_order_reviews;     -- 期望 {c['ods_order_reviews']}")
    A(f"SELECT COUNT(*) FROM commerce_dw.dim_date;              -- 期望 {c['dim_date']}")
    A(
        f"SELECT COUNT(*), COUNT(DISTINCT category_pt) FROM commerce_dw.dim_category;  -- 期望 {dims['dim_category']['distinct']}/{dims['dim_category']['total']}"
    )
    A(
        f"SELECT COUNT(*), COUNT(DISTINCT product_id) FROM commerce_dw.dim_product;    -- 期望 {dims['dim_product']['distinct']}/{dims['dim_product']['total']}"
    )
    A(
        f"SELECT COUNT(*), COUNT(DISTINCT customer_id) FROM commerce_dw.dim_customer;  -- 期望 {dims['dim_customer']['distinct']}/{dims['dim_customer']['total']}"
    )
    A(
        f"SELECT COUNT(*), COUNT(DISTINCT seller_id) FROM commerce_dw.dim_seller;      -- 期望 {dims['dim_seller']['distinct']}/{dims['dim_seller']['total']}"
    )
    A(
        f"SELECT COUNT(*), COUNT(DISTINCT zip_prefix, state) FROM commerce_dw.dim_geo_zip_state; -- 期望 {dims['dim_geo_zip_state']['distinct']}/{dims['dim_geo_zip_state']['total']}"
    )
    A(f"SELECT COUNT(*) FROM commerce_dw.dwd_fact_order_item;   -- 期望 {c['dwd_fact_order_item']}")
    A(f"SELECT COUNT(*) FROM commerce_dw.dwd_fact_payment;      -- 期望 {c['dwd_fact_payment']}")
    A(f"SELECT COUNT(*) FROM commerce_dw.dwd_fact_review;       -- 期望 {c['dwd_fact_review']}")
    A("-- 扇出断言")
    A(
        f"SELECT COUNT(*) FROM commerce_dw.ods_order_items i JOIN commerce_dw.dim_product p ON p.product_id=i.product_id;  -- ={fan['items_product']['expected']}"
    )
    A(
        f"SELECT COUNT(*) FROM commerce_dw.ods_order_items i JOIN commerce_dw.dim_seller s ON s.seller_id=i.seller_id;      -- ={fan['items_seller']['expected']}"
    )
    A("SELECT COUNT(*) FROM commerce_dw.ods_order_items i JOIN commerce_dw.dim_product p ON p.product_id=i.product_id")
    A(
        f"  JOIN commerce_dw.dim_category c ON c.category_pt=p.product_category_name;  -- ={fan['items_category_via_product']['expected']}（非空品类行；空品类经 bridge UNKNOWN）"
    )
    A(
        f"SELECT COUNT(*) FROM commerce_dw.dwd_fact_order d JOIN commerce_dw.dim_customer c ON c.customer_id=d.customer_id; -- ={fan['order_customer']['expected']}"
    )
    A(
        f"SELECT COUNT(*) FROM commerce_dw.dwd_fact_order d JOIN commerce_dw.dim_date dd ON dd.d=DATE(d.order_purchase_timestamp); -- ={fan['order_date_unique_day_key']['expected']}（唯一日键）"
    )
    A("-- M13 排除真实计数")
    A("SELECT SUM(m13_excluded_reason='missing_date'), SUM(m13_excluded_reason='time_anomaly'),")
    A("       SUM(late_flag), SUM(m13_excluded_reason IS NULL)")
    A(
        f"FROM commerce_dw.dwd_fact_order WHERE order_status='delivered' AND has_items=1;  -- 期望 {m13['excluded_missing_date']}/{m13['excluded_time_anomaly']}/{m13['late_orders']}/{m13['base_orders']}（missing/time_anomaly/late/base）"
    )
    A("-- DWS/ADS（policy-v2 门禁；小样 sample 标注）")
    A("SELECT ym, revenue, orders, coverage_status, comparable, mom_pct, policy_version")
    A(
        f"FROM commerce_dw.dws_sales_monthly ORDER BY ym;  -- 期望 {c['dws_sales_monthly_v1']} 行；2018-08={r80['coverage_status']}/comparable={r80['comparable']}/mom_pct=NULL/原额 {Decimal(r80['revenue'])} 保留"
    )
    A("SELECT category, amount, share, rnk FROM commerce_dw.ads_v_category_ranking ORDER BY rnk;")
    A(f"  -- 期望 {len(ads)} 行；Σshare={share_sum}；UNKNOWN {Decimal(unk['amount'])} rnk {unk['rnk']}（仅空品类）")
    A("SELECT ym, revenue, orders, coverage_status, comparable, m10_mom_pct, policy_version, avg_order_value")
    A(
        f"FROM commerce_dw.ads_v_sales_overview ORDER BY ym;  -- 期望 {c['dws_sales_monthly_v1']} 行；m10_mom_pct 列（无 mom_rate）"
    )
    A("")
    A("-- 全量守恒守卫（root 衔接）：全体明细→product→category LEFT JOIN+COALESCE UNKNOWN")
    A("SELECT COUNT(*) AS n, SUM(COALESCE(i.price,0)) AS sum_price,")
    A(
        "  COALESCE(MAX(CASE WHEN c.category_pt IS NULL AND (p.product_category_name IS NULL OR p.product_category_name='') THEN 'UNKNOWN' END),'no_unknown') AS has_unknown,"
    )
    A("  COUNT(DISTINCT CASE WHEN c.translated=0 THEN c.category_pt END) AS untranslated_names")
    A("FROM commerce_dw.ods_order_items i")
    A("LEFT JOIN commerce_dw.dim_product p ON p.product_id=i.product_id")
    A("LEFT JOIN commerce_dw.dim_category c ON c.category_pt=p.product_category_name;")
    A(
        f"-- 期望：n={guard['rows']}（=len(items) 全保留）、sum_price 精确=源 {Decimal(guard['expected_sum_price'])}、has_unknown=UNKNOWN（仅空品类）、untranslated_names={guard['untranslated_original_names']}（原名保留）"
    )
    A("")
    A("-- round3 新增断言一（review_key oracle）：键=rk_{sha16}_{ordinal:06d}（已批 0 基，不重编）；")
    A(
        "--   对 review_key_source_map.jsonl 的全量逐行比对在 smoke verify 段完成（d05_model_results.json.verify.review_key_oracle），"
    )
    A(
        f"--   此处断言 SQL 内不变式：期望 {oracle['dwd_fact_review']['rows']}/{oracle['dwd_fact_review']['rows']}/{oracle['ods_order_reviews']['rows']}/{oracle['ods_order_reviews']['rows']}/0/0/0"
    )
    A("SELECT (SELECT COUNT(*) FROM commerce_dw.dwd_fact_review) AS dwd_rows,")
    A("       (SELECT COUNT(DISTINCT review_key) FROM commerce_dw.dwd_fact_review) AS dwd_uniq,")
    A("       (SELECT COUNT(*) FROM commerce_dw.ods_order_reviews) AS ods_rows,")
    A("       (SELECT COUNT(DISTINCT review_key) FROM commerce_dw.ods_order_reviews) AS ods_uniq,")
    A(
        "       (SELECT COUNT(*) FROM commerce_dw.dwd_fact_review d LEFT JOIN commerce_dw.ods_order_reviews o ON o.review_key=d.review_key WHERE o.review_key IS NULL) AS missing_in_ods,"
    )
    A(
        "       (SELECT COUNT(*) FROM commerce_dw.ods_order_reviews o LEFT JOIN commerce_dw.dwd_fact_review d ON o.review_key=d.review_key WHERE d.review_key IS NULL) AS missing_in_dwd,"
    )
    A(
        "       (SELECT COUNT(*) FROM commerce_dw.dwd_fact_review WHERE review_key NOT REGEXP '^rk_[0-9a-f]{16}_[0-9]{6}$') AS bad_key_format;"
    )
    A("")
    A("-- round3 新增断言二（item 源追踪）：source_row_no 非空且互异、source_file/batch_id 固定；")
    A(
        f"--   期望 {trace['rows']}/{trace['null_row_no']}/{trace['rows']}/{trace['source_file_sample']}/{trace['batch_id_sample']}"
    )
    A("SELECT COUNT(*) AS item_rows,")
    A("       SUM(source_row_no IS NULL) AS null_row_no,")
    A("       COUNT(DISTINCT source_row_no) AS uniq_row_no,")
    A("       MIN(source_file) AS source_file,")
    A("       MIN(batch_id) AS batch_id")
    A("FROM commerce_dw.dwd_fact_order_item;")
    A("")
    A(
        f"-- 附注：geo 源重复全保留（{c['ods_geolocation']} 行 / {geo['geo_dup_groups_in_sample']} 完全重复组、review_id 重复组 {geo['review_id_dup_groups_in_sample']}）；幂等=TRUNCATE 自有表重建，两轮逐项相等。"
    )
    return "\n".join(L) + "\n"


def main() -> int:
    check_only = "--check" in sys.argv[1:]
    rep = load_json(REPORT)
    res = load_json(RESULTS)
    schema = load_json(SCHEMA)
    assert_inputs(rep, res, schema)

    outputs = {
        OUT_DICT: build_dictionary(rep, res, schema),
        OUT_REPORT_MD: build_report_md(rep, res, schema),
        OUT_VERIFY: build_verify_sql(rep, res),
    }

    drift = []
    for path, content in outputs.items():
        data = content.encode("utf-8")
        if check_only:
            if not path.exists() or path.read_bytes() != data:
                disk = path.read_bytes() if path.exists() else b"<missing>"
                drift.append(f"DRIFT {path.relative_to(ROOT)} (disk={len(disk)}B, regen={len(data)}B)")
            else:
                print(f"OK    {path.relative_to(ROOT)} ({len(data)}B)")
        else:
            with path.open("w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            print(f"WRITE {path.relative_to(ROOT)} ({len(data)}B, sha256 {hashlib.sha256(data).hexdigest()})")
    if drift:
        for d in drift:
            print(d)
        print(f"--check: {len(drift)} 项漂移")
        return 1
    if check_only:
        print("--check: 工作区与再生成结果零差异")
    return 0


if __name__ == "__main__":
    sys.exit(main())
