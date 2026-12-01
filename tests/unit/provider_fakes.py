"""Test doubles for WP-P03-07. The scripted streams copy the *shapes* of real codex-cli 0.147 output recorded in P01
(lab/p01/live: L1 write runs, L3 network loss, t02_noauth_live). Contents are synthetic."""
import json
import threading
import time

from mtac.ports.engine import HealthStatus
from mtac.ports.messages import ErrorClass, ErrorInfo
from mtac.ports.provider import (Capability, ProviderDescriptor, ProviderEvent, ProviderEventType, ProviderResult,
                                 ProviderStatus, Support, UsageStatus)


def j(obj):
    return ('stdout', json.dumps(obj))


ERR = 'stderr'
COMPLETED = [
    j({'type': 'thread.started', 'thread_id': 't-0001'}),
    j({'type': 'turn.started'}),
    j({'type': 'item.started', 'item': {'id': 'i1', 'type': 'command_execution', 'command': 'pytest -q',
                                        'status': 'in_progress'}}),
    j({'type': 'item.completed', 'item': {'id': 'i1', 'type': 'command_execution', 'command': 'pytest -q',
                                          'exit_code': 0, 'status': 'completed'}}),
    j({'type': 'item.started', 'item': {'id': 'i2', 'type': 'file_change', 'changes': [], 'status': 'in_progress'}}),
    j({'type': 'item.completed', 'item': {'id': 'i2', 'type': 'file_change',
                                          'changes': [{'path': 'src/booking.py', 'kind': 'update'}],
                                          'status': 'completed'}}),
    j({'type': 'item.completed', 'item': {'id': 'i3', 'type': 'agent_message', 'text': 'Done: added the check.'}}),
    j({'type': 'turn.completed', 'usage': {'input_tokens': 1200, 'cached_input_tokens': 300, 'output_tokens': 150}}),
]
AUTH_401 = [j({'type': 'thread.started', 'thread_id': 't-0002'}), j({'type': 'turn.started'})] + [
    (ERR, '2026-11-30T14:05:59.%06dZ ERROR codex_api::endpoint::responses_websocket: failed to connect to websocket: '
          'HTTP error: 401 Unauthorized, url: wss://api.openai.com/v1/responses' % i) for i in range(10)] + [
    j({'type': 'error', 'message': 'Reconnecting... 1/5'}),
    j({'type': 'turn.failed', 'error': {'message': 'unexpected status 401 Unauthorized'}})]
NETLOSS = [j({'type': 'thread.started', 'thread_id': 't-0003'}), j({'type': 'turn.started'})] + [
    j({'type': 'error', 'message': 'Reconnecting... %d/5 (stream disconnected before completion)' % i})
    for i in range(1, 6)] + [
    (ERR, 'ERROR codex_api::endpoint::responses_websocket: failed to connect to websocket: IO error: No connection '
          'could be made because the target machine actively refused it. (os error 10061)'),
    j({'type': 'item.completed', 'item': {'id': 'e1', 'type': 'error', 'message': 'stream disconnected'}}),
    j({'type': 'turn.failed', 'error': {'message': 'stream disconnected before completion'}})]
QUOTA = [j({'type': 'thread.started', 'thread_id': 't-0004'}), j({'type': 'turn.started'}),
         j({'type': 'error', 'message': "You've hit your usage limit. Upgrade or try again later."}),
         j({'type': 'turn.failed', 'error': {'message': 'usage_limit_reached'}})]


class FakeHandle:
    def __init__(self, script, exit_code, hang, delay):
        self._script, self._exit, self._hang, self._delay = list(script), exit_code, hang, delay
        self.consumed, self.terminated = 0, False
        self._lock = threading.Lock()

    def read(self, timeout_s):
        with self._lock:
            if self.terminated:
                return ('eof', None)
            if self.consumed < len(self._script):
                item = self._script[self.consumed]
                self.consumed += 1
                if self._delay:
                    time.sleep(self._delay)
                return item
        if self._hang:                                        # a hung process: silent until terminated
            time.sleep(min(timeout_s, 0.02))
            return None
        return ('eof', None)

    def terminate(self):
        with self._lock:
            self.terminated = True
        return True

    def wait(self, timeout_s):
        return 1 if self.terminated else self._exit

    def close(self):
        self.closed = True


class FakeRunner:
    """ProcessRunnerPort double: records the launch and replays one scripted stream."""

    def __init__(self, script, exit_code=0, hang=False, delay=0.0):
        self.script, self.exit_code, self.hang, self.delay = script, exit_code, hang, delay
        self.launches, self.handles = [], []

    def start(self, argv, env, cwd):
        self.launches.append((tuple(argv), dict(env), cwd))
        h = FakeHandle(self.script, self.exit_code, self.hang, self.delay)
        self.handles.append(h)
        return h


FAKE_CAPS = {Capability.CODING_AGENT: Support.SUPPORTED, Capability.TEXT_GENERATION: Support.SUPPORTED,
             Capability.STRUCTURED_OUTPUT: Support.SUPPORTED, Capability.SANDBOX: Support.SUPPORTED,
             Capability.CANCELLATION: Support.SUPPORTED, Capability.USAGE: Support.SUPPORTED,
             Capability.SESSION: Support.UNSUPPORTED, Capability.RESUME: Support.UNSUPPORTED,
             Capability.EMBEDDING: Support.UNSUPPORTED}


class FakeProvider:
    """Offline ProviderPort (AI-01 parity reference). `outcome`: completed | auth | quota | netloss | hang | gap."""

    def __init__(self, outcome='completed', provider_id='codex-cli', version='0.147.0', health=HealthStatus.READY):
        self.outcome, self.provider_id, self.version, self.health = outcome, provider_id, version, health
        self.starts, self.cancels, self._done = 0, 0, threading.Event()

    def describe(self):
        return ProviderDescriptor(self.provider_id, self.version, 'chatgpt-keyring', (), FAKE_CAPS)

    def health_check(self):
        return self.health

    def start(self, request, workspace):
        self.starts += 1
        if self.outcome != 'hang':
            self._done.set()
        return 'fake-1'

    def events(self, session_id, after):
        seqs = (1, 3) if self.outcome == 'gap' else (1, 2)
        evs = (ProviderEvent(session_id, seqs[0], ProviderEventType.STARTED, {}),
               ProviderEvent(session_id, seqs[1], ProviderEventType.COMPLETED, {}))
        return tuple(e for e in evs if e.sequence > after) if self._done.is_set() else ()

    def wait(self, session_id, timeout_s):
        return self._done.wait(timeout_s)

    def cancel(self, session_id):
        self.cancels += 1
        self._done.set()

    def result(self, session_id):
        o = self.outcome
        if o in ('completed', 'gap'):
            return ProviderResult(session_id, ProviderStatus.COMPLETED, UsageStatus.VERIFIED,
                                  usage={'input_tokens': 1})
        if o == 'auth':
            return ProviderResult(session_id, ProviderStatus.AUTH_FAILED, UsageStatus.UNKNOWN,
                                  error=ErrorInfo('provider.auth_failed', ErrorClass.BLOCKED, 'Login invalid.'))
        if o == 'quota':
            return ProviderResult(session_id, ProviderStatus.QUOTA_EXHAUSTED, UsageStatus.EXHAUSTED,
                                  error=ErrorInfo('provider.quota_exhausted', ErrorClass.BLOCKED, 'Quota.'))
        return ProviderResult(session_id, ProviderStatus.FAILED, UsageStatus.UNKNOWN,
                              error=ErrorInfo('provider.turn_failed', ErrorClass.RETRYABLE, 'Failed.'))
