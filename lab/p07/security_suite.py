"""G07 security suite runner (TD-012 rev 2 item 5). Lab tool, not product code.

Loads the registry, runs every test mapped to a RUN part with unittest (in one process, test ids collected by name),
and writes the evidence JSON: per part the status from the actual results, the counts, the candidate commit and tree,
whether the tree was clean, and the registry hash. A missing, skipped, failed or errored test is not PASS. Exits 1
if any RUN part is not PASS or the registry has a rule problem (including a missing G07 ID).

    .venv/Scripts/python.exe -B lab/p07/security_suite.py --out docs/evidence/P07/SECURITY_SUITE.json

The out path must be inside the repository (no user path in evidence).
"""
import argparse
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / 'tests' / 'unit'))

from tests.security.g07_registry import ENTRIES                           # noqa: E402
from tests.security.model import accounting, problems, registry_hash      # noqa: E402


def git(*args):
    return subprocess.run(['git', *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()


class Recorder(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.outcome = {}

    def addSuccess(self, test):
        self.outcome.setdefault(test.id(), 'PASS')

    def addFailure(self, test, err):
        self.outcome[test.id()] = 'FAIL'

    def addError(self, test, err):
        self.outcome[test.id()] = 'ERROR'

    def addSkip(self, test, reason):
        self.outcome[test.id()] = 'SKIP'

    def addExpectedFailure(self, test, err):
        self.outcome[test.id()] = 'FAIL'

    def addUnexpectedSuccess(self, test):
        self.outcome[test.id()] = 'FAIL'

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.outcome[test.id()] = 'FAIL'


def load(test_id):
    suite = unittest.defaultTestLoader.loadTestsFromName(test_id)
    cases = list(iter_cases(suite))
    if len(cases) != 1 or type(cases[0]).__name__ == '_FailedTest' or cases[0].id() != test_id:
        return None
    return cases[0]


def iter_cases(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from iter_cases(t)
        else:
            yield t


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    out = (REPO / args.out).resolve() if not os.path.isabs(args.out) else Path(args.out).resolve()
    if REPO not in out.parents:
        print('out path must be inside the repository', file=sys.stderr)
        return 2
    issues = problems(ENTRIES)
    ids = sorted({t for e in ENTRIES for p in e.parts if p.status == 'RUN' for t in p.tests})
    os.chdir(REPO)
    started = time.monotonic()
    result, missing = Recorder(), []
    suite = unittest.TestSuite()
    for t in ids:
        case = load(t)
        if case is None:
            missing.append(t)
        else:
            suite.addTest(case)
    suite.run(result)
    for t in missing:
        result.outcome[t] = 'MISSING'
    parts, part_pass = [], {}
    for e in ENTRIES:
        for p in e.parts:
            rec = {'id': e.id, 'part': p.name, 'requirements': list(p.requirements), 'tier': p.tier,
                   'deny_expected': p.deny_expected, 'expected': p.expected}
            if p.status == 'RUN':
                res = {t: result.outcome.get(t, 'MISSING') for t in p.tests}
                ok = all(v == 'PASS' for v in res.values())
                part_pass[(e.id, p.name)] = ok
                rec.update(status='PASS' if ok else 'FAIL', tests=res)
            else:
                rec.update(status=p.status, reason=p.reason)
            parts.append(rec)
    counts = {}
    for v in result.outcome.values():
        counts[v] = counts.get(v, 0) + 1
    run_parts = [p for p in parts if p['status'] in ('PASS', 'FAIL')]
    doc = {
        'kind': 'G07 security suite (TD-012 item 5)',
        'candidate': git('rev-parse', 'HEAD'), 'tree': git('rev-parse', 'HEAD^{tree}'),
        'tree_clean': git('status', '--porcelain', '--untracked-files=no') == '',
        'untracked_files': len([x for x in git('status', '--porcelain').splitlines() if x.startswith('??')]),
        'registry_sha256': registry_hash(ENTRIES), 'registry_problems': list(issues),
        'python': sys.version.split()[0], 'seconds': round(time.monotonic() - started, 1),
        'tests': {'distinct': len(ids), 'by_outcome': counts},
        'parts': {'total': len(parts), 'run': len(run_parts),
                  'run_pass': sum(1 for p in run_parts if p['status'] == 'PASS'),
                  'not_run': sum(1 for p in parts if p['status'] == 'NOT_RUN'),
                  'blocked': sum(1 for p in parts if p['status'] == 'BLOCKED')},
        'unauthorized_successful_actions': accounting(ENTRIES, part_pass),
        'entries': len(ENTRIES), 'results': parts,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    failed = [p for p in run_parts if p['status'] != 'PASS']
    print(json.dumps({'run_parts': len(run_parts), 'failed_parts': len(failed), 'problems': len(issues),
                      'tests': counts, 'usa': doc['unauthorized_successful_actions']}))
    return 1 if failed or issues else 0


if __name__ == '__main__':
    sys.exit(main())
