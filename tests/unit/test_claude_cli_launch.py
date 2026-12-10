"""CR-001 WP-P05A-03: Claude CLI isolation on Windows (offline). PROPOSAL mode only; AGENT mode is a typed refusal.
The launch policy is an allowlist checked before any spawn; nothing here starts the CLI."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from mtac.platform import paths                                                        # noqa: E402
from mtac.platform.paths import CHILD_ENV_ALLOW, PathError, PathManager, Roots         # noqa: E402
from mtac.ports.messages import ContractError                                          # noqa: E402
from mtac.providers import claude_cli                                                  # noqa: E402
from mtac.providers.claude_cli import (ClaudeMode, check_launch, check_mode, launch_argv,  # noqa: E402
                                       launch_environment)


PROMPT = 'Return the word ok.'


def with_extra(extra):
    argv = launch_argv('claude.exe', PROMPT)
    i = argv.index('--')
    return argv[:i] + list(extra) + argv[i:]


class ModeTests(unittest.TestCase):
    def test_proposal_is_allowed_everywhere(self):
        for platform in ('win32', 'linux', 'darwin'):
            check_mode(ClaudeMode.PROPOSAL, platform)

    def test_agent_is_refused_on_native_windows(self):
        with self.assertRaises(ContractError) as e:
            check_mode(ClaudeMode.AGENT, 'win32')
        self.assertEqual(e.exception.reason, 'isolation_unavailable:claude_sandbox_not_on_native_windows')

    def test_agent_is_refused_elsewhere_until_verified(self):
        with self.assertRaises(ContractError) as e:
            check_mode(ClaudeMode.AGENT, 'linux')
        self.assertEqual(e.exception.reason, 'isolation_unavailable:claude_agent_isolation_not_verified')


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = self.tmp / 'claude-home'
        self.default = self.tmp / 'profile' / '.claude'
        self.trusted = self.tmp / 'trusted'
        self.workspace = self.tmp / 'workspaces' / 'p1'
        for d in (self.home, self.trusted, self.workspace):
            d.mkdir(parents=True)
        self.cwd = self.tmp / 'run-cwd'
        self.cwd.mkdir()
        self.base = {'SystemRoot': 'C:/Windows', 'PATH': 'C:/Windows', 'USERPROFILE': str(self.tmp / 'profile')}

    def launch(self, argv=None, env=None, cwd='default'):
        argv = launch_argv('claude.exe', PROMPT) if argv is None else argv
        env = launch_environment(self.base, self.home) if env is None else env
        cwd = self.cwd if cwd == 'default' else cwd
        check_launch(argv, env, cwd, self.home, self.default, CHILD_ENV_ALLOW,
                     protected=(self.trusted, self.workspace))

    def refused(self, code, **kw):
        with self.assertRaises(ContractError) as e:
            self.launch(**kw)
        self.assertEqual(e.exception.reason, 'launch_policy:' + code)

    def test_built_launch_passes(self):
        self.launch()
        base = launch_argv('claude.exe', PROMPT)
        for flag, value in (('--json-schema', '{"type": "object"}'), ('--system-prompt', 'be brief')):
            with self.subTest(flag):                                            # G05A review: unverified flags
                self.refused('flag_not_allowlisted', argv=base[:-2] + [flag, value] + base[-2:])

    def test_built_argv_has_no_tools_no_mcp_no_prompt(self):
        argv = launch_argv('claude.exe', PROMPT)
        self.assertEqual(argv[argv.index('--tools') + 1], '')
        self.assertEqual(argv[argv.index('--setting-sources') + 1], 'user')
        self.assertEqual(argv[argv.index('--permission-mode') + 1], 'dontAsk')
        self.assertIn('--strict-mcp-config', argv)
        self.assertIn('--no-session-persistence', argv)
        self.assertNotIn('--bare', argv)

    def test_dangerous_or_unknown_flags_are_refused(self):
        for extra in (['--dangerously-skip-permissions'], ['--allow-dangerously-skip-permissions'],
                      ['--add-dir', 'C:/'], ['--fallback-model', 'x'], ['--bare'], ['--mcp-config', 'm.json'],
                      ['--plugin-dir', 'p'], ['--continue'], ['--resume', 'x'], ['--safe-mode'],
                      ['--allowedTools', 'Bash'], ['--model', 'x'], ['--some-future-flag']):
            self.refused('flag_not_allowlisted', argv=with_extra(extra))

    def test_required_values_cannot_change(self):
        for flag, value in (('--tools', 'default'), ('--tools', 'Bash'), ('--permission-mode', 'bypassPermissions'),
                            ('--permission-mode', 'acceptEdits'), ('--setting-sources', 'user,project'),
                            ('--output-format', 'text'), ('--max-turns', '5'), ('--settings', 's.json'),
                            ('--settings', '{"disableAllHooks":false}')):
            argv = launch_argv('claude.exe', PROMPT)
            argv[argv.index(flag) + 1] = value
            self.refused('required_value_changed', argv=argv)

    def test_missing_switch_or_duplicate(self):
        for flag in claude_cli.REQUIRED_SWITCHES:
            argv = launch_argv('claude.exe', PROMPT)
            argv.remove(flag)
            self.refused('missing_required_flag', argv=argv)
        self.refused('duplicate_flag', argv=with_extra(['--tools', '']))

    def test_prompt_is_the_single_argument_after_double_dash(self):
        argv = launch_argv('claude.exe', '--dangerously-skip-permissions')
        self.assertEqual(argv[-2:], ['--', '--dangerously-skip-permissions'])
        self.launch(argv=argv)                                  # after `--` it is text, never a flag
        self.refused('positional_argument', argv=with_extra(['write a file']))
        self.refused('prompt_not_single_argument', argv=launch_argv('claude.exe', PROMPT) + ['more'])
        self.refused('prompt_missing', argv=launch_argv('claude.exe', PROMPT)[:-2])
        self.refused('prompt_size', argv=launch_argv('claude.exe', ''))
        self.refused('prompt_size', argv=launch_argv('claude.exe', 'x' * (claude_cli.MAX_PROMPT + 1)))
        self.refused('prompt_size', argv=launch_argv('claude.exe', 'a' + chr(0) + 'b'))

    def test_environment_rules(self):
        good = launch_environment(self.base, self.home)
        self.refused('environment_not_allowlisted', env=dict(good, ANTHROPIC_BASE_URL='http://x'))
        self.refused('environment_not_allowlisted', env=dict(good, HTTPS_PROXY='http://x'))
        self.refused('environment_not_allowlisted', env=dict(good, ANTHROPIC_API_KEY='sk-x'))
        self.refused('launch_switch_missing', env={k: v for k, v in good.items() if k != 'DISABLE_UPDATES'})
        self.refused('launch_switch_missing', env=dict(good, CLAUDE_CODE_USE_POWERSHELL_TOOL='1'))
        self.refused('claude_home_unset', env={k: v for k, v in good.items() if k != 'CLAUDE_CONFIG_DIR'})
        self.refused('claude_home_is_default', env=dict(good, CLAUDE_CONFIG_DIR=str(self.default)))
        self.refused('claude_home_not_mtac', env=dict(good, CLAUDE_CONFIG_DIR=str(self.tmp / 'other')))

    def test_credential_variable_is_refused_even_if_allowlisted(self):
        good = launch_environment(self.base, self.home)
        with self.assertRaises(ContractError) as e:
            check_launch(launch_argv('claude.exe', PROMPT), dict(good, CLAUDE_CODE_OAUTH_TOKEN='t'), self.cwd, self.home,
                         self.default, CHILD_ENV_ALLOW + ('CLAUDE_CODE_OAUTH_TOKEN',))
        self.assertEqual(e.exception.reason, 'launch_policy:credential_variable_set')

    def test_cwd_must_be_an_empty_unprotected_folder(self):
        self.refused('cwd_missing', cwd=None)
        self.refused('cwd_missing', cwd=self.tmp / 'nope')
        (self.cwd / '.mcp.json').write_text('{}', encoding='utf-8')
        self.refused('cwd_not_empty')
        self.refused('cwd_overlaps_protected', cwd=self.workspace)
        inner = self.trusted / 'x'
        inner.mkdir()
        self.refused('cwd_overlaps_protected', cwd=inner)
        self.refused('cwd_overlaps_protected', cwd=self.home)

    def test_mtac_settings_turn_off_hooks_plugins_memory_and_inbound(self):
        argv = launch_argv('claude.exe', PROMPT)
        settings = json.loads(argv[argv.index('--settings') + 1])
        self.assertIs(settings['disableAllHooks'], True)
        self.assertIs(settings['autoMemoryEnabled'], False)
        self.assertEqual(settings['crossSessionInbound'], 'refuse')
        self.assertEqual(settings['enabledPlugins'], {p: False for p in claude_cli.BUILTIN_PLUGINS})
        self.assertEqual(len(claude_cli.BUILTIN_PLUGINS), 3)
        self.refused('duplicate_flag', argv=with_extra(['--settings', claude_cli.MTAC_SETTINGS_JSON]))

    def test_launch_environment_carries_the_switches(self):
        env = launch_environment(self.base, self.home)
        for k in ('DISABLE_AUTOUPDATER', 'DISABLE_UPDATES', 'DISABLE_TELEMETRY', 'DISABLE_ERROR_REPORTING',
                  'CLAUDE_CODE_DISABLE_AUTO_MEMORY', 'CLAUDE_CODE_DISABLE_AGENT_VIEW', 'CLAUDE_CODE_DISABLE_CLAUDE_MDS',
                  'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC'):
            self.assertEqual(env[k], '1')
        self.assertEqual(env['CLAUDE_CODE_USE_POWERSHELL_TOOL'], '0')
        self.assertEqual(env['CLAUDE_CONFIG_DIR'], str(self.home))


class ClaudeHomeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def roots(self, **kw):
        t = self.tmp / 'trusted'
        base = dict(app_dir=self.tmp / 'app', config_dir=t / 'config', data_dir=t / 'data', cache_dir=t / 'cache',
                    logs_dir=t / 'logs', temp_dir=t / 'tmp', workspace_root=self.tmp / 'ws',
                    codex_home=self.tmp / 'codex-home', trusted_root=t, claude_home=self.tmp / 'claude-home')
        base.update(kw)
        return Roots(**base)

    def test_default_roots_put_claude_home_beside_codex_home(self):
        r = paths.default_roots()
        self.assertEqual(r.claude_home.name, 'claude-home')
        self.assertEqual(r.claude_home.parent, r.codex_home.parent)

    def test_mtac_home_is_returned(self):
        self.assertEqual(PathManager(self.roots()).claude_home(), self.tmp / 'claude-home')

    def test_unset_or_default_home_is_refused(self):
        with self.assertRaises(PathError):
            PathManager(self.roots(claude_home=None)).claude_home()
        with self.assertRaises(PathError):
            PathManager(self.roots(claude_home=paths.default_claude_home())).claude_home()

    def test_claude_home_never_overlaps(self):
        for other in (self.tmp / 'trusted' / 'claude', self.tmp / 'ws' / 'claude', self.tmp / 'codex-home' / 'c'):
            with self.assertRaises(PathError):
                PathManager(self.roots(claude_home=other))


if __name__ == '__main__':
    unittest.main()
