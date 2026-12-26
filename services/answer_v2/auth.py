"""Authentication & Principal abstraction for Answer V2 (Decision D2).

Supports:
1. `dev_demo_header` (default for Stage C1 loopback shadow):
   - Requires loopback client host (127.0.0.1 / ::1 / localhost / testclient)
   - Validates `X-Demo-Role` strictly in {ops, manager, analyst}
   - Optional `X-Demo-Subject` (defaults to `demo:<role>`)
   - Populates `allowed_categories` from configured ops allowlist
2. `hmac_token` (ready for immediate production switch via COMMERCE_V2_AUTH_MODE=hmac_token):
   - Verifies `Authorization: Bearer v2.<base64url(json)>.<hmac_sha256_hex>`
   - Validates signature (constant-time compare), `exp`, `sub`, `role`, `allowed_categories`
   - Completely ignores `X-Demo-Role` in `hmac_token` mode!

Invariant: Missing or invalid credentials ALWAYS fail closed with HTTP 403 and
ZERO downstream calls (no Doris, no RAGFlow, no LLM, no V1 delegation).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, Protocol

from services.answer_v2.models import VALID_ROLES

RoleName = Literal["ops", "manager", "analyst"]

DEFAULT_REAL_OPS_CATEGORIES: tuple[str, ...] = ("bed_bath_table", "housewares")
DEFAULT_OFFLINE_OPS_CATEGORIES: tuple[str, ...] = ("H",)
LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "::1", "localhost", "testclient", ""})
_CATEGORY_RE = re.compile(r"^(?:H|D|UNKNOWN|[a-z0-9_]{1,64})$")
_SUBJECT_RE = re.compile(r"^[A-Za-z0-9_.:@\-]{1,96}$")


def parse_ops_allowed_categories(
    raw: str | None = None,
    *,
    runtime_mode: str = "real",
) -> frozenset[str]:
    """Parse COMMERCE_V2_OPS_ALLOWED_CATEGORIES env var with safe defaults.

    An explicitly configured allowlist is a security boundary: if any non-empty
    entry is invalid, raise ``ValueError`` so the caller refuses to start instead
    of silently falling back to the two default categories.
    """
    val = raw if raw is not None else os.environ.get("COMMERCE_V2_OPS_ALLOWED_CATEGORIES", "")
    if val and str(val).strip():
        cats: list[str] = []
        invalid: list[str] = []
        for part in str(val).split(","):
            c = part.strip()
            if not c:
                continue
            if _CATEGORY_RE.fullmatch(c):
                cats.append(c)
            else:
                invalid.append(c)
        if invalid:
            raise ValueError(
                "COMMERCE_V2_OPS_ALLOWED_CATEGORIES 含非法品类白名单项，已拒绝启动："
                f"{invalid!r}（仅允许小写字母、数字、下划线，最长 64 字符）"
            )
        if cats:
            return frozenset(cats)
        raise ValueError(
            "COMMERCE_V2_OPS_ALLOWED_CATEGORIES 显式配置为空或全部无效，已拒绝启动（不再静默回落默认授权）。"
        )
    if runtime_mode == "offline_synthetic":
        return frozenset(DEFAULT_OFFLINE_OPS_CATEGORIES)
    return frozenset(DEFAULT_REAL_OPS_CATEGORIES)


@dataclass(frozen=True)
class Principal:
    subject_id: str
    role: RoleName
    allowed_categories: frozenset[str]
    auth_mode: str
    token_id: str | None = None
    expires_at_utc: str | None = None


@dataclass(frozen=True)
class AuthResult:
    ok: bool
    principal: Principal | None = None
    error: str | None = None
    http_status: int = 403


class AuthProvider(Protocol):
    mode: str

    def authenticate(
        self,
        headers: Mapping[str, str],
        *,
        client_host: str | None = None,
    ) -> AuthResult: ...


def _get_header_ci(headers: Mapping[str, str], name: str) -> str | None:
    target = name.lower()
    for k, v in headers.items():
        if str(k).lower() == target:
            return str(v)
    return None


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(txt: str) -> bytes:
    pad = "=" * ((4 - (len(txt) % 4)) % 4)
    return base64.urlsafe_b64decode((txt + pad).encode("ascii"))


class HmacTokenAuthProvider:
    """Stateless HMAC-SHA256 bearer token provider (stdlib-only, zero extra deps).

    Token format: `v2.<base64url(payload_json)>.<hex_hmac_sha256>`
    """

    mode = "hmac_token"

    def __init__(
        self,
        secret: str | None = None,
        *,
        default_ops_categories: frozenset[str] | None = None,
    ) -> None:
        self._secret = (secret if secret is not None else os.environ.get("COMMERCE_V2_TOKEN_SECRET", "")).strip()
        self._default_ops_categories = (
            frozenset(default_ops_categories)
            if default_ops_categories is not None
            else parse_ops_allowed_categories(runtime_mode="real")
        )

    def _require_secret(self) -> bytes:
        if not self._secret:
            raise RuntimeError("COMMERCE_V2_TOKEN_SECRET is not configured")
        return self._secret.encode("utf-8")

    def issue_token(
        self,
        *,
        subject_id: str,
        role: str,
        allowed_categories: tuple[str, ...] | frozenset[str] | None = None,
        ttl_seconds: int = 7200,
    ) -> str:
        if role not in VALID_ROLES:
            raise ValueError(f"Unsupported role: {role!r}")
        if not subject_id or not _SUBJECT_RE.fullmatch(subject_id):
            raise ValueError(f"Invalid subject_id: {subject_id!r}")
        key = self._require_secret()
        now = int(time.time())
        exp = now + max(1, int(ttl_seconds))
        if role == "ops":
            cats = (
                sorted(allowed_categories) if allowed_categories is not None else sorted(self._default_ops_categories)
            )
        elif role == "manager":
            cats = []
        else:
            cats = ["*"]
        payload = {
            "sub": subject_id,
            "role": role,
            "cats": cats,
            "jti": uuid.uuid4().hex[:24],
            "iat": now,
            "exp": exp,
        }
        body_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
        sig = hmac.new(key, f"v2.{body_b64}".encode("ascii"), hashlib.sha256).hexdigest()
        return f"v2.{body_b64}.{sig}"

    def authenticate(
        self,
        headers: Mapping[str, str],
        *,
        client_host: str | None = None,
    ) -> AuthResult:
        if not self._secret:
            return AuthResult(
                ok=False,
                error="服务端未配置 hmac_token 签名密钥（COMMERCE_V2_TOKEN_SECRET），已按 fail-closed 拒绝请求。",
                http_status=403,
            )
        authz = (_get_header_ci(headers, "Authorization") or "").strip()
        if not authz.lower().startswith("bearer "):
            return AuthResult(
                ok=False,
                error="缺少有效认证令牌（Authorization: Bearer v2.<payload>.<sig>），请求已拒绝。",
                http_status=403,
            )
        token = authz[7:].strip()
        parts = token.split(".")
        if len(parts) != 3 or parts[0] != "v2":
            return AuthResult(ok=False, error="认证令牌格式非法，请求已拒绝。", http_status=403)
        body_b64, got_sig = parts[1], parts[2]
        expected_sig = hmac.new(
            self._secret.encode("utf-8"),
            f"v2.{body_b64}".encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected_sig, got_sig):
            return AuthResult(ok=False, error="认证令牌签名校验失败，请求已拒绝。", http_status=403)
        try:
            payload = json.loads(_b64url_decode(body_b64).decode("utf-8"))
        except Exception:  # noqa: BLE001
            return AuthResult(ok=False, error="认证令牌载荷无法解析，请求已拒绝。", http_status=403)
        if not isinstance(payload, dict):
            return AuthResult(ok=False, error="认证令牌载荷格式非法，请求已拒绝。", http_status=403)

        now = int(time.time())
        exp = payload.get("exp")
        if not isinstance(exp, int) or exp <= now:
            return AuthResult(ok=False, error="认证令牌已过期，请重新获取令牌后重试。", http_status=403)

        sub = str(payload.get("sub") or "").strip()
        role = str(payload.get("role") or "").strip()
        if not sub or not _SUBJECT_RE.fullmatch(sub):
            return AuthResult(ok=False, error="认证令牌缺少合法主体标识 sub，请求已拒绝。", http_status=403)
        if role not in VALID_ROLES:
            return AuthResult(ok=False, error=f"认证令牌包含未知角色 {role!r}，请求已拒绝。", http_status=403)

        raw_cats = payload.get("cats")
        if role == "ops":
            if not isinstance(raw_cats, list):
                return AuthResult(ok=False, error="ops 认证令牌缺少合法品类白名单 cats，请求已拒绝。", http_status=403)
            cats = frozenset(
                str(c).strip() for c in raw_cats if isinstance(c, str) and _CATEGORY_RE.fullmatch(c.strip())
            )
        elif role == "manager":
            cats = frozenset()
        else:
            cats = frozenset({"*"})

        exp_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(exp))
        return AuthResult(
            ok=True,
            principal=Principal(
                subject_id=sub,
                role=role,  # type: ignore[arg-type]
                allowed_categories=cats,
                auth_mode=self.mode,
                token_id=str(payload.get("jti") or "") or None,
                expires_at_utc=exp_utc,
            ),
            http_status=200,
        )


class DevDemoHeaderAuthProvider:
    """Loopback-only dev_demo_header provider for Stage C1 internal single-user shadow testing.

    - Strictly verifies loopback client host when client_host is provided.
    - Strictly rejects missing or invalid X-Demo-Role with HTTP 403.
    - Supports optional Bearer HMAC token if an `hmac_provider` with secret is also configured.
    """

    mode = "dev_demo_header"

    def __init__(
        self,
        *,
        ops_allowed_categories: frozenset[str] | None = None,
        runtime_mode: str = "real",
        hmac_provider: HmacTokenAuthProvider | None = None,
    ) -> None:
        self.ops_allowed_categories = (
            frozenset(ops_allowed_categories)
            if ops_allowed_categories is not None
            else parse_ops_allowed_categories(runtime_mode=runtime_mode)
        )
        self._hmac_provider = hmac_provider

    def authenticate(
        self,
        headers: Mapping[str, str],
        *,
        client_host: str | None = None,
    ) -> AuthResult:
        # Allow Bearer HMAC tokens seamlessly if Authorization header is supplied
        authz = (_get_header_ci(headers, "Authorization") or "").strip()
        if authz.lower().startswith("bearer ") and self._hmac_provider is not None:
            return self._hmac_provider.authenticate(headers, client_host=client_host)

        # Loopback enforcement for dev_demo_header
        if client_host is not None:
            host_norm = str(client_host).strip().lower()
            if host_norm not in LOOPBACK_HOSTS:
                return AuthResult(
                    ok=False,
                    error=f"dev_demo_header 模式仅允许本机 loopback 访问，已拒绝来自 {host_norm!r} 的请求。",
                    http_status=403,
                )

        role_raw = _get_header_ci(headers, "X-Demo-Role")
        if role_raw is None or not str(role_raw).strip():
            return AuthResult(
                ok=False,
                error="缺少身份标识头 X-Demo-Role（仅支持 ops / manager / analyst），请求已拒绝。",
                http_status=403,
            )
        role = str(role_raw).strip()
        if role not in VALID_ROLES:
            return AuthResult(
                ok=False,
                error=f"未知角色 X-Demo-Role={role!r}（仅支持 ops / manager / analyst），请求已拒绝。",
                http_status=403,
            )

        sub_raw = (_get_header_ci(headers, "X-Demo-Subject") or "").strip()
        if sub_raw:
            if not _SUBJECT_RE.fullmatch(sub_raw):
                return AuthResult(ok=False, error="非法的 X-Demo-Subject 标识格式，请求已拒绝。", http_status=403)
            subject_id = sub_raw
        else:
            subject_id = f"demo:{role}"

        if role == "ops":
            cats = self.ops_allowed_categories
        elif role == "manager":
            cats = frozenset()
        else:
            cats = frozenset({"*"})

        return AuthResult(
            ok=True,
            principal=Principal(
                subject_id=subject_id,
                role=role,  # type: ignore[arg-type]
                allowed_categories=cats,
                auth_mode=self.mode,
            ),
            http_status=200,
        )


def build_auth_provider(
    *,
    auth_mode: str | None = None,
    runtime_mode: str = "real",
    ops_allowed_categories: frozenset[str] | None = None,
    token_secret: str | None = None,
) -> AuthProvider:
    """Factory controlled by COMMERCE_V2_AUTH_MODE (default: dev_demo_header for Stage C1 loopback)."""
    mode = (auth_mode or os.environ.get("COMMERCE_V2_AUTH_MODE") or "dev_demo_header").strip().lower()
    cats = (
        frozenset(ops_allowed_categories)
        if ops_allowed_categories is not None
        else parse_ops_allowed_categories(runtime_mode=runtime_mode)
    )
    secret = token_secret if token_secret is not None else os.environ.get("COMMERCE_V2_TOKEN_SECRET", "")
    hmac_prov = HmacTokenAuthProvider(secret=secret, default_ops_categories=cats) if secret else None

    if mode == "hmac_token":
        return HmacTokenAuthProvider(secret=secret, default_ops_categories=cats)
    if mode == "dev_demo_header":
        return DevDemoHeaderAuthProvider(
            ops_allowed_categories=cats,
            runtime_mode=runtime_mode,
            hmac_provider=hmac_prov,
        )
    raise ValueError(f"Unsupported COMMERCE_V2_AUTH_MODE: {mode!r} (expected 'dev_demo_header' or 'hmac_token')")


def principal_from_role_header(
    role_header: str | None,
    *,
    runtime_mode: str = "offline_synthetic",
    ops_allowed_categories: frozenset[str] | None = None,
    subject_id: str | None = None,
) -> AuthResult:
    """Helper to bridge legacy role_header calls into Principal cleanly."""
    headers: dict[str, str] = {}
    if role_header is not None:
        headers["X-Demo-Role"] = str(role_header)
    if subject_id:
        headers["X-Demo-Subject"] = str(subject_id)
    prov = DevDemoHeaderAuthProvider(
        ops_allowed_categories=ops_allowed_categories,
        runtime_mode=runtime_mode,
    )
    return prov.authenticate(headers, client_host="127.0.0.1")
