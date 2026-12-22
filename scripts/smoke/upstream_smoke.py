"""D01 B-01（root 精确路线版）：经原 agent.main_agent.get_main_agent 取真实图并 astream，
factory 包装注入受限工具 + 末尾 MarkdownOnlyGuard；真实临时 SQLite 优先（<=120s 硬超时），
挂起时按 root 授权覆盖 MemorySaver（隔离配置，不宣称完整 API/持久化链已通过）。

证据：运行时 get_main_agent/包装器调用次数、AIMessage 工具调用、同 tool_call_id ToolMessage
及成功结果、最后非空 AI 响应、由原 generate_markdown 生成（smoke 不 write_text 伪造）、
UUID 目录防混入、非空/token/路径/hash 校验。异常留日志、退出非 0。
"""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import json
import os
import sys
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from langchain.agents.middleware import AgentMiddleware  # noqa: E402  # 本机实测：hooks=wrap_*/awrap_*（类级探测）

for line in (REPO / ".env").read_text(encoding="utf-8", errors="replace").splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

OUTD = REPO / "docs" / "implementation" / "D01"
TRIAL_TIMEOUT = 120  # root: 每试验 <=120s 硬超时
FIXED_FILENAME = "upstream_framework_smoke.md"
UNIQUE_TOKEN = "D01FW-9027"
FIXED_TASK = (
    "指标定义：交付订单数＝按 order_status='delivered' 的 order_id 去重计数，按订单下单日期统计；"
    "不计取消或未交付订单；不得把订单明细（items）或支付（payments）记录当作订单数。"
    "请调用 generate_markdown 工具生成 Markdown 说明文件：filename='upstream_framework_smoke.md'，"
    "path 参数留空；内容须包含该定义、唯一标记 D01FW-9027 与今天日期。"
    "不要搜索网络、不要查询数据库、不要调用 PDF 转换；完成后用一句话确认。"
)
FIXED_SYSTEM = "你是 CommerceAgent 数据助手；只允许使用工具 generate_markdown 生成 Markdown 文件。"
MAX_TOOL_CALLS = 3


def log_line(msg):
    print(msg, flush=True)


class MarkdownOnlyGuard(AgentMiddleware):  # 正式子类（框架按类探测钩子；实测签名）
    """双钩白名单：模型侧仅暴露 generate_markdown；工具侧拒绝其余工具并校验参数。"""

    def __init__(self, allowed_dir: Path):
        super().__init__()
        self.allowed_dir = Path(allowed_dir).resolve()
        self.calls = 0
        self.blocked = []
        self.guard_name = "MarkdownOnlyGuard"  # AgentMiddleware.name 为只读 property

    # --- 模型调用侧：request.tools 过滤（ModelRequest.tools 字段，实测签名） ---
    async def awrap_model_call(self, request, handler):
        kept_names, dropped_names = [], []
        tools = list(request.tools or [])
        kept = []
        for t in tools:
            nm = getattr(t, "name", "?")
            if nm == "generate_markdown":
                kept.append(t)
                kept_names.append(nm)
            else:
                dropped_names.append(nm)
        req2 = request
        try:
            req2.tools = kept
        except Exception:
            if hasattr(req2, "model_copy"):
                req2 = req2.model_copy(update={"tools": kept})
            else:
                req2 = dataclasses.replace(req2, tools=kept)
        self.last_model_filter = {"kept": kept_names, "dropped": dropped_names, "frozen_fallback": req2 is not request}
        return await handler(req2)

    # --- 工具调用侧：拒绝其余工具；校验 filename/path/目标目录/次数 ---
    # 请求契约（本机实测）：ToolCallRequest = {tool_call: {name,args,id}, tool, state, runtime}
    async def awrap_tool_call(self, request, handler):
        from langchain_core.messages import ToolMessage

        self.calls += 1
        tc = getattr(request, "tool_call", None) or {}
        name = tc.get("name") or getattr(getattr(request, "tool", None), "name", None)
        args = tc.get("args") or {}

        def blocked(reason: str) -> ToolMessage:
            self.blocked.append(
                {
                    "call": self.calls,
                    "name": name,
                    "reason": reason,
                    "args_head": json.dumps(args, ensure_ascii=False)[:120],
                }
            )
            return ToolMessage(
                content=f"BLOCKED_BY_D01_GUARD: {reason}", tool_call_id=tc.get("id") or "", name=str(name)
            )

        if self.calls > MAX_TOOL_CALLS:
            return blocked("工具调用次数超限（上限 3）")
        if name != "generate_markdown":
            return blocked("仅允许 generate_markdown（DeepAgents 内建 task/filesystem 等一律拒绝）")
        if args.get("filename") != FIXED_FILENAME:
            return blocked("filename 不符")
        if args.get("path"):
            return blocked("path 必须为空")
        target = (self.allowed_dir / FIXED_FILENAME).resolve()
        if self.allowed_dir not in target.parents and target != self.allowed_dir:
            return blocked("目标越出 UUID 测试目录")
        return await handler(request)


async def run_trial(kind: str, checkpointer_override: bool, outdir: Path) -> dict:
    """kind='sqlite'（真实临时 SQLite）或 'memory'（root 授权覆盖）。"""
    from langgraph.checkpoint.memory import MemorySaver

    import agent.main_agent as ma

    ev = {
        "trial": kind,
        "outdir": str(outdir),
        "checkpoint_db": str(ma.checkpoint_db_path),
        "get_main_agent_calls": 0,
        "wrapper_factory_calls": 0,
        "events": [],
    }

    # [步骤2] 保存原 factory 引用并替换模块属性（计数包装器；调用真实原 factory）
    orig_factory = ma.create_deep_agent
    guard_holder = {}

    def wrapper_factory(*a, **kw):
        ev["wrapper_factory_calls"] += 1
        kw["tools"] = [__import__("tools.markdown_tools", fromlist=["generate_markdown"]).generate_markdown]
        kw["subagents"] = []
        kw["system_prompt"] = FIXED_SYSTEM
        guard = MarkdownOnlyGuard(outdir)
        guard_holder["guard"] = guard
        # prepend：guard 在最外层——下游（deepagents FilesystemMiddleware）收到的是
        # 内链转换后的 ToolMessage|Command；BLOCKED 时返回同形 ToolMessage（非裸 str）
        mws = [guard] + [m for m in (kw.get("middleware") or []) if type(m).__name__ != "MarkdownOnlyGuard"]
        kw["middleware"] = mws
        if checkpointer_override:
            kw["checkpointer"] = MemorySaver()
            ev["events"].append(
                "wrapper: checkpointer 覆盖为 MemorySaver（root 授权隔离配置；默认 SQLite 业务路径仍是已知未验/问题）"
            )
        return orig_factory(**kw)

    ma.create_deep_agent = wrapper_factory

    # [步骤2] get_main_agent 计数包装
    orig_gma = ma.get_main_agent

    async def counting_get_main_agent():
        ev["get_main_agent_calls"] += 1
        return await orig_gma()

    ma.get_main_agent = counting_get_main_agent

    # [步骤1] checkpoint 指向本试验 mkdtemp/UUID 目录（不写原 data/checkpoints.db）
    ma.checkpoint_db_path = outdir / "checkpoints_smoke.db"

    tok = None
    exit_status = "completed"
    t0 = time.time()
    try:
        # [步骤5] 会话上下文 → UUID 测试目录（resolve 后）
        from api.context import reset_session_context, set_session_context

        tok = set_session_context(str(outdir.resolve()))

        # [步骤2] 真实原函数取图
        agent = await asyncio.wait_for(counting_get_main_agent(), timeout=TRIAL_TIMEOUT)

        # [步骤6] 真实图 astream；记录节点/工具调用/ToolMessage/最终 AI 响应
        config = {"configurable": {"thread_id": f"d01_{kind}_{uuid.uuid4().hex[:8]}"}}
        tool_msgs = []
        final_ai = ""
        usage = None

        async def consume():
            nonlocal final_ai, usage
            async for chunk in agent.astream({"messages": [{"role": "user", "content": FIXED_TASK}]}, config=config):
                for node, state in chunk.items():
                    if not isinstance(state, dict):
                        continue
                    msgs = state.get("messages")
                    if not isinstance(msgs, list):
                        continue
                    for m in msgs:
                        ctype = type(m).__name__
                        if ctype == "AIMessage":
                            for tc in getattr(m, "tool_calls", None) or []:
                                ev["events"].append(
                                    {
                                        "node": node,
                                        "ai_tool_call": tc.get("name"),
                                        "tool_call_id": tc.get("id"),
                                        "args_keys": sorted((tc.get("args") or {}).keys()),
                                    }
                                )
                            um = getattr(m, "usage_metadata", None)
                            if um and node != "tools":
                                usage = um
                            c = getattr(m, "content", None)
                            if c and not getattr(m, "tool_calls", None):
                                final_ai = str(c)
                        elif ctype == "ToolMessage":
                            c_str = str(getattr(m, "content", ""))
                            tool_msgs.append(
                                {
                                    "tool_call_id": getattr(m, "tool_call_id", None),
                                    "name": getattr(m, "name", None),
                                    "content": c_str[:400],
                                    "status": getattr(m, "status", "success"),
                                }
                            )

        try:
            await asyncio.wait_for(consume(), timeout=TRIAL_TIMEOUT)
        except TimeoutError:
            exit_status = f"timeout>{TRIAL_TIMEOUT}s（只停本测试协程；子进程由外层硬超时兜底）"

        guard_obj = guard_holder.get("guard")
        if guard_obj is not None:
            guard_calls = guard_obj.calls
            guard_blocked = guard_obj.blocked
            guard_filter = getattr(guard_obj, "last_model_filter", None)
        else:
            guard_calls, guard_blocked, guard_filter = 0, [], None
        ev["guard"] = {"calls": guard_calls, "blocked": guard_blocked, "model_filter": guard_filter}
        ev["tool_messages"] = tool_msgs
        ev["final_ai_head"] = final_ai[:200]
        ev["final_ai_chars"] = len(final_ai)
        ev["usage_metadata"] = usage
        ev["latency_seconds"] = round(time.time() - t0, 1)

        # [步骤6] 产物校验：由原 generate_markdown 生成（本 smoke 从不 write_text 该文件）
        md = outdir / FIXED_FILENAME
        md_ok = md.exists() and md.stat().st_size > 0
        body = md.read_text(encoding="utf-8", errors="replace") if md_ok else ""
        ev["artifact"] = {
            "path": str(md),
            "exists": md_ok,
            "bytes": md.stat().st_size if md_ok else 0,
            "sha256": hashlib.sha256(md.read_bytes()).hexdigest() if md_ok else None,
            "token_found": ("D01FW-9027" in body) if md_ok else False,
            "written_by_smoke": False,
        }
        ai_ids = set()
        gm_called = False
        for e in ev["events"]:
            if not isinstance(e, dict):
                continue  # 事件列表亦含字符串注记（reset/覆盖说明），仅比对 dict 事件
            if e.get("ai_tool_call") == "generate_markdown":
                gm_called = True
                ai_ids.add(e.get("tool_call_id"))
        gm_toolmsg = any(
            t["name"] == "generate_markdown"
            and t["tool_call_id"] in ai_ids
            and t["status"] != "error"
            and "已成功生成" in t.get("content", "")
            for t in tool_msgs
        )
        guard_effective = guard_calls >= 1 and (guard_filter or {}).get("kept") == ["generate_markdown"]
        ev["success"] = bool(
            exit_status == "completed"
            and gm_called
            and gm_toolmsg
            and final_ai.strip()
            and md_ok
            and ev["artifact"]["token_found"]
            and guard_effective
        )
        ev["success_rule"] = (
            "astream 完成 + AIMessage generate_markdown 调用 + 同 id ToolMessage 成功 + "
            "最后非空 AI 响应 + 原工具产物非空/含标记/hash 在案（smoke 未伪造）"
        )
    except Exception as exc:
        exit_status = f"exception: {type(exc).__name__}: {str(exc)[:200]}"
        ev["success"] = False
    finally:
        # [步骤5] reset 上下文；关闭原函数创建的临时 SQLite 连接
        try:
            if tok is not None:
                from api.context import reset_session_context

                reset_session_context(tok)
        except Exception as exc:
            ev["events"].append(f"reset_session_context err: {type(exc).__name__}: {str(exc)[:120]}")
        try:
            conn = getattr(ma, "_checkpoint_conn", None)
            if conn is not None:
                close = getattr(conn, "close", None)
                if asyncio.iscoroutinefunction(getattr(conn, "close", None)) or asyncio.iscoroutine(close):
                    await asyncio.wait_for(close(), timeout=20)
                else:
                    rc = close()
                    if asyncio.iscoroutine(rc):
                        await asyncio.wait_for(rc, timeout=20)
                ev["events"].append("temp sqlite connection closed")
                ma._checkpoint_conn = None
        except Exception as exc:
            ev["events"].append(f"close conn err: {type(exc).__name__}: {str(exc)[:120]}")
        ev["exit_status"] = exit_status
    return ev


async def main_async() -> int:
    import agent.main_agent as ma  # [步骤1] 原模块

    BUSINESS_CHECKPOINT_DEFAULT = str(ma.checkpoint_db_path)  # B-06：原业务默认路径（仅记录）
    trials = []
    overall = False

    # 试1：真实临时 SQLite（root 要求先试；<=120s）
    d1 = Path(tempfile.mkdtemp(prefix="d01_up_sqlite_")) / uuid.uuid4().hex
    d1.mkdir(parents=True, exist_ok=True)
    ma._main_agent = None
    ma._checkpointer = None
    ma._checkpoint_conn = None
    ev1 = await asyncio.wait_for(run_trial("sqlite", False, d1), timeout=TRIAL_TIMEOUT + 30)
    ev1["checkpoint_db_path_before_patch_original"] = BUSINESS_CHECKPOINT_DEFAULT
    ev1["checkpoint_db_actual"] = str((d1 / "checkpoints_smoke.db").resolve())  # 恢复属性前捕获的实际生效路径
    trials.append(ev1)
    log_line(
        f"[sqlite] exit={ev1['exit_status']} success={ev1['success']} "
        f"gma={ev1['get_main_agent_calls']} wrap={ev1['wrapper_factory_calls']}"
    )

    # 试2：SQLite 挂起（已有 review/诊断证据）→ root 授权 MemorySaver 覆盖
    d2 = Path(tempfile.mkdtemp(prefix="d01_up_mem_")) / uuid.uuid4().hex
    d2.mkdir(parents=True, exist_ok=True)
    ma._main_agent = None
    ma._checkpointer = None
    ma._checkpoint_conn = None
    ev2 = await asyncio.wait_for(run_trial("memory", True, d2), timeout=TRIAL_TIMEOUT + 30)
    ev2["checkpoint_db_path_before_patch_original"] = BUSINESS_CHECKPOINT_DEFAULT
    ev2["checkpoint_db_actual_inherited"] = str((d1 / "checkpoints_smoke.db").resolve())  # 继承自试1 的模块值
    ev2["checkpoint_db_actual_note"] = (
        "本 trial 已由 wrapper 覆盖 checkpointer=MemorySaver，继承的临时 SQLite 文件非其活跃 saver"
    )
    trials.append(ev2)
    log_line(
        f"[memory] exit={ev2['exit_status']} success={ev2['success']} "
        f"gma={ev2['get_main_agent_calls']} wrap={ev2['wrapper_factory_calls']}"
    )

    active = ev2 if ev2["success"] else (ev1 if ev1["success"] else ev2)
    overall = ev1["success"] or ev2["success"]
    result = {
        "executed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "model": os.environ.get("LLM_QWEN_MAX", ""),
        "engine_python": sys.executable,
        "engine": "原 agent.main_agent.get_main_agent（factory 包装注入）+ 真实 deepagents 图 astream",
        "packages": {
            "deepagents": _ver("deepagents"),
            "langchain": _ver("langchain"),
            "langchain-core": _ver("langchain-core"),
            "langgraph": _ver("langgraph"),
            "langgraph-checkpoint-sqlite": _ver("langgraph-checkpoint-sqlite"),
            "aiosqlite": _ver("aiosqlite"),
        },
        "route_note": (
            "经原 get_main_agent 函数（factory 包装注入受限工具+末尾 MarkdownOnlyGuard）取真实图并 astream；"
            "run_deep_agent 外壳与 /api/task HTTP 层未执行（避免写 repo 业务现场）——该边界如实声明，"
            "不宣称完整业务入口/持久化链已通过；default SQLite 业务路径仍是已知未验/问题"
        ),
        "trials": trials,
        "active_trial": active["trial"],
        "success": overall,
        "success_rule": (
            "真实图 astream + AIMessage generate_markdown 调用 + 同 tool_call_id ToolMessage 成功 + "
            "最后非空 AI 响应 + 原 generate_markdown 产物校验（UUID 目录、非空、token、hash）"
        ),
    }
    (OUTD / "upstream_smoke_log.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    md = Path(active.get("artifact", {}).get("path") or "") if active.get("artifact") else None
    if md and md.exists():
        body = md.read_text(encoding="utf-8", errors="replace")
        prov = (
            f"\n\n---\n\n> 来源：原上游 deepagents 图内 generate_markdown 于 "
            f"{result['executed_at']} 生成（trial={active['trial']}；"
            f"engine={result['engine_python']}）；sha256={active['artifact']['sha256']}。"
            "D01 smoke 复制留存。"
        )
        (OUTD / "upstream_smoke_result.md").write_text(body + prov, encoding="utf-8")
    return 0 if overall else 1


def _ver(pkg):
    try:
        import importlib.metadata as md

        return md.version(pkg)
    except Exception:
        return None


def main() -> int:
    try:
        return asyncio.run(main_async())
    except TimeoutError:
        print("HARD-TIMEOUT: 本测试子进程超时退出（不影响其它进程）", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
