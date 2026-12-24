"""Closed C02 product envelopes and pure validation. No authority or I/O here."""

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import PurePosixPath


EXECUTION_RECORD = "m6-c02-execution-grant@1"
RELEASE_RECORD = "m6-c02-release-authority@1"
PLAN_GENERATION = "m6-c02-plan@1"
KEYS_TOTAL = 42_687
WINDOW_SIZE = 2_000
ATTEMPT_MAX_SECONDS = 2_700
POLL_MAX_SECONDS = 900
SUBPLANS = ("load", "index_actions", "index_identity", "planned_statements", "inputs", "probe", "windows")


class Refused(Exception):
    def __init__(self, code, field=""):
        self.code, self.field = code, field
        super().__init__(code, field)


class Route(str, Enum):
    WINDOW = "c02-window"
    FULL_PROOF = "c02-prove-full"
    RELEASE = "c02-release"


OPERATION = {Route.WINDOW: "window-attempt", Route.FULL_PROOF: "full-physical-proof", Route.RELEASE: "release-index"}
RECORD_TYPE = {Route.WINDOW: EXECUTION_RECORD, Route.FULL_PROOF: EXECUTION_RECORD, Route.RELEASE: RELEASE_RECORD}
WINDOW_ACTIONS = frozenset({"read_ownership", "read_text", "read_documents", "read_chunks", "read_map",
                            "upload", "parse", "reparse", "insert_text", "insert_map"})
PROOF_ACTIONS = frozenset({"read_ownership", "read_text", "read_documents", "read_chunks", "read_map",
                           "read_version_totals", "read_snapshot"})
ROUTE_ACTIONS = {Route.WINDOW: WINDOW_ACTIONS, Route.FULL_PROOF: PROOF_ACTIONS,
                 Route.RELEASE: PROOF_ACTIONS | {"read_release_destination", "compare_release"}}
_DIGEST = re.compile(r"[0-9a-f]{64}")
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_PATH_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
_UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{6})?Z")


def require(condition, code, field=""):
    if not condition:
        raise Refused(code, field)


def explicit_route(value):
    try:
        return Route(value)
    except (TypeError, ValueError):
        raise Refused("c02_route_required", "route") from None


def registry_kind(route):
    return "release" if explicit_route(route) is Route.RELEASE else "execution"


def select_credential(route, *, grant, authority):
    """Choose a single credential slot from the selected route before reading it."""
    release = explicit_route(route) is Route.RELEASE
    selected, stray = (authority, grant) if release else (grant, authority)
    require(stray is None, "c02_stray_credential", "grant" if release else "authority")
    require(selected is not None, "c02_credential_required", "authority" if release else "grant")
    return selected


def canonical(value):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        raise Refused("c02_invalid_encoding") from None


def raw_sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def object_sha256(value):
    return raw_sha256(canonical(value))


def strict_json(raw):
    def object_pairs(pairs):
        values = {}
        for key, value in pairs:
            require(key not in values, "c02_duplicate_key")
            values[key] = value
        return values

    def bad_constant(_):
        raise Refused("c02_invalid_json")

    require(type(raw) is bytes, "c02_invalid_encoding")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=object_pairs, parse_constant=bad_constant)
        canonical(value)  # Reject unpaired Unicode surrogates and non-finite exponents.
        return value
    except (ValueError, RecursionError):
        raise Refused("c02_invalid_json") from None


def exact_fields(value, expected, field):
    require(type(value) is dict and value.keys() == set(expected), "c02_closed_fields", field)


def _match(pattern, value, field):
    require(type(value) is str and pattern.fullmatch(value) is not None, "c02_field_type", field)
    return value


def hash_value(value, field):
    return _match(_DIGEST, value, field)


def token(value, field):
    return _match(_TOKEN, value, field)


def integer(value, low, high, field):
    require(type(value) is int and low <= value <= high, "c02_integer_range", field)
    return value


def relative_path(value, field):
    require(type(value) is str and 0 < len(value) <= 512, "c02_path_invalid", field)
    parts = value.split("/")
    reserved = {"CON", "PRN", "AUX", "NUL"} | {f"{prefix}{n}" for prefix in ("COM", "LPT") for n in range(1, 10)}
    require(all(_PATH_PART.fullmatch(part) and not part.endswith(".")
                and part.split(".", 1)[0].upper() not in reserved for part in parts), "c02_path_invalid", field)
    return PurePosixPath(*parts)


def instant(value, field="time"):
    _match(_UTC, value, field)
    try:
        result = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        raise Refused("c02_time_invalid", field) from None
    canonical_time = result.isoformat().replace("+00:00", "Z")
    require(canonical_time == value, "c02_time_invalid", field)
    return result


def utc_time(value):
    require(type(value) is datetime and value.utcoffset() == timedelta(0), "c02_clock_invalid")
    return value.astimezone(timezone.utc)


def _validate_plan(value):
    digests = ("file_sha256", "parent_plan_sha256", "source_witness_sha256", "input_witness_sha256",
               "parent_sha256", "target_sha256", "corpus_version", "index_version")
    exact_fields(value, (*digests, "generation", "subplans"), "c02_plan")
    require(value["generation"] == PLAN_GENERATION, "c02_plan_generation")
    for key in digests:
        hash_value(value[key], key)
    exact_fields(value["subplans"], SUBPLANS, "subplans")
    for key, digest in value["subplans"].items():
        hash_value(digest, key)


def _validate_physical(value):
    digests = ("dataset_config_sha256", "ownership_sha256", "seed_manifest_sha256", "metadata_provenance_sha256")
    ids = ("dataset_id", "dataset_name", "run_id", "reader_id", "writer_id")
    exact_fields(value, (*digests, *ids, "store"), "c02_physical")
    for key in digests:
        hash_value(value[key], key)
    for key in ids:
        token(value[key], key)
    relative_path(value["store"], "store")
    require(value["reader_id"] != value["writer_id"], "c02_metadata_roles")


def _validate_timeline(value, route):
    keys = ("started_at", "expires_at", "run_expires_at", "deadline_at", "poll_seconds")
    exact_fields(value, keys, "c02_timeline")
    start, expiry, run_end, deadline = (instant(value[key], key) for key in keys[:-1])
    poll = integer(value["poll_seconds"], 0, POLL_MAX_SECONDS, "poll_seconds")
    require(start < min(expiry, run_end, deadline) and deadline - start <= timedelta(seconds=ATTEMPT_MAX_SECONDS),
            "c02_time_bounds")
    require((route is Route.WINDOW and poll > 0) or (route is not Route.WINDOW and poll == 0), "c02_poll_scope")
    return start, min(expiry, run_end, deadline)


def _validate_budgets(value, actions):
    exact_fields(value, ("connections", "requests", "actions"), "c02_budget")
    integer(value["connections"], 1, 2**31 - 1, "connections")
    total = integer(value["requests"], 1, 2**31 - 1, "requests")
    exact_fields(value["actions"], actions, "actions")
    for action, count in value["actions"].items():
        integer(count, 1, total, action)


def _validate_window(value):
    digests = ("keys_sha256", "contents_sha256", "checkpoint_sha256", "requests_sha256")
    extra = ("window_id", "offset", "count", "attempt", "reparse_per_document", "checkpoint_sequence", "predecessor_sha256")
    exact_fields(value, (*digests, *extra), "c02_window_scope")
    for key in digests:
        hash_value(value[key], key)
    match = _match(re.compile(r"w[0-9]{3}"), value["window_id"], "window_id")
    window = integer(int(match[1:]), 0, (KEYS_TOTAL - 1) // WINDOW_SIZE, "window_id")
    start, end = window * WINDOW_SIZE, min((window + 1) * WINDOW_SIZE, KEYS_TOTAL)
    offset = integer(value["offset"], start, end - 1, "offset")
    integer(value["count"], 1, end - offset, "count")
    integer(value["attempt"], 1, 3, "attempt")
    integer(value["reparse_per_document"], 0, 1, "reparse_per_document")
    integer(value["checkpoint_sequence"], 0, 2**31 - 1, "checkpoint_sequence")
    if window == 0:
        require(value["predecessor_sha256"] is None, "c02_predecessor_scope")
    else:
        hash_value(value["predecessor_sha256"], "predecessor_sha256")


def _validate_proof(value, *, release):
    digests = ("proof_plan_sha256", "checkpoint_sha256", "window_chain_sha256", "requests_sha256", "dispatch_checkpoint_sha256")
    keys = (*digests, "snapshot_id", "max_age_seconds")
    if release:
        release_digests = ("full_proof_sha256", "payload_sha256", "current_version", "intended_version")
        keys += (*release_digests, "kind", "destination", "proof_not_before")
        digests += release_digests
    exact_fields(value, keys, "c02_proof_scope")
    for key in digests:
        hash_value(value[key], key)
    token(value["snapshot_id"], "snapshot_id")
    integer(value["max_age_seconds"], 1, POLL_MAX_SECONDS, "max_age_seconds")
    if release:
        require(value["kind"] == "index", "c02_release_kind")
        require(value["current_version"] != value["intended_version"], "c02_release_version")
        relative_path(value["destination"], "destination")
        instant(value["proof_not_before"], "proof_not_before")


BODY_FIELDS = (
    "record_type", "version", "status", "c02_route", "c02_operation", "c02_plan", "c02_physical",
    "c02_subject", "c02_timeline", "c02_budget", "c02_scope", "c02_actions",
)


def record_tuple(record):
    """Require an exact registry tuple covering every field except the self-digest."""
    return {key: record[key] for key in BODY_FIELDS}


def validate_record(route, raw):
    """Return a detached, strictly validated record; membership is a separate check."""
    route = explicit_route(route)
    record = strict_json(raw)
    exact_fields(record, (*BODY_FIELDS, "record_sha256"), "record")
    require(record["record_type"] == RECORD_TYPE[route], "c02_record_type")
    require(type(record["version"]) is int and record["version"] == 1, "c02_record_version")
    require(record["status"] == "issued", "c02_record_status")
    require(record["c02_route"] == route.value and record["c02_operation"] == OPERATION[route], "c02_record_route")
    _validate_plan(record["c02_plan"])
    _validate_physical(record["c02_physical"])
    token(record["c02_subject"], "c02_subject")
    _validate_timeline(record["c02_timeline"], route)
    actions = record["c02_actions"]
    require(type(actions) is list and actions and all(type(action) is str and action in ROUTE_ACTIONS[route] for action in actions)
            and actions == sorted(set(actions)), "c02_action_scope")
    _validate_budgets(record["c02_budget"], actions)
    if route is Route.WINDOW:
        _validate_window(record["c02_scope"])
        if "reparse" in actions:
            require(record["c02_scope"]["reparse_per_document"] == 1, "c02_reparse_not_scoped")
    else:
        _validate_proof(record["c02_scope"], release=route is Route.RELEASE)
    require(hash_value(record["record_sha256"], "record_sha256") == object_sha256(record_tuple(record)), "c02_self_digest")
    return record


def require_current(route, record, now):
    start, end = _validate_timeline(record["c02_timeline"], explicit_route(route))
    now = utc_time(now)
    require(now >= start, "c02_not_started")
    require(now < end, "c02_expired")
