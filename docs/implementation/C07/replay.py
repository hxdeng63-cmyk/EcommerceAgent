"""Assemble and run the isolated C07 candidate from a clean checkout."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
MODULES = (
    'test_m6_b5_analysis_entry', 'test_m6_b5_clarification_flow', 'test_c07_flow',
    'restart_prepare', 'restart_resume',
)
TIMEOUT_S = 90
WINDOWS_ENV = ('SYSTEMROOT', 'WINDIR', 'PATH', 'COMSPEC', 'PATHEXT', 'USERPROFILE')


def checked(root: Path, relative: str, expected: str) -> bytes:
    parts = PurePosixPath(relative).parts
    if (not parts or '/'.join(parts) != relative or any(
            part in {'.', '..', '/'} or ':' in part or '\\' in part
            or part.startswith('.env') or 'doris514' in part.lower() for part in parts)):
        raise ValueError(f'Unsafe source path: {relative}')
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink() or path.is_junction():
            raise ValueError(f'Linked source path: {relative}')
    raw = path.read_bytes()
    observed = hashlib.sha256(raw).hexdigest()
    if expected != observed:
        raise ValueError(f'Source drift for {relative}: expected {expected}, got {observed}')
    return raw


def copy_checked(sources: Path, target: Path, bindings: dict[str, str]) -> None:
    for path, sha in bindings.items():
        raw = checked(sources, path, sha)
        out = target / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(raw)


def verify(root: Path, bindings: dict[str, str]) -> None:
    for path, sha in bindings.items():
        checked(root, path, sha)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkout', type=Path, default=HERE.parents[2])
    parser.add_argument('--evidence-dir', type=Path, help='New directory for synthetic output and receipts')
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    if args.evidence_dir is None:
        evidence = Path(tempfile.mkdtemp(prefix='commerce-c07-')).resolve()
    else:
        evidence = args.evidence_dir.resolve()
        evidence.mkdir(parents=True)
    manifest_path = HERE / 'source_manifest.json'
    manifest_bytes = manifest_path.read_bytes()
    spec = json.loads(manifest_bytes)
    dependencies = spec['root_dependencies']
    overlay = spec['candidate_files']
    drivers = spec['replay_files']
    tree = evidence / 'tree'
    candidate = tree / 'offline/c07/candidate'
    harness = evidence / 'harness'
    copy_checked(checkout, tree, dependencies)
    copy_checked(HERE / 'candidate', candidate, overlay)
    copy_checked(HERE, harness, drivers)
    command_results: list[dict] = []
    env = {key: os.environ[key] for key in WINDOWS_ENV if key in os.environ}
    for module in MODULES:
        scratch = evidence / ('restart' if module.startswith('restart_') else module)
        command = [sys.executable, '-I', '-B', '-X', 'utf8', str(harness / 'run_one.py'),
                   str(tree), module, str(scratch), str(checkout)]
        log = evidence / f'{module}.log'
        with log.open('wb') as stream:
            proc = subprocess.Popen(command, cwd=tree, env=env, stdout=stream, stderr=subprocess.STDOUT)
            try:
                proc.wait(timeout=TIMEOUT_S)
                timed_out = False
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                timed_out = True
        command_results.append({'argv': command, 'cwd': str(tree), 'pid': proc.pid,
                                'exit_code': proc.returncode, 'timed_out': timed_out,
                                'log': log.name, 'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest()})
        print(f'{module} exit {proc.returncode}, timeout {timed_out}', flush=True)
        if module == 'restart_prepare' and (timed_out or proc.returncode):
            break
    verify(checkout, dependencies)
    verify(tree, dependencies)
    verify(HERE / 'candidate', overlay)
    verify(candidate, overlay)
    verify(HERE, drivers)
    verify(harness, drivers)
    if manifest_path.read_bytes() != manifest_bytes:
        raise ValueError('Source manifest changed during replay')
    versions = {p: importlib.metadata.version(p) for p in (
        'langchain', 'langgraph', 'langgraph-checkpoint-sqlite')}
    result = {'candidate_manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
              'python': sys.version, 'packages': versions, 'commands': command_results,
              'before_and_after_manifest_checks': True}
    (evidence / 'processes.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(evidence / 'processes.json')
    return int(len(command_results) != len(MODULES) or any(
        r['exit_code'] or r['timed_out'] for r in command_results))


if __name__ == '__main__':
    raise SystemExit(main())
