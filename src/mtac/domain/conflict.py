"""INT-04 conflict detection and resolution (blueprint §5, §7 SSOT order, DOC-006).

Detection is deterministic over typed assertions (key = value) taken from intent facets and from the
hard policy limits the caller supplies. Extracting facets from natural language is a later, provider-
assisted step whose output is itself a hypothesis; this detector is the trusted check.
- Two brief assertions with the same key and different values form a VALUE_MISMATCH conflict.
- A brief assertion that differs from a policy (hard limit) value forms a HARD_LIMIT conflict; it can
  only be resolved in favour of the policy (stricter security always wins).
- Conflicts block only the requirements traced to the conflicting items.
"""
from dataclasses import dataclass
from enum import Enum

from mtac.domain.common import (DomainError, canonical_hash, check_id, check_ref, check_same_project,
                                require_owner)


class Authority(Enum):
    POLICY = 'POLICY'        # hard limits: law, security ceilings, provider constraints
    BRIEF = 'BRIEF'          # what owners/sources said, via intent items


class ConflictKind(Enum):
    VALUE_MISMATCH = 'VALUE_MISMATCH'
    HARD_LIMIT = 'HARD_LIMIT'


@dataclass(frozen=True)
class Assertion:
    project_id: str
    subject_id: str          # intent item ID, or the policy name for POLICY assertions
    key: str
    value: str
    authority: Authority


@dataclass(frozen=True)
class Conflict:
    project_id: str
    id: str
    key: str
    kind: ConflictKind
    members: tuple           # ((subject_id, value, authority), ...) sorted


@dataclass(frozen=True)
class ConflictDetected:
    project_id: str
    conflict_id: str
    kind: ConflictKind
    subject_ids: tuple


@dataclass(frozen=True)
class Resolution:
    project_id: str
    conflict_id: str
    winner: str
    losers: tuple
    decision_ref: str
    approver_id: str


def assertions_from_intent(model):
    return tuple(Assertion(model.project_id, item.id, k, v, Authority.BRIEF)
                 for item in model.items for k, v in item.facets)


def policy_assertions(project_id, limits):
    """limits: {key: value} hard limits from the trusted policy (e.g. effective config ceilings)."""
    return tuple(Assertion(project_id, 'policy', k, str(v), Authority.POLICY) for k, v in sorted(limits.items()))


def detect(project_id, assertions):
    check_id(project_id, 'project_id')
    by_key = {}
    for a in assertions:
        check_same_project(a.project_id, project_id, 'assertion')
        by_key.setdefault(a.key, []).append(a)
    conflicts, events = [], []
    for key in sorted(by_key):
        group = by_key[key]
        policy = {a.value for a in group if a.authority is Authority.POLICY}
        if len(policy) > 1:
            raise DomainError('policy_inconsistent', key)          # trusted inputs must agree
        if policy:
            limit = next(iter(policy))
            offenders = [a for a in group if a.authority is Authority.BRIEF and a.value != limit]
            if not offenders:
                continue
            members = [a for a in group if a.authority is Authority.POLICY][:1] + offenders
            kind = ConflictKind.HARD_LIMIT
        else:
            if len({a.value for a in group}) < 2:
                continue
            members, kind = group, ConflictKind.VALUE_MISMATCH
        m = tuple(sorted({(a.subject_id, a.value, a.authority.value) for a in members}))
        cid = 'cf-' + canonical_hash({'p': project_id, 'k': key, 'm': m})[:12]
        conflicts.append(Conflict(project_id, cid, key, kind, m))
        events.append(ConflictDetected(project_id, cid, kind, tuple(s for s, _, auth in m if auth == 'BRIEF')))
    return tuple(conflicts), tuple(events)


def affected_subjects(conflicts):
    return frozenset(s for c in conflicts for s, _, auth in c.members if auth == Authority.BRIEF.value)


def blocked_requirements(requirements, conflicts):
    hit = affected_subjects(conflicts)
    return frozenset(r.id for r in requirements if hit.intersection(r.intent_ids))


def resolve(conflict, *, winner, actor, decision_ref):
    """Owner decision. For a HARD_LIMIT conflict the policy must win: a hard limit is never overridden."""
    require_owner(actor, 'resolve_conflict')
    check_ref(decision_ref, 'decision_ref')
    subjects = [s for s, _, _ in conflict.members]
    if winner not in subjects:
        raise DomainError('winner_not_in_conflict', 'winner')
    if conflict.kind is ConflictKind.HARD_LIMIT and winner != 'policy':
        raise DomainError('hard_limit_cannot_be_overridden', conflict.key)
    losers = tuple(s for s in subjects if s != winner and s != 'policy')
    return Resolution(conflict.project_id, conflict.id, winner, losers, decision_ref, actor.id)
