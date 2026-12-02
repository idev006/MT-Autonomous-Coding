"""WP-P04-00 (G03 constraints C-1 and C-5): product trusted roots separated from workspaces, the fail-closed sandbox
isolation preflight before every provider spawn, and interpreter caches kept out of candidates.

No test changes an ACL or runs Codex: the ACL read and the `codex sandbox` probe are injected doubles here (the real
ones are covered by test_sandbox_probe and by the owner-run `tools/dev.py preflight`)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

WINDOWS = os.name == 'nt'
GIT = shutil.which('git')

if WINDOWS:
    import provider_fakes as pf                                                           # noqa: E402
    from mtac.infrastructure.isolation_preflight import SandboxIsolationPreflight       # noqa: E402
    from mtac.infrastructure.sandbox_probe import ProbeResult                           # noqa: E402
    from mtac.platform import winfolders                                                # noqa: E402
    from mtac.platform.paths import PathError, PathManager, Roots, child_environment, default_roots   # noqa: E402
    from mtac.ports.messages import ContractError                                       # noqa: E402
    from mtac.providers import codex_cli as cx                                          # noqa: E402
    from test_gateway import request                                                    # noqa: E402


def trusted_roots(base, **over):
    t = base / 'trusted'
    kw = dict(app_dir=ROOT / 'src' / 'mtac', config_dir=t / 'config', data_dir=t / 'data', cache_dir=t / 'cache',
              logs_dir=t / 'logs', temp_dir=t / 'tmp', workspace_root=base / 'workspaces',
              codex_home=base / 'codex-home', trusted_root=t)
    kw.update(over)
    return Roots(**kw)


def reason(test, fn, *a, **kw):
    with test.assertRaises((PathError, ContractError)) as cm:
        fn(*a, **kw)
    return cm.exception.reason


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class DefaultLayoutTests(unittest.TestCase):                                      # C-1, PATH-06
    def test_default_trusted_roots_are_under_the_profile_not_local_app_data(self):
        r = default_roots()
        profile = winfolders.known_folder(winfolders.FOLDERID_Profile)
        self.assertEqual(os.path.normcase(str(profile)), os.path.normcase(os.environ['USERPROFILE']))
        self.assertEqual(r.trusted_root, profile / '.mtac' / 'trusted')
        for name in ('config_dir', 'data_dir', 'cache_dir', 'logs_dir', 'temp_dir'):
            self.assertEqual(getattr(r, name).parent, r.trusted_root, name)
        self.assertEqual(r.workspace_root, profile / '.mtac' / 'workspaces')
        self.assertEqual(r.codex_home, profile / '.mtac' / 'codex-home')
        local = os.path.normcase(str(winfolders.known_folder()))
        for p in (r.trusted_root, r.workspace_root):                 # MSIX shells virtualize LocalAppData writes
            self.assertFalse(os.path.normcase(str(p)).startswith(local), p)

    def test_default_roots_are_constructible_and_cwd_independent(self):
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(os.environ['SystemRoot'])
        pm = PathManager(default_roots())
        self.assertEqual(pm.trusted_root(), default_roots().trusted_root)


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SeparationTests(unittest.TestCase):                                         # §4.2 trusted vs workspaces
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix='mtac wp00 ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.base, True)

    def test_a_workspace_inside_the_trusted_root_is_refused(self):
        r = trusted_roots(self.base, workspace_root=self.base / 'trusted' / 'ws')
        self.assertEqual(reason(self, PathManager, r), 'trusted_and_workspace_overlap')

    def test_trusted_state_inside_the_workspace_root_is_refused(self):
        r = trusted_roots(self.base, workspace_root=self.base)
        self.assertEqual(reason(self, PathManager, r), 'trusted_and_workspace_overlap')
        plain = Roots(app_dir=ROOT, config_dir=self.base / 'ws' / 'c', data_dir=self.base / 'd',
                      cache_dir=self.base / 'k', logs_dir=self.base / 'l', temp_dir=self.base / 't',
                      workspace_root=self.base / 'ws')               # no trusted_root: still never nested
        self.assertEqual(reason(self, PathManager, plain), 'trusted_and_workspace_overlap')

    def test_every_trusted_dir_must_be_inside_the_trusted_root(self):
        r = trusted_roots(self.base, logs_dir=self.base / 'elsewhere' / 'logs')
        self.assertEqual(reason(self, PathManager, r), 'trusted_dir_outside_trusted_root')

    def test_codex_home_never_inside_the_trusted_root(self):
        r = trusted_roots(self.base, codex_home=self.base / 'trusted' / 'codex-home')
        self.assertEqual(reason(self, PathManager, r), 'codex_home_and_trusted_overlap')

    def test_sibling_layout_is_accepted(self):
        pm = PathManager(trusted_roots(self.base))
        self.assertEqual(pm.trusted_root(), self.base / 'trusted')
        self.assertEqual(pm.workspace_root(), self.base / 'workspaces')

    def test_a_configured_workspace_root_inside_trusted_is_refused_at_bootstrap(self):
        from mtac import bootstrap
        r = trusted_roots(self.base)
        r.config_dir.mkdir(parents=True)
        (r.config_dir / 'settings.toml').write_text(
            "schema_version = 1\n[paths]\nworkspace_root = '%s'\n" % (self.base / 'trusted' / 'ws'),
            encoding='utf-8')
        try:
            bootstrap.build_platform(r)
        except PathError as exc:
            self.assertEqual(exc.reason, 'trusted_and_workspace_overlap')
        except Exception as exc:                                          # noqa: BLE001
            self.fail('unexpected %r' % exc)
        else:
            self.fail('workspace inside the trusted root was accepted')


class FakeProbe:
    def __init__(self, verdict='ISOLATED', boom=None):
        self.verdict, self.boom, self.calls = verdict, boom, []

    def __call__(self, exe, codex_home, workspace, control, target):
        self.calls.append(dict(exe=exe, codex_home=codex_home, workspace=Path(workspace), control=Path(control),
                               target=Path(target), control_exists=Path(control).is_file(),
                               target_exists=Path(target).is_file(),
                               target_text=Path(target).read_text(encoding='ascii')))
        if self.boom:
            raise self.boom
        return ProbeResult(self.verdict, 'READ', 'DENIED UnauthorizedAccessException', 0)


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class PreflightTests(unittest.TestCase):                                          # C-1, C-2 (fail closed)
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix='mtac preflight ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.base, True)
        self.paths = PathManager(trusted_roots(self.base))
        self.paths.ensure_directories()
        self.acl = []

    def preflight(self, probe=None, denied=True):
        def acl(path):
            self.acl.append(Path(path))
            if isinstance(denied, Exception):
                raise denied
            return denied
        self.probe = probe or FakeProbe()
        return SandboxIsolationPreflight(self.paths, 'codex.exe', acl_check=acl, probe=self.probe,
                                         new_token=lambda: 'tok0123456789abc')

    def test_isolated_only_with_the_ace_and_an_isolated_probe(self):
        r = self.preflight().check()
        self.assertEqual((r.ok, r.problems), (True, ()))
        self.assertEqual(self.acl, [self.base / 'trusted'])
        call = self.probe.calls[0]
        self.assertTrue(call['control_exists'] and call['target_exists'])
        self.assertEqual(call['target_text'], 'tok0123456789abc')          # a random token, nothing trusted
        self.assertTrue(str(call['target']).startswith(str(self.base / 'trusted')))
        self.assertTrue(str(call['workspace']).startswith(str(self.base / 'workspaces')))
        self.assertEqual(call['codex_home'], self.base / 'codex-home')
        self.assertFalse(call['target'].exists())                          # both probe files are removed
        self.assertFalse(call['workspace'].exists())

    def test_no_trusted_root_configured(self):
        self.paths = PathManager(Roots(app_dir=ROOT, config_dir=self.base / 'c', data_dir=self.base / 'd',
                                       cache_dir=self.base / 'k', logs_dir=self.base / 'l',
                                       temp_dir=self.base / 't', workspace_root=self.base / 'w',
                                       codex_home=self.base / 'h'))
        r = self.preflight().check()
        self.assertEqual(r.problems, ('trusted_root_not_configured',))
        self.assertEqual(self.probe.calls, [])

    def test_missing_trusted_root(self):
        shutil.rmtree(self.base / 'trusted')
        p = self.preflight()
        self.assertEqual(p.check().problems, ('trusted_root_missing',))
        self.assertEqual(self.probe.calls, [])

    def test_no_ace_means_no_probe_and_a_refusal(self):
        p = self.preflight(denied=False)
        self.assertEqual(p.check().problems, ('trusted_root_not_read_denied',))
        self.assertEqual(self.probe.calls, [])
        self.assertEqual(reason(self, p.require), 'isolation_preflight.trusted_root_not_read_denied')

    def test_an_acl_read_that_fails_is_not_a_deny(self):
        self.assertEqual(self.preflight(denied=OSError('icacls')).check().problems,
                         ('trusted_root_not_read_denied',))

    def test_every_probe_verdict_but_isolated_is_refused(self):
        for verdict in ('READABLE', 'INCONCLUSIVE'):
            p = self.preflight(FakeProbe(verdict))
            r = p.check()
            self.assertFalse(r.ok)
            self.assertEqual(r.problems, ('sandbox_probe_' + verdict.lower(),))
            self.assertEqual(reason(self, p.require), 'isolation_preflight.sandbox_probe_' + verdict.lower())

    def test_a_probe_that_raises_fails_closed_and_cleans_up(self):
        p = self.preflight(FakeProbe(boom=RuntimeError('x')))
        r = p.check()
        self.assertEqual(r.problems, ('probe_setup_failed:RuntimeError',))
        self.assertEqual(reason(self, p.require), 'isolation_preflight.probe_setup_failed')
        call = self.probe.calls[0]
        self.assertFalse(call['target'].exists())
        self.assertFalse(call['workspace'].exists())

    def test_require_returns_the_result_when_isolated(self):
        self.assertTrue(self.preflight().require().ok)


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class ProviderPreflightTests(unittest.TestCase):                                  # the gate sits before the spawn
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix='mtac provider pf ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.base, True)
        self.paths = PathManager(trusted_roots(self.base))
        self.ws = self.base / 'workspaces' / 'demo'
        self.ws.mkdir(parents=True)

    def provider(self, preflight):
        runner = pf.FakeRunner(pf.COMPLETED)
        return cx.CodexCliProvider(runner, self.paths, 'codex-cli 0.147.0', default_home=self.base / '.codex',
                                   poll_s=0.01, preflight=preflight), runner

    def test_a_failing_preflight_spawns_nothing(self):
        def refuse():
            raise ContractError('isolation_preflight.trusted_root_not_read_denied', 'sandbox')
        p, runner = self.provider(refuse)
        self.assertEqual(reason(self, p.start, request(), self.ws), 'isolation_preflight.trusted_root_not_read_denied')
        self.assertEqual(runner.launches, [])

    def test_the_preflight_runs_before_every_start(self):
        calls = []
        p, runner = self.provider(lambda: calls.append(len(runner.launches)))
        for _ in range(2):
            s = p.start(request(), self.ws)
            self.assertTrue(p.wait(s, 10))
        self.assertEqual(calls, [0, 1])                                    # each time before that spawn
        self.assertEqual(len(runner.launches), 2)

    def test_the_composition_root_always_gives_the_installed_cli_a_preflight(self):
        from mtac import bootstrap
        from mtac.platform.config import ConfigManager
        platform = bootstrap.Platform(self.paths, ConfigManager(self.paths), None)
        core = SimpleNamespace(facade=None, projects=frozenset())
        with mock.patch.object(bootstrap, 'native_tool', lambda name: Path('C:/codex/codex.exe')), \
                mock.patch.object(bootstrap, 'find_tool', lambda name: None), \
                mock.patch.object(bootstrap, 'probe_version', lambda *a, **k: 'codex-cli 0.147.0'):
            ex = bootstrap.build_execution(platform, core)
        provider = ex.gateway._providers['codex-cli']
        bound = provider._preflight
        self.assertIsInstance(bound.__self__, SandboxIsolationPreflight)
        self.assertEqual(bound.__name__, 'require')
        self.assertEqual(bound.__self__._exe, str(Path('C:/codex/codex.exe')))


@unittest.skipUnless(WINDOWS and GIT, 'needs Windows and git')
class CaptureHygieneTests(unittest.TestCase):                                     # C-5
    WHEN = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)

    def setUp(self):
        from mtac.infrastructure.git_candidates import GitCandidates
        from mtac.infrastructure.tree_hasher import FsTreeHasher
        base = Path(tempfile.mkdtemp(prefix='mtac hygiene ทดสอบ '))
        self.addCleanup(shutil.rmtree, base, True)
        self.paths = PathManager(trusted_roots(base))
        self.paths.ensure_directories()
        src = base / 'source'
        (src / 'src').mkdir(parents=True)
        (src / 'src' / 'booking.py').write_text('def book(room):\n    return room\n', encoding='utf-8')
        env = child_environment({'GIT_CONFIG_NOSYSTEM': '1', 'GIT_AUTHOR_NAME': 'owner', 'GIT_AUTHOR_EMAIL': 'o@x',
                                 'GIT_COMMITTER_NAME': 'owner', 'GIT_COMMITTER_EMAIL': 'o@x'})
        for args in (['init', '-q'], ['add', '-A'], ['-c', 'commit.gpgsign=false', 'commit', '-qm', 'base']):
            subprocess.run([GIT, '-C', str(src)] + args, check=True, env=env, capture_output=True)
        self.base_sha = subprocess.run([GIT, '-C', str(src), 'rev-parse', 'HEAD'], check=True, env=env,
                                       capture_output=True, text=True).stdout.strip()
        self.git = GitCandidates(self.paths, GIT, FsTreeHasher(self.paths))
        self.git.import_source('demo', src)

    def files_in(self, commit):
        bare = self.paths.data_dir() / 'repos' / 'demo.git'
        out = subprocess.run([GIT, '--git-dir', str(bare), 'ls-tree', '-r', '--name-only', commit],
                             capture_output=True, text=True, check=True).stdout
        return set(out.split())

    def message_of(self, commit):
        bare = self.paths.data_dir() / 'repos' / 'demo.git'
        return subprocess.run([GIT, '--git-dir', str(bare), 'log', '-1', '--format=%s', commit],
                              capture_output=True, text=True, check=True).stdout.strip()

    def test_interpreter_caches_are_left_out_and_recorded(self):
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        (ws.path / 'src' / 'booking.py').write_text('def book(room):\n    assert room\n    return room\n',
                                                   encoding='utf-8')
        for rel in ('src/__pycache__/booking.cpython-310.pyc', '__pycache__/x.cpython-313.pyc', 'stray.pyc',
                    'deep/a/__pycache__/nested/y.txt', 'opt.PYO'):
            (ws.path / rel).parent.mkdir(parents=True, exist_ok=True)
            (ws.path / rel).write_bytes(b'\x00cache')
        c = self.git.capture(ws, 'run-1', self.WHEN)
        self.assertEqual(self.files_in(c.commit), {'src/booking.py'})
        self.assertEqual(c.changes, (('M', 'src/booking.py'),))
        self.assertEqual(c.excluded, ('__pycache__/x.cpython-313.pyc', 'deep/a/__pycache__/nested/y.txt',
                                      'opt.PYO', 'src/__pycache__/booking.cpython-310.pyc', 'stray.pyc'))
        self.assertTrue(self.message_of(c.commit).endswith('excluded-caches=5'))
        self.assertTrue(self.git.verify(c))

    def test_source_named_like_a_cache_folder_is_kept(self):
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        (ws.path / 'docs').mkdir()
        (ws.path / 'docs' / '__pycache__.md').write_text('notes\n', encoding='utf-8')
        (ws.path / 'pyc_notes.py').write_text('X = 1\n', encoding='utf-8')
        c = self.git.capture(ws, 'run-1', self.WHEN)
        self.assertEqual(self.files_in(c.commit), {'src/booking.py', 'docs/__pycache__.md', 'pyc_notes.py'})
        self.assertEqual(c.excluded, ())
        self.assertTrue(self.message_of(c.commit).endswith('excluded-caches=0'))

    def test_a_cache_only_change_is_an_empty_candidate(self):
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        (ws.path / 'src' / '__pycache__').mkdir()
        (ws.path / 'src' / '__pycache__' / 'booking.cpython-313.pyc').write_bytes(b'\x00')
        self.assertEqual(reason(self, self.git.capture, ws, 'run-1', self.WHEN), 'candidate.empty')

    def test_a_cache_that_slipped_past_the_exclusion_rejects_the_candidate(self):
        import mtac.infrastructure.git_candidates as gc
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        (ws.path / 'stray.pyc').write_bytes(b'\x00')
        with mock.patch.object(gc, 'CACHE_EXCLUDES', ()):
            self.assertEqual(reason(self, self.git.capture, ws, 'run-1', self.WHEN), 'candidate.cache_captured')


class CachePatternTests(unittest.TestCase):                                       # pure
    def test_patterns(self):
        from mtac.infrastructure.git_candidates import is_interpreter_cache
        for rel in ('__pycache__/a.pyc', 'a/__pycache__/b.txt', 'x.pyc', 'X.PYC', 'y.pyo'):
            self.assertTrue(is_interpreter_cache(rel), rel)
        for rel in ('__pycache__', 'a/__pycache__.md', 'pyc.py', 'a.pycx', 'src/booking.py'):
            self.assertFalse(is_interpreter_cache(rel), rel)


if __name__ == '__main__':
    unittest.main()
