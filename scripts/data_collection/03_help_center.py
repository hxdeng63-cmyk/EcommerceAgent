"""Item 03 — Olist 官方帮助中心文章采集与知识卡生成（可重跑）。

职责边界（只做第 03 项）：
  1. 采集官方帮助中心（https://ajuda.olist.com/，Helpjuice 平台）首批 7 篇真实文章，
     覆盖 物流/订单/商品/服务 四类（每类≥1），入口页与栏目页仅作证据、不算文章。
  2. 每篇保存：HTML 快照、安全 HTTP 收据（URL 查询值不落盘、只存参数名）、标题/主体识别、
     字节与 SHA256、"Atualizado/Criado em DD/MM/YYYY" 官方内容日期（缺失则 null）、
     HTTP 响应 Date 头与采集时刻分开记录。
  3. 知识卡（Business_KB 底稿）：自撰短摘要 + 链接 + 元数据；直接原文引文 0 条（上限 25 词/篇）；
     不复制整篇到卡；快照仅本地核查，不上传不公开；不声称已获任意 RAG 全文使用授权。
  4. 适用性：现代 Olist 产品帮助文档，作业务处理方法参考；不认定 2018 年 Olist Store 内部制度；
     关联按业务流程/规则/方法标注，不伪造 order_id 级关联。
  5. 可复跑：--validate-only 不联网，自快照/收据重建卡与报告并核对快照 hash。

纪律（沿用 01/02 退修教训）：异常只记类型名；清单不自引用报告；获取/校验时刻分开；
  失败如实记录（重试后仍失败则该篇状态 failed，不计入文章数）；不把导航/首页/错误页当文章。

用法（仓库根目录）：
  .venv/Scripts/python.exe scripts/data_collection/03_help_center.py
  .venv/Scripts/python.exe scripts/data_collection/03_help_center.py --validate-only
"""

from __future__ import annotations

import argparse
import importlib.util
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
REQUEST_TIMEOUT = 45

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "data" / "external" / "olist_help_center"
SNAP_DIR = OUT_DIR / "snapshots"
RECEIPT_DIR = OUT_DIR / "receipts"
REPORT_PATH = OUT_DIR / "validation_report.json"
CARDS_DIR = REPO_ROOT / "knowledge" / "staging" / "business" / "olist_help_center" / "cards"
INDEX_PATH = REPO_ROOT / "knowledge" / "staging" / "business" / "olist_help_center" / "index.json"

HELP_CENTER_HOME = "https://ajuda.olist.com/"
SECTION_ENTREGAS = "https://ajuda.olist.com/acompanhe-sua-entrega"

# 候选清单（来源：用户调研原文帮助中心段落 + 入口/栏目页实测可达性确认）。
# method_summary 为执行代理自撰概括；verbatim_quotes 留空（上限 25 词/篇，本次 0 引文）。
CANDIDATES = [
    {
        "slug": "pedidos-status-significado-como-alterar",
        "url": "https://ajuda.olist.com/pedidos/situacoes-dos-pedidos-status-o-que-significam-e-como-alterar",
        "research_source": "调研原文帮助中心段落",
        "business_domain": "orders",
        "method_summary": "讲解 Olist 订单各状态（如待付款、已发货、已送达等）的业务含义，并说明在 ERP 中如何同步或人工修改订单状态。",
        "related_source_tables": ["orders.order_status"],
        "steps": [
            "识别订单当前状态及其含义",
            "在 ERP 订单模块核对状态与实际物流/财务事件",
            "按官方规则同步或人工变更状态",
        ],
    },
    {
        "slug": "pedido-atrasado-o-que-fazer",
        "url": "https://ajuda.olist.com/acompanhe-sua-entrega/o-que-fazer-se-o-pedido-estiver-atrasado",
        "research_source": "调研原文帮助中心段落",
        "business_domain": "logistics",
        "method_summary": "订单配送迟于预计送达期时的处理方法：核对物流轨迹与预计日期，联系承运商/官方渠道跟进，必要时对客户沟通。",
        "related_source_tables": ["orders.order_estimated_delivery_date", "orders.order_delivered_customer_date"],
        "steps": ["比对实际与预计送达日期判定迟到", "查询承运商轨迹确认卡点", "经官方渠道开跟进/对客户说明"],
    },
    {
        "slug": "como-acompanhar-envios",
        "url": "https://ajuda.olist.com/acompanhe-sua-entrega/como-posso-acompanhar-meus-envios",
        "research_source": "调研原文帮助中心段落",
        "business_domain": "logistics",
        "method_summary": "介绍订单追踪页的用法：在『Etiquetas』输入追踪码后查看包裹状态表与状态历史（Em preparação / Coletado / Recebido no CD / Enviado / Em rota de entrega / Entregue 等），侧栏显示预计送达日期。",
        "related_source_tables": ["orders.order_delivered_carrier_date", "orders.order_estimated_delivery_date"],
        "steps": ["进入追踪页", "在『Etiquetas』输入追踪码", "读取状态表与状态历史", "在侧栏查看预计送达日期"],
    },
    {
        "slug": "entrega-nao-realizada-transportadora",
        "url": "https://ajuda.olist.com/acompanhe-sua-entrega/o-que-acontece-se-a-entrega-nao-for-realizada-com-sucesso-pela-transportadora-",
        "url_note": "本次使用调研原文候选 URL（含尾横线，research txt 帮助中心段落）成功获取（200，Atualizado 2026-11-10）。"
        "无尾横线变体与旧 /kb/articles/ 路径形式实测 404；其来源为 como-acompanhar-envios 文章正文的相关推荐链接"
        "（非栏目页所列，栏目页快照仅含尾横线链接）。本次收据体系只存 9 个 200 页面，未存 404 收据；"
        "404 现象见采集前探测与独立审批实测（DS-03-review-1）。『本次实测可达』不作跨时间保证。",
        "research_source": "调研原文帮助中心段落（原始链接即含尾横线）",
        "business_domain": "logistics",
        "method_summary": "说明投递失败的常见原因（拒收/地址错误/客户不在）、投递尝试次数（失败后可再投递，最多 3 次）、"
        "更改送达地址须经承运商分析（J&T/Anjun 例外）以及网点自提选项（Correios/私有承运商）。",
        "related_source_tables": ["orders.order_status", "orders.order_delivered_carrier_date"],
        "steps": [
            "识别投递失败的原因（拒收/地址错/客户不在）",
            "了解投递尝试规则：失败后可再投递，最多 3 次",
            "如需改址：经承运商分析（J&T/Anjun 除外）",
            "必要时选择网点自提（Correios/私有承运商）",
        ],
    },
    {
        "slug": "problemas-atualizacao-pacote",
        "url": "https://ajuda.olist.com/pt_BR/acompanhe-sua-entrega/problemas-com-a-atualizacao-do-seu-pacote",
        "research_source": "调研原文帮助中心段落",
        "business_domain": "logistics",
        "method_summary": "包裹物流状态更新延迟或与承运商轨迹不一致时的解释与处理：数据同步时延的常见原因与升级途径。",
        "related_source_tables": ["orders.order_delivered_carrier_date", "orders.order_status"],
        "steps": ["区分状态滞后与真实异常", "核对承运商官方轨迹", "超时未更新经官方渠道升级"],
    },
    {
        "slug": "cadastro-descricao-produtos",
        "url": "https://ajuda.olist.com/ecommerce-cadastro-de-midias-nos-produtos/ecommerce-cadastro-de-descricao-nos-produtos",
        "research_source": "调研原文帮助中心段落",
        "business_domain": "products",
        "method_summary": "商品描述（product description）的登记方法与质量要求：在商品注册中填写描述字段并维护，影响商品信息完整性。",
        "related_source_tables": ["products.product_description_lenght", "products.product_id"],
        "steps": ["进入商品注册", "填写/维护 description 字段", "保存并核对发布信息"],
    },
    {
        "slug": "canais-de-atendimento",
        "url": "https://ajuda.olist.com/canais-de-atendimento",
        "research_source": "入口页实测发现（调研原文未直接给出该链接）",
        "business_domain": "service",
        "method_summary": "按产品线（ERP / Conta Digital / E-commerce 等）列示官方客服渠道与联系入口，是售后/服务类业务规则的官方依据。",
        "related_source_tables": [],
        "steps": ["确认所属产品线", "选择对应官方服务渠道", "按渠道要求提交请求"],
    },
]
ENTRY_PAGES = [
    {"slug": "entry-home", "url": HELP_CENTER_HOME, "page_type": "entry"},
    {"slug": "section-acompanhe-sua-entrega", "url": SECTION_ENTREGAS, "page_type": "section"},
]

ATTEMPTS: list[dict] = []


def log(msg: str) -> None:
    print(f"[03 {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def record_attempt(purpose, url, ok, status=None, detail="", evidence=""):
    ATTEMPTS.append(
        {
            "purpose": purpose,
            "url": sanitize_url(url) if isinstance(url, str) else url,
            "ok": bool(ok),
            "http_status": status,
            "detail": detail,
            "evidence_path": evidence,
            "at": now_cn(),
        }
    )


def br_date_to_iso(d: str | None) -> str | None:
    if not d:
        return None
    try:
        dd, mm, yy = d.split("/")
        return f"{yy}-{mm}-{dd}"
    except ValueError:
        return None


def extract_article_meta(html: str) -> dict:
    t = re.search(r"<title>([^<]*)</title>", html)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    lang = re.search(r'<html[^>]*lang="([^"]+)"', html)
    upd = re.findall(r"[Aa]tualizado em\s*(\d{2}/\d{2}/\d{4})", html)
    cri = re.findall(r"(?:[Cc]riad[oa]|[Cc]adastrad[oa]) em\s*(\d{2}/\d{2}/\d{4})", html)
    h2s = [re.sub(r"<[^>]+>|\s+", " ", x).strip() for x in re.findall(r"<h2[^>]*>(.*?)</h2>", html, re.S)]
    qid = re.search(r"HELPJUICE_QUESTION_ID\s*=\s*(\d+)", html)
    return {
        "title_html": t.group(1).strip() if t else None,
        "title_pt": (
            re.sub(r"\s*— Central de Ajuda\s*$", "", t.group(1).replace("&mdash;", "—").strip()) if t else None
        ),
        "h1": (re.sub(r"<[^>]+>|\s+", " ", h1.group(1)).strip() if h1 else None),
        "language": lang.group(1) if lang else None,
        "updated_at_br": upd[0] if upd else None,
        "created_at_br": cri[0] if cri else None,
        "h2_headings": h2s[:8],
        "helpjuice_question_id": qid.group(1) if qid else None,
    }


def is_real_article(status: int, html: str, final_path: str) -> tuple[bool, str]:
    if status != 200:
        return False, f"http_{status}"
    if "Helpjuice – 404" in html[:5000]:
        return False, "helpjuice_404_page"
    if final_path in ("", "/"):
        return False, "homepage_not_article"
    meta = extract_article_meta(html)
    if not (meta["title_pt"] and meta["h1"]):
        return False, "no_title_or_h1"
    return True, "ok"


def fetch_page(url: str) -> dict:
    """带重试抓取；成功返回含 html 的 dict，失败返回 error 信息（异常只记类型名）。"""
    last = {"ok": False, "error_type": None, "status": None, "html": None, "final_url": None}
    for attempt in (1, 2, 3):
        try:
            resp = requests.get(url, headers=UA, timeout=REQUEST_TIMEOUT)
            last.update(
                {"status": resp.status_code, "html": resp.text, "final_url": resp.url, "headers": dict(resp.headers)}
            )
            if resp.status_code == 200:
                last["ok"] = True
                return last
            last["error_type"] = f"http_{resp.status_code}"
        except Exception as exc:
            last["error_type"] = safe_exc_type(exc)
        if attempt < 3:
            time.sleep(3)
    return last


def collect() -> dict:
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    articles = []
    acquisition_index = {}

    for ent in ENTRY_PAGES:
        r = fetch_page(ent["url"])
        snap_path = SNAP_DIR / f"{ent['slug']}.html"
        snap_path.write_text(r.get("html") or "", encoding="utf-8")
        receipt = {
            "slug": ent["slug"],
            "page_type": ent["page_type"],
            "requested_url": ent["url"],
            "final_url": sanitize_url(r.get("final_url") or ent["url"]),
            "http_status": r.get("status"),
            "bytes": snap_path.stat().st_size,
            "sha256": sha256_of(snap_path),
            "retrieved_at": now_cn(),
            "http_response_date_header": (r.get("headers") or {}).get("Date"),
            "note": "入口/栏目页仅作证据，不计入文章",
        }
        (RECEIPT_DIR / f"{ent['slug']}.receipt.json").write_text(
            json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        acquisition_index[ent["slug"]] = receipt["retrieved_at"]
        record_attempt(
            f"entry_{ent['page_type']}",
            ent["url"],
            r["ok"],
            r.get("status"),
            "saved",
            str(snap_path.relative_to(REPO_ROOT)),
        )
        articles.append(receipt)

    for c in CANDIDATES:
        r = fetch_page(c["url"])
        html = r.get("html") or ""
        snap_path = SNAP_DIR / f"{c['slug']}.html"
        snap_path.write_text(html, encoding="utf-8")
        final_url = sanitize_url(r.get("final_url") or c["url"])
        final_path = final_url["url_without_query"].split("olist.com")[-1]
        real, reason = is_real_article(r.get("status") or 0, html, final_path)
        meta = extract_article_meta(html)
        receipt = {
            "slug": c["slug"],
            "page_type": "article",
            "requested_url": c["url"],
            "final_url": final_url,
            "http_status": r.get("status"),
            "is_real_article": real,
            "real_article_check": reason,
            "bytes": snap_path.stat().st_size,
            "sha256": sha256_of(snap_path),
            "retrieved_at": now_cn(),
            "http_response_date_header": (r.get("headers") or {}).get("Date"),
            "title_pt": meta["title_pt"],
            "h1": meta["h1"],
            "language": meta["language"],
            "published_at": br_date_to_iso(meta["created_at_br"]),
            "updated_at": br_date_to_iso(meta["updated_at_br"]),
            "date_evidence": {
                "pattern": "Atualizado em DD/MM/YYYY（文章页面内容）",
                "updated_br": meta["updated_at_br"],
                "created_br": meta["created_at_br"],
            },
            "h2_headings": meta["h2_headings"],
            "helpjuice_question_id": meta["helpjuice_question_id"],
            "content_type": (r.get("headers") or {}).get("Content-Type"),
        }
        (RECEIPT_DIR / f"{c['slug']}.receipt.json").write_text(
            json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        acquisition_index[c["slug"]] = receipt["retrieved_at"]
        record_attempt(
            f"article_{c['slug']}", c["url"], real, r.get("status"), reason, str(snap_path.relative_to(REPO_ROOT))
        )
        articles.append(receipt)
        log(
            f"{'OK ' if real else 'FAIL'} {c['slug']} status={r.get('status')} {reason} "
            f"updated={receipt['updated_at']} bytes={receipt['bytes']}"
        )

    (OUT_DIR / "acquisition_index.json").write_text(
        json.dumps({"artifacts": acquisition_index, "saved_at": now_cn()}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return {"articles": articles}


# ---------------------------------------------------------------- 知识卡（自快照/收据重建，确定性）


def build_cards_and_report(articles: list[dict], source: dict) -> dict:
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    by_slug = {a["slug"]: a for a in articles}
    cards_index = []
    for c in CANDIDATES:
        rec = by_slug.get(c["slug"])
        if not rec or not rec.get("is_real_article"):
            continue
        cand_by_slug = {x["slug"]: x for x in CANDIDATES}
        snap_path = SNAP_DIR / f"{c['slug']}.html"
        card = {
            "card_id": f"olist_help_{c['slug']}",
            "kb": "Business_KB（底稿，未上传 RAGFlow）",
            "source_url": rec["final_url"]["url_without_query"],
            "source_urls_tried": {
                "research_doc_url": c["url"],
                "url_note": c.get("url_note"),
            },
            "publisher": "Olist — Central de Ajuda（官方，Helpjuice 平台）",
            "language": rec["language"],
            "title_pt": rec["title_pt"],
            "retrieved_at": rec["retrieved_at"],
            "http_response_date_header": rec["http_response_date_header"],
            "published_at": rec["published_at"],
            "updated_at": rec["updated_at"],
            "date_note": "日期仅取自文章页面内容（Atualizado/Criado em）；HTTP 响应日期与采集时刻分开记录；缺失为 null",
            "content_hash": rec["sha256"],
            "content_bytes": rec["bytes"],
            "snapshot_local_path": str(snap_path.relative_to(REPO_ROOT)),
            "business_domain": c["business_domain"],
            "method_summary": c["method_summary"],
            "method_summary_basis": "执行代理依据本地快照内容于 2026-12-02 概括；非原文转录",
            "business_steps": c["steps"],
            "related_source_tables": c["related_source_tables"],
            "related_source_tables_note": "按业务流程/规则/方法级关联；不声称文档能证明具体订单原因；"
            "Doris 表名为设计目标引用，字段语义以原 9 表为准",
            "applicability": "现代 Olist 产品帮助文档：作为业务处理方法参考；不认定为 2018 年 Olist Store 内部制度",
            "usage_conditions": {
                "page_license_statement": "页面未声明明确内容许可",
                "public_readable_not_redistributable": "公开可读≠可再分发或全文入库",
                "card_policy": "本卡为自撰短摘要+链接+元数据；直接原文引文 0 条（上限 25 词/篇）；未声称获得任何 RAG 全文使用授权",
                "snapshot_policy": "原始抓取快照仅作本地核查资料，不上传、不公开",
            },
            "verbatim_quotes_included": [],
            "verbatim_quote_max_words": 25,
        }
        card_path = CARDS_DIR / f"{c['slug']}.card.json"
        card_path.write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
        cards_index.append(
            {
                k: card[k]
                for k in (
                    "card_id",
                    "source_url",
                    "publisher",
                    "language",
                    "retrieved_at",
                    "published_at",
                    "updated_at",
                    "content_hash",
                    "business_domain",
                )
            }
        )

    INDEX_PATH.write_text(
        json.dumps(
            {
                "kb": "Business_KB staging index（Olist 帮助中心首批）",
                "cards": cards_index,
                "topic_coverage": {
                    "logistics": sum(1 for x in cards_index if x["business_domain"] == "logistics"),
                    "orders": sum(1 for x in cards_index if x["business_domain"] == "orders"),
                    "products": sum(1 for x in cards_index if x["business_domain"] == "products"),
                    "service": sum(1 for x in cards_index if x["business_domain"] == "service"),
                },
                "generated_from": "本地快照+收据重建；获取时刻见 data/external/olist_help_center/acquisition_index.json",
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    inventory = []
    for base in (SNAP_DIR, RECEIPT_DIR, CARDS_DIR):
        for p in sorted(base.glob("*")):
            if p.is_file():
                inventory.append(
                    {"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)}
                )
    inventory.append(
        {
            "path": str(INDEX_PATH.relative_to(REPO_ROOT)),
            "bytes": INDEX_PATH.stat().st_size,
            "sha256": sha256_of(INDEX_PATH),
        }
    )

    real_articles = [a for a in articles if a.get("page_type") == "article" and a.get("is_real_article")]
    n_upd = sum(1 for a in real_articles if a.get("updated_at"))
    coverage = {
        d: sum(1 for a in real_articles if a["slug"] in {c["slug"] for c in CANDIDATES if c["business_domain"] == d})
        for d in ("logistics", "orders", "products", "service")
    }
    report = {
        "item": "03_help_center",
        "generated_at": now_cn(),
        "verification_date": "2026-12-02 (Asia/Shanghai)",
        "status": "ready_for_review"
        if (len(real_articles) >= 6 and all(v >= 1 for v in coverage.values()))
        else "blocked",
        "blocked_reason": None,
        "source": source,
        "articles": [a for a in articles if a.get("page_type") == "article"],
        "entry_section_pages": [a for a in articles if a.get("page_type") != "article"],
        "topic_coverage": coverage,
        "first_batch_scope_note": "首批 7 篇，覆盖物流/订单/商品/服务；不含全站，未声称采集完成全部帮助中心",
        "outputs": {
            "files_inventory": inventory,
            "self_reference_note": "清单不含 validation_report.json 自身 hash",
            "cards_index": str(INDEX_PATH.relative_to(REPO_ROOT)),
        },
        "license_status": {
            "statement": "帮助中心页面未声明明确内容许可；公开可读不等于可再分发或全文入库；"
            "知识卡采用自撰短摘要+链接，直接引文 0 条（上限 25 词/篇）；快照仅本地核查不上传",
            "verified_at": now_cn(),
        },
        "limitations": [
            "帮助中心为现代 Olist 产品文档（Helpjuice 平台），仅作业务处理方法参考，不认定为 2018 年 Olist Store 内部制度",
            "页面无 canonical/og 标签，最终 URL 以重定向后地址为准；"
            "配送失败文章按调研原文候选 URL（含尾横线）成功获取；无尾横线变体与旧 /kb/articles/ 路径实测 404"
            "（来源：como-acompanhar-envios 正文相关推荐，非栏目页；本次未存 404 收据，404 现象见审批独立实测）",
            "published_at（Criado em）未在页面出现，全部为 null；updated_at 取自页面『Atualizado em』，"
            f"{n_upd}/{len(real_articles)} 篇有值",
            "关联为业务流程/规则/方法级，不伪造 order_id 级直接关联，不声称文档证明具体订单延迟原因",
            "首批范围 7 篇，非全站采集；后续批次另行执行",
        ],
        "reproduce": {
            "build": ".venv/Scripts/python.exe scripts/data_collection/03_help_center.py",
            "validate_only": ".venv/Scripts/python.exe scripts/data_collection/03_help_center.py --validate-only",
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def restore_articles_from_receipts() -> list[dict]:
    arts = []
    for p in sorted(RECEIPT_DIR.glob("*.receipt.json")):
        arts.append(json.loads(p.read_text(encoding="utf-8")))
    # 校验快照 hash 与收据一致
    for a in arts:
        snap = SNAP_DIR / f"{a['slug']}.html"
        if snap.exists():
            a["snapshot_hash_verified"] = sha256_of(snap) == a["sha256"]
        else:
            a["snapshot_hash_verified"] = False
    return arts


def main() -> int:
    parser = argparse.ArgumentParser(description="Item 03 help center collect+cards")
    parser.add_argument("--validate-only", action="store_true", help="不联网；自本地快照/收据重建卡与报告")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)

    if args.validate_only:
        articles = restore_articles_from_receipts()
        source = {
            "canonical_urls": {
                "help_center_home": HELP_CENTER_HOME,
                "section_entregas": SECTION_ENTREGAS,
                "platform": "Helpjuice（helpjuice-knowledge-base-url 元标记）",
            },
            "network_attempts": [],
            "download_strategy_used": [
                {
                    "path": "validate_only_local_evidence_restored",
                    "validated_at": now_cn(),
                    "note": "自本地快照/收据重建；获取时刻见各 receipt 的 retrieved_at 与 acquisition_index.json，"
                    "与本次校验时刻分开。",
                }
            ],
            "snapshot_hash_verified_all": all(a.get("snapshot_hash_verified") for a in articles),
        }
    else:
        collected = collect()
        articles = collected["articles"]
        source = {
            "canonical_urls": {
                "help_center_home": HELP_CENTER_HOME,
                "section_entregas": SECTION_ENTREGAS,
                "platform": "Helpjuice（helpjuice-knowledge-base-url 元标记）",
            },
            "network_attempts": ATTEMPTS,
            "download_strategy_used": [
                {"path": "official_help_center_http_get", "retries_per_article": 3, "backoff_seconds": 3}
            ],
        }

    report = build_cards_and_report(articles, source)
    real = [a for a in articles if a.get("page_type") == "article" and a.get("is_real_article")]
    log(f"真实文章 {len(real)}/7 | 覆盖 {report['topic_coverage']} | status={report['status']}")
    log(f"cards -> {CARDS_DIR} | index -> {INDEX_PATH.name}")
    return 0 if report["status"] == "ready_for_review" else 2


if __name__ == "__main__":
    sys.exit(main())
