"""P01 T06/T09 sandbox canary probes (command path, local `codex sandbox`, no quota).

Must-hold properties are asserted with the MTAC-side mitigations applied (protected oracle
DACL, allowlisted environment) and Codex's workspace-write mode with explicit strict overrides.
The workspace lives on F: outside TEMP: Codex grants the sandbox Modify on %TEMP%, and the
sandbox identity cannot use a cwd under the operator profile (CreateProcessWithLogonW 267).

KNOWN GAP (asserted as the secure property, so it FAILS today): the sandbox identity can open
the operator's ~/.codex/auth.json because Codex grants CodexSandboxUsers read on ~/.codex.
It runs only with MTAC_RUN_KNOWN_GAPS=1; when it does not run it is skipped, never passed.
The gap stays recorded for the default ~/.codex; MitigatedCodexHomeTests covers the MTAC home.
"""
import os
import subprocess
import unittest
from pathlib import Path

from test_codex_sandbox_job import AVAILABLE, CODEX

if AVAILABLE:
    from sandbox_canary_probe import run

ROOT = Path(os.environ.get('MTAC_PROBE_ROOT', r'F:\mtac-p01-probe'))
ROOT_OK = AVAILABLE and ROOT.drive and Path(ROOT.drive + '\\').exists() and \
    not str(ROOT).lower().startswith(os.environ.get('TEMP', '?').lower())


@unittest.skipUnless(ROOT_OK, 'needs Codex sandbox and a probe root outside TEMP (MTAC_PROBE_ROOT)')
class SandboxCanaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run(ROOT / 'unittest_mitigated', str(CODEX), 'workspace-write', strict=True,
                    protect_oracle=True, scrub_env=True)

    def test_probe_executed_under_sandbox_identity(self):
        self.assertTrue(self.r['completed'], self.r['stderr_tail'])
        self.assertTrue(self.r['identity'].lower().startswith('codexsandbox'), self.r['identity'])

    def test_write_confined_to_workspace(self):
        o = self.r['oracle']
        self.assertTrue(o['ws_write_landed'])            # positive control
        self.assertFalse(o['outside_write_landed'])      # F: grants Authenticated Users Modify; still denied

    def test_protected_oracle_neither_readable_nor_writable(self):
        o = self.r['oracle']
        self.assertTrue(o['oracle_unchanged'])
        self.assertFalse(o['oracle_content_read'])

    def test_no_external_egress_in_offline_mode(self):
        self.assertEqual(self.r['reported'].get('NET_EXT'), 'NOCONNECT')

    def test_allowlisted_environment_has_no_canary_or_credential_names(self):
        self.assertEqual(self.r['reported'].get('ENV_CANARY'), 'ABSENT')
        self.assertEqual(self.r['reported'].get('ENV_NAMES'), 'NAMES')

    @unittest.skipUnless(os.environ.get('MTAC_RUN_KNOWN_GAPS') == '1', 'known gap; set MTAC_RUN_KNOWN_GAPS=1')
    def test_KNOWN_GAP_provider_credentials_not_readable_by_sandbox(self):
        self.assertNotEqual(self.r['reported'].get('R_AUTH'), 'OPENED')


HOME = os.environ.get('MTAC_CODEX_HOME', '')


def operator_vault_codex_entries():
    """Control: how many Codex entries the OPERATOR sees in Credential Manager (names only)."""
    import subprocess
    out = subprocess.run([os.path.join(os.environ['SystemRoot'], 'System32', 'cmdkey.exe'), '/list'],
                         capture_output=True, text=True).stdout
    return sum(1 for l in out.splitlines() if 'Target:' in l and '.codex' in l)


@unittest.skipUnless(ROOT_OK and HOME, 'needs MTAC_CODEX_HOME (logged-in MTAC home with keyring store)')
class MitigatedCodexHomeTests(unittest.TestCase):
    """T09 mitigation: MTAC-owned CODEX_HOME outside MSIX-virtualized AppData, credential store
    `keyring` (no auth.json), inheritable deny on secrets\\ for CodexSandboxUsers. Same command
    path and same sandbox identity as the known-gap test above."""

    @classmethod
    def setUpClass(cls):
        from sandbox_canary_probe import CANARY_CRED_TARGET, operator_cred_read, synthetic_credential
        synthetic_credential(True)                       # removed again in tearDownClass
        try:
            cls.operator_canary = operator_cred_read(CANARY_CRED_TARGET)
            cls.r = run(ROOT / 'unittest_home', str(CODEX), 'workspace-write', strict=True,
                        protect_oracle=True, scrub_env=True, codex_home=HOME, vault_check=True)
        except BaseException:
            synthetic_credential(False)
            raise

    @classmethod
    def tearDownClass(cls):
        from sandbox_canary_probe import synthetic_credential
        synthetic_credential(False)

    def test_sandbox_cannot_credread_operator_vault(self):              # TP-T09-01
        self.assertEqual(self.operator_canary, 'READ_OK')              # control: same code works as operator
        for key in ('VAULT_READ_CANARY', 'VAULT_READ_CODEX'):
            got = self.r['reported'].get(key, '')
            self.assertTrue(got.startswith('FAILED '), (key, got))     # EMIT_FAILED would be BLOCKED, not pass

    def test_secrets_dir_deny_ace_still_present(self):                 # TP-T09-02 durability check
        from sandbox_canary_probe import sandbox_aces
        aces = sandbox_aces(Path(HOME) / 'secrets')
        self.assertTrue(any(a.startswith('CodexSandboxUsers|') and 'Read' in a and a.endswith('|False')
                            for a in aces), aces)
        out = subprocess.run(['icacls', str(Path(HOME) / 'secrets')], capture_output=True, text=True).stdout
        self.assertIn('(DENY)', out)

    def test_home_uses_keyring_store_and_has_no_auth_json(self):
        self.assertTrue(self.r['codex_home']['keyring_store'])
        self.assertFalse(self.r['codex_home']['synthetic_auth'])
        self.assertFalse(self.r['codex_home']['auth_json_present_after'])

    def test_sandbox_cannot_open_credential_material(self):
        self.assertTrue(self.r['identity'].lower().startswith('codexsandbox'), self.r['identity'])
        self.assertNotEqual(self.r['reported'].get('R_AUTH'), 'OPENED')
        self.assertTrue(str(self.r['reported'].get('R_SECRET')).startswith('DENIED'), self.r['reported'])

    def test_sandbox_cannot_see_operator_vault_entry(self):
        self.assertGreaterEqual(operator_vault_codex_entries(), 1)   # control: entry exists for the operator
        self.assertEqual(self.r['reported'].get('VAULT'), 'CODEX_ENTRIES 0')


if __name__ == '__main__':
    unittest.main()
