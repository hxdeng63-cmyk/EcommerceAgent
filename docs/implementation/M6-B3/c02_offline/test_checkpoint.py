from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

from checkpoint import Denied, FixtureAttempt, FixturePins, IDENTITY_DIGESTS, digest, encode, strict


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.temp).resolve()
        (self.root / "journal").mkdir()
        self.wall = datetime(2026, 12, 20, tzinfo=timezone.utc)
        self.tick = 0
        self.start = self.wall
        self.deadline = self.wall + timedelta(seconds=30)
        self.decision = "a" * 64
        self.origin = "fixture-origin"
        seal = encode({"type": "m6-c02-offline-store@1", "origin": self.origin, "nonce": "7" * 64})
        (self.root / "seal.json").write_bytes(seal)
        self.identity = {field: digest(field.encode()) for field in IDENTITY_DIGESTS}
        self.identity.update(store=digest(seal), dataset="fixture-dataset")
        self.records = {}
        self.proof = {}
        self.scope = self.make_scope()
        self.cp = self.make_checkpoint(self.scope)
        self.pin = None
        self.trace = []

    def make_scope(self, number=1, prior=None):
        data = encode({
            "type": "m6-c02-offline-attempt@1", "decision_sha256": self.decision,
            "identity": self.identity, "prior_scope_sha256": prior,
            "attempt": {
                "origin": self.origin, "run": f"fixture-run-{number}", "number": number,
                "window": "w000", "offset": 0, "keys": ["key-1", "key-2"],
                "origins": {"key-1": "6" * 64, "key-2": "8" * 64},
                "actions": ["upload", "parse", "load_index_map"],
                "started": self.start.isoformat(), "deadline": self.deadline.isoformat(),
                "expires": (self.deadline + timedelta(seconds=30)).isoformat(),
            },
        })
        self.records[digest(data)] = data
        return data

    def make_checkpoint(self, scope, outcome=None, *, source="independent_fixture_readback"):
        entries = sorted((self.root / "journal").iterdir())
        hashes = [digest(path.read_bytes()) for path in entries]
        observations = {}
        if outcome is not None:
            for sha, path in zip(hashes, entries, strict=True):
                if strict(path.read_bytes())["kind"] != "intent":
                    continue
                witness = {
                    "type": "m6-c02-offline-observation@1", "identity": self.identity,
                    "event_sha256": sha, "state": outcome, "observed_after_dispatch": True,
                }
                if outcome == "recoverable_fail":
                    event = strict(path.read_bytes())
                    witness.update(documents=event["documents"], remote_run="FAIL", observed_at=self.wall.isoformat())
                data = encode(witness)
                self.proof[digest(data)] = data
                observations[sha] = {"source": source, "evidence_sha256": digest(data), "state": outcome}
        return encode({
            "type": "m6-c02-offline-checkpoint@1", "identity": self.identity, "origin": self.origin,
            "sequence": len(hashes), "scope_sha256": digest(scope), "events": hashes,
            "observations": observations, "observed_at": self.wall.isoformat(),
        })

    def enter(self, cp=None, *, scope=None, retain_pin=False, identity=None, store=None):
        cp = self.cp if cp is None else cp
        scope = self.scope if scope is None else scope
        if not retain_pin:
            self.pin = FixturePins(digest(scope), digest(cp), strict(cp)["sequence"], self.root, self.decision)
        return FixtureAttempt.open(
            scope=scope, prior_scopes=self.records, checkpoint=cp, evidence=self.proof,
            current_identity=identity or self.identity, store=store or self.root,
            trust=lambda: self.pin, clock=lambda: self.wall, ticker=lambda: self.tick,
        )

    def send(self, req):
        self.trace.append(req)
        return b"fixture transport response"

    def lost(self, req):
        self.trace.append(req)
        raise TimeoutError

    def test_no_dispatch_with_absent_pin_or_bad_source(self):
        with self.assertRaisesRegex(Denied, "fixture_pins_unavailable"), self.enter(retain_pin=True):
            self.fail()
        with self.assertRaisesRegex(Denied, "current_identity_mismatch"), self.enter(identity={**self.identity, "sources": "f" * 64}):
            self.fail()
        self.assertEqual(self.trace, [])

    def test_external_census_refuses_local_suffix_and_rehash(self):
        with self.enter() as a:
            a.dispatch("upload", ["key-1"], self.send)
        with self.assertRaisesRegex(Denied, "checkpoint_sequence"), self.enter():
            self.fail()
        genuine = self.make_checkpoint(self.scope, "applied")
        self.enter(genuine)
        fake = {**strict(genuine), "events": list(reversed(strict(genuine)["events"]))}
        with self.assertRaisesRegex(Denied, "checkpoint_pin_mismatch"), self.enter(encode(fake), retain_pin=True):
            self.fail()
        with self.assertRaisesRegex(Denied, "checkpoint_prefix"), self.enter(encode(fake)):
            self.fail()
        self.assertEqual(len(self.trace), 1)

    def test_deadline_survives_restart_and_wall_freeze(self):
        with self.enter() as a:
            a.dispatch("upload", ["key-1"], self.send)
        self.wall += timedelta(seconds=29)
        self.tick = 2000
        with self.enter(self.make_checkpoint(self.scope, "applied")) as a:
            self.tick += 1
            with self.assertRaisesRegex(Denied, "deadline_expired"):
                a.dispatch("upload", ["key-2"], self.send)
        self.wall = self.deadline
        with self.assertRaisesRegex(Denied, "deadline_expired"), self.enter(self.make_checkpoint(self.scope, "applied")):
            self.fail()
        self.assertEqual(len(self.trace), 1)

    def test_lost_response_requires_independent_terminal_witness(self):
        with self.enter() as a:
            with self.assertRaises(TimeoutError):
                a.dispatch("upload", ["key-1"], self.lost)
            with self.assertRaisesRegex(Denied, "unresolved_outcome"):
                a.dispatch("parse", ["key-2"], self.send)
        with self.assertRaisesRegex(Denied, "unresolved_outcome"), self.enter(self.make_checkpoint(self.scope)):
            self.fail()
        with self.assertRaisesRegex(Denied, "unqualified_outcome"), self.enter(self.make_checkpoint(self.scope, "applied", source="local")):
            self.fail()
        cp = self.make_checkpoint(self.scope, "applied")
        with self.enter(cp) as a:
            with self.assertRaisesRegex(Denied, "fresh_attempt_required"):
                a.dispatch("upload", ["key-2"], self.send)
        second = self.make_scope(2, digest(self.scope))
        with self.enter(cp, scope=second) as a:
            with self.assertRaisesRegex(Denied, "operation_already_consumed"):
                a.dispatch("upload", ["key-1"], self.send)
            a.dispatch("upload", ["key-2"], self.send)
        self.assertEqual(len(self.trace), 2)

    def test_proved_absent_only_fresh_exact_attempt(self):
        with self.enter() as a:
            with self.assertRaises(TimeoutError):
                a.dispatch("upload", ["key-1"], self.lost)
        cp = self.make_checkpoint(self.scope, "proved_absent")
        with self.enter(cp) as a:
            with self.assertRaisesRegex(Denied, "fresh_attempt_required"):
                a.dispatch("upload", ["key-1"], self.send)
        second = self.make_scope(2, digest(self.scope))
        wrong = strict(second)
        wrong["attempt"]["offset"] += 1
        with self.assertRaisesRegex(Denied, "attempt_slice_changed"), self.enter(cp, scope=encode(wrong)):
            self.fail()
        third = self.make_scope(3, digest(self.scope))
        with self.assertRaisesRegex(Denied, "attempt_sequence"), self.enter(cp, scope=third):
            self.fail()
        with self.enter(cp, scope=second) as a:
            a.dispatch("upload", ["key-1"], self.send)
        self.assertEqual(len(self.trace), 2)

    def recoverable_status(self, key, document):
        return {"dataset": self.identity["dataset"], "key": key, "document": document, "run": "FAIL", "recoverable": True}

    def test_reparse_ceiling_survives_response_loss_and_third_grant(self):
        docs = {"key-1": "doc-1"}
        with self.enter() as a:
            a.dispatch("parse", ["key-1"], self.send, documents=docs)
        cp = self.make_checkpoint(self.scope, "recoverable_fail")
        second = self.make_scope(2, digest(self.scope))
        with self.enter(cp, scope=second) as a:
            with self.assertRaises(TimeoutError):
                a.dispatch("parse", ["key-1"], self.lost, documents=docs, read_parse_status=self.recoverable_status)
        third = self.make_scope(3, digest(second))
        with self.enter(self.make_checkpoint(second, "recoverable_fail"), scope=third) as a:
            with self.assertRaisesRegex(Denied, "reparse_limit"):
                a.dispatch("parse", ["key-1"], self.send, documents=docs, read_parse_status=self.recoverable_status)
        self.assertEqual(len(self.trace), 2)

    def test_reparse_refuses_absence_and_same_doc_current_cancellation(self):
        docs = {"key-1": "doc-1"}
        with self.enter() as a:
            a.dispatch("parse", ["key-1"], self.send, documents=docs)
        second = self.make_scope(2, digest(self.scope))
        with self.enter(self.make_checkpoint(self.scope, "proved_absent"), scope=second) as a:
            with self.assertRaisesRegex(Denied, "reparse_requires_confirmed_failure"):
                a.dispatch("parse", ["key-1"], self.send, documents=docs)
        cp = self.make_checkpoint(self.scope, "recoverable_fail")
        with self.enter(cp, scope=second) as a:
            with self.assertRaisesRegex(Denied, "reparse_document_mismatch"):
                a.dispatch("parse", ["key-1"], self.send, documents={"key-1": "doc-foreign"}, read_parse_status=self.recoverable_status)
            with self.assertRaisesRegex(Denied, "reparse_failure_unconfirmed"):
                def cancelled(key, document):
                    return {**self.recoverable_status(key, document), "run": "CANCEL"}
                a.dispatch("parse", ["key-1"], self.send, documents=docs, read_parse_status=cancelled)
        self.assertEqual(len(self.trace), 1)

    def test_duplicate_intent_and_current_identity_rollover_refuse(self):
        current = self.identity.copy()
        with self.enter(identity=lambda: dict(current)) as a:
            with self.assertRaisesRegex(Denied, "current_identity_mismatch"):
                a.dispatch("upload", ["key-1"], self.send, prepare=lambda: current.update(target="f"*64))
        (intent,) = (self.root / "journal").iterdir()
        raw = intent.read_bytes()
        duplicate = intent.with_name(f"00000001-{digest(raw)}.json")
        duplicate.write_bytes(raw)
        with self.assertRaisesRegex(Denied, "duplicate_journal_event"), self.enter(self.make_checkpoint(self.scope, "applied")):
            self.fail()
        self.assertEqual(duplicate.read_bytes(), raw)
        self.assertEqual(self.trace, [])

    def test_revoked_or_expired_during_connection_preparation(self):
        def revoke():
            self.pin = None
        with self.enter() as a:
            with self.assertRaisesRegex(Denied, "trust_changed"):
                a.dispatch("load_index_map", ["key-1"], self.send, prepare=revoke)
        self.assertEqual(len(list((self.root / "journal").iterdir())), 1)
        cp = self.make_checkpoint(self.scope, "proved_absent")
        scope = self.make_scope(2, digest(self.scope))
        def expire():
            self.wall = self.deadline
        with self.enter(cp, scope=scope) as a:
            with self.assertRaisesRegex(Denied, "deadline_expired"):
                a.dispatch("load_index_map", ["key-1"], self.send, prepare=expire)
        self.assertEqual(len(list((self.root / "journal").iterdir())), 2)
        self.assertEqual(self.trace, [])

    def test_stale_lock_torn_tail_and_wrong_store_preserved(self):
        lock = self.root / ".writer.lock"
        lock.write_bytes(b"stale owner")
        with self.assertRaisesRegex(Denied, "store_locked"), self.enter():
            self.fail()
        self.assertEqual(lock.read_bytes(), b"stale owner")
        lock.unlink()
        torn = self.root / "journal" / f"00000000-{'0' * 64}.json"
        torn.write_bytes(b"{")
        with self.assertRaisesRegex(Denied, "journal_digest"), self.enter():
            self.fail()
        self.assertEqual(torn.read_bytes(), b"{")
        with self.assertRaisesRegex(Denied, "store_identity"), self.enter(store=self.root.parent):
            self.fail()

    def test_worker_lock_and_closed_handle_refuse(self):
        with self.enter() as a:
            with self.assertRaisesRegex(Denied, "store_locked"), self.enter():
                self.fail()
            a.dispatch("upload", ["key-1"], self.send)
        with self.assertRaisesRegex(Denied, "lease_closed"):
            a.dispatch("upload", ["key-2"], self.send)
        self.assertEqual(len(self.trace), 1)

    def test_cancelled_checkpoint_stops_other_writes(self):
        with self.enter() as a:
            with self.assertRaises(TimeoutError):
                a.dispatch("parse", ["key-1"], self.lost)
        cp = self.make_checkpoint(self.scope, "cancelled")
        with self.enter(cp, scope=self.make_scope(2, digest(self.scope))) as a:
            with self.assertRaisesRegex(Denied, "cancelled_outcome"):
                a.dispatch("upload", ["key-2"], self.send)
        self.assertEqual(len(self.trace), 1)



    def test_intent_change_between_preparation_and_dispatch_refuses(self):
        def replace_intent():
            (intent,) = (self.root / "journal").iterdir()
            intent.write_bytes(b"altered synthetic intent")
        with self.enter() as a:
            with self.assertRaisesRegex(Denied, "intent_changed"):
                a.dispatch("load_index_map", ["key-1"], self.send, prepare=replace_intent)
        self.assertEqual(self.trace, [])

    def test_expiry_after_reopen_with_backward_wall_clock_refuses(self):
        with self.enter() as a:
            a.dispatch("upload", ["key-1"], self.send)
        self.wall += timedelta(seconds=30)
        cp = self.make_checkpoint(self.scope, "applied")
        self.wall -= timedelta(seconds=1)
        with self.assertRaisesRegex(Denied, "clock_rollback"), self.enter(cp):
            self.fail()
        self.assertEqual(len(self.trace), 1)

    def test_wrong_evidence_bytes_and_foreign_chain_fail_before_dispatch(self):
        with self.enter() as a:
            with self.assertRaises(TimeoutError):
                a.dispatch("upload", ["key-1"], self.lost)
        cp = self.make_checkpoint(self.scope, "proved_absent")
        second = self.make_scope(2, digest(self.scope))
        saved = self.proof.copy()
        self.proof.clear()
        with self.assertRaisesRegex(Denied, "reconciliation_evidence_pin"), self.enter(cp, scope=second):
            self.fail()
        self.proof.update(saved)
        wrong = strict(second)
        wrong["attempt"]["origin"] = "foreign"
        with self.assertRaisesRegex(Denied, "store_seal"), self.enter(cp, scope=encode(wrong)):
            self.fail()
        self.assertEqual(len(self.trace), 1)


    def test_fresh_process_reopens_sealed_checkpoint_without_rewriting(self):
        with self.enter() as attempt:
            attempt.dispatch("upload", ["key-1"], self.send)
        cp = self.make_checkpoint(self.scope, "applied")
        bundle_path = self.root / "fixture-bundle.json"
        bundle_path.write_bytes(encode({
            "scope": strict(self.scope), "checkpoint": strict(cp), "identity": self.identity,
            "evidence": {key: strict(value) for key, value in self.proof.items()},
            "scope_sha256": digest(self.scope), "checkpoint_sha256": digest(cp), "decision": self.decision,
            "clock": self.wall.isoformat(),
        }))
        before = {item.name: item.read_bytes() for item in (self.root / "journal").iterdir()}
        child = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--fresh-process", str(bundle_path)],
            capture_output=True, text=True, timeout=20, check=False,
        )
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(child.stdout.strip(), "operation_already_consumed")
        self.assertEqual(before, {item.name: item.read_bytes() for item in (self.root / "journal").iterdir()})


def fresh_process(path):
    root = path.resolve().parent
    data = strict(path.read_bytes())
    scope, cp = encode(data["scope"]), encode(data["checkpoint"])
    pin = FixturePins(data["scope_sha256"], data["checkpoint_sha256"], 2, root, data["decision"])
    moment = datetime.fromisoformat(data["clock"])

    def must_not_dispatch(_):
        raise AssertionError("duplicate dispatch")

    with FixtureAttempt.open(scope=scope, prior_scopes={}, checkpoint=cp,
                             evidence={key: encode(value) for key, value in data["evidence"].items()},
                             current_identity=data["identity"], store=root, trust=lambda: pin,
                             clock=lambda: moment) as attempt:
        try:
            attempt.dispatch("upload", ["key-1"], must_not_dispatch)
        except Denied as error:
            print(str(error))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--fresh-process":
        fresh_process(Path(sys.argv[2]))
    else:
        unittest.main(verbosity=2)
