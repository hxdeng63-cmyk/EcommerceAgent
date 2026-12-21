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
    "actions": ("initialize", "probe", "load_text", "create_dataset", "upload", "parse", "load_index_map", "publish", "initialize_recovery"),
    "recovery_scope": "initialize_recovery", "recovery_action": "initialize_recovery",   # revision12: distinct execution scope/action for owned-partial initialization recovery
    "stage_order": ("initialize", "probe", "root_adoption_of_probe_result", "full_load_and_index", "post_get_release_approval", "publish"),
    "record_hash_excluded_keys": ("sha256", "record_sha256"),
    "release_version_rule": "m6-release-version@1",
    "release_payload_rule": "m6-release-payload@1",
    "execution_scope_rule": "m6-execution-scope@1",          # revision9 (ROOT-R8-PROBE-CAP): stage + exact cap bound in the approved record bytes and the registry tuple
}
# (ROOT-R8-PROBE-CAP) 执行范围：许可记录必须显式声明 execution_scope，且 registry tuple 逐键绑定（与 plan/CV/IV 同级），因此调用方无法自贴 stage 标签。
#   initialize : 只允许 initialize（不能 load / index）
#   probe      : initialize + probe + RF 4 动作；load/index 只允许**冻结** batch 0 probe keys（<= PROBE_KEYS_MAX，来自计划）；full 一律拒绝
#   full       : 允许 load_text + RF 4 动作用于全部计划批次（可 resume）；不要求 probe 动作作为隐式旁路
#   window     : (source30, R2 第 5 页) 只允许 stage window——计划内一个窗口的一个切片（≤ WINDOW_KEYS_MAX 键）；九个 scope_window_* 绑定键全部必填并进入 registry tuple；
#                window 许可不接受任何其它 stage，旧 full/probe 真实许可也不携带窗口键、不能授权窗口语义
WINDOW_KEYS_MAX = 2000            # (source30) 与 services/m6_review_execution_v2.WINDOW_KEYS_MAX 相同（本模块不导入 EXEC，保持同值）
WINDOW_MAX_ATTEMPTS = 3
WINDOW_REPARSE_BUDGET_MAX = 1
WINDOW_DEADLINE_S_MAX = 2700
EXECUTION_SCOPES = {
    "initialize": {"label": "initialize_only", "stages": ("initialize",)},
    "probe": {"label": "probe_only", "stages": ("initialize", "probe"), "max_keys": "plan_probe_keys"},
    "full": {"label": "full_all_batches", "stages": ("full",), "max_keys": "plan_all_keys"},
    "initialize_recovery": {"label": "owned_partial_recovery", "stages": ("initialize_recovery",), "requires_adoption": True},
    # (source30, R2 第 5 页) 分窗口索引：一个许可只授权计划内**一个**窗口的一个切片（≤ WINDOW_KEYS_MAX 键）；stage window 只接受 window 范围，window 范围也不接受
    # 任何其它 stage（initialize/probe/full/recovery）——旧 full/probe 真实许可不能授权新窗口语义。
    "window": {"label": "window_slice", "stages": ("window",), "max_keys": WINDOW_KEYS_MAX},
}
SCOPE_KEYS = ("execution_scope", "scope_probe_keys_sha256", "scope_n_keys")
_WINDOW_ID = re.compile(r"^w\d{3,}$")
# (source30) window-scope binding keys — every one is REQUIRED for scope window and is bound into the registry tuple (approve_record require_tuple_keys):
# window id, slice offset, slice size, canonical digest of the slice keys, attempt number / attempt budget, bounded re-parse budget, whole-window deadline, predecessor window id.
WINDOW_KEYS = ("scope_window_id", "scope_window_offset", "scope_window_n_keys", "scope_window_keys_sha256", "scope_window_attempt", "scope_window_max_attempts",
               "scope_window_reparse_budget", "scope_window_deadline_s", "scope_window_predecessor_id")
RECOVERY_SCOPE = "initialize_recovery"
RECOVERY_ACTION = "initialize_recovery"
ADOPTION_RECORD_TYPE = "m6-owned-partial-initialization@1"
ADOPTION_STATUS = "owned_partial_recovery_only"
RECOVERY_KEYS = ("owned_partial_adoption_path", "owned_partial_adoption_sha256", "owned_partial_origin_attempt_id", "owned_partial_snapshot_sha256")
PROFILE_PLAN_KEYS = ("profile_plan_binding_path", "profile_plan_binding_sha256")   # (revision13) optional pair: both-or-neither; probe/full only
COMPAT_RECORD_TYPE = "m6-profile-plan-compatibility@1"
COMPAT_STATUS = "approved_for_exact_execution_plan"
ADOPTION_INITIALIZED_STATUSES = ("owned_initialized_empty_namespace",)
READER_USER, WRITER_USER, ACCOUNT_HOST = "commerce_kb514_m6ro", "commerce_kb514_m6rw", "172.20.0.1"
COMPAT_REQUIRED = ("authority", "status", "profile_creation_plan_sha256", "execution_plan_sha256", "owned_initialization_adoption_path", "owned_initialization_adoption_sha256", "corpus_version", "index_version", "target", "dw_parent", "corpus_manifest_sha256", "accepted_keys_sha256", "sanitized_reviews_sha256", "index_identity_sha256")


def reject_c02_legacy(record):
    if isinstance(record, dict) and (any(isinstance(key, str) and key.startswith("c02_") for key in record)
                                    or any(isinstance(record.get(key), str) and record[key].startswith("m6-c02-")
                                           for key in ("record_type", "type", "generation"))):
        raise TrustRefused("c02_legacy_route", "C02 values require an explicit C02 route")


def scope_of(record: dict) -> dict:
    """许可记录声明的执行范围（形状层；信任层由 registry tuple 逐键核）。缺失/未知/自相矛盾 → TrustRefused（fail-closed）。"""
    if not isinstance(record, dict):
        raise TrustRefused("grant_invalid", "record")
    reject_c02_legacy(record)
    scope = record.get("execution_scope")
    if scope not in EXECUTION_SCOPES:
        raise TrustRefused("execution_scope_missing" if scope is None else "execution_scope_unknown", str(scope)[:40])
    if scope == "probe":
        cap = record.get("scope_n_keys")
        if not isinstance(cap, int) or isinstance(cap, bool) or not 1 <= cap <= 3 or not isinstance(record.get("scope_probe_keys_sha256"), str):
            raise TrustRefused("execution_scope_invalid", "probe scope needs scope_n_keys in 1..3 and scope_probe_keys_sha256")
    has_path, has_sha = "profile_plan_binding_path" in record, "profile_plan_binding_sha256" in record
    if has_path != has_sha:
        raise TrustRefused("profile_plan_binding_incomplete", "profile_plan_binding_path and profile_plan_binding_sha256 must be supplied together")
    if has_path and scope not in ("probe", "full"):
        raise TrustRefused("profile_plan_binding_scope_forbidden", "compatibility pair allowed only for probe/full scopes")
    # (revision18, ROOT-R17 RF resume) optional typed owned-partial-probe@2 pair for probe/full: both-or-neither, repo-relative public path + 64hex; the registry
    # tuple binds both keys (approve_record require_tuple_keys) so a copied grant field without membership is not authorization.
    has_pp_path, has_pp_sha = "owned_partial_probe_adoption_path" in record, "owned_partial_probe_adoption_sha256" in record
    if has_pp_path != has_pp_sha:
        raise TrustRefused("owned_partial_probe_binding_incomplete", "owned_partial_probe_adoption_path and owned_partial_probe_adoption_sha256 must be supplied together")
    if has_pp_path and scope not in ("probe", "full"):
        raise TrustRefused("owned_partial_probe_binding_scope_forbidden", "owned-partial-probe pair allowed only for probe/full scopes")
    if has_pp_path:
        ppath, psha = record.get("owned_partial_probe_adoption_path"), record.get("owned_partial_probe_adoption_sha256")
        if not (isinstance(ppath, str) and ppath.replace("\\", "/").startswith(("docs/", "Temp/")) and ".." not in ppath.replace("\\", "/").split("/") and not ppath.lower().endswith((".env", ".env.local"))
                and isinstance(psha, str) and len(psha) == 64 and all(c in "0123456789abcdef" for c in psha)):
            raise TrustRefused("owned_partial_probe_binding_invalid", "pair needs a repo-relative public docs/|Temp/ path and a 64hex sha256")
    if has_path:
        path, sha = record.get("profile_plan_binding_path"), record.get("profile_plan_binding_sha256")
        if not (isinstance(path, str) and path.replace("\\", "/").startswith(("docs/", "Temp/")) and ".." not in path.replace("\\", "/").split("/") and not path.lower().endswith((".env", ".env.local"))
                and isinstance(sha, str) and len(sha) == 64 and all(c in "0123456789abcdef" for c in sha)):
            raise TrustRefused("profile_plan_binding_invalid", "binding needs a repo-relative public docs/|Temp/ path and a 64hex sha256")
    stray = [k for k in WINDOW_KEYS if k in record]
    if scope != "window" and stray:
        raise TrustRefused("execution_scope_invalid", f"window binding keys ({','.join(stray[:2])}) are only valid for scope window; a probe/full permit never carries them")
    if scope == "window":
        # (source30) window scope: the nine binding keys are all REQUIRED and shape-checked here; the trust layer binds each into the registry tuple.
        def _int(key, lo, hi):
            v = record.get(key)
            if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
                raise TrustRefused("execution_scope_invalid", f"window scope needs {key} in {lo}..{hi}")
            return v
        wid = record.get("scope_window_id")
        if not isinstance(wid, str) or not _WINDOW_ID.match(wid):
            raise TrustRefused("execution_scope_invalid", "window scope needs scope_window_id of the form wNNN")
        _int("scope_window_offset", 0, 10 ** 9)
        _int("scope_window_n_keys", 1, WINDOW_KEYS_MAX)
        if not (isinstance(record.get("scope_window_keys_sha256"), str) and len(record["scope_window_keys_sha256"]) == 64 and all(c in "0123456789abcdef" for c in record["scope_window_keys_sha256"])):
            raise TrustRefused("execution_scope_invalid", "window scope needs scope_window_keys_sha256 as 64hex")
        attempt = _int("scope_window_attempt", 1, WINDOW_MAX_ATTEMPTS)
        if _int("scope_window_max_attempts", 1, WINDOW_MAX_ATTEMPTS) < attempt:
            raise TrustRefused("execution_scope_invalid", "scope_window_max_attempts must be >= scope_window_attempt")
        _int("scope_window_reparse_budget", 0, WINDOW_REPARSE_BUDGET_MAX)
        _int("scope_window_deadline_s", 1, WINDOW_DEADLINE_S_MAX)
        pred = record.get("scope_window_predecessor_id")
        if not isinstance(pred, str) or (pred != "" and not _WINDOW_ID.match(pred)) or pred == wid:
            raise TrustRefused("execution_scope_invalid", "window scope needs scope_window_predecessor_id ('' for the first window, else the previous window id)")
    if scope == RECOVERY_SCOPE:
        path = record.get("owned_partial_adoption_path")
        sha = record.get("owned_partial_adoption_sha256")
        origin = record.get("owned_partial_origin_attempt_id")
        snap = record.get("owned_partial_snapshot_sha256")
        if not (isinstance(path, str) and path.replace("\\", "/").startswith(("docs/", "Temp/")) and not path.lower().endswith((".env", ".json.local")) and ".." not in path
                and isinstance(sha, str) and len(sha) == 64 and all(c in "0123456789abcdef" for c in sha)
                and isinstance(origin, str) and origin.startswith("M6-B3-initialize-only-")
                and isinstance(snap, str) and len(snap) == 64):
            raise TrustRefused("execution_scope_invalid", "recovery scope needs owned_partial_adoption_path (repo-relative public docs/ or Temp/), 64hex sha256, origin attempt id and snapshot sha256")
    return {"execution_scope": scope, **{k: record.get(k) for k in SCOPE_KEYS[1:] + RECOVERY_KEYS[1:] + PROFILE_PLAN_KEYS + WINDOW_KEYS if record.get(k) is not None}}


def scope_allows(record: dict, *, stage: str, action: str, plan_state: dict | None = None, n_keys: int | None = None) -> None:
    """阶段门禁（Operator 与每次 mutation 的 gate 共用）：按**已批准记录**的 execution_scope 判定 stage/action/key 数。
    full 入口的 create_dataset 不再是 RF 共享动作的自动升级：probe 范围对 stage=full 一律拒绝。"""
    sc = scope_of(record)
    stage = "initialize" if stage == "initialize" else stage
    if stage == RECOVERY_SCOPE:                                         # recovery is its OWN stage: only the recovery scope admits it; no other scope does
        if sc["execution_scope"] != RECOVERY_SCOPE:
            raise TrustRefused("execution_scope_stage_forbidden", f"stage {RECOVERY_SCOPE} not allowed for scope {sc['execution_scope']}")
        return
    if sc["execution_scope"] == RECOVERY_SCOPE:                         # a recovery record never admits any other stage (initialize/probe/full)
        raise TrustRefused("execution_scope_stage_forbidden", f"recovery scope cannot run stage {stage}")
    if stage == "window":                                               # (source30) the window stage admits ONLY the window scope, and only within the slice cap
        if sc["execution_scope"] != "window":
            raise TrustRefused("execution_scope_stage_forbidden", f"stage window not allowed for scope {sc['execution_scope']}")
        try:
            req = int(n_keys)                                           # type: ignore[arg-type]
        except (TypeError, ValueError):
            req = -1
        if not 1 <= req <= int(record.get("scope_window_n_keys") or 0):
            raise TrustRefused("execution_scope_cap_exceeded", f"window cap {record.get('scope_window_n_keys')} < requested {n_keys}")
        return
    if sc["execution_scope"] == "window":                               # a window record never admits any other stage (initialize/probe/full)
        raise TrustRefused("execution_scope_stage_forbidden", f"window scope cannot run stage {stage}")
    if stage == "initialize":                                           # every scope may initialize IF the record carries the action (action check follows in the trust layer)
        return
    if sc["execution_scope"] == "initialize":
        raise TrustRefused("execution_scope_stage_forbidden", "initialize-only scope cannot load or index")
    if stage == "full":
        if sc["execution_scope"] != "full":
            raise TrustRefused("execution_scope_stage_forbidden", f"stage full not allowed for scope {sc['execution_scope']}")
        return
    if stage == "probe":
        if sc["execution_scope"] not in ("probe", "full"):
            raise TrustRefused("execution_scope_stage_forbidden", f"stage probe not allowed for scope {sc['execution_scope']}")
        if sc["execution_scope"] == "probe":
            if n_keys is None or not 1 <= n_keys <= int(record.get("scope_n_keys") or 0) or n_keys > 3:
                raise TrustRefused("execution_scope_cap_exceeded", f"probe cap {record.get('scope_n_keys')} < requested {n_keys}")
            if plan_state is not None:
                want = list((plan_state["plan"].get("probe") or {}).get("keys") or [])
                if n_keys != len(want) and n_keys > len(want):
                    raise TrustRefused("execution_scope_cap_exceeded", f"probe cap exceeds the plan probe rule ({len(want)})")
        return
    raise TrustRefused("execution_scope_stage_forbidden", f"stage {stage}")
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
        reject_c02_legacy(grant)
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


def load_owned_partial_adoption(repo, record: dict) -> dict:
    """按**已批准记录**绑定的 path + 64hex sha 加载 root owned-partial 采纳记录（仅 repo 内 public docs/ 或 Temp/ 路径；绝不读 .env/credential）。
    校验：文件字节 SHA == 记录绑定；record_type/status/authority/stage；recovery_contract（scope/action/file-hash 绑定/no create-drop-grant）；snapshot_sha256 == canonical digest(snapshot)；
    origin/plan/CV/IV/target 与记录及计划一致由调用方核。失败 → TrustRefused（fail-closed）。"""
    path = record.get("owned_partial_adoption_path"); want = record.get("owned_partial_adoption_sha256")
    if not isinstance(path, str) or not isinstance(want, str):
        raise TrustRefused("adoption_binding_missing", "recovery grant must bind the owned-partial adoption path + sha256")
    norm = path.replace("\\", "/")
    low = norm.lower()
    if norm.startswith("/") or ":" in norm or ".." in norm.split("/") or not norm.startswith(("docs/", "Temp/")) or low.endswith((".env", ".env.local")) or "/deploy/doris/" in low:
        raise TrustRefused("adoption_path_forbidden", "adoption record must be a repo-relative public docs/ or Temp/ path (never .env / credential paths)")
    if "profile" in low and low.endswith(".json") and "doris514" in low:
        raise TrustRefused("adoption_path_forbidden", "credential profile path refused")
    p = (Path(repo) / norm)
    if not p.is_file():
        raise TrustRefused("adoption_missing", norm)
    raw = p.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != want:
        raise TrustRefused("adoption_sha_mismatch", f"{got[:12]} != bound {want[:12]}")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise TrustRefused("adoption_invalid", "json") from None
    if not isinstance(doc, dict) or doc.get("record_type") != ADOPTION_RECORD_TYPE or doc.get("status") != ADOPTION_STATUS or doc.get("authority") != "root" or doc.get("stage") != "M6-B3":
        raise TrustRefused("adoption_invalid", "record_type/status/authority/stage")
    snap = doc.get("snapshot")
    if not isinstance(snap, dict) or not isinstance(doc.get("snapshot_sha256"), str) or hashlib.sha256(json.dumps(snap, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest() != doc["snapshot_sha256"]:
        raise TrustRefused("adoption_invalid", "snapshot_sha256 != canonical digest(snapshot)")
    rc = doc.get("recovery_contract") or {}
    if rc.get("required_scope") != RECOVERY_SCOPE or rc.get("required_action") != RECOVERY_ACTION or rc.get("required_grant_file_hash_binding") is not True or rc.get("no_create_drop_grant_or_row_DML") is not True or rc.get("no_permission_from_this_record_alone") is not True:
        raise TrustRefused("adoption_invalid", "recovery_contract")
    if record.get("owned_partial_snapshot_sha256") != doc["snapshot_sha256"]:
        raise TrustRefused("adoption_snapshot_mismatch", "grant-bound snapshot sha != adoption snapshot sha")
    if record.get("owned_partial_origin_attempt_id") != doc.get("origin_attempt_id"):
        raise TrustRefused("adoption_origin_mismatch", "grant-bound origin attempt != adoption origin")
    for k in ("corpus_version", "index_version"):
        if doc.get(k) != record.get(k):
            raise TrustRefused("adoption_version_mismatch", k)
    # (author17 fix) the HISTORICAL origin plan (the plan under which the partial objects were created) legitimately differs from the CURRENT recovery plan.
    # Historical ownership is authenticated by the approved adoption file SHA + origin attempt id + snapshot/evidence; the origin plan must only be a valid 64hex.
    # The CURRENT plan is validated against the LOADED plan (file sha == record-bound sha; registry tuple; Operator) — never against the historical origin, never from the record's self-value.
    if not (isinstance(doc.get("origin_plan_sha256"), str) and len(doc["origin_plan_sha256"]) == 64 and all(c in "0123456789abcdef" for c in doc["origin_plan_sha256"])):
        raise TrustRefused("adoption_invalid", "origin_plan_sha256 must be 64hex")
    tgt = doc.get("target") or {}
    if tgt.get("db") != (record.get("target") or {}).get("db") or sorted(tgt.get("tables") or []) != sorted((record.get("target") or {}).get("tables") or []):
        raise TrustRefused("adoption_target_mismatch", "db/tables")
    return doc


# (revision18, ROOT-R17) typed root record m6-owned-partial-probe@2: PHYSICAL OWNERSHIP of an existing RF dataset (created by an earlier plan) that the CURRENT
# plan may resume by exact ID — never a usability/retry permission by itself (runtime_usability_approved / actual_retry_authorized are false in the doc and
# are NOT required to be true). Three plan identities are kept apart: credential creation (r9, META profile only), RF object origin (r14, old receipt /
# root owner only), CURRENT (r15+, grant + every new receipt). The historical origin plan is authenticated by RAW public bytes SHA + identity comparison and
# is NEVER re-parsed through the current EXEC schema loader.
OWNED_PARTIAL_PROBE_V2_TYPE = "m6-owned-partial-probe@2"
OWNED_PARTIAL_PROBE_V2_STATUS = "owned_text_rows_and_empty_rf_dataset_index_pending"


def _hex64(v) -> bool:
    return isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def load_owned_partial_probe_v2(repo, record: dict, plan_state: dict, *, expected_origin_plan_sha256: str | None = None) -> dict:
    """Load + fully authenticate the root v2 record bound by the approved record's pair. Pure public-file IO; 0 adapters / 0 network / 0 private files.
    Fail-closed (TrustRefused) on: pair shape, path, file sha, record_type/status/authority/stage, origin attempt/plan sha, CV/IV/index identity,
    target / dw_parent / corpus witnesses vs the LOADED plan, RF target snapshot shape, origin receipt binding, root audit chain pins, or the record's
    self-declared authority flags. Returns the validated doc for the operator's bounded resume path."""
    path = record.get("owned_partial_probe_adoption_path"); want = record.get("owned_partial_probe_adoption_sha256")
    if not (isinstance(path, str) and isinstance(want, str) and _hex64(want)):
        raise TrustRefused("owned_partial_probe_binding_invalid", "path + 64hex sha required")
    norm = path.replace("\\", "/"); low = norm.lower()
    if norm.startswith("/") or ":" in norm or ".." in norm.split("/") or not norm.startswith(("docs/", "Temp/")) or low.endswith((".env", ".env.local")) or "/deploy/doris/" in low:
        raise TrustRefused("owned_partial_probe_path_forbidden", "repo-relative public docs/ or Temp/ path only")
    p = Path(repo) / norm
    if not p.is_file():
        raise TrustRefused("owned_partial_probe_missing", norm)
    raw = p.read_bytes()
    if hashlib.sha256(raw).hexdigest() != want:
        raise TrustRefused("owned_partial_probe_sha_mismatch", "file sha != bound sha")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise TrustRefused("owned_partial_probe_invalid", "json") from None
    if not isinstance(doc, dict) or doc.get("record_type") != OWNED_PARTIAL_PROBE_V2_TYPE or doc.get("status") != OWNED_PARTIAL_PROBE_V2_STATUS \
            or doc.get("authority") != "root" or doc.get("stage") != "M6-B3":
        raise TrustRefused("owned_partial_probe_invalid", "record_type/status/authority/stage")
    plan = plan_state["plan"]; idx = plan.get("index_identity") or {}
    if doc.get("corpus_version") != plan_state["corpus_version"] or doc.get("index_version") != plan_state["index_version"]:
        raise TrustRefused("owned_partial_probe_version_mismatch", "CV/IV differ from the CURRENT plan")
    if doc.get("index_identity_sha256") != plan_state["index_version"]:
        raise TrustRefused("owned_partial_probe_version_mismatch", "index_identity_sha256 != IV")
    tgt = doc.get("target") or {}
    if tgt.get("db") != plan.get("new_db") or sorted(tgt.get("tables") or []) != sorted(plan.get("tables") or []):
        raise TrustRefused("owned_partial_probe_target_mismatch", "db/tables differ from the CURRENT plan")
    par = doc.get("dw_parent") or {}; ipar = idx.get("dw_parent") or {}
    if any(par.get(k) != ipar.get(k) for k in ("db", "data_version", "manifest_sha256", "manifest_path")):
        raise TrustRefused("owned_partial_probe_parent_mismatch", "dw_parent differs from the CURRENT plan")
    cw = doc.get("corpus_witnesses") or {}; inp = plan.get("inputs") or {}
    if cw.get("corpus_manifest_sha256") != inp.get("corpus_manifest_sha256") or cw.get("accepted_keys_sha256") != inp.get("accepted_keys_sha256") or cw.get("sanitized_reviews_sha256") != inp.get("sanitized_reviews_sha256") \
            or cw.get("raw_source_data_version") != inp.get("raw_source_data_version"):
        raise TrustRefused("owned_partial_probe_corpus_mismatch", "corpus witnesses differ from the CURRENT plan inputs")
    if sorted(doc.get("probe_keys") or []) != sorted((plan.get("probe") or {}).get("keys") or []):
        raise TrustRefused("owned_partial_probe_keys_mismatch", "probe keys differ from the CURRENT plan")
    # origin: historical plan (raw public bytes SHA only; never re-parsed with the current schema loader)
    osha = doc.get("origin_execution_plan_sha256")
    if not _hex64(osha) or osha == plan_state["plan_file_sha256"]:
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin plan sha must be 64hex and differ from the CURRENT plan")
    if expected_origin_plan_sha256 is not None and osha != expected_origin_plan_sha256:
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan sha != expected RF origin")
    opath = doc.get("origin_execution_plan_path")
    if not (isinstance(opath, str) and opath.replace("\\", "/").startswith("docs/") and ".." not in opath.split("/")):
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin plan path must be a repo docs/ path")
    op = Path(repo) / opath
    if not op.is_file() or hashlib.sha256(op.read_bytes()).hexdigest() != osha:
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan bytes != declared sha")
    if not isinstance(doc.get("origin_attempt_id"), str) or not doc["origin_attempt_id"].startswith("M6-B3-probe-"):
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin_attempt_id")
    # the record is an OWNERSHIP doc, never a permission: these must be explicitly false
    for k in ("runtime_usability_approved", "actual_retry_authorized", "actual_probe_completed", "actual_full_load_or_index_authorized", "release_authorized", "default_activation"):
        if doc.get(k) is not False:
            raise TrustRefused("owned_partial_probe_invalid", f"{k} must be false in an ownership record")
    if doc.get("physical_ownership_adopted") is not True:
        raise TrustRefused("owned_partial_probe_invalid", "physical_ownership_adopted must be true")
    # RF target snapshot (exact identity + full config digest + critical projection + initial zero docs)
    rf = doc.get("RF_target") or {}
    rid = rf.get("id")
    if not (isinstance(rid, str) and re.fullmatch(r"[0-9a-f]{32}", rid) and rf.get("name") == plan_state["dataset_name"] and rf.get("embedding_model") == idx.get("embedding_model") \
            and rf.get("parser_id") == "general"):
        raise TrustRefused("owned_partial_probe_rf_invalid", "RF_target id/name/embedding_model/parser_id")
    if rf.get("absent") is not False or rf.get("owned") is not True or rf.get("identity_matches_receipt") is not True or type(rf.get("documents_verified")) is not int or rf.get("documents_verified") != 0 \
            or rf.get("documents_short_page_complete") is not True or rf.get("state") != "owned_empty_unpublished_dataset" or not _hex64(rf.get("config_observed_sha256")):
        raise TrustRefused("owned_partial_probe_rf_invalid", "RF_target snapshot/state")
    if rf.get("critical_leaves_typed_equal") is not True or not isinstance(rf.get("critical_observed"), dict):
        raise TrustRefused("owned_partial_probe_rf_invalid", "RF_target critical projection witness")
    # the root doc's own critical witness must be the typed projection of the audited leaves (typed: int vs bool vs list)
    crit = rf.get("critical_observed") or {}
    if not isinstance(crit, dict) or crit.get("parser_id") != "general" or not isinstance(crit.get("Extractor:AutoExtractDefault"), dict) or not isinstance(crit.get("GeneralChunker:SixApplesFall"), dict):
        raise TrustRefused("owned_partial_probe_rf_invalid", "critical_observed shape")
    ex = crit["Extractor:AutoExtractDefault"]; gc = crit["GeneralChunker:SixApplesFall"]
    if not (type(ex.get("keywords", {}).get("top_n")) is int and type(ex.get("questions", {}).get("top_n")) is int and type(ex.get("tags", {}).get("top_n")) is int
            and ex.get("summary", {}).get("enabled") is False and ex.get("metadata", {}).get("enabled") is False
            and type(gc.get("chunk_token_size")) is int and gc.get("chunk_token_size") == 512 and gc.get("delimiters") == ["\n"] and gc.get("children_delimiters") == [] and type(gc.get("overlapped_percent")) is int):
        raise TrustRefused("owned_partial_probe_rf_invalid", "critical_observed typed leaves")

    # (revision19) root audit chain: strict public JSON (path escape / credential basename / duplicate keys refused) by exact FILE sha, then SEMANTIC LINKS to
    # the root doc — hashes alone are not an association. Every value is read from the REAL pinned original structure (no guessed fields).
    chain = {}
    for k, sk in (("independent_readonly_review", "independent_readonly_review_sha256"), ("root_readonly_disposition", "root_readonly_disposition_sha256"),
                  ("audit_result", "audit_result_sha256"), ("origin_dataset_created_receipt_path", "origin_dataset_created_receipt_sha256")):
        pp, ss = doc.get(k), doc.get(sk)
        if not (isinstance(pp, str) and _hex64(ss)):
            raise TrustRefused("owned_partial_probe_chain_invalid", k)
        chain[k] = _read_public_json_exact(repo, pp, ss, what="owned_partial_probe_" + k)       # strict path / duplicate-key / sha
    # origin receipt = the PHYSICAL CREATION evidence of the old failed attempt (status parser_readback_mismatch is the old failure, NOT usability)
    orec = chain["origin_dataset_created_receipt_path"]
    if orec.get("plan_sha256") != osha:                                                    # receipt plan == RF object ORIGIN (r14), never the current plan
        raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "origin receipt plan_sha256 != RF origin plan")
    if orec.get("status") != "parser_readback_mismatch":
        raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "origin receipt must carry the old parser_readback_mismatch status")
    for k in ("corpus_version", "index_version"):
        if orec.get(k) != doc.get(k):
            raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", k)
    if orec.get("dataset_id") != rf.get("id") or orec.get("name") != rf.get("name") or orec.get("embedding_model") != rf.get("embedding_model"):
        raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "receipt id/name/embedding_model != root RF_target")
    if orec.get("parser_config_applied_observed") != rf.get("config_observed_sha256"):
        raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "receipt observed config digest != root snapshot digest")
    # historical RAW origin plan (public bytes already sha-verified above): identity / target / parent / corpus == current — WITHOUT the current schema loader
    try:
        oplan = json.loads(op.read_bytes().decode("utf-8"), object_pairs_hook=lambda pairs: _strict_pairs(pairs, "origin_plan"))
    except (UnicodeDecodeError, ValueError):
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin plan json") from None
    if not isinstance(oplan, dict):
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin plan not an object")
    oidx = oplan.get("index_identity") or {}; oinp = oplan.get("inputs") or {}
    if oplan.get("corpus_version") != plan_state["corpus_version"] or oplan.get("index_version") != plan_state["index_version"] or oidx.get("corpus_version") != plan_state["corpus_version"]:
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan CV/IV != current")
    if oplan.get("dataset_name") != plan_state["dataset_name"] or oidx.get("embedding_model") != idx.get("embedding_model"):
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan dataset_name/embedding_model != current")
    otgt = oidx.get("target") or {}
    if (otgt.get("db") != (idx.get("target") or {}).get("db") or otgt.get("text_table") != (idx.get("target") or {}).get("text_table")
            or otgt.get("map_table") != (idx.get("target") or {}).get("map_table") or oplan.get("new_db") != plan.get("new_db") or sorted(oplan.get("tables") or []) != sorted(plan.get("tables") or [])):
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan target != current")
    opar = oidx.get("dw_parent") or {}
    if any(opar.get(k) != ipar.get(k) for k in ("db", "data_version", "manifest_sha256", "manifest_path")):
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan dw_parent != current")
    if any(oinp.get(k) != inp.get(k) for k in ("corpus_manifest_sha256", "accepted_keys_sha256", "sanitized_reviews_sha256", "raw_source_data_version")):
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan corpus witnesses != current")
    if oidx.get("parser_config") != idx.get("parser_config") or oidx.get("chunk_spec") != idx.get("chunk_spec"):
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan parser_config/chunk_spec != current")
    # independent readonly review: PASS verdict; its partial_server_facts link the SAME RF identity + config + zero docs to the root doc
    rev = chain["independent_readonly_review"]
    if rev.get("verdict") != "pass" or rev.get("readonly_audit_verdict") != "pass" or rev.get("independent_from_author") is not True:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "readonly review verdict")
    if rev.get("producer_session") != doc.get("origin_producer_session") or rev.get("producer_actual_turn") != doc.get("origin_producer_actual_turn") \
            or rev.get("code_producer_actual_turn") != doc.get("origin_code_producer_actual_turn") or rev.get("code_revision") != doc.get("origin_code_revision"):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review producer/code identity != root doc origin")
    psf = rev.get("partial_server_facts") or {}
    if psf.get("status") != "pass" or psf.get("rf_identity") != {"id": rf.get("id"), "name": rf.get("name"), "embedding_model": rf.get("embedding_model"), "parser_id": rf.get("parser_id"), "absent": False, "identity_matches_receipt": True}:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review partial_server_facts.rf_identity != root RF_target")
    if psf.get("text_count") != 3 or psf.get("map_count") != 0 or psf.get("all_match") is not True:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review partial_server_facts text/map counts")
    if (psf.get("rf_config") or {}).get("observed_config_sha256") != rf.get("config_observed_sha256") or (psf.get("rf_config") or {}).get("matches_frozen_attempt_receipt") is not True \
            or (psf.get("rf_config") or {}).get("all_critical_leaves_typed_equal") is not True:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review rf_config != root snapshot digest / typed leaves")
    if rev.get("created_dataset_identity_verified") is not True or rev.get("critical_leaves_match") is not True or rev.get("zero_documents_verified") is not True:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review identity/critical/zero-doc verifications")
    # root disposition: readonly audit PASS; partial_server_facts carry the same identity/config; zero docs; created identity verified
    disp = chain["root_readonly_disposition"]
    if disp.get("authority") != "root" or disp.get("native_verdict") != "pass" or disp.get("readonly_audit_verdict") != "pass":
        raise TrustRefused("owned_partial_probe_chain_mismatch", "disposition verdict")
    if disp.get("review") != doc.get("independent_readonly_review") or disp.get("review_sha256") != doc.get("independent_readonly_review_sha256"):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "disposition review pin != root doc pin")
    dpsf = disp.get("partial_server_facts") or {}
    if dpsf.get("status") != "pass" or dpsf.get("rf_identity") != psf.get("rf_identity") or dpsf.get("text_count") != 3 or dpsf.get("map_count") != 0:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "disposition partial_server_facts != review facts")
    if (dpsf.get("rf_config") or {}).get("observed_config_sha256") != rf.get("config_observed_sha256") or (dpsf.get("rf_config") or {}).get("all_critical_leaves_typed_equal") is not True:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "disposition rf_config != root snapshot")
    if disp.get("created_dataset_identity_verified") is not True or disp.get("zero_documents_verified") is not True:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "disposition identity/zero-doc verification flags")
    # live audit result: 0 mutations; exact RF identity; config proof == root snapshot with every critical leaf typed-equal; documents 0 empty short-page-complete
    aud = chain["audit_result"]
    if aud.get("mutations") != 0 or aud.get("exit_code") != 0 or aud.get("manual_credential_reads_or_hashes") != 0 or aud.get("retry_authorized") is not False:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "audit mutations/exit/credentials/retry")
    art = aud.get("rf_target") or {}
    if art.get("id") != rf.get("id") or art.get("name") != rf.get("name") or art.get("embedding_model") != rf.get("embedding_model") or art.get("parser_id") != rf.get("parser_id") \
            or art.get("absent") is not False or art.get("identity_matches_receipt") is not True:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "audit rf_target != root RF_target")
    acp = aud.get("rf_config_proof") or {}
    if acp.get("observed_config_sha256") != rf.get("config_observed_sha256") or acp.get("matches_frozen_attempt_receipt") is not True:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "audit config proof != root snapshot")
    leaves = acp.get("critical_leaf_proofs") or []
    if len(leaves) < 10 or not all(isinstance(l, dict) and l.get("present_and_equal") is True and isinstance(l.get("actual_type"), str) for l in leaves):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "audit critical leaf proofs")
    adocs = aud.get("rf_documents") or {}
    if adocs.get("count") != 0 or adocs.get("returned") != [] or adocs.get("empty") is not True or adocs.get("short_page_complete") is not True:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "audit rf_documents != zero-doc complete")
    return doc


# (revision23, ROOT legacy TEXT-PROBE pair) typed root record m6-owned-partial-probe@1 / status owned_text_rows_index_pending: the LEGACY text-only ownership
# doc (owned text rows, index map 0, RF historically ABSENT). It owns TEXT ROWS ONLY — its RF_target is a historical observation, never an adoption of any
# existing RF dataset (that is the @2 contract) and never a usability / retry / release permission. It is NOT the initialization-recovery record
# (m6-owned-partial-initialization@1 + owned_partial_adoption_* pair), whose loader/recovery path is untouched. Same strong contract as @2: exact FILE sha,
# strict JSON, every identity vs the LOADED plan, the pinned chain (load receipt / independent review / root disposition / physical initialization owner)
# read by exact sha AND linked semantically — checked against the ACTUAL v1 fields (flat path + separate _sha256 pins; no index_identity_sha256 /
# corpus_witnesses / RF config proof exist in @1). The historical origin plan sha is a TEXT-ROW origin only (raw sha, never re-parsed, never CURRENT).
OWNED_PARTIAL_PROBE_V1_TYPE = "m6-owned-partial-probe@1"
OWNED_PARTIAL_PROBE_V1_STATUS = "owned_text_rows_index_pending"
OWNED_PARTIAL_PROBE_V1_CHAIN = ("physical_initialization_owner", "load_receipt", "independent_review", "root_disposition")
OWNED_PARTIAL_PROBE_VARIANT_V1 = "text_only_v1"
OWNED_PARTIAL_PROBE_VARIANT_V2 = "rf_partial_v2"
OWNED_PARTIAL_PROBE_VARIANT_V3 = "owned_three_v3"
_PROBE_AUTHORITY_FLAGS = ("actual_probe_completed", "actual_retry_authorized", "actual_full_load_or_index_authorized", "release_authorized", "default_activation")
# the review / disposition records carry their own (differently named) authority flags; the ones they share with the doc must be false
_CHAIN_AUTHORITY_FLAGS = ("actual_full_load_or_index_authorized", "release_authorized", "default_activation", "ragflow_execution_approved")

# (source25 / revision25, ROOT-R8-PROBE-CAP follow-up) typed root record m6-owned-partial-probe@3 / status owned_three_docs_and_map_verified_index_pending:
# the COMPLETED three-review probe (3 text rows + 3 map rows + 3 RF documents with exactly one chunk each on the SAME owned dataset) physically adopted by
# root. It extends @2 (same owned RF dataset identity, same typed critical config projection) with the three document/chunk identities and the COMPLETE
# origin receipt chain of the old r21 plan (13 receipts: 1 resumed + 3 uploaded + 3 parse_requested + 3 chunked + 1 index_map_loaded + 1 load_batch +
# 1 load_plan), each read by exact FILE sha and linked semantically to the record. The historical r21 plan sha is the THREE-DOC / MAP origin (raw public
# bytes SHA; identity re-parsed, never loaded with the current schema loader, never CURRENT); the old receipts remain r21 identity and are accepted ONLY
# through the typed @3 allowlist (OP._receipts / FileReceiptStore binding view) — never rewritten, never loosened to foreign records. The root F6 facts
# record (m6-owned-completed-three-review-probe-root-facts@1), the independent readonly review and the root disposition are upstream FACTS pinned by
# sha + semantic links; they are not themselves a loader type and never a permission. Same fail-closed contract as @1/@2; the old @1/@2 conditions are
# untouched. (source28 / R5, the ONLY authority change of code28) the origin resumed receipt's origin_attempt_id must equal the independent review's pinned
# on-disk value (static.dataset_resumed_verified.origin_attempt_id) — an authenticated cross-link, not a guess: that value names the dataset's initial
# attempt (real chain "M6-B3-probe-v5"), not the probe attempt (v7) nor the current attempt, and the real 13 receipts are never rewritten.
OWNED_PARTIAL_PROBE_V3_TYPE = "m6-owned-partial-probe@3"
OWNED_PARTIAL_PROBE_V3_STATUS = "owned_three_docs_and_map_verified_index_pending"
OWNED_PARTIAL_PROBE_V3_CHAIN = ("root_physical_adoption", "independent_readonly_review", "root_readonly_disposition")
OWNED_PARTIAL_PROBE_V3_ROOT_FACTS_TYPE = "m6-owned-completed-three-review-probe-root-facts@1"
OWNED_PARTIAL_PROBE_V3_ROOT_FACTS_STATUS = "completed_three_review_probe_independently_verified"
OWNED_PARTIAL_PROBE_V3_REVIEW_TYPE = "m6-b3-probe7-fresh-readonly-review@1"
OWNED_PARTIAL_PROBE_V3_RF_STATE = "owned_three_docs_three_chunks_map3"
OWNED_PARTIAL_PROBE_V3_DOC_FIELDS = ("review_key", "doc_id", "chunk_id", "content_sha256", "body_sha256", "header_sha256", "name")
# the COMPLETE origin chain of the completed probe: exact multiset of receipt kinds (13 receipts, r21 identity)
OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS = {"dataset_resumed_verified": 1, "doc_uploaded": 3, "doc_parse_requested": 3, "doc_chunked": 3, "index_map_loaded": 1, "load_batch": 1, "load_plan": 1}
OWNED_PARTIAL_PROBE_V3_REVIEW_TYPED_FLAGS = ("readonly_audit_pass", "text3_exact_verified", "index_map3_exact_verified", "same_existing_dataset_verified", "dataset_config_verified", "documents3_exact_verified",
                                             "chunks3_content_sha_verified", "no_new_dataset_or_old_receipt_rewrite", "author_execution_within_scope", "current_review_within_scope", "ready_for_future_full_load_scope")
OWNED_PARTIAL_PROBE_V3_DISPOSITION_VERIFIED_FLAGS = ("readonly_audit_pass", "text3_exact_verified", "index_map3_exact_verified", "same_existing_dataset_verified", "dataset_config_verified", "documents3_exact_verified",
                                                     "chunks3_content_sha_verified", "no_new_dataset_or_old_receipt_rewrite", "ready_for_future_full_load_scope")
_CHAIN_WRITE_FLAGS = ("actual_probe_write_authorized", "actual_full_load_or_index_authorized", "release_authorized", "default_activation", "full_b3_complete", "full_project_complete")


def _load_probe_pair_doc(repo, record: dict):
    """Pair shape → public path → exact FILE sha → strict JSON (duplicate keys refused). Shared by the typed dispatcher and both variant loaders."""
    path = record.get("owned_partial_probe_adoption_path"); want = record.get("owned_partial_probe_adoption_sha256")
    if not (isinstance(path, str) and isinstance(want, str) and _hex64(want)):
        raise TrustRefused("owned_partial_probe_binding_invalid", "path + 64hex sha required")
    norm = path.replace("\\", "/"); low = norm.lower()
    if norm.startswith("/") or ":" in norm or ".." in norm.split("/") or not norm.startswith(("docs/", "Temp/")) or low.endswith((".env", ".env.local")) or "/deploy/doris/" in low:
        raise TrustRefused("owned_partial_probe_path_forbidden", "repo-relative public docs/ or Temp/ path only")
    p = Path(repo) / norm
    if not p.is_file():
        raise TrustRefused("owned_partial_probe_missing", norm)
    raw = p.read_bytes()
    if hashlib.sha256(raw).hexdigest() != want:
        raise TrustRefused("owned_partial_probe_sha_mismatch", "file sha != bound sha")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=lambda pairs: _strict_pairs(pairs, "owned_partial_probe"))
    except (UnicodeDecodeError, ValueError, TrustRefused):
        raise TrustRefused("owned_partial_probe_invalid", "json/duplicate-key") from None
    if not isinstance(doc, dict):
        raise TrustRefused("owned_partial_probe_invalid", "not an object")
    return doc


def load_owned_partial_probe_v1(repo, record: dict, plan_state: dict) -> dict:
    """Load + fully authenticate the LEGACY text-only root record m6-owned-partial-probe@1 bound by the approved record's probe pair. Pure public-file IO;
    0 adapters / 0 network / 0 private files. Fail-closed (TrustRefused) on: pair shape, path, file sha, record_type/status/authority/stage, origin attempt /
    plan sha, CV/IV, target / dw_parent / probe keys vs the LOADED plan, text-row proofs + row counts, the historical ABSENT RF snapshot, and the pinned
    chain (exact sha + semantic links). Returns the validated doc; grants TEXT-ROW ownership only (the operator's RF gate stays the normal one)."""
    doc = _load_probe_pair_doc(repo, record)
    if doc.get("record_type") != OWNED_PARTIAL_PROBE_V1_TYPE or doc.get("status") != OWNED_PARTIAL_PROBE_V1_STATUS or doc.get("authority") != "root" or doc.get("stage") != "M6-B3":
        raise TrustRefused("owned_partial_probe_invalid", "record_type/status/authority/stage")
    plan = plan_state["plan"]; idx = plan.get("index_identity") or {}; inp = plan.get("inputs") or {}; probe = plan.get("probe") or {}
    if doc.get("corpus_version") != plan_state["corpus_version"] or doc.get("index_version") != plan_state["index_version"]:
        raise TrustRefused("owned_partial_probe_version_mismatch", "CV/IV differ from the CURRENT plan")
    tgt = doc.get("target") or {}
    if tgt.get("db") != plan.get("new_db") or sorted(tgt.get("tables") or []) != sorted(plan.get("tables") or []):
        raise TrustRefused("owned_partial_probe_target_mismatch", "db/tables differ from the CURRENT plan")
    par = doc.get("dw_parent") or {}; ipar = idx.get("dw_parent") or {}
    if any(par.get(k) != ipar.get(k) for k in ("db", "data_version", "manifest_sha256", "manifest_path")):
        raise TrustRefused("owned_partial_probe_parent_mismatch", "dw_parent differs from the CURRENT plan")
    keys = doc.get("probe_keys")
    if not isinstance(keys, list) or not keys or sorted(keys) != sorted(probe.get("keys") or []):
        raise TrustRefused("owned_partial_probe_keys_mismatch", "probe keys differ from the CURRENT plan")
    # origin: historical plan = TEXT-ROW origin only (raw public bytes SHA; never re-parsed; must differ from the CURRENT plan)
    osha = doc.get("origin_execution_plan_sha256")
    if not _hex64(osha) or osha == plan_state["plan_file_sha256"]:
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin plan sha must be 64hex and differ from the CURRENT plan")
    if not isinstance(doc.get("origin_attempt_id"), str) or not doc["origin_attempt_id"].startswith("M6-B3-probe-"):
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin_attempt_id")
    for k in _PROBE_AUTHORITY_FLAGS:
        if doc.get(k) is not False:
            raise TrustRefused("owned_partial_probe_invalid", k)
    # RF_target: historical ABSENT snapshot only (query identity == planned dataset name); never an adoption of an existing dataset
    rf = doc.get("RF_target") or {}
    if rf.get("absent") is not True or rf.get("returned") != [] or rf.get("short_page_complete") is not True or rf.get("query_name") != plan.get("dataset_name") \
            or not isinstance(rf.get("page"), int) or isinstance(rf.get("page"), bool) or rf.get("page") != 1 \
            or not isinstance(rf.get("page_size"), int) or isinstance(rf.get("page_size"), bool) or rf.get("page_size") <= 0:
        raise TrustRefused("owned_partial_probe_rf_invalid", "@1 RF_target must be the historical absent snapshot of the planned dataset")
    # text rows: exactly the probe keys; every row proves the CURRENT CV / parent / source / batch and the frozen text sha (body sha recomputed in memory == frozen)
    rows = doc.get("text_rows"); rc = doc.get("row_counts") or {}
    if not isinstance(rows, list) or len(rows) != len(keys) or not all(isinstance(r, dict) for r in rows) or sorted(r.get("review_key") for r in rows) != sorted(keys):
        raise TrustRefused("owned_partial_probe_rows_invalid", "text_rows must cover exactly the probe keys")
    for r in rows:
        m = r.get("metadata") or {}
        if r.get("matches_frozen_record") is not True or r.get("body_persisted") is not False or m.get("review_key") != r.get("review_key") \
                or m.get("corpus_version") != plan_state["corpus_version"] or m.get("dw_parent_data_version") != ipar.get("data_version") \
                or m.get("source_data_version") != inp.get("raw_source_data_version") or m.get("batch_index") != probe.get("batch_index") \
                or not _hex64(m.get("text_sha256")) or r.get("computed_body_sha256") != m.get("text_sha256") \
                or not isinstance(m.get("sanitized_version"), str) or not m.get("sanitized_version"):
            raise TrustRefused("owned_partial_probe_rows_invalid", "text row proof differs from the CURRENT plan / frozen record")
    if rc.get("m6_review_text_v2") != len(rows) or rc.get("m6_review_index_map_v2") != 0 or doc.get("load_receipt_rows_inserted") != len(rows):
        raise TrustRefused("owned_partial_probe_rows_invalid", "row_counts / load_receipt_rows_inserted != text rows")
    # pinned chain: every link by exact FILE sha (strict JSON), then semantic links doc <-> receipt <-> review <-> disposition <-> physical owner
    chain = {}
    for k in OWNED_PARTIAL_PROBE_V1_CHAIN:
        cp, cs = doc.get(k), doc.get(k + "_sha256")
        if not (isinstance(cp, str) and _hex64(cs)):
            raise TrustRefused("owned_partial_probe_chain_invalid", k + " path + 64hex sha required")
        chain[k] = _read_public_json_exact(repo, cp, cs, what="owned_partial_probe_" + k)
    rec = chain["load_receipt"]
    if rec.get("plan_sha256") != osha or rec.get("status") != "loaded_unpublished" or rec.get("rows_inserted") != len(rows) or rec.get("rows_readback") != len(rows) \
            or rec.get("n_keys") != len(rows) or rec.get("corpus_version") != plan_state["corpus_version"] or rec.get("index_version") != plan_state["index_version"] \
            or rec.get("batch_index") != probe.get("batch_index") or rec.get("preexisting_verified") != 0 or rec.get("problems") != []:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "load receipt != text origin / row proofs")
    rv = chain["independent_review"]; facts = rv.get("partial_server_facts") or {}; lbr = facts.get("load_batch_receipt") or {}
    if rv.get("stage") != "M6-B3" or rv.get("verdict") != "pass" or rv.get("readonly_audit_verdict") != "pass" or rv.get("independent_from_author") is not True \
            or not isinstance(rv.get("reviewer_session"), str) or rv.get("reviewer_session") == doc.get("producer_session") \
            or any(rv.get(k) != doc.get(k) for k in ("producer_session", "producer_actual_turn", "code_producer_actual_turn", "code_revision")) \
            or facts.get("text_count") != len(rows) or facts.get("map_count") != 0 or facts.get("exact_rows") != len(rows) or facts.get("all_match") is not True \
            or facts.get("bodies_persisted") is not False or sorted(facts.get("keys") or []) != sorted(keys) \
            or any(facts.get("rf", {}).get(k) != rf.get(k) if isinstance(facts.get("rf"), dict) else True for k in ("query_name", "page", "page_size", "returned", "short_page_complete", "absent")) \
            or lbr.get("path") != doc.get("load_receipt") or lbr.get("sha256") != doc.get("load_receipt_sha256") or lbr.get("rows_inserted") != len(rows) \
            or lbr.get("rows_readback") != len(rows) or lbr.get("n_keys") != len(rows) or lbr.get("status") != "loaded_unpublished" or lbr.get("plan_sha256") != osha \
            or rv.get("n_failures") != 0 or (rv.get("counts") or {}).get("mutations") != 0 or any(rv.get(k) is not False for k in _CHAIN_AUTHORITY_FLAGS):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "independent review != doc / server facts")
    disp = chain["root_disposition"]   # (real v1 field names) the disposition closes the turn: producer_actual_closed_turn / reviewer_actual_closed_turn
    if disp.get("authority") != "root" or disp.get("stage") != "M6-B3" or disp.get("native_verdict") != "pass" or disp.get("readonly_audit_verdict") != "pass" \
            or disp.get("review") != doc.get("independent_review") or disp.get("review_sha256") != doc.get("independent_review_sha256") \
            or disp.get("reviewer_session") != rv.get("reviewer_session") or disp.get("reviewer_actual_closed_turn") != rv.get("actual_turn") \
            or disp.get("partial_server_facts") != facts or disp.get("producer_actual_closed_turn") != doc.get("producer_actual_turn") \
            or any(disp.get(k) != doc.get(k) for k in ("producer_session", "code_producer_actual_turn", "code_revision")) \
            or any(disp.get(k) is not False for k in _CHAIN_AUTHORITY_FLAGS):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "root disposition != doc / review")
    own = chain["physical_initialization_owner"]; otgt = own.get("target") or {}
    if own.get("authority") != "root" or own.get("record_type") != "m6-owned-initialization-root-adoption@1" or own.get("stage") != "M6-B3" \
            or own.get("status") != "owned_initialized_empty_namespace" or own.get("initialization_complete") is not True \
            or own.get("corpus_version") != plan_state["corpus_version"] or own.get("index_version") != plan_state["index_version"] \
            or otgt.get("db") != tgt.get("db") or otgt.get("parent_data_version") != ipar.get("data_version") or sorted(otgt.get("tables") or []) != sorted(tgt.get("tables") or []):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "physical initialization owner != owned namespace / CURRENT plan")
    return doc


def _probe_v3_origin_receipts(repo, doc, rf, plan_state, osha):
    """The COMPLETE r21 origin chain: exactly 13 receipts (exact kind multiset), each read as strict public JSON by exact FILE sha, each bound to the r21
    origin plan + the record's CV/IV and linked SEMANTICALLY to the RF target / owned documents / current inputs. Returns the parsed receipts by kind."""
    ent = doc.get("origin_receipts")
    if not isinstance(ent, list) or len(ent) != sum(OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS.values()):
        raise TrustRefused("owned_partial_probe_origin_receipts_invalid", "origin_receipts must list the complete 13-receipt chain")
    kinds = {}
    paths = set()
    for e in ent:
        if not (isinstance(e, dict) and e.get("name") in OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS and isinstance(e.get("path"), str) and _hex64(e.get("file_sha256"))):
            raise TrustRefused("owned_partial_probe_origin_receipts_invalid", "each entry needs a known kind + path + 64hex file sha")
        if e["path"] in paths:
            raise TrustRefused("owned_partial_probe_origin_receipts_invalid", "duplicate origin receipt path")
        paths.add(e["path"])
        r = _read_public_json_exact(repo, e["path"], e["file_sha256"], what="owned_partial_probe_origin_receipt")       # raw bytes SHA, never re-serialized
        for k in ("plan_sha256", "corpus_version", "index_version"):
            if r.get(k) != {"plan_sha256": osha, "corpus_version": doc["corpus_version"], "index_version": doc["index_version"]}[k]:
                raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", f"origin receipt {e['name']} {k} != r21 origin / record")
        kinds.setdefault(e["name"], []).append(r)
    if {k: len(v) for k, v in kinds.items()} != OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS:
        raise TrustRefused("owned_partial_probe_origin_receipts_invalid", "origin receipt kinds != the exact 13-receipt multiset")
    owned = {d["review_key"]: d for d in doc["owned_documents"]}; inp = (plan_state["plan"].get("inputs") or {}); idx = plan_state["plan"].get("index_identity") or {}
    # (1) dataset_resumed_verified — the v5 same-ID resume receipt: old plan (r21), same dataset identity, zero docs at that time, verified parser readback
    (rs,) = kinds["dataset_resumed_verified"]
    if rs.get("dataset_id") != rf.get("id") or rs.get("name") != rf.get("name") or rs.get("embedding_model") != rf.get("embedding_model") or rs.get("created_this_attempt") is not False \
            or rs.get("documents_initial") != 0 or rs.get("parser_readback") != "verified" or rs.get("full_config_sha256") != rf.get("config_observed_sha256"):
        raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "resumed receipt identity/readback != root RF_target")
    if not isinstance(rs.get("origin_attempt_id"), str) or not rs["origin_attempt_id"].startswith("M6-B3-probe-") or rs.get("root_adoption_sha256") != doc.get("previous_root_adoption_sha256") \
            or not _hex64(rs.get("origin_execution_plan_sha256")) or rs["origin_execution_plan_sha256"] in (osha, plan_state["plan_file_sha256"]):
        raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "resumed receipt v5 lineage != root previous adoption")
    # (2)-(4) the three per-key receipt kinds: exactly once per probe key, bound to the owned document/chunk identities
    def per_key(kind, check):
        got = {}
        for r in kinds[kind]:
            k = r.get("review_key")
            if k not in owned or k in got:
                raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", f"{kind}: review_key must be an owned probe key exactly once")
            got[k] = r; check(r, owned[k])
        return got
    def _up(r, o):
        if r.get("doc_id") != o["doc_id"] or r.get("content_sha256") != o["content_sha256"] or r.get("display_name") != o["name"] or r.get("returned_name") != o["name"] or r.get("name_differs") is not False:
            raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "doc_uploaded != owned document identity")
    def _pq(r, o):
        if r.get("doc_id") != o["doc_id"]:
            raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "doc_parse_requested != owned document identity")
    def _ck(r, o):
        if r.get("doc_id") != o["doc_id"] or r.get("chunk_id") != o["chunk_id"] or r.get("content_sha256") != o["content_sha256"] or r.get("body_sha256") != o["body_sha256"] \
                or r.get("header_sha256") != o["header_sha256"] or r.get("dataset_id") != rf.get("id"):
            raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "doc_chunked != owned document/chunk identity")
    for kind, check in (("doc_uploaded", _up), ("doc_parse_requested", _pq), ("doc_chunked", _ck)):
        if sorted(per_key(kind, check)) != sorted(owned):
            raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", f"{kind}: must cover exactly the three owned probe keys")
    # (5) index_map_loaded — the ONE probe-stage full aggregate for exactly the three keys (count == distinct == n_rows == 3)
    (im,) = kinds["index_map_loaded"]
    if sorted(im.get("keys") or []) != sorted(owned) or type(im.get("count")) is not int or type(im.get("distinct")) is not int or type(im.get("n_rows")) is not int \
            or not (im["count"] == im["distinct"] == im["n_rows"] == len(owned)) or im.get("dataset_id") != rf.get("id") or im.get("stage") != "probe" or im.get("probe_subset") is not True \
            or im.get("batches") != [0] or im.get("status") not in ("loaded_unpublished", "resumed_verified"):
        raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "index_map_loaded != the three-key probe aggregate")
    sb = im.get("source_binding") or {}
    if sb.get("execution_plan_sha256") != osha or sb.get("corpus_manifest_sha256") != inp.get("corpus_manifest_sha256") or sb.get("accepted_keys_sha256") != inp.get("accepted_keys_sha256"):
        raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "index_map_loaded source_binding != r21 origin / current inputs")
    # (6)-(7) load_batch / load_plan — the single probe batch of the three text rows
    (lb,) = kinds["load_batch"]; (lp,) = kinds["load_plan"]
    if lb.get("batch_index") != 0 or lb.get("n_keys") != len(owned) or lb.get("status") not in ("resumed_verified", "loaded_unpublished") \
            or type(lb.get("preexisting_verified")) is not int or type(lb.get("rows_inserted")) is not int:
        raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "load_batch != the three-key probe batch")
    if lp.get("stage") != "probe" or lp.get("n_rows") != len(owned) or lp.get("n_batches") != 1 or (lp.get("target") or {}).get("db") != plan_state["plan"].get("new_db") \
            or (lp.get("target") or {}).get("table") != (idx.get("target") or {}).get("text_table"):
        raise TrustRefused("owned_partial_probe_origin_receipt_mismatch", "load_plan != the three-row probe plan / current text target")
    return kinds


def load_owned_partial_probe_v3(repo, record: dict, plan_state: dict, *, expected_origin_plan_sha256: str | None = None) -> dict:
    """Load + fully authenticate the root @3 record (completed three-review probe: 3 text rows + 3 map rows + 3 documents with exactly one chunk each on the
    SAME owned dataset) bound by the approved record's pair. Pure public-file IO; 0 adapters / 0 network / 0 private files. Fail-closed (TrustRefused) on:
    pair shape, path, file sha, strict JSON, record_type/status/authority/stage, origin attempt/plan sha/path, CV/IV/index identity, target / dw_parent /
    corpus witnesses / probe keys vs the LOADED plan, RF target snapshot, the three owned document/chunk identities, the COMPLETE 13-receipt r21 origin
    chain (exact FILE sha + semantic links), the root F6 facts / independent readonly review / root disposition chain (exact sha + semantic links), or any
    self-declared authority flag. Returns the validated doc; the dispatcher derives the origin-receipt allowlist from doc["origin_receipts"] (raw file shas)."""
    doc = _load_probe_pair_doc(repo, record)
    if doc.get("record_type") != OWNED_PARTIAL_PROBE_V3_TYPE or doc.get("status") != OWNED_PARTIAL_PROBE_V3_STATUS or doc.get("authority") != "root" or doc.get("stage") != "M6-B3":
        raise TrustRefused("owned_partial_probe_invalid", "record_type/status/authority/stage")
    plan = plan_state["plan"]; idx = plan.get("index_identity") or {}
    if doc.get("corpus_version") != plan_state["corpus_version"] or doc.get("index_version") != plan_state["index_version"] or doc.get("index_identity_sha256") != plan_state["index_version"]:
        raise TrustRefused("owned_partial_probe_version_mismatch", "CV/IV/index identity differ from the CURRENT plan")
    tgt = doc.get("target") or {}
    if tgt.get("db") != plan.get("new_db") or sorted(tgt.get("tables") or []) != sorted(plan.get("tables") or []):
        raise TrustRefused("owned_partial_probe_target_mismatch", "db/tables differ from the CURRENT plan")
    par = doc.get("dw_parent") or {}; ipar = idx.get("dw_parent") or {}
    if any(par.get(k) != ipar.get(k) for k in ("db", "data_version", "manifest_sha256", "manifest_path")):
        raise TrustRefused("owned_partial_probe_parent_mismatch", "dw_parent differs from the CURRENT plan")
    cw = doc.get("corpus_witnesses") or {}; inp = plan.get("inputs") or {}
    if any(cw.get(k) != inp.get(k) for k in ("corpus_manifest_sha256", "accepted_keys_sha256", "sanitized_reviews_sha256", "raw_source_data_version")):
        raise TrustRefused("owned_partial_probe_corpus_mismatch", "corpus witnesses differ from the CURRENT plan inputs")
    keys = sorted(doc.get("probe_keys") or [])
    if keys != sorted((plan.get("probe") or {}).get("keys") or []) or len(keys) != 3:
        raise TrustRefused("owned_partial_probe_keys_mismatch", "probe keys differ from the CURRENT plan")
    # origin: the r21 three-doc/map plan (raw public bytes SHA; identity re-parsed strictly, never loaded with the current schema loader, never CURRENT)
    osha = doc.get("origin_execution_plan_sha256")
    if not _hex64(osha) or osha == plan_state["plan_file_sha256"]:
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin plan sha must be 64hex and differ from the CURRENT plan")
    if expected_origin_plan_sha256 is not None and osha != expected_origin_plan_sha256:
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan sha != expected three-doc origin")
    opath = doc.get("origin_execution_plan_path")
    if not (isinstance(opath, str) and opath.replace("\\", "/").startswith("docs/") and ".." not in opath.split("/")):
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin plan path must be a repo docs/ path")
    op = Path(repo) / opath
    if not op.is_file() or hashlib.sha256(op.read_bytes()).hexdigest() != osha:
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan bytes != declared sha")
    if not isinstance(doc.get("origin_attempt_id"), str) or not doc["origin_attempt_id"].startswith("M6-B3-probe-"):
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin_attempt_id")
    if not isinstance(doc.get("origin_producer_session"), str) or not doc["origin_producer_session"] or type(doc.get("origin_code_revision")) is not int or doc["origin_code_revision"] <= 0:
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin_producer_session / origin_code_revision")
    # the record is an OWNERSHIP doc, never a permission: these must be explicitly false
    for k in ("runtime_usability_approved", "actual_retry_authorized", "actual_probe_completed", "actual_full_load_or_index_authorized", "release_authorized", "default_activation"):
        if doc.get(k) is not False:
            raise TrustRefused("owned_partial_probe_invalid", f"{k} must be false in an ownership record")
    if doc.get("physical_ownership_adopted") is not True:
        raise TrustRefused("owned_partial_probe_invalid", "physical_ownership_adopted must be true")
    # RF target snapshot: SAME owned dataset identity, typed critical config projection, three documents / three chunks / three map rows verified
    rf = doc.get("RF_target") or {}; rid = rf.get("id")
    if not (isinstance(rid, str) and re.fullmatch(r"[0-9a-f]{32}", rid) and rf.get("name") == plan_state["dataset_name"] and rf.get("embedding_model") == idx.get("embedding_model") and rf.get("parser_id") == "general"):
        raise TrustRefused("owned_partial_probe_rf_invalid", "RF_target id/name/embedding_model/parser_id")
    if rf.get("absent") is not False or rf.get("owned") is not True or rf.get("identity_matches_receipt") is not True or rf.get("state") != OWNED_PARTIAL_PROBE_V3_RF_STATE \
            or any(type(rf.get(k)) is not int or rf.get(k) != 3 for k in ("documents_verified", "chunks_verified", "map_rows_verified")) or not _hex64(rf.get("config_observed_sha256")):
        raise TrustRefused("owned_partial_probe_rf_invalid", "RF_target snapshot/state (three docs / chunks / map rows)")
    crit = rf.get("critical_observed")
    if rf.get("critical_leaves_typed_equal") is not True or not isinstance(crit, dict) or crit.get("parser_id") != "general" or not isinstance(crit.get("Extractor:AutoExtractDefault"), dict) or not isinstance(crit.get("GeneralChunker:SixApplesFall"), dict):
        raise TrustRefused("owned_partial_probe_rf_invalid", "critical_observed shape / typed witness")
    ex = crit["Extractor:AutoExtractDefault"]; gc = crit["GeneralChunker:SixApplesFall"]
    if not (type(ex.get("keywords", {}).get("top_n")) is int and type(ex.get("questions", {}).get("top_n")) is int and type(ex.get("tags", {}).get("top_n")) is int
            and ex.get("summary", {}).get("enabled") is False and ex.get("metadata", {}).get("enabled") is False
            and type(gc.get("chunk_token_size")) is int and gc.get("chunk_token_size") == 512 and gc.get("delimiters") == ["\n"] and gc.get("children_delimiters") == [] and type(gc.get("overlapped_percent")) is int):
        raise TrustRefused("owned_partial_probe_rf_invalid", "critical_observed typed leaves")
    # owned documents: exactly the three probe keys; doc/chunk/content identities typed and unique
    docs_ = doc.get("owned_documents")
    if not isinstance(docs_, list) or len(docs_) != 3 or sorted(str(d.get("review_key")) for d in docs_ if isinstance(d, dict)) != keys:
        raise TrustRefused("owned_partial_probe_documents_invalid", "owned_documents must carry exactly the three probe keys")
    for d in docs_:
        if not (isinstance(d, dict) and isinstance(d.get("review_key"), str) and d["review_key"] in keys and isinstance(d.get("doc_id"), str) and re.fullmatch(r"[0-9a-f]{32}", d["doc_id"]) \
                and isinstance(d.get("chunk_id"), str) and d["chunk_id"] and isinstance(d.get("name"), str) and d["name"] and all(_hex64(d.get(k)) for k in ("content_sha256", "body_sha256", "header_sha256"))):
            raise TrustRefused("owned_partial_probe_documents_invalid", "owned document identity shape")
    if len({d["doc_id"] for d in docs_}) != 3 or len({d["chunk_id"] for d in docs_}) != 3:
        raise TrustRefused("owned_partial_probe_documents_invalid", "owned doc_id / chunk_id must be unique")
    # historical RAW origin plan (public bytes already sha-verified above): identity / target / parent / corpus / parser == current — WITHOUT the current schema loader
    try:
        oplan = json.loads(op.read_bytes().decode("utf-8"), object_pairs_hook=lambda pairs: _strict_pairs(pairs, "origin_plan"))
    except (UnicodeDecodeError, ValueError):
        raise TrustRefused("owned_partial_probe_origin_invalid", "origin plan json") from None
    if not isinstance(oplan, dict) or oplan.get("corpus_version") != plan_state["corpus_version"] or oplan.get("index_version") != plan_state["index_version"] \
            or (oplan.get("index_identity") or {}).get("corpus_version") != plan_state["corpus_version"] or oplan.get("producer_session") != doc["origin_producer_session"]:
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan CV/IV/producer != current / record")
    oidx = oplan.get("index_identity") or {}; oinp = oplan.get("inputs") or {}; otgt = oidx.get("target") or {}
    if oplan.get("dataset_name") != plan_state["dataset_name"] or oidx.get("embedding_model") != idx.get("embedding_model") or oplan.get("new_db") != plan.get("new_db") \
            or sorted(oplan.get("tables") or []) != sorted(plan.get("tables") or []) or otgt.get("db") != (idx.get("target") or {}).get("db") \
            or otgt.get("text_table") != (idx.get("target") or {}).get("text_table") or otgt.get("map_table") != (idx.get("target") or {}).get("map_table"):
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan dataset/target != current")
    opar = oidx.get("dw_parent") or {}
    if any(opar.get(k) != ipar.get(k) for k in ("db", "data_version", "manifest_sha256", "manifest_path")) or any(oinp.get(k) != inp.get(k) for k in ("corpus_manifest_sha256", "accepted_keys_sha256", "sanitized_reviews_sha256", "raw_source_data_version")):
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan dw_parent / corpus witnesses != current")
    if oidx.get("parser_config") != idx.get("parser_config") or oidx.get("chunk_spec") != idx.get("chunk_spec"):
        raise TrustRefused("owned_partial_probe_origin_mismatch", "origin plan parser_config/chunk_spec != current")
    # the COMPLETE 13-receipt r21 origin chain (exact FILE sha + semantic links); the verified rows come back for the review-pin check below (R5)
    origin_rows = _probe_v3_origin_receipts(repo, doc, rf, plan_state, osha)
    # root F6 facts / independent readonly review / root disposition: strict public JSON by exact FILE sha, then SEMANTIC LINKS to the record
    chain = {}
    for k in OWNED_PARTIAL_PROBE_V3_CHAIN:
        pp, ss = doc.get(k), doc.get(k + "_sha256")
        if not (isinstance(pp, str) and _hex64(ss)):
            raise TrustRefused("owned_partial_probe_chain_invalid", k)
        chain[k] = _read_public_json_exact(repo, pp, ss, what="owned_partial_probe_" + k)
    owned = {d["review_key"]: d for d in docs_}
    # root physical adoption (upstream FACT: text 3 / map 3 / docs 3 / chunks 3 on the same dataset; it is not a loader type and never a permission)
    f6 = chain["root_physical_adoption"]
    if f6.get("record_type") != OWNED_PARTIAL_PROBE_V3_ROOT_FACTS_TYPE or f6.get("authority") != "root" or f6.get("stage") != "M6-B3" \
            or f6.get("status") != OWNED_PARTIAL_PROBE_V3_ROOT_FACTS_STATUS or f6.get("physical_ownership_adopted") is not True or f6.get("attempt_id") != doc["origin_attempt_id"] \
            or f6.get("corpus_version") != doc["corpus_version"] or f6.get("index_version") != doc["index_version"] or f6.get("execution_plan") != opath \
            or f6.get("execution_plan_sha256") != osha or f6.get("code_revision") != doc["origin_code_revision"]:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "root facts type/identity/origin != root doc")
    for k in ("runtime_usability_approved", "actual_retry_authorized") + _CHAIN_WRITE_FLAGS:
        if f6.get(k) is not False:
            raise TrustRefused("owned_partial_probe_chain_mismatch", f"root facts {k} must be false")
    frf = f6.get("RF_target") or {}
    if any(frf.get(k) != rf.get(k) for k in ("id", "name", "embedding_model", "parser_id")) or frf.get("owned") is not True or frf.get("absent") is not False \
            or frf.get("documents_verified") != 3 or frf.get("chunks_verified") != 3 or frf.get("full_config_sha256") != rf.get("config_observed_sha256"):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "root facts RF_target != root RF_target")
    if sorted(f6.get("probe_keys") or []) != keys or (f6.get("row_counts") or {}).get("m6_review_text_v2") != 3 or (f6.get("row_counts") or {}).get("m6_review_index_map_v2") != 3:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "root facts probe keys / row counts != three text + three map")
    amr = f6.get("actual_map_rows") or {}; dcp = f6.get("document_chunk_sha_proofs") or {}
    if sorted(amr) != keys or sorted(dcp) != keys:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "root facts map rows / chunk proofs must cover exactly the probe keys")
    for k in keys:
        m = amr[k] or {}
        if m.get("review_key") != k or m.get("doc_id") != owned[k]["doc_id"] or m.get("chunk_id") != owned[k]["chunk_id"] or m.get("dataset_id") != rid \
                or m.get("status") != "indexed" or m.get("index_version") != doc["index_version"] or m.get("corpus_version") != doc["corpus_version"] or not isinstance(m.get("order_id"), str):
            raise TrustRefused("owned_partial_probe_chain_mismatch", "root facts map row != owned document / dataset")
        dp_ = dict(dcp[k] or {}, review_key=k)                                   # the F6 proof dict is keyed by review_key (no inner field)
        if any(dp_.get(f) != owned[k][f] for f in OWNED_PARTIAL_PROBE_V3_DOC_FIELDS):
            raise TrustRefused("owned_partial_probe_chain_mismatch", "root facts chunk proof != owned document identity")
    if f6.get("independent_review") != doc.get("independent_readonly_review") or f6.get("independent_review_sha256") != doc.get("independent_readonly_review_sha256") \
            or f6.get("root_disposition") != doc.get("root_readonly_disposition") or f6.get("root_disposition_sha256") != doc.get("root_readonly_disposition_sha256"):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "root facts review/disposition pins != root doc pins")
    # independent readonly review: PASS; independent reviewer; same RF identity / config; the three documents / chunks; the 13-receipt census; 0 mutations
    rev = chain["independent_readonly_review"]
    if rev.get("record_type") != OWNED_PARTIAL_PROBE_V3_REVIEW_TYPE or rev.get("verdict") != "pass" or not isinstance(rev.get("review_id"), str) or not rev["review_id"].startswith("M6-B3-probe-"):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review type/verdict")
    # (real review shape) the review carries `revision` (its code revision) and no `code_revision` key: every PRESENT code-revision field must equal the record's
    # origin_code_revision and at least one must be present; the root-signed disposition + F6 facts below carry the mandatory code_revision binding.
    rev_codes = [rev.get(k) for k in ("revision", "code_revision") if rev.get(k) is not None]
    if not isinstance(rev.get("reviewer_session"), str) or not rev["reviewer_session"] or rev["reviewer_session"] == rev.get("producer_session") \
            or rev.get("producer_session") != doc["origin_producer_session"] or not rev_codes or any(c != doc["origin_code_revision"] for c in rev_codes):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review reviewer/producer/code identity != root doc origin (independence)")
    typed = rev.get("typed") or {}
    if any(typed.get(k) is not True for k in OWNED_PARTIAL_PROBE_V3_REVIEW_TYPED_FLAGS):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review typed verifications must all be true")
    rcfg = rev.get("rf_config") or {}
    if rcfg.get("identity") != {k: rf.get(k) for k in ("id", "name", "embedding_model", "parser_id")} or rcfg.get("identity_eq_pins") is not True \
            or rcfg.get("applied_config_sha256") != rf.get("config_observed_sha256") or rcfg.get("all_critical_leaves_typed_equal") is not True:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review rf_config != root RF_target")
    rd = rev.get("rf_documents") or {}; items = rd.get("items") if isinstance(rd.get("items"), list) else None
    if rd.get("returned") != 3 or rd.get("short_page_complete") is not True or rd.get("ids_unique") is not True or rd.get("foreign_doc_ids") != [] or rd.get("passed") is not True \
            or not isinstance(items, list) or sorted(str(i.get("id")) for i in items if isinstance(i, dict)) != sorted(d["doc_id"] for d in docs_):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review rf_documents != the three owned documents")
    chunks = rev.get("rf_chunks")
    if not isinstance(chunks, list) or len(chunks) != 3:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review rf_chunks must list the three documents")
    seen = set()
    for c in chunks:
        k = (c or {}).get("review_key")
        if k not in owned or k in seen or c.get("doc_id") != owned[k]["doc_id"] or c.get("chunk_ids") != [owned[k]["chunk_id"]] or c.get("content_sha256") != owned[k]["content_sha256"]:
            raise TrustRefused("owned_partial_probe_chain_mismatch", "review rf_chunks != owned document/chunk/content identities")
        if any(c.get(f) is not True for f in ("unique_chunk_ids", "chunk_id_eq_pins", "chunk_id_eq_map", "content_sha_eq_pins", "content_sha_eq_frozen_batch", "passed")):
            raise TrustRefused("owned_partial_probe_chain_mismatch", "review chunk verification flags")
        seen.add(k)
    st_ = rev.get("static") or {}; rsd = st_.get("dataset_resumed_verified") or {}
    if st_.get("receipt_kinds_on_disk") != OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS or st_.get("receipt_total_on_disk") != 13 or st_.get("dataset_created_receipts") != 0 \
            or rsd.get("created_this_attempt") is not False or rsd.get("dataset_id_eq") is not True or not isinstance(rsd.get("origin_attempt_id"), str) or not rsd["origin_attempt_id"].startswith("M6-B3-probe-") \
            or rsd.get("current_r21_plan_sha256") != osha or rsd.get("root_adoption_v2_sha256") != doc.get("previous_root_adoption_sha256"):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review receipt census / resumed lineage != root origin chain")
    # (source28, R5) the independent review pins the ON-DISK origin resumed receipt's origin_attempt_id verbatim (static.dataset_resumed_verified). That value
    # names the attempt that CREATED / initialized the dataset (real chain: "M6-B3-probe-v5"), NOT the three-review probe attempt (F6 / record: v7) and NOT
    # the current attempt. The review is itself sha-pinned by the record and by F6, so this is an authenticated cross-link (same class as the plan-sha and
    # adoption-sha pins above): the origin resumed receipt must carry exactly the pinned value — a foreign but well-formed attempt id is refused.
    rs = origin_rows["dataset_resumed_verified"][0]   # the already-verified (raw sha + identity + lineage) origin resumed receipt row
    if rs.get("origin_attempt_id") != rsd.get("origin_attempt_id"):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "origin resumed receipt origin_attempt_id != the independent review's pinned on-disk value")
    ti = st_.get("three_identities") or {}; bud = rev.get("budget") or {}; fl = rev.get("flags") or {}   # identities sit under static; budget / flags are top-level (real review shape)
    if ti.get("identities_ok") is not True or ti.get("mutations_authorized") is not False or bud.get("mutations") != 0 or bud.get("retry") != 0 \
            or any(fl.get(k) is not False for k in ("mutations", "probewrite", "full", "release", "default")):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review identities / budget / flags must show 0 mutations and no authorization")
    pb = rev.get("plan_and_binding") or {}
    if pb.get("plan_file_sha256") != osha or pb.get("dataset_name") != rf.get("name"):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "review plan binding != r21 origin")
    # root disposition: PASS on the SAME review; verified flags true; every authorization flag false
    disp = chain["root_readonly_disposition"]
    if disp.get("authority") != "root" or disp.get("native_verdict") != "pass" or disp.get("review") != doc.get("independent_readonly_review") or disp.get("review_sha256") != doc.get("independent_readonly_review_sha256") \
            or disp.get("reviewer_session") != rev.get("reviewer_session") or disp.get("producer_session") != rev.get("producer_session") or disp.get("code_revision") != doc["origin_code_revision"]:
        raise TrustRefused("owned_partial_probe_chain_mismatch", "disposition verdict / review pin / sessions != review")
    if any(disp.get(k) is not True for k in OWNED_PARTIAL_PROBE_V3_DISPOSITION_VERIFIED_FLAGS) or any(disp.get(k) is not False for k in _CHAIN_WRITE_FLAGS):
        raise TrustRefused("owned_partial_probe_chain_mismatch", "disposition verified flags / authorization flags")
    return doc


def load_owned_partial_probe(repo, record: dict, plan_state: dict, *, expected_origin_plan_sha256: str | None = None) -> dict:
    """Typed dispatcher for the tuple-bound probe pair — the ONLY entry the operator and the execute CLI use (same strong contract in both). The caller must
    already have approved the canonical grant membership / tuple / expiry / CURRENT plan / stage cap. Loads the exact-FILE-sha strict JSON once and dispatches
    on record_type: m6-owned-partial-probe@1 (LEGACY text-only), @2 (owned-empty-RF) or @3 (completed three-review probe: 3 docs / 3 chunks / map 3 on the
    SAME owned dataset + the complete 13-receipt r21 origin chain → "origin_receipt_allowlist" of raw (name, path, file_sha256) pairs, accepted by the
    operator ONLY inside the authenticated @3 context). An unknown / malformed type refuses, and a failed validation of one variant NEVER falls back to
    another. Returns {"variant", "record_type", "rf_ownership", "doc"[, "origin_receipt_allowlist"]}; 0 adapters / 0 network / 0 private files."""
    doc = _load_probe_pair_doc(repo, record)
    rt = doc.get("record_type")
    if rt == OWNED_PARTIAL_PROBE_V1_TYPE:
        return {"variant": OWNED_PARTIAL_PROBE_VARIANT_V1, "record_type": rt, "rf_ownership": False, "doc": load_owned_partial_probe_v1(repo, record, plan_state)}
    if rt == OWNED_PARTIAL_PROBE_V2_TYPE:
        return {"variant": OWNED_PARTIAL_PROBE_VARIANT_V2, "record_type": rt, "rf_ownership": True,
                "doc": load_owned_partial_probe_v2(repo, record, plan_state, expected_origin_plan_sha256=expected_origin_plan_sha256)}
    if rt == OWNED_PARTIAL_PROBE_V3_TYPE:
        doc3 = load_owned_partial_probe_v3(repo, record, plan_state, expected_origin_plan_sha256=expected_origin_plan_sha256)
        allow = sorted(({"name": e["name"], "path": e["path"], "file_sha256": e["file_sha256"]} for e in doc3["origin_receipts"]), key=lambda e: (e["name"], e["path"]))
        return {"variant": OWNED_PARTIAL_PROBE_VARIANT_V3, "record_type": rt, "rf_ownership": True, "doc": doc3, "origin_receipt_allowlist": allow}
    raise TrustRefused("owned_partial_probe_invalid", "record_type must be m6-owned-partial-probe@1 (text-only), @2 (owned-empty-RF) or @3 (completed three-review probe)")


def _read_public_json_exact(repo, rel: str, want_sha: str, *, what: str) -> dict:
    """公共 JSON 一次读 bytes：精确 FILE SHA → 解析；拒重复 key / 路径逃逸 / 非 public / 凭据 / .env。"""
    norm = (rel or "").replace("\\", "/"); low = norm.lower()
    if not isinstance(rel, str) or norm.startswith("/") or ":" in norm or ".." in norm.split("/") or not norm.startswith(("docs/", "Temp/")) or low.endswith((".env", ".env.local")) or "/deploy/doris/" in low:
        raise TrustRefused(what + "_path_forbidden", "must be a repo-relative public docs/ or Temp/ path (never .env / credential paths)")
    if any(x in low for x in ("doris514-readonly", "doris514-m6-readonly", "doris514-m6-writer")):
        raise TrustRefused(what + "_path_forbidden", "credential profile path refused")
    p = (Path(repo) / norm)
    if not p.is_file():
        raise TrustRefused(what + "_missing", norm)
    raw = p.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != want_sha:
        raise TrustRefused(what + "_sha_mismatch", f"{got[:12]} != bound {str(want_sha)[:12]}")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=lambda pairs: _strict_pairs(pairs, what))
    except (UnicodeDecodeError, ValueError, TrustRefused):
        raise TrustRefused(what + "_invalid", "json/duplicate-key") from None
    if not isinstance(doc, dict):
        raise TrustRefused(what + "_invalid", "not an object")
    return doc


def _plan_target(plan: dict) -> dict:
    """loaded plan 的目标：db + 两个表（index_identity.target.text_table/map_table；或 tables 列表；或顶层 new_db/tables）。"""
    idx = plan.get("index_identity") or {}; tgt = idx.get("target") or {}
    tables = list(plan.get("tables") or []) or ([tgt[k] for k in ("text_table", "map_table") if tgt.get(k)] or [])
    return {"db": tgt.get("db") or plan.get("new_db"), "tables": tables}


def _strict_pairs(pairs, what):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise TrustRefused(what + "_invalid", f"duplicate key {k!r}")
        seen[k] = v
    return seen


def load_profile_plan_compatibility(repo, record: dict, *, loaded_plan_state: dict) -> dict:
    """(revision13) 公开 root 兼容记录：已存在的私有 profile 绑定其**创建计划** SHA（历史 r9），当前执行计划（r10+）不同。
    认证链：当前真实 RootAnchor/RegistryTrustView 的 canonical 成员 + action/expiry + 必需 tuple keys（在 approve_grant 处核）→ 本函数按 grant 绑定的
    path + 64hex FILE SHA 读一次 public bytes（精确 SHA 先于解析；拒重复 key/逃逸/secret 路径）→ 记录字段/状态 → 记录精确引用的 owned-initialization
    root-adoption doc（也按 FILE SHA 读；root/type/status/initialization_complete/profiles_owned/target/accounts/parent/CV/IV）→
    origin：profile_creation_plan_sha256 == adoption.execution_plan_sha256（**不**等于 current）→ current：execution_plan_sha256 == 真实 LOADED current plan
    文件 SHA（期望值来自已加载计划，绝不来自 grant/binding 自值）；CV/IV/target/parent/corpus+index witnesses == loaded plan。返回兼容 dict；失败 → TrustRefused。"""
    path = record.get("profile_plan_binding_path"); sha = record.get("profile_plan_binding_sha256")
    if not (isinstance(path, str) and isinstance(sha, str)):
        raise TrustRefused("profile_plan_binding_incomplete", "both path and sha256 are required")
    comp = _read_public_json_exact(repo, path, sha, what="profile_plan_binding")
    missing = [k for k in COMPAT_REQUIRED if k not in comp]
    if missing or comp.get("record_type") != COMPAT_RECORD_TYPE or comp.get("authority") != "root" or comp.get("status") != COMPAT_STATUS:
        raise TrustRefused("profile_plan_binding_invalid", f"missing={missing[:3]} / record_type / authority / status")
    # ---- expected CURRENT values come ONLY from the loaded plan state
    cur_sha = (loaded_plan_state or {}).get("plan_file_sha256"); plan = (loaded_plan_state or {}).get("plan") or {}
    if not isinstance(cur_sha, str) or comp.get("execution_plan_sha256") != cur_sha:
        raise TrustRefused("profile_plan_binding_current_mismatch", "binding execution_plan_sha256 != LOADED current plan")
    idx = plan.get("index_identity") or {}
    if comp.get("corpus_version") != (loaded_plan_state or {}).get("corpus_version") or comp.get("index_version") != (loaded_plan_state or {}).get("index_version"):
        raise TrustRefused("profile_plan_binding_version_mismatch", "CV/IV != loaded plan")
    tgt = comp.get("target") or {}; plan_target = _plan_target(plan)
    if tgt.get("db") != plan_target.get("db") or sorted(tgt.get("tables") or []) != sorted(plan_target.get("tables") or []):
        raise TrustRefused("profile_plan_binding_target_mismatch", "target db/tables != loaded plan")
    dw = comp.get("dw_parent") or {}
    for k in ("db", "data_version", "manifest_sha256"):
        if dw.get(k) != (idx.get("dw_parent") or {}).get(k):
            raise TrustRefused("profile_plan_binding_parent_mismatch", f"dw_parent.{k} != loaded plan")
    wit = plan.get("inputs") or {}
    for ck, pk in (("corpus_manifest_sha256", "corpus_manifest_sha256"), ("accepted_keys_sha256", "accepted_keys_sha256"), ("sanitized_reviews_sha256", "sanitized_reviews_sha256")):
        if comp.get(ck) != wit.get(pk):
            raise TrustRefused("profile_plan_binding_witness_mismatch", f"{ck} != loaded plan")
    if comp.get("index_identity_sha256") != hashlib.sha256(json.dumps(idx, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest():
        raise TrustRefused("profile_plan_binding_witness_mismatch", "index_identity_sha256 != canonical digest(loaded plan index_identity)")
    # ---- ORIGIN: exact accepted owned-initialization root-adoption doc (authenticated by its FILE SHA bound in the compatibility record)
    adop = _read_public_json_exact(repo, comp["owned_initialization_adoption_path"], comp["owned_initialization_adoption_sha256"], what="owned_initialization_adoption")
    if (adop.get("authority") != "root" or not str(adop.get("record_type", "")).startswith("m6-owned-initialization") or adop.get("status") not in ADOPTION_INITIALIZED_STATUSES
            or adop.get("initialization_complete") is not True or adop.get("profiles_owned") is not True):
        raise TrustRefused("owned_initialization_adoption_invalid", "root/type/status/initialization_complete/profiles_owned")
    if comp.get("profile_creation_plan_sha256") != adop.get("execution_plan_sha256"):
        raise TrustRefused("profile_plan_binding_origin_mismatch", "profile_creation_plan_sha256 != accepted adoption execution_plan_sha256")
    if comp.get("profile_creation_plan_sha256") == cur_sha:
        raise TrustRefused("profile_plan_binding_invalid", "origin creation plan must differ from the current plan (otherwise no compatibility is needed)")
    atgt = adop.get("target") or {}                                              # real shape: {"db", "tables", "parent_db", "parent_data_version", "parent_manifest_sha256"}
    if atgt.get("db") != plan_target.get("db") or sorted(atgt.get("tables") or []) != sorted(plan_target.get("tables") or []):
        raise TrustRefused("owned_initialization_adoption_target_mismatch", "adoption target != loaded plan target")
    if (adop.get("corpus_version"), adop.get("index_version")) != (comp.get("corpus_version"), comp.get("index_version")):
        raise TrustRefused("owned_initialization_adoption_version_mismatch", "adoption CV/IV != compatibility record")
    if (atgt.get("parent_db"), atgt.get("parent_data_version"), atgt.get("parent_manifest_sha256")) != ((idx.get("dw_parent") or {}).get("db"), (idx.get("dw_parent") or {}).get("data_version"), (idx.get("dw_parent") or {}).get("manifest_sha256")):
        raise TrustRefused("owned_initialization_adoption_parent_mismatch", "adoption target.parent_* != loaded plan dw_parent")
    users = sorted((u.get("user"), u.get("host")) for u in (adop.get("users") or []) if isinstance(u, dict))
    if users != sorted([(READER_USER, ACCOUNT_HOST), (WRITER_USER, ACCOUNT_HOST)]):
        raise TrustRefused("owned_initialization_adoption_accounts_mismatch", "adoption users != the two fixed owned accounts")
    return {"compat": comp, "adoption": adop, "profile_creation_plan_sha256": comp["profile_creation_plan_sha256"], "current_plan_sha256": cur_sha}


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

        sc = scope_of(grant)                                               # (ROOT-R8-PROBE-CAP) scope must be explicit and well-formed before any approval

        def _need_action(rec):
            if action not in (rec.get("allowed_actions") or []):
                raise TrustRefused("grant_action_forbidden", action)
            for k, v in (rec.get("tuple") or {}).items():               # registry tuple binds scope bytes (approve_record checks them key-by-key as well)
                if k in SCOPE_KEYS + WINDOW_KEYS and grant.get(k) != v:
                    raise TrustRefused("grant_tuple_mismatch", k)
        require = tuple(k for k in SCOPE_KEYS + RECOVERY_KEYS[1:] + PROFILE_PLAN_KEYS + WINDOW_KEYS if k in sc)   # (source30) window binding keys bound into the tuple
        try:
            return self.anchor.approve_record("execution", grant, now=now, extra_checks=_need_action, require_tuple_keys=("execution_scope",) + tuple(k for k in require[1:] if k != "execution_scope"))
        except TrustRefused:
            raise
        except Exception as e:  # noqa: BLE001 — ProvisioningRefused（任何模块实例）→ TrustRefused 受控码
            raise TrustRefused(getattr(e, "code", type(e).__name__), getattr(e, "detail", "")) from None

    def approve_authority(self, authority: dict, *, now: datetime | None = None, require_payload_sha256: bool = True) -> str:
        reject_c02_legacy(authority)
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
           "TrustRefused", "TrustPolicy", "FixtureTrust", "RegistryTrustView", "EXECUTION_SCOPES", "RECOVERY_SCOPE", "RECOVERY_ACTION", "RECOVERY_KEYS", "load_owned_partial_adoption", "PROFILE_PLAN_KEYS", "COMPAT_RECORD_TYPE", "COMPAT_STATUS", "load_profile_plan_compatibility",
           "WINDOW_KEYS", "WINDOW_KEYS_MAX", "WINDOW_MAX_ATTEMPTS", "WINDOW_REPARSE_BUDGET_MAX", "WINDOW_DEADLINE_S_MAX",
           "production_trust", "record_sha256", "canonical_bytes", "parse_expires_at", "check_not_expired",
           "OWNED_PARTIAL_PROBE_V1_TYPE", "OWNED_PARTIAL_PROBE_V1_STATUS", "OWNED_PARTIAL_PROBE_V1_CHAIN", "OWNED_PARTIAL_PROBE_VARIANT_V1", "OWNED_PARTIAL_PROBE_VARIANT_V2", "OWNED_PARTIAL_PROBE_VARIANT_V3",
           "OWNED_PARTIAL_PROBE_V3_TYPE", "OWNED_PARTIAL_PROBE_V3_STATUS", "OWNED_PARTIAL_PROBE_V3_CHAIN", "OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS", "OWNED_PARTIAL_PROBE_V3_ROOT_FACTS_TYPE",
           "OWNED_PARTIAL_PROBE_V3_REVIEW_TYPE", "OWNED_PARTIAL_PROBE_V3_RF_STATE", "OWNED_PARTIAL_PROBE_V3_DOC_FIELDS",
           "load_owned_partial_probe_v1", "load_owned_partial_probe_v3", "load_owned_partial_probe"]
