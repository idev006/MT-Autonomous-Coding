"""Claude Code hook: run the OFFLINE P01 lab and spec suites automatically.

  post-edit  (PostToolUse Write|Edit): when the edited file is a .py under lab/p01, specs/v060
             or .claude/hooks, run the offline suites; a failure is fed back to Claude (exit 2).
  stop       (Stop): when such files differ from HEAD, run the offline suites; a failure
             blocks the stop so Claude must fix it (skipped if the stop was already re-entered).

Offline means: Codex is hidden (MTAC_CODEX_EXE points nowhere), so no `codex sandbox`, no
`codex exec`, no quota, no sandbox ACL changes. Skips are reported as skips, never as passes.
A hook run is a developer feedback loop, NOT gate evidence: it writes no evidence files.
Full suite with Codex/sandbox probes and recorded evidence stays a deliberate manual run.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# The script lives in <repo>/.claude/hooks; do not trust CLAUDE_PROJECT_DIR spelling (Git Bash may give /f/...).
ROOT = Path(__file__).resolve().parents[2]
WATCHED = ('lab/p01/', 'specs/v060/', '.claude/hooks/', 'src/', 'tests/')
SPEC_TESTS = ['validate.py', 'test_persistence.py', 'test_studio_policy.py', 'test_engine_boundaries.py']
TAIL = 40


def offline_env():
    env = dict(os.environ)
    for k in ('MTAC_RUN_KNOWN_GAPS', 'MTAC_CODEX_HOME', 'MTAC_CODEX_AUTH_STORE', 'CODEX_HOME'):
        env.pop(k, None)
    env['MTAC_CODEX_EXE'] = str(ROOT / '.claude' / 'hooks' / 'no-codex-in-offline-hook')
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    return env


def run(label, argv, cwd):
    p = subprocess.run(argv, cwd=cwd, env=offline_env(), capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=170)
    text = p.stdout + '\n' + p.stderr
    ran = re.findall(r'^Ran (\d+) tests?', text, re.M)
    skipped = re.findall(r'skipped=(\d+)', text)
    return {'label': label, 'exit': p.returncode, 'ran': int(ran[-1]) if ran else 0,
            'skipped': int(skipped[-1]) if skipped else 0, 'text': text}


def suites():
    py = sys.executable
    results = [run('lab/p01 (offline)', [py, '-m', 'unittest', 'discover', '-s', 'lab/p01'], ROOT)]
    if (ROOT / 'tests' / '__init__.py').exists():                      # P02+ product tests
        results.append(run('tests (product)', [py, '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.'], ROOT))
    for t in SPEC_TESTS:
        results.append(run('specs/v060/' + t, [py, t], ROOT / 'specs' / 'v060'))
    return results


def summary(results):
    parts = []
    for r in results:
        state = 'OK' if r['exit'] == 0 else 'FAIL(exit %d)' % r['exit']
        parts.append('%s: %s, %d run, %d skipped' % (r['label'], state, r['ran'], r['skipped']))
    return '; '.join(parts)


def failure_detail(results):
    out = []
    for r in results:
        if r['exit'] != 0:
            lines = [l for l in r['text'].splitlines() if l.strip()]
            heads = [l for l in lines if l.startswith(('FAIL:', 'ERROR:'))]
            out.append('== %s (exit %d)' % (r['label'], r['exit']))
            out += heads[:20] + ['...'] + lines[-TAIL:]
    return '\n'.join(out)


def rel(path):
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def changed_watched():
    p = subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain', '--untracked-files=all'],
                       capture_output=True, text=True)
    files = [l[3:].strip().strip('"') for l in p.stdout.splitlines() if len(l) > 3]
    return [f for f in files if f.endswith('.py') and f.startswith(WATCHED)]


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    raw = sys.stdin.read() if not sys.stdin.isatty() else ''
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        data = {}

    if mode == 'post-edit':
        ti, tr = data.get('tool_input') or {}, data.get('tool_response') or {}
        r = rel(ti.get('file_path') or tr.get('filePath') or '')
        if not r or not r.endswith('.py') or not r.startswith(WATCHED):
            return 0
        results = suites()
        if all(x['exit'] == 0 for x in results):
            print(json.dumps({'hookSpecificOutput': {
                'hookEventName': 'PostToolUse',
                'additionalContext': 'Offline hook tests after editing %s: %s. Codex/sandbox tests were '
                                     'skipped (not passes); not G01 evidence.' % (r, summary(results))}}))
            return 0
        sys.stderr.write('Offline tests FAILED after editing %s. Fix before continuing.\n%s\n%s\n'
                         % (r, summary(results), failure_detail(results)))
        return 2

    if mode == 'stop':
        if data.get('stop_hook_active'):
            return 0                                   # already blocked once this stop; do not loop
        changed = changed_watched()
        if not changed:
            return 0
        results = suites()
        if all(x['exit'] == 0 for x in results):
            print(json.dumps({'systemMessage': 'Offline tests passed for %d changed file(s): %s'
                              % (len(changed), summary(results))}))
            return 0
        print(json.dumps({'decision': 'block',
                          'reason': 'Offline regression FAILED with uncommitted changes in %s. Fix it '
                                    '(or report the failure honestly) before finishing.\n%s\n%s'
                                    % (', '.join(changed[:10]), summary(results), failure_detail(results))}))
        return 0

    sys.stderr.write('usage: lab_tests.py post-edit|stop\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
