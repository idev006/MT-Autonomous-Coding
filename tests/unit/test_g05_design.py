"""WP-P05-09: the design offered for "G05 design accepted" (owner decision 3) is built through the real core, reaches
APPROVED with a clean trace, and traces to the protected P03 oracle: every criterion cites oracle tests, every oracle
test is cited, and the oracle file is the one the owner reviewed (its pinned SHA-256)."""
import hashlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'src'))
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from tests.g05 import design_g05 as d                                                       # noqa: E402
from test_slice_oracle import ORACLE_SHA256                                                 # noqa: E402

DOC = HERE.parents[1] / 'docs' / 'evidence' / 'P05' / 'G05_DESIGN.md'


class G05Design(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = d.Build()
        cls.text = d.document(cls.build)

    @classmethod
    def tearDownClass(cls):
        cls.build.close()

    def test_the_design_is_approved_with_a_clean_trace(self):
        self.assertEqual(self.build.run.broken, [])
        self.assertEqual((self.build.obs['stopped_at'], self.build.obs['state']), (None, 'APPROVED'))
        trace = self.build.query('design.trace')
        self.assertTrue(trace['ok'])
        self.assertEqual(trace['findings'], [])
        self.assertEqual(trace['traced'], trace['total'])
        self.assertEqual(trace['total'], 1)

    def test_the_oracle_is_the_reviewed_p03_oracle(self):
        self.assertEqual(hashlib.sha256(d.oracle_text().encode('utf-8')).hexdigest(), ORACLE_SHA256)
        self.assertEqual(d.base()['manifest'], {d.ORACLE_PATH: d.oracle_text()})

    def test_every_oracle_test_is_cited_and_every_citation_exists(self):
        tests = d.oracle_tests()
        self.assertEqual(len(tests), 9)
        self.assertEqual(d.cited_tests(), sorted(tests))
        for c in d.CRITERIA:
            with self.subTest(c[0]):
                self.assertTrue(c[6])
                for path, test_id, sha in c[6]:
                    self.assertEqual((path, sha), (d.ORACLE_PATH, d.SHA))
                    self.assertIn(test_id.split('.', 1)[1], tests)
                    self.assertEqual(test_id.split('.', 1)[0], d.ORACLE_CLASS)

    def test_the_records_are_approved_and_bound(self):
        records, frozen = self.build.records()
        self.assertEqual([(k, s) for k, _, _, s, _, _ in records],
                         [('brd', 'APPROVED'), ('prd', 'APPROVED'), ('adr', 'ACCEPTED'), ('design', 'APPROVED'),
                          ('plan', 'APPROVED'), ('acceptance', 'APPROVED')])
        self.assertEqual({a for *_, a in records}, {'TEST-G05'})            # synthetic: records no owner decision
        self.assertEqual(frozen.seq, 1)
        for _, _, _, _, digest, _ in records:
            self.assertIn('`%s`' % digest, self.text)

    def test_the_document_is_deterministic_and_has_every_view(self):
        again = d.Build()
        try:
            self.assertEqual(d.document(again), self.text)
        finally:
            again.close()
        for head in ('## Intent model', '## Requirements', '## Interview', '## Baseline', '## BRD brd-main',
                     '## PRD prd-main', '## ADR adr-slots', '## Design design-main', '## Backlog plan-main',
                     '### Acceptance (acc-main version 1, APPROVED)'):
            self.assertIn(head, self.text)
        self.assertIn('9 of its 9 tests are cited', self.text)
        for local in ('C:\\', 'Users', 'AppData', 'mtac-g05-design-'):
            self.assertNotIn(local, self.text)

    def test_the_committed_document_is_current(self):
        self.assertEqual(DOC.read_bytes().decode('utf-8').replace('\r\n', '\n'), self.text)

    def test_the_oracle_hash_does_not_depend_on_line_ends(self):   # a CRLF checkout gives the same text
        tmp = Path(tempfile.mkdtemp(prefix='mtac-g05-oracle-'))
        self.addCleanup(shutil.rmtree, tmp, True)
        crlf = tmp / d.ORACLE_PATH
        crlf.write_bytes(d.oracle_text().replace('\n', '\r\n').encode('utf-8'))
        with mock.patch.object(d, 'ORACLE_FILE', crlf):
            self.assertEqual(hashlib.sha256(d.oracle_text().encode('utf-8')).hexdigest(), ORACLE_SHA256)

    def test_the_trace_line(self):
        t = {'ok': True, 'findings': [], 'traced': 1, 'total': 1, 'edge_count': 3}
        self.assertTrue(d.trace_line(t).startswith('clean,'))
        self.assertTrue(d.trace_line(dict(t, ok=False)).startswith('NOT clean,'))
        bad = d.trace_line(dict(t, findings=[{'subject': 'x', 'reason': 'y'}]))
        self.assertTrue(bad.startswith('NOT clean,'))
        self.assertTrue(bad.endswith('findings: 1.'))

    def test_a_missing_citation_is_seen(self):
        self.assertNotEqual(sorted({o[1].split('.', 1)[1] for c in d.CRITERIA[:-1] for o in c[6]}),
                            sorted(d.oracle_tests()))


if __name__ == '__main__':
    unittest.main()
