"""Requirement states, versions and approval binding (blueprint §5 states, §6 HG-02, DOC-006).

- Only APPROVED requirements whose approval is bound to the *current* version and content hash,
  and not expired, are eligible for implementation.
- A material change creates a new version and revokes approval (§6 "revoke on material changes").
- Confirmation, approval, deferral, rejection, reopening and conflict resolution are owner actions.
specs/v060 lists the requirement lifecycle as unresolved; edges are derived (docs/discovery/P02_STATE_MODEL.md).
"""
from dataclasses import dataclass, field, replace
from enum import Enum

from mtac.domain.common import (Actor, ActorKind, DomainError, canonical_hash, check_aware, check_id, check_ref,
                                check_revision, check_same_project, check_text, require_owner)
from mtac.domain.intent import IntentKind


class RequirementState(Enum):
    CAPTURED = 'CAPTURED'
    INFERRED = 'INFERRED'
    ASSUMED = 'ASSUMED'
    RESEARCH_REQUIRED = 'RESEARCH_REQUIRED'
    DECISION_REQUIRED = 'DECISION_REQUIRED'
    CONFLICTED = 'CONFLICTED'
    CONFIRMED = 'CONFIRMED'
    APPROVED = 'APPROVED'
    DEFERRED = 'DEFERRED'
    REJECTED = 'REJECTED'
    SUPERSEDED = 'SUPERSEDED'


R = RequirementState
ORIGINS = (R.CAPTURED, R.INFERRED, R.ASSUMED)
OPEN = ORIGINS + (R.RESEARCH_REQUIRED, R.DECISION_REQUIRED)
TERMINAL = (R.REJECTED, R.SUPERSEDED)
EDGES = {
    **{s: {R.RESEARCH_REQUIRED, R.DECISION_REQUIRED, R.CONFIRMED, R.CONFLICTED, R.DEFERRED, R.REJECTED}
       for s in OPEN},
    R.CONFIRMED: {R.APPROVED, R.CONFLICTED, R.DEFERRED, R.REJECTED, R.DECISION_REQUIRED},
    R.APPROVED: {R.CONFLICTED, R.SUPERSEDED, R.DEFERRED},
    R.CONFLICTED: {R.DECISION_REQUIRED, R.REJECTED, R.SUPERSEDED},
    R.DEFERRED: {R.CAPTURED, R.REJECTED},
    R.REJECTED: set(),
    R.SUPERSEDED: set(),
}
OWNER_TARGETS = {R.CONFIRMED, R.APPROVED, R.DEFERRED, R.REJECTED, R.SUPERSEDED}


@dataclass(frozen=True)
class Approval:
    ref: str
    approver_id: str
    project_id: str
    requirement_id: str
    version: int
    content_hash: str
    expires_at: object = None        # aware datetime or None


@dataclass(frozen=True)
class Requirement:
    project_id: str
    id: str
    statement: str
    intent_ids: tuple
    state: RequirementState
    version: int = 1
    revision: int = 0
    confirmation_ref: str = None
    approval: Approval = None
    conflict_ids: tuple = ()
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'requirement.project_id')
        check_id(self.id, 'requirement.id')
        check_text(self.statement, 'requirement.statement', 8000)
        if not isinstance(self.intent_ids, tuple) or not self.intent_ids:
            raise DomainError('requirement_needs_intent_trace', 'requirement.intent_ids')
        for i in self.intent_ids:
            check_id(i, 'requirement.intent_ids')
        if not isinstance(self.state, RequirementState):
            raise DomainError('invalid_state', 'requirement.state')
        object.__setattr__(self, 'content_hash',
                           canonical_hash({'statement': self.statement, 'intent_ids': sorted(self.intent_ids)}))


@dataclass(frozen=True)
class RequirementStateChanged:
    project_id: str
    requirement_id: str
    version: int
    from_state: RequirementState
    to_state: RequirementState
    revision: int
    actor_id: str
    ref: str = None


def from_intent(project_id, requirement_id, statement, items):
    """Create a requirement traced to intent items; its origin state follows the weakest item."""
    if not items:
        raise DomainError('requirement_needs_intent_trace', 'requirement.intent_ids')
    for it in items:
        check_same_project(it.project_id, project_id, 'intent')
    kinds = {it.kind for it in items}
    state = R.ASSUMED if IntentKind.ASSUMED in kinds else R.INFERRED if IntentKind.INFERRED in kinds else R.CAPTURED
    return Requirement(project_id, requirement_id, statement, tuple(it.id for it in items), state)


def transition(req, to, *, actor, expected_revision, ref=None, conflict_id=None, expires_at=None):
    check_revision(req.revision, expected_revision)
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    if to not in EDGES.get(req.state, set()):
        raise DomainError('undeclared_transition', req.state.value + '->' + getattr(to, 'value', str(to)))
    if to in OWNER_TARGETS or req.state in (R.CONFLICTED, R.DEFERRED):
        require_owner(actor, to.value)          # leaving CONFLICTED/DEFERRED is an owner decision too
        check_ref(ref, 'decision_ref')
    # An approval exists only while APPROVED; a confirmation only while CONFIRMED/APPROVED.
    changes = {'state': to, 'revision': req.revision + 1, 'approval': None,
               'confirmation_ref': req.confirmation_ref if to is R.APPROVED else None}
    if to is R.CONFLICTED:
        if actor.kind is ActorKind.AGENT:
            raise DomainError('conflict_marking_is_system_or_owner', 'actor')
        check_id(conflict_id, 'conflict_id')
        changes['conflict_ids'] = tuple(sorted(set(req.conflict_ids) | {conflict_id}))
    if req.state is R.CONFLICTED:
        changes['conflict_ids'] = ()
    if to is R.CONFIRMED:
        changes['confirmation_ref'] = ref
    if to is R.APPROVED:
        if req.confirmation_ref is None:
            raise DomainError('confirmation_required', 'requirement')
        if expires_at is not None:
            check_aware(expires_at, 'approval.expires_at')
        changes['approval'] = Approval(ref, actor.id, req.project_id, req.id, req.version, req.content_hash,
                                       expires_at)
    new = replace(req, **changes)
    return new, RequirementStateChanged(req.project_id, req.id, req.version, req.state, to, new.revision,
                                        actor.id, ref)


def revise(req, *, statement, intent_ids, actor, expected_revision):
    """Material change: new version, back to CAPTURED, confirmation and approval revoked."""
    check_revision(req.revision, expected_revision)
    if req.state in TERMINAL:
        raise DomainError('terminal_requirement', req.state.value)
    if req.state is R.CONFLICTED:
        raise DomainError('resolve_conflict_first', 'requirement')
    if not isinstance(actor, Actor) or actor.kind is ActorKind.SYSTEM:
        raise DomainError('owner_or_agent_required', 'actor')
    new = replace(req, statement=statement, intent_ids=tuple(intent_ids), version=req.version + 1,
                  revision=req.revision + 1, state=R.CAPTURED, confirmation_ref=None, approval=None)
    return new, RequirementStateChanged(req.project_id, req.id, new.version, req.state, R.CAPTURED, new.revision,
                                        actor.id, None)


def implementation_eligible(req, now):
    """Only APPROVED, with approval bound to this exact version/hash and unexpired (§5, §6)."""
    check_aware(now, 'now')
    a = req.approval
    return (req.state is R.APPROVED and a is not None and a.project_id == req.project_id
            and a.requirement_id == req.id and a.version == req.version and a.content_hash == req.content_hash
            and (a.expires_at is None or now < a.expires_at))


def research_eligible(req):
    """Isolated research may proceed on live requirements, including ASSUMED ones (§5); it is not
    implementation. Conflicted, deferred, rejected and superseded requirements are excluded."""
    return req.state not in (R.CONFLICTED, R.DEFERRED) + TERMINAL
