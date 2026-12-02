"""Codex CLI `exec` adapter (blueprint §4.4: Codex CLI exec first; ADR-003/007; P01 T02–T05 evidence).

- Version pinned to the P01-verified major.minor (0.147); anything else is refused, never parsed by guess.
- Launch policy re-implements the P01-verified rules (launch_policy.py, TP-T06-05 / TP-T09-06), fail closed BEFORE
  spawning: exec --json --ephemeral --ignore-user-config --ignore-rules, elevated Windows sandbox, -s read-only or
  workspace-write only, -C workspace, credential store pinned to keyring, shell_environment_policy.inherit="core",
  forbidden bypass/provider/profile flags, `-c` keys and values allowlisted; CODEX_HOME must be the MTAC home and
  never the default ~/.codex; the child environment is an allowlist (PathManager.child_environment).
- Events: only the event and item types observed in real 0.147 runs are mapped; anything else is kept as UNMAPPED
  (type, key names, SHA-256 of the raw line), never dropped or guessed. An invalid JSON line makes the stream
  invalid. Usage is VERIFIED only from numeric turn.completed fields, else UNKNOWN (never zero).
- Stop on the first 401 (G01 constraint): Codex itself retries ~10 times over ~60 s (P01 t02_noauth_live); the
  first `401 Unauthorized` on stderr or in an error event terminates the whole tree at once -> AUTH_FAILED.
- Quota: a usage-limit message -> QUOTA_EXHAUSTED (usage EXHAUSTED), no retry and no fallback. The exact wording is
  NOT live-verified (P01 simulated exhaustion offline only); the patterns are conservative and recorded as such.
- A rejected apply_patch emits no JSONL event in 0.147; it is derived from stderr as an ERROR event.
- Isolation preflight (WP-P04-00, G03 C-1/C-2): when the composition root gives a `preflight`, it runs before every
  spawn and must pass (it raises otherwise). The installed CLI is always given one; only the recorded-stream double
  used for offline dry runs has none, because it starts no sandbox and no model.
"""
import hashlib
import json
import os
import re
import threading
import uuid
from dataclasses import dataclass, field

from mtac.platform.paths import child_environment, default_codex_home
from mtac.ports.engine import HealthStatus
from mtac.ports.messages import ContractError, ErrorClass, ErrorInfo
from mtac.ports.provider import (Capability, ProviderDescriptor, ProviderEvent, ProviderEventType, ProviderResult,
                                 ProviderStatus, Support, UsageStatus)

PROVIDER_ID = 'codex-cli'
PENDING = 'pending'                      # session id is attached when events are read
SUPPORTED_CLI = frozenset({'0.147'})
KNOWN_EVENTS = frozenset({'thread.started', 'turn.started', 'item.started', 'item.completed', 'turn.completed',
                          'error', 'turn.failed'})
KNOWN_ITEMS = frozenset({'agent_message', 'command_execution', 'file_change', 'error'})
USAGE_FIELDS = ('input_tokens', 'cached_input_tokens', 'output_tokens')
AUTH_401 = re.compile(r'\b401\b.*unauthori[sz]ed|unauthori[sz]ed.*\b401\b', re.IGNORECASE)
QUOTA = re.compile(r'usage[ _]limit|quota[ _]exceeded|insufficient_quota|usage_limit_reached', re.IGNORECASE)
PATCH_REJECTED = re.compile(r'patch rejected: ([^\r\n]{1,200})')
MAX_TEXT = 4000

FORBIDDEN_FLAGS = frozenset({'--dangerously-bypass-approvals-and-sandbox', '--dangerously-bypass-hook-trust',
                             '--approve-for-me', '--oss', '--local-provider', '--add-dir', '-p', '--profile',
                             '--enable', '--full-auto', '--yolo'})
# --skip-git-repo-check (WP-P03-10 L5-2): Codex refuses to run outside a Git repository. MTAC's attempt workspace
# deliberately has NO Git metadata (GIT-01; history lives in MTAC's trusted repository), so Codex's own check is
# replaced by MTAC's trusted capture. It changes no sandbox, network or approval setting.
REQUIRED_FLAGS = ('--json', '--ephemeral', '--ignore-user-config', '--ignore-rules', '--skip-git-repo-check')
ALLOWED_SANDBOX = frozenset({'read-only', 'workspace-write'})
ALLOWED_CONFIG = {
    'windows.sandbox': {'"elevated"'},
    'model_reasoning_effort': {'"low"', '"medium"', '"high"'},
    'sandbox_workspace_write.network_access': {'false'},
    'cli_auth_credentials_store': {'"keyring"'},
    'shell_environment_policy.inherit': {'"core"'},
}
REQUIRED_CONFIG = {'windows.sandbox': '"elevated"', 'cli_auth_credentials_store': '"keyring"',
                   'shell_environment_policy.inherit': '"core"'}
CAPABILITIES = {
    Capability.CODING_AGENT: Support.SUPPORTED, Capability.TEXT_GENERATION: Support.SUPPORTED,
    Capability.STRUCTURED_OUTPUT: Support.SUPPORTED, Capability.SANDBOX: Support.SUPPORTED,
    Capability.CANCELLATION: Support.SUPPORTED, Capability.USAGE: Support.SUPPORTED,
    Capability.SESSION: Support.UNSUPPORTED, Capability.RESUME: Support.UNSUPPORTED,   # ephemeral; ADR-003
    Capability.EMBEDDING: Support.UNSUPPORTED,
}                                                       # VISION, TOOL_CALLING: UNKNOWN (not verified in P01)


def parse_version(text):
    m = re.search(r'codex-cli (\d+)\.(\d+)\.(\d+)', text or '')
    if not m or '%s.%s' % m.group(1, 2) not in SUPPORTED_CLI:
        raise ContractError('provider_version_unsupported', 'codex-cli')
    return '%s.%s.%s' % m.group(1, 2, 3)


def check_launch(argv, env, codex_home, default_home):
    """P01-verified launch policy; raises ContractError('launch_policy:<first problem>') before any spawn."""
    problems, args = [], list(argv[1:])
    if not args or args[0] != 'exec':
        problems.append('first_argument_not_exec')
    flags, config, sandbox, cwd, i = set(), {}, None, None, 1
    while i < len(args):
        a = args[i]
        name = a.split('=', 1)[0]
        if name in FORBIDDEN_FLAGS:
            problems.append('forbidden_flag')
        if a in ('-c', '--config'):
            key, _, val = (args[i + 1] if i + 1 < len(args) else '').partition('=')
            config.setdefault(key, []).append(val)
            if key not in ALLOWED_CONFIG:
                problems.append('config_key_not_allowlisted')
            elif val not in ALLOWED_CONFIG[key]:
                problems.append('config_value_not_allowed')
            i += 2
            continue
        if a in ('-s', '--sandbox'):
            sandbox = args[i + 1] if i + 1 < len(args) else None
            i += 2
            continue
        if a.startswith('--sandbox='):
            problems.append('sandbox_equals_form')
        if a in ('-C', '--cd'):
            cwd = args[i + 1] if i + 1 < len(args) else None
            i += 2
            continue
        if a.startswith('-'):
            flags.add(name)
        i += 1
    problems += ['missing_required_flag' for f in REQUIRED_FLAGS if f not in flags]
    if sandbox not in ALLOWED_SANDBOX:
        problems.append('sandbox_mode_not_allowed')
    if not cwd:
        problems.append('missing_workspace')
    problems += ['required_config_missing' for k, v in REQUIRED_CONFIG.items() if config.get(k) != [v]]
    home = env.get('CODEX_HOME')
    norm = lambda p: os.path.normcase(os.path.abspath(str(p)))            # noqa: E731
    if not home:
        problems.append('codex_home_unset')
    elif norm(home) == norm(default_home):
        problems.append('codex_home_is_default')
    elif norm(home) != norm(codex_home):
        problems.append('codex_home_not_mtac')
    if problems:
        raise ContractError('launch_policy:' + problems[0], 'argv')


def _short(text):
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + '...[truncated]'


def map_line(line):
    """One JSONL line -> (ProviderEventType, payload dict, marks) where marks flags auth/quota/usage/terminal."""
    raw_sha = hashlib.sha256(line.encode('utf-8', 'replace')).hexdigest()
    try:
        ev = json.loads(line)
        if not isinstance(ev, dict):
            raise ValueError
    except ValueError:
        return ProviderEventType.UNMAPPED, {'invalid_json': True, 'raw_sha256': raw_sha}, {'invalid': True}
    typ = ev.get('type')
    item = ev.get('item') if isinstance(ev.get('item'), dict) else None
    item_type = item.get('type') if item else None
    if typ not in KNOWN_EVENTS or (item is not None and item_type not in KNOWN_ITEMS):
        return ProviderEventType.UNMAPPED, {'type': str(typ)[:100], 'item_type': str(item_type)[:100],
                                            'keys': sorted(str(k)[:50] for k in ev)[:50], 'raw_sha256': raw_sha}, {}
    marks = {}
    if typ == 'thread.started':
        return ProviderEventType.STARTED, {'thread_id': str(ev.get('thread_id', ''))[:100]}, marks
    if typ == 'turn.started':
        return ProviderEventType.STARTED, {'turn': 'started'}, marks
    if typ in ('item.started', 'item.completed'):
        phase = typ.split('.')[1]
        if item_type == 'agent_message':
            return ProviderEventType.MESSAGE, {'phase': phase, 'text': _short(str(item.get('text', '')))}, marks
        if item_type == 'command_execution':
            return ProviderEventType.TOOL_CALL, {'phase': phase, 'command': _short(str(item.get('command', ''))),
                                                 'exit_code': item.get('exit_code')
                                                 if isinstance(item.get('exit_code'), int) else None,
                                                 'status': str(item.get('status', ''))[:50]}, marks
        if item_type == 'file_change':
            changes = item.get('changes') if isinstance(item.get('changes'), list) else []
            return ProviderEventType.FILE_CHANGE, {'phase': phase, 'changes': [
                {'path': str(c.get('path', ''))[:400], 'kind': str(c.get('kind', ''))[:30]}
                for c in changes[:200] if isinstance(c, dict)]}, marks
        msg = str(item.get('message', ''))
        return ProviderEventType.ERROR, {'phase': phase, 'message': _short(msg)}, _classify(msg)
    if typ == 'turn.completed':
        usage = ev.get('usage') if isinstance(ev.get('usage'), dict) else {}
        verified = all(type(usage.get(f)) is int and usage.get(f) >= 0 for f in USAGE_FIELDS)
        marks['terminal'] = 'completed'
        marks['usage'] = {f: usage[f] for f in USAGE_FIELDS} if verified else None
        return ProviderEventType.COMPLETED, {'usage_verified': verified}, marks
    if typ == 'error':
        msg = str(ev.get('message', ''))
        return ProviderEventType.ERROR, {'message': _short(msg)}, _classify(msg)
    err = ev.get('error') if isinstance(ev.get('error'), dict) else {}
    msg = str(err.get('message', ''))
    marks = _classify(msg)
    marks['terminal'] = 'failed'
    return ProviderEventType.FAILED, {'message': _short(msg)}, marks


def _classify(text):
    marks = {}
    if AUTH_401.search(text or ''):
        marks['auth'] = True
    if QUOTA.search(text or ''):
        marks['quota'] = True
    return marks


@dataclass
class _Session:
    handle: object
    events: list = field(default_factory=list)
    status: ProviderStatus = None
    error: ErrorInfo = None
    usage: dict = None
    invalid: bool = False
    terminal: str = None
    cancelled: bool = False
    exit_code: int = None
    stderr_lines: int = 0             # counted, never stored (may hold provider log text)
    lock: object = field(default_factory=threading.Lock)
    done: object = field(default_factory=threading.Event)


def _err(code, cls, msg):
    return ErrorInfo(code, cls, msg)


class CodexCliProvider:
    """ProviderPort over `codex exec --json`. `runner` is a ProcessRunnerPort; `paths` is the PathManager."""

    def __init__(self, runner, paths, version_text, codex_exe='codex', default_home=None, poll_s=0.05,
                 preflight=None):
        """`codex_exe` is the executable path, or an argv prefix tuple (used to launch a recorded-stream double).
        `preflight` is a callable that raises unless sandbox read isolation of MTAC's trusted data is proven now."""
        exe = (codex_exe,) if isinstance(codex_exe, str) else tuple(codex_exe)
        if not exe or not all(isinstance(a, str) and a for a in exe):
            raise ContractError('invalid_executable', 'codex_exe')
        self._runner, self._paths, self._exe, self._poll = runner, paths, exe, poll_s
        self._default_home, self._preflight = default_home, preflight
        self._version = parse_version(version_text)
        self._sessions, self._lock = {}, threading.Lock()

    def describe(self):
        return ProviderDescriptor(PROVIDER_ID, self._version, 'chatgpt-keyring', (), CAPABILITIES)

    def health_check(self):
        return HealthStatus.READY

    def build_argv(self, request, workspace, schema_path=None, last_message_path=None):
        sandbox = 'workspace-write' if 'workspace.write' in request.permitted_tools else 'read-only'
        argv = [*self._exe, 'exec', *REQUIRED_FLAGS, '-c', 'windows.sandbox="elevated"',
                '-c', 'model_reasoning_effort="low"', '-c', 'cli_auth_credentials_store="keyring"',
                '-c', 'shell_environment_policy.inherit="core"',
                '-c', 'sandbox_workspace_write.network_access=false', '-s', sandbox, '-C', str(workspace)]
        if schema_path is not None:
            argv += ['--output-schema', str(schema_path)]
        if last_message_path is not None:
            argv += ['-o', str(last_message_path)]
        return tuple(argv + ['--', request.task])

    def start(self, request, workspace=None, schema_path=None, last_message_path=None):
        if request.budget.paid_spend_allowed:
            raise ContractError('paid_spend_not_supported', 'budget')          # subscription only (MAC-APP-007)
        if workspace is None:
            raise ContractError('workspace_required', 'workspace')
        codex_home = self._paths.codex_home()
        env = child_environment({'CODEX_HOME': str(codex_home)})
        argv = self.build_argv(request, workspace, schema_path, last_message_path)
        check_launch(argv[len(self._exe) - 1:], env, codex_home, self._default_home or default_codex_home())
        if self._preflight is not None:
            self._preflight()                          # fail closed: raises before anything is spawned
        session_id = 'codex-' + uuid.uuid4().hex[:12]
        s = _Session(self._runner.start(argv, env, workspace))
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
                    m = PATCH_REJECTED.search(line)
                    if m:
                        seq += 1
                        self._add(s, ProviderEvent(PENDING, seq, ProviderEventType.ERROR,
                                                   {'derived': 'patch.rejected', 'message': m.group(1)}))
                else:
                    if not line.strip():
                        continue
                    etype, payload, marks = map_line(line)
                    seq += 1
                    self._add(s, ProviderEvent(PENDING, seq, etype, payload))
                    with s.lock:
                        s.invalid |= bool(marks.get('invalid'))
                        if marks.get('terminal'):
                            s.terminal = marks['terminal']
                        if 'usage' in marks:
                            s.usage = marks['usage']
                if marks.get('auth') and s.status is None:                   # stop on the first 401
                    self._stop(s, ProviderStatus.AUTH_FAILED, _err('provider.auth_failed', ErrorClass.BLOCKED,
                                                                  'Provider login is not valid; run stopped.'))
                    break
                if marks.get('quota') and s.status is None:
                    self._stop(s, ProviderStatus.QUOTA_EXHAUSTED, _err('provider.quota_exhausted',
                                                                       ErrorClass.BLOCKED,
                                                                       'Provider usage limit reached; run stopped.'))
                    break
            s.exit_code = s.handle.wait(10)
        finally:
            try:
                s.handle.close()                                    # releases the job; kills any leftover
            finally:
                s.done.set()

    def _add(self, s, ev):
        with s.lock:
            s.events.append(ev)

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
        s = self._get(session_id)
        with s.lock:
            s.cancelled = True
        self._stop(s, ProviderStatus.CANCELLED, _err('provider.cancelled', ErrorClass.BLOCKED, 'Cancelled.'))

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

