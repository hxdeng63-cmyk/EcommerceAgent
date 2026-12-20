# -*- coding: utf-8 -*-
"""M5-05 commerce 业务 worker（所有权：services/commerce_worker.py，新文件）。

技术选择（root 已授权方案；04 公开入口 run_commerce_graph 为同步 stream）：
- 有界 ThreadPoolExecutor worker 线程内调用 04 原入口（不复制业务实现）；
- SqliteSaver 的 sqlite3 连接在正确 worker 生命周期内创建/关闭（checkpoint 文件
  output/commerce/<ct_id>/checkpoint.sqlite；独立 commerce 命名空间）；
- FastAPI 事件循环不被有界 SQL/RAG/模型调用阻塞（业务全在 worker 线程）；
- runtime/连接/SDK 对象不进 checkpoint（04 state 仅业务数据）；不向同步入口硬塞
  AsyncSqliteSaver；取消经 cancel_check 在 04 节点边界生效，终态不可倒退。
- 事件投影：04 实际执行路径事件 → 00 commerce_m5/task_event@1 类型枚举（API 流）；
  04 全量事件由 04 runner 落盘 events.json artifact（不受枚举限制，可下载审计）。
"""
from __future__ import annotations

import hashlib
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (str(REPO / "services"), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

from commerce_events import EventStore  # noqa: E402
from commerce_tasks import (TERMINAL_STATES, TaskStore,  # noqa: E402
                             now_utc)

# 04 事件 type → (00 node, 00 type)；未列出的 04 中间事件不入 API 流（留 artifact 审计）
PROJECT_MAP = {
    "plan_planned": ("planner", "plan_ok"),
    "plan_clarify": ("clarify", "plan_clarify"),
    "plan_rejected": ("rejected", "plan_rejected"),
    "sql_ok": ("sql", "sql_ok"),
    "retrieve_ok": ("retrieve", "retrieve_ok"),
    "analysis_ok": ("analysis", "analysis_ok"),
    "validate_ok": ("validate", "validate_ok"),
    "validate_fail": ("validate", "validate_fail"),
    "report_ok": ("report", "report_ok"),
    "task_cancelled": (None, "task_cancelled"),  # node 沿用 04 实际节点
}

TERMINAL_BY_DECISION = {
    "complete_verified": "succeeded",
    "partial_with_limitations": "succeeded",
    "clarify": "awaiting_clarification",
    "unsupported": "failed",
    "failed": "failed",
    "cancelled": "cancelled",
}

# M6-B5（候选）：分析面澄清链（= analysis_surface_entry.CHAIN 的固定契约值；本模块不引入
# analysis 入口依赖，由 candidate 测试断言二者相等）。仅当 awaiting 任务的 plan 属该链时，
# _finish 保留原澄清 code/message；legacy 链保持原 generic AWAITING_CLARIFICATION 不变。
ANALYSIS_CHAIN = "analysis_surface_v1"


def new_event_id(seed: str) -> str:
    return "ce_" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]


def project_event(ev04: dict, task_id: str) -> dict | None:
    """04 事件 → 00 契约投影（无映射返回 None）。versions 仅在三元齐全且非空时携带
    （00 versions additionalProperties:false 且必须为非空字符串）。"""
    m = PROJECT_MAP.get(str(ev04.get("type") or ""))
    if m is None:
        return None
    node00, type00 = m
    out = {"contract": "commerce_m5/task_event@1",
            "event_id": str(ev04.get("event_id") or new_event_id(
                f"{task_id}:{ev04.get('type')}:{ev04.get('ts_utc')}")),
            "task_id": task_id,
            "ts_utc": str(ev04.get("ts_utc") or now_utc()),
            "node": node00 if node00 is not None else str(ev04.get("node") or "lifecycle"),
            "type": type00}
    v = ev04.get("versions") or {}
    d6, cv, iv = v.get("d6_data_version"), v.get("corpus_version"), v.get("index_version")
    if all(isinstance(x, str) and x for x in (d6, cv, iv)):
        out["versions"] = {"d6_data_version": d6, "corpus_version": cv, "index_version": iv}
    return out


class CommerceWorker:
    """有界业务 worker 池（每任务一线程；checkpoint 连接在本线程生命周期内）。"""

    def __init__(self, *, task_store: TaskStore, event_store: EventStore,
                 output_root: str | Path, max_workers: int = 2, runner=None,
                 drain_timeout_s: float = 15.0, atomic=None):
        self.tasks = task_store
        self.events = event_store
        self.atomic = atomic  # ROOT-M5-05-TERMINAL-EVENT-ATOMIC：跨库原子事务层
        self.output_root = Path(output_root)
        self.runner = runner or self._default_runner
        self.max_workers = max_workers
        self.drain_timeout_s = drain_timeout_s
        self._pool: ThreadPoolExecutor | None = None
        self._futs: set = set()

    def start(self) -> None:
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=self.max_workers,
                                             thread_name_prefix="commerce-worker")

    def shutdown(self, *, wait: bool = False) -> None:
        if self._pool is not None:
            from concurrent.futures import wait as _fut_wait
            futs = list(self._futs)
            self._pool.shutdown(wait=False, cancel_futures=not wait)
            if wait and futs:
                _fut_wait(futs, timeout=self.drain_timeout_s)  # 有界收尾（不无限阻塞）
            self._pool = None
            self._futs.clear()

    # ---- 提交（API 线程调用；task_created 事件在此原子发出） ----
    def submit_created(self, task_id: str, question_raw: str) -> int:
        seq = self.atomic.submit_created(task_id, {
            "contract": "commerce_m5/task_event@1",
            "event_id": new_event_id(f"{task_id}:task_created:{now_utc()}:{uuid.uuid4().hex}"),
            "task_id": task_id, "ts_utc": now_utc(), "node": "lifecycle",
            "type": "task_created"})
        return seq

    def _pool_submit(self, task_id: str, question_raw: str) -> None:
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=self.max_workers,
                                             thread_name_prefix="commerce-worker")
        fut = self._pool.submit(self._run_task, task_id, question_raw)
        self._futs.add(fut)
        fut.add_done_callback(self._futs.discard)

    def submit(self, task_id: str, question_raw: str) -> int:
        """创建事件原子落库 + 入池（submit_created + pool 合并入口）。"""
        seq = self.submit_created(task_id, question_raw)
        self._pool_submit(task_id, question_raw)
        return seq

    # ---- 生命周期事件 ----
    # 终态事件由 finish_task 在状态同一事务内原子落库（ROOT-M5-05-TERMINAL-EVENT-ATOMIC）；
    # task_created 由 submit_created 原子落库。

    # ---- 主执行（worker 线程） ----
    def _run_task(self, task_id: str, question_raw: str) -> None:
        if not self.tasks.transition(task_id, "running"):
            return  # queued→running 失败（如已 cancelled/interrupted）：不启动业务
        task_dir = self.output_root / task_id
        ckpt_path = task_dir / "checkpoint.sqlite"
        conn = None
        status = "failed"
        try:
            # SqliteSaver 连接：本 worker 线程生命周期内创建/关闭（不跨线程共享）
            import sqlite3 as _s3
            from langgraph.checkpoint.sqlite import SqliteSaver
            task_dir.mkdir(parents=True, exist_ok=True)
            conn = _s3.connect(str(ckpt_path), check_same_thread=False)
            saver = SqliteSaver(conn)

            def observer(ev04: dict) -> None:
                self._on_graph_event(task_id, ev04)

            def cancel_check() -> bool:
                return self.tasks.is_cancel_requested(task_id)

            res = self.runner(question_raw, task_id, checkpointer=saver,
                               thread_id=task_id, observer=observer,
                               cancel_check=cancel_check, out_dir=task_dir)
            status = str(res.get("status") or "failed")
            self._finish(task_id, res, task_dir, ckpt_path, saver)
        except Exception as e:  # noqa: BLE001 — worker 意外异常：结构化失败（掩码；原子）
            from m4_llm_client import mask_secrets
            code = type(e).__name__
            decision_ref = str(task_dir / "decision.json") \
                if (task_dir / "decision.json").exists() else None
            self.atomic.finish_task(
                task_id, to_state="failed",
                event={"contract": "commerce_m5/task_event@1",
                        "event_id": new_event_id(f"{task_id}:task_failed:{now_utc()}:"
                                                  f"{uuid.uuid4().hex}"),
                        "task_id": task_id, "ts_utc": now_utc(), "node": "lifecycle",
                        "type": "task_failed"},
                error={"code": code[:64], "message_masked": mask_secrets(str(e))[:300]},
                result_ref=decision_ref)
        finally:
            if conn is not None:
                conn.close()  # checkpoint 连接在 worker 生命周期内关闭（preflight F1 同流程）

    def _on_graph_event(self, task_id: str, ev04: dict) -> None:
        proj = project_event(ev04, task_id)
        if proj is None:
            return
        set_chain = None
        to_state = None
        if proj["type"] == "plan_ok":
            # chain 在 plan_ok 冻结（00 chain 规则：识别事件后不可再 null）
            chain = ((ev04.get("payload_summary") or {}).get("chain"))
            if chain in ("monthly_ops", "logistics_bad_review"):
                set_chain = chain
        elif proj["type"] == "plan_clarify":
            # M6-B5（候选）：clarify 事件+进度照常入流；状态迁移改由 _finish 与
            # error_code/error_message_masked/plan_ref/result_ref 单事务原子落定。
            # 原实现在此先落 awaiting_clarification，_finish 的 finish_task 因源状态
            # 不符（awaiting_clarification 仅允许 running→）返回 False，澄清元数据全丢，
            # 且 wait_settled 会在 plan.json 落盘前返回，下游无法按澄清类型恢复参数。
            to_state = None
        self.atomic.append_event_and_progress(
            task_id, proj, progress_node=proj["node"], set_chain=set_chain,
            to_state=to_state, require_running=proj["type"] == "task_cancelled")

    def _finish(self, task_id: str, res: dict, task_dir: Path, ckpt_path: Path,
                saver) -> None:
        import json as _json
        from commerce_contracts import plan_fingerprint
        decision = res.get("decision") or {}
        status = str(decision.get("status") or res.get("status") or "failed")
        target = TERMINAL_BY_DECISION.get(status, "failed")
        # checkpoint 关闭重开读回（真实 Graph 状态证据；连接关闭后独立重开）
        try:
            from agent.commerce.graph import reopen_checkpoint_state
            reopen = reopen_checkpoint_state(ckpt_path, task_id)
            (task_dir / "checkpoint_reopen.json").write_text(
                _json.dumps(reopen, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:  # noqa: BLE001 — 重开失败显式记录，不伪装可读
            (task_dir / "checkpoint_reopen.json").write_text(
                _json.dumps({"reopen": "failed"}, ensure_ascii=False, indent=1),
                encoding="utf-8")
        plan = res.get("final_state") or {}
        plan_dict = (plan.get("plan") or {}) if isinstance(plan, dict) else {}
        fp = None
        try:
            if plan_dict:
                fp = plan_fingerprint(plan_dict)
        except Exception:  # noqa: BLE001 — 指纹仅用于幂等登记，失败置空
            fp = None
        result_ref = None
        for name in ("report.json", "plan.json", "decision.json"):
            if (task_dir / name).exists():
                result_ref = str(task_dir / name)
                break
        error = None
        if target == "failed":
            err = decision.get("error") or decision.get("planner_error") or {}
            code = str(err.get("code") or ("UNSUPPORTED_INTENT" if status == "unsupported"
                                            else "TASK_FAILED"))[:64]
            msg = str(err.get("detail_masked") or err.get("message_masked")
                       or f"decision_status={status}")[:300]
            error = {"code": code, "message_masked": msg}
        elif target == "awaiting_clarification":
            cls_ = plan_dict.get("clarifications") or []
            first = (cls_[0] if isinstance(cls_, list) and cls_
                     and isinstance(cls_[0], dict) else {})
            msg = str(first.get("message") or "等待用户补充参数")[:300]
            # M6-B5（候选）：分析链 awaiting 保留**原澄清 code/message**（plan.clarifications[0]），
            # 使下游 TaskSpace/Conversation 能按澄清类型恢复参数；非分析链保持原 generic 码逐字不变。
            code = str(first.get("code") or "").strip()
            chain = str(plan_dict.get("chain") or decision.get("chain") or "")
            if chain == ANALYSIS_CHAIN and code:
                error = {"code": code[:64], "message_masked": msg}
            else:
                error = {"code": "AWAITING_CLARIFICATION", "message_masked": msg}
        terminal_event = {"contract": "commerce_m5/task_event@1",
                           "event_id": new_event_id(f"{task_id}:{target}:{now_utc()}:"
                                                     f"{uuid.uuid4().hex}"),
                           "task_id": task_id, "ts_utc": now_utc(), "node": "lifecycle",
                           "type": "task_succeeded" if target == "succeeded"
                           else ("task_failed" if target == "failed" else "task_cancelled")}
        if target == "cancelled" and self._has_event(task_id, "task_cancelled"):
            terminal_event = None  # 04 观察者流已有 task_cancelled：仅状态迁移，不重复落事件
        if target == "awaiting_clarification":
            # M6-B5（候选）：plan_clarify 事件已在观察者流内 → 仅状态迁移 + 澄清元数据登记
            # （原 terminal_event 对 awaiting 会算出 task_cancelled，不得入流）。
            terminal_event = None if self._has_event(task_id, "plan_clarify") else {
                "contract": "commerce_m5/task_event@1",
                "event_id": new_event_id(f"{task_id}:plan_clarify:{now_utc()}:"
                                          f"{uuid.uuid4().hex}"),
                "task_id": task_id, "ts_utc": now_utc(), "node": "clarify",
                "type": "plan_clarify"}
        chain = plan_dict.get("chain") or decision.get("chain")
        is_analysis = chain == ANALYSIS_CHAIN
        plan_path = task_dir / "plan.json"
        # Existing analysis plans have no legacy params fingerprint. Bind the exact
        # published artifact in the same transaction that records its task state.
        if is_analysis and result_ref and target in ("succeeded", "awaiting_clarification"):
            fp = hashlib.sha256(Path(result_ref).read_bytes()).hexdigest()
        cancel_event = None
        if is_analysis and target != "cancelled":
            cancel_event = {"contract": "commerce_m5/task_event@1",
                            "event_id": new_event_id(f"{task_id}:cancel_at_finish:{uuid.uuid4().hex}"),
                            "task_id": task_id, "ts_utc": now_utc(), "node": "lifecycle",
                            "type": "task_cancelled"}
        ok, _seq = self.atomic.finish_task(
            task_id, to_state=target, event=terminal_event,
            error=error, result_ref=result_ref,
            chain=ANALYSIS_CHAIN if is_analysis else None, plan_fingerprint=fp,
            plan_ref=str(plan_path) if plan_path.is_file() else None,
            cancel_event=cancel_event)
        if not ok:
            cur = self.tasks.get(task_id)
            if cur is None or cur["state"] != target:
                return  # 终态已被其他路径落定（如 cancelled），不倒退
        # awaiting_clarification：plan_clarify 事件已入流（00 枚举内）；
        # 状态与澄清元数据（error_code/error_message_masked/plan_ref/result_ref）同事务落定

    def _has_event(self, task_id: str, kind: str) -> bool:
        after_seq = 0
        last_seq = self.events.last_seq(task_id)
        while after_seq < last_seq:
            page = self.events.query(task_id, after_seq=after_seq, limit=1000)
            if not page:
                break
            if any(ev.get("type") == kind and ev["seq"] <= last_seq for ev in page):
                return True
            after_seq = page[-1]["seq"]
        return False

    @staticmethod
    def _default_runner(question_raw: str, task_id: str, **kw):
        """真实 04 公开入口（懒导入；app 启动不加载业务栈）。"""
        from agent.commerce.graph import run_commerce_graph
        return run_commerce_graph(question_raw, task_id, **kw)
