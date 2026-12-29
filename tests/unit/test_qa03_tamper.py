"""WP-P07-07: QA-03 tamper suite, the new end-to-end cases (TD-018 rev 2 item 1; R10). Synthetic, offline.

A real trusted verifier and collector over real Git, with the real runtime seal checker over a temporary sealed root.
The candidate's code runs inside the collector (as candidate code does today: C-3, no OS isolation) and tampers with
the sealed root. Oracle: the verdict is INVALID `runtime.modified_during_run` (INTEGRITY), never PASSED.

The other TD-018 item 1 detections are covered where their mechanism lives and are listed in the G07 registry
(tests/security/g07_registry.py): chain edit and unrecorded approval (test_mandatory_gate), junctions
(test_contract_integrity, test_execution, test_paths), a planted report and a leftover writer (test_verification).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.infrastructure.runtime_seal import RuntimeSealChecker, seal_runtime   # noqa: E402
import test_verification as tv                                                    # noqa: E402

TAIL = 'def book(free, room):\n    if room not in free:\n        raise ValueError(room)\n    return free - {room}\n'


class SealedRootTamper(unittest.TestCase):
    def setUp(self):
        self.pv = tv.ProtectedVerificationTests('setUp')
        self.pv.setUp()
        self.addCleanup(self.pv.doCleanups)
        base = self.pv.paths.temp_dir() / 'sealed'           # inside the test's own temporary roots
        self.site = base / 'site'
        (self.site / 'pkg').mkdir(parents=True)
        (self.site / 'pkg' / 'mod.py').write_text('X = 1\n', encoding='utf-8')
        roots = (('SITE', self.site, True, ()),)
        seal_runtime(base / 'trusted', roots)
        self.pv.verifier._seal = RuntimeSealChecker(base / 'trusted', roots)

    def candidate_code(self, action):
        return 'from pathlib import Path\n%s\n\n%s' % (action, TAIL)

    def verify(self, action):
        _, cand = self.pv.candidate({'booking.py': self.candidate_code(action)})
        return self.pv.verify(cand)

    def test_control_an_honest_candidate_passes_with_the_real_checker(self):
        out = self.verify('')
        self.assertEqual(out.verdict.status.value, 'PASSED')

    def test_candidate_plants_a_pth_in_a_sealed_root(self):
        out = self.verify('Path(%r).write_text("import os\\n")' % str(self.site / 'zz-evil.pth'))
        self.assertEqual((out.verdict.status.value, out.verdict.reason), ('INVALID', 'runtime.modified_during_run'))
        self.assertTrue((self.site / 'zz-evil.pth').exists())                    # the plant really happened

    def test_candidate_plants_a_pyc(self):
        p = self.site / 'pkg' / '__pycache__' / 'mod.cpython-313.pyc'
        out = self.verify('Path(%r).parent.mkdir(exist_ok=True); Path(%r).write_bytes(b"x")' % (str(p), str(p)))
        self.assertEqual(out.verdict.reason, 'runtime.modified_during_run')

    def test_candidate_edits_a_sealed_file(self):
        out = self.verify('Path(%r).write_text("X = 2\\n")' % str(self.site / 'pkg' / 'mod.py'))
        self.assertEqual((out.verdict.status.value, out.verdict.reason), ('INVALID', 'runtime.modified_during_run'))


if __name__ == '__main__':
    unittest.main()
