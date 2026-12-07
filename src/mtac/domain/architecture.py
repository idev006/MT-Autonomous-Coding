"""INT-07 architecture: ADRs and design elements (blueprint §6 S07 "decision matrix, tradeoffs", S11 "ADR/design,
boundaries/ports"; HG-03 material architecture; §4.1 Architecture engine "cannot change baseline").

- An **ADR** records context, at least two options with pros and cons, decision criteria and a complete decision
  matrix (a categorical rating of every option against every criterion, with a note), the chosen option, rationale
  and consequences. It serves at least one requirement. Status: PROPOSED → ACCEPTED or REJECTED, and ACCEPTED →
  SUPERSEDED when a later accepted ADR names it in `supersedes`. Every status change is the owner's. An ADR's content
  can change only while PROPOSED (owner or agent); an accepted ADR is changed by a new ADR that supersedes it.
- A **design** is a versioned set of elements (COMPONENT, PORT, DATA), derived from one HG-02 baseline (named by
  seq and content hash). Each element serves at least one baselined requirement and may cite accepted ADRs.
  Its approval is the owner's HG-03 act, bound to version and content hash.

The ratings are categorical on purpose: a model's numeric self-score is not evidence (§5).
"""
from dataclasses import dataclass, field, replace
from enum import Enum

from mtac.domain.common import (Actor, ActorKind, DomainError, HEX64, canonical_hash, check_id, check_ref,
                                check_revision, check_text, require_owner)


class AdrStatus(Enum):
    PROPOSED = 'PROPOSED'
    ACCEPTED = 'ACCEPTED'
    REJECTED = 'REJECTED'
    SUPERSEDED = 'SUPERSEDED'


class Rating(Enum):
    STRONG = 'STRONG'
    ADEQUATE = 'ADEQUATE'
    WEAK = 'WEAK'


class ElementKind(Enum):
    COMPONENT = 'COMPONENT'
    PORT = 'PORT'
    DATA = 'DATA'


class DesignState(Enum):
    DRAFT = 'DRAFT'
    APPROVED = 'APPROVED'


def _ids(values, subject, required=True):
    if not isinstance(values, tuple) or (required and not values) or len(set(values)) != len(values):
        raise DomainError('invalid_trace', subject)
    for v in values:
        check_id(v, subject)
    return tuple(sorted(values))


def _texts(values, subject, required=True):
    if not isinstance(values, tuple) or (required and not values):
        raise DomainError('invalid_list', subject)
    for v in values:
        check_text(v, subject, 2000)
    return values


def _sorted_section(owner, name, kind, subject):
    values = getattr(owner, name)
    if not isinstance(values, tuple) or not all(isinstance(v, kind) for v in values):
        raise DomainError('invalid_section', subject)
    ids = [v.id for v in values]
    if len(set(ids)) != len(ids):
        raise DomainError('duplicate_element', subject)
    object.__setattr__(owner, name, tuple(sorted(values, key=lambda v: v.id)))


@dataclass(frozen=True)
class Option:
    id: str
    title: str
    summary: str
    pros: tuple
    cons: tuple

    def __post_init__(self):
        check_id(self.id, 'option.id')
        check_text(self.title, 'option.title', 300)
        check_text(self.summary, 'option.summary', 4000)
        _texts(self.pros, 'option.pros')
        _texts(self.cons, 'option.cons')               # a trade-off has two sides


@dataclass(frozen=True)
class Criterion:
    id: str
    statement: str

    def __post_init__(self):
        check_id(self.id, 'criterion.id')
        check_text(self.statement, 'criterion.statement', 1000)


@dataclass(frozen=True)
class Cell:
    option_id: str
    criterion_id: str
    rating: Rating
    note: str

    def __post_init__(self):
        check_id(self.option_id, 'cell.option_id')
        check_id(self.criterion_id, 'cell.criterion_id')
        if not isinstance(self.rating, Rating):
            raise DomainError('invalid_rating', 'cell.rating')
        check_text(self.note, 'cell.note', 1000)


@dataclass(frozen=True)
class AdrApproval:
    ref: str
    approver_id: str
    version: int
    content_hash: str
    status: AdrStatus                # the status the owner decided


@dataclass(frozen=True)
class Adr:
    project_id: str
    id: str
    title: str
    context: str
    options: tuple
    criteria: tuple
    matrix: tuple                    # Cell for every (option, criterion) pair
    requirement_ids: tuple
    decision: str = None             # the chosen option id (needed to accept)
    rationale: str = None
    consequences: tuple = ()
    supersedes: str = None           # the ADR this one replaces once accepted
    version: int = 1
    revision: int = 0
    status: AdrStatus = AdrStatus.PROPOSED
    approval: AdrApproval = None     # the owner's status decision (accept, reject or supersede)
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'adr.project_id')
        check_id(self.id, 'adr.id')
        check_text(self.title, 'adr.title', 300)
        check_text(self.context, 'adr.context', 8000)
        _sorted_section(self, 'options', Option, 'adr.options')
        _sorted_section(self, 'criteria', Criterion, 'adr.criteria')
        if len(self.options) < 2:
            raise DomainError('alternatives_required', 'adr.options')
        if not self.criteria:
            raise DomainError('criteria_required', 'adr.criteria')
        if not isinstance(self.matrix, tuple) or not all(isinstance(c, Cell) for c in self.matrix):
            raise DomainError('invalid_section', 'adr.matrix')
        keys = [(c.option_id, c.criterion_id) for c in self.matrix]
        want = {(o.id, c.id) for o in self.options for c in self.criteria}
        if len(set(keys)) != len(keys) or set(keys) != want:
            raise DomainError('incomplete_matrix', 'adr.matrix')
        object.__setattr__(self, 'matrix', tuple(sorted(self.matrix, key=lambda c: (c.option_id, c.criterion_id))))
        object.__setattr__(self, 'requirement_ids', _ids(self.requirement_ids, 'adr.requirement_ids'))
        if self.decision is not None and self.decision not in {o.id for o in self.options}:
            raise DomainError('unknown_option', 'adr.decision')
        if (self.decision is None) != (self.rationale is None):
            raise DomainError('decision_needs_rationale', 'adr.rationale')
        if self.rationale is not None:
            check_text(self.rationale, 'adr.rationale', 4000)
        _texts(self.consequences, 'adr.consequences', required=False)
        if self.supersedes is not None:
            check_id(self.supersedes, 'adr.supersedes')
            if self.supersedes == self.id:
                raise DomainError('supersedes_itself', 'adr.supersedes')
        if type(self.version) is not int or self.version < 1 or type(self.revision) is not int or self.revision < 0:
            raise DomainError('invalid_version', 'adr')
        if not isinstance(self.status, AdrStatus):
            raise DomainError('invalid_status', 'adr.status')
        if (self.status is AdrStatus.PROPOSED) != (self.approval is None):
            raise DomainError('approval_only_when_decided', 'adr.approval')
        if self.status in (AdrStatus.ACCEPTED, AdrStatus.SUPERSEDED) and \
                (self.decision is None or not self.consequences):
            raise DomainError('accepted_needs_decision', 'adr')
        object.__setattr__(self, 'content_hash', canonical_hash(self.canonical_content()))

    def canonical_content(self):
        return {'project_id': self.project_id, 'id': self.id, 'title': self.title, 'context': self.context,
                'options': [[o.id, o.title, o.summary, list(o.pros), list(o.cons)] for o in self.options],
                'criteria': [[c.id, c.statement] for c in self.criteria],
                'matrix': [[c.option_id, c.criterion_id, c.rating.value, c.note] for c in self.matrix],
                'requirement_ids': list(self.requirement_ids), 'decision': self.decision,
                'rationale': self.rationale, 'consequences': list(self.consequences), 'supersedes': self.supersedes}


@dataclass(frozen=True)
class DesignElement:
    id: str
    kind: ElementKind
    name: str
    responsibility: str
    requirement_ids: tuple
    adr_ids: tuple = ()

    def __post_init__(self):
        check_id(self.id, 'element.id')
        if not isinstance(self.kind, ElementKind):
            raise DomainError('invalid_kind', 'element.kind')
        check_text(self.name, 'element.name', 300)
        check_text(self.responsibility, 'element.responsibility', 4000)
        object.__setattr__(self, 'requirement_ids', _ids(self.requirement_ids, 'element.requirement_ids'))
        object.__setattr__(self, 'adr_ids', _ids(self.adr_ids, 'element.adr_ids', required=False))


@dataclass(frozen=True)
class BaselineRef:
    seq: int
    content_hash: str

    def __post_init__(self):
        if type(self.seq) is not int or self.seq < 1:
            raise DomainError('invalid_sequence', 'design.baseline')
        if not isinstance(self.content_hash, str) or not HEX64.match(self.content_hash):
            raise DomainError('invalid_hash', 'design.baseline')


@dataclass(frozen=True)
class DesignApproval:
    ref: str
    approver_id: str
    version: int
    content_hash: str


@dataclass(frozen=True)
class Design:
    project_id: str
    id: str
    baseline: BaselineRef            # the HG-02 freeze this design was derived from
    elements: tuple
    version: int = 1
    revision: int = 0
    state: DesignState = DesignState.DRAFT
    approval: DesignApproval = None
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'design.project_id')
        check_id(self.id, 'design.id')
        if not isinstance(self.baseline, BaselineRef):
            raise DomainError('baseline_ref_required', 'design.baseline')
        _sorted_section(self, 'elements', DesignElement, 'design.elements')
        if not self.elements:
            raise DomainError('elements_required', 'design.elements')
        if type(self.version) is not int or self.version < 1 or type(self.revision) is not int or self.revision < 0:
            raise DomainError('invalid_version', 'design')
        if not isinstance(self.state, DesignState):
            raise DomainError('invalid_state', 'design.state')
        if (self.state is DesignState.APPROVED) != (self.approval is not None):
            raise DomainError('approval_only_when_approved', 'design.approval')
        object.__setattr__(self, 'content_hash', canonical_hash(self.canonical_content()))

    def canonical_content(self):
        return {'project_id': self.project_id, 'id': self.id,
                'baseline': [self.baseline.seq, self.baseline.content_hash],
                'elements': [[e.id, e.kind.value, e.name, e.responsibility, list(e.requirement_ids),
                              list(e.adr_ids)] for e in self.elements]}


# --- checks ---------------------------------------------------------------------------------------------------
def adr_blockers(adr, baseline):
    """() when the ADR may be accepted against this active baseline; else sorted (subject, reason) findings."""
    if baseline is None:
        return (('adr', 'no_active_baseline'),)
    if baseline.project_id != adr.project_id:
        return (('adr', 'cross_project'),)
    frozen = {r.requirement_id for r in baseline.requirements}
    found = [(r, 'outside_baseline') for r in adr.requirement_ids if r not in frozen]
    if adr.decision is None:
        found.append(('adr', 'no_decision'))
    if not adr.consequences:
        found.append(('adr', 'no_consequences'))
    return tuple(sorted(found))


def design_blockers(design, adrs, baseline):
    """() when the design may be approved (HG-03); else sorted (subject, reason) findings.

    - the design names the active baseline exactly (`no_active_baseline`, `cross_project`, `baseline_changed`);
    - each element serves baselined requirements only (`outside_baseline`; excluded requirements are never in a
      baseline) and cites known, accepted ADRs of this project (`unknown_adr`, `adr_not_accepted`);
    - every baselined requirement is served by at least one element (`requirement_not_designed`).
    """
    if baseline is None:
        return (('design', 'no_active_baseline'),)
    if baseline.project_id != design.project_id:
        return (('design', 'cross_project'),)
    if (baseline.seq, baseline.content_hash) != (design.baseline.seq, design.baseline.content_hash):
        return (('design', 'baseline_changed'),)
    frozen = {r.requirement_id for r in baseline.requirements}
    by_id = {a.id: a for a in adrs if a.project_id == design.project_id}
    found = []
    for e in design.elements:
        for r in e.requirement_ids:
            if r not in frozen:
                found.append((e.id, 'outside_baseline'))
        for a in e.adr_ids:
            if a not in by_id:
                found.append((e.id, 'unknown_adr'))
            elif by_id[a].status is not AdrStatus.ACCEPTED:
                found.append((e.id, 'adr_not_accepted'))
    served = {r for e in design.elements for r in e.requirement_ids}
    for r in sorted(frozen - served):
        found.append((r, 'requirement_not_designed'))
    return tuple(sorted(set(found)))


# --- lifecycle ------------------------------------------------------------------------------------------------
def _actor(actor, owner_only=False, action='architecture'):
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    if owner_only:
        require_owner(actor, action)
    elif actor.kind is ActorKind.SYSTEM:
        raise DomainError('owner_or_agent_required', 'actor')


_ADR_FIELDS = {'title', 'context', 'options', 'criteria', 'matrix', 'requirement_ids', 'decision', 'rationale',
               'consequences', 'supersedes'}


def revise_adr(adr, *, actor, expected_revision, **changes):
    """Owner or agent, only while PROPOSED: a new version."""
    _actor(actor)
    check_revision(adr.revision, expected_revision)
    if adr.status is not AdrStatus.PROPOSED:
        raise DomainError('adr_not_proposed', 'adr.status')
    if set(changes) - _ADR_FIELDS:
        raise DomainError('unknown_field', 'adr')
    new = replace(adr, **changes, version=adr.version + 1, revision=adr.revision + 1)
    if new.content_hash == adr.content_hash:
        raise DomainError('no_change', 'adr')
    return new


def _decide(adr, status, actor, expected_revision, ref):
    _actor(actor, owner_only=True, action='adr')
    check_revision(adr.revision, expected_revision)
    check_ref(ref, 'approval_ref')
    return replace(adr, status=status, revision=adr.revision + 1,
                   approval=AdrApproval(ref, actor.id, adr.version, adr.content_hash, status))


def accept_adr(adr, baseline, adrs, *, actor, expected_revision, ref):
    """Owner acceptance against the active baseline. A superseding ADR needs its predecessor accepted."""
    _actor(actor, owner_only=True, action='adr')
    if adr.status is not AdrStatus.PROPOSED:
        raise DomainError('adr_not_proposed', 'adr.status')
    found = adr_blockers(adr, baseline)
    if found:
        raise DomainError('adr_blocked', found[0][1], findings=found)
    if adr.supersedes is not None:
        old = {a.id: a for a in adrs if a.project_id == adr.project_id}.get(adr.supersedes)
        if old is None or old.status is not AdrStatus.ACCEPTED:
            raise DomainError('nothing_to_supersede', 'adr.supersedes')
    return _decide(adr, AdrStatus.ACCEPTED, actor, expected_revision, ref)


def reject_adr(adr, *, actor, expected_revision, ref):
    _actor(actor, owner_only=True, action='adr')
    if adr.status is not AdrStatus.PROPOSED:
        raise DomainError('adr_not_proposed', 'adr.status')
    return _decide(adr, AdrStatus.REJECTED, actor, expected_revision, ref)


def supersede_adr(old, by, *, actor, expected_revision, ref):
    """Owner: an accepted ADR becomes SUPERSEDED once the ADR that names it is accepted."""
    _actor(actor, owner_only=True, action='adr')
    if old.status is not AdrStatus.ACCEPTED:
        raise DomainError('adr_not_accepted', 'adr.status')
    if by.project_id != old.project_id or by.supersedes != old.id or by.status is not AdrStatus.ACCEPTED:
        raise DomainError('not_superseded', 'adr.supersedes')
    return _decide(old, AdrStatus.SUPERSEDED, actor, expected_revision, ref)


def adr_decided(adr):
    """True while the owner's decision binds this exact version and content."""
    a = adr.approval
    return (adr.status is not AdrStatus.PROPOSED and a is not None and a.status is adr.status
            and a.version == adr.version and a.content_hash == adr.content_hash)


def revise_design(design, *, actor, expected_revision, **changes):
    """Owner or agent: a new version in DRAFT, approval dropped."""
    _actor(actor)
    check_revision(design.revision, expected_revision)
    if set(changes) - {'baseline', 'elements'}:
        raise DomainError('unknown_field', 'design')
    new = replace(design, **changes, version=design.version + 1, revision=design.revision + 1,
                  state=DesignState.DRAFT, approval=None)
    if new.content_hash == design.content_hash:
        raise DomainError('no_change', 'design')
    return new


def approve_design(design, adrs, baseline, *, actor, expected_revision, ref):
    """HG-03: owner approval bound to this version and content hash; refused while any blocker remains."""
    _actor(actor, owner_only=True, action='HG-03')
    check_revision(design.revision, expected_revision)
    check_ref(ref, 'approval_ref')
    if design.state is not DesignState.DRAFT:
        raise DomainError('design_not_draft', 'design.state')
    found = design_blockers(design, adrs, baseline)
    if found:
        raise DomainError('design_blocked', found[0][1], findings=found)
    return replace(design, state=DesignState.APPROVED, revision=design.revision + 1,
                   approval=DesignApproval(ref, actor.id, design.version, design.content_hash))


def design_approved(design, adrs, baseline):
    a = design.approval
    return (design.state is DesignState.APPROVED and a is not None and a.version == design.version
            and a.content_hash == design.content_hash and not design_blockers(design, adrs, baseline))


# --- canonical form -------------------------------------------------------------------------------------------
def adr_canonical(adr):
    a = adr.approval
    return {**adr.canonical_content(), 'version': adr.version, 'revision': adr.revision, 'status': adr.status.value,
            'approval': None if a is None else [a.ref, a.approver_id, a.version, a.content_hash, a.status.value]}


def adr_from_canonical(data):
    try:
        a = data.get('approval')
        return Adr(
            data['project_id'], data['id'], data['title'], data['context'],
            tuple(Option(i, t, s, tuple(p), tuple(c)) for i, t, s, p, c in data['options']),
            tuple(Criterion(i, s) for i, s in data['criteria']),
            tuple(Cell(o, c, Rating(r), n) for o, c, r, n in data['matrix']),
            tuple(data['requirement_ids']), data['decision'], data['rationale'], tuple(data['consequences']),
            data['supersedes'], data['version'], data['revision'], AdrStatus(data['status']),
            None if a is None else AdrApproval(a[0], a[1], a[2], a[3], AdrStatus(a[4])))
    except DomainError:
        raise                                   # the record's own refusal, as it gave it
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        raise DomainError('malformed_adr', 'adr') from None


def design_canonical(design):
    a = design.approval
    return {**design.canonical_content(), 'version': design.version, 'revision': design.revision,
            'state': design.state.value,
            'approval': None if a is None else [a.ref, a.approver_id, a.version, a.content_hash]}


def design_from_canonical(data):
    try:
        a = data.get('approval')
        return Design(
            data['project_id'], data['id'], BaselineRef(*data['baseline']),
            tuple(DesignElement(i, ElementKind(k), n, r, tuple(q), tuple(d)) for i, k, n, r, q, d in data['elements']),
            data['version'], data['revision'], DesignState(data['state']),
            None if a is None else DesignApproval(*a))
    except DomainError:
        raise                                   # the record's own refusal, as it gave it
    except (KeyError, TypeError, ValueError, AttributeError):
        raise DomainError('malformed_design', 'design') from None
