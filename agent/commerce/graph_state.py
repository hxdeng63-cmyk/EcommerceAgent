# -*- coding: utf-8 -*-
"""M5-04 commerce 业务图状态定义（所有权：agent/commerce/graph_state.py）。

边界（preflight D1/D2/E1 本机实证，Temp/m5_graph_preflight/）：
- State 仅业务数据/引用/版本/安全错误：不含连接、密钥、SDK 对象、observer/cancel_check、
  资源工厂（资源经 config.configurable 注入，见 graph.py run_commerce_graph）；
- 资源入 state 会真实失败：JsonPlusSerializer msgpack fallback
  `TypeError: Type is not msgpack serializable: function`（preflight E1）；
- 类型必须模块级顶层可解析（00 探针 + preflight B1：get_type_hints 要求全局可见；
  条件路由函数同理在 graph.py 模块级，闭包会 NameError）。
- checkpoint state 仅序列化业务数据/引用/版本/安全错误；不含私有模型思考
  （planner trace 走 run_record/trace 文件，不入 state）。
"""
from __future__ import annotations

from typing import TypedDict


class CommerceGraphState(TypedDict, total=False):
    """commerce 双业务链图状态（LangGraph StateGraph state_schema）。"""

    # ---- 调用方身份（不可改写） ----
    task_id: str          # 调用方已有 task_id；plan 事件/报告/所有 ChartDataset 全链沿用
    question_raw: str     # 原始问句（planner 原样绑定，不模型改写）

    # ---- 规划面 ----
    plan: dict                     # 00 契约规范化 QueryPlan（ready/clarify/unsupported）
    plan_status: str               # pending|ready|clarify|unsupported|failed
    planner_error: dict            # 安全 PlannerError dict（code + detail_masked）
    planner_counters: dict         # 规划计数（分列；无规则快捷入口，rule_shortcut_used 恒 0）

    # ---- 版本/知识面（Graph 适配层接缝：kb_version 来自已验证 pointer，非硬编码） ----
    kb_provenance: dict            # kb_version/release_seq/manifest_sha256/dataset_id/source
    kb_limitations: list           # KB 不可用/未知版本的诚实记录（不伪装已知版本）
    versions: dict                 # 传给既有报告 builder 的 versions（与 kb_provenance 一致核对面）

    # ---- 执行面（StepResult.to_dict()；JSON 可序列化业务数据） ----
    monthly_result: dict           # monthly SQL 节点产出的可序列化分析源（analysis 节点消费，不重查）
    steps: dict                    # step 名 -> StepResult dict（sql/candidates/retrieve/analysis/validate）
    citations: list                # logistics 六重审计通过的引用（JSON dict，含 PT 原文证据）

    # ---- 失败面（安全错误：类型/状态/必要路径；不含凭据/原始异常对象） ----
    error: dict                    # {code, node, detail_masked}

    # ---- 报告面 ----
    report: dict                   # Report.to_dict()（00 report_chart@1 契约）
    charts: list                   # ChartDataset.to_dict() 列表（task_id 与报告同源）
    markdown: str                  # 同源机械渲染 MD
    decision: dict                 # 终态摘要（status/task_id/plan_id/错误码/节点序列）


STATE_FIELDS = ("task_id", "question_raw", "plan", "plan_status", "planner_error",
                "planner_counters", "kb_provenance", "kb_limitations", "versions",
                "monthly_result", "steps", "citations", "error",
                "report", "charts", "markdown", "decision")
