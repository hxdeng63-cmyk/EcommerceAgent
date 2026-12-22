# -*- coding: utf-8 -*-
"""M5-03 planner schemas（所有权：agent/commerce/schemas.py）。

模型业务 draft 的 Pydantic 严格模型（extra="forbid"：未知字段即 draft 无效 → repair 一轮 → 仍无效即失败）。
最终 QueryPlan 组装后仍必须通过 02 入口同一 schema 闸（services.commerce_contracts.validate_query_plan）。
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

CLARIFY_CODES = ("MISSING_MONTH", "MISSING_CATEGORY", "AMBIGUOUS_METRIC",
                  "AMBIGUOUS_GROUP", "MISSING_COMPARE_GROUP")
REJECT_REASONS = ("UNSUPPORTED_INTENT", "METRIC_NOT_AVAILABLE", "OUT_OF_SCOPE_FIELD",
                   "PARAM_OUT_OF_WHITELIST", "FROZEN_LABEL_ROUTE_REFUSED")
MONTHLY_INTENTS = ("month_pair_compare", "month_overview", "late_rate_month", "category_top",
                    "category_share_sum", "category_named", "category_diagnostic_allstatus",
                    "grain_discipline")
LOGISTICS_INTENT = "logistics_late_vs_on_time_bad_review"
METRICS_MONTHLY = ("revenue_month", "orders_month", "aov_month", "category_share", "late_rate_month")
METRICS_LOGISTICS = ("bad_review_rate_m16_d04", "rated_orders", "unrated_orders",
                      "late_orders_full", "on_time_orders_full", "coverage_indexed_over_total")


class ClarifyItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Literal["MISSING_MONTH", "MISSING_CATEGORY", "AMBIGUOUS_METRIC",
                   "AMBIGUOUS_GROUP", "MISSING_COMPARE_GROUP"]
    message: str = Field(max_length=300)


class WindowDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_exclusive: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class CompareDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group_a: dict
    group_b: dict


class PlanDraft(BaseModel):
    """模型业务 draft（系统之后补 plan_id/question_raw/evidence_policy 固定字段）。"""
    model_config = ConfigDict(extra="forbid")

    status: Literal["ready", "clarify", "unsupported"]
    chain: Literal["monthly_ops", "logistics_bad_review"]
    intent: str = Field(max_length=64)
    d07_question_key: Optional[str] = Field(default=None, max_length=64)
    months: Optional[list[str]] = Field(default=None, max_length=8)
    states: Optional[list[str]] = Field(default=None, max_length=10)
    categories: Optional[list[str]] = Field(default=None, max_length=8)
    metrics_monthly: Optional[list[str]] = Field(default=None, max_length=8)
    metrics_logistics: Optional[list[str]] = Field(default=None, max_length=8)
    window: Optional[WindowDraft] = None
    compare: Optional[CompareDraft] = None
    needs_reviews: Optional[bool] = None
    clarifications: Optional[list[ClarifyItem]] = Field(default=None, max_length=5)
    rejected_reason: Optional[Literal[
        "UNSUPPORTED_INTENT", "METRIC_NOT_AVAILABLE", "OUT_OF_SCOPE_FIELD",
        "PARAM_OUT_OF_WHITELIST", "FROZEN_LABEL_ROUTE_REFUSED"]] = None
    rationale: str = Field(default="", max_length=300)

    def params_clean(self) -> dict:
        """draft → params dict（None 字段剔除；窗口 None 端剔除）。"""
        p: dict = {}
        if self.d07_question_key:
            p["d07_question_key"] = self.d07_question_key
        for k in ("months", "states", "categories",
                   "metrics_monthly", "metrics_logistics"):
            v = getattr(self, k)
            if v:
                p[k] = list(v)
        if self.window and (self.window.start or self.window.end_exclusive):
            w = {}
            if self.window.start:
                w["start"] = self.window.start
            if self.window.end_exclusive:
                w["end_exclusive"] = self.window.end_exclusive
            p["window"] = w
        if self.compare:
            p["compare"] = {"group_a": self.compare.group_a, "group_b": self.compare.group_b}
        if self.needs_reviews is not None:
            p["needs_reviews"] = self.needs_reviews
        return p

    def safe_summary(self) -> dict:
        """draft 安全摘要（入证据；不含任何凭据/SDK 对象）。"""
        return {"status": self.status, "chain": self.chain, "intent": self.intent,
                 "d07_question_key": self.d07_question_key,
                 "months": self.months, "states": self.states,
                 "categories": self.categories,
                 "metrics_monthly": self.metrics_monthly,
                 "metrics_logistics": self.metrics_logistics,
                 "window": self.window.model_dump() if self.window else None,
                 "needs_reviews": self.needs_reviews,
                 "clarifications_n": len(self.clarifications or []),
                 "rejected_reason": self.rejected_reason,
                 "rationale": self.rationale}
