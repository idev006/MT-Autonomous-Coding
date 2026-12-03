"""HG-02 requirement baseline (blueprint §6 S10 "baseline, approval"; §7 frozen run contract; TRACE-01).

Freezing a baseline is the owner's HG-02 act. It binds, by exact hash, the intent model, the approved BRD version, the
approved PRD version and every requirement the PRD scopes (each implementation-eligible at that moment). It needs the
interview's readiness report (business outcome answered, no open Q0/Q1, no unresolved conflict, every live
requirement approved). The baselines of a project form an ordered, append-only history. Reopening (HG-08, change
control) appends a reopen entry: from then on the project has no active baseline until a new one is frozen.

A run contract is admitted only against the active baseline (`contract_findings`): its intent hash must be the
baseline's, and every requirement it freezes must be one the baseline names, at the same version and content hash.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone

from mtac.domain.business import approved as brd_approved
from mtac.domain.common import (Actor, DomainError, HEX64, canonical_hash, check_aware, check_id, check_ref,
                                check_text, require_owner)
from mtac.domain.contract import RequirementRef
from mtac.domain.interview import BaselineReport
from mtac.domain.product import DocRef, approved as prd_approved
from mtac.domain.requirement import implementation_eligible


def _seq(value):
    if type(value) is not int or value < 1:
        raise DomainError('invalid_sequence', 'baseline.seq')


@dataclass(frozen=True)
class RequirementBaseline:
    project_id: str
    seq: int
    intent_hash: str
    brd: DocRef
    prd: DocRef
    requirements: tuple              # RequirementRef, sorted by id
    approval_ref: str
    approver_id: str
    frozen_at: datetime
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'baseline.project_id')
        _seq(self.seq)
        if not isinstance(self.intent_hash, str) or not HEX64.match(self.intent_hash):
            raise DomainError('invalid_hash', 'baseline.intent_hash')
        if not isinstance(self.brd, DocRef) or not isinstance(self.prd, DocRef):
            raise DomainError('doc_ref_required', 'baseline')
        if not isinstance(self.requirements, tuple) or not self.requirements or \
                not all(isinstance(r, RequirementRef) for r in self.requirements):
            raise DomainError('requirements_required', 'baseline.requirements')
        ids = [r.requirement_id for r in self.requirements]
        if len(set(ids)) != len(ids):
            raise DomainError('duplicate_requirement', 'baseline.requirements')
        object.__setattr__(self, 'requirements', tuple(sorted(self.requirements, key=lambda r: r.requirement_id)))
        check_ref(self.approval_ref, 'baseline.approval_ref')
        check_ref(self.approver_id, 'baseline.approver_id')
        check_aware(self.frozen_at, 'baseline.frozen_at')
        object.__setattr__(self, 'content_hash', canonical_hash(baseline_canonical(self)))


@dataclass(frozen=True)
class BaselineReopen:
    project_id: str
    seq: int
    reopens: int                     # the seq of the baseline it ends
    change_ref: str                  # the HG-08 change request decision
    approver_id: str
    reason: str
    at: datetime
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'reopen.project_id')
        _seq(self.seq)
        if type(self.reopens) is not int or not 1 <= self.reopens < self.seq:
            raise DomainError('invalid_sequence', 'reopen.reopens')
        check_ref(self.change_ref, 'reopen.change_ref')
        check_ref(self.approver_id, 'reopen.approver_id')
        check_text(self.reason, 'reopen.reason', 2000)
        check_aware(self.at, 'reopen.at')
        object.__setattr__(self, 'content_hash', canonical_hash(reopen_canonical(self)))


def active(history):
    """The active baseline of an ordered history, or None (no baseline yet, or the last entry is a reopen)."""
    return history[-1] if history and isinstance(history[-1], RequirementBaseline) else None


def transition_report(history, project_id):
    """The report the HG-02 project transition (DISCOVERY -> DESIGN, `project.transition`) takes: ready only while
    this project has an active frozen baseline."""
    current = active(history)
    if current is None:
        return BaselineReport(False, ('no_active_baseline',))
    if current.project_id != project_id:
        return BaselineReport(False, ('cross_project',))
    return BaselineReport(True, ())


def freeze(model, brd, prd, requirements, readiness, now, *, history, actor, ref):
    """HG-02: the owner freezes the baseline. Everything it binds must be approved and consistent right now."""
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    require_owner(actor, 'HG-02')
    check_ref(ref, 'approval_ref')
    check_aware(now, 'now')
    project = prd.project_id
    if not (model.project_id == brd.project_id == project):
        raise DomainError('cross_project', 'baseline')
    if active(history) is not None:
        raise DomainError('baseline_active', 'HG-08')               # change control reopens before a new freeze
    if readiness is None or not readiness.ready:
        raise DomainError('baseline_not_ready', (readiness.reasons[0] if readiness and readiness.reasons
                                                 else 'readiness'))
    if not brd_approved(brd, model):
        raise DomainError('brd_not_approved', 'baseline')
    if not prd_approved(prd, brd, model, requirements, now):
        raise DomainError('prd_not_approved', 'baseline')
    by_id = {r.id: r for r in requirements if r.project_id == project}
    refs = []
    for rid in sorted(prd.scoped_requirements):
        req = by_id[rid]                                            # prd_approved has checked each one exists
        if not implementation_eligible(req, now):                   # pragma: no cover - prd_approved checks it
            raise DomainError('requirement_not_approved', rid)
        refs.append(RequirementRef(req.id, req.version, req.content_hash))
    return RequirementBaseline(project, len(history) + 1, model.content_hash,
                               DocRef(brd.id, brd.version, brd.content_hash),
                               DocRef(prd.id, prd.version, prd.content_hash), tuple(refs), ref, actor.id, now)


def reopen(history, now, *, actor, change_ref, reason):
    """HG-08: the owner reopens the active baseline for a governed change."""
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    require_owner(actor, 'HG-08')
    current = active(history)
    if current is None:
        raise DomainError('no_active_baseline', 'HG-08')
    return BaselineReopen(current.project_id, len(history) + 1, current.seq, change_ref, actor.id, reason, now)


def contract_findings(contract, baseline):
    """TRACE-01: () when the contract is within the active baseline; else (subject, reason) findings."""
    if baseline is None:
        return (('baseline', 'no_active_baseline'),)
    if baseline.project_id != contract.project_id:
        return (('baseline', 'cross_project'),)
    found = []
    if contract.intent_hash != baseline.intent_hash:
        found.append(('contract', 'intent_changed'))
    frozen = set(baseline.requirements)
    for ref in contract.requirements:
        if ref not in frozen:
            found.append((ref.requirement_id, 'outside_baseline'))
    return tuple(found)


def _ts(dt):
    return dt.astimezone(timezone.utc).isoformat()


def baseline_canonical(b):
    return {'kind': 'FREEZE', 'project_id': b.project_id, 'seq': b.seq, 'intent_hash': b.intent_hash,
            'brd': [b.brd.id, b.brd.version, b.brd.content_hash], 'prd': [b.prd.id, b.prd.version, b.prd.content_hash],
            'requirements': [[r.requirement_id, r.version, r.content_hash] for r in b.requirements],
            'approval_ref': b.approval_ref, 'approver_id': b.approver_id, 'frozen_at': _ts(b.frozen_at)}


def reopen_canonical(r):
    return {'kind': 'REOPEN', 'project_id': r.project_id, 'seq': r.seq, 'reopens': r.reopens,
            'change_ref': r.change_ref, 'approver_id': r.approver_id, 'reason': r.reason, 'at': _ts(r.at)}


def entry_canonical(entry):
    if isinstance(entry, RequirementBaseline):
        return baseline_canonical(entry)
    if isinstance(entry, BaselineReopen):
        return reopen_canonical(entry)
    raise DomainError('not_a_baseline_entry', 'baseline')


def entry_from_canonical(data):
    try:
        if data['kind'] == 'FREEZE':
            return RequirementBaseline(
                data['project_id'], data['seq'], data['intent_hash'], DocRef(*data['brd']), DocRef(*data['prd']),
                tuple(RequirementRef(*r) for r in data['requirements']), data['approval_ref'], data['approver_id'],
                datetime.fromisoformat(data['frozen_at']))
        if data['kind'] == 'REOPEN':
            return BaselineReopen(data['project_id'], data['seq'], data['reopens'], data['change_ref'],
                                  data['approver_id'], data['reason'], datetime.fromisoformat(data['at']))
    except (KeyError, TypeError, ValueError):
        pass
    raise DomainError('malformed_baseline', 'baseline')
