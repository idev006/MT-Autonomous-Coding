"""WP-P07-03: evidence export (TD-015 rev 2 item 5 + R9; SEC-T16). Synthetic, offline; memory and SQLite stores.

Oracles: the export holds the run's manifests and only allowlisted topics of that run; a credential shape, a canary,
a local user path or an e-mail anywhere in it refuses the whole export (pattern name only); OPERATOR only; the CLI
refuses an out path inside the trusted root or the workspace root and writes the core's document unchanged.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.core.evidence_export import allowed, document_sha256, export_findings   # noqa: E402
from mtac.domain.untrusted import SecretGuard                                     # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                          # noqa: E402
from mtac.ports.messages import Caller, Query, ResultStatus, Role                 # noqa: E402
import test_core as tc                                                            # noqa: E402

OPERATOR = Caller('owner-cli', frozenset({Role.OPERATOR, Role.SCOPED_READER}), frozenset({'demo'}))
WINDOWS = os.name == 'nt'


class _Export:
    def setUp(self):
        self.r = self.make_rig()
        self.run_id = self.r.start().result['run_id']
        self.r.approve(self.run_id)
        self.r.verified(self.run_id)
        self.assertTrue(self.r.governor.decide_gate('demo', self.run_id, tc.SHA_A, tc.P1, self.r.ids())[0])

    def export(self, caller=OPERATOR, run_id=None):
        return self.r.core.query(Query('evidence.export', 1, self.r.ids(), self.r.ids(), caller, 'demo', {},
                                       run_id or self.run_id))

    def test_export_holds_manifests_and_allowlisted_events_only(self):
        res = self.export()
        self.assertEqual(res.status, ResultStatus.SUCCEEDED, res.error)
        doc = tc.thaw_json(res.result['document'])
        self.assertEqual(res.result['sha256'], document_sha256(doc))
        self.assertEqual(len(doc['manifests']), 1)
        topics = [e['topic'] for e in doc['events']]
        self.assertEqual(topics, ['run.started', 'candidate.created', 'test.completed', 'evidence.recorded',
                                  'gate.passed'])                     # approval.granted is not allowlisted
        self.assertTrue(all(allowed(t) for t in topics))
        self.assertEqual(doc['manifests'][0]['manifest_hash'],
                         [e for e in doc['events'] if e['topic'] == 'evidence.recorded'][0]['payload']['manifest_hash'])

    def test_only_an_operator_exports(self):
        reader = Caller('reader', frozenset({Role.SCOPED_READER}), frozenset({'demo'}))
        res = self.export(caller=reader)
        self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, 'auth.denied'))

    def test_a_local_path_in_an_allowlisted_event_refuses_the_export(self):
        payload = tc.completed(tc.SHA_A, 'FAILED', 'ver-9')
        payload['reason'] = 'see D:\\Users\\someone\\x.txt'       # stored (not a credential), never exported
        self.r.core.publish(tc.VERIFIER, 'test.completed', 'demo', self.run_id, payload, self.r.ids())
        res = self.export()
        self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, 'evidence.export_refused'))
        self.assertNotIn('someone', json.dumps(res.error.safe_message))


class MemoryExport(tc.RigFactory, _Export, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteExport(_Export, unittest.TestCase):
    def make_rig(self):
        d = Path(tempfile.mkdtemp(prefix='mtac export '))
        self.addCleanup(shutil.rmtree, d, True)
        store = SQLiteStore(d / 'e.sqlite3')
        self.addCleanup(store.close)
        return tc.Rig(store)


class Findings(unittest.TestCase):
    def test_each_kind(self):
        g = SecretGuard(('synthetic-marker-77',))
        self.assertEqual(export_findings({'a': 'clean', 'n': [1, 'ok']}, g), ())
        self.assertEqual(export_findings({'p': '/home/someone/x'}, g), ('local_path',))
        self.assertEqual(export_findings({'p': 'D:\\Users\\x\\y'}, g), ('local_path',))
        self.assertEqual(export_findings({'m': 'someone@example.org'}, g), ('email',))
        self.assertEqual(export_findings({'k': 'ghp_' + 'a' * 36}, g), ('github_token',))
        self.assertEqual(export_findings({'k': ['x synthetic-marker-77 y']}, g), ('canary',))
        self.assertEqual(export_findings({'E:\\Users\\k': 1}, g), ('local_path',))        # keys are scanned too

    def test_allowlist(self):
        for t in ('run.started', 'task.blocked', 'gate.failed', 'candidate.created', 'evidence.recorded',
                  'security.policy_violation', 'test.completed'):
            self.assertTrue(allowed(t), t)
        for t in ('approval.granted', 'intake.captured', 'research.document_imported', 'memory.put', 'audit.read'):
            self.assertFalse(allowed(t), t)


if __name__ == '__main__':
    unittest.main()


class CliExport(unittest.TestCase):
    """The shell side (R9): path check from the composition root, exact bytes, never overwrite, no folder on stdout."""

    def setUp(self):
        import io
        from types import SimpleNamespace
        from mtac import bootstrap
        from mtac.platform.paths import PathManager, Roots
        from mtac.shells import cli
        self.io, self.cli, self.bootstrap = io, cli, bootstrap
        self.base = Path(tempfile.mkdtemp(prefix='mtac export cli ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.base, True)
        trusted = self.base / 'trusted'
        roots = Roots(app_dir=Path(__file__).resolve().parents[2] / 'src' / 'mtac', config_dir=trusted / 'config',
                      data_dir=trusted / 'data', cache_dir=trusted / 'cache', logs_dir=trusted / 'logs',
                      temp_dir=trusted / 'tmp', workspace_root=self.base / 'ws', trusted_root=trusted)
        self.platform = SimpleNamespace(paths=PathManager(roots))
        self.platform.paths.ensure_directories()
        (self.base / 'ws').mkdir(exist_ok=True)
        (self.base / 'out').mkdir()
        self.r = tc.Rig()
        self.run_id = self.r.start().result['run_id']
        self.r.approve(self.run_id)
        self.r.verified(self.run_id)
        self.r.governor.decide_gate('demo', self.run_id, tc.SHA_A, tc.P1, self.r.ids())

    def check(self, p):
        return self.bootstrap.export_path_check(p, self.platform)

    def main(self, out_path, path_check='default'):
        out = self.io.StringIO()
        session = lambda: (self.r.core, OPERATOR, self.r.ids, lambda: None)            # noqa: E731
        code = self.cli.main(['evidence', 'export', '--project', 'demo', '--run', self.run_id, '--out',
                              str(out_path)], session, out, self.check if path_check == 'default' else path_check)
        return code, json.loads(out.getvalue())

    def test_path_rules(self):
        self.assertIsNone(self.check(self.base / 'out' / 'e.json'))
        for p, why in ((self.base / 'trusted' / 'data' / 'e.json', 'out_inside_mtac_root'),
                       (self.base / 'ws' / 'e.json', 'out_inside_mtac_root'),
                       (self.platform.paths.app_dir() / 'e.json', 'out_inside_mtac_root'),
                       (self.base / 'nope' / 'e.json', 'out_parent_missing')):
            self.assertEqual(self.check(p), why, p.name)
        (self.base / 'out' / 'x.json').write_text('{}', encoding='utf-8')
        self.assertEqual(self.check(self.base / 'out' / 'x.json'), 'out_exists')

    def test_export_writes_the_exact_digest_bytes_and_names_only_the_file(self):
        target = self.base / 'out' / 'evidence.json'
        code, obj = self.main(target)
        self.assertEqual((code, obj['status'], obj['file'], obj['manifests']), (0, 'SUCCEEDED', 'evidence.json', 1))
        data = target.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), obj['sha256'])
        self.assertNotIn(str(self.base), json.dumps(obj))
        code, obj = self.main(target)                                                 # never overwrite
        self.assertEqual((code, obj['error']['code']), (3, 'cli.out_exists'))
        self.assertEqual(target.read_bytes(), data)

    def test_refusals(self):
        code, obj = self.main(self.base / 'trusted' / 'data' / 'e.json')
        self.assertEqual((code, obj['error']['code']), (3, 'cli.out_inside_mtac_root'))
        code, obj = self.main(self.base / 'out' / 'e.json', path_check=None)
        self.assertEqual(obj['error']['code'], 'cli.export_unavailable')
        self.assertFalse((self.base / 'out' / 'e.json').exists())
