"""WP-P07-08: G07 communication cases COM-010, COM-012 (extended) and COM-029 (facade level)
(COMMUNICATION_TEST_PLAN; TEST_PLAN_ALL_DIMENSIONS TP-T08-04/06; TD-012..TD-014). Synthetic, offline, SQLite.

- COM-010: queues saturated (every relay client stalls) while the scheduler commits task and security events; every
  committed durable id stays in the journal and replays contiguously; the hash chain is intact.
- COM-012: an agent that claims `source=governor` cannot emit gate.passed by publish (payload claim or caller name)
  nor by dispatch; the denial is audited; nothing is accepted.
- COM-029: a flood of malformed and unauthorized commands is rejected before any handler runs; the audit is bounded;
  the cancellation lane still answers.
"""
import sys
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.communication.relay import Relay                                          # noqa: E402
from mtac.communication.subscription import Subscription                            # noqa: E402
from mtac.communication.topics import core_registry                                 # noqa: E402
from mtac.core.audit import SecurityAudit                                           # noqa: E402
from mtac.domain.chain import verify_chain                                          # noqa: E402
from mtac.ports.messages import Caller, Command, ContractError, ResultStatus, Role  # noqa: E402
import test_core as tc                                                              # noqa: E402
import test_scheduler as ts                                                         # noqa: E402

VIEWER = Caller('viewer', frozenset({Role.SCOPED_READER}), frozenset({'demo'}))
VIEWER2 = Caller('viewer-2', frozenset({Role.SCOPED_READER}), frozenset({'demo'}))
KNOWN = {name: core_registry().get(name).schema_version for name in core_registry().names()}


def new_id():
    return str(uuid.uuid4())


def audit_rows(rig):
    rig.core.flush_audit()
    with rig.store.read() as r:
        return [a.entry for a in r.audit_chain()]


class Com010Saturation(unittest.TestCase):
    def test_committed_task_and_security_events_survive_saturation(self):
        rig = ts.Rig(self)
        relay = Relay(lambda after, n: rig.core.events(VIEWER, 'project:demo', after, n), max_messages=2,
                      max_bytes=2048)                                       # tiny bounds: saturated at once
        rig.sched = ts.Scheduler(rig.core, rig.store, rig.rt, rig.gov, rig.fx, rig.clock, rig.ids, 'core.scheduler',
                                 jitter=lambda: 0.5, poll_s=0.05, notify=relay.wake, security=ts.SECURITY)
        rig.materialize()
        subs = [Subscription(rig.core, v, 'demo', rig.run_id, n, KNOWN, new_id).open()
                for v, n in ((VIEWER, 'a'), (VIEWER2, 'b'))]
        opened = [s.cursor for s in subs]                                     # snapshot cursors at open
        for s, n in zip(subs, 'ab'):
            relay.connect(n, s.cursor)
        rig.fx.impl[('t-store', 1)] = 'gateway.paid_spend_denied'         # a SECURITY finding mid-run
        for _ in range(60):                                                  # nobody drains the relay
            if not rig.run().active:
                break
            r = rig.step()
            if r.kind == 'awaiting_approval':
                rig.approve(r.detail)
        self.assertEqual(rig.run().state.value, 'STOPPED')
        self.assertFalse(any(relay.state(n).connected for n in 'ab'))        # both cut off, writer never blocked
        with rig.store.read() as r:
            head = r.last_sequence('project:demo')
            rows = r.chain_rows('project:demo')
        journal, after = [], 0
        while True:
            page = rig.core.events(tc.OWNER, 'project:demo', after, 500)
            journal += [e.sequence for e in page]
            if len(page) < 500:
                break
            after = page[-1].sequence
        self.assertEqual(journal, list(range(1, head + 1)))                  # every committed id, no gap
        topics = {e.topic for e in rig.events()}
        self.assertTrue({'security.policy_violation', 'task.blocked', 'task.accepted', 'run.stopped'} <= topics)
        self.assertEqual(verify_chain(rows, head), ())                       # chained, intact
        for s, v, n, c0 in zip(subs, (VIEWER, VIEWER2), 'ab', opened):        # each laggard replays everything
            again = Subscription(rig.core, v, 'demo', rig.run_id, n, KNOWN, new_id)
            again.epoch, again.cursor = s.epoch, s.cursor
            again.run_state, again.tasks = s.run_state, dict(s.tasks)
            again.pull()
            self.assertEqual(s.applied + again.applied, list(range(c0 + 1, head + 1)))


class Com012Extended(unittest.TestCase):
    def setUp(self):
        self.rig = ts.Rig(self)
        self.rig.core._audit = SecurityAudit(self.rig.store, self.rig.clock, self.rig.ids)

    def test_source_claim_and_dispatch_cannot_produce_a_gate(self):
        payload = {'candidate_sha': tc.SHA_A, 'policy_hash': tc.P1, 'evidence_ref': 'ev:fake'}
        claimed = dict(payload, source='core.governor')
        for caller, body in ((tc.AGENT, claimed), (Caller('core.governor', frozenset({Role.AGENT}),
                                                           frozenset({'demo'})), payload)):
            with self.assertRaises(ContractError) as cm:
                self.rig.core.publish(caller, 'gate.passed', 'demo', self.rig.run_id, body, new_id())
            self.assertEqual(cm.exception.reason, 'auth_denied')
        cmd = Command('gate.passed', 1, new_id(), new_id(), tc.OWNER, 'demo', dict(payload, expected_revision=1,
                                                                                    idempotency_key='g-1'),
                      1, 'g-1', self.rig.run_id)
        res = self.rig.core.dispatch(cmd)
        self.assertEqual((res.status, res.error.code), (ResultStatus.REJECTED, 'topic.unsupported'))
        self.assertFalse([e for e in self.rig.events() if e.topic.startswith('gate.')])
        denied = [a for a in audit_rows(self.rig) if a.reason == 'auth.denied' and a.topic == 'gate.passed']
        self.assertEqual(len(denied), 2)
        self.assertEqual({a.surface.value for a in denied}, {'PUBLISH'})


class Com029Flood(unittest.TestCase):
    def test_flood_is_rejected_before_handlers_audit_bounded_cancel_answers(self):
        rig = ts.Rig(self)
        rig.core._audit = SecurityAudit(rig.store, rig.clock, rig.ids, burst=5)
        rig.materialize()
        rig.step()                                                           # RUNNING
        calls = []
        real = rig.core._commands['approval.submit']
        rig.core._commands['approval.submit'] = lambda tx, c: (calls.append(1), real(tx, c))[1]
        for i in range(300):
            bad = Command('approval.submit', 1, new_id(), new_id(), tc.OWNER, 'demo',
                          {'candidate_sha': 'not-a-sha', 'expected_revision': 0, 'idempotency_key': 'm-%d' % i},
                          0, 'm-%d' % i, rig.run_id)
            self.assertEqual(rig.core.dispatch(bad).status, ResultStatus.REJECTED)
            spoof = Command('approval.submit', 1, new_id(), new_id(), tc.AGENT, 'demo',
                            {'candidate_sha': tc.SHA_A, 'policy_hash': tc.P1, 'expires_at': '2999-01-01T00:00:00Z',
                             'expected_revision': 0, 'idempotency_key': 'u-%d' % i}, 0, 'u-%d' % i, rig.run_id)
            self.assertEqual(rig.core.dispatch(spoof).error.code, 'auth.denied')
        self.assertEqual(calls, [])                                          # no handler ever ran
        res = ts.send_intent(rig, 'run.cancel')                              # the cancellation lane answers
        self.assertEqual(res.status, ResultStatus.ACCEPTED, res.error)
        self.assertEqual(rig.step().kind, 'stopped')
        rig.core._audit.close()
        rows = audit_rows(rig)
        self.assertLessEqual(len(rows), 10)                                  # bounded (burst 5 + suppressed rows)
        self.assertEqual(sum(a.count for a in rows), 300)                    # nothing lost from the count


if __name__ == '__main__':
    unittest.main()
