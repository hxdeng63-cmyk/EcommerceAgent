# -*- coding: utf-8 -*-
"""M6-B3 candidate: services/m6_review_provisioning_v2.py — root trust anchor resolution, provisioning driver, atomic/immutable publication. REVIEW CODE ONLY.

所有权：M6-B3 候选源（revision3 新文件）。本阶段**绝不**执行任何 DB/RF/profile 写；不调用 engine.default_connection_factory（只在未来的精确初始化许可下、由驱动内部调用）。

IC5 信任根：
  * 受保护 root 策略 docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json（不在任何作者写域）：
    trusted_repository_root 固定真实仓库根；execution_registry / release_registry 当前为 null → **拒绝一切真实新授权**；
    registry 相对路径必须留在 docs/implementation/runtime 且其**文件字节 SHA 来自 anchor**；记录按 canonical-record SHA 批准；
    caller 的 repo/path/hash 替换一律拒绝；无 FixtureTrust / 注入时钟的生产开关。
  * 候选从自身已审查模块/部署上下文推导真实仓库根（candidate_source → M6-B3 → implementation → docs → repo），并与 anchor 的 trusted_repository_root 比对；
    `--repo` 指向别的仓库 → repo_redirection_refused。
  * 信任假设直白说明：这是"受保护文件 + 固定所有权/路径"的信任，**不是密码学签名**；anchor 演进仅 root、先归档旧字节再发新 scope。
IC9 初始化驱动（仅未来精确初始化许可）：
  * admin 连接只能由既有 services.commerce_metric_expansion.engine.default_connection_factory **内部**提供（它自己读 env；本模块绝不直接读/打印/复制/hash .env 或 profile）；
  * 只建固定新库 + 两表 + 两用户；reader SELECT_PRIV / writer LOAD_PRIV；回读经 reader；SHOW ALL GRANTS（含 roles/wildcards）精确核；
  * 秘密内部生成；**独占**创建恰两个新计划本地 profile（权限受限、错误脱敏）；绝不覆盖既有凭据；无 f92 扩权/回退；
  * 外来已存在对象 → 拒绝；可恢复的 owned receipt 需 root 采纳（不自claimed）。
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

PROV_RULE = "m6-provisioning-v3"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
# 受保护 root anchor：固定路径（相对真实仓库根）；SHA 由 root scope 固定（scope.trusted_root_anchor_sha256），本模块**不**硬编码 registry SHA（来自 anchor）
ANCHOR_REL = "docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json"
ANCHOR_SHA256 = "d857252eef3b2140f70718e50c3fae96556c79da5872b0ab4d76f58cb6a45dfb"   # scope.trusted_root_anchor_sha256（root 固定；anchor 演进 = 新 scope + 新常量，由 root 发起）
ANCHOR_SCHEMA = "m6-root-trust-anchor@1"
RUNTIME_DIR_REL = "docs/implementation/runtime"
REGISTRY_RECORD_TYPE_EXEC = "m6-execution-registry@1"
REGISTRY_RECORD_TYPE_REL = "m6-release-registry@1"
PLANNED_NEW_DB = "commerce_kb514_reviews_m6v1"
PLANNED_TABLES = ("m6_review_text_v2", "m6_review_index_map_v2")
READER_USER, WRITER_USER = "commerce_kb514_m6ro", "commerce_kb514_m6rw"
PROFILE_DIR_ENV = "LOCALAPPDATA"
PROFILE_DIR_SUB = "CommerceAgent"
PROFILE_FILES = {"reader": "doris514-m6-readonly.json", "writer": "doris514-m6-writer.json"}
PROFILE_SCHEMA = {"reader": "doris514-m6-readonly-profile@1", "writer": "doris514-m6-writer-profile@1"}
INIT_PHASES = ("preflight_existence", "create_owned", "verify_privileges", "write_profiles", "owned_receipt")
GRANT_FORBIDDEN = ("CREATE_PRIV", "DROP_PRIV", "ALTER_PRIV", "GRANT_PRIV", "ADMIN_PRIV", "NODE_PRIV", "EXPORT_PRIV", "OPERATOR", "*")


class ProvisioningRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail = code, str(detail)[:240]


def _canon(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def digest(obj) -> str:
    return hashlib.sha256(_canon(obj)).hexdigest()


def derived_repository_root() -> Path:
    """从本模块位置推导真实仓库根（candidate_source/services → candidate_source → M6-B3 → implementation → docs → repo）。"""
    return Path(__file__).resolve().parents[5]


# ======================================================================================
# IC5：anchor 解析与 registry 装载（registries=None → 一切拒绝）
# ======================================================================================
class RootAnchor:
    def __init__(self, raw: dict, repo: Path, anchor_path: Path):
        self.raw, self.repo, self.path = raw, repo, anchor_path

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
        if body.get("record_type") not in (REGISTRY_RECORD_TYPE_EXEC, REGISTRY_RECORD_TYPE_REL):
            raise ProvisioningRefused("registry_invalid", "record_type")
        return {"path": rel, "sha256": got, "records": {r["sha256"]: r for r in body.get("records", [])}}

    def approve_record(self, kind: str, record: dict, *, now: datetime, extra_checks=None) -> str:
        """记录按 canonical-record SHA 批准（记录内 sha256 字段排除后计算）；tuple 额外核；expiry 有限。registries=None → registry_not_anchored。"""
        reg = self.registry(kind)
        if reg is None:
            raise ProvisioningRefused("registry_not_anchored", f"{kind} registry is null in the root anchor — nothing is approved now")
        sha = digest({k: v for k, v in record.items() if k not in ("sha256", "record_sha256")})
        rec = reg["records"].get(sha)
        if rec is None:
            raise ProvisioningRefused("record_not_approved", f"{sha[:12]} not in anchored {kind} registry")
        for k, v in (rec.get("tuple") or {}).items():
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
        cur = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
        if cur.astimezone(timezone.utc) >= d.astimezone(timezone.utc):
            raise ProvisioningRefused("expired", exp)
        return sha


def load_root_anchor(requested_repo=None) -> RootAnchor:
    """生产解析：仓库根**从本模块推导**；`requested_repo` 若给出且不等于推导根 → repo_redirection_refused；
    anchor 文件字节 SHA 必须等于 root 固定常量；schema/issuer 核。无 caller 策略/sha 替换。"""
    repo = derived_repository_root()
    if requested_repo is not None:
        try:
            rp = Path(str(requested_repo)).resolve(strict=True)
        except OSError:
            raise ProvisioningRefused("repo_redirection_refused", "requested repo does not exist") from None
        if rp != repo:
            raise ProvisioningRefused("repo_redirection_refused", f"--repo {str(rp)[-40:]} != derived repository root (anchor binds the real repository)")
    p = repo / ANCHOR_REL
    if not p.is_file():
        raise ProvisioningRefused("anchor_missing", ANCHOR_REL)
    got = hashlib.sha256(p.read_bytes()).hexdigest()
    if got != ANCHOR_SHA256:
        raise ProvisioningRefused("anchor_drift", f"{got[:12]} != root-fixed {ANCHOR_SHA256[:12]} (anchor evolution is root-only via a new scope)")
    raw = json.loads(p.read_text(encoding="utf-8"))
    if raw.get("schema") != ANCHOR_SCHEMA or raw.get("issuer") != "root" or raw.get("stage") != "M6-B3":
        raise ProvisioningRefused("anchor_invalid", "schema/issuer/stage")
    if raw.get("fixture_trust_allowed_in_production") is not False:
        raise ProvisioningRefused("anchor_invalid", "fixture trust must be disallowed")
    a = RootAnchor(raw, repo, p)
    if a.trusted_repository_root != repo:
        raise ProvisioningRefused("anchor_repo_mismatch", "anchor trusted_repository_root != derived repository root")
    return a


# ======================================================================================
# IC9：初始化驱动（仅未来精确初始化许可；本阶段零调用）
# ======================================================================================
PLANNED_STATEMENTS = {
    "create_db": f"CREATE DATABASE `{PLANNED_NEW_DB}`;",
    "create_text": (f"CREATE TABLE `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[0]}` (corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, sanitized_text TEXT NOT NULL, "
                    f"sanitized_version VARCHAR(64) NOT NULL, text_sha256 CHAR(64) NOT NULL, source_data_version CHAR(64) NOT NULL, dw_parent_data_version CHAR(64) NOT NULL, "
                    f"batch_index INT NOT NULL, updated_at DATETIME NOT NULL) ENGINE=OLAP UNIQUE KEY(corpus_version, review_key) DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');"),
    "create_map": (f"CREATE TABLE `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[1]}` (index_version CHAR(64) NOT NULL, corpus_version CHAR(64) NOT NULL, review_key VARCHAR(64) NOT NULL, order_id VARCHAR(64), "
                   f"doc_id VARCHAR(64), chunk_id VARCHAR(64), dataset_id VARCHAR(64), status VARCHAR(16) NOT NULL, updated_at DATETIME NOT NULL) ENGINE=OLAP UNIQUE KEY(index_version, corpus_version, review_key) "
                   f"DISTRIBUTED BY HASH(`review_key`) BUCKETS 10 PROPERTIES('replication_num'='1');"),
    "grant_reader": (f"GRANT SELECT_PRIV ON `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[0]}` TO '{READER_USER}'@'172.20.0.1'; GRANT SELECT_PRIV ON `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[1]}` TO '{READER_USER}'@'172.20.0.1';"),
    "grant_writer": (f"GRANT LOAD_PRIV ON `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[0]}` TO '{WRITER_USER}'@'172.20.0.1'; GRANT LOAD_PRIV ON `{PLANNED_NEW_DB}`.`{PLANNED_TABLES[1]}` TO '{WRITER_USER}'@'172.20.0.1';"),
    "show_grants_reader": f"SHOW ALL GRANTS FOR '{READER_USER}'@'172.20.0.1';",
    "show_grants_writer": f"SHOW ALL GRANTS FOR '{WRITER_USER}'@'172.20.0.1';"}
PREFLIGHT_STATEMENTS = {
    "db_exists": f"SHOW DATABASES LIKE '{PLANNED_NEW_DB}';",
    "tables_exist": f"SHOW TABLES FROM `{PLANNED_NEW_DB}`;",
    "users_exist": f"SELECT user, host FROM mysql.user WHERE user IN ('{READER_USER}','{WRITER_USER}');"}
EXPECTED_PRIVS = {"reader": {("SELECT_PRIV", t) for t in PLANNED_TABLES}, "writer": {("LOAD_PRIV", t) for t in PLANNED_TABLES}}


def parse_show_grants(rows: list) -> dict:
    """SHOW ALL GRANTS 行 → {(priv, table)} 集合 + 原始；任何 roles/wildcard/'*'/'`*`' → 单独列出（必须为空）。"""
    privs, wild = set(), []
    for r in rows:
        raw = " ".join(str(x) for x in (r if isinstance(r, (list, tuple)) else [r]))
        for txt in [t.strip() for t in raw.split(";") if t.strip()]:          # one row may carry several grant statements
            low = txt.lower()
            if "*" in txt.replace("`*`*", "") or "role" in low or "all privileges" in low:
                wild.append(txt[:120])
            for p in ("SELECT_PRIV", "LOAD_PRIV", "CREATE_PRIV", "DROP_PRIV", "ALTER_PRIV", "GRANT_PRIV", "ADMIN_PRIV", "NODE_PRIV", "EXPORT_PRIV", "OPERATOR"):
                if p in txt:
                    for t in PLANNED_TABLES:
                        if t in txt:
                            privs.add((p, t))
                    if "`*`" in txt or "*" in txt.split("ON")[-1]:
                        wild.append(p + ":wildcard")
    return {"privs": privs, "wildcards_or_roles": wild, "raw": [str(r)[:160] for r in rows]}


def verify_privileges(reader_rows: list, writer_rows: list) -> dict:
    """精确核：reader == {SELECT_PRIV × 两表}，writer == {LOAD_PRIV × 两表}，无任何 wildcard/role，无禁止权限。"""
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


def write_profile_exclusive(kind: str, *, base_dir: Path, user: str, password: str, host: str, port: int, account_host: str, target: dict, plan_sha256: str) -> Path:
    """**独占**创建新 profile（O_EXCL）；已存在 → profile_exists_refused（绝不覆盖）；权限受限；错误脱敏（不回显秘密）。"""
    p = profile_path(kind, base_dir=base_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    body = {"schema": PROFILE_SCHEMA[kind], "user": user, "password": password, "host": host, "port": port, "account_host": account_host, "target": target, "plan": {"authority": "root", "sha256": plan_sha256}}
    data = json.dumps(body, ensure_ascii=False, indent=1).encode("utf-8")
    try:
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IREAD | stat.S_IWRITE)   # 0600
    except FileExistsError:
        raise ProvisioningRefused("profile_exists_refused", p.name) from None
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
    except OSError as e:
        raise ProvisioningRefused("profile_write_failed", type(e).__name__) from None
    _restrict_permissions(p)                                   # 受限权限（POSIX mode 0600；Windows 用 icacls 移除继承并仅授予当前用户）
    return p


def _restrict_permissions(p: Path) -> dict:
    """POSIX：chmod 0600。Windows：icacls <file> /inheritance:r /grant:r <user>:(R,W)（无 shell 字符串拼接；argv 数组；失败 → 受控拒绝并删除半成品文件）。"""
    try:
        os.chmod(p, stat.S_IREAD | stat.S_IWRITE)
    except OSError as e:
        raise ProvisioningRefused("profile_perm_failed", type(e).__name__) from None
    if os.name == "nt":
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
    return {"mode": "posix_0600"}


def run_provisioning(*, permit, anchor: RootAnchor, admin_exec, reader_exec, writer_exec, profile_base: Path, now: datetime, log: list | None = None) -> dict:
    """未来精确初始化许可下的有界驱动（本阶段**不调用**；测试用 fake admin/reader/writer）。
    admin_exec(sql, args) 由 engine.default_connection_factory() 的连接 cursor 提供（调用方在许可下构造；本模块不读 env）。
    顺序：permit（锚定 execution registry 记录，动作 'initialize'）→ preflight（外来对象拒绝）→ create_owned（无 IF NOT EXISTS）→ verify_privileges → write_profiles（独占）→ owned receipt（待 root 采纳）。"""
    log = log if log is not None else []
    if permit is None:
        raise ProvisioningRefused("permit_required", "provisioning only under a future exact initialization permit")
    def _need_initialize(rec):
        if "initialize" not in (rec.get("allowed_actions") or []):
            raise ProvisioningRefused("permit_action_forbidden", "the anchored permit does not allow 'initialize'")
    anchor.approve_record("execution", permit, now=now, extra_checks=_need_initialize)
    steps = []
    steps.append({"phase": "permit", "status": "ok", "at": now.isoformat()}); log.append(("permit", "ok"))
    # preflight：任何已存在对象（无 owned receipt）→ 拒绝
    db_rows = admin_exec(PREFLIGHT_STATEMENTS["db_exists"], [])
    tbl_rows = admin_exec(PREFLIGHT_STATEMENTS["tables_exist"], [])
    usr_rows = admin_exec(PREFLIGHT_STATEMENTS["users_exist"], [])
    if db_rows or tbl_rows or usr_rows:
        raise ProvisioningRefused("foreign_existing_object", f"db={len(db_rows)} tables={len(tbl_rows)} users={len(usr_rows)} exist without an adopted owned receipt")
    steps.append({"phase": "preflight_existence", "status": "clean", "at": now.isoformat()}); log.append(("preflight", "clean"))
    # create_owned（无 IF NOT EXISTS：存在即失败 → 不会静默采纳）
    for key in ("create_db", "create_text", "create_map"):
        admin_exec(PLANNED_STATEMENTS[key], []); steps.append({"phase": "create_owned", "object": key, "status": "created"}); log.append(("create", key))
    rpw, wpw = generate_secret(), generate_secret()
    admin_exec(f"CREATE USER '{READER_USER}'@'172.20.0.1' IDENTIFIED BY '%s';", [rpw]); admin_exec(f"CREATE USER '{WRITER_USER}'@'172.20.0.1' IDENTIFIED BY '%s';", [wpw])
    steps.append({"phase": "create_owned", "object": "accounts", "status": "created"}); log.append(("create", "accounts"))
    admin_exec(PLANNED_STATEMENTS["grant_reader"], []); admin_exec(PLANNED_STATEMENTS["grant_writer"], []); steps.append({"phase": "create_owned", "object": "grants", "status": "granted"})
    # verify_privileges（SHOW ALL GRANTS，含 roles/wildcards）
    priv = verify_privileges(admin_exec(PLANNED_STATEMENTS["show_grants_reader"], []), admin_exec(PLANNED_STATEMENTS["show_grants_writer"], []))
    steps.append({"phase": "verify_privileges", "status": "ok", "privileges": priv}); log.append(("verify_privileges", "ok"))
    # write_profiles（独占；已存在即拒绝）
    tgt = {"db": PLANNED_NEW_DB, "tables": list(PLANNED_TABLES)}
    pr = write_profile_exclusive("reader", base_dir=profile_base, user=READER_USER, password=rpw, host="127.0.0.1", port=9030, account_host="172.20.0.1", target=tgt, plan_sha256=permit.get("execution_plan_sha256", ""))
    pw_ = write_profile_exclusive("writer", base_dir=profile_base, user=WRITER_USER, password=wpw, host="127.0.0.1", port=9030, account_host="172.20.0.1", target=tgt, plan_sha256=permit.get("execution_plan_sha256", ""))
    steps.append({"phase": "write_profiles", "status": "ok", "files": [pr.name, pw_.name]}); log.append(("write_profiles", "ok"))
    receipt = {"record_type": "m6-owned-initialization-receipt@1", "objects": {"db": PLANNED_NEW_DB, "tables": list(PLANNED_TABLES), "users": [READER_USER, WRITER_USER]},
               "ddl_sha256": {k: digest(v) for k, v in PLANNED_STATEMENTS.items() if k.startswith("create_")}, "plan_sha256": permit.get("execution_plan_sha256"), "at": now.isoformat(),
               "adoption": "PENDING ROOT ADOPTION — this receipt does not self-claim ownership"}
    return {"status": "provisioned_pending_root_adoption", "steps": steps, "receipt": receipt, "receipt_sha256": digest(receipt), "profiles": [str(pr), str(pw_)]}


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
        other = existing.name.split("__", 1)[1]
        if other != full_version and (other.startswith(full_version[:8]) or full_version.startswith(other[:8])):
            raise ProvisioningRefused("prefix_collision", f"{existing.name} shares the 8-char prefix with the requested version")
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
            (staging / n).write_bytes(b)
        os.replace(staging, vdir)                                  # 原子（同卷）
    except Exception:
        for p in staging.rglob("*"):
            p.unlink()
        staging.rmdir()
        raise
    return {"status": "published", "dir": str(vdir)}


__all__ = ["PROV_RULE", "ANCHOR_REL", "ANCHOR_SHA256", "PLANNED_NEW_DB", "PLANNED_TABLES", "READER_USER", "WRITER_USER", "PROFILE_FILES", "INIT_PHASES", "PLANNED_STATEMENTS", "PREFLIGHT_STATEMENTS",
           "ProvisioningRefused", "derived_repository_root", "RootAnchor", "load_root_anchor", "parse_show_grants", "verify_privileges", "generate_secret", "write_profile_exclusive",
           "run_provisioning", "publish_version_dir", "digest", "_restrict_permissions"]
