"""PROJ-01 scoped project lifecycle (MAC-001, WP-P02-05), plus one end-to-end discovery flow on the seeded
brief: conflicts found -> owner decides -> requirements approved -> HG-02 baseline -> DESIGN."""
import dataclasses
import unittest

from mtac.domain import conflict as cf
from mtac.domain import interview as iv
from mtac.domain import project as pj
from mtac.domain import requirement as rq
from mtac.domain.common import DomainError
from tests.unit import domain_fixtures as fx

S, R = pj.ProjectState, rq.RequirementState
READY = iv.BaselineReport(True, ())


def reason(test, fn, *a, **kw):
    with test.assertRaises(DomainError) as cm:
        fn(*a, **kw)
    return cm.exception.reason


def gate(g, project_id=fx.P, actor=fx.OWNER):
    return pj.GateApproval(g, 'MAC-TEST-' + g, actor, project_id)


class ProjectLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.p = pj.Project(fx.P, 'ระบบจองห้องประชุม')

    def test_new_project_and_registry_scope(self):
        reg = pj.ProjectRegistry()
        reg.register(self.p)
        reg.register(pj.Project('second-project', 'Second'))
        self.assertEqual(reg.ids(), ('room-booking', 'second-project'))
        self.assertEqual(reason(self, reg.register, pj.Project(fx.P, 'dup')), 'duplicate_project')
        self.assertEqual(reason(self, reg.register, pj.Project('third', 'x', S.DESIGN)), 'invalid_new_project')
        self.assertEqual(reason(self, reg.get, 'missing'), 'unknown_project')
        self.assertEqual(reason(self, pj.Project, 'Bad ID', 'x'), 'invalid_id')
        self.assertEqual(reason(self, pj.Project, 'con-ok', ' '), 'invalid_text')

    def test_every_declared_edge_needs_its_owner_gate(self):
        for (frm, to), g in pj.PROJECT_EDGES.items():
            with self.subTest(frm=frm, to=to):
                p = dataclasses.replace(self.p, state=frm, revision=3)
                new, ev = pj.transition(p, to, expected_revision=3, approval=gate(g), baseline=READY)
                self.assertEqual((new.state, new.revision, ev.gate, ev.from_state), (to, 4, g, frm))
                self.assertEqual(reason(self, pj.transition, p, to, expected_revision=3,
                                        approval=gate(g, actor=fx.AGENT), baseline=READY), 'owner_required')
                wrong = 'HG-01' if g != 'HG-01' else 'HG-02'
                self.assertEqual(reason(self, pj.transition, p, to, expected_revision=3, approval=gate(wrong),
                                        baseline=READY), 'wrong_gate')

    def test_undeclared_transitions_rejected(self):
        for frm in S:
            for to in S:
                if (frm, to) in pj.PROJECT_EDGES:
                    continue
                with self.subTest(frm=frm, to=to):
                    p = dataclasses.replace(self.p, state=frm)
                    self.assertEqual(reason(self, pj.transition, p, to, expected_revision=0, approval=gate('HG-02'),
                                            baseline=READY), 'undeclared_transition')

    def test_guards(self):
        self.assertEqual(reason(self, pj.transition, self.p, S.DESIGN, expected_revision=0, approval=gate('HG-02')),
                         'baseline_not_ready')
        self.assertEqual(reason(self, pj.transition, self.p, S.DESIGN, expected_revision=0, approval=gate('HG-02'),
                                baseline=iv.BaselineReport(False, ('x',))), 'baseline_not_ready')
        self.assertEqual(reason(self, pj.transition, self.p, S.DESIGN, expected_revision=0,
                                approval=gate('HG-02', project_id='second-project'), baseline=READY), 'cross_project')
        self.assertEqual(reason(self, pj.transition, self.p, S.DESIGN, expected_revision=1, approval=gate('HG-02'),
                                baseline=READY), 'stale_revision')
        self.assertEqual(reason(self, pj.transition, self.p, S.DESIGN, expected_revision=0, approval=None,
                                baseline=READY), 'approval_required')
        with self.assertRaises(dataclasses.FrozenInstanceError):
            self.p.state = S.RELEASED

    def test_registry_cas(self):
        reg = pj.ProjectRegistry()
        reg.register(self.p)
        new, _ = pj.transition(self.p, S.DESIGN, expected_revision=0, approval=gate('HG-02'), baseline=READY)
        reg.apply(new, expected_revision=0)
        self.assertEqual(reason(self, reg.apply, new, expected_revision=0), 'stale_revision')
        self.assertEqual(reg.get(fx.P).state, S.DESIGN)


class DiscoveryFlowTests(unittest.TestCase):
    """Synthetic end-to-end: nothing reaches DESIGN until conflicts are decided and requirements approved."""

    def test_seeded_brief_to_design(self):
        model = fx.intent_model()
        reqs = {rid: rq.from_intent(fx.P, rid, st, [model.item(i) for i in ids])
                for rid, (st, ids) in fx.REQUIREMENTS.items()}
        conflicts, _ = cf.detect(fx.P, cf.assertions_from_intent(model) + cf.policy_assertions(fx.P, fx.POLICY_LIMITS))
        outcome = iv.Question(fx.P, 'q-outcome', iv.Tier.Q1, 'business.outcome', 'Main outcome?', fx.ctx('c1'),
                              ('r-no-double-booking',))
        answer = iv.Answer(fx.P, 'q-outcome', 'business.outcome', fx.ctx('c1'), 'fewer double bookings',
                           fx.OWNER, 'MAC-TEST-Q1')
        project = pj.Project(fx.P, 'Room booking')

        def owner(r, to, ref='MAC-TEST-D'):
            return rq.transition(r, to, actor=fx.OWNER, expected_revision=r.revision, ref=ref)[0]

        # 1. conflicts mark requirements; the baseline is not ready and the project cannot move
        for c in conflicts:
            for rid in cf.blocked_requirements(reqs.values(), [c]):
                r = reqs[rid]
                reqs[rid] = rq.transition(r, R.CONFLICTED, actor=fx.SYSTEM, expected_revision=r.revision,
                                          conflict_id=c.id)[0]
        rep = iv.baseline_readiness(fx.P, reqs.values(), [outcome], [answer], conflicts)
        self.assertFalse(rep.ready)
        self.assertEqual(reason(self, pj.transition, project, S.DESIGN, expected_revision=0,
                                approval=gate('HG-02'), baseline=rep), 'baseline_not_ready')
        # 2. owner decisions: windows wins, local wins, the hard limit wins (auto-merge requirement rejected)
        decisions = [cf.resolve(c, winner={'platform': 'i-windows', 'data.location': 'i-local-data'}.get(c.key, 'policy'),
                                actor=fx.OWNER, decision_ref='MAC-TEST-' + c.key) for c in conflicts]
        self.assertEqual(sorted(x for d in decisions for x in d.losers), ['i-auto-merge', 'i-cloud-backup', 'i-linux'])
        reqs['r-platform'] = rq.revise(owner(reqs['r-platform'], R.DECISION_REQUIRED), statement='Windows only',
                                       intent_ids=('i-windows',), actor=fx.OWNER,
                                       expected_revision=reqs['r-platform'].revision + 1)[0]
        reqs['r-data'] = rq.revise(owner(reqs['r-data'], R.DECISION_REQUIRED), statement='Data stays local',
                                   intent_ids=('i-local-data',), actor=fx.OWNER,
                                   expected_revision=reqs['r-data'].revision + 1)[0]
        reqs['r-release'] = owner(reqs['r-release'], R.REJECTED)
        # 3. owner confirms and approves the live requirements
        for rid in ('r-booking', 'r-platform', 'r-data', 'r-no-double-booking'):
            reqs[rid] = owner(owner(reqs[rid], R.CONFIRMED), R.APPROVED)
            self.assertTrue(rq.implementation_eligible(reqs[rid], fx.T0))
        self.assertFalse(rq.implementation_eligible(reqs['r-release'], fx.T0))
        # 4. re-detect on the decided model: no conflicts remain among live items
        losers = {x for d in decisions for x in d.losers}
        live = tuple(a for a in cf.assertions_from_intent(model) if a.subject_id not in losers)
        remaining, _ = cf.detect(fx.P, live + cf.policy_assertions(fx.P, fx.POLICY_LIMITS))
        self.assertEqual(remaining, ())
        rep = iv.baseline_readiness(fx.P, reqs.values(), [outcome], [answer], remaining)
        self.assertTrue(rep.ready, rep.reasons)
        project, ev = pj.transition(project, S.DESIGN, expected_revision=0, approval=gate('HG-02'), baseline=rep)
        self.assertEqual((project.state, ev.approval_ref), (S.DESIGN, 'MAC-TEST-HG-02'))


if __name__ == '__main__':
    unittest.main()
