"""Attempt runner: one brief-to-verified-candidate attempt (WP-P03-10 vertical slice; blueprint §7, §8; G03).

For an active run, under its frozen contract, the runner does these steps in order. Each one fails closed:
1. **prepare** a fresh attempt workspace: a plain checkout of the contract's exact base commit, with no Git
   metadata (VcsPort);
2. **run the provider** through the AI gateway. The gateway enforces the frozen provider, the required
   capabilities, no paid spend, stop on the first 401 or on quota, the deadline and cancellation. The agent may
   write only its workspace;
3. **capture** the candidate from the trusted side (write-once ref; junctions and planted `.git` refused). This
   happens only if the provider COMPLETED. The runner publishes the durable `candidate.created` event under the
   trusted-capture identity;
4. **verify** the exact candidate with the protected oracle (TrustedVerifier, WP-P03-09). This publishes
   `test.completed`.

The provider's own report (its messages, its exit code) is never accepted as evidence. Only the captured
candidate and the trusted verifier's observations count. Approval and the gate stay with the owner and the
governor.
"""
from dataclasses import dataclass
from datetime import timedelta

from mtac.ports.messages import ContractError, Role
from mtac.ports.provider import Budget, Capability, DataClass, ProviderRequest, ProviderStatus

REQUIRED = (Capability.CODING_AGENT, Capability.SANDBOX, Capability.CANCELLATION)
MAX_ATTEMPT_SECONDS = 900                     # MAC-APP-013: at most 15 minutes per live run


@dataclass(frozen=True)
class AttemptOutcome:
    attempt_id: str
    reason: str                       # 'verified' or a stable reason why the attempt stopped earlier
    provider: object = None           # GatewayOutcome
    candidate: object = None          # Candidate
    verification: object = None       # VerificationOutcome
    candidate_sequence: int = None    # stream sequence of candidate.created


class AttemptRunner:
    def __init__(self, facade, store, gateway, vcs, verifier, identity, clock):
        if not identity.has(Role.TRUSTED_CAPTURE):
            raise ContractError('capture_identity_required', 'identity')
        self._facade, self._store, self._gateway, self._vcs = facade, store, gateway, vcs
        self._verifier, self._identity, self._clock = verifier, identity, clock

    def run(self, project_id, run_id, attempt_id, task, oracle_root, oracle_base, token, correlation_id,
            max_seconds=MAX_ATTEMPT_SECONDS, verify_seconds=300):
        with self._store.read() as r:
            run = r.get_run(project_id, run_id)
            contract = r.contract(run.contract_hash) if run is not None else None
        if run is None or contract is None:
            raise ContractError('run.unknown', run_id)
        if not run.active:
            raise ContractError('run.not_active', run_id)
        if 'workspace.write' not in contract.permitted_actions:
            raise ContractError('action_not_permitted', 'workspace.write')
        seconds = min(max_seconds, contract.max_runtime_seconds, MAX_ATTEMPT_SECONDS)
        workspace = self._vcs.prepare(project_id, attempt_id, contract.base_commit)
        now = self._clock()
        request = ProviderRequest(attempt_id, task, ('workspace.write',), min(now + timedelta(seconds=seconds),
                                                                              contract.deadline),
                                  DataClass.INTERNAL, Budget(seconds, 1, False))
        provider = self._gateway.run(contract, run_id, request, workspace.path, REQUIRED, token, correlation_id)
        if provider.result.status is not ProviderStatus.COMPLETED:
            return AttemptOutcome(attempt_id, 'provider.' + provider.result.status.value.lower(), provider)
        try:
            candidate = self._vcs.capture(workspace, run_id, self._clock())
        except ContractError as exc:
            return AttemptOutcome(attempt_id, exc.reason if exc.reason.startswith('candidate')
                                  else 'candidate.' + exc.reason, provider)
        seq = self._facade.publish(self._identity, 'candidate.created', project_id, run_id, {
            'attempt_id': attempt_id, 'candidate_sha': candidate.commit, 'base_commit': candidate.base_commit,
            'tree': candidate.tree, 'changed_files': len(candidate.changes)}, correlation_id)
        verification = self._verifier.verify(candidate, 'ver-' + attempt_id, oracle_root, oracle_base,
                                             verify_seconds, token, correlation_id)
        return AttemptOutcome(attempt_id, 'verified', provider, candidate, verification, seq)
