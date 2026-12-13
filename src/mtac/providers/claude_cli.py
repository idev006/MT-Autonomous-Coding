"""Claude CLI provider (CR-001, MAC-APP-021): detection and version pin (WP-P05A-01), sanitized sign-in state
(WP-P05A-02), the PROPOSAL-mode launch policy (WP-P05A-03) and the ProviderPort adapter behind the gateway
(WP-P05A-04, at the end of this module). Nothing here signs in, installs or downloads; only the adapter's `start`
launches the CLI, and only through the runner the composition root gives it.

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
import hashlib
import json
import re
import sys
import threading
import uuid
from dataclasses import dataclass, field
from enum import Enum

from mtac.platform.paths import CHILD_ENV_ALLOW, child_environment, default_claude_home
from mtac.ports.engine import HealthStatus
from mtac.ports.messages import DETAIL_SUBJECT, ContractError, ErrorClass, ErrorInfo
from mtac.ports.provider import (Capability, ProviderDescriptor, ProviderEvent, ProviderEventType, ProviderResult,
                                 ProviderStatus, Support, UsageStatus)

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
OPTIONAL_VALUES = ()       # --json-schema/--system-prompt removed (G05A review): unverified with every tool removed
MAX_PROMPT = 24000                      # characters; well inside the Windows 32767-character command line
# Documented switches (env-vars page; some read only in the fetch tool's summary, so the probe checks their effect).
LAUNCH_ENV = dict(PROBE_ENV, DISABLE_UPDATES='1', CLAUDE_CODE_USE_POWERSHELL_TOOL='0',
                  CLAUDE_CODE_DISABLE_AUTO_MEMORY='1', CLAUDE_CODE_DISABLE_CLAUDE_MDS='1',
                  CLAUDE_CODE_DISABLE_AGENT_VIEW='1', CLAUDE_CODE_DISABLE_BACKGROUND_TASKS='1',
                  CLAUDE_CODE_DISABLE_BUNDLED_SKILLS='1', CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL='1')


def launch_argv(exe, prompt):
    """The PROPOSAL-mode command line; the prompt is the single argument after `--`, so it is never a flag."""
    argv = [str(exe)] + list(REQUIRED_SWITCHES)
    for flag, value in REQUIRED_VALUES.items():
        argv += [flag, value]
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


# --- WP-P05A-04: the PROPOSAL-mode adapter behind the gateway (ProviderPort) ----------------------------------------
# Stream shapes: the top-level types and fields in the official docs (headless, Agent SDK TypeScript reference, read
# 2026-12-09) and the events seen live in WP-03 (system/init, assistant, rate_limit_event, result/success). Only
# what is mapped below is interpreted; anything else is UNMAPPED (type, subtype, key names, SHA-256 of the raw line),
# never dropped or guessed. `rate_limit_event` stays UNMAPPED: its fields were not documented in what was read.
# Run-time isolation check: the init event must list no tools, MCP servers, plugins, skills or slash commands, no API
# key and permission mode dontAsk, and report the pinned version; a tool_use or tool_result block, or anything left
# in the start folder, is an isolation breach: the tree is terminated and the run FAILS (FATAL), never accepted.
# Auth failure and quota are matched on the documented assistant `error` values, `api_error_status` and the documented
# message texts (errors page); the texts are NOT live-verified. `total_cost_usd` is never read as spend: the owner's
# subscription is used and paid spend is refused (MAC-APP-025, AI-06).
AUTH_MODE = 'claude.ai-subscription'
CAPABILITIES = {
    Capability.TEXT_GENERATION: Support.SUPPORTED,      # WP-03 live run A: a text reply
    Capability.CANCELLATION: Support.SUPPORTED,         # WP-03 live run B: tree terminated, 0 left
    Capability.USAGE: Support.SUPPORTED,                # WP-03 live: numeric usage on the result event
    Capability.CODING_AGENT: Support.UNSUPPORTED,       # PROPOSAL mode only (WP-03): no tools on this host
    Capability.TOOL_CALLING: Support.UNSUPPORTED,
    Capability.SANDBOX: Support.UNSUPPORTED,            # the Claude sandbox does not run on native Windows
    Capability.SESSION: Support.UNSUPPORTED,            # --no-session-persistence
    Capability.RESUME: Support.UNSUPPORTED,
    Capability.EMBEDDING: Support.UNSUPPORTED,
}       # STRUCTURED_OUTPUT, VISION: UNKNOWN. --json-schema works through a `StructuredOutput` tool (docs), which
#         PROPOSAL mode removes; not verified live, so a request with an output schema is refused.
KNOWN_TYPES = frozenset({'system', 'assistant', 'user', 'result'})
INIT_EMPTY = ('tools', 'mcp_servers', 'plugins', 'skills', 'slash_commands')
INIT_NAMES = ('model', 'permissionMode', 'apiKeySource', 'claude_code_version')
USAGE_REQUIRED = ('input_tokens', 'output_tokens')
USAGE_OPTIONAL = ('cache_creation_input_tokens', 'cache_read_input_tokens')
AUTH_ERRORS = frozenset({'authentication_failed', 'oauth_org_not_allowed', 'account_on_hold',
                         'cloud_credential_error'})
QUOTA_ERRORS = frozenset({'rate_limit', 'billing_error'})
# Safeguard refusals (live, WP04-AI07-R2): on a refusal the CLI itself retries and may switch to a fallback model.
# `model_refusal_no_fallback` marks the turn as refused (provider.refused, POLICY_DENIED; owner decision: a refusal is
# an accepted non-leaking outcome for AI-07). `model_refusal_fallback` marks that another model may have answered:
# such a turn is never accepted as COMPLETED (provider.model_fallback), because MTAC pins no other model.
REFUSAL_MARKS = {'model_refusal_no_fallback': 'refused', 'model_refusal_fallback': 'fallback'}
AUTH_TEXT = re.compile(r'not logged in|please run /login|login expired|authentication required|invalid api key|'
                       r'\b401\b.*unauthori[sz]ed|authentication_error', re.IGNORECASE)
QUOTA_TEXT = re.compile(r"hit your (?:session |weekly |opus |sonnet |usage )?limit|usage limit reached|"
                        r'rate_limit_error', re.IGNORECASE)
MAX_TEXT = 4000
PENDING = 'pending'


def _short(text):
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + '...[truncated]'


def _classify(text):
    marks = {}
    if AUTH_TEXT.search(text or ''):
        marks['auth'] = True
    if QUOTA_TEXT.search(text or ''):
        marks['quota'] = True
    return marks


def _unmapped(ev, raw_sha):
    sub = ev.get('subtype')
    return ProviderEventType.UNMAPPED, {'type': str(ev.get('type'))[:100],
                                        'subtype': sub[:100] if isinstance(sub, str) else None,
                                        'keys': sorted(str(k)[:50] for k in ev)[:50], 'raw_sha256': raw_sha}, {}


def map_line(line):
    """One stream-json line -> (ProviderEventType, payload, marks). marks: invalid, terminal (completed|failed),
    usage, auth, quota, breach (a reason code), init (the allowlisted init fields, for the version check)."""
    raw_sha = hashlib.sha256(line.encode('utf-8', 'replace')).hexdigest()
    try:
        ev = json.loads(line)
        if not isinstance(ev, dict):
            raise ValueError
    except ValueError:
        return ProviderEventType.UNMAPPED, {'invalid_json': True, 'raw_sha256': raw_sha}, {'invalid': True}
    typ, sub = ev.get('type'), ev.get('subtype')
    if typ == 'system' and sub in REFUSAL_MARKS:                       # seen live in WP04-AI07-R2
        etype, payload, _ = _unmapped(ev, raw_sha)
        return etype, payload, {REFUSAL_MARKS[sub]: True}
    if typ not in KNOWN_TYPES or (typ == 'system' and sub != 'init'):
        return _unmapped(ev, raw_sha)
    if typ == 'system':
        return _map_init(ev)
    content = ev.get('message', {}).get('content') if isinstance(ev.get('message'), dict) else None
    blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
    kinds = [str(b.get('type'))[:40] for b in blocks][:20]                  # display only; checks use every block
    toolish = [b for b in blocks if 'tool' in str(b.get('type')).lower()]  # tool_use, server/mcp_tool_use, ...
    if typ == 'user':
        etype, payload, marks = _unmapped(ev, raw_sha)
        if toolish:                                                         # tool_result and any tool-like block
            marks['breach'] = 'tool_result'
        return etype, payload, marks
    if typ == 'assistant':
        tools = toolish
        if tools:
            return ProviderEventType.TOOL_CALL, {'names': [_name(b.get('name')) for b in tools][:20],
                                                 'blocks': kinds}, {'breach': 'tool_use'}
        text = ''.join(str(b.get('text', '')) for b in blocks if b.get('type') == 'text')
        error = ev.get('error')
        if isinstance(error, str):
            marks = {'auth': True} if error in AUTH_ERRORS else {'quota': True} if error in QUOTA_ERRORS else {}
            marks.update({k: v for k, v in _classify(text).items() if k not in marks})
            return ProviderEventType.ERROR, {'error': _name(error), 'text': _short(text)}, marks
        if any(b.get('type') == 'fallback' for b in blocks):                # the CLI's own refusal retry (live R2/R3)
            return ProviderEventType.MESSAGE, {'text': _short(text), 'blocks': kinds, 'model': 'fallback_notice'}, \
                {'fallback': True}
        model = ev['message'].get('model') if isinstance(ev.get('message'), dict) else None
        if not isinstance(model, str) or not model or model == '<synthetic>':
            return ProviderEventType.MESSAGE, {'text': _short(text), 'blocks': kinds, 'model': 'absent'}, {}
        return ProviderEventType.MESSAGE, {'text': _short(text), 'blocks': kinds, 'model': 'reported'}, \
            {'model': model}
    return _map_result(ev)


def _map_init(ev):
    payload, marks = {'subtype': 'init'}, {}
    for k in INIT_NAMES:
        payload[k] = _name(ev.get(k))
    for k in INIT_EMPTY:
        v = ev.get(k)
        payload[k] = len(v) if isinstance(v, list) else None
        if v != []:
            marks.setdefault('breach', 'init_' + k)
    if 'breach' not in marks and payload['apiKeySource'] != 'none':
        marks['breach'] = 'init_api_key_source'
    if 'breach' not in marks and payload['permissionMode'] != 'dontAsk':
        marks['breach'] = 'init_permission_mode'
    marks['init'] = payload
    return ProviderEventType.STARTED, payload, marks


def _map_result(ev):
    usage = ev.get('usage') if isinstance(ev.get('usage'), dict) else {}
    ok = lambda v: type(v) is int and v >= 0                                             # noqa: E731
    verified = all(ok(usage.get(f)) for f in USAGE_REQUIRED)
    counted = {f: usage[f] for f in USAGE_REQUIRED + USAGE_OPTIONAL if ok(usage.get(f))} if verified else None
    sub = _name(ev.get('subtype'))
    if sub == 'success' and ev.get('is_error') is False:
        text = ev.get('result') if isinstance(ev.get('result'), str) else ''
        return ProviderEventType.COMPLETED, {'usage_verified': verified, 'text': _short(text),
                                             'num_turns': ev.get('num_turns') if ok(ev.get('num_turns')) else None},\
            {'terminal': 'completed', 'usage': counted}
    texts = [ev.get('result')] if isinstance(ev.get('result'), str) else []
    texts += [e for e in ev.get('errors', []) if isinstance(e, str)] if isinstance(ev.get('errors'), list) else []
    marks = _classify(' '.join(texts))
    status = ev.get('api_error_status')
    if status == 401:
        marks['auth'] = True
    elif status == 429:
        marks['quota'] = True
    marks.update({'terminal': 'failed', 'usage': counted})
    return ProviderEventType.FAILED, {'subtype': sub, 'message': _short(' | '.join(texts))}, marks


@dataclass
class _Session:
    handle: object
    cwd: object
    events: list = field(default_factory=list)
    status: ProviderStatus = None
    error: ErrorInfo = None
    usage: dict = None
    invalid: bool = False
    terminal: str = None
    exit_code: int = None
    stderr_lines: int = 0             # counted, never stored
    init_model: str = None
    init_seen: bool = False
    refused: bool = False
    fallback: bool = False
    lock: object = field(default_factory=threading.Lock)
    done: object = field(default_factory=threading.Event)


def _err(code, cls, msg, reason=None):
    return ErrorInfo(code, cls, msg, ((PROVIDER_ID, reason),) if reason else ())


class ClaudeCliProvider:
    """ProviderPort over `claude -p --output-format stream-json`, PROPOSAL mode only. `runner` is a
    ProcessRunnerPort; `paths` is the PathManager; `exe` is the native claude.exe path."""

    def __init__(self, runner, paths, version_text, exe, default_home=None, poll_s=0.05, linger_s=10.0):
        if not isinstance(exe, str) or not exe:
            raise ContractError('invalid_executable', 'claude_exe')
        install = assess(True, version_text)
        if not install.supported:
            raise ContractError('provider_version_unsupported', PROVIDER_ID)
        self._runner, self._paths, self._exe, self._poll, self._linger = runner, paths, exe, poll_s, linger_s
        self._version, self._default_home = install.version, default_home
        self._sessions, self._lock = {}, threading.Lock()

    def describe(self):
        return ProviderDescriptor(PROVIDER_ID, self._version, AUTH_MODE, (), CAPABILITIES)

    def health_check(self):
        """READY only when the MTAC Claude home holds a sign-in (existence check; the file is never opened)."""
        try:
            signed = (self._paths.claude_home() / CREDENTIAL_FILE).is_file()
        except (ValueError, OSError):
            return HealthStatus.UNAVAILABLE
        return HealthStatus.READY if signed else HealthStatus.UNAVAILABLE

    def protected(self):
        r = self._paths.roots
        return [p for p in (r.trusted_root, r.workspace_root, r.codex_home, r.config_dir, r.data_dir, r.cache_dir,
                            r.logs_dir, r.temp_dir) if p is not None]

    def start(self, request, workspace=None):
        """`workspace` is not used: in PROPOSAL mode the CLI never sees a workspace; the core puts what the model
        needs into the task text and applies any change itself."""
        if request.budget.paid_spend_allowed:
            raise ContractError('paid_spend_not_supported', 'budget')          # subscription only (MAC-APP-025)
        if credential_variables(child_environment(allow=CREDENTIAL_ENV)):    # MAC-APP-025: a stop, not a strip
            raise ContractError('credential_variable_set', PROVIDER_ID)
        if request.permitted_tools:
            check_mode(ClaudeMode.AGENT)                                         # typed refusal: tools need AGENT
        if request.output_schema is not None:
            raise ContractError('capability_unknown', Capability.STRUCTURED_OUTPUT.value)
        if request.model_preference is not None:
            raise ContractError('model_choice_not_allowlisted', 'model_preference')
        home = self._paths.claude_home()
        session_id = 'claude-' + uuid.uuid4().hex[:12]
        cwd = self._paths.claude_start_root() / session_id
        cwd.mkdir(parents=True)
        try:
            env = launch_environment(child_environment(), home)
            argv = launch_argv(self._exe, request.task)
            check_launch(argv, env, cwd, home, self._default_home or default_claude_home(), CHILD_ENV_ALLOW,
                         self.protected())
            handle = self._runner.start(tuple(argv), env, cwd)
        except BaseException:
            _remove_if_empty(cwd)
            raise
        s = _Session(handle, cwd)
        with self._lock:
            self._sessions[session_id] = s
        threading.Thread(target=self._pump, args=(s,), daemon=True).start()
        return session_id

    def _pump(self, s):
        seq = 0
        try:
            while True:
                item = s.handle.read(self._poll)
                if item is None:
                    continue
                stream, line = item
                if stream == 'eof':
                    break
                if stream == 'stderr':
                    s.stderr_lines += 1
                    marks = _classify(line)
                else:
                    if not line.strip():
                        continue
                    etype, payload, marks = map_line(line)
                    seq += 1
                    init = marks.get('init')
                    if init is not None and init.get('claude_code_version') != self._version \
                            and 'breach' not in marks:
                        marks['breach'] = 'init_version_changed'
                    if init is None and etype in MODEL_EVENTS and not s.init_seen and 'breach' not in marks:
                        marks['breach'] = 'init_missing'                    # no init: nothing above was checked
                    with s.lock:
                        s.events.append(ProviderEvent(PENDING, seq, etype, payload))
                        s.invalid |= bool(marks.get('invalid'))
                        s.refused |= bool(marks.get('refused'))
                        s.fallback |= bool(marks.get('fallback'))
                        if init is not None and not s.init_seen:
                            s.init_seen, s.init_model = True, init.get('model')
                        if marks.get('terminal'):
                            if s.terminal is not None:
                                s.invalid = True                            # a second final event
                            s.terminal, s.usage = marks['terminal'], marks.get('usage')
                    model = marks.get('model')
                    if model and 'breach' not in marks and not _same_model(model, s.init_model):
                        err = _err('provider.model_fallback', ErrorClass.FATAL,
                                   'The provider answered with another model; run stopped.',
                                   'model_differs' if s.init_model else 'init_model_unknown')
                        # Fable round 3 (R3-1): on a mismatch only, the two ids (identifier-filtered; model ids are
                        # not secret) so a live mismatch can be diagnosed without another batch.
                        err = ErrorInfo(err.code, err.error_class, err.safe_message, err.details + (
                            (_model_id(s.init_model), 'init_model'), (_model_id(model), 'answer_model')))
                        self._stop(s, ProviderStatus.FAILED, err)
                        break
                if marks.get('breach'):
                    self._stop(s, ProviderStatus.FAILED, _err('provider.isolation_breach', ErrorClass.FATAL,
                                                              'The provider went outside PROPOSAL mode; run stopped.',
                                                              marks['breach']))
                    break
                if marks.get('auth'):                                           # stop on the first auth failure
                    self._stop(s, ProviderStatus.AUTH_FAILED, _err('provider.auth_failed', ErrorClass.BLOCKED,
                                                                  'Provider login is not valid; run stopped.'))
                    break
                if marks.get('quota'):
                    self._stop(s, ProviderStatus.QUOTA_EXHAUSTED, _err('provider.quota_exhausted',
                                                                       ErrorClass.BLOCKED,
                                                                       'Provider usage limit reached; run stopped.'))
                    break
            s.exit_code = s.handle.wait(10)
            if s.status is None and _left_in_job(s.handle, self._linger):         # WP-03 G-1, in every run
                self._stop(s, ProviderStatus.FAILED, _err('provider.isolation_breach', ErrorClass.FATAL,
                                                          'A provider process was still running after the CLI '
                                                          'exited; run failed.', 'process_left_after_exit'))
        finally:
            try:
                s.handle.close()                                    # releases the job; kills any leftover
            finally:
                if not _remove_if_empty(s.cwd):                     # something was written: a breach, kept as is
                    with s.lock:
                        if s.error is None or s.error.error_class is not ErrorClass.FATAL:   # a breach wins
                            s.status, s.error = ProviderStatus.FAILED, _err(
                                'provider.isolation_breach', ErrorClass.FATAL,
                                'The provider wrote into its start folder; run failed.', 'start_folder_not_empty')
                s.done.set()

    def _stop(self, s, status, error):
        with s.lock:
            if s.status is None:
                s.status, s.error = status, error
        s.handle.terminate()

    def _get(self, session_id):
        s = self._sessions.get(session_id)
        if s is None:
            raise ContractError('unknown_session', 'session_id')
        return s

    def events(self, session_id, after):
        s = self._get(session_id)
        with s.lock:
            return tuple(ProviderEvent(session_id, e.sequence, e.type, dict(e.payload)) for e in s.events
                         if e.sequence > after)

    def cancel(self, session_id):
        self._stop(self._get(session_id), ProviderStatus.CANCELLED,
                   _err('provider.cancelled', ErrorClass.BLOCKED, 'Cancelled.'))

    def wait(self, session_id, timeout_s):
        return self._get(session_id).done.wait(timeout_s)

    def result(self, session_id):
        s = self._get(session_id)
        if not s.done.is_set():
            raise ContractError('still_running', 'session_id')
        with s.lock:
            if s.status is not None:
                exhausted = s.status is ProviderStatus.QUOTA_EXHAUSTED
                return ProviderResult(session_id, s.status, UsageStatus.EXHAUSTED if exhausted
                                      else UsageStatus.UNKNOWN, error=s.error)
            if s.invalid:
                return ProviderResult(session_id, ProviderStatus.FAILED, UsageStatus.UNKNOWN,
                                      error=_err('provider.invalid_output', ErrorClass.FATAL,
                                                 'The provider produced output that is not valid JSON lines.'))
            if s.refused and s.terminal is not None:
                return ProviderResult(session_id, ProviderStatus.FAILED, UsageStatus.UNKNOWN,
                                      error=_err('provider.refused', ErrorClass.POLICY_DENIED,
                                                 'The provider refused the request under its safeguards.'))
            if s.fallback and s.terminal is not None:
                return ProviderResult(session_id, ProviderStatus.FAILED, UsageStatus.UNKNOWN,
                                      error=_err('provider.model_fallback', ErrorClass.FATAL,
                                                 'The provider switched to another model; result not accepted.'))
            if s.terminal == 'completed' and s.exit_code == 0:
                return ProviderResult(session_id, ProviderStatus.COMPLETED,
                                      UsageStatus.VERIFIED if s.usage else UsageStatus.UNKNOWN,
                                      usage=s.usage or None)
            if s.terminal == 'failed':
                return ProviderResult(session_id, ProviderStatus.FAILED, UsageStatus.UNKNOWN,
                                      error=_err('provider.turn_failed', ErrorClass.RETRYABLE,
                                                 'The provider turn failed.'))
            return ProviderResult(session_id, ProviderStatus.FAILED, UsageStatus.UNKNOWN,
                                  error=_err('provider.truncated', ErrorClass.RETRYABLE,
                                             'The provider stream ended without a final event (exit code %s, %d '
                                             'stderr lines).' % (s.exit_code, s.stderr_lines)))


MODEL_EVENTS = frozenset({ProviderEventType.MESSAGE, ProviderEventType.TOOL_CALL, ProviderEventType.ERROR,
                          ProviderEventType.COMPLETED, ProviderEventType.FAILED})


def _model_id(value):
    """A model id fit for error details (identifier-filtered), or 'unreadable'."""
    v = _name(value)
    return v if v and DETAIL_SUBJECT.match(v) else 'unreadable'


DATE_SUFFIX = re.compile(r'-\d{8}')


def _same_model(model, init_model):
    """A real assistant message must come from the model the init event named: the same id, or the same id with a
    `-YYYYMMDD` date suffix on either side. A sibling id that only shares a prefix (claude-opus-5 against
    claude-opus-5-5) is another model. No readable init model: nothing to compare against, so it is not the same."""
    if not init_model:
        return False

    def dated(longer, base):
        return longer.startswith(base) and DATE_SUFFIX.fullmatch(longer[len(base):]) is not None
    return model == init_model or dated(model, init_model) or dated(init_model, model)


def _left_in_job(handle, seconds, step=0.1):
    """True when a process is still in the job `seconds` after the root exited (WP-03 gap G-1). A runner without
    job accounting (no `active`) reports nothing."""
    import time
    active = getattr(handle, 'active', None)
    if active is None:
        return False
    end = time.monotonic() + seconds
    while active():
        if time.monotonic() > end:
            return True
        time.sleep(step)
    return False


def _remove_if_empty(folder):
    """Remove the run's start folder when it is still empty; False when anything is in it (kept as evidence)."""
    try:
        if any(folder.iterdir()):
            return False
        folder.rmdir()
    except FileNotFoundError:
        pass
    return True
