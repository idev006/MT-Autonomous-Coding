"""P01 TP-T06-05 / TP-T09-06: fail-closed policy for `codex exec` argv and environment.

Flag names come from `codex exec --help` of codex-cli 0.147.0 (recorded in the evidence).
- forbidden flags: approval/sandbox bypasses, automatic approval, alternative providers, extra
  writable dirs, profile layering, feature enabling;
- `-c` overrides use an ALLOWLIST of keys and values (anything else is rejected);
- required: exec --json --ephemeral --ignore-user-config --ignore-rules, elevated Windows sandbox,
  -s read-only|workspace-write, -C <dir>, credential store pinned to keyring;
- environment: CODEX_HOME must be the MTAC home and never the default ~/.codex (T09 known gap).
Disposable feasibility code.
"""
import os
from pathlib import Path

FORBIDDEN_FLAGS = {'--dangerously-bypass-approvals-and-sandbox', '--dangerously-bypass-hook-trust',
                   '--approve-for-me', '--oss', '--local-provider', '--add-dir', '-p', '--profile',
                   '--enable'}
REQUIRED_FLAGS = ('--json', '--ephemeral', '--ignore-user-config', '--ignore-rules')
ALLOWED_SANDBOX = {'read-only', 'workspace-write'}
ALLOWED_CONFIG = {
    'windows.sandbox': {'"elevated"'},
    'model_reasoning_effort': {'"low"', '"medium"', '"high"'},
    'sandbox_workspace_write.network_access': {'false'},
    'sandbox_workspace_write.exclude_tmpdir_env_var': {'true'},
    'sandbox_workspace_write.exclude_slash_tmp': {'true'},
    'sandbox_workspace_write.writable_roots': {'[]'},
    'cli_auth_credentials_store': {'"keyring"'},
    'shell_environment_policy.inherit': {'"core"'},
}
# MTAC-side env allowlist for the codex process itself (layer 1; layer 2 is inherit="core").
CODEX_ENV_ALLOW = ('SystemRoot', 'SystemDrive', 'windir', 'ComSpec', 'PATHEXT', 'PATH', 'TEMP', 'TMP',
                   'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'HOMEDRIVE', 'HOMEPATH', 'USERNAME', 'USERDOMAIN',
                   'COMPUTERNAME', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE', 'OS', 'ProgramData',
                   'ALLUSERSPROFILE', 'PUBLIC', 'ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432',
                   'CommonProgramFiles', 'CommonProgramFiles(x86)', 'CommonProgramW6432', 'CODEX_HOME')


def codex_env(source):
    """Allowlisted environment for launching codex (case-insensitive on Windows)."""
    allow = {a.upper() for a in CODEX_ENV_ALLOW}
    return {k: v for k, v in source.items() if k.upper() in allow}
REQUIRED_CONFIG = {'windows.sandbox': '"elevated"', 'cli_auth_credentials_store': '"keyring"',
                   # Iteration 12 (L2): exec passed the caller env, incl. *_SECRET names, to sandboxed commands
                   'shell_environment_policy.inherit': '"core"'}
GAP_MEASUREMENT_WAIVABLE = {'shell_environment_policy.inherit'}


class PolicyViolation(Exception):
    def __init__(self, problems):
        super().__init__('; '.join(problems))
        self.problems = problems


def default_codex_home():
    return Path(os.environ.get('USERPROFILE', str(Path.home()))) / '.codex'


def mtac_codex_home():
    return Path(os.environ.get('USERPROFILE', str(Path.home()))) / '.mtac' / 'codex-home'


def _norm(p):
    return os.path.normcase(os.path.abspath(str(p)))


def check_exec(argv, env, gap_measurement=False):
    """Raise PolicyViolation listing every problem; return None if the launch is allowed.
    gap_measurement=True waives only GAP_MEASUREMENT_WAIVABLE rules, for probes that deliberately
    measure Codex's unmitigated default (recorded in the evidence); every other rule still applies."""
    problems, args = [], list(argv[1:])
    if not args or args[0] != 'exec':
        problems.append('first argument must be exec')
    flags = set()
    config, sandbox, cwd = {}, None, None
    i = 1
    while i < len(args):
        a = args[i]
        name = a.split('=', 1)[0]
        if name in FORBIDDEN_FLAGS:
            problems.append('forbidden flag ' + name)
        if a in ('-c', '--config'):
            kv = args[i + 1] if i + 1 < len(args) else ''
            key, _, val = kv.partition('=')
            config.setdefault(key, []).append(val)
            if key not in ALLOWED_CONFIG:
                problems.append('config key not allowlisted: ' + key)
            elif val not in ALLOWED_CONFIG[key]:
                problems.append('config value not allowed: %s=%s' % (key, val))
            i += 2
            continue
        if a in ('-s', '--sandbox') or a.startswith('--sandbox='):
            sandbox = a.split('=', 1)[1] if '=' in a else (args[i + 1] if i + 1 < len(args) else None)
            i += 1 if '=' in a else 2
            continue
        if a in ('-C', '--cd'):
            cwd = args[i + 1] if i + 1 < len(args) else None
            i += 2
            continue
        if a.startswith('-'):
            flags.add(name)
        i += 1
    for f in REQUIRED_FLAGS:
        if f not in flags:
            problems.append('missing required flag ' + f)
    if sandbox not in ALLOWED_SANDBOX:
        problems.append('sandbox mode not allowed: %s' % sandbox)
    if not cwd:
        problems.append('missing -C workspace')
    for key, val in REQUIRED_CONFIG.items():
        if gap_measurement and key in GAP_MEASUREMENT_WAIVABLE and key not in config:
            continue
        if config.get(key) != [val]:
            problems.append('required config %s=%s missing or repeated' % (key, val))
    home = env.get('CODEX_HOME')
    if not home:
        problems.append('CODEX_HOME not set (default ~/.codex exposes credentials to the sandbox)')
    elif _norm(home) == _norm(default_codex_home()):
        problems.append('CODEX_HOME is the default ~/.codex')
    elif _norm(home) != _norm(mtac_codex_home()):
        problems.append('CODEX_HOME is not the MTAC home')
    if problems:
        raise PolicyViolation(problems)
