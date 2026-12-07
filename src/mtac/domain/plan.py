"""MAC-005 / INT-07 plan: WBS, task DAG and backlog (blueprint §6 S16 "breakdown, dependencies", S17 "tasks, ready
criteria"; §7 task readiness and DAG validation; PLAN-01 approved scope).

A plan is a typed, project-scoped, versioned record derived from one HG-02 baseline and one HG-03-approved design
(both named by exact version and hash). It holds:
- **work packages** forming a WBS tree (each with an optional parent);
- **tasks**, each in one work package, tracing to baselined requirements and to the design elements that realize
  them, with dependencies on other tasks, ready criteria (scope, test strategy, expected behaviour, authorized
  actions, time budget) and an estimate given as a bound (low..high minutes), not a score.

`blockers` enforces the scope rule (no task outside the baseline, none on a PRD exclusion), references, a DAG without
cycles, a WBS tree without cycles, and coverage both ways (every baselined requirement and every design element is
planned). Approval is the owner's, bound to version and content hash. `eligible_tasks` computes which tasks could
move BACKLOG -> READY now; the move itself, leases and execution are P06.
"""
from dataclasses import dataclass, field, replace
from enum import Enum

from mtac.domain.architecture import BaselineRef, design_approved
from mtac.domain.common import (Actor, ActorKind, DomainError, canonical_hash, check_id, check_ref, check_revision, check_text,
                                require_owner)
from mtac.domain.product import DocRef
from mtac.domain.requirement import implementation_eligible


class PlanState(Enum):
    DRAFT = 'DRAFT'
    APPROVED = 'APPROVED'


def _ids(values, subject, required=True):
    if not isinstance(values, tuple) or (required and not values) or len(set(values)) != len(values):
        raise DomainError('invalid_trace', subject)
    for v in values:
        check_id(v, subject)
    return tuple(sorted(values))


def _section(owner, name, kind, subject, required=True):
    values = getattr(owner, name)
    if not isinstance(values, tuple) or not all(isinstance(v, kind) for v in values):
        raise DomainError('invalid_section', subject)
    if required and not values:
        raise DomainError('section_required', subject)
    ids = [v.id for v in values]
    if len(set(ids)) != len(ids):
        raise DomainError('duplicate_element', subject)
    object.__setattr__(owner, name, tuple(sorted(values, key=lambda v: v.id)))


@dataclass(frozen=True)
class Estimate:
    """A bound in minutes, not a point score: the work is expected to take between low and high."""
    low_minutes: int
    high_minutes: int

    def __post_init__(self):
        for v in (self.low_minutes, self.high_minutes):
            if type(v) is not int or v < 1:
                raise DomainError('invalid_estimate', 'estimate')
        if self.low_minutes > self.high_minutes:
            raise DomainError('invalid_estimate', 'estimate')


@dataclass(frozen=True)
class ReadyCriteria:
    scope: str                       # what the task changes, and what it must not touch
    test_strategy: str
    expected_behavior: str
    authorized_actions: tuple        # e.g. 'workspace.write', 'tests.run'
    budget_minutes: int              # the time bound a run of this task may use

    def __post_init__(self):
        check_text(self.scope, 'ready.scope', 4000)
        check_text(self.test_strategy, 'ready.test_strategy', 4000)
        check_text(self.expected_behavior, 'ready.expected_behavior', 4000)
        if not isinstance(self.authorized_actions, tuple) or not self.authorized_actions or \
                len(set(self.authorized_actions)) != len(self.authorized_actions):
            raise DomainError('invalid_actions', 'ready.authorized_actions')
        for a in self.authorized_actions:
            check_ref(a, 'ready.authorized_actions')
        object.__setattr__(self, 'authorized_actions', tuple(sorted(self.authorized_actions)))
        if type(self.budget_minutes) is not int or self.budget_minutes < 1:
            raise DomainError('invalid_budget', 'ready.budget_minutes')


@dataclass(frozen=True)
class WorkPackage:
    id: str
    title: str
    parent_id: str = None

    def __post_init__(self):
        check_id(self.id, 'wbs.id')
        check_text(self.title, 'wbs.title', 300)
        if self.parent_id is not None:
            check_id(self.parent_id, 'wbs.parent_id')
            if self.parent_id == self.id:
                raise DomainError('wbs_cycle', 'wbs.parent_id')


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    work_package_id: str
    requirement_ids: tuple
    element_ids: tuple
    ready: ReadyCriteria
    estimate: Estimate
    depends_on: tuple = ()

    def __post_init__(self):
        check_id(self.id, 'task.id')
        check_text(self.title, 'task.title', 300)
        check_id(self.work_package_id, 'task.work_package_id')
        object.__setattr__(self, 'requirement_ids', _ids(self.requirement_ids, 'task.requirement_ids'))
        object.__setattr__(self, 'element_ids', _ids(self.element_ids, 'task.element_ids'))
        object.__setattr__(self, 'depends_on', _ids(self.depends_on, 'task.depends_on', required=False))
        if self.id in self.depends_on:
            raise DomainError('self_dependency', 'task.depends_on')
        if not isinstance(self.ready, ReadyCriteria):
            raise DomainError('ready_criteria_required', 'task.ready')
        if not isinstance(self.estimate, Estimate):
            raise DomainError('estimate_required', 'task.estimate')
        if self.ready.budget_minutes < self.estimate.high_minutes:
            raise DomainError('budget_below_estimate', 'task.ready.budget_minutes')


@dataclass(frozen=True)
class PlanApproval:
    ref: str
    approver_id: str
    version: int
    content_hash: str


@dataclass(frozen=True)
class Plan:
    project_id: str
    id: str
    baseline: BaselineRef            # the HG-02 freeze
    design: DocRef                   # the HG-03-approved design version
    work_packages: tuple
    tasks: tuple
    version: int = 1
    revision: int = 0
    state: PlanState = PlanState.DRAFT
    approval: PlanApproval = None
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'plan.project_id')
        check_id(self.id, 'plan.id')
        if not isinstance(self.baseline, BaselineRef):
            raise DomainError('baseline_ref_required', 'plan.baseline')
        if not isinstance(self.design, DocRef):
            raise DomainError('design_ref_required', 'plan.design')
        _section(self, 'work_packages', WorkPackage, 'plan.work_packages')
        _section(self, 'tasks', Task, 'plan.tasks')
        if {w.id for w in self.work_packages} & {t.id for t in self.tasks}:
            raise DomainError('duplicate_element', 'plan')
        if type(self.version) is not int or self.version < 1 or type(self.revision) is not int or self.revision < 0:
            raise DomainError('invalid_version', 'plan')
        if not isinstance(self.state, PlanState):
            raise DomainError('invalid_state', 'plan.state')
        if (self.state is PlanState.APPROVED) != (self.approval is not None):
            raise DomainError('approval_only_when_approved', 'plan.approval')
        object.__setattr__(self, 'content_hash', canonical_hash(self.canonical_content()))

    def canonical_content(self):
        return {'project_id': self.project_id, 'id': self.id,
                'baseline': [self.baseline.seq, self.baseline.content_hash],
                'design': [self.design.id, self.design.version, self.design.content_hash],
                'work_packages': [[w.id, w.title, w.parent_id] for w in self.work_packages],
                'tasks': [[t.id, t.title, t.work_package_id, list(t.requirement_ids), list(t.element_ids),
                           list(t.depends_on), [t.ready.scope, t.ready.test_strategy, t.ready.expected_behavior,
                                                list(t.ready.authorized_actions), t.ready.budget_minutes],
                           [t.estimate.low_minutes, t.estimate.high_minutes]] for t in self.tasks]}

    def task(self, task_id):
        for t in self.tasks:
            if t.id == task_id:
                return t
        raise DomainError('unknown_task', 'task.id')


# --- graph checks ---------------------------------------------------------------------------------------------
def dependency_cycles(plan):
    """Task ids that lie on a dependency cycle (unknown dependencies are ignored here), sorted."""
    known = {t.id for t in plan.tasks}
    edges = {t.id: [d for d in t.depends_on if d in known] for t in plan.tasks}
    return tuple(sorted(_on_cycles(edges)))


def _on_cycles(edges):
    """Nodes on a cycle of a directed graph {node: [successor]} (Tarjan's strongly connected components)."""
    index, low, stack, on, out, counter = {}, {}, [], set(), set(), [0]

    def visit(v):
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in edges[v]:
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:              # self-loops are refused at construction (task and WBS)
                out.update(comp)

    for v in sorted(edges):
        if v not in index:
            visit(v)
    return out


def topological_order(plan):
    """Tasks in dependency order (ties by id); refused while the DAG has a cycle or an unknown dependency."""
    known = {t.id for t in plan.tasks}
    if any(d not in known for t in plan.tasks for d in t.depends_on):
        raise DomainError('unknown_dependency', 'plan')
    if dependency_cycles(plan):
        raise DomainError('dependency_cycle', 'plan')
    waiting = {t.id: set(t.depends_on) for t in plan.tasks}
    order = []
    while waiting:
        free = sorted(t for t, deps in waiting.items() if not deps)
        order.extend(free)
        for t in free:
            del waiting[t]
        for deps in waiting.values():
            deps.difference_update(free)
    return tuple(order)


def scope_findings(plan, baseline, prd):
    """MAC-005 scope rule only: every task cites baselined requirements and none on a PRD exclusion."""
    frozen = {r.requirement_id for r in baseline.requirements}
    excluded = prd.excluded_requirements if prd is not None else frozenset()
    found = []
    for t in plan.tasks:
        for r in t.requirement_ids:
            if r in excluded:
                found.append((t.id, 'excluded_requirement'))
            elif r not in frozen:
                found.append((t.id, 'outside_baseline'))
    return found


def blockers(plan, design, adrs, baseline, prd):
    """() when the plan may be approved; else sorted (subject, reason) findings.

    - the plan names the active baseline and the given design exactly, the design is HG-03-approved and the PRD is
      the one the baseline froze (`no_active_baseline`, `cross_project`, `baseline_changed`, `design_changed`,
      `design_not_approved`, `prd_changed`);
    - scope: `excluded_requirement`, `outside_baseline`; each task cites known design elements
      (`unknown_element`) and each of its requirements is served by one of them (`element_not_serving`);
    - structure: `unknown_work_package`, `unknown_parent`, `wbs_cycle`, `empty_work_package`,
      `unknown_dependency`, `dependency_cycle`;
    - coverage: `requirement_not_planned`, `element_not_planned`.
    """
    if baseline is None:
        return (('plan', 'no_active_baseline'),)
    if baseline.project_id != plan.project_id or design.project_id != plan.project_id:
        return (('plan', 'cross_project'),)
    if (baseline.seq, baseline.content_hash) != (plan.baseline.seq, plan.baseline.content_hash):
        return (('plan', 'baseline_changed'),)
    if (design.id, design.version, design.content_hash) != (plan.design.id, plan.design.version,
                                                            plan.design.content_hash):
        return (('plan', 'design_changed'),)
    found = []
    if not design_approved(design, adrs, baseline):
        found.append(('plan', 'design_not_approved'))
    if prd is None or (prd.id, prd.version, prd.content_hash) != (baseline.prd.id, baseline.prd.version,
                                                                  baseline.prd.content_hash):
        found.append(('plan', 'prd_changed'))
        prd = None
    found += scope_findings(plan, baseline, prd)
    elements = {e.id: e for e in design.elements}
    for t in plan.tasks:
        for e in t.element_ids:
            if e not in elements:
                found.append((t.id, 'unknown_element'))
        served = {r for e in t.element_ids if e in elements for r in elements[e].requirement_ids}
        if any(r not in served for r in t.requirement_ids):
            found.append((t.id, 'element_not_serving'))
    wbs = {w.id: w for w in plan.work_packages}
    for t in plan.tasks:
        if t.work_package_id not in wbs:
            found.append((t.id, 'unknown_work_package'))
    for w in plan.work_packages:
        if w.parent_id is not None and w.parent_id not in wbs:
            found.append((w.id, 'unknown_parent'))
    parents = {w.id: [w.parent_id] if w.parent_id in wbs else [] for w in plan.work_packages}
    for w in sorted(_on_cycles(parents)):
        found.append((w, 'wbs_cycle'))
    used = {t.work_package_id for t in plan.tasks} | {w.parent_id for w in plan.work_packages}
    for w in plan.work_packages:
        if w.id not in used:
            found.append((w.id, 'empty_work_package'))
    known = {t.id for t in plan.tasks}
    for t in plan.tasks:
        if any(d not in known for d in t.depends_on):
            found.append((t.id, 'unknown_dependency'))
    for t in dependency_cycles(plan):
        found.append((t, 'dependency_cycle'))
    planned_r = {r for t in plan.tasks for r in t.requirement_ids}
    for r in sorted({r.requirement_id for r in baseline.requirements} - planned_r):
        found.append((r, 'requirement_not_planned'))
    planned_e = {e for t in plan.tasks for e in t.element_ids}
    for e in sorted(set(elements) - planned_e):
        found.append((e, 'element_not_planned'))
    return tuple(sorted(set(found)))


# --- lifecycle ------------------------------------------------------------------------------------------------
def _actor(actor, owner_only=False):
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    if owner_only:
        require_owner(actor, 'plan')
    elif actor.kind is ActorKind.SYSTEM:
        raise DomainError('owner_or_agent_required', 'actor')


def revise(plan, *, actor, expected_revision, **changes):
    """Owner or agent: a new version in DRAFT, approval dropped."""
    _actor(actor)
    check_revision(plan.revision, expected_revision)
    if set(changes) - {'baseline', 'design', 'work_packages', 'tasks'}:
        raise DomainError('unknown_field', 'plan')
    new = replace(plan, **changes, version=plan.version + 1, revision=plan.revision + 1, state=PlanState.DRAFT,
                  approval=None)
    if new.content_hash == plan.content_hash:
        raise DomainError('no_change', 'plan')
    return new


def approve(plan, design, adrs, baseline, prd, *, actor, expected_revision, ref):
    """PLAN-01: owner approval of the backlog, bound to this version and content hash; refused while blocked."""
    _actor(actor, owner_only=True)
    check_revision(plan.revision, expected_revision)
    check_ref(ref, 'approval_ref')
    if plan.state is not PlanState.DRAFT:
        raise DomainError('plan_not_draft', 'plan.state')
    found = blockers(plan, design, adrs, baseline, prd)
    if found:
        raise DomainError('plan_blocked', found[0][1], findings=found)
    return replace(plan, state=PlanState.APPROVED, revision=plan.revision + 1,
                   approval=PlanApproval(ref, actor.id, plan.version, plan.content_hash))


def approved(plan, design, adrs, baseline, prd):
    a = plan.approval
    return (plan.state is PlanState.APPROVED and a is not None and a.version == plan.version
            and a.content_hash == plan.content_hash and not blockers(plan, design, adrs, baseline, prd))


def eligible_tasks(plan, design, adrs, baseline, prd, requirements, now, done=frozenset()):
    """§7 BACKLOG -> READY eligibility, computed (not stored): the plan is approved, the task's requirements are
    implementation-eligible now, and every dependency is in `done` (accepted tasks; none exist before P06).
    Returns {task id: () if eligible else sorted reasons}. The acceptance oracle joins in `acceptance.ready_tasks`."""
    if not approved(plan, design, adrs, baseline, prd):
        return {t.id: ('plan_not_approved',) for t in plan.tasks}
    reqs = {r.id: r for r in requirements if r.project_id == plan.project_id}
    out = {}
    for t in plan.tasks:
        why = set()
        if t.id in done:
            why.add('already_done')
        for r in t.requirement_ids:
            if r not in reqs or not implementation_eligible(reqs[r], now):
                why.add('requirement_not_approved')
        if any(d not in done for d in t.depends_on):
            why.add('waiting_on_dependency')
        out[t.id] = tuple(sorted(why))
    return out


# --- canonical form -------------------------------------------------------------------------------------------
def plan_canonical(plan):
    a = plan.approval
    return {**plan.canonical_content(), 'version': plan.version, 'revision': plan.revision,
            'state': plan.state.value,
            'approval': None if a is None else [a.ref, a.approver_id, a.version, a.content_hash]}


def plan_from_canonical(data):
    try:
        a = data.get('approval')
        return Plan(
            data['project_id'], data['id'], BaselineRef(*data['baseline']), DocRef(*data['design']),
            tuple(WorkPackage(i, t, p) for i, t, p in data['work_packages']),
            tuple(Task(i, ti, wp, tuple(rq), tuple(el), ReadyCriteria(s, ts, eb, tuple(aa), bm), Estimate(lo, hi),
                       tuple(dp))
                  for i, ti, wp, rq, el, dp, (s, ts, eb, aa, bm), (lo, hi) in data['tasks']),
            data['version'], data['revision'], PlanState(data['state']),
            None if a is None else PlanApproval(*a))
    except DomainError:
        raise                                   # the record's own refusal, as it gave it
    except (KeyError, TypeError, ValueError, AttributeError):
        raise DomainError('malformed_plan', 'plan') from None
