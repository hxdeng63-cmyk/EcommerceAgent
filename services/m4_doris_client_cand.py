"""DV-02 候选专用只读客户端（新文件；不改 services/m4_doris_client.py / doris_client.py）。

- 目标库：--cand-db / cand_db= 显式传入；必须匹配 CAND_DB_RE 且等于 derive_generation_db(dv_ext, gen)
  （由 verify_manifest_ext 给出）；不冒充 active（不读 active 注册表，不写 active 状态）
- allowlist：同 3 个 M4 视图名，但限定在候选库（视图由候选安装器建在候选库内）
- 注册表：--registry-dir 指向候选副本（data_version=dv_ext, captured_physical_db=候选库）
- 快照：查询前后 (a) active pointer/gate 不漂移（复用 doris_client.snapshot_versions）
  (b) 候选 manifest sha 不漂移
- SQL 过 sql_guard.validate_sql(allowed_views=M4_VIEWS, app_db=cand_db)；生产 allowlist 不变
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "services"), str(REPO / "etl")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from doris_client import ClientRefused, VersionDrift, snapshot_versions  # noqa: E402
from sql_guard import validate_sql  # noqa: E402

CAND_DB_RE = re.compile(r"^commerce_dw_cand_g[0-9a-f]{12}(_r01)?$")
M4_VIEWS = frozenset({"m4_v_order_scope", "m4_v_category_member", "m4_v_review_evidence"})
DEFAULT_ROW_CAP = 5000
DEFAULT_TIMEOUT_S = 120


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _live_cur(repo):
    import d06_load_doris as L
    import mysql.connector

    cfg = L.cfg_read()
    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        connection_timeout=20,
    )
    cur = conn.cursor()
    cur._dv02_conn = conn
    return cur


def read_cfg() -> dict:
    """复用 d06_load_doris.cfg_read 的键集（DORIS_HOST/PORT/ROOT）；零打印。"""
    import d06_load_doris as L

    return L.cfg_read()


class CandClient:
    def __init__(
        self, *, cand_db: str, manifest_path: str | Path, registry_dir: Path | None, generation: str, repo: Path = REPO
    ):
        if not CAND_DB_RE.fullmatch(cand_db):
            raise ClientRefused("CAND_DB_SHAPE", cand_db)
        from dwd_rep_d04.verify_manifest_ext import verify_manifest_ext

        self.v = verify_manifest_ext(
            repo, manifest_path, expect_generation=generation, cur_factory=lambda: _live_cur(repo)
        )
        if self.v.db != cand_db:
            raise ClientRefused("CAND_DB_MISMATCH", f"arg={cand_db} manifest={self.v.db}")
        self.cand_db = cand_db
        self.manifest_path = Path(manifest_path)
        self.registry_dir = registry_dir
        if registry_dir is not None:
            reg = json.loads((Path(registry_dir) / "m4_schema_registry.json").read_text(encoding="utf-8"))
            if reg.get("data_version") != self.v.dv_ext or reg.get("captured_physical_db") != cand_db:
                raise ClientRefused(
                    "CAND_REGISTRY_MISMATCH",
                    f"registry dv={str(reg.get('data_version'))[:12]} db={reg.get('captured_physical_db')}",
                )

    def _snap(self) -> dict:
        s = snapshot_versions(None).as_dict()
        return {
            "active": {
                k: s.get(k)
                for k in ("active_data_version", "physical_db", "gate_state", "pointer_sha256", "gate_sha256")
            },
            "cand_manifest_sha256": _sha(self.manifest_path),
        }

    def query(self, sql: str, *, row_cap: int = DEFAULT_ROW_CAP, timeout_s: int = DEFAULT_TIMEOUT_S) -> dict:
        g = validate_sql(sql, allowed_views=M4_VIEWS, app_db=self.cand_db)
        before = self._snap()
        cfg = read_cfg()
        import mysql.connector

        try:
            conn = mysql.connector.connect(
                host=cfg["DORIS_HOST"],
                port=int(cfg["DORIS_QUERY_PORT"]),
                user="root",
                password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                database=self.cand_db,
                connection_timeout=20,
                read_timeout=timeout_s,
            )
        except Exception as e:
            raise ClientRefused("DB_CONNECT_FAILED", f"type={type(e).__name__};raw已抑制") from None
        try:
            cur = conn.cursor()
            try:
                cur.execute(sql)
            except Exception as e:
                raise ClientRefused("EXECUTE_FAILED", f"type={type(e).__name__};raw已抑制") from None
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchmany(row_cap + 1)
            if len(rows) > row_cap:
                raise ClientRefused("ROW_CAP_EXCEEDED", f"cap={row_cap}")
        finally:
            try:
                conn.close()
            except Exception:
                pass
        after = self._snap()
        if before != after:
            raise VersionDrift(f"state changed during candidate query: before={before} after={after}")
        return {
            "sql": sql,
            "columns": cols,
            "rows": rows,
            "cand_db": self.cand_db,
            "dv_ext": self.v.dv_ext,
            "guard": {"statement_type": g.statement_type, "referenced_views": g.referenced_views},
            "snapshot": before,
        }
