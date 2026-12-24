# -*- coding: utf-8 -*-
"""M6-B5（候选）组合入口（所有权：candidate3 source/services/commerce_analysis_entry.py，新文件）。

B5-DEPENDENCY-01 最小闭合：analysis_surface 的固定源守卫把 `analysis_surface` /
`analysis_surface_entry` 的 SHA 钉在生产字节上（候选不得携带同路径副本），且生产
`commerce_metric_entry.py` 保持原字节 3b484b42cab1ce68f4d8bd15c32f3554ee37e2c6d11317b997cfe73854f1c2e4。
因此 candidate2 加在 metric 入口里的三处 analysis 新增面（预分类 / 组合 planner / 组合 runner）
整体迁到本模块：

- metric / legacy 的判定与执行**零改动委托**生产 `commerce_metric_entry`
  （classify / build_entry_planner / entry_runner；不复制长期分叉）；
- analysis 面与 candidate2 逐条同义：显式 Mxx 永远让路、旧问法 RT-03/MT-04/CE-03 让路、
  同一 execution-owner 模型对象、同一 planner 对象只规划一次、context 仅来自该 task 的
  owner 绑定（adapter `_analysis_context()`）；
- 不关闭、不改 analysis_surface 的固定依赖 / 算法 / SQL；八工具的类型化事实 / 证据 /
  partial 限制面不变（由 analysis_surface_entry + 已签 guard 承担，本模块不介入）。
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_metric_entry as _CME  # noqa: E402 — 生产原字节入口（metric/legacy 唯一来源）

ENTRY_VERSION = "commerce_analysis_entry@1"
MetricEntryRefused = _CME.MetricEntryRefused
PLAN_SHA256 = _CME.PLAN_SHA256
readonly_factory = _CME.readonly_factory
normalize_metric_question = _CME.normalize_metric_question


def _classify_analysis(question: str, context) -> str | None:
    """八分析工具确定性意图（analysis_surface_entry.classify_analysis；显式 Mxx 永远让路、
    旧问法 RT-03/MT-04/CE-03 让路）。入口模块不可导入时不改路（如实记录，不猜测）。"""
    try:
        from analysis_surface_entry import classify_analysis
    except Exception:  # noqa: BLE001 — 入口模块缺失/导入失败：不介入分类
        return None
    cls = classify_analysis(question, context)
    return "analysis" if cls is not None else None


def classify(question: str, owner_namespace: str | None = None, context: dict | None = None) -> str:
    """确定性预分类（零 LLM / 零 DB）：'metric' | 'legacy' | 'analysis'。

    - legacy owner：仅显式 Mxx（生产同一 `MC.METRIC_CODE_RE`）→ 'metric'；否则 analysis-or-'legacy'；
    - 其它 owner：analysis 优先（classify_analysis 对显式 Mxx 与旧问法返回 None，故受控 20 指标与
      原问法分流不变）；其余 metric/legacy 判定**原样委托**生产 classify（kb514 别名 / 已签 parser
      语义零改动）。"""
    from agent.commerce import metric_contracts as MC
    if owner_namespace == "legacy":
        return ("metric" if MC.METRIC_CODE_RE.search(str(question or ""))
                else (_classify_analysis(question, context) or "legacy"))
    if _classify_analysis(question, context):
        return "analysis"
    return _CME.classify(question, owner_namespace=owner_namespace)


def build_entry_planner(*, kind: str, model, model_override: str | None = None, bundle_snapshot=None,
                        analysis_context: dict | None = None):
    """同一 execution-owner 模型：metric/legacy → 生产 build_entry_planner 原样返回；
    analysis → 以同一模型对象与同一 v3 inner planner 包 AnalysisPlannerRouter（确定性、零模型调用；
    不新建无界 model）。"""
    if model is None:
        raise MetricEntryRefused("MODEL_REQUIRED", "entry planner 必须消费同一 execution-owner 模型")
    if kind == "analysis":
        legacy_planner = _CME.build_entry_planner(
            kind="legacy", model=model, model_override=model_override,
            bundle_snapshot=bundle_snapshot)
        from analysis_surface_entry import AnalysisPlannerRouter
        router = AnalysisPlannerRouter(model=model, inner=legacy_planner, context=analysis_context)
        try:
            router._entry_kb_hint = getattr(legacy_planner, "_entry_kb_hint", None)
        except Exception:  # noqa: BLE001 — 旧 planner 不接受属性时忽略（hints 仅为说明）
            pass
        return router
    return _CME.build_entry_planner(kind=kind, model=model, model_override=model_override,
                                    bundle_snapshot=bundle_snapshot)


def entry_runner(question_raw: str, task_id: str, *, entry_planner_factory, legacy_runner=None,
                 owner_namespace=None, context: dict | None = None, **kw) -> dict:
    """统一入口 commerce runner：预分类一次 → 选 runner 一次 → 只规划一次。

    analysis → analysis_runner（同一 entry planner 对象；context=该 task 的 owner 绑定上下文）；
    metric / legacy → 生产 entry_runner（**不传 context**，原链行为逐字不变；planner 对象由本函数
    取一次后原样交回，避免二次构造）。"""
    kind = classify(question_raw, owner_namespace=owner_namespace, context=context)
    planner = entry_planner_factory(kind)
    if kind == "analysis":
        from analysis_surface_entry import analysis_runner
        return analysis_runner(question_raw, task_id, planner=planner, context=context, **kw)
    return _CME.entry_runner(question_raw, task_id,
                             entry_planner_factory=lambda _kind: planner,
                             legacy_runner=legacy_runner, owner_namespace=owner_namespace, **kw)


__all__ = ["ENTRY_VERSION", "MetricEntryRefused", "PLAN_SHA256", "readonly_factory",
           "normalize_metric_question", "classify", "build_entry_planner", "entry_runner"]
