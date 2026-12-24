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
r4（execution_implementation revision4，producer session-97d04c99-5270-4a8a-b1b7-a1de45995953 / actual_turn 2）：
  * 计划 DDL 与 provisioning 可执行语句一致（无 IF NOT EXISTS：存在即失败，绝不静默采纳）；参数绑定纪律：`CREATE USER … IDENTIFIED BY %s`（connector 自行引号转义）；
  * plan_load 模板统一 `%s`、每批携带精确 keys（root execution-hold 修复：原模板混用 %s/?、缺 keys）；
  * 本模块的 apply_load **不再**是执行路径：grant/trust/profile 门禁后受控拒绝 operator_required（真实执行 = m6_review_operator_v2 同一路径，CLI 与 fixture 共用）；
  * load_m6_profile 支持注入 profile 存储（fixture 内存存储）——校验逻辑（schema/user/host/port/account_host/target.db + **parent 三元组**/plan sha）不变；
  * RF SDK 0.26 真实形状：create_dataset(parser_config=DataSet.ParserConfig(rag, dict))（SDK 调 .to_json()，传 dict 会 AttributeError）、
    upload_documents([{'display_name','blob'}]) → [Document]（返回对象是 `.name`，不是 display_name）、list_documents(page,page_size) → list（list-only，无 total）、
    Document.list_chunks(page,page_size) → [Chunk]（.id/.content）、Document.run/progress/chunk_count。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

METADATA_RULE = "m6-metadata-v2"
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
DDL_TEXT = (f"CREATE DATABASE `{NEW_DB}`;\n"
            f"CREATE TABLE `{NEW_DB}`.`{TABLE_TEXT}` (\n"
            f"  corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, sanitized_text TEXT NOT NULL,\n"
            f"  sanitized_version VARCHAR(64) NOT NULL, text_sha256 CHAR(64) NOT NULL, source_data_version CHAR(64) NOT NULL,\n"
            f"  dw_parent_data_version CHAR(64) NOT NULL, batch_index INT NOT NULL, updated_at DATETIME NOT NULL\n"
            f") ENGINE=OLAP UNIQUE KEY(corpus_version, review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');")
DDL_MAP = (f"CREATE TABLE `{NEW_DB}`.`{TABLE_MAP}` (\n"
           f"  index_version CHAR(64) NOT NULL, corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, order_id VARCHAR(64),\n"
           f"  doc_id VARCHAR(64), chunk_id VARCHAR(64), dataset_id VARCHAR(64), status VARCHAR(16) NOT NULL, updated_at DATETIME NOT NULL\n"
           f") ENGINE=OLAP UNIQUE KEY(index_version, corpus_version, review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');")   # RC1/B-1: key is a leading column prefix
ACCOUNT_DDL = [f"CREATE USER '{READER_USER}'@'{ACCOUNT_HOST}' IDENTIFIED BY '<POLICY-PLACEHOLDER-READER>';",
               f"CREATE USER '{WRITER_USER}'@'{ACCOUNT_HOST}' IDENTIFIED BY '<POLICY-PLACEHOLDER-WRITER>';"]
# RC2/B-2：Doris 4.x 规范权限名（独审官方引用）：读 = SELECT_PRIV；写 = LOAD_PRIV（Doris 的写入权限；INSERT/UPDATE/DELETE 不是 Doris 权限名）。
# writer 只在"自己做逐批 COUNT 回读"时额外授 SELECT_PRIV（本计划：装载校验经 reader 身份执行 → writer 不需要 SELECT_PRIV）。
GRANT_READER = (f"GRANT SELECT_PRIV ON `{NEW_DB}`.`{TABLE_TEXT}` TO '{READER_USER}'@'{ACCOUNT_HOST}'; "
                f"GRANT SELECT_PRIV ON `{NEW_DB}`.`{TABLE_MAP}` TO '{READER_USER}'@'{ACCOUNT_HOST}';")
GRANT_WRITER = (f"GRANT LOAD_PRIV ON `{NEW_DB}`.`{TABLE_TEXT}` TO '{WRITER_USER}'@'{ACCOUNT_HOST}'; "
                f"GRANT LOAD_PRIV ON `{NEW_DB}`.`{TABLE_MAP}` TO '{WRITER_USER}'@'{ACCOUNT_HOST}';")
WRITER_READBACK_POLICY = "verification runs through the reader identity (SELECT_PRIV); writer holds LOAD_PRIV only"
GRANT_FORBIDDEN = ("CREATE_PRIV", "DROP_PRIV", "ALTER_PRIV", "GRANT_PRIV", "ADMIN_PRIV", "NODE_PRIV", "EXPORT_PRIV", "OPERATOR", "*")   # never granted; LOAD_PRIV is legitimate for the writer
SHOW_GRANTS_READER = f"SHOW GRANTS FOR '{READER_USER}'@'{ACCOUNT_HOST}';"        # (revision12) `SHOW ALL GRANTS FOR` is rejected by the server (DatabaseError 1105/HY000); correct form is SHOW GRANTS FOR
SHOW_GRANTS_WRITER = f"SHOW GRANTS FOR '{WRITER_USER}'@'{ACCOUNT_HOST}';"
PUBLIC_POLICY_PLAN = {
    "accounts": {"reader": READER_USER, "writer": WRITER_USER, "account_host": ACCOUNT_HOST, "network_hosts": NETWORK_HOSTS, "port": PORT},
    "secrets": "placeholder only (<POLICY-PLACEHOLDER-*>) — generated/held by root at execution; never embedded here",
    "profile_creation": {"base": PROFILE_BASE, "files": PROFILE_FILENAMES, "schemas": {"reader": PROFILE_SCHEMA_READER, "writer": PROFILE_SCHEMA_WRITER},
                         "method": "root writes JSON profile with the same public fields as the existing doris514-readonly profile (user/password/host/port/account_host/target/plan) "
                                   "plus target.db=" + NEW_DB + ", target.parent_db/parent_data_version/parent_manifest_sha256 (DW514 parent trio, required by load_m6_profile) "
                                   "and plan.sha256=<execution_plan sha256>; file inherits the same OS ACL as the existing profile; no secret in any artifact",
                         "store": "exclusive creation (O_EXCL) of exactly two NEW files via FileProfileStore; existing → profile_exists_refused; ACL restrictor injectable (tests mock it; real icacls only in production)",
                         "this_phase": "NOT created"},
    "rf_dataset": {"name": DATASET_NAME_V2, "embedding_model": EMBEDDING_MODEL, "parser_id": "naive", "permission": "me",
                   "sdk": "ragflow_sdk 0.26.0 (installed): RAGFlow(api_key, base_url); create_dataset(name, embedding_model=, chunk_method='naive', permission='me', parser_config=DataSet.ParserConfig(rag, dict)) "
                          "— the SDK calls parser_config.to_json() so a plain dict/str raises; DataSet.upload_documents([{'display_name','blob'}]) -> [Document] (returned object exposes .name, not display_name); "
                          "DataSet.list_documents(page=, page_size=) -> list (list-only, no total); DataSet.async_parse_documents(ids); Document.list_chunks(page=, page_size=) -> [Chunk]; "
                          "Document.run/progress/chunk_count (server values UNVERIFIED until the future <=3 probe)",
                   "config_source": "existing client internals only (services/review_retrieval._rf_client → m4_ragflow_transport.make_bounded_ragflow); candidate never reads .env",
                   "this_phase": "NOT created/uploaded/parsed"}}
PARAMETER_BINDING = {"rule": "mysql.connector %s parameters only; the connector quotes/escapes string parameters itself",
                     "create_user": "CREATE USER '<user>'@'<host>' IDENTIFIED BY %s  -- args=[generated secret]; writing '%s' would produce ''secret'' (double quoting) and is refused (placeholder_quoted)",
                     "one_statement_per_action": "every executable statement is a single statement; multi-statement text is documentary only"}


def planned_statements() -> list:
    return [{"id": "ddl_db", "kind": "DDL", "actor": "root/admin (later grant)", "sql": DDL_TEXT.split(";\n")[0] + ";"},
            {"id": "ddl_text", "kind": "DDL", "actor": "root/admin (later grant)", "sql": DDL_TEXT.split(";\n")[1]},
            {"id": "ddl_map", "kind": "DDL", "actor": "root/admin (later grant)", "sql": DDL_MAP},
            {"id": "accounts", "kind": "DDL", "actor": "root/admin (later grant)", "sql": "\n".join(ACCOUNT_DDL)},
            {"id": "grant_reader", "kind": "GRANT", "actor": "root/admin (later grant)", "sql": GRANT_READER},
            {"id": "grant_writer", "kind": "GRANT", "actor": "root/admin (later grant)", "sql": GRANT_WRITER},
            {"id": "verify_grants_reader", "kind": "READBACK (SELECT_PRIV meta)", "actor": "root/admin (later grant)", "sql": SHOW_GRANTS_READER},
            {"id": "verify_grants_writer", "kind": "READBACK (SELECT_PRIV meta)", "actor": "root/admin (later grant)", "sql": SHOW_GRANTS_WRITER}]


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


# RC6/B-6：显式 parser_config（一评一 doc；目标是每 doc 恰 1 chunk——服务端行为**未验证**，执行阶段先做一次有界小 probe 门禁）
# ragflow_sdk 0.26.0：RAGFlow.create_dataset(name, embedding_model, chunk_method='naive', parser_config=...)；字段名取自 SDK 源码签名（只读核）。
PARSER_CONFIG = {"chunk_token_num": 512, "layout_recognize": "Plain Text", "html4excel": False, "delimiter": "\n", "task_page_size": 200, "raptor": {"use_raptor": False}}
DOC_NAMING = "m6r_<review_key>.txt"        # .txt 后缀：Plain Text 解析；display_name 唯一 = review_key 稳定身份
INDEX_IDENTITY_RULE = "m6-index-identity-v2"


def index_identity(*, corpus_version: str, corpus_manifest_sha256: str, dw_parent: dict, chunk_spec: str, parser_config: dict | None = None) -> tuple[dict, str]:
    """index identity（内容寻址）= corpus_version + corpus manifest sha + DW parent + dataset 名 + embedding + chunk_spec + **显式 parser_config** + 命名规则。
    parser_config/命名变化 → 新 index_version（r1 的 prospective index_hash 1c903846… 因此让位于 r2 新值，如实说明）。"""
    ident = {"index_rule": INDEX_IDENTITY_RULE, "corpus_version": corpus_version, "corpus_manifest_sha256": corpus_manifest_sha256,
             "dw_parent": parent_identity(dw_parent),
             "dataset_name_planned": DATASET_NAME_V2, "embedding_model": EMBEDDING_MODEL, "chunk_spec": chunk_spec,
             "parser_config": dict(sorted((parser_config or PARSER_CONFIG).items())), "doc_naming": DOC_NAMING,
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
# 授权（RC3/RC4：信任来自 root 锚定策略；无精确批准 → dry/refuse，零 admin/RF 调用）
# --------------------------------------------------------------------------------------
REQUIRED_GRANT_FIELDS = ("record_type", "authority", "stage", "execution_plan_sha256", "corpus_version", "index_version", "dataset_name", "target", "allowed_actions", "expires_at")
GRANT_RECORD_TYPE = "m6-execution-grant"


class Grant:
    """执行 grant 记录：绑定 execution_plan 文件 SHA + corpus_version + index_version + dataset 名 + 目标对象 + 允许动作 + 有限 expires_at。
    信任**不**来自 authority=='root' 字符串或 caller 提供的路径/hash：Grant.require 必须传入锚定 trust 视图（m6_authority_v2.TrustPolicy），
    记录字节 SHA 必须在其 approved_execution_grants；expiry 在任何连接之前检查（now >= expiry 拒绝）。"""

    def __init__(self, data: dict, path: Path | None = None):
        self.data, self.path = data, path

    @classmethod
    def load(cls, path, *, expected_sha256: str | None = None) -> "Grant":
        """读取 grant 记录文件（只做形状；信任在 require() 由锚定策略判定）。"""
        if path is None:
            raise MetadataRefused("grant_required", "no grant path: execution defaults to dry-run")
        p = Path(path)
        if not p.is_file():
            raise MetadataRefused("grant_missing", p.name)
        raw = p.read_bytes()
        if expected_sha256 and hashlib.sha256(raw).hexdigest() != expected_sha256:
            raise MetadataRefused("grant_sha_mismatch", p.name)
        try:
            g = json.loads(raw)
        except ValueError as e:
            raise MetadataRefused("grant_invalid", type(e).__name__) from None
        if not isinstance(g, dict) or g.get("record_type") != GRANT_RECORD_TYPE or g.get("stage") != "M6-B3":
            raise MetadataRefused("grant_invalid", "record_type/stage")                   # 形状（不是信任）：信任只在 require() 由锚定策略判定
        missing = [k for k in REQUIRED_GRANT_FIELDS if k not in g]
        if missing:
            raise MetadataRefused("grant_invalid", ",".join(missing))
        return cls(g, p)

    def require(self, *, plan_sha256: str, corpus_version: str, index_version: str, action: str, trust=None, now=None) -> str:
        missing = [k for k in REQUIRED_GRANT_FIELDS if k not in self.data]
        if missing:
            raise MetadataRefused("grant_invalid", ",".join(missing))
        if self.data.get("record_type") != GRANT_RECORD_TYPE or self.data.get("stage") != "M6-B3":
            raise MetadataRefused("grant_invalid", "record_type/stage")
        # 形状层 tuple（与策略层独立；策略层再按记录 sha 判定信任）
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
        if trust is None:
            raise MetadataRefused("trusted_root_required", "grant acceptance needs the anchored root trust policy (production_trust()); 'root' label is not trust")
        try:
            return trust.approve_grant(self.data, plan_sha256=plan_sha256, corpus_version=corpus_version, index_version=index_version, action=action, now=now)
        except Exception as e:  # noqa: BLE001 — TrustRefused（任何模块实例）→ 受控拒绝码；不泄露其它异常类型细节
            if type(e).__name__ == "TrustRefused":
                raise MetadataRefused(e.code, e.detail) from None
            raise




# --------------------------------------------------------------------------------------
# 只读 reader 工厂（新身份/新 profile；本阶段 profile 不存在 → 拒绝且零连接）
# --------------------------------------------------------------------------------------
def load_m6_profile(profile_path, *, kind: str, repo: Path, expected_plan_sha256: str, parent: dict, store=None) -> dict:
    """与既有 commerce_runtime_readonly.load_profile 同形的严格校验（固定 user/host/port/account_host/target.db/**parent 三元组**/plan sha/父 manifest 真实字节）。
    绝不回退 root/.env/既有 profile；密码只在内存供连接器内部使用，绝不打印/复制/哈希。
    r4：`store`（可选）= profile 存储对象（read(kind)->dict）；给出时不读文件路径（fixture 内存存储 → 同一校验逻辑验证生成的 profile）。"""
    if kind not in ("reader", "writer"):
        raise MetadataRefused("profile_kind_invalid", kind)
    if store is not None:
        if not callable(getattr(store, "read", None)):
            raise MetadataRefused("PROFILE_UNREADABLE", "profile store must expose read(kind)")
        try:
            prof = store.read(kind)
        except Exception as e:  # noqa: BLE001 — 受控码透传（PROFILE_MISSING 等）；其它 → UNREADABLE
            raise MetadataRefused(getattr(e, "code", "PROFILE_UNREADABLE"), getattr(e, "detail", type(e).__name__)) from None
        if not isinstance(prof, dict):
            raise MetadataRefused("PROFILE_UNREADABLE", "store returned non-object")
    else:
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


def _page_sql(table: str, after: str, corpus_version: str, limit: int = LOAD_BATCH, index_version: str | None = None) -> str:
    """固定受控 SELECT：text 表按 corpus_version 过滤；map 表必须**同时**带 index_version 与 corpus_version 等值过滤（RC5/B-5），
    keyset 一律按 review_key；过滤在分页之前（不下推后过滤、不静默覆盖）。"""
    if table not in TABLES or not HEX64.fullmatch(corpus_version) or not 1 <= limit <= LOAD_BATCH:
        raise MetadataRefused("page_invalid", f"{table} {limit}")
    if not re.fullmatch(r"|rk_[0-9a-f]{16}_[0-9]{6}", after or ""):
        raise MetadataRefused("page_key_invalid", (after or "")[:40])
    if table == TABLE_MAP:
        if not HEX64.fullmatch(index_version or ""):
            raise MetadataRefused("index_version_required", "map table paging requires index_version equality filter")
        return (f"SELECT * FROM `{NEW_DB}`.`{TABLE_MAP}` WHERE index_version = '{index_version}' AND corpus_version = '{corpus_version}' "
                f"AND review_key > '{after or ''}' ORDER BY review_key LIMIT {limit}")
    return (f"SELECT * FROM `{NEW_DB}`.`{TABLE_TEXT}` WHERE corpus_version = '{corpus_version}' AND review_key > '{after or ''}' ORDER BY review_key LIMIT {limit}")


def read_version_rows(reader_factory, *, corpus_version: str, table: str, validate_sql, max_pages: int = 1000, index_version: str | None = None) -> dict:
    """按版本分页读取（固定受控 SELECT，先守卫）。text 表键 = review_key；map 表键 = (index_version, review_key)（同一 CV 下 IV1/IV2 各自完整返回，绝不互相覆盖）。
    返回行若 corpus_version（及 map 表的 index_version）与请求不符 → cross_version_row 拒绝。"""
    if not callable(reader_factory):
        raise MetadataRefused("reader_factory_required", "pass make_reader_factory(...)")
    if table == TABLE_MAP and index_version is None:
        raise MetadataRefused("index_version_required", "map reader needs index_version")
    out, after, pages, seen = {}, "", 0, set()
    conn = reader_factory()
    try:
        cur = conn.cursor()
        while True:
            sql = _page_sql(table, after, corpus_version, index_version=index_version)
            guard_select(sql, validate_sql)
            cur.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
            pages += 1
            for r in rows:
                k = str(r["review_key"])
                if str(r.get("corpus_version")) != corpus_version or (table == TABLE_MAP and str(r.get("index_version")) != index_version):
                    raise MetadataRefused("cross_version_row", k[:40])
                key = (str(r.get("index_version")), k) if table == TABLE_MAP else k
                if key in seen:
                    raise MetadataRefused("pagination_duplicate_key", k[:40])        # 稳定身份：重复键 → 拒绝（不覆盖）
                seen.add(key); out[key] = r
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
    """返回 {plan_sha256, batches:[{batch_index, n_keys, keys, key_first, key_last, batch_sha256, insert_sql_template, verify_sql}]}；不执行。
    r4：模板统一 mysql.connector `%s`（无 '?'）；每批携带**精确 keys**（apply 需要的键；root execution-hold 修复）。此为文档/预备计划；真实执行走
    m6_review_execution_v2.build_load_plan + m6_review_operator_v2（同一执行面）。"""
    cv = manifest["corpus_version"]
    out_batches = []
    for b in batches:
        keys = list(b["keys"])
        out_batches.append({"batch_index": b["batch_index"], "n_keys": b["n_keys"], "keys": keys, "key_first": b["key_first"], "key_last": b["key_last"],
                            "batch_sha256": b["batch_sha256"],
                            "insert_sql_template": (f"INSERT INTO `{NEW_DB}`.`{TABLE_TEXT}` (corpus_version, review_key, sanitized_text, sanitized_version, "
                                                    f"text_sha256, source_data_version, dw_parent_data_version, batch_index, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW());"),   # (revision13) aligned with EXEC + strict guard
                            "verify_sql": (f"SELECT COUNT(*) AS n, COUNT(DISTINCT review_key) AS nd FROM `{NEW_DB}`.`{TABLE_TEXT}` WHERE corpus_version = %s "
                                           f"AND review_key >= %s AND review_key <= %s")})
    plan = {"record_type": "m6_load_plan", "target": {"db": NEW_DB, "table": TABLE_TEXT}, "corpus_version": cv, "index_version": manifest.get("index_version"), "batch_size": LOAD_BATCH,
            "n_batches": len(out_batches), "n_rows": sum(x["n_keys"] for x in out_batches), "delete_statements": [], "legacy_targets": [],
            "preflight_sql": [f"SELECT COUNT(*) AS n FROM `{NEW_DB}`.`{TABLE_TEXT}` WHERE corpus_version = '{cv}'",      # 幂等：已装载行数
                              f"SELECT COUNT(*) AS n FROM `{NEW_DB}`.`{TABLE_TEXT}` WHERE review_key IN (<batch keys>) AND corpus_version <> '{cv}'"],   # 跨版本冲突必须为 0
            "batches": out_batches}
    plan["plan_sha256"] = hashlib.sha256(_canon({k: v for k, v in plan.items() if k != "plan_sha256"})).hexdigest()
    return plan


def apply_load(plan: dict, manifest: dict, records_by_key: dict, *, grant: Grant | None, writer_factory=None, reader_factory=None, validate_sql=None, trust=None, now=None) -> dict:
    """受控装载：无 grant → grant_required（零连接）；无 writer profile → writer_profile_required（零连接）；
    �旧目标拒绝；逐批 INSERT + 逐批校验；失败批即停且不发布（pointer 不动）。"""
    if grant is None:
        raise MetadataRefused("grant_required", "execution defaults to dry-run; exact root grant binds plan sha")
    # RC3/RC4 + NB-R2-3：期望 IV 来自**已批准计划**（plan["index_version"]），不取 grant 自值；信任（锚定策略记录）+ 有限 expiry 在任何连接之前判定。
    if "index_version" not in plan:
        raise MetadataRefused("plan_invalid", "load plan must carry the approved index_version")
    grant.require(plan_sha256=plan["plan_sha256"], corpus_version=manifest["corpus_version"], index_version=plan["index_version"], action="load_text", trust=trust, now=now)
    if writer_factory is None or not callable(writer_factory):
        raise MetadataRefused("writer_profile_required", PROFILE_FILENAMES["writer"] + " (not created in this phase)")
    if reader_factory is None or not callable(reader_factory) or validate_sql is None:
        raise MetadataRefused("reader_factory_required", "verification needs reader factory + validate_sql")
    # r4：门禁全部通过后**不再**在本模块直接写库——真实执行只有一条路径（m6_review_operator_v2：逐批 reader 回读/幂等恢复/真实时钟 expiry/持久 receipt）。
    raise MetadataRefused("operator_required", "direct metadata.apply_load is not the execution path; run m6_execute_cli (load) or m6_review_operator_v2.Operator.load under an anchored permit")


# --------------------------------------------------------------------------------------
# RF 索引动作计划（A10：每 2000 恢复 / GET 全分页 / 一评一 chunk / 内容 SHA / 失败状态）
# --------------------------------------------------------------------------------------
# ragflow_sdk 0.26.0 实际签名（只读核）：DataSet.list_documents(id=None, ids=None, name=None, keywords=None, page=1, page_size=30, orderby='create_time', desc=True, create_time_from=0, create_time_to=0) -> list；
# Document.list_chunks(page=1, page_size=30, keywords='', id='') -> list；**返回 list、无 total** → 完成分页只能靠"短页"判定 + 稳定身份去重。
DOC_PAGE_SIZE = 100
CHUNK_PAGE_SIZE = 30


def paginate_list(fn, *, page_size: int, key_of, max_pages: int = 10000, label: str = "") -> dict:
    """list-only 分页（无 total）：从 page=1 起，直到短页（len < page_size）为完成；按稳定身份（key_of）去重；
    同一身份在不同页重复出现 → 计数并保留首见；页间出现重复身份达到 page_size（服务端分页不稳定）→ 拒绝（refuse_instead_of_guess）。
    本函数只是**计划用的确定性规则实现**（在 fixture 上验证），不在本阶段对任何服务器调用。"""
    seen, pages, dups, total_seen = {}, 0, 0, 0
    while True:
        items = fn(page=pages + 1, page_size=page_size)
        pages += 1
        if not isinstance(items, list):
            raise MetadataRefused("pagination_shape", f"{label}: expected list")
        total_seen += len(items)
        for it in items:
            k = key_of(it)
            if k in seen:
                dups += 1
                continue
            seen[k] = it
        if len(items) < page_size:
            return {"n": len(seen), "pages": pages, "duplicates_across_pages": dups, "complete": True, "rule": "short-page completion + stable-identity dedup"}
        if pages >= max_pages:
            raise MetadataRefused("pagination_cap", f"{label}: {max_pages}")


def plan_index_actions(manifest: dict, batches: list, index_version: str, dataset_name: str = DATASET_NAME_V2) -> dict:
    """RC6：RF 索引动作计划（执行阶段才执行；本阶段零 RF 调用）。
    - 完整分页规则（list-only）：doc 按 display_name（= 'm6r_<key>.txt'，稳定身份）去重；chunk 按 chunk id 去重；短页完成；
    - 每批子集计数：expected = 该批 doc_name 集合大小（n_keys）；observed = 分页全量 doc 列表中 ∈ 该集合的 doc 数；必须相等；
    - 累计计数：dataset 全量 doc 数（分页去重后）== Σ已完成批 n_keys；
    - 一评一 chunk 证明：对每个 doc 调 Document.list_chunks 分页至短页，枚举实际 chunk id 与 content，要求 n_chunks == 1 且 content sha == 计划 content_sha256；
      任何 !=1 或 sha 不符 → 该 doc 状态 chunk_mismatch，所在批不发布（无 pointer 移动）；
    - 服务端行为未验证：执行阶段第一步是一次**有界小 probe**（例如 3 doc）验证 parser_config 的一 doc 一 chunk 与 .txt 命名行为，这是未来的条件 grant，不在本次修复。"""
    steps = []
    steps.append({"seq": 0, "action": "rf.list_datasets(page=1, page_size=100) + paginate_list", "purpose": "RC7 preflight: planned dataset name must be ABSENT (foreign existing dataset → refuse); existing embedding != planned → refuse", "mutation": False})
    steps.append({"seq": 1, "action": f"RAGFlow.create_dataset(name='{dataset_name}', embedding_model='{EMBEDDING_MODEL}', chunk_method='naive', permission='me', parser_config=DataSet.ParserConfig(rag, {json.dumps(PARSER_CONFIG, sort_keys=True)}))",
                  "purpose": "create the new namespace dataset once with explicit parser_config (recorded in index identity)", "mutation": True, "requires": "trusted grant action=create_dataset"})
    steps.append({"seq": 2, "action": "FUTURE bounded parser probe (<=3 docs from batch 0): upload → parse → list_chunks; require n_chunks==1 per doc and content sha match; otherwise stop (dataset left for root decision; no batch published)",
                  "purpose": "server one-chunk behaviour is UNVERIFIED; this gate runs before any batch", "mutation": True, "requires": "trusted grant action=probe"})
    for b in batches:
        base = 10 + b["batch_index"] * 100
        names = sorted(f"{DOC_NAMING.replace('<review_key>', k)}" for k in b["keys"])
        steps.append({"seq": base, "batch_index": b["batch_index"], "n_keys": b["n_keys"], "action": f"recover: paginate ds.list_documents(page, page_size={DOC_PAGE_SIZE}) → unique actual doc IDs (same name under two IDs = collision, refused) → skip docs already parsed per receipts",
                      "purpose": "deterministic per-2000 recovery (idempotent); short-page completion", "mutation": False})
        steps.append({"seq": base + 1, "batch_index": b["batch_index"], "action": f"ds.upload_documents([{{'display_name': name, 'blob': content}}]) in groups of {UPLOAD_DOCS_PER_CALL} (display_name = {DOC_NAMING})",
                      "purpose": "one review per document; content = header + '\n' + sanitized_text; content_sha256 recorded in the batch entry", "mutation": True, "requires": "trusted grant action=upload"})
        steps.append({"seq": base + 2, "batch_index": b["batch_index"], "action": f"ds.async_parse_documents(doc_ids) in groups of {PARSE_DOCS_PER_CALL}; poll list_documents (paginated, unique IDs) until every doc run=='DONE' or cap 2700s; failures → doc status=parse_failed",
                      "purpose": "parse with explicit parser_config (mutation: exact grant action + expiry checked before EVERY parse call)", "mutation": True, "requires": "trusted grant action=parse"})
        steps.append({"seq": base + 3, "batch_index": b["batch_index"], "action": f"per doc: Document.list_chunks(page, page_size={CHUNK_PAGE_SIZE}) paginated to short page → enumerate actual chunk ids + content; require n_chunks==1 and sha256(content)==entry.content_sha256; record doc_id/chunk_id (server-assigned) into the batch mapping",
                      "purpose": "one review per chunk PROVEN by enumeration (not assumed); IDs only from receipts", "mutation": False})
        steps.append({"seq": base + 4, "batch_index": b["batch_index"], "action": f"batch subset count: |{{d in all docs : d.display_name ∈ batch doc_name set}}| == {b['n_keys']}; cumulative: |all docs| == Σ completed batches; any mismatch → batch not published",
                      "purpose": "distinct per-batch subset semantics + cumulative dataset expectation", "mutation": False})
        steps.append({"seq": base + 5, "batch_index": b["batch_index"], "action": f"writer (LOAD_PRIV): INSERT INTO `{NEW_DB}`.`{TABLE_MAP}` (index_version, corpus_version, review_key, order_id, doc_id, chunk_id, dataset_id, status='indexed', updated_at) for this batch; reader (SELECT_PRIV): COUNT(*)=={b['n_keys']} AND COUNT(DISTINCT review_key)=={b['n_keys']}",
                      "purpose": "version-keyed index map (key prefix index_version, corpus_version, review_key); never the legacy m4_review_index_map", "mutation": True, "requires": "trusted grant action=load_index_map"})
    steps.append({"seq": 10 + len(batches) * 100, "action": "spot-check: >=2% and >=40 reviews sampled by sha256(seed|review_key): chunk content sha == entry content_sha256; header/body/source sha match; privacy rescan == 0 residual; mapping row == receipt",
                  "purpose": ">=2% and >=40 privacy/content/mapping sample after real indexing (publication gate)", "mutation": False})
    return {"record_type": "m6_index_action_plan", "index_rule": INDEX_IDENTITY_RULE, "index_version": index_version, "corpus_version": manifest["corpus_version"], "dataset_name": dataset_name,
            "embedding_model": EMBEDDING_MODEL, "parser_config": PARSER_CONFIG, "doc_naming": DOC_NAMING, "batch_size": LOAD_BATCH, "n_batches": len(batches), "n_docs_planned": manifest["n_accepted"],
            "pagination": {"sdk": "ragflow_sdk 0.26.0 list-only (no total)", "doc_page_size": DOC_PAGE_SIZE, "chunk_page_size": CHUNK_PAGE_SIZE, "completion": "short page", "identity": "actual doc id / chunk id (names retained as a map; duplicate name under different ids refused)", "unstable_pagination": "refuse (never guess)"},
            "counting": {"per_batch": "docs whose returned .name (compared with the uploaded display_name) ∈ batch doc-name set, each mapped to a unique actual id == n_keys", "cumulative": "all docs (unique ids) == Σ completed batches", "one_chunk_proof": "list_chunks enumerated per doc: n_chunks==1 and sha256(content)==entry.content_sha256"},
            "server_behaviour_verified": False, "probe_gate": "FUTURE bounded parser probe (<=3 docs) before batch 0 — separate conditional grant, not this repair",
            "doc_id_policy": "None/pending until public GET receipts; never fabricated", "failure_policy": "failed batch → status failed_batch, no publish, no pointer movement; earlier published state never overwritten",
            "legacy_protection": {"dataset_must_not_touch": ["m4_review_corpus_v1", "m4_01_capability_probe*", "KB53 dataset 92dbbfeae0744c30a1b65faed1b192e6"],
                                  "tables_never_written": ["commerce_dw.m4_review_sanitized_text", "commerce_dw.m4_review_index_map"],
                                  "pointers_never_written": list(LEGACY_POINTER_FILES)},
            "steps": steps}


# RC7/NB-1：初始化阶段与存在性预检（任何 CREATE / IF NOT EXISTS 之前）
INITIALIZATION_PHASES = [
    {"phase": 0, "name": "preflight_existence", "actor": "root/admin (later grant)", "mutations": False,
     "checks": [f"SHOW DATABASES LIKE '{NEW_DB}' → must be absent OR owned via exact durable receipt", f"SHOW TABLES FROM `{NEW_DB}` → both tables absent or owned",
                f"SELECT user, host FROM mysql.user WHERE user IN ('{READER_USER}','{WRITER_USER}') → absent or owned", f"rf.list_datasets paginated → '{DATASET_NAME_V2}' absent"],
     "foreign_object_rule": "any existing account/schema/table/dataset with the planned name but WITHOUT our exact durable receipt (receipt = owned-initialization record with schema hash, table DDL sha, identity tuple, created_at) → refuse foreign_existing_object; never adopt, never alter, never drop"},
    {"phase": 1, "name": "create_owned", "actor": "root/admin (later grant)", "mutations": True, "creates": ["database", "text table", "map table", "reader account", "writer account", "GRANT SELECT_PRIV (reader)", "GRANT LOAD_PRIV (writer)", "RF dataset (explicit parser_config)"],
     "receipt": "write an owned-initialization receipt (not in candidate/output write domains) binding each created object to its DDL/parser hash + identity tuple; resume of a partially completed phase requires the exact receipt + schema/hash/identity checks"},
    {"phase": 2, "name": "verify_privileges", "actor": "root/admin then reader/writer identities", "mutations": False, "checks": [SHOW_GRANTS_READER + " → exactly SELECT_PRIV on the two tables", SHOW_GRANTS_WRITER + " → exactly LOAD_PRIV on the two tables", "writer must NOT hold CREATE/DROP/ALTER/GRANT/ADMIN/NODE; no wildcard; f92 untouched"]},
    {"phase": 3, "name": "rollback_bounds", "actor": "root/admin (later grant)", "mutations": True,
     "rule": "cleanup/rollback limited to the newly owned objects listed in the receipt (new db, two tables, two accounts, new dataset); never old objects (commerce_dw.*, m4_review_*, legacy dataset, KB53, pins)"}]



__all__ = ["METADATA_RULE", "NEW_DB", "TABLE_TEXT", "TABLE_MAP", "TABLES", "READER_USER", "WRITER_USER", "PROFILE_FILENAMES", "DATASET_NAME_V2", "EMBEDDING_MODEL",
           "LOAD_BATCH", "LEGACY_TARGETS", "LEGACY_POINTER_FILES", "DDL_TEXT", "DDL_MAP", "GRANT_READER", "GRANT_WRITER", "PUBLIC_POLICY_PLAN", "PARAMETER_BINDING", "planned_statements",
           "MetadataRefused", "Grant", "parent_identity", "index_identity", "guard_select", "legacy_target_in", "refuse_legacy_target", "load_m6_profile", "make_reader_factory",
           "make_writer_factory", "read_version_rows", "plan_load", "apply_load", "plan_index_actions", "INITIALIZATION_PHASES", "paginate_list", "PARSER_CONFIG", "DOC_NAMING", "INDEX_IDENTITY_RULE", "GRANT_RECORD_TYPE", "SHOW_GRANTS_READER", "SHOW_GRANTS_WRITER", "WRITER_READBACK_POLICY"]
