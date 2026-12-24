# -*- coding: utf-8 -*-
"""M6-B5（R2 候选，仅本工作目录）：analysis_surface_v1. 命名空间的专用 FactRef verifier。

与已签 unified_metric_fact_guard 同一模式：只接受 source_field 以 ``analysis_surface_v1.`` 开头的窄委托；
按 tool / rule / 父身份(DV) / 依赖见证 / SQL 指纹 / 指标值逐项核对真实磁盘 report.json；任一不符即拒绝。
不回调 verify_fact（无递归）；不读取模型文本；不触发 DB/网络（身份链来自已签 analysis_surface 纯函数 + registry20 常量）。
check_live=True（默认）时对当前 live 身份做核对（父 DV/依赖见证/规则版本/白名单/窗口）；离线回放可置 False 仅核报告内部一致性。"""
from __future__ import annotations

import hashlib
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

_HERE = Path(__file__).resolve()
for _p in (str(_HERE.parents[1]), str(_HERE.parents[1] / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis_surface as AS  # noqa: E402  已签八工具（只读复用）
from unified_fact_guard import FactRef, VerifyResult, load_report  # noqa: E402
from unified_analysis_projection import (  # noqa: E402  同一实现（filters/period/category/目录/解析）
    ANALYSIS_NS, ANALYSIS_VERSION, CATALOG, REPORTABLE, fact_category, fact_filters, fact_period, is_analysis_report, resolve, unit_of)


def is_analysis_source_field(ref) -> bool:
    return str(getattr(ref, "source_field", "") or "").startswith(ANALYSIS_NS)


def _fail(code: str, detail: str, checks: list, located=None, unit=None) -> VerifyResult:
    checks.append({"check": code, "ok": False})
    return VerifyResult(False, code, f"{code}: {str(detail)[:200]}", located_value=located, located_unit=unit, checks=checks)


def _dec(v):
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _value_ok(located, declared: str, display: str) -> bool:
    """声明值须与报告字段一致（display 仅允许 raw；null 只对 None 字段成立；数值按 Decimal 精确相等）。"""
    if display not in ("", "raw"):
        return False
    if located is None:
        return declared == "null"
    if declared == "null":
        return False
    a, b = _dec(located), _dec(declared)
    if a is not None and b is not None:
        return a == b
    return str(located) == str(declared)


def live_identity() -> dict:
    """当前 live 身份（零 DB）：父身份（_verified_parent）、依赖见证、规则版本、规则源 SHA。"""
    return {"parent": AS._verified_parent(), "dependency": AS._dependency_witnesses(),
            "rule_version": AS.RULE_VERSION, "rule_version_by_tool": dict(AS.RULE_VERSION_BY_TOOL),
            "surface_version": AS.SURFACE_VERSION, "contract": AS.CONTRACT,
            "rule_source_sha256": hashlib.sha256(Path(AS.__file__).read_bytes()).hexdigest()}


def _sql_fingerprints_ok(env: dict) -> str | None:
    sql = (env.get("provenance") or {}).get("sql") or []
    if not sql:
        return "SQL_EXECUTION_MISSING: provenance.sql 为空"
    for i, rec in enumerate(sql):
        if not isinstance(rec, dict):
            return f"SQL_FINGERPRINT_MISMATCH: provenance.sql[{i}] 非对象"
        if hashlib.sha256(str(rec.get("sql", "")).encode("utf-8")).hexdigest() != rec.get("sql_sha256"):
            return f"SQL_FINGERPRINT_MISMATCH: provenance.sql[{i}]"
    if len(env.get("sql_executed") or []) != len(sql):
        return f"SQL_EXECUTION_MISMATCH: sql_executed={len(env.get('sql_executed') or [])} provenance.sql={len(sql)}"
    return None


def verify_analysis_fact(ref, *, check_live: bool = True) -> VerifyResult:
    checks: list[dict] = []
    sf = str(getattr(ref, "source_field", "") or "")
    if not sf.startswith(ANALYSIS_NS):
        return _fail("NOT_ANALYSIS_SOURCE_FIELD", sf[:60], checks)
    if (getattr(ref, "claim_type", "data_fact") or "data_fact") != "data_fact":
        return _fail("CLAIM_TYPE_NOT_ALLOWED", str(getattr(ref, "claim_type", "")), checks)
    path = sf[len(ANALYSIS_NS):]
    # 1) 真实磁盘报告（SHA + child_task_id 双核）
    try:
        rep = load_report(getattr(ref, "report_path", ""), expect_task_id=getattr(ref, "child_task_id", ""),
                          expect_sha=getattr(ref, "report_sha", ""))
    except FileNotFoundError:
        return _fail("WRONG_CHILD_TASK_ID", str(getattr(ref, "child_task_id", ""))[:60], checks)
    except ValueError as e:
        code = "REPORT_SHA_MISMATCH" if str(e).startswith("REPORT_SHA_MISMATCH") else "TASK_ID_MISMATCH"
        return _fail(code, str(e)[:160], checks)
    checks.append({"check": "report_loaded", "ok": True})
    # 2) 报告身份：chain + analysis_surface.contract；plan↔surface 工具/参数证词一致
    if not is_analysis_report(rep):
        return _fail("SURFACE_IDENTITY_INVALID", f"chain={rep.get('chain')}", checks)
    env = rep.get("analysis_surface") or {}
    plan = rep.get("analysis_plan") or {}
    if not isinstance(plan, dict) or plan.get("tool") != env.get("tool"):
        return _fail("PLAN_TOOL_MISMATCH", f"plan={plan.get('tool') if isinstance(plan, dict) else None} surface={env.get('tool')}", checks)
    if dict(plan.get("tool_params") or {}) != dict(env.get("params") or {}):
        return _fail("PARAM_TAMPERED", "plan.tool_params != surface.params", checks)
    if env.get("status") not in REPORTABLE or env.get("refusal"):
        return _fail("TOOL_STATUS_NOT_REPORTABLE", f"status={env.get('status')} refusal={env.get('refusal')}", checks)
    checks.append({"check": "surface_identity", "ok": True})
    # 3) live 身份核对（父 DV / 依赖见证 / 规则版本 / 白名单 / 窗口语义 / SQL 指纹）
    live = live_identity() if check_live else None
    if live is not None:
        prov = env.get("provenance") or {}
        for k, lk in (("parent_db", "parent_db"), ("parent_data_version", "parent_data_version"),
                      ("parent_manifest_sha256", "parent_manifest_sha256"), ("fact_binding_sha256", "fact_binding_sha256")):
            if prov.get(k) != live["parent"].get(lk):
                return _fail("PARENT_IDENTITY_MISMATCH", f"{k}: surface={str(prov.get(k))[:24]} live={str(live['parent'].get(lk))[:24]}", checks)
        if prov.get("dependency_sha256") != live["dependency"]:
            return _fail("DEPENDENCY_DRIFT", "surface.dependency_sha256 != live witnesses", checks)
        if env.get("rule_version") != live["rule_version_by_tool"].get(env.get("tool"), live["rule_version"]):
            return _fail("RULE_VERSION_MISMATCH", str(env.get("rule_version")), checks)
        ev = rep.get("evidence") or {}
        if ev.get("rule_source_sha256") and ev.get("rule_source_sha256") != live["rule_source_sha256"]:
            return _fail("RULE_SOURCE_DRIFT", "report.evidence.rule_source_sha256 != live analysis_surface.py", checks)
        try:
            from analysis_surface_entry import check_window, window_request
            if AS.validate_params(env.get("tool"), dict(env.get("params") or {})) != dict(env.get("params") or {}):
                return _fail("PARAM_WHITELIST_MISMATCH", "validate_params(tool, params) != surface.params", checks)
            bad = check_window(env.get("tool"), dict(env.get("params") or {}))
            if bad:
                return _fail("WINDOW_INVALID", bad, checks)
            exp = window_request(env.get("tool"), dict(env.get("params") or {}))
            win = env.get("window") or {}
            for k in ("requested_start", "cohort_start", "cohort_end", "end_exclusive", "target_month", "right_open"):
                if k in exp and win.get(k) != exp[k]:
                    return _fail("WINDOW_MISMATCH", f"{k}: surface={win.get(k)} expect={exp[k]}", checks)
            for pk in ("period_a", "period_b"):
                if pk in exp:
                    for k, v in (exp[pk] or {}).items():
                        if (win.get(pk) or {}).get(k) != v:
                            return _fail("WINDOW_MISMATCH", f"{pk}.{k}: surface={(win.get(pk) or {}).get(k)} expect={v}", checks)
            if env.get("as_of") != (env.get("params") or {}).get("as_of"):
                return _fail("WINDOW_MISMATCH", "env.as_of != params.as_of", checks)
            pw = plan.get("window") or {}
            if any(k in pw and win.get(k) != pw[k] for k in ("requested_start", "cohort_start", "cohort_end", "end_exclusive", "target_month", "right_open")):
                return _fail("WINDOW_MISMATCH", "plan.window != surface.window", checks)
        except AS.SurfaceRefused as e:
            return _fail("PARAM_WHITELIST_MISMATCH", f"{e.code}:{e.detail}", checks)
        except ImportError as e:
            return _fail("ENTRY_MODULE_UNAVAILABLE", str(e)[:120], checks)
        fp = _sql_fingerprints_ok(env)
        if fp:
            return _fail(fp.split(":")[0], fp, checks)
        checks.append({"check": "live_identity", "ok": True})
    # 4) 目录 / 工具域 / locator
    mid = str(getattr(ref, "metric_id", "") or "")
    spec = CATALOG.get(mid)
    if spec is None:
        return _fail("METRIC_ID_UNKNOWN", mid[:60], checks)
    st = spec["tool"]
    if not (st == env.get("tool") or (st == "abc_*" and env.get("tool") in ("abc_product", "abc_category", "abc_seller"))):
        return _fail("TOOL_SCOPE_MISMATCH", f"metric={mid} surface.tool={env.get('tool')}", checks)
    if re.compile(spec["pat"]).fullmatch(path) is None:
        return _fail("LOCATOR_NOT_ALLOWED", f"{mid}: {path[:60]}", checks)
    try:
        located = resolve(env, path)
    except KeyError as e:
        return _fail("LOCATOR_MISSING", f"{mid}: {path[:60]} ({str(e)[:40]})", checks)
    if isinstance(located, (dict, list)):
        return _fail("LOCATOR_NOT_SCALAR", f"{mid}: {path[:60]}", checks)
    # 5) 单位 / 时期 / 过滤 / 类别（与投影同一实现重算后逐项比对）
    try:
        unit = unit_of(spec, env, path)
    except ValueError as e:
        return _fail("ANOMALY_METRIC_UNKNOWN", str(e)[:120], checks)
    if (getattr(ref, "unit", "") or "") != unit:
        return _fail("UNIT_MISMATCH", f"ref={getattr(ref, 'unit', '')} report={unit}", checks, located, unit)
    if (getattr(ref, "period", "") or "") != fact_period(env):
        return _fail("PERIOD_MISMATCH", f"ref={str(getattr(ref, 'period', ''))[:60]} report={fact_period(env)}", checks, located, unit)
    exp_filters = fact_filters(env, path)
    got_filters = dict(getattr(ref, "filters", None) or {})
    if set(got_filters) - set(exp_filters):
        return _fail("FILTER_NOT_ALLOWED", f"keys={sorted(set(got_filters) - set(exp_filters))}", checks, located, unit)
    for k in exp_filters:
        if got_filters.get(k) != exp_filters[k]:
            return _fail("FILTER_MISMATCH", f"{k}: ref={str(got_filters.get(k))[:60]} report={str(exp_filters[k])[:60]}", checks, located, unit)
    if (getattr(ref, "category", "") or "") != fact_category(env, path):
        return _fail("CATEGORY_MISMATCH", f"ref={getattr(ref, 'category', '')} report={fact_category(env, path)}", checks, located, unit)
    # 6) 值 / display
    if located is None and (getattr(ref, "value", "") or "") != "null":
        return _fail("NULL_AS_VALUE", f"report=null ref={getattr(ref, 'value', '')}", checks, located, unit)
    if located is not None and (getattr(ref, "value", "") or "") == "null":
        return _fail("NULL_DECLARED_FOR_VALUE", f"report={located}", checks, located, unit)
    if not _value_ok(located, str(getattr(ref, "value", "") or ""), str(getattr(ref, "display", "raw") or "raw")):
        return _fail("VALUE_TAMPERED", f"ref={str(getattr(ref, 'value', ''))[:40]} report={str(located)[:40]}", checks, located, unit)
    checks.append({"check": "value", "ok": True})
    return VerifyResult(True, "OK", "analysis_surface_v1 fact verified",
                        located_value=("null" if located is None else str(located)), located_unit=unit, checks=checks)


def verify_analysis_report(report_path, *, expect_task_id: str = "", check_live: bool = True) -> dict:
    from unified_analysis_projection import project_analysis_facts
    proj = project_analysis_facts(report_path, expect_task_id=expect_task_id)
    failed = []
    for f in proj["fact_objects"]:
        vr = verify_analysis_fact(f, check_live=check_live)
        if not vr.ok:
            failed.append({"locator": f.source_field, "code": vr.code, "detail": vr.detail})
    return {"report_sha": proj["report_sha"], "task_id": proj["task_id"], "tool": proj.get("tool"),
            "facts": proj["n"], "ok": not failed and proj["n"] > 0, "failed": failed}


__all__ = ["is_analysis_source_field", "live_identity", "verify_analysis_fact", "verify_analysis_report"]
