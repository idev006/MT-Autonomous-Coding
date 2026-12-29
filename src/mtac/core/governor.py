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
evidence; no caller-supplied evidence reference is accepted.

WP-P07-05 (QA-02, TD-016 rev 2) makes the gate mandatory over approval record, security, journal chain and the
evidence manifest; see `decide_gate`.
"""
from mtac.communication.codec import parse_timestamp
from mtac.domain.chain import verify_chain
from mtac.domain.evidence import EvidenceManifest, binding_findings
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
    if last.get('scope', 'FULL') != 'FULL':           # TD-006 rev 3: the G03 gate needs a full-suite result;
        return 'verification.scope_mismatch'           # v1 events (no scope) are FULL (C3)
    if last['status'] != 'PASSED':
        return 'verification.not_passed'
    return None


def task_verification_reason(run, contract, active_suite_hash, completed, candidate_sha, task_id, set_sha256):
    """TD-007 N1: None when the LATEST result for this candidate (any scope) is a TASK-scope PASS for exactly this
    task and cumulative set hash, against the frozen, still active suite. A later FULL FAILED therefore overrides an
    earlier TASK PASS."""
    mine = [p for p in completed if p['candidate_sha'] == candidate_sha]
    if not mine:
        return 'verification.missing'
    last = mine[-1]
    if contract is None or last['contract_hash'] != run.contract_hash or \
            last['suite_hash'] != contract.acceptance_manifest_hash or active_suite_hash != last['suite_hash']:
        return 'verification.stale'
    if last['status'] != 'PASSED':
        return 'verification.not_passed'
    if last.get('scope') != 'TASK' or last.get('task_id') != task_id or \
            last.get('expected_set_sha256') != set_sha256:
        return 'verification.scope_mismatch'
    return None


def _run_events(r, project_id, run_id):
    """One scan of the project stream: (run.started sequence or None, this run's test.completed, approval.granted
    and candidate.created events, and the security.policy_violation events after the run started). Only rows at or
    after the run's FIRST `run.started` count (review MAJOR-A): that is the range the gate's chain check covers, so a
    row edited below it cannot pose as this run's evidence."""
    stream, after = 'project:' + project_id, 0       # facade.stream_of (no import cycle)
    start, completed, granted, created, violations = None, [], [], [], []
    while True:
        batch = r.events_after(stream, after, 1000)
        for e in batch:
            if start is None:
                if e.topic == 'run.started' and e.run_id == run_id:
                    start = e.sequence
                continue
            if e.topic == 'security.policy_violation':  # MAJOR-4: project-scoped, since this run started
                violations.append(e)
            elif e.run_id == run_id:
                {'test.completed': completed, 'approval.granted': granted,
                 'candidate.created': created}.get(e.topic, []).append(e)
        if len(batch) < 1000:
            return start, completed, granted, created, violations
        after = batch[-1].sequence


def _expiry(payload):
    try:
        return parse_timestamp(payload.get('expires_at'))
    except Exception:
        return None


def approval_recorded(approvals, granted, candidate_sha, policy_hash, now):
    """TD-016 item 4.1 (review MAJOR-8): an unexpired approval row used by the gate must match its chained
    `approval.granted` event (id, candidate, policy, expiry). None, or 'approval.unrecorded'."""
    events = {e.payload.get('approval_id'): e.payload for e in granted}   # .get: a tampered row is a mismatch
    for a in approvals:
        if a.candidate_sha == candidate_sha and a.policy_hash == policy_hash and a.expires_at > now:
            p = events.get(a.approval_id)
            if p is not None and p.get('candidate_sha') == a.candidate_sha and \
                    p.get('policy_hash') == a.policy_hash and _expiry(p) == a.expires_at:
                return None
    return 'approval.unrecorded'


class Governor:
    def __init__(self, facade, store, clock, identity, seal_hash=None):
        """`seal_hash()` returns the active runtime seal's hash for the manifest (TD-017), or is None."""
        if not identity.has(Role.POLICY_GOVERNOR):
            raise ContractError('governor_identity_required', 'identity')
        self._facade, self._store, self._clock, self._identity = facade, store, clock, identity
        self._seal_hash = seal_hash

    def decide_gate(self, project_id, run_id, candidate_sha, policy_hash, correlation_id, task=None, tx=None):
        """Publish gate.passed or gate.failed for this exact candidate. Returns (passed, reason, sequence).
        `task` = (task_id, expected_set_sha256) decides a P06 task gate (TD-007 N1) instead of the full-suite one.
        `tx`: read and publish inside the caller's write transaction, so the decision commits with the task outcome.

        Mandatory gate (QA-02, TD-016 rev 2 item 4), in order: approval binding; the approval used is recorded by
        its chained event; verification; security clear (no policy violation in the project stream since this run
        started); journal chain intact from this run's first event (TD-013 item 3); evidence manifest binds. A pass
        persists the manifest and publishes `evidence.recorded`, then `gate.passed`, in the same transaction."""
        if tx is None:
            with self._store.transaction() as work:
                return self.decide_gate(project_id, run_id, candidate_sha, policy_hash, correlation_id, task, work)
        now = self._clock()
        r = tx
        run = r.get_run(project_id, run_id)
        approvals = r.approvals(project_id, run_id)
        reason = gate_reason(run, approvals, candidate_sha, policy_hash, now)
        manifest = None
        if reason is None:
            start, events, granted, created, violations = _run_events(r, project_id, run_id)
            # a run with no run.started in its stream has no verifiable evidence range (MAJOR-A)
            reason = 'evidence.chain_broken' if start is None else \
                approval_recorded(approvals, granted, candidate_sha, policy_hash, now)
            contract = r.contract(run.contract_hash)
            suite = r.active_manifest(project_id, ManifestKind.ACCEPTANCE)
            if reason is None:
                args = (run, contract, suite.hash if suite else None, [e.payload for e in events], candidate_sha)
                reason = verification_reason(*args) if task is None else task_verification_reason(*args, *task)
            if reason is None and violations:
                reason = 'security.open_violation'
            if reason is None:
                stream = 'project:' + project_id
                first = start
                if verify_chain(r.chain_rows(stream, first), r.last_sequence(stream), r.chain_anchor(stream, first - 1),
                                first):
                    reason = 'evidence.chain_broken'
            if reason is None:
                verification = [e for e in events if e.payload['candidate_sha'] == candidate_sha][-1].payload
                manifest, findings = self._manifest(r, project_id, run_id, run, contract, candidate_sha,
                                                    verification, created, task)
                if findings:
                    reason = 'evidence.binding'
        if reason is None:
            r.put_evidence_manifest(manifest.manifest_hash, project_id, run_id, manifest.canonical(), now)
            self._facade.publish(self._identity, 'evidence.recorded', project_id, run_id,
                                 {'manifest_hash': manifest.manifest_hash, 'candidate_sha': candidate_sha,
                                  'verification_id': manifest.verification_id, 'chain_seq': manifest.chain_seq,
                                  'chain_head': manifest.chain_head}, correlation_id, tx=tx)
            seq = self._facade.publish(self._identity, 'gate.passed', project_id, run_id,
                                       {'candidate_sha': candidate_sha, 'policy_hash': policy_hash,
                                        'evidence_ref': 'verification:' + manifest.verification_id},
                                       correlation_id, tx=tx)
            return True, None, seq
        seq = self._facade.publish(self._identity, 'gate.failed', project_id, run_id,
                                   {'candidate_sha': candidate_sha, 'policy_hash': policy_hash, 'reason': reason},
                                   correlation_id, tx=tx)
        return False, reason, seq

    def _manifest(self, r, project_id, run_id, run, contract, candidate_sha, v, created, task):
        """TD-016 items 1 and 3: the manifest and its binding findings."""
        mine = [e.payload for e in created if e.payload['candidate_sha'] == candidate_sha]
        scope = 'FULL' if task is None else 'TASK'
        findings = binding_findings(scope, v, candidate_sha, run.contract_hash, contract.acceptance_manifest_hash,
                                    [p['tree'] for p in mine])
        stream = 'project:' + project_id
        head_seq = r.last_sequence(stream)
        manifest = EvidenceManifest(
            project_id=project_id, run_id=run_id, task_id=None if task is None else task[0], scope=scope,
            requirements=tuple((q.requirement_id, q.version, q.content_hash) for q in contract.requirements),
            base_commit=mine[-1]['base_commit'] if mine else None, base_tree=None, candidate_sha=candidate_sha,
            candidate_tree=mine[-1]['tree'] if mine else None, contract_hash=run.contract_hash,
            suite_hash=v['suite_hash'], policy_hash=contract.policy_manifest_hash, config_hash=contract.config_hash,
            environment_sha256=v.get('environment_sha256'), collector_sha256=v.get('collector_sha256'),
            python_version=v.get('python_version'), platform=v.get('platform'),
            expected_set_sha256=v.get('expected_set_sha256'), verification_id=v['verification_id'],
            exit_code=v.get('exit_code'),
            counts=tuple(v.get(k) for k in ('expected', 'reported', 'passed', 'failed', 'errors', 'skipped', 'other')),
            report_sha256=v.get('report_sha256'), output_sha256=v.get('output_sha256'),
            runtime_seal_sha256=self._seal_hash() if self._seal_hash else None,
            chain_seq=head_seq, chain_head=r.chain_anchor(stream, head_seq), gate='PASSED')
        return manifest, findings

    def decide_task_gate(self, project_id, run_id, task_id, candidate_sha, set_sha256, policy_hash, correlation_id,
                         tx=None):
        """TD-007 N1: the task gate. Same approval binding as `decide_gate`; the evidence must be the latest result for
        the candidate and a TASK-scope PASS for this task and set hash. `gate.passed` keeps its schema; its evidence
        reference names the v2 `test.completed`, which carries the scope (N2)."""
        return self.decide_gate(project_id, run_id, candidate_sha, policy_hash, correlation_id,
                                task=(task_id, set_sha256), tx=tx)
