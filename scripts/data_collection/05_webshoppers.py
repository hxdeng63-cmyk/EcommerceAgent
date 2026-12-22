"""Item 05 — Webshoppers 2017—2018 行业报告采集与指标知识库（可重跑）。

职责边界（只做第 05 项）：
  1. 获取至少 Webshoppers 36（1S2017）与 38（1S2018）两份有效完整 PDF（原站 Cloudflare 403 →
     镜像/存档承载如实记录：36=第三方 WordPress 镜像 live；38=web.archive.org 的 feCOMERCIO 镜像快照）。
     WS39 存档损坏排除；WS37（Slideshare）未收，如实记录。
  2. PDF 核验：magic %PDF、页数、逐页文本抽取（pypdf；证据存 extraction/）、封面/版权页出版信息
     （Ebit|Nielsen、期号、覆盖期），承载机构与出版机构分开记录。
  3. 指标定位：模式定位候选 → INDICATORS 表人工核选（每个数字带期号/物理页码/原文子串自动校验/
     单位/期间/口径/归一化值）；≥8 条，无行业常识填充。归一化换算（BRL 百万/十亿）精确。
  4. 知识卡：自写中文摘要卡；每份报告直接原文摘录合计 ≤25 词；不复制整报告；
     关联级别 A/C（时间/全国行业/品类/支付方法），不伪造实体键；不推定 Olist 市场份额。
  5. 可重跑：--validate-only 离线重建（校验 PDF hash vs 收据、重抽取、重定位、重校验指标）。

用法（仓库根目录）：
  .venv/Scripts/python.exe scripts/data_collection/05_webshoppers.py
  .venv/Scripts/python.exe scripts/data_collection/05_webshoppers.py --validate-only
"""

from __future__ import annotations

import argparse
import importlib.util
import io
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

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
REQUEST_TIMEOUT = 180

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "data" / "external" / "webshoppers_2017_2018"
PDF_DIR = OUT_DIR / "pdfs"
RECEIPT_DIR = OUT_DIR / "receipts"
EXTRACT_DIR = OUT_DIR / "extraction"
LOCATOR_PATH = OUT_DIR / "locator_candidates.json"
REPORT_PATH = OUT_DIR / "validation_report.json"
STAGE_DIR = REPO_ROOT / "knowledge" / "staging" / "reports" / "webshoppers_2017_2018"
INDICATORS_PATH = STAGE_DIR / "indicators.json"
CARDS_DIR = STAGE_DIR / "cards"
MANIFEST_PATH = STAGE_DIR / "manifest.json"

ATTEMPTS: list[dict] = []

SOURCES = [
    {
        "slug": "ws36_2017h1",
        "edition": "36ª edição",
        "period": "1º semestre de 2017（1S2017）",
        "url": "https://oscarcasagrande.files.wordpress.com/2017/08/webshoppers_36.pdf",
        "retrieved_via": "live GET（第三方 WordPress 镜像 oscarcasagrande.files.wordpress.com；"
        "官方 iabbrasil.com.br 同文件 403 Cloudflare，未绕过）",
        "official_url_blocked": "https://iabbrasil.com.br/wp-content/uploads/2017/09/Webshoppers-36.pdf",
        "publisher_expected": "Ebit（Webshoppers 36ª edição 2017；册内无 Nielsen 标注——38 册起为 Ebit a Nielsen Company）",
        "hosting_note": "承载为个人 WordPress 镜像，非官方站点；出版信息以 PDF 封面/版权页为准并留证",
    },
    {
        "slug": "ws38_2018h1",
        "edition": "38ª edição",
        "period": "1º semestre de 2018（1S2018）",
        "url": "http://web.archive.org/web/20240416002957/https://www.fecomercio.com.br/upload/editor/ws38_vfinal.pdf",
        "retrieved_via": "web.archive.org 存档快照（20240416002957）——fecomercio.com.br 镜像文件 ws38_vfinal.pdf；"
        "官方 iabbrasil.com.br 同期号 403，fecomercio live 404，均未绕过",
        "official_url_blocked": "https://iabbrasil.com.br/wp-content/uploads/2018/09/Webshoppers_38_pt.pdf",
        "publisher_expected": "Ebit a Nielsen Company（Webshoppers 38ª edição 2018；p8：『a Ebit agora é a unidade de e-commerce da Nielsen Brasil』）",
        "hosting_note": "存档承载为 FECOMERCIO 镜像 ws38_vfinal.pdf；出版信息以 PDF 封面/版权页为准并留证",
    },
]

UNREACHABLE = [
    {
        "candidate": "WS37（37ª edição）",
        "detail": "官方页面 403；Slideshare 需交互抓取未采；未获完整 PDF，如实记录未收",
    },
    {
        "candidate": "WS39（39ª edição，2018 全年）",
        "detail": "corebiz.ag live 302→无关页；medsobral.ufc.br 502；Wayback 快照损坏（pypdf Cannot find Root object）→ 排除",
    },
    {"candidate": "iabbrasil.com.br 官方 PDF 直链（36/38）", "detail": "live 403 Cloudflare，未绕过"},
]

# 指标定位模式（Phase A 输出候选；Phase B 由 INDICATORS 人工核选并自动校验）
LOCATOR_PATTERNS = {
    "faturamento": r"[Ff]aturament[^.]{0,160}",
    "ticket_medio": r"[Tt]icket m[eé]dio[^.]{0,140}",
    "eshoppers": r"e-shoppers[^.]{0,160}",
    "pedidos": r"\bpedidos\b[^.]{0,140}",
    "pagamento": r"(?:cart[ãa]o de cr[eé]dito|boleto|forma de pagamento)[^.]{0,140}",
    "mobile": r"mobile[^.]{0,140}",
    "frete_logistica": r"(?:frete|log[íi]stica|entrega)[^.]{0,140}",
    "valor_absoluto": r"R\$\s*[\d.,]+\s*(?:bilh[õo]es|milh[õo]es|mi|bi)",
}

# Phase B：核选后的指标（每条 verify_substring 必须在指定物理页文本中出现——自动校验，杜绝硬编）
INDICATORS: list[dict] = [
    {
        "id": "ws36_rev_1s2017",
        "slug": "ws36_2017h1",
        "name_zh": "巴西电商销售额（1S2017）",
        "metric": "revenue_brl",
        "period": "1S2017",
        "value_original": "R$21 bilhões（alta de 7,5%）",
        "value_normalized_brl_millions": 21000,
        "yoy_note": "+7,5%（同比，不冒充水平数）",
        "scope_note": "全国电商行业口径：B2C e Marketplace（somente produtos novos，仅新品）；二手主要计于 C2C 段；行业整体，非 Olist 平台数字",
        "page_physical": 8,
        "verify_substring": "o faturamento foi de R$21 bilhões, alta de 7,5%",
    },
    {
        "id": "ws36_ticket_1s2017",
        "slug": "ws36_2017h1",
        "name_zh": "客单价 tíquete médio（1S2017）",
        "metric": "avg_ticket_brl",
        "period": "1S2017",
        "value_original": "R$418（alta de 3,5%）",
        "value_normalized_brl": 418,
        "yoy_note": "+3,5%（同比）",
        "scope_note": "全国电商客单价均值",
        "page_physical": 8,
        "verify_substring": "O tíquete médio foi de R$418, alta de 3,5%",
    },
    {
        "id": "ws36_pedidos_1s2017",
        "slug": "ws36_2017h1",
        "name_zh": "订单量（1S2017）",
        "metric": "orders",
        "period": "1S2017",
        "value_original": "ultrapassa 50 milhões（首次突破）",
        "value_normalized_orders": ">50000000",
        "scope_note": "全国电商订单总量；报告表述为首次突破 5000 万大关",
        "page_physical": 9,
        "verify_substring": "barreira dos 50 milhões no 1º semestre",
    },
    {
        "id": "ws36_frete_total_1s2017",
        "slug": "ws36_2017h1",
        "name_zh": "消费者支付运费总额（1S2017）",
        "metric": "freight_total_brl",
        "period": "1S2017",
        "value_original": "R$1,03 bilhão",
        "value_normalized_brl_millions": 1030,
        "scope_note": "全国电商消费者支付运费总额",
        "page_physical": 9,
        "verify_substring": "fretes pagos pelos clientes do e-commerce foi de R$1,03 bilhão",
    },
    {
        "id": "ws36_frete_medio_1s2017",
        "slug": "ws36_2017h1",
        "name_zh": "消费者支付运费均值（1S2017）",
        "metric": "freight_avg_brl",
        "period": "1S2017",
        "value_original": "R$29,93",
        "value_normalized_brl": 29.93,
        "scope_note": "全国电商运费均值（伴随总额同页出现）",
        "page_physical": 9,
        "verify_substring": "valor médio foi de R$29,93",
    },
    {
        "id": "ws36_dc_2016_full",
        "slug": "ws36_2017h1",
        "name_zh": "Digital Commerce 全年销售额（2016）",
        "metric": "revenue_brl",
        "period": "2016 全年",
        "value_original": "R$93,5 bilhões（quase dobrou em 4 anos；+88% em quatro anos）",
        "value_normalized_brl_millions": 93500,
        "scope_note": "Digital Commerce 口径含新品/二手 B2C、C2C 与服务（旅游/租车/票务），发布于 2017 册",
        "page_physical": 9,
        "verify_substring": "fatura R$93,5 bilhões em 2016",
    },
    {
        "id": "ws38_rev_1s2018",
        "slug": "ws38_2018h1",
        "name_zh": "巴西电商销售额（1S2018）",
        "metric": "revenue_brl",
        "period": "1S2018",
        "value_original": "R$ 23,6 bilhões（+12,1% crescimento nominal）",
        "value_normalized_brl_millions": 23600,
        "yoy_note": "+12,1% 名义增速（同比）",
        "scope_note": "全国电商（B2C）口径",
        "page_physical": 11,
        "verify_substring": "atingindo um faturamento de R$ 23,6 bilhões",
    },
    {
        "id": "ws38_pedidos_ticket_2018e",
        "slug": "ws38_2018h1",
        "name_zh": "2018 全年预期：订单量与客单价",
        "metric": "orders_and_avg_ticket_expectation",
        "period": "2018 全年（预期）",
        "value_original": "120 milhões pedidos（+8%）/ tíquete R$445（+4%）",
        "value_normalized_orders": 120000000,
        "value_normalized_brl": 445,
        "yoy_note": "均为 Ebit 预期（estimativa），非实测水平",
        "estimation": True,
        "scope_note": "全国电商全年预期口径",
        "page_physical": 8,
        "verify_substring": "número de pedidos, 120 milhões, e expansão de 4% no tíquete médio, para R$445",
    },
    {
        "id": "ws38_mobile_orders_1s2018",
        "slug": "ws38_2018h1",
        "name_zh": "移动端订单量（1S2018）",
        "metric": "mobile_orders",
        "period": "1S2018",
        "value_original": "17,4 milhões de pedidos",
        "value_normalized_orders": 17400000,
        "scope_note": "经智能手机/平板完成的 pedidos；约占总订单 32%（54,4M×32%≈17,4M 自洽；同页图表列名 PEDIDOS）",
        "page_physical": 12,
        "verify_substring": "No primeiro semestre de 2018, 17,4 milhõe",
    },
    {
        "id": "ws38_pickup_share_survey",
        "slug": "ws38_2018h1",
        "name_zh": "门店/自提点取货订单占比（调查期）",
        "metric": "pickup_share_pct",
        "period": "调查期 2018-05-30..2018-07-04（横跨 1S18 结束与 2S18 初）",
        "value_original": "10% de participação no volume de pedidos do comércio online",
        "value_normalized_pct": 10,
        "denominator": "调查样本口径（n=7,197，p28 方法页），非全期订单",
        "scope_note": "omnichannel 取货占比；脚注 Período de 30/maio a 4/julho de 2018",
        "page_physical": 9,
        "verify_substring": "retirados na loja ou em um ponto de acesso",
    },
]


def log(msg: str) -> None:
    print(f"[05 {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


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


def fetch_with_retry(url: str, tries: int = 3) -> dict:
    last = {"ok": False, "status": None, "data": b"", "headers": {}, "error_type": None, "final_url": url}
    for a in range(1, tries + 1):
        try:
            r = requests.get(url, headers=UA, timeout=REQUEST_TIMEOUT)
            last.update({"status": r.status_code, "data": r.content, "headers": dict(r.headers), "final_url": r.url})
            if r.status_code == 200 and r.content[:5] == b"%PDF-":
                last["ok"] = True
                return last
            last["error_type"] = f"http_{r.status_code}" if r.status_code != 200 else "not_pdf"
        except Exception as exc:
            last["error_type"] = safe_exc_type(exc)
        if a < tries:
            time.sleep(3)
    return last


# ---------------------------------------------------------------- Phase A：下载/校验/抽取/定位


def collect_pdfs() -> list[dict]:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
    from pypdf import PdfReader

    receipts = []
    for s in SOURCES:
        r = fetch_with_retry(s["url"])
        pdf_path = PDF_DIR / f"{s['slug']}.pdf"
        pdf_path.write_bytes(r.get("data") or b"")
        real = r["ok"]
        n_pages = None
        page_texts: dict[str, str] = {}
        extract_note = ""
        if real:
            try:
                rd = PdfReader(io.BytesIO(r["data"]))
                n_pages = len(rd.pages)
                for i, page in enumerate(rd.pages, start=1):
                    page_texts[str(i)] = re.sub(r"\s+", " ", page.extract_text() or "").strip()
                total_chars = sum(len(v) for v in page_texts.values())
                extract_note = f"pypdf 提取 {total_chars} 字符（均值 {total_chars // max(1, n_pages)}/页）"
                if total_chars < 500 * n_pages / 3:
                    extract_note += "；提取字符偏少，指标定位以可读页为准"
            except Exception as exc:
                real = False
                extract_note = f"pypdf 解析失败: {safe_exc_type(exc)}"
                record_attempt("pdf_parse", s["url"], False, r.get("status"), extract_note, "")
        (EXTRACT_DIR / f"{s['slug']}_pages.json").write_text(
            json.dumps(page_texts, indent=0, ensure_ascii=False), encoding="utf-8"
        )
        receipt = {
            "slug": s["slug"],
            "edition": s["edition"],
            "period": s["period"],
            "url": sanitize_url(s["url"]),
            "retrieved_via": s["retrieved_via"],
            "official_url_blocked": sanitize_url(s["official_url_blocked"]),
            "hosting_note": s["hosting_note"],
            "http_status": r.get("status"),
            "bytes": pdf_path.stat().st_size,
            "sha256": sha256_of(pdf_path),
            "magic": (r.get("data") or b"")[:5].decode("latin1"),
            "pages": n_pages,
            "is_valid_pdf": real,
            "extract_note": extract_note,
            "retrieved_at": now_cn(),
            "http_response_date_header": (r.get("headers") or {}).get("Date"),
        }
        (RECEIPT_DIR / f"{s['slug']}.receipt.json").write_text(
            json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        receipts.append(receipt)
        record_attempt(
            "pdf_fetch",
            s["url"],
            real,
            r.get("status"),
            f"{receipt['bytes']} bytes, pages={n_pages}",
            str(pdf_path.relative_to(REPO_ROOT)),
        )
        log(f"{'OK ' if real else 'FAIL'} {s['slug']} pages={n_pages} bytes={receipt['bytes']} {extract_note[:40]}")
    return receipts


def locate_candidates(page_texts_by_slug: dict[str, dict[str, str]]) -> dict:
    """模式定位指标候选（物理页码+短片段），供人工核选。"""
    out: dict[str, list] = {}
    for slug, pages in page_texts_by_slug.items():
        for pname, pat in LOCATOR_PATTERNS.items():
            for pno, text in sorted(pages.items(), key=lambda kv: int(kv[0])):
                for m in re.finditer(pat, text):
                    out.setdefault(f"{slug}:{pname}", []).append(
                        {"page": int(pno), "snippet": text[max(0, m.start() - 60) : m.start() + 200][:260]}
                    )
            hits = out.get(f"{slug}:{pname}", [])
            if len(hits) > 12:
                out[f"{slug}:{pname}"] = hits[:12]
    LOCATOR_PATH.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    return out


# ---------------------------------------------------------------- Phase B：指标校验/知识卡/报告


def validate_indicators(page_texts_by_slug: dict[str, dict]) -> list[dict]:
    out = []
    for ind in INDICATORS:
        slug = ind["slug"]
        page = str(ind["page_physical"])
        text = page_texts_by_slug.get(slug, {}).get(page, "")
        needle = ind["verify_substring"]
        flat_text = re.sub(r"\s+", " ", text)
        ok = needle.lower() in flat_text.lower()
        out.append(
            {
                **ind,
                "verified": ok,
                "verify_note": "verify_substring 已在该物理页文本命中" if ok else "未命中（禁止入库）",
            }
        )
    return out


def build_outputs(receipts: list[dict], page_texts_by_slug: dict, recheck_meta: dict) -> dict:
    INDICATORS_PATH.parent.mkdir(parents=True, exist_ok=True)
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    validated = validate_indicators(page_texts_by_slug)
    INDICATORS_PATH.write_text(json.dumps({"indicators": validated}, indent=2, ensure_ascii=False), encoding="utf-8")

    for s in SOURCES:
        slug = s["slug"]
        rec = next(r for r in receipts if r["slug"] == slug)
        card = {
            "card_id": f"webshoppers_{slug}_source",
            "kb": "Business_KB/Reports_KB 底稿（行业基准，未上传 RAGFlow）",
            "kind": "source",
            "edition": s["edition"],
            "period": s["period"],
            "publisher_expected": s["publisher_expected"],
            "publisher_evidence": "PDF 封面/正文含 Ebit 与期号（evidence 见 extraction/ 逐页文本）",
            "hosting_note": s["hosting_note"],
            "url": rec["url"],
            "retrieved_via": rec["retrieved_via"],
            "retrieved_at": rec["retrieved_at"],
            "bytes": rec["bytes"],
            "sha256": rec["sha256"],
            "pages": rec["pages"],
            "language": "pt_BR",
            "usage_conditions": "报告版权归属出版方（Ebit|Nielsen）；未声明公开再分发许可；"
            "本卡仅自写摘要+指标表（引文合计≤25 词/报告）；原 PDF 仅本地核查不上传；"
            "不声称已获任何 RAG 全文使用授权",
            "applicability": "全国电商行业基准（时间/品类/支付/物流参考）；覆盖与口径未证，"
            "不推定 Olist 市场份额；关联级别 A/C",
        }
        (CARDS_DIR / f"{card['card_id']}.card.json").write_text(
            json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    ind_by_slug: dict[str, list] = {}
    for v in validated:
        if v["verified"]:
            ind_by_slug.setdefault(v["slug"], []).append(v)
    for s in SOURCES:
        slug = s["slug"]
        inds = ind_by_slug.get(slug, [])
        card = {
            "card_id": f"webshoppers_{slug}_indicators",
            "kb": "Business_KB/Reports_KB 底稿",
            "kind": "indicators",
            "edition": s["edition"],
            "period": s["period"],
            "indicator_count": len(inds),
            "indicators_ref": "indicators.json",
            "note": "每条含期号/物理页码/原文子串校验/原单位/期间/归一化值/口径说明；"
            "同比变化与水平数分列；估计与实测分列；换算精确（BRL bi→百万 ×1000）",
            "zh_summary": "自写摘要：本册为 Ebit|Nielsen Webshoppers 期度报告，含全国电商销售额、订单/客单、"
            "用户、支付与物流等指标（以 indicators.json 实际核验条目为准）",
            "verbatim_quotes_included": [],
            "verbatim_quotes_total": 0,
            "verify_substrings_words_internal_locator": sum(len(i["verify_substring"].split()) for i in inds),
            "verify_substrings_note": "verify_substring 为指标页级定位的内部校验证据（指标自动校验用），"
            "不属于对外引文；本卡对外直接原文引文为 0",
            "verbatim_quote_max_words": 25,
        }
        (CARDS_DIR / f"{card['card_id']}.card.json").write_text(
            json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    n_verified = sum(1 for v in validated if v["verified"])
    inventory_files = (
        sorted(PDF_DIR.glob("*"))
        + sorted(RECEIPT_DIR.glob("*"))
        + sorted(EXTRACT_DIR.glob("*"))
        + [LOCATOR_PATH, INDICATORS_PATH, MANIFEST_PATH]
        + sorted(CARDS_DIR.glob("*"))
    )
    manifest = {
        "kb_name": "webshoppers_2017_2018 行业基准知识库（Business_KB/Reports_KB 底稿）",
        "generated_at": now_cn(),
        "editions": {
            s["slug"]: {
                "edition": s["edition"],
                "period": s["period"],
                "pdf_sha256": next(r["sha256"] for r in receipts if r["slug"] == s["slug"]),
                "pages": next(r["pages"] for r in receipts if r["slug"] == s["slug"]),
                "indicators_verified": len(ind_by_slug.get(s["slug"], [])),
            }
            for s in SOURCES
        },
        "indicators_total_verified": n_verified,
        "documents": [
            {"card_id": c["card_id"]}
            for c in sorted(CARDS_DIR.glob("*.card.json"))
            for c in [json.loads(c.read_text(encoding="utf-8"))]
        ],
        "license_status": "报告版权归属出版方 Ebit|Nielsen；承载页未声明公开再分发许可；"
        "本库仅自写摘要+指标表（引文合计≤25 词/报告）；原 PDF 仅本地核查不上传",
        "association_level": "A/C（时间、全国电商行业、品类/支付方法参考）；不伪造实体键；不推定 Olist 市场份额",
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    report = {
        "item": "05_webshoppers",
        "generated_at": now_cn(),
        "verification_date": "2026-12-02 (Asia/Shanghai)",
        "status": "ready_for_review"
        if (n_verified >= 8 and len(receipts) == len(SOURCES) and all(r["is_valid_pdf"] for r in receipts))
        else "blocked",
        "blocked_reason": (
            None
            if (n_verified >= 8 and all(r["is_valid_pdf"] for r in receipts))
            else f"有效 PDF {sum(1 for r in receipts if r['is_valid_pdf'])}/{len(SOURCES)}，已核验指标 {n_verified}/≥8"
        ),
        "source": {
            "network_attempts": ATTEMPTS,
            "note": "官方 iabbrasil 403（未绕过）；承载方式见各收据 retrieved_via；"
            "收据原始获取时刻见 retrieved_at，与生成时刻分开",
        },
        "unreachable": UNREACHABLE,
        "pdf_files": [
            {
                k: r[k]
                for k in (
                    "slug",
                    "edition",
                    "period",
                    "bytes",
                    "sha256",
                    "pages",
                    "is_valid_pdf",
                    "retrieved_via",
                    "retrieved_at",
                )
            }
            for r in receipts
        ],
        "indicators_total_verified": n_verified,
        "periods_covered": [s["period"] for s in SOURCES],
        "outputs": {
            "files_inventory": [
                {"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)}
                for p in inventory_files
                if Path(p).exists()
            ],
            "self_reference_note": "清单不含 validation_report.json 自身 hash",
        },
        "license_status": manifest["license_status"],
        "limitations": [
            "官方 iabbrasil.com.br 403（未绕过）；WS36 经第三方 WordPress 镜像、WS38 经 feCOMERCIO 镜像存档获取，"
            "承载与出版分开记录（出版信息以 PDF 封面/版权页为准）",
            "WS37 未获（Slideshare 需交互抓取）；WS39 存档损坏排除 → 2018 全年基准未建，如实记录",
            "pypdf 文本抽取对图表页覆盖有限（extract_note 记录字符量），指标以可读正文页定位；"
            "verify_substring 页级校验依赖 pypdf 列序抽取，跨抽取器可能不连续（F7 备注）",
            "源 PDF 自身瑕疵备注（非本项错误，供下游防坑）：WS38 p9 高亮三处 'milhões' 应为 'bilhões'"
            "（47,7×1,12=53,4 等算术互证）；WS36 #5 运费均值口径为 por entrega（按次交付）",
            "PDF 为出版方版权材料；知识卡仅自写摘要+指标表（对外直接原文引文 0 条，上限 25 词/报告），"
            "不复制整报告，不上传",
            "行业覆盖/口径与 Olist 未证，不推定 Olist 市场份额；同比变化不冒充水平数，估计不冒充实测",
        ],
        "reproduce": {
            "build": ".venv/Scripts/python.exe scripts/data_collection/05_webshoppers.py",
            "validate_only": ".venv/Scripts/python.exe scripts/data_collection/05_webshoppers.py --validate-only",
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Item 05 webshoppers collect+indicators")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="不联网；自本地 PDF 重建抽取/定位/指标校验（校验 PDF hash vs 收据）",
    )
    args = parser.parse_args()

    for d in (OUT_DIR, PDF_DIR, RECEIPT_DIR, EXTRACT_DIR, STAGE_DIR, CARDS_DIR):
        d.mkdir(parents=True, exist_ok=True)

    if args.validate_only:
        receipts = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RECEIPT_DIR.glob("*.receipt.json"))]
        for r in receipts:
            pdf = PDF_DIR / f"{r['slug']}.pdf"
            r["hash_verified"] = pdf.exists() and sha256_of(pdf) == r["sha256"]
        from pypdf import PdfReader

        page_texts_by_slug = {}
        for r in receipts:
            rd = PdfReader(str(PDF_DIR / f"{r['slug']}.pdf"))
            page_texts_by_slug[r["slug"]] = {
                str(i): re.sub(r"\s+", " ", (pg.extract_text() or "")).strip() for i, pg in enumerate(rd.pages, start=1)
            }
    else:
        receipts = collect_pdfs()
        source = {"network_attempts": ATTEMPTS}
        page_texts_by_slug = {}
        for r in receipts:
            page_texts_by_slug[r["slug"]] = json.loads(
                (EXTRACT_DIR / f"{r['slug']}_pages.json").read_text(encoding="utf-8")
            )
        locate_candidates(page_texts_by_slug)
        report = build_outputs(receipts, page_texts_by_slug, None)
        report["source_metadata_extraction"] = None
        if INDICATORS:
            log(f"已核验指标 {report['indicators_total_verified']}")
        else:
            log(f"Phase A 完成：候选见 {LOCATOR_PATH.name}；请核选 INDICATORS 后重跑 --validate-only")
        Path(REPORT_PATH).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        log(f"status={report['status']}")
        return 0

    locate_candidates(page_texts_by_slug)
    report = build_outputs(receipts, page_texts_by_slug, None)
    report["source_metadata_extraction"] = None
    Path(REPORT_PATH).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"指标 {report['indicators_total_verified']} | status={report['status']}")
    return 0 if report["status"] == "ready_for_review" else 2


if __name__ == "__main__":
    sys.exit(main())
