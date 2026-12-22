"""Item 01 — Olist Marketing Funnel 采集与验证脚本（可重跑）。

职责边界（只做第 01 项）：
  1. 经 Kaggle 官方公开渠道下载真实原始归档与两张目标 CSV：
       - 数据集页: https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist
       - 匿名下载端点: https://www.kaggle.com/api/v1/datasets/download/olistbr/marketing-funnel-olist
       - 官方库 kagglehub（公开数据集支持匿名下载，不需要也不读取任何凭据）
  2. 联网核验并保存发布者/版本/说明/许可的原始元数据证据（页面 HTML 快照 + 结构化提取）。
  3. 实测验证：CSV 字段、排除表头的记录数、候选键唯一性、空值、日期范围、文件字节与 SHA256。
  4. 关联覆盖验证（所有分母显式，不预设 8000/842/100%）：
       - mql_id: 线索(leads) <-> 成交(deals) 匹配
       - seller_id: 成交商家 -> big_data/olist_sellers_dataset.csv、big_data/olist_order_items_dataset.csv
       - 关联订单规模（经 order_items -> orders）
  5. 时间一致性: first_contact_date / won_date 与首次可观察销售(订单购买时间)的先后与观察窗口。

纪律：
  - 不使用镜像/合成替代；不把错误页保存为 CSV；网络失败保存错误证据并如实报告。
  - 不输出任何 cookie/token/凭据（本脚本不使用凭据）；不接受新条款；不绕过 CAPTCHA。
  - 只写 data/external/olist_marketing_funnel/；只读 big_data/*.csv；不改其他业务文件。

用法（在仓库根目录执行）：
  .venv/Scripts/python.exe scripts/data_collection/01_marketing_funnel.py
  .venv/Scripts/python.exe scripts/data_collection/01_marketing_funnel.py --validate-only
  .venv/Scripts/python.exe scripts/data_collection/01_marketing_funnel.py --force-download
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

# ---------------------------------------------------------------- 常量与路径

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "data" / "external" / "olist_marketing_funnel"
RAW_DIR = OUT_DIR / "raw"
EXTRACT_DIR = OUT_DIR / "extracted"
META_DIR = OUT_DIR / "metadata"
REPORT_PATH = OUT_DIR / "validation_report.json"

DATASET_PAGE_URL = "https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist"
DATASET_DOWNLOAD_URL = "https://www.kaggle.com/api/v1/datasets/download/olistbr/marketing-funnel-olist"
DATASET_VIEW_API_URL = "https://www.kaggle.com/api/v1/datasets/view/olistbr/marketing-funnel-olist"
DATASET_SLUG = "olistbr/marketing-funnel-olist"

# 持久化白名单：响应头只保留内容相关字段（认证/cookie/上传 ID 一律不入盘）
SAFE_RESPONSE_HEADERS = [
    "Content-Type",
    "Content-Length",
    "Date",
    "Last-Modified",
    "ETag",
    "Expires",
    "Cache-Control",
    "Server",
    "x-goog-hash",
    "x-goog-stored-content-length",
    "x-goog-storage-class",
    "x-goog-generation",
]
# URL 查询参数一律不持久化取值；仅记录参数名（含 X-Goog-* 临时签名参数）

MQL_FILE = "olist_marketing_qualified_leads_dataset.csv"
DEALS_FILE = "olist_closed_deals_dataset.csv"

BIG_DATA = REPO_ROOT / "big_data"
SELLERS_FILE = BIG_DATA / "olist_sellers_dataset.csv"
ORDER_ITEMS_FILE = BIG_DATA / "olist_order_items_dataset.csv"
ORDERS_FILE = BIG_DATA / "olist_orders_dataset.csv"

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CommerceAgent-data-audit/1.0"}
REQUEST_TIMEOUT = 60


def now_cn() -> str:
    """当前时间，Asia/Shanghai（东八无夏令时，固定 +08:00 等价；zoneinfo 缺库时回退）。"""
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")
    except Exception:
        return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------------------------------------------------------------- 网络证据账本

ATTEMPTS: list[dict] = []


def record_attempt(purpose: str, url: str, ok: bool, status=None, detail="", evidence=""):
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
    tag = "OK " if ok else "FAIL"
    log(f"{tag} {purpose}: {url} status={status} {detail}")


def extract_page_evidence(page_html: str) -> dict:
    """从页面 HTML 提取结构化元数据（JSON-LD + meta），纯函数，供在线抓取与本地快照恢复共用。"""
    out: dict = {"jsonld": [], "extracted_fields": {}, "extract_ok": False}
    # JSON-LD 块（Kaggle 用它声明 Dataset schema：name/creator/license 等）
    for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page_html, re.S):
        try:
            out["jsonld"].append(json.loads(m.group(1)))
        except Exception:
            pass
    # 页面内嵌状态块中的关键字段（尽力提取；找不到就如实留空）
    patterns = {
        "dataset_name": r'"datasetName"\s*:\s*"([^"]*)"',
        "title": r"<title>([^<]*)</title>",
        "creator": r'"creatorName"\s*:\s*"([^"]*)"',
        "license_name": r'"licenseName"\s*:\s*"([^"]*)"',
        "license_url": r'"licenseUrl"\s*:\s*"([^"]*)"',
        "version_number": r'"versionNumber"\s*:\s*(\d+)',
        "total_bytes": r'"totalBytes"\s*:\s*(\d+)',
        "view_count": r'"viewCount"\s*:\s*(\d+)',
        "last_version_note": r'"lastVersionNote"\s*:\s*"([^"]*)"',
        "file_names": r'"name"\s*:\s*"(olist_[A-Za-z_]+\.csv)"',
    }
    ext = out["extracted_fields"]
    for key, pat in patterns.items():
        vals = re.findall(pat, page_html)
        if not vals:
            continue
        ext[key] = sorted(set(vals)) if key == "file_names" else vals[0]
    og_desc = re.search(r'<meta[^>]*name="description"[^>]*content="([^"]*)"', page_html) or re.search(
        r'<meta[^>]*content="([^"]*)"[^>]*name="description"', page_html
    )
    if og_desc:
        ext["meta_description"] = og_desc.group(1)
    # JSON-LD 为官方结构化声明，标量字段直接并入（许可/版本/发布者/大小）
    for block in out["jsonld"]:
        if not isinstance(block, dict):
            continue
        lic = block.get("license")
        if isinstance(lic, dict):
            ext["license_name"] = lic.get("name")
            ext["license_url"] = lic.get("url")
        creator = block.get("creator")
        if isinstance(creator, dict):
            ext["creator_name"] = creator.get("name")
        for k in ("version", "dateModified", "identifier", "alternateName", "isAccessibleForFree"):
            if block.get(k) is not None:
                ext[f"jsonld_{k}"] = block[k]
        dist = block.get("distribution")
        if isinstance(dist, list) and dist:
            ext["jsonld_contentSize"] = dist[0].get("contentSize")
            ext["jsonld_download_content_url"] = dist[0].get("contentUrl")
    out["extract_ok"] = bool(ext)
    return out


def safe_exc_type(exc: BaseException) -> str:
    """异常仅记录类型名（退修 R5-x）：str/repr 异常消息可能携带带临时签名查询值的 URL，
    一律不入盘；优先舍弃详情而非用正则清洗。"""
    return type(exc).__name__


def fetch_dataset_page() -> dict:
    """抓取数据集页面 HTML 快照并提取元数据。网络失败保存错误证据，不伪造。"""
    result: dict = {"html_saved": None, "jsonld": [], "extracted_fields": {}, "extract_ok": False}
    try:
        resp = requests.get(DATASET_PAGE_URL, headers=UA, timeout=REQUEST_TIMEOUT)
        page_html = resp.text
        html_path = META_DIR / "kaggle_page.html"
        html_path.write_text(page_html, encoding="utf-8")
        result["html_saved"] = str(html_path.relative_to(REPO_ROOT))
        result["fetched_at"] = now_cn()
        record_attempt(
            "dataset_page_metadata_fetch",
            DATASET_PAGE_URL,
            resp.status_code == 200,
            resp.status_code,
            f"{len(page_html)} chars",
            result["html_saved"],
        )
        if resp.status_code == 200:
            extracted = extract_page_evidence(page_html)
            result.update(extracted)
    except Exception as exc:  # 网络失败保存证据，不伪造；异常详情不入盘（可能含签名查询值）
        err_path = META_DIR / "kaggle_page_fetch_error.txt"
        err_path.write_text(
            f"{now_cn()}\nURL: {DATASET_PAGE_URL}\nexception_type: {safe_exc_type(exc)}\n"
            f"note: 异常详情已舍弃，不持久化。\n",
            encoding="utf-8",
        )
        record_attempt(
            "dataset_page_metadata_fetch",
            DATASET_PAGE_URL,
            False,
            None,
            f"exception_type={safe_exc_type(exc)}",
            str(err_path.relative_to(REPO_ROOT)),
        )
    return result


def restore_source_from_evidence() -> dict:
    """本地校验模式：从已保存的官方证据恢复来源块（不重复下载、不丢血缘）。

    结构与在线采集一致；获取时刻来自证据文件内记录，校验时刻单独标 validated_at。
    """
    restored_from: list[str] = []
    page_meta: dict = {"extracted_fields": {}, "jsonld": [], "restored": True}
    jsonld: list = []
    api_meta: dict = {"selected_fields": {}, "restored": True}

    html_path = META_DIR / "kaggle_page.html"
    if html_path.exists():
        extracted = extract_page_evidence(html_path.read_text(encoding="utf-8"))
        page_meta = {
            "extracted_fields": extracted["extracted_fields"],
            "jsonld": extracted["jsonld"],
            "restored_from_snapshot": True,
            "snapshot_acquired_at": (
                html_path.stat().st_mtime
                and datetime.fromtimestamp(html_path.stat().st_mtime, timezone(timedelta(hours=8))).isoformat(
                    timespec="seconds"
                )
            ),
        }
        jsonld = extracted["jsonld"]
        restored_from.append(str(html_path.relative_to(REPO_ROOT)))

    headers_path = META_DIR / "download_http_headers.json"
    headers_evidence = None
    if headers_path.exists():
        try:
            headers_evidence = json.loads(headers_path.read_text(encoding="utf-8"))
            restored_from.append(str(headers_path.relative_to(REPO_ROOT)))
        except Exception:
            headers_evidence = None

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
                "saved_response_path": str(api_path.relative_to(REPO_ROOT)),
            }
            restored_from.append(str(api_path.relative_to(REPO_ROOT)))
        except Exception:
            api_meta = {"selected_fields": {}, "restored_failed": True}

    listing_path = META_DIR / "archive_listing.json"
    if listing_path.exists():
        restored_from.append(str(listing_path.relative_to(REPO_ROOT)))

    source: dict = {
        "canonical_urls": {
            "dataset_page": DATASET_PAGE_URL,
            "download_endpoint": DATASET_DOWNLOAD_URL,
            "metadata_api_view": DATASET_VIEW_API_URL,
        },
        "publisher_expected": "olistbr (Olist)",
        "page_metadata": page_meta["extracted_fields"],
        "jsonld": jsonld,
        "metadata_api": api_meta,
        "download_evidence_summary": (
            {
                "status_code": headers_evidence.get("status_code"),
                "final_url": headers_evidence.get("final_url"),
                "fetched_at": headers_evidence.get("fetched_at"),
                "redaction_note": headers_evidence.get("redaction_note"),
            }
            if headers_evidence
            else None
        ),
        "network_attempts": [],  # 本地校验无网络尝试；原采集尝试记录保留于本次修复前的采集报告与审批记录
        "download_strategy_used": [
            {
                "path": "validate_only_local_evidence_restored",
                "restored_from": restored_from,
                "validated_at": now_cn(),
                "note": "来源元数据自本地已保存官方证据恢复；original 获取时刻见各证据文件 fetched_at/快照 mtime，与本次校验时刻分开。",
            }
        ],
    }
    targets_ok = (EXTRACT_DIR / MQL_FILE).exists() and (EXTRACT_DIR / DEALS_FILE).exists()
    archives = sorted(RAW_DIR.glob("*.zip"))
    declared = str(source["page_metadata"].get("jsonld_contentSize", ""))
    m_bytes = re.search(r"(\d+)", declared)
    if archives and m_bytes:
        actual = archives[0].stat().st_size
        source["integrity_checks"] = {
            "declared_content_size": declared,
            "actual_archive_bytes": actual,
            "match": actual == int(m_bytes.group(1)),
        }
    source["status"] = "ok" if targets_ok else "blocked"
    if not targets_ok:
        source["blocked_reason"] = "本地缺少目标 CSV 且处于 --validate-only（不联网）。"
    return source


def sanitize_url(url: str) -> dict:
    """脱敏 URL：保留 scheme/host/path，查询参数只留参数名，不含任何取值。"""
    base, _, query = url.partition("?")
    param_names = [p.split("=", 1)[0] for p in query.split("&") if p] if query else []
    return {"url_without_query": base, "query_param_names": param_names, "values_redacted": bool(query)}


def sanitize_headers_block(resp) -> dict:
    """构造可安全落盘的下载记录：白名单响应头 + 脱敏 final_url。"""
    return {
        "requested_url": DATASET_DOWNLOAD_URL,
        "final_url": sanitize_url(resp.url),
        "status_code": resp.status_code,
        "headers_whitelist": {k: v for k, v in resp.headers.items() if k in SAFE_RESPONSE_HEADERS},
        "redaction_note": "查询参数值与认证/cookie 类响应头不持久化；仅保留参数名与内容相关头。",
        "fetched_at": now_cn(),
    }


def sanitize_saved_headers_file() -> bool:
    """就地清洗已落盘的 headers 证据（历史版本含临时签名查询值）；无文件或已清洗则跳过。"""
    path = META_DIR / "download_http_headers.json"
    if not path.exists():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data.get("final_url"), dict):
        return False  # 已是脱敏结构
    final = data.pop("final_url", None)
    headers = data.pop("headers", {})
    cleaned = {
        "requested_url": data.get("requested_url", DATASET_DOWNLOAD_URL),
        "final_url": sanitize_url(final) if final else None,
        "status_code": data.get("status_code"),
        "headers_whitelist": {k: v for k, v in headers.items() if k in SAFE_RESPONSE_HEADERS},
        "redaction_note": "2026-12-02 审批退修（R5）：已移除 X-Goog-* 临时签名查询值；"
        "保留主机/对象路径、参数名与内容相关响应头。原始获取时刻见 fetched_at。",
        "fetched_at": data.get("fetched_at"),
        "sanitized_at": now_cn(),
    }
    path.write_text(json.dumps(cleaned, indent=2, ensure_ascii=False), encoding="utf-8")
    return True


def fetch_metadata_api() -> dict:
    """经官方 datasets/view 匿名接口取结构化元数据（JSON）。失败保存错误证据。"""
    result: dict = {"saved": None, "selected_fields": {}}
    try:
        resp = requests.get(DATASET_VIEW_API_URL, headers=UA, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 200 and "application/json" in resp.headers.get("Content-Type", ""):
            payload = resp.json()
            api_path = META_DIR / "kaggle_api_view.json"
            api_path.write_text(resp.text, encoding="utf-8")
            result["saved"] = str(api_path.relative_to(REPO_ROOT))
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
            ):
                if k in payload:
                    result["selected_fields"][k] = payload[k]
            record_attempt(
                "metadata_api_view",
                DATASET_VIEW_API_URL,
                True,
                resp.status_code,
                f"{len(resp.text)} chars",
                result["saved"],
            )
        else:
            err_path = META_DIR / "kaggle_api_view_error.txt"
            err_path.write_text(
                f"{now_cn()}\nURL: {DATASET_VIEW_API_URL}\nHTTP {resp.status_code}\n"
                f"content-type: {resp.headers.get('Content-Type')}\n",
                encoding="utf-8",
            )
            record_attempt(
                "metadata_api_view",
                DATASET_VIEW_API_URL,
                False,
                resp.status_code,
                "非200或非JSON；单次访问失败按失败记录，不外推平台能力",
                str(err_path.relative_to(REPO_ROOT)),
            )
    except Exception as exc:
        err_path = META_DIR / "kaggle_api_view_error.txt"
        err_path.write_text(
            f"{now_cn()}\nURL: {DATASET_VIEW_API_URL}\nexception_type: {safe_exc_type(exc)}\n"
            f"note: 异常详情已舍弃，不持久化。\n",
            encoding="utf-8",
        )
        record_attempt(
            "metadata_api_view",
            DATASET_VIEW_API_URL,
            False,
            None,
            f"exception_type={safe_exc_type(exc)}",
            str(err_path.relative_to(REPO_ROOT)),
        )
    return result


def download_archive() -> list[Path]:
    """经官方匿名下载端点取原始归档（zip）。失败则记录证据并返回空列表。"""
    saved: list[Path] = []
    try:
        resp = requests.get(DATASET_DOWNLOAD_URL, headers=UA, timeout=REQUEST_TIMEOUT, stream=True)
        headers_path = META_DIR / "download_http_headers.json"
        headers_path.write_text(
            json.dumps(sanitize_headers_block(resp), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        if resp.status_code != 200:
            # 非 200：不读取、不持久化响应正文（正文可能是含敏感标记的第三方错误页），
            # 只持久化 canonical 入口 + 整数状态码 + 静态错误类型（退修 R5 补充项）。
            err_path = META_DIR / "download_error_http.txt"
            err_path.write_text(
                f"{now_cn()}\nURL: {DATASET_DOWNLOAD_URL}\nhttp_status: {int(resp.status_code)}\n"
                f"error_type: http_non_200\nnote: 响应正文未读取、未持久化。\n",
                encoding="utf-8",
            )
            record_attempt(
                "archive_download",
                DATASET_DOWNLOAD_URL,
                False,
                int(resp.status_code),
                "error_type=http_non_200",
                str(err_path.relative_to(REPO_ROOT)),
            )
            return saved

        m = re.search(r'filename\*?=(?:"([^"]+)"|([^;\s]+))', resp.headers.get("Content-Disposition", ""))
        fname = (m.group(1) or m.group(2)) if m else "marketing-funnel-olist.zip"
        archive_path = RAW_DIR / fname
        total = 0
        with open(archive_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                f.write(chunk)
                total += len(chunk)
        record_attempt(
            "archive_download",
            DATASET_DOWNLOAD_URL,
            True,
            200,
            f"{total} bytes -> {fname}",
            str(archive_path.relative_to(REPO_ROOT)),
        )
        saved.append(archive_path)
    except Exception as exc:
        # 仅持久化异常类型名与 canonical 入口；异常消息可能携带带临时签名查询值的 URL，不入盘。
        # 本分支吞掉异常返回空列表，无重抛路径，不产生携带原值的 traceback。
        err_path = META_DIR / "download_error.txt"
        err_path.write_text(
            f"{now_cn()}\nURL: {DATASET_DOWNLOAD_URL}\nexception_type: {safe_exc_type(exc)}\n"
            f"note: 异常详情已舍弃，不持久化。\n",
            encoding="utf-8",
        )
        record_attempt(
            "archive_download",
            DATASET_DOWNLOAD_URL,
            False,
            None,
            f"exception_type={safe_exc_type(exc)}",
            str(err_path.relative_to(REPO_ROOT)),
        )
    return saved


def kagglehub_download() -> tuple[Path | None, str]:
    """官方库 kagglehub 匿名下载（公开数据集，无需凭据）。返回缓存目录与说明。"""
    try:
        import kagglehub  # 延迟导入：环境缺失时不阻塞其他路径

        path = Path(kagglehub.dataset_download(DATASET_SLUG))
        files = [p.name for p in sorted(path.rglob("*")) if p.is_file()]
        record_attempt(
            "kagglehub_anonymous_download",
            f"kagglehub://{DATASET_SLUG}",
            True,
            None,
            f"cache={path} files={files}",
            "",
        )
        (META_DIR / "kagglehub_result.json").write_text(
            json.dumps(
                {
                    "library": "kagglehub",
                    "version": getattr(kagglehub, "__version__", "unknown"),
                    "slug": DATASET_SLUG,
                    "cache_path": str(path),
                    "files": files,
                    "downloaded_at": now_cn(),
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return path, "ok"
    except Exception as exc:
        err_path = META_DIR / "kagglehub_error.txt"
        err_path.write_text(
            f"{now_cn()}\nSLUG: {DATASET_SLUG}\nexception_type: {safe_exc_type(exc)}\n"
            f"note: 异常详情已舍弃，不持久化。\n",
            encoding="utf-8",
        )
        record_attempt(
            "kagglehub_anonymous_download",
            f"kagglehub://{DATASET_SLUG}",
            False,
            None,
            f"exception_type={safe_exc_type(exc)}",
            str(err_path.relative_to(REPO_ROOT)),
        )
        return None, f"exception_type={safe_exc_type(exc)}"


def safe_extract(archive: Path, dest: Path) -> list[str]:
    """解压归档到 extracted/（含 zip-slip 防护），返回归档内条目清单。"""
    entries: list[str] = []
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            name = info.filename
            if name.endswith("/"):
                continue
            entries.append(name)
            target = (dest / name).resolve()
            if not str(target).startswith(str(dest.resolve()) + "\\") and target != dest.resolve():
                raise ValueError(f"unsafe zip entry rejected: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                out.write(src.read())
    (META_DIR / "archive_listing.json").write_text(
        json.dumps({"archive": archive.name, "entries": entries}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return entries


def copy_from_cache(cache: Path) -> None:
    """kagglehub 缓存目录 -> extracted/（保持文件原样）。"""
    for src in sorted(cache.rglob("*")):
        if src.is_file():
            rel = src.relative_to(cache)
            dest = EXTRACT_DIR / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(src.read_bytes())


# ---------------------------------------------------------------- CSV 验证


def load_csv_strict(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8")


def null_report(df: pd.DataFrame) -> dict:
    return {c: int((df[c].astype(str).str.strip() == "").sum()) for c in df.columns}


def date_range(series: pd.Series) -> dict:
    parsed = pd.to_datetime(series[series.str.strip() != ""], errors="coerce", format="mixed")
    bad = int(parsed.isna().sum())
    ok = parsed.dropna()
    return {
        "min": ok.min().isoformat() if len(ok) else None,
        "max": ok.max().isoformat() if len(ok) else None,
        "unparseable_or_blank": int((series.str.strip() == "").sum()) + bad,
        "distinct": int(series.nunique()),
    }


def validate_target_csv(path: Path) -> dict:
    df = load_csv_strict(path)
    out: dict = {
        "path": str(path.relative_to(REPO_ROOT)),
        "bytes": path.stat().st_size,
        "sha256": sha256_of(path),
        "columns": list(df.columns),
        "record_count_excluding_header": int(len(df)),
        "null_counts_per_column": null_report(df),
        "candidate_keys": {},
        "date_ranges": {},
    }
    for col in df.columns:
        if col.endswith("_id") or col in ("first_contact_date", "won_date"):
            out["candidate_keys"][col] = {
                "non_empty": int((df[col].str.strip() != "").sum()),
                "distinct": int(df[col].str.strip().nunique()),
                "duplicates_among_non_empty": int(df.loc[df[col].str.strip() != "", col].duplicated().sum()),
            }
        if col in ("first_contact_date", "won_date"):
            out["date_ranges"][col] = date_range(df[col])
    return out, df


# ---------------------------------------------------------------- 关联验证


def pct(part: int, denom: int) -> float:
    return round(100.0 * part / denom, 4) if denom else 0.0


def join_validation(mql: pd.DataFrame, deals: pd.DataFrame, report: dict) -> dict:
    sellers = load_csv_strict(SELLERS_FILE)
    items = load_csv_strict(ORDER_ITEMS_FILE)
    orders = load_csv_strict(ORDERS_FILE)

    # --- 分母 0: mql_id 线索 <-> 成交 ---
    mql_ids = set(mql.loc[mql["mql_id"].str.strip() != "", "mql_id"])
    deal_mql_ids = set(deals.loc[deals["mql_id"].str.strip() != "", "mql_id"])
    mql_match = {
        "denominators": {
            "leads_rows": int(len(mql)),
            "leads_distinct_mql_id": len(mql_ids),
            "deals_rows": int(len(deals)),
            "deals_distinct_mql_id": len(deal_mql_ids),
            "deals_rows_with_empty_mql_id": int((deals["mql_id"].str.strip() == "").sum()),
        },
        "deals_mql_matched_to_leads": len(deal_mql_ids & mql_ids),
        "deals_mql_unmatched": len(deal_mql_ids - mql_ids),
        "leads_without_any_deal": len(mql_ids - deal_mql_ids),
        "deals_match_rate_vs_leads_pct": pct(len(deal_mql_ids & mql_ids), len(deal_mql_ids)),
        "deals_rows_over_leads_rows_pct": pct(len(deals), len(mql)),
        "deals_rows_over_leads_rows_note": "成交行数/线索行数=样本内占比（842/8000 量级），"
        "不是线索成交率定义；成交表 mql_id 全量反查线索的完整性由 deals_match_rate_vs_leads_pct 表达",
    }

    # --- 分母 A: 成交表 distinct 非空 seller_id ---
    deal_sellers = deals.loc[deals["seller_id"].str.strip() != "", "seller_id"].str.strip()
    deal_sellers_set = set(deal_sellers)
    # --- 分母 B: 原 sellers 表 distinct seller_id ---
    seller_ids_set = set(sellers.loc[sellers["seller_id"].str.strip() != "", "seller_id"])
    # --- 分母 C: order_items 表 distinct seller_id ---
    item_sellers_set = set(items.loc[items["seller_id"].str.strip() != "", "seller_id"])

    matched_sellers_vs_sellers = deal_sellers_set & seller_ids_set
    matched_sellers_vs_items = deal_sellers_set & item_sellers_set
    seller_cov = {
        "denominator_definitions": {
            "A_closed_deal_sellers_distinct": "closed deals 表中非空 seller_id 去重数量",
            "B_sellers_dataset_distinct": "big_data/olist_sellers_dataset.csv 非空 seller_id 去重数量",
            "C_order_items_sellers_distinct": "big_data/olist_order_items_dataset.csv 非空 seller_id 去重数量",
            "direction_notation": "X_to_Y 表示『X 集合中有多少出现在 Y 集合』，分母恒为 X 的 distinct 数",
        },
        "A_closed_deal_sellers_distinct": len(deal_sellers_set),
        "B_sellers_dataset_distinct": len(seller_ids_set),
        "C_order_items_sellers_distinct": len(item_sellers_set),
        "A_to_B_deal_sellers_in_sellers_table": {
            "matched": len(matched_sellers_vs_sellers),
            "unmatched": len(deal_sellers_set - seller_ids_set),
            "matched_pct_of_A": pct(len(matched_sellers_vs_sellers), len(deal_sellers_set)),
            "unmatched_pct_of_A": pct(len(deal_sellers_set - seller_ids_set), len(deal_sellers_set)),
        },
        "A_to_C_deal_sellers_with_order_items": {
            "matched": len(matched_sellers_vs_items),
            "unmatched": len(deal_sellers_set - item_sellers_set),
            "matched_pct_of_A": pct(len(matched_sellers_vs_items), len(deal_sellers_set)),
            "unmatched_pct_of_A": pct(len(deal_sellers_set - item_sellers_set), len(deal_sellers_set)),
        },
        # 反向营销覆盖（R7）：营销成交覆盖原商家集合的比例，分子/分母显式
        "B_to_A_sellers_dataset_hit_by_deals_marketing_coverage": {
            "matched": len(seller_ids_set & deal_sellers_set),
            "unmatched": len(seller_ids_set - deal_sellers_set),
            "matched_pct_of_B": pct(len(seller_ids_set & deal_sellers_set), len(seller_ids_set)),
        },
        "C_to_A_item_sellers_hit_by_deals_marketing_coverage": {
            "matched": len(item_sellers_set & deal_sellers_set),
            "unmatched": len(item_sellers_set - deal_sellers_set),
            "matched_pct_of_C": pct(len(item_sellers_set & deal_sellers_set), len(item_sellers_set)),
        },
        # B→C 只是『原 sellers 全部在 items 出现过交易』，不是营销覆盖率，勿混用
        "B_to_C_sellers_with_transactions_presence_only": {
            "matched": len(seller_ids_set & item_sellers_set),
            "matched_pct_of_B": pct(len(seller_ids_set & item_sellers_set), len(seller_ids_set)),
            "note": "该 100% 表示原 sellers 表商家在 order_items 出现率，与营销成交覆盖无关",
        },
        "C_to_B_item_sellers_in_sellers_table": {
            "matched": len(item_sellers_set & seller_ids_set),
            "matched_pct_of_C": pct(len(item_sellers_set & seller_ids_set), len(item_sellers_set)),
        },
    }

    # --- 关联订单规模（仅成交商家 ∩ order_items，经 items -> orders 取购买时间与状态） ---
    items2 = items[items["seller_id"].isin(matched_sellers_vs_items)][
        ["order_id", "seller_id", "shipping_limit_date", "price", "freight_value"]
    ]
    ord_ts = orders.set_index("order_id")["order_purchase_timestamp"]
    ord_st = orders.set_index("order_id")["order_status"]
    items2 = items2.copy()
    items2["order_purchase_timestamp"] = items2["order_id"].map(ord_ts)
    items2["order_status"] = items2["order_id"].map(ord_st)
    distinct_orders = int(items2["order_id"].nunique())
    status_counts = items2.drop_duplicates("order_id")["order_status"].value_counts().to_dict()
    ts = pd.to_datetime(items2["order_purchase_timestamp"], errors="coerce", format="mixed")
    order_scale = {
        "denominator": "matched = 成交商家 ∩ order_items 商家集合",
        "matched_sellers": len(matched_sellers_vs_items),
        "linked_order_items_rows": int(len(items2)),
        "linked_distinct_orders": distinct_orders,
        "linked_orders_by_status": {k: int(v) for k, v in status_counts.items()},
        "linked_orders_purchase_range": {
            "min": ts.min().isoformat() if ts.notna().any() else None,
            "max": ts.max().isoformat() if ts.notna().any() else None,
        },
        "items_per_seller": {
            "min": int(items2.groupby("seller_id").size().min()) if len(items2) else 0,
            "median": float(items2.groupby("seller_id").size().median()) if len(items2) else 0.0,
            "max": int(items2.groupby("seller_id").size().max()) if len(items2) else 0,
        },
    }

    # --- 时间一致性: won_date / first_contact_date vs 首次可观察销售 ---
    deals_t = deals[deals["seller_id"].isin(matched_sellers_vs_items)].copy()
    deals_t["won_dt"] = pd.to_datetime(deals_t["won_date"], errors="coerce", format="mixed")
    # first_contact_date 位于 leads 表（deals 表无此字段）：经 mql_id 关联补齐
    contact_map = pd.to_datetime(mql.set_index("mql_id")["first_contact_date"], errors="coerce", format="mixed")
    deals_t["contact_dt"] = deals_t["mql_id"].map(contact_map)
    g = items2.groupby("seller_id")
    first_sale = pd.to_datetime(g["order_purchase_timestamp"].min(), errors="coerce", format="mixed")
    first_ship = pd.to_datetime(g["shipping_limit_date"].min(), errors="coerce", format="mixed")
    deals_t["first_sale_purchase"] = deals_t["seller_id"].map(first_sale)
    deals_t["first_ship_limit"] = deals_t["seller_id"].map(first_ship)
    deals_t["last_sale_purchase"] = deals_t["seller_id"].map(
        pd.to_datetime(items2.groupby("seller_id")["order_purchase_timestamp"].max(), errors="coerce", format="mixed")
    )
    matched_deals_total = int(len(deals_t))
    deals_t = deals_t.dropna(subset=["won_dt", "first_sale_purchase"])

    won_before_sale = int((deals_t["won_dt"] <= deals_t["first_sale_purchase"]).sum())
    won_after_sale = int((deals_t["won_dt"] > deals_t["first_sale_purchase"]).sum())
    lag_days = (deals_t["first_sale_purchase"] - deals_t["won_dt"]).dt.days
    contact_to_won = (deals_t["won_dt"] - deals_t["contact_dt"]).dt.days
    dataset_max_purchase = pd.to_datetime(orders["order_purchase_timestamp"], format="mixed").max()

    # 观察窗口按精确秒差计算；三种口径分列输出，不混用（审批退修 R1）：
    #   exact_zero_seconds           —— 首末购买时刻时差恰为 0 秒
    #   under_24h                    —— 时差 < 86400 秒（含 0 秒；等价于完整24小时 floor 天数==0）
    #   single_purchase_calendar_day —— 首末购买落在同一自然日（按日历日期比较，与秒差无关）
    win_seconds = (deals_t["last_sale_purchase"] - deals_t["first_sale_purchase"]).dt.total_seconds()
    win_floor_days = (win_seconds // 86400).astype(int)  # 口径：完整24小时向下取整
    exact_zero = int((win_seconds == 0).sum())
    under_24h = int((win_seconds < 86400).sum())
    first_day = deals_t["first_sale_purchase"].dt.date
    last_day = deals_t["last_sale_purchase"].dt.date
    single_cal_day = int((first_day == last_day).sum())
    floor0_multi_day = int(((win_floor_days == 0) & (first_day != last_day)).sum())
    floor0_nonzero_sec = int(((win_floor_days == 0) & (win_seconds > 0)).sum())
    obs_window = win_floor_days

    # 快照截断：全部 842 条成交中 won_date 晚于 orders 快照最后购买时刻的数量（不做成因解释）
    won_dt_all = pd.to_datetime(deals["won_date"], errors="coerce", format="mixed")
    won_after_snapshot_end = int((won_dt_all > dataset_max_purchase).sum())

    time_res = {
        "definitions": {
            "first_observable_sale": "该 seller 在 order_items->orders 关联后的最早 order_purchase_timestamp",
            "observation_window_seconds": "该 seller 最后一笔订单购买时刻 - 首笔订单购买时刻（精确秒差）",
            "observation_floor_days": "观察窗口秒差按完整24小时向下取整的整数天（floor≠同自然日）",
            "exact_zero_seconds": "首末购买时刻时差恰为 0 秒的商家数",
            "under_24h": "时差 < 86400 秒的商家数（含 0 秒；数值上等于 floor 天数为 0 的商家数）",
            "single_purchase_calendar_day": "首末购买落在同一自然日的商家数（按日期比较，可含 >24h 情形不存在于此数据，仅按定义统计）",
            "lag_days_won_to_first_sale": "首次可观察销售日期 - won_date（按完整24小时向下取整；正=成交后才开始有销售）",
            "contact_date_source": "first_contact_date 经 mql_id 从 leads 表关联，未匹配线索的成交无联系日期",
            "right_censoring": "orders 快照存在最后购买时刻；晚于该时刻成交的商家无法观测完整窗口，此处仅计数、不解释成因",
        },
        "matched_deals_total_for_matched_sellers": matched_deals_total,
        "matched_deals_with_parseable_dates": int(len(deals_t)),
        "won_before_or_equal_first_sale": won_before_sale,
        "won_after_first_sale_anomaly": won_after_sale,
        "won_after_first_sale_pct": pct(won_after_sale, len(deals_t)),
        "lag_days_won_to_first_sale": {
            "min": int(lag_days.min()) if len(lag_days) else None,
            "median": float(lag_days.median()) if len(lag_days) else None,
            "max": int(lag_days.max()) if len(lag_days) else None,
        },
        "contact_to_won_days": {
            "min": int(contact_to_won.min()) if contact_to_won.notna().any() else None,
            "median": float(contact_to_won.median()) if contact_to_won.notna().any() else None,
            "max": int(contact_to_won.max()) if contact_to_won.notna().any() else None,
            "negative_violations": int((contact_to_won < 0).sum()),
        },
        "observation_window": {
            "window_seconds_min": float(win_seconds.min()) if len(win_seconds) else None,
            "window_seconds_median": float(win_seconds.median()) if len(win_seconds) else None,
            "window_seconds_max": float(win_seconds.max()) if len(win_seconds) else None,
            "exact_zero_seconds_sellers": exact_zero,
            "under_24h_sellers": under_24h,
            "single_purchase_calendar_day_sellers": single_cal_day,
            "floor0_but_multi_calendar_day_sellers": floor0_multi_day,
            "floor0_but_nonzero_seconds_sellers": floor0_nonzero_sec,
            "floor_days_min": int(win_floor_days.min()) if len(win_floor_days) else None,
            "floor_days_median": float(win_floor_days.median()) if len(win_floor_days) else None,
            "floor_days_max": int(win_floor_days.max()) if len(win_floor_days) else None,
            "note": "floor_days==0 仅表示窗口不足一个完整24小时（84 家），"
            "与『仅一个自然日有单』（83 家）或『时差为 0』（82 家）是不同口径，不互相替代。",
        },
        "deals_won_after_orders_snapshot_end_all_denominator_842": won_after_snapshot_end,
        "dataset_orders_purchase_max": dataset_max_purchase.isoformat(),
        "first_ship_limit_vs_first_sale_same_day_or_later": int(
            (deals_t["first_ship_limit"] >= deals_t["first_sale_purchase"]).sum()
        ),
    }

    anomalies: list[str] = []
    if mql_match["deals_mql_unmatched"]:
        anomalies.append(
            f"{mql_match['deals_mql_unmatched']} 个成交记录 mql_id 无法在 leads 表匹配（分母 "
            f"{mql_match['denominators']['deals_distinct_mql_id']}）"
        )
    if mql_match["denominators"]["deals_rows_with_empty_mql_id"]:
        anomalies.append(f"{mql_match['denominators']['deals_rows_with_empty_mql_id']} 条成交记录 mql_id 为空")
    if seller_cov["A_to_B_deal_sellers_in_sellers_table"]["unmatched"]:
        anomalies.append(
            f"{seller_cov['A_to_B_deal_sellers_in_sellers_table']['unmatched']} 个成交 distinct 商家不在 sellers 表"
        )
    if seller_cov["A_to_C_deal_sellers_with_order_items"]["unmatched"]:
        anomalies.append(
            f"{seller_cov['A_to_C_deal_sellers_with_order_items']['unmatched']} 个成交 distinct 商家在数据窗口内无 order_items 记录"
        )
    if time_res["won_after_first_sale_anomaly"]:
        anomalies.append(f"{time_res['won_after_first_sale_anomaly']} 个商家 won_date 晚于其首次可观察销售")
    if time_res["contact_to_won_days"]["negative_violations"]:
        anomalies.append(
            f"{time_res['contact_to_won_days']['negative_violations']} 条成交 won_date 早于 first_contact_date"
        )

    joins_out = {
        "mql_deal_match": mql_match,
        "seller_coverage": seller_cov,
        "linked_order_scale": order_scale,
        "time_consistency": time_res,
        "anomalies": anomalies,
        "input_files_read_only": {
            "sellers": {
                "bytes": SELLERS_FILE.stat().st_size,
                "sha256": sha256_of(SELLERS_FILE),
                "rows_excluding_header": int(len(sellers)),
            },
            "order_items": {
                "bytes": ORDER_ITEMS_FILE.stat().st_size,
                "sha256": sha256_of(ORDER_ITEMS_FILE),
                "rows_excluding_header": int(len(items)),
            },
            "orders": {
                "bytes": ORDERS_FILE.stat().st_size,
                "sha256": sha256_of(ORDERS_FILE),
                "rows_excluding_header": int(len(orders)),
            },
        },
    }
    # 顺带记录关联基线 CSV 的整体时间范围（供观察窗口背景）
    ts_all = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce", format="mixed")
    joins_out["baseline_orders_purchase_range"] = {
        "min": ts_all.min().isoformat(),
        "max": ts_all.max().isoformat(),
    }
    return joins_out


# ---------------------------------------------------------------- 主流程


def collect_all(force: bool) -> dict:
    """下载 + 元数据采集。返回 source 证据块；网络全败时 returned.status=blocked。"""
    META_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)

    page_meta = fetch_dataset_page()
    api_meta = fetch_metadata_api()
    source: dict = {
        "canonical_urls": {
            "dataset_page": DATASET_PAGE_URL,
            "download_endpoint": DATASET_DOWNLOAD_URL,
            "metadata_api_view": DATASET_VIEW_API_URL,
        },
        "publisher_expected": "olistbr (Olist)",
        "page_metadata": page_meta["extracted_fields"],
        "jsonld": page_meta["jsonld"],
        "metadata_api": api_meta,
        "network_attempts": ATTEMPTS,
        "download_strategy_used": [],
    }

    targets_ok = (EXTRACT_DIR / MQL_FILE).exists() and (EXTRACT_DIR / DEALS_FILE).exists()
    archives = sorted(RAW_DIR.glob("*.zip"))

    if not targets_ok or force:
        for p in archives:
            p.unlink(missing_ok=True)
        archives = download_archive()
        for arch in archives:
            entries = safe_extract(arch, EXTRACT_DIR)
            source["download_strategy_used"].append(
                {"path": "official_download_endpoint", "archive": arch.name, "entries": entries}
            )
        if not (EXTRACT_DIR / MQL_FILE).exists() or not (EXTRACT_DIR / DEALS_FILE).exists():
            cache, note = kagglehub_download()
            if cache is not None:
                copy_from_cache(cache)
                source["download_strategy_used"].append(
                    {"path": "kagglehub_anonymous", "cache": str(cache), "note": note}
                )
    else:
        source["download_strategy_used"].append(
            {"path": "existing_local_files_reused", "note": "--validate-only 或已存在，未重新联网下载"}
        )

    # 完整性交叉校验：归档字节数 vs 页面 JSON-LD 官方声明 contentSize
    declared = str(source["page_metadata"].get("jsonld_contentSize", ""))
    m_bytes = re.search(r"(\d+)", declared)
    if archives and m_bytes:
        actual = archives[0].stat().st_size
        source["integrity_checks"] = {
            "declared_content_size": declared,
            "actual_archive_bytes": actual,
            "match": actual == int(m_bytes.group(1)),
        }

    targets_ok = (EXTRACT_DIR / MQL_FILE).exists() and (EXTRACT_DIR / DEALS_FILE).exists()
    if not targets_ok:
        source["status"] = "blocked"
        source["blocked_reason"] = (
            "官方匿名下载端点与 kagglehub 匿名路径均未取得目标 CSV；错误证据见 metadata/。未使用镜像或合成替代。"
        )
    else:
        source["status"] = "ok"
    return source


def file_inventory() -> list[dict]:
    inv = []
    for base in (RAW_DIR, EXTRACT_DIR, META_DIR):
        for p in sorted(base.rglob("*")):
            if p.is_file():
                inv.append(
                    {
                        "path": str(p.relative_to(REPO_ROOT)),
                        "bytes": p.stat().st_size,
                        "sha256": sha256_of(p),
                        "mtime": datetime.fromtimestamp(p.stat().st_mtime, timezone(timedelta(hours=8))).isoformat(
                            timespec="seconds"
                        ),
                    }
                )
    return inv


def main() -> int:
    parser = argparse.ArgumentParser(description="Item 01 Marketing Funnel collect+validate")
    parser.add_argument("--validate-only", action="store_true", help="不联网，仅校验本地文件（来源证据自本地快照恢复）")
    parser.add_argument("--force-download", action="store_true", help="忽略本地文件强制重新下载")
    parser.add_argument("--json-out", default=str(REPORT_PATH))
    args = parser.parse_args()

    for d in (OUT_DIR, RAW_DIR, EXTRACT_DIR, META_DIR):
        d.mkdir(parents=True, exist_ok=True)
    sanitize_saved_headers_file()  # 历史证据就地脱敏（R5），每次运行幂等执行

    env = {
        "python": sys.version.split()[0],
        "pandas": pd.__version__,
        "requests": requests.__version__,
        "platform": platform.platform(),
        "kagglehub": "not_used" if args.validate_only else _kagglehub_version(),
    }

    if args.validate_only:
        source = restore_source_from_evidence()
    else:
        source = collect_all(force=args.force_download)

    report: dict = {
        "item": "01_marketing_funnel",
        "generated_at": now_cn(),
        "verification_date": "2026-12-02 (Asia/Shanghai)",
        "environment": env,
        "source": source,
    }

    exit_code = 0
    if source["status"] != "ok":
        report["status"] = "blocked"
        report["limitations"] = [source.get("blocked_reason", "download failed")]
        Path(args.json_out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        log("BLOCKED: 未取得目标 CSV，报告已写（状态 blocked）。不伪造通过。")
        return 2

    mql_report, mql_df = validate_target_csv(EXTRACT_DIR / MQL_FILE)
    deals_report, deals_df = validate_target_csv(EXTRACT_DIR / DEALS_FILE)
    report["validation"] = {"mql": mql_report, "deals": deals_report}
    report["joins"] = join_validation(mql_df, deals_df, report)
    report["files_inventory"] = file_inventory()
    report["reproduce"] = {
        "command": ".venv/Scripts/python.exe scripts/data_collection/01_marketing_funnel.py",
        "validate_only": ".venv/Scripts/python.exe scripts/data_collection/01_marketing_funnel.py --validate-only",
    }
    report["limitations"] = [
        "核验窗口为本机执行时刻；Kaggle 页面为 JS 渲染，版本号/许可以页面快照与 JSON-LD 提取为准，提取失败处如实留空。",
        "匿名公开下载仅能取得归档内容；归档不带逐文件发布时间戳之外的版本声明，版本以页面元数据为准。",
        "关联覆盖以本项目 big_data/ 原九表为基线，仅代表该快照，不代表 Olist 平台全量。",
        "order_items 未含订单状态以外的履约事件；观察窗口受数据集结束日期截断。",
    ]
    report["status"] = "ready_for_review"

    Path(args.json_out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # 控制台摘要（关键数字全部来自实测）
    sc = report["joins"]["seller_coverage"]
    mm = report["joins"]["mql_deal_match"]
    tc = report["joins"]["time_consistency"]
    log(
        f"MQL rows={mql_report['record_count_excluding_header']} deals rows={deals_report['record_count_excluding_header']}"
    )
    log(f"mql match: deals {mm['deals_mql_matched_to_leads']}/{mm['denominators']['deals_distinct_mql_id']}")
    log(
        f"成交distinct商家={sc['A_closed_deal_sellers_distinct']} vs sellers表 matched={sc['A_to_B_deal_sellers_in_sellers_table']['matched']} "
        f"vs items matched={sc['A_to_C_deal_sellers_with_order_items']['matched']} "
        f"反向覆盖 B_to_A={sc['B_to_A_sellers_dataset_hit_by_deals_marketing_coverage']['matched_pct_of_B']}%"
    )
    log(
        f"关联订单 distinct={report['joins']['linked_order_scale']['linked_distinct_orders']} "
        f"items_rows={report['joins']['linked_order_scale']['linked_order_items_rows']}"
    )
    log(f"won先于首销={tc['won_before_or_equal_first_sale']} 晚于首销(异常)={tc['won_after_first_sale_anomaly']}")
    log(f"report -> {args.json_out}")
    return exit_code


def _kagglehub_version() -> str:
    try:
        import kagglehub

        return getattr(kagglehub, "__version__", "unknown")
    except Exception:
        return "not_installed"


if __name__ == "__main__":
    sys.exit(main())
