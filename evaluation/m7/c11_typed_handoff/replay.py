"""Materialize pinned public inputs in fresh directories before importing any fixture."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUTS_SHA256 = "b58ced041f16e8a6549596c5b12bf902a587204ba6fc6c699928e6a340757939"
ARCHIVE = Path("evaluation/m7/c11_adapter_fixture")
FIXTURE = Path("Temp/c11")
ADAPTER_INPUT = "evaluation/m7/c11_adapter_fixture/fixture_adapter.py"
ADAPTER_ANCHOR_PREFIX = (
    b"    report_bytes = path_for_read(report_path).read_bytes()\n"
    b'    require(hashlib.sha256(report_bytes).hexdigest() == report["_sha256"], "REPORT_ID_UNVERIFIED")\n'
)
ADAPTER_ANCHOR_SUFFIX = b"    return (\n        response,\n"
ADAPTER_ANCHOR = ADAPTER_ANCHOR_PREFIX + ADAPTER_ANCHOR_SUFFIX
ADAPTER_INSERTION = (
    b"    if columns is not None:\n"
    b'        response["columns"] = copy.deepcopy(columns)\n'
    b'        response["truncated"] = report["truncated"]\n'
)
ADAPTER_REPLACEMENT = ADAPTER_ANCHOR_PREFIX + ADAPTER_INSERTION + ADAPTER_ANCHOR_SUFFIX


def verify(data: bytes, sha256: str, source: str) -> bytes:
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"SHA-256 mismatch for {source}")
    return data


def write_new(root: Path, name: str | Path, data: bytes) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)


def overlay_adapter(source: bytes) -> bytes:
    anchor_count = source.count(ADAPTER_ANCHOR)
    if anchor_count != 1:
        raise ValueError(f"adapter anchor count must be 1, got {anchor_count}")
    return source.replace(ADAPTER_ANCHOR, ADAPTER_REPLACEMENT, 1)


def read_git_inputs(repo: Path, section: dict) -> dict[str, bytes]:
    contents = {}
    for name, sha256 in section["files"].items():
        oid = f"{section['commit']}:{name}"
        data = subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), "cat-file", "blob", oid])
        contents[name] = verify(data, sha256, oid)
    return contents


def materialize(repo: Path, scratch: Path) -> tuple[Path, Path]:
    pins = json.loads(verify((ROOT / "inputs.json").read_bytes(), INPUTS_SHA256, "inputs.json"))
    current = read_git_inputs(repo, pins["current"])
    archive = read_git_inputs(repo, pins["archive"])
    historical = read_git_inputs(repo, pins["historical"])
    handoff = {name: verify((ROOT / name).read_bytes(), sha, name) for name, sha in pins["handoff"].items()}
    derived_adapter = verify(overlay_adapter(archive[ADAPTER_INPUT]), pins["derived_adapter_sha256"], "derived adapter")

    modern_root, historical_root = scratch / "c", scratch / "h"
    for name, data in (current | archive).items():
        write_new(modern_root, name, data)
    for name, data in (historical | archive).items():
        write_new(historical_root, name, data)
    for name, data in archive.items():
        filename = Path(name).relative_to(ARCHIVE)
        write_new(modern_root, FIXTURE / filename, data)
        write_new(historical_root, FIXTURE / filename, data)
    for name, data in handoff.items():
        write_new(modern_root, FIXTURE / name, data)

    derived = modern_root / FIXTURE
    (derived / "fixture_adapter.py").write_bytes(derived_adapter)
    return modern_root, historical_root


def run_checks(scratch: Path, modern: Path, historical: Path) -> int:
    python = [sys.executable, "-X", "utf8", "-B"]
    checks = (
        ("handoff", modern / FIXTURE, python + ["-I", "test_typed_handoff.py"], 3),
        ("m7", modern, python + ["-E", "-s", "-m", "unittest", "discover", "-s", "tests/m7", "-v"], 131),
        ("historical", historical / FIXTURE, python + ["-E", "-s", "-m", "unittest", "-v", "test_fixture_adapter"], 10),
    )
    receipt = []
    for name, cwd, command, expected_tests in checks:
        result = subprocess.run(command, cwd=cwd, capture_output=True, check=False)
        write_new(scratch, f"{name}.stdout", result.stdout)
        write_new(scratch, f"{name}.stderr", result.stderr)
        expected = f"Ran {expected_tests} tests".encode()
        verified = result.returncode == 0 and expected in result.stderr and b"skipped=" not in result.stderr
        receipt.append(
            {
                "name": name,
                "working_directory": str(cwd.relative_to(scratch)),
                "command": command,
                "exit_code": result.returncode,
                "expected_tests": expected_tests,
                "passed_without_skips": verified,
            }
        )
        print(f"{name}: exit={result.returncode}, expected_tests={expected_tests}, verified={verified}", flush=True)
    write_new(scratch, "commands.json", (json.dumps(receipt, indent=2) + "\n").encode())
    return 0 if all(check["passed_without_skips"] for check in receipt) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path, help="repository containing the three pinned commits")
    parser.add_argument("--scratch", required=True, type=Path, help="new directory for the public-synthetic replay")
    args = parser.parse_args()
    repo = args.repo.resolve(strict=True)
    scratch = args.scratch.resolve()
    scratch.mkdir()
    modern, historical = materialize(repo, scratch)
    return run_checks(scratch, modern, historical)


if __name__ == "__main__":
    sys.exit(main())
