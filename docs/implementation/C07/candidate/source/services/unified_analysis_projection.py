# -*- coding: utf-8 -*-
"""M6-B5（R2 候选，仅本工作目录）：analysis_surface_v1 报告 → 旧 FactRef 真实对象 的窄投影。

模式与已签 services/unified_metric_projection.py 相同：只从 report.json 的结构化字段（analysis_surface.*）取值，
source_field 固定命名空间 ``analysis_surface_v1.``；filters/period/category 由本模块唯一实现（verifier 复用同一函数，
避免两份实现漂移）。不读取模型文本、不按题号写死答案、不触发任何 DB/网络。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

_HERE = Path(__file__).resolve()
for _p in (str(_HERE.parents[1]), str(_HERE.parents[1] / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_fact_guard import FactRef  # noqa: E402  已签 FactRef 真实对象（候选镜像）

ANALYSIS_NS = "analysis_surface_v1."
ANALYSIS_CHAIN = "analysis_surface_v1"
ANALYSIS_VERSION = "analysis_surface_v1"        # env.contract（analysis_surface.CONTRACT）
REPORTABLE = ("ok", "empty_population", "baseline_unavailable")
MAX_FACTS_PER_ENTRY = 2000
ANOMALY_UNITS = {"delivered_orders": "count", "delivered_amount": "BRL", "avg_item_price": "BRL",
                 "late_rate": "ratio", "bad_review_rate": "ratio"}
ABC_TOOLS = ("abc_product", "abc_category", "abc_seller")
ANY_ABC = "abc_*"

# 目录：metric_id → {tool, unit("auto"=由 locator 中的 anomaly 指标决定), label, pat(对 analysis_surface 内路径 fullmatch)}
CATALOG = {
    "rfm_population_count": {"tool": "rfm_segment", "unit": "count", "label": "RFM 客户数（rfm_segment）", "pat": r"populations\.population_count"},
    "rfm_n_orders_with_items_window": {"tool": "rfm_segment", "unit": "count", "label": "RFM 窗口内含明细已送达订单数（rfm_segment）", "pat": r"populations\.n_orders_with_items_window"},
    "rfm_amount_window": {"tool": "rfm_segment", "unit": "BRL", "label": "RFM 窗口内已送达金额（rfm_segment）", "pat": r"amounts\.amount_window"},
    "rfm_tier_count": {"tool": "rfm_segment", "unit": "count", "label": "RFM 分层客户数", "pat": r"tier_counts\.(R|F|M)\.(1|2|3)"},
    "abc_n_keys": {"tool": ANY_ABC, "unit": "count", "label": "ABC 分级键数", "pat": r"populations\.n_keys"},
    "abc_amount_total": {"tool": ANY_ABC, "unit": "BRL", "label": "ABC 分级金额合计（已知键）", "pat": r"amounts\.total"},
    "abc_amount_window_control": {"tool": ANY_ABC, "unit": "BRL", "label": "ABC 窗口金额对照（amount_window_control）", "pat": r"amounts\.amount_window_control"},
    "abc_tier_count": {"tool": ANY_ABC, "unit": "count", "label": "ABC 分级键数", "pat": r"tier_counts\.(A|B|C)"},
    "abc_tier_sum": {"tool": ANY_ABC, "unit": "BRL", "label": "ABC 分级金额", "pat": r"tier_sums\.(A|B|C)"},
    "abc_tier_share": {"tool": ANY_ABC, "unit": "share", "label": "ABC 分级金额占比", "pat": r"tier_shares\.(A|B|C)"},
    "cohort_cohort_size": {"tool": "customer_cohort_retention", "unit": "count", "label": "同期群客户数（customer_cohort_retention）", "pat": r"rows\[(\d+)\]\.cohort_size"},
    "cohort_ratio_monthly_active": {"tool": "customer_cohort_retention", "unit": "ratio", "label": "同期群月活跃率（右删失）", "pat": r"rows\[(\d+)\]\.cells\[(\d+)\]\.ratio_monthly_active"},
    "cohort_ratio_cumulative_repeat": {"tool": "customer_cohort_retention", "unit": "ratio", "label": "同期群累计复购率（右删失）", "pat": r"rows\[(\d+)\]\.cells\[(\d+)\]\.ratio_cumulative_repeat"},
    "logistics_numerator": {"tool": "logistics_compare", "unit": "count", "label": "物流对比差评订单数（分子）", "pat": r"groups\.(on_time|late)\.numerator"},
    "logistics_denominator": {"tool": "logistics_compare", "unit": "count", "label": "物流对比有评分订单数（分母）", "pat": r"groups\.(on_time|late)\.denominator"},
    "logistics_rate": {"tool": "logistics_compare", "unit": "ratio", "label": "物流对比差评率", "pat": r"groups\.(on_time|late)\.rate"},
    "logistics_wilson_lo": {"tool": "logistics_compare", "unit": "ratio", "label": "物流对比差评率 Wilson95 下界", "pat": r"groups\.(on_time|late)\.wilson_lo"},
    "logistics_wilson_hi": {"tool": "logistics_compare", "unit": "ratio", "label": "物流对比差评率 Wilson95 上界", "pat": r"groups\.(on_time|late)\.wilson_hi"},
    "logistics_bad_rate_difference_pp": {"tool": "logistics_compare", "unit": "pp", "label": "物流对比组间差评率差（late−on_time，百分点）", "pat": r"bad_rate_difference_pp"},
    "anomaly_target": {"tool": "anomaly_scan", "unit": "auto", "label": "异常扫描目标月指标值", "pat": r"metrics\.([a-z_]+)\.target"},
    "anomaly_median": {"tool": "anomaly_scan", "unit": "auto", "label": "异常扫描基线中位数", "pat": r"metrics\.([a-z_]+)\.median"},
    "anomaly_lower": {"tool": "anomaly_scan", "unit": "auto", "label": "异常扫描判定下界", "pat": r"metrics\.([a-z_]+)\.lower"},
    "anomaly_upper": {"tool": "anomaly_scan", "unit": "auto", "label": "异常扫描判定上界", "pat": r"metrics\.([a-z_]+)\.upper"},
    "anomaly_target_delivered_orders": {"tool": "anomaly_scan", "unit": "count", "label": "异常扫描目标月已送达订单数（样本量）", "pat": r"populations\.target_delivered_orders"},
    "anomaly_baseline_n_valid": {"tool": "anomaly_scan", "unit": "count", "label": "异常扫描基线有效月数", "pat": r"metrics\.([a-z_]+)\.baseline_n_valid"},
    "sales_amount_a": {"tool": "sales_decomp", "unit": "BRL", "label": "销售分解 A 期金额（sales_decomp）", "pat": r"amounts\.amount_a"},
    "sales_amount_b": {"tool": "sales_decomp", "unit": "BRL", "label": "销售分解 B 期金额（sales_decomp）", "pat": r"amounts\.amount_b"},
    "sales_amount_delta": {"tool": "sales_decomp", "unit": "BRL", "label": "销售分解金额变化（B−A）", "pat": r"amounts\.delta"},
    "sales_volume_effect_total": {"tool": "sales_decomp", "unit": "BRL", "label": "销售分解总量效应", "pat": r"decomposition\.volume_effect_total"},
    "sales_price_effect_total": {"tool": "sales_decomp", "unit": "BRL", "label": "销售分解价格效应", "pat": r"decomposition\.price_effect_total"},
    "sales_residual_total": {"tool": "sales_decomp", "unit": "BRL", "label": "销售分解残差", "pat": r"decomposition\.residual_total"},
    "sales_new_category_effect_total": {"tool": "sales_decomp", "unit": "BRL", "label": "销售分解新增品类效应", "pat": r"decomposition\.new_category_effect_total"},
    "sales_lost_category_effect_total": {"tool": "sales_decomp", "unit": "BRL", "label": "销售分解流失品类效应", "pat": r"decomposition\.lost_category_effect_total"},
    "sales_orders_a": {"tool": "sales_decomp", "unit": "count", "label": "销售分解 A 期订单数", "pat": r"populations\.orders_a"},
    "sales_orders_b": {"tool": "sales_decomp", "unit": "count", "label": "销售分解 B 期订单数", "pat": r"populations\.orders_b"},
}
_UNIT_LABEL = {"count": "单", "BRL": "BRL", "ratio": "", "share": "", "pp": "个百分点"}


def _tool_ok(spec_tool: str, tool) -> bool:
    if spec_tool == ANY_ABC:
        return tool in ABC_TOOLS
    return spec_tool == tool


def is_analysis_report(rep: dict) -> bool:
    env = (rep or {}).get("analysis_surface") or {}
    return isinstance(rep, dict) and rep.get("chain") == ANALYSIS_CHAIN and env.get("contract") == ANALYSIS_VERSION


def display_value(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float):
        return repr(v)
    return str(v)


# ---- 路径解析（source_field 去掉命名空间后的 analysis_surface 内路径：a.b[3].c） ----
_TOK = re.compile(r"([A-Za-z_][A-Za-z0-9_]*|\d+)|\[(\d+)\]")


def resolve(env: dict, path: str):
    """按 `key` / `[i]` 词法逐级取值；任一级缺失 → KeyError。
    键段允许纯数字（tier_counts.R.1：已签 run_tool 的 Counter 键经 _jsonable 后为 "1"，内存态可能为 int 1）。"""
    pos, node = 0, env
    while pos < len(path):
        m = _TOK.match(path, pos)
        if not m:
            raise KeyError(f"BAD_LOCATOR:{path[pos:pos+12]}")
        if m.group(1) is not None:
            key = m.group(1)
            if isinstance(node, dict) and key in node:
                node = node[key]
            elif isinstance(node, dict) and key.isdigit() and int(key) in node:
                node = node[int(key)]
            else:
                raise KeyError(f"LOCATOR_MISSING:{key}")
        else:
            i = int(m.group(2))
            if not isinstance(node, list) or i >= len(node):
                raise KeyError(f"LOCATOR_INDEX_MISSING:[{i}]")
            node = node[i]
        pos = m.end()
        if pos < len(path) and path[pos] == ".":
            pos += 1
    return node


def _enumerate_paths(env: dict, pattern: str, root_keys: list[str]) -> list[str]:
    """在 env 的指定顶层键下枚举与 pattern fullmatch 的路径（广度优先；受 MAX_FACTS_PER_ENTRY 限制）。"""
    rx = re.compile(pattern)
    out: list[str] = []

    def walk(node, prefix: str):
        if len(out) >= MAX_FACTS_PER_ENTRY:
            return
        if isinstance(node, dict):
            for k, v in node.items():
                p = f"{prefix}.{k}" if prefix else str(k)
                if rx.fullmatch(p):
                    out.append(p)
                else:
                    walk(v, p)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                p = f"{prefix}[{i}]"
                if rx.fullmatch(p):
                    out.append(p)
                else:
                    walk(v, p)

    for key in root_keys:
        if key in env:
            if rx.fullmatch(key):
                out.append(key)
            else:
                walk(env[key], key)
    return out


def _roots(pattern: str) -> list[str]:
    m = re.match(r"([A-Za-z_][A-Za-z0-9_]*)", pattern)
    return [m.group(1)] if m else []


def _groups_of(pattern: str, path: str) -> list[str]:
    m = re.compile(pattern).fullmatch(path)
    return list(m.groups()) if m else []


def _cohort_cell_of(path: str) -> list[str]:
    """rows[i].cells[j].ratio_* → [i, j]（两种活动口径同一行域）。"""
    return _groups_of(CATALOG["cohort_ratio_monthly_active"]["pat"], path) or \
        _groups_of(CATALOG["cohort_ratio_cumulative_repeat"]["pat"], path)


def _cohort_k(env: dict, g: list[str]) -> int:
    """相对月 k：取 cell 自带的 k（0=同期群当月），缺失时退回单元下标 j。"""
    try:
        k = resolve(env, f"rows[{g[0]}].cells[{g[1]}].k")
        return int(k) if k is not None else int(g[1])
    except (KeyError, TypeError, ValueError):
        return int(g[1])


_LOGISTICS_GROUP_RE = re.compile(r"groups\.(on_time|late)\.")
_ANOMALY_METRIC_RE = re.compile(r"metrics\.([a-z_]+)\.")


def _logistics_group_of(path: str) -> str:
    m = _LOGISTICS_GROUP_RE.match(path)
    return m.group(1) if m else ""


def _anomaly_metric_of(path: str) -> str:
    m = _ANOMALY_METRIC_RE.match(path)
    return m.group(1) if m else ""


# ---- period / filters / category（唯一实现；verifier 复用） ----
def fact_period(env: dict) -> str:
    w = env.get("window") or {}
    tool = env.get("tool")
    a = w.get("end_exclusive") or env.get("as_of")
    if tool in ("rfm_segment", "abc_product", "abc_category", "abc_seller", "logistics_compare"):
        return f"window[{w.get('requested_start')},{a})"
    if tool == "customer_cohort_retention":
        return f"cohort[{w.get('cohort_start')},{w.get('cohort_end')})@as_of[{a})"
    if tool == "anomaly_scan":
        return f"window[{w.get('requested_start')},{a})@{w.get('target_month')}"
    if tool == "sales_decomp":
        pa, pb = w.get("period_a") or {}, w.get("period_b") or {}
        return f"A[{pa.get('start')},{pa.get('end_exclusive')})|B[{pb.get('start')},{pb.get('end_exclusive')})@as_of[{a})"
    return f"window[{w.get('requested_start')},{a})"


def _exploratory(env: dict, path: str = "") -> bool:
    tool = env.get("tool")
    if tool == "logistics_compare":
        return bool((env.get("low_n_rule") or {}).get("exploratory"))
    if tool == "anomaly_scan":
        if (env.get("low_sample") or {}).get("flag"):
            return True
        g = _groups_of(CATALOG["anomaly_target"]["pat"], path) if path else []
        if g:
            d = (env.get("metrics") or {}).get(g[0]) or {}
            return d.get("anomaly") is None
        return env.get("status") == "baseline_unavailable"
    return env.get("status") != "ok"


def fact_filters(env: dict, path: str) -> dict:
    """FactRef.filters：工具/参数/窗口/可判定性 + 行域键（group/cohort_month/k/tier/dim/metric）。与 verifier 共用。"""
    f = {"tool": env.get("tool"), "params": dict(env.get("params") or {}), "window": dict(env.get("window") or {}),
         "exploratory": _exploratory(env, path)}
    tool = env.get("tool")
    if tool == "customer_cohort_retention":
        f["activity"] = (env.get("params") or {}).get("activity")
    if tool in ABC_TOOLS:
        f["unknown_key_policy"] = (env.get("params") or {}).get("unknown_key_policy")
    if tool == "logistics_compare":
        f["low_n"] = (env.get("params") or {}).get("low_n")
    if tool == "anomaly_scan":
        f["k"] = (env.get("params") or {}).get("k")
        f["baseline_months"] = (env.get("baseline") or {}).get("used")
    g = _groups_of(CATALOG["rfm_tier_count"]["pat"], path)
    if g:
        f["dim"], f["tier"] = g[0], g[1]
    g = _groups_of(CATALOG["abc_tier_count"]["pat"], path)
    if g:
        f["tier"] = g[0]
    g = _logistics_group_of(path)
    if g:
        f["group"] = g
        if not path.endswith((".numerator", ".denominator")):
            # 比率/区间行携带真实分母（rated_orders）与样本量，供交付行显示“分母：N 单”
            grp = (env.get("groups") or {}).get(g) or {}
            f["denominator"] = grp.get("denominator")
            f["orders_total"] = grp.get("orders_total")
    g = _groups_of(CATALOG["cohort_cohort_size"]["pat"], path)
    if g:
        f["cohort_row"] = int(g[0])
    g = _cohort_cell_of(path)
    if g:
        f["cohort_row"], f["k"] = int(g[0]), _cohort_k(env, g)
        try:
            f["denominator"] = resolve(env, f"rows[{g[0]}].cohort_size")
        except KeyError:
            f["denominator"] = None
    g = _anomaly_metric_of(path)
    if g:
        f["metric"] = g
    return f


def fact_category(env: dict, path: str) -> str:
    tool = env.get("tool")
    g = _groups_of(CATALOG["rfm_tier_count"]["pat"], path)
    if g:
        return f"{g[0]}{g[1]}"
    g = _groups_of(CATALOG["abc_tier_count"]["pat"], path)
    if g:
        return g[0]
    g = _logistics_group_of(path)
    if g:
        return g
    g = _groups_of(CATALOG["cohort_cohort_size"]["pat"], path) or _cohort_cell_of(path)
    if g:
        try:
            return str((resolve(env, f"rows[{g[0]}].cohort_month")))
        except KeyError:
            return ""
    g = _anomaly_metric_of(path)
    if g:
        return g
    return ""


def unit_of(spec: dict, env: dict, path: str) -> str:
    if spec["unit"] != "auto":
        return spec["unit"]
    g = _groups_of(spec["pat"], path)
    m = g[0] if g else ""
    u = ANOMALY_UNITS.get(m)
    if u is None:
        raise ValueError(f"ANOMALY_METRIC_UNKNOWN:{m}")
    return u


def project_analysis_facts_dict(rep: dict, *, report_sha: str, report_path: str = "") -> list:
    if not is_analysis_report(rep):
        raise ValueError("NOT_ANALYSIS_SURFACE_REPORT")
    if not (isinstance(report_sha, str) and re.fullmatch(r"[0-9a-f]{64}", report_sha)):
        raise ValueError("REPORT_SHA_REQUIRED")
    env = rep["analysis_surface"]
    if env.get("status") not in REPORTABLE or env.get("refusal"):
        return []                                  # 不可报告状态：零事实（不发布数字）
    task_id = str(rep.get("task_id") or "")
    facts: list = []
    for mid, spec in CATALOG.items():
        if not _tool_ok(spec["tool"], env.get("tool")):
            continue
        for path in _enumerate_paths(env, spec["pat"], _roots(spec["pat"])):
            try:
                located = resolve(env, path)
            except KeyError:
                continue
            if located is None or isinstance(located, (dict, list, bool)):
                continue                                  # 空值/容器/布尔不作数字事实发布（null 不是数）
            facts.append(FactRef(metric_id=mid, value=display_value(located), unit=unit_of(spec, env, path),
                                 period=fact_period(env), filters=fact_filters(env, path),
                                 source_field=ANALYSIS_NS + path, child_task_id=task_id, report_sha=report_sha,
                                 report_path=report_path, display="raw", category=fact_category(env, path),
                                 claim_type="data_fact", component=""))
    return facts


def project_analysis_facts(report_path, *, expect_task_id: str = "", expect_sha: str = "") -> dict:
    from unified_fact_guard import load_report
    rep = load_report(report_path, expect_task_id=expect_task_id, expect_sha=expect_sha)
    sha = rep.get("_sha256") or expect_sha
    facts = project_analysis_facts_dict(rep, report_sha=sha, report_path=str(report_path))
    return {"report_sha": sha, "task_id": str(rep.get("task_id") or ""), "analysis_surface_version": ANALYSIS_VERSION,
            "report_id": rep.get("report_id") or f"{rep.get('task_id')}:{sha[:12]}", "n": len(facts), "facts": [f.as_dict() for f in facts],
            "fact_objects": facts, "tool": (rep.get("analysis_surface") or {}).get("tool"),
            "tool_status": (rep.get("analysis_surface") or {}).get("status")}


__all__ = ["ANALYSIS_CHAIN", "ANALYSIS_NS", "ANALYSIS_VERSION", "CATALOG", "REPORTABLE", "display_value", "fact_category",
           "fact_filters", "fact_period", "is_analysis_report", "project_analysis_facts", "project_analysis_facts_dict", "resolve", "unit_of"]
