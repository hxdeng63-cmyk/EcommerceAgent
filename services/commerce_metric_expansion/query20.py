# -*- coding: utf-8 -*-
"""query20（MC-07C）：统一只读查询入口 query_metric —— 组合已签三后端，不演进旧 engine/catalog/cli。

公开签名：query_metric(metric_code, start, end, grouping=None, params=None, connection_factory=None) -> dict
- metric_code：注册表 code（M01…M20）或精确 metric_id；grouping=None → 该指标注册表默认 group
  （M10/M11=month、M15/M16=scalar…），显式非法 group 拒绝，绝不把不支持的 scalar 改成 month；
- 装载合法注册表 + 身份校验（root 已签常量 vs 实际字节）先于连接；connection_factory 必须显式给出
  且逐调用透传到后端（core8 connect_fn / MetricEngine(connection_factory) / m19 connect_fn），不旁路；
- 后端：M01/02/04/10/11/13/15/16 → core8_cand_adapter.query_core8；M03/05/06/07/08/09/12/14/17/18/20 →
  engine.MetricEngine(profile='v4').query；M19 → m19_query.query_m19（measure/theme/source 受控）。
  原后端的精确窗口/母体/Decimal/NULL/多行/M10 可比性/M19 lineage 与 provenance 原样保留于 raw_backend_result；
- 信封 envelope：metric_code/metric_id/backend/grain/window/params/rows/summary/provenance；
  rows=后端自身行形状（M18/M19 scalar 多行不切第一行；M19 coverage scalar 的值在后端 coverage 键，不伪造统一 value）；
- 拒绝：Query20Refused(code, detail)。后端 Refused 以 "<backend>:<原码>" 映射，不吞异常改空成功；
  不开放任意 SQL/db/table/path。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import time
from pathlib import Path

from . import registry20 as R20
from .registry20 import Registry20Error

DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
CATEGORY_RE = re.compile(r"^(UNKNOWN|[a-z0-9_]{1,64})$")  # 与 core8.CATEGORY_RE 同源（M11 唯一白名单参数）
BACKEND_OF = {"core8_cand_adapter": ("M01", "M02", "M04", "M10", "M11", "M13", "M15", "M16")}
M19_DEFAULT_MEASURE = "theme_share"
M19_DEFAULT_SOURCE = "rules_v2"


class Query20Refused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}:{detail}"[:400])
        self.code, self.detail = code, detail


class Query20Error(Exception):
    """非拒绝类内部错误（如信封不可序列化）——不吞、不转空成功。"""


def _pre_validate(entry: dict, start, end, grouping, params, connection_factory):
    """结构层校验（先于连接、先于后端）：group/窗口/参数名/工厂；枚举语义交由已签后端拒绝并映射。"""
    code = entry["code"]
    if grouping is None:
        grouping = entry["default_group"]
    if not isinstance(grouping, str) or grouping not in entry["groups_allowed"]:
        raise Query20Refused("group_not_supported_for_metric", f"{code}:{grouping!r}")
    for name, v in (("start", start), ("end", end)):
        if isinstance(v, Path) or not isinstance(v, str) or DATE_RE.fullmatch(v) is None:
            raise Query20Refused("window_invalid", f"{name}={v!r}")
        try:
            _dt.date.fromisoformat(v)
        except ValueError:
            raise Query20Refused("window_invalid", f"{name}={v}") from None
    if not (_dt.date.fromisoformat(start) < _dt.date.fromisoformat(end)):
        raise Query20Refused("calendar_invalid", f"{start}..{end}")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise Query20Refused("params_invalid", repr(params)[:60])
    spec = R20.param_spec(entry)
    unknown = set(params) - set(spec)
    if unknown:
        raise Query20Refused("parameter_not_allowed", f"{code}:got={sorted(unknown)}; allowed={sorted(spec)}")
    clean = {}
    for name, p in spec.items():
        v = params.get(name)
        if v is None:
            continue
        if not isinstance(v, str):
            raise Query20Refused(f"{name}_illegal", f"{code}:{v!r}")
        enum = p["enum"]
        if isinstance(enum, list):
            if v in (p.get("unavailable") or []):
                raise Query20Refused(f"{name}_unavailable", f"{code}:{v}")
            if v not in enum:
                raise Query20Refused(f"{name}_illegal", f"{code}:{v!r}; enum={enum}")
        elif isinstance(enum, str) and enum.startswith("regex:") and re.fullmatch(enum[6:], v) is None:
            raise Query20Refused("category_invalid", f"{code}:{v!r}")
        clean[name] = v
    if not callable(connection_factory):
        raise Query20Refused("connection_factory_required", f"{code}: pass an explicit DB-API connection factory")
    return grouping, clean


def _backend_refused_classes():
    from services.commerce_metric_expansion import core8_cand_adapter as C8  # noqa: WPS433
    from services.commerce_metric_expansion import engine as E  # noqa: WPS433
    from services.commerce_metric_expansion import m19_query as M  # noqa: WPS433
    from services.commerce_metric_expansion.catalog import CatalogError  # noqa: WPS433
    from sql_guard import SqlGuardError  # noqa: WPS433  (core8 已将 services/ 置于 sys.path)
    return [(C8.Core8Refused, "core8_cand_adapter"), (E.Refused, "engine_v4"), (CatalogError, "catalog"),
            (M.M19QueryRefused, "m19_query"), (SqlGuardError, "sql_guard")]


def _dispatch(entry: dict, grouping: str, start: str, end: str, params: dict, factory):
    """调用原后端（工厂逐调用透传）。返回 (function_label, kwargs_without_factory, envelope_params, raw)。"""
    code, backend = entry["code"], entry["backend"]
    if backend == "core8_cand_adapter":
        from services.commerce_metric_expansion import core8_cand_adapter as C8
        kw = {"metric": code, "start": start, "end": end, "group": grouping}
        ep = {}
        if code == "M11" and params.get("category") is not None:
            kw["category"] = params["category"]
            ep["category"] = params["category"]
        raw = C8.query_core8(**kw, connect_fn=factory)
        return "core8_cand_adapter.query_core8", kw, ep, raw
    if backend == "engine_v4":
        from services.commerce_metric_expansion import engine
        eng = engine.MetricEngine(profile="v4", connection_factory=factory)  # 构造仅装载已签 catalog，不连库
        ep = {k: v for k, v in params.items()}
        kw = {"metric_id": entry["metric_id"], "start": start, "end": end, "grouping": grouping, "params": ep}
        raw = eng.query(entry["metric_id"], start=start, end=end, grouping=grouping, params=ep)
        return "engine_v4.MetricEngine(profile='v4').query", kw, dict(ep), raw
    if backend == "m19_query":
        from services.commerce_metric_expansion import m19_query as M
        measure = params.get("measure") or M19_DEFAULT_MEASURE
        source = params.get("source") or M19_DEFAULT_SOURCE
        theme = params.get("theme")
        kw = {"measure": measure, "start": start, "end": end, "group": grouping, "theme": theme, "source": source}
        raw = M.query_m19(measure, start, end, grouping, theme, source, connect_fn=factory)
        return "m19_query.query_m19", kw, {"measure": measure, "theme": theme, "source": source}, raw
    raise Query20Refused("backend_invalid", f"{code}:{backend}")


def _map_backend_refused(e: Exception) -> Query20Refused:
    """后端 Refused → Query20Refused('<backend>:<原码>')，保留 detail；不吞异常。"""
    for cls, name in _backend_refused_classes():
        if isinstance(e, cls):
            code = getattr(e, "code", None) or str(e).split(":", 1)[0]
            return Query20Refused(f"{name}:{code}", getattr(e, "detail", str(e)[:120]))
    return None


def query_metric(metric_code, start, end, grouping=None, params=None, connection_factory=None) -> dict:
    """统一只读入口。所有拒绝先于任何连接（factory0）；后端拒绝码以 '<backend>:<code>' 映射。"""
    try:
        reg = R20.load_registry20()            # 注册表 + 身份：零 DB
        entry = R20.get_entry(reg, metric_code)
    except Registry20Error as e:
        raise Query20Refused(f"registry:{e.code}", e.detail) from None
    grouping, clean = _pre_validate(entry, start, end, grouping, params, connection_factory)
    try:
        label, kw, ep, raw = _dispatch(entry, grouping, start, end, clean, connection_factory)
    except Query20Refused:
        raise
    except Exception as e:  # noqa: BLE001 — 仅已签后端的受控拒绝被映射；其余异常原样传播
        mapped = _map_backend_refused(e)
        if mapped is None:
            raise
        raise mapped from e
    rows = raw.get("rows") if isinstance(raw.get("rows"), list) else []
    env = {
        "metric_code": entry["code"], "metric_id": entry["metric_id"], "name": entry["name"],
        "backend": entry["backend"], "registry_version": reg["registry_version"],
        "registry_path": reg["_registry_path"], "registry_sha256": reg["_registry_sha256"],
        "grain": grouping,
        "window": {"start": start, "end": end, "right_open": True, "contract": entry["window_contract"]},
        "params": ep,
        "unit": entry["unit"], "value_kind": entry["value_kind"], "multi_row": entry["multi_row"],
        "rows": rows, "row_count": len(rows),
        "summary": {"row_count": len(rows), "unit": entry["unit"], "value_kind": entry["value_kind"],
                    "multi_row": entry["multi_row"], "backend_summary": raw.get("summary"),
                    "backend_coverage": raw.get("coverage") if entry["code"] == "M19" else None,
                    "note": "no unified value fabricated; rows keep the backend's own shape/precision"},
        "raw_backend_result": raw,
        "provenance": {
            "dispatch": {"backend": entry["backend"], "function": label,
                         "kwargs_without_factory": {k: v for k, v in kw.items()}},
            "backend_source": reg["_verified"]["backends"][entry["backend"]],
            "backend_adoption": reg["_verified"]["adoptions"].get(entry["backend"]),
            "root_scope": R20.ROOT_ADOPTED["scope"],
            "time_attribution": entry["time_attribution"],
            "window_contract": entry["window_contract"],
            "caliber_refs": entry["caliber_refs"],
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00")},
    }
    try:
        json.dumps(env, ensure_ascii=False)  # 不用 default= 兜底：不可序列化即显式失败
    except (TypeError, ValueError) as e:
        raise Query20Error(f"envelope_not_serializable:{type(e).__name__}") from e
    return env


def _default_factory():
    """CLI 默认工厂：返回已签 engine.default_connection_factory 函数本身（不在 CLI 层连库；
    连接仅由后端在校验通过后逐调用建立；不改旧代码）。"""
    from services.commerce_metric_expansion import engine
    return engine.default_connection_factory


def _parse_params(items):
    out = {}
    for it in items or []:
        if not isinstance(it, str) or "=" not in it:
            raise Query20Refused("param_arg_invalid", repr(it)[:60])
        k, v = it.split("=", 1)
        if not re.fullmatch(r"[a-z_]+", k):
            raise Query20Refused("param_arg_invalid", it[:60])
        out[k] = v
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="query20", description="MC-07C 统一只读查询入口（registry20 v1；注册 20 ≠ 默认聊天 20）")
    ap.add_argument("--metric-code", default=None, help="M01…M20 或精确 metric_id")
    ap.add_argument("--start", default=None)
    ap.add_argument("--end", default=None)
    ap.add_argument("--group", default=None, help="缺省=该指标注册表默认 group")
    ap.add_argument("--param", action="append", default=[], help="k=v，可重复（status_scope/freight_caliber/…/measure/theme/source/category）")
    ap.add_argument("--list", action="store_true", help="仅列注册表（零 DB）")
    args = ap.parse_args(argv)
    try:
        if args.list:
            reg = R20.load_registry20()
            print(json.dumps({"registry_version": reg["registry_version"], "registry_sha256": reg["_registry_sha256"],
                              "count": 20, "metrics": R20.list_codes(reg)}, ensure_ascii=False, indent=1))
            return 0
        if not args.metric_code or not args.start or not args.end:
            raise Query20Refused("arguments_missing", "--metric-code/--start/--end required")
        env = query_metric(args.metric_code, args.start, args.end, args.group,
                           _parse_params(args.param), _default_factory())
        print(json.dumps(env, ensure_ascii=False, indent=1))
        return 0
    except Query20Refused as e:
        print(json.dumps({"refused": True, "code": e.code, "detail": e.detail}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
