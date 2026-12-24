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
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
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
    component: str = ""              # U3-02：统计组件类型（M16 的 numerator/denominator；
                                     # 空=完整指标）。组件绑定受 COHORT_BINDINGS 强约束。

    def as_dict(self) -> dict:
        return {"metric_id": self.metric_id, "value": self.value, "unit": self.unit,
                 "period": self.period, "filters": dict(self.filters),
                 "source_field": self.source_field, "child_task_id": self.child_task_id,
                 "report_sha": self.report_sha, "report_path": self.report_path,
                 "display": self.display, "category": self.category,
                 "claim_type": self.claim_type, "component": self.component}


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
    # U3-02（MT-04）：内部计数指标（非原 20 编码；不增加编码覆盖进度）
    "cohort_delivered_valid_orders": {"count"},
}

# ---------------------------------------------------------------------------
# U3-02（MT-04）：cohort（stats.cohort.*）绑定的强约束白名单。
# 凡 source_field 落在 stats.cohort.* 的 FactRef 必须（metric_id, component, unit,
# source_field）四元组逐项命中；M16 组件只允许具体字段，ratio 不得放宽为 count。
# ---------------------------------------------------------------------------
COHORT_BINDINGS: dict[tuple, tuple] = {
    ("cohort_delivered_valid_orders", ""): ("stats.cohort.delivered_valid_orders", "count"),
    ("rated_orders", ""): ("stats.cohort.rated_orders", "count"),
    ("unrated_orders", ""): ("stats.cohort.unrated_orders", "count"),
    ("m16_order_bad_review_rate", "numerator"): ("stats.cohort.bad_1_2_orders", "count"),
    ("m16_order_bad_review_rate", "denominator"): ("stats.cohort.rated_orders", "count"),
    ("m16_order_bad_review_rate", ""): ("stats.cohort.m16_overall.rate_4dp", "ratio"),
}


FULL_PERIOD_SQL_TEMPLATE_NAME = "SQL_CATEGORY_FULL"


def full_period_statement_sha256(n: int) -> str:
    """受控全期品类模板按准确参数 n 重建的语句指纹（模板常量=services/monthly_analysis
    .SQL_CATEGORY_FULL，零改动；与生产渲染同一表达式 SQL_CATEGORY_FULL % {"n": n}）。"""
    import hashlib
    import monthly_analysis as ma
    tpl = getattr(ma, FULL_PERIOD_SQL_TEMPLATE_NAME)
    return hashlib.sha256((tpl % {"n": n}).encode("utf-8")).hexdigest()


def is_full_period_category_block(rep: dict, ex: dict) -> bool:
    """U3-03：SHA 绑定报告自身元数据判定的「全期品类 Top-N 执行块」（候选2 收紧）。
    必须同时成立（全部来自报告字节；不读 plan.json/用户问句）：
    (1) stats.monthly.fixed_params 的键恰为 {"n"} 且 n 为正整数——出现任何其它键
        （states/window/months/嵌套月份/品类等）即不判全期，走诚实不可验证路径；
    (2) 执行块列含 category/amount/share 且不含 ym/month_total；
    (3) 正向 SQL 身份：execution.sql_sha256 存在，且等于受控全期模板按 n 重建的语句
        指纹；报告 sql_refs 存在且包含该指纹。身份缺失/篡改/矛盾均不判全期。"""
    fp = ((rep.get("stats") or {}).get("monthly") or {}).get("fixed_params")
    cols = set(ex.get("columns") or [])
    if not isinstance(fp, dict) or set(fp.keys()) != {"n"}:
        return False
    n = fp.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
        return False
    if not ({"category", "amount", "share"} <= cols and not ({"ym", "month_total"} & cols)):
        return False
    token = ex.get("sql_sha256")
    if not isinstance(token, str) or not token:
        return False
    try:
        want = full_period_statement_sha256(n)
    except Exception:  # noqa: BLE001 — 模板不可用=身份不可验证
        return False
    if token != want:
        return False
    refs = rep.get("sql_refs")
    if not isinstance(refs, list) or not any(
            isinstance(r, dict) and r.get("sha256") == want for r in refs):
        return False
    return True


def full_period_category_exec_index(rep: dict, loc_parts: list):
    """source_field 指向的执行块若为全期品类 Top-N 块，返回其下标；否则 None。"""
    for seg in loc_parts:
        if seg.split("[", 1)[0] == "executions":
            try:
                ei = int(seg.split("[", 1)[1].rstrip("]"))
            except (ValueError, IndexError):
                return None
            execs = ((rep.get("stats") or {}).get("monthly") or {}).get("executions") or []
            if 0 <= ei < len(execs) and is_full_period_category_block(rep, execs[ei]):
                return ei
            return None
    return None


# ---------------------------------------------------------------------------
# U3-03：M13（月度链 late_rate_month）绑定白名单——按身份触发，不依赖调用方前缀。
# 分子=late_orders、分母=base_orders（有效配送日期订单；非 M16 rated_orders、非 cohort
# population）、率=late_rate_raw（ratio，4dp 展示）。只核 M13 自身守恒，不要求 M16 字段。
# ---------------------------------------------------------------------------
M13_METRIC = "m13_delivery_late_rate_naturaldays"
M13_MONTHLY_BINDINGS = {"numerator": ("late_orders", "count"),
                        "denominator": ("base_orders", "count"),
                        "": ("late_rate_raw", "ratio")}
def _m13_loc_parts(locator: str):
    """解析 M13 月度链定位器 stats.monthly.executions[i].rows[r].<field>；
    形态不符返回 None。"""
    pre = "stats.monthly.executions["
    if not locator.startswith(pre):
        return None
    ei, sep, rest = locator[len(pre):].partition("].rows[")
    if not sep:
        return None
    ri, sep2, field = rest.partition("].")
    if not sep2 or not ei.isdigit() or not ri.isdigit():
        return None
    return int(ei), int(ri), field


def _verify_m13_binding(rep: dict, ref: "FactRef", checks: list):
    """M13 身份（metric_id=M13）必须命中 M13 白名单并满足自身守恒：
    late/base(4dp, ROUND_HALF_UP)==late_rate_raw、base>0；任何来源域外定位显式拒绝。"""
    if ref.metric_id != M13_METRIC:
        return None
    # 候选2：M13 身份无论 component、无论 source_field 指向何处都进入白名单——
    # 非 stats.monthly.executions[i].rows[r].<白名字段> 的定位一律显式拒绝，
    # 不因「非 monthly 定位/无组件声明」回落通用校验。
    want_field, want_unit = M13_MONTHLY_BINDINGS.get(ref.component or "", (None, None))
    m = _m13_loc_parts(ref.source_field or "")
    if m is None:
        return VerifyResult(False, "M13_SOURCE_DOMAIN_TAMPERED",
                            f"M13 事实 (component={ref.component!r}) 只能绑定月度链 "
                            f"stats.monthly.executions[i].rows[r].<late_orders|base_orders|"
                            f"late_rate_raw>；source_field={ref.source_field} 不在 M13 来源域",
                            checks=checks)
    if (want_field is None or m[2] != want_field
            or ref.unit != want_unit):
        return VerifyResult(False, "M13_BINDING_TAMPERED",
                            f"(component={ref.component!r}, unit={ref.unit}, "
                            f"source_field={ref.source_field}) 不在 M13 白名单"
                            f"（分子=late_orders/count、分母=base_orders/count、"
                            f"率=late_rate_raw/ratio；count 与 ratio 不可互换）", checks=checks)
    checks.append({"check": "m13_binding_whitelist", "ok": True,
                   "component": ref.component or None})
    try:
        row = _resolve_locator(_rowdict_view(rep), ".".join(ref.source_field.split(".")[:-1]))
        ei = m[0]
        cols = ((((rep.get("stats") or {}).get("monthly") or {}).get("executions") or [])[ei]
                .get("columns") or [])
        if not {"ym", "late_orders", "base_orders", "late_rate_raw"} <= set(cols):
            raise KeyError("M13 columns missing")
        late = Decimal(str(row.get("late_orders")))
        base = Decimal(str(row.get("base_orders")))
        rate = Decimal(str(row.get("late_rate_raw")))
        q4 = Decimal("0.0001")
        conserved = (base > 0 and (late / base).quantize(q4, rounding=ROUND_HALF_UP)
                     == rate.quantize(q4, rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, ZeroDivisionError, KeyError, TypeError,
            IndexError) as e:
        return VerifyResult(False, "M13_CONSERVATION_UNVERIFIABLE",
                            f"M13 行字段不可解析: {type(e).__name__}", checks=checks)
    if not conserved:
        return VerifyResult(False, "M13_CONSERVATION_FAILED",
                            "M13 分子/有效分母/率不守恒（late/base 的 4dp != late_rate_raw，"
                            "或分母<=0）", checks=checks)
    checks.append({"check": "m13_numerator_denominator_conservation", "ok": True})
    # 率的展示精度：声明值必须等于源字段 4dp 形态（不发布更高精度、不舍入改数）
    if not ref.component:
        try:
            declared = Decimal(str(ref.value))
        except InvalidOperation:
            return VerifyResult(False, "M13_DISPLAY_PRECISION", "声明值非数值", checks=checks)
        if declared != rate.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) or \
                -declared.as_tuple().exponent > 4:
            return VerifyResult(False, "M13_DISPLAY_PRECISION",
                                f"M13 率只按源字段 4dp 发布（declared={ref.value}）",
                                checks=checks)
        checks.append({"check": "m13_rate_4dp_display", "ok": True})
    return None


def _verify_identity_domain(ref: "FactRef", checks: list):
    """U3-03 候选2：按身份的来源域静态核验，在任何定位器解析之前执行——只看
    (metric_id, component, unit, source_field 字符串)，不依赖目标字段是否存在或
    数值是否匹配，因此「改指 decoy/其它域字段」不会因字段缺失而绕到别的分支。
    cohort 专属身份与 M13 身份无论指向何处都必须命中各自白名单的定位与单位。"""
    if ref.metric_id == M13_METRIC:
        want_field, want_unit = M13_MONTHLY_BINDINGS.get(ref.component or "", (None, None))
        m = _m13_loc_parts(ref.source_field or "")
        if m is None:
            return VerifyResult(False, "M13_SOURCE_DOMAIN_TAMPERED",
                                f"M13 事实 (component={ref.component!r}) 只能绑定月度链 "
                                f"stats.monthly.executions[i].rows[r].<late_orders|base_orders|"
                                f"late_rate_raw>；source_field={ref.source_field} 不在 M13 来源域",
                                checks=checks)
        if want_field is None or m[2] != want_field or ref.unit != want_unit:
            return VerifyResult(False, "M13_BINDING_TAMPERED",
                                f"(component={ref.component!r}, unit={ref.unit}, "
                                f"source_field={ref.source_field}) 不在 M13 白名单"
                                f"（分子=late_orders/count、分母=base_orders/count、"
                                f"率=late_rate_raw/ratio；count 与 ratio 不可互换）", checks=checks)
        return None
    if (ref.metric_id, ref.component or "") in COHORT_BINDINGS:
        if not ref.source_field.startswith("stats.cohort."):
            return VerifyResult(False, "COHORT_SOURCE_DOMAIN_TAMPERED",
                                f"cohort 专属指标/组件 (metric_id={ref.metric_id}, "
                                f"component={ref.component!r}) 只能绑定其 cohort 白名单"
                                f"字段；source_field={ref.source_field} 不在 stats.cohort.* 来源域",
                                checks=checks)
        want_loc, want_unit = COHORT_BINDINGS[(ref.metric_id, ref.component or "")]
        if ref.source_field != want_loc or ref.unit != want_unit:
            return VerifyResult(False, "COHORT_BINDING_TAMPERED",
                                f"(metric_id={ref.metric_id}, component={ref.component!r}, "
                                f"unit={ref.unit}, source_field={ref.source_field}) 不在 "
                                f"cohort 绑定白名单", checks=checks)
        return None
    if ref.component:
        return VerifyResult(False, "COMPONENT_BINDING_TAMPERED",
                            f"component={ref.component!r} 仅允许 cohort/M13 白名单身份",
                            checks=checks)
    return None


def _verify_cohort_binding(rep: dict, ref: "FactRef", checks: list):
    """stats.cohort.* 绑定核验：白名单四元组 + M16 分子/分母守恒。失败返回
    VerifyResult；不涉及 cohort 的引用返回 None（既有校验继续）。

    入口判定不取决于调用方给出的 source 前缀：cohort 专属 (metric_id, component)
    （见 COHORT_BINDINGS）无论指向何处都必须进入本核验并命中 cohort 来源白名单——
    把 source_field 移到 stats.decoy.* 等非 cohort 路径时直接拒绝，不回落通用验证。"""
    if ref.metric_id == M13_METRIC:
        return None      # U3-03：M13 身份由 _verify_m13_binding 按其自身白名单核验
    is_cohort_identity = (ref.metric_id, ref.component or "") in COHORT_BINDINGS
    if not ref.source_field.startswith("stats.cohort."):
        if is_cohort_identity:
            return VerifyResult(False, "COHORT_SOURCE_DOMAIN_TAMPERED",
                                 f"cohort 专属指标/组件 (metric_id={ref.metric_id}, "
                                 f"component={ref.component!r}) 只能绑定其 cohort 白名单"
                                 f"字段；source_field={ref.source_field} 不在 stats.cohort.* "
                                 f"来源域（非 cohort 字段不得冒充 cohort 事实）",
                                 checks=checks)
        if ref.component:
            return VerifyResult(False, "COMPONENT_BINDING_TAMPERED",
                                 f"component={ref.component!r} 仅允许绑定 stats.cohort.* "
                                 f"白名单字段（source_field={ref.source_field}）",
                                 checks=checks)
        return None
    want_loc, want_unit = COHORT_BINDINGS.get((ref.metric_id, ref.component or ""),
                                              (None, None))
    if want_loc is None or ref.source_field != want_loc or ref.unit != want_unit:
        return VerifyResult(False, "COHORT_BINDING_TAMPERED",
                             f"(metric_id={ref.metric_id}, component={ref.component!r}, "
                             f"unit={ref.unit}, source_field={ref.source_field}) 不在 "
                             f"cohort 绑定白名单（M16 分子/分母=具体 count 字段；率=ratio；"
                             f"计数与率不可互换）", checks=checks)
    checks.append({"check": "cohort_binding_whitelist", "ok": True,
                   "component": ref.component or None})
    # U3-02：scope 完整性——cohort 统计实际应用的全部限定必须完整出现（拒绝缺项/
    # 清空/多项；不做"声明子集即通过"）。只核对统计 SQL 条件轴，不含 logistics_groups。
    plan_p = Path(ref.report_path).parent / "plan.json"
    try:
        plan_doc = json.loads(plan_p.read_text(encoding="utf-8")) if plan_p.is_file() else None
    except ValueError:
        plan_doc = None
    eff_scope = {k: v for k, v in _effective_filters(rep, str(rep.get("chain") or ""),
                                                     plan_doc).items()
                 if k in ("categories", "states", "period", "window")}
    if json.dumps(ref.filters, sort_keys=True, ensure_ascii=False) != \
            json.dumps(eff_scope, sort_keys=True, ensure_ascii=False):
        return VerifyResult(False, "COHORT_SCOPE_INCOMPLETE",
                             f"declared scope={ref.filters} != report applied statistical "
                             f"scope={eff_scope}（缺项/多项/清空均拒绝）", checks=checks)
    checks.append({"check": "cohort_scope_complete", "ok": True, "scope": eff_scope})
    cohort = ((rep.get("stats") or {}).get("cohort") or {})
    ov = cohort.get("m16_overall") or {}
    try:
        from decimal import ROUND_HALF_UP
        bad = Decimal(str(cohort.get("bad_1_2_orders")))
        rated = Decimal(str(cohort.get("rated_orders")))
        unrated = Decimal(str(cohort.get("unrated_orders")))
        pop = Decimal(str(cohort.get("delivered_valid_orders")))
        conserved = (Decimal(str(ov.get("bad"))) == bad
                     and Decimal(str(ov.get("rated"))) == rated
                     and (rated + unrated) == pop
                     and str(ov.get("rate_4dp")) == str(
                         (bad / rated).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)))
    except (InvalidOperation, ValueError, ZeroDivisionError, KeyError, TypeError) as e:
        return VerifyResult(False, "M16_CONSERVATION_UNVERIFIABLE",
                             f"cohort 字段不可解析: {type(e).__name__}", checks=checks)
    if not conserved:
        return VerifyResult(False, "M16_CONSERVATION_FAILED",
                             "cohort 分子/分母/总体/率不守恒（bad==m16.bad、"
                             "rated==m16.rated、rated+unrated==population、"
                             "rate_4dp==round(bad/rated,4)）", checks=checks)
    checks.append({"check": "m16_numerator_denominator_conservation", "ok": True})
    return None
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
    if months:
        return months[-1]
    # U3-02：仅有半开窗口的 cohort 事实不标 full_period（窗口=实际作用的期间限定）
    w = applied.get("window") or {}
    if w.get("start") or w.get("end_exclusive"):
        return f"window[{w.get('start')},{w.get('end_exclusive')})"   # 半开 [start,end)
    return "full_period"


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
    """字段级关系校验（对照真实磁盘报告；任一关系不成立即拒绝）。
    MC-07E：仅当 source_field 落在新命名空间 ``metric_surface_v1.`` 时，窄分支委托已签
    unified_metric_fact_guard.verify_metric_fact（其内部不再回调 verify_fact，无递归）；
    其余旧来源域（stats.cohort.*/M13/monthly/category…）全部走下方原逻辑，CANONICAL_UNITS/locator/filters 身份域不放宽。
    M6-B5（候选）：仅当 source_field 落在新命名空间 ``analysis_surface_v1.`` 时，同样窄分支委托候选
    unified_analysis_fact_guard.verify_analysis_fact（内部不回调 verify_fact）；旧域零改动、不放宽。"""
    _sf = str(getattr(ref, "source_field", "") or "")
    if _sf.startswith("metric_surface_v1."):
        from unified_metric_fact_guard import verify_metric_fact  # 已签专用 verifier（只读复用）
        return verify_metric_fact(ref)
    if _sf.startswith("analysis_surface_v1."):
        from unified_analysis_fact_guard import verify_analysis_fact  # M6-B5 候选专用 verifier
        return verify_analysis_fact(ref)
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

    # ---- U3-03 候选2：身份来源域静态核验（先于定位器解析；不依赖字段存在/数值） ----
    domain = _verify_identity_domain(ref, checks)
    if domain is not None:
        return domain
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

    # ---- U3-02：cohort 绑定白名单 + M16 分子/分母守恒 ----
    cohort_check = _verify_cohort_binding(rep, ref, checks)
    if cohort_check is not None:
        return cohort_check

    # ---- U3-03：M13（月度链）身份绑定白名单 + 分子/有效分母守恒 ----
    m13_check = _verify_m13_binding(rep, ref, checks)
    if m13_check is not None:
        return m13_check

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
        # U3-02：统计组件（component）的单位已由 COHORT_BINDINGS 白名单逐项核定
        if ref.component and ((ref.metric_id, ref.component) in COHORT_BINDINGS
                              or (ref.metric_id == M13_METRIC
                                  and ref.component in M13_MONTHLY_BINDINGS)):
            allowed = {ref.unit}      # U3-03：M13 组件同理（late/base=count）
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
    elif (is_category_row and chain == "monthly_ops"
          and full_period_category_exec_index(rep, loc_parts) is not None):
        # U3-03：全期品类 Top-N 行——时期=报告 SHA 绑定元数据（fixed_params 含 n、
        # 无月份参数、块列=category/amount/share）；元数据不足不走此分支
        expected_period = "full_period"
        period_basis = "report_fixed_params_top_n_no_month"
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
