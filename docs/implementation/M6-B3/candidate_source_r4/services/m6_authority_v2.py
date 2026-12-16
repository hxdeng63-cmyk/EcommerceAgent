# -*- coding: utf-8 -*-
"""M6-B3 candidate: services/m6_authority_v2.py — root trust anchor for release authority AND execution grants (RC3/RC4).

所有权：M6-B3 候选源（revision2 新 helper）。live app 不导入；不改 live 源；不创建任何 registry/authority/grant。

信任模型（独审 B-3/B-4 修复）：
  * 生产信任根 = root 签发的**不可编辑**公共策略文件 docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json，
    其 SHA256 在本模块内固定为常量 TRUST_POLICY_SHA256（候选代码不可替换；文件不可编辑；批准列表当前为空 → 什么都不批准）。
  * "authority == 'root'" 字符串**不是**信任；caller 提供的 registry 路径 / hash **不是**信任；自算 hash 自证**不是**信任。
    信任 = 记录的字节 SHA256 出现在已锚定策略文件的 approved_release_authorities / approved_execution_grants 列表中，
    且记录的 tuple（kind/corpus_version/index_version/dataset_name/target/plan sha）与请求一致。
  * 生产解析（production_trust()）只从 TRUST_POLICY_PATH 读文件、校验字节 SHA、返回只读视图；文件缺失/漂移 → 受控拒绝（零连接）。
  * 测试正向 trust context：**只能**由 FixtureTrust 显式构造（内存对象），生产 CLI 永不构造它（m6_reviews_cli 只调用 production_trust()）。
  * expiry（RC4）：expires_at 必须是带时区的 ISO-8601；解析失败/naive/缺失 → controlled refusal；now >= expiry → refused；
    比较为 UTC instants；时钟可注入（仅通过显式参数；生产 CLI 不暴露）。legacy 非过期读只在 policy 显式列出时允许（当前为空）。
  * 未来 root 演进（批准真实 authority/grant）必须另签"消费者绑定"（source snapshot 与 consumer binding 分离），不在本 helper 能力内。
r4 (execution_implementation revision4, producer session-97d04c99-5270-4a8a-b1b7-a1de45995953):
   * CANONICAL = the single canonical-name table; record_sha256 excludes BOTH `sha256` and `record_sha256` (same rule as the anchor digest);
   * RegistryTrustView: the production trust view for CLI/operator = root anchor + anchored registries (execution / release), same shape as TrustPolicy;
     expected plan/CV/IV come from the approved plan (never the grant self-value); a release registry record MUST bind release_payload_sha256
     (root approval locks the actual payload: dataset/doc/chunk IDs + metadata/source binding), not just a version tuple.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

TRUST_POLICY_REL = "docs/implementation/runtime/M6-B3_preparation_trust_policy_r2.json"
TRUST_POLICY_SHA256 = "468d2409e56878a8d4111898457313dbb3803e566c97f6df7447aa8aac7ce483"   # pinned by root revision2 scope (immutable)
POLICY_SCHEMA = "m6-root-trust-policy@1"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
ISO_TZ = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$")
AUTHORITY_RECORD_TYPE = "m6-release-authority"
GRANT_RECORD_TYPE = "m6-execution-grant"

# r4：**唯一**的规范名字表（anchor / CLI / shim / provisioning / executor / operator 共用；operator 测试逐项断言各模块常量与此一致）
CANONICAL = {
    "stage": "M6-B3",
    "anchor_schema": "m6-root-trust-anchor@1",
    "anchor_rel": "docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json",
    "permit_record_type": GRANT_RECORD_TYPE,              # 预索引执行许可（execution registry）
    "authority_record_type": AUTHORITY_RECORD_TYPE,       # post-GET 发布授权（release registry）
    "execution_registry_type": "m6-execution-registry@1",
    "release_registry_type": "m6-release-registry@1",
    "actions": ("initialize", "probe", "load_text", "create_dataset", "upload", "parse", "load_index_map", "publish"),
    "stage_order": ("initialize", "probe", "root_adoption_of_probe_result", "full_load_and_index", "post_get_release_approval", "publish"),
    "record_hash_excluded_keys": ("sha256", "record_sha256"),
    "release_version_rule": "m6-release-version@1",
    "release_payload_rule": "m6-release-payload@1",
}
RECORD_HASH_EXCLUDED_KEYS = tuple(CANONICAL["record_hash_excluded_keys"])


class TrustRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:300])
        self.code, self.detail = code, str(detail)[:200]


def canonical_bytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def record_sha256(obj) -> str:
    """记录 hash = 规范 JSON 字节的 SHA256（记录内自身 hash 字段 —— `record_sha256` 或 `sha256` —— 一律排除；r4 与 provisioning/anchor 的 digest 口径一致）。"""
    return hashlib.sha256(canonical_bytes({k: v for k, v in obj.items() if k not in RECORD_HASH_EXCLUDED_KEYS})).hexdigest()


# --------------------------------------------------------------------------------------
# 时钟与 expiry（RC4）
# --------------------------------------------------------------------------------------
def parse_expires_at(value) -> datetime:
    """带时区 ISO-8601 → aware datetime（UTC）。缺失/格式错误/naive → TrustRefused 受控码。"""
    if value is None or value == "":
        raise TrustRefused("expires_at_missing", "record has no expires_at")
    if not isinstance(value, str) or not ISO_TZ.fullmatch(value.strip()):
        raise TrustRefused("expires_at_malformed", "expect timezone-aware ISO-8601 (Z or ±HH:MM)")
    txt = value.strip()
    try:
        dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
    except ValueError as e:
        raise TrustRefused("expires_at_malformed", type(e).__name__) from None
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise TrustRefused("expires_at_naive", "naive datetimes are rejected")
    return dt.astimezone(timezone.utc)


def check_not_expired(expires_at, now: datetime | None = None) -> datetime:
    """now >= expiry → expired（精确边界）。now 必须 aware（naive 时钟 → refused）；缺省用系统 UTC（生产）。"""
    exp = parse_expires_at(expires_at)
    cur = now if now is not None else datetime.now(timezone.utc)
    if not isinstance(cur, datetime) or cur.tzinfo is None or cur.utcoffset() is None:
        raise TrustRefused("clock_naive", "clock must be timezone-aware")
    cur = cur.astimezone(timezone.utc)
    if cur >= exp:
        raise TrustRefused("expired", f"now={cur.isoformat()} >= expires_at={exp.isoformat()}")
    return cur


# --------------------------------------------------------------------------------------
# 信任根
# --------------------------------------------------------------------------------------
class TrustPolicy:
    """只读策略视图。生产实例只能来自 production_trust()（文件字节 SHA 校验）；fixture 实例只能来自 FixtureTrust（内存、显式隔离）。"""

    def __init__(self, raw: dict, *, origin: str, policy_sha256: str):
        self.raw, self.origin, self.sha256 = raw, origin, policy_sha256
        def _key(r):
            k = r.get("sha256") or r.get("record_sha256")
            if not HEX64.fullmatch(k or ""):
                raise TrustRefused("trust_policy_invalid", "approval record without 64hex sha")
            return k
        self.authorities = {_key(r): r for r in raw.get("approved_release_authorities", [])}
        self.grants = {_key(r): r for r in raw.get("approved_execution_grants", [])}
        self.legacy_nonexpiring = set(raw.get("legacy_nonexpiring_authorities", []) or [])
        self.fixture_trust_allowed = bool(raw.get("production_fixture_trust_allowed", False))

    # ---- release authority ----
    def approve_authority(self, authority: dict, *, now: datetime | None = None) -> str:
        """返回记录 sha（通过）或 TrustRefused。顺序：shape → 字节 sha 在锚定列表 → tuple 匹配 → expiry（now < expiry）。"""
        if not isinstance(authority, dict) or authority.get("record_type") != AUTHORITY_RECORD_TYPE:
            raise TrustRefused("authority_invalid", "record_type")
        sha = record_sha256({k: v for k, v in authority.items() if k != "record_sha256"})
        rec = self.authorities.get(sha)
        if rec is None:
            raise TrustRefused("authority_not_trusted", f"record sha {sha[:12]} not in anchored policy ({self.origin}); authority=='root' label is not trust")
        if rec.get("kind") != authority.get("kind") or rec.get("corpus_version") != authority.get("corpus_version") \
                or rec.get("index_version") != authority.get("index_version") or rec.get("dataset_name") != authority.get("dataset_name") \
                or (rec.get("target") or {}) != (authority.get("target") or {}):
            raise TrustRefused("authority_tuple_mismatch", "policy record tuple != authority tuple")
        if sha in self.legacy_nonexpiring:
            return sha
        check_not_expired(authority.get("expires_at") or rec.get("expires_at"), now)
        return sha

    # ---- execution grant ----
    def approve_grant(self, grant: dict, *, plan_sha256: str, corpus_version: str, index_version: str, action: str, now: datetime | None = None) -> str:
        if not isinstance(grant, dict) or grant.get("record_type") != GRANT_RECORD_TYPE:
            raise TrustRefused("grant_invalid", "record_type")
        sha = record_sha256({k: v for k, v in grant.items() if k != "record_sha256"})
        rec = self.grants.get(sha)
        if rec is None:
            raise TrustRefused("grant_not_trusted", f"record sha {sha[:12]} not in anchored policy ({self.origin})")
        if rec.get("execution_plan_sha256") != plan_sha256 or rec.get("corpus_version") != corpus_version or rec.get("index_version") != index_version \
                or action not in (rec.get("allowed_actions") or []):
            raise TrustRefused("grant_tuple_mismatch", "plan/corpus/index/action")
        check_not_expired(grant.get("expires_at") or rec.get("expires_at"), now)   # execution grants are always finite (no legacy path)
        return sha


def production_trust(repo, *, policy_sha256: str = TRUST_POLICY_SHA256, policy_rel: str = TRUST_POLICY_REL) -> TrustPolicy:
    """生产信任根：只读 root 策略文件；字节 SHA 必须等于锚定常量；否则受控拒绝（零连接）。
    caller 不能替换路径或 hash（参数存在仅为测试注入；生产 CLI 只用默认值）。"""
    if policy_sha256 != TRUST_POLICY_SHA256 or policy_rel != TRUST_POLICY_REL:
        raise TrustRefused("trust_policy_pinned", "production trust policy path/sha are pinned constants; caller substitution refused")
    p = (Path(repo) / TRUST_POLICY_REL)
    if not p.is_file():
        raise TrustRefused("trust_policy_missing", TRUST_POLICY_REL)
    raw_bytes = p.read_bytes()
    got = hashlib.sha256(raw_bytes).hexdigest()
    if got != TRUST_POLICY_SHA256:
        raise TrustRefused("trust_policy_drift", f"sha {got[:12]} != pinned {TRUST_POLICY_SHA256[:12]}")
    try:
        raw = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise TrustRefused("trust_policy_corrupt", type(e).__name__) from None
    if raw.get("schema") != POLICY_SCHEMA or raw.get("issuer") != "root" or raw.get("stage") != "M6-B3":
        raise TrustRefused("trust_policy_invalid", "schema/issuer/stage")
    return TrustPolicy(raw, origin="production:pinned-policy", policy_sha256=got)


class FixtureTrust(TrustPolicy):
    """SYNTHETIC / FIXTURE ONLY：内存中的显式隔离 trust context（自有 fixture 用）。生产 CLI 永不构造；origin 标记 fixture。"""

    def __init__(self, authorities: list, grants: list, *, legacy_nonexpiring=()):
        recs_a = [{**{k: v for k, v in a.items() if k != "record_sha256"}, "record_sha256": record_sha256(a)} for a in authorities]
        recs_g = [{**{k: v for k, v in g.items() if k != "record_sha256"}, "record_sha256": record_sha256(g)} for g in grants]
        super().__init__({"approved_release_authorities": recs_a, "approved_execution_grants": recs_g, "legacy_nonexpiring_authorities": list(legacy_nonexpiring),
                          "production_fixture_trust_allowed": True}, origin="FIXTURE:in-memory (NOT production)", policy_sha256="0" * 64)


class RegistryTrustView:
    """r4：anchor+registry 信任视图（与 TrustPolicy 同形的 approve_grant / approve_authority）。
    生产 CLI / operator **只**构造本视图：grant → execution registry、authority → release registry；
    记录按 canonical-record SHA 在锚定 registry 中成员资格批准 + registry tuple 核 + 有限 expiry（真实时钟，默认 now=None → 系统 UTC）。
    registries=null → 受控拒绝（registry_not_anchored → TrustRefused）。本视图不读任何 caller 提供的 policy 路径/sha。"""

    origin = "production:root-anchor+registry"
    fixture_trust_allowed = False

    def __init__(self, anchor):
        if anchor is None or not callable(getattr(anchor, "approve_record", None)):
            raise TrustRefused("anchor_required", "RegistryTrustView needs the resolved root anchor object")
        self.anchor = anchor

    def approve_grant(self, grant: dict, *, plan_sha256: str, corpus_version: str, index_version: str, action: str, now: datetime | None = None) -> str:
        if not isinstance(grant, dict) or grant.get("record_type") != GRANT_RECORD_TYPE:
            raise TrustRefused("grant_invalid", "record_type")
        # 期望值来自**已批准计划**（调用方传入），绝不取 grant 自值
        if grant.get("execution_plan_sha256") != plan_sha256 or grant.get("corpus_version") != corpus_version or grant.get("index_version") != index_version:
            raise TrustRefused("grant_tuple_mismatch", "plan/corpus/index (expected values come from the approved plan, not the grant)")

        def _need_action(rec):
            if action not in (rec.get("allowed_actions") or []):
                raise TrustRefused("grant_action_forbidden", action)
        try:
            return self.anchor.approve_record("execution", grant, now=now, extra_checks=_need_action)
        except TrustRefused:
            raise
        except Exception as e:  # noqa: BLE001 — ProvisioningRefused（任何模块实例）→ TrustRefused 受控码
            raise TrustRefused(getattr(e, "code", type(e).__name__), getattr(e, "detail", "")) from None

    def approve_authority(self, authority: dict, *, now: datetime | None = None, require_payload_sha256: bool = True) -> str:
        if not isinstance(authority, dict) or authority.get("record_type") != AUTHORITY_RECORD_TYPE:
            raise TrustRefused("authority_invalid", "record_type")

        def _payload_bound(rec):
            bound = (rec.get("tuple") or {}).get("release_payload_sha256")            # the registry binds the payload digest in its tuple (root approval locks the ACTUAL payload)
            if require_payload_sha256 and not HEX64.fullmatch(str(bound or "")):
                raise TrustRefused("release_payload_unbound", "release registry record tuple must bind the release payload digest (actual dataset/doc/chunk IDs)")
        try:
            return self.anchor.approve_record("release", authority, now=now, extra_checks=_payload_bound, require_tuple_keys=("release_payload_sha256",) if require_payload_sha256 else ())
        except TrustRefused:
            raise
        except Exception as e:  # noqa: BLE001
            raise TrustRefused(getattr(e, "code", type(e).__name__), getattr(e, "detail", "")) from None


__all__ = ["TRUST_POLICY_REL", "TRUST_POLICY_SHA256", "POLICY_SCHEMA", "AUTHORITY_RECORD_TYPE", "GRANT_RECORD_TYPE", "CANONICAL", "RECORD_HASH_EXCLUDED_KEYS",
           "TrustRefused", "TrustPolicy", "FixtureTrust", "RegistryTrustView",
           "production_trust", "record_sha256", "canonical_bytes", "parse_expires_at", "check_not_expired"]
