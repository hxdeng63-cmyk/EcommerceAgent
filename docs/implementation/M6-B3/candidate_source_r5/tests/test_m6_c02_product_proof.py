"""Product proof and inert release controls at the full frozen cardinality."""

import importlib.util
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "test_m6_c02_dispatch", Path(__file__).with_name("test_m6_c02_dispatch.py")
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
C = module.C
CANDIDATE = module.CANDIDATE
D = module.D
E = module.E
Fixture = module.Fixture
NOW = module.NOW
body = module.body


def stamp(value):
    return value.isoformat().replace("+00:00", "Z")


class FullFixture(Fixture):
    def __init__(self, root):
        super().__init__(root)
        self.now = NOW + timedelta(seconds=22)
        self.zero = self.now - timedelta(seconds=22)
        self.window = self.value
        physical = self.value["c02_physical"]
        self.config = {"parser_id": "general", "embedding": "fixture-model", "chunk_size": 512}
        physical["dataset_config_sha256"] = C.raw_sha256(C.canonical(self.config) + b"\n")
        self.put(
            "metadata.json",
            {
                "record_type": "m6-c02-current-metadata@1",
                "plan_file_sha256": self.value["c02_plan"]["file_sha256"],
                "physical": physical,
            },
        )
        self.snapshot = {
            "record_type": "m6-c02-synthetic-snapshot@1",
            "snapshot": "snapshot-1",
            "text": [],
            "maps": [],
            "documents": [],
            "chunks": {},
            "current_version": "7" * 64,
            "destination": "test/releases",
            "dataset": {
                "id": physical["dataset_id"],
                "name": physical["dataset_name"],
                "embedding": "fixture-model",
                "config": self.config,
            },
        }
        self.inputs = {
            "kind": "m6-c02-proof-inputs@1",
            "proof_plan": "proof-plan.json",
            "checkpoint": "aggregate.json",
            "window_chain": "window-chain.json",
            "previous_proof": "previous-proof.json",
            "journal": [f"journal/event-{i:02d}.json" for i in range(22)],
            "evidence": [f"evidence/readback-{i:02d}.json" for i in range(22)],
        }
        self.put("inputs.json", self.inputs)
        identity = self.window["c02_plan"]
        identity["input_witness_sha256"] = C.raw_sha256((root / "inputs.json").read_bytes())
        self.identity = {
            "plan": identity["file_sha256"],
            "sources": identity["source_witness_sha256"],
            "corpus": identity["corpus_version"],
            "index": identity["index_version"],
            "parent": identity["parent_sha256"],
            "target": identity["target_sha256"],
        }
        self.snapshot_id = self.snapshot["snapshot"]
        ds = physical["dataset_id"]
        current = {**self.identity, "dataset": ds}
        rows, observations, events, chain = [], {}, [], []
        scope = "9" * 64
        for i in range(C.KEYS_TOTAL):
            key, order, doc, chunk = f"key-{i:05d}", f"order-{i:05d}", f"doc-{i:05d}", f"chunk-{i:05d}"
            header, text = f"review_key={key}|order_id={order}", "Repeated synthetic text"
            raw = header + "\n" + text
            hs, ts, cs = (C.raw_sha256(value.encode()) for value in (header, text, raw))
            name = f"m6r_{key}.txt"
            rows.append(
                {"key": key, "order": order, "name": name, "header_sha256": hs, "body_sha256": ts, "content_sha256": cs}
            )
            self.snapshot["text"].append(
                {"key": key, "order": order, "corpus": current["corpus"], "parent": current["parent"], "body": text}
            )
            self.snapshot["maps"].append(
                {
                    "key": key,
                    "order": order,
                    "corpus": current["corpus"],
                    "index": current["index"],
                    "dataset": ds,
                    "document": doc,
                    "chunk": chunk,
                    "status": "indexed",
                }
            )
            self.snapshot["documents"].append({"id": doc, "name": name, "dataset": ds, "run": "DONE", "progress": 1.0})
            self.snapshot["chunks"][doc] = [{"id": chunk, "document": doc, "text": raw}]
        for i, off in enumerate(range(0, C.KEYS_TOTAL, C.WINDOW_SIZE)):
            entries = rows[off : off + C.WINDOW_SIZE]
            content = {entry["key"]: entry["content_sha256"] for entry in entries}
            start = self.zero + timedelta(seconds=i)
            event = {
                "kind": "intent",
                "run": "proof-run",
                "attempt": 1,
                "scope_sha256": scope,
                "action": "load_index_map",
                "keys": list(content),
                "content": content,
                "recorded_at": stamp(start),
            }
            sha = C.raw_sha256(self.put(self.inputs["journal"][i], event).read_bytes())
            event_evidence = {
                "type": "m6-c02-offline-observation@1",
                "identity": current,
                "event_sha256": sha,
                "state": "applied",
                "observed_after_dispatch": True,
            }
            esha = C.raw_sha256(self.put(self.inputs["evidence"][i], event_evidence).read_bytes())
            observations[sha] = {"source": "independent_fixture_readback", "state": "applied", "evidence_sha256": esha}
            events.append(sha)
            chain.append(
                {
                    "window_id": f"w{i:03d}",
                    "offset": off,
                    "count": len(entries),
                    "started_at": stamp(start),
                    "completed_at": stamp(start + timedelta(seconds=1)),
                    "event_sha256": sha,
                    "prior_checkpoint_sha256": C.object_sha256(chain[-1]) if chain else None,
                }
            )
        self.chain = chain
        self.agg = {
            "type": "m6-c02-offline-checkpoint@1",
            "sequence": len(events),
            "identity": current,
            "scope_sha256": scope,
            "origin": "proof-origin",
            "events": events,
            "observations": observations,
            "observed_at": stamp(self.now),
        }
        aggregate = self.put(self.inputs["checkpoint"], self.agg)
        self.proof_plan = {
            "type": "m6-c02-offline-full-proof-plan@1",
            "identity": self.identity,
            "unresolved": [],
            "checkpoint_sha256": C.raw_sha256(aggregate.read_bytes()),
            "entries": rows,
            "dataset": {
                "id": ds,
                "name": physical["dataset_name"],
                "embedding": "fixture-model",
                "config_sha256": physical["dataset_config_sha256"],
            },
        }
        self.put(self.inputs["proof_plan"], self.proof_plan)
        self.put(self.inputs["window_chain"], chain)
        self.schedule = [
            {
                "action": "read_snapshot",
                "role": "reader",
                "statement": "read_exact_synthetic_snapshot@1",
                "arguments": [self.snapshot_id, ds, current["corpus"], current["index"]],
                "keys": [],
                "content_sha256": {},
            }
        ]
        self.response = self.snapshot
        self.identity_product, self.physical = identity, physical

    def arrange(self, route, *, previous=None, payload_override=None):
        value = body(route)
        value["c02_plan"] = self.identity_product
        value["c02_physical"] = self.physical
        value["c02_timeline"] = {
            "started_at": stamp(self.zero),
            "expires_at": stamp(self.zero + timedelta(seconds=450)),
            "run_expires_at": stamp(self.zero + timedelta(seconds=440)),
            "deadline_at": stamp(self.zero + timedelta(seconds=430)),
            "poll_seconds": 0,
        }
        actions = ["compare_release", "read_snapshot"] if route is C.Route.RELEASE else ["read_snapshot"]
        value["c02_actions"] = actions
        value["c02_budget"] = {"requests": 2, "connections": 1, "actions": dict.fromkeys(actions, 1)}
        scope = value["c02_scope"]
        scope.update(
            proof_plan_sha256=C.raw_sha256((self.root / self.inputs["proof_plan"]).read_bytes()),
            checkpoint_sha256=C.raw_sha256((self.root / self.inputs["checkpoint"]).read_bytes()),
            window_chain_sha256=C.raw_sha256((self.root / self.inputs["window_chain"]).read_bytes()),
            requests_sha256=C.object_sha256(self.schedule),
            snapshot_id=self.snapshot_id,
            dispatch_checkpoint_sha256=C.raw_sha256(self.cp.read_bytes()),
        )
        if previous is not None:
            previous_path = self.put(self.inputs["previous_proof"], previous)
            rows = self.snapshot["maps"]
            payload = E.release_payload(
                corpus_version=self.identity["corpus"],
                index_version=self.identity["index"],
                dw_parent=self.parent["parent"],
                dataset_id=self.physical["dataset_id"],
                doc_map={row["key"]: row["document"] for row in rows},
                chunk_map={row["key"]: row["chunk"] for row in rows},
                metadata_binding={"provenance": self.physical["metadata_provenance_sha256"]},
                source_binding={
                    "source_witness": self.identity["sources"],
                    "input_witness": self.identity_product["input_witness_sha256"],
                },
            )
            sha = E.release_payload_digest(payload)
            scope.update(
                full_proof_sha256=C.raw_sha256(previous_path.read_bytes()),
                payload_sha256=payload_override or sha,
                current_version=self.snapshot["current_version"],
                intended_version=C.object_sha256(
                    {"kind": "index", "index_version": self.identity["index"], "payload_sha256": sha}
                ),
                destination=self.snapshot["destination"],
                proof_not_before=stamp(self.zero),
            )
        self.journal.write_bytes(b"")  # Independent isolated proof/release fixtures have distinct dispatch stores.
        self.calls.clear()
        self.hooks.clear()
        self.write_credential(value)
        self.attach(kind=C.registry_kind(route))


class ProductProofTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="c02-full-", dir=CANDIDATE / "evidence")
        self.addCleanup(self.folder.cleanup)
        self.f = FullFixture(Path(self.folder.name).resolve())

    def test_cli_full_scale_and_inert_release_recompute(self):
        f = self.f
        f.arrange(C.Route.FULL_PROOF)
        f.now += timedelta(seconds=299, microseconds=999999)
        rc, result = f.cli("c02-prove-full")
        self.assertEqual((rc, result.get("status")), (0, "synthetic_full_proof_verified"), result)
        proof = result["result"][0]
        self.assertEqual((proof["rows"], len(proof["documents_pages"])), (42687, 427))
        self.assertEqual([entry["count"] for entry in f.chain], [2000] * 21 + [687])
        self.assertEqual(f.calls, ["factory", "connect-reader", "send"])
        f.arrange(C.Route.RELEASE, previous=proof)
        compared = f.direct(C.Route.RELEASE)
        self.assertEqual(compared["status"], "synthetic_release_compared")
        self.assertFalse(compared["result"][0]["written"])
        self.assertEqual(f.calls, ["factory", "connect-reader", "send"])
        f.arrange(C.Route.RELEASE, previous=proof, payload_override=D)
        with self.assertRaisesRegex(C.Refused, "c02_outcome_unknown.*c02_release_payload_binding"):
            f.direct(C.Route.RELEASE)
        self.assertEqual(f.calls, ["factory", "connect-reader", "send"])
        f.arrange(C.Route.RELEASE, previous=proof)
        f.response = {**f.snapshot, "current_version": "8" * 64}
        with self.assertRaisesRegex(C.Refused, "c02_outcome_unknown.*c02_release_destination_drift"):
            f.direct(C.Route.RELEASE)
        self.assertEqual(f.calls, ["factory", "connect-reader", "send"])

    def test_invalid_static_proof_refuses_before_factory_and_attempt(self):
        f = self.f
        for defect in ("unresolved", "sequence"):
            with self.subTest(defect=defect):
                plan = dict(f.proof_plan)
                cp = dict(f.agg)
                if defect == "unresolved":
                    plan["unresolved"] = ["pending"]
                else:
                    cp["sequence"] = str(cp["sequence"])
                path = f.put(f.inputs["checkpoint"], cp)
                plan["checkpoint_sha256"] = C.raw_sha256(path.read_bytes())
                f.put(f.inputs["proof_plan"], plan)
                f.arrange(C.Route.FULL_PROOF)
                rc, _ = f.cli(C.Route.FULL_PROOF.value)
                self.assertEqual((rc, f.calls, f.journal.read_bytes()), (2, [], b""))

    def test_changed_proof_evidence_on_connect_refuses_without_send(self):
        f = self.f
        f.arrange(C.Route.FULL_PROOF)
        p = f.root / f.inputs["checkpoint"]
        f.hooks["connect-reader"] = lambda: p.write_bytes(p.read_bytes() + b"\n")
        rc, data = f.cli(C.Route.FULL_PROOF.value)
        self.assertEqual((rc, data["code"], f.calls), (2, "c02_proof_inputs_changed", ["factory", "connect-reader"]))
        self.assertIn(b"refused_before_dispatch", f.journal.read_bytes())

    def test_release_refuses_incomplete_or_reordered_prior_page_inventory(self):
        f = self.f
        f.arrange(C.Route.FULL_PROOF)
        rc, output = f.cli(C.Route.FULL_PROOF.value)
        self.assertEqual(rc, 0)
        (prior,) = output["result"]
        incomplete = dict(prior)
        incomplete.pop("documents_pages")
        reordered = {**prior, "documents_pages": list(reversed(prior["documents_pages"]))}
        for invalid in (incomplete, reordered):
            f.arrange(C.Route.RELEASE, previous=invalid)
            rc, _ = f.cli(C.Route.RELEASE.value)
            self.assertEqual((rc, f.calls, f.journal.read_bytes()), (2, [], b""))

    def test_invalid_embedding_is_local_refusal_without_consuming_attempt(self):
        f = self.f
        for embedding in (None, "", "  ", ["fixture-model"]):
            with self.subTest(embedding=embedding):
                dataset = {**f.proof_plan["dataset"], "embedding": embedding}
                f.put(f.inputs["proof_plan"], {**f.proof_plan, "dataset": dataset})
                f.arrange(C.Route.FULL_PROOF)
                rc, output = f.cli(C.Route.FULL_PROOF.value)
                self.assertEqual((rc, f.calls, f.journal.read_bytes()), (2, [], b""), output.get("code"))

    def test_scope_expiry_is_exclusive_before_factory(self):
        f = self.f
        f.arrange(C.Route.FULL_PROOF)
        f.now += timedelta(seconds=300)
        status, refusal = f.cli("c02-prove-full")
        self.assertEqual((status, refusal["code"], f.calls), (2, "c02_proof_stale", []))

    def test_reordered_chain_and_invented_completion_refuse_before_factory(self):
        f = self.f
        for kind, edited in (
            ("slice", [f.chain[1], f.chain[0], *f.chain[2:]]),
            ("chronology", [f.chain[0], {**f.chain[1], "started_at": stamp(f.zero)}, *f.chain[2:]]),
        ):
            with self.subTest(kind=kind):
                f.put(f.inputs["window_chain"], edited)
                f.arrange(C.Route.FULL_PROOF)
                status, refusal = f.cli("c02-prove-full")
                self.assertEqual((status, refusal["code"], f.calls), (2, "c02_window_chain_" + kind, []))

    def test_snapshot_and_totals_or_same_key_tamper_refuse(self):
        f = self.f
        for name in ("wrong_snapshot", "extra_row", "same_key_text"):
            original = f.snapshot
            if name == "wrong_snapshot":
                f.response = {**original, "snapshot": "older"}
            elif name == "extra_row":
                f.response = {**original, "text": [*original["text"], {**original["text"][-1], "key": "zz-extra"}]}
            else:
                f.response = {
                    **original,
                    "text": [{**original["text"][0], "body": "Changed text"}, *original["text"][1:]],
                }
            f.arrange(C.Route.FULL_PROOF)
            code, refusal = f.cli("c02-prove-full")
            self.assertEqual((code, refusal["code"]), (2, "c02_outcome_unknown"), refusal)
            self.assertEqual(f.calls, ["factory", "connect-reader", "send"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
