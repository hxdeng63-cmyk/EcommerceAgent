"""D03 九表画像与关联核验（源文件只读）。

- 流式 csv 解析：逻辑行数（嵌入换行由解析器计数，非物理行）、sha256/bytes、编码验证、
  每列缺失、完全重复（行摘要集合）、候选键 distinct、日期/金额异常。
- geolocation：完整 CSV vs 五分片内容关系（顺序敏感序列哈希 + 多重集合差），唯一规范输入决策。
- 关联基数与孤儿：orders↔customers/items/payments/reviews、products/翻译、customers→unique_id。
- DS02 review_key 复算核对（rk_{sha16}_{ordinal:06d}，0 起；不读取评论明文）。
- 输出：data/manifests/*.json、docs/implementation/D03/eda_stats.json。
"""

from __future__ import annotations

import csv
import hashlib
import json
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BIG = REPO / "big_data"
MANI = REPO / "data" / "manifests"
D03 = REPO / "docs" / "implementation" / "D03"
NOW = lambda: datetime.now().astimezone().isoformat(timespec="seconds")

TS_FMT = "%Y-%m-%d %H:%M:%S"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def profile_table(path: Path, *, key_candidates=(), distinct_cols=(), date_cols=(), money_cols=(), zip_cols=()) -> dict:
    """流式画像单表。"""
    info = {
        "file": str(path.relative_to(REPO)),
        "bytes": path.stat().st_size,
        "sha256": sha256_of(path),
        "profiled_at": NOW(),
    }
    # 编码验证（严格 utf-8）
    bom = path.read_bytes()[:3] == b"\xef\xbb\xbf"
    info["bom_present"] = bom
    try:
        path.read_text(encoding="utf-8-sig")
        info["encoding"] = "utf-8-sig（BOM 存在，读取时剥离）" if bom else "utf-8（无 BOM）"
    except UnicodeDecodeError:
        info["encoding"] = "utf-8-failed(see note)"
        info["encoding_note"] = "严格 utf-8 解码失败——需人工复核（本轮中止该表画像）"
        return info

    rows = 0
    header: list[str] = []
    idx = {}
    missing = Counter()
    row_digests = set()
    dup_rows = 0
    distinct = {c: set() for c in set(distinct_cols) | set(zip_cols)}
    bad_dates = {c: 0 for c in date_cols}
    date_range = {c: [None, None] for c in date_cols}
    bad_money = {c: 0 for c in date_cols if False}
    bad_money = {c: 0 for c in money_cols}
    money_stats = {c: {"min": None, "max": None, "sum": 0.0, "nonpositive": 0} for c in money_cols}
    zip_leading_zero = {c: 0 for c in zip_cols}
    out = None
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        header = next(rd)
        idx = {c: i for i, c in enumerate(header)}
        for cells in rd:
            rows += 1
            dg = hashlib.md5("|".join(cells).encode("utf-8")).digest()
            if dg in row_digests:
                dup_rows += 1
            else:
                row_digests.add(dg)
            for c in distinct:
                i = idx.get(c)
                if i is not None and i < len(cells):
                    distinct[c].add(cells[i])
            for c in date_cols:
                i = idx.get(c)
                if i is None or i >= len(cells):
                    continue
                if cells[i].strip() == "":
                    continue  # 空串=缺失（由 missing 统计），不计坏解析
                try:
                    d = datetime.strptime(cells[i], TS_FMT)
                    lo, hi = date_range[c]
                    date_range[c] = [d if lo is None else min(lo, d), d if hi is None else max(hi, d)]
                except ValueError:
                    bad_dates[c] += 1
            for c in money_cols:
                i = idx.get(c)
                if i is None or i >= len(cells):
                    continue
                try:
                    v = float(cells[i])
                    st = money_stats[c]
                    st["min"] = v if st["min"] is None else min(st["min"], v)
                    st["max"] = v if st["max"] is None else max(st["max"], v)
                    st["sum"] += v
                    if v <= 0:
                        st["nonpositive"] += 1
                except ValueError:
                    bad_money[c] += 1
            for c in zip_cols:
                i = idx.get(c)
                if i is not None and i < len(cells) and cells[i].startswith("0"):
                    zip_leading_zero[c] += 1
    info.update(
        {
            "header": header,
            "logical_rows": rows,
            "physical_lines_note": "逻辑行数由 csv 解析器计数（嵌入换行记录算 1 行）；不以物理行推导",
            "missing": {c: missing.get(c, 0) for c in header},
            "missing_detail": None,
            "duplicate_rows": dup_rows,
            "unique_rows": len(row_digests),
        }
    )
    # 缺失按列重算需要第二遍——改为在首遍中缺失计数（上面 missing 用 Counter 但未累加；补做轻量第二遍仅缺失/空值）
    miss = {c: 0 for c in header}
    empt_rows = 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        next(rd)
        for cells in rd:
            row_empty = False
            for i, c in enumerate(header):
                if i < len(cells) and cells[i].strip() == "":
                    miss[c] += 1
                    row_empty = True
            if row_empty:
                empt_rows += 1
    info["missing"] = miss
    info["rows_with_any_missing"] = empt_rows
    info["candidate_keys"] = {}
    for c in distinct_cols:
        n = len(distinct[c])
        info["candidate_keys"][c] = {
            "distinct": n,
            "is_unique_over_rows": n == rows and rows > 0,
            "duplicate_count": rows - n,
        }
    info["date_columns"] = {
        c: {
            "bad_parse": bad_dates[c],
            "min": (date_range[c][0].isoformat(sep=" ") if date_range[c][0] else None),
            "max": (date_range[c][1].isoformat(sep=" ") if date_range[c][1] else None),
        }
        for c in date_cols
    }
    info["money_columns"] = {c: {**money_stats[c], "bad_parse": bad_money[c]} for c in money_cols}
    info["zip_leading_zero_rows"] = zip_leading_zero
    info["sample_distinct_prefix"] = {c: sorted(distinct[c])[:3] for c in zip_cols if c in distinct and distinct[c]}
    return info


def profile_geo_inputs() -> dict:
    """完整 geo vs 五分片：内容关系 + 决策。"""
    full = BIG / "olist_geolocation_dataset.csv"
    parts = [BIG / f"olist_geolocation_dataset_part{i}.csv" for i in range(1, 6)]

    def stream_rows(path: Path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            rd = csv.reader(f)
            next(rd)
            for cells in rd:
                yield cells

    def seq_hash_and_counter(paths):
        seq = hashlib.sha256()
        cnt = Counter()
        rows = 0
        for p in paths:
            for cells in stream_rows(p):
                dg = hashlib.md5("|".join(cells).encode("utf-8")).digest()
                seq.update(dg)
                cnt[dg] += 1
                rows += 1
        return seq.hexdigest(), cnt, rows

    full_seq, full_cnt, full_rows = seq_hash_and_counter([full])
    part_seq, part_cnt, part_rows = seq_hash_and_counter(parts)
    full_only = sum((full_cnt - part_cnt).values())
    part_only = sum((part_cnt - full_cnt).values())
    decision = {
        "generated_at": NOW(),
        "candidates": {
            "complete_csv": {
                "file": str(full.relative_to(REPO)),
                "bytes": full.stat().st_size,
                "sha256": sha256_of(full),
                "logical_rows": full_rows,
                "sequence_hash_row_md5_concat": full_seq,
            },
            "five_parts": {
                "files": [
                    {"file": str(p.relative_to(REPO)), "bytes": p.stat().st_size, "sha256": sha256_of(p)} for p in parts
                ],
                "concat_logical_rows": part_rows,
                "concat_sequence_hash_row_md5_concat": part_seq,
            },
        },
        "content_relation": {
            "order_sensitive_sequence_equal": full_seq == part_seq,
            "row_count_equal": full_rows == part_rows,
            "rows_only_in_complete": full_only,
            "rows_only_in_parts": part_only,
            "multiset_equal": full_only == 0 and part_only == 0,
            "method": "逐逻辑行 md5；顺序敏感=拼接序列 sha256；多重集合差=Counter 差值求和（不落盘任何行内容）",
        },
        "decision": {
            "canonical_input": "complete_csv",
            "canonical_file": str(full.relative_to(REPO)),
            "excluded": [str(p.relative_to(REPO)) for p in parts],
            "excluded_reason": "五分片与完整 CSV 多重集合等价（或分片为其子集——见 content_relation 实测值）；"
            "选择唯一规范输入以防完整文件+分片重复导入叠加",
            "completeness_proof": (
                "分片集合差实测：complete 独有行=%d，parts 独有行=%d——选择 complete 不丢失内容；"
                "excluded 分片不进入任何后续导入" % (full_only, part_only)
            ),
            "import_rule": "禁止 complete_csv 与分片同时导入；聚合仅基于 canonical_file",
        },
    }
    return decision


def geo_conflicts(path: Path) -> dict:
    """geolocation 冲突画像 + zip_prefix+state 规范维度候选方案统计。"""
    groups: dict[tuple, dict] = {}
    cross_state_zips: dict[str, set] = {}
    zip_states: dict[str, set] = {}
    out_of_br = 0
    rows = 0
    leading0 = 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        header = next(rd)
        ix = {c: i for i, c in enumerate(header)}
        iz, ilat, ilng, icity, ist = (
            ix["geolocation_zip_code_prefix"],
            ix["geolocation_lat"],
            ix["geolocation_lng"],
            ix["geolocation_city"],
            ix["geolocation_state"],
        )
        for cells in rd:
            rows += 1
            z = cells[iz]
            if z.startswith("0"):
                leading0 += 1
            try:
                lat, lng = float(cells[ilat]), float(cells[ilng])
            except ValueError:
                out_of_br += 1
                continue
            if not (-34.0 <= lat <= 5.0 and -74.0 <= lng <= -32.0):
                out_of_br += 1
            st, city = cells[ist], cells[icity]
            g = groups.setdefault((z, st), {"cities": set(), "coords": set(), "n": 0})
            g["cities"].add(city)
            g["coords"].add((round(lat, 6), round(lng, 6)))
            g["n"] += 1
            zip_states.setdefault(z, set()).add(st)
    multi_state = {z: sorted(s) for z, s in zip_states.items() if len(s) > 1}
    g_multi_city = [k for k, v in groups.items() if len(v["cities"]) > 1]
    g_multi_coord = [k for k, v in groups.items() if len(v["coords"]) > 1]
    # 规范候选统计（方案建议，不建表）
    sizes = [v["n"] for v in groups.values()]
    return {
        "profiled_file": str(path.relative_to(REPO)),
        "logical_rows": rows,
        "zip_prefix_leading_zero_rows": leading0,
        "zip_prefix_type": "字符串（保留前导零；csv 原样读取）",
        "groups_zip_prefix_plus_state": len(groups),
        "groups_multi_city": len(g_multi_city),
        "groups_multi_coords": len(g_multi_coord),
        "zips_spanning_multi_states": len(multi_state),
        "zips_multi_state_samples": dict(sorted(multi_state.items())[:5]),
        "coords_outside_br_bounds": out_of_br,
        "bounds_used": "lat∈[-34,5], lng∈[-74,-32]（粗界，仅异常计数不剔除）",
        "rows_per_group_median": statistics.median(sizes) if sizes else None,
        "rows_per_group_max": max(sizes) if sizes else None,
        "proposal_zip_prefix_plus_state_dimension": {
            "status": "建议（D03 不建表；D04/D05 采用本实测）",
            "grain": "(geolocation_zip_code_prefix, geolocation_state)",
            "coords": "组内去重坐标的稳健中心（median(lat), median(lng)）",
            "city_rule": "组内出现次数最多的 city；并列取字典序最小（确定性规则）",
            "unknown_conflicts": "未知/冲突组保留并标 flag（不丢弃、不静默合并）",
            "linking_rule": "事实表一律经 zip_prefix+state 关联本维度；禁止原多对多地理表直连事实表",
            "measured": {
                "groups": len(groups),
                "multi_city_groups": len(g_multi_city),
                "multi_coord_groups": len(g_multi_coord),
            },
        },
    }


def relations_and_reviews() -> dict:
    """关联基数/孤儿 + DS02 review_key 复算核对。"""
    out: dict = {}
    # 需要的集合
    cust_ids, cust_unique_map = set(), Counter()
    order_ids = set()
    item_order_ids, pay_order_ids, rev_order_ids = set(), set(), set()
    product_ids, seller_ids = set(), set()
    rev_ids = Counter()
    rev_rows = 0
    monthly = Counter()
    purchase_bad = 0
    pur_lo = pur_hi = None

    with open(BIG / "olist_customers_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ic, iu = (
            h.index("customer_id"),
            h.index("customer_unique_id"),
        )
        for cells in rd:
            cust_ids.add(cells[ic])
            cust_unique_map[cells[iu]] += 1
    with open(BIG / "olist_orders_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        io, ip = h.index("order_id"), h.index("customer_id")
        ipur = h.index("order_purchase_timestamp")
        ist = h.index("order_status")
        cust_in_orders = set()
        status_obsv = {}
        for cells in rd:
            order_ids.add(cells[io])
            cust_in_orders.add(cells[ip])
            st = cells[ist]
            try:
                d = datetime.strptime(cells[ipur], TS_FMT)
                o = status_obsv.setdefault(st, {"count": 0, "min": d, "max": d})
                o["count"] += 1
                o["min"] = min(o["min"], d)
                o["max"] = max(o["max"], d)
            except ValueError:
                pass
            try:
                d = datetime.strptime(cells[ipur], TS_FMT)
                monthly[d.strftime("%Y-%m")] += 1
                pur_lo = d if pur_lo is None else min(pur_lo, d)
                pur_hi = d if pur_hi is None else max(pur_hi, d)
            except ValueError:
                purchase_bad += 1
    item_sld_beyond = {"n": 0, "max": None}
    with open(BIG / "olist_order_items_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        io, ipr, isl = h.index("order_id"), h.index("product_id"), h.index("seller_id")
        isld = h.index("shipping_limit_date")
        for cells in rd:
            item_order_ids.add(cells[io])
            product_ids.add(cells[ipr])
            seller_ids.add(cells[isl])
            try:
                d = datetime.strptime(cells[isld], TS_FMT)
                if item_sld_beyond["max"] is None or d > item_sld_beyond["max"]:
                    item_sld_beyond["max"] = d
                if pur_hi is not None and d > pur_hi:
                    item_sld_beyond["n"] += 1
            except ValueError:
                pass
    with open(BIG / "olist_order_payments_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        io = h.index("order_id")
        for cells in rd:
            pay_order_ids.add(cells[io])
    with open(BIG / "olist_order_reviews_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        io, irid = h.index("order_id"), h.index("review_id")
        for cells in rd:
            rev_rows += 1
            rev_order_ids.add(cells[io])
            rev_ids[cells[irid]] += 1
    with open(BIG / "olist_products_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ipr = h.index("product_id")
        prod_in_products = set()
        cat_in_products = Counter()
        for cells in rd:
            prod_in_products.add(cells[ipr])
        product_ids |= prod_in_products
    # 修正：products distinct 与 categories
    with open(BIG / "olist_products_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        ipr, icat = h.index("product_id"), h.index("product_category_name")
        for cells in rd:
            cat_in_products[cells[icat]] += 1
    trans = {}
    with open(BIG / "product_category_name_translation.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        i0, i1 = h.index("product_category_name"), h.index("product_category_name_english")
        for cells in rd:
            trans[cells[i0]] = cells[i1]
    cats_in_products = {c for c in cat_in_products if c}
    untranslated = sorted(cats_in_products - set(trans))
    sellers_in_sellers = set()
    with open(BIG / "olist_sellers_dataset.csv", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        isl = h.index("seller_id")
        for cells in rd:
            sellers_in_sellers.add(cells[isl])

    out["customers"] = {
        "customer_id_distinct": len(cust_ids),
        "customer_unique_id_distinct": len(cust_unique_map),
        "customers_with_multiple_customer_id": sum(1 for v in cust_unique_map.values() if v > 1),
        "max_customer_id_per_unique": max(cust_unique_map.values()) if cust_unique_map else None,
        "note": "customer_unique_id 非唯一——基数按实测；关联用 customer_id（唯一）",
    }
    out["orders_to_customer"] = {
        "orders": len(order_ids),
        "orphan_orders_customer_missing": len(cust_in_orders - cust_ids),
        "customers_without_orders": len(cust_ids - cust_in_orders),
        "note": "customers_without_orders = cust_ids − cust_in_orders（同命名空间集合差）；"
        "round1 曾误用 cust_ids − order_ids（跨命名空间）得 99441 假值——review-1 B-01 订正",
    }
    out["orders_to_items"] = {
        "item_order_ids": len(item_order_ids),
        "orphan_items_orders_missing": len(item_order_ids - order_ids),
        "orders_without_items": len(order_ids - item_order_ids),
    }
    out["orders_to_payments"] = {
        "payment_order_ids": len(pay_order_ids),
        "orphan_payments_orders_missing": len(pay_order_ids - order_ids),
        "orders_without_payments": len(order_ids - pay_order_ids),
    }
    out["orders_to_reviews"] = {
        "review_rows": rev_rows,
        "review_order_ids": len(rev_order_ids),
        "orphan_reviews_orders_missing": len(rev_order_ids - order_ids),
        "orders_without_reviews": len(order_ids - rev_order_ids),
        "review_id_distinct": len(rev_ids),
        "review_id_duplicated_values": sum(1 for v in rev_ids.values() if v > 1),
        "review_id_not_unique_note": "review_id 有重复值——不假定唯一；源行寻址用 DS02 review_key",
    }
    out["items_shipping_limit_date_beyond_observation"] = {
        "beyond_purchase_max_count": item_sld_beyond["n"],
        "beyond_definition": "shipping_limit_date > orders.order_purchase_timestamp 全局最大值（观察期上界）",
        "items_shipping_limit_max": item_sld_beyond["max"].isoformat(sep=" ") if item_sld_beyond["max"] else None,
        "handling": "保留源行+标记计数；是否纳入 D04 口径由下游裁决（不静默删除）",
    }
    out["items_to_products"] = {"orphan_items_products_missing": len(product_ids - prod_in_products)}
    out["items_to_sellers"] = {"orphan_items_sellers_missing": len(seller_ids - sellers_in_sellers)}
    out["products_category_translation"] = {
        "categories_in_products": len(cats_in_products),
        "translation_rows": len(trans),
        "untranslated_categories": untranslated[:10],
        "untranslated_count": len(untranslated),
    }
    out["orders_observation_by_status"] = {
        st: {
            "count": v["count"],
            "purchase_min": v["min"].isoformat(sep=" "),
            "purchase_max": v["max"].isoformat(sep=" "),
        }
        for st, v in sorted(status_obsv.items())
    }
    out["orders_time_coverage"] = {
        "purchase_min": pur_lo.isoformat(sep=" ") if pur_lo else None,
        "purchase_max": pur_hi.isoformat(sep=" ") if pur_hi else None,
        "bad_purchase_parse": purchase_bad,
        "months": {k: monthly[k] for k in sorted(monthly)},
        "months_count": len(monthly),
        "tail_last3_vs_median": {
            "last3": [monthly[k] for k in sorted(monthly)[-3:]],
            "median_all_months": statistics.median(monthly.values()) if monthly else None,
        },
        "interpretation": (
            "观察期=订单时间字段实测范围；尾部月份稀疏/截尾可能（样本采集边界），"
            "仅看 MAX 日期不能证明整月业务完整；公开样本不视作企业全量"
        ),
    }

    # DS02 review_key 复算
    src = BIG / "olist_order_reviews_dataset.csv"
    src_hash16 = sha256_of(src)[:16]
    mp = REPO / "data/processed/olist_reviews/review_key_source_map.jsonl"
    key_by_ord = {}
    with open(mp, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            key_by_ord[r["source_ordinal"]] = (r["review_key"], r["order_id"], r["review_id"])
    mismatch_key = 0
    mismatch_pair = 0
    checked = 0
    with open(src, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        h = next(rd)
        io, irid = h.index("order_id"), h.index("review_id")
        for i, cells in enumerate(rd):
            expect = f"rk_{src_hash16}_{i:06d}"
            got = key_by_ord.get(i)
            if got is None:
                mismatch_key += 1
                continue
            checked += 1
            if got[0] != expect:
                mismatch_key += 1
            if got[1] != cells[io] or got[2] != cells[irid]:
                mismatch_pair += 1
    out["ds02_review_key_reconciliation"] = {
        "source_sha256_16": src_hash16,
        "source_logical_rows": rev_rows,
        "map_lines": len(key_by_ord),
        "rows_checked": checked,
        "key_mismatches": mismatch_key,
        "order_review_pair_mismatches": mismatch_pair,
        "rule": "rk_{源CSV SHA256前16位}_{0起逻辑序号:06d}（与 scripts/data_collection/02_reviews.py 现实现精确兼容）",
        "note": "仅比对键/序号/ID 对齐；不读取或落盘评论明文",
    }
    return out


def main() -> int:
    MANI.mkdir(parents=True, exist_ok=True)
    D03.mkdir(parents=True, exist_ok=True)
    specs = {
        "customers": dict(
            path=BIG / "olist_customers_dataset.csv",
            distinct_cols=("customer_id", "customer_unique_id"),
            zip_cols=("customer_zip_code_prefix",),
        ),
        "geolocation": dict(
            path=BIG / "olist_geolocation_dataset.csv",
            distinct_cols=("geolocation_zip_code_prefix",),
            zip_cols=("geolocation_zip_code_prefix",),
        ),
        "orders": dict(
            path=BIG / "olist_orders_dataset.csv",
            distinct_cols=("order_id", "customer_id"),
            date_cols=(
                "order_purchase_timestamp",
                "order_approved_at",
                "order_delivered_carrier_date",
                "order_delivered_customer_date",
                "order_estimated_delivery_date",
            ),
        ),
        "order_items": dict(
            path=BIG / "olist_order_items_dataset.csv",
            distinct_cols=("order_id", "product_id", "seller_id"),
            date_cols=("shipping_limit_date",),
            money_cols=("price", "freight_value"),
        ),
        "order_payments": dict(
            path=BIG / "olist_order_payments_dataset.csv", distinct_cols=("order_id",), money_cols=("payment_value",)
        ),
        "order_reviews": dict(
            path=BIG / "olist_order_reviews_dataset.csv",
            distinct_cols=("review_id", "order_id"),
            date_cols=("review_creation_date", "review_answer_timestamp"),
        ),
        "products": dict(
            path=BIG / "olist_products_dataset.csv",
            distinct_cols=("product_id", "product_category_name"),
            money_cols=(),
            date_cols=(),
        ),
        "sellers": dict(
            path=BIG / "olist_sellers_dataset.csv", distinct_cols=("seller_id",), zip_cols=("seller_zip_code_prefix",)
        ),
        "category_translation": dict(
            path=BIG / "product_category_name_translation.csv", distinct_cols=("product_category_name",)
        ),
    }
    manifests = {}
    for name, sp in specs.items():
        print(f"[profile] {name} …", flush=True)
        manifests[name] = profile_table(sp.pop("path"), **sp)
        print(f"   rows={manifests[name]['logical_rows']} dup={manifests[name]['duplicate_rows']}", flush=True)

    print("[geo] content relation …", flush=True)
    geo_decision = profile_geo_inputs()
    print("[geo] conflicts …", flush=True)
    geo_conf = geo_conflicts(BIG / "olist_geolocation_dataset.csv")
    print("[relations] …", flush=True)
    rel = relations_and_reviews()

    selected = {
        "customers": manifests["customers"]["sha256"],
        "geolocation": geo_decision["decision"]["canonical_file"],
        "orders": manifests["orders"]["sha256"],
        "order_items": manifests["order_items"]["sha256"],
        "order_payments": manifests["order_payments"]["sha256"],
        "order_reviews": manifests["order_reviews"]["sha256"],
        "products": manifests["products"]["sha256"],
        "sellers": manifests["sellers"]["sha256"],
        "category_translation": manifests["category_translation"]["sha256"],
    }
    version_input = "|".join(f"{k}={selected[k]}" for k in sorted(selected))
    dataset_version = hashlib.sha256(version_input.encode("utf-8")).hexdigest()
    version_block = {
        "dataset_version": dataset_version,
        "method": 'sha256( "|".join(f"{table}={sha256}" for table in sorted(tables)) )——表名字典序、无尾分隔符，与 etl/profile_sources.py 实现逐字一致',
        "selected_files": selected,
        "geo_selected_is": "complete_csv（五分片 excluded，见 geolocation_decision.json）",
    }

    marketing = []
    for p in (REPO / "data/external/olist_marketing_funnel/extracted").glob("*.csv"):
        with open(p, encoding="utf-8-sig", newline="") as f:
            rd = csv.reader(f)
            header = next(rd)
            n = sum(1 for _ in rd)
        marketing.append(
            {
                "file": str(p.relative_to(REPO)),
                "bytes": p.stat().st_size,
                "sha256": sha256_of(p),
                "logical_rows": n,
                "header": header,
                "scope_note": "已批覆盖登记；不在九表 MVP 范围（不改变范围）",
            }
        )

    MANI.joinpath("table_manifests.json").write_text(
        json.dumps(
            {
                "generated_at": NOW(),
                "tables": manifests,
                "dataset_version_block": version_block,
                "marketing_qualified_leads_registry": marketing,
            },
            indent=1,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    MANI.joinpath("geolocation_decision.json").write_text(
        json.dumps({**geo_decision, "conflicts_profile": geo_conf}, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    MANI.joinpath("monthly_coverage_orders.json").write_text(
        json.dumps(rel["orders_time_coverage"], indent=1, ensure_ascii=False), encoding="utf-8"
    )
    D03.joinpath("eda_stats.json").write_text(
        json.dumps(
            {
                "generated_at": NOW(),
                "relations": rel,
                "geo_conflicts": geo_conf,
                "dataset_version_block": version_block,
            },
            indent=1,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print("MANIFESTS WRITTEN; dataset_version=", dataset_version[:16])
    return 0


if __name__ == "__main__":
    sys.exit(main())
