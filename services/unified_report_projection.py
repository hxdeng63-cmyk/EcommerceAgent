"""U2-02 只读报告投影 helper（root 五路径+context 第六授权；所有权：本文件）。

rev3（U2-02-R2）：多月显式请求（如 ['2018-05','2018-06']）逐月绑定——每个月分别
取其品类执行块/概览行并独立 Decimal 守恒；月份来源=执行顺序↔fixed_params 排序
参数（原 Graph pair handler 先 a 后 b 的确定顺序，不凭数值相等猜月）；请求集外
月份 scope_expanded 如实标注（不删行、不隐藏），仅绑定请求月字段；同月 a=b 与
单月形态不变；请求月缺失=提取失败（调用面按 verification_failed/partial 诚实
拒绝，绝不空数字 published）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from unified_fact_guard import FactRef, is_full_period_category_block

_M11 = "m11_category_sales_contribution"
_M01 = "m01_monthly_goods_revenue_delivered_brl"
_TOL = Decimal("0.01")


@dataclass
class Projection:
    core: list = field(default_factory=list)
    months_seen: list = field(default_factory=list)  # 报告实际执行月份（升序）
    months_bound: list = field(default_factory=list)  # 本次绑定月份（升序）
    bound_month: str | None = None  # 兼容单月消费面（唯一时=该月）
    scope_expanded: bool = False  # 报告执行月份超出请求集合
    extraction_ok: bool = False
    conservation_ok: bool | None = None
    conservation_detail: dict = field(default_factory=dict)
    note: str = ""


def _dec(v):
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def _q4(v: Decimal) -> str:
    return str(v.quantize(Decimal("0.0001")))


def _month_like(v) -> bool:
    return isinstance(v, str) and len(v) == 7 and v[4] == "-"


def project_category_factrefs(
    rep: dict, *, requested_period, child_task_id: str, report_sha: str, report_path: str
) -> Projection:
    p = Projection()
    execs = (rep.get("stats") or {}).get("monthly", {}).get("executions") or []
    fixed = (rep.get("stats") or {}).get("monthly", {}).get("fixed_params") or {}
    if not execs:
        p.note = "report has no stats.monthly.executions"
        return p

    # ---- 请求月份集合（str 或 list） ----
    if isinstance(requested_period, list):
        req_set = {m for m in requested_period if _month_like(m)}
    elif _month_like(requested_period):
        req_set = {requested_period}
    else:
        req_set = set()
    p.bound_month = sorted(req_set)[0] if len(req_set) == 1 else None

    # ---- 块分类：概览（ym+revenue）与品类（category+amount+share+month_total） ----
    overview_rows: dict = {}  # ym -> (exec_idx, row_idx, {col:val})
    cat_execs: list = []  # 按执行顺序的品类块
    for ei, ex in enumerate(execs):
        cols = ex.get("columns") or []
        if "ym" in cols and "revenue" in cols:
            for ri, row in enumerate(ex.get("rows") or []):
                rd = dict(zip(cols, row, strict=False))
                ym = rd.get("ym")
                if _month_like(ym):
                    overview_rows.setdefault(ym, (ei, ri, rd))
        elif {"category", "amount", "share", "month_total"} <= set(cols):
            rows = [dict(zip(cols, r, strict=False)) for r in (ex.get("rows") or [])]
            cat_execs.append({"exec_idx": ei, "cols": cols, "ci": {c: i for i, c in enumerate(cols)}, "rows": rows})

    # ---- U3-03：全期品类 Top-N（报告 SHA 绑定元数据：fixed_params 含 n 且无月份参数；
    # 块列=category/flag/amount/share）。不缺月份就当全期、不退回最大月份、不读
    # plan.json/用户问句；元数据不足（下方分支）仍诚实不可验证。 ----
    fp_blocks = [ei for ei, ex in enumerate(execs) if is_full_period_category_block(rep, ex)]
    if fp_blocks and not cat_execs and not overview_rows:
        return _project_full_period_topn(
            p, rep, execs, fp_blocks, child_task_id=child_task_id, report_sha=report_sha, report_path=report_path
        )

    # ---- 月份来源（rev6：执行顺序↔fixed_params 排序列表（含重复值，a/b对应原
    # 冻结模板先a后b固定顺序）；不凭数值相等猜月；块数与参数数不对应→不绑定
    # （诚实缺失，guard面 PERIOD_UNVERIFIABLE） ----
    param_months = sorted(v for v in fixed.values() if _month_like(v))
    seen = set()
    if param_months and len(cat_execs) == len(param_months):
        for i, blk in enumerate(cat_execs):
            blk["month"] = param_months[i]
            seen.add(param_months[i])
    else:
        p.note = (
            "category-exec count != fixed-param month count; category "
            "months left unbound (honest, no value-match guessing)"
        )
    for ym in overview_rows:
        seen.add(ym)
    p.months_seen = sorted(seen)

    # ---- 请求集合处理 ----
    if not req_set:
        if len(p.months_seen) == 1:
            req_set = {p.months_seen[0]}
            p.bound_month = p.months_seen[0]
        else:
            p.scope_expanded = len(p.months_seen) > 1
            p.note = "multi-month report without explicit requested period; refusing to pick"
            return p
    p.scope_expanded = not set(p.months_seen) <= req_set
    bind_months = sorted(req_set & set(p.months_seen))
    p.months_bound = bind_months
    if not bind_months:
        p.note = f"requested periods {sorted(req_set)} absent from report months {p.months_seen}"
        return p

    # ---- 逐月绑定（每月独立：总额+全量品类行+独立守恒；同参数冗余执行块
    # （a=b 同月键下 pair handler 对同月执行两次同一模板）按月取首块——该块完整
    # 代表当月贡献，冗余块如实计数入注记） ----
    core: list = []
    per_month: dict = {}
    all_ok = True
    duplicate_blocks = sum(1 for b in cat_execs if sum(1 for x in cat_execs if x["month"] == b["month"]) > 1)
    for month in bind_months:
        ov = overview_rows.get(month)
        blk = next((b for b in cat_execs if b["month"] == month), None)
        month_ok = bool(ov and blk)
        m01_val = None
        if ov:
            ei_o, ri_o, rd_o = ov
            rev = _dec(rd_o.get("revenue"))
            if rev is not None:
                m01_val = rev
                core.append(
                    FactRef(
                        metric_id=_M01,
                        value=f"{rev:.2f}",
                        unit="BRL",
                        period=month,
                        filters={"period": month},
                        source_field=(f"stats.monthly.executions[{ei_o}].rows[{ri_o}].revenue"),
                        child_task_id=child_task_id,
                        report_sha=report_sha,
                        report_path=report_path,
                        category="",
                    )
                )
        parts_sum = Decimal("0")
        n_rows = 0
        if blk:
            mt_dec = _dec(blk["rows"][0].get("month_total")) if blk["rows"] else None
            for ri, rd in enumerate(blk["rows"]):
                amt = _dec(rd.get("amount"))
                sh = _dec(rd.get("share"))
                if amt is None:
                    continue
                n_rows += 1
                parts_sum += amt
                core.append(
                    FactRef(
                        metric_id=_M11,
                        value=f"{amt:.2f}",
                        unit="BRL",
                        period=month,
                        filters={"period": month},
                        source_field=(f"stats.monthly.executions[{blk['exec_idx']}].rows[{ri}].amount"),
                        child_task_id=child_task_id,
                        report_sha=report_sha,
                        report_path=report_path,
                        category=str(rd.get("category") or ""),
                    )
                )
                if sh is not None:
                    core.append(
                        FactRef(
                            metric_id=_M11,
                            value=_q4(sh),
                            unit="share",
                            display="dp4",
                            period=month,
                            filters={"period": month},
                            source_field=(f"stats.monthly.executions[{blk['exec_idx']}].rows[{ri}].share"),
                            child_task_id=child_task_id,
                            report_sha=report_sha,
                            report_path=report_path,
                            category=str(rd.get("category") or ""),
                        )
                    )
            month_ok = month_ok and n_rows > 0
            if mt_dec is not None and parts_sum != mt_dec and abs(parts_sum - mt_dec) > _TOL:
                month_ok = False
            if m01_val is not None and m01_val == mt_dec:
                pass
            else:
                month_ok = False
        else:
            month_ok = False
        per_month[month] = {"rows": n_rows, "sum_category_amounts": str(parts_sum), "conservation_ok": month_ok}
        all_ok = all_ok and month_ok and (m01_val is not None)

    p.core = core
    p.extraction_ok = bool(bind_months) and all_ok
    p.conservation_ok = all_ok
    p.conservation_detail = {
        "per_month": per_month,
        "months_bound": bind_months,
        "tolerance": str(_TOL),
        "topn_truncated": False,
        "exact_sum_by_month": True,
        "duplicate_category_execs_skipped": duplicate_blocks,
    }
    # 单月形态兼容聚合字段（旧探针/消费面同形）
    if len(bind_months) == 1:
        pm = per_month[bind_months[0]]
        ov = overview_rows.get(bind_months[0])
        p.conservation_detail.update(
            {
                "rows_bound": pm["rows"],
                "sum_category_amounts": pm["sum_category_amounts"],
                "overview_revenue": (str(_dec(ov[2].get("revenue"))) if ov else None),
                "exact_match": (
                    pm["conservation_ok"] and pm["sum_category_amounts"] == str(_dec(ov[2].get("revenue")))
                    if ov
                    else False
                ),
            }
        )
    p.months_bound = bind_months
    return p


# ---------------------------------------------------------------------------
# U3-02（MT-04）：cohort（delivered_valid 订单总体）真实结果投影
# ---------------------------------------------------------------------------
from decimal import ROUND_HALF_UP  # noqa: E402

_COHORT_POP = "cohort_delivered_valid_orders"  # 内部计数指标（非原 20 编码）
_M16 = "m16_order_bad_review_rate"


@dataclass
class CohortProjection:
    core: list = field(default_factory=list)
    extraction_ok: bool = False
    conservation_ok: bool | None = None
    conservation_detail: dict = field(default_factory=dict)
    categories: list = field(default_factory=list)
    period: str = "full_period"
    note: str = ""


SCOPE_KEYS = ("categories", "states", "period", "window")


def cohort_period_label(applied: dict) -> str:
    """cohort 事实的时期标签：有月份=末月；仅有半开窗口=窗口标签（不标 full_period）；
    二者皆无=full_period。与 unified_fact_guard._effective_period 同口径。"""
    months = applied.get("months") or []
    if months:
        return months[-1]
    w = applied.get("window") or {}
    if w.get("start") or w.get("end_exclusive"):
        return f"window[{w.get('start')},{w.get('end_exclusive')})"
    return "full_period"


def cohort_scope_filters(applied: dict) -> dict:
    """cohort 总体统计实际应用的筛选（与 unified_fact_guard._effective_filters 的
    键和取值同口径）：categories/states 排序列表、months→period（末月）、
    半开 window（start/end_exclusive 任一非空才出现）。空轴不写入。"""
    out: dict = {}
    if applied.get("categories"):
        out["categories"] = sorted(applied["categories"])
    if applied.get("states"):
        out["states"] = sorted(applied["states"])
    months = applied.get("months") or []
    if months:
        out["period"] = months[-1]
    w = applied.get("window") or {}
    if w.get("start") or w.get("end_exclusive"):
        out["window"] = dict(w)  # 原样携带（与守卫 _effective_filters 同值）
    return out


def project_cohort_factrefs(rep: dict, *, child_task_id: str, report_sha: str, report_path: str) -> CohortProjection:
    """把 report.stats.cohort 的真实字段绑定为 FactRef：
    - 品类并集订单样本（已送达）= delivered_valid_orders（内部 count 指标；非 M02，
      M02 定义另含 has_valid_items；非 M16 分母）；
    - 有评分/无评分订单数；M16 分子（差评订单）/分母（有评分订单）以 component
      显式声明；M16 率 = m16_overall.rate_4dp（ratio）。
    守恒：bad==m16.bad、rated==m16.rated、rated+unrated==population、
    rate_4dp==round(bad/rated,4)。任一不成立 → 不发布任何 cohort 行（诚实失败）。"""
    cp = CohortProjection()
    cohort = (rep.get("stats") or {}).get("cohort") or {}
    applied = ((rep.get("stats") or {}).get("_filters") or {}).get("applied") or {}
    cp.categories = sorted(applied.get("categories") or [])
    cp.period = cohort_period_label(applied)
    ov = cohort.get("m16_overall") or {}

    def _int(key):
        v = _dec(cohort.get(key))
        return v if v is not None and v == v.to_integral_value() else None

    pop, rated, unrated, bad = (
        _int("delivered_valid_orders"),
        _int("rated_orders"),
        _int("unrated_orders"),
        _int("bad_1_2_orders"),
    )
    checks = {
        "population_present": pop is not None,
        "rated_present": rated is not None and rated > 0,
        "unrated_present": unrated is not None,
        "bad_present": bad is not None,
        "m16_bad_equals_bad": _dec(ov.get("bad")) == bad,
        "m16_rated_equals_rated": _dec(ov.get("rated")) == rated,
        "population_partition": None if None in (pop, rated, unrated) else (rated + unrated == pop),
        "rate_4dp_conserved": None
        if None in (bad, rated)
        else str(ov.get("rate_4dp")) == str((bad / rated).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
    }
    cp.conservation_detail = {
        "checks": checks,
        "population": str(pop),
        "rated": str(rated),
        "unrated": str(unrated),
        "bad": str(bad),
        "rate_4dp": ov.get("rate_4dp"),
    }
    cp.conservation_ok = all(v is True for v in checks.values())
    if not cp.conservation_ok:
        cp.note = "cohort 字段缺失或 M16 分子/分母守恒不成立；不发布 cohort 行"
        return cp
    # 实际作用于 cohort 统计 SQL 的全部业务限定必须完整携带：categories / months /
    # states / 半开 window（m4_stats_cohort.sql 的 CATEGORY_EXISTS_CLAUSE 与
    # EXTRA_CLAUSE）；logistics_groups 只作用于 late/on_time 分列统计，不属于总体
    # cohort 的 scope，评论检索选项亦不是统计 SQL 条件，均不写入 filters。
    filters = cohort_scope_filters(applied)

    def _ref(mid, value, unit, locator, component="", display="raw"):
        return FactRef(
            metric_id=mid,
            value=value,
            unit=unit,
            period=cp.period,
            filters=dict(filters),
            source_field=locator,
            child_task_id=child_task_id,
            report_sha=report_sha,
            report_path=report_path,
            display=display,
            component=component,
        )

    cp.core = [
        _ref(_COHORT_POP, str(pop), "count", "stats.cohort.delivered_valid_orders"),
        _ref("rated_orders", str(rated), "count", "stats.cohort.rated_orders"),
        _ref("unrated_orders", str(unrated), "count", "stats.cohort.unrated_orders"),
        _ref(_M16, str(bad), "count", "stats.cohort.bad_1_2_orders", component="numerator"),
        _ref(_M16, str(rated), "count", "stats.cohort.rated_orders", component="denominator"),
        _ref(_M16, str(ov.get("rate_4dp")), "ratio", "stats.cohort.m16_overall.rate_4dp", display="dp4"),
    ]
    cp.extraction_ok = True
    return cp


def _project_full_period_topn(
    p: Projection, rep: dict, execs: list, fp_blocks: list, *, child_task_id: str, report_sha: str, report_path: str
) -> Projection:
    """全期品类 Top-N：逐行绑定 amount（BRL）与 share（ratio，分母=全部品类总额，见受控
    模板 SQL_CATEGORY_FULL 的 SUM/SUM OVER ()）。Top-N 之和不必等于全类别总额，
    故不做求和守恒（conservation_ok=None，如实标注不可由报告单独验证）。"""
    ei = fp_blocks[0]
    ex = execs[ei]
    cols = ex.get("columns") or []
    core: list = []
    n_rows = 0
    for ri, row in enumerate(ex.get("rows") or []):
        rd = dict(zip(cols, row, strict=False))
        amt = _dec(rd.get("amount"))
        sh = _dec(rd.get("share"))
        if amt is None:
            continue
        n_rows += 1
        cat = str(rd.get("category") or "")
        core.append(
            FactRef(
                metric_id=_M11,
                value=f"{amt:.2f}",
                unit="BRL",
                period="full_period",
                filters={},
                source_field=f"stats.monthly.executions[{ei}].rows[{ri}].amount",
                child_task_id=child_task_id,
                report_sha=report_sha,
                report_path=report_path,
                category=cat,
            )
        )
        if sh is not None:
            core.append(
                FactRef(
                    metric_id=_M11,
                    value=_q4(sh),
                    unit="ratio",
                    display="dp4",
                    period="full_period",
                    filters={},
                    source_field=f"stats.monthly.executions[{ei}].rows[{ri}].share",
                    child_task_id=child_task_id,
                    report_sha=report_sha,
                    report_path=report_path,
                    category=cat,
                )
            )
    fp = ((rep.get("stats") or {}).get("monthly") or {}).get("fixed_params") or {}
    p.core = core
    p.months_seen = []
    p.months_bound = []
    p.bound_month = None
    p.scope_expanded = False
    p.extraction_ok = n_rows > 0
    p.conservation_ok = None
    p.conservation_detail = {
        "kind": "full_period_category_top_n",
        "rows_bound": n_rows,
        "top_n_param": fp.get("n"),
        "share_denominator": "全部品类总额（受控模板窗口合计；非 Top-N 之和）",
        "sum_conservation": "not_applicable_top_n",
    }
    p.note = (
        "full-period category Top-N bound by report metadata (fixed_params n, no month "
        "params); no sum conservation required for Top-N"
    )
    return p


# ---------------------------------------------------------------------------
# U3-03（RT-10）：M13 月度链投影（late_rate_month：ym/late_orders/base_orders/late_rate_raw）
# ---------------------------------------------------------------------------
_M13 = "m13_delivery_late_rate_naturaldays"


@dataclass
class M13Projection:
    core: list = field(default_factory=list)
    extraction_ok: bool = False
    detail: dict = field(default_factory=dict)
    note: str = ""


def project_m13_factrefs(rep: dict, *, child_task_id: str, report_sha: str, report_path: str) -> M13Projection:
    """把月度链 M13 行绑定为 FactRef：分子=late_orders（count 组件）、分母=base_orders
    （count 组件；有效配送日期订单，非 M16 rated_orders、非 cohort population）、
    率=late_rate_raw（ratio，4dp 展示；不伪造更高精度）。分母为 0 → 不发布比率、如实
    标注不可用。只核 M13 自身守恒，不依赖 M16 字段。"""
    mp = M13Projection()
    execs = ((rep.get("stats") or {}).get("monthly") or {}).get("executions") or []
    q4 = Decimal("0.0001")
    rows_n = 0
    zero_denominators: list = []
    for ei, ex in enumerate(execs):
        cols = ex.get("columns") or []
        if not {"ym", "late_orders", "base_orders", "late_rate_raw"} <= set(cols):
            continue
        for ri, row in enumerate(ex.get("rows") or []):
            rd = dict(zip(cols, row, strict=False))
            ym = rd.get("ym")
            late, base, rate = _dec(rd.get("late_orders")), _dec(rd.get("base_orders")), _dec(rd.get("late_rate_raw"))
            if not (_month_like(ym) and late is not None and base is not None and rate is not None):
                continue
            if base <= 0:
                zero_denominators.append({"ym": ym, "base_orders": str(base)})
                continue
            conserved = (late / base).quantize(q4, rounding=ROUND_HALF_UP) == rate.quantize(q4)
            if not conserved:
                mp.detail.setdefault("conservation_failures", []).append({"ym": ym})
                continue
            rows_n += 1
            loc = f"stats.monthly.executions[{ei}].rows[{ri}]"
            common = dict(
                period=ym,
                filters={"period": ym},
                child_task_id=child_task_id,
                report_sha=report_sha,
                report_path=report_path,
            )

            def _ref(component, value, unit, field, display="raw", _loc=loc, _common=common):
                return FactRef(
                    metric_id=_M13,
                    value=value,
                    unit=unit,
                    source_field=f"{_loc}.{field}",
                    component=component,
                    display=display,
                    **_common,
                )

            mp.core.extend(
                [
                    _ref("numerator", str(late), "count", "late_orders"),
                    _ref("denominator", str(base), "count", "base_orders"),
                    _ref("", str(rate.quantize(q4, rounding=ROUND_HALF_UP)), "ratio", "late_rate_raw", "dp4"),
                ]
            )
    mp.extraction_ok = rows_n > 0
    mp.detail.update({"rows_bound": rows_n, "zero_denominators": zero_denominators})
    if zero_denominators:
        mp.note = "M13 分母（有效配送日期订单）为 0 的月份比率不可用，未发布"
    if not rows_n and not zero_denominators:
        mp.note = "report has no M13 monthly rows (ym/late_orders/base_orders/late_rate_raw)"
    return mp
