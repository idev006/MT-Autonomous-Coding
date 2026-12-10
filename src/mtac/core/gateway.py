"""Universal AI Gateway (blueprint §4.4, AES-010; AI-01..06 offline, AI-07 live separately approved).

Policy enforced here, in the trusted core, whatever the provider adapter does:
- the provider is the one frozen in the run contract: same id, same observed version, same capability map hash
  (a changed CLI or capability set is refused, not silently used);
- AI-03 required capabilities must be SUPPORTED (UNKNOWN is refused);
- AI-06 no paid spend and **no fallback**: exactly one provider is tried; a failure is returned, never retried on
  another provider;
- AI-04 cancellation token and contract/request deadline: the gateway cancels the provider and waits for it;
- AI-02 provider events must arrive in order without gaps; otherwise the result is FAILED (invalid output);
- AI-05 quota exhaustion and authentication failure end the run (stop_run); quota exhaustion is published as the
  durable `provider.quota_exhausted` event under the gateway identity.
Provider output is an untrusted proposal: nothing here accepts a candidate.
"""
from dataclasses import dataclass

from mtac.ports.engine import HealthStatus
from mtac.ports.messages import ContractError, ErrorClass, ErrorInfo, Role
from mtac.ports.provider import (ProviderResult, ProviderStatus, UsageStatus, capabilities_hash,
                                 require_capabilities)


@dataclass(frozen=True)
class GatewayOutcome:
    result: ProviderResult
    events: tuple


class AIGateway:
    def __init__(self, providers, facade, identity, clock, poll_s=0.1):
        if not identity.has(Role.GATEWAY):
            raise ContractError('gateway_identity_required', 'identity')
        self._providers, self._facade, self._identity, self._clock = dict(providers), facade, identity, clock
        self._poll = poll_s

    def run(self, contract, run_id, request, workspace, required, token, correlation_id):
        """`correlation_id` is the UUID of the command that started this work (it links the evidence)."""
        frozen = contract.provider
        provider = self._providers.get(frozen.provider_id)
        if provider is None:
            raise ContractError('provider_not_registered', frozen.provider_id)
        d = provider.describe()
        if d.version != frozen.version:
            raise ContractError('provider_version_changed', frozen.provider_id)
        if capabilities_hash(d) != frozen.capabilities_hash:
            raise ContractError('provider_capabilities_changed', frozen.provider_id)
        require_capabilities(d, required)
        if request.budget.paid_spend_allowed:
            raise ContractError('paid_spend_denied', 'budget')
        if provider.health_check() is not HealthStatus.READY:
            raise ContractError('provider_unavailable', frozen.provider_id)
        deadline = min(request.deadline, contract.deadline)
        token.raise_if_cancelled()
        session = provider.start(request, workspace)
        events, ended = [], None
        while True:
            if token.cancelled:
                ended = 'cancelled'
            elif self._clock() >= deadline:
                ended = 'timed_out'
            if ended:
                provider.cancel(session)
                provider.wait(session, 30)
                break
            if provider.wait(session, self._poll):
                break
            events += provider.events(session, events[-1].sequence if events else 0)
        events += provider.events(session, events[-1].sequence if events else 0)
        result = self._result(provider, session, ended, events)
        if result.status is ProviderStatus.QUOTA_EXHAUSTED:
            self._facade.publish(self._identity, 'provider.quota_exhausted', contract.project_id, run_id,
                                 {'provider_id': frozen.provider_id, 'usage_status': 'EXHAUSTED',
                                  'reason': result.error.code}, correlation_id)
        return GatewayOutcome(result, tuple(events))

    @staticmethod
    def _result(provider, session, ended, events):
        if [e.sequence for e in events] != list(range(1, len(events) + 1)):
            return ProviderResult(session, ProviderStatus.FAILED, UsageStatus.UNKNOWN,
                                  error=ErrorInfo('provider.event_gap', ErrorClass.FATAL,
                                                  'Provider events were missing or out of order.'))
        if ended:                                   # a FATAL provider verdict (e.g. an isolation breach) wins
            try:
                own = provider.result(session)
            except ContractError:
                own = None
            if own is not None and own.error is not None and own.error.error_class is ErrorClass.FATAL:
                return own
        if ended == 'timed_out':
            return ProviderResult(session, ProviderStatus.TIMED_OUT, UsageStatus.UNKNOWN,
                                  error=ErrorInfo('provider.timed_out', ErrorClass.RETRYABLE,
                                                  'The provider run exceeded its deadline.'))
        if ended == 'cancelled':
            return ProviderResult(session, ProviderStatus.CANCELLED, UsageStatus.UNKNOWN,
                                  error=ErrorInfo('provider.cancelled', ErrorClass.BLOCKED, 'Cancelled.'))
        return provider.result(session)
