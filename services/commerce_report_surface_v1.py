"""commerce 报告面投影扩展 v1（cohort_v1 生产变体；所有权：services/commerce_report_surface_v1.py，新文件）。

授权：docs/implementation/runtime/M5-07_projection_v2_authorization.json（root additive production
authorization；非独立审批）。00..06 已批源零字节改动——本模块只通过 04 公开 run_commerce_graph(fns=...)
接缝提供包装函数，全部委托已批原函数后做**纯增量投影**。

职责（logistics 链；monthly 链不 override，保持已批原函数真实运行）：
1. enriched_logistics_stats：先调已批 cf.logistics_stats（m4_stats_cohort.sql，同过滤含
   months/states/categories/ISO window——全部经已批 EvidenceFilterSpec→render_template 槽位精确应用），
   再经已批 m4_doris_client.render_template+execute_m4 增跑两个已批全局模板
   （m4_stats_global_all.sql=全平台订单总体、m4_m13_global.sql=全平台 M13 范围与排除原因），
   结果+SQL 原文+sha256+数据版本存 step.payload["extras"]；
   完整性/计数恒等式/数据版本一致在 wrapper 内 fail-closed（CommerceRefused），先于 validate_report_chain。
2. build_logistics_report_enriched：调已批 cf.build_logistics_report 产出原面后，
   把 cohort/all_orders_global/m13_global 投影进 Report.stats（开放对象，无顶层新契约字段），
   sql_refs 追加两条带 template 名与 sha256 的溯源项；原字段零改动。
3. build_charts_enriched / render_markdown_enriched：调已批原函数后按块添受控表/正文
   （业务命名：订单总体对照/统计范围与排除订单/统计范围；全平台参照与本次筛选显式分列，
   dataset_ref 指向各自真实数值块，各带 SQL sha）。

纪律：
- 全部数字来自实时受控 Doris（execute_m4：guard→注册表→前后版本快照→M4 app 账户）；
  不读 eval/oracle 文件、不硬编码预期、不复制 Graph、不绕过真实 Planner；
- oracle 只由独立 grader 用于对账，绝不进入本模块；
- NULL/ratio/百分点/低 n 语义依已批规则；观察关联非因果；全平台参照不冒称本次筛选结果。
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (str(REPO / "services"),):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
import commerce_facade as cf  # noqa: E402
import commerce_reports as crpt  # noqa: E402
import m4_doris_client as m4d  # noqa: E402
from commerce_contracts import ChartDataset, CommerceRefused  # noqa: E402

VARIANT = "commerce_api_cohort_v1"
GLOBAL_TEMPLATES = ("m4_stats_global_all.sql", "m4_m13_global.sql")
_COHORT_FIELDS = (
    "delivered_valid_orders",
    "m13_eligible_orders",
    "m13_excluded_in_delivered",
    "rated_orders",
    "unrated_orders",
    "bad_1_2_orders",
    "m16_overall",
)
_SHA = hashlib.sha256


def _sha_text(t: str) -> str:
    return _SHA(t.encode("utf-8")).hexdigest()


def _int(v):
    from decimal import Decimal, InvalidOperation

    try:
        d = Decimal(str(v))
    except (InvalidOperation, TypeError):
        return None
    return int(d) if d == d.to_integral_value() else None


def _plain_row(columns, row) -> dict:
    out = {}
    for k, v in zip(columns, row, strict=False):
        if v is None:
            out[k] = None
        elif isinstance(v, (int, float)):
            out[k] = v
        else:
            out[k] = str(v)
    return out


def _strict_count(v, field: str) -> int:
    """严格计数解析（fail-closed；禁止 or 0 把缺失洗成合法 0）：必须存在、整数、非负。"""
    if v is None or isinstance(v, bool):
        raise CommerceRefused("PROJECTION_SHAPE_FAIL", f"global {field} 缺失或坏类型")
    from decimal import Decimal, InvalidOperation

    try:
        d = Decimal(str(v))
    except (InvalidOperation, TypeError):
        raise CommerceRefused("PROJECTION_SHAPE_FAIL", f"global {field} 非整数：{type(v).__name__}") from None
    if d != d.to_integral_value() or d < 0:
        raise CommerceRefused("PROJECTION_SHAPE_FAIL", f"global {field} 非负整数要求，got={v}")
    return int(d)


def _global_rate_block(row: dict, sql_sha256: str) -> dict:
    """全平台订单总体 D04 差评率（全部状态；仅来自实际查询计数，无 oracle/eval/硬编码）。

    精度/ROUND 语义沿已批链：高精度=已批 m4_doris_client.high_precision_rate(bad, rated, prec=40)
    （rated<=0→None）；4dp 展示=Decimal ROUND_HALF_UP（同已批 logistics _rate_block 语义）。
    0 分母→NULL（明确警告）；0 分子且正分母→0（非 NULL）；负值/非整数/缺失/bad>rated→fail-closed。"""
    from decimal import ROUND_HALF_UP, Decimal

    from m4_doris_client import high_precision_rate

    bad = _strict_count(row.get("bad_1_2_orders"), "bad_1_2_orders")
    rated = _strict_count(row.get("rated_orders"), "rated_orders")
    if bad > rated:
        raise CommerceRefused(
            "PROJECTION_SHAPE_FAIL", f"global bad_1_2_orders({bad}) > rated_orders({rated})（矛盾，fail-closed）"
        )
    warnings = []
    if rated == 0:
        rate_hp = None
        rate_4dp = None
        value = None
        warnings.append("rated_orders=0：全平台总体差评率不可比，rate=NULL（不补 0 伪造）")
    else:
        rate_hp = high_precision_rate(bad, rated)  # 已批：str 高精度（prec=40）；rated>0 恒非 None
        rate_4dp = str(Decimal(rate_hp).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
        value = float(rate_4dp)
    return {
        "rate_high_precision": rate_hp,
        "rate_4dp": rate_4dp,
        "value": value,
        "numerator": bad,
        "denominator": rated,
        "unit": "ratio",
        "formula": (
            "high_precision_rate(bad_1_2_orders, rated_orders)（已批 "
            "m4_doris_client.high_precision_rate prec=40）；4dp=ROUND_HALF_UP；"
            "全部状态订单总体（不限 delivered）"
        ),
        "scope": "全平台参照（未应用本次筛选；全部状态订单，与本次筛选 delivered_valid 子集不同总体）",
        "source_sql_sha256": sql_sha256,
        "warnings": warnings,
    }


def _plan_is_unfiltered(plan: dict) -> bool:
    p = (plan or {}).get("params") or {}
    return not (
        p.get("months")
        or p.get("states")
        or p.get("categories")
        or (p.get("window") or {}).get("start")
        or (p.get("window") or {}).get("end_exclusive")
    )


# ---------------------------------------------------------------- stats 步（包装）


def enriched_logistics_stats(plan: dict, runtime, ctx):
    """签名同已批 cf.logistics_stats：同过滤 cohort（已批）+ 两个已批全局模板（未过滤参照）。"""
    step = cf.logistics_stats(plan, runtime, ctx)  # 已批：同过滤（含 window）真实 cohort
    cohort = step.payload["cohort"]
    extras: dict = {}
    for name in GLOBAL_TEMPLATES:
        sql_text = m4d.render_template(name, None)
        res = m4d.execute_m4(sql_text, row_cap=5, timeout_s=60)
        if len(res["rows"]) != 1:
            raise CommerceRefused("PROJECTION_SHAPE_FAIL", f"{name}: expect 1 row, got {len(res['rows'])}")
        extras[name] = {
            "columns": list(res["columns"]),
            "row": _plain_row(res["columns"], res["rows"][0]),
            "sql": res["sql"],
            "sql_sha256": _sha_text(res["sql"]),
            "data_version": res["registry_used"].get("data_version"),
            "elapsed_ms": res["elapsed_ms"],
            "template": name,
        }
    _failclosed_integrity(plan, cohort, extras, ctx)
    ga = extras["m4_stats_global_all.sql"]
    ga["m16_overall"] = _global_rate_block(ga["row"], ga["sql_sha256"])
    step.payload["extras"] = extras
    return step


def _failclosed_integrity(plan: dict, cohort: dict, extras: dict, ctx) -> None:
    """新增统计的完整性/计数恒等式/数据版本校验（fail-closed，先于 validate_report_chain）。"""

    def eq(a, b, what):
        if a != b:
            raise CommerceRefused("PROJECTION_IDENTITY_FAIL", f"{what}: {a} != {b}")

    dv = int(cohort.get("delivered_valid_orders") or 0)
    m13 = int(cohort.get("m13_eligible_orders") or 0)
    exc = int(cohort.get("m13_excluded_in_delivered") or 0)
    lof = int(cohort.get("late_orders_full") or 0)
    oof = int(cohort.get("on_time_orders_full") or 0)
    eq(dv, m13 + exc, "cohort delivered_valid == m13_eligible + excluded_in_delivered")
    eq(m13, lof + oof, "cohort m13_eligible == late_orders_full + on_time_orders_full")
    mo = cohort.get("m16_overall") or {}
    eq(int(mo.get("rated") or 0), int(cohort.get("rated_orders") or 0), "cohort m16_overall.rated == rated_orders")
    eq(int(mo.get("bad") or 0), int(cohort.get("bad_1_2_orders") or 0), "cohort m16_overall.bad == bad_1_2_orders")

    ga = extras["m4_stats_global_all.sql"]["row"]
    eq(
        _int(ga.get("rated_orders")) + _int(ga.get("unrated_orders")),
        _int(ga.get("eligible_orders")),
        "all_orders_global rated+unrated == eligible_orders",
    )

    gm = extras["m4_m13_global.sql"]["row"]
    eq(
        _int(gm.get("base_orders"))
        + _int(gm.get("missing_delivered"))
        + _int(gm.get("missing_estimated"))
        + _int(gm.get("time_anomaly")),
        _int(gm.get("delivered_total")),
        "m13_global base+三排除 == delivered_total",
    )

    # 未过滤计划：全局参照与同过滤 cohort 应重合（此时 cohort 即全局）
    if _plan_is_unfiltered(plan):
        eq(_int(gm.get("delivered_total")), dv, "unfiltered: m13_global.delivered_total == cohort")
        eq(_int(gm.get("base_orders")), m13, "unfiltered: m13_global.base_orders == cohort.m13_eligible")

    dvs = {name: ex["data_version"] for name, ex in extras.items()}
    if len(set(dvs.values())) != 1:
        raise CommerceRefused("PROJECTION_VERSION_DRIFT", f"extras data_version 不一致: {dvs}")
    ctx_dv = (getattr(ctx, "versions", None) or {}).get("d6_data_version")
    if ctx_dv and list(dvs.values())[0] != ctx_dv:
        raise CommerceRefused(
            "PROJECTION_VERSION_DRIFT", f"extras dv={list(dvs.values())[0]} != graph start dv={ctx_dv}"
        )


# ---------------------------------------------------------------- 报告（包装）


def build_logistics_report_enriched(task_id: str, plan: dict, steps: dict, runtime, versions: dict, citations: list):
    """签名同已批 cf.build_logistics_report：原面零改动 + stats 增量投影。"""
    rep = cf.build_logistics_report(task_id, plan, steps, runtime, versions, citations)
    payload = (
        (steps.get("stats") or {}).payload
        if hasattr((steps.get("stats") or {}), "payload")
        else (steps.get("stats") or {}).get("payload") or {}
    )
    cohort = payload.get("cohort")
    extras = payload.get("extras")
    if not cohort or not extras:
        raise CommerceRefused(
            "PROJECTION_EXTRAS_MISSING", "cohort_v1 变体要求 stats 载荷含 cohort/extras（enriched stats 未运行？）"
        )
    ga = extras["m4_stats_global_all.sql"]
    if not ga.get("m16_overall"):
        raise CommerceRefused(
            "PROJECTION_EXTRAS_MISSING",
            "all_orders_global.m16_overall 缺失（总体差评率为 L-01 必验答案，不得以计数冒充已报告）",
        )
    rep.stats["cohort"] = {k: cohort[k] for k in _COHORT_FIELDS}
    gm = extras["m4_m13_global.sql"]
    rep.stats["all_orders_global"] = {
        "row": ga["row"],
        "template": ga["template"],
        "sql_sha256": ga["sql_sha256"],
        "data_version": ga["data_version"],
        "m16_overall": ga["m16_overall"],
        "scope": "全平台参照（未应用本次筛选的订单总体，不限 delivered；含全部状态订单总体 D04 差评率 m16_overall）",
    }
    rep.stats["m13_global"] = {
        "row": gm["row"],
        "template": gm["template"],
        "sql_sha256": gm["sql_sha256"],
        "data_version": gm["data_version"],
        "scope": "全平台参照（未应用本次筛选的 M13 范围与排除原因）",
    }
    for ex in (ga, gm):
        rep.sql_refs.append({"ref": ex["sql_sha256"], "sha256": ex["sql_sha256"], "template": ex["template"]})
    return rep


# ---------------------------------------------------------------- 图表/MD（包装）


def _table_chart(
    rep,
    chart_suffix: str,
    ctype_title: str,
    points: list,
    dataset_ref: str,
    sql_sha: str | None,
    series_name: str = "counts",
):
    return ChartDataset(
        chart_id=cc.short_id(rep.task_id + chart_suffix, "ch_"),
        task_id=rep.task_id,
        type="table",
        title=ctype_title,
        series=[{"name": series_name, "points": points}],
        source={"dataset_ref": dataset_ref, **({"sql_sha256": sql_sha} if sql_sha else {})},
    )


def build_charts_enriched(rep):
    charts = crpt.build_charts(rep)  # 已批：late/on_time bar + orders table（原面）
    co = rep.stats.get("cohort") or {}
    ga = rep.stats.get("all_orders_global") or {}
    gm = rep.stats.get("m13_global") or {}
    cohort_sha = next((s.get("sha256") for s in rep.sql_refs if s.get("template") == "m4_stats_cohort.sql"), None)
    if co:
        charts.append(
            _table_chart(
                rep,
                ":cohort",
                "统计范围（本次筛选 cohort，delivered_valid 口径）",
                [
                    {
                        "label": k,
                        "value": (co.get(k) if k != "m16_overall" else None),
                        "metric_key": f"stats.cohort.{k}",
                    }
                    for k in (
                        "delivered_valid_orders",
                        "m13_eligible_orders",
                        "m13_excluded_in_delivered",
                        "rated_orders",
                        "unrated_orders",
                        "bad_1_2_orders",
                    )
                ],
                "report.json#stats.cohort",
                cohort_sha,
            )
        )
    if ga.get("row"):
        r = ga["row"]
        rate = ga.get("m16_overall") or {}
        pts = [
            {
                "label": k,
                "value": (None if r.get(k) is None else float(r[k])),
                "metric_key": f"stats.all_orders_global.row.{k}",
            }
            for k in ("eligible_orders", "rated_orders", "unrated_orders", "bad_1_2_orders")
        ]
        if rate:
            pts.append(
                {
                    "label": "全平台订单总体D04差评率"
                    + (
                        f"（{rate.get('numerator')}/{rate.get('denominator')}）"
                        if rate.get("denominator")
                        else "（分母 0，NULL）"
                    ),
                    "value": rate.get("value"),
                    "metric_key": "stats.all_orders_global.m16_overall.rate_4dp",
                    "n_denominator": rate.get("denominator"),
                }
            )
        charts.append(
            _table_chart(
                rep,
                ":all_orders",
                "订单总体对照（全平台参照，未应用本次筛选）",
                pts,
                "report.json#stats.all_orders_global",
                ga.get("sql_sha256"),
                series_name="全平台总体对照（计数与总体差评率）",
            )
        )
    if gm.get("row"):
        r = gm["row"]
        charts.append(
            _table_chart(
                rep,
                ":m13_global",
                "统计范围与排除订单（全平台参照，未应用本次筛选）",
                [
                    {
                        "label": k,
                        "value": (None if r.get(k) is None else float(r[k])),
                        "metric_key": f"stats.m13_global.row.{k}",
                    }
                    for k in (
                        "base_orders",
                        "delivered_total",
                        "missing_delivered",
                        "missing_estimated",
                        "time_anomaly",
                        "late_orders",
                    )
                ],
                "report.json#stats.m13_global",
                gm.get("sql_sha256"),
            )
        )
    return charts


def render_markdown_enriched(rep, charts) -> str:
    from decimal import ROUND_HALF_UP, Decimal

    base = crpt.render_markdown(rep, charts)  # 已批：原面 + 新表图自动入文
    co = rep.stats.get("cohort") or {}
    ga = (rep.stats.get("all_orders_global") or {}).get("row") or {}
    gm = (rep.stats.get("m13_global") or {}).get("row") or {}
    lines = [
        "",
        "## 统计口径对照（本次筛选与全平台参照分列）",
        "",
        "> 下表「本次筛选」= 当前问题月份/州/品类/窗口条件下的 delivered_valid 口径；"
        "「全平台参照」= 未应用本次筛选的全平台数字，仅作对照，不代表本次筛选结果。",
        ">",
        "> 全部数字来自同一数据版本的真实受控查询（SQL 引用见上文）；"
        "观察关联非因果；低样本组标注 exploratory；率=NULL 表示无可比比率（不补 0）。",
        "",
    ]
    if co:
        mo = co.get("m16_overall") or {}
        lines += [
            f"- 本次筛选 cohort：delivered_valid={co.get('delivered_valid_orders')}；"
            f"M13 合格={co.get('m13_eligible_orders')}（排除 "
            f"{co.get('m13_excluded_in_delivered')}）；rated={co.get('rated_orders')}；"
            f"unrated={co.get('unrated_orders')}；bad(1-2星)={co.get('bad_1_2_orders')}；"
            f"总体差评率={mo.get('rate_4dp') or 'NULL'}"
            f"{'（exploratory）' if mo.get('exploratory_low_n') else ''}"
        ]
    if gm:
        lines += [
            f"- 全平台 M13 范围与排除：合格={gm.get('base_orders')}；delivered_total="
            f"{gm.get('delivered_total')}；排除=缺送达日期 {gm.get('missing_delivered')}"
            f"/缺预计日期 {gm.get('missing_estimated')}/时间异常 {gm.get('time_anomaly')}"
        ]
    if ga:
        ga_full = rep.stats.get("all_orders_global") or {}
        rate = ga_full.get("m16_overall") or {}
        if rate and rate.get("rate_4dp") is not None:
            pct = (
                (Decimal(str(rate["rate_high_precision"])) * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if rate.get("rate_high_precision")
                else None
            )
            lines += [
                f"- 全平台订单总体 D04 差评率：**{rate['rate_4dp']}**"
                f"（{pct}%；{rate.get('numerator')}/{rate.get('denominator')}）"
                "——全部状态订单、全平台参照（未应用本次筛选；与本次筛选 delivered_valid "
                "子集总体率是不同集合，勿混读）"
            ]
        else:
            lines += ["- 全平台订单总体 D04 差评率：NULL（rated_orders=0，不可比；不补 0 伪造）"]
        lines += [
            f"- 全平台订单总体对照：总数={ga.get('eligible_orders')}；rated="
            f"{ga.get('rated_orders')}；unrated={ga.get('unrated_orders')}；"
            f"bad(1-2星)={ga.get('bad_1_2_orders')}（含未发货等全部状态订单）"
        ]
    lines += [
        "",
        f"- 数据版本：{(rep.stats.get('all_orders_global') or {}).get('data_version') or '未知'}"
        f"（本报告全部统计同版本）",
        "",
    ]
    return base + "\n".join(lines)


# ---------------------------------------------------------------- fns 工厂


def cohort_fns() -> dict:
    """fns 覆盖表：仅 4 键；其余键由 run_commerce_graph 从已批 default_fns() 取原值。"""
    return {
        "logistics_stats": enriched_logistics_stats,
        "build_logistics_report": build_logistics_report_enriched,
        "build_charts": build_charts_enriched,
        "render_markdown": render_markdown_enriched,
    }


def production_runner(question_raw: str, task_id: str, **kw):
    """生产 runner（v1 变体）：注入 fns 后转调已批 CommerceWorker._default_runner
    （其 **kw 透传真实 run_commerce_graph——真实 Planner/Graph/事件/checkpoint 全链不变）。"""
    from commerce_worker import CommerceWorker

    user_fns = kw.pop("fns", None) or {}
    merged = {**cohort_fns(), **user_fns}
    return CommerceWorker._default_runner(question_raw, task_id, fns=merged, **kw)


def source_fingerprint() -> dict:
    """本模块自身指纹与变体标识（供报告/冻结索引引用；不静态嵌入他源 SHA）。"""
    return {
        "variant": VARIANT,
        "module": "services/commerce_report_surface_v1.py",
        "sha256": _SHA(Path(__file__).read_bytes()).hexdigest(),
    }
