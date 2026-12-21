"""C02 trust over the repository's fixed public anchor and its governing registry."""

import math
import stat
from datetime import datetime, timedelta
from pathlib import Path

ANCHOR_PATH = "docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json"
RUNTIME_REL = "docs/implementation/runtime"
ANCHOR_KEYS = (
    "schema",
    "issuer",
    "stage",
    "revision",
    "issued_at",
    "trusted_repository_root",
    "execution_registry",
    "release_registry",
    "legacy_nonexpiring_release_records",
    "ownership",
    "registry_rule",
    "no_approval_now",
    "fixture_trust_allowed_in_production",
)
REGISTRY_TYPE = {"execution": "m6-c02-execution-registry@1", "release": "m6-c02-release-registry@1"}


def read_exact_path(contract, root, relative):
    """Refuse repository or file redirects, including Windows junctions."""
    root = Path(root)
    path = root
    try:
        contract.require(root.is_absolute() and root.resolve(strict=True) == root, "c02_path_redirected")
        for part in contract.relative_path(relative, "path").parts:
            path /= part
            status = path.lstat()
            contract.require(
                not stat.S_ISLNK(status.st_mode)
                and not (getattr(status, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT),
                "c02_path_redirected",
            )
        contract.require(stat.S_ISREG(status.st_mode), "c02_file_invalid")
        return path.read_bytes()
    except OSError:
        raise contract.Refused("c02_file_unavailable") from None


def read_anchor(contract, root, *, requested_repo=None):
    root = Path(root)
    if requested_repo is not None:
        contract.require(Path(requested_repo).as_posix() == root.as_posix(), "c02_repo_redirection")
    raw = read_exact_path(contract, root, ANCHOR_PATH)
    anchor = contract.strict_json(raw)
    contract.exact_fields(anchor, ANCHOR_KEYS, "anchor")
    contract.require(
        anchor["schema"] == "m6-root-trust-anchor@1" and anchor["issuer"] == "root" and anchor["stage"] == "M6-B3",
        "c02_anchor_identity",
    )
    contract.integer(anchor["revision"], 1, 2**31 - 1, "anchor_revision")
    for key in ("issued_at", "trusted_repository_root", "ownership", "registry_rule"):
        contract.require(type(anchor[key]) is str and anchor[key], "c02_anchor_field", key)
    try:
        issued_at = datetime.fromisoformat(anchor["issued_at"])
        contract.require(issued_at.utcoffset() is not None, "c02_anchor_time")
    except ValueError:
        raise contract.Refused("c02_anchor_time") from None
    contract.require(anchor["trusted_repository_root"] == root.as_posix(), "c02_anchor_repo_mismatch")
    contract.require(
        anchor["fixture_trust_allowed_in_production"] is False and type(anchor["no_approval_now"]) is bool,
        "c02_anchor_policy",
    )
    legacy = anchor["legacy_nonexpiring_release_records"]
    contract.require(type(legacy) is list and all(type(item) is str for item in legacy), "c02_anchor_legacy_records")
    for key in ("execution_registry", "release_registry"):
        pointer = anchor[key]
        if pointer is not None:
            contract.exact_fields(pointer, ("path", "sha256"), key)
            rel = contract.relative_path(pointer["path"], key)
            contract.require(rel.is_relative_to(RUNTIME_REL) and rel.as_posix() != ANCHOR_PATH, "c02_registry_path")
            contract.hash_value(pointer["sha256"], key)
    if anchor["execution_registry"] is not None and anchor["release_registry"] is not None:
        contract.require(
            anchor["execution_registry"]["path"] != anchor["release_registry"]["path"], "c02_cross_registry_path"
        )
    return anchor, contract.raw_sha256(raw)


def _read_registry(contract, route, root, requested_repo=None):
    kind = contract.registry_kind(route)
    anchor, anchor_sha = read_anchor(contract, root, requested_repo=requested_repo)
    pointer = anchor[f"{kind}_registry"]
    contract.require(pointer is not None, "registry_not_anchored")
    contract.require(anchor["no_approval_now"] is False, "c02_no_approval")
    raw = read_exact_path(contract, root, pointer["path"])
    registry_sha = contract.raw_sha256(raw)
    contract.require(registry_sha == pointer["sha256"], "c02_registry_bytes_changed")
    registry = contract.strict_json(raw)
    contract.exact_fields(registry, ("record_type", "version", "enabled", "records"), "registry")
    contract.require(registry["record_type"] == REGISTRY_TYPE[kind], "c02_registry_kind")
    contract.require(type(registry["version"]) is int and registry["version"] == 1, "c02_registry_version")
    contract.require(registry["enabled"] is True, "c02_registry_disabled")
    records = registry["records"]
    contract.require(type(records) is list and records, "c02_registry_records")
    by_sha = {}
    for entry in records:
        contract.exact_fields(entry, ("record_sha256", "tuple", "revoked"), "registry_entry")
        sha = contract.hash_value(entry["record_sha256"], "registry_entry_sha256")
        contract.require(sha not in by_sha, "c02_registry_duplicate_record")
        contract.require(type(entry["revoked"]) is bool, "c02_registry_revocation_type")
        contract.exact_fields(entry["tuple"], contract.BODY_FIELDS, "registry_tuple")
        entry_route = contract.explicit_route(entry["tuple"]["c02_route"])
        contract.require(contract.registry_kind(entry_route) == kind, "c02_registry_kind")
        contract.validate_record(entry_route, contract.canonical({**entry["tuple"], "record_sha256": sha}))
        by_sha[sha] = entry
    return (anchor_sha, pointer["path"], registry_sha), by_sha


def require_dormant_product(contract, route, requested_repo=None):
    """Check the real governing registry before ever offering a product transport."""
    root = Path(__file__).resolve().parents[5]
    _read_registry(contract, route, root, requested_repo)
    raise contract.Refused("c02_product_transport_unavailable")


class SyntheticLease:
    """Exercise canonical product validation in an isolated replay, with no live authority."""

    def __init__(self, contract, route, root, record_raw, *, clock, ticker):
        self.contract, self.route = contract, contract.explicit_route(route)
        self.root = Path(root)
        marker = read_exact_path(contract, self.root, "c02-synthetic-replay.marker")
        contract.require(marker == b"m6-c02-synthetic-replay@1\n", "c02_synthetic_replay_required")
        self._clock, self._ticker = clock, ticker
        self.pin, rows = _read_registry(contract, route, self.root)
        record = contract.validate_record(route, record_raw)
        self.record_sha = record["record_sha256"]
        self._record_bytes = contract.canonical(record)
        self._timeline_record = {"c02_timeline": record["c02_timeline"]}
        self._membership(rows)
        self._start, self._start_tick = self._observe()
        self._latest, self._latest_tick = self._start, self._start_tick
        self._end = min(
            contract.instant(record["c02_timeline"][key]) for key in ("expires_at", "run_expires_at", "deadline_at")
        )
        self._constrained = self._end
        contract.require_current(route, record, self._start)

    @property
    def record(self):
        return self.contract.strict_json(self._record_bytes)

    def _observe(self):
        now = self.contract.utc_time(self._clock())
        tick = self._ticker()
        self.contract.require(type(tick) in (float, int) and math.isfinite(tick), "c02_elapsed_clock")
        return now, tick

    def _membership(self, rows):
        row = rows.get(self.record_sha)
        self.contract.require(row is not None, "c02_record_not_approved")
        self.contract.require(row["revoked"] is False, "c02_record_revoked")
        self.contract.require(
            self.contract.canonical(row["tuple"]) == self.contract.canonical(self.contract.record_tuple(self.record)),
            "c02_registry_tuple_mismatch",
        )

    def constrain(self, *, observed_at, maximum_age):
        now = self.check()
        self.contract.require(type(maximum_age) is int and maximum_age > 0, "c02_proof_age_bounds")
        self.contract.require(
            observed_at <= now and now - observed_at < timedelta(seconds=maximum_age), "c02_proof_stale"
        )
        self._constrained = min(self._constrained, observed_at + timedelta(seconds=maximum_age))
        self.check()

    def check(self, action=None):
        c = self.contract
        pins, rows = _read_registry(c, self.route, self.root)
        c.require(pins == self.pin, "c02_trust_identity_changed")
        self._membership(rows)
        record = self.record
        c.require(action is None or action in record["c02_actions"], "c02_action_not_approved")
        return self.check_clock()

    def check_clock(self):
        """Only used between in-memory reads of an already captured synthetic snapshot."""
        c, record = self.contract, self._timeline_record
        current, tick = self._observe()
        c.require(current >= self._latest and tick >= self._latest_tick, "c02_clock_rollback")
        c.require_current(self.route, record, current)
        c.require(
            current < self._constrained and tick - self._start_tick < (self._constrained - self._start).total_seconds(),
            "c02_elapsed_or_proof_expired",
        )
        self._latest, self._latest_tick = current, tick
        return current
