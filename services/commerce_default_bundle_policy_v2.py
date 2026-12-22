"""C08 V2 composition bundle authorization policy (isolated from V1).

Design invariants:
- V1 (`services/commerce_default_bundle_policy.py` and `config/bundle/default_bundle_policy_v1.json`)
  is never modified or bypassed by this module.
- V2 binds >= 29 product files and >= 4 test files by exact SHA-256, plus the real DW/KB/Review-Index
  version tuple and independent author/reviewer provenance.
- `qualify_candidate()` is strictly read-only and NEVER activates a bundle (`activated=False`).
- `switch_pointer_cas()` and `rollback_pointer_cas()` enforce compare-and-swap generation checks and
  exact post-write readback, refusing concurrent/stale switches fail-closed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

POLICY_V2_SCHEMA = "commerce-default-bundle-policy@2"
MIN_PRODUCT_FILES = 29
MIN_TEST_FILES = 4
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

REQUIRED_TUPLE_KEYS = {
    "dw": ("db", "data_version", "manifest_sha256"),
    "kb": ("kb_version", "dataset_id", "dataset_name", "entry_count"),
    "index": ("corpus_version", "index_version", "dataset_id", "dataset_name"),
}


class PolicyV2Refused(Exception):
    """Fail-closed refusal for V2 bundle authorization or pointer switch."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sha256_file(path: Path) -> str:
    if not path.is_file():
        raise PolicyV2Refused("POLICY_V2_FILE_MISSING", str(path))
    return _sha256_bytes(path.read_bytes())


def canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def record_digest(record: dict[str, Any]) -> str:
    body = {k: v for k, v in record.items() if k != "record_sha256"}
    return _sha256_bytes(canonical_json_bytes(body))


def _check_hex64(val: Any, label: str) -> str:
    if not isinstance(val, str) or not HEX64_RE.fullmatch(val):
        raise PolicyV2Refused("POLICY_V2_DIGEST_INVALID", label)
    return val


def _validate_tuple(bundle_tuple: Any) -> dict[str, Any]:
    if not isinstance(bundle_tuple, dict) or set(bundle_tuple.keys()) != set(REQUIRED_TUPLE_KEYS.keys()):
        raise PolicyV2Refused("POLICY_V2_TUPLE_INVALID", "must contain exact keys dw, kb, index")
    for group, keys in REQUIRED_TUPLE_KEYS.items():
        sub = bundle_tuple.get(group)
        if not isinstance(sub, dict):
            raise PolicyV2Refused("POLICY_V2_TUPLE_INVALID", f"{group} must be dict")
        for key in keys:
            val = sub.get(key)
            if val is None or (isinstance(val, str) and not val.strip()):
                raise PolicyV2Refused("POLICY_V2_TUPLE_INVALID", f"{group}.{key} missing")
    return bundle_tuple


def _validate_provenance(prov: Any) -> dict[str, Any]:
    if not isinstance(prov, dict):
        raise PolicyV2Refused("POLICY_V2_PROVENANCE_INVALID", "provenance must be dict")
    for key in ("author_session", "author_model", "reviewer_session", "reviewer_model", "review_verdict"):
        val = prov.get(key)
        if not isinstance(val, str) or not val.strip():
            raise PolicyV2Refused("POLICY_V2_PROVENANCE_INVALID", f"{key} missing")
    if prov["author_session"].strip() == prov["reviewer_session"].strip():
        raise PolicyV2Refused("POLICY_V2_IDENTITY_INVALID", "author_session must differ from reviewer_session")
    if prov["review_verdict"] != "PASS":
        raise PolicyV2Refused("POLICY_V2_REVIEW_NOT_PASSED", prov["review_verdict"])
    return prov


def _validate_file_pins(repo: Path, product_files: Any, test_files: Any) -> dict[str, int]:
    if not isinstance(product_files, dict) or not isinstance(test_files, dict):
        raise PolicyV2Refused("POLICY_V2_SOURCE_SCOPE_INCOMPLETE", "product_files and test_files must be dicts")
    counts: dict[str, int] = {}
    mins = {
        "product": (MIN_PRODUCT_FILES, "POLICY_V2_SOURCE_SCOPE_INCOMPLETE"),
        "test": (MIN_TEST_FILES, "POLICY_V2_TEST_SCOPE_INCOMPLETE"),
    }
    for group_name, mapping in (("product", product_files), ("test", test_files)):
        seen_resolved: set[Path] = set()
        for rel, expected_sha in mapping.items():
            if (
                not isinstance(rel, str)
                or not rel.strip()
                or rel.startswith(("/", "\\"))
                or ":" in rel
                or "\\" in rel
                or ".." in Path(rel).parts
            ):
                raise PolicyV2Refused("POLICY_V2_PATH_INVALID", f"{group_name}:{rel}")
            _check_hex64(expected_sha, f"{group_name}:{rel}")
            candidate = repo / rel
            if not candidate.is_file():
                raise PolicyV2Refused("POLICY_V2_FILE_MISSING", str(candidate))
            resolved = candidate.resolve(strict=True)
            if not resolved.is_relative_to(repo):
                raise PolicyV2Refused("POLICY_V2_PATH_INVALID", f"{group_name}:{rel} escapes repo")
            if resolved in seen_resolved:
                raise PolicyV2Refused("POLICY_V2_PATH_DUPLICATE", f"{group_name}:{rel}")
            seen_resolved.add(resolved)
            actual_sha = _sha256_file(resolved)
            if actual_sha != expected_sha:
                raise PolicyV2Refused("POLICY_V2_SOURCE_DRIFT", f"{rel}: {actual_sha[:12]} != {expected_sha[:12]}")
        min_req, code = mins[group_name]
        if len(seen_resolved) < min_req:
            raise PolicyV2Refused(code, f"{group_name}_files unique count {len(seen_resolved)} < {min_req}")
        counts[f"{group_name}_files"] = len(seen_resolved)
    return counts


def verify_registry_membership(record: dict[str, Any], registry: dict[str, Any]) -> str:
    """Verify canonical record SHA-256 is registered and non-revoked in the V2 approval registry."""
    if not isinstance(registry, dict) or registry.get("schema") != "commerce-bundle-registry@2":
        raise PolicyV2Refused("POLICY_V2_REGISTRY_INVALID", "invalid registry schema")
    if registry.get("enabled") is not True:
        raise PolicyV2Refused("POLICY_V2_REGISTRY_DISABLED", "registry disabled")
    entries = registry.get("records")
    if not isinstance(entries, list) or not entries:
        raise PolicyV2Refused("POLICY_V2_UNREGISTERED", "empty registry")
    sha = record_digest(record)
    if "record_sha256" in record and record["record_sha256"] != sha:
        raise PolicyV2Refused("POLICY_V2_DIGEST_MISMATCH", "record_sha256 != canonical digest")
    match = next((e for e in entries if isinstance(e, dict) and e.get("record_sha256") == sha), None)
    if match is None:
        raise PolicyV2Refused("POLICY_V2_UNREGISTERED", f"{sha[:12]} not in registry")
    if match.get("revoked") is not False:
        raise PolicyV2Refused("POLICY_V2_REVOKED", f"{sha[:12]} revoked or invalid revoked flag")
    if match.get("bundle_tuple") != record.get("bundle_tuple"):
        raise PolicyV2Refused("POLICY_V2_TUPLE_MISMATCH", "registry tuple != record tuple")
    return sha


def qualify_candidate(
    repo: Path | str,
    record: dict[str, Any],
    registry: dict[str, Any],
    *,
    expected_tuple: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Strictly read-only candidate qualification. Never activates or writes any pointer."""
    root = Path(repo).resolve()
    if not isinstance(record, dict) or record.get("schema") != POLICY_V2_SCHEMA:
        raise PolicyV2Refused("POLICY_V2_SCHEMA_INVALID", str(record.get("schema") if isinstance(record, dict) else ""))
    bundle_tuple = _validate_tuple(record.get("bundle_tuple"))
    if expected_tuple is not None and bundle_tuple != expected_tuple:
        raise PolicyV2Refused("POLICY_V2_TUPLE_MISMATCH", "candidate tuple != expected tuple")
    _validate_provenance(record.get("provenance"))
    counts = _validate_file_pins(root, record.get("product_files"), record.get("test_files"))
    sha = verify_registry_membership(record, registry)
    return {
        "schema": POLICY_V2_SCHEMA,
        "qualified": True,
        "activated": False,
        "record_sha256": sha,
        "counts": counts,
        "bundle_tuple": bundle_tuple,
    }


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> str:
    raw = canonical_json_bytes(payload)
    tmp = path.with_suffix(path.suffix + ".tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(tmp, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    got = path.read_bytes()
    if got != raw:
        raise PolicyV2Refused("POLICY_V2_READBACK_MISMATCH", str(path))
    return _sha256_bytes(got)


def switch_pointer_cas(
    pointer_path: Path | str,
    *,
    expected_generation: int,
    new_bundle_id: str,
    new_record_sha256: str,
    bundle_tuple: dict[str, Any],
    actor_session: str,
) -> dict[str, Any]:
    """Compare-and-swap bundle pointer switch with exact readback and previous-state retention."""
    p = Path(pointer_path)
    _check_hex64(new_record_sha256, "new_record_sha256")
    _validate_tuple(bundle_tuple)
    if not p.is_file():
        if expected_generation != 0:
            raise PolicyV2Refused("POLICY_V2_CAS_CONFLICT", f"missing pointer, expected gen {expected_generation}")
        current = {"generation": 0, "active_bundle_id": "v1_legacy", "active_record_sha256": None, "bundle_tuple": None}
    else:
        current = json.loads(p.read_text(encoding="utf-8"))
        if current.get("generation") != expected_generation:
            raise PolicyV2Refused(
                "POLICY_V2_CAS_CONFLICT",
                f"actual gen {current.get('generation')} != expected {expected_generation}",
            )
    next_state = {
        "schema": "commerce-bundle-pointer@2",
        "generation": expected_generation + 1,
        "active_bundle_id": new_bundle_id,
        "active_record_sha256": new_record_sha256,
        "bundle_tuple": bundle_tuple,
        "actor_session": actor_session,
        "previous": {
            "generation": current.get("generation"),
            "active_bundle_id": current.get("active_bundle_id"),
            "active_record_sha256": current.get("active_record_sha256"),
            "bundle_tuple": current.get("bundle_tuple"),
        },
    }
    sha = _atomic_write_json(p, next_state)
    return {"generation": next_state["generation"], "pointer_sha256": sha, "state": next_state}


def rollback_pointer_cas(pointer_path: Path | str, *, expected_generation: int, actor_session: str) -> dict[str, Any]:
    """Roll back pointer atomically to its recorded previous bundle state with CAS + readback."""
    p = Path(pointer_path)
    if not p.is_file():
        raise PolicyV2Refused("POLICY_V2_POINTER_MISSING", str(p))
    current = json.loads(p.read_text(encoding="utf-8"))
    if current.get("generation") != expected_generation:
        raise PolicyV2Refused(
            "POLICY_V2_CAS_CONFLICT",
            f"actual gen {current.get('generation')} != expected {expected_generation}",
        )
    prev = current.get("previous")
    if not isinstance(prev, dict) or not prev.get("active_bundle_id"):
        raise PolicyV2Refused("POLICY_V2_ROLLBACK_UNAVAILABLE", "no previous bundle state recorded")
    rolled = {
        "schema": "commerce-bundle-pointer@2",
        "generation": expected_generation + 1,
        "active_bundle_id": prev["active_bundle_id"],
        "active_record_sha256": prev.get("active_record_sha256"),
        "bundle_tuple": prev.get("bundle_tuple"),
        "actor_session": actor_session,
        "rolled_back_from_generation": expected_generation,
        "previous": {
            "generation": current.get("generation"),
            "active_bundle_id": current.get("active_bundle_id"),
            "active_record_sha256": current.get("active_record_sha256"),
            "bundle_tuple": current.get("bundle_tuple"),
        },
    }
    sha = _atomic_write_json(p, rolled)
    return {"generation": rolled["generation"], "pointer_sha256": sha, "state": rolled}
