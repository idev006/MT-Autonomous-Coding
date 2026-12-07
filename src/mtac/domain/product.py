"""INT-06/INT-07 product definition (PRD; blueprint §6 S09 "PRD, scope/exclusions").

A PRD is a typed, project-scoped, versioned record derived from an *approved* BRD and the *approved* requirements:
- **Scope items** state what the product does. Each serves at least one BRD objective and realizes at least one
  approved requirement.
- **Exclusions** state what the product will not do, with a rationale. They are binding: a requirement an exclusion
  names cannot also be in scope, and later work that traces to an excluded requirement is refused (MAC-005, WP-04).

`blockers` makes the trace complete in both directions: every BRD objective is served by a scope item, and every
live requirement (not deferred, rejected or superseded) is either realized by a scope item or named by an exclusion.
The PRD names the BRD version and content hash it was derived from. Approval is the owner's, bound to this version and
content hash; any change of content makes a new version in DRAFT and drops the approval. An agent may draft and
revise, never approve.
"""
from dataclasses import dataclass, field, replace
from enum import Enum

from mtac.domain.business import approved as brd_approved
from mtac.domain.common import (Actor, ActorKind, DomainError, HEX64, canonical_hash, check_id, check_ref,
                                check_revision, check_text, require_owner)
from mtac.domain.requirement import RequirementState, implementation_eligible

INACTIVE = (RequirementState.DEFERRED, RequirementState.REJECTED, RequirementState.SUPERSEDED)


class PrdState(Enum):
    DRAFT = 'DRAFT'
    APPROVED = 'APPROVED'


def _ids(values, subject, required=True):
    if not isinstance(values, tuple) or (required and not values) or len(set(values)) != len(values):
        raise DomainError('invalid_trace', subject)
    for v in values:
        check_id(v, subject)
    return tuple(sorted(values))


@dataclass(frozen=True)
class DocRef:
    """An exact version of another record: its id, version and content hash."""
    id: str
    version: int
    content_hash: str

    def __post_init__(self):
        check_id(self.id, 'ref.id')
        if type(self.version) is not int or self.version < 1:
            raise DomainError('invalid_version', 'ref.version')
        if not isinstance(self.content_hash, str) or not HEX64.match(self.content_hash):
            raise DomainError('invalid_hash', 'ref.content_hash')


@dataclass(frozen=True)
class ScopeItem:
    id: str
    statement: str
    objective_ids: tuple
    requirement_ids: tuple

    def __post_init__(self):
        check_id(self.id, 'scope.id')
        check_text(self.statement, 'scope.statement', 2000)
        object.__setattr__(self, 'objective_ids', _ids(self.objective_ids, 'scope.objective_ids'))
        object.__setattr__(self, 'requirement_ids', _ids(self.requirement_ids, 'scope.requirement_ids'))


@dataclass(frozen=True)
class Exclusion:
    id: str
    statement: str
    rationale: str
    requirement_ids: tuple = ()      # requirements this exclusion keeps out of scope (may be empty)

    def __post_init__(self):
        check_id(self.id, 'exclusion.id')
        check_text(self.statement, 'exclusion.statement', 2000)
        check_text(self.rationale, 'exclusion.rationale', 2000)
        object.__setattr__(self, 'requirement_ids', _ids(self.requirement_ids, 'exclusion.requirement_ids', False))


@dataclass(frozen=True)
class PrdApproval:
    ref: str
    approver_id: str
    version: int
    content_hash: str


@dataclass(frozen=True)
class ProductDefinition:
    project_id: str
    id: str
    brd: DocRef                      # the approved BRD version this PRD was derived from
    scope: tuple
    exclusions: tuple = ()
    version: int = 1
    revision: int = 0
    state: PrdState = PrdState.DRAFT
    approval: PrdApproval = None
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'prd.project_id')
        check_id(self.id, 'prd.id')
        if not isinstance(self.brd, DocRef):
            raise DomainError('brd_ref_required', 'prd.brd')
        for name, kind in (('scope', ScopeItem), ('exclusions', Exclusion)):
            values = getattr(self, name)
            if not isinstance(values, tuple) or not all(isinstance(v, kind) for v in values):
                raise DomainError('invalid_section', 'prd.' + name)
            object.__setattr__(self, name, tuple(sorted(values, key=lambda e: e.id)))
        if not self.scope:
            raise DomainError('scope_required', 'prd.scope')
        ids = [e.id for e in self.scope + self.exclusions]
        if len(set(ids)) != len(ids):
            raise DomainError('duplicate_element', 'prd')
        if type(self.version) is not int or self.version < 1 or type(self.revision) is not int or self.revision < 0:
            raise DomainError('invalid_version', 'prd')
        if not isinstance(self.state, PrdState):
            raise DomainError('invalid_state', 'prd.state')
        if (self.state is PrdState.APPROVED) != (self.approval is not None):
            raise DomainError('approval_only_when_approved', 'prd.approval')
        object.__setattr__(self, 'content_hash', canonical_hash(self.canonical_content()))

    def canonical_content(self):
        return {'project_id': self.project_id, 'id': self.id,
                'brd': [self.brd.id, self.brd.version, self.brd.content_hash],
                'scope': [[s.id, s.statement, list(s.objective_ids), list(s.requirement_ids)] for s in self.scope],
                'exclusions': [[e.id, e.statement, e.rationale, list(e.requirement_ids)] for e in self.exclusions]}

    @property
    def excluded_requirements(self):
        return frozenset(r for e in self.exclusions for r in e.requirement_ids)

    @property
    def scoped_requirements(self):
        return frozenset(r for s in self.scope for r in s.requirement_ids)


def blockers(prd, brd, model, requirements, now):
    """() when the PRD may be approved; else sorted (subject, reason) findings.

    - the BRD must be the exact version the PRD names (`brd_changed`) and still approved (`brd_not_approved`);
    - scope items cite known BRD objectives (`unknown_objective`) and known, implementation-eligible requirements
      (`unknown_requirement`, `requirement_not_approved`);
    - an exclusion names known requirements (`unknown_requirement`); a requirement cannot be both in scope and
      excluded (`excluded_in_scope`);
    - every BRD objective is served by a scope item (`objective_not_served`); every live requirement is realized by
      a scope item or named by an exclusion (`requirement_not_placed`).
    """
    if brd.project_id != prd.project_id:
        return (('prd', 'cross_project'),)
    if (brd.id, brd.version, brd.content_hash) != (prd.brd.id, prd.brd.version, prd.brd.content_hash):
        return (('prd', 'brd_changed'),)
    found = []
    if not brd_approved(brd, model):
        found.append(('prd', 'brd_not_approved'))
    reqs = {r.id: r for r in requirements if r.project_id == prd.project_id}
    objectives = {o.id for o in brd.objectives}
    for s in prd.scope:
        for o in s.objective_ids:
            if o not in objectives:
                found.append((s.id, 'unknown_objective'))
        for r in s.requirement_ids:
            if r not in reqs:
                found.append((s.id, 'unknown_requirement'))
            elif not implementation_eligible(reqs[r], now):
                found.append((s.id, 'requirement_not_approved'))
            if r in prd.excluded_requirements:
                found.append((s.id, 'excluded_in_scope'))
    for e in prd.exclusions:
        for r in e.requirement_ids:
            if r not in reqs:
                found.append((e.id, 'unknown_requirement'))
    served = {o for s in prd.scope for o in s.objective_ids}
    for o in sorted(objectives - served):
        found.append((o, 'objective_not_served'))
    placed = prd.scoped_requirements | prd.excluded_requirements
    for r in sorted(reqs.values(), key=lambda q: q.id):
        if r.state not in INACTIVE and r.id not in placed:
            found.append((r.id, 'requirement_not_placed'))
    return tuple(sorted(set(found)))


def _actor(actor, owner_only=False):
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    if owner_only:
        require_owner(actor, 'prd')
    elif actor.kind is ActorKind.SYSTEM:
        raise DomainError('owner_or_agent_required', 'actor')


def revise(prd, *, actor, expected_revision, **changes):
    """A content change (owner or agent): new version in DRAFT, approval dropped."""
    _actor(actor)
    check_revision(prd.revision, expected_revision)
    if set(changes) - {'brd', 'scope', 'exclusions'}:
        raise DomainError('unknown_field', 'prd')
    new = replace(prd, **changes, version=prd.version + 1, revision=prd.revision + 1, state=PrdState.DRAFT,
                  approval=None)
    if new.content_hash == prd.content_hash:
        raise DomainError('no_change', 'prd')
    return new


def approve(prd, brd, model, requirements, now, *, actor, expected_revision, ref):
    """Owner approval, bound to this version and content hash; refused while any blocker remains."""
    _actor(actor, owner_only=True)
    check_revision(prd.revision, expected_revision)
    check_ref(ref, 'approval_ref')
    if prd.state is not PrdState.DRAFT:
        raise DomainError('prd_not_draft', 'prd.state')
    found = blockers(prd, brd, model, requirements, now)
    if found:
        raise DomainError('prd_blocked', found[0][1], findings=found)
    return replace(prd, state=PrdState.APPROVED, revision=prd.revision + 1,
                   approval=PrdApproval(ref, actor.id, prd.version, prd.content_hash))


def approved(prd, brd, model, requirements, now):
    a = prd.approval
    return (prd.state is PrdState.APPROVED and a is not None and a.version == prd.version
            and a.content_hash == prd.content_hash and not blockers(prd, brd, model, requirements, now))


def prd_canonical(prd):
    a = prd.approval
    return {**prd.canonical_content(), 'version': prd.version, 'revision': prd.revision, 'state': prd.state.value,
            'approval': None if a is None else [a.ref, a.approver_id, a.version, a.content_hash]}


def prd_from_canonical(data):
    try:
        a = data.get('approval')
        return ProductDefinition(
            data['project_id'], data['id'], DocRef(*data['brd']),
            tuple(ScopeItem(i, s, tuple(o), tuple(r)) for i, s, o, r in data['scope']),
            tuple(Exclusion(i, s, why, tuple(r)) for i, s, why, r in data['exclusions']),
            version=data['version'], revision=data['revision'], state=PrdState(data['state']),
            approval=None if a is None else PrdApproval(*a))
    except DomainError:
        raise                                   # the record's own refusal, as it gave it
    except (KeyError, TypeError, ValueError, AttributeError):
        raise DomainError('malformed_prd', 'prd') from None
