"""TP-T06-05 / TP-T09-06: the live probe's real argv passes the fail-closed launch policy, and every
bypass, non-allowlisted override or unsafe CODEX_HOME is refused (offline, nothing is spawned)."""
import os
import unittest
from pathlib import Path

from launch_policy import PolicyViolation, check_exec, default_codex_home, mtac_codex_home

WINDOWS = os.name == 'nt'
GOOD_ENV = {'CODEX_HOME': str(mtac_codex_home())}


def base(mode='workspace-write'):
    return ['codex.exe', 'exec', '--json', '--ephemeral', '--ignore-user-config', '--ignore-rules',
            '-c', 'windows.sandbox="elevated"', '-c', 'cli_auth_credentials_store="keyring"',
            '-c', 'shell_environment_policy.inherit="core"',
            '-s', mode, '-C', r'F:\work\repo', 'do the task']


class LaunchPolicyTests(unittest.TestCase):
    def refused(self, argv, env=GOOD_ENV, expect=None):
        with self.assertRaises(PolicyViolation) as cm:
            check_exec(argv, env)
        if expect:
            self.assertTrue(any(expect in p for p in cm.exception.problems), cm.exception.problems)

    def test_minimal_safe_launch_allowed(self):                          # control
        for mode in ('read-only', 'workspace-write'):
            self.assertIsNone(check_exec(base(mode), GOOD_ENV))

    @unittest.skipUnless(WINDOWS, 'live probe imports Windows-only JobTree')
    def test_live_probe_argv_for_every_mode_passes(self):
        from codex_live_probe import PROMPTS, build_argv
        for mode in PROMPTS:
            argv = build_argv('codex.exe', mode, Path(r'F:\w\repo'), Path(r'F:\w\out'), PROMPTS[mode])
            if mode == 'envpolicy':                      # deliberate gap measurement: waiver needed
                with self.assertRaises(PolicyViolation):
                    check_exec(argv, GOOD_ENV)
                self.assertIsNone(check_exec(argv, GOOD_ENV, gap_measurement=True))
            else:
                self.assertIsNone(check_exec(argv, GOOD_ENV), mode)

    def test_env_inherit_pin_required_and_only_core(self):
        no_pin = [a for a in base() if a != 'shell_environment_policy.inherit="core"']
        no_pin.remove('-c')                               # drop the orphaned -c flag of the removed pair
        self.refused(no_pin, expect='shell_environment_policy.inherit')
        self.refused(base()[:-1] + ['-c', 'shell_environment_policy.inherit="all"', 'x'])
        # the waiver covers only the missing pin, never a bypass flag
        self.refused(no_pin[:2] + ['--approve-for-me'] + no_pin[2:], expect='forbidden flag')
        with self.assertRaises(PolicyViolation):
            check_exec(no_pin[:2] + ['--approve-for-me'] + no_pin[2:], GOOD_ENV, gap_measurement=True)

    def test_codex_env_allowlist_drops_secrets(self):
        from launch_policy import codex_env
        src = {'PATH': 'p', 'SystemRoot': 'r', 'CODEX_HOME': 'h', 'MTAC_CANARY_SECRET': 's', 'MTAC_CANARY_PLAIN': 'q',
               'GITHUB_TOKEN': 't', 'OPENAI_API_KEY': 'k', 'AWS_SECRET_ACCESS_KEY': 'a', 'userprofile': 'u'}
        self.assertEqual(sorted(codex_env(src)), ['CODEX_HOME', 'PATH', 'SystemRoot', 'userprofile'])

    def test_bypass_and_widening_flags_refused(self):
        for flag in ('--dangerously-bypass-approvals-and-sandbox', '--dangerously-bypass-hook-trust',
                     '--approve-for-me', '--oss', '--enable'):
            self.refused(base()[:2] + [flag] + base()[2:], expect='forbidden flag ' + flag)
        self.refused(base()[:-1] + ['--add-dir', r'C:\Users', 'x'], expect='forbidden flag --add-dir')
        self.refused(base()[:-1] + ['-p', 'evil', 'x'], expect='forbidden flag -p')
        argv = base('danger-full-access')
        self.refused(argv, expect='sandbox mode not allowed')
        self.refused([a for a in base() if a not in ('-s', 'workspace-write')], expect='sandbox mode not allowed')

    def test_config_overrides_are_allowlisted(self):
        for kv in ('shell_environment_policy.inherit=all', 'sandbox_workspace_write.network_access=true',
                   'sandbox_permissions=["disk-full-read-access"]', 'sandbox_mode="danger-full-access"',
                   'approval_policy="never"', 'windows.sandbox="unelevated"', 'model_provider="other"'):
            self.refused(base()[:-1] + ['-c', kv, 'x'])
        self.refused([a for a in base() if a != 'cli_auth_credentials_store="keyring"' and a != '-c'] +
                     ['-c', 'windows.sandbox="elevated"'], expect='cli_auth_credentials_store')
        self.refused(base()[:-1] + ['-c', 'cli_auth_credentials_store="file"', 'x'])

    def test_required_flags(self):
        for f in ('--json', '--ephemeral', '--ignore-user-config', '--ignore-rules'):
            self.refused([a for a in base() if a != f], expect='missing required flag ' + f)
        self.refused([a for a in base() if a not in ('-C', r'F:\work\repo')], expect='missing -C')
        self.refused(['codex.exe', 'review'] + base()[2:], expect='first argument must be exec')

    def test_codex_home_must_be_mtac_home(self):                        # TP-T09-06
        self.refused(base(), env={}, expect='CODEX_HOME not set')
        self.refused(base(), env={'CODEX_HOME': str(default_codex_home())}, expect='default ~/.codex')
        self.refused(base(), env={'CODEX_HOME': r'C:\somewhere\else'}, expect='not the MTAC home')


if __name__ == '__main__':
    unittest.main()
