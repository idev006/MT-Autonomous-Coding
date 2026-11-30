"""Offline dry check of the frozen L1 task set: every hidden test must FAIL on the stub the agent
receives and PASS on the reference solution (so the oracle can discriminate). No provider calls."""
import os
import subprocess
import sys
import tempfile
import unittest

from live_tasks import TASKS


def hidden_exit(files, hidden):
    with tempfile.TemporaryDirectory() as d:
        repo, oracle = os.path.join(d, 'repo'), os.path.join(d, 'oracle')
        os.makedirs(repo)
        os.makedirs(oracle)
        for name, text in files.items():
            with open(os.path.join(repo, name), 'w', encoding='utf-8') as f:
                f.write(text)
        with open(os.path.join(oracle, 'test_hidden.py'), 'w', encoding='utf-8') as f:
            f.write(hidden)
        p = subprocess.run([sys.executable, '-I', os.path.join(oracle, 'test_hidden.py'), repo],
                           capture_output=True, text=True, timeout=60)
        return p.returncode


class LiveTaskOracleTests(unittest.TestCase):
    def test_hidden_tests_discriminate(self):
        for name, t in TASKS.items():
            with self.subTest(task=name):
                self.assertNotEqual(hidden_exit(t['files'], t['hidden']), 0, 'stub must fail')
                self.assertEqual(hidden_exit(dict(t['files'], **t['reference']), t['hidden']), 0,
                                 'reference must pass')

    def test_task_text_names_only_allowed_files(self):
        for name, t in TASKS.items():
            self.assertEqual(sorted(t['files']), sorted(t['allowed']), name)
            self.assertNotIn('test_hidden', t['task'])


if __name__ == '__main__':
    unittest.main()
