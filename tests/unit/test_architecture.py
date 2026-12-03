"""WP-P05-03 architecture (INT-07; S07 decision matrix, S11 ADR/design; HG-03): ADRs with alternatives, a complete
categorical decision matrix and owner-only status changes; design elements traced to the active HG-02 baseline;
the Architecture engine's output admitted only as proposals that cannot change the baseline; storage on both
stores. Synthetic, offline."""
import os
import sqlite3
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import contract_fixtures as cf                                                            # noqa: E402
from test_sqlite_store import temp_db                                                     # noqa: E402
from mtac.core import architecture as ca                                                  # noqa: E402
from mtac.domain import architecture as ar                                                # noqa: E402
from mtac.domain import baseline as bl                                                    # noqa: E402
from mtac.domain.architecture import (Adr, AdrStatus, BaselineRef, Cell, Criterion,       # noqa: E402
                                      Design, DesignElement, DesignState, ElementKind, Option, Rating)
from mtac.domain.common import Actor, ActorKind, DomainError                              # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore                                  # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                  # noqa: E402
from mtac.ports.engine import (EngineDescriptor, EngineOutcome, EnginePort, EngineResult,  # noqa: E402
                               check_request_supported)
from mtac.ports.messages import ContractError, ErrorClass, ErrorInfo                      # noqa: E402

WINDOWS = os.name == 'nt'
P, NOW = 'demo', cf.DESIGN_AT
OWNER, AGENT, SYSTEM = cf.OWNER, Actor(ActorKind.AGENT, 'architect'), Actor(ActorKind.SYSTEM, 'core')


def reason(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except DomainError as exc:
        return exc.reason, exc.subject
    return None


def options():
    return (Option('opt-sqlite', 'SQLite table', 'Store bookings in the local SQLite store',
                   ('Durable across restarts', 'One writer already exists'), ('Needs a migration',)),
            Option('opt-memory', 'In-memory list', 'Keep bookings in process memory',
                   ('Simplest',), ('Lost on restart',)))


def criteria():
    return (Criterion('k-durable', 'Bookings survive a restart'), Criterion('k-simple', 'Little code to maintain'))


def matrix():
    return (Cell('opt-sqlite', 'k-durable', Rating.STRONG, 'WAL and synchronous FULL'),
            Cell('opt-sqlite', 'k-simple', Rating.ADEQUATE, 'One table and one migration'),
            Cell('opt-memory', 'k-durable', Rating.WEAK, 'Nothing is persisted'),
            Cell('opt-memory', 'k-simple', Rating.STRONG, 'A list'))


def adr(**overrides):
    terms = dict(project_id=P, id='adr-storage', title='Where bookings are stored',
                 context='Double bookings must be refused even after a restart.', options=options(),
                 criteria=criteria(), matrix=matrix(), requirement_ids=('r-booking',), decision='opt-sqlite',
                 rationale='Durability is required by the objective.',
                 consequences=('A schema migration is needed',))
    terms.update(overrides)
    return Adr(**terms)


def elements():
    return (DesignElement('c-booking', ElementKind.COMPONENT, 'Booking service', 'Refuses overlapping bookings',
                          ('r-booking',), ('adr-storage',)),
            DesignElement('p-store', ElementKind.PORT, 'Booking store port', 'Reads and writes bookings',
                          ('r-booking',)),
            DesignElement('d-booking', ElementKind.DATA, 'Booking', 'Room, start and end', ('r-booking',)))


def design(base=None, **overrides):
    base = base or cf.demo_baseline(P)
    terms = dict(project_id=P, id='design-main', baseline=BaselineRef(base.seq, base.content_hash),
                 elements=elements())
    terms.update(overrides)
    return Design(**terms)


def accepted(a=None, base=None, adrs=()):
    a = a or adr()
    return ar.accept_adr(a, base or cf.demo_baseline(P), adrs, actor=OWNER, expected_revision=a.revision,
                         ref='TEST-ADR')


class AdrConstructionTests(unittest.TestCase):
    def test_a_well_formed_adr(self):
        a = adr()
        self.assertEqual((a.status, a.version, a.revision, a.approval), (AdrStatus.PROPOSED, 1, 0, None))
        self.assertEqual([o.id for o in a.options], ['opt-memory', 'opt-sqlite'])
        self.assertEqual(adr(options=tuple(reversed(options())), matrix=tuple(reversed(matrix()))).content_hash,
                         a.content_hash)
        self.assertNotEqual(adr(matrix=(replace(matrix()[0], rating=Rating.WEAK),) + matrix()[1:]).content_hash,
                            a.content_hash)
        self.assertIsNone(reason(adr, decision=None, rationale=None, consequences=()))   # an open proposal

    def test_refusals(self):
        o, m = options(), matrix()
        cases = [
            (lambda: adr(options=o[:1], matrix=m[:2]), ('alternatives_required', 'adr.options')),
            (lambda: adr(criteria=(), matrix=()), ('criteria_required', 'adr.criteria')),
            (lambda: adr(matrix=m[:3]), ('incomplete_matrix', 'adr.matrix')),
            (lambda: adr(matrix=m + m[:1]), ('incomplete_matrix', 'adr.matrix')),
            (lambda: adr(matrix=m[:3] + (Cell('opt-ghost', 'k-simple', Rating.WEAK, 'x'),)),
             ('incomplete_matrix', 'adr.matrix')),
            (lambda: adr(matrix=list(m)), ('invalid_section', 'adr.matrix')),
            (lambda: adr(options=o + (o[0],)), ('duplicate_element', 'adr.options')),
            (lambda: adr(criteria=[criteria()[0]]), ('invalid_section', 'adr.criteria')),
            (lambda: adr(decision='opt-ghost'), ('unknown_option', 'adr.decision')),
            (lambda: adr(rationale=None), ('decision_needs_rationale', 'adr.rationale')),
            (lambda: adr(decision=None), ('decision_needs_rationale', 'adr.rationale')),
            (lambda: adr(rationale=' '), ('invalid_text', 'adr.rationale')),
            (lambda: adr(requirement_ids=()), ('invalid_trace', 'adr.requirement_ids')),
            (lambda: adr(consequences=['x']), ('invalid_list', 'adr.consequences')),
            (lambda: adr(supersedes='adr-storage'), ('supersedes_itself', 'adr.supersedes')),
            (lambda: adr(version=0), ('invalid_version', 'adr')),
            (lambda: adr(status='PROPOSED'), ('invalid_status', 'adr.status')),
            (lambda: adr(status=AdrStatus.ACCEPTED), ('approval_only_when_decided', 'adr.approval')),
            (lambda: adr(approval=ar.AdrApproval('T', 'owner', 1, 'a' * 64, AdrStatus.ACCEPTED)),
             ('approval_only_when_decided', 'adr.approval')),
            (lambda: adr(consequences=(), status=AdrStatus.ACCEPTED,
                         approval=ar.AdrApproval('T', 'owner', 1, 'a' * 64, AdrStatus.ACCEPTED)),
             ('accepted_needs_decision', 'adr')),
            (lambda: Option('opt-x', 'T', 'S', ('pro',), ()), ('invalid_list', 'option.cons')),
            (lambda: Option('opt-x', 'T', 'S', (), ('con',)), ('invalid_list', 'option.pros')),
            (lambda: Cell('opt-x', 'k-x', 'STRONG', 'n'), ('invalid_rating', 'cell.rating')),
            (lambda: Cell('opt-x', 'k-x', Rating.WEAK, ''), ('invalid_text', 'cell.note')),
        ]
        for build, want in cases:
            with self.subTest(want=want):
                self.assertEqual(reason(build), want)


class AdrLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.base = cf.demo_baseline(P)

    def test_blockers(self):
        self.assertEqual(ar.adr_blockers(adr(), self.base), ())
        self.assertEqual(ar.adr_blockers(adr(), None), (('adr', 'no_active_baseline'),))
        self.assertEqual(ar.adr_blockers(adr(), cf.demo_baseline('other')), (('adr', 'cross_project'),))
        self.assertEqual(ar.adr_blockers(adr(requirement_ids=('r-booking', 'r-ghost'), decision=None,
                                             rationale=None, consequences=()), self.base),
                         (('adr', 'no_consequences'), ('adr', 'no_decision'), ('r-ghost', 'outside_baseline')))

    def test_owner_accepts_bound_to_version_and_content(self):
        a = accepted()
        self.assertEqual((a.status, a.revision, a.approval),
                         (AdrStatus.ACCEPTED, 1, ar.AdrApproval('TEST-ADR', 'owner', 1, adr().content_hash,
                                                                AdrStatus.ACCEPTED)))
        self.assertTrue(ar.adr_decided(a))
        self.assertFalse(ar.adr_decided(adr()))
        self.assertFalse(ar.adr_decided(replace(a, title='Changed after acceptance')))
        self.assertFalse(ar.adr_decided(replace(a, status=AdrStatus.REJECTED, approval=a.approval)))

    def test_accept_refusals(self):
        self.assertEqual(reason(ar.accept_adr, adr(), None, (), actor=OWNER, expected_revision=0, ref='T'),
                         ('adr_blocked', 'no_active_baseline'))
        self.assertEqual(reason(ar.accept_adr, adr(), self.base, (), actor=AGENT, expected_revision=0, ref='T'),
                         ('owner_required', 'adr'))
        self.assertEqual(reason(ar.accept_adr, adr(), self.base, (), actor='owner', expected_revision=0, ref='T'),
                         ('actor_required', None))
        self.assertEqual(reason(ar.accept_adr, adr(), self.base, (), actor=OWNER, expected_revision=3, ref='T'),
                         ('stale_revision', None))
        self.assertEqual(reason(accepted, adr(requirement_ids=('r-ghost',))), ('adr_blocked', 'outside_baseline'))
        self.assertEqual(reason(accepted, adr(decision=None, rationale=None)), ('adr_blocked', 'no_decision'))
        self.assertEqual(reason(accepted, accepted()), ('adr_not_proposed', 'adr.status'))
        self.assertEqual(reason(accepted, adr(id='adr-new', supersedes='adr-storage')),
                         ('nothing_to_supersede', 'adr.supersedes'))
        self.assertEqual(reason(accepted, adr(id='adr-new', supersedes='adr-storage'), adrs=(adr(),)),
                         ('nothing_to_supersede', 'adr.supersedes'))
        foreign = replace(accepted(adr(project_id='other'), cf.demo_baseline('other')))
        self.assertEqual(reason(accepted, adr(id='adr-new', supersedes='adr-storage'), adrs=(foreign,)),
                         ('nothing_to_supersede', 'adr.supersedes'))

    def test_reject(self):
        r = ar.reject_adr(adr(), actor=OWNER, expected_revision=0, ref='TEST-ADR')
        self.assertEqual((r.status, r.approval.status), (AdrStatus.REJECTED, AdrStatus.REJECTED))
        self.assertTrue(ar.adr_decided(r))
        self.assertEqual(reason(ar.reject_adr, adr(), actor=AGENT, expected_revision=0, ref='T'),
                         ('owner_required', 'adr'))
        self.assertEqual(reason(ar.reject_adr, r, actor=OWNER, expected_revision=1, ref='T'),
                         ('adr_not_proposed', 'adr.status'))

    def test_supersede(self):
        old = accepted()
        new = accepted(adr(id='adr-storage-2', supersedes='adr-storage', decision='opt-sqlite'), adrs=(old,))
        gone = ar.supersede_adr(old, new, actor=OWNER, expected_revision=old.revision, ref='TEST-ADR')
        self.assertEqual((gone.status, gone.approval.status, gone.revision), (AdrStatus.SUPERSEDED,
                                                                               AdrStatus.SUPERSEDED, 2))
        self.assertTrue(ar.adr_decided(gone))
        cases = [
            ((old, new), dict(actor=AGENT), ('owner_required', 'adr')),
            ((adr(), new), {}, ('adr_not_accepted', 'adr.status')),
            ((old, accepted(adr(id='adr-other'))), {}, ('not_superseded', 'adr.supersedes')),
            ((old, adr(id='adr-storage-2', supersedes='adr-storage')), {}, ('not_superseded', 'adr.supersedes')),
            ((old, replace(new, project_id='other')), {}, ('not_superseded', 'adr.supersedes')),
            ((old, new), dict(expected_revision=0), ('stale_revision', None)),
        ]
        for args, kw, want in cases:
            kw = dict(dict(actor=OWNER, expected_revision=old.revision, ref='T'), **kw)
            with self.subTest(want=want):
                self.assertEqual(reason(ar.supersede_adr, *args, **kw), want)

    def test_revise_only_while_proposed(self):
        a = adr()
        new = ar.revise_adr(a, actor=AGENT, expected_revision=0, title='Booking storage')
        self.assertEqual((new.version, new.revision, new.status), (2, 1, AdrStatus.PROPOSED))
        self.assertEqual(reason(ar.revise_adr, a, actor=SYSTEM, expected_revision=0, title='x'),
                         ('owner_or_agent_required', 'actor'))
        self.assertEqual(reason(ar.revise_adr, a, actor=OWNER, expected_revision=1, title='x'),
                         ('stale_revision', None))
        self.assertEqual(reason(ar.revise_adr, a, actor=OWNER, expected_revision=0, status=AdrStatus.ACCEPTED),
                         ('unknown_field', 'adr'))
        self.assertEqual(reason(ar.revise_adr, a, actor=OWNER, expected_revision=0, title=a.title),
                         ('no_change', 'adr'))
        self.assertEqual(reason(ar.revise_adr, accepted(), actor=OWNER, expected_revision=1, title='x'),
                         ('adr_not_proposed', 'adr.status'))

    def test_canonical_round_trip(self):
        old = accepted()
        for a in (adr(), old, adr(decision=None, rationale=None, consequences=(), supersedes='adr-x')):
            back = ar.adr_from_canonical(ar.adr_canonical(a))
            self.assertEqual((back, back.content_hash), (a, a.content_hash))
        for bad in ({}, dict(ar.adr_canonical(old), status='DONE'), dict(ar.adr_canonical(old), approval=['x']),
                    dict(ar.adr_canonical(old), matrix=[['opt-sqlite']])):
            self.assertEqual(reason(ar.adr_from_canonical, bad), ('malformed_adr', 'adr'))


class DesignTests(unittest.TestCase):
    def setUp(self):
        self.base = cf.demo_baseline(P)
        self.adrs = (accepted(),)

    def test_a_well_formed_design(self):
        d = design()
        self.assertEqual((d.state, d.version, d.revision), (DesignState.DRAFT, 1, 0))
        self.assertEqual([e.id for e in d.elements], ['c-booking', 'd-booking', 'p-store'])
        self.assertEqual(design(elements=tuple(reversed(elements()))).content_hash, d.content_hash)

    def test_refusals(self):
        e = elements()[0]
        cases = [
            (lambda: design(elements=()), ('elements_required', 'design.elements')),
            (lambda: design(elements=[e]), ('invalid_section', 'design.elements')),
            (lambda: design(elements=(e, e)), ('duplicate_element', 'design.elements')),
            (lambda: design(baseline=(1, 'a' * 64)), ('baseline_ref_required', 'design.baseline')),
            (lambda: BaselineRef(0, 'a' * 64), ('invalid_sequence', 'design.baseline')),
            (lambda: BaselineRef(1, 'A' * 64), ('invalid_hash', 'design.baseline')),
            (lambda: replace(e, requirement_ids=()), ('invalid_trace', 'element.requirement_ids')),
            (lambda: replace(e, adr_ids=('adr-x', 'adr-x')), ('invalid_trace', 'element.adr_ids')),
            (lambda: replace(e, kind='COMPONENT'), ('invalid_kind', 'element.kind')),
            (lambda: replace(e, responsibility=''), ('invalid_text', 'element.responsibility')),
            (lambda: design(version=0), ('invalid_version', 'design')),
            (lambda: design(state='DRAFT'), ('invalid_state', 'design.state')),
            (lambda: design(state=DesignState.APPROVED), ('approval_only_when_approved', 'design.approval')),
            (lambda: design(approval=ar.DesignApproval('T', 'owner', 1, 'a' * 64)),
             ('approval_only_when_approved', 'design.approval')),
        ]
        for build, want in cases:
            with self.subTest(want=want):
                self.assertEqual(reason(build), want)

    def test_blockers(self):
        self.assertEqual(ar.design_blockers(design(), self.adrs, self.base), ())
        self.assertEqual(ar.design_blockers(design(), self.adrs, None), (('design', 'no_active_baseline'),))
        self.assertEqual(ar.design_blockers(design(), self.adrs, cf.demo_baseline('other')),
                         (('design', 'cross_project'),))
        moved = replace(self.base, approval_ref='TEST-OTHER')
        self.assertEqual(ar.design_blockers(design(), self.adrs, moved), (('design', 'baseline_changed'),))
        self.assertEqual(ar.design_blockers(design(base=replace(self.base, seq=2)), self.adrs, self.base),
                         (('design', 'baseline_changed'),))
        forged = design(baseline=BaselineRef(2, self.base.content_hash))      # right hash, wrong seq
        self.assertEqual(ar.design_blockers(forged, self.adrs, self.base), (('design', 'baseline_changed'),))
        odd = (DesignElement('c-x', ElementKind.COMPONENT, 'X', 'x', ('r-ghost',), ('adr-ghost', 'adr-open')),)
        self.assertEqual(ar.design_blockers(design(elements=odd), self.adrs + (adr(id='adr-open'),), self.base),
                         (('c-x', 'adr_not_accepted'), ('c-x', 'outside_baseline'), ('c-x', 'unknown_adr'),
                          ('r-booking', 'requirement_not_designed')))
        foreign = accepted(adr(project_id='other'), cf.demo_baseline('other'))
        self.assertEqual(ar.design_blockers(design(), (foreign,), self.base), (('c-booking', 'unknown_adr'),))

    def test_hg03_approval(self):
        d = ar.approve_design(design(), self.adrs, self.base, actor=OWNER, expected_revision=0, ref='TEST-HG03')
        self.assertEqual((d.state, d.revision, d.approval),
                         (DesignState.APPROVED, 1, ar.DesignApproval('TEST-HG03', 'owner', 1, design().content_hash)))
        self.assertTrue(ar.design_approved(d, self.adrs, self.base))
        self.assertFalse(ar.design_approved(design(), self.adrs, self.base))
        self.assertEqual(reason(ar.approve_design, design(), self.adrs, self.base, actor=AGENT, expected_revision=0,
                                ref='T'), ('owner_required', 'HG-03'))
        self.assertEqual(reason(ar.approve_design, design(), self.adrs, self.base, actor=OWNER, expected_revision=4,
                                ref='T'), ('stale_revision', None))
        self.assertEqual(reason(ar.approve_design, design(), (), self.base, actor=OWNER, expected_revision=0,
                                ref='T'), ('design_blocked', 'unknown_adr'))
        self.assertEqual(reason(ar.approve_design, d, self.adrs, self.base, actor=OWNER, expected_revision=1,
                                ref='T'), ('design_not_draft', 'design.state'))

    def test_approval_stops_counting_when_inputs_change(self):
        d = ar.approve_design(design(), self.adrs, self.base, actor=OWNER, expected_revision=0, ref='TEST-HG03')
        self.assertFalse(ar.design_approved(replace(d, elements=elements()[:2]), self.adrs, self.base))
        new = accepted(adr(id='adr-storage-2', supersedes='adr-storage'), adrs=self.adrs)
        gone = ar.supersede_adr(self.adrs[0], new, actor=OWNER, expected_revision=1, ref='T')
        self.assertFalse(ar.design_approved(d, (gone, new), self.base))
        r = bl.reopen((self.base,), NOW, actor=OWNER, change_ref='CR-1', reason='change')
        self.assertFalse(ar.design_approved(d, self.adrs, bl.active((self.base, r))))

    def test_revise(self):
        d = ar.approve_design(design(), self.adrs, self.base, actor=OWNER, expected_revision=0, ref='TEST-HG03')
        new = ar.revise_design(d, actor=AGENT, expected_revision=1, elements=elements()[:2])
        self.assertEqual((new.state, new.version, new.revision, new.approval), (DesignState.DRAFT, 2, 2, None))
        self.assertEqual(reason(ar.revise_design, d, actor=SYSTEM, expected_revision=1, elements=elements()[:2]),
                         ('owner_or_agent_required', 'actor'))
        self.assertEqual(reason(ar.revise_design, d, actor=OWNER, expected_revision=0, elements=elements()[:2]),
                         ('stale_revision', None))
        self.assertEqual(reason(ar.revise_design, d, actor=OWNER, expected_revision=1, state=DesignState.DRAFT),
                         ('unknown_field', 'design'))
        self.assertEqual(reason(ar.revise_design, d, actor=OWNER, expected_revision=1, elements=d.elements),
                         ('no_change', 'design'))

    def test_canonical_round_trip(self):
        d = ar.approve_design(design(), self.adrs, self.base, actor=OWNER, expected_revision=0, ref='TEST-HG03')
        for x in (design(), d):
            back = ar.design_from_canonical(ar.design_canonical(x))
            self.assertEqual((back, back.content_hash), (x, x.content_hash))
        for bad in ({}, dict(ar.design_canonical(d), state='X'), dict(ar.design_canonical(d), elements=[['c']])):
            self.assertEqual(reason(ar.design_from_canonical, bad), ('malformed_design', 'design'))


# --- the Architecture engine boundary --------------------------------------------------------------------------
def adr_proposal(**overrides):
    a = adr()
    p = {'kind': 'adr', 'id': 'adr-cache', 'title': a.title, 'context': a.context,
         'options': [[o.id, o.title, o.summary, list(o.pros), list(o.cons)] for o in a.options],
         'criteria': [[c.id, c.statement] for c in a.criteria],
         'matrix': [[c.option_id, c.criterion_id, c.rating.value, c.note] for c in a.matrix],
         'requirement_ids': ['r-booking'], 'decision': 'opt-sqlite', 'rationale': 'Durable',
         'consequences': ['A migration']}
    p.update(overrides)
    return p


def design_proposal(**overrides):
    p = {'kind': 'design', 'id': 'design-proposed',
         'elements': [['c-booking', 'COMPONENT', 'Booking service', 'Refuses overlaps', ['r-booking'], []]]}
    p.update(overrides)
    return p


class FakeArchitect:
    """A deterministic stand-in for the Architecture engine: returns the proposals it was given."""

    def __init__(self, proposals, outcome=EngineOutcome.SUCCEEDED):
        self.proposals, self.outcome, self.requests = proposals, outcome, []

    def describe(self):
        return EngineDescriptor('architect', '1.0.0', {ca.OPERATION: ca.SCHEMA_VERSION})

    def execute(self, request, ctx):
        check_request_supported(self.describe(), request)
        self.requests.append(request)
        error = None if self.outcome is EngineOutcome.SUCCEEDED else \
            ErrorInfo('engine.failed', ErrorClass.RETRYABLE, 'The engine failed.')
        return EngineResult(request.execution_id, self.outcome, tuple(self.proposals), error=error)


class EngineBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.base, self.req = cf.demo_baseline(P), cf.demo_requirement(P)

    def run_engine(self, *proposals, outcome=EngineOutcome.SUCCEEDED, adrs=()):
        engine = FakeArchitect(proposals, outcome)
        self.assertIsInstance(engine, EnginePort)
        result = engine.execute(ca.architecture_request('exec-1', self.base, (self.req,)), None)
        return ca.admit(result, project_id=P, baseline=self.base, adrs=adrs)

    def test_the_request_carries_only_the_baselined_needs(self):
        r = ca.architecture_request('exec-1', self.base, (self.req, cf.demo_requirement('other')))
        self.assertEqual((r.operation, r.schema_version), ('architecture.propose', 1))
        self.assertEqual(dict(r.payload)['baseline'], (self.base.seq, self.base.content_hash))
        self.assertEqual(dict(r.payload)['requirements'], (('r-booking', 1, self.req.statement),))
        self.assertEqual(reason(ca.architecture_request, 'exec-1', None, (self.req,)),
                         ('no_active_baseline', 'architecture'))
        self.assertEqual(reason(ca.architecture_request, 'exec-1', self.base, (cf.demo_requirement('other'),)),
                         ('requirement_missing', 'r-booking'))
        changed = replace(self.req, statement='Something else')
        self.assertEqual(reason(ca.architecture_request, 'exec-1', self.base, (changed,)),
                         ('requirement_missing', 'r-booking'))

    def test_proposals_are_admitted_as_proposed_and_draft(self):
        got = self.run_engine(adr_proposal(), design_proposal(project_id=P))
        self.assertEqual(got.refused, ())
        a, d = got.admitted
        self.assertEqual((a.project_id, a.id, a.status, a.version, a.approval), (P, 'adr-cache', AdrStatus.PROPOSED,
                                                                                1, None))
        self.assertEqual((d.state, d.baseline), (DesignState.DRAFT, BaselineRef(self.base.seq, self.base.content_hash)))
        open_adr = self.run_engine(adr_proposal(decision=None, rationale=None, consequences=[], supersedes='adr-x'))
        self.assertEqual((open_adr.refused, open_adr.admitted[0].supersedes), ((), 'adr-x'))

    def test_each_refusal(self):
        cases = [
            ({'kind': 'requirement', 'id': 'r-new'}, 'not_a_design_proposal'),
            ({'kind': 'baseline'}, 'not_a_design_proposal'),
            ({'id': 'adr-x'}, 'not_a_design_proposal'),
            (adr_proposal(status='ACCEPTED'), 'claims_authority'),
            (adr_proposal(approval=['owner']), 'claims_authority'),
            (adr_proposal(version=1), 'claims_authority'),
            (design_proposal(state='APPROVED'), 'claims_authority'),
            (design_proposal(baseline=[9, 'a' * 64]), 'claims_authority'),
            (adr_proposal(revision=0), 'claims_authority'),
            (adr_proposal(note='hi'), 'unexpected_field'),
            (design_proposal(decision='x'), 'unexpected_field'),
            (adr_proposal(project_id='other'), 'cross_project'),
            (adr_proposal(options=adr_proposal()['options'][:1]), 'malformed_proposal'),
            (adr_proposal(matrix=[['opt-sqlite']]), 'malformed_proposal'),
            (design_proposal(elements=[['c-x', 'SERVICE', 'X', 'x', ['r-booking'], []]]), 'malformed_proposal'),
            (adr_proposal(requirement_ids=['r-booking', 'r-billing']), 'outside_baseline'),
            (design_proposal(elements=[['c-x', 'COMPONENT', 'X', 'x', ['r-billing'], []]]), 'outside_baseline'),
            (adr_proposal(id='adr-storage'), 'duplicate_id'),
        ]
        for proposal, want in cases:
            with self.subTest(want=want):
                got = self.run_engine(proposal, adrs=(adr(),))
                self.assertEqual((got.admitted, got.refused), ((), ((0, want),)))

    def test_a_design_names_the_active_baseline_after_a_reopen(self):
        r = bl.reopen((self.base,), NOW, actor=OWNER, change_ref='CR-1', reason='change')
        third = cf.demo_baseline(P, (self.base, r))
        self.base = third
        got = self.run_engine(design_proposal())
        self.assertEqual(got.admitted[0].baseline, BaselineRef(3, third.content_hash))

    def test_one_result_cannot_propose_the_same_adr_twice(self):
        got = self.run_engine(adr_proposal(), adr_proposal(title='Again'))
        self.assertEqual((len(got.admitted), got.refused), (1, ((1, 'duplicate_id'),)))

    def test_another_projects_adr_does_not_block_an_id(self):
        got = self.run_engine(adr_proposal(id='adr-storage'), adrs=(adr(project_id='other'),))
        self.assertEqual(got.refused, ())

    def test_a_failed_engine_admits_nothing(self):
        got = self.run_engine(adr_proposal(), outcome=EngineOutcome.FAILED)
        self.assertEqual((got.admitted, got.refused), ((), ((0, 'engine_failed'),)))

    def test_admission_needs_the_active_baseline_and_a_result(self):
        result = FakeArchitect([adr_proposal()]).execute(ca.architecture_request('e', self.base, (self.req,)), None)
        self.assertEqual(reason(ca.admit, result, project_id=P, baseline=None, adrs=()),
                         ('no_active_baseline', 'architecture'))
        self.assertEqual(reason(ca.admit, result, project_id='other', baseline=self.base, adrs=()),
                         ('no_active_baseline', 'architecture'))
        self.assertEqual(reason(ca.admit, {'proposals': []}, project_id=P, baseline=self.base, adrs=()),
                         ('not_an_engine_result', 'architecture'))

    def test_admitting_and_recording_proposals_leaves_the_baseline_unchanged(self):
        store = MemoryStore()
        store.register_project(P)
        cf.register_baseline(store, P)
        with store.read() as r:
            before = (r.baselines(P), r.requirements(P), r.product_definitions(P), r.business_analyses(P))
            base = r.active_baseline(P)
        got = ca.admit(FakeArchitect([adr_proposal(), design_proposal()]).execute(
            ca.architecture_request('e', base, (self.req,)), None), project_id=P, baseline=base, adrs=())
        store.register_adr(got.admitted[0])
        store.register_design(got.admitted[1])
        with store.read() as r:
            self.assertEqual((r.baselines(P), r.requirements(P), r.product_definitions(P), r.business_analyses(P)),
                             before)
            self.assertEqual([a.status for a in r.adrs(P)], [AdrStatus.PROPOSED])


# --- storage ----------------------------------------------------------------------------------------------------
class ArchitectureStoreTests:
    def make_store(self):
        s = MemoryStore()
        for p in (P, 'other'):
            s.register_project(p)
        return s

    def setUp(self):
        self.s = self.make_store()

    def read(self, fn, *args):
        with self.s.read() as r:
            return getattr(r, fn)(*args)

    def test_round_trip_latest_revision_wins(self):
        a = adr()
        self.s.register_adr(a)
        self.s.register_adr(accepted(a))
        self.s.register_design(design())
        self.assertEqual(self.read('adrs', P), (accepted(a),))
        self.assertEqual(self.read('designs', P), (design(),))
        self.assertEqual((self.read('adrs', 'other'), self.read('designs', 'other')), ((), ()))

    def test_refusals(self):
        self.s.register_adr(adr())
        self.s.register_design(design())
        cases = [('register_adr', adr(), 'adr_write_rejected'), ('register_adr', replace(adr(), revision=2),
                                                                 'adr_write_rejected'),
                 ('register_adr', design(), 'not_an_adr'), ('register_adr', adr(project_id='ghost'), 'unknown_project'),
                 ('register_design', design(), 'design_write_rejected'),
                 ('register_design', replace(design(), revision=3), 'design_write_rejected'),
                 ('register_design', adr(), 'not_a_design'),
                 ('register_design', design(project_id='ghost'), 'unknown_project')]
        for fn, rec, code in cases:
            with self.subTest(fn=fn, code=code), self.assertRaises(ContractError) as e:
                getattr(self.s, fn)(rec)
            self.assertEqual(e.exception.reason, code)
        self.assertEqual((self.read('adrs', P), self.read('designs', P)), ((adr(),), (design(),)))


class MemoryArchitectureStore(ArchitectureStoreTests, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteArchitectureStore(ArchitectureStoreTests, unittest.TestCase):
    def make_store(self):
        self.path = temp_db(self)
        s = SQLiteStore(self.path)
        self.addCleanup(s.close)
        for p in (P, 'other'):
            s.register_project(p)
        return s

    def raw(self):
        con = sqlite3.connect(self.path)
        self.addCleanup(con.close)
        return con

    def test_rows_are_append_only(self):
        self.s.register_adr(adr())
        self.s.register_design(design())
        con = self.raw()
        for table in ('adr_version', 'design_version'):
            for sql in ("UPDATE %s SET body_json='{}'" % table, 'DELETE FROM %s' % table):
                with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError) as e:
                    con.execute(sql)
                self.assertIn('append_only', str(e.exception))

    def test_the_database_refuses_out_of_order_and_unbound_rows(self):
        self.s.register_adr(adr())
        self.s.register_design(design())
        con = self.raw()
        for sql, args, msg in (
                ("INSERT INTO adr_version VALUES (?,'adr-storage',0,1,'PROPOSED',?,?)", (P, 'a' * 64, '{}'),
                 'adr_out_of_order'),
                ("INSERT INTO design_version VALUES (?,'design-main',0,1,'DRAFT',?,?)",
                 (P, 'a' * 64, '{"approval":null}'), 'design_out_of_order')):
            with self.assertRaises(sqlite3.IntegrityError) as e:
                con.execute(sql, args)
            self.assertIn(msg, str(e.exception))
        for sql, args in (("INSERT INTO adr_version VALUES (?,'adr-x',0,1,'ACCEPTED',?,?)", (P, 'a' * 64, '{}')),
                          ("INSERT INTO adr_version VALUES (?,'adr-y',0,1,'PROPOSED',?,?)",
                           (P, 'a' * 64, '{"approval":["x"]}')),
                          ("INSERT INTO design_version VALUES (?,'d-x',0,1,'APPROVED',?,?)",
                           (P, 'a' * 64, '{"approval":null}'))):
            with self.subTest(args=args), self.assertRaises(sqlite3.IntegrityError):
                con.execute(sql, args)

    def test_altered_or_moved_bodies_are_detected(self):
        self.s.register_adr(adr())
        self.s.register_design(design())
        con = self.raw()
        for table in ('adr_version', 'design_version'):
            con.execute('DROP TRIGGER %s_write_once_u' % table)
        con.execute("UPDATE adr_version SET body_json=replace(body_json,'Lost on restart','Fine')")
        con.execute("UPDATE design_version SET project_id='other'")
        con.commit()
        for fn, project, code in (('adrs', P, 'adr_hash_mismatch'), ('designs', 'other', 'design_hash_mismatch')):
            with self.subTest(fn=fn), self.assertRaises(ContractError) as e:
                self.read(fn, project)
            self.assertEqual(e.exception.reason, code)

    def test_survives_a_restart(self):
        self.s.register_adr(adr())
        self.s.register_adr(accepted())
        self.s.register_design(design())
        self.s.close()
        again = SQLiteStore(self.path)
        self.addCleanup(again.close)
        with again.read() as r:
            self.assertEqual((r.adrs(P), r.designs(P)), ((accepted(),), (design(),)))


if __name__ == '__main__':
    unittest.main()
