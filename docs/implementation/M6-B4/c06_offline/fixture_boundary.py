"""Offline C06 boundary model. The only receiver and clock are local fixtures."""

import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ORIGIN = "https://c06-stage2-fixture.invalid:443/api/v1"
TARGET = "fixture-dataset-93"
NAME = "commerce_kb_514_commerce-kb-514-v2"
VERSION = "commerce-kb-514-v2"
OPEN = "2030-01-01T00:00:00+00:00"
FINGERPRINT = tuple(f"fixture/source-{index:02}.txt" for index in range(63))
KINDS = ("schema", "metric", "business", "method", "report")
ENTRY_KIND = tuple(kind for kind, count in zip(KINDS, (27, 21, 23, 17, 5)) for _ in range(count))
SAMPLES = (0, 27, 48, 71, 88)
MUTATION = {"create": 1, "upload": 93, "slice": 93}
ATTEMPTS = {**MUTATION, "retrieve": 10}
READ = {"old", "inspect", "list", "chunks", "download"}


class Refused(Exception):
    pass


def require(condition, code):
    if not condition:
        raise Refused(code)


def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def sha(content):
    return hashlib.sha256(content).hexdigest()


def instant(text):
    try:
        dt = datetime.fromisoformat(text)
    except (TypeError, ValueError) as error:
        raise Refused("utc_window") from error
    require(dt.utcoffset() == timedelta(0), "utc_window")
    return dt


def fixture_sources():
    return {name: f"anonymous offline witness {i}".encode() for i, name in enumerate(FINGERPRINT)}


def document(index):
    return f"[fixture] {VERSION}/{ENTRY_KIND[index]}/fixture-{index:02}\nSynthetic body {index:02}.".encode()


@dataclass(frozen=True)
class Binding:
    dataset: str
    document: str
    chunk: str
    digest: str
    citation: str


def binding(index):
    return Binding(TARGET, f"doc-{index:02}", f"chunk-{index:02}", sha(document(index)), f"fixture-citation:{index:02}")


EXPECTED_BINDINGS = tuple(binding(i) for i in range(len(ENTRY_KIND)))


@dataclass(frozen=True)
class Scope:
    origin: str = ORIGIN
    deployment: str = "nonproduction-fixture"
    principal: str = "fixture-principal"
    authority: str = "fixture-authority"
    grant: str = "fixture-grant-not-operable"
    run: str = "fixture-run-93"
    ledger: str = ""
    model: str = "fixture-embed-v1"
    provider: str = "in-process-fixture-provider"
    dataset_id: str = TARGET
    dataset_name: str = NAME
    version: str = VERSION
    stage: str = "candidate"
    bundle_sha: str = sha(packed([asdict(item) for item in EXPECTED_BINDINGS]))
    source_pins: tuple = tuple((name, sha(data)) for name, data in fixture_sources().items())
    admitted_fixture: bool = True
    starts: str = OPEN
    expires: str = "2030-01-01T00:30:00+00:00"
    logical: int = 1100
    physical: int = 1500
    write_bytes: int = 1024 * 1024
    embeddings: int = 103
    cost_units: int = 103  # Fictional fixed unit per reserved embedding, no currency.


@dataclass
class Clock:
    now: datetime = instant(OPEN)
    fingerprint_delay: float = 0

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


@dataclass(frozen=True)
class Request:
    op: str
    method: str
    url: str
    body: bytes = b""


def request(operation, index=0):
    base = f"/datasets/{TARGET}"
    if operation == "old":
        return Request(operation, "GET", ORIGIN + "/datasets")
    if operation == "inspect":
        return Request(operation, "GET", ORIGIN + base)
    if operation == "list":
        return Request(operation, "GET", ORIGIN + base + "/documents")
    if operation == "create":
        return Request(operation, "POST", ORIGIN + "/datasets", packed({"name": NAME, "permission": "me", "parser_id": "naive"}))
    if operation == "retrieve":
        require(type(index) is int and 0 <= index < 10, "question")
        kind = KINDS[index // 2]
        body = {"question": f"Synthetic {'empty' if index % 2 else 'positive'} {kind}?", "dataset_ids": [TARGET],
                "document_ids": [binding(i).document for i, label in enumerate(ENTRY_KIND) if label == kind],
                "top_k": 5, "similarity_threshold": 0.2, "vector_similarity_weight": 0.3, "page": 1, "page_size": 5}
        return Request(operation, "POST", ORIGIN + "/retrieval", packed(body))
    require(type(index) is int and 0 <= index < 93, "document")
    base += "/documents"
    if operation == "upload":
        return Request(operation, "POST", ORIGIN + base, packed({"name": f"fixture-{index:02}.txt", "text": document(index).decode()}))
    item = base + "/" + binding(index).document
    if operation == "download":
        return Request(operation, "GET", ORIGIN + item)
    require(operation in ("chunks", "slice"), "route")
    return Request(operation, "GET" if operation == "chunks" else "POST", ORIGIN + item + "/chunks",
                   b"" if operation == "chunks" else packed({"content": document(index).decode()}))


@dataclass(frozen=True)
class Reply:
    http: int = 200
    sdk: int = 0
    dataset: str = TARGET
    model: str = Scope.model
    private: bool = True
    duplicate_name: bool = False
    legacy: tuple = ("fixture-v1", 53, 53)
    bindings: tuple = ()
    raw: bytes = b""
    rows: tuple = ()
    raw_result_count: int = 0
    filtered_count: int = 0
    embedded: bool = False


class FixtureReceiver:
    def __init__(self):
        self.calls = []
        self.overrides = []

    def reply(self, sent, index, seconds_left, clock):
        self.calls.append((sent.op, index, len(sent.body)))
        result, delay = self.overrides.pop(0) if self.overrides else (None, 0)
        if delay >= seconds_left:
            clock.advance(seconds_left)
            return Reply(http=408)
        clock.advance(delay)
        if result is not None:
            return result
        result = Reply()
        if sent.op == "download":
            return replace(result, raw=document(index))
        if sent.op == "chunks":
            return replace(result, bindings=(binding(index),), embedded=True)
        if sent.op == "retrieve" and index % 2 == 0:
            return replace(result, rows=(binding(SAMPLES[index // 2]),), raw_result_count=1)
        return result


class FixtureBoundary:
    def __init__(self, file, scope, approval_sha, sources, clock, receiver, *, resume=False):
        self.file = Path(file).resolve()
        require(self.file.is_relative_to(ROOT) and self.file.suffix == ".sqlite", "fixture_file")
        require(self.file.relative_to(ROOT).as_posix() == scope.ledger, "ledger_location")
        require(type(clock) is Clock and type(receiver) is FixtureReceiver, "fixture_only")
        self.start, self.end = instant(scope.starts), instant(scope.expires)
        require(timedelta(0) < self.end - self.start <= timedelta(minutes=30), "utc_window")
        budget_fields = ("starts", "expires", "logical", "physical", "write_bytes", "embeddings", "cost_units")
        normal = Scope()
        require(replace(scope, ledger="", **{key: getattr(normal, key) for key in budget_fields}) == normal, "fixture_scope")
        for key in budget_fields[2:]:
            val = getattr(scope, key)
            require(type(val) is int and 0 < val <= getattr(normal, key), "budget_scope")
        self.digest = sha(packed(asdict(scope)))
        require(self.digest == approval_sha, "approval_digest")
        self.scope, self.sources, self.clock, self.receiver = scope, sources, clock, receiver
        self._preflight()
        require(self.file.exists() if resume else not self.file.exists(), "ledger_missing_or_already_exists")
        if not resume:
            with self.file.open("xb"):
                pass
        with closing(sqlite3.connect(self.file.as_uri() + "?mode=rw", uri=True)) as db, db:
            if not resume:
                db.execute("CREATE TABLE scope (digest TEXT PRIMARY KEY)")
                db.execute("CREATE TABLE attempts (logical TEXT, number INTEGER, op TEXT, request TEXT, size INTEGER, embedding INTEGER, sampled TEXT, outcome TEXT, PRIMARY KEY (logical, number))")
                db.execute("INSERT INTO scope VALUES (?)", (self.digest,))
            require(db.execute("SELECT digest FROM scope").fetchall() == [(self.digest,)], "ledger_scope")

    def _open_ledger(self, timeout=5):
        return sqlite3.connect(self.file.as_uri() + "?mode=rw", uri=True, timeout=timeout)

    def _now(self):
        now = self.clock.now
        require(now.utcoffset() == timedelta(0) and self.start <= now < self.end, "deadline")
        return now

    def _preflight(self):
        self._now()
        observed = tuple(sorted((name, sha(data)) for name, data in self.sources.items() if type(data) is bytes))
        require(len(self.sources) == 63 and observed == self.scope.source_pins, "source_pins")
        self.clock.advance(self.clock.fingerprint_delay)
        return self._now()  # Exclusive end with a fresh sample after the full hash loop.

    def _reserve(self, sent, number, logical):
        mutation = sent.op in MUTATION
        embedding = int(sent.op in ("slice", "retrieve"))
        size = len(sent.body) if mutation else 0
        fingerprint = sha(packed([sent.method, sent.url, sha(sent.body)]))
        with closing(self._open_ledger(timeout=0)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = self._preflight()
            prior = db.execute("SELECT number,request,outcome FROM attempts WHERE logical=? ORDER BY number", (logical,)).fetchall()
            require(not prior if number == 1 else prior == [(1, fingerprint, "retryable")], "logical_reuse")
            count, logical_count, byte_count, embed_count, last = db.execute(
                "SELECT COUNT(*), COUNT(DISTINCT logical), COALESCE(SUM(size),0), COALESCE(SUM(embedding),0), MAX(sampled) FROM attempts"
            ).fetchone()
            require(last is None or instant(last) <= now, "clock_rewind")
            require(count < self.scope.physical and logical_count + int(number == 1) <= self.scope.logical, "call_ceiling")
            require(byte_count + size <= self.scope.write_bytes, "body_ceiling")
            require(embed_count + embedding <= min(self.scope.embeddings, self.scope.cost_units), "embedding_ceiling")
            if sent.op in ATTEMPTS:
                n = db.execute("SELECT COUNT(*) FROM attempts WHERE op=?", (sent.op,)).fetchone()[0]
                require(n < ATTEMPTS[sent.op], "operation_ceiling")
                require(not db.execute("SELECT 1 FROM attempts WHERE op=? AND request=?", (sent.op, fingerprint)).fetchone(),
                        "duplicate_attempt")
            if sent.op != "old":
                prerequisite = {"create": "old", "inspect": "create"}.get(sent.op, "inspect")
                ready = db.execute("SELECT 1 FROM attempts WHERE op=? AND outcome='verified'", (prerequisite,)).fetchone()
                require(ready is not None, "dataset_preflight")
            if mutation:
                require(not db.execute("SELECT 1 FROM attempts WHERE op IN ('create','upload','slice') AND outcome NOT IN ('verified','success')").fetchone(),
                        "unresolved_mutation")
            db.execute("INSERT INTO attempts VALUES (?,?,?,?,?,?,?,?)",
                       (logical, number, sent.op, fingerprint, size, embedding, now.isoformat(timespec="microseconds"), "reserved"))

    def _finish(self, logical, number, outcome):
        with closing(self._open_ledger()) as db, db:
            db.execute("UPDATE attempts SET outcome=? WHERE logical=? AND number=? AND outcome='reserved'", (outcome, logical, number))

    def send(self, sent, logical, index=0, retry_get=False):
        require(type(sent) is Request and sent == request(sent.op, index), "route_or_prepared_body")
        require(isinstance(logical, str) and logical.startswith("fixture-"), "logical_id")
        for number in range(1, 3 if retry_get and sent.op in READ else 2):
            self._reserve(sent, number, logical)
            remaining = min(5, (self.end - self._now()).total_seconds())
            reply = self.receiver.reply(sent, index, remaining, self.clock)
            if 300 <= reply.http < 400:
                self._finish(logical, number, "redirect")
                raise Refused("redirect")
            if reply.http in (408, 503) and sent.op in READ and retry_get and number == 1:
                self._finish(logical, number, "retryable")
                continue
            # A late response never proves successful delivery. An unresolved write remains charged.
            self._now()
            require(reply.http == 200 and reply.sdk == 0, "http_or_sdk")
            require(reply.dataset == self.scope.dataset_id and reply.model == self.scope.model, "receiving_identity")
            if sent.op == "old":
                require(reply.legacy == ("fixture-v1", 53, 53) and not reply.duplicate_name, "old_or_target_collision")
            if sent.op == "inspect":
                require(reply.private is True, "dataset_privacy")
            if sent.op == "download":
                require(sha(reply.raw) == binding(index).digest, "download_identity")
            if sent.op == "chunks":
                require(reply.embedded and reply.bindings == (binding(index),), "slice_identity_or_lifecycle")
            if sent.op == "retrieve":
                expected = () if index % 2 else (binding(SAMPLES[index // 2]),)
                require(reply.rows == expected and reply.raw_result_count == len(expected) and reply.filtered_count == 0, "query_evidence")
            self._finish(logical, number, "verified" if sent.op in ("old", "inspect", "create") else "success")
            return reply
        raise Refused("retry_exhausted")

    def metrics(self):
        with closing(self._open_ledger()) as db:
            rows = db.execute("SELECT logical,number,op,size,embedding,outcome FROM attempts").fetchall()
        operations = Counter(row[2] for row in rows)
        return {"logical": len({row[0] for row in rows}), "physical": len(rows), "created_body_bytes": sum(row[3] for row in rows),
                "embeddings": sum(row[4] for row in rows), "get": sum(operations[name] for name in READ),
                "mutation": sum(operations[name] for name in MUTATION), "operations": dict(operations),
                "outcomes": dict(Counter(row[5] for row in rows))}


def verify_binding_receipts(initial, committed, resumed, downloads):
    """Exact 93 immutable synthetic identities and raw hash receipts, with no recovery by substitution."""
    require(initial == committed == resumed == EXPECTED_BINDINGS, "immutable_binding_set")
    require(len({row.document for row in committed}) == len({row.chunk for row in committed}) == 93, "binding_uniqueness")
    require(downloads == {row.document: row.digest for row in committed}, "download_coverage")
