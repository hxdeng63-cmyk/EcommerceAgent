"""C09 non-destructive V2 surface presentation wrapper.

Resolves the two known V1 byte-pinned display limitations WITHOUT modifying any
immutable V1 MC-07F or C07 source-pinned files:
  1. ``/api/unified/metrics`` top-level ``local_default_metric_coverage`` showing ``"8/20"``
     even when nested ``default_bundle`` is verified active at 20/20.
  2. M18 (``payment_type_share``) summary rendering ``ratio`` unit and ``"品类"`` label
     for monetary numerator/denominator amounts instead of ``BRL`` and ``"支付方式"``,
     while keeping the underlying fact-guard surface binding (``unit == "ratio"``) untouched.
"""

from __future__ import annotations

import copy
import re
from typing import Any


def project_metrics_status_v2(
    base_status: dict[str, Any],
    default_bundle: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a non-destructive V2 projection of ``/api/unified/metrics``.

    Never mutates ``base_status`` or ``default_bundle``. Only upgrades top-level
    coverage from ``"8/20"`` to ``"20/20"`` when the nested ``default_bundle`` proves
    all four live activation invariants:
      - ``default_active_for_new_conversations is True``
      - ``default_tuple_ok is True``
      - ``readonly_ready is True``
      - ``default_activation_root_approved is True``
    """
    out = copy.deepcopy(base_status)
    bundle = copy.deepcopy(default_bundle) if default_bundle is not None else copy.deepcopy(out.get("default_bundle"))
    if bundle is not None:
        out["default_bundle"] = bundle

    legacy_cov = str(out.get("local_default_metric_coverage") or "8/20")
    out["surface_version"] = "v2"
    out["legacy_top_level_coverage"] = legacy_cov

    active_20 = (
        isinstance(bundle, dict)
        and bundle.get("default_active_for_new_conversations") is True
        and bundle.get("default_tuple_ok") is True
        and bundle.get("readonly_ready") is True
        and bundle.get("default_activation_root_approved") is True
        and str(bundle.get("local_default_metric_coverage") or "").startswith("20/20")
        and bundle.get("error_code") != "DEFAULT_POLICY_UNAVAILABLE"
    )
    if active_20:
        out["default_activated"] = True
        out["default_chat20_implemented"] = True
        out["local_default_metric_coverage"] = "20/20"
        out["coverage_projection_source"] = "default_bundle_verified_active"
    else:
        out["default_activated"] = False
        out["default_chat20_implemented"] = False
        out["local_default_metric_coverage"] = legacy_cov
        out["coverage_projection_source"] = "legacy_fallback_not_root_active"
    return out


_CATEGORY_LABEL_RE = re.compile(r"品类")
_AMOUNT_RATIO_RE = re.compile(
    r"(分子金额|分母金额|支付金额|总金额)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*ratio\b", re.IGNORECASE
)


def format_metric_summary_v2(surface: dict[str, Any], raw_summary: str) -> dict[str, Any]:
    """Produce a V2 display summary while leaving the signed ``surface`` untouched.

    For M18 (``payment_type_share``), replaces the legacy ``"品类"`` dimension label
    with ``"支付方式"`` and labels monetary numerator/denominator amounts with ``BRL``,
    keeping ratio share values distinct and never mutating ``surface["unit"]`` so
    ``unified_metric_fact_guard.py`` remains 100% satisfied.
    """
    metric_code = str(surface.get("metric_code") or "").upper()
    if metric_code != "M18":
        return {
            "surface_version": "v2",
            "metric_code": metric_code,
            "fact_guard_unit": surface.get("unit"),
            "display_dimension_label": None,
            "display_amount_unit": None,
            "display_summary": raw_summary,
            "rewritten": False,
        }

    formatted = _CATEGORY_LABEL_RE.sub("支付方式", raw_summary)
    formatted = _AMOUNT_RATIO_RE.sub(r"\1 \2 BRL", formatted)
    return {
        "surface_version": "v2",
        "metric_code": "M18",
        "fact_guard_unit": surface.get("unit"),
        "display_dimension_label": "支付方式",
        "display_amount_unit": "BRL",
        "display_share_unit": "ratio",
        "display_summary": formatted,
        "rewritten": formatted != raw_summary,
    }
