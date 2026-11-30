"""MAC-001 project manager: scoped project lifecycle (blueprint §6 human gates, §7 project states).

specs/v060/state-machines.json lists the project lifecycle as unresolved; the edges below are derived
from §6/§7 and recorded as a proposal in docs/discovery/P02_STATE_MODEL.md.
"""
from dataclasses import dataclass, replace
from enum import Enum

from mtac.domain.common import (Actor, DomainError, check_id, check_ref, check_revision, check_same_project,
                                check_text, require_owner)


class ProjectState(Enum):
    DISCOVERY = 'DISCOVERY'
    DESIGN = 'DESIGN'
    APPROVED = 'APPROVED'
    DEVELOPMENT = 'DEVELOPMENT'
    RELEASED = 'RELEASED'


S = ProjectState
# (from, to) -> human gate that must authorize it. Anything not listed is rejected.
PROJECT_EDGES = {
    (S.DISCOVERY, S.DESIGN): 'HG-02',       # approved requirement baseline
    (S.DESIGN, S.APPROVED): 'HG-03',        # material architecture approved
    (S.APPROVED, S.DEVELOPMENT): 'HG-05',   # run policy approved
    (S.DEVELOPMENT, S.RELEASED): 'HG-07',   # merge/release authorized
    (S.DESIGN, S.DISCOVERY): 'HG-08',       # change request reopens an earlier stage
    (S.APPROVED, S.DESIGN): 'HG-08',
    (S.DEVELOPMENT, S.DESIGN): 'HG-08',
    (S.RELEASED, S.DISCOVERY): 'HG-08',     # S24 maintenance: governed change
}


@dataclass(frozen=True)
class Project:
    id: str
    name: str
    state: ProjectState = ProjectState.DISCOVERY
    revision: int = 0

    def __post_init__(self):
        check_id(self.id, 'project.id')
        check_text(self.name, 'project.name', 200)
        if not isinstance(self.state, ProjectState):
            raise DomainError('invalid_state', 'project.state')


@dataclass(frozen=True)
class GateApproval:
    gate: str
    ref: str               # approval register reference, e.g. MAC-APP-009
    approver: Actor
    project_id: str

    def __post_init__(self):
        check_ref(self.gate, 'gate')
        check_ref(self.ref, 'approval.ref')


@dataclass(frozen=True)
class ProjectStateChanged:
    project_id: str
    from_state: ProjectState
    to_state: ProjectState
    revision: int
    gate: str
    approval_ref: str
    actor_id: str


def transition(project, to, *, expected_revision, approval, baseline=None):
    """Move a project along a declared edge, authorized by the owner at the edge's gate."""
    check_revision(project.revision, expected_revision)
    gate = PROJECT_EDGES.get((project.state, to))
    if gate is None:
        raise DomainError('undeclared_transition', project.state.value + '->' + getattr(to, 'value', str(to)))
    if not isinstance(approval, GateApproval):
        raise DomainError('approval_required', gate)
    require_owner(approval.approver, gate)
    check_same_project(approval.project_id, project.id, 'approval')
    if approval.gate != gate:
        raise DomainError('wrong_gate', gate)
    if gate == 'HG-02' and not (baseline is not None and baseline.ready):
        raise DomainError('baseline_not_ready', gate)
    new = replace(project, state=to, revision=project.revision + 1)
    return new, ProjectStateChanged(project.id, project.state, to, new.revision, gate, approval.ref,
                                    approval.approver.id)


class ProjectRegistry:
    """In-memory registry of many projects; each project is addressed only by its own ID (scope)."""

    def __init__(self):
        self._projects = {}

    def register(self, project):
        if not isinstance(project, Project) or project.revision != 0 or project.state is not S.DISCOVERY:
            raise DomainError('invalid_new_project')
        if project.id in self._projects:
            raise DomainError('duplicate_project', 'project.id')
        self._projects[project.id] = project
        return project

    def get(self, project_id):
        try:
            return self._projects[project_id]
        except KeyError:
            raise DomainError('unknown_project') from None

    def apply(self, new_project, expected_revision):
        """Store the result of transition(); CAS on the stored revision."""
        current = self.get(new_project.id)
        check_revision(current.revision, expected_revision)
        if new_project.revision != expected_revision + 1:
            raise DomainError('revision_not_incremented')
        self._projects[new_project.id] = new_project
        return new_project

    def ids(self):
        return tuple(sorted(self._projects))
