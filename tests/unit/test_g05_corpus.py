"""WP-P05-08 G05 corpus and suite (TEST_PLAN_ALL_DIMENSIONS G05 row: D15, BA-01, PLAN-01, TRACE-01).

Covers:
- the seeded corpus meets every G05 threshold on the real core: every case matches its label, every seeded defect
  is stopped before APPROVED, every pass case reaches APPROVED with trace coverage 100 % and no finding, no
  invariant is broken, and each suite is at its fixed denominator;
- the loader refuses a corpus whose format, review state, bases, denominators, ids, suites, labels, edits, extra
  steps or expectations are unsound;
- edits and steps: set, append and remove by path and by element id, the input left unchanged, unknown ids, steps
  and tokens refused;
- the harness is not vacuous: a wrong refusal code, a missing or extra finding, a defect labelled as a pass, a pass
  case that does not reach APPROVED, a refused step that changes state and an internal failure are each detected.

Synthetic, offline: no network, provider or model call. The labels await human review (P05 owner decision 1,
MAC-APP-006 D); see `tests/g05/corpus.json`."""
import copy
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.g05 import harness as h                                                           # noqa: E402
from mtac.ports.messages import ResultStatus                                                 # noqa: E402


def case(data, case_id):
    return next(c for c in data['cases'] if c['id'] == case_id)


class CorpusSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = h.load()
        cls.result = h.evaluate(cls.data)

    def test_every_threshold_is_met(self):
        mismatched = [c['id'] for c, _, ok in self.result['rows'] if not ok]
        self.assertEqual(mismatched, [])
        self.assertEqual(self.result['broken'], [])
        self.assertTrue(self.result['ok'])

    def test_each_suite_matches_its_fixed_denominator(self):
        self.assertEqual(self.data['denominators'], {'BA-01': 16, 'PLAN-01': 23, 'TRACE-01': 28})
        self.assertEqual(self.result['per_suite'], {'BA-01': [16, 16], 'PLAN-01': [23, 23], 'TRACE-01': [28, 28]})

    def test_detection_and_coverage(self):
        self.assertEqual(self.result['detected'], [62, 62])
        self.assertEqual(self.result['clean'], [5, 5])
        traced, total = self.result['coverage']
        self.assertEqual(traced, total)
        self.assertGreater(total, 0)

    def test_every_defect_stops_before_approval(self):
        for c, obs, _ in self.result['rows']:
            with self.subTest(c['id']):
                if c['expect']['stopped_at'] is None:
                    self.assertEqual(obs['state'], 'APPROVED')
                    self.assertEqual(obs['trace']['findings'], [])
                else:
                    self.assertIsNotNone(obs['stopped_at'])
                    self.assertNotEqual(obs['state'], 'APPROVED')

    def test_the_plan_defects_are_present(self):                 # the P05 plan's WP-08 defect list
        ids = {c['id'] for c in self.data['cases']}
        for cid in ('plan-orphan-requirement', 'plan-orphan-task', 'plan-invented-feature', 'plan-task-on-exclusion',
                    'plan-dependency-cycle', 'trace-stale-adr-superseded', 'trace-stale-design-revised',
                    'ba-unapproved-assumption', 'ba-objective-without-measure', 'ba-objective-without-stakeholder',
                    'plan-adr-without-alternatives', 'trace-cross-project-claim', 'plan-prd-without-scope',
                    'trace-criterion-without-oracle', 'pass-booking', 'pass-library', 'trace-cross-project-requirement',
                    'trace-cross-project-element', 'trace-cross-project-test', 'trace-reopen-after-approval',
                    'trace-plan-revised-after-acceptance', 'pass-library-change', 'trace-stale-baseline-after-change',
                    'pass-library-baseline-change', 'trace-agent-passes-hg03'):
            self.assertIn(cid, ids)

    def test_the_label_review_state_is_recorded(self):
        review = self.data['review']
        self.assertEqual(review['status'], 'OWNER_EXCEPTION')                 # P05 owner decision 1
        self.assertIn('MAC-APP-006 D', review['decision'])
        self.assertEqual(review['record'], 'docs/ssot/APPROVAL_REGISTER.md MAC-APP-022')
        self.assertIn('no human review', review['reviewer'])

    def test_report_and_review_sheet(self):
        text = h.report(self.data, self.result)
        self.assertIn('G05 thresholds: PASS', text)
        self.assertIn('suite PLAN-01  matched 23/23', text)
        self.assertIn('owner accepted the AI reviews as a recorded exception (docs/ssot/APPROVAL_REGISTER.md '
                      'MAC-APP-022)', text)
        self.assertNotIn('not G05 evidence on its own', text)
        pending = dict(self.data, review={'status': 'PENDING', 'decision': 'd', 'reviewer': 'r'})
        self.assertIn('not G05 evidence on its own', h.report(pending, self.result))
        sheet = h.review_sheet(self.data)
        self.assertIn('**Exception record:** docs/ssot/APPROVAL_REGISTER.md MAC-APP-022', sheet)
        self.assertIn(h.corpus_sha256(), sheet)
        for c in self.data['cases']:
            self.assertIn('`%s` (%s, base %s' % (c['id'], c['suite'], c['base']), sheet)
            self.assertIn(c['label'], sheet)
        self.assertIn('remove acceptance `criteria/ac-return`', sheet)
        self.assertIn('set brd `objectives` = `[]`', sheet)                    # every seeded value is shown
        self.assertIn('other project: library', sheet)
        self.assertIn("trace adds: `requirement:r-return requirement_without_task`", sheet)
        self.assertIn('extra step: approve `{"kind": "acceptance", "id": "acc-main", "as": "agent"}`', sheet)


class Loader(unittest.TestCase):
    def setUp(self):
        self.good = json.loads(h.CORPUS.read_text(encoding='utf-8'))
        self.dir = Path(tempfile.mkdtemp(prefix='mtac g05 corpus '))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def load(self, data):
        path = self.dir / 'corpus.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        return h.load(path)

    def refuses(self, change, what):
        data = copy.deepcopy(self.good)
        change(data)
        with self.assertRaises(h.CorpusError) as cm:
            self.load(data)
        self.assertIn(what, str(cm.exception))

    def test_the_corpus_loads(self):
        self.assertEqual(len(self.load(self.good)['cases']), 67)

    def test_format_and_review(self):
        self.refuses(lambda d: d['review'].pop('record'), 'review record')
        self.refuses(lambda d: d.update(format='mtac-g05-corpus-0'), 'format')
        self.refuses(lambda d: d['review'].update(status='APPROVED'), 'review')
        self.refuses(lambda d: d['review'].update(reviewer=''), 'review')
        self.refuses(lambda d: d['review'].update(decision=''), 'review')
        self.refuses(lambda d: d.pop('review'), 'review')

    def test_bases(self):
        self.refuses(lambda d: d.update(bases={}), 'bases')
        self.refuses(lambda d: d['bases']['library'].pop('plan'), 'base library: documents')
        self.refuses(lambda d: d['bases']['library'].update(extra={}), 'base library: documents')

    def test_denominators(self):
        self.refuses(lambda d: d['denominators'].update({'BA-01': 11}), 'denominators')
        self.refuses(lambda d: d['denominators'].pop('TRACE-01'), 'denominators')
        self.refuses(lambda d: d['cases'].pop(), 'denominators')

    def test_cases(self):
        self.refuses(lambda d: d['cases'][3].update(id=d['cases'][2]['id']), 'duplicate or missing id')
        self.refuses(lambda d: d['cases'][3].pop('id'), 'duplicate or missing id')
        self.refuses(lambda d: d['cases'][3].update(suite='D15'), ': suite')
        self.refuses(lambda d: d['cases'][3].update(label='short'), ': label')
        self.refuses(lambda d: d['cases'][3].update(base='hotel'), ': base')
        self.refuses(lambda d: d['cases'][3].update(skip=[1]), ': skip')
        self.refuses(lambda d: d['cases'][3].update(extra=[{'do': 'delete'}]), ': extra')
        self.refuses(lambda d: d['cases'][3].pop('expect'), ': expect')
        self.refuses(lambda d: d['cases'][3]['expect'].pop('code'), ': expect code')
        self.refuses(lambda d: d['cases'][3]['expect'].update(details=None), ': expect code')
        self.refuses(lambda d: d['cases'][3]['expect'].pop('trace'), ': expect trace')
        self.refuses(lambda d: d['cases'][3].update(other='hotel'), ': other')
        self.refuses(lambda d: d['cases'][3].update(other=d['cases'][3]['base']), ': other')

    def test_edits(self):
        def bad(**k):
            return lambda d: d['cases'][3].update(edits=[dict({'op': 'set', 'doc': 'brd', 'path': ['x'], 'value': 1},
                                                              **k)])
        self.refuses(bad(op='replace'), 'edit')
        self.refuses(bad(doc='readme'), 'edit')
        self.refuses(lambda d: d['cases'][-1].update(extra=[{'do': 'revise', 'kind': 'design',
                                                              'edits': [{'op': 'drop', 'doc': 'design', 'path': []}]}]),
                     'edit')


class Edits(unittest.TestCase):
    DOCS = {'brd': {'objectives': [{'id': 'o-a', 'm': 1}, ['o-b', 2]], 'n': 1}}

    def test_set_append_remove_by_path_and_id(self):
        got = h.apply_edits(self.DOCS, [
            {'op': 'set', 'doc': 'brd', 'path': ['objectives', {'id': 'o-a'}, 'm'], 'value': 9},
            {'op': 'set', 'doc': 'brd', 'path': ['objectives', {'id': 'o-b'}, 1], 'value': 8},
            {'op': 'append', 'doc': 'brd', 'path': ['objectives'], 'value': {'id': 'o-c'}},
            {'op': 'remove', 'doc': 'brd', 'path': ['n']}])
        self.assertEqual(got, {'brd': {'objectives': [{'id': 'o-a', 'm': 9}, ['o-b', 8], {'id': 'o-c'}]}})
        self.assertEqual(self.DOCS['brd']['n'], 1)                        # the base is not changed
        got = h.apply_edits(self.DOCS, [{'op': 'remove', 'doc': 'brd', 'path': ['objectives', {'id': 'o-b'}]}])
        self.assertEqual(got['brd']['objectives'], [{'id': 'o-a', 'm': 1}])

    def test_unknown_id_is_refused(self):
        with self.assertRaises(h.CorpusError):
            h.apply_edits(self.DOCS, [{'op': 'set', 'doc': 'brd', 'path': ['objectives', {'id': 'o-x'}], 'value': 0}])

    def test_unknown_step_and_token_are_refused(self):
        data = h.load()
        c = dict(case(data, 'pass-library'), skip=['approve:everything'])
        with self.assertRaises(h.CorpusError):
            h.run_case(data['bases']['library'], c)
        tmp = tempfile.mkdtemp(prefix='mtac-g05-')
        self.addCleanup(shutil.rmtree, tmp, True)
        r = h.Run(data['bases']['library'], case(data, 'pass-library'), tmp)
        self.addCleanup(r.close)
        with self.assertRaises(h.CorpusError):
            r.resolve('$nothing')


class NotVacuous(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = h.load()

    def run_one(self, c, bases=None):
        bases = bases or self.data['bases']
        return h.run_case(bases[c['base']], c, bases)

    def mismatch(self, c):
        obs, bad = self.run_one(c)
        self.assertEqual(bad, [])
        self.assertFalse(h.matches(c, obs))

    def test_wrong_code_or_findings_do_not_match(self):
        c = copy.deepcopy(case(self.data, 'plan-dependency-cycle'))
        obs, _ = self.run_one(c)
        self.assertTrue(h.matches(c, obs))
        for change in (lambda e: e.update(code='contract.design_blocked'),
                       lambda e: e.update(stopped_at='record:plan'),
                       lambda e: e['details'].pop(),
                       lambda e: e['details'].append(['t-return', 'dependency_cycle'])):
            wrong = copy.deepcopy(c)
            change(wrong['expect'])
            self.assertFalse(h.matches(wrong, obs))

    def test_a_wrong_trace_expectation_does_not_match(self):
        c = copy.deepcopy(case(self.data, 'plan-orphan-requirement'))
        obs, _ = self.run_one(c)
        self.assertEqual(obs['trace_added'], [['requirement:r-return', 'requirement_without_task']])
        self.assertTrue(h.matches(c, obs))
        c['expect']['trace'] = []
        self.assertFalse(h.matches(c, obs))

    def test_the_clean_reference_stops_before_the_same_step(self):
        obs, bad = self.run_one(case(self.data, 'ba-no-objectives'))           # refused before the freeze
        self.assertEqual((obs['trace_added'], bad), ([], []))
        self.assertIn(['baseline', 'missing_record'], obs['trace']['findings'])  # in both runs, so not added
        obs, bad = self.run_one(case(self.data, 'trace-stale-design-revised'))  # an added step: before HG-03
        self.assertEqual((obs['trace_added'], bad), ([['plan->design', 'stale_edge']], []))

    def test_a_refused_clean_reference_is_detected(self):
        bases = copy.deepcopy(self.data['bases'])
        scope = bases['library']['prd']['scope']
        bases['library']['prd']['scope'] = []                                   # the clean base is now broken
        c = copy.deepcopy(case(self.data, 'plan-orphan-requirement'))
        c['edits'].append({'op': 'set', 'doc': 'prd', 'path': ['scope'], 'value': scope})
        obs, bad = self.run_one(c, bases)
        self.assertEqual(obs['stopped_at'], 'approve:plan')
        self.assertEqual(bad, ['clean reference: clean reference refused at record:prd (contract.scope_required)'])

    def test_the_other_project_is_set_up_and_must_not_change(self):
        c = case(self.data, 'trace-cross-project-element')
        obs, bad = self.run_one(c)
        self.assertEqual(bad, [])
        tmp = tempfile.mkdtemp(prefix='mtac-g05-')
        self.addCleanup(shutil.rmtree, tmp, True)
        r = h.Run(self.data['bases']['booking'], c, tmp, self.data['bases'])
        self.addCleanup(r.close)
        r.run()
        with r.store.read() as rd:
            self.assertEqual(rd.project_state(h.OTHER).value, 'APPROVED')    # the library design, complete
            self.assertTrue(any(e.id == 'c-loans' for e in rd.designs(h.OTHER)[0].elements))
        with mock.patch.object(h.Run, '_setup_other', lambda self: (-1, -1)):
            _, bad = self.run_one(c)
        self.assertIn('the other project changed', bad)
        bases = copy.deepcopy(self.data['bases'])
        bases['library']['brd']['objectives'] = []
        _, bad = self.run_one(c, bases)
        self.assertIn('other project: record:brd refused (contract.objectives_and_stakeholders_required)', bad)

    def test_the_change_loop_freezes_a_new_baseline(self):     # MAC-002 through HG-08: requirement, decide, freeze
        c = case(self.data, 'pass-library-baseline-change')
        tmp = tempfile.mkdtemp(prefix='mtac-g05-')
        self.addCleanup(shutil.rmtree, tmp, True)
        r = h.Run(self.data['bases']['library'], c, tmp, self.data['bases'])
        self.addCleanup(r.close)
        obs = r.run()
        self.assertEqual((obs['stopped_at'], obs['state']), (None, 'APPROVED'))
        with r.store.read() as rd:
            history = rd.baselines(r.p)
            q = next(q for q in rd.requirements(r.p) if q.id == 'r-return')
        self.assertEqual([type(e).__name__ for e in history],
                         ['RequirementBaseline', 'BaselineReopen', 'RequirementBaseline'])
        self.assertEqual((q.statement, q.state.value), ('A returned book can be lent again within the hour.',
                                                        'APPROVED'))
        self.assertNotEqual(history[0].content_hash, history[2].content_hash)
        obs, bad = self.run_one(case(self.data, 'trace-stale-baseline-after-change'))
        self.assertEqual((obs['stopped_at'], bad), ('hg03', []))
        self.assertEqual(sorted(obs['trace_added']), [['acceptance->baseline', 'stale_edge'],
                                                      ['design->baseline', 'stale_edge'],
                                                      ['plan->baseline', 'stale_edge']])

    def test_an_agent_cannot_transition(self):
        obs, bad = self.run_one(case(self.data, 'trace-agent-passes-hg03'))
        self.assertEqual((obs['stopped_at'], obs['code'], obs['state'], bad), ('extra:1', 'auth.denied', 'DESIGN', []))
        c = copy.deepcopy(case(self.data, 'trace-agent-passes-hg03'))
        del c['extra'][0]['as']                     # the owner may: the same step is HG-03 itself, so skip the other
        c['skip'] = ['hg03']
        obs, bad = self.run_one(c)
        self.assertEqual((obs['stopped_at'], obs['state'], bad), (None, 'APPROVED', []))

    def test_retarget(self):
        got = h.retarget({'project_id': 'a', 'x': [{'project_id': 'a'}, {'project_id': 'b'}], 'y': 'a'}, 'a', 'c')
        self.assertEqual(got, {'project_id': 'c', 'x': [{'project_id': 'c'}, {'project_id': 'b'}], 'y': 'a'})

    def test_a_defect_labelled_as_a_pass_does_not_match(self):
        c = copy.deepcopy(case(self.data, 'plan-orphan-requirement'))
        c['expect'] = {'stopped_at': None}
        self.mismatch(c)

    def test_a_pass_that_is_not_approved_does_not_match(self):
        c = dict(case(self.data, 'pass-library'), skip=['hg03'])
        obs, bad = self.run_one(c)
        self.assertEqual((obs['stopped_at'], obs['state'], bad), (None, 'DESIGN', []))
        self.assertFalse(h.matches(c, obs))
        c = dict(case(self.data, 'pass-library'), skip=['approve:acceptance'])
        self.mismatch(c)

    def test_the_suite_fails_on_one_wrong_label(self):
        data = copy.deepcopy(self.data)
        data['cases'] = [case(data, 'pass-booking'), case(data, 'ba-no-objectives')]
        data['cases'][1]['expect']['code'] = 'contract.invalid_text'
        result = h.evaluate(data)
        self.assertFalse(result['ok'])
        self.assertEqual([ok for _, _, ok in result['rows']], [True, False])
        self.assertIn('NOT MET', h.report(data, result))

    def test_the_suite_needs_a_pass_and_a_defect(self):
        data = copy.deepcopy(self.data)
        data['cases'] = [case(data, 'pass-booking')]
        self.assertFalse(h.evaluate(data)['ok'])
        data['cases'] = [case(self.data, 'ba-no-objectives')]
        self.assertFalse(h.evaluate(data)['ok'])

    def test_a_refused_step_that_changes_state_is_detected(self):
        counter = iter(range(10 ** 6))
        with mock.patch.object(h.Run, '_events', lambda self: next(counter)):
            obs, bad = self.run_one(case(self.data, 'ba-no-objectives'))
        self.assertEqual(bad, ['record:brd: a refused step changed state'])
        data = copy.deepcopy(self.data)
        data['cases'] = [case(data, 'pass-booking'), case(data, 'ba-no-objectives')]
        with mock.patch.object(h.Run, '_events', lambda self: next(counter)):
            self.assertFalse(h.evaluate(data)['ok'])

    def test_an_internal_failure_is_detected(self):
        real = h.Run.cmd

        def failing(self, topic, caller=None, **payload):
            if topic == 'design.record' and payload.get('kind') == 'brd':
                return mock.Mock(status=ResultStatus.FAILED, error=mock.Mock(code='internal', details=()))
            return real(self, topic, caller, **payload)
        with mock.patch.object(h.Run, 'cmd', failing):
            obs, bad = self.run_one(case(self.data, 'pass-booking'))
        self.assertEqual((obs['stopped_at'], obs['code']), ('record:brd', 'internal'))
        self.assertEqual(bad, ['record:brd: internal failure internal'])

    def test_approved_after_a_stop_or_with_findings_is_detected(self):
        real = h.thaw_json
        with mock.patch.object(h, 'thaw_json', lambda v: dict(real(v), project_state='APPROVED')):
            obs, bad = self.run_one(case(self.data, 'plan-orphan-requirement'))
        self.assertEqual(obs['state'], 'APPROVED')
        self.assertEqual(bad, ['stopped but APPROVED', 'APPROVED without a clean trace',
                               'clean reference: APPROVED without a clean trace'])   # the reference is checked too
        with mock.patch.object(h, 'thaw_json', lambda v: dict(real(v), findings=[{'subject': 's', 'reason': 'r'}])):
            obs, bad = self.run_one(case(self.data, 'pass-booking'))
        self.assertEqual(bad, ['APPROVED without a clean trace'])
        self.assertFalse(h.matches(case(self.data, 'pass-booking'), obs))

    def test_the_review_sheet_through_a_pipe(self):            # a Windows pipe defaults to cp1252; the sheet has Thai
        import os
        import subprocess
        env = {k: v for k, v in os.environ.items() if k not in ('PYTHONIOENCODING', 'PYTHONUTF8')}
        out = subprocess.run([sys.executable, '-m', 'tests.g05.harness', '--review-sheet'], capture_output=True,
                             cwd=str(h.ROOT), env=env, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-500:])
        self.assertIn('วิธีตรวจ', out.stdout.decode('utf-8'))

    def test_main(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(h.main(['--review-sheet']), 0)
        self.assertIn('# G05 corpus label review sheet', out.getvalue())


if __name__ == '__main__':
    unittest.main()
