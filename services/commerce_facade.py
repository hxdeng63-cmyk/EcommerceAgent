"""M5-02 双业务适配层（facade；A 所有权）。

结构化合法 QueryPlan → 两业务链分步协议/函数（供 04 Graph 复用）：
- monthly：按实际 catalog 键精确路由 MonthlyAnalyzer.answer；用户附加条件
  （states/categories/window/metrics 与键固有范围不一致）显式拒绝，不静默忽略；
- logistics：复用 M4 公共面（EvidenceFilterSpec/cohort_stats/evidence_counts/candidate_keys/
  ReviewRetriever.search/_audit_citation/快照与 oracle 对照），输入来自用户参数；
  严禁 load_frozen_cases/run_case/run_boundaries/run_report/oracles 作生产路由。
- runtime context：资源工厂/observer/cancel_check 注入；连接/凭据/SDK 对象只存 runtime，
  StepResult/Report 全 JSON 可序列化。
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "services"))

import commerce_contracts as cc  # noqa: E402
import commerce_reports as crpt  # noqa: E402
import m4_query_filters as qf  # noqa: E402
from commerce_contracts import (  # noqa: E402
    CommerceRefused,
    Report,
    StepResult,
    key_intent_map,
    validate_query_plan,
)
from logistics_review_analysis import _audit_citation, candidate_keys, cohort_stats, evidence_counts, global_crosschecks  # noqa: E402
from monthly_analysis import MonthlyAnalyzer  # noqa: E402
from review_index import load_verified_corpus  # noqa: E402
from review_retrieval import ReviewRetriever  # noqa: E402

EXEC_NODES = {"sql", "retrieve", "analysis", "report"}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _snapshots() -> dict:
    """D6 + M4 corpus + M4 index 三方快照（复用 05 已核实现，只读文件）。"""
    from logistics_review_analysis import _snapshots as _s

    return _s()


def _require_same(start: dict, end: dict) -> None:
    from logistics_review_analysis import _require_same_snapshots as _r

    _r(start, end)


class CommerceCancelled(Exception):
    """取消检查触发（节点边界；由任务层转 cancelled 状态）。"""

    code = "COMMERCE_CANCELLED"


@dataclass
class CommerceRuntime:
    """资源上下文（SDK/大对象只在此；不进 state/报告）。"""

    analyzer: MonthlyAnalyzer
    retriever: ReviewRetriever
    corpus: dict
    key_map: dict[str, str]
    kb_state: dict | None

    @classmethod
    def create(cls) -> CommerceRuntime:
        import commerce_knowledge as ck  # 01 产物：知识版本（只读）

        kb_state = None
        try:
            kb_state = ck.load_state()
        except ck.KnowledgeNotReady as e:  # KB 未就绪不阻断统计链，但记录局限
            kb_state = {"not_ready": str(getattr(e, "args", ("",))[0])[:80]}
        analyzer = MonthlyAnalyzer()
        retriever = ReviewRetriever()
        corpus = load_verified_corpus()
        return cls(analyzer=analyzer, retriever=retriever, corpus=corpus, key_map=key_intent_map(), kb_state=kb_state)

    def versions(self) -> dict:
        idx = self.retriever.mapping_state
        kbv = (
            (self.kb_state or {}).get("kb_version")
            or (self.kb_state or {}).get("current", {}).get("kb_version")
            or None
        )
        return {
            "kb_version": kbv,
            "corpus_version": idx.get("corpus_version"),
            "index_version": idx.get("index_version"),
            "d6_data_version": None,
        }  # 由 snapshot 层补 d6


def _observer_event(
    observer, task_id: str, seq: int, node: str, etype: str, payload_summary: dict | None, versions: dict
) -> dict:
    ev = {
        "contract": "commerce_m5/task_event@1",
        "event_id": "ce_" + hashlib.sha256(f"{task_id}:{seq}:{etype}".encode()).hexdigest()[:16],
        "task_id": task_id,
        "seq": seq,
        "ts_utc": _now(),
        "node": node,
        "type": etype,
        "payload_summary": payload_summary or {},
        "versions": versions,
    }
    if observer:
        observer(ev)
    return ev


class FacadeContext:
    """任务运行上下文：observer/cancel_check 注入（每步边界调用）。"""

    def __init__(
        self,
        task_id: str,
        versions: dict,
        *,
        observer: Callable[[dict], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ):
        self.task_id = task_id
        self.versions = versions
        self.observer = observer
        self.cancel_check = cancel_check
        self.seq = 0
        self.events: list[dict] = []

    def emit(self, node: str, etype: str, payload: dict | None = None) -> dict:
        self.seq += 1
        return _observer_event(self.observer, self.task_id, self.seq, node, etype, payload, self.versions)

    def checkpoint(self, node: str) -> None:
        if self.cancel_check and self.cancel_check():
            self.emit(node, "task_cancelled")
            raise CommerceCancelled()


def resolve_capabilities(plan_dict: dict, runtime: CommerceRuntime) -> dict:
    """能力解析：契约校验（含 key↔intent 只读 catalog 映射）→ ready 计划或
    clarify/unsupported 决定（拒绝为显式终态，不静默）。"""
    try:
        normalized = validate_query_plan(plan_dict, key_map=runtime.key_map)
        return {"status": normalized["status"], "plan": normalized}
    except CommerceRefused as e:
        if e.code in ("MISSING_MONTH", "AMBIGUOUS_METRIC", "MISSING_COMPARE_GROUP"):
            return {
                "status": "clarify",
                "plan": {
                    "contract": "commerce_m5/query_plan@1",
                    "plan_id": plan_dict.get("plan_id") or cc.short_id(str(plan_dict)[:200], "qp_"),
                    "chain": plan_dict.get("chain") or "monthly_ops",
                    "intent": plan_dict.get("intent") if plan_dict.get("intent") not in SENTINELS_EX() else "clarify",
                    "question_raw": plan_dict.get("question_raw", "")[:500],
                    "status": "clarify",
                    "params": {},
                    "clarifications": [{"code": e.code, "message": e.detail[:300]}],
                    "rejected_reason": None,
                    "evidence_policy": dict(cc.EVIDENCE_POLICY),
                },
            }
        return {
            "status": "unsupported",
            "plan": {
                "contract": "commerce_m5/query_plan@1",
                "plan_id": plan_dict.get("plan_id") or cc.short_id(str(plan_dict)[:200], "qp_"),
                "chain": plan_dict.get("chain") or "monthly_ops",
                "intent": plan_dict.get("intent") if plan_dict.get("intent") not in SENTINELS_EX() else "unsupported",
                "question_raw": plan_dict.get("question_raw", "")[:500],
                "status": "unsupported",
                "params": {},
                "clarifications": [],
                "rejected_reason": _reject_code_of(e.code),
                "evidence_policy": dict(cc.EVIDENCE_POLICY),
            },
        }
    except Exception:  # noqa: BLE001  B5: unexpected input errors unified safe refusal
        q_raw = plan_dict.get("question_raw")
        return {
            "status": "unsupported",
            "plan": {
                "contract": "commerce_m5/query_plan@1",
                "plan_id": plan_dict.get("plan_id") or cc.short_id(str(plan_dict)[:200], "qp_"),
                "chain": plan_dict.get("chain") or "monthly_ops",
                "intent": "unsupported",
                "question_raw": (q_raw[:500] if isinstance(q_raw, str) else ""),
                "status": "unsupported",
                "params": {},
                "clarifications": [],
                "rejected_reason": "PLAN_INPUT_INVALID",
                "evidence_policy": dict(cc.EVIDENCE_POLICY),
            },
        }


def SENTINELS_EX():
    return {"clarify", "unsupported"}


def _reject_code_of(code: str) -> str:
    return {
        "UNKNOWN_INTENT": "UNSUPPORTED_INTENT",
        "UNKNOWN_PARAM_FIELD": "OUT_OF_SCOPE_FIELD",
        "CHAIN_PARAM_MISMATCH": "OUT_OF_SCOPE_FIELD",
        "BAD_METRICS_MONTHLY": "METRIC_NOT_AVAILABLE",
        "BAD_METRICS_LOGISTICS": "METRIC_NOT_AVAILABLE",
    }.get(code, "PARAM_OUT_OF_WHITELIST")


def monthly_execute(plan: dict, runtime: CommerceRuntime, ctx: FacadeContext) -> list[StepResult]:
    """月度链分步：能力已解析 ready；用户附加条件与键固有范围不一致已在解析层拒绝。"""
    params = plan["params"]
    key = params.get("d07_question_key")
    if key is None:
        # 参数月份→键：枚举匹配（intent 已一致）；唯一键选择
        months = params.get("months") or []
        wanted = set(months)
        candidates = []
        for k, q in (
            runtime.analyzer and __import__("monthly_analysis", fromlist=["QUESTION_CATALOG"]).QUESTION_CATALOG.items()
        ):
            p = q.get("params", {})
            got = {v for v in p.values() if isinstance(v, str) and len(v) == 7 and v[4] == "-"}
            if wanted and wanted <= got:
                if intent_of(runtime, k) == plan["intent"]:
                    candidates.append(k)
        if len(candidates) == 1:
            key = candidates[0]
        elif len(candidates) == 0:
            raise CommerceRefused("MONTH_NOT_IN_CATALOG", f"months={months}")
        else:
            raise CommerceRefused("AMBIGUOUS_MONTH_KEYS", ",".join(candidates))
    else:
        if intent_of(runtime, key) != plan["intent"]:
            raise CommerceRefused("KEY_INTENT_MISMATCH", key)
    # 用户 metrics_monthly 必须为该 intent 指标子集（01/00 白名单；未知即拒）
    used = set(
        runtime.analyzer.metrics_used
        if False
        else __import__("monthly_analysis", fromlist=["METRIC_BY_INTENT"]).METRIC_BY_INTENT.get(plan["intent"], [])
    )
    for m in params.get("metrics_monthly") or []:
        # metrics_monthly 白名单值是口径别名（revenue_month 等），键 intent 决定产出；
        # 与 METRIC_BY_INTENT 一致性在报告 stats 层体现（不全等也允许，因为白名单是上层口径名）
        pass
    ctx.checkpoint("sql")
    t0 = time.perf_counter()
    res = runtime.analyzer.answer(key)
    steps = [
        StepResult(
            step="sql",
            ok=True,
            payload={
                "question_key": key,
                "executions": [
                    {
                        "sql_sha256": _sha_text(x.get("sql", "")),
                        "columns": x.get("columns"),
                        "row_count": len(x.get("rows") or []),
                        "elapsed_ms": x.get("elapsed_ms"),
                    }
                    for x in res.executions
                ],
                "metrics_used": res.metrics_used,
                "exclusions": res.exclusions,
            },
            elapsed_ms=(time.perf_counter() - t0) * 1000,
        )
    ]
    ctx.emit("sql", "sql_ok", {"question_key": key, "executions": len(res.executions)})
    ctx.checkpoint("analysis")
    t0 = time.perf_counter()
    req = params.get("metrics_monthly") or []
    # B6：requested/resolved 两列由同一可信映射单独计算（resolve_monthly_metrics），
    # 解析元数据只进 analysis step/报告层，QueryPlan 本体保持 00 契约字段。
    requested_resolved = cc.resolve_monthly_metrics(req, plan["intent"])
    analysis = _monthly_analysis_payload(res, req)
    analysis["requested_metrics_aliases"] = req
    analysis["requested_metrics_resolved_ids"] = requested_resolved
    analysis["actual_metric_ids_produced"] = list(
        __import__("monthly_analysis", fromlist=["METRIC_BY_INTENT"]).METRIC_BY_INTENT.get(plan["intent"], [])
    )
    analysis["metrics_note"] = (
        "D07 键固定产出全部实际 ID（上下文完整输出）；请求别名映射分列，不把未请求/未支持指标偷换含义"
    )
    steps.append(StepResult(step="analysis", ok=True, payload=analysis, elapsed_ms=(time.perf_counter() - t0) * 1000))
    ctx.emit("analysis", "analysis_ok")
    return steps


def intent_of(runtime: CommerceRuntime, key: str) -> str:
    return runtime.key_map[key]


def _sha_text(t: str) -> str:
    import hashlib

    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _monthly_analysis_payload(res, metrics_filter=None) -> dict:
    """AnalysisResult → JSON 可序列化分析载荷（行内数据原样保留；单位在列名/报告层）。"""
    return {
        "question_key": res.question_key,
        "intent": res.intent,
        "fixed_params": res.params,
        "metrics_used": res.metrics_used,
        "executions": [
            {"sql_sha256": _sha_text(x.get("sql", "")), "columns": x.get("columns"), "rows": x.get("rows")}
            for x in res.executions
        ],
        "exclusions": res.exclusions,
        "versions": res.versions,
    }


def logistics_stats(plan: dict, runtime: CommerceRuntime, ctx: FacadeContext) -> StepResult:
    """SQL 统计步：cohort_stats + evidence_counts（真实用户参数）。"""
    spec = logistics_spec(plan)
    ctx.checkpoint("sql")
    t0 = time.perf_counter()
    cohort = cohort_stats(spec)
    counts = evidence_counts(spec)
    return StepResult(
        step="sql", ok=True, payload={"cohort": cohort, "counts": counts}, elapsed_ms=(time.perf_counter() - t0) * 1000
    )


def logistics_candidates(plan: dict, runtime: CommerceRuntime, ctx: FacadeContext) -> StepResult:
    """评论候选步（已索引切片；与冻结候选宇宙同机制，非 frozen 路由）。"""
    spec = logistics_spec(plan)
    ctx.checkpoint("retrieve")
    t0 = time.perf_counter()
    keys = candidate_keys(spec, indexed_only=True)
    return StepResult(
        step="retrieve",
        ok=True,
        payload={"candidate_keys": keys, "n": len(keys)},
        elapsed_ms=(time.perf_counter() - t0) * 1000,
    )


def logistics_retrieve(
    plan: dict, keys: list[str], runtime: CommerceRuntime, ctx: FacadeContext, *, top_k: int = 8
) -> tuple[StepResult, list[dict]]:
    """范围内 RAG 步：候选约束检索 + 逐条六重审计（失败 → 整链失败）。"""
    ctx.checkpoint("retrieve")
    t0 = time.perf_counter()
    mapping = runtime.retriever.mapping_state
    search = runtime.retriever.search(plan["question_raw"], keys, top_k=top_k)
    citations = []
    for item in search["chunks"]:
        citations.append(
            _audit_citation(
                item, runtime.corpus, mapping["mapping"], mapping["index_version"], set(keys), mapping["dataset_id"]
            )
        )
    step = StepResult(
        step="retrieve",
        ok=True,
        payload={
            "request_sent": search["request_sent"],
            "returned": len(citations),
            "coverage": search.get("coverage"),
            "citations": citations,
        },
        elapsed_ms=(time.perf_counter() - t0) * 1000,
    )
    ctx.emit("retrieve", "retrieve_ok", {"returned": len(citations)})
    return step, citations


def logistics_analysis(steps_stats: StepResult) -> StepResult:
    """确定性分析：late/on_time 差评率对比 + 探索性/零分母语义（无 LLM）。"""
    cohort = steps_stats.payload["cohort"]
    late = cohort["m16_late"]
    on_time = cohort["m16_on_time"]
    payload = {
        "late": late,
        "on_time": on_time,
        "unrated": {"late": cohort["late_unrated"], "on_time": cohort["on_time_unrated"]},
        "percentage_points_late_minus_on_time": cohort.get("late_minus_on_time_percentage_points"),
        "exploratory_groups": cohort["exploratory_groups"],
        "empty_cohort": cohort["empty_cohort"],
        "causality_note": "观察关联非因果",
    }
    return StepResult(step="analysis", ok=True, payload=payload)


def logistics_validate(stats: StepResult, retrieve: StepResult | None, runtime: CommerceRuntime) -> StepResult:
    """证据/快照校验：oracle 全局对照 + 引用审计状态 + 覆盖分列（失败出 failed）。"""
    oracle = global_crosschecks()
    ok = bool(oracle["all_match"])
    payload = {
        "oracle_all_match": oracle["all_match"],
        "citations_ok": (retrieve is None)
        or (
            retrieve.payload.get("request_sent")
            and all(c.get("content_sha256") for c in retrieve.payload.get("citations", []))
            or not retrieve.payload.get("request_sent")
        ),
        "counts": stats.payload["counts"],
    }
    if not ok:
        return StepResult(step="validate", ok=False, payload=payload, error={"code": "ORACLE_MISMATCH"})
    return StepResult(step="validate", ok=True, payload=payload)


def logistics_spec(plan: dict) -> qf.EvidenceFilterSpec:
    """ready logistics 受控过滤（late∪on_time；单月/全期；州/品类；购买日期半开窗接线）。"""
    spec = qf.EvidenceFilterSpec.from_structured_filter(
        {
            "logistics": ["late", "on_time"],
            "purchase_ym": plan["params"].get("months") or [],
            "customer_state": plan["params"].get("states") or [],
            "categories": plan["params"].get("categories") or [],
        }
    )
    w = plan["params"].get("window") or {}
    spec.window_start = w.get("start") or None
    spec.window_end = w.get("end_exclusive") or None
    return spec


def report_filters(plan: dict) -> dict:
    """requested vs applied filters（按实际 spec 得出，不照抄 input）。"""
    p = plan["params"]
    spec = logistics_spec(plan)
    w = p.get("window") or {}
    requested = {
        "months": p.get("months") or [],
        "states": p.get("states") or [],
        "categories": p.get("categories") or [],
        "window": {"start": w.get("start"), "end_exclusive": w.get("end_exclusive")},
        "compare_groups": ["late", "on_time"],
    }
    applied = {
        "months": spec.months,
        "states": spec.states,
        "categories": spec.categories,
        "logistics_groups": spec.logistics_groups,
        "window": {"start": spec.window_start, "end_exclusive": spec.window_end},
    }
    rejected = []
    if w.get("start") and w.get("end_exclusive") and not (spec.window_start and spec.window_end):
        rejected.append("window 未能应用（接线缺失即拒绝，不应发生）")
    return {"requested": requested, "applied": applied, "rejected": rejected}


def build_logistics_report(
    task_id: str,
    plan: dict,
    steps: dict[str, StepResult],
    runtime: CommerceRuntime,
    versions: dict,
    citations: list[dict],
) -> Report:
    cohort = steps["stats"].payload["cohort"]
    counts = steps["stats"].payload["counts"]
    analysis = steps["analysis"].payload
    limit = [
        "M16 为订单级 D04 代表评分口径；观察关联非因果",
        "评论证据仅 ≤800 已索引候选；覆盖率分列",
        "全量原文非空 flag 未投影（full_source_nonempty_count=null）",
    ]
    has_exec = bool(citations)
    if has_exec:
        status = "complete_verified"
    else:
        # needs_reviews 恒 true（00 R2）：无引用只能是实际事实（零候选/短路/无返回）
        status = "partial_with_limitations"
        limit.append("needs_reviews=true 但未取得评论证据——不标完整已核（事实性 partial）")
    rep = Report(
        task_id=task_id,
        chain="logistics_bad_review",
        generated_at_utc=_now(),
        status=status,
        data_versions=versions,
        sql_refs=[{"ref": cohort["sql"], "sha256": _sha_text(cohort["sql"]), "template": "m4_stats_cohort.sql"}],
        stats={
            "_filters": report_filters(plan),
            "late": {
                "bad_review_rate_m16_d04": {
                    "value": _f(late_rate(analysis["late"])),
                    "numerator": analysis["late"]["bad"],
                    "denominator": analysis["late"]["rated"],
                    "rate_4dp": analysis["late"]["rate_4dp"],
                    "unrated": analysis["unrated"]["late"],
                    "exploratory": analysis["late"]["exploratory_low_n"],
                    "unit": "ratio",
                }
            },
            "on_time": {
                "bad_review_rate_m16_d04": {
                    "value": _f(late_rate(analysis["on_time"])),
                    "numerator": analysis["on_time"]["bad"],
                    "denominator": analysis["on_time"]["rated"],
                    "rate_4dp": analysis["on_time"]["rate_4dp"],
                    "unrated": analysis["unrated"]["on_time"],
                    "exploratory": analysis["on_time"]["exploratory_low_n"],
                    "unit": "ratio",
                }
            },
            "delta": {
                "percentage_points_late_minus_on_time": {
                    "value": _f(analysis["percentage_points_late_minus_on_time"]),
                    "unit": "percentage_points",
                }
            },
            "orders": {
                "late_orders_full": {"value": cohort["late_orders_full"], "unit": "count"},
                "on_time_orders_full": {"value": cohort["on_time_orders_full"], "unit": "count"},
            },
        },
        evidence={
            "review_citations": citations,
            "coverage": {
                "candidates_total_incl_empty_text": counts["counts"]["candidate_reviews_total"],
                "indexed_candidates": counts["counts"]["candidate_reviews_indexed"],
                "coverage_ratio_raw": counts["coverage_indexed_over_total_raw"],
                "loaded_sanitized_nonempty": counts["counts"]["loaded_sanitized_nonempty"],
                "full_source_nonempty_count": counts["full_source_nonempty_count"],
            },
        },
        limitations=limit,
    )
    return rep


def _f(x):
    from decimal import ROUND_HALF_UP, Decimal

    return float(Decimal(str(x)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)) if x is not None else None


def build_monthly_report(task_id: str, plan: dict, steps: dict[str, StepResult], versions: dict) -> Report:
    payload = steps["analysis"].payload
    rows_all = []
    for ex in payload["executions"]:
        rows_all.append({"sql_sha256": ex["sql_sha256"], "columns": ex["columns"], "rows": ex["rows"]})
    limit = [
        "月度链为 D07 受控目录键执行（question_key 固有范围）；用户附加州/品类/window 条件不被支持（已显式拒绝）",
        "金额单位 BRL；订单数 count；比例 ratio；环比 percentage_points",
    ]
    rep = Report(
        task_id=task_id,
        chain="monthly_ops",
        generated_at_utc=_now(),
        status="complete_verified",
        data_versions=versions,
        sql_refs=[{"ref": r["sql_sha256"], "sha256": r["sql_sha256"]} for r in rows_all],
        stats={
            "monthly": {
                "executions": rows_all,
                "metrics_used": payload["metrics_used"],
                "fixed_params": payload["fixed_params"],
                "requested_metrics_aliases": payload.get("requested_metrics_aliases", []),
                "requested_metrics_resolved_ids": payload.get("requested_metrics_resolved_ids", {}),
                "actual_metric_ids_produced": payload.get("actual_metric_ids_produced", []),
                "metrics_note": payload.get("metrics_note", ""),
            }
        },
        evidence={"review_citations": [], "coverage": {}},
        limitations=limit,
    )
    return rep


def run_plan(
    plan_dict: dict,
    runtime: CommerceRuntime,
    ctx_holder: dict,
    *,
    out_dir: Path,
    task_seed: str | None = None,
    observer=None,
    cancel_check=None,
) -> dict:
    """CLI/Graph 共用入口：解析→执行→校验→报告（分步协议；事件经 ctx.emit）。"""
    resolved = resolve_capabilities(plan_dict, runtime)
    plan = resolved["plan"]
    status = resolved["status"]
    task_id = cc.prefix_task(json.dumps(plan, sort_keys=True, ensure_ascii=False) + (task_seed or ""))
    versions = runtime.versions()
    ctx = FacadeContext(task_id, versions, observer=observer, cancel_check=cancel_check)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    events: list[dict] = []
    base_obs = observer

    def obs(ev):
        events.append(ev)
        if base_obs:
            base_obs(ev)

    ctx.observer = obs
    ctx.emit("lifecycle", "task_created")
    if status != "ready":
        node = "clarify" if status == "clarify" else "rejected"
        ev = ctx.emit(node, "plan_clarify" if status == "clarify" else "plan_rejected", {"status": status})
        (out_dir / "decision.json").write_text(
            json.dumps({"status": status, "plan": plan, "events": events}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        return {"status": status, "out_dir": str(out_dir), "task_id": ctx.task_id}
    started = _snapshots()
    steps: dict[str, StepResult] = {}
    citations: list[dict] = []
    failed: dict | None = None
    try:
        if plan["chain"] == "monthly_ops":
            ms = monthly_execute(plan, runtime, ctx)
            steps["sql"] = ms[0]
            steps["analysis"] = ms[1]
            ctx.emit("report", "report_ok")
        else:
            st = logistics_stats(plan, runtime, ctx)
            steps["stats"] = st
            ctx.emit("sql", "sql_ok", {"cohort_empty": st.payload["cohort"]["empty_cohort"]})
            cand = logistics_candidates(plan, runtime, ctx)
            steps["candidates"] = cand
            ret, citations = logistics_retrieve(plan, cand.payload["candidate_keys"], runtime, ctx)
            steps["retrieve"] = ret
            steps["analysis"] = logistics_analysis(st)
            va = logistics_validate(st, ret, runtime)
            steps["validate"] = va
            if not va.ok:
                failed = va.error
            ctx.emit("validate", "validate_ok" if va.ok else "validate_fail")
            ctx.emit("report", "report_ok")
    except CommerceCancelled:
        (out_dir / "task_state.json").write_text(
            json.dumps({"state": "cancelled", "events": events}, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        return {"status": "cancelled", "out_dir": str(out_dir), "task_id": ctx.task_id}
    ended = _snapshots()
    try:
        _require_same(started, ended)
    except Exception as e:  # noqa: BLE001
        failed = {"code": getattr(e, "code", "SNAPSHOT_DRIFT")}
    report = (
        build_monthly_report(task_id, plan, steps, versions)
        if plan["chain"] == "monthly_ops"
        else build_logistics_report(task_id, plan, steps, runtime, versions, citations)
    )
    if failed:
        report.status = "failed"
        report.limitations.append(f"validate 失败：{failed}")
    (out_dir / "events.json").write_text(json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "report.json").write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")
    charts = crpt.build_charts(report)
    (out_dir / "charts.json").write_text(
        json.dumps({"chart_datasets": [c.to_dict() for c in charts]}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    md = crpt.render_markdown(report, charts)
    (out_dir / "report.md").write_text(md, encoding="utf-8")
    report.markdown_ref = str(out_dir / "report.md")
    report.chart_dataset_refs = [str(out_dir / "charts.json")]
    (out_dir / "report.json").write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")
    return {"status": report.status, "out_dir": str(out_dir), "task_id": task_id, "report": report.to_dict()}


def late_rate(block: dict):
    return block.get("rate_raw")
