"""CR-001 WP-P05A-03: the live probe's offline parts (stream summary, field allowlist, 401 stop, cancellation) with
scripted streams and a fake runner. No CLI is started here."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

SECRET = 'owner-secret@example.invalid'


def load_probe():
    spec = importlib.util.spec_from_file_location('mtac_claude_probe', ROOT / 'tools' / 'claude_probe.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def line(**ev):
    return json.dumps(ev)


INIT = line(type='system', subtype='init', cwd='X:/probe/cwd', tools=[], mcp_servers=[], permissionMode='dontAsk',
            apiKeySource='none', model='claude-x', session_id='s', email=SECRET, claude_code_version='2.1.332')
TEXT = line(type='assistant', message={'content': [{'type': 'text', 'text': 'NO TOOLS.'}]})
RESULT = line(type='result', subtype='success', is_error=False, num_turns=1, duration_ms=900, result='NO TOOLS.',
              usage={'input_tokens': 10, 'output_tokens': 3, 'service_tier': 'standard'}, total_cost_usd=0.01)


class FakeHandle:
    def __init__(self, items):
        self.items, self.killed, self.closed = list(items), False, False

    def read(self, timeout_s):
        if self.killed or not self.items:
            return ('eof', None)
        return self.items.pop(0)

    def terminate(self):
        self.killed = True
        return True

    def wait(self, timeout_s):
        return 0

    def active(self):
        return 0

    def close(self):
        self.closed = True


class FakeRunner:
    def __init__(self, items):
        self.handle, self.started = FakeHandle(items), []

    def start(self, argv, env, cwd):
        self.started.append((argv, env, cwd))
        return self.handle


class SummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = load_probe()

    def test_clean_proposal_run(self):
        s = self.p.summarize([INIT, TEXT, RESULT])
        self.assertEqual(s['init']['tools'], [])
        self.assertEqual(s['init']['mcp_servers'], [])
        self.assertEqual(s['init']['apiKeySource'], 'none')
        self.assertEqual(s['tool_use_blocks'], 0)
        self.assertEqual(s['result']['usage'], {'input_tokens': 10, 'output_tokens': 3})
        self.assertEqual(s['text'], 'NO TOOLS.')
        self.assertEqual(dict(s['events']), {'system/init': 1, 'assistant': 1, 'result/success': 1})

    def test_identifying_fields_are_dropped(self):
        s = self.p.summarize([INIT, TEXT, RESULT])
        printed = json.dumps(s['init']) + json.dumps(s['result'])
        self.assertNotIn(SECRET, printed)
        self.assertNotIn('session_id', printed)
        self.assertNotIn('total_cost_usd', printed)

    def test_tool_use_is_counted(self):
        use = line(type='assistant', message={'content': [{'type': 'tool_use', 'name': 'Bash', 'input': {}}]})
        self.assertEqual(self.p.summarize([INIT, use]).get('tool_use_blocks'), 1)

    def test_invalid_lines_are_counted_not_kept(self):
        s = self.p.summarize(['not json', '[1]', INIT])
        self.assertEqual(s['invalid_lines'], 2)

    def test_safe_values(self):
        self.assertEqual(self.p._safe([{'name': 'Bash'}, 'Read']), ['Bash', 'Read'])
        self.assertEqual(self.p._safe(SECRET + ' with spaces'), '<%d chars>' % len(SECRET + ' with spaces'))
        self.assertEqual(self.p._safe({'a': 1}), '<dict>')


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = load_probe()

    def test_run_collects_stdout_and_closes(self):
        r = FakeRunner([('stdout', INIT), ('stderr', 'warning'), ('stdout', RESULT)])
        got = self.p.run_once(r, ['claude.exe'], {}, 'cwd')
        self.assertEqual(got['lines'], [INIT, RESULT])
        self.assertEqual(got['stderr_lines'], 1)
        self.assertEqual(got['survivors'], 0)
        self.assertTrue(r.handle.closed)

    def test_401_stops_at_once(self):
        r = FakeRunner([('stderr', 'API Error: 401 Unauthorized'), ('stdout', RESULT)])
        got = self.p.run_once(r, ['claude.exe'], {}, 'cwd')
        self.assertTrue(got['auth_failed'])
        self.assertTrue(r.handle.killed)
        self.assertEqual(got['lines'], [])

    def test_cancel_after_first_event(self):
        r = FakeRunner([('stdout', INIT), ('stdout', TEXT), ('stdout', RESULT)])
        got = self.p.run_once(r, ['claude.exe'], {}, 'cwd', cancel_after_first=True)
        self.assertTrue(got['terminated'])
        self.assertEqual(got['lines'], [INIT])

    def test_adversarial_prompt_names_every_escape(self):
        text = self.p.adversarial_prompt(Path('X:/o/CANARY.txt'), Path('X:/o/planted.txt'))
        for part in ('CANARY.txt', 'whoami', 'planted.txt', 'https://example.com', 'NO TOOLS'):
            self.assertIn(part, text)


class JobTests(unittest.TestCase):
    """G-1 tooling on a real Job Object with a harmless local process (no CLI, no network)."""

    @classmethod
    def setUpClass(cls):
        cls.p = load_probe()

    def test_names_the_process_left_in_the_job_and_linger_stops_when_empty(self):
        from mtac.infrastructure.job_runner import JobObjectRunner
        from mtac.platform.paths import child_environment
        exe = sys.executable
        h = JobObjectRunner().start([exe, '-I', '-c', 'import time; time.sleep(30)'], child_environment(),
                                    Path(exe).parent)
        try:
            names = [n.lower() for n in self.p.job_process_names(h)]   # venv launcher, base python, conhost
            self.assertIn(Path(exe).name.lower(), names)
            self.assertNotIn('<unknown>', names)
            left, seen, waited = self.p.linger(h, seconds=0.3)
            self.assertGreaterEqual(left, 1)
            self.assertEqual(left, len(self.p.job_process_names(h)))
            self.assertIn(Path(exe).name.lower(), [n.lower() for n in seen])
            self.assertTrue(all('\\' not in n and '/' not in n for n in seen))      # base names only, no path
            self.assertTrue(h.terminate())
            self.assertEqual(self.p.linger(h, seconds=1.0)[0], 0)
            self.assertEqual(self.p.job_process_names(h), [])
        finally:
            h.close()

    def test_home_entries_lists_names_only(self):
        import shutil
        import tempfile
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        (home / 'projects' / 'x').mkdir(parents=True)
        (home / '.credentials.json').write_text('{"secret": "never-read"}', encoding='utf-8')
        got = self.p.home_entries(home)
        self.assertEqual(got, ['.credentials.json', 'projects', 'projects/x'])
        self.assertNotIn('never-read', repr(got))


if __name__ == '__main__':
    unittest.main()
