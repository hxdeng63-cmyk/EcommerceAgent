"""Run only after a trusted verifier has pinned all five public files."""
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
from types import ModuleType
import unittest


def run(verified, scratch):
    audit = {'inspection_thread': None, 'inspector_read_opens': 0, 'blocked': []}
    library_roots = {Path(sys.base_prefix).absolute(), Path(sys.prefix).absolute()}
    writes = {'os.mkdir', 'os.rmdir', 'os.remove', 'os.rename', 'os.link', 'os.symlink',
              'os.chmod', 'os.utime', 'os.truncate'}

    def contained(path, roots):
        if isinstance(path, int):
            return False
        path = Path(os.fsdecode(path)).absolute()
        return '..' not in path.parts and any(path.is_relative_to(root) for root in roots)

    def hook(event, args):
        inspecting = audit['inspection_thread'] == threading.get_ident()
        deny = event.startswith('socket.') or event in {'subprocess.Popen', 'os.system', 'os.exec',
                 'os.posix_spawn', 'os.spawn', 'os.startfile', 'sqlite3.connect', 'ctypes.dlopen'}
        if event == 'open':
            path, mode, flags = args
            writing = bool((flags or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
            writing = writing or any(char in (mode or '') for char in 'wa+x')
            permitted = {scratch} if writing or inspecting else {scratch, *library_roots}
            deny = (inspecting and writing) or not contained(path, permitted)
            if inspecting and not writing:
                audit['inspector_read_opens'] += 1
        if event in writes:
            paths = args[:2] if event in {'os.link', 'os.symlink', 'os.rename'} else args[:1]
            deny = inspecting or not all(contained(path, {scratch}) for path in paths)
        if deny:
            audit['blocked'].append(event)
            raise RuntimeError('portable fixture audit blocked ' + event)

    count = 0
    origins = {}

    def load(filename, path, key):
        blob = verified[filename]
        module = ModuleType(key)
        module.__file__ = os.fspath(path)
        sys.modules[key] = module
        exec(compile(blob, module.__file__, 'exec'), module.__dict__)
        origins[filename] = hashlib.sha256(blob).hexdigest()
        return module

    def load_fixture():
        nonlocal count
        count += 1
        physical = scratch / f'f{count}' / 'installed' / 'inspection.py'
        physical.parent.mkdir(parents=True)
        physical.write_bytes(verified['inspection.py'])
        return load('inspection.py', physical, f'_c08_public_fixture_{count}'), physical.parent.parent / 'fixture'

    sys.addaudithook(hook)
    tests = load('test_inspection.py', scratch / 'test_inspection.py', '_c08_public_tests')
    result = unittest.TextTestRunner(verbosity=2).run(tests.suite(load_fixture, audit))
    payload = {'tests_run': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
               'skipped': len(result.skipped), 'blocked': audit['blocked'], 'fixture_roots': count,
               'inspector_read_opens': audit['inspector_read_opens'], 'origins': origins,
               'activation': 'inactive', 'operational_permission': False}
    print(json.dumps(payload, sort_keys=True))
    return 0 if result.wasSuccessful() and not result.skipped and not audit['blocked'] else 1
