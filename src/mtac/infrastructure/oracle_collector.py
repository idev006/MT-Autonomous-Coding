"""Trusted collector for protected verification (WP-P03-09; blueprint §4.6). Run by the trusted interpreter as a
script, never imported by MTAC:

    python -I -B -X utf8 oracle_collector.py <candidate dir> <oracle dir> <report file> <nonce>

- `-I` isolated mode: no PYTHON* variables, no user site, and neither the script nor the working folder is on
  sys.path. The oracle folder is put FIRST (by discovery) and the candidate folder LAST, so candidate files
  cannot shadow the standard library, unittest or the oracle's own modules.
- `-B`: no bytecode is written into the candidate or oracle folders.
- Adds a per-run positive control test that must FAIL (`mtac_control.Control_<nonce>.test_control`).
- Writes a structured report (test id -> outcome) atomically. Its stdout is a human summary only: MTAC never
  reads results from it.

Stdlib only: the collector itself imports no mtac code. This is NOT isolation. Candidate code runs in this same
process, under the same OS account as MTAC: it can import mtac (installed in the venv), forge this report, and
write wherever that account can (the venv, the trusted store, this file). Verification of anything but supervised
synthetic work therefore waits for the separate verification identity (ADR-007 option B, G07).
"""
import json
import os
import sys
import unittest
import warnings

SCHEMA = 'mtac-oracle-report-v1'


def _key(test):
    """Report id: real tests by id; class/module fixture holders (setUpClass, tearDownModule...) under the
    `mtac_fixture.` prefix; subtests count against their parent test."""
    if isinstance(test, unittest.TestCase) and hasattr(test, 'test_case'):           # unittest.case._SubTest
        return test.test_case.id()
    if not isinstance(test, unittest.TestCase):                                      # suite._ErrorHolder
        return 'mtac_fixture.' + test.id()
    return test.id()


class Recorder(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.outcomes = {}

    def _set(self, test, outcome):
        tid = _key(test)
        if self.outcomes.get(tid) in ('failed', 'error', 'skipped') and outcome == 'passed':
            return                                           # a failed or skipped subtest is never upgraded
        if self.outcomes.get(tid) in ('failed', 'error') and outcome == 'skipped':
            return
        self.outcomes[tid] = outcome

    def addSuccess(self, test):
        super().addSuccess(test)
        self._set(test, 'passed')

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._set(test, 'failed')

    def addError(self, test, err):
        super().addError(test, err)
        self._set(test, 'error')

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._set(test, 'skipped')

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._set(test, 'expected_failure')

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._set(test, 'unexpected_success')

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.outcomes[test.id()] = 'failed' if issubclass(err[0], test.failureException) else 'error'
        # (a skipped subtest arrives through addSkip with the subtest object and is mapped to its parent)


def control_case(nonce):
    def test_control(self):
        self.fail('positive control: must fail')
    cls = type('Control_' + nonce, (unittest.TestCase,), {'test_control': test_control})
    cls.__module__ = 'mtac_control'
    return cls('test_control')


def all_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from all_tests(item)
        else:
            yield item


def main(argv):
    candidate, oracle, report, nonce = argv
    sys.dont_write_bytecode = True
    # a test method that returns a value (coroutine, generator...) never ran its body: an error, not a success
    warnings.filterwarnings('error', message='It is deprecated to return a value', category=DeprecationWarning)
    sys.path[:] = [p for p in sys.path if p not in ('', '.')]
    sys.path.append(candidate)                               # last: cannot shadow stdlib or oracle modules
    os.chdir(candidate)
    suite = unittest.defaultTestLoader.discover(oracle, pattern='test*.py', top_level_dir=oracle)
    suite.addTest(control_case(nonce))
    planned = [t.id() for t in all_tests(suite)]             # before the run: suites release tests as they go
    recorder = Recorder()
    suite.run(recorder)
    for tid in planned:                                      # tests that never reported are not passes
        if tid not in recorder.outcomes:
            recorder.outcomes[tid] = 'error'
    ctrl = 'mtac_control.Control_%s.test_control' % nonce
    results = [{'id': k, 'outcome': v} for k, v in sorted(recorder.outcomes.items())]
    doc = {'schema': SCHEMA, 'control': ctrl, 'complete': True, 'results': results}
    tmp = report + '.partial'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, report)
    others = {k: v for k, v in recorder.outcomes.items() if k != ctrl}
    ok = recorder.outcomes.get(ctrl) == 'failed' and others and all(v == 'passed' for v in others.values())
    print('collector: %d tests, %d passed (summary only; not evidence)' %
          (len(others), sum(v == 'passed' for v in others.values())), flush=True)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
