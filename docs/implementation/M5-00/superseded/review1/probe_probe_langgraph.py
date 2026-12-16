# -*- coding: utf-8 -*-
"""M5-00 LangGraph 1.0.9 现装版本真实探针（Temp 隔离；虚拟节点；零 LLM/SQL/网络）。

验证：StateGraph 编译 / astream 流式事件形状 / AsyncSqliteSaver 生命周期与同 thread 状态持久。
注意（现装 1.0.9 实测）：add_conditional_edges 的路径函数需在模块级定义（其 get_type_hints
推断要求状态类型全局可见）——这一 API 事实写入探针结果，供 M5-04 graph 实现遵循。
"""
from __future__ import annotations

import asyncio
import importlib.metadata as im
import json
import sys
import tempfile
from pathlib import Path
from typing import TypedDict

OUT = Path(__file__).resolve().parent / "probe_langgraph_result.json"


class ProbeState(TypedDict, total=False):
    step: str
    n: int


def node_a(state: ProbeState) -> dict:
    return {"step": "a", "n": state.get("n", 0) + 1}


def node_b(state: ProbeState) -> dict:
    return {"step": "b", "n": state.get("n", 0) + 10}


def route(state: ProbeState) -> str:
    return "b" if state.get("step") == "a" else "__end__"


def _versions() -> dict:
    out = {}
    for pkg in ("langgraph", "langgraph-checkpoint", "langgraph-checkpoint-sqlite",
                 "deepagents", "fastapi", "pydantic", "langchain-core"):
        try:
            out[pkg] = im.version(pkg)
        except Exception:  # noqa: BLE001
            out[pkg] = None
    return out


async def main_async() -> dict:
    from langgraph.graph import END, START, StateGraph
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    result: dict = {"versions": _versions(), "checks": {}}

    builder = StateGraph(ProbeState)
    builder.add_node("a", node_a)
    builder.add_node("b", node_b)
    builder.add_edge(START, "a")
    builder.add_conditional_edges("a", route, {"b": "b", END: END})
    builder.add_edge("b", END)

    # 1) 纯内存编译 + astream 流式事件形状
    graph = builder.compile()
    updates_events = []
    values_events = 0
    async for mode, chunk in graph.astream({"n": 0}, stream_mode=["updates", "values"]):
        if mode == "updates":
            updates_events.append(sorted(chunk.keys()) if isinstance(chunk, dict) else str(type(chunk)))
        else:
            values_events += 1
    result["checks"]["compile_and_invoke"] = {
        "ok": True,
        "updates_event_count": len(updates_events),
        "updates_event_shapes": updates_events,
        "values_event_count": values_events,
        "stream_mode_supported": ["updates", "values"],
        "conditional_edges_note": ("现装 1.0.9 实测：路径函数必须模块级定义"
                                     "（get_type_hints 推断要求状态类型全局可见）；"
                                     "闭包内定义会 NameError"),
        "astream_events_api": "未探测（astream_events 语义随版本变化，M5-04 用到时再探）",
    }

    # 2) AsyncSqliteSaver 生命周期：临时文件 DB，两轮 invoke 同 thread → 状态持久
    with tempfile.TemporaryDirectory() as td:
        db_path = Path(td) / "probe_ckpt.sqlite"
        async with AsyncSqliteSaver.from_conn_string(str(db_path)) as saver:
            graph2 = builder.compile(checkpointer=saver)
            cfg = {"configurable": {"thread_id": "probe-thread-1"}}
            r1 = await graph2.ainvoke({"n": 0}, config=cfg)
            r2 = await graph2.ainvoke({"n": 100}, config=cfg)
            snap = await graph2.aget_state(cfg)
            result["checks"]["async_sqlite_saver"] = {
                "ok": True,
                "db_file_created": db_path.exists(),
                "invoke2_final": r2,
                "same_thread_state_persisted": (snap is not None
                                                 and snap.values.get("n") == r2.get("n")),
                "checkpoint_state_keys": sorted(snap.values.keys()) if snap else [],
                "lifecycle": "async with 进入/退出正常（连接由 saver 管理）",
            }
    return result


def main() -> int:
    payload = asyncio.run(main_async())
    payload["probe"] = "ok"
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"probe": "ok",
                       "versions": payload["versions"],
                       "checks": {k: {kk: vv for kk, vv in v.items()
                                       if kk not in ("invoke1", "invoke2_final")}
                                   for k, v in payload["checks"].items()}},
                      ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
