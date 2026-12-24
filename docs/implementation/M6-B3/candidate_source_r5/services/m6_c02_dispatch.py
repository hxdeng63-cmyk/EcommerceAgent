"""Durable single-attempt dispatch for isolated C02 transports."""

import hashlib
import os
import stat
from contextlib import contextmanager

REQUEST_FIELDS = ("action", "role", "statement", "arguments", "keys", "content_sha256")
MUTATIONS = frozenset({"insert_text", "insert_map", "upload", "parse", "reparse"})
GROUP_LIMITS = {"upload": 40, "parse": 100, "reparse": 100}
CHECKPOINT_FIELDS = ("record_type", "sequence", "journal_head_sha256", "record_sha256", "observed_at")
CHECKPOINT_TYPE = "m6-c02-product-checkpoint@1"


def validate_schedule(lease, requests):
    """Bind the independently generated request schedule before any factory call."""
    c = lease.contract
    record = lease.record
    c.require(type(requests) is list and requests, "c02_dispatch_schedule")
    usage = record["c02_budget"]
    c.require(len(requests) <= min(usage["connections"], usage["requests"]), "c02_budget_exhausted")
    counts = dict.fromkeys(record["c02_actions"], 0)
    for request in requests:
        c.exact_fields(request, REQUEST_FIELDS, "request")
        action = request["action"]
        c.require(type(action) is str and action in counts, "c02_action_not_approved")
        c.require(action not in MUTATIONS, "c02_mutation_unavailable")
        counts[action] += 1
        c.require(counts[action] <= usage["actions"][action], "c02_action_budget_exhausted")
        role = "writer" if action in MUTATIONS else "reader"
        c.require(request["role"] == role, "c02_metadata_roles")
        c.require(type(request["statement"]) is str and request["statement"], "c02_statement_shape")
        c.require(type(request["arguments"]) is list, "c02_arguments_shape")
        keys = request["keys"]
        limit = GROUP_LIMITS.get(action, c.WINDOW_SIZE)
        c.require(
            type(keys) is list and len(keys) <= limit and (keys or action not in MUTATIONS), "c02_request_key_limit"
        )
        for key in keys:
            c.token(key, "key")
        c.require(keys == sorted(set(keys)), "c02_request_key_order")
        c.exact_fields(request["content_sha256"], keys, "request_content")
        for sha in request["content_sha256"].values():
            c.hash_value(sha, "request_content")
    packed = c.canonical(requests)
    c.require(c.raw_sha256(packed) == record["c02_scope"]["requests_sha256"], "c02_dispatch_not_bound")
    return tuple(c.canonical(request) for request in c.strict_json(packed))


def _regular(path, mode):
    info = path.lstat()
    return mode(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


class Journal:
    def __init__(self, contract, root):
        self.contract, self.root = contract, root
        self.path = root / "dispatch.journal"
        self.sequence, self.head, self.length = 0, None, 0
        self.digest = hashlib.sha256()
        self.pending = set()
        self.claims = set()
        contract.require(_regular(self.path, stat.S_ISREG), "c02_journal_path")
        with self.path.open("rb") as input_file:
            for line in input_file:
                contract.require(line.endswith(b"\n"), "c02_journal_torn")
                self._admit(contract.strict_json(line), line)

    def _admit(self, row, raw):
        c = self.contract
        c.exact_fields(row, ("sequence", "previous", "event"), "journal")
        c.require(
            type(row["sequence"]) is int and row["sequence"] == self.sequence and row["previous"] == self.head,
            "c02_journal_lineage",
        )
        event = row["event"]
        c.require(type(event) is dict, "c02_journal_event")
        c.require(raw == c.canonical(row) + b"\n", "c02_journal_canonical")
        sha = c.raw_sha256(raw)
        kind = event.get("type")
        if kind == "claim":
            c.exact_fields(event, ("type", "record_sha256"), "claim")
            record_sha = c.hash_value(event["record_sha256"], "record_sha256")
            c.require(record_sha not in self.claims and not self.pending, "c02_journal_replay")
            self.claims.add(record_sha)
        elif kind == "reserve":
            c.exact_fields(event, ("type", "record_sha256", "request_sha256", "request_ordinal", "at"), "reserve")
            c.require(event["record_sha256"] in self.claims and not self.pending, "c02_journal_replay")
            c.hash_value(event["request_sha256"], "request_sha256")
            c.integer(event["request_ordinal"], 0, 2**31 - 1, "request_ordinal")
            c.instant(event["at"], "at")
            self.pending.add(sha)
        elif kind == "result":
            c.exact_fields(event, ("type", "reservation_sha256", "state", "response_sha256"), "result")
            c.require(event["reservation_sha256"] in self.pending, "c02_journal_replay")
            c.require(event["state"] in ("observed", "refused_before_dispatch"), "c02_journal_result")
            if event["state"] == "observed":
                c.hash_value(event["response_sha256"], "response_sha256")
            else:
                c.require(event["response_sha256"] is None, "c02_journal_result")
            self.pending.remove(event["reservation_sha256"])
        else:
            raise c.Refused("c02_journal_event")
        self.head, self.sequence, self.length = sha, self.sequence + 1, self.length + len(raw)
        self.digest.update(raw)
        return sha

    def append(self, event):
        self.verify_tip()
        row = {"sequence": self.sequence, "previous": self.head, "event": event}
        raw = self.contract.canonical(row) + b"\n"
        with self.path.open("ab") as sink:
            sink.write(raw)
            sink.flush()
            os.fsync(sink.fileno())
        sha = self._admit(row, raw)
        self.verify_tip()
        return sha

    def verify_tip(self):
        c = self.contract
        c.require(_regular(self.path, stat.S_ISREG) and self.path.stat().st_size == self.length, "c02_journal_changed")
        with self.path.open("rb") as source:
            c.require(hashlib.file_digest(source, "sha256").digest() == self.digest.digest(), "c02_journal_changed")


@contextmanager
def _exclusive_store(lease):
    c = lease.contract
    relative = c.relative_path(lease.record["c02_physical"]["store"], "store")
    store = lease.root.joinpath(*relative.parts)
    c.require(
        store.is_dir() and store.resolve(strict=True) == store and _regular(store, stat.S_ISDIR), "c02_store_path"
    )
    lock = store / ".c02-writer.lock"
    try:
        with lock.open("xb") as out:
            out.write(b"m6-c02-product-writer-lock@1\n")
            out.flush()
            os.fsync(out.fileno())
    except FileExistsError:
        raise c.Refused("c02_store_locked") from None
    try:
        yield store
    finally:
        lock.unlink()


def _checkpoint(lease, store, journal):
    c = lease.contract
    scope = lease.record["c02_scope"]
    cp_path = store / "c02-checkpoint.json"
    c.require(_regular(cp_path, stat.S_ISREG), "c02_checkpoint_path")
    raw = cp_path.read_bytes()
    pin = "checkpoint_sha256" if lease.route is c.Route.WINDOW else "dispatch_checkpoint_sha256"
    c.require(c.raw_sha256(raw) == scope[pin], "c02_checkpoint_not_pinned")
    value = c.strict_json(raw)
    c.exact_fields(value, CHECKPOINT_FIELDS, "checkpoint")
    c.require(value["record_type"] == CHECKPOINT_TYPE, "c02_checkpoint_type")
    seq = c.integer(value["sequence"], 0, 2**31 - 1, "sequence")
    c.require((seq, value["journal_head_sha256"]) == (journal.sequence, journal.head), "c02_checkpoint_journal_drift")
    c.require(seq == 0 and value["record_sha256"] is None, "c02_reconciliation_unavailable")
    observed = c.instant(value["observed_at"], "observed_at")
    c.require(observed <= lease.check(), "c02_checkpoint_in_future")
    if lease.route is c.Route.WINDOW:
        c.require(scope["checkpoint_sequence"] == seq, "c02_checkpoint_sequence")
        c.require(
            scope["attempt"] == 1 and scope["window_id"] == "w000" and scope["offset"] == 0,
            "c02_predecessor_unavailable",
        )
    return raw, cp_path


class Dispatch:
    """Consume an anchored schedule on one synthetic transport and never retry it."""

    def __init__(self, lease, schedule, *, factory, independent_identity, accept_response, verify_inputs=None):
        self.lease, self.contract = lease, lease.contract
        self.wire = validate_schedule(lease, schedule)
        self._factory = factory
        self._identity = independent_identity
        self._accept = accept_response
        self._verify_inputs = verify_inputs

    def _check(self, action=None):
        self.lease.check(action)
        record = self.lease.record
        self.contract.require(
            self.contract.canonical(self._identity())
            == self.contract.canonical(
                {
                    "plan": record["c02_plan"],
                    "physical": record["c02_physical"],
                }
            ),
            "c02_current_identity",
        )
        return self.lease.check(action)

    def _check_boundary(self, journal, cp_path, checkpoint, action=None):
        self._check(action)
        if self._verify_inputs is not None:
            self._verify_inputs()
        try:
            stable = _regular(cp_path, stat.S_ISREG) and cp_path.read_bytes() == checkpoint
        except OSError:
            stable = False
        self.contract.require(stable, "c02_checkpoint_changed")
        journal.verify_tip()
        return self.lease.check(action)

    def run(self):
        self._check()
        c, lease = self.contract, self.lease
        with _exclusive_store(lease) as store:
            journal = Journal(c, store)
            c.require(not journal.pending, "c02_outcome_unknown")
            c.require(lease.record_sha not in journal.claims, "c02_attempt_consumed")
            checkpoint, cp_path = _checkpoint(lease, store, journal)
            self._check_boundary(journal, cp_path, checkpoint)
            journal.append({"type": "claim", "record_sha256": lease.record_sha})
            self._check_boundary(journal, cp_path, checkpoint)
            transport = self._factory()
            self._check_boundary(journal, cp_path, checkpoint)
            responses = []
            for ordinal, packed in enumerate(self.wire):
                request = c.strict_json(packed)
                action = request["action"]
                at = self._check_boundary(journal, cp_path, checkpoint, action)
                stamp = at.isoformat().replace("+00:00", "Z")
                reservation = journal.append(
                    {
                        "type": "reserve",
                        "record_sha256": lease.record_sha,
                        "request_sha256": c.raw_sha256(packed),
                        "request_ordinal": ordinal,
                        "at": stamp,
                    }
                )
                sent = False
                try:
                    self._check_boundary(journal, cp_path, checkpoint, action)
                    connection = transport.connect(request["role"])
                    self._check_boundary(journal, cp_path, checkpoint, action)
                    c.require(c.canonical(request) == packed, "c02_dispatch_arguments_changed")
                    sent = True
                    observed = connection.send(request)
                    self._check_boundary(journal, cp_path, checkpoint, action)
                    c.require(c.canonical(request) == packed, "c02_dispatch_arguments_changed")
                    confirmed = self._accept(request, observed)
                    self._check_boundary(journal, cp_path, checkpoint, action)
                    journal.append(
                        {
                            "type": "result",
                            "reservation_sha256": reservation,
                            "state": "observed",
                            "response_sha256": c.object_sha256(confirmed),
                        }
                    )
                    responses.append(confirmed)
                except Exception as error:
                    if sent:
                        raise c.Refused("c02_outcome_unknown", getattr(error, "code", "transport_error")) from None
                    journal.append(
                        {
                            "type": "result",
                            "reservation_sha256": reservation,
                            "state": "refused_before_dispatch",
                            "response_sha256": None,
                        }
                    )
                    if isinstance(error, c.Refused):
                        raise
                    raise c.Refused("c02_connection_unavailable") from None
            journal.verify_tip()
            return responses
