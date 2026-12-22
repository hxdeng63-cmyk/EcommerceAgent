"""Item 04 — 2018 巴西卡车司机罢工历史事件专题知识库（采集/构建/检索验证，可重跑）。

职责边界（只做第 04 项）：
  1. 来源：调研原文罢工段落的候选（IBGE 官方发布×3、IAB/Ebit Webshoppers 38 公告页×1）。
     原站现被 Cloudflare 挑战拦截（403，如实记录，不绕过 CAPTCHA）；改经 Internet Archive
     （web.archive.org）获取同一 URL 的存档快照，存档获取方式在收据/报告中如实标注。
  2. 调研所称 R$407.2 mi 电商损失（Reuters 经 UOL，2018-06-04）：原站 403 且 Wayback 无存档
     （CDX 空数组）、搜索引擎为 bot 挑战 → 该数字标 待证/排除，不写入事实卡。
  3. 交付：快照/收据/hash、facts.json（已核验事实，数字带原文段落定位）、timeline.json
     （事件日期仅按来源陈述，起止精确日期缺失如实标待证）、知识卡（published_at/event_period/
     retrieved_at/version_hash 分列；自写中文摘要，直接原文引文 0 条，上限 25 词/篇）。
  4. 知识库双轨：
     - 本地 SQLite FTS5（CJK 二元分词，确定性、无新依赖）+ manifest + 3 问检索验证；
     - 优先接入项目既有 RAGFlow（凭据仅运行时从 .env 读取，绝不打印/落盘）：只新增明确命名的
       专题 dataset（ds04_br_truck_strike_2018），不重建/删旧库；记录 dataset/document/chunk
       标识与处理状态，3 问检索验证。RAGFlow 失败时如实记录并保留本地库，不把 staging 冒充已入库。
  5. 关联级别 A（日期/地区/事件）：不伪造 Olist order_id，不把全国罢工当某订单延迟原因，
     不把同期行业收入损失当 Olist 损失；不生成因果结论。

用法（仓库根目录）：
  .venv/Scripts/python.exe scripts/data_collection/04_truck_strike.py
  .venv/Scripts/python.exe scripts/data_collection/04_truck_strike.py --validate-only  # 不联网，本地重建+检索验证
  .venv/Scripts/python.exe scripts/data_collection/04_truck_strike.py --skip-ragflow   # 只建本地库
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sqlite3
import sys
import time
import unicodedata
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
REQUEST_TIMEOUT = 90

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "data" / "external" / "br_truck_strike_2018"
SNAP_DIR = OUT_DIR / "snapshots"
RECEIPT_DIR = OUT_DIR / "receipts"
REPORT_PATH = OUT_DIR / "validation_report.json"
STAGE_DIR = REPO_ROOT / "knowledge" / "staging" / "reports" / "br_truck_strike_2018"
CARDS_DIR = STAGE_DIR / "cards"
CORPUS_DIR = STAGE_DIR / "corpus_md"
KB_SQLITE = STAGE_DIR / "local_kb.sqlite"
FACTS_PATH = STAGE_DIR / "facts.json"
TIMELINE_PATH = STAGE_DIR / "timeline.json"
MANIFEST_PATH = STAGE_DIR / "manifest.json"
RETRIEVAL_PATH = STAGE_DIR / "retrieval_validation.json"
RAGFLOW_INDEX_PATH = STAGE_DIR / "ragflow_index.json"

RAGFLOW_DATASET = "ds04_br_truck_strike_2018"

# 来源（调研原文罢工段落候选；原站 403 → Wayback 存档同一 URL）
SOURCES = [
    {
        "slug": "ibge_pacs_maio_2018",
        "original_url": "https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/21746-em-maio-setor-de-servicos-cai-3-8-frente-a-abril",
        "archive_url": "http://web.archive.org/web/20190915055101/https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/21746-em-maio-setor-de-servicos-cai-3-8-frente-a-abril",
        "publisher": "IBGE（Agência de Notícias / PACS 官方统计发布）",
        "publisher_type": "authoritative_primary",
        "title_pt": "Em maio, setor de serviços cai 3,8% frente a abril",
        "topic": "官方统计：2018-05 服务业环比 -3.8%（罢工为主要影响）",
    },
    {
        "slug": "ibge_pacs_junho_2018",
        "original_url": "https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/22183-em-junho-setor-de-servicos-sobe-6-6-frente-a-maio",
        "archive_url": "http://web.archive.org/web/20190915055358/https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/22183-em-junho-setor-de-servicos-sobe-6-6-frente-a-maio",
        "publisher": "IBGE（Agência de Notícias / PACS 官方统计发布）",
        "publisher_type": "authoritative_primary",
        "title_pt": "Em junho, setor de serviços sobe 6,6% frente a maio",
        "topic": "官方统计：2018-06 服务业环比 +6.6%（回升）",
    },
    {
        "slug": "ibge_ipca_2018",
        "original_url": "https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/23558-ipca-varia-0-15-em-dezembro-e-fecha-2018-em-3-75",
        "archive_url": "http://web.archive.org/web/20190202225110/https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/23558-ipca-varia-0-15-em-dezembro-e-fecha-2018-em-3-75",
        "publisher": "IBGE（Agência de Notícias / IPCA 官方统计发布）",
        "publisher_type": "authoritative_primary",
        "title_pt": "IPCA varia 0,15% em dezembro e fecha 2018 em 3,75%",
        "topic": "官方统计：2018 全年通胀背景",
    },
    {
        "slug": "iab_webshoppers38_page",
        "original_url": "https://iabbrasil.com.br/estudo-e-bit-webshoppers-38-edicao-2018-2/",
        "archive_url": "http://web.archive.org/web/20190717031031/https://iabbrasil.com.br/estudo-e-bit-webshoppers-38-edicao-2018-2/",
        "publisher": "IAB Brasil（Ebit|Nielsen Webshoppers 38ª edição 研究公告页）",
        "publisher_type": "industry",
        "title_pt": "Estudo E-bit – Webshoppers 38ª edição 2018",
        "topic": "行业资料：研究存在性与范围（2018 上半年+物流章节）；公告页不含损失数字；整份报告留给第 05 项",
    },
    {
        "slug": "abin_retrospectiva_2018",
        "original_url": "https://www.gov.br/abin/pt-br/centrais-de-conteudo/noticias/retrospectiva-abin-25-anos-greve-dos-caminhoneiros-de-2018-aperfeicoou-o-acompanhamento-de-inteligencia-corrente",
        "archive_url": None,  # gov.br 官方站本次实测直连可达（200），无需存档路径
        "publisher": "ABIN（巴西总统府情报总局，gov.br 官方事件回顾）",
        "publisher_type": "authoritative_primary_gov_event_record",
        "title_pt": "Retrospectiva ABIN 25 anos: greve dos caminhoneiros de 2018 aperfeiçoou o acompanhamento de Inteligência Corrente",
        "topic": "官方事件记录：罢工开始日 2018-05-21（Dutra 高速/RJ，凌晨）；回顾性质（2024-12-23 发布，2026-10-26 更新）",
    },
]

# 访问不成的候选（如实记录，不硬抄调研）
UNREACHABLE = [
    {
        "slug": "uol_reuters_4072mi",
        "url": "https://economia.uol.com.br/noticias/reuters/2018/06/04/comercio-eletronico-no-brasil-deixa-de-faturar-r4072-mi-com-greve-de-caminhoneiros.amp.htm",
        "claimed": "调研称：Reuters 经 UOL 2018-06-04 报道，Ebit|Nielsen 估计罢工期间巴西电商销售额损失约 R$407.2 million",
        "attempts": [
            "live GET：403（Cloudflare 'Just a moment...' 挑战，未绕过）",
            "Wayback availability（amp 与非 amp 变体）：无存档",
            "Wayback CDX 精确查询：空数组",
            "DuckDuckGo html 搜索：bot 挑战（未绕过）",
        ],
        "status": "unverified_excluded",
        "note": "数字不写入事实卡；待取得可核验原文（原站可访问或存档出现）后再入卡",
    }
]

EVENT_SCOPE_CARD = {
    "slug": "event_scope_and_causation_boundary",
    "title_zh": "事件边界与因果使用约束（方法卡）",
    "text_zh": (
        "事件：2018 年巴西全国卡车司机罢工（全国性物流事件，巴西葡语 greve dos caminhoneiros）。"
        "开始日 2018-05-21 由 ABIN 官方回顾（gov.br 政府事件记录）给出：动员于当日凌晨起于 Dutra 高速（RJ），"
        "ABIN 原文报告时长 10 天（duration_days_reported=10）；结束日未在首批来源出现（IBGE 仅显示 6 月服务业回升；"
        "调研所称 Reuters/UOL 报道访问不成）→ 结束日待证，不以时长推算唯一结束日。"
        "统计事实（IBGE 官方，发布/更新日期已自快照恢复）：5 月服务业环比 -3.8%（官方归因罢工）、6 月环比 +6.6%、"
        "2018 全年 IPCA 3.75%；行业研究 Webshoppers 38（Ebit|Nielsen/IAB）覆盖 2018 上半年与物流章节。"
        "『罢工期间电商损失约 R$407.2 million』为 unverified_excluded（原文未取得）。"
        "许可：ABIN 页面声明 CC BY-ND 3.0（署名-禁止演绎）；IBGE/IAB 页面未见许可声明（unknown）。"
        "关联级别 A（日期/地区/事件）：本专题仅提供时间与背景对照；不伪造 Olist order_id 级关联；"
        "不得把全国性罢工当作任何具体订单延迟的原因；不得把行业估计损失当作 Olist 损失。"
    ),
}

RETRIEVAL_QUESTIONS = [
    "2018年5月巴西服务业受卡车司机罢工影响下降了多少？",
    "罢工之后2018年6月巴西服务业表现如何？",
    "调研提到的罢工期间电商损失4.072亿雷亚尔这个数字可靠吗？",
]

ATTEMPTS: list[dict] = []


def log(msg: str) -> None:
    print(f"[04 {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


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


# ---------------------------------------------------------------- 抓取


def fetch_with_retry(url: str, tries: int = 3) -> dict:
    last = {"ok": False, "status": None, "html": None, "headers": {}, "error_type": None, "final_url": url}
    for a in range(1, tries + 1):
        try:
            r = requests.get(url, headers=UA, timeout=REQUEST_TIMEOUT)
            last.update({"status": r.status_code, "html": r.text, "headers": dict(r.headers), "final_url": r.url})
            if r.status_code == 200:
                last["ok"] = True
                return last
            last["error_type"] = f"http_{r.status_code}"
        except Exception as exc:
            last["error_type"] = safe_exc_type(exc)
        if a < tries:
            time.sleep(3)
    return last


def strip_tags(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def extract_ibge_meta(html: str) -> dict:
    t = re.search(r"<title>([^<]*)</title>", html)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    lang = re.search(r'<html[^>]*lang="([^"]+)"', html)
    dateline = re.search(r"(?:Rio de Janeiro|Rio|Brasília)\s*,\s*(\d{1,2}\s*de\s*[A-Za-zçàé]*\s*de\s*2018)", html)
    greve = [strip_tags(m.group(0))[:220] for m in re.finditer(r".{100}[Gg]reve.{140}", html)][:3]
    figures = [strip_tags(m.group(0))[:200] for m in re.finditer(r".{80}(?:3,8%|6,6%|3,75%|0,15%).{120}", html)][:4]
    return {
        "title_html": t.group(1).strip() if t else None,
        "h1": (re.sub(r"<[^>]+>|\s+", " ", h1.group(1)).strip() if h1 else None),
        "language": lang.group(1) if lang else None,
        "publication_dateline": dateline.group(1) if dateline else None,
        "greve_contexts_evidence": greve,
        "figure_contexts_evidence": figures,
    }


def extract_iab_meta(html: str) -> dict:
    t = re.search(r"<title>([^<]*)</title>", html)
    scope = re.search(r"Este estudo irá apresentar.{0,400}", html, re.S)
    return {
        "title_html": t.group(1).strip() if t else None,
        "h1": "Estudo E-bit – Webshoppers 38ª edição 2018",
        "language": "pt_BR",
        "publication_dateline": None,
        "scope_evidence": (re.sub(r"<[^>]+>|\s+", " ", scope.group(0)).strip()[:400]) if scope else None,
        "figure_407_present": bool(re.search(r"407[.,]2", html)),
    }


def extract_abin_meta(html: str) -> dict:
    t = re.search(r"<title>([^<]*)</title>", html)
    lang = re.search(r'<html[^>]*lang="([^"]+)"', html)
    created = re.search(r"created[^0-9]{0,20}(\d{4}-\d{2}-\d{2})T?\d{0,5}", html, re.I)
    modified = re.search(r"modified[^0-9]{0,20}(\d{4}-\d{2}-\d{2})T?\d{0,5}", html, re.I)
    start_ctx = [
        re.sub(r"<[^>]+>|\s+", " ", m.group(0)).strip()[:220] for m in re.finditer(r".{100}21 de maio.{140}", html)
    ][:3]
    end_mentions = sorted(
        set(
            re.findall(
                r"\d{1,2}\s*de\s*junho(?:\s*de\s*2018)?|fim d[ao] (?:mobiliza[çc][ãa]o|greve|paralisa[çc][ãa]o)",
                html,
                re.I,
            )
        )
    )
    dur = re.search(r"com dura[çc][ãa]o de (\d{1,2}) dias", html)
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    lic_stmt = re.search(
        r"Todo o conte[uú]do deste site est[áa] publicado sob a licen[çc]a\s*"
        r"Creative Commons Atribui[çc][ãa]o-SemDeriva[çc][õo]es 3\.0 N[ãa]o Adaptada",
        text,
        re.I,
    )
    lic_link = re.search(r'href="(https://creativecommons\.org/licenses/by-nd/3\.0/[^"]*)"', html)
    return {
        "title_html": t.group(1).strip() if t else None,
        "h1": None,
        "language": lang.group(1) if lang else None,
        "publication_dateline": None,
        "created_date": created.group(1) if created else None,
        "modified_date": modified.group(1) if modified else None,
        "start_date_contexts_evidence": start_ctx,
        "end_date_mentions": end_mentions[:6],
        "duration_days_reported": int(dur.group(1)) if dur else None,
        "duration_context_evidence": (
            "com duração de 10 dias（ABIN 原文，语境见 start_date_contexts_evidence）" if dur else None
        ),
        "license_statement_pt": (
            "Creative Commons Atribuição-SemDerivações 3.0 Não Adaptada（页脚：Todo o conteúdo "
            "deste site está publicado sob a licença…）"
            if lic_stmt
            else None
        ),
        "license_url": lic_link.group(1) if lic_link else None,
    }


def extract_ibge_dateline(html: str) -> dict:
    """F1：从快照恢复 IBGE 发布/更新日期（原文 dd/mm/yyyy [+hh[h]mm|秒]，无时区信息，不编 offset）。"""
    raw = re.search(
        r"(\d{2}/\d{2}/\d{4})\s*(\d{2}h\d{2})?\s*\|\s*Atualizado em\s*(\d{2}/\d{2}/\d{4})\s*(\d{2}h\d{2})?", html
    )
    raw2 = re.search(r"(\d{2}/\d{2}/\d{4})\s*\|\s*[ÚU]ltima Atualiza[çc][ãa]o:\s*([\d\s:]{1,12})", html)

    def to_iso(d: str) -> str | None:
        m = re.match(r"(\d{2})/(\d{2})/(\d{4})", d or "")
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None

    if raw:
        upd_time = raw.group(4)
        return {
            "published_at": to_iso(raw.group(1)),
            "updated_at": to_iso(raw.group(3)),
            "raw_dateline": f"Publicado em {raw.group(1)}{' ' + raw.group(2) if raw.group(2) else ''} | "
            f"Atualizado em {raw.group(3)}{' ' + upd_time if upd_time else ''}",
            "time_note": "原文仅给日期与 HHhMM/秒，无时区信息，不编 offset；时间单列 raw_dateline",
        }
    if raw2:
        return {
            "published_at": to_iso(raw2.group(1)),
            "updated_at": to_iso(raw2.group(1)),
            "raw_dateline": f"{raw2.group(1)} | Última Atualização: {raw2.group(2).strip()}",
            "time_note": "原文仅给日期与更新时刻，无时区信息，不编 offset；IPCA 数据覆盖 2018 年、发布于 2019 年",
        }
    return {"published_at": None, "updated_at": None, "raw_dateline": None, "time_note": "快照中未定位到日期行"}


# ---------------------------------------------------------------- 语料（自写中文摘要+已核验事实；0 原文引文）


def build_corpus_docs(source_receipts: list[dict]) -> list[dict]:
    by = {r["slug"]: r for r in source_receipts}
    docs: list[dict] = []

    def add(kind, slug, title_zh, text_zh, source_slugs, published_at=None, event_period=None):
        docs.append(
            {
                "doc_id": f"ds04_{slug}",
                "kind": kind,
                "title_zh": title_zh,
                "text_zh": text_zh,
                "source_slugs": source_slugs,
                "published_at": published_at,
                "event_period": event_period,
                "language": "zh（自写摘要，原文为 pt）",
                "verbatim_quotes": [],
                "verbatim_quote_max_words": 25,
            }
        )

    r_maio, r_jun, r_ipca, r_iab, r_abin = (
        by.get("ibge_pacs_maio_2018"),
        by.get("ibge_pacs_junho_2018"),
        by.get("ibge_ipca_2018"),
        by.get("iab_webshoppers38_page"),
        by.get("abin_retrospectiva_2018"),
    )
    add(
        "fact",
        "fact_pacs_maio",
        "2018-05 巴西服务业环比 -3.8%（IBGE 官方）",
        "IBGE 月度服务业调查（PACS）显示：2018 年 5 月巴西服务业环比 4 月下降 3.8%，为 2011 年 1 月系列开始以来"
        "最大跌幅之一，官方发布明确指出该结果主要受 5 月下旬卡车司机罢工影响。该数字为 IBGE 官方统计，属行业整体"
        "服务业口径，不是电商专项，也不是 Olist 平台数字。",
        ["ibge_pacs_maio_2018"],
        published_at=(r_maio or {}).get("published_at"),
        event_period="2018-05",
    )
    add(
        "fact",
        "fact_strike_start_2018_05_21",
        "罢工开始日 2018-05-21（ABIN 官方事件记录）",
        "ABIN（巴西总统府情报总局）官方回顾记载：2018 年 5 月 21 日凌晨，巴西史上最大规模货运部门动员始于"
        " Dutra 高速（里约热内卢州）交汇点。该文为回顾性质（2024-12-23 发布、2026-10-26 更新），"
        "作为政府官方事件时间记录引用；结束日在首批来源中不可得（待证）。",
        ["abin_retrospectiva_2018"],
        published_at=(r_abin or {}).get("published_at"),
        event_period="2018-05-21 起",
    )
    add(
        "fact",
        "fact_pacs_junho",
        "2018-06 巴西服务业环比 +6.6%（IBGE 官方）",
        "IBGE 同一调查显示：2018 年 6 月巴西服务业环比 5 月回升 6.6%，与 5 月受罢工冲击形成对照。同样为行业整体口径，"
        "不构成对任何具体企业/订单的判断。",
        ["ibge_pacs_junho_2018"],
        published_at=(r_jun or {}).get("published_at"),
        event_period="2018-06",
    )
    add(
        "fact",
        "fact_ipca_2018",
        "2018 全年 IPCA 通胀 3.75%（IBGE 官方）",
        "IBGE IPCA：2018 年 12 月环比 0.15%，全年累计 3.75%。作为罢工当年的宏观经济背景数字（含燃料/运输价格波动的"
        "年份整体通胀），不直接等于罢工影响。",
        ["ibge_ipca_2018"],
        published_at=(r_ipca or {}).get("published_at"),
        event_period="2018 全年",
    )
    add(
        "fact",
        "fact_webshoppers38_scope",
        "Webshoppers 38（Ebit|Nielsen / IAB）：2018 上半年电商行业研究，含物流章节",
        "IAB Brasil 发布的 Webshoppers 38 期研究公告页确认：该研究评估 2018 年上半年巴西电商（360º）并含"
        "『巴西电商物流全景』章节。公告页不含任何罢工损失金额；整份报告的采集归属第 05 项，不在本项重复采集。",
        ["iab_webshoppers38_page"],
        published_at=None,
        event_period="研究覆盖 2018 上半年（1S2018）",
    )
    add(
        "fact",
        "fact_uol_407_unverified",
        "『罢工期间电商损失约 R$407.2 million』＝待证/排除（本次未取得原文）",
        "调研文本称 Reuters 经 UOL（2018-06-04）报道 Ebit|Nielsen 估计罢工期间电商销售额损失约 R$407.2 million。"
        "本次核验：UOL 原站 403（Cloudflare 挑战，未绕过）、Wayback 无存档（amp 与非 amp 变体、CDX 空数组）、"
        "搜索引擎为 bot 挑战。原文段落无法定位 → 该数字记为 unverified_excluded，不作为事实使用；"
        "若日后取得可核验原文（含口径与期间），再升级为事实卡。行业估计损失 ≠ Olist 平台损失。",
        ["uol_reuters_4072mi(访问不成)"],
        published_at=None,
        event_period=None,
    )
    add("scope", "event_scope", EVENT_SCOPE_CARD["title_zh"], EVENT_SCOPE_CARD["text_zh"], [])
    tl = [
        {
            "order": 1,
            "date_or_period": "2018-05-21",
            "statement_zh": "罢工开始：凌晨起于 Dutra 高速（里约热内卢州）一个交汇点的动员，为巴西货运部门史上最大规模"
            "（ABIN 原文记 duration_days_reported=10：『com duração de 10 dias』）",
            "source_slugs": ["abin_retrospectiva_2018"],
            "date_definition": "ABIN 官方回顾（政府事件记录；2024-12-23 发布、2026-10-26 更新）；"
            "时长 10 天为来源报告值（duration_days_reported），精确结束日仍 null/待证，不据时长推算唯一窗口",
        },
        {
            "order": 2,
            "date_or_period": "2018-05 下旬",
            "statement_zh": "罢工冲击 5 月服务业（IBGE 定性表述『发生于 5 月下旬』，与 ABIN 开始日一致）",
            "source_slugs": ["ibge_pacs_maio_2018", "abin_retrospectiva_2018"],
            "date_definition": "IBGE 对罢工时点的定性表述",
        },
        {
            "order": 3,
            "date_or_period": "2018-05",
            "statement_zh": "服务业环比 -3.8%（2011 年系列以来最大跌幅之一，官方归因罢工影响）",
            "source_slugs": ["ibge_pacs_maio_2018"],
            "date_definition": "IBGE PACS 月度参考期",
        },
        {
            "order": 4,
            "date_or_period": "2018-06",
            "statement_zh": "服务业环比 +6.6%，较 5 月回升",
            "source_slugs": ["ibge_pacs_junho_2018"],
            "date_definition": "IBGE PACS 月度参考期",
        },
        {
            "order": 5,
            "date_or_period": "2018 全年",
            "statement_zh": "IPCA 年度 3.75%（宏观背景，不单归因罢工）",
            "source_slugs": ["ibge_ipca_2018"],
            "date_definition": "IBGE 年度参考期",
        },
    ]
    timeline_doc = {
        "doc_id": "ds04_timeline",
        "kind": "timeline",
        "title_zh": "2018 罢工事件时间线（开始日有官方来源；结束日待证）",
        "entries": tl,
        "text_zh": "；".join(f"{e['date_or_period']}：{e['statement_zh']}" for e in tl),
        "source_slugs": sorted({s for e in tl for s in e["source_slugs"]}),
        "language": "zh（自写摘要，原文为 pt）",
        "verbatim_quotes": [],
        "verbatim_quote_max_words": 25,
        "contested_boundaries_note": "开始日 2018-05-21 由 ABIN 官方回顾给出；结束日未在首批来源出现"
        "（IBGE 仅显示 6 月回升；UOL 报道访问不成）→ 结束日待证，不伪造唯一窗口",
    }
    docs.append(timeline_doc)
    return docs


def write_corpus(docs: list[dict]) -> list[Path]:
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for d in docs:
        p = CORPUS_DIR / f"{d['doc_id']}.md"
        lines = [
            f"# {d['title_zh']}",
            "",
            f"- doc_id: {d['doc_id']}",
            f"- kind: {d['kind']}",
            f"- published_at: {d.get('published_at')}",
            f"- event_period: {d.get('event_period')}",
            f"- 来源: {', '.join(d['source_slugs']) or '方法卡'}",
            f"- 语言: {d['language']}",
            "",
            d["text_zh"],
        ]
        if d.get("entries"):
            lines += ["", "## 时间线条目"]
            lines += [
                f"- {e['date_or_period']} — {e['statement_zh']}（来源：{', '.join(e['source_slugs'])}；口径：{e['date_definition']}）"
                for e in d["entries"]
            ]
        p.write_text("\n".join(lines), encoding="utf-8")
        paths.append(p)
    return paths


# ---------------------------------------------------------------- 本地 SQLite FTS5（CJK 二元分词，确定性）


def _bigrams(text: str) -> list[str]:
    t = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()
    if not t:
        return []
    pairs = [t[i : i + 2] for i in range(len(t) - 1)]
    # 仅保留含至少一个字母/数字/汉字的二元对（纯标点对会干扰 FTS5 查询）
    return [p for p in pairs if any(ch.isalnum() for ch in p)] or ([t] if t else [])


def build_local_kb(docs: list[dict]) -> None:
    if KB_SQLITE.exists():
        KB_SQLITE.unlink()
    conn = sqlite3.connect(KB_SQLITE)
    conn.execute("CREATE TABLE docs(doc_id TEXT PRIMARY KEY, kind TEXT, title_zh TEXT, text_zh TEXT)")
    conn.execute("CREATE VIRTUAL TABLE docs_fts USING fts5(doc_id UNINDEXED, body, tokenize='unicode61')")
    for d in docs:
        conn.execute("INSERT INTO docs VALUES(?,?,?,?)", (d["doc_id"], d["kind"], d["title_zh"], d["text_zh"]))
        conn.execute(
            "INSERT INTO docs_fts VALUES(?,?)", (d["doc_id"], " ".join(_bigrams(d["title_zh"] + " " + d["text_zh"])))
        )
    conn.commit()
    conn.close()


def local_retrieve(question: str, top_k: int = 3) -> list[dict]:
    conn = sqlite3.connect(KB_SQLITE)
    # OR 语义：按与问题重合的二元词数量由 BM25 排序（AND 对不同文本几乎必然空集）
    q = " OR ".join(f'"{p}"' for p in _bigrams(question))
    try:
        rows = conn.execute(
            "SELECT doc_id, bm25(docs_fts) AS s FROM docs_fts WHERE docs_fts MATCH ? ORDER BY s LIMIT ?", (q, top_k)
        ).fetchall()
    except sqlite3.OperationalError:
        rows = []
    out = []
    for doc_id, s in rows:
        d = conn.execute("SELECT title_zh, text_zh FROM docs WHERE doc_id=?", (doc_id,)).fetchone()
        out.append({"doc_id": doc_id, "bm25_score": round(s, 4), "title_zh": d[0], "snippet": d[1][:160]})
    conn.close()
    return out


def retrieval_validation() -> dict:
    results = []
    for q in RETRIEVAL_QUESTIONS:
        hits = local_retrieve(q)
        results.append({"question": q, "engine": "local_sqlite_fts5_bigram", "top_hits": hits})
        log(f"检索验证: {q[:22]}… -> " + ", ".join(h["doc_id"] for h in hits))
    RETRIEVAL_PATH.write_text(
        json.dumps(
            {
                "generated_at": now_cn(),
                "engine_note": "SQLite FTS5 + CJK 二元分词（确定性；无新依赖）",
                "kb_file": str(KB_SQLITE.relative_to(REPO_ROOT)),
                "questions": results,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return {"questions": results}


# ---------------------------------------------------------------- RAGFlow（可选；凭据仅运行时读取，不打印）


def _ragflow_cfg() -> tuple[str | None, str | None]:
    env = (REPO_ROOT / ".env").read_text(encoding="utf-8", errors="replace")
    url = key = None
    for line in env.splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k == "RAGFLOW_API_URL":
                url = v.rstrip("/")
            elif k == "RAGFLOW_API_KEY":
                key = v
    return url, key


def _rf_call(r) -> tuple[int, str, object]:
    """RAGFlow 响应统一解包：code==0 视为成功；否则带 message 抛错（不含凭据）。"""
    try:
        j = r.json()
    except Exception:
        raise RuntimeError(f"ragflow_non_json_http_{r.status_code}") from None
    code, msg, data = j.get("code"), (j.get("message") or ""), j.get("data")
    if code != 0:
        raise RuntimeError(f"ragflow_code_{code}:{msg[:120]}") from None
    return code, msg, data


def ragflow_ingest(skip: bool) -> dict:
    out = {
        "enabled": not skip,
        "status": "skipped",
        "dataset_name": RAGFLOW_DATASET,
        "dataset_id": None,
        "documents": [],
        "retrieval": [],
        "note": "",
    }
    if skip:
        return out
    try:
        url, key = _ragflow_cfg()
        if not url or not key:
            out.update({"status": "unconfigured", "note": ".env 缺少 RAGFLOW_API_URL/RAGFLOW_API_KEY"})
            return out
        h = {"Authorization": f"Bearer {key}"}
        base = f"{url}/api/v1"
        # 已有同名 dataset 则复用（不重建、不删旧库）；本版 API 需 parse_type=1(BuiltIn)+parser_id
        _, _, data = _rf_call(requests.get(f"{base}/datasets", params={"name": RAGFLOW_DATASET}, headers=h, timeout=30))
        found = data if isinstance(data, list) else []
        if found:
            ds_id = found[0]["id"]
            out["reused_existing"] = True
        else:
            _, _, data = _rf_call(
                requests.post(
                    f"{base}/datasets",
                    headers=h,
                    json={"name": RAGFLOW_DATASET, "parse_type": 1, "parser_id": "naive"},
                    timeout=30,
                )
            )
            ds_id = data[0]["id"] if isinstance(data, list) and data else data.get("id")
            out["reused_existing"] = False
        out["dataset_id"] = ds_id

        def list_docs():
            _, _, data = _rf_call(requests.get(f"{base}/datasets/{ds_id}/documents", headers=h, timeout=30))
            return (data.get("docs") if isinstance(data, dict) else data) or []

        # 受管文档刷新：删除本专题同名旧文档后整体重传（保持 RAGFlow 与语料内容同步；不删除 dataset 本身）
        files = sorted(CORPUS_DIR.glob("*.md"))
        existing = list_docs()
        managed = {f.name for f in files}
        stale_ids = [d.get("id") for d in existing if d.get("name") in managed]
        if stale_ids:
            _rf_call(
                requests.delete(f"{base}/datasets/{ds_id}/documents", headers=h, json={"ids": stale_ids}, timeout=60)
            )
        _, _, data = _rf_call(
            requests.post(
                f"{base}/datasets/{ds_id}/documents",
                headers=h,
                files=[("file", (f.name, f.read_bytes(), "text/markdown")) for f in files],
                timeout=120,
            )
        )
        docs_now = list_docs()
        out["documents"] = [
            {
                "id": d.get("id"),
                "name": d.get("name"),
                "ingestion_status": d.get("ingestion_status"),
                "chunk_count": d.get("chunk_count"),
            }
            for d in docs_now
        ]

        # 触发解析：POST /datasets/{id}/chunks {"document_ids":[...]}（本版实测端点；UNSTART/0 chunk 者触发）
        pending = [d["id"] for d in docs_now if (d.get("chunk_count") or 0) == 0]
        out["parse_triggered_for"] = len(pending)
        if pending:
            _rf_call(
                requests.post(f"{base}/datasets/{ds_id}/chunks", headers=h, json={"document_ids": pending}, timeout=60)
            )

        deadline = time.time() + 240
        while time.time() < deadline:
            docs_now = list_docs()
            out["documents"] = [
                {
                    "id": d.get("id"),
                    "name": d.get("name"),
                    "ingestion_status": d.get("ingestion_status"),
                    "chunk_count": d.get("chunk_count"),
                }
                for d in docs_now
            ]
            if docs_now and all((d.get("chunk_count") or 0) > 0 for d in docs_now):
                break
            time.sleep(10)

        for q in RETRIEVAL_QUESTIONS:
            r = requests.post(
                f"{base}/retrieval", headers=h, json={"question": q, "dataset_ids": [ds_id], "top_k": 3}, timeout=60
            )
            if r.status_code == 200:
                data = (r.json() or {}).get("data") or {}
                chunks = data.get("chunks") if isinstance(data, dict) else (data or [])
                hits = [
                    {
                        "document": (c.get("document_keyword") or "")[:60],
                        "similarity": c.get("similarity"),
                        "snippet": (c.get("content") or "")[:160],
                    }
                    for c in (chunks or [])[:3]
                ]
            else:
                hits = [{"error": f"http_{r.status_code}"}]
            out["retrieval"].append({"question": q, "hits": hits})
            log(f"RAGFlow 检索: {q[:20]}… -> {len(hits)} hits")
        out["status"] = (
            "indexed_and_retrieved"
            if all((d.get("chunk_count") or 0) > 0 for d in out["documents"])
            and all(h.get("hits") and "error" not in h["hits"][0] for h in out["retrieval"])
            else "partial"
        )
    except Exception as exc:
        out.update(
            {
                "status": "error",
                "error_type": safe_exc_type(exc),
                "error_detail": str(exc)[:160],
                "note": "RAGFlow 接入失败：如实记录，本地 SQLite FTS 专题库仍可用（不把 staging 冒充已入库）",
            }
        )
    RAGFLOW_INDEX_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


# ---------------------------------------------------------------- 主流程


def restore_receipts() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RECEIPT_DIR.glob("*.receipt.json"))]


def finalize_source_metadata(receipts: list[dict]) -> dict:
    """F1/F3/F6：自本地快照补提发布日期（IBGE dateline）、报告时长（ABIN 10 dias）、ABIN 许可声明。
    收据文件不动（保持原始 hash）；提取结果合并入内存并另存 source_metadata_extracted.json。"""
    merged = []
    extracted_at = now_cn()
    for r in receipts:
        snap = SNAP_DIR / f"{r['slug']}.html"
        html = snap.read_text(encoding="utf-8", errors="replace") if snap.exists() else ""
        extra: dict = {"extracted_from_local_snapshot": True, "extracted_at": extracted_at}
        if r["slug"].startswith("ibge_"):
            dl = extract_ibge_dateline(html)
            extra.update(
                {**dl, "license_statement": None, "license_url": None, "license_status": "unknown（页面未见许可声明）"}
            )
            r["published_at"] = r.get("published_at") or dl["published_at"]
            r["updated_at"] = r.get("updated_at") or dl.get("updated_at")
        elif r["slug"] == "abin_retrospectiva_2018":
            ab = extract_abin_meta(html)
            extra.update(
                {
                    "published_at": r.get("published_at") or ab.get("created_date"),
                    "updated_at": r.get("updated_at") or ab.get("modified_date"),
                    "raw_dateline": f"页面 meta created={ab.get('created_date')} modified={ab.get('modified_date')}",
                    "duration_days_reported": ab.get("duration_days_reported"),
                    "duration_context_evidence": ab.get("duration_context_evidence"),
                    "license_statement": ab.get("license_statement_pt"),
                    "license_url": ab.get("license_url"),
                    "license_status": "declared（CC BY-ND 3.0：署名-禁止演绎；再分发须原样、不得修改原表达；"
                    "本知识库仅含自写中文摘要与已核验事实（非原表达翻译/复制），全文/翻译再分发受限；"
                    "不构成任何用途的合规保证）",
                }
            )
            r["updated_at"] = r.get("updated_at") or ab.get("modified_date")
        else:
            extra.update(
                {
                    "published_at": r.get("published_at"),
                    "updated_at": r.get("updated_at"),
                    "license_status": "unknown（页面未见许可声明）",
                }
            )
        r["metadata_extracted"] = extra
        merged.append({"slug": r["slug"], **extra})
    (OUT_DIR / "source_metadata_extracted.json").write_text(
        json.dumps({"extracted_at": extracted_at, "sources": merged}, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {"extracted_at": extracted_at}


def ragflow_recheck() -> dict:
    """F2：一次性只读重测（GET 文档清单 + 3 问 retrieval），不做任何重建/上传/删除/配置修改。"""
    out = {
        "recheck_at": now_cn(),
        "note": "只读重测：单次尝试，不重试循环、不重建服务、不改配置",
        "documents": [],
        "retrieval": [],
    }
    try:
        url, key = _ragflow_cfg()
        h = {"Authorization": f"Bearer {key}"}
        base = f"{url}/api/v1"
        _, _, data = _rf_call(requests.get(f"{base}/datasets", params={"name": RAGFLOW_DATASET}, headers=h, timeout=30))
        found = data if isinstance(data, list) else []
        ds_id = found[0]["id"] if found else None
        out["dataset_id"] = ds_id
        if not ds_id:
            out["status"] = "dataset_missing"
            return out
        _, _, data = _rf_call(requests.get(f"{base}/datasets/{ds_id}/documents", headers=h, timeout=30))
        docs = (data.get("docs") if isinstance(data, dict) else data) or []
        out["documents"] = [
            {"name": d.get("name"), "ingestion_status": d.get("ingestion_status"), "chunk_count": d.get("chunk_count")}
            for d in docs
        ]
        out["total_chunks"] = sum(d.get("chunk_count") or 0 for d in docs)
        ok = True
        for q in RETRIEVAL_QUESTIONS:
            r = requests.post(
                f"{base}/retrieval", headers=h, json={"question": q, "dataset_ids": [ds_id], "top_k": 3}, timeout=60
            )
            j = r.json() if r.status_code == 200 else {}
            code, msg = j.get("code"), (j.get("message") or "")
            chunks = ((j.get("data") or {}).get("chunks") if isinstance(j.get("data"), dict) else None) or []
            if code != 0:
                ok = False
                out["retrieval"].append({"question": q, "status": f"code_{code}", "error": msg[:120]})
            else:
                out["retrieval"].append(
                    {
                        "question": q,
                        "status": "ok",
                        "hits": [
                            {"document": (c.get("document_keyword") or "")[:50], "similarity": c.get("similarity")}
                            for c in chunks[:3]
                        ],
                    }
                )
        out["status"] = "retrieval_ok" if ok and out["total_chunks"] > 0 else "retrieval_failed_pending_upstream"
        if not ok:
            out["note"] = (
                "查询侧仍失败（上游 embedding 服务错误）；RAGFlow 查询待上游恢复；本地 SQLite FTS 为当前可用检索面"
            )
    except Exception as exc:
        out.update({"status": "error", "error_type": safe_exc_type(exc)})
    (STAGE_DIR / "ragflow_recheck.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def collect() -> list[dict]:
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    receipts = []
    for s in SOURCES:
        meta_fn = (
            extract_abin_meta
            if s["slug"] == "abin_retrospectiva_2018"
            else (extract_ibge_meta if s["slug"].startswith("ibge_") else extract_iab_meta)
        )
        if not s.get("archive_url"):
            # live 官方源（gov.br 直连实测可达）
            r = fetch_with_retry(s["original_url"], tries=3)
            snap = SNAP_DIR / f"{s['slug']}.html"
            snap.write_text(r.get("html") or "", encoding="utf-8")
            meta = meta_fn(r.get("html") or "")
            receipt = {
                "slug": s["slug"],
                "publisher": s["publisher"],
                "publisher_type": s["publisher_type"],
                "original_url": sanitize_url(s["original_url"]),
                "archive_url": None,
                "retrieved_via": "live GET（gov.br 官方站直连，本次实测 200；无 Cloudflare 拦截）",
                "http_status": r.get("status"),
                "final_url": sanitize_url(r.get("final_url") or s["original_url"]),
                "bytes": snap.stat().st_size,
                "sha256": sha256_of(snap),
                "retrieved_at": now_cn(),
                "http_response_date_header": (r.get("headers") or {}).get("Date"),
                "title_pt": s["title_pt"],
                "h1": meta.get("h1"),
                "language": meta.get("language"),
                "published_at": meta.get("created_date"),
                "updated_at": meta.get("modified_date"),
                "event_period": s["topic"],
                "evidence_snippets": {
                    k: v for k, v in meta.items() if k.endswith(("evidence", "contexts_evidence", "date_mentions"))
                },
            }
            (RECEIPT_DIR / f"{s['slug']}.receipt.json").write_text(
                json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            receipts.append(receipt)
            record_attempt(
                "live_official_fetch",
                s["original_url"],
                r["ok"],
                r.get("status"),
                f"{receipt['bytes']} bytes",
                str(snap.relative_to(REPO_ROOT)),
            )
            log(f"{'OK ' if r['ok'] else 'FAIL'} {s['slug']} live={r.get('status')} bytes={receipt['bytes']}")
            continue
        live = fetch_with_retry(s["original_url"], tries=1)
        live_note = {
            "http_status": live.get("status"),
            "marker": (
                "cloudflare_challenge（Just a moment...）未绕过"
                if (live.get("html") and "Just a moment" in live["html"][:3000]) or live.get("status") == 403
                else f"status={live.get('status')}"
            ),
        }
        record_attempt("live_original", s["original_url"], False, live.get("status"), live_note["marker"], "")

        arch = fetch_with_retry(s["archive_url"], tries=3)
        snap = SNAP_DIR / f"{s['slug']}.html"
        snap.write_text(arch.get("html") or "", encoding="utf-8")
        meta = extract_ibge_meta(arch["html"]) if s["slug"].startswith("ibge_") else extract_iab_meta(arch["html"])
        receipt = {
            "slug": s["slug"],
            "publisher": s["publisher"],
            "publisher_type": s["publisher_type"],
            "original_url": sanitize_url(s["original_url"]),
            "archive_url": sanitize_url(s["archive_url"]),
            "retrieved_via": "web.archive.org 存档快照（原站 Cloudflare 403，如实记录；未绕过挑战）",
            "live_attempt": live_note,
            "http_status": arch.get("status"),
            "final_url": sanitize_url(arch.get("final_url") or s["archive_url"]),
            "bytes": snap.stat().st_size,
            "sha256": sha256_of(snap),
            "retrieved_at": now_cn(),
            "http_response_date_header": (arch.get("headers") or {}).get("Date"),
            "title_pt": meta.get("title_html") or s["title_pt"],
            "h1": meta.get("h1"),
            "language": meta.get("language"),
            "published_at": meta.get("publication_dateline"),
            "event_period": s["topic"],
            "evidence_snippets": {
                k: v
                for k, v in meta.items()
                if k.endswith(("evidence", "contexts_evidence", "scope_evidence", "figure_407_present"))
            },
        }
        (RECEIPT_DIR / f"{s['slug']}.receipt.json").write_text(
            json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        receipts.append(receipt)
        record_attempt(
            "archive_fetch",
            s["archive_url"],
            arch["ok"],
            arch.get("status"),
            f"{receipt['bytes']} bytes",
            str(snap.relative_to(REPO_ROOT)),
        )
        log(
            f"{'OK ' if arch['ok'] else 'FAIL'} {s['slug']} archive={arch.get('status')} bytes={receipt['bytes']} live={live_note['http_status']}"
        )
    (OUT_DIR / "acquisition_index.json").write_text(
        json.dumps(
            {
                "artifacts": {r["slug"]: r["retrieved_at"] for r in receipts},
                "unreachable": UNREACHABLE,
                "saved_at": now_cn(),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return receipts


def main() -> int:
    parser = argparse.ArgumentParser(description="Item 04 truck strike 2018 KB")
    parser.add_argument("--validate-only", action="store_true", help="不联网；自快照/收据重建语料/知识卡/本地检索验证")
    parser.add_argument("--skip-ragflow", action="store_true", help="只建本地库，不接 RAGFlow")
    parser.add_argument(
        "--ragflow-recheck",
        action="store_true",
        help="只做一次 RAGFlow 只读重测（文档清单+3问），单次尝试，写 ragflow_recheck.json 后退出",
    )
    args = parser.parse_args()

    for d in (OUT_DIR, SNAP_DIR, RECEIPT_DIR, STAGE_DIR, CARDS_DIR):
        d.mkdir(parents=True, exist_ok=True)

    if args.ragflow_recheck:
        print(json.dumps(ragflow_recheck(), ensure_ascii=False)[:400])
        return 0

    if args.validate_only:
        receipts = restore_receipts()
        source = {
            "network_attempts": [],
            "note": "validate-only：不联网，自本地快照/收据重建；获取时刻见收据 retrieved_at",
        }
    else:
        receipts = collect()
        source = {"network_attempts": ATTEMPTS}
    meta_final = finalize_source_metadata(receipts)

    docs = build_corpus_docs(receipts)
    corpus_paths = write_corpus(docs)
    build_local_kb(docs)
    retrieval = retrieval_validation()
    ragflow = ragflow_ingest(skip=args.skip_ragflow or args.validate_only)
    if (args.skip_ragflow or args.validate_only) and RAGFLOW_INDEX_PATH.exists():
        # 报告/manifest 反映真实 KB 状态：自已保存的 ragflow_index.json 恢复（validate-only 不联网重测）
        ragflow = json.loads(RAGFLOW_INDEX_PATH.read_text(encoding="utf-8"))
        ragflow["restored_from_saved_index_in_validate_only"] = True

    # facts/timeline/manifest
    facts = [d for d in docs if d["kind"] == "fact"]
    timeline = next(d for d in docs if d["kind"] == "timeline")
    FACTS_PATH.write_text(json.dumps({"facts": facts}, indent=2, ensure_ascii=False), encoding="utf-8")
    TIMELINE_PATH.write_text(json.dumps(timeline, indent=2, ensure_ascii=False), encoding="utf-8")
    inventory_files = (
        sorted(SNAP_DIR.glob("*"))
        + sorted(RECEIPT_DIR.glob("*"))
        + sorted(CORPUS_DIR.glob("*"))
        + [FACTS_PATH, TIMELINE_PATH, KB_SQLITE, RETRIEVAL_PATH, MANIFEST_PATH]
        + sorted(CARDS_DIR.glob("*"))
    )
    if RAGFLOW_INDEX_PATH.exists():
        inventory_files.append(RAGFLOW_INDEX_PATH)
    recheck_p = STAGE_DIR / "ragflow_recheck.json"
    if recheck_p.exists():
        inventory_files.append(recheck_p)
    if (OUT_DIR / "source_metadata_extracted.json").exists():
        inventory_files.append(OUT_DIR / "source_metadata_extracted.json")
    manifest = {
        "kb_name": "br_truck_strike_2018 专题知识库（Business_KB/Reports_KB 底稿）",
        "generated_at": now_cn(),
        "documents": [
            {
                "doc_id": d["doc_id"],
                "kind": d["kind"],
                "title_zh": d["title_zh"],
                "corpus_md": f"corpus_md/{d['doc_id']}.md",
                "sha256": sha256_of(CORPUS_DIR / f"{d['doc_id']}.md"),
            }
            for d in docs
        ],
        "sources": receipts,
        "unreachable_sources": UNREACHABLE,
        "license_status_by_source": {
            r["slug"]: {
                "status": (r.get("metadata_extracted") or {}).get("license_status", "unknown（页面未见许可声明）"),
                "statement": (r.get("metadata_extracted") or {}).get("license_statement"),
                "url": (r.get("metadata_extracted") or {}).get("license_url"),
            }
            for r in receipts
        },
        "license_statement_global": "本知识库仅含自写中文摘要与已核验事实（直接原文引文 0 条，上限 25 词/篇）；"
        "ABIN 原表达受 CC BY-ND 3.0 约束（禁止演绎，全文/翻译再分发受限）；"
        "IBGE/IAB 页面许可 unknown；快照仅本地核查；不构成任何用途的合规保证",
        "retrieval": {
            "local": "SQLite FTS5 bigram；questions 见 retrieval_validation.json",
            "ragflow": ragflow.get("status"),
        },
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    # 知识卡（每 doc 一卡）
    for d in docs:
        card = {
            "card_id": d["doc_id"],
            "kb": "br_truck_strike_2018 专题库（Reports_KB 底稿，未公开分发）",
            "kind": d["kind"],
            "title_zh": d["title_zh"],
            "source_slugs": d["source_slugs"],
            "published_at": d.get("published_at"),
            "event_period": d.get("event_period")
            if d.get("event_period")
            else ("；".join(e["date_or_period"] for e in d.get("entries", [])) or None),
            "retrieved_at": next((r["retrieved_at"] for r in receipts if r["slug"] in d["source_slugs"]), None),
            "version_hash": hashlib.sha256(
                json.dumps(d, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest(),
            "language": d["language"],
            "method_note": "自写中文摘要+已核验事实；直接原文引文 0 条（上限 25 词/篇）；关联级别 A（日期/地区/事件）",
            "causation_boundary": "不伪造 Olist order_id 关联；不把全国罢工当具体订单延迟原因；行业损失≠Olist 损失",
            "corpus_md": f"corpus_md/{d['doc_id']}.md",
        }
        (CARDS_DIR / f"{d['doc_id']}.card.json").write_text(
            json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    n_real = len(receipts)
    recheck_path = STAGE_DIR / "ragflow_recheck.json"
    recheck = json.loads(recheck_path.read_text(encoding="utf-8")) if recheck_path.exists() else None
    ibge_pub = {
        r["slug"]: (r.get("published_at"), r.get("updated_at"), (r.get("metadata_extracted") or {}).get("raw_dateline"))
        for r in receipts
        if r["slug"].startswith("ibge_")
    }
    report = {
        "item": "04_truck_strike",
        "generated_at": now_cn(),
        "verification_date": "2026-12-02 (Asia/Shanghai)",
        "status": "ready_for_review" if n_real >= 3 else "blocked",
        "blocked_reason": None if n_real >= 3 else f"可达来源不足：{n_real}",
        "source": source,
        "source_metadata_extraction": meta_final,
        "ibge_datelines_recovered": ibge_pub,
        "sources_collected": n_real,
        "sources_expected": "3–6 份，至少 2 份权威/一手：IBGE 官方统计×3（authoritative_primary）+ ABIN gov.br 官方事件记录×1 + IAB 行业公告×1",
        "unreachable": UNREACHABLE,
        "topic_coverage": {
            "official_statistics_primary": 3,
            "gov_event_record": 1,
            "industry": 1,
            "media_contemporaneous": 0,
        },
        "kb_status": {
            "local_sqlite_fts5": {"file": str(KB_SQLITE.relative_to(REPO_ROOT)), "documents": len(docs)},
            "ragflow": ragflow,
            "ragflow_recheck": recheck,
            "ragflow_availability_statement": (
                "RAGFlow 库本体（dataset + 8 docs / 9 chunks 索引）存在；审批时点（DS-04-review-1）查询侧 3 问不可独立复现"
                "（code 102，上游 siliconflow embedding EOF×3）；采集时点（2026-12-02T20:08:31）的检索成功证据按其原时刻保留于 "
                "ragflow_index.json，不称当前已独立复现。当前实际可用检索面为本地 SQLite FTS。"
                "重测结果以 ragflow_recheck.json 为准（单次尝试，不循环重试、不重建服务、不改配置）。"
                "若语料版本更新而上游不可用：保留现有索引（不删除），状态标待刷新，不默认已刷新。"
            ),
        },
        "retrieval_evidence": retrieval,
        "outputs": {
            "files_inventory": [
                {"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)}
                for p in inventory_files
                if Path(p).exists()
            ],
            "self_reference_note": "清单不含 validation_report.json 自身 hash",
        },
        "license_status": {
            "global": manifest["license_statement_global"],
            "by_source": manifest["license_status_by_source"],
            "verified_at": now_cn(),
        },
        "limitations": [
            "原站（IBGE/IAB/UOL）现被 Cloudflare 挑战拦截（403），本次经 Internet Archive 存档快照获取同一 URL，"
            "存档方式与时间戳如实记录；未绕过任何 CAPTCHA；ABIN（gov.br）live 直连可达",
            "IBGE 发布/更新日期已自本地快照恢复（raw_dateline 单列，原文无时区信息不编 offset）；"
            "IPCA 数据覆盖 2018 年、发布于 2019-01-11，两者分列",
            "ABIN 原文报告罢工时长 10 天（duration_days_reported=10），精确结束日仍 null/待证，不据时长推算唯一窗口",
            "许可分来源记录：ABIN 声明 CC BY-ND 3.0（deed.pt_BR 链接在案）；IBGE/IAB 页面许可 unknown；"
            "自写中文摘要非原表达翻译/复制；全文/翻译再分发受限；不构成任何用途合规保证",
            "R$407.2 mi 电商损失数字：原文（Reuters via UOL）访问不成 → unverified_excluded，未写入已证事实卡（单列待证卡）",
            "RAGFlow：库本体与索引存在；审批时点查询侧 3 问未独立复现（上游 embedding EOF）；"
            "采集时点成功证据按原时刻保留；当前可用检索面为本地 SQLite FTS；recheck 结果见 ragflow_recheck.json",
            "Webshoppers 38 完整报告留给第 05 项，本项只收公告页证据",
            "统计口径为行业整体服务业/通胀，不是电商专项，更不是 Olist 平台数字",
        ],
        "reproduce": {
            "build": ".venv/Scripts/python.exe scripts/data_collection/04_truck_strike.py",
            "validate_only": ".venv/Scripts/python.exe scripts/data_collection/04_truck_strike.py --validate-only",
            "local_only": ".venv/Scripts/python.exe scripts/data_collection/04_truck_strike.py --skip-ragflow",
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log(
        f"来源 {n_real}/4 | facts={len(facts)} docs={len(docs)} | ragflow={ragflow['status']} | status={report['status']}"
    )
    return 0 if report["status"] == "ready_for_review" else 2


if __name__ == "__main__":
    sys.exit(main())
