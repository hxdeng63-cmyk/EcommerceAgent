"""CommerceAgent Answer V2 — strict contract models and JSON serializers.

Preserves the 10-key TerminalResponse contract for both real Doris/RAGFlow/glm-5.4
mode and offline synthetic regression mode:
- Terminal keys:
  status, answer, scope, gaps, hypotheses, needed, advice, follow_up, evidence, rows
- In offline synthetic mode, rows[].category is constrained to ("H", "D", "TOTAL").
- In real mode, rows[].category supports "TOTAL" as well as authorized real Olist
  category identifiers (e.g. "bed_bath_table", "housewares") or metric scope labels.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

VALID_ROLES = ("ops", "manager", "analyst")
VALID_SCENARIOS = ("complete", "missing")
VALID_STATUSES = ("answered", "partial", "clarify", "denied", "fallback", "error")
VALID_ROW_CATEGORIES = ("H", "D", "TOTAL")

_REAL_CATEGORY_LABEL_RE = re.compile(r"^(?:TOTAL|UNKNOWN|[A-Za-z0-9_.:/\-]{1,80})$")

TERMINAL_KEYS = (
    "status",
    "answer",
    "scope",
    "gaps",
    "hypotheses",
    "needed",
    "advice",
    "follow_up",
    "evidence",
    "rows",
)


def _clean_number(value: int | float | None) -> int | float | None:
    """Normalize a numeric contract value without zero-filling or losing precision.

    The signed metric chain intentionally preserves decimal values as strings (for
    example ``"867953.46"``).  The V2 JSON contract only exposes finite int/float,
    so convert explicitly here.  Null-ish strings, booleans, NaN/inf and invalid
    decimals remain ``None`` (never ``0``).
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        if value.is_integer():
            return int(value)
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        converted = float(value)
        if not math.isfinite(converted):
            return None
        if value == value.to_integral_value():
            return int(value)
        return converted
    if isinstance(value, str):
        text = value.strip()
        if not text or text.lower() in {"null", "none", "nan", "inf", "+inf", "-inf", "n/a", "na"}:
            return None
        try:
            dec = Decimal(text)
        except (InvalidOperation, ValueError):
            return None
        if not dec.is_finite():
            return None
        converted = float(dec)
        if not math.isfinite(converted):
            return None
        if dec == dec.to_integral_value():
            return int(dec)
        return converted
    return None


@dataclass(frozen=True)
class EvidenceItem:
    id: str
    source: str
    detail: str
    published_at: str | None = None
    retrieved_at: str | None = None

    def to_dict(self) -> dict[str, str]:
        out: dict[str, str] = {
            "id": str(self.id),
            "source": str(self.source),
            "detail": str(self.detail),
        }
        if self.published_at:
            out["published_at"] = str(self.published_at)
        if self.retrieved_at:
            out["retrieved_at"] = str(self.retrieved_at)
        return out


@dataclass(frozen=True)
class ResultRow:
    category: str
    before: int | float | None = None
    after: int | float | None = None
    volume: int | float | None = None
    price: int | float | None = None
    allow_real_category: bool = False
    period: str | None = None
    ratio_field: str | None = None
    ratio: float | None = None

    def to_dict(self) -> dict[str, Any]:
        if not self.allow_real_category:
            if self.category not in VALID_ROW_CATEGORIES:
                raise ValueError(f"Invalid row category: {self.category!r}")
        else:
            if not isinstance(self.category, str) or not _REAL_CATEGORY_LABEL_RE.fullmatch(self.category.strip()):
                raise ValueError(f"Invalid real row category label: {self.category!r}")
        result: dict[str, Any] = {
            "category": self.category,
            "before": _clean_number(self.before),
            "after": _clean_number(self.after),
            "volume": _clean_number(self.volume),
            "price": _clean_number(self.price),
        }
        if self.period:
            result["period"] = self.period
        if self.ratio_field is not None:
            if self.ratio_field not in ("share", "mom_pct"):
                raise ValueError("Unsupported ratio field")
            result[self.ratio_field] = _clean_number(self.ratio)
        return result


@dataclass
class TerminalResponse:
    status: str
    answer: str
    scope: str
    gaps: list[str] = field(default_factory=list)
    hypotheses: list[str] = field(default_factory=list)
    needed: list[str] = field(default_factory=list)
    advice: list[str] = field(default_factory=list)
    follow_up: str | None = None
    evidence: list[EvidenceItem] = field(default_factory=list)
    rows: list[ResultRow] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        if self.status not in VALID_STATUSES:
            raise ValueError(f"Invalid status: {self.status!r}")
        return {
            "status": self.status,
            "answer": str(self.answer),
            "scope": str(self.scope),
            "gaps": [str(x) for x in self.gaps],
            "hypotheses": [str(x) for x in self.hypotheses],
            "needed": [str(x) for x in self.needed],
            "advice": [str(x) for x in self.advice],
            "follow_up": (str(self.follow_up) if self.follow_up is not None and str(self.follow_up).strip() else None),
            "evidence": [e.to_dict() for e in self.evidence],
            "rows": [r.to_dict() for r in self.rows],
        }


def make_denied_response(
    answer: str,
    scope: str,
    *,
    advice: list[str] | None = None,
    follow_up: str | None = None,
) -> dict[str, Any]:
    return TerminalResponse(
        status="denied",
        answer=answer,
        scope=scope,
        gaps=[],
        hypotheses=[],
        needed=[],
        advice=advice or ["请使用具备相应数据权限的角色重试，或缩小查询范围至当前角色授权口径。"],
        follow_up=follow_up,
        evidence=[],
        rows=[],
    ).to_dict()


def make_error_response(answer: str, scope: str = "请求校验失败") -> dict[str, Any]:
    return TerminalResponse(
        status="error",
        answer=answer,
        scope=scope,
        gaps=[],
        hypotheses=[],
        needed=[],
        advice=["请检查请求字段 query、thread_id 及身份请求头后重试。"],
        follow_up=None,
        evidence=[],
        rows=[],
    ).to_dict()
