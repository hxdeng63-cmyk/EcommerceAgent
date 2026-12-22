"""Item 02 — Olist 原始客户评论提取、清洗与订单上下文关联（可重跑）。

职责边界（只做第 02 项）：
  1. 来源核验：联网核对 Olist 官方 brazilian-ecommerce 数据集页与官方匿名 metadata API
     （发布者/版本/许可），保存原始响应证据；本项不下载该数据集——输入为本项目既有只读九表。
  2. 输入台账：六张只读输入（reviews/orders/customers/order_items/products/category_translation）
     的 SHA256/字节/字段/实测行数。
  3. review_key：源文件 hash 前缀 + 逻辑记录序号，稳定可重算；保留源 review_id（不预设全局唯一），
     保存 review_key→源行映射；重复ID/完全重复/冲突仅计数与标记，不随机丢记录。
  4. 清洗：Unicode NFC、空白规范化、标题/正文缺失 flag、评分有效性、明显个人信息脱敏
     （email/url/cpf/phone，规则内建，不调用 LLM，不向模型批量发送原文）；
     空正文不当中性情感；不生成虚构译文/主题/投诉事实，后续加工字段显式标记 null。
  5. 关联：先按 order_id 聚合 items 上下文，再接订单/客户/商品类别；
     每条 review_key 恰一行（无扇出），输出 seller/product/category 列表，不做归责。
  6. 时间：配送超时按自然日比较（实际 vs 预计，正=迟到）；时长按秒/小时精确计算；
     缺失/非法时间标 flag/NULL，不补造日期。ID/邮编保字符串，金额 Decimal 后以字符串保真。

纪律（沿用第 01 项退修教训）：
  - validate-only 不联网，来源元数据自本地已保存证据恢复，获取时刻与校验时刻分开。
  - 持久化 URL 一律脱敏（查询值不入盘），响应头白名单，异常只记类型名。
  - 清单不含报告自身 hash（不自引用）。不做无条件许可合规保证。
  - 只写 data/processed/olist_reviews/ 与本脚本；只读 big_data/*.csv。

用法（仓库根目录）：
  .venv/Scripts/python.exe scripts/data_collection/02_reviews.py
  .venv/Scripts/python.exe scripts/data_collection/02_reviews.py --validate-only
"""

from __future__ import annotations

import argparse
import hashlib

# ---- 复用第 01 项脚本中经实测与独立审批验证的函数（不改动 01 文件） ----
import importlib.util
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd
import requests

_spec = importlib.util.spec_from_file_location(
    "collect01", str(Path(__file__).resolve().parent / "01_marketing_funnel.py")
)
m01 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m01)

now_cn = m01.now_cn
sha256_of = m01.sha256_of
extract_page_evidence = m01.extract_page_evidence
sanitize_url = m01.sanitize_url
safe_exc_type = m01.safe_exc_type
load_csv_strict = m01.load_csv_strict
pct = m01.pct
UA = m01.UA
REQUEST_TIMEOUT = m01.REQUEST_TIMEOUT
SAFE_RESPONSE_HEADERS = m01.SAFE_RESPONSE_HEADERS

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "data" / "processed" / "olist_reviews"
META_DIR = OUT_DIR / "metadata"
REPORT_PATH = OUT_DIR / "validation_report.json"

SOURCE_PAGE_URL = "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce"
SOURCE_API_URL = "https://www.kaggle.com/api/v1/datasets/view/olistbr/brazilian-ecommerce"
SOURCE_DOWNLOAD_URL = "https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce"
SOURCE_SLUG = "olistbr/brazilian-ecommerce"

BIG_DATA = REPO_ROOT / "big_data"
INPUTS = {
    "reviews": BIG_DATA / "olist_order_reviews_dataset.csv",
    "orders": BIG_DATA / "olist_orders_dataset.csv",
    "customers": BIG_DATA / "olist_customers_dataset.csv",
    "order_items": BIG_DATA / "olist_order_items_dataset.csv",
    "products": BIG_DATA / "olist_products_dataset.csv",
    "category_translation": BIG_DATA / "product_category_name_translation.csv",
}

REVIEWS_JSONL = OUT_DIR / "reviews_context.jsonl"
SOURCE_MAP_JSONL = OUT_DIR / "review_key_source_map.jsonl"
SAMPLES_JSONL = OUT_DIR / "qa_samples.jsonl"

ATTEMPTS: list[dict] = []


def log(msg: str) -> None:
    print(f"[02 {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def record_attempt(purpose, url, ok, status=None, detail="", evidence=""):
    ATTEMPTS.append(
        {
            "purpose": purpose,
            "url": url,
            "ok": bool(ok),
            "http_status": status,
            "detail": detail,
            "evidence_path": evidence,
            "at": now_cn(),
        }
    )
    log(f"{'OK ' if ok else 'FAIL'} {purpose}: {url} status={status} {detail}")


# ---------------------------------------------------------------- 来源证据（仅元数据，不下载数据集）


def save_acquisition_index(artifacts: dict) -> None:
    (META_DIR / "acquisition.json").write_text(
        json.dumps({"artifacts": artifacts, "saved_at": now_cn()}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def fetch_source_metadata() -> bool:
    """抓取官方页面与官方匿名 metadata API（仅元数据核验；不下载数据集文件）。"""
    artifacts: dict = {}
    ok_all = True
    try:
        resp = requests.get(SOURCE_PAGE_URL, headers=UA, timeout=REQUEST_TIMEOUT)
        html_path = META_DIR / "kaggle_page.html"
        html_path.write_text(resp.text, encoding="utf-8")
        artifacts["kaggle_page.html"] = {
            "fetched_at": now_cn(),
            "status_code": resp.status_code,
            "bytes": len(resp.text),
            "final_url": sanitize_url(resp.url),
        }
        record_attempt(
            "dataset_page_metadata_fetch",
            SOURCE_PAGE_URL,
            resp.status_code == 200,
            resp.status_code,
            f"{len(resp.text)} chars",
            str(html_path.relative_to(REPO_ROOT)),
        )
        ok_all &= resp.status_code == 200
    except Exception as exc:
        err = META_DIR / "kaggle_page_fetch_error.txt"
        err.write_text(
            f"{now_cn()}\nURL: {SOURCE_PAGE_URL}\nexception_type: {safe_exc_type(exc)}\n"
            f"note: 异常详情已舍弃，不持久化。\n",
            encoding="utf-8",
        )
        record_attempt(
            "dataset_page_metadata_fetch",
            SOURCE_PAGE_URL,
            False,
            None,
            f"exception_type={safe_exc_type(exc)}",
            str(err.relative_to(REPO_ROOT)),
        )
        ok_all = False

    try:
        resp = requests.get(SOURCE_API_URL, headers=UA, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 200 and "application/json" in resp.headers.get("Content-Type", ""):
            api_path = META_DIR / "kaggle_api_view.json"
            api_path.write_text(resp.text, encoding="utf-8")
            artifacts["kaggle_api_view.json"] = {
                "fetched_at": now_cn(),
                "status_code": 200,
                "bytes": len(resp.text),
                "final_url": sanitize_url(resp.url),
            }
            record_attempt(
                "metadata_api_view",
                SOURCE_API_URL,
                True,
                200,
                f"{len(resp.text)} chars",
                str(api_path.relative_to(REPO_ROOT)),
            )
        else:
            err = META_DIR / "kaggle_api_view_error.txt"
            err.write_text(
                f"{now_cn()}\nURL: {SOURCE_API_URL}\nhttp_status: {int(resp.status_code)}\n"
                f"error_type: http_non_200\nnote: 响应正文未读取、未持久化。\n",
                encoding="utf-8",
            )
            record_attempt(
                "metadata_api_view",
                SOURCE_API_URL,
                False,
                int(resp.status_code),
                "error_type=http_non_200",
                str(err.relative_to(REPO_ROOT)),
            )
            ok_all = False
    except Exception as exc:
        err = META_DIR / "kaggle_api_view_error.txt"
        err.write_text(
            f"{now_cn()}\nURL: {SOURCE_API_URL}\nexception_type: {safe_exc_type(exc)}\n"
            f"note: 异常详情已舍弃，不持久化。\n",
            encoding="utf-8",
        )
        record_attempt(
            "metadata_api_view",
            SOURCE_API_URL,
            False,
            None,
            f"exception_type={safe_exc_type(exc)}",
            str(err.relative_to(REPO_ROOT)),
        )
        ok_all = False

    save_acquisition_index(artifacts)
    return ok_all


def restore_source_from_evidence() -> dict:
    """validate-only：自本地已保存官方证据恢复来源块；获取时刻取自 acquisition.json。"""
    restored_from: list[str] = []
    acq_path = META_DIR / "acquisition.json"
    acq = {}
    if acq_path.exists():
        try:
            acq = json.loads(acq_path.read_text(encoding="utf-8")).get("artifacts", {})
            restored_from.append(str(acq_path.relative_to(REPO_ROOT)))
        except Exception:
            acq = {}

    page_meta, jsonld = {"extracted_fields": {}, "restored": True}, []
    html_path = META_DIR / "kaggle_page.html"
    if html_path.exists():
        extracted = extract_page_evidence(html_path.read_text(encoding="utf-8"))
        page_meta = {
            "extracted_fields": extracted["extracted_fields"],
            "jsonld": extracted["jsonld"],
            "restored_from_snapshot": True,
            "acquired_at": acq.get("kaggle_page.html", {}).get("fetched_at"),
        }
        jsonld = extracted["jsonld"]
        restored_from.append(str(html_path.relative_to(REPO_ROOT)))

    api_meta = {"selected_fields": {}, "restored": True}
    api_path = META_DIR / "kaggle_api_view.json"
    if api_path.exists():
        try:
            payload = json.loads(api_path.read_text(encoding="utf-8"))
            api_meta = {
                "selected_fields": {
                    k: payload[k]
                    for k in (
                        "title",
                        "id",
                        "ref",
                        "currentVersionNumber",
                        "lastUpdated",
                        "licenseName",
                        "ownerName",
                        "ownerRef",
                        "creatorName",
                        "totalBytes",
                    )
                    if k in payload
                },
                "restored_from_saved_response": True,
                "acquired_at": acq.get("kaggle_api_view.json", {}).get("fetched_at"),
                "saved_response_path": str(api_path.relative_to(REPO_ROOT)),
            }
            restored_from.append(str(api_path.relative_to(REPO_ROOT)))
        except Exception:
            api_meta = {"selected_fields": {}, "restored_failed": True}

    return {
        "canonical_urls": {
            "dataset_page": SOURCE_PAGE_URL,
            "metadata_api_view": SOURCE_API_URL,
            "download_endpoint_not_used": SOURCE_DOWNLOAD_URL,
        },
        "publisher_expected": "olistbr (Olist)",
        "page_metadata": page_meta["extracted_fields"],
        "jsonld": jsonld,
        "metadata_api": api_meta,
        "network_attempts": [],
        "download_strategy_used": [
            {
                "path": "validate_only_local_evidence_restored",
                "restored_from": restored_from,
                "validated_at": now_cn(),
                "note": "本项未下载数据集（输入为项目既有只读九表）；来源元数据自本地证据恢复，"
                "获取时刻取自 acquisition.json，与本次校验时刻分开。",
            }
        ],
        "evidence_present": bool(restored_from),
    }


# ---------------------------------------------------------------- 清洗规则


RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RE_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
RE_CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
RE_PHONE = re.compile(r"(?:\+55\s?)?\(?\d{2}\)?\s?\d{4,5}[-\s]?\d{4}")


def normalize_text(raw: str) -> str:
    """NFC + 外层去空白 + \\r 统一 + 连续空格折叠；不做翻译/主题推断。"""
    if not raw:
        return ""
    s = unicodedata.normalize("NFC", raw)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def mask_pii_row(text: str) -> tuple[str, Counter]:
    """单行脱敏并计数；顺序 url→email→cpf→phone（正则与口径一致，phone 不吞前述标记）。"""
    counters: Counter = Counter()
    if not text:
        return text, counters
    out, n = RE_URL.subn("[url]", text)
    counters["url"] += n
    out, n = RE_EMAIL.subn("[email]", out)
    counters["email"] += n
    out, n = RE_CPF.subn("[cpf]", out)
    counters["cpf"] += n
    out, n = RE_PHONE.subn("[phone]", out)
    counters["phone"] += n
    return out, counters


def parse_ts(series: pd.Series) -> tuple[pd.Series, dict]:
    """按列解析时间：空白→missing，非空白不可解析→invalid；返回解析结果与计数。"""
    blank = series.str.strip() == ""
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    parsed.loc[~blank] = pd.to_datetime(series[~blank], errors="coerce", format="mixed")
    invalid = (~blank) & parsed.isna()
    counts = {"missing": int(blank.sum()), "invalid": int(invalid.sum()), "valid": int(parsed.notna().sum())}
    return parsed, counts


def iso_or_none(ts) -> str | None:
    return ts.isoformat(sep=" ") if pd.notna(ts) else None


# ---------------------------------------------------------------- 主构建


def main() -> int:
    parser = argparse.ArgumentParser(description="Item 02 reviews extract+clean+join")
    parser.add_argument("--validate-only", action="store_true", help="不联网；来源元数据自本地已保存证据恢复")
    parser.add_argument("--json-out", default=str(REPORT_PATH))
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    META_DIR.mkdir(parents=True, exist_ok=True)

    if args.validate_only:
        source = restore_source_from_evidence()
    else:
        fetched = fetch_source_metadata()
        source = restore_source_from_evidence()
        source["network_attempts"] = list(ATTEMPTS)
        source["fetch_ok"] = fetched

    # 来源证据可用性：网络新取成功 或 本地已有证据
    evidence_ok = bool(source.get("page_metadata", {}).get("license_name")) and bool(
        source.get("metadata_api", {}).get("selected_fields")
    )

    # ---- 输入台账 ----
    frames: dict[str, pd.DataFrame] = {}
    inputs_block: dict[str, dict] = {}
    for name, path in INPUTS.items():
        if not path.exists():
            log(f"BLOCKED: 缺少只读输入 {path}")
            report = {
                "item": "02_reviews",
                "generated_at": now_cn(),
                "verification_date": "2026-12-02 (Asia/Shanghai)",
                "status": "blocked",
                "blocked_reason": f"缺少只读输入 {path}",
            }
            Path(args.json_out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            return 2
        df = load_csv_strict(path)
        frames[name] = df
        inputs_block[name] = {
            "path": str(path.relative_to(REPO_ROOT)),
            "bytes": path.stat().st_size,
            "sha256": sha256_of(path),
            "columns": list(df.columns),
            "rows_excluding_header": int(len(df)),
        }
        log(f"输入 {name}: {len(df)} 行, sha256 {inputs_block[name]['sha256'][:16]}…")

    reviews = frames["reviews"]
    orders = frames["orders"]
    customers = frames["customers"]
    items = frames["order_items"]
    products = frames["products"]
    translation = frames["category_translation"]

    # ---- review_key 与源行映射（保留源 review_id，不预设唯一） ----
    src_hash16 = inputs_block["reviews"]["sha256"][:16]
    ordinals = range(len(reviews))
    review_keys = [f"rk_{src_hash16}_{i:06d}" for i in ordinals]
    reviews = reviews.assign(_ordinal=list(ordinals), review_key=review_keys)

    id_counts = reviews["review_id"].value_counts()
    dup_ids = set(id_counts[id_counts > 1].index)
    row_sig = reviews.apply(
        lambda r: hashlib.sha256(
            "|".join(str(r[c]) for c in reviews.columns if c not in ("_ordinal", "review_key")).encode("utf-8")
        ).hexdigest(),
        axis=1,
    )
    sig_counts = Counter(row_sig)
    full_dup_rows = int(sum(c for s, c in sig_counts.items() if c > 1))
    id_conflict_groups = 0
    id_multi_order = 0
    for rid in dup_ids:
        sub = reviews.loc[reviews["review_id"] == rid]
        if sub["order_id"].nunique() > 1:
            id_multi_order += 1
        if row_sig[sub.index].nunique() > 1:
            id_conflict_groups += 1

    # ---- 文本清洗与 PII 脱敏 ----
    title_norm = reviews["review_comment_title"].map(normalize_text)
    msg_norm = reviews["review_comment_message"].map(normalize_text)
    title_pairs = title_norm.map(mask_pii_row)
    msg_pairs = msg_norm.map(mask_pii_row)
    title_masked = title_pairs.map(lambda t: t[0])
    msg_masked = msg_pairs.map(lambda t: t[0])
    pii_masked = Counter()
    for (c,) in [(t[1],) for t in title_pairs] + [(t[1],) for t in msg_pairs]:
        pii_masked.update(c)
    rows_with_pii_masked = int(
        sum(
            1
            for tc, mc in zip(title_pairs, msg_pairs, strict=False)
            if sum(tc[1].values()) > 0 or sum(mc[1].values()) > 0
        )
    )

    has_title = title_masked.str.len() > 0
    has_msg = msg_masked.str.len() > 0

    # ---- 评分有效性 ----
    def parse_score(v: str):
        v = v.strip()
        if v == "":
            return None, "missing"
        try:
            n = int(v)
        except ValueError:
            return None, "invalid"
        return (n, "valid") if 1 <= n <= 5 else (None, "invalid")

    score_parsed = reviews["review_score"].map(parse_score)
    score_val = score_parsed.map(lambda t: t[0])
    score_status = score_parsed.map(lambda t: t[1])
    score_dist = Counter(int(s) for s in score_val if s is not None)

    # ---- 评价时间 ----
    creation_ts, creation_counts = parse_ts(reviews["review_creation_date"])
    answer_ts, answer_counts = parse_ts(reviews["review_answer_timestamp"])

    # ---- 订单上下文（先聚合 items，防扇出） ----
    o_ts = {}
    o_ts_counts: dict[str, dict] = {}
    o_ts_invalid_orders: dict[str, set] = {}
    for col in (
        "order_purchase_timestamp",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ):
        p, c = parse_ts(orders[col])
        o_ts[col] = p
        o_ts_counts[col] = c
        o_ts_invalid_orders[col] = set(orders.loc[p.isna() & (orders[col].str.strip() != ""), "order_id"])
    order_info: dict[str, dict] = {}
    _idx = zip(
        orders["order_id"],
        orders["customer_id"],
        orders["order_status"],
        o_ts["order_purchase_timestamp"],
        o_ts["order_delivered_carrier_date"],
        o_ts["order_delivered_customer_date"],
        o_ts["order_estimated_delivery_date"],
        strict=False,
    )
    for oid, cust_id, status_v, p, c_v, d, e in _idx:
        order_info[oid] = {
            "order_status": status_v,
            "customer_id": cust_id,
            "purchase": p,
            "carrier": c_v,
            "delivered": d,
            "estimated": e,
        }
    cust_state = dict(zip(customers["customer_id"], customers["customer_state"], strict=False))
    cust_city = dict(zip(customers["customer_id"], customers["customer_city"], strict=False))
    cust_zip = dict(zip(customers["customer_id"], customers["customer_zip_code_prefix"], strict=False))

    prod_cat = dict(zip(products["product_id"], products["product_category_name"], strict=False))
    trans = dict(zip(translation["product_category_name"], translation["product_category_name_english"], strict=False))

    agg: dict[str, dict] = {}
    for r in items.itertuples():
        a = agg.setdefault(
            r.order_id,
            {
                "sellers": set(),
                "products": set(),
                "cats_pt": set(),
                "item_rows": 0,
                "price": Decimal("0"),
                "freight": Decimal("0"),
            },
        )
        a["sellers"].add(r.seller_id)
        a["products"].add(r.product_id)
        a["item_rows"] += 1
        cat_pt = prod_cat.get(r.product_id, "")
        if cat_pt:
            a["cats_pt"].add(cat_pt)
        try:
            a["price"] += Decimal(str(r.price).strip())
        except (InvalidOperation, AttributeError):
            pass
        try:
            a["freight"] += Decimal(str(r.freight_value).strip())
        except (InvalidOperation, AttributeError):
            pass

    multi_seller_orders = {oid for oid, a in agg.items() if len(a["sellers"]) > 1}
    # 源表直算：每个多商家订单的评论行数分布（退修 R1——1,278≠每单一评，总数相同是巧合）
    ms_review_dist: Counter = Counter()
    for oid in multi_seller_orders:
        ms_review_dist[int((reviews["order_id"] == oid).sum())] += 1

    # ---- 逐条构建（每 review_key 一行） ----
    ts_flag_counts = {
        "creation": creation_counts,
        "answer": answer_counts,
    }
    ctx_missing = Counter()  # 评论上下文粒度：匹配订单该时间列缺失的评论行数
    ctx_invalid = Counter()  # 评论上下文粒度：匹配订单该时间列解析非法的评论行数
    delay_computed = delay_null = 0
    dur_computed = dur_null = 0
    matched_rows = unmatched_rows = 0
    customer_unmatched = 0
    cat_missing_orders = set()
    out_records: list[dict] = []

    for i, r in enumerate(reviews.itertuples()):
        oid = r.order_id
        info = order_info.get(oid)
        matched = info is not None
        matched_rows += int(matched)
        unmatched_rows += int(not matched)
        _sv = score_val.iloc[i]
        score_native = int(_sv) if _sv is not None and not pd.isna(_sv) else None

        context = None
        timeliness = None
        if matched:
            for key, col in (
                ("purchase", "order_purchase_timestamp"),
                ("carrier", "order_delivered_carrier_date"),
                ("delivered", "order_delivered_customer_date"),
                ("estimated", "order_estimated_delivery_date"),
            ):
                if oid in o_ts_invalid_orders[col]:
                    ctx_invalid[col] += 1
                elif pd.isna(info[key]):
                    ctx_missing[col] += 1
            cust_id = info["customer_id"]
            if cust_id not in cust_state:
                customer_unmatched += 1
            a = agg.get(oid)
            cats_en = sorted({trans[c] for c in a["cats_pt"] if c in trans}) if a else []
            cats_pt = sorted(a["cats_pt"]) if a else []
            if a and (a["cats_pt"] - set(trans)):
                cat_missing_orders.add(oid)
            context = {
                "granularity": "order",
                "order_status": info["order_status"],
                "order_purchase_timestamp": iso_or_none(info["purchase"]),
                "order_delivered_carrier_date": iso_or_none(info["carrier"]),
                "order_delivered_customer_date": iso_or_none(info["delivered"]),
                "order_estimated_delivery_date": iso_or_none(info["estimated"]),
                "customer_state": cust_state.get(cust_id),
                "customer_city": cust_city.get(cust_id),
                "customer_zip_code_prefix": cust_zip.get(cust_id),
                "seller_ids": sorted(a["sellers"]) if a else [],
                "product_ids": sorted(a["products"]) if a else [],
                "categories_pt": cats_pt,
                "categories_en": cats_en,
                "item_rows": a["item_rows"] if a else 0,
                "price_total": str(a["price"]) if a else None,
                "freight_total": str(a["freight"]) if a else None,
                "attribution_note": "订单级评价，不归责到具体 seller/product/category",
            }
            delivered, estimated, purchase = info["delivered"], info["estimated"], info["purchase"]
            delay = None
            if pd.notna(delivered) and pd.notna(estimated):
                delay = (delivered.date() - estimated.date()).days  # 自然日差；正=实际晚于预计
                delay_computed += 1
            else:
                delay_null += 1
            duration_hours = None
            if pd.notna(delivered) and pd.notna(purchase):
                duration_hours = round((delivered - purchase).total_seconds() / 3600.0, 3)
                dur_computed += 1
            else:
                dur_null += 1
            timeliness = {
                "delay_calendar_days": delay,
                "delivery_duration_hours": duration_hours,
                "definitions": {
                    "delay_calendar_days": "实际送达日 - 预计送达日（自然日，正=迟到）；缺失任一端为 null",
                    "delivery_duration_hours": "实际送达时刻 - 下单时刻（小时，精确秒换算）；缺失任一端为 null",
                },
            }

        rec = {
            "review_key": r.review_key,
            "review_id": r.review_id,
            "order_id": oid,
            "review_score": score_native,
            "review_score_flag": score_status.iloc[i],
            "review_creation_date": iso_or_none(creation_ts.iloc[i]),
            "review_answer_timestamp": iso_or_none(answer_ts.iloc[i]),
            "text": {
                "title": title_masked.iloc[i] if has_title.iloc[i] else None,
                "message": msg_masked.iloc[i] if has_msg.iloc[i] else None,
                "has_title": bool(has_title.iloc[i]),
                "has_message": bool(has_msg.iloc[i]),
                "note": "空正文仅表示无评论文本，不代表中性情感；未做翻译/主题/投诉分类（未加工=null）",
                "translation": None,
                "topics": None,
                "complaint_category": None,
            },
            "flags": {
                "review_id_duplicated": r.review_id in dup_ids,
                "full_duplicate_row": bool(sig_counts[row_sig.iloc[i]] > 1),
                "review_id_conflict_group": (
                    r.review_id in dup_ids and row_sig[reviews.index[reviews["review_id"] == r.review_id]].nunique() > 1
                ),
                "order_matched": matched,
                "customer_matched": matched and info["customer_id"] in cust_state,
            },
            "order_context": context,
            "timeliness": timeliness,
            "processing": {
                "text_rules": "NFC + 去首尾空白 + \\r 统一 + 连续空格折叠 + PII 脱敏([url]/[email]/[cpf]/[phone])"
            },
        }
        out_records.append(rec)

    # ---- 落盘 JSONL ----
    with open(REVIEWS_JSONL, "w", encoding="utf-8") as f:
        for rec in out_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with open(SOURCE_MAP_JSONL, "w", encoding="utf-8") as f:
        for i, r in enumerate(reviews.itertuples()):
            f.write(
                json.dumps(
                    {
                        "review_key": r.review_key,
                        "source_ordinal": i,
                        "review_id": r.review_id,
                        "order_id": r.order_id,
                        "review_id_duplicated": r.review_id in dup_ids,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

    # ---- QA 抽样（确定性抽样；样本内长文本截断 200 字符，仅样本文件如此） ----
    def trunc(v, n=200):
        return v[:n] + "…" if isinstance(v, str) and len(v) > n else v

    samples = []
    full_pool = [
        rec
        for rec in out_records
        if rec["flags"]["order_matched"]
        and rec["text"]["has_message"]
        and rec["review_score_flag"] == "valid"
        and rec["order_context"]["item_rows"] > 0
        and rec["order_context"]["customer_state"] is not None
    ]
    for rec in full_pool[:6]:
        samples.append({"sample_type": "valid_full_context", "record": _sample(rec, trunc)})
    multi_keys = [
        rec
        for rec in out_records
        if rec["flags"]["order_matched"] and rec["order_context"] and len(rec["order_context"]["seller_ids"]) > 1
    ][:4]
    for rec in multi_keys:
        samples.append({"sample_type": "multi_seller_order_no_fanout", "record": _sample(rec, trunc)})
    unmatched_sample = [rec for rec in out_records if not rec["flags"]["order_matched"]][:2]
    for rec in unmatched_sample:
        samples.append({"sample_type": "order_unmatched", "record": _sample(rec, trunc)})
    empty_text = [rec for rec in out_records if not rec["text"]["has_message"] and not rec["text"]["has_title"]][:2]
    for rec in empty_text:
        samples.append({"sample_type": "empty_text_not_neutral", "record": _sample(rec, trunc)})
    with open(SAMPLES_JSONL, "w", encoding="utf-8") as f:
        for s in samples:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    # ---- 统计 ----
    both_missing = int((~has_title & ~has_msg).sum())
    overlap_text_missing_and_unmatched = int(((~has_title & ~has_msg) & (~reviews["order_id"].isin(order_info))).sum())
    items_consumed_orders = len(agg)
    files_out = [REVIEWS_JSONL, SOURCE_MAP_JSONL, SAMPLES_JSONL]
    inventory = [
        {"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)}
        for p in sorted(files_out)
    ] + [
        {"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)}
        for p in sorted(META_DIR.glob("*"))
        if p.is_file()
    ]

    status = "ready_for_review" if evidence_ok else "blocked"
    report = {
        "item": "02_reviews",
        "generated_at": now_cn(),
        "verification_date": "2026-12-02 (Asia/Shanghai)",
        "status": status,
        "blocked_reason": None if evidence_ok else "官方来源元数据证据缺失（页面与API均无本地保存且在线获取失败）",
        "source": source,
        "inputs": inputs_block,
        "cleaning": {
            "review_key_rule": f"rk_{src_hash16}_<6位逻辑序号>（源文件SHA256前16位+按文件顺序0起计序号），可重算",
            "total_review_rows": int(len(reviews)),
            "output_rows": len(out_records),
            "rows_excluded": 0,
            "rows_excluded_note": "无排除：所有源行（含重复/冲突/未匹配订单）都保留，各得独立 review_key",
            "text": {
                "rows_with_title": int(has_title.sum()),
                "rows_with_message": int(has_msg.sum()),
                "rows_both_missing": both_missing,
                "both_missing_not_neutral_note": "空文本不当中性情感；文本与订单匹配的重叠计数见 overlap",
            },
            "pii": {
                "regex_rules": {
                    "url": "https?://|www.",
                    "email": "标准email",
                    "cpf": "xxx.xxx.xxx-xx",
                    "phone": "(+55)?(DDD)?4-5位+4位",
                },
                "mask_tokens": {"url": "[url]", "email": "[email]", "cpf": "[cpf]", "phone": "[phone]"},
                "occurrences_masked": dict(pii_masked),
                "rows_with_any_pii_masked": rows_with_pii_masked,
                "note": "计数=实际替换次数（subn），顺序 url→email→cpf→phone；原文不出本脚本、不发送模型",
            },
            "score": {
                "distribution": {str(k): v for k, v in sorted(score_dist.items())},
                "missing": int((score_status == "missing").sum()),
                "invalid": int((score_status == "invalid").sum()),
            },
            "duplicates": {
                "review_id_distinct": int(reviews["review_id"].nunique()),
                "rows_with_duplicated_review_id": int(reviews["review_id"].isin(dup_ids).sum()),
                "distinct_duplicated_review_ids": len(dup_ids),
                "review_ids_spanning_multiple_orders": id_multi_order,
                "review_id_conflict_groups_same_id_diff_content": id_conflict_groups,
                "fully_duplicated_rows_identical_all_columns": full_dup_rows,
                "handling": "全部保留，每源行独立 review_key；未随机丢弃任何记录",
            },
            "timestamps": ts_flag_counts,
        },
        "joins": {
            "orders": {
                "distinct_order_id_in_reviews": int(reviews["order_id"].nunique()),
                "rows_order_matched": matched_rows,
                "rows_order_unmatched": unmatched_rows,
                "orders_total": int(len(orders)),
                "orders_without_items": int(len(orders) - items_consumed_orders),
                "customer_unmatched_rows": customer_unmatched,
                "orders_timestamp_parse_counts_orders_granularity_99441": o_ts_counts,
                "review_context_timestamp_counts_reviews_granularity_99224": {
                    col: {"missing_rows": ctx_missing[col], "invalid_rows": ctx_invalid[col]} for col in o_ts_counts
                },
                "granularity_note": "两种粒度分母不同（orders 99,441 行 vs 评论上下文 99,224 行），不互相混用",
            },
            "items_aggregation": {
                "orders_with_items": items_consumed_orders,
                "item_rows_consumed": int(len(items)),
                "fanout_note": "无扇出证据=每条源评论/review_key 恰一行输出（源行数=输出行数=映射行数），"
                "不是『每个订单一条评论』；items 先按 order_id 聚合，输出行数=review行数",
                "max_item_rows_per_order": int(max((a["item_rows"] for a in agg.values()), default=0)),
                "multi_seller_orders": len(multi_seller_orders),
                "reviews_on_multi_seller_orders": int(
                    sum(
                        1
                        for rec in out_records
                        if rec["flags"]["order_matched"]
                        and rec["order_context"]
                        and len(rec["order_context"]["seller_ids"]) > 1
                    )
                ),
                "multi_seller_review_distribution_from_source": {
                    "reviews_per_order_histogram": {str(k): int(v) for k, v in sorted(ms_review_dist.items())},
                    "multi_seller_orders_with_reviews": int(sum(v for k, v in ms_review_dist.items() if k > 0)),
                    "total_review_rows_on_multi_seller_orders": int(sum(k * v for k, v in ms_review_dist.items())),
                    "coincidence_note": "多商家订单数与其上评论行数数值相同纯属巧合（部分订单无评/部分多评）；"
                    "分母不同：订单数 vs 评论行数",
                },
            },
            "categories": {
                "orders_with_category_translation_gap": len(cat_missing_orders),
                "translation_rows": int(len(translation)),
            },
            "timeliness": {
                "delay_calendar_days_computed": delay_computed,
                "delay_calendar_days_null_missing_endpoint": delay_null,
                "duration_hours_computed": dur_computed,
                "duration_hours_null_missing_endpoint": dur_null,
            },
            "overlap_accounting": {
                "text_both_missing_AND_order_unmatched": overlap_text_missing_and_unmatched,
                "note": "本项无排除动作；重叠计数仅用于说明缺失组合",
            },
        },
        "outputs": {
            "files_inventory": inventory,
            "self_reference_note": "清单不含 validation_report.json 自身 hash（避免自引用）",
        },
        "qa_samples_path": str(SAMPLES_JSONL.relative_to(REPO_ROOT)),
        "reproduce": {
            "build": ".venv/Scripts/python.exe scripts/data_collection/02_reviews.py",
            "validate_only": ".venv/Scripts/python.exe scripts/data_collection/02_reviews.py --validate-only",
        },
        "limitations": [
            "本项未下载 brazilian-ecommerce 归档；来源核验为页面 JSON-LD 与官方 datasets/view API 元数据，"
            "输入内容为项目既有只读九表（hash 台账在本报告 inputs）。",
            "review_id 在源数据中存在重复（计数见 cleaning.duplicates）；本项不预设其唯一，不合并、不丢弃。",
            "空正文≠中性情感；翻译/主题/投诉分类/Embedding 均未加工，字段为 null 待后续处理。",
            "订单级评价不归责到具体 seller/product/category；关联列表仅表示该订单涉及的实体。",
            "许可记录仅转述来源标示（CC BY-NC-SA 4.0 及其条件），不构成任何用途的合规保证。",
        ],
    }
    Path(args.json_out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    log(f"reviews={len(reviews)} 输出行={len(out_records)} 匹配订单行={matched_rows} 未匹配行={unmatched_rows}")
    log(
        f"多商家订单={len(multi_seller_orders)} 其上评论={report['joins']['items_aggregation']['reviews_on_multi_seller_orders']}"
    )
    log(f"JSONL -> {REVIEWS_JSONL.name} | map -> {SOURCE_MAP_JSONL.name} | samples -> {SAMPLES_JSONL.name}")
    return 0


def _sample(rec: dict, trunc) -> dict:
    s = json.loads(json.dumps(rec, ensure_ascii=False))
    t = s.get("text", {})
    t["title"] = trunc(t.get("title"))
    t["message"] = trunc(t.get("message"))
    return s


if __name__ == "__main__":
    sys.exit(main())
