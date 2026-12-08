"""CR-001 WP-P05A-02: the Claude CLI's authenticated state, read only from `claude auth status --json`, and the
secret-isolation rules around it (AI-07). Offline: every status output is given to the code under test."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from mtac.platform import paths                                                        # noqa: E402
from mtac.providers import claude_cli                                                  # noqa: E402
from mtac.providers.claude_cli import AuthState, parse_auth_status                     # noqa: E402

SECRET_EMAIL = 'owner-secret@example.invalid'
SECRET_DIR = 'X:/private/profile/.claude'


def status(**fields):
    base = {'loggedIn': True, 'authMethod': 'subscription_x', 'apiProvider': 'firstParty', 'email': SECRET_EMAIL,
            'configDirectory': SECRET_DIR, 'orgName': 'Secret Org'}
    base.update(fields)
    return json.dumps(base)


def load_dev():
    spec = importlib.util.spec_from_file_location('mtac_dev_tool_claude_auth', ROOT / 'tools' / 'dev.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ParseTests(unittest.TestCase):
    METHODS = frozenset({'subscription_x'})

    def test_signed_in_with_an_accepted_method(self):
        got = parse_auth_status(status(), self.METHODS)
        self.assertEqual((got.state, got.method, got.provider), (AuthState.SIGNED_IN, 'subscription_x', 'firstParty'))
        self.assertTrue(got.usable)

    def test_signed_out(self):
        got = parse_auth_status(status(loggedIn=False, authMethod='none'), self.METHODS)
        self.assertEqual((got.state, got.method), (AuthState.SIGNED_OUT, 'none'))
        self.assertFalse(got.usable)

    def test_unknown_or_key_method_is_refused(self):
        for method in ('api_key', 'apiKeyHelper', 'something_new'):
            got = parse_auth_status(status(authMethod=method), self.METHODS)
            self.assertIs(got.state, AuthState.OTHER_METHOD, method)
            self.assertFalse(got.usable)

    def test_third_party_provider_is_refused(self):
        self.assertIs(parse_auth_status(status(apiProvider='bedrock'), self.METHODS).state, AuthState.OTHER_METHOD)

    def test_pinned_method_is_claude_ai_only(self):
        self.assertEqual(claude_cli.SUBSCRIPTION_METHODS, frozenset({'claude.ai'}))     # WP02 evidence, run 3
        got = parse_auth_status(status(authMethod='claude.ai', subscriptionType='max'))
        self.assertEqual((got.state, got.method, got.plan), (AuthState.SIGNED_IN, 'claude.ai', 'max'))
        self.assertIs(parse_auth_status(status(authMethod='api_key')).state, AuthState.OTHER_METHOD)

    def test_empty_method_pin_accepts_nothing(self):
        self.assertIs(parse_auth_status(status(), frozenset()).state, AuthState.OTHER_METHOD)

    def test_unreadable_output_is_unknown(self):
        for text in ('', 'not json', '[]', json.dumps({'loggedIn': 'yes'}), json.dumps({'authMethod': 'x'})):
            got = parse_auth_status(text, self.METHODS)
            self.assertIs(got.state, AuthState.UNKNOWN, text)
            self.assertFalse(got.usable)

    def test_only_allowlisted_fields_are_kept(self):
        got = parse_auth_status(status(), self.METHODS)
        self.assertNotIn(SECRET_EMAIL, repr(got))
        self.assertNotIn('Secret Org', repr(got))
        self.assertNotIn('private', repr(got))

    def test_odd_strings_are_not_copied_out(self):
        got = parse_auth_status(status(loggedIn=False, authMethod=SECRET_EMAIL + ' ' * 5), self.METHODS)
        self.assertIsNone(got.method)
        got = parse_auth_status(status(loggedIn=False, apiProvider='x' * 200), self.METHODS)
        self.assertIsNone(got.provider)


class CommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dev = load_dev()

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.home, ignore_errors=True))

    def run_cmd(self, stdout_text, environ=None, exe=Path('claude.exe'), methods=frozenset({'subscription_x'})):
        out = io.StringIO()
        with mock.patch.dict(os.environ, environ or {}, clear=False), \
                mock.patch.object(paths, 'claude_executable', return_value=exe), \
                mock.patch.object(claude_cli, 'SUBSCRIPTION_METHODS', methods), \
                mock.patch.object(paths, 'default_roots', return_value=mock.Mock(claude_home=self.home)), \
                mock.patch.object(self.dev.subprocess, 'run') as run, contextlib.redirect_stdout(out):
            for name in claude_cli.CREDENTIAL_ENV:
                if not environ or name not in environ:
                    os.environ.pop(name, None)
            run.return_value = mock.Mock(returncode=0, stdout=stdout_text, stderr='')
            code = self.dev.cmd_claude_auth(None)
        return code, out.getvalue(), run

    def test_signed_in(self):
        code, out, run = self.run_cmd(status())
        self.assertEqual(code, 0)
        self.assertIn('claude auth: SIGNED_IN (method subscription_x, provider firstParty, plan -)', out)
        args, kwargs = run.call_args
        self.assertEqual(args[0], ['claude.exe', 'auth', 'status', '--json'])
        self.assertIs(kwargs['stdin'], self.dev.subprocess.DEVNULL)
        self.assertEqual(kwargs['env']['DISABLE_AUTOUPDATER'], '1')

    def test_raw_status_never_printed(self):
        _, out, _ = self.run_cmd(status())
        for secret in (SECRET_EMAIL, 'Secret Org', 'private'):
            self.assertNotIn(secret, out)

    def test_signed_out_points_the_owner_to_sign_in_and_never_logs_in(self):
        code, out, run = self.run_cmd(status(loggedIn=False, authMethod='none'))
        self.assertEqual(code, 40)
        self.assertIn('SIGNED_OUT', out)
        self.assertIn('CLAUDE_CONFIG_DIR', out)
        self.assertIn('auth login', out)
        self.assertIn('MTAC never does', out)
        self.assertEqual(run.call_count, 1)
        self.assertNotIn('login', run.call_args[0][0])

    def test_credential_variable_stops_before_running_anything(self):
        code, out, run = self.run_cmd(status(), environ={'ANTHROPIC_API_KEY': 'sk-planted-value'})
        self.assertEqual(code, 40)
        run.assert_not_called()
        self.assertIn('ANTHROPIC_API_KEY', out)
        self.assertNotIn('sk-planted-value', out)

    def test_child_never_receives_credential_variables(self):
        with mock.patch.dict(os.environ, {'CLAUDE_CODE_OAUTH_TOKEN': 'tok-planted'}), \
                mock.patch.object(self.dev.subprocess, 'run') as run:
            run.return_value = mock.Mock(returncode=0, stdout=status(), stderr='')
            self.dev.claude_auth_status(Path('claude.exe'), self.home)
        env = run.call_args[1]['env']
        self.assertEqual(env['CLAUDE_CONFIG_DIR'], str(self.home))
        self.assertFalse({k.upper() for k in env} & set(claude_cli.CREDENTIAL_ENV))
        self.assertNotIn('tok-planted', env.values())

    def test_credential_file_is_checked_for_existence_only(self):
        cred = self.home / claude_cli.CREDENTIAL_FILE
        cred.write_text('{"secret": "must-not-be-read"}', encoding='utf-8')
        real_open = open
        opened = []

        def spy(file, *a, **k):
            opened.append(str(file))
            return real_open(file, *a, **k)
        with mock.patch('builtins.open', spy):
            code, out, _ = self.run_cmd(status())
        self.assertIn('claude-home: present; credential file present (not opened)', out)
        self.assertNotIn('must-not-be-read', out)
        self.assertFalse([f for f in opened if f.endswith('.credentials.json')])

    def test_missing_executable(self):
        code, out, run = self.run_cmd(status(), exe=None)
        self.assertEqual(code, 40)
        run.assert_not_called()

    def test_failed_run_is_unknown(self):
        with mock.patch.object(self.dev.subprocess, 'run', side_effect=OSError):
            self.assertIs(self.dev.claude_auth_status(Path('claude.exe'), self.home).state, AuthState.UNKNOWN)


if __name__ == '__main__':
    unittest.main()
