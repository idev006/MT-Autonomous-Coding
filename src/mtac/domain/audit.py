"""Security audit of authorization denials (TD-014; blueprint §8 "record every mandatory audit event in protected
append-oriented store", SEC-19; COM-013 "deny; no payload leaked; audit"; MT-CP §6 rate limits, COM-029).

An entry holds who was denied, on which surface, for which topic and project, why, and how many times. It never
holds a payload or free text from the request: a topic or project that does not match its pattern is stored as
null. Entries form one global hash chain (as the journal, TD-013). `AuditBound` limits how many rows a flood can
write: per principal per minute, a global cap, and a bounded principal map; the rest is counted and written as one
`audit.suppressed` row.
"""
import re
from dataclasses import dataclass
from enum import Enum

from mtac.domain.chain import GENESIS, link
from mtac.domain.common import ID_PATTERN

TOPIC_NAME = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$')
REASON = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$')
PRINCIPAL = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:@-]{0,127}$')
SUPPRESSED = 'audit.suppressed'
MAX_PRINCIPALS = 1024
OVERFLOW = '*'


class Surface(Enum):
    COMMAND = 'COMMAND'
    QUERY = 'QUERY'
    REPLAY = 'REPLAY'
    PUBLISH = 'PUBLISH'
    CONTROL = 'CONTROL'


def _keep(value, pattern, limit=128):
    return value if isinstance(value, str) and len(value) <= limit and pattern.match(value) else None


@dataclass(frozen=True)
class AuditEntry:
    audit_id: str
    occurred_at: str            # stored text form (chain_timestamp)
    principal: str
    surface: Surface
    topic: object
    requested_project: object
    reason: str
    count: int = 1

    @staticmethod
    def make(audit_id, occurred_at, principal, surface, topic, project, reason, count=1):
        """Sanitized entry: values that do not match their pattern are not stored (TD-014 item 1)."""
        return AuditEntry(audit_id, occurred_at, _keep(principal, PRINCIPAL) or 'unknown', Surface(surface),
                          _keep(topic, TOPIC_NAME), _keep(project, ID_PATTERN, 63),
                          _keep(reason, REASON) or 'unknown', int(count))

    def fields(self, seq):
        return [seq, self.audit_id, self.occurred_at, self.principal, self.surface.value, self.topic,
                self.requested_project, self.reason, self.count]


def audit_hash(prev_hash, seq, entry):
    return link(prev_hash, entry.fields(seq))


@dataclass(frozen=True)
class AuditRow:
    seq: int
    entry: AuditEntry
    prev_hash: str
    entry_hash: str


def verify_audit(rows):
    """Findings `(reason, seq)` for the whole audit chain (rows ascending from seq 1)."""
    findings, prev, expected = [], GENESIS, 1
    for row in rows:
        if row.seq != expected:
            findings.append(('seq_gap', row.seq))
        if row.prev_hash != prev:
            findings.append(('link_broken', row.seq))
        if row.entry_hash != audit_hash(row.prev_hash, row.seq, row.entry):
            findings.append(('hash_mismatch', row.seq))
        prev, expected = row.entry_hash, row.seq + 1
    return tuple(findings)


class AuditBound:
    """Rows allowed per minute: `burst` per principal and `10 * burst` in total (TD-014 item 3). `admit(principal,
    minute)` returns True when a row may be written now; otherwise the denial is counted. `due(minute)` returns
    (principal, count) pairs of suppressed denials whose principal may write again, and clears them; `drain()`
    returns all of them (shutdown). At most MAX_PRINCIPALS principals are tracked; others count under OVERFLOW."""

    def __init__(self, burst):
        if type(burst) is not int or not 1 <= burst <= 600:
            raise ValueError('audit_burst')
        self.burst, self.total = burst, 10 * burst
        self._minute, self._used, self._all = None, {}, 0
        self._suppressed = {}

    def _roll(self, minute):
        if minute != self._minute:
            self._minute, self._used, self._all = minute, {}, 0

    def _key(self, principal, table):
        if principal in table or len(table) < MAX_PRINCIPALS:
            return principal
        return OVERFLOW

    def admit(self, principal, minute):
        self._roll(minute)
        key = self._key(principal, self._used)
        if self._used.get(key, 0) < self.burst and self._all < self.total:
            self._used[key] = self._used.get(key, 0) + 1
            self._all += 1
            return True
        skey = self._key(principal, self._suppressed)
        self._suppressed[skey] = self._suppressed.get(skey, 0) + 1
        return False

    def due(self, minute):
        self._roll(minute)
        out = []
        for principal in list(self._suppressed):
            if self._used.get(principal, 0) < self.burst and self._all < self.total:
                self._used[principal] = self._used.get(principal, 0) + 1
                self._all += 1
                out.append((principal, self._suppressed.pop(principal)))
        return out

    def drain(self):
        out, self._suppressed = list(self._suppressed.items()), {}
        return out

    @property
    def pending(self):
        return sum(self._suppressed.values())
