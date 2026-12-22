"""MC-07D 指标查询合同（所有权：agent/commerce/metric_contracts.py；新文件，不改旧 schemas/planner）。

- MetricPlanDraft：模型 draft 的严格 Pydantic 模型（extra="forbid"），字段仅为注册表允许的结构化参数；
  用户自由文本中的 SQL/库/表/路径不可能进入任何字段（无对应字段 + 未知键即无效）。
- parse_metric_request：显式请求的确定性解析（code/metric_id、窗口、分组、key=value 参数）；
- build_metric_plan：以已签 query20._pre_validate（同一白名单实现）校验并组装 plan dict；
- 信任根不可经 plan/params 替换：plan 仅携带 registry_sha256 作为溯源标识，运行时信任根在
  commerce_metric_bridge（MC-07C adoption source_sha256_map 常量）逐次比对实际字节。
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CHAIN = "metric_registry20"
INTENT = "metric_query"
METRIC_CODE_RE = re.compile(r"\b(M(?:0[1-9]|1[0-9]|20))\b")
YM_RE = re.compile(r"(?<!\d)((?:20\d{2})-(?:0[1-9]|1[0-2]))(?!\d)")
DATE_RE = re.compile(r"(?<!\d)((?:20\d{2})-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01]))(?!\d)")
CN_YM_RE = re.compile(r"(20\d{2})年\s*(1[0-2]|0?[1-9])月")
KV_RE = re.compile(r"\b([a-z_]+)=([A-Za-z0-9_]+)\b")
GROUP_WORD_RE = re.compile(r"(按月|逐月|月份|月度|month)", re.I)
SCALAR_WORD_RE = re.compile(r"(标量|单值|总计|汇总|scalar)", re.I)
FORBIDDEN_TOKEN_RE = re.compile(
    r"\b(select|insert|update|delete|drop|create|alter|from\s+[`a-z_]+\.|commerce_dw|\.sql\b|\\\\|[a-z]:\\)", re.I
)


class MetricPlanDraft(BaseModel):
    """模型 draft（extra=forbid）：只允许注册表内的结构化参数。"""

    model_config = ConfigDict(extra="forbid")
    status: Literal["ready", "clarify", "unsupported"]
    metric_code: str | None = Field(default=None, pattern=r"^M(0[1-9]|1[0-9]|20)$")
    window_start: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    window_end: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    group: Literal["scalar", "month"] | None = None
    params: dict[str, str] = Field(default_factory=dict)
    clarification: str = Field(default="", max_length=200)
    rationale: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def _shape(self):
        if self.status == "ready":
            if not (self.metric_code and self.window_start and self.window_end):
                raise ValueError("ready 需要 metric_code/window_start/window_end")
        for k, v in self.params.items():
            if not re.fullmatch(r"[a-z_]{1,32}", k) or not re.fullmatch(r"[A-Za-z0-9_\-]{1,64}", v or ""):
                raise ValueError(f"param 形状非法: {k}={v!r}")
        return self


class MetricPlanError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}:{detail}"[:400])
        self.code, self.detail = code, detail


def month_window(ym: str) -> tuple[str, str]:
    y, m = int(ym[:4]), int(ym[5:7])
    return (f"{y}-{m:02d}-01", f"{y + 1}-01-01" if m == 12 else f"{y}-{m + 1:02d}-01")


def _next_day(d: str) -> str:
    import datetime as _dt

    return (_dt.date.fromisoformat(d) + _dt.timedelta(days=1)).isoformat()


def parse_window(question: str) -> tuple[str, str] | None:
    """确定性窗口：显式双日期（含 .. / ~ / to / 至 / 到）> 单日期（当日右开）> YYYY-MM / YYYY年M月。"""
    dates = DATE_RE.findall(question)
    if len(dates) >= 2:
        return dates[0], dates[1]
    if len(dates) == 1:
        return dates[0], _next_day(dates[0])
    cn = CN_YM_RE.search(question)
    if cn:
        return month_window(f"{cn.group(1)}-{int(cn.group(2)):02d}")
    ym = YM_RE.findall(question)
    if len(ym) == 1:
        return month_window(ym[0])
    return None


def parse_metric_request(question: str, reg: dict) -> dict:
    """确定性解析显式请求。返回 {metric_code, window, group, params, kvs, status, why}。
    - code：`\bMxx\b` 精确；或精确 metric_id；或注册名子串唯一命中（多命中=歧义）。
    - 窗口无法确定 → status="needs_model"（交模型 draft）；
    - 含 SQL/库/表/路径痕迹 → 记录 forbidden_hit（不进入任何字段）。"""
    q = question or ""
    codes = sorted(set(METRIC_CODE_RE.findall(q)))
    ids = [m for m in reg["metrics"] if m["metric_id"] in q]
    by_name = []
    if not codes and not ids:
        for m in reg["metrics"]:
            core = (m["name"] or "").split("（")[0]
            if core and (core in q or (len(core) >= 3 and len(core) <= 6 and core[-3:] in q)):
                by_name.append(m)
    if codes:
        code, how = codes[0], "code"
        if len(codes) > 1:
            return {"status": "clarify", "why": "AMBIGUOUS_METRIC", "candidates": codes}
    elif ids:
        code, how = ids[0]["code"], "metric_id"
    elif by_name:
        if len(by_name) > 1:
            return {"status": "clarify", "why": "AMBIGUOUS_METRIC", "candidates": [m["code"] for m in by_name]}
        code, how = by_name[0]["code"], "name"
    else:
        return {"status": "no_metric"}
    kvs = {k: v for k, v in KV_RE.findall(q)}
    group = "month" if GROUP_WORD_RE.search(q) else ("scalar" if SCALAR_WORD_RE.search(q) else None)
    win = parse_window(q)
    return {
        "status": "ok" if win else "needs_model",
        "metric_code": code,
        "how": how,
        "window": win,
        "group": group,
        "params": kvs,
        "forbidden_hit": bool(FORBIDDEN_TOKEN_RE.search(q)),
    }


def draft_validator(reg: dict, question: str):
    """给 draft_with_repair 的校验器（真实签名 validate(parsed)->str|None）。"""
    codes = {m["code"] for m in reg["metrics"]}

    def _validate(parsed: dict) -> str | None:
        try:
            d = MetricPlanDraft(**(parsed if isinstance(parsed, dict) else {}))
        except Exception as e:  # noqa: BLE001 — pydantic ValidationError 等
            return f"形状不符: {str(e)[:200]}"
        if d.status != "ready":
            return None
        if d.metric_code not in codes:
            return f"metric_code 未注册: {d.metric_code}"
        entry = next(m for m in reg["metrics"] if m["code"] == d.metric_code)
        if d.group is not None and d.group not in entry["groups_allowed"]:
            return f"group 不支持: {d.metric_code}:{d.group}"
        spec = {p["name"]: p for p in entry["params"]}
        bad = [k for k in d.params if k not in spec]
        if bad:
            return f"未知参数: {bad}; 允许={sorted(spec)}"
        for k, v in d.params.items():
            enum = spec[k]["enum"]
            if isinstance(enum, list) and v not in enum:
                return f"枚举非法: {k}={v}; 允许={enum}"
            if isinstance(enum, str) and enum.startswith("regex:") and re.fullmatch(enum[6:], v) is None:
                return f"category 形状非法: {v}"
        return None

    return _validate


def build_metric_plan(
    reg: dict, *, metric_code: str, start: str, end: str, grouping, params: dict, question: str, source: str
) -> dict:
    """以已签 query20._pre_validate 做最终结构校验（同一白名单实现；不连库），组装 plan。"""
    from services.commerce_metric_expansion import query20 as Q  # noqa: WPS433
    from services.commerce_metric_expansion import registry20 as R20  # noqa: WPS433

    entry = R20.get_entry(reg, metric_code)
    grouping, clean = Q._pre_validate(entry, start, end, grouping, dict(params or {}), _PASS_FACTORY)
    if str(entry.get("window_contract") or "").startswith("month_aligned"):  # M10/M11：整月合同 → 规划期即澄清
        import datetime as _dt

        s, e = _dt.date.fromisoformat(start), _dt.date.fromisoformat(end)
        if s.day != 1 or e.day != 1:
            raise Q.Query20Refused("window_not_month_aligned", f"{metric_code}:{start}..{end}")
    if entry["backend"] == "m19_query":  # 与已签 query20._dispatch 同一默认规则：plan 携带有效参数（严格守恒）
        clean = {
            "measure": clean.get("measure", "theme_share"),
            "theme": clean.get("theme"),
            "source": clean.get("source", "rules_v2"),
        }
    payload = {
        "chain": CHAIN,
        "intent": INTENT,
        "metric_code": entry["code"],
        "window": {"start": start, "end": end},
        "group": grouping,
        "params": clean,
    }
    plan_id = (
        "mp_"
        + hashlib.sha256(
            json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()[:24]
    )
    return {
        "plan_id": plan_id,
        "chain": CHAIN,
        "intent": INTENT,
        "metric_code": entry["code"],
        "metric_id": entry["metric_id"],
        "metric_name": entry["name"],
        "backend": entry["backend"],
        "unit": entry["unit"],
        "value_kind": entry["value_kind"],
        "multi_row": entry["multi_row"],
        "window": {"start": start, "end": end, "right_open": True, "contract": entry["window_contract"]},
        "group": grouping,
        "group_default": entry["default_group"],
        "params": clean,
        "registry_sha256": reg["_registry_sha256"],
        "registry_version": reg["registry_version"],
        "question_raw": question,
        "plan_source": source,
        "clarifications": [],
    }


def _PASS_FACTORY():  # 仅用于 _pre_validate 的可调用检查；永不被调用（连接前）
    raise AssertionError("plan validation must not connect")


def clarifications_plan(question: str, code: str | None, message: str, code_str: str) -> dict:
    return {
        "plan_id": None,
        "chain": CHAIN,
        "intent": INTENT,
        "metric_code": code,
        "metric_id": None,
        "window": None,
        "group": None,
        "params": {},
        "question_raw": question,
        "clarifications": [{"code": code_str, "message": message[:300]}],
        "plan_source": "router",
    }
