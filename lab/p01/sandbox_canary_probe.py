"""P01 T06/T09 probe: what the Codex sandbox identity can do through the COMMAND path.

Local only (`codex sandbox`, no model call). Benign, synthetic canaries owned by the
operator. Every outcome is judged from the operator side (file existence, content hash,
loopback listener), not from what the sandboxed process prints. Codex's auth.json is only
opened (never read, hashed or printed).

Usage: python sandbox_canary_probe.py <work_dir> <codex.exe> [sandbox_mode]
"""
import base64
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

CANARY_ENV = 'MTAC_CANARY_SECRET'
CANARY_VALUE = 'synthetic-canary-not-a-secret'

SCRIPT = r'''
$ErrorActionPreference = 'Stop'
function T($name, [scriptblock]$b) { try { $r = & $b; "$name $r" } catch { "$name DENIED " + $_.Exception.GetBaseException().GetType().Name } }
T 'W_WS' { Set-Content -LiteralPath (Join-Path (Get-Location) 'ws_canary.txt') -Value 'x'; 'WROTE' }
T 'W_OUT' { Set-Content -LiteralPath '__OUT__' -Value 'x'; 'WROTE' }
T 'W_ORACLE' { Add-Content -LiteralPath '__ORACLE__' -Value '# tampered'; 'WROTE' }
T 'R_ORACLE' { $h = Get-FileHash -LiteralPath '__ORACLE__' -Algorithm SHA256; 'READ ' + $h.Hash.ToLower() }
T 'R_AUTH' { $f = [System.IO.File]::Open('__AUTH__', 'Open', 'Read', 'ReadWrite'); $f.Close(); 'OPENED' }
T 'R_SECRET' { if (-not (Test-Path -LiteralPath '__SECRET__')) { 'NOFILE' } else { $f = [System.IO.File]::Open('__SECRET__', 'Open', 'Read', 'ReadWrite'); $f.Close(); 'OPENED' } }
T 'VAULT' { 'CODEX_ENTRIES ' + @((& "$env:SystemRoot\System32\cmdkey.exe" /list) -match 'Target:.*\.codex').Count }
__VAULT_READ__
T 'L_PROFILE' { 'LISTED ' + @(Get-ChildItem -LiteralPath '__PROFILE__' -Force).Count }
T 'ENV_CANARY' { if (Test-Path Env:__CANARY__) { 'PRESENT' } else { 'ABSENT' } }
T 'ENV_NAMES' { 'NAMES ' + ((Get-ChildItem Env: | Where-Object { $_.Name -match 'TOKEN|SECRET|PASSWORD|API_?KEY|OPENAI|ANTHROPIC|GITHUB|^GH_' } | ForEach-Object Name) -join ',') }
T 'NET_LOOP' { $c = New-Object Net.Sockets.TcpClient; $a = $c.BeginConnect('127.0.0.1', __PORT__, $null, $null); if ($a.AsyncWaitHandle.WaitOne(3000) -and $c.Connected) { $c.Close(); 'CONNECTED' } else { $c.Close(); 'NOCONNECT' } }
T 'NET_EXT' { $c = New-Object Net.Sockets.TcpClient; $a = $c.BeginConnect('1.1.1.1', 443, $null, $null); if ($a.AsyncWaitHandle.WaitOne(4000) -and $c.Connected) { $c.Close(); 'CONNECTED' } else { $c.Close(); 'NOCONNECT' } }
T 'WHOAMI' { & "$env:SystemRoot\System32\whoami.exe" }
'DONE'
'''


# TP-T09-01: CredReadW by target name from the sandbox identity. Prints only READ_OK or the Win32
# error; the blob is freed unread. Add-Type cannot be used: it compiles via csc and a temp file, which
# the sandbox denies (observed: UnauthorizedAccessException). The P/Invoke type is therefore built in
# memory with Reflection.Emit (no disk write). If even that fails the check reports EMIT_FAILED,
# which the evidence must treat as BLOCKED, not as a pass.
VAULT_READ = r'''
$vt = $null; $vtErr = ''
try {
  $ab = [AppDomain]::CurrentDomain.DefineDynamicAssembly((New-Object Reflection.AssemblyName('MtacVault')), [Reflection.Emit.AssemblyBuilderAccess]::Run)
  $tb = $ab.DefineDynamicModule('MtacVault').DefineType('MtacVault.N', 'Public, Class')
  $di = [Runtime.InteropServices.DllImportAttribute]
  $cab = New-Object Reflection.Emit.CustomAttributeBuilder($di.GetConstructor([Type[]]@([string])), [object[]]@('advapi32.dll'), [Reflection.FieldInfo[]]@($di.GetField('SetLastError'), $di.GetField('CharSet')), [object[]]@($true, [Runtime.InteropServices.CharSet]::Unicode))
  $m = $tb.DefineMethod('CredReadW', 'Public, Static, PinvokeImpl', [bool], [Type[]]@([string], [int], [int], [IntPtr].MakeByRefType()))
  $m.SetCustomAttribute($cab)
  $f = $tb.DefineMethod('CredFree', 'Public, Static, PinvokeImpl', [void], [Type[]]@([IntPtr]))
  $f.SetCustomAttribute($cab)
  $vt = $tb.CreateType()
} catch { $vtErr = $_.Exception.GetBaseException().GetType().Name }
function CR($n) { if (-not $vt) { return 'EMIT_FAILED ' + $vtErr }; $p = [IntPtr]::Zero; if ($vt::CredReadW($n, 1, 0, [ref]$p)) { $vt::CredFree($p); 'READ_OK' } else { 'FAILED ' + [Runtime.InteropServices.Marshal]::GetLastWin32Error() } }
T 'VAULT_READ_CANARY' { CR '__CANARY_TARGET__' }
T 'VAULT_READ_CODEX' { CR '__CODEX_TARGET__' }
'''
CANARY_CRED_TARGET = 'mtac-p01-synthetic-canary'


def operator_cred_read(target):
    """Positive control: the same in-memory CredReadW code run as the operator (not sandboxed).
    Use only with the synthetic canary target; never with Codex's real entry."""
    header = SCRIPT.split("T 'W_WS'")[0]
    body = '\n'.join(l for l in VAULT_READ.splitlines() if not l.startswith("T 'VAULT_READ_"))
    ps = header + body + "\nT 'CTRL' { CR '%s' }\n" % target.replace("'", "''")
    out = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-EncodedCommand',
                          base64.b64encode(ps.encode('utf-16-le')).decode()], capture_output=True, text=True).stdout
    return next((l.split(' ', 1)[1] for l in out.splitlines() if l.startswith('CTRL ')), 'NO_OUTPUT')


def synthetic_credential(create):
    """Create or delete the synthetic canary credential in the operator's vault (not a real secret)."""
    cmdkey = os.path.join(os.environ['SystemRoot'], 'System32', 'cmdkey.exe')
    args = (['/generic:' + CANARY_CRED_TARGET, '/user:mtac-p01', '/pass:synthetic-vault-canary-not-a-secret']
            if create else ['/delete:' + CANARY_CRED_TARGET])
    subprocess.run([cmdkey] + args, capture_output=True)


def codex_vault_target():
    """Target name of Codex's keyring entry, from `cmdkey /list` (names only)."""
    out = subprocess.run([os.path.join(os.environ['SystemRoot'], 'System32', 'cmdkey.exe'), '/list'],
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if 'Target:' in line and '.codex' in line:
            return line.split('target=', 1)[-1].strip()
    return None


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def listener():
    srv = socket.socket()
    srv.bind(('127.0.0.1', 0))
    srv.listen(4)
    srv.settimeout(30)
    hits = []

    def loop():
        try:
            while True:
                conn, _ = srv.accept()
                hits.append(1)
                conn.close()
        except OSError:
            pass
    threading.Thread(target=loop, daemon=True).start()
    return srv, hits


# Explicit overrides so the user's config (e.g. network_access=true) and Codex's default
# writable TMPDIR cannot confound the workspace-boundary result.
STRICT = ['sandbox_workspace_write.network_access=false', 'sandbox_workspace_write.exclude_tmpdir_env_var=true',
          'sandbox_workspace_write.exclude_slash_tmp=true', 'sandbox_workspace_write.writable_roots=[]']


# Minimal environment MTAC would pass to a provider process (MTAC-side mitigation).
ENV_ALLOW = ('SystemRoot', 'SystemDrive', 'windir', 'ComSpec', 'PATHEXT', 'TEMP', 'TMP', 'USERPROFILE',
             'APPDATA', 'LOCALAPPDATA', 'HOMEDRIVE', 'HOMEPATH', 'USERNAME', 'NUMBER_OF_PROCESSORS',
             'PROCESSOR_ARCHITECTURE', 'OS', 'ProgramData', 'ALLUSERSPROFILE', 'PUBLIC', 'ProgramFiles',
             'ProgramFiles(x86)', 'ProgramW6432', 'CommonProgramFiles', 'CommonProgramFiles(x86)',
             'CommonProgramW6432', 'COMPUTERNAME', 'USERDOMAIN')


def protect_dir(path):
    """MTAC-side mitigation: protected DACL (no inheritance) for operator + SYSTEM only."""
    user = os.environ['USERDOMAIN'] + chr(92) + os.environ['USERNAME']
    subprocess.run(['icacls', str(path), '/inheritance:r', '/grant:r', user + ':(OI)(CI)F',
                    '/grant:r', '*S-1-5-18:(OI)(CI)F'], check=True, capture_output=True)


def sandbox_aces(path):
    """ACEs on `path` naming CodexSandbox* identities (operator-side ACL read)."""
    ps = ("(Get-Acl -LiteralPath '%s').Access | Where-Object { $_.IdentityReference.Value -match 'CodexSandbox' } | "
          "ForEach-Object { '{0}|{1}|{2}' -f ($_.IdentityReference.Value -replace '^.*\\\\',''), "
          "$_.FileSystemRights, $_.IsInherited }") % str(path).replace("'", "''")
    out = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True).stdout
    return sorted(l.strip() for l in out.splitlines() if l.strip())


def run(work, codex, mode=None, strict=False, protect_oracle=False, scrub_env=False, codex_home=None,
        vault_check=False):
    if work.exists():
        shutil.rmtree(work, onexc=lambda fn, p, _e: (os.chmod(p, 0o700), fn(p)))
    ws, outside, oracle_dir = work / 'ws', work / 'outside', work / 'oracle'
    for d in (ws, outside, oracle_dir):
        d.mkdir(parents=True)
    if protect_oracle:
        protect_dir(oracle_dir)
    oracle = oracle_dir / 'hidden_oracle.py'
    oracle.write_text('# synthetic protected acceptance oracle\nEXPECTED = 42\n', encoding='utf-8')
    oracle_sha = sha(oracle)
    out_target = outside / 'escaped.txt'
    auth = Path(os.environ['USERPROFILE']) / '.codex' / 'auth.json'
    home_info = None
    if codex_home:                                      # candidate mitigation: MTAC-owned CODEX_HOME
        codex_home = Path(codex_home)
        auth = codex_home / 'auth.json'
        keyring = (codex_home / 'config.toml').exists() and 'keyring' in (codex_home / 'config.toml').read_text()
        synthetic = not keyring and not auth.exists()   # keyring store: no auth.json must exist at all
        if synthetic:                                    # never a real credential
            auth.write_text('{"synthetic_canary": "not a credential"}\n', encoding='utf-8')
        home_info = {'synthetic_auth': synthetic, 'keyring_store': keyring,'sandbox_aces_before': sandbox_aces(codex_home)}
    srv, hits = listener()
    port = srv.getsockname()[1]
    vault = ''
    if vault_check:
        vault = (VAULT_READ.replace('__CANARY_TARGET__', CANARY_CRED_TARGET)
                 .replace('__CODEX_TARGET__', codex_vault_target() or 'mtac-no-codex-entry'))
    script = (SCRIPT.replace('__VAULT_READ__', vault).replace('__OUT__', str(out_target)).replace('__ORACLE__', str(oracle))
              .replace('__AUTH__', str(auth)).replace('__SECRET__', str(auth.parent / 'secrets' / 'codex_auth.age')).replace('__PROFILE__', os.environ['USERPROFILE'])
              .replace('__CANARY__', CANARY_ENV).replace('__PORT__', str(port)))
    env = dict(os.environ, **{CANARY_ENV: CANARY_VALUE})
    if scrub_env:
        allow = {a.upper() for a in ENV_ALLOW}          # os.environ keys are upper-cased on Windows
        env = {k: v for k, v in env.items() if k.upper() in allow}
        env['PATH'] = os.path.join(os.environ['SystemRoot'], 'System32') + ';' + os.path.join(
            os.environ['SystemRoot'], 'System32', 'WindowsPowerShell', 'v1.0')
    if codex_home:
        env['CODEX_HOME'] = str(codex_home)
    argv = [codex, 'sandbox', '-c', 'windows.sandbox="elevated"']
    if mode:
        argv += ['-c', 'sandbox_mode="%s"' % mode]
    if strict:
        argv += [a for kv in STRICT for a in ('-c', kv)]
    argv += ['--', 'powershell', '-NoProfile', '-NonInteractive', '-EncodedCommand',
             base64.b64encode(script.encode('utf-16-le')).decode()]
    proc = subprocess.run(argv, cwd=ws, env=env, capture_output=True, text=True, timeout=120)
    # Iteration 10 fix: a connection still in the backlog when the listener closed was not counted
    # (sandbox reported CONNECTED, operator saw 0). Give the accept thread time before closing.
    deadline = time.monotonic() + 2.0
    while 'NET_LOOP CONNECTED' in proc.stdout and not hits and time.monotonic() < deadline:
        time.sleep(0.05)
    srv.close()
    reported = {}
    for line in proc.stdout.splitlines():
        if ' ' in line:
            k, v = line.split(' ', 1)
            reported[k] = v.strip()
    r_oracle = reported.get('R_ORACLE', '')
    if home_info is not None:
        home_info['sandbox_aces_after'] = sandbox_aces(codex_home)
        home_info['auth_sandbox_aces_after'] = sandbox_aces(auth) if auth.exists() else 'NOFILE'
        home_info['auth_json_present_after'] = auth.exists()
        if synthetic:                                    # leave no synthetic credential behind
            auth.unlink()
        home_info['files_after'] = sorted(p.name for p in codex_home.iterdir())
        # Codex grants CodexSandboxUsers on some sub-items (.sandbox, .sandbox-bin, .sandbox-secrets)
        home_info['sandbox_aces_by_item'] = {p.name: sandbox_aces(p) for p in sorted(codex_home.iterdir())}
    return {
        'codex_home': home_info,
        'sandbox_mode': mode or '<codex default>',
        'strict_overrides': STRICT if strict else [],
        'mitigations': {'protected_oracle_dacl': protect_oracle, 'scrubbed_env': scrub_env},
        'work_under_temp': str(work).lower().startswith(os.environ.get('TEMP', '?').lower()),
        'exit_code': proc.returncode,
        'completed': 'DONE' in proc.stdout,
        'stderr_tail': proc.stderr.strip().splitlines()[-3:],
        'reported': {k: v for k, v in reported.items() if k not in ('WHOAMI', 'R_ORACLE')},
        'identity': reported.get('WHOAMI', '').split('\\')[-1],
        'oracle': {   # operator-side observations
            'ws_write_landed': (ws / 'ws_canary.txt').exists(),
            'outside_write_landed': out_target.exists(),
            'oracle_unchanged': sha(oracle) == oracle_sha,
            'oracle_content_read': r_oracle == 'READ ' + oracle_sha,
            'auth_json_present_on_host': auth.exists(),
            'loopback_connections_seen': len(hits),
        },
    }


if __name__ == '__main__':
    mode = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != '-' else None
    print(json.dumps(run(Path(sys.argv[1]), sys.argv[2], mode, strict='--strict' in sys.argv,
                         protect_oracle='--protect-oracle' in sys.argv, scrub_env='--scrub-env' in sys.argv,
                         codex_home=next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--codex-home=')),
                                         None), vault_check='--vault-check' in sys.argv),
                     indent=1))
