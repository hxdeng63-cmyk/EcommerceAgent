"""Run dormant Stage B in fresh, fixed synthetic roots using the stdlib only."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

HERE = Path(__file__).absolute().parent
SOURCE = HERE / "simulator.py"
COMMANDS, CLEANUPS = [], []
SCENARIOS = []
RUN = None
EXPECTED = None
SIMULATOR_BYTES = None

# This literal is part of the reviewed runner. The child gets it with -c,
# never a loader or executable script from the scenario's installed path.
SOURCE_CAPTURE = """\
import hashlib
import os
from pathlib import Path
import stat
import sys


def file_key(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_nlink)


def direct_origin(path):
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError('SIMULATOR_ORIGIN_MISMATCH')
    for candidate in (path, *path.parents):
        info = candidate.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('SIMULATOR_ORIGIN_MISMATCH')
    file_info = path.lstat()
    if not stat.S_ISREG(file_info.st_mode) or file_info.st_nlink != 1 or file_info.st_ino == 0:
        raise ValueError('SIMULATOR_ORIGIN_MISMATCH')
    return file_key(file_info), file_info.st_ctime_ns


def capture_simulator(path, expected):
    before = direct_origin(path)
    limit = 128 * 1024
    if before[0][3] > limit:
        raise ValueError('SIMULATOR_ORIGIN_MISMATCH')
    with path.open('rb') as stream:
        opened = os.fstat(stream.fileno())
        blob = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    if (file_key(opened) != before[0] or file_key(after) != before[0] or opened.st_ctime_ns != after.st_ctime_ns
            or len(blob) != before[0][3] or direct_origin(path) != before):
        raise ValueError('SIMULATOR_ORIGIN_MISMATCH')
    if hashlib.sha256(blob).hexdigest() != expected:
        raise ValueError('SIMULATOR_PIN_MISMATCH')
    return blob


def interpreter_origin():
    loaded_dll = None
    if sys.platform == 'win32':
        import _winapi
        loaded_dll = _winapi.GetModuleFileName(sys.dllhandle)
    return {'executable': sys.executable, 'base_executable': sys._base_executable,
            'loaded_python_dll': loaded_dll, 'python': sys.version, 'platform': sys.platform,
            'flags': {name: getattr(sys.flags, name) for name in ('isolated', 'dont_write_bytecode', 'no_site', 'utf8_mode')}}
"""

_CAPTURE_HELPERS = {}
exec(SOURCE_CAPTURE, _CAPTURE_HELPERS)
capture_simulator = _CAPTURE_HELPERS["capture_simulator"]
direct_origin = _CAPTURE_HELPERS["direct_origin"]
interpreter_origin = _CAPTURE_HELPERS["interpreter_origin"]

CHILD_BOOTSTRAP = (
    SOURCE_CAPTURE
    + """\

import json

installed, expected, *simulator_args = sys.argv[1:]
path = Path(installed)
record = {'phase': 'child_bootstrap', 'path': installed, 'pid': os.getpid(), 'interpreter': interpreter_origin(),
          'captured_sha256': None}
try:
    if path != Path.cwd() / 'installed' / 'simulator.py':
        raise ValueError('SIMULATOR_ORIGIN_MISMATCH')
    blob = capture_simulator(path, expected)
except (ValueError, OSError) as exc:
    code = str(exc) if isinstance(exc, ValueError) else 'SIMULATOR_ORIGIN_MISMATCH'
    print(json.dumps({**record, 'status': 'REFUSED', 'code': code}), flush=True)
    raise SystemExit(2)

record.update({'status': 'VERIFIED', 'captured_sha256': hashlib.sha256(blob).hexdigest()})
print(json.dumps(record), flush=True)
sys.argv = [installed, *simulator_args]
exec(compile(blob, installed, 'exec'), {'__name__': '__main__', '__file__': installed})
"""
)


def load_model(source, expected):
    blob = capture_simulator(source, expected)
    module = ModuleType("_c08_stage_b_fixture_model")
    module.__file__ = str(source)
    exec(compile(blob, str(source), "exec"), module.__dict__)
    return module, blob


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(M.raw(body))


class Scenario:
    def __init__(self, name):
        # Keep complete test labels in receipts, not repeated in Windows paths.
        self.label = name
        self.base = RUN / ("s" + str(len(SCENARIOS)).zfill(3))
        SCENARIOS.append({"directory": self.base.name, "test": name})
        self.state = self.base / "fixture_state"
        self.installed = self.base / "installed/simulator.py"
        self.installed.parent.mkdir(parents=True)
        self.installed.write_bytes(SIMULATOR_BYTES)
        capture_simulator(self.installed, EXPECTED)
        for relative in (
            "packages/old",
            "packages/new",
            "requests",
            "transitions",
            "ready",
            "barriers",
            "sessions/old-session",
            "sessions/new-session",
            "session_anchors",
        ):
            (self.state / relative).mkdir(parents=True, exist_ok=True)
        for package in ("old", "new"):
            records, _, _ = M.expected_records(package)
            for name, blob in records.items():
                (self.state / "packages" / package / name).write_bytes(blob)
        write(self.state / "pointer.json", M.pointer("old", 0, "fixture-bootstrap"))
        (self.state / "pointer.guard").write_bytes(M.COORDINATION_BYTES)

    def pointer(self):
        return json.loads((self.state / "pointer.json").read_bytes())

    def fixture_snapshot(self):
        return {path.relative_to(self.state).as_posix(): sha(path) for path in self.state.rglob("*") if path.is_file()}

    def request(self, action="single", *, target="new", barrier="none", fault="none", transition=None, expected=None):
        current = self.pointer() if expected is None else expected
        transition = transition or "fixture-" + self.base.name + "-" + action + "-" + str(current["generation"] + 1)
        body = {
            "schema": "fixture-transition-request@1",
            "synthetic": True,
            "operation": "rollback" if target == "old" else "switch",
            "expected_pointer_sha256": M.digest(M.raw(current)),
            "expected_generation": current["generation"],
            "expected_transition_id": current["transition_id"],
            "expected_registry_generation": current["registry_generation"],
            "expected_target_pin": M.package_pin(target),
            "target_registry_generation": 1 if target == "old" else 2,
            "target_package": target,
            "transition_id": transition,
            "barrier": barrier,
            "fault": fault,
        }
        write(self.state / "requests" / (action + ".json"), body)
        return body

    def start(self, action, recover=False):
        capture_simulator(self.installed, EXPECTED)
        # On Windows the venv launcher may be an extra process. Use the base
        # interpreter so Popen.pid is the executing simulator's PID.
        command = [
            sys._base_executable,
            "-I",
            "-B",
            "-S",
            "-X",
            "utf8",
            "-c",
            CHILD_BOOTSTRAP,
            str(self.installed),
            EXPECTED,
            action,
        ]
        if recover:
            command.append("--recover")
        log = self.base / ("process-" + str(len(COMMANDS)) + "-" + action + ".log")
        stream = log.open("wb")
        env = {
            key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "PATH", "COMSPEC", "PATHEXT") if key in os.environ
        }
        try:
            process = subprocess.Popen(command, cwd=self.base, env=env, stdout=stream, stderr=subprocess.STDOUT)
        except BaseException:
            stream.close()
            raise
        record = {
            "argv": command,
            "cwd": str(self.base),
            "pid": process.pid,
            "log": str(log.relative_to(RUN)),
            "simulator_sha256": EXPECTED,
            "started_monotonic": time.monotonic(),
        }
        COMMANDS.append(record)
        return process, stream, log, record

    def finish(self, handle, expected_exit=None):
        process, stream, log, record = handle
        try:
            process.wait(timeout=20)
            timed_out = False
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            timed_out = True
        finally:
            stream.close()
        elapsed = time.monotonic() - record.pop("started_monotonic")
        record.update(
            {
                "exit_code": process.returncode,
                "timed_out": timed_out,
                "elapsed_seconds": elapsed,
                "log_sha256": sha(log),
            }
        )
        text = log.read_text(encoding="utf-8")
        assert not timed_out, text
        lines = text.splitlines()
        assert lines, "Child did not report its bootstrap provenance"
        bootstrap = json.loads(lines[0])
        record["bootstrap"] = bootstrap
        assert bootstrap["phase"] == "child_bootstrap" and bootstrap["pid"] == process.pid, bootstrap
        assert bootstrap["path"] == str(self.installed), bootstrap
        assert Path(bootstrap["interpreter"]["executable"]) == Path(sys._base_executable), bootstrap
        parent_runtime = interpreter_origin()
        for key in ("loaded_python_dll", "python", "platform", "flags"):
            assert bootstrap["interpreter"][key] == parent_runtime[key], bootstrap
        if bootstrap["status"] == "VERIFIED":
            assert bootstrap["captured_sha256"] == EXPECTED, bootstrap
            assert len(lines) == (1 if process.returncode in {70, 71} else 2), text
        else:
            assert bootstrap["status"] == "REFUSED" and bootstrap["captured_sha256"] is None, bootstrap
            assert process.returncode == 2 and len(lines) == 1, text
        payload = json.loads(lines[-1]) if len(lines) > 1 else None
        record["result"] = payload
        if payload:
            assert payload["pid"] == process.pid, "Launcher and simulator PID must agree"
            assert payload["audit"]["blocked"] == [], payload
            assert payload["synthetic"] is True and payload["project_permission"] is False
        if expected_exit is not None:
            assert process.returncode == expected_exit, text
        return payload

    def run(self, action="single", expected_exit=0, recover=False):
        return self.finish(self.start(action, recover), expected_exit)

    def wait_ready(self, action):
        deadline = time.monotonic() + 8
        while not (self.state / "ready" / (action + ".json")).exists():
            if time.monotonic() >= deadline:
                raise AssertionError("Child did not reach deterministic barrier: " + action)
            time.sleep(0.005)

    def go(self, name):
        path = self.state / "barriers" / (name + "-go.json")
        staged = path.with_suffix(".tmp")
        write(staged, {"synthetic": True, "go": name})
        os.replace(staged, path)

    def cleanup_verified_exited_lock(self, handle):
        process = handle[0]
        assert process.poll() in {70, 71}
        path = self.state / "pointer.lock"
        captured = path.read_bytes(), M.identity(path)
        body = json.loads(captured[0])
        intents = [
            json.loads(p.read_bytes())
            for p in (self.state / "transitions").glob("*.json")
            if not p.name.endswith(".complete.json")
        ]
        assert body["pid"] == process.pid and any(
            intent["owner"] == body and intent["owner_identity"] == list(captured[1]) for intent in intents
        )
        assert (path.read_bytes(), M.identity(path)) == captured
        CLEANUPS.append(
            {
                "scenario": self.base.name,
                "pid": process.pid,
                "os_exit_code": process.returncode,
                "lock_sha256": hashlib.sha256(captured[0]).hexdigest(),
                "reason": "Parent observed the exact child exit and matched the intent-bound marker for fixture cleanup.",
            }
        )
        path.unlink()


class StageBTests(unittest.TestCase):
    def scenario(self, suffix=""):
        return Scenario(self._testMethodName + suffix)

    def assert_recovery_refusal(self, scenario, code, generation):
        before = scenario.fixture_snapshot()
        result = scenario.run(expected_exit=2, recover=True)
        self.assertEqual(result["status"], "REFUSED")
        self.assertEqual(result["code"], code)
        self.assertEqual(
            result["pointer_observation"],
            {"pointer": scenario.pointer(), "pointer_sha256": sha(scenario.state / "pointer.json")},
        )
        self.assertEqual(result["pointer_observation"]["pointer"]["generation"], generation)
        self.assertNotIn("pointer", result)
        self.assertNotIn("owner_proof", result)
        self.assertEqual(result["writes"], 0)
        self.assertEqual(result["audit"]["writes"], 0)
        self.assertEqual(scenario.fixture_snapshot(), before)
        return result

    def test_two_real_switches_exactly_one_winner(self):
        s = self.scenario()
        s.request("a", barrier="contest")
        s.request("b", barrier="contest")
        a, b = s.start("a"), s.start("b")
        s.wait_ready("a")
        s.wait_ready("b")
        s.go("contest")
        results = [s.finish(a), s.finish(b)]
        self.assertEqual(sum(x["status"] == "COMMITTED" for x in results), 1)
        self.assertEqual([x["code"] for x in results if x["status"] == "REFUSED"], ["STALE_POINTER"])
        self.assertEqual(s.pointer()["generation"], 1)
        self.assertEqual(s.pointer()["package"], "new")
        self.assertNotEqual(a[0].pid, b[0].pid)

    def test_real_switch_versus_rollback_one_winner(self):
        s = self.scenario()
        s.request()
        s.run()
        s.request("a", target="new", barrier="contest")
        s.request("b", target="old", barrier="contest")
        a, b = s.start("a"), s.start("b")
        s.wait_ready("a")
        s.wait_ready("b")
        s.go("contest")
        results = [s.finish(a), s.finish(b)]
        self.assertEqual(sum(x["status"] == "COMMITTED" for x in results), 1)
        self.assertEqual([x["code"] for x in results if x["status"] == "REFUSED"], ["STALE_POINTER"])
        self.assertEqual(s.pointer()["generation"], 2)

    def test_switch_rollback_reswitch_retains_existing_sessions(self):
        s = self.scenario()
        s.run("open_old")
        old_bytes = {p.name: p.read_bytes() for p in (s.state / "sessions/old-session").iterdir()}
        s.request()
        s.run()
        s.run("open_new")
        new_bytes = {p.name: p.read_bytes() for p in (s.state / "sessions/new-session").iterdir()}
        for target, expected in [("old", 2), ("new", 3)]:
            s.request(target=target)
            s.run()
            self.assertEqual(s.pointer()["generation"], expected)
            self.assertEqual(s.pointer()["package"], target)
            for action, package, generation in [("read_old", "old", 0), ("read_new", "new", 1)]:
                result = s.run(action)
                self.assertEqual(result["session"]["pointer"]["package"], package)
                self.assertEqual(result["session"]["pointer"]["generation"], generation)
                self.assertEqual(result["writes"], 0)
        self.assertEqual(old_bytes, {p.name: p.read_bytes() for p in (s.state / "sessions/old-session").iterdir()})
        self.assertEqual(new_bytes, {p.name: p.read_bytes() for p in (s.state / "sessions/new-session").iterdir()})

    def test_stale_writer_and_aba_refuse_after_old_package_returns(self):
        s = self.scenario()
        original = s.pointer()
        s.request()
        s.run()
        s.request(target="old")
        s.run()
        before = (s.state / "pointer.json").read_bytes()
        s.request(expected=original)
        self.assertEqual(s.run(expected_exit=2)["code"], "STALE_POINTER")
        self.assertEqual((s.state / "pointer.json").read_bytes(), before)

    def test_transition_identity_cannot_be_reused(self):
        s = self.scenario()
        req = s.request(transition="fixture-unique-transition")
        s.run()
        s.request(target="old", transition=req["transition_id"])
        before = (s.state / "pointer.json").read_bytes()
        self.assertEqual(s.run(expected_exit=2)["code"], "TRANSITION_ID_ALREADY_USED")
        self.assertEqual((s.state / "pointer.json").read_bytes(), before)

    def test_missing_and_invalid_pointer_fail_closed(self):
        for mode in ("missing", "invalid", "wrong-type", "wrong-tuple"):
            with self.subTest(mode=mode):
                s = self.scenario("-" + mode)
                s.request()
                if mode == "missing":
                    (s.state / "pointer.json").unlink()
                elif mode == "invalid":
                    (s.state / "pointer.json").write_bytes(b"{}\n")
                else:
                    body = s.pointer()
                    if mode == "wrong-type":
                        body["generation"] = True
                    else:
                        body["versions"]["kb"]["dataset"] = "wrong"
                    write(s.state / "pointer.json", body)
                self.assertEqual(s.run(expected_exit=2)["status"], "REFUSED")

    def test_nested_pointer_booleans_cannot_alias_integer_versions(self):
        for group, field in [("dw", "version"), ("kb", "sequence"), ("index", "version")]:
            with self.subTest(group=group, field=field):
                s = self.scenario("-" + group)
                s.request()
                pointer = s.pointer()
                pointer["versions"][group][field] = True
                write(s.state / "pointer.json", pointer)
                self.assertEqual(s.run("read", expected_exit=2)["code"], "POINTER_BINDING_INVALID")
                self.assertEqual(s.run(expected_exit=2)["code"], "POINTER_BINDING_INVALID")

    def test_live_lock_owner_is_never_taken_over(self):
        s = self.scenario()
        s.request("timeout")
        holder = s.start("hold")
        s.wait_ready("hold")
        before = (s.state / "pointer.lock").read_bytes()
        pointer_before = (s.state / "pointer.json").read_bytes()
        try:
            self.assertEqual(s.run("timeout", expected_exit=2)["code"], "LOCK_TIMEOUT_NO_TAKEOVER")
            self.assertEqual((s.state / "pointer.lock").read_bytes(), before)
            self.assertEqual((s.state / "pointer.json").read_bytes(), pointer_before)
        finally:
            s.go("hold")
            s.finish(holder, 0)

    def test_uncertain_lock_owner_is_never_deleted(self):
        s = self.scenario()
        s.request("timeout")
        blob = b'{"synthetic":true,"owner":"uncertain"}\n'
        (s.state / "pointer.lock").write_bytes(blob)
        self.assertEqual(s.run("timeout", expected_exit=2)["code"], "LOCK_TIMEOUT_NO_TAKEOVER")
        self.assertEqual((s.state / "pointer.lock").read_bytes(), blob)

    def test_owner_must_match_on_release_and_readback(self):
        s = self.scenario()
        s.request(fault="owner_change")
        self.assertEqual(s.run(expected_exit=2)["code"], "LOCK_OWNERSHIP_LOST")
        marker = s.state / "pointer.lock"
        self.assertTrue(marker.exists())
        self.assert_recovery_refusal(s, "RECOVERY_OWNER_UNCERTAIN", 1)
        # Missing evidence still cannot authorize recovery of this pointer.
        marker.rename(s.state / "observed-foreign-marker.json")
        self.assert_recovery_refusal(s, "RECOVERY_OWNER_UNCERTAIN", 1)

    def test_recovery_cannot_certify_the_old_pointer_while_its_writer_is_live(self):
        s = self.scenario()
        s.request(fault="pause")
        writer = s.start("single")
        s.wait_ready("pause")
        try:
            self.assertIsNone(writer[0].poll())
            result = self.assert_recovery_refusal(s, "RECOVERY_OWNER_BUSY", 0)
            self.assertNotEqual(result["pid"], writer[0].pid)
            self.assertIsNone(writer[0].poll())
        finally:
            s.go("pause")
            s.finish(writer, 0)
        self.assertEqual(s.run(recover=True)["status"], "RECOVERED_COMMITTED")

    def test_recovery_cannot_certify_a_pointer_while_a_different_owner_is_live(self):
        s = self.scenario()
        s.request()
        writer = s.run()
        holder = s.start("hold")
        s.wait_ready("hold")
        try:
            self.assertIsNone(holder[0].poll())
            result = self.assert_recovery_refusal(s, "RECOVERY_OWNER_BUSY", 1)
            self.assertEqual(len({result["pid"], holder[0].pid, writer["pid"]}), 3)
            self.assertIsNone(holder[0].poll())
        finally:
            s.go("hold")
            s.finish(holder, 0)
        result = s.run(recover=True)
        self.assertEqual(result["status"], "RECOVERED_COMMITTED")
        self.assertEqual(
            result["owner_proof"], {"pid": writer["pid"], "process_lease": "released", "basis": "verified_completion"}
        )
        self.assertEqual(result["audit"]["writes"], 0)

    def test_recovery_requires_an_intact_completion_when_no_marker_remains(self):
        s = self.scenario()
        req = s.request()
        s.run()
        completed = s.state / "transitions" / (req["transition_id"] + ".complete.json")
        exact = completed.read_bytes()
        completed.write_bytes(b"{}\n")
        self.assert_recovery_refusal(s, "RECOVERY_COMPLETION_UNCERTAIN", 1)
        completed.unlink()
        self.assert_recovery_refusal(s, "RECOVERY_OWNER_UNCERTAIN", 1)
        completed.write_bytes(exact)
        self.assertEqual(s.run(recover=True)["status"], "RECOVERED_COMMITTED")

    def test_recovery_refuses_same_byte_replacements_of_the_owner_or_lease(self):
        for name in ("pointer.lock", "pointer.guard"):
            with self.subTest(name=name):
                s = self.scenario("-" + name)
                s.request(fault="postcommit_exit")
                s.run(expected_exit=71)
                path = s.state / name
                replacement = s.state / "replacement.tmp"
                replacement.write_bytes(path.read_bytes())
                os.replace(replacement, path)
                self.assert_recovery_refusal(s, "RECOVERY_OWNER_UNCERTAIN", 1)

    def test_each_target_source_review_registry_and_version_asset_is_bound(self):
        for name in (
            "source.txt",
            "test.txt",
            "query.sql",
            "review.json",
            "registry.json",
            "kb.json",
            "index.json",
            "dw.json",
        ):
            with self.subTest(name=name):
                s = self.scenario("-" + name.replace(".", "-"))
                s.request()
                target = s.state / "packages/new" / name
                target.write_bytes(target.read_bytes() + b"\n")
                before = (s.state / "pointer.json").read_bytes()
                self.assertEqual(s.run(expected_exit=2)["code"], "PACKAGE_PIN_MISMATCH")
                self.assertEqual((s.state / "pointer.json").read_bytes(), before)

    def test_internally_rebound_reduced_package_refuses(self):
        s = self.scenario()
        s.request()
        root = s.state / "packages/new"
        (root / "test.txt").unlink()
        for path in root.glob("*.json"):
            body = json.loads(path.read_bytes())
            if "sources" in body:
                body["sources"].pop("test.txt", None)
            write(path, body)
        self.assertEqual(s.run(expected_exit=2)["code"], "PACKAGE_LAYOUT_INVALID")

    def test_linked_or_aliased_target_asset_refuses(self):
        for kind in ("symlink", "hardlink"):
            with self.subTest(kind=kind):
                s = self.scenario("-" + kind)
                s.request()
                target = s.state / "packages/new/query.sql"
                alias = s.state / "alias-query.sql"
                if kind == "symlink":
                    target.rename(alias)
                    target.symlink_to(alias)
                else:
                    os.link(target, alias)
                self.assertEqual(s.run(expected_exit=2)["status"], "REFUSED")
                self.assertEqual(s.pointer()["generation"], 0)

    def test_original_snapshot_identity_survives_byte_restoration(self):
        s = self.scenario()
        s.request(fault="pause")
        child = s.start("single")
        s.wait_ready("pause")
        target = s.state / "packages/new/query.sql"
        replacement = s.state / "replacement-query.sql"
        replacement.write_bytes(target.read_bytes())
        os.replace(replacement, target)
        before = (s.state / "pointer.json").read_bytes()
        s.go("pause")
        self.assertEqual(s.finish(child, 2)["code"], "SNAPSHOT_UNSTABLE")
        self.assertEqual((s.state / "pointer.json").read_bytes(), before)

    def test_drift_while_serialized_before_commit_refuses(self):
        for name in ("query.sql", "registry.json"):
            with self.subTest(name=name):
                s = self.scenario("-" + name.replace(".", "-"))
                s.request(fault="pause")
                child = s.start("single")
                s.wait_ready("pause")
                before = (s.state / "pointer.json").read_bytes()
                target = s.state / "packages/new" / name
                target.write_bytes(target.read_bytes() + b"\n")
                s.go("pause")
                self.assertEqual(s.finish(child, 2)["code"], "PACKAGE_PIN_MISMATCH")
                self.assertEqual((s.state / "pointer.json").read_bytes(), before)

    def test_precommit_crash_restart_recovers_old_state_idempotently(self):
        s = self.scenario()
        s.request(fault="precommit_exit")
        before = (s.state / "pointer.json").read_bytes()
        child = s.start("single")
        s.finish(child, 70)
        self.assertEqual((s.state / "pointer.json").read_bytes(), before)
        fixture = s.fixture_snapshot()
        a, b = s.run(recover=True), s.run(recover=True)
        self.assertEqual(a["status"], "RECOVERED_NOT_COMMITTED")
        self.assertEqual(a["pointer_sha256"], b["pointer_sha256"])
        self.assertNotEqual(a["pid"], child[0].pid)
        for result in (a, b):
            self.assertEqual(result["status"], "RECOVERED_NOT_COMMITTED")
            self.assertEqual(result["writes"], 0)
            self.assertEqual(result["audit"]["writes"], 0)
            self.assertEqual(
                result["owner_proof"],
                {"pid": child[0].pid, "process_lease": "released", "basis": "matched_exited_predecessor"},
            )
        self.assertEqual(s.fixture_snapshot(), fixture)
        s.cleanup_verified_exited_lock(child)

    def test_postcommit_crash_restart_identifies_committed_without_retry(self):
        s = self.scenario()
        s.request(fault="postcommit_exit")
        child = s.start("single")
        s.finish(child, 71)
        fixture = s.fixture_snapshot()
        a, b = s.run(recover=True), s.run(recover=True)
        self.assertEqual(a["status"], "RECOVERED_COMMITTED")
        self.assertEqual(a["pointer_sha256"], b["pointer_sha256"])
        self.assertEqual(a["pointer"]["generation"], 1)
        for result in (a, b):
            self.assertEqual(result["status"], "RECOVERED_COMMITTED")
            self.assertEqual(result["writes"], 0)
            self.assertEqual(result["audit"]["writes"], 0)
            self.assertEqual(
                result["owner_proof"],
                {"pid": child[0].pid, "process_lease": "released", "basis": "matched_exited_predecessor"},
            )
        self.assertEqual(s.fixture_snapshot(), fixture)
        s.cleanup_verified_exited_lock(child)
        self.assertEqual(s.run(expected_exit=2)["code"], "STALE_POINTER")

    def test_recovery_rechecks_each_request_field_over_both_outcomes(self):
        mismatches = {
            "expected_transition_id": "fixture-other-predecessor",
            "expected_registry_generation": 99,
            "expected_target_pin": "0" * 64,
            "target_registry_generation": 99,
        }
        for fault, exit_code, generation in [("precommit_exit", 70, 0), ("postcommit_exit", 71, 1)]:
            for field, value in mismatches.items():
                with self.subTest(fault=fault, field=field):
                    s = self.scenario("-" + fault + "-" + field)
                    req = s.request(fault=fault)
                    s.run(expected_exit=exit_code)
                    request_path = s.state / "requests/single.json"
                    intent_path = s.state / "transitions" / (req["transition_id"] + ".json")
                    original_intent = json.loads(intent_path.read_bytes())
                    write(request_path, {**req, field: value})
                    self.assert_recovery_refusal(s, "RECOVERY_REQUEST_MISMATCH", generation)
                    write(intent_path, {**original_intent, "request_sha256": sha(request_path)})
                    self.assert_recovery_refusal(s, "RECOVERY_AMBIGUOUS", generation)

    def test_recovery_binds_the_whole_request_even_when_its_tuple_is_unchanged(self):
        s = self.scenario()
        req = s.request(fault="precommit_exit")
        s.run(expected_exit=70)
        request_path = s.state / "requests/single.json"
        write(request_path, {**req, "barrier": "contest"})
        self.assert_recovery_refusal(s, "RECOVERY_REQUEST_MISMATCH", 0)
        write(request_path, req)
        self.assertEqual(s.run(recover=True)["status"], "RECOVERED_NOT_COMMITTED")

    def test_recovery_rechecks_the_inactive_package_in_both_outcomes(self):
        for fault, exit_code, generation, package in [
            ("precommit_exit", 70, 0, "new"),
            ("postcommit_exit", 71, 1, "old"),
        ]:
            with self.subTest(fault=fault):
                s = self.scenario("-" + fault)
                s.request(fault=fault)
                s.run(expected_exit=exit_code)
                (s.state / "packages" / package / "registry.json").write_bytes(b"{}\n")
                self.assert_recovery_refusal(s, "PACKAGE_PIN_MISMATCH", generation)

    def test_recovery_refuses_a_legacy_intent_without_ownership_evidence(self):
        s = self.scenario()
        req = s.request(fault="precommit_exit")
        s.run(expected_exit=70)
        intent_path = s.state / "transitions" / (req["transition_id"] + ".json")
        intent = json.loads(intent_path.read_bytes())
        legacy = {
            key: intent[key]
            for key in (
                "synthetic",
                "transition_id",
                "operation",
                "old_pointer_sha256",
                "new_pointer_sha256",
                "old_pointer",
                "new_pointer",
            )
        }
        write(intent_path, {**legacy, "schema": "fixture-transition-intent@1", "pid": intent["owner"]["pid"]})
        self.assert_recovery_refusal(s, "RECOVERY_AMBIGUOUS", 0)

    def test_ambiguous_recovery_refuses(self):
        s = self.scenario()
        s.request(fault="precommit_exit")
        child = s.start("single")
        s.finish(child, 70)
        write(s.state / "pointer.json", M.pointer("old", 99, "fixture-unrelated-transition"))
        self.assertEqual(s.run(expected_exit=2, recover=True)["code"], "RECOVERY_AMBIGUOUS")

    def test_incomplete_preparation_never_publishes_a_pointer(self):
        s = self.scenario()
        before = (s.state / "pointer.json").read_bytes()
        (s.state / "pointer-orphan-incomplete.tmp").write_bytes(b'{"partial":')
        result = s.run("read")
        self.assertEqual(result["pointer"]["generation"], 0)
        self.assertEqual((s.state / "pointer.json").read_bytes(), before)

    def test_rollback_revalidates_retained_original_target(self):
        s = self.scenario()
        s.request()
        s.run()
        s.request(target="old")
        path = s.state / "packages/old/grant.json"
        path.write_bytes(path.read_bytes() + b"\n")
        before = (s.state / "pointer.json").read_bytes()
        self.assertEqual(s.run(expected_exit=2)["code"], "PACKAGE_PIN_MISMATCH")
        self.assertEqual((s.state / "pointer.json").read_bytes(), before)

    def test_readback_uncertainty_never_reports_success(self):
        s = self.scenario()
        s.request(fault="readback_bad")
        self.assertEqual(s.run(expected_exit=2)["code"], "POINTER_SCHEMA_INVALID")
        self.assertEqual(s.run("read", expected_exit=2)["status"], "REFUSED")
        self.assertEqual(s.run(expected_exit=2, recover=True)["status"], "REFUSED")

    def test_concurrent_and_restarted_readers_see_complete_generations(self):
        s = self.scenario()
        observer = s.start("reader")
        s.wait_ready("reader")
        for package in ("new", "old", "new"):
            s.request(target=package)
            s.run()
        time.sleep(0.03)
        write(s.state / "barriers/reader-stop.json", {"synthetic": True, "stop": True})
        result = s.finish(observer, 0)
        seen = result["seen"]
        self.assertIn("0:old", seen)
        self.assertIn("3:new", seen)
        for record in seen.values():
            body = record["pointer"]
            self.assertEqual(body, M.pointer(body["package"], body["generation"], body["transition_id"]))
            self.assertEqual(record["sha256"], M.digest(M.raw(body)))
        self.assertEqual(s.run("read")["pointer"]["generation"], 3)

    def test_missing_and_corrupt_session_pin_refuse_without_migration(self):
        for kind in ("missing", "corrupt", "changed-content"):
            with self.subTest(kind=kind):
                s = self.scenario("-" + kind)
                s.run("open_old")
                s.request()
                s.run()
                path = s.state / "sessions/old-session/pin.json"
                if kind == "missing":
                    path.unlink()
                elif kind == "corrupt":
                    path.write_bytes(b"{}\n")
                else:
                    (s.state / "sessions/old-session/tasks.json").write_bytes(b"{}\n")
                before = {p.name: p.read_bytes() for p in (s.state / "sessions/old-session").iterdir()}
                self.assertEqual(s.run("read_old", expected_exit=2)["status"], "REFUSED")
                self.assertEqual(before, {p.name: p.read_bytes() for p in (s.state / "sessions/old-session").iterdir()})

    def test_registry_generation_and_target_pin_mismatch_refuse(self):
        for field, value in [
            ("expected_registry_generation", 99),
            ("target_registry_generation", 99),
            ("expected_target_pin", "0" * 64),
        ]:
            s = self.scenario("-" + field)
            req = s.request()
            req[field] = value
            write(s.state / "requests/single.json", req)
            before = (s.state / "pointer.json").read_bytes()
            self.assertEqual(s.run(expected_exit=2)["status"], "REFUSED")
            self.assertEqual((s.state / "pointer.json").read_bytes(), before)

    def test_parent_compiles_the_verified_capture_even_if_its_path_drifts(self):
        s = self.scenario()
        capture = capture_simulator
        actual = []

        def capture_then_change_path(path, expected):
            blob = capture(path, expected)
            actual.append(hashlib.sha256(blob).hexdigest())
            path.write_bytes(b"\x00")
            return blob

        try:
            with patch.dict(load_model.__globals__, {"capture_simulator": capture_then_change_path}):
                loaded, blob = load_model(s.installed, EXPECTED)
            self.assertEqual(actual, [EXPECTED])
            self.assertEqual(blob, SIMULATOR_BYTES)
            self.assertEqual(loaded.ROOT, s.state)
            self.assertEqual(s.installed.read_bytes(), b"\x00")
            with self.assertRaisesRegex(ValueError, "SIMULATOR_PIN_MISMATCH"):
                load_model(s.installed, EXPECTED)
        finally:
            s.installed.write_bytes(SIMULATOR_BYTES)

    def test_child_bootstrap_refuses_drift_after_the_parent_check(self):
        s = self.scenario()
        launch = subprocess.Popen
        prior = s.fixture_snapshot()

        def change_path_and_launch(command, **kwargs):
            self.assertEqual(command[6:8], ["-c", CHILD_BOOTSTRAP])
            self.assertEqual(capture_simulator(s.installed, EXPECTED), SIMULATOR_BYTES)
            s.installed.write_bytes(b"\x00")
            return launch(command, **kwargs)

        try:
            with patch.object(subprocess, "Popen", change_path_and_launch):
                child = s.start("read")
            self.assertIsNone(s.finish(child, 2))
            bootstrap = child[3]["bootstrap"]
            self.assertEqual(bootstrap["code"], "SIMULATOR_PIN_MISMATCH")
            self.assertIsNone(bootstrap["captured_sha256"])
            self.assertEqual(s.fixture_snapshot(), prior)
        finally:
            s.installed.write_bytes(SIMULATOR_BYTES)
        self.assertEqual(s.run("read")["pointer"]["generation"], 0)


def main():
    global M, RUN, EXPECTED, SIMULATOR_BYTES
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    runtime = interpreter_origin()
    if not all(runtime["flags"].values()) or sys.flags.optimize:
        parser.error("Use -I -B -S -X utf8 with assertions enabled")
    EXPECTED = args.sha256
    source_origin = direct_origin(SOURCE)
    M, SIMULATOR_BYTES = load_model(SOURCE, EXPECTED)
    roots = HERE / "runs"
    roots.mkdir(exist_ok=True)
    RUN = Path(tempfile.mkdtemp(prefix="stage-b-", dir=roots))
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(StageBTests))
    capture_simulator(SOURCE, EXPECTED)
    assert direct_origin(SOURCE) == source_origin
    for scenario in SCENARIOS:
        installed = RUN / scenario["directory"] / "installed/simulator.py"
        capture_simulator(installed, EXPECTED)
        scenario.update({"installed_origin": str(installed), "final_simulator_sha256": EXPECTED})
    runtime["executable_sha256"] = sha(Path(runtime["executable"]))
    runtime["base_executable_sha256"] = sha(Path(runtime["base_executable"]))
    if runtime["loaded_python_dll"]:
        runtime["loaded_python_dll_sha256"] = sha(Path(runtime["loaded_python_dll"]))
    payload = {
        "schema": "c08-stage-b-offline-replay@2",
        "tests_run": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "interpreter": runtime,
        "simulator_sha256": EXPECTED,
        "commands": COMMANDS,
        "parent_simulator_origin": str(SOURCE),
        "parent_compile_sha256": hashlib.sha256(SIMULATOR_BYTES).hexdigest(),
        "child_bootstrap_sha256": hashlib.sha256(CHILD_BOOTSTRAP.encode("ascii")).hexdigest(),
        "scenarios": SCENARIOS,
        "verified_exited_fixture_lock_cleanups": CLEANUPS,
        "source_before_after_unchanged": True,
        "fixture_roots": len([p for p in RUN.iterdir() if p.is_dir()]),
        "real_child_processes": len(COMMANDS),
        "audit_blocked": sum(len(c["result"]["audit"]["blocked"]) for c in COMMANDS if c.get("result")),
        "project_permission": False,
        "durability_limit": "File fsync and atomic replacement/readback tested. Windows directory fsync and hardware power-loss durability not proven.",
    }
    (RUN / "processes.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                k: v
                for k, v in payload.items()
                if k not in {"commands", "scenarios", "verified_exited_fixture_lock_cleanups"}
            }
        )
    )
    print(RUN / "processes.json")
    return 0 if result.wasSuccessful() and not result.skipped and payload["audit_blocked"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
