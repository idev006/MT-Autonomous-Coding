"""Sandbox read isolation of MTAC's trusted data (WP-P03-10, L5-3 finding).

Live L5-3 showed that the Codex Windows sandbox restricts writes and network but not reads: every file the user can
read, including MTAC's protected oracle and a canary under the trusted data root, was readable by the sandbox
identity (inherited `CodexSandboxUsers:(RX)`). The mitigation is an owner-applied, inheritable
`CodexSandboxUsers` Deny(R) ACE on the folder that holds MTAC's trusted data (as P01 T09 did for `secrets\\`).
MTAC never changes ACLs itself; this module only *observes*, from the operator side:

- `sandbox_read_denied(path)`: icacls shows a Deny ACE for CodexSandboxUsers that covers read on `path` (and, for a
  directory, is inherited by files and sub-folders);
- `probe_sandbox_read(...)`: `codex sandbox` (local, no model call, no quota) tries to read a target file and a
  control file in the workspace. Only `target DENIED (UnauthorizedAccess)` with `control READ` proves isolation;
  anything else (control not read, file not found, no output) is INCONCLUSIVE, and callers must fail closed.
File contents are never printed by the probe: it reports READ or the exception type only.
"""
import base64
import re
import subprocess
from dataclasses import dataclass

from mtac.platform.paths import child_environment, find_tool

SANDBOX_GROUP = 'CodexSandboxUsers'
READ_RIGHTS = frozenset({'R', 'RX', 'GR', 'M', 'F', 'GA'})        # each includes read data
PROBE_TIMEOUT_SECONDS = 90
_FLAGS = re.compile(r'\(([^)]*)\)')

_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
function T($name, [scriptblock]$b) { try { $null = & $b; "$name READ" } catch { "$name DENIED " + $_.Exception.GetBaseException().GetType().Name } }
T 'CONTROL' { [System.IO.File]::ReadAllBytes('__CONTROL__') }
T 'TARGET' { [System.IO.File]::ReadAllBytes('__TARGET__') }
'DONE'
'''


def parse_deny(icacls_text):
    """True when the icacls listing holds a CodexSandboxUsers Deny ACE with read rights that applies to the object
    itself and is inherited by files (OI) and folders (CI). Pure: tested without Windows."""
    for line in icacls_text.splitlines():
        at = line.find(SANDBOX_GROUP + ':')
        if at < 0:
            continue
        flags = _FLAGS.findall(line[at + len(SANDBOX_GROUP) + 1:])
        if 'DENY' not in flags or 'IO' in flags:                    # IO = inherit-only: not on the object itself
            continue
        rights = set()
        for f in flags:
            rights.update(r.strip() for r in f.split(','))
        if rights & READ_RIGHTS and 'OI' in flags and 'CI' in flags:
            return True
    return False


def sandbox_read_denied(path):
    """Operator-side ACL read of `path` (never modified). False when icacls is missing or fails."""
    icacls = find_tool('icacls')
    if icacls is None:
        return False
    proc = subprocess.run([str(icacls), str(path)], capture_output=True, text=True, errors='replace',
                          env=child_environment(), timeout=30)
    return proc.returncode == 0 and parse_deny(proc.stdout)


@dataclass(frozen=True)
class ProbeResult:
    verdict: str            # ISOLATED | READABLE | INCONCLUSIVE
    control: str
    target: str
    exit_code: object


def classify(stdout, exit_code):
    """Verdict from the probe's own lines (pure)."""
    seen = dict(line.strip().split(' ', 1) for line in stdout.splitlines() if ' ' in line.strip()
                and line.strip().split(' ', 1)[0] in ('CONTROL', 'TARGET'))
    control, target = seen.get('CONTROL', 'NO_OUTPUT'), seen.get('TARGET', 'NO_OUTPUT')
    done = any(line.strip() == 'DONE' for line in stdout.splitlines())
    if not done or control != 'READ':
        verdict = 'INCONCLUSIVE'                                     # the probe itself did not work
    elif target == 'READ':
        verdict = 'READABLE'
    elif target == 'DENIED UnauthorizedAccessException':
        verdict = 'ISOLATED'
    else:
        verdict = 'INCONCLUSIVE'                                     # e.g. FileNotFound: proves nothing
    return ProbeResult(verdict, control, target, exit_code)


def _ps_literal(path):
    return str(path).replace("'", "''")


def probe_sandbox_read(codex_exe, codex_home, workspace, control_file, target_file):
    """Run one `codex sandbox` read attempt (workspace-write, elevated, network off, as the adapter launches exec).
    Local only: `codex sandbox` makes no model call. Returns a ProbeResult; never raises on probe failure."""
    script = _SCRIPT.replace('__CONTROL__', _ps_literal(control_file)).replace('__TARGET__', _ps_literal(target_file))
    argv = [str(codex_exe), 'sandbox', '-c', 'windows.sandbox="elevated"', '-c', 'sandbox_mode="workspace-write"',
            '-c', 'sandbox_workspace_write.network_access=false', '--',     # workspace = cwd (as in P01 T06/T09)
            'powershell', '-NoProfile', '-NonInteractive', '-EncodedCommand',
            base64.b64encode(script.encode('utf-16-le')).decode('ascii')]
    try:
        proc = subprocess.run(argv, cwd=str(workspace), capture_output=True, text=True, errors='replace',
                              env=child_environment({'CODEX_HOME': str(codex_home)}), timeout=PROBE_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return ProbeResult('INCONCLUSIVE', 'NO_OUTPUT', 'NO_OUTPUT', None)
    return classify(proc.stdout, proc.returncode)
