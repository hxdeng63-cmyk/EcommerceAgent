# -*- coding: utf-8 -*-
"""M6-B3 candidate r4: services/m6_review_provisioning_v2.py — root trust anchor resolution, provisioning driver, atomic/immutable publication. REVIEW CODE ONLY.

所有权：M6-B3 候选源 r4（producer session-97d04c99-5270-4a8a-b1b7-a1de45995953 / actual_turn 2）。本阶段**绝不**执行任何 DB/RF/profile 写；
不调用 engine.default_connection_factory（只在未来的精确初始化许可下、由 operator 的生产适配器懒构造后调用）。

IC5 信任根（r4 修订：去掉"代码钉死 anchor 文件 SHA"，消除 hash 环）：
  * 受保护 root 策略 docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json（不在任何作者写域）：
    trusted_repository_root 固定真实仓库根；execution_registry / release_registry 当前为 null → **拒绝一切真实新授权**；
    registry 相对路径必须留在 docs/implementation/runtime 且其**文件字节 SHA 来自 anchor**；记录按 canonical-record SHA 批准；
    caller 的 repo/path/hash 替换一律拒绝；无 FixtureTrust / 注入时钟的生产开关。
  * 信任 = **受保护文件 + 固定所有权/路径**（root-only 写域），**不是**密码学签名，也**不是**代码里的常量：
    代码若钉死 anchor 文件 SHA，则 root 激活 registry（修改 anchor）→ anchor SHA 变 → 必须改代码 → 计划(绑定代码 SHA)变 → registry(绑定计划)变 →
    anchor 再变 …… 死循环。r4 只核 schema/issuer/stage/trusted_repository_root/fixture_trust_allowed_in_production；anchor 演进仅 root、先归档旧字节再发新 scope。
    `ANCHOR_SHA256_AT_REVIEW` 仅作审阅时的见证值记录（报告用），**不**参与任何判定。
  * 候选从自身已审查模块/部署上下文推导真实仓库根（candidate_source_r4/services → … → docs → repo），并与 anchor 的 trusted_repository_root 比对；
    `--repo` 指向别的仓库 → repo_redirection_refused。
IC9 初始化驱动（仅未来精确初始化许可；r4 修订）：
  * admin 连接只能由既有 services.commerce_metric_expansion.engine.default_connection_factory **内部**提供（operator 生产适配器按文件路径装载 live 原件；
    本模块绝不直接读/打印/复制/hash .env 或 profile）；
  * 只建固定新库 + 两表 + 两用户；**一条 SQL 一个动作**（无多语句拼接）；`CREATE USER … IDENTIFIED BY %s`（**不加引号**：mysql.connector 对 str 参数
    自行加引号转义，写成 '%s' 会双重引号）；reader SELECT_PRIV / writer LOAD_PRIV；SHOW ALL GRANTS（Doris 表格形状：Privilege/DbName/TableName/IsGrantable）
    精确核；任何未知权限（含角色名）、通配符、GRANT OPTION、禁止权限 → 拒绝；
  * 秘密内部生成；**独占**创建恰两个新计划本地 profile（权限受限；ACL 限制器可注入 → 测试 mock，真实 icacls 只在生产）；
    profile.target 绑定 parent_db/parent_data_version/parent_manifest_sha256（metadata factory 必需）；错误脱敏；绝不覆盖既有凭据；无 f92 扩权/回退；
  * 外来已存在对象 → 拒绝；每个 mutation 前**真实时钟**重核 expiry；每动作持久化脱敏 attempt/partial receipt；owned receipt 需 root 采纳（不自claimed）。
IC7 发布目录：full64 版本身份或显式前缀冲突拒绝；独占 staging → 原子发布；同 full 版本 + 同字节幂等；不同 payload 不能覆盖既有发布；失败/部分写入保留旧 pin。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
from datetime import datetime, timezone
from pathlib import Path

PROV_RULE = "m6-provisioning-v4"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
# 受保护 root anchor：固定路径（相对真实仓库根）。r4：**不**在代码里钉死其文件 SHA（见模块说明的 hash 环分析）。
ANCHOR_REL = "docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json"
ANCHOR_SHA256 = "d857252eef3b2140f70718e50c3fae96556c79da5872b0ab4d76f58cb6a45dfb"   # = anchor file sha256 AT REVIEW TIME (documentary witness only; never compared)
ANCHOR_SHA256_AT_REVIEW = ANCHOR_SHA256
ANCHOR_SCHEMA = "m6-root-trust-anchor@1"
RUNTIME_DIR_REL = "docs/implementation/runtime"
REGISTRY_RECORD_TYPE_EXEC = "m6-execution-registry@1"
REGISTRY_RECORD_TYPE_REL = "m6-release-registry@1"
PERMIT_RECORD_TYPE = "m6-execution-grant"
AUTHORITY_RECORD_TYPE = "m6-release-authority"
ACTION_INITIALIZE = "initialize"
PLANNED_NEW_DB = "commerce_kb514_reviews_m6v1"
PLANNED_TABLES = ("m6_review_text_v2", "m6_review_index_map_v2")
READER_USER, WRITER_USER = "commerce_kb514_m6ro", "commerce_kb514_m6rw"
ACCOUNT_HOST = "172.20.0.1"
PROFILE_DIR_ENV = "LOCALAPPDATA"
PROFILE_DIR_SUB = "CommerceAgent"
PROFILE_FILES = {"reader": "doris514-m6-readonly.json", "writer": "doris514-m6-writer.json"}
PROFILE_SCHEMA = {"reader": "doris514-m6-readonly-profile@1", "writer": "doris514-m6-writer-profile@1"}
INIT_PHASES = ("permit", "preflight_existence", "create_owned", "verify_privileges", "write_profiles", "owned_receipt")
GRANT_FORBIDDEN = ("CREATE_PRIV", "DROP_PRIV", "ALTER_PRIV", "GRANT_PRIV", "ADMIN_PRIV", "NODE_PRIV", "EXPORT_PRIV", "OPERATOR", "*")
# Doris 规范权限名（任何不在表内的 Privilege 值——典型为角色名——一律视为 role/未知 → 拒绝）
DORIS_PRIVILEGES = frozenset({"ADMIN_PRIV", "GRANT_PRIV", "NODE_PRIV", "SELECT_PRIV", "LOAD_PRIV", "ALTER_PRIV", "CREATE_PRIV", "DROP_PRIV", "EXPORT_PRIV",
                              "SHOW_VIEW_PRIV", "CREATE_VIEW_PRIV", "CREATE_ROUTINE_PRIV", "ALTER_ROUTINE_PRIV", "EXECUTE_ROUTINE_PRIV", "WORKLOAD_GROUP_PRIV",
                              "DATABASE_BLOCK_PRIV", "SHOW_PROC_PRIV", "REPOSITORY_PRIV", "BLACKLIST_PRIV", "FILE_PRIV", "IMPERSONATE_PRIV"})
# `SHOW ALL GRANTS FOR '<user>'@'<host>'`（Doris 2.x/3.x/4.x 文档表格形状；dictionary cursor → dict 行；tuple 行按此列序位置映射）
SHOW_GRANTS_COLUMNS = ("UserIdent", "Grantor", "Privilege", "CatalogName", "DbName", "TableName", "TableNameList", "ColumnTableName", "ColumnName", "IsGrantable")


class ProvisioningRefused(Exception):
    def __init__(self, code: str, detail: str = "", context: dict | None = None):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail, self.context = code, str(detail)[:240], context or {}


def _canon(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def digest(obj) -> str:
    """canonical JSON SHA256（dict 时排除 `sha256`/`record_sha256` 两个自身 hash 键，与 m6_authority_v2.record_sha256 口径一致；非 dict 直接规范化）。"""
    body = obj if not isinstance(obj, dict) else {k: v for k, v in obj.items() if k not in ("sha256", "record_sha256")}
    return hashlib.sha256(_canon(body)).hexdigest()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def derived_repository_root() -> Path:
    """从本模块位置推导真实仓库根（candidate_source_r4/services → candidate_source_r4 → M6-B3 → implementation → docs → repo）。"""
    return Path(__file__).resolve().parents[5]


# ======================================================================================
# IC5：anchor 解析与 registry 装载（registries=None → 一切拒绝）
# ======================================================================================
class RootAnchor:
    def __init__(self, raw: dict, repo: Path, anchor_path: Path, *, anchor_file_sha256: str | None = None):
        self.raw, self.repo, self.path = raw, repo, anchor_path
        self.anchor_file_sha256 = anchor_file_sha256          # 见证值（报告用），不参与判定

    @property
    def trusted_repository_root(self) -> Path:
        return Path(str(self.raw.get("trusted_repository_root", ""))).resolve()

    def registry(self, kind: str) -> dict | None:
        """execution_registry / release_registry：null → None（调用方必须拒绝一切）。装载时核：路径在 runtime 目录内、文件字节 SHA == anchor 给出的 sha。"""
        rec = self.raw.get("execution_registry" if kind == "execution" else "release_registry")
        if rec is None:
            return None
        rel = str(rec.get("path", ""))
        p = (self.repo / rel).resolve(strict=False)
        rt = (self.repo / RUNTIME_DIR_REL).resolve(strict=False)
        if rt not in p.parents or not p.is_file():
            raise ProvisioningRefused("registry_path_invalid", "registry must be an existing file under docs/implementation/runtime")
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        if got != rec.get("sha256"):
            raise ProvisioningRefused("registry_sha_mismatch", f"{got[:12]} != anchor {str(rec.get('sha256'))[:12]}")
        body = json.loads(p.read_text(encoding="utf-8"))
        want_type = REGISTRY_RECORD_TYPE_EXEC if kind == "execution" else REGISTRY_RECORD_TYPE_REL
        if body.get("record_type") != want_type:
            raise ProvisioningRefused("registry_invalid", "record_type")
        records = body.get("records", [])
        if not isinstance(records, list):
            raise ProvisioningRefused("registry_invalid", "records must be a list")
        return {"path": rel, "sha256": got, "records": {str(r.get("sha256")): r for r in records}}

    def approve_record(self, kind: str, record: dict, *, now: datetime | None = None, extra_checks=None, require_tuple_keys=()) -> str:
        """记录按 canonical-record SHA 批准（排除 sha256/record_sha256）；registry tuple 逐键核（必须含 require_tuple_keys）；expiry 有限且用**真实时钟**（now 缺省 = 系统 UTC）。
        registries=None → registry_not_anchored。"""
        reg = self.registry(kind)
        if reg is None:
            raise ProvisioningRefused("registry_not_anchored", f"{kind} registry is null in the root anchor — nothing is approved now")
        sha = digest(record)
        rec = reg["records"].get(sha)
        if rec is None:
            raise ProvisioningRefused("record_not_approved", f"{sha[:12]} not in anchored {kind} registry")
        tup = rec.get("tuple")
        if not isinstance(tup, dict):
            raise ProvisioningRefused("registry_invalid", "registry record must carry a tuple")
        for k in require_tuple_keys:
            if k not in tup:
                raise ProvisioningRefused("record_tuple_unbound", f"anchored record tuple lacks required key {k}")
        for k, v in tup.items():
            if record.get(k) != v:
                raise ProvisioningRefused("record_tuple_mismatch", k)
        if extra_checks:
            extra_checks(rec)
        exp = rec.get("expires_at")
        if not isinstance(exp, str):
            raise ProvisioningRefused("expires_at_missing", "execution/release records are finite")
        try:
            d = datetime.fromisoformat(exp.replace("Z", "+00:00"))
        except ValueError:
            raise ProvisioningRefused("expires_at_malformed", "iso") from None
        if d.tzinfo is None:
            raise ProvisioningRefused("expires_at_naive", "tz required")
        cur = now if now is not None else utcnow()
        if cur.tzinfo is None:
            raise ProvisioningRefused("clock_naive", "clock must be timezone-aware")
        if cur.astimezone(timezone.utc) >= d.astimezone(timezone.utc):
            raise ProvisioningRefused("expired", exp)
        return sha


def load_root_anchor(requested_repo=None, *, anchor_path=None) -> RootAnchor:
    """生产解析：仓库根**从本模块推导**；`requested_repo` 若给出且不等于推导根 → repo_redirection_refused；
    核 schema/issuer/stage/trusted_repository_root/fixture_trust_allowed_in_production。**不**比较 anchor 文件 SHA（避免 code→anchor→registry→plan→code 环）；
    `anchor_path` 仅供合成测试注入临时 anchor（生产 CLI 永不传）。无 caller 策略/sha 替换。"""
    repo = derived_repository_root()
    if requested_repo is not None:
        try:
            rp = Path(str(requested_repo)).resolve(strict=True)
        except OSError:
            raise ProvisioningRefused("repo_redirection_refused", "requested repo does not exist") from None
        if rp != repo:
            raise ProvisioningRefused("repo_redirection_refused", f"--repo {str(rp)[-40:]} != derived repository root (anchor binds the real repository)")
    p = Path(anchor_path) if anchor_path is not None else repo / ANCHOR_REL
    if not p.is_file():
        raise ProvisioningRefused("anchor_missing", ANCHOR_REL)
    raw_bytes = p.read_bytes()
    try:
        raw = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise ProvisioningRefused("anchor_invalid", type(e).__name__) from None
    if raw.get("schema") != ANCHOR_SCHEMA or raw.get("issuer") != "root" or raw.get("stage") != "M6-B3":
        raise ProvisioningRefused("anchor_invalid", "schema/issuer/stage")
    if raw.get("fixture_trust_allowed_in_production") is not False:
        raise ProvisioningRefused("anchor_invalid", "fixture trust must be disallowed")
    a = RootAnchor(raw, repo, p, anchor_file_sha256=hashlib.sha256(raw_bytes).hexdigest())
    if a.trusted_repository_root != repo:
        raise ProvisioningRefused("anchor_repo_mismatch", "anchor trusted_repository_root != derived repository root")
    return a


# ======================================================================================
# IC9：初始化语句（一条 SQL 一个动作；参数绑定 %s；本阶段零执行）
# ======================================================================================
def _create_text_sql() -> str:
    return (f"CREATE TABLE `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[0]}` (corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, sanitized_text TEXT NOT NULL, "
            f"sanitized_version VARCHAR(64) NOT NULL, text_sha256 CHAR(64) NOT NULL, source_data_version CHAR(64) NOT NULL, dw_parent_data_version CHAR(64) NOT NULL, "
            f"batch_index INT NOT NULL, updated_at DATETIME NOT NULL) ENGINE=OLAP UNIQUE KEY(corpus_version, review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');")


def _create_map_sql() -> str:
    return (f"CREATE TABLE `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[1]}` (index_version CHAR(64) NOT NULL, corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, order_id VARCHAR(64), "
            f"doc_id VARCHAR(64), chunk_id VARCHAR(64), dataset_id VARCHAR(64), status VARCHAR(16) NOT NULL, updated_at DATETIME NOT NULL) ENGINE=OLAP UNIQUE KEY(index_version, corpus_version, review_key) "
            f"DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');")


# 可执行语句表：每项 = 一个动作一条语句；args 规范：[] 或 ["<secret>"]（由 connector 引号转义）
EXEC_STATEMENTS = {
    "create_db": {"kind": "DDL", "actor": "admin", "mutation": True, "sql": f"CREATE DATABASE `{PLANNED_NEW_DB}`;", "args": []},
    "create_text": {"kind": "DDL", "actor": "admin", "mutation": True, "sql": _create_text_sql(), "args": []},
    "create_map": {"kind": "DDL", "actor": "admin", "mutation": True, "sql": _create_map_sql(), "args": []},
    "create_user_reader": {"kind": "DDL", "actor": "admin", "mutation": True, "sql": f"CREATE USER '{READER_USER}'@'{ACCOUNT_HOST}' IDENTIFIED BY %s;", "args": ["<generated reader secret>"]},
    "create_user_writer": {"kind": "DDL", "actor": "admin", "mutation": True, "sql": f"CREATE USER '{WRITER_USER}'@'{ACCOUNT_HOST}' IDENTIFIED BY %s;", "args": ["<generated writer secret>"]},
    "grant_reader_text": {"kind": "GRANT", "actor": "admin", "mutation": True, "sql": f"GRANT SELECT_PRIV ON `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[0]}` TO '{READER_USER}'@'{ACCOUNT_HOST}';", "args": []},
    "grant_reader_map": {"kind": "GRANT", "actor": "admin", "mutation": True, "sql": f"GRANT SELECT_PRIV ON `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[1]}` TO '{READER_USER}'@'{ACCOUNT_HOST}';", "args": []},
    "grant_writer_text": {"kind": "GRANT", "actor": "admin", "mutation": True, "sql": f"GRANT LOAD_PRIV ON `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[0]}` TO '{WRITER_USER}'@'{ACCOUNT_HOST}';", "args": []},
    "grant_writer_map": {"kind": "GRANT", "actor": "admin", "mutation": True, "sql": f"GRANT LOAD_PRIV ON `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[1]}` TO '{WRITER_USER}'@'{ACCOUNT_HOST}';", "args": []},
    "show_grants_reader": {"kind": "READBACK", "actor": "admin", "mutation": False, "sql": f"SHOW ALL GRANTS FOR '{READER_USER}'@'{ACCOUNT_HOST}';", "args": []},
    "show_grants_writer": {"kind": "READBACK", "actor": "admin", "mutation": False, "sql": f"SHOW ALL GRANTS FOR '{WRITER_USER}'@'{ACCOUNT_HOST}';", "args": []},
}
MUTATION_ORDER = ("create_db", "create_text", "create_map", "create_user_reader", "create_user_writer",
                  "grant_reader_text", "grant_reader_map", "grant_writer_text", "grant_writer_map")
PREFLIGHT_STATEMENTS = {
    "db_exists": f"SHOW DATABASES LIKE '{PLANNED_NEW_DB}';",
    "tables_exist": f"SHOW TABLES FROM `{PLANNED_NEW_DB}`;",
    "users_exist": f"SELECT user, host FROM mysql.user WHERE user IN ('{READER_USER}','{WRITER_USER}');"}
EXPECTED_PRIVS = {"reader": {("SELECT_PRIV", t) for t in PLANNED_TABLES}, "writer": {("LOAD_PRIV", t) for t in PLANNED_TABLES}}
# 兼容旧名（文档/测试引用）：组合文本仅供 planned_statements 文档展示；**执行**只用 EXEC_STATEMENTS 的单语句
PLANNED_STATEMENTS = {k: v["sql"] for k, v in EXEC_STATEMENTS.items()}
GRANT_READER = EXEC_STATEMENTS["grant_reader_text"]["sql"] + " " + EXEC_STATEMENTS["grant_reader_map"]["sql"]
GRANT_WRITER = EXEC_STATEMENTS["grant_writer_text"]["sql"] + " " + EXEC_STATEMENTS["grant_writer_map"]["sql"]
SHOW_GRANTS_READER = EXEC_STATEMENTS["show_grants_reader"]["sql"]
SHOW_GRANTS_WRITER = EXEC_STATEMENTS["show_grants_writer"]["sql"]


def assert_connector_placeholders(sql: str, args: list) -> None:
    """mysql.connector 参数纪律：%s 个数 == len(args)；不得出现 '?'；`'%s'`（已加引号的占位）会双重引号 → 拒绝；一条语句（单个结尾分号）。"""
    if "?" in sql:
        raise ProvisioningRefused("placeholder_style", "only %s placeholders are allowed")
    if "'%s'" in sql or '"%s"' in sql:
        raise ProvisioningRefused("placeholder_quoted", "connector quotes string parameters itself; quoting the placeholder double-quotes the value")
    if sql.count("%s") != len(args):
        raise ProvisioningRefused("placeholder_count", f"{sql.count('%s')} placeholders != {len(args)} args")
    if sql.count(";") != 1 or not sql.rstrip().endswith(";"):
        raise ProvisioningRefused("one_statement_per_action", sql[:60])


# ---------------------------------------------------------------- Doris SHOW ALL GRANTS（表格形状）精确解析
def _grant_row_fields(row) -> dict | None:
    """dict 行（dictionary cursor）直接按列名；tuple/list 行按 SHOW_GRANTS_COLUMNS 位置映射；其它 → None。"""
    if isinstance(row, dict):
        return {k: row.get(k) for k in SHOW_GRANTS_COLUMNS if k in row} or None
    if isinstance(row, (list, tuple)):
        return {SHOW_GRANTS_COLUMNS[i]: row[i] for i in range(min(len(row), len(SHOW_GRANTS_COLUMNS)))}
    return None


def parse_show_grants(rows: list) -> dict:
    """Doris `SHOW ALL GRANTS` 表格行 → {(priv, table)} 集合 + 异常清单（wildcard/role/未知权限/GRANT OPTION/禁用权限必须为空）。
    行形状：{UserIdent, Grantor, Privilege, CatalogName, DbName, TableName, TableNameList, ColumnTableName, ColumnName, IsGrantable}（dictionary cursor）或同序 tuple。
    DbName/TableName 为 '*' → wildcard；Privilege 不在 Doris 规范权限表（典型为角色名）→ role/unknown；IsGrantable 为 true → grant option。"""
    privs, bad = set(), []
    for r in rows or []:
        f = _grant_row_fields(r)
        if f is None:
            bad.append("row_shape:" + type(r).__name__)
            continue
        priv = str(f.get("Privilege") or "").strip()
        db, tbl = str(f.get("DbName") or "").strip(), str(f.get("TableName") or "").strip()
        grantable = str(f.get("IsGrantable") or "").strip().lower()
        if "*" in db or "*" in tbl or "all privileges" in priv.lower():
            bad.append("wildcard:" + (priv or "*")[:40])
        if priv not in DORIS_PRIVILEGES:
            bad.append("role_or_unknown_privilege:" + priv[:60])
        if grantable in ("true", "1", "yes"):
            bad.append("grant_option:" + priv[:40])
        if priv in GRANT_FORBIDDEN:
            bad.append("forbidden:" + priv)
        for t in PLANNED_TABLES:
            if t in tbl:
                privs.add((priv, t))
    return {"privs": privs, "wildcards_or_roles": bad, "n_rows": len(rows or []), "shape": "doris_show_all_grants_table"}


def verify_privileges(reader_rows: list, writer_rows: list) -> dict:
    """精确核：reader == {SELECT_PRIV × 两表}，writer == {LOAD_PRIV × 两表}，无任何 wildcard/role/grant option，无禁止权限。"""
    out = {}
    for name, rows in (("reader", reader_rows), ("writer", writer_rows)):
        parsed = parse_show_grants(rows)
        if parsed["wildcards_or_roles"]:
            raise ProvisioningRefused("privilege_wildcard_or_role", f"{name}: {parsed['wildcards_or_roles'][:3]}")
        if parsed["privs"] != EXPECTED_PRIVS[name]:
            raise ProvisioningRefused("privilege_mismatch", f"{name}: {sorted(parsed['privs'])} != {sorted(EXPECTED_PRIVS[name])}")
        bad = [p for p, _ in parsed["privs"] if p in GRANT_FORBIDDEN]
        if bad:
            raise ProvisioningRefused("privilege_forbidden", f"{name}: {bad}")
        out[name] = sorted(parsed["privs"])
    return out


def generate_secret() -> str:
    return secrets.token_urlsafe(32)


def profile_path(kind: str, *, base_dir: Path) -> Path:
    return Path(base_dir) / PROFILE_DIR_SUB / PROFILE_FILES[kind]


def profile_body(kind: str, *, user: str, password: str, host: str, port: int, account_host: str, target: dict, plan_sha256: str) -> bytes:
    """profile JSON 字节（公开字段 + 密码仅在字节内；绝不进任何 receipt/日志）。target 必须含 parent_db/parent_data_version/parent_manifest_sha256。"""
    body = {"schema": PROFILE_SCHEMA[kind], "user": user, "password": password, "host": host, "port": port, "account_host": account_host, "target": dict(target),
            "plan": {"authority": "root", "sha256": plan_sha256}}
    return json.dumps(body, ensure_ascii=False, indent=1).encode("utf-8")


def profile_target(parent: dict) -> dict:
    """metadata factory（load_m6_profile）要求的 target 形状：新库 + 两表 + DW514 parent 三元组。"""
    par = {k: (parent or {}).get(k) for k in ("db", "data_version", "manifest_sha256")}
    if not all(par.values()) or not HEX64.fullmatch(str(par["manifest_sha256"])):
        raise ProvisioningRefused("parent_invalid", "profile target needs parent_db/parent_data_version/parent_manifest_sha256 from the approved plan")
    return {"db": PLANNED_NEW_DB, "tables": list(PLANNED_TABLES), "parent_db": par["db"], "parent_data_version": par["data_version"], "parent_manifest_sha256": par["manifest_sha256"]}


# ---------------------------------------------------------------- ACL 限制器（生产 = icacls；测试注入 mock，并如实计数）
def _icacls_restrict(p: Path) -> dict:
    """Windows：icacls <file> /inheritance:r /grant:r <user>:(R,W)（argv 数组，无 shell 拼接；失败 → 受控拒绝并删除半成品文件）。**只在生产 FileProfileStore 默认使用；测试必须 mock。**"""
    import getpass
    import subprocess
    user = getpass.getuser()
    argv = ["icacls", str(p), "/inheritance:r", "/grant:r", f"{user}:(R,W)"]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError) as e:
        p.unlink(missing_ok=True); raise ProvisioningRefused("profile_perm_failed", type(e).__name__) from None
    if r.returncode != 0:
        p.unlink(missing_ok=True); raise ProvisioningRefused("profile_perm_failed", f"icacls exit {r.returncode}")
    return {"mode": "windows_acl", "user": user}


def _posix_restrict(p: Path) -> dict:
    try:
        os.chmod(p, stat.S_IREAD | stat.S_IWRITE)
    except OSError as e:
        p.unlink(missing_ok=True); raise ProvisioningRefused("profile_perm_failed", type(e).__name__) from None
    return {"mode": "posix_0600"}


class FileProfileStore:
    """生产 profile 存储：恰两个已知私有文件，独占创建（O_EXCL；已存在 → profile_exists_refused，绝不覆盖），ACL 限制器可注入（默认：Windows icacls / POSIX 0600）。"""

    def __init__(self, base_dir: Path, *, acl_restrict=None):
        self.base_dir = Path(base_dir)
        self.acl_restrict = acl_restrict                      # None → 平台默认（真实 OS 调用；仅生产）
        self.calls = []

    def path_for(self, kind: str) -> Path:
        return profile_path(kind, base_dir=self.base_dir)

    def exists(self, kind: str) -> bool:
        return self.path_for(kind).is_file()

    def read(self, kind: str) -> dict:
        p = self.path_for(kind)
        if not p.is_file():
            raise ProvisioningRefused("PROFILE_MISSING", p.name)
        return json.loads(p.read_text(encoding="utf-8"))

    def write_exclusive(self, kind: str, body: bytes) -> str:
        p = self.path_for(kind)
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IREAD | stat.S_IWRITE)
        except FileExistsError:
            raise ProvisioningRefused("profile_exists_refused", p.name) from None
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(body)
        except OSError as e:
            p.unlink(missing_ok=True); raise ProvisioningRefused("profile_write_failed", type(e).__name__) from None
        restrict = self.acl_restrict or (_icacls_restrict if os.name == "nt" else _posix_restrict)
        info = restrict(p)
        self.calls.append({"op": "write_exclusive", "kind": kind, "file": p.name, "acl": info.get("mode") if isinstance(info, dict) else type(info).__name__})
        return str(p)


class MemoryProfileStore:
    """SYNTHETIC fixture 存储（内存；零 OS 文件、零 ACL 子进程；calls 如实记录供测试计数）。"""

    def __init__(self):
        self.bodies: dict[str, bytes] = {}
        self.calls = []

    def path_for(self, kind: str) -> str:
        return f"memory://CommerceAgent/{PROFILE_FILES[kind]}"

    def exists(self, kind: str) -> bool:
        return kind in self.bodies

    def read(self, kind: str) -> dict:
        if kind not in self.bodies:
            raise ProvisioningRefused("PROFILE_MISSING", PROFILE_FILES[kind])
        return json.loads(self.bodies[kind].decode("utf-8"))

    def write_exclusive(self, kind: str, body: bytes) -> str:
        if kind in self.bodies:
            raise ProvisioningRefused("profile_exists_refused", PROFILE_FILES[kind])
        self.bodies[kind] = body
        self.calls.append({"op": "write_exclusive", "kind": kind, "file": PROFILE_FILES[kind], "acl": "memory"})
        return self.path_for(kind)


class MemoryReceiptStore:
    """SYNTHETIC receipt 存储（内存）。"""

    def __init__(self):
        self.items: dict[str, list] = {}
        self.calls = []

    def append(self, name: str, obj: dict) -> int:
        self.items.setdefault(name, []).append(obj); self.calls.append(name)
        return len(self.items[name]) - 1

    def list(self, name: str) -> list:
        return list(self.items.get(name, []))


def write_profile_exclusive(kind: str, *, base_dir: Path, user: str, password: str, host: str, port: int, account_host: str, target: dict, plan_sha256: str, acl_restrict=None) -> Path:
    """兼容入口：独占创建新 profile（经 FileProfileStore）；已存在 → profile_exists_refused（绝不覆盖）；ACL 限制器可注入（测试 mock）。"""
    store = FileProfileStore(base_dir, acl_restrict=acl_restrict)
    return Path(store.write_exclusive(kind, profile_body(kind, user=user, password=password, host=host, port=port, account_host=account_host, target=target, plan_sha256=plan_sha256)))


def run_provisioning(*, permit, anchor: RootAnchor, admin_exec, parent: dict, profile_store, now: datetime | None = None,
                     now_fn=None, receipt_store=None, log: list | None = None) -> dict:
    """未来精确初始化许可下的有界驱动（本阶段**不调用**；测试用 fake admin + MemoryProfileStore + mock ACL）。
    admin_exec(sql, args) 由 operator 生产适配器从 engine.default_connection_factory() 连接的 cursor 提供（dictionary 行）；每个 mutation 前**真实时钟**重核 permit expiry。
    顺序：permit（锚定 execution registry 记录，动作 'initialize'）→ preflight（外来对象拒绝）→ create_owned（一条 SQL 一个动作；无 IF NOT EXISTS）→ verify_privileges
    → write_profiles（独占；target 绑定 parent 三元组）→ owned receipt（待 root 采纳）。每动作 attempt 写入 receipt_store（脱敏：无秘密）。"""
    log = log if log is not None else []
    now_fn = now_fn or utcnow                              # now_fn = the clock used ONLY for expiry gating (production: system UTC)
    if permit is None:
        raise ProvisioningRefused("permit_required", "provisioning only under a future exact initialization permit")
    if not isinstance(permit, dict) or permit.get("record_type") != PERMIT_RECORD_TYPE:
        raise ProvisioningRefused("permit_invalid", "record_type")
    tgt = profile_target(parent)                                   # metadata factory 必需的 parent 三元组（缺 → parent_invalid）
    steps, attempts = [], []

    def _need_initialize(rec):
        if ACTION_INITIALIZE not in (rec.get("allowed_actions") or []):
            raise ProvisioningRefused("permit_action_forbidden", "the anchored permit does not allow 'initialize'")
    cur = now_fn() if now is None else now
    anchor.approve_record("execution", permit, now=cur, extra_checks=_need_initialize)
    steps.append({"phase": "permit", "status": "ok", "at": cur.isoformat()}); log.append(("permit", "ok"))

    def _gate():                                                   # 每个 mutation 前：真实时钟重核 expiry + 动作
        c = now_fn()
        anchor.approve_record("execution", permit, now=c, extra_checks=_need_initialize)
        return c

    def _attempt(key, fn):
        st = {"action": key, "at": utcnow().isoformat(), "status": "started"}
        attempts.append(st)
        try:
            out = fn()
            st["status"] = "ok"
            return out
        except Exception as e:  # noqa: BLE001 — 脱敏：只留类型/受控码
            st["status"] = "failed"; st["error"] = getattr(e, "code", type(e).__name__)
            raise
    try:
        db_rows = _attempt("preflight.db_exists", lambda: admin_exec(PREFLIGHT_STATEMENTS["db_exists"], []))
        tbl_rows = _attempt("preflight.tables_exist", lambda: admin_exec(PREFLIGHT_STATEMENTS["tables_exist"], []))
        usr_rows = _attempt("preflight.users_exist", lambda: admin_exec(PREFLIGHT_STATEMENTS["users_exist"], []))
        if db_rows or tbl_rows or usr_rows:
            raise ProvisioningRefused("foreign_existing_object", f"db={len(db_rows)} tables={len(tbl_rows)} users={len(usr_rows)} exist without an adopted owned receipt")
        steps.append({"phase": "preflight_existence", "status": "clean", "at": utcnow().isoformat()}); log.append(("preflight", "clean"))
        rpw, wpw = generate_secret(), generate_secret()
        secrets_by_action = {"create_user_reader": rpw, "create_user_writer": wpw}
        for key in MUTATION_ORDER:
            spec = EXEC_STATEMENTS[key]
            args = [secrets_by_action[key]] if key in secrets_by_action else []
            assert_connector_placeholders(spec["sql"], args)
            _gate()
            _attempt(key, lambda s=spec["sql"], a=args: admin_exec(s, a))
            steps.append({"phase": "create_owned", "object": key, "status": "created", "at": utcnow().isoformat()}); log.append(("create", key))
        priv = _attempt("verify_privileges", lambda: verify_privileges(admin_exec(EXEC_STATEMENTS["show_grants_reader"]["sql"], []), admin_exec(EXEC_STATEMENTS["show_grants_writer"]["sql"], [])))
        steps.append({"phase": "verify_privileges", "status": "ok", "privileges": priv, "at": utcnow().isoformat()}); log.append(("verify_privileges", "ok"))
        _gate()
        written = {}
        for kind, user, pw in (("reader", READER_USER, rpw), ("writer", WRITER_USER, wpw)):
            body = profile_body(kind, user=user, password=pw, host="127.0.0.1", port=9030, account_host=ACCOUNT_HOST, target=tgt, plan_sha256=permit.get("execution_plan_sha256", ""))
            written[kind] = _attempt(f"write_profile.{kind}", lambda k=kind, b=body: profile_store.write_exclusive(k, b))
        steps.append({"phase": "write_profiles", "status": "ok", "files": [PROFILE_FILES["reader"], PROFILE_FILES["writer"]]}); log.append(("write_profiles", "ok"))
    except ProvisioningRefused as e:
        failure = {"code": e.code, "detail": e.detail, "steps": steps, "attempts": attempts, "at": utcnow().isoformat()}
        if receipt_store is not None:
            receipt_store.append("provisioning_attempt_failed", {**failure, "permit_sha256": digest(permit), "status": "provisioning_failed"})
        e.context = {**failure, "status": "provisioning_failed", "profile_store_calls": getattr(profile_store, "calls", [])}
        raise
    except Exception as e:  # noqa: BLE001 — connector/OS 异常 → 受控码（脱敏：仅类型）；partial attempts 已持久化
        failure = {"code": "statement_failed", "detail": f"{attempts[-1]['action'] if attempts else '?'}:{type(e).__name__}", "steps": steps, "attempts": attempts, "at": utcnow().isoformat()}
        if receipt_store is not None:
            receipt_store.append("provisioning_attempt_failed", {**failure, "permit_sha256": digest(permit), "status": "provisioning_failed"})
        raise ProvisioningRefused(failure["code"], failure["detail"], context={**failure, "status": "provisioning_failed", "profile_store_calls": getattr(profile_store, "calls", [])}) from None
    receipt = {"record_type": "m6-owned-initialization-receipt@2", "objects": {"db": PLANNED_NEW_DB, "tables": list(PLANNED_TABLES), "users": [READER_USER, WRITER_USER]},
               "ddl_sha256": {k: digest(EXEC_STATEMENTS[k]["sql"]) for k in MUTATION_ORDER}, "target": tgt, "plan_sha256": permit.get("execution_plan_sha256"),
               "permit_sha256": digest(permit), "at": utcnow().isoformat(), "adoption": "PENDING ROOT ADOPTION — this receipt does not self-claim ownership"}
    if receipt_store is not None:
        receipt_store.append("owned_initialization", receipt)
    return {"status": "provisioned_pending_root_adoption", "steps": steps, "attempts": attempts, "receipt": receipt, "receipt_sha256": digest(receipt),
            "profiles": [PROFILE_FILES["reader"], PROFILE_FILES["writer"]], "profile_store_calls": getattr(profile_store, "calls", [])}


# ======================================================================================
# IC7：发布目录（full64 身份；独占 staging；原子发布；不可覆盖）
# ======================================================================================
def publish_version_dir(release_root: Path, *, kind: str, full_version: str, files: dict, pointer_name: str = "pointer.json") -> dict:
    """files: {name: bytes}。目录 = versions/<kind>__<full64>/；staging = .staging-<full64>-<token> 独占创建 → fsync → 原子 rename；
    目标已存在：同 full 版本 + 同字节 → 幂等 ok；不同字节 → version_dir_immutable 拒绝（绝不覆盖）；前缀（8 位）相同但 full 不同 → prefix_collision 拒绝。
    失败/部分写入：清理 staging，旧目录/旧 pin 保留。"""
    if not HEX64.fullmatch(full_version or ""):
        raise ProvisioningRefused("version_invalid", "full 64hex version identity required")
    root = Path(release_root); vdir = root / "versions" / f"{kind}__{full_version}"
    for existing in (root / "versions").glob(f"{kind}__*") if (root / "versions").is_dir() else []:
        other = existing.name.split("__", 1)[1] if "__" in existing.name else existing.name
        if other != full_version and (other.startswith(full_version[:8]) or full_version.startswith(other[:8])):
            raise ProvisioningRefused("prefix_collision", f"{existing.name} shares the 8-char prefix with the requested version (full64 identity required)")
    if vdir.exists():
        same = all((vdir / n).is_file() and (vdir / n).read_bytes() == b for n, b in files.items()) and len(list(vdir.iterdir())) == len(files)
        if same:
            return {"status": "idempotent_same_bytes", "dir": str(vdir)}
        raise ProvisioningRefused("version_dir_immutable", "a published version directory cannot be overwritten with different bytes")
    (root / "versions").mkdir(parents=True, exist_ok=True)
    staging = root / "versions" / f".staging-{kind}__{full_version}-{secrets.token_hex(4)}"
    staging.mkdir(exist_ok=False)
    try:
        for n, b in files.items():
            if not isinstance(b, (bytes, bytearray)):
                raise TypeError("file payloads must be bytes")
            fp = staging / n
            with open(fp, "wb") as f:
                f.write(b); f.flush(); os.fsync(f.fileno())
        os.replace(staging, vdir)                                  # 原子（同卷）
    except Exception:
        for p in staging.rglob("*") if staging.exists() else []:
            p.unlink()
        if staging.exists():
            staging.rmdir()
        raise
    return {"status": "published", "dir": str(vdir)}


__all__ = ["PROV_RULE", "ANCHOR_REL", "ANCHOR_SHA256", "ANCHOR_SHA256_AT_REVIEW", "PLANNED_NEW_DB", "PLANNED_TABLES", "READER_USER", "WRITER_USER", "PROFILE_FILES", "INIT_PHASES",
           "EXEC_STATEMENTS", "MUTATION_ORDER", "PLANNED_STATEMENTS", "PREFLIGHT_STATEMENTS", "SHOW_GRANTS_COLUMNS", "DORIS_PRIVILEGES",
           "ProvisioningRefused", "derived_repository_root", "utcnow", "RootAnchor", "load_root_anchor", "assert_connector_placeholders", "parse_show_grants", "verify_privileges",
           "generate_secret", "profile_body", "profile_target", "FileProfileStore", "MemoryProfileStore", "MemoryReceiptStore", "write_profile_exclusive",
           "run_provisioning", "publish_version_dir", "digest"]
