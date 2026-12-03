"""WP-P05-05 acceptance design (INT-07, PLAN-01; S18; MAC-APP-006 D): given/when/then criteria for baselined
requirements, each accepting plan tasks and citing tests of the protected ACCEPTANCE manifest by file hash; the scope
rule; coverage both ways; owner review before use as an oracle; READY eligibility with the oracle; the engine admits
only DRAFT designs and the core binds oracle hashes; storage on both stores. Synthetic, offline."""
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
import test_architecture as ta                                                            # noqa: E402
import test_plan as tp                                                                    # noqa: E402
from test_sqlite_store import temp_db                                                     # noqa: E402
from mtac.core import acceptance as ca                                                    # noqa: E402
from mtac.domain import acceptance as ac                                                  # noqa: E402
from mtac.domain import architecture as ar                                                # noqa: E402
from mtac.domain import baseline as bl                                                    # noqa: E402
from mtac.domain import plan as pl                                                        # noqa: E402
from mtac.domain import product as pd                                                     # noqa: E402
from mtac.domain.acceptance import AcceptanceDesign, AcceptanceState, Criterion, OracleRef  # noqa: E402
from mtac.domain.architecture import BaselineRef                                          # noqa: E402
from mtac.domain.manifest import ManifestKind                                             # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore                                  # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                  # noqa: E402
from mtac.ports.engine import EngineOutcome                                               # noqa: E402
from mtac.ports.messages import ContractError                                             # noqa: E402

WINDOWS = os.name == 'nt'
P, NOW, OWNER, AGENT, SYSTEM = tp.P, tp.NOW, tp.OWNER, tp.AGENT, tp.SYSTEM
FILE, TEST = 'tests/test_acceptance.py', 'test_room_booking'
FILE_SHA = cf.sha(cf.ACCEPTANCE_FILES[FILE])
ALL_TASKS = ('t-model', 't-service', 't-store')
reason = tp.reason


def oracle(path=FILE, test=TEST, sha=FILE_SHA):
    return OracleRef(path, test, sha)


def crit(cid='ac-overlap', req='r-booking', tasks=ALL_TASKS, oracles=None):
    return Criterion(cid, req, tasks, 'Room A is booked 09:00-10:00', 'a second booking of room A for 09:30 is made',
                     'it is refused as overlapping', oracles or (oracle(),))


class AccChain(tp.Chain):
    """The approved chain plus the approved plan and the protected acceptance manifest."""

    def __init__(self, project=P, chain=None):
        if chain is None:
            super().__init__(project)
        else:
            self.__dict__.update(chain.__dict__)
        self.manifest = cf.acceptance_manifest(self.base.project_id)
        self.p = self.approve()

    def acc(self, **overrides):
        terms = dict(project_id=self.base.project_id, id='acc-main',
                     baseline=BaselineRef(self.base.seq, self.base.content_hash),
                     plan=pd.DocRef(self.p.id, self.p.version, self.p.content_hash),
                     manifest_hash=self.manifest.hash, criteria=(crit(),))
        terms.update(overrides)
        return AcceptanceDesign(**terms)

    def args(self, **kw):
        a = dict(plan=self.p, design=self.design, adrs=self.adrs, baseline=self.base, prd=self.prd,
                 manifest=self.manifest)
        a.update(kw)
        return a['plan'], a['design'], a['adrs'], a['baseline'], a['prd'], a['manifest']

    def acc_blockers(self, acc, **kw):
        return ac.blockers(acc, *self.args(**kw))

    def approve_acc(self, acc=None, **kw):
        acc = acc or self.acc()
        kw.setdefault('actor', OWNER)
        kw.setdefault('expected_revision', acc.revision)
        kw.setdefault('ref', 'TEST-ACC')
        return ac.approve(acc, *self.args(), **kw)


class ConstructionTests(unittest.TestCase):
    def setUp(self):
        self.c = AccChain()

    def test_a_well_formed_design(self):
        a = self.c.acc(criteria=(crit('ac-b', tasks=('t-store', 't-model')), crit('ac-a')))
        b = self.c.acc(criteria=(crit('ac-a'), crit('ac-b', tasks=('t-model', 't-store'))))
        self.assertEqual(a.content_hash, b.content_hash)
        self.assertEqual([c.id for c in a.criteria], ['ac-a', 'ac-b'])
        self.assertEqual(a.criteria[1].task_ids, ('t-model', 't-store'))
        two = (oracle(test='test_b'), oracle(test='test_a'))
        self.assertEqual([o.test_id for o in crit(oracles=two).oracles], ['test_a', 'test_b'])
        self.assertEqual((a.state, a.version, a.revision, a.approval), (AcceptanceState.DRAFT, 1, 0, None))
        self.assertNotEqual(self.c.acc(criteria=(crit(oracles=(oracle(sha='b' * 64),)),)).content_hash,
                            self.c.acc().content_hash)
        self.assertNotEqual(self.c.acc(manifest_hash='c' * 64).content_hash, self.c.acc().content_hash)

    def test_refusals(self):
        c = self.c
        cases = [
            (lambda: oracle(path='../x.py'), ('invalid_relative_path', 'path')),
            (lambda: oracle(test='bad test'), ('invalid_ref', 'oracle.test_id')),
            (lambda: oracle(sha='x'), ('invalid_hash', 'oracle.sha256')),
            (lambda: oracle(sha=None), ('invalid_hash', 'oracle.sha256')),
            (lambda: crit(cid='Bad'), ('invalid_id', 'criterion.id')),
            (lambda: crit(req='Bad'), ('invalid_id', 'criterion.requirement_id')),
            (lambda: crit(tasks=()), ('invalid_trace', 'criterion.task_ids')),
            (lambda: crit(tasks=('t-a', 't-a')), ('invalid_trace', 'criterion.task_ids')),
            (lambda: Criterion('ac-a', 'r-booking', ('t-a',), ' ', 'w', 't', (oracle(),)),
             ('invalid_text', 'criterion.given')),
            (lambda: Criterion('ac-a', 'r-booking', ('t-a',), 'g', '', 't', (oracle(),)),
             ('invalid_text', 'criterion.when')),
            (lambda: Criterion('ac-a', 'r-booking', ('t-a',), 'g', 'w', None, (oracle(),)),
             ('invalid_text', 'criterion.then')),
            (lambda: Criterion('ac-a', 'r-booking', ('t-a',), 'g', 'w', 't', ()),
             ('oracle_required', 'criterion.oracles')),
            (lambda: Criterion('ac-a', 'r-booking', ('t-a',), 'g', 'w', 't', [oracle()]),
             ('oracle_required', 'criterion.oracles')),
            (lambda: Criterion('ac-a', 'r-booking', ('t-a',), 'g', 'w', 't', ('x',)),
             ('oracle_required', 'criterion.oracles')),
            (lambda: crit(oracles=(oracle(), oracle(sha='b' * 64))), ('duplicate_oracle', 'criterion.oracles')),
            (lambda: c.acc(project_id='Bad'), ('invalid_id', 'acceptance.project_id')),
            (lambda: c.acc(id='Bad'), ('invalid_id', 'acceptance.id')),
            (lambda: c.acc(baseline=(1, 'a' * 64)), ('baseline_ref_required', 'acceptance.baseline')),
            (lambda: c.acc(plan=('plan-main', 1, 'a' * 64)), ('plan_ref_required', 'acceptance.plan')),
            (lambda: c.acc(manifest_hash='x'), ('invalid_hash', 'acceptance.manifest_hash')),
            (lambda: c.acc(manifest_hash=None), ('invalid_hash', 'acceptance.manifest_hash')),
            (lambda: c.acc(criteria=()), ('section_required', 'acceptance.criteria')),
            (lambda: c.acc(criteria=(crit(), crit())), ('duplicate_element', 'acceptance.criteria')),
            (lambda: c.acc(criteria=('x',)), ('invalid_section', 'acceptance.criteria')),
            (lambda: c.acc(version=0), ('invalid_version', 'acceptance')),
            (lambda: c.acc(version=True), ('invalid_version', 'acceptance')),
            (lambda: c.acc(revision=-1), ('invalid_version', 'acceptance')),
            (lambda: c.acc(revision=1.0), ('invalid_version', 'acceptance')),
            (lambda: c.acc(state='DRAFT'), ('invalid_state', 'acceptance.state')),
            (lambda: c.acc(state=AcceptanceState.APPROVED), ('approval_only_when_approved', 'acceptance.approval')),
            (lambda: c.acc(approval=ac.AcceptanceApproval('r', 'owner', 1, 'a' * 64)),
             ('approval_only_when_approved', 'acceptance.approval')),
        ]
        for fn, want in cases:
            with self.subTest(want=want):
                self.assertEqual(reason(fn), want)

    def test_canonical_round_trip(self):
        for rec in (self.c.acc(), self.c.approve_acc()):
            self.assertEqual(ac.acceptance_from_canonical(ac.acceptance_canonical(rec)), rec)
        data = ac.acceptance_canonical(self.c.acc())
        for broken in ({**data, 'criteria': [['ac-a']]}, {k: v for k, v in data.items() if k != 'manifest_hash'},
                       {**data, 'state': 'DONE'}, {**data, 'plan': [1]}):
            self.assertEqual(reason(ac.acceptance_from_canonical, broken), ('malformed_acceptance', 'acceptance'))


class BlockerTests(unittest.TestCase):
    def setUp(self):
        self.c = AccChain()

    def test_the_demo_design_has_no_blockers(self):
        self.assertEqual(self.c.acc_blockers(self.c.acc()), ())

    def test_bindings(self):
        c, a = self.c, self.c.acc()
        other_project = cf.manifest('other', ManifestKind.ACCEPTANCE, cf.ACCEPTANCE_FILES)
        changed = cf.manifest(P, ManifestKind.ACCEPTANCE, {**cf.ACCEPTANCE_FILES, 'tests/test_more.py': b'x'})
        cases = [
            (dict(baseline=None), 'no_active_baseline'),
            (dict(baseline=cf.demo_baseline('other')), 'cross_project'),
            (dict(plan=replace(c.p, project_id='other')), 'cross_project'),
            (dict(plan=replace(c.p, tasks=tp.tasks()[:2])), 'plan_changed'),
            (dict(plan=replace(c.p, id='plan-x')), 'plan_changed'),
            (dict(plan=replace(c.p, version=2)), 'plan_changed'),
            (dict(manifest=None), 'no_acceptance_manifest'),
            (dict(manifest=cf.policy_manifest(P)), 'no_acceptance_manifest'),
            (dict(manifest=other_project), 'no_acceptance_manifest'),
            (dict(manifest=changed), 'manifest_changed'),
        ]
        for kw, want in cases:
            with self.subTest(want=want):
                self.assertEqual(c.acc_blockers(a, **kw), (('acceptance', want),))
        self.assertEqual(c.acc_blockers(c.acc(baseline=BaselineRef(9, c.base.content_hash))),
                         (('acceptance', 'baseline_changed'),))
        self.assertEqual(c.acc_blockers(c.acc(baseline=BaselineRef(c.base.seq, 'f' * 64))),
                         (('acceptance', 'baseline_changed'),))
        self.assertEqual(c.acc_blockers(a, plan=c.plan()), (('acceptance', 'plan_not_approved'),))   # a DRAFT plan

    def test_scope_rule(self):
        c = AccChain(chain=tp.excluded_chain())
        a = c.acc(criteria=(crit(), crit('ac-bill', req='r-billing', tasks=('t-model',)),
                            crit('ac-ghost', req='r-ghost', tasks=('t-model',))))
        found = c.acc_blockers(a)
        self.assertIn(('ac-bill', 'excluded_requirement'), found)
        self.assertNotIn(('ac-bill', 'outside_baseline'), found)
        self.assertIn(('ac-ghost', 'outside_baseline'), found)
        self.assertNotIn(('ac-ghost', 'excluded_requirement'), found)
        self.assertIn(('ac-bill', 'task_not_serving'), found)        # t-model serves r-booking only

    def test_references(self):
        c = self.c
        self.assertEqual(c.acc_blockers(c.acc(criteria=(crit(tasks=ALL_TASKS + ('t-ghost',)),))),
                         (('ac-overlap', 'unknown_task'),))
        self.assertEqual(c.acc_blockers(c.acc(criteria=(crit(oracles=(oracle(), oracle(path='tests/other.py'))),))),
                         (('ac-overlap', 'unknown_test_file'),))
        self.assertEqual(c.acc_blockers(c.acc(criteria=(crit(oracles=(oracle(sha='b' * 64),)),))),
                         (('ac-overlap', 'test_file_changed'),))

    def test_coverage_both_ways(self):
        c = self.c
        self.assertEqual(c.acc_blockers(c.acc(criteria=(crit(tasks=('t-model',)),))),
                         (('t-service', 'task_without_criterion'), ('t-store', 'task_without_criterion')))
        found = c.acc_blockers(c.acc(criteria=(crit(req='r-ghost'),)))
        self.assertIn(('r-booking', 'requirement_without_criterion'), found)


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.c = AccChain()

    def test_owner_review_binds_version_and_content(self):
        c, a = self.c, self.c.approve_acc()
        self.assertEqual((a.state, a.revision, a.approval),
                         (AcceptanceState.APPROVED, 1,
                          ac.AcceptanceApproval('TEST-ACC', 'owner', 1, c.acc().content_hash)))
        self.assertTrue(ac.approved(a, *c.args()))
        self.assertFalse(ac.approved(c.acc(), *c.args()))
        self.assertFalse(ac.approved(replace(a, criteria=(crit(tasks=('t-model', 't-store', 't-service')),
                                                          crit('ac-more'))), *c.args()))
        self.assertFalse(ac.approved(replace(a, approval=replace(a.approval, version=2)), *c.args()))
        self.assertFalse(ac.approved(replace(a, approval=replace(a.approval, content_hash='f' * 64)), *c.args()))
        changed = cf.manifest(P, ManifestKind.ACCEPTANCE, {FILE: b'def test_room_booking():\n    pass\n'})
        self.assertFalse(ac.approved(a, *c.args(manifest=changed)))
        r = bl.reopen((c.base,), NOW, actor=OWNER, change_ref='CR-1', reason='change')
        self.assertFalse(ac.approved(a, *c.args(baseline=bl.active((c.base, r)))))

    def test_refusals(self):
        c = self.c
        self.assertEqual(reason(c.approve_acc, actor=AGENT), ('owner_required', 'acceptance'))
        self.assertEqual(reason(c.approve_acc, actor='owner'), ('actor_required', None))
        self.assertEqual(reason(c.approve_acc, expected_revision=3), ('stale_revision', None))
        self.assertEqual(reason(c.approve_acc, ref='bad ref'), ('invalid_ref', 'approval_ref'))
        self.assertEqual(reason(c.approve_acc, c.acc(criteria=(crit(tasks=('t-model',)),))),
                         ('acceptance_blocked', 'task_without_criterion'))
        self.assertEqual(reason(c.approve_acc, c.approve_acc()), ('acceptance_not_draft', 'acceptance.state'))

    def test_revise(self):
        a = self.c.approve_acc()
        smaller = (crit(tasks=('t-model',)),)
        new = ac.revise(a, actor=AGENT, expected_revision=1, criteria=smaller)
        self.assertEqual((new.state, new.version, new.revision, new.approval, new.criteria),
                         (AcceptanceState.DRAFT, 2, 2, None, smaller))
        self.assertEqual(ac.revise(a, actor=OWNER, expected_revision=1, manifest_hash='c' * 64).manifest_hash,
                         'c' * 64)
        self.assertEqual(reason(ac.revise, a, actor=SYSTEM, expected_revision=1, criteria=smaller),
                         ('owner_or_agent_required', 'actor'))
        self.assertEqual(reason(ac.revise, a, actor='x', expected_revision=1, criteria=smaller),
                         ('actor_required', None))
        self.assertEqual(reason(ac.revise, a, actor=OWNER, expected_revision=0, criteria=smaller),
                         ('stale_revision', None))
        self.assertEqual(reason(ac.revise, a, actor=OWNER, expected_revision=1, state=AcceptanceState.DRAFT),
                         ('unknown_field', 'acceptance'))
        self.assertEqual(reason(ac.revise, a, actor=OWNER, expected_revision=1, criteria=a.criteria),
                         ('no_change', 'acceptance'))

    def test_task_oracles(self):
        second, third = oracle(test='test_second'), oracle(test='test_third')
        a = self.c.acc(criteria=(crit('ac-a', tasks=('t-model', 't-store'), oracles=(third,)),
                                 crit('ac-b', tasks=('t-model', 't-service'), oracles=(second, oracle()))))
        self.assertEqual(ac.task_oracles(a), {'t-model': (oracle(), second, third), 't-service': (oracle(), second),
                                              't-store': (third,)})
        self.assertEqual(list(ac.task_oracles(a)), ['t-model', 't-service', 't-store'])

    def test_ready_tasks_need_the_owner_reviewed_oracle(self):
        c = self.c
        plan_view = pl.eligible_tasks(*c.args()[:5], (c.req,), NOW)
        self.assertEqual(ac.ready_tasks(c.approve_acc(), *c.args(), (c.req,), NOW), plan_view)
        self.assertEqual(ac.ready_tasks(c.acc(), *c.args(), (c.req,), NOW),
                         {'t-model': ('acceptance_not_approved',),
                          't-service': ('acceptance_not_approved', 'waiting_on_dependency'),
                          't-store': ('acceptance_not_approved', 'waiting_on_dependency')})
        self.assertEqual(ac.ready_tasks(c.approve_acc(), *c.args(), (c.req,), NOW, frozenset({'t-model'}))['t-store'],
                         ())


# --- engine boundary --------------------------------------------------------------------------------------------
def criterion_row(cid='ac-overlap', req='r-booking', tasks=ALL_TASKS, oracles=((FILE, TEST),)):
    return [cid, req, list(tasks), 'Room A is booked', 'a second overlapping booking is made', 'it is refused',
            [list(o) for o in oracles]]


def acc_proposal(**overrides):
    p = {'kind': 'acceptance', 'id': 'acc-main', 'criteria': [criterion_row()]}
    p.update(overrides)
    return p


class EngineBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.c = AccChain(chain=tp.excluded_chain())

    def engine(self, proposals, outcome=EngineOutcome.SUCCEEDED):
        engine = ta.FakeArchitect(proposals, outcome)
        engine.describe = lambda: ta.EngineDescriptor('acceptor', '1.0.0', {ca.OPERATION: ca.SCHEMA_VERSION})
        return engine.execute(ca.acceptance_request('exec-1', self.c.p, self.c.base, (self.c.req,),
                                                    self.c.manifest), None)

    def run_engine(self, *proposals, outcome=EngineOutcome.SUCCEEDED):
        c = self.c
        return ca.admit(self.engine(proposals, outcome), project_id=P, plan=c.p, baseline=c.base, prd=c.prd,
                        manifest=c.manifest)

    def test_the_request_carries_the_plan_needs_and_test_paths_only(self):
        c = self.c
        r = ca.acceptance_request('exec-1', c.p, c.base, (c.req,), c.manifest)
        payload = dict(r.payload)
        self.assertEqual((r.operation, r.schema_version), ('acceptance.propose', 1))
        self.assertEqual(payload['plan'], (c.p.id, c.p.version, c.p.content_hash))
        self.assertEqual(payload['baseline'], (c.base.seq, c.base.content_hash))
        self.assertEqual(payload['requirements'], (('r-booking', 1, c.req.statement),))
        self.assertEqual(payload['test_files'], (FILE,))
        self.assertEqual([t[0] for t in payload['tasks']], ['t-model', 't-service', 't-store'])
        self.assertEqual(payload['tasks'][0][2:], (('r-booking',), tp.ready().expected_behavior))
        other_base = AccChain('other')
        for plan, base, manifest, want in (
                (c.p, None, c.manifest, 'no_active_baseline'),
                (None, c.base, c.manifest, 'plan_not_approved'),
                (c.plan(), c.base, c.manifest, 'plan_not_approved'),
                (other_base.p, c.base, c.manifest, 'plan_not_approved'),
                (replace(c.p, project_id='other'), c.base, c.manifest, 'plan_not_approved'),
                (replace(c.p, baseline=BaselineRef(9, c.base.content_hash)), c.base, c.manifest,
                 'plan_not_approved'),
                (replace(c.p, baseline=BaselineRef(c.base.seq, 'f' * 64)), c.base, c.manifest,
                 'plan_not_approved'),
                (c.p, c.base, None, 'no_acceptance_manifest'),
                (c.p, c.base, cf.policy_manifest(P), 'no_acceptance_manifest'),
                (c.p, c.base, other_base.manifest, 'no_acceptance_manifest')):
            with self.subTest(want=want):
                self.assertEqual(reason(ca.acceptance_request, 'e', plan, base, (c.req,), manifest),
                                 (want, 'acceptance'))
        self.assertEqual(reason(ca.acceptance_request, 'e', c.p, c.base, (), c.manifest),
                         ('requirement_missing', 'r-booking'))

    def test_a_proposal_is_admitted_as_a_draft_with_the_manifest_hash_bound(self):
        got = self.run_engine(acc_proposal(project_id=P))
        self.assertEqual(got.refused, ())
        a = got.admitted[0]
        self.assertEqual((a.state, a.version, a.approval, a.baseline, a.plan, a.manifest_hash),
                         (AcceptanceState.DRAFT, 1, None, BaselineRef(self.c.base.seq, self.c.base.content_hash),
                          pd.DocRef(self.c.p.id, self.c.p.version, self.c.p.content_hash), self.c.manifest.hash))
        self.assertEqual(a.criteria[0].oracles, (oracle(),))
        self.assertEqual(self.c.acc_blockers(a), ())

    def test_each_refusal(self):
        cases = [
            ({'kind': 'plan', 'id': 'p'}, 'not_an_acceptance_proposal'),
            ({'kind': 'requirement'}, 'not_an_acceptance_proposal'),
            (acc_proposal(status='APPROVED'), 'claims_authority'),
            (acc_proposal(approval=['owner']), 'claims_authority'),
            (acc_proposal(version=1), 'claims_authority'),
            (acc_proposal(revision=0), 'claims_authority'),
            (acc_proposal(state='DRAFT'), 'claims_authority'),
            (acc_proposal(baseline=[1, 'a' * 64]), 'claims_authority'),
            (acc_proposal(plan=['plan-main', 1, 'a' * 64]), 'claims_authority'),
            (acc_proposal(manifest_hash='a' * 64), 'claims_authority'),
            (acc_proposal(note='x'), 'unexpected_field'),
            (acc_proposal(project_id='other'), 'cross_project'),
            (acc_proposal(criteria=[]), 'malformed_proposal'),
            (acc_proposal(criteria=[criterion_row()[:5]]), 'malformed_proposal'),
            (acc_proposal(criteria=[criterion_row(oracles=((FILE, TEST, 'a' * 64),))]), 'malformed_proposal'),
            (acc_proposal(criteria=[criterion_row(oracles=((FILE, 'bad id'),))]), 'malformed_proposal'),
            (acc_proposal(criteria=[criterion_row(oracles=(('tests/ghost.py', TEST),))]), 'unknown_test_file'),
            (acc_proposal(criteria=[criterion_row(), criterion_row('ac-b', req='r-billing')]),
             'excluded_requirement'),
            (acc_proposal(criteria=[criterion_row(), criterion_row('ac-b', req='r-ghost')]), 'outside_baseline'),
            (acc_proposal(criteria=[criterion_row('ac-a', req='r-ghost'), criterion_row('ac-b', req='r-billing')]),
             'excluded_requirement'),
            (acc_proposal(criteria=[criterion_row(tasks=('t-model', 't-ghost'))]), 'unknown_task'),
        ]
        for proposal, want in cases:
            with self.subTest(want=want):
                got = self.run_engine(proposal)
                self.assertEqual((got.admitted, got.refused), ((), ((0, want),)))

    def test_admission_names_the_active_baseline_and_the_plan_version(self):
        c = tp.Chain()
        r = bl.reopen((c.base,), NOW, actor=OWNER, change_ref='CR-1', reason='change')
        c.base = cf.demo_baseline(P, (c.base, r))
        c.adrs = (ta.accepted(ta.adr(), c.base),)
        c.design = ar.approve_design(ta.design(c.base), c.adrs, c.base, actor=OWNER, expected_revision=0,
                                     ref='TEST-HG03')
        self.c = AccChain(chain=c)
        first = self.c.p
        wbs2 = (pl.WorkPackage('wp-root', 'Room booking, second cut'), tp.wbs()[1])
        self.c.p = self.c.approve(pl.revise(first, actor=AGENT, expected_revision=first.revision, work_packages=wbs2))
        a = self.run_engine(acc_proposal()).admitted[0]
        self.assertEqual((a.baseline, a.plan), (BaselineRef(3, c.base.content_hash),
                                                pd.DocRef(self.c.p.id, 2, self.c.p.content_hash)))
        self.assertEqual(self.c.acc_blockers(a), ())

    def test_coverage_gaps_stay_as_draft_blockers(self):
        got = self.run_engine(acc_proposal(criteria=[criterion_row(tasks=('t-model',))]))
        self.assertEqual(got.refused, ())
        self.assertIn(('t-store', 'task_without_criterion'), self.c.acc_blockers(got.admitted[0]))

    def test_a_failed_engine_admits_nothing(self):
        got = self.run_engine(acc_proposal(), acc_proposal(), outcome=EngineOutcome.FAILED)
        self.assertEqual((got.admitted, got.refused), ((), ((0, 'engine_failed'), (1, 'engine_failed'))))

    def test_preconditions(self):
        c, result = self.c, self.engine([acc_proposal()])
        kw = dict(project_id=P, plan=c.p, baseline=c.base, prd=c.prd, manifest=c.manifest)
        for change, want in ((dict(), ('not_an_engine_result', 'acceptance')),
                             (dict(project_id='other'), ('no_active_baseline', 'acceptance')),
                             (dict(baseline=None), ('no_active_baseline', 'acceptance')),
                             (dict(plan=c.plan()), ('plan_not_approved', 'acceptance')),
                             (dict(manifest=None), ('no_acceptance_manifest', 'acceptance')),
                             (dict(prd=None), ('prd_changed', 'acceptance')),
                             (dict(prd=cf.demo_prd(P)), ('prd_changed', 'acceptance'))):
            with self.subTest(want=want):
                self.assertEqual(reason(ca.admit, {} if not change else result, **{**kw, **change}), want)


# --- storage ----------------------------------------------------------------------------------------------------
class AcceptanceStoreTests:
    def make_store(self):
        s = MemoryStore()
        for p in (P, 'other'):
            s.register_project(p)
        return s

    def setUp(self):
        self.s, self.c = self.make_store(), AccChain()

    def read(self, fn, *args):
        with self.s.read() as r:
            return getattr(r, fn)(*args)

    def test_round_trip_latest_revision_wins(self):
        self.s.register_acceptance(self.c.acc())
        self.s.register_acceptance(self.c.approve_acc())
        self.s.register_acceptance(self.c.acc(id='acc-b'))
        self.assertEqual(self.read('acceptance_designs', P), (self.c.acc(id='acc-b'), self.c.approve_acc()))
        self.assertEqual(self.read('acceptance_designs', 'other'), ())

    def test_refusals(self):
        self.s.register_acceptance(self.c.acc())
        for rec, code in ((self.c.acc(), 'acceptance_write_rejected'),
                          (replace(self.c.acc(), revision=2), 'acceptance_write_rejected'),
                          (self.c.p, 'not_an_acceptance_design'),
                          (self.c.acc(project_id='ghost'), 'unknown_project')):
            with self.subTest(code=code), self.assertRaises(ContractError) as e:
                self.s.register_acceptance(rec)
            self.assertEqual(e.exception.reason, code)
        self.assertEqual(self.read('acceptance_designs', P), (self.c.acc(),))


class MemoryAcceptanceStore(AcceptanceStoreTests, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteAcceptanceStore(AcceptanceStoreTests, unittest.TestCase):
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
        self.s.register_acceptance(self.c.acc())
        con = self.raw()
        for sql in ("UPDATE acceptance_version SET body_json='{}'", 'DELETE FROM acceptance_version'):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError) as e:
                con.execute(sql)
            self.assertIn('append_only', str(e.exception))
        with self.assertRaises(sqlite3.IntegrityError) as e:
            con.execute("INSERT INTO acceptance_version VALUES (?,'acc-main',0,1,'DRAFT',?,?)",
                        (P, 'a' * 64, '{"approval":null}'))
        self.assertIn('acceptance_out_of_order', str(e.exception))
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("INSERT INTO acceptance_version VALUES (?,'acc-x',0,1,'APPROVED',?,?)",
                        (P, 'a' * 64, '{"approval":null}'))
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("INSERT INTO acceptance_version VALUES (?,'acc-y',0,1,'DRAFT',?,?)",
                        (P, 'a' * 64, '{"approval":["r","owner",1,"x"]}'))

    def test_an_altered_body_is_detected(self):
        self.s.register_acceptance(self.c.acc())
        con = self.raw()
        con.execute('DROP TRIGGER acceptance_version_write_once_u')
        con.execute("UPDATE acceptance_version SET body_json=replace(body_json,'overlapping','any')")
        con.commit()
        with self.assertRaises(ContractError) as e:
            self.read('acceptance_designs', P)
        self.assertEqual(e.exception.reason, 'acceptance_hash_mismatch')

    def test_a_moved_body_is_detected(self):
        self.s.register_acceptance(self.c.acc())
        con = self.raw()
        con.execute('DROP TRIGGER acceptance_version_write_once_u')
        con.execute("UPDATE acceptance_version SET project_id='other'")
        con.commit()
        with self.assertRaises(ContractError) as e:
            self.read('acceptance_designs', 'other')
        self.assertEqual(e.exception.reason, 'acceptance_hash_mismatch')

    def test_survives_a_restart(self):
        self.s.register_acceptance(self.c.acc())
        self.s.close()
        again = SQLiteStore(self.path)
        self.addCleanup(again.close)
        with again.read() as r:
            self.assertEqual(r.acceptance_designs(P), (self.c.acc(),))


if __name__ == '__main__':
    unittest.main()
