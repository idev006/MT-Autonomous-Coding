"""P01 T08 cross-identity named-pipe probes using the Codex sandbox identity as the client.

Local only (`codex sandbox`, no model call, no quota). Skipped, not passed, when Windows,
the Codex CLI or the provisioned elevated sandbox identities are absent.
"""
import base64
import json
import os
import subprocess
import tempfile
import threading
import unittest

from test_codex_sandbox_job import AVAILABLE, CODEX

if AVAILABLE:
    from win_pipe_spike import PipeServer, account_sid, current_user_sid, powershell_client_script, sddl_allow

SYSTEM_SID = 'S-1-5-18'


def codex_capability_sids():
    """Restricting (capability) SIDs Codex puts in sandbox tokens; read locally, never published."""
    path = os.path.join(os.environ.get('USERPROFILE', ''), '.codex', 'cap_sid')
    with open(path, encoding='utf-8') as f:
        caps = json.load(f)
    return [caps[k] for k in ('readonly', 'workspace') if k in caps]


def sandbox_powershell(script, timeout=60):
    enc = base64.b64encode(script.encode('utf-16-le')).decode()
    with tempfile.TemporaryDirectory() as ws:
        out = subprocess.run([str(CODEX), 'sandbox', '-c', 'windows.sandbox="elevated"', '--',
                              'powershell', '-NoProfile', '-NonInteractive', '-EncodedCommand', enc],
                             cwd=ws, capture_output=True, text=True, timeout=timeout)
    return out.stdout.strip().splitlines()[-1] if out.stdout.strip() else 'NO_OUTPUT rc=%s' % out.returncode


@unittest.skipUnless(AVAILABLE, 'needs Windows + Codex CLI + provisioned elevated sandbox')
class CrossIdentityPipeTests(unittest.TestCase):
    def setUp(self):
        self.me = current_user_sid()
        self.sandbox_user = account_sid('CodexSandboxOffline')
        self.sandbox_group = account_sid('CodexSandboxUsers')

    def run_case(self, sddl, policy):
        server = PipeServer(sddl)
        self.addCleanup(server.close)
        seen = {}

        def serve():
            ident = server.accept(timeout_s=20)
            seen['ident'] = ident
            if ident:
                seen['payload'] = server.recv()
                server.send(b'ALLOW' if ident['client_sid'] in policy else b'DENY')
                server.disconnect()
        t = threading.Thread(target=serve)
        t.start()
        forged = '{"source":"core","principal":"%s","topic":"gate.passed"}' % self.me
        line = sandbox_powershell(powershell_client_script(server.name, forged))
        t.join(30)
        return line, seen

    def test_group_only_dacl_still_denies_restricted_token(self):
        line, seen = self.run_case(sddl_allow(self.me, SYSTEM_SID, self.sandbox_group), {self.me})
        self.assertEqual(line, 'ERR UnauthorizedAccessException')
        self.assertIsNone(seen['ident'])

    def test_default_dacl_denies_sandbox_identity(self):
        line, seen = self.run_case(sddl_allow(self.me, SYSTEM_SID), {self.me})
        self.assertEqual(line, 'ERR UnauthorizedAccessException')
        self.assertIsNone(seen['ident'])                     # server never saw a connection

    def test_admitted_sandbox_identity_is_identified_and_denied_by_policy(self):
        # The sandbox token is a restricted token: access needs the account/group AND the
        # Codex capability (restricting) SIDs. Granting them admits the connection; authorization
        # then uses the OS-derived SID, so the forged operator principal in the payload is ignored.
        line, seen = self.run_case(sddl_allow(self.me, SYSTEM_SID, self.sandbox_group,
                                              *codex_capability_sids()), {self.me})
        self.assertIsNotNone(seen['ident'], line)
        self.assertEqual(seen['ident']['client_sid'], self.sandbox_user)
        self.assertNotEqual(seen['ident']['client_sid'], self.me)
        self.assertIn(self.me.encode(), seen['payload'])
        self.assertEqual(line, 'REPLY DENY')


if __name__ == '__main__':
    unittest.main()
