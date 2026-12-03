"""WP-P05-06 trace engine and orphan check (INT-08, TRACE-01; G05 "bidirectional trace, no orphans"): the typed trace
graph over the design records, forward and backward closure, stale-edge detection, reference and scope findings, the
orphan rule per node kind, the fixed coverage denominator, and `trace.check` over both stores. Synthetic, offline."""
import os
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import contract_fixtures as cf                                                            # noqa: E402
import test_acceptance as tac                                                             # noqa: E402
import test_architecture as ta                                                            # noqa: E402
import test_plan as tp                                                                    # noqa: E402
from test_sqlite_store import temp_db                                                     # noqa: E402
from mtac.core import trace as ct                                                         # noqa: E402
from mtac.domain import business as ba                                                    # noqa: E402
from mtac.domain import baseline as bl                                                    # noqa: E402
from mtac.domain import product as pd                                                     # noqa: E402
from mtac.domain import requirement as rq                                                 # noqa: E402
from mtac.domain import trace as tr                                                       # noqa: E402
from mtac.domain.architecture import AdrStatus, DesignElement, ElementKind                # noqa: E402
from mtac.domain.common import DomainError                                                # noqa: E402
from mtac.domain.manifest import ManifestKind                                             # noqa: E402
from mtac.domain.trace import EdgeKind, Node, NodeKind, TraceSnapshot                     # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore                                  # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                  # noqa: E402

WINDOWS = os.name == 'nt'
P, NOW, OWNER = tp.P, tp.NOW, tp.OWNER
K = NodeKind
REQ = 'requirement:r-booking'


def snap(c=None, **overrides):
    c = c or tac.AccChain()
    terms = dict(project_id=c.base.project_id, model=cf.demo_model(c.base.project_id), requirements=(c.req,),
                 brd=cf.demo_brd(c.base.project_id), prd=c.prd, baseline=c.base, adrs=c.adrs, design=c.design,
                 plan=c.p, acceptance=c.approve_acc(), manifest=c.manifest)
    terms.update(overrides)
    return TraceSnapshot(**terms)


def findings(s):
    return tr.check(s).findings


def element(eid, reqs=('r-booking',), adrs=()):
    return DesignElement(eid, ElementKind.COMPONENT, 'Element ' + eid, 'Does ' + eid, reqs, adrs)


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.s = snap()

    def test_the_demo_chain_traces_with_no_finding(self):
        r = tr.check(self.s)
        self.assertEqual((r.findings, r.traced, r.total, r.ok, r.project_id), ((), 1, 1, True, P))
        self.assertEqual(dict(r.node_counts), {'ADR': 1, 'CRITERION': 1, 'ELEMENT': 3, 'EXCLUSION': 1, 'INTENT': 2,
                                               'OBJECTIVE': 1, 'REQUIREMENT': 1, 'SCOPE_ITEM': 1, 'SPAN': 2,
                                               'STAKEHOLDER': 1, 'TASK': 3, 'TEST': 1})
        self.assertEqual(r.edge_count, 24)
        g = tr.build(self.s)
        self.assertEqual({e.kind for e in g.edges}, set(EdgeKind) - {EdgeKind.EXCLUDED_BY})
        self.assertEqual(g.baselined, frozenset({'r-booking'}))
        records = {(str(e.source), e.kind, str(e.target)): e.record for e in g.edges}
        self.assertEqual(records[(REQ, EdgeKind.PLANS, 'task:t-model')], 'plan:plan-main@1')
        self.assertEqual(records[('criterion:ac-overlap', EdgeKind.CHECKED_BY,
                                  'test:tests/test_acceptance.py::test_room_booking')], 'acceptance:acc-main@1')
        self.assertEqual(records[('intent:i-booking', EdgeKind.GROUNDS, REQ)], 'requirement:r-booking@1')
        self.assertEqual(records[('stakeholder:s-staff', EdgeKind.HOLDS_STAKE, 'objective:o-no-double')],
                         'brd:brd-main@1')
        self.assertEqual(list(g.edges), sorted(g.edges))

    def test_closure_both_ways(self):
        g = tr.build(self.s)
        span, test = Node(K.SPAN, 'src-brief:49-70'), Node(K.TEST, 'tests/test_acceptance.py::test_room_booking')
        down = g.forward(span)
        self.assertIn(test, down)
        self.assertIn(Node(K.REQUIREMENT, 'r-booking'), down)
        self.assertNotIn(Node(K.INTENT, 'i-staff'), down)
        self.assertNotIn(span, down)
        self.assertEqual(list(down), sorted(down))
        up = g.backward(test)
        self.assertTrue({span, Node(K.INTENT, 'i-booking'), Node(K.REQUIREMENT, 'r-booking'),
                         Node(K.TASK, 't-model'), Node(K.ELEMENT, 'c-booking'), Node(K.ADR, 'adr-storage')} <= set(up))
        self.assertNotIn(Node(K.STAKEHOLDER, 's-staff'), up)          # its objective reaches scope, not the test
        self.assertEqual((g.forward(test), g.backward(span)), ((), ()))
        self.assertEqual(g.forward(Node(K.TASK, 't-ghost')), ())

    def test_the_check_is_deterministic(self):
        c = tac.AccChain()
        other = ta.accepted(ta.adr(id='adr-other'), c.base)
        a = snap(c, adrs=(c.adrs[0], other))
        b = snap(c, adrs=(other, c.adrs[0]))
        self.assertEqual(tr.check(a), tr.check(b))
        self.assertEqual(tr.build(a), tr.build(b))

    def test_snapshot_construction(self):
        self.assertEqual(tp.reason(TraceSnapshot, 'Bad'), ('invalid_id', 'trace.project_id'))
        self.assertEqual(tp.reason(TraceSnapshot, P, requirements=[]), ('invalid_section', 'trace.requirements'))
        self.assertEqual(tp.reason(TraceSnapshot, P, adrs=[]), ('invalid_section', 'trace.adrs'))
        self.assertIsInstance(TraceSnapshot(P), TraceSnapshot)
        with self.assertRaises(DomainError):
            TraceSnapshot(None)

    def test_ok_needs_a_denominator(self):
        self.assertFalse(tr.TraceReport(P, (), 0, 0, (), 0).ok)
        self.assertFalse(tr.TraceReport(P, (), 1, 2, (), 0).ok)
        self.assertFalse(tr.TraceReport(P, (('x', 'y'),), 1, 1, (), 0).ok)
        self.assertTrue(tr.TraceReport(P, (), 2, 2, (), 0).ok)


class RecordTests(unittest.TestCase):
    def test_each_missing_record(self):
        for name in ('model', 'brd', 'prd', 'baseline', 'design', 'plan', 'acceptance', 'manifest'):
            with self.subTest(name=name):
                r = tr.check(snap(**{name: None}))
                self.assertIn((name, 'missing_record'), r.findings)
                self.assertFalse(r.ok)

    def test_nothing_recorded(self):
        r = tr.check(TraceSnapshot(P))
        self.assertEqual((r.traced, r.total, r.ok, r.edge_count), (0, 0, False, 0))
        self.assertEqual(len(r.findings), 8)

    def test_each_foreign_record_is_left_out(self):
        o = tac.AccChain('other')
        cases = dict(model=cf.demo_model('other'), brd=cf.demo_brd('other'), prd=o.prd, baseline=o.base,
                     design=o.design, plan=o.p, acceptance=o.approve_acc(), manifest=o.manifest)
        for name, rec in cases.items():
            with self.subTest(name=name):
                found = findings(snap(**{name: rec}))
                self.assertIn((name, 'cross_project'), found)
        self.assertIn((REQ, 'requirement_without_element'), findings(snap(design=o.design)))   # left out, not used
        self.assertIn((REQ, 'requirement_without_task'), findings(snap(plan=o.p)))
        c = tac.AccChain()
        found = findings(snap(c, requirements=(c.req, cf.demo_requirement('other')),
                              adrs=c.adrs + (ta.accepted(ta.adr(project_id='other', id='adr-x'), o.base),)))
        self.assertEqual(found, (('adr:adr-x', 'cross_project'), ('requirement:r-booking', 'cross_project')))
        found = findings(snap(c, requirements=(cf.demo_requirement('other'),)))
        self.assertIn(('baseline->requirement:r-booking', 'stale_edge'), found)

    def test_a_foreign_brd_hides_its_assumptions(self):
        brd = replace(cf.demo_brd('other'), assumptions=(ba.Assumption('a-x', 'x', 'y', ('i-booking',)),),
                      state=ba.BrdState.DRAFT, approval=None)
        found = findings(snap(brd=brd))
        self.assertNotIn(('assumption:a-x', 'undecided_assumption'), found)


class StaleEdgeTests(unittest.TestCase):
    def setUp(self):
        self.c = tac.AccChain()

    def stale(self, s):
        return {subject for subject, why in findings(s) if why == 'stale_edge'}

    def test_upstream_versions(self):
        c = self.c
        first = cf.demo_model(P).items[0]
        model2 = cf.demo_model(P).add(replace(first, id='i-extra', statement='Extra'))
        self.assertEqual(self.stale(snap(c, model=model2)), {'brd->intent', 'baseline->intent'})
        brd2 = replace(cf.demo_brd(P), version=2, revision=2, state=ba.BrdState.DRAFT, approval=None)
        self.assertEqual(self.stale(snap(c, brd=brd2)), {'prd->brd', 'baseline->brd'})
        prd2 = replace(c.prd, version=2, revision=2, state=pd.PrdState.DRAFT, approval=None)
        self.assertEqual(self.stale(snap(c, prd=prd2)), {'baseline->prd'})
        req2, _ = rq.revise(c.req, actor=OWNER, expected_revision=c.req.revision, statement='Changed statement.',
                            intent_ids=c.req.intent_ids)
        self.assertEqual(self.stale(snap(c, requirements=(req2,))), {'baseline->requirement:r-booking'})
        self.assertEqual(tr.check(snap(c, requirements=(req2,))).traced, 0)
        same_version = replace(c.req, statement='Another statement.')
        same_hash = replace(c.req, version=2)
        self.assertEqual((same_version.version, same_hash.content_hash), (c.req.version, c.req.content_hash))
        for req in (same_version, same_hash):
            with self.subTest(version=req.version):
                self.assertEqual(self.stale(snap(c, requirements=(req,))), {'baseline->requirement:r-booking'})
        self.assertIn(('baseline->requirement:r-booking', 'stale_edge'), findings(snap(c, requirements=())))

    def test_downstream_versions(self):
        c = self.c
        r = bl.reopen((c.base,), NOW, actor=OWNER, change_ref='CR-1', reason='change')
        later = cf.demo_baseline(P, (c.base, r))
        self.assertEqual(self.stale(snap(c, baseline=later)),
                         {'design->baseline', 'plan->baseline', 'acceptance->baseline'})
        design2 = replace(c.design, version=2, revision=2, state=type(c.design.state).DRAFT, approval=None)
        self.assertEqual(self.stale(snap(c, design=design2)), {'plan->design'})
        plan2 = replace(c.p, version=2, revision=2, state=type(c.p.state).DRAFT, approval=None)
        self.assertEqual(self.stale(snap(c, plan=plan2)), {'acceptance->plan'})
        changed = cf.manifest(P, ManifestKind.ACCEPTANCE, {tac.FILE: b'def test_room_booking():\n    pass\n'})
        self.assertEqual(self.stale(snap(c, manifest=changed)),
                         {'acceptance->manifest', 'criterion:ac-overlap->test:tests/test_acceptance.py'})
        more = cf.manifest(P, ManifestKind.ACCEPTANCE, {**cf.ACCEPTANCE_FILES, 'tests/test_more.py': b'x'})
        self.assertEqual(self.stale(snap(c, manifest=more)), {'acceptance->manifest'})

    def test_same_seq_other_hash_is_stale(self):
        c = self.c
        forged = replace(c.design, baseline=replace(c.design.baseline, seq=9))
        self.assertIn('design->baseline', self.stale(snap(c, design=forged)))
        moved = replace(c.design, baseline=replace(c.design.baseline, content_hash='f' * 64))
        self.assertIn('design->baseline', self.stale(snap(c, design=moved)))
        self.assertIn('plan->design', self.stale(snap(c, design=moved)))

    def test_an_element_citing_an_adr_that_is_no_longer_accepted(self):
        c = self.c
        a = c.adrs[0]
        for status in (AdrStatus.SUPERSEDED, AdrStatus.REJECTED):
            old = replace(a, status=status, approval=replace(a.approval, status=status))
            with self.subTest(status=status):
                found = findings(snap(c, adrs=(old,)))
                self.assertIn(('element:c-booking->adr:adr-storage', 'stale_edge'), found)
                self.assertNotIn(('element:c-booking', 'unknown_reference'), found)
                self.assertNotIn('adr:adr-storage', {s for s, _ in found})      # only ACCEPTED ADRs are nodes
                self.assertNotIn(Node(K.ADR, 'adr-storage'), tr.build(snap(c, adrs=(old,))).nodes)


class ReferenceAndScopeTests(unittest.TestCase):
    def setUp(self):
        self.c = tac.AccChain()

    def test_unknown_references(self):
        c = self.c
        ghost_req = rq.Requirement(P, 'r-booking', c.req.statement, ('i-ghost',), rq.RequirementState.CAPTURED)
        self.assertIn((REQ, 'unknown_reference'), findings(snap(c, requirements=(ghost_req,))))
        prd = replace(c.prd, scope=(pd.ScopeItem('sc-booking', 's', ('o-ghost',), ('r-booking',)),),
                      state=pd.PrdState.DRAFT, approval=None)
        self.assertIn(('scope_item:sc-booking', 'unknown_reference'), findings(snap(c, prd=prd)))
        design = replace(c.design, elements=ta.elements()[1:] + (element('c-booking', adrs=('adr-ghost',)),))
        self.assertIn(('element:c-booking', 'unknown_reference'), findings(snap(c, design=design)))
        plan = replace(c.p, tasks=tp.tasks()[:2] + (tp.task('t-service', els=('e-ghost',), deps=('t-store',)),))
        found = findings(snap(c, plan=plan))
        self.assertIn(('task:t-service', 'unknown_reference'), found)
        self.assertIn(('element:c-booking', 'element_without_task'), found)
        acc = replace(c.acc(), criteria=(tac.crit(tasks=tac.ALL_TASKS + ('t-ghost',)),))
        self.assertIn(('criterion:ac-overlap', 'unknown_reference'), findings(snap(c, acceptance=acc)))
        acc = replace(c.acc(), criteria=(tac.crit(oracles=(tac.oracle(), tac.oracle(path='tests/ghost.py'))),))
        self.assertIn(('criterion:ac-overlap', 'unknown_reference'), findings(snap(c, acceptance=acc)))

    def test_a_missing_target_record_is_not_also_an_unknown_reference(self):
        found = findings(snap(model=None, brd=None, design=None, plan=None, manifest=None))
        self.assertNotIn('unknown_reference', {why for _, why in found})
        for name in ('model', 'brd', 'design', 'plan', 'manifest'):
            with self.subTest(name=name):
                self.assertNotIn('unknown_reference', {why for _, why in findings(snap(**{name: None}))})

    def test_scope_rule(self):
        c = tac.AccChain(chain=tp.excluded_chain())
        cases = (
            ('adrs', (ta.accepted(ta.adr(), c.base),
                      replace(ta.accepted(ta.adr(id='adr-x'), c.base), requirement_ids=('r-billing',))), 'adr:adr-x'),
            ('design', replace(c.design, elements=ta.elements() + (element('e-x', reqs=('r-billing',)),)),
             'element:e-x'),
            ('plan', replace(c.p, tasks=tp.tasks() + (tp.task('t-x', reqs=('r-billing',)),)), 'task:t-x'),
            ('acceptance', replace(c.acc(), criteria=(tac.crit(), tac.crit('ac-x', req='r-billing'))),
             'criterion:ac-x'))
        for name, rec, subject in cases:
            with self.subTest(name=name):
                found = findings(snap(c, **{name: rec}))
                self.assertIn((subject, 'excluded_requirement'), found)
                self.assertNotIn((subject, 'outside_baseline'), found)
        ghost = replace(c.p, tasks=tp.tasks() + (tp.task('t-y', reqs=('r-ghost',)),))
        found = findings(snap(c, plan=ghost))
        self.assertIn(('task:t-y', 'outside_baseline'), found)
        self.assertIn(('task:t-y', 'task_without_requirement'), found)
        prd = replace(c.prd, scope=c.prd.scope + (pd.ScopeItem('sc-x', 's', ('o-no-double',), ('r-ghost',)),),
                      state=pd.PrdState.DRAFT, approval=None)
        found = findings(snap(c, prd=prd))
        self.assertIn(('scope_item:sc-x', 'outside_baseline'), found)
        self.assertIn(('scope_item:sc-x', 'scope_without_requirement'), found)

    def test_an_excluded_requirement_is_a_node_but_never_an_orphan(self):
        c = tac.AccChain(chain=tp.excluded_chain())
        s = snap(c)
        g = tr.build(s)
        self.assertIn(Node(K.REQUIREMENT, 'r-billing'), g.nodes)
        self.assertEqual(g.forward(Node(K.REQUIREMENT, 'r-billing')), (Node(K.EXCLUSION, 'x-billing'),))
        r = tr.check(s)
        self.assertEqual((r.findings, r.traced, r.total), ((), 1, 1))


class OrphanTests(unittest.TestCase):
    def setUp(self):
        self.c = tac.AccChain()

    @staticmethod
    def not_stale(s):
        return [f for f in findings(s) if f[1] != 'stale_edge']

    def test_requirement_orphans(self):
        c = self.c
        bare = tr.check(TraceSnapshot(P, requirements=(c.req,), baseline=c.base))
        self.assertEqual({why for s, why in bare.findings if s == REQ},
                         {'requirement_without_intent', 'requirement_without_scope', 'requirement_without_element',
                          'requirement_without_task', 'requirement_without_criterion'})
        self.assertEqual((bare.traced, bare.total), (0, 1))
        prd = replace(c.prd, scope=(pd.ScopeItem('sc-x', 's', ('o-no-double',), ('r-ghost',)),),
                      state=pd.PrdState.DRAFT, approval=None)
        ghost = rq.Requirement(P, 'r-booking', c.req.statement, ('i-ghost',), rq.RequirementState.CAPTURED)
        for kw, why in ((dict(requirements=(ghost,)), 'requirement_without_intent'),
                        (dict(model=None), 'requirement_without_intent'),
                        (dict(prd=prd), 'requirement_without_scope'),
                        (dict(design=None), 'requirement_without_element'),
                        (dict(plan=None), 'requirement_without_task'),
                        (dict(acceptance=None), 'requirement_without_criterion')):
            with self.subTest(why=why):
                r = tr.check(snap(c, **kw))
                self.assertIn((REQ, why), r.findings)
                self.assertEqual((r.traced, r.total, r.ok), (0, 1, False))

    def test_business_orphans(self):
        c, brd = self.c, cf.demo_brd(P)
        draft = dict(state=ba.BrdState.DRAFT, approval=None)
        extra = ba.Stakeholder('s-extra', 'Manager', 'Reports', ba.Influence.LOW, ('i-staff',))
        found = findings(snap(c, brd=replace(brd, stakeholders=brd.stakeholders + (extra,), **draft)))
        self.assertIn(('stakeholder:s-extra', 'stakeholder_without_objective'), found)
        o2 = ba.Objective('o-two', 'Fast booking', 'Seconds to book', '< 10', ('s-staff',), ('i-booking',))
        found = self.not_stale(snap(c, brd=replace(brd, objectives=brd.objectives + (o2,), **draft)))
        self.assertEqual(found, [('objective:o-two', 'objective_without_scope')])
        a = ba.Assumption('a-wifi', 'Rooms have screens', 'Stated by staff', ('i-staff',))
        found = self.not_stale(snap(c, brd=replace(brd, assumptions=(a,), **draft)))
        self.assertEqual(found, [('assumption:a-wifi', 'undecided_assumption')])
        decided = replace(a, decision=ba.Decision.ACCEPTED, decision_ref='TEST-DECIDE')
        self.assertEqual(self.not_stale(snap(c, brd=replace(brd, assumptions=(decided,), **draft))), [])
        self.assertEqual({why for _, why in findings(snap(c, brd=replace(brd, assumptions=(decided,), **draft)))},
                         {'stale_edge'})                             # a changed BRD is newer than the baseline

    def test_design_and_plan_orphans(self):
        c = self.c
        stray = replace(ta.accepted(ta.adr(id='adr-x'), c.base), requirement_ids=('r-ghost',))   # as if stored
        found = findings(snap(c, adrs=c.adrs + (stray,)))
        self.assertIn(('adr:adr-x', 'adr_without_requirement'), found)
        self.assertIn(('adr:adr-x', 'outside_baseline'), found)
        design = replace(c.design, elements=ta.elements() + (element('e-x', reqs=('r-ghost',)),))
        found = findings(snap(c, design=design))
        self.assertIn(('element:e-x', 'element_without_requirement'), found)
        self.assertIn(('element:e-x', 'element_without_task'), found)
        plan = replace(c.p, tasks=tp.tasks() + (tp.task('t-x', reqs=('r-ghost',)),))
        found = findings(snap(c, plan=plan))
        self.assertIn(('task:t-x', 'task_without_requirement'), found)
        self.assertIn(('task:t-x', 'task_without_criterion'), found)
        acc = replace(c.acc(), criteria=(tac.crit(tasks=('t-model',)),))
        found = findings(snap(c, acceptance=acc))
        self.assertEqual({s for s, why in found if why == 'task_without_criterion'}, {'task:t-store', 'task:t-service'})
        acc = replace(c.acc(), criteria=(tac.crit(), tac.crit('ac-x', req='r-ghost')))
        self.assertIn(('criterion:ac-x', 'criterion_without_requirement'), findings(snap(c, acceptance=acc)))
        acc = replace(c.acc(), criteria=(tac.crit(oracles=(tac.oracle(path='tests/ghost.py'),)),))
        self.assertIn(('criterion:ac-overlap', 'criterion_without_test'), findings(snap(c, acceptance=acc)))

    def test_orphan_rules_are_written_per_kind(self):
        self.assertEqual(set(tr.ORPHANS), {K.REQUIREMENT, K.STAKEHOLDER, K.OBJECTIVE, K.SCOPE_ITEM, K.ADR,
                                           K.ELEMENT, K.TASK, K.CRITERION})
        g = tr.Graph(frozenset({Node(K.TASK, 't-a'), Node(K.REQUIREMENT, 'r-a'), Node(K.REQUIREMENT, 'r-x')}), (),
                     frozenset({'r-a'}))
        self.assertEqual(tr.orphans(tr.Graph(frozenset({Node(K.OBJECTIVE, 'o-a')}), ())),
                         [('objective:o-a', 'objective_without_scope'),
                          ('objective:o-a', 'objective_without_stakeholder')])
        self.assertEqual(tr.orphans(g), [
            ('requirement:r-a', 'requirement_without_criterion'), ('requirement:r-a', 'requirement_without_element'),
            ('requirement:r-a', 'requirement_without_intent'), ('requirement:r-a', 'requirement_without_scope'),
            ('requirement:r-a', 'requirement_without_task'), ('task:t-a', 'task_without_criterion'),
            ('task:t-a', 'task_without_requirement')])


# --- trace.check over the store ---------------------------------------------------------------------------------
class TraceCheckStoreTests:
    def make_store(self):
        s = MemoryStore()
        for p in (P, 'other'):
            s.register_project(p)
        return s

    def setUp(self):
        self.s, self.c = self.make_store(), tac.AccChain()
        cf.register_baseline(self.s, P)
        self.s.register_manifest(cf.acceptance_manifest(P))
        for adr in self.c.adrs:
            self.s.register_adr(adr)
        self.s.register_design(self.c.design)
        self.s.register_plan(self.c.p)
        self.s.register_acceptance(self.c.approve_acc())

    def test_the_recorded_chain_traces(self):
        r = ct.trace_check(self.s, P)
        self.assertEqual(r, tr.check(snap(self.c)))
        self.assertTrue(r.ok)

    def test_an_empty_project(self):
        r = ct.trace_check(self.s, 'other')
        self.assertEqual(set(r.findings), {(n, 'missing_record') for n in
                                           ('model', 'brd', 'prd', 'baseline', 'design', 'plan', 'acceptance',
                                            'manifest')})

    def test_more_than_one_record_is_ambiguous_not_guessed(self):
        self.s.register_plan(self.c.plan(id='plan-two'))
        self.s.register_acceptance(self.c.acc(id='acc-two'))
        found = ct.trace_check(self.s, P).findings
        self.assertIn(('plan', 'ambiguous_record'), found)
        self.assertIn(('acceptance', 'ambiguous_record'), found)
        self.assertNotIn(('plan', 'missing_record'), found)
        self.assertNotIn(('acceptance', 'missing_record'), found)
        self.assertNotIn(('design', 'ambiguous_record'), found)

    def test_only_the_brd_and_prd_the_baseline_names_are_read(self):
        brd = cf.demo_brd(P)
        self.s.register_business_analysis(replace(brd, id='brd-aaa', objectives=(replace(brd.objectives[0],
                                                                                          target='1'),)))
        self.assertTrue(ct.trace_check(self.s, P).ok)

    def test_a_newer_brd_version_is_a_stale_edge(self):
        brd = cf.demo_brd(P)
        self.s.register_business_analysis(ba.revise(brd, actor=OWNER, expected_revision=brd.revision,
                                                    objectives=(replace(brd.objectives[0], target='1'),)))
        found = ct.trace_check(self.s, P).findings
        self.assertIn(('prd->brd', 'stale_edge'), found)
        self.assertIn(('baseline->brd', 'stale_edge'), found)

    def test_a_reopened_baseline_has_nothing_to_trace(self):
        with self.s.read() as r:
            history = r.baselines(P)
        self.s.register_baseline(bl.reopen(history, NOW, actor=OWNER, change_ref='CR-1', reason='change'))
        r = ct.trace_check(self.s, P)
        self.assertIn(('baseline', 'missing_record'), r.findings)
        self.assertEqual((r.total, r.ok), (0, False))


class MemoryTraceCheck(TraceCheckStoreTests, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteTraceCheck(TraceCheckStoreTests, unittest.TestCase):
    def make_store(self):
        s = SQLiteStore(temp_db(self))
        self.addCleanup(s.close)
        for p in (P, 'other'):
            s.register_project(p)
        return s


if __name__ == '__main__':
    unittest.main()
