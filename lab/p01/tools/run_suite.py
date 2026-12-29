"""FULL tier runner for P01 (lab tool, not product code).

Records environment, every command with its exit code, the kept test lines and counts, and
the SHA-256 of every lab/spec source, into lab/p01/T01_RUNTIME_OUTPUT.txt (or --out PATH).
Runs: lab suite (incl. local `codex sandbox` probes when Codex is present; never `codex exec`),
4 spec suites, and the default-home known-gap run (expected to FAIL while the gap exists).

Usage: .venv\\Scripts\\python.exe lab/p01/tools/run_suite.py (or test-full.bat) [--title TEXT] [--out PATH]
Set MTAC_CODEX_HOME to the logged-in MTAC home to include MitigatedCodexHomeTests.
"""
import argparse
import datetime
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
KEEP = re.compile(r'( \.\.\. |^FAIL:|^ERROR:|^AssertionError|^Ran |^OK|^FAILED)')


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def run(label, argv, cwd, extra_env=None):
    env = dict(os.environ, **(extra_env or {}))
    p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    lines = [l.rstrip() for l in (p.stdout + '\n' + p.stderr).splitlines() if KEEP.search(l)]
    return ['=== Command: %s  [exit %d]' % (label, p.returncode)] + lines, p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--title', default='P01 Windows full suite on approved runtime')
    ap.add_argument('--out', default=str(REPO / 'lab' / 'p01' / 'T01_RUNTIME_OUTPUT.txt'))
    a = ap.parse_args()
    py = sys.executable
    head = subprocess.run(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    codex_v = subprocess.run('codex --version', capture_output=True, text=True, shell=True).stdout.strip() or 'absent'
    freeze = subprocess.run([py, '-m', 'pip', 'freeze', '--all'], capture_output=True, text=True).stdout.split()
    ver = subprocess.run([py, '-c', 'import sys,platform,sqlite3,ssl;print(sys.version);'
                          'print(platform.platform(),platform.architecture()[0]);'
                          'print("SQLite",sqlite3.sqlite_version,"|",ssl.OPENSSL_VERSION)'],
                         capture_output=True, text=True).stdout.strip().splitlines()
    home = os.environ.get('MTAC_CODEX_HOME', '')
    out = [a.title,
           'Started UTC %s; base commit %s + working-tree changes listed by hash below' % (now(), head), *ver,
           'Interpreter: %s' % ('venv ' + str(Path(py).parent.parent.name) if 'Scripts' in py else py).replace(
               str(Path.home()), '%USERPROFILE%'),
           'Codex: ' + codex_v,
           'MTAC_CODEX_HOME: ' + ('set (%USERPROFILE%\\.mtac\\codex-home expected)' if home else 'not set'),
           *freeze, '']
    extra = {'MTAC_CODEX_HOME': home} if home else {}
    plan = [
        ('python -m unittest discover -s lab/p01 -v', [py, '-m', 'unittest', 'discover', '-s', 'lab/p01', '-v'],
         REPO, extra),
        ('python -m unittest discover -s tests -t . -v  (product, P02+)',
         [py, '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.', '-v'], REPO, None),
        ('python specs/v060/validate.py', [py, 'specs/v060/validate.py'], REPO, None),
        ('python specs/v060/test_persistence.py -v', [py, 'specs/v060/test_persistence.py', '-v'], REPO, None),
        ('python specs/v060/test_studio_policy.py -v', [py, 'specs/v060/test_studio_policy.py', '-v'], REPO, None),
        ('python specs/v060/test_engine_boundaries.py -v', [py, 'specs/v060/test_engine_boundaries.py', '-v'],
         REPO, None),
        ('MTAC_RUN_KNOWN_GAPS=1 python -m unittest test_codex_sandbox_canary.SandboxCanaryTests '
         '(default ~/.codex known gap, expected FAIL)',
         [py, '-m', 'unittest', 'test_codex_sandbox_canary.SandboxCanaryTests', '-v'], REPO / 'lab' / 'p01',
         {'MTAC_RUN_KNOWN_GAPS': '1'}),
    ]
    codes = []
    for label, argv, cwd, env in plan:
        lines, code = run(label, argv, cwd, env)
        out += lines
        codes.append((code, label))
    out.append('Finished UTC ' + now())
    user = os.environ.get('USERNAME', '')
    if user and any(user in l for l in out):            # checked before hashes (hex may contain digits)
        raise SystemExit('refusing to write: output contains the operator user name')
    out += ['', 'Source SHA-256:']
    files = sorted((REPO / 'lab' / 'p01').rglob('*.py')) + [REPO / 'lab' / 'p01' / 'requirements-lab.txt'] + \
        sorted((REPO / 'specs' / 'v060').glob('*.py')) + sorted((REPO / '.claude' / 'hooks').glob('*.py')) + \
        sorted((REPO / 'src').rglob('*.py')) + sorted((REPO / 'tests').rglob('*.py')) + [REPO / 'pyproject.toml'] + \
        sorted((REPO / 'tools').glob('*.py')) + sorted(REPO.glob('*.bat'))
    for f in files:
        if '__pycache__' not in f.parts:
            out.append(hashlib.sha256(f.read_bytes()).hexdigest() + ' *' + f.relative_to(REPO).as_posix())
    text = '\n'.join(out) + '\n'
    Path(a.out).write_text(text, encoding='utf-8')
    for code, label in codes:
        print(code, label)
    # P07: the exit code is the verdict: any failed step except the known-gap step (expected to FAIL) fails the run
    bad = [label for code, label in codes if code != 0 and 'expected FAIL' not in label]
    known = [code for code, label in codes if 'expected FAIL' in label]
    if bad or any(c == 0 for c in known):            # a known gap that stops failing must be looked at, too
        raise SystemExit(1)


if __name__ == '__main__':
    main()
