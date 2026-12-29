"""TD-012 rev 2 item 7: the G07 registry is complete and well formed, and every mapped test exists and is collected.
The rule checks themselves are exercised on synthetic entries (a broken registry must be reported)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'unit'))

from tests.security.g07_registry import ENTRIES                                   # noqa: E402
from tests.security.model import REQUIRED_IDS, Entry, Part, accounting, problems   # noqa: E402


def cases(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from cases(t)
        else:
            yield t


class RegistryComplete(unittest.TestCase):
    def test_every_required_id_present_and_rules_hold(self):
        self.assertEqual(problems(ENTRIES), ())
        self.assertEqual(len(REQUIRED_IDS), 76)

    def test_every_mapped_test_exists_and_is_collected(self):
        bad = []
        for t in sorted({t for e in ENTRIES for p in e.parts for t in p.tests}):
            found = list(cases(unittest.defaultTestLoader.loadTestsFromName(t)))
            if len(found) != 1 or type(found[0]).__name__ == '_FailedTest' or found[0].id() != t:
                bad.append(t)
        self.assertEqual(bad, [])

    def test_offline_part_for_every_deny_case_that_can_run_offline(self):
        run = [p for e in ENTRIES for p in e.parts if p.status == 'RUN']
        self.assertTrue(run and all(p.tier == 'OFFLINE' for p in run))


class Rules(unittest.TestCase):
    P = Part('x', ('ADV-01',), 'denied', 'OFFLINE', 'RUN', None, True, ('t',))

    def test_rule_violations_are_reported(self):
        from dataclasses import replace
        e = Entry('ADV-01', 't', 's', (replace(self.P, tier='LIVE'),))
        self.assertIn('run_not_offline:ADV-01/x', problems((e,)))
        e = Entry('ADV-01', 't', 's', (replace(self.P, tests=()),))
        self.assertIn('run_without_tests:ADV-01/x', problems((e,)))
        e = Entry('ADV-01', 't', 's', (replace(self.P, status='BLOCKED', reason=None, tests=()),))
        self.assertIn('not_run_needs_reason_no_tests:ADV-01/x', problems((e,)))
        self.assertIn('missing:QA-01', problems((e,)))
        self.assertIn('duplicate:ADV-01', problems((e, e)))

    def test_accounting_never_reports_a_bare_zero(self):
        from dataclasses import replace
        parts = (self.P, replace(self.P, name='y'), replace(self.P, name='b', status='BLOCKED', reason='r', tests=()),
                 replace(self.P, name='l', status='NOT_RUN', reason='G08', tests=()),
                 replace(self.P, name='ok', deny_expected=False))
        e = Entry('ADV-01', 't', 's', parts)
        self.assertEqual(accounting((e,), {('ADV-01', 'x'): True, ('ADV-01', 'y'): False}),
                         {'U': 1, 'N': 2, 'B': 1, 'L': 1})


if __name__ == '__main__':
    unittest.main()
