"""Dormant proof comparator. Expects only controlled synthetic read callbacks."""
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from time import monotonic

from checkpoint import ACTIONS, MAX_ATTEMPTS, actual_time, encode, fields, finite_time, hex_value, instant, require, run_id, strict, verify_sequence

N_ACCEPTED = 42687
BATCH_MAX = 2000
PAGE_SIZE = 100


@dataclass(frozen=True)
class ProofPins:
    """Independent fixture verification pins, separate from observed results."""

    plan_sha256: str
    checkpoint_sha256: str
    snapshot: str
    max_age: timedelta


def sha(raw):
    return sha256(raw).hexdigest()


def obj_sha(value):
    return sha(encode(value))


def exact_int(value, expected):
    return type(value) is int and value == expected


def response(read, pin, operation, *args):
    payload = read(operation, *args)
    fields(payload, ("snapshot", "value"))
    require(payload["snapshot"] == pin.snapshot, "snapshot_drift")
    return payload["value"]


def verify_complete(plan_raw, checkpoint_raw, *, journal, evidence, trust, read, now, ticker=monotonic):
    """Read each row and physical document. Return a fixture proof without a release writer."""
    started = actual_time(now())
    start_tick = finite_time(ticker())
    pin = trust()
    require(isinstance(pin, ProofPins), "proof_pin_unavailable")
    require(pin.max_age > timedelta(0) and pin.max_age <= timedelta(seconds=900), "proof_age_bounds")
    run_id(pin.snapshot)
    require(sha(plan_raw) == pin.plan_sha256, "proof_plan_pin")
    plan = strict(plan_raw)
    fields(plan, ("type", "identity", "checkpoint_sha256", "entries", "unresolved", "dataset"))
    identity = plan["identity"]
    fields(identity, ("sources", "corpus", "index", "parent", "target", "plan"))
    for raw in identity.values():
        hex_value(raw)
    require(plan["type"] == "m6-c02-offline-full-proof-plan@1", "proof_plan_type")
    hex_value(pin.checkpoint_sha256)
    require(plan["checkpoint_sha256"] == pin.checkpoint_sha256 and plan["unresolved"] == [], "proof_checkpoint")
    require(sha(checkpoint_raw) == pin.checkpoint_sha256, "proof_checkpoint_pin")
    checkpoint = strict(checkpoint_raw)
    fields(checkpoint, ("type", "sequence", "identity", "origin", "scope_sha256", "events", "observations", "observed_at"))
    require(checkpoint["type"] == "m6-c02-offline-checkpoint@1", "proof_checkpoint")
    observed_at = instant(checkpoint["observed_at"])
    run_id(checkpoint["origin"])
    hex_value(checkpoint["scope_sha256"])
    require(isinstance(checkpoint["identity"], dict) and all(checkpoint["identity"].get(k) == v for k, v in identity.items()), "proof_checkpoint_identity")
    require(isinstance(plan["dataset"], dict) and checkpoint["identity"].get("dataset") == plan["dataset"].get("id"), "proof_checkpoint_identity")
    events = checkpoint["events"]
    require(isinstance(events, list) and events and exact_int(checkpoint["sequence"], len(events)), "proof_checkpoint_sequence")
    for item in events:
        hex_value(item)
    require(len(set(events)) == len(events), "proof_checkpoint_sequence")
    require(isinstance(journal, (list, tuple)) and all(isinstance(raw, bytes) for raw in journal), "proof_checkpoint_journal")
    journal_events = [(sha(raw), strict(raw)) for raw in journal]
    require([value for value, _ in journal_events] == events, "proof_checkpoint_journal")
    observations = checkpoint["observations"]
    require(isinstance(observations, dict) and observations, "proof_checkpoint_observations")
    qualified = verify_sequence(journal_events, observations, evidence, checkpoint["identity"], observed_at=observed_at)
    require(all(status == "applied" for _, status, _ in qualified), "proof_checkpoint_unresolved")
    expected = plan["dataset"]
    fields(expected, ("id", "name", "embedding", "config_sha256"))
    hex_value(expected["config_sha256"])
    for name in ("id", "name"):
        run_id(expected[name])
    entries = plan["entries"]
    require(isinstance(entries, list) and len(entries) == N_ACCEPTED, "proof_cohort_size")
    by_key = {}
    for entry in entries:
        fields(entry, ("key", "order", "name", "body_sha256", "header_sha256", "content_sha256"))
        for name in ("body_sha256", "header_sha256", "content_sha256"):
            hex_value(entry[name])
        for name in ("order", "key", "name"):
            run_id(entry[name])
        require(entry["key"] not in by_key, "duplicate_plan_key")
        by_key[entry["key"]] = entry
    require(list(by_key) == sorted(by_key), "plan_key_order")
    require(len({e["name"] for e in entries}) == N_ACCEPTED, "duplicate_planned_name")
    checkpoint_keys(qualified, checkpoint, by_key, observed_at)
    require(timedelta(0) <= started - observed_at < pin.max_age, "proof_checkpoint_time")
    checkpoint_expires = observed_at + pin.max_age
    proof_expires = started + pin.max_age
    elapsed_budget = min(proof_expires, checkpoint_expires) - started
    latest, latest_tick = started, start_tick

    def assert_scope():
        nonlocal latest, latest_tick
        require(trust() == pin, "proof_pin_changed")
        current, tick = actual_time(now()), finite_time(ticker())
        require(latest <= current and latest_tick <= tick, "proof_time_window")
        require(
            current < checkpoint_expires and current < proof_expires
            and tick - start_tick < elapsed_budget.total_seconds(),
            "refused", detail="proof_deadline_expired",
        )
        latest, latest_tick = current, tick

    def get(operation, *args):
        assert_scope()
        value = response(read, pin, operation, *args)
        assert_scope()
        return value

    def counted(operation, size, *args):
        count = get(operation, *args)
        fields(count, ("rows", "distinct"))
        require(exact_int(count["rows"], size) and exact_int(count["distinct"], size), "physical_total_mismatch")

    def dataset():
        actual = get("dataset", expected["id"])
        fields(actual, ("id", "name", "embedding", "config"))
        require(isinstance(actual["config"], dict), "dataset_config_shape")
        require(all(actual[k] == expected[k] for k in ("id", "name", "embedding"))
                and obj_sha(actual["config"]) == expected["config_sha256"], "dataset_drift")

    dataset()
    all_keys = list(by_key)
    mapped = {}
    texts = []
    for start in range(0, N_ACCEPTED, BATCH_MAX):
        keys = all_keys[start:start + BATCH_MAX]
        scope = {"corpus": identity["corpus"], "index": identity["index"], "parent": identity["parent"], "keys": keys}
        text = get("text_rows", scope)
        mapping = get("mapping_rows", scope)
        for rows, kind in ((text, "text"), (mapping, "mapping")):
            require(isinstance(rows, list) and len(rows) == len(keys), "physical_batch_size")
            require(all(isinstance(row, dict) and isinstance(row.get("key"), str) for row in rows), "physical_row_shape")
            require(sorted(row["key"] for row in rows) == keys, "physical_batch_keys")
            counted(kind + "_batch_total", len(keys), scope)
        for row in text:
            fields(row, ("key", "order", "corpus", "parent", "body"))
            e = by_key[row["key"]]
            require(row["order"] == e["order"] and row["corpus"] == identity["corpus"] and row["parent"] == identity["parent"], "text_lineage")
            require(isinstance(row["body"], str) and sha(row["body"].encode()) == e["body_sha256"], "text_digest")
            texts.append((e["key"], e["body_sha256"]))
        for row in mapping:
            fields(row, ("key", "order", "corpus", "index", "dataset", "document", "chunk", "status"))
            e = by_key[row["key"]]
            require((row["order"], row["corpus"], row["index"], row["dataset"], row["status"])
                    == (e["order"], identity["corpus"], identity["index"], expected["id"], "indexed"), "mapping_lineage")
            run_id(row["document"])
            run_id(row["chunk"])
            mapped[e["key"]] = (row["document"], row["chunk"])
    counted("text_version_total", N_ACCEPTED, identity["corpus"])
    counted("mapping_version_total", N_ACCEPTED, identity["index"], identity["corpus"])
    require(len({doc for doc, _ in mapped.values()}) == N_ACCEPTED, "duplicate_mapped_document")
    require(len({chunk for _, chunk in mapped.values()}) == N_ACCEPTED, "duplicate_mapped_chunk")

    doc_by_id = {document: key for key, (document, _) in mapped.items()}
    seen_docs = set()
    physical = {}
    page_numbers = []
    for page in range(1, N_ACCEPTED // PAGE_SIZE + 2):
        docs = get("documents", expected["id"], page, PAGE_SIZE)
        page_numbers.append(page)
        length = min(PAGE_SIZE, N_ACCEPTED - (page - 1) * PAGE_SIZE)
        require(isinstance(docs, list) and len(docs) == length, "rf_page_size")
        for doc in docs:
            fields(doc, ("id", "name", "dataset", "run", "progress"))
            run_id(doc["id"])
            require(doc["id"] in doc_by_id and doc["id"] not in seen_docs, "rf_inventory")
            seen_docs.add(doc["id"])
            key = doc_by_id[doc["id"]]
            e = by_key[key]
            require(doc["name"] == e["name"] and doc["dataset"] == expected["id"], "rf_identity")
            require(doc["run"] == "DONE" and type(doc["progress"]) in (int, float) and doc["progress"] == 1, "rf_terminal_state")
            chunks = get("chunks", expected["id"], doc["id"], 1, 2)
            require(isinstance(chunks, list) and len(chunks) == 1, "rf_chunk_count")
            chunk = chunks[0]
            fields(chunk, ("id", "document", "text"))
            require(chunk["id"] == mapped[key][1] and chunk["document"] == doc["id"], "rf_chunk_identity")
            content = chunk["text"]
            require(isinstance(content, str) and "\n" in content, "rf_chunk_shape")
            header, body = content.split("\n", 1)
            require((sha(content.encode()), sha(header.encode()), sha(body.encode()))
                    == (e["content_sha256"], e["header_sha256"], e["body_sha256"]), "rf_content_digest")
            physical[key] = (doc["id"], chunk["id"], e["content_sha256"])
    require(seen_docs == set(doc_by_id), "rf_inventory")
    counted("documents_total", N_ACCEPTED, expected["id"])
    dataset()
    result = {
        "type": "m6-c02-offline-full-proof@1", "status": "verified_unpublished",
        "snapshot": pin.snapshot, "proof_plan_sha256": pin.plan_sha256,
        "checkpoint_sha256": pin.checkpoint_sha256, "identity": identity,
        "dataset": expected["id"], "rows": N_ACCEPTED,
        "keys_sha256": obj_sha(list(by_key)), "text_sha256": obj_sha(sorted(texts)),
        "mapping_sha256": obj_sha(mapped), "physical_sha256": obj_sha(physical),
        "documents_pages": page_numbers,
    }
    assert_scope()
    return {**result, "verified_at": latest.isoformat()}


def checkpoint_keys(qualified, checkpoint, planned, observed_at):
    """Qualify action-specific events before acquiring any physical data."""
    seen_keys = {action: set() for action in ACTIONS}
    run = None
    attempt = None
    for event, _, _ in qualified:
        run_id(event["run"])
        require(type(event["attempt"]) is int and 1 <= event["attempt"] <= MAX_ATTEMPTS,
                "refused", detail="proof_checkpoint_attempt")
        if run is None:
            run, attempt = event["run"], event["attempt"]
        require(
            (event["run"], event["attempt"], event["scope_sha256"]) == (run, attempt, checkpoint["scope_sha256"])
            and instant(event["recorded_at"]) <= observed_at,
            "refused", detail="proof_checkpoint_lineage",
        )
        action, keys = event["action"], event["keys"]
        require(1 <= len(keys) <= ACTIONS[action] and all(isinstance(key, str) and key in planned for key in keys),
                "refused", detail="proof_checkpoint_keys")
        require(keys == sorted(set(keys)) and not seen_keys[action].intersection(keys),
                "refused", detail="proof_checkpoint_duplicate_action_key")
        content = event["content"]
        require(isinstance(content, dict) and content == {key: planned[key]["content_sha256"] for key in keys},
                "refused", detail="proof_checkpoint_content")
        seen_keys[action].update(keys)
    require(seen_keys["load_index_map"] == planned.keys(), "refused", detail="proof_checkpoint_coverage")


@dataclass(frozen=True)
class ReleaseFixturePin:
    """Independent synthetic release pin. Rejects execution and checkpoint pins."""

    proof_sha256: str
    payload_sha256: str
    version: str
    expires_at: str


def compare_release(previous_proof, payload, *, release_trust, proof_trust, plan_raw, checkpoint_raw, journal, evidence, read, now):
    """Compare a separate scoped fixture release pin after fresh physical verification."""
    pin = release_trust()
    require(isinstance(pin, ReleaseFixturePin), "release_pin_unavailable")
    hex_value(pin.proof_sha256)
    hex_value(pin.payload_sha256)
    require(isinstance(pin.version, str) and pin.version != "", "release_version_shape")
    require(now() < instant(pin.expires_at), "release_pin_expired")
    require(obj_sha(previous_proof) == pin.proof_sha256 and obj_sha(payload) == pin.payload_sha256, "release_pin_mismatch")
    fields(payload, ("identity", "dataset", "keys_sha256", "version", "proof_sha256"))
    require(payload["version"] == pin.version and payload["proof_sha256"] == pin.proof_sha256, "release_pin_mismatch")
    require(all(payload[k] == previous_proof[k] for k in ("identity", "dataset", "keys_sha256")), "release_proof_binding")
    def current_release_proof_pin():
        require(release_trust() == pin, "release_pin_changed")
        require(actual_time(now()) < instant(pin.expires_at), "release_pin_expired")
        return proof_trust()

    current = verify_complete(plan_raw, checkpoint_raw, journal=journal, evidence=evidence,
                              trust=current_release_proof_pin, read=read, now=now)
    compare = ("identity", "dataset", "proof_plan_sha256", "checkpoint_sha256", "rows", "keys_sha256",
               "text_sha256", "mapping_sha256", "physical_sha256")
    require(all(current[k] == previous_proof[k] for k in compare), "release_readback_drift")
    require(release_trust() == pin and now() < instant(pin.expires_at), "release_pin_changed")
    return {"status": "offline_release_comparison_passed", "version": pin.version, "written": False}
