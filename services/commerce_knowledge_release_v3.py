"""commerce_knowledge_release_v3 — publisher for the bundle-scoped commerce-kb-514-v2 candidate.

Scope rules (hard):
  * Works only on a fixed candidate bundle (entry_manifest.json sha256) + a matching root approval + the
    provenance source fingerprints. Any drift refuses before the first mutation.
  * Re-validates the approval (authority / time window / pins / source fingerprints) before EVERY remote mutation:
    before the dataset POST, right before each document upload and again right before each chunk POST (the document
    upload may have taken long; expiry / source drift in between forbids the chunk and is journaled as recoverable).
  * Append-only journal; idempotent: a second run reuses existing dataset / documents / chunks (readback first)
    and never re-posts; a run that already committed only re-verifies (GET only).
  * A committed run whose remote read-back fails (dataset lost, transport error) is journaled as reverify_failed
    and raised; the committed record is never erased and nothing is re-posted or rebuilt.
  * The entry→doc/chunk bindings file is written atomically after the committed record; a failed write is an
    explicit state (bindings_state = write_failed) and the same journal restores it from the remote readback.
  * Every uploaded document is parsed back; every chunk header (kb_version / entry / content sha) and body
    sha is verified. Unknown outcomes are resolved by readback; partial failure never reports "published".
  * Own dataset only. Foreign chunks inside own docs → fail closed, never deleted. Other datasets
    (v1 knowledge 53, m5 28, review 800 …) must be unchanged in id / document_count / chunk_count.
  * Namespace pointers (release/current.json, gate.json), the v1 journal and v1 source files are never written.
  * Wire shapes (GET /datasets, POST /datasets, POST …/documents, POST …/chunks, GET …/chunks)
    follow the signed v2 publisher (KB514G) and are not re-verified against a live server in this round.
  * actual8: `--adapter sdk` routes the same requests through services/commerce_knowledge_ragflow_adapter_v3
    (installed ragflow_sdk client behind a scope/approval-gated port).  Default stays `fake`; `real` stays refused.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_knowledge_v2 as v2  # noqa: E402
import commerce_knowledge_v3 as v3  # noqa: E402
from commerce_knowledge_release import (  # noqa: E402  — signed wire helpers (take an injected rf client)
    KnowledgeReleaseError,
    ensure_dataset,
    ensure_doc,
    list_chunks,
    list_datasets_public,
    list_documents,
)

KB_VERSION = v3.KB_VERSION
ISOLATED_ROOT = "Temp/mc_root/M6_B4_R2_implementation"
ISOLATED_ROOTS = (
    ISOLATED_ROOT,
    "Temp/mc_root/M6_B4_R2_fix2",
    "Temp/mc_root/M6_B4_R2_adapter_work",
)  # scratch roots accepted for journals / fake state / test namespaces (adapter work root added in actual8 for the SDK-port tests)
BUNDLE_REL = f"knowledge/generated/commerce_kb_514/bundles/{KB_VERSION}"
OWN_DOC_PREFIX = f"{KB_VERSION}__"


# ------------------------------------------------------------------ small helpers


def _utc(now=None) -> datetime:
    if callable(now):
        now = now()
    if isinstance(now, datetime):
        return now if now.tzinfo else now.replace(tzinfo=UTC)
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _parse_ts(s) -> datetime:
    try:
        d = datetime.fromisoformat(str(s))
    except (TypeError, ValueError):
        raise KnowledgeReleaseError("APPROVAL_TIME_INVALID", f"unparseable timestamp {s!r}") from None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


# ------------------------------------------------------------------ approval


def load_approval(path, expected_sha256: str | None = None) -> dict:
    raw = Path(path).read_bytes()
    if expected_sha256 and hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise KnowledgeReleaseError("APPROVAL_SHA_MISMATCH", str(path))
    try:
        ap = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise KnowledgeReleaseError("APPROVAL_CORRUPT", str(path)) from None
    if not isinstance(ap, dict):
        raise KnowledgeReleaseError("APPROVAL_CORRUPT", str(path))
    ap["_source"] = {"path": str(path).replace("\\", "/"), "sha256": hashlib.sha256(raw).hexdigest()}
    return ap


def validate_approval(ap: dict, bundle: dict, repo: Path, *, now=None) -> dict:
    """Full agreement between approval, on-disk manifest and provenance. Raises on any disagreement."""
    m, prov = bundle["manifest"], bundle.get("provenance") or {}
    if ap.get("authority") != "root":
        raise KnowledgeReleaseError("APPROVAL_AUTHORITY_INVALID", f"authority={ap.get('authority')!r}")
    if not ap.get("approval_id"):
        raise KnowledgeReleaseError("APPROVAL_ID_MISSING", "approval_id empty")
    if ap.get("kb_version") != KB_VERSION or m.get("kb_version") != KB_VERSION:
        raise KnowledgeReleaseError(
            "APPROVAL_KB_VERSION_MISMATCH", f"approval={ap.get('kb_version')!r} manifest={m.get('kb_version')!r}"
        )
    for key, got, code in (
        ("manifest_sha256", bundle["manifest_sha256"], "APPROVAL_MANIFEST_MISMATCH"),
        ("entries_sha256", m.get("entries_sha256"), "APPROVAL_ENTRIES_MISMATCH"),
        ("chunks_sha256", m.get("chunks_sha256"), "APPROVAL_ENTRIES_MISMATCH"),
        ("content_binding_sha256", m.get("content_binding_sha256"), "APPROVAL_CONTENT_MISMATCH"),
    ):
        if not got or ap.get(key) != got:
            raise KnowledgeReleaseError(code, f"{key}: approval={str(ap.get(key))[:16]}… bundle={str(got)[:16]}…")
    for key, pin in (("dw514_parent", v2.PIN_DW_KEYS), ("index_reference", v2.PIN_INDEX_KEYS)):
        sub = {k: (ap.get(key) or {}).get(k) for k in pin}
        if any(sub[k] != (m.get(key) or {}).get(k) for k in pin):
            raise KnowledgeReleaseError("APPROVAL_PIN_MISMATCH", f"{key}: {sub}")
    if ap.get("dataset_name") != m.get("dataset_name"):
        raise KnowledgeReleaseError(
            "APPROVAL_DATASET_NAME_MISMATCH", f"approval={ap.get('dataset_name')!r} manifest={m.get('dataset_name')!r}"
        )
    src_map = ap.get("source_sha256_map")
    if not isinstance(src_map, dict) or not src_map:
        raise KnowledgeReleaseError("APPROVAL_SOURCE_MAP_MISSING", "source_sha256_map must be a non-empty object")
    prov_map = prov.get("source_sha256_map") or {}
    for rel, sha in src_map.items():
        if prov_map.get(rel) != sha:
            raise KnowledgeReleaseError(
                "APPROVAL_SOURCE_NOT_IN_PROVENANCE",
                f"{rel}: approval={str(sha)[:16]}… provenance={str(prov_map.get(rel))[:16]}…",
            )
        p = (repo / rel).resolve()
        if repo not in p.parents:
            raise KnowledgeReleaseError("APPROVAL_SOURCE_PATH_INVALID", rel)
        try:
            disk = hashlib.sha256(p.read_bytes()).hexdigest()
        except OSError:
            raise KnowledgeReleaseError("APPROVAL_SOURCE_MISSING", rel) from None
        if disk != sha:
            raise KnowledgeReleaseError("APPROVAL_SOURCE_SHA_DRIFT", f"{rel}: disk={disk[:16]}… approval={sha[:16]}…")
    if not ap.get("approved_at"):
        raise KnowledgeReleaseError("APPROVAL_TIME_INVALID", "approved_at missing")
    now = _utc(now)
    if now < _parse_ts(ap["approved_at"]):
        raise KnowledgeReleaseError("APPROVAL_NOT_YET_VALID", f"approved_at={ap['approved_at']} now={_iso(now)}")
    if ap.get("expires_at") and now > _parse_ts(ap["expires_at"]):
        raise KnowledgeReleaseError("APPROVAL_EXPIRED", f"expires_at={ap['expires_at']} now={_iso(now)}")
    return {
        "approval_id": ap["approval_id"],
        "approved_at": ap["approved_at"],
        "expires_at": ap.get("expires_at"),
        "source_count": len(src_map),
        "validated_at": _iso(now),
    }


# ------------------------------------------------------------------ journal


def journal_allowed(journal_path, repo: Path) -> Path:
    p = Path(journal_path).resolve()
    allowed = [(repo / r).resolve() for r in ISOLATED_ROOTS] + [(repo / BUNDLE_REL).resolve()]
    if not any(a in p.parents for a in allowed):
        raise KnowledgeReleaseError(
            "JOURNAL_PATH_FORBIDDEN", f"{p} not under {' or '.join(ISOLATED_ROOTS)}/** or {BUNDLE_REL}/**"
        )
    return p


def read_journal(journal_path: Path) -> list:
    if not journal_path.exists():
        return []
    return [json.loads(line) for line in journal_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_journal(journal_path: Path, record: dict) -> dict:
    """Append-only (never rewrites earlier lines). seq = existing max seq + 1."""
    events = read_journal(journal_path)
    record = {
        "seq": max([e.get("seq", 0) for e in events] or [0]) + 1,
        "ts": _iso(_utc()),
        **{k: v for k, v in record.items() if k not in ("seq", "ts")},
    }
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    with open(journal_path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    return record


# ------------------------------------------------------------------ verification helpers


def _classify_chunk(content: str, entry: dict) -> str:
    line, _, body = content.partition("\n")
    h = v3.parse_header(line)
    if not h:
        return "header_invalid"
    if h["kb_version"] != KB_VERSION:
        return "foreign_kb_version"
    if h["entry_id"] != entry["entry_id"]:
        return "foreign_entry"
    ok = (
        h["ktype"] == entry["ktype"]
        and h["kb_class"] == v3.kb_class_of(entry["ktype"])
        and h["content_sha256"] == entry["content_sha256"]
        and hashlib.sha256(body.encode("utf-8")).hexdigest() == entry["content_sha256"]
    )
    return "good" if ok else "content_mismatch"


def _assert_old_unchanged(before: list, after: list, own_name: str) -> None:
    b = {d["name"]: d for d in before}
    a = {d["name"]: d for d in after}
    for name, old in b.items():
        if name == own_name:
            continue
        new = a.get(name)
        if new is None or (old["id"], old.get("document_count"), old.get("chunk_count")) != (
            new["id"],
            new.get("document_count"),
            new.get("chunk_count"),
        ):
            raise KnowledgeReleaseError("OLD_KB_OR_INDEX_DRIFT", name)


def _ensure_chunk(rf, dataset_id: str, doc_id: str, entry: dict, stats: dict, guard=None):
    """Idempotent chunk: exactly one verified chunk per entry; never deletes anything. Returns (chunk_id, reused).

    guard(stage) runs immediately before the chunk POST (after the document upload, i.e. after an arbitrarily
    long parse wait): permission / real clock / source digests are re-verified there, not only once per document."""
    content = v3.chunk_content(entry, KB_VERSION)
    chunks = list_chunks(rf, dataset_id, doc_id)
    kinds = [_classify_chunk(c["content"], entry) for c in chunks]
    if "good" in kinds:
        if kinds.count("good") > 1:
            raise KnowledgeReleaseError("CHUNK_DUP", entry["entry_id"])
        if len(chunks) > 1:
            raise KnowledgeReleaseError("FOREIGN_CHUNK_IN_DOC", f"{doc_id}: {kinds}")
        return chunks[kinds.index("good")]["id"], True
    if chunks:
        raise KnowledgeReleaseError("FOREIGN_CHUNK_IN_DOC", f"{doc_id}: {kinds}")
    if guard:
        guard(f"chunk:{entry['entry_id']}")
    try:
        rf.post(
            f"/datasets/{dataset_id}/documents/{doc_id}/chunks",
            json={"content": content, "important_keywords": ["commerce_kb_514", entry["ktype"]]},
        )
    except Exception:
        chunks = list_chunks(rf, dataset_id, doc_id)
        kinds = [_classify_chunk(c["content"], entry) for c in chunks]
        if len(chunks) == 1 and kinds == ["good"]:
            stats["committed_unconfirmed_resolved"] += 1
            return chunks[0]["id"], False
        raise KnowledgeReleaseError("CHUNK_ADD_UNKNOWN_OUTCOME", f"{entry['entry_id']}: readback {kinds}") from None
    chunks = list_chunks(rf, dataset_id, doc_id)
    kinds = [_classify_chunk(c["content"], entry) for c in chunks]
    if len(chunks) != 1 or kinds != ["good"]:
        raise KnowledgeReleaseError("CHUNK_ADD_READBACK_MISMATCH", f"{entry['entry_id']}: readback {kinds}")
    stats["chunks_added"] += 1
    return chunks[0]["id"], False


def readback_verify(rf, dataset_id: str, bundle: dict, *, attempts: int = 3, sleep=None) -> dict:
    """GET-only verification: every entry has exactly one document with exactly one verified chunk.

    The result also carries the entry→(dataset, document, chunk) map derived from the remote readback, so a
    bindings file that was never written (or was corrupted) can be rebuilt from evidence without any mutation."""
    problems, seen, docs = [], {}, list_documents(rf, dataset_id)
    by_name = {d["name"]: d for d in docs}
    for e in bundle["entries"]:
        name = OWN_DOC_PREFIX + e["entry_id"] + ".txt"
        d = by_name.get(name)
        if not d:
            problems.append({"entry_id": e["entry_id"], "code": "DOC_MISSING"})
            continue
        chunks = list_chunks(rf, dataset_id, d["id"])
        if not chunks and attempts > 1 and sleep is not None:
            for _ in range(attempts - 1):
                sleep()
                chunks = list_chunks(rf, dataset_id, d["id"])
                if chunks:
                    break
        kinds = [_classify_chunk(c["content"], e) for c in chunks]
        if not chunks:
            problems.append({"entry_id": e["entry_id"], "code": "DOC_PARSE_PENDING", "doc_id": d["id"]})
        elif len(chunks) != 1 or kinds != ["good"]:
            problems.append(
                {"entry_id": e["entry_id"], "code": "CHUNK_VERIFY_FAILED", "doc_id": d["id"], "kinds": kinds}
            )
        else:
            seen[e["entry_id"]] = {"dataset_id": dataset_id, "doc_id": d["id"], "chunk_id": chunks[0]["id"]}
    expected = {OWN_DOC_PREFIX + e["entry_id"] + ".txt" for e in bundle["entries"]}
    extra = [d["name"] for d in docs if d["name"] not in expected]
    if extra:
        problems.append({"code": "FOREIGN_DOCUMENTS_IN_DATASET", "names": extra[:10]})
    return {"ok": not problems, "docs": len(docs), "entries": len(seen), "problems": problems, "bindings": seen}


# ------------------------------------------------------------------ bindings file (local artefact next to the journal)


def bindings_path(journal_path) -> Path:
    return Path(journal_path).with_name(Path(journal_path).stem + ".bindings.json")


def _bindings_payload(msha: str, dataset_id: str, bindings: dict) -> dict:
    return {"kb_version": KB_VERSION, "manifest_sha256": msha, "dataset_id": dataset_id, "bindings": bindings}


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    try:
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def bindings_state(path: Path, payload: dict) -> str:
    """present (content agreement with the expected map) | missing | corrupt (unreadable, e.g. a directory occupies the
    path, or not the expected JSON object) | mismatch (a readable file for another manifest/dataset/map)."""
    if not path.exists():
        return "missing"
    try:
        got = json.loads(path.read_bytes().decode("utf-8"))
    except (ValueError, UnicodeDecodeError, OSError):
        return "corrupt"
    if not isinstance(got, dict):
        return "corrupt"
    same = (
        got.get("kb_version") == payload["kb_version"]
        and got.get("manifest_sha256") == payload["manifest_sha256"]
        and got.get("dataset_id") == payload["dataset_id"]
        and got.get("bindings") == payload["bindings"]
    )
    return "present" if same else "mismatch"


def _write_bindings(journal_path, payload: dict, state: str, log: dict, event: str) -> str:
    """Write (event="bindings_written") or restore (event="bindings_restored") the bindings file atomically.
    Never raises on write failure: the outcome is an explicit state plus a journal event; committed evidence stays."""
    if state == "present":
        return "present"
    try:
        _write_atomic(bindings_path(journal_path), json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
    except OSError as ex:
        append_journal(
            journal_path,
            {
                "event": "bindings_write_failed",
                "kb_version": KB_VERSION,
                "was": state,
                "dataset_id": payload["dataset_id"],
                "manifest_sha256": payload["manifest_sha256"],
                "error": f"{type(ex).__name__}: {ex}"[:200],
                **log,
            },
        )
        return "write_failed"
    append_journal(
        journal_path,
        {
            "event": event,
            "kb_version": KB_VERSION,
            "was": state,
            "dataset_id": payload["dataset_id"],
            "manifest_sha256": payload["manifest_sha256"],
            "entries": len(payload["bindings"]),
            **log,
        },
    )
    return "present" if event == "bindings_written" else "restored"


# ------------------------------------------------------------------ publish


def publish_candidate(
    namespace_dir, approval: dict, rf, *, repo, journal_path, now=None, sleep=None, on_mutation=None
) -> dict:
    """Publish (or re-verify) the fixed candidate bundle into its OWN dataset. Never activates anything."""
    repo = Path(repo).resolve()
    journal_path = journal_allowed(Path(journal_path), repo)
    if not approval.get("manifest_sha256"):
        raise KnowledgeReleaseError("APPROVAL_MANIFEST_MISMATCH", "approval has no manifest_sha256")
    bundle = v3.load_bundle_v2(
        Path(namespace_dir),
        kb_version=KB_VERSION,
        stage="candidate",
        expected_manifest_sha256=approval["manifest_sha256"],
    )
    prov_path = (
        v3.bundle_paths(bundle["namespace_dir"], bundle["kb_version"], bundle["stage"])["dir"] / "provenance.json"
    )
    if not prov_path.exists():
        raise KnowledgeReleaseError("PROVENANCE_MISSING", str(prov_path))
    provenance = json.loads(prov_path.read_bytes().decode("utf-8"))
    if hashlib.sha256(v3.canon(provenance).encode("utf-8")).hexdigest() != bundle["manifest"].get("provenance_sha256"):
        raise KnowledgeReleaseError("PROVENANCE_SHA_MISMATCH", str(prov_path))
    bundle["provenance"] = provenance
    ap_summary = validate_approval(approval, bundle, repo, now=now)
    m = bundle["manifest"]
    msha, ap_id = bundle["manifest_sha256"], ap_summary["approval_id"]

    def guard(stage: str) -> None:
        validate_approval(approval, bundle, repo, now=now)  # time window + source fingerprints before EVERY mutation
        if on_mutation:
            on_mutation(stage)

    events = read_journal(journal_path)
    committed = [
        e
        for e in events
        if e.get("event") == "committed" and e.get("manifest_sha256") == msha and e.get("approval_id") == ap_id
    ]
    before = list_datasets_public(rf)
    log = {"manifest_sha256": msha, "approval_id": ap_id}
    if committed:
        ds_id = committed[-1]["dataset_id"]
        try:
            ver = readback_verify(rf, ds_id, bundle, sleep=sleep)
            _assert_old_unchanged(before, list_datasets_public(rf), m["dataset_name"])
        except KnowledgeReleaseError as ex:
            # diagnostic only: the earlier committed record stays; nothing is re-posted or rebuilt
            append_journal(
                journal_path,
                {
                    "event": "reverify_failed",
                    "kb_version": KB_VERSION,
                    "dataset_id": ds_id,
                    "code": ex.code,
                    "detail": ex.detail,
                    **log,
                },
            )
            raise
        except Exception as ex:  # unknown outcome during a GET-only re-verification
            append_journal(
                journal_path,
                {
                    "event": "reverify_failed",
                    "kb_version": KB_VERSION,
                    "dataset_id": ds_id,
                    "code": "REVERIFY_INTERRUPTED",
                    "detail": f"{type(ex).__name__}: {ex}"[:200],
                    **log,
                },
            )
            raise KnowledgeReleaseError("REVERIFY_INTERRUPTED", f"{type(ex).__name__}: {ex}") from ex
        # the bindings file is a local artefact written AFTER the committed record; a crash or failed write in
        # between must not leave it missing forever → rebuild it from the readback (GET-only) when the same
        # journal resumes. It is never rebuilt from local memory alone: the remote readback is the evidence.
        payload = _bindings_payload(msha, ds_id, ver["bindings"])
        file_state = bindings_state(bindings_path(journal_path), payload)  # the file relative to the CURRENT readback
        if ver["ok"]:
            b_state = _write_bindings(journal_path, payload, file_state, log, "bindings_restored")
        else:
            b_state = "remote_drifted"  # the remote no longer matches the manifest → the local map is not usable for activation;
            # whatever the file holds is reported separately (bindings_file) and left untouched
        append_journal(
            journal_path,
            {
                "event": "reverified",
                "kb_version": KB_VERSION,
                "manifest_sha256": msha,
                "approval_id": ap_id,
                "dataset_id": ds_id,
                "ok": ver["ok"],
                "problems": len(ver["problems"]),
                "bindings_before": file_state,
                "bindings_state": b_state,
            },
        )
        return {
            "status": "already_committed" if ver["ok"] else "committed_but_drifted",
            "kb_version": KB_VERSION,
            "dataset_id": ds_id,
            "manifest_sha256": msha,
            "approval_id": ap_id,
            "verification": ver,
            "released": False,
            "activated": False,
            "bindings": payload["bindings"] if ver["ok"] else None,
            "bindings_state": b_state,
            "bindings_file": file_state,
            "bindings_path": str(bindings_path(journal_path)),
            "journal_path": str(journal_path),
            "mutations_this_run": 0,
        }
    guard("dataset")
    append_journal(
        journal_path,
        {
            "event": "publish_start",
            "kb_version": KB_VERSION,
            "manifest_sha256": msha,
            "approval_id": ap_id,
            "approval_validated_at": ap_summary["validated_at"],
            "entries": len(bundle["entries"]),
        },
    )
    stats = {
        "docs_created": 0,
        "chunks_added": 0,
        "committed_unconfirmed_resolved": 0,
        "docs_reused": 0,
        "chunks_reused": 0,
    }
    dataset_id, bindings = None, {}
    try:
        guard("dataset")
        dataset_id = ensure_dataset(rf, m["dataset_name"])
        append_journal(
            journal_path,
            {"event": "dataset_ready", "kb_version": KB_VERSION, "manifest_sha256": msha, "dataset_id": dataset_id},
        )
        for e in bundle["entries"]:
            name = OWN_DOC_PREFIX + e["entry_id"] + ".txt"
            existing = {d["name"]: d for d in list_documents(rf, dataset_id)}
            blob = v3.chunk_content(e, KB_VERSION).encode("utf-8")
            if name in existing:
                doc_id, reused_doc = existing[name]["id"], True
            else:
                guard(f"doc:{e['entry_id']}")  # re-verify right before the document upload
                doc_id, reused_doc = ensure_doc(rf, dataset_id, name, blob, stats), False
            cid, reused_chunk = _ensure_chunk(
                rf, dataset_id, doc_id, e, stats, guard=guard
            )  # guard re-runs before the chunk POST
            bindings[e["entry_id"]] = {"dataset_id": dataset_id, "doc_id": doc_id, "chunk_id": cid}
            stats["docs_reused"] += int(reused_doc)
            stats["chunks_reused"] += int(reused_chunk)
            append_journal(
                journal_path,
                {
                    "event": "entry_committed",
                    "kb_version": KB_VERSION,
                    "manifest_sha256": msha,
                    "entry_id": e["entry_id"],
                    "doc_id": doc_id,
                    "chunk_id": cid,
                },
            )
        ver = readback_verify(rf, dataset_id, bundle, attempts=1 if sleep is None else 3, sleep=sleep)
        _assert_old_unchanged(before, list_datasets_public(rf), m["dataset_name"])
        if not ver["ok"]:
            raise KnowledgeReleaseError("READBACK_VERIFY_FAILED", json.dumps(ver["problems"][:5], ensure_ascii=False))
        append_journal(
            journal_path,
            {
                "event": "committed",
                "kb_version": KB_VERSION,
                "manifest_sha256": msha,
                "approval_id": ap_id,
                "dataset_id": dataset_id,
                "docs": ver["docs"],
                "entries": ver["entries"],
                **stats,
            },
        )
        # entry→doc/chunk map for a LATER (separately approved) activation batch; written next to the journal,
        # never into the namespace. A failed write is an explicit state + journal event (never "interrupted"):
        # the remote IS committed; the same journal restores the file on its next run from the remote readback.
        payload = _bindings_payload(msha, dataset_id, bindings)
        b_state = _write_bindings(
            journal_path,
            payload,
            bindings_state(bindings_path(journal_path), payload),
            {"dataset_id": dataset_id, **log},
            "bindings_written",
        )
        return {
            "status": "committed",
            "kb_version": KB_VERSION,
            "dataset_id": dataset_id,
            "manifest_sha256": msha,
            "approval_id": ap_id,
            "verification": ver,
            "stats": stats,
            "bindings": bindings,
            "bindings_state": b_state,
            "bindings_path": str(bindings_path(journal_path)),
            "released": False,
            "activated": False,
            "journal_path": str(journal_path),
        }
    except KnowledgeReleaseError as ex:
        append_journal(
            journal_path,
            {
                "event": "failed",
                "kb_version": KB_VERSION,
                "manifest_sha256": msha,
                "approval_id": ap_id,
                "dataset_id": dataset_id,
                "code": ex.code,
                "detail": ex.detail,
                **stats,
            },
        )
        raise
    except Exception as ex:  # unknown outcome / interruption: journal it, never report success
        append_journal(
            journal_path,
            {
                "event": "interrupted",
                "kb_version": KB_VERSION,
                "manifest_sha256": msha,
                "approval_id": ap_id,
                "dataset_id": dataset_id,
                "error": f"{type(ex).__name__}: {ex}",
                **stats,
            },
        )
        raise KnowledgeReleaseError("PUBLISH_INTERRUPTED", f"{type(ex).__name__}: {ex}") from ex


# ------------------------------------------------------------------ in-memory double + CLI


class _Resp:
    def __init__(self, body):
        self._body = body
        self.status_code = 200

    def json(self):
        return self._body


class FakeRAGFlow:
    """In-memory RAGFlow double with failure injection. No sockets, no SDK.

    hooks: list of (regex on "METHOD path", callable(path, kwargs) -> response | None). Matched in order;
    a hook returning None lets the default behaviour run. fail = {"doc"|"chunk"|"parse"} to simulate
    "server accepted but response lost" (unknown outcome) or "accepted but parsing stalled".
    """

    def __init__(self, state_path=None):
        self.datasets, self.calls, self.hooks, self.fail = {}, [], [], {}
        self.state_path = Path(state_path) if state_path else None
        if self.state_path and self.state_path.exists():
            self.datasets = json.loads(self.state_path.read_text(encoding="utf-8"))

    def seed_old(self, name, docs, chunks):
        ds_id = "old_" + hashlib.sha256(name.encode()).hexdigest()[:10]
        self.datasets[ds_id] = {"id": ds_id, "name": name, "document_count": docs, "chunk_count": chunks, "docs": {}}
        return ds_id

    def save(self):
        if self.state_path:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps(self.datasets), encoding="utf-8")

    def _hook(self, method, path, kw):
        key = f"{method} {path}"
        self.calls.append({"method": method, "path": path})
        for pattern, fn in self.hooks:
            if re.search(pattern, key):
                r = fn(path, kw)
                if r is not None:
                    return r
        return None

    def get(self, path, params=None, **_):
        r = self._hook("GET", path, {"params": params})
        if r is not None:
            return r
        if path == "/datasets":
            return _Resp(
                {"code": 0, "data": [{k: v for k, v in d.items() if k != "docs"} for d in self.datasets.values()]}
            )
        parts = path.strip("/").split("/")
        ds = self.datasets.get(parts[1]) if len(parts) > 1 else None
        if ds is None:
            return _Resp({"code": 102, "message": "dataset not found"})
        if len(parts) == 3 and parts[2] == "documents":
            return _Resp({"code": 0, "data": [{"id": i, "name": d["name"]} for i, d in ds["docs"].items()]})
        if len(parts) == 5 and parts[4] == "chunks":
            return _Resp(
                {
                    "code": 0,
                    "data": [
                        {"id": cid, "content": c["content"]}
                        for cid, c in ds["docs"].get(parts[3], {}).get("chunks", {}).items()
                    ],
                }
            )
        return _Resp({"code": 102, "message": "unknown route"})

    def post(self, path, json=None, files=None, **_):
        r = self._hook("POST", path, {"json": json, "files": files})
        if r is not None:
            return r
        parts = path.strip("/").split("/")
        if path == "/datasets":
            name = json["name"]
            for d in self.datasets.values():
                if d["name"] == name:
                    return _Resp({"code": 0, "data": {"id": d["id"]}})
            ds_id = "ds_" + hashlib.sha256(name.encode()).hexdigest()[:10]
            self.datasets[ds_id] = {"id": ds_id, "name": name, "document_count": 0, "chunk_count": 0, "docs": {}}
            self.save()
            return _Resp({"code": 0, "data": {"id": ds_id}})
        ds = self.datasets[parts[1]]
        if len(parts) == 3 and parts[2] == "documents":
            doc_name, blob = files[0][1]
            doc_id = "doc_" + hashlib.sha256((ds["id"] + doc_name).encode()).hexdigest()[:12]
            ds["docs"][doc_id] = {"name": doc_name, "bytes": len(blob), "chunks": {}}
            ds["document_count"] += 1
            self.save()
            if self.fail.pop("doc", False):
                raise ConnectionError("response lost after server accepted the upload")
            return _Resp(
                {"code": 0, "data": [{"id": doc_id, "name": doc_name}]}
            )  # upload returns a document list (v1 wire shape)
        if len(parts) == 5 and parts[4] == "chunks":
            doc = ds["docs"][parts[3]]
            cid = "c_" + str(len(doc["chunks"]) + 1)
            doc["chunks"][cid] = {"content": json["content"]}
            ds["chunk_count"] += 1
            self.save()
            if self.fail.pop("chunk", False):
                raise ConnectionError("response lost after server accepted the chunk")
            if self.fail.pop("parse", False):
                return _Resp(
                    {"code": 0, "data": {"chunk": {"id": cid}}, "message": "parsing"}
                )  # accepted; server-side parse stalls
            return _Resp({"code": 0, "data": {"chunk": {"id": cid}}})
        return _Resp({"code": 102, "message": "unknown route"})

    def delete(self, path, json=None, **_):
        """DELETE chunks ({"chunk_ids":[…]}): only inside the v2 dataset; records the call like every other request."""
        r = self._hook("DELETE", path, {"json": json})
        if r is not None:
            return r
        parts = path.strip("/").split("/")
        ds = self.datasets.get(parts[1]) if len(parts) > 1 else None
        if ds is None:
            return _Resp({"code": 102, "message": "dataset not found"})
        doc = ds["docs"].get(parts[3]) if len(parts) > 4 and parts[4] == "chunks" else None
        if doc is None:
            return _Resp({"code": 102, "message": "unknown route"})
        for cid in (json or {}).get("chunk_ids") or []:
            if doc["chunks"].pop(cid, None) is not None:
                ds["chunk_count"] -= 1
        self.save()
        return _Resp({"code": 0})


def cli(argv=None) -> int:
    for stream in (
        sys.stdout,
        sys.stderr,
    ):  # piped output on Windows defaults to the console code page; keep UTF-8 so "…" never becomes mojibake
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(
        description="Publish the commerce-kb-514-v2 candidate into its own dataset (bundle-scoped; no activation)."
    )
    ap.add_argument("--approval", required=True)
    ap.add_argument("--approval-sha256")
    ap.add_argument(
        "--adapter",
        choices=["fake", "sdk", "real"],
        default="fake",
        help="fake = in-memory double (default, unchanged); sdk = installed ragflow_sdk through the adapter port "
        "(needs --scope; client from --client-module, or the existing config factory only with --allow-real-client); "
        "real = refused in this round",
    )
    ap.add_argument("--fake-state", help="JSON state file for the in-memory double (must live under the isolated root)")
    ap.add_argument("--journal", default=f"{ISOLATED_ROOT}/journal/{KB_VERSION}.jsonl")
    ap.add_argument(
        "--namespace",
        default="knowledge/generated/commerce_kb_514",
        help="knowledge namespace directory (the signed one, or a scratch copy under the isolated root for tests)",
    )
    ap.add_argument("--scope", help="adapter scope for --adapter sdk: inline JSON or a JSON file inside the repository")
    ap.add_argument(
        "--client-module",
        help="optional .py under an isolated root exposing make_client() (tests inject a fake client here)",
    )
    ap.add_argument(
        "--allow-real-client",
        action="store_true",
        help="permit the existing RAGFlow config factory when --client-module is absent (never used in this round)",
    )
    a = ap.parse_args(argv)
    try:
        if a.adapter == "real":
            raise KnowledgeReleaseError(
                "REAL_ADAPTER_DISABLED", "no real RAGFlow client is constructed in this round; separate grant required"
            )
        if a.adapter == "fake" and (
            not a.fake_state
            or not any((REPO / r).resolve() in (REPO / a.fake_state).resolve().parents for r in ISOLATED_ROOTS)
        ):
            raise KnowledgeReleaseError(
                "FAKE_STATE_PATH_FORBIDDEN", f"--fake-state must live under {' or '.join(ISOLATED_ROOTS)}/"
            )
        ns = (REPO / a.namespace).resolve()
        if ns != (REPO / BUNDLE_REL).parents[1].resolve() and not any(
            (REPO / r).resolve() in ns.parents for r in ISOLATED_ROOTS
        ):
            raise KnowledgeReleaseError(
                "NAMESPACE_PATH_FORBIDDEN",
                f"--namespace must be the knowledge namespace or live under {' or '.join(ISOLATED_ROOTS)}/",
            )
        if a.adapter == "sdk":
            # actual8: the installed ragflow_sdk through the adapter port.  Order: scope → STATIC client-module path
            # check → approval → bundle/scope/revalidate inside build_sdk_port → and only then the module is exec'd
            # and the client constructed (the factory below is lazy).  An invalid / expired / drifted approval or a
            # bad bundle therefore never executes the module and never builds a client; the publisher's own guards
            # keep running above the port.
            from commerce_knowledge_ragflow_adapter_v3 import (
                AdapterRefused,
                build_sdk_port,
                check_client_module_path,
                load_client_module,
                load_scope,
            )

            scope = load_scope(a.scope)
            if a.client_module:
                check_client_module_path(a.client_module)  # static: no import, no exec, no client

                def client_factory():
                    return load_client_module(a.client_module)()  # exec + construct, last of all
            elif a.allow_real_client:
                client_factory = None
            else:
                raise AdapterRefused(
                    "REAL_CLIENT_REQUIRES_EXPLICIT_FLAG",
                    "--adapter sdk without --client-module would use the existing RAGFlow config factory; "
                    "pass --allow-real-client only under a separate grant",
                )
            approval = load_approval(a.approval, a.approval_sha256)
            port = build_sdk_port(scope, approval, repo=REPO, namespace_dir=ns, client_factory=client_factory)
            res = publish_candidate(ns, approval, port, repo=REPO, journal_path=REPO / a.journal)
            print(
                json.dumps(
                    {
                        **res,
                        "adapter": "sdk",
                        "wire_mutations": port.mutations,
                        "wire_calls": len(port.calls),
                        "wire_refusals": port.refusals,
                        "latched": port.latched,
                    },
                    ensure_ascii=False,
                    indent=1,
                )
            )
            return 0
        approval = load_approval(a.approval, a.approval_sha256)
        res = publish_candidate(ns, approval, FakeRAGFlow(a.fake_state), repo=REPO, journal_path=REPO / a.journal)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    except (KnowledgeReleaseError, v3.KnowledgeNotReady) as ex:
        print(
            json.dumps(
                {
                    "status": "refused",
                    "code": getattr(ex, "code", "CONTRACT"),
                    "detail": getattr(ex, "detail", str(ex)),
                },
                ensure_ascii=False,
            )
        )
        return 2


if __name__ == "__main__":
    sys.exit(cli())
