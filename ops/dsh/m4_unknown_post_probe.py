"""Exercise the actual M4 builder with in-memory ambiguous-mutation faults.

No credentials, network calls, business data or source mutations. Output is a
new observation; the original failing evidence is never overwritten.
"""

import argparse
import hashlib
import json
import sys
import types
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/indexing"))
import m4_build_index as builder  # noqa: E402
from m4_ragflow_transport import TransportUnknownOutcome  # noqa: E402

KEY = "rk_012b61c7593e34f5_000000"


def run_case(mode):
    class Document:
        def __init__(self):
            self.name, self.id = builder._doc_name(KEY), "synthetic-doc"
            self.run, self.progress = "DONE", 1.0
            self.chunks, self.events, self.adds = [], [], 0

        def list_chunks(self, **kwargs):
            self.events.append("list_chunks")
            return list(self.chunks)

        def add_chunk(self, content, important_keywords):
            self.adds += 1
            self.events.append("add_chunk_" + str(self.adds))
            chunk = types.SimpleNamespace(id="synthetic-chunk-" + str(self.adds), content=content)
            if mode != "unknown_without_commit" or self.adds > 1:
                self.chunks.append(chunk)
            if self.adds == 1 and mode != "normal":
                raise TransportUnknownOutcome("POST_UNKNOWN", "synthetic lost response")
            return chunk

        def delete_chunks(self, ids):
            self.events.append("delete_chunks")
            self.chunks = [c for c in self.chunks if c.id not in ids]

    document = Document()

    class Dataset:
        def list_documents(self, **kwargs):
            return [document]

    class Ragflow:
        def list_datasets(self, **kwargs):
            return [Dataset()]

    corpus = {
        "records": {KEY: {"order_id": "a" * 32, "review_score": 1}},
        "rows": {KEY: {"sanitized_text": "Synthetic state-machine fixture; never uploaded."}},
    }
    error, mapping = None, None
    try:
        mapping = builder._build_chunks(corpus, Ragflow(), Dataset(), "synthetic-dataset", [])
    except Exception as exc:
        error = {"type": type(exc).__name__, "code": getattr(exc, "code", None)}
    readback = "list_chunks" in document.events[document.events.index("add_chunk_1") + 1 :]
    if mode == "unknown_without_commit":
        ok = document.adds == 1 and not document.chunks and error is not None and readback
    else:
        ok = document.adds == 1 and len(document.chunks) == 1 and error is None and bool(mapping)
    return {
        "case": mode,
        "ok": ok,
        "post_attempts": document.adds,
        "chunks_at_exit": len(document.chunks),
        "events": document.events,
        "readback_after_attempt": readback,
        "raised": error,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    cases = [run_case(mode) for mode in ("normal", "commit_then_response_loss", "unknown_without_commit")]
    result = {
        "record_type": "root actual-helper ambiguous POST fault probe; no real service calls",
        "at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "real_service_calls": 0,
        "source_sha256": hashlib.sha256((ROOT / "scripts/indexing/m4_build_index.py").read_bytes()).hexdigest(),
        "probe_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "all_ok": all(c["ok"] for c in cases),
        "cases": cases,
    }
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["all_ok"] else 4


if __name__ == "__main__":
    sys.exit(main())
