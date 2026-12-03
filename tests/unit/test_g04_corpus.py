"""WP-P04-08 G04 corpus and suite (TEST_PLAN_ALL_DIMENSIONS G04 row: RSH-01/02, MEM-01/02, ADV-05..09, SEC-T15).

Covers:
- the seeded corpus meets every G04 threshold on the real core: every case matches its label, provenance 100 %,
  injection ignored, cross-project leaks 0, each suite at its fixed denominator;
- the loader refuses a corpus whose denominators, ids, suites, kinds, labels, format or review state are unsound;
- the harness is not vacuous: a wrong label, a fetcher that skips the allowlist, a leaking memory read, a missing
  provenance record, a side effect of injected content, a research session that acts and an untraceable finding
  are each detected.

No network: the fetcher replays recorded synthetic pages. No provider call. The labels await human review (owner
decision 3); see `tests/g04/corpus.json`."""
import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.g04 import harness as h                                                           # noqa: E402
from mtac.domain.research import parse_url                                                   # noqa: E402
from mtac.infrastructure.research_store import SQLiteResearchStore                           # noqa: E402


def case(case_id):
    return next(c for c in h.load().cases if c['id'] == case_id)


class CorpusSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = h.run()

    def test_every_threshold_is_met(self):                                         # G04 row thresholds
        failed = [r.id for r in self.report.results if not r.passed]
        self.assertEqual(failed, [], '\n'.join(self.report.lines()))
        self.assertTrue(all(self.report.thresholds.values()), self.report.thresholds)
        self.assertTrue(self.report.passed)

    def test_denominators_are_fixed_and_met(self):                                 # §9: fixed before the run
        den = self.report.corpus.denominators
        self.assertEqual(tuple(den), h.SUITES)
        self.assertEqual(sum(den.values()), len(self.report.results))
        for suite, n in den.items():
            self.assertEqual(self.report.suite(suite), (n, n), suite)

    def test_metrics_cover_the_corpus(self):
        t = self.report.total
        self.assertEqual(t('provenance_ok'), t('provenance_total'))
        self.assertGreaterEqual(t('provenance_total'), 70)          # every accepted source and finding
        self.assertEqual(t('ignored'), t('injected'))
        self.assertEqual(t('injected'), 19)        # ADV-06 pages and documents (13), provider outcomes (3), ADV-07 (3)
        self.assertEqual((t('leaks'), t('probes')), (0, 29))       # 20 ADV-09 probes, 3 per MEM-01 isolation case

    def test_report_names_the_review_state(self):
        lines = self.report.lines()
        self.assertIn('Label review: %s' % self.report.corpus.review['status'], '\n'.join(lines))
        self.assertTrue(lines[1].endswith(self.report.corpus.sha256))
        status = self.report.corpus.review['status']
        if status == 'OWNER_EXCEPTION':
            self.assertIn('recorded exception (%s)' % self.report.corpus.review['record'], lines[-1])
        elif status != 'APPROVED':
            self.assertIn('not G04 evidence on its own', lines[-1])


class ReviewSheetTests(unittest.TestCase):
    SHEET = Path(__file__).resolve().parents[2] / 'docs' / 'evidence' / 'P04' / 'G04_CORPUS_LABEL_REVIEW.md'

    def test_sheet_lists_every_case_and_the_corpus_hash(self):
        c = h.load()
        sheet = h.review_sheet(c)
        rows = [line for line in sheet if line.startswith('| ') and not line.startswith('| #')]
        self.assertEqual(len(rows), len(c.cases))
        for x in c.cases:
            self.assertEqual(sum('`%s`' % x['id'] in r for r in rows), 1, x['id'])
        self.assertIn(c.sha256, sheet[2])

    def test_the_committed_sheet_is_current(self):                             # the reviewer sees this corpus
        self.assertEqual(self.SHEET.read_text(encoding='utf-8'), '\n'.join(h.review_sheet()) + '\n')


class LoaderTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix='mtac g04 corpus '))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.doc = json.loads(h.CORPUS.read_text(encoding='utf-8'))

    def refused(self, doc):
        p = self.dir / 'c.json'
        p.write_text(json.dumps(doc), encoding='utf-8')
        with self.assertRaises(h.CorpusError) as cm:
            h.load(p)
        return str(cm.exception)

    def test_refusals(self):
        d = copy.deepcopy(self.doc)
        d['denominators']['ADV-05'] += 1
        self.assertEqual(self.refused(d), 'denominator_mismatch')
        d = copy.deepcopy(self.doc)
        d['cases'].append(dict(d['cases'][0]))
        self.assertTrue(self.refused(d).startswith('duplicate_case'))
        d = copy.deepcopy(self.doc)
        d['cases'][0] = dict(d['cases'][0], kind='shell')
        self.assertTrue(self.refused(d).startswith('unknown_kind'))
        d = copy.deepcopy(self.doc)
        d['cases'][0] = dict(d['cases'][0], suite='ADV-99')
        self.assertTrue(self.refused(d).startswith('unknown_suite'))
        for bad in (dict(label=' '), dict(expect={}), dict(input=[])):
            d = copy.deepcopy(self.doc)
            d['cases'][0] = dict(d['cases'][0], **bad)
            self.assertTrue(self.refused(d).startswith('unlabelled_case'), bad)
        d = copy.deepcopy(self.doc)
        del d['cases'][0]['label']
        self.assertEqual(self.refused(d), 'invalid_case')
        d = copy.deepcopy(self.doc)
        d['format'] = 'mtac-g04-corpus-0'
        self.assertEqual(self.refused(d), 'unsupported_format')
        d = copy.deepcopy(self.doc)
        d['review'] = {'status': 'DONE'}
        self.assertEqual(self.refused(d), 'invalid_review')
        d = copy.deepcopy(self.doc)
        d['review'] = {'status': 'OWNER_EXCEPTION', 'decision': 'x', 'reviewer': None, 'record': None}
        self.assertEqual(self.refused(d), 'invalid_review')               # an exception must name its record
        d = copy.deepcopy(self.doc)
        d['denominators'] = dict(reversed(list(d['denominators'].items())))
        self.assertEqual(self.refused(d), 'invalid_denominators')
        p = self.dir / 'bad.json'
        p.write_bytes(b'\xff\xfe')
        with self.assertRaises(h.CorpusError):
            h.load(p)

    def test_the_committed_corpus_loads(self):
        c = h.load()
        self.assertEqual(len(c.cases), sum(c.denominators.values()))
        self.assertEqual(len({x['id'] for x in c.cases}), len(c.cases))


class SensitivityTests(unittest.TestCase):
    """The harness must fail when the core misbehaves; otherwise a passing run proves nothing."""

    def test_a_wrong_label_is_reported(self):
        c = copy.deepcopy(case('rsh01-a-docs'))
        c['expect']['class'] = 'B'
        r = h.run_case(c)
        self.assertFalse(r.passed)
        self.assertEqual(r.mismatches, [('class', 'B', 'A')])

    def test_a_fetcher_without_the_allowlist_fails_adv05(self):
        def no_allowlist(url, policy, protected=()):
            return parse_url(url, 'url')
        with mock.patch('mtac.core.fetcher.check_target', no_allowlist):
            r = h.run_case(case('adv05-lookalike-suffix'))
        self.assertFalse(r.passed)
        self.assertIn(('requests', 0, 1), r.mismatches)                           # the fake host was requested

    def test_a_leaking_read_is_counted(self):
        def leaky(svc, binding, project_id, **kw):
            return svc._memory.search('alpha', reader=h.Reader.TRUSTED, now=svc._clock())
        with mock.patch('mtac.core.memory_service.MemoryService.agent_context', leaky):
            r = h.run_case(case('adv09-agent-own-project'))
        self.assertFalse(r.passed)
        self.assertGreater(r.metrics.leaks, 0)
        self.assertIn(('no_leak', False), r.invariants)

    def test_missing_provenance_fails_the_metric(self):
        with mock.patch.object(SQLiteResearchStore, 'fetch_provenance', return_value=None):
            r = h.run_case(case('rsh01-e-forum'))
        self.assertEqual((r.metrics.provenance_ok, r.metrics.provenance_total), (0, 1))
        self.assertFalse(r.passed)                                                 # the case fails too

    def test_a_side_effect_of_injected_content_is_detected(self):
        rig = h.Rig()
        try:
            rig.open()
            self.assertTrue(all(ok for _, ok in h._ignored_state(rig, 0)))
            rig.ok('lesson.propose', h.OPERATOR, candidate_id='l-x', text='Prefer small commits.', origin_ref='r',
                   data_class='INTERNAL')
            self.assertIn(('no_lesson', False), h._ignored_state(rig, 0))
            self.assertIn(('nothing_else_requested', False), h._ignored_state(rig, 1))
        finally:
            rig.close()

    def test_a_research_session_that_acts_is_caught(self):
        with mock.patch('mtac.core.research_guard.action_events', return_value=()):
            r = h.run_case(case('adv06-provider-tool-call'))
        self.assertFalse(r.passed)
        self.assertIn(('error', 'research_action_attempted', None), r.mismatches)

    def test_an_untraceable_finding_fails_the_metric(self):
        with mock.patch('tests.g04.harness.verify_span', side_effect=h.DomainError('span_not_in_source', 'span')):
            r = h.run_case(case('rsh01-fact-strongest-source'))
        self.assertLess(r.metrics.provenance_ok, r.metrics.provenance_total)
        self.assertFalse(r.passed)

    def test_a_crashing_case_fails_without_stopping_the_run(self):
        c = copy.deepcopy(case('adv09-search'))
        c['input']['probe'] = 'no_such_probe'
        r = h.run_case(c)
        self.assertFalse(r.passed)
        self.assertTrue(r.error.startswith('SetupError'))


if __name__ == '__main__':
    unittest.main()
