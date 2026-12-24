"""Synthetic transport and canonical registry replay against the unchanged operator and CLI."""
import ast
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
C02 = ROOT / "docs/implementation/M6-B3/c02_offline"
sys.path.insert(0, str(C02))
sys.path.insert(0, str(HERE))
from bridge import OfflineBridge, PROOF_BINDING, RELEASE_BINDING, WINDOW_BINDING, WINDOW_TUPLE, checked_cli, guarded_mapper, read_public_anchor
from checkpoint import Denied, FixtureAttempt, IDENTITY_DIGESTS, Journal, digest, encode, strict
from full_proof import compare_release, obj_sha, verify_complete
from run_replay import forbid_network
from test_full_proof import CorpusFixture

sys.addaudithook(forbid_network)
STAGE2 = "458121730d189854ef4ebfb9459e693463a76aa6963bd05099a455ee7ef18a21"
ULTRA = "8ddeb777676bd63bd502dd11b29aab79685f8fef420b2f75f1ffe80edf7a7d7c"
PIN_UNSIGNED = "6d64678aef4a5421217cb053c64bd3929df2a857ca872d796cce798dc14cfaaf"
NOW = datetime(2028, 1, 1, tzinfo=timezone.utc)
EXP = NOW + timedelta(minutes=20)


def load_fixture():
    import tempfile

    scratch = Path(tempfile.mkdtemp(prefix="resume-", dir=HERE)) / "c01"
    driver = ROOT / "tests/m6/c01_profile_compatibility.py"
    spec = spec_from_file_location("c02_replay_support", driver)
    mod = module_from_spec(spec)
    sys.modules[spec.name] = mod
    with patch.object(sys, "argv", [str(driver), str(scratch)]):
        spec.loader.exec_module(mod)
    return mod


F = load_fixture()
M = F.CLI.modules()
(F.REPO / ".c02-synthetic-fixture").touch()


def current_utc():
    return NOW


def make_anchor(label, execution=(), release=(), *, omit=()):
    runtime = F.REPO / "docs/implementation/runtime"
    root = {"schema": F.P.ANCHOR_SCHEMA, "issuer": "root", "stage": "M6-B3",
            "trusted_repository_root": str(F.REPO), "fixture_trust_allowed_in_production": False, "c02_offline_fixture": True}
    for kind, records in (("execution", execution), ("release", release)):
        root[kind + "_registry"] = None
        if not records:
            continue
        rows = []
        for rec in records:
            fixed = set(("execution_plan_sha256", "corpus_version", "index_version", "execution_scope"))
            extras = set(WINDOW_TUPLE + WINDOW_BINDING + PROOF_BINDING + RELEASE_BINDING + F.AUTH.SCOPE_KEYS + F.AUTH.PROFILE_PLAN_KEYS)
            extras.add("c02_map_contract_sha256")
            keys = (fixed | extras) - set(omit)
            rows.append({"sha256": F.P.digest(rec), "tuple": {k: rec[k] for k in rec if k in keys},
                         "allowed_actions": rec.get("allowed_actions", []), "expires_at": rec["expires_at"]})
        registry = runtime / f"{label}-{kind}.json"
        raw_sha = F.write(registry, {"record_type": f"m6-{kind}-registry@1", "records": rows})
        root[kind + "_registry"] = {"path": registry.relative_to(F.REPO).as_posix(), "sha256": raw_sha}
    anchor = F.CASE / f"{label}-fixture-anchor.json"
    F.write(anchor, root)
    return F.P.load_root_anchor(anchor_path=anchor)


def execute(argv, anchor, factory):
    result = io.StringIO()
    with patch.object(F.CLI, "modules", return_value=M), patch.object(F.CLI, "AUTCLOCK", current_utc), redirect_stdout(result):
        code = checked_cli(F.CLI, argv, anchor, factory)
    return code, json.loads(result.getvalue())


def text_exec(db, statement, values, *, writer):
    user = F.META.WRITER_USER if writer else F.META.READER_USER
    fake_connection = db.connect(user=user, host="127.0.0.1", port=F.META.PORT)
    cursor = fake_connection.cursor(dictionary=not writer)
    try:
        if writer:
            cursor.executemany(statement, values)
            fake_connection.commit()
            return cursor.rowcount
        cursor.execute(statement, values)
        return cursor.fetchall()
    finally:
        fake_connection.close()


def scope_pair(st, sl, store, origins, *, origin, seal, run, deadline, prior_scope=None, dataset="1" * 32, started=NOW):
    store.joinpath("journal").mkdir(parents=True)
    store.joinpath("seal.json").write_bytes(seal)
    identity = {key: digest(key.encode()) for key in IDENTITY_DIGESTS}
    identity.update(plan=st["plan_file_sha256"], index=st["index_version"], corpus=st["corpus_version"],
                    target=obj_sha({"db": st["plan"]["new_db"], "tables": st["plan"]["tables"]}),
                    store=digest(seal), dataset=dataset)
    attempt = {
        "origin": origin, "run": run, "number": 1,
        "window": sl["window_id"], "offset": sl["offset"], "keys": sl["keys"], "origins": origins,
        "actions": ["load_index_map"], "started": started.isoformat(), "deadline": deadline.isoformat(), "expires": EXP.isoformat(),
    }
    scope = encode({"type": "m6-c02-offline-attempt@1", "decision_sha256": ULTRA, "identity": identity,
                    "prior_scope_sha256": prior_scope, "attempt": attempt})
    return identity, scope


def snapshot(scope, events, status=None, *, observed=NOW):
    record = strict(scope)
    identity = record["identity"]
    observations, evidence = {}, {}
    for raw in events:
        entry = strict(raw)
        if entry["kind"] != "intent" or status is None:
            continue
        sha = digest(raw)
        witness = encode({"type": "m6-c02-offline-observation@1", "identity": identity, "event_sha256": sha,
                          "state": status, "observed_after_dispatch": True})
        evidence[digest(witness)] = witness
        observations[sha] = {"source": "independent_fixture_readback", "state": status, "evidence_sha256": digest(witness)}
    return encode({
        "type": "m6-c02-offline-checkpoint@1", "sequence": len(events), "identity": identity,
        "origin": record["attempt"]["origin"], "scope_sha256": digest(scope), "observed_at": observed.isoformat(),
        "events": [digest(raw) for raw in events], "observations": observations,
    }), evidence


def attempt_grant(st, sl, store, scope, cp, prior):
    return F.grant(st, window=sl, expires_at=EXP.isoformat(), scope_window_reparse_budget=0,
                   scope_window_predecessor_id="" if sl["window_id"] == "w000" else f"w{int(sl['window_id'][1:])-1:03d}",
                   c02_offline_operation="exact_window_attempt", c02_scope_sha256=digest(scope), c02_checkpoint_sha256=digest(cp),
                   c02_checkpoint_sequence=strict(cp)["sequence"], c02_identity_sha256=obj_sha(strict(scope)["identity"]),
                   c02_store=store.relative_to(F.REPO).as_posix(), c02_prior_window_sha256=prior, c02_expires=EXP.isoformat(),
                   c02_fixture_root=F.REPO.name, c02_decision_sha256=ULTRA)


class BridgeReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state, cls.records, cls.batches, _ = F.fixture_plan()
        cls.out = F.CASE / "product-output"
        cls.replay = 0

    def label(self):
        self.__class__.replay += 1
        return f"stage3-{self.replay:02d}"

    def args(self, cmd, grant_path=None, extra=(), *, authority=False):
        shared = ["--plan", str(F.CASE / "plan.json"), "--corpus-dir", str(F.CASE / "corpus"), "--out-dir", str(self.out)]
        if grant_path is not None:
            shared += ["--authority" if authority else "--grant", str(grant_path)]
        return [cmd, *shared, *extra]

    def record_file(self, rec):
        path = F.CASE / f"{self.label()}-record.json"
        F.write(path, rec)
        return path

    def test_committed_public_anchor_and_imported_cli_refuse_before_adapter(self):
        public = ROOT / "docs/implementation/runtime/M6-B3_ROOT_TRUST_ANCHOR.json"
        refusal = read_public_anchor(public)
        actual = strict(public.read_bytes())
        path = public.resolve()
        anchor = F.P.RootAnchor(actual, ROOT, path, anchor_file_sha256=digest(path.read_bytes()))
        self.assertEqual(refusal, {"status": "REFUSED", "code": "registry_not_anchored", "connections_opened": 0, "adapters_built": 0})
        for cmd in ("index", "prove-full", "release"):
            out = io.StringIO()
            with patch.object(F.CLI, "modules", return_value=M), redirect_stdout(out):
                code = F.CLI.main(self.args(cmd), _anchor=anchor, _adapters_factory=lambda *_: self.fail("factory reached"))
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(out.getvalue())["code"], "registry_not_anchored")

    def test_actual_unsigned_envelope_refused_by_cli_and_direct_dispatcher(self):
        source = ROOT / "Temp/C02/unsigned-package.json"
        if not source.is_file():
            self.skipTest("exact unsigned envelope is an external public evidence input")
        raw = source.read_bytes()
        self.assertEqual(digest(raw), PIN_UNSIGNED)
        dest = F.REPO / "docs/unsigned-c02-package.json"
        dest.write_bytes(raw)
        grant = F.grant(self.state, expires_at=EXP.isoformat(), owned_partial_probe_adoption_path="docs/unsigned-c02-package.json",
                        owned_partial_probe_adoption_sha256=PIN_UNSIGNED)
        anchor = make_anchor(self.label(), [grant])
        record = self.record_file(grant)
        code, output = execute(self.args("index", record, ["--stage", "full"]), anchor, lambda *_: self.fail("factory reached"))
        self.assertEqual((code, output["code"], output["adapters_built"]), (2, "owned_partial_probe_invalid", 0))
        direct = M["op"].Operator(adapters=M["op"].Adapters(label="fixture", clock=current_utc), anchor=anchor)
        with self.assertRaisesRegex(M["op"].OperatorRefused, "owned_partial_probe_invalid"):
            direct.index(plan_state=self.state, permit=grant, stage="full", batches=self.batches, records_by_key=self.records)

    def test_separately_registered_synthetic_typed_three_preserves_thirteen_receipts(self):
        # Reuse only the pinned, self-contained synthetic chain builder. Importing the
        # entire historical test module would load unrelated original public evidence.
        path = ROOT / "docs/implementation/M6-B3/candidate_source_r5/tests/test_m6_review_operator_v2.py"
        raw = path.read_bytes()
        self.assertEqual(digest(raw), "ce5c5219a72444593cbb926a3998a7fdceb144859b508ae27fbaf028e0a7919f")
        tree = ast.parse(raw, filename=str(path))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "OwnedThreeTypedResumeTests")
        names = {"_dump", "_sha_b", "_chain"}
        cls.body = [
            node for node in cls.body if isinstance(node, ast.Assign)
            or (isinstance(node, ast.FunctionDef) and node.name in names)
        ]
        env = {"unittest": unittest, "hashlib": __import__("hashlib"), "json": json, "Path": Path,
               "E": F.E, "OP": F.OP, "AUTH": F.AUTH,
               "TARGET": {"db": F.META.NEW_DB, "tables": list(F.META.TABLES)}}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), str(path), "exec"), env)
        builder = env[cls.name]()
        st = self.state
        rf = F.Rf()
        ds = rf.create_dataset(name=st["dataset_name"], embedding_model=st["plan"]["index_identity"]["embedding_model"],
                               chunk_method="naive", permission="me", parser_config=F.E.scoped_parser_config(st["plan"]),
                               wire_contract=F.E.RF_CREATE_WIRE_CONTRACT)
        stage = F.CASE / "typed-synthetic"
        fixture, rel, pin, typed, seeds, owned = builder._chain(stage, st, self.records, ds.id, rf.parser_config)
        # The imported product derives its fixture root from its module path.
        for generated in fixture.rglob("*.json"):
            new = F.REPO / generated.relative_to(fixture)
            new.parent.mkdir(parents=True, exist_ok=True)
            new.write_bytes(generated.read_bytes())
        self.assertEqual(typed["record_type"], F.AUTH.OWNED_PARTIAL_PROBE_V3_TYPE)
        rf.dataset_config = lambda dataset_id: {"id": ds.id, "name": ds.name, "embedding_model": ds.embedding_model,
                                                "parser_id": "general", "parser_config": rf.parser_config}
        rf.docs = {item["doc_id"]: SimpleNamespace(id=item["doc_id"], name=item["name"], run="DONE", progress=1.0,
                                                   content=item["content"], chunk_id=item["chunk_id"]) for item in owned}
        rf.list_chunks = lambda doc, *, page, page_size: [SimpleNamespace(id=doc.chunk_id, content=doc.content)] if page == 1 else []
        rf.events.clear()
        out = stage / "seeded-operator"
        for kind, filename, raw, _ in seeds:
            path = out / "receipts" / kind / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                handle.write(raw)
        db = F.Db(st["plan"])
        maps = db.rows[F.META.TABLE_MAP]
        for item in owned:
            key = item["review_key"]
            maps[key] = {"index_version": st["index_version"], "corpus_version": st["corpus_version"], "review_key": key,
                         "order_id": self.records[key]["order_id"], "doc_id": item["doc_id"], "chunk_id": item["chunk_id"],
                         "dataset_id": ds.id, "status": "indexed"}
        grant = F.grant(st, expires_at=EXP.isoformat(), execution_scope="probe",
                        allowed_actions=["probe", "create_dataset", "upload", "parse", "load_index_map"],
                        scope_n_keys=3, scope_probe_keys_sha256=F.E.digest(st["plan"]["probe"]["keys"]),
                        owned_partial_probe_adoption_path=rel, owned_partial_probe_adoption_sha256=pin)
        anchor = make_anchor(self.label(), [grant])
        file = self.record_file(grant)
        def adapter(state, output):
            return M["op"].Adapters(label="fixture-only", rf=rf, receipt_store=M["op"].FileReceiptStore(output / "receipts"),
                writer_exec=lambda *_: self.fail("synthetic typed cohort tried to write"),
                reader_exec=lambda sql, args: text_exec(db, sql, args, writer=False),
                clock=current_utc, sleep=lambda _: None)
        argv = self.args("index", file, ["--stage", "probe"])
        argv[argv.index("--out-dir")+1] = str(out)
        code, result = execute(argv, anchor, adapter)
        self.assertEqual((code, result["status"]), (0, "indexed_unpublished"))
        self.assertEqual(len(seeds), 13)
        for kind, name, raw, _ in seeds:
            self.assertEqual((out / "receipts" / kind / name).read_bytes(), raw)
        self.assertFalse(set(rf.events).intersection(("upload", "parse", "create_dataset")))
        self.assertEqual(len(maps), 3)

    def test_actual_cli_index_uses_bound_map_callback_and_rejects_duplicate(self):
        st = self.state
        window = F.E.window_slice(st["plan"], self.batches, window_id="w000")
        origins = {e["review_key"]: e["content_sha256"] for e in self.batches[0]["entries"] if e["review_key"] in window["keys"]}
        origin = self.label()
        store = F.CASE / origin
        seal = encode({"type": "m6-c02-offline-store@1", "origin": origin, "nonce": "3" * 64})
        actual, scope = scope_pair(st, window, store, origins, origin=origin, seal=seal, run="window-run-1", deadline=NOW + timedelta(seconds=60))
        cp, evidence = snapshot(scope, [])
        grant = attempt_grant(st, window, store, scope, cp, None)
        anticipated = [
            {"review_key": key, "order_id": self.records[key]["order_id"], "doc_id": f"{i:032x}",
             "chunk_id": f"chunk-{i:032x}", "dataset_id": actual["dataset"]}
            for i, key in enumerate(window["keys"], 1)
        ]
        plan_map = F.E.build_index_map_plan(st["plan"], anticipated)
        grant["c02_map_contract_sha256"] = obj_sha({"statement": plan_map["insert_sql"], "rows": plan_map["rows"], "content": origins})
        anchor = make_anchor(self.label(), [grant])
        bridge = OfflineBridge(M, F.REPO, anchor, now=current_utc)
        def trust():
            return bridge.window_pins(grant, st, self.batches, scope, cp, store, sequence=0, predecessor_sha256=None)
        fixture_db, rf = F.Db(st["plan"]), F.Rf()
        record = self.record_file(grant)
        calls = []
        with FixtureAttempt.open(scope=scope, prior_scopes={}, checkpoint=cp, evidence=evidence, current_identity=lambda: actual,
                                 store=store, trust=trust, clock=current_utc) as attempt:
            contract = bridge.map_contract(grant, {**st, "batches": self.batches}, attempt, plan_map["insert_sql"], plan_map["rows"])
            local_sink_calls = []
            decline = guarded_mapper(attempt, lambda *_: local_sink_calls.append(1), contract=contract)
            for column, different in enumerate(("other-index", "other-corpus", "unbound-key", "different-order",
                                                 "other-document", "other-chunk", "other-dataset", "unknown")):
                changed = [list(row) for row in plan_map["rows"]]
                changed[0][column] = different
                with self.assertRaisesRegex(Denied, "map_row_binding"):
                    decline(plan_map["insert_sql"], changed)
            with self.assertRaisesRegex(Denied, "map_statement_binding"):
                decline(plan_map["insert_sql"] + " ", plan_map["rows"])
            self.assertFalse(local_sink_calls)
            self.assertEqual(Journal(store / "journal").events, [])
            def adapter(state, out):
                calls.append((state["plan_file_sha256"], out.name))
                return M["op"].Adapters(
                    label="fixture-only", rf=rf, receipt_store=M["op"].FileReceiptStore(out / "receipts"),
                    writer_exec=guarded_mapper(attempt, lambda sql, rows: text_exec(fixture_db, sql, rows, writer=True), contract=contract),
                    reader_exec=lambda sql, args: text_exec(fixture_db, sql, args, writer=False),
                    clock=current_utc, sleep=lambda _: None,
                )
            argv = self.args("index", record, ["--stage", "window", "--window-id", "w000"])
            code, output = execute(argv, anchor, adapter)
            self.assertEqual((code, output["status"]), (0, "indexed_unpublished"))
            code, output = execute(argv, anchor, adapter)
            self.assertEqual((code, output["code"]), (2, "window_already_complete"))
        self.assertEqual(len(Journal(store / "journal").events), 2)
        self.assertEqual(len(fixture_db.rows[F.META.TABLE_MAP]), 2)
        self.assertEqual(sum(event[0] == "insert" for event in fixture_db.events), 1)
        self.assertEqual(rf.events.count("upload"), 1)
        with self.assertRaisesRegex(Denied, "checkpoint_sequence"):
            with FixtureAttempt.open(scope=scope, prior_scopes={}, checkpoint=cp, evidence=evidence, current_identity=actual,
                                     store=store, trust=trust, clock=current_utc):
                self.fail("stale checkpoint entered")



class FullScaleBridgeReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = CorpusFixture()
        fixture = cls.fixture
        values = strict(fixture.plan)
        canonical_target = obj_sha({"db": F.META.NEW_DB, "tables": list(F.META.TABLES)})
        fixture.identity["target"] = canonical_target
        values["identity"]["target"] = canonical_target
        proof_cp = strict(fixture.checkpoint)
        proof_cp["identity"]["target"] = canonical_target
        for item in proof_cp["observations"].values():
            witness = strict(fixture.evidence[item["evidence_sha256"]])
            witness["identity"]["target"] = canonical_target
            raw = encode(witness)
            item["evidence_sha256"] = digest(raw)
            fixture.evidence[digest(raw)] = raw
        rebuilt = []
        evidence = {}
        observations = {}
        for raw in fixture.journal:
            # The independently pinned aggregate records are created after the window chain.
            old = strict(raw)
            witness_info = proof_cp["observations"][digest(raw)]
            raw = encode({**old, "recorded_at": NOW.isoformat()})
            witness = strict(fixture.evidence[witness_info["evidence_sha256"]])
            witness["event_sha256"] = digest(raw)
            current = encode(witness)
            evidence[digest(current)] = current
            observations[digest(raw)] = {**witness_info, "evidence_sha256": digest(current)}
            rebuilt.append(raw)
        fixture.journal, fixture.evidence = rebuilt, evidence
        proof_cp.update(events=[digest(raw) for raw in rebuilt], observations=observations, observed_at=NOW.isoformat())
        fixture.checkpoint = encode(proof_cp)
        values["checkpoint_sha256"] = digest(fixture.checkpoint)
        fixture.plan = encode(values)
        entries = values["entries"]
        cls.batches = [
            {"keys": [entry["key"] for entry in entries[i:i+2000]],
             "entries": [{"review_key": item["key"], "content_sha256": item["content_sha256"]} for item in entries[i:i+2000]]}
            for i in range(0, len(entries), 2000)
        ]
        manifest = {"windows": F.E.build_windows(cls.batches, window_keys_max=2000)}
        cls.plan = {
            "plan_file_sha256": values["identity"]["plan"], "corpus_version": values["identity"]["corpus"],
            "index_version": values["identity"]["index"], "dataset_name": F.META.DATASET_NAME_V2,
            "plan": {**manifest, "new_db": F.META.NEW_DB, "tables": list(F.META.TABLES)},
        }
        # The untouched fixture payload originally used the same clock constant as Stage 2.
        # Rebuild its timestamped documents and checkpoint at this test authority's time.
        fixture.at = NOW
        cls.windows = []
        grants = []
        previous = None
        for definition in manifest["windows"]["windows"]:
            wid = definition["window_id"]
            window = F.E.window_slice(cls.plan["plan"], cls.batches, window_id=wid)
            origin = "synthetic-r29-shape"
            store = F.CASE / ("scope-" + wid)
            seal = encode({"type": "m6-c02-offline-store@1", "origin": origin, "nonce": digest(wid.encode())})
            planned = {item["review_key"]: item["content_sha256"] for item in cls.batches[int(wid[1:])]["entries"]}
            began = NOW - timedelta(seconds=44 - 2 * int(wid[1:]))
            identity, scope = scope_pair(cls.plan, window, store, planned, origin=origin, seal=seal, run=f"run-{wid}",
                                         deadline=began + timedelta(seconds=60), dataset=values["dataset"]["id"], started=began)
            event = encode({"kind": "intent", "run": f"run-{wid}", "scope_sha256": digest(scope), "attempt": 1,
                            "action": "load_index_map", "keys": window["keys"], "content": planned, "recorded_at": began.isoformat()})
            cp, evidence = snapshot(scope, [event], "applied", observed=began + timedelta(seconds=1))
            grant = attempt_grant(cls.plan, window, store, scope, cp, previous)
            previous = digest(cp)
            cls.windows.append((grant, scope, cp, [event], evidence, store))
            grants.append(grant)
        cls.proof_grant = F.grant(
            cls.plan, allowed_actions=["load_index_map"], expires_at=EXP.isoformat(), c02_expires=EXP.isoformat(),
            c02_offline_operation="full_fixture_map_proof", c02_proof_plan_sha256=digest(fixture.plan),
            c02_checkpoint_sha256=digest(fixture.checkpoint), c02_snapshot=fixture.snap, c02_max_age_s=300,
            c02_window_chain_sha256=obj_sha([digest(item[2]) for item in cls.windows]),
        )
        cls.grants = [*grants, cls.proof_grant]

    def test_r29_shaped_chain_rejects_missing_reordered_reused_or_unbound_window(self):
        anchor = make_anchor("scaled-denials", self.grants)
        bridge = OfflineBridge(M, F.REPO, anchor, now=current_utc)
        self.assertEqual(bridge.completed_windows(self.plan, self.batches, self.windows), self.proof_grant["c02_window_chain_sha256"])
        self.assertEqual([len(item[3]) for item in self.windows], [1]*22)
        self.assertEqual([strict(item[1])["attempt"]["keys"][-1] for item in self.windows][-1], "key-42686")
        for windows, error in ((self.windows[:-1], "window_chain_incomplete"),
                               ([self.windows[1], self.windows[0], *self.windows[2:]], "window_chain_slice"),
                               ([self.windows[0], self.windows[0], *self.windows[2:]], "window_chain_slice")):
            with self.assertRaisesRegex(Denied, error):
                bridge.completed_windows(self.plan, self.batches, windows)
        grant, scope, cp, journal, _, path = self.windows[0]
        broken = OfflineBridge(M, F.REPO, make_anchor("scaled-unbound", [grant], omit=("c02_checkpoint_sha256",)), now=current_utc)
        with self.assertRaisesRegex(Denied, "record_tuple_unbound"):
            broken.window_pins(grant, self.plan, self.batches, scope, cp, path, sequence=len(journal), predecessor_sha256=None)
        late = OfflineBridge(M, F.REPO, anchor, now=lambda: EXP)
        with self.assertRaisesRegex(Denied, "expired"):
            late.window_pins(grant, self.plan, self.batches, scope, cp, path, sequence=len(journal), predecessor_sha256=None)

    def test_approved_window_cannot_start_before_its_predecessor_completed(self):
        first, second, *rest = self.windows
        old_grant, old_scope, _, old_journal, _, path = second
        prev = datetime.fromisoformat(strict(first[2])["observed_at"])
        started = prev - timedelta(seconds=1)
        edited = strict(old_scope)
        edited["attempt"]["started"] = started.isoformat()
        edited["attempt"]["deadline"] = (started + timedelta(seconds=60)).isoformat()
        scope = encode(edited)
        event = encode({**strict(old_journal[0]), "scope_sha256": digest(scope), "recorded_at": started.isoformat()})
        checkpoint, evidence = snapshot(scope, [event], "applied", observed=prev + timedelta(seconds=1))
        window = F.E.window_slice(self.plan["plan"], self.batches, window_id=old_grant["scope_window_id"])
        grant = attempt_grant(self.plan, window, path, scope, checkpoint, digest(first[2]))
        bridge = OfflineBridge(M, F.REPO, make_anchor("overlapping-windows", [*self.grants, grant]), now=current_utc)
        with self.assertRaisesRegex(Denied, "window_chain_time"):
            bridge.completed_windows(self.plan, self.batches, [first, (grant, scope, checkpoint, [event], evidence, path), *rest])

    def test_proof_rejects_earlier_checkpoint_and_altered_journal_before_read(self):
        f = self.fixture
        proof_cp = strict(f.checkpoint)
        proof_cp["observed_at"] = (NOW - timedelta(seconds=2)).isoformat()
        raw_cp = encode(proof_cp)
        altered_plan = encode({**strict(f.plan), "checkpoint_sha256": digest(raw_cp)})
        grant = {**self.proof_grant, "c02_checkpoint_sha256": digest(raw_cp), "c02_proof_plan_sha256": digest(altered_plan)}
        bridge = OfflineBridge(M, F.REPO, make_anchor("earlier-proof", [*self.grants, grant]), now=current_utc)
        with self.assertRaisesRegex(Denied, "proof_checkpoint_chronology"):
            bridge.proof_pins(grant, self.plan, altered_plan, raw_cp, batches=self.batches, windows=self.windows)
        with self.assertRaisesRegex(Denied, "proof_checkpoint_journal"):
            bridge.proof_guard(self.proof_grant, self.plan, f.plan, f.checkpoint, batches=self.batches, windows=self.windows,
                               journal=f.journal[::-1], evidence=f.evidence)

    def test_full_physical_proof_and_distinct_release_registry_compare(self):
        f = self.fixture
        anchor = make_anchor("scaled-proof", self.grants)
        engine = OfflineBridge(M, F.REPO, anchor, now=current_utc)
        proof_trust = engine.proof_guard(self.proof_grant, self.plan, f.plan, f.checkpoint, batches=self.batches, windows=self.windows,
                                         journal=f.journal, evidence=f.evidence)
        kwargs = dict(journal=f.journal, evidence=f.evidence, read=f.read, now=lambda: f.at)
        proof = verify_complete(f.plan, f.checkpoint, trust=proof_trust, **kwargs)
        payload = f.payload(proof)
        self.assertEqual(proof["rows"], 42687)
        self.assertEqual(len(proof["documents_pages"]), 427)
        self.assertEqual(f.sizes, [2000]*21 + [687])
        release_record = {
            "record_type": M["auth"].AUTHORITY_RECORD_TYPE, "authority": "root", "stage": "M6-B3",
            "execution_plan_sha256": self.plan["plan_file_sha256"], "corpus_version": self.plan["corpus_version"],
            "index_version": self.plan["index_version"], "kind": "index", "expires_at": EXP.isoformat(),
            "c02_expires": EXP.isoformat(), "c02_offline_operation": "fixture_release_compare",
            "c02_proof_sha256": obj_sha(proof), "release_payload_sha256": obj_sha(payload), "c02_version": payload["version"],
            "c02_checkpoint_sha256": digest(f.checkpoint), "c02_proof_min_at": NOW.isoformat(),
        }
        with self.assertRaisesRegex(Denied, "registry_not_anchored"):
            engine.release_pin(release_record, proof, payload)
        release = OfflineBridge(M, F.REPO, make_anchor("scaled-release", [], [release_record]), now=current_utc)
        with self.assertRaisesRegex(Denied, "offline_operation_forbidden"):
            release.release_pin(self.proof_grant, proof, payload)
        future_proof = {**proof, "verified_at": (NOW + timedelta(seconds=1)).isoformat()}
        future_payload = f.payload(future_proof)
        future_grant = {**release_record, "c02_proof_sha256": obj_sha(future_proof), "release_payload_sha256": obj_sha(future_payload)}
        future_release = OfflineBridge(M, F.REPO, make_anchor("future-release", [], [future_grant]), now=current_utc)
        with self.assertRaisesRegex(Denied, "release_proof_chronology"):
            future_release.release_pin(future_grant, future_proof, future_payload)
        outcome = compare_release(proof, payload, release_trust=release.release_guard(release_record, proof, payload),
                                  proof_trust=proof_trust, plan_raw=f.plan, checkpoint_raw=f.checkpoint, **kwargs)
        self.assertEqual(outcome, {"status": "offline_release_comparison_passed", "version": "offline-v1", "written": False})


if __name__ == "__main__":
    unittest.main(verbosity=2)
