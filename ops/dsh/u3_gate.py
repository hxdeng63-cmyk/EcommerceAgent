"""U3 root integrity checks; preserves immutable predecessors and scoped evolution."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import u1_gate

ROOT = Path(__file__).resolve().parents[2]
STATUS = ROOT / "docs/implementation/runtime/u3_status.json"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def relative(name):
    path = Path(name)
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    try:
        return path.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def baseline(state=None):
    state = state or read(STATUS)
    approved = set(state["approved_stages"])
    current = state["current_stage"]
    authorizations = [state["source_evolution_authorization"], *state.get("source_evolution_authorizations", [])]
    archives = {}
    pending = {}
    managed = set()
    for auth in authorizations:
        stage = auth.get("target_stage", "U3-01")
        assert stage in approved or stage == current, "Unapproved future evolution grant"
        manifest = ROOT / auth["archive_manifest"]
        assert sha(manifest) == auth["archive_manifest_sha256"]
        rows = {relative(row["path"]): row for row in read(manifest)["files"]}
        for row in rows.values():
            assert sha(ROOT / row["archive_path"]) == row["sha256"], "Archive drift: " + row["path"]
        for name in auth["scope"]:
            name = relative(name)
            assert not Path(name).is_absolute(), "U3 scope must stay in the workspace"
            assert name in rows, "Grant lacks old bytes: " + name
            row = rows[name]
            archives.setdefault(name, set()).add(row["sha256"])
            managed.add(name)
            if stage == current and stage not in approved:
                pending.setdefault(name, set()).add(row["sha256"])
    old = u1_gate.read(u1_gate.LEDGER)
    protected = u1_gate.read(ROOT / old["baseline_manifest"])
    protected_names = {relative(row["path"]) for row in protected["files"]}
    assert not managed.intersection(protected_names), "U3 cannot release protected645"
    strict = copy.deepcopy(old)
    for name, digest in old.get("current_source_bindings", {}).items():
        if relative(name) in managed:
            assert digest in archives[relative(name)], "Missing legacy source witness: " + name
    strict["current_source_bindings"] = {
        name: digest for name, digest in old.get("current_source_bindings", {}).items() if relative(name) not in managed
    }
    u1_gate.baseline(strict)

    reviews = []
    for stage in sorted(approved):
        entry = state["stages"][stage]
        for record_key, hash_key in [("review_record", "review_sha256"), ("sql_review_record", "sql_review_sha256")]:
            if not entry.get(record_key):
                continue
            path = ROOT / entry[record_key]
            assert sha(path) == entry[hash_key], "Signed U3 review drift"
            review = read(path)
            assert review["verdict"] == "pass" and not review.get("blocking_findings")
            reviews.append({relative(name): digest.lower() for name, digest in review["fingerprints"].items()})
    latest = {relative(name): digest.lower() for name, digest in state.get("current_source_bindings", {}).items()}
    for name, digest in latest.items():
        assert any(review.get(name) == digest for review in reviews), (
            "Latest source is not independently reviewed: " + name
        )
        actual = sha(ROOT / name)
        assert actual == digest or digest in pending.get(name, set()), "Unreleased U3 source mutation: " + name
    live = 0
    archived = 0
    for review in reviews:
        for name, digest in review.items():
            if sha(ROOT / name) == digest:
                live += 1
                continue
            assert digest in archives.get(name, set()), "Historical artifact drift without archive: " + name
            assert name in latest, "Historical non-source artifact cannot evolve: " + name
            # The old bytes are retained by an exact grant, while latest was
            # itself signed by a native independent review above. Only the
            # current unapproved stage can have a further pending mutation.
            assert sha(ROOT / name) == latest[name] or latest[name] in pending.get(name, set()), (
                "Unreleased successor source: " + name
            )
            archived += 1
    return {
        "pass": True,
        "protected_files": len(protected["files"]),
        "strict_legacy_bindings": len(strict["current_source_bindings"]),
        "managed_source_paths": len(managed),
        "approved_stages": sorted(approved),
        "current_stage": current,
        "review_fingerprints_current": live,
        "review_fingerprints_preserved_in_authorized_archives": archived,
    }


if __name__ == "__main__":
    print(json.dumps(baseline(), ensure_ascii=False))
