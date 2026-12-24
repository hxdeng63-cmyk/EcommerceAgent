"""commerce_knowledge_ragflow_adapter_v3 — RAGFlow SDK port for the commerce-kb-514-v2 candidate (M6-B4 R2, actual8).

Where it sits (what stays authoritative):
  * The signed v3 publisher (services/commerce_knowledge_release_v3.py) re-validates the approval — authority, time
    window, pins and the provenance source fingerprints — before EVERY remote mutation (its guard(stage)).  Its wire
    helpers (services/commerce_knowledge_release.py: ensure_dataset / ensure_doc / list_chunks / list_documents /
    list_datasets_public) send exactly the HTTP shapes that KB514G verified against the deployed server.
  * This module is the layer BELOW them.  `RAGFlowSDKPort` has the same get/post/delete call surface as
    ragflow_sdk.RAGFlow, so the signed helpers run through it unchanged, and adds what they cannot know:
      - dataset identity: a port may only WRITE to a dataset whose ownership it proved — the scope's
        expected_dataset_id, its own create response, or a public-list entry whose name equals the authorised
        dataset_name.  A request URI never grants ownership (a foreign first GET pins nothing):
        DATASET_IDENTITY_UNVERIFIED / DATASET_IDENTITY_MISMATCH, both before the client is called,
      - object scope at the wire: only the candidate's own documents (name + bytes) and slices (content) may be
        created, never beyond max_documents / max_chunks, and never a blind re-creation of an object that already
        exists (DOCUMENT_* / CHUNK_* refusals, all before the client is called),
      - a route allow-list (auto-parse POST /datasets/{id}/chunks → PARSE_FORBIDDEN; DELETE → DELETE_FORBIDDEN;
        anything else → ROUTE_FORBIDDEN),
      - a SECOND independent approval / clock / source-SHA check right at the wire before every mutating request,
      - typed refusals for 429 / error bodies / timeouts / unknown outcomes — never an empty list, never a success,
      - paging caps with de-duplication and stable ids for enumeration, plus call + refusal diagnostics.
  * Request execution is the installed ragflow_sdk client (RAGFlow.get/post/delete; in production the bounded
    transport from m4_ragflow_transport.make_bounded_ragflow).  Creation of datasets/documents/chunks and retrieval go
    through REAL ragflow_sdk classes (DataSet.upload_documents, Document.add_chunk, Document.download,
    RAGFlow.retrieve) with the port passed as their `rag`, so the SDK code builds the wire bodies.  Enumeration uses
    the signed v1 wire because the SDK's list_documents/list_chunks only parse the {data:{docs|chunks}} shape while
    the deployed server shape is only known to the signed helpers as "either" (see interface notes).
  * Nothing here constructs a client on its own: `build_sdk_port` / `build_sdk_reader` validate scope, bundle and
    approval FIRST and call `client_factory()` only afterwards (default = the existing legitimate config factory
    commerce_knowledge_release.make_client; it is never invoked in this round — tests inject a fake).
  * Real remote, embedding, retrieval and publication are NOT verified here (remote = 0 this round).  No pointer,
    released flag or B3 review binding is written; Reviews stay on the separate B3 index.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_knowledge_release as legacy  # default client factory (make_client)  # noqa: E402
import commerce_knowledge_release_v3 as pub  # signed publisher (validate_approval …)  # noqa: E402
import commerce_knowledge_v3 as v3  # signed reader (load_bundle_v2 …)  # noqa: E402
from commerce_knowledge_release import KnowledgeReleaseError  # signed v1 wire helpers' error type  # noqa: E402

try:  # optional dependencies: the module stays importable without them and sdk_status() reports what is missing
    import requests
except Exception:  # pragma: no cover
    requests = None
try:
    from m4_ragflow_transport import TransportError, TransportUnknownOutcome, mask_transport_detail
except Exception:  # pragma: no cover
    TransportError = TransportUnknownOutcome = mask_transport_detail = None

KB_VERSION = v3.KB_VERSION
ADAPTER_ROOT = "Temp/mc_root/M6_B4_R2_adapter_work"
ISOLATED_ROOTS = (ADAPTER_ROOT, "Temp/mc_root/M6_B4_R2_fix2", "Temp/mc_root/M6_B4_R2_implementation")
SIGNED_NAMESPACE = "knowledge/generated/commerce_kb_514"
SCOPE_SCHEMA = "commerce-kb-v3-adapter-scope/1"
SCOPE_KEYS = (
    "schema",
    "kb_version",
    "stage",
    "namespace",
    "dataset_name",
    "allow_remote_writes",
    "allow_retrieval",
    "max_documents",
    "max_chunks",
)
SCOPE_LIMITS = {"max_documents": (1, 1000), "max_chunks": (1, 5000)}
DOWNLOAD_MAX_BYTES = 4 * 1024 * 1024


class AdapterRefused(KnowledgeReleaseError):
    """Typed refusal of the adapter layer; `code` is one of the *_ codes documented in the interface notes."""


# ------------------------------------------------------------------ SDK presence (lazy; never a network call)

_SDK: dict = {"checked": False, "classes": None, "version": None, "error": None}


def _load_sdk():
    if _SDK["checked"]:
        return _SDK["classes"]
    _SDK["checked"] = True
    try:
        spec = importlib.util.find_spec("ragflow_sdk")
    except (ImportError, ValueError) as ex:
        spec = None
        _SDK["error"] = f"SDK_NOT_INSTALLED: ragflow_sdk not importable ({type(ex).__name__})"
    if spec is None:
        _SDK["error"] = _SDK["error"] or "SDK_NOT_INSTALLED: ragflow_sdk is not installed in this interpreter"
        return None
    from ragflow_sdk import Chunk, DataSet, Document, RAGFlow  # the installed SDK (0.26.0 in the project venv)

    for dist in ("ragflow-sdk", "ragflow_sdk"):
        try:
            _SDK["version"] = importlib.metadata.version(dist)
            break
        except importlib.metadata.PackageNotFoundError:
            continue
    _SDK["classes"] = {"RAGFlow": RAGFlow, "DataSet": DataSet, "Document": Document, "Chunk": Chunk}
    return _SDK["classes"]


def sdk_status() -> dict:
    classes = _load_sdk()
    return {
        "sdk_installed": classes is not None,
        "sdk_version": _SDK["version"],
        "error": _SDK["error"],
        "requests_available": requests is not None,
        "bounded_transport_available": TransportError is not None,
        "default_client_factory": "commerce_knowledge_release.make_client (constructed only after scope/approval/bundle validation)",
        "real_remote_verified": False,
    }


def _utc_now():
    return datetime.now(UTC)


def _mask(text) -> str:
    text = str(text)
    if mask_transport_detail is not None:
        try:
            text = mask_transport_detail(text)
        except Exception:  # pragma: no cover - masking must never hide the refusal itself
            pass
    return re.sub(r"(?i)bearer\s+\S+", "Bearer ***", text)[:300]


def _get(obj, name):
    """Attribute or key access for SDK objects (Chunk/Document) and plain dicts alike."""
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)


# ------------------------------------------------------------------ scope


def chunk_record_total(chunks_by_entry) -> int:
    """Cardinality of the REAL slice records behind `chunks_by_entry`.

    The signed loader stores ONE slice record per entry, so a dict value counts as one record; only a list/tuple of
    records is counted by length.  Counting `len(v)` over 93 slice objects counted their five fields (465) and made
    the max_chunks quota meaningless.  Anything that is not a record (bool, string, number, mixed list) is refused
    instead of being coerced.
    """
    if not isinstance(chunks_by_entry, dict):
        raise AdapterRefused("SCOPE_INVALID", "chunks_by_entry must map entry ids to slice records")
    total = 0
    for entry_id, value in chunks_by_entry.items():
        if isinstance(value, dict):
            total += 1
        elif isinstance(value, (list, tuple)) and all(isinstance(v, dict) for v in value):
            total += len(value)
        else:
            raise AdapterRefused(
                "SCOPE_INVALID", f"chunks_by_entry[{entry_id!r}] is neither a slice record nor a list of slice records"
            )
    return total


def validate_scope(scope, *, bundle, namespace_dir: Path, repo: Path, purpose: str = "publish") -> dict:
    """Refuse (AdapterRefused) any scope that is not exactly 'publish/retrieve THIS candidate into ITS OWN dataset'."""
    if not isinstance(scope, dict):
        raise AdapterRefused(
            "SCOPE_REQUIRED", "adapter scope (JSON object) is required before any client is constructed"
        )
    missing = [k for k in SCOPE_KEYS if k not in scope]
    if missing:
        raise AdapterRefused("SCOPE_INVALID", f"scope missing keys {missing}")
    if scope["schema"] != SCOPE_SCHEMA:
        raise AdapterRefused("SCOPE_INVALID", f"schema must be {SCOPE_SCHEMA!r}")
    if scope["kb_version"] != KB_VERSION or bundle.get("kb_version") != KB_VERSION:
        raise AdapterRefused("SCOPE_INVALID", f"kb_version must be {KB_VERSION!r}")
    if scope["stage"] != "candidate":
        raise AdapterRefused("SCOPE_INVALID", "only the candidate stage is in scope for this adapter round")
    manifest = bundle.get("manifest") or {}
    if scope["dataset_name"] != manifest.get("dataset_name") or not isinstance(scope["dataset_name"], str):
        raise AdapterRefused("SCOPE_INVALID", "dataset_name must equal the candidate manifest dataset_name")
    repo = Path(repo).resolve()
    ns = Path(scope["namespace"])
    ns = ns if ns.is_absolute() else repo / ns
    if ns.resolve() != Path(namespace_dir).resolve():
        raise AdapterRefused("SCOPE_INVALID", "scope namespace differs from the namespace handed to the factory")
    if ns.resolve() != (repo / SIGNED_NAMESPACE).resolve() and not any(
        (repo / r).resolve() in ns.resolve().parents for r in ISOLATED_ROOTS
    ):
        raise AdapterRefused(
            "SCOPE_INVALID",
            f"namespace must be the signed knowledge namespace or live under {' or '.join(ISOLATED_ROOTS)}/",
        )
    if scope["allow_remote_writes"] is not True and purpose == "publish":
        raise AdapterRefused("REMOTE_WRITES_NOT_GRANTED", "publishing requires allow_remote_writes=true in the scope")
    if not isinstance(scope["allow_remote_writes"], bool) or not isinstance(scope["allow_retrieval"], bool):
        raise AdapterRefused("SCOPE_INVALID", "allow_remote_writes / allow_retrieval must be booleans")
    if purpose == "retrieve" and not scope["allow_retrieval"]:
        raise AdapterRefused("RETRIEVAL_NOT_GRANTED", "allow_retrieval must be true for a reader port")
    if scope.get("allow_parse", False) is not False:
        raise AdapterRefused(
            "SCOPE_INVALID", "automatic parsing is not granted: chunks are added manually (no double chunks)"
        )
    entries = bundle.get("entries") or []
    chunk_total = chunk_record_total(bundle.get("chunks_by_entry"))
    for key, need in (("max_documents", len(entries)), ("max_chunks", chunk_total)):
        lo, hi = SCOPE_LIMITS[key]
        val = scope[key]
        if not isinstance(val, int) or isinstance(val, bool) or not lo <= val <= hi or val < need:
            raise AdapterRefused("SCOPE_INVALID", f"{key} must be an int in [{lo},{hi}] and >= bundle need {need}")
    expected = scope.get("expected_dataset_id")
    if expected is not None and (not isinstance(expected, str) or not expected):
        raise AdapterRefused("SCOPE_INVALID", "expected_dataset_id must be null or a non-empty string")
    if expected and bundle.get("dataset_id") and expected != bundle["dataset_id"]:
        raise AdapterRefused("SCOPE_INVALID", "expected_dataset_id differs from the bundle dataset_id")
    return {**scope, "expected_dataset_id": expected, "namespace_dir": str(Path(namespace_dir)).replace("\\", "/")}


def load_scope(arg) -> dict:
    """--scope value: inline JSON or a JSON file inside the repository."""
    if not arg:
        raise AdapterRefused("SCOPE_REQUIRED", "--scope is required for --adapter sdk")
    text = arg.strip()
    if text.startswith("{"):
        try:
            scope = json.loads(text)
        except ValueError as ex:
            raise AdapterRefused("SCOPE_INVALID", f"scope is not JSON: {ex}") from ex
    else:
        path = Path(arg)
        path = path if path.is_absolute() else REPO / path
        try:
            if REPO.resolve() not in path.resolve().parents:
                raise AdapterRefused("SCOPE_INVALID", "scope file must live inside the repository")
            scope = json.loads(path.read_bytes().decode("utf-8"))
        except AdapterRefused:
            raise
        except (OSError, ValueError, UnicodeDecodeError) as ex:
            raise AdapterRefused("SCOPE_INVALID", f"scope file unreadable: {type(ex).__name__}") from ex
    if not isinstance(scope, dict):
        raise AdapterRefused("SCOPE_INVALID", "scope must be a JSON object")
    return scope


def check_client_module_path(arg) -> Path:
    """STATIC check only — no import, no exec, no client: the path must be an existing .py under an isolated root.

    Split out of load_client_module so the CLI can reject a forbidden module path before it verifies anything else,
    and so that a refused run never executes the module at all."""
    path = Path(arg)
    path = path if path.is_absolute() else REPO / path
    resolved = path.resolve()
    if (
        not any((REPO / r).resolve() in resolved.parents for r in ISOLATED_ROOTS)
        or resolved.suffix != ".py"
        or not resolved.is_file()
    ):
        raise AdapterRefused(
            "CLIENT_MODULE_PATH_FORBIDDEN",
            f"--client-module must be an existing .py under {' or '.join(ISOLATED_ROOTS)}/",
        )
    return resolved


def load_client_module(arg):
    """--client-module: a .py file under an isolated root exposing make_client() -> client.  None → the existing
    legitimate config factory (commerce_knowledge_release.make_client), which reads the deployed configuration and
    is therefore never used in this round.  The path check itself is `check_client_module_path`; this function is the
    only place that execs the module, and the CLI calls it only through a factory built after every check passed."""
    if not arg:
        return legacy.make_client
    resolved = check_client_module_path(arg)
    spec = importlib.util.spec_from_file_location(
        "kb_v3_client_module_" + hashlib.sha256(str(resolved).encode()).hexdigest()[:8], resolved
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    factory = getattr(module, "make_client", None)
    if not callable(factory):
        raise AdapterRefused("CLIENT_MODULE_INVALID", "client module does not define make_client()")
    return factory


# ------------------------------------------------------------------ factories (refuse first, construct last)


def _load_checked_bundle(approval, namespace_dir: Path, repo: Path):
    if not isinstance(approval, dict) or not approval.get("manifest_sha256"):
        raise AdapterRefused(
            "APPROVAL_REQUIRED", "an approval returned by commerce_knowledge_release_v3.load_approval is required"
        )
    namespace_dir = Path(namespace_dir)
    namespace_dir = namespace_dir if namespace_dir.is_absolute() else repo / namespace_dir
    try:
        bundle = v3.load_bundle_v2(
            namespace_dir,
            kb_version=KB_VERSION,
            stage="candidate",
            expected_manifest_sha256=approval["manifest_sha256"],
        )
    except v3.KnowledgeNotReady as ex:
        raise AdapterRefused("BUNDLE_NOT_READY", getattr(ex, "detail", str(ex))) from ex
    prov_path = (
        v3.bundle_paths(bundle["namespace_dir"], bundle["kb_version"], bundle["stage"])["dir"] / "provenance.json"
    )
    if not prov_path.exists():
        raise AdapterRefused("PROVENANCE_MISSING", str(prov_path))
    provenance = json.loads(prov_path.read_bytes().decode("utf-8"))
    if hashlib.sha256(v3.canon(provenance).encode("utf-8")).hexdigest() != bundle["manifest"].get("provenance_sha256"):
        raise AdapterRefused("PROVENANCE_SHA_MISMATCH", "provenance.json differs from the manifest fingerprint")
    bundle["provenance"] = provenance  # validate_approval reads bundle["provenance"] (same shape as publish_candidate)
    return bundle


def _revalidate(approval, bundle, repo, now):
    try:
        return pub.validate_approval(approval, bundle, Path(repo).resolve(), now=now())
    except KnowledgeReleaseError as ex:
        raise AdapterRefused(getattr(ex, "code", "APPROVAL_INVALID"), getattr(ex, "detail", str(ex))) from ex


def _client_from(factory, label):
    client = factory()
    missing = [m for m in ("get", "post", "delete") if not callable(getattr(client, m, None))]
    if missing:
        raise AdapterRefused("CLIENT_NOT_RAGFLOW", f"{label} returned {type(client).__name__} without {missing}")
    return client


def build_sdk_port(scope, approval, *, repo, namespace_dir, client_factory=None, now=None) -> RAGFlowSDKPort:
    """Publisher port.  Every refusal below happens BEFORE `client_factory()` is called."""
    repo = Path(repo).resolve()
    clock = now or _utc_now
    bundle = _load_checked_bundle(approval, namespace_dir, repo)
    scope = validate_scope(scope, bundle=bundle, namespace_dir=Path(namespace_dir), repo=repo)
    _revalidate(approval, bundle, repo, clock)
    client = _client_from(client_factory or legacy.make_client, "client_factory")
    return RAGFlowSDKPort(client, scope=scope, approval=approval, bundle=bundle, repo=repo, clock=clock)


def binding_document_ids(bindings, dataset_id) -> list:
    """Every entry of a bindings map → its document id, consumed AS the publisher wrote it.

    The v3 publisher stores one identity object per entry — {"dataset_id","doc_id","chunk_id"} — and this helper
    consumes that object without asking anyone upstream to flatten it and without dropping a field.  The legacy
    string form (entry → document id) stays accepted as an explicit, single-form contract; a map that mixes both
    forms, is empty, repeats a document id, or points at another dataset is refused."""
    docs, forms = [], set()
    for entry_id, value in (bindings or {}).items():
        if isinstance(value, dict):
            forms.add("object")
            if set(value) != {"dataset_id", "doc_id", "chunk_id"}:
                raise v3.KnowledgeNotReady(
                    "BINDINGS_INVALID", f"binding {entry_id!r} must carry exactly dataset_id/doc_id/chunk_id"
                )
            for key in ("dataset_id", "doc_id", "chunk_id"):
                if not isinstance(value[key], str) or not value[key]:
                    raise v3.KnowledgeNotReady(
                        "BINDINGS_INVALID", f"binding {entry_id!r}.{key} must be a non-empty string"
                    )
            if value["dataset_id"] != dataset_id:
                raise v3.KnowledgeNotReady(
                    "BINDINGS_DATASET_MISMATCH",
                    f"binding {entry_id!r} points at dataset {value['dataset_id']!r}, not {dataset_id!r}",
                )
            docs.append(value["doc_id"])
        elif isinstance(value, str) and value:
            forms.add("string")
            docs.append(value)
        else:
            raise v3.KnowledgeNotReady(
                "BINDINGS_INVALID", f"binding {entry_id!r} must be an identity object or a document id string"
            )
    if len(forms) > 1:
        raise v3.KnowledgeNotReady("BINDINGS_INVALID", "bindings mix identity objects and bare document ids")
    if len(set(docs)) != len(docs):
        raise v3.KnowledgeNotReady("BINDINGS_INVALID", "two entries are bound to the same document id")
    return sorted(docs)


def build_sdk_reader(scope, approval, *, repo, namespace_dir, client_factory=None, now=None) -> RAGFlowReaderPort:
    """Reader port for a bundle that already carries a dataset binding (released bundles).  Candidate bundles have no
    dataset_id → NOT_READY before any client construction; use `reader_port_from_bindings` for the bindings file the
    publisher wrote after a committed run."""
    repo = Path(repo).resolve()
    bundle = _load_checked_bundle(approval, namespace_dir, repo)
    scope = validate_scope(scope, bundle=bundle, namespace_dir=Path(namespace_dir), repo=repo, purpose="retrieve")
    if not bundle.get("dataset_id"):
        raise AdapterRefused("NO_DATASET_BINDING", "candidate bundle has no dataset binding; nothing to retrieve from")
    _revalidate(approval, bundle, repo, now or _utc_now)
    client = _client_from(client_factory or legacy.make_client, "client_factory")
    docs = binding_document_ids(bundle.get("bindings") or {}, bundle["dataset_id"])
    return RAGFlowReaderPort(client, dataset_id=bundle["dataset_id"], document_ids=docs or None)


def reader_port_from_bindings(
    client, bindings_payload, *, expected_kb_version=KB_VERSION, expected_manifest_sha256=None
) -> RAGFlowReaderPort:
    """Build the reader port from the bindings file the v3 publisher wrote after a committed run
    ({"kb_version","manifest_sha256","dataset_id","bindings":{entry_id: {"dataset_id","doc_id","chunk_id"}}}).
    The publisher's identity objects are consumed as they are; see `binding_document_ids` for the accepted contract."""
    if not isinstance(bindings_payload, dict):
        raise v3.KnowledgeNotReady("BINDINGS_INVALID", "bindings payload must be an object")
    if bindings_payload.get("kb_version") != expected_kb_version:
        raise v3.KnowledgeNotReady(
            "BINDINGS_KB_MISMATCH",
            f"bindings kb_version {bindings_payload.get('kb_version')!r} != {expected_kb_version!r}",
        )
    if expected_manifest_sha256 and bindings_payload.get("manifest_sha256") != expected_manifest_sha256:
        raise v3.KnowledgeNotReady("BINDINGS_MANIFEST_MISMATCH", "bindings were written for another manifest")
    ds = bindings_payload.get("dataset_id")
    bindings = bindings_payload.get("bindings")
    if not isinstance(ds, str) or not ds or not isinstance(bindings, dict) or not bindings:
        raise v3.KnowledgeNotReady("BINDINGS_INVALID", "bindings need a dataset_id and a non-empty entry→document map")
    return RAGFlowReaderPort(client, dataset_id=ds, document_ids=binding_document_ids(bindings, ds))


# ------------------------------------------------------------------ transport classification

_TIMEOUT_NAMES = {"Timeout", "ConnectTimeout", "ReadTimeout", "TimeoutError"}
_CONNECT_NAMES = {"ConnectionError", "ConnectError", "ConnectionResetError", "ProtocolError"}


def classify_transport_exception(ex, method: str):
    """(code, detail) for transport failures or None when the exception is not a transport failure (re-raised as is).
    Mutations never become a definite failure on a transport error: the request may have been applied."""
    name, mod = type(ex).__name__, type(ex).__module__
    mutation = method != "GET"
    if TransportUnknownOutcome is not None and isinstance(ex, TransportUnknownOutcome):
        return "UNKNOWN_OUTCOME", f"{getattr(ex, 'code', name)}: {_mask(ex)}"
    if TransportError is not None and isinstance(ex, TransportError):
        return getattr(ex, "code", None) or "TRANSPORT_ERROR", _mask(ex)
    if (requests is not None and isinstance(ex, requests.Timeout)) or (name == "TimeoutError" and mod == "builtins"):
        return ("UNKNOWN_OUTCOME" if mutation else "TIMEOUT"), f"requests.Timeout: {_mask(ex)}"
    if (requests is not None and isinstance(ex, requests.ConnectionError)) or (
        name == "ConnectionError" and mod == "builtins"
    ):
        return ("UNKNOWN_OUTCOME" if mutation else "CONNECTION_REFUSED"), f"{name}: {_mask(ex)}"
    if name in _TIMEOUT_NAMES and mod.startswith("httpx"):
        return ("UNKNOWN_OUTCOME" if mutation else "TIMEOUT"), f"{name}: {_mask(ex)}"
    if name in _CONNECT_NAMES and mod.startswith("httpx"):
        return ("UNKNOWN_OUTCOME" if mutation else "CONNECTION_REFUSED"), f"{name}: {_mask(ex)}"
    return None


# ------------------------------------------------------------------ publisher port (signed wire through the SDK client)


class RAGFlowSDKPort:
    """get/post/delete in the ragflow_sdk.RAGFlow call shape, executed by the injected client, with identity pinning,
    route allow-list, wire-level approval recheck and typed refusals.  Also hosts the SDK-class operations."""

    ROUTE = re.compile(r"^/datasets(?:/(?P<ds>[^/]+))?(?:/documents(?:/(?P<doc>[^/]+))?(?P<chunks>/chunks)?)?$")
    PARSE_ROUTE = re.compile(r"^/datasets/[^/]+/chunks$")

    def __init__(self, client, *, scope: dict, approval: dict, bundle: dict, repo: Path, clock=None):
        self._client = client
        self._scope = scope
        self._approval = approval
        self._bundle = bundle
        self._repo = Path(repo).resolve()
        self._clock = clock or _utc_now
        self.dataset_id = scope.get("expected_dataset_id")
        self.dataset_name = scope["dataset_name"]
        self.calls: list[dict] = []
        self.refusals: list[dict] = []
        self.last_diagnostics: dict = {}
        self.latched = False
        self.mutations = 0
        # Ownership and object scope: a request URI never grants ownership, and only the candidate's own documents
        # and slices may be created, within the scope's quotas. Only complete enumerations and confirmed writes
        # contribute to the quota snapshots.
        self._pin_source = "scope_expected_id" if self.dataset_id else None
        self._verified: set = set()
        self._datasets_seen: list = []
        self._docs: dict = {}
        self._chunks: dict = {}
        self._max_documents = int(scope["max_documents"])
        self._max_chunks = int(scope["max_chunks"])
        self._entry_by_doc_name = {
            pub.OWN_DOC_PREFIX + e["entry_id"] + ".txt": e for e in (bundle.get("entries") or [])
        }

    # ---- call surface used by the signed helpers and by ragflow_sdk modules (Base.post/get pass positionally)
    def get(self, path, params=None, json=None):
        return self._request("GET", path, params=params)

    def post(self, path, json=None, stream=False, files=None):
        return self._request("POST", path, json_body=json, files=files)

    def delete(self, path, json=None):
        return self._request("DELETE", path, json_body=json)

    def put(self, path, json=None):
        raise self._refuse("PUT", path, "ROUTE_FORBIDDEN", "PUT is not part of the signed wire")

    def patch(self, path, json=None):
        raise self._refuse("PATCH", path, "ROUTE_FORBIDDEN", "PATCH is not part of the signed wire")

    rm = delete  # ragflow_sdk Base.rm delegates to self.rag.delete

    # ---- refusal bookkeeping
    def _refuse(self, method, path, code, detail, *, latch=False):
        diag = {
            "method": method,
            "path": str(path),
            "code": code,
            "detail": detail,
            "at": self._clock().isoformat(timespec="seconds"),
        }
        self.last_diagnostics = diag
        self.refusals.append(diag)
        if latch:
            self.latched = True
        return AdapterRefused(code, f"{method} {path}: {detail}")

    def _check_ds(self, ds_id, method, path):
        """A pinned id is a CONSTRAINT, never a grant: it can only refuse a foreign URI, it never turns a foreign URI
        into an owned dataset (that is `_require_owned`, and only for a proven target)."""
        if self.dataset_id is not None and ds_id != self.dataset_id:
            raise self._refuse(
                method,
                path,
                "DATASET_IDENTITY_MISMATCH",
                f"port is pinned to dataset {self.dataset_id!r}; {ds_id!r} is a different dataset",
            )

    def _require_owned(self, ds_id, method, path):
        """Require a unique public-list entry that matches both the dataset id and the approved name."""
        self._check_ds(ds_id, method, path)
        if ds_id in self._verified:
            return
        self.get("/datasets", params={"page": 1, "page_size": 100})
        rows = self._datasets_seen
        if len(rows) >= 100:
            raise self._refuse(
                method,
                path,
                "DATASET_IDENTITY_UNVERIFIED",
                "the public dataset list page is full; ownership cannot be proven from a partial page",
            )
        same = [d for d in rows if isinstance(d.get("name"), str) and d["name"] == self.dataset_name]
        if len(same) != 1 or same[0].get("id") != ds_id:
            raise self._refuse(
                method,
                path,
                "DATASET_IDENTITY_UNVERIFIED",
                f"dataset {ds_id!r} is not the authorised target {self.dataset_name!r} in the public dataset list",
            )
        self._verified.add(ds_id)
        if self.dataset_id is None:
            self.dataset_id, self._pin_source = ds_id, "verified_same_name"

    def _guard_create(self, method, path, json_body):
        """POST /datasets: the target name must be exactly the authorised candidate name, and a port that already owns
        a dataset may not create a second one.  Refused before the request leaves."""
        if self.dataset_id is not None:
            raise self._refuse(
                method,
                path,
                "DATASET_IDENTITY_MISMATCH",
                f"the port already owns dataset {self.dataset_id!r}; creating another dataset is out of scope",
            )
        if not isinstance(json_body, dict) or json_body.get("name") != self.dataset_name:
            raise self._refuse(
                method,
                path,
                "DATASET_NAME_NOT_AUTHORIZED",
                f"only the authorised dataset name {self.dataset_name!r} may be created",
            )

    def _doc_snapshot(self, ds_id):
        if ds_id not in self._docs:
            self.enumerate_documents(ds_id)
        return self._docs[ds_id]

    def _chunk_snapshot(self, ds_id, doc_id):
        key = (ds_id, doc_id)
        if key not in self._chunks:
            self.enumerate_chunks(ds_id, doc_id)
        return self._chunks[key]

    def _guard_upload(self, method, path, ds_id, files):
        """POST /datasets/{id}/documents: only a candidate document (exact name AND exact bytes) may be created, never
        more than max_documents, and never a blind re-creation of a document that is already there."""
        if not isinstance(files, (list, tuple)) or len(files) != 1:
            raise self._refuse(method, path, "DOCUMENT_NOT_AUTHORIZED", "one candidate document is required per upload")
        part = files[0]
        if (
            not isinstance(part, (list, tuple))
            or len(part) != 2
            or part[0] != "file"
            or not isinstance(part[1], (list, tuple))
            or len(part[1]) != 2
        ):
            raise self._refuse(method, path, "DOCUMENT_NOT_AUTHORIZED", "invalid candidate document multipart field")
        name, blob = part[1]
        entry = self._entry_by_doc_name.get(name) if isinstance(name, str) else None
        if entry is None:
            raise self._refuse(
                method,
                path,
                "DOCUMENT_NOT_AUTHORIZED",
                f"{name!r} is not a candidate document of {self.dataset_name!r}",
            )
        expected = v3.chunk_content(entry, KB_VERSION).encode("utf-8")
        if not isinstance(blob, (bytes, bytearray)) or bytes(blob) != expected:
            raise self._refuse(
                method,
                path,
                "DOCUMENT_CONTENT_NOT_AUTHORIZED",
                f"document {name!r} must carry exactly the authorised slice of {entry['entry_id']}",
            )
        docs = self._doc_snapshot(ds_id)
        if name in docs.values():
            raise self._refuse(
                method,
                path,
                "DOCUMENT_ALREADY_EXISTS",
                f"document {name!r} already exists in {ds_id!r}; an unknown outcome is recovered read-only, never re-created",
            )
        if len(docs) >= self._max_documents:
            raise self._refuse(
                method,
                path,
                "DOCUMENT_LIMIT_EXCEEDED",
                f"{len(docs)} documents already exist in {ds_id!r}; max_documents={self._max_documents}",
            )
        return entry

    def _guard_chunk(self, method, path, ds_id, doc_id, json_body):
        """POST /datasets/{id}/documents/{doc}/chunks: only the authorised slice of an authorised candidate document
        may be created, never beyond max_chunks, and never a blind re-creation of a slice that already exists."""
        docs = self._doc_snapshot(ds_id)
        name = docs.get(doc_id)
        entry = self._entry_by_doc_name.get(name) if isinstance(name, str) else None
        if entry is None:
            raise self._refuse(
                method,
                path,
                "CHUNK_DOCUMENT_NOT_AUTHORIZED",
                f"document {doc_id!r} is not an authorised candidate document of {self.dataset_name!r}",
            )
        expected = v3.chunk_content(entry, KB_VERSION)
        content = json_body.get("content") if isinstance(json_body, dict) else None
        if not isinstance(content, str) or content != expected:
            raise self._refuse(
                method,
                path,
                "CHUNK_CONTENT_NOT_AUTHORIZED",
                f"the chunk content must be exactly the authorised slice of {entry['entry_id']}",
            )
        chunks = self._chunk_snapshot(ds_id, doc_id)
        if expected in chunks.values():
            raise self._refuse(
                method,
                path,
                "CHUNK_ALREADY_EXISTS",
                f"document {doc_id!r} already carries the authorised slice; it is never re-created blindly",
            )
        total = sum(len(self._chunk_snapshot(ds_id, item)) for item in docs)
        if total + 1 > self._max_chunks:
            raise self._refuse(
                method,
                path,
                "CHUNK_LIMIT_EXCEEDED",
                f"{total} chunks already exist in {ds_id!r}; max_chunks={self._max_chunks}",
            )
        return entry

    def _recheck(self, method, path) -> datetime:
        """Verify wire approval, expiration and source fingerprints using the current clock."""
        checked_at = self._clock()
        try:
            pub.validate_approval(self._approval, self._bundle, self._repo, now=checked_at)
        except KnowledgeReleaseError as ex:
            raise self._refuse(
                method,
                path,
                getattr(ex, "code", "APPROVAL_INVALID"),
                f"wire recheck before mutation: {getattr(ex, 'detail', ex)}",
                latch=True,
            ) from ex
        return checked_at

    def _route(self, method, path):
        if not isinstance(path, str):
            raise self._refuse(method, path, "ROUTE_FORBIDDEN", "path must be a string")
        if self.PARSE_ROUTE.match(path):
            raise self._refuse(
                method,
                path,
                "PARSE_FORBIDDEN",
                "automatic parsing is forbidden: chunks are added manually (no double chunks)",
            )
        if method == "POST" and path == "/retrieval":
            if not self._scope["allow_retrieval"]:
                raise self._refuse(method, path, "ROUTE_FORBIDDEN", "retrieval is not granted by the scope")
            return {"retrieval": True, "mutation": False}
        if method == "DELETE":
            raise self._refuse(method, path, "DELETE_FORBIDDEN", "the v3 publisher never deletes remote data")
        m = self.ROUTE.match(path)
        if not m:
            raise self._refuse(method, path, "ROUTE_FORBIDDEN", "route outside the allow-list")
        ds, doc, chunks = m.group("ds"), m.group("doc"), bool(m.group("chunks"))
        if method == "GET":  # read-only: dataset list, document list, chunk list, document download
            allowed = (
                (ds is None and doc is None)
                or (ds is not None and doc is None)
                or (ds is not None and doc is not None and chunks)
                or (ds is not None and doc is not None and not chunks)
            )
            if not allowed:
                raise self._refuse(method, path, "ROUTE_FORBIDDEN", "GET route outside the allow-list")
            return {"download": ds is not None and doc is not None and not chunks, "mutation": False}
        if method == "POST":
            allowed = (ds is None) or (ds is not None and doc is None and not chunks) or (ds is not None and chunks)
            if not allowed:
                raise self._refuse(method, path, "ROUTE_FORBIDDEN", "POST route outside the allow-list")
            return {"create": ds is None, "upload": ds is not None and doc is None, "mutation": True}
        raise self._refuse(method, path, "ROUTE_FORBIDDEN", f"{method} is not part of the signed wire")

    def _invalidate_snapshots(self):
        """A mutation whose answer did not arrive cleanly may already have been applied remotely.

        The next write decision then re-reads the public lists instead of trusting an earlier page, so an accepted
        but unconfirmed upload is recovered read-only and never blindly created a second time.
        """
        self._docs.clear()
        self._chunks.clear()

    def _request(self, method, path, *, params=None, json_body=None, files=None):
        kind = self._route(method, path)
        m = self.ROUTE.match(path) if isinstance(path, str) else None
        ds, doc = (m.group("ds"), m.group("doc")) if m else (None, None)
        if kind.get("mutation"):
            if self.latched:
                raise self._refuse(
                    method, path, "PORT_REFUSED_LATCHED", "the port stopped writing after an earlier refusal"
                )
            self._recheck(method, path)
            if kind.get("create"):
                self._guard_create(method, path, json_body)
            else:
                self._require_owned(ds, method, path)  # ownership first: a URI alone never grants it
                if kind.get("upload"):
                    self._guard_upload(method, path, ds, files)
                else:
                    self._guard_chunk(method, path, ds, doc, json_body)
            # Ownership and quota checks may block on GETs while the approval or its sources change.
            checked_at = self._recheck(method, path)
        else:
            if ds is not None:
                self._check_ds(ds, method, path)
            checked_at = self._clock()
        self.calls.append({"method": method, "path": path, "at": checked_at.isoformat(timespec="seconds")})
        try:
            if method == "GET":
                resp = self._client.get(path, params=params)
            else:
                resp = self._client.post(path, json=json_body, files=files)
                if kind.get("mutation"):  # POST /retrieval is a read, not a remote mutation
                    self.mutations += 1
        except AdapterRefused:
            raise
        except Exception as ex:
            cls = classify_transport_exception(ex, method)
            if cls is None:
                raise
            code, detail = cls
            if kind.get("mutation"):
                self._invalidate_snapshots()
            raise self._refuse(method, path, code, detail, latch=(code == "RATE_LIMITED")) from ex
        try:
            return self._validate(method, path, resp, kind, files, json_body)
        except AdapterRefused:
            if kind.get("mutation"):  # the remote may already hold the object
                self._invalidate_snapshots()
            raise

    def _validate(self, method, path, resp, kind, files, json_body=None):
        status = getattr(resp, "status_code", None)
        if not isinstance(status, int):
            raise self._refuse(
                method, path, "BAD_RESPONSE", f"client returned {type(resp).__name__} without an integer status_code"
            )
        if status == 429:
            raise self._refuse(
                method,
                path,
                "RATE_LIMITED",
                "HTTP 429: the server refused the request; the port stops writing",
                latch=True,
            )
        if status >= 500:
            raise self._refuse(method, path, "SERVER_ERROR", f"HTTP {status}")
        if status >= 400:
            raise self._refuse(method, path, "HTTP_ERROR", f"HTTP {status}")
        if kind.get("download"):
            try:
                body = resp.json()
            except ValueError:
                return resp  # raw document bytes: the SDK decides (Document.download)
            if isinstance(body, dict) and "code" in body:
                self._check_code(method, path, body)  # raises for code != 0; a code-0 JSON body is left to the SDK
            return resp
        try:
            body = resp.json()
        except ValueError as ex:
            raise self._refuse(method, path, "BAD_BODY", f"non-JSON response: {type(ex).__name__}") from ex
        if not isinstance(body, dict):
            raise self._refuse(method, path, "BAD_BODY", "response body is not a JSON object")
        self._check_code(method, path, body)
        data = body.get("data")
        m = self.ROUTE.match(path) if isinstance(path, str) else None
        ds, doc = (m.group("ds"), m.group("doc")) if m else (None, None)
        if method == "POST" and kind.get("create"):
            ds_id = data.get("id") if isinstance(data, dict) else None
            if not isinstance(ds_id, str) or not ds_id:
                raise self._refuse(method, path, "DATASET_CREATE_NO_ID", "create response carries no dataset id")
            self.dataset_id = ds_id
            self._pin_source = "create_response"
            self._require_owned(ds_id, method, path)
        elif method == "POST" and kind.get("upload"):
            if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
                raise self._refuse(
                    method, path, "DOC_CREATE_MALFORMED", "upload must return exactly one document object"
                )
            doc = data[0]
            if not isinstance(doc.get("id"), str) or not doc["id"]:
                raise self._refuse(method, path, "DOC_CREATE_NO_ID", "upload response carries no document id")
            sent = files[0][1][0] if files else None
            if sent is not None and doc.get("name") != sent:
                raise self._refuse(
                    method,
                    path,
                    "DOC_CREATE_NAME_MISMATCH",
                    f"uploaded {sent!r} but server returned {doc.get('name')!r}",
                )
            if ds is not None:  # keep the scope snapshot exact for the next write
                self._docs.setdefault(ds, {})[doc["id"]] = doc.get("name")
        elif method == "POST" and kind.get("mutation") and not kind.get("create"):
            chunk = data.get("chunk") if isinstance(data, dict) else None
            if not isinstance(chunk, dict) or not isinstance(chunk.get("id"), str) or not chunk["id"]:
                raise self._refuse(method, path, "CHUNK_CREATE_NO_ID", "chunk response carries no chunk id")
            if ds is not None and doc is not None:
                content = json_body.get("content") if isinstance(json_body, dict) else None
                self._chunks.setdefault((ds, doc), {})[chunk["id"]] = content
        elif method == "POST" and path == "/retrieval":
            if not isinstance(data, dict) or not isinstance(data.get("chunks"), list):
                raise self._refuse(method, path, "BAD_BODY", "retrieval response has no data.chunks list")
        elif method == "GET":
            if path == "/datasets":
                if not isinstance(data, list) or not all(
                    isinstance(d, dict) and isinstance(d.get("id"), str) for d in data
                ):
                    raise self._refuse(method, path, "BAD_BODY", "dataset list is not a list of objects with id")
                self._datasets_seen = data  # a public baseline; it pins nothing
            elif kind.get("docs_list", True) and path.endswith("/documents"):
                items = data.get("docs") if isinstance(data, dict) else data
                if not isinstance(items, list) or not all(
                    isinstance(d, dict) and isinstance(d.get("id"), str) for d in items
                ):
                    raise self._refuse(method, path, "BAD_BODY", "document list is neither a list nor {docs:[…]}")
            elif path.endswith("/chunks"):
                items = data.get("chunks") if isinstance(data, dict) else data
                if not isinstance(items, list) or not all(
                    isinstance(c, dict) and isinstance(c.get("id"), str) for c in items
                ):
                    raise self._refuse(method, path, "BAD_BODY", "chunk list is neither a list nor {chunks:[…]}")
        return resp

    def _check_code(self, method, path, body):
        code = body.get("code")
        if code != 0:
            message = _mask(body.get("message", body))
            raise self._refuse(
                method,
                path,
                "SERVER_ERROR_BODY" if isinstance(code, int) and code >= 500 else "REQUEST_REJECTED",
                f"server code {code!r}: {message}",
            )

    # ---- enumeration (signed v1 wire, both documented list shapes, paged, de-duplicated, stable ids)
    def _enumerate(self, dataset_id, suffix, item_key, label_key, codes, *, page_size, max_pages):
        self._check_ds(dataset_id, "GET", f"/datasets/{dataset_id}{suffix}")
        seen: dict[str, str] = {}
        for page in range(1, max_pages + 1):
            resp = self.get(f"/datasets/{dataset_id}{suffix}", params={"page": page, "page_size": page_size})
            data = resp.json()["data"]
            items = data.get(item_key) if isinstance(data, dict) else data
            if not isinstance(items, list):
                raise self._refuse("GET", suffix, codes["malformed"], f"page {page} is not a list")
            if not items:
                break
            fresh = 0
            for it in items:
                if not isinstance(it, dict) or not isinstance(it.get("id"), str) or not it["id"]:
                    raise self._refuse("GET", suffix, codes["malformed"], f"page {page} holds an item without id")
                label = it.get(label_key)
                if it["id"] in seen:
                    if seen[it["id"]] != label:
                        raise self._refuse(
                            "GET", suffix, codes["conflict"], f"id {it['id']!r} appears with two different payloads"
                        )
                    continue
                seen[it["id"]] = label
                fresh += 1
            if len(items) < page_size:
                break
            if fresh == 0:
                raise self._refuse("GET", suffix, codes["stalled"], f"page {page} repeats earlier ids only")
        else:
            raise self._refuse("GET", suffix, codes["limit"], f"more than {page_size * max_pages} items")
        return [{"id": k, "value": v} for k, v in sorted(seen.items())]

    def enumerate_documents(self, dataset_id, *, page_size=100, max_pages=10) -> list[dict]:
        """Sorted [{'id','name'}] of the dataset's documents (signed GET /datasets/{id}/documents; list or {docs} shape)."""
        rows = self._enumerate(
            dataset_id,
            "/documents",
            "docs",
            "name",
            {
                "malformed": "DOC_LIST_MALFORMED",
                "conflict": "DOC_IDENTITY_CONFLICT",
                "stalled": "DOC_PAGE_STALLED",
                "limit": "DOC_PAGE_LIMIT_EXCEEDED",
            },
            page_size=page_size,
            max_pages=max_pages,
        )
        self._docs[dataset_id] = {r["id"]: r["value"] for r in rows}
        return [{"id": r["id"], "name": r["value"]} for r in rows]

    def enumerate_chunks(self, dataset_id, doc_id, *, page_size=100, max_pages=20) -> list[dict]:
        """Sorted [{'id','content'}] of one document's chunks (signed GET …/chunks; list or {chunks} shape)."""
        self._check_ds(dataset_id, "GET", f"/datasets/{dataset_id}/documents/{doc_id}/chunks")
        rows = self._enumerate(
            dataset_id,
            f"/documents/{doc_id}/chunks",
            "chunks",
            "content",
            {
                "malformed": "CHUNK_LIST_MALFORMED",
                "conflict": "CHUNK_IDENTITY_CONFLICT",
                "stalled": "CHUNK_PAGE_STALLED",
                "limit": "CHUNK_PAGE_LIMIT_EXCEEDED",
            },
            page_size=page_size,
            max_pages=max_pages,
        )
        self._chunks[(dataset_id, doc_id)] = {r["id"]: r["value"] for r in rows}
        return [{"id": r["id"], "content": r["value"]} for r in rows]

    # ---- SDK-class operations: REAL ragflow_sdk code builds the wire; the port is passed as the SDK's `rag`
    def _sdk(self, name):
        classes = _load_sdk()
        if not classes:
            raise AdapterRefused("SDK_NOT_INSTALLED", _SDK["error"] or "ragflow_sdk missing")
        return classes[name]

    def upload_document(self, dataset_id, display_name: str, blob: bytes) -> dict:
        """DataSet.upload_documents([...]) → exactly one Document with the sent name (multipart built by the SDK)."""
        self._check_ds(dataset_id, "POST", f"/datasets/{dataset_id}/documents")
        data_set = self._sdk("DataSet")(self, {"id": dataset_id, "name": self.dataset_name})
        docs = data_set.upload_documents([{"display_name": display_name, "blob": blob}])
        if not isinstance(docs, list) or len(docs) != 1:
            raise AdapterRefused(
                "DOC_CREATE_MALFORMED",
                f"SDK returned {len(docs) if isinstance(docs, list) else type(docs).__name__} documents",
            )
        doc = docs[0]
        if _get(doc, "name") != display_name or not isinstance(_get(doc, "id"), str):
            raise AdapterRefused("DOC_CREATE_NAME_MISMATCH", "SDK document does not echo the sent display_name")
        return {"id": doc.id, "name": doc.name}

    def add_chunk(self, dataset_id, doc_id, content: str, keywords: list) -> dict:
        """Document.add_chunk — NB: the SDK body also carries tag_kwd=[] and questions=[] which the deployed server has
        not been verified to accept (KB514G verified the minimal body, which the signed v3 helper keeps sending)."""
        self._check_ds(dataset_id, "POST", f"/datasets/{dataset_id}/documents/{doc_id}/chunks")
        document = self._sdk("Document")(self, {"id": doc_id, "dataset_id": dataset_id})
        chunk = document.add_chunk(content, important_keywords=list(keywords))
        if not isinstance(_get(chunk, "id"), str):
            raise AdapterRefused("CHUNK_CREATE_NO_ID", "SDK chunk has no id")
        return {"id": chunk.id}

    def download_document(self, dataset_id, doc_id, *, max_bytes=DOWNLOAD_MAX_BYTES) -> bytes:
        """Document.download() → raw bytes (the SDK returns res.content for non-JSON bodies)."""
        self._check_ds(dataset_id, "GET", f"/datasets/{dataset_id}/documents/{doc_id}")
        document = self._sdk("Document")(self, {"id": doc_id, "dataset_id": dataset_id})
        try:
            content = document.download()
        except AdapterRefused:
            raise
        except Exception as ex:
            cls = classify_transport_exception(ex, "GET")
            if cls:
                raise self._refuse("GET", f"/datasets/{dataset_id}/documents/{doc_id}", cls[0], cls[1]) from ex
            raise self._refuse(
                "GET", f"/datasets/{dataset_id}/documents/{doc_id}", "DOWNLOAD_REJECTED", _mask(ex)
            ) from ex
        if not isinstance(content, (bytes, bytearray)):
            raise AdapterRefused("BAD_BODY", f"download returned {type(content).__name__}, not bytes")
        if len(content) > max_bytes:
            raise AdapterRefused("DOCUMENT_TOO_LARGE", f"{len(content)} bytes > cap {max_bytes}")
        return bytes(content)

    def verify_document_readback(self, dataset_id, doc_id, expected_bytes: bytes) -> dict:
        """Original-text read-back: the downloaded bytes must hash to the uploaded bytes' sha256."""
        got = self.download_document(dataset_id, doc_id)
        digest = hashlib.sha256(got).hexdigest()
        expected = hashlib.sha256(expected_bytes).hexdigest()
        if digest != expected:
            raise AdapterRefused("DOCUMENT_READBACK_MISMATCH", f"downloaded sha256 {digest} != uploaded {expected}")
        return {"id": doc_id, "bytes": len(got), "sha256": digest}


# ------------------------------------------------------------------ reader port (retrieval through RAGFlow.retrieve)


class RAGFlowReaderPort:
    """Injection object for commerce_knowledge_v3.CommerceKnowledgeV3(rf=…).  Enforces the bound dataset and
    document scope on the request, executes the installed SDK's RAGFlow.retrieve, validates the response shape
    and never turns an error into an empty list.  Cross-checks of kb_version / entry / content sha stay with the
    signed reader (fail-closed there); this port de-duplicates a chunk id only when the two rows carry the same
    body, dataset and document, and refuses the whole result when the same id contradicts itself."""

    max_page_size = 100

    def __init__(self, client, *, dataset_id, document_ids=None):
        if not isinstance(dataset_id, str) or not dataset_id:
            raise v3.KnowledgeNotReady("DATASET_ID_REQUIRED", "reader port needs the bound dataset id")
        docs = None
        if document_ids is not None:
            if (
                not isinstance(document_ids, (list, tuple))
                or not document_ids
                or not all(isinstance(d, str) and d for d in document_ids)
                or len(set(document_ids)) != len(document_ids)
            ):
                raise v3.KnowledgeNotReady("DOCUMENT_SCOPE_INVALID", "document_ids must be unique non-empty strings")
            docs = sorted(document_ids)
        self._client = client
        self.dataset_id = dataset_id
        self.document_ids = docs
        self.calls: list[dict] = []
        self.last_diagnostics: dict = {}

    def retrieve(self, dataset_ids, question, document_ids=None, **kw):
        if not isinstance(dataset_ids, (list, tuple)) or tuple(dataset_ids) != (self.dataset_id,):
            raise v3.KnowledgeNotReady(
                "DATASET_IDENTITY_MISMATCH",
                f"retrieval asked for {dataset_ids!r}; port is bound to {self.dataset_id!r}",
            )
        if document_ids is None:
            docs = self.document_ids  # the full binding, sorted
        else:
            if (
                not isinstance(document_ids, (list, tuple))
                or not document_ids
                or not all(isinstance(d, str) and d for d in document_ids)
                or len(set(document_ids)) != len(document_ids)
            ):
                raise v3.KnowledgeNotReady(
                    "DOCUMENT_SCOPE_INVALID", "an explicit document_ids request must be unique non-empty strings"
                )
            docs = sorted(document_ids)
            if self.document_ids is not None and not set(docs) <= set(self.document_ids):
                raise v3.KnowledgeNotReady(
                    "DOCUMENT_SCOPE_MISMATCH", "retrieval asked for documents outside the binding"
                )
        page_size = kw.get("page_size", 30)
        if not isinstance(page_size, int) or isinstance(page_size, bool) or page_size < 1:
            raise v3.KnowledgeNotReady(
                "RETRIEVAL_PARAM_INVALID", f"page_size must be a positive int, got {page_size!r}"
            )
        if page_size > self.max_page_size:
            kw = {**kw, "page_size": self.max_page_size}
        self.calls.append(
            {
                "method": "POST",
                "path": "/retrieval",
                "dataset_ids": [self.dataset_id],
                "document_ids": docs,
                "top_k": kw.get("top_k"),
                "page_size": kw.get("page_size"),
            }
        )
        try:
            chunks = self._client.retrieve(dataset_ids=[self.dataset_id], question=question, document_ids=docs, **kw)
        except v3.KnowledgeNotReady:
            raise
        except Exception as ex:
            cls = classify_transport_exception(ex, "POST")
            code, detail = cls or ("RETRIEVAL_ADAPTER_ERROR", f"{type(ex).__name__}: {_mask(ex)}")
            raise v3.KnowledgeNotReady(
                "RETRIEVAL_ADAPTER_ERROR" if code in ("UNKNOWN_OUTCOME",) else code, detail
            ) from ex
        if chunks is None or not isinstance(chunks, (list, tuple)):
            raise v3.KnowledgeNotReady(
                "RETRIEVAL_ADAPTER_ERROR", f"adapter returned {type(chunks).__name__}, not a list of chunks"
            )
        kept, duplicates, foreign = [], [], []
        seen: dict = {}
        for ch in chunks:
            cid, content = _get(ch, "id"), _get(ch, "content")
            if not isinstance(cid, str) or not cid or not isinstance(content, str):
                raise v3.KnowledgeNotReady(
                    "RETRIEVAL_ADAPTER_ERROR", "chunk without id/content in the retrieval response"
                )
            row_ds = _get(ch, "dataset_id") or self.dataset_id
            row_doc = _get(ch, "document_id")
            if cid in seen:
                if seen[cid] != (content, row_ds, row_doc):
                    raise v3.KnowledgeNotReady(
                        "RETRIEVAL_CHUNK_IDENTITY_CONFLICT",
                        f"chunk id {cid!r} came back with a contradicting body/dataset/document; the whole result is refused",
                    )
                duplicates.append(cid)  # same id, same body: an exact repeat is de-duplicated
                continue
            seen[cid] = (content, row_ds, row_doc)
            if row_ds != self.dataset_id or (docs is not None and row_doc and row_doc not in docs):
                foreign.append(cid)
            kept.append(ch)
        self.last_diagnostics = {
            "returned": len(chunks),
            "kept": len(kept),
            "duplicates": duplicates,
            "foreign_ids_counted_not_dropped": foreign,
            "page_size": kw.get("page_size"),
            "possibly_truncated": len(chunks) >= kw.get("page_size", 1),
        }
        return kept
