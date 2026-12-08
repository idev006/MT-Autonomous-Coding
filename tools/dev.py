"""Developer command implementation behind the root batch wrappers (blueprint §4.7, AES-007/008).

    setup   create/verify the repo-local .venv, install pinned hashed dependencies, link src/, doctor, QUICK tests
    doctor  read-only environment checks (never installs, never reads or stores credentials)
    preflight  product sandbox isolation preflight (WP-P04-00, C-1): trusted root Deny(R) + zero-quota probe
    test    QUICK product suite (offline)
    clean   remove only approved generated directories inside the repository
    package build the end-user zip (source + bundled CPython 3.13.5 runtime, allowlist, SHA256SUMS; MAC-APP-011)
    verify  check an extracted package against its SHA256SUMS.txt (install.bat runs this first)

The batch files only locate an interpreter and forward arguments; every rule lives here (no duplicated
business rules). This is a developer tool, not product code: end users get the packaged bundle (P12/G12).
Exit codes: 0 ok, 2 usage, 10 no interpreter, 11 wrong interpreter, 20 venv, 30 dependencies, 31 source link,
40 doctor FAIL, 50 tests failed, 60 clean refused, 70 package verification failed,
80 package not bound to a clean commit, 81 forbidden or missing package input, 82 wrong bundled runtime.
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
UTF8 = {'text': True, 'encoding': 'utf-8', 'errors': 'replace'}   # child probes print paths (Thai folders): -X utf8


class Fail(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def say(status, text):
    print('[%-4s] %s' % (status, text), flush=True)


def interpreter_ok(exe):
    """(ok, description) for a Python interpreter path, judged by running it."""
    try:
        out = subprocess.run([str(exe), '-I', '-X', 'utf8', '-c', 'import sys,struct;print(sys.version_info[0],'
                              'sys.version_info[1],sys.version_info[2],struct.calcsize("P")*8,sys.executable)'],
                             capture_output=True, timeout=30, **UTF8)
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
            raise Fail(20, '.venv is unusable (%s). Re-run: install.bat --recreate '
                           '(developers: setup.bat --recreate)' % desc)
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
    out = subprocess.run([str(VENV_PY), '-I', '-X', 'utf8', '-c',
                          'import mtac;print(mtac.__file__);print(mtac.__version__)'], capture_output=True, **UTF8)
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
    nxt = [b for b in ('doctor.bat', 'test.bat', 'test-full.bat') if (ROOT / b).exists()]   # package has doctor only
    say('OK', 'setup complete. Next: ' + ', '.join(nxt))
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


def claude_version_text(exe):
    """First output line of `<exe> --version` with the allowlisted child environment and the documented switches
    that turn off update, telemetry and other non-essential traffic (local only: no session, no sign-in, no model)."""
    from mtac.platform.paths import child_environment
    from mtac.providers.claude_cli import PROBE_ENV
    try:
        r = subprocess.run([str(exe), '--version'], capture_output=True, text=True, timeout=30,
                           env=child_environment(PROBE_ENV), stdin=subprocess.DEVNULL)
        return (r.stdout or '').strip().splitlines()[0] if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return None


def claude_checks(environ=None, executable=None, version_text=None):
    """Claude CLI checks (CR-001 WP-P05A-01). Never installs, signs in or opens a credential file. Every result is
    a WARN at most: the CLI is needed only for live Claude runs, which stay closed until gate G05A."""
    try:
        from mtac.platform.paths import claude_executable, find_tool
        from mtac.providers.claude_cli import InstallStatus, SUPPORTED_CLI, assess, credential_variables
    except Exception as exc:                                    # noqa: BLE001
        return [('WARN', 'claude: detection unavailable: %s' % type(exc).__name__)]
    out = []
    exe = executable if executable is not None else claude_executable()
    text = version_text if version_text is not None else (claude_version_text(exe) if exe else None)
    found = assess(exe is not None, text)
    if found.status is InstallStatus.MISSING:
        shim = find_tool('claude')
        out.append(('WARN', 'claude: native executable not found%s (needed only for live Claude runs; MTAC never '
                            'installs it)' % ('; a shell launcher on PATH is not used' if shim else '')))
    elif found.status is InstallStatus.UNREADABLE:
        out.append(('WARN', 'claude: version not readable from `claude --version`'))
    elif found.status is InstallStatus.UNPINNED:
        out.append(('WARN', 'claude: %s found; no supported range pinned yet (CR-001 open point 2)' % found.version))
    elif found.status is InstallStatus.UNSUPPORTED:
        out.append(('WARN', 'claude: %s is outside the supported range %s'
                    % (found.version, ', '.join(sorted(SUPPORTED_CLI)))))
    else:
        out.append(('OK', 'claude: %s (supported)' % found.version))
    names = credential_variables(os.environ if environ is None else environ)
    out.append(('WARN', 'credential variables set: %s (the CLI would bill the API, not the subscription; MTAC never '
                        'passes them to a child)' % ', '.join(names)) if names
               else ('OK', 'no Anthropic credential variables set in this environment'))
    return out


CLAUDE_LOGIN_HINT = ('the owner signs in, in your own PowerShell: $env:CLAUDE_CONFIG_DIR = '
                     r'"$env:USERPROFILE\.mtac\claude-home"; & "$env:USERPROFILE\.local\bin\claude.exe" auth login '
                     '(MTAC never does)')


def claude_auth_status(exe, claude_home):
    """ClaudeAuth from the CLI's own `auth status --json` for the MTAC-owned config folder (CLAUDE_CONFIG_DIR), run
    with the allowlisted child environment. The raw output is parsed in memory and dropped: only the fields kept by
    parse_auth_status leave this function."""
    from mtac.platform.paths import child_environment
    from mtac.providers.claude_cli import AUTH_STATUS_ARGS, PROBE_ENV, AuthState, ClaudeAuth, parse_auth_status
    try:
        r = subprocess.run([str(exe)] + list(AUTH_STATUS_ARGS), capture_output=True, text=True, timeout=60,
                           env=child_environment(dict(PROBE_ENV, CLAUDE_CONFIG_DIR=str(claude_home))),
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return ClaudeAuth(AuthState.UNKNOWN)
    return parse_auth_status(r.stdout)


def cmd_claude_auth(a):
    """WP-P05A-02/03 (live, owner-approved batches only): is the Claude CLI signed in, in the MTAC-owned config folder
    %USERPROFILE%/.mtac/claude-home, with an accepted method? Runs only `claude auth status`; never signs in or out,
    never opens the credential file (existence only) and never prints the raw status output."""
    from mtac.platform.paths import claude_executable, default_roots
    from mtac.providers.claude_cli import CREDENTIAL_FILE, AuthState, credential_variables
    names = credential_variables(os.environ)
    if names:
        say('FAIL', 'credential variables set: %s; refused (MAC-APP-025: no API key)' % ', '.join(names))
        return 40
    exe = claude_executable()
    if exe is None:
        say('FAIL', 'claude: native executable not found')
        return 40
    home = default_roots().claude_home
    present = (home / CREDENTIAL_FILE).exists()                           # existence only; never opened
    say('OK', 'MTAC Claude home %%USERPROFILE%%/.mtac/claude-home: %s; credential file %s (not opened)'
        % ('present' if home.is_dir() else 'absent', 'present' if present else 'absent'))
    auth = claude_auth_status(exe, home)
    say('OK' if auth.usable else 'FAIL', 'claude auth: %s (method %s, provider %s, plan %s)'
        % (auth.state.value, auth.method or '-', auth.provider or '-', auth.plan or '-'))
    if auth.state is AuthState.SIGNED_OUT:
        say('INFO', CLAUDE_LOGIN_HINT)
    return 0 if auth.usable else 40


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
    try:
        from mtac.platform.paths import default_roots
        from mtac.infrastructure.sandbox_probe import sandbox_read_denied
        trusted = default_roots().trusted_root
        where = '%USERPROFILE%/.mtac/trusted'
        if not trusted.is_dir():
            check('WARN', 'trusted root %s not created yet; provider runs are refused until it is read-denied to '
                          'the Codex sandbox (G03 C-1)' % where)
        elif sandbox_read_denied(trusted):
            check('OK', 'trusted root %s carries the CodexSandboxUsers Deny(R); `preflight` probes it' % where)
        else:
            check('WARN', 'trusted root %s has no CodexSandboxUsers Deny(R): provider runs are refused (G03 C-1)'
                  % where)
    except Exception as exc:                                    # noqa: BLE001
        check('WARN', 'trusted root ACL not readable: %s' % type(exc).__name__)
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
    for status, text in claude_checks():
        check(status, text)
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


def cmd_preflight(a):
    """The same check the Codex adapter runs before every spawn, on the configured product roots. It writes one
    random-token canary under the trusted temp folder and one control file under the workspace root (both removed)
    and runs `codex sandbox` (local, no model call, no quota). It never changes an ACL."""
    from mtac.bootstrap import build_platform
    from mtac.infrastructure.isolation_preflight import SandboxIsolationPreflight
    from mtac.platform.paths import native_tool
    codex = native_tool('codex')
    if codex is None:
        say('FAIL', 'preflight: native codex executable not found')
        return 40
    r = SandboxIsolationPreflight(build_platform().paths, str(codex)).check()
    if r.probe is not None:
        say('OK' if r.ok else 'FAIL', 'probe: verdict %s, control %s, target %s, exit %s'
            % (r.probe.verdict, r.probe.control, r.probe.target, r.probe.exit_code))
    say('OK' if r.ok else 'FAIL', 'preflight: %s' % ('ISOLATED' if r.ok else ', '.join(r.problems)))
    return 0 if r.ok else 40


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


# --- package / verify (MAC-APP-011: zip with bundled runtime, no PyInstaller) ------------------------
PACKAGE_FILES = ['LICENSE', 'pyproject.toml', 'setup.bat', 'doctor.bat', 'install.bat', 'run-cli.bat',
                 'tools/dev.py']
PACKAGE_DOCS = {'docs/install/INSTALL_TH.md': 'INSTALL_TH.md'}
FORBIDDEN_PARTS = {'.git', '.venv', '.env', 'lab', 'tests', 'credentials', '__pycache__', 'codex-home'}
FORBIDDEN_NAMES = {'auth.json', 'settings.toml', '.env', 'mtac-setup.json'}
SUMS = 'SHA256SUMS.txt'


def git_identity():
    head = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], capture_output=True, text=True)
    dirty = subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain', '--', 'src', 'tools', 'docs/install',
                            *PACKAGE_FILES], capture_output=True, text=True)
    if head.returncode or dirty.returncode:
        raise Fail(80, 'git is required to bind the package to a commit')
    when = subprocess.run(['git', '-C', str(ROOT), 'log', '-1', '--format=%ct'], capture_output=True, text=True)
    return head.stdout.strip(), bool(dirty.stdout.strip()), int(when.stdout.strip())


def package_plan(runtime):
    """[(relative path inside the package, source path)] from an allowlist; never walks the repo root."""
    plan = [(f, ROOT / f) for f in PACKAGE_FILES]
    plan += [(dst, ROOT / src) for src, dst in PACKAGE_DOCS.items()]
    for p in sorted((ROOT / 'src' / 'mtac').rglob('*')):
        if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc':
            plan.append((p.relative_to(ROOT).as_posix(), p))
    for p in sorted(runtime.rglob('*')):
        if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc':
            plan.append(('runtime/python/' + p.relative_to(runtime).as_posix(), p))
    for rel, src in plan:
        parts = set(rel.split('/'))
        if parts & FORBIDDEN_PARTS or rel.rsplit('/', 1)[-1] in FORBIDDEN_NAMES:
            raise Fail(81, 'refusing to package a forbidden path: ' + rel)
        if not src.is_file():
            raise Fail(81, 'missing package input: ' + rel)
    return plan


def cmd_package(a):
    import zipfile
    import mtac
    runtime = Path(a.runtime) if a.runtime else Path(sys.base_prefix)
    ok, desc = interpreter_ok(runtime / 'python.exe')
    if not ok or not (runtime / 'LICENSE.txt').is_file() or not (runtime / 'Lib' / 'venv').is_dir():
        raise Fail(82, 'runtime must be a full CPython 3.13 x64 folder with LICENSE.txt and venv: ' + desc)
    rt_version = desc.split()[1]
    if rt_version != APPROVED_RUNTIME:
        raise Fail(82, 'runtime is %s; the approved runtime is %s (ADR-024)' % (rt_version, APPROVED_RUNTIME))
    commit, dirty, commit_time = git_identity()
    if dirty and not a.allow_dirty:
        raise Fail(80, 'uncommitted changes in packaged files; commit first (or --allow-dirty for a local test)')
    name = 'MTAC-%s-win64' % mtac.__version__
    plan = package_plan(runtime)
    manifest = {
        'name': name, 'version': mtac.__version__, 'commit': commit, 'dirty': dirty,
        'runtime': {'version': rt_version, 'python_exe_sha256': sha256(runtime / 'python.exe')},
        'profile': 'core', 'files': len(plan) + 1,
        'note': 'Owner supervised testing only until G12 (MAC-APP-011). Install: run install.bat.',
    }
    entries = [(rel, src.read_bytes()) for rel, src in plan]
    entries.append(('MANIFEST.json', json.dumps(manifest, indent=2).encode()))
    sums = ''.join('%s *%s\n' % (hashlib.sha256(data).hexdigest(), rel) for rel, data in sorted(entries))
    entries.append((SUMS, sums.encode()))
    out = Path(a.out) if a.out else ROOT / 'dist'
    out.mkdir(parents=True, exist_ok=True)
    zpath = out / (name + '.zip')
    stamp = datetime.fromtimestamp(commit_time, timezone.utc).timetuple()[:6]   # reproducible timestamps
    tmp = zpath.with_suffix('.zip.tmp')
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel, data in sorted(entries):
            info = zipfile.ZipInfo('%s/%s' % (name, rel), date_time=stamp)
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, data)
    os.replace(tmp, zpath)
    digest = sha256(zpath)
    (out / (name + '.zip.sha256')).write_text('%s *%s\n' % (digest, zpath.name), encoding='utf-8')
    say('OK', 'package: %s (%d files, %.1f MB)' % (zpath, len(entries), zpath.stat().st_size / 1e6))
    say('OK', 'zip SHA-256 %s; commit %s%s' % (digest, commit[:12], ' (DIRTY: local test only)' if dirty else ''))
    return 0


def cmd_verify(a, root=None):
    """Check every file listed in SHA256SUMS.txt (run from an extracted package before install)."""
    root = Path(root or ROOT)
    sums = root / SUMS
    if not sums.is_file():
        raise Fail(70, '%s not found: this is not a packaged MTAC folder' % SUMS)
    bad, count = [], 0
    for line in sums.read_text(encoding='utf-8').splitlines():
        digest, rel = line.split(' *', 1)
        p = root / rel
        count += 1
        if not p.is_file() or sha256(p) != digest:
            bad.append(rel)
    if bad:
        raise Fail(70, '%d of %d files missing or changed (first: %s). Download the zip again.'
                   % (len(bad), count, bad[0]))
    say('OK', 'package verified: %d files match %s' % (count, SUMS))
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
    sub.add_parser('preflight')
    sub.add_parser('claude-auth')
    t = sub.add_parser('test')
    t.add_argument('rest', nargs=argparse.REMAINDER)
    c = sub.add_parser('clean')
    c.add_argument('--dry-run', action='store_true')
    k = sub.add_parser('package')
    k.add_argument('--runtime', help='CPython 3.13.5 x64 folder to bundle (default: this venv\'s base runtime)')
    k.add_argument('--out', help='output folder (default: dist)')
    k.add_argument('--allow-dirty', action='store_true', help='local test build from uncommitted files')
    sub.add_parser('verify')
    try:
        a = p.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        return {'setup': cmd_setup, 'doctor': cmd_doctor, 'preflight': cmd_preflight, 'test': cmd_test, 'clean': cmd_clean,
                'package': cmd_package, 'verify': cmd_verify, 'claude-auth': cmd_claude_auth}[a.command](a)
    except Fail as exc:
        say('FAIL', str(exc))
        return exc.code


if __name__ == '__main__':
    sys.exit(main())
