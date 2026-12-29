"""WP-P07-01: journal hash chain (TD-013; blueprint §8 SEC-08, SEC-19; QA-03 store tamper detection).

Both stores compute the same chain; `verify_chain` detects an edited row, a deleted or inserted row, a gap and a
moved head. Tamper tests edit the SQLite FILE through a second connection with the append-only trigger dropped, as an
attacker with file access would (TD-018 rev 2 minor: the triggers bind every connection, so going through them would
prove nothing). The v16→v17 migration chains an existing journal.
"""
import json
import shutil
import sqlite3
import tempfile
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path

import mtac.infrastructure.sqlite_store as ss
from mtac.domain.chain import GENESIS, chain_timestamp, head_of, link, verify_chain
from mtac.infrastructure.memory_store import MemoryStore
from mtac.infrastructure.sqlite_store import SQLiteStore
from mtac.ports.messages import Event

T0 = datetime(2026, 12, 30, 1, 0, tzinfo=timezone.utc)
STREAM = 'project:demo'
CORR = str(uuid.UUID(int=10 ** 9, version=4))


def eid(seq):
    return str(uuid.UUID(int=seq, version=4))


def event(seq, topic='run.started', payload=None, run_id='run-1'):
    return Event(topic, 1, eid(seq), 'core.state', CORR, None, T0, payload or {'n': seq},
                 project_id='demo', run_id=run_id, stream_id=STREAM, sequence=seq)


def fill(store, n=5):
    with store.transaction() as tx:
        for i in range(1, n + 1):
            tx.append_event(event(i))


def check(store, from_seq=1):
    with store.read() as r:
        rows = r.chain_rows(STREAM, from_seq)
        return verify_chain(rows, r.last_sequence(STREAM), r.chain_anchor(STREAM, from_seq - 1), from_seq)


class _Stores:
    def make(self):
        raise NotImplementedError

    def test_chain_links_and_verifies(self):
        store = self.make()
        fill(store)
        with store.read() as r:
            rows = r.chain_rows(STREAM)
        self.assertEqual([c.seq for c in rows], [1, 2, 3, 4, 5])
        self.assertEqual(rows[0].prev_hash, GENESIS)
        for a, b in zip(rows, rows[1:]):
            self.assertEqual(b.prev_hash, a.entry_hash)
        self.assertEqual(check(store), ())
        self.assertEqual(head_of(rows), (5, rows[-1].entry_hash))

    def test_range_check_is_anchored(self):
        """A gate checks from its run's first sequence, anchored on the stored hash before it (MAJOR-9)."""
        store = self.make()
        fill(store, 6)
        self.assertEqual(check(store, 3), ())
        self.assertEqual(check(store, 7), ())                     # empty range at the head is consistent

    def test_hash_is_the_same_in_both_stores(self):
        a, b = MemoryStore(), self.make()
        a.register_project('demo')
        fill(a, 3)
        fill(b, 3)
        with a.read() as ra, b.read() as rb:                     # the epoch differs by design (it is hashed)
            strip = lambda rows: [c.fields()[:2] + c.fields()[3:] for c in rows]
            self.assertEqual(strip(ra.chain_rows(STREAM)), strip(rb.chain_rows(STREAM)))


class MemoryChain(_Stores, unittest.TestCase):
    def make(self):
        s = MemoryStore()
        s.register_project('demo')
        return s


class SQLiteChain(_Stores, unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.path = self.dir / 'state.sqlite3'

    def make(self):
        s = SQLiteStore(self.path)
        self.addCleanup(s.close)
        s.register_project('demo')
        return s

    def raw(self, *sql):
        """Edit the file as an attacker would: a second connection, triggers dropped (TD-018)."""
        c = sqlite3.connect(self.path)
        try:
            c.execute('DROP TRIGGER IF EXISTS event_journal_append_only_u')
            c.execute('DROP TRIGGER IF EXISTS event_journal_append_only_d')
            for stmt, args in sql:
                c.execute(stmt, args)
            c.commit()
        finally:
            c.close()

    def tampered(self, *sql):
        store = self.make()
        fill(store)
        self.raw(*sql)
        return check(store)

    def test_edited_payload_is_detected(self):
        found = self.tampered(("UPDATE event_journal SET payload_json=? WHERE seq=2", (json.dumps({'n': 99}),)))
        self.assertIn(('hash_mismatch', 2), found)

    def test_edited_envelope_field_is_detected(self):
        for column in ('topic', 'source', 'run_id', 'occurred_at', 'correlation_id'):
            with self.subTest(column=column):
                self.setUp()
                found = self.tampered(("UPDATE event_journal SET %s='x' WHERE seq=3" % column, ()))
                self.assertIn(('hash_mismatch', 3), found)

    def test_deleted_row_is_detected(self):
        found = self.tampered(("DELETE FROM event_journal WHERE seq=3", ()))
        self.assertIn(('seq_gap', 4), found)
        self.assertIn(('link_broken', 4), found)

    def test_truncated_tail_is_detected_by_the_head(self):
        found = self.tampered(("DELETE FROM event_journal WHERE seq=5", ()))
        self.assertEqual(found, (('head_mismatch', 5),))

    def test_rewritten_hash_alone_breaks_the_next_link(self):
        """Editing a row and its entry_hash without re-chaining the rest is still detected."""
        store = self.make()
        fill(store)
        with store.read() as r:
            row = r.chain_rows(STREAM)[1]
        forged = dict(row.payload, n=42)
        fields = row.fields()
        fields[7] = forged
        new_hash = link(row.prev_hash, fields)
        self.raw(("UPDATE event_journal SET payload_json=?, entry_hash=? WHERE seq=2", (json.dumps(forged), new_hash)))
        self.assertIn(('link_broken', 3), check(store))

    def test_reopen_keeps_the_chain(self):
        s = self.make()
        fill(s, 3)
        s.close()
        s2 = SQLiteStore(self.path)
        self.addCleanup(s2.close)
        with s2.transaction() as tx:
            tx.append_event(event(4))
        self.assertEqual(check(s2), ())

    def test_append_only_still_enforced(self):
        store = self.make()
        fill(store, 2)
        with self.assertRaises(sqlite3.DatabaseError):
            store._conn.execute("UPDATE event_journal SET entry_hash=? WHERE seq=1", ('0' * 64,))

    def test_migration_from_v16_chains_existing_rows(self):
        """MIG-01 share (RTM AES-006) and TD-013 item 2: a v16 journal is chained in place by the v17 step."""
        orig = ss.SCHEMA_VERSION
        try:
            ss.SCHEMA_VERSION = 16
            old = SQLiteStore(self.path)
            old.register_project('demo')
            epoch = old._epoch
            old.close()
        finally:
            ss.SCHEMA_VERSION = orig
        c = sqlite3.connect(self.path)
        c.execute('INSERT INTO stream_head VALUES (?,?,?,0)', ('demo', STREAM, epoch))
        for i in (1, 2, 3):
            c.execute('INSERT INTO event_journal VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      ('demo', STREAM, epoch, i, eid(i), 'run.started', json.dumps({'n': i}), 1, 'core.state',
                       CORR, None, chain_timestamp(T0), 'run-1', None, None))
        c.execute('UPDATE stream_head SET last_seq=3')
        c.commit()
        c.close()
        new = SQLiteStore(self.path)
        self.addCleanup(new.close)
        self.assertEqual(new._conn.execute('PRAGMA user_version').fetchone()[0], 17)
        self.assertEqual(check(new), ())
        with new.transaction() as tx:
            tx.append_event(event(4))
        self.assertEqual(check(new), ())
        with self.assertRaises(sqlite3.DatabaseError):            # trigger recreated by the migration step
            new._conn.execute("UPDATE event_journal SET topic='x' WHERE seq=1")


class VerifyChainUnit(unittest.TestCase):
    def test_empty_stream(self):
        self.assertEqual(verify_chain((), 0), ())
        self.assertEqual(verify_chain((), 2), (('head_mismatch', 2),))


if __name__ == '__main__':
    unittest.main()
