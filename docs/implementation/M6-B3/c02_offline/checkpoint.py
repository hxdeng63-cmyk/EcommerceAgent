"""Dormant checkpoint and dispatch candidate. Callers supply only offline fixture pins."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from time import monotonic


class Denied(Exception):
    def __init__(self, code, *, detail=None):
        super().__init__(code)
        self.detail = detail


IDENTITY_DIGESTS = (
    "plan", "sources", "corpus", "index", "parent", "target", "ownership", "seed", "store",
)
ACTIONS = {"upload": 40, "parse": 100, "load_text": 2000, "load_index_map": 2000}
MAX_ATTEMPTS = 3
MAX_DEADLINE = timedelta(seconds=2700)
HEX = re.compile(r"[0-9a-f]{64}")
RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")


def require(condition, code, *, detail=None):
    if not condition:
        raise Denied(code, detail=detail)


def digest(raw):
    return sha256(raw).hexdigest()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n").encode()


def strict(raw):
    def unique(pairs):
        value = dict(pairs)
        require(len(value) == len(pairs), "duplicate_fields")
        return value

    def invalid_constant(_):
        raise Denied("invalid_number")

    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid_constant)
    except (UnicodeError, ValueError, RecursionError):
        raise Denied("invalid_json") from None
    require(isinstance(data, dict), "record_shape")
    return data


def fields(record, keys):
    require(isinstance(record, dict) and set(record) == set(keys), "record_shape")


def hex_value(value):
    require(isinstance(value, str) and HEX.fullmatch(value), "digest_shape")


def run_id(value):
    require(isinstance(value, str) and RUN_ID.fullmatch(value), "identity_shape")


def instant(value):
    require(isinstance(value, str), "time_shape")
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        raise Denied("time_shape") from None
    require(dt.utcoffset() == timedelta(0), "utc_required")
    return dt


def actual_time(value):
    require(isinstance(value, datetime) and value.utcoffset() == timedelta(0), "utc_required")
    return value


def finite_time(value):
    require(type(value) in (int, float) and float("-inf") < value < float("inf"), "monotonic_clock_invalid")
    return value


@dataclass(frozen=True)
class FixturePins:
    """Supplied by a separate synthetic trust source. Local files never supply these pins."""

    scope_sha256: str
    checkpoint_sha256: str
    checkpoint_sequence: int
    path: Path
    decision_sha256: str


@dataclass(frozen=True)
class FrozenAttempt:
    origin: str
    run: str
    window: str
    offset: int
    keys: tuple
    number: int
    actions: tuple
    origins: tuple
    started: datetime
    deadline: datetime
    expires: datetime


def bound_scope(raw, pin):
    require(digest(raw) == pin.scope_sha256, "scope_pin_mismatch")
    scope = strict(raw)
    fields(scope, ("type", "decision_sha256", "identity", "attempt", "prior_scope_sha256"))
    require(scope["type"] == "m6-c02-offline-attempt@1", "scope_type")
    require(scope["decision_sha256"] == pin.decision_sha256, "decision_pin_mismatch")
    identity = scope["identity"]
    fields(identity, (*IDENTITY_DIGESTS, "dataset"))
    for item in IDENTITY_DIGESTS:
        hex_value(identity[item])
    run_id(identity["dataset"])
    prior = scope["prior_scope_sha256"]
    if prior is not None:
        hex_value(prior)
    a = scope["attempt"]
    fields(a, ("origin", "run", "window", "offset", "keys", "number", "actions", "origins",
               "started", "deadline", "expires"))
    run_id(a["origin"])
    run_id(a["run"])
    require(isinstance(a["window"], str) and re.fullmatch(r"w[0-9]{3}", a["window"]), "window_shape")
    require(type(a["offset"]) is int and a["offset"] >= 0, "offset_shape")
    require(type(a["number"]) is int and 1 <= a["number"] <= MAX_ATTEMPTS, "attempt_limit")
    require(isinstance(a["keys"], list) and 1 <= len(a["keys"]) <= 2000, "keys_limit")
    for key in a["keys"]:
        run_id(key)
    require(a["keys"] == sorted(set(a["keys"])), "keys_order")
    require(isinstance(a["actions"], list) and a["actions"] and all(isinstance(v, str) and v in ACTIONS for v in a["actions"]), "action_scope")
    require(len(set(a["actions"])) == len(a["actions"]), "action_scope")
    require(isinstance(a["origins"], dict) and set(a["origins"]) == set(a["keys"]), "content_scope")
    for key in a["keys"]:
        hex_value(a["origins"][key])
    started, deadline, expires = tuple(instant(a[key]) for key in ("started", "deadline", "expires"))
    require(started < deadline <= expires and deadline - started <= MAX_DEADLINE, "deadline_bounds")
    return identity, prior, FrozenAttempt(
        a["origin"], a["run"], a["window"], a["offset"], tuple(a["keys"]), a["number"], tuple(a["actions"]),
        tuple(sorted(a["origins"].items())), started, deadline, expires,
    )


def verified_checkpoint(raw, pin, scopes, identity, attempt, events):
    require(digest(raw) == pin.checkpoint_sha256, "checkpoint_pin_mismatch")
    checkpoint = strict(raw)
    fields(checkpoint, ("type", "sequence", "identity", "origin", "scope_sha256", "events", "observations", "observed_at"))
    require(checkpoint["type"] == "m6-c02-offline-checkpoint@1", "checkpoint_type")
    require(type(checkpoint["sequence"]) is int and checkpoint["sequence"] == pin.checkpoint_sequence == len(events), "checkpoint_sequence")
    require(checkpoint["identity"] == identity and checkpoint["origin"] == attempt.origin, "checkpoint_identity")
    require(checkpoint["events"] == [event[0] for event in events], "checkpoint_prefix")
    previous_scope = checkpoint["scope_sha256"]
    hex_value(previous_scope)
    require(previous_scope in scopes, "checkpoint_scope_missing")
    previous_identity, _, previous = bound_scope(scopes[previous_scope], FixturePins(previous_scope, "", 0, pin.path, pin.decision_sha256))
    require(previous_identity == identity and previous.origin == attempt.origin, "checkpoint_identity")
    require(isinstance(checkpoint["observations"], dict), "observation_shape")
    return checkpoint, previous


def verify_sequence(events, observations, evidence, identity, *, observed_at):
    requests = {}
    replies = set()
    seen = set()
    for event_sha, event in events:
        require(event_sha not in seen, "duplicate_journal_event")
        seen.add(event_sha)
        kind = event.get("kind")
        if kind == "intent":
            keys = ("kind", "run", "attempt", "action", "keys", "scope_sha256", "content", "recorded_at")
            if "documents" in event and event.get("action") == "parse":
                keys += ("documents",)
            fields(event, keys)
            require(isinstance(event["action"], str) and event["action"] in ACTIONS and isinstance(event["keys"], list), "journal_intent")
            if "documents" in event:
                validate_parse_documents(event["documents"], event["keys"])
            requests[event_sha] = event
        elif kind == "response":
            fields(event, ("kind", "request_sha256", "evidence_sha256"))
            key = event["request_sha256"]
            hex_value(key)
            hex_value(event["evidence_sha256"])
            require(key in requests and key not in replies, "journal_response")
            replies.add(key)
        else:
            raise Denied("journal_event")
    require(set(observations) == set(requests), "unresolved_outcome")
    qualified = []
    for request_sha, event in requests.items():
        outcome = observations[request_sha]
        fields(outcome, ("state", "evidence_sha256", "source"))
        hex_value(outcome["evidence_sha256"])
        require(outcome["source"] == "independent_fixture_readback", "unqualified_outcome")
        require(outcome["state"] in ("applied", "proved_absent", "recoverable_fail", "cancelled"), "unresolved_outcome")
        raw = evidence.get(outcome["evidence_sha256"])
        require(isinstance(raw, bytes) and digest(raw) == outcome["evidence_sha256"], "reconciliation_evidence_pin")
        witness = strict(raw)
        expected = {
            "type": "m6-c02-offline-observation@1", "identity": identity, "event_sha256": request_sha,
            "state": outcome["state"], "observed_after_dispatch": True,
        }
        if outcome["state"] == "recoverable_fail":
            require(event["action"] == "parse" and "documents" in event, "reconciliation_evidence_scope")
            expected["documents"] = event["documents"]
            expected["remote_run"] = "FAIL"
            failure_at = instant(witness.get("observed_at"))
            require(instant(event["recorded_at"]) <= failure_at == observed_at, "reconciliation_evidence_scope")
            expected["observed_at"] = witness["observed_at"]
        require(witness == expected, "reconciliation_evidence_scope")
        require(type(witness["observed_after_dispatch"]) is bool, "reconciliation_evidence_scope")
        qualified.append((event, outcome["state"], request_sha in replies))
    return qualified


def validate_parse_documents(documents, keys):
    require(all(isinstance(key, str) for key in keys), "parse_document_scope")
    require(isinstance(documents, dict) and set(documents) == set(keys), "parse_document_scope")
    for document in documents.values():
        run_id(document)
    require(len(set(documents.values())) == len(keys), "parse_document_scope")


@contextmanager
def locked_store(root):
    require(root.is_dir() and root.resolve() == root, "store_unavailable")
    lock = root / ".writer.lock"
    try:
        handle = lock.open("xb")
    except FileExistsError:
        raise Denied("store_locked") from None
    try:
        with handle:
            handle.write(b"c02 offline fixture writer\n")
        yield
    finally:
        lock.unlink()


def verify_store_seal(root, origin, expected_sha256):
    seal = root / "seal.json"
    require(seal.is_file() and seal.resolve() == seal, "store_seal")
    raw = seal.read_bytes()
    require(digest(raw) == expected_sha256, "store_seal")
    data = strict(raw)
    fields(data, ("type", "origin", "nonce"))
    require(data["type"] == "m6-c02-offline-store@1" and data["origin"] == origin, "store_seal")
    hex_value(data["nonce"])


class Journal:
    def __init__(self, root):
        require(root.is_dir() and root.resolve() == root, "journal_path")
        self.root = root
        self.events = []
        for index, path in enumerate(sorted(root.iterdir())):
            require(path.is_file() and path.resolve() == path, "journal_path")
            require(re.fullmatch(fr"{index:08d}-[a-f0-9]{{64}}\.json", path.name), "journal_sequence")
            raw = path.read_bytes()
            sha = digest(raw)
            require(path.name == f"{index:08d}-{sha}.json", "journal_digest")
            self.events.append((sha, strict(raw)))

    def append(self, event):
        from os import fsync

        raw = encode(event)
        sha = digest(raw)
        require(all(previous != sha for previous, _ in self.events), "duplicate_journal_event")
        path = self.root / f"{len(self.events):08d}-{sha}.json"
        with path.open("xb") as out:
            out.write(raw)
            out.flush()
            fsync(out.fileno())
        require(path.read_bytes() == raw, "journal_durability")
        self.events.append((sha, strict(raw)))
        return sha


class FixtureAttempt:
    """Fixture-only dispatch. Receipt files never choose the scope, deadline or outcome."""

    @classmethod
    @contextmanager
    def open(cls, *, scope, prior_scopes, checkpoint, evidence, current_identity, store, trust, clock, ticker=monotonic):
        pin = trust()
        require(isinstance(pin, FixturePins), "fixture_pins_unavailable")
        require(store.resolve() == pin.path and store.absolute() == pin.path, "store_identity")
        for sha in (pin.scope_sha256, pin.checkpoint_sha256, pin.decision_sha256):
            hex_value(sha)
        identity, prior_scope, attempt = bound_scope(scope, pin)
        if callable(current_identity):
            read_identity = current_identity
        else:
            # Synthetic adapters can expose a mapping for existing fixture callers.
            def read_identity():
                return current_identity
        require(identity == read_identity(), "current_identity_mismatch")
        with locked_store(store):
            verify_store_seal(store, attempt.origin, identity["store"])
            journal = Journal(store / "journal")
            older = {**prior_scopes, pin.scope_sha256: scope}
            cp, previous = verified_checkpoint(checkpoint, pin, older, identity, attempt, journal.events)
            if cp["scope_sha256"] == pin.scope_sha256:
                require(prior_scope is None or prior_scope in older, "previous_scope_unknown")
            else:
                require(cp["scope_sha256"] == prior_scope, "checkpoint_predecessor")
                require(previous.run != attempt.run, "run_reused")
                require(
                    (attempt.window, attempt.offset, attempt.keys, attempt.origins)
                    == (previous.window, previous.offset, previous.keys, previous.origins),
                    "attempt_slice_changed",
                )
                require(attempt.number == previous.number + 1, "attempt_sequence")
                require(attempt.started >= previous.started, "clock_rollback")
            observed = instant(cp["observed_at"])
            require(observed >= previous.started, "checkpoint_time")
            chain = {}
            link, child = pin.scope_sha256, None
            while link is not None:
                require(link in older and link not in chain, "attempt_lineage")
                old_identity, prior, parent = bound_scope(older[link], FixturePins(link, "", 0, pin.path, pin.decision_sha256))
                require(old_identity == identity and parent.origin == attempt.origin, "checkpoint_identity")
                if child is not None:
                    require(parent.number + 1 == child.number and parent.run != child.run, "attempt_sequence")
                    require(parent.started <= child.started and (parent.window, parent.offset, parent.keys, parent.origins)
                            == (child.window, child.offset, child.keys, child.origins), "attempt_lineage")
                chain[link] = parent
                child, link = parent, prior
            require(child.number == 1, "attempt_lineage")

            qualified = verify_sequence(journal.events, cp["observations"], evidence, identity, observed_at=observed)
            previous_number = 0
            for event, _, _ in qualified:
                event_pin = event["scope_sha256"]
                hex_value(event_pin)
                require(event_pin in chain, "journal_scope_unknown")
                old_attempt = chain[event_pin]
                require(previous_number <= old_attempt.number <= previous.number, "journal_order")
                previous_number = old_attempt.number
                require(event["run"] == old_attempt.run and event["attempt"] == old_attempt.number, "journal_attempt_identity")
                recorded = instant(event["recorded_at"])
                require(old_attempt.started <= recorded < old_attempt.deadline and recorded <= observed, "journal_time")
                require(event["action"] in old_attempt.actions and all(isinstance(key, str) and key in old_attempt.keys for key in event["keys"]), "journal_event_scope")
                require(1 <= len(event["keys"]) <= ACTIONS[event["action"]], "journal_event_scope")
                event_keys = set(event["keys"])
                require(event["keys"] == [key for key in old_attempt.keys if key in event_keys], "journal_event_scope")
                require(event["content"] == {key: dict(old_attempt.origins)[key] for key in event["keys"]}, "journal_content_scope")
            session = cls(attempt, pin, journal, qualified, trust, clock, ticker, observed, identity, read_identity)
            try:
                session.check()
                yield session
            finally:
                session.opened = False

    def __init__(self, attempt, pin, journal, qualified, trust, clock, ticker, observed, identity, read_identity):
        self.attempt, self.pin, self.journal = attempt, pin, journal
        self.qualified = [(event, state) for event, state, _ in qualified]
        self.requires_new_attempt = any(event["attempt"] == attempt.number and not replied for event, _, replied in qualified)
        self.trust, self.clock, self.ticker = trust, clock, ticker
        self.started = actual_time(clock())
        require(self.started >= observed, "clock_rollback")
        self.identity = identity
        self.read_identity = read_identity
        self.open_tick = finite_time(ticker())
        self.latest = self.started
        self.latest_tick = self.open_tick
        self.opened = True
        self.unknown = False
        self.running = False

    def check(self):
        require(self.opened, "lease_closed")
        require(self.trust() == self.pin, "trust_changed")
        require(self.read_identity() == self.identity, "current_identity_mismatch")
        verify_store_seal(self.pin.path, self.attempt.origin, self.identity["store"])
        now, tick = actual_time(self.clock()), finite_time(self.ticker())
        require(now >= self.latest and tick >= self.latest_tick, "clock_rollback")
        self.latest, self.latest_tick = now, tick
        require(now >= self.attempt.started, "before_attempt_start")
        require(now < self.attempt.expires and now < self.attempt.deadline, "deadline_expired")
        require(tick - self.open_tick < (self.attempt.deadline - self.started).total_seconds(), "deadline_expired")

    def dispatch(self, action, keys, callback, *, prepare=lambda: None, documents=None, read_parse_status=None):
        self.check()
        require(not self.unknown and not self.running, "unresolved_outcome")
        require(not any(state == "cancelled" for _, state in self.qualified), "cancelled_outcome")
        require(not self.requires_new_attempt, "fresh_attempt_required")
        attempt = self.attempt
        require(action in attempt.actions, "action_scope")
        allowed = set(attempt.keys)
        require(isinstance(keys, list) and 1 <= len(keys) <= ACTIONS[action], "group_limit")
        for key in keys:
            run_id(key)
        key_set = set(keys)
        require(keys == [key for key in attempt.keys if key in key_set] and key_set <= allowed, "keys_scope")
        if documents is not None:
            require(action == "parse", "parse_document_scope")
            validate_parse_documents(documents, keys)
            documents = dict(documents)
        retries = {}
        for key in keys:
            prior = [(event, state) for event, state in self.qualified if event["action"] == action and key in event["keys"]]
            if prior:
                event, state = prior[-1]
                require(event["attempt"] < attempt.number, "operation_already_consumed")
                if action == "parse":
                    require(state == "recoverable_fail", "reparse_requires_confirmed_failure")
                    require(len(prior) < 2, "reparse_limit")
                    prior_document = event["documents"][key]
                    require(documents is not None and documents[key] == prior_document and callable(read_parse_status),
                            "reparse_document_mismatch")
                    retries[key] = prior_document
                else:
                    require(state == "proved_absent", "operation_already_consumed")
        event = {
            "kind": "intent", "run": attempt.run, "attempt": attempt.number, "scope_sha256": self.pin.scope_sha256,
            "action": action, "keys": keys.copy(), "content": {key: dict(attempt.origins)[key] for key in keys},
            "recorded_at": self.latest.isoformat(),
        }
        if documents is not None:
            event["documents"] = documents
        self.unknown = True
        self.running = True
        try:
            request_sha = self.journal.append(event)
            self.check()
            prepare()
            self.check()
            for key, document in retries.items():
                current = read_parse_status(key, document)
                require(isinstance(current, dict) and current == {
                    "dataset": self.identity["dataset"], "key": key, "document": document,
                    "run": "FAIL", "recoverable": True,
                } and current["recoverable"] is True, "reparse_failure_unconfirmed")
                self.check()
            last = self.journal.root / f"{len(self.journal.events)-1:08d}-{request_sha}.json"
            require(last.is_file() and last.resolve() == last and digest(last.read_bytes()) == request_sha, "intent_changed")
            self.check()
            result = callback(request_sha)
            require(isinstance(result, bytes) and result, "fixture_response_unavailable")
            self.journal.append({"kind": "response", "request_sha256": request_sha, "evidence_sha256": digest(result)})
            self.qualified.append((event, "applied"))
            self.unknown = False
            return result
        finally:
            self.running = False
