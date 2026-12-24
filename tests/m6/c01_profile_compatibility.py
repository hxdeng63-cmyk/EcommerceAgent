"""Run with Python and a new scratch path: c01_profile_compatibility.py Temp/c01-replay."""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

CANDIDATE = Path("docs/implementation/M6-B3/candidate_source_r5")
MARKER = ".c01-synthetic-replay"

if len(sys.argv) == 2:
    evidence = Path(sys.argv[1]).resolve()
    evidence.mkdir(parents=True, exist_ok=False)
    REPO = evidence / "repo"
    REPO.mkdir()
    (REPO / MARKER).touch()
    CASE = REPO / "Temp/replay"
    checkout = Path(__file__).resolve().parents[2]
    for rel in (
        "services/m6_review_operator_v2.py",
        "services/m6_authority_v2.py",
        "services/m6_review_metadata_v2.py",
        "services/m6_review_execution_v2.py",
        "services/m6_review_provisioning_v2.py",
        "services/m4_release.py",
        "ops/reviews/m6_execute_cli.py",
    ):
        dest = REPO / CANDIDATE / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(checkout / CANDIDATE / rel, dest)
else:
    assert len(sys.argv) == 6 and sys.argv[3] == "--release"
    REPO = Path(sys.argv[1]).resolve()
    CASE = Path(sys.argv[2]).resolve()
    assert (REPO / MARKER).is_file() and CASE == REPO / "Temp/replay"

SOURCE = REPO / CANDIDATE
EXPIRES = "2050-01-01T00:00:00Z"
ACTIONS = ("load_text", "create_dataset", "upload", "parse", "load_index_map")


def deny_external_wire(event, args):
    if event.startswith("socket."):
        raise RuntimeError("Network I/O is forbidden in C01 replay")
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = Path(os.fsdecode(args[0]))
        if path.name.lower().startswith((".env", "doris514-")):
            raise RuntimeError("Private configuration I/O is forbidden in C01 replay")


sys.addaudithook(deny_external_wire)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


OP = load("c01_operator", SOURCE / "services/m6_review_operator_v2.py")
CLI = load("c01_cli", SOURCE / "ops/reviews/m6_execute_cli.py")
E, P, AUTH, META = OP.EXEC, OP.PROV, OP.AUTH, OP.META


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(AUTH.canonical_bytes(value))
    return E.file_sha256(path)


def read(path):
    return json.loads(path.read_bytes())


def fixture_plan():
    corpus = CASE / "corpus"
    (corpus / "batches").mkdir(parents=True, exist_ok=False)
    records, entries = {}, []
    for i in range(1, 5):
        key = f"rk_0123456789abcdef_{i:06d}"
        order = f"fixture-order-{i}"
        text = f"Synthetic review {i}"
        version = "m4san1_7548f8a6328430b99ff05fe5"
        header = f"review_key={key}|order_id={order}|review_score=5|sanitized_version={version}"
        payload = (header + "\n" + text).encode()
        body_sha = hashlib.sha256(text.encode()).hexdigest()
        records[key] = {
            "review_key": key,
            "order_id": order,
            "review_score": 5,
            "sanitized_version": version,
            "sanitized_text": text,
            "hashes": {"sanitized_text_sha256": body_sha},
        }
        entries.append(
            {
                "review_key": key,
                "order_id": order,
                "header": header,
                "header_sha256": hashlib.sha256(header.encode()).hexdigest(),
                "body_sha256": body_sha,
                "content_sha256": hashlib.sha256(payload).hexdigest(),
                "content_bytes": len(payload),
                "doc_name": f"m6r_{key}",
                "doc_id": None,
                "chunk_id": None,
                "dataset_id": None,
                "status": "pending",
            }
        )
    keys = list(records)
    batch = {
        "batch_index": 0,
        "n_keys": len(keys),
        "keys": keys,
        "key_first": keys[0],
        "key_last": keys[-1],
        "entries": entries,
        "batch_sha256": E.digest(entries),
    }
    write(corpus / "batches/batch_0000.json", batch)
    (corpus / "accepted_keys.txt").write_bytes(("\n".join(keys) + "\n").encode())
    (corpus / "sanitized_reviews.jsonl").write_bytes(
        b"\n".join(AUTH.canonical_bytes(row) for row in records.values()) + b"\n"
    )
    parent_path = CASE / "synthetic-parent.json"
    parent_sha = write(parent_path, {"scope": "synthetic C01 parent"})
    parent = {
        "db": "commerce_dw_cand_g514423729791",
        "data_version": "1" * 64,
        "manifest_path": parent_path.relative_to(REPO).as_posix(),
        "manifest_sha256": parent_sha,
    }
    manifest = {
        "record_type": "m6_review_corpus_manifest",
        "corpus_version": "2" * 64,
        "n_accepted": len(keys),
        "raw_source_data_version": "3" * 64,
        "dw_parent": parent,
        "batches": {"n_batches": 1},
        "accepted_keys_sha256": E.file_sha256(corpus / "accepted_keys.txt"),
        "sanitized_reviews_sha256": E.file_sha256(corpus / "sanitized_reviews.jsonl"),
    }
    write(corpus / "corpus_manifest.json", {**manifest, "manifest_sha256": E.digest(manifest)})
    inputs = E.describe_corpus_inputs(corpus, raw_source_data_version=manifest["raw_source_data_version"])
    identity = {
        "corpus_version": manifest["corpus_version"],
        "index_manifest_sha256": inputs["corpus_manifest_sha256"],
        "dw_parent": parent,
        "dataset_name_planned": META.DATASET_NAME_V2,
        "embedding_model": META.EMBEDDING_MODEL,
        "parser_config": META.PARSER_CONFIG,
        "target": {"db": META.NEW_DB, "text_table": META.TABLE_TEXT, "map_table": META.TABLE_MAP},
    }
    plan = {
        "record_type": "m6_execution_plan@4",
        "corpus_version": manifest["corpus_version"],
        "index_version": E.digest(identity),
        "dataset_name": META.DATASET_NAME_V2,
        "new_db": META.NEW_DB,
        "tables": list(META.TABLES),
        "rf_create_wire_contract": E.RF_CREATE_WIRE_CONTRACT,
        "parser_wire_translation": E.PARSER_WIRE_TRANSLATION,
        "parser_readback_rule": E.PARSER_READBACK_RULE,
        "load": {"batch_size": 2000, "n_batches": 1, "n_rows": len(keys)},
        "index_actions": {"steps": []},
        "index_identity": identity,
        "inputs": inputs,
        "planned_statements": META.planned_statements(),
        "probe": {"keys": E.select_probe_keys([batch]), "n": 3, "rule": E.PROBE_RULE, "batch_index": 0},
        "spot_check": {"seed": "fixture"},
        "live_source_witnesses": {},
        "windows": E.build_windows([batch], window_keys_max=2),
    }
    plan["subplan_digests"] = E.subplan_digests(plan)
    plan_sha = write(CASE / "plan.json", plan)
    origin_sha = write(CASE / "synthetic-origin-plan.json", {**plan, "fixture_origin": "r9 analogue"})
    state = E.load_execution_plan(CASE / "plan.json", expected_file_sha256=plan_sha)
    assert E.verify_plan_inputs(plan, corpus)["n_records"] == len(keys)
    return state, records, [batch], origin_sha


def binding(state, origin_sha):
    plan = state["plan"]
    parent = plan["index_identity"]["dw_parent"]
    target = {"db": plan["new_db"], "tables": plan["tables"]}
    adoption = CASE / "synthetic-initialization.json"
    identity = {k: state[k] for k in ("corpus_version", "index_version")}
    adoption_sha = write(
        adoption,
        {
            **identity,
            "record_type": "m6-owned-initialization@1",
            "authority": "root",
            "status": "owned_initialized_empty_namespace",
            "initialization_complete": True,
            "profiles_owned": True,
            "execution_plan_sha256": origin_sha,
            "target": {
                **target,
                "parent_db": parent["db"],
                "parent_data_version": parent["data_version"],
                "parent_manifest_sha256": parent["manifest_sha256"],
            },
            "users": [{"user": u, "host": AUTH.ACCOUNT_HOST} for u in (AUTH.READER_USER, AUTH.WRITER_USER)],
        },
    )
    path = CASE / "synthetic-profile-compatibility.json"
    sha = write(
        path,
        {
            **identity,
            "record_type": AUTH.COMPAT_RECORD_TYPE,
            "authority": "root",
            "status": AUTH.COMPAT_STATUS,
            "profile_creation_plan_sha256": origin_sha,
            "execution_plan_sha256": state["plan_file_sha256"],
            "owned_initialization_adoption_path": adoption.relative_to(REPO).as_posix(),
            "owned_initialization_adoption_sha256": adoption_sha,
            "target": target,
            "dw_parent": parent,
            "index_identity_sha256": E.digest(plan["index_identity"]),
            **{
                k: plan["inputs"][k]
                for k in ("corpus_manifest_sha256", "accepted_keys_sha256", "sanitized_reviews_sha256")
            },
        },
    )
    return {"profile_plan_binding_path": path.relative_to(REPO).as_posix(), "profile_plan_binding_sha256": sha}


def grant(state, *, window=None, **changes):
    plan = state["plan"]
    record = {
        "record_type": AUTH.GRANT_RECORD_TYPE,
        "authority": "root",
        "stage": "M6-B3",
        "expires_at": EXPIRES,
        "execution_plan_sha256": state["plan_file_sha256"],
        "corpus_version": state["corpus_version"],
        "index_version": state["index_version"],
        "dataset_name": state["dataset_name"],
        "target": {"db": plan["new_db"], "tables": plan["tables"]},
        "execution_scope": "full",
        "allowed_actions": list(ACTIONS),
    }
    if window:
        record.update(
            execution_scope="window",
            allowed_actions=list(ACTIONS[1:]),
            scope_window_id=window["window_id"],
            scope_window_offset=window["offset"],
            scope_window_n_keys=window["n_keys"],
            scope_window_keys_sha256=window["keys_sha256"],
            scope_window_attempt=1,
            scope_window_max_attempts=3,
            scope_window_reparse_budget=1,
            scope_window_deadline_s=60,
            scope_window_predecessor_id="" if window["window_id"] == "w000" else "w000",
        )
    return {**record, **changes}


def anchor(label, permits=(), authority=None):
    def registry(kind, records, bound):
        path = REPO / "docs/implementation/runtime" / f"c01-{CASE.name}-{label}-{kind}.json"
        body = [
            {
                "sha256": P.digest(record),
                "tuple": {k: record[k] for k in bound if k in record},
                "allowed_actions": record.get("allowed_actions", []),
                "expires_at": record["expires_at"],
            }
            for record in records
        ]
        sha = write(path, {"record_type": f"m6-{kind}-registry@1", "records": body})
        return {"path": path.relative_to(REPO).as_posix(), "sha256": sha}

    ident = ("execution_plan_sha256", "corpus_version", "index_version")
    path = CASE / f"{label}-synthetic-anchor.json"
    write(
        path,
        {
            "schema": P.ANCHOR_SCHEMA,
            "issuer": "root",
            "stage": "M6-B3",
            "trusted_repository_root": str(REPO),
            "fixture_trust_allowed_in_production": False,
            "execution_registry": registry(
                "execution", permits, ident + AUTH.SCOPE_KEYS + AUTH.WINDOW_KEYS + AUTH.PROFILE_PLAN_KEYS
            ),
            "release_registry": registry("release", [authority], ident + ("release_payload_sha256",))
            if authority
            else None,
        },
    )
    return P.load_root_anchor(anchor_path=path)


class Db:
    cols = {
        META.TABLE_TEXT: (
            "corpus_version",
            "review_key",
            "sanitized_text",
            "sanitized_version",
            "text_sha256",
            "source_data_version",
            "dw_parent_data_version",
            "batch_index",
        ),
        META.TABLE_MAP: (
            "index_version",
            "corpus_version",
            "review_key",
            "order_id",
            "doc_id",
            "chunk_id",
            "dataset_id",
            "status",
        ),
    }

    def __init__(self, plan, snapshot=None):
        self.plan = plan
        self.rows = snapshot if snapshot is not None else {t: {} for t in self.cols}
        self.events = []

    def connect(self, **kwargs):
        user = kwargs["user"]
        assert user in (META.READER_USER, META.WRITER_USER)
        assert kwargs["host"] == "127.0.0.1" and kwargs["port"] == META.PORT
        role = "reader" if user == META.READER_USER else "writer"
        self.events.append(["connect", role])
        db = self

        class Cursor:
            def execute(self, sql, args):
                assert role == "reader" and sql.startswith("SELECT ") and sql.count("%s") == len(args)
                target = re.findall(r"`([^`]+)`\.`([^`]+)`", sql)
                assert len(target) == 1 and target[0][0] == db.plan["new_db"] and target[0][1] in db.cols
                table = target[0][1]
                versions = (
                    [db.plan["corpus_version"]]
                    if table == META.TABLE_TEXT
                    else [db.plan["index_version"], db.plan["corpus_version"]]
                )
                assert args[: len(versions)] == versions
                keys = set(args[len(versions) :])
                assert bool(keys) == ("review_key IN" in sql)
                rows = [db.rows[table][key] for key in sorted(db.rows[table]) if key in keys or not keys]
                if sql.startswith("SELECT COUNT(*) AS n, COUNT(DISTINCT review_key) AS nd"):
                    self.result = [{"n": len(rows), "nd": len(rows)}]
                else:
                    fields = sql[7 : sql.index(" FROM")].split(", ")
                    self.result = [{k: r[k] for k in fields} for r in rows]
                db.events.append(["select", table, len(args)])

            def executemany(self, sql, rows):
                assert role == "writer" and sql.startswith("INSERT INTO ") and sql.count("%s") == 8
                target = re.findall(r"`([^`]+)`\.`([^`]+)`", sql)
                assert len(target) == 1 and target[0][0] == db.plan["new_db"] and target[0][1] in db.cols
                table = target[0][1]
                for values in rows:
                    row = dict(zip(db.cols[table], values, strict=True))
                    assert row["corpus_version"] == db.plan["corpus_version"]
                    if table == META.TABLE_MAP:
                        assert row["index_version"] == db.plan["index_version"]
                    db.rows[table][row["review_key"]] = row
                self.rowcount = len(rows)
                db.events.append(["insert", table, self.rowcount])

            def fetchall(self):
                return self.result

        def cursor(dictionary=False):
            assert dictionary == (role == "reader")
            return Cursor()

        return SimpleNamespace(
            cursor=cursor,
            commit=lambda: self.events.append(["commit", role]),
            close=lambda: self.events.append(["close", role]),
        )


class Rf(OP.RfPort):
    def __init__(self):
        super().__init__(None)
        self.ds = None
        self.docs = {}
        self.events = []

    def list_datasets(self, *, page, page_size):
        self.events.append("list_datasets")
        return [self.ds] if page == 1 and self.ds is not None else []

    def create_dataset(self, *, name, embedding_model, chunk_method, permission, parser_config, wire_contract):
        assert (
            self.ds is None
            and chunk_method == "naive"
            and permission == "me"
            and wire_contract == E.RF_CREATE_WIRE_CONTRACT
        )
        self.events.append("create_dataset")
        self.ds = SimpleNamespace(id="1" * 32, name=name, embedding_model=embedding_model)
        self.parser_config = {
            "GeneralChunker:SixApplesFall": {
                "overlapped_percent": 0,
                "children_delimiters": [],
                **parser_config["GeneralChunker:SixApplesFall"],
            },
            "Extractor:AutoExtractDefault": {
                "keywords": {"top_n": 0},
                "questions": {"top_n": 0},
                "tags": {"top_n": 0},
                "summary": {"enabled": False},
                "metadata": {"enabled": False},
            },
        }
        return self.ds

    def dataset_config(self, dataset_id):
        assert dataset_id == self.ds.id
        return {"parser_id": "general", "parser_config": self.parser_config}

    def dataset(self, dataset_id):
        assert dataset_id == self.ds.id
        return self.ds

    def upload(self, ds, items):
        assert ds is self.ds
        self.events.append("upload")
        result = []
        for item in items:
            doc_id = f"{len(self.docs) + 1:032x}"
            assert item["display_name"] not in {d.name for d in self.docs.values()}
            doc = SimpleNamespace(
                id=doc_id,
                name=item["display_name"],
                run="0",
                progress=0.0,
                chunk_count=0,
                content=item["blob"].decode(),
            )
            self.docs[doc_id] = doc
            result.append(doc)
        return result

    def list_documents(self, ds, *, page, page_size):
        assert ds is self.ds
        return list(self.docs.values())[(page - 1) * page_size : page * page_size]

    def async_parse(self, ds, ids):
        assert ds is self.ds
        self.events.append("parse")
        for doc_id in ids:
            self.docs[doc_id].run = "DONE"
            self.docs[doc_id].progress = 1.0
            self.docs[doc_id].chunk_count = 1

    def list_chunks(self, doc, *, page, page_size):
        return [SimpleNamespace(id="chunk-" + doc.id, content=doc.content)] if page == 1 and doc.run == "DONE" else []


@contextmanager
def adapters(state, out, db, profile_sha, *, rf=None, operator=OP):
    meta = operator.META
    plan = state["plan"]
    real_profile_loader = meta.load_m6_profile
    profile_events = []

    def profile(kind):
        plan_sha = profile_sha[kind] if isinstance(profile_sha, dict) else profile_sha
        return json.loads(
            operator.PROV.profile_body(
                kind,
                user=meta.READER_USER if kind == "reader" else meta.WRITER_USER,
                password="synthetic-only-fixture-credential",
                host="127.0.0.1",
                port=meta.PORT,
                account_host=meta.ACCOUNT_HOST,
                target=operator.PROV.profile_target(plan["index_identity"]["dw_parent"]),
                plan_sha256=plan_sha,
            )
        )

    def check_profile(path, *, kind, repo, expected_plan_sha256, parent):
        assert repo == REPO and parent == plan["index_identity"]["dw_parent"]
        event = {"role": kind, "requested_plan_sha256": expected_plan_sha256, "result": "ok"}
        profile_events.append(event)
        try:
            return real_profile_loader(
                path,
                kind=kind,
                repo=repo,
                expected_plan_sha256=expected_plan_sha256,
                parent=parent,
                store=SimpleNamespace(read=profile),
            )
        except meta.MetadataRefused as exc:
            event["result"] = exc.code
            raise

    import mysql.connector

    with patch.object(meta, "load_m6_profile", check_profile), patch.object(mysql.connector, "connect", db.connect):
        adapter = operator.production_adapters(
            repo=REPO,
            plan=plan,
            plan_file_sha256=state["plan_file_sha256"],
            receipt_dir=out / "receipts",
            profile_base=CASE / "unused-profile-root",
        )
        adapter.admin_exec = None
        adapter.rf = rf
        adapter.sleep = lambda _: None
        try:
            yield adapter, profile_events
        finally:
            adapter.receipt_store.close()


def observe(call):
    try:
        result = call()
    except (OP.OperatorRefused, AUTH.TrustRefused) as exc:
        return {"code": exc.code, "detail": exc.detail}
    return {
        k: result[k]
        for k in ("status", "verified", "n_rows", "n_mapped", "physical_full_proof", "release_version")
        if k in result
    }


def report(name, result, profiles=(), db=(), rf=()):
    print(
        json.dumps(
            {
                "case": name,
                "pid": os.getpid(),
                "result": result,
                "profiles": list(profiles),
                "db": list(db),
                "rf": list(rf),
            },
            sort_keys=True,
        ),
        flush=True,
    )


def release_authority(state, adapter):
    plan = state["plan"]
    records = adapter.receipt_store.list("doc_chunked")
    payload = E.release_payload(
        corpus_version=state["corpus_version"],
        index_version=state["index_version"],
        dw_parent=plan["index_identity"]["dw_parent"],
        dataset_id=records[0]["dataset_id"],
        doc_map={r["review_key"]: r["doc_id"] for r in records},
        chunk_map={r["review_key"]: r["chunk_id"] for r in records},
        metadata_binding={
            "db": plan["new_db"],
            "map_table": META.TABLE_MAP,
            "rows": len(records),
            "index_version": state["index_version"],
        },
        source_binding={
            **{
                k: plan["inputs"][k]
                for k in (
                    "corpus_manifest_sha256",
                    "accepted_keys_sha256",
                    "sanitized_reviews_sha256",
                    "raw_source_data_version",
                )
            },
            "index_identity_sha256": E.digest(plan["index_identity"]),
            "execution_plan_sha256": state["plan_file_sha256"],
        },
    )
    record = grant(state)
    del record["execution_scope"], record["allowed_actions"]
    return {
        **record,
        "record_type": AUTH.AUTHORITY_RECORD_TYPE,
        "kind": "index",
        "release_payload_sha256": E.release_payload_digest(payload),
    }


def child(profile_sha, label):
    authority_path = CASE / "release-authority.json"
    root = P.load_root_anchor(anchor_path=CASE / "release-synthetic-anchor.json")
    argv = [
        "release",
        "--plan",
        str(CASE / "plan.json"),
        "--corpus-dir",
        str(CASE / "corpus"),
        "--authority",
        str(authority_path),
        "--out-dir",
        str(CASE / "chain"),
        "--release-dir",
        str(CASE / label),
    ]
    modules = CLI.modules()
    operator = modules["op"]
    with patch.object(CLI, "modules", return_value=modules):
        with ExitStack() as stack:

            def factory(st, out):
                db = Db(st["plan"], read(CASE / "snapshot.json"))
                adapter, profiles = stack.enter_context(adapters(st, out, db, profile_sha, operator=operator))
                stack.callback(lambda: report(label, {}, profiles, db.events))
                return adapter

            return CLI.main(argv, _anchor=root, _adapters_factory=factory)


def main():
    st, records, batches, origin = fixture_plan()
    current = st["plan_file_sha256"]
    pair = binding(st, origin)
    full = grant(st, **pair)
    plain_full = grant(st)
    windows = [E.window_slice(st["plan"], batches, window_id=w) for w in ("w000", "w001")]
    window_grants = [grant(st, window=w) for w in windows]
    restricted = grant(st, window=windows[0], **pair)
    wrong = {"db": META.NEW_DB, "tables": [META.TABLE_TEXT, "synthetic_wrong_table"]}
    wrong_target = {**window_grants[0], "target": wrong}
    wrong_pair = {**restricted, "target": wrong}
    wrong_full = {**full, "target": wrong}
    expired = {**full, "expires_at": "2000-01-01T00:00:00Z"}
    unregistered = {**full, "synthetic_unregistered": True}
    wrong_version = {**full, "index_version": "f" * 64}
    invalid_adoption = {
        **full,
        "owned_partial_probe_adoption_path": "Temp/replay/absent-adoption.json",
        "owned_partial_probe_adoption_sha256": "9" * 64,
    }
    permits = [
        full,
        plain_full,
        *window_grants,
        restricted,
        wrong_target,
        wrong_pair,
        wrong_full,
        expired,
        wrong_version,
        invalid_adoption,
    ]
    fixture_anchor = anchor("execute", permits)

    def load_full(op, permit):
        return op.load(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=records)

    def run_window(op, permit, window):
        return op.index(
            plan_state=st, permit=permit, stage="window", batches=batches, records_by_key=records, window=window
        )

    controls = [
        ("full_old_with_binding", full, None, "all_loaded_unpublished"),
        ("full_old_without_binding", plain_full, None, "stopped_PLAN_SHA_MISMATCH"),
        ("full_wrong_target", wrong_full, None, "permit_plan_mismatch"),
        ("full_wrong_version", wrong_version, None, "permit_plan_mismatch"),
        ("full_expired", expired, None, "expired"),
        ("full_unregistered", unregistered, None, "record_not_approved"),
        ("window_old_with_binding", restricted, windows[0], "profile_plan_binding_scope_forbidden"),
        ("window_old_without_binding", window_grants[0], windows[0], "PLAN_SHA_MISMATCH"),
        ("window_wrong_target_with_binding", wrong_pair, windows[0], "profile_plan_binding_scope_forbidden"),
        ("window_wrong_target_without_binding", wrong_target, windows[0], "permit_plan_mismatch"),
    ]
    for label, permit, window, expected in controls:
        db, rf = Db(st["plan"]), Rf()
        with adapters(st, CASE / label, db, origin, rf=rf) as (adapter, profiles):
            op = OP.Operator(adapters=adapter, anchor=fixture_anchor)
            result = observe(
                lambda _op=op, _p=permit, _w=window: load_full(_op, _p) if _w is None else run_window(_op, _p, _w)
            )
            report(label, result, profiles, db.events, rf.events)
            assert result.get("code", result.get("status")) == expected, (label, expected, result)
            if expected in {
                "permit_plan_mismatch",
                "profile_plan_binding_scope_forbidden",
                "expired",
                "record_not_approved",
            }:
                assert not profiles and not db.events and not rf.events
            if label == "window_old_without_binding":
                assert profiles == [{"role": "reader", "requested_plan_sha256": current, "result": "PLAN_SHA_MISMATCH"}]
                assert not db.events and not rf.events and not adapter.receipt_store.list("window_attempt_opened")

    db, rf = Db(st["plan"]), Rf()
    with adapters(st, CASE / "window_stale_writer", db, {"reader": current, "writer": origin}, rf=rf) as (
        adapter,
        profiles,
    ):
        op = OP.Operator(adapters=adapter, anchor=fixture_anchor)
        result = observe(lambda: run_window(op, window_grants[0], windows[0]))
        report("window_stale_writer", result, profiles, db.events, rf.events)
        assert result["code"] == "PLAN_SHA_MISMATCH"
        assert [(p["role"], p["requested_plan_sha256"], p["result"]) for p in profiles] == [
            ("reader", current, "ok"),
            ("writer", current, "PLAN_SHA_MISMATCH"),
        ]
        assert not db.events and not rf.events and not adapter.receipt_store.list("window_attempt_opened")

    db, rf = Db(st["plan"]), Rf()
    profile_shas = {"reader": current, "writer": current}
    parse = rf.async_parse

    def parse_then_rotate_writer(dataset, ids):
        parse(dataset, ids)
        profile_shas["writer"] = origin

    rf.async_parse = parse_then_rotate_writer
    with adapters(st, CASE / "window_writer_rotated", db, profile_shas, rf=rf) as (adapter, profiles):
        op = OP.Operator(adapters=adapter, anchor=fixture_anchor)
        result = observe(lambda: run_window(op, window_grants[0], windows[0]))
        report("window_writer_rotated_after_preflight", result, profiles, db.events, rf.events)
        assert result["code"] == "stopped_PLAN_SHA_MISMATCH"
        assert [(p["role"], p["result"]) for p in profiles if p["role"] == "writer"] == [
            ("writer", "ok"),
            ("writer", "PLAN_SHA_MISMATCH"),
        ]
        assert all(event[1] != "writer" for event in db.events)

    for label, first in (("after_bound_full", full), ("after_rejected_adoption", invalid_adoption)):
        db, rf = Db(st["plan"]), Rf()
        with adapters(st, CASE / label, db, origin, rf=rf) as (adapter, profiles):
            op = OP.Operator(adapters=adapter, anchor=fixture_anchor)
            result = observe(lambda _op=op, _first=first: load_full(_op, _first))
            report(label, result, profiles, db.events, rf.events)
            if first is full:
                assert result["status"] == "all_loaded_unpublished"
            else:
                assert result["code"] == "owned_partial_probe_missing"
                assert not profiles and not db.events
            shared = OP.Operator(adapters=adapter, anchor=fixture_anchor)
            checks = (
                ("same_operator_full", lambda _op=op: load_full(_op, plain_full), "stopped_PLAN_SHA_MISMATCH"),
                ("shared_adapter_full", lambda _s=shared: load_full(_s, plain_full), "stopped_PLAN_SHA_MISMATCH"),
                (
                    "same_operator_window",
                    lambda _op=op: run_window(_op, window_grants[0], windows[0]),
                    "PLAN_SHA_MISMATCH",
                ),
                (
                    "shared_adapter_window",
                    lambda _s=shared: run_window(_s, window_grants[0], windows[0]),
                    "PLAN_SHA_MISMATCH",
                ),
            )
            for name, call, expected in checks:
                profiles.clear()
                db.events.clear()
                result = observe(call)
                report(label + "_" + name, result, profiles, db.events, rf.events)
                assert result["code"] == expected and profiles[0]["requested_plan_sha256"] == current
                assert not db.events and not rf.events

    db = Db(st["plan"])
    with adapters(st, CASE / "concurrent", db, origin) as (adapter, profiles):
        barrier = Barrier(2, timeout=5)

        def simultaneous_reader(permit):
            op = OP.Operator(adapters=adapter, anchor=fixture_anchor)
            _, creation_plan_sha = op._permit(st, permit, "load_text", stage="full", n_keys=len(records))
            _, reader = adapter.metadata_executors(creation_plan_sha)
            barrier.wait()
            sql = E.build_load_plan(st["plan"], batches, records)["batches"][0]["readback_sql"]
            try:
                return reader(sql, [st["corpus_version"], *sorted(records)])
            except OP.OperatorRefused as exc:
                return exc.code

        with ThreadPoolExecutor(max_workers=2) as threads:
            bound = threads.submit(simultaneous_reader, full)
            unbound = threads.submit(simultaneous_reader, plain_full)
            assert bound.result() == [] and unbound.result() == "PLAN_SHA_MISMATCH"
        report("concurrent_readers", {"status": "isolated"}, profiles, db.events)
        assert sorted(p["requested_plan_sha256"] for p in profiles) == sorted((current, origin))

    db, rf = Db(st["plan"]), Rf()
    with adapters(st, CASE / "chain", db, current, rf=rf) as (adapter, profiles):
        op = OP.Operator(adapters=adapter, anchor=fixture_anchor)
        load_full(op, plain_full)
        for permit, window in zip(window_grants, windows, strict=True):
            result = run_window(op, permit, window)
            assert result["status"] == "indexed_unpublished" and result["n_mapped"] == 2
            report(
                f"window_current_{window['window_id']}",
                {"status": result["status"], "n_mapped": result["n_mapped"]},
                profiles,
                db.events,
                rf.events,
            )
        authority = release_authority(st, adapter)
        write(CASE / "release-authority.json", authority)
        write(CASE / "snapshot.json", db.rows)
    release_anchor = anchor("release", [full, plain_full], authority)

    for mode, profile, permit in (("current", current, plain_full), ("old", origin, full)):
        db = Db(st["plan"], read(CASE / "snapshot.json"))
        with adapters(st, CASE / "chain", db, profile) as (adapter, profiles):
            op = OP.Operator(adapters=adapter, anchor=release_anchor)
            proof = observe(lambda _op=op, _p=permit: _op.prove_full(plan_state=st, permit=_p, batches=batches))
            report(f"prove_full_{mode}", proof, profiles, db.events)
            assert proof == {"status": "proved_unpublished", "n_rows": 4, "verified": True}
            op.bind_entries(batches)
            profiles.clear()
            db.events.clear()
            published = observe(
                lambda _op=op, _m=mode: _op.release(
                    plan_state=st, authority=authority, release_root=CASE / f"same-{_m}"
                )
            )
            report(f"same_adapter_release_{mode}", published, profiles, db.events)
            if mode == "current":
                assert published["status"] == "published"
                assert [c[-1] for c in db.events if c[0] == "select"] == [6, 6, 2]
            else:
                assert published["code"] == "PLAN_SHA_MISMATCH"
                assert profiles == [{"role": "reader", "requested_plan_sha256": current, "result": "PLAN_SHA_MISMATCH"}]
                assert not db.events and not (CASE / "same-old").exists()
        argv = [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            str(Path(__file__).resolve()),
            str(REPO),
            str(CASE),
            "--release",
            profile,
            f"fresh-{mode}",
        ]
        with subprocess.Popen(argv, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
            stdout, stderr = process.communicate(timeout=30)
        (CASE / f"fresh-{mode}.stdout.jsonl").write_bytes(stdout)
        (CASE / f"fresh-{mode}.stderr.log").write_bytes(stderr)
        report(
            f"fresh_cli_{mode}",
            {
                "child_pid": process.pid,
                "exit_code": process.returncode,
                "argv": argv,
                "stdout": stdout.decode(),
                "stderr": stderr.decode(),
            },
        )
        assert process.returncode == (0 if mode == "current" else 2)
        cli_result = json.loads(stdout.splitlines()[0])
        if mode == "current":
            assert cli_result["result"]["release_version"] == published["release_version"]
        else:
            assert cli_result["code"] == "PLAN_SHA_MISMATCH"
            cli_events = json.loads(stdout.splitlines()[1])
            assert cli_events["profiles"] == [
                {"role": "reader", "requested_plan_sha256": current, "result": "PLAN_SHA_MISMATCH"}
            ]
            assert not cli_events["db"] and not (CASE / "fresh-old").exists()
            receipts = OP.FileReceiptStore(CASE / "chain" / "receipts").list("published")
            assert len(receipts) == 2 and all(r["release_version"] == receipts[0]["release_version"] for r in receipts)


if __name__ == "__main__":
    if len(sys.argv) > 3:
        sys.exit(child(sys.argv[4], sys.argv[5]))
    main()
