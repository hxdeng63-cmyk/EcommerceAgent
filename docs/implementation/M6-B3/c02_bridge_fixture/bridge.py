"""Offline canonical authority bridge for the dormant C02 proof and attempt code."""
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from checkpoint import Denied, FixturePins, actual_time, bound_scope, digest, fields, hex_value, instant, require, strict, verify_sequence
from full_proof import ProofPins, ReleaseFixturePin, checkpoint_keys, obj_sha


WINDOW_TUPLE = (
    "scope_window_id", "scope_window_offset", "scope_window_n_keys", "scope_window_keys_sha256",
    "scope_window_attempt", "scope_window_max_attempts", "scope_window_reparse_budget",
    "scope_window_deadline_s", "scope_window_predecessor_id",
)
WINDOW_BINDING = (
    "c02_offline_operation", "c02_scope_sha256", "c02_checkpoint_sha256", "c02_checkpoint_sequence",
    "c02_identity_sha256", "c02_store", "c02_prior_window_sha256", "c02_expires", "c02_fixture_root",
    "c02_decision_sha256",
)
PROOF_BINDING = (
    "c02_offline_operation", "c02_proof_plan_sha256", "c02_checkpoint_sha256", "c02_snapshot",
    "c02_max_age_s", "c02_expires", "c02_window_chain_sha256",
)
RELEASE_BINDING = (
    "execution_plan_sha256", "corpus_version", "index_version", "kind", "c02_offline_operation",
    "c02_proof_sha256", "c02_version", "c02_expires", "release_payload_sha256",
    "c02_checkpoint_sha256", "c02_proof_min_at",
)


def read_public_anchor(path):
    """Verify and return the refusal state before any adapter can be constructed."""
    data = strict(Path(path).read_bytes())
    require(data.get("schema") == "m6-root-trust-anchor@1" and data.get("fixture_trust_allowed_in_production") is False,
            "canonical_anchor_invalid")
    for key in ("execution_registry", "release_registry"):
        require(key in data, "canonical_anchor_invalid")
        require(data[key] is None, "canonical_registration_requires_separate_review")
    return {"status": "REFUSED", "code": "registry_not_anchored", "connections_opened": 0, "adapters_built": 0}


class OfflineBridge:
    """Adapt exact fixture registry membership to the existing dormant interfaces.

    Only the canonical loaders and trust classes are reused. Membership is evaluated in a
    synthetic repository that this class cannot redirect to the real repository.
    """

    def __init__(self, modules, fixture_root, anchor, *, now):
        self.root = Path(fixture_root).resolve()
        self.anchor = anchor
        self.now = now
        self.auth = modules["auth"]
        self.execution = modules["exec"]
        self.trust = self.auth.RegistryTrustView(anchor)
        require((self.root / ".c02-synthetic-fixture").is_file(), "fixture_root_required")
        require(anchor.repo.resolve() == self.root and anchor.path.resolve().is_relative_to(self.root), "fixture_anchor_scope")
        require(anchor.anchor_file_sha256 == digest(anchor.path.read_bytes()), "fixture_anchor_pin")
        require(anchor.raw.get("c02_offline_fixture") is True, "fixture_anchor_type")

    def _bound(self, kind, record, fields_required):
        try:
            expected = record["expires_at"]
            bound = record["c02_expires"]
            require(instant(bound) == instant(expected) and actual_time(self.now()) < instant(bound), "expired")
            reg = self.anchor.registry(kind)
            require(reg is not None, "registry_not_anchored")
            record_digest = self.anchor.approve_record(kind, record, now=self.now(), require_tuple_keys=fields_required)
            row = reg["records"][record_digest]
            require(row["expires_at"] == expected, "registry_expiry_mismatch")
        except Exception as exc:
            if isinstance(exc, Denied):
                raise
            raise Denied(getattr(exc, "code", "authority_refused")) from None

    def _grant(self, grant, plan, action):
        try:
            self.trust.approve_grant(grant, plan_sha256=plan["plan_file_sha256"],
                corpus_version=plan["corpus_version"], index_version=plan["index_version"],
                action=action, now=self.now())
        except self.auth.TrustRefused as exc:
            raise Denied(exc.code) from None

    def window_pins(self, grant, plan, batches, scope_raw, checkpoint_raw, store, *, sequence, predecessor_sha256):
        require(grant.get("c02_offline_operation") == "exact_window_attempt", "offline_operation_forbidden")
        require(grant.get("execution_scope") == "window", "window_scope_required")
        self._bound("execution", grant, WINDOW_TUPLE + WINDOW_BINDING)
        scope_sha, checkpoint_sha = digest(scope_raw), digest(checkpoint_raw)
        require(grant.get("c02_scope_sha256") == scope_sha and grant.get("c02_checkpoint_sha256") == checkpoint_sha
                and type(grant.get("c02_checkpoint_sequence")) is int and grant["c02_checkpoint_sequence"] == sequence,
                "checkpoint_tuple_binding")
        require(isinstance(store, (str, Path)), "fixture_store_scope")
        path = Path(store).resolve()
        require(path.is_relative_to(self.root) and grant.get("c02_store") == path.relative_to(self.root).as_posix()
                and grant.get("c02_fixture_root") == self.root.name, "fixture_store_scope")
        decision = grant.get("c02_decision_sha256")
        hex_value(decision)
        pin = FixturePins(scope_sha, checkpoint_sha, sequence, path, decision)
        identity, _, typed = bound_scope(scope_raw, pin)
        attempt = strict(scope_raw)["attempt"]
        for action in typed.actions:
            self._grant(grant, plan, action)
        try:
            sl = self.execution.window_slice(
                plan["plan"], batches, window_id=attempt["window"], offset=attempt["offset"], n_keys=len(attempt["keys"]),
            )
        except self.execution.ExecutionRefused as exc:
            raise Denied(exc.code) from None
        expected = {
            "scope_window_id": sl["window_id"], "scope_window_offset": sl["offset"],
            "scope_window_n_keys": sl["n_keys"], "scope_window_keys_sha256": self.execution.digest(sl["keys"]),
            "scope_window_attempt": attempt["number"],
            "scope_window_predecessor_id": "" if sl["window_id"] == "w000" else f"w{int(sl['window_id'][1:])-1:03d}",
        }
        require(tuple(sl["keys"]) == tuple(attempt["keys"]) and all(grant.get(k) == v for k, v in expected.items()),
                "window_slice_binding")
        keys = set(sl["keys"])
        contents = {
            entry["review_key"]: entry["content_sha256"]
            for batch in batches for entry in batch["entries"] if entry["review_key"] in keys
        }
        require(set(contents) == keys and contents == attempt["origins"], "window_content_binding")
        require(instant(attempt["expires"]) == instant(grant["expires_at"]), "window_expiry_binding")
        require(timedelta(0) < instant(attempt["deadline"]) - instant(attempt["started"]) <=
                timedelta(seconds=grant["scope_window_deadline_s"]), "window_deadline_binding")
        require(grant["scope_window_reparse_budget"] == 0, "fixture_reparse_not_authorized")
        require(grant.get("c02_prior_window_sha256") == predecessor_sha256, "prior_window_binding")
        require((sl["window_id"] == "w000") == (predecessor_sha256 is None), "prior_window_required")
        require(identity["plan"] == plan["plan_file_sha256"] and identity["corpus"] == plan["corpus_version"]
                and identity["index"] == plan["index_version"], "window_identity_binding")
        target = {"db": plan["plan"]["new_db"], "tables": plan["plan"]["tables"]}
        require(grant.get("target") == target and grant.get("dataset_name") == plan["dataset_name"]
                and identity["target"] == obj_sha(target), "window_target_binding")
        require(grant.get("c02_identity_sha256") == obj_sha(identity), "window_identity_binding")
        return pin

    def proof_pins(self, grant, current_plan, proof_plan, checkpoint, *, batches, windows):
        require(grant.get("c02_offline_operation") == "full_fixture_map_proof" and grant.get("execution_scope") == "full",
                "offline_operation_forbidden")
        self._grant(grant, current_plan, "load_index_map")
        self._bound("execution", grant, PROOF_BINDING + ("execution_scope",))
        parsed = strict(proof_plan)
        identity = parsed.get("identity") or {}
        require(identity.get("plan") == current_plan["plan_file_sha256"]
                and identity.get("corpus") == current_plan["corpus_version"]
                and identity.get("index") == current_plan["index_version"], "proof_current_plan_binding")
        require(isinstance(parsed.get("dataset"), dict), "proof_dataset_shape")
        expected_cohort = {**identity, "dataset": parsed["dataset"].get("id")}
        chain_sha, completed_at, content = self._completed_windows(current_plan, batches, windows, expected_cohort=expected_cohort)
        require(chain_sha == grant.get("c02_window_chain_sha256"), "proof_window_chain_unbound")
        entries = parsed.get("entries")
        require(isinstance(entries, list) and len(entries) == len(content), "proof_window_keys")
        submitted = {}
        for entry in entries:
            require(isinstance(entry, dict) and isinstance(entry.get("key"), str), "proof_window_keys")
            key = entry["key"]
            require(key in content and key not in submitted, "proof_window_keys")
            submitted[key] = entry.get("content_sha256")
        require(submitted == content, "proof_window_contents")
        aggregate = strict(checkpoint)
        observed = instant(aggregate.get("observed_at"))
        require(completed_at <= observed <= actual_time(self.now()), "proof_checkpoint_chronology")
        require(aggregate.get("type") == "m6-c02-offline-checkpoint@1" and isinstance(aggregate.get("identity"), dict)
                and all(aggregate["identity"].get(k) == v for k, v in expected_cohort.items()), "proof_checkpoint_identity")
        require(aggregate.get("sequence") == len(windows) and isinstance(aggregate.get("events"), list)
                and len(aggregate["events"]) == len(windows)
                and all(isinstance(event, str) for event in aggregate["events"])
                and len(set(aggregate["events"])) == len(windows), "proof_checkpoint_sequence")
        proof_sha, checkpoint_sha = digest(proof_plan), digest(checkpoint)
        require((proof_sha, checkpoint_sha) == (grant.get("c02_proof_plan_sha256"), grant.get("c02_checkpoint_sha256")), "proof_tuple_binding")
        age = grant.get("c02_max_age_s")
        require(type(age) is int and 1 <= age <= 900, "proof_age_bounds")
        return ProofPins(proof_sha, checkpoint_sha, grant["c02_snapshot"], timedelta(seconds=age))

    def proof_guard(self, grant, current_plan, proof_plan, checkpoint, *, batches, windows, journal, evidence):
        pin = self.proof_pins(grant, current_plan, proof_plan, checkpoint, batches=batches, windows=windows)
        aggregate = strict(checkpoint)
        observed = instant(aggregate["observed_at"])
        completed = instant(strict(windows[-1][2])["observed_at"])
        events = [(digest(raw), strict(raw)) for raw in journal]
        require([sha for sha, _ in events] == aggregate["events"], "proof_checkpoint_journal")
        qualified = verify_sequence(events, aggregate["observations"], evidence, aggregate["identity"], observed_at=observed)
        require(all(state == "applied" and completed <= instant(event["recorded_at"]) <= observed
                    for event, state, _ in qualified), "proof_checkpoint_chronology")
        planned = {entry["key"]: entry for entry in strict(proof_plan)["entries"]}
        checkpoint_keys(qualified, aggregate, planned, observed)
        return self._recheck("execution", grant, pin, not_before=observed, not_after=observed + pin.max_age)

    def _recheck(self, kind, record, pin, *, not_before=None, not_after=None):
        pointer = self.anchor.raw[kind + "_registry"]
        registry = self.root / pointer["path"]
        files = ((self.anchor.path, self.anchor.anchor_file_sha256), (registry, pointer["sha256"]))
        expires = instant(record["expires_at"])

        def current():
            try:
                current = actual_time(self.now())
                require(current < expires, "expired")
                require(not_before is None or current >= not_before, "canonical_clock_chronology")
                require(not_after is None or current < not_after, "canonical_checkpoint_expired")
                for path, expected in files:
                    code = "anchor_changed" if path == self.anchor.path else "registry_sha_mismatch"
                    require(digest(path.read_bytes()) == expected, code)
            except OSError:
                raise Denied("registry_unavailable") from None
            return pin

        return current

    def completed_windows(self, plan, batches, windows):
        return self._completed_windows(plan, batches, windows)[0]

    def _completed_windows(self, plan, batches, windows, *, expected_cohort=None):
        """Replay each separately registry-bound exact slice before granting proof pins."""
        expected = plan["plan"]["windows"]["windows"]
        require(isinstance(windows, list) and len(windows) == len(expected), "window_chain_incomplete")
        seen_events = set()
        predecessor = None
        closed = []
        observed_identity = None
        latest = None
        contents = {}
        for window, item in zip(expected, windows, strict=True):
            grant, scope_raw, cp_raw, journal, evidence, store = item
            cp = strict(cp_raw)
            scope = strict(scope_raw)
            attempt = scope["attempt"]
            require((attempt["window"], attempt["offset"], len(attempt["keys"]))
                    == (window["window_id"], window["offset"], window["n_keys"]), "window_chain_slice")
            identity = scope["identity"]
            if expected_cohort is not None:
                require(all(identity.get(k) == v for k, v in expected_cohort.items()), "proof_window_chain_cohort")
            if observed_identity is None:
                observed_identity = {k: v for k, v in identity.items() if k != "store"}
            require({k: v for k, v in identity.items() if k != "store"} == observed_identity, "window_chain_identity")
            pin = self.window_pins(grant, plan, batches, scope_raw, cp_raw, store,
                                   sequence=len(journal), predecessor_sha256=predecessor)
            require(cp.get("type") == "m6-c02-offline-checkpoint@1" and cp.get("scope_sha256") == pin.scope_sha256
                    and cp.get("identity") == identity and cp.get("origin") == attempt["origin"], "window_chain_checkpoint")
            observed_at = instant(cp["observed_at"])
            started = instant(attempt["started"])
            require((latest is None or latest <= started) and started <= observed_at <= actual_time(self.now()),
                    "window_chain_time")
            latest = observed_at
            events = [(digest(raw), strict(raw)) for raw in journal]
            order = [sha for sha, _ in events]
            require(cp.get("events") == order and type(cp.get("sequence")) is int and cp["sequence"] == len(order)
                    and not seen_events.intersection(order), "window_chain_journal")
            qualifications = verify_sequence(events, cp["observations"], evidence, identity, observed_at=observed_at)
            mapped = set()
            planned_content = attempt["origins"]
            for event, status, _ in qualifications:
                keys = event["keys"]
                require(status == "applied" and event["scope_sha256"] == pin.scope_sha256 and event["run"] == attempt["run"]
                        and event["attempt"] == attempt["number"], "window_chain_outcome")
                require(instant(attempt["started"]) <= instant(event["recorded_at"]) < instant(attempt["deadline"])
                        and instant(event["recorded_at"]) <= observed_at, "window_chain_time")
                require(bool(keys) and all(k in planned_content for k in keys) and keys == sorted(set(keys))
                        and event["content"] == {k: planned_content[k] for k in keys}, "window_chain_keys")
                if event["action"] == "load_index_map":
                    require(not mapped.intersection(keys), "window_chain_keys")
                    mapped.update(keys)
            require(mapped == set(attempt["keys"]) and not mapped.intersection(contents), "window_chain_incomplete")
            contents.update(planned_content)
            seen_events.update(order)
            predecessor = pin.checkpoint_sha256
            closed.append(predecessor)
        return obj_sha(closed), latest, contents

    def release_pin(self, authority, proof, payload):
        require(authority.get("c02_offline_operation") == "fixture_release_compare", "offline_operation_forbidden")
        require(authority.get("kind") == "index", "release_kind_binding")
        try:
            self.trust.approve_authority(authority, now=self.now())
        except self.auth.TrustRefused as exc:
            raise Denied(exc.code) from None
        identity = proof.get("identity")
        require(isinstance(identity, dict) and (authority.get("execution_plan_sha256"), authority.get("corpus_version"),
                authority.get("index_version")) == (identity.get("plan"), identity.get("corpus"), identity.get("index")),
                "release_plan_binding")
        self._bound("release", authority, RELEASE_BINDING)
        require(payload.get("identity") == identity and payload.get("dataset") == proof.get("dataset")
                and payload.get("keys_sha256") == proof.get("keys_sha256"), "release_cohort_binding")
        require(proof.get("type") == "m6-c02-offline-full-proof@1" and proof.get("status") == "verified_unpublished",
                "release_proof_type")
        verified_at = instant(proof.get("verified_at"))
        require(instant(authority.get("c02_proof_min_at")) <= verified_at <= actual_time(self.now()), "release_proof_chronology")
        require(authority.get("c02_checkpoint_sha256") == proof.get("checkpoint_sha256"), "release_checkpoint_binding")
        proof_sha, payload_sha = obj_sha(proof), obj_sha(payload)
        require((proof_sha, payload_sha, payload.get("version")) ==
                (authority.get("c02_proof_sha256"), authority.get("release_payload_sha256"), authority.get("c02_version")),
                "release_tuple_binding")
        return ReleaseFixturePin(proof_sha, payload_sha, authority["c02_version"], authority["expires_at"])

    def release_guard(self, authority, proof, payload):
        pin = self.release_pin(authority, proof, payload)
        return self._recheck("release", authority, pin, not_before=instant(proof["verified_at"]))

    def map_contract(self, grant, plan, attempt, statement, rows):
        """Qualify generated mapping statement and physical fixture row identities."""
        self._grant(grant, plan, "load_index_map")
        self._bound("execution", grant, WINDOW_TUPLE + WINDOW_BINDING + ("c02_map_contract_sha256",))
        require(grant["c02_scope_sha256"] == attempt.pin.scope_sha256
                and grant["c02_checkpoint_sha256"] == attempt.pin.checkpoint_sha256, "map_scope_binding")
        entries = {entry["review_key"]: entry for batch in plan["batches"] for entry in batch["entries"]}
        require(isinstance(rows, list) and rows, "map_rows_shape")
        content = dict(attempt.attempt.origins)
        by_key = {}
        documents, chunks = set(), set()
        for row in rows:
            require(isinstance(row, (list, tuple)) and len(row) == 8 and all(isinstance(v, str) and v for v in row),
                    "map_row_shape")
            index, corpus, key, order, document, chunk, dataset, status = row
            require((index, corpus, dataset, status) == (attempt.identity["index"], attempt.identity["corpus"],
                    attempt.identity["dataset"], "indexed"), "map_row_identity")
            require(key in content and key not in by_key and document not in documents and chunk not in chunks
                    and key in entries and order == entries[key].get("order_id"), "map_row_membership")
            by_key[key] = tuple(row)
            documents.add(document)
            chunks.add(chunk)
        generated = self.execution.build_index_map_plan(plan["plan"], [
            {"review_key": row[2], "order_id": row[3], "doc_id": row[4], "chunk_id": row[5], "dataset_id": row[6]}
            for row in by_key.values()
        ])
        require(statement == generated["insert_sql"] and [tuple(row) for row in rows] == generated["rows"],
                "map_statement_binding")
        require(grant["c02_map_contract_sha256"] == obj_sha({
            "statement": statement, "rows": rows, "content": {key: content[key] for key in by_key},
        }), "map_contract_binding")
        return MapContract(attempt.pin.scope_sha256, statement, tuple(by_key.items()))


@dataclass(frozen=True)
class MapContract:
    scope_sha256: str
    statement: str
    rows: tuple


def guarded_mapper(attempt, underlying, *, contract=None):
    """Use the product writer callback shape and preserve the durable per-key intent."""
    def write(statement, rows):
        require(isinstance(contract, MapContract) and contract.scope_sha256 == attempt.pin.scope_sha256,
                "map_contract_required")
        require(statement == contract.statement, "map_statement_binding")
        require(isinstance(rows, (list, tuple)) and rows, "map_rows_shape")
        approved = dict(contract.rows)
        exact = []
        for row in rows:
            require(isinstance(row, (list, tuple)) and len(row) == 8 and isinstance(row[2], str)
                    and tuple(row) == approved.get(row[2]), "map_row_binding")
            exact.append(tuple(row))
        keys = [row[2] for row in exact]
        require(len(set(keys)) == len(keys), "map_row_membership")
        written = None

        def send(_):
            nonlocal written
            written = underlying(statement, exact)
            require(type(written) is int and written == len(rows), "mapping_outcome_unknown")
            return str(written).encode()

        attempt.dispatch("load_index_map", keys, send)
        return written
    return write


def checked_cli(cli, argv, anchor, make_adapters):
    """Call the unchanged CLI through its existing test-only dependency seam."""
    require(anchor.raw.get("c02_offline_fixture") is True, "fixture_anchor_type")
    require(callable(make_adapters), "fixture_adapter_required")
    return cli.main(argv, _anchor=anchor, _adapters_factory=make_adapters)
