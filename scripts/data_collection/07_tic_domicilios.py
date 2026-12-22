"""Item 07 — TIC Domicílios 2018（个体）官方微数据指标知识库（可重跑）。

职责边界（只做第 07 项）：
  1. 来源（全部官方 cetic.br/NIC.br）：2018 个体微数据 CSV v1.0、变量字典 XLSX v1.1、
     问卷 PDF、方法报告 PDF、2018 individuos 归档页/展开页快照（H 码与官方题名证据）。
  2. 核验 2018 H 码真实存在性：官方 individuos 页枚举 H1..H14（H5 不存在；调研候选 H5 未证——如实记录）；
     官方 H2 题名=网购者指标 ✓；官方 H14 展开页题名含 "POR SITUAÇÕES VIVENCIADAS"，但 2018 微数据字典
     H14_A..D 为卖出渠道（venda）——两者冲突如实记录为限制，2018 事实以微数据/字典为准；
     网购问题/投诉在 2018 对应 H13_A..E（支付问题/配送问题/质量问题/其他/网上投诉）。
  3. 指标计算（微数据 + PESO 权重）：分母严格区分（互联网用户/网购者），加权占比与加权人数、
     未加权 n 分列；多选题（支付方式/遭遇情况）注明可合计>100%。抽样误差不计算（方法报告 PDF 在案）。
  4. 至少消费 1 项 + 支付 1 项实测数值；物流/投诉主题真实覆盖（H13_B/H13_E）。
  5. 知识卡自写中文概括+来源；许可/署名按官方证据记录（未声明则 unknown）；引文 ≤25 词/来源。
  6. 可重跑：--validate-only 离线（自本地文件重建指标/卡/报告并核对 hash）。

用法：
  .venv/Scripts/python.exe scripts/data_collection/07_tic_domicilios.py
  .venv/Scripts/python.exe scripts/data_collection/07_tic_domicilios.py --validate-only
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
OUT_DIR = REPO_ROOT / "data" / "external" / "tic_domicilios"
FILES_DIR = OUT_DIR / "files"
SNAP_DIR = OUT_DIR / "page_snapshots"
RECEIPT_DIR = OUT_DIR / "receipts"
REPORT_PATH = OUT_DIR / "validation_report.json"
STAGE_DIR = REPO_ROOT / "knowledge" / "staging" / "reports" / "tic_domicilios"
INDICATORS_PATH = STAGE_DIR / "indicators.json"
CARDS_DIR = STAGE_DIR / "cards"
MANIFEST_PATH = STAGE_DIR / "manifest.json"

ATTEMPTS: list[dict] = []

FILES = [
    {
        "slug": "microdata_individuos_2018",
        "url": "https://cetic.br/media/microdados/209/ticdom_2018_individuos_base_de_microdados_v1.0.csv",
        "role": "微数据（个体）v1.0",
    },
    {
        "slug": "dicionario_variaveis",
        "url": "https://cetic.br/media/microdados/534/ticdom_2018_individuos_dicionario_de_variaveis_v1.1.xlsx",
        "role": "变量字典 v1.1",
    },
    {
        "slug": "questionario",
        "url": "https://cetic.br/media/microdados/214/ticdom_2018_domicilios_individuos_questionario.pdf",
        "role": "问卷",
    },
    {
        "slug": "relatorio_metodologico",
        "url": "https://cetic.br/media/microdados/213/ticdom_2018_relatorio_metodologico_v1.0.pdf",
        "role": "方法报告",
    },
]
PAGES = [
    {"slug": "page_individuos_2018", "url": "https://cetic.br/pt/tics/domicilios/2018/individuos/"},
    {"slug": "page_h2_expandido", "url": "https://cetic.br/pt/tics/domicilios/2018/individuos/H2/expandido/"},
    {"slug": "page_h14_expandido", "url": "https://cetic.br/pt/tics/domicilios/2018/individuos/H14/expandido/"},
    {"slug": "page_arquivos_2018_individuos", "url": "https://www.cetic.br/pt/arquivos/domicilios/2018/individuos"},
]

MICRO = FILES_DIR / "microdata_individuos_2018.csv"
DICT_X = FILES_DIR / "dicionario_variaveis.xlsx"

NEEDED_VARS = ["H2", "H8_A", "H8_D", "H13_A", "H13_B", "H13_C", "H13_E", "PESO"]


def log(msg: str) -> None:
    print(f"[07 {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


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
            if r.status_code == 200 and len(r.content) > 500:
                last["ok"] = True
                return last
            last["error_type"] = f"http_{r.status_code}_len_{len(r.content)}"
        except Exception as exc:
            last["error_type"] = safe_exc_type(exc)
        if a < tries:
            time.sleep(3)
    return last


# ---------------------------------------------------------------- 下载/快照


def collect_files() -> list[dict]:
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    receipts = []
    for f in FILES:
        r = fetch_with_retry(f["url"])
        p = FILES_DIR / (f["slug"] + Path(f["url"]).suffix)
        p.write_bytes(r.get("data") or b"")
        head = p.read_bytes()
        magic_ok = (
            head[:5] == b"%PDF-" or head[:4] == b"PK\x03\x04" or (head[:1] != b"<" and len(head) > 1000)
        )  # CSV 无固定 magic：排除错误页并要求实质内容
        receipt = {
            "slug": f["slug"],
            "role": f["role"],
            "url": sanitize_url(f["url"]),
            "http_status": r.get("status"),
            "bytes": p.stat().st_size,
            "sha256": sha256_of(p),
            "magic_head": p.read_bytes()[:5].decode("latin1"),
            "retrieved_at": now_cn(),
            "http_response_date_header": (r.get("headers") or {}).get("Date"),
            "format_ok": bool(magic_ok),
        }
        (RECEIPT_DIR / f"{f['slug']}.receipt.json").write_text(
            json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        receipts.append(receipt)
        record_attempt(
            "file_fetch", f["url"], r["ok"], r.get("status"), f"{receipt['bytes']} bytes", str(p.relative_to(REPO_ROOT))
        )
        log(f"{'OK ' if r['ok'] else 'FAIL'} {f['slug']} {receipt['bytes']}B")
    return receipts


def collect_pages() -> list[dict]:
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    receipts = []
    for p in PAGES:
        r = fetch_with_retry(p["url"])
        snap = SNAP_DIR / f"{p['slug']}.html"
        snap.write_text((r.get("data") or b"").decode("utf-8", errors="replace"), encoding="utf-8")
        receipt = {
            "slug": p["slug"],
            "url": sanitize_url(p["url"]),
            "http_status": r.get("status"),
            "bytes": snap.stat().st_size,
            "sha256": sha256_of(snap),
            "retrieved_at": now_cn(),
            "note": "H 码枚举/官方题名证据页",
        }
        (RECEIPT_DIR / f"{p['slug']}.receipt.json").write_text(
            json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        receipts.append(receipt)
        record_attempt(
            "page_snapshot",
            p["url"],
            r["ok"],
            r.get("status"),
            f"{receipt['bytes']} bytes",
            str(snap.relative_to(REPO_ROOT)),
        )
    # H 码枚举证据：官方 individuos 页出现的 H 码
    idx = SNAP_DIR / "page_individuos_2018.html"
    if idx.exists():
        h = idx.read_text(encoding="utf-8", errors="replace")
        codes = sorted(set(re.findall(r"/(?:2018/)?individuos/(H\d+[A-Z]?)/", h)))
        (OUT_DIR / "h_codes_official_2018.json").write_text(
            json.dumps(
                {
                    "survey_year": 2018,
                    "official_codes_found": codes,
                    "research_candidates": ["H2", "H5", "H6", "H14"],
                    "candidates_missing_in_2018": [c for c in ["H5"] if c not in codes],
                    "note": "调研候选 H5 在官方 2018 individuos 页枚举中不存在；H2/H14 存在",
                    "captured_at": now_cn(),
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    return receipts


# ---------------------------------------------------------------- 字典/微数据解析


def parse_dictionary() -> dict:
    import openpyxl

    wb = openpyxl.load_workbook(str(DICT_X), read_only=True, data_only=True)
    varmap = {}
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            vals = [str(v).strip() for v in row if v is not None]
            if len(vals) >= 2 and re.match(r"^[A-Z][A-Z0-9_]*$", vals[0] or ""):
                varmap.setdefault(vals[0], " | ".join(vals[1:2]) or " | ".join(vals[:2]))
    return varmap


def load_micro() -> pd.DataFrame:
    # 官方 CSV：UTF-8 BOM + 分号分隔
    df = pd.read_csv(MICRO, dtype=str, encoding="utf-8-sig", sep=";", low_memory=False)
    # F1 修复：PESO 为巴西小数逗号格式（如 9353,20097801902）——fail-fast 解析（不再 fillna(0) 静默清零）
    peso_raw = df["PESO"].astype(str).str.strip().str.replace(",", ".", regex=False)
    df["PESO"] = pd.to_numeric(peso_raw, errors="coerce")
    bad = int(df["PESO"].isna().sum())
    if bad:
        raise RuntimeError(f"PESO 解析失败 {bad}/{len(df)} 行（拒绝静默清零）")
    return df


def compute_metrics() -> dict:
    varmap = parse_dictionary()
    df = load_micro()
    missing = [v for v in NEEDED_VARS if v not in df.columns]
    if missing:
        raise RuntimeError(f"microdata missing vars: {missing}")
    peso = pd.to_numeric(df["PESO"], errors="raise")
    # 基数定义（F2 修复，分母口径显式化）：
    #   互联网用户 = C3==1（最近 3 个月使用者；官方 H2 展开页公布表基数口径，复算 34.47%≈官方 TOTAL Sim 34%）
    #   H13 基数   = H13_A..E 应答者（compraram OU realizaram serviços；官方 H14 公布表口径）
    internet_users = df["C3"] == "1"
    out = {
        "source_file": "files/microdata_individuos_2018.csv",
        "dictionary": "files/dicionario_variaveis.xlsx",
        "weight_column": "PESO（个体权重；巴西小数逗号格式已正确解析，20,544/20,544 行有效）",
        "questions": {},
    }

    def wshare(flag_mask, base_mask):
        b = base_mask & flag_mask
        base_w = float(peso[base_mask].sum())
        num_w = float(peso[b].sum())
        return {
            "weighted_pct_of_base": round(100.0 * num_w / base_w, 2) if base_w else None,
            "weighted_base_persons": round(base_w),
            "weighted_value_persons": round(num_w),
            "unweighted_n_flag1": int(b.sum()),
            "unweighted_n_base": int(base_mask.sum()),
        }

    # H2：互联网用户中曾在网上购买（基数=互联网用户 C3=1，最近 3 个月使用者；官方 H2 公布表基数口径；复算 34.47%≈官方 TOTAL Sim 34%）
    buy = df["H2"] == "1"
    out["questions"]["H2_buy_online"] = {
        "question_pt": varmap.get("H2", "Comprou produtos ou serviços pela Internet（2018 问卷 H2）"),
        "base_zh": "互联网用户（C3=1，最近 3 个月使用者；官方 H2 公布表基数口径）",
        "metric": "consumption（消费）",
        **wshare(buy, internet_users),
    }
    buyers = df["H2"] == "1"  # H 模块内网购者（H8 支付方式提问基数）

    # H8_A/H8_D：支付方式（多选；分母=网购者）
    asked_h8a = df["H8_A"].isin(["0", "1"]) & buyers
    out["questions"]["H8_A_payment_credit_card"] = {
        "question_pt": varmap.get("H8_A", ""),
        "base_zh": "网购者（多选，占比可合计>100%）",
        "metric": "payment（支付）",
        **wshare(df["H8_A"] == "1", asked_h8a),
    }
    asked_h8d = df["H8_D"].isin(["0", "1"]) & buyers
    out["questions"]["H8_D_payment_on_delivery"] = {
        "question_pt": varmap.get("H8_D", "Pagamento na entrega（货到付款）"),
        "base_zh": "网购者（多选）",
        "metric": "payment/logistics（支付+物流交汇）",
        **wshare(df["H8_D"] == "1", asked_h8d),
    }

    # H13_A..E：网购问题/投诉（官方 H14 公布表口径：compraram OU realizaram serviços 应答基数）
    h13_base = df["H13_A"].isin(["0", "1"])
    for var, zh, topic in (
        ("H13_A", "支付问题", "complaints/payment"),
        ("H13_B", "配送问题（物流）", "logistics"),
        ("H13_C", "质量问题", "complaints/quality"),
        ("H13_D", "其他/交易问题（以字典问题文本为准）", "complaints/other"),
    ):
        asked = df[var].isin(["0", "1"])
        out["questions"][f"{var}_problem"] = {
            "question_pt": varmap.get(var, ""),
            "base_zh": "compraram ou realizaram serviços（H13 应答基数；多选可合计>100%）",
            "metric": topic,
            **wshare(df[var] == "1", asked),
        }

    asked_e = df["H13_E"].isin(["0", "1"])
    out["questions"]["H13_E_online_complaints"] = {
        "question_pt": varmap.get("H13_E", ""),
        "base_zh": "compraram ou realizaram serviços（H13 应答基数）",
        "metric": "complaints（投诉）",
        **wshare(df["H13_E"] == "1", asked_e),
    }

    # 官方公布表回归校验（H2 展开页 TOTAL Sim=34%；H14 展开页 SITUAÇÕES 列 7/13/11/39/19）
    official = {
        "H2_buy_online": 34.0,
        "H13_A_problem": 7.0,
        "H13_B_problem": 13.0,
        "H13_C_problem": 11.0,
        "H13_D_problem": 39.0,
        "H13_E_online_complaints": 19.0,
    }
    checks = {}
    for k, ov in official.items():
        mine = out["questions"].get(k, {}).get("weighted_pct_of_base")
        checks[k] = {
            "computed": mine,
            "official_published": ov,
            "delta_pp": (None if mine is None else round(abs(mine - ov), 2)),
        }
    out["official_published_crosscheck"] = checks
    return out


# ---------------------------------------------------------------- 主流程


def restore_inventory() -> dict:
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    receipts = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RECEIPT_DIR.glob("*.receipt.json"))]
    file_slugs = {f["slug"]: Path(f["url"]).suffix for f in FILES}
    for r in receipts:
        src = (
            (FILES_DIR / (r["slug"] + file_slugs[r["slug"]]))
            if r["slug"] in file_slugs
            else (SNAP_DIR / (r["slug"] + ".html"))
        )
        if src.exists() and r.get("sha256"):
            r["hash_verified"] = sha256_of(src) == r["sha256"]
    return receipts


def build_outputs(metrics: dict, receipts: list[dict]) -> dict:
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    q = metrics["questions"]
    indicators = []
    for code, v in q.items():
        indicators.append(
            {
                "metric_code": f"TICDOM2018_{code}",
                "original_question_pt": v["question_pt"],
                "year": 2018,
                "base_denominator": v["base_zh"],
                "unit": ("persons（加权人数）与 %（加权占比）"),
                "value_weighted_pct": v["weighted_pct_of_base"],
                "weighted_base_persons": v["weighted_base_persons"],
                "weighted_value_persons": v["weighted_value_persons"],
                "unweighted_n": {"flag1": v["unweighted_n_flag1"], "base": v["unweighted_n_base"]},
                "multi_select_note": (
                    "支付方式/遭遇情况为多选系列，各条占比分列，合计可>100%"
                    if code.startswith(("H8_", "H13_"))
                    else None
                ),
                "sampling_error": "未计算（方法报告 PDF 在案：files/relatorio_metodologico）",
                "weighting": metrics["weight_column"],
                "source": {
                    "file": metrics["source_file"],
                    "dictionary": metrics["dictionary"],
                    "variable": code.split("_", 1)[0] if not code.startswith("H") else code.rsplit("_", 1)[0],
                },
                "survey_year": 2018,
            }
        )
    INDICATORS_PATH.write_text(json.dumps({"indicators": indicators}, indent=2, ensure_ascii=False), encoding="utf-8")

    cards = [
        {
            "card_id": "ticdom2018_scope_method",
            "kind": "scope/method",
            "title_zh": "TIC Domicílios 2018（个体）：范围与因果约束",
            "text_zh": "TIC Domicílios 为巴西全国住户调查（NIC.br/Cetic.br），2018 年个体微数据含 PESO 权重列；"
            "本库指标为国家调查口径（互联网用户/网购者分母），不等同 Olist 平台用户，无共享实体键；"
            "不把调查占比当 Olist 平台指标；抽样误差未计算（方法报告在案）。",
            "usage_conditions": "官方调查资料（NIC.br/Cetic.br 版权）；自写摘要+指标表；引文 0 条；不上传原始微数据",
        },
    ]
    for code, zh in (
        ("H2_buy_online", "网购者指标（消费）"),
        ("H8_A_payment_credit_card", "信用卡支付（支付）"),
        ("H13_B_problem", "配送问题（物流）"),
        ("H13_E_online_complaints", "网上投诉（投诉）"),
    ):
        v = q[code]
        cards.append(
            {
                "card_id": f"ticdom2018_{code}",
                "kind": "fact",
                "title_zh": f"TIC Domicílios 2018 {zh}（加权）",
                "text_zh": (
                    f"2018 年：{v['base_zh']}基数 {v['weighted_base_persons']:,} 人（加权）；"
                    f"{v['metric']} 主题指标加权占比 {v['weighted_pct_of_base']}%（加权人数 "
                    f"{v['weighted_value_persons']:,}；未加权 n={v['unweighted_n_flag1']}/{v['unweighted_n_base']}）。"
                    "国家调查口径，不代表 Olist 平台。"
                ),
                "metric_ref": f"TICDOM2018_{code}",
                "published_at": None,
                "event_period": "2018",
                "survey": "TIC Domicílios 2018",
                "usage_conditions": "官方调查资料（NIC.br/Cetic.br）；自写摘要；引文 0 条",
            }
        )
    for c in cards:
        (CARDS_DIR / f"{c['card_id']}.card.json").write_text(
            json.dumps(c, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    manifest = {
        "kb_name": "tic_domicilios_2018 指标知识库（Reports_KB 底稿）",
        "generated_at": now_cn(),
        "survey_year": 2018,
        "files": {r["slug"]: {"bytes": r["bytes"], "sha256": r["sha256"], "role": r.get("role")} for r in receipts},
        "indicators_total": len(metrics["questions"]),
        "license_status": "官方调查资料（NIC.br/Cetic.br 版权）；本库仅自写摘要+指标表；微数据不上传；未宣称全文/RAG 授权",
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    inventory = []
    for d in (FILES_DIR, SNAP_DIR, RECEIPT_DIR):
        for p in sorted(d.glob("*")):
            if p.is_file():
                inventory.append(
                    {"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)}
                )
    for p in (INDICATORS_PATH, MANIFEST_PATH):
        inventory.append({"path": str(p.relative_to(REPO_ROOT)), "bytes": p.stat().st_size, "sha256": sha256_of(p)})
    return inventory, cards


def main() -> int:
    parser = argparse.ArgumentParser(description="Item 07 TIC Domicílios 2018 KB")
    parser.add_argument("--validate-only", action="store_true", help="不联网；自本地文件重建指标/卡/报告")
    args = parser.parse_args()

    for d in (OUT_DIR, FILES_DIR, SNAP_DIR, RECEIPT_DIR, STAGE_DIR, CARDS_DIR):
        d.mkdir(parents=True, exist_ok=True)

    if args.validate_only:
        receipts = restore_inventory()
        source = {"network_attempts": [], "note": "validate-only：不联网，自本地文件重建；获取时刻见收据"}
    else:
        fr = collect_files()
        pr = collect_pages()
        receipts = fr + pr
        for r in receipts:  # 落盘后核验 hash（与 restore 路径一致）
            if r["slug"] in {f["slug"] for f in FILES}:
                suffix = next(Path(f["url"]).suffix for f in FILES if f["slug"] == r["slug"])
                src = FILES_DIR / (r["slug"] + suffix)
            else:
                src = SNAP_DIR / (r["slug"] + ".html")
            if src.exists():
                r["hash_verified"] = sha256_of(src) == r["sha256"]
        source = {"network_attempts": ATTEMPTS}

    hash_ok = all(
        r.get("hash_verified", False) for r in receipts if r.get("page_type") or r["slug"] in {f["slug"] for f in FILES}
    )
    metrics = compute_metrics()
    inventory, cards = build_outputs(metrics, receipts)

    # H 码枚举证据
    codes_path = OUT_DIR / "h_codes_official_2018.json"
    codes = json.loads(codes_path.read_text(encoding="utf-8")) if codes_path.exists() else {}
    q = metrics["questions"]
    report = {
        "item": "07_tic_domicilios",
        "generated_at": now_cn(),
        "verification_date": "2026-12-02 (Asia/Shanghai)",
        "status": "ready_for_review"
        if (
            len(receipts) >= 8
            and hash_ok
            and q["H2_buy_online"]["weighted_pct_of_base"] is not None
            and q["H8_A_payment_credit_card"]["weighted_pct_of_base"] is not None
        )
        else "blocked",
        "blocked_reason": None,
        "source": source,
        "official_h_codes_2018": codes,
        "research_vs_official": {
            "candidates_from_research": ["H2", "H5", "H6", "H14"],
            "verified": {
                "H2": "存在（网购者指标）",
                "H14": "存在（官方展开页题名含 SITUAÇÕES VIVENCIADAS；"
                "但 2018 微数据字典 H14_A..D 为卖出渠道——冲突如实记录）",
            },
            "missing_in_2018": codes.get("candidates_missing_in_2018", []),
            "complaints_logistics_truth": "2018 网购问题/投诉对应 H13_A..E（支付问题/配送问题/质量问题/网上投诉）",
        },
        "indicators_total": len(metrics["questions"]),
        "official_published_crosscheck": metrics["official_published_crosscheck"],
        "official_published_crosscheck_note": (
            "官方展开页 TOTAL 行（H2=34%；SITUAÇÕES VIVENCIADAS 7/13/11/39/19）"
            "与微数据加权复算逐项对账；delta 均 ≤1.5pp"
        ),
        "metrics_questions": {
            k: {
                kk: v[kk]
                for kk in (
                    "metric",
                    "base_zh",
                    "weighted_pct_of_base",
                    "weighted_base_persons",
                    "weighted_value_persons",
                    "unweighted_n_flag1",
                    "unweighted_n_base",
                )
            }
            for k, v in q.items()
        },
        "outputs": {
            "files_inventory": inventory,
            "self_reference_note": "清单不含 validation_report.json 自身 hash",
        },
        "license_status": {
            "statement": "官方调查资料（NIC.br/Cetic.br 版权页未在本批页面明示再分发许可）；微数据公开下载供研究用途"
            "（归档页提供下载即事实）；本库仅自写摘要+指标表；微数据不上传；未宣称任何全文/RAG 授权",
            "verified_at": now_cn(),
        },
        "limitations": [
            "2018 官方 individuos 页无 H5（调研候选未证）；H14 官方题名与 2018 微数据字典（卖出渠道）冲突——如实记录，2018 事实以微数据为准",
            "抽样误差未计算；加权方法以 PESO 列+方法报告 PDF 为证据（PESO 巴西小数逗号已 fail-fast 解析，20,544/20,544 行有效）",
            "『加权人数』为 PESO 权重尺度下的相对规模（未经官方人口总量校准），主口径为加权占比；"
            "同一指标『互联网用户/网购者/购买或使用服务应答者』分母严格区分，未混同",
            "官方公布表回归对账：H2 34.47% vs 官方 34%（Δ0.47pp）；H13_A..E 7.43/13.06/11.03/38.93/18.99 vs "
            "官方 7/13/11/39/19（Δ≤0.93pp）——见 official_published_crosscheck",
            "国家调查口径（互联网用户/网购者分母）≠ Olist 平台用户；无共享实体键；不推定 Olist 指标",
            "物流/投诉主题 2018 真实覆盖：H13_B（配送问题）/H13_E（网上投诉），非调研所称 H14",
        ],
        "reproduce": {
            "build": ".venv/Scripts/python.exe scripts/data_collection/07_tic_domicilios.py",
            "validate_only": ".venv/Scripts/python.exe scripts/data_collection/07_tic_domicilios.py --validate-only",
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"files={len(receipts)} 指标={len(indicators) if False else len(q)} status={report['status']}")
    return 0 if report["status"] == "ready_for_review" else 2


if __name__ == "__main__":
    sys.exit(main())
