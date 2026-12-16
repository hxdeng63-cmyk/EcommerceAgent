# -*- coding: utf-8 -*-
"""MC-07E 数值入口（所有权：services/commerce_metric_entry.py；新文件）。

把已签 20 指标新图链接入统一入口的 commerce runner，与旧链共存：
- classify(question)（确定性、零 LLM）：'metric'（显式 20 注册项请求）| 'legacy'；
- planner：已签 MetricPlannerRouter(model=<同一 execution-owner BoundedChargedCommerceModel>, legacy_planner=<同一模型的旧 v3 planner>)
  ——只规划一次（旧 planner_node 消费同一 outcome；metric→chain=metric_registry20，其余→旧链 outcome），不先规划再二次规划、不重复扣账；
- app：按预分类选定一个编译图（metric → 已签 build_metric_graph；legacy → 旧 build_graph），避免旧 route_sql 吞新链/新图吞旧链；
- runtime/fns：metric 走已签 commerce_metric_bridge（f92 绑定；snapshot/require_same；query20）；legacy 走旧 runtime/fns（不变）；
- 真实 runtime factory：已签 commerce_runtime_readonly（final 新账号 profile；expected_plan_sha256=f92a5562… 固定；零 root/env fallback）。
- 取消/checkpointer/thread_id/observer/out_dir/task_id/record/artifact 协议：全部透传 run_commerce_graph（同一入口）。
- 旧 self.runner 自定义分支兼容：runner 为 None 时才用本入口；不借它丢 planner。
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

PLAN_SHA256 = "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33"   # 固定（APP514-RO-PLAN revision2 语义计划）
ENTRY_VERSION = "commerce_metric_entry@1"


class MetricEntryRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:240])
        self.code, self.detail = code, str(detail)[:160]


def classify(question: str) -> str:
    """确定性预分类（零 LLM）：显式 20 注册项请求 → 'metric'，否则 'legacy'。
    与已签 MetricPlannerRouter 同一确定性解析（parse_metric_request），不引入第二套规则。"""
    from agent.commerce import metric_contracts as MC
    from services.commerce_metric_expansion import registry20 as R20
    reg = R20.load_registry20()
    parsed = MC.parse_metric_request(question or "", reg)
    return "metric" if parsed.get("status") in ("ok", "needs_model", "clarify") else "legacy"


def readonly_factory(*, profile_path: str | None = None):
    """真实 runtime factory：final 新账号 profile；expected_plan_sha256 固定 f92；零 root/env fallback。"""
    import commerce_runtime_readonly as R
    return R.make_connection_factory(profile_path, repo=REPO, expected_plan_sha256=PLAN_SHA256)


def build_entry_planner(*, kind: str, model, model_override: str | None = None, bundle_snapshot=None):
    """同一 execution-owner 模型 → metric：MetricPlannerRouter(model, legacy_planner=<同一模型的 v3 planner>)；legacy：v3 planner。
    不新建无界 model；model 须由调用方（adapter _build_planner）以 owner budget/deadline/child_task_id 构造并传入。
    MC-07E/revision2 N4：planner hints 的知识对象须同 owner bundle——kb514 pin → 已签 CommerceKnowledgeV2（released 验证）；
    legacy/无 snapshot → 旧 CommerceKnowledge（旧行为）。构造失败不吞为 None：记录 KB_HINTS_UNAVAILABLE（planner 以 knowledge=None
    继续，kb_state 显式标注不可用；不硬编码 legacy、不掩盖缺知识）。"""
    if model is None:
        raise MetricEntryRefused("MODEL_REQUIRED", "entry planner 必须消费同一 execution-owner 模型")
    from commerce_planner_policy_v3 import build_v3_planner
    knowledge, kb_hint = _planner_knowledge_for_bundle(bundle_snapshot)
    legacy_planner = build_v3_planner(model=model, knowledge=knowledge)
    try:
        legacy_planner._entry_kb_hint = kb_hint
    except Exception:  # noqa: BLE001 — 旧 planner 不接受属性时忽略（hints 仅为说明）
        pass
    if kind == "metric":
        from agent.commerce.metric_planner import MetricPlannerRouter
        router = MetricPlannerRouter(model=model, legacy_planner=legacy_planner)
        try:
            router._entry_kb_hint = kb_hint
        except Exception:  # noqa: BLE001
            pass
        return router
    return legacy_planner


def _planner_knowledge_for_bundle(bundle_snapshot):
    """按 owner snapshot 取 planner hints 知识对象；返回 (knowledge|None, hint_dict)。零吞异常：失败原因如实入 hint。"""
    ns = getattr(bundle_snapshot, "namespace", None)
    ident = getattr(bundle_snapshot, "identity", None)
    try:
        if ns == "kb514" and ident:
            from commerce_bundle_runtime import knowledge_for_snapshot
            kn = knowledge_for_snapshot(bundle_snapshot)        # 完整 released 验证；未发布 → BundleNotReady（如实）
            return kn, {"source": "kb514", "identity": ident, "available": True}
        from commerce_knowledge import CommerceKnowledge
        return CommerceKnowledge(), {"source": "legacy", "identity": ident or "legacy", "available": True}
    except Exception as e:  # noqa: BLE001 — 不吞为 None：显式记录不可用原因（planner knowledge=None，kb_state 不可用）
        return None, {"source": ns or "legacy", "identity": ident, "available": False,
                      "error_code": getattr(e, "code", type(e).__name__), "error_masked": str(e)[:160]}


def metric_runner(question_raw: str, task_id: str, **kw) -> dict:
    """metric 入口 runner（与 CommerceWorker._default_runner 同形）：只运行一个图（已签 build_metric_graph），
    经旧 run_commerce_graph 公开入口透传全部运行参数；planner 由 kw['planner']（entry planner）提供。"""
    from agent.commerce.metric_graph import build_metric_graph, metric_fns, MetricChainRuntime
    from agent.commerce.graph import run_commerce_graph
    planner = kw.pop("planner", None)
    if planner is None:
        raise MetricEntryRefused("PLANNER_REQUIRED", "metric_runner 需要 entry planner")
    checkpointer = kw.pop("checkpointer", None)          # 显式透传（不留在 **kw，避免重复关键字）
    fns = dict(metric_fns(kw.pop("connection_factory", None) or readonly_factory()))
    fns.update(kw.pop("fns", None) or {})
    return run_commerce_graph(question_raw, task_id, runtime=MetricChainRuntime(), planner=planner, knowledge=None,
                              checkpointer=checkpointer, app=build_metric_graph(checkpointer=checkpointer), fns=fns, **kw)


def entry_runner(question_raw: str, task_id: str, *, entry_planner_factory, legacy_runner=None, **kw) -> dict:
    """统一入口 commerce runner：预分类一次 → 选 app/runner 一次 → 只规划一次。
    entry_planner_factory(kind) -> planner（adapter 注入：同一 owner 模型）；legacy_runner=旧 production 链（默认 production_runner_v3）。"""
    kind = classify(question_raw)
    planner = entry_planner_factory(kind)
    if kind == "metric":
        return metric_runner(question_raw, task_id, planner=planner, **kw)
    if legacy_runner is None:
        from commerce_production_v3 import production_runner_v3
        return production_runner_v3(question_raw, task_id, planner=planner, **kw)
    return legacy_runner(question_raw, task_id, planner=planner, **kw)


def metric_surface_of(result: dict) -> dict | None:
    """从 runner 返回面取真实 report.json 的 metric_surface（仅当 final.report 为 metric_surface_v1）。"""
    rep = (result or {}).get("final_state", {}).get("report") if isinstance(result, dict) else None
    if isinstance(rep, dict) and (rep.get("metric_surface") or {}).get("version") == "metric_surface_v1":
        return rep["metric_surface"]
    return None


__all__ = ["MetricEntryRefused", "ENTRY_VERSION", "PLAN_SHA256", "classify", "readonly_factory", "build_entry_planner",
           "metric_runner", "entry_runner", "metric_surface_of"]
