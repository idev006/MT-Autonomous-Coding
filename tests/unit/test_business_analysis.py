"""WP-P05-01 business analysis (INT-06, BA-01): BRD objectives with measures, stakeholders, constraints and
assumptions, traced to the intent model; facts kept apart from hypotheses; owner decisions and approval bound to the
version and content hash; storage on both stores. Synthetic, offline."""
import json
import os
import sqlite3
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_sqlite_store import temp_db                                                      # noqa: E402
from mtac.domain import business as ba                                                     # noqa: E402
from mtac.domain.brief import Brief, BriefSource, SourceKind, SourceSpan                   # noqa: E402
from mtac.domain.business import (Assumption, BrdState, BusinessAnalysis, Constraint,      # noqa: E402
                                  Decision, Influence, Objective, Stakeholder)
from mtac.domain.common import Actor, ActorKind, DomainError                               # noqa: E402
from mtac.domain.intent import Dimension, IntentItem, IntentKind, IntentModel, Uncertainty  # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore                                   # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                   # noqa: E402
from mtac.ports.messages import ContractError                                              # noqa: E402

WINDOWS = os.name == 'nt'
P = 'booking'
OWNER, AGENT, SYSTEM = Actor(ActorKind.OWNER, 'owner'), Actor(ActorKind.AGENT, 'analyst'), \
    Actor(ActorKind.SYSTEM, 'core')
T0 = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
TEXT = ('ร้านต้องการลดการจองซ้ำของห้องประชุมให้เป็นศูนย์ภายในไตรมาสแรก. '
        'Front-desk staff book rooms for visitors. '
        'The system must run on the existing Windows PCs. '
        'Managers probably want a weekly usage report.')


def span(fragment):
    start = TEXT.index(fragment)
    return (SourceSpan('src-brief', start, start + len(fragment)),)


def model(*extra):
    brief = Brief(P).add(BriefSource(P, 'src-brief', SourceKind.CONVERSATION, 'Owner brief', TEXT, 'chat turn 1',
                                     T0))
    m = IntentModel(brief)
    items = [
        IntentItem(P, 'i-objective', Dimension.BUSINESS_OBJECTIVES, IntentKind.EXPLICIT,
                   'Reduce double bookings of meeting rooms to zero', span('ลดการจองซ้ำ')),
        IntentItem(P, 'i-success', Dimension.SUCCESS_CRITERIA, IntentKind.EXPLICIT,
                   'Zero double bookings within the first quarter', span('ภายในไตรมาสแรก')),
        IntentItem(P, 'i-staff', Dimension.STAKEHOLDERS, IntentKind.EXPLICIT, 'Front-desk staff book rooms',
                   span('Front-desk staff')),
        IntentItem(P, 'i-managers', Dimension.STAKEHOLDERS, IntentKind.INFERRED, 'Managers use reports',
                   span('Managers probably want'), rationale='The brief says probably.',
                   alternatives=('Managers do not need reports',), uncertainty=Uncertainty.MEDIUM),
        IntentItem(P, 'i-windows', Dimension.CONSTRAINTS, IntentKind.EXPLICIT, 'Runs on existing Windows PCs',
                   span('existing Windows PCs')),
        IntentItem(P, 'i-report', Dimension.INTENT, IntentKind.ASSUMED, 'A weekly report is enough',
                   rationale='No frequency was given.', delegation_ref='MAC-APP-099'),
    ] + list(extra)
    for it in items:
        m = m.add(it)
    return m


def draft(**overrides):
    terms = dict(
        stakeholders=(Stakeholder('s-staff', 'Front-desk staff', 'Book rooms without conflicts', Influence.HIGH,
                                  ('i-staff',)),
                      Stakeholder('s-managers', 'Managers', 'See room usage', Influence.MEDIUM, ('i-managers',))),
        objectives=(Objective('o-zero-double', 'No room is booked twice for the same slot',
                              'Count of overlapping bookings per quarter', '0 in the first quarter',
                              ('s-staff',), ('i-objective', 'i-success')),
                    Objective('o-usage', 'Managers see weekly room usage', 'A weekly usage report exists',
                              'One report per week', ('s-managers',), ('i-success',))),
        constraints=(Constraint('c-windows', 'Runs on the existing Windows PCs', ('i-windows',)),),
        assumptions=(Assumption('a-weekly', 'A weekly report is enough', 'The brief gives no frequency',
                                ('i-report',)),))
    terms.update(overrides)
    return BusinessAnalysis(P, 'brd', model().content_hash, **terms)


def ready():
    """The draft with the owner's confirmation of the hypothesis and decision on the assumption."""
    b = draft()
    b = ba.confirm(b, 's-managers', actor=OWNER, expected_revision=0, ref='MAC-APP-101')
    return ba.decide(b, 'a-weekly', Decision.ACCEPTED, actor=OWNER, expected_revision=1, ref='MAC-APP-102')


def reason(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except DomainError as exc:
        return exc.reason, exc.subject
    return None


class ConstructionTests(unittest.TestCase):
    def test_a_well_formed_draft(self):
        b = draft()
        self.assertEqual((b.state, b.version, b.revision, b.approval), (BrdState.DRAFT, 1, 0, None))
        self.assertEqual([o.id for o in b.objectives], ['o-usage', 'o-zero-double'])           # canonical order
        self.assertEqual(b.element('c-windows').statement, 'Runs on the existing Windows PCs')
        self.assertEqual(draft(objectives=tuple(reversed(b.objectives))).content_hash, b.content_hash)

    def test_refusals(self):
        o = draft().objectives[0]
        cases = [
            (lambda: replace(o, measure=' '), ('invalid_text', 'objective.measure')),
            (lambda: replace(o, target=''), ('invalid_text', 'objective.target')),
            (lambda: replace(o, stakeholder_ids=()), ('invalid_trace', 'objective.stakeholder_ids')),
            (lambda: replace(o, intent_ids=()), ('invalid_trace', 'objective.intent_ids')),
            (lambda: replace(o, intent_ids=('i-x', 'i-x')), ('invalid_trace', 'objective.intent_ids')),
            (lambda: draft(objectives=(replace(o, stakeholder_ids=('s-nobody',)),)),
             ('unknown_stakeholder', 'objective.stakeholder_ids')),
            (lambda: draft(objectives=()), ('objectives_and_stakeholders_required', 'brd')),
            (lambda: draft(stakeholders=()), ('objectives_and_stakeholders_required', 'brd')),
            (lambda: draft(constraints=(Constraint('o-usage', 'clash', ('i-windows',)),)),
             ('duplicate_element', 'brd.constraints')),
            (lambda: draft(constraints=(o,)), ('invalid_section', 'brd.constraints')),
            (lambda: draft(constraints=[]), ('invalid_section', 'brd.constraints')),
            (lambda: Stakeholder('s-x', 'Role', 'Interest', 'HIGH', ('i-staff',)),
             ('invalid_influence', 'stakeholder.influence')),
            (lambda: Assumption('a-x', 's', 'r', ('i-report',), Decision.ACCEPTED), ('decision_needs_ref',
                                                                                     'assumption.decision')),
            (lambda: Assumption('a-x', 's', 'r', ('i-report',), None, 'MAC-APP-1'), ('decision_needs_ref',
                                                                                     'assumption.decision')),
            (lambda: Assumption('a-x', 's', 'r', ('i-report',), 'ACCEPTED', 'MAC-APP-1'),
             ('invalid_decision', 'assumption.decision')),
            (lambda: BusinessAnalysis(P, 'brd', 'x' * 64, draft().stakeholders, draft().objectives),
             ('invalid_hash', 'brd.intent_hash')),
            (lambda: replace(draft(), state=BrdState.APPROVED), ('approval_only_when_approved', 'brd.approval')),
            (lambda: replace(draft(), approval=ba.BrdApproval('MAC-APP-1', 'owner', 1, 'a' * 64)),
             ('approval_only_when_approved', 'brd.approval')),
            (lambda: replace(draft(), version=0), ('invalid_version', 'brd')),
        ]
        for build, want in cases:
            self.assertEqual(reason(build), want)


class BlockerTests(unittest.TestCase):
    def test_the_ready_brd_has_no_blockers_and_the_draft_names_its_two(self):
        self.assertEqual(ba.blockers(ready(), model()), ())
        self.assertEqual(ba.blockers(draft(), model()),
                         (('a-weekly', 'undecided_assumption'), ('s-managers', 'unconfirmed_hypothesis')))

    def test_a_changed_or_foreign_intent_model(self):
        extra = IntentItem(P, 'i-new', Dimension.RISKS, IntentKind.EXPLICIT, 'A new risk', span('Windows PCs'))
        self.assertEqual(ba.blockers(ready(), model(extra)), (('brd', 'intent_model_changed'),))
        foreign = IntentModel(Brief('other'))
        self.assertEqual(ba.blockers(ready(), foreign), (('brd', 'cross_project'),))

    def test_each_element_rule(self):
        b = ready()
        obj = b.element('o-usage')
        cases = [
            (replace(b, objectives=(b.element('o-zero-double'), replace(obj, intent_ids=('i-ghost',)))),
             ('o-usage', 'unknown_intent_item')),
            (replace(b, objectives=(b.element('o-zero-double'), replace(obj, intent_ids=('i-windows',)))),
             ('o-usage', 'wrong_dimension')),
            (replace(b, stakeholders=(b.element('s-managers'), replace(b.element('s-staff'),
                                                                        intent_ids=('i-objective',)))),
             ('s-staff', 'wrong_dimension')),
            (replace(b, constraints=(Constraint('c-windows', 'x', ('i-staff',)),)), ('c-windows', 'wrong_dimension')),
            (replace(b, constraints=(Constraint('c-windows', 'x', ('i-windows', 'i-report')),)), None),
        ]
        for brd, want in cases:
            found = ba.blockers(brd, model())
            if want is None:
                self.assertEqual(found, ())
            else:
                self.assertIn(want, found)

    def test_coverage_both_ways(self):
        b = ready()
        only_zero = replace(b, objectives=(replace(b.element('o-zero-double'), intent_ids=('i-objective',),
                                                   stakeholder_ids=('s-staff', 's-managers')),))
        self.assertEqual(ba.blockers(only_zero, model()), (('i-success', 'uncovered_intent_item'),))
        no_managers = replace(b, stakeholders=(b.element('s-staff'),),
                              objectives=(b.element('o-zero-double'),
                                          replace(b.element('o-usage'), stakeholder_ids=('s-staff',))))
        self.assertEqual(ba.blockers(no_managers, model()), (('i-managers', 'uncovered_intent_item'),))
        idle = Stakeholder('s-idle', 'Cleaner', 'None stated', Influence.LOW, ('i-staff',))
        self.assertEqual(ba.blockers(replace(b, stakeholders=b.stakeholders + (idle,)), model()),
                         (('s-idle', 'stakeholder_without_objective'),))

    def test_a_confirmed_hypothesis_resting_on_a_rejected_assumption(self):
        b = draft(constraints=(Constraint('c-windows', 'Runs on Windows', ('i-windows',)),
                               Constraint('c-report', 'Weekly cadence', ('i-report', 'i-windows'))))
        b = ba.confirm(b, 's-managers', actor=OWNER, expected_revision=0, ref='MAC-APP-101')
        b = ba.decide(b, 'a-weekly', Decision.REJECTED, actor=OWNER, expected_revision=1, ref='MAC-APP-102')
        self.assertEqual(ba.blockers(b, model()), ())                     # c-report also cites a fact
        hyp = Stakeholder('s-reporter', 'Report reader', 'Weekly report', Influence.LOW, ('i-managers', 'i-report'),
                          confirmation_ref='MAC-APP-103')
        weak = replace(b, stakeholders=b.stakeholders + (hyp,),
                       objectives=(b.element('o-zero-double'),
                                   replace(b.element('o-usage'), stakeholder_ids=('s-managers', 's-reporter'))))
        self.assertEqual(ba.blockers(weak, model()), ())                   # i-managers is not a rejected item
        only_rejected = replace(weak, stakeholders=(b.element('s-staff'), b.element('s-managers'),
                                                    replace(hyp, intent_ids=('i-report',))))
        self.assertIn(('s-reporter', 'rejected_basis'), ba.blockers(only_rejected, model()))
        self.assertIn(('s-reporter', 'wrong_dimension'), ba.blockers(only_rejected, model()))


class LifecycleTests(unittest.TestCase):
    def test_owner_approval_binds_version_and_content(self):
        b = ba.approve(ready(), model(), actor=OWNER, expected_revision=2, ref='MAC-APP-104')
        self.assertEqual((b.state, b.revision), (BrdState.APPROVED, 3))
        self.assertEqual(b.approval, ba.BrdApproval('MAC-APP-104', 'owner', 1, ready().content_hash))
        self.assertTrue(ba.approved(b, model()))

    def test_approval_is_refused_while_blocked_and_for_non_owners(self):
        self.assertEqual(reason(ba.approve, draft(), model(), actor=OWNER, expected_revision=0, ref='MAC-APP-1'),
                         ('brd_blocked', 'undecided_assumption'))
        for actor in (AGENT, SYSTEM):
            self.assertEqual(reason(ba.approve, ready(), model(), actor=actor, expected_revision=2, ref='MAC-APP-1'),
                             ('owner_required', 'brd'))
            self.assertEqual(reason(ba.confirm, draft(), 's-managers', actor=actor, expected_revision=0,
                                    ref='MAC-APP-1'), ('owner_required', 'brd'))
            self.assertEqual(reason(ba.decide, draft(), 'a-weekly', Decision.ACCEPTED, actor=actor,
                                    expected_revision=0, ref='MAC-APP-1'), ('owner_required', 'brd'))
        self.assertEqual(reason(ba.approve, ready(), model(), actor=OWNER, expected_revision=2, ref='bad ref'),
                         ('invalid_ref', 'approval_ref'))
        approved = ba.approve(ready(), model(), actor=OWNER, expected_revision=2, ref='MAC-APP-104')
        self.assertEqual(reason(ba.approve, approved, model(), actor=OWNER, expected_revision=3, ref='MAC-APP-1'),
                         ('brd_not_draft', 'brd.state'))
        self.assertEqual(reason(ba.decide, approved, 'a-weekly', Decision.REJECTED, actor=OWNER, expected_revision=3,
                                ref='MAC-APP-1'), ('brd_not_draft', 'brd.state'))

    def test_a_stale_revision_is_refused(self):
        stale = ('stale_revision', None)
        self.assertEqual(reason(ba.approve, ready(), model(), actor=OWNER, expected_revision=1, ref='MAC-APP-1'), stale)
        self.assertEqual(reason(ba.confirm, draft(), 's-managers', actor=OWNER, expected_revision=5,
                                ref='MAC-APP-1'), stale)
        self.assertEqual(reason(ba.decide, draft(), 'a-weekly', Decision.ACCEPTED, actor=OWNER, expected_revision=5,
                                ref='MAC-APP-1'), stale)
        self.assertEqual(reason(ba.revise, draft(), actor=AGENT, expected_revision=3, constraints=()), stale)

    def test_decisions_go_to_the_right_kind_of_element(self):
        self.assertEqual(reason(ba.confirm, draft(), 'a-weekly', actor=OWNER, expected_revision=0, ref='MAC-APP-1'),
                         ('use_decide_for_assumptions', 'brd.element'))
        self.assertEqual(reason(ba.decide, draft(), 'o-usage', Decision.ACCEPTED, actor=OWNER, expected_revision=0,
                                ref='MAC-APP-1'), ('not_an_assumption', 'brd.element'))
        self.assertEqual(reason(ba.decide, draft(), 'a-weekly', 'ACCEPTED', actor=OWNER, expected_revision=0,
                                ref='MAC-APP-1'), ('invalid_decision', 'assumption.decision'))
        self.assertEqual(reason(ba.confirm, draft(), 'x-none', actor=OWNER, expected_revision=0, ref='MAC-APP-1'),
                         ('unknown_element', 'brd.element'))

    def test_decisions_change_the_content_hash_but_not_the_version(self):
        b = ready()
        self.assertNotEqual(b.content_hash, draft().content_hash)
        self.assertEqual((b.version, b.revision), (1, 2))

    def test_revision_makes_a_new_draft_version_and_drops_approval(self):
        approved = ba.approve(ready(), model(), actor=OWNER, expected_revision=2, ref='MAC-APP-104')
        new = ba.revise(approved, actor=AGENT, expected_revision=3, constraints=())       # an agent may draft
        self.assertEqual((new.state, new.version, new.revision, new.approval), (BrdState.DRAFT, 2, 4, None))
        self.assertFalse(ba.approved(new, model()))
        self.assertEqual(reason(ba.revise, approved, actor=SYSTEM, expected_revision=3, constraints=()),
                         ('owner_or_agent_required', 'actor'))
        self.assertEqual(reason(ba.revise, approved, actor=OWNER, expected_revision=3, version=9),
                         ('unknown_field', 'brd'))
        self.assertEqual(reason(ba.revise, approved, actor=OWNER, expected_revision=3,
                                constraints=approved.constraints), ('no_change', 'brd'))
        new_model = model(IntentItem(P, 'i-new', Dimension.RISKS, IntentKind.EXPLICIT, 'Risk', span('Windows PCs')))
        moved = ba.revise(approved, actor=OWNER, expected_revision=3, intent_hash=new_model.content_hash)
        self.assertEqual(ba.blockers(moved, new_model), ())

    def test_approval_stops_counting_when_the_model_or_record_changes(self):
        b = ba.approve(ready(), model(), actor=OWNER, expected_revision=2, ref='MAC-APP-104')
        extra = IntentItem(P, 'i-new', Dimension.RISKS, IntentKind.EXPLICIT, 'A new risk', span('Windows PCs'))
        self.assertFalse(ba.approved(b, model(extra)))
        forged = replace(b, constraints=())                                # content changed, approval kept
        self.assertFalse(ba.approved(forged, model()))
        self.assertFalse(ba.approved(replace(b, approval=replace(b.approval, version=2)), model()))

    def test_canonical_round_trip(self):
        for b in (draft(), ready(), ba.approve(ready(), model(), actor=OWNER, expected_revision=2, ref='MAC-APP-1')):
            data = json.loads(json.dumps(ba.brd_canonical(b)))
            self.assertEqual(ba.brd_from_canonical(data), b)
        for bad in ({}, {'project_id': P}, dict(ba.brd_canonical(draft()), state='LOST')):
            self.assertEqual(reason(ba.brd_from_canonical, bad), ('malformed_brd', 'brd'))


class IntentModelHashTests(unittest.TestCase):
    def test_the_hash_names_the_exact_model(self):
        m = model()
        self.assertEqual(m.content_hash, model().content_hash)
        changed = IntentModel(m.brief, tuple(replace(i, statement=i.statement + '.') if i.id == 'i-staff' else i
                                             for i in m.items))
        self.assertNotEqual(changed.content_hash, m.content_hash)
        self.assertEqual(IntentModel(m.brief, tuple(reversed(m.items))).content_hash, m.content_hash)
        other_text = Brief(P).add(BriefSource(P, 'src-brief', SourceKind.CONVERSATION, 'Owner brief', TEXT + ' ',
                                              'chat turn 1', T0))
        self.assertNotEqual(IntentModel(other_text, m.items).content_hash, m.content_hash)


class StoreTests:
    def make_store(self):
        s = MemoryStore()
        s.register_project(P)
        s.register_project('other')
        return s

    def setUp(self):
        self.s = self.make_store()

    def current(self, project=P):
        with self.s.read() as r:
            return r.business_analyses(project)

    def test_round_trip_and_latest_revision_wins(self):
        b0 = draft()
        self.s.register_business_analysis(b0)
        b = ready()
        self.s.register_business_analysis(ba.confirm(b0, 's-managers', actor=OWNER, expected_revision=0,
                                                     ref='MAC-APP-101'))
        self.s.register_business_analysis(b)
        approved = ba.approve(b, model(), actor=OWNER, expected_revision=2, ref='MAC-APP-104')
        self.s.register_business_analysis(approved)
        self.assertEqual(self.current(), (approved,))
        self.assertEqual(self.current('other'), ())

    def test_revisions_in_order_only(self):
        self.s.register_business_analysis(draft())
        for bad in (draft(), replace(draft(), revision=2)):
            with self.assertRaises(ContractError) as cm:
                self.s.register_business_analysis(bad)
            self.assertEqual(cm.exception.reason, 'brd_write_rejected')
        self.assertEqual(self.current(), (draft(),))

    def test_refusals_and_isolation(self):
        with self.assertRaises(ContractError) as cm:
            self.s.register_business_analysis('brd')
        self.assertEqual(cm.exception.reason, 'not_a_brd')
        with self.assertRaises(ContractError) as cm:
            self.s.register_business_analysis(replace(draft(), project_id='nowhere'))
        self.assertEqual(cm.exception.reason, 'unknown_project')
        with self.s.read() as r, self.assertRaises(ContractError) as cm:
            r.put_business_analysis(draft())
        self.assertEqual(cm.exception.reason, 'read_only')
        self.s.register_business_analysis(replace(draft(), project_id='other'))
        self.assertEqual(self.current(), ())
        self.assertEqual(len(self.current('other')), 1)


class MemoryStoreTests(StoreTests, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteStoreTests(StoreTests, unittest.TestCase):
    def make_store(self):
        self.path = temp_db(self)
        s = SQLiteStore(self.path)
        self.addCleanup(s.close)
        s.register_project(P)
        s.register_project('other')
        return s

    def test_rows_are_append_only(self):
        self.s.register_business_analysis(draft())
        for sql in ("UPDATE brd_version SET state='APPROVED'", 'DELETE FROM brd_version'):
            with self.assertRaises(sqlite3.IntegrityError) as cm:
                self.s._conn.execute(sql)
            self.assertIn('append_only', str(cm.exception))

    def test_the_database_refuses_out_of_order_and_inconsistent_rows(self):
        self.s.register_business_analysis(draft())
        body = json.dumps(ba.brd_canonical(draft()))
        row = [P, 'brd', 0, 1, 'DRAFT', 'a' * 64, 'b' * 64, body]
        sql = ('INSERT INTO brd_version(project_id,id,revision,version,state,intent_hash,content_hash,body_json) '
               'VALUES (?,?,?,?,?,?,?,?)')
        with self.assertRaises(sqlite3.IntegrityError) as cm:
            self.s._conn.execute(sql, row)
        self.assertIn('brd_out_of_order', str(cm.exception))
        row[2], row[4] = 5, 'APPROVED'                                 # APPROVED but the body has no approval
        with self.assertRaises(sqlite3.IntegrityError):
            self.s._conn.execute(sql, row)

    def test_an_altered_body_is_detected_on_read(self):
        self.s.register_business_analysis(draft())
        self.s._conn.execute('DROP TRIGGER brd_version_write_once_u')            # an attacker with file access
        self.s._conn.execute("UPDATE brd_version SET body_json=replace(body_json,'0 in the first','5 in the first')")
        with self.s.read() as r, self.assertRaises(ContractError) as cm:
            r.business_analyses(P)
        self.assertEqual(cm.exception.reason, 'brd_hash_mismatch')

    def test_a_body_moved_to_another_project_is_detected(self):
        self.s.register_business_analysis(replace(draft(), project_id='other'))
        self.s._conn.execute('DROP TRIGGER brd_version_write_once_u')
        self.s._conn.execute("UPDATE brd_version SET project_id='booking'")
        with self.s.read() as r, self.assertRaises(ContractError) as cm:
            r.business_analyses(P)
        self.assertEqual(cm.exception.reason, 'brd_hash_mismatch')

    def test_an_approved_brd_survives_a_restart(self):
        approved = ba.approve(ready(), model(), actor=OWNER, expected_revision=2, ref='MAC-APP-104')
        self.s.register_business_analysis(replace(approved, revision=0))
        self.s.close()
        with SQLiteStore(self.path) as again, again.read() as r:
            self.assertEqual(r.business_analyses(P), (replace(approved, revision=0),))


if __name__ == '__main__':
    unittest.main()
