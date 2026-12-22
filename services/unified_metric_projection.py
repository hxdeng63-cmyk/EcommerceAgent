"""MC-07D 统一指标投影（所有权：services/unified_metric_projection.py；新文件，不改旧 FactRef/guard）。

把 metric_surface_v1 报告中的**每个数字**投影为旧类 unified_fact_guard.FactRef 的真实对象
（不改旧类；source_field 使用新命名空间 `metric_surface_v1.`，由 unified_metric_fact_guard 分流校验）。

- 行事实：rows[i].value；组件事实：rows[i].numerator / rows[i].denominator；M19 coverage 另报：
  coverage.coverage（完整指标）/ coverage.labelled（分子）/ coverage.eligible（分母）；
- 不一律取 rows[0]：逐行逐组件各一份 FactRef；NULL 以字面 "null" 声明（不伪造 0）；
- 数值按后端原精度字符串；period=月行归一 YYYY-MM 或标量窗口 window[start,end)；filters=group/window/params；
- category 携带行身份（M11 category / M18 payment_type / M19 theme），display=raw（比值非百分数）。
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "services") not in sys.path:
    sys.path.insert(0, str(REPO / "services"))

from unified_fact_guard import FactRef, load_report  # noqa: E402 — 旧类只读复用

METRIC_SURFACE_NS = "metric_surface_v1."
METRIC_SURFACE_VERSION = "metric_surface_v1"
METRIC_CHAIN = "metric_registry20"
IDENTITY_COLUMNS = ("category", "payment_type", "theme")
MONTH_KEYS = ("ym", "month_start", "month_key")


def display_value(v) -> str:
    """原精度显示：None→'null'；float→repr；其余 str。不舍入、不×100。"""
    if v is None:
        return "null"
    if isinstance(v, float):
        return repr(v)
    return str(v)


def row_period(row: dict, surface: dict) -> str:
    for k in MONTH_KEYS:
        if isinstance(row.get(k), str) and row[k]:
            return row[k][:7]
    w = surface.get("window") or {}
    return f"window[{w.get('start')},{w.get('end')})"


def row_identity(row: dict) -> str:
    for k in IDENTITY_COLUMNS:
        if row.get(k) is not None:
            return str(row[k])
    return ""


def effective_filters(surface: dict) -> dict:
    w = surface.get("window") or {}
    out = {"group": surface.get("grain"), "window": {"start": w.get("start"), "end": w.get("end")}}
    out.update({k: v for k, v in (surface.get("params") or {}).items()})
    return out


NUMERATOR_FIELDS = ("numerator", "numerator_amount")  # core8/M19 行= numerator；engine M18 share 行= numerator_amount
DENOMINATOR_FIELDS = ("denominator", "denominator_amount")


def _fact(
    surface: dict,
    report_sha: str,
    report_path: str,
    *,
    source_field: str,
    value,
    component: str,
    period: str,
    category: str,
) -> FactRef:
    return FactRef(
        metric_id=surface["metric_id"],
        value=display_value(value),
        unit=surface["unit"],
        period=period,
        filters=effective_filters(surface),
        source_field=source_field,
        child_task_id=str(surface["task_id"]),
        report_sha=report_sha,
        report_path=str(report_path),
        display="raw",
        category=category,
        claim_type="data_fact",
        component=component,
    )


def project_metric_facts_dict(rep: dict, *, report_sha: str, report_path: str | Path = "") -> list[FactRef]:
    """从已装载报告 dict 投影（report_sha 必须由调用方按真实字节计算）。"""
    surface = rep.get("metric_surface") or {}
    if surface.get("version") != METRIC_SURFACE_VERSION or rep.get("chain") != METRIC_CHAIN:
        raise ValueError(f"NOT_METRIC_SURFACE_REPORT: chain={rep.get('chain')} version={surface.get('version')}")
    if not report_sha or len(report_sha) != 64:
        raise ValueError("REPORT_SHA_REQUIRED: 投影必须携带真实 report.json SHA256")
    facts: list[FactRef] = []
    for i, row in enumerate(surface.get("rows") or []):
        period, cat = row_period(row, surface), row_identity(row)
        for vfield in ("value", "ratio"):  # core8/engine 行=value；M19 theme_share 行=ratio（后端原字段）
            if vfield in row:
                facts.append(
                    _fact(
                        surface,
                        report_sha,
                        report_path,
                        source_field=f"{METRIC_SURFACE_NS}rows[{i}].{vfield}",
                        value=row[vfield],
                        component="",
                        period=period,
                        category=cat,
                    )
                )
        for comp, names in (("numerator", NUMERATOR_FIELDS), ("denominator", DENOMINATOR_FIELDS)):
            for name in names:
                if name in row:
                    facts.append(
                        _fact(
                            surface,
                            report_sha,
                            report_path,
                            source_field=f"{METRIC_SURFACE_NS}rows[{i}].{name}",
                            value=row[name],
                            component=comp,
                            period=period,
                            category=cat,
                        )
                    )
    cov = surface.get("coverage")
    if isinstance(cov, dict):  # M19 coverage scalar 另报（不在 rows）
        period = row_period(cov, surface)
        for field, comp in (("coverage", ""), ("labelled", "numerator"), ("eligible", "denominator")):
            if field in cov:
                facts.append(
                    _fact(
                        surface,
                        report_sha,
                        report_path,
                        source_field=f"{METRIC_SURFACE_NS}coverage.{field}",
                        value=cov[field],
                        component=comp,
                        period=period,
                        category="",
                    )
                )
    return facts


def project_metric_facts(report_path: str | Path, *, expect_task_id: str = "", expect_sha: str = "") -> dict:
    """装载真实磁盘报告（旧 load_report：SHA/task 双核）→ 投影。返回 {"report_sha", "task_id", "facts", "n"}。"""
    rep = load_report(report_path, expect_task_id=expect_task_id, expect_sha=expect_sha)
    sha = rep["_sha256"]
    facts = project_metric_facts_dict(rep, report_sha=sha, report_path=report_path)
    return {
        "report_sha": sha,
        "task_id": rep.get("task_id"),
        "metric_surface_version": (rep.get("metric_surface") or {}).get("version"),
        "report_id": (rep.get("metric_surface") or {}).get("report_id"),
        "n": len(facts),
        "facts": [f.as_dict() for f in facts],
        "fact_objects": facts,
    }
