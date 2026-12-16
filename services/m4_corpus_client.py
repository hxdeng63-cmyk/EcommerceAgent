# -*- coding: utf-8 -*-
"""M4-03 新增 v2 语料客户端（root 显式授权的版本化新增；不改 02 已批 m4_doris_client.py）。

与 services/m4_doris_client.py 的关系：
- 复用（import，不修改）：read_app_config（原 M4 app 私有配置与键）、render_template/
  execute_m4 的治理语义参考、ClientRefused/VersionDrift（D6 侧异常类）、sql_guard.validate_sql
  （以 v2 白名单调用，正向白名单在调用方——NB-05 术语不变）。
- 独立：v2 视图白名单（3 旧视图 + m4_v_review_evidence_v2）、v2 注册表装载
  （knowledge/generated/m4/v2/，绑定当前 M4 契约与 base 实际 hash，版本化 v2 声明）、
  M4 corpus 发布态前后快照（经 services/m4_release.py，读者协议 fail-closed）。
- 不使用 admin/旧 D7 fallback；凭据仅经 read_app_config 进程内读取，零打印零 argv。
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "services"))

from doris_client import ClientRefused, VersionDrift, assert_queryable, snapshot_versions  # noqa: E402,F401
from sql_guard import validate_sql  # noqa: E402
import m4_release  # noqa: E402

from m4_doris_client import (BASE_CONTRACT, M4_CONTRACT, M4_VIEWS as M4_VIEWS_V1,  # noqa: E402
                             _sha_file, read_app_config, render_template)

APP_DB = "commerce_dw"
M4_DIR_V2 = REPO / "knowledge/generated/m4/v2"
M4_SCHEMA_REGISTRY_V2 = "m4_schema_registry_v2.json"
M4_METRICS_REGISTRY_V2 = "m4_metrics_registry_v2.json"

# v2 白名单：02 的 3 视图原样 + root 授权新增 v2 evidence 投影（仅新增 SELECT 面）
M4_VIEWS_V2 = frozenset(set(M4_VIEWS_V1) | {"m4_v_review_evidence_v2"})

DEFAULT_ROW_CAP = 2000
DEFAULT_TIMEOUT_S = 60

_RE_REVIEW_KEY = re.compile(r"^rk_[0-9a-f]{16}_[0-9]{6}$")
_MAX_KEYS = 1500


def render_review_key_list(keys: list[str]) -> str:
    """review_key 字面量列表：逐键严格白名单校验（防注入），上限 _MAX_KEYS。"""
    if not keys or len(keys) > _MAX_KEYS:
        raise ClientRefused("REVIEW_KEYS_RANGE", str(len(keys or [])))
    for k in keys:
        if not _RE_REVIEW_KEY.match(k):
            raise ClientRefused("BAD_PARAM", "review_key 形态非法")
    return ", ".join("'" + k + "'" for k in keys)


def load_m4_registries_v2(registry_dir: Path | None = None) -> dict:
    """装载 v2 Schema/指标注册表 + M4 契约，校验与当前 active 版本一致（fail-closed）。"""
    rd = registry_dir or M4_DIR_V2
    sch_p = rd / M4_SCHEMA_REGISTRY_V2
    met_p = rd / M4_METRICS_REGISTRY_V2
    for p in (sch_p, met_p):
        if not p.exists():
            raise ClientRefused("M4_REGISTRY_MISSING", str(p))
    try:
        sch = json.loads(sch_p.read_text(encoding="utf-8"))
        met = json.loads(met_p.read_text(encoding="utf-8"))
    except Exception as e:
        raise ClientRefused("M4_REGISTRY_CORRUPT", type(e).__name__) from None
    snap = assert_queryable()
    if sch.get("data_version") != snap.active_data_version:
        raise ClientRefused("M4_SCHEMA_VERSION_MISMATCH",
                            f"registry={sch.get('data_version')} pointer={snap.active_data_version}")
    if sch.get("captured_physical_db") != snap.physical_db:
        raise ClientRefused("M4_SCHEMA_DB_MISMATCH",
                            f"registry={sch.get('captured_physical_db')} pointer={snap.physical_db}")
    reg_views = {e["view"] for e in sch.get("entries", []) if e.get("kind") == "view"}
    if reg_views != set(M4_VIEWS_V2):
        raise ClientRefused("M4_VIEWSET_MISMATCH",
                            f"registry={sorted(reg_views)} whitelist={sorted(M4_VIEWS_V2)}")
    for e in sch.get("entries", []):
        if e.get("kind") == "view":
            if not e.get("columns") or not e.get("definition_sha256"):
                raise ClientRefused("M4_SCHEMA_ENTRY_INCOMPLETE", e.get("view", "?"))
        elif not e.get("columns"):
            raise ClientRefused("M4_SCHEMA_ENTRY_INCOMPLETE", e.get("view", "?"))
    if sch.get("registry_version") != "m4-schema-registry-v2":
        raise ClientRefused("M4_REGISTRY_VERSION_INVALID", str(sch.get("registry_version")))
    cfg_sha = met.get("m4_metrics_config_sha256")
    if cfg_sha != _sha_file(M4_CONTRACT):
        raise ClientRefused("M4_CONTRACT_MISMATCH",
                            f"registry pinned={cfg_sha} current m4 contract sha differs")
    base = met.get("base_contract_sha256")
    if base != _sha_file(BASE_CONTRACT):
        raise ClientRefused("BASE_CONTRACT_MISMATCH",
                            f"base pinned={base} current base sha differs")
    if not met.get("metrics"):
        raise ClientRefused("M4_METRICS_REGISTRY_EMPTY")
    return {"schema": sch, "metrics": met, "snapshot": snap,
            "registry_dir_used": str(rd),
            "sha": {"schema": _sha_file(sch_p), "metrics": _sha_file(met_p),
                    "m4_contract": cfg_sha, "base_contract": base},
            "m4_index_version": sch.get("m4_index_version"),
            "view_entries": [{"view": e["view"], "fq_name": e.get("fq_name")}
                             for e in sch.get("entries", []) if e.get("kind") == "view"]}


def corpus_release_before_after():
    """M4 corpus 发布态前后快照句柄（readable 断言 + before/after 漂移丢弃）。"""
    before = m4_release.assert_corpus_readable()
    return before


def execute_corpus(sql: str, *, row_cap: int = DEFAULT_ROW_CAP,
                   timeout_s: int = DEFAULT_TIMEOUT_S,
                   registry_dir: Path | None = None,
                   require_readable: bool = True) -> dict:
    """v2 受控只读查询全链：guard(v2 白名单) → v2 注册表校验 → D6+M4 前后快照 → M4 app 执行。

    require_readable=True（默认）：查询前后 M4 corpus 必须可读（gate open/journal released/绑定互核），
    任一漂移 → VersionDrift 丢弃结果。require_readable=False 仅用于探针类 SQL（如 gate 状态自省），
    但 D6 前后快照与守卫永不豁免。
    """
    reg = load_m4_registries_v2(registry_dir)
    g = validate_sql(sql, allowed_views=M4_VIEWS_V2, app_db=APP_DB)
    before_d6 = reg["snapshot"]
    before_m4 = m4_release.assert_corpus_readable() if require_readable else None
    cfg = read_app_config()
    import mysql.connector
    t0 = time.monotonic()
    try:
        conn = mysql.connector.connect(
            host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]),
            user=cfg["M4_APP_USER"], password=cfg["M4_APP_PASSWORD"],
            connection_timeout=20, read_timeout=timeout_s, charset="utf8mb4")
    except Exception as e:
        raise ClientRefused("DB_CONNECT_FAILED", f"type={type(e).__name__};raw已抑制") from None
    try:
        cur = conn.cursor()
        try:
            cur.execute(sql)
        except Exception as e:
            raise ClientRefused("EXECUTE_FAILED",
                                f"type={type(e).__name__};raw已抑制（受控模板错误或引擎拒绝）") from None
        columns = [d[0] for d in cur.description] if cur.description is not None else []
        rows = cur.fetchmany(row_cap + 1)
        if len(rows) > row_cap:
            raise ClientRefused("ROW_CAP_EXCEEDED", f"cap={row_cap}")
        elapsed_ms = int((time.monotonic() - t0) * 1000)
    finally:
        try:
            conn.close()
        except Exception:
            pass
    after_d6 = snapshot_versions()
    if (before_d6.pointer_sha256 != after_d6.pointer_sha256
            or before_d6.gate_sha256 != after_d6.gate_sha256
            or before_d6.active_data_version != after_d6.active_data_version):
        raise VersionDrift(
            f"D6 release state changed during query: before_dv={before_d6.active_data_version} "
            f"after_dv={after_d6.active_data_version}（结果已丢弃）")
    after_m4 = m4_release.assert_corpus_readable() if require_readable else None
    if before_m4 is not None:
        m4_release.before_after_drift(before_m4, after_m4)
    return {
        "sql": sql, "columns": columns, "rows": rows, "row_cap": row_cap,
        "elapsed_ms": elapsed_ms,
        "guard": {"statement_type": g.statement_type, "referenced_views": g.referenced_views,
                  "cte_names": g.cte_names, "has_limit": g.has_limit},
        "versions": {"before_d6": before_d6.as_dict(), "after_d6": after_d6.as_dict(),
                     "before_m4_corpus": before_m4, "after_m4_corpus": after_m4},
        "registry_used": {
            "registry_dir_used": reg["registry_dir_used"],
            "schema_registry_sha256": reg["sha"]["schema"],
            "metrics_registry_sha256": reg["sha"]["metrics"],
            "m4_contract_sha256": reg["sha"]["m4_contract"],
            "base_contract_sha256": reg["sha"]["base_contract"],
            "data_version": before_d6.active_data_version,
            "captured_physical_db": reg["schema"].get("captured_physical_db"),
            "m4_index_version": reg["m4_index_version"],
            "views": sorted(M4_VIEWS_V2),
        },
    }
