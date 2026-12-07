"""WP-P05-07b intake through the facade (INT-02..07; HG-02, HG-08): the intent model, requirements and the interview
recorded through the core, readiness computed from stored records, the HG-02 baseline freeze and the HG-08 reopen,
the `intake.*` and `baseline.*` topics, the Markdown views, the stores and the CLI. Synthetic, offline; both stores."""
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import contract_fixtures as cf                                                            # noqa: E402
import test_design_workflow as tdw                                                        # noqa: E402
from test_sqlite_store import temp_db                                                     # noqa: E402
from mtac.communication.topics import core_registry                                       # noqa: E402
from mtac.core import design_workflow as dw                                               # noqa: E402
from mtac.core import intake_views as iviews                                              # noqa: E402
from mtac.core import intake_workflow as iw                                               # noqa: E402
from mtac.core.facade import CoreFacade                                                   # noqa: E402
from mtac.domain import baseline as bl                                                    # noqa: E402
from mtac.domain import business as ba                                                    # noqa: E402
from mtac.domain import interview as iv                                                   # noqa: E402
from mtac.domain import product as pd                                                     # noqa: E402
from mtac.domain.brief import Brief, BriefSource, SourceKind, SourceSpan                  # noqa: E402
from mtac.domain.common import Actor, ActorKind, DomainError, canonical_hash                              # noqa: E402
from mtac.domain.intent import (Dimension, IntentItem, IntentKind, IntentModel, Uncertainty,  # noqa: E402
                                model_canonical)
from mtac.domain.project import ProjectState as PS                                        # noqa: E402
from mtac.domain.requirement import RequirementState as R                                 # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore                                  # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                  # noqa: E402
from mtac.ports.messages import (Command, ContractError, ErrorClass, Query, ResultStatus as RS,  # noqa: E402
                                 thaw_json)
from mtac.shells import cli                                                               # noqa: E402

P, NOW, OWNER, AGENT = tdw.P, tdw.NOW, tdw.OWNER, tdw.AGENT
C_OWNER, C_READER, C_AGENT, C_OTHER, C_STATE = tdw.C_OWNER, tdw.C_READER, tdw.C_AGENT, tdw.C_OTHER, tdw.C_STATE
STATEMENT = 'A room cannot be booked twice for the same slot.'
CTX = cf.sha(b'outcome context')


def model(project=P, facets=None, inferred=False):
    """The demo intent model; `facets` adds a conflicting facet pair, `inferred` an INFERRED item."""
    m = cf.demo_model(project)
    if facets:
        brief = m.brief
        m = IntentModel(brief, tuple(i if i.id != 'i-staff' else IntentItem(
            i.project_id, i.id, i.dimension, i.kind, i.statement, i.spans, facets=(('platform', facets[1]),))
            for i in m.items))
        m = IntentModel(brief, tuple(i if i.id != 'i-booking' else IntentItem(
            i.project_id, i.id, i.dimension, i.kind, i.statement, i.spans, facets=(('platform', facets[0]),))
            for i in m.items))
    if inferred:
        span = m.items[0].spans
        m = m.add(IntentItem(project, 'i-guess', Dimension.IMPLICIT_NEEDS, IntentKind.INFERRED,
                             'Staff may want reminders', span, 'Front desks are busy', ('No reminders',),
                             Uncertainty.HIGH))
    return m


def question(qid='q-outcome', tier='Q1', topic='business.outcome', ctx=CTX, project=P, **kw):
    body = {'project_id': project, 'id': qid, 'tier': tier, 'topic': topic, 'text': 'What outcome matters most?',
            'context_hash': ctx, 'requirement_ids': [], 'options': []}
    body.update(kw)
    return body


def store(make=MemoryStore):
    s = make()
    for p in (P, 'other'):
        s.register_project(p)
    return s


class Base:
    def tx(self, fn, *args, **kw):
        with self.s.transaction() as tx:
            return fn(*args, tx=tx, **kw)

    def reason(self, fn, *args, **kw):
        with self.assertRaises(DomainError) as cm:
            self.tx(fn, *args, **kw)
        return cm.exception.reason

    def set_state(self, to):
        with self.s.transaction() as tx:
            tx.set_project_state(P, to)

    def intake(self, m=None):
        """Intent model, the approved requirement and the answered business-outcome question."""
        m = m or model()
        self.tx(iw.record_intent, OWNER, P, model_canonical(m))
        self.tx(iw.record_requirement, OWNER, P, 'r-booking', STATEMENT, m.content_hash, ('i-booking',))
        self.tx(iw.decide_requirement, OWNER, P, 'r-booking', 'CONFIRMED', expected_revision=0, ref='TEST-DECIDE')
        self.tx(iw.decide_requirement, OWNER, P, 'r-booking', 'APPROVED', expected_revision=1, ref='TEST-DECIDE')
        self.tx(iw.record_question, OWNER, P, question())
        self.tx(iw.record_answer, OWNER, P, 'q-outcome', 'No double bookings', ref='TEST-HG02')
        return m

    def brd_prd(self, m):
        dw_rec = lambda kind, body: self.tx(dw.record, OWNER, P, kind, body)               # noqa: E731
        dw_ok = lambda kind, rid: self.tx(dw.approve, OWNER, P, kind, rid, expected_revision=0, ref='TEST-HG02',
                                          now=NOW)                                      # noqa: E731
        dw_rec('brd', ba.brd_canonical(tdw.draft_brd(m)))
        (brd,) = dw_ok('brd', 'brd-main')
        dw_rec('prd', pd.prd_canonical(tdw.draft_prd(brd)))
        dw_ok('prd', 'prd-main')


# --- the intake service -------------------------------------------------------------------------------------------
class ServiceTests(Base, unittest.TestCase):
    def setUp(self):
        self.s = store()

    def test_the_intake_chain_freezes_the_same_baseline_as_the_trusted_fixtures(self):
        m = self.intake()
        with self.s.read() as r:
            (req,) = r.requirements(P)
            self.assertEqual((req.state, req.version, req.revision, req.content_hash),
                             (R.APPROVED, 1, 2, cf.demo_requirement(P).content_hash))
            self.assertEqual(r.intent_model(P, m.content_hash), m)
            self.assertEqual([a.value for a in r.answers(P)], ['No double bookings'])
            self.assertTrue(iw.readiness(r, P, m).ready)
        self.brd_prd(m)
        entry = self.tx(iw.freeze, OWNER, P, 'prd-main', ref=cf.DESIGN_REF, now=NOW)
        self.assertEqual(entry.content_hash, cf.demo_baseline(P).content_hash)
        with self.s.read() as r:
            self.assertEqual(r.active_baseline(P), entry)
        out = self.tx(dw.transition, OWNER, P, PS.DESIGN, ref='TEST-HG02')
        self.assertEqual(out, (PS.DISCOVERY, PS.DESIGN, 'HG-02'))

    def test_intake_is_open_only_in_discovery_without_an_active_baseline(self):
        m = self.intake()
        calls = (lambda: (iw.record_intent, OWNER, P, model_canonical(model(inferred=True))),
                 lambda: (iw.record_requirement, OWNER, P, 'r-new', 'Another', m.content_hash, ('i-staff',)),
                 lambda: (iw.decide_requirement, OWNER, P, 'r-booking', 'DEFERRED'),
                 lambda: (iw.record_question, OWNER, P, question('q-new')),
                 lambda: (iw.record_answer, OWNER, P, 'q-new', 'x'),
                 lambda: (iw.freeze, OWNER, P, 'prd-main'))
        kw = ({}, {}, {'expected_revision': 2, 'ref': 'TEST-DECIDE'}, {}, {'ref': 'TEST-HG02'},
              {'ref': 'TEST-HG02', 'now': NOW})
        for state in (PS.DESIGN, PS.APPROVED):
            self.set_state(state)
            for c, k in zip(calls, kw):
                self.assertEqual(self.reason(*c(), **k), 'phase_closed', (state, c()[0].__name__))
        self.set_state(PS.DISCOVERY)
        self.brd_prd(m)
        self.tx(iw.freeze, OWNER, P, 'prd-main', ref='TEST-HG02', now=NOW)
        for c, k in zip(calls, kw):
            self.assertEqual(self.reason(*c(), **k), 'baseline_active', c()[0].__name__)
        self.tx(iw.reopen, OWNER, P, change_ref='TEST-HG08', reason='scope change', now=NOW)
        self.tx(iw.record_question, OWNER, P, question('q-new'))      # open again after the reopen

    def test_only_the_owner_records_intake(self):
        m = self.intake()
        for actor in (AGENT, tdw.SYSTEM, None):
            self.assertEqual(self.reason(iw.record_intent, actor, P, model_canonical(model(inferred=True))),
                             'owner_required')
            self.assertEqual(self.reason(iw.record_question, actor, P, question('q-x')), 'owner_required')
            self.assertEqual(self.reason(iw.record_requirement, actor, P, 'r-x', 'x', m.content_hash,
                                         ('i-staff',)), 'owner_required')
            self.assertEqual(self.reason(iw.decide_requirement, actor, P, 'r-booking', 'DEFERRED',
                                         expected_revision=2, ref='TEST-DECIDE'), 'owner_required')
            self.assertEqual(self.reason(iw.record_answer, actor, P, 'q-outcome', 'x', ref='TEST-HG02'),
                             'owner_required')
            self.assertEqual(self.reason(iw.freeze, actor, P, 'prd-main', ref='TEST-HG02', now=NOW),
                             'owner_required')
            self.assertEqual(self.reason(iw.reopen, actor, P, change_ref='TEST-HG08', reason='x', now=NOW),
                             'owner_required')

    def test_intent_model_refusals(self):
        m = model()
        self.tx(iw.record_intent, OWNER, P, model_canonical(m))
        self.assertEqual(self.reason(iw.record_intent, OWNER, P, model_canonical(m)), 'no_change')
        self.assertEqual(self.reason(iw.record_intent, OWNER, P, model_canonical(model('other'))), 'cross_project')
        self.assertEqual(self.reason(iw.record_intent, OWNER, P, {'project_id': P}), 'malformed_intent_model')
        body = model_canonical(model(inferred=True))
        body['items'][2][6] = []                                   # an inference without an alternative
        self.assertEqual(self.reason(iw.record_intent, OWNER, P, body), 'inference_needs_alternative')
        with self.s.read() as r:
            self.assertIsNone(r.intent_model(P, model(inferred=True).content_hash))

    def test_requirements_trace_to_the_named_intent_model(self):
        m = model(inferred=True)
        h = m.content_hash
        self.assertEqual(self.reason(iw.record_requirement, OWNER, P, 'r-a', 'x', h, ('i-booking',)),
                         'intent_model_missing')
        self.tx(iw.record_intent, OWNER, P, model_canonical(m))
        for ids, why in (((), 'requirement_needs_intent_trace'), (('i-booking', 'i-booking'),
                                                                   'requirement_needs_intent_trace'),
                         (('i-none',), 'unknown_intent_item')):
            self.assertEqual(self.reason(iw.record_requirement, OWNER, P, 'r-a', 'x', h, ids), why)
        a = self.tx(iw.record_requirement, OWNER, P, 'r-a', 'Book rooms', h, ('i-booking',))
        b = self.tx(iw.record_requirement, OWNER, P, 'r-b', 'Remind staff', h, ('i-booking', 'i-guess'))
        self.assertEqual((a.state, b.state, a.version, a.revision), (R.CAPTURED, R.INFERRED, 1, 0))
        self.assertEqual(self.reason(iw.record_requirement, OWNER, P, 'r-a', 'Book rooms', h, ('i-booking',)),
                         'no_change')
        self.tx(iw.decide_requirement, OWNER, P, 'r-a', 'CONFIRMED', expected_revision=0, ref='TEST-DECIDE')
        a2 = self.tx(iw.record_requirement, OWNER, P, 'r-a', 'Book rooms by slot', h, ('i-booking', 'i-staff'))
        self.assertEqual((a2.state, a2.version, a2.revision, a2.confirmation_ref), (R.CAPTURED, 2, 2, None))
        self.tx(iw.decide_requirement, OWNER, P, 'r-b', 'CONFLICTED', expected_revision=0, ref='TEST-DECIDE',
                conflict_id='cf-1')
        self.assertEqual(self.reason(iw.record_requirement, OWNER, P, 'r-b', 'other', h, ('i-booking',)),
                         'resolve_conflict_first')
        with self.s.read() as r:
            self.assertEqual([(q.id, q.version, q.revision) for q in r.requirements(P)],
                             [('r-a', 2, 2), ('r-b', 1, 1)])

    def test_requirement_decisions(self):
        m = model()
        self.tx(iw.record_intent, OWNER, P, model_canonical(m))
        self.tx(iw.record_requirement, OWNER, P, 'r-a', 'Book rooms', m.content_hash, ('i-booking',))
        cases = (('r-none', 'CONFIRMED', 0, {}, 'unknown_record'),
                 ('r-a', 'INFERRED', 0, {}, 'invalid_state'),
                 ('r-a', 'CONFIRMED', 5, {}, 'stale_revision'),
                 ('r-a', 'SUPERSEDED', 0, {}, 'undeclared_transition'),
                 ('r-a', 'CONFLICTED', 0, {}, 'invalid_id'))
        for rid, to, rev, kw, why in cases:
            self.assertEqual(self.reason(iw.decide_requirement, OWNER, P, rid, to, expected_revision=rev,
                                         ref='TEST-DECIDE', **kw), why, (rid, to))
        req, frm = self.tx(iw.decide_requirement, OWNER, P, 'r-a', 'DEFERRED', expected_revision=0,
                           ref='TEST-DECIDE')
        self.assertEqual((req.state, frm, req.revision), (R.DEFERRED, R.CAPTURED, 1))
        req, frm = self.tx(iw.decide_requirement, OWNER, P, 'r-a', 'CAPTURED', expected_revision=1,
                           ref='TEST-DECIDE')
        self.assertEqual((req.state, frm), (R.CAPTURED, R.DEFERRED))
        with self.s.read() as r:
            self.assertEqual(r.requirements(P), (req,))

    def test_questions_are_write_once_and_checked(self):
        q = self.tx(iw.record_question, OWNER, P, question())
        self.assertEqual((q.tier, q.topic), (iv.Tier.Q1, 'business.outcome'))
        cases = ((question(), 'duplicate_question'), (question(project='other'), 'cross_project'),
                 (question('q-b', tier='Q9'), 'malformed_question'), (question('q-b', options='x'),
                                                                      'malformed_question'),
                 (question('q-b', requirement_ids='r'), 'malformed_question'),
                 (question('q-b', options=['']), 'invalid_text'), ({'id': 'q-b'}, 'malformed_question'),
                 (question('q-b', tier='Q2'), 'architecture_question_needs_options'),
                 (question('q-b', ctx='x'), 'invalid_hash'))
        for body, why in cases:
            self.assertEqual(self.reason(iw.record_question, OWNER, P, body), why, body)
        q2 = self.tx(iw.record_question, OWNER, P, question('q-arch', tier='Q2', topic='arch.store',
                                                            options=['SQLite', 'Files'], requirement_ids=['r-a']))
        self.assertEqual((q2.options, q2.requirement_ids), (('SQLite', 'Files'), ('r-a',)))
        with self.s.read() as r:
            self.assertEqual(r.questions(P), (q2, q))

    def test_answers_bind_to_their_question_once(self):
        self.tx(iw.record_question, OWNER, P, question())
        self.assertEqual(self.reason(iw.record_answer, OWNER, P, 'q-none', 'x', ref='TEST-HG02'), 'unknown_record')
        a = self.tx(iw.record_answer, OWNER, P, 'q-outcome', 'No double bookings', ref='TEST-HG02')
        self.assertEqual((a.topic, a.context_hash, a.answered_by), ('business.outcome', CTX, OWNER))
        self.assertEqual(self.reason(iw.record_answer, OWNER, P, 'q-outcome', 'Other', ref='TEST-HG02'),
                         'already_answered')
        self.assertEqual(self.reason(iw.record_answer, OWNER, P, 'q-outcome', ' ', ref='TEST-HG02'),
                         'already_answered')
        self.tx(iw.record_question, OWNER, P, question('q-b', topic='data.retention', tier='Q0'))
        self.assertEqual(self.reason(iw.record_answer, OWNER, P, 'q-b', ' ', ref='TEST-HG02'), 'invalid_text')
        self.assertEqual(self.reason(iw.record_answer, OWNER, P, 'q-b', 'x', ref=''), 'invalid_ref')

    def test_readiness_is_computed_from_the_stored_records(self):
        with self.s.read() as r:
            rep = iw.readiness(r, P)
        self.assertEqual(iw.findings(rep), (('baseline', 'business_outcome_not_answered'),
                                            ('baseline', 'no_requirements')))
        m = model(facets=('windows', 'linux'))
        self.tx(iw.record_intent, OWNER, P, model_canonical(m))
        self.tx(iw.record_requirement, OWNER, P, 'r-b', 'x', m.content_hash, ('i-booking',))
        self.tx(iw.record_requirement, OWNER, P, 'r-a', 'y', m.content_hash, ('i-staff',))
        self.tx(iw.record_question, OWNER, P, question('q-sec', tier='Q0', topic='data.retention'))
        self.tx(iw.record_question, OWNER, P, question())
        with self.s.read() as r:
            (c,) = iw.conflicts(m)
            self.assertEqual(c.key, 'platform')
            self.assertEqual(iw.findings(iw.readiness(r, P, m)), (
                ('baseline', 'business_outcome_not_answered'), (c.id, 'unresolved_conflicts'),
                ('q-outcome', 'open_mandatory_questions'), ('q-sec', 'open_mandatory_questions'),
                ('r-a', 'not_approved'), ('r-b', 'not_approved')))
            self.assertNotIn('unresolved_conflicts', [f[1] for f in iw.findings(iw.readiness(r, P))])
        self.assertEqual(iw.conflicts(model()), ())

    def test_the_freeze_lists_every_reason_it_is_not_ready(self):
        m = model(facets=('windows', 'linux'))
        self.tx(iw.record_intent, OWNER, P, model_canonical(m))
        self.tx(iw.record_requirement, OWNER, P, 'r-booking', STATEMENT, m.content_hash, ('i-booking',))
        for to, rev in (('CONFIRMED', 0), ('APPROVED', 1)):
            self.tx(iw.decide_requirement, OWNER, P, 'r-booking', to, expected_revision=rev, ref='TEST-DECIDE')
        self.brd_prd(m)
        with self.assertRaises(DomainError) as cm:
            self.tx(iw.freeze, OWNER, P, 'prd-main', ref='TEST-HG02', now=NOW)
        (c,) = iw.conflicts(m)
        self.assertEqual(cm.exception.reason, 'baseline_not_ready')
        self.assertEqual(cm.exception.subject, 'business_outcome_not_answered')
        self.assertEqual(cm.exception.findings, (('baseline', 'business_outcome_not_answered'),
                                                 (c.id, 'unresolved_conflicts')))
        with self.s.read() as r:
            self.assertEqual(r.baselines(P), ())

    def test_the_freeze_needs_the_prd_chain(self):
        m = self.intake()
        self.assertEqual(self.reason(iw.freeze, OWNER, P, 'prd-main', ref='TEST-HG02', now=NOW), 'unknown_record')
        with self.s.transaction() as tx:                     # a PRD whose BRD is not recorded
            tx.put_product_definition(tdw.draft_prd(tdw.draft_brd(m)))
        self.assertEqual(self.reason(iw.freeze, OWNER, P, 'prd-main', ref='TEST-HG02', now=NOW), 'brd_missing')
        other = model(inferred=True)
        with self.s.transaction() as tx:                     # a BRD whose intent model is not recorded
            tx.put_business_analysis(tdw.draft_brd(other))
        self.assertEqual(self.reason(iw.freeze, OWNER, P, 'prd-main', ref='TEST-HG02', now=NOW),
                         'intent_model_missing')
        with self.s.read() as r:
            self.assertRaises(DomainError, iw.chain, r, P, 'prd-none')

    def test_the_freeze_needs_an_approved_brd_and_prd(self):
        m = self.intake()
        self.tx(dw.record, OWNER, P, 'brd', ba.brd_canonical(tdw.draft_brd(m)))
        self.tx(dw.record, OWNER, P, 'prd', pd.prd_canonical(tdw.draft_prd(tdw.draft_brd(m))))
        self.assertEqual(self.reason(iw.freeze, OWNER, P, 'prd-main', ref='TEST-HG02', now=NOW),
                         'brd_not_approved')

    def test_reopen(self):
        self.assertEqual(self.reason(iw.reopen, OWNER, P, change_ref='TEST-HG08', reason='x', now=NOW),
                         'no_active_baseline')
        m = self.intake()
        self.brd_prd(m)
        self.tx(iw.freeze, OWNER, P, 'prd-main', ref='TEST-HG02', now=NOW)
        self.tx(dw.transition, OWNER, P, PS.DESIGN, ref='TEST-HG02')
        for state in (PS.APPROVED, PS.DEVELOPMENT, PS.RELEASED):
            self.set_state(state)
            self.assertEqual(self.reason(iw.reopen, OWNER, P, change_ref='TEST-HG08', reason='x', now=NOW),
                             'phase_closed', state)
        self.set_state(PS.DESIGN)
        self.assertEqual(self.reason(dw.transition, OWNER, P, PS.DISCOVERY, ref='TEST-HG08'), 'baseline_active')
        entry = self.tx(iw.reopen, OWNER, P, change_ref='TEST-HG08', reason='scope change', now=NOW)
        self.assertEqual((entry.seq, entry.reopens, entry.change_ref), (2, 1, 'TEST-HG08'))
        self.assertEqual(self.reason(iw.reopen, OWNER, P, change_ref='TEST-HG08', reason='x', now=NOW),
                         'no_active_baseline')
        self.tx(dw.transition, OWNER, P, PS.DISCOVERY, ref='TEST-HG08')
        self.tx(iw.decide_requirement, OWNER, P, 'r-booking', 'DEFERRED', expected_revision=2, ref='TEST-DECIDE')
        with self.s.read() as r:
            self.assertFalse(iw.readiness(r, P, m).ready)
        self.tx(iw.decide_requirement, OWNER, P, 'r-booking', 'CAPTURED', expected_revision=3, ref='TEST-DECIDE')
        for to, rev in (('CONFIRMED', 4), ('APPROVED', 5)):
            self.tx(iw.decide_requirement, OWNER, P, 'r-booking', to, expected_revision=rev, ref='TEST-DECIDE')
        entry = self.tx(iw.freeze, OWNER, P, 'prd-main', ref='TEST-HG02', now=NOW)
        self.assertEqual(entry.seq, 3)

    def test_findings_split_each_listed_id(self):
        rep = iv.BaselineReport(False, ('not_approved:r-b,r-a', 'no_requirements'))
        self.assertEqual(iw.findings(rep), (('baseline', 'no_requirements'), ('r-a', 'not_approved'),
                                            ('r-b', 'not_approved')))
        self.assertEqual(iw.findings(iv.BaselineReport(True, ())), ())


# --- the interview records in both stores ---------------------------------------------------------------------------
class InterviewStoreTests(Base):
    def make_store(self):
        return MemoryStore()

    def setUp(self):
        self.s = store(self.make_store)
        self.q = iv.question_from_canonical(question())
        self.a = iv.Answer(P, 'q-outcome', 'business.outcome', CTX, 'No double bookings', OWNER, 'TEST-HG02')

    def put(self, method, rec):
        with self.s.transaction() as tx:
            getattr(tx, method)(rec)

    def refused(self, method, rec):
        with self.assertRaises(ContractError) as cm:
            self.put(method, rec)
        return cm.exception.reason

    def test_round_trip_and_order(self):
        q2 = iv.question_from_canonical(question('q-a', tier='Q2', topic='arch', options=['a', 'b'],
                                                 requirement_ids=['r-1']))
        self.put('put_question', self.q)
        self.put('put_question', q2)
        self.put('put_answer', self.a)
        with self.s.read() as r:
            self.assertEqual(r.questions(P), (q2, self.q))
            self.assertEqual(r.answers(P), (self.a,))
            self.assertEqual((r.questions('other'), r.answers('other')), ((), ()))

    def test_write_once_and_bound_to_the_question(self):
        self.assertEqual(self.refused('put_question', object()), 'not_a_question')
        self.assertEqual(self.refused('put_answer', object()), 'not_an_answer')
        self.assertEqual(self.refused('put_question', iv.question_from_canonical(question(project='nope'))),
                         'unknown_project')
        self.assertEqual(self.refused('put_answer', self.a), 'answer_write_rejected')   # no question yet
        self.put('put_question', self.q)
        self.assertEqual(self.refused('put_question', self.q), 'question_write_rejected')
        other_topic = iv.question_from_canonical(question(topic='business.other', ctx=cf.sha(b'other')))
        self.assertEqual(self.refused('put_question', other_topic), 'question_write_rejected')   # same id
        for wrong in (iv.Answer(P, 'q-outcome', 'other.topic', CTX, 'x', OWNER, 'TEST-HG02'),
                      iv.Answer(P, 'q-outcome', 'business.outcome', cf.sha(b'x'), 'x', OWNER, 'TEST-HG02'),
                      iv.Answer('other', 'q-outcome', 'business.outcome', CTX, 'x', OWNER, 'TEST-HG02')):
            self.assertEqual(self.refused('put_answer', wrong), 'answer_write_rejected')
        self.put('put_answer', self.a)
        self.assertEqual(self.refused('put_answer', self.a), 'answer_write_rejected')
        second = iv.Answer(P, 'q-outcome', 'business.outcome', CTX, 'Another answer', OWNER, 'TEST-HG02')
        self.assertEqual(self.refused('put_answer', second), 'answer_write_rejected')    # one per question

    def test_a_read_transaction_cannot_write(self):
        with self.s.read() as r:
            self.assertRaises(ContractError, r.put_question, self.q)
            self.assertRaises(ContractError, r.put_answer, self.a)


class MemoryInterviewStore(InterviewStoreTests, unittest.TestCase):
    pass


class SQLiteInterviewStore(InterviewStoreTests, unittest.TestCase):
    def make_store(self):
        self.path = temp_db(self)
        s = SQLiteStore(self.path)
        self.addCleanup(s.close)
        return s

    def test_rows_survive_a_restart_and_are_append_only(self):
        self.put('put_question', self.q)
        self.put('put_answer', self.a)
        self.s.close()
        s = SQLiteStore(self.path)
        self.addCleanup(s.close)
        with s.read() as r:
            self.assertEqual((r.questions(P), r.answers(P)), ((self.q,), (self.a,)))
        with s.transaction() as tx:
            for sql in ("UPDATE interview_question SET topic='x'", 'DELETE FROM interview_answer'):
                self.assertRaises(sqlite3.DatabaseError, tx._c.execute, sql)

    def test_altered_rows_are_detected(self):
        self.put('put_question', self.q)
        self.put('put_answer', self.a)
        with self.s.transaction() as tx:
            tx._c.execute('DROP TRIGGER interview_question_write_once_u')
            tx._c.execute('DROP TRIGGER interview_answer_write_once_u')
            tx._c.execute("UPDATE interview_question SET body_json=json_set(body_json,'$.text','Changed?')")
            tx._c.execute("UPDATE interview_answer SET body_json=json_set(body_json,'$.value','Changed')")
        with self.s.read() as r:
            self.assertRaises(ContractError, r.questions, P)
            self.assertRaises(ContractError, r.answers, P)


# --- the facade topics --------------------------------------------------------------------------------------------
class FacadeTests(Base):
    def make_store(self):
        return MemoryStore()

    def setUp(self):
        self.s = store(self.make_store)
        self.n = 0
        self.core = CoreFacade(core_registry(), self.s, lambda: NOW, self.uuid, C_STATE, lambda: 'c' * 64)
        self.m = model()

    uuid = tdw.FacadeTests.uuid
    rev = tdw.FacadeTests.rev
    cmd = tdw.FacadeTests.cmd
    ok = tdw.FacadeTests.ok
    refused = tdw.FacadeTests.refused
    query = tdw.FacadeTests.query
    events = tdw.FacadeTests.events

    def q(self, topic, caller=C_OWNER, **payload):
        res = self.query(topic, caller, **payload)
        self.assertEqual(res.status, RS.SUCCEEDED, (topic, res.error))
        return thaw_json(res.result)

    def facade_intake(self):
        h = self.m.content_hash
        out = [self.ok('intake.intent', model=model_canonical(self.m)),
               self.ok('intake.requirement', requirement_id='r-booking', statement=STATEMENT, intent_hash=h,
                       intent_ids=['i-booking']),
               self.ok('intake.decide', requirement_id='r-booking', to='CONFIRMED', requirement_revision=0,
                       decision_ref='TEST-DECIDE'),
               self.ok('intake.decide', requirement_id='r-booking', to='APPROVED', requirement_revision=1,
                       decision_ref='TEST-DECIDE'),
               self.ok('intake.question', question=question()),
               self.ok('intake.answer', question_id='q-outcome', value='No double bookings', answer_ref='TEST-HG02')]
        self.ok('design.record', kind='brd', record=ba.brd_canonical(tdw.draft_brd(self.m)))
        self.ok('design.approve', kind='brd', record_id='brd-main', record_revision=0, approval_ref='TEST-HG02')
        with self.s.read() as r:
            brd = r.business_analyses(P)[0]
        self.ok('design.record', kind='prd', record=pd.prd_canonical(tdw.draft_prd(brd)))
        self.ok('design.approve', kind='prd', record_id='prd-main', record_revision=0, approval_ref='TEST-HG02')
        return out

    def test_intake_to_hg02_end_to_end(self):
        status = self.q('intake.status', C_READER)
        self.assertEqual((status['ready'], status['conflicts_checked'], status['baseline'], status['project_state']),
                         (False, False, None, 'DISCOVERY'))
        out = self.facade_intake()
        self.assertEqual(out[0], {'content_hash': self.m.content_hash, 'items': 2, 'sources': 1})
        self.assertEqual(out[1]['state'], 'CAPTURED')
        self.assertEqual((out[3]['state'], out[3]['from_state'], out[3]['revision']), ('APPROVED', 'CONFIRMED', 2))
        self.assertEqual(out[4], {'question_id': 'q-outcome', 'tier': 'Q1', 'content_hash': canonical_hash(
            iv.question_canonical(iv.question_from_canonical(question())))})
        self.assertEqual(out[5]['content_hash'], canonical_hash(iv.answer_canonical(iv.Answer(
            P, 'q-outcome', 'business.outcome', CTX, 'No double bookings', Actor(ActorKind.OWNER, 'owner'),
            'TEST-HG02'))))
        status = self.q('intake.status', C_READER, prd_id='prd-main')
        self.assertEqual((status['ready'], status['findings'], status['conflicts_checked'], status['ask']),
                         (True, [], True, []))
        self.assertEqual(status['requirements'], [{'requirement_id': 'r-booking', 'version': 1, 'revision': 2,
                                                   'state': 'APPROVED'}])
        fz = self.ok('baseline.freeze', prd_id='prd-main', approval_ref=cf.DESIGN_REF)
        self.assertEqual(fz, {'kind': 'FREEZE', 'seq': 1, 'content_hash': cf.demo_baseline(P).content_hash})
        self.ok('project.transition', to='DESIGN', approval_ref='TEST-HG02')
        status = self.q('intake.status', C_READER)
        self.assertEqual((status['baseline'], status['baseline_entries'], status['project_state']),
                         ({'seq': 1, 'content_hash': fz['content_hash']}, 1, 'DESIGN'))
        kinds = [e['kind'] for e in self.events('intake.changed')]
        self.assertEqual(kinds, ['intent', 'requirement', 'requirement', 'requirement', 'question', 'answer'])
        ev = self.events('intake.changed')
        self.assertEqual(ev[0], {'kind': 'intent', 'record_id': None, 'version': None, 'state': None,
                                 'content_hash': self.m.content_hash})
        self.assertEqual(ev[3], {'kind': 'requirement', 'record_id': 'r-booking', 'version': 1, 'state': 'APPROVED',
                                 'content_hash': out[3]['content_hash']})
        self.assertEqual((ev[4]['record_id'], ev[4]['content_hash']), ('q-outcome', out[4]['content_hash']))
        self.assertEqual((ev[5]['record_id'], ev[5]['content_hash']), ('q-outcome', out[5]['content_hash']))
        self.assertEqual(self.events('baseline.changed'), [{'kind': 'FREEZE', 'seq': 1,
                                                            'content_hash': fz['content_hash'],
                                                            'ref': cf.DESIGN_REF}])
        self.assertEqual([e['to_state'] for e in self.events('project.state_changed')], ['DESIGN'])

    def test_reopen_and_back_to_discovery(self):
        self.facade_intake()
        self.ok('baseline.freeze', prd_id='prd-main', approval_ref='TEST-HG02')
        self.ok('project.transition', to='DESIGN', approval_ref='TEST-HG02')
        self.assertEqual(self.refused('intake.question', question=question('q-new')), 'contract.phase_closed')
        out = self.ok('baseline.reopen', change_ref='TEST-HG08', reason='The owner adds a requirement')
        self.assertEqual((out['kind'], out['seq']), ('REOPEN', 2))
        self.assertEqual(self.events('baseline.changed')[-1]['ref'], 'TEST-HG08')
        self.ok('project.transition', to='DISCOVERY', approval_ref='TEST-HG08')
        self.ok('intake.question', question=question('q-new'))
        self.assertEqual(self.q('intake.status')['baseline'], None)

    def test_a_blocked_freeze_lists_every_finding(self):
        self.ok('intake.intent', model=model_canonical(self.m))
        self.ok('intake.requirement', requirement_id='r-a', statement='x', intent_hash=self.m.content_hash,
                intent_ids=['i-booking'])
        self.ok('intake.question', question=question())
        self.ok('design.record', kind='brd', record=ba.brd_canonical(tdw.draft_brd(self.m)))
        self.ok('design.record', kind='prd', record=pd.prd_canonical(tdw.draft_prd(tdw.draft_brd(self.m))))
        res = self.cmd('baseline.freeze', prd_id='prd-main', approval_ref='TEST-HG02')
        self.assertEqual((res.status, res.error.code, res.error.error_class),
                         (RS.REJECTED, 'contract.baseline_not_ready', ErrorClass.BLOCKED))
        self.assertEqual(res.error.details, (('baseline', 'business_outcome_not_answered'),
                                             ('q-outcome', 'open_mandatory_questions'), ('r-a', 'not_approved')))
        status = self.q('intake.status', prd_id='prd-main')
        self.assertEqual(status['findings'], [{'subject': s, 'reason': w} for s, w in res.error.details])
        self.assertEqual((status['ask'], status['blocked_requirements']), (['q-outcome'], []))
        self.assertEqual(self.events('baseline.changed'), [])

    def test_refusals_reach_the_caller_and_write_nothing(self):
        before = self.rev()
        cases = (('intake.intent', {'model': {'project_id': P}}, 'contract.malformed_intent_model'),
                 ('intake.requirement', {'requirement_id': 'r-a', 'statement': 'x', 'intent_hash': '0' * 64,
                                         'intent_ids': ['i-booking']}, 'contract.intent_model_missing'),
                 ('intake.requirement', {'requirement_id': 'r-a', 'statement': 'x', 'intent_hash': '0' * 64,
                                         'intent_ids': ['i-booking'], 'extra': 1}, 'payload.payload_unknown_field'),
                 ('intake.decide', {'requirement_id': 'r-a', 'to': 'CONFIRMED', 'requirement_revision': 0,
                                    'decision_ref': 'TEST-DECIDE'}, 'contract.unknown_record'),
                 ('intake.decide', {'requirement_id': 'r-a', 'to': 'INFERRED', 'requirement_revision': 0,
                                    'decision_ref': 'TEST-DECIDE'}, 'payload.payload_enum'),
                 ('intake.question', {'question': question(tier='Q9')}, 'contract.malformed_question'),
                 ('intake.answer', {'question_id': 'q-x', 'value': 'x', 'answer_ref': 'TEST-HG02'},
                  'contract.unknown_record'),
                 ('baseline.freeze', {'prd_id': 'prd-main', 'approval_ref': 'TEST-HG02'},
                  'contract.unknown_record'),
                 ('baseline.reopen', {'change_ref': 'TEST-HG08', 'reason': 'x'}, 'contract.no_active_baseline'))
        for topic, payload, code in cases:
            self.assertEqual(self.refused(topic, **payload), code, topic)
        self.assertEqual(self.rev(), before)
        self.assertEqual(self.events('intake.changed'), [])

    def test_who_may_call_each_topic(self):
        for topic, payload in (('intake.intent', {'model': model_canonical(self.m)}),
                               ('baseline.reopen', {'change_ref': 'TEST-HG08', 'reason': 'x'}),
                               ('intake.answer', {'question_id': 'q-x', 'value': 'x', 'answer_ref': 'TEST-HG02'})):
            for caller in (C_READER, C_AGENT, C_OTHER):
                self.assertEqual(self.refused(topic, caller, **payload), 'auth.denied', (topic, caller.principal))
        for caller in (C_AGENT, C_OTHER):
            for topic, payload in (('intake.status', {}), ('intake.view', {'kind': 'requirements'})):
                self.assertEqual(self.query(topic, caller, **payload).error.code, 'auth.denied')
        self.ok('intake.intent', model=model_canonical(self.m))
        with self.s.read() as r:
            self.assertIsNone(r.intent_model('other', self.m.content_hash))

    def test_retry_replays_the_receipt(self):
        first = self.cmd('intake.intent', key='k-same', model=model_canonical(self.m))
        with self.s.read() as r:
            rev = r.project_revision(P)
        payload = {'model': model_canonical(self.m), 'expected_revision': rev - 1, 'idempotency_key': 'k-same'}
        again = self.core.dispatch(Command('intake.intent', 1, self.uuid(), self.uuid(), C_OWNER, P, payload,
                                           rev - 1, 'k-same'))
        self.assertEqual((again.status, again.receipt_id, thaw_json(again.result)),
                         (RS.SUCCEEDED, first.receipt_id, thaw_json(first.result)))
        self.assertEqual(len(self.events('intake.changed')), 1)

    def test_views(self):
        self.facade_intake()
        self.ok('baseline.freeze', prd_id='prd-main', approval_ref='TEST-HG02')
        v = self.q('intake.view', C_READER, kind='intent', intent_hash=self.m.content_hash)
        self.assertEqual(v['kind'], 'intent')
        self.assertIn('# Intent model', v['markdown'])
        self.assertIn('| i-booking | DIM-05 | EXPLICIT |', v['markdown'])
        self.assertIn('| r-booking | 1 (rev 2) | APPROVED |', self.q('intake.view', kind='requirements')['markdown'])
        md = self.q('intake.view', kind='interview')['markdown']
        self.assertIn('| q-outcome | Q1 | business.outcome |', md)
        self.assertIn('No double bookings', md)
        self.assertIn('- ready', md)
        md = self.q('intake.view', kind='baseline')['markdown']
        self.assertIn('- **Active:** seq 1', md)
        self.assertIn('| 1 | FREEZE | TEST-HG02 |', md)
        for payload in ({'kind': 'intent'}, {'kind': 'intent', 'intent_hash': '0' * 64}):
            self.assertEqual(self.query('intake.view', **payload).error.code, 'intake.not_found')
        res = self.query('intake.status', prd_id='prd-none')
        self.assertEqual(res.error.code, 'intake.unknown_record')

    def test_the_intent_view_shows_conflicts(self):
        m = model(facets=('windows', 'linux'))
        self.ok('intake.intent', model=model_canonical(m))
        md = self.q('intake.view', kind='intent', intent_hash=m.content_hash)['markdown']
        self.assertIn('## Conflicts', md)
        self.assertIn(iw.conflicts(m)[0].id, md)


class MemoryFacade(FacadeTests, unittest.TestCase):
    pass


class SQLiteFacade(FacadeTests, unittest.TestCase):
    def make_store(self):
        s = SQLiteStore(temp_db(self))
        self.addCleanup(s.close)
        return s


# --- views ----------------------------------------------------------------------------------------------------------
class ViewTests(unittest.TestCase):
    def test_intent_view_escapes_text_and_lists_conflicts(self):
        brief = Brief(P).add(BriefSource(P, 'src-1', SourceKind.CONVERSATION, 'Brief | # [x](y)',
                                         'Staff | book *rooms*', 'synthetic', NOW))
        span = (SourceSpan('src-1', 0, 5),)
        m = IntentModel(brief)
        for i, v in (('i-a', 'windows'), ('i-b', 'linux')):
            m = m.add(IntentItem(P, i, Dimension.CONSTRAINTS, IntentKind.EXPLICIT, 'Runs on | `%s`' % v, span,
                                 facets=(('platform', v),)))
        md = iviews.render_intent(m, iw.conflicts(m))
        self.assertIn('Brief \\| \\# \\[x\\](y)', md)
        self.assertIn('Runs on \\| \\`windows\\`', md)
        self.assertNotIn('Staff | book', md)                    # source text is not shown, only its hash
        self.assertIn('## Conflicts', md)
        self.assertIn('platform | VALUE_MISMATCH | i-a=windows, i-b=linux', md.replace('\\', ''))
        self.assertNotIn('## Conflicts', iviews.render_intent(model()))
        self.assertIn('- **Hypotheses:** 1', iviews.render_intent(model(inferred=True)))

    def test_interview_view_shows_the_plan_and_readiness(self):
        q0 = iv.question_from_canonical(question('q-sec', tier='Q0', topic='data.retention'))
        q4 = iv.question_from_canonical(question('q-lib', tier='Q4', topic='tech.lib'))
        rep = iv.BaselineReport(False, ('open_mandatory_questions:q-sec',))
        md = iviews.render_interview(P, (q0, q4), (), iv.plan(P, (q0, q4)), rep)
        self.assertIn('- **Baseline ready:** no', md)
        self.assertIn('## Asked next\n\n- q-sec', md)
        self.assertIn('## Research, not asked\n\n- q-lib', md)
        self.assertIn('- open\\_mandatory\\_questions:q-sec', md)
        md = iviews.render_interview(P, (), (), iv.plan(P, ()), iv.BaselineReport(True, ()))
        self.assertIn('- none', md)
        self.assertNotIn('Research', md)

    def test_baseline_view_lists_freezes_and_reopens(self):
        entry = cf.demo_baseline(P)
        reopen = bl.reopen((entry,), NOW, actor=OWNER, change_ref='TEST-HG08', reason='Scope | change')
        md = iviews.render_baseline(P, (entry, reopen))
        self.assertIn('- **Active:** none', md)
        self.assertIn('BRD brd-main v1, PRD prd-main v1; r-booking v1', md)
        self.assertIn('| 2 | REOPEN | TEST-HG08 | ends seq 1: Scope \\| change |', md)
        self.assertIn('- **Active:** seq 1', iviews.render_baseline(P, (entry,)))

    def test_requirements_view(self):
        req = cf.demo_requirement(P)
        md = iviews.render_requirements(P, (req,))
        self.assertIn('| r-booking | 1 (rev 2) | APPROVED | %s | i-booking | MAC-APP-012 |' % STATEMENT, md)
        self.assertIn('- **Count:** 1', md)


# --- the interview canonical form -----------------------------------------------------------------------------------
class CanonicalTests(unittest.TestCase):
    def test_question_and_answer_round_trip(self):
        q = iv.Question(P, 'q-a', iv.Tier.Q2, 'arch.store', 'Which store?', CTX, ('r-1',), ('SQLite', 'Files'))
        self.assertEqual(iv.question_from_canonical(iv.question_canonical(q)), q)
        a = iv.Answer(P, 'q-a', 'arch.store', CTX, 'SQLite', OWNER, 'TEST-HG02')
        self.assertEqual(iv.answer_from_canonical(iv.answer_canonical(a)), a)

    def test_malformed_answers(self):
        good = iv.answer_canonical(iv.Answer(P, 'q-a', 'arch.store', CTX, 'SQLite', OWNER, 'TEST-HG02'))
        for key, value, why in (('question_id', None, 'invalid_id'), ('project_id', 'Bad Id', 'invalid_id'),
                                ('answered_by', '', 'invalid_ref'), ('value', '', 'invalid_text')):
            with self.assertRaises(DomainError) as cm:
                iv.answer_from_canonical(dict(good, **{key: value}))
            self.assertEqual(cm.exception.reason, why, key)
        with self.assertRaises(DomainError) as cm:
            iv.answer_from_canonical({'project_id': P})
        self.assertEqual(cm.exception.reason, 'malformed_answer')


# --- CLI ------------------------------------------------------------------------------------------------------------
class CliTests(unittest.TestCase):
    def setUp(self):
        self.s = store()
        self.n = 0
        self.core = CoreFacade(core_registry(), self.s, lambda: NOW, self.uuid, C_STATE, lambda: 'c' * 64)
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    uuid = tdw.CliTests.uuid
    run_cli = tdw.CliTests.run_cli
    rev = tdw.CliTests.rev
    mut = tdw.CliTests.mut
    file = tdw.CliTests.file

    def test_intake_freeze_status_view_and_reopen(self):
        m = model()
        path = self.file('model.json', json.dumps(model_canonical(m)).encode('utf-8'))
        code, out = self.mut('intake', 'intent', '--file', path)
        self.assertEqual((code, out['result']['content_hash']), (0, m.content_hash), out)
        code, out = self.mut('intake', 'requirement', '--requirement-id', 'r-booking', '--statement', STATEMENT,
                             '--intent-hash', m.content_hash, '--intent-id', 'i-booking')
        self.assertEqual((code, out['result']['state']), (0, 'CAPTURED'), out)
        for to, rev in (('CONFIRMED', '0'), ('APPROVED', '1')):
            code, out = self.mut('intake', 'decide', '--requirement-id', 'r-booking', '--to', to,
                                 '--requirement-revision', rev, '--decision-ref', 'TEST-DECIDE')
            self.assertEqual((code, out['result']['state']), (0, to), out)
        code, out = self.mut('intake', 'decide', '--requirement-id', 'r-booking', '--to', 'CONFLICTED',
                             '--requirement-revision', '2', '--decision-ref', 'TEST-DECIDE', '--conflict-id', 'Bad')
        self.assertEqual((code, out['error']['code']), (3, 'payload.payload_pattern'), out)
        path = self.file('q.json', json.dumps(question()).encode('utf-8'))
        self.assertEqual(self.mut('intake', 'question', '--file', path)[0], 0)
        code, out = self.mut('intake', 'answer', '--question-id', 'q-outcome', '--value', 'No double bookings',
                             '--answer-ref', 'TEST-HG02')
        self.assertEqual(code, 0, out)
        code, out = self.mut('baseline', 'freeze', '--prd-id', 'prd-main', '--approval-ref', 'TEST-HG02')
        self.assertEqual((code, out['error']['code']), (3, 'contract.unknown_record'), out)
        with self.s.transaction() as tx:                      # BRD and PRD recorded and approved as in WP-07a
            brd = dw.record(OWNER, P, 'brd', ba.brd_canonical(tdw.draft_brd(m)), tx=tx)
            (brd,) = dw.approve(OWNER, P, 'brd', brd.id, expected_revision=0, ref='TEST-HG02', now=NOW, tx=tx)
            dw.record(OWNER, P, 'prd', pd.prd_canonical(tdw.draft_prd(brd)), tx=tx)
            dw.approve(OWNER, P, 'prd', 'prd-main', expected_revision=0, ref='TEST-HG02', now=NOW, tx=tx)
            tx.set_project_revision(P, tx.project_revision(P) + 1)
        code, out = self.run_cli('intake', 'status', '--project', P, '--prd-id', 'prd-main')
        self.assertEqual((code, out['result']['ready'], out['result']['conflicts_checked']), (0, True, True), out)
        code, out = self.mut('baseline', 'freeze', '--prd-id', 'prd-main', '--approval-ref', 'TEST-HG02')
        self.assertEqual((code, out['result']['seq']), (0, 1), out)
        code, out = self.run_cli('intake', 'view', '--project', P, '--kind', 'intent', '--intent-hash',
                                 m.content_hash)
        self.assertEqual((code, out['result']['kind']), (0, 'intent'))
        code, out = self.run_cli('intake', 'view', '--project', P, '--kind', 'baseline')
        self.assertIn('FREEZE', out['result']['markdown'])
        code, out = self.mut('baseline', 'reopen', '--change-ref', 'TEST-HG08', '--reason', 'scope change')
        self.assertEqual((code, out['result']['kind'], out['result']['seq']), (0, 'REOPEN', 2), out)
        code, out = self.run_cli('intake', 'status', '--project', P)
        self.assertEqual((code, out['result']['baseline'], out['result']['conflicts_checked']), (0, None, False))
        code, out = self.run_cli('intake', 'view', '--project', P, '--kind', 'baseline')
        self.assertIn('ends seq 1: scope change', out['result']['markdown'])

    def test_unreadable_files_and_usage_errors(self):
        bad = self.file('bad.json', b'\xff\xfe')
        for kind in ('intent', 'question'):
            code, out = self.mut('intake', kind, '--file', bad)
            self.assertEqual((code, out['error']['code']), (2, 'cli.unreadable_document'))
        code, out = self.mut('intake', 'question', '--file', os.path.join(self.dir.name, 'missing.json'))
        self.assertEqual(code, 2)
        out = io.StringIO()
        opened = []
        self.assertEqual(cli.main(['intake', 'decide', '--project', P], lambda: opened.append(1), out), 2)
        self.assertEqual(cli.main(['baseline', 'freeze', '--project', P, '--expected-revision', '0', '--key', 'k'],
                                  lambda: opened.append(1), out), 2)
        self.assertEqual(opened, [])


if __name__ == '__main__':
    unittest.main()
