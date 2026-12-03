"""WP-P05-02 product definition (INT-06/INT-07) and the HG-02 requirement baseline (TRACE-01): PRD scope and
exclusions traced both ways; owner-only approval bound to version and content hash; the baseline freeze, HG-08 reopen
and the contract check; intent model snapshots; storage on both stores; the run-start preflight. Synthetic, offline."""
import os
import sqlite3
import sys
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import contract_fixtures as cf                                                            # noqa: E402
import test_core as tc                                                                    # noqa: E402
from test_sqlite_store import dump, temp_db                                               # noqa: E402
from mtac.domain import baseline as bl                                                    # noqa: E402
from mtac.domain import business as ba                                                    # noqa: E402
from mtac.domain import interview as iv                                                   # noqa: E402
from mtac.domain import product as pd                                                     # noqa: E402
from mtac.domain import project as pj                                                     # noqa: E402
from mtac.domain.common import Actor, ActorKind, DomainError                              # noqa: E402
from mtac.domain.contract import RequirementRef                                           # noqa: E402
from mtac.domain.intent import (Dimension, IntentItem, IntentKind, Uncertainty,           # noqa: E402
                                model_canonical, model_from_canonical)
from mtac.domain.requirement import Requirement, RequirementState, transition             # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore                                  # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                  # noqa: E402
from mtac.ports.messages import ContractError, ResultStatus                               # noqa: E402

WINDOWS = os.name == 'nt'
P, NOW = 'demo', cf.DESIGN_AT
OWNER, AGENT, SYSTEM = cf.OWNER, Actor(ActorKind.AGENT, 'analyst'), Actor(ActorKind.SYSTEM, 'core')
S = RequirementState


def reason(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except DomainError as exc:
        return exc.reason, exc.subject
    return None


def approved_req(rid, project=P, statement=None):
    req = Requirement(project, rid, statement or 'Requirement ' + rid, ('i-booking',), S.CAPTURED)
    for i, to in enumerate((S.CONFIRMED, S.APPROVED)):
        req, _ = transition(req, to, actor=OWNER, expected_revision=i, ref='TEST-REQ')
    return req


def chain(project=P):
    model, req = cf.demo_model(project), cf.demo_requirement(project)
    brd = cf.demo_brd(project, model)
    return model, brd, req


def prd_draft(brd, **overrides):
    terms = dict(scope=(pd.ScopeItem('sc-booking', 'Book a room; refuse an overlap', ('o-no-double',),
                                     ('r-booking',)),),
                 exclusions=(pd.Exclusion('x-billing', 'No billing', 'Not asked for'),))
    terms.update(overrides)
    return pd.ProductDefinition(brd.project_id, 'prd-main', pd.DocRef(brd.id, brd.version, brd.content_hash),
                                **terms)


class PrdConstructionTests(unittest.TestCase):
    def setUp(self):
        self.model, self.brd, self.req = chain()

    def test_a_well_formed_draft(self):
        p = prd_draft(self.brd)
        self.assertEqual((p.state, p.version, p.revision, p.approval), (pd.PrdState.DRAFT, 1, 0, None))
        self.assertEqual((p.scoped_requirements, p.excluded_requirements), (frozenset({'r-booking'}), frozenset()))
        two = (pd.ScopeItem('sc-b', 'b', ('o-no-double',), ('r-booking',)),
               pd.ScopeItem('sc-a', 'a', ('o-no-double',), ('r-booking',)))
        self.assertEqual([s.id for s in prd_draft(self.brd, scope=two).scope], ['sc-a', 'sc-b'])
        self.assertEqual(prd_draft(self.brd, scope=two).content_hash,
                         prd_draft(self.brd, scope=tuple(reversed(two))).content_hash)
        self.assertNotEqual(prd_draft(self.brd).content_hash, prd_draft(self.brd, exclusions=()).content_hash)

    def test_refusals(self):
        s = prd_draft(self.brd).scope[0]
        good_ref = pd.DocRef('brd-main', 1, 'a' * 64)
        cases = [
            (lambda: replace(s, objective_ids=()), ('invalid_trace', 'scope.objective_ids')),
            (lambda: replace(s, requirement_ids=()), ('invalid_trace', 'scope.requirement_ids')),
            (lambda: replace(s, requirement_ids=('r-a', 'r-a')), ('invalid_trace', 'scope.requirement_ids')),
            (lambda: replace(s, requirement_ids=['r-a']), ('invalid_trace', 'scope.requirement_ids')),
            (lambda: replace(s, statement=' '), ('invalid_text', 'scope.statement')),
            (lambda: pd.Exclusion('x-a', 'No billing', ''), ('invalid_text', 'exclusion.rationale')),
            (lambda: pd.Exclusion('x-a', 'No billing', 'why', ('r-a', 'r-a')),
             ('invalid_trace', 'exclusion.requirement_ids')),
            (lambda: prd_draft(self.brd, scope=()), ('scope_required', 'prd.scope')),
            (lambda: prd_draft(self.brd, scope=[s]), ('invalid_section', 'prd.scope')),
            (lambda: prd_draft(self.brd, exclusions=(s,)), ('invalid_section', 'prd.exclusions')),
            (lambda: prd_draft(self.brd, exclusions=(pd.Exclusion('sc-booking', 'x', 'y'),)),
             ('duplicate_element', 'prd')),
            (lambda: replace(prd_draft(self.brd), brd='brd-main'), ('brd_ref_required', 'prd.brd')),
            (lambda: replace(prd_draft(self.brd), version=0), ('invalid_version', 'prd')),
            (lambda: replace(prd_draft(self.brd), revision=-1), ('invalid_version', 'prd')),
            (lambda: replace(prd_draft(self.brd), state='DRAFT'), ('invalid_state', 'prd.state')),
            (lambda: replace(prd_draft(self.brd), state=pd.PrdState.APPROVED),
             ('approval_only_when_approved', 'prd.approval')),
            (lambda: replace(prd_draft(self.brd), approval=pd.PrdApproval('TEST', 'owner', 1, 'a' * 64)),
             ('approval_only_when_approved', 'prd.approval')),
            (lambda: replace(good_ref, version=0), ('invalid_version', 'ref.version')),
            (lambda: replace(good_ref, content_hash='A' * 64), ('invalid_hash', 'ref.content_hash')),
        ]
        for build, want in cases:
            with self.subTest(want=want):
                self.assertEqual(reason(build), want)


class PrdBlockerTests(unittest.TestCase):
    def setUp(self):
        self.model, self.brd, self.req = chain()

    def blockers(self, prd, reqs=None, brd=None, model=None):
        return pd.blockers(prd, brd or self.brd, model or self.model,
                           (self.req,) if reqs is None else reqs, NOW)

    def test_the_demo_prd_has_no_blockers(self):
        self.assertEqual(self.blockers(prd_draft(self.brd)), ())

    def test_another_projects_brd(self):
        _, other, _ = chain('other')
        self.assertEqual(self.blockers(prd_draft(self.brd), brd=other), (('prd', 'cross_project'),))

    def test_a_brd_with_other_content_at_the_same_version(self):
        same_version = replace(self.brd, constraints=(ba.Constraint('c-x', 'Runs offline', ('i-booking',)),))
        self.assertEqual((same_version.id, same_version.version), (self.brd.id, self.brd.version))
        self.assertEqual(self.blockers(prd_draft(self.brd), brd=same_version), (('prd', 'brd_changed'),))

    def test_a_changed_brd(self):
        new = ba.revise(self.brd, actor=AGENT, expected_revision=self.brd.revision,
                        constraints=(ba.Constraint('c-x', 'Runs offline', ('i-booking',)),))
        self.assertEqual(self.blockers(prd_draft(self.brd), brd=new), (('prd', 'brd_changed'),))

    def test_a_brd_that_no_longer_holds_for_the_model(self):
        changed = self.model.add(IntentItem(P, 'i-extra', Dimension.BUSINESS_OBJECTIVES, IntentKind.EXPLICIT,
                                            'Staff book rooms', cf._span('Front-desk staff')))
        self.assertIn(('prd', 'brd_not_approved'), self.blockers(prd_draft(self.brd), model=changed))

    def test_scope_trace_problems(self):
        captured = Requirement(P, 'r-new', 'New', ('i-booking',), S.CAPTURED)
        prd = prd_draft(self.brd, scope=(
            pd.ScopeItem('sc-booking', 's', ('o-no-double', 'o-ghost'), ('r-booking', 'r-ghost', 'r-new')),))
        self.assertEqual(self.blockers(prd, (self.req, captured)),
                         (('sc-booking', 'requirement_not_approved'), ('sc-booking', 'unknown_objective'),
                          ('sc-booking', 'unknown_requirement')))

    def test_exclusions_bind_and_must_name_known_requirements(self):
        prd = prd_draft(self.brd, exclusions=(pd.Exclusion('x-a', 'Not this', 'why', ('r-booking', 'r-ghost')),))
        self.assertEqual(self.blockers(prd), (('sc-booking', 'excluded_in_scope'), ('x-a', 'unknown_requirement')))

    def test_every_objective_is_served(self):
        brd = ba.approve(replace(ba.revise(self.brd, actor=AGENT, expected_revision=self.brd.revision,
                                           objectives=self.brd.objectives + (ba.Objective(
                                               'o-more', 'Second', 'm', 't', ('s-staff',), ('i-booking',)),)),
                                 ), self.model, actor=OWNER, expected_revision=self.brd.revision + 1, ref='TEST')
        prd = prd_draft(brd)
        self.assertEqual(self.blockers(prd, brd=brd), (('o-more', 'objective_not_served'),))

    def test_every_live_requirement_is_placed(self):
        extra, gone = approved_req('r-extra'), approved_req('r-gone')
        gone, _ = transition(gone, S.DEFERRED, actor=OWNER, expected_revision=gone.revision, ref='TEST')
        self.assertEqual(self.blockers(prd_draft(self.brd), (self.req, extra, gone)),
                         (('r-extra', 'requirement_not_placed'),))
        placed = prd_draft(self.brd, exclusions=(pd.Exclusion('x-extra', 'Later', 'Phase two', ('r-extra',)),))
        self.assertEqual(self.blockers(placed, (self.req, extra, gone)), ())

    def test_another_projects_requirements_are_ignored(self):
        self.assertEqual(self.blockers(prd_draft(self.brd), (self.req, approved_req('r-x', 'other'))), ())
        self.assertEqual(self.blockers(prd_draft(self.brd), (cf.demo_requirement('other'),)),
                         (('sc-booking', 'unknown_requirement'),))


class PrdLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.model, self.brd, self.req = chain()
        self.prd = prd_draft(self.brd)

    def approve(self, prd=None, actor=OWNER, reqs=None, **kw):
        prd = prd or self.prd
        kw.setdefault('expected_revision', prd.revision)
        return pd.approve(prd, self.brd, self.model, (self.req,) if reqs is None else reqs, NOW, actor=actor,
                          ref='TEST-PRD', **kw)

    def test_approval_binds_version_and_content(self):
        a = self.approve()
        self.assertEqual((a.state, a.revision, a.approval),
                         (pd.PrdState.APPROVED, 1, pd.PrdApproval('TEST-PRD', 'owner', 1, self.prd.content_hash)))
        self.assertTrue(pd.approved(a, self.brd, self.model, (self.req,), NOW))
        self.assertFalse(pd.approved(self.prd, self.brd, self.model, (self.req,), NOW))

    def test_only_the_owner_approves(self):
        self.assertEqual(reason(self.approve, actor=AGENT), ('owner_required', 'prd'))
        self.assertEqual(reason(self.approve, actor=SYSTEM), ('owner_required', 'prd'))
        self.assertEqual(reason(self.approve, actor='owner'), ('actor_required', None))

    def test_approval_is_refused_while_blocked_stale_or_already_approved(self):
        self.assertEqual(reason(self.approve, reqs=(self.req, approved_req('r-extra'))),
                         ('prd_blocked', 'requirement_not_placed'))
        self.assertEqual(reason(self.approve, expected_revision=5), ('stale_revision', None))
        a = self.approve()
        self.assertEqual(reason(self.approve, a), ('prd_not_draft', 'prd.state'))

    def test_revision_by_owner_or_agent_drops_the_approval(self):
        a = self.approve()
        new = pd.revise(a, actor=AGENT, expected_revision=1, exclusions=())
        self.assertEqual((new.state, new.version, new.revision, new.approval), (pd.PrdState.DRAFT, 2, 2, None))
        self.assertEqual(reason(pd.revise, a, actor=SYSTEM, expected_revision=1, exclusions=()),
                         ('owner_or_agent_required', 'actor'))
        self.assertEqual(reason(pd.revise, a, actor=OWNER, expected_revision=0, exclusions=()),
                         ('stale_revision', None))
        self.assertEqual(reason(pd.revise, a, actor=OWNER, expected_revision=1, state=pd.PrdState.APPROVED),
                         ('unknown_field', 'prd'))
        self.assertEqual(reason(pd.revise, a, actor=OWNER, expected_revision=1, scope=a.scope),
                         ('no_change', 'prd'))

    def test_approval_stops_counting_when_its_inputs_change(self):
        a = self.approve()
        tampered = replace(a, exclusions=())                          # content changed, approval kept
        self.assertFalse(pd.approved(tampered, self.brd, self.model, (self.req,), NOW))
        self.assertFalse(pd.approved(a, self.brd, self.model, (self.req, approved_req('r-extra')), NOW))
        expiring = replace(self.req, approval=replace(self.req.approval, expires_at=NOW - timedelta(seconds=1)))
        self.assertFalse(pd.approved(a, self.brd, self.model, (expiring,), NOW))

    def test_canonical_round_trip(self):
        for p in (self.prd, self.approve()):
            back = pd.prd_from_canonical(pd.prd_canonical(p))
            self.assertEqual((back, back.content_hash), (p, p.content_hash))
        for bad in ({}, {'project_id': P}, dict(pd.prd_canonical(self.prd), state='GONE'),
                    dict(pd.prd_canonical(self.prd), scope=[['sc-a', 's']])):
            self.assertEqual(reason(pd.prd_from_canonical, bad), ('malformed_prd', 'prd'))


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.model, self.brd, self.req = chain()
        self.prd = cf.demo_prd(P, self.brd, self.model, (self.req,))
        self.ready = cf.demo_readiness(P, (self.req,))

    def freeze(self, history=(), actor=OWNER, ready=None, prd=None, brd=None, reqs=None, model=None):
        return bl.freeze(model or self.model, brd or self.brd, prd or self.prd,
                         (self.req,) if reqs is None else reqs, self.ready if ready is None else ready, NOW,
                         history=history, actor=actor, ref='TEST-HG02')

    def test_freeze_binds_the_design_chain_by_hash(self):
        b = self.freeze()
        self.assertEqual((b.project_id, b.seq, b.intent_hash, b.approval_ref, b.approver_id, b.frozen_at),
                         (P, 1, self.model.content_hash, 'TEST-HG02', 'owner', NOW))
        self.assertEqual((b.brd, b.prd), (pd.DocRef(self.brd.id, 1, self.brd.content_hash),
                                          pd.DocRef(self.prd.id, 1, self.prd.content_hash)))
        self.assertEqual(b.requirements, (cf.requirement_ref(self.req),))
        self.assertEqual(b, cf.demo_baseline(P))
        self.assertEqual(bl.active((b,)), b)
        self.assertIsNone(bl.active(()))

    def test_freeze_names_the_current_requirement_version(self):
        from mtac.domain.requirement import revise
        new, _ = revise(self.req, statement='Bookings never overlap.', intent_ids=self.req.intent_ids, actor=OWNER,
                        expected_revision=self.req.revision)
        for to in (S.CONFIRMED, S.APPROVED):
            new, _ = transition(new, to, actor=OWNER, expected_revision=new.revision, ref='TEST-REQ')
        b = self.freeze(reqs=(new,), ready=cf.demo_readiness(P, (new,)))
        self.assertEqual(b.requirements, (RequirementRef('r-booking', 2, new.content_hash),))

    def test_freeze_refusals(self):
        not_ready = iv.baseline_readiness(P, (self.req,), (), ())
        self.assertEqual(reason(self.freeze, actor=AGENT), ('owner_required', 'HG-02'))
        self.assertEqual(reason(self.freeze, actor='owner'), ('actor_required', None))
        self.assertEqual(reason(self.freeze, ready=not_ready), ('baseline_not_ready', 'business_outcome_not_answered'))
        self.assertEqual(reason(self.freeze, ready=iv.BaselineReport(False, ())), ('baseline_not_ready', 'readiness'))
        self.assertEqual(reason(self.freeze, history=(self.freeze(),)), ('baseline_active', 'HG-08'))
        draft_brd = replace(self.brd, state=ba.BrdState.DRAFT, approval=None)
        self.assertEqual(reason(self.freeze, brd=draft_brd), ('brd_not_approved', 'baseline'))
        draft_prd = replace(self.prd, state=pd.PrdState.DRAFT, approval=None)
        self.assertEqual(reason(self.freeze, prd=draft_prd), ('prd_not_approved', 'baseline'))
        self.assertEqual(reason(self.freeze, reqs=(self.req, approved_req('r-extra'))),
                         ('prd_not_approved', 'baseline'))
        other_model = cf.demo_model('other')
        self.assertEqual(reason(self.freeze, model=other_model), ('cross_project', 'baseline'))

    def test_reopen_ends_the_active_baseline_and_a_new_freeze_follows(self):
        first = self.freeze()
        self.assertEqual(reason(bl.reopen, (first,), NOW, actor=AGENT, change_ref='CR-1', reason='change'),
                         ('owner_required', 'HG-08'))
        self.assertEqual(reason(bl.reopen, (), NOW, actor=OWNER, change_ref='CR-1', reason='change'),
                         ('no_active_baseline', 'HG-08'))
        r = bl.reopen((first,), NOW, actor=OWNER, change_ref='CR-1', reason='Add a waiting list')
        self.assertEqual((r.seq, r.reopens, r.change_ref, r.approver_id), (2, 1, 'CR-1', 'owner'))
        self.assertIsNone(bl.active((first, r)))
        self.assertEqual(reason(bl.reopen, (first, r), NOW, actor=OWNER, change_ref='CR-2', reason='again'),
                         ('no_active_baseline', 'HG-08'))
        second = self.freeze(history=(first, r))
        self.assertEqual((second.seq, bl.active((first, r, second))), (3, second))

    def test_the_hg02_transition_needs_an_active_freeze(self):
        b = self.freeze()
        r = bl.reopen((b,), NOW, actor=OWNER, change_ref='CR-1', reason='change')
        self.assertEqual(bl.transition_report((b,), P), iv.BaselineReport(True, ()))
        self.assertEqual(bl.transition_report((), P), iv.BaselineReport(False, ('no_active_baseline',)))
        self.assertEqual(bl.transition_report((b, r), P), iv.BaselineReport(False, ('no_active_baseline',)))
        self.assertEqual(bl.transition_report((b,), 'other'), iv.BaselineReport(False, ('cross_project',)))
        project = pj.Project(P, 'Room booking')
        gate = pj.GateApproval('HG-02', 'TEST-HG02', OWNER, P)
        new, _ = pj.transition(project, pj.ProjectState.DESIGN, expected_revision=0, approval=gate,
                               baseline=bl.transition_report((b,), P))
        self.assertEqual(new.state, pj.ProjectState.DESIGN)
        self.assertEqual(reason(pj.transition, project, pj.ProjectState.DESIGN, expected_revision=0, approval=gate,
                                baseline=bl.transition_report((b, r), P)), ('baseline_not_ready', 'HG-02'))

    def test_construction_refusals(self):
        b = self.freeze()
        ref = cf.requirement_ref(self.req)
        cases = [
            (lambda: replace(b, seq=0), ('invalid_sequence', 'baseline.seq')),
            (lambda: replace(b, seq=True), ('invalid_sequence', 'baseline.seq')),
            (lambda: replace(b, intent_hash='x'), ('invalid_hash', 'baseline.intent_hash')),
            (lambda: replace(b, brd=None), ('doc_ref_required', 'baseline')),
            (lambda: replace(b, prd='prd-main'), ('doc_ref_required', 'baseline')),
            (lambda: replace(b, requirements=()), ('requirements_required', 'baseline.requirements')),
            (lambda: replace(b, requirements=[ref]), ('requirements_required', 'baseline.requirements')),
            (lambda: replace(b, requirements=(ref, ('r', 1, 'a' * 64))),
             ('requirements_required', 'baseline.requirements')),
            (lambda: replace(b, requirements=(ref, RequirementRef(ref.requirement_id, 2, 'b' * 64))),
             ('duplicate_requirement', 'baseline.requirements')),
            (lambda: replace(b, frozen_at=NOW.replace(tzinfo=None)), ('naive_or_missing_time', 'baseline.frozen_at')),
            (lambda: bl.BaselineReopen(P, 2, 2, 'CR-1', 'owner', 'why', NOW), ('invalid_sequence', 'reopen.reopens')),
            (lambda: bl.BaselineReopen(P, 2, 0, 'CR-1', 'owner', 'why', NOW), ('invalid_sequence', 'reopen.reopens')),
            (lambda: bl.BaselineReopen(P, 2, 1, 'CR-1', 'owner', ' ', NOW), ('invalid_text', 'reopen.reason')),
        ]
        for build, want in cases:
            with self.subTest(want=want):
                self.assertEqual(reason(build), want)
        many = replace(b, requirements=(RequirementRef('r-z', 1, 'a' * 64), RequirementRef('r-a', 1, 'b' * 64)))
        self.assertEqual([r.requirement_id for r in many.requirements], ['r-a', 'r-z'])
        self.assertNotEqual(many.content_hash, b.content_hash)

    def test_contract_findings(self):
        b, c = self.freeze(), cf.demo_contract(P)
        self.assertEqual(bl.contract_findings(c, b), ())
        self.assertEqual(bl.contract_findings(c, None), (('baseline', 'no_active_baseline'),))
        self.assertEqual(bl.contract_findings(cf.demo_contract('other'), b), (('baseline', 'cross_project'),))
        self.assertEqual(bl.contract_findings(cf.demo_contract(P, intent_hash='e' * 64), b),
                         (('contract', 'intent_changed'),))
        other = RequirementRef('r-booking', 2, self.req.content_hash)
        self.assertEqual(bl.contract_findings(cf.demo_contract(P, requirements=(other,)), b),
                         (('r-booking', 'outside_baseline'),))

    def test_canonical_round_trip(self):
        b = self.freeze()
        r = bl.reopen((b,), NOW, actor=OWNER, change_ref='CR-1', reason='change')
        for entry in (b, r):
            back = bl.entry_from_canonical(bl.entry_canonical(entry))
            self.assertEqual((back, back.content_hash), (entry, entry.content_hash))
        self.assertNotEqual(b.content_hash, r.content_hash)
        self.assertEqual(reason(bl.entry_canonical, 'x'), ('not_a_baseline_entry', 'baseline'))
        for bad in ({}, {'kind': 'OTHER'}, {'kind': 'FREEZE'}, dict(bl.entry_canonical(r), at='yesterday')):
            self.assertEqual(reason(bl.entry_from_canonical, bad), ('malformed_baseline', 'baseline'))


class IntentSnapshotTests(unittest.TestCase):
    def test_round_trip_keeps_the_hash(self):
        m = cf.demo_model(P).add(IntentItem(P, 'i-guess', Dimension.RISKS, IntentKind.INFERRED, 'Peaks on Monday',
                                            cf._span('book meeting rooms'), rationale='r', alternatives=('none',),
                                            uncertainty=Uncertainty.HIGH, facets=(('load.peak', 'monday'),)))
        from mtac.domain.brief import BriefSource, SourceKind
        from mtac.domain.intent import IntentModel
        m = IntentModel(m.brief.add(BriefSource(P, 'src-photo', SourceKind.IMAGE, 'Whiteboard photo', 'Room plan',
                                                'synthetic upload', NOW, 'c' * 64)), m.items)
        back = model_from_canonical(model_canonical(m))
        self.assertEqual(back.brief.source('src-photo').binary_sha256, 'c' * 64)
        self.assertEqual(back.content_hash, m.content_hash)
        self.assertEqual(back.brief.sources, m.brief.sources)
        self.assertEqual(back.items, m.items)

    def test_malformed(self):
        data = model_canonical(cf.demo_model(P))
        for bad in ({}, dict(data, sources=[['s']]), dict(data, items=[['i-x', 'DIM-99']])):
            self.assertEqual(reason(model_from_canonical, bad), ('malformed_intent_model', 'intent'))


class DesignStoreTests:
    """Intent snapshots, PRD versions and the baseline history, on each store."""

    def make_store(self):
        s = MemoryStore()
        for p in (P, 'other'):
            s.register_project(p)
        return s

    def setUp(self):
        self.s = self.make_store()
        self.model, self.brd, self.req = chain()
        self.prd = cf.demo_prd(P, self.brd, self.model, (self.req,))

    def read(self, fn, *args):
        with self.s.read() as r:
            return getattr(r, fn)(*args)

    def put_chain(self):
        self.s.register_intent_model(self.model)
        self.s.register_business_analysis(self.brd)
        self.s.register_product_definition(self.prd)

    def test_intent_snapshot(self):
        self.assertIsNone(self.read('intent_model', P, self.model.content_hash))
        self.assertEqual(self.s.register_intent_model(self.model), self.model.content_hash)
        self.assertEqual(self.s.register_intent_model(self.model), self.model.content_hash)     # idempotent
        got = self.read('intent_model', P, self.model.content_hash)
        self.assertEqual((got.content_hash, got.items), (self.model.content_hash, self.model.items))
        self.assertIsNone(self.read('intent_model', 'other', self.model.content_hash))
        for bad, code in ((self.brd, 'not_an_intent_model'), (cf.demo_model('ghost'), 'unknown_project')):
            with self.assertRaises(ContractError) as e:
                self.s.register_intent_model(bad)
            self.assertEqual(e.exception.reason, code)

    def test_prd_round_trip_order_and_isolation(self):
        draft = prd_draft(self.brd)
        self.s.register_product_definition(draft)
        self.s.register_product_definition(self.prd)
        self.assertEqual(self.read('product_definitions', P), (self.prd,))
        self.assertEqual(self.read('product_definitions', 'other'), ())
        for bad, code in ((self.prd, 'prd_write_rejected'), (replace(self.prd, revision=3), 'prd_write_rejected'),
                          (self.brd, 'not_a_prd'),
                          (replace(prd_draft(cf.demo_brd('ghost')), project_id='ghost'), 'unknown_project')):
            with self.assertRaises(ContractError) as e:
                self.s.register_product_definition(bad)
            self.assertEqual(e.exception.reason, code)

    def test_baseline_history(self):
        self.put_chain()
        b = cf.demo_baseline(P)
        self.assertEqual((self.read('baselines', P), self.read('active_baseline', P)), ((), None))
        self.s.register_baseline(b)
        self.assertEqual((self.read('baselines', P), self.read('active_baseline', P)), ((b,), b))
        r = bl.reopen((b,), NOW, actor=OWNER, change_ref='CR-1', reason='change')
        self.s.register_baseline(r)
        self.assertEqual((self.read('baselines', P), self.read('active_baseline', P)), ((b, r), None))
        again = cf.demo_baseline(P, (b, r))
        self.s.register_baseline(again)
        self.assertEqual(self.read('active_baseline', P), again)
        self.assertEqual(self.read('baselines', 'other'), ())

    def test_baseline_refusals(self):
        b = cf.demo_baseline(P)
        self.s.register_intent_model(self.model)
        self.s.register_business_analysis(self.brd)
        for entry, code in ((b, 'baseline_unknown_prd'), (replace(b, seq=2), 'baseline_write_rejected'),
                            (replace(b, intent_hash='e' * 64), 'baseline_unknown_intent'),
                            (replace(b, brd=pd.DocRef('brd-main', 2, b.brd.content_hash)), 'baseline_unknown_brd'),
                            (bl.BaselineReopen(P, 2, 1, 'CR-1', 'owner', 'x', NOW), 'baseline_write_rejected'),
                            ('x', 'not_a_baseline_entry'), (replace(b, project_id='ghost'), 'unknown_project')):
            with self.subTest(code=code), self.assertRaises(ContractError) as e:
                self.s.register_baseline(entry)
            self.assertEqual(e.exception.reason, code)
        self.s.register_product_definition(self.prd)
        self.s.register_baseline(b)
        r = bl.reopen((b,), NOW, actor=OWNER, change_ref='CR-1', reason='x')
        with self.assertRaises(ContractError) as e:
            self.s.register_baseline(replace(r, seq=3, reopens=2))           # gap
        self.assertEqual(e.exception.reason, 'baseline_write_rejected')
        self.s.register_baseline(r)
        with self.assertRaises(ContractError) as e:                           # nothing active to reopen
            self.s.register_baseline(bl.BaselineReopen(P, 3, 1, 'CR-2', 'owner', 'x', NOW))
        self.assertEqual(e.exception.reason, 'baseline_write_rejected')
        self.assertEqual(self.read('baselines', P), (b, r))

    def test_a_freeze_names_this_projects_records_only(self):
        self.put_chain()
        self.s.register_intent_model(cf.demo_model('other'))
        self.s.register_business_analysis(cf.demo_brd('other'))
        self.s.register_product_definition(cf.demo_prd('other'))
        foreign = replace(cf.demo_baseline('other'), project_id=P)          # same hashes, other project's records
        self.s.register_baseline(cf.demo_baseline('other'))
        with self.assertRaises(ContractError):
            self.s.register_baseline(replace(foreign, intent_hash='d' * 64))
        self.assertEqual(self.read('baselines', P), ())


class MemoryDesignStore(DesignStoreTests, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteDesignStore(DesignStoreTests, unittest.TestCase):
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
        con.execute('PRAGMA foreign_keys=ON')
        return con

    def test_rows_are_append_only(self):
        self.put_chain()
        self.s.register_baseline(cf.demo_baseline(P))
        con = self.raw()
        for table in ('intent_snapshot', 'prd_version', 'requirement_baseline'):
            for sql in ("UPDATE %s SET body_json='{}'" % table, 'DELETE FROM %s' % table):
                with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError) as e:
                    con.execute(sql)
                self.assertIn('append_only', str(e.exception))

    def test_the_database_refuses_out_of_order_and_unbound_rows(self):
        self.put_chain()
        con = self.raw()
        body = '{"kind":"FREEZE","seq":2}'
        with self.assertRaises(sqlite3.IntegrityError) as e:
            con.execute("INSERT INTO requirement_baseline VALUES (?,2,'FREEZE',?,?,?)",
                        (P, self.model.content_hash, 'a' * 64, body))
        self.assertIn('baseline_out_of_order', str(e.exception))
        for args in ((P, 'e' * 64, 'a' * 64, '{"kind":"FREEZE","seq":1}'),        # no such intent snapshot
                     (P, None, 'a' * 64, '{"kind":"FREEZE","seq":1}'),           # a freeze names its intent
                     (P, self.model.content_hash, 'a' * 64, '{"kind":"REOPEN","seq":1}')):   # kind mismatch
            with self.subTest(args=args), self.assertRaises(sqlite3.IntegrityError):
                con.execute("INSERT INTO requirement_baseline VALUES (?,1,'FREEZE',?,?,?)", args)
        with self.assertRaises(sqlite3.IntegrityError) as e:
            con.execute("INSERT INTO prd_version VALUES (?,'prd-main',0,1,'DRAFT',?,?)",
                        (P, 'a' * 64, '{"approval":null}'))
        self.assertIn('prd_out_of_order', str(e.exception))
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("INSERT INTO prd_version VALUES (?,'prd-x',0,1,'APPROVED',?,?)",
                        (P, 'a' * 64, '{"approval":null}'))

    def test_altered_bodies_are_detected_on_read(self):
        self.put_chain()
        self.s.register_baseline(cf.demo_baseline(P))
        con = self.raw()
        for table in ('intent_snapshot', 'prd_version', 'requirement_baseline'):
            con.execute('DROP TRIGGER %s_write_once_u' % table)
        con.execute("UPDATE intent_snapshot SET body_json=replace(body_json,'Front-desk','Back-office')")
        con.execute("UPDATE prd_version SET body_json=replace(body_json,'No billing','Billing')")
        con.execute("UPDATE requirement_baseline SET body_json=replace(body_json,'TEST-HG02','TEST-HG03')")
        con.commit()
        for fn, args, code in (('intent_model', (P, self.model.content_hash), 'intent_hash_mismatch'),
                               ('product_definitions', (P,), 'prd_hash_mismatch'),
                               ('baselines', (P,), 'baseline_hash_mismatch')):
            with self.subTest(fn=fn), self.assertRaises(ContractError) as e:
                self.read(fn, *args)
            self.assertEqual(e.exception.reason, code)

    def test_a_body_moved_to_another_project_is_detected(self):
        self.put_chain()
        self.s.register_baseline(cf.demo_baseline(P))
        con = self.raw()
        con.execute('PRAGMA foreign_keys=OFF')
        for table in ('intent_snapshot', 'prd_version', 'requirement_baseline'):
            con.execute('DROP TRIGGER %s_write_once_u' % table)
            con.execute("UPDATE %s SET project_id='other'" % table)
        con.commit()
        for fn, args, code in (('intent_model', ('other', self.model.content_hash), 'intent_hash_mismatch'),
                               ('product_definitions', ('other',), 'prd_hash_mismatch'),
                               ('baselines', ('other',), 'baseline_hash_mismatch')):
            with self.subTest(fn=fn), self.assertRaises(ContractError) as e:
                self.read(fn, *args)
            self.assertEqual(e.exception.reason, code)

    def test_survives_a_restart(self):
        self.put_chain()
        b = cf.demo_baseline(P)
        self.s.register_baseline(b)
        self.s.close()
        again = SQLiteStore(self.path)
        self.addCleanup(again.close)
        with again.read() as r:
            self.assertEqual((r.active_baseline(P), r.product_definitions(P)), (b, (self.prd,)))
            self.assertEqual(r.intent_model(P, self.model.content_hash).content_hash, self.model.content_hash)


class PreflightTests:
    """Run start through the real facade: the contract must lie within the active HG-02 baseline."""

    def make_rig(self):
        return tc.Rig()

    def setUp(self):
        self.r = self.make_rig()

    def assert_refused(self, code, **kw):
        before = self.r.snapshot()
        res = self.r.start(**kw)
        self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, code))
        self.assertEqual(self.r.snapshot(), before)

    def active(self):
        with self.r.store.read() as r:
            return r.baselines(P)

    def test_a_contract_within_the_baseline_starts(self):
        self.assertEqual(self.r.start().status, ResultStatus.ACCEPTED)

    def test_a_reopened_baseline_stops_runs(self):
        self.r.store.register_baseline(bl.reopen(self.active(), NOW, actor=OWNER, change_ref='CR-1', reason='x'))
        self.assert_refused('contract.no_baseline')

    def test_a_new_freeze_admits_the_same_contract_again(self):
        history = self.active()
        r = bl.reopen(history, NOW, actor=OWNER, change_ref='CR-1', reason='x')
        self.r.store.register_baseline(r)
        self.r.store.register_baseline(cf.demo_baseline(P, history + (r,)))
        self.assertEqual(self.r.start().status, ResultStatus.ACCEPTED)

    def test_a_contract_with_another_intent_is_outside_the_baseline(self):
        h = self.r.store.register_contract(cf.demo_contract(P, intent_hash='e' * 64))
        self.assert_refused('contract.outside_baseline', contract_hash=h)

    def test_a_contract_without_any_baseline_is_refused(self):
        store = MemoryStore()
        store.register_project(P)
        for m in (cf.policy_manifest(P), cf.acceptance_manifest(P), cf.ssot_manifest(P)):
            store.register_manifest(m)
        store.register_requirement(cf.demo_requirement(P))
        store.register_contract(cf.demo_contract(P))
        r = tc.Rig.__new__(tc.Rig)
        r.store, r.clock, r.ids = store, tc.Clock(), tc.Ids()
        r.core = tc.CoreFacade(tc.core_registry(), store, r.clock, r.ids, tc.STATE, lambda: cf.CONFIG_HASH)
        self.assertEqual(r.start().error.code, 'contract.no_baseline')


class MemoryPreflight(PreflightTests, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLitePreflight(PreflightTests, unittest.TestCase):
    def make_rig(self):
        store = SQLiteStore(temp_db(self))
        self.addCleanup(store.close)
        return tc.Rig(store, dump)


if __name__ == '__main__':
    unittest.main()
