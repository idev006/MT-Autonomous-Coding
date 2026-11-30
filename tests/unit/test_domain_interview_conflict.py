"""INT-T03 adaptive interview (critical questions, no repeats) and INT-T04 seeded conflicts (WP-P02-05)."""
import random
import unittest

from mtac.domain import conflict as cf
from mtac.domain import interview as iv
from mtac.domain import requirement as rq
from mtac.domain.common import DomainError
from tests.unit import domain_fixtures as fx

Tier = iv.Tier


def reason(test, fn, *a, **kw):
    with test.assertRaises(DomainError) as cm:
        fn(*a, **kw)
    return cm.exception.reason


def q(qid, tier, topic, ctx='c1', reqs=(), options=()):
    if tier is Tier.Q2 and not options:
        options = ('option A', 'option B')
    return iv.Question(fx.P, qid, tier, topic, 'question ' + qid, fx.ctx(ctx), reqs, options)


def ans(question, value='yes'):
    return iv.Answer(fx.P, question.id, question.topic, question.context_hash, value, fx.OWNER, 'MAC-TEST-ANS')


class InterviewTests(unittest.TestCase):                                     # INT-T03
    def setUp(self):
        self.qs = (
            q('q-legal', Tier.Q0, 'data.personal', reqs=('r-booking',)),
            q('q-outcome', Tier.Q1, 'business.outcome', reqs=('r-no-double-booking',)),
            q('q-arch', Tier.Q2, 'architecture.storage', reqs=('r-data',)),
            q('q-theme', Tier.Q3, 'ui.theme'),
            q('q-lang', Tier.Q3, 'ui.language'),
            q('q-orm', Tier.Q4, 'tech.orm'),
        )

    def test_mandatory_questions_survive_any_limit(self):
        p = iv.plan(fx.P, self.qs, max_optional=0)
        self.assertEqual([x.id for x in p.ask], ['q-legal', 'q-outcome'])
        self.assertEqual({x.id for x in p.deferred}, {'q-arch', 'q-theme', 'q-lang'})
        self.assertIn('r-data', p.blocked_requirements)                    # deferred Q2 still blocks

    def test_tiers_routed_correctly(self):
        defaults = (iv.AuthorizedDefault('ui.theme', 'system', 'MAC-APP-006'),)
        p = iv.plan(fx.P, self.qs, defaults=defaults)
        self.assertEqual([x.id for x in p.ask], ['q-legal', 'q-outcome', 'q-arch', 'q-lang'])   # tier order
        self.assertEqual([x.id for x in p.research], ['q-orm'])
        self.assertEqual([(x.id, d.value) for x, d in p.defaults_applied], [('q-theme', 'system')])
        self.assertEqual(p.blocked_requirements, frozenset({'r-booking', 'r-no-double-booking', 'r-data'}))

    def test_no_repeated_question_without_change(self):
        answers = (ans(self.qs[0]), ans(self.qs[1]))
        p = iv.plan(fx.P, self.qs, answers)
        self.assertEqual({x.id for x in p.suppressed_repeats}, {'q-legal', 'q-outcome'})
        self.assertNotIn('q-legal', [x.id for x in p.ask])
        self.assertNotIn('r-booking', p.blocked_requirements)              # answered: no longer blocks
        changed = q('q-legal-2', Tier.Q0, 'data.personal', ctx='c2-new-source', reqs=('r-booking',))
        p2 = iv.plan(fx.P, self.qs + (changed,), answers)
        self.assertIn('q-legal-2', [x.id for x in p2.ask])                 # context changed: ask again

    def test_same_decision_grouped_once(self):
        dup = q('q-legal-dup', Tier.Q0, 'data.personal', reqs=('r-data',))
        p = iv.plan(fx.P, self.qs + (dup,))
        self.assertEqual([x.id for x in p.ask].count('q-legal'), 1)
        self.assertNotIn('q-legal-dup', [x.id for x in p.ask])
        self.assertIn(('q-legal', ('q-legal', 'q-legal-dup')), p.groups)
        self.assertTrue({'r-booking', 'r-data'} <= p.blocked_requirements)

    def test_question_and_answer_rules(self):
        self.assertEqual(reason(self, iv.Question, fx.P, 'q-a', Tier.Q2, 'arch.x', 'pick', fx.ctx('c'), (),
                                ('only one',)), 'architecture_question_needs_options')
        self.assertEqual(reason(self, iv.Answer, fx.P, 'q-legal', 'data.personal', fx.ctx('c1'), 'yes', fx.AGENT,
                                'MAC-TEST'), 'owner_required')
        other = iv.Question('other-project', 'q-z', Tier.Q0, 'data.personal', 'x', fx.ctx('c'))
        self.assertEqual(reason(self, iv.plan, fx.P, self.qs + (other,)), 'cross_project')

    def test_baseline_readiness(self):
        model = fx.intent_model()
        req = rq.from_intent(fx.P, 'r-booking', 'Book a room', [model.item('i-purpose')])
        rep = iv.baseline_readiness(fx.P, [req], self.qs, ())
        self.assertFalse(rep.ready)
        self.assertTrue(any(r.startswith('open_mandatory_questions:') for r in rep.reasons))
        self.assertIn('business_outcome_not_answered', rep.reasons)
        self.assertIn('not_approved:r-booking', rep.reasons)
        for to in (rq.RequirementState.CONFIRMED, rq.RequirementState.APPROVED):
            req = rq.transition(req, to, actor=fx.OWNER, expected_revision=req.revision, ref='MAC-TEST')[0]
        answers = (ans(self.qs[0]), ans(self.qs[1]))
        self.assertTrue(iv.baseline_readiness(fx.P, [req], self.qs[:2], answers).ready)


class ConflictTests(unittest.TestCase):                                      # INT-T04
    def setUp(self):
        self.model = fx.intent_model()
        self.assertions = cf.assertions_from_intent(self.model) + cf.policy_assertions(fx.P, fx.POLICY_LIMITS)
        self.reqs = [rq.from_intent(fx.P, rid, st, [self.model.item(i) for i in ids])
                     for rid, (st, ids) in fx.REQUIREMENTS.items()]

    def test_all_seeded_conflicts_found_and_no_false_positive(self):
        conflicts, events = cf.detect(fx.P, self.assertions)
        found = {c.key: (c.kind.value, {s for s, _, a in c.members if a == 'BRIEF'}) for c in conflicts}
        self.assertEqual(found, fx.SEEDED_CONFLICTS)                        # 3/3 seeded, nothing extra
        self.assertFalse(fx.NON_CONFLICT_KEYS & set(found))
        self.assertEqual(len(events), 3)

    def test_detection_is_deterministic_and_order_independent(self):
        base, _ = cf.detect(fx.P, self.assertions)
        for seed in range(5):
            shuffled = list(self.assertions)
            random.Random(seed).shuffle(shuffled)
            self.assertEqual(cf.detect(fx.P, shuffled)[0], base)

    def test_conflicts_block_only_affected_requirements(self):
        conflicts, _ = cf.detect(fx.P, self.assertions)
        blocked = cf.blocked_requirements(self.reqs, conflicts)
        self.assertEqual(blocked, fx.EXPECTED_BLOCKED)
        self.assertFalse(blocked & fx.EXPECTED_FREE)
        marked = {}
        for r in self.reqs:
            ids = [c.id for c in conflicts if set(r.intent_ids) & {s for s, _, _ in c.members}]
            for cid in ids:
                r = rq.transition(r, rq.RequirementState.CONFLICTED, actor=fx.SYSTEM, expected_revision=r.revision,
                                  conflict_id=cid)[0]
            marked[r.id] = r.state
        self.assertEqual({k for k, v in marked.items() if v is rq.RequirementState.CONFLICTED}, fx.EXPECTED_BLOCKED)
        rep = iv.baseline_readiness(fx.P, list(self.reqs), (), (), conflicts)
        self.assertFalse(rep.ready)

    def test_resolution_authority_and_hard_limits(self):
        conflicts, _ = cf.detect(fx.P, self.assertions)
        by_key = {c.key: c for c in conflicts}
        hard, plat = by_key['security.auto_merge'], by_key['platform']
        self.assertEqual(reason(self, cf.resolve, plat, winner='i-windows', actor=fx.AGENT, decision_ref='D-1'),
                         'owner_required')
        self.assertEqual(reason(self, cf.resolve, hard, winner='i-auto-merge', actor=fx.OWNER, decision_ref='D-2'),
                         'hard_limit_cannot_be_overridden')
        self.assertEqual(reason(self, cf.resolve, plat, winner='i-mac', actor=fx.OWNER, decision_ref='D-3'),
                         'winner_not_in_conflict')
        res = cf.resolve(plat, winner='i-windows', actor=fx.OWNER, decision_ref='D-4')
        self.assertEqual((res.winner, res.losers), ('i-windows', ('i-linux',)))
        res = cf.resolve(hard, winner='policy', actor=fx.OWNER, decision_ref='D-5')
        self.assertEqual(res.losers, ('i-auto-merge',))

    def test_inconsistent_policy_and_scope_rejected(self):
        bad = cf.policy_assertions(fx.P, {'k': 'a'}) + (cf.Assertion(fx.P, 'policy2', 'k', 'b', cf.Authority.POLICY),)
        self.assertEqual(reason(self, cf.detect, fx.P, bad), 'policy_inconsistent')
        other = (cf.Assertion('other-project', 'i-x', 'platform', 'mac', cf.Authority.BRIEF),)
        self.assertEqual(reason(self, cf.detect, fx.P, self.assertions + other), 'cross_project')


if __name__ == '__main__':
    unittest.main()
