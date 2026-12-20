# -*- coding: utf-8 -*-
"""U1-05 统一运行时（所有权：services/unified_runtime.py，新文件）。

真实接线面（全部为既有已批组件的运行期使用，零改动）：
- ConversationSession（会话持久化+owner 预算绑定+CLARIFY-PERMIT）；
- build_supervisor_for_turn（真实 Supervisor 工厂路由，mode="supervisor"）；
- research_compiled_subagent / knowledge_compiled_subagent（web_research / 知识编译子层）；
- GlobalExecutionDispatcher(capacity=2)（进程内容量恒 2；存储租约为并发正确性
  权威——未来多进程先改存储租约，不以进程内 2 冒充跨进程 2）；
- CommerceAnalysisCapability（require_turn_budget=True；可选 model_override 默认
  None，真实测试可传用户授权的 glm-5.4）；
- unified_fact_guard / unified_response（回复守卫：核心数字仅来自已验证 FactRef，
  知识/网页证据独立保存+era/claim_type 分类）；
- agent.unified.catalog_ext（用户 turn13 授权键随 U1 对话路径注册）。

thread_id ↔ conversation_id 持久别名映射：legacy thread_id=带连字符 uuid4()，
不可直接充当 conv_[0-9a-f]{32}——本模块维护 sqlite 持久映射（支持重启恢复）。
NF2 承接：任务状态面透出 error_message_masked（脱敏真实原因，含
INTERRUPTED_ON_STARTUP 等底层码的真实原因）。

阻塞边界（本模块修订）：ConversationSession.ask() 为同步调用，API 层经
anyio.to_thread 调用本模块（事件循环零阻塞）；本层另加墙钟硬界（daemon 线程
+join 界）：任一 turn 超过「截止+宽限」仍未返回 → 诚实超时回执（在途 daemon
线程如实标注不可强制瞬停，随进程生命周期收尾），API 绝不无限悬挂；未预期异常
一律转诚实错误回执（错误码+脱敏详情），不以 500 包装真实业务失败。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from langchain.agents.middleware.types import AgentMiddleware
import threading as _threading


class _PhaseCapExceeded(Exception):
    """U2-04 turn31：两阶段硬帽/整批校验失败的结构化诚实终止（零新IO）。

    code=具体拒绝码（实例属性，_honest_error/探针断言面）；message=同串。"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code
import sqlite3
import threading
import time
import uuid
import contextvars
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in (__import__("sys").path):
        __import__("sys").path.insert(0, _p)

from unified_commerce_adapter import CommerceAnalysisCapability  # noqa: E402
from unified_dispatcher import GlobalExecutionDispatcher  # noqa: E402

from agent.unified import budget as UB  # noqa: E402
from agent.unified import catalog_ext  # noqa: E402
from agent.unified.contract import new_conversation_id  # noqa: E402
from agent.unified.conversation import ConversationSession  # noqa: E402

ALIAS_DB_NAME = "unified_thread_alias.sqlite"

# MC-07E：本 turn 的不可变 bundle snapshot（每 ask 在自己的 _run_bounded 线程内 set；
# 同一 turn 内 commerce/knowledge/mixed/supervisor/evidence 读同一份；无全局会话 pin）。
# ContextVar 定义在 commerce_bundle_runtime（specialists 也读，避免循环导入）。
from commerce_bundle_runtime import TURN_SNAPSHOT as _TURN_SNAPSHOT  # noqa: E402


class _MetricReportHandled(Exception):
    """MC-07E：内部信号——metric_surface_v1 报告已由已签 project_metric_facts 处理，旧投影块跳过。"""
# 墙钟硬界宽限（截止到期后仍给守卫/落盘收尾的余量；不是第二套截止语义）
_BOUND_GRACE_S = 45.0
# dispatcher 观测白名单（绝不把内部 space/SDK 对象泄进 API 响应）
_OBS_KEYS = ("task_id", "conversation_id", "submit_seq", "enqueued_at_utc",
              "dispatched", "runner_entered", "runner_exited",
              "runner_entered_at", "runner_exited_at",
              "worker_future_done", "worker_future_done_at_mono",
              "future_exception", "released", "release_reason",
              "released_at", "released_at_mono", "state_at_release",
              "worker_submit_seq", "submit_error", "compensation")
_URL_RE = re.compile(r"https?://[^\s)」』\"'<>，。；]+")
# 叙述数字授权集提取（与 unified_response._NUMBER_RE 同模式；research fetch 证据用）
_NUMBER_TOKEN_RE = re.compile(r"-?\d+\.\d+|-?\d{4,}")


KNOWLEDGE_AGENT_NAME = "business_knowledge_agent"


def _wrap_knowledge_subagent(spec: dict, capture: dict) -> dict:
    """包装 business_knowledge_agent runnable：原样调用（不增加模型/检索/重试），
    捕获其返回 state 的 kb_result / kb_error 供本轮答复确定性呈现。其它子层原样。"""
    if not isinstance(spec, dict) or spec.get("name") != KNOWLEDGE_AGENT_NAME \
            or "runnable" not in spec:
        return spec
    inner = spec["runnable"]

    def _cap(result):
        if isinstance(result, dict) and ("kb_result" in result or "kb_error" in result):
            capture["last"] = {"kb_result": result.get("kb_result"),
                               "kb_error": bool(result.get("kb_error"))}
        return result

    class _Cap:
        def invoke(self, state, config=None, **k):
            return _cap(inner.invoke(state, config, **k) if config is not None
                        else inner.invoke(state, **k))

        async def ainvoke(self, state, config=None, **k):
            r = await (inner.ainvoke(state, config, **k) if config is not None
                       else inner.ainvoke(state, **k))
            return _cap(r)

        def __getattr__(self, n):
            return getattr(inner, n)

    out = dict(spec)
    out["runnable"] = _Cap()
    return out


def _KnowledgeCaptureMiddleware(capture: dict):
    """最外层中间件：知识 task 的 ToolMessage 返回时，把 tool_call_id 与刚捕获的知识
    结果关联（本轮真实调用证明；非用户/父模型可伪造）。零拦截、零放行。"""
    from langchain.agents.middleware.types import AgentMiddleware

    class _M(AgentMiddleware):
        @staticmethod
        def _link(tc, got):
            capture["by_call_id"][str(tc.get("id"))] = got

        def wrap_tool_call(self, request, handler):
            tc = getattr(request, "tool_call", None) or {}
            is_kb = tc.get("name") == "task" and \
                (tc.get("args") or {}).get("subagent_type") == KNOWLEDGE_AGENT_NAME
            if is_kb:
                capture["last"] = None        # 每次调用独立：只关联本次 handler 内捕获的结果
            r = handler(request)
            if is_kb:
                self._link(tc, capture["last"])
            return r

        async def awrap_tool_call(self, request, handler):
            tc = getattr(request, "tool_call", None) or {}
            is_kb = tc.get("name") == "task" and \
                (tc.get("args") or {}).get("subagent_type") == KNOWLEDGE_AGENT_NAME
            if is_kb:
                capture["last"] = None
            r = await handler(request)
            if is_kb:
                self._link(tc, capture["last"])
            return r

    return _M()


def _knowledge_delivery_from_messages(messages: list, capture: dict) -> dict | None:
    """由本轮消息与捕获生成 knowledge_delivery：
    - 仅接受 tool_call_id 无歧义且 target==business_knowledge_agent 的真实调用；
    - kb_result 缺失/异常/版本不可信 → ok=False（如实 partial），不编造条目。"""
    task_target_by_call_id: dict = {}
    id_targets: dict = {}
    for m in (messages or []):
        for tc in (getattr(m, "tool_calls", None) or []):
            if tc.get("name") == "task":
                cid = tc.get("id")
                tgt = (tc.get("args") or {}).get("subagent_type")
                if cid:
                    task_target_by_call_id[cid] = tgt
                    id_targets.setdefault(cid, set()).add(tgt)
    ambiguous = {c for c, ts in id_targets.items() if len(ts) > 1}
    kb_ids = [c for c, t in task_target_by_call_id.items()
              if t == KNOWLEDGE_AGENT_NAME and c not in ambiguous]
    if not kb_ids:
        return None
    got = [capture.get("by_call_id", {}).get(c) for c in kb_ids]
    got = [g for g in got if isinstance(g, dict)]
    if not got:
        return {"routed": True, "ok": False, "reason": "kb_result_missing_from_turn",
                "entries": []}
    if any(g.get("kb_error") for g in got):
        g = next(g for g in got if g.get("kb_error"))
        kr = g.get("kb_result") or {}
        return {"routed": True, "ok": False, "reason": "knowledge_subagent_failed",
                "error_code": kr.get("error"), "kb_version": kr.get("kb_version"),
                "dataset_id": kr.get("dataset_id"), "data_version": kr.get("data_version"),
                "degraded": kr.get("degraded"), "entries": []}
    # 合并本轮多次知识调用的条目（按 entry_id 去重；保持顺序）
    entries, seen, versions = [], set(), []
    for g in got:
        kr = g.get("kb_result") or {}
        versions.append((kr.get("kb_version"), kr.get("dataset_id"), kr.get("data_version")))
        for e in (kr.get("entries") or []):
            if not isinstance(e, dict):
                continue
            eid = e.get("entry_id")
            if not eid or eid in seen:
                continue
            seen.add(eid)
            entries.append({"entry_id": eid, "title": e.get("title"), "ktype": e.get("ktype"),
                            "text": str(e.get("text") or "")[:400],
                            "text_truncated": len(str(e.get("text") or "")) > 400})
    kb_version = versions[0][0] if versions else None
    version_consistent = all(v == versions[0] for v in versions)
    if not entries:
        return {"routed": True, "ok": False, "reason": "no_entries_returned",
                "kb_version": kb_version, "entries": []}
    if not kb_version or not version_consistent:
        return {"routed": True, "ok": False, "reason": "kb_version_untrusted",
                "kb_version": kb_version, "versions_seen": versions, "entries": []}
    return {"routed": True, "ok": True, "kb_version": kb_version,
            "dataset_id": versions[0][1], "data_version": versions[0][2],
            "entries": entries[:12], "entries_total": len(entries),
            "calls": len(kb_ids)}


def _extract_sub_summaries(messages: list) -> tuple:
    """U2-04 来源身份关联（纯函数抽取，行为与原内联循环一致）：
    从 supervisor 消息序列提取 (routed, sub_summaries, commerce_summary)。
    每条 sub_summary 附 _task_target_subagent_type=本 turn 实际 AI task
    tool_call_id→subagent_type 对应关系（framework 可能省略 ToolMessage.name，
    故以 tool_call_id 关联为准；缺失/未知 target 如实 None）。
    U2-04 turn27：重复/冲突 ID 歧义 fail-closed——同一非空 ID 被多个不同
    subagent_type 的 task 调用复用时（异常父模型场景；provider 原样保留 ID、
    框架未拒），该 ID 不可信：所有挂靠其上的 sub_summary 归属判 None 并标
    _task_id_ambiguous，不进入 trusted source/delivered/白名单（后项不覆盖
    前项授信）。同 ID 同 target 重复不视为歧义。零额外调用/全局状态。"""
    routed: list = []
    task_target_by_call_id: dict = {}
    id_targets: dict = {}
    for m in (messages or []):
        for tc in (getattr(m, "tool_calls", None) or []):
            if tc.get("name") == "task":
                routed.append((tc.get("args") or {}).get("subagent_type"))
                cid = tc.get("id")
                tgt = (tc.get("args") or {}).get("subagent_type")
                if cid:
                    task_target_by_call_id[cid] = tgt
                    id_targets.setdefault(cid, set()).add(tgt)
    ambiguous_ids = {cid for cid, ts in id_targets.items() if len(ts) > 1}
    sub_summaries: list[dict] = []
    summary = None
    for m in (messages or []):
        if type(m).__name__ == "ToolMessage":
            tid = getattr(m, "tool_call_id", None)
            target = task_target_by_call_id.get(tid)
            try:
                data = json.loads(str(m.content))
            except ValueError:
                continue
            if isinstance(data, dict):
                if tid in ambiguous_ids:
                    data["_task_target_subagent_type"] = None
                    data["_task_id_ambiguous"] = True
                else:
                    data["_task_target_subagent_type"] = target
                sub_summaries.append(data)
                if data.get("task_id"):
                    summary = data
    return routed, sub_summaries, summary


def _normalize_math_minus(text: str) -> str:
    """U2-04 turn35：用户可见生成正文层的数学负号等义归一（U+2212→ASCII '-'）。
    等义转换非变号；仅生成正文层、完整guard扫描前；确定性格式器边界不变；
    不处理未知数字/因果守卫语义。"""
    return (text or "").replace("\u2212", "-")


def _append_citation_footer(answer: str, sources: list[dict]) -> str:
    """U2-04：确定性引用脚注——已核来源的结构化引用以清晰标注的系统附块发布
    （非模型叙述捏造；内容=本请求 sources 原样字段），使引用可核且引用 token
    （发布日期/值/URL）在答文可见。零额外调用。"""
    if not sources:
        return answer
    # U3-03 候选3：总标题不把全部来源统称「已核」——local_verified 为已核本地文档，
    # web 为网页片段（是否同期/有无日期见各条目）。
    lines = ["", "", "【系统附：来源引用（本请求结构化 sources 原样发布；"
                     "local_verified=已核本地文档，web=网页片段）】"]
    for s in sources:
        if s.get("kind") == "local_verified":
            lines.append(f"- doc_id={s.get('doc_id')} | publisher={s.get('publisher')} | "
                          f"content_sha256={str(s.get('content_sha256'))[:24]}")
            lines.append(f"  original_url={s.get('original_url')} | archive_url={s.get('archive_url')}")
            lines.append(f"  published_at={s.get('published_at')} | updated_at={s.get('updated_at')} | "
                          f"event_period={s.get('event_period')} | retrieved_at={s.get('retrieved_at')}")
            for f in (s.get("facts") or []):
                lines.append(f"  fact: value={f.get('value')} unit={f.get('unit')} "
                              f"locator={f.get('locator')} | adjacent: {f.get('adjacent_column_note') or '-'}")
        elif s.get("kind") == "web":
            lines.append(f"- web: {s.get('url')} | title={s.get('title')} | "
                          f"published_date={s.get('published_date')}")
    return answer + "\n".join(lines)


class UnifiedRuntime:
    """统一 API 运行时（单进程/单 worker；容量 2 为进程内并发许可）。"""

    def __init__(self, conversations_root: str | Path, runtime_dir: str | Path,
                 *, model_name: str | None = None, dispatcher_capacity: int = 2,
                 runner=None):
        self.root = Path(conversations_root)
        self.runtime_dir = Path(runtime_dir)
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.model_name = model_name
        self.runner = runner   # 测试接缝（默认 None=真实 production_runner_v3）
        self.dispatcher = GlobalExecutionDispatcher(
            capacity=dispatcher_capacity, worker_idle_shutdown_s=2.0)
        self.capability = CommerceAnalysisCapability(
            self.root, require_turn_budget=True, model_override=model_name,
            dispatcher=self.dispatcher, runner=runner)
        self._alias_lock = threading.Lock()
        self._alias_db = self.runtime_dir / ALIAS_DB_NAME
        self._init_alias_db()
        self._sessions: dict[str, ConversationSession] = {}
        self._sessions_lock = threading.Lock()
        self._catalog_reg = catalog_ext.register_authorized_extensions()

    # ---- thread_id ↔ conversation_id 持久别名 ----
    def _init_alias_db(self) -> None:
        conn = sqlite3.connect(str(self._alias_db), isolation_level=None)
        try:
            conn.execute("""CREATE TABLE IF NOT EXISTS thread_alias (
                thread_id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL UNIQUE,
                created_at_utc TEXT NOT NULL DEFAULT (datetime('now')))""")
        finally:
            conn.close()

    def resolve_conversation(self, thread_id: str | None) -> tuple[str, bool]:
        """返回 (conversation_id, created)；thread_id 缺省生成 uuid4（带连字符，
        与 legacy 语义一致）并映射到新 conv_ 会话；映射持久（重启恢复）。"""
        tid = thread_id or str(uuid.uuid4())
        with self._alias_lock:
            conn = sqlite3.connect(str(self._alias_db), isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                row = conn.execute("SELECT conversation_id FROM thread_alias "
                                    "WHERE thread_id=?", (tid,)).fetchone()
                if row is not None:
                    return row["conversation_id"], False
                conv = new_conversation_id()
                conn.execute("INSERT INTO thread_alias(thread_id, conversation_id) "
                              "VALUES(?,?)", (tid, conv))
                return conv, True
            finally:
                conn.close()

    def conversation_exists(self, conversation_id: str) -> bool:
        return (self.root / conversation_id / "_system").is_dir()

    def _session(self, conversation_id: str) -> ConversationSession:
        with self._sessions_lock:
            s = self._sessions.get(conversation_id)
            if s is None:
                s = ConversationSession(self.root, conversation_id,
                                         capability=self.capability,
                                         model_name=self.model_name,
                                         orchestrator=self._orchestrate_turn)
                s.knowledge_factory = self._knowledge_factory
                self._sessions[conversation_id] = s
            return s

    def _knowledge_factory(self, budget, deadline):
        from agent.unified.specialists import knowledge_compiled_subagent
        # MC-07E：按本 turn bundle identity 隔离知识（kb514 → 已签 V2 reader；legacy → 旧 CommerceKnowledge）；
        # 缓存键=namespace:pin_sha256，两会话不同 bundle 不串 KB；kb514 未发布 → 如实 notready（fail-closed）
        snap = _TURN_SNAPSHOT.get(None)
        # MC-07E/revision3 R2-B2：同一 factory 路径兼容两个 namespace——legacy 与 kb514 均在本 turn 内 preload 并以
        # 完整 identity（namespace:pin_sha256）登记（此前 legacy 跳过 preload → 工具按完整身份查不到 → 实际 0 次检索）。
        # 不回退全局当前 pin、不删 owner 身份；kb514 未发布 → knowledge_for_snapshot 抛 → 上层结构化拒绝（检索前）。
        if snap is not None:
            from commerce_bundle_runtime import knowledge_for_snapshot
            knowledge_for_snapshot(snap)
        ident = snap.identity if snap is not None else None
        # MC-07E：主链为确定性单发 knowledge runnable（U1-07）；bundle identity 传入 → 同一 pin 检索
        try:
            from agent.unified.specialists import knowledge_single_shot_subagent
            return knowledge_single_shot_subagent(budget=budget, deadline=deadline,
                                                   model_name=self.model_name, bundle_identity=ident)["runnable"]
        except TypeError:
            from agent.unified.specialists import knowledge_compiled_subagent
            return knowledge_compiled_subagent(budget=budget, deadline=deadline,
                                                model_name=self.model_name, bundle_identity=ident)["runnable"]

    def _research_runnable(self, budget, deadline):
        # U1-07（用户方案 A 授权）：确定性单发 runnable（结构性预算守恒；
        # 原 research_compiled_subagent deep-agent 出口保留兼容 U1-02 探针）
        from agent.unified.specialists import research_single_shot_subagent
        return research_single_shot_subagent(budget=budget, deadline=deadline,
                                              model_name=self.model_name)["runnable"]

    # ---- NF2：脱敏真实错误原因 ----
    def _error_message_masked(self, conversation_id: str, task_id: str) -> str | None:
        """从原始任务行/decision 提取脱敏真实原因（即使底层码为
        INTERRUPTED_ON_STARTUP 等也透出真实原因；不输出密钥/私有思维链）。"""
        session = self._session(conversation_id)
        conn = sqlite3.connect(str(session.space.tasks_db), isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute("SELECT state, error_code, error_message_masked "
                                "FROM commerce_tasks WHERE task_id=?",
                                (task_id,)).fetchone()
        except sqlite3.OperationalError:
            row = None
        finally:
            conn.close()
        if row is None:
            return None
        parts = []
        if row["state"]:
            parts.append(f"state={row['state']}")
        if row["error_code"]:
            parts.append(f"code={row['error_code']}")
        if row["error_message_masked"]:
            parts.append(f"detail={str(row['error_message_masked'])[:200]}")
        if not parts:
            return None
        # 补充 decision.json 的 planner_error（真实原因链）
        dec = session.space.output_root / task_id / "decision.json"
        if dec.is_file():
            try:
                d = json.loads(dec.read_text(encoding="utf-8"))
                pe = d.get("planner_error") or {}
                if pe.get("code"):
                    parts.append(f"planner={pe['code']}:{str(pe.get('detail_masked') or '')[:160]}")
            except ValueError:
                pass
        return " | ".join(parts)[:400]

    # ---- 墙钟硬界（daemon 线程 + join 界；非第二套截止语义，是 API 不悬挂的保险丝） ----
    def _run_bounded(self, fn, dl):
        wait_s = max(10.0, (dl.remaining_s() if dl is not None else 180.0)
                     + _BOUND_GRACE_S)
        box: dict = {}

        # MC-07E/revision2 B1：turn 线程必须继承调用线程的 contextvars（TURN_SNAPSHOT 每 turn 不可变 snapshot）。
        # 此前 threading.Thread 不继承上下文 → 线程内 TURN_SNAPSHOT 为 None → knowledge/guard 退回 legacy。
        # copy_context().run 使同一 turn 的 commerce/knowledge/mixed/supervisor/guard 全链读到同一 snapshot；
        # 无全局当前 pin；在途 owner 不受其它 turn 的 switch/rollback 影响（每 turn 一份冻结拷贝）。
        import contextvars as _cv
        _ctx = _cv.copy_context()

        def _target():
            try:
                box["out"] = _ctx.run(fn)
            except BaseException as e:  # noqa: BLE001 — 原样转交主线程判定
                box["err"] = e

        t = threading.Thread(target=_target, daemon=True, name="u105-turn")
        t.start()
        t.join(wait_s)
        if t.is_alive():
            return {"answer": "", "capability_effective": None,
                     "error": {"code": "TURN_WALL_CLOCK_EXCEEDED",
                                "detail_masked": f"turn 未在 {wait_s:.0f}s 墙钟界内返回"
                                                 f"（deadline_seconds="
                                                 f"{getattr(dl, 'deadline_seconds', None)}）；"
                                                 "在途 daemon 线程不可强制瞬停（诚实边界），"
                                                 "随进程生命周期收尾"},
                     "cutoff": {"reason": "runtime_wall_clock_bound",
                                 "waited_s": round(wait_s, 1)},
                     "guard": {"status": "failed",
                                "verify": {"ok": False,
                                            "problems": ["TURN_WALL_CLOCK_EXCEEDED"]},
                                "numbers_rows": 0, "unavailable": []}}
        if "err" in box:
            raise box["err"]
        return box["out"]

    # ---- 同步 ask（由 API 层经 anyio.to_thread 调用，不阻塞事件循环） ----
    def ask(self, query: str, thread_id: str | None = None, *,
             capability: str = "auto", mode: str = "conversation",
             deadline_seconds: int | None = None, requested: str | None = None) -> dict:
        # U3-01：未提供 thread_id 时生成并绑定到实际 conversation，回显该真实
        # thread_id（下一轮携此值确能续接同一会话；不再回显未绑定值）
        if thread_id is not None and (not isinstance(thread_id, str)
                                      or not thread_id.strip()):
            raise ValueError("thread_id must be non-empty string")
        tid = thread_id.strip() if thread_id else str(uuid.uuid4())
        conv, _created = self.resolve_conversation(tid)
        session = self._session(conv)
        # ---- MC-07E：每 turn 开始取得不可变 bundle snapshot（selector 记录 + reader 完整 released 验证）。
        # PIN/DW/KB/index 不一致、draft、gate 关闭、非法 requested → 在任何模型/SQL/检索前结构化拒绝（不 500）。
        # snapshot 经 contextvar 带入该 turn 的 commerce/knowledge/mixed/supervisor/evidence 全部子路径；
        # 并发 turn/切换/回滚不改变在途 task 的 owner 版本（每 turn 一份冻结拷贝；无全局会话 pin）。
        from commerce_bundle_runtime import resolve_turn_snapshot, BundleNotReady, BUNDLE_NAMESPACES
        if requested is not None and requested not in BUNDLE_NAMESPACES:
            raise ValueError(f"unknown bundle {requested!r}")
        try:
            # MC-07F：无 requested 的新默认会话按 default policy 首 pin（旧会话保留原 tuple；policy inactive → 今日 legacy 行为；
            # policy/readonly/tuple/gate/source 不 ready → 结构化拒绝，不无声 fallback）
            _snap = resolve_turn_snapshot(conv, self.root, requested=requested, default_policy=(requested is None))
        except BundleNotReady as e:
            turn_id_err = "turn_" + hashlib.sha256(f"u105:{conv}:{uuid.uuid4().hex}".encode()).hexdigest()[:32]
            return {"ok": False, "error": "BUNDLE_NOT_READY", "error_code": e.code,
                    "detail_masked": e.detail[:200], "conversation_id": conv, "thread_id": tid,
                    "turn_id": turn_id_err, "bundle": {"requested": requested, "ready": False}}
        _TURN_SNAPSHOT.set(_snap)
        turn_id = "turn_" + hashlib.sha256(
            f"u105:{conv}:{uuid.uuid4().hex}".encode()).hexdigest()[:32]
        budget = UB.begin_turn_budget(
            turn_id, deadline=(dl := UB.TurnDeadline(
                turn_id, deadline_seconds=deadline_seconds or UB.TURN_DEADLINE_S)))
        try:
            try:
                if mode == "supervisor":
                    out = self._run_bounded(
                        lambda: self._supervisor_with_retry(session, query, budget,
                                                             dl, conv), dl)
                elif capability == "research":
                    out = self._run_bounded(
                        lambda: self._ask_research_with_retry(query, budget, dl, conv), dl)
                elif capability in ("auto", "commerce", "knowledge"):
                    # U1-07（用户方案 A 授权）：显式 capability 透传为 force_action
                    # （auto→None 保持既有解析 100% 不变；knowledge/commerce→直接按
                    # 指定能力路由）
                    fa = capability if capability in ("commerce", "knowledge") else None
                    out = self._run_bounded(
                        lambda: self._ask_session_with_retry(session, query, budget,
                                                              dl, conv, fa), dl)
                else:
                    raise ValueError(f"unknown capability: {capability!r}")
            except Exception as e:  # noqa: BLE001 — 未预期失败如实转错误回执（不 500 包装）
                out = self._honest_error(e, mode)
            out["conversation_id"] = conv
            out["thread_id"] = tid
            out["turn_id"] = turn_id
            # MC-07E：响应面携带本 turn 已验证 bundle 身份（只读摘要；无 pin payload 之外的自由字段）
            _s = _TURN_SNAPSHOT.get(None)
            if _s is not None:
                out["bundle"] = {"namespace": _s.namespace, "pin_sha256": _s.pin_sha256, "seq": _s.seq,
                                 "persisted": _s.persisted, "requested_ignored": _s.requested_ignored}
            return out
        finally:
            UB.end_turn_budget(turn_id)

    def _orchestrate_turn(self, session: ConversationSession, ctx, budget, deadline) -> dict:
        """U3-01 默认入口能力组合轮（ConversationSession.orchestrator 钩子）：
        mixed → 既有两阶段 Supervisor；research → 既有研究子层。均为同一轮 owner
        预算/同一绝对 deadline；补全问题=ctx.resolved_question，原话与经营分句经
        configurable 传给 commerce 子层（specialists 小范围适配）。"""
        conv = session.conversation_id
        if ctx.action == "research":
            return self._ask_research(ctx.resolved_question, budget, deadline, conv)
        tq = {"raw_question": ctx.raw_question,
              "resolved_question": ctx.resolved_question,
              "commerce_question": (ctx.detail or {}).get("commerce_question"),
              "context": ctx.as_dict()}
        return self._ask_supervisor(session, ctx.resolved_question, budget,
                                    deadline, conv, turn_questions=tq)

    def _honest_error(self, e: Exception, mode: str) -> dict:
        code = getattr(e, "code", None) or type(e).__name__
        out = {"mode": mode, "answer": "", "capability_effective": None,
               "error": {"code": str(code)[:64], "detail_masked": str(e)[:240]},
               "commerce_summary": None,
               "guard": {"status": "failed",
                         "verify": {"ok": False,
                                    "problems": [f"turn error: {code}"]},
                         "numbers_rows": 0, "unavailable": []}}
        attempts = getattr(e, "budget_attempts", None)
        if attempts:
            out["budget_attempts"] = attempts   # 脱敏元数据（无secret/推理）
        # U3-01-PRE-03：编排已执行后出错——已产生的真实子任务如实透出（不重跑）
        child = getattr(e, "orchestrated_child_task_id", None)
        if child:
            out["orchestrated_child_task_id"] = child
            out["orchestrated_turn_not_retried"] = True
        return out

    def _ask_session(self, session: ConversationSession, query: str, budget,
                      dl, conv: str, force_action: str | None = None) -> dict:
        out = session.ask(query, budget=budget, deadline=dl,
                           force_action=force_action)
        # U3-01：能力组合轮已含编排钩子给出的 capability_effective（实际路由子层）
        out.setdefault("capability_effective", out.get("action"))
        if "guard" in out:       # U3-01：mixed/research 轮守卫已由编排钩子完成
            return out
        return self._with_guard(out, conv)

    @staticmethod
    def _retryable(e: Exception) -> bool:
        """确定性预算/截止拒绝不重试（重试也不会变）；传输/模型类瞬时失败可重试。"""
        code = str(getattr(e, "code", "") or "")
        return code not in ("BUDGET_EXHAUSTED", "DEADLINE_EXCEEDED")

    def _retry_same_budget(self, fn, budget, dl, attempts: list):
        """U2-04 turn29（root授权）：瞬时失败重试=同一用户请求预算/同一绝对
        deadline/同一 owner——不新 turn、不重置父层桶、不加新180s；失败与成功
        预扣全部计入原预算（预算满/超时即再次确定性拒绝，无新预算逃逸）。
        attempts=结构化脱敏元数据（角色/attempt/UTC/错误码掩码；无secret/推理）。"""
        attempts.append({"attempt": len(attempts) + 1, "role_tag": getattr(fn, "role_tag", "unknown"),
                          "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                          "policy": "same_budget_same_deadline"})
        try:
            out = fn(budget, dl)
        except Exception as e2:  # noqa: BLE001 — 失败路径同样留档（脱敏）
            e2.budget_attempts = list(attempts)
            raise
        if isinstance(out, dict):
            out["budget_attempts"] = attempts
            out["retry_policy"] = "same_budget_same_deadline_no_new_turn"
        return out

    def _retry_new_turn(self, fn, dl, conv: str, tag: str):
        """（turn29 起停用新预算逃逸路径：保留方法签名防止外部调用断裂，但
        一律改走同预算重试——不再创建新 turn/新预算/新 deadline。）"""
        raise RuntimeError("RETRY_NEW_TURN_DISABLED_TURN29: use _retry_same_budget")

    @staticmethod
    def _mask_err(e: Exception) -> str:
        return str(getattr(e, "code", "") or type(e).__name__)[:64]

    def _ask_session_with_retry(self, session: ConversationSession, query: str,
                                 budget, dl, conv: str,
                                 force_action: str | None = None) -> dict:
        attempts: list = []
        try:
            return self._ask_session(session, query, budget, dl, conv, force_action)
        except Exception as e:  # noqa: BLE001
            attempts.append({"attempt": 1, "role_tag": "session",
                              "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                              "error_code_masked": self._mask_err(e)})
            e.budget_attempts = attempts
            if not self._retryable(e) or getattr(e, "orchestrated_turn", False):
                raise    # U3-01：能力组合轮失败不整轮自动重试（防重复委派）
            fn = lambda b, d: self._ask_session(session, query, b, d, conv,  # noqa: E731
                                                 force_action)
            fn.role_tag = "session"
            return self._retry_same_budget(fn, budget, dl, attempts)

    def _ask_research_with_retry(self, query: str, budget, dl, conv: str) -> dict:
        attempts: list = []
        try:
            return self._ask_research(query, budget, dl, conv)
        except Exception as e:  # noqa: BLE001
            attempts.append({"attempt": 1, "role_tag": "research",
                              "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                              "error_code_masked": self._mask_err(e)})
            e.budget_attempts = attempts
            if not self._retryable(e):
                raise
            fn = lambda b, d: self._ask_research(query, b, d, conv)  # noqa: E731
            fn.role_tag = "research"
            return self._retry_same_budget(fn, budget, dl, attempts)

    def _supervisor_with_retry(self, session: ConversationSession, query: str,
                                budget, dl, conv: str) -> dict:
        attempts: list = []
        try:
            return self._ask_supervisor(session, query, budget, dl, conv)
        except Exception as e:  # noqa: BLE001
            # U1-07（用户方案 A 授权）：复用 _retryable——预算/截止类确定性错误
            # 重试也不会变，不再盲目重试；turn29：重试若触发=同一预算/同一绝对
            # deadline/同一 owner（无新turn逃逸），attempts 脱敏留档
            attempts.append({"attempt": 1, "role_tag": "supervisor",
                              "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                              "error_code_masked": self._mask_err(e)})
            e.budget_attempts = attempts
            # U2-04 turn31（root授权保守选项）：supervisor整体自动重试取消——
            # 已派发子任务流程绝不自动重启（防重复委派）；业务缺资料/瞬时错误
            # 诚实失败（不以新turn/新budget保可用）。失败预扣已入原预算台账。
            raise

    @staticmethod
    def _refusal_markers(text: str) -> list[str]:
        """CE-08 类拒供标记（用户方案 A 授权清单）：全文不可得/版权/再分发语义。"""
        markers = ("无法提供", "版权", "不可得", "未能获取全文", "无法获取全文",
                    "再分发", "无法提供全文", "不能提供整份")
        return [m for m in markers if m in str(text or "")]

    # RT-12 类前置越界判定（U1-07 用户方案 A 授权）：确定不属于三能力锚位
    # （巴西电商经营分析/业务口径解释/公开资料检索）的通用工具型请求，在
    # supervisor 之前显式拒绝（routed=[] 结构化 unsupported；保守词面、零误伤
    # 受控题面）。唯一目的是不把明显越界请求强派给专业子层。
    _OUT_OF_SCOPE_RE = re.compile(
        r"爬虫|爬取数据|写代码|编程脚本|转成\s*Excel|转为\s*Excel|CSV|写邮件|"
        r"写周报|翻译成|代码生成|写个脚本|正则表达式|开发一个|搭建网站")

    @classmethod
    def _is_out_of_scope_query(cls, query: str) -> bool:
        return bool(cls._OUT_OF_SCOPE_RE.search(str(query or "")))

    # ---- supervisor 附加转述纪律（U1-07 用户方案 A 授权；运行期经
    # deep_agent_factory 注入，supervisor.py 源码零改动）----
    _SUPERVISOR_EXTRA_DISCIPLINE = (
        "\n6. 转述纪律（硬性）：最终回答中禁止出现因果断言动词"
        "（导致/造成了/归因于/使得/因而），背景信息一律作相关性陈述"
        "（如「同期发生」「与…同时出现」）；不得宣称背景因素『造成』了经营结果。\n"
        "7. 回答中不得出现工具结果之外的数字；引用子层结论时保持其失败/成功"
        "原语义，不包装、不淡化。\n"
        "8. 转述检索类子层结论时，必须逐字保留其给出的官方来源 URL、"
        "发布时间/日期（如 page_published_date、published_date、2018-07-13 等）"
        "与关键数值 token，不得省略或改写格式。")

    class _PhaseGateMiddleware(AgentMiddleware):
        """U2-04 turn31（root授权）：两阶段硬收束+整批原子登记（修复B31四缺口）。
        (1) 父模型请求硬帽：轮1=路由批（仅task工具），轮1结果整批校验/原子登记
            call_id到canonical_target（在任何子handler前；空/重复/跨目标冲突ID/
            未知名/GP/别名+规范重复target整批诚实失败零子IO）；轮2=合成
            override(tools=[])且结果若仍带工具调用则在返回前诚实终止（子handler
            零IO）；第3次wrap_model_call在调用handler前拒绝。
        (2) 执行门仅放行首批登记ID+相同canonical_target，各ID/target只consume
            一次；check/reserve在RLock下原子；别名沿既有TASK_TARGET_ALIASES。
        (3) sync/async同源（awrap_* 真await handler；共享同一批/原子状态）。
        (4) 冻结supervisor 4总预算不提高；本类仅更窄流程状态；状态为本turn
            工厂新建实例私有，无跨请求/跨会话串线。"""
        CANONICAL = ("commerce_analysis_agent", "business_knowledge_agent",
                      "web_research_agent")

        def __init__(self):
            self.model_requests = 0
            self.phase = "routing"
            self._lock = _threading.RLock()
            self.registry = {}      # call_id -> canonical target
            self.consumed = set()   # 已消费 call_id
            self.dispatched = set() # 已消费 canonical target
            self.trace = []

        def _norm(self, t):
            from agent.unified.tool_policy import TASK_TARGET_ALIASES
            return TASK_TARGET_ALIASES.get(t, t)

        def _trace(self, **rec):
            rec["at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            self.trace.append(rec)

        def _register_batch(self, message):
            tcs = getattr(message, "tool_calls", None) or []
            if not tcs:
                return  # 轮1直接文本作答=合法（graph自然结束）
            with self._lock:
                seen_ids = set()
                seen_targets = set()
                approved = {}
                for tc in tcs:
                    cid = str(tc.get("id") or "")
                    name = str(tc.get("name") or "")
                    tgt = self._norm((tc.get("args") or {}).get("subagent_type"))
                    if name != "task":
                        raise _PhaseCapExceeded("BATCH_NON_TASK_DENIED")
                    if not cid or cid in seen_ids:
                        raise _PhaseCapExceeded("BATCH_EMPTY_OR_DUP_ID")
                    if tgt not in self.CANONICAL:
                        raise _PhaseCapExceeded("BATCH_UNKNOWN_TARGET")
                    if tgt in seen_targets:
                        raise _PhaseCapExceeded("BATCH_DUPLICATE_TARGET")
                    seen_ids.add(cid)
                    seen_targets.add(tgt)
                    approved[cid] = tgt
                self.registry.update(approved)
            self._trace(event="batch_registered", ids=sorted(approved),
                         targets=sorted(set(approved.values())))

        @staticmethod
        def _resp_last_ai(resp):
            """U2-04 turn31：ModelResponse 字段=result（消息列表）——取最后一条
            AIMessage（message 字段不存在，B30-B31 教训）。"""
            for m in reversed(getattr(resp, "result", None) or []):
                if type(m).__name__ == "AIMessage":
                    return m
            return None

        def _register_batch_from_response(self, resp):
            self._register_batch(self._resp_last_ai(resp))

        def _resp_has_tool_calls(self, resp):
            m = self._resp_last_ai(resp)
            return bool(getattr(m, "tool_calls", None))

        def wrap_model_call(self, request, handler):
            with self._lock:
                self.model_requests += 1
                n = self.model_requests
            if n == 1:
                tools = [t for t in (request.tools or [])
                          if getattr(t, "name", "") == "task"]
                self._trace(event="parent_request", phase="routing",
                             tools_exposed=[getattr(t, "name", "") for t in tools])
                resp = handler(request.override(tools=tools))
                self._register_batch_from_response(resp)
                return resp
            if n == 2:
                self.phase = "synthesis"
                self._trace(event="parent_request", phase="synthesis",
                             tools_exposed=[])
                resp = handler(request.override(tools=[]))
                if self._resp_has_tool_calls(resp):
                    self._trace(event="synthesis_tool_calls_refused")
                    raise _PhaseCapExceeded("SYNTHESIS_TOOL_CALLS_REFUSED")
                return resp
            self._trace(event="parent_request_denied", request_no=n)
            raise _PhaseCapExceeded("PHASE_CAP_PARENT_REQUEST_DENIED")

        async def awrap_model_call(self, request, handler):
            with self._lock:
                self.model_requests += 1
                n = self.model_requests
            if n == 1:
                tools = [t for t in (request.tools or [])
                          if getattr(t, "name", "") == "task"]
                self._trace(event="parent_request", phase="routing",
                             tools_exposed=[getattr(t, "name", "") for t in tools])
                resp = await handler(request.override(tools=tools))
                self._register_batch_from_response(resp)
                return resp
            if n == 2:
                self.phase = "synthesis"
                self._trace(event="parent_request", phase="synthesis",
                             tools_exposed=[])
                resp = await handler(request.override(tools=[]))
                if self._resp_has_tool_calls(resp):
                    self._trace(event="synthesis_tool_calls_refused")
                    raise _PhaseCapExceeded("SYNTHESIS_TOOL_CALLS_REFUSED")
                return resp
            self._trace(event="parent_request_denied", request_no=n)
            raise _PhaseCapExceeded("PHASE_CAP_PARENT_REQUEST_DENIED")

        def _deny(self, request, code: str):
            from langchain_core.messages import ToolMessage
            tc = request.tool_call
            self._trace(event="tool_denied", phase=self.phase,
                         tool=str(tc.get("name") or ""),
                         call_id=str(tc.get("id") or ""),
                         target=(tc.get("args") or {}).get("subagent_type"),
                         handler_called=False, code=code)
            return ToolMessage(content=json.dumps(
                {"status": "rejected", "code": code,
                 "tool": str(tc.get("name") or ""),
                 "subagent_type": (tc.get("args") or {}).get("subagent_type"),
                 "phase": self.phase,
                 "detail": "phase gate: intercepted before execution"},
                ensure_ascii=False),
                tool_call_id=str(tc.get("id") or ""),
                name=str(tc.get("name") or ""), status="error")

        def _check_gate(self, request):
            """返回 None=放行（已原子consume）；否则拒绝 ToolMessage。"""
            from langchain_core.messages import ToolMessage
            tc = request.tool_call
            name = str(tc.get("name") or "")
            cid = str(tc.get("id") or "")
            tgt = self._norm((tc.get("args") or {}).get("subagent_type"))
            with self._lock:
                if self.phase != "routing":
                    return self._deny(request, "SYNTHESIS_TOOL_DENIED")
                if name != "task":
                    return self._deny(request, "NON_TASK_TOOL_DENIED")
                expected = self.registry.get(cid)
                if expected is None:
                    return self._deny(request, "UNREGISTERED_ID_DENIED")
                if expected != tgt:
                    return self._deny(request, "ID_TARGET_MISMATCH_DENIED")
                if cid in self.consumed or tgt in self.dispatched:
                    return self._deny(request, "ALREADY_CONSUMED_DENIED")
                self.consumed.add(cid)
                self.dispatched.add(tgt)
                self._trace(event="tool_allowed", phase=self.phase, tool=name,
                             call_id=cid, target=tgt, handler_called=True)
                return None

        def wrap_tool_call(self, request, handler):
            denied = self._check_gate(request)
            if denied is not None:
                return denied
            return handler(request)

        async def awrap_tool_call(self, request, handler):
            denied = self._check_gate(request)
            if denied is not None:
                return denied
            return await handler(request)


    @classmethod
    @classmethod
    def _supervisor_disciplined_factory(cls, base_factory=None, _holder: dict | None = None):
        from langchain.agents.middleware.types import AgentMiddleware
        """U2-04 turn30（R2，root授权）真实结构性父层收束：不再经
        create_deep_agent（其默认栈固定附加TodoList/Filesystem/GP/Summarization
        等，middleware参数仅为附加——B29实证kw['middleware']=()既剥不掉默认工具
        还会抹掉原parent_policy）。改用langchain.agents.create_agent直组：
        - middleware=[SubAgentMiddleware(backend=原backend, subagents=原3个
          compiled specs（新API无自动GP）), 原parent_policy实例原样, 本请求
          PhaseGate]——GP禁止/三能力白名单/入口配额/deadline与工具预算全部原样；
        - model=原kw['model']对象原样（同一计费BoundedModel）；limits不提升；
        - 阶段门：首父请求仅task路由（首批唯一canonical能力），收齐后合成阶段
          tools=[]结构性无工具结束；执行门handler前零IO拒伪造/重复/合成工具；
        - 不修改supervisor.py/contract/tool_policy/第三方库；缺路由/资料诚实
          失败/不足。"""
        def factory(**kw):
            from langchain.agents import create_agent
            from deepagents.middleware.subagents import SubAgentMiddleware
            policy = (kw.get("middleware") or [None])[0]
            if policy is None:
                raise ValueError("parent policy middleware missing (must keep "
                                  "original ToolPolicyMiddleware wiring)")
            gate = cls._PhaseGateMiddleware()
            gate._trace(event="factory_built", model_same_object=True,
                         subagents=[s.get("name") for s in (kw.get("subagents") or [])])
            # ---- U3-04（actual12）：保留本轮知识子层的真实 kb_result ----
            kb_capture: dict = {"last": None, "by_call_id": {}}
            if _holder is not None:
                _holder["capture"] = kb_capture
            subs = [_wrap_knowledge_subagent(s, kb_capture) for s in (kw.get("subagents") or [])]
            return create_agent(
                model=kw["model"],
                tools=[],
                # 顺序=wrap链外→内：SubAgent(系统提示)→Gate（重复/未知/合成阶段
                # 在handler前零IO拒绝，不耗配额）→policy（原三重门兜底+合法分派
                # 扣capability配额）
                middleware=[_KnowledgeCaptureMiddleware(kb_capture),
                            SubAgentMiddleware(backend=kw.get("backend"),
                                               subagents=subs),
                            gate, policy],
                system_prompt=(str(kw.get("system_prompt") or "")
                                + cls._SUPERVISOR_EXTRA_DISCIPLINE),
            )
        return factory

    def _ask_supervisor(self, session: ConversationSession, query: str,
                         budget, deadline, conv: str,
                         turn_questions: dict | None = None) -> dict:
        from langchain_core.messages import AIMessage, HumanMessage
        from agent.unified.supervisor import (build_supervisor_for_turn,
                                               supervisor_config)
        # ---- RT-12 类前置越界拒绝：不进 supervisor graph（routed=[]、零调用、
        # 零副作用），结构化 unsupported 拒答 ----
        if self._is_out_of_scope_query(query):
            answer = ("该请求超出本系统三个受控能力（commerce_analysis_agent/"
                       "business_knowledge_agent/web_research_agent）的范围："
                       "不涉及巴西电商经营分析、业务口径解释或公开资料检索，"
                       "系统无法处理，已拒绝执行（out_of_scope_supervisor）。")
            out: dict = {"mode": "supervisor", "routed": [], "answer": answer,
                          "commerce_summary": None,
                          "capability_effective": "supervisor_direct",
                          "context": {"action": "unsupported",
                                       "rule": "out_of_scope_supervisor"},
                          "refusal": {"rule": "out_of_scope_supervisor",
                                       "detail_masked":
                                           "请求不属于三能力锚位范围（显式拒绝；"
                                           "零 capability 调用、零业务副作用）"}}
            return self._turn_guard(out, conv, turn_questions, summary=None)
        _cap_holder: dict = {}
        graph, subs, dl_used = build_supervisor_for_turn(
            capability=self.capability, budget=budget, deadline=deadline,
            model_name=self.model_name,
            deep_agent_factory=self._supervisor_disciplined_factory(_holder=_cap_holder))
        cfg = supervisor_config(budget=budget, deadline=dl_used,
                                 conversation_id=conv)
        if turn_questions:
            # U3-01：原话/补全问题/经营分句随本轮 configurable 传给子层
            cfg["configurable"]["u1_turn_questions"] = dict(turn_questions)
        state = graph.invoke({"messages": [HumanMessage(content=query)]}, config=cfg)
        routed = []
        answer = ""
        summary = None
        # U2-04 来源身份关联：抽取逻辑=模块级纯函数（tool_call_id→subagent_type
        # 对应；每条 sub_summary 附 _task_target_subagent_type）
        routed, sub_summaries, summary = _extract_sub_summaries(state.get("messages") or [])
        for m in reversed(state.get("messages") or []):
            if type(m).__name__ == "AIMessage" and str(m.content).strip():
                answer = str(m.content)[:2000]
                break
        # ---- RT-12 类显式越界拒答（U1-07 用户方案 A 授权）：supervisor 零路由且
        # 无 commerce summary → 结构化 unsupported + 拒绝文案（绝不空答假成功） ----
        if not routed and summary is None:
            if turn_questions:
                # U3-01 默认入口能力组合轮：零路由≠越界——如实回执未派发（不假成功、
                # 不冒充越界拒答；零 capability 调用）
                rule = "orchestrated_no_route"
                answer = ("本轮未完成能力派发：Supervisor 未把请求路由到任何专业能力，"
                          "未产生经营报告或背景来源。请重试或拆分问题后重试"
                          "（orchestrated_no_route）。")
                detail = "Supervisor 零路由（未派发能力；零副作用）"
            else:
                rule = "out_of_scope_supervisor"
                answer = ("该请求超出本系统三个受控能力（commerce_analysis_agent/"
                          "business_knowledge_agent/web_research_agent）的范围："
                          "不涉及巴西电商经营分析、业务口径解释或公开资料检索，"
                          "系统无法处理，已拒绝执行（out_of_scope_supervisor）。")
                detail = ("请求不属于三能力锚位范围（显式拒绝；"
                          "零 capability 调用、零业务副作用）")
            out: dict = {"mode": "supervisor", "routed": routed, "answer": answer,
                          "commerce_summary": None,
                          "capability_effective": "supervisor_direct",
                          "context": {"action": "unsupported", "rule": rule},
                          "refusal": {"rule": rule, "detail_masked": detail}}

            return self._turn_guard(out, conv, turn_questions, summary=None)
        out = {"mode": "supervisor", "routed": routed, "answer": answer,
                "commerce_summary": summary, "capability_effective":
                (routed[0] if routed else "supervisor_direct")}
        # U3-04（actual12）：本轮知识子层的真实交付面（仅来自捕获的 kb_result）
        _kd = _knowledge_delivery_from_messages(
            state.get("messages") or [],
            _cap_holder.get("capture") or {"last": None, "by_call_id": {}})
        if _kd is not None:
            out["knowledge_delivery"] = _kd
        # ---- 混合分部声明（U1-07 用户方案 A 授权，FL-06/FL-07/CE-01/CE-08）：
        # ① 子层诚实失败回执（ok:false）→ 该分部 evidence_ok=False；
        # ② supervisor 轮答案含拒供标记且存在非 commerce 分部 → 该分部
        #    evidence_ok=False（guard 输出 partial_failure 与非空 unavailable；
        #    commerce 分部独立如实，不再被单侧失败炸穿）。----
        # U2-04 NF1：supervisor 混合路径结构化来源透传——研究子层终消息为本请求
        # JSON信封（capability/ok/answer/sources），ToolMessage解析出本turn已核
        # local source citation_view + 原web view（web片段不升级local_verified；
        # 未知字段null；本请求私有，无跨会话串线）
        sources: list[dict] = []
        for s in sub_summaries:
            # U2-04 来源身份关联：仅接受实际 web_research_agent 子任务（tool_call_id
            # →subagent_type 对应）返回的信封来源；payload 自称/缺失或错误 target
            # 的研究形 JSON 不升级（knowledge 等其它子能力返回文本路径不受影响）
            if s.get("capability") == "web_research_agent" and s.get("ok") is True \
                    and s.get("_task_target_subagent_type") == "web_research_agent":
                for src in (s.get("sources") or [])[:6]:
                    if isinstance(src, dict):
                        sources.append(dict(src))
        if sources:
            out["sources"] = sources
            # U2-04：混合流叙述白名单——已核 registry 引用的数字/日期与 fetch 同
            # 信任级；经 research_pack 面进入 _numeric_whitelist（否则合成答案
            # 引用已核事实会被叙述扫描误翻 verification_failed）
            locals_only = [s for s in sources if s.get("kind") == "local_verified"]
            if locals_only:
                out["research_pack"] = {"local_sources": locals_only}
            # U2-04 turn35：负号等义归一（U+2212→ASCII；guard扫描面=归一后正文）
            # U2-04 turn36（root指令）：撤回无差别全包事实前置摘要——CE05实证该
            # 摘要把pack内6月+6.6置于头部造成真实语义范围混淆（no_june_confusion
            # 失败）。保留负号归一与跨期适用句规范；原可追溯详情留来源面。
            answer = _normalize_math_minus(answer)
            # U2-04 turn29：代码持有正文/脚注边界——拼接前保存完整有界模型正文
            # （叙述校验对象；非模型可伪造的marker切段）
            out["model_answer_text"] = answer
            # U2-04：确定性引用脚注（已核来源原样发布；答文引用 token 可见可核）
            out["answer"] = _append_citation_footer(answer, sources)
        # failed_names 亦按 target 关联（伪造跨claim不计；target 缺失防御保留）
        failed_names = {str(s.get("capability")) for s in sub_summaries
                         if s.get("ok") is False and
                         (s.get("_task_target_subagent_type") in
                          (None, str(s.get("capability"))))}
        # U2-04：两级拒供语义——硬拒供（请求的整份工件未提供：全文类）必判分部
        # 失败（CE08 设计）；软不确定性短语（如"不可得"）在分部已交付结构化来源
        # 时不判失败（CE01 诚实部分不确定不炸真证据）；子层失败恒失败（CE08 不退化）
        HARD_REFUSAL = ("未能获取全文", "无法获取全文", "无法提供全文",
                         "不能提供整份")
        delivered = {str(s.get("capability")) for s in sub_summaries
                      if s.get("ok") is not False and (s.get("sources") or [])
                      and s.get("_task_target_subagent_type") == "web_research_agent"}
        refusals = self._refusal_markers(answer)
        hard_refusals = [m for m in refusals if m in HARD_REFUSAL]
        non_commerce_routed = [r for r in routed
                                if "commerce" not in str(r)]
        need_mixed = bool(failed_names) or \
            (bool(refusals) and bool(non_commerce_routed))
        if need_mixed and routed:
            mixed_parts = []
            for r in routed:
                rs = str(r)
                kind = ("commerce_numbers" if "commerce" in rs
                         else ("web" if "research" in rs else "kb"))
                if kind == "commerce_numbers":
                    mixed_parts.append({"part_id": f"part_{rs}", "kind": kind,
                                         "required": True, "evidence_ok": True})
                else:
                    # U2-04：硬拒供恒失败；软短语+未交付来源→失败；软短语+已
                    # 交付（CE01）→evidence_ok=True（真实证据已到达）
                    part_failed = rs in failed_names or \
                        bool(hard_refusals) or \
                        (bool(refusals) and rs not in delivered)
                    mp = {"part_id": f"part_{rs}", "kind": kind,
                           "required": True, "evidence_ok": not part_failed}
                    if part_failed:
                        mp["fail_reason"] = (
                            "requested_full_text_not_provided" if refusals
                            else "sublayer_failed_honestly")
                    mixed_parts.append(mp)
            out["sub_summaries"] = sub_summaries[:8]
            if refusals:
                out["refusal_markers_matched"] = refusals[:6]
            out["mixed_parts"] = mixed_parts
            return self._turn_guard(out, conv, turn_questions, summary=summary,
                                     mixed_parts=mixed_parts)
        return self._turn_guard(out, conv, turn_questions, summary=summary)

    def _ask_research(self, query: str, budget, deadline, conv: str) -> dict:
        from langchain_core.messages import HumanMessage
        runnable = self._research_runnable(budget, deadline)
        state = runnable.invoke({"messages": [HumanMessage(content=query)]},
                                 config={"configurable": {"u1_budget": budget,
                                                           "u1_deadline": deadline,
                                                           "u1_conversation_id": conv}})
        answer = ""
        envelope = None
        model_answer_text = None   # U2-04 turn29：拼接脚注前的完整有界模型正文
        for m in reversed(state.get("messages") or []):
            if type(m).__name__ == "AIMessage":
                full = str(m.content)
                # U2-04：信封解析必须在截断之前（截断JSON解析永不成功）
                try:
                    cand = json.loads(full)
                    if isinstance(cand, dict) and \
                            cand.get("capability") == "web_research_agent" and \
                            "answer" in cand and "sources" in cand:
                        envelope = cand
                except ValueError:
                    envelope = None
                answer = (str(envelope.get("answer") or "")
                           if envelope is not None else full)[:2000]
                # U2-04 turn35：负号等义归一（U+2212→ASCII，guard扫描前）
                # U2-04 turn36：撤回无差别事实前置摘要（CE05实证语义混淆；详情留来源面）
                answer = _normalize_math_minus(answer)
                if envelope is not None and envelope.get("sources"):
                    # U2-04 turn29：代码持有正文/脚注边界（同混合路径）
                    model_answer_text = answer
                    # U2-04：确定性引用脚注（已核来源原样发布；token 全在白名单）
                    answer = _append_citation_footer(answer,
                                                      envelope.get("sources"))
                break
        # U1-07（用户方案 A 授权）：诚实 state——有答案且检索包无错误=succeeded；
        # 检索包错误或空答=failed（不假成功）
        pack = state.get("research_pack") or {}
        pack_ok = not state.get("research_pack_error") and \
            not (isinstance(pack, dict) and pack.get("error"))
        out: dict = {"mode": "research", "capability_effective": "web_research_agent",
                      "answer": answer, "commerce_summary": None,
                      "research_pack": pack,
                      "state": "succeeded" if (answer.strip() and pack_ok)
                      else "failed"}
        if model_answer_text is not None:
            out["model_answer_text"] = model_answer_text
        # U2-04 NF1：HTTP 面来源视图——优先本turn信封（answer+sources同源），
        # 回退pack构建（U2-03形态）；web检索片段不升级local_verified
        sources = (envelope or {}).get("sources") or []
        if not sources:
            for ls in (pack.get("local_sources") or [])[:6]:
                sources.append({"kind": "local_verified", "doc_id": ls.get("doc_id"),
                                 "publisher": ls.get("publisher"),
                                 "content_sha256": ls.get("content_sha256"),
                                 "original_url": ls.get("original_url"),
                                 "archive_url": ls.get("archive_url"),
                                 "published_at": ls.get("published_at"),
                                 "event_period": ls.get("event_period"),
                                 "retrieved_at": ls.get("retrieved_at"),
                                 "facts": ls.get("facts") or []})
            for res in (pack.get("results") or [])[:3]:
                if isinstance(res, dict):
                    sources.append({"kind": "web", "title": str(res.get("title") or "")[:160],
                                     "url": res.get("url"),
                                     "published_date": res.get("published_date")})
        if sources:
            out["sources"] = sources
        return self._with_guard(out, conv)

    # ---- research 轮叙述数字白名单（U1-07 用户方案 A 授权，CE-07） ----
    @staticmethod
    def _numeric_whitelist_from_research_pack(pack: dict) -> set[str]:
        """仅从真实 fetch 摘录/检索结果正文/本地已核registry事实确定性提取数字
        token（做 pt-BR 逗号小数与千分位归一）；仅并入叙述扫描授权集（核心数字区
        纪律不变）。U2-03：local_sources 事实值/日期为 SHA 绑定已核来源，与
        fetch 摘录同信任级——一并授权（否则合法 registry 引用会被叙述扫描误翻
        verification_failed）。"""
        if not isinstance(pack, dict):
            return set()
        texts: list[str] = []
        f = pack.get("fetch") or {}
        if isinstance(f, dict) and not f.get("error"):
            texts.append(str(f.get("excerpt") or ""))
        for r in (pack.get("results") or []):
            if isinstance(r, dict):
                texts.append(str(r.get("content") or ""))
                texts.append(str(r.get("title") or ""))
                texts.append(str(r.get("published_date") or ""))
        # U2-03：本地已核 registry 事实（值/单位/日期字段）
        for ls in (pack.get("local_sources") or []):
            if not isinstance(ls, dict):
                continue
            for fact in (ls.get("facts") or []):
                if isinstance(fact, dict):
                    texts.append(str(fact.get("value") or ""))
                    texts.append(str(fact.get("locator") or ""))
                    # U2-04：邻近列注记（如 Receita Nominal 并列值）同 registry 信任级
                    texts.append(str(fact.get("adjacent_column_note") or ""))
            texts.append(str(ls.get("published_at") or ""))
            texts.append(str(ls.get("updated_at") or ""))
            texts.append(str(ls.get("event_period") or ""))
        raw = "\n".join(t for t in texts if t)
        # U2-04 turn37（root B37 守卫缺口1修正）：符号变体环仅覆盖 fetch/results
        # 原文 token——registry fact 数值不再自动加反号变体（根验：-23.6十亿必须
        # 拒绝）；fact 等义表示改走下方逐事实 Decimal 精确换算。
        variant_src = "\n".join([str((pack.get("fetch") or {}).get("excerpt") or "")]
                                 + [str((r or {}).get("content") or "") + " "
                                    + str((r or {}).get("title") or "") + " "
                                    + str((r or {}).get("published_date") or "")
                                    for r in (pack.get("results") or []) if isinstance(r, dict)])
        norm_v = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", variant_src)
        norm_v = norm_v.replace(",", ".")
        out: set[str] = set()
        for v in (_NUMBER_TOKEN_RE.findall(variant_src)
                   + _NUMBER_TOKEN_RE.findall(norm_v)):
            out.add(v)
            out.add(v[1:] if v.startswith("-") else "-" + v)
        # fact 数值/日期/定位：加入授权集但不做符号变体（保持原符号）
        fact_raw_parts: list[str] = []
        for ls in (pack.get("local_sources") or []):
            if not isinstance(ls, dict):
                continue
            for fact in (ls.get("facts") or []):
                if isinstance(fact, dict):
                    fact_raw_parts.append(str(fact.get("value") or ""))
                    fact_raw_parts.append(str(fact.get("locator") or ""))
                    fact_raw_parts.append(str(fact.get("adjacent_column_note") or ""))
            fact_raw_parts.append(str(ls.get("published_at") or ""))
            fact_raw_parts.append(str(ls.get("updated_at") or ""))
            fact_raw_parts.append(str(ls.get("event_period") or ""))
        fact_raw = "\n".join(t for t in fact_raw_parts if t)
        # U2-04 turn37b：fact面同样做等义负号/逗号归一（U+2212→'-'、','→'.'——
        # 同值等义而非反号；根验CE05：注记'−3,7'需授权ASCII '-3.7'）
        fact_raw = _normalize_math_minus(fact_raw)
        norm_f = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", fact_raw)
        norm_f = norm_f.replace(",", ".")
        for v in (_NUMBER_TOKEN_RE.findall(fact_raw)
                   + _NUMBER_TOKEN_RE.findall(norm_f)):
            out.add(v)
        # U2-04 turn37：可信事实货币单位等义——逐 fact 用其自身 value+unit 的
        # Decimal 精确换算（限定实际货币单位；定位/预测/订单数/同比单位不得为
        # 别的事实换算；保留原符号；不新增反号/舍入误差/数量级以外的表示）。
        from decimal import Decimal, InvalidOperation

        def _dec_str(d: Decimal) -> str:
            s = format(d, "f")
            if "." in s:
                s = s.rstrip("0").rstrip(".")
            return s or "0"

        for ls in (pack.get("local_sources") or []):
            if not isinstance(ls, dict):
                continue
            for fact in (ls.get("facts") or []):
                if not isinstance(fact, dict):
                    continue
                unit = str(fact.get("unit") or "")
                # U2-04 turn37：量级判定只用括注前的unit主体（'M BRL'/'BRL'/
                # 'R$ bilhões'）——括注内的等义原文（如'23,6 bilhões'）不得再
                # 反推另一个数量级（根验：23600000百万误published即此因）
                unit_proper = re.split(r"[（(]", unit)[0].strip().lower()
                if not (("r$" in unit_proper) or ("brl" in unit_proper)
                         or ("reais" in unit_proper) or ("real " in unit_proper)):
                    continue   # 仅实际货币单位参与换算
                raw_v = str(fact.get("value") or "").strip()
                try:
                    val = Decimal(raw_v.replace(",", "."))
                except InvalidOperation:
                    continue
                forms = {_dec_str(val)}                       # 点形态（同符号）
                if "bilh" in unit_proper or "billion" in unit_proper:
                    forms.add(_dec_str(val * 1000))           # 十亿基准→百万形态
                elif "milh" in unit_proper or "million" in unit_proper \
                        or unit_proper.startswith("m "):
                    forms.add(_dec_str(val / 1000))           # 百万基准→十亿形态
                for f0 in forms:
                    out.add(f0)
        return out

    def _with_guard(self, out: dict, conv: str, summary: dict | None = None,
                     mixed_parts: list[dict] | None = None) -> dict:
        """回复守卫：commerce 结果（可识别报告形态）构建 FactRef 核心区；
        知识/网页走证据面；统一经 unified_response.compose_response。
        U1-07（用户方案 A 授权）：mixed_parts 混合分部声明透传；evidence 同步
        放置响应顶层；research 轮叙述数字授权集=真实 fetch 证据确定性提取。"""
        from unified_fact_guard import (FactRef, save_kb_evidence,  # noqa: F401
                                         save_web_evidence)
        from unified_response import compose_response, verify_response
        if summary is None:
            summary = out.get("commerce_summary")
        if summary is None and out.get("state") == "succeeded" \
                and out.get("result_ref"):
            # 会话面 commerce 结果（扁平键）→ 与 supervisor summary 同构的核心引用面
            summary = {"task_id": out.get("task_id"),
                        "result_ref": out.get("result_ref"),
                        "report_sha256": out.get("report_sha256"),
                        "verified": True}
        core: list[FactRef] = []
        evidence: list[dict] = []
        authorized_values: set[str] = set()
        numeric_expected = False
        numeric_face = False   # U2-02：monthly 概览/品类数值面标记（异常时回退此值）
        projection_info: dict | None = None
        cohort_info: dict | None = None        # U3-02：cohort 投影审计面
        m13_info: dict | None = None            # U3-03：M13 投影审计面
        metric_info: dict | None = None         # MC-07E：metric_surface_v1 投影审计面
        analysis_info: dict | None = None       # M6-B5（候选）：analysis_surface_v1 投影审计面
        if summary and summary.get("verified") and summary.get("result_ref"):
            rp = Path(summary["result_ref"])
            if rp.is_file() and rp.name == "report.json":
                # ---- MC-07E：新图链报告（metric_surface_v1）→ 已签 project_metric_facts(expect_task_id, expect_sha)；
                # numeric_expected 如实为 True；任何异常 fail-closed（不吞为空就 published；非空不由 rows[0 贴值）----
                _rep_head = None
                try:
                    _rep_head = json.loads(rp.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    _rep_head = None
                if isinstance(_rep_head, dict) and (_rep_head.get("metric_surface") or {}).get("version") == "metric_surface_v1":
                    from unified_metric_projection import project_metric_facts  # 已签投影（旧 FactRef 真实对象）
                    _m_task = summary.get("task_id") or _rep_head.get("task_id")
                    _m_sha = summary.get("report_sha256")
                    # MC-07E：surface 内三份窗口/参数证词（surface / plan / raw_query20_envelope）必须一致；
                    # 单独篡改 surface.window 对已签 verifier 内部自洽，故在此做交叉核对（不一致 → fail-closed，数字不输出）。
                    def _win_witness_mismatch(surf: dict) -> str | None:
                        def _norm(w):
                            if not isinstance(w, dict):
                                return None
                            return (str(w.get("start")), str(w.get("end")), bool(w.get("right_open", True)))
                        ws = [_norm(surf.get("window")), _norm((surf.get("plan") or {}).get("window")),
                              _norm((surf.get("raw_query20_envelope") or {}).get("window"))]
                        if any(w is None for w in ws) or len(set(ws)) != 1:
                            return f"window witnesses disagree: surface={ws[0]} plan={ws[1]} envelope={ws[2]}"
                        kw = ((surf.get("provenance") or {}).get("dispatch") or {}).get("kwargs_without_factory") or {}
                        # MC-07E/revision2 N2：dispatch 的 start 与 end 均须等于窗口；dispatch 的 metric 须与 surface 一致；
                        # metric_code 三证词（surface/plan/envelope）必须一致
                        if kw.get("start") and str(kw.get("start")) != ws[0][0]:
                            return f"dispatch start {kw.get('start')} != window {ws[0][0]}"
                        if kw.get("end") and str(kw.get("end")) != ws[0][1]:
                            return f"dispatch end {kw.get('end')} != window {ws[0][1]}"
                        codes = [str(surf.get("metric_code") or ""), str((surf.get("plan") or {}).get("metric_code") or ""),
                                 str((surf.get("raw_query20_envelope") or {}).get("metric_code") or "")]
                        if kw.get("metric") and str(kw.get("metric")) != codes[0]:
                            return f"dispatch metric {kw.get('metric')} != surface metric_code {codes[0]}"
                        if len(set(codes)) != 1 or not codes[0]:
                            return f"metric_code witnesses disagree: surface={codes[0]} plan={codes[1]} envelope={codes[2]}"
                        return None
                    _wm = _win_witness_mismatch((_rep_head.get("metric_surface") or {}))
                    try:
                        if _wm is not None:
                            raise ValueError(_wm)
                        _proj = project_metric_facts(rp, expect_task_id=str(_m_task), expect_sha=str(_m_sha) if _m_sha else "")
                        core = list(_proj["fact_objects"])
                        numeric_expected = True
                        numeric_face = True
                        metric_info = {"projection": "project_metric_facts", "report_id": _proj["report_id"],
                                       "facts": _proj["n"], "metric_surface_version": _proj["metric_surface_version"],
                                       "report_sha256": _proj["report_sha"], "task_id": str(_m_task)}
                    except Exception as e:  # noqa: BLE001 — 投影/SHA/task 不符 → fail-closed（数字不输出，且如实为数值面未验证）
                        core = []
                        numeric_expected = True        # MC-07E：metric 报告即数值面；投影失败不得降为非数值面后 published
                        numeric_face = True
                        metric_info = {"projection": "project_metric_facts", "ok": False,
                                       "error_code": getattr(e, "code", type(e).__name__), "error_masked": str(e)[:200]}
                    summary = {**summary, "metric_surface": True}
                elif isinstance(_rep_head, dict) and (_rep_head.get("analysis_surface") or {}).get("contract") == "analysis_surface_v1":
                    # ---- M6-B5（候选）：八分析工具链报告（analysis_surface_v1）→ 候选 project_analysis_facts(expect_task_id, expect_sha)；
                    # numeric_expected 如实为 True；plan↔surface 窗口/参数/工具证词交叉核对；任何异常 fail-closed（数字不输出）----
                    _a_surf = _rep_head.get("analysis_surface") or {}
                    _a_plan = _rep_head.get("analysis_plan") or {}
                    _a_task = summary.get("task_id") or _rep_head.get("task_id")
                    _a_sha = summary.get("report_sha256")
                    try:
                        from analysis_surface_entry import check_window, window_request, SURFACE_VERSION as _A_VER
                        _w = _a_surf.get("window") or {}
                        _pw = _a_plan.get("window") or {}
                        if _a_plan.get("tool") != _a_surf.get("tool") or _a_plan.get("tool_params") != (_a_surf.get("params") or {}):
                            raise ValueError(f"analysis witnesses disagree: plan=({_a_plan.get('tool')}, {_a_plan.get('tool_params')}) surface=({_a_surf.get('tool')}, {_a_surf.get('params')})")
                        for _k in ("requested_start", "cohort_start", "cohort_end", "end_exclusive", "target_month", "right_open"):
                            if _k in _pw and _w.get(_k) != _pw[_k]:
                                raise ValueError(f"window witnesses disagree: {_k}: plan={_pw[_k]} surface={_w.get(_k)}")
                        for _pk in ("period_a", "period_b"):
                            if _pk in _pw:
                                for _k, _v in (_pw[_pk] or {}).items():
                                    if (_w.get(_pk) or {}).get(_k) != _v:
                                        raise ValueError(f"window witnesses disagree: {_pk}.{_k}: plan={_v} surface={(_w.get(_pk) or {}).get(_k)}")
                        _exp = window_request(_a_surf.get("tool"), dict(_a_surf.get("params") or {}))
                        if check_window(_a_surf.get("tool"), dict(_a_surf.get("params") or {})):
                            raise ValueError("analysis surface window refused by check_window")
                        for _k in ("requested_start", "cohort_start", "cohort_end", "end_exclusive", "target_month", "right_open"):
                            if _k in _exp and _w.get(_k) != _exp[_k]:
                                raise ValueError(f"surface window != window_request(params): {_k}: {_w.get(_k)} vs {_exp[_k]}")
                        if _a_surf.get("contract") != _A_VER or _rep_head.get("chain") != _A_VER:
                            raise ValueError("analysis surface contract/chain mismatch")
                        from unified_analysis_projection import project_analysis_facts  # 候选投影（旧 FactRef 真实对象）
                        _proj = project_analysis_facts(rp, expect_task_id=str(_a_task), expect_sha=str(_a_sha) if _a_sha else "")
                        core = list(_proj["fact_objects"])
                        numeric_expected = True
                        numeric_face = True
                        analysis_info = {"projection": "project_analysis_facts", "report_id": _proj["report_id"],
                                         "facts": _proj["n"], "analysis_surface_version": _proj["analysis_surface_version"],
                                         "report_sha256": _proj["report_sha"], "task_id": str(_a_task),
                                         "tool": _a_surf.get("tool"), "tool_status": _a_surf.get("status")}
                    except Exception as e:  # noqa: BLE001 — 投影/SHA/task/证词不符 → fail-closed（数字不输出，且如实为数值面未验证）
                        core = []
                        numeric_expected = True        # 分析报告即数值面；投影失败不得降为非数值面后 published
                        numeric_face = True
                        analysis_info = {"projection": "project_analysis_facts", "ok": False,
                                         "error_code": getattr(e, "code", type(e).__name__), "error_masked": str(e)[:200]}
                    summary = {**summary, "analysis_surface": True}
                try:
                    rep = json.loads(rp.read_text(encoding="utf-8"))
                    if summary.get("metric_surface") or summary.get("analysis_surface"):
                        raise _MetricReportHandled()   # MC-07E/M6-B5：metric/analysis 报告已由上方专用投影处理；跳过旧 monthly/cohort/M13 投影
                    execs = ((rep.get("stats") or {}).get("monthly") or {}) \
                        .get("executions") or []
                    fp = (rep.get("stats") or {}).get("monthly") or {}
                    months_list = sorted({v for v in (fp.get("fixed_params") or {}).values()
                                           if isinstance(v, str) and len(v) == 7
                                           and v[4] == "-"})
                    month = months_list[-1] if months_list else None
                    # U2-02：数值面判定收窄——仅 monthly 概览(revenue列)或品类
                    # (category+amount列)报告面视为数值型；cohort/logistics 等其它
                    # commerce 面（无 monthly execs）不误标（否则合法空数字面被误
                    # verification_failed，MT05-T2/RT01 回归暴露）。
                    cols0 = (execs[0] or {}).get("columns") or [] if execs else []
                    cat_face = any(
                        {"category", "amount"} <= set((e or {}).get("columns") or [])
                        for e in execs if isinstance(e, dict))
                    numeric_expected = ("revenue" in cols0) or cat_face
                    numeric_face = numeric_expected
                    # ---- 概览行（U2-02-R2：逐行 ym 期绑定——不再 rows[0] 贴末月；
                    # 含 ym 的行直接核该行月份） ----
                    ex = execs[0] if execs else None
                    cols = cols0
                    rows = (ex or {}).get("rows") or []
                    if rows and cols and month is not None:
                        ci = {c: i for i, c in enumerate(cols)}
                        for row_i, row0 in enumerate(rows):
                            row_ym = row0[ci["ym"]] if "ym" in ci else None
                            row_period = (row_ym if isinstance(row_ym, str)
                                           and len(row_ym) == 7 and row_ym[4] == "-"
                                           else month)
                            for mid, col, unit in (
                                    ("m01_monthly_goods_revenue_delivered_brl",
                                     "revenue", "BRL"),
                                    ("m02_valid_delivered_orders", "orders", "count"),
                                    ("m04_avg_order_value_delivered_brl",
                                     "avg_order_value", "BRL/订单")):
                                if col not in ci:
                                    continue
                                raw = row0[ci[col]]
                                val = (f"{float(raw):.2f}" if unit == "BRL"
                                        else str(raw))
                                core.append(FactRef(
                                    metric_id=mid, value=val, unit=unit,
                                    period=row_period, filters={"period": row_period},
                                    source_field=(f"stats.monthly.executions[0]"
                                                   f".rows[{row_i}].{col}"),
                                    child_task_id=str(summary.get("task_id")),
                                    report_sha=str(summary.get("report_sha256") or ""),
                                    report_path=str(rp)))
                    # ---- U2-02：品类贡献投影（请求月绑定/全量Decimal守恒/范围核对） ----
                    from unified_report_projection import \
                        project_category_factrefs
                    ctxo = out.get("context") or {}
                    req_period = ((ctxo.get("explicit_filters") or {})
                                   .get("period")) or \
                                ((ctxo.get("inherited_filters") or {})
                                  .get("period"))
                    proj = project_category_factrefs(
                        rep, requested_period=req_period,
                        child_task_id=str(summary.get("task_id")),
                        report_sha=str(summary.get("report_sha256") or ""),
                        report_path=str(rp))
                    core.extend(proj.core)
                    # ---- U3-03（RT-10）：M13 月度链投影（分子/有效分母/率） ----
                    from unified_report_projection import project_m13_factrefs
                    _m13 = project_m13_factrefs(
                        rep, child_task_id=str(summary.get("task_id")),
                        report_sha=str(summary.get("report_sha256") or ""),
                        report_path=str(rp))
                    m13_info = {"extraction_ok": _m13.extraction_ok, **_m13.detail,
                                "note": _m13.note}
                    if _m13.extraction_ok:
                        core.extend(_m13.core)
                        if not numeric_face:
                            numeric_face = True
                            numeric_expected = True
                    # ---- U3-02（MT-04）：cohort（已送达订单总体）真实结果投影 ----
                    # 与 monthly 面互斥：非 monthly_ops 链且报告含 stats.cohort。
                    # 守恒不成立 → 不发布任何 cohort 行，且该报告面为数值型
                    # （numeric_expected=True → compose_response 判 verification_failed）。
                    if str(rep.get("chain") or "") != "monthly_ops" and \
                            (rep.get("stats") or {}).get("cohort"):
                        from unified_report_projection import project_cohort_factrefs
                        cproj = project_cohort_factrefs(
                            rep, child_task_id=str(summary.get("task_id")),
                            report_sha=str(summary.get("report_sha256") or ""),
                            report_path=str(rp))
                        cohort_info = {
                            "extraction_ok": cproj.extraction_ok,
                            "conservation_ok": cproj.conservation_ok,
                            "conservation": cproj.conservation_detail,
                            "categories": cproj.categories, "period": cproj.period,
                            "note": cproj.note}
                        numeric_face = True
                        numeric_expected = numeric_face
                        if cproj.extraction_ok:
                            core.extend(cproj.core)

                    projection_info = {
                        "months_seen": proj.months_seen,
                        "bound_month": proj.bound_month,
                        "months_bound": proj.months_bound,
                        "scope_expanded": proj.scope_expanded,
                        "extraction_ok": proj.extraction_ok,
                        "conservation_ok": proj.conservation_ok,
                        "conservation": proj.conservation_detail,
                        "requested_period": req_period,
                        "note": proj.note,
                    }
                except _MetricReportHandled:
                    pass                                   # metric 分支结果保留（core/numeric_expected/metric_info 已设）
                except (ValueError, KeyError, IndexError, TypeError):
                    # 解析失败：仅数值面按提取失败处理（非数值面维持原行为）
                    core = []
                    numeric_expected = numeric_face
        if out.get("action") == "knowledge" or out.get("capability_effective") == \
                "business_knowledge_agent":
            # MC-07E：KB provenance 由本 turn 已验证 pin/reader 真实返回（legacy→旧 commerce-m5-kb-v1；kb514→pin 的
            # kb_version/release_seq/manifest_sha256/index_version）；不把 kb514 回答贴旧 kbversion，也不把旧回答贴新。
            _snap_kb = _TURN_SNAPSHOT.get(None)
            _kb_ev = (_snap_kb.kb_evidence() if _snap_kb is not None
                      else {"kind": "kb", "kb_version": "commerce-m5-kb-v1", "source": "commerce_m5_kb", "namespace": "legacy"})
            _kd_pre = out.get("knowledge_delivery") or {}
            _kd_ver = _kd_pre.get("kb_version")
            if _kb_ev.get("namespace") == "legacy" and _kd_ver and _kd_ver != _kb_ev.get("kb_version"):
                # 旧会话：knowledge 子层回报的 kb_version 与旧 pin 不一致 → 如实标注，不贴新
                _kb_ev = {**_kb_ev, "kb_version_reported_by_child": str(_kd_ver)[:64], "version_untrusted": True}
            evidence.append({**_kb_ev, "entry_id": "cited_in_answer",
                              "note": "session.ask 返回面仅含 answer 文本（其中引用 "
                                      "entry_id/kb_version）；结构化条目不在 U1-05 "
                                      "运行时所有权内，故以 cited_in_answer 如实标注"})
        pack = out.get("research_pack") or {}
        # U2-04 turn29：研究数字授权与证据面路由顺序无关——只要存在本请求已经
        # actual task tool_call_id→Research 身份关联得到的可信 research_pack
        #（混合路径仅由可信信封 local_sources 构造；伪Research/未知/歧义ID
        # 不产生该pack），即接线授权；Commerce先路由不再漏授权合法IBGE事实。
        trusted_research_pack = bool(isinstance(pack, dict)
                                      and (pack.get("local_sources")
                                           or pack.get("results")
                                           or pack.get("fetch")))
        # U3-01：混合轮网页来源（非 local_verified）同样形成证据记录（URL/日期可核）；
        # 证据面用来源视图，叙述数字授权集仍只取可信 pack（不放宽）。
        sources_view = {"results": [
            {"title": s.get("title"), "url": s.get("url") or s.get("original_url"),
             "published_date": s.get("published_date") or s.get("published_at")}
            for s in (out.get("sources") or []) if isinstance(s, dict)]} \
            if out.get("sources") else None
        if trusted_research_pack:
            ev_pack = pack
        elif out.get("capability_effective") == "web_research_agent":
            ev_pack = pack
        else:
            ev_pack = sources_view            # None=无来源，不生成证据（既有行为）
        if ev_pack is not None:
            fetch_info = ev_pack.get("fetch") if isinstance(ev_pack.get("fetch"), dict) else {}
            fetch_info = fetch_info or {}
            # URL 优先真实 fetch 面逐字取用；answer 正则兜底（不编造）
            url = None
            if not fetch_info.get("error"):
                url = fetch_info.get("final_url") or fetch_info.get("url")
            if not url:
                for r0 in (ev_pack.get("results") or [])[:1]:
                    if isinstance(r0, dict) and r0.get("url"):
                        url = r0["url"]
                        break
            if not url:
                ans = str(out.get("answer") or "")
                m = _URL_RE.search(ans)
                url = (m.group(0).rstrip(".,;") if m else
                        "（answer 未含可解析 URL——如实标注，不编造）")
            ev = save_web_evidence(
                title="web_research 子层真实检索（确定性单发：多源含官方域限+真实抓取）",
                url=url,
                retrieved_at_utc=str(pack.get("retrieved_at_utc") or
                                      time.strftime("%Y-%m-%dT%H:%M:%S+00:00",
                                                     time.gmtime())),
                fetched_at_utc=fetch_info.get("fetched_at_utc"),
                status=fetch_info.get("status"),
                claim_type="background_correlation")
            if fetch_info.get("sha256"):
                ev["content_sha256"] = fetch_info["sha256"]
            if fetch_info.get("page_published_date"):
                ev["page_published_date"] = fetch_info["page_published_date"]
            evidence.append(ev)
            authorized_values = self._numeric_whitelist_from_research_pack(pack)
        # U3-03：数值型经营轮（含混合轮）主答复=确定性交付摘要；模型转述降为诊断草稿
        # U3-04（actual12）：本轮知识分部——仅来自捕获的 kb_result；路由到知识但无可信
        # 条目 → 分部 evidence_ok=False（partial_failure），不让经营成功冒充知识已交付
        _kd = out.get("knowledge_delivery")
        if _kd is not None:
            mixed_parts = list(mixed_parts or [])
            mixed_parts.append({"part_id": "part_knowledge", "kind": "kb",
                                "required": True, "evidence_ok": _kd.get("ok") is True,
                                "reason": _kd.get("reason"), "kb_version": _kd.get("kb_version")})
        _delivery = ({"task_state": (out.get("commerce_summary") or out).get("state")
                      if (out.get("commerce_summary") or out.get("task_id")) else None,
                      "has_sources": bool(out.get("sources")),
                      "sources_failed": any(
                          (mp or {}).get("evidence_ok") is False
                          for mp in (mixed_parts or [])),
                      "knowledge": _kd}
                     if (summary is not None or _kd is not None) else None)
        resp = compose_response(
            deterministic_summary=_delivery is not None, delivery=_delivery,
            request_id=f"u105:{conv}:{uuid.uuid4().hex[:8]}",
            core_factrefs=core, main_sections={
                "intro": "统一 API 组装回复：核心数字区直接来自已验证 Commerce Report。",
                # U2-04 turn29：叙述校验对象=完整有界模型正文（model_answer_text=
                # 拼接确定性引用脚注前的原文，代码持有边界，非marker切段）；不再
                # 以1200前缀决定合法/非法——1100前后同事实同判，模型不能把坏数
                # 藏在1200后或自称脚注绕过；格式器元数据（SHA/URL）不在扫描面。
                "narrative": str(out.get("model_answer_text")
                                  or out.get("answer") or ""),
                "background": ""},
            evidence=evidence, mixed_parts=mixed_parts,
            authorized_values=authorized_values or None,
            numeric_expected=numeric_expected)
        # U3-02：HTTP 面核心数字行携带组件类型（M16 numerator/denominator）
        _comp_by = {(f.metric_id, f.source_field): f.component for f in core
                    if getattr(f, "component", "")}
        for _r in resp["sections"]["core_numbers"]["rows"]:
            if not _r.get("component") and _comp_by.get(
                    (_r.get("metric_id"), _r.get("source_field"))):
                _r["component"] = _comp_by[(_r.get("metric_id"), _r.get("source_field"))]
        if metric_info is not None:
            out["metric_projection"] = metric_info     # MC-07E：metric_surface 投影审计面
        if analysis_info is not None:
            out["analysis_projection"] = analysis_info  # M6-B5：analysis_surface 投影审计面
        if m13_info is not None:
            out["m13_projection"] = m13_info           # U3-03：M13 守恒审计面
        if resp.get("delivery_summary_applied"):
            _draft = str(out.get("model_answer_text") or out.get("answer") or "")
            out["model_narrative_draft"] = _draft or None
            _summary_text = str(resp["sections"]["main_agent_text"]["narrative"] or "")
            _text = _summary_text
            if out.get("sources") or mixed_parts:
                # U3-03 候选2：混合问题必须回答研究子问题——可读研究事实段
                _failed = any((mp or {}).get("evidence_ok") is False for mp in (mixed_parts or []))
                _facts, _n = _research_facts_section(out.get("sources") or [], parts_failed=_failed)
                _text = _text + _facts
                out["research_facts"] = {"sources_shown": _n, "parts_failed": _failed,
                                         "sources_total": len(out.get("sources") or [])}
            # U3-04（actual12）：知识口径段（成功=条目+版本；失败=如实说明）
            from unified_response import knowledge_section as _ks
            _ktext, _kok = _ks(_kd)
            if _ktext:
                _text = _text + ("\n" if _text and not _text.endswith("\n") else "") + _ktext
                out["knowledge_section_published"] = _kok
            out["answer"] = (_append_citation_footer(_text, out.get("sources") or [])
                             if out.get("sources") else _text)
            out["answer_is_deterministic_delivery_summary"] = True
        if projection_info is not None:
            out["category_projection"] = projection_info   # U2-02：范围/守恒审计面
        if cohort_info is not None:
            out["cohort_projection"] = cohort_info   # U3-02：cohort 守恒审计面
            # U2-02-R2：报告执行范围超出用户请求月份 → 诚实降级 partial_failure
            #（不隐藏已执行范围、不事后滤行；请求月内已验证事实仍可见并如实标注）
            if projection_info.get("scope_expanded"):
                resp["status"] = "partial_failure"
                resp.setdefault("unavailable", []).append({
                    "part_id": "scope_mismatch", "kind": "commerce_scope",
                    "ok": False, "status_code": "SCOPE_EXPANDED",
                    "detail": (f"report executed months {projection_info.get('months_seen')} "
                                f"exceed requested periods "
                                f"{projection_info.get('requested_period')}（范围不符如实"
                                f"拒绝发布；请求月内已验证事实保留可见，不事后滤行）")})
        out["guard"] = {"status": resp["status"],
                         "verify": verify_response(resp),
                         "numbers_rows": len(resp["sections"]["core_numbers"]["rows"]),
                         "unavailable": resp["unavailable"],
                         # U2-02：HTTP 面直接携带已验证核心数字行（真实值/期/单位/
                         # locator/child/SHA；router 剥 guard_response 的缺口已另报
                         # root 申请精确额外路径，本字段在既有授权面内先行可见）：
                         "core_numbers": [
                            {"metric_id": r.get("metric_id"), "value": r.get("value"),
                             "unit": r.get("unit"), "period": r.get("period"),
                             "filters": r.get("filters"),
                             "category": r.get("category"),
                             "source_field": r.get("source_field"),
                             "child_task_id": r.get("child_task_id"),
                             "report_sha": r.get("report_sha"),
                              "component": r.get("component") or None,
                             "verification_ok": bool((r.get("verification") or {}).get("ok"))}
                            for r in resp["sections"]["core_numbers"]["rows"]]}
        out["evidence"] = evidence          # U1-07：响应顶层 evidence（HTTP 面可见）
        out["guard_response"] = resp
        return out

    def _turn_guard(self, out: dict, conv: str, turn_questions: dict | None, **kw):
        """U3-01：能力组合轮守卫入口——把本轮解析上下文（显式/继承月份）交给
        _with_guard（范围绑定用）；显式 supervisor 轮无该上下文=既有行为。"""
        ctx = (turn_questions or {}).get("context")
        if ctx and isinstance(out, dict) and "context" not in out:
            out = {**out, "context": ctx}
        return self._with_guard(out, conv, **kw)

    # ---- legacy fire-and-forget（后台线程启动任务；立即返回） ----
    def submit_task_background(self, query: str, thread_id: str,
                                on_event=None) -> dict:
        """旧 /api/task 语义：后台线程完成真实提交+等待收口；立即返回回执。
        on_event(thread_id, kind, data) 回调供 WS hub 推真实 monitor_event。"""
        conv, _ = self.resolve_conversation(thread_id)
        t = threading.Thread(target=self._bg_run, args=(query, thread_id, conv, on_event),
                              daemon=True, name=f"u105-bg-{thread_id[:8]}")
        t.start()
        return {"thread_id": thread_id, "conversation_id": conv}

    def _bg_run(self, query: str, thread_id: str, conv: str, on_event) -> None:
        def emit(kind, data):
            if on_event:
                try:
                    on_event(thread_id, kind, data)
                except Exception:  # noqa: BLE001
                    pass
        emit("session_created", {"path": str(self.root / conv)})
        task_id = None
        state = None
        try:
            out = self.ask(query, thread_id=thread_id)
            # ConversationSession.ask 返回扁平键（task_id/state 顶层）；supervisor
            # 模式返回 commerce_summary——两种面都如实兼容。
            summary = out.get("commerce_summary") or {}
            task_id = out.get("task_id") or summary.get("task_id")
            state = out.get("state") or summary.get("state")
            emit("assistant_call", {"assistant_name":
                                      out.get("capability_effective") or "commerce_analysis",
                                      "args": {"query": query[:200]}})
            emit("tool_start", {"tool_name": "commerce_report",
                                 "args": {"task_id": task_id}})
            if task_id and state not in ("succeeded", "failed", "cancelled",
                                          "awaiting_clarification", "interrupted"):
                for _ in range(2400):
                    try:
                        st = self.capability.get(conv, task_id).get("state")
                    except Exception:  # noqa: BLE001
                        st = None
                    if st and st in ("succeeded", "failed", "cancelled",
                                      "awaiting_clarification", "interrupted"):
                        state = st
                        break
                    time.sleep(0.05)
            emit("task_result", {"result": json.dumps(
                {"thread_id": thread_id, "task_id": task_id, "state": state,
                  "guard_status": (out.get("guard") or {}).get("status"),
                  "answer_head": str(out.get("answer") or "")[:300]},
                ensure_ascii=False)})
        except Exception as e:  # noqa: BLE001 — 真实失败如实上报（脱敏）
            emit("error", {"error": f"{type(e).__name__}: {str(e)[:200]}",
                            "task_id": task_id, "state": state})

    # ---- 状态/取消/健康 ----
    @staticmethod
    def _observation_view(obs: dict | None) -> dict | None:
        """dispatcher 观测白名单投影（绝不泄露内部 space/SDK 对象进 API 响应）。"""
        if not obs:
            return None
        return {k: obs[k] for k in _OBS_KEYS if k in obs}

    def task_status(self, task_id: str) -> dict:
        """跨会话查任务（经 dispatcher observation + 原始行；NF2 透出脱敏原因）。"""
        obs = self.dispatcher.observation(task_id)
        conn = sqlite3.connect(str(self._alias_db), isolation_level=None)
        conn.row_factory = sqlite3.Row
        convs = [r["conversation_id"] for r in
                  conn.execute("SELECT conversation_id FROM thread_alias").fetchall()]
        conn.close()
        for conv in convs:
            session = self._session(conv)
            try:
                g = self.capability.get(conv, task_id)
            except Exception:  # noqa: BLE001 — 非本会话任务（归属守卫拒绝）→ 下一会话
                continue
            if g and g.get("state"):
                out = {"task_id": task_id, "state": g.get("state"),
                        "conversation_id": conv,
                        "in_flight": self._observation_view(obs),
                        "error_message_masked": self._error_message_masked(conv, task_id)}
                v = self.capability.verified_result_ref(conv, task_id)
                out["result_ref"] = v.get("result_ref")
                out["report_sha256"] = v.get("report_sha256")
                out["verified"] = v.get("verified")
                return out
        return {"task_id": task_id, "state": None,
                 "in_flight": self._observation_view(obs),
                 "error_message_masked": None}

    def cancel_task(self, task_id: str) -> dict:
        for conv in self._known_conversations():
            try:
                g = self.capability.get(conv, task_id)
            except Exception:  # noqa: BLE001
                continue
            if g and g.get("state"):
                obs = self.dispatcher.observation(task_id)
                if g["state"] in ("queued", "running", "awaiting_clarification"):
                    res = self.capability.cancel(conv, task_id)
                    obs = self.dispatcher.observation(task_id)
                    return {"task_id": task_id, "cancel": res, "state_after":
                             self.capability.get(conv, task_id).get("state"),
                             "in_flight": self._observation_view(obs),
                             "permit_released": bool((obs or {}).get("released"))}
                return {"task_id": task_id, "cancel": None, "state_after": g["state"],
                         "in_flight": self._observation_view(obs),
                         "permit_released": bool((obs or {}).get("released")),
                         "note": "already_terminal_noop"}
        return {"task_id": task_id, "cancel": None, "state_after": None,
                 "permit_released": False}

    def _known_conversations(self) -> list[str]:
        conn = sqlite3.connect(str(self._alias_db), isolation_level=None)
        rows = [r[0] for r in conn.execute(
            "SELECT conversation_id FROM thread_alias").fetchall()]
        conn.close()
        return rows

    def thread_status(self, thread_id: str) -> dict:
        """thread_id → 会话任务清单（状态追踪面；NF2 error_message_masked 透出）。"""
        conv, _ = self.resolve_conversation(thread_id)
        session = self._session(conv)
        conn = sqlite3.connect(str(session.space.tasks_db), isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT task_id, state, error_code, error_message_masked, "
                "result_ref, created_at_utc, updated_at_utc FROM commerce_tasks "
                "ORDER BY created_at_utc").fetchall()
        except sqlite3.OperationalError:
            rows = []
        finally:
            conn.close()
        tasks = []
        for r in rows:
            tasks.append({"task_id": r["task_id"], "state": r["state"],
                           "error_code": r["error_code"],
                           "error_message_masked": self._error_message_masked(
                               conv, r["task_id"]),
                           "result_ref": r["result_ref"],
                           "created_at_utc": r["created_at_utc"],
                           "updated_at_utc": r["updated_at_utc"]})
        return {"thread_id": thread_id, "conversation_id": conv, "tasks": tasks,
                 "last_task_id": (tasks[-1]["task_id"] if tasks else None)}

    def health(self) -> dict:
        st = self.dispatcher.stats() or {}
        inflight_n = sum(int(v) for v in (st.get("inflight") or {}).values())
        queued_n = sum(int(v) for v in (st.get("queues") or {}).values())
        # U1-07（用户方案 A 授权，CI-05）：active_business 口径=inflight_n——
        # 「活跃」=真实并发执行中（容量 2 纪律的观测对象）；queued 单独透出。
        return {"pid": os.getpid(), "process_count": 1, "workers": 1,
                 "dispatcher_capacity": int(st.get("capacity") or 0),
                 "active_business": inflight_n,
                 "inflight_total": inflight_n, "queued_total": queued_n,
                 "stats": st,
                 "catalog_extension": self._catalog_reg.get("applied"),
                 "model": self.model_name or "default"}

    def shutdown(self) -> None:
        self.dispatcher.shutdown()
        try:
            self.capability.shutdown()
        except Exception:  # noqa: BLE001 — 收尾尽力而为
            pass


def _research_facts_section(sources: list, *, parts_failed: bool = False) -> tuple:
    """U3-03 候选2：由研究子层已验证的结构化来源确定性生成可读背景事实段（不发布父
    模型草稿；不扩大经营数字白名单——本段在 guard 之后追加，仅含来源自带字段）。
    - local_verified：发布方、URL 或本地 doc_id、event_period、发布时间、事实值与局限；
      回顾性资料显式标注「非同期」；
    - web：标题/URL；无发布日期者标注「不作同期依据」；
    - 公开资料标注「非平台数据口径」；与经营数字相互独立、不作因果结论；
    - 无来源或分部失败如实写明，不把研究未交付说成成功。"""
    # U3-03 候选3：总标题用中性表述——不把全部来源统称「已核」或「同期」；本地已核
    # 文档、回顾性资料、无日期网页由各条目分别标注。
    lines = ["", "【背景与研究事实（研究子层返回的来源：本地已核文档与网页片段分列标注；"
              "公开资料，非平台数据口径；与上述经营数字相互独立，不作因果结论）】"]
    shown = 0
    for s in (sources or [])[:6]:
        if not isinstance(s, dict):
            continue
        if s.get("kind") == "local_verified":
            shown += 1
            ident = (f"来源 {s.get('original_url') or s.get('archive_url')}"
                     if (s.get("original_url") or s.get("archive_url"))
                     else f"本地已核文档 doc_id={s.get('doc_id')}")
            lim = str(s.get("limitations") or "")
            period = str(s.get("event_period") or "未标注事件期")
            era = "（回顾性资料，非同期）" if ("回顾" in lim or "回顾" in period) else ""
            lines.append(f"- {(s.get('publisher') or s.get('doc_id') or '已核来源')}｜{ident}｜"
                         f"事件期 {period}｜发布 {s.get('published_at') or '未标注'}{era}")
            for f in (s.get("facts") or [])[:3]:
                if isinstance(f, dict):
                    lines.append(f"  · {f.get('fact')}：{f.get('value')} {f.get('unit') or ''}".rstrip())
            if lim:
                lines.append(f"  · 局限：{lim[:160]}")
        elif s.get("kind") == "web":
            shown += 1
            d = s.get("published_date")
            lines.append(f"- 网页《{(s.get('title') or '')[:60]}》｜{s.get('url')}｜"
                         + (f"发布日期 {d}" if d else "无发布日期（不作同期依据）"))
    if shown == 0:
        lines.append("- 研究分部本轮未返回可核的结构化来源。")
    if parts_failed:
        lines.append("- 部分研究分部未交付可核来源（见分部结果），以上背景不完整。")
    return "\n".join(lines), shown
