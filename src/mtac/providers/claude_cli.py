"""Claude CLI detection (CR-001 WP-P05A-01, MAC-APP-021): find the installed CLI, read its version and judge it
against the pinned supported range. There is no adapter here yet (WP-P05A-04); nothing in this module starts a
session, signs in, installs, downloads or calls a model.

- Supported range: `SUPPORTED_CLI` holds major.minor pins, like the Codex adapter. The owner pinned `2.1` after the
  version probe on the target host (CR-001 open point 2, MAC-APP-025). Another major.minor is UNSUPPORTED until a new
  owner decision; an empty pin set means UNPINNED, which is not supported: a provider is never registered on a guess.
- Version text: the CLI prints e.g. `2.1.211 (Claude Code)` (Claude Code setup docs). Any other shape is UNREADABLE,
  never parsed by guess.
- Probe environment: the version probe runs with the allowlisted child environment plus the documented switches
  that turn off auto-update, telemetry, error reporting and other non-essential traffic.
- Credential variables: an API key or token in MTAC's environment would make the CLI bill the API instead of the
  owner's subscription (Claude Code authentication docs). Only the NAMES that are set are reported, never a value;
  the child environment allowlist never passes them on (paths.child_environment).
"""
import json
import re
import sys
from dataclasses import dataclass
from enum import Enum

PROVIDER_ID = 'claude-cli'
SUPPORTED_CLI = frozenset({'2.1'})      # owner pin after the probe (CR-001 open point 2, MAC-APP-025)
VERSION = re.compile(r'^(\d+)\.(\d+)\.(\d+) \(Claude Code\)$')
PROBE_ENV = {'DISABLE_AUTOUPDATER': '1', 'DISABLE_TELEMETRY': '1', 'DISABLE_ERROR_REPORTING': '1',
             'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1'}
CREDENTIAL_ENV = ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN')


class InstallStatus(Enum):
    MISSING = 'MISSING'                 # no native executable found
    UNREADABLE = 'UNREADABLE'           # the version probe gave no recognisable version
    UNPINNED = 'UNPINNED'               # readable, but the owner has not pinned any supported range yet
    UNSUPPORTED = 'UNSUPPORTED'         # readable, outside the pinned range
    SUPPORTED = 'SUPPORTED'


@dataclass(frozen=True)
class ClaudeInstall:
    status: InstallStatus
    version: str = None                 # 'major.minor.patch' when readable

    @property
    def supported(self):
        return self.status is InstallStatus.SUPPORTED


def parse_version(text):
    """'major.minor.patch' from the first line of `claude --version`, or None if the text has another shape."""
    first = (text or '').strip().splitlines()
    m = VERSION.match(first[0].strip()) if first else None
    return '%s.%s.%s' % m.group(1, 2, 3) if m else None


def assess(found, version_text, supported=None):
    """Judge one installation. `found` is whether a native executable exists; `version_text` is the probe output;
    `supported` defaults to the pinned SUPPORTED_CLI, read at call time."""
    supported = SUPPORTED_CLI if supported is None else supported
    if not found:
        return ClaudeInstall(InstallStatus.MISSING)
    version = parse_version(version_text)
    if version is None:
        return ClaudeInstall(InstallStatus.UNREADABLE)
    if not supported:
        return ClaudeInstall(InstallStatus.UNPINNED, version)
    major_minor = version.rsplit('.', 1)[0]
    return ClaudeInstall(InstallStatus.SUPPORTED if major_minor in supported else InstallStatus.UNSUPPORTED, version)


def credential_variables(environ):
    """Sorted names of credential variables that are set (non-empty) in `environ`. Values are never read out."""
    upper = {k.upper(): k for k in environ}
    return tuple(sorted(name for name in CREDENTIAL_ENV if name in upper and environ[upper[name]]))


# --- WP-P05A-02: authenticated state, read only through the CLI's own `claude auth status --json` -------------------
# The owner signs in; MTAC never runs `auth login`/`logout` and never opens the credential file (existence only).
# The status JSON also carries account details (directories, e-mail, organization id and name on 2.1.332); only
# the fields in AUTH_FIELDS are kept, so nothing else can reach a log or evidence file. A method is accepted only
# when it is in SUBSCRIPTION_METHODS: the owner's conditions (MAC-APP-025) forbid an API key, so an unknown method
# fails closed.
AUTH_STATUS_ARGS = ('auth', 'status', '--json')
AUTH_FIELDS = ('loggedIn', 'authMethod', 'apiProvider', 'subscriptionType')
SUBSCRIPTION_METHODS = frozenset({'claude.ai'})   # observed after the owner's sign-in (WP02_EVIDENCE.md, run 3)
CREDENTIAL_FILE = '.credentials.json'   # inside the config folder (CLAUDE_CONFIG_DIR, else ~/.claude)


class AuthState(Enum):
    SIGNED_IN = 'SIGNED_IN'             # signed in with a subscription method in SUBSCRIPTION_METHODS
    SIGNED_OUT = 'SIGNED_OUT'           # the CLI reports no sign-in
    OTHER_METHOD = 'OTHER_METHOD'       # signed in, but not with an accepted subscription method: refused
    UNKNOWN = 'UNKNOWN'                 # no readable status: never treated as signed in


@dataclass(frozen=True)
class ClaudeAuth:
    state: AuthState
    method: str = None                  # authMethod as reported (a method name, never a credential)
    provider: str = None                # apiProvider as reported
    plan: str = None                    # subscriptionType as reported (e.g. pro, max); display only

    @property
    def usable(self):
        return self.state is AuthState.SIGNED_IN


def _name(value):
    """A short identifier-like string, or None: anything else is not copied out of the status output."""
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,40}', value) else None


def parse_auth_status(stdout, methods=None):
    """ClaudeAuth from `claude auth status --json` output. Keeps only AUTH_FIELDS; `methods` defaults to
    SUBSCRIPTION_METHODS, read at call time. The exit code is not trusted on its own: the JSON decides."""
    methods = SUBSCRIPTION_METHODS if methods is None else methods
    try:
        data = json.loads(stdout or '')
    except ValueError:
        return ClaudeAuth(AuthState.UNKNOWN)
    if not isinstance(data, dict) or not isinstance(data.get('loggedIn'), bool):
        return ClaudeAuth(AuthState.UNKNOWN)
    method, provider = _name(data.get('authMethod')), _name(data.get('apiProvider'))
    plan = _name(data.get('subscriptionType'))
    if not data['loggedIn']:
        return ClaudeAuth(AuthState.SIGNED_OUT, method, provider)
    if method in methods and provider == 'firstParty':
        return ClaudeAuth(AuthState.SIGNED_IN, method, provider, plan)
    return ClaudeAuth(AuthState.OTHER_METHOD, method, provider, plan)


# --- WP-P05A-03: isolation on Windows and the launch policy ---------------------------------------------------------
# Official docs (sandboxing): "The sandbox doesn't run on native Windows", and even where it runs it covers only the
# shell tools; Read, Edit, Write, WebFetch and WebSearch follow permission rules only. So on native Windows a Claude
# session with tools would act with the owner's full access, below the ADR-007 bar. MTAC therefore runs the Claude CLI
# only in PROPOSAL mode: every built-in tool removed (`--tools ""`), no MCP, no slash commands or skills, settings
# from the MTAC-owned config folder only, started in an EMPTY folder (no project settings, hooks, .mcp.json or
# CLAUDE.md can load), the prompt as the one argument after `--` (as for Codex). The model can only return text;
# MTAC's core applies and checks any change.
# AGENT mode (tools) is a typed refusal until an OS-enforced boundary is proven (WSL2 sandbox, ADR-007 option B or E2).
# `--bare` is not used: it ignores the subscription sign-in and needs an API key, which MAC-APP-025 forbids.
class ClaudeMode(Enum):
    PROPOSAL = 'PROPOSAL'               # no tools: text or structured output only
    AGENT = 'AGENT'                     # tools (files, shell, web): refused on every platform for now


def check_mode(mode, platform=None):
    """Raise ContractError for a mode MTAC cannot isolate; PROPOSAL is the only mode allowed."""
    from mtac.ports.messages import ContractError
    platform = sys.platform if platform is None else platform
    if mode is ClaudeMode.PROPOSAL:
        return
    if platform == 'win32':
        raise ContractError('isolation_unavailable:claude_sandbox_not_on_native_windows', PROVIDER_ID)
    raise ContractError('isolation_unavailable:claude_agent_isolation_not_verified', PROVIDER_ID)


# WP-P05A-03 gap G-2: the live probe saw three built-in plugins (`cc-plugin-*@builtin`) load even with a fresh MTAC
# config folder; a plugin's hooks run outside any sandbox. MTAC's own settings, passed inline with `--settings`
# (command-line precedence, above user/project/local, this process only), turn off every hook, the built-in plugins
# seen, auto memory and messages from other local sessions. The probe checks the effect live (init lists no plugin).
BUILTIN_PLUGINS = ('cc-plugin-agents-md@builtin', 'cc-plugin-privacy@builtin', 'cc-plugin-plugin-authoring@builtin')
MTAC_SETTINGS = {'disableAllHooks': True, 'enabledPlugins': {p: False for p in BUILTIN_PLUGINS},
                 'autoMemoryEnabled': False, 'crossSessionInbound': 'refuse'}
MTAC_SETTINGS_JSON = json.dumps(MTAC_SETTINGS, sort_keys=True, separators=(',', ':'))
REQUIRED_SWITCHES = ('-p', '--verbose', '--strict-mcp-config', '--disable-slash-commands', '--no-session-persistence')
REQUIRED_VALUES = {'--output-format': 'stream-json', '--tools': '', '--setting-sources': 'user',
                   '--permission-mode': 'dontAsk', '--max-turns': '1', '--settings': MTAC_SETTINGS_JSON}
OPTIONAL_VALUES = ('--json-schema', '--system-prompt')              # values are MTAC's own, any text
MAX_PROMPT = 24000                      # characters; well inside the Windows 32767-character command line
# Documented switches (env-vars page; some read only in the fetch tool's summary, so the probe checks their effect).
LAUNCH_ENV = dict(PROBE_ENV, DISABLE_UPDATES='1', CLAUDE_CODE_USE_POWERSHELL_TOOL='0',
                  CLAUDE_CODE_DISABLE_AUTO_MEMORY='1', CLAUDE_CODE_DISABLE_CLAUDE_MDS='1',
                  CLAUDE_CODE_DISABLE_AGENT_VIEW='1', CLAUDE_CODE_DISABLE_BACKGROUND_TASKS='1',
                  CLAUDE_CODE_DISABLE_BUNDLED_SKILLS='1', CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL='1')


def launch_argv(exe, prompt, json_schema=None, system_prompt=None):
    """The PROPOSAL-mode command line; the prompt is the single argument after `--`, so it is never a flag."""
    argv = [str(exe)] + list(REQUIRED_SWITCHES)
    for flag, value in REQUIRED_VALUES.items():
        argv += [flag, value]
    if json_schema is not None:
        argv += ['--json-schema', json_schema]
    if system_prompt is not None:
        argv += ['--system-prompt', system_prompt]
    return argv + ['--', prompt]


def launch_environment(base_env, claude_home):
    """The child environment: the allowlisted base plus LAUNCH_ENV and the MTAC-owned CLAUDE_CONFIG_DIR."""
    env = dict(base_env)
    env.update(LAUNCH_ENV)
    env['CLAUDE_CONFIG_DIR'] = str(claude_home)
    return env


def check_launch(argv, env, cwd, claude_home, default_home, allowed_env, protected=()):
    """Fail-closed launch policy, checked before any spawn; raises ContractError('launch_policy:<first problem>').
    argv: an allowlist of switches and value flags (anything else is refused, never ignored).
    env: only `allowed_env` names plus LAUNCH_ENV and CLAUDE_CONFIG_DIR; no credential variable; CLAUDE_CONFIG_DIR is
    the MTAC home, never the default ~/.claude. cwd: an existing, EMPTY folder outside `protected` folders."""
    import os
    from pathlib import Path
    from mtac.ports.messages import ContractError
    problems, seen_switches, seen_values, prompt = [], set(), {}, None
    args = list(argv[1:])
    i = 0
    while i < len(args):
        a = args[i]
        if a == '--':
            rest = args[i + 1:]
            if len(rest) != 1:
                problems.append('prompt_not_single_argument')
            else:
                prompt = rest[0]
            break
        if a in REQUIRED_SWITCHES:
            if a in seen_switches:
                problems.append('duplicate_flag')
            seen_switches.add(a)
            i += 1
        elif a in REQUIRED_VALUES or a in OPTIONAL_VALUES:
            if a in seen_values:
                problems.append('duplicate_flag')
            if i + 1 >= len(args):
                problems.append('flag_without_value')
                break
            seen_values[a] = args[i + 1]
            i += 2
        elif a.startswith('-'):
            problems.append('flag_not_allowlisted')
            i += 1
        else:
            problems.append('positional_argument')          # only the one argument after `--` is a prompt
            i += 1
    if prompt is None and 'prompt_not_single_argument' not in problems:
        problems.append('prompt_missing')
    elif prompt is not None and (not 0 < len(prompt) <= MAX_PROMPT or chr(0) in prompt):
        problems.append('prompt_size')
    problems += ['missing_required_flag' for f in REQUIRED_SWITCHES if f not in seen_switches]
    for flag, value in REQUIRED_VALUES.items():
        if flag not in seen_values:
            problems.append('missing_required_flag')
        elif seen_values[flag] != value:
            problems.append('required_value_changed')
    upper = {k.upper(): v for k, v in env.items()}
    allowed = {n.upper() for n in allowed_env} | {n.upper() for n in LAUNCH_ENV} | {'CLAUDE_CONFIG_DIR'}
    if any(k not in allowed for k in upper):
        problems.append('environment_not_allowlisted')
    if any(upper.get(n) for n in CREDENTIAL_ENV):
        problems.append('credential_variable_set')
    if any(upper.get(k.upper()) != v for k, v in LAUNCH_ENV.items()):
        problems.append('launch_switch_missing')
    norm = lambda p: os.path.normcase(os.path.abspath(str(p)))            # noqa: E731
    home = upper.get('CLAUDE_CONFIG_DIR')
    if not home:
        problems.append('claude_home_unset')
    elif norm(home) == norm(default_home):
        problems.append('claude_home_is_default')
    elif norm(home) != norm(claude_home):
        problems.append('claude_home_not_mtac')
    where = Path(cwd) if cwd else None
    if where is None or not where.is_dir():
        problems.append('cwd_missing')
    else:
        if any(where.iterdir()):
            problems.append('cwd_not_empty')
        inside = lambda a, b: norm(a) == norm(b) or norm(a).startswith(norm(b).rstrip(r'\/') + os.sep)  # noqa: E731
        if any(inside(where, p) or inside(p, where) for p in list(protected) + [claude_home]):
            problems.append('cwd_overlaps_protected')
    if problems:
        raise ContractError('launch_policy:' + problems[0], 'argv')
