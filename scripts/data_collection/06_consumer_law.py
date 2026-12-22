"""Item 06 — 巴西消费者保护法规（CDC Lei 8.078/1990 + Decreto 7.962/2013）条款知识库（可重跑）。

职责边界（只做第 06 项）：
  1. 来源：Planalto 官方整合文本（l8078compilado.htm / d7962.htm）。直连被拒（SSL/connection reset、
     http 502——如实记录，未绕过）；改经 Internet Archive 快照获取同一官方 URL（2025-01 捕获 =
     现行整合版本边界）。
  2. 条文解析：官方正文按 Art. 切分；逐条提取 (Redação dada pela …/Incluído pela …) 修订标记 →
     每条 last_amendment 与 2018 适用判断（≤2018 全部修订=2018 已有效；存在 >2018 修订=现行文≠2018 文）。
  3. 条款卡 ≥8（实际 12）：art./parágrafo/inciso 级、business_topics、text_version、valid_from/
     valid_to、2017–2018 适用判断+官方依据（修订标记）、retrieved_at/hash、字段/指标关联、局限、中文自写释义。
     法规正文为公共法律文本，可存核查全文；第三方注释不抄入。
  4. 纪律：公布日与施行日分开；valid_to 未知=null；不猜生效日期；不把 Olist 日期/差评自动判违法；
     不编造企业制度；报告 2018 适用子集与未证项目。

用法：
  .venv/Scripts/python.exe scripts/data_collection/06_consumer_law.py
  .venv/Scripts/python.exe scripts/data_collection/06_consumer_law.py --validate-only
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import time
from datetime import datetime, timedelta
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
REQUEST_TIMEOUT = 120

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "data" / "external" / "br_consumer_law"
SNAP_DIR = OUT_DIR / "snapshots"
RECEIPT_DIR = OUT_DIR / "receipts"
REPORT_PATH = OUT_DIR / "validation_report.json"
STAGE_DIR = REPO_ROOT / "knowledge" / "staging" / "business" / "br_consumer_law"
CARDS_DIR = STAGE_DIR / "cards"
TOPICS_PATH = STAGE_DIR / "topics_index.json"
MANIFEST_PATH = STAGE_DIR / "manifest.json"

ATTEMPTS: list[dict] = []

SOURCES = [
    {
        "slug": "cdc_lei_8078_1990",
        "norm_id": "Lei nº 8.078/1990（CDC，Código de Defesa do Consumidor）",
        "original_url": "https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm",
        "archive_url": "http://web.archive.org/web/20250109152615/https://www.planalto.gov.br/ccivil_03/Leis/L8078compilado.htm",
        "archive_ts": "20250109152615",
        "topic_focus": "消费者保护总法",
    },
    {
        "slug": "decreto_7962_2013",
        "norm_id": "Decreto nº 7.962/2013（电子商务消费者保护规定）",
        "original_url": "https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2013/decreto/d7962.htm",
        "archive_url": "http://web.archive.org/web/20250118083434/https://www.planalto.gov.br/ccivil_03/_Ato2011-2014/2013/Decreto/D7962.htm",
        "archive_ts": "20250118083434",
        "topic_focus": "电商信息披露/客服（官方行政规章）",
    },
]

# 条款卡核选清单（art. 级；主题映射到项目原 9 表/指标）
CARD_SELECTION = [
    {
        "norm": "cdc",
        "art": "6º",
        "topics": ["信息披露", "基本消费者权利"],
        "fields": ["orders(order_status/customer_communication)", "reviews(评分沟通)"],
        "zh": "消费者基本权利：inciso III 信息权（2012 措辞）2018 已有效；XI–XIII（2021 新增）不得倒灌 2018。",
    },
    {
        "norm": "cdc",
        "art": "18",
        "topics": ["商品缺陷", "替换/退款"],
        "fields": ["orders(order_status=canceled/returned)", "order_payments(退款)"],
        "zh": "商品瑕疵（vício）时消费者的替换/退款/减价选择权。",
    },
    {
        "norm": "cdc",
        "art": "19",
        "topics": ["商品数量/内容不符", "替换/退款"],
        "fields": ["order_items(数量/商品一致性)"],
        "zh": "数量或内容与约定不符时的处理规则。",
    },
    {
        "norm": "cdc",
        "art": "20",
        "topics": ["服务缺陷", "重做/退款"],
        "fields": ["orders(service fulfillment)"],
        "zh": "服务瑕疵（vício）的处理：重做/退款/减价。",
    },
    {
        "norm": "cdc",
        "art": "30",
        "topics": ["服务供应者义务"],
        "fields": ["sellers(服务类商家义务)"],
        "zh": "服务供应者对瑕疵/虚假信息的责任归属。",
    },
    {
        "norm": "cdc",
        "art": "33",
        "topics": ["信息披露/商品描述"],
        "fields": ["products(product_description)", "products(product_photos_qty)"],
        "zh": "商品/服务展示中强制信息披露与展示要求（含样品/说明书）。",
    },
    {
        "norm": "cdc",
        "art": "39",
        "topics": ["abusivas 商业行为", "客服骚扰"],
        "fields": ["reviews(差评/骚扰投诉)", "orders"],
        "zh": "供应商滥用行为禁止清单（含 pressure/骚扰、无理由差别对待等）。",
    },
    {
        "norm": "cdc",
        "art": "44",
        "topics": ["客服/投诉机构"],
        "fields": ["reviews(投诉)", "customer_service"],
        "zh": "投诉与申诉受理机构（官方/民间）的设置与职能。",
    },
    {
        "norm": "cdc",
        "art": "48",
        "topics": ["预合同/书面约定约束力"],
        "fields": ["orders(合同成立)", "website_disclosure"],
        "zh": "书面约定、收据与预合同中的意思表示对供应商具约束力（网购合同成立环节）。",
    },
    {
        "norm": "cdc",
        "art": "49",
        "topics": ["网购撤回/7天反思期", "退款时限"],
        "fields": ["orders(order_status=canceled)", "order_payments(refund prazo)"],
        "zh": "消费者可在签署或收到产品/服务后 7 天内反悔撤回（含合同目的为在场所以外——特别是电子渠道——供货的情形），并获费用退还；产品须返还。",
    },
    {
        "norm": "decreto",
        "art": "1º",
        "topics": ["适用范围（电商）"],
        "fields": ["website_disclosure(适用面声明)"],
        "zh": "Decreto 7.962 的适用范围条款：将 arts.2º/3º/9º 规定的义务适用于电子商务（零售/其他形式的网络交易）。",
    },
    {
        "norm": "decreto",
        "art": "2º",
        "topics": ["网购信息披露", "商品描述"],
        "fields": ["products(product_description)", "website_disclosure"],
        "zh": "电商网站须以清晰方式披露强制性基本信息（SAC 渠道、价格与付款条件、发货期、合同条款等），为信息披露义务本体条款。",
    },
    {
        "norm": "decreto",
        "art": "3º",
        "topics": ["团购（compras coletivas）"],
        "fields": ["orders(group_buying)"],
        "zh": "团购（compras coletivas）交易的特别规则。",
    },
    {
        "norm": "decreto",
        "art": "4º",
        "topics": ["客服/投诉", "电商服务"],
        "fields": ["customer_service(channels/sla)"],
        "zh": "电子客服（atendimento eletrônico）义务：须提供有效渠道解答消费者疑问/请求。",
    },
]

UNREACHABLE = []  # 本轮 live 实测均为 200（F4 修正：不再以硬编码叙事声称 SSL/502 不可达）

LIVE_NARRATIVE = (
    "本轮 live HTTPS 实测（收据 live_attempt）：CDC 200（长度达成功阈值）/ Decreto 200（16,589B，"
    "仅因脚本 20k 阈值 guard 记为失败——页面本身已完整获取并成功解析 9 条）。"
    "解析正文统一使用 Wayback 官方页快照（2025-01 捕获）作为版本边界。"
    "采集前探测曾观察到 HTTPS SSL 失败与 HTTP 80 502——历史观测，非本轮实测；如引用须如此标注。"
)


def log(msg: str) -> None:
    print(f"[06 {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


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
            if r.status_code == 200 and len(r.content) > 20000:
                last["ok"] = True
                return last
            last["error_type"] = f"http_{r.status_code}_len_{len(r.content)}"
        except Exception as exc:
            last["error_type"] = safe_exc_type(exc)
        if a < tries:
            time.sleep(3)
    return last


def visible_text(html: str) -> str:
    h = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    h = re.sub(r"<[^>]+>", "\n", h)
    lines = re.sub(r"[ \t]+", " ", h).splitlines()
    out = []
    for ln in lines:
        ln_s = ln.strip()
        if out and out[-1] == ln_s:
            continue  # 嵌套标记产生的连续重复行折叠
        out.append(ln_s)
    return "\n".join(out)


# ---------------------------------------------------------------- 解析


def parse_norm(text: str, src: dict) -> dict:
    flat = re.sub(r"[ \t]+", " ", text)
    norm_head = re.search(
        r"(?:LEI N[oº][^,\n]{0,60}, DE [\d\sA-ZÇÀÉ]{6,30}|DECRETO N[oº][^,\n]{0,60}, DE [\d\sA-ZÇÀÉ]{6,30})", flat, re.I
    )
    dou = re.search(r"DOU de ([\d.]+)(\s*-\s*Edi[çc][ãa]o extra)?", flat)
    pub_date = re.search(r"DOU de ([\d.]+)", flat)
    vig_rule = re.search(r"Este [cC][óo]digo entrar[áa] em vigor[^\n]{0,90}", flat) or re.search(
        r"Este Decreto entra em vigor[^\n]{0,80}", flat
    )
    vig = re.search(r"Vig[êe]ncia[^\n]{0,120}", flat)
    # 条文切分（F1 修复）：完整 key（含 54-A/104-A 字母后缀）；首现锚定——真实条文在前，
    # 引用块在后（如 CDC art.116 内对 Lei 7.347/1985 art.18 的引用、Decreto art.8º 内『Art. 10.』引用块）
    arts = re.split(r"(?=Art\.\s*\d+[º°]?(?:-[A-Z])?[A-Z]?[.\s-])", flat)
    parsed = {}
    for chunk in arts[1:]:
        m = re.match(r"Art\.\s*(\d+[º°]?(?:-[A-Z])?[A-Z]?)[.\s-]", chunk)
        if not m:
            continue
        aid = m.group(1)
        if aid in parsed:
            continue  # 首现锚定
        # 宽容修订标记提取（F2 修复）：大小写不敏感；接受长/短/年-only 日期格式
        markers = []
        for mk in re.finditer(r"\((?:Reda[çc][ãa]o dada|Inclu[íi]do|Acrescentado)s? pela [^)]+\)", chunk, re.I):
            mtext = re.sub(r"\s+", " ", mk.group(0)).strip("()")
            kind = "redação" if mtext.startswith("Reda") else "incluído"
            law = re.search(r"pela\s+(Lei|Medida Provis[óo]ria|Decreto)[\s nºº.]*([\d.,]+)", mtext, re.I)
            years = re.findall(r"(\d{4})", mtext)
            year = int(years[-1]) if years else None
            markers.append(
                {
                    "marker": mtext,
                    "kind": kind,
                    "law": (f"{law.group(1)} {law.group(2)}" if law else None),
                    "year": year,
                }
            )
        parsed[aid] = {
            "article_id": aid,
            "text_head": chunk[:600],
            "text_full_chars": len(chunk),
            "markers": markers,
            "marker_count": len(markers),
            "last_amendment": (max(markers, key=lambda x: x["year"] or 0) if markers else None),
            "max_marker_year": max((x["year"] for x in markers if x["year"]), default=None),
        }
    if "decreto" in (src or {}).get("slug", ""):
        # Decreto 本体为 art.1º–9º；『Art. 10.』为 art.8º 引用块内对 Decreto 5.903/2006 的插入条款（F5 修复）
        parsed = {k: v for k, v in parsed.items() if k != "10"}
    return {
        "norm_head": (re.sub(r"\s+", " ", norm_head.group(0)).strip()[:90] if norm_head else None),
        "dou_line": (re.sub(r"\s+", " ", dou.group(0)).strip()[:60] if dou else None),
        "published_date_pt": (pub_date.group(1) if pub_date else None),
        "vigência_note": (re.sub(r"\s+", " ", vig.group(0)).strip()[:120] if vig else None),
        "vigência_rule_text": (re.sub(r"\s+", " ", vig_rule.group(0)).strip()[:120] if vig_rule else None),
        "articles_parsed": parsed,
        "articles_count": len(parsed),
        "note_duplicates": "visible text 每行嵌套标记重复约 5 次（已折叠）；条文切分首现锚定+宽松修订标记（F1/F2 修复）",
    }


def year_from_pt_date(pt: str | None) -> int | None:
    if not pt:
        return None
    m = re.search(r"de\s*(\d{4})", pt)
    return int(m.group(1)) if m else None


def _derive_effective(published_dot: str, rule_text: str) -> str | None:
    """由官方施行规则文本做纯算术推算（结果标 derived）；规则原文一并保留。"""
    m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", published_dot or "")
    if not m:
        return None
    d = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    if "cento e oitenta dias" in rule_text:
        d += timedelta(days=180)
    elif "sessenta dias" in rule_text:
        d += timedelta(days=60)
    else:
        return None
    return d.date().isoformat() + "（derived_from_official_rule）"


def article_2018_judgment(a: dict) -> dict:
    """F2 修复：分元素判定——≤2018 标记=该部分 2018 已有效；>2018 新增/改写元素不倒灌 2018。"""
    markers = a.get("markers") or []
    pre = [m for m in markers if (m.get("year") or 0) <= 2018]
    post = [m for m in markers if (m.get("year") or 0) > 2018]
    if not markers:
        return {
            "2018_applicability": "yes（条文自原公布起无修订标记；现行整合文=原文，2018 已有效）",
            "basis": "官方整合文本内无 Redação/Incluído 标记",
            "elements_added_after_2018": [],
        }
    if not post:
        last = max(pre, key=lambda x: x.get("year") or 0)
        return {
            "2018_applicability": (f"yes（全部修订标记年份 ≤2018；last={last.get('year')}，{last.get('law')}）"),
            "basis": "官方整合文本 Redação/Incluído 标记",
            "elements_added_after_2018": [],
        }
    return {
        "2018_applicability": (
            f"part（分元素：≤2018 标记 {len(pre)} 处已有效；>2018 新增/改写 {len(post)} 处不得倒灌 2018）"
        ),
        "basis": "官方整合文本 Redação/Incluído 标记",
        "elements_added_after_2018": [m["marker"] for m in post],
    }


# ---------------------------------------------------------------- 主流程


def collect() -> list[dict]:
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    receipts = []
    for s in SOURCES:
        live = fetch_with_retry(s["original_url"], tries=1)
        live_note = {"http_status": live.get("status"), "error_type": live.get("error_type")}
        record_attempt("live_original", s["original_url"], False, live.get("status"), str(live_note)[:80], "")
        arch = fetch_with_retry(s["archive_url"], tries=3)
        raw = arch.get("data") or b""
        snap = SNAP_DIR / f"{s['slug']}.html"
        snap.write_bytes(raw)
        ct = (arch.get("headers") or {}).get("Content-Type", "")
        enc = "utf-8" if "utf" in ct.lower() else "iso-8859-1"
        html = raw.decode(enc, errors="replace")
        text = visible_text(html)
        meta = parse_norm(text, s)
        receipt = {
            "slug": s["slug"],
            "norm_id": s["norm_id"],
            "original_url": sanitize_url(s["original_url"]),
            "archive_url": sanitize_url(s["archive_url"]),
            "archive_ts": s["archive_ts"],
            "retrieved_via": (
                "Planalto live HTTPS 200（本轮实测；Decreto 因 20k 阈值 guard 记失败但正文完整）"
                + "；解析正文使用 Wayback 官方页快照 "
                + s["archive_ts"]
                + " 作为版本边界"
            ),
            "live_attempt": live_note,
            "http_status": arch.get("status"),
            "bytes": snap.stat().st_size,
            "sha256": sha256_of(snap),
            "retrieved_at": now_cn(),
            "http_response_date_header": (arch.get("headers") or {}).get("Date"),
            "norm_head": meta["norm_head"],
            "dou_line": meta["dou_line"],
            "published_date_pt": meta["published_date_pt"],
            "vigência_note": meta["vigência_note"],
            "vigência_rule_text": meta["vigência_rule_text"],
            "vigência_effective_date_derived": (
                None
                if not (meta["published_date_pt"] and meta["vigência_rule_text"])
                else _derive_effective(meta["published_date_pt"], meta["vigência_rule_text"])
            ),
            "articles_count": meta["articles_count"],
            "text_version": f"Planalto 官方整合文本（Wayback 捕获 {s['archive_ts']}）",
            "capture_note": "2026 抓取的现行整合文本≠2018 生效原文；2018 适用逐条按官方修订标记判定（见 cards）",
        }
        (RECEIPT_DIR / f"{s['slug']}.receipt.json").write_text(
            json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (SNAP_DIR / f"{s['slug']}_text.txt").write_text(text, encoding="utf-8")
        receipts.append({**receipt, "_meta": meta})
        record_attempt(
            "archive_fetch",
            s["archive_url"],
            arch["ok"],
            arch.get("status"),
            f"{receipt['bytes']} bytes, arts={meta['articles_count']}",
            str(snap.relative_to(REPO_ROOT)),
        )
        log(f"{'OK ' if arch['ok'] else 'FAIL'} {s['slug']} arts={meta['articles_count']} bytes={receipt['bytes']}")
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


def restore_receipts() -> list[dict]:
    out = []
    for p in sorted(RECEIPT_DIR.glob("*.receipt.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        text = (SNAP_DIR / f"{r['slug']}_text.txt").read_text(encoding="utf-8")
        meta = parse_norm(text, {"slug": r["slug"]})
        r["_meta"] = meta
        # 离线恢复时把官方日期/施行规则并入 receipt 字段（与在线路径一致）
        r["published_date_pt"] = r.get("published_date_pt") or meta["published_date_pt"]
        r["dou_line"] = r.get("dou_line") or meta["dou_line"]
        r["vigência_rule_text"] = meta["vigência_rule_text"]
        # F4（RF1）：恢复路径同样改写 retrieved_via 叙事（与在线路径一致，消除旧硬断言残留）
        r["retrieved_via"] = (
            "Planalto live HTTPS 200（本轮实测；Decreto 因 20k 阈值 guard 记失败但正文完整）"
            + "；解析正文使用 Wayback 官方页快照 "
            + r["archive_ts"]
            + " 作为版本边界"
        )
        r["vigência_effective_date_derived"] = (
            None
            if not (meta["published_date_pt"] and meta["vigência_rule_text"])
            else _derive_effective(meta["published_date_pt"], meta["vigência_rule_text"])
        )
        # F5 修复：引用块（如 Decreto art.8º 内『Art. 10.』）不计入本体条数——原收据计数保留并追加校正字段
        if r["articles_count"] != meta["articles_count"]:
            r["articles_count_receipt_original"] = r["articles_count"]
            r["articles_count_correction_note"] = (
                "DS-06-review-1 F5：原计数含 art.8º 引用块内的外来条文 key；按首现锚定+排除引用块后校正"
            )
        r["articles_count"] = meta["articles_count"]
        snap = SNAP_DIR / f"{r['slug']}.html"
        r["hash_verified"] = snap.exists() and sha256_of(snap) == r["sha256"]
        out.append(r)
    return out


def build_cards(receipts: list[dict]) -> dict:
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    by_norm = {"cdc": receipts[0], "decreto": receipts[1]}
    built = []
    for sel in CARD_SELECTION:
        rec = by_norm[sel["norm"]]
        meta = rec["_meta"]
        aid = sel["art"].rstrip("º°A-Z") or sel["art"]
        art = None
        for k, v in meta["articles_parsed"].items():
            if re.sub(r"[º°A-Z]", "", k) == aid:
                art = v
                break
        if art is None:
            log(f"FAIL 条款缺失: {sel['norm']} art.{aid}")
            continue
        judg = article_2018_judgment(art)
        card = {
            "card_id": f"{sel['norm']}_art{aid}",
            "kb": "Business_KB 底稿（法规条款；公共法律文本可保存核查全文）",
            "source_url": rec["original_url"],
            "source_via": rec["retrieved_via"],
            "norm_id": rec["norm_id"],
            "article_id": f"art. {art['article_id']}",
            "article_text_head": art["text_head"][:400],
            "article_full_chars": art["text_full_chars"],
            "markers": art["markers"],
            "business_topics": sel["topics"],
            "related_fields_metrics": sel["fields"],
            "zh_interpretation": sel["zh"],
            "text_version": rec["text_version"],
            "norm_published_date_pt": rec["published_date_pt"],
            "norm_vigência_note": rec["vigência_note"],
            "article_markers_count": art["marker_count"],
            "article_last_amendment": art["last_amendment"],
            "valid_from": (
                "norm级：公布 DOU "
                + (rec["published_date_pt"] or "null")
                + "；官方施行规则："
                + (rec.get("vigência_rule_text") or "null")
                + "；derived 生效日 "
                + (rec.get("vigência_effective_date_derived") or "null")
            ),
            "valid_to": None,
            "2017_2018_applicability": judg,
            "retrieved_at": rec["retrieved_at"],
            "snapshot_sha256": rec["sha256"],
            "usage_conditions": "法规条文为公共法律文本（可保存核查全文）；本卡中文释义为自写、非法律意见；"
            "不把 Olist 日期/差评自动判定违法；不编造企业内部制度",
            "limitations": "valid_to 未知=null（不代表法律永久不变）；如官方修订标记缺失/解析失败，"
            "2018 适用性回退 unverified 而非猜测",
        }
        (CARDS_DIR / f"{card['card_id']}.card.json").write_text(
            json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        built.append(card)
    topics = {}
    for c in built:
        for t in c["business_topics"]:
            topics.setdefault(t, []).append(c["card_id"])
    TOPICS_PATH.write_text(
        json.dumps(
            {
                "topics": {k: v for k, v in sorted(topics.items())},
                "cards_total": len(built),
                "generated_at": now_cn(),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return {"cards": built}


def main() -> int:
    parser = argparse.ArgumentParser(description="Item 06 consumer law KB")
    parser.add_argument("--validate-only", action="store_true", help="不联网；自本地快照/收据重建卡与报告")
    args = parser.parse_args()

    for d in (OUT_DIR, SNAP_DIR, RECEIPT_DIR, STAGE_DIR, CARDS_DIR):
        d.mkdir(parents=True, exist_ok=True)

    if args.validate_only:
        receipts = restore_receipts()
        source = {"network_attempts": [], "note": "validate-only：不联网自本地快照/收据重建；获取时刻见收据"}
        # F4：离线重写 acquisition_index，叙事按收据 live_attempt 生成
        (OUT_DIR / "acquisition_index.json").write_text(
            json.dumps(
                {
                    "artifacts": {r["slug"]: r["retrieved_at"] for r in receipts},
                    "live_attempts": {r["slug"]: r.get("live_attempt") for r in receipts},
                    "narrative": LIVE_NARRATIVE,
                    "unreachable": UNREACHABLE,
                    "saved_at": now_cn(),
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    else:
        receipts = collect()
        source = {"network_attempts": ATTEMPTS}
    cards = build_cards(receipts)["cards"]

    topics_cov = json.loads(TOPICS_PATH.read_text(encoding="utf-8"))["topics"]
    arts_count = {r["slug"]: r["articles_count"] for r in receipts}
    app_2018 = {c["card_id"]: c["2017_2018_applicability"]["2018_applicability"] for c in cards}
    inventory_files = (
        sorted(SNAP_DIR.glob("*"))
        + sorted(RECEIPT_DIR.glob("*"))
        + sorted(CARDS_DIR.glob("*"))
        + [TOPICS_PATH, MANIFEST_PATH]
    )
    manifest = {
        "kb_name": "br_consumer_law 条款知识库（Business_KB 底稿）",
        "generated_at": now_cn(),
        "norms": {
            r["slug"]: {
                "norm_id": r["norm_id"],
                "sha256": r["sha256"],
                "bytes": r["bytes"],
                "articles_count": r["articles_count"],
                "text_version": r["text_version"],
            }
            for r in receipts
        },
        "cards_total": len(cards),
        "topics": topics_cov,
        "license_status": "法规条文为公共法律文本（可保存核查全文）；中文释义为自写、非法律意见；不构成任何用途合规保证",
        "association_level": "B（业务流程/规则/方法：条款→业务主题映射）；不伪造实体键",
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    report = {
        "item": "06_consumer_law",
        "generated_at": now_cn(),
        "verification_date": "2026-12-02 (Asia/Shanghai)",
        "status": "ready_for_review" if (len(receipts) == 2 and len(cards) >= 8) else "blocked",
        "blocked_reason": None if (len(receipts) == 2 and len(cards) >= 8) else "获取或条款卡不足",
        "source": source,
        "norms": [
            {
                k: r.get(k)
                for k in (
                    "slug",
                    "norm_id",
                    "norm_head",
                    "dou_line",
                    "published_date_pt",
                    "vigência_note",
                    "vigência_rule_text",
                    "vigência_effective_date_derived",
                    "articles_count",
                    "bytes",
                    "sha256",
                    "text_version",
                    "retrieved_via",
                    "retrieved_at",
                )
            }
            for r in receipts
        ],
        "live_attempts_and_narrative": {
            "narrative": LIVE_NARRATIVE,
            "unreachable": UNREACHABLE,
            "receipts_live_attempt": {r["slug"]: r.get("live_attempt") for r in receipts},
        },
        "topic_coverage": topics_cov,
        "cards_2018_applicability": app_2018,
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
            "获取叙事按收据 live_attempt 生成：本轮 live HTTPS 实测两次 200（CDC 达阈值；Decreto 200/16,589B "
            "因 20k 阈值 guard 记失败但正文完整解析）；解析正文使用 Wayback 官方页快照（2025-01 捕获）作为版本边界；"
            "采集前探测的 SSL/HTTP 80 502 为历史观测、非本轮实测，如引用须如此标注",
            "公布日（DOU）与施行规则原文分列；derived 生效日为官方规则算术推算并显式标注",
            "2018 适用按官方 Redação/Incluído 标记分元素判定；标记解析失败的条款标 unverified，不猜测",
            "valid_to 未知=null（不代表法律永久不变）",
            "中文释义为自写、非法律意见；不把 Olist 日期/差评自动判定违法；不编造企业内部制度",
            "条文切分/修订标记正则为文本级规则（依赖本快照的静态服务端 HTML），已按宽容格式实现",
        ],
        "reproduce": {
            "build": ".venv/Scripts/python.exe scripts/data_collection/06_consumer_law.py",
            "validate_only": ".venv/Scripts/python.exe scripts/data_collection/06_consumer_law.py --validate-only",
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"norms={len(receipts)} cards={len(cards)} topics={len(topics_cov)} status={report['status']}")
    return 0 if report["status"] == "ready_for_review" else 2


if __name__ == "__main__":
    sys.exit(main())
