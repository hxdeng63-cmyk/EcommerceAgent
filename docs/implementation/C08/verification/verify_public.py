"""Trusted bootstrap: check an OUT-OF-BAND allowlist pin before candidate code.

This verifier is outside the five-file candidate and needs its own independent
review. Supplying a pin read from an untrusted candidate proves no review.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from types import ModuleType

BASE = Path(__file__).absolute().parents[1]
LOGICAL = 'docs/implementation/C08/public'
ROOT = BASE / 'public' / LOGICAL
NAMES = frozenset({'inspection.py', 'test_inspection.py', 'replay.py', 'README.md', 'allowlist.json'})


class Refused(Exception):
    pass


def require(ok, reason):
    if not ok:
        raise Refused(reason)


def identity(path, directory=False):
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400, 'LINK_OR_REPARSE')
    require(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode), 'NOT_REGULAR')
    require(info.st_ino != 0 and (directory or info.st_nlink == 1), 'PHYSICAL_ALIAS')
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_nlink)


def unique(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, 'DUPLICATE_KEY')
        value[key] = item
    return value


def verify(expected):
    require(type(expected) is str and re.fullmatch('[0-9a-f]{64}', expected) is not None, 'MISSING_INDEPENDENT_PIN')
    directories = {}
    for directory in [*reversed(ROOT.parents), ROOT]:
        directories[directory] = identity(directory, True)
    observed = [entry.name for entry in ROOT.iterdir()]
    require(set(observed) == NAMES and len(observed) == len({name.casefold() for name in observed}), 'EXACT_LAYOUT_REQUIRED')
    captured, identities = {}, {}
    for name in sorted(NAMES):
        path = ROOT / name
        before = identity(path)
        require(before[3] < 512 * 1024, 'FILE_TOO_LARGE')
        with path.open('rb') as stream:
            fd = os.fstat(stream.fileno())
            opened = (fd.st_dev, fd.st_ino, fd.st_mode, fd.st_size, fd.st_mtime_ns, fd.st_ctime_ns, fd.st_nlink)
            require(opened[:5] + opened[6:] == before[:5] + before[6:], 'SNAPSHOT_CHANGED')
            raw = stream.read(512 * 1024)
            fd = os.fstat(stream.fileno())
            require((fd.st_dev, fd.st_ino, fd.st_mode, fd.st_size, fd.st_mtime_ns, fd.st_ctime_ns, fd.st_nlink) == opened,
                    'SNAPSHOT_CHANGED')
        require(identity(path) == before and len(raw) == before[3], 'SNAPSHOT_CHANGED')
        require(all(other[:2] != before[:2] for other in identities.values()), 'PHYSICAL_ALIAS')
        captured[name], identities[name] = raw, before
    require(hashlib.sha256(captured['allowlist.json']).hexdigest() == expected, 'ANCHOR_MISMATCH')
    allow = json.loads(captured['allowlist.json'].decode('ascii'), object_pairs_hook=unique)
    require(type(allow) is dict and set(allow) == {'schema', 'logical_base', 'files'}, 'ALLOWLIST_SCHEMA')
    require(allow['schema'] == 'c08-public-five-file-allowlist@1' and allow['logical_base'] == LOGICAL, 'ALLOWLIST_SCOPE')
    require(type(allow['files']) is dict and set(allow['files']) == NAMES - {'allowlist.json'}, 'ALLOWLIST_LAYOUT')
    for name, digest in allow['files'].items():
        require(type(digest) is str and re.fullmatch('[0-9a-f]{64}', digest) is not None, 'ALLOWLIST_HASH')
        require(hashlib.sha256(captured[name]).hexdigest() == digest, 'FILE_HASH_MISMATCH')
    for name in sorted(NAMES):
        require(identity(ROOT / name) == identities[name] and (ROOT / name).read_bytes() == captured[name], 'SNAPSHOT_CHANGED')
    require({p.name for p in ROOT.iterdir()} == NAMES, 'EXACT_LAYOUT_REQUIRED')
    for directory, before in directories.items():
        # Other sessions may touch workspace ancestors; their inode/mode still
        # must match. The candidate directory must remain completely stable.
        observed = identity(directory, True)
        require(observed == before if directory == ROOT else observed[:3] == before[:3], 'SNAPSHOT_CHANGED')
    return captured


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sha256', required=True, help='independently obtained allowlist SHA-256')
    args = parser.parse_args()
    try:
        verified = verify(args.sha256)
    except (Refused, OSError, ValueError, RecursionError) as exc:
        print(json.dumps({'verified': False, 'candidate_executed': False,
                          'reason': str(exc) if isinstance(exc, Refused) else 'UNREADABLE_OR_INVALID'}))
        return 2
    # Only captured, verified bytes are compiled, including the runner.
    compiled = compile(verified['replay.py'], str(ROOT / 'replay.py'), 'exec')
    module = ModuleType('_c08_independently_pinned_replay')
    module.__file__ = str(ROOT / 'replay.py')
    sys.modules[module.__name__] = module
    exec(compiled, module.__dict__)
    run_root = BASE / 'verification/runs'
    run_root.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix='public-', dir=run_root))
    print(json.dumps({'verified': True, 'candidate_executed': True,
                      'allowlist_sha256': args.sha256,
                      'whole_candidate_sha256': hashlib.sha256(b''.join(
                          name.encode() + b'\0' + hashlib.sha256(verified[name]).digest()
                          for name in sorted(NAMES))).hexdigest(), 'scratch': str(scratch)}), flush=True)
    return module.run(verified, scratch)


if __name__ == '__main__':
    raise SystemExit(main())
