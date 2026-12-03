"""WP-P05-04 plan (MAC-005, INT-07, PLAN-01; S16 WBS, S17 backlog): tasks with ready criteria and bounded estimates
in a WBS tree and a dependency DAG; the scope rule (no task outside the baseline or on a PRD exclusion); cycle and
reference checks; coverage both ways; owner approval; BACKLOG -> READY eligibility; the Planning engine admits only
DRAFT plans and the core validates their scope and cycles; storage on both stores. Synthetic, offline."""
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
import test_architecture as ta                                                            # noqa: E402
from test_sqlite_store import temp_db                                                     # noqa: E402
from mtac.core import planning as cp                                                      # noqa: E402
from mtac.domain import architecture as ar                                                # noqa: E402
from mtac.domain import baseline as bl                                                    # noqa: E402
from mtac.domain import plan as pl                                                        # noqa: E402
from mtac.domain import product as pd                                                     # noqa: E402
from mtac.domain.architecture import BaselineRef                                          # noqa: E402
from mtac.domain.common import Actor, ActorKind, DomainError                              # noqa: E402
from mtac.domain.plan import Estimate, Plan, PlanState, ReadyCriteria, Task, WorkPackage  # noqa: E402
from mtac.domain.requirement import Requirement, RequirementState, transition             # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore                                  # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                  # noqa: E402
from mtac.ports.engine import EngineOutcome                                               # noqa: E402
from mtac.ports.messages import ContractError                                             # noqa: E402

WINDOWS = os.name == 'nt'
P, NOW = 'demo', cf.DESIGN_AT
OWNER, AGENT, SYSTEM = cf.OWNER, Actor(ActorKind.AGENT, 'planner'), Actor(ActorKind.SYSTEM, 'core')
S = RequirementState


def reason(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except DomainError as exc:
        return exc.reason, exc.subject
    return None


def ready(budget=120):
    return ReadyCriteria('Only booking.py and its tests', 'Unit tests on overlap and back-to-back cases',
                         'An overlapping booking of the same room is refused', ('workspace.write', 'tests.run'),
                         budget)


def task(tid, *, wp='wp-core', reqs=('r-booking',), els=('d-booking',), deps=(), est=(30, 90), budget=120):
    return Task(tid, 'Task ' + tid, wp, reqs, els, ready(budget), Estimate(*est), deps)


def tasks():
    return (task('t-model', els=('d-booking',)),
            task('t-store', els=('p-store',), deps=('t-model',)),
            task('t-service', els=('c-booking',), deps=('t-store',)))


def wbs():
    return (WorkPackage('wp-root', 'Room booking'), WorkPackage('wp-core', 'Booking core', 'wp-root'))


class Chain:
    """The approved chain a plan is derived from: baseline, PRD, accepted ADR and HG-03-approved design."""

    def __init__(self, project=P):
        self.base, self.prd = cf.demo_baseline(project), cf.demo_prd(project)
        self.adrs = (ta.accepted(ta.adr(project_id=project), self.base),)
        self.design = ar.approve_design(ta.design(self.base, project_id=project), self.adrs, self.base,
                                        actor=OWNER, expected_revision=0, ref='TEST-HG03')
        self.req = cf.demo_requirement(project)

    def plan(self, **overrides):
        terms = dict(project_id=self.base.project_id, id='plan-main',
                     baseline=BaselineRef(self.base.seq, self.base.content_hash),
                     design=pd.DocRef(self.design.id, self.design.version, self.design.content_hash),
                     work_packages=wbs(), tasks=tasks())
        terms.update(overrides)
        return Plan(**terms)

    def blockers(self, plan, **kw):
        args = dict(design=self.design, adrs=self.adrs, baseline=self.base, prd=self.prd)
        args.update(kw)
        return pl.blockers(plan, args['design'], args['adrs'], args['baseline'], args['prd'])

    def approve(self, plan=None, **kw):
        plan = plan or self.plan()
        kw.setdefault('actor', OWNER)
        kw.setdefault('expected_revision', plan.revision)
        return pl.approve(plan, self.design, self.adrs, self.base, self.prd, ref='TEST-PLAN', **kw)


def approved_req(rid):
    req = Requirement(P, rid, 'Requirement ' + rid, ('i-booking',), S.CAPTURED)
    for i, to in enumerate((S.CONFIRMED, S.APPROVED)):
        req, _ = transition(req, to, actor=OWNER, expected_revision=i, ref='TEST-REQ')
    return req


def excluded_chain():
    """A baseline whose PRD excludes r-billing (so the baseline names only r-booking)."""
    model, req, billing = cf.demo_model(P), cf.demo_requirement(P), approved_req('r-billing')
    brd = cf.demo_brd(P, model)
    draft = pd.ProductDefinition(P, 'prd-main', pd.DocRef(brd.id, brd.version, brd.content_hash),
                                 (pd.ScopeItem('sc-booking', 'Book a room', ('o-no-double',), ('r-booking',)),),
                                 (pd.Exclusion('x-billing', 'No billing', 'Not asked for', ('r-billing',)),))
    prd = pd.approve(draft, brd, model, (req, billing), NOW, actor=OWNER, expected_revision=0, ref='TEST-PRD')
    base = bl.freeze(model, brd, prd, (req, billing), cf.demo_readiness(P, (req, billing)), NOW, history=(),
                     actor=OWNER, ref='TEST-HG02')
    c = Chain()
    c.base, c.prd = base, prd
    c.adrs = (ta.accepted(ta.adr(), base),)
    c.design = ar.approve_design(ta.design(base), c.adrs, base, actor=OWNER, expected_revision=0, ref='TEST-HG03')
    return c


class ConstructionTests(unittest.TestCase):
    def setUp(self):
        self.c = Chain()

    def test_a_well_formed_plan(self):
        p = self.c.plan()
        self.assertEqual((p.state, p.version, p.revision, p.approval), (PlanState.DRAFT, 1, 0, None))
        self.assertEqual([t.id for t in p.tasks], ['t-model', 't-service', 't-store'])
        self.assertEqual(self.c.plan(tasks=tuple(reversed(tasks()))).content_hash, p.content_hash)
        self.assertEqual(p.task('t-store').depends_on, ('t-model',))
        self.assertEqual(reason(p.task, 't-ghost'), ('unknown_task', 'task.id'))
        self.assertNotEqual(self.c.plan(tasks=(replace(tasks()[0], estimate=Estimate(30, 100)),) + tasks()[1:])
                            .content_hash, p.content_hash)

    def test_refusals(self):
        t = tasks()[0]
        cases = [
            (lambda: Estimate(0, 5), ('invalid_estimate', 'estimate')),
            (lambda: Estimate(10, 5), ('invalid_estimate', 'estimate')),
            (lambda: Estimate(1, 5.0), ('invalid_estimate', 'estimate')),
            (lambda: replace(ready(), authorized_actions=()), ('invalid_actions', 'ready.authorized_actions')),
            (lambda: replace(ready(), authorized_actions=('tests.run', 'tests.run')),
             ('invalid_actions', 'ready.authorized_actions')),
            (lambda: replace(ready(), authorized_actions=('bad action',)), ('invalid_ref', 'ready.authorized_actions')),
            (lambda: replace(ready(), budget_minutes=0), ('invalid_budget', 'ready.budget_minutes')),
            (lambda: replace(ready(), test_strategy=' '), ('invalid_text', 'ready.test_strategy')),
            (lambda: replace(ready(), expected_behavior=''), ('invalid_text', 'ready.expected_behavior')),
            (lambda: replace(ready(), scope=''), ('invalid_text', 'ready.scope')),
            (lambda: WorkPackage('wp-a', 'A', 'wp-a'), ('wbs_cycle', 'wbs.parent_id')),
            (lambda: replace(t, requirement_ids=()), ('invalid_trace', 'task.requirement_ids')),
            (lambda: replace(t, element_ids=()), ('invalid_trace', 'task.element_ids')),
            (lambda: replace(t, depends_on=('t-x', 't-x')), ('invalid_trace', 'task.depends_on')),
            (lambda: replace(t, depends_on=('t-model',)), ('self_dependency', 'task.depends_on')),
            (lambda: replace(t, ready=None), ('ready_criteria_required', 'task.ready')),
            (lambda: replace(t, estimate=(30, 90)), ('estimate_required', 'task.estimate')),
            (lambda: task('t-x', est=(30, 200), budget=120), ('budget_below_estimate', 'task.ready.budget_minutes')),
            (lambda: self.c.plan(tasks=()), ('section_required', 'plan.tasks')),
            (lambda: self.c.plan(work_packages=()), ('section_required', 'plan.work_packages')),
            (lambda: self.c.plan(tasks=[t]), ('invalid_section', 'plan.tasks')),
            (lambda: self.c.plan(tasks=(t, t)), ('duplicate_element', 'plan.tasks')),
            (lambda: self.c.plan(work_packages=wbs() + (WorkPackage('t-model', 'Clash'),)), ('duplicate_element',
                                                                                              'plan')),
            (lambda: self.c.plan(baseline=(1, 'a' * 64)), ('baseline_ref_required', 'plan.baseline')),
            (lambda: self.c.plan(design='design-main'), ('design_ref_required', 'plan.design')),
            (lambda: self.c.plan(version=0), ('invalid_version', 'plan')),
            (lambda: self.c.plan(state='DRAFT'), ('invalid_state', 'plan.state')),
            (lambda: self.c.plan(state=PlanState.APPROVED), ('approval_only_when_approved', 'plan.approval')),
            (lambda: self.c.plan(approval=pl.PlanApproval('T', 'owner', 1, 'a' * 64)),
             ('approval_only_when_approved', 'plan.approval')),
        ]
        for build, want in cases:
            with self.subTest(want=want):
                self.assertEqual(reason(build), want)


class DagTests(unittest.TestCase):
    def setUp(self):
        self.c = Chain()

    def test_topological_order(self):
        self.assertEqual(pl.topological_order(self.c.plan()), ('t-model', 't-store', 't-service'))
        diamond = (task('t-a'), task('t-c', deps=('t-a',)), task('t-b', deps=('t-a',)),
                   task('t-d', deps=('t-b', 't-c')))
        self.assertEqual(pl.topological_order(self.c.plan(tasks=diamond)), ('t-a', 't-b', 't-c', 't-d'))
        levels = (task('t-a'), task('t-z'), task('t-b', deps=('t-a',)))      # by level, then by id
        self.assertEqual(pl.topological_order(self.c.plan(tasks=levels)), ('t-a', 't-z', 't-b'))

    def test_cycles_are_found_and_refused(self):
        loop = (task('t-a', deps=('t-c',)), task('t-b', deps=('t-a',)), task('t-c', deps=('t-b',)),
                task('t-free'), task('t-after', deps=('t-a',)))
        p = self.c.plan(tasks=loop)
        self.assertEqual(pl.dependency_cycles(p), ('t-a', 't-b', 't-c'))
        self.assertEqual(reason(pl.topological_order, p), ('dependency_cycle', 'plan'))
        self.assertEqual(pl.dependency_cycles(self.c.plan(tasks=(task('t-a', deps=('t-b',)),
                                                                 task('t-b', deps=('t-a',))))), ('t-a', 't-b'))
        self.assertEqual(pl.dependency_cycles(self.c.plan()), ())
        via_second = (task('t-a', deps=('t-b', 't-c')), task('t-b'), task('t-c', deps=('t-a',)))
        self.assertEqual(pl.dependency_cycles(self.c.plan(tasks=via_second)), ('t-a', 't-c'))
        ghost = self.c.plan(tasks=(task('t-a', deps=('t-ghost',)),))
        self.assertEqual(pl.dependency_cycles(ghost), ())
        self.assertEqual(reason(pl.topological_order, ghost), ('unknown_dependency', 'plan'))


class BlockerTests(unittest.TestCase):
    def setUp(self):
        self.c = Chain()

    def test_the_demo_plan_has_no_blockers(self):
        self.assertEqual(self.c.blockers(self.c.plan()), ())

    def test_bindings(self):
        p = self.c.plan()
        other = Chain('other')
        self.assertEqual(self.c.blockers(p, baseline=None), (('plan', 'no_active_baseline'),))
        self.assertEqual(self.c.blockers(p, baseline=other.base), (('plan', 'cross_project'),))
        self.assertEqual(self.c.blockers(p, design=other.design), (('plan', 'cross_project'),))
        self.assertEqual(self.c.blockers(self.c.plan(baseline=BaselineRef(2, self.c.base.content_hash))),
                         (('plan', 'baseline_changed'),))
        self.assertEqual(self.c.blockers(self.c.plan(baseline=BaselineRef(1, 'e' * 64))),
                         (('plan', 'baseline_changed'),))
        for ref in (pd.DocRef('design-x', 1, self.c.design.content_hash),
                    pd.DocRef(self.c.design.id, 2, self.c.design.content_hash),
                    pd.DocRef(self.c.design.id, 1, 'e' * 64)):
            self.assertEqual(self.c.blockers(self.c.plan(design=ref)), (('plan', 'design_changed'),))
        self.assertEqual(self.c.blockers(p, adrs=()), (('plan', 'design_not_approved'),))
        self.assertEqual(self.c.blockers(p, prd=None), (('plan', 'prd_changed'),))
        self.assertEqual(self.c.blockers(p, prd=replace(self.c.prd, exclusions=())), (('plan', 'prd_changed'),))

    def test_scope_rule(self):
        e = excluded_chain()
        self.assertEqual(e.blockers(e.plan()), ())
        on_exclusion = e.plan(tasks=tasks() + (task('t-bill', reqs=('r-billing',)),))
        self.assertEqual(e.blockers(on_exclusion), (('t-bill', 'element_not_serving'),
                                                    ('t-bill', 'excluded_requirement')))
        outside = self.c.plan(tasks=tasks() + (task('t-extra', reqs=('r-ghost',)),))
        self.assertEqual(self.c.blockers(outside), (('t-extra', 'element_not_serving'),
                                                    ('t-extra', 'outside_baseline')))

    def test_element_trace(self):
        p = self.c.plan(tasks=tasks() + (task('t-x', els=('d-booking', 'e-ghost')),))
        self.assertEqual(self.c.blockers(p), (('t-x', 'unknown_element'),))

    def test_structure(self):
        bad = (task('t-model'), task('t-store', els=('p-store',), deps=('t-model', 't-ghost')),
               task('t-service', wp='wp-ghost', els=('c-booking',)))
        packages = wbs() + (WorkPackage('wp-orphan', 'Unused', 'wp-nowhere'), WorkPackage('wp-a', 'A', 'wp-b'),
                            WorkPackage('wp-b', 'B', 'wp-a'))
        got = self.c.blockers(self.c.plan(tasks=bad, work_packages=packages))
        self.assertEqual(got, (('t-service', 'unknown_work_package'), ('t-store', 'unknown_dependency'),
                               ('wp-a', 'wbs_cycle'), ('wp-b', 'wbs_cycle'), ('wp-orphan', 'empty_work_package'),
                               ('wp-orphan', 'unknown_parent')))
        cyc = (task('t-model', deps=('t-service',)), task('t-store', els=('p-store',), deps=('t-model',)),
               task('t-service', els=('c-booking',), deps=('t-store',)))
        self.assertEqual(self.c.blockers(self.c.plan(tasks=cyc)),
                         (('t-model', 'dependency_cycle'), ('t-service', 'dependency_cycle'),
                          ('t-store', 'dependency_cycle')))

    def test_coverage_both_ways(self):
        self.assertEqual(self.c.blockers(self.c.plan(tasks=tasks()[:2])), (('c-booking', 'element_not_planned'),))
        two = Chain()
        two.base = replace(two.base, requirements=two.base.requirements + (
            cf.requirement_ref(approved_req('r-zzz')),))
        two.design = replace(two.design, baseline=BaselineRef(two.base.seq, two.base.content_hash), state=ar.DesignState.DRAFT,
                             approval=None, elements=two.design.elements + (ar.DesignElement(
                                 'c-zzz', ar.ElementKind.COMPONENT, 'Z', 'z', ('r-zzz',)),))
        two.design = ar.approve_design(two.design, two.adrs, two.base, actor=OWNER,
                                       expected_revision=two.design.revision, ref='T')
        self.assertEqual(two.blockers(two.plan(tasks=tasks())),
                         (('c-zzz', 'element_not_planned'), ('r-zzz', 'requirement_not_planned')))


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.c = Chain()

    def test_owner_approval_binds_version_and_content(self):
        a = self.c.approve()
        self.assertEqual((a.state, a.revision, a.approval),
                         (PlanState.APPROVED, 1, pl.PlanApproval('TEST-PLAN', 'owner', 1, self.c.plan().content_hash)))
        self.assertTrue(pl.approved(a, self.c.design, self.c.adrs, self.c.base, self.c.prd))
        self.assertFalse(pl.approved(self.c.plan(), self.c.design, self.c.adrs, self.c.base, self.c.prd))
        self.assertFalse(pl.approved(replace(a, tasks=tasks() + (task('t-more', els=('d-booking',)),)),  # content changed
                                     self.c.design, self.c.adrs, self.c.base, self.c.prd))
        r = bl.reopen((self.c.base,), NOW, actor=OWNER, change_ref='CR-1', reason='change')
        self.assertFalse(pl.approved(a, self.c.design, self.c.adrs, bl.active((self.c.base, r)), self.c.prd))

    def test_refusals(self):
        self.assertEqual(reason(self.c.approve, actor=AGENT), ('owner_required', 'plan'))
        self.assertEqual(reason(self.c.approve, actor='owner'), ('actor_required', None))
        self.assertEqual(reason(self.c.approve, expected_revision=4), ('stale_revision', None))
        self.assertEqual(reason(self.c.approve, self.c.plan(tasks=tasks()[:2])),
                         ('plan_blocked', 'element_not_planned'))
        self.assertEqual(reason(self.c.approve, self.c.approve()), ('plan_not_draft', 'plan.state'))

    def test_revise(self):
        a = self.c.approve()
        new = pl.revise(a, actor=AGENT, expected_revision=1, tasks=tasks()[:2])
        self.assertEqual((new.state, new.version, new.revision, new.approval), (PlanState.DRAFT, 2, 2, None))
        self.assertEqual(reason(pl.revise, a, actor=SYSTEM, expected_revision=1, tasks=tasks()[:2]),
                         ('owner_or_agent_required', 'actor'))
        self.assertEqual(reason(pl.revise, a, actor=OWNER, expected_revision=0, tasks=tasks()[:2]),
                         ('stale_revision', None))
        self.assertEqual(reason(pl.revise, a, actor=OWNER, expected_revision=1, state=PlanState.DRAFT),
                         ('unknown_field', 'plan'))
        self.assertEqual(reason(pl.revise, a, actor=OWNER, expected_revision=1, tasks=a.tasks), ('no_change', 'plan'))

    def test_eligibility(self):
        a, c = self.c.approve(), self.c
        args = (c.design, c.adrs, c.base, c.prd)
        self.assertEqual(pl.eligible_tasks(a, *args, (c.req,), NOW),
                         {'t-model': (), 't-store': ('waiting_on_dependency',),
                          't-service': ('waiting_on_dependency',)})
        self.assertEqual(pl.eligible_tasks(a, *args, (c.req,), NOW, frozenset({'t-model'})),
                         {'t-model': ('already_done',), 't-store': (), 't-service': ('waiting_on_dependency',)})
        self.assertEqual(pl.eligible_tasks(self.c.plan(), *args, (c.req,), NOW),
                         dict.fromkeys(('t-model', 't-store', 't-service'), ('plan_not_approved',)))
        expired = replace(c.req, approval=replace(c.req.approval, expires_at=NOW - timedelta(seconds=1)))
        self.assertEqual(pl.eligible_tasks(a, *args, (expired,), NOW)['t-model'], ('requirement_not_approved',))
        self.assertEqual(pl.eligible_tasks(a, *args, (cf.demo_requirement('other'),), NOW)['t-model'],
                         ('requirement_not_approved',))

    def test_canonical_round_trip(self):
        for p in (self.c.plan(), self.c.approve()):
            back = pl.plan_from_canonical(pl.plan_canonical(p))
            self.assertEqual((back, back.content_hash), (p, p.content_hash))
        for bad in ({}, dict(pl.plan_canonical(self.c.plan()), state='X'),
                    dict(pl.plan_canonical(self.c.plan()), tasks=[['t-x']])):
            self.assertEqual(reason(pl.plan_from_canonical, bad), ('malformed_plan', 'plan'))


# --- the Planning engine boundary -------------------------------------------------------------------------------
def task_row(tid, reqs=('r-booking',), els=('d-booking',), deps=(), wp='wp-core'):
    return [tid, 'Task ' + tid, wp, list(reqs), list(els), list(deps),
            ['Only booking.py', 'Unit tests', 'Overlap refused', ['tests.run', 'workspace.write'], 120], [30, 90]]


def plan_proposal(**overrides):
    p = {'kind': 'plan', 'id': 'plan-proposed',
         'work_packages': [['wp-root', 'Room booking', None], ['wp-core', 'Core', 'wp-root']],
         'tasks': [task_row('t-model'), task_row('t-store', els=('p-store',), deps=('t-model',)),
                   task_row('t-service', els=('c-booking',), deps=('t-store',))]}
    p.update(overrides)
    return p


class EngineBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.c = excluded_chain()

    def run_engine(self, *proposals, outcome=EngineOutcome.SUCCEEDED):
        engine = ta.FakeArchitect(proposals, outcome)
        engine.describe = lambda: ta.EngineDescriptor('planner', '1.0.0', {cp.OPERATION: cp.SCHEMA_VERSION})
        result = engine.execute(cp.planning_request('exec-1', self.c.design, self.c.base, (self.c.req,)), None)
        return cp.admit(result, project_id=P, design=self.c.design, baseline=self.c.base, prd=self.c.prd)

    def test_the_request_carries_the_approved_design_and_baselined_needs(self):
        r = cp.planning_request('exec-1', self.c.design, self.c.base, (self.c.req,))
        payload = dict(r.payload)
        self.assertEqual((r.operation, r.schema_version), ('planning.propose', 1))
        self.assertEqual(payload['design'], (self.c.design.id, 1, self.c.design.content_hash))
        self.assertEqual(payload['requirements'], (('r-booking', 1, self.c.req.statement),))
        self.assertEqual(len(payload['elements']), 3)
        draft = replace(self.c.design, state=ar.DesignState.DRAFT, approval=None)
        for design, base, want in ((self.c.design, None, ('no_active_baseline', 'planning')),
                                   (None, self.c.base, ('design_not_approved', 'planning')),
                                   (draft, self.c.base, ('design_not_approved', 'planning')),
                                   (Chain('other').design, self.c.base, ('design_not_approved', 'planning')),
                                   (ta.design(cf.demo_baseline(P)), self.c.base, ('design_not_approved',
                                                                                  'planning')),
                                   (replace(self.c.design, project_id='other'), self.c.base,
                                    ('design_not_approved', 'planning')),
                                   (replace(self.c.design, baseline=BaselineRef(9, self.c.base.content_hash)),
                                    self.c.base, ('design_not_approved', 'planning'))):
            with self.subTest(want=want):
                self.assertEqual(reason(cp.planning_request, 'e', design, base, (self.c.req,)), want)
        self.assertEqual(reason(cp.planning_request, 'e', self.c.design, self.c.base, ()),
                         ('requirement_missing', 'r-booking'))

    def test_a_proposal_is_admitted_as_a_draft(self):
        got = self.run_engine(plan_proposal(project_id=P))
        self.assertEqual(got.refused, ())
        p = got.admitted[0]
        self.assertEqual((p.state, p.version, p.approval, p.baseline, p.design),
                         (PlanState.DRAFT, 1, None, BaselineRef(self.c.base.seq, self.c.base.content_hash),
                          pd.DocRef(self.c.design.id, self.c.design.version, self.c.design.content_hash)))
        self.assertEqual(self.c.blockers(p), ())

    def test_each_refusal(self):
        cases = [
            ({'kind': 'adr', 'id': 'adr-x'}, 'not_a_plan_proposal'),
            ({'kind': 'requirement'}, 'not_a_plan_proposal'),
            (plan_proposal(status='APPROVED'), 'claims_authority'),
            (plan_proposal(approval=['owner']), 'claims_authority'),
            (plan_proposal(baseline=[1, 'a' * 64]), 'claims_authority'),
            (plan_proposal(design=['d', 1, 'a' * 64]), 'claims_authority'),
            (plan_proposal(revision=0), 'claims_authority'),
            (plan_proposal(version=1), 'claims_authority'),
            (plan_proposal(state='DRAFT'), 'claims_authority'),
            (plan_proposal(note='x'), 'unexpected_field'),
            (plan_proposal(project_id='other'), 'cross_project'),
            (plan_proposal(tasks=[]), 'malformed_proposal'),
            (plan_proposal(tasks=[task_row('t-a')[:4]]), 'malformed_proposal'),
            (plan_proposal(tasks=[task_row('t-a', reqs=('r-billing',))]), 'excluded_requirement'),
            (plan_proposal(tasks=[task_row('t-a', reqs=('r-booking', 'r-ghost'))]), 'outside_baseline'),
            (plan_proposal(tasks=[task_row('t-a', reqs=('r-ghost', 'r-billing'))]), 'excluded_requirement'),
            (plan_proposal(tasks=[task_row('t-a', els=('e-ghost',))]), 'unknown_element'),
            (plan_proposal(tasks=[task_row('t-a', deps=('t-ghost',))]), 'unknown_dependency'),
            (plan_proposal(tasks=[task_row('t-a', deps=('t-b',)), task_row('t-b', deps=('t-a',))]),
             'dependency_cycle'),
        ]
        for proposal, want in cases:
            with self.subTest(want=want):
                got = self.run_engine(proposal)
                self.assertEqual((got.admitted, got.refused), ((), ((0, want),)))

    def test_a_failed_engine_admits_nothing(self):
        got = self.run_engine(plan_proposal(), outcome=EngineOutcome.FAILED)
        self.assertEqual((got.admitted, got.refused), ((), ((0, 'engine_failed'),)))

    def test_preconditions(self):
        engine = ta.FakeArchitect([plan_proposal()])
        engine.describe = lambda: ta.EngineDescriptor('planner', '1.0.0', {cp.OPERATION: cp.SCHEMA_VERSION})
        result = engine.execute(cp.planning_request('e', self.c.design, self.c.base, (self.c.req,)), None)
        c = self.c
        self.assertEqual(reason(cp.admit, {}, project_id=P, design=c.design, baseline=c.base, prd=c.prd),
                         ('not_an_engine_result', 'planning'))
        self.assertEqual(reason(cp.admit, result, project_id='other', design=c.design, baseline=c.base, prd=c.prd),
                         ('no_active_baseline', 'planning'))
        self.assertEqual(reason(cp.admit, result, project_id=P, design=c.design, baseline=None, prd=c.prd),
                         ('no_active_baseline', 'planning'))
        self.assertEqual(reason(cp.admit, result, project_id=P, design=c.design, baseline=c.base, prd=None),
                         ('prd_changed', 'planning'))
        self.assertEqual(reason(cp.admit, result, project_id=P, design=c.design, baseline=c.base,
                                prd=cf.demo_prd(P)), ('prd_changed', 'planning'))


# --- storage ----------------------------------------------------------------------------------------------------
class PlanStoreTests:
    def make_store(self):
        s = MemoryStore()
        for p in (P, 'other'):
            s.register_project(p)
        return s

    def setUp(self):
        self.s, self.c = self.make_store(), Chain()

    def read(self, fn, *args):
        with self.s.read() as r:
            return getattr(r, fn)(*args)

    def test_round_trip_latest_revision_wins(self):
        self.s.register_plan(self.c.plan())
        self.s.register_plan(self.c.approve())
        self.assertEqual(self.read('plans', P), (self.c.approve(),))
        self.assertEqual(self.read('plans', 'other'), ())

    def test_refusals(self):
        self.s.register_plan(self.c.plan())
        for rec, code in ((self.c.plan(), 'plan_write_rejected'), (replace(self.c.plan(), revision=2),
                                                                    'plan_write_rejected'),
                          (ta.design(), 'not_a_plan'), (self.c.plan(project_id='ghost'), 'unknown_project')):
            with self.subTest(code=code), self.assertRaises(ContractError) as e:
                self.s.register_plan(rec)
            self.assertEqual(e.exception.reason, code)
        self.assertEqual(self.read('plans', P), (self.c.plan(),))


class MemoryPlanStore(PlanStoreTests, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLitePlanStore(PlanStoreTests, unittest.TestCase):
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

    def test_rows_are_append_only_and_ordered(self):
        self.s.register_plan(self.c.plan())
        con = self.raw()
        for sql in ("UPDATE plan_version SET body_json='{}'", 'DELETE FROM plan_version'):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError) as e:
                con.execute(sql)
            self.assertIn('append_only', str(e.exception))
        with self.assertRaises(sqlite3.IntegrityError) as e:
            con.execute("INSERT INTO plan_version VALUES (?,'plan-main',0,1,'DRAFT',?,?)",
                        (P, 'a' * 64, '{"approval":null}'))
        self.assertIn('plan_out_of_order', str(e.exception))
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("INSERT INTO plan_version VALUES (?,'plan-x',0,1,'APPROVED',?,?)",
                        (P, 'a' * 64, '{"approval":null}'))

    def test_an_altered_body_is_detected(self):
        self.s.register_plan(self.c.plan())
        con = self.raw()
        con.execute('DROP TRIGGER plan_version_write_once_u')
        con.execute("UPDATE plan_version SET body_json=replace(body_json,'overlapping','any')")
        con.commit()
        with self.assertRaises(ContractError) as e:
            self.read('plans', P)
        self.assertEqual(e.exception.reason, 'plan_hash_mismatch')

    def test_a_moved_body_is_detected(self):
        self.s.register_plan(self.c.plan())
        con = self.raw()
        con.execute('DROP TRIGGER plan_version_write_once_u')
        con.execute("UPDATE plan_version SET project_id='other'")
        con.commit()
        with self.assertRaises(ContractError) as e:
            self.read('plans', 'other')
        self.assertEqual(e.exception.reason, 'plan_hash_mismatch')

    def test_survives_a_restart(self):
        self.s.register_plan(self.c.plan())
        self.s.close()
        again = SQLiteStore(self.path)
        self.addCleanup(again.close)
        with again.read() as r:
            self.assertEqual(r.plans(P), (self.c.plan(),))


if __name__ == '__main__':
    unittest.main()
