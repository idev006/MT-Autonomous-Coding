"""BAT-01 path/exit parity and BAT-02 safe clean/setup (blueprint §4.7) for the root batch wrappers and
tools/dev.py. Temporary directories only; the real .venv is never modified."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = os.name == 'nt'
WRAPPERS = {'doctor.bat': r'tools\dev.py" doctor', 'test.bat': r'tools\dev.py" test',
            'clean.bat': r'tools\dev.py" clean', 'test-full.bat': r'lab\p01\tools\run_suite.py"',
            'package.bat': r'tools\dev.py" package', 'run-cli.bat': ' -I -B -m mtac %*'}   # -B: TD-017 item 2
STUB = ('import json, sys\nfrom pathlib import Path\n'
        'Path(__file__).with_name("argv.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")\n'
        'codes = [a for a in sys.argv[1:] if a.startswith("exit=")]\n'
        'sys.exit(int(codes[0][5:]) if codes else 0)\n')
PY314 = Path.home() / 'AppData' / 'Local' / 'Python' / 'pythoncore-3.14-64' / 'python.exe'


def load_dev():
    spec = importlib.util.spec_from_file_location('mtac_dev_tool', ROOT / 'tools' / 'dev.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cmd(bat, *args, cwd=None):
    """Run a batch file the way a user does, from an unrelated working directory."""
    line = '""%s" %s"' % (bat, ' '.join('"%s"' % a for a in args))
    return subprocess.run('cmd /d /s /c ' + line, cwd=cwd or os.environ.get('SystemRoot'), capture_output=True,
                          text=True, encoding='utf-8', errors='replace', timeout=120)


@unittest.skipUnless(WINDOWS, 'Windows wrappers (ADR-026)')
class WrapperTextTests(unittest.TestCase):
    def test_wrappers_follow_the_template(self):
        for name, target in list(WRAPPERS.items()) + [('setup.bat', r'tools\dev.py" setup'),
                                                      ('install.bat', r'tools\dev.py" setup')]:
            with self.subTest(name=name):
                raw = (ROOT / name).read_bytes()
                self.assertNotIn(b'\n', raw.replace(b'\r\n', b''), 'CRLF line endings')
                text = raw.decode('ascii')
                self.assertIn('pushd "%~dp0" || exit /b 1', text)
                self.assertIn('exit /b %RESULT%', text)
                self.assertIn(target, text)
                self.assertIn(' -I ', text)                                 # isolated interpreter
                for logic in ('pip ', 'rmdir', 'rd /', 'del ', 'mklink', 'python -m venv'):
                    self.assertNotIn(logic, text.lower(), 'no business rules in batch: ' + logic)
                if name == 'install.bat':                                   # bundled runtime, verify first
                    self.assertIn(r'"runtime\python\python.exe" -I "%~dp0tools\dev.py" verify', text)
                    self.assertLess(text.index('" verify'), text.index('" setup'))
                    self.assertIn('--profile core --no-test', text)
                elif name != 'setup.bat':
                    self.assertIn(r'".venv\Scripts\python.exe"', text)


@unittest.skipUnless(WINDOWS, 'Windows wrappers (ADR-026)')
class WrapperParityTests(unittest.TestCase):                                  # BAT-01
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='mtac bat ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / 'tools').mkdir()
        (self.tmp / 'lab' / 'p01' / 'tools').mkdir(parents=True)
        for stub in (self.tmp / 'tools' / 'dev.py', self.tmp / 'lab' / 'p01' / 'tools' / 'run_suite.py'):
            stub.write_text(STUB, encoding='utf-8')
        for name in list(WRAPPERS) + ['setup.bat']:
            shutil.copy2(ROOT / name, self.tmp / name)

    def fake_venv(self):
        if sys.prefix == sys.base_prefix:
            self.skipTest('needs to run inside a venv (copies its launcher)')
        scripts = self.tmp / '.venv' / 'Scripts'
        scripts.mkdir(parents=True)
        shutil.copy2(sys.executable, scripts / 'python.exe')
        shutil.copy2(Path(sys.prefix) / 'pyvenv.cfg', self.tmp / '.venv' / 'pyvenv.cfg')

    def argv(self, where='tools'):
        f = (self.tmp / 'tools' if where == 'tools' else self.tmp / 'lab' / 'p01' / 'tools') / 'argv.json'
        return json.loads(f.read_text(encoding='utf-8'))

    def test_missing_venv_is_reported(self):
        r = cmd(self.tmp / 'doctor.bat')
        self.assertEqual(r.returncode, 1)
        self.assertIn('Run setup.bat first.', r.stdout)

    def test_exit_status_and_arguments_propagate(self):
        self.fake_venv()
        for name, sub in (('doctor.bat', ['doctor']), ('test.bat', ['test']), ('clean.bat', ['clean'])):
            with self.subTest(name=name):
                r = cmd(self.tmp / name, 'exit=7', 'two words', 'ไทย')
                self.assertEqual(r.returncode, 7, r.stdout + r.stderr)
                self.assertEqual(self.argv(), sub + ['exit=7', 'two words', 'ไทย'])
        r = cmd(self.tmp / 'test-full.bat', 'exit=3')
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.argv('lab'), ['exit=3'])
        self.assertEqual(cmd(self.tmp / 'doctor.bat').returncode, 0)

    def test_setup_forwards_to_dev_with_given_interpreter(self):
        r = cmd(self.tmp / 'setup.bat', '--python', sys.executable, '--no-test', 'exit=5')
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertEqual(self.argv(), ['setup', '--python', sys.executable, '--no-test', 'exit=5'])


@unittest.skipUnless(WINDOWS, 'Windows wrappers (ADR-026)')
class SetupSafetyTests(unittest.TestCase):                                    # BAT-02 (setup)
    def test_bad_interpreter_choices_fail_without_side_effects(self):
        before = sorted(p.name for p in (ROOT / '.venv').iterdir()) if (ROOT / '.venv').exists() else None
        self.assertEqual(cmd(ROOT / 'setup.bat', '--python', '').returncode, 2)
        r = cmd(ROOT / 'setup.bat', '--python', r'C:\no\such\python.exe')
        self.assertEqual(r.returncode, 10)
        self.assertIn('interpreter not found', r.stdout)
        if PY314.exists():
            r = cmd(ROOT / 'setup.bat', '--python', str(PY314))
            self.assertEqual(r.returncode, 11, r.stdout)
            self.assertIn('need Python 3.13 x64', r.stdout)
        after = sorted(p.name for p in (ROOT / '.venv').iterdir()) if (ROOT / '.venv').exists() else None
        self.assertEqual(before, after)

    def test_unknown_option_is_usage_error(self):
        dev = load_dev()
        self.assertEqual(dev.main(['setup', '--bogus']), 2)
        self.assertEqual(dev.main(['nothing']), 2)

    def test_interpreter_probe_in_thai_folder(self):                   # found by the package install run
        if sys.prefix == sys.base_prefix:
            self.skipTest('needs to run inside a venv (copies its launcher)')
        tmp = Path(tempfile.mkdtemp(prefix='mtac py ผู้ใช้ ทดสอบ '))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / 'v' / 'Scripts').mkdir(parents=True)
        shutil.copy2(sys.executable, tmp / 'v' / 'Scripts' / 'python.exe')
        shutil.copy2(Path(sys.prefix) / 'pyvenv.cfg', tmp / 'v' / 'pyvenv.cfg')
        ok, desc = load_dev().interpreter_ok(tmp / 'v' / 'Scripts' / 'python.exe')
        self.assertEqual(ok, sys.version_info[:2] == (3, 13), desc)
        self.assertIn('ผู้ใช้ ทดสอบ', desc)

    def test_interpreter_probe(self):
        dev = load_dev()
        self.assertEqual(dev.interpreter_ok(r'C:\no\such\python.exe')[0], False)
        ok, desc = dev.interpreter_ok(sys.executable)
        self.assertEqual(ok, sys.version_info[:2] == (3, 13))
        self.assertIn('64-bit', desc)


@unittest.skipUnless(WINDOWS, 'Windows junctions (ADR-026)')
class CleanTests(unittest.TestCase):                                          # BAT-02 (clean)
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='mtac clean ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo, self.outside = self.tmp / 'repo', self.tmp / 'outside'
        for d in ('build/x', 'src/pkg/__pycache__', 'src/mtac.egg-info', 'dist', 'keep/deeper',
                  '.venv/Lib/__pycache__', '.git/build', '.env/__pycache__'):
            (self.repo / d).mkdir(parents=True)
        (self.repo / 'keep' / 'file.txt').write_text('keep', encoding='utf-8')
        (self.outside / '__pycache__').mkdir(parents=True)
        (self.outside / 'precious.txt').write_text('outside', encoding='utf-8')
        for link in ('jlink', 'keep/build'):
            r = subprocess.run(['cmd', '/c', 'mklink', '/J', str(self.repo / link), str(self.outside)],
                               capture_output=True, text=True)
            if r.returncode:
                self.skipTest('mklink /J failed: ' + r.stdout + r.stderr)
        self.dev = load_dev()

    class Args:
        def __init__(self, dry_run):
            self.dry_run = dry_run

    def test_dry_run_removes_nothing(self):
        self.dev.cmd_clean(self.Args(True), root=self.repo)
        self.assertTrue((self.repo / 'build').exists())
        self.assertTrue((self.repo / 'src' / 'pkg' / '__pycache__').exists())

    def test_only_generated_dirs_removed_links_never_followed(self):
        self.assertEqual(self.dev.cmd_clean(self.Args(False), root=self.repo), 0)
        for gone in ('build', 'dist', 'src/pkg/__pycache__', 'src/mtac.egg-info'):
            self.assertFalse((self.repo / gone).exists(), gone)
        for kept in ('keep/file.txt', 'keep/deeper', '.venv/Lib/__pycache__', '.git/build', '.env/__pycache__',
                     'jlink', 'keep/build'):
            self.assertTrue((self.repo / kept).exists(), kept)
        self.assertTrue((self.outside / '__pycache__').exists())
        self.assertEqual((self.outside / 'precious.txt').read_text(encoding='utf-8'), 'outside')


@unittest.skipUnless(WINDOWS, 'Windows package (ADR-026, MAC-APP-011)')
class PackageTests(unittest.TestCase):
    def setUp(self):
        self.dev = load_dev()

    def test_plan_is_allowlisted_and_complete(self):
        runtime = Path(sys.base_prefix)
        if not (runtime / 'LICENSE.txt').is_file():
            self.skipTest('base runtime is not a full CPython folder')
        rels = [rel for rel, _ in self.dev.package_plan(runtime)]
        self.assertEqual(len(rels), len(set(rels)))
        for need in ('install.bat', 'setup.bat', 'doctor.bat', 'run-cli.bat', 'tools/dev.py', 'src/mtac/__init__.py',
                     'INSTALL_TH.md', 'LICENSE', 'runtime/python/python.exe', 'runtime/python/LICENSE.txt',
                     'runtime/python/Lib/venv/__init__.py'):
            self.assertIn(need, rels)
        top = ('install.bat', 'setup.bat', 'doctor.bat', 'run-cli.bat', 'tools/dev.py', 'INSTALL_TH.md', 'LICENSE',
               'pyproject.toml')
        for rel in rels:
            self.assertFalse(set(rel.split('/')) & {'.git', '.venv', '.env', 'lab', 'tests', 'docs', '__pycache__'},
                             rel)
            self.assertTrue(rel.startswith(('runtime/python/', 'src/mtac/')) or rel in top, rel)

    def test_forbidden_input_refused(self):
        with tempfile.TemporaryDirectory() as d:
            rt = Path(d) / 'rt'
            (rt / '.env').mkdir(parents=True)
            (rt / '.env' / 'x.txt').write_text('x', encoding='utf-8')
            with self.assertRaises(self.dev.Fail) as cm:
                self.dev.package_plan(rt)
            self.assertEqual(cm.exception.code, 81)

    def test_verify_detects_missing_and_changed_files(self):
        import hashlib
        with tempfile.TemporaryDirectory(prefix='mtac verify ทดสอบ ') as d:
            root = Path(d)
            (root / 'src').mkdir()
            files = {'a.txt': b'alpha', 'src/b.py': b'print(1)\n'}
            for rel, data in files.items():
                (root / rel).write_bytes(data)
            (root / 'SHA256SUMS.txt').write_text(''.join('%s *%s\n' % (hashlib.sha256(v).hexdigest(), k)
                                                         for k, v in files.items()), encoding='utf-8')
            self.assertEqual(self.dev.cmd_verify(None, root=root), 0)
            (root / 'src' / 'b.py').write_bytes(b'print(2)\n')                # changed
            with self.assertRaises(self.dev.Fail) as cm:
                self.dev.cmd_verify(None, root=root)
            self.assertEqual(cm.exception.code, 70)
            (root / 'src' / 'b.py').write_bytes(b'print(1)\n')
            (root / 'a.txt').unlink()                                         # missing
            with self.assertRaises(self.dev.Fail):
                self.dev.cmd_verify(None, root=root)
            (root / 'SHA256SUMS.txt').unlink()                                # not a package
            with self.assertRaises(self.dev.Fail):
                self.dev.cmd_verify(None, root=root)


if __name__ == '__main__':
    unittest.main()
