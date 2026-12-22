"""MC-07D 指标图（所有权：agent/commerce/metric_graph.py；新文件，不改旧 graph/nodes）。

真实可达链：START → planner（复用旧 planner_node；注入 MetricPlannerRouter）─(ready)→ sql → analysis
→ validate → report → END；clarify/unsupported/failed → END。StateGraph 真实 compile(checkpointer)，
经旧 run_commerce_graph(app=本编译图, planner=新路由, fns=受控装配) 运行：runtime/checkpointer/
thread_id/observer/cancel_check/out_dir/task_id 与 record/artifact 协议逐透传（旧入口零改动）。

- sql 节点：commerce_metric_bridge.execute_metric_plan（MC-07C adoption 字节绑定先于连接 → 已签 query20）；
- analysis：构造 metric_surface_v1（原 query20 envelope/来源/plan/window/group/params/rows 全保留；
  M19 coverage 另在 coverage 键；M10 可比态/月基期；M11 类目/分母；M18 支付类型；M19 theme/source）；
- validate：绑定字节漂移/快照一致/plan↔envelope/provenance 守恒/M19 source/binding/M10 policy 复核；
- report：commerce_m5/report_chart@1 形状 + metric_surface；rows 原精度、NULL→null 字面、ratio 非百分数。
注意：本文件不用 `from __future__ import annotations`（LangGraph 1.0.9 config 参数需原始标注）。
"""

import hashlib
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_contracts as cc  # noqa: E402
import commerce_metric_bridge as bridge  # noqa: E402
from commerce_facade import CommerceCancelled  # noqa: E402
from langchain_core.runnables import RunnableConfig  # noqa: E402  config 注入要求此标注
from langgraph.graph import END, START, StateGraph  # noqa: E402

from agent.commerce.graph import route_planner, run_commerce_graph  # noqa: E402 — 已签公开入口（只读复用）
from agent.commerce.graph_state import CommerceGraphState  # noqa: E402
from agent.commerce.metric_contracts import CHAIN  # noqa: E402
from agent.commerce.nodes import _cfgres, _fns, _safe_error, planner_node, validate_report_chain  # noqa: E402

METRIC_SURFACE_VERSION = "metric_surface_v1"
M19_POLICY = "m19 rules_v2 machine complaint signal (not human gold); coverage reported separately"
M10_POLICY = "comparability-policy-v2-conservative-tail"
CHART_ROWS_CAP = 50


class MetricGraphState(CommerceGraphState, total=False):
    """旧状态超集：新增 metric_envelope（query20 原信封）与 metric_surface（报告面）。"""

    metric_envelope: dict
    metric_surface: dict


class MetricChainRuntime:
    """新链 runtime：无 KB（kb_state=None → 旧 planner_node 如实记局限）；versions() 带绑定身份。"""

    def __init__(self, binding: dict | None = None):
        self.binding = binding or bridge.verify_live_binding()
        self.kb_state = None
        self.retriever = None

    def versions(self) -> dict:
        b = self.binding
        return {
            "kb_version": None,
            "corpus_version": None,
            "index_version": None,
            "d6_data_version": b["parent"]["data_version"],
            "parent_physical_db": b["parent"]["db"],
            "parent_manifest_sha256": b["parent"]["manifest_sha256"],
            "registry_version": b["registry_version"],
            "registry_sha256": b["registry_sha256"],
            "mc07c_adoption_sha256": b["adoption"]["sha256"],
            "backends_sha256": {k: v["sha256"] for k, v in b["backends"].items()},
        }

    def identity(self) -> dict:
        return {"runtime": "metric_chain_runtime_v1", "binding": self.binding["surface"]}


# ---------------------------------------------------------------------------
# 节点 2：SQL（绑定先于连接；已签 query20 facade；工厂逐调用透传）
# ---------------------------------------------------------------------------
def metric_sql_node(state: dict, *, config: RunnableConfig | None = None) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    plan = state["plan"]
    ctx.checkpoint("sql")
    t0 = time.perf_counter()
    ctx.emit("sql", "node_start", {"chain": plan.get("chain"), "metric_code": plan.get("metric_code")})
    try:
        factory = _fns(config).get("metric_connection_factory") or bridge.default_connection_factory()
        env = bridge.execute_metric_plan(plan, connection_factory=factory)
        elapsed = (time.perf_counter() - t0) * 1000
        raw = env["raw_backend_result"]
        step = cc.StepResult(
            step="sql",
            ok=True,
            elapsed_ms=elapsed,
            payload={
                "metric_code": env["metric_code"],
                "backend": env["backend"],
                "sql_sha256": raw["provenance"]["sql_sha256"],
                "row_count": env["row_count"],
                "grain": env["grain"],
                "registry_sha256": env["registry_sha256"],
                "binding_surface": env["binding"]["surface"],
            },
        )
        ctx.emit(
            "sql",
            "sql_ok",
            {"metric_code": env["metric_code"], "row_count": env["row_count"], "backend": env["backend"]},
        )
        steps = dict(state.get("steps") or {})
        steps["sql"] = step.to_dict()
        return {"steps": steps, "metric_envelope": env}
    except CommerceCancelled:
        raise
    except bridge.MetricBridgeRefused as e:
        ctx.emit("sql", "sql_fail", {"code": e.code[:40]})
        return {"error": _safe_error(e.code, "sql", e.detail)}
    except Exception as e:  # noqa: BLE001 — fail-closed（安全类型/状态）
        ctx.emit("sql", "sql_fail", {"code": type(e).__name__[:40]})
        return {"error": _safe_error(getattr(e, "code", None) or type(e).__name__, "sql", str(e))}


# ---------------------------------------------------------------------------
# 节点 3：Analysis（metric_surface_v1；不重查；不伪造统一 value）
# ---------------------------------------------------------------------------
def _canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def build_metric_surface(task_id: str, plan: dict, env: dict, versions: dict) -> dict:
    raw = env["raw_backend_result"]
    prov = raw.get("provenance") or {}
    binding = env["binding"]
    sql_sha = prov.get("sql_sha256")
    code = env["metric_code"]
    surface = {
        "version": METRIC_SURFACE_VERSION,
        "task_id": task_id,
        "chain": CHAIN,
        "report_id": "ms_"
        + hashlib.sha256(f"{task_id}|{plan.get('plan_id')}|{sql_sha}|{_canon(env['rows'])}".encode()).hexdigest()[:24],
        "plan": {
            k: plan.get(k)
            for k in (
                "plan_id",
                "chain",
                "intent",
                "metric_code",
                "metric_id",
                "metric_name",
                "backend",
                "window",
                "group",
                "group_default",
                "params",
                "unit",
                "value_kind",
                "multi_row",
                "registry_sha256",
                "plan_source",
            )
        },
        "metric_code": code,
        "metric_id": env["metric_id"],
        "backend": env["backend"],
        "grain": env["grain"],
        "window": env["window"],
        "params": env["params"],
        "unit": env["unit"],
        "value_kind": env["value_kind"],
        "multi_row": env["multi_row"],
        "row_count": env["row_count"],
        "rows": env["rows"],
        "coverage": env["summary"].get("backend_coverage"),
        "summary": env["summary"],
        "display": {
            "ratio_is_percent": False,
            "null_literal": "null",
            "number_format": "as_returned_by_backend",
            "decimal_precision": "backend strings/floats preserved; no rounding, no ×100",
        },
        "sql_sha256": sql_sha,
        "registry": {
            "version": env["registry_version"],
            "sha256": env["registry_sha256"],
            "path": env["registry_path"],
            "root_scope": binding["root_scope"],
            "backends": binding["backends"],
            "adoptions": binding["adoptions"],
        },
        "parent": binding["parent"],
        "fact_binding": binding["fact_binding"],
        "binding_surface": binding["surface"],
        "provenance": {
            "dispatch": env["provenance"]["dispatch"],
            "backend_source": env["provenance"]["backend_source"],
            "backend_adoption": env["provenance"]["backend_adoption"],
            "root_scope": env["provenance"]["root_scope"],
            "time_attribution": env["provenance"]["time_attribution"],
            "window_contract": env["provenance"]["window_contract"],
            "caliber_refs": env["provenance"]["caliber_refs"],
        },
        "versions": versions,
        "m19": (
            {
                "measure": env["params"].get("measure"),
                "theme": env["params"].get("theme"),
                "source": env["params"].get("source"),
                "rules_sha256": prov.get("rules_sha256"),
                "run_id": prov.get("run_id"),
                "binding_sha256": prov.get("binding_sha256"),
                "multi_label_sum_may_exceed_one": prov.get("multi_label_sum_may_exceed_one"),
                "statement": M19_POLICY,
            }
            if code == "M19"
            else None
        ),
        "m10": (
            {
                "policy": prov.get("policy"),
                "base_period_ym": prov.get("base_period_ym"),
                "series_window": prov.get("series_window"),
                "min_orders_both_sides": prov.get("min_orders_both_sides"),
            }
            if code == "M10"
            else None
        ),
        "m11": (
            {"denominator": prov.get("denominator"), "d07_reference_sha256": prov.get("d07_reference_sha256")}
            if code == "M11"
            else None
        ),
        "raw_query20_envelope": env,
    }
    return surface


def metric_analysis_node(state: dict, *, config: RunnableConfig | None = None) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    plan = state["plan"]
    ctx.checkpoint("analysis")
    t0 = time.perf_counter()
    ctx.emit("analysis", "node_start", {"chain": plan.get("chain")})
    try:
        env = state.get("metric_envelope") or {}
        if not env:
            return {"error": _safe_error("METRIC_ENVELOPE_MISSING", "analysis", "sql 节点无信封")}
        surface = build_metric_surface(state["task_id"], plan, env, state.get("versions") or ctx.versions)
        step = cc.StepResult(
            step="analysis",
            ok=True,
            elapsed_ms=(time.perf_counter() - t0) * 1000,
            payload={
                "metric_surface_version": METRIC_SURFACE_VERSION,
                "report_id": surface["report_id"],
                "row_count": surface["row_count"],
                "grain": surface["grain"],
                "unit": surface["unit"],
            },
        )
        steps = dict(state.get("steps") or {})
        steps["analysis"] = step.to_dict()
        ctx.emit("analysis", "analysis_ok")
        return {"steps": steps, "metric_surface": surface}
    except CommerceCancelled:
        raise
    except Exception as e:  # noqa: BLE001
        ctx.emit("analysis", "analysis_fail", {"code": type(e).__name__[:40]})
        return {"error": _safe_error(getattr(e, "code", None) or type(e).__name__, "analysis", str(e))}


# ---------------------------------------------------------------------------
# 节点 4：Validate（绑定字节漂移 / 快照一致 / plan↔envelope / provenance 守恒 / 来源身份）
# ---------------------------------------------------------------------------
def validate_metric_surface(task_id: str, plan: dict, env: dict, surface: dict, *, live_binding: dict) -> list[dict]:
    """plan ↔ query20 envelope ↔ surface 三方守恒 + 来源身份 + 描述块精确守恒（ROOT-DESC-01）；任一不符即 fail-closed。

    描述块（m19/m10/m11）：期望值由 env.params、raw_backend_result.provenance 与签收常量**衍生**（不从 surface 复读），
    逐键精确比对（None 与值严格区分）；缺块→DESC_BLOCK_MISSING、缺键→DESC_BLOCK_MISSING_KEY、多余键→DESC_BLOCK_UNKNOWN_KEY、
    值不符→DESC_BLOCK_MISMATCH、非对应 metric 伪注入块→DESC_BLOCK_NOT_ALLOWED_FOR_METRIC；原始 provenance 本身与签收常量
    不符→M19_/M10_/M11_PROVENANCE_IDENTITY_INVALID。正常 M19 theme_share/coverage 与 M10 报告必须通过。
    """
    problems: list[dict] = []
    raw = env.get("raw_backend_result") or {}
    prov = raw.get("provenance") or {}
    params = env.get("params") or {}
    code = env.get("metric_code")

    def bad(code, detail):
        problems.append(_safe_error(code, "validate", str(detail)[:200]))

    if (
        surface.get("version") != METRIC_SURFACE_VERSION
        or surface.get("task_id") != task_id
        or env.get("task_id") not in (None, task_id)
    ):
        bad("SURFACE_IDENTITY_INVALID", "surface version/task_id")
    pw, ew = plan.get("window") or {}, env.get("window") or {}
    if (
        env.get("metric_code") != plan.get("metric_code")
        or env.get("metric_id") != plan.get("metric_id")
        or env.get("grain") != plan.get("group")
        or env.get("params") != (plan.get("params") or {})
        or (ew.get("start"), ew.get("end")) != (pw.get("start"), pw.get("end"))
        or (surface.get("grain"), surface.get("params"), (surface.get("window") or {}).get("start"))
        != (env.get("grain"), env.get("params"), ew.get("start"))
    ):
        bad("PLAN_ENVELOPE_MISMATCH", "plan vs query20 envelope vs surface (code/id/grain/params/window)")
    if (
        env.get("registry_sha256") != live_binding.get("registry_sha256")
        or (env.get("binding") or {}).get("source_sha256_map") != live_binding.get("source_sha256_map")
        or surface.get("registry", {}).get("sha256") != live_binding.get("registry_sha256")
    ):
        bad("BINDING_DRIFT", "envelope/surface binding != live binding")
    if (
        surface.get("sql_sha256") != prov.get("sql_sha256")
        or surface.get("rows") != raw.get("rows")
        or surface.get("raw_query20_envelope") != env
        or surface.get("row_count") != env.get("row_count")
    ):
        bad("PROVENANCE_NOT_CONSERVED", "surface rows/sql/raw envelope must equal backend raw verbatim")
    if env.get("metric_code") == "M19":
        if (
            prov.get("source") != "rules_v2"
            or prov.get("binding_sha256") != live_binding["fact_binding"]["sha256"]
            or (env.get("params") or {}).get("source") != "rules_v2"
            or surface.get("coverage") != (env.get("summary") or {}).get("backend_coverage")
        ):
            bad("M19_SOURCE_IDENTITY_INVALID", "M19 source/binding/coverage 另报")
    if env.get("metric_code") == "M10" and prov.get("policy") != M10_POLICY:
        bad("M10_POLICY_MISMATCH", prov.get("policy"))
    if surface.get("unit") != env.get("unit") or (surface.get("display") or {}).get("ratio_is_percent") is not False:
        bad("DISPLAY_POLICY_INVALID", "unit/display")

    # ---- ROOT-DESC-01：描述块精确守恒（期望块衍生自 env.params/raw provenance/签收常量）----
    from services.commerce_metric_expansion import core8_cand_adapter as _C8  # noqa: WPS433 — 签收常量（只读）
    from services.commerce_metric_expansion import m19_query as _M19  # noqa: WPS433 — 签收常量（只读）

    expected: dict = {}
    if code == "M19":
        fb = live_binding.get("fact_binding") or {}
        bp = bridge.REPO / str(fb.get("path") or "")
        try:
            binding = (
                json.loads(bp.read_text(encoding="utf-8"))
                if bp.is_file() and bridge.sha256_file(bp) == fb.get("sha256")
                else None
            )
        except ValueError:
            binding = None
        if binding is None:
            bad("M19_BINDING_DRIFT", "fact binding 文件缺失/SHA 不符，无法衍生描述块")
        else:
            cs, mt = binding.get("classification_source") or {}, binding.get("materialized_target") or {}
            themes = set((binding.get("verified_fact_values") or {}).get("themes") or [])
            raw_ok = (
                params.get("source") == _M19.ALLOWED_SOURCE
                and prov.get("source") == _M19.ALLOWED_SOURCE
                and params.get("measure") in _M19.MEASURES
                and (params.get("theme") is None or params.get("theme") in themes)
                and prov.get("rules_sha256") == cs.get("rules_sha256")
                and prov.get("run_id") == mt.get("run_id")
                and prov.get("binding_sha256") == fb.get("sha256")
                and prov.get("multi_label_sum_may_exceed_one") is True
            )
            if not raw_ok:
                bad(
                    "M19_PROVENANCE_IDENTITY_INVALID",
                    "M19 原始 provenance/params 与签收绑定不符（source/measure/theme/rules/run/binding/multi-label）",
                )
            expected["m19"] = {
                "measure": params.get("measure"),
                "theme": params.get("theme"),
                "source": params.get("source"),
                "rules_sha256": cs.get("rules_sha256"),
                "run_id": mt.get("run_id"),
                "binding_sha256": fb.get("sha256"),
                "multi_label_sum_may_exceed_one": True,
                "statement": M19_POLICY,
            }
    if code == "M10":
        y, m = int(ew["start"][:4]), int(ew["start"][5:7])
        base_ym = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
        series_window = {"start": f"{base_ym}-01", "end": ew.get("end"), "right_open": True}
        if _C8.M10_POLICY != M10_POLICY:
            bad("M10_POLICY_MISMATCH", "签收 core8 常量与本模块 policy 文字不一致")
        raw_ok = (
            prov.get("policy") == M10_POLICY
            and prov.get("base_period_ym") == base_ym
            and prov.get("series_window") == series_window
            and prov.get("min_orders_both_sides") == _C8.M10_MIN_ORDERS
        )
        if not raw_ok:
            bad("M10_PROVENANCE_IDENTITY_INVALID", "M10 原始 provenance 与签收 policy/窗口派生基期/序列窗/阈值不符")
        expected["m10"] = {
            "policy": M10_POLICY,
            "base_period_ym": base_ym,
            "series_window": series_window,
            "min_orders_both_sides": _C8.M10_MIN_ORDERS,
        }
    if code == "M11":
        d07 = bridge.REPO / "services/sql/d07_category_monthly.sql"
        d07_sha = bridge.sha256_file(d07) if d07.is_file() else None
        if (
            prov.get("d07_reference") != "services/sql/d07_category_monthly.sql"
            or prov.get("d07_reference_sha256") != d07_sha
        ):
            bad("M11_PROVENANCE_IDENTITY_INVALID", "M11 原始 provenance 的 d07 引用/SHA 与签收文件不符")
        expected["m11"] = {"denominator": prov.get("denominator"), "d07_reference_sha256": d07_sha}
    _MISSING = object()

    def _same(
        a, b
    ) -> bool:  # 严格递归：dict/list 逐键逐项；None 只等于 None；bool 不等于 int；int/float 仅数值等价；其余类型与值同
        if isinstance(a, dict) and isinstance(b, dict):
            return set(a) == set(b) and all(_same(a[k], b[k]) for k in a)
        if isinstance(a, list) and isinstance(b, list):
            return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=False))
        if a is None or b is None:
            return a is b
        if isinstance(a, bool) or isinstance(b, bool):
            return type(a) is type(b) and a == b
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return a == b
        return type(a) is type(b) and a == b

    for name in ("m19", "m10", "m11"):
        got = surface.get(name, _MISSING)
        if name not in expected:  # 非对应 metric：不允许伪注入描述块
            if got is not None:
                bad("DESC_BLOCK_NOT_ALLOWED_FOR_METRIC", f"{code}: surface.{name} 必须为 None")
            continue
        if got is _MISSING or got is None or not isinstance(got, dict):
            bad("DESC_BLOCK_MISSING", f"{code}: surface.{name} 缺失/非 dict")
            continue
        exp = expected[name]
        missing = sorted(set(exp) - set(got))
        extra = sorted(set(got) - set(exp))
        if missing:
            bad("DESC_BLOCK_MISSING_KEY", f"{name}: {missing}")
        if extra:
            bad("DESC_BLOCK_UNKNOWN_KEY", f"{name}: {extra}")
        for k in sorted(set(exp) & set(got)):
            if not _same(got[k], exp[k]):
                bad("DESC_BLOCK_MISMATCH", f"{name}.{k}: surface={got[k]!r} expected={exp[k]!r}")
    return problems


def metric_validate_node(state: dict, *, config: RunnableConfig | None = None) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    plan = state["plan"]
    ctx.checkpoint("validate")
    t0 = time.perf_counter()
    ctx.emit("validate", "node_start", {"chain": plan.get("chain")})
    problems: list[dict] = []
    try:
        try:
            live = bridge.verify_live_binding()  # 运行后字节漂移 → fail-closed
        except bridge.MetricBridgeRefused as e:
            live = None
            problems.append(_safe_error(e.code, "validate", e.detail))
        try:
            fns = _fns(config)
            fns["require_same"](res.get("start_snapshot") or {}, fns["snapshot"]())
        except Exception as e:  # noqa: BLE001
            problems.append(_safe_error(getattr(e, "code", None) or "SNAPSHOT_DRIFT", "validate", str(e)))
        env = state.get("metric_envelope") or {}
        surface = state.get("metric_surface") or {}
        if live is not None:
            problems.extend(validate_metric_surface(state["task_id"], plan, env, surface, live_binding=live))
        if not (state.get("steps") or {}).get("sql", {}).get("ok"):
            problems.append(_safe_error("METRIC_SQL_NOT_OK", "validate", "steps.sql.ok!=true"))
        steps = dict(state.get("steps") or {})
        steps["validate"] = cc.StepResult(
            step="validate",
            ok=not problems,
            error=(problems[0] if problems else None),
            payload={
                "checks": [
                    "live_binding_bytes",
                    "snapshot_same",
                    "plan_envelope_consistency",
                    "provenance_conservation",
                    "m19_source_identity",
                    "m10_policy",
                    "display_policy",
                ],
                "note": "metric 链无 KB/评论证据需求；校验=绑定字节+快照一致+plan↔envelope+provenance 守恒",
            },
            elapsed_ms=(time.perf_counter() - t0) * 1000,
        ).to_dict()
        if problems:
            ctx.emit("validate", "validate_fail", {"codes": [p["code"] for p in problems]})
            return {"steps": steps, "error": problems[0]}
        ctx.emit("validate", "validate_ok", {"elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)})
        return {"steps": steps}
    except CommerceCancelled:
        raise
    except Exception as e:  # noqa: BLE001
        ctx.emit("validate", "validate_fail", {"code": type(e).__name__[:40]})
        return {"error": _safe_error(getattr(e, "code", None) or type(e).__name__, "validate", str(e))}


# ---------------------------------------------------------------------------
# 节点 6：Report（commerce_m5/report_chart@1 形状 + metric_surface；显式展示策略）
# ---------------------------------------------------------------------------
def _row_identity(row: dict) -> str:
    for k in ("ym", "month_start", "month_key", "payment_type", "category", "theme"):
        if k in row and row[k] is not None:
            parts = [str(row[k])]
            for j in ("payment_type", "category", "theme"):
                if j != k and j in row:
                    parts.append(str(row[j]))
            return " | ".join(parts)
    return "row"


def _display(v) -> str:
    return "null" if v is None else (str(v) if not isinstance(v, bool) else str(v))


def render_metric_markdown(report: dict, charts: list) -> str:
    s = report["metric_surface"]
    rows = s["rows"]
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    lines = [
        f"# 指标查询报告（task_id={report['task_id']}，chain={report['chain']}，surface={s['version']}）",
        "",
        f"- generated_at_utc={report['generated_at_utc']}；status=**{report['status']}**；report_id={s['report_id']}",
        f"- 指标：{s['metric_code']} / {s['metric_id']}（{s['plan'].get('metric_name')}）；backend={s['backend']}",
        f"- 窗口：[{s['window']['start']}, {s['window']['end']})；grain={s['grain']}；params={json.dumps(s['params'], ensure_ascii=False)}",
        f"- 单位：{s['unit']}（value_kind={s['value_kind']}）；展示策略：比值非百分数（不×100）、NULL 显示为 null、数值按后端原精度",
        f"- 数据版本：parent_db={s['parent']['db']}；DV={s['parent']['data_version'][:16]}…；manifest={s['parent']['manifest_sha256'][:16]}…；"
        f"registry={s['registry']['sha256'][:16]}…；sql_sha256={str(s['sql_sha256'])[:16]}…",
        "",
    ]
    if s.get("coverage") is not None:
        lines += ["## M19 coverage（另报）", "", f"- {json.dumps(s['coverage'], ensure_ascii=False)}", ""]
    lines += [f"## 结果行（{len(rows)} 行；全部行见 report.json#metric_surface.rows）", ""]
    if cols:
        lines.append("| " + " | ".join(cols) + " |")
        lines.append("|" + "---|" * len(cols))
        for r in rows[: min(len(rows), 25)]:
            lines.append("| " + " | ".join(_display(r.get(c)) for c in cols) + " |")
    else:
        lines.append("- 无行（空集；见 NULL 约定）")
    if s.get("m19"):
        lines += [
            "",
            f"- M19：{s['m19']['statement']}；measure={s['m19']['measure']} theme={s['m19']['theme']} source={s['m19']['source']}；多标签和可>100%",
        ]
    if s.get("m10"):
        lines += [
            "",
            f"- M10：policy={s['m10']['policy']}；基期={s['m10']['base_period_ym']}（序列窗 {s['m10']['series_window']}）；非可比 mom_pct=null、金额原样保留",
        ]
    if s.get("m11"):
        lines += ["", "- M11：share 分母=同月全体品类金额（category 仅筛行不缩分母）；UNKNOWN(-1)/未译 PT(0) 保留"]
    if s["metric_code"] == "M18":
        lines += ["", "- M18：固有多行（payment_type）；scalar 亦保留全部支付类型行"]
    lines += ["", "## SQL/版本/局限", ""]
    for ref in report["sql_refs"]:
        lines.append(f"- SQL sha={str(ref.get('sha256'))[:16]}…（{ref.get('ref')}）")
    lines += [f"- {x}" for x in report["limitations"]]
    lines += ["", "## 图表数据（同源数字；ratio 不转百分数）", ""]
    for ch in charts:
        pts = ch["series"][0]["points"] if ch.get("series") else []
        lines.append(f"- {ch['type']}：《{ch['title']}》 " + "；".join(f"{p['label']}={p['value']}" for p in pts[:10]))
    return "\n".join(lines) + "\n"


def metric_report_node(state: dict, *, config: RunnableConfig | None = None) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    plan = state["plan"]
    task_id = state["task_id"]
    ctx.checkpoint("report")
    t0 = time.perf_counter()
    ctx.emit("report", "node_start", {"chain": plan.get("chain")})
    try:
        state.get("metric_envelope") or {}
        surface = state.get("metric_surface") or {}
        vstep = (state.get("steps") or {}).get("validate") or {}
        if not vstep.get("ok"):
            ctx.emit("report", "report_fail", {"problems": 1})
            return {"error": _safe_error("VALIDATE_NOT_OK", "report", "steps.validate.ok!=true")}
        versions = state.get("versions") or ctx.versions
        sql_sha = surface.get("sql_sha256")
        limitations = list(state.get("kb_limitations") or [])
        limitations.append("metric 链不消费 KB/评论证据；数字仅来自已签 query20 后端（候选 514 只读）")
        if surface.get("m19"):
            limitations.append(M19_POLICY)
        report = {
            "contract": "commerce_m5/report_chart@1",
            "task_id": task_id,
            "chain": CHAIN,
            "generated_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "status": "complete_verified",
            "data_versions": versions,
            "sql_refs": [
                {
                    "sha256": sql_sha,
                    "ref": "report.json#metric_surface.raw_query20_envelope.provenance",
                    "backend": surface.get("backend"),
                    "metric_code": surface.get("metric_code"),
                    "sql_sha256": sql_sha,
                }
            ],
            "stats": {
                "metric": {
                    k: surface.get(k)
                    for k in ("metric_code", "metric_id", "unit", "value_kind", "grain", "row_count", "multi_row")
                },
                "metric_surface_version": METRIC_SURFACE_VERSION,
                "report_id": surface.get("report_id"),
            },
            "evidence": {
                "metric_surface_version": METRIC_SURFACE_VERSION,
                "raw_envelope_in": "metric_surface.raw_query20_envelope",
            },
            "limitations": limitations,
            "markdown_ref": None,
            "chart_dataset_refs": [],
            "plan_id": plan.get("plan_id"),
            "metric_surface": surface,
        }
        rows = surface.get("rows") or []
        charts = [
            cc.ChartDataset(
                chart_id=cc.short_id(f"{task_id}:metric", "ch_"),
                task_id=task_id,
                type="table",
                title=f"{surface.get('metric_code')} {surface.get('metric_id')}（{surface.get('unit')}；比值非百分数；null=空值）",
                series=[
                    {
                        "name": "rows",
                        "points": [
                            {
                                "label": _row_identity(r),
                                "value": r.get("value", r.get("coverage")),
                                "metric_key": surface.get("metric_id"),
                                "n_denominator": r.get("denominator"),
                                "exploratory": False,
                            }
                            for r in rows[:CHART_ROWS_CAP]
                        ],
                    }
                ],
                source={"dataset_ref": "report.json#metric_surface.rows", "sql_sha256": sql_sha},
            ).to_dict()
        ]
        md = render_metric_markdown(report, charts)
        problems = validate_report_chain(report, charts, [], task_id)  # 已签链机械校验（契约/task/status/sha/图表）
        if problems:
            ctx.emit("report", "report_fail", {"problems": len(problems)})
            return {"error": _safe_error("REPORT_CHAIN_INVALID", "report", "; ".join(problems[:6]))}
        ctx.emit(
            "report",
            "report_ok",
            {
                "status": report["status"],
                "charts": len(charts),
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
            },
        )
        return {"report": report, "charts": charts, "markdown": md}
    except CommerceCancelled:
        raise
    except Exception as e:  # noqa: BLE001
        ctx.emit("report", "report_fail", {"code": type(e).__name__[:40]})
        return {"error": _safe_error(getattr(e, "code", None) or type(e).__name__, "report", str(e))}


# ---------------------------------------------------------------------------
# 条件路由（模块级；闭包会 NameError——旧 00 探针结论）
# ---------------------------------------------------------------------------
def route_metric_sql(state: dict) -> str:
    return "failed" if state.get("error") else "analysis"


def route_metric_after(state: dict) -> str:
    return "failed" if state.get("error") else "ok"


def build_metric_graph(*, checkpointer=None, name: str = "commerce_metric20_graph"):
    """显式 StateGraph 真实编译：planner(旧节点复用) → sql → analysis → validate → report。"""
    g = StateGraph(MetricGraphState)
    g.add_node("planner", planner_node)
    g.add_node("sql", metric_sql_node)
    g.add_node("analysis", metric_analysis_node)
    g.add_node("validate", metric_validate_node)
    g.add_node("report", metric_report_node)
    g.add_edge(START, "planner")
    g.add_conditional_edges(
        "planner", route_planner, {"ready": "sql", "clarify": END, "unsupported": END, "failed": END}
    )
    g.add_conditional_edges("sql", route_metric_sql, {"analysis": "analysis", "failed": END})
    g.add_conditional_edges("analysis", route_metric_after, {"ok": "validate", "failed": END})
    g.add_conditional_edges("validate", route_metric_after, {"ok": "report", "failed": END})
    g.add_edge("report", END)
    return g.compile(checkpointer=checkpointer, name=name)


def metric_fns(connection_factory=None) -> dict:
    """run_commerce_graph 的 fns 受控装配：绑定快照/一致性 + 连接工厂（其余沿旧 default_fns）。"""
    return {
        "snapshot": bridge.binding_snapshot,
        "require_same": bridge.require_binding_same,
        "metric_connection_factory": connection_factory or bridge.default_connection_factory(),
    }


def run_metric_graph(
    question_raw: str,
    task_id: str | None,
    *,
    planner,
    runtime=None,
    checkpointer=None,
    thread_id: str | None = None,
    observer=None,
    cancel_check=None,
    out_dir=None,
    fns: dict | None = None,
    connection_factory=None,
) -> dict:
    """新链入口：旧 run_commerce_graph 公开接缝 + 新编译 app + 新路由 + 受控 fns（透传全部运行参数）。
    绑定字节漂移在任何连接前拒绝，并以旧入口同形的结构化 failed decision 落盘（不冒泡裸异常）。"""
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("task_id 必须由调用方提供（非空字符串）")
    try:
        rt = runtime or MetricChainRuntime(bridge.verify_live_binding())
    except bridge.MetricBridgeRefused as e:  # 零 DB：MC-07C adoption 绑定漂移
        from agent.commerce.graph import _entry_failed, _utc_now

        return _entry_failed(
            task_id,
            _safe_error(e.code, "entry", "BINDING_DRIFT"),
            {
                "planner_trace": None,
                "kb_provenance": None,
                "versions": None,
                "node_timings": {},
                "node_sequence": [],
                "kb_note": None,
            },
            [],
            out_dir,
            _utc_now(),
            time.perf_counter(),
        )
    merged = metric_fns(connection_factory)
    merged.update(fns or {})
    app = build_metric_graph(checkpointer=checkpointer)
    return run_commerce_graph(
        question_raw,
        task_id,
        runtime=rt,
        planner=planner,
        knowledge=None,
        checkpointer=checkpointer,
        thread_id=thread_id,
        observer=observer,
        cancel_check=cancel_check,
        fns=merged,
        app=app,
        out_dir=out_dir,
    )


def reopen_metric_checkpoint(sqlite_path, thread_id: str) -> dict:
    """独立 SQLite checkpoint 关闭重开可读证据（同旧 reopen_checkpoint_state 流程；本图编译）。"""
    import sqlite3 as _s3

    from langgraph.checkpoint.sqlite import SqliteSaver

    conn = _s3.connect(str(sqlite_path), check_same_thread=False)
    try:
        saver = SqliteSaver(conn)
        app = build_metric_graph(checkpointer=saver)
        snap = app.get_state({"configurable": {"thread_id": thread_id}})
        values = getattr(snap, "values", None) or {}
        report = values.get("report") or {}
        return {
            "thread_id": thread_id,
            "state_keys": sorted(values.keys()),
            "task_id": values.get("task_id"),
            "plan_status": values.get("plan_status"),
            "report_status": report.get("status") if report else None,
            "has_report": bool(report),
            "steps": sorted((values.get("steps") or {}).keys()),
            "metric_surface_version": (report.get("metric_surface") or {}).get("version") if report else None,
            "report_id": (report.get("metric_surface") or {}).get("report_id") if report else None,
            "created_at": str(getattr(snap, "created_at", "") or ""),
        }
    finally:
        conn.close()
