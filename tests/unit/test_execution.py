"""WP-P03-08 execution boundary (MAC-007 EXEC-01) and Git candidates (MAC-016 GIT-01). Real processes and a real
Git repository in temporary folders; no provider is called."""
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'src'))

WINDOWS = os.name == 'nt'
GIT = shutil.which('git')
if WINDOWS:
    from mtac.infrastructure.git_candidates import GitCandidates
    from mtac.infrastructure.job_runner import JobObjectRunner
    from mtac.infrastructure.tree_hasher import FsTreeHasher
    from mtac.platform.paths import PathManager, Roots, child_environment
    from mtac.ports.messages import ContractError

PY = sys.executable
STILL_ACTIVE = 259


def alive(pid):
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.OpenProcess.restype = ctypes.c_void_p
    h = k32.OpenProcess(0x1000, False, pid)                 # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code))
        return code.value == STILL_ACTIVE
    finally:
        k32.CloseHandle(ctypes.c_void_p(h))


def drain(handle, timeout=20):
    out, end = [], time.monotonic() + timeout
    while time.monotonic() < end:
        item = handle.read(0.2)
        if item is None:
            continue
        if item[0] == 'eof':
            return out
        out.append(item)
    raise AssertionError('no eof within %ss' % timeout)


TREE = textwrap.dedent('''
    import subprocess, sys, time
    kid = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])
    print('grandchild', kid.pid, flush=True)
    time.sleep(120)
''')
BREAKAWAY = textwrap.dedent('''
    import subprocess, sys, time
    try:
        kid = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'],
                               creationflags=0x01000000)                   # CREATE_BREAKAWAY_FROM_JOB
        print('created', kid.pid, flush=True)
    except OSError as exc:
        print('denied', exc.winerror, flush=True)
    time.sleep(120)
''')


def in_job(pid, job):
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.OpenProcess.restype = ctypes.c_void_p
    h = k32.OpenProcess(0x1000, False, pid)
    result = ctypes.c_int()
    try:
        k32.IsProcessInJob(ctypes.c_void_p(h), ctypes.c_void_p(job), ctypes.byref(result))
    finally:
        k32.CloseHandle(ctypes.c_void_p(h))
    return bool(result.value)


@unittest.skipUnless(WINDOWS, 'Windows Job Objects (ADR-026)')
class RunnerTests(unittest.TestCase):                                        # EXEC-01
    def setUp(self):
        self.runner = JobObjectRunner()
        self.cwd = Path(tempfile.mkdtemp(prefix='mtac runner ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.cwd, True)
        self.env = child_environment()

    def start(self, code, *args, env=None):
        h = self.runner.start([PY, '-I', '-X', 'utf8', '-c', code, *args], env or self.env, self.cwd)
        self.addCleanup(h.close)
        return h

    def test_streams_exit_code_and_unicode(self):
        h = self.start('import sys; print("ทดสอบ out"); print("err line", file=sys.stderr); sys.exit(3)')
        lines = drain(h)
        self.assertIn(('stdout', 'ทดสอบ out'), lines)
        self.assertIn(('stderr', 'err line'), lines)
        self.assertEqual(h.wait(10), 3)

    def test_environment_is_exactly_what_was_given(self):
        with mock.patch.dict(os.environ, {'MTAC_SYNTHETIC_SECRET': 'sk-synthetic'}):
            h = self.start('import os; print(sorted(k.upper() for k in os.environ))', env=child_environment())
        printed = drain(h)[0][1]
        self.assertNotIn('MTAC_SYNTHETIC_SECRET', printed)
        self.assertIn('SYSTEMROOT', printed)
        with self.assertRaises(ValueError):
            self.runner.start([PY, '-c', 'pass'], None, self.cwd)           # inheritance is not an option

    def test_terminate_kills_the_whole_tree(self):
        h = self.start(TREE)
        first = h.read(20)
        self.assertEqual(first[0], 'stdout')
        grandchild = int(first[1].split()[1])
        self.assertTrue(alive(grandchild))
        self.assertTrue(h.terminate())
        self.assertEqual(h.active(), 0)
        self.assertFalse(alive(grandchild))
        self.assertFalse(alive(h.pid))

    def test_closing_the_job_kills_leftovers(self):
        h = self.start(TREE)
        grandchild = int(h.read(20)[1].split()[1])
        t0 = time.monotonic()
        h.close()                                                           # KILL_ON_JOB_CLOSE
        self.assertLess(time.monotonic() - t0, 5.0, 'close must kill the tree, not wait for it to exit')
        end = time.monotonic() + 10
        while (alive(grandchild) or alive(h.pid)) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertFalse(alive(grandchild))
        self.assertFalse(alive(h.pid))

    def test_terminate_reports_failure_when_the_job_does_not_empty(self):
        h = self.start('import time; time.sleep(30)')
        real_active = h.active
        h.active = lambda: 3                                                # the OS keeps reporting survivors
        t0 = time.monotonic()
        self.assertFalse(h.terminate(deadline_s=0.3))                       # confirmation, not assumption
        self.assertLess(time.monotonic() - t0, 3.0)
        h.active = real_active
        self.assertTrue(h.terminate())

    def test_children_cannot_break_away_from_the_job(self):
        """Security property (as in P01 T07): no descendant leaves OUR job. With the base interpreter the request
        is denied (winerror 5). Under the .venv launcher, breakaway leaves only the launcher's own nested job:
        CreateProcess succeeds, yet the child is still in our job and dies with it."""
        h = self.start(BREAKAWAY)
        status = h.read(20)[1].split()
        if status[0] == 'denied':
            self.assertEqual(status[1], '5')
            return
        self.assertEqual(status[0], 'created')
        kid = int(status[1])
        try:
            self.assertTrue(in_job(kid, h._job), 'child escaped the supervisor job')
            self.assertTrue(h.terminate())
            self.assertFalse(alive(kid), 'child survived terminate')
        finally:
            if alive(kid):
                subprocess.run(['taskkill', '/F', '/PID', str(kid)], capture_output=True)

    def test_no_shell_interpretation(self):
        h = self.start('import sys; print(sys.argv[1])', 'a & echo pwned > owned.txt')
        self.assertEqual(drain(h), [('stdout', 'a & echo pwned > owned.txt')])
        self.assertFalse((self.cwd / 'owned.txt').exists())

    def test_shell_launchers_are_refused(self):                     # WP-P03-10 L5-1: .cmd/.bat run via cmd.exe
        shim = self.cwd / 'tool.cmd'
        shim.write_text('@echo off\r\necho %*\r\n', encoding='ascii')
        for name in ('tool.cmd', 'TOOL.CMD', 'tool.bat'):
            with self.subTest(name), self.assertRaises(ValueError) as cm:
                JobObjectRunner().start([str(self.cwd / name), 'x'], {}, self.cwd)
            self.assertIn('shell launcher refused', str(cm.exception))

    def test_native_tool_resolves_the_npm_codex_shim_or_fails_closed(self):
        from mtac.platform import paths as pm
        npm = self.cwd / 'npm'
        npm.mkdir()
        (npm / 'codex.CMD').write_text('@echo off\r\n', encoding='ascii')
        (npm / 'other.cmd').write_text('@echo off\r\n', encoding='ascii')
        with mock.patch.object(pm, 'find_tool', lambda n: npm / ('codex.CMD' if n == 'codex' else n + '.cmd')):
            self.assertIsNone(pm.native_tool('codex'))                 # shim without its native binary: refused
            self.assertIsNone(pm.native_tool('other'))                 # any other shell launcher: refused
            native = npm.joinpath(*pm.NPM_CODEX_NATIVE)
            native.parent.mkdir(parents=True)
            native.write_bytes(b'MZ')
            self.assertEqual(pm.native_tool('codex'), native)
        with mock.patch.object(pm, 'find_tool', lambda n: Path(r'C:\tools\git.exe')):
            self.assertEqual(pm.native_tool('git'), Path(r'C:\tools\git.exe'))      # a real binary is unchanged


@unittest.skipUnless(WINDOWS, 'Windows Job Objects (ADR-026)')
class AdapterOnRealRunnerTests(unittest.TestCase):                           # EXEC-01 + AI-05 on real processes
    """The Codex adapter over the real JobObjectRunner, launching a recorded-stream double instead of codex."""

    def setUp(self):
        from datetime import datetime as dt
        from mtac.ports.provider import Budget, DataClass, ProviderRequest
        from mtac.providers.codex_cli import CodexCliProvider
        base = Path(tempfile.mkdtemp(prefix='mtac adapter ทดสอบ '))
        self.addCleanup(shutil.rmtree, base, True)
        self.paths = PathManager(Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'c', data_dir=base / 'd',
                                       cache_dir=base / 'k', logs_dir=base / 'l', temp_dir=base / 't',
                                       workspace_root=base / 'ws', codex_home=base / 'codex-home'))
        self.ws = base / 'ws' / 'demo'
        self.ws.mkdir(parents=True)
        self.provider = CodexCliProvider(JobObjectRunner(), self.paths, 'codex-cli 0.147.0',
                                         codex_exe=(PY, '-I', str(HERE / 'fixtures' / 'fake_codex.py')),
                                         default_home=base / '.codex', poll_s=0.05)
        self.req = lambda mode: ProviderRequest('r', mode + ' task', ('workspace.write',),
                                                dt(2999, 1, 1, tzinfo=timezone.utc), DataClass.INTERNAL, Budget(60))

    def run_mode(self, mode, timeout=30):
        t0 = time.monotonic()
        s = self.provider.start(self.req(mode), self.ws)
        self.assertTrue(self.provider.wait(s, timeout))
        return self.provider.result(s), self.provider.events(s, 0), time.monotonic() - t0, s

    def test_completed_stream_through_a_real_process(self):
        res, evs, _, s = self.run_mode('completed')
        self.assertEqual(res.status.value, 'COMPLETED')
        self.assertEqual(evs[2].payload['text'], 'ทำเสร็จแล้ว')
        self.assertIsNone(self.provider._sessions[s].handle._job)          # the finished session released its job

    def test_first_401_kills_the_real_tree_within_seconds(self):
        res, _, elapsed, s = self.run_mode('auth401')
        self.assertEqual(res.status.value, 'AUTH_FAILED')
        self.assertLess(elapsed, 5.0, 'MTAC must not wait for Codex retries (~60 s)')
        handle = self.provider._sessions[s].handle
        self.assertEqual(handle.active(), 0)
        self.assertFalse(alive(handle.pid))
        handle.close()

    def test_cancel_kills_a_hung_real_process(self):
        s = self.provider.start(self.req('hang'), self.ws)
        time.sleep(0.5)
        self.provider.cancel(s)
        self.assertTrue(self.provider.wait(s, 15))
        handle = self.provider._sessions[s].handle
        self.assertEqual((self.provider.result(s).status.value, handle.active()), ('CANCELLED', 0))
        handle.close()


@unittest.skipUnless(WINDOWS and GIT, 'needs Windows and git')
class GitCandidateTests(unittest.TestCase):                                  # GIT-01
    WHEN = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)

    def setUp(self):
        base = Path(tempfile.mkdtemp(prefix='mtac git ทดสอบ '))
        self.addCleanup(shutil.rmtree, base, True)
        self.base = base
        self.paths = PathManager(Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'config',
                                       data_dir=base / 'data', cache_dir=base / 'cache', logs_dir=base / 'logs',
                                       temp_dir=base / 'tmp', workspace_root=base / 'ws',
                                       codex_home=base / 'codex-home'))
        self.paths.ensure_directories()
        src = base / 'source'
        (src / 'src').mkdir(parents=True)
        (src / 'src' / 'booking.py').write_text('def book(room):\n    return room\n', encoding='utf-8')
        (src / 'README.md').write_text('# ระบบจองห้อง\n', encoding='utf-8')
        env = child_environment({'GIT_CONFIG_NOSYSTEM': '1', 'GIT_AUTHOR_NAME': 'owner', 'GIT_AUTHOR_EMAIL': 'o@x',
                                 'GIT_COMMITTER_NAME': 'owner', 'GIT_COMMITTER_EMAIL': 'o@x'})
        for args in (['init', '-q'], ['add', '-A'], ['-c', 'commit.gpgsign=false', 'commit', '-qm', 'base']):
            subprocess.run([GIT, '-C', str(src)] + args, check=True, env=env, capture_output=True)
        self.base_sha = subprocess.run([GIT, '-C', str(src), 'rev-parse', 'HEAD'], check=True, env=env,
                                       capture_output=True, text=True).stdout.strip()
        self.git = GitCandidates(self.paths, GIT, FsTreeHasher(self.paths))
        self.git.import_source('demo', src)

    def reason(self, fn, *a):
        with self.assertRaises(ContractError) as cm:
            fn(*a)
        return cm.exception.reason

    def test_attempt_workspace_has_no_git_metadata(self):
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        self.assertEqual((ws.path / 'src' / 'booking.py').read_text(encoding='utf-8'),
                         'def book(room):\n    return room\n')
        self.assertFalse((ws.path / '.git').exists())
        self.assertEqual(ws.path, self.paths.workspace_dir('demo') / 'attempts' / 'a-1')
        self.assertEqual(self.reason(self.git.prepare, 'demo', 'a-1', self.base_sha), 'attempt_workspace_exists')
        self.assertEqual(self.reason(self.git.prepare, 'demo', 'a-2', 'f' * 40), 'base_commit_unknown')

    def test_capture_is_exact_immutable_and_verifiable(self):
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        (ws.path / 'src' / 'booking.py').write_text('def book(room):\n    assert room\n    return room\n',
                                                   encoding='utf-8')
        (ws.path / 'tests').mkdir()
        (ws.path / 'tests' / 'test_booking.py').write_text('def test_x():\n    pass\n', encoding='utf-8')
        c = self.git.capture(ws, 'run-1', self.WHEN)
        self.assertEqual(c.base_commit, self.base_sha)
        self.assertEqual(set(c.changes), {('M', 'src/booking.py'), ('A', 'tests/test_booking.py')})
        self.assertEqual(c.ref, 'refs/mtac/candidates/run-1/a-1')
        self.assertTrue(self.git.verify(c))
        self.assertEqual(self.reason(self.git.capture, ws, 'run-1', self.WHEN), 'candidate_exists')   # write-once
        again = self.git.prepare('demo', 'a-2', self.base_sha)              # same edit elsewhere: same tree
        (again.path / 'src' / 'booking.py').write_text('def book(room):\n    assert room\n    return room\n',
                                                      encoding='utf-8')
        (again.path / 'tests').mkdir()
        (again.path / 'tests' / 'test_booking.py').write_text('def test_x():\n    pass\n', encoding='utf-8')
        c2 = self.git.capture(again, 'run-1', self.WHEN)
        self.assertEqual(c2.tree, c.tree)

    def test_candidate_ref_is_write_once_even_in_a_race(self):
        """If another writer creates the ref between the existence check and the update, update-ref with the
        zero old value must still refuse (the check alone is not the guard)."""
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        (ws.path / 'README.md').write_text('first\n', encoding='utf-8')
        self.git.capture(ws, 'run-1', self.WHEN)
        racer = self.git.prepare('demo', 'a-1b', self.base_sha)
        (racer.path / 'README.md').write_text('second\n', encoding='utf-8')
        real = self.git._git

        def blind_check(args, **kw):                                       # the existence check misses the ref
            if args[:3] == ['rev-parse', '--verify', '--quiet'] and args[3].startswith('refs/mtac/'):
                return ''
            return real(args, **kw)
        self.git._git = blind_check
        from mtac.ports.vcs import AttemptWorkspace
        same_ref = AttemptWorkspace('demo', 'a-1', self.base_sha, racer.path)
        self.assertEqual(self.reason(self.git.capture, same_ref, 'run-1', self.WHEN), 'git.update-ref_failed')

    def test_swapped_candidate_ref_is_detected(self):
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        (ws.path / 'README.md').write_text('changed\n', encoding='utf-8')
        c = self.git.capture(ws, 'run-1', self.WHEN)
        bare = self.paths.data_dir() / 'repos' / 'demo.git'
        subprocess.run([GIT, '--git-dir', str(bare), 'update-ref', c.ref, self.base_sha], check=True,
                       capture_output=True)                                 # someone repoints the ref
        self.assertFalse(self.git.verify(c))

    def test_empty_change_planted_git_and_junction_are_refused(self):
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        self.assertEqual(self.reason(self.git.capture, ws, 'run-1', self.WHEN), 'candidate.empty')
        (ws.path / '.git' / 'hooks').mkdir(parents=True)                    # agent plants git metadata
        (ws.path / '.git' / 'config').write_text('[core]\n\thooksPath = .git/hooks\n', encoding='utf-8')
        self.assertEqual(self.reason(self.git.capture, ws, 'run-1', self.WHEN), 'candidate.git_metadata')
        ws2 = self.git.prepare('demo', 'a-2', self.base_sha)
        outside = Path(tempfile.mkdtemp(prefix='mtac-outside '))
        self.addCleanup(shutil.rmtree, outside, True)
        (outside / 'stolen.txt').write_text('outside data', encoding='utf-8')
        r = subprocess.run(['cmd', '/c', 'mklink', '/J', str(ws2.path / 'link'), str(outside)],
                           capture_output=True, text=True)
        if r.returncode:
            self.skipTest('mklink /J failed')
        self.addCleanup(os.rmdir, ws2.path / 'link')
        self.assertEqual(self.reason(self.git.capture, ws2, 'run-1', self.WHEN), 'candidate.reparse_point')

    def test_hooks_and_attributes_in_the_workspace_never_execute(self):
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        marker = self.base / 'filter-ran.txt'
        (ws.path / '.gitattributes').write_text('* filter=evil\n', encoding='utf-8')   # undefined in trusted config
        (ws.path / 'README.md').write_text('changed by agent\n', encoding='utf-8')
        c = self.git.capture(ws, 'run-1', self.WHEN)
        self.assertTrue(self.git.verify(c))
        self.assertFalse(marker.exists())
        hooks = self.paths.data_dir() / 'repos' / 'no-hooks'
        self.assertEqual(list(hooks.iterdir()), [])                         # trusted hooks folder stays empty

    def test_invalid_attempt_ids_and_naive_time(self):
        with self.assertRaises(ContractError):
            self.git.prepare('demo', '..', self.base_sha)
        ws = self.git.prepare('demo', 'a-1', self.base_sha)
        (ws.path / 'README.md').write_text('x\n', encoding='utf-8')
        self.assertEqual(self.reason(self.git.capture, ws, 'run-1', self.WHEN.replace(tzinfo=None)),
                         'naive_or_missing_time')



@unittest.skipUnless(WINDOWS and GIT, 'needs Windows and git')
class ExecutionCompositionTests(unittest.TestCase):
    def test_build_execution_wires_runner_git_and_gateway(self):
        from mtac import bootstrap
        base = Path(tempfile.mkdtemp(prefix='mtac exec ทดสอบ '))
        self.addCleanup(shutil.rmtree, base, True)
        roots = Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'config', data_dir=base / 'data',
                      cache_dir=base / 'cache', logs_dir=base / 'logs', temp_dir=base / 'tmp',
                      workspace_root=base / 'ws', codex_home=base / 'codex-home')
        platform = bootstrap.build_platform(roots)
        core = bootstrap.build_core(platform, owner_sid='S-1-5-21-1-2-3-1001')
        self.addCleanup(core.store.close)
        ex = bootstrap.build_execution(platform, core)
        self.assertIsNotNone(ex.candidates)
        self.assertIsInstance(ex.runner, JobObjectRunner)
        providers = ex.gateway._providers
        if shutil.which('codex') is None:
            self.assertEqual((providers, ex.codex_version), ({}, None))     # fail closed: no provider at all
        elif ex.codex_version and ex.codex_version.startswith('codex-cli 0.147.'):
            self.assertEqual(list(providers), ['codex-cli'])
            self.assertEqual(providers['codex-cli'].describe().version, ex.codex_version.split()[1])
        else:
            self.assertEqual(providers, {})                                   # unsupported version: none


if __name__ == '__main__':
    unittest.main()
