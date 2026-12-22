"""M5-02 业务契约模型/验证（与 00 JSON 契约 v1.2 语义一致；不改 00 原件）。

与 docs/implementation/M5-00/tools/validate_contracts.py 同源规则的业务侧实现：
- QueryPlan：status=ready/clarify/unsupported；链-意图允许集（哨兵除外）；R1/R2 ready 严格规则；
  R3 半开窗；R5b key↔intent 只读 catalog 实映射；key 与显式 months 互斥（既选语义）。
- StepResult/Report/ChartDataset：00 report_chart@1 对齐（JSON 可序列化；连接/SDK 对象不入模型）。
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys_m = Path(__file__).resolve().parent
import sys  # noqa: E402

sys.path.insert(0, str(sys_m))

import monthly_analysis as ma  # noqa: E402

# 00 冻结契约 + 00 已批验证器（只读复用；schema 闸同语义，不安装依赖）
QP_CONTRACT_PATH = REPO / "config/contracts/commerce_m5/query_plan.contract.json"
_QP_CONTRACT = json.loads(QP_CONTRACT_PATH.read_text(encoding="utf-8"))
_QP00_SPEC = importlib.util.spec_from_file_location(
    "m5_00_validate_contracts", REPO / "docs/implementation/M5-00/tools/validate_contracts.py"
)
_QP00 = importlib.util.module_from_spec(_QP00_SPEC)
_QP00_SPEC.loader.exec_module(_QP00)


def _schema_gate(plan) -> None:
    """00 freeze contract full structural gate (reuse 00 approved validator semantics)."""
    if not isinstance(plan, dict):
        raise CommerceRefused("SCHEMA_CONFORMANCE", "plan: top level must be object")
    errs: list[str] = []
    _QP00._check(plan, _QP_CONTRACT, "plan", errs)
    if errs:
        raise CommerceRefused("SCHEMA_CONFORMANCE", " | ".join(errs[:6])[:400])


MONTHLY_INTENTS = (
    "month_pair_compare",
    "month_overview",
    "late_rate_month",
    "category_top",
    "category_share_sum",
    "category_named",
    "category_diagnostic_allstatus",
    "grain_discipline",
)
LOGISTICS_INTENT = "logistics_late_vs_on_time_bad_review"
SENTINELS = {"clarify", "unsupported"}
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
STATE_RE = re.compile(r"^[A-Z]{2}$")
CATEGORY_RE = re.compile(r"^[a-z0-9_]{1,64}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
METRICS_MONTHLY = ("revenue_month", "orders_month", "aov_month", "category_share", "late_rate_month")
METRICS_LOGISTICS = (
    "bad_review_rate_m16_d04",
    "rated_orders",
    "unrated_orders",
    "late_orders_full",
    "on_time_orders_full",
    "coverage_indexed_over_total",
)
# 00 白名单 alias → D07 实际 metric_id（逐一在 knowledge/generated/d07/d07_metrics_registry.json
# 与 METRIC_BY_INTENT 核真；映射缺失属 gap2 已修复，不冒称 D07 能力不足）
ALIAS_TO_METRIC_ID = {
    "revenue_month": "m01_monthly_goods_revenue_delivered_brl",
    "orders_month": "m02_valid_delivered_orders",
    "aov_month": "m04_avg_order_value_delivered_brl",
    "category_share": "m11_category_sales_contribution",
    "late_rate_month": "m13_delivery_late_rate_naturaldays",
}


def resolve_monthly_metrics(mm_aliases: list[str] | None, intent: str) -> dict:
    """口径别名→D07 metric_id 解析（validate 与报告三列共用的同一可信映射）。

    B6 语义边界：解析结果只进 step/报告元数据（requested_metrics_resolved_ids），
    不写回 QueryPlan.params（00 契约 params additionalProperties:false）。
    未知 alias/内部 ID → BAD_METRICS_MONTHLY；映射后超出该 intent 实际产出 → METRIC_NOT_AVAILABLE。
    """
    if not mm_aliases:
        return {}
    intent_ids = set(ma.METRIC_BY_INTENT.get(intent, []))
    mapped = {x: ALIAS_TO_METRIC_ID.get(x) for x in mm_aliases}
    unknown = sorted(x for x, v in mapped.items() if v is None)
    if unknown:
        raise CommerceRefused(
            "BAD_METRICS_MONTHLY", "未知 alias/内部 ID 不允许（alias 白名单见 00 契约）：" + ", ".join(unknown)
        )
    unavailable = sorted(set(mapped.values()) - intent_ids)
    if unavailable:
        raise CommerceRefused("METRIC_NOT_AVAILABLE", "请求指标超出该 intent 实际产出：" + ", ".join(unavailable))
    return mapped


EVIDENCE_POLICY = {
    "statistics_cohort": (
        "全量当前 Doris delivered_valid cohort（is_delivered=1，含 M13 日期排除并分列）；"
        "订单级 D04 代表评分 rep_review_score_d04；raw score_band/other 不参与订单统计口径"
    ),
    "raw_evidence": (
        "评论证据仅取已核 800 评论索引（NB01 六重校验；raw review_score 仅过滤证据面）；"
        "覆盖率=已索引候选/全量候选（含空正文）分列"
    ),
}


class CommerceRefused(Exception):
    """业务拒绝/澄清/不支持（code + detail；可序列化）。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")

    def to_dict(self) -> dict:
        return {"code": self.code, "detail_masked": self.detail[:300]}


def key_intent_map() -> dict[str, str]:
    """只读 catalog() 取实际 Key→Intent 映射（12 键；与 00 R5b 同源）。"""
    return {k: v["intent"] for k, v in ma.catalog().items()}


def _dup(seq) -> bool:
    return len(set(seq)) != len(list(seq))


def validate_query_plan(plan: dict, *, key_map: dict[str, str] | None = None) -> dict:
    """校验/规范化 QueryPlan（00 v1.2 语义）。返回规范化 dict；违规 raise CommerceRefused。

    status=ready → 全链规则强制；clarify/unsupported → 非执行终态（哨兵/已识别链意图均可，
    但跨链意图任何 status 拒绝；各自必备/禁止字段见实现）。
    """
    km = key_map or key_intent_map()
    _schema_gate(plan)
    import json as _json

    params = _json.loads(_json.dumps(plan["params"]))
    plan = {**plan, "params": params}
    if not isinstance(plan, dict):
        raise CommerceRefused("PLAN_NOT_OBJECT", type(plan).__name__)
    if plan.get("contract") != "commerce_m5/query_plan@1":
        raise CommerceRefused("CONTRACT_MISMATCH", str(plan.get("contract"))[:60])
    for k in ("plan_id", "chain", "intent", "question_raw", "status", "params", "evidence_policy"):
        if k not in plan:
            raise CommerceRefused("FIELD_MISSING", k)
    chain, intent, status = plan["chain"], plan["intent"], plan["status"]
    if chain not in ("monthly_ops", "logistics_bad_review"):
        raise CommerceRefused("UNKNOWN_CHAIN", str(chain)[:24])
    all_intents = set(MONTHLY_INTENTS) | {LOGISTICS_INTENT} | SENTINELS
    if intent not in all_intents:
        raise CommerceRefused("UNKNOWN_INTENT", str(intent)[:24])
    if status not in ("ready", "clarify", "unsupported"):
        raise CommerceRefused("UNKNOWN_STATUS", str(status)[:24])
    # 跨链意图（哨兵除外）任何 status 拒绝
    if intent not in SENTINELS:
        if chain == "monthly_ops" and intent not in MONTHLY_INTENTS:
            raise CommerceRefused("CHAIN_INTENT_MISMATCH", f"monthly_ops vs {intent}")
        if chain == "logistics_bad_review" and intent != LOGISTICS_INTENT:
            raise CommerceRefused("CHAIN_INTENT_MISMATCH", f"logistics vs {intent}")
    params = plan.get("params") or {}
    if not isinstance(params, dict):
        raise CommerceRefused("PARAMS_NOT_OBJECT", type(params).__name__)
    allowed_param_keys = {
        "d07_question_key",
        "months",
        "states",
        "categories",
        "metrics_monthly",
        "metrics_logistics",
        "compare",
        "needs_reviews",
        "window",
    }
    unknown = sorted(set(params) - allowed_param_keys)
    if unknown:
        raise CommerceRefused("UNKNOWN_PARAM_FIELD", ",".join(unknown)[:80])
    months = params.get("months")
    if months is not None:
        if (
            not isinstance(months, list)
            or not (1 <= len(months) <= 2)
            or any(not isinstance(x, str) or not MONTH_RE.match(x) for x in months)
        ):
            raise CommerceRefused("BAD_MONTHS", str(months)[:60])
    states = params.get("states")
    if states is not None:
        if (
            not isinstance(states, list)
            or not (1 <= len(states) <= 10)
            or any(not isinstance(x, str) or not STATE_RE.match(x) for x in states)
        ):
            raise CommerceRefused("BAD_STATES", str(states)[:60])
    categories = params.get("categories")
    if categories is not None:
        if (
            not isinstance(categories, list)
            or not (1 <= len(categories) <= 8)
            or any(not isinstance(x, str) or not CATEGORY_RE.match(x) for x in categories)
        ):
            raise CommerceRefused("BAD_CATEGORIES", str(categories)[:60])
    mm = params.get("metrics_monthly")
    if mm is not None:
        if not isinstance(mm, list) or not mm or any(x not in METRICS_MONTHLY for x in mm):
            raise CommerceRefused("BAD_METRICS_MONTHLY", str(mm)[:80])
    ml = params.get("metrics_logistics")
    if ml is not None:
        if not isinstance(ml, list) or not ml or any(x not in METRICS_LOGISTICS for x in ml):
            raise CommerceRefused("BAD_METRICS_LOGISTICS", str(ml)[:80])
    w = params.get("window")
    if w is not None:
        s, e = w.get("start"), w.get("end_exclusive")
        if (s and not DATE_RE.match(s)) or (e and not DATE_RE.match(e)):
            raise CommerceRefused("BAD_WINDOW_DATE", f"{s}/{e}")
        if s and e and not s < e:
            raise CommerceRefused("WINDOW_NOT_HALF_OPEN", f"{s} !< {e}")
    key = params.get("d07_question_key")
    if key is not None and key not in km:
        raise CommerceRefused("UNKNOWN_D07_KEY", str(key)[:40])
    if key is not None and months is not None:
        raise CommerceRefused("CONFLICT_KEY_AND_MONTHS", "d07_question_key 与显式 months 互斥（既选语义）")

    if status == "ready":
        if intent in SENTINELS:
            raise CommerceRefused("READY_INTENT_SENTINEL", intent)
        if plan.get("rejected_reason") is not None:
            raise CommerceRefused("READY_WITH_REJECT", str(plan.get("rejected_reason"))[:40])
        if plan.get("clarifications"):
            raise CommerceRefused("READY_WITH_CLARIFICATIONS", "")
        if chain == "monthly_ops":
            if key is None and months is None:
                raise CommerceRefused("MISSING_KEY_AND_MONTHS", "ready monthly 必备其一")
            if key is not None and intent != km[key]:
                raise CommerceRefused("KEY_INTENT_MISMATCH", f"key={key} catalog intent={km[key]} != {intent}")
            if params.get("metrics_logistics"):
                raise CommerceRefused("CHAIN_PARAM_MISMATCH", "monthly 链禁止 metrics_logistics")
            if params.get("compare"):
                raise CommerceRefused("CHAIN_PARAM_MISMATCH", "monthly 链禁止 compare")
            if params.get("needs_reviews") is True:
                raise CommerceRefused("CHAIN_PARAM_MISMATCH", "monthly 链无需 needs_reviews=true")
            if params.get("states") or params.get("categories") or params.get("window"):
                raise CommerceRefused(
                    "CHAIN_PARAM_MISMATCH", "monthly catalog 键不支持州/品类/window 条件（显式拒绝，不静默忽略）"
                )
            mm_u = params.get("metrics_monthly")
            if mm_u:
                # B6：仅做子集校验（同一可信映射）；解析元数据不注入 params，
                # 由 facade 分析/报告层经 resolve_monthly_metrics 单独承载。
                resolve_monthly_metrics(mm_u, intent)
        else:
            if intent != LOGISTICS_INTENT:
                raise CommerceRefused("CHAIN_INTENT_MISMATCH", f"logistics ready intent={intent}")
            if not params.get("compare"):
                raise CommerceRefused("MISSING_COMPARE_GROUP", "ready logistics 必备 late/on_time 成对")
            cmp_ = params["compare"]
            ga = (cmp_.get("group_a") or {}).get("logistics")
            gb = (cmp_.get("group_b") or {}).get("logistics")
            if not (ga == "late" and gb == "on_time"):
                raise CommerceRefused("BAD_COMPARE_GROUPS", f"{ga}/{gb}")
            if params.get("needs_reviews") is not True:
                raise CommerceRefused(
                    "NEEDS_REVIEWS_REQUIRED",
                    "ready logistics 必须显式 needs_reviews=true（00 R2/N9 冻结语义；纯统计诉求走 clarify/unsupported，非本批合法 ready 物流链）",
                )
            if params.get("metrics_monthly"):
                raise CommerceRefused("CHAIN_PARAM_MISMATCH", "logistics 链禁止 metrics_monthly")
            if key is not None:
                raise CommerceRefused("CHAIN_PARAM_MISMATCH", "logistics 链禁止 d07_question_key")
            if params.get("months") and len(params["months"]) != 1:
                raise CommerceRefused(
                    "COHORT_MONTHS_ARRAY_UNSUPPORTED",
                    "logistics cohort 单月口径；months 缺省=全期（确定性支持），多月请分次请求",
                )
    elif status == "clarify":
        cls_ = plan.get("clarifications")
        if not cls_ or not isinstance(cls_, list):
            raise CommerceRefused("CLARIFY_REQUIRES_ITEMS", "clarify 必备 clarifications")
        if plan.get("rejected_reason") is not None:
            raise CommerceRefused("CLARIFY_WITH_REJECT", "")
    elif status == "unsupported":
        if not plan.get("rejected_reason") or plan["rejected_reason"] is None:
            raise CommerceRefused("UNSUPPORTED_REQUIRES_REASON", "必须有 rejected_reason")
        if plan.get("clarifications"):
            raise CommerceRefused("UNSUPPORTED_WITH_CLARIFICATIONS", "")

    out = {
        "contract": "commerce_m5/query_plan@1",
        "plan_id": plan["plan_id"],
        "chain": chain,
        "intent": intent,
        "question_raw": plan["question_raw"][:500],
        "status": status,
        "params": params,
        "evidence_policy": dict(EVIDENCE_POLICY),
    }
    if status == "clarify":
        out["clarifications"] = plan["clarifications"]
    if status == "unsupported":
        out["rejected_reason"] = plan["rejected_reason"]
    elif "rejected_reason" in plan:
        out["rejected_reason"] = None
    if status == "clarify":
        out.setdefault("rejected_reason", None)
    return out


def plan_fingerprint(normalized_ready_plan: dict) -> str:
    """规范化计划指纹（幂等键）：chain/intent/params 规范排序后 SHA256。"""
    payload = {
        "chain": normalized_ready_plan["chain"],
        "intent": normalized_ready_plan["intent"],
        "params": normalized_ready_plan["params"],
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class StepResult:
    """分步结果（JSON 可序列化；不含连接/SDK 对象）。"""

    step: str
    ok: bool
    payload: dict = field(default_factory=dict)
    error: dict | None = None
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "step": self.step,
            "ok": self.ok,
            "payload": self.payload,
            "error": self.error,
            "elapsed_ms": round(self.elapsed_ms, 1),
        }


@dataclass
class ChartDataset:
    chart_id: str
    task_id: str
    type: str  # bar|line|table
    title: str
    series: list[dict]
    source: dict

    def to_dict(self) -> dict:
        return {
            "contract": "commerce_m5/report_chart@1",
            "chart_id": self.chart_id,
            "task_id": self.task_id,
            "type": self.type,
            "title": self.title,
            "series": self.series,
            "source": self.source,
        }


@dataclass
class Report:
    task_id: str
    chain: str
    generated_at_utc: str
    status: str  # complete_verified|partial_with_limitations|failed
    data_versions: dict
    sql_refs: list[dict]
    stats: dict
    evidence: dict
    limitations: list[str]
    markdown_ref: str | None = None
    chart_dataset_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "contract": "commerce_m5/report_chart@1",
            "task_id": self.task_id,
            "chain": self.chain,
            "generated_at_utc": self.generated_at_utc,
            "status": self.status,
            "data_versions": self.data_versions,
            "sql_refs": self.sql_refs,
            "stats": self.stats,
            "evidence": self.evidence,
            "limitations": self.limitations,
            "markdown_ref": self.markdown_ref,
            "chart_dataset_refs": self.chart_dataset_refs,
        }


def short_id(seed: str, prefix: str, n: int = 12) -> str:
    return prefix + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:n]


def short_task_id(seed: str) -> str:
    return prefix_task(seed)


def prefix_task(seed: str) -> str:
    return "ct_" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]


def load_task_contract() -> dict:
    """00 task_event/report_chart 契约原文（只读引用，用于 JSON 契约一致性说明）。"""
    p00 = REPO / "docs/implementation/M5-00"
    # 00 目录不持契约副本；契约在 config/contracts/commerce_m5/
    cdir = REPO / "config/contracts/commerce_m5"
    out = {}
    for name in ("task_event.contract.json", "report_chart.contract.json"):
        p = cdir / name
        if p.exists():
            out[name] = json.loads(p.read_text(encoding="utf-8"))
    return out


def empty_report_guard(fn):
    """装饰器占位：报告生成失败必须抛出，不允许返回半成功对象（语义守卫）。"""
    return fn
