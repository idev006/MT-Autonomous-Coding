"""Draft SQL contract checks, not runtime acceptance."""
import sqlite3
import unittest
from pathlib import Path

SQL = Path(__file__).with_name('persistence.sql').read_text()
H = 'a' * 64


class PersistenceChecks(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(self.db.close)
        self.db.executescript(SQL)
        for p in ('a', 'b'):
            self.db.execute("INSERT INTO project(id,state) VALUES (?,'DISCOVERY')", (p,))
        self.db.execute("INSERT INTO requirement_version VALUES ('a','r',1,?)", (H,))
        self.db.execute("INSERT INTO task VALUES ('a','t','r',1,0,'BACKLOG')")
        self.db.execute("INSERT INTO run VALUES ('a','run',?,0,'RUNNING',0)", (H,))
        self.db.execute("INSERT INTO stream_head VALUES ('a','s','e',0)")

    def test_schema(self):
        self.assertEqual(self.db.execute('PRAGMA user_version').fetchone(), (1,))
        self.assertEqual(self.db.execute('PRAGMA foreign_keys').fetchone(), (1,))
        self.assertEqual(self.db.execute('PRAGMA integrity_check').fetchone(), ('ok',))
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_cross_project(self):
        for sql in ("INSERT INTO task VALUES ('b','t','r',1,0,'BACKLOG')",
                    "INSERT INTO attempt VALUES ('b','x','run','t',1,1)",
                    "INSERT INTO task_dependency VALUES ('b','t','other')",
                    "INSERT INTO requirement_approval VALUES ('b','r',1,'d','" + H + "')"):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(sql)

    def test_constraints(self):
        for sql in ("UPDATE run SET revision=-1", "UPDATE run SET state='UNKNOWN'",
                    "UPDATE run SET state='COMPLETED',stop_intent=1",
                    "INSERT INTO task_dependency VALUES ('a','t','t')",
                    "INSERT INTO attempt VALUES ('a','x','run','t',4,1)",
                    "INSERT INTO requirement_version VALUES ('a','x',1,'not-a-hash')"):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(sql)

    def test_receipt_scope(self):
        sql = "INSERT INTO command_receipt VALUES ('a',?,'run','k',?,'{}')"
        self.db.execute(sql, ('p1', H))
        self.db.execute(sql, ('p2', H))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(sql, ('p1', 'b' * 64))
        self.assertEqual(self.db.execute('SELECT count(*) FROM command_receipt').fetchone(), (2,))

    def test_rollback(self):
        self.db.execute('BEGIN IMMEDIATE')
        self.db.execute("UPDATE run SET revision=1 WHERE project_id='a'")
        self.db.execute("UPDATE stream_head SET last_seq=1")
        self.db.execute("INSERT INTO event_journal VALUES ('a','s','e',1,'id','run.started','{}')")
        self.db.execute("INSERT INTO command_receipt VALUES ('a','p','run','k',?,'{}')", (H,))
        self.db.execute('ROLLBACK')
        self.assertEqual(self.db.execute('SELECT revision FROM run').fetchone(), (0,))
        self.assertEqual(self.db.execute('SELECT last_seq FROM stream_head').fetchone(), (0,))
        for table in ('event_journal', 'command_receipt'):
            self.assertEqual(self.db.execute('SELECT count(*) FROM ' + table).fetchone(), (0,))

    def test_offsets_and_epoch_fk(self):
        self.db.execute("INSERT INTO subscriber_offset VALUES ('a','p1','s','e',0)")
        self.db.execute("INSERT INTO subscriber_offset VALUES ('a','p2','s','e',0)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO subscriber_offset VALUES ('a','p3','s','wrong',0)")
        self.assertEqual(self.db.execute('SELECT count(*) FROM subscriber_offset').fetchone(), (2,))


if __name__ == '__main__':
    unittest.main(verbosity=2)
