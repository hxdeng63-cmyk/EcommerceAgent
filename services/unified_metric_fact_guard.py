# -*- coding: utf-8 -*-
"""MC-07D 专用事实校验器（所有权：services/unified_metric_fact_guard.py；新文件，不改/不猴补旧 unified_fact_guard）。

- verify_fact_dispatch(ref)：按 source_field 命名空间分流的**纯函数接缝**（供后续 managed 旧 guard 显式小分支
  委托）：`metric_surface_v1.` → 本校验器；其余（含 stats.cohort.* / M13 旧来源域）→ 旧 verify_fact 原样委托，
  已知旧来源不可能绕开既有校验。本批不改旧 guard 全局、不声明默认 compose_response 已接上。
- verify_metric_fact(ref)：task_id/report SHA（旧 load_report）→ surface 版本/链 → 候选 DV+registry+来源合同
  （按 MC-07C adoption source_sha256_map 与 registry20 ROOT_ADOPTED 常量比对，实际字节漂移即拒绝）→ metric code+id
  → component↔字段精确绑定 → 精确 locator（逐行下标，禁止"首行"语义）→ 行身份（category/payment_type/theme）
  → 单位 → 时期 → 合法 filters/group/params → NULL 不伪造 0 → display（raw/dp4；pct 拒绝）→ provenance 守恒。
- 新数值域不接受任意路径/无限扩 filter/跨会话报告：report_path 须为真实文件、filters 键封闭、task_id 全链一致。
"""
from __future__ import annotations

import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_metric_bridge as bridge  # noqa: E402
from services.commerce_metric_expansion import registry20 as R20  # noqa: E402
from unified_fact_guard import FactRef, VerifyResult, load_report, verify_fact  # noqa: E402 — 旧类/旧校验只读复用
from unified_metric_projection import (METRIC_CHAIN, METRIC_SURFACE_NS,  # noqa: E402
                                       effective_filters, row_identity, row_period)

METRIC_SURFACE_VERSION = "metric_surface_v1"
_ROW_LOC_RE = re.compile(r"^rows\[(\d+)\]\.([a-z_]+)$")
_COV_LOC_RE = re.compile(r"^coverage\.([a-z_]+)$")
# component → 允许字段（行块 / coverage 块）
COMPONENT_FIELDS = {"": {"rows": {"value", "ratio"}, "coverage": {"coverage"}},  # ratio=M19 theme_share 行完整指标（后端原字段）
                    "numerator": {"rows": {"numerator", "numerator_amount"}, "coverage": {"labelled"}},
                    "denominator": {"rows": {"denominator", "denominator_amount"}, "coverage": {"eligible"}}}
FILTER_FIXED_KEYS = {"group", "window"}


def is_metric_source_field(ref: FactRef) -> bool:
    return str(getattr(ref, "source_field", "") or "").startswith(METRIC_SURFACE_NS)


def _fail(code: str, detail: str, checks: list, located=None, unit=None) -> VerifyResult:
    return VerifyResult(False, code, str(detail)[:220], located_value=located, located_unit=unit, checks=checks)


def _live_identity() -> dict:
    """实际字节绑定（漂移即 MetricBridgeRefused）+ 注册表（adoption 绑定）。零 DB。"""
    binding = bridge.verify_live_binding()
    reg = R20.load_registry20()
    return {"binding": binding, "reg": reg}


def _decimal(v) -> Decimal | None:
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def _value_ok(located, declared: str, display: str) -> bool:
    if located is None:
        return declared == "null"              # NULL 只能声明为 null；伪造 0/任何数即拒
    if declared == "null":
        return False
    if display == "pct":
        return False                           # 比值不是百分数；×100 形态一律拒绝
    loc_d, dec_d = _decimal(located), _decimal(declared)
    if loc_d is None or dec_d is None:
        return str(located) == str(declared)   # 非数值：字符串精确相等
    if loc_d == dec_d:
        return True
    if display == "dp4":
        try:
            return loc_d.quantize(Decimal("0.0001")) == dec_d
        except InvalidOperation:
            return False
    return False


def verify_metric_fact(ref: FactRef, *, check_live: bool = True) -> VerifyResult:
    checks: list[dict] = []
    # 1) 真实磁盘报告：SHA + task_id（旧 load_report 同源）
    try:
        rep = load_report(ref.report_path, expect_task_id=ref.child_task_id, expect_sha=ref.report_sha)
    except FileNotFoundError as e:
        return _fail("WRONG_CHILD_TASK_ID", e, checks)
    except ValueError as e:
        return _fail("REPORT_SHA_MISMATCH" if "REPORT_SHA" in str(e) else "TASK_ID_MISMATCH", e, checks)
    checks.append({"check": "report_sha_and_task_id", "ok": True})
    # 2) 来源域/声明类型
    if not ref.source_field.startswith(METRIC_SURFACE_NS):
        return _fail("NOT_METRIC_SOURCE_FIELD", ref.source_field, checks)
    if ref.claim_type != "data_fact":
        return _fail("CLAIM_TYPE_NOT_ALLOWED", f"{ref.claim_type}（新数值域仅 data_fact）", checks)
    surface = rep.get("metric_surface") or {}
    if surface.get("version") != METRIC_SURFACE_VERSION or rep.get("chain") != METRIC_CHAIN:
        return _fail("SURFACE_IDENTITY_INVALID", f"chain={rep.get('chain')} version={surface.get('version')}", checks)
    if str(surface.get("task_id")) != str(ref.child_task_id) or str(rep.get("task_id")) != str(ref.child_task_id):
        return _fail("TASK_ID_MISMATCH", "surface.task_id/rep.task_id != factref.child_task_id", checks)
    checks.append({"check": "surface_version_chain_task", "ok": True})
    # 3) 候选 DV + registry + 来源合同（实际字节 vs root 常量）
    try:
        live = _live_identity() if check_live else {"binding": None, "reg": R20.load_registry20()}
    except bridge.MetricBridgeRefused as e:
        return _fail("BINDING_DRIFT", e.detail, checks)
    except R20.Registry20Error as e:
        return _fail("BINDING_DRIFT", f"registry:{e.code}:{e.detail}", checks)
    reg = live["reg"]
    root = R20.ROOT_ADOPTED
    if surface.get("parent") != root["parent_514"]:
        return _fail("PARENT_IDENTITY_MISMATCH", f"DV/manifest: {str(surface.get('parent'))[:120]}", checks)
    if (surface.get("registry") or {}).get("sha256") != bridge.ADOPTION_SOURCE_SHA256_MAP["config/metrics/commerce_metric_registry20_v1.json"] \
            or surface["registry"]["sha256"] != reg["_registry_sha256"]:
        return _fail("REGISTRY_SHA_MISMATCH", str((surface.get("registry") or {}).get("sha256"))[:80], checks)
    got_backends = (surface.get("registry") or {}).get("backends") or {}
    live_backends = reg["_verified"]["backends"]
    for name, pin in root["backends"].items():
        want = pin["sha256"]
        if (got_backends.get(name) or {}).get("sha256") != want or (live_backends.get(name) or {}).get("sha256") != want:
            return _fail("BACKEND_SOURCE_MISMATCH", f"{name}: surface={str((got_backends.get(name) or {}).get('sha256'))[:16]} live={str((live_backends.get(name) or {}).get('sha256'))[:16]}", checks)
    want_catalog = root["backends"]["engine_v4"].get("catalog_sha256")
    if want_catalog and ((got_backends.get("catalog") or {}).get("sha256") != want_catalog
                         or (live_backends.get("catalog") or {}).get("sha256") != want_catalog):
        return _fail("BACKEND_SOURCE_MISMATCH", "catalog", checks)
    if surface.get("metric_code") == "M19" and (surface.get("fact_binding") or {}).get("sha256") != root["fact_binding"]["sha256"]:
        return _fail("M19_BINDING_MISMATCH", str(surface.get("fact_binding"))[:120], checks)
    if live["binding"] is not None and (surface.get("binding_surface") != live["binding"]["surface"]
                                        or surface.get("parent") != live["binding"]["parent"]):
        return _fail("BINDING_DRIFT", "surface binding != live binding", checks)
    checks.append({"check": "parent_registry_backends_adoption", "ok": True, "dv": surface["parent"]["data_version"][:16]})
    # 4) metric code+id
    entry = next((m for m in reg["metrics"] if m["code"] == surface.get("metric_code")), None)
    if entry is None or entry["metric_id"] != surface.get("metric_id") or ref.metric_id != surface.get("metric_id"):
        return _fail("METRIC_IDENTITY_MISMATCH", f"ref={ref.metric_id} surface={surface.get('metric_code')}/{surface.get('metric_id')}", checks)
    if ref.unit != surface.get("unit") or entry["unit"] != surface.get("unit"):
        return _fail("UNIT_MISMATCH", f"ref={ref.unit} surface={surface.get('unit')} registry={entry['unit']}", checks)
    checks.append({"check": "metric_code_id_unit", "ok": True})
    # 5) component ↔ 精确 locator
    loc = ref.source_field[len(METRIC_SURFACE_NS):]
    m_row, m_cov = _ROW_LOC_RE.fullmatch(loc), _COV_LOC_RE.fullmatch(loc)
    located = None
    if m_row:
        i, field = int(m_row.group(1)), m_row.group(2)
        if field not in COMPONENT_FIELDS.get(ref.component, set())["rows"]:
            return _fail("COMPONENT_FIELD_MISMATCH", f"component={ref.component!r} field={field}", checks)
        rows = surface.get("rows") or []
        if i >= len(rows):
            return _fail("LOCATOR_INDEX_MISSING", loc, checks)
        located = rows[i].get(field)
        period, category = row_period(rows[i], surface), row_identity(rows[i])
    elif m_cov:
        field = m_cov.group(1)
        if field not in COMPONENT_FIELDS.get(ref.component, set())["coverage"]:
            return _fail("COMPONENT_FIELD_MISMATCH", f"component={ref.component!r} field={field}", checks)
        cov = surface.get("coverage")
        if not isinstance(cov, dict) or field not in cov:
            return _fail("LOCATOR_MISSING", loc, checks)
        located, period, category = cov[field], row_period(cov, surface), ""
    elif loc.startswith("rows.") or loc == "rows":
        return _fail("LOCATOR_ROW_INDEX_REQUIRED", loc, checks)
    else:
        return _fail("BAD_LOCATOR", loc, checks)
    checks.append({"check": "locator_component", "ok": True, "locator": ref.source_field})
    # 6) 行身份（M11 category / M18 payment_type / M19 theme）
    if (ref.category or "") != category:
        return _fail("CATEGORY_MISMATCH" if category else "CATEGORY_NOT_ALLOWED", f"ref={ref.category!r} row={category!r}", checks, located=str(located))
    # 7) 时期
    if ref.period != period:
        return _fail("PERIOD_MISMATCH", f"ref={ref.period} row={period}", checks, located=str(located))
    # 8) 合法 filters（键封闭；值精确）
    eff = effective_filters(surface)
    allowed = FILTER_FIXED_KEYS | set(surface.get("params") or {})
    bad_keys = sorted(set(ref.filters or {}) - allowed)
    if bad_keys:
        return _fail("FILTER_NOT_ALLOWED", f"{bad_keys}; allowed={sorted(allowed)}", checks)
    for k, v in (ref.filters or {}).items():
        if eff.get(k) != v:
            return _fail("FILTER_MISMATCH", f"{k}: ref={v!r} surface={eff.get(k)!r}", checks)
    checks.append({"check": "period_filters", "ok": True})
    # 9) 值：NULL 不伪造；display 策略
    if not _value_ok(located, ref.value, ref.display):
        if located is None and ref.value != "null":
            code = "NULL_AS_VALUE"               # NULL 伪造为 0/任何数
        elif located is not None and ref.value == "null":
            code = "NULL_DECLARED_FOR_VALUE"     # 真实数值被声明为 null
        else:
            code = "VALUE_TAMPERED" if ref.display != "pct" else "DISPLAY_NOT_ALLOWED"
        return _fail(code, f"declared={ref.value!r} located={located!r} display={ref.display}", checks, located=display(located))
    checks.append({"check": "value_exact", "ok": True})
    # 10) provenance 守恒（报告级）
    raw = (surface.get("raw_query20_envelope") or {})
    if surface.get("rows") != (raw.get("raw_backend_result") or {}).get("rows") \
            or surface.get("sql_sha256") != ((raw.get("raw_backend_result") or {}).get("provenance") or {}).get("sql_sha256") \
            or surface.get("row_count") != len(surface.get("rows") or []):
        return _fail("PROVENANCE_NOT_CONSERVED", "surface rows/sql != raw backend rows/sql", checks)
    checks.append({"check": "provenance_conservation", "ok": True})
    # 10b) MC-07E/revision2 N1：M19 coverage 块守恒——surface.coverage 必须等于独立证词
    #     raw_query20_envelope.summary.backend_coverage（真实后端另报）；labelled/eligible 为非负整数（bool 拒）；
    #     labelled<=eligible；coverage 按已定精度与 count 守恒（eligible>0 时 coverage==labelled/eligible 的原精度；
    #     eligible==0 时 coverage 必须为 NULL（契约），不得伪造 0）；错误数字/换型/缺键/额外假描述/字段重标均拒。
    #     仅 coverage 块事实；rows/其它指标/source/provenance/版本守卫不放宽；多标签占比（可>1）语义不受影响。
    if m_cov:
        bcov = ((raw.get("summary") or {}).get("backend_coverage"))
        if not isinstance(bcov, dict):
            return _fail("COVERAGE_WITNESS_MISSING", "raw_query20_envelope.summary.backend_coverage 缺失", checks)
        if cov != bcov:
            return _fail("COVERAGE_NOT_CONSERVED", f"surface.coverage={json.dumps(cov, ensure_ascii=False)[:120]} != backend_coverage={json.dumps(bcov, ensure_ascii=False)[:120]}", checks)
        lab, eli, cov_r = bcov.get("labelled"), bcov.get("eligible"), bcov.get("coverage")
        for name, v in (("labelled", lab), ("eligible", eli)):
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                return _fail("COVERAGE_COUNT_INVALID", f"{name}={v!r} 须为非负整数（bool 拒）", checks)
        if lab > eli:
            return _fail("COVERAGE_COUNT_INCONSISTENT", f"labelled {lab} > eligible {eli}", checks)
        if eli == 0:
            if cov_r is not None:
                return _fail("COVERAGE_RATIO_INCONSISTENT", f"eligible==0 须 coverage NULL（契约），得 {cov_r!r}", checks)
        else:
            if isinstance(cov_r, bool) or not isinstance(cov_r, (int, float)):
                return _fail("COVERAGE_RATIO_INVALID", f"coverage={cov_r!r} 须为数值", checks)
            try:
                from decimal import Decimal as _D
                if abs(_D(str(cov_r)) - _D(lab) / _D(eli)) > _D("1e-12"):
                    return _fail("COVERAGE_RATIO_INCONSISTENT", f"coverage {cov_r!r} != labelled/eligible {lab}/{eli}", checks)
            except (InvalidOperation, ValueError):
                return _fail("COVERAGE_RATIO_INVALID", f"coverage={cov_r!r}", checks)
        checks.append({"check": "coverage_conservation", "ok": True, "labelled": lab, "eligible": eli})
    return VerifyResult(True, "OK", "metric_surface_v1 fact verified", located_value=display(located),
                        located_unit=surface.get("unit"), checks=checks)


def display(v) -> str:
    return "null" if v is None else (repr(v) if isinstance(v, float) else str(v))


def verify_fact_dispatch(ref: FactRef, *, check_live: bool = True) -> VerifyResult:
    """纯函数接缝：新命名空间 → 专用校验；其余 → 旧 verify_fact 原样（不绕开既有校验）。"""
    if is_metric_source_field(ref):
        return verify_metric_fact(ref, check_live=check_live)
    return verify_fact(ref)


def verify_metric_report(report_path: str | Path, *, expect_task_id: str = "", check_live: bool = True) -> dict:
    """投影 + 逐事实校验摘要（真实报告正向用）。"""
    from unified_metric_projection import project_metric_facts  # noqa: WPS433 — 避免循环导入
    proj = project_metric_facts(report_path, expect_task_id=expect_task_id)
    results = [verify_metric_fact(f, check_live=check_live) for f in proj["fact_objects"]]
    return {"report_sha": proj["report_sha"], "task_id": proj["task_id"], "report_id": proj["report_id"],
            "facts": len(results), "ok": sum(1 for r in results if r.ok),
            "failed": [{"locator": f.source_field, "code": r.code, "detail": r.detail}
                       for f, r in zip(proj["fact_objects"], results) if not r.ok]}
