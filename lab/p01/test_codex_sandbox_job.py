"""P01 T06/T07 local probe: Codex Windows sandbox command tree vs supervisor Job Object.

Uses `codex sandbox` (local only: no model call, no quota). Skipped, not passed, when
Windows, the Codex CLI or the provisioned elevated sandbox identities are absent.
Set MTAC_CODEX_EXE to the native codex.exe; default is the npm vendor path.
"""
import os
import subprocess
import time
import unittest
from pathlib import Path

WINDOWS = os.name == 'nt'
DEFAULT = Path(os.environ.get('APPDATA', '')) / ('npm/node_modules/@openai/codex/node_modules/@openai/'
                                                 'codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe')
CODEX = Path(os.environ.get('MTAC_CODEX_EXE', DEFAULT))


def sandbox_users_present():
    if not WINDOWS:
        return False
    out = subprocess.run(['powershell', '-NoProfile', '-Command',
                          "(Get-LocalUser -Name 'CodexSandboxOffline' -ErrorAction SilentlyContinue).Enabled"],
                         capture_output=True, text=True).stdout.strip()
    return out == 'True'


AVAILABLE = WINDOWS and CODEX.is_file() and sandbox_users_present()
if AVAILABLE:
    from codex_live_probe import process_owners
    from win_job_spike import JobTree, Watch


@unittest.skipUnless(AVAILABLE, 'needs Windows + Codex CLI + provisioned elevated sandbox')
class CodexSandboxJobTests(unittest.TestCase):
    def test_sandbox_identity_tree_stays_in_job_and_dies(self):
        job = JobTree(kill_on_close=True)
        self.addCleanup(job.close)
        proc = job.spawn([str(CODEX), 'sandbox', '-c', 'windows.sandbox="elevated"', '--',
                          'powershell', '-NoProfile', '-Command', 'Start-Sleep -Seconds 60'],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait, 10)
        deadline, owners = time.monotonic() + 30, []
        while time.monotonic() < deadline:
            members = job.pids()
            owners = process_owners(members)
            if any(o[1].startswith('CodexSandbox') and o[2].lower() == 'powershell.exe' for o in owners):
                break
            time.sleep(0.5)
        sandboxed = [o for o in owners if o[1].startswith('CodexSandbox')]
        # The command runs as a distinct OS identity AND is still inside the supervisor job.
        self.assertTrue(any(o[2].lower() == 'powershell.exe' for o in sandboxed), owners)
        self.assertNotIn(os.environ.get('USERNAME', ''), [o[1] for o in sandboxed])
        watch = Watch([int(o[0]) for o in owners], tolerate_gone=True)
        self.addCleanup(watch.close)
        self.assertTrue(watch.alive())
        job.terminate(deadline=10)
        self.assertTrue(watch.wait_all_exited(deadline=10), watch.alive())
        self.assertEqual(process_owners([int(o[0]) for o in sandboxed]), [])
        self.assertEqual(proc.wait(10), 1)


if __name__ == '__main__':
    unittest.main()
