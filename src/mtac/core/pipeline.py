"""Real scheduler effects (WP-P06-09; blueprint §7, §8; TD-005 items 1-3 + R10; TD-006 items 1-4).

`implement` is one attempt's agent execution and capture:
1. **prepare** a plain checkout of the attempt's base commit, the chain head when the attempt started (TD-006 R13);
2. **execute** the Engineering engine through `EngineHost.execute` with the DEVELOPER role. Its only port,
   `gateway.run`, is pre-bound by the core to this attempt's frozen contract, run, workspace, deadline and required
   capabilities (R10). The engine cannot choose another provider, workspace or contract;
3. **capture** from the trusted side, only if the core's own record of the provider run says COMPLETED. The
   engine's proposal is never trusted for this (an engine cannot certify its own work). Publish
   `candidate.created` under the trusted-capture identity.

`verify` is the TrustedVerifier with the scope the scheduler gives (TASK with the cumulative references, or FULL).
It publishes v2 `test.completed`. Candidates are looked up from this process's captures. After a restart they are
rebuilt from the durable `candidate.created` event, and the verifier still checks the write-once Git ref, tree and
parent (vcs.verify). So a forged lookup cannot pass.

Reasons returned are stable codes that the scheduler's taxonomy classifies; this module decides nothing about
retries, state or gates.
"""
from datetime import timedelta
from types import MappingProxyType

from mtac.core.attempt import MAX_ATTEMPT_SECONDS, REQUIRED
from mtac.core.scheduler import ImplementResult, VerifyResult
from mtac.domain.common import DomainError
from mtac.domain.verification import parse_report
from mtac.ports.engine import EngineRequest, ExecutionContext, RuntimeRole
from mtac.ports.messages import ContractError, Role
from mtac.ports.provider import Budget, DataClass, ProviderRequest, ProviderStatus
from mtac.ports.vcs import Candidate

ENGINE_ID, OPERATION = 'engineering', 'engineering.implement'


class Pipeline:
    def __init__(self, facade, store, engines, gateway, vcs, verifier, capture_identity, clock, new_id, oracle_root,
                 oracle_base, verify_seconds=300):
        if not capture_identity.has(Role.TRUSTED_CAPTURE):
            raise ContractError('capture_identity_required', 'identity')
        self._f, self._s, self._engines, self._gateway, self._vcs = facade, store, engines, gateway, vcs
        self._verifier, self._capture, self._clock, self._id = verifier, capture_identity, clock, new_id
        self._oracle_root, self._oracle_base, self._verify_s = oracle_root, oracle_base, verify_seconds
        self._cands = {}

    def _contract(self, project_id, run_id):
        with self._s.read() as r:
            run = r.get_run(project_id, run_id)
            contract = r.contract(run.contract_hash) if run is not None else None
        if run is None or contract is None:
            raise ContractError('run.unknown', run_id)
        return contract

    # ------------------------------------------------------------------ agent execution and capture
    def implement(self, *, project_id, run_id, task_id, attempt, brief, budget_minutes, token, correlation_id):
        contract = self._contract(project_id, run_id)
        if 'workspace.write' not in contract.permitted_actions:
            return ImplementResult(reason='policy.action_not_permitted')
        seconds = min(budget_minutes * 60, contract.max_runtime_seconds, MAX_ATTEMPT_SECONDS)
        deadline = min(self._clock() + timedelta(seconds=seconds), contract.deadline)
        workspace = self._vcs.prepare(project_id, attempt.attempt_id, attempt.base_commit)
        record = {}

        def gateway_run(text, tok):                       # the one port the DEVELOPER role holds (ROLE_PORTS)
            request = ProviderRequest(attempt.attempt_id, text, ('workspace.write',), deadline, DataClass.INTERNAL,
                                      Budget(seconds, 1, False))
            try:
                out = self._gateway.run(contract, run_id, request, workspace.path, REQUIRED, tok, correlation_id)
            except ContractError as exc:
                record['refused'] = exc.reason
                raise
            record['outcome'] = out
            return out.result

        ctx = ExecutionContext(project_id, run_id, correlation_id, contract.hash, contract.config_hash, deadline,
                               token, ports=MappingProxyType({'gateway.run': gateway_run}))
        request = EngineRequest('exe-' + attempt.attempt_id, OPERATION, 1,
                                {'task_id': task_id, 'attempt_id': attempt.attempt_id, 'brief': brief},
                                RuntimeRole.DEVELOPER)
        result = self._engines.execute(ENGINE_ID, request, ctx)
        outcome = record.get('outcome')
        if outcome is None:                               # the provider never ran
            return ImplementResult(reason=gateway_reason(record.get('refused'), result))
        provider = outcome.result                         # the core's record, not the engine's proposal
        ref = provider.session_id
        if provider.status is not ProviderStatus.COMPLETED:
            return ImplementResult(reason='provider.' + provider.status.value.lower(), provider_ref=ref)
        try:
            candidate = self._vcs.capture(workspace, run_id, self._clock())
        except ContractError as exc:                      # capture refusals are candidate.*; anything else is a
            reason = exc.reason if exc.reason.startswith('candidate.') else 'vcs.' + exc.reason   # VCS fault
            return ImplementResult(reason=reason, provider_ref=ref)
        self._f.publish(self._capture, 'candidate.created', project_id, run_id, {
            'attempt_id': attempt.attempt_id, 'candidate_sha': candidate.commit, 'base_commit': candidate.base_commit,
            'tree': candidate.tree, 'changed_files': len(candidate.changes)}, correlation_id)
        self._cands[candidate.commit] = candidate
        return ImplementResult(candidate_sha=candidate.commit, provider_ref=ref)

    # ------------------------------------------------------------------ verification
    def _candidate(self, project_id, run_id, sha, attempt_id):
        c = self._cands.get(sha)
        if c is not None:
            return c
        with self._s.read() as r:
            after = 0
            while True:
                batch = r.events_after('project:' + project_id, after, 500)
                for e in batch:
                    p = e.payload
                    if e.topic == 'candidate.created' and e.run_id == run_id and p['candidate_sha'] == sha \
                            and p['attempt_id'] == attempt_id:
                        return Candidate(project_id, run_id, attempt_id, p['base_commit'], sha, p['tree'],
                                         'refs/mtac/candidates/%s/%s' % (run_id, attempt_id), ())
                if len(batch) < 500:
                    break
                after = batch[-1].sequence
        raise ContractError('candidate.unknown', sha)

    def verify(self, *, project_id, run_id, candidate_sha, attempt_id, scope, token, correlation_id):
        candidate = self._candidate(project_id, run_id, candidate_sha, attempt_id)
        vid = 'ver-%s-%s' % (scope.kind.lower(), self._id())
        out = self._verifier.verify(candidate, vid, self._oracle_root, self._oracle_base, self._verify_s, token,
                                    correlation_id, scope=scope)
        v = out.verdict
        return VerifyResult(v.status.value, v.reason, out.verification_id, digest=verdict_digest(v, out))


def gateway_reason(refused, result):
    """Stable reason when the provider never ran (TD-003 item 7 table keys): gateway refusals are `gateway.*`, a
    cancellation before start is `provider.cancelled`, an engine refusal keeps its engine code."""
    if refused == 'cancelled' or (result.error and result.error.code == 'engineering.cancelled'):
        return 'provider.cancelled'
    if refused:
        return refused if refused.startswith(('gateway.', 'provider.')) else 'gateway.' + refused
    return result.error.code if result.error else 'engineering.no_provider_run'


def verdict_digest(verdict, outcome):
    """Failure digest for "identical failures stop" (blueprint §7, TD-003 item 7): the reason plus the sorted ids of
    every test that did not pass, from the trusted report (the nonce control excluded). Without a parsable report,
    the reason alone."""
    obs = outcome.observation
    try:
        control, results = parse_report(obs.report if obs is not None else None)
    except DomainError:
        return verdict.reason
    bad = sorted(i for i, o in results.items() if i != control and o != 'passed')
    return verdict.reason + '|' + ','.join(bad)
