"""Synthetic controls for C02 envelope separation and inactive route selection."""

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from unittest.mock import patch


def _no_network(event, args):
    if event.startswith("socket."):
        raise RuntimeError("Network I/O is forbidden in the C02 replay")
    if event == "open" and isinstance(args[0], (str, bytes)):
        name = Path(os.fsdecode(args[0])).name.lower()
        if name.startswith((".env", "doris514-")):
            raise RuntimeError("Private configuration I/O is forbidden in the C02 replay")


sys.addaudithook(_no_network)
SOURCE = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


C = load("test_c02_contract", SOURCE / "services/m6_c02_contract.py")
CLI_SOURCE = Path(os.environ.get("C02_TEST_CLI_SOURCE", SOURCE))
CLI = load("test_c02_cli", CLI_SOURCE / "ops/reviews/m6_execute_cli.py")
AUTH = load("test_c02_legacy_authority", CLI_SOURCE / "services/m6_authority_v2.py")
D = "a" * 64
NOW = datetime(2040, 1, 1, 0, 0, 1, tzinfo=UTC)


def body(route):
    window = route is C.Route.WINDOW
    release = route is C.Route.RELEASE
    scope = {
        "window_id": "w000",
        "offset": 0,
        "count": 7,
        "attempt": 1,
        "reparse_per_document": 0,
        "checkpoint_sequence": 0,
        "predecessor_sha256": None,
        "keys_sha256": D,
        "contents_sha256": D,
        "checkpoint_sha256": D,
        "requests_sha256": D,
    }
    if not window:
        scope = {
            "proof_plan_sha256": D,
            "checkpoint_sha256": D,
            "window_chain_sha256": D,
            "snapshot_id": "snapshot-1",
            "max_age_seconds": 300,
            "requests_sha256": D,
            "dispatch_checkpoint_sha256": D,
        }
    if release:
        scope.update(
            kind="index",
            current_version=D,
            intended_version="b" * 64,
            full_proof_sha256=D,
            payload_sha256=D,
            destination="test/releases",
            proof_not_before="2040-01-01T00:00:00Z",
        )
    return {
        "record_type": C.RECORD_TYPE[route],
        "version": 1,
        "status": "issued",
        "c02_route": route.value,
        "c02_operation": C.OPERATION[route],
        "c02_subject": "synthetic-author",
        "c02_plan": {
            "generation": C.PLAN_GENERATION,
            "file_sha256": D,
            "parent_plan_sha256": D,
            "source_witness_sha256": D,
            "input_witness_sha256": D,
            "parent_sha256": D,
            "target_sha256": D,
            "corpus_version": D,
            "index_version": D,
            "subplans": dict.fromkeys(C.SUBPLANS, D),
        },
        "c02_physical": {
            "dataset_id": "test-dataset",
            "dataset_name": "test-name",
            "run_id": "test-run",
            "store": "test/checkpoint-store",
            "reader_id": "test-reader",
            "writer_id": "test-writer",
            "dataset_config_sha256": D,
            "ownership_sha256": D,
            "seed_manifest_sha256": D,
            "metadata_provenance_sha256": D,
        },
        "c02_timeline": {
            "started_at": "2040-01-01T00:00:00Z",
            "expires_at": "2040-01-01T00:00:40Z",
            "run_expires_at": "2040-01-01T00:00:25Z",
            "deadline_at": "2040-01-01T00:00:50Z",
            "poll_seconds": 15 if window else 0,
        },
        "c02_budget": {"connections": 1, "requests": 3, "actions": {"read_map": 2}},
        "c02_scope": scope,
        "c02_actions": ["read_map"],
    }


def envelope(value):
    return C.canonical({**value, "record_sha256": C.object_sha256(value)})


class ContractTests(unittest.TestCase):
    def test_exact_versioned_routes_have_no_cross_kind_overlap(self):
        for source in C.Route:
            value = body(source)
            raw = envelope(value)
            self.assertEqual(C.record_tuple(C.validate_record(source, raw)), value)
            self.assertEqual(C.registry_kind(source), "release" if source is C.Route.RELEASE else "execution")
            for target in set(C.Route) - {source}:
                with self.subTest(source=source, target=target), self.assertRaises(C.Refused):
                    C.validate_record(target, raw)

    def test_closed_fields_exact_types_and_canonical_hash(self):
        original = body(C.Route.WINDOW)
        for section, key, bad in [
            (None, "version", True),
            (None, "status", "historical"),
            (None, "status", "fixture"),
            (None, "status", "unissued"),
            (None, "record_type", "m6-c02-execution-grant@2"),
            ("c02_plan", "generation", "m6-c02-plan@2"),
            ("c02_scope", "attempt", 4),
            ("c02_scope", "attempt", True),
            ("c02_scope", "attempt", 1.0),
            ("c02_scope", "predecessor_sha256", D),
            ("c02_scope", "contents_sha256", None),
            ("c02_scope", "offset", -1),
            ("c02_scope", "count", 2001),
            ("c02_timeline", "expires_at", "2040-01-01T00:00:40"),
            ("c02_timeline", "started_at", "2040-01-01T00:00:00.000000Z"),
            ("c02_timeline", "poll_seconds", 901),
            ("c02_physical", "store", "other/../path"),
            ("c02_physical", "store", "./rewritten"),
            ("c02_physical", "store", "C:drive"),
            ("c02_physical", "store", "test//path"),
            ("c02_physical", "store", "test\\\\path"),
            ("c02_physical", "store", "test/AUX.json"),
            ("c02_physical", "store", "test/path."),
            ("c02_physical", "fixture", True),
            (None, "profile_plan_binding_path", "synthetic.json"),
        ]:
            changed = deepcopy(original)
            (changed if section is None else changed[section])[key] = bad
            with self.subTest(section=section, key=key, bad=bad), self.assertRaises(C.Refused):
                C.validate_record(C.Route.WINDOW, envelope(changed))
        omitted = deepcopy(original)
        del omitted["c02_scope"]["predecessor_sha256"]
        with self.assertRaisesRegex(C.Refused, "c02_closed_fields"):
            C.validate_record(C.Route.WINDOW, envelope(omitted))
        with self.assertRaisesRegex(C.Refused, "c02_self_digest"):
            C.validate_record(C.Route.WINDOW, C.canonical({**original, "record_sha256": D}))

    def test_ambiguous_encoding_and_duplicate_keys(self):
        for raw in (
            b'{"x":1,"x":2}',
            b'{"k":{"v":2,"\\u0076":3}}',
            b'{"k":NaN}',
            b'{"k":-Infinity}',
            b'{"k":1e999}',
            b'{"k":"\\ud800"}',
            b"\xef\xbb\xbf{}",
            b"\xff",
            b"{}{}",
            b"\x00{}",
        ):
            with self.subTest(raw=raw), self.assertRaises(C.Refused):
                C.strict_json(raw)

    def test_narrower_time_is_exclusive_and_clock_is_utc(self):
        route = C.Route.WINDOW
        record = C.validate_record(route, envelope(body(route)))
        C.require_current(route, record, NOW)
        C.require_current(route, record, NOW.replace(second=24, microsecond=999999))
        with self.assertRaisesRegex(C.Refused, "c02_expired"):
            C.require_current(route, record, NOW.replace(second=25))
        with self.assertRaisesRegex(C.Refused, "c02_clock_invalid"):
            C.require_current(route, record, NOW.replace(tzinfo=None))

    def test_kind_version_and_read_only_proof(self):
        release = body(C.Route.RELEASE)
        release["c02_scope"]["kind"] = "text"
        with self.assertRaisesRegex(C.Refused, "c02_release_kind"):
            C.validate_record(C.Route.RELEASE, envelope(release))
        proof = body(C.Route.FULL_PROOF)
        proof["c02_actions"] = ["insert_text"]
        proof["c02_budget"]["actions"] = {"insert_text": 1}
        with self.assertRaisesRegex(C.Refused, "c02_action_scope"):
            C.validate_record(C.Route.FULL_PROOF, envelope(proof))

    def test_legacy_loader_and_authority_refuse_the_same_c02_markers(self):
        execution = load("test_c02_legacy_execution", SOURCE / "services/m6_review_execution_v2.py")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            for annotated in (
                {"record_type": C.PLAN_GENERATION},
                {"type": C.PLAN_GENERATION},
                {"generation": C.PLAN_GENERATION},
                {"c02_scope": {}},
            ):
                with self.subTest(marker=next(iter(annotated))):
                    raw = C.canonical(annotated)
                    path.write_bytes(raw)
                    with self.assertRaisesRegex(AUTH.TrustRefused, "c02_legacy_route"):
                        AUTH.reject_c02_legacy(annotated)
                    with self.assertRaisesRegex(execution.ExecutionRefused, "c02_legacy_route"):
                        execution.load_execution_plan(path, expected_file_sha256=C.raw_sha256(raw))

    def test_legacy_and_retyped_hybrid_refuse_in_both_directions(self):
        legacy = {"record_type": "m6-execution-grant", "execution_scope": "full"}
        AUTH.scope_of(legacy)
        for route in C.Route:
            with self.subTest(route=route), self.assertRaises(C.Refused):
                C.validate_record(route, C.canonical(legacy))
        hybrid = {**body(C.Route.WINDOW), **legacy}
        with self.assertRaisesRegex(AUTH.TrustRefused, "c02_legacy_route"):
            AUTH.scope_of(hybrid)
        self.assertEqual(AUTH.scope_of(legacy)["execution_scope"], "full")

    def test_explicit_cli_no_route_fallback_or_legacy_adapter(self):
        unexpected = AssertionError("legacy module or adapter used from C02")
        with patch.object(CLI, "modules", side_effect=unexpected):
            for route in C.Route:
                valid = "--authority" if route is C.Route.RELEASE else "--grant"
                other = "--grant" if route is C.Route.RELEASE else "--authority"
                for args, expected in [
                    ([valid, "unused.json"], "c02_file_unavailable"),
                    ([other, "unused.json"], "c02_stray_credential"),
                    ([valid, "unused.json", other, "unused2.json"], "c02_stray_credential"),
                    ([valid, "unused.json", "--stage", "full"], "c02_legacy_selection"),
                ]:
                    with self.subTest(route=route, args=args), redirect_stdout(StringIO()) as response:
                        self.assertEqual(CLI.main([route.value, "--out-dir", "unused", *args]), 2)
                        result = json.loads(response.getvalue())
                        if expected == "c02_file_unavailable":
                            # A detached export lacks the anchor; a full clone retains the original root binding.
                            self.assertIn(
                                result["code"], (expected, "c02_anchor_repo_mismatch", "registry_not_anchored")
                            )
                        else:
                            self.assertEqual(result["code"], expected)
                        self.assertEqual(
                            [
                                result[name]
                                for name in (
                                    "adapters_built",
                                    "private_loads",
                                    "connections_opened",
                                    "requests_sent",
                                    "writes",
                                )
                            ],
                            [0] * 5,
                        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
