"""SecurityAudit: writes the audit of authorization denials and secret refusals (TD-014; blueprint §8 SEC-19;
COM-013; MT-CP §6 rate limits).

- A denial outside any open store transaction is written at once, in its own short transaction.
- A denial raised inside a caller's open transaction (`publish(tx=...)`) is queued and written by the next own
  transaction or by `flush()` / `close()`; queued and suppressed counts are lost on a crash (TD-014 item 2).
- `AuditBound` limits rows per principal and in total per minute; the rest is counted and written later as one
  `audit.suppressed` row per principal (TD-014 item 3).
- Writing the audit never changes the answer to the request: a failure is counted in `write_failures`, the request
  stays rejected.
"""
import threading

from mtac.domain.audit import SUPPRESSED, AuditBound, AuditEntry, Surface
from mtac.domain.chain import chain_timestamp


class SecurityAudit:
    SURFACE_CAP = 1024                                   # principals remembered for suppressed rows
    REQUEUE_CAP = 1024                                   # entries kept after a failed write

    def __init__(self, store, clock, new_id, burst=60):
        self._store, self._clock, self._new_id = store, clock, new_id
        self._bound = AuditBound(burst)
        self._queue, self._last_surface = [], {}
        self._lock = threading.Lock()
        self.write_failures = 0

    def _minute(self):
        return self._clock().replace(second=0, microsecond=0)

    def _entry(self, surface, principal, topic, project, reason, count=1):
        return AuditEntry.make(self._new_id(), chain_timestamp(self._clock()), principal, surface, topic, project,
                               reason, count)

    def record(self, surface, principal, topic, project, reason, *, in_tx=False):
        surface = Surface(surface)
        with self._lock:
            if principal in self._last_surface or len(self._last_surface) < self.SURFACE_CAP:
                self._last_surface[principal] = surface          # bounded like the counters (review MINOR)
            if not self._bound.admit(principal, self._minute()):
                return False
            self._queue.append(self._entry(surface, principal, topic, project, reason))
        if not in_tx:
            self.flush()
        return True

    def _suppressed(self, pairs):
        return [self._entry(self._last_surface.get(p, Surface.COMMAND), p, None, None, SUPPRESSED, n)
                for p, n in pairs]

    def flush(self):
        """Write queued entries and the suppressed counts that are due. Must not be called inside an open store
        transaction of the same store."""
        with self._lock:
            entries = self._queue + self._suppressed(self._bound.due(self._minute()))
            self._queue = []
        self._write(entries)

    def close(self):
        with self._lock:
            entries = self._queue + self._suppressed(self._bound.drain())
            self._queue = []
        self._write(entries)

    def _write(self, entries):
        if not entries:
            return
        try:
            with self._store.transaction() as tx:
                for e in entries:
                    tx.append_audit(e)
        except Exception:                                   # noqa: BLE001 - the denial stands
            with self._lock:                                 # keep them for the next flush, bounded (review MINOR)
                keep = entries[:max(0, self.REQUEUE_CAP - len(self._queue))]
                self._queue = keep + self._queue
                self.write_failures += len(entries) - len(keep)

    @property
    def pending(self):
        return len(self._queue) + self._bound.pending
