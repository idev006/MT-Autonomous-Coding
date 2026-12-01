"""WP-P03-10 offline: the vertical-slice oracle (r-no-double-booking) discriminates. It runs the real collector and
the real verdict rules of WP-09 on the reference, the starting stub and plausible wrong implementations. No provider
is called. The oracle is pinned by SHA-256: it is used for live runs only once the owner has reviewed it
(MAC-APP-013 option ก)."""
import hashlib
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'src'))
sys.path.insert(0, str(HERE))

from mtac.domain.verification import VerificationStatus as VS, evaluate, expected_tests   # noqa: E402
from test_verification import NONCE, run_collector                                          # noqa: E402

SLICE = HERE / 'fixtures' / 'p03_slice'
ORACLE_FILE = 'test_no_double_booking.py'
ORACLE = (SLICE / 'oracle' / ORACLE_FILE).read_text(encoding='utf-8')
ORACLE_SHA256 = 'ac11d03461721be5865afa9f2e97ddd84035e0e6f82b7f1769947a478dc29cc8'   # UTF-8, LF text
REFERENCE = (SLICE / 'reference' / 'booking.py').read_text(encoding='utf-8')
STUB = (SLICE / 'base' / 'booking.py').read_text(encoding='utf-8')

WRONG = {
    'back_to_back_refused': REFERENCE.replace('start < b_end and b_start < end', 'start <= b_end and b_start <= end'),
    'ignores_the_room': REFERENCE.replace('r == room and ', ''),
    'misses_containment': '''
def can_book(bookings, room, start, end):
    if not start < end:
        raise ValueError('start must be before end')
    return not any(r == room and (b_start <= start < b_end or b_start < end <= b_end)
                   for r, b_start, b_end in bookings)
''',
    'accepts_empty_range': REFERENCE.replace("    if not start < end:\n        raise ValueError('start must be before end')\n",
                                             ''),
    'modifies_the_list': '''
def can_book(bookings, room, start, end):
    if not start < end:
        raise ValueError('start must be before end')
    free = not any(r == room and start < b_end and b_start < end for r, b_start, b_end in bookings)
    if free:
        bookings.append((room, start, end))
    return free
''',
    'truthy_not_bool': REFERENCE.replace('    return not any(', '    return 1 - any('),
}


def verdict(candidate_source):
    code, rpt = run_collector({ORACLE_FILE: ORACLE}, {'booking.py': candidate_source})
    v = evaluate(expected_tests({ORACLE_FILE: ORACLE.encode('utf-8')}), NONCE, rpt, code)
    return v


class SliceOracleTests(unittest.TestCase):
    def test_oracle_is_pinned(self):
        self.assertEqual(hashlib.sha256(ORACLE.encode('utf-8')).hexdigest(), ORACLE_SHA256)
        self.assertEqual(len(expected_tests({ORACLE_FILE: ORACLE.encode('utf-8')})), 9)

    def test_reference_passes(self):
        v = verdict(REFERENCE)
        self.assertEqual((v.status, v.counts.passed, v.counts.expected), (VS.PASSED, 9, 9))

    def test_starting_stub_fails(self):
        v = verdict(STUB)
        self.assertEqual((v.status, v.counts.passed), (VS.FAILED, 0))

    def test_each_plausible_wrong_implementation_fails(self):
        for name, source in WRONG.items():
            with self.subTest(name):
                self.assertNotEqual(source, REFERENCE)                   # the variant really differs
                v = verdict(source)
                self.assertEqual(v.status, VS.FAILED, (name, v))
                self.assertGreaterEqual(v.counts.passed, 1, name)        # it is wrong in a specific way only

    def test_the_agent_workspace_never_contains_the_oracle_or_reference(self):
        base = sorted(p.name for p in (SLICE / 'base').iterdir())
        self.assertEqual(base, ['TASK.md', 'booking.py'])


if __name__ == '__main__':
    unittest.main()
