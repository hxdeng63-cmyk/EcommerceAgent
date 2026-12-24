from collections import Counter
from datetime import datetime, timedelta, timezone
import unittest

from checkpoint import Denied, encode, strict
from full_proof import BATCH_MAX, N_ACCEPTED, ProofPins, ReleaseFixturePin, compare_release, obj_sha, sha, verify_complete


class CorpusFixture:
    def __init__(self):
        self.at = datetime(2026, 12, 20, tzinfo=timezone.utc)
        self.snap = "fixture-snapshot"
        self.identity = {key: sha(key.encode()) for key in ("sources", "corpus", "index", "parent", "target", "plan")}
        copy_identity = {**self.identity, "dataset": "fixture-dataset"}
        self.config = {"parser_id": "general", "chunk_token_size": 512, "metadata": False}
        entries, intents, observations, evidence = [], [], {}, {}
        for i in range(N_ACCEPTED):
            key = self.key(i)
            header, body = self.header(i), self.body(i)
            entries.append({
                "key": key, "order": f"order-{i}", "name": f"m6r_{key}.txt",
                "body_sha256": sha(body.encode()), "header_sha256": sha(header.encode()),
                "content_sha256": sha((header + "\n" + body).encode()),
            })
        for start in range(0, N_ACCEPTED, BATCH_MAX):
            intended_entries = entries[start:start + BATCH_MAX]
            event = encode({
                "kind": "intent", "run": "proof-run", "attempt": 1, "action": "load_index_map",
                "keys": [item["key"] for item in intended_entries], "scope_sha256": "c" * 64,
                "content": {item["key"]: item["content_sha256"] for item in intended_entries},
                "recorded_at": self.at.isoformat(),
            })
            intents.append(event)
            event_sha = sha(event)
            raw = encode({
                "type": "m6-c02-offline-observation@1", "identity": copy_identity, "event_sha256": event_sha,
                "state": "applied", "observed_after_dispatch": True,
            })
            evidence[sha(raw)] = raw
            observations[event_sha] = {"source": "independent_fixture_readback", "state": "applied", "evidence_sha256": sha(raw)}
        self.journal = intents
        self.evidence = evidence
        self.checkpoint = encode({
            "type": "m6-c02-offline-checkpoint@1", "sequence": len(intents),
            "identity": copy_identity, "origin": "proof-origin",
            "scope_sha256": "c" * 64, "events": [sha(raw) for raw in intents],
            "observations": observations, "observed_at": self.at.isoformat(),
        })
        self.plan = encode({
            "type": "m6-c02-offline-full-proof-plan@1",
            "identity": self.identity, "checkpoint_sha256": sha(self.checkpoint), "unresolved": [],
            "dataset": {"id": "fixture-dataset", "name": "fixture-review-data", "embedding": "fixture-model",
                        "config_sha256": obj_sha(self.config)},
            "entries": entries,
        })
        self.pin = ProofPins(sha(self.plan), sha(self.checkpoint), self.snap, timedelta(minutes=5))
        self.calls = Counter()
        self.sizes = []
        self.pages = []
        self.fault = lambda name, args, data: data
        self.release_pin = None

    @staticmethod
    def key(i):
        return f"key-{i:05d}"

    @staticmethod
    def header(i):
        return f"key-{i:05d}|order-{i}"

    @staticmethod
    def body(i):
        return f"synthetic review body {i}"

    def read(self, name, *args):
        self.calls[name] += 1
        value = self.raw_read(name, args)
        envelope = self.fault(name, args, {"snapshot": self.snap, "value": value})
        return envelope

    def raw_read(self, name, args):
        if name == "dataset":
            return {"id": args[0], "name": "fixture-review-data", "embedding": "fixture-model", "config": self.config.copy()}
        if name in ("text_rows", "mapping_rows"):
            keys = args[0]["keys"]
            if name == "mapping_rows":
                self.sizes.append(len(keys))
            rows = []
            for key in keys:
                i = int(key.split("-")[1])
                r = {"key": key, "order": f"order-{i}", "corpus": self.identity["corpus"]}
                if name == "text_rows":
                    r.update(body=self.body(i), parent=self.identity["parent"])
                else:
                    r.update(index=self.identity["index"], dataset="fixture-dataset", document=f"doc-{i:05d}",
                             chunk=f"chunk-{i:05d}", status="indexed")
                rows.append(r)
            return rows
        if "_batch_total" in name:
            n = len(args[0]["keys"])
            return {"rows": n, "distinct": n}
        if name.endswith("_total"):
            return {"rows": N_ACCEPTED, "distinct": N_ACCEPTED}
        if name == "documents":
            dataset, page, limit = args
            self.pages.append(page)
            return [{"id": f"doc-{i:05d}", "name": f"m6r_{self.key(i)}.txt", "dataset": dataset, "run": "DONE",
                     "progress": 1.0} for i in range((page-1)*limit, min(page*limit, N_ACCEPTED))]
        if name == "chunks":
            _, document, page, limit = args
            if (page, limit) != (1, 2):
                raise AssertionError("unbounded chunk request")
            i = int(document.split("-")[1])
            return [{"id": f"chunk-{i:05d}", "document": document, "text": self.header(i) + "\n" + self.body(i)}]
        raise AssertionError(name)

    def verify(self, **changes):
        params = {"journal": self.journal, "evidence": self.evidence, "trust": lambda: self.pin,
                  "read": self.read, "now": lambda: self.at}
        return verify_complete(self.plan, self.checkpoint, **(params | changes))

    def payload(self, proof):
        return {k: proof[k] for k in ("identity", "dataset", "keys_sha256")} | {
            "version": "offline-v1", "proof_sha256": obj_sha(proof),
        }

    def compare(self, proof, payload):
        return compare_release(
            proof, payload, release_trust=lambda: self.release_pin, proof_trust=lambda: self.pin,
            plan_raw=self.plan, checkpoint_raw=self.checkpoint, journal=self.journal, evidence=self.evidence,
            read=self.read, now=lambda: self.at,
        )


class CorpusProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = CorpusFixture()

    def setUp(self):
        self.f = self.fixture
        self.f.calls.clear()
        self.f.pages.clear()
        self.f.sizes.clear()
        self.f.fault = lambda name, args, payload: payload

    def fail_at(self, target, mutation, refusal, *, occurrence=1):
        def edit(name, args, payload):
            if name == target and self.f.calls[name] == occurrence:
                return {**payload, "value": mutation(payload["value"])}
            return payload
        self.f.fault = edit
        with self.assertRaisesRegex(Denied, refusal):
            self.f.verify()

    def test_full_corpus_proves_exact_tail_chunk_inventory_and_counts(self):
        proof = self.f.verify()
        self.assertEqual(proof["status"], "verified_unpublished")
        self.assertEqual(proof["rows"], 42687)
        self.assertEqual(self.f.sizes, [2000] * 21 + [687])
        self.assertEqual(self.f.calls["chunks"], 42687)
        self.assertEqual(self.f.pages, list(range(1, 428)))
        self.assertEqual([self.f.calls[e] for e in ("text_version_total", "mapping_version_total", "documents_total")], [1, 1, 1])
        print(f"scale: batches={len(self.f.sizes)} tail={self.f.sizes[-1]} RF_pages={len(self.f.pages)} chunks={self.f.calls['chunks']}")

    def test_missing_duplicate_and_substituted_rows(self):
        for mutation, refusal in (
            (lambda rows: rows[:-1], "physical_batch_size"),
            (lambda rows: [rows[0]] + rows[:-1], "physical_batch_keys"),
            (lambda rows: [{**rows[0], "key": "foreign"}] + rows[1:], "physical_batch_keys"),
            (lambda rows: [{**rows[0], "index": "wrong-index"}] + rows[1:], "mapping_lineage"),
        ):
            with self.subTest(refusal=refusal):
                self.f.calls.clear()
                self.fail_at("mapping_rows", mutation, refusal)

    def test_text_tamper_and_extra_version_row(self):
        self.fail_at("text_rows", lambda rows: [{**rows[0], "body": "drift"}] + rows[1:], "text_digest")
        self.f.calls.clear()
        self.fail_at("text_version_total", lambda count: {**count, "rows": N_ACCEPTED + 1}, "physical_total_mismatch")

    def test_wrong_parser_type_and_stale_snapshot(self):
        self.fail_at("dataset", lambda value: {**value, "config": {**value["config"], "metadata": 0}}, "dataset_drift")
        self.f.fault = lambda name, args, payload: {**payload, "snapshot": "stale"}
        with self.assertRaisesRegex(Denied, "snapshot_drift"):
            self.f.verify()

    def test_duplicate_rf_id_and_full_progress_cancel(self):
        self.fail_at("documents", lambda docs: [docs[0]] + docs[:-1], "rf_inventory")
        self.f.calls.clear()
        self.fail_at("documents", lambda docs: [{**docs[0], "run": "CANCEL"}] + docs[1:], "rf_terminal_state")

    def test_chunk_cardinality_and_wrong_chunk_content(self):
        self.fail_at("chunks", lambda chunks: chunks * 2, "rf_chunk_count")
        self.f.calls.clear()
        self.fail_at("chunks", lambda chunks: [{**chunks[0], "text": chunks[0]["text"] + " altered"}], "rf_content_digest")

    def test_third_party_pin_and_complete_checkpoint_required_before_read(self):
        with self.assertRaisesRegex(Denied, "proof_pin_unavailable"):
            self.f.verify(trust=lambda: None)
        with self.assertRaisesRegex(Denied, "proof_checkpoint_journal"):
            self.f.verify(journal=self.f.journal[:-1])
        with self.assertRaisesRegex(Denied, "reconciliation_evidence_pin"):
            self.f.verify(evidence={})
        self.assertEqual(self.f.calls, {})

    def test_separate_release_pin_then_fresh_physical_replay(self):
        f = self.f
        proof = f.verify()
        payload = f.payload(proof)
        f.release_pin = f.pin
        with self.assertRaisesRegex(Denied, "release_pin_unavailable"):
            f.compare(proof, payload)
        f.release_pin = ReleaseFixturePin(obj_sha(proof), obj_sha(payload), payload["version"], (f.at + timedelta(minutes=3)).isoformat())
        with self.assertRaisesRegex(Denied, "release_pin_mismatch"):
            f.compare({**proof, "physical_sha256": "0" * 64}, payload)
        comparison = f.compare(proof, payload)
        self.assertEqual(comparison, {"status": "offline_release_comparison_passed", "version": "offline-v1", "written": False})
        self.f.calls.clear()
        def drift(name, args, response):
            if name == "dataset":
                return {**response, "value": {**response["value"], "embedding": "changed"}}
            return response
        self.f.fault = drift
        with self.assertRaisesRegex(Denied, "dataset_drift"):
            f.compare(proof, payload)

    def test_expired_checkpoint_blocks_all_physical_reads(self):
        with self.assertRaisesRegex(Denied, "proof_checkpoint_time"):
            self.f.verify(now=lambda: self.f.at + self.f.pin.max_age)
        self.assertEqual(self.f.calls, {})


    def test_checkpoint_expires_while_first_physical_read_is_in_progress(self):
        f = self.f
        moment = f.at + f.pin.max_age - timedelta(seconds=1)
        deadline = f.at + f.pin.max_age

        def late_callback(name, args, payload):
            nonlocal moment
            moment = deadline
            return payload

        f.fault = late_callback
        with self.assertRaisesRegex(Denied, "refused") as captured:
            f.verify(now=lambda: moment)
        self.assertEqual(captured.exception.detail, "proof_deadline_expired")
        self.assertEqual(f.calls, {"dataset": 1})

    def test_expiry_counts_monotonic_time_when_wall_clock_stops(self):
        f = self.f
        tick = 0

        def late_callback(name, args, payload):
            nonlocal tick
            tick = f.pin.max_age.total_seconds()
            return payload

        f.fault = late_callback
        with self.assertRaisesRegex(Denied, "refused") as captured:
            f.verify(ticker=lambda: tick)
        self.assertEqual(captured.exception.detail, "proof_deadline_expired")
        self.assertEqual(f.calls, {"dataset": 1})

    def test_partial_foreign_and_duplicate_checkpoints_refuse_without_reads(self):
        f = self.f

        def qualify(changes):
            altered = strict(f.journal[0])
            altered.update(changes)
            raw = encode(altered)
            event_digest = sha(raw)
            original = strict(f.checkpoint)
            obs = next(iter(original["observations"].values()))
            witness = strict(f.evidence[obs["evidence_sha256"]])
            witness["event_sha256"] = event_digest
            proof = encode(witness)
            checkpoint = encode({**original, "sequence": 1, "events": [event_digest],
                                 "observations": {event_digest: {**obs, "evidence_sha256": sha(proof)}}})
            plan_value = strict(f.plan)
            plan = encode({**plan_value, "checkpoint_sha256": sha(checkpoint)})
            pin = ProofPins(sha(plan), sha(checkpoint), f.snap, f.pin.max_age)
            return verify_complete(plan, checkpoint, trust=lambda: pin, journal=[raw], evidence={sha(proof): proof},
                                   read=f.read, now=lambda: f.at)

        duplicate = strict(f.journal[0])["keys"]
        variants = [
            ({}, "proof_checkpoint_coverage"),
            ({"keys": ["foreign"]}, "proof_checkpoint_keys"),
            ({"keys": [duplicate[0], *duplicate[:-1]]}, "proof_checkpoint_duplicate_action_key"),
            ({"scope_sha256": "f"*64}, "proof_checkpoint_lineage"),
            ({"content": {}}, "proof_checkpoint_content"),
        ]
        for changes, detail in variants:
            with self.subTest(detail=detail):
                with self.assertRaisesRegex(Denied, "refused") as captured:
                    qualify(changes)
                self.assertEqual(captured.exception.detail, detail)
        self.assertEqual(f.calls, {})

    def test_checkpoint_identity_source_change_with_current_pin(self):
        f = self.f
        old_plan, old_checkpoint, old_pin = f.plan, f.checkpoint, f.pin
        try:
            altered = strict(old_checkpoint)
            altered["identity"]["sources"] = "0" * 64
            f.checkpoint = encode(altered)
            plan = strict(old_plan)
            plan["checkpoint_sha256"] = sha(f.checkpoint)
            f.plan = encode(plan)
            f.pin = ProofPins(sha(f.plan), sha(f.checkpoint), f.snap, timedelta(minutes=5))
            with self.assertRaisesRegex(Denied, "proof_checkpoint_identity"):
                f.verify()
        finally:
            f.plan, f.checkpoint, f.pin = old_plan, old_checkpoint, old_pin
        self.assertEqual(f.calls, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
