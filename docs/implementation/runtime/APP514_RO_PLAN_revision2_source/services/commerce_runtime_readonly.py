# -*- coding: utf-8 -*-
"""APP514-RO-PLAN 应用只读连接器（所有权：services/commerce_runtime_readonly.py；新文件；不改任何既有源）。

目标：为 514 numeric20 + review provider 提供专用最小 SELECT 权限的**本地应用连接器**（新用户 commerce_dev514_ro；
本批不创建用户、不写真实 profile——见 ops/doris/prepare_readonly_514.py 的授权计划）。

契约：
- 凭据只从固定本机私有 profile 读取：Path(os.environ['LOCALAPPDATA'])/'CommerceAgent'/'doris514-readonly.json'
  （测试可显式注入隔离路径）。profile 必含 user/password/host/port/target{db,m19_db,data_version,parent_manifest_sha256}/plan{sha256,authority}；
  绝不回退 root / .env / 既有验证凭据；缺 profile/未知 user/非法 host/port/DV/父 manifest/plan SHA/schema 错 → 连接前拒绝（ReadonlyRefused）。
- host 只允许 loopback（127.0.0.1/localhost/::1）且与 profile 固定；port 固定；user 永不 root/admin/*_etl；
- make_connection_factory(profile_path=None) → 惰性、逐调用 DB-API 工厂（mysql.connector；connection_timeout/charset 按 9.6.0）；
- public_status() 只返回无密钥摘要（ready / 拒绝码）；repr/异常脱敏不带 password/DSN；本模块无 CREATE/GRANT/服务启动能力。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

PROFILE_FILENAME = "doris514-readonly.json"
ALLOWED_HOSTS = ("127.0.0.1", "localhost", "::1")
ALLOWED_PORT = 9030
FORBIDDEN_USER_RE = re.compile(r"^(root|admin)$|etl|admin|loader|grant", re.I)
USER_RE = re.compile(r"^commerce_dev514_ro(_v[1-9][0-9]*)?$")
DB_RE = re.compile(r"^commerce_dw_cand_g[0-9a-f]{12}(_m19v1)?$")
DV_RE = re.compile(r"^[0-9a-f]{64}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
CONNECTION_TIMEOUT_S = 20
CHARSET = "utf8mb4"
PLAN_AUTHORITY = "root"
MASK = "***"


class ReadonlyRefused(Exception):
    """连接前拒绝（零网络、零凭据泄露）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:240])
        self.code, self.detail = code, str(detail)[:160]


def default_profile_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise ReadonlyRefused("PROFILE_PATH_UNAVAILABLE", "LOCALAPPDATA 未设置")
    return Path(base) / "CommerceAgent" / PROFILE_FILENAME


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_profile(profile_path: str | Path | None = None, *, repo: str | Path | None = None,
                 expected_plan_sha256: str | None = None) -> dict:
    """读取并严格校验 profile；任何不符即连接前拒绝。返回校验后的 profile（含密码，仅供连接器内部使用）。
    repo：用于核父 manifest 真实字节（默认按本文件位置推导仓根）。"""
    p = Path(profile_path) if profile_path is not None else default_profile_path()
    if not p.is_file():
        raise ReadonlyRefused("PROFILE_MISSING", p.name)
    try:
        prof = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ReadonlyRefused("PROFILE_UNREADABLE", type(e).__name__) from e
    if not isinstance(prof, dict):
        raise ReadonlyRefused("PROFILE_SCHEMA_INVALID", "not an object")
    schema = prof.get("schema")
    if schema != "doris514-readonly-profile@1":
        raise ReadonlyRefused("PROFILE_SCHEMA_INVALID", f"schema={str(schema)[:40]!r}")
    required = ("user", "password", "host", "port", "target", "plan")
    missing = [k for k in required if k not in prof]
    if missing:
        raise ReadonlyRefused("PROFILE_SCHEMA_INVALID", f"missing={missing}")
    user = prof.get("user")
    if not isinstance(user, str) or not USER_RE.fullmatch(user) or FORBIDDEN_USER_RE.search(user):
        raise ReadonlyRefused("USER_NOT_ALLOWED", f"user={MASK if not isinstance(user, str) else user[:40]!r}")
    pw = prof.get("password")
    if not isinstance(pw, str) or not pw or len(pw) < 16 or any(ch in pw for ch in "\"'`\\ \t\r\n"):
        raise ReadonlyRefused("PASSWORD_INVALID", "密码须为 ≥16 字符且不含引号/空白/反斜杠")
    host = prof.get("host")
    if host not in ALLOWED_HOSTS:
        raise ReadonlyRefused("HOST_NOT_ALLOWED", f"host={str(host)[:40]!r}（仅 loopback 开发机）")
    port = prof.get("port")
    if not isinstance(port, int) or isinstance(port, bool) or port != ALLOWED_PORT:
        raise ReadonlyRefused("PORT_NOT_ALLOWED", f"port={port!r}（固定 {ALLOWED_PORT}）")
    tgt = prof.get("target")
    if not isinstance(tgt, dict):
        raise ReadonlyRefused("TARGET_INVALID", "target 非对象")
    db, m19 = tgt.get("db"), tgt.get("m19_db")
    if not isinstance(db, str) or not DB_RE.fullmatch(db) or "_m19v1" in db:
        raise ReadonlyRefused("TARGET_DB_INVALID", f"db={str(db)[:40]!r}")
    if not isinstance(m19, str) or not DB_RE.fullmatch(m19) or m19 != f"{db}_m19v1":
        raise ReadonlyRefused("TARGET_DB_INVALID", f"m19_db={str(m19)[:40]!r}（须为 {{db}}_m19v1）")
    dv, pm = tgt.get("data_version"), tgt.get("parent_manifest_sha256")
    if not isinstance(dv, str) or not DV_RE.fullmatch(dv):
        raise ReadonlyRefused("DATA_VERSION_INVALID", "data_version 须为 64hex")
    if not isinstance(pm, str) or not SHA_RE.fullmatch(pm):
        raise ReadonlyRefused("PARENT_MANIFEST_SHA_INVALID", "parent_manifest_sha256 须为 64hex")
    plan = prof.get("plan")
    if not isinstance(plan, dict) or plan.get("authority") != PLAN_AUTHORITY:
        raise ReadonlyRefused("PLAN_AUTHORITY_INVALID", f"authority={str((plan or {}).get('authority'))[:40]!r}")
    psha = plan.get("sha256")
    if not isinstance(psha, str) or not SHA_RE.fullmatch(psha):
        raise ReadonlyRefused("PLAN_SHA_INVALID", "plan.sha256 须为 64hex")
    if expected_plan_sha256 is not None and psha != expected_plan_sha256:
        raise ReadonlyRefused("PLAN_SHA_MISMATCH", f"profile.plan.sha256={psha[:12]}… != 本地已核计划 {expected_plan_sha256[:12]}…")
    # 父 manifest 真实字节（只读仓内文件）
    repo_root = Path(repo) if repo is not None else Path(__file__).resolve().parents[1]
    man_rel = tgt.get("parent_manifest_path")
    if not isinstance(man_rel, str) or not man_rel.startswith("docs/implementation/DV-02/") or ".." in man_rel:
        raise ReadonlyRefused("PARENT_MANIFEST_PATH_INVALID", "须为仓内 docs/implementation/DV-02/... 相对路径")
    man_p = repo_root / man_rel
    if not man_p.is_file():
        raise ReadonlyRefused("PARENT_MANIFEST_MISSING", man_rel)
    if _sha_file(man_p) != pm:
        raise ReadonlyRefused("PARENT_MANIFEST_DRIFT", f"{man_rel} 实际字节 != profile 声明")
    try:
        man = json.loads(man_p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ReadonlyRefused("PARENT_MANIFEST_UNREADABLE", type(e).__name__) from e
    if man.get("db") != db or man.get("data_version") != dv:
        raise ReadonlyRefused("PARENT_MANIFEST_CONTENT_MISMATCH", f"manifest db={str(man.get('db'))[:40]}")
    return prof


def public_status(profile_path: str | Path | None = None, *, repo: str | Path | None = None,
                  expected_plan_sha256: str | None = None) -> dict:
    """无密钥摘要：ready 与否 + 拒绝码（永不含密码/DSN）。"""
    try:
        prof = load_profile(profile_path, repo=repo, expected_plan_sha256=expected_plan_sha256)
    except ReadonlyRefused as e:
        return {"ready": False, "code": e.code, "detail_masked": e.detail}
    return {"ready": True, "code": "OK", "user": prof["user"], "host": prof["host"], "port": prof["port"],
            "target": {k: prof["target"][k] for k in ("db", "m19_db", "data_version")},
            "plan_sha256": prof["plan"]["sha256"], "password_present": True, "password_masked": MASK}


def _mask(text: str, secrets: list[str]) -> str:
    out = text
    for s in secrets:
        if s:
            out = out.replace(s, MASK)
    return re.sub(r"(\w+://)?[^\s@]+@[^\s:]+:\d+", MASK + "@" + MASK, out)[:240]


def make_connection_factory(profile_path: str | Path | None = None, *, repo: str | Path | None = None,
                            expected_plan_sha256: str | None = None, connect=None):
    """惰性、逐调用 DB-API 工厂。profile 校验在**调用工厂时**执行（惰性）；每次调用返回新连接（mysql.connector）。
    connect 可注入（仅测试用连接替身）；默认 mysql.connector.connect。
    异常脱敏：ReadonlyRefused 零凭据；连接异常只保留类型/掩码 detail。"""
    path = Path(profile_path) if profile_path is not None else default_profile_path()
    repo_root = repo
    expected = expected_plan_sha256
    state = {"profile_checked": False}

    def factory():
        prof = load_profile(path, repo=repo_root, expected_plan_sha256=expected)   # 逐调用复核（profile 漂移即拒绝）
        state["profile_checked"] = True
        connector = connect
        if connector is None:
            import mysql.connector  # noqa: WPS433 — 复用既有依赖（9.6.0）
            connector = mysql.connector.connect
        try:
            return connector(host=prof["host"], port=prof["port"], user=prof["user"], password=prof["password"],
                             connection_timeout=CONNECTION_TIMEOUT_S, charset=CHARSET, use_unicode=True)
        except ReadonlyRefused:
            raise
        except Exception as e:  # noqa: BLE001 — 脱敏：类型 + 掩码 detail；绝不带 password/DSN
            raise ReadonlyRefused("CONNECT_FAILED", _mask(f"{type(e).__name__}: {str(e)}", [prof["password"], prof["user"]])) from None

    factory.profile_path = str(path)       # 公开非密钥信息
    factory.public_status = lambda: public_status(path, repo=repo_root, expected_plan_sha256=expected)
    return factory


class ReadonlyConnection:
    """repr 安全的连接门面（测试/探针用）：包裹 DB-API 连接；repr/str 不含凭据。"""

    def __init__(self, conn, *, user: str = "", host: str = "", port: int = 0):
        self._conn, self._user, self._host, self._port = conn, user, host, port

    def cursor(self):
        return self._conn.cursor()

    def close(self) -> None:
        self._conn.close()

    def __repr__(self) -> str:
        return f"ReadonlyConnection(user={self._user!r}, host={self._host!r}, port={self._port!r}, password={MASK!r})"


__all__ = ["ReadonlyRefused", "ReadonlyConnection", "default_profile_path", "load_profile", "make_connection_factory",
           "public_status", "PROFILE_FILENAME", "ALLOWED_HOSTS", "ALLOWED_PORT", "CONNECTION_TIMEOUT_S", "CHARSET"]
