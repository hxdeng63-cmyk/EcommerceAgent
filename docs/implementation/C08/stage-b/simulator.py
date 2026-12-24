"""Dormant C08 test simulator. All paths are beneath this copy's fixture_state.

There is no import from the public inspector or project selectors. This CLI
recognizes finite synthetic actions only. Its records are invented fixtures;
none is a project grant, authority, default, or operating permission.
"""

import argparse
import errno
import hashlib
import json
import os
import stat
import sys
import time
from pathlib import Path

if os.name == "nt":
    import msvcrt
else:
    import fcntl

ROOT = Path(__file__).absolute().parent.parent / "fixture_state"
KINDS = {"old": "fixture_old_final", "new": "fixture_new_final"}
AUDIT = {"blocked": [], "reads": 0, "writes": 0}
COORDINATION_BYTES = b"c08-stage-b-fixture-coordination\n"
TRANSITION_ACTIONS = {"a", "b", "single", "timeout", "recovery"}


class Refused(Exception):
    pass


class CoordinationBusy(Refused):
    pass


RECORD_ERRORS = (Refused, OSError, ValueError, KeyError, TypeError)


def require(condition, code):
    if not condition:
        raise Refused(code)


def raw(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def decode(blob):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            require(key not in obj, "DUPLICATE_KEY")
            obj[key] = value
        return obj

    return json.loads(
        blob.decode("ascii"),
        object_pairs_hook=unique,
        parse_constant=lambda _: (_ for _ in ()).throw(Refused("NONFINITE")),
    )


def expected_records(package):
    """Independent code literals, never derived from submitted fixture files."""
    require(package in {"old", "new"}, "PACKAGE_INVALID")
    version = 1 if package == "old" else 2
    assets = {
        "source.txt": ("synthetic source " + package + "\n").encode(),
        "test.txt": ("synthetic test " + package + "\n").encode(),
        "query.sql": ("SELECT " + str(version) + ";\n").encode(),
        "dw.json": raw({"synthetic": True, "rows": 0, "version": version}),
        "kb.json": raw({"synthetic": True, "entries": 0, "version": version}),
        "index.json": raw({"synthetic": True, "reviews": 0, "version": version}),
    }
    sources = {name: digest(blob) for name, blob in assets.items()}
    versions = {
        "namespace": "c08-stage-b-synthetic",
        "dw": {
            "database": "fixture-" + package,
            "version": version,
            "parent_path": "dw.json",
            "parent_sha256": sources["dw.json"],
        },
        "kb": {
            "version": version,
            "sequence": version,
            "dataset": "fixture-kb-" + package,
            "manifest_path": "kb.json",
            "manifest_sha256": sources["kb.json"],
        },
        "index": {
            "version": version,
            "corpus": "fixture-corpus-" + package,
            "dataset": "fixture-index-" + package,
            "manifest_path": "index.json",
            "manifest_sha256": sources["index.json"],
        },
    }
    actors = {
        "executor": "synthetic:stage-b-author-" + package,
        "reviewer": "synthetic:stage-b-independent-reviewer-" + package,
    }
    common = {
        "synthetic": True,
        "stage": "c08-stage-b-fixture",
        "purpose": KINDS[package],
        "package": package,
        "sources": sources,
        "versions": versions,
        "actors": actors,
        "issuer": "synthetic:stage-b-independent-operator",
        "lineage": "synthetic-stage-b-only-v1",
    }
    output = dict(assets)

    def record(name, value):
        blob = raw(value)
        output[name] = blob
        return {"path": name, "sha256": digest(blob)}

    record("witness.json", {"schema": "fixture-witness@1", **common})
    manifest = record("manifest.json", {"schema": "fixture-manifest@1", **common})
    scope = record("scope.json", {"schema": "fixture-scope@1", **common, "manifest": manifest})
    review = record(
        "review.json", {"schema": "fixture-review@1", **common, "manifest": manifest, "scope": scope, "verdict": "pass"}
    )
    grant = record(
        "grant.json",
        {
            "schema": "fixture-final-shaped-record@1",
            **common,
            "manifest": manifest,
            "scope": scope,
            "review": review,
            "project_permission": False,
        },
    )
    record(
        "registry.json",
        {
            "schema": "fixture-registry@1",
            **common,
            "generation": version,
            "grant": grant,
            "manifest": manifest,
            "scope": scope,
            "review": review,
        },
    )
    return output, versions, version


def package_pin(package):
    records, _, _ = expected_records(package)
    return digest(raw({path: digest(blob) for path, blob in sorted(records.items())}))


def identity(path, directory=False):
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400, "PATH_REPARSE")
    require(
        stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
        "PATH_NOT_REGULAR",
    )
    require(info.st_ino != 0, "IDENTITY_UNCERTAIN")
    return file_identity(info)


def file_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_nlink)


def matches_descriptor(descriptor, path_identity):
    # Windows can report different ctime values for the descriptor and path.
    return descriptor[:5] + descriptor[6:] == path_identity[:5] + path_identity[6:]


def safe_path(relative):
    require(type(relative) is str and bool(relative) and "\\" not in relative and ":" not in relative, "PATH_INVALID")
    parts = relative.split("/")
    require(
        all(
            p not in {"", ".", ".."}
            and not p.casefold().startswith(".env")
            and "doris514" not in p.casefold()
            and not p.endswith((".", " "))
            for p in parts
        ),
        "PATH_INVALID",
    )
    for parent in [*reversed(ROOT.parents), ROOT]:
        identity(parent, True)
    current = ROOT
    for part in parts[:-1]:
        current /= part
        identity(current, True)
    return ROOT / relative


def stable_read(relative):
    path = safe_path(relative)
    before = identity(path)
    require(before[3] <= 128 * 1024, "TOO_LARGE")
    with path.open("rb") as stream:
        descriptor = file_identity(os.fstat(stream.fileno()))
        require(matches_descriptor(descriptor, before), "SNAPSHOT_UNSTABLE")
        blob = stream.read(128 * 1024 + 1)
        require(file_identity(os.fstat(stream.fileno())) == descriptor, "SNAPSHOT_UNSTABLE")
    require(identity(path) == before and len(blob) == before[3], "SNAPSHOT_UNSTABLE")
    return blob, before


def validate_package(package):
    records, versions, generation = expected_records(package)
    root = safe_path("packages/" + package + "/manifest.json").parent
    require({p.name for p in root.iterdir()} == set(records), "PACKAGE_LAYOUT_INVALID")
    captured = {}
    for name, expected in records.items():
        blob, ident = stable_read("packages/" + package + "/" + name)
        require(blob == expected, "PACKAGE_PIN_MISMATCH")
        if name.endswith(".json"):
            require(type(decode(blob)) is dict, "PACKAGE_SCHEMA_INVALID")
        captured[name] = blob, ident
    for name, expected in captured.items():
        require(stable_read("packages/" + package + "/" + name) == expected, "SNAPSHOT_UNSTABLE")
    require({p.name for p in root.iterdir()} == set(records), "PACKAGE_LAYOUT_INVALID")
    return versions, generation, package_pin(package), captured


def recheck_package_snapshot(package, captured):
    records, _, _ = expected_records(package)
    root = safe_path("packages/" + package + "/manifest.json").parent
    require({p.name for p in root.iterdir()} == set(records), "PACKAGE_LAYOUT_INVALID")
    for name, expected in captured.items():
        require(stable_read("packages/" + package + "/" + name) == expected, "SNAPSHOT_UNSTABLE")


def pointer(package, generation, transition):
    _, versions, registry_generation = expected_records(package)
    return {
        "schema": "fixture-pointer@1",
        "synthetic": True,
        "generation": generation,
        "transition_id": transition,
        "package": package,
        "package_pin": package_pin(package),
        "registry_generation": registry_generation,
        "versions": versions,
    }


def validate_pointer(blob):
    body = decode(blob)
    require(
        type(body) is dict
        and set(body)
        == {
            "schema",
            "synthetic",
            "generation",
            "transition_id",
            "package",
            "package_pin",
            "registry_generation",
            "versions",
        },
        "POINTER_SCHEMA_INVALID",
    )
    require(body["schema"] == "fixture-pointer@1" and body["synthetic"] is True, "POINTER_SCHEMA_INVALID")
    require(
        type(body["generation"]) is int and body["generation"] >= 0 and type(body["registry_generation"]) is int,
        "POINTER_TYPE_INVALID",
    )
    require(type(body["transition_id"]) is str and body["transition_id"].startswith("fixture-"), "TRANSITION_INVALID")
    expected = pointer(body["package"], body["generation"], body["transition_id"])
    # Canonical bytes preserve exact nested types: True must not equal 1.
    require(raw(body) == raw(expected), "POINTER_BINDING_INVALID")
    return body


def read_pointer():
    blob, _ = stable_read("pointer.json")
    return validate_pointer(blob), blob


def durable_write(relative, blob, *, exclusive=False):
    path = safe_path(relative)
    flags = os.O_WRONLY | os.O_CREAT | (os.O_EXCL if exclusive else os.O_TRUNC) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(blob)
            stream.flush()
            os.fsync(fd)
            return file_identity(os.fstat(fd))
    finally:
        os.close(fd)


def barrier(name, timeout=10):
    require(name in {"contest", "pause", "hold"}, "BARRIER_INVALID")
    deadline = time.monotonic() + timeout
    path = safe_path("barriers/" + name + "-go.json")
    while not path.exists():
        require(time.monotonic() < deadline, "BARRIER_TIMEOUT")
        time.sleep(0.005)
    require(stable_read("barriers/" + name + "-go.json")[0] == raw({"synthetic": True, "go": name}), "BARRIER_INVALID")


def acquire_coordination():
    """Acquire the fixture's existing OS lease without modifying its files."""
    captured = stable_read("pointer.guard")
    require(captured[0] == COORDINATION_BYTES, "COORDINATION_INVALID")
    fd = os.open(safe_path("pointer.guard"), os.O_RDONLY | getattr(os, "O_BINARY", 0))
    try:
        require(matches_descriptor(file_identity(os.fstat(fd)), captured[1]), "COORDINATION_UNSTABLE")
        try:
            if os.name == "nt":
                # The Windows byte-range lock lies beyond fixture reads and EOF.
                os.lseek(fd, 128 * 1024 + 1, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN}:
                raise CoordinationBusy("RECOVERY_OWNER_BUSY") from exc
            raise
        require(stable_read("pointer.guard") == captured, "COORDINATION_UNSTABLE")
    except BaseException:
        os.close(fd)
        raise
    return fd, captured


class Lock:
    def __init__(self, action, timeout=2):
        self.action = action
        self.timeout = timeout
        pid = os.getpid()
        self.body = {
            "schema": "fixture-lock@2",
            "synthetic": True,
            "pid": pid,
            "action": action,
            "owner": "fixture-lock-" + action + "-" + str(pid) + "-" + os.urandom(16).hex(),
        }

    def __enter__(self):
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd, self.coordination = acquire_coordination()
            except CoordinationBusy:
                pass
            else:
                try:
                    written = durable_write("pointer.lock", raw(self.body), exclusive=True)
                except FileExistsError:
                    os.close(fd)
                except BaseException:
                    os.close(fd)
                    raise
                else:
                    # Each writer is a standalone process. Keep the raw,
                    # non-inherited descriptor open until the OS ends it.
                    self.coordination_fd = fd
                    self.captured = stable_read("pointer.lock")
                    require(matches_descriptor(written, self.captured[1]), "LOCK_OWNERSHIP_LOST")
                    self.verify_owner()
                    return self
            require(time.monotonic() < deadline, "LOCK_TIMEOUT_NO_TAKEOVER")
            time.sleep(0.005)

    def verify_owner(self):
        try:
            require(
                stable_read("pointer.guard") == self.coordination
                and stable_read("pointer.lock") == self.captured
                and self.captured[0] == raw(self.body),
                "LOCK_OWNERSHIP_LOST",
            )
        except RECORD_ERRORS as exc:
            raise Refused("LOCK_OWNERSHIP_LOST") from exc

    def __exit__(self, *_):
        self.verify_owner()
        safe_path("pointer.lock").unlink()


def request(action):
    captured = stable_read("requests/" + action + ".json")
    body = decode(captured[0])
    require(
        type(body) is dict
        and set(body)
        == {
            "schema",
            "synthetic",
            "operation",
            "expected_pointer_sha256",
            "expected_generation",
            "expected_transition_id",
            "expected_registry_generation",
            "expected_target_pin",
            "target_registry_generation",
            "target_package",
            "transition_id",
            "barrier",
            "fault",
        },
        "REQUEST_INVALID",
    )
    require(body["schema"] == "fixture-transition-request@1" and body["synthetic"] is True, "REQUEST_INVALID")
    require(body["operation"] in {"switch", "rollback"} and body["target_package"] in {"old", "new"}, "REQUEST_INVALID")
    require((body["operation"] == "rollback") is (body["target_package"] == "old"), "REQUEST_PURPOSE_INVALID")
    require(
        type(body["expected_generation"]) is int
        and type(body["expected_registry_generation"]) is int
        and type(body["target_registry_generation"]) is int,
        "REQUEST_TYPE_INVALID",
    )
    require(
        type(body["transition_id"]) is str
        and body["transition_id"].startswith("fixture-")
        and all(c.isalnum() or c == "-" for c in body["transition_id"]),
        "TRANSITION_INVALID",
    )
    require(
        body["fault"] in {"none", "precommit_exit", "postcommit_exit", "pause", "readback_bad", "owner_change"},
        "FAULT_INVALID",
    )
    require(body["barrier"] in {"none", "contest"}, "BARRIER_INVALID")
    return body, captured


def predecessor_matches(req, old, old_digest):
    return (
        old_digest == req["expected_pointer_sha256"]
        and old["generation"] == req["expected_generation"]
        and old["transition_id"] == req["expected_transition_id"]
        and old["registry_generation"] == req["expected_registry_generation"]
    )


def target_matches(req, desired):
    return (
        desired["package_pin"] == req["expected_target_pin"]
        and desired["registry_generation"] == req["target_registry_generation"]
    )


def completion_blob(intent_blob, pointer_sha256):
    return raw(
        {
            "schema": "fixture-transition-completion@1",
            "synthetic": True,
            "intent_sha256": digest(intent_blob),
            "pointer_sha256": pointer_sha256,
        }
    )


def transition(action):
    req, request_snapshot = request(action)
    if req["barrier"] != "none":
        durable_write("ready/" + action + ".json", raw({"pid": os.getpid(), "synthetic": True}))
        barrier(req["barrier"])
    with Lock(action, timeout=0.35 if action == "timeout" else 3) as lock:
        current, current_blob = read_pointer()
        require(predecessor_matches(req, current, digest(current_blob)), "STALE_POINTER")
        current_snapshot = validate_package(current["package"])[3]
        target_snapshot = validate_package(req["target_package"])[3]
        new_pointer = pointer(req["target_package"], current["generation"] + 1, req["transition_id"])
        require(target_matches(req, new_pointer), "TARGET_PIN_MISMATCH")
        next_blob = raw(new_pointer)
        intent = {
            "schema": "fixture-transition-intent@2",
            "synthetic": True,
            "transition_id": req["transition_id"],
            "operation": req["operation"],
            "request_sha256": digest(request_snapshot[0]),
            "owner": lock.body,
            "owner_identity": list(lock.captured[1]),
            "coordination_identity": list(lock.coordination[1]),
            "old_pointer_sha256": digest(current_blob),
            "new_pointer_sha256": digest(next_blob),
            "old_pointer": current,
            "new_pointer": new_pointer,
        }
        intent_path = "transitions/" + req["transition_id"] + ".json"
        completed_path = "transitions/" + req["transition_id"] + ".complete.json"
        intent_blob = raw(intent)
        try:
            intent_written = durable_write(intent_path, intent_blob, exclusive=True)
        except FileExistsError:
            raise Refused("TRANSITION_ID_ALREADY_USED") from None
        intent_snapshot = stable_read(intent_path)
        require(
            intent_snapshot[0] == intent_blob and matches_descriptor(intent_written, intent_snapshot[1]),
            "INTENT_CHANGED",
        )
        if req["fault"] == "precommit_exit":
            os._exit(70)
        if req["fault"] == "pause":
            durable_write("ready/pause.json", raw({"pid": os.getpid(), "synthetic": True}))
            barrier("pause")
        # Same guard, immediately before the only pointer replacement.
        lock.verify_owner()
        require(stable_read("requests/" + action + ".json") == request_snapshot, "REQUEST_CHANGED")
        require(stable_read("pointer.json")[0] == current_blob, "STALE_POINTER")
        validate_package(current["package"])
        validate_package(req["target_package"])
        recheck_package_snapshot(current["package"], current_snapshot)
        recheck_package_snapshot(req["target_package"], target_snapshot)
        temp = "pointer-" + str(os.getpid()) + "-" + req["transition_id"] + ".tmp"
        durable_write(temp, next_blob, exclusive=True)
        lock.verify_owner()
        # Windows readers may hold a handle without FILE_SHARE_DELETE. Retry
        # only while the unchanged expected or exact desired pointer is read.
        deadline = time.monotonic() + 1
        while True:
            try:
                os.replace(safe_path(temp), safe_path("pointer.json"))
                break
            except PermissionError:
                observed = stable_read("pointer.json")[0]
                if observed == next_blob:
                    break
                require(observed == current_blob and time.monotonic() < deadline, "REPLACE_UNCERTAIN")
                time.sleep(0.005)
        durability = (
            "file-fsync; Windows directory-fsync unavailable" if os.name == "nt" else "file-fsync; directory-fsync"
        )
        if os.name != "nt":
            fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        if req["fault"] == "postcommit_exit":
            os._exit(71)
        if req["fault"] == "readback_bad":
            # Deliberate fixture interference, never interpreted as success.
            durable_write("pointer.json", b"{}\n")
        if req["fault"] == "owner_change":
            durable_write("pointer.lock", raw({"synthetic": True, "owner": "fixture-foreign-owner"}))
        observed, blob = read_pointer()
        require(blob == next_blob and observed == new_pointer, "READBACK_UNCERTAIN")
        recheck_package_snapshot(current["package"], current_snapshot)
        recheck_package_snapshot(req["target_package"], target_snapshot)
        require(stable_read("requests/" + action + ".json") == request_snapshot, "REQUEST_CHANGED")
        require(stable_read(intent_path) == intent_snapshot, "INTENT_CHANGED")
        lock.verify_owner()
        pointer_sha256 = digest(blob)
        durable_write(completed_path, completion_blob(intent_blob, pointer_sha256), exclusive=True)
        return {"status": "COMMITTED", "pointer": observed, "pointer_sha256": pointer_sha256, "durability": durability}


def optional_snapshot(relative):
    path = safe_path(relative)
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    return stable_read(relative)


def verify_recovery_owner(intent, marker, coordination):
    owner = intent["owner"]
    recorded_identity = intent["owner_identity"]
    require(
        type(owner) is dict
        and set(owner) == {"schema", "synthetic", "pid", "action", "owner"}
        and owner["schema"] == "fixture-lock@2"
        and owner["synthetic"] is True
        and type(owner["pid"]) is int
        and owner["pid"] > 0
        and owner["action"] in TRANSITION_ACTIONS
        and type(recorded_identity) is list
        and len(recorded_identity) == len(coordination[1])
        and all(type(item) is int for item in recorded_identity)
        and recorded_identity[1] != 0,
        "RECOVERY_OWNER_UNCERTAIN",
    )
    prefix = "fixture-lock-" + owner["action"] + "-" + str(owner["pid"]) + "-"
    require(
        type(owner["owner"]) is str
        and owner["owner"].startswith(prefix)
        and len(owner["owner"]) == len(prefix) + 32
        and all(c in "0123456789abcdef" for c in owner["owner"][len(prefix) :]),
        "RECOVERY_OWNER_UNCERTAIN",
    )
    require(raw(intent["coordination_identity"]) == raw(coordination[1]), "RECOVERY_OWNER_UNCERTAIN")
    if marker is not None:
        require(marker == (raw(owner), tuple(recorded_identity)), "RECOVERY_OWNER_UNCERTAIN")


def recover_guarded(action, current, pointer_snapshot, coordination):
    marker = optional_snapshot("pointer.lock")
    req, request_snapshot = request(action)
    intent_path = "transitions/" + req["transition_id"] + ".json"
    completed_path = "transitions/" + req["transition_id"] + ".complete.json"
    intent_snapshot = stable_read(intent_path)
    intent = decode(intent_snapshot[0])
    require(
        type(intent) is dict
        and set(intent)
        == {
            "schema",
            "synthetic",
            "transition_id",
            "operation",
            "request_sha256",
            "owner",
            "owner_identity",
            "coordination_identity",
            "old_pointer_sha256",
            "new_pointer_sha256",
            "old_pointer",
            "new_pointer",
        }
        and intent["schema"] == "fixture-transition-intent@2"
        and intent["synthetic"] is True
        and intent["transition_id"] == req["transition_id"],
        "RECOVERY_AMBIGUOUS",
    )
    verify_recovery_owner(intent, marker, coordination)
    require(intent["request_sha256"] == digest(request_snapshot[0]), "RECOVERY_REQUEST_MISMATCH")
    old = validate_pointer(raw(intent["old_pointer"]))
    desired = pointer(req["target_package"], old["generation"] + 1, req["transition_id"])
    old_blob, desired_blob = raw(old), raw(desired)
    require(
        intent["operation"] == req["operation"]
        and intent["old_pointer_sha256"] == digest(old_blob)
        and predecessor_matches(req, old, intent["old_pointer_sha256"])
        and target_matches(req, desired)
        and validate_pointer(raw(intent["new_pointer"])) == desired
        and intent["new_pointer_sha256"] == digest(desired_blob),
        "RECOVERY_AMBIGUOUS",
    )
    blob = pointer_snapshot[0]
    require(blob in (old_blob, desired_blob), "RECOVERY_AMBIGUOUS")
    committed = blob == desired_blob
    completion = optional_snapshot(completed_path)
    require(marker is not None or completion is not None, "RECOVERY_OWNER_UNCERTAIN")
    if completion is not None:
        require(
            committed and completion[0] == completion_blob(intent_snapshot[0], digest(blob)),
            "RECOVERY_COMPLETION_UNCERTAIN",
        )
    packages = {name: validate_package(name)[3] for name in dict.fromkeys((old["package"], desired["package"]))}
    for name, captured in packages.items():
        recheck_package_snapshot(name, captured)
    require(
        stable_read("requests/" + action + ".json") == request_snapshot
        and stable_read(intent_path) == intent_snapshot
        and stable_read("pointer.json") == pointer_snapshot,
        "RECOVERY_SNAPSHOT_CHANGED",
    )
    require(optional_snapshot(completed_path) == completion, "RECOVERY_COMPLETION_UNCERTAIN")
    require(
        optional_snapshot("pointer.lock") == marker and stable_read("pointer.guard") == coordination,
        "RECOVERY_OWNER_UNCERTAIN",
    )
    return {
        "status": "RECOVERED_COMMITTED" if committed else "RECOVERED_NOT_COMMITTED",
        "pointer": current,
        "pointer_sha256": digest(blob),
        "transition_id": req["transition_id"],
        "owner_proof": {
            "pid": intent["owner"]["pid"],
            "process_lease": "released",
            "basis": "verified_completion" if completion else "matched_exited_predecessor",
        },
    }


def refusal_code(exc):
    return str(exc) if isinstance(exc, Refused) else "UNREADABLE_OR_INVALID"


def recover(action):
    result = {"pointer_observation": None, "writes": 0}
    try:
        snapshot = stable_read("pointer.json")
        current = validate_pointer(snapshot[0])
        result["pointer_observation"] = {"pointer": current, "pointer_sha256": digest(snapshot[0])}
        fd, coordination = acquire_coordination()
        try:
            outcome = recover_guarded(action, current, snapshot, coordination)
        finally:
            os.close(fd)
        result.update(outcome)
    except RECORD_ERRORS as exc:
        result.update({"status": "REFUSED", "code": refusal_code(exc)})
    return result


def session(action):
    # Names are finite protocol choices, never caller-provided paths.
    names = {"open_old": "old-session", "open_new": "new-session", "read_old": "old-session", "read_new": "new-session"}
    name = names[action]
    if action.startswith("open_"):
        with Lock(action):
            current, blob = read_pointer()
            validate_package(current["package"])
            contents = {
                "alias.json": raw({"synthetic": True, "session": name, "alias": "fixed-" + name}),
                "tasks.json": raw({"synthetic": True, "session": name, "tasks": ["fixture-task"]}),
                "history.json": raw({"synthetic": True, "session": name, "history": ["fixture-start"]}),
            }
            bindings = {p: digest(b) for p, b in contents.items()}
            record = {
                "schema": "fixture-session@1",
                "synthetic": True,
                "session": name,
                "pointer": current,
                "pointer_sha256": digest(blob),
                "bindings": bindings,
            }
            for path, content in contents.items():
                durable_write("sessions/" + name + "/" + path, content, exclusive=True)
            durable_write("sessions/" + name + "/pin.json", raw(record), exclusive=True)
            durable_write(
                "session_anchors/" + name + ".json",
                raw(
                    {
                        "schema": "fixture-session-anchor@1",
                        "synthetic": True,
                        "session": name,
                        "pin_sha256": digest(raw(record)),
                    }
                ),
                exclusive=True,
            )
            return {"status": "SESSION_OPENED", "session": record}
    pin_blob = stable_read("sessions/" + name + "/pin.json")[0]
    anchor = decode(stable_read("session_anchors/" + name + ".json")[0])
    require(
        type(anchor) is dict
        and set(anchor) == {"schema", "synthetic", "session", "pin_sha256"}
        and anchor["schema"] == "fixture-session-anchor@1"
        and anchor["synthetic"] is True
        and anchor["session"] == name
        and anchor["pin_sha256"] == digest(pin_blob),
        "SESSION_PIN_INVALID",
    )
    record = decode(pin_blob)
    require(
        type(record) is dict
        and set(record) == {"schema", "synthetic", "session", "pointer", "pointer_sha256", "bindings"}
        and record["schema"] == "fixture-session@1"
        and record["synthetic"] is True
        and record["session"] == name,
        "SESSION_PIN_INVALID",
    )
    require(record["pointer_sha256"] == digest(raw(record["pointer"])), "SESSION_PIN_INVALID")
    current = validate_pointer(raw(record["pointer"]))
    validate_package(current["package"])
    require(set(record["bindings"]) == {"alias.json", "tasks.json", "history.json"}, "SESSION_PIN_INVALID")
    for path, expected in record["bindings"].items():
        require(digest(stable_read("sessions/" + name + "/" + path)[0]) == expected, "SESSION_CONTENT_CHANGED")
    return {"status": "SESSION_PRESERVED", "session": record, "writes": 0}


def reader():
    seen, retries = {}, 0
    deadline = time.monotonic() + 10
    while not safe_path("barriers/reader-stop.json").exists() and time.monotonic() < deadline:
        try:
            body, blob = read_pointer()
            validate_package(body["package"])
            require(stable_read("pointer.json")[0] == blob, "SNAPSHOT_UNSTABLE")
            key = str(body["generation"]) + ":" + body["package"]
            first_read = not seen
            seen[key] = {"pointer": body, "sha256": digest(blob)}
            if first_read:
                durable_write("ready/reader.json", raw({"synthetic": True, "pid": os.getpid()}), exclusive=True)
        except (Refused, OSError):
            retries += 1
        time.sleep(0.002)
    require(bool(seen), "NO_STABLE_READS")
    return {"status": "COMPLETE_GENERATIONS_ONLY", "seen": seen, "unstable_reads_refused": retries}


def install_audit():
    library = {Path(sys.base_prefix).absolute(), Path(sys.prefix).absolute()}

    def contains(path, roots):
        if isinstance(path, int):
            return True  # Only file descriptors opened by this audited process.
        p = Path(os.fsdecode(path)).absolute()
        return ".." not in p.parts and any(p.is_relative_to(root) for root in roots)

    def hook(event, args):
        deny = event.startswith("socket.") or event in {
            "subprocess.Popen",
            "os.system",
            "os.exec",
            "os.spawn",
            "os.posix_spawn",
            "os.startfile",
            "sqlite3.connect",
            "ctypes.dlopen",
        }
        if event == "open":
            path, mode, flags = args
            writing = any(c in (mode or "") for c in "wax+") or bool(
                (flags or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            )
            deny = not contains(path, {ROOT} if writing else {ROOT, *library})
            AUDIT["writes" if writing else "reads"] += 1
        if event in {"os.remove", "os.mkdir", "os.rmdir", "os.rename", "os.link", "os.symlink", "os.chmod", "os.utime"}:
            paths = args[:2] if event in {"os.rename", "os.link", "os.symlink"} else args[:1]
            deny = not all(contains(path, {ROOT}) for path in paths)
        if deny:
            AUDIT["blocked"].append(event)
            raise Refused("AUDIT_BLOCKED")

    sys.addaudithook(hook)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=[
            "a",
            "b",
            "single",
            "timeout",
            "recovery",
            "hold",
            "read",
            "reader",
            "open_old",
            "open_new",
            "read_old",
            "read_new",
        ],
    )
    parser.add_argument("--recover", action="store_true")
    args = parser.parse_args()
    install_audit()
    try:
        if args.recover:
            result = recover(args.action)
        elif args.action == "hold":
            with Lock("hold"):
                durable_write("ready/hold.json", raw({"synthetic": True, "pid": os.getpid()}))
                barrier("hold")
                result = {"status": "HELD_AND_RELEASED"}
        elif args.action == "read":
            body, blob = read_pointer()
            validate_package(body["package"])
            result = {"status": "READ", "pointer": body, "pointer_sha256": digest(blob)}
        elif args.action == "reader":
            result = reader()
        elif args.action.startswith(("open_", "read_")):
            result = session(args.action)
        else:
            result = transition(args.action)
        result.update({"synthetic": True, "project_permission": False, "pid": os.getpid(), "audit": AUDIT})
        print(json.dumps(result, sort_keys=True), flush=True)
        return 2 if result["status"] == "REFUSED" else 0
    except RECORD_ERRORS as exc:
        print(
            json.dumps(
                {
                    "status": "REFUSED",
                    "code": refusal_code(exc),
                    "synthetic": True,
                    "project_permission": False,
                    "pid": os.getpid(),
                    "audit": AUDIT,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
