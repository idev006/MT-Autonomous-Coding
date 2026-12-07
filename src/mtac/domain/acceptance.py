"""INT-07 / PLAN-01 acceptance design (blueprint §6 S18 "acceptance design"; MAC-APP-006 D human-reviewed acceptance
tests; WP-P05-05).

An acceptance design is a typed, project-scoped, versioned record derived from one HG-02 baseline, one approved plan
and one approved ACCEPTANCE manifest (the protected oracle of P03, held by the trusted store and checked by the
IntegrityGuard). Each **criterion** states given / when / then for one baselined requirement, names the plan tasks it
accepts, and cites one or more **oracle references**: a test in a file of that manifest, bound to the file's SHA-256.

`blockers` checks the bindings, the scope rule (no criterion on a PRD exclusion or outside the baseline), task and
oracle references (a file absent from the manifest, or one whose hash changed, is refused), and coverage both ways:
every baselined requirement and every plan task has a criterion. Criteria may be authored by the owner or proposed by
an engine; either way **only the owner's review approves them** for use as an oracle, bound to the version and content
hash. `ready_tasks` adds that approval to the plan's computed BACKLOG -> READY eligibility.
"""
from dataclasses import dataclass, field, replace
from enum import Enum

from mtac.domain import plan as pl
from mtac.domain.architecture import BaselineRef
from mtac.domain.common import (HEX64, Actor, ActorKind, DomainError, canonical_hash, check_id, check_ref,
                                check_revision, check_text, require_owner)
from mtac.domain.manifest import Manifest, ManifestKind, check_rel_path
from mtac.domain.product import DocRef


class AcceptanceState(Enum):
    DRAFT = 'DRAFT'
    APPROVED = 'APPROVED'


@dataclass(frozen=True)
class OracleRef:
    """One test in the protected acceptance suite: the file (manifest-relative), the test inside it, the file hash."""
    path: str
    test_id: str
    sha256: str

    def __post_init__(self):
        check_rel_path(self.path)
        check_ref(self.test_id, 'oracle.test_id')
        if not isinstance(self.sha256, str) or not HEX64.match(self.sha256):
            raise DomainError('invalid_hash', 'oracle.sha256')


@dataclass(frozen=True)
class Criterion:
    id: str
    requirement_id: str
    task_ids: tuple
    given: str
    when: str
    then: str
    oracles: tuple

    def __post_init__(self):
        check_id(self.id, 'criterion.id')
        check_id(self.requirement_id, 'criterion.requirement_id')
        object.__setattr__(self, 'task_ids', pl._ids(self.task_ids, 'criterion.task_ids'))
        check_text(self.given, 'criterion.given', 4000)
        check_text(self.when, 'criterion.when', 4000)
        check_text(self.then, 'criterion.then', 4000)
        if not isinstance(self.oracles, tuple) or not self.oracles or \
                not all(isinstance(o, OracleRef) for o in self.oracles):
            raise DomainError('oracle_required', 'criterion.oracles')
        keys = [(o.path, o.test_id) for o in self.oracles]
        if len(set(keys)) != len(keys):
            raise DomainError('duplicate_oracle', 'criterion.oracles')
        object.__setattr__(self, 'oracles', tuple(sorted(self.oracles, key=lambda o: (o.path, o.test_id))))


@dataclass(frozen=True)
class AcceptanceApproval:
    ref: str
    approver_id: str
    version: int
    content_hash: str


@dataclass(frozen=True)
class AcceptanceDesign:
    project_id: str
    id: str
    baseline: BaselineRef            # the HG-02 freeze
    plan: DocRef                     # the approved plan version
    manifest_hash: str               # the approved ACCEPTANCE manifest the oracles live in
    criteria: tuple
    version: int = 1
    revision: int = 0
    state: AcceptanceState = AcceptanceState.DRAFT
    approval: AcceptanceApproval = None
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'acceptance.project_id')
        check_id(self.id, 'acceptance.id')
        if not isinstance(self.baseline, BaselineRef):
            raise DomainError('baseline_ref_required', 'acceptance.baseline')
        if not isinstance(self.plan, DocRef):
            raise DomainError('plan_ref_required', 'acceptance.plan')
        if not isinstance(self.manifest_hash, str) or not HEX64.match(self.manifest_hash):
            raise DomainError('invalid_hash', 'acceptance.manifest_hash')
        pl._section(self, 'criteria', Criterion, 'acceptance.criteria')
        if type(self.version) is not int or self.version < 1 or type(self.revision) is not int or self.revision < 0:
            raise DomainError('invalid_version', 'acceptance')
        if not isinstance(self.state, AcceptanceState):
            raise DomainError('invalid_state', 'acceptance.state')
        if (self.state is AcceptanceState.APPROVED) != (self.approval is not None):
            raise DomainError('approval_only_when_approved', 'acceptance.approval')
        object.__setattr__(self, 'content_hash', canonical_hash(self.canonical_content()))

    def canonical_content(self):
        return {'project_id': self.project_id, 'id': self.id,
                'baseline': [self.baseline.seq, self.baseline.content_hash],
                'plan': [self.plan.id, self.plan.version, self.plan.content_hash],
                'manifest_hash': self.manifest_hash,
                'criteria': [[c.id, c.requirement_id, list(c.task_ids), c.given, c.when, c.then,
                              [[o.path, o.test_id, o.sha256] for o in c.oracles]] for c in self.criteria]}


def _manifest_ok(manifest, project_id):
    return isinstance(manifest, Manifest) and manifest.kind is ManifestKind.ACCEPTANCE and \
        manifest.project_id == project_id


def blockers(acc, plan, design, adrs, baseline, prd, manifest):
    """() when the acceptance design may be approved; else sorted (subject, reason) findings.

    - bindings: `no_active_baseline`, `cross_project`, `baseline_changed`, `plan_changed`, `no_acceptance_manifest`,
      `manifest_changed`, `plan_not_approved`;
    - scope: `excluded_requirement`, `outside_baseline`;
    - references: `unknown_task`, `task_not_serving` (the task does not cite the criterion's requirement),
      `unknown_test_file` (not in the protected manifest), `test_file_changed` (hash differs from the manifest);
    - coverage: `requirement_without_criterion`, `task_without_criterion`.
    """
    if baseline is None:
        return (('acceptance', 'no_active_baseline'),)
    if baseline.project_id != acc.project_id or plan.project_id != acc.project_id:
        return (('acceptance', 'cross_project'),)
    if (baseline.seq, baseline.content_hash) != (acc.baseline.seq, acc.baseline.content_hash):
        return (('acceptance', 'baseline_changed'),)
    if (plan.id, plan.version, plan.content_hash) != (acc.plan.id, acc.plan.version, acc.plan.content_hash):
        return (('acceptance', 'plan_changed'),)
    if not _manifest_ok(manifest, acc.project_id):
        return (('acceptance', 'no_acceptance_manifest'),)
    if manifest.hash != acc.manifest_hash:
        return (('acceptance', 'manifest_changed'),)
    found = []
    if not pl.approved(plan, design, adrs, baseline, prd):
        found.append(('acceptance', 'plan_not_approved'))
    frozen = {r.requirement_id for r in baseline.requirements}
    excluded = prd.excluded_requirements if prd is not None else frozenset()
    tasks = {t.id: t for t in plan.tasks}
    files = dict(manifest.entries)
    for c in acc.criteria:
        if c.requirement_id in excluded:
            found.append((c.id, 'excluded_requirement'))
        elif c.requirement_id not in frozen:
            found.append((c.id, 'outside_baseline'))
        for t in c.task_ids:
            if t not in tasks:
                found.append((c.id, 'unknown_task'))
            elif c.requirement_id not in tasks[t].requirement_ids:
                found.append((c.id, 'task_not_serving'))
        for o in c.oracles:
            if o.path not in files:
                found.append((c.id, 'unknown_test_file'))
            elif files[o.path] != o.sha256:
                found.append((c.id, 'test_file_changed'))
    covered_r = {c.requirement_id for c in acc.criteria}
    for r in sorted(frozen - covered_r):
        found.append((r, 'requirement_without_criterion'))
    covered_t = {t for c in acc.criteria for t in c.task_ids}
    for t in sorted(set(tasks) - covered_t):
        found.append((t, 'task_without_criterion'))
    return tuple(sorted(set(found)))


# --- lifecycle ------------------------------------------------------------------------------------------------
def _actor(actor, owner_only=False):
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    if owner_only:
        require_owner(actor, 'acceptance')
    elif actor.kind is ActorKind.SYSTEM:
        raise DomainError('owner_or_agent_required', 'actor')


def revise(acc, *, actor, expected_revision, **changes):
    """Owner or agent: a new version in DRAFT, the owner's review dropped."""
    _actor(actor)
    check_revision(acc.revision, expected_revision)
    if set(changes) - {'baseline', 'plan', 'manifest_hash', 'criteria'}:
        raise DomainError('unknown_field', 'acceptance')
    new = replace(acc, **changes, version=acc.version + 1, revision=acc.revision + 1,
                  state=AcceptanceState.DRAFT, approval=None)
    if new.content_hash == acc.content_hash:
        raise DomainError('no_change', 'acceptance')
    return new


def approve(acc, plan, design, adrs, baseline, prd, manifest, *, actor, expected_revision, ref):
    """MAC-APP-006 D: the owner's review of the criteria before any use as an oracle, bound to this version and
    content hash; refused while blocked."""
    _actor(actor, owner_only=True)
    check_revision(acc.revision, expected_revision)
    check_ref(ref, 'approval_ref')
    if acc.state is not AcceptanceState.DRAFT:
        raise DomainError('acceptance_not_draft', 'acceptance.state')
    found = blockers(acc, plan, design, adrs, baseline, prd, manifest)
    if found:
        raise DomainError('acceptance_blocked', found[0][1], findings=found)
    return replace(acc, state=AcceptanceState.APPROVED, revision=acc.revision + 1,
                   approval=AcceptanceApproval(ref, actor.id, acc.version, acc.content_hash))


def approved(acc, plan, design, adrs, baseline, prd, manifest):
    a = acc.approval
    return (acc.state is AcceptanceState.APPROVED and a is not None and a.version == acc.version
            and a.content_hash == acc.content_hash and not blockers(acc, plan, design, adrs, baseline, prd, manifest))


def task_oracles(acc):
    """{task id: sorted oracle references of the criteria that accept it} — what a P06 task run is checked by."""
    out = {}
    for c in acc.criteria:
        for t in c.task_ids:
            out.setdefault(t, set()).update(c.oracles)
    return {t: tuple(sorted(v, key=lambda o: (o.path, o.test_id))) for t, v in sorted(out.items())}


def ready_tasks(acc, plan, design, adrs, baseline, prd, manifest, requirements, now, done=frozenset()):
    """The plan's computed BACKLOG -> READY eligibility, plus the oracle: a task is ready only while the acceptance
    design that accepts it is approved by the owner (`acceptance_not_approved`)."""
    base = pl.eligible_tasks(plan, design, adrs, baseline, prd, requirements, now, done)
    if approved(acc, plan, design, adrs, baseline, prd, manifest):
        return base
    return {t: tuple(sorted(set(why) | {'acceptance_not_approved'})) for t, why in base.items()}


# --- canonical form -------------------------------------------------------------------------------------------
def acceptance_canonical(acc):
    a = acc.approval
    return {**acc.canonical_content(), 'version': acc.version, 'revision': acc.revision, 'state': acc.state.value,
            'approval': None if a is None else [a.ref, a.approver_id, a.version, a.content_hash]}


def acceptance_from_canonical(data):
    try:
        a = data.get('approval')
        return AcceptanceDesign(
            data['project_id'], data['id'], BaselineRef(*data['baseline']), DocRef(*data['plan']),
            data['manifest_hash'],
            tuple(Criterion(i, r, tuple(ts), g, w, th, tuple(OracleRef(*o) for o in os))
                  for i, r, ts, g, w, th, os in data['criteria']),
            data['version'], data['revision'], AcceptanceState(data['state']),
            None if a is None else AcceptanceApproval(*a))
    except DomainError:
        raise                                   # the record's own refusal, as it gave it
    except (KeyError, TypeError, ValueError, AttributeError):
        raise DomainError('malformed_acceptance', 'acceptance') from None
