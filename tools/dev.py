"""Developer command implementation behind the root batch wrappers (blueprint §4.7, AES-007/008).

    setup   create/verify the repo-local .venv, install pinned hashed dependencies, link src/, doctor, QUICK tests
    doctor  read-only environment checks (never installs, never reads or stores credentials)
    test    QUICK product suite (offline)
    clean   remove only approved generated directories inside the repository

The batch files only locate an interpreter and forward arguments; every rule lives here (no duplicated
business rules). This is a developer tool, not product code: end users get the packaged bundle (P12/G12).
Exit codes: 0 ok, 2 usage, 10 no interpreter, 11 wrong interpreter, 20 venv, 30 dependencies, 31 source link,
40 doctor FAIL, 50 tests failed, 60 clean refused.
"""
import argparse
import ctypes
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import venv
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / '.venv'
VENV_PY = VENV / 'Scripts' / 'python.exe'
REQUIRED = (3, 13)
APPROVED_RUNTIME = '3.13.5'                     # G01 T01 evidence runtime (MAC-APP-008); others WARN
PROFILES = {                                   # pinned, hashed, binary-only requirement files per profile
    'core': [],                                # product runtime has no third-party dependencies
    'dev': ['lab/p01/requirements-lab.txt'],   # jsonschema (spec validation), PySide6-Essentials (shell spikes)
    'packaging': ['lab/p01/requirements-lab.txt', 'lab/p01/requirements-packaging.txt'],
}
CLEAN_NAMES = {'__pycache__', 'build', 'dist', '.pytest_cache'}
CLEAN_SKIP = {'.git', '.venv', '.env'}
CODEX_HOME = Path.home() / '.mtac' / 'codex-home'     # MTAC-owned Codex home (ADR-007 / P01 T02)
MEMORY_RESERVE_MB = 1536                               # AES-009 / ConfigManager resources.memory_reserve_mb


class Fail(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def say(status, text):
    print('[%-4s] %s' % (status, text), flush=True)


def interpreter_ok(exe):
    """(ok, description) for a Python interpreter path, judged by running it."""
    try:
        out = subprocess.run([str(exe), '-I', '-c', 'import sys,struct;print(sys.version_info[0],sys.version_info[1],'
                              'sys.version_info[2],struct.calcsize("P")*8,sys.executable)'],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, 'cannot run (%s)' % type(exc).__name__
    if out.returncode != 0:
        return False, 'exit %d' % out.returncode
    major, minor, micro, bits, path = out.stdout.strip().split(' ', 4)
    desc = 'Python %s.%s.%s %s-bit at %s' % (major, minor, micro, bits, path)
    return (int(major), int(minor)) == REQUIRED and bits == '64', desc


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def run(argv, code, what, **kw):
    print('  > ' + ' '.join('"%s"' % a if ' ' in str(a) else str(a) for a in argv), flush=True)
    r = subprocess.run([str(a) for a in argv], cwd=ROOT, **kw)
    if r.returncode != 0:
        raise Fail(code, '%s failed (exit %d)' % (what, r.returncode))
    return r


# --- setup -----------------------------------------------------------------------------------------
def ensure_venv(recreate):
    if VENV.exists():
        cfg = VENV / 'pyvenv.cfg'
        ok, desc = interpreter_ok(VENV_PY) if VENV_PY.exists() else (False, 'python.exe missing')
        if ok and not recreate:
            say('OK', '.venv present: ' + desc)
            return False
        if not recreate:
            raise Fail(20, '.venv is unusable (%s). Re-run: setup.bat --recreate' % desc)
        if not cfg.exists() or VENV.is_symlink() or os.path.realpath(VENV) != str(VENV):
            raise Fail(20, 'refusing to delete %s: not a plain venv directory' % VENV)
        say('INFO', 'removing .venv (--recreate)')
        shutil.rmtree(VENV)
    say('INFO', 'creating .venv with ' + sys.executable)
    try:
        venv.EnvBuilder(with_pip=True, clear=False, symlinks=False, upgrade_deps=False).create(VENV)
    except Exception as exc:                                    # noqa: BLE001 - reported with a code
        raise Fail(20, 'venv creation failed: %s' % exc) from exc
    ok, desc = interpreter_ok(VENV_PY)
    if not ok:
        raise Fail(20, 'new .venv interpreter is wrong: ' + desc)
    say('OK', '.venv created: ' + desc)
    return True


def install_requirements(profile, wheelhouse):
    files = PROFILES[profile]
    if not files:
        say('OK', 'profile core: no third-party packages')
        return []
    base = [VENV_PY, '-m', 'pip', 'install', '--disable-pip-version-check', '--require-hashes', '--no-deps',
            '--only-binary=:all:']
    if wheelhouse:
        base += ['--no-index', '--find-links', wheelhouse]
    for f in files:
        run(base + ['-r', ROOT / f], 30, 'pip install -r ' + f)
    r = run([VENV_PY, '-m', 'pip', 'check', '--disable-pip-version-check'], 30, 'pip check')
    say('OK', 'pinned packages installed and consistent (%s)' % profile)
    return files


def link_source():
    """Make `import mtac` resolve to <repo>/src without an editable build (no setuptools needed)."""
    site = VENV / 'Lib' / 'site-packages'
    pth = site / 'mtac-src.pth'
    pth.write_text(str(ROOT / 'src') + '\n', encoding='utf-8')
    out = subprocess.run([str(VENV_PY), '-I', '-c', 'import mtac;print(mtac.__file__);print(mtac.__version__)'],
                         capture_output=True, text=True)
    want = str(ROOT / 'src' / 'mtac' / '__init__.py')
    lines = out.stdout.strip().splitlines()
    if out.returncode != 0 or not lines or os.path.normcase(lines[0]) != os.path.normcase(want):
        raise Fail(31, 'import mtac does not resolve to src/ (%s)' % (out.stderr.strip()[-200:] or lines))
    say('OK', 'src linked: mtac %s from %s' % (lines[1], lines[0]))


def write_receipt(profile, files, created):
    receipt = {
        'written_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'base_interpreter': sys.executable, 'base_interpreter_sha256': sha256(sys.executable),
        'python': platform.python_version(), 'venv_created_this_run': created, 'profile': profile,
        'requirement_files': {f: sha256(ROOT / f) for f in files},
        'pyproject_sha256': sha256(ROOT / 'pyproject.toml'),
    }
    (VENV / 'mtac-setup.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    say('OK', 'receipt: .venv\\mtac-setup.json')


def cmd_setup(a):
    ok, desc = interpreter_ok(sys.executable)
    if not ok:
        raise Fail(11, 'need Python %d.%d x64, got %s. Use: setup.bat --python <path to python 3.13 x64>'
                   % (REQUIRED + (desc,)))
    say('OK' if platform.python_version() == APPROVED_RUNTIME else 'WARN', 'bootstrap interpreter: ' + desc +
        ('' if platform.python_version() == APPROVED_RUNTIME else ' (approved runtime is %s)' % APPROVED_RUNTIME))
    created = ensure_venv(a.recreate)
    files = install_requirements(a.profile, a.wheelhouse)
    link_source()
    write_receipt(a.profile, files, created)
    code = run_child('doctor', [])
    if code == 40:
        raise Fail(40, 'doctor reported FAIL')
    if not a.no_test:
        if run_child('test', []) != 0:
            raise Fail(50, 'QUICK tests failed')
    say('OK', 'setup complete. Next: doctor.bat, test.bat, test-full.bat')
    return 0


def run_child(command, extra):
    """Run a later step inside the venv interpreter (so it sees exactly what users will run)."""
    return subprocess.run([str(VENV_PY), '-I', str(Path(__file__)), command] + extra, cwd=ROOT).returncode


# --- doctor ----------------------------------------------------------------------------------------
class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong), ('ullTotalPhys', ctypes.c_ulonglong),
                ('ullAvailPhys', ctypes.c_ulonglong), ('ullTotalPageFile', ctypes.c_ulonglong),
                ('ullAvailPageFile', ctypes.c_ulonglong), ('ullTotalVirtual', ctypes.c_ulonglong),
                ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]


def tool_version(argv):
    exe = shutil.which(argv[0])
    if not exe:
        return None
    try:
        r = subprocess.run([exe] + argv[1:], capture_output=True, text=True, timeout=30)
        return (r.stdout or r.stderr).strip().splitlines()[0] if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return None


def cmd_doctor(a):
    results = []

    def check(status, text):
        results.append(status)
        say(status, text)

    ok, desc = interpreter_ok(sys.executable)
    check('FAIL' if not ok else 'OK' if platform.python_version() == APPROVED_RUNTIME else 'WARN',
          'interpreter: ' + desc + ('' if platform.python_version() == APPROVED_RUNTIME
                                    else ' (approved runtime is %s)' % APPROVED_RUNTIME))
    in_venv = os.path.normcase(sys.prefix) == os.path.normcase(str(VENV))
    check('OK' if in_venv else 'WARN', 'running inside repo .venv' if in_venv else 'not running inside .venv')
    try:
        import mtac
        from mtac.platform.paths import default_roots
        roots = default_roots()
        check('OK', 'mtac %s importable; app data root %s (not created by doctor)'
              % (mtac.__version__, roots.config_dir.parent))
    except Exception as exc:                                    # noqa: BLE001
        check('FAIL', 'mtac import / PathManager bootstrap: %s' % type(exc).__name__)
    git = tool_version(['git', '--version'])
    check('OK' if git else 'FAIL', 'git: ' + (git or 'not found on PATH (required external prerequisite)'))
    codex = tool_version(['codex', '--version'])
    check('OK' if codex else 'WARN', 'codex: ' + (codex or 'not found (needed only for live provider runs)'))
    if CODEX_HOME.exists():
        cfg = CODEX_HOME / 'config.toml'
        keyring = cfg.exists() and 'cli_auth_credentials_store' in cfg.read_text(encoding='utf-8', errors='replace') \
            and 'keyring' in cfg.read_text(encoding='utf-8', errors='replace')
        auth_file = (CODEX_HOME / 'auth.json').exists()                    # existence only; never opened
        check('OK' if keyring and not auth_file else 'WARN',
              'MTAC Codex home: keyring store %s, auth.json %s' % ('set' if keyring else 'NOT set',
                                                                 'PRESENT' if auth_file else 'absent'))
    else:
        check('WARN', 'MTAC Codex home not set up (live runs only; see ADR-007 runbook; login is the owner\'s)')
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        avail = m.ullAvailPhys // (1024 * 1024)
        check('OK' if avail >= MEMORY_RESERVE_MB else 'WARN',
              'available memory %d MB (reserve %d MB)' % (avail, MEMORY_RESERVE_MB))
    free = shutil.disk_usage(ROOT).free // (1024 ** 3)
    check('OK' if free >= 5 else 'WARN', 'free disk on repo drive: %d GB' % free)
    fails, warns = results.count('FAIL'), results.count('WARN')
    say('FAIL' if fails else 'OK', 'doctor: %d checks, %d FAIL, %d WARN' % (len(results), fails, warns))
    return 40 if fails else 0


# --- test / clean ----------------------------------------------------------------------------------
def cmd_test(a):
    r = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.'] + a.rest, cwd=ROOT)
    return 0 if r.returncode == 0 else 50


def clean_targets(root):
    """Generated directories inside root, never following links/junctions, never inside .git/.venv/.env."""
    found = []
    for dirpath, dirnames, _ in os.walk(root, followlinks=False):
        keep = []
        for d in dirnames:
            p = Path(dirpath) / d
            if d in CLEAN_SKIP and Path(dirpath) == root:
                continue
            if p.is_symlink() or (os.stat(p, follow_symlinks=False).st_file_attributes & 0x400):
                continue                                            # reparse point: never entered or removed
            if d in CLEAN_NAMES or d.endswith('.egg-info'):
                found.append(p)
            else:
                keep.append(d)
        dirnames[:] = keep
    return found


def cmd_clean(a, root=None):
    root = Path(root or ROOT)
    targets = clean_targets(root)
    for t in targets:
        real = os.path.realpath(t)
        if os.path.commonpath([os.path.normcase(real), os.path.normcase(str(root))]) != os.path.normcase(str(root)):
            raise Fail(60, 'refusing to remove a path outside the repository: %s' % t)
    for t in targets:
        if not a.dry_run:
            shutil.rmtree(t)
        say('DRY' if a.dry_run else 'DEL', str(t.relative_to(root)))
    say('OK', '%d generated directories %s' % (len(targets), 'would be removed' if a.dry_run else 'removed'))
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):        # Thai/Unicode paths must never crash a piped console
        stream.reconfigure(errors='replace')
    p = argparse.ArgumentParser(prog='dev.py')
    sub = p.add_subparsers(dest='command', required=True)
    s = sub.add_parser('setup')
    s.add_argument('--python', help='bootstrap interpreter (consumed by setup.bat)')
    s.add_argument('--recreate', action='store_true', help='delete and rebuild .venv')
    s.add_argument('--profile', choices=sorted(PROFILES), default='dev')
    s.add_argument('--wheelhouse', help='offline install from a local folder of the pinned wheels')
    s.add_argument('--no-test', action='store_true')
    sub.add_parser('doctor')
    t = sub.add_parser('test')
    t.add_argument('rest', nargs=argparse.REMAINDER)
    c = sub.add_parser('clean')
    c.add_argument('--dry-run', action='store_true')
    try:
        a = p.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        return {'setup': cmd_setup, 'doctor': cmd_doctor, 'test': cmd_test, 'clean': cmd_clean}[a.command](a)
    except Fail as exc:
        say('FAIL', str(exc))
        return exc.code


if __name__ == '__main__':
    sys.exit(main())
