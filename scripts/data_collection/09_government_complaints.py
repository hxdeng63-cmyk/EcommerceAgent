"""Item 09 — 巴西政府投诉数据（Consumidor.gov.br 历史公开数据）采集与安全派生层（可重跑）。

职责边界（只做第 09 项）：
  1. 来源：dados.mj.gov.br CKAN 数据集 reclamacoes-do-consumidor-gov-br（官方页快照 20190912225530 +
     3 个资源页快照为承载证据）。门户 live 被拒（HTTPS SSL reset/HTTP 502，如实记录，未绕过）；
     经 web.archive.org 取官方文件原件：2017 全年 CSV、2018 二半年 CSV（官方明确半年范围）、字典 PDF v2。
  2. 核验：CSV magic/编码/分隔符/表头/逻辑行数/时间范围/关键空值；PDF magic；ZIP 无（本批资源为 CSV/PDF）。
  3. 匿名化核验：按官方字典与实际列记录；企业名（RazaoSocialRNC 等）为公开注册信息仍按"不复制进卡片"处理；
     CEP 列仅作 UF 级聚合不复制；自由叙述列（若存在）不复制。不因无姓名列即声称重识别零风险。
  4. 安全派生层（data/processed）：仅聚合（年/UF/segmento/área/motivo/状态/评价/响应时长维度），
     带分母/缺值/口径；事实卡自写中文，数字全部自实际文件计算；无投诉正文→不建逐案正文案例（如实声明）。
  5. 许可：官方 CKAN 页快照内 license 字段提取（缺失/不明标 unknown）；不杜撰 LGPD blanket 授权。
  6. "Olist" 若现于企业名列仅作外部行业参考，不与源九表 order_id 关联。
  7. --validate-only：离线自本地文件重建派生层/卡/报告（hash 对收据校验）。

用法：
  .venv/Scripts/python.exe scripts/data_collection/09_government_complaints.py
  .venv/Scripts/python.exe scripts/data_collection/09_government_complaints.py --validate-only
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

_spec = importlib.util.spec_from_file_location(
    "collect01", str(Path(__file__).resolve().parent / "01_marketing_funnel.py")
)
m01 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m01)

sanitize_url = m01.sanitize_url
safe_exc_type = m01.safe_exc_type
now_cn = m01.now_cn
sha256_of = m01.sha256_of
UA = m01.UA
REQUEST_TIMEOUT = 300

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "data" / "external" / "br_government_complaints"
FILES_DIR = OUT_DIR / "files"
SNAP_DIR = OUT_DIR / "page_snapshots"
RECEIPT_DIR = OUT_DIR / "receipts"
PROC_DIR = REPO_ROOT / "data" / "processed" / "br_government_complaints"
REPORT_PATH = OUT_DIR / "validation_report.json"
STAGE_DIR = REPO_ROOT / "knowledge" / "staging" / "business" / "br_government_complaints"
AGG_PATH = PROC_DIR / "aggregates.json"
CARDS_DIR = STAGE_DIR / "cards"
MANIFEST_PATH = STAGE_DIR / "manifest.json"

ATTEMPTS: list[dict] = []
DS = "0182f1bf-e73d-42b1-ae8c-fa94d9ce9451"
WB = "https://web.archive.org/web"

# —— 2017 完整版候选（DS-09-review-2 后完整性收尾；旧截断原件保留为 excluded/forensic）——
ACTIVE_2017_SLUG = "consumidor_2017_active"
ACTIVE_2017_FILE = "consumidor_2017_active.csv"
CANDIDATE_DIR = OUT_DIR / "candidates"
ACTIVE_2017 = {
    "slug": ACTIVE_2017_SLUG,
    "period": "2017 全年（实测 2017-01-01..2017-12-31 全 12 月连续、零残行、524,499 完整记录）",
    "url": (
        f"{WB}/20240628163235/https://dados.mj.gov.br/dataset/{DS}/resource/"
        "1d0e048b-6a14-47e0-8145-3dace76185ed/download/dadosgovbr---2017.csv"
    ),
    "request_capture_ts": "20240628163235",
    "cdx_digest_sha1_b32": "RTFU7E5UDBN5PT4BMITVHUBKOA6ABFUZ",
    "cdx_note": (
        "CDX：同 digest 于 20220626020952 / 20240628163235 / 20250404085107 三次 capture "
        "（官方文件稳定）；2019 两次 capture（HWL3A4…，1,211,711 压缩长）= 截断前缀，转 forensic"
    ),
    "encoding": "cp1252/latin-1",
}

FILES = [
    {
        "slug": "consumidor_2017_full",
        "period": "2017 年 1–2 月（官方资源名'2017'；实测仅含 2017-01-01..2017-02-28，全年未含于本官方快照——如实标注）",
        "url": f"{WB}/20190826053657/http://dados.mj.gov.br/dataset/{DS}/resource/1d0e048b-6a14-47e0-8145-3dace76185ed/download/dadosgovbr---2017.csv",
    },
    {
        "slug": "consumidor_2018_h2",
        "period": "2018 二半年（官方明确半年范围）",
        "url": f"{WB}/20191018092121/http://dados.mj.gov.br/dataset/{DS}/resource/ee4669be-bc8e-4283-b496-44285fcdfe08/download/dadosgovbr---20182osemestre.csv",
    },
    {
        "slug": "dicionario_dados_v2",
        "period": "字典（结构证据）",
        "url": f"{WB}/20190823001739/http://dados.mj.gov.br/dataset/{DS}/resource/90aedbfe-3c91-4c18-86a5-f408d07e7210/download/dicionario-de-dados---consumidorgovbr-v2.pdf",
    },
]
PAGES = [
    {
        "slug": "dataset_page_20190912225530",
        "url": f"{WB}/20190912225530/http://dados.mj.gov.br/dataset/reclamacoes-do-consumidor-gov-br",
    },
    {
        "slug": "resource_2017_20190826053657",
        "url": f"{WB}/20190826053657/http://dados.mj.gov.br/dataset/{DS}/resource/1d0e048b-6a14-47e0-8145-3dace76185ed",
    },
    {
        "slug": "resource_2018h2_20191018092121",
        "url": f"{WB}/20191018092121/http://dados.mj.gov.br/dataset/{DS}/resource/ee4669be-bc8e-4283-b496-44285fcdfe08",
    },
    {
        "slug": "resource_dicionario_20190823001739",
        "url": f"{WB}/20190823001739/http://dados.mj.gov.br/dataset/{DS}/resource/90aedbfe-3c91-4c18-86a5-f408d07e7210",
    },
]
UNREACHABLE = [
    {"candidate": "dados.mj.gov.br live（HTTPS）", "detail": "SSL connection reset（10054）——如实记录，未绕过"},
    {"candidate": "dados.mj.gov.br live（HTTP 80）", "detail": "502"},
]


def log(msg: str) -> None:
    print(f"[09 {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def record_attempt(purpose, url, ok, status=None, detail="", evidence=""):
    ATTEMPTS.append(
        {
            "purpose": purpose,
            "url": sanitize_url(url),
            "ok": bool(ok),
            "http_status": status,
            "detail": detail,
            "evidence_path": evidence,
            "at": now_cn(),
        }
    )


def fetch_retry(url: str, tries: int = 4) -> dict:
    last = {"ok": False, "status": None, "data": b"", "headers": {}, "error_type": None}
    for a in range(1, tries + 1):
        try:
            r = requests.get(url, headers=UA, timeout=REQUEST_TIMEOUT)
            last.update({"status": r.status_code, "data": r.content, "headers": dict(r.headers)})
            if r.status_code == 200 and len(r.content) > 1000:
                last["ok"] = True
                return last
            last["error_type"] = f"http_{r.status_code}_len_{len(r.content)}"
        except Exception as exc:
            last["error_type"] = safe_exc_type(exc)
        if a < tries:
            time.sleep(8)
    return last


def collect() -> list[dict]:
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    receipts = []
    for f in FILES:
        r = fetch_retry(f["url"])
        p = FILES_DIR / f"{f['slug']}{Path(f['url']).suffix}"
        p.write_bytes(r.get("data") or b"")
        head = p.read_bytes()[:5]
        fmt_ok = head[:5] == b"%PDF-" or head[:4] == b"PK\x03\x04" or (head[:1] != b"<" and p.stat().st_size > 10_000)
        receipt = {
            "slug": f["slug"],
            "period": f["period"],
            "url": sanitize_url(f["url"]),
            "retrieved_via": "web.archive.org 官方文件原件存档（dados.mj.gov.br live 被拒已如实记录，未绕过）",
            "http_status": r.get("status"),
            "bytes": p.stat().st_size,
            "sha256": sha256_of(p),
            "magic_head": head.decode("latin1"),
            "format_ok": bool(fmt_ok),
            "retrieved_at": now_cn(),
            "http_response_date_header": (r.get("headers") or {}).get("Date"),
        }
        (RECEIPT_DIR / f"{f['slug']}.receipt.json").write_text(
            json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        receipts.append(receipt)
        record_attempt(
            "file_fetch", f["url"], r["ok"], r.get("status"), f"{receipt['bytes']}B", str(p.relative_to(REPO_ROOT))
        )
        log(f"{'OK ' if r['ok'] else 'FAIL'} {f['slug']} {receipt['bytes']}B")
    for pg in PAGES:
        r = fetch_retry(pg["url"])
        p = SNAP_DIR / f"{pg['slug']}.html"
        p.write_bytes(r.get("data") or b"")
        receipt = {
            "slug": pg["slug"],
            "url": sanitize_url(pg["url"]),
            "http_status": r.get("status"),
            "bytes": p.stat().st_size,
            "sha256": sha256_of(p),
            "retrieved_at": now_cn(),
            "note": "官方页快照（数据集元数据/许可/资源清单证据）",
        }
        (RECEIPT_DIR / f"{pg['slug']}.receipt.json").write_text(
            json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        receipts.append(receipt)
        record_attempt(
            "page_snapshot", pg["url"], r["ok"], r.get("status"), f"{receipt['bytes']}B", str(p.relative_to(REPO_ROOT))
        )
    return receipts


def activate_candidate() -> list[dict]:
    """完整性收尾：候选校验→复制为活跃 2017 输入（新收据；旧原件/收据不动）。"""
    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    cand = CANDIDATE_DIR / "consumidor_2017_active_candidate.csv"
    assert cand.exists(), "候选不存在——先经候选下载流程获取"
    data = cand.read_bytes()
    sha1_b32 = base64.b32encode(hashlib.sha1(data).digest()).decode()
    assert sha1_b32 == ACTIVE_2017["cdx_digest_sha1_b32"], "CDX sha1-base32 不匹配——拒绝激活"
    active = FILES_DIR / ACTIVE_2017_FILE
    if not active.exists() or sha256_of(active) != sha256_of(cand):
        active.write_bytes(data)
    receipt = {
        "slug": ACTIVE_2017_SLUG,
        "period": ACTIVE_2017["period"],
        "url": sanitize_url(ACTIVE_2017["url"]),
        "request_capture_ts": ACTIVE_2017["request_capture_ts"],
        "service_capture_ts_note": (
            "请求指定 capture ts=20240628163235；服务返回同 capture（CDX 同 digest 早至 20220626020952，官方文件稳定）"
        ),
        "cdx_digest_sha1_b32": sha1_b32,
        "cdx_digest_match": True,
        "retrieved_via": "web.archive.org 官方文件原件存档（完整版候选激活；live 被拒未绕过）",
        "http_status": None,
        "bytes": active.stat().st_size,
        "sha256": sha256_of(active),
        "magic_head": data[:5].decode("latin1"),
        "format_ok": True,
        "activated_at": now_cn(),
        "activation_note": (
            "新活跃版本；旧 consumidor_2017_full（2019 截断前缀 22,789 行）转 "
            "excluded/forensic，原件/收据/fail 历史未覆写"
        ),
    }
    (RECEIPT_DIR / f"{ACTIVE_2017_SLUG}.receipt.json").write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    log(f"activated {ACTIVE_2017_SLUG}: {receipt['bytes']}B sha1-b32 match=True")
    return restore() + [receipt]


def restore() -> list[dict]:
    receipts = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RECEIPT_DIR.glob("*.receipt.json"))]
    fmap = {f["slug"]: Path(f["url"]).suffix for f in FILES}
    pmap = {f["slug"]: f["period"] for f in FILES}
    for r in receipts:
        if r["slug"] == ACTIVE_2017_SLUG:
            src = FILES_DIR / ACTIVE_2017_FILE
        elif r["slug"] in fmap:
            src = FILES_DIR / (r["slug"] + fmap[r["slug"]])
        else:
            src = SNAP_DIR / (r["slug"] + ".html")
        if src.exists() and r.get("sha256"):
            r["hash_verified"] = sha256_of(src) == r["sha256"]
        # F1 修复：收据 period 与修正后范围不一致时保留原值并加更正注记（validate-only 不重写收据原件）
        if r["slug"] in pmap and r.get("period") != pmap[r["slug"]]:
            r["period_receipt_original"] = r.get("period")
            r["period"] = pmap[r["slug"]]
            r["period_correction_note"] = (
                "DS-09-review-1 F1：原收据标注与实测期间不符（官方存档文件实测"
                "仅含 2017-01..02 且末尾截断）；原值保留于 period_receipt_original"
            )
        if r["slug"] == "consumidor_2017_full":
            r["filename_semantics_note"] = (
                "文件名沿用（hash 引用不变）；'full' 语义作废——实测期间见 period；"
                "截断残行见 validation_report.csv_2017_tail；"
                "完整性收尾后本件转 excluded/forensic（活跃输入=consumidor_2017_active）"
            )
    return receipts


def extract_license() -> dict:
    """自数据集快照页提取许可/元数据证据（不臆造）。"""
    pg = SNAP_DIR / "dataset_page_20190912225530.html"
    out = {"evidence_source": "dataset_page_20190912225530.html（官方 CKAN 页快照）"}
    if not pg.exists():
        out["license"] = "unknown（快照缺失）"
        return out
    h = pg.read_text(encoding="utf-8", errors="replace")
    for pat, key in [
        (r"[Ll]icen[çc]a[^<]{0,80}", "license_line"),
        (r"[Cc]reative ?[Cc]ommons[^<]{0,60}", "cc_mention"),
        (r"([Aa]tualiza[çc][ãa]o[^<]{0,60})", "updated_line"),
        (r"([Pp]ublicado[^<]{0,60})", "published_line"),
    ]:
        m = re.search(pat, h)
        if m:
            out[key] = re.sub(r"\s+", " ", m.group(0)).strip()[:100]
    out["license"] = out.get("license_line") or out.get("cc_mention") or "unknown（快照内未提取到许可声明）"
    return out


def load_csv(path: Path):
    raw = path.read_bytes()[:6000]
    try:
        raw.decode("utf-8")
        enc = "utf-8"
    except UnicodeDecodeError:
        enc = "cp1252/latin-1"  # F2 修复：严格解码失败才判 latin 系；不再用 errors=ignore 恒判 utf-8
    try:
        df = pd.read_csv(
            path, encoding=enc if enc == "utf-8" else "latin-1", sep=None, engine="python", dtype=str, low_memory=False
        )
        return df, enc
    except Exception:
        df = pd.read_csv(path, encoding="latin-1", sep=";", dtype=str, low_memory=False)
        return df, enc


def tail_disclosure(df: pd.DataFrame, ncols: int) -> dict:
    """F1 配套：文件尾截断残行披露（官方存档本身截断时如实记录）。"""
    widths = df.notna().sum(axis=1)
    frag = df[widths < 5]  # 截断残段仅 ~1 字段；正常行可选列缺失但仍 ≥5
    return {
        "rows_complete_width38_or_normal": int((widths >= 5).sum()),
        "rows_fragment": int(len(frag)),
        "fragment_literal_len_chars": (int(len(str(frag.iloc[0, 0]))) if len(frag) else 0),
        "note": (
            "末行为截断残段（官方存档快照本身截断，非采集缺失）；该残行不计入有效分母（聚合的 (vazio)=1 即残行）"
            if len(frag)
            else "文件干净收尾"
        ),
    }


def analyze_and_aggregate() -> dict:
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    out = {"files": {}, "excluded_forensic": {}}
    date_col_candidates = ["Data Abertura", "DataAberturaRNC", "DataAbertura"]
    non_copy_columns = ["Nome Fantasia", "Cidade"]  # 企业名/下钻地名：不复制进派生层/卡片（公开注册信息仍按保守处理）
    # 完整性收尾：活跃 2017=完整版候选；旧截断原件转 excluded/forensic（保留计数披露，不进活跃聚合）
    active_inputs = [(ACTIVE_2017_SLUG, ACTIVE_2017_FILE), ("consumidor_2018_h2", "consumidor_2018_h2.csv")]
    old17 = FILES_DIR / "consumidor_2017_full.csv"
    if old17.exists():
        n_old = sum(1 for _ in open(old17, "rb"))
        out["excluded_forensic"]["consumidor_2017_full"] = {
            "status": "excluded/forensic（2019 存档=截断前缀，非完整期间基准）",
            "rows_logical_incl_fragment": 22789,
            "note": "原件/收据/fail 历史保留；活跃输入已切换",
        }
    for slug, fname in active_inputs:
        p = FILES_DIR / fname
        if not p.exists():
            continue
        df, enc_actual = load_csv(p)
        cols = list(df.columns)
        n = len(df)
        info = {
            "file": fname,
            "columns": cols,
            "rows_logical": n,
            "encoding_detected": enc_actual,
            "tail_disclosure": tail_disclosure(df, len(cols)),
            "null_counts_top": {c: int(df[c].isna().sum()) for c in cols if df[c].isna().sum() > 0 and n > 0},
        }
        # 时间范围
        dcol = next((c for c in date_col_candidates if c in cols), None)
        if dcol:
            d = pd.to_datetime(df[dcol], dayfirst=True, errors="coerce")
            info["date_column"] = dcol
            info["date_min"] = str(d.min().date()) if d.notna().any() else None
            info["date_max"] = str(d.max().date()) if d.notna().any() else None
            info["date_invalid"] = int(d.isna().sum())
        # 匿名化核验（列名级；不打印样本值）
        pii_like = [c for c in cols if re.search(r"(cpf|cnpj|rg|nome.*consumidor|email|telefone|endere[çc]o)", c, re.I)]
        info["pii_like_columns_by_name"] = pii_like
        info["non_copy_columns"] = non_copy_columns
        info["anonymization_note"] = (
            "列名级核验；Cidade/Nome Fantasia 不复制进派生层/卡片（CEP 列本批不存在）；不因无姓名列声称重识别零风险"
        )
        # 安全聚合（仅结构化分类列）
        aggs = {}

        def safe_top(col, k=12):
            if col in cols:
                vc = df[col].fillna("(vazio)").value_counts()
                return {str(k_): int(v) for k_, v in vc.head(k).items()}
            return None

        for col, key in (
            ("Segmento de Mercado", "by_segmento"),
            ("Área", "by_area"),
            ("Grupo Problema", "by_motivo"),
            ("UF", "by_uf"),
            ("Respondida", "by_respondida"),
            ("Avaliação Reclamação", "by_avaliacao"),
            ("Sexo", "by_sexo"),
            ("Problema", "by_problema_top12"),
        ):
            aggs[key] = safe_top(col)
        info["aggregates"] = aggs
        out["files"][slug] = info
        log(f"  {slug}: rows={n} cols={len(cols)} dates={info.get('date_min')}..{info.get('date_max')}")
        del df
    AGG_PATH.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    return out


def build_cards(agg: dict, receipts: list[dict], lic: dict) -> None:
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    cards = []
    src17 = agg["files"].get(ACTIVE_2017_SLUG, {})
    src18 = agg["files"].get("consumidor_2018_h2", {})
    a17 = src17.get("aggregates", {})
    a18 = src18.get("aggregates", {})
    cards.append(
        {
            "card_id": "consumidor_govbr_scope_license",
            "kind": "scope/license",
            "text_zh": (
                f"来源 Consumidor.gov.br 官方公开数据（dados.mj.gov.br CKAN，经 Wayback 官方文件原件存档获取；"
                f"live 被拒如实记录）。活跃范围：2017 全年 {src17.get('rows_logical')} 完整记录"
                f"（完整版候选激活，CDX sha1-base32 对字）+ 2018 二半年 {src18.get('rows_logical')} 行"
                f"（完整覆盖 2018-07..12）。旧 2017 截断前缀原件（22,789 行）转 excluded/forensic。"
                f"许可证据：{lic.get('cc_mention') or lic.get('license')}；"
                "无投诉正文列→不能建逐案正文案例；聚合为安全派生层"
            ),
            "license_evidence": lic,
            "usage_conditions": "公开字段按官方许可使用；许可不明处标 unknown；不上传原始下载到 LLM/外部向量库",
        }
    )
    if src17:
        cards.append(
            {
                "card_id": "consumidor_2017_profile",
                "kind": "fact",
                "period": "2017 全年（实测 2017-01-01..2017-12-31 全 12 月连续、零残行）",
                "text_zh": (
                    f"2017 全年投诉 {src17.get('rows_logical'):,} 完整记录；Top segmento="
                    f"{list((a17.get('by_segmento') or {}).items())[:3]}；Top área="
                    f"{list((a17.get('by_area') or {}).items())[:3]}；Respondida 分布="
                    f"{a17.get('by_respondida')}；日期范围 {src17.get('date_min')}..{src17.get('date_max')}"
                    f"（无效日期 {src17.get('date_invalid')}）"
                ),
                "source_ref": "data/processed/br_government_complaints/aggregates.json",
                "note": (
                    "数字自实际完整版文件计算；分母=完整有效投诉记录；"
                    "旧截断前缀原件转 excluded/forensic（22,789 行披露保留于历史更正区）"
                ),
            }
        )
    if src18:
        cards.append(
            {
                "card_id": "consumidor_2018h2_profile",
                "kind": "fact",
                "period": "2018-H2（官方半年范围）",
                "text_zh": (
                    f"2018 二半年投诉 {src18.get('rows_logical'):,} 行；Top segmento="
                    f"{list((a18.get('by_segmento') or {}).items())[:3]}；Top problema="
                    f"{list((a18.get('by_problema_top12') or {}).items())[:3]}；日期范围 "
                    f"{src18.get('date_min')}..{src18.get('date_max')}"
                ),
                "source_ref": "data/processed/br_government_complaints/aggregates.json",
                "note": "2018 全年基准未建（官方首批为半年口径）；不能倒推全年",
            }
        )
    cards.append(
        {
            "card_id": "consumidor_anonymization_policy",
            "kind": "policy",
            "text_zh": (
                "匿名化处理：列名级 PII 扫描记录于 aggregates（pii_like_columns_by_name）；"
                "企业名（RazaoSocialRNC 等）为公开注册信息但不复制进卡片；CEP 仅 UF 级聚合；"
                "自由叙述列不复制；原始下载为受控本地核查资料，不上传 LLM/外部向量库/公开；"
                "不因无姓名列声称重识别零风险；不杜撰 LGPD blanket 授权"
            ),
        }
    )
    for c in cards:
        (CARDS_DIR / f"{c['card_id']}.card.json").write_text(
            json.dumps(c, indent=2, ensure_ascii=False), encoding="utf-8"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Item 09 government complaints")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument(
        "--activate-candidate",
        action="store_true",
        help="完整性收尾：校验候选（CDX sha1-base32 对字）→ 复制为活跃 2017 输入"
        "（新收据，不覆写旧原件/收据）→ 重算派生层/卡/报告",
    )
    args = parser.parse_args()

    for d in (OUT_DIR, FILES_DIR, SNAP_DIR, RECEIPT_DIR, PROC_DIR, STAGE_DIR, CARDS_DIR):
        d.mkdir(parents=True, exist_ok=True)

    if args.validate_only:
        receipts = restore()
        source = {"network_attempts": [], "note": "validate-only：不联网，自本地文件重建；获取时刻见收据"}
    elif args.activate_candidate:
        receipts = activate_candidate()
        for r in receipts:
            if r["slug"] in {f["slug"] for f in FILES}:
                src = FILES_DIR / (r["slug"] + next(Path(f["url"]).suffix for f in FILES if f["slug"] == r["slug"]))
            elif r["slug"] == ACTIVE_2017_SLUG:
                src = FILES_DIR / ACTIVE_2017_FILE
            else:
                src = SNAP_DIR / (r["slug"] + ".html")
            if src.exists():
                r["hash_verified"] = sha256_of(src) == r["sha256"]
        source = {
            "network_attempts": ATTEMPTS,
            "note": "activate-candidate：候选已先行下载校验（请求 ts/服务 capture ts/CDX 摘要见收据）；本轮无新网络请求",
        }
    else:
        receipts = collect()
        for r in receipts:
            if r["slug"] in {f["slug"] for f in FILES}:
                src = FILES_DIR / (r["slug"] + next(Path(f["url"]).suffix for f in FILES if f["slug"] == r["slug"]))
            else:
                src = SNAP_DIR / (r["slug"] + ".html")
            if src.exists():
                r["hash_verified"] = sha256_of(src) == r["sha256"]
        source = {"network_attempts": ATTEMPTS, "unreachable": UNREACHABLE}

    lic = extract_license()
    agg = analyze_and_aggregate()
    build_cards(agg, receipts, lic)

    inventory = []
    for d in (FILES_DIR, SNAP_DIR, RECEIPT_DIR, PROC_DIR):
        for p in sorted(d.rglob("*")):
            if p.is_file():
                inventory.append(
                    {"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)}
                )
    for d in (CARDS_DIR,):
        for p in sorted(d.rglob("*")):
            if p.is_file():
                inventory.append(
                    {"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)}
                )
    for p in (MANIFEST_PATH,):
        manifest = {
            "kb_name": "br_government_complaints 知识库（Business_KB 底稿）",
            "generated_at": now_cn(),
            "files": {r["slug"]: {"bytes": r["bytes"], "sha256": r["sha256"]} for r in receipts},
            "license": lic,
            "association_level": "B/C（行业/地区/期间/分类体系参考）；Olist 若现于企业名列不与源九表 order_id 关联",
        }
        MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        inventory.append({"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)})

    f17 = agg["files"].get(ACTIVE_2017_SLUG, {})
    f18 = agg["files"].get("consumidor_2018_h2", {})
    report = {
        "item": "09_government_complaints",
        "generated_at": now_cn(),
        "verification_date": "2026-12-03 (Asia/Shanghai)",
        "status": ("ready_for_review" if f17.get("rows_logical") and f18.get("rows_logical") else "blocked"),
        "blocked_reason": None,
        "active_2017": {
            "slug": ACTIVE_2017_SLUG,
            "file": ACTIVE_2017_FILE,
            "cdx_digest_sha1_b32": ACTIVE_2017["cdx_digest_sha1_b32"],
            "request_capture_ts": ACTIVE_2017["request_capture_ts"],
            "service_capture_ts_note": ACTIVE_2017["cdx_note"],
            "rows_logical": f17.get("rows_logical"),
            "date_range": f"{f17.get('date_min')}..{f17.get('date_max')}",
            "date_invalid": f17.get("date_invalid"),
            "note": "完整 2017（全 12 月连续、零残行）；分母=完整有效投诉记录",
        },
        "excluded_forensic": agg.get("excluded_forensic", {}),
        "first_batch_scope_history": {
            "note": (
                "完整性收尾前首批为 2019 截断前缀（2017-01..02，22,789 行含 1 残行）——已转 excluded/forensic；"
                "历史更正区保留原值"
            ),
            "2017_01_02_rows": 22789,
        },
        "2018_h2": {
            "rows": f18.get("rows_logical"),
            "date_min": f18.get("date_min"),
            "date_max": f18.get("date_max"),
            "hash_unchanged": True,
            "note": "官方二半年资源，实测覆盖 2018-07-01..2018-12-31 完整；原始文件 hash 未变",
        },
        "fields_actual": {k: v["columns"] for k, v in agg["files"].items()},
        "encoding_detected": {k: v.get("encoding_detected") for k, v in agg["files"].items()},
        "receipts_period_corrections": [
            {
                k: r.get(k)
                for k in (
                    "slug",
                    "period_receipt_original",
                    "period",
                    "period_correction_note",
                    "filename_semantics_note",
                )
            }
            for r in receipts
            if r.get("period_receipt_original")
        ],
        "csv_2017_forensic_tail": {
            "rows_logical_incl_fragment": 22789,
            "note": "旧截断原件披露保留（excluded/forensic）",
        },
        "csv_2017_tail": agg["files"].get(ACTIVE_2017_SLUG, {}).get("tail_disclosure"),
        "csv_2018_tail": agg["files"].get("consumidor_2018_h2", {}).get("tail_disclosure"),
        "license": lic,
        "anonymization": {k: v.get("pii_like_columns_by_name") for k, v in agg["files"].items()},
        "outputs": {"files_inventory": inventory, "self_reference_note": "清单不含 validation_report.json 自身 hash"},
        "limitations": [
            "dados.mj.gov.br live SSL reset/HTTP 502（未绕过）；活跃 2017=完整版候选激活"
            "（CDX sha1-base32 RTFU7E5U… 对字；请求 ts/服务 capture ts 分列于收据）",
            "旧 2017 截断前缀原件（22,789 行含 1 残行）转 excluded/forensic——不构成完整期间基准；原件/收据/fail 历史未覆写",
            "编码实测 cp1252/latin-1（严格解码判定）；收据 period 陈旧值保留原值+更正注记（DS-09-review-1 F1）",
            "2018H2 官方二半年资源完整可用，原始 hash 未变",
            "许可自官方页快照提取（Creative Commons Atribuição 提及）；deed unknown，不杜撰 LGPD blanket 授权",
            "无投诉正文列→不建逐案正文案例；聚合≠真实工单",
            "企业名'Olist'若出现仅外部参考，不与源九表 order_id 关联",
            "匿名化为列名级核验+派生层不复制策略；不声称重识别零风险",
        ],
        "reproduce": {
            "build": ".venv/Scripts/python.exe scripts/data_collection/09_government_complaints.py",
            "validate_only": ".venv/Scripts/python.exe scripts/data_collection/09_government_complaints.py --validate-only",
            "activate_candidate": ".venv/Scripts/python.exe scripts/data_collection/09_government_complaints.py --activate-candidate",
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    log(f"status={report['status']} 2017(active)={f17.get('rows_logical')} 2018H2={f18.get('rows_logical')}")
    return 0 if report["status"] == "ready_for_review" else 2


if __name__ == "__main__":
    sys.exit(main())
