# -*- coding: utf-8 -*-
"""M5-04 commerce 业务图（所有权：agent/commerce/graph.py）。

LangGraph 1.0.9 显式 StateGraph：
    START → planner ─(ready)→ sql ─(monthly)→ analysis ─→ validate ─(ok)→ report → END
                     │(clarify/unsupported/failed→END)   │(logistics)→ retrieve ─→↑
    条件路由函数全部模块级（00 探针：闭包路径函数 NameError；preflight H1 同形实证）。

- 入口接受调用方已有 task_id：plan 事件/报告/所有 ChartDataset 全链沿用，不重哈希；
- 支持调用方传 checkpointer/thread_id/runtime/observer/cancel_check（供 05 持久化任务层）；
- checkpoint state 仅业务数据（graph_state.CommerceGraphState；资源在 config.configurable）；
- 当前 CLI 用独立 SQLite 文件实测，不接旧聊天 checkpoint。
"""
from __future__ import annotations

import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO / "services"), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

from langgraph.graph import END, START, StateGraph  # noqa: E402

from agent.commerce.graph_state import STATE_FIELDS, CommerceGraphState  # noqa: E402
from agent.commerce.nodes import (default_fns,  # noqa: E402
                                   planner_node, report_node, retrieve_node,
                                   sql_node, analysis_node, validate_node)
from commerce_facade import CommerceCancelled, CommerceRuntime, FacadeContext  # noqa: E402
from m4_llm_client import mask_secrets  # noqa: E402


def _safe_mech_error(e: BaseException, node: str, fallback_code: str | None = None) -> dict:
    """图机制/入口/post 异常出口的安全摘要（ROOT-M5-04-ERROR-MASK）：
    code 仅安全标量（str 型 e.code > 出口语义码 > 类名）；正文经既有 mask_secrets，
    禁止未知 SDK 对象 repr/__dict__ 与未遮蔽异常文本入 state/event/decision/artifact。"""
    code = getattr(e, "code", None)
    if not isinstance(code, str) or not code:
        code = fallback_code or type(e).__name__
    return {"code": code[:40], "node": node,
             "detail_masked": mask_secrets(str(e))[:200]}


def _entry_failed(task_id: str, error: dict, record: dict, events: list,
                  out_dir, started_at: str, t0: float) -> dict:
    """ROOT-M5-04-ENTRYFAIL：入口资源初始化失败的稳定出口——结构化 failed decision +
    安全落盘 artifacts（即使带 out_dir），不因错误处理路径自身崩溃。"""
    decision = {"status": "failed", "task_id": task_id, "plan_id": None, "chain": None,
                 "intent": None, "report_status": None, "kb_version": None,
                 "kb_limitations": [], "error": error, "planner_error": None,
                 "cancelled_at_node": None, "node_sequence": [],
                 "event_count": len(events), "versions": {},
                 "started_at_utc": started_at, "ended_at_utc": _utc_now(),
                 "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)}
    return _finalize(None, decision, events, record, out_dir, {}, task_id,
                     elapsed=decision["elapsed_ms"])


# ---- 条件路由（模块级；闭包会 NameError——00 探针结论） ----
def route_planner(state: dict) -> str:
    return {"ready": "ready", "clarify": "clarify", "unsupported": "unsupported",
             "failed": "failed"}.get(state.get("plan_status"), "failed")


def route_sql(state: dict) -> str:
    if state.get("error"):
        return "failed"
    chain = (state.get("plan") or {}).get("chain")
    return {"monthly_ops": "monthly", "logistics_bad_review": "logistics"}.get(chain, "failed")


def route_retrieve(state: dict) -> str:
    return "failed" if state.get("error") else "ok"


def route_analysis(state: dict) -> str:
    return "failed" if state.get("error") else "ok"


def route_validate(state: dict) -> str:
    return "failed" if state.get("error") else "ok"


def build_graph(*, checkpointer=None, name: str = "commerce_m5_graph"):
    """显式 StateGraph 组装；monthly 不走 retrieve（不走不需要的评论），logistics 全链。"""
    g = StateGraph(CommerceGraphState)
    g.add_node("planner", planner_node)
    g.add_node("sql", sql_node)
    g.add_node("retrieve", retrieve_node)
    g.add_node("analysis", analysis_node)
    g.add_node("validate", validate_node)
    g.add_node("report", report_node)
    g.add_edge(START, "planner")
    g.add_conditional_edges("planner", route_planner,
                             {"ready": "sql", "clarify": END,
                              "unsupported": END, "failed": END})
    g.add_conditional_edges("sql", route_sql,
                             {"monthly": "analysis", "logistics": "retrieve", "failed": END})
    g.add_conditional_edges("retrieve", route_retrieve, {"ok": "analysis", "failed": END})
    g.add_conditional_edges("analysis", route_analysis, {"ok": "validate", "failed": END})
    g.add_conditional_edges("validate", route_validate, {"ok": "report", "failed": END})
    g.add_edge("report", END)
    return g.compile(checkpointer=checkpointer, name=name)


def graph_structure(app) -> dict:
    """实际生成的节点/边（含 mermaid；来源=编译图对象，非手写文档）。"""
    g = app.get_graph()
    nodes = sorted({n.name for n in g.nodes.values() if getattr(n, "name", None)})
    edges = []
    for e in g.edges:
        edges.append({"source": e.source, "target": e.target,
                       "conditional": bool(getattr(e, "conditional", False)),
                       "label": getattr(e, "label", None) or
                                getattr(e, "data", None) or ""})
    out = {"nodes": nodes, "edges": edges, "node_count": len(nodes), "edge_count": len(edges)}
    try:
        out["mermaid"] = g.draw_mermaid()
    except Exception:  # noqa: BLE001 — mermaid 渲染失败不阻断结构证据
        out["mermaid"] = None
    return out


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def initial_state(question_raw: str, task_id: str) -> dict:
    """全字段显式复位（同 thread_id 重入时不吃旧 checkpoint 残留）。"""
    return {"task_id": task_id, "question_raw": question_raw,
             "plan": {}, "plan_status": "pending", "planner_error": None,
             "planner_counters": {}, "kb_provenance": {}, "kb_limitations": [],
             "versions": {}, "monthly_result": None, "steps": {}, "citations": [],
             "error": None, "report": None, "charts": None, "markdown": None,
             "decision": None}


def reopen_checkpoint_state(sqlite_path: str | Path, thread_id: str) -> dict:
    """独立 SQLite checkpoint 关闭重开可读证据（preflight F1 同流程；get_state 属编译图）。"""
    import sqlite3 as _s3
    from langgraph.checkpoint.sqlite import SqliteSaver
    conn = _s3.connect(str(sqlite_path), check_same_thread=False)
    try:
        saver = SqliteSaver(conn)
        app = build_graph(checkpointer=saver)
        snap = app.get_state({"configurable": {"thread_id": thread_id}})
        values = getattr(snap, "values", None) or {}
        report = values.get("report") or {}
        return {"thread_id": thread_id,
                 "state_keys": sorted(values.keys()),
                 "task_id": values.get("task_id"),
                 "plan_status": values.get("plan_status"),
                 "report_status": report.get("status") if report else None,
                 "has_report": bool(report),
                 "steps": sorted((values.get("steps") or {}).keys()),
                 "created_at": str(getattr(snap, "created_at", "") or "")}
    finally:
        conn.close()


def run_commerce_graph(question_raw: str, task_id: str | None, *,
                       runtime: Any = None, planner: Any = None, knowledge: Any = None,
                       checkpointer=None, thread_id: str | None = None,
                       observer=None, cancel_check=None, fns: dict | None = None,
                       app=None, out_dir: str | Path | None = None) -> dict:
    """业务图入口（05 持久化任务层可注入 runtime/checkpointer/thread_id/observer）。

    - task_id 必须由调用方提供（05 建 queued 任务后接入；不重哈希为另一 ID）；
    - 返回 {"status", "task_id", "decision", "final_state", "events", "out_dir"}；
    - 真实 fail-closed：SQL/RAG/引用/快照/KB 版本任一失败不出成功报告。
    """
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("task_id 必须由调用方提供（非空字符串；05 queued 任务同 ID 接图）")
    task_id = task_id.strip()
    started_at = _utc_now()
    t0 = time.perf_counter()
    record: dict = {"planner_trace": None, "kb_provenance": None, "versions": None,
                     "node_timings": {}, "node_sequence": [], "kb_note": None}
    events: list[dict] = []
    merged_fns = default_fns()
    if fns:
        merged_fns.update(fns)
    if runtime is None:
        try:
            runtime = CommerceRuntime.create()
        except Exception as e:  # noqa: BLE001 — ROOT-M5-04-ENTRYFAIL：资源初始化失败=结构化可诊断 failed
            return _entry_failed(task_id, _safe_mech_error(e, "entry", "RESOURCE_INIT_FAILED"),
                                  record, events, out_dir, started_at, t0)
    kb_note = None
    if knowledge is None and planner is None:
        try:
            import commerce_knowledge as _ck
            knowledge = _ck.CommerceKnowledge()
        except Exception as e:  # noqa: BLE001 — KB 未就绪不阻断统计链；记录局限
            kb_note = f"CommerceKnowledge 初始化失败（fail-closed 不回查旧库）：" \
                       f"code={getattr(e, 'code', type(e).__name__)}"
    if planner is None:
        try:
            from agent.commerce.planner import CommercePlanner
            planner = CommercePlanner(knowledge=knowledge)
        except Exception as e:  # noqa: BLE001 — ROOT-M5-04-ENTRYFAIL：规划器构造失败同面处理
            return _entry_failed(task_id, _safe_mech_error(e, "entry", "RESOURCE_INIT_FAILED"),
                                  record, events, out_dir, started_at, t0)
    record["kb_note"] = kb_note

    def obs(ev: dict) -> None:
        events.append(ev)
        if observer:
            observer(ev)

    start_snapshot = None
    versions0: dict = {}
    try:
        start_snapshot = merged_fns["snapshot"]()
        d6 = start_snapshot.get("d6") if isinstance(start_snapshot, dict) else None
        versions0 = {"kb_version": None, "corpus_version": None, "index_version": None,
                      "d6_data_version": (d6 or {}).get("active_data_version")}
    except Exception as e:  # noqa: BLE001 — ROOT-M5-04-ENTRYFAIL：起跑前快照不可取=环境不可核，
        # fail-closed 且必须稳定返回（不得因 final=None 自身崩溃）
        decision = {"status": "failed", "task_id": task_id,
                     "error": _safe_mech_error(e, "entry", "SNAPSHOT_UNAVAILABLE"),
                     "started_at_utc": started_at, "ended_at_utc": _utc_now()}
        return _finalize(None, decision, events, record, out_dir, {}, task_id,
                          elapsed=(time.perf_counter() - t0) * 1000)

    ctx = FacadeContext(task_id, versions0, observer=obs, cancel_check=cancel_check)
    config = {"configurable": {"facade_ctx": ctx, "runtime": runtime, "planner": planner,
                                "knowledge": knowledge, "start_snapshot": start_snapshot,
                                "fns": merged_fns, "run_record": record}}
    if checkpointer is not None:
        config["configurable"]["thread_id"] = thread_id or task_id
    graph_app = app if app is not None else build_graph(checkpointer=checkpointer)

    istate = initial_state(question_raw, task_id)
    node_sequence: list[str] = []
    final: dict = dict(istate)
    error_info: dict | None = None
    cancelled_at: str | None = None
    try:
        for chunk in graph_app.stream(istate, config=config, stream_mode="updates"):
            for node_name, delta in (chunk or {}).items():
                if node_name in ("__start__", "__end__") or delta is None:
                    continue
                node_sequence.append(node_name)
                record["node_sequence"] = list(node_sequence)
                if isinstance(delta, dict):
                    final.update(delta)
        # checkpoint 存在时以编译图 get_state 复核终态（probe F1/G2 同源；双保险）
        if checkpointer is not None:
            snap = graph_app.get_state(config)
            values = getattr(snap, "values", None)
            if isinstance(values, dict) and values:
                final = values
    except CommerceCancelled:
        cancelled_at = events[-1]["node"] if events else "unknown"
    except Exception as e:  # noqa: BLE001 — 图机制错误（非业务链错误）fail-closed（ROOT-M5-04-ERROR-MASK）
        error_info = _safe_mech_error(e, "graph")  # code=str(e.code) 或类名
    ended_snapshot = None
    if final.get("steps"):
        try:
            ended_snapshot = merged_fns["snapshot"]()
            merged_fns["require_same"](start_snapshot, ended_snapshot)
            record["snapshot_end"] = ended_snapshot
        except Exception as e:  # noqa: BLE001 — 运行后漂移兜底（validate 已主检；同脱敏纪律）
            error_info = _safe_mech_error(e, "post", "SNAPSHOT_DRIFT")
            if isinstance(final.get("report"), dict):
                final["report"] = None  # 漂移即撤销成功报告面
    status = _final_status(final, error_info, cancelled_at)
    decision = {"status": status, "task_id": task_id,
                 "plan_id": (final.get("plan") or {}).get("plan_id"),
                 "chain": (final.get("plan") or {}).get("chain"),
                 "intent": (final.get("plan") or {}).get("intent"),
                 "report_status": (final.get("report") or {}).get("status"),
                 "kb_version": (final.get("kb_provenance") or {}).get("kb_version"),
                 "kb_limitations": final.get("kb_limitations") or [],
                 "error": error_info or final.get("error"),
                 "planner_error": final.get("planner_error"),
                 "cancelled_at_node": cancelled_at,
                 "node_sequence": node_sequence, "event_count": len(events),
                 "versions": final.get("versions") or ctx.versions,
                 "started_at_utc": started_at, "ended_at_utc": _utc_now(),
                 "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)}
    final["decision"] = {k: decision[k] for k in decision}
    return _finalize(graph_app, decision, events, record, out_dir, final, task_id,
                      elapsed=decision["elapsed_ms"])


def _final_status(final: dict, error_info: dict | None, cancelled_at: str | None) -> str:
    if cancelled_at:
        return "cancelled"
    if error_info or final.get("error"):
        return "failed"
    plan_status = final.get("plan_status")
    if plan_status in ("clarify", "unsupported", "failed"):
        return plan_status
    if final.get("report"):
        return str((final.get("report") or {}).get("status") or "failed")
    return "failed"


def _finalize(graph_app, decision: dict, events: list, record: dict, out_dir, final,
              task_id: str, *, elapsed: float) -> dict:
    if out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        _write_run_artifacts(out_dir, decision, events, record, final, task_id,
                              graph_app=graph_app)
    return {"status": decision["status"], "task_id": task_id, "decision": decision,
             "final_state": final, "events": events,
             "out_dir": str(out_dir) if out_dir else None}


def _write_run_artifacts(out_dir: Path, decision: dict, events: list, record: dict,
                          final, task_id: str, *, graph_app) -> None:
    final = final if isinstance(final, dict) else {}  # ROOT-M5-04-ENTRYFAIL：错误路径自身防御
    plan = final.get("plan") or {}
    if plan:
        (out_dir / "plan.json").write_text(
            json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "decision.json").write_text(
        json.dumps(decision, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "events.json").write_text(
        json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "trace.json").write_text(
        json.dumps({"task_id": task_id, "run_record": record}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    report = final.get("report")
    charts = final.get("charts")
    if report and charts is not None:
        (out_dir / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        (out_dir / "charts.json").write_text(
            json.dumps({"chart_datasets": charts}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        (out_dir / "report.md").write_text(final.get("markdown") or "", encoding="utf-8")
        # 写盘后回填 refs 并重写 report.json（02 run_plan 同语义：markdown/chart refs）
        report = dict(report)
        report["markdown_ref"] = str(out_dir / "report.md")
        report["chart_dataset_refs"] = [str(out_dir / "charts.json")]
        (out_dir / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if graph_app is not None:
        (out_dir / "graph_structure.json").write_text(
            json.dumps(graph_structure(graph_app), ensure_ascii=False, indent=1),
            encoding="utf-8")
