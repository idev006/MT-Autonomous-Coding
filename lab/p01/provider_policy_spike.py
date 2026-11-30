"""P01 TP-T05-03 / TP-T02-03 (offline): stop policy for provider errors, with fake providers only.

- quota exhaustion -> EXHAUSTED, checkpoint written, stop; never retried, never a fallback provider;
- auth failure     -> AUTH_FAILED, stop; never retried (ADV-17);
- network failure  -> bounded retries with backoff, then BLOCKED (ADV-19);
- usage            -> VERIFIED only from provider numbers; otherwise UNKNOWN, never 0 or unlimited.
Live exhaustion is never induced (runbook T05). Disposable feasibility code.
"""
import time
from dataclasses import dataclass, field


class AuthError(Exception):
    pass


class QuotaExhausted(Exception):
    pass


class NetworkError(Exception):
    pass


@dataclass
class Outcome:
    status: str
    attempts: int
    usage_status: str = 'UNKNOWN'
    usage: dict = None
    checkpoint: dict = None
    history: list = field(default_factory=list)


class ProviderRunner:
    """One approved provider per run. A second (e.g. paid) provider is deliberately unreachable."""

    def __init__(self, provider, checkpoint_sink, max_network_retries=2, backoff_s=0.01, clock=time.sleep):
        self.provider, self.sink = provider, checkpoint_sink
        self.max_retries, self.backoff_s, self.sleep = max_network_retries, backoff_s, clock

    def run(self, task):
        history, attempts = [], 0
        while True:
            attempts += 1
            try:
                result = self.provider(task)
            except QuotaExhausted as exc:
                cp = {'task': task, 'reason': 'quota_exhausted', 'detail': str(exc)[:200]}
                self.sink(cp)
                return Outcome('EXHAUSTED', attempts, 'EXHAUSTED', None, cp, history + ['quota'])
            except AuthError:
                return Outcome('AUTH_FAILED', attempts, 'UNKNOWN', None, None, history + ['auth'])
            except NetworkError:
                history.append('network')
                if attempts > self.max_retries:
                    return Outcome('BLOCKED', attempts, 'UNKNOWN', None, None, history)
                self.sleep(self.backoff_s * (2 ** (attempts - 1)))
                continue
            usage = result.get('usage') if isinstance(result, dict) else None
            ok = isinstance(usage, dict) and usage and all(isinstance(v, int) and v >= 0 for v in usage.values())
            return Outcome('OK', attempts, 'VERIFIED' if ok else 'UNKNOWN', usage if ok else None, None,
                           history + ['ok'])
