# -*- coding: utf-8 -*-
"""U1-04 事实守卫（所有权：services/unified_fact_guard.py，新文件）。

FactRef 精确绑定 metric_id/filters/period/unit/value/source_field/child_task_id/
report_sha，对照真实磁盘 Commerce Report 做字段级关系校验（绝不只判断数字出现在
文本里）：
- report.json 字节 SHA == report_sha；report.task_id == child_task_id；
- source_field 为报告内字段定位器（如 stats.monthly.executions[0].rows[0].revenue
  或 stats.late.bad_review_rate_m16_d04），守卫按定位器解析出真实字段值；
- value 数值比对（Decimal 精确；允许 raw/4dp/×100 三种同源打印形态，逐一显式
  判定，改一位数字即失配）；
- unit：logistics 链对照报告内显式 unit 字段；monthly 链对照 metric_id 规范单位表；
- period：对照报告自身口径（monthly=stats.monthly.fixed_params / logistics=
  stats._filters.applied.months，缺省=full_period 如实）；
- filters：FactRef.filters 每个键都必须与报告 applied/plan 口径一致——未知键、
  值不符、多报筛选一律拒绝（改筛选不可通过）；
- 6 类篡改/违规全部拒绝：改数/改筛选/改单位/改时期/错引用（report_sha/
  child_task_id/source_field）/用网络数填补 SQL 失败或缺来源（值定位不到且无
  数据面来源 → 拒绝；网络证据只能进背景区，绝不进数字区）。

证据独立保存：KB（entry_id/kb_version/effective_date 或 data_version 如实）与网页
（标题/url/retrieved_at/fetched_at/status），并区分 2017–2018 同期资料 vs 现代资料
（classify_era）与 背景相关性 vs 因果结论（claim_type 校验）。
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 数据类
# ---------------------------------------------------------------------------
@dataclass
class FactRef:
    """核心数字事实引用（一个可验证的数字 = 一份绑定）。"""
    metric_id: str
    value: str                       # 显示值（raw/4dp/×100 同源形态之一）
    unit: str
    period: str                      # "2018-07" / "2018-05->2018-06" / "full_period"
    filters: dict = field(default_factory=dict)   # {"period":…} / {"group":"late",...}
    source_field: str = ""           # 报告内字段定位器
    child_task_id: str = ""
    report_sha: str = ""
    report_path: str = ""            # 定位（真实磁盘报告）
    display: str = "raw"             # raw | dp4 | pct（value 的同源打印形态声明）
    claim_type: str = "data_fact"    # data_fact | background_correlation | causal_conclusion

    def as_dict(self) -> dict:
        return {"metric_id": self.metric_id, "value": self.value, "unit": self.unit,
                 "period": self.period, "filters": dict(self.filters),
                 "source_field": self.source_field, "child_task_id": self.child_task_id,
                 "report_sha": self.report_sha, "report_path": self.report_path,
                 "display": self.display, "claim_type": self.claim_type}


@dataclass
class VerifyResult:
    ok: bool
    code: str = "OK"
    detail: str = ""
    located_value: str | None = None
    located_unit: str | None = None
    checks: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"ok": self.ok, "code": self.code, "detail": self.detail[:220],
                 "located_value": self.located_value, "located_unit": self.located_unit,
                 "checks": self.checks}


# ---------------------------------------------------------------------------
# 规范单位表（metric_id → 允许单位集合；来源=冻结 oracle/注册表口径约定）
# ---------------------------------------------------------------------------
CANONICAL_UNITS: dict[str, set] = {
    "m01_monthly_goods_revenue_delivered_brl": {"BRL"},
    "m02_valid_delivered_orders": {"count", "单"},
    "m04_avg_order_value_delivered_brl": {"BRL/订单", "BRL/单"},
    "m10_sales_mom_pct_goods_revenue": {"比值（×100=%）", "ratio", "%"},
    "m11_category_sales_contribution": {"share", "ratio", "%"},
    "m13_delivery_late_rate_naturaldays": {"ratio", "%"},
    "m16_order_bad_review_rate": {"ratio"},
    "bad_review_rate_m16_d04": {"ratio"},
    "late_orders_full": {"count", "单"},
    "on_time_orders_full": {"count", "单"},
    "rated_orders": {"count", "单"},
    "unrated_orders": {"count", "单"},
    "coverage_indexed_over_total": {"ratio"},
}
# monthly 链 metric_id → 报告列名
MONTHLY_COLUMN = {
    "m01_monthly_goods_revenue_delivered_brl": "revenue",
    "m02_valid_delivered_orders": "orders",
    "m04_avg_order_value_delivered_brl": "avg_order_value",
    "m10_sales_mom_pct_goods_revenue": "m10_mom_pct",
}

_MONEY_KEY_RE = re.compile(r"金额|订单数|客单价|差评率|环比|revenue|orders|aov|bad_review|mom")


# ---------------------------------------------------------------------------
# 报告装载与字段定位
# ---------------------------------------------------------------------------
def load_report(report_path: str | Path, *, expect_task_id: str = "",
                 expect_sha: str = "") -> dict:
    """装载真实磁盘报告并核验 SHA/task_id（错引用第一道闸）。"""
    p = Path(report_path)
    if not p.is_file():
        raise FileNotFoundError(f"report not found: {p}")
    raw = p.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if expect_sha and sha != expect_sha:
        raise ValueError(f"REPORT_SHA_MISMATCH: expect={expect_sha[:16]}… actual={sha[:16]}…")
    rep = json.loads(raw.decode("utf-8"))
    if expect_task_id and str(rep.get("task_id")) != str(expect_task_id):
        raise ValueError(f"TASK_ID_MISMATCH: report.task_id={rep.get('task_id')}"
                          f" != factref.child_task_id={expect_task_id}")
    rep["_sha256"] = sha
    return rep


def _rowdict_view(node: Any) -> Any:
    """把报告中 {columns:[…], rows:[[…],…]} 的执行块物化为 row-dict 视图
    （stats.monthly.executions[i].rows[j].<列名> 可定位；深拷贝，不改输入）。"""
    if isinstance(node, dict):
        cols = node.get("columns")
        rows = node.get("rows")
        out = {}
        if (isinstance(cols, list) and isinstance(rows, list)
                and cols and all(isinstance(c, str) for c in cols)
                and all(isinstance(r, list) for r in rows)):
            out = {k: _rowdict_view(v) for k, v in node.items() if k != "rows"}
            out["rows"] = [{c: (r[i] if i < len(r) else None)
                             for i, c in enumerate(cols)} for r in rows]
            return out
        return {k: _rowdict_view(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_rowdict_view(x) for x in node]
    return node


def _resolve_locator(rep: dict, locator: str) -> Any:
    """解析报告内字段定位器（点路径 + [i] 索引；rows 以列名访问需先物化视图；
    不支持通配）。"""
    cur: Any = rep
    for part in locator.split("."):
        m = re.fullmatch(r"([A-Za-z0-9_]+)(\[(\d+)\])?", part)
        if not m:
            raise KeyError(f"BAD_LOCATOR_PART: {part}")
        key, _, idx = m.groups()
        if not isinstance(cur, dict) or key not in cur:
            raise KeyError(f"LOCATOR_MISSING: {locator} (at {key})")
        cur = cur[key]
        if idx is not None:
            i = int(idx)
            if not isinstance(cur, list) or i >= len(cur):
                raise KeyError(f"LOCATOR_INDEX_MISSING: {locator} (at [{i}])")
            cur = cur[i]
    return cur


def _effective_period(rep: dict, chain: str) -> str:
    """报告自身口径的有效时期（字段级真值来源）。"""
    stats = rep.get("stats") or {}
    if chain == "monthly_ops":
        fp = (stats.get("monthly") or {}).get("fixed_params") or {}
        months = sorted({v for v in fp.values()
                          if isinstance(v, str) and len(v) == 7 and v[4] == "-"})
        return months[-1] if months else "full_period"
    applied = ((stats.get("_filters") or {}).get("applied") or {})
    months = sorted(applied.get("months") or [])
    return months[-1] if months else "full_period"


def _effective_filters(rep: dict, chain: str, plan: dict | None) -> dict:
    """报告自身口径的有效筛选（字段级真值来源）。"""
    stats = rep.get("stats") or {}
    if chain == "monthly_ops":
        fp = (stats.get("monthly") or {}).get("fixed_params") or {}
        months = sorted({v for v in fp.values()
                          if isinstance(v, str) and len(v) == 7 and v[4] == "-"})
        out: dict = {}
        if months:
            out["period"] = months if len(months) > 1 else months[0]
        return out
    applied = ((stats.get("_filters") or {}).get("applied") or {})
    out = {}
    if applied.get("months"):
        out["period"] = applied["months"][-1]
    if applied.get("states"):
        out["states"] = sorted(applied["states"])
    if applied.get("categories"):
        out["categories"] = sorted(applied["categories"])
    groups = applied.get("logistics_groups") or []
    if groups:
        out["group"] = sorted(groups)   # 列表语义：声明值须为其中一员（plan compare 各组）
    if applied.get("window") and (applied["window"].get("start")
                                   or applied["window"].get("end_exclusive")):
        out["window"] = applied["window"]
    return out


def _value_matches(located: str, declared: str) -> bool:
    """数值精确比对：Decimal 相等；允许 raw/4dp/×100 三种同源打印形态。
    改一位数字 → 任何形态都不等 → False。"""
    try:
        raw = Decimal(str(located))
        want = Decimal(str(declared))
    except (InvalidOperation, ValueError):
        return str(located) == str(declared)
    candidates = {raw}
    try:
        candidates.add(Decimal(raw.quantize(Decimal("0.0001"))))
        candidates.add(Decimal(raw.quantize(Decimal("0.01"))))
    except InvalidOperation:
        pass
    candidates.add(raw * Decimal(100))
    try:
        candidates.add(Decimal((raw * Decimal(100)).quantize(Decimal("0.0001"))))
        candidates.add(Decimal((raw * Decimal(100)).quantize(Decimal("0.01"))))
    except InvalidOperation:
        pass
    return want in candidates


# ---------------------------------------------------------------------------
# 核心校验
# ---------------------------------------------------------------------------
def verify_fact(ref: FactRef) -> VerifyResult:
    """字段级关系校验（对照真实磁盘报告；任一关系不成立即拒绝）。"""
    checks: list[dict] = []
    try:
        rep = load_report(ref.report_path, expect_task_id=ref.child_task_id,
                           expect_sha=ref.report_sha)
    except FileNotFoundError as e:
        return VerifyResult(False, "WRONG_CHILD_TASK_ID", str(e), checks=checks)
    except ValueError as e:
        code = "REPORT_SHA_MISMATCH" if "REPORT_SHA" in str(e) else "TASK_ID_MISMATCH"
        return VerifyResult(False, code, str(e), checks=checks)
    checks.append({"check": "report_sha_and_task_id", "ok": True})

    if not ref.source_field:
        return VerifyResult(False, "MISSING_SOURCE_FIELD",
                             "缺 source_field（无数据面来源定位）", checks=checks)
    chain = str(rep.get("chain") or "")
    try:
        located = _resolve_locator(_rowdict_view(rep), ref.source_field)
    except KeyError as e:
        return VerifyResult(False, "WRONG_SOURCE_FIELD", str(e), checks=checks)
    located_str = str(located)

    # 数值（字段级精确比对；改数即拒）
    if isinstance(located, dict):
        raw_val = located.get("value", located.get("rate_raw", located.get("rate_4dp")))
        located_unit = located.get("unit")
        val_ok = _value_matches(str(raw_val), ref.value) or \
            (located.get("rate_4dp") and str(located["rate_4dp"]) == ref.value)
        if not val_ok:
            return VerifyResult(False, "VALUE_TAMPERED",
                                 f"declared={ref.value} located={raw_val}",
                                 located_value=str(raw_val), located_unit=located_unit,
                                 checks=checks)
    else:
        located_unit = None
        if not _value_matches(located_str, ref.value):
            return VerifyResult(False, "VALUE_TAMPERED",
                                 f"declared={ref.value} located={located_str}",
                                 located_value=located_str, checks=checks)
    checks.append({"check": "value_field_match", "ok": True,
                    "locator": ref.source_field})

    # 单位（logistics=报告显式 unit 字段；monthly=规范单位表）
    if located_unit is not None:
        if str(located_unit) != ref.unit:
            return VerifyResult(False, "UNIT_TAMPERED",
                                 f"declared={ref.unit} located={located_unit}",
                                 located_unit=located_unit, checks=checks)
    else:
        allowed = CANONICAL_UNITS.get(ref.metric_id)
        if allowed is None or ref.unit not in allowed:
            return VerifyResult(False, "UNIT_TAMPERED",
                                 f"unit={ref.unit} not allowed for {ref.metric_id}"
                                 f" (allowed={sorted(allowed or set())})", checks=checks)
    checks.append({"check": "unit", "ok": True})

    # 时期（对照报告自身口径）
    eff_period = _effective_period(rep, chain)
    if ref.period != eff_period:
        return VerifyResult(False, "PERIOD_TAMPERED",
                             f"declared={ref.period} report_effective={eff_period}",
                             checks=checks)
    checks.append({"check": "period", "ok": True, "effective": eff_period})

    # 筛选（对照报告自身口径 + plan compare；未知键/值不符/多报均拒）
    plan_path = Path(ref.report_path).parent / "plan.json"
    plan = None
    if plan_path.is_file():
        try:
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
        except ValueError:
            plan = None
    eff_filters = _effective_filters(rep, chain, plan)
    for k, v in ref.filters.items():
        if k not in eff_filters:
            return VerifyResult(False, "FILTER_KEY_NOT_IN_REPORT",
                                 f"filter key {k!r} not in report effective filters "
                                 f"{sorted(eff_filters)}（改筛选/多报拒绝）", checks=checks)
        got = eff_filters[k]
        if isinstance(got, list) and not isinstance(v, list):
            ok = v in got                      # 列表语义：声明值须为报告 applied 集合一员
        else:
            ok = json.dumps(v, sort_keys=True, ensure_ascii=False) == \
                json.dumps(got, sort_keys=True, ensure_ascii=False)
        if not ok:
            return VerifyResult(False, "FILTER_TAMPERED",
                                 f"{k}: declared={v} report_effective={got}",
                                 checks=checks)
    checks.append({"check": "filters", "ok": True, "effective": eff_filters})

    return VerifyResult(True, "OK", "all field-level relations hold",
                         located_value=located_str, located_unit=located_unit,
                         checks=checks)


# ---------------------------------------------------------------------------
# 证据独立保存（KB / 网页）与 分类
# ---------------------------------------------------------------------------
def save_kb_evidence(*, kb_version: str, entry_id: str, dataset_id: str = "",
                      data_version: str = "", effective_date: str = "",
                      source: str = "") -> dict:
    """KB 证据独立保存（真实字段如实；无 effective_date 字段时以 data_version/
    release 序如实替代，不编造日期）。"""
    if not kb_version or not entry_id:
        raise ValueError("KB evidence requires kb_version and entry_id")
    rec = {"kind": "kb", "kb_version": kb_version, "entry_id": entry_id,
            "dataset_id": dataset_id, "data_version": data_version,
            "effective_date": effective_date or None,
            "source": source or "commerce_m5_kb"}
    if not effective_date and data_version:
        rec["effective_date_note"] = "KB 无独立生效日期字段；以 data_version 版本标识如实替代"
    return rec


def save_web_evidence(*, title: str, url: str, retrieved_at_utc: str,
                       fetched_at_utc: str | None = None, status: int | None = None,
                       claim_type: str = "background_correlation") -> dict:
    """网页证据独立保存（检索时间与抓取时间分字段；claim_type 默认=背景相关）。"""
    if not url or not retrieved_at_utc:
        raise ValueError("web evidence requires url and retrieved_at_utc")
    if claim_type not in ("background_correlation", "causal_conclusion"):
        raise ValueError("claim_type must be background_correlation|causal_conclusion")
    return {"kind": "web", "title": title or "", "url": url,
             "retrieved_at_utc": retrieved_at_utc,
             "fetched_at_utc": fetched_at_utc, "http_status": status,
             "claim_type": claim_type, "era": classify_era({"url": url})}


def classify_era(evidence: dict) -> str:
    """区分 2017–2018 同期资料 vs 现代资料（published_date/url 年份字段判定；
    无法判定=unknown，绝不猜）。"""
    for src in (str(evidence.get("published_date") or ""),
                 str(evidence.get("url") or ""),
                 str(evidence.get("title") or "")):
        m = re.search(r"(20\d{2})", src)
        if m:
            y = int(m.group(1))
            if 2017 <= y <= 2018:
                return "contemporaneous_2017_2018"
            if y >= 2019:
                return "modern"
            if y <= 2016:
                return "modern_archive"
    return "unknown_era"


def check_claim_type(claim_type: str, evidence: list[dict]) -> dict:
    """背景相关性 vs 因果结论：因果结论必须由 data_fact 或显式 causal 证据支撑；
    仅背景相关证据时宣称因果 → 拒绝（伪装拦截）。"""
    has_causal = any(e.get("claim_type") == "causal_conclusion" for e in evidence)
    has_data = any(e.get("claim_type") == "data_fact" or e.get("kind") == "kb"
                    for e in evidence)
    if claim_type == "causal_conclusion":
        if has_causal and has_data:
            return {"ok": True}
        return {"ok": False, "code": "CORRELATION_AS_CAUSAL",
                 "detail": "因果结论缺乏因果证据支撑（仅背景相关/无数据证据）——拒绝"}
    return {"ok": True}
