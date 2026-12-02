"""PATH-01..06 (WP-P02-02) for mtac.platform.paths on Windows. Temporary roots only: the real
LocalAppData is never written (MSIX shells redirect AppData writes; see P01 T09 evidence)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

WINDOWS = os.name == 'nt'
if WINDOWS:
    from mtac.platform import winfolders
    from mtac.platform.paths import PathError, PathManager, PathPolicy, Roots, default_roots

ALT = Path(os.environ.get('MTAC_TEST_ALT_ROOT', r'F:\mtac-p02-tmp'))


def junction(link, target):
    r = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], capture_output=True, text=True)
    if r.returncode != 0:
        raise OSError(r.stdout + r.stderr)


def long_paths_enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\FileSystem') as k:
            return winreg.QueryValueEx(k, 'LongPathsEnabled')[0] == 1
    except OSError:
        return False


def make_roots(base):
    return Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'config', data_dir=base / 'data',
                 cache_dir=base / 'cache', logs_dir=base / 'logs', temp_dir=base / 'tmp',
                 workspace_root=base / 'workspaces')


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class PathManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='mtac path ทดสอบ '))        # spaces + Thai (PATH-01)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pm = PathManager(make_roots(self.tmp))
        self.pm.ensure_directories()

    def reason(self, fn, *a):
        with self.assertRaises(PathError) as cm:
            fn(*a)
        return cm.exception.reason

    def test_roots_absolute_and_cwd_independent(self):                 # PATH-01
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        a = self.pm.workspace_dir('demo-1')
        os.chdir(os.environ['SystemRoot'])
        b = self.pm.workspace_dir('demo-1')
        self.assertEqual(a, b)
        self.assertTrue(a.is_absolute())
        self.assertIn('ทดสอบ', str(a))
        self.assertEqual(self.pm.database_path().name, 'mtac.sqlite3')
        self.assertEqual(self.pm.evidence_dir('run-7').parent.name, 'evidence')

    @unittest.skipUnless(ALT.drive and Path(ALT.drive + '\\').exists(), 'second drive not available')
    def test_roots_on_two_drives(self):                                  # PATH-01 different drive
        ALT.mkdir(parents=True, exist_ok=True)
        ws = Path(tempfile.mkdtemp(dir=ALT, prefix='ws '))
        self.addCleanup(shutil.rmtree, ws, True)
        pm = PathManager(Roots(**dict(make_roots(self.tmp).__dict__, workspace_root=ws)))
        self.assertNotEqual(Path(pm.data_dir()).drive.lower(), ws.drive.lower())
        self.assertEqual(pm.validate_path(ws / 'p1' / 'f.txt', ws), ws / 'p1' / 'f.txt')
        self.assertEqual(self.reason(pm.validate_path, self.tmp / 'data' / 'x', ws), 'outside_root')

    def test_logical_ids(self):                                          # PATH-05 isolated roots
        self.assertNotEqual(self.pm.workspace_dir('alpha'), self.pm.workspace_dir('beta'))
        for bad in ('..', 'a/b', 'a\\b', 'Alpha', '', 'x' * 64, 'con', 'nul', 'com1', 'lpt9', '-a', None, 5):
            self.assertTrue(self.reason(self.pm.workspace_dir, bad).startswith('invalid_project_id'), bad)
        alpha, beta = self.pm.workspace_dir('alpha'), self.pm.workspace_dir('beta')
        self.assertEqual(self.reason(self.pm.validate_path, beta / 'x.py', alpha), 'outside_root')

    def test_lexical_rejections(self):                                   # PATH-04 (lexical)
        root = self.pm.roots.workspace_root
        cases = {
            root / 'p' / '..' / '..' / 'x': 'traversal',
            Path(str(root / 'p' / 'f.txt') + ':hidden'): 'alternate_data_stream',
            root / 'p' / 'NUL': 'device_name',
            root / 'p' / 'com1.txt': 'device_name',
            root / 'p' / 'name. ': 'trailing_dot_or_space',
            root / 'p' / 'a?b': 'invalid_character',
            Path(r'\\server\share\x'): 'unc_not_allowed',
            Path('\\\\?\\' + str(root / 'x')): 'device_or_extended_path',
            Path('relative\\x'): 'not_absolute',
        }
        for path, want in cases.items():
            self.assertEqual(self.reason(self.pm.validate_path, path, root), want, str(path))
        self.assertEqual(self.pm.validate_path(root / 'p' / 'ok.txt', root), root / 'p' / 'ok.txt')  # control
        self.assertEqual(self.reason(PathManager, Roots(**dict(make_roots(self.tmp).__dict__,
                                                               data_dir=Path('rel')))), 'not_absolute')

    def test_junction_escape_rejected(self):                             # PATH-04 junction
        outside = Path(tempfile.mkdtemp(prefix='mtac-outside '))
        self.addCleanup(shutil.rmtree, outside, True)
        (outside / 'secret.txt').write_text('x', encoding='utf-8')
        ws = self.pm.workspace_dir('alpha')
        ws.mkdir(parents=True)
        junction(ws / 'link', outside)
        self.addCleanup(os.rmdir, ws / 'link')                           # remove the junction, not its target
        self.assertTrue(winfolders.is_reparse_point(ws / 'link'))
        self.assertEqual(self.reason(self.pm.validate_path, ws / 'link' / 'secret.txt', ws), 'reparse_point')
        lax = PathManager(self.pm.roots, PathPolicy(allow_reparse_points=True))
        self.assertEqual(self.reason(lax.validate_path, ws / 'link' / 'secret.txt', ws), 'resolves_outside_root')
        self.assertTrue((outside / 'secret.txt').exists())                # nothing deleted through the link

    def test_symlink_escape_rejected_or_skipped(self):                   # PATH-04 symlink
        outside = Path(tempfile.mkdtemp(prefix='mtac-outside '))
        self.addCleanup(shutil.rmtree, outside, True)
        ws = self.pm.workspace_dir('alpha')
        ws.mkdir(parents=True, exist_ok=True)
        try:
            os.symlink(outside, ws / 'sym', target_is_directory=True)
        except OSError as exc:
            self.skipTest('symlink privilege not held (%s); junction case covers reparse escapes' % exc.winerror)
        self.addCleanup(os.rmdir, ws / 'sym')
        self.assertEqual(self.reason(self.pm.validate_path, ws / 'sym' / 'x', ws), 'reparse_point')

    def test_toctou_swap_caught_by_handle_check(self):                   # PATH-04 race
        outside = Path(tempfile.mkdtemp(prefix='mtac-outside '))
        self.addCleanup(shutil.rmtree, outside, True)
        (outside / 'f.txt').write_text('outside', encoding='utf-8')
        ws = self.pm.workspace_dir('alpha')
        (ws / 'dir').mkdir(parents=True)
        (ws / 'dir' / 'f.txt').write_text('inside', encoding='utf-8')
        target = ws / 'dir' / 'f.txt'
        with self.pm.open_confined(target, ws) as f:                    # control: honest open works
            self.assertEqual(f.read(), b'inside')
        self.pm.validate_path(target, ws)                                # validated ...
        (ws / 'dir').rename(ws / 'dir-old')                              # ... then swapped by an attacker
        junction(ws / 'dir', outside)
        self.addCleanup(os.rmdir, ws / 'dir')
        racy = PathManager(self.pm.roots)
        racy.validate_path = lambda p, r: Path(p)                        # simulate the window after validation
        with self.assertRaises(PathError) as cm:
            with racy.open_confined(target, ws):
                pass
        self.assertEqual(cm.exception.reason, 'handle_outside_root')

    def test_long_path_confinement(self):                                # PATH-04 long path (> MAX_PATH 260)
        ws = self.pm.workspace_dir('long-path')
        deep = ws.joinpath(*['segment-ทดสอบ-%02d-%s' % (i, 'x' * 20) for i in range(10)])
        target = deep / 'file.txt'
        self.assertGreater(len(str(target)), 300)
        if not long_paths_enabled():
            self.skipTest('LongPathsEnabled=0 on this host; long-path behaviour NOT_RUN here')
        self.assertEqual(self.pm.validate_path(target, ws), target)       # validated, not \\?\-prefixed
        deep.mkdir(parents=True)
        target.write_text('long', encoding='utf-8')
        with self.pm.open_confined(target, ws) as f:                      # handle final path also > 260
            self.assertEqual(f.read(), b'long')
        outside = Path(tempfile.mkdtemp(prefix='mtac-outside '))
        self.addCleanup(shutil.rmtree, outside, True)
        (outside / 'secret.txt').write_text('x', encoding='utf-8')
        junction(deep / 'link', outside)                                  # escape hidden deep in a long path
        self.addCleanup(os.rmdir, deep / 'link')
        self.assertEqual(self.reason(self.pm.validate_path, deep / 'link' / 'secret.txt', ws), 'reparse_point')
        self.assertEqual(self.reason(self.pm.validate_path, deep / '..' / '..' / 'x', ws), 'traversal')
        self.assertEqual(self.reason(self.pm.validate_path, Path('\\\\?\\' + str(target)), ws),
                         'device_or_extended_path')                       # callers never pass \\?\ forms

    def test_ensure_directories_and_denied_parent(self):                # PATH-03
        for d in self.pm.ensure_directories():
            self.assertTrue(d.is_dir())
        self.assertFalse((self.pm.app_dir() / 'config').exists())        # app dir never written
        self.assertEqual(self.pm.validate_path(self.pm.workspace_dir('new-proj') / 'a' / 'b.txt',
                                               self.pm.roots.workspace_root).name, 'b.txt')   # nonexistent ok
        locked = self.tmp / 'locked'
        locked.mkdir()
        user = os.environ['USERDOMAIN'] + '\\' + os.environ['USERNAME']
        subprocess.run(['icacls', str(locked), '/deny', user + ':(OI)(CI)(W,AD)'], check=True, capture_output=True)
        self.addCleanup(subprocess.run, ['icacls', str(locked), '/remove:d', user], capture_output=True)
        pm = PathManager(make_roots(locked / 'inner'))
        self.assertTrue(self.reason(pm.ensure_directories).startswith('cannot_create:'))

    def test_default_roots_bootstrap(self):                              # PATH-06 (bootstrap part)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(os.environ['SystemRoot'])
        r = default_roots()
        local = winfolders.known_folder()
        self.assertEqual(os.path.normcase(str(local)), os.path.normcase(os.environ['LOCALAPPDATA']))
        # WP-P04-00 (G03 C-1): trusted roots moved out of LocalAppData (MSIX-virtualized) to %USERPROFILE%\.mtac
        profile = winfolders.known_folder(winfolders.FOLDERID_Profile)
        self.assertEqual(r.config_dir, profile / '.mtac' / 'trusted' / 'config')
        self.assertEqual(default_roots(workspace_root=r'F:\work').workspace_root, Path(r'F:\work'))
        PathManager(r)                                                   # constructible; nothing created

    def test_resource_names(self):                                       # PATH-02 (partial)
        for bad in ('../x', 'a/../b', '/abs', 'a\\b', '', 'x y'):
            with self.assertRaises(PathError):
                with PathManager.resolve_resource(bad):
                    pass
        with self.assertRaises(PathError) as cm:
            with PathManager.resolve_resource('does-not-exist.txt'):
                pass
        self.assertEqual(cm.exception.reason, 'resource_not_found')


if __name__ == '__main__':
    unittest.main()
