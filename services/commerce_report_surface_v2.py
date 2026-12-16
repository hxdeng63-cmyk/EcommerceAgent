# -*- coding: utf-8 -*-
"""commerce 报告面投影扩展 v2（cohort_v2 生产变体；所有权：services/commerce_report_surface_v2.py，新文件）。

授权：docs/implementation/runtime/M5-07_repair_v2_authorization.json（root 版本化整改授权；
SHA=60eacac378d13de7a299a08519bd8817469cb20fb62586f8df28aca4875e1afb）。

与 v1 的关系（v1 bytes 零改动；本模块全部委托已批原函数后做纯增量投影）：
- logistics 链：直接复用已批 commerce_report_surface_v1 的 enriched stats/report/charts/md
  四函数（cohort/all_orders_global/m13_global+实际全平台率的真实 Doris 统计链原样）；
- monthly 链：报告 builder 包装已批 cf.build_monthly_report，为每个有行 exec 的图表 dataset
  在 Report.stats 开放对象追加 chart_display 截断元数据（00 契约 chart/series 均
  additionalProperties:false，故不放 chart/series 上——root BF-02/D6 裁决方案）；
  build_charts 包装已批 crpt.build_charts，仅为真实截断的月度图追加「前N项/共M项」业务标题
  （points/metric_key/dataset_ref/sql_sha256 零改动；数字不动）；render_markdown 走已批原
  monthly 渲染（避免空 cohort 对照节/未知 global 版本尾注）。
- month_pair_compare（root turn2 P1 裁决，M5-07_repair_v2_decisions.json）：stats.category_delta
  真实品类贡献变化块——数据=本报告已批 MonthlyAnalyzer 受控查询的品类月表
  （category/amount/month_total/share；share 分母=视图内 month_total，M11 已批定义），
  公式遵冻结 oracle 已批定义 Δshare_pp=(round4(share_b)−round4(share_a))×100 q0.0001
  （缺月品类 share 按 0；UNKNOWN/未译全保留；全部条目不截断）；溯源=真实共同 dataset_ref
  +两条 SQL sha256 分列；MD 表业务名「品类占比变化 Δshare（贡献占比变化，百分点）」；
  无 oracle/eval 答案注入；数据面不完整则不投影（不代算充数）。
- 元数据一致性 fail-closed：points 数必须 == min(rows_total, TOP_N)，与已批生产截断行为漂移
  即 CommerceRefused（不出假元数据）。

纪律：全部数字来自实时受控 Doris（已批原链）；不读 eval/oracle；不硬编码 case；不复制 Graph；
不绕过真实 Planner（v2 planner 经 commerce_planner_policy_v2 注入）。
"""
from __future__ import annotations

import hashlib
import sys
from decimal import Decimal as _Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (str(REPO / "services"),):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
import commerce_facade as cf  # noqa: E402
import commerce_reports as crpt  # noqa: E402
import commerce_report_surface_v1 as s1  # noqa: E402  已批 v1（bytes 零改动）
from commerce_contracts import CommerceRefused  # noqa: E402

VARIANT = "commerce_api_cohort_v2"
DEFAULT_PORT = 8771
DEFAULT_DATA_DIR = REPO / "output/commerce_cohort_v2/_system"
DEFAULT_OUTPUT_DIR = REPO / "output/commerce_cohort_v2"
# 与已批 commerce_reports.build_charts 生产截断行为同参（rows[:12]）
TOP_N = 12
SHA = hashlib.sha256


def _sha_file(p: Path) -> str:
    return SHA(p.read_bytes()).hexdigest()


def _chart_id_for_exec(task_id: str, exec_index: int) -> str:
    """复算已批 crpt.build_charts 的确定性 chart_id（同 seed 同函数，保证一一对应）。"""
    return cc.short_id(f"{task_id}:ex{exec_index}", "ch_")


def _amount_col(columns: list) -> str | None:
    """复算已批 crpt.build_charts 的金额列判定（同名同序规则；供元数据 value_column）。"""
    for cname in columns or []:
        if str(cname).lower() in ("revenue", "month_total", "amount"):
            return str(cname)
    return None


# ---------------------------------------------------------------- monthly 报告（包装）

def build_monthly_report_display(task_id: str, plan: dict, steps: dict, versions: dict):
    """签名同已批 cf.build_monthly_report（4 参；report_node 调用点同构）：
    原面零改动 + stats.chart_display / stats.category_delta（root turn2 P1 裁决）增量投影。"""
    rep = cf.build_monthly_report(task_id, plan, steps, versions)
    display: dict = {}
    for i, ex in enumerate((rep.stats.get("monthly", {}) or {}).get("executions", [])):
        rows = ex.get("rows") or []
        if not rows:
            continue  # 无行 exec 无图表（已批 build_charts 同规则跳过）
        rows_total = len(rows)
        rows_shown = min(rows_total, TOP_N)
        display[_chart_id_for_exec(rep.task_id, i)] = {
            "top_n": TOP_N,
            "rows_total": rows_total,
            "rows_shown": rows_shown,
            "truncated": bool(rows_total > TOP_N),
            "selection": "source-row-order top-N（SQL 结果原顺序前 N 行，rows[:top_n]）",
            "source_ref": f"report.json#stats.monthly.executions[{i}]",
            "sql_sha256": ex.get("sql_sha256"),
            "value_column": _amount_col(ex.get("columns") or []),
        }
    if display:
        rep.stats["chart_display"] = display
    delta = _build_category_delta(rep, plan)
    if delta is not None:
        rep.stats["category_delta"] = delta
    return rep


# ---------------------------------------------------------- category Δshare（P1, turn2）

_DELTA_Q = _Decimal("0.0001")


def _category_exec_indexes(execs: list) -> list:
    """定位品类月表执行（通用规则：columns 含 category+share+amount+month_total；
    不按 case/问句枚举）。"""
    out = []
    for i, ex in enumerate(execs or []):
        cols = [str(c).lower() for c in (ex.get("columns") or [])]
        if {"category", "share", "amount", "month_total"} <= set(cols):
            out.append(i)
    return out


def _build_category_delta(rep, plan) -> dict | None:
    """month_pair_compare 报告的真实品类贡献变化块（root turn2 P1 裁决；M5-07_repair_v2_decisions）。

    - 数据源=本报告已批 MonthlyAnalyzer 真实受控查询结果（stats.monthly.executions 的
      品类月表：category/translated_flag/amount/month_total/share；share 分母=视图内
      month_total，M11 已批定义；不引入 oracle/eval 答案，不换分母）；
    - 公式遵冻结 oracle（m11_delta_share_pp）已批定义：
      Δshare_pp = (round4(share_b) − round4(share_a)) × 100，quantize 0.0001
      （Decimal 默认 HALF_EVEN；缺月品类 share 按 0；UNKNOWN/未译品类全保留）；
    - 溯源：真实共同 dataset_ref + 两条 SQL sha256 分列（不假指单一来源）；
    - 全部条目入块（不截断）；display 行序=|Δ| 降序、同 Δ 按品类名升序（确定性）。"""
    if (plan or {}).get("intent") != "month_pair_compare":
        return None
    execs = (rep.stats.get("monthly", {}) or {}).get("executions", [])
    idxs = _category_exec_indexes(execs)
    if len(idxs) < 2:
        return None  # 数据面不完整：不投影（不代算充数）
    ia, ib = idxs[0], idxs[1]
    ex_a, ex_b = execs[ia], execs[ib]

    def _rows(ex):
        cols = ex.get("columns") or []
        icat, ishare = cols.index("category"), cols.index("share")
        iamt, itot = cols.index("amount"), cols.index("month_total")
        itr = cols.index("translated_flag") if "translated_flag" in cols else None
        out = {}
        for r in (ex.get("rows") or []):
            entry = {"share": _Decimal(str(r[ishare])),
                      "amount": str(r[iamt]), "month_total": str(r[itot])}
            if itr is not None:
                entry["translated_flag"] = str(r[itr])
            out[str(r[icat])] = entry
        return out

    a, b = _rows(ex_a), _rows(ex_b)
    rows = []
    for c in sorted(set(a) | set(b)):
        ea, eb = a.get(c), b.get(c)
        sa = ea["share"] if ea else _Decimal(0)
        sb = eb["share"] if eb else _Decimal(0)
        delta = ((sb.quantize(_DELTA_Q) - sa.quantize(_DELTA_Q)) * 100).quantize(_DELTA_Q)
        rows.append({"category": c,
                      "share_a_4dp": str(sa.quantize(_DELTA_Q)),
                      "share_b_4dp": str(sb.quantize(_DELTA_Q)),
                      "delta_share_pp": str(delta),
                      "amount_a": ea["amount"] if ea else None,
                      "amount_b": eb["amount"] if eb else None,
                      "month_total_a": (ea or eb)["month_total"],
                      "month_total_b": (eb or ea)["month_total"],
                      "translated_flag": (ea or eb).get("translated_flag")})
    rows.sort(key=lambda r: (-_Decimal(r["delta_share_pp"]).copy_abs(), r["category"]))
    return {"block": "category_delta",
             "months": {"a_exec": ia, "b_exec": ib},
             "source": {"dataset_ref": f"report.json#stats.monthly.executions[{ia}],[{ib}]",
                          "sql_sha256": [ex_a.get("sql_sha256"), ex_b.get("sql_sha256")],
                          "note": "两月品类月表各为独立真实受控查询（SQL sha 分列，不假指单一来源）；"
                                   "share 分母=视图内 month_total（M11 已批定义）"},
             "formula": ("delta_share_pp = (round4(share_b) − round4(share_a)) × 100，"
                          "quantize 0.0001（遵冻结 oracle m11_delta_share_pp 已批定义；"
                          "缺月品类 share 按 0）；单位=百分点（percentage points）"),
             "rows_total": len(rows),
             "rows": rows}


def render_category_delta_md(rep) -> str | None:
    """category_delta → MD 表（格式与冻结判据解析器逐行兼容：### 品类占比变化 Δshare…后
    直接列头行；全部条目；业务名明确「贡献占比变化（Δshare/百分点）」）。"""
    d = (rep.stats or {}).get("category_delta") or {}
    if not d.get("rows"):
        return None
    lines = ["### 品类占比变化 Δshare（贡献占比变化，单位=百分点/percentage points；"
              "由两月受控查询结果计算；公式与来源见同源 JSON stats.category_delta）",
              "| category | Δshare_pp |", "|---|---|"]
    for r in d["rows"]:
        lines.append(f"| {r['category']} | {r['delta_share_pp']} |")
    lines.append("")
    lines.append(f"- 共 {len(d['rows'])} 个品类（全部条目，不截断）；"
                  "公式遵已批 M11 oracle 定义（round4 份额差×100，缺月品类按 0）；"
                  "来源 SQL sha=" + "/".join(str(s)[:16] + "…" for s in d["source"]["sql_sha256"]))
    lines.append("")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- 图表（包装）

def _annotate_monthly_titles(rep, charts: list) -> list:
    """仅对真实截断（rows_total>TOP_N）的月度 bar 图追加「前N项/共M项」标题后缀。

    points/metric_key/dataset_ref/sql_sha256 零改动；一致性 fail-closed：
    - 每个有行 exec 必须有对应 chart_display 元数据（缺失/不一致即拒绝，不出无元数据成功面）；
    - 点数必须 == min(rows_total, TOP_N)（与已批生产截断行为漂移即拒绝）。"""
    display = rep.stats.get("chart_display") or {}
    execs = (rep.stats.get("monthly", {}) or {}).get("executions", [])
    for i, ex in enumerate(execs):
        rows = ex.get("rows") or []
        if not rows:
            continue  # 无行 exec 无图表（已批 build_charts 同规则跳过）
        cid = _chart_id_for_exec(rep.task_id, i)
        meta = display.get(cid)
        if meta is None or meta.get("rows_total") != len(rows):
            raise CommerceRefused(
                "PROJECTION_SHAPE_FAIL",
                f"exec{i} chart_display 元数据缺失或不一致（chart_id={cid}，fail-closed）")
    for ch in charts:
        ref = (ch.source or {}).get("dataset_ref") or ""
        if not ref.startswith("report.json#stats.monthly.executions["):
            continue
        try:
            idx = int(ref.split("[", 1)[1].split("]", 1)[0])
        except (IndexError, ValueError):
            raise CommerceRefused("PROJECTION_SHAPE_FAIL",
                                   f"chart dataset_ref 不可解析: {ref}") from None
        rows_total = len((execs[idx].get("rows") or [])) if idx < len(execs) else -1
        if rows_total <= 0:
            continue
        n_points = len(ch.series[0]["points"]) if ch.series else 0
        expect_points = min(rows_total, TOP_N)
        if n_points != expect_points:
            raise CommerceRefused(
                "PROJECTION_SHAPE_FAIL",
                f"exec{idx} 点数{n_points}!=min(rows_total{rows_total},TOP_N{TOP_N})"
                "（生产截断行为与元数据漂移，fail-closed）")
        meta = display.get(ch.chart_id)
        if meta is None or meta.get("rows_total") != rows_total:
            raise CommerceRefused("PROJECTION_SHAPE_FAIL",
                                   f"exec{idx} chart_display 元数据缺失或不一致（chart_id={ch.chart_id}）")
        if rows_total > TOP_N and "前" not in ch.title:
            suffix = f"（前{TOP_N}项/共{rows_total}项）"
            ch.title = (ch.title + suffix)[:120]  # 00 契约 title maxLength=120
    return charts


def build_charts_v2(rep):
    if rep.chain == "logistics_bad_review":
        return s1.build_charts_enriched(rep)  # 已批 v1：logistics 图表面原样
    charts = s1.build_charts_enriched(rep)  # monthly：== crpt.build_charts（v1 对 monthly 无增项）
    return _annotate_monthly_titles(rep, charts)


# ---------------------------------------------------------------- MD（包装）

def render_markdown_v2(rep, charts) -> str:
    if rep.chain == "logistics_bad_review":
        return s1.render_markdown_enriched(rep, charts)  # 已批 v1：对照节/全平台参照原样
    # monthly：走已批原渲染（标题已带前N/共M；无空 cohort 对照节/未知 global 版本尾注）
    base = crpt.render_markdown(rep, charts)
    delta_md = render_category_delta_md(rep)  # P1（turn2）：真实 Δshare 表（全部条目）
    if delta_md:
        base = base.rstrip("\n") + "\n\n" + delta_md
    return base


# ---------------------------------------------------------------- fns 工厂 / 生产 runner

def cohort_fns_v2() -> dict:
    """fns 覆盖表：5 键；其余键由 run_commerce_graph 从已批 default_fns() 取原值。"""
    return {"logistics_stats": s1.enriched_logistics_stats,
             "build_logistics_report": s1.build_logistics_report_enriched,
             "build_charts": build_charts_v2,
             "render_markdown": render_markdown_v2,
             "build_monthly_report": build_monthly_report_display}


def production_runner_v2(question_raw: str, task_id: str, **kw):
    """生产 runner（v2 变体）：v2 planner（prompt v2 + failclosed 自检）+ fns 注入后转调
    已批 CommerceWorker._default_runner（其 **kw 透传真实 run_commerce_graph——
    真实 Graph/事件/checkpoint 全链不变；provider/model/预算/读超时全部旧默认）。"""
    from commerce_worker import CommerceWorker
    planner = kw.pop("planner", None)
    if planner is None:
        import commerce_knowledge as _ck
        import commerce_planner_policy_v2 as policy
        try:
            knowledge = _ck.CommerceKnowledge()
        except Exception:  # noqa: BLE001 — KB 未就绪同已批语义：记录局限不阻断统计链
            knowledge = None
        planner = policy.build_v2_planner(knowledge=knowledge)
    user_fns = kw.pop("fns", None) or {}
    merged = {**cohort_fns_v2(), **user_fns}
    return CommerceWorker._default_runner(question_raw, task_id, planner=planner,
                                           fns=merged, **kw)


def source_fingerprint() -> dict:
    """本模块自身指纹与变体标识（供报告/冻结索引引用；不静态嵌入他源 SHA）。"""
    return {"variant": VARIANT, "module": "services/commerce_report_surface_v2.py",
             "sha256": _sha_file(Path(__file__)),
             "default_port": DEFAULT_PORT,
             "reused_v1_module": "services/commerce_report_surface_v1.py",
             "reused_v1_sha256": _sha_file(Path(s1.__file__))}
