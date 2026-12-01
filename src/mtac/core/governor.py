"""Policy governor: the only authority that may emit gate.passed / gate.failed (MT-CP §3; engine_forbidden
gate_authority). SEC-12 approval binding (ADV-04 mid-run scope change, ADV-16 post-QA mutation):

- an approval is bound to the run, the run's frozen contract hash, the exact candidate SHA, the policy hash and an
  expiry; it is recorded only for an active run and never already expired;
- the gate passes only with an unexpired approval matching all of these; a changed candidate, policy or contract
  (scope) cannot reuse an earlier approval: it fails with a specific reason and needs a new human approval.

WP-03 checks approval binding only. Verification evidence, review and security results join the decision in
WP-P03-09; until then gate.passed here is a contract demonstration on synthetic runs, not a G03 acceptance.
"""
from mtac.communication.codec import parse_timestamp
from mtac.core.errors import Rejected
from mtac.ports.messages import ContractError, ErrorClass, Role
from mtac.ports.store import ApprovalRecord


def grant_approval(tx, command, now, approval_id):
    run = tx.get_run(command.project_id, command.run_id)
    if run is None:
        raise Rejected('run.unknown', ErrorClass.FATAL, 'Unknown run.')
    if not run.active:
        raise Rejected('run.not_active', ErrorClass.BLOCKED, 'The run has ended.')
    expires = parse_timestamp(command.payload['expires_at'])
    if expires <= now:
        raise Rejected('approval.expired', ErrorClass.FATAL, 'The approval is already expired.')
    approval = ApprovalRecord(approval_id, run.project_id, run.run_id, run.contract_hash,
                              command.payload['candidate_sha'], command.payload['policy_hash'], expires,
                              command.caller.principal, now)
    tx.add_approval(approval)
    return approval


def gate_reason(run, approvals, candidate_sha, policy_hash, now):
    """None when the gate may pass; otherwise a stable reason code."""
    if run is None:
        return 'run.unknown'
    if not run.active:
        return 'run.not_active'
    bound = [a for a in approvals if a.contract_hash == run.contract_hash]
    if not bound and approvals:
        return 'approval.scope_changed'
    exact = [a for a in bound if a.candidate_sha == candidate_sha and a.policy_hash == policy_hash]
    if not exact:
        if any(a.candidate_sha == candidate_sha for a in bound):
            return 'approval.policy_mismatch'
        if bound:
            return 'approval.candidate_mismatch'
        return 'approval.missing'
    if not any(a.expires_at > now for a in exact):
        return 'approval.expired'
    return None


class Governor:
    def __init__(self, facade, store, clock, identity):
        if not identity.has(Role.POLICY_GOVERNOR):
            raise ContractError('governor_identity_required', 'identity')
        self._facade, self._store, self._clock, self._identity = facade, store, clock, identity

    def decide_gate(self, project_id, run_id, candidate_sha, policy_hash, evidence_ref, correlation_id):
        """Publish gate.passed or gate.failed for this exact candidate. Returns (passed, reason, sequence)."""
        now = self._clock()
        with self._store.read() as r:
            reason = gate_reason(r.get_run(project_id, run_id), r.approvals(project_id, run_id), candidate_sha,
                                 policy_hash, now)
        if reason is None:
            seq = self._facade.publish(self._identity, 'gate.passed', project_id, run_id,
                                       {'candidate_sha': candidate_sha, 'policy_hash': policy_hash,
                                        'evidence_ref': evidence_ref}, correlation_id)
            return True, None, seq
        seq = self._facade.publish(self._identity, 'gate.failed', project_id, run_id,
                                   {'candidate_sha': candidate_sha, 'policy_hash': policy_hash, 'reason': reason},
                                   correlation_id)
        return False, reason, seq
