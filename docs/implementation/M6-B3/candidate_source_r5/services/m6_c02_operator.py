"""C02 entry shared by the CLI and direct operator callers."""

import importlib.util
import sys
from datetime import timedelta
from pathlib import Path


def production_entry(contract, trust, route, *, requested_repo=None):
    """The operational entry has no adapter, credentials, time, or trust injection seam."""
    trust.require_dormant_product(contract, route, requested_repo)


class SyntheticWindow:
    """Independently qualify a bounded window map read against synthetic public inputs."""

    def __init__(self, lease, trust, execution, plan_path):
        self.lease, self.c, self.trust, self.execution = lease, lease.contract, trust, execution
        self.plan_path = plan_path

    def _file(self, relative):
        return self.trust.read_exact_path(self.c, self.lease.root, relative)

    def current(self, *, include_schedule=False):
        c = self.c
        raw = self._file(self.plan_path)
        plan = c.strict_json(raw)
        c.exact_fields(
            plan, ("record_type", "parent_plan_path", "source_files", "input_path", "metadata_path", "subplans"), "plan"
        )
        c.require(plan["record_type"] == c.PLAN_GENERATION, "c02_plan_generation")
        parent_raw = self._file(plan["parent_plan_path"])
        parent = c.strict_json(parent_raw)
        c.exact_fields(parent, ("parent", "target", "corpus_version", "index_version"), "parent_plan")
        sources = plan["source_files"]
        c.require(
            type(sources) is list
            and sources
            and all(type(path) is str for path in sources)
            and sources == sorted(set(sources)),
            "c02_source_witnesses",
        )
        source_pin = {path: c.raw_sha256(self._file(path)) for path in sources}
        c.exact_fields(plan["subplans"], c.SUBPLANS, "subplans")
        subplans = {name: c.object_sha256(c.strict_json(self._file(path))) for name, path in plan["subplans"].items()}
        raw_input = self._file(plan["input_path"])
        metadata = c.strict_json(self._file(plan["metadata_path"]))
        c.exact_fields(metadata, ("record_type", "plan_file_sha256", "physical"), "metadata")
        digest = c.raw_sha256(raw)
        c.require(
            metadata["record_type"] == "m6-c02-current-metadata@1" and metadata["plan_file_sha256"] == digest,
            "c02_metadata_provenance",
        )
        identity = {
            "plan": {
                "generation": c.PLAN_GENERATION,
                "file_sha256": digest,
                "parent_plan_sha256": c.raw_sha256(parent_raw),
                "source_witness_sha256": c.object_sha256(source_pin),
                "input_witness_sha256": c.raw_sha256(raw_input),
                "parent_sha256": c.object_sha256(parent["parent"]),
                "target_sha256": c.object_sha256(parent["target"]),
                "corpus_version": parent["corpus_version"],
                "index_version": parent["index_version"],
                "subplans": subplans,
            },
            "physical": metadata["physical"],
        }
        if not include_schedule:
            return identity
        return identity, self._schedule(parent, c.strict_json(raw_input), identity)

    def _schedule(self, parent, inputs, identity):
        c = self.c
        physical = identity["physical"]
        c.exact_fields(inputs, ("kind", "entries"), "window_inputs")
        c.require(inputs["kind"] == "m6-c02-window-map-inputs@1", "c02_window_inputs")
        entries = inputs["entries"]
        c.require(type(entries) is list and entries, "c02_window_inputs")
        keys, contents, rows = [], {}, []
        for entry in entries:
            c.exact_fields(entry, ("key", "order", "document", "chunk", "content_sha256"), "window_entry")
            key = c.token(entry["key"], "key")
            keys.append(key)
            contents[key] = c.hash_value(entry["content_sha256"], "content")
            rows.append(
                {
                    "review_key": key,
                    "order_id": c.token(entry["order"], "order"),
                    "doc_id": c.token(entry["document"], "document"),
                    "chunk_id": c.token(entry["chunk"], "chunk"),
                    "dataset_id": physical["dataset_id"],
                }
            )
        scope = self.lease.record["c02_scope"]
        c.require(
            keys == sorted(set(keys))
            and len(keys) == scope["count"]
            and c.object_sha256(keys) == scope["keys_sha256"]
            and c.object_sha256(contents) == scope["contents_sha256"],
            "c02_slice_binding",
        )
        for field in ("doc_id", "chunk_id"):
            c.require(len({row[field] for row in rows}) == len(rows), "c02_duplicate_physical_id", field)
        target = parent["target"]
        c.exact_fields(target, ("db", "tables"), "target")
        c.require(
            type(target["tables"]) is list
            and len(target["tables"]) == 2
            and all(
                type(name) is str and name.isascii() and name.replace("_", "").isalnum()
                for name in [target["db"], *target["tables"]]
            )
            and sum("map" in name for name in target["tables"]) == 1,
            "c02_target_shape",
        )
        plan = {
            "corpus_version": parent["corpus_version"],
            "index_version": parent["index_version"],
            "new_db": target["db"],
            "tables": target["tables"],
        }
        map_plan = self.execution.build_index_map_plan(plan, rows)
        self._expected_rows = [list(row) for row in map_plan["rows"]]
        return [
            {
                "action": "read_map",
                "role": "reader",
                "statement": map_plan["readback_sql"],
                "arguments": map_plan["readback_args"],
                "keys": keys,
                "content_sha256": contents,
            }
        ]

    def accept(self, request, response):
        c = self.c
        c.exact_fields(response, ("record_type", "dataset_id", "reader_id", "rows"), "map_readback")
        physical = self.lease.record["c02_physical"]
        c.require(
            response["record_type"] == "m6-c02-synthetic-map-readback@1"
            and response["dataset_id"] == physical["dataset_id"]
            and response["reader_id"] == physical["reader_id"],
            "c02_readback_identity",
        )
        c.require(c.canonical(response["rows"]) == c.canonical(self._expected_rows), "c02_readback_mismatch")
        return {"rows_observed": len(request["keys"]), "rows_sha256": c.object_sha256(response["rows"])}


def proof_modules():
    """Reuse the frozen comparator without adding its directory to the import path."""
    parent = Path(__file__).resolve().parents[2] / "c02_offline"

    def load(name):
        spec = importlib.util.spec_from_file_location(name, parent / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module

    original = {name: sys.modules.get(name) for name in ("checkpoint", "full_proof")}
    try:
        return load("checkpoint"), load("full_proof")
    finally:
        for name, module in original.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


class SyntheticProof(SyntheticWindow):
    def verify_inputs(self):
        for path, sha in self.seen_files.items():
            self.c.require(self.c.raw_sha256(self._file(path)) == sha, "c02_proof_inputs_changed")

    def _pinned_file(self, relative, expected=None):
        raw = self._file(relative)
        actual = self.c.raw_sha256(raw)
        self.c.require(expected is None or expected == actual, "c02_proof_input_pin")
        self.seen_files[relative] = actual
        return raw

    def _schedule(self, parent, inputs, identity):
        c, lease = self.c, self.lease
        self.ck, self.proof = proof_modules()
        self.seen_files = {}
        self.parent = parent["parent"]
        scope = lease.record["c02_scope"]
        release = lease.route is c.Route.RELEASE
        fields = ("kind", "proof_plan", "checkpoint", "window_chain", "journal", "evidence", "previous_proof")
        c.exact_fields(inputs, fields, "proof_inputs")
        c.require(inputs["kind"] == "m6-c02-proof-inputs@1", "c02_proof_input_kind")
        self.plan_raw = self._pinned_file(inputs["proof_plan"], scope["proof_plan_sha256"])
        self.checkpoint = self._pinned_file(inputs["checkpoint"], scope["checkpoint_sha256"])
        chain_raw = self._pinned_file(inputs["window_chain"], scope["window_chain_sha256"])
        plan = c.strict_json(self.plan_raw)
        cp = c.strict_json(self.checkpoint)
        physical = identity["physical"]
        product = identity["plan"]
        expected = {
            "sources": product["source_witness_sha256"],
            "corpus": product["corpus_version"],
            "index": product["index_version"],
            "parent": product["parent_sha256"],
            "target": product["target_sha256"],
            "plan": product["file_sha256"],
        }
        c.exact_fields(
            plan, ("type", "identity", "checkpoint_sha256", "entries", "unresolved", "dataset"), "proof_plan"
        )
        c.require(
            plan["type"] == "m6-c02-offline-full-proof-plan@1"
            and plan["checkpoint_sha256"] == scope["checkpoint_sha256"]
            and plan["unresolved"] == [],
            "c02_proof_plan_unqualified",
        )
        c.require(c.canonical(plan["identity"]) == c.canonical(expected), "c02_proof_plan_identity")
        for key, value in expected.items():
            c.hash_value(value, key)
        dataset = plan["dataset"]
        c.exact_fields(dataset, ("id", "name", "embedding", "config_sha256"), "proof_dataset")
        c.require(type(dataset["embedding"]) is str and bool(dataset["embedding"].strip()), "c02_proof_embedding")
        c.require(
            all(
                dataset[key] == physical[name]
                for key, name in (
                    ("id", "dataset_id"),
                    ("name", "dataset_name"),
                    ("config_sha256", "dataset_config_sha256"),
                )
            ),
            "c02_proof_dataset_identity",
        )
        c.exact_fields(
            cp,
            ("type", "sequence", "identity", "origin", "scope_sha256", "events", "observations", "observed_at"),
            "aggregate_checkpoint",
        )
        c.require(
            cp["type"] == "m6-c02-offline-checkpoint@1"
            and type(cp["identity"]) is dict
            and all(cp["identity"].get(key) == value for key, value in expected.items())
            and cp["identity"].get("dataset") == dataset["id"],
            "c02_proof_checkpoint_identity",
        )
        self.proof_identity, self.proof_dataset = expected, dataset["id"]
        try:
            checkpoint_at = self.ck.instant(cp["observed_at"])
            for value in (cp["origin"], dataset["id"], dataset["name"], scope["snapshot_id"]):
                self.ck.run_id(value)
            self.ck.hex_value(cp["scope_sha256"])
        except self.ck.Denied as error:
            raise c.Refused("c02_proof_checkpoint", str(error)) from None
        lease.constrain(observed_at=checkpoint_at, maximum_age=scope["max_age_seconds"])
        self.pin = self.proof.ProofPins(
            scope["proof_plan_sha256"],
            scope["checkpoint_sha256"],
            scope["snapshot_id"],
            timedelta(seconds=scope["max_age_seconds"]),
        )
        c.require(type(inputs["journal"]) is list and type(inputs["evidence"]) is list, "c02_proof_journal")
        self.journal = [self._pinned_file(path) for path in inputs["journal"]]
        raw_evidence = [self._pinned_file(path) for path in inputs["evidence"]]
        self.evidence = {c.raw_sha256(raw): raw for raw in raw_evidence}
        self._qualify_chain(c.strict_json(chain_raw), cp, plan, checkpoint_at)
        if release:
            self.previous = c.strict_json(self._pinned_file(inputs["previous_proof"], scope["full_proof_sha256"]))
            self._prior_proof(scope, checkpoint_at)
        return [
            {
                "action": "read_snapshot",
                "role": "reader",
                "statement": "read_exact_synthetic_snapshot@1",
                "arguments": [scope["snapshot_id"], dataset["id"], expected["corpus"], expected["index"]],
                "keys": [],
                "content_sha256": {},
            }
        ]

    def _qualify_chain(self, chain, cp, plan, checkpoint_at):
        c = self.c
        entries = plan.get("entries")
        c.require(type(entries) is list and len(entries) == c.KEYS_TOTAL, "c02_proof_cohort_size")
        required_windows = (c.KEYS_TOTAL + c.WINDOW_SIZE - 1) // c.WINDOW_SIZE
        c.require(
            type(chain) is list and len(chain) == len(self.journal) == required_windows, "c02_window_chain_length"
        )
        events = [(c.raw_sha256(raw), c.strict_json(raw)) for raw in self.journal]
        event_shas = [sha for sha, _ in events]
        c.require(
            type(cp["sequence"]) is int
            and cp["sequence"] == len(events)
            and cp["events"] == event_shas
            and len(set(event_shas)) == len(events)
            and type(cp["observations"]) is dict
            and cp["observations"],
            "c02_proof_journal",
        )
        try:
            qualified = self.ck.verify_sequence(
                events, cp["observations"], self.evidence, cp["identity"], observed_at=checkpoint_at
            )
            planned = {}
            for entry in entries:
                c.exact_fields(
                    entry, ("key", "order", "name", "body_sha256", "header_sha256", "content_sha256"), "proof_entry"
                )
                for name in ("body_sha256", "header_sha256", "content_sha256"):
                    c.hash_value(entry[name], name)
                for name in ("key", "order", "name"):
                    self.ck.run_id(entry[name])
                planned[entry["key"]] = entry
            c.require(
                len(planned) == len(entries)
                and list(planned) == sorted(planned)
                and len({entry["name"] for entry in entries}) == len(entries),
                "c02_proof_entry_order",
            )
            self.proof.checkpoint_keys(qualified, cp, planned, checkpoint_at)
        except (KeyError, TypeError, self.ck.Denied) as error:
            raise c.Refused("c02_proof_checkpoint", str(error)) from None
        prior = None
        completed = None
        ordered_keys = list(planned)
        fields = (
            "window_id",
            "offset",
            "count",
            "started_at",
            "completed_at",
            "event_sha256",
            "prior_checkpoint_sha256",
        )
        for index, (window, (event_sha, event), (_, state, _)) in enumerate(zip(chain, events, qualified, strict=True)):
            c.exact_fields(window, fields, "completed_window")
            off = index * c.WINDOW_SIZE
            keys = ordered_keys[off : off + c.WINDOW_SIZE]
            start = c.instant(window["started_at"], "window_start")
            end = c.instant(window["completed_at"], "window_completion")
            event_time = c.instant(event["recorded_at"], "window_event")
            c.require(
                window["window_id"] == f"w{index:03d}"
                and type(window["offset"]) is int
                and window["offset"] == off
                and type(window["count"]) is int
                and window["count"] == len(keys),
                "c02_window_chain_slice",
            )
            c.require(
                window["prior_checkpoint_sha256"] == prior and window["event_sha256"] == event_sha,
                "c02_window_chain_predecessor",
            )
            c.require(
                (completed is None or completed <= start)
                and start <= event_time <= end <= checkpoint_at
                and end - start < timedelta(seconds=c.ATTEMPT_MAX_SECONDS),
                "c02_window_chain_chronology",
            )
            c.require(
                state == "applied" and event["action"] == "load_index_map" and event["keys"] == keys,
                "c02_window_chain_coverage",
            )
            prior, completed = c.object_sha256(window), end

    PROOF_HASH_FIELDS = ("keys_sha256", "text_sha256", "mapping_sha256", "physical_sha256")
    PROOF_INVARIANTS = (
        "type",
        "status",
        "snapshot",
        "proof_plan_sha256",
        "checkpoint_sha256",
        "identity",
        "dataset",
        "rows",
        "documents_pages",
        *PROOF_HASH_FIELDS,
    )

    def _prior_proof(self, scope, checkpoint_at):
        c, previous = self.c, self.previous
        c.exact_fields(previous, (*self.PROOF_INVARIANTS, "verified_at"), "prior_proof")
        expected_pages = list(range(1, (c.KEYS_TOTAL + self.proof.PAGE_SIZE - 1) // self.proof.PAGE_SIZE + 1))
        c.require(
            previous["type"] == "m6-c02-offline-full-proof@1"
            and previous["status"] == "verified_unpublished"
            and previous["snapshot"] == scope["snapshot_id"]
            and previous["checkpoint_sha256"] == scope["checkpoint_sha256"]
            and previous["proof_plan_sha256"] == scope["proof_plan_sha256"]
            and c.canonical(previous["identity"]) == c.canonical(self.proof_identity)
            and previous["dataset"] == self.proof_dataset
            and type(previous["rows"]) is int
            and previous["rows"] == c.KEYS_TOTAL
            and c.canonical(previous["documents_pages"]) == c.canonical(expected_pages),
            "c02_release_proof_binding",
        )
        for field in self.PROOF_HASH_FIELDS:
            c.hash_value(previous[field], field)
        try:
            verified = self.ck.instant(previous["verified_at"])
        except self.ck.Denied as error:
            raise c.Refused("c02_release_proof_chronology", str(error)) from None
        c.require(verified >= max(checkpoint_at, c.instant(scope["proof_not_before"])), "c02_release_proof_chronology")
        self.lease.constrain(observed_at=verified, maximum_age=scope["max_age_seconds"])

    def accept(self, request, response):
        c, lease = self.c, self.lease
        snapshot = Snapshot(c, self.pin.snapshot, response)
        scope = lease.record["c02_scope"]
        lease.check("read_snapshot")
        try:
            result = self.proof.verify_complete(
                self.plan_raw,
                self.checkpoint,
                journal=self.journal,
                evidence=self.evidence,
                trust=lambda: self.pin,
                read=snapshot.read,
                now=lease.check_clock,
                ticker=lease._ticker,
            )
        except (KeyError, TypeError, ValueError, self.ck.Denied) as error:
            raise c.Refused("c02_physical_proof_refused", str(error)) from None
        lease.check("read_snapshot")
        if lease.route is c.Route.RELEASE:
            return self._release(result, scope, snapshot)
        return result

    def _release(self, result, scope, snapshot):
        c, lease = self.c, self.lease
        c.require(
            all(c.canonical(self.previous[key]) == c.canonical(result[key]) for key in self.PROOF_INVARIANTS),
            "c02_release_readback_drift",
        )
        plan, physical = lease.record["c02_plan"], lease.record["c02_physical"]
        rows = snapshot.data["maps"]
        payload = self.execution.release_payload(
            corpus_version=plan["corpus_version"],
            index_version=plan["index_version"],
            dw_parent=self.parent,
            dataset_id=physical["dataset_id"],
            doc_map={row["key"]: row["document"] for row in rows},
            chunk_map={row["key"]: row["chunk"] for row in rows},
            metadata_binding={"provenance": physical["metadata_provenance_sha256"]},
            source_binding={
                "source_witness": plan["source_witness_sha256"],
                "input_witness": plan["input_witness_sha256"],
            },
        )
        payload_sha = self.execution.release_payload_digest(payload)
        version = c.object_sha256(
            {"kind": "index", "index_version": plan["index_version"], "payload_sha256": payload_sha}
        )
        c.require(
            (payload_sha, version) == (scope["payload_sha256"], scope["intended_version"]),
            "c02_release_payload_binding",
        )
        c.require(
            (snapshot.data["current_version"], snapshot.data["destination"])
            == (scope["current_version"], scope["destination"]),
            "c02_release_destination_drift",
        )
        lease.check("compare_release")
        return {
            "status": "synthetic_release_comparison_passed",
            "payload_sha256": payload_sha,
            "version": version,
            "written": False,
        }


class Snapshot:
    """Indexed copy of one coherent synthetic response. This class performs no IO."""

    def __init__(self, contract, snapshot_id, response):
        c = contract
        self.data = c.strict_json(c.canonical(response))
        c.exact_fields(
            self.data,
            (
                "record_type",
                "snapshot",
                "dataset",
                "text",
                "maps",
                "documents",
                "chunks",
                "current_version",
                "destination",
            ),
            "snapshot",
        )
        c.require(
            self.data["record_type"] == "m6-c02-synthetic-snapshot@1" and self.data["snapshot"] == snapshot_id,
            "c02_snapshot_identity",
        )
        self.identity = snapshot_id
        self.rows = {}
        for method, name, key in (
            ("text", "text", "key"),
            ("mapping", "maps", "key"),
            ("documents", "documents", "id"),
        ):
            rows = self.data[name]
            c.require(
                type(rows) is list and all(type(row) is dict and type(row.get(key)) is str for row in rows),
                "c02_snapshot_rows",
            )
            self.rows[method] = {row[key]: row for row in rows}
            c.require(len(self.rows[method]) == len(rows), "c02_snapshot_duplicate")
            c.require(list(self.rows[method]) == sorted(self.rows[method]), "c02_snapshot_row_order")
        chunks = self.data["chunks"]
        c.require(
            type(chunks) is dict and chunks.keys() == self.rows["documents"].keys(), "c02_snapshot_chunk_inventory"
        )

    def read(self, operation, *args):
        if operation == "dataset":
            value = self.data["dataset"]
        elif operation == "documents":
            _, page, limit = args
            value = self.data["documents"][(page - 1) * limit : page * limit]
        elif operation == "chunks":
            value = self.data["chunks"][args[1]]
        else:
            kind = operation.split("_", 1)[0]
            source = self.rows[kind]
            if operation.endswith("version_total") or operation == "documents_total":
                value = {"rows": len(source), "distinct": len(source)}
            else:
                keys = args[0]["keys"]
                matching = [source[key] for key in keys if key in source]
                value = (
                    {"rows": len(matching), "distinct": len(matching)}
                    if operation.endswith("batch_total")
                    else matching
                )
        return {"snapshot": self.identity, "value": value}


def replay_entry(contract, trust, dispatch, execution, route, *, root, clock, ticker, factory, record_path, plan_path):
    """Explicitly isolated synthetic entry. Reports engineering observations only."""
    route = contract.explicit_route(route)
    raw = trust.read_exact_path(contract, root, record_path)
    lease = trust.SyntheticLease(contract, route, root, raw, clock=clock, ticker=ticker)
    lease.check()
    if route is contract.Route.WINDOW:
        contract.require(lease.record["c02_actions"] == ["read_map"], "c02_ownership_and_mutation_unavailable")
        operation = SyntheticWindow(lease, trust, execution, plan_path)
        status = "synthetic_window_read_verified"
    else:
        actions = ["compare_release", "read_snapshot"] if route is contract.Route.RELEASE else ["read_snapshot"]
        contract.require(lease.record["c02_actions"] == actions, "c02_snapshot_action_scope")
        operation = SyntheticProof(lease, trust, execution, plan_path)
        status = "synthetic_release_compared" if route is contract.Route.RELEASE else "synthetic_full_proof_verified"
    try:
        _, schedule = operation.current(include_schedule=True)
    except (OSError, KeyError, ValueError, TypeError) as error:
        raise contract.Refused("c02_synthetic_input_invalid", type(error).__name__) from None
    result = dispatch.Dispatch(
        lease,
        schedule,
        factory=factory,
        independent_identity=operation.current,
        accept_response=operation.accept,
        verify_inputs=getattr(operation, "verify_inputs", None),
    ).run()
    return {"status": status, "route": route.value, "authorized": False, "published": False, "result": result}
