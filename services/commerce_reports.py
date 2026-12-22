"""M5-02 报告/图表数据（数字只来自已核数据集；PT 原文不假译；单位明确）。"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "services"))

from commerce_contracts import ChartDataset, Report, short_id  # noqa: E402


def _chart(
    chart_id: str, task_id: str, ctype: str, title: str, series: list[dict], dataset_ref: str, sql_sha: str | None
) -> ChartDataset:
    return ChartDataset(
        chart_id=chart_id,
        task_id=task_id,
        type=ctype,
        title=title,
        series=series,
        source={"dataset_ref": dataset_ref, "sql_sha256": sql_sha} if sql_sha else {"dataset_ref": dataset_ref},
    )


def build_charts(report: Report) -> list[ChartDataset]:
    """图表数据集：只消费 report.stats 同一已核数字源（bar/line/table）。"""
    out: list[ChartDataset] = []
    if report.chain == "logistics_bad_review":
        late = report.stats.get("late", {}).get("bad_review_rate_m16_d04", {}) or {}
        on = report.stats.get("on_time", {}).get("bad_review_rate_m16_d04", {}) or {}
        if late.get("value") is not None and on.get("value") is not None:
            out.append(
                _chart(
                    short_id(report.task_id + ":rate", "ch_"),
                    report.task_id,
                    "bar",
                    "M16 差评率（D04 订单口径，ratio）",
                    [
                        {
                            "name": "bad_review_rate_m16_d04",
                            "points": [
                                {
                                    "label": "late",
                                    "value": late.get("value"),
                                    "metric_key": "bad_review_rate_m16_d04",
                                    "n_denominator": late.get("denominator"),
                                    "exploratory": bool(late.get("exploratory")),
                                },
                                {
                                    "label": "on_time",
                                    "value": on.get("value"),
                                    "metric_key": "bad_review_rate_m16_d04",
                                    "n_denominator": on.get("denominator"),
                                    "exploratory": bool(on.get("exploratory")),
                                },
                            ],
                        }
                    ],
                    "report.json#stats",
                    None,
                )
            )
        orders = report.stats.get("orders", {}) or {}
        pts = []
        for g in ("late", "on_time"):
            key = f"{g}_orders_full"
            if key in orders:
                pts.append(
                    {
                        "label": g,
                        "value": orders[key]["value"],
                        "metric_key": key,
                        "n_denominator": None,
                        "exploratory": False,
                    }
                )
        if pts:
            out.append(
                _chart(
                    short_id(report.task_id + ":orders", "ch_"),
                    report.task_id,
                    "table",
                    "订单数（count，delivered_valid cohort）",
                    [{"name": "orders_full", "points": pts}],
                    "report.json#stats.orders",
                    None,
                )
            )
    else:
        for i, ex in enumerate((report.stats.get("monthly", {}) or {}).get("executions", [])):
            cols = ex.get("columns") or []
            rows = ex.get("rows") or []
            if not rows:
                continue
            points = []
            for r in rows[:12]:
                label = " | ".join(str(v)[:18] for v in (r[:3] if isinstance(r, list) else [r]))
                value = None
                for j, cname in enumerate(cols):
                    if str(cname).lower() in ("revenue", "month_total", "amount"):
                        try:
                            value = float(r[j])
                        except Exception:  # noqa: BLE001
                            value = None
                        break
                points.append(
                    {
                        "label": label,
                        "value": value,
                        "metric_key": str(cols[0]) if cols else "row",
                        "n_denominator": None,
                        "exploratory": False,
                    }
                )
            out.append(
                _chart(
                    short_id(f"{report.task_id}:ex{i}", "ch_"),
                    report.task_id,
                    "bar",
                    f"查询{i + 1}（金额 BRL/数值，见 SQL 引用）",
                    [{"name": str(cols[:3]), "points": points}],
                    f"report.json#stats.monthly.executions[{i}]",
                    ex.get("sql_sha256"),
                )
            )
    return out


def render_markdown(report: Report, charts: list[ChartDataset]) -> str:
    """MD 机械渲染（同源 JSON；PT 原文原样；单位/分母/版本/覆盖/局限齐备）。"""
    lines = [
        f"# 商务分析报告（task_id={report.task_id}，chain={report.chain}）",
        "",
        f"- generated_at_utc={report.generated_at_utc}；status=**{report.status}**",
        f"- 版本：{json.dumps(report.data_versions, ensure_ascii=False)}",
        "",
    ]
    if report.chain == "logistics_bad_review":
        late = report.stats["late"]["bad_review_rate_m16_d04"]
        on = report.stats["on_time"]["bad_review_rate_m16_d04"]
        delta = report.stats["delta"]["percentage_points_late_minus_on_time"]["value"]
        lines += [
            "## 统计（全量 delivered_valid cohort；订单级 D04 代表评分）",
            "",
            f"- late：rate={late.get('rate_4dp')}（{late.get('numerator')}/{late.get('denominator')}，"
            f"unrated={late.get('unrated')}{'，exploratory' if late.get('exploratory') else ''}）",
            f"- on_time：rate={on.get('rate_4dp')}（{on.get('numerator')}/{on.get('denominator')}，"
            f"unrated={on.get('unrated')}{'，exploratory' if on.get('exploratory') else ''}）",
            f"- 差（百分点）= **{delta}**（观察关联非因果）",
            "",
            "## 覆盖（评论证据面）",
            "",
        ]
        cov = report.evidence.get("coverage", {}) or {}
        lines += [
            f"- 全量候选（含空正文）={cov.get('candidates_total_incl_empty_text')}；"
            f"已索引={cov.get('indexed_candidates')}；"
            f"覆盖率={cov.get('coverage_ratio_raw')}；"
            f"已加载非空={cov.get('loaded_sanitized_nonempty')}（全量原文非空未投影）",
            "",
            "## 评论证据（PT 原文；不假译）",
            "",
        ]
        cits = report.evidence.get("review_citations", []) or []
        if cits:
            lines += [
                "| review_key | order_id | doc_id | chunk_id | sim | content_sha(16) | PT 原文（头160字符） |",
                "|---|---|---|---|---|---|---|",
            ]
            for c in cits[:6]:
                sim = round(c["similarity"], 4) if c.get("similarity") is not None else "—"
                lines.append(
                    f"| {c['review_key']} | {c['order_id'][:12]}… | {c['doc_id'][:12]}… | "
                    f"{c['chunk_id']} | {sim} | {c['content_sha256'][:16]} | "
                    f"{c['text_pt'][:160].replace(chr(10), ' ')} |"
                )
            lines.append(f"- 共 {len(cits)} 条（全部逐条六重审计通过；完整清单见同源 JSON）")
        else:
            lines.append("- 无评论证据返回（不标完整已核）")
        lines += ["", "## 图表数据（同源数字）", ""]
        for ch in charts:
            pts = ch.series[0]["points"] if ch.series else []
            lines.append(f"- {ch.type}：《{ch.title}》 " + "；".join(f"{p['label']}={p['value']}" for p in pts))
    else:
        lines += ["## 月度受控执行（D07 catalog 键；金额 BRL/数量 count/比例 ratio）", ""]
        for ex in report.stats["monthly"]["executions"]:
            lines.append(f"- sql_sha256={ex['sql_sha256'][:16]}… 列={ex['columns']} 行数={len(ex['rows'])}")
            for r in ex["rows"][:6]:
                lines.append(f"  - {json.dumps(r, ensure_ascii=False, default=str)[:160]}")
            if len(ex["rows"]) > 6:
                lines.append(f"  - …共 {len(ex['rows'])} 行（完整见同源 JSON）")
        lines.append(
            f"- metrics_used={report.stats['monthly']['metrics_used']}；"
            f"fixed_params={json.dumps(report.stats['monthly']['fixed_params'], ensure_ascii=False)}"
        )
        lines += ["", "## 图表数据（同源数字）", ""]
        for ch in charts:
            pts = ch.series[0]["points"] if ch.series else []
            lines.append(f"- {ch.type}：《{ch.title}》 " + "；".join(f"{p['label']}={p['value']}" for p in pts[:8]))
    lines += ["", "## SQL/版本/局限", ""]
    for s in report.sql_refs:
        lines.append(f"- SQL sha={str(s.get('sha256'))[:16]}…（ref={str(s.get('ref'))[:60]}…）")
    lines += [f"- {x}" for x in report.limitations]
    lines.append("")
    return "\n".join(lines)


import json  # noqa: E402
