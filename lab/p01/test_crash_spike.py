"""Synthetic abrupt-exit recovery probes, not power-loss or production acceptance."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from poc import Journal


class CrashRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'crash.db'
        j = Journal(self.path)
        j.start('demo')
        self.epoch = j.snapshot('demo')[0]
        j.close()

    def child(self, script):
        return subprocess.run(
            [sys.executable, '-c', script, str(self.path)],
            cwd=Path(__file__).resolve().parent,
            capture_output=True, timeout=10, check=False,
        )

    def test_abrupt_exit_before_commit(self):
        result = self.child("""import os, sys
from poc import Journal
j = Journal(sys.argv[1])
with j.tx(True):
    j.db.execute("UPDATE head SET seq=1,state='RUNNING' WHERE project='demo'")
    j.db.execute("INSERT INTO events VALUES ('demo',1,'synthetic-event','RUNNING')")
    os._exit(73)
""")
        self.assertEqual(result.returncode, 73, result.stderr)
        j = Journal(self.path)
        try:
            self.assertEqual(j.snapshot('demo'), (self.epoch, 0, 'READY'))
            self.assertEqual(j.replay('demo', self.epoch, 0), [])
            self.assertEqual(j.change('demo', 'k', 0, 'RUNNING'), 1)
        finally:
            j.close()

    def test_abrupt_exit_after_commit_before_response(self):
        result = self.child("""import os, sys
from poc import Journal
j = Journal(sys.argv[1])
assert j.change('demo','k',0,'RUNNING') == 1
os._exit(74)
""")
        self.assertEqual(result.returncode, 74, result.stderr)
        j = Journal(self.path)
        try:
            self.assertEqual(j.snapshot('demo'), (self.epoch, 1, 'RUNNING'))
            self.assertEqual(j.change('demo', 'k', 0, 'RUNNING'), 1)
            self.assertEqual(len(j.replay('demo', self.epoch, 0)), 1)
            with self.assertRaises(ValueError):
                j.change('demo', 'k', 0, 'DIFFERENT')
        finally:
            j.close()

    def test_stale_writer_separate_connection(self):
        a, b = Journal(self.path), Journal(self.path)
        try:
            self.assertEqual(a.snapshot('demo')[1], 0)
            self.assertEqual(b.snapshot('demo')[1], 0)
            a.change('demo', 'first', 0, 'RUNNING')
            with self.assertRaises(ValueError):
                b.change('demo', 'second', 0, 'OTHER')
            self.assertEqual(b.snapshot('demo')[1:], (1, 'RUNNING'))
            self.assertEqual(len(b.replay('demo', self.epoch, 0)), 1)
        finally:
            a.close()
            b.close()
