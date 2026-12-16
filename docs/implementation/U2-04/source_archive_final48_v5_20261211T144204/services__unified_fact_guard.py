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
    category: str = ""               # U2-02：品类身份（同一报告行的 category 列原值；
                                     # 非筛选键——不参与 filters 白名单校验，仅供投影/
                                     # HTTP 面携带身份；篡改仍由 value/period/SHA 拒）
    claim_type: str = "data_fact"    # data_fact | background_correlation | causal_conclusion

    def as_dict(self) -> dict:
        return {"metric_id": self.metric_id, "value": self.value, "unit": self.unit,
                 "period": self.period, "filters": dict(self.filters),
                 "source_field": self.source_field, "child_task_id": self.child_task_id,
                 "report_sha": self.report_sha, "report_path": self.report_path,
                 "display": self.display, "category": self.category,
                 "claim_type": self.claim_type}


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
    "m11_category_sales_contribution": {"share", "ratio", "%", "BRL"},
    # U2-02（root 五路径授权演进）：m11 品类贡献含金额（report amount 列，BRL——
    # D07 ads_v_category_monthly_d07 amount 列即 M11 贡献金额）与占比（share/ratio）
    # 两个真实字段面；单位仍受本白名单约束，改数/改期/改筛/错引用拒绝语义不变。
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

    # ---- 定位行解析（U2-02-R2：unit绑定/category身份/行级时期共用） ----
    loc_parts = ref.source_field.split(".")
    tail = loc_parts[-1] if loc_parts else ""
    parent_path = ".".join(loc_parts[:-1]) if len(loc_parts) >= 2 else None
    row_obj = None
    if parent_path:
        try:
            row_obj = _resolve_locator(_rowdict_view(rep), parent_path)
        except KeyError:
            row_obj = None
    row_category = (row_obj.get("category")
                     if isinstance(row_obj, dict) else None)
    row_ym = (row_obj.get("ym") if isinstance(row_obj, dict) else None)
    is_category_row = (isinstance(row_obj, dict) and "category" in row_obj)

    # ---- U2-02-R1-B1 修复①：单位与定位列类型绑定（列语义权威；仅 monthly
    # 列表行面 located_unit=None 时适用；logistics 显式 unit 走上方分支） ----
    COLUMN_FIELD_UNITS = {
        "amount": {"BRL"},
        "revenue": {"BRL"},
        "avg_order_value": {"BRL/订单", "BRL/单"},
        "orders": {"count", "单"},
        "share": {"share", "ratio", "%"},
        "rate": {"ratio", "%"},
        "mom_pct": {"比值（×100=%）", "ratio", "%"},
        "late_rate": {"ratio", "%"},
    }
    if located_unit is None and tail in COLUMN_FIELD_UNITS:
        if ref.unit not in COLUMN_FIELD_UNITS[tail]:
            return VerifyResult(False, "UNIT_TAMPERED",
                                 f"unit={ref.unit} inconsistent with located column "
                                 f".{tail} (allowed={sorted(COLUMN_FIELD_UNITS[tail])}；"
                                 f"金额/占比列类型不可互换)",
                                 checks=checks)
        # 百分比单位纪律：% 仅接受已×100形态（分数直接贴%拒绝）
        if ref.unit in ("%", "pct"):
            d_loc = d_val = None
            try:
                d_loc = Decimal(str(located_str))
                d_val = Decimal(str(ref.value))
            except (InvalidOperation, ValueError):
                d_loc = d_val = None
            scaled_ok = False
            if d_loc is not None and d_val is not None:
                scaled_ok = (abs(d_val - d_loc * 100) <= Decimal("0.005")
                             or d_val.quantize(Decimal("0.0001")) ==
                             (d_loc * 100).quantize(Decimal("0.0001")))
            if not scaled_ok:
                return VerifyResult(False, "UNIT_TAMPERED",
                                     f"unit=% requires x100-scaled value; declared="
                                     f"{ref.value} located_fraction={located_str}",
                                     checks=checks)
    checks.append({"check": "unit_column_binding", "ok": True, "column": tail})

    # ---- U2-02-R1-B1 修复②：category 身份绑定到 source_field 所定位行 ----
    if row_category is not None:
        # 品类行：m11 引用必须携带且一致；任何其它metric若声明也必须一致
        if not str(ref.category or "").strip():
            if ref.metric_id == "m11_category_sales_contribution":
                return VerifyResult(False, "CATEGORY_TAMPERED",
                                     "m11 category-row FactRef missing category "
                                     "identity（缺category拒绝）", checks=checks)
        elif str(ref.category).strip() != str(row_category).strip():
            return VerifyResult(False, "CATEGORY_TAMPERED",
                                 f"declared category={ref.category} != located "
                                 f"row category={row_category}（乱category拒绝）",
                                 checks=checks)
        checks.append({"check": "category_identity", "ok": True,
                        "located_row_category": row_category})
    elif ref.category:
        return VerifyResult(False, "CATEGORY_TAMPERED",
                             f"declared category={ref.category} but located row "
                             f"has no category column（非品类行不得贴品类）",
                             checks=checks)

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

    # 时期（U2-02-R2 行级绑定：概览行以自身 ym 为准；品类行按 plan
    # d07_question_key → 目录 params 排序月与品类执行块序号对应（原 Graph 先 a 后 b
    # 的固定执行顺序）；均不可得时退回报告整体口径）
    eff_period = _effective_period(rep, chain)
    expected_period = eff_period
    period_basis = "report_effective"
    if isinstance(row_ym, str) and len(row_ym) == 7 and row_ym[4] == "-":
        expected_period = row_ym
        period_basis = "overview_row_ym"
    elif is_category_row:
        # U2-02-R3（root实锤修复）：品类行时期=SHA绑定report自身 stats.monthly.
        # fixed_params 排序月列表（含重复值，a/b对应原冻结模板先a后b执行顺序）×
        # 品类执行块序号；不读未SHA绑定的plan.json/目录key（plan缺失/损坏/被改key
        # 均不影响report事实期）；参数缺失/不足/与块数不对应 → PERIOD_UNVERIFIABLE
        # 诚实拒绝，绝不回退整体最大月份假装验证OK。
        monthly = (rep.get("stats") or {}).get("monthly") or {}
        fp_all = monthly.get("fixed_params") or {}
        param_months = sorted(v for v in fp_all.values()
                               if isinstance(v, str) and len(v) == 7 and v[4] == "-")
        execs_all = []
        ordinal = None
        try:
            execs_all = monthly.get("executions") or []
            ei = None
            for seg in loc_parts:            # 段形如 "executions[1]"（括号附于段名）
                if seg.split("[", 1)[0] == "executions":
                    ei = int(seg.split("[", 1)[1].rstrip("]"))
                    break
            if ei is not None:
                ordinal = sum(1 for e in execs_all[:ei] if isinstance(e, dict) and
                               {"category", "amount"} <= set(e.get("columns") or []))
        except (ValueError, IndexError, TypeError):
            ordinal = None
        cat_exec_count = sum(1 for e in execs_all if isinstance(e, dict) and
                              {"category", "amount"} <= set(e.get("columns") or []))
        if (param_months and ordinal is not None
                and len(param_months) == cat_exec_count
                and ordinal < len(param_months)):
            expected_period = param_months[ordinal]
            period_basis = "report_params_exec_order"
        else:
            return VerifyResult(False, "PERIOD_UNVERIFIABLE",
                                 f"category-row period not derivable from report "
                                 f"metadata: params={param_months} "
                                 f"category_execs={cat_exec_count} ordinal={ordinal}"
                                 f"（不回退最大月，诚实拒绝）",
                                 checks=checks)
    if ref.period != expected_period:
        return VerifyResult(False, "PERIOD_TAMPERED",
                             f"declared={ref.period} expected={expected_period} "
                             f"(basis={period_basis}, report_effective={eff_period})",
                             checks=checks)
    checks.append({"check": "period", "ok": True, "effective": expected_period,
                    "basis": period_basis})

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
