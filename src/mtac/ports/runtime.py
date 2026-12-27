"""Run-time store port (WP-P06-03; blueprint §7; TD-003, TD-004, TD-006). Implemented by
`mtac.infrastructure.runtime_store.SQLiteRuntimeStore`. Every call names its project and takes `tx=` to run inside the
caller's transaction, so a task transition commits with its checkpoint and its journal event, or not at all
(MT-CP §4 "atomic state + event update"). Errors are ContractError with stable reasons."""
from typing import Protocol, runtime_checkable


@runtime_checkable
class RuntimeStorePort(Protocol):
    def bind_run(self, control, tasks, oracle_refs, briefs=None, *, tx=None) -> None: ...   # run.materialize

    def brief(self, project_id, run_id, task_id, *, tx=None): ...               # (brief, budget minutes) or None

    def control(self, project_id, run_id, *, tx=None): ...                      # RunControl or None

    def put_control(self, control, *, tx=None) -> None: ...                     # intents / chain head / final

    def tasks(self, project_id, run_id, *, tx=None) -> tuple: ...               # TaskRecords in plan order

    def oracle_refs(self, project_id, run_id, *, tx=None) -> dict: ...          # {task id: ((path, test id), ...)}

    def put_task(self, task, *, tx=None) -> None: ...                           # revision must be the next one

    def lease(self, project_id, run_id, task_id, *, tx=None): ...               # Lease or None

    def put_lease(self, lease, *, tx=None) -> None: ...                         # new fence or release only

    def add_attempt(self, attempt, *, tx=None) -> None: ...

    def attempts(self, project_id, run_id, task_id, *, tx=None) -> tuple: ...

    def add_checkpoint(self, checkpoint, *, tx=None) -> None: ...               # seq must be the next one

    def checkpoints(self, project_id, run_id, *, tx=None) -> tuple: ...

    def last_ack(self, project_id, subscriber_id, stream_id, *, tx=None) -> int: ...

    def ack(self, project_id, subscriber_id, stream_id, epoch, seq, *, tx=None) -> int: ...
