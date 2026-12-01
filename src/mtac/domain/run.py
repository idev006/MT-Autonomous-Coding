"""Run lifecycle (blueprint §7; specs/v060/state-machines.json `run`, a test keeps them identical).
Only the trusted core moves a run; undeclared transitions are denied; a run's contract hash never changes
(a scope change needs a new run under change control, ADV-04)."""
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum

from mtac.domain.common import HEX64, DomainError, check_aware, check_id


class RunState(Enum):
    INITIALIZING = 'INITIALIZING'
    RUNNING = 'RUNNING'
    PAUSED = 'PAUSED'
    RECOVERING = 'RECOVERING'
    COMPLETED = 'COMPLETED'
    STOPPED = 'STOPPED'


R = RunState
RUN_EDGES = frozenset({
    (R.INITIALIZING, R.RUNNING), (R.INITIALIZING, R.STOPPED), (R.RUNNING, R.PAUSED), (R.PAUSED, R.RUNNING),
    (R.RUNNING, R.RECOVERING), (R.RECOVERING, R.RUNNING), (R.RUNNING, R.COMPLETED), (R.RUNNING, R.STOPPED),
    (R.PAUSED, R.STOPPED), (R.RECOVERING, R.STOPPED),
})
RUN_TERMINAL = frozenset({R.COMPLETED, R.STOPPED})


@dataclass(frozen=True)
class RunRecord:
    project_id: str
    run_id: str
    state: RunState
    revision: int
    contract_hash: str
    created_at: datetime

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        check_id(self.run_id, 'run_id')
        if not isinstance(self.state, RunState):
            raise DomainError('invalid_state', 'state')
        if type(self.revision) is not int or self.revision < 1:
            raise DomainError('invalid_revision', 'revision')
        if not isinstance(self.contract_hash, str) or not HEX64.match(self.contract_hash):
            raise DomainError('invalid_hash', 'contract_hash')
        check_aware(self.created_at, 'created_at')

    @property
    def active(self):
        return self.state not in RUN_TERMINAL


def transition_run(run, target, expected_revision):
    if run.revision != expected_revision:
        raise DomainError('stale_revision', 'run')
    if (run.state, target) not in RUN_EDGES:
        raise DomainError('illegal_transition', 'run')
    return replace(run, state=target, revision=run.revision + 1)
