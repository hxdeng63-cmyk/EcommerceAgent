"""Read-only demonstration of an independently pinned synthetic record chain."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat
from types import MappingProxyType


_ROOT = Path(__file__).absolute().parent.parent / 'fixture'
_CANDIDATE = 'candidate_composition_qualification_v2'
_FINAL = 'final_composition_adoption_v2'
# An external exact-byte seal covers these expectations. They never come from
# the inspected package, the environment, or a caller-provided trust profile.
_COMMON_PINS = {
    'assets/query.sql': 'b4e0497804e46e0a0b0b8c31975b062152d551bac49c3c2e80932567b4085dcd',
    'assets/coverage.txt': 'ad6440ae9eae42cc854d0f45fa1f275f518aae392acefdd287ca5640c28db2e8',
    'assets/dw.json': 'c1869e290525938c722374258809630dfd4b6aeba4d2e1ebadbcda5e7eba6d9f',
    'assets/kb.json': '887f876c77e48fe1773fce92d9374906e6e5f88033548aa2a814d088dccd2c8e',
    'assets/index.json': '944d83cef3dad88228a103c3ab94213821e54985cc83694e2b683eac93c47a7a',
    'issuer.json': '13917c89b4f6ecc8e33ea39387e0fab057982f467b033355f19dde9900840bf3',
    'identities.json': '9e81a6c203b255f894b40bc9df68751b7fe7114ba31f0002f504c0c8cbb0a105',
    'versions.json': '857eb135a7d1c614ffb1572ff3ceeade8f712dde6ddbcb2d618cdaf1953731e7',
}
_PURPOSE_PINS = {
    'candidate_composition_qualification_v2': {
        'manifest.json': 'b945dd4f11f03788aa3b148335addf8e5c75c45bde7f4a8964cb7fd6e213d033',
        'scope.json': 'c3eefab77e9ca96c6547286cee55bfc7e8b55f84519503a4ed45f909d310fcb8',
        'review.json': '6083d8f25ebd86808b9e421d2bac5d584d9dd93985c688bc328df70842abb888',
        'grant.json': '5d4dfee5479c715ce98e80523e7049fb20172f917e92da27674ac48557527ad3',
        'registry.json': '8421e526aad0933a8fa6bc107fbdfb796c32a94de2a958d30ccc29005423efe7',
        'config.json': '7676627288599b5a400931ceacbc33d5d3db4be3e6ec1992d5dbddaa24c6d493',
    },
    'final_composition_adoption_v2': {
        'manifest.json': 'ef14eae5c4f4200a258fe4c913deef187685511171737c911156d72aa1cf5fc9',
        'scope.json': 'a42e037f44f161daab6502d9d971a760b60e3a0f9ed31a76c8ffb14788b36d4d',
        'review.json': '7349381dc32cd6dde4acb2029c87d9b6fb7a5a141541bb431f98ca218ad641c7',
        'grant.json': '0a09da2c444f6650bb235019b6344c8c6fa346e6dbbe41b79bf24365c737193c',
        'registry.json': '9957c0de895b8526e2368635be98debcc3c6e07a969d63ede2f57f1b49148233',
        'config.json': '93637db1d898e70351bd803c0b957c180ee8f9853935fd4dc1873313fe2a874b',
    },
}
_COMMON_PINS = MappingProxyType(_COMMON_PINS)
_PURPOSE_PINS = MappingProxyType({k: MappingProxyType(v) for k, v in _PURPOSE_PINS.items()})
_REASONS = frozenset({'PURPOSE_INVALID', 'PATH_INVALID', 'PIN_MISMATCH',
                      'INPUT_UNREADABLE', 'INPUT_INVALID', 'SNAPSHOT_UNSTABLE'})


@dataclass(frozen=True)
class Inspection:
    accepted: bool
    reason: str
    purpose: str | None = None
    activation: str = 'inactive'
    count: int = 0
    identities: tuple[tuple[str, str], ...] = ()
    can_activate: bool = False


class _Refused(Exception):
    pass


def _require(ok, reason):
    if not ok:
        raise _Refused(reason)


def _identity(path, *, directory):
    info = path.lstat()
    _require(not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400,
             'PATH_INVALID')
    appropriate = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    _require(appropriate and info.st_ino != 0, 'PATH_INVALID')
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_nlink)


def _decode(blob):
    def unique(pairs):
        record = {}
        for key, value in pairs:
            _require(key not in record, 'INPUT_INVALID')
            record[key] = value
        return record

    value = json.loads(blob.decode('ascii'), object_pairs_hook=unique,
                       parse_constant=lambda _: (_ for _ in ()).throw(_Refused('INPUT_INVALID')))
    _require(type(value) is dict, 'INPUT_INVALID')
    return value


class _Snapshot:
    def __init__(self):
        self.directories = {}
        self.files = {}

    def inventory(self, pins):
        for relative, names in (('', {name.split('/')[0] for name in pins}),
                                ('assets', {name.split('/')[1] for name in pins if name.startswith('assets/')})):
            directory = _ROOT / relative
            expected = _identity(directory, directory=True)
            # Compare names before looking up metadata for an unknown child.
            with os.scandir(directory) as entries:
                observed = [entry.name for entry in entries]
            _require(len(observed) == len(set(name.casefold() for name in observed))
                     and set(observed) == names, 'PATH_INVALID')
            _require(_identity(directory, directory=True) == expected, 'SNAPSHOT_UNSTABLE')
            _require(self.directories.setdefault(directory, expected) == expected, 'SNAPSHOT_UNSTABLE')

    def _capture(self, relative):
        # Only relative names from the independent literal maps reach pathname I/O.
        path = _ROOT / relative
        for directory in reversed(path.parents):
            info = _identity(directory, directory=True)
            if directory in _ROOT.parents:
                info = info[:3]
            _require(self.directories.setdefault(directory, info) == info, 'SNAPSHOT_UNSTABLE')
        before = _identity(path, directory=False)
        _require(before[3] <= 64 * 1024, 'INPUT_INVALID')
        with path.open('rb') as file:
            _require(_identity(path, directory=False) == before, 'SNAPSHOT_UNSTABLE')
            opened = os.fstat(file.fileno())
            descriptor = (opened.st_dev, opened.st_ino, opened.st_mode, opened.st_size,
                          opened.st_mtime_ns, opened.st_ctime_ns, opened.st_nlink)
            # Python 3.12 Windows path stat can expose creation time as ctime,
            # while fstat exposes change time. Compare each clock to itself.
            _require(descriptor[:5] + descriptor[6:] == before[:5] + before[6:], 'SNAPSHOT_UNSTABLE')
            blob = file.read(64 * 1024 + 1)
            after = os.fstat(file.fileno())
            _require((after.st_dev, after.st_ino, after.st_mode, after.st_size,
                      after.st_mtime_ns, after.st_ctime_ns, after.st_nlink) == descriptor, 'SNAPSHOT_UNSTABLE')
        _require(len(blob) == before[3] and _identity(path, directory=False) == before, 'SNAPSHOT_UNSTABLE')
        return blob, before

    def pin(self, relative, digest):
        blob, identity = self._capture(relative)
        if relative.endswith('.json'):
            # The pinned canonical bytes define the complete schema and exact
            # types, including fixed paths, distinct witnesses and both tuples.
            _decode(blob)
        _require(hashlib.sha256(blob).hexdigest() == digest, 'PIN_MISMATCH')
        _require(all(identity[:2] != other[:2] for _, other in self.files.values()), 'PATH_INVALID')
        self.files[relative] = blob, identity

    def finish(self):
        for relative, captured in self.files.items():
            _require(self._capture(relative) == captured, 'SNAPSHOT_UNSTABLE')
        for relative, (_, expected) in self.files.items():
            _require(_identity(_ROOT / relative, directory=False) == expected, 'SNAPSHOT_UNSTABLE')
        for directory, expected in self.directories.items():
            _require(_identity(directory, directory=True)[:len(expected)] == expected, 'SNAPSHOT_UNSTABLE')


def inspect_composition(purpose: str) -> Inspection:
    """Inspect a fixed synthetic fixture. Every result is inactive."""
    if type(purpose) is not str or purpose not in _PURPOSE_PINS:
        return Inspection(False, 'PURPOSE_INVALID')
    pins = {**_COMMON_PINS, **_PURPOSE_PINS[purpose]}
    snapshot = _Snapshot()
    try:
        snapshot.inventory(pins)
        for relative, digest in pins.items():
            snapshot.pin(relative, digest)
        snapshot.finish()
        snapshot.inventory(pins)
    except _Refused as exc:
        reason = exc.args[0]
        return Inspection(False, reason if reason in _REASONS else 'INPUT_INVALID')
    except OSError:
        return Inspection(False, 'INPUT_UNREADABLE')
    except (ValueError, RecursionError):
        return Inspection(False, 'INPUT_INVALID')
    reason = 'SYNTHETIC_QUALIFICATION_ONLY' if purpose == _CANDIDATE else 'SYNTHETIC_SCHEMA_ONLY'
    return Inspection(True, reason, purpose, count=len(pins), identities=tuple(sorted(pins.items())))
