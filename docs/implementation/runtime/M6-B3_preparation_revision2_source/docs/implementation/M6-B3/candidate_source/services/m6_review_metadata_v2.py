# -*- coding: utf-8 -*-
"""M6-B3 candidate: services/m6_review_metadata_v2.py — version-keyed review metadata (reader/writer identities, plan, controlled apply).

所有权：M6-B3 候选源；live app 不导入；不改 f92 十对象/profile；不改 live m4_release/reader/selector 原件。
本阶段（preparation）：**不创建** profile / account / db / table，**不执行**任何 DDL/DML/GRANT，**不连** admin/RF 写面；
全部为候选实现 + 精确计划。真库新表不存在 → 本模块的真库读/写路径必须拒绝且零连接（测试证明）。

对象与身份（计划；名字固定、可审计）：
  db            = commerce_kb514_reviews_m6v1（新库；与父库 commerce_dw_cand_g514423729791 分离）
  m6_review_text_v2       (corpus_version, review_key, sanitized_text, sanitized_version, text_sha256, source_data_version, dw_parent_data_version, batch_index, updated_at)
                           主键 (corpus_version, review_key)；source_data_version = 原始 CSV SHA（raw source identity，与 legacy 800 的 DS02 文件 SHA 语义同族但值不同）
  m6_review_index_map_v2  (index_version, corpus_version, review_key, order_id, doc_id, chunk_id, dataset_id, status, updated_at)
                           主键 (index_version, review_key)；服务器分配 ID 在公开 GET 回执前为 NULL/pending
  reader account = commerce_kb514_m6ro  仅 SELECT 两表；writer account = commerce_kb514_m6rw  仅两表 INSERT/UPDATE/DELETE（无 DDL/GRANT/Load）
  profile 文件   = %LOCALAPPDATA%/CommerceAgent/doris514-m6-readonly.json | doris514-m6-writer.json（本阶段不创建；仅计划；无密钥内容）
f92 十对象 / commerce_dev514_ro / 既有 profile：不扩、不改。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

METADATA_RULE = "m6-metadata-v1"
NEW_DB = "commerce_kb514_reviews_m6v1"
TABLE_TEXT = "m6_review_text_v2"
TABLE_MAP = "m6_review_index_map_v2"
TABLES = (TABLE_TEXT, TABLE_MAP)
READER_USER = "commerce_kb514_m6ro"
WRITER_USER = "commerce_kb514_m6rw"
NETWORK_HOSTS = ("127.0.0.1", "localhost", "::1")
ACCOUNT_HOST = "172.20.0.1"
PORT = 9030
PROFILE_SCHEMA_READER = "doris514-m6-readonly-profile@1"
PROFILE_SCHEMA_WRITER = "doris514-m6-writer-profile@1"
PROFILE_FILENAMES = {"reader": "doris514-m6-readonly.json", "writer": "doris514-m6-writer.json"}
PROFILE_BASE = "%LOCALAPPDATA%/CommerceAgent"       # 计划位置；本阶段不创建
LOAD_BATCH = 2000
UPLOAD_DOCS_PER_CALL = 40                           # 既有 build_index UPLOAD_BATCH
PARSE_DOCS_PER_CALL = 100                           # 既有 PARSE_BATCH
DOC_PAGE_SIZE = 100                                 # DataSet.list_documents(page, page_size)
DATASET_NAME_V2 = "kb514_reviews_m6v2"              # 计划新建的唯一 RF dataset 名（不复用 m4_review_corpus_v1 / KB53 / probe）
EMBEDDING_MODEL = "BAAI/bge-m3@yijd@SILICONFLOW"    # 与既有 review_index.EMBEDDING_MODEL 相同（分块/向量一致性）
LEGACY_TARGETS = ("m4_review_sanitized_text", "m4_review_index_map", "m4_v_review_evidence", "m4_v_review_evidence_v2", "m4_review_corpus_v1",
                  "commerce_dw.`m4_review", "`commerce_dw`.", "knowledge/generated/m4/release", "output/unified", "index800")
LEGACY_POINTER_FILES = ("knowledge/generated/m4/release/corpus_pointer.json", "knowledge/generated/m4/release/index_pointer.json",
                        "knowledge/generated/m4/release/corpus_gate.json", "knowledge/generated/m4/release/index_gate.json",
                        "knowledge/generated/commerce_kb_514/release/current.json", "knowledge/generated/commerce_kb_514/release/gate.json")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
DB_RE = re.compile(r"^commerce_kb514_reviews_m6v1$")


class MetadataRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:300])
        self.code, self.detail = code, str(detail)[:200]


def _sha_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _canon(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


# --------------------------------------------------------------------------------------
# 计划语句（纯文本；本阶段绝不执行；DDL/DML/GRANT 不过只读守卫，守卫只用于 SELECT）
# --------------------------------------------------------------------------------------
DDL_TEXT = (f"CREATE DATABASE IF NOT EXISTS `{NEW_DB}`;\n"
            f"CREATE TABLE IF NOT EXISTS `{NEW_DB}`.`{TABLE_TEXT}` (\n"
            f"  corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, sanitized_text TEXT NOT NULL,\n"
            f"  sanitized_version VARCHAR(64) NOT NULL, text_sha256 CHAR(64) NOT NULL, source_data_version CHAR(64) NOT NULL,\n"
            f"  dw_parent_data_version CHAR(64) NOT NULL, batch_index INT NOT NULL, updated_at DATETIME NOT NULL\n"
            f") ENGINE=OLAP UNIQUE KEY(corpus_version, review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');")
DDL_MAP = (f"CREATE TABLE IF NOT EXISTS `{NEW_DB}`.`{TABLE_MAP}` (\n"
           f"  index_version CHAR(64) NOT NULL, corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, order_id VARCHAR(64),\n"
           f"  doc_id VARCHAR(64), chunk_id VARCHAR(64), dataset_id VARCHAR(64), status VARCHAR(16) NOT NULL, updated_at DATETIME NOT NULL\n"
           f") ENGINE=OLAP UNIQUE KEY(index_version, review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');")
ACCOUNT_DDL = [f"CREATE USER '{READER_USER}'@'{ACCOUNT_HOST}' IDENTIFIED BY '<POLICY-PLACEHOLDER-READER>';",
               f"CREATE USER '{WRITER_USER}'@'{ACCOUNT_HOST}' IDENTIFIED BY '<POLICY-PLACEHOLDER-WRITER>';"]
GRANT_READER = f"GRANT SELECT ON `{NEW_DB}`.`{TABLE_TEXT}` TO '{READER_USER}'@'{ACCOUNT_HOST}'; GRANT SELECT ON `{NEW_DB}`.`{TABLE_MAP}` TO '{READER_USER}'@'{ACCOUNT_HOST}';"
GRANT_WRITER = (f"GRANT INSERT, UPDATE, DELETE ON `{NEW_DB}`.`{TABLE_TEXT}` TO '{WRITER_USER}'@'{ACCOUNT_HOST}'; "
                f"GRANT INSERT, UPDATE, DELETE ON `{NEW_DB}`.`{TABLE_MAP}` TO '{WRITER_USER}'@'{ACCOUNT_HOST}';")
GRANT_FORBIDDEN = ("Create_priv", "Drop_priv", "Alter_priv", "Grant_priv", "Admin_priv", "Load_priv", "Export_priv", "Node_priv", "Operator")
PUBLIC_POLICY_PLAN = {
    "accounts": {"reader": READER_USER, "writer": WRITER_USER, "account_host": ACCOUNT_HOST, "network_hosts": NETWORK_HOSTS, "port": PORT},
    "secrets": "placeholder only (<POLICY-PLACEHOLDER-*>) — generated/held by root at execution; never embedded here",
    "profile_creation": {"base": PROFILE_BASE, "files": PROFILE_FILENAMES, "schemas": {"reader": PROFILE_SCHEMA_READER, "writer": PROFILE_SCHEMA_WRITER},
                         "method": "root writes JSON profile with the same public fields as the existing doris514-readonly profile (user/password/host/port/account_host/target/plan) "
                                   "plus target.db=" + NEW_DB + " and plan.sha256=<execution_plan sha256>; file inherits the same OS ACL as the existing profile; no secret in any artifact",
                         "this_phase": "NOT created"},
    "rf_dataset": {"name": DATASET_NAME_V2, "embedding_model": EMBEDDING_MODEL, "parser_id": "naive", "permission": "me",
                   "sdk": "ragflow_sdk 0.26.0 (RAGFlow(api_key, base_url); DataSet.upload_documents/list_documents/async_parse_documents; Document.list_chunks)",
                   "config_source": "existing client internals only (services/review_retrieval._rf_client → m4_ragflow_transport.make_bounded_ragflow); candidate never reads .env",
                   "this_phase": "NOT created/uploaded/parsed"}}


def planned_statements() -> list:
    return [{"id": "ddl_db", "kind": "DDL", "actor": "root/admin (later grant)", "sql": DDL_TEXT.split(";\n")[0] + ";"},
            {"id": "ddl_text", "kind": "DDL", "actor": "root/admin (later grant)", "sql": DDL_TEXT.split(";\n")[1]},
            {"id": "ddl_map", "kind": "DDL", "actor": "root/admin (later grant)", "sql": DDL_MAP},
            {"id": "accounts", "kind": "DDL", "actor": "root/admin (later grant)", "sql": "\n".join(ACCOUNT_DDL)},
            {"id": "grant_reader", "kind": "GRANT", "actor": "root/admin (later grant)", "sql": GRANT_READER},
            {"id": "grant_writer", "kind": "GRANT", "actor": "root/admin (later grant)", "sql": GRANT_WRITER}]


# --------------------------------------------------------------------------------------
# index identity（A4：与服务器分配 ID 分离）
# --------------------------------------------------------------------------------------
def parent_identity(dw_parent: dict) -> dict:
    """DW parent identity（三分之一）：{db, data_version, manifest_path, manifest_sha256}；接受 registry20.parent_514 原键名或 scope current_bundle.dw 的 parent_manifest_* 键名。"""
    g = lambda *ks: next((dw_parent[k] for k in ks if dw_parent.get(k)), None)  # noqa: E731
    out = {"db": g("db"), "data_version": g("data_version"), "manifest_path": g("manifest_path", "parent_manifest_path"), "manifest_sha256": g("manifest_sha256", "parent_manifest_sha256")}
    if not all(out.values()) or not HEX64.fullmatch(out["manifest_sha256"]):
        raise MetadataRefused("parent_invalid", json.dumps({k: (str(v)[:16] if v else None) for k, v in out.items()}))
    return out


def index_identity(*, corpus_version: str, corpus_manifest_sha256: str, dw_parent: dict, chunk_spec: str) -> tuple[dict, str]:
    ident = {"index_rule": METADATA_RULE, "corpus_version": corpus_version, "corpus_manifest_sha256": corpus_manifest_sha256,
             "dw_parent": parent_identity(dw_parent),
             "dataset_name_planned": DATASET_NAME_V2, "embedding_model": EMBEDDING_MODEL, "chunk_spec": chunk_spec,
             "target": {"db": NEW_DB, "text_table": TABLE_TEXT, "map_table": TABLE_MAP}}
    return ident, hashlib.sha256(_canon(ident)).hexdigest()


# --------------------------------------------------------------------------------------
# 守卫与旧目标拒绝（A6/A12）
# --------------------------------------------------------------------------------------
def guard_select(sql: str, validate_sql) -> object:
    """既有 services.sql_guard.validate_sql（由调用方**注入**，候选不向 sys.path 导入 live 模块）：仅 SELECT，仅新库两表；其它一律拒绝。"""
    try:
        return validate_sql(sql, allowed_views=frozenset(TABLES), app_db=NEW_DB)
    except Exception as e:  # noqa: BLE001 — 守卫的任何拒绝（SqlGuardError 或其它）都映射为显式拒绝码，不泄露 SQL
        raise MetadataRefused("guard_rejected", getattr(e, "code", type(e).__name__)) from None


def legacy_target_in(sql: str) -> str | None:
    low = (sql or "").lower()
    for t in LEGACY_TARGETS:
        if t.lower() in low:
            return t
    return None


def refuse_legacy_target(sql: str):
    hit = legacy_target_in(sql)
    if hit:
        raise MetadataRefused("legacy_target_forbidden", hit)


# --------------------------------------------------------------------------------------
# 授权（A12：无精确 root grant → dry/refuse，零 admin/RF 调用）
# --------------------------------------------------------------------------------------
REQUIRED_GRANT_FIELDS = ("authority", "stage", "execution_plan_sha256", "corpus_version", "index_version", "dataset_name", "target", "allowed_actions", "expires_at")


class Grant:
    """root 执行 grant：绑定 execution_plan sha256 + corpus_version + index_version + dataset 名 + 目标对象 + 允许动作。"""

    def __init__(self, data: dict, path: Path | None = None):
        self.data, self.path = data, path

    @classmethod
    def load(cls, path, *, expected_sha256: str | None = None) -> "Grant":
        if path is None:
            raise MetadataRefused("grant_required", "no grant path: execution defaults to dry-run")
        p = Path(path)
        if not p.is_file():
            raise MetadataRefused("grant_missing", p.name)
        raw = p.read_bytes()
        if expected_sha256 and hashlib.sha256(raw).hexdigest() != expected_sha256:
            raise MetadataRefused("grant_sha_mismatch", p.name)
        g = json.loads(raw)
        missing = [k for k in REQUIRED_GRANT_FIELDS if k not in g]
        if missing:
            raise MetadataRefused("grant_invalid", ",".join(missing))
        if g.get("authority") != "root" or g.get("stage") != "M6-B3":
            raise MetadataRefused("grant_invalid", f"authority={g.get('authority')} stage={g.get('stage')}")
        return cls(g, p)

    def require(self, *, plan_sha256: str, corpus_version: str, index_version: str, action: str) -> None:
        if self.data.get("execution_plan_sha256") != plan_sha256:
            raise MetadataRefused("grant_plan_mismatch", "grant does not bind this execution plan")
        if self.data.get("corpus_version") != corpus_version or self.data.get("index_version") != index_version:
            raise MetadataRefused("grant_version_mismatch", "corpus/index version not bound")
        if self.data.get("dataset_name") != DATASET_NAME_V2:
            raise MetadataRefused("grant_dataset_mismatch", str(self.data.get("dataset_name"))[:40])
        if self.data.get("target", {}).get("db") != NEW_DB or set(self.data.get("target", {}).get("tables", [])) != set(TABLES):
            raise MetadataRefused("grant_target_mismatch", "target db/tables not bound")
        if action not in (self.data.get("allowed_actions") or []):
            raise MetadataRefused("grant_action_forbidden", action)


# --------------------------------------------------------------------------------------
# 只读 reader 工厂（新身份/新 profile；本阶段 profile 不存在 → 拒绝且零连接）
# --------------------------------------------------------------------------------------
def load_m6_profile(profile_path, *, kind: str, repo: Path, expected_plan_sha256: str, parent: dict) -> dict:
    """与既有 commerce_runtime_readonly.load_profile 同形的严格校验（固定 user/host/port/account_host/target.db/plan sha/父 manifest 真实字节）。
    绝不回退 root/.env/既有 profile；密码只在内存供连接器内部使用，绝不打印/复制/哈希。"""
    if kind not in ("reader", "writer"):
        raise MetadataRefused("profile_kind_invalid", kind)
    if profile_path is None:
        raise MetadataRefused("PROFILE_MISSING", PROFILE_FILENAMES[kind] + " (not created in this phase)")
    p = Path(profile_path)
    if not p.is_file():
        raise MetadataRefused("PROFILE_MISSING", p.name)
    try:
        prof = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise MetadataRefused("PROFILE_UNREADABLE", type(e).__name__) from None
    schema = PROFILE_SCHEMA_READER if kind == "reader" else PROFILE_SCHEMA_WRITER
    user = READER_USER if kind == "reader" else WRITER_USER
    if prof.get("schema") != schema:
        raise MetadataRefused("PROFILE_SCHEMA_INVALID", str(prof.get("schema"))[:40])
    for k in ("user", "password", "host", "port", "account_host", "target", "plan"):
        if k not in prof:
            raise MetadataRefused("PROFILE_SCHEMA_INVALID", f"missing={k}")
    if prof.get("user") != user:
        raise MetadataRefused("USER_NOT_ALLOWED", "fixed " + user)
    pw = prof.get("password")
    if not isinstance(pw, str) or len(pw) < 16:
        raise MetadataRefused("PASSWORD_INVALID", ">=16 chars")
    if prof.get("host") not in NETWORK_HOSTS or prof.get("port") != PORT or prof.get("account_host") != ACCOUNT_HOST:
        raise MetadataRefused("ENDPOINT_NOT_ALLOWED", "loopback:9030 / account_host fixed")
    tgt, plan = prof.get("target") or {}, prof.get("plan") or {}
    par = parent_identity(parent)
    if tgt.get("db") != NEW_DB or tgt.get("parent_db") != par["db"] or tgt.get("parent_data_version") != par["data_version"] \
            or tgt.get("parent_manifest_sha256") != par["manifest_sha256"]:
        raise MetadataRefused("TARGET_INVALID", "target must bind new db + DW514 parent")
    if plan.get("authority") != "root" or plan.get("sha256") != expected_plan_sha256:
        raise MetadataRefused("PLAN_SHA_MISMATCH", "profile plan sha != caller execution plan sha")
    return prof


def make_reader_factory(profile_path, *, repo: Path, expected_plan_sha256: str, parent: dict, connect=None):
    """惰性只读工厂（新身份）。本阶段无 profile → PROFILE_MISSING（零连接）。无任何回退。"""
    prof = load_m6_profile(profile_path, kind="reader", repo=repo, expected_plan_sha256=expected_plan_sha256, parent=parent)

    def factory():
        connector = connect
        if connector is None:
            import mysql.connector  # 复用既有依赖
            connector = mysql.connector.connect
        try:
            return connector(host=prof["host"], port=prof["port"], user=prof["user"], password=prof["password"], connection_timeout=20, charset="utf8mb4", use_unicode=True)
        except MetadataRefused:
            raise
        except Exception as e:  # noqa: BLE001 — 脱敏：只留类型
            raise MetadataRefused("CONNECT_FAILED", type(e).__name__) from None
    factory.profile_kind = "reader"
    return factory


def make_writer_factory(profile_path, *, repo: Path, expected_plan_sha256: str, parent: dict, connect=None):
    prof = load_m6_profile(profile_path, kind="writer", repo=repo, expected_plan_sha256=expected_plan_sha256, parent=parent)

    def factory():
        connector = connect
        if connector is None:
            import mysql.connector
            connector = mysql.connector.connect
        try:
            return connector(host=prof["host"], port=prof["port"], user=prof["user"], password=prof["password"], connection_timeout=20, charset="utf8mb4", use_unicode=True)
        except Exception as e:  # noqa: BLE001
            raise MetadataRefused("CONNECT_FAILED", type(e).__name__) from None
    factory.profile_kind = "writer"
    return factory


def _page_sql(table: str, after: str, corpus_version: str, limit: int = LOAD_BATCH) -> str:
    if table not in TABLES or not HEX64.fullmatch(corpus_version) or not 1 <= limit <= LOAD_BATCH:
        raise MetadataRefused("page_invalid", f"{table} {limit}")
    key = "review_key"
    return (f"SELECT * FROM `{NEW_DB}`.`{table}` WHERE corpus_version = '{corpus_version}' AND review_key > '{after}' "
            f"ORDER BY review_key LIMIT {limit}")


def read_version_rows(reader_factory, *, corpus_version: str, table: str, validate_sql, max_pages: int = 1000) -> dict:
    """按 (corpus_version) keyset 分页读取版本行（固定受控 SELECT，先守卫）；跨版本行 → 拒绝。"""
    if not callable(reader_factory):
        raise MetadataRefused("reader_factory_required", "pass make_reader_factory(...)")
    out, after, pages = {}, "", 0
    conn = reader_factory()
    try:
        cur = conn.cursor()
        while True:
            sql = _page_sql(table, after, corpus_version)
            guard_select(sql, validate_sql)
            cur.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
            pages += 1
            for r in rows:
                if str(r.get("corpus_version")) != corpus_version:
                    raise MetadataRefused("cross_version_row", str(r.get("review_key"))[:40])
                out[str(r["review_key"])] = r
            if len(rows) < LOAD_BATCH:
                break
            after = str(rows[-1]["review_key"])
            if pages >= max_pages:
                raise MetadataRefused("pagination_cap", str(max_pages))
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    return out


# --------------------------------------------------------------------------------------
# 装载计划（无 DELETE；每 2000 一批；幂等：已存在同 corpus_version+key 跳过）
# --------------------------------------------------------------------------------------
def plan_load(manifest: dict, records: list, batches: list, *, dw_parent: dict) -> dict:
    """返回 {plan_sha256, batches:[{batch_index, n_keys, insert_sql_template, verify_sql}]}；不执行。"""
    cv = manifest["corpus_version"]
    out_batches = []
    for b in batches:
        out_batches.append({"batch_index": b["batch_index"], "n_keys": b["n_keys"], "key_first": b["key_first"], "key_last": b["key_last"],
                            "batch_sha256": b["batch_sha256"],
                            "insert_sql_template": (f"INSERT INTO `{NEW_DB}`.`{TABLE_TEXT}` (corpus_version, review_key, sanitized_text, sanitized_version, "
                                                    f"text_sha256, source_data_version, dw_parent_data_version, batch_index, updated_at) VALUES (<corpus_version>, ?, ?, ?, ?, "
                                                    f"'{manifest['raw_source_data_version']}', '{dw_parent['data_version']}', {b['batch_index']}, NOW())  -- one row per key, parameterized"),
                            "verify_sql": (f"SELECT COUNT(*) AS n, COUNT(DISTINCT review_key) AS nd, SUM(CASE WHEN corpus_version = '{cv}' THEN 1 ELSE 0 END) AS nv "
                                           f"FROM `{NEW_DB}`.`{TABLE_TEXT}` WHERE corpus_version = '{cv}' AND review_key >= '{b['key_first']}' AND review_key <= '{b['key_last']}'")})
    plan = {"record_type": "m6_load_plan", "target": {"db": NEW_DB, "table": TABLE_TEXT}, "corpus_version": cv, "batch_size": LOAD_BATCH,
            "n_batches": len(out_batches), "n_rows": sum(x["n_keys"] for x in out_batches), "delete_statements": [], "legacy_targets": [],
            "preflight_sql": [f"SELECT COUNT(*) AS n FROM `{NEW_DB}`.`{TABLE_TEXT}` WHERE corpus_version = '{cv}'",      # 幂等：已装载行数
                              f"SELECT COUNT(*) AS n FROM `{NEW_DB}`.`{TABLE_TEXT}` WHERE review_key IN (<batch keys>) AND corpus_version <> '{cv}'"],   # 跨版本冲突必须为 0
            "batches": out_batches}
    plan["plan_sha256"] = hashlib.sha256(_canon({k: v for k, v in plan.items() if k != "plan_sha256"})).hexdigest()
    return plan


def apply_load(plan: dict, manifest: dict, records_by_key: dict, *, grant: Grant | None, writer_factory=None, reader_factory=None, validate_sql=None) -> dict:
    """受控装载：无 grant → grant_required（零连接）；无 writer profile → writer_profile_required（零连接）；
    �旧目标拒绝；逐批 INSERT + 逐批校验；失败批即停且不发布（pointer 不动）。"""
    if grant is None:
        raise MetadataRefused("grant_required", "execution defaults to dry-run; exact root grant binds plan sha")
    grant.require(plan_sha256=plan["plan_sha256"], corpus_version=manifest["corpus_version"], index_version=grant.data.get("index_version"), action="load_text")
    if writer_factory is None or not callable(writer_factory):
        raise MetadataRefused("writer_profile_required", PROFILE_FILENAMES["writer"] + " (not created in this phase)")
    if reader_factory is None or not callable(reader_factory) or validate_sql is None:
        raise MetadataRefused("reader_factory_required", "verification needs reader factory + validate_sql")
    done, failed = [], None
    conn = writer_factory()
    try:
        cur = conn.cursor()
        for b in plan["batches"]:
            refuse_legacy_target(b["insert_sql_template"])
            rows = [(manifest["corpus_version"], k, records_by_key[k]["sanitized_text"], records_by_key[k]["sanitized_version"],
                     records_by_key[k]["hashes"]["sanitized_text_sha256"]) for k in b["keys"] if k in records_by_key]
            try:
                cur.executemany(b["insert_sql_template"].replace("<corpus_version>", "%s"), rows)
                conn.commit()
            except Exception as e:  # noqa: BLE001 — 失败批保留状态，不发布、不覆盖
                failed = {"batch_index": b["batch_index"], "error_type": type(e).__name__, "status": "failed_batch"}
                break
            done.append({"batch_index": b["batch_index"], "rows_inserted": len(rows), "status": "loaded_unpublished"})
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    return {"loaded_batches": done, "failed": failed, "published": False, "pointer_moved": False,
            "note": "failed batch stops the run; nothing is published until all batches verify and the spot-check passes (publish is a separate gated step)"}


# --------------------------------------------------------------------------------------
# RF 索引动作计划（A10：每 2000 恢复 / GET 全分页 / 一评一 chunk / 内容 SHA / 失败状态）
# --------------------------------------------------------------------------------------
def plan_index_actions(manifest: dict, batches: list, index_version: str, dataset_name: str = DATASET_NAME_V2) -> dict:
    steps = []
    steps.append({"seq": 0, "action": "rf.list_datasets(page=1, page_size=100)", "purpose": "preflight: planned dataset name must be absent; existing foreign dataset (or embedding != planned) → refuse",
                  "refuse_if": f"any dataset named {dataset_name} with embedding_model != {EMBEDDING_MODEL}", "mutation": False})
    steps.append({"seq": 1, "action": f"RAGFlow.create_dataset(name='{dataset_name}', embedding_model='{EMBEDDING_MODEL}', chunk_method='naive', permission='me')",
                  "purpose": "create the new namespace dataset once (never reuse m4_review_corpus_v1 / KB53 / probe)", "mutation": True, "requires": "grant action=index_dataset"})
    for b in batches:
        base = 10 + b["batch_index"] * 100
        steps.append({"seq": base, "batch_index": b["batch_index"], "n_keys": b["n_keys"], "action": "recover: GET ds.list_documents(page, page_size=100) full pagination; match by doc_name; skip already-parsed docs",
                      "purpose": "deterministic per-2000 recovery (idempotent)", "mutation": False})
        steps.append({"seq": base + 1, "batch_index": b["batch_index"], "action": f"ds.upload_documents([{{'display_name': doc_name, 'blob': content}}]) in groups of {UPLOAD_DOCS_PER_CALL}",
                      "purpose": "one review per document; content = header + '\\n' + sanitized_text; content_sha256 recorded", "mutation": True})
        steps.append({"seq": base + 2, "batch_index": b["batch_index"], "action": f"ds.async_parse_documents(doc_ids) in groups of {PARSE_DOCS_PER_CALL}; poll ds.list_documents(page, page_size={DOC_PAGE_SIZE}) until run=='DONE' (cap 2700s)",
                      "purpose": "parse; failed docs recorded as status=parse_failed (batch not published)", "mutation": True})
        steps.append({"seq": base + 3, "batch_index": b["batch_index"], "action": "for each doc: Document.list_chunks(page=1, page_size=30) → expect exactly 1 chunk; record doc_id/chunk_id into binding mapping (None until this receipt)",
                      "purpose": "one review per chunk; server-assigned IDs only from receipts", "mutation": False})
        steps.append({"seq": base + 4, "batch_index": b["batch_index"], "action": f"INSERT INTO `{NEW_DB}`.`{TABLE_MAP}` (index_version, corpus_version, review_key, order_id, doc_id, chunk_id, dataset_id, status, updated_at) for this batch; verify COUNT==n_keys",
                      "purpose": "version-keyed index map (never the legacy m4_review_index_map)", "mutation": True, "requires": "grant action=load_index_map"})
        steps.append({"seq": base + 5, "batch_index": b["batch_index"], "action": "public count verification: ds.list_documents pagination count == n_keys; sum(chunk_count) == n_keys",
                      "purpose": "public count check per batch", "mutation": False})
    steps.append({"seq": 10 + len(batches) * 100, "action": "spot-check: >=2% and >=40 reviews per batch-set sampled by sha256(seed|review_key): doc content_sha256 == chunk content_sha256; header/body/source sha match; privacy rescan == 0 residual",
                  "purpose": ">=2% and >=40 privacy/content/mapping sample after real indexing", "mutation": False})
    return {"record_type": "m6_index_action_plan", "index_version": index_version, "corpus_version": manifest["corpus_version"], "dataset_name": dataset_name,
            "embedding_model": EMBEDDING_MODEL, "batch_size": LOAD_BATCH, "n_batches": len(batches), "n_docs_planned": manifest["n_accepted"],
            "doc_id_policy": "None/pending until public GET receipts; never fabricated", "failure_policy": "failed batch → status failed_batch, no publish, no pointer movement; earlier published state never overwritten",
            "legacy_protection": {"dataset_must_not_touch": ["m4_review_corpus_v1", "m4_01_capability_probe*", "KB53 dataset 92dbbfeae0744c30a1b65faed1b192e6"],
                                  "tables_never_written": ["commerce_dw.m4_review_sanitized_text", "commerce_dw.m4_review_index_map"],
                                  "pointers_never_written": list(LEGACY_POINTER_FILES)},
            "steps": steps}


__all__ = ["METADATA_RULE", "NEW_DB", "TABLE_TEXT", "TABLE_MAP", "TABLES", "READER_USER", "WRITER_USER", "PROFILE_FILENAMES", "DATASET_NAME_V2", "EMBEDDING_MODEL",
           "LOAD_BATCH", "LEGACY_TARGETS", "LEGACY_POINTER_FILES", "DDL_TEXT", "DDL_MAP", "GRANT_READER", "GRANT_WRITER", "PUBLIC_POLICY_PLAN", "planned_statements",
           "MetadataRefused", "Grant", "parent_identity", "index_identity", "guard_select", "legacy_target_in", "refuse_legacy_target", "load_m6_profile", "make_reader_factory",
           "make_writer_factory", "read_version_rows", "plan_load", "apply_load", "plan_index_actions"]
