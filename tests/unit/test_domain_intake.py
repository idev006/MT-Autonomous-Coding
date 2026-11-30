"""INT-T01 brief source coverage, INT-T02 intent (facts vs hypotheses, alternatives, rubric pre-check),
and requirement approval state (WP-P02-05). Pure domain tests: no filesystem, clock or provider."""
import dataclasses
import unittest
from datetime import timedelta

from mtac.domain import requirement as rq
from mtac.domain.brief import Brief, BriefSource, SourceKind, SourceSpan, coverage
from mtac.domain.common import DomainError
from mtac.domain.intent import Dimension, IntentItem, IntentKind, IntentModel, Uncertainty, evaluate_rubric
from tests.unit import domain_fixtures as fx

R = rq.RequirementState


def reason(test, fn, *a, **kw):
    with test.assertRaises(DomainError) as cm:
        fn(*a, **kw)
    return cm.exception.reason


class BriefSourceTests(unittest.TestCase):                          # INT-T01
    def test_sources_keep_provenance_and_hash(self):
        b = fx.brief()
        s1, s2 = b.sources
        self.assertEqual((s1.kind, s1.provenance), (SourceKind.CONVERSATION, 'conversation turn 1'))
        self.assertEqual(len(s1.content_hash), 64)
        self.assertNotEqual(s1.content_hash, s2.content_hash)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            s1.text = 'edited'

    def test_original_never_overwritten(self):
        b = fx.brief()
        s1 = b.sources[0]
        edited = BriefSource(fx.P, 's1', s1.kind, s1.title, s1.text + ' แก้ไข', s1.provenance, fx.T0)
        self.assertEqual(reason(self, b.add, edited), 'source_already_recorded')
        self.assertEqual(b.source('s1').text, fx.S1_TEXT)

    def test_all_source_kinds_and_validation(self):
        b = Brief(fx.P)
        for i, kind in enumerate(SourceKind):
            extra = {'binary_sha256': 'a' * 64} if kind is SourceKind.IMAGE else {}
            b = b.add(BriefSource(fx.P, 'k%d' % i, kind, kind.value, 'text %d' % i, 'synthetic', fx.T0, **extra))
        self.assertEqual(len(b.sources), len(SourceKind))
        self.assertEqual(reason(self, BriefSource, fx.P, 'img', SourceKind.IMAGE, 't', 'desc', 'p', fx.T0),
                         'binary_hash_required')
        self.assertEqual(reason(self, BriefSource, fx.P, 'x', SourceKind.ISSUE, 't', 'x', 'p',
                                fx.T0.replace(tzinfo=None)), 'naive_or_missing_time')
        self.assertEqual(reason(self, BriefSource, fx.P, 'x', SourceKind.ISSUE, 't', '   ', 'p', fx.T0), 'invalid_text')
        other = BriefSource('other-project', 'x', SourceKind.ISSUE, 't', 'x', 'p', fx.T0)
        self.assertEqual(reason(self, b.add, other), 'cross_project')

    def test_spans_validated(self):
        b = fx.brief()
        self.assertEqual(reason(self, SourceSpan, 's1', 5, 5), 'invalid_span')
        self.assertEqual(reason(self, SourceSpan, 's1', -1, 3), 'invalid_span')
        self.assertEqual(reason(self, b.span_text, SourceSpan('s1', 0, 10_000)), 'span_out_of_range')
        self.assertEqual(reason(self, b.span_text, SourceSpan('nope', 0, 1)), 'unknown_source')
        self.assertEqual(b.span_text(fx.span(b.sources[0], 'Windows')), 'Windows')

    def test_coverage_reports_uncited_thai_and_english_text(self):
        b = fx.brief()
        s1, s2 = b.sources
        partial = coverage(b, [fx.span(s1, 'ระบบจองห้องประชุมสำหรับสำนักงาน 40 คน')])
        self.assertFalse(partial.complete)
        texts = [u.text for u in partial.uncovered]
        self.assertIn('ต้องใช้งานบน Windows เท่านั้น ข้อมูลต้องเก็บในเครื่องของสำนักงาน ผู้จัดการต้องการลดการจองซ้ำซ้อน',
                      texts)
        self.assertIn(s2.text, texts)
        full = coverage(b, [SourceSpan('s1', 0, len(s1.text)), SourceSpan('s2', 0, len(s2.text))])
        self.assertTrue(full.complete)
        self.assertEqual((full.ratio, full.uncovered), (1.0, ()))

    def test_fixture_intent_model_covers_every_source_sentence(self):
        cov = fx.intent_model().coverage()
        self.assertTrue(cov.complete, [u.text for u in cov.uncovered])


class IntentTests(unittest.TestCase):                               # INT-T02
    def setUp(self):
        self.model = fx.intent_model()
        self.sp = (fx.span(self.model.brief.sources[0], 'Windows'),)

    def item(self, kind, **kw):
        return IntentItem(fx.P, 'i-x', Dimension.INTENT, kind, 'statement', **kw)

    def test_facts_and_hypotheses_are_separate(self):
        self.assertEqual({i.id for i in self.model.hypotheses()}, {'i-goal'})
        self.assertIn('i-windows', {i.id for i in self.model.facts()})
        self.assertFalse(any(f.name in ('confidence', 'score', 'probability')
                             for f in dataclasses.fields(IntentItem)))        # no self-confidence field

    def test_kind_rules(self):
        self.assertEqual(reason(self, self.item, IntentKind.EXPLICIT), 'explicit_needs_source_span')
        self.assertEqual(reason(self, self.item, IntentKind.INFERRED, rationale='r', alternatives=('a',),
                                uncertainty=Uncertainty.LOW), 'inference_needs_evidence_span')
        self.assertEqual(reason(self, self.item, IntentKind.INFERRED, spans=self.sp, rationale='r',
                                uncertainty=Uncertainty.LOW), 'inference_needs_alternative')
        self.assertEqual(reason(self, self.item, IntentKind.INFERRED, spans=self.sp, alternatives=('a',),
                                uncertainty=Uncertainty.LOW), 'invalid_text')       # rationale missing
        self.assertEqual(reason(self, self.item, IntentKind.INFERRED, spans=self.sp, rationale='r',
                                alternatives=('a',)), 'inference_needs_uncertainty')
        self.assertEqual(reason(self, self.item, IntentKind.ASSUMED, rationale='r'), 'invalid_ref')
        ok = self.item(IntentKind.ASSUMED, rationale='default per delegation', delegation_ref='MAC-APP-006')
        self.assertFalse(ok.is_fact)

    def test_items_must_cite_recorded_sources_in_scope(self):
        bad_span = self.item(IntentKind.EXPLICIT, spans=(SourceSpan('s9', 0, 3),))
        self.assertEqual(reason(self, self.model.add, bad_span), 'unknown_source')
        other = IntentItem('other-project', 'i-x', Dimension.INTENT, IntentKind.EXPLICIT, 's', spans=self.sp)
        self.assertEqual(reason(self, self.model.add, other), 'cross_project')
        self.assertEqual(reason(self, self.model.add, self.model.item('i-goal')), 'duplicate_intent_item')
        self.assertEqual(reason(self, self.item, IntentKind.EXPLICIT, spans=self.sp,
                                facets=(('platform', 'a'), ('platform', 'b'))), 'duplicate_facet_key')

    def test_rubric_precheck_on_seeded_brief(self):
        result = evaluate_rubric(self.model, fx.RUBRIC)
        self.assertTrue(result.all_matched, result.missed)
        self.assertIn(('x-goal', 'i-goal'), result.matched)
        self.assertIn('human rubric review is separate', result.note)

    def test_rubric_detects_missing_alternatives_and_misclassified_inference(self):
        b = self.model.brief
        s1 = b.sources[0]
        weak = IntentModel(b).add(IntentItem(fx.P, 'i-goal', Dimension.BUSINESS_OBJECTIVES, IntentKind.EXPLICIT,
                                             'fewer double bookings', (fx.span(s1, 'ผู้จัดการต้องการลดการจองซ้ำซ้อน'),)))
        result = evaluate_rubric(weak, fx.RUBRIC)
        self.assertIn('x-goal', result.missed)          # stated as fact, the rubric expects a hypothesis
        self.assertIn('x-windows', result.missed)


class RequirementTests(unittest.TestCase):                          # approval state (INT-02 / HG-02 input)
    def setUp(self):
        self.model = fx.intent_model()
        self.req = rq.from_intent(fx.P, 'r-no-double-booking', 'Prevent double bookings',
                                  [self.model.item('i-goal')])

    def step(self, req, to, actor=fx.OWNER, ref='MAC-TEST-1', **kw):
        return rq.transition(req, to, actor=actor, expected_revision=req.revision, ref=ref, **kw)[0]

    def test_origin_state_follows_weakest_intent(self):
        self.assertEqual(self.req.state, R.INFERRED)
        explicit = rq.from_intent(fx.P, 'r-a', 'x', [self.model.item('i-purpose')])
        self.assertEqual(explicit.state, R.CAPTURED)
        self.assertEqual(reason(self, rq.from_intent, fx.P, 'r-a', 'x', []), 'requirement_needs_intent_trace')

    def test_agent_cannot_confirm_or_approve(self):
        self.assertEqual(reason(self, self.step, self.req, R.CONFIRMED, actor=fx.AGENT), 'owner_required')
        confirmed = self.step(self.req, R.CONFIRMED)
        self.assertEqual(reason(self, self.step, confirmed, R.APPROVED, actor=fx.AGENT), 'owner_required')
        self.assertEqual(reason(self, self.step, confirmed, R.APPROVED, actor=fx.SYSTEM), 'owner_required')
        self.assertEqual(reason(self, self.step, self.req, R.CONFIRMED, ref=None), 'invalid_ref')

    def test_only_bound_unexpired_approval_is_eligible(self):
        self.assertFalse(rq.implementation_eligible(self.req, fx.T0))
        self.assertEqual(reason(self, self.step, self.req, R.APPROVED), 'undeclared_transition')
        approved = self.step(self.step(self.req, R.CONFIRMED), R.APPROVED, expires_at=fx.T0 + timedelta(days=30))
        self.assertTrue(rq.implementation_eligible(approved, fx.T0))
        self.assertFalse(rq.implementation_eligible(approved, fx.T0 + timedelta(days=31)))
        self.assertEqual(approved.approval.content_hash, approved.content_hash)
        forged = dataclasses.replace(approved, statement='Prevent double bookings and export to cloud')
        self.assertFalse(rq.implementation_eligible(forged, fx.T0))          # hash no longer matches
        self.assertEqual(reason(self, rq.implementation_eligible, approved, fx.T0.replace(tzinfo=None)),
                         'naive_or_missing_time')

    def test_material_change_revokes_approval(self):
        approved = self.step(self.step(self.req, R.CONFIRMED), R.APPROVED)
        revised, ev = rq.revise(approved, statement='Prevent double and overlapping bookings',
                                intent_ids=('i-goal',), actor=fx.AGENT, expected_revision=approved.revision)
        self.assertEqual((revised.version, revised.state, revised.approval, revised.confirmation_ref),
                         (2, R.CAPTURED, None, None))
        self.assertFalse(rq.implementation_eligible(revised, fx.T0))
        self.assertEqual((ev.from_state, ev.to_state), (R.APPROVED, R.CAPTURED))

    def test_approval_never_outlives_the_approved_state(self):          # found by mutation testing
        approved = self.step(self.step(self.req, R.CONFIRMED), R.APPROVED)
        conflicted = self.step(approved, R.CONFLICTED, actor=fx.SYSTEM, ref=None, conflict_id='cf-9')
        deferred = self.step(approved, R.DEFERRED)
        for r in (conflicted, deferred):
            self.assertEqual((r.approval, r.confirmation_ref), (None, None))
        back = self.step(self.step(conflicted, R.DECISION_REQUIRED), R.CONFIRMED)
        self.assertIsNone(back.approval)                                 # re-approval needed, not restored
        self.assertFalse(rq.implementation_eligible(back, fx.T0))

    def test_conflict_marking_and_resolution_authority(self):
        self.assertEqual(reason(self, self.step, self.req, R.CONFLICTED, actor=fx.AGENT, conflict_id='cf-1'),
                         'conflict_marking_is_system_or_owner')
        c = self.step(self.req, R.CONFLICTED, actor=fx.SYSTEM, ref=None, conflict_id='cf-1')
        self.assertEqual(c.conflict_ids, ('cf-1',))
        self.assertEqual(reason(self, self.step, c, R.DECISION_REQUIRED, actor=fx.AGENT), 'owner_required')
        self.assertEqual(reason(self, rq.revise, c, statement='x', intent_ids=('i-goal',), actor=fx.OWNER,
                                expected_revision=c.revision), 'resolve_conflict_first')
        d = self.step(c, R.DECISION_REQUIRED)
        self.assertEqual(d.conflict_ids, ())

    def test_transition_table_is_closed(self):
        allowed = {(a, b) for a, bs in rq.EDGES.items() for b in bs}
        self.assertEqual(set(rq.EDGES), set(R))
        for a in R:
            for b in R:
                if (a, b) in allowed:
                    continue
                req = dataclasses.replace(self.req, state=a, confirmation_ref='MAC-TEST-0')
                with self.subTest(frm=a, to=b):
                    self.assertEqual(reason(self, self.step, req, b, conflict_id='cf-1'), 'undeclared_transition')
        for t in rq.TERMINAL:
            self.assertEqual(rq.EDGES[t], set())

    def test_stale_revision_and_research_only_for_assumptions(self):
        self.assertEqual(reason(self, rq.transition, self.req, R.CONFIRMED, actor=fx.OWNER, expected_revision=5,
                                ref='MAC-TEST-1'), 'stale_revision')
        assumed = dataclasses.replace(self.req, state=R.ASSUMED)
        self.assertTrue(rq.research_eligible(assumed))
        self.assertFalse(rq.implementation_eligible(assumed, fx.T0))
        self.assertFalse(rq.research_eligible(dataclasses.replace(self.req, state=R.REJECTED)))


if __name__ == '__main__':
    unittest.main()
