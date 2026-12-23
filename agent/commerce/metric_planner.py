"""MC-07D 指标规划路由（所有权：agent/commerce/metric_planner.py；新文件，不改旧 planner/schemas）。

MetricPlannerRouter.plan_question(question) —— 与旧 CommercePlanner 同一 outcome 协议
（{"status": ready|clarify|unsupported|failed, "plan", "trace", "error"}），可被旧 planner_node 原样消费：
- 消费**外部传入**的同一 execution-owner 模型对象（BoundedChargedCommerceModel 或任何实现
  draft_with_repair(messages, validator)/identity() 的对象）；本路由绝不自建 CommerceModel；
- 显式请求（Mxx code / 精确 metric_id / 注册名）走确定性解析：窗口/分组/key=value 参数均来自
  合同白名单（query20._pre_validate 同源）；确定性完成 → 零模型调用；
- 窗口无法确定 → 模型 draft（真实 draft_with_repair；至多一轮 repair 由模型层有界）→ 仍无效 → clarify；
- 非 20 注册项问题：有旧 planner 则委托（旧链可委托），否则 unsupported（零模型）；
- 用户自由文本中的 SQL/库/表/路径永不进入 plan/params；信任根不可经 plan 替换（plan 仅带 registry_sha256 溯源）。
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from commerce_facade import CommerceCancelled  # noqa: E402
from m4_llm_client import mask_secrets  # noqa: E402

from agent.commerce import metric_contracts as MC  # noqa: E402

PROMPT_PATH = REPO / "prompt/commerce/metric_planner_system_v1.md"
MAX_QUESTION_CHARS = 500  # 与旧 00 契约上限一致
SAFE_CALL_KEYS = (
    "attempt_no",
    "attempt_no_in_invocation",
    "ok",
    "finish_reason",
    "usage",
    "model_returned",
    "content_chars",
    "prompt_digest",
)


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def capability_context(reg: dict) -> str:
    lines = ["20 个已注册只读指标（code | metric_id | 名称 | 允许分组 | 默认分组 | 参数:枚举）："]
    for m in reg["metrics"]:
        ps = (
            "; ".join(f"{p['name']}∈{p['enum'] if isinstance(p['enum'], list) else p['enum']}" for p in m["params"])
            or "无"
        )
        lines.append(
            f"- {m['code']} | {m['metric_id']} | {m['name']} | {m['groups_allowed']} | 默认 {m['default_group']} | {ps}"
        )
    lines.append(
        "- M19：measure=theme_share 为投诉主题份额（多行，多标签和可>100%）；measure=coverage 另报规则识别覆盖率；"
        "source 仅 rules_v2（规则信号，非人工 gold）。M10/M11 仅按月；M15/M16 仅标量。比例均为比值（非百分数）。"
    )
    return "\n".join(lines)


class MetricPlannerRouter:
    def __init__(self, *, model, legacy_planner=None, prompt_path: Path | None = None, cancel_check=None):
        if model is None:
            raise ValueError(
                "MODEL_REQUIRED: MetricPlannerRouter 必须消费外部传入的 owner 模型（不自建 CommerceModel）"
            )
        if not callable(getattr(model, "draft_with_repair", None)) or not callable(getattr(model, "identity", None)):
            raise TypeError("model 必须实现 draft_with_repair(messages, validator) 与 identity()")
        self.model = model  # 同一注入对象（预算/截止/覆盖均由该对象自带）
        self.legacy_planner = legacy_planner
        self.prompt_path = prompt_path or PROMPT_PATH
        self.prompt_template = self.prompt_path.read_text(encoding="utf-8")
        self.cancel_check = cancel_check
        self.kb_state = None  # 与旧 planner 属性面兼容（本链不用 KB）
        self.kb_version = None

    # ---- 溯源 ----
    def _source_fingerprints(self) -> dict:
        files = {
            "agent/commerce/metric_planner.py": Path(__file__).resolve(),
            "agent/commerce/metric_contracts.py": REPO / "agent/commerce/metric_contracts.py",
            "prompt/commerce/metric_planner_system_v1.md": Path(self.prompt_path).resolve(),
            "config/metrics/commerce_metric_registry20_v1.json": REPO
            / "config/metrics/commerce_metric_registry20_v1.json",
            "services/commerce_metric_bridge.py": REPO / "services/commerce_metric_bridge.py",
        }
        return {k: _sha(p) for k, p in files.items() if p.is_file()}

    def _registry(self) -> dict:
        from services.commerce_metric_expansion import registry20 as R20  # noqa: WPS433 — 已签装载器（零 DB）

        return R20.load_registry20()

    def _check_cancel(self) -> None:
        if self.cancel_check and self.cancel_check():
            raise CommerceCancelled()

    @staticmethod
    def _unsupported(question: str, reason: str, message: str) -> dict:
        return {
            "plan_id": None,
            "chain": MC.CHAIN,
            "intent": MC.INTENT,
            "metric_code": None,
            "metric_id": None,
            "window": None,
            "group": None,
            "params": {},
            "question_raw": question,
            "rejected_reason": reason,
            "rationale": message[:300],
            "clarifications": [],
            "plan_source": "router",
        }

    # ---- 主入口 ----
    def plan_question(self, question: str) -> dict:
        counters = {
            "model_attempts": 0,
            "llm_responses": 0,
            "deterministic": False,
            "delegated": False,
            "repair_used": False,
            "rule_shortcut_used": 0,
        }
        trace: dict = {
            "question_chars": len(question or ""),
            "counters": counters,
            "source_fingerprints": self._source_fingerprints(),
            "model_identity": self.model.identity() if callable(getattr(self.model, "identity", None)) else None,
            "model_calls": [],
            "kb": None,
        }
        if not question or not question.strip():
            return {
                "status": "failed",
                "plan": None,
                "trace": trace,
                "error": {"code": "EMPTY_QUESTION", "detail_masked": "空问句"},
            }
        if len(question) > MAX_QUESTION_CHARS:
            return {
                "status": "failed",
                "plan": None,
                "trace": trace,
                "error": {"code": "QUESTION_TOO_LONG", "detail_masked": f"len={len(question)}>{MAX_QUESTION_CHARS}"},
            }
        reg = self._registry()
        parsed = MC.parse_metric_request(question, reg)
        if parsed.get("forbidden_hit"):
            trace["forbidden_token_ignored"] = True  # SQL/库/表/路径痕迹只记录，永不入参
        if (
            self.legacy_planner is not None
            and parsed.get("how") == "name"
            and any(kw in question for kw in ("概况", "总览", "经营分析"))
        ):
            parsed = {"status": "no_metric"}
        if parsed["status"] == "no_metric":
            if self.legacy_planner is not None:
                outcome = self.legacy_planner.plan_question(question)
                counters["delegated"] = True
                lt = outcome.get("trace") or {}
                counters["legacy_model_attempts"] = (lt.get("counters") or {}).get("model_attempts")
                outcome["trace"] = {
                    **lt,
                    "metric_router": {
                        "delegated": True,
                        "counters": dict(counters),
                        "source_fingerprints": trace["source_fingerprints"],
                    },
                }
                return outcome
            plan = self._unsupported(
                question,
                "UNSUPPORTED_INTENT",
                "问题未指向 20 个已注册只读指标（显式 code/metric_id/注册名）；旧链未接入本路由",
            )
            return {"status": "unsupported", "plan": plan, "trace": trace, "error": None}
        if parsed["status"] == "clarify":
            plan = MC.clarifications_plan(
                question, None, f"多个指标命中：{parsed.get('candidates')}；请指明一个 code", "AMBIGUOUS_METRIC"
            )
            return {"status": "clarify", "plan": plan, "trace": trace, "error": None}
        code = parsed["metric_code"]
        if parsed["status"] == "ok":
            counters["deterministic"] = True
            try:
                plan = MC.build_metric_plan(
                    reg,
                    metric_code=code,
                    start=parsed["window"][0],
                    end=parsed["window"][1],
                    grouping=parsed["group"],
                    params=parsed["params"],
                    question=question,
                    source="deterministic",
                )
            except Exception as e:  # noqa: BLE001 — 已签 query20 预校验拒绝（零连接）
                return self._refused_as_outcome(question, code, e, trace)
            trace["parse_how"] = parsed.get("how")
            return {"status": "ready", "plan": plan, "trace": trace, "error": None}

        # ---- 窗口/参数需模型 draft（真实 draft_with_repair；模型层预算/repair 有界）----
        self._check_cancel()
        system = self.prompt_template.replace("{capability_context}", capability_context(reg))
        messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
        try:
            result = self.model.draft_with_repair(messages, MC.draft_validator(reg, question))
        except CommerceCancelled:
            raise
        except Exception as e:  # noqa: BLE001 — 预算/截止在 HTTP 前拒绝：显式 failed（零传输），不冒泡裸对象
            code = getattr(e, "code", None) or type(e).__name__
            if code in ("BUDGET_EXHAUSTED", "DeadlineExceeded") or type(e).__name__ == "DeadlineExceeded":
                trace["model_rejected_before_http"] = {
                    "code": code if isinstance(code, str) else type(e).__name__,
                    "charged_attempts": getattr(self.model, "charged_attempts", None),
                }
                return {
                    "status": "failed",
                    "plan": None,
                    "trace": trace,
                    "error": {
                        "code": "BUDGET_EXHAUSTED" if code == "BUDGET_EXHAUSTED" else "DEADLINE_EXCEEDED",
                        "detail_masked": mask_secrets(str(e))[:200],
                    },
                }
            raise
        calls = result.get("calls") or []
        counters["model_attempts"] = result.get("attempt_count", len(calls))
        counters["llm_responses"] = sum(1 for c in calls if c.get("ok"))
        counters["repair_used"] = bool(result.get("repair_used"))
        trace["instance_attempt_total"] = result.get("instance_attempt_total")
        trace["model_calls"] = [{k: c.get(k) for k in SAFE_CALL_KEYS if k in c} for c in calls]
        if result.get("status") == "unavailable":
            return {
                "status": "failed",
                "plan": None,
                "trace": trace,
                "error": {
                    "code": "MODEL_UNAVAILABLE",
                    "detail_masked": str(result.get("detail") or "传输不可用")[:200],
                },
            }
        parsed_draft = result.get("parsed")
        if result.get("status") == "ok" and isinstance(parsed_draft, dict):
            d = MC.MetricPlanDraft(**parsed_draft)
            if d.status == "ready":
                try:
                    plan = MC.build_metric_plan(
                        reg,
                        metric_code=d.metric_code,
                        start=d.window_start,
                        end=d.window_end,
                        grouping=d.group,
                        params=d.params,
                        question=question,
                        source="model_draft",
                    )
                except Exception as e:  # noqa: BLE001
                    return self._refused_as_outcome(question, d.metric_code, e, trace)
                return {"status": "ready", "plan": plan, "trace": trace, "error": None}
            if d.status == "clarify":
                plan = MC.clarifications_plan(
                    question, d.metric_code, d.clarification or "请补充查询窗口（如 2018-06）", "MISSING_WINDOW"
                )
                return {"status": "clarify", "plan": plan, "trace": trace, "error": None}
            return {
                "status": "unsupported",
                "plan": self._unsupported(question, "UNSUPPORTED_INTENT", d.rationale or "模型判定超出 20 注册项"),
                "trace": trace,
                "error": None,
            }
        plan = MC.clarifications_plan(
            question,
            code,
            f"无法确定查询窗口/参数（{str(result.get('detail') or '')[:120]}）；请显式给出如 2018-06",
            "MISSING_WINDOW",
        )
        return {"status": "clarify", "plan": plan, "trace": trace, "error": None}

    @staticmethod
    def _refused_as_outcome(question: str, code: str, e: Exception, trace: dict) -> dict:
        ec = getattr(e, "code", type(e).__name__)
        detail = getattr(e, "detail", str(e))[:200]
        if ec in ("window_invalid", "calendar_invalid", "window_not_month_aligned"):
            plan = MC.clarifications_plan(
                question, code, f"窗口不合法：{ec}；请给出规范 YYYY-MM-DD（M10/M11 须整月对齐）", "MISSING_WINDOW"
            )
            return {"status": "clarify", "plan": plan, "trace": trace, "error": None}
        reason = (
            "PARAM_OUT_OF_WHITELIST"
            if ec in ("parameter_not_allowed", "category_invalid")
            or ec.endswith("_illegal")
            or ec == "source_unavailable"
            else ("GROUP_NOT_SUPPORTED" if ec == "group_not_supported_for_metric" else "METRIC_NOT_AVAILABLE")
        )
        return {
            "status": "unsupported",
            "plan": MetricPlannerRouter._unsupported(question, reason, f"{ec}:{detail}"),
            "trace": trace,
            "error": None,
        }
