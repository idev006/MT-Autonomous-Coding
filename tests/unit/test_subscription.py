"""WP-P06-08: durable stream subscription, ACK and relay (MT-CP §4-§5, §8; TD-004 rev 2 + R7-R9).
COM-004, COM-005, COM-006, COM-009, COM-026, COM-027, COM-028 on the offline fake transport (the in-process
ApplicationPort, plus a fault-injecting double that duplicates and reorders, TD-004 item 6). Synthetic, offline.
The transient half of COM-009 uses synthetic transient input (no product component emits transients yet)."""
import random
import uuid
import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.communication.relay import Relay                                                 # noqa: E402
from mtac.communication.subscription import ResyncRequired, Subscription                   # noqa: E402
from mtac.communication.topics import core_registry                                        # noqa: E402
from mtac.ports.messages import Caller, Role                                                # noqa: E402
import test_core as tc                                                                      # noqa: E402
import test_scheduler as ts                                                                 # noqa: E402

VIEWER = Caller('viewer', frozenset({Role.SCOPED_READER}), frozenset({'demo'}))
VIEWER2 = Caller('viewer-2', frozenset({Role.SCOPED_READER}), frozenset({'demo'}))
NEW_ID = lambda: str(uuid.uuid4())                                                # noqa: E731
KNOWN = {name: core_registry().get(name).schema_version for name in core_registry().names()}


class FaultyPort:
    """Fault-injecting ApplicationPort double: duplicates and reorders the events of each page."""

    def __init__(self, port, rng, dup=0.3, swap=0.3):
        self._port, self._rng, self._dup, self._swap = port, rng, dup, swap

    def dispatch(self, command):
        return self._port.dispatch(command)

    def query(self, query):
        return self._port.query(query)

    def events(self, caller, stream_id, after, limit):
        out = list(self._port.events(caller, stream_id, after, limit))
        for i in range(len(out) - 1):
            if self._rng.random() < self._swap:
                out[i], out[i + 1] = out[i + 1], out[i]
        for e in list(out):
            if self._rng.random() < self._dup:
                out.insert(self._rng.randrange(len(out) + 1), e)
        return tuple(out)


def oracle(rig):
    """Independent state query: run.tasks through the port (authoritative snapshot)."""
    sub = Subscription(rig.core, VIEWER, 'demo', rig.run_id, 'oracle', KNOWN, NEW_ID).open()
    return sub.run_state, sub.tasks, sub.cursor


def head(rig):
    with rig.store.read() as r:
        return r.last_sequence('project:demo')


class Subscriptions(unittest.TestCase):
    def setUp(self):
        self.rig = ts.Rig(self)
        self.rig.materialize()

    def sub(self, port=None, caller=VIEWER, client='ui-1'):
        return Subscription(port or self.rig.core, caller, 'demo', self.rig.run_id, client, KNOWN, NEW_ID).open()

    def test_com005_reconnect_replays_the_missed_range(self):
        sub = self.sub()
        self.rig.drive()                                                                   # several commits
        sub.pull()
        self.assertEqual((sub.run_state, sub.tasks), oracle(self.rig)[:2])
        sub.ack()
        cut = sub.cursor
        sub2 = None                                                                        # disconnect
        sha = self.rig.drive()[-1].detail
        self.rig.approve(sha)
        self.rig.drive()                                                                   # commits after the cut
        sub2 = Subscription(self.rig.core, VIEWER, 'demo', self.rig.run_id, 'ui-1', KNOWN, NEW_ID)
        sub2.epoch, sub2.cursor = sub.epoch, cut                                           # resume from the ACK
        sub2.run_state, sub2.tasks = sub.run_state, dict(sub.tasks)
        n = sub2.pull()
        self.assertEqual(sub2.applied, list(range(cut + 1, head(self.rig) + 1)))         # exactly the missed range
        self.assertEqual(n, head(self.rig) - cut)
        self.assertEqual((sub2.run_state, sub2.tasks), oracle(self.rig)[:2])              # matches a fresh snapshot

    def test_com004_and_com006_duplicates_and_reordering(self):
        sub = self.sub()
        sub2 = self.sub(client='ui-2')
        self.rig.drive()
        events = self.rig.core.events(VIEWER, 'project:demo', sub.cursor, 1000)
        e1, e2 = events[0], events[1]
        self.assertEqual(sub.offer(e1), 1)
        self.assertEqual(sub.offer(e1), 0)                                                 # duplicate: no change
        self.assertEqual(sub.duplicates, 1)
        cursor = sub.cursor
        # deliver a future event first: buffered, never applied before the gap is filled
        before = dict(sub2.tasks)
        sub2._receive(events[2])
        self.assertEqual((sub2.cursor, sub2.tasks), (events[0].sequence - 1, before))     # 3rd held back
        sub2._receive(e1)
        self.assertEqual(sub2.cursor, e1.sequence)                                         # still not 3rd
        sub2._receive(e2)                                                                  # gap filled
        self.assertEqual(sub2.cursor, events[2].sequence)
        self.assertEqual(sub2.applied, [e.sequence for e in events[:3]])
        # a live gap is repaired by replay from the journal, in order (MT-CP §5)
        sub3 = Subscription(self.rig.core, VIEWER, 'demo', self.rig.run_id, 'ui-3', KNOWN, NEW_ID)
        sub3.epoch, sub3.cursor, sub3.run_state, sub3.tasks = sub.epoch, events[0].sequence - 1, None, {}
        sub3.offer(events[3])
        self.assertEqual(sub3.applied, [e.sequence for e in events])
        self.assertEqual(cursor, e1.sequence)

    def test_com028_unknown_schema_version_forces_resync(self):
        sub = self.sub()
        old = Subscription(self.rig.core, VIEWER, 'demo', self.rig.run_id, 'ui-9',
                           {k: v for k, v in KNOWN.items() if k != 'task.started'}, NEW_ID).open()
        self.rig.drive()
        e = self.rig.core.events(VIEWER, 'project:demo', sub.cursor, 1)[0]
        with self.assertRaises(ResyncRequired):
            sub.offer(replace(e, schema_version=e.schema_version + 1))
        self.assertEqual(sub.applied, [])                                                  # nothing skipped
        with self.assertRaises(ResyncRequired):
            old.pull()
        fresh = self.sub(client='ui-9')                                                    # fresh snapshot recovers
        fresh.pull()
        self.assertEqual((fresh.run_state, fresh.tasks), oracle(self.rig)[:2])

    def test_epoch_mismatch_and_cursor_ahead_force_resync(self):
        sub = self.sub()
        self.rig.drive()
        sub.pull()
        sub.epoch = 'epoch-restored'
        with self.assertRaises(ResyncRequired):
            sub.ack()
        sub = self.sub()
        sub.cursor += 50
        with self.assertRaises(ResyncRequired):
            sub.ack()

    def test_com026_independent_offsets(self):
        a, b = self.sub(caller=VIEWER, client='ui-1'), self.sub(caller=VIEWER2, client='ui-1')
        self.rig.drive()
        a.pull()
        self.assertEqual(a.ack(), head(self.rig))
        self.assertEqual(b.ack(), b.cursor)                                                # b's offset unchanged
        self.assertLess(b.cursor, a.cursor)
        # the offsets are held by the server: a reconnecting client resumes from the stored ACK, not its memory
        self.assertEqual(self.rig.rt.last_ack('demo', 'viewer:ui-1', 'project:demo'), a.cursor)
        self.assertEqual(self.rig.rt.last_ack('demo', 'viewer-2:ui-1', 'project:demo'), b.cursor)
        again = Subscription(self.rig.core, VIEWER2, 'demo', self.rig.run_id, 'ui-1', KNOWN, NEW_ID)
        again.epoch, again.run_state, again.tasks = b.epoch, b.run_state, dict(b.tasks)
        again.cursor = self.rig.rt.last_ack('demo', 'viewer-2:ui-1', 'project:demo')
        again.pull()
        self.assertEqual((again.run_state, again.tasks), oracle(self.rig)[:2])
        relay = Relay(lambda after, n: self.rig.core.events(VIEWER, 'project:demo', after, n))
        relay.connect('a', a.cursor)
        relay.connect('b', b.cursor)
        relay.wake()
        self.assertEqual(relay.take('a'), [])
        self.assertEqual(len(relay.take('b')), a.cursor - b.cursor)                       # not marked delivered by a


class RelayBackpressure(unittest.TestCase):
    def test_com009_laggard_disconnected_writer_continues_then_replays(self):
        rig = ts.Rig(self)
        relay = Relay(lambda after, n: rig.core.events(VIEWER, 'project:demo', after, n), max_messages=8,
                      max_bytes=64 * 1024)
        rig.sched = ts.Scheduler(rig.core, rig.store, rig.rt, rig.gov, rig.fx, rig.clock, rig.ids,
                                 'core.scheduler', jitter=lambda: 0.5, poll_s=0.05, notify=relay.wake)
        rig.materialize()
        fast = Subscription(rig.core, VIEWER, 'demo', rig.run_id, 'fast', KNOWN, NEW_ID).open()
        slow = Subscription(rig.core, VIEWER2, 'demo', rig.run_id, 'slow', KNOWN, NEW_ID).open()
        relay.connect('fast', fast.cursor)
        relay.connect('slow', slow.cursor)
        slow.ack()
        for _ in range(40):                                                                # writer runs; slow stalls
            if not rig.run().active:
                break
            r = rig.step()
            for kind, msg in relay.take('fast'):
                self.assertEqual(kind, 'durable')                                         # fast is never cut off
                fast.offer(msg)
            if r.kind == 'awaiting_approval':
                rig.approve(r.detail)
        self.assertEqual(rig.run().state.value, 'COMPLETED')                              # never blocked
        st = relay.state('slow')
        self.assertFalse(st.connected)
        self.assertEqual(st.disconnects, 1)
        self.assertTrue(relay.state('fast').connected)
        self.assertEqual(fast.cursor, head(rig))
        # the laggard resumes from its stored offset through the journal, with no gap
        resumed = Subscription(rig.core, VIEWER2, 'demo', rig.run_id, 'slow', KNOWN, NEW_ID)
        resumed.epoch, resumed.cursor = slow.epoch, slow.cursor
        resumed.run_state, resumed.tasks = slow.run_state, dict(slow.tasks)
        resumed.pull()
        self.assertEqual(resumed.applied, list(range(slow.cursor + 1, head(rig) + 1)))
        self.assertEqual((resumed.run_state, resumed.tasks), oracle(rig)[:2])

    def test_disconnect_is_signalled_and_bytes_bound_durable_queue(self):
        rig = ts.Rig(self)
        rig.materialize()
        relay = Relay(lambda after, n: rig.core.events(VIEWER, 'project:demo', after, n), max_messages=100,
                      max_bytes=1500)                                                      # byte bound trips first
        relay.connect('ui', 0)
        rig.drive()
        relay.wake()
        st = relay.state('ui')
        self.assertFalse(st.connected)
        self.assertLess(st.sent, head(rig))
        self.assertEqual(relay.take('ui'), [('disconnected', 0)])                        # nothing was taken
        # MT-CP §8: the laggard replays from the journal (never through the relay) from the cursor it was handed,
        # then reconnects at its new cursor; nothing is skipped
        sub = Subscription(rig.core, VIEWER, 'demo', rig.run_id, 'ui', KNOWN, NEW_ID)
        sub.epoch, sub.cursor, sub.run_state, sub.tasks = 'e', 0, None, {}
        sub.pull()
        self.assertEqual(sub.applied, list(range(1, head(rig) + 1)))
        relay.connect('ui', sub.cursor)
        relay.wake()
        self.assertEqual(relay.take('ui'), [])                                             # caught up, connected
        self.assertTrue(relay.state('ui').connected)

    def test_transient_size_is_validated(self):
        relay = Relay(lambda after, n: (), max_messages=4, max_bytes=1000)
        relay.connect('ui', 0)
        for bad in (0, -5, 1.5, None):
            with self.assertRaises(ValueError):
                relay.offer_transient('k', {}, bad)
        relay.offer_transient('a', {}, 100)
        relay.offer_transient('huge', {}, 5000)                                            # cannot fit: dropped
        st = relay.state('ui')
        self.assertEqual((list(st.transient), st.dropped_transient), (['a'], 1))         # nothing evicted for it
        full = Relay(lambda after, n: (), max_messages=2, max_bytes=10_000)
        full.connect('ui', 0)
        q = full.state('ui')
        q.durable.extend(['d1', 'd2'])                                                     # durables fill the queue
        full.offer_transient('t', {}, 10)
        self.assertEqual((list(q.transient), q.dropped_transient), ([], 1))

    def test_com009_transients_coalesce_and_drop_oldest(self):
        relay = Relay(lambda after, n: (), max_messages=4, max_bytes=10_000)
        relay.connect('ui', 0)
        for i in range(100):
            relay.offer_transient('progress:t-model', {'pct': i}, 100)                    # same key: coalesced
        st = relay.state('ui')
        self.assertEqual((len(st.transient), st.coalesced), (1, 99))
        for k in range(10):
            relay.offer_transient('progress:t-%d' % k, {'pct': k}, 100)
        self.assertEqual(len(st.transient), 4)                                             # bounded by count
        self.assertEqual(st.dropped_transient, 7)                                          # oldest dropped
        self.assertEqual([m[1][0] for m in relay.take('ui')], ['progress:t-6', 'progress:t-7', 'progress:t-8',
                                                               'progress:t-9'])
        relay.offer_transient('big', {'x': 1}, 20_000)                                     # bounded by bytes
        self.assertEqual(st.dropped_transient, 8)
        self.assertEqual(relay.take('ui'), [])


class Com027(unittest.TestCase):
    """Snapshot plus concurrent commits under repeated randomized interleavings (duplicates, reordering, live and
    replay mixed, reconnects): no missing committed sequence, and the projection equals the authoritative state."""

    def test_randomized(self):
        for seed in range(10):
            with self.subTest(seed=seed):
                rng = random.Random(1000 + seed)
                rig = ts.Rig(self)
                relay = Relay(lambda after, n: rig.core.events(VIEWER, 'project:demo', after, n), max_messages=6)
                rig.sched = ts.Scheduler(rig.core, rig.store, rig.rt, rig.gov, rig.fx, rig.clock, rig.ids,
                                         'core.scheduler', jitter=lambda: 0.5, poll_s=0.05, notify=relay.wake)
                rig.materialize()
                port = FaultyPort(rig.core, rng)
                sub = Subscription(port, VIEWER, 'demo', rig.run_id, 'ui', KNOWN, NEW_ID).open()
                relay.connect('ui', sub.cursor)
                start = sub.cursor
                for _ in range(80):
                    if not rig.run().active and rng.random() < 0.5:
                        break
                    roll = rng.random()
                    if roll < 0.5 and rig.run().active:
                        r = rig.step()
                        if r.kind == 'awaiting_approval':
                            rig.approve(r.detail)
                    elif roll < 0.7:
                        msgs = relay.take('ui', rng.randint(1, 5))
                        rng.shuffle(msgs)
                        if msgs and msgs[0][0] == 'disconnected':
                            relay.connect('ui', sub.cursor)
                            msgs = []
                        for _, m in msgs:
                            sub.offer(m)
                            if rng.random() < 0.3:
                                sub.offer(m)                                               # duplicate delivery
                    elif roll < 0.85:
                        sub.pull()
                    elif roll < 0.95:
                        sub.ack()
                    else:                                                                  # reconnect from ACK
                        relay.connect('ui', sub.cursor)
                    if not relay.state('ui').connected:
                        relay.connect('ui', sub.cursor)
                sub.pull()
                self.assertEqual(sub.applied, list(range(start + 1, head(rig) + 1)))     # no missing seq
                self.assertEqual((sub.run_state, sub.tasks), oracle(rig)[:2])             # equals the oracle
                self.assertEqual(sub.ack(), head(rig))


if __name__ == '__main__':
    unittest.main()
