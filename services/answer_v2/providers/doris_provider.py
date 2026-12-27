"""Layer 1: Real Apache Doris Warehouse Adapter (Decision D3).

Strictly reuses the signed V1 20-metric chain (zero modification to locked/MC-07C files):
- The signed entry's readonly profile, plan pin and factory (no .env fallback)
- `services.commerce_metric_bridge.execute_metric_plan()` / `binding_snapshot()` / `require_binding_same()`
- `services.commerce_metric_expansion.query20` & `registry20`

3-Stage RBAC Defense:
1. Pre-query gate: BEFORE acquiring any DB connection or invoking binding/query20:
   - `ops`: ONLY `M11` AND ONLY `principal.allowed_categories`. M01-M10/M12-M20 or
     unauthorized category -> immediate `denied` with ZERO DB calls!
   - `manager`: M01-M10/M12-M20 only. `M11` or category drilldown -> immediate `denied`
     with ZERO DB calls!
   - `analyst`: Full M01-M20.
2. Parameter pushdown: `ops` on `M11` ALWAYS queries per-category with `params={"category": cat}`,
   NEVER pulls all categories to filter in memory!
3. Post-query column stripping + drift verification:
   - Calls `require_binding_same(snap_before, snap_after)` to detect live drift.
   - For `ops` on `M11`, STRIPS `month_total`, `share`, `denominator`, `value`, `numerator`
     from every row and evidence item, keeping ONLY `ym`, `category`, `amount`, `translated_flag`
     with unit `BRL (category_amount_only)` — completely sealing the `amount / share` side channel!
4. Null conventions: strictly follows `commerce_metric_registry20_v1.json` `null_conventions`;
   NEVER fills None with 0; detects out-of-Olist-window queries (`2016-09`..`2018-08`).
"""

from __future__ import annotations

import datetime as _dt
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from importlib import import_module
from typing import Any, Protocol

from services.answer_v2.auth import Principal
from services.answer_v2.execution import call_if_active, current_abort
from services.answer_v2.models import EvidenceItem
from services.answer_v2.permissions import authorize_real_metric_access

# Known Olist dataset effective date bounds (exclusive upper bound 2018-11-01 to cover review dates;
# core delivered orders are 2016-09 .. 2018-08)
OLIST_MIN_DATE = _dt.date(2016, 9, 1)
OLIST_MAX_ORDER_DATE = _dt.date(2018, 9, 1)
OLIST_MAX_REVIEW_DATE = _dt.date(2018, 11, 1)

OPS_M11_STRIPPED_COLUMNS: frozenset[str] = frozenset(
    {"month_total", "share", "denominator", "value", "numerator", "result_index"}
)


class _NativeHandle:
    """Intercept the driver's final dispatch, including connection setup SQL."""

    def __init__(self, native: Any) -> None:
        object.__setattr__(self, "_native", native)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(self._native, name, value)

    def __getattr__(self, name: str) -> Any:
        value = getattr(self._native, name)
        if callable(value) and name not in ("close", "free_result"):
            return partial(call_if_active, value)
        return value


def _connect_driver(**kwargs: Any) -> Any:
    # The signed factory revalidates the profile before each connection.
    # This second gate is *after* validation, just before driver dispatch.
    import mysql.connector
    from mysql.connector import pooling

    connector = mysql.connector.connect
    if current_abort.get() is None:
        return connector(**kwargs)
    if connector is pooling.connect:
        # The signed profile supplies plain unpooled kwargs. Use the same C
        # driver as pooling.connect, intercepting the handle at construction,
        # before _open_connection can call its native connect method.
        from mysql.connector.connection_cext import CMySQLConnection

        class RequestConnection(CMySQLConnection):
            def __setattr__(self, name: str, value: Any) -> None:
                if name == "_cmysql" and value is not None:
                    value = _NativeHandle(value)
                super().__setattr__(name, value)

        connector = RequestConnection
    conn = call_if_active(connector, **kwargs)
    # Cursor.execute still has to encode/bind the statement before cmd_query.
    # This is a private, freshly connected instance, never a pooled connection.
    native = getattr(conn, "_cmysql", None)
    if native is not None and not isinstance(native, _NativeHandle):
        conn._cmysql = _NativeHandle(native)
    conn.cmd_query = partial(call_if_active, conn.cmd_query)
    return conn


class _GuardedDB:
    """Request-bound DB-API connection/cursor. Cleanup remains unconditional."""

    def __init__(self, resource: Any, dispatch: Callable[..., Any]) -> None:
        self._resource = resource
        self._dispatch = dispatch

    def cursor(self, *args: Any, **kwargs: Any) -> _GuardedDB:
        cursor = self._dispatch(self._resource.cursor, *args, **kwargs)
        return _GuardedDB(cursor, self._dispatch)

    def __getattr__(self, name: str) -> Any:
        value = getattr(self._resource, name)
        if callable(value) and name != "close":
            return partial(self._dispatch, value)
        return value


def _request_factory(factory: Callable[[], Any]) -> Callable[[], Any]:
    # Bind the request even if an injected plan passes the factory to another
    # thread. Never cache a request's revocation state on the shared adapter.
    abort = current_abort.get()
    if abort is None:
        return factory

    def dispatch(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        token = current_abort.set(abort)
        try:
            return call_if_active(fn, *args, **kwargs)
        finally:
            current_abort.reset(token)

    def connect() -> _GuardedDB:
        return _GuardedDB(dispatch(factory), dispatch)

    return connect


def _utc_iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _mask_safe_error(exc: Exception) -> str:
    """Return a concise, credential-free error summary."""
    code = getattr(exc, "code", None)
    if code in ("query20:m19_query:ready_missing", "m19_query:ready_missing"):
        return "m19_query:ready_missing"
    if code:
        return f"{type(exc).__name__}({code})"
    return type(exc).__name__


@dataclass(frozen=True)
class MetricQueryRequest:
    metric_code: str
    start: str
    end: str
    grouping: str | None = None
    params: dict[str, str] = field(default_factory=dict)
    requested_categories: tuple[str, ...] = ()


@dataclass(frozen=True)
class WarehouseQueryResult:
    ok: bool
    metric_code: str
    metric_id: str
    metric_name: str
    unit: str
    grain: str
    window: dict[str, Any]
    rows: list[dict[str, Any]]
    null_gaps: list[str]
    evidence: list[EvidenceItem]
    denied: bool = False
    denied_reason: str | None = None
    refused_code: str | None = None
    out_of_window: bool = False
    binding_meta: dict[str, Any] = field(default_factory=dict)


class WarehouseProvider(Protocol):
    def query_metric(
        self,
        principal: Principal,
        req: MetricQueryRequest,
    ) -> WarehouseQueryResult: ...


class RealDorisWarehouseAdapter:
    """Production read-only Doris adapter wrapping signed MC-07C/07E 20-metric chain."""

    def __init__(
        self,
        *,
        connection_factory: Callable[[], Any] | None = None,
        execute_plan_fn: Callable[..., dict[str, Any]] | None = None,
        binding_snapshot_fn: Callable[[], dict[str, Any]] | None = None,
        require_same_fn: Callable[[dict[str, Any], dict[str, Any]], None] | None = None,
        registry_loader: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self._connection_factory = connection_factory
        self._execute_plan_fn = execute_plan_fn
        self._binding_snapshot_fn = binding_snapshot_fn
        self._require_same_fn = require_same_fn
        self._registry_loader = registry_loader
        self._cached_ro_factory: Callable[[], Any] | None = None

    def _get_registry(self) -> dict[str, Any]:
        if self._registry_loader is not None:
            return self._registry_loader()
        from services.commerce_metric_expansion import registry20 as R20

        return R20.load_registry20()

    def _get_entry(self, metric_code: str) -> dict[str, Any] | None:
        reg = self._get_registry()
        code_up = str(metric_code or "").upper()
        for item in reg.get("metrics") or []:
            if item.get("code") == code_up or item.get("metric_id") == metric_code:
                return item
        return None

    def _get_connection_factory(self) -> Callable[[], Any]:
        if self._connection_factory is not None:
            return self._connection_factory
        if self._cached_ro_factory is None:
            from services import commerce_metric_entry as entry

            # Load the same module as entry.readonly_factory after the entry
            # has initialized the services search path.
            readonly = import_module("commerce_runtime_readonly")
            self._cached_ro_factory = readonly.make_connection_factory(
                repo=entry.REPO, expected_plan_sha256=entry.PLAN_SHA256, connect=_connect_driver
            )
        return self._cached_ro_factory

    def probe_readonly_identity(self) -> dict[str, Any]:
        """Read-only startup probe: return the actual Doris ``CURRENT_USER()``.

        This is deliberately separate from ``is_ready``-style local checks so the
        shadow health surface cannot present a fixed account string as a remote
        verification.  No query data is returned or persisted.
        """
        conn = None
        cur = None
        try:
            conn = self._get_connection_factory()()
            cur = conn.cursor()
            cur.execute("SELECT CURRENT_USER()")
            row = cur.fetchone()
            current_user = str(row[0]) if row else ""
            return {
                "ok": bool(current_user),
                "current_user": current_user,
                "error_code": None,
            }
        except Exception as exc:  # noqa: BLE001 — masked, no credential output
            return {"ok": False, "current_user": None, "error_code": _mask_safe_error(exc)}
        finally:
            try:
                if cur is not None:
                    cur.close()
            except Exception:  # noqa: BLE001
                pass
            try:
                if conn is not None:
                    conn.close()
            except Exception:  # noqa: BLE001
                pass

    def _run_bridge_plan(self, plan: dict[str, Any], factory: Callable[[], Any]) -> dict[str, Any]:
        factory = _request_factory(factory)
        if self._execute_plan_fn is not None:
            return call_if_active(self._execute_plan_fn, plan, connection_factory=factory)
        from services.commerce_metric_bridge import execute_metric_plan

        return call_if_active(execute_metric_plan, plan, connection_factory=factory)

    def _snapshot(self) -> dict[str, Any]:
        if self._binding_snapshot_fn is not None:
            return self._binding_snapshot_fn()
        from services.commerce_metric_bridge import binding_snapshot

        return binding_snapshot()

    def _require_same(self, before: dict[str, Any], after: dict[str, Any]) -> None:
        if self._require_same_fn is not None:
            self._require_same_fn(before, after)
            return
        from services.commerce_metric_bridge import require_binding_same

        require_binding_same(before, after)

    @staticmethod
    def _is_completely_outside_olist_window(start: str, end: str, time_attr: str) -> bool:
        try:
            s = _dt.date.fromisoformat(start)
            e = _dt.date.fromisoformat(end)
        except ValueError:
            return False
        upper = OLIST_MAX_REVIEW_DATE if time_attr == "review_creation_date" else OLIST_MAX_ORDER_DATE
        return (e <= OLIST_MIN_DATE) or (s >= upper)

    @staticmethod
    def _strip_ops_m11_row(raw_row: dict[str, Any], expected_category: str) -> dict[str, Any]:
        """Strictly project ONLY non-side-channel columns for ops on M11."""
        return {
            "ym": raw_row.get("ym"),
            "category": str(raw_row.get("category") or expected_category),
            "amount": raw_row.get("amount"),
            "translated_flag": raw_row.get("translated_flag"),
        }

    def query_metric(
        self,
        principal: Principal,
        req: MetricQueryRequest,
    ) -> WarehouseQueryResult:
        code = str(req.metric_code or "").upper()

        # ---- Stage 1: Pre-Query RBAC Gate (ZERO DB/bridge/registry connection if denied!) ----
        req_cats = list(req.requested_categories)
        if req.params.get("category") and req.params["category"] not in req_cats:
            req_cats.append(str(req.params["category"]))

        allowed, reason = authorize_real_metric_access(principal, code, req_cats)
        if not allowed:
            return WarehouseQueryResult(
                ok=False,
                metric_code=code,
                metric_id="",
                metric_name="",
                unit="",
                grain=req.grouping or "",
                window={"start": req.start, "end": req.end},
                rows=[],
                null_gaps=[],
                evidence=[],
                denied=True,
                denied_reason=reason,
                refused_code="RBAC_DENIED",
            )

        if code == "M11" and principal.role == "ops" and not req_cats:
            return WarehouseQueryResult(
                ok=False,
                metric_code=code,
                metric_id="",
                metric_name="",
                unit="BRL (category_amount_only)",
                grain=req.grouping or "month",
                window={"start": req.start, "end": req.end},
                rows=[],
                null_gaps=[],
                evidence=[],
                denied=True,
                denied_reason="权限不足：ops 查询 M11 必须明确指定授权品类，未自动扩大到全部白名单。",
                refused_code="RBAC_DENIED",
            )

        entry = self._get_entry(code)
        if entry is None:
            return WarehouseQueryResult(
                ok=False,
                metric_code=code,
                metric_id="",
                metric_name="",
                unit="",
                grain=req.grouping or "",
                window={"start": req.start, "end": req.end},
                rows=[],
                null_gaps=[f"指标 {code} 不在已签 20 指标注册表中。"],
                evidence=[],
                refused_code="UNKNOWN_METRIC",
            )

        metric_id = str(entry["metric_id"])
        metric_name = str(entry["name"])
        unit = "BRL" if code in ("M10", "M11") else str(entry["unit"])
        time_attr = str(entry.get("time_attribution") or "order_purchase_timestamp")
        grain = req.grouping or str(entry["default_group"])
        if grain not in entry["groups_allowed"]:
            grain = str(entry["default_group"])

        # Pre-check Olist data window BEFORE misreporting empty-window 0 counts as real sales
        if self._is_completely_outside_olist_window(req.start, req.end, time_attr):
            return WarehouseQueryResult(
                ok=True,
                metric_code=code,
                metric_id=metric_id,
                metric_name=metric_name,
                unit="BRL (category_amount_only)" if (principal.role == "ops" and code == "M11") else unit,
                grain=grain,
                window={"start": req.start, "end": req.end},
                rows=[],
                null_gaps=[
                    f"请求时间窗 [{req.start}, {req.end}) 完全超出当前 Olist 数仓有效覆盖区间（2016-09 至 2018-08），"
                    "按口径不补零、不将库外年份视为成交额为 0。"
                ],
                evidence=[],
                out_of_window=True,
            )

        # ---- Stage 2: Execute via signed bridge + readonly_factory with parameter pushdown ----
        try:
            snap_before = self._snapshot()
            factory = self._get_connection_factory()
        except Exception as exc:  # noqa: BLE001 — fail-closed masked error
            return WarehouseQueryResult(
                ok=False,
                metric_code=code,
                metric_id=metric_id,
                metric_name=metric_name,
                unit=unit,
                grain=grain,
                window={"start": req.start, "end": req.end},
                rows=[],
                null_gaps=[f"数仓只读连接或绑定校验失败（fail-closed）：{_mask_safe_error(exc)}"],
                evidence=[],
                refused_code=_mask_safe_error(exc),
            )

        all_rows: list[dict[str, Any]] = []
        null_gaps: list[str] = []
        evidence: list[EvidenceItem] = []
        retrieved_at = _utc_iso_now()
        data_ver = str((snap_before.get("parent") or {}).get("data_version") or "")[:12]
        manifest_sha = str((snap_before.get("parent") or {}).get("manifest_sha256") or "")[:12]
        reg_sha = str(snap_before.get("registry_sha256") or "")

        # M11 category filters must be pushed down one category at a time.  This
        # applies to ops (with column stripping) and analyst (without stripping);
        # a missing ops category is refused instead of silently widening to all
        # authorized categories.
        if code == "M11" and principal.role in ("ops", "analyst") and req_cats:
            target_cats = list(dict.fromkeys(req_cats))
            is_ops = principal.role == "ops"
            if is_ops:
                for cat in target_cats:
                    if cat not in principal.allowed_categories:
                        return WarehouseQueryResult(
                            ok=False,
                            metric_code=code,
                            metric_id=metric_id,
                            metric_name=metric_name,
                            unit="BRL (category_amount_only)",
                            grain="month",
                            window={"start": req.start, "end": req.end},
                            rows=[],
                            null_gaps=[],
                            evidence=[],
                            denied=True,
                            denied_reason=f"权限不足：品类 {cat!r} 不在 ops 授权白名单中。",
                            refused_code="RBAC_DENIED",
                        )

            for cat in target_cats:
                plan = {
                    "chain": "metric_registry20",
                    "intent": "metric_query",
                    "metric_code": "M11",
                    "group": "month",
                    "window": {"start": req.start, "end": req.end},
                    "params": {"category": cat},
                    "registry_sha256": reg_sha or None,
                }
                try:
                    env = call_if_active(self._run_bridge_plan, plan, factory)
                except Exception as exc:  # noqa: BLE001
                    return WarehouseQueryResult(
                        ok=False,
                        metric_code=code,
                        metric_id=metric_id,
                        metric_name=metric_name,
                        unit="BRL (category_amount_only)" if is_ops else unit,
                        grain="month",
                        window={"start": req.start, "end": req.end},
                        rows=[],
                        null_gaps=[f"Doris 只读查询失败（fail-closed）：{_mask_safe_error(exc)}"],
                        evidence=[],
                        refused_code=_mask_safe_error(exc),
                    )
                raw_rows = list(env.get("rows") or [])
                if not raw_rows:
                    null_gaps.append(f"品类 {cat} 在窗口 [{req.start}, {req.end}) 内无 M11 已交付记录（空集不补零）。")
                for rr in raw_rows:
                    if str(rr.get("category") or "") != cat:
                        null_gaps.append("签约结果包含筛选范围外的记录，已丢弃。")
                        continue
                    row_out = self._strip_ops_m11_row(rr, cat) if is_ops else dict(rr)
                    all_rows.append(row_out)
                    if row_out.get("amount") is None:
                        null_gaps.append(f"品类 {cat} 在 {row_out.get('ym')} 金额为 NULL（不补零）。")

                # Build evidence for this category.  Ops evidence is strictly
                # side-channel-free; analyst evidence retains the signed fields.
                cat_rows = [r for r in all_rows if r.get("category") == cat]
                if is_ops:
                    amt_summary = (
                        ", ".join(f"{r.get('ym')}: {r.get('amount')} BRL" for r in cat_rows)
                        if cat_rows
                        else "无记录(空集)"
                    )
                    detail = (
                        f"授权品类 {cat} 已交付商品金额（BRL，已按 ops 权限仅保留品类绝对金额）: "
                        f"{amt_summary} (window=[{req.start},{req.end}), manifest={manifest_sha})"
                    )
                else:
                    amt_summary = self._summarize_rows("M11", cat_rows, unit)
                    detail = (
                        f"品类 {cat} M11 已交付商品金额（BRL，analyst 保留签约 amount/share 字段）: "
                        f"{amt_summary} (window=[{req.start},{req.end}), manifest={manifest_sha})"
                    )
                evidence.append(
                    EvidenceItem(
                        id=f"DW-CAT-{cat}-M11-{req.start}_{req.end}",
                        source=f"doris:commerce_dev514_ro:M11:dv={data_ver}",
                        detail=detail,
                        retrieved_at=retrieved_at,
                    )
                )

            try:
                snap_after = self._snapshot()
                self._require_same(snap_before, snap_after)
            except Exception as exc:  # noqa: BLE001
                return WarehouseQueryResult(
                    ok=False,
                    metric_code=code,
                    metric_id=metric_id,
                    metric_name=metric_name,
                    unit="BRL (category_amount_only)" if is_ops else unit,
                    grain="month",
                    window={"start": req.start, "end": req.end},
                    rows=[],
                    null_gaps=[f"查询后数据版本绑定校验漂移（结果已丢弃）：{_mask_safe_error(exc)}"],
                    evidence=[],
                    refused_code="BINDING_DRIFT",
                )

            return WarehouseQueryResult(
                ok=True,
                metric_code=code,
                metric_id=metric_id,
                metric_name=metric_name,
                unit="BRL (category_amount_only)" if is_ops else unit,
                grain="month",
                window={"start": req.start, "end": req.end},
                rows=all_rows,
                null_gaps=null_gaps,
                evidence=evidence,
                binding_meta={
                    "data_version": data_ver,
                    "manifest_sha256": manifest_sha,
                    "columns_stripped": is_ops,
                },
            )

        # ---- Standard path for manager (whole-site M01-M10/M12-M20) and analyst (all M01-M20) ----
        clean_params = dict(req.params or {})
        if code == "M11" and len(req_cats) == 1 and "category" not in clean_params:
            clean_params["category"] = req_cats[0]

        plan = {
            "chain": "metric_registry20",
            "intent": "metric_query",
            "metric_code": code,
            "group": grain,
            "window": {"start": req.start, "end": req.end},
            "params": clean_params,
            "registry_sha256": reg_sha or None,
        }
        try:
            env = call_if_active(self._run_bridge_plan, plan, factory)
            snap_after = self._snapshot()
            self._require_same(snap_before, snap_after)
        except Exception as exc:  # noqa: BLE001
            return WarehouseQueryResult(
                ok=False,
                metric_code=code,
                metric_id=metric_id,
                metric_name=metric_name,
                unit=unit,
                grain=grain,
                window={"start": req.start, "end": req.end},
                rows=[],
                null_gaps=[f"Doris 只读查询或绑定校验失败（fail-closed）：{_mask_safe_error(exc)}"],
                evidence=[],
                refused_code=_mask_safe_error(exc),
            )

        raw_rows = list(env.get("rows") or [])
        all_rows = [dict(r) for r in raw_rows]

        # Inspect null_conventions faithfully (NEVER fill None with 0!)
        if not all_rows:
            null_gaps.append(f"指标 {code}（{metric_name}）在窗口 [{req.start}, {req.end}) 内返回空集（不补零）。")
        else:
            for rr in all_rows:
                ym_lbl = rr.get("ym") or rr.get("month_start") or f"{req.start}~{req.end}"
                if code == "M10":
                    if rr.get("comparable") is False or rr.get("mom_pct") is None:
                        cov = rr.get("coverage_status") or "not_comparable"
                        null_gaps.append(
                            f"M10 {ym_lbl} 环比 mom_pct 为 NULL（coverage_status={cov}，按保守尾部不可比口径保留空值不强算）。"
                        )
                elif code == "M19":
                    if rr.get("ratio") is None and rr.get("coverage") is None:
                        null_gaps.append(f"M19 {ym_lbl} 分母为 0 或无有效样本，比值保留 NULL（不补零）。")
                else:
                    if "value" in rr and rr.get("value") is None:
                        null_gaps.append(
                            f"指标 {code} 在 {ym_lbl} 的值为 NULL（遵循注册表 null_conventions={entry.get('null_conventions')}，不补零）。"
                        )

        scope_prefix = (
            "DW-TOTAL"
            if code != "M11"
            else (f"DW-CAT-{clean_params['category']}" if clean_params.get("category") else "DW-ALL")
        )
        summary_str = self._summarize_rows(code, all_rows, unit)
        evidence.append(
            EvidenceItem(
                id=f"{scope_prefix}-{code}-{req.start}_{req.end}",
                source=f"doris:commerce_dev514_ro:{code}:dv={data_ver}",
                detail=(
                    f"{code} {metric_name} (grain={grain}, unit={unit}, window=[{req.start},{req.end}), "
                    f"rows={len(all_rows)}, manifest={manifest_sha}): {summary_str}"
                ),
                retrieved_at=retrieved_at,
            )
        )

        return WarehouseQueryResult(
            ok=True,
            metric_code=code,
            metric_id=metric_id,
            metric_name=metric_name,
            unit=unit,
            grain=grain,
            window={"start": req.start, "end": req.end},
            rows=all_rows,
            null_gaps=null_gaps,
            evidence=evidence,
            binding_meta={"data_version": data_ver, "manifest_sha256": manifest_sha},
        )

    @staticmethod
    def _summarize_rows(code: str, rows: list[dict[str, Any]], unit: str) -> str:
        if not rows:
            return "无记录(空集)"
        parts: list[str] = []
        for r in rows[:5]:
            if code == "M11":
                parts.append(
                    f"{r.get('ym')} {r.get('category')}: amount={r.get('amount')} BRL, share(ratio)={r.get('share')}"
                )
            elif code == "M10":
                parts.append(f"{r.get('ym')}: amount={r.get('amount')} BRL, mom_pct(ratio)={r.get('mom_pct')}")
            elif code == "M18":
                parts.append(f"{r.get('month_start') or 'window'} {r.get('payment_type')}: value={r.get('value')}")
            elif code == "M19":
                lbl = r.get("theme") or r.get("month_key") or "scalar"
                val = r.get("ratio") if "ratio" in r else r.get("coverage")
                parts.append(f"{lbl}: {val}")
            else:
                ym = r.get("ym") or r.get("month_start") or "scalar"
                parts.append(f"{ym}: {r.get('value')} {unit}")
        if len(rows) > 5:
            parts.append(f"...(共 {len(rows)} 行)")
        return "; ".join(parts)
