"""CommerceAgent R2 / M6-B4 — commerce knowledge v3 reader (bundle-scoped, zero connection).

Wire types (what the knowledge dataset carries): schema / metric / method / business / report.
Logical classes (six): Schema_KB / Metrics_KB / Analysis_KB / Business_KB / Reports_KB / Reviews_KB.
`review` is a logical class WITHOUT a wire type: review evidence is only read from the independent
B3 review index through an injected review-index adapter once a fixed binding
(corpus_version / index_version / index_pointer_sha256 / kb_dataset_id) is signed into the manifest.
Without that binding the reader answers NOT_READY; it never falls back to another type.

Typed filtering is executed, not declared: (1) pre-filter — the adapter is called with the
document_ids bound to the requested ktype; (2) post-filter — every returned chunk must carry a
v2 header whose ktype / kb_class / kb_version / content_sha256 match the manifest entry and whose
body sha equals content_sha256. Unknown types are refused (BAD_KNOWLEDGE_TYPE), never mapped to "all".
Foreign kb_version / dataset / entry → fail-closed (KNOWLEDGE_EVIDENCE_FAILCLOSED).

v1 bundles are never read through this loader (MANIFEST_VERSION_INVALID); use `read_v1_namespace`,
which delegates to the unchanged v1/v2 contract (commerce_knowledge_v2) and therefore keeps the
v1 result key set. The v1/v2 modules are imported read-only and never modified.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "services") not in sys.path:
    sys.path.insert(0, str(REPO / "services"))

import commerce_knowledge_v2 as v2  # noqa: E402  — signed v1/v2 read contract (read-only reuse)

KB_VERSION = "commerce-kb-514-v2"
MANIFEST_VERSION = "commerce-kb-514-manifest-v2"
HEADER_TAG = "[commerce_kb]"
REVIEW_HEADER_TAG = "[commerce_review]"
WIRE_KTYPES = ("schema", "metric", "method", "business", "report")
LOGICAL_CLASSES = {
    "schema": "Schema_KB",
    "metric": "Metrics_KB",
    "method": "Analysis_KB",
    "business": "Business_KB",
    "report": "Reports_KB",
    "review": "Reviews_KB",
}
REVIEW_BINDING_KEYS = ("corpus_version", "index_version", "index_pointer_sha256", "kb_dataset_id")
ENTRY_ID_RE = re.compile(r"^(schema|metric|method|business|report):[a-z0-9_]+(?::[a-z0-9_]+)*$")
HEADER_KEYS = ("entry_id", "ktype", "kb_class", "kb_version", "content_sha256")
MAX_TOP_K = 30
HEX64 = re.compile(r"^[0-9a-f]{64}$")


class KnowledgeNotReady(v2.KnowledgeNotReady):
    """Reader refusal (code + detail). Subclasses the v1/v2 exception so existing callers keep catching it."""


# ------------------------------------------------------------------ small helpers


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _get(ch, key):
    return ch.get(key) if isinstance(ch, dict) else getattr(ch, key, None)


def kb_class_of(ktype: str):
    return LOGICAL_CLASSES.get(ktype)


# ------------------------------------------------------------------ v2 wire format


def format_header(entry: dict, kb_version: str = KB_VERSION, header_tag: str = HEADER_TAG) -> str:
    return (
        f"{header_tag} entry_id={entry['entry_id']} | ktype={entry['ktype']}"
        f" | kb_class={kb_class_of(entry['ktype'])} | kb_version={kb_version}"
        f" | content_sha256={entry['content_sha256']}"
    )


def parse_header(line: str, header_tag: str = HEADER_TAG):
    """Header line → dict(entry_id, ktype, kb_class, kb_version, content_sha256); anything else → None."""
    first = (line or "").split("\n", 1)[0].strip()
    if not first.startswith(header_tag + " "):
        return None
    out = {}
    for part in first[len(header_tag) :].split("|"):
        if "=" not in part:
            return None
        k, v = part.strip().split("=", 1)
        out[k.strip()] = v.strip()
    for k in HEADER_KEYS:
        if k not in out:
            return None
    return out


def chunk_content(entry: dict, kb_version: str = KB_VERSION, header_tag: str = HEADER_TAG) -> str:
    return format_header(entry, kb_version, header_tag) + "\n" + entry["body"]


def content_binding_sha256(entries) -> str:
    return sha256_text(canon([{"eid": e["entry_id"], "csha": e["content_sha256"]} for e in entries]))


def format_review_header(corpus_version: str, index_version: str, kb_dataset_id: str, content_sha256: str) -> str:
    return (
        f"{REVIEW_HEADER_TAG} corpus_version={corpus_version} | index_version={index_version}"
        f" | kb_dataset_id={kb_dataset_id} | content_sha256={content_sha256}"
    )


def parse_review_header(line: str):
    first = (line or "").split("\n", 1)[0].strip()
    if not first.startswith(REVIEW_HEADER_TAG + " "):
        return None
    out = {}
    for part in first[len(REVIEW_HEADER_TAG) :].split("|"):
        if "=" not in part:
            return None
        k, v = part.strip().split("=", 1)
        out[k.strip()] = v.strip()
    for k in ("corpus_version", "index_version", "kb_dataset_id", "content_sha256"):
        if k not in out:
            return None
    return out


# ------------------------------------------------------------------ entry / chunk contract


def validate_entries(entries, *, kb_version: str = KB_VERSION, allow_ktypes=WIRE_KTYPES):
    """Raise KnowledgeNotReady on the first contract violation; return counts by ktype."""
    if not isinstance(entries, list) or not entries:
        raise KnowledgeNotReady("ENTRIES_EMPTY", "entries must be a non-empty list")
    seen, counts = set(), {}
    for e in entries:
        if not isinstance(e, dict):
            raise KnowledgeNotReady("ENTRY_SHAPE_INVALID", f"entry is {type(e).__name__}")
        eid, kt = e.get("entry_id"), e.get("ktype")
        for k in ("entry_id", "ktype", "title", "body_lines", "body", "content_sha256"):
            if k not in e:
                raise KnowledgeNotReady("ENTRY_SHAPE_INVALID", f"{eid}: missing {k}")
        if kt not in allow_ktypes:
            raise KnowledgeNotReady(
                "ENTRY_KTYPE_UNSUPPORTED",
                f"{eid}: ktype={kt!r} (wire types {list(allow_ktypes)}; review stays on the independent B3 index)",
            )
        m = ENTRY_ID_RE.match(eid)
        if not m or m.group(1) != kt:
            raise KnowledgeNotReady("ENTRY_ID_INVALID", f"{eid}: prefix must equal ktype {kt}")
        if eid in seen:
            raise KnowledgeNotReady("DUPLICATE_ENTRY_ID", eid)
        seen.add(eid)
        if e.get("kb_class") is not None and e["kb_class"] != kb_class_of(kt):
            raise KnowledgeNotReady(
                "LOGICAL_CLASS_MISMATCH", f"{eid}: kb_class={e['kb_class']!r} expected {kb_class_of(kt)}"
            )
        if not isinstance(e["content_sha256"], str) or not HEX64.match(e["content_sha256"]):
            raise KnowledgeNotReady("CONTENT_SHA_INVALID", eid)
        if sha256_text(e["body"]) != e["content_sha256"]:
            raise KnowledgeNotReady("BODY_SHA_MISMATCH", eid)
        counts[kt] = counts.get(kt, 0) + 1
    return counts


def verify_chunks(entries, chunks, *, kb_version: str = KB_VERSION):
    """Exactly one chunk per entry; chunk meta + header + content must equal the deterministic rendering."""
    by_id = {}
    for c in chunks:
        if not isinstance(c, dict) or c.get("entry_id") in by_id:
            raise KnowledgeNotReady("CHUNK_DUP", str((c or {}).get("entry_id") if isinstance(c, dict) else c))
        by_id[c["entry_id"]] = c
    for e in entries:
        c = by_id.get(e["entry_id"])
        if c is None:
            raise KnowledgeNotReady("CHUNK_MISSING", e["entry_id"])
        if (
            c.get("kb_version") != kb_version
            or c.get("ktype") != e["ktype"]
            or c.get("content_sha256") != e["content_sha256"]
        ):
            raise KnowledgeNotReady("CHUNK_META_MISMATCH", e["entry_id"])
        if c.get("content") != chunk_content(e, kb_version):
            raise KnowledgeNotReady("CHUNK_VERIFY_FAILED", e["entry_id"])
    if len(by_id) != len(entries):
        raise KnowledgeNotReady("CHUNK_COUNT_MISMATCH", f"{len(by_id)} chunks vs {len(entries)} entries")
    return len(by_id)


# ------------------------------------------------------------------ bundle loading (bundle-scoped; no pointer)


def bundle_paths(namespace_dir, kb_version: str = KB_VERSION, stage: str = "candidate") -> dict:
    nd = Path(namespace_dir)
    bundle = nd / "bundles" / kb_version
    d = bundle / "candidate" if stage == "candidate" else bundle
    return {
        "namespace_dir": nd,
        "bundle_dir": bundle,
        "dir": d,
        "manifest": d / "entry_manifest.json",
        "entries": d / "entries.json",
        "chunks": d / "chunks.json",
    }


def _read_bytes(path: Path, code: str) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        raise KnowledgeNotReady(code, str(path)) from None
    except OSError as e:
        raise KnowledgeNotReady(code, f"{path}: {type(e).__name__}") from None


def load_bundle_v2(
    namespace_dir, *, kb_version: str = KB_VERSION, stage: str = "candidate", expected_manifest_sha256=None
) -> dict:
    """Load and fully verify a commerce-kb-514-manifest-v2 bundle (candidate or promoted). No pointer, no connection."""
    p = bundle_paths(namespace_dir, kb_version, stage)
    mbytes = _read_bytes(p["manifest"], "BUNDLE_MISSING")
    msha = sha256_bytes(mbytes)
    if expected_manifest_sha256 is not None and msha != expected_manifest_sha256:
        raise KnowledgeNotReady("MANIFEST_SHA_MISMATCH", f"{msha[:16]}… != {expected_manifest_sha256[:16]}…")
    try:
        man = json.loads(mbytes.decode("utf-8"))
    except Exception:
        raise KnowledgeNotReady("MANIFEST_CORRUPT", str(p["manifest"])) from None
    version = man.get("manifest_version")
    if version != MANIFEST_VERSION:
        raise KnowledgeNotReady(
            "MANIFEST_VERSION_INVALID",
            f"{version!r} at {p['manifest']} (v3 reads {MANIFEST_VERSION} only; v1 bundles go through the v1/v2 contract)",
        )
    if man.get("kb_version") != kb_version:
        raise KnowledgeNotReady("KB_VERSION_MISMATCH", f"{man.get('kb_version')!r} != {kb_version!r}")
    if tuple(man.get("wire_ktypes") or ()) != WIRE_KTYPES or man.get("logical_classes") != LOGICAL_CLASSES:
        raise KnowledgeNotReady("CONTRACT_MISMATCH", "wire_ktypes/logical_classes differ from the v2 contract")
    ebytes = _read_bytes(p["entries"], "BUNDLE_MISSING")
    cbytes = _read_bytes(p["chunks"], "BUNDLE_MISSING")
    try:
        entries, chunks = json.loads(ebytes.decode("utf-8")), json.loads(cbytes.decode("utf-8"))
    except Exception:
        raise KnowledgeNotReady("BUNDLE_CORRUPT", str(p["dir"])) from None
    if sha256_text(canon(entries)) != man.get("entries_sha256"):
        raise KnowledgeNotReady("ENTRIES_SHA_MISMATCH", str(p["entries"]))
    if sha256_text(canon(chunks)) != man.get("chunks_sha256"):
        raise KnowledgeNotReady("CHUNKS_SHA_MISMATCH", str(p["chunks"]))
    counts = validate_entries(entries, kb_version=kb_version)
    mc = man.get("counts") or {}
    if mc.get("total") != len(entries) or any(mc.get(k, 0) != n for k, n in counts.items()):
        raise KnowledgeNotReady("COUNTS_MISMATCH", f"manifest {mc} vs entries {counts}")
    verify_chunks(entries, chunks, kb_version=kb_version)
    if content_binding_sha256(entries) != man.get("content_binding_sha256"):
        raise KnowledgeNotReady("CONTENT_BINDING_MISMATCH", "content binding differs from entries")
    if stage == "candidate" and man.get("released") is not False:
        raise KnowledgeNotReady("CANDIDATE_FLAG_INVALID", "candidate manifest must carry released=false")
    if stage != "candidate" and man.get("released") is not True:
        raise KnowledgeNotReady("BUNDLE_NOT_RELEASED", "promoted bundle must carry released=true")
    return {
        "namespace_dir": p["namespace_dir"],
        "bundle_dir": p["bundle_dir"],
        "stage": stage,
        "kb_version": kb_version,
        "manifest": man,
        "manifest_sha256": msha,
        "manifest_path": p["manifest"],
        "entries": entries,
        "entry_by_id": {e["entry_id"]: e for e in entries},
        "chunks_by_entry": {c["entry_id"]: c for c in chunks},
        "bindings": man.get("bindings") or {},
        "dataset_id": man.get("dataset_id"),
    }


# ------------------------------------------------------------------ reader


class CommerceKnowledgeV3:
    """Typed reader over a verified v2 bundle. `rf` and `review_index` are injected adapters (real or fake)."""

    def __init__(self, bundle: dict, rf=None, *, review_index=None):
        self.b = bundle
        self.rf = rf
        self.review_index = review_index

    # ---- introspection
    def capabilities(self) -> dict:
        m = self.b["manifest"]
        rb = m.get("review_binding") or {}
        return {
            "kb_version": self.b["kb_version"],
            "stage": self.b["stage"],
            "wire_ktypes": list(WIRE_KTYPES),
            "logical_classes": dict(LOGICAL_CLASSES),
            "entry_count": len(self.b["entries"]),
            "counts": m.get("counts"),
            "retrieval_ready": bool(self.b["dataset_id"]) and self.rf is not None,
            "typed_filter": "pre: document_ids bound to the ktype; post: header(ktype,kb_class,kb_version,content_sha256) + body sha + dataset",
            "review_binding_state": rb.get("state", "deferred_to_B3"),
            "review_index_ready": rb.get("state") == "bound" and self.review_index is not None,
        }

    def _provenance(self) -> dict:
        m = self.b["manifest"]
        return {
            "kb_version": self.b["kb_version"],
            "manifest_sha256": self.b["manifest_sha256"],
            "stage": self.b["stage"],
            "namespace": str(self.b["namespace_dir"]),
            "dataset_id": self.b["dataset_id"],
            "entry_count": len(self.b["entries"]),
            "wire_ktypes": list(WIRE_KTYPES),
            "review_binding_state": (m.get("review_binding") or {}).get("state", "deferred_to_B3"),
        }

    def _validate_args(self, knowledge_type, question, top_k, similarity_threshold):
        if knowledge_type not in WIRE_KTYPES and knowledge_type not in ("all", "review"):
            raise KnowledgeNotReady(
                "BAD_KNOWLEDGE_TYPE",
                f"{knowledge_type!r}: wire types {list(WIRE_KTYPES)}, 'review' (B3 index) or 'all'; no fallback",
            )
        if not isinstance(question, str) or not question.strip():
            raise KnowledgeNotReady("EMPTY_QUESTION", "question must be a non-empty string")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
            raise KnowledgeNotReady("BAD_TOP_K", f"top_k must be 1..{MAX_TOP_K}")
        try:
            ok = 0.0 <= float(similarity_threshold) <= 1.0
        except Exception:
            ok = False
        if not ok:
            raise KnowledgeNotReady("BAD_THRESHOLD", "similarity_threshold must be within [0,1]")

    def _doc_ids_for(self, ktype: str):
        ids = set()
        for eid, b in self.b["bindings"].items():
            e = self.b["entry_by_id"].get(eid)
            if e is not None and (ktype == "all" or e["ktype"] == ktype) and b.get("doc_id"):
                ids.add(b["doc_id"])
        return sorted(ids)

    def _assert_no_drift(self):
        now = sha256_bytes(self.b["manifest_path"].read_bytes())
        if now != self.b["manifest_sha256"]:
            raise KnowledgeNotReady("KB_DRIFT_DURING_QUERY", "manifest bytes changed while querying")

    # ---- typed query
    def query(self, knowledge_type: str, question: str, *, top_k: int = 5, similarity_threshold: float = 0.2) -> dict:
        self._validate_args(knowledge_type, question, top_k, similarity_threshold)
        if knowledge_type == "review":
            return self._query_review(question, top_k=top_k, similarity_threshold=similarity_threshold)
        ds = self.b["dataset_id"]
        out = {
            "status": "ok",
            "knowledge_type": knowledge_type,
            "kb_version": self.b["kb_version"],
            "entries": [],
            "failure": None,
            "filtered_out": {},
            "provenance": self._provenance(),
            "note": None,
        }
        if not ds or self.rf is None:
            out["note"] = "no dataset binding (candidate bundle) or no retrieval adapter: no retrieval attempted"
            return out
        doc_ids = None if knowledge_type == "all" else self._doc_ids_for(knowledge_type)
        if knowledge_type != "all" and self.b["bindings"] and not doc_ids:
            out["note"] = f"no bound documents for ktype={knowledge_type}"
            return out
        try:
            chunks = (
                self.rf.retrieve(
                    dataset_ids=[ds],
                    question=question,
                    document_ids=doc_ids,
                    top_k=top_k,
                    page=1,
                    page_size=top_k,
                    similarity_threshold=similarity_threshold,
                    vector_similarity_weight=0.3,
                )
                or []
            )
        except v2.KnowledgeNotReady:
            raise
        except Exception as e:
            raise KnowledgeNotReady("RETRIEVAL_ADAPTER_ERROR", f"{type(e).__name__}: {e}") from None
        filtered, violations, kept = {}, [], []
        for ch in chunks:
            content = _get(ch, "content") or ""
            h = parse_header(content)
            if h is None:
                filtered["header_invalid"] = filtered.get("header_invalid", 0) + 1
                continue
            if h["ktype"] not in WIRE_KTYPES or (knowledge_type != "all" and h["ktype"] != knowledge_type):
                key = f"ktype:{h['ktype']}"
                filtered[key] = filtered.get(key, 0) + 1
                continue
            dsid = _get(ch, "dataset_id")
            if dsid is not None and dsid != ds:
                violations.append(("foreign_dataset", h["entry_id"]))
                continue
            if h["kb_version"] != self.b["kb_version"]:
                violations.append(("foreign_kb_version", h["entry_id"]))
                continue
            if h["kb_class"] != kb_class_of(h["ktype"]):
                violations.append(("class_mismatch", h["entry_id"]))
                continue
            e = self.b["entry_by_id"].get(h["entry_id"])
            if e is None or e["ktype"] != h["ktype"] or h["content_sha256"] != e["content_sha256"]:
                violations.append(("unknown_entry", h["entry_id"]))
                continue
            body = content.split("\n", 1)[1] if "\n" in content else ""
            if sha256_text(body) != e["content_sha256"]:
                violations.append(("content_mismatch", h["entry_id"]))
                continue
            bound = self.b["bindings"].get(e["entry_id"]) if self.b["bindings"] else None
            if bound is not None and bound.get("doc_id") != _get(ch, "document_id"):
                violations.append(("document_mismatch", h["entry_id"]))
                continue
            kept.append(
                {
                    "entry_id": e["entry_id"],
                    "ktype": e["ktype"],
                    "kb_class": kb_class_of(e["ktype"]),
                    "title": e["title"],
                    "content_sha256": e["content_sha256"],
                    "text": body,
                    "chunk_id": _get(ch, "id"),
                    "similarity": _get(ch, "similarity"),
                }
            )
        if violations:
            raise KnowledgeNotReady(
                "KNOWLEDGE_EVIDENCE_FAILCLOSED", f"{len(violations)} violation(s): {violations[:3]} — results withheld"
            )
        self._assert_no_drift()
        out["entries"] = kept
        out["filtered_out"] = filtered
        if filtered:
            out["note"] = f"typed filter removed {sum(filtered.values())} chunk(s) of other types"
        return out

    # ---- logical class Reviews_KB → independent B3 index
    def _query_review(self, question: str, *, top_k: int, similarity_threshold: float) -> dict:
        rb = self.b["manifest"].get("review_binding") or {}
        out = {
            "status": "NOT_READY",
            "knowledge_type": "review",
            "kb_version": self.b["kb_version"],
            "entries": [],
            "failure": {
                "code": "REVIEW_INDEX_NOT_BOUND",
                "detail": f"review_binding.state={rb.get('state', 'deferred_to_B3')!r}; a signed B3 binding "
                f"{list(REVIEW_BINDING_KEYS)} is required — review corpus is never published through the knowledge publisher",
            },
            "filtered_out": {},
            "provenance": self._provenance(),
            "note": None,
        }
        if rb.get("state") != "bound":
            return out
        missing = [k for k in REVIEW_BINDING_KEYS if not rb.get(k)]
        if missing or not HEX64.match(str(rb.get("index_pointer_sha256", ""))):
            raise KnowledgeNotReady(
                "REVIEW_BINDING_INCOMPLETE", f"missing/invalid {missing or ['index_pointer_sha256']}"
            )
        if self.review_index is None:
            raise KnowledgeNotReady(
                "REVIEW_INDEX_ADAPTER_MISSING", "binding is signed but no review-index adapter was injected"
            )
        if getattr(self.review_index, "dataset_id", None) != rb["kb_dataset_id"]:
            raise KnowledgeNotReady(
                "REVIEW_BINDING_MISMATCH",
                f"adapter dataset {getattr(self.review_index, 'dataset_id', None)!r} != bound {rb['kb_dataset_id']!r}",
            )
        try:
            chunks = self.review_index.retrieve(question, top_k=top_k, similarity_threshold=similarity_threshold) or []
        except Exception as e:
            raise KnowledgeNotReady("REVIEW_INDEX_ADAPTER_ERROR", f"{type(e).__name__}: {e}") from None
        kept = []
        for ch in chunks:
            content = _get(ch, "content") or ""
            h = parse_review_header(content)
            if h is None:
                raise KnowledgeNotReady("REVIEW_FOREIGN_VERSION", "chunk without [commerce_review] header")
            if (
                h["corpus_version"] != rb["corpus_version"]
                or h["index_version"] != rb["index_version"]
                or h["kb_dataset_id"] != rb["kb_dataset_id"]
            ):
                raise KnowledgeNotReady(
                    "REVIEW_FOREIGN_VERSION",
                    f"chunk corpus/index={h['corpus_version']}/{h['index_version']} != bound "
                    f"{rb['corpus_version']}/{rb['index_version']}",
                )
            body = content.split("\n", 1)[1] if "\n" in content else ""
            if sha256_text(body) != h["content_sha256"]:
                raise KnowledgeNotReady("REVIEW_CONTENT_MISMATCH", str(_get(ch, "id")))
            kept.append(
                {
                    "review_chunk_id": _get(ch, "id"),
                    "evidence_type": "review",
                    "corpus_version": h["corpus_version"],
                    "index_version": h["index_version"],
                    "content_sha256": h["content_sha256"],
                    "text": body,
                    "similarity": _get(ch, "similarity"),
                }
            )
        self._assert_no_drift()
        return {
            "status": "ok",
            "knowledge_type": "review",
            "kb_version": self.b["kb_version"],
            "entries": kept,
            "failure": None,
            "filtered_out": {},
            "provenance": {**self._provenance(), "review_binding": {k: rb[k] for k in REVIEW_BINDING_KEYS}},
            "note": "review evidence read from the independent B3 index; not part of the knowledge dataset",
        }

    # ---- v1 compatibility (unchanged v1/v2 contract, same result key set)
    @staticmethod
    def read_v1_namespace(namespace_dir, rf, *, repo=None):
        """Read the ACTIVE v1 namespace through the signed v1/v2 reader; result keys stay the v1 contract."""
        return v2.CommerceKnowledgeV2(namespace_dir, rf, repo=repo)
