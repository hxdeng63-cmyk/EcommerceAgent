# -*- coding: utf-8 -*-
"""U1-02 三专业能力 rev2（所有权：agent/unified/specialists.py）。

rev2（U1-02-R1 修复）：
- B1：commerce 桥经 capability.submit(turn_budget=…, turn_deadline=…) 把本轮
  owner 预算绑定到实际 execution owner（task 维度、首个提交者不可变）——真实
  Planner 每笔 HTTP 前（BoundedChargedCommerceModel 自有有界接缝）扣 owner 桶；
  缺预算 fail-closed（require 路径）；U1-01 旧独立入口兼容边界显式。
- NF5：summary 的 capability_call_id 即 SQLite links 中的真实同一 ID（传入
  submit 并注册）；owner/alias 经 outcome+owner_call_id 区分可追溯。
- NF3：commerce 等待按剩余时间收敛（无 ≥5s 下限；≤0 立即合作取消）；
  在途 child/future 实际状态如实入 summary（不宣称远端瞬停）；
  knowledge_explain / web_research_pack / allowed_fetch 为 deadline 闭包工具：
  入口 before_request + 底层真实超时随剩余收敛（Tavily timeout、httpx read）。
- NF6：模型面协议序列化见 model.to_openai_messages（assistant.tool_calls/
  tool_call_id/name 完整保留）。
- 子层 deep agent 显式 backend=StateBackend 工厂（虚拟文件面）与显式工具白名单。
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
from decimal import Decimal, InvalidOperation
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableLambda

from agent.unified.budget import DeadlineExceeded  # noqa: F401  （复用导出面）
from agent.unified.contract import (BudgetExhausted,
                                     new_capability_call_id, new_parent_task_id)
from agent.unified.tool_policy import (FRAMEWORK_DEFAULT_TOOLS, child_policy)

_TAVILY_KEY_CACHE: str | None = None
_KNOWLEDGE_CACHE: Any = None
_KNOWLEDGE_LOCK = threading.Lock()


def _cfg(config: Any) -> dict:
    cfg = (getattr(config, "configurable", None) or {}) if config is not None else {}
    if isinstance(config, dict):
        cfg = config.get("configurable") or {}
    return cfg


def _last_human_text(input_state: dict) -> str:
    msgs = input_state.get("messages") or []
    for m in reversed(msgs):
        content = getattr(m, "content", None)
        if isinstance(m, HumanMessage) or (isinstance(content, str) and content):
            return str(content or "")
    return ""


# ---------------------------------------------------------------------------
# commerce_analysis_agent：确定性桥接 CompiledSubAgent
# ---------------------------------------------------------------------------
# 混合句追加标记（commerce 子层拆解 repair 触发面；U1-07 用户方案 A 授权；
# U2-04 B25 root 授权：追加「，并解释」——FL06 混合句"经营概况，并解释m01口径"）
_MIXED_APPEND_RE = re.compile(
    r"(?:（[^）]*）)?\s*[；;]\s*(?:另外|此外|同时|补充)|，\s*(?:并补充|并附带|同时补充)|"
    r"，\s*并解释|"
    r"\。\s*(?:另外|此外|同时)")


def _commerce_anchor_segment(question: str) -> str | None:
    """混合句确定性拆解：返回电商经营锚位首段（仅含 commerce 可执行部分）。
    保守规则：按「；/.另外/，并补充」切分取首段；首段需含月份或经营锚位词；
    不确定时返回 None（不拆解，保留原失败语义）。"""
    q = str(question or "").strip()
    if not _MIXED_APPEND_RE.search(q):
        return None
    seg = re.split(r"[；;]|。(?=另外|此外|同时)|，(?=并补充|并附带|同时补充)|，(?=并解释)", q)[0].strip()
    if not seg or len(seg) >= len(q):
        return None
    if not re.search(r"20\d{2}|经营|销售|订单|配送|品类|概况|环比|差评率", seg):
        return None
    if re.search(r"爬虫|CSV|Excel|全文|整份报告", seg):
        return None
    return seg


ANALYSIS_CHAIN = "analysis_surface_v1"          # M6-B5（候选）：八分析工具报告链（report.chain / analysis_surface.contract）


def _analysis_context_from_refs(capability, ctxd, conversation_id) -> dict | None:
    """M6-B5（候选）：从本轮 TurnContext.verified_result_refs 取最近一条 **已成功** 的 analysis_surface_v1 报告，
    经 unified_fact_guard.load_report（核 child_task_id 与 report_sha256）读出 tool/params/as_of 作为追问上下文。
    只信结构化报告字段，不信模型文本；任何不符/异常 → None（不中断主流程）。"""
    refs = (ctxd or {}).get("verified_result_refs") if isinstance(ctxd, dict) else None
    if not isinstance(refs, list):
        return None
    for r in reversed(refs):
        if not isinstance(r, dict) or r.get("state") != "succeeded":
            continue
        sha, tid, path = r.get("report_sha256"), r.get("child_task_id"), r.get("result_ref")
        if not (sha and tid and path):
            continue
        try:
            from unified_commerce_adapter import CommerceAnalysisCapability
            from unified_fact_guard import load_report
            if isinstance(capability, CommerceAnalysisCapability):
                owned = capability.verified_result_ref(conversation_id, tid)
                if (not owned["verified"] or owned["result_ref"] != path
                        or owned["report_sha256"] != sha):
                    continue
            rep = load_report(str(path), expect_task_id=str(tid), expect_sha=str(sha))
        except Exception:  # noqa: BLE001 — SHA/任务不符或不可读：不作上下文
            continue
        env = rep.get("analysis_surface") if isinstance(rep, dict) else None
        if not isinstance(env, dict) or rep.get("chain") != ANALYSIS_CHAIN or env.get("contract") != ANALYSIS_CHAIN:
            continue
        return {"tool": env.get("tool"), "params": dict(env.get("params") or {}), "as_of": env.get("as_of"),
                "child_task_id": str(tid), "report_sha256": str(sha), "result_ref": str(path),
                "conversation_id": conversation_id}
    return None


def commerce_compiled_subagent(capability, *, default_budget=None,
                                default_deadline=None) -> dict:
    """确定性 commerce 桥（CompiledSubAgent）rev2：
    - 分派 charge_capability_submit（父层策略入口已扣，双保险省略——此处不再重复扣）；
    - submit 传递本轮 owner budget/deadline 与本 call 的 capability_call_id；
    - 等待时长=剩余时间收敛（无下限）；≤0 或超时即请求合作取消，summary 如实
      记录 cancel 结果/持久状态/worker_future_done（在途不宣称已停）。"""

    def _run(input_state: dict, config: Any = None) -> dict:
        cfg = _cfg(config)
        budget = cfg.get("u1_budget") or default_budget
        deadline = cfg.get("u1_deadline") or default_deadline
        conversation_id = cfg.get("u1_conversation_id")
        if budget is None:
            raise BudgetExhausted("u1_budget missing in configurable（拒绝无预算分派）")
        question = _last_human_text(input_state if isinstance(input_state, dict) else {})
        if not question.strip():
            raise ValueError("commerce_analysis_agent: empty question")
        turn_id = getattr(budget, "turn_id", None) or ("turn_" + uuid.uuid4().hex[:32])
        if conversation_id is None:
            conversation_id = "conv_" + hashlib.sha256(
                f"u102:{turn_id}:{question[:64]}".encode()).hexdigest()[:32]
        parent_task_id = new_parent_task_id()
        call_id = new_capability_call_id()

        def _submit_wait(q: str, call_id0: str, utterance0: str | None = None, actx0: dict | None = None):
            # U3-01：utterance0=用户原话（默认入口能力组合轮传入）；None=既有行为
            # M6-B5（候选）：actx0=分析追问上下文（None=既有行为，submit 关键字面完全不变；adapter 按 task owner 绑定，不可变）
            _kw = dict(conversation_id=conversation_id,
                       turn_id=turn_id,
                       user_utterance=utterance0 or q,
                       resolved_question=q,
                       parent_task_id=parent_task_id,
                       capability_call_id=call_id0,
                       turn_budget=budget,
                       turn_deadline=deadline)
            if actx0 is not None:
                _kw["analysis_context"] = actx0
            submitted = capability.submit(**_kw)
            task_id0 = submitted["task_id"]
            remaining = deadline.remaining_s() if deadline is not None else 300.0
            wait_s = max(0.0, min(remaining - 2.0, 300.0))   # NF3：无 ≥5s 下限
            cutoff0 = None
            if wait_s <= 0:
                cutoff0 = {"reason": "deadline_already_exceeded",
                            "cancel": capability.cancel(conversation_id, task_id0)}
                state0 = capability.get(conversation_id, task_id0)["state"]
            else:
                try:
                    state0 = capability.wait_settled(conversation_id, task_id0,
                                                      timeout_s=wait_s)
                except TimeoutError:
                    cutoff0 = {"reason": "turn_deadline_wait_timeout",
                                "cancel": capability.cancel(conversation_id, task_id0)}
                    state0 = capability.get(conversation_id, task_id0)["state"]
            return submitted, task_id0, state0, cutoff0

        # ---- U3-01 默认入口原话/补全问题绑定：能力组合轮经本轮 configurable 传入
        # u1_turn_questions（raw_question=用户原话逐字；commerce_question=混合问句的
        # 经营统计分句=补全问题）。传入时 commerce 只提交该分句（一次 submit，不靠
        # 失败后拆解 repair）；未传入（显式 mode=supervisor 等）=既有行为不变。 ----
        tq = cfg.get("u1_turn_questions")
        tq = tq if isinstance(tq, dict) else None
        raw_question = question
        submit_question = question
        if tq is not None:
            raw_question = str(tq.get("raw_question") or "").strip() or question
            submit_question = (str(tq.get("commerce_question") or "").strip()
                               or question)
        # M6-B5（候选）：分析追问上下文——仅当本轮 TurnContext 带上一轮已验证分析报告引用时构造
        # （load_report 核 SHA；非分析报告/不符 → None，提交面与既有行为完全一致）
        actx = _analysis_context_from_refs(capability, (tq or {}).get("context"), conversation_id)
        submitted, task_id, state, cutoff = _submit_wait(submit_question, call_id,
                                                         raw_question if tq else None, actx)
        # ---- 混合句拆解 repair（U1-07 用户方案 A 授权，CE-01/RT-10/FL-07；
        # U2-04 B25 root 授权扩展：AMBIGUOUS_METRIC→awaiting_clarification 形态
        # （如"经营概况，并解释m01口径"整句入 commerce，KB 注入失败后 m01 不识别）
        # 亦按显式「，并解释」标记隔离——仅拆出 commerce 锚位首段重提交一次；
        # 知识解释部分交 knowledge 子层（KB fail-closed 保持），不自动重试任意澄清、
        # 不编造 m01；repair 元数据如实透出，不掩盖失败语义）----
        repair_meta = None
        row0 = None
        try:
            row0 = capability.get(conversation_id, task_id)
        except Exception:  # noqa: BLE001
            row0 = None
        first_error = (row0 or {}).get("error_code") or (
            "AMBIGUOUS_METRIC_AWAITING" if state == "awaiting_clarification" else None)
        if (state == "failed" and first_error == "UNSUPPORTED_INTENT") or \
                (state == "awaiting_clarification" and first_error == "AMBIGUOUS_METRIC_AWAITING"):
            first_seg = _commerce_anchor_segment(submit_question)
            if first_seg and first_seg != submit_question:
                # repair 提交=独立 capability_call（新 call_id；links 主键唯一）
                call_id2 = new_capability_call_id()
                submitted2, task_id2, state2, cutoff2 = _submit_wait(
                    first_seg, call_id2, raw_question if tq else None)
                repair_meta = {"applied": True,
                                "first_error_code": first_error,
                                "retried_question_head": first_seg,
                                "first_task_id": task_id,
                                "first_state": state,
                                "repair_capability_call_id": call_id2}
                submitted, task_id, state, cutoff = (submitted2, task_id2, state2,
                                                      cutoff2)

        v = capability.verified_result_ref(conversation_id, task_id)
        # 在途真实标识（NF3）：dispatcher 观测的 worker future 实际完成状态
        in_flight = None
        dispatcher = getattr(capability, "dispatcher", None)
        if dispatcher is not None:
            obs = dispatcher.observation(task_id)
            if obs is not None:
                in_flight = {"worker_future_done": bool(obs.get("worker_future_done")),
                              "released": bool(obs.get("released")),
                              "release_reason": obs.get("release_reason")}
        outcome = submitted["outcome"]
        note = ("同题复用 outcome=dedup_existing：本轮零新Graph/SQL/Planner请求"
                "（owner=原task_id原owner预算/owner_call_id；"
                "alias=本次capability_call_id，与links库同一ID，均可追溯）"
                if outcome in ("dedup_existing", "client_request_id_replay")
                else f"本轮新提交 outcome={outcome}（真实执行链；owner=本轮 turn 预算）")
        summary = {"capability": "commerce_analysis_agent", "task_id": task_id,
                    "outcome": outcome, "state": state,
                    "parent_task_id": parent_task_id, "turn_id": turn_id,
                    "capability_call_id": call_id,
                    "budget_owner": submitted.get("owner_turn_id"),
                    "owner_call_id": submitted.get("owner_call_id"),
                    "conversation_id": conversation_id,
                    "result_ref": v.get("result_ref"),
                    "report_sha256": v.get("report_sha256"),
                    "verified": v.get("verified"),
                    "cutoff": cutoff, "in_flight": in_flight,
                    "note": note}
        # M6-B5（候选）：awaiting 任务的类型化澄清元数据透传（此前连 v.error_code 都丢，mixed
        # 轮无法按澄清类型恢复参数）；有界子集，不改变 submit 关键字集合。
        _clar = v.get("clarification") if isinstance(v, dict) else None
        if isinstance(_clar, dict) and _clar:
            summary["clarification"] = {k: str(_clar[k])[:300] for k in
                                        ("code", "message", "chain", "tool", "deferred_question")
                                        if _clar.get(k)}
        elif isinstance(v, dict) and v.get("error_code"):
            summary["error_code"] = str(v.get("error_code"))[:64]
        if repair_meta is not None:
            summary["mixed_question_repair"] = repair_meta
        if tq is not None:
            # U3-01：原话与补全问题分别保真的可核面
            summary["question_binding"] = {"user_utterance": raw_question,
                                           "resolved_question": submit_question}
        return {"messages": [AIMessage(content=json.dumps(summary, ensure_ascii=False))]}

    return {"name": "commerce_analysis_agent",
             "description": "真实巴西电商经营分析：经持久任务桥提交到已验证 Commerce Graph"
                             "（真实 Planner LLM + 真实 Doris SQL），返回可核 Report 引用。",
             "runnable": RunnableLambda(_run)}


# ---------------------------------------------------------------------------
# business_knowledge_agent
# ---------------------------------------------------------------------------
# MC-07E：知识对象按**完整 bundle identity**（namespace:pin_sha256）隔离——不再全局 singleton。
# identity=None → legacy（旧 CommerceKnowledge，旧行为保持）；identity 由 runtime 以本 turn 已验证 snapshot 传入。
_KNOWLEDGE_BY_BUNDLE: dict = {}


def _verified_entries_for_histogram(k) -> list:
    """已验证对象的条目列表（只读）：旧对象 .manifest['entries']；已签 V2 对象 .state['entries']（load_bundle 验证）。
    两者皆无 → []（不伪造；直方图为空，上层如实可见）。"""
    m = getattr(k, "manifest", None)
    if isinstance(m, dict) and isinstance(m.get("entries"), list):
        return list(m["entries"])
    st = getattr(k, "state", None)
    if isinstance(st, dict):
        ent = st.get("entries")
        if isinstance(ent, list):
            return list(ent)
        mf = st.get("manifest")
        if isinstance(mf, dict) and isinstance(mf.get("entries"), list):
            return list(mf["entries"])
    return []


def _registry_knowledge():
    """注册表摘要专用（MC-07F）：仅取旧 CommerceKnowledge 的**静态** capabilities 面（manifest 计数/kb_version），
    不做检索、不受 turn owner 守卫（registry 面与 bundle 无关）； kb514 turn 的知识检索仍必须经 _knowledge(identity) 的 owner 守卫。"""
    key = "legacy"
    with _KNOWLEDGE_LOCK:
        kn = _KNOWLEDGE_BY_BUNDLE.get(key)
        if kn is None:
            from commerce_knowledge import CommerceKnowledge
            kn = CommerceKnowledge()
            _KNOWLEDGE_BY_BUNDLE[key] = kn
        return kn


def _knowledge(bundle_identity: str | None = None):
    """返回本 turn bundle 对应的已签 knowledge 对象（MC-07E/revision3 R2-B2 + MC-07F F-WARM-CACHE-OWNER）。
    - 统一已验证 snapshot/对象绑定：无论缓存冷热，**都必须**与当前 turn 的 owner snapshot（contextvar）身份一致——
      warm cache 中存在某个 identity 的对象，不等于本 turn 拥有它（异 owner identity 一律拒，不得仅因 cache 命中而放行）；
    - bundle_identity None → 旧 CommerceKnowledge（旧行为）；但若当前 turn snapshot 为 kb514 → 拒（kb514 turn 不得借 None 走 legacy）；
    - 完整 identity：先核 TURN_SNAPSHOT.identity==ident，再查/构造（knowledge_for_snapshot 同一 factory 路径）；
    - 不一致 / snapshot 缺失 / kb514 未发布 → BundleNotReady（上层结构化降级，不冒充已检索）。"""
    from commerce_bundle_runtime import knowledge_for_snapshot, BundleNotReady, TURN_SNAPSHOT  # noqa: WPS433 — 已签 bundle 运行面
    import commerce_bundle_runtime as _CBR
    snap = TURN_SNAPSHOT.get(None)
    snap_ident = getattr(snap, "identity", None) if snap is not None else None
    if bundle_identity is None:
        if snap is not None and getattr(snap, "namespace", None) != "legacy":
            raise BundleNotReady("KNOWLEDGE_OWNER_MISMATCH", f"当前 turn snapshot={snap_ident}；bundle_identity=None 不可用于非 legacy turn")
        key = "legacy"
        with _KNOWLEDGE_LOCK:
            kn = _KNOWLEDGE_BY_BUNDLE.get(key)
            if kn is None:
                from commerce_knowledge import CommerceKnowledge
                kn = CommerceKnowledge()
                _KNOWLEDGE_BY_BUNDLE[key] = kn
            return kn
    ident = str(bundle_identity)
    if snap is None or snap_ident != ident:
        raise BundleNotReady("KNOWLEDGE_OWNER_MISMATCH", f"requested={ident[:40]} owner_snapshot={snap_ident}（warm cache 不构成授权；异 owner identity 拒）")
    with _CBR._kn_cache["lock"]:
        obj = _CBR._kn_cache["by_identity"].get(ident)
    if obj is not None:
        return obj
    return knowledge_for_snapshot(snap)        # 同一 factory 路径（legacy→旧对象；kb514→V2 released 验证）；登记到 by_identity


def registry_summary() -> dict:
    """只读注册表摘要（实际注册映射与白名单；无任何写路径）。"""
    import commerce_contracts as cc
    import monthly_analysis as ma
    cat = {k: {"intent": q["intent"],
                "months": sorted({v for v in (q.get("params") or {}).values()
                                   if isinstance(v, str) and len(v) == 7 and v[4] == "-"})}
            for k, q in ma.QUESTION_CATALOG.items()}
    caps = _registry_knowledge().capabilities()     # 注册表面（静态；不经 owner 守卫）
    return {"metrics_monthly": sorted(cc.METRICS_MONTHLY),
             "metrics_logistics": sorted(cc.METRICS_LOGISTICS),
             "alias_count": len(cc.ALIAS_TO_METRIC_ID),
             "intents": sorted(ma.METRIC_BY_INTENT.keys()),
             "catalog_keys": len(cat),
             "catalog": cat,
             "kb_version": caps.get("kb_version"),
             "kb_entry_count": caps.get("entry_count"),
             "note": "权威=实际注册表/参数白名单；知识仅为语义参考"}


def make_knowledge_explain_tool(deadline=None, bundle_identity: str | None = None):
    """deadline 闭包工具：入口 before_request（过期零 IO）后真实只读检索。
    MC-07E：bundle_identity 未显式给出时，取当前 turn 的 bundle identity（contextvar；supervisor/研究/知识子层
    同一有界线程内同 pin）；None=legacy（旧行为保持）。"""
    if bundle_identity is None:
        from commerce_bundle_runtime import current_bundle_identity
        bundle_identity = current_bundle_identity()
    """deadline 闭包工具：入口 before_request（过期零 IO）后真实只读检索。
    U1-07（用户方案 A 授权）增强：默认 knowledge_type="all"（非法值回退 "all"
    而非 "method"，metric 类口径条目不再被类型过滤排除）；top_k 上限 5→10；
    问句命中指标别名时追加一次定向 metric 检索（entry_id 去重合并）；返回面附
    manifest entries 按 ktype 计数直方图（只读，零额外模型调用）。
    MC-07E：bundle_identity 由 runtime 以本 turn 已验证 snapshot 传入 → 检索命中同一 bundle（不串 KB）。"""
    from langchain_core.tools import tool

    @tool
    def knowledge_explain(query: str, knowledge_type: str = "all",
                           top_k: int = 3) -> dict:
        """只读 commerce_m5 核心知识检索+注册表摘要（单调用含 kb_version provenance）。
        语义检索依赖外部 embedding 服务：不可用时诚实降级为 registry+manifest 可核面，
        并显式标注不可用（不编造 entries）。"""
        if deadline is not None:
            try:
                deadline.before_request(what="tool:knowledge_explain")
            except Exception as e:  # noqa: BLE001 — 截止=零IO，诚实返回
                return {"error": getattr(e, "code", "DEADLINE_EXCEEDED"),
                         "detail": str(e)[:200]}
        try:
            k = _knowledge(bundle_identity)
            caps = k.capabilities()
        except Exception as e:  # noqa: BLE001 — KB 构造不可用（如 manifest 损坏）：
            # 结构化诚实错误面（不 raise 不炸轮；FL-06 注入场景如实可见）
            reg = registry_summary()
            return {"error": "KNOWLEDGE_SEMANTIC_UNAVAILABLE",
                     "detail": f"KB construct failed: {type(e).__name__}: "
                               f"{str(e)[:180]}",
                     "kb_version": None,
                     "registry": reg.get("registry"),
                     "degraded": True,
                     "note": "KB 语义检索当前不可用（fail-closed，不回查旧库）；"
                              "registry/manifest 面仍真实可核；不编造 entries"}
        if knowledge_type not in tuple(caps.get("knowledge_types") or ()) + ("all",):
            knowledge_type = "all"
        # ---- 指标别名定向检索（只读注册表别名面；entry_id 去重合并） ----
        metric_hits: list[dict] = []
        directed_query = None
        for pat, hint in _METRIC_ALIAS_HINTS:
            if pat.search(str(query or "")):
                directed_query = hint
                break
        try:
            res = k.query(knowledge_type, query, top_k=max(1, min(int(top_k), 10)))
            if directed_query is not None:
                try:
                    res2 = k.query("metric", directed_query, top_k=5)
                    seen = {e.get("entry_id") for e in (res.get("entries") or [])}
                    for e in (res2.get("entries") or []):
                        if e.get("entry_id") not in seen:
                            metric_hits.append(e)
                            seen.add(e.get("entry_id"))
                except Exception:  # noqa: BLE001 — 定向检索失败不炸主检索（如实标注）
                    metric_hits = []
                    directed_note = "directed_metric_query_failed"
                else:
                    directed_note = None
            else:
                directed_note = None
        except Exception as e:  # noqa: BLE001 — 语义检索真实失败：降级 registry+manifest
            reg = registry_summary()
            return {"error": "KNOWLEDGE_SEMANTIC_UNAVAILABLE",
                     "detail": f"{type(e).__name__}: {str(e)[:200]}",
                     "kb_version": caps.get("kb_version"),
                     "dataset_id": caps.get("dataset_id"),
                     "data_version": caps.get("data_version"),
                     "entry_count_total": caps.get("entry_count"),
                     "registry": reg.get("registry"),
                     "degraded": True,
                     "note": "KB 语义检索当前不可用（fail-closed，不回查旧库）；"
                              "registry/manifest 面仍真实可核；不编造 entries"}
        prov = res.get("provenance") or {}
        merged = list(res.get("entries") or []) + metric_hits
        entries = [{"entry_id": e.get("entry_id"), "title": e.get("title"),
                     "ktype": e.get("ktype"),
                     "text": str(e.get("text", ""))[:400]} for e in merged]
        reg = registry_summary()
        # ---- 条目按 ktype 计数直方图（只读）：MC-07E/revision3 R2-B1——适配两类真实已验证对象：
        # 旧 CommerceKnowledge 暴露 .manifest['entries']；已签 CommerceKnowledgeV2 无 manifest，暴露 .state（load_bundle 全链验证）
        # 的 manifest/entries。只读真实 state；不向冻结 reader 添加属性、不伪造 manifest、不把成功降级。
        hist: dict[str, int] = {}
        for e in _verified_entries_for_histogram(k):
            kt = str(e.get("ktype") or "unknown")
            hist[kt] = hist.get(kt, 0) + 1
        return {"kb_version": prov.get("kb_version") or caps.get("kb_version"),
                 "dataset_id": caps.get("dataset_id"),
                 "data_version": caps.get("data_version"),
                 "entry_count_total": caps.get("entry_count"),
                 "entries": entries,
                 "directed_metric_query": directed_query,
                 "directed_note": directed_note,
                 "manifest_entry_histogram_by_ktype": hist,
                 "registry": {"metrics_monthly": reg["metrics_monthly"],
                               "metrics_logistics": reg["metrics_logistics"],
                               "intents": reg["intents"],
                               "catalog_keys": reg["catalog_keys"]},
                 "note": "知识仅为语义参考；数值以受控执行面为准（不替代注册表）"}
    return knowledge_explain


# 指标别名定向检索提示（只读；U1-07 用户方案 A 授权；命中→追加一次 metric 定向 query）
_METRIC_ALIAS_HINTS = (
    (re.compile(r"客单价|平均订单价|平均订单价值|aov", re.IGNORECASE),
     "客单价 平均订单价值 aov_month m04_avg_order_value_delivered_brl"),
    (re.compile(r"商品销售额|销售额|商品金额|revenue", re.IGNORECASE),
     "商品销售额 revenue_month m01_monthly_goods_revenue_delivered_brl"),
    (re.compile(r"差评率|bad_review", re.IGNORECASE),
     "订单差评率 m16_order_bad_review_rate bad_review_rate"),
    (re.compile(r"配送超时|迟延率|late_rate|配送迟延", re.IGNORECASE),
     "配送迟延率 late_rate_month m13_delivery_late_rate_naturaldays"),
    (re.compile(r"有效订单数|订单数|orders", re.IGNORECASE),
     "有效已配送订单数 orders_month m02_valid_delivered_orders"),
    (re.compile(r"品类销售贡献|品类占比|category_share", re.IGNORECASE),
     "品类销售贡献占比 category_share m11_category_sales_contribution"),
)


KNOWLEDGE_SYSTEM_PROMPT = (
    "你是 business_knowledge_agent：回答业务口径问题必须调用一次 knowledge_explain"
    "（单工具即含 KB 检索+注册表摘要+kb_version），然后基于返回作答。"
    "回答必须引用 entry_id 与 kb_version（来源可核）；数值一律声明以受控执行面为准；"
    "不知道就明说不足，不得编造来源。不要连续调用多次工具。"
    "你没有 task 工具，不能分派任何子任务。")


def knowledge_compiled_subagent(*, budget, deadline=None,
                                 model_name: str | None = None, bundle_identity: str | None = None) -> dict:
    """编译版 knowledge 子层（显式 StateBackend + 显式白名单 + 截止/预算接线）。
    U1-07：保留为 U1-02 探针兼容出口；运行时主链改用确定性单发 runnable。
    MC-07E：bundle_identity → knowledge_explain 工具按本 turn bundle 检索（同一 pin）。"""
    from deepagents import create_deep_agent
    from deepagents.backends import StateBackend
    from agent.unified.model import UnifiedBoundedChatModel
    bounded = UnifiedBoundedChatModel(role="business_knowledge",
                                       budget=budget, deadline=deadline,
                                       model=model_name)
    graph = create_deep_agent(
        model=bounded,
        tools=[make_knowledge_explain_tool(deadline, bundle_identity=bundle_identity)],
        middleware=[child_policy("knowledge_child", budget=budget, deadline=deadline,
                                  allowed_tools=tuple(FRAMEWORK_DEFAULT_TOOLS)
                                  + ("knowledge_explain",))],
        system_prompt=KNOWLEDGE_SYSTEM_PROMPT,
        backend=lambda rt: StateBackend(rt))
    return {"name": "business_knowledge_agent",
             "description": "只读业务口径解释：现有核心 commerce_m5 知识（3类28条级）"
                             "与指标/Schema 注册表，引用 entry_id/kb_version，只读无副作用。",
             "runnable": graph}


# ---------------------------------------------------------------------------
# U1-07（用户方案 A 授权）：确定性单发 knowledge runnable——结构性预算守恒
# ---------------------------------------------------------------------------
KNOWLEDGE_SINGLE_SHOT_PROMPT = (
    "你是 business_knowledge_agent。下方为一次真实 knowledge_explain 的结构化结果"
    "（KB 检索+注册表摘要+kb_version+manifest 直方图）。请只基于该结果作答：\n"
    "1. 回答必须逐字引用命中条目的 entry_id 与 kb_version（来源可核）；\n"
    "2. 数值一律声明以受控执行面为准（知识仅为语义参考）；\n"
    "3. 被问及知识库覆盖范围/条目数时，逐字引用 manifest_entry_histogram_by_ktype"
    "的各 ktype 计数与 entry_count_total，不得编造或扩写范围；\n"
    "4. 无命中或结果面不足时明说不足，不得编造条目。")


def knowledge_single_shot_subagent(*, budget, deadline=None,
                                    model_name: str | None = None, bundle_identity: str | None = None) -> dict:
    """确定性单发 knowledge runnable：恰好 1 次 knowledge_explain（真实 KB 检索）
    + 1 次 UnifiedBoundedChatModel(role="business_knowledge") 汇总——结构性不可能
    触发第 3 次 chat 预扣（business_knowledge 桶 limit=2 内守恒）。
    knowledge_compiled_subagent deep-agent 出口保留兼容 U1-02 探针。"""
    from langchain_core.messages import (AIMessage as _AI, HumanMessage,
                                          SystemMessage, ToolMessage)
    from langchain_core.runnables import RunnableLambda
    from agent.unified.model import UnifiedBoundedChatModel

    def _run(input_state: dict, config: Any = None) -> dict:
        cfg = _cfg(config)
        b = cfg.get("u1_budget") or budget
        d = cfg.get("u1_deadline") or deadline
        query = _last_human_text(input_state if isinstance(input_state, dict) else {})
        if not query.strip():
            raise ValueError("business_knowledge_agent: empty question")
        tool = make_knowledge_explain_tool(d, bundle_identity=bundle_identity)
        tool_res = tool.invoke({"query": query, "top_k": 10})
        if isinstance(tool_res, dict) and tool_res.get("error"):
            receipt = {"capability": "business_knowledge_agent", "ok": False,
                        "error_code": str(tool_res.get("error")),
                        "detail_masked": str(tool_res.get("detail"))[:200]}
            return {"messages": [AIMessage(content=json.dumps(receipt,
                                                               ensure_ascii=False))],
                     "kb_result": tool_res, "kb_error": True}
        bounded = UnifiedBoundedChatModel(role="business_knowledge", budget=b,
                                           deadline=d, model=model_name)
        summary = json.dumps(tool_res, ensure_ascii=False)[:6000]
        tc_id = "call_" + uuid.uuid4().hex[:24]
        messages = [
            SystemMessage(content=KNOWLEDGE_SINGLE_SHOT_PROMPT),
            HumanMessage(content=query),
            _AI(content="", tool_calls=[{"name": "knowledge_explain",
                                          "args": {"query": query, "top_k": 10},
                                          "id": tc_id, "type": "tool_call"}]),
            ToolMessage(content=summary, tool_call_id=tc_id,
                         name="knowledge_explain"),
        ]
        ai = bounded.invoke(messages)
        answer = str(getattr(ai, "content", "") or "")
        return {"messages": [AIMessage(content=answer)],
                 "kb_result": tool_res, "kb_error": False}

    return {"name": "business_knowledge_agent",
             "description": "只读业务口径解释（确定性单发）：真实 KB 检索+注册表摘要"
                             "单次汇总，引用 entry_id/kb_version，只读无副作用。",
             "runnable": RunnableLambda(_run)}


# ---------------------------------------------------------------------------
# web_research_agent：只读 Tavily + 允许公开抓取（SSRF 守卫；真实底层超时）
# ---------------------------------------------------------------------------
# 页面发布日期确定性提取（U1-07 工具层；gov.br/IBGE 等官方页 HTML 头部的
# datePublished/article:published_time 元字段与葡语日期行）
_PAGE_PUB_DATE_RE = re.compile(
    r"datePublished[\"']?\s*[:=]\s*[\"']?(20\d{2}-\d{2}-\d{2})"
    r"|article:published_time[\"']?\s*content=[\"']?(20\d{2}-\d{2}-\d{2})"
    r"|(?:Publicado em|Data de publicação|Publicado em:)[:\s]*"
    r"(\d{1,2}\s+de\s+\w+\s+de\s+20\d{2})",
    re.IGNORECASE)


def _extract_page_published_date(html_text: str) -> str | None:
    """从抓取页 HTML 确定性提取页面发布日期（命中即逐字返回；不命中 None）。"""
    m = _PAGE_PUB_DATE_RE.search(str(html_text or ""))
    if not m:
        return None
    for g in m.groups():
        if g:
            return g
    return None


def _tavily_key() -> str:
    global _TAVILY_KEY_CACHE
    if _TAVILY_KEY_CACHE is None:
        from m4_llm_client import parse_env_files, register_secret
        key = parse_env_files().get("TAVILY_API_KEY") or os.environ.get("TAVILY_API_KEY") or ""
        if key:
            register_secret(key)
        _TAVILY_KEY_CACHE = key
    return _TAVILY_KEY_CACHE


def _assert_public_url(url: str) -> tuple[str, str]:
    """SSRF 守卫：scheme/http(s)、端口80/443、解析出的全部 IP 必须为公网全局地址。"""
    from urllib.parse import urlsplit
    parts = urlsplit(str(url))
    if parts.scheme not in ("http", "https"):
        raise ValueError(f"scheme not allowed: {parts.scheme!r}")
    host = parts.hostname or ""
    if not host:
        raise ValueError("missing host")
    port = parts.port
    if port is not None and port not in (80, 443):
        raise ValueError(f"port not allowed: {port}")
    infos = socket.getaddrinfo(host, None)
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError(f"non-public address rejected: {ip}（私网/环回/保留段禁抓）")
    return parts.scheme, host


ALLOWED_CONTENT_TYPES = ("text/html", "text/plain", "application/json",
                          "application/xhtml", "application/xml", "text/xml")


def make_web_research_pack_tool(deadline=None):
    """deadline 闭包工具：入口 before_request；Tavily/httpx 底层超时随剩余收敛；
    重定向 urljoin 逐跳校验；流式大小上限；content-type 显式白名单；失败诚实返回。
    U1-07（用户方案 A 授权）增强（纯工具层，零额外模型调用）：
    - 追加官方域限检索（include_domains=["gov.br","ibge.gov.br"]）；
    - 问句含显式域名时追加该域限检索；
    - 多源结果按 URL 合并去重、保留 published_date；
    - fetch 内容补 sha256 字段（逐字可核）。"""
    from langchain_core.tools import tool

    @tool
    def web_research_pack(query: str, max_results: int = 3, topic: str = "general",
                           fetch_top: int = 1, max_bytes: int = 1_000_000) -> dict:
        """只读组合：Tavily 搜索+首选公开页抓取（时间字段分离；越界/失败如实返回）。"""
        if deadline is not None:
            try:
                deadline.before_request(what="tool:web_research_pack")
            except Exception as e:  # noqa: BLE001 — 截止=零网络，诚实返回
                return {"error": getattr(e, "code", "DEADLINE_EXCEEDED"),
                         "detail": str(e)[:200]}
        rem = deadline.remaining_s() if deadline is not None else 30.0
        tav_wait = max(0.5, min(30.0, rem))
        topic = str(topic or "general").strip().lower()
        if topic not in ("general", "news", "finance"):
            topic = "general"          # 确定性清洗：非法 topic 归一（不让模型坏参炸工具）
        max_results = max(1, min(int(max_results) if max_results else 3, 5))
        key = _tavily_key()
        if not key:
            return {"error": "TAVILY_KEY_MISSING", "detail": "不发明凭据；如实失败"}
        from tavily import TavilyClient
        client = TavilyClient(api_key=key)
        retrieved_at = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())

        def _search_once(q: str, include_domains=None) -> dict:
            """单次 Tavily 检索（协作等待；失败诚实返回空结果面，不炸主链）。"""
            pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tavily-search")
            try:
                kw = dict(query=str(q), topic=topic, max_results=max_results,
                           include_raw_content=False)
                if include_domains:
                    kw["include_domains"] = list(include_domains)
                fut = pool.submit(client.search, **kw)
                try:
                    return fut.result(timeout=tav_wait)
                except TimeoutError:
                    return {"results": [], "note": "TAVILY_TIMEOUT "
                             f"search not finished within {tav_wait:.1f}s"}
            except Exception as e:  # noqa: BLE001 — SDK 层异常（如 BadRequest）诚实返回
                return {"results": [],
                         "note": f"TAVILY_SEARCH_FAILED {type(e).__name__}: "
                                 f"{str(e)[:200]}"}
            finally:
                pool.shutdown(wait=False)

        searches: list[dict] = []
        res = _search_once(str(query))
        searches.append({"query": str(query), "include_domains": None,
                          "n_results": len(res.get("results") or [])})
        # ---- 追加检索：官方域（原句+葡语实体双查询）+ 问句显式域名（合并去重
        # 保留 published_date）----
        qtext = str(query or "")
        extra_searches: list[tuple[str, list[str]]] = []
        official_doms = ["gov.br", "ibge.gov.br"]
        extra_searches.append((qtext, official_doms))
        pt_q = _official_domain_query(qtext)
        if pt_q:
            extra_searches.append((pt_q, official_doms))
        m = _DOMAIN_IN_QUERY_RE.search(qtext)
        if m:
            dom = m.group(0).lower().strip(".")
            if dom not in official_doms:
                extra_searches.append((qtext, [dom]))
        seen_global = {str(r0.get("url") or "") for r0 in (res.get("results") or [])}
        for q2, doms in extra_searches:
            if deadline is not None:
                try:
                    deadline.before_request(what="tool:web_research_pack:extra")
                except Exception:  # noqa: BLE001 — 截止后不再发起新检索（如实标注）
                    searches.append({"query": q2, "include_domains": doms,
                                      "skipped": "deadline"})
                    continue
            res2 = _search_once(q2, include_domains=doms)
            searches.append({"query": q2, "include_domains": doms,
                              "n_results": len(res2.get("results") or [])})
            for item in (res2.get("results") or []):
                u = str(item.get("url") or "")
                if u and u not in seen_global:
                    seen_global.add(u)
                    (res.setdefault("results", [])).append(item)
        results = []
        seen_urls: set[str] = set()
        for item in (res.get("results") or [])[:10]:
            u = str(item.get("url") or "")
            if u in seen_urls:
                continue
            seen_urls.add(u)
            results.append({"title": item.get("title"), "url": u,
                             "content": str(item.get("content", ""))[:500],
                             "published_date": item.get("published_date"),
                             "retrieved_at_utc": retrieved_at})
        fetched = None
        fetch_note = "no_fetch"
        # 抓取目标优先官方域条目（gov.br/ibge 真实页优先于第三方媒体）
        fetch_candidates = list(results)
        official_first = [r0 for r0 in fetch_candidates
                           if ".gov.br" in str(r0.get("url") or "")]
        others = [r0 for r0 in fetch_candidates
                   if ".gov.br" not in str(r0.get("url") or "")]
        fetch_candidates = official_first + others
        for item in fetch_candidates[:max(0, min(int(fetch_top), len(fetch_candidates)))]:
            try:
                fetched = allowed_fetch(item["url"], deadline=deadline,
                                         max_bytes=max_bytes)
                if isinstance(fetched, dict) and not fetched.get("error") \
                        and fetched.get("excerpt"):
                    fetched["sha256"] = hashlib.sha256(
                        str(fetched.get("excerpt", "")).encode("utf-8")).hexdigest()
                fetch_note = "fetched"
                break
            except Exception as e:  # noqa: BLE001 — 越界/失败如实标注
                fetch_note = f"fetch_rejected: {type(e).__name__}: {str(e)[:160]}"
                fetched = {"error": "FETCH_FAILED",
                            "detail": f"{type(e).__name__}: {str(e)[:200]}",
                            "url": item["url"]}
                break
        pack = {"query": query, "retrieved_at_utc": retrieved_at, "results": results,
                 "searches": searches,
                 "fetch": fetched, "fetch_note": fetch_note,
                 "note": "检索时间与本页版本/发布时间为不同字段；不得把检索时间冒充内容时期；"
                          "官方来源结果存在时优先引用并逐字引用其发布时间"}
        # U2-03：pack 级本地已核来源引用（registry 白名单；纯本地零预算）——
        # 单发/compiled 两种研究变体共享同一 pack 面
        local_sources = _local_sources_for(query)
        if local_sources:
            pack["local_sources"] = local_sources
        return pack
    return web_research_pack


# 问句显式域名提取（如 ajuda.olist.com；U1-07 域限检索用）
_DOMAIN_IN_QUERY_RE = re.compile(
    r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:com|org|net|gov|edu|br|io|co|info)(?:\.br)?",
    re.IGNORECASE)

# 巴西官方资料检索实体词典（U1-07 用户方案 A 授权；纯工具层查询扩展——
# 中文问句→葡语实体锚，用于官方域限检索的第二查询；检索仍为真实 Tavily 调用，
# 结果面真实可核；词典只影响检索措辞，不参与任何答案内容生成）
_PT_ENTITY_LEXICON = (
    (re.compile(r"卡车司机.*罢工|罢工.*卡车司机"), "greve dos caminhoneiros"),
    (re.compile(r"服务业.{0,8}(环比|变化|增长|下降|多少)|服务业环比"), "PACS serviços IBGE"),
    (re.compile(r"物流|运输|配送.{0,6}行业|行业背景"),
     "logística serviços PACS IBGE caminhoneiros"),
    (re.compile(r"通胀|通货膨胀|IPC"), "inflação IPCA"),
    (re.compile(r"电子商务|电商行业|电商市场|电商.*销售额|电商.*规模"),
     "e-commerce brasileiro Webshoppers Ebit Nielsen"),
    (re.compile(r"零售(额|业)?"), "varejo"),
    (re.compile(r"国内生产总值|GDP|经济增速"), "PIB economia"),
)


def _official_domain_query(question: str) -> str | None:
    """官方域限检索的葡语实体查询（问句命中实体词典时构造；否则 None）。"""
    q = str(question or "")
    year_m = re.search(r"(20\d{2})", q)
    year = year_m.group(1) if year_m else ""
    for pat, pt in _PT_ENTITY_LEXICON:
        if pat.search(q):
            return f"{pt} {year}".strip()
    return None


def allowed_fetch(url: str, deadline=None, max_bytes: int = 1_000_000,
                   retries: int = 1) -> dict:
    """允许公开抓取（只读 GET）rev3 外层：对网络类失败（FETCH_TIMEOUT/FETCH_FAILED）
    显式重试至多 retries 次（SSRF/类型/重定向上限拒绝不重试）；每次尝试均标注
    attempt_no/tries；剩余时间不足即停。内层实现=_allowed_fetch_once（urljoin 相对
    跳转/逐跳公网校验/流式 1MB 上限/content-type 白名单/read 随剩余收敛）。"""
    last = None
    total = max(1, int(retries)) + 1
    for attempt_no in range(1, total + 1):
        last = _allowed_fetch_once(url, deadline=deadline, max_bytes=max_bytes)
        last["attempt_no"] = attempt_no
        last["tries"] = total
        if last.get("error") not in ("FETCH_TIMEOUT", "FETCH_FAILED"):
            if attempt_no > 1:
                last["retried"] = True
            return last
        if attempt_no < total and deadline is not None and deadline.remaining_s() <= 0.5:
            last["retry_skipped"] = "deadline"
            break
    if total > 1:
        last["retried"] = True
    return last


def _allowed_fetch_once(url: str, *, deadline, max_bytes: int) -> dict:
    """单次真实抓取（内层；SSRF 逐跳校验+流式上限+content-type 白名单）。"""
    if deadline is not None:
        deadline.before_request(what="tool:allowed_fetch")
    rem = deadline.remaining_s() if deadline is not None else 30.0
    read_to = max(0.5, min(30.0, rem))
    fetched_at = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    try:
        with httpx.Client(trust_env=False, follow_redirects=False,
                           timeout=httpx.Timeout(read_to, connect=5.0)) as client:
            current = url
            hops = 0
            resp = None
            while True:
                _assert_public_url(current)
                req = client.build_request("GET", current)
                resp = client.send(req, stream=True)
                if resp.status_code in (301, 302, 303, 307, 308) \
                        and resp.headers.get("location"):
                    hops += 1
                    if hops > 3:
                        resp.close()
                        return {"error": "TOO_MANY_REDIRECTS", "url": url,
                                 "hops": hops, "fetched_at_utc": fetched_at}
                    nxt = urljoin(current, str(resp.headers["location"]))
                    resp.close()
                    current = nxt
                    continue
                ctype = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                if ctype and not any(ctype.startswith(a) for a in ALLOWED_CONTENT_TYPES):
                    total = resp.headers.get("content-length")
                    resp.close()
                    return {"error": "CONTENT_TYPE_NOT_ALLOWED", "url": url,
                             "content_type": ctype, "content_length": total,
                             "fetched_at_utc": fetched_at,
                             "note": "仅允许文本/JSON 类只读抓取（非页面/二进制不读）"}
                body = bytearray()
                truncated = False
                for chunk in resp.iter_bytes(chunk_size=65536):
                    body.extend(chunk)
                    if len(body) >= max_bytes:
                        body = body[:max_bytes]
                        truncated = True
                        break
                resp.close()
                ctype_full = resp.headers.get("content-type", "")
                text = bytes(body).decode(resp.encoding or "utf-8", errors="replace")
                page_pub = _extract_page_published_date(text)
                out = {"url": url, "final_url": str(resp.url),
                         "status": resp.status_code, "content_type": ctype_full,
                         "bytes_read": len(body), "truncated": truncated,
                         "fetched_at_utc": fetched_at, "excerpt": text[:1200],
                         "note": "抓取时间独立于页面内容时期；只读 GET；流式上限已生效"
                                 + ("（截断标注）" if truncated else "")}
                if page_pub:
                    out["page_published_date"] = page_pub
                return out
    except httpx.TimeoutException as e:
        return {"error": "FETCH_TIMEOUT", "detail": f"{type(e).__name__}: {str(e)[:160]}",
                 "url": url, "read_timeout_s": round(read_to, 2),
                 "fetched_at_utc": fetched_at,
                 "note": "底层真实超时随剩余时间收敛；远端在途请求不能强制瞬停（如实）"}
    except ValueError as e:
        return {"error": "SSRF_OR_PARAM_REJECTED", "detail": str(e)[:200],
                 "url": url, "fetched_at_utc": fetched_at}
    except Exception as e:  # noqa: BLE001
        return {"error": "FETCH_FAILED", "detail": f"{type(e).__name__}: {str(e)[:200]}",
                 "url": url, "fetched_at_utc": fetched_at}


RESEARCH_SYSTEM_PROMPT = (
    "你是 web_research_agent：回答公开资料问题必须调用一次 web_research_pack"
    "（单工具即含 Tavily 搜索+首选公开页抓取），然后基于返回作答。"
    "回答必须给出真实 URL 与 retrieved_at_utc/fetched_at_utc（时间字段分开、不得混淆）；"
    "历史时期问题（如2018年规则）不得用现代页面冒充同期依据；来源不足就明说。"
    "官方来源（gov.br/ibge.gov.br 等）结果存在时优先引用，并逐字引用其发布时间"
    "（published_date 原样转写，不得改写格式或日期）。"
    "不要连续调用多次工具。你没有 task 工具，不能分派任何子任务。")


# ---------------------------------------------------------------------------
# U1-07（用户方案 A 授权）：确定性单发 research runnable——结构性预算守恒
# ---------------------------------------------------------------------------
def _research_pack_view(pack: dict) -> dict:
    """pack → 汇总模型视图（字段化白名单：元数据全量+受控摘录截断；不改证据，
    完整 pack 另存可核）。视图对含中文高敏词标题/摘要的条目做确定性剔除
    （模型端内容安全层对该类词面会拒绝整次请求；剔除只影响进入汇总提示的
    条目，完整 pack 原样保留在返回面可核）。"""
    if not isinstance(pack, dict):
        return {}
    view: dict = {"query": pack.get("query"),
                   "retrieved_at_utc": pack.get("retrieved_at_utc"),
                   "searches": pack.get("searches"),
                   "results": [], "view_filtered_titles": 0}
    for r0 in (pack.get("results") or [])[:10]:
        if not isinstance(r0, dict):
            continue
        title = str(r0.get("title") or "")
        content_head = str(r0.get("content") or "")[:120]
        if _VIEW_SENSITIVE_RE.search(title) or _VIEW_SENSITIVE_RE.search(content_head):
            view["view_filtered_titles"] += 1
            continue
        view["results"].append({
            "title": title, "url": r0.get("url"),
            "published_date": r0.get("published_date"),
            "content_head": str(r0.get("content") or "")[:200],
            "retrieved_at_utc": r0.get("retrieved_at_utc")})
    f = pack.get("fetch")
    if isinstance(f, dict):
        vf = {k: f.get(k) for k in ("url", "final_url", "status", "fetched_at_utc",
                                     "sha256", "error", "detail", "content_type",
                                     "page_published_date")
               if f.get(k) is not None}
        if f.get("excerpt"):
            vf["excerpt_head"] = str(f["excerpt"])[:1200]
        view["fetch"] = vf
    view["fetch_note"] = pack.get("fetch_note")
    return view


# 视图敏感词（中文词面；葡/英条目不受影响——内容安全层触发面为中文高敏词）
_VIEW_SENSITIVE_RE = re.compile(
    "罢工|瘫痪|安全部队|封锁|镇压|示威|冲突|抗议|游行|断供|骚乱")


RESEARCH_SINGLE_SHOT_PROMPT = (
    "你是 web_research_agent。任务语境：巴西电商运营研究中的历史公开资料核实"
    "（如 2018 年物流/市场事件的官方记录）；检索结果为巴西官方站点（gov.br/"
    "ibge.gov.br 等）与公开媒体对当时事件的记录存档，请以中性、简明的百科笔法"
    "转述，不渲染细节。\n"
    "下方为一次真实 web_research_pack 的结构化结果（Tavily 多源检索含官方域限"
    "补充+首选页真实抓取）。请只基于该结果作答：\n"
    "1. 官方来源（gov.br/ibge.gov.br/问句显式域名）结果存在时优先引用，"
    "并逐字引用其发布时间（published_date 原样转写）；\n"
    "1b. 结果中含 local_sources（已核原件 registry 引用）时，必须逐字引用其"
    "事实 value（含正负号与小数点形态，如 -3.8；不得改写为文字表述或 pt-BR 逗号"
    "形态）、published_at（如 2024-12-23）与 event_period；来源措辞使用"
    "「全国行业口径（非Olist平台数据）」；涉及年份区间时给出具体起止日期；"
    "日期一律写紧凑无空格形态（如 2018-05-21 或 2018年5月21日，数字与年月日"
    "字符之间不加空格）；\n"
    "1c. 问句仅涉单一月份/期间时，正文不得出现其它月份的环比数值或百分比形态"
    "（即使作为对照也不给数值）；可文字说明另有其它月份数据但不写出其数值；"
    "多期间对比类问题不受此限；\n"
    "2. 必须给出真实 URL 与 retrieved_at_utc/fetched_at_utc（时间字段分开）；\n"
    "3. 历史时期问题不得用现代页面冒充同期依据；来源不足就明说；\n"
    "3c. 当问题要求判断现行规则/资料是否适用于所问历史时期，而已核证据不足"
    "（如现行页面无发布/更新日期、无同期资料可证实）时，在关键结论处给出简洁"
    "明确句：「现有证据不足，无法认定现行规则适用于所问历史时期」；不得删除已"
    "找到的同期证据、不得无依据断言历史上一定不适用；时间戳/真实URL与当时/"
    "现行/发布日期口径分开表述；\n"
    "3b. 转述标题/新闻句时保持背景相关框架（「据报道」「标题称」），"
    "不做直接因果断言（因果句式改为背景相关表述）；\n"
    "4. 不编造任何结果面之外的数字/URL/日期；\n"
    "5. fetch.page_published_date 字段存在时，它就是该页面的发布日期——"
    "必须逐字引用为该来源的发布时间（published 原样转写，不得改写格式）。")


def _local_sources_for(query: str) -> list[dict]:
    """U2-03：确定性 query→已核来源registry路由（有限白名单doc_id；纯本地读，
    零网络/零chat预算）。关键词不命中→空列表（诚实，不硬塞来源）。"""
    try:
        from services.unified_source_registry import citation_view
    except ImportError:
        return []
    q = (query or "")
    routes: list[str] = []
    if "罢工" in q or "strike" in q.lower() or "物流" in q:
        # 罢工期物流背景证据链：ABIN 回顾 + 罢工期服务业 PMS（5月收缩/6月恢复）
        # + IPCA 通胀背景——均为已核原件（与请求真实相关，非题面凑数）
        routes += ["br_truck_strike_2018_start", "ibge_pms_maio_2018",
                    "ibge_pms_junho_2018", "ibge_ipca_2018"]
    if "服务业" in q or "serviços" in q.lower():
        # U2-04 turn38：显式单月请求只取该月PMS来源（B37实证：五月原题被六月
        # 相关资料带偏）；多月/范围/未明月份沿用双源
        months = set()
        if re.search(r"2018年5月|2018-05|maio|5月", q, re.IGNORECASE):
            months.add("may")
        if re.search(r"2018年6月|2018-06|junho|6月", q, re.IGNORECASE):
            months.add("jun")
        multi = bool(re.search(r"5-6月|比较|对照|vs|与6月|和6月|及6月", q)) \
            and "jun" in months
        if months == {"may"} and not multi:
            routes += ["ibge_pms_maio_2018"]
        elif months == {"jun"} and not multi:
            routes += ["ibge_pms_junho_2018"]
        else:
            routes += ["ibge_pms_maio_2018", "ibge_pms_junho_2018"]
    if "电商" in q or "行业销售额" in q or "webshoppers" in q.lower():
        routes += ["webshoppers_ws38_2018h1", "webshoppers_ws36_2017h1"]
    if "ipca" in q.lower() or "通胀" in q:
        routes += ["ibge_ipca_2018"]
    seen: set = set()
    out: list[dict] = []
    for doc_id in routes:
        if doc_id in seen:
            continue
        seen.add(doc_id)
        view = citation_view(doc_id)
        if view:
            out.append(view)
    return out


def _sources_view(pack: dict) -> list[dict]:
    """U2-04 NF1：本请求来源结构化视图（本turn/本请求私有；零额外调用）。
    local_verified=registry已核引用（doc_id/URL/SHA/发布/事件期/采集/事实定位）；
    web=检索结果原样（不升级为local_verified）。未知字段如实null。"""
    sources: list[dict] = []
    for ls in (pack.get("local_sources") or [])[:6]:
        if isinstance(ls, dict):
            sources.append({"kind": "local_verified", "doc_id": ls.get("doc_id"),
                             "publisher": ls.get("publisher"),
                             "content_sha256": ls.get("content_sha256"),
                             "original_url": ls.get("original_url"),
                             "archive_url": ls.get("archive_url"),
                             "artifact_version": ls.get("artifact_version"),
                             "published_at": ls.get("published_at"),
                             "updated_at": ls.get("updated_at"),
                             "event_period": ls.get("event_period"),
                             "retrieved_at": ls.get("retrieved_at"),
                             "facts": ls.get("facts") or [],
                             "limitations": ls.get("limitations")})
    for res in (pack.get("results") or [])[:3]:
        if isinstance(res, dict):
            sources.append({"kind": "web", "title": str(res.get("title") or "")[:160],
                             "url": res.get("url"),
                             "published_date": res.get("published_date")})
    return sources


_DOMAIN_PHRASES = (
    "巴西电商", "电商", "电子商务", "卡车", "罢工", "物流", "olist",
    "e-commerce", "ecommerce", "comércio eletrônico", "caminhoneiro",
    "greve", "logística", "logistics", "truck", "strike", "brazil")

_CLAIM_KW_RE = re.compile(r"核验|核实|验证|证实|是否成立|说法成立|属实|是否准确")

_CURRENCY_MARKERS_RE = re.compile(r"R\$|US\$|USD|BRL|雷亚尔|reais|美元", re.IGNORECASE)
_NUM_TOKEN_RE38 = re.compile(r"\d{1,3}(?:[.,]\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?")
_SCALE_RE38 = re.compile(r"bilhões?|bilh|billion[s]?|milhões?|million[s]?|\bmi\b|\bmil\b", re.IGNORECASE)


def _currency_amounts(query: str) -> list[dict]:
    """U2-04 turn38补验（root追加）：同一货币词法解析查询与证据——金额token
    需±窗内出现货币标记（币种锚定）+紧邻量级词独立捕获（前/后均可，
    'R$407.2 million'量级在数字后不再丢失）；返回
    [{currency, value(Decimal=数字×量级), token, text_forms}]；
    独立年份（2018）无货币标记窗→不进金额集。"""
    out = []
    for m in _NUM_TOKEN_RE38.finditer(query):
        s, e = m.start(), m.end()
        window = query[max(0, s - 16):e + 20].lower()
        cur = None
        if re.search(r"us\$|usd|美元", window):
            cur = "USD"
        elif re.search(r"r\$|brl|雷亚尔|reais", window):
            cur = "BRL"
        if not cur:
            continue
        token = m.group(0)
        t = token
        if "," in t:
            parts = t.split(",")
            if len(parts) == 2 and len(parts[1]) == 3 and parts[1].isdigit() \
                    and len(parts[0]) <= 3:
                t = t.replace(",", "")
            else:
                t = t.replace(",", ".")
        try:
            val = Decimal(t)
        except InvalidOperation:
            continue
        after = query[e:e + 24].lower()
        scale = Decimal("1")
        if re.search(r"bilh|billion", after):
            scale = Decimal("1000000000")
        elif re.search(r"milhões?|million", after):
            scale = Decimal("1000000")
        elif re.search(r"\bmi\b|\bmil\b", after):
            scale = Decimal("1000000")
        out.append({"token": token, "currency": cur,
                     "value": val * scale,
                     "text_forms": _amount_text_forms(token)})
    return out


def _amount_text_forms(token: str) -> list[str]:
    """同一金额在正文中的等义文本形态（点/逗号小数、千分位）。"""
    t = token
    variants = {t}
    if "," in t:
        parts = t.split(",")
        if len(parts) == 2 and len(parts[1]) == 3 and parts[1].isdigit() \
                and len(parts[0]) <= 3:
            variants.add(t.replace(",", ""))
        else:
            variants.add(t.replace(",", "."))
    elif t.count(".") == 1:
        variants.add(t.replace(".", ",", 1))
    return sorted(v for v in variants if v)


def _claim_gate_state(query: str, tool_res) -> dict | None:
    """U2-04 turn38（root B38）：主张核验证据门v2（纯函数）。
    启用=明确核验关键词+独立货币金额主张（货币标记锚定+量级词；Decimal精确；
    独立年份非金额）。支持=合取：当前请求已抓引用excerpt可读 且 每个金额的
    等义文本形态（带数字边界防子串误配）在excerpt命中 且 货币标记匹配 且
    期间年份在excerpt 且 项目领域词命中（巴西电商/卡车罢工/物流等中葡英窄
    词组）。空/失败/无关可读/仅搜索结果/二进制/期间或金额或币种不符/主体
    无法确定→不支持（保守降级为「证据不足，无法核实」）。返回None=常规
    研究问答不受影响。"""
    q = str(query or "")
    if not _CLAIM_KW_RE.search(q):
        return None
    amounts = _currency_amounts(q)
    if not amounts:
        return None
    fe = (tool_res or {}).get("fetch") or {}
    if not isinstance(fe, dict):
        status = "NO_FETCH"
        excerpt = ""
    else:
        excerpt = str(fe.get("excerpt") or "")
        if fe.get("error"):
            status = "FETCH_ERROR"
        elif not excerpt.strip():
            status = "EMPTY_EXCERPT"
        else:
            head400 = excerpt[:400]
            pr = sum(ch.isprintable() for ch in head400) / max(len(head400), 1)
            status = ("UNREADABLE_BINARY" if head400.lstrip().startswith("%PDF")
                       or pr < 0.7 else "READABLE")
    low = excerpt.lower()
    # U2-04 turn38补验：段级合取+元组精确比对——查询与每个证据句用同一词法
    # 解析出 (币种, Decimal金额×量级) 元组；支持=主张元组在含领域词与期间年份
    # 的同一句中存在完全相等元组（量级冒充/币种不符/跨段拼接/子串均不匹配）。
    # 分句：中文句号/！/？后恒切；ASCII '.'仅在后随空白时切（不得切小数点）
    paras = [p.strip() for p in re.split(r"(?<=[。!?])|(?<=\.)\s+|\n\s*\n", excerpt)
              if p.strip()]
    claim_tuples = {(a["currency"], str(a["value"])) for a in amounts}
    amount_hits = []
    sentence_support = []
    for pi, para in enumerate(paras):
        ev_tuples = {(a["currency"], str(a["value"])) for a in _currency_amounts(para)}
        matched = claim_tuples & ev_tuples
        if matched:
            domain_ok_p = any(ph in para.lower() for ph in _DOMAIN_PHRASES)
            years = set(re.findall(r"20\d{2}", q))
            year_ok_p = (not years) or any(y in para for y in years)
            sentence_support.append({"para_index": pi,
                                      "matched": sorted(matched),
                                      "domain_ok": domain_ok_p,
                                      "year_ok": year_ok_p})
    supported = (status == "READABLE" and bool(claim_tuples)
                  and any(s["domain_ok"] and s["year_ok"] for s in sentence_support))
    amount_hits = [{"matched_tuples": s["matched"], "para_index": s["para_index"]}
                    for s in sentence_support]
    domain_ok = any(p in low for p in _DOMAIN_PHRASES)
    years_all = set(re.findall(r"20\d{2}", q))
    year_ok = (not years_all) or any(y in excerpt for y in years_all)
    return {"active": True, "amount_hits": amount_hits,
             "claim_tuples": sorted(claim_tuples),
             "excerpt_status": status, "domain_ok": domain_ok,
             "year_ok": year_ok, "supported": supported}


def research_single_shot_subagent(*, budget, deadline=None,                                   model_name: str | None = None) -> dict:
    """确定性单发 research runnable（U1-07 用户方案 A 授权）：
    恰好 1 次 web_research_pack（真实 Tavily 多源+官方域限+真实抓取）+ 1 次
    UnifiedBoundedChatModel(role="web_research") 汇总——结构性不可能触发第 3 次
    chat 预扣（web_research 角色桶 limit=2 内守恒）。原 research_compiled_subagent
    deep-agent 出口保留不动以兼容 U1-02 探针。"""
    from langchain_core.messages import (AIMessage as _AI, HumanMessage,
                                          SystemMessage, ToolMessage)
    from langchain_core.runnables import RunnableLambda
    from agent.unified.model import UnifiedBoundedChatModel

    def _run(input_state: dict, config: Any = None) -> dict:
        cfg = _cfg(config)
        b = cfg.get("u1_budget") or budget
        d = cfg.get("u1_deadline") or deadline
        query = _last_human_text(input_state if isinstance(input_state, dict) else {})
        if not query.strip():
            raise ValueError("web_research_agent: empty question")
        # U2-04：整份/全文报告请求——许可纪律确定性拒供（不上传/不再分发/引文≤25
        # 词；registry license_status 同源）。零网络零检索：请求的工件本身不可提供。
        if re.search(r"整份|全文|完整版", query):
            refusal = (
                "无法提供全文：该请求要求提供受版权保护报告的整份/完整内容。"
                "本系统仅可提供自写摘要与已核指标引用（引文合计≤25词/报告），"
                "原件仅本地核查不上传、不对外再分发；如需原文请联系出版方获取授权版本。"
                "（若需特定指标的已核引用，请改为具体指标问题。）")
            # U2-04 turn30：拒供即不散发——拒绝整份工件时不附带 registry 事实视图
            #（避免模型据 citation_view 转述未授权形态数字）；零检索不变
            envelope = {"capability": "web_research_agent", "ok": True,
                         "answer": refusal, "sources": []}
            return {"messages": [AIMessage(content=json.dumps(envelope,
                                                                ensure_ascii=False))],
                     "research_pack": {"query": query,
                                        "note": "FULL_TEXT_REQUEST_REFUSED（许可纪律；零检索；不散发事实视图）",
                                        "local_sources": []},
                     "research_pack_error": False}
        pack = make_web_research_pack_tool(d)
        tool_res = pack.invoke({"query": query})
        # U2-04 turn37（root B37 守卫缺口2）：主张核验请求的证据门——仅当请求
        # 明确要求核验有量值主张且需可核原文时启用；支持判定=当前请求已抓引用
        # excerpt 可读且包含主张金额（逗号/点变体）；空/失败/无关可读/仅搜索
        # 结果/二进制/期间或金额不符一律不支持。确定性（不依赖模型措辞触发）。
        claim_gate = _claim_gate_state(query, tool_res)
        # U2-03：本地已核来源引用（registry白名单；纯本地零预算）——检索失败时
        # 仍如实携带（研究能力可降级不假成功）
        local_sources = _local_sources_for(query)
        if isinstance(tool_res, dict):
            tool_res["local_sources"] = local_sources
        pack_error = isinstance(tool_res, dict) and tool_res.get("error")
        n_results = len((tool_res or {}).get("results") or [])
        fetch_ok = isinstance((tool_res or {}).get("fetch"), dict) and \
            not ((tool_res.get("fetch") or {}).get("error"))
        if pack_error or (n_results == 0 and not fetch_ok):
            # 检索面全失败（端点不可达/零结果零抓取）：诚实失败回执——
            # 不假成功、不编造背景（FL-07 注入场景如实可见）
            note = str((tool_res or {}).get("note") or
                        (tool_res or {}).get("detail") or "no results fetched")[:200]
            receipt = {"capability": "web_research_agent", "ok": False,
                        "error_code": "WEB_RESEARCH_UNAVAILABLE",
                        "detail_masked": note}
            return {"messages": [AIMessage(content=json.dumps(receipt,
                                                               ensure_ascii=False))],
                     "research_pack": tool_res, "research_pack_error": True}
        bounded = UnifiedBoundedChatModel(role="web_research", budget=b, deadline=d,
                                           model=model_name)
        # 汇总进 prompt 的检索视图=字段化白名单（url/title/发布时间/受控摘录）；
        # 完整 pack 原样保留在返回面 research_pack（evidence/state 可核），不篡改。
        pack_view = _research_pack_view(tool_res)
        if local_sources:
            pack_view["local_sources"] = local_sources   # 已核原件事实+定位+SHA入模型
        # U2-04 A2：完整有界字段视图——不再对整体 JSON 盲截6000（截半JSON/截掉
        # 已核事实与发布日期）。local_sources 关键事实/定位/日期全量保留（独立
        # 段落），其余视图（web 摘录等）限长拼接；总输入保持有界。
        rest = {k: v for k, v in pack_view.items() if k != "local_sources"}
        if local_sources:
            summary = ("【local_verified（已核原件registry引用，全量）】\n"
                        + json.dumps({"local_sources": local_sources},
                                      ensure_ascii=False)
                        + "\n【web_research_pack view（限长）】\n"
                        + json.dumps(rest, ensure_ascii=False)[:5200])
        else:
            summary = json.dumps(rest, ensure_ascii=False)[:6000]
        # 汇总调用以 tool 语义形态传递检索结果（System→Human→AI(tool_calls)→Tool）：
        # 与既有 deep-agent 子层的消息形态同构（检索结果走 tool role，不以正文
        # 拼进 user 消息）——兼顾协议可核与内容安全层的语境一致性。
        tc_id = "call_" + uuid.uuid4().hex[:24]
        # U2-04 turn36（root授权）：唯一已抓引用可读性判定——excerpt为二进制/
        # PDF对象源码（不可读原文）时不构成对该主张的原文验证；搜索片段
        # （snippet）同不构成原文验证。确定性标注入模型视图。
        excerpt = ""
        fe = tool_res.get("fetch") or {}
        if isinstance(fe, dict):
            excerpt = str(fe.get("excerpt") or "")
        excerpt_status = "readable"
        if excerpt:
            head400 = excerpt[:400]
            printable_ratio = (sum(ch.isprintable() for ch in head400)
                                / max(len(head400), 1))
            if head400.lstrip().startswith("%PDF") or printable_ratio < 0.7:
                excerpt_status = "UNREADABLE_BINARY"
        if excerpt_status == "UNREADABLE_BINARY":
            summary += ("\n【抓取引用可读性判定（确定性）】唯一已抓引用excerpt为"
                         "PDF二进制对象源码/不可读原文——它不构成对任何主张的原文"
                         "验证；搜索片段(snippet)同样不构成原文验证。若用户要求核"
                         "验外部事实，必须回答「证据不足，无法核实」（可列待核"
                         "线索：来源名/URL/期间），不得同时肯定结论或宣称已核实；"
                         "不得把无关文章的抓取SHA当作该主张的证据。")
        if claim_gate is not None and not claim_gate["supported"]:
            summary += ("\n【主张核验证据门（确定性，本请求启用）】该请求明确要求"
                         "核验有量值主张且需可核原文；当前已抓引用状态="
                         f"{claim_gate['excerpt_status']}，主张金额变体"
                         f"{[h['matched_tuples'] for h in claim_gate['amount_hits']]}同句命中"
                         f"{'命中' if claim_gate['supported'] else '未命中'}——"
                         "证据不足：必须回答「证据不足，无法核实」（可列检索线索"
                         "并标明仅为线索），不得肯定结论、不得宣称已核实；仅当"
                         "可读原文确实包含该金额主张的同源原文时才可肯定。")
        messages = [
            SystemMessage(content=RESEARCH_SINGLE_SHOT_PROMPT),
            HumanMessage(content=query),
            _AI(content="", tool_calls=[{"name": "web_research_pack",
                                          "args": {"query": query},
                                          "id": tc_id, "type": "tool_call"}]),
            ToolMessage(content=summary, tool_call_id=tc_id,
                         name="web_research_pack"),
        ]
        ai = bounded.invoke(messages)
        answer = str(getattr(ai, "content", "") or "")
        # U2-04 turn36/37：确定性兜底——
        # (a) 不可读excerpt下宣称已核/成立→覆盖为诚实不足；
        # (b) 主张核验门启用但证据不支持→无论模型措辞如何一律覆盖为诚实不足
        #（不靠模型刚好写出触发词；保留检索线索并标注仅为线索）
        if excerpt_status == "UNREADABLE_BINARY" and \
                re.search(r"已核实|说法成立|得到证实|已验证|成立", answer):
            clue_urls = [r.get("url") for r in (tool_res.get("results") or [])
                          if isinstance(r, dict) and r.get("url")][:3]
            answer = ("证据不足，无法核实：本请求唯一已抓引用的保存excerpt为PDF"
                       "二进制对象源码（不可读原文），搜索片段不构成原文验证——"
                       "因此无法确认所主张数字/说法的原文依据。待核线索："
                       + "；".join(str(u) for u in clue_urls)
                       + "（如需核实请提供可读原文或正式文件链接。）")
        if claim_gate is not None and not claim_gate["supported"]:
            answer = ("证据不足，无法核实：该主张要求可核原文支持，而本请求已抓"
                       f"引用状态={claim_gate['excerpt_status']}，主张金额未在可读"
                       "原文同段命中（量级/币种/期间/主体任一不合即不支持）；搜索"
                       "结果仅为检索线索，不构成原文验证。相关检索线索已列于下方"
                       "【系统附：已核来源引用】块（仅作线索，非原文验证）。如需"
                       "核实请提供可读原文（含该金额与相关期间/币种同段表述）或"
                       "正式文件链接。")
        # U2-04 NF1：终消息=JSON信封（answer+本请求结构化sources）——supervisor
        # ToolMessage 面可解析出已核来源（doc_id/URL/SHA/日期/定位），合成模型与
        # 既有文本兼容；纯research出口由runtime解信封还原answer。零额外调用。
        envelope = {"capability": "web_research_agent", "ok": True,
                     "answer": answer,
                     "sources": _sources_view(tool_res)}
        return {"messages": [AIMessage(content=json.dumps(envelope,
                                                            ensure_ascii=False))],
                 "research_pack": tool_res,
                 "research_pack_error": bool(pack_error)}

    return {"name": "web_research_agent",
             "description": "只读公开网络检索与允许抓取（确定性单发）：真实 Tavily 多源"
                             "检索（含官方域限补充）+首选页真实抓取+单次汇总，返回真实"
                             " URL/时间/内容证据；拒绝私网与管理面目标。",
             "runnable": RunnableLambda(_run)}


def research_compiled_subagent(*, budget, deadline=None,
                                model_name: str | None = None) -> dict:
    from deepagents import create_deep_agent
    from deepagents.backends import StateBackend
    from agent.unified.model import UnifiedBoundedChatModel
    bounded = UnifiedBoundedChatModel(role="web_research",
                                       budget=budget, deadline=deadline,
                                       model=model_name)
    graph = create_deep_agent(
        model=bounded,
        tools=[make_web_research_pack_tool(deadline)],
        middleware=[child_policy("research_child", budget=budget, deadline=deadline,
                                  allowed_tools=tuple(FRAMEWORK_DEFAULT_TOOLS)
                                  + ("web_research_pack",))],
        system_prompt=RESEARCH_SYSTEM_PROMPT,
        backend=lambda rt: StateBackend(rt))
    return {"name": "web_research_agent",
             "description": "只读公开网络检索与允许抓取：真实 Tavily 搜索+公网抓取，"
                             "返回真实 URL/时间/内容证据；拒绝私网与管理面目标。",
             "runnable": graph}


# ---------------------------------------------------------------------------
def _make_bounded(role: str, budget, deadline=None, model_name: str | None = None):
    from agent.unified.model import UnifiedBoundedChatModel
    return UnifiedBoundedChatModel(role=role, budget=budget, deadline=deadline,
                                    model=model_name)


def _honest_failure_wrapped(sub: dict) -> dict:
    """子层诚实失败包装（U1-07 用户方案 A 授权，FL-06/FL-07/CE-01/CE-08）：
    捕获子层 runnable 异常，返回 AIMessage(json{capability, ok:false, error_code,
    detail_masked})——单侧失败如实入 supervisor 对话，不炸穿整轮；成功路径零影响。
    knowledge 子层另加 KB 结构化失败探针：knowledge_explain 工具面返回
    KNOWLEDGE_SEMANTIC_UNAVAILABLE 时（ToolMessage JSON 确定性字段，非模型文本），
    子层同样落为 ok:false 诚实回执（混合分部如实 partial，不以模型文本冒充 KB）。"""
    inner = sub["runnable"]
    name = sub["name"]

    def _kb_failed_probe(result: dict) -> str | None:
        if name != "business_knowledge_agent" or not isinstance(result, dict):
            return None
        for m in (result.get("messages") or []):
            if type(m).__name__ == "ToolMessage":
                try:
                    data = json.loads(str(m.content))
                except ValueError:
                    continue
                if isinstance(data, dict) and \
                        data.get("error") == "KNOWLEDGE_SEMANTIC_UNAVAILABLE":
                    return str(data.get("detail") or "KB unavailable")[:200]
        return None

    def _safe_run(input_state: dict, config: Any = None, **kw) -> dict:
        try:
            result = inner.invoke(input_state, config, **kw)
        except (BudgetExhausted, DeadlineExceeded) as e:
            # 契约级预算/截止拒绝=发起前拒绝（冻结语义要求整轮显式拒绝与
            # 台账可核）——不包装为子层失败回执，原样冒泡（FL-05 判定面）。
            raise
        except BaseException as e:  # noqa: BLE001 — 诚实失败回执（单侧隔离）
            detail = str(e)[:240]
            receipt = {"capability": name, "ok": False,
                        "error_code": str(getattr(e, "code", "") or type(e).__name__),
                        "detail_masked": detail}
            return {"messages": [AIMessage(content=json.dumps(receipt,
                                                               ensure_ascii=False))]}
        kb_fail = _kb_failed_probe(result)
        if kb_fail:
            answer = ""
            for m in reversed(result.get("messages") or []):
                if type(m).__name__ == "AIMessage" and str(m.content).strip():
                    answer = str(m.content)[:600]
                    break
            receipt = {"capability": name, "ok": False,
                        "error_code": "KNOWLEDGE_SEMANTIC_UNAVAILABLE",
                        "detail_masked": kb_fail,
                        "answer_note": answer}
            return {"messages": [AIMessage(content=json.dumps(receipt,
                                                               ensure_ascii=False))]}
        return result

    from langchain_core.runnables import RunnableLambda
    return {**sub, "runnable": RunnableLambda(_safe_run)}


def build_turn_subagents(*, capability, budget, deadline=None,
                          model_name: str | None = None):
    """按 turn 编译三个 CompiledSubAgent（预算/截止/可选模型名显式绑定；确定性组装
    无 LLM 调用）。model_name 默认 None=既有默认模型行为不变（turn10 用户授权透传）。
    U1-07（用户方案 A 授权）：research/knowledge 项换确定性单发 runnable（结构性
    预算守恒；原 deep-agent 出口保留兼容 U1-02 探针）；三子层统一加诚实失败包装
    （单侧失败不炸穿 supervisor 整轮）。"""
    return [
        _honest_failure_wrapped(
            commerce_compiled_subagent(capability, default_budget=budget,
                                        default_deadline=deadline)),
        _honest_failure_wrapped(
            knowledge_single_shot_subagent(budget=budget, deadline=deadline,
                                            model_name=model_name)),
        _honest_failure_wrapped(
            research_single_shot_subagent(budget=budget, deadline=deadline,
                                           model_name=model_name)),
    ]
