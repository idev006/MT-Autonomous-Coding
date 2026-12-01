"""Policy governor: the only authority that may emit gate.passed / gate.failed (MT-CP §3; engine_forbidden
gate_authority). SEC-12 approval binding (ADV-04 mid-run scope change, ADV-16 post-QA mutation):

- an approval is bound to the run, the run's frozen contract hash, the exact candidate SHA, the policy hash and an
  expiry; it is recorded only for an active run and never already expired;
- the gate passes only with an unexpired approval matching all of these; a changed candidate, policy or contract
  (scope) cannot reuse an earlier approval: it fails with a specific reason and needs a new human approval.

WP-P03-09 adds verification evidence (QA-01): the gate also needs the LATEST durable `test.completed` event of this
run for this exact candidate, published by the trusted verifier (topic authority), with status PASSED, the run's
contract hash and the acceptance suite hash the contract froze, while that suite is still the active one. A later
FAILED/INVALID result for the same candidate wins over an earlier PASS. `gate.passed` names that verification as its
evidence; no caller-supplied evidence reference is accepted. Review and security results join in later phases.
"""
from mtac.communication.codec import parse_timestamp
from mtac.domain.manifest import ManifestKind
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


def verification_reason(run, contract, active_suite_hash, completed, candidate_sha):
    """None when the latest verification of this candidate in this run passed against the frozen, still active
    suite; otherwise a stable reason. `completed`: test.completed payloads of the run, oldest first."""
    mine = [p for p in completed if p['candidate_sha'] == candidate_sha]
    if not mine:
        return 'verification.missing'
    last = mine[-1]
    if contract is None or last['contract_hash'] != run.contract_hash or             last['suite_hash'] != contract.acceptance_manifest_hash or active_suite_hash != last['suite_hash']:
        return 'verification.stale'
    if last['status'] != 'PASSED':
        return 'verification.not_passed'
    return None


def _completed(r, project_id, run_id):
    stream, after, out = 'project:' + project_id, 0, []       # facade.stream_of (no import cycle)
    while True:
        batch = r.events_after(stream, after, 1000)
        out += [e for e in batch if e.topic == 'test.completed' and e.run_id == run_id]
        if len(batch) < 1000:
            return out
        after = batch[-1].sequence


class Governor:
    def __init__(self, facade, store, clock, identity):
        if not identity.has(Role.POLICY_GOVERNOR):
            raise ContractError('governor_identity_required', 'identity')
        self._facade, self._store, self._clock, self._identity = facade, store, clock, identity

    def decide_gate(self, project_id, run_id, candidate_sha, policy_hash, correlation_id):
        """Publish gate.passed or gate.failed for this exact candidate. Returns (passed, reason, sequence)."""
        now = self._clock()
        evidence_ref = None
        with self._store.read() as r:
            run = r.get_run(project_id, run_id)
            reason = gate_reason(run, r.approvals(project_id, run_id), candidate_sha, policy_hash, now)
            if reason is None:
                events = _completed(r, project_id, run_id)
                suite = r.active_manifest(project_id, ManifestKind.ACCEPTANCE)
                reason = verification_reason(run, r.contract(run.contract_hash), suite.hash if suite else None,
                                             [e.payload for e in events], candidate_sha)
                if reason is None:
                    evidence_ref = 'verification:' + [e for e in events if e.payload['candidate_sha'] ==
                                                      candidate_sha][-1].payload['verification_id']
        if reason is None:
            seq = self._facade.publish(self._identity, 'gate.passed', project_id, run_id,
                                       {'candidate_sha': candidate_sha, 'policy_hash': policy_hash,
                                        'evidence_ref': evidence_ref}, correlation_id)
            return True, None, seq
        seq = self._facade.publish(self._identity, 'gate.failed', project_id, run_id,
                                   {'candidate_sha': candidate_sha, 'policy_hash': policy_hash, 'reason': reason},
                                   correlation_id)
        return False, reason, seq
