# -*- coding: utf-8 -*-
"""M5-04 commerce 业务图真实节点（所有权：agent/commerce/nodes.py）。

六真实节点：Planner / SQL / 候选RAG / Analysis / EvidenceValidator / Report。
- 复用 02 已批分步协议（commerce_facade 函数直接组合；不调用 run_plan 黑盒、
  不一节点完成全部再补虚假进度、不重复查询两遍充事件）；
- 节点开始/工具调用/结束从实际执行路径发安全事件（commerce_m5/task_event@1）；
- observer/cancel_check/资源工厂经 config.configurable 注入（preflight D1 实证），
  绝不入 state；checkpoint state 仅业务数据/引用/版本/安全错误；
- 取消在节点边界（ctx.checkpoint）/有界远端调用后生效（不强停远端服务）；
- 错误 fail-closed：SQL/RAG/引用/快照/版本任一失败不出成功报告。
注意：本文件不用 `from __future__ import annotations`——LangGraph 1.0.9 对 config 参数
做原始标注比对，字符串化标注会导致 RunnableConfig 注入失效（本机实测）。
"""
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO / "services"), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
import commerce_facade as cf  # noqa: E402
import commerce_reports as crpt  # noqa: E402
import monthly_analysis as ma  # noqa: E402
from langchain_core.runnables import RunnableConfig  # noqa: E402  config 注入要求此标注
from m4_llm_client import mask_secrets  # noqa: E402

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

REPORT_STATUS_LEGAL = ("complete_verified", "partial_with_limitations", "failed")

# ---- 资源工厂默认表：真实已批函数；测试可经 config.configurable["fns"] 覆写单条 ----
def default_fns() -> dict:
    return {
        "logistics_stats": cf.logistics_stats,
        "logistics_candidates": cf.logistics_candidates,
        "logistics_retrieve": cf.logistics_retrieve,
        "logistics_analysis": cf.logistics_analysis,
        "logistics_validate": cf.logistics_validate,
        "build_monthly_report": cf.build_monthly_report,
        "build_logistics_report": cf.build_logistics_report,
        "build_charts": crpt.build_charts,
        "render_markdown": crpt.render_markdown,
        "snapshot": cf._snapshots,          # 02 run_plan 同源快照（只读文件）
        "require_same": cf._require_same,   # 02 run_plan 同源前后一致校验
        "kb_load_state": None,              # 延迟 import commerce_knowledge（见 kb_reload）
        "monthly_answer": None,             # 默认 runtime.analyzer.answer（见 sql_node）
    }


def _cfgres(config: dict | None) -> dict:
    """config.configurable 资源（facade_ctx/runtime/fns/start_snapshot/...）。"""
    return (config or {}).get("configurable") or {}


def _fns(config: dict | None) -> dict:
    res = _cfgres(config)
    base = res.get("fns") or default_fns()
    return base


def _safe_code_of(e: BaseException) -> str:
    """code 仅安全标量：str 型 e.code 或异常类名（ROOT-M5-04-ERROR-MASK；
    不能把未知 SDK 对象当 code——对象经 getattr 取出的非 str 一律降级类名）。"""
    code = getattr(e, "code", None)
    return code if isinstance(code, str) and code else type(e).__name__


def _safe_error(code: str, node: str, detail: str) -> dict:
    """安全错误：类型/状态/必要路径；掩码后截断，不含凭据/SDK 对象 repr。"""
    if not isinstance(code, str) or not code:
        code = "NODE_ERROR"  # 防御：非 str code 一律降级固定标量
    return {"code": code[:40], "node": node,
             "detail_masked": mask_secrets(str(detail))[:240]}


def _step_from(d: dict) -> cc.StepResult:
    """state 内 StepResult dict → StepResult（重建；不重查不重算）。"""
    return cc.StepResult(step=d["step"], ok=d["ok"], payload=d.get("payload") or {},
                          error=d.get("error"), elapsed_ms=d.get("elapsed_ms") or 0.0)


# =========================================================================
# KB 版本接缝适配层（execute 第6条：不改 02 源码；kb_version 由已验证 pointer 取得）
# =========================================================================
def kb_provenance_from(runtime_kb_state: Any, planner_kb: dict | None,
                       knowledge: Any = None) -> tuple[dict, list, dict | None]:
    """由实际已验证 runtime.kb_state.pointer 及 Planner 知识 provenance 取版本标识。

    返回 (provenance, limitations, mismatch_error)：
    - 主源=pointer（01 load_state 三方一致才算已验证）；未知仍 None 并明确局限；
    - 双源并存且 kb_version 不一致 → KB_VERSION_MISMATCH（错版数据不得混入知识引用）；
    - 双源一致 → source="runtime.pointer+planner.knowledge"；单源 → source 注明并记录局限。
    """
    limitations: list[str] = []
    pointers: list[tuple[str, dict]] = []
    if isinstance(runtime_kb_state, dict):
        ptr = runtime_kb_state.get("pointer")
        if isinstance(ptr, dict) and ptr.get("kb_version"):
            pointers.append(("runtime.pointer", ptr))
        elif runtime_kb_state.get("not_ready") is not None:
            limitations.append("CommerceRuntime.kb_state 未就绪（01 load_state 失败，如实记录）")
    if knowledge is not None:
        st = getattr(knowledge, "state", None)
        ptr = st.get("pointer") if isinstance(st, dict) else None
        if isinstance(ptr, dict) and ptr.get("kb_version"):
            pointers.append(("planner.knowledge", ptr))
    prov = {"kb_version": None, "release_seq": None, "manifest_sha256": None,
             "dataset_id": None, "data_version": None, "source": None}
    mismatch = None
    if not pointers:
        limitations.append("kb_version 未知：无已验证 pointer（不伪装已知版本）；"
                            "知识引用语义参考面在此环境下不可核版本")
        return prov, limitations, None
    if len(pointers) == 2 and pointers[0][1].get("kb_version") != pointers[1][1].get("kb_version"):
        mismatch = {"code": "KB_VERSION_MISMATCH",
                     "detail_masked": (f"runtime={pointers[0][1].get('kb_version')} vs "
                                        f"planner={pointers[1][1].get('kb_version')}")}
        return prov, limitations, mismatch
    src, ptr = pointers[0]
    prov = {"kb_version": ptr.get("kb_version"), "release_seq": ptr.get("release_seq"),
             "manifest_sha256": ptr.get("manifest_sha256"),
             "dataset_id": ptr.get("dataset_id"), "data_version": ptr.get("data_version"),
             "source": "+".join(s for s, _ in pointers)}
    if len(pointers) == 1:
        limitations.append(f"kb_version 仅 {src} 单源可核（另一源不可用；已如实记录）")
    if planner_kb and planner_kb.get("status") == "failed":
        limitations.append(f"Planner KB 检索失败（fail-closed 不回查旧库）：code={planner_kb.get('code')}")
    elif planner_kb and planner_kb.get("status") == "not_connected":
        limitations.append("Planner KB 未接入：知识引用无语义参考（注册表权威面不受影响）")
    return prov, limitations, None


def kb_reload_check(prov: dict, kb_load_state) -> dict | None:
    """validator 节点：重读 01 load_state，与规划期 provenance 核前后一致。"""
    if not prov.get("kb_version"):
        return None  # 规划期即未知 → 无锚可比（局限已在 kb_limitations 记录）
    try:
        st = kb_load_state()
    except Exception as e:  # noqa: BLE001 — KnowledgeNotReady 等：版本面从可用变不可用=漂移
        return {"code": "KB_VERSION_DRIFT",
                 "detail_masked": f"load_state 重读失败 code={getattr(e, 'code', type(e).__name__)}"}
    ptr = st.get("pointer") or {}
    for k in ("kb_version", "release_seq", "manifest_sha256"):
        if ptr.get(k) != prov.get(k):
            return {"code": "KB_VERSION_DRIFT",
                     "detail_masked": f"{k}: {prov.get(k)} -> {ptr.get(k)}"}
    return None


def _runtime_versions(runtime: Any, prov: dict, start_snapshot: dict | None) -> dict:
    """报告 versions：02 runtime.versions() 基础 + pointer 修复 kb_version + snapshot 补 d6。"""
    versions: dict
    if hasattr(runtime, "versions"):
        versions = dict(runtime.versions() or {})
    else:
        idx = getattr(getattr(runtime, "retriever", None), "mapping_state", {}) or {}
        versions = {"kb_version": None, "corpus_version": idx.get("corpus_version"),
                     "index_version": idx.get("index_version"), "d6_data_version": None}
    versions["kb_version"] = prov.get("kb_version")            # 接缝修复：02 versions() 的 kb_version
    if prov.get("release_seq") is not None:                     # 缺口由已验证 pointer 取得
        versions["kb_release_seq"] = prov.get("release_seq")
    if prov.get("manifest_sha256"):
        versions["kb_manifest_sha256"] = prov.get("manifest_sha256")
    if isinstance(start_snapshot, dict) and isinstance(start_snapshot.get("d6"), dict):
        versions["d6_data_version"] = start_snapshot["d6"].get("active_data_version")
    return versions


# =========================================================================
# 节点 1：Planner（03 真实 CommercePlanner：KB+LLM draft+锚定+00 闸）
# =========================================================================
def planner_node(state: dict, *, config: RunnableConfig | None = None) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    planner = res.get("planner")
    ctx.checkpoint("planner")
    t0 = time.perf_counter()
    ctx.emit("planner", "node_start", {"question_chars": len(state.get("question_raw") or "")})
    try:
        outcome = planner.plan_question(state["question_raw"])
    except cf.CommerceCancelled:
        raise
    except Exception as e:  # noqa: BLE001 — ROOT-M5-04-ERROR-MASK：规划器意外异常不冒泡裸对象，
        # 结构化安全失败（掩码正文+安全标量 code），由条件边路由 failed 终态
        elapsed = (time.perf_counter() - t0) * 1000
        ctx.emit("planner", "plan_failed", {"code": _safe_code_of(e)})
        record = res.get("run_record") or {}
        record.setdefault("node_timings", {})["planner_ms"] = round(elapsed, 1)
        return {"plan": {}, "plan_status": "failed",
                 "planner_error": {"code": _safe_code_of(e),
                                    "detail_masked": mask_secrets(str(e))[:300]},
                 "planner_counters": {"elapsed_ms": round(elapsed, 1)},
                 "kb_provenance": {}, "kb_limitations": [], "versions": {}}
    elapsed = (time.perf_counter() - t0) * 1000
    trace = outcome.get("trace") or {}
    record = res.get("run_record") or {}
    record["planner_trace"] = trace                      # 私有思考不入 state；trace 走 run_record
    record.setdefault("node_timings", {})["planner_ms"] = round(elapsed, 1)
    counters = dict(trace.get("counters") or {})
    counters["elapsed_ms"] = round(elapsed, 1)

    # KB 版本接缝：runtime pointer + planner provenance（此处在规划完成后即可核一致）
    prov, kb_limits, mismatch = kb_provenance_from(
        getattr(res.get("runtime"), "kb_state", None), trace.get("kb"), res.get("knowledge"))
    if mismatch:
        return {"plan_status": "failed",
                 "planner_counters": counters,
                 "kb_limitations": kb_limits,
                 "error": _safe_error(mismatch["code"], "planner", mismatch["detail_masked"])}
    versions = _runtime_versions(res.get("runtime"), prov, res.get("start_snapshot"))
    ctx.versions = versions                              # 后续事件/报告带可核版本
    record["kb_provenance"] = prov
    record["versions"] = versions

    status = outcome.get("status")
    if status == "failed":
        err = outcome.get("error") or {}
        ctx.emit("planner", "plan_failed", {"code": str(err.get("code", ""))[:40]})
        return {"plan": {}, "plan_status": "failed", "planner_error": err,
                 "planner_counters": counters, "kb_provenance": prov,
                 "kb_limitations": kb_limits, "versions": versions}
    plan = outcome.get("plan") or {}
    etype = {"ready": "plan_planned", "clarify": "plan_clarify",
              "unsupported": "plan_rejected"}.get(status, "plan_failed")
    ctx.emit("planner", etype, {"plan_id": plan.get("plan_id"), "chain": plan.get("chain"),
                                  "intent": plan.get("intent"), "status": status})
    return {"plan": plan, "plan_status": status, "planner_error": None,
             "planner_counters": counters, "kb_provenance": prov,
             "kb_limitations": kb_limits, "versions": versions}


# =========================================================================
# monthly 键路由（02 monthly_execute 同语义；键固有范围映射，不静默忽略用户条件）
# =========================================================================
def _resolve_monthly_key(plan: dict, runtime: Any) -> str:
    params = plan["params"]
    key = params.get("d07_question_key")
    if key is None:
        months = params.get("months") or []
        wanted = set(months)
        candidates = []
        for k, q in ma.QUESTION_CATALOG.items():
            p = q.get("params", {})
            got = {v for v in p.values() if isinstance(v, str) and len(v) == 7 and v[4] == "-"}
            if wanted and wanted <= got:
                if cf.intent_of(runtime, k) == plan["intent"]:
                    candidates.append(k)
        if len(candidates) == 1:
            key = candidates[0]
        elif len(candidates) == 0:
            raise cc.CommerceRefused("MONTH_NOT_IN_CATALOG", f"months={months}")
        else:
            raise cc.CommerceRefused("AMBIGUOUS_MONTH_KEYS", ",".join(candidates))
    else:
        if cf.intent_of(runtime, key) != plan["intent"]:
            raise cc.CommerceRefused("KEY_INTENT_MISMATCH", key)
    return key


# =========================================================================
# 节点 2：SQL（monthly=受控目录键真实执行；logistics=cohort/counts 真实 SQL）
# =========================================================================
def sql_node(state: dict, *, config: RunnableConfig | None = None) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    runtime = res["runtime"]
    fns = _fns(config)
    plan = state["plan"]
    ctx.checkpoint("sql")
    t0 = time.perf_counter()
    ctx.emit("sql", "node_start", {"chain": plan.get("chain")})
    try:
        if plan["chain"] == "monthly_ops":
            key = _resolve_monthly_key(plan, runtime)
            ctx.checkpoint("sql")
            answer_fn = fns.get("monthly_answer") or (lambda k: runtime.analyzer.answer(k))
            answer_res = answer_fn(key)
            elapsed = (time.perf_counter() - t0) * 1000
            step = cc.StepResult(
                step="sql", ok=True,
                payload={"question_key": key,
                          "executions": [{"sql_sha256": cf._sha_text(x.get("sql", "")),
                                           "columns": x.get("columns"),
                                           "row_count": len(x.get("rows") or []),
                                           "elapsed_ms": x.get("elapsed_ms")}
                                          for x in answer_res.executions],
                          "metrics_used": answer_res.metrics_used,
                          "exclusions": answer_res.exclusions},
                elapsed_ms=elapsed)
            # 可序列化分析源一次产出（02 _monthly_analysis_payload 同源；analysis 节点不重查）
            monthly_result = cf._monthly_analysis_payload(answer_res)
            ctx.emit("sql", "sql_ok", {"question_key": key,
                                        "executions": len(answer_res.executions)})
            steps = dict(state.get("steps") or {})
            steps["sql"] = step.to_dict()
            return {"steps": steps, "monthly_result": monthly_result}
        # logistics：02 分步函数直接组合（真实 SQL；候选/检索在 retrieve 节点）
        st = fns["logistics_stats"](plan, runtime, ctx)
        ctx.emit("sql", "sql_ok", {"cohort_empty": st.payload["cohort"]["empty_cohort"]})
        elapsed = (time.perf_counter() - t0) * 1000
        st.elapsed_ms = st.elapsed_ms or elapsed
        steps = dict(state.get("steps") or {})
        steps["stats"] = st.to_dict()
        return {"steps": steps}
    except cf.CommerceCancelled:
        raise
    except cc.CommerceRefused as e:
        ctx.emit("sql", "sql_fail", {"code": e.code})
        return {"error": _safe_error(e.code, "sql", e.detail)}
    except Exception as e:  # noqa: BLE001 — fail-closed，安全类型/状态
        ctx.emit("sql", "sql_fail", {"code": type(e).__name__[:40]})
        return {"error": _safe_error(_safe_code_of(e),
                                      "sql", str(e))}


# =========================================================================
# 节点 3：候选/RAG（logistics；六重审计失败整链失败）
# =========================================================================
def retrieve_node(state: dict, *, config: RunnableConfig | None = None) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    runtime = res["runtime"]
    fns = _fns(config)
    plan = state["plan"]
    ctx.checkpoint("retrieve")
    t0 = time.perf_counter()
    ctx.emit("retrieve", "node_start", {"chain": plan.get("chain")})
    try:
        cand = fns["logistics_candidates"](plan, runtime, ctx)
        ctx.emit("retrieve", "candidates_ok", {"n": cand.payload.get("n")})
        ret, citations = fns["logistics_retrieve"](
            plan, cand.payload["candidate_keys"], runtime, ctx)
        steps = dict(state.get("steps") or {})
        steps["candidates"] = cand.to_dict()
        steps["retrieve"] = ret.to_dict()
        ctx.emit("retrieve", "node_ok", {"returned": ret.payload.get("returned"),
                                          "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)})
        return {"steps": steps, "citations": citations}
    except cf.CommerceCancelled:
        raise
    except cc.CommerceRefused as e:
        ctx.emit("retrieve", "retrieve_fail", {"code": e.code})
        return {"error": _safe_error(e.code, "retrieve", e.detail)}
    except Exception as e:  # noqa: BLE001 — ReportAuditFailed（坏引用）等真实 fail-closed
        ctx.emit("retrieve", "retrieve_fail", {"code": getattr(e, "code", None) or type(e).__name__})
        return {"error": _safe_error(_safe_code_of(e),
                                      "retrieve", str(e))}


# =========================================================================
# 节点 4：Analysis（monthly 消费 monthly_result 不重查；logistics 确定性分析）
# =========================================================================
def analysis_node(state: dict, *, config: RunnableConfig | None = None) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    plan = state["plan"]
    fns = _fns(config)
    ctx.checkpoint("analysis")
    t0 = time.perf_counter()
    ctx.emit("analysis", "node_start", {"chain": plan.get("chain")})
    try:
        steps = dict(state.get("steps") or {})
        if plan["chain"] == "monthly_ops":
            payload = dict(state.get("monthly_result") or {})
            req = plan["params"].get("metrics_monthly") or []
            # B6：requested/resolved 两列由同一可信映射单独计算（02 monthly_execute 同源）
            payload["requested_metrics_aliases"] = req
            payload["requested_metrics_resolved_ids"] = cc.resolve_monthly_metrics(
                req, plan["intent"])
            payload["actual_metric_ids_produced"] = list(
                ma.METRIC_BY_INTENT.get(plan["intent"], []))
            payload["metrics_note"] = ("D07 键固定产出全部实际 ID（上下文完整输出）；"
                                        "请求别名映射分列，不把未请求/未支持指标偷换含义")
            step = cc.StepResult(step="analysis", ok=True, payload=payload,
                                  elapsed_ms=(time.perf_counter() - t0) * 1000)
        else:
            step = fns["logistics_analysis"](_step_from(steps["stats"]))
        steps["analysis"] = step.to_dict()
        ctx.emit("analysis", "analysis_ok")
        return {"steps": steps}
    except cf.CommerceCancelled:
        raise
    except cc.CommerceRefused as e:
        ctx.emit("analysis", "analysis_fail", {"code": e.code})
        return {"error": _safe_error(e.code, "analysis", e.detail)}
    except Exception as e:  # noqa: BLE001
        ctx.emit("analysis", "analysis_fail", {"code": type(e).__name__[:40]})
        return {"error": _safe_error(_safe_code_of(e),
                                      "analysis", str(e))}


# =========================================================================
# 节点 5：EvidenceValidator（前后快照整链 + KB 版本漂移 + oracle/引用审计）
# =========================================================================
def validate_node(state: dict, *, config: RunnableConfig | None = None) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    runtime = res["runtime"]
    fns = _fns(config)
    plan = state["plan"]
    prov = state.get("kb_provenance") or {}
    ctx.checkpoint("validate")
    t0 = time.perf_counter()
    ctx.emit("validate", "node_start", {"chain": plan.get("chain")})
    problems: list[dict] = []
    try:
        # 1) 报告级前后快照覆盖整链（02 run_plan 同源 _snapshots/_require_same）
        ended = fns["snapshot"]()
        try:
            fns["require_same"](res.get("start_snapshot") or {}, ended)
        except Exception as e:  # noqa: BLE001 — ReportAuditFailed(SNAPSHOT_DRIFT) 等
            problems.append(_safe_error(getattr(e, "code", None) or "SNAPSHOT_DRIFT",
                                         "validate", str(e)))
        res.setdefault("run_record", {})["snapshot_end"] = ended
        # 2) KB 版本漂移：重读 01 load_state 与规划期 provenance 核前后一致
        kb_load = fns.get("kb_load_state")
        if kb_load is None:
            import commerce_knowledge as _ck
            kb_load = _ck.load_state
        drift = kb_reload_check(prov, kb_load)
        if drift:
            problems.append(drift)
        steps = dict(state.get("steps") or {})
        # 3) 链特定证据校验
        if plan["chain"] == "logistics_bad_review":
            va = fns["logistics_validate"](_step_from(steps["stats"]),
                                            _step_from(steps["retrieve"]), runtime)
            steps["validate"] = va.to_dict()
            if not va.ok:
                problems.append(_safe_error((va.error or {}).get("code", "VALIDATE_FAILED"),
                                             "validate", json.dumps(va.error or {})[:200]))
        else:
            if not steps.get("sql", {}).get("ok"):
                problems.append(_safe_error("MONTHLY_SQL_NOT_OK", "validate", "steps.sql.ok!=true"))
            steps["validate"] = cc.StepResult(
                step="validate", ok=not problems,
                payload={"oracle_all_match": None,
                          "citations_ok": None,
                          "note": "monthly：无评论证据需求（00 R2）；校验=快照一致+KB 版本一致+SQL 步成功"},
                error=None).to_dict()
        if problems:
            ctx.emit("validate", "validate_fail",
                      {"codes": [p["code"] for p in problems]})
            return {"steps": steps, "error": problems[0]}
        ctx.emit("validate", "validate_ok",
                  {"elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)})
        return {"steps": steps}
    except cf.CommerceCancelled:
        raise
    except Exception as e:  # noqa: BLE001
        ctx.emit("validate", "validate_fail", {"code": type(e).__name__[:40]})
        return {"error": _safe_error(_safe_code_of(e),
                                      "validate", str(e))}


# =========================================================================
# 报告链机械校验（数据/图表/源引用全部通过才成功；不通过=REPORT_CHAIN_INVALID）
# =========================================================================
def validate_report_chain(report: dict, charts: list, citations: list,
                          task_id: str) -> list[str]:
    problems: list[str] = []
    if report.get("contract") != "commerce_m5/report_chart@1":
        problems.append("report contract mismatch")
    if report.get("task_id") != task_id:
        problems.append("report.task_id != caller task_id")
    if report.get("status") not in REPORT_STATUS_LEGAL:
        problems.append(f"illegal report status={report.get('status')}")
    if not isinstance(report.get("data_versions"), dict):
        problems.append("data_versions not dict")
    for s in report.get("sql_refs") or []:
        if not _SHA256_RE.match(str(s.get("sha256") or "")):
            problems.append("sql_refs sha256 format invalid")
    for c in charts:
        if c.get("contract") != "commerce_m5/report_chart@1":
            problems.append("chart contract mismatch")
        if c.get("task_id") != task_id:
            problems.append("chart.task_id != caller task_id")
        if c.get("type") not in ("bar", "line", "table"):
            problems.append(f"illegal chart type={c.get('type')}")
        if not isinstance(c.get("series"), list) or not c.get("series"):
            problems.append("chart series empty")
        if not (c.get("source") or {}).get("dataset_ref"):
            problems.append("chart source.dataset_ref missing")
    if report.get("chain") == "logistics_bad_review" and citations:
        for cit in citations:
            if not _SHA256_RE.match(str(cit.get("content_sha256") or "")):
                problems.append("citation content_sha256 invalid")
                break
    return problems


# =========================================================================
# 节点 6：Report（既有 builder 直接组合；同 task_id；同源 charts/markdown）
# =========================================================================
def report_node(state: dict, *, config: RunnableConfig | None = None) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    runtime = res["runtime"]
    fns = _fns(config)
    plan = state["plan"]
    task_id = state["task_id"]
    ctx.checkpoint("report")
    t0 = time.perf_counter()
    ctx.emit("report", "node_start", {"chain": plan.get("chain")})
    try:
        steps = {k: _step_from(v) for k, v in (state.get("steps") or {}).items()}
        versions = state.get("versions") or ctx.versions
        if plan["chain"] == "monthly_ops":
            rep = fns["build_monthly_report"](task_id, plan, steps, versions)
        else:
            rep = fns["build_logistics_report"](task_id, plan, steps, runtime, versions,
                                                 state.get("citations") or [])
        charts = fns["build_charts"](rep)
        md = fns["render_markdown"](rep, charts)
        report_d = rep.to_dict()
        charts_d = [c.to_dict() for c in charts]
        problems = validate_report_chain(report_d, charts_d, state.get("citations") or [],
                                          task_id)
        if problems:
            ctx.emit("report", "report_fail", {"problems": len(problems)})
            return {"error": _safe_error("REPORT_CHAIN_INVALID", "report",
                                          "; ".join(problems[:6]))}
        # 报告成功前提：validate 节点存在且通过（fail-closed 双保险）
        vstep = (state.get("steps") or {}).get("validate")
        if plan["chain"] == "logistics_bad_review" and (not vstep or not vstep.get("ok")):
            ctx.emit("report", "report_fail", {"problems": 1})
            return {"error": _safe_error("VALIDATE_NOT_OK", "report", "steps.validate.ok!=true")}
        ctx.emit("report", "report_ok",
                  {"status": report_d.get("status"),
                   "charts": len(charts_d),
                   "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)})
        return {"report": report_d, "charts": charts_d, "markdown": md}
    except cf.CommerceCancelled:
        raise
    except Exception as e:  # noqa: BLE001
        ctx.emit("report", "report_fail", {"code": type(e).__name__[:40]})
        return {"error": _safe_error(_safe_code_of(e),
                                      "report", str(e))}
