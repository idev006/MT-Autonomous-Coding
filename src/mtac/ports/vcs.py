"""Version-control port (MAC-016 GIT-01): attempt workspaces and immutable candidates.

A candidate is an exact commit (and tree) created by the trusted side from what the agent left in its workspace;
its ref is write-once. Verification and publication always re-check the ref against the exact SHA (no swap between
verification and publishing, blueprint §8)."""
import re
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from mtac.domain.common import check_id, check_ref
from mtac.ports.messages import ContractError

SHA40 = re.compile(r'^[0-9a-f]{40}$')


def check_sha(value, kind):
    if not isinstance(value, str) or not SHA40.match(value):
        raise ContractError('invalid_sha', kind)
    return value


@dataclass(frozen=True)
class AttemptWorkspace:
    project_id: str
    attempt_id: str
    base_commit: str
    path: object                     # absolute Path inside PathManager.workspace_dir(project)

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        check_id(self.attempt_id, 'attempt_id')
        check_sha(self.base_commit, 'base_commit')


@dataclass(frozen=True)
class Candidate:
    project_id: str
    run_id: str
    attempt_id: str
    base_commit: str
    commit: str
    tree: str
    ref: str
    changes: tuple                   # ((status letter, relative path), ...)
    excluded: tuple = ()             # workspace paths left out of the candidate (interpreter caches, C-5)

    def __post_init__(self):
        for name in ('project_id', 'run_id', 'attempt_id'):
            check_id(getattr(self, name), name)
        for name in ('base_commit', 'commit', 'tree'):
            check_sha(getattr(self, name), name)
        check_ref(self.ref, 'ref')
        if not isinstance(self.changes, tuple) or not self.changes:
            raise ContractError('empty_candidate', 'changes')
        if not isinstance(self.excluded, tuple) or not all(isinstance(p, str) for p in self.excluded):
            raise ContractError('invalid_excluded', 'excluded')


@runtime_checkable
class VcsPort(Protocol):
    def prepare(self, project_id, attempt_id, base_commit) -> AttemptWorkspace: ...

    def capture(self, workspace, run_id, when) -> Candidate: ...

    def verify(self, candidate) -> bool: ...

    def export(self, candidate, dest) -> None:
        """Write exactly the candidate commit's files into the empty folder `dest` (no Git metadata)."""
