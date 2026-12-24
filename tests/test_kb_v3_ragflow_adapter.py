"""RAGFlow SDK contract tests with synthetic candidates and in-memory transport.

Use ragflow-sdk==0.26.0 from requirements-commerce-upstream.lock.txt.
All documents, approvals, and old dataset counts are local test fixtures.
"""

import hashlib
import importlib.metadata
import json
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_knowledge_ragflow_adapter_v3 as ad  # noqa: E402
import commerce_knowledge_release as legacy  # noqa: E402
import commerce_knowledge_release_v3 as pub  # noqa: E402
import commerce_knowledge_v3 as v3  # noqa: E402
import m4_ragflow_transport as transport  # noqa: E402
import requests  # noqa: E402
from ragflow_sdk import Chunk, RAGFlow  # noqa: E402  (real installed SDK)

ADAPTER_ROOT = REPO / "Temp/mc_root/M6_B4_R2_adapter_work"
V1_NS = REPO / "knowledge/generated/commerce_kb_514"
OLD = (
    ("commerce_kb_514_commerce-kb-514-v1", 53, 53),
    ("commerce_m5_knowledge_v1", 28, 28),
    ("m4_review_corpus_v1", 800, 800),
)
PROTECTED = [
    V1_NS / "release/current.json",
    V1_NS / "release/gate.json",
    V1_NS / "release/journal.jsonl",
    V1_NS / "bundles/commerce-kb-514-v1/entries.json",
    V1_NS / "bundles/commerce-kb-514-v1/chunks.json",
    V1_NS / "bundles/commerce-kb-514-v1/entry_manifest.json",
]
NOW_VALID = datetime(2026, 12, 18, 0, 0, 0, tzinfo=UTC)
FAKE_KEY, FAKE_URL = "fake-key-never-sent", "http://ragflow.invalid"


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _hash_all() -> dict:
    return {str(p): _sha(p) for p in PROTECTED if p.exists()}


def _write_candidate(bundle: Path, source: Path):
    counts = {"schema": 27, "metric": 21, "method": 15, "business": 23, "report": 7}
    entries = []
    for kind, count in counts.items():
        for number in range(count):
            body = f"Synthetic {kind} text {number}"
            entries.append(
                {
                    "entry_id": f"{kind}:fixture_{number}",
                    "ktype": kind,
                    "kb_class": v3.kb_class_of(kind),
                    "title": body,
                    "body_lines": [body],
                    "body": body,
                    "content_sha256": v3.sha256_text(body),
                }
            )
    chunks = [
        {
            "entry_id": entry["entry_id"],
            "ktype": entry["ktype"],
            "kb_version": v3.KB_VERSION,
            "content_sha256": entry["content_sha256"],
            "content": v3.chunk_content(entry),
        }
        for entry in entries
    ]
    provenance = {"source_sha256_map": {source.relative_to(REPO).as_posix(): _sha(source)}}
    manifest = {
        "manifest_version": v3.MANIFEST_VERSION,
        "kb_version": v3.KB_VERSION,
        "released": False,
        "dataset_name": f"commerce_kb_514_{v3.KB_VERSION}",
        "wire_ktypes": v3.WIRE_KTYPES,
        "logical_classes": v3.LOGICAL_CLASSES,
        "counts": {**counts, "total": len(entries)},
        "entries_sha256": v3.sha256_text(v3.canon(entries)),
        "chunks_sha256": v3.sha256_text(v3.canon(chunks)),
        "content_binding_sha256": v3.content_binding_sha256(entries),
        "provenance_sha256": v3.sha256_text(v3.canon(provenance)),
        "dw514_parent": {
            "db": "fixture_database",
            "data_version": "fixture_data",
            "parent_manifest_path": "fixture_manifest.json",
            "parent_manifest_sha256": "1" * 64,
        },
        "index_reference": {"index_version": "2" * 64, "corpus_version": "3" * 64, "dataset_id": "fixture_index"},
        "review_binding": {"state": "deferred_to_B3"},
    }
    bundle.mkdir(parents=True)
    for name, value in (
        ("entries", entries),
        ("chunks", chunks),
        ("provenance", provenance),
        ("entry_manifest", manifest),
    ):
        (bundle / f"{name}.json").write_text(v3.canon(value), encoding="utf-8")


class _Resp:
    """JSON answer with an HTTP status (default 200)."""

    def __init__(self, body, status=200):
        self._body, self.status_code = body, status

    def json(self):
        return self._body

    @property
    def content(self):
        return json.dumps(self._body).encode("utf-8")


class _Raw:
    """Non-JSON body (document bytes): json() raises json.JSONDecodeError, content holds the bytes."""

    def __init__(self, content: bytes, status=200):
        self.content, self.status_code = content, status

    def json(self):
        raise json.JSONDecodeError("not json", "", 0)


class _NoStatus:
    def json(self):
        return {"code": 0}


def _client(transport) -> RAGFlow:
    """Real RAGFlow instance; its instance-level transport methods are the double (class methods untouched)."""
    rf = RAGFlow(api_key=FAKE_KEY, base_url=FAKE_URL)
    rf.get, rf.post, rf.delete = transport.get, transport.post, transport.delete
    return rf


def _throw(exc):
    def fn(*_a, **_k):
        raise exc

    return fn


class _Base(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(requests.Session, "request", side_effect=AssertionError("real network attempted"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.before = _hash_all()
        self.addCleanup(lambda: self.assertEqual(_hash_all(), self.before, "signed material changed"))
        ADAPTER_ROOT.mkdir(parents=True, exist_ok=True)
        scratch = tempfile.TemporaryDirectory(prefix="sdk_", dir=ADAPTER_ROOT)
        self.addCleanup(scratch.cleanup)
        self.dir = Path(scratch.name)
        self.ns = self.dir / "ns"
        self.bundle = self.ns / "bundles" / v3.KB_VERSION / "candidate"
        self.scratch = self.dir / "scratch_source.txt"
        self.scratch.write_bytes(b"v1")
        _write_candidate(self.bundle, self.scratch)
        self.journal = self.dir / "journal" / "run.jsonl"
        self.now = [NOW_VALID]
        self._new_fake()

    def _new_fake(self):
        self.fake = pub.FakeRAGFlow()
        for name, docs, chunks in OLD:
            self.fake.seed_old(name, docs, chunks)
        self.rf = _client(self.fake)

    # ---- inputs
    def _scope(self, **over):
        man = json.loads((self.bundle / "entry_manifest.json").read_bytes())
        s = {
            "schema": ad.SCOPE_SCHEMA,
            "kb_version": v3.KB_VERSION,
            "stage": "candidate",
            "namespace": self.ns.relative_to(REPO).as_posix(),
            "dataset_name": man["dataset_name"],
            "allow_remote_writes": True,
            "allow_retrieval": True,
            "max_documents": 200,
            "max_chunks": 500,
        }
        s.update(over)
        return s

    def _approval(self, **over):
        man_b = (self.bundle / "entry_manifest.json").read_bytes()
        man, prov = json.loads(man_b), json.loads((self.bundle / "provenance.json").read_bytes())
        ap = {
            "authority": "root",
            "approval_id": "root-approval-TEST-" + hashlib.sha256(man_b).hexdigest()[:16],
            "kb_version": v3.KB_VERSION,
            "manifest_sha256": hashlib.sha256(man_b).hexdigest(),
            "entries_sha256": man["entries_sha256"],
            "chunks_sha256": man["chunks_sha256"],
            "content_binding_sha256": man["content_binding_sha256"],
            "dw514_parent": man["dw514_parent"],
            "index_reference": man["index_reference"],
            "dataset_name": man["dataset_name"],
            "source_sha256_map": {k: prov["source_sha256_map"][k] for k in sorted(prov["source_sha256_map"])[:6]},
            "approved_at": "2026-12-17T00:00:00+00:00",
            "expires_at": None,
            "note": "TEST ONLY — not a root grant",
        }
        ap.update(over)
        return ap

    def _port(self, ap=None, scope=None, clock=None, client=None):
        return ad.build_sdk_port(
            scope or self._scope(),
            ap or self._approval(),
            repo=REPO,
            namespace_dir=self.ns,
            client_factory=(lambda: client or self.rf),
            now=clock or (lambda: self.now[0]),
        )

    def _owned(self, index=0):
        """A REAL owned candidate document of this round's bundle copy: (entry, display_name, blob, content).

        The wire guards only accept the candidate's own documents and slices, so every positive write in this module
        uses exactly this pair — never an invented name or body."""
        man = (self.bundle / "entry_manifest.json").read_bytes()
        entries = v3.load_bundle_v2(
            self.ns,
            kb_version=v3.KB_VERSION,
            stage="candidate",
            expected_manifest_sha256=hashlib.sha256(man).hexdigest(),
        )["entries"]
        entry = entries[index]
        content = v3.chunk_content(entry, v3.KB_VERSION)
        return entry, pub.OWN_DOC_PREFIX + entry["entry_id"] + ".txt", content.encode("utf-8"), content

    # ---- helpers
    def _posts(self, obj):
        return [c for c in obj.calls if c["method"] == "POST"]

    def _events(self):
        return [json.loads(line)["event"] for line in self.journal.read_text(encoding="utf-8").splitlines()]

    def _refused(self, fn, code):
        with self.assertRaises(legacy.KnowledgeReleaseError) as cm:
            fn()
        self.assertEqual(getattr(cm.exception, "code", None), code, cm.exception)
        return cm.exception

    def _not_ready(self, fn, code):
        with self.assertRaises(v3.KnowledgeNotReady) as cm:
            fn()
        self.assertEqual(getattr(cm.exception, "code", None), code, cm.exception)
        return cm.exception


# ---------------------------------------------------------------------------------------------- A. SDK over the double


class TestA_SdkOverDouble(_Base):
    def test_sdk_status_and_port(self):
        st = ad.sdk_status()
        self.assertTrue(st["sdk_installed"], st)
        self.assertTrue(st["requests_available"] and st["bounded_transport_available"])
        self.assertFalse(st["real_remote_verified"])
        try:
            ver = importlib.metadata.version("ragflow-sdk")
        except importlib.metadata.PackageNotFoundError:
            ver = importlib.metadata.version("ragflow_sdk")
        self.assertEqual(st["sdk_version"], "0.26.0")
        self.assertEqual(st["sdk_version"], ver)
        # class methods untouched, instance override only (same shape as the signed bounded transport)
        self.assertIs(type(self.rf).get, RAGFlow.get)
        self.assertIn("get", self.rf.__dict__)
        self.assertIs(self.rf.__dict__["get"].__self__, self.fake)
        port = self._port()
        self.assertEqual(port.get("/datasets", params={"page": 1, "page_size": 100}).json()["code"], 0)
        self.assertEqual(self.fake.calls[-1], {"method": "GET", "path": "/datasets"})
        ds_id = legacy.ensure_dataset(port, port.dataset_name)
        self.assertEqual(port.dataset_id, ds_id)
        self.assertEqual([c["path"] for c in port.calls if c["method"] == "POST"], ["/datasets"])
        self.assertEqual(port.mutations, 1)
        self.assertEqual(port.refusals, [])
        # real DataSet.upload_documents: the multipart body is built by the SDK, the request is recorded by the double
        _entry, name, blob, _content = self._owned()
        doc = port.upload_document(ds_id, name, blob)
        self.assertEqual((doc["name"], doc["id"][:4]), (name, "doc_"))
        self.assertEqual(self.fake.datasets[ds_id]["docs"][doc["id"]]["bytes"], len(blob))
        self.assertEqual(port.mutations, 2)
        self.assertEqual([c["path"] for c in self._posts(port)][-1], f"/datasets/{ds_id}/documents")


# ---------------------------------------------------------------------------------------------- B. factory refuses first


class TestB_FactoryRefusesBeforeClient(_Base):
    def test_every_refusal_precedes_client_construction(self):
        made = []

        def factory():
            made.append(1)
            return self.rf

        ap = self._approval()
        foreign = {
            **ap,
            "source_sha256_map": {k: "0" * 64 for k in ap["source_sha256_map"]},
        }  # approval pins shas the provenance never had
        cases = [
            (self._scope(), None, "APPROVAL_REQUIRED"),
            (self._scope(dataset_name="other"), {}, "SCOPE_INVALID"),
            (self._scope(stage="released"), {}, "SCOPE_INVALID"),
            (self._scope(allow_remote_writes=False), {}, "REMOTE_WRITES_NOT_GRANTED"),
            (self._scope(namespace="Temp/mc_root/elsewhere/ns"), {}, "SCOPE_INVALID"),
            (self._scope(max_chunks=5), {}, "SCOPE_INVALID"),
            (self._scope(allow_parse=True), {}, "SCOPE_INVALID"),
            (self._scope(schema="x/9"), {}, "SCOPE_INVALID"),
            ({k: v for k, v in self._scope().items() if k != "dataset_name"}, {}, "SCOPE_INVALID"),
            (self._scope(), {"expires_at": "2026-12-17T12:00:00+00:00"}, "APPROVAL_EXPIRED"),
            (self._scope(), {"approved_at": "2026-12-19T00:00:00+00:00"}, "APPROVAL_NOT_YET_VALID"),
            (self._scope(), {"manifest_sha256": "0" * 64}, "BUNDLE_NOT_READY"),
            (self._scope(), foreign, "APPROVAL_SOURCE_NOT_IN_PROVENANCE"),
        ]
        for scope, over, code in cases:
            ap = self._approval(**(over or {})) if over is not None and code != "APPROVAL_REQUIRED" else {}
            self._refused(
                lambda _scope=scope, _ap=ap: ad.build_sdk_port(
                    _scope, _ap, repo=REPO, namespace_dir=self.ns, client_factory=factory, now=lambda: NOW_VALID
                ),
                code,
            )
        self.scratch.write_bytes(b"v2")  # a pinned source really drifted on disk
        try:
            self._refused(
                lambda: ad.build_sdk_port(
                    self._scope(),
                    self._approval(),
                    repo=REPO,
                    namespace_dir=self.ns,
                    client_factory=factory,
                    now=lambda: NOW_VALID,
                ),
                "APPROVAL_SOURCE_SHA_DRIFT",
            )
        finally:
            self.scratch.write_bytes(b"v1")
        self._refused(
            lambda: ad.build_sdk_port(
                None, self._approval(), repo=REPO, namespace_dir=self.ns, client_factory=factory, now=lambda: NOW_VALID
            ),
            "SCOPE_REQUIRED",
        )
        # reader factory on a candidate bundle: NOT_READY before any client (no dataset binding exists yet)
        self._refused(
            lambda: ad.build_sdk_reader(
                self._scope(),
                self._approval(),
                repo=REPO,
                namespace_dir=self.ns,
                client_factory=factory,
                now=lambda: NOW_VALID,
            ),
            "NO_DATASET_BINDING",
        )
        self.assertEqual(made, [], "a client was constructed before all refusals")
        self.assertEqual(self.fake.calls, [])

    def test_scope_and_client_module_loaders(self):
        self._refused(lambda: ad.load_scope(None), "SCOPE_REQUIRED")
        self._refused(lambda: ad.load_scope("{bad"), "SCOPE_INVALID")
        self._refused(lambda: ad.load_scope("[1,2]"), "SCOPE_INVALID")
        self._refused(lambda: ad.load_scope(str(self.dir / "nope.json")), "SCOPE_INVALID")
        self.assertEqual(ad.load_scope(json.dumps({"schema": "x"})), {"schema": "x"})
        self._refused(
            lambda: ad.load_client_module("services/commerce_knowledge_release.py"), "CLIENT_MODULE_PATH_FORBIDDEN"
        )
        self._refused(lambda: ad.load_client_module(str(self.dir / "none.py")), "CLIENT_MODULE_PATH_FORBIDDEN")
        bad = self.dir / "no_factory.py"
        bad.write_text("x = 1\n", encoding="utf-8")
        self._refused(lambda: ad.load_client_module(str(bad)), "CLIENT_MODULE_INVALID")
        self.assertIs(
            ad.load_client_module(None), legacy.make_client
        )  # the legitimate factory is only reachable explicitly


# ---------------------------------------------------------------------------------------------- C. publish through the port


class TestC_Publish93ThroughSdkPort(_Base):
    def test_commit_93_then_rerun_zero_post(self):
        blobs = {}
        self.fake.hooks.append(
            (
                r"^POST /datasets/[^/]+/documents$",
                lambda p, kw: blobs.__setitem__(kw["files"][0][1][0], kw["files"][0][1][1]) or None,
            )
        )
        port = self._port(scope=self._scope(max_documents=93, max_chunks=93))
        res = pub.publish_candidate(
            self.ns, self._approval(), port, repo=REPO, journal_path=self.journal, now=lambda: NOW_VALID
        )
        self.assertEqual(res["status"], "committed")
        self.assertFalse(res["released"] or res["activated"])
        self.assertEqual(
            (res["verification"]["ok"], res["verification"]["entries"], res["verification"]["docs"]), (True, 93, 93)
        )
        self.assertEqual((res["bindings_state"], len(res["bindings"])), ("present", 93))
        self.assertEqual((res["stats"]["docs_created"], res["stats"]["chunks_added"]), (93, 93))
        ds = port.dataset_id
        self.assertEqual(ds, res["dataset_id"])
        self.assertEqual(len(self.fake.datasets[ds]["docs"]), 93)
        posts = self._posts(port)
        self.assertEqual(sum(c["path"] == "/datasets" for c in posts), 1)
        self.assertEqual(sum(c["path"].endswith("/documents") for c in posts), 93)
        self.assertEqual(sum(c["path"].endswith("/chunks") for c in posts), 93)
        self.assertEqual((len(posts), port.mutations), (187, 187))
        self.assertEqual([c for c in port.calls if c["method"] != "GET" and c["method"] != "POST"], [])
        self.assertEqual(
            [c for c in port.calls if re.match(r"^/datasets/[^/]+/chunks$", c["path"])], [], "no parse call"
        )
        for c in port.calls:
            m = re.match(r"^/datasets/([^/]+)", c["path"])
            if m:
                self.assertEqual(m.group(1), ds, "a request left the pinned dataset")
        self.assertEqual(port.refusals, [])
        events = self._events()
        self.assertEqual(events[:2], ["publish_start", "dataset_ready"])
        self.assertEqual(events.count("entry_committed"), 93)
        self.assertEqual(events[-2:], ["committed", "bindings_written"])
        # enumeration through the port (signed wire) + exact ids
        entries = json.loads((self.bundle / "entries.json").read_bytes())
        by_id = {e["entry_id"]: e for e in entries}
        docs = port.enumerate_documents(ds)
        self.assertEqual(len(docs), 93)
        self.assertEqual(
            sorted(d["name"] for d in docs), sorted(pub.OWN_DOC_PREFIX + e["entry_id"] + ".txt" for e in entries)
        )
        for d in docs[:5]:
            eid = d["name"][len(pub.OWN_DOC_PREFIX) : -4]
            chunks = port.enumerate_chunks(ds, d["id"])
            self.assertEqual(
                [(c["id"], c["content"]) for c in chunks],
                [(chunks[0]["id"], v3.chunk_content(by_id[eid], v3.KB_VERSION))],
            )
            self.assertEqual(res["bindings"][eid]["doc_id"], d["id"])
        # original-text read-back through the real Document.download()
        self.fake.hooks.append(
            (
                r"^GET /datasets/[^/]+/documents/[^/]+$",
                lambda p, kw: _Raw(blobs[self.fake.datasets[ds]["docs"][p.rsplit("/", 1)[1]]["name"]]),
            )
        )
        for d in docs[:3]:
            eid = d["name"][len(pub.OWN_DOC_PREFIX) : -4]
            rb = port.verify_document_readback(ds, d["id"], blobs[d["name"]])
            self.assertEqual(rb["sha256"], hashlib.sha256(blobs[d["name"]]).hexdigest())
        # old datasets / indexes untouched
        for name, dcount, ccount in OLD:
            od = [x for x in self.fake.datasets.values() if x["name"] == name][0]
            self.assertEqual(
                (od["id"], od["document_count"], od["chunk_count"], od["docs"]), (od["id"], dcount, ccount, {})
            )
        # rerun on the same journal and the same client: zero new POST, bindings still present, nothing rebuilt
        n0, m0 = len(self.fake.calls), port.mutations
        res2 = pub.publish_candidate(
            self.ns, self._approval(), port, repo=REPO, journal_path=self.journal, now=lambda: NOW_VALID
        )
        self.assertEqual(res2["status"], "already_committed")
        self.assertEqual(res2["bindings_state"], "present")
        self.assertEqual(res2["mutations_this_run"], 0)
        self.assertEqual(port.mutations, m0)
        self.assertEqual([c for c in self.fake.calls[n0:] if c["method"] != "GET"], [])
        self.assertEqual(len(json.loads(Path(res["bindings_path"]).read_bytes())["bindings"]), 93)


# ---------------------------------------------------------------------------------------------- D/E. wire-level recheck


class TestD_WireExpiryLatch(_Base):
    def test_expiry_after_upload_blocks_chunk_post_and_latches(self):
        ap = self._approval(expires_at="2026-12-18T01:00:00+00:00")

        def bump(_p, _kw):  # the upload itself takes long: the approval expires while it is in flight
            self.now[0] = datetime(2026, 12, 18, 2, 0, 0, tzinfo=UTC)
            return None

        self.fake.hooks.append((r"^POST /datasets/[^/]+/documents$", bump))
        port = self._port(ap=ap)
        # the publisher's own clock is still valid (fixed): only the wire layer sees the real expiry
        self._refused(
            lambda: pub.publish_candidate(
                self.ns, ap, port, repo=REPO, journal_path=self.journal, now=lambda: NOW_VALID
            ),
            "CHUNK_ADD_UNKNOWN_OUTCOME",
        )
        self.assertEqual(port.last_diagnostics["code"], "APPROVAL_EXPIRED")
        self.assertTrue(port.latched)
        self.assertEqual(sum(c["path"].endswith("/documents") for c in self._posts(port)), 1)
        self.assertEqual(sum(c["path"].endswith("/chunks") for c in self._posts(port)), 0)
        self.assertEqual(self._events()[-1], "failed")
        n = len(self.fake.calls)
        self.now[0] = NOW_VALID
        self._refused(
            lambda: port.post(f"/datasets/{port.dataset_id}/documents/d/chunks", json={"content": "c"}),
            "PORT_REFUSED_LATCHED",
        )
        self.assertEqual(len(self.fake.calls), n)
        self.assertEqual([r["code"] for r in port.refusals], ["APPROVAL_EXPIRED", "PORT_REFUSED_LATCHED"])


class TestE_WireSourceDrift(_Base):
    def test_source_drift_after_upload_blocks_chunk_post(self):
        ap = self._approval()
        port = self._port(ap=ap)

        def drift(_p, _kw):  # a pinned source file really changes after the document upload: the next mutation's
            self.scratch.write_bytes(
                b"v2"
            )  # wire recheck (clock + approval + on-disk source shas) must refuse the chunk POST
            return None

        self.fake.hooks.append((r"^POST /datasets/[^/]+/documents$", drift))
        # first layer: the publisher's own guard(stage) re-validates the sources right before the chunk and refuses —
        # the old approval is never used to continue after a source drift
        self._refused(
            lambda: pub.publish_candidate(
                self.ns, ap, port, repo=REPO, journal_path=self.journal, now=lambda: NOW_VALID
            ),
            "APPROVAL_SOURCE_SHA_DRIFT",
        )
        self.assertEqual(sum(c["path"].endswith("/chunks") for c in self._posts(port)), 0)
        self.assertEqual(sum(c["path"].endswith("/documents") for c in self._posts(port)), 1)
        self.assertEqual(self._events()[-1], "failed")
        # second layer at the wire (independently of the publisher): a chunk POST now is refused before the client and latches
        chunk_path = f"/datasets/{port.dataset_id}/documents/anydoc/chunks"
        n = len(self.fake.calls)
        self._refused(lambda: port.post(chunk_path, json={"content": "c"}), "APPROVAL_SOURCE_SHA_DRIFT")
        self.assertTrue(port.latched)
        self._refused(lambda: port.post(chunk_path, json={"content": "c"}), "PORT_REFUSED_LATCHED")
        self.assertEqual(len(self.fake.calls), n, "no client call after the latch")


class TestApprovalAtDispatch(_Base):
    def _check_dispatch(self, *, operation, refusal):
        self._new_fake()
        self.now[0] = NOW_VALID
        self.scratch.write_bytes(b"v1")
        approval = self._approval(expires_at=(NOW_VALID + timedelta(seconds=1)).isoformat())
        port = self._port(ap=approval)
        dataset_id = legacy.ensure_dataset(port, port.dataset_name)
        _entry, name, blob, content = self._owned()
        path = f"/datasets/{dataset_id}/documents"
        if operation == "slice":
            doc = port.upload_document(dataset_id, name, blob)
            path = f"{path}/{doc['id']}/chunks"

            def invoke():
                return port.add_chunk(dataset_id, doc["id"], content, [])

            item = self.fake.datasets[dataset_id]["docs"][doc["id"]]["chunks"]
        else:

            def invoke():
                return port.upload_document(dataset_id, name, blob)

            item = self.fake.datasets[dataset_id]["docs"]

        order = []

        def on_read(_path, _kwargs):
            order.append("GET")
            if refusal == "APPROVAL_EXPIRED":
                self.now[0] += timedelta(seconds=2)
            elif refusal == "APPROVAL_SOURCE_SHA_DRIFT":
                self.scratch.write_bytes(b"drift")

        def on_dispatch(_path, _kwargs):
            order.append("POST")
            self.assertIsNone(refusal, "a refused mutation reached the transport")

        self.fake.hooks.extend(((rf"^GET {re.escape(path)}$", on_read), (rf"^POST {re.escape(path)}$", on_dispatch)))
        initial_mutations = port.mutations
        if refusal:
            self._refused(invoke, refusal)
            self.assertEqual(order, ["GET"])
            self.assertEqual(item, {})
            self.assertEqual(port.mutations, initial_mutations)
            self.assertTrue(port.latched)
        else:
            result = invoke()
            self.assertEqual(order, ["GET", "POST"])
            self.assertIn(result["id"], item)
            self.assertEqual(port.mutations, initial_mutations + 1)
            self.assertFalse(port.latched)

    def test_upload_checks_approval_after_document_list(self):
        for refusal in (None, "APPROVAL_EXPIRED", "APPROVAL_SOURCE_SHA_DRIFT"):
            with self.subTest(refusal=refusal):
                self._check_dispatch(operation="upload", refusal=refusal)

    def test_slice_checks_approval_after_chunk_list(self):
        for refusal in (None, "APPROVAL_EXPIRED", "APPROVAL_SOURCE_SHA_DRIFT"):
            with self.subTest(refusal=refusal):
                self._check_dispatch(operation="slice", refusal=refusal)


# ---------------------------------------------------------------------------------------------- F. transport + bodies


class TestF_TransportAndBodies(_Base):
    def test_bounded_transport_timeouts_are_typed(self):
        bounded = transport.make_bounded_ragflow(
            api_key=FAKE_KEY, base_url=FAKE_URL, policy=transport.TransportPolicy(sleep=lambda _s: None)
        )
        port = ad.build_sdk_port(
            self._scope(),
            self._approval(),
            repo=REPO,
            namespace_dir=self.ns,
            client_factory=lambda: bounded,
            now=lambda: NOW_VALID,
        )
        with mock.patch.object(requests.Session, "request", side_effect=requests.Timeout("read timed out")) as req:
            with self.assertRaises(legacy.KnowledgeReleaseError) as cm:
                port.get("/datasets", params={})
            self.assertIn(cm.exception.code, {"HTTP_TIMEOUT", "GET_BUDGET_EXCEEDED", "TIMEOUT"}, cm.exception)
            self.assertGreaterEqual(req.call_count, 1)
            with self.assertRaises(legacy.KnowledgeReleaseError) as cm:
                port.post("/datasets", json={"name": port.dataset_name})  # the authorised target name
            self.assertEqual(cm.exception.code, "UNKNOWN_OUTCOME")  # a mutation never becomes a definite failure
            self.assertFalse(port.latched)
        self.assertEqual(self.fake.calls, [], "the bounded client, not the double, was used")

    def test_429_latches_and_error_bodies_are_refusals(self):
        port = self._port()
        self.fake.hooks.append((r"^GET /datasets$", lambda p, kw: _Resp({"message": "slow down"}, status=429)))
        self._refused(lambda: port.get("/datasets", params={}), "RATE_LIMITED")
        self.assertTrue(port.latched)
        n = len(self.fake.calls)
        self._refused(lambda: port.post("/datasets", json={"name": "n"}), "PORT_REFUSED_LATCHED")
        self.assertEqual(len(self.fake.calls), n)
        for body, status, code in (
            ({"code": 500, "message": "boom"}, 200, "SERVER_ERROR_BODY"),
            ({"code": 102, "message": "nope"}, 200, "REQUEST_REJECTED"),
            ({}, 503, "SERVER_ERROR"),
            ({}, 404, "HTTP_ERROR"),
        ):
            self._new_fake()
            port = self._port()
            self.fake.hooks.append((r"^GET /datasets$", (lambda b, s: lambda p, kw: _Resp(b, status=s))(body, status)))
            self._refused(lambda _port=port: _port.get("/datasets", params={}), code)
        for answer, code in (
            (_Raw(b"not json"), "BAD_BODY"),
            (_Resp({"code": 0, "data": {"unexpected": "shape"}}), "BAD_BODY"),
            (_Resp([1, 2]), "BAD_BODY"),
            (_NoStatus(), "BAD_RESPONSE"),
        ):
            self._new_fake()
            port = self._port()
            self.fake.hooks.append((r"^GET /datasets$", (lambda a: lambda p, kw: a)(answer)))
            self._refused(lambda _port=port: _port.get("/datasets", params={}), code)
        # an error body on a list is a refusal, never an empty list
        self._new_fake()
        port = self._port()
        self._refused(lambda: port.enumerate_documents("old_missing"), "REQUEST_REJECTED")
        self.assertIsNone(port.dataset_id, "a refused read must not pin a dataset")
        old = "old_" + hashlib.sha256(OLD[0][0].encode()).hexdigest()[:10]
        self.assertEqual(port.enumerate_documents(old), [])  # a foreign read is a plain read
        self.assertIsNone(port.dataset_id, "a foreign first GET must never grant ownership")
        n = len(self.fake.calls)
        self._refused(
            lambda: port.post(f"/datasets/{old}/documents", files=[("file", ("a.txt", b"x"))]),
            "DATASET_IDENTITY_UNVERIFIED",
        )  # …so the write that follows is refused
        self.assertEqual(len(self.fake.calls), n + 1, "only the public verification read left the port")
        self._new_fake()
        port = self._port()
        self.assertEqual(port.enumerate_documents(old), [])  # the fake seeds counts only: a genuine empty list


# ---------------------------------------------------------------------------------------------- G. routes + identity


class TestG_RoutesAndIdentity(_Base):
    def test_route_allowlist(self):
        port = self._port()
        ds = legacy.ensure_dataset(port, port.dataset_name)
        self._refused(lambda: port.post(f"/datasets/{ds}/chunks", json={"document_ids": ["d"]}), "PARSE_FORBIDDEN")
        self._refused(
            lambda: port.delete(f"/datasets/{ds}/documents/d/chunks", json={"chunk_ids": ["c"]}), "DELETE_FORBIDDEN"
        )
        self._refused(lambda: port.get("/chats"), "ROUTE_FORBIDDEN")
        self._refused(lambda: port.put("/datasets", json={}), "ROUTE_FORBIDDEN")
        self._refused(lambda: port.patch("/datasets", json={}), "ROUTE_FORBIDDEN")
        self._refused(lambda: port.post(f"/datasets/{ds}/documents/d", json={"name": "x"}), "ROUTE_FORBIDDEN")
        self._refused(lambda: port.post(123, json={}), "ROUTE_FORBIDDEN")
        self.assertEqual(
            [r["code"] for r in port.refusals],
            [
                "PARSE_FORBIDDEN",
                "DELETE_FORBIDDEN",
                "ROUTE_FORBIDDEN",
                "ROUTE_FORBIDDEN",
                "ROUTE_FORBIDDEN",
                "ROUTE_FORBIDDEN",
                "ROUTE_FORBIDDEN",
            ],
        )
        self.assertEqual(port.mutations, 1)
        n = len(self.fake.calls)
        self.fake.hooks.append((r"^POST /retrieval$", lambda p, kw: _Resp({"code": 0, "data": {"chunks": []}})))
        self.assertEqual(port.post("/retrieval", json={"question": "q"}).json()["code"], 0)
        self.assertEqual(port.mutations, 1)  # retrieval is not a remote mutation
        port2 = self._port(scope=self._scope(allow_retrieval=False))
        self._refused(lambda: port2.post("/retrieval", json={}), "ROUTE_FORBIDDEN")
        self.assertEqual(len(self.fake.calls), n + 1)

    def test_identity_pin(self):
        port = self._port()
        ds = legacy.ensure_dataset(port, port.dataset_name)
        other = [d for d in self.fake.datasets.values() if d["name"] == OLD[0][0]][0]["id"]
        n = len(self.fake.calls)
        self._refused(lambda: port.get(f"/datasets/{other}/documents", params={}), "DATASET_IDENTITY_MISMATCH")
        self._refused(
            lambda: port.post(f"/datasets/{other}/documents", files=[("file", ("a.txt", b"x"))]),
            "DATASET_IDENTITY_MISMATCH",
        )
        self._refused(lambda: port.enumerate_documents(other), "DATASET_IDENTITY_MISMATCH")
        self._refused(lambda: port.download_document(other, "d"), "DATASET_IDENTITY_MISMATCH")
        self.assertEqual(len(self.fake.calls), n, "refused before the client was called")
        self.assertEqual(port.mutations, 1)
        port2 = self._port(scope=self._scope(expected_dataset_id="ds_pre"))
        self._refused(lambda: port2.get(f"/datasets/{ds}/documents", params={}), "DATASET_IDENTITY_MISMATCH")
        self._new_fake()
        self.assertEqual(self._port(scope=self._scope(expected_dataset_id="ds_pre")).dataset_id, "ds_pre")


# ---------------------------------------------------------------------------------------------- H. enumeration


class TestH_Enumeration(_Base):
    def _port(self, **_):  # a fresh port pinned to ds_p
        port = super()._port()
        port.dataset_id = "ds_p"
        return port

    def test_paging_mixed_shapes_dedupe(self):
        port = self._port()
        pages = {
            1: {"code": 0, "data": {"docs": [{"id": "d2", "name": "b"}, {"id": "d1", "name": "a"}]}},
            2: {"code": 0, "data": [{"id": "d3", "name": "c"}, {"id": "d1", "name": "a"}]},
        }
        self.fake.hooks.append(
            (
                r"^GET /datasets/ds_p/documents$",
                lambda p, kw: _Resp(pages.get(kw["params"]["page"], {"code": 0, "data": []})),
            )
        )
        self.assertEqual(
            port.enumerate_documents("ds_p", page_size=2, max_pages=5),
            [{"id": "d1", "name": "a"}, {"id": "d2", "name": "b"}, {"id": "d3", "name": "c"}],
        )
        self.assertEqual([c["path"] for c in port.calls if c["method"] == "GET"], ["/datasets/ds_p/documents"] * 3)
        self.assertEqual(self.fake.calls[-1], {"method": "GET", "path": "/datasets/ds_p/documents"})
        cpages = {
            1: {"code": 0, "data": [{"id": "c2", "content": "b"}, {"id": "c1", "content": "a"}]},
            2: {"code": 0, "data": {"chunks": [{"id": "c3", "content": "c"}]}},
        }
        self.fake.hooks = [
            (
                r"^GET /datasets/ds_p/documents/doc/chunks$",
                lambda p, kw: _Resp(cpages.get(kw["params"]["page"], {"code": 0, "data": []})),
            )
        ]
        self.assertEqual(
            port.enumerate_chunks("ds_p", "doc", page_size=2, max_pages=5),
            [{"id": "c1", "content": "a"}, {"id": "c2", "content": "b"}, {"id": "c3", "content": "c"}],
        )

    def test_conflict_stall_limit(self):
        port = self._port()
        p1 = {"code": 0, "data": [{"id": "d1", "name": "a"}, {"id": "d2", "name": "b"}]}
        p2 = {"code": 0, "data": [{"id": "d1", "name": "zzz"}]}
        self.fake.hooks.append(
            (
                r"^GET /datasets/ds_p/documents$",
                lambda p, kw: _Resp({1: p1, 2: p2}.get(kw["params"]["page"], {"code": 0, "data": []})),
            )
        )
        self._refused(lambda: port.enumerate_documents("ds_p", page_size=2, max_pages=5), "DOC_IDENTITY_CONFLICT")
        self._new_fake()
        port = self._port()
        self.fake.hooks.append((r"^GET /datasets/ds_p/documents$", lambda p, kw: _Resp(p1)))
        self._refused(lambda: port.enumerate_documents("ds_p", page_size=2, max_pages=5), "DOC_PAGE_STALLED")
        self._new_fake()
        port = self._port()
        self.fake.hooks.append(
            (
                r"^GET /datasets/ds_p/documents$",
                lambda p, kw: _Resp(
                    {
                        "code": 0,
                        "data": [
                            {"id": f"d{kw['params']['page']}0", "name": "x"},
                            {"id": f"d{kw['params']['page']}1", "name": "y"},
                        ],
                    }
                ),
            )
        )
        self._refused(lambda: port.enumerate_documents("ds_p", page_size=2, max_pages=2), "DOC_PAGE_LIMIT_EXCEEDED")
        self._new_fake()
        port = self._port()
        self.fake.hooks.append(
            (r"^GET /datasets/ds_p/documents$", lambda p, kw: _Resp({"code": 0, "data": [{"name": "d1"}]}))
        )
        self._refused(
            lambda: port.enumerate_documents("ds_p"), "BAD_BODY"
        )  # an item without id is a malformed body, never skipped


# ---------------------------------------------------------------------------------------------- I. reader port + signed reader


class TestI_ReaderPort(_Base):
    def _answer(self, chunks):
        sent = []
        self.fake.hooks = [
            (
                r"^POST /retrieval$",
                lambda p, kw: (sent.append(kw["json"]), _Resp({"code": 0, "data": {"chunks": chunks}}))[1],
            )
        ]
        return sent

    def test_scope_shapes_and_never_empty_on_error(self):
        reader = ad.RAGFlowReaderPort(self.rf, dataset_id="ds_k", document_ids=["d2", "d1"])
        self.assertEqual(reader.document_ids, ["d1", "d2"])
        sent = self._answer(
            [
                {"id": "c_1", "content": "x", "document_id": "d2", "dataset_id": "ds_k", "similarity": 0.9},
                {"id": "c_1", "content": "x", "document_id": "d2", "similarity": 0.1},
                {"id": "c_9", "content": "y", "document_id": "d_out", "dataset_id": "ds_k", "similarity": 0.5},
            ]
        )
        kept = reader.retrieve(
            dataset_ids=["ds_k"],
            question="q",
            document_ids=["d1", "d2"],
            top_k=5,
            page=1,
            page_size=5,
            similarity_threshold=0.2,
            vector_similarity_weight=0.3,
        )
        self.assertEqual([c.id for c in kept], ["c_1", "c_9"])  # real ragflow_sdk Chunk objects
        self.assertTrue(all(isinstance(c, Chunk) for c in kept))
        body = sent[0]
        self.assertEqual(
            (body["dataset_ids"], body["document_ids"], body["question"], body["similarity_threshold"]),
            (["ds_k"], ["d1", "d2"], "q", 0.2),
        )
        self.assertEqual(
            (reader.last_diagnostics["duplicates"], reader.last_diagnostics["foreign_ids_counted_not_dropped"]),
            (["c_1"], ["c_9"]),
        )
        self.assertFalse(reader.last_diagnostics["possibly_truncated"])
        n = len(self.fake.calls)
        for over, code in (
            ({"dataset_ids": ["ds_other"]}, "DATASET_IDENTITY_MISMATCH"),
            ({"document_ids": ["d9"]}, "DOCUMENT_SCOPE_MISMATCH"),
            ({"document_ids": ["d1", "d9"]}, "DOCUMENT_SCOPE_MISMATCH"),
            ({"page_size": 0}, "RETRIEVAL_PARAM_INVALID"),
            ({"page_size": "5"}, "RETRIEVAL_PARAM_INVALID"),
        ):
            kw = {"dataset_ids": ["ds_k"], "question": "q", **over}
            self._not_ready(lambda _kw=kw: reader.retrieve(**_kw), code)
        self.assertEqual(len(self.fake.calls), n, "refused before the client was called")
        reader.retrieve(dataset_ids=["ds_k"], question="q", page_size=500, top_k=3)
        self.assertEqual((sent[-1]["page_size"], sent[-1]["top_k"]), (100, 3))
        for answer, code in (
            (_Resp({"code": 0, "data": {}}), "RETRIEVAL_ADAPTER_ERROR"),  # SDK cannot parse → typed, not []
            (_Resp({"code": 102, "message": "no dataset"}), "RETRIEVAL_ADAPTER_ERROR"),
            (_throw(ConnectionError("response lost")), "RETRIEVAL_ADAPTER_ERROR"),
            (_throw(requests.Timeout("slow")), "RETRIEVAL_ADAPTER_ERROR"),
            (_Resp({"code": 0, "data": {"chunks": [{"id": "c", "content": 1}]}}), "RETRIEVAL_ADAPTER_ERROR"),
            (_Resp({"code": 429, "message": "slow down"}), "RETRIEVAL_ADAPTER_ERROR"),
        ):  # the SDK raises on the body before any status is visible here
            self.fake.hooks = [(r"^POST /retrieval$", (lambda a: lambda p, kw: a() if callable(a) else a)(answer))]
            self._not_ready(lambda: reader.retrieve(dataset_ids=["ds_k"], question="q"), code)
        self._not_ready(
            lambda: ad.RAGFlowReaderPort(self.rf, dataset_id="ds_k", document_ids=["d1", "d1"]),
            "DOCUMENT_SCOPE_INVALID",
        )
        self._not_ready(lambda: ad.RAGFlowReaderPort(self.rf, dataset_id="", document_ids=None), "DATASET_ID_REQUIRED")

    def test_signed_reader_typing_over_the_port(self):
        b = v3.load_bundle_v2(self.ns, kb_version=v3.KB_VERSION, stage="candidate")
        b["dataset_id"] = "ds_k"
        bindings = {
            e["entry_id"]: {"dataset_id": "ds_k", "doc_id": f"doc_{i:03d}", "chunk_id": f"c_{i:03d}"}
            for i, e in enumerate(b["entries"])
        }
        b["bindings"] = bindings
        metrics = [e for e in b["entries"] if e["ktype"] == "metric"]
        other = [e for e in b["entries"] if e["ktype"] != "metric"][0]
        target = metrics[0]
        good = {
            "id": "c_t",
            "content": v3.chunk_content(target, v3.KB_VERSION),
            "document_id": bindings[target["entry_id"]]["doc_id"],
            "dataset_id": "ds_k",
            "similarity": 0.9,
        }
        wrong_type = {
            "id": "c_o",
            "content": v3.chunk_content(other, v3.KB_VERSION),
            "document_id": bindings[other["entry_id"]]["doc_id"],
            "dataset_id": "ds_k",
            "similarity": 0.8,
        }
        self._answer([good, wrong_type])
        reader = ad.RAGFlowReaderPort(
            self.rf, dataset_id="ds_k"
        )  # dataset-wide: the signed reader passes the typed doc scope
        ck = v3.CommerceKnowledgeV3(b, rf=reader)
        res = ck.query("metric", "question", top_k=5)
        self.assertEqual(res["status"], "ok")
        self.assertEqual([e["entry_id"] for e in res["entries"]], [target["entry_id"]])
        self.assertEqual(res["filtered_out"], {"ktype:" + other["ktype"]: 1})
        self.assertEqual(reader.calls[-1]["document_ids"], sorted({bindings[e["entry_id"]]["doc_id"] for e in metrics}))
        self.assertNotIn(bindings[other["entry_id"]]["doc_id"], reader.calls[-1]["document_ids"])
        foreign = {
            **good,
            "id": "c_f",
            "content": v3.chunk_content(target, v3.KB_VERSION).replace(v3.KB_VERSION, "commerce-kb-514-v1", 1),
        }
        self._answer([foreign])
        self._not_ready(lambda: ck.query("metric", "question"), "KNOWLEDGE_EVIDENCE_FAILCLOSED")
        self._answer([{**good, "document_id": "doc_other"}])
        self._not_ready(lambda: ck.query("metric", "question"), "KNOWLEDGE_EVIDENCE_FAILCLOSED")
        # candidate bundle without a binding: no retrieval attempted at all
        b2 = v3.load_bundle_v2(self.ns, kb_version=v3.KB_VERSION, stage="candidate")
        n = len(self.fake.calls)
        res = v3.CommerceKnowledgeV3(b2, rf=reader).query("metric", "q")
        self.assertEqual((res["entries"], res["status"]), ([], "ok"))
        self.assertIn("no dataset binding", res["note"])
        self.assertEqual(len(self.fake.calls), n)

    def test_reader_port_from_bindings(self):
        payload = {
            "kb_version": v3.KB_VERSION,
            "manifest_sha256": "m" * 64,
            "dataset_id": "ds_k",
            "bindings": {"a": "d1", "b": "d2"},
        }
        r = ad.reader_port_from_bindings(self.rf, payload, expected_manifest_sha256="m" * 64)
        self.assertEqual((r.dataset_id, r.document_ids), ("ds_k", ["d1", "d2"]))
        self._not_ready(
            lambda: ad.reader_port_from_bindings(self.rf, {**payload, "kb_version": "commerce-kb-514-v1"}),
            "BINDINGS_KB_MISMATCH",
        )
        self._not_ready(
            lambda: ad.reader_port_from_bindings(self.rf, payload, expected_manifest_sha256="x" * 64),
            "BINDINGS_MANIFEST_MISMATCH",
        )
        self._not_ready(
            lambda: ad.reader_port_from_bindings(self.rf, {**payload, "bindings": {"a": "d1", "b": 5}}),
            "BINDINGS_INVALID",
        )
        self._not_ready(lambda: ad.reader_port_from_bindings(self.rf, []), "BINDINGS_INVALID")
        ap = self._approval()
        with mock.patch.object(legacy, "make_client", side_effect=AssertionError("real factory called")):
            # a released-shaped bundle with a dataset binding is NOT producible here (candidate bundles carry none) → NOT_READY
            self._refused(
                lambda: ad.build_sdk_reader(self._scope(), ap, repo=REPO, namespace_dir=self.ns, now=lambda: NOW_VALID),
                "NO_DATASET_BINDING",
            )


# ---------------------------------------------------------------------------------------------- J. CLI (subprocess)


class TestJ_CliSdkBranch(_Base):
    def _inputs(self):
        ap, scope = self._approval(), self._scope()
        (self.dir / "approval.json").write_text(json.dumps(ap), encoding="utf-8")
        (self.dir / "scope.json").write_text(json.dumps(scope), encoding="utf-8")
        state, mod = self.dir / "fake_state.json", self.dir / "fake_client.py"
        # import-time witness: it separates "the module was exec'd" from "make_client() built a client"
        self.marker = self.dir / "module_imported.txt"
        mod.write_text(
            textwrap.dedent(f"""\
            import atexit, sys
            from pathlib import Path
            REPO = Path({str(REPO)!r})
            sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
            import commerce_knowledge_release_v3 as pub
            import requests
            from ragflow_sdk import RAGFlow
            OLD = {OLD!r}
            Path({str(self.marker)!r}).write_text("module exec'd", encoding="utf-8")

            def block_http(*args, **kwargs):
                raise AssertionError("unexpected real HTTP call")

            requests.Session.request = block_http

            def make_client():
                fake = pub.FakeRAGFlow(Path({str(state)!r}))
                for name, docs, chunks in OLD:
                    fake.seed_old(name, docs, chunks)
                atexit.register(fake.save)
                rf = RAGFlow(api_key="fake-key-never-sent", base_url="http://ragflow.invalid")
                rf.get, rf.post, rf.delete = fake.get, fake.post, fake.delete
                return rf
            """),
            encoding="utf-8",
        )
        return ap, scope, state, mod

    def _run(self, *args):
        argv = [
            sys.executable,
            "-X",
            "utf8",
            "-B",
            str(REPO / "services/commerce_knowledge_release_v3.py"),
            *map(str, args),
        ]
        result = subprocess.run(argv, cwd=REPO, capture_output=True, encoding="utf-8", timeout=90)
        self.assertTrue(result.stdout.strip(), result.stderr)
        return result.returncode, json.loads(result.stdout), result

    def test_sdk_cli_commit_then_already_committed(self):
        ap, scope, state, mod = self._inputs()
        journal = self.dir / "journal" / "cli.jsonl"
        common = [
            "--adapter",
            "sdk",
            "--approval",
            self.dir / "approval.json",
            "--scope",
            self.dir / "scope.json",
            "--journal",
            journal,
            "--namespace",
            self.ns,
        ]
        rc, out, p = self._run(*common, "--client-module", mod)
        self.assertEqual(rc, 0, (p.stdout[-3000:], p.stderr[-3000:]))
        self.assertEqual(
            (out["status"], out["adapter"], out["wire_mutations"], out["latched"]), ("committed", "sdk", 187, False)
        )
        self.assertFalse(out["released"] or out["activated"])
        self.assertEqual(out["wire_refusals"], [])
        datasets = json.loads(state.read_bytes())
        own = [d for d in datasets.values() if d["name"] == scope["dataset_name"]]
        self.assertEqual(len(own), 1)
        self.assertEqual((len(own[0]["docs"]), sum(len(d["chunks"]) for d in own[0]["docs"].values())), (93, 93))
        for name, dcount, ccount in OLD:
            od = [d for d in datasets.values() if d["name"] == name][0]
            self.assertEqual((od["document_count"], od["chunk_count"], od["docs"]), (dcount, ccount, {}))
        sha_state = _sha(state)
        rc, out, p = self._run(*common, "--client-module", mod)  # fresh process, same journal
        self.assertEqual(rc, 0, (p.stdout[-3000:], p.stderr[-3000:]))
        self.assertEqual(
            (out["status"], out["wire_mutations"], out["bindings_state"]), ("already_committed", 0, "present")
        )
        self.assertEqual(_sha(state), sha_state)
        rc, out, p = self._run(*common, "--client-module", mod, "--approval-sha256", "0" * 64)
        self.assertEqual(rc, 2)
        self.assertEqual(out["status"], "refused")

    def test_sdk_cli_refuses_without_scope_or_explicit_client(self):
        ap, scope, state, mod = self._inputs()
        journal = self.dir / "journal" / "refusal.jsonl"
        base = [
            "--adapter",
            "sdk",
            "--approval",
            self.dir / "approval.json",
            "--journal",
            journal,
            "--namespace",
            self.ns,
        ]
        rc, out, _ = self._run(*base)  # no --scope
        self.assertEqual((rc, out.get("code")), (2, "SCOPE_REQUIRED"))
        rc, out, _ = self._run(*base, "--scope", self.dir / "scope.json")  # no client: default must never connect
        self.assertEqual((rc, out.get("code")), (2, "REAL_CLIENT_REQUIRES_EXPLICIT_FLAG"))
        rc, out, _ = self._run(
            *base, "--scope", self.dir / "scope.json", "--client-module", "services/commerce_knowledge_release.py"
        )
        self.assertEqual((rc, out.get("code")), (2, "CLIENT_MODULE_PATH_FORBIDDEN"))
        rc, out, _ = self._run(*base, "--scope", self.dir / "scope.json", "--client-module", self.dir / "none.py")
        self.assertEqual((rc, out.get("code")), (2, "CLIENT_MODULE_PATH_FORBIDDEN"))
        rc, out, _ = self._run(*base, "--scope", "{bad")
        self.assertEqual((rc, out.get("code")), (2, "SCOPE_INVALID"))
        rc, out, _ = self._run(
            *base,
            "--scope",
            self.dir / "scope.json",
            "--client-module",
            mod,
            "--namespace",
            REPO / "knowledge/generated/commerce_kb_514",
        )
        self.assertEqual(
            (rc, out.get("code")), (2, "BUNDLE_NOT_READY")
        )  # the signed namespace holds another manifest than the approval
        self.assertFalse(journal.exists(), "a refusal wrote a journal")
        self.assertFalse(state.exists(), "a refusal constructed a client")
        rc, out, _ = self._run("--adapter", "real", "--approval", self.dir / "approval.json", "--journal", journal)
        self.assertEqual((rc, out.get("code")), (2, "REAL_ADAPTER_DISABLED"))
        rc, out, _ = self._run(
            "--adapter", "fake", "--approval", self.dir / "approval.json", "--journal", journal
        )  # old fake path unchanged
        self.assertEqual((rc, out.get("code")), (2, "FAKE_STATE_PATH_FORBIDDEN"))

    def test_cli_never_execs_the_module_or_builds_a_client_before_verification(self):
        """B4-ROOT-CLI-ORDER: scope + bundle + approval are verified before the module is exec'd and before a client is
        constructed.  An expired approval and a drifted bundle are refused at the top level with zero sentinel (journal)
        and zero factory (client) work — the import-time marker separates "exec" from "construct" — while the legal
        approval with an explicit fake module still commits."""
        ap, scope, state, mod = self._inputs()
        journal = self.dir / "journal" / "order.jsonl"
        (self.dir / "approval_expired.json").write_text(
            json.dumps(dict(ap, expires_at="2020-01-01T00:00:00+00:00")), encoding="utf-8"
        )
        ok = [
            "--adapter",
            "sdk",
            "--approval",
            self.dir / "approval.json",
            "--scope",
            self.dir / "scope.json",
            "--journal",
            journal,
            "--namespace",
            self.ns,
            "--client-module",
            mod,
        ]
        rc, out, _ = self._run(
            "--adapter",
            "sdk",
            "--approval",
            self.dir / "approval_expired.json",
            "--scope",
            self.dir / "scope.json",
            "--journal",
            journal,
            "--namespace",
            self.ns,
            "--client-module",
            mod,
        )
        self.assertEqual((rc, out.get("code")), (2, "APPROVAL_EXPIRED"))
        self.assertFalse(self.marker.exists(), "an expired approval exec'd the client module")
        self.assertFalse(state.exists(), "an expired approval built a client")
        self.assertFalse(journal.exists(), "an expired approval wrote the sentinel journal")
        rc, out, _ = self._run(*ok, "--namespace", REPO / "knowledge/generated/commerce_kb_514")  # drifted bundle
        self.assertEqual((rc, out.get("code")), (2, "BUNDLE_NOT_READY"))
        self.assertFalse(self.marker.exists(), "a drifted bundle exec'd the client module")
        self.assertFalse(state.exists(), "a drifted bundle built a client")
        self.assertFalse(journal.exists(), "a drifted bundle wrote the sentinel journal")
        rc, out, p = self._run(*ok)  # the legal path is unchanged
        self.assertEqual(rc, 0, (p.stdout[-3000:], p.stderr[-3000:]))
        self.assertEqual((out["status"], out["wire_mutations"], out["latched"]), ("committed", 187, False))
        self.assertTrue(self.marker.exists(), "the legal path never exec'd the module")
        self.assertTrue(state.exists(), "the legal path never built a client")


# ---------------------------------------------------------------------------------------------- K. SDK chunk + read-back


class TestK_SdkChunkAndReadback(_Base):
    def test_add_chunk_body_and_download(self):
        blobs = {}
        self.fake.hooks.append(
            (
                r"^POST /datasets/[^/]+/documents$",
                lambda p, kw: blobs.__setitem__(kw["files"][0][1][0], kw["files"][0][1][1]) or None,
            )
        )
        port = self._port()
        ds = legacy.ensure_dataset(port, port.dataset_name)
        _entry, name, blob, content = self._owned()  # a real owned document + its authorised slice
        doc = port.upload_document(ds, name, blob)
        sent = []
        self.fake.hooks.append(
            (r"^POST /datasets/[^/]+/documents/[^/]+/chunks$", lambda p, kw: (sent.append(kw["json"]), None)[1])
        )
        ch = port.add_chunk(ds, doc["id"], content, ["commerce_kb_514", "metric"])
        # the body is the SDK's (tag_kwd/questions included): unverified on the deployed server, stated in the notes
        self.assertEqual(
            sent,
            [{"content": content, "important_keywords": ["commerce_kb_514", "metric"], "tag_kwd": [], "questions": []}],
        )
        self.assertEqual(port.enumerate_chunks(ds, doc["id"]), [{"id": ch["id"], "content": content}])

        def name_of(p):
            return self.fake.datasets[ds]["docs"][p.rsplit("/", 1)[1]]["name"]

        self.fake.hooks.append((r"^GET /datasets/[^/]+/documents/[^/]+$", lambda p, kw: _Raw(b"other")))
        self._refused(lambda: port.verify_document_readback(ds, doc["id"], blobs[name]), "DOCUMENT_READBACK_MISMATCH")
        self._refused(lambda: port.download_document(ds, doc["id"], max_bytes=2), "DOCUMENT_TOO_LARGE")
        self.fake.hooks[-1] = (
            r"^GET /datasets/[^/]+/documents/[^/]+$",
            lambda p, kw: _Resp({"code": 102, "message": "denied"}),
        )
        self._refused(lambda: port.download_document(ds, doc["id"]), "REQUEST_REJECTED")
        self.fake.hooks[-1] = (r"^GET /datasets/[^/]+/documents/[^/]+$", lambda p, kw: _Resp({}, status=503))
        self._refused(lambda: port.download_document(ds, doc["id"]), "SERVER_ERROR")
        self.fake.hooks[-1] = (
            r"^GET /datasets/[^/]+/documents/[^/]+$",
            lambda p, kw: _throw(ConnectionError("reset"))(),
        )
        self._refused(lambda: port.download_document(ds, doc["id"]), "CONNECTION_REFUSED")
        self.fake.hooks[-1] = (r"^GET /datasets/[^/]+/documents/[^/]+$", lambda p, kw: _Raw(blobs[name_of(p)]))
        self.assertEqual(port.verify_document_readback(ds, doc["id"], blob)["sha256"], hashlib.sha256(blob).hexdigest())

    def test_malformed_create_answers(self):
        port = self._port()
        self.fake.hooks = [(r"^POST /datasets$", lambda p, kw: _Resp({"code": 0, "data": {}}))]
        self._refused(lambda: port.post("/datasets", json={"name": port.dataset_name}), "DATASET_CREATE_NO_ID")
        self.assertIsNone(port.dataset_id)
        for answer, code in (
            (_Resp({"code": 0, "data": [{"id": "a"}, {"id": "b"}]}), "DOC_CREATE_MALFORMED"),
            (_Resp({"code": 0, "data": [{"name": "n.txt"}]}), "DOC_CREATE_NO_ID"),
            (_Resp({"code": 0, "data": [{"id": "a", "name": "renamed.txt"}]}), "DOC_CREATE_NAME_MISMATCH"),
            (_Resp({"code": 0, "data": {"docs": [{"id": "a"}]}}), "DOC_CREATE_MALFORMED"),
            (_Resp({"code": 0}), "DOC_CREATE_MALFORMED"),
        ):
            self._new_fake()
            port = self._port()
            ds = legacy.ensure_dataset(port, port.dataset_name)
            _entry, name, blob, _content = self._owned()
            self.fake.hooks.append((r"^POST /datasets/[^/]+/documents$", (lambda a: lambda p, kw: a)(answer)))
            self._refused(
                lambda _port=port, _ds=ds, _name=name, _blob=blob: _port.post(
                    f"/datasets/{_ds}/documents", files=[("file", (_name, _blob))]
                ),
                code,
            )
        for answer, code in (
            (_Resp({"code": 0, "data": {"chunk": {}}}), "CHUNK_CREATE_NO_ID"),
            (_Resp({"code": 0, "data": []}), "CHUNK_CREATE_NO_ID"),
            (_Resp({"code": 0, "data": {"chunks": [{"id": "c"}]}}), "CHUNK_CREATE_NO_ID"),
        ):
            self._new_fake()
            port = self._port()
            ds = legacy.ensure_dataset(port, port.dataset_name)
            _entry, name, blob, content = self._owned()
            doc = port.upload_document(ds, name, blob)
            self.fake.hooks.append(
                (r"^POST /datasets/[^/]+/documents/[^/]+/chunks$", (lambda a: lambda p, kw: a)(answer))
            )
            self._refused(
                lambda _port=port, _ds=ds, _doc=doc, _content=content: _port.post(
                    f"/datasets/{_ds}/documents/{_doc['id']}/chunks", json={"content": _content}
                ),
                code,
            )


# ---------------------------------------------------------------------------------------------- L. the eight root defects


class _Fix2Base(_Base):
    def _answer(self, chunks):
        sent = []
        self.fake.hooks = [
            (
                r"^POST /retrieval$",
                lambda p, kw: (sent.append(kw["json"]), _Resp({"code": 0, "data": {"chunks": chunks}}))[1],
            )
        ]
        return sent

    def _entries(self):
        man = (self.bundle / "entry_manifest.json").read_bytes()
        return v3.load_bundle_v2(
            self.ns,
            kb_version=v3.KB_VERSION,
            stage="candidate",
            expected_manifest_sha256=hashlib.sha256(man).hexdigest(),
        )["entries"]

    def _bindings_payload(self, entries, *, dataset_id="ds_k"):
        """The shape the v3 publisher really writes: one identity object per entry."""
        return {
            "kb_version": v3.KB_VERSION,
            "manifest_sha256": "m" * 64,
            "dataset_id": dataset_id,
            "bindings": {
                e["entry_id"]: {"dataset_id": dataset_id, "doc_id": f"doc_{i:03d}", "chunk_id": f"c_{i:03d}"}
                for i, e in enumerate(entries)
            },
        }


class TestL_Fix2RootDefects(_Fix2Base):
    def test_bindings_identity_objects_are_consumed_as_written(self):
        entries = self._entries()
        payload = self._bindings_payload(entries)
        reader = ad.reader_port_from_bindings(self.rf, payload, expected_manifest_sha256="m" * 64)
        docs = sorted(b["doc_id"] for b in payload["bindings"].values())
        self.assertEqual((reader.dataset_id, reader.document_ids), ("ds_k", docs))
        self.assertEqual(len(docs), 93)
        # every identity field is verified and none is dropped or flattened away
        for bad, code in (
            ({"dataset_id": "ds_k", "doc_id": "d", "chunk_id": "c", "extra": "x"}, "BINDINGS_INVALID"),
            ({"dataset_id": "ds_k", "doc_id": "", "chunk_id": "c"}, "BINDINGS_INVALID"),
            ({"dataset_id": "ds_k", "doc_id": "d", "chunk_id": 5}, "BINDINGS_INVALID"),
            ({"dataset_id": "ds_k", "doc_id": "d"}, "BINDINGS_INVALID"),
            ({"dataset_id": "ds_other", "doc_id": "d", "chunk_id": "c"}, "BINDINGS_DATASET_MISMATCH"),
        ):
            self._not_ready(
                lambda _bad=bad: ad.reader_port_from_bindings(self.rf, {**payload, "bindings": {"a": _bad}}), code
            )
        first = entries[0]["entry_id"]
        self._not_ready(
            lambda: ad.reader_port_from_bindings(
                self.rf, {**payload, "bindings": {first: payload["bindings"][first], "b": "d9"}}
            ),
            "BINDINGS_INVALID",
        )  # mixed forms
        self._not_ready(lambda: ad.reader_port_from_bindings(self.rf, {**payload, "bindings": {}}), "BINDINGS_INVALID")
        dup = {
            entries[0]["entry_id"]: {"dataset_id": "ds_k", "doc_id": "same", "chunk_id": "c1"},
            entries[1]["entry_id"]: {"dataset_id": "ds_k", "doc_id": "same", "chunk_id": "c2"},
        }
        self._not_ready(lambda: ad.reader_port_from_bindings(self.rf, {**payload, "bindings": dup}), "BINDINGS_INVALID")
        self.assertEqual(
            ad.reader_port_from_bindings(self.rf, {**payload, "bindings": {"a": "d0", "b": "d1"}}).document_ids,
            ["d0", "d1"],
        )  # the legacy string form stays an explicit contract
        self._not_ready(
            lambda: ad.reader_port_from_bindings(self.rf, {**payload, "kb_version": "commerce-kb-514-v1"}),
            "BINDINGS_KB_MISMATCH",
        )
        self._not_ready(
            lambda: ad.reader_port_from_bindings(self.rf, payload, expected_manifest_sha256="x" * 64),
            "BINDINGS_MANIFEST_MISMATCH",
        )
        self._not_ready(
            lambda: ad.reader_port_from_bindings(self.rf, {**payload, "dataset_id": ""}), "BINDINGS_INVALID"
        )
        self._not_ready(
            lambda: ad.reader_port_from_bindings(self.rf, {**payload, "dataset_id": "ds_other"}),
            "BINDINGS_DATASET_MISMATCH",
        )

    def test_typed_subset_of_the_full_binding(self):
        entries = self._entries()
        payload = self._bindings_payload(entries)
        reader = ad.reader_port_from_bindings(self.rf, payload, expected_manifest_sha256="m" * 64)
        full = sorted(b["doc_id"] for b in payload["bindings"].values())
        metrics = sorted(payload["bindings"][e["entry_id"]]["doc_id"] for e in entries if e["ktype"] == "metric")
        self.assertEqual((len(metrics), len(full)), (21, 93))
        sent = self._answer([{"id": "c_1", "content": "x", "document_id": metrics[0], "dataset_id": "ds_k"}])
        reader.retrieve(dataset_ids=["ds_k"], question="q")  # default = the FULL binding, never None
        self.assertEqual(sent[-1]["document_ids"], full)
        reader.retrieve(dataset_ids=["ds_k"], question="q", document_ids=list(reversed(metrics)))
        self.assertEqual(sent[-1]["document_ids"], metrics)  # a legal typed subset, sorted
        n = len(self.fake.calls)
        for over, code in (
            ({"document_ids": ["doc_999"]}, "DOCUMENT_SCOPE_MISMATCH"),
            ({"document_ids": [metrics[0], metrics[0]]}, "DOCUMENT_SCOPE_INVALID"),
            ({"document_ids": []}, "DOCUMENT_SCOPE_INVALID"),
            ({"document_ids": [metrics[0], 5]}, "DOCUMENT_SCOPE_INVALID"),
            ({"document_ids": [""]}, "DOCUMENT_SCOPE_INVALID"),
            ({"document_ids": "x"}, "DOCUMENT_SCOPE_INVALID"),
            ({"document_ids": 4}, "DOCUMENT_SCOPE_INVALID"),
            ({"document_ids": {metrics[0]: True}}, "DOCUMENT_SCOPE_INVALID"),
            ({"page_size": True}, "RETRIEVAL_PARAM_INVALID"),
        ):
            self._not_ready(lambda _over=over: reader.retrieve(dataset_ids=["ds_k"], question="q", **_over), code)
        self._not_ready(lambda: reader.retrieve(dataset_ids=["ds_other"], question="q"), "DATASET_IDENTITY_MISMATCH")
        self.assertEqual(len(self.fake.calls), n, "a refused scope never reaches the client")

    def test_chunk_quota_counts_slice_records(self):
        bundle = ad._load_checked_bundle(self._approval(), self.ns, REPO)
        self.assertEqual((len(bundle["entries"]), ad.chunk_record_total(bundle["chunks_by_entry"])), (93, 93))
        ad.validate_scope(
            self._scope(max_chunks=93), bundle=bundle, namespace_dir=self.ns, repo=REPO
        )  # 93 real slices fit
        self._refused(
            lambda: ad.validate_scope(self._scope(max_chunks=92), bundle=bundle, namespace_dir=self.ns, repo=REPO),
            "SCOPE_INVALID",
        )
        self.assertEqual(ad.chunk_record_total({"a": [{"x": 1}, {"x": 2}]}), 2)  # a list counts by length
        for bad in (True, False, "abc", 5, None, [1, 2], [{"x": 1}, "y"]):
            self._refused(lambda _bad=bad: ad.chunk_record_total({"a": _bad}), "SCOPE_INVALID")  # never coerced
        self._refused(
            lambda: ad.validate_scope(
                self._scope(max_chunks=93),
                bundle={**bundle, "chunks_by_entry": {"a": True}},
                namespace_dir=self.ns,
                repo=REPO,
            ),
            "SCOPE_INVALID",
        )
        for malformed in (None, [], True):
            self._refused(lambda _m=malformed: ad.chunk_record_total(_m), "SCOPE_INVALID")
        port = self._port(scope=self._scope(max_documents=93, max_chunks=93))
        self.assertEqual((port._max_documents, port._max_chunks), (93, 93))  # the exact quota is kept

    def test_foreign_dataset_name_never_reaches_the_wire(self):
        port = self._port()
        n = len(self.fake.calls)
        for body in ({"name": "foreign_dataset"}, {"name": port.dataset_name + "_x"}, {}, None, {"name": 5}, []):
            self._refused(lambda _body=body: port.post("/datasets", json=_body), "DATASET_NAME_NOT_AUTHORIZED")
        self.assertEqual(len(self.fake.calls), n, "the refusal precedes the POST")
        self.assertEqual(port.mutations, 0)
        ds = legacy.ensure_dataset(port, port.dataset_name)  # the authorised candidate name still creates
        self.assertEqual((port.dataset_id, port.mutations), (ds, 1))
        self._refused(lambda: port.post("/datasets", json={"name": port.dataset_name}), "DATASET_IDENTITY_MISMATCH")

    def test_a_first_get_never_grants_ownership(self):
        old = "old_" + hashlib.sha256(OLD[0][0].encode()).hexdigest()[:10]
        before = dict(self.fake.datasets[old])
        port = self._port()
        self.assertEqual(port.get(f"/datasets/{old}/documents", params={"page": 1, "page_size": 100}).json()["code"], 0)
        self.assertIsNone(port.dataset_id, "a foreign first GET must never pin a dataset")
        n = len(self.fake.calls)
        self._refused(
            lambda: port.post(f"/datasets/{old}/documents", files=[("file", ("a.txt", b"x"))]),
            "DATASET_IDENTITY_UNVERIFIED",
        )
        self.assertEqual(len(self.fake.calls), n + 1, "only the public ownership verification read left the port")
        self.assertEqual(self.fake.datasets[old], before, "the foreign dataset was not written to")
        port2 = self._port(
            scope=self._scope(expected_dataset_id=old)
        )  # an explicitly pinned foreign id is a constraint
        self.assertEqual(port2.dataset_id, old)
        n2 = len(self.fake.calls)
        self._refused(
            lambda: port2.post(f"/datasets/{old}/documents", files=[("file", ("a.txt", b"x"))]),
            "DATASET_IDENTITY_UNVERIFIED",
        )
        self.assertEqual(len(self.fake.calls), n2 + 1)
        self.assertEqual(self.fake.datasets[old], before)
        port3 = self._port()  # the normal creation path still works
        ds = legacy.ensure_dataset(port3, port3.dataset_name)
        self.assertEqual(port3.dataset_id, ds)
        port4 = self._port()  # a same-name existing candidate is verified, not guessed
        self.assertEqual(legacy.ensure_dataset(port4, port4.dataset_name), ds)
        self.assertIsNone(port4.dataset_id, "a read alone still grants nothing")
        _entry, name, blob, _content = self._owned()
        port4.upload_document(ds, name, blob)  # the write verifies the existing same-name target
        self.assertEqual(port4.dataset_id, ds)
        self.assertEqual([d["name"] for d in port4.enumerate_documents(ds)], [name])

    def test_create_response_must_match_public_dataset_identity(self):
        old = "old_" + hashlib.sha256(OLD[0][0].encode()).hexdigest()[:10]
        before = self.fake.datasets[old].copy()
        port = self._port()
        self.fake.hooks.append((r"^POST /datasets$", lambda path, kw: _Resp({"code": 0, "data": {"id": old}})))
        self._refused(lambda: port.post("/datasets", json={"name": port.dataset_name}), "DATASET_IDENTITY_UNVERIFIED")
        _entry, name, blob, _content = self._owned()
        n = len(self.fake.calls)
        self._refused(lambda: port.upload_document(old, name, blob), "DATASET_IDENTITY_UNVERIFIED")
        self.assertTrue(all(call["method"] == "GET" for call in self.fake.calls[n:]))
        self.assertEqual(self.fake.datasets[old], before)

    def test_document_quota_by_exact_identity(self):
        port = self._port(scope=self._scope(max_documents=93, max_chunks=93))
        ds = legacy.ensure_dataset(port, port.dataset_name)
        _entry, name, blob, _content = self._owned()
        upload = [("file", (name, blob))]
        path = f"/datasets/{ds}/documents"
        n = len(self.fake.calls)
        for files in (upload * 2, [("unexpected", (name, blob))], [("file", (name,))]):
            self._refused(lambda _files=files: port.post(path, files=_files), "DOCUMENT_NOT_AUTHORIZED")
        self.assertEqual(len(self.fake.calls), n)
        self.fake.datasets[ds]["docs"] = {
            f"f_{i:03d}": {"name": f"foreign_{i:03d}.txt", "bytes": 1, "chunks": {}} for i in range(93)
        }
        self.fake.datasets[ds]["document_count"] = 93
        n = len(self.fake.calls)
        self._refused(lambda: port.upload_document(ds, name, blob), "DOCUMENT_LIMIT_EXCEEDED")
        self.assertEqual(len(self.fake.calls), n + 1, "only the document-list read left the port")
        self._refused(lambda: port.upload_document(ds, "not_a_candidate.txt", b"x"), "DOCUMENT_NOT_AUTHORIZED")
        self.assertEqual(len(self.fake.datasets[ds]["docs"]), 93)
        # an accepted-but-unconfirmed upload is recovered READ-ONLY: the object is never blindly created a second time
        self._new_fake()
        port2 = self._port()
        ds2 = legacy.ensure_dataset(port2, port2.dataset_name)
        self.fake.fail["doc"] = True
        self._refused(lambda: port2.upload_document(ds2, name, blob), "UNKNOWN_OUTCOME")
        n2 = len(self.fake.calls)
        self._refused(lambda: port2.upload_document(ds2, name, blob), "DOCUMENT_ALREADY_EXISTS")
        self.assertEqual(len(self.fake.calls), n2 + 1, "only the document-list read left the port")
        self.assertEqual([d["name"] for d in port2.enumerate_documents(ds2)], [name])
        self.assertEqual(len(self.fake.datasets[ds2]["docs"]), 1)

    def test_chunk_quota_is_enforced_by_exact_count(self):
        port = self._port(scope=self._scope(max_documents=200, max_chunks=93))
        ds = legacy.ensure_dataset(port, port.dataset_name)
        for i in range(5):  # foreign documents already hold more chunks than granted
            self.fake.datasets[ds]["docs"][f"f_{i}"] = {
                "name": f"foreign_{i}.txt",
                "bytes": 1,
                "chunks": {f"k_{j}": {"content": f"foreign {i} {j}"} for j in range(20)},
            }
        _entry, name, blob, content = self._owned()
        doc = port.upload_document(ds, name, blob)
        n = len(self.fake.calls)
        self._refused(lambda: port.add_chunk(ds, doc["id"], content, []), "CHUNK_LIMIT_EXCEEDED")
        self.assertEqual(len(self.fake.calls[n:]), 6)
        self.assertTrue(all(call["method"] == "GET" for call in self.fake.calls[n:]))
        self.assertEqual(self.fake.datasets[ds]["docs"][doc["id"]]["chunks"], {})
        self._refused(
            lambda: port.add_chunk(ds, doc["id"], "not the authorised slice", []), "CHUNK_CONTENT_NOT_AUTHORIZED"
        )

    def test_conflicting_chunk_id_refuses_the_whole_result(self):
        entries = self._entries()
        payload = self._bindings_payload(entries)
        reader = ad.reader_port_from_bindings(self.rf, payload, expected_manifest_sha256="m" * 64)
        doc = payload["bindings"][entries[0]["entry_id"]]["doc_id"]
        base = {"id": "c_1", "content": "body", "document_id": doc, "dataset_id": "ds_k", "similarity": 0.9}
        self._answer([base, {**base, "similarity": 0.1}])  # an exact repeat (only similarity differs) is de-duplicated
        kept = reader.retrieve(dataset_ids=["ds_k"], question="q")
        self.assertEqual([c.id for c in kept], ["c_1"])
        self.assertEqual(reader.last_diagnostics["duplicates"], ["c_1"])
        for over in ({"content": "tampered"}, {"dataset_id": "ds_other"}, {"document_id": "doc_999"}):
            self._answer([base, {**base, **over}])
            self._not_ready(
                lambda: reader.retrieve(dataset_ids=["ds_k"], question="q"), "RETRIEVAL_CHUNK_IDENTITY_CONFLICT"
            )
        self._answer(
            [
                base,
                {**base, "content": "tampered"},
                {"id": "c_2", "content": "second", "document_id": doc, "dataset_id": "ds_k"},
            ]
        )
        self._not_ready(
            lambda: reader.retrieve(dataset_ids=["ds_k"], question="q"), "RETRIEVAL_CHUNK_IDENTITY_CONFLICT"
        )  # the bad row is not dropped first
        # the signed reader keeps its own fail-closed contract on a foreign row that has its OWN id
        target = next(e for e in entries if e["ktype"] == "metric")
        tdoc = payload["bindings"][target["entry_id"]]["doc_id"]
        b = v3.load_bundle_v2(self.ns, kb_version=v3.KB_VERSION, stage="candidate")
        b["dataset_id"], b["bindings"] = "ds_k", payload["bindings"]
        good = {
            "id": "c_t",
            "content": v3.chunk_content(target, v3.KB_VERSION),
            "document_id": tdoc,
            "dataset_id": "ds_k",
            "similarity": 0.9,
        }
        foreign = {
            "id": "c_f",
            "content": v3.chunk_content(target, v3.KB_VERSION).replace(v3.KB_VERSION, "commerce-kb-514-v1", 1),
            "document_id": tdoc,
            "dataset_id": "ds_k",
            "similarity": 0.5,
        }
        ck = v3.CommerceKnowledgeV3(b, rf=reader)
        self._answer([good, foreign])
        self._not_ready(lambda: ck.query("metric", "q"), "KNOWLEDGE_EVIDENCE_FAILCLOSED")
        self._answer([good, {**good, "content": good["content"] + " tampered"}])  # same id, contradicting body
        self._not_ready(lambda: ck.query("metric", "q"), "RETRIEVAL_CHUNK_IDENTITY_CONFLICT")

    def test_publisher_product_to_helper_to_full_binding_query(self):
        port = self._port()
        res = pub.publish_candidate(
            self.ns, self._approval(), port, repo=REPO, journal_path=self.journal, now=lambda: NOW_VALID
        )
        self.assertEqual((res["status"], len(res["bindings"])), ("committed", 93))
        payload = json.loads(Path(res["bindings_path"]).read_bytes())  # the real publisher product, consumed as written
        self.assertEqual(
            (payload["kb_version"], payload["manifest_sha256"], payload["dataset_id"]),
            (v3.KB_VERSION, res["manifest_sha256"], res["dataset_id"]),
        )
        self.assertEqual(len(payload["bindings"]), 93)
        reader = ad.reader_port_from_bindings(self.rf, payload, expected_manifest_sha256=res["manifest_sha256"])
        self.assertEqual(reader.document_ids, sorted(b["doc_id"] for b in payload["bindings"].values()))
        self.assertEqual(len(reader.document_ids), 93)
        bundle = v3.load_bundle_v2(self.ns)
        bundle.update(dataset_id=payload["dataset_id"], bindings=payload["bindings"])
        metrics = [entry for entry in bundle["entries"] if entry["ktype"] == "metric"]
        target = metrics[0]
        t = payload["bindings"][target["entry_id"]]
        row = {
            "id": t["chunk_id"],
            "content": v3.chunk_content(target, v3.KB_VERSION),
            "document_id": t["doc_id"],
            "dataset_id": payload["dataset_id"],
            "similarity": 0.9,
        }
        sent = self._answer([row])
        kept = reader.retrieve(dataset_ids=[payload["dataset_id"]], question="q")
        self.assertEqual([c.id for c in kept], [row["id"]])
        self.assertEqual(sent[-1]["document_ids"], reader.document_ids)  # the full binding, never None
        self.assertEqual(len(sent[-1]["document_ids"]), 93)
        typed = v3.CommerceKnowledgeV3(bundle, rf=reader).query("metric", "synthetic metric")
        self.assertEqual([entry["entry_id"] for entry in typed["entries"]], [target["entry_id"]])
        self.assertEqual(
            sent[-1]["document_ids"], sorted(payload["bindings"][entry["entry_id"]]["doc_id"] for entry in metrics)
        )
        self.assertEqual(len(sent[-1]["document_ids"]), 21)


class TestBundleContract(_Base):
    def test_manifest_requires_expected_classes_and_slice_content(self):
        bundle = v3.load_bundle_v2(self.ns)
        self.assertEqual(
            v3.validate_entries(bundle["entries"]),
            {"schema": 27, "metric": 21, "method": 15, "business": 23, "report": 7},
        )
        self.assertEqual(v3.verify_chunks(bundle["entries"], bundle["chunks_by_entry"].values()), 93)

        entry = bundle["entries"][0]
        for bad, code in (
            ({**entry, "kb_class": "Reviews_KB"}, "LOGICAL_CLASS_MISMATCH"),
            ({**entry, "body": "Changed body"}, "BODY_SHA_MISMATCH"),
            ({**entry, "ktype": "review"}, "ENTRY_KTYPE_UNSUPPORTED"),
        ):
            self._not_ready(lambda _bad=bad: v3.validate_entries([_bad]), code)

        chunks_path = self.bundle / "chunks.json"
        chunks = json.loads(chunks_path.read_bytes())
        chunks[0]["content"] = "Changed slice"
        chunks_path.write_text(v3.canon(chunks), encoding="utf-8")
        self._not_ready(lambda: v3.load_bundle_v2(self.ns), "CHUNKS_SHA_MISMATCH")
        manifest_path = self.bundle / "entry_manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        manifest["chunks_sha256"] = v3.sha256_text(v3.canon(chunks))
        manifest_path.write_text(v3.canon(manifest), encoding="utf-8")
        self._not_ready(lambda: v3.load_bundle_v2(self.ns), "CHUNK_VERIFY_FAILED")
        self.assertEqual(self.fake.calls, [])

    def test_review_requires_separate_binding(self):
        reader = v3.CommerceKnowledgeV3(v3.load_bundle_v2(self.ns), rf=self.rf)
        result = reader.query("review", "synthetic review")
        self.assertEqual(result["failure"]["code"], "REVIEW_INDEX_NOT_BOUND")
        self.assertEqual(self.fake.calls, [])


if __name__ == "__main__":
    unittest.main()
