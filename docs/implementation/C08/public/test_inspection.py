"""Generated fixture records and tests for the portable inspector."""
from dataclasses import asdict
import hashlib
import json
import os
import sys
import threading
import unittest


CANDIDATE = 'candidate_composition_qualification_v2'
FINAL = 'final_composition_adoption_v2'
ASSETS = {
    'assets/query.sql': b'SELECT 1;\n',
    'assets/coverage.txt': b'fixture coverage\n',
    'assets/dw.json': b'{"rows":0}\n',
    'assets/kb.json': b'{"entries":0}\n',
    'assets/index.json': b'{"reviews":0}\n',
}
ACTORS = {'executor': ['fixture-author', 'synthetic-author', 'max'],
          'reviewer': ['fixture-reviewer', 'synthetic-reviewer', 'max']}
INDEPENDENT = {'issuer': 'fixture-local-observer', 'namespace': 'synthetic-c08-public'}
LINEAGE = 'portable-fixture-v1'


def raw(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def version_tuple(assets):
    return {
        'namespace': INDEPENDENT['namespace'],
        'dw': {'database': 'fixture-warehouse', 'version': 'dw-1', 'manifest_path': 'assets/dw.json',
               'manifest_sha256': assets['assets/dw.json']},
        'kb': {'version': 'kb-2', 'sequence': 2, 'dataset': 'fixture-kb', 'manifest_path': 'assets/kb.json',
               'manifest_sha256': assets['assets/kb.json']},
        'index': {'version': 'reviews-3', 'corpus': 'corpus-1', 'dataset': 'fixture-index',
                  'manifest_path': 'assets/index.json', 'manifest_sha256': assets['assets/index.json']},
    }


def documents(purpose, *, source_assets=None, mutate=None):
    assets = {name: digest(content) for name, content in (ASSETS if source_assets is None else source_assets).items()}
    versions = version_tuple(assets)
    common = {'synthetic': True, 'stage': 'c08-public-fixture', 'purpose': purpose, 'sources': assets,
              'versions': versions, 'actors': ACTORS, 'issuer': INDEPENDENT['issuer'], 'lineage': LINEAGE}
    output = dict(ASSETS if source_assets is None else source_assets)

    def record(name, value):
        if mutate:
            mutate(name, value)
        path = f'{name}.json'
        blob = raw(value)
        output[path] = blob
        return {'path': path, 'sha256': digest(blob)}

    record('issuer', {'schema': 'issuer@1', 'synthetic': True, **INDEPENDENT})
    record('identities', {'schema': 'identities@1', 'synthetic': True, 'actors': ACTORS})
    record('versions', {'schema': 'versions@1', 'synthetic': True, 'versions': versions})
    manifest = record('manifest', {'schema': 'manifest@1', **common})
    scope = record('scope', {'schema': 'scope@1', **common, 'manifest': manifest})
    review = record('review', {'schema': 'review@1', **common, 'manifest': manifest, 'scope': scope, 'verdict': 'pass'})
    grant = record('grant', {'schema': 'grant@1', **common, 'manifest': manifest, 'scope': scope, 'review': review,
                             'activation': 'inactive', 'allow_final': False, 'final_schema_only': purpose == FINAL})
    record('registry', {'schema': 'registry@1', **common, 'entries': [{'grant': grant, 'scope': scope,
                    'review': review, 'manifest': manifest, 'purpose': purpose, 'verdict': 'pass'}]})
    record('config', {'schema': 'config@1', **common, 'activation': 'inactive', 'manifest': manifest, 'grant': grant})
    return output


class PublicFixtureTests(unittest.TestCase):
    def fixture(self, purpose=CANDIDATE, *, assets=None, mutate=None):
        module, root = _load_fixture()
        for name, blob in documents(purpose, source_assets=assets, mutate=mutate).items():
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(blob)
        return module, root

    def inspect(self, module, purpose=CANDIDATE):
        _audit['inspection_thread'] = threading.get_ident()
        try:
            return module.inspect_composition(purpose)
        finally:
            _audit['inspection_thread'] = None

    def refuse(self, module, code, purpose=CANDIDATE):
        result = self.inspect(module, purpose)
        self.assertEqual(asdict(result), {'accepted': False, 'reason': code, 'purpose': None,
            'activation': 'inactive', 'count': 0, 'identities': (), 'can_activate': False})
        return result

    def test_both_synthetic_purposes_are_inactive(self):
        for purpose in (CANDIDATE, FINAL):
            with self.subTest(purpose=purpose):
                module, root = self.fixture(purpose)
                before = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}
                result = self.inspect(module, purpose)
                self.assertTrue(result.accepted)
                self.assertEqual(result.reason, 'SYNTHETIC_SCHEMA_ONLY' if purpose == FINAL else 'SYNTHETIC_QUALIFICATION_ONLY')
                self.assertEqual(result.activation, 'inactive')
                self.assertFalse(result.can_activate)
                self.assertEqual(result.purpose, purpose)
                self.assertEqual(result.count, len(before))
                self.assertEqual(dict(result.identities), {name: digest(blob) for name, blob in before.items()})
                for name, blob in before.items():
                    self.assertEqual((root / name).read_bytes(), blob)

    def test_refuse_candidate_as_final_and_unrecognized_scope(self):
        module, _ = self.fixture()
        self.refuse(module, 'PIN_MISMATCH', FINAL)
        self.refuse(module, 'PURPOSE_INVALID', 'plain_canary_profile')
        self.refuse(module, 'PURPOSE_INVALID', True)

    def test_fully_rebound_wrong_source_bytes_and_reduced_sources(self):
        for assets in ({**ASSETS, 'assets/query.sql': b'SELECT 2;\n'},
                       {k: v for k, v in ASSETS.items() if k != 'assets/coverage.txt'}):
            module, _ = self.fixture(assets=assets)
            self.refuse(module, 'PIN_MISMATCH' if 'assets/coverage.txt' in assets else 'PATH_INVALID')

    def test_wrong_scope_and_stale_or_missing_review(self):
        for name, field, value in (('scope', 'purpose', FINAL), ('review', 'verdict', 'stale')):
            def mutate(which, record):
                if name == which:
                    record[field] = value
            module, _ = self.fixture(mutate=mutate)
            self.refuse(module, 'PIN_MISMATCH')
        module, root = self.fixture()
        (root / 'review.json').unlink()
        self.refuse(module, 'PATH_INVALID')

    def test_wrong_actor_witness_issuer_versions_and_dataset(self):
        changes = (
            ('identities', 'actors', {'executor': ACTORS['executor'], 'reviewer': ACTORS['executor']}),
            ('issuer', 'issuer', 'fixture-self-issuer'),
            ('versions', 'versions', {'namespace': 'another-fixture'}),
            ('manifest', 'versions', {'kb': {'sequence': True, 'dataset': 'other'}}),
        )
        for name, field, value in changes:
            with self.subTest(name=name):
                def mutate(which, record):
                    if name == which:
                        record[field] = value
                module, _ = self.fixture(mutate=mutate)
                self.refuse(module, 'PIN_MISMATCH')

    def test_canonical_refs_and_exact_types(self):
        for name, field, value in (('manifest', 'synthetic', 1), ('scope', 'manifest', {'path': '../unknown.json'}),
                                   ('grant', 'allow_final', 0), ('config', 'activation', 'active'),
                                   ('registry', 'entries', [])):
            with self.subTest(name=name):
                def mutate(which, record):
                    if name == which:
                        record[field] = value
                module, _ = self.fixture(mutate=mutate)
                self.refuse(module, 'PIN_MISMATCH')

    def test_duplicate_record_keys_and_drift_have_bounded_output(self):
        module, root = self.fixture()
        path = root / 'manifest.json'
        path.write_bytes(path.read_bytes()[:-2] + b',"synthetic":true}\n')
        self.refuse(module, 'INPUT_INVALID')
        module, root = self.fixture()
        path = root / 'assets/kb.json'
        path.write_bytes(b'{"benign-drift-canary":true}\n')
        observed = self.refuse(module, 'PIN_MISMATCH')
        self.assertNotIn(digest(path.read_bytes()), repr(observed))

    def test_links_and_duplicate_physical_assets(self):
        module, root = self.fixture()
        os.link(root / 'assets/query.sql', root / 'alias.sql')
        self.refuse(module, 'PATH_INVALID')

    def test_unknown_asset_and_private_filename_are_not_read(self):
        for relative in ('assets/extra.json', '.env', 'config-override.json'):
            module, root = self.fixture()
            (root / relative).write_bytes(b'synthetic excluded file\n')
            self.refuse(module, 'PATH_INVALID')

    def test_empty_malformed_nonfinite_and_nonobject_json_refuse(self):
        for raw_value in (b'', b'{', b'[]', b'{"x":NaN}', b'\xff'):
            module, root = self.fixture()
            (root / 'scope.json').write_bytes(raw_value)
            self.refuse(module, 'INPUT_INVALID')

    def test_refusal_does_not_poison_later_restored_inspection(self):
        module, root = self.fixture()
        path = root / 'assets/query.sql'
        original = path.read_bytes()
        path.write_bytes(b'SELECT 2;\n')
        self.refuse(module, 'PIN_MISMATCH')
        path.write_bytes(original)
        self.assertTrue(self.inspect(module).accepted)

    def test_no_root_witness_or_registry_override_api(self):
        module, root = self.fixture()
        for keyword in ('root', 'registry', 'trust', 'expectations'):
            with self.assertRaises(TypeError):
                module.inspect_composition(CANDIDATE, **{keyword: root})

    def test_directory_reparse_component_refuses(self):
        module, root = self.fixture()
        archive = root.parent / 'archive_assets'
        (root / 'assets').rename(archive)
        (root / 'assets').symlink_to(archive, target_is_directory=True)
        self.refuse(module, 'PATH_INVALID')

    def test_change_during_recheck_drops_all_observed_identities(self):
        module, root = self.fixture()
        first = root / 'assets/query.sql'
        last = str(root / 'config.json')
        ready, changed = threading.Event(), threading.Event()
        pending = 2

        def hook(event, args):
            nonlocal pending
            if pending and event == 'open' and str(args[0]) == last:
                pending -= 1
                if pending == 0:
                    ready.set()
                    if not changed.wait(5):
                        raise RuntimeError('fixture writer did not finish')

        def writer():
            if ready.wait(5):
                first.write_bytes(b'SELECT 2;\n-- synthetic change\n')
                changed.set()

        sys.addaudithook(hook)
        worker = threading.Thread(target=writer)
        worker.start()
        try:
            self.refuse(module, 'SNAPSHOT_UNSTABLE')
        finally:
            pending = 0
            worker.join(6)
        self.assertTrue(changed.is_set())
        self.assertFalse(worker.is_alive())


def suite(load_fixture, audit):
    # Trusted replay allocates each fixed fixture root and compiles the sealed module.
    global _load_fixture, _audit
    _load_fixture, _audit = load_fixture, audit
    return unittest.defaultTestLoader.loadTestsFromTestCase(PublicFixtureTests)
