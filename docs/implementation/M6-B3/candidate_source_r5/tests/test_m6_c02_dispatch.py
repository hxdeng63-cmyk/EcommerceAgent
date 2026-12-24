"""Offline C02 trust and last-boundary replay through the CLI and shared operator."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

test_contract = importlib.util.spec_from_file_location(
    "test_m6_c02_contract", Path(__file__).with_name("test_m6_c02_contract.py")
)
contract_module = importlib.util.module_from_spec(test_contract)
sys.modules[test_contract.name] = contract_module
test_contract.loader.exec_module(contract_module)
C = contract_module.C
CLI = contract_module.CLI
CLI_SOURCE = contract_module.CLI_SOURCE
D = contract_module.D
NOW = contract_module.NOW
SOURCE = contract_module.SOURCE
body = contract_module.body
envelope = contract_module.envelope
load = contract_module.load

SVC = SOURCE / "services"
T = load("test_c02_trust", SVC / "m6_c02_trust.py")
G = load("test_c02_dispatch", SVC / "m6_c02_dispatch.py")
OPERATOR = load("test_c02_operator", SVC / "m6_c02_operator.py")
E = load("test_c02_execution", SVC / "m6_review_execution_v2.py")
CANDIDATE = SOURCE.parents[4]


class Fixture:
    def __init__(self, root):
        self.now, self.tick = NOW, 5.0
        self.root = root
        self.calls = []
        self.hooks = {}
        self.record_path, self.plan_path = "permit.json", "c02-plan.json"
        self.put("c02-synthetic-replay.marker", b"m6-c02-synthetic-replay@1\n")
        self.journal = self.put("test/checkpoint-store/dispatch.journal", b"")
        self.cp = self.put(
            "test/checkpoint-store/c02-checkpoint.json",
            {
                "record_type": G.CHECKPOINT_TYPE,
                "sequence": 0,
                "journal_head_sha256": None,
                "record_sha256": None,
                "observed_at": "2040-01-01T00:00:00Z",
            },
        )
        self.parent = {
            "parent": {"id": "synthetic-parent"},
            "target": {"db": "synthetic_db", "tables": ["text", "map"]},
            "corpus_version": "1" * 64,
            "index_version": "2" * 64,
        }
        self.put("parent.json", self.parent)
        self.put("product.txt", b"Synthetic public module witness\n")
        self.entries = [
            {
                "key": f"key-{index}",
                "order": f"order-{index}",
                "document": f"doc-{index}",
                "chunk": f"chunk-{index}",
                "content_sha256": C.object_sha256(index),
            }
            for index in range(3)
        ]
        self.put("inputs.json", {"kind": "m6-c02-window-map-inputs@1", "entries": self.entries})
        subplans = {name: f"subplans/{name}.json" for name in C.SUBPLANS}
        for key, path in subplans.items():
            self.put(path, {"subplan": key, "fixture": True})
        plan = self.put(
            self.plan_path,
            {
                "record_type": C.PLAN_GENERATION,
                "parent_plan_path": "parent.json",
                "source_files": ["product.txt"],
                "input_path": "inputs.json",
                "metadata_path": "metadata.json",
                "subplans": subplans,
            },
        )
        plan_sha = C.raw_sha256(plan.read_bytes())
        self.value = body(C.Route.WINDOW)
        self.put(
            "metadata.json",
            {
                "record_type": "m6-c02-current-metadata@1",
                "plan_file_sha256": plan_sha,
                "physical": self.value["c02_physical"],
            },
        )
        self.value["c02_plan"] = {
            "generation": C.PLAN_GENERATION,
            "file_sha256": plan_sha,
            "parent_plan_sha256": C.raw_sha256((root / "parent.json").read_bytes()),
            "source_witness_sha256": C.object_sha256(
                {"product.txt": C.raw_sha256((root / "product.txt").read_bytes())}
            ),
            "input_witness_sha256": C.raw_sha256((root / "inputs.json").read_bytes()),
            "parent_sha256": C.object_sha256(self.parent["parent"]),
            "target_sha256": C.object_sha256(self.parent["target"]),
            "corpus_version": self.parent["corpus_version"],
            "index_version": self.parent["index_version"],
            "subplans": {name: C.object_sha256({"subplan": name, "fixture": True}) for name in C.SUBPLANS},
        }
        keys = [entry["key"] for entry in self.entries]
        contents = {entry["key"]: entry["content_sha256"] for entry in self.entries}
        maps = [
            {
                "review_key": entry["key"],
                "order_id": entry["order"],
                "doc_id": entry["document"],
                "chunk_id": entry["chunk"],
                "dataset_id": self.value["c02_physical"]["dataset_id"],
            }
            for entry in self.entries
        ]
        mp = E.build_index_map_plan(
            {**self.parent, "new_db": self.parent["target"]["db"], "tables": self.parent["target"]["tables"]}, maps
        )
        self.schedule = [
            {
                "action": "read_map",
                "role": "reader",
                "statement": mp["readback_sql"],
                "keys": keys,
                "arguments": mp["readback_args"],
                "content_sha256": contents,
            }
        ]
        self.response = {
            "record_type": "m6-c02-synthetic-map-readback@1",
            "dataset_id": self.value["c02_physical"]["dataset_id"],
            "reader_id": self.value["c02_physical"]["reader_id"],
            "rows": [list(row) for row in mp["rows"]],
        }
        self.value["c02_scope"].update(
            count=len(keys),
            keys_sha256=C.object_sha256(keys),
            contents_sha256=C.object_sha256(contents),
            checkpoint_sha256=C.raw_sha256(self.cp.read_bytes()),
            requests_sha256=C.object_sha256(self.schedule),
        )
        self.write_credential(self.value)
        self.attach()

    def put(self, rel, value):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value if type(value) is bytes else C.canonical(value))
        return path

    def write_credential(self, body):
        self.raw = envelope(body)
        self.put(self.record_path, self.raw)

    def attach(
        self, *, kind="execution", registry_kind=None, records=None, enabled=True, no_approval=False, null=False
    ):
        if records is None:
            value = C.strict_json(self.raw)
            records = [{"record_sha256": value["record_sha256"], "tuple": C.record_tuple(value), "revoked": False}]
        self.registry = {
            "record_type": T.REGISTRY_TYPE[registry_kind or kind],
            "version": 1,
            "enabled": enabled,
            "records": records,
        }
        self.registry_path = T.RUNTIME_REL + f"/synthetic-{kind}.json"
        path = self.put(self.registry_path, self.registry)
        anchor = {
            "schema": "m6-root-trust-anchor@1",
            "issuer": "root",
            "stage": "M6-B3",
            "revision": 1,
            "issued_at": "2040-01-01T00:00:00+00:00",
            "trusted_repository_root": self.root.as_posix(),
            "execution_registry": None,
            "release_registry": None,
            "legacy_nonexpiring_release_records": [],
            "ownership": "synthetic ownership",
            "registry_rule": "synthetic registry",
            "no_approval_now": no_approval,
            "fixture_trust_allowed_in_production": False,
        }
        if not null:
            anchor[f"{kind}_registry"] = {"path": self.registry_path, "sha256": C.raw_sha256(path.read_bytes())}
        self.put(T.ANCHOR_PATH, anchor)
        self.anchor = anchor

    def _call(self, action):
        self.calls.append(action)
        if action in self.hooks:
            self.hooks[action]()

    def factory(self):
        self._call("factory")
        return self

    def connect(self, role):
        self._call("connect-" + role)
        return self

    def send(self, request):
        if C.canonical(request) != C.canonical(self.schedule[0]):
            raise AssertionError("unexpected physical-boundary request")
        self._call("send")
        return self.response

    def lease(self, route=C.Route.WINDOW):
        return T.SyntheticLease(C, route, self.root, self.raw, clock=lambda: self.now, ticker=lambda: self.tick)

    def cli(self, route="c02-window"):
        slot = "--authority" if route == "c02-release" else "--grant"
        with redirect_stdout(StringIO()) as out:
            exit_code = CLI.replay_c02(
                [route, "--out-dir", "ignored", "--plan", self.plan_path, slot, self.record_path],
                root=self.root,
                clock=lambda: self.now,
                ticker=lambda: self.tick,
                factory=self.factory,
            )
        return exit_code, json.loads(out.getvalue())

    def direct(self, route=C.Route.WINDOW):
        return OPERATOR.replay_entry(
            C,
            T,
            G,
            E,
            route,
            root=self.root,
            record_path=self.record_path,
            plan_path=self.plan_path,
            clock=lambda: self.now,
            ticker=lambda: self.tick,
            factory=self.factory,
        )


class DispatchTests(unittest.TestCase):
    def setUp(self):
        scratch = CANDIDATE / "evidence"
        self.folder = tempfile.TemporaryDirectory(prefix="c02-replay-", dir=scratch)
        self.addCleanup(self.folder.cleanup)
        self.fixture = Fixture(Path(self.folder.name).resolve())

    def verify_refusal(self, code, *, cli=False, calls=()):
        f = self.fixture
        if cli:
            status, result = f.cli()
            self.assertEqual((status, result["code"]), (2, code))
        else:
            with self.assertRaisesRegex(C.Refused, code):
                f.direct()
        self.assertEqual(f.calls, list(calls))

    def test_exact_positive_cli_and_no_replay_by_direct_operator(self):
        f = self.fixture
        status, result = f.cli()
        self.assertEqual(
            (status, result["status"], result["authorized"], result["published"]),
            (0, "synthetic_window_read_verified", False, False),
        )
        expected = {"rows_observed": 3, "rows_sha256": C.object_sha256(f.response["rows"])}
        self.assertEqual(result["result"], [expected])
        self.assertEqual(f.calls, ["factory", "connect-reader", "send"])
        self.verify_refusal("c02_attempt_consumed", calls=f.calls)
        command = [sys.executable, "-I", "-B", "-X", "utf8", __file__, "--read-existing-journal", str(f.root)]
        child = subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(json.loads(child.stdout), {"code": "c02_attempt_consumed", "calls": []})

    def test_exact_positive_direct_operator(self):
        result = self.fixture.direct()
        self.assertEqual(result["result"][0]["rows_observed"], 3)
        self.assertEqual(self.fixture.calls, ["factory", "connect-reader", "send"])

    def test_null_registry_and_disabled_no_approval_are_before_factory(self):
        f = self.fixture
        for kwargs, code in (
            ({"null": True}, "registry_not_anchored"),
            ({"no_approval": True}, "c02_no_approval"),
            ({"enabled": False}, "c02_registry_disabled"),
        ):
            with self.subTest(kwargs=kwargs):
                f.attach(**kwargs)
                self.verify_refusal(code, cli=True)
                self.verify_refusal(code)

    def test_product_cli_refuses_fixture_seams_for_all_routes(self):
        f = self.fixture
        # Bind the production code location to a separate replay tree for this read-only verification.
        trust_source = f.root.joinpath(
            "docs", "implementation", "M6-B3", "candidate_source_r5", "services", "m6_c02_trust.py"
        )
        original = CLI._load

        def fixture_location(name, path):
            module = original(name, path)
            if path.name == "m6_c02_trust.py":
                module.__file__ = str(trust_source)
            return module

        f.attach(null=True)
        with patch.object(CLI, "_load", side_effect=fixture_location):
            for route in C.Route:
                slot = "--authority" if route is C.Route.RELEASE else "--grant"
                with self.subTest(route=route), redirect_stdout(StringIO()) as out:
                    result = CLI.main(
                        [route.value, "--out-dir", "unused", slot, "unused.json"],
                        _anchor=object(),
                        _adapters_factory=f.factory,
                    )
                    self.assertEqual(result, 2)
                    body = json.loads(out.getvalue())
                    self.assertEqual(body["code"], "registry_not_anchored")
                    self.assertTrue(
                        all(
                            body[key] == 0
                            for key in (
                                "adapters_built",
                                "private_loads",
                                "connections_opened",
                                "requests_sent",
                                "writes",
                            )
                        )
                    )
        self.assertEqual(f.calls, [])

    def test_mixed_wrong_cross_registry_unbound_and_duplicate_refuse(self):
        f = self.fixture
        f.attach(registry_kind="release")
        self.verify_refusal("c02_registry_kind")
        f.attach(kind="release")
        self.verify_refusal("registry_not_anchored")
        f.attach()
        row = f.registry["records"][0]
        f.attach(records=[row, row])
        self.verify_refusal("c02_registry_duplicate_record")
        f.attach(records=[{**row, "tuple": {k: v for k, v in row["tuple"].items() if k != "c02_scope"}}])
        self.verify_refusal("c02_closed_fields")
        f.attach(records=[{**row, "revoked": True}])
        self.verify_refusal("c02_record_revoked")
        f.attach()
        f.write_credential({"record_type": "m6-execution-grant", "execution_scope": "full"})
        self.verify_refusal("c02_closed_fields", cli=True)

    def test_stale_plan_legacy_profile_and_changed_schedule_refuse(self):
        f = self.fixture
        f.put("product.txt", b"different source")
        self.verify_refusal("c02_current_identity")
        f.put("product.txt", b"Synthetic public module witness\n")
        original = f.value["c02_scope"]["requests_sha256"]
        f.value["c02_scope"]["requests_sha256"] = D
        f.write_credential(f.value)
        f.attach()
        self.verify_refusal("c02_dispatch_not_bound")
        f.value["c02_scope"]["requests_sha256"] = original
        f.value["profile_plan_binding_path"] = "profile.json"
        f.write_credential(f.value)
        self.verify_refusal("c02_closed_fields")

    def test_before_dispatch_clock_or_trust_loss_sends_nothing(self):
        f = self.fixture
        f.hooks["connect-reader"] = lambda: setattr(f, "now", NOW.replace(second=25))
        self.verify_refusal("c02_expired", calls=("factory", "connect-reader"))
        self.assertIn(b"refused_before_dispatch", f.journal.read_bytes())

    def test_pinned_checkpoint_drift_at_each_transport_boundary(self):
        for phase, calls, code, journal_state in (
            ("factory", ["factory"], "c02_checkpoint_changed", None),
            ("connect-reader", ["factory", "connect-reader"], "c02_checkpoint_changed", "refused_before_dispatch"),
            ("send", ["factory", "connect-reader", "send"], "c02_outcome_unknown", None),
        ):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory(dir=self.folder.name) as tmp:
                f = Fixture(Path(tmp).resolve())
                f.hooks[phase] = lambda fixture=f: fixture.cp.write_bytes(fixture.cp.read_bytes() + b"\n")
                exit_code, output = f.cli()
                self.assertEqual((exit_code, output["code"], f.calls), (2, code, calls))
                events = [C.strict_json(line)["event"] for line in f.journal.read_bytes().splitlines()]
                self.assertEqual(events[-1].get("state"), journal_state)
                self.assertEqual(
                    events[-1]["type"], {"factory": "claim", "connect-reader": "result", "send": "reserve"}[phase]
                )

    def test_claim_fsync_expiry_refuses_before_factory(self):
        f = self.fixture
        actual_fsync = G.os.fsync

        def advance_claim_clock(fd):
            actual_fsync(fd)
            if b'"type":"claim"' in f.journal.read_bytes():
                f.now = NOW.replace(second=25)

        with patch.object(G.os, "fsync", side_effect=advance_claim_clock):
            self.verify_refusal("c02_expired", calls=())
        events = [C.strict_json(line)["event"]["type"] for line in f.journal.read_bytes().splitlines()]
        self.assertEqual(events, ["claim"])

    def test_clock_rollback_after_connect(self):
        f = self.fixture
        f.hooks["connect-reader"] = lambda: setattr(f, "tick", 4)
        self.verify_refusal("c02_clock_rollback", calls=("factory", "connect-reader"))

    def test_anchor_or_registry_change_after_connect(self):
        f = self.fixture
        f.hooks["connect-reader"] = lambda: f.put(f.registry_path, {**f.registry, "enabled": False})
        self.verify_refusal("c02_registry_bytes_changed", calls=("factory", "connect-reader"))

    def test_anchor_change_after_send_is_durable_unknown(self):
        f = self.fixture
        f.hooks["send"] = lambda: f.put(T.ANCHOR_PATH, {**f.anchor, "revision": 2})
        self.verify_refusal(
            "c02_outcome_unknown.*c02_trust_identity_changed", calls=("factory", "connect-reader", "send")
        )
        self.assertNotIn(b'"type":"result"', f.journal.read_bytes())
        f.put(T.ANCHOR_PATH, f.anchor)
        self.verify_refusal("c02_outcome_unknown", calls=f.calls)

    def test_loss_or_drift_in_response_is_durable_unknown(self):
        f = self.fixture
        f.response["rows"][0][4] = "different-document"
        self.verify_refusal("c02_outcome_unknown.*c02_readback_mismatch", calls=("factory", "connect-reader", "send"))
        self.verify_refusal("c02_outcome_unknown", calls=f.calls)

    def test_reject_budget_and_argument_or_order_drift(self):
        f = self.fixture
        lease = f.lease()
        with self.assertRaisesRegex(C.Refused, "c02_budget_exhausted"):
            G.validate_schedule(lease, f.schedule * 2)
        for field, changed in (
            ("statement", "SELECT 1"),
            ("arguments", ["changed"]),
            ("keys", ["key-1", "key-0", "key-2"]),
        ):
            with self.subTest(field=field), self.assertRaises(C.Refused):
                G.validate_schedule(lease, [{**f.schedule[0], field: changed}])
        self.assertEqual(f.calls, [])

    def test_locked_and_torn_journals_preserved(self):
        f = self.fixture
        lock = f.put("test/checkpoint-store/.c02-writer.lock", b"stale writer\n")
        self.verify_refusal("c02_store_locked")
        self.assertEqual(lock.read_bytes(), b"stale writer\n")
        lock.unlink()
        f.journal.write_bytes(b"torn")
        self.verify_refusal("c02_journal_torn")
        self.assertEqual(f.journal.read_bytes(), b"torn")

    def test_input_drift_after_connect_sends_nothing(self):
        f = self.fixture
        f.hooks["connect-reader"] = lambda: f.put("source-replacement.tmp", b"edited").replace(f.root / "product.txt")
        self.verify_refusal("c02_current_identity", calls=("factory", "connect-reader"))

    def test_mutation_has_no_lower_level_dispatch(self):
        f = self.fixture
        f.value["c02_actions"] = ["insert_map"]
        f.value["c02_budget"]["actions"] = {"insert_map": 1}
        f.write_credential(f.value)
        f.attach()
        self.verify_refusal("c02_ownership_and_mutation_unavailable")
        with self.assertRaisesRegex(C.Refused, "c02_mutation_unavailable"):
            G.validate_schedule(f.lease(), [{**f.schedule[0], "action": "insert_map", "role": "writer"}])

    def test_direct_legacy_routes_refuse_tagged_plan_and_store(self):
        f = self.fixture
        op_mod = load("test_c02_legacy_operator", CLI_SOURCE / "services/m6_review_operator_v2.py")
        op = op_mod.Operator(adapters=None, anchor=type("Anchor", (), {"approve_record": lambda *args: None})())
        record = {"plan": {"record_type": C.PLAN_GENERATION}}
        with self.assertRaisesRegex(op_mod.OperatorRefused, "c02_legacy_route"):
            op.release(plan_state=record, authority={}, release_root=f.root)
        with self.assertRaisesRegex(op_mod.OperatorRefused, "c02_legacy_route"):
            op.spot_check(plan_state=record, batches=[], records_by_key={})
        with self.assertRaisesRegex(op_mod.OperatorRefused, "c02_legacy_route"):
            op_mod.FileReceiptStore(f.journal.parent).verify_restart()

    def test_proof_and_release_never_inherit_a_window_credential(self):
        f = self.fixture
        self.assertEqual(f.cli("c02-prove-full")[1]["code"], "c02_record_route")
        self.assertEqual(f.cli("c02-release")[1]["code"], "registry_not_anchored")
        for route in (C.Route.FULL_PROOF, C.Route.RELEASE):
            f.write_credential(body(route))
            f.attach(kind=C.registry_kind(route))
            self.assertEqual(f.cli(route.value)[1]["code"], "c02_snapshot_action_scope")
        self.assertEqual(f.calls, [])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--read-existing-journal":
        root = Path(sys.argv[2]).resolve(strict=True)
        calls = []
        try:
            OPERATOR.replay_entry(
                C,
                T,
                G,
                E,
                C.Route.WINDOW,
                root=root,
                record_path="permit.json",
                plan_path="c02-plan.json",
                clock=lambda: NOW,
                ticker=lambda: 6,
                factory=lambda: calls.append("factory"),
            )
        except C.Refused as error:
            print(json.dumps({"code": error.code, "calls": calls}))
        else:
            raise AssertionError("Existing attempt was replayed")
    else:
        unittest.main(verbosity=2)
