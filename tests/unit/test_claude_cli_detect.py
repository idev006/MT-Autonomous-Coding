"""CR-001 WP-P05A-01: Claude CLI detection and the doctor's Claude checks. Offline: no CLI is run here; every
version text and executable is given to the code under test."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from mtac.platform import paths                                                        # noqa: E402
from mtac.platform.paths import CHILD_ENV_ALLOW, child_environment, claude_executable   # noqa: E402
from mtac.providers import claude_cli                                                  # noqa: E402
from mtac.providers.claude_cli import (CREDENTIAL_ENV, PROBE_ENV, InstallStatus, assess,  # noqa: E402
                                       credential_variables, parse_version)


def load_dev():
    spec = importlib.util.spec_from_file_location('mtac_dev_tool_claude', ROOT / 'tools' / 'dev.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class VersionTests(unittest.TestCase):
    def test_documented_shape_is_read(self):
        self.assertEqual(parse_version('2.1.211 (Claude Code)'), '2.1.211')
        self.assertEqual(parse_version('  2.1.211 (Claude Code)  \nextra'), '2.1.211')

    def test_other_shapes_are_not_guessed(self):
        for text in (None, '', 'claude 2.1.211', '2.1 (Claude Code)', 'v2.1.211 (Claude Code)',
                     'codex-cli 0.147.0', '2.1.211 (Claude Code) beta', 'error\n2.1.211 (Claude Code)'):
            self.assertIsNone(parse_version(text), text)

    def test_missing(self):
        self.assertIs(assess(False, '2.1.211 (Claude Code)').status, InstallStatus.MISSING)

    def test_unreadable(self):
        got = assess(True, 'something else')
        self.assertIs(got.status, InstallStatus.UNREADABLE)
        self.assertIsNone(got.version)
        self.assertFalse(got.supported)

    def test_owner_pin_is_2_1_only(self):
        self.assertEqual(claude_cli.SUPPORTED_CLI, frozenset({'2.1'}))  # MAC-APP-025
        got = assess(True, '2.1.332 (Claude Code)')
        self.assertEqual((got.status, got.version), (InstallStatus.SUPPORTED, '2.1.332'))
        self.assertIs(assess(True, '2.2.0 (Claude Code)').status, InstallStatus.UNSUPPORTED)

    def test_empty_pin_set_is_unpinned(self):
        got = assess(True, '2.1.211 (Claude Code)', frozenset())
        self.assertEqual((got.status, got.version), (InstallStatus.UNPINNED, '2.1.211'))
        self.assertFalse(got.supported)

    def test_pinned_range_is_major_minor(self):
        pins = frozenset({'2.1'})
        self.assertTrue(assess(True, '2.1.999 (Claude Code)', pins).supported)
        got = assess(True, '2.2.0 (Claude Code)', pins)
        self.assertEqual((got.status, got.version), (InstallStatus.UNSUPPORTED, '2.2.0'))
        self.assertIs(assess(True, '12.1.0 (Claude Code)', pins).status, InstallStatus.UNSUPPORTED)


class EnvironmentTests(unittest.TestCase):
    def test_credential_names_only(self):
        env = {'anthropic_api_key': 'sk-secret', 'CLAUDE_CODE_OAUTH_TOKEN': 'tok', 'ANTHROPIC_AUTH_TOKEN': '',
               'PATH': 'x'}
        self.assertEqual(credential_variables(env), ('ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN'))
        self.assertEqual(credential_variables({}), ())

    def test_child_environment_never_passes_credentials(self):
        planted = {name: 'planted-value' for name in CREDENTIAL_ENV}
        with mock.patch.dict(os.environ, planted):
            env = child_environment(PROBE_ENV)
        self.assertFalse({k.upper() for k in env} & set(CREDENTIAL_ENV))
        self.assertNotIn('planted-value', env.values())
        for k, v in PROBE_ENV.items():
            self.assertEqual(env[k], v)
        self.assertFalse(set(CREDENTIAL_ENV) & {a.upper() for a in CHILD_ENV_ALLOW})

    def test_probe_switches_are_the_documented_ones(self):
        self.assertEqual(set(PROBE_ENV), {'DISABLE_AUTOUPDATER', 'DISABLE_TELEMETRY', 'DISABLE_ERROR_REPORTING',
                                          'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC'})
        self.assertTrue(all(v == '1' for v in PROBE_ENV.values()))


class ExecutableTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(__import__('shutil').rmtree, self.tmp, True)

    def native(self):
        exe = self.tmp.joinpath(*paths.CLAUDE_NATIVE)
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'')
        return exe

    def test_native_on_path_wins(self):
        on_path = self.tmp / 'onpath' / 'claude.exe'
        self.native()
        with mock.patch.object(paths, 'native_tool', return_value=on_path):
            self.assertEqual(claude_executable(self.tmp), on_path)

    def test_native_installer_location(self):
        exe = self.native()
        with mock.patch.object(paths, 'native_tool', return_value=None):
            self.assertEqual(claude_executable(self.tmp), exe)

    def test_missing(self):
        with mock.patch.object(paths, 'native_tool', return_value=None):
            self.assertIsNone(claude_executable(self.tmp))

    def test_a_directory_is_not_an_executable(self):
        self.tmp.joinpath(*paths.CLAUDE_NATIVE).mkdir(parents=True)
        with mock.patch.object(paths, 'native_tool', return_value=None):
            self.assertIsNone(claude_executable(self.tmp))

    def test_npm_shim_is_never_used(self):
        shim = self.tmp / 'npm' / 'claude.cmd'
        shim.parent.mkdir()
        shim.write_text('@echo off', encoding='utf-8')
        with mock.patch.object(paths, 'find_tool', return_value=shim):
            self.assertIsNone(paths.native_tool('claude'))
            self.assertIsNone(claude_executable(self.tmp))


class DoctorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dev = load_dev()

    def run_checks(self, **kw):
        kw.setdefault('environ', {})
        return self.dev.claude_checks(**kw)

    def test_unpinned_version_is_a_warning(self):
        with mock.patch.object(claude_cli, 'SUPPORTED_CLI', frozenset()):
            out = self.run_checks(executable=Path('claude.exe'), version_text='2.1.211 (Claude Code)')
        self.assertEqual(out[0], ('WARN', 'claude: 2.1.211 found; no supported range pinned yet (CR-001 open '
                                          'point 2)'))
        self.assertEqual(out[1], ('OK', 'no Anthropic credential variables set in this environment'))

    def test_missing_never_fails_and_never_installs(self):
        with mock.patch.object(paths, 'claude_executable', return_value=None), \
                mock.patch.object(paths, 'find_tool', return_value=None), \
                mock.patch.object(self.dev.subprocess, 'run') as run:
            out = self.run_checks()
        run.assert_not_called()
        self.assertEqual(out[0][0], 'WARN')
        self.assertIn('never installs', out[0][1])

    def test_unreadable_version(self):
        out = self.run_checks(executable=Path('claude.exe'), version_text='garbage')
        self.assertEqual(out[0], ('WARN', 'claude: version not readable from `claude --version`'))

    def test_supported_and_unsupported(self):
        ok = self.run_checks(executable=Path('claude.exe'), version_text='2.1.5 (Claude Code)')
        bad = self.run_checks(executable=Path('claude.exe'), version_text='3.0.0 (Claude Code)')
        self.assertEqual(ok[0], ('OK', 'claude: 2.1.5 (supported)'))
        self.assertEqual(bad[0], ('WARN', 'claude: 3.0.0 is outside the supported range 2.1'))

    def test_credential_variable_names_are_warned_without_values(self):
        out = self.run_checks(executable=Path('claude.exe'), version_text='2.1.211 (Claude Code)',
                              environ={'ANTHROPIC_API_KEY': 'sk-very-secret'})
        self.assertEqual(out[1][0], 'WARN')
        self.assertIn('ANTHROPIC_API_KEY', out[1][1])
        self.assertNotIn('sk-very-secret', repr(out))

    def test_probe_uses_the_allowlisted_environment(self):
        with mock.patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'sk-planted'}), \
                mock.patch.object(self.dev.subprocess, 'run') as run:
            run.return_value = mock.Mock(returncode=0, stdout='2.1.211 (Claude Code)\n')
            text = self.dev.claude_version_text(Path('claude.exe'))
        self.assertEqual(text, '2.1.211 (Claude Code)')
        args, kwargs = run.call_args
        self.assertEqual(args[0], ['claude.exe', '--version'])
        self.assertNotIn('ANTHROPIC_API_KEY', kwargs['env'])
        self.assertEqual(kwargs['env']['DISABLE_AUTOUPDATER'], '1')
        self.assertIs(kwargs['stdin'], self.dev.subprocess.DEVNULL)

    def test_failed_probe_is_unreadable(self):
        with mock.patch.object(self.dev.subprocess, 'run') as run:
            run.return_value = mock.Mock(returncode=1, stdout='2.1.211 (Claude Code)\n')
            self.assertIsNone(self.dev.claude_version_text(Path('claude.exe')))
            run.side_effect = OSError
            self.assertIsNone(self.dev.claude_version_text(Path('claude.exe')))


if __name__ == '__main__':
    unittest.main()
