from __future__ import annotations

import hashlib
import importlib.abc
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
TREE = Path(sys.argv[1]).resolve()
CAND = TREE / 'offline/c07/candidate'
MODULE = sys.argv[2]
TROOT = Path(sys.argv[3]).resolve()
CHECKOUT = Path(sys.argv[4]).resolve() if len(sys.argv) > 4 else TREE.parents[2]
TROOT.mkdir(parents=True, exist_ok=True)
reads = set()
blocked = []

def inside(path, root):
    return path == root or root in path.parents

def audit(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo', 'socket.gethostbyname',
                 'socket.gethostbyaddr', 'socket.sendto', 'subprocess.Popen', 'os.system'}:
        blocked.append(event)
        raise AssertionError(f'External operation prohibited: {event}')
    if event == 'sqlite3.connect' and args and args[0] != ':memory:':
        path = Path(args[0]).resolve()
        if not inside(path, TROOT):
            blocked.append(event)
            raise AssertionError('SQLite is confined to synthetic replay storage')
    if event == 'open' and args and isinstance(args[0], (str, bytes, os.PathLike)):
        if len(args) > 2 and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
            write_path = Path(os.fsdecode(args[0])).resolve()
            if not inside(write_path, TROOT) and write_path != Path(os.devnull).resolve():
                blocked.append('outside_fixture_write')
                raise AssertionError(f'Writes are confined to the replay fixture: {write_path.name}')
        filename = os.fsdecode(args[0])
        path = Path(filename).absolute()
        if any(part.lower().startswith('.env') or 'doris514' in part.lower() for part in path.parts):
            blocked.append('private_file_attempt')
            raise AssertionError('Private configuration is unavailable in replay')
        if inside(path, TREE):
            reads.add(path.relative_to(TREE).as_posix())
        if inside(path, CHECKOUT) and not any(inside(path, p) for p in (TREE, BASE, TROOT, Path(sys.prefix))):
            blocked.append('external_workspace_open')
            raise AssertionError(f'Outside isolated replay tree: {path.name}')

os.chdir(TREE)
os.environ['TMP'] = str(TROOT)
os.environ['TEMP'] = str(TROOT)
sys.path[0:0] = [str(CAND / 'source/tests'), str(BASE)]
class CandidateAtomicStore(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        actual = CAND / 'source/services/commerce_tx.py'
        if fullname == 'commerce_tx' and actual.is_file():
            return importlib.util.spec_from_file_location(fullname, actual)

sys.meta_path.insert(0, CandidateAtomicStore())
sys.addaudithook(audit)
try:
    if MODULE in {'restart_prepare', 'restart_resume'}:
        from process_restart import run
        run(MODULE, TROOT)
        ok = True
    else:
        program = unittest.main(module=MODULE, argv=[MODULE, '-v'], exit=False)
        ok = program.result.wasSuccessful()
finally:
    origins = {}
    for name, mod in sorted(sys.modules.items()):
        filename = getattr(mod, '__file__', None)
        if filename and inside(Path(filename).resolve(), TREE):
            p = Path(filename).resolve()
            origins[name] = {'path': p.relative_to(TREE).as_posix(), 'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    print(json.dumps({'module': MODULE, 'audited_tree_opens': sorted(reads),
                      'blocked_calls': blocked, 'modules': origins}, ensure_ascii=False))
sys.exit(0 if ok and not blocked else 1)
