"""In-process relay (WP-P06-08; MT-CP §4 "commit then notify relay", §8 backpressure; TD-004 item 5 + R9; COM-009,
COM-026).

- One bounded queue per subscriber, counted in messages AND bytes (default 256 / 8 MiB, MT-CP §8).
- **Durable** messages come only from the journal: `wake()` (called after a commit) reads each connected
  subscriber's events after its last enqueued sequence. If a subscriber's queue would exceed either bound, that
  laggard is disconnected and its queue dropped; it resumes later from its stored ACK through `events()`. The writer
  is never blocked: `wake()` only reads the journal and never waits for a consumer.
- **Transient** messages (`offer_transient`) are coalesced by key (the latest value wins) and, when the bounds are
  reached, the oldest transient is dropped with a counter. Transients have no sequence and never affect gap
  detection. Limitation (G06 packet): no product component emits transient events yet; tests use synthetic input.
- There is no shared delivery marker: one subscriber's progress or ACK never marks anything delivered for another.
- A disconnected subscriber is told so: `take()` returns `('disconnected', last sequence handed out)` until it
  reconnects from a cursor (its stored ACK, the sequence it last applied, or a fresh snapshot). It never silently
  gets nothing, and the cursor it is given never skips an event that was queued but not taken.
- Limitation (G06 packet): the relay is not yet wired into a composition (there is no UI or IPC client before P10);
  the scheduler's `notify` hook is its only waker so far.
"""
import json
from collections import OrderedDict, deque
from dataclasses import dataclass, field

MAX_MESSAGES = 256
MAX_BYTES = 8 * 1024 * 1024
OVERHEAD = 256                       # envelope estimate per message


def size_of(event):
    try:
        body = json.dumps(_plain(event.payload), separators=(',', ':'), ensure_ascii=False)
    except (TypeError, ValueError):
        body = repr(event.payload)
    return len(body.encode('utf-8')) + OVERHEAD


def _plain(v):
    if hasattr(v, 'items'):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


@dataclass
class _Queue:
    sent: int                        # last durable sequence enqueued
    taken: int = 0                   # last durable sequence handed to the consumer (a safe resume cursor)
    connected: bool = True
    durable: deque = field(default_factory=deque)
    transient: OrderedDict = field(default_factory=OrderedDict)
    bytes: int = 0
    coalesced: int = 0
    dropped_transient: int = 0
    disconnects: int = 0


class Relay:
    def __init__(self, read_after, max_messages=MAX_MESSAGES, max_bytes=MAX_BYTES, page=200):
        """`read_after(after, limit)` returns durable events of the stream with sequence > after, in order."""
        self._read, self._max_n, self._max_b, self._page = read_after, max_messages, max_bytes, page
        self._subs = {}

    # ------------------------------------------------------------------ subscribers
    def connect(self, subscriber_id, after):
        """(Re)connect from a cursor (a snapshot head or the stored ACK)."""
        self._subs[subscriber_id] = _Queue(sent=after, taken=after)

    def state(self, subscriber_id):
        return self._subs[subscriber_id]

    def _count(self, q):
        return len(q.durable) + len(q.transient)

    def _disconnect(self, q):
        q.connected, q.durable, q.transient, q.bytes = False, deque(), OrderedDict(), 0
        q.disconnects += 1

    # ------------------------------------------------------------------ durable
    def wake(self):
        """After a commit: enqueue new journal events for every connected subscriber. Never blocks."""
        for q in self._subs.values():
            while q.connected:
                batch = self._read(q.sent, self._page)
                for e in batch:
                    size = size_of(e)
                    if self._count(q) + 1 > self._max_n or q.bytes + size > self._max_b:
                        while q.transient and (self._count(q) + 1 > self._max_n or q.bytes + size > self._max_b):
                            _, (_, tsize) = q.transient.popitem(last=False)
                            q.bytes -= tsize
                            q.dropped_transient += 1
                        if self._count(q) + 1 > self._max_n or q.bytes + size > self._max_b:
                            self._disconnect(q)           # laggard: replay from its stored offset later
                            break
                    q.durable.append(e)
                    q.bytes += size
                    q.sent = e.sequence
                if len(batch) < self._page:
                    break

    # ------------------------------------------------------------------ transient
    def offer_transient(self, key, message, size):
        if type(size) is not int or size <= 0:
            raise ValueError('transient size must be a positive int')
        for q in self._subs.values():
            if not q.connected:
                continue
            if size > self._max_b:
                q.dropped_transient += 1                 # can never fit: evict nothing for it
                continue
            if key in q.transient:
                _, old = q.transient.pop(key)
                q.bytes -= old
                q.coalesced += 1
            durable_bytes = q.bytes - sum(s for _, s in q.transient.values())
            if len(q.durable) + 1 > self._max_n or durable_bytes + size > self._max_b:
                q.dropped_transient += 1                 # durables alone leave no room: evict nothing for it
                continue
            while q.transient and (self._count(q) + 1 > self._max_n or q.bytes + size > self._max_b):
                _, (_, tsize) = q.transient.popitem(last=False)
                q.bytes -= tsize
                q.dropped_transient += 1
            if self._count(q) + 1 > self._max_n or q.bytes + size > self._max_b:
                q.dropped_transient += 1                 # no room even after dropping transients
                continue
            q.transient[key] = (message, size)
            q.bytes += size

    # ------------------------------------------------------------------ delivery
    def take(self, subscriber_id, n=MAX_MESSAGES):
        """Up to n messages: durable first, in sequence order, then the latest transients."""
        q = self._subs[subscriber_id]
        if not q.connected:
            return [('disconnected', q.taken)]
        out = []
        while q.durable and len(out) < n:
            e = q.durable.popleft()
            q.bytes -= size_of(e)
            q.taken = e.sequence
            out.append(('durable', e))
        while q.transient and len(out) < n:
            key, (msg, size) = q.transient.popitem(last=False)
            q.bytes -= size
            out.append(('transient', (key, msg)))
        return out
