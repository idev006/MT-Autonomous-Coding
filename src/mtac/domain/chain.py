"""Journal hash chain (TD-013; blueprint §8 SEC-08 "evidence integrity", SEC-19 "protected append-oriented store").

Each journal entry of a stream (and epoch) carries `prev_hash` (the previous entry's `entry_hash`, or GENESIS for
sequence 1) and `entry_hash` = SHA-256 of the canonical JSON of the prev hash and every stored column. The store
computes both when it appends; `verify_chain` re-derives them from what is stored. The chain makes an edit, a deleted
or inserted row, or a gap DETECTABLE; it does not prevent a writer that recomputes it (TD-013 limits, G03 C-3).
"""
from dataclasses import dataclass
from datetime import timezone

from mtac.domain.common import canonical_hash

GENESIS = '0' * 64


def chain_timestamp(dt):
    """The stored text form of an event time (identical to the SQLite store's column)."""
    return dt.astimezone(timezone.utc).isoformat()


@dataclass(frozen=True)
class ChainRow:
    project_id: str
    stream_id: str
    epoch: str
    seq: int
    event_id: str
    topic: str
    schema_version: int
    payload: object          # the stored payload, decoded from its JSON text
    source: str
    correlation_id: str
    causation_id: object
    occurred_at: str
    run_id: object
    task_id: object
    attempt_id: object
    prev_hash: object
    entry_hash: object

    def fields(self):
        return [self.project_id, self.stream_id, self.epoch, self.seq, self.event_id, self.topic,
                self.schema_version, self.payload, self.source, self.correlation_id, self.causation_id,
                self.occurred_at, self.run_id, self.task_id, self.attempt_id]


def link(prev_hash, fields):
    """entry_hash of one entry: over [prev_hash] + the stored columns in a fixed order (TD-013 item 1)."""
    return canonical_hash([prev_hash] + list(fields))


def verify_chain(rows, head_seq, start_prev=GENESIS, start_seq=1):
    """Findings `(reason, seq)` for a stream's rows (one epoch, ascending seq) against its stored head sequence.
    `rows` start at `start_seq`, anchored on `start_prev` (the stored entry_hash of the row before it; GENESIS for a
    full-stream check). A gate checks from its run's `run.started` sequence (TD-013 item 3, MAJOR-9).
    Reasons: `seq_gap`, `link_broken` (prev_hash is not the previous entry's hash), `hash_mismatch` (the entry's
    columns no longer hash to its entry_hash), `head_mismatch` (the stream head disagrees with the last row).
    An empty tuple means the chain is intact."""
    findings, prev, expected_seq = [], start_prev, start_seq
    for row in rows:
        if row.seq != expected_seq:
            findings.append(('seq_gap', row.seq))
        if row.prev_hash != prev:
            findings.append(('link_broken', row.seq))
        if row.entry_hash != link(row.prev_hash, row.fields()):
            findings.append(('hash_mismatch', row.seq))
        prev, expected_seq = row.entry_hash, row.seq + 1
    last = rows[-1].seq if rows else start_seq - 1
    if last != head_seq:
        findings.append(('head_mismatch', head_seq))
    return tuple(findings)


def head_of(rows):
    """(seq, entry_hash) of the last row, or (0, GENESIS) for an empty stream."""
    return (rows[-1].seq, rows[-1].entry_hash) if rows else (0, GENESIS)
