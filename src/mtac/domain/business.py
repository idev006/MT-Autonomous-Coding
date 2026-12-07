"""INT-06 business analysis (BA-01 objectives and stakeholders; blueprint §6 S08 "BRD, objectives clear").

A BRD is a typed, project-scoped, versioned record, never a free document:
- **Objectives** state an outcome with a measurable success criterion (`measure`) and a target, name at least one
  stakeholder, and trace to intent items of dimension DIM-05 (business objectives) or DIM-11 (success criteria).
- **Stakeholders** name a role, interest and influence, and trace to DIM-06 (stakeholder) intent items.
- **Constraints** trace to DIM-09 (constraints) intent items.
- **Assumptions** state what is taken as true without evidence, with a rationale; they trace to any intent item.

Facts and hypotheses stay apart (§5). An element whose cited intent items are all INFERRED or ASSUMED rests on a
hypothesis, and needs an owner confirmation before the BRD can be approved. Every assumption needs an owner decision
(ACCEPTED or REJECTED); a rejected one stays recorded but supports nothing. Target (§9): unapproved business
assumptions 0.

The BRD names the hash of the intent model it was derived from; it is checked against a model with that exact hash.
Approval is an owner action bound to this version and content hash (§6 HG-02 binds the baseline in WP-P05-02). Any
change of content makes a new version in DRAFT and drops the approval. An agent may draft and revise, never decide.
"""
from dataclasses import dataclass, field, fields, replace
from enum import Enum

from mtac.domain.common import (Actor, ActorKind, DomainError, HEX64, canonical_hash, check_id, check_ref,
                                check_revision, check_text, require_owner)
from mtac.domain.intent import Dimension, IntentKind


class Influence(Enum):
    HIGH = 'HIGH'
    MEDIUM = 'MEDIUM'
    LOW = 'LOW'


class Decision(Enum):
    ACCEPTED = 'ACCEPTED'
    REJECTED = 'REJECTED'


class BrdState(Enum):
    DRAFT = 'DRAFT'
    APPROVED = 'APPROVED'


def _ids(values, subject, required=True):
    if not isinstance(values, tuple) or (required and not values) or len(set(values)) != len(values):
        raise DomainError('invalid_trace', subject)
    for v in values:
        check_id(v, subject)
    return tuple(sorted(values))


def _confirmation(value, subject):
    if value is not None:
        check_ref(value, subject)


@dataclass(frozen=True)
class Stakeholder:
    id: str
    role: str
    interest: str
    influence: Influence
    intent_ids: tuple
    confirmation_ref: str = None     # owner confirmation, needed when every cited intent item is a hypothesis

    def __post_init__(self):
        check_id(self.id, 'stakeholder.id')
        check_text(self.role, 'stakeholder.role', 300)
        check_text(self.interest, 'stakeholder.interest', 2000)
        if not isinstance(self.influence, Influence):
            raise DomainError('invalid_influence', 'stakeholder.influence')
        object.__setattr__(self, 'intent_ids', _ids(self.intent_ids, 'stakeholder.intent_ids'))
        _confirmation(self.confirmation_ref, 'stakeholder.confirmation_ref')


@dataclass(frozen=True)
class Objective:
    id: str
    statement: str
    measure: str                     # how success is observed (a measurable criterion, not a score)
    target: str                      # the value or state that counts as success
    stakeholder_ids: tuple
    intent_ids: tuple
    confirmation_ref: str = None

    def __post_init__(self):
        check_id(self.id, 'objective.id')
        check_text(self.statement, 'objective.statement', 2000)
        check_text(self.measure, 'objective.measure', 1000)
        check_text(self.target, 'objective.target', 500)
        object.__setattr__(self, 'stakeholder_ids', _ids(self.stakeholder_ids, 'objective.stakeholder_ids'))
        object.__setattr__(self, 'intent_ids', _ids(self.intent_ids, 'objective.intent_ids'))
        _confirmation(self.confirmation_ref, 'objective.confirmation_ref')


@dataclass(frozen=True)
class Constraint:
    id: str
    statement: str
    intent_ids: tuple
    confirmation_ref: str = None

    def __post_init__(self):
        check_id(self.id, 'constraint.id')
        check_text(self.statement, 'constraint.statement', 2000)
        object.__setattr__(self, 'intent_ids', _ids(self.intent_ids, 'constraint.intent_ids'))
        _confirmation(self.confirmation_ref, 'constraint.confirmation_ref')


@dataclass(frozen=True)
class Assumption:
    id: str
    statement: str
    rationale: str
    intent_ids: tuple
    decision: Decision = None        # the owner's decision; None until decided
    decision_ref: str = None

    def __post_init__(self):
        check_id(self.id, 'assumption.id')
        check_text(self.statement, 'assumption.statement', 2000)
        check_text(self.rationale, 'assumption.rationale', 2000)
        object.__setattr__(self, 'intent_ids', _ids(self.intent_ids, 'assumption.intent_ids'))
        if (self.decision is None) != (self.decision_ref is None):
            raise DomainError('decision_needs_ref', 'assumption.decision')
        if self.decision is not None:
            if not isinstance(self.decision, Decision):
                raise DomainError('invalid_decision', 'assumption.decision')
            check_ref(self.decision_ref, 'assumption.decision_ref')


@dataclass(frozen=True)
class BrdApproval:
    ref: str
    approver_id: str
    version: int
    content_hash: str


SECTIONS = ('stakeholders', 'objectives', 'constraints', 'assumptions')
_TYPES = {'stakeholders': Stakeholder, 'objectives': Objective, 'constraints': Constraint,
          'assumptions': Assumption}
# the intent dimensions each section must cite at least one item of
REQUIRED_DIMENSIONS = {'stakeholders': (Dimension.STAKEHOLDERS,),
                       'objectives': (Dimension.BUSINESS_OBJECTIVES, Dimension.SUCCESS_CRITERIA),
                       'constraints': (Dimension.CONSTRAINTS,),
                       'assumptions': None}


def _plain(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, tuple):
        return [_plain(v) for v in value]
    return value


def element_canonical(element):
    return {f.name: _plain(getattr(element, f.name)) for f in fields(element)}


@dataclass(frozen=True)
class BusinessAnalysis:
    project_id: str
    id: str
    intent_hash: str                 # the intent model this BRD was derived from
    stakeholders: tuple
    objectives: tuple
    constraints: tuple = ()
    assumptions: tuple = ()
    version: int = 1
    revision: int = 0
    state: BrdState = BrdState.DRAFT
    approval: BrdApproval = None
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'brd.project_id')
        check_id(self.id, 'brd.id')
        if not isinstance(self.intent_hash, str) or not HEX64.match(self.intent_hash):
            raise DomainError('invalid_hash', 'brd.intent_hash')
        seen = set()
        for name in SECTIONS:
            values = getattr(self, name)
            if not isinstance(values, tuple) or not all(isinstance(v, _TYPES[name]) for v in values):
                raise DomainError('invalid_section', 'brd.' + name)
            for v in values:
                if v.id in seen:
                    raise DomainError('duplicate_element', 'brd.' + name)
                seen.add(v.id)
            object.__setattr__(self, name, tuple(sorted(values, key=lambda e: e.id)))
        if not self.stakeholders or not self.objectives:
            raise DomainError('objectives_and_stakeholders_required', 'brd')
        known = {s.id for s in self.stakeholders}
        for o in self.objectives:
            if not set(o.stakeholder_ids) <= known:
                raise DomainError('unknown_stakeholder', 'objective.stakeholder_ids')
        if type(self.version) is not int or self.version < 1 or type(self.revision) is not int or self.revision < 0:
            raise DomainError('invalid_version', 'brd')
        if not isinstance(self.state, BrdState):
            raise DomainError('invalid_state', 'brd.state')
        if (self.state is BrdState.APPROVED) != (self.approval is not None):
            raise DomainError('approval_only_when_approved', 'brd.approval')
        object.__setattr__(self, 'content_hash', canonical_hash(self.canonical_content()))

    def canonical_content(self):
        """What an approval binds: the intent model hash and every element (decisions and confirmations included)."""
        return {'project_id': self.project_id, 'id': self.id, 'intent_hash': self.intent_hash,
                **{name: [element_canonical(e) for e in getattr(self, name)] for name in SECTIONS}}

    def element(self, element_id):
        for name in SECTIONS:
            for e in getattr(self, name):
                if e.id == element_id:
                    return e
        raise DomainError('unknown_element', 'brd.element')

    def accepted_assumptions(self):
        return tuple(a for a in self.assumptions if a.decision is Decision.ACCEPTED)


def _require_actor(actor, owner_only=False):
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    if owner_only:
        require_owner(actor, 'brd')
    elif actor.kind is ActorKind.SYSTEM:
        raise DomainError('owner_or_agent_required', 'actor')


def blockers(brd, model):
    """BA-01: () when the BRD may be approved against this intent model; else sorted (subject, reason) findings.

    - the model must be the one the BRD names (`intent_model_changed`);
    - every cited intent item exists in the model and belongs to the project (`unknown_intent_item`);
    - each element cites at least one item of its section's dimensions (`wrong_dimension`);
    - an element resting only on hypotheses (INFERRED/ASSUMED items) needs an owner confirmation
      (`unconfirmed_hypothesis`); every assumption needs an owner decision (`undecided_assumption`);
    - every DIM-05/DIM-11 intent item is covered by an objective, and every DIM-06 item by a stakeholder
      (`uncovered_intent_item`); every stakeholder has a stake in at least one objective (`stakeholder_without_objective`);
    - an objective that relies on a rejected assumption's intent items only is not supported (`rejected_basis`).
    """
    if model.project_id != brd.project_id:
        return (('brd', 'cross_project'),)
    if model.content_hash != brd.intent_hash:
        return (('brd', 'intent_model_changed'),)
    items = {i.id: i for i in model.items}
    found = []
    rejected = set()
    for a in brd.assumptions:
        if a.decision is Decision.REJECTED:
            rejected |= set(a.intent_ids)
    for name in SECTIONS:
        for e in getattr(brd, name):
            cited = [items.get(i) for i in e.intent_ids]
            if any(c is None for c in cited):
                found.append((e.id, 'unknown_intent_item'))
                continue
            dims = REQUIRED_DIMENSIONS[name]
            if dims and not any(c.dimension in dims for c in cited):
                found.append((e.id, 'wrong_dimension'))
            if name == 'assumptions':
                if e.decision is None:
                    found.append((e.id, 'undecided_assumption'))
                continue
            if all(c.kind is not IntentKind.EXPLICIT for c in cited):
                if e.confirmation_ref is None:
                    found.append((e.id, 'unconfirmed_hypothesis'))
                elif set(e.intent_ids) <= rejected:
                    found.append((e.id, 'rejected_basis'))
    covered = {i for o in brd.objectives for i in o.intent_ids}
    covered_s = {i for s in brd.stakeholders for i in s.intent_ids}
    for item in model.items:
        if item.dimension in (Dimension.BUSINESS_OBJECTIVES, Dimension.SUCCESS_CRITERIA) and item.id not in covered:
            found.append((item.id, 'uncovered_intent_item'))
        if item.dimension is Dimension.STAKEHOLDERS and item.id not in covered_s:
            found.append((item.id, 'uncovered_intent_item'))
    staked = {s for o in brd.objectives for s in o.stakeholder_ids}
    for s in brd.stakeholders:
        if s.id not in staked:
            found.append((s.id, 'stakeholder_without_objective'))
    return tuple(sorted(found))


def revise(brd, *, actor, expected_revision, **sections):
    """A content change (owner or agent): new version in DRAFT, approval dropped. Only section fields may change."""
    _require_actor(actor)
    check_revision(brd.revision, expected_revision)
    unknown = set(sections) - set(SECTIONS) - {'intent_hash'}
    if unknown:
        raise DomainError('unknown_field', 'brd')
    new = replace(brd, **sections, version=brd.version + 1, revision=brd.revision + 1, state=BrdState.DRAFT,
                  approval=None)
    if new.content_hash == brd.content_hash:
        raise DomainError('no_change', 'brd')
    return new


def _decide(brd, element_id, actor, expected_revision, change):
    _require_actor(actor, owner_only=True)
    check_revision(brd.revision, expected_revision)
    if brd.state is not BrdState.DRAFT:
        raise DomainError('brd_not_draft', 'brd.state')
    for name in SECTIONS:
        values = getattr(brd, name)
        for i, e in enumerate(values):
            if e.id == element_id:
                updated = values[:i] + (change(name, e),) + values[i + 1:]
                return replace(brd, **{name: updated}, revision=brd.revision + 1)
    raise DomainError('unknown_element', 'brd.element')


def confirm(brd, element_id, *, actor, expected_revision, ref):
    """Owner confirms an objective, stakeholder or constraint that rests only on hypotheses. Stays in this version:
    a confirmation records the owner's word on the same content (it is part of the content hash)."""
    check_ref(ref, 'confirmation_ref')

    def change(name, e):
        if name == 'assumptions':
            raise DomainError('use_decide_for_assumptions', 'brd.element')
        return replace(e, confirmation_ref=ref)
    return _decide(brd, element_id, actor, expected_revision, change)


def decide(brd, assumption_id, decision, *, actor, expected_revision, ref):
    """Owner accepts or rejects an assumption."""
    if not isinstance(decision, Decision):
        raise DomainError('invalid_decision', 'assumption.decision')
    check_ref(ref, 'decision_ref')

    def change(name, e):
        if name != 'assumptions':
            raise DomainError('not_an_assumption', 'brd.element')
        return replace(e, decision=decision, decision_ref=ref)
    return _decide(brd, assumption_id, actor, expected_revision, change)


def approve(brd, model, *, actor, expected_revision, ref):
    """Owner approval, bound to this version and content hash; refused while any blocker remains."""
    _require_actor(actor, owner_only=True)
    check_revision(brd.revision, expected_revision)
    check_ref(ref, 'approval_ref')
    if brd.state is not BrdState.DRAFT:
        raise DomainError('brd_not_draft', 'brd.state')
    found = blockers(brd, model)
    if found:
        raise DomainError('brd_blocked', found[0][1], findings=found)
    return replace(brd, state=BrdState.APPROVED, revision=brd.revision + 1,
                   approval=BrdApproval(ref, actor.id, brd.version, brd.content_hash))


def approved(brd, model):
    """The BRD counts as approved only while its approval binds this exact version and content, and the intent model
    is still the one it names (and still raises no blocker)."""
    a = brd.approval
    return (brd.state is BrdState.APPROVED and a is not None and a.version == brd.version
            and a.content_hash == brd.content_hash and not blockers(brd, model))


def brd_from_canonical(data):
    """Rebuild a stored BRD; the caller compares the stored content hash with the rebuilt one."""
    try:
        def build(name, raw):
            kind = _TYPES[name]
            d = dict(raw)
            for k in ('intent_ids', 'stakeholder_ids'):
                if k in d:
                    d[k] = tuple(d[k])
            if 'influence' in d:
                d['influence'] = Influence(d['influence'])
            if d.get('decision') is not None:
                d['decision'] = Decision(d['decision'])
            return kind(**d)
        a = data.get('approval')
        return BusinessAnalysis(
            data['project_id'], data['id'], data['intent_hash'],
            **{name: tuple(build(name, e) for e in data[name]) for name in SECTIONS},
            version=data['version'], revision=data['revision'], state=BrdState(data['state']),
            approval=None if a is None else BrdApproval(a['ref'], a['approver_id'], a['version'], a['content_hash']))
    except DomainError:
        raise                                   # the record's own refusal, as it gave it
    except (KeyError, TypeError, ValueError, AttributeError):
        raise DomainError('malformed_brd', 'brd') from None


def brd_canonical(brd):
    """Full stored form: content plus version, revision, state and approval."""
    a = brd.approval
    return {**brd.canonical_content(), 'version': brd.version, 'revision': brd.revision, 'state': brd.state.value,
            'approval': None if a is None else {'ref': a.ref, 'approver_id': a.approver_id, 'version': a.version,
                                                'content_hash': a.content_hash}}
