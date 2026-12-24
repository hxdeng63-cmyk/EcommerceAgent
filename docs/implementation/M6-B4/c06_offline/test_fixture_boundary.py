"""Replay with standalone Python and no C05 repository imports or network."""

import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import patch

import fixture_boundary as b


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=b.ROOT, prefix="fixture-")
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "ledger.sqlite"
        self.scope = b.Scope(ledger=self.path.relative_to(b.ROOT).as_posix())
        self.clock = b.Clock()
        self.receiver = b.FixtureReceiver()
        self.sources = b.fixture_sources()
        self.seq = 0

    def boundary(self, digest=None, *, resume=None):
        return b.FixtureBoundary(self.path, self.scope, digest or b.sha(b.packed(asdict(self.scope))),
                                 self.sources, self.clock, self.receiver, resume=self.path.exists() if resume is None else resume)

    def send(self, operation, index=0, retry=False, req=None):
        self.seq += 1
        return self.runner.send(req or b.request(operation, index), f"fixture-{self.seq}", index, retry_get=retry)

    def establish(self):
        self.runner = self.boundary()
        for op in ("old", "create", "inspect"):
            self.send(op)

    def denied(self, code, fn):
        with self.assertRaisesRegex(b.Refused, f"^{code}$"):
            fn()

    def test_modeled_953_call_candidate_and_restart(self):
        self.establish()
        self.send("old")
        self.send("old")
        self.send("old")
        self.send("list")
        first, committed, resumed, downloads = [], [], [], {}
        for index in range(93):
            self.send("list")
            self.send("list")
            self.send("upload", index)
            self.send("list")
            self.send("chunks", index)
            self.send("slice", index)
            first.extend(self.send("chunks", index).bindings)
        self.send("list")
        for index in range(93):
            committed.extend(self.send("chunks", index).bindings)
        self.send("old")
        for index in range(93):
            received = self.send("download", index)
            downloads[b.binding(index).document] = b.sha(received.raw)
        original = self.runner.metrics()
        self.assertEqual(original["physical"], 846)  # includes the initial old baseline
        independent_process = subprocess.check_output([sys.executable, "-B", str(Path(__file__)), "--inspect-ledger", self.scope.ledger])
        self.assertEqual(original, json.loads(independent_process))
        self.runner = self.boundary()  # new boundary and connection, persisted reserves
        self.assertEqual(original, self.runner.metrics())
        self.send("old")
        self.send("list")
        for index in range(93):
            resumed.extend(self.send("chunks", index).bindings)
        self.send("old")
        self.assertEqual(self.runner.metrics()["physical"] - original["physical"], 96)
        b.verify_binding_receipts(tuple(first), tuple(committed), tuple(resumed), downloads)
        for question in range(10):
            self.send("retrieve", question)
        self.send("old")  # independent final v1 53/53 baseline
        actual = self.runner.metrics()
        self.assertEqual((actual["logical"], actual["physical"], actual["get"], actual["mutation"], actual["embeddings"]),
                         (953, 953, 756, 187, 103))
        known_body_bytes = sum(size for op, _, size in self.receiver.calls if op in b.MUTATION)
        self.assertEqual(actual["created_body_bytes"], known_body_bytes)
        self.assertEqual(len(self.receiver.calls), actual["physical"])
        print(json.dumps(actual, sort_keys=True), flush=True)

    def test_preflight_source_scope_and_authority(self):
        self.denied("approval_digest", lambda: self.boundary("0" * 64))
        self.assertFalse(self.path.exists())
        for key, value in (("principal", "outside"), ("origin", "https://different.invalid"), ("provider", "external"),
                           ("deployment", "production"), ("authority", "unknown"), ("grant", "unsigned"),
                           ("bundle_sha", "b" * 64), ("model", "unbudgeted"), ("run", "other"), ("admitted_fixture", False),
                           ("dataset_name", "other"), ("dataset_id", "other"), ("source_pins", self.scope.source_pins[:-1])):
            with self.subTest(key=key), patch.object(self, "scope", replace(self.scope, **{key: value})):
                self.denied("fixture_scope", self.boundary)
        for value in ("2030-01-01T00:30:00", None, "2030-01-01T00:29:00+01:00"):
            with patch.object(self, "scope", replace(self.scope, expires=value)):
                self.denied("utc_window", self.boundary)
        source = b.FINGERPRINT[-1]
        self.sources.pop(source)
        self.denied("source_pins", self.boundary)
        self.sources = b.fixture_sources()
        self.runner = self.boundary()
        self.sources[source] = b"different bytes"
        self.denied("source_pins", lambda: self.send("old"))
        self.assertEqual(self.receiver.calls, [])

    def test_exact_receiver_privacy_collision_and_redirect(self):
        self.runner = self.boundary()
        self.receiver.overrides.append((b.Reply(duplicate_name=True), 0))
        self.denied("old_or_target_collision", lambda: self.send("old"))
        self.denied("dataset_preflight", lambda: self.send("create"))
        self.send("old")
        self.send("create")
        self.receiver.overrides.append((b.Reply(model="unexpected"), 0))
        self.denied("receiving_identity", lambda: self.send("inspect"))
        self.receiver.overrides.append((b.Reply(private=False), 0))
        self.denied("dataset_privacy", lambda: self.send("inspect"))
        self.denied("dataset_preflight", lambda: self.send("upload"))
        self.send("inspect")
        pristine = b.request("upload")
        for req in (replace(pristine, url=pristine.url.replace(":443/", ":444/")),
                    replace(pristine, url=pristine.url + "?mode=unscoped"),
                    replace(pristine, url=pristine.url.replace(b.TARGET, "foreign")),
                    replace(pristine, body=b"wrong"), replace(pristine, method="DELETE")):
            self.denied("route_or_prepared_body", lambda: self.send("upload", req=req))
        self.receiver.overrides.append((b.Reply(http=307), 0))
        n = len(self.receiver.calls)
        self.denied("redirect", lambda: self.send("old", retry=True))
        self.assertEqual(len(self.receiver.calls), n + 1)

    def test_deadline_in_hash_after_get_during_download_and_reader(self):
        self.establish()
        end = b.instant(self.scope.expires)
        self.clock.now = end - b.timedelta(seconds=3)
        self.clock.fingerprint_delay = 3
        n = len(self.receiver.calls)
        self.denied("deadline", lambda: self.send("upload"))
        self.assertEqual(len(self.receiver.calls), n)
        self.denied("deadline", lambda: self.send("old"))
        self.clock.fingerprint_delay = 0
        self.clock.now = end - b.timedelta(seconds=2)
        self.receiver.overrides.append((None, 1))
        self.send("list")
        self.clock.advance(1)
        self.denied("deadline", lambda: self.send("upload"))
        self.clock.now = end - b.timedelta(seconds=1)
        self.receiver.overrides.append((None, 1))
        self.denied("deadline", lambda: self.send("download", retry=True))
        self.denied("deadline", lambda: self.send("retrieve"))
        self.assertEqual(self.runner.metrics()["operations"].get("upload", 0), 0)

    def test_get_retry_rechecks_source_and_counts_actual_attempt(self):
        self.runner = self.boundary()
        self.receiver.overrides.append((b.Reply(http=503), 0))
        self.send("old", retry=True)
        stats = self.runner.metrics()
        self.assertEqual((stats["logical"], stats["physical"]), (1, 2))
        self.receiver.overrides.append((b.Reply(http=503), 0))
        reply = self.receiver.reply

        def change(*args):
            result = reply(*args)
            self.sources[b.FINGERPRINT[0]] = b"changed between GET attempts"
            return result

        with patch.object(self.receiver, "reply", change):
            self.denied("source_pins", lambda: self.send("old", retry=True))
        self.assertEqual(self.runner.metrics()["physical"], 3)

    def test_restart_preserves_uncertain_reserve_and_rejects_scope_swap(self):
        self.establish()

        def interrupted(*args):
            raise RuntimeError("fixture lost response after dispatch")

        with patch.object(self.receiver, "reply", interrupted), self.assertRaises(RuntimeError):
            self.send("upload")
        before = self.runner.metrics()
        self.runner = self.boundary()
        self.assertEqual(before, self.runner.metrics())
        self.assertEqual(before["operations"]["upload"], 1)
        self.assertEqual(before["outcomes"]["reserved"], 1)
        self.denied("duplicate_attempt", lambda: self.send("upload"))
        self.denied("unresolved_mutation", lambda: self.send("upload", 1))
        with patch.object(self, "scope", replace(self.scope, write_bytes=2000)):
            self.denied("ledger_scope", self.boundary)

    def test_caps_apply_across_reopen_and_fresh_logical_names(self):
        self.scope = replace(self.scope, logical=4, physical=4)
        self.establish()
        self.send("old")
        self.runner = self.boundary()
        self.denied("call_ceiling", lambda: self.send("old"))
        self.denied("ledger_missing_or_already_exists", lambda: self.boundary(resume=False))
        with patch.object(self, "path", self.path.with_name("copy.sqlite")):
            self.denied("ledger_location", lambda: self.boundary(resume=True))

    def test_physical_cap_counts_retry_separately_and_exact_create_ceiling(self):
        self.scope = replace(self.scope, logical=7, physical=5)
        self.establish()
        self.denied("operation_ceiling", lambda: self.send("create"))
        self.receiver.overrides.append((b.Reply(http=503), 0))
        self.send("old", retry=True)
        self.runner = self.boundary()
        self.assertEqual((self.runner.metrics()["logical"], self.runner.metrics()["physical"]), (4, 5))
        self.denied("call_ceiling", lambda: self.send("old"))

    def test_prepared_body_and_operation_caps(self):
        self.scope = replace(self.scope, write_bytes=len(b.request("create").body))
        self.establish()
        self.runner = self.boundary()
        self.denied("body_ceiling", lambda: self.send("upload"))

    def test_embedding_and_cost_caps_and_empty_query_evidence(self):
        self.scope = replace(self.scope, cost_units=1)
        self.establish()
        self.receiver.overrides.append((b.Reply(raw_result_count=1, filtered_count=1), 0))
        self.denied("query_evidence", lambda: self.send("retrieve", 1))
        self.runner = self.boundary()
        self.denied("embedding_ceiling", lambda: self.send("retrieve", 2))

    def test_bindings_refuse_id_substitution_and_download_gaps(self):
        ids = b.EXPECTED_BINDINGS
        downloads = {row.document: row.digest for row in ids}
        b.verify_binding_receipts(ids, ids, ids, downloads)
        diff = (replace(ids[0], chunk=ids[1].chunk), *ids[1:])
        self.denied("immutable_binding_set", lambda: b.verify_binding_receipts(ids, ids, diff, downloads))
        downloads.pop(ids[0].document)
        self.denied("download_coverage", lambda: b.verify_binding_receipts(ids, ids, ids, downloads))


if __name__ == "__main__":
    def deny_socket(event, _values):
        if event.startswith("socket."):
            raise AssertionError("offline fixture attempted networking")

    sys.addaudithook(deny_socket)
    if len(sys.argv) == 3 and sys.argv[1] == "--inspect-ledger":
        scope = b.Scope(ledger=sys.argv[2])
        db = b.FixtureBoundary(b.ROOT / scope.ledger, scope, b.sha(b.packed(asdict(scope))),
                               b.fixture_sources(), b.Clock(), b.FixtureReceiver(), resume=True)
        print(json.dumps(db.metrics()))
        sys.exit(0)
    unittest.main(verbosity=2)
