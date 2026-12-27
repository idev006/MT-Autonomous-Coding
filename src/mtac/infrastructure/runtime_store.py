"""Run-time store (WP-P06-03; blueprint §7; TD-003, TD-004, TD-006): SQLite schema v16 behind `RuntimeStorePort`.

The rules live in `mtac.domain.task`, `domain.lease` and `domain.runtime`; this layer stores what the trusted core
decided, and the database backs the invariants a bug in the core must not break:

- a run's binding (plan, acceptance design, base commit) is fixed once materialized (trigger `binding_fixed`);
- task rows are never deleted, every update advances the revision by exactly one, and plan order, requirements,
  oracle references and max attempts never change; attempts never decrease; `hold` only on BLOCKED;
- dependencies, attempts and checkpoints are write-once; checkpoints are numbered per run without gaps;
- a lease row changes only to the next fence, or to `released` under the same fence (trigger `stale_fence`);
- subscriber offsets only grow (trigger `ack_regressed`) and need the stream head they point into.

Each method takes `tx=` to run inside the caller's transaction (txn.scope). Project isolation: every query names
its project.
"""
import json
import sqlite3
from datetime import datetime, timezone

from mtac.domain.common import DomainError, check_id
from mtac.domain.lease import Action, FailureClass, Lease
from mtac.domain.runtime import Attempt, Checkpoint, RunControl
from mtac.domain.task import TaskRecord, TaskState, validate_dag
from mtac.infrastructure import txn
from mtac.ports.messages import ContractError

_TASK_COLS = ('task_id,plan_order,requirement_ids_json,state,revision,attempts_used,max_attempts,last_failure,'
              'not_before,hold')
_CONTROL_COLS = ('plan_id,plan_version,plan_hash,acceptance_id,acceptance_version,acceptance_hash,base_commit,'
                 'chain_head,stop_intent,pause_intent,final_suite_passed,stop_reason')


def _ts(dt):
    return None if dt is None else dt.astimezone(timezone.utc).isoformat()


def _dt(text):
    return None if text is None else datetime.fromisoformat(text)


def _contract(fn):
    def wrapped(*a, **kw):
        try:
            return fn(*a, **kw)
        except ContractError:
            raise
        except DomainError as exc:
            raise ContractError(exc.reason, exc.subject) from None
    wrapped.__name__, wrapped.__doc__ = fn.__name__, fn.__doc__
    return wrapped


def _exec(w, sql, args, duplicate_reason='duplicate'):
    try:
        return w._c.execute(sql, args)
    except sqlite3.IntegrityError as exc:
        text = str(exc)
        if 'UNIQUE' in text or 'PRIMARY KEY' in text:
            raise ContractError(duplicate_reason, 'id') from None
        if 'FOREIGN KEY' in text:
            raise ContractError('unknown_parent', 'row') from None
        raise ContractError(text.split(':')[0].strip().replace(' ', '_')[:60], 'row') from None


def _refs_json(refs):
    if not isinstance(refs, tuple) or not refs:
        raise ContractError('no_task_oracle', 'oracle_refs')            # TD-003 item 1
    out = []
    for ref in refs:
        if (not isinstance(ref, tuple) or len(ref) != 2 or not all(isinstance(x, str) and x for x in ref)):
            raise ContractError('invalid_oracle_ref', 'oracle_refs')
        out.append(list(ref))
    if len({tuple(r) for r in out}) != len(out):
        raise ContractError('invalid_oracle_ref', 'oracle_refs')
    return json.dumps(sorted(out), separators=(',', ':'))


class SQLiteRuntimeStore:
    """`store` is the trusted SQLiteStore (schema v16)."""

    def __init__(self, store):
        self._store = store

    # --- run binding and control -------------------------------------------------------------------------------
    @_contract
    def bind_run(self, control, tasks, oracle_refs, briefs=None, *, tx=None):
        """run.materialize: the run control plus every runtime task, dependency and brief, in one write. Write-once.
        `briefs` is {task id: (brief text, budget minutes)} as the bound plan version states it (TD-003 R5)."""
        if not isinstance(control, RunControl):
            raise ContractError('not_a_control', 'control')
        tasks = tuple(tasks)
        if not tasks or not all(isinstance(t, TaskRecord) for t in tasks):
            raise ContractError('no_tasks', 'tasks')
        validate_dag(tasks)                                                 # DAG-01 before anything is stored
        for t in tasks:
            if (t.project_id, t.run_id) != (control.project_id, control.run_id):
                raise ContractError('scope_mismatch', 'tasks')
            if t.state is not TaskState.BACKLOG or t.revision != 1 or t.attempts_used or t.hold:
                raise ContractError('not_initial', 'tasks')
        if set(oracle_refs) != {t.task_id for t in tasks}:
            raise ContractError('no_task_oracle', 'oracle_refs')
        with txn.scope(self._store, tx, True) as w:
            if w._one('SELECT 1 FROM run WHERE project_id=? AND id=?', (control.project_id, control.run_id)) is None:
                raise ContractError('run.unknown', 'run_id')
            _exec(w, 'INSERT INTO run_control(project_id,run_id,' + _CONTROL_COLS + ') VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (control.project_id, control.run_id) + self._control_values(control), 'already_materialized')
            for t in tasks:
                _exec(w, 'INSERT INTO runtime_task(project_id,run_id,' + _TASK_COLS + ',oracle_refs_json) '
                         'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (t.project_id, t.run_id) + self._task_values(t) + (_refs_json(oracle_refs[t.task_id]),))
            for t in tasks:
                for d in t.depends_on:
                    _exec(w, 'INSERT INTO runtime_dependency VALUES (?,?,?,?)', (t.project_id, t.run_id, t.task_id, d))
            for tid, (brief, budget) in sorted((briefs or {}).items()):
                if tid not in {t.task_id for t in tasks} or not isinstance(brief, str) or type(budget) is not int:
                    raise ContractError('invalid_brief', 'briefs')
                _exec(w, 'INSERT INTO runtime_brief VALUES (?,?,?,?,?)',
                      (control.project_id, control.run_id, tid, brief, budget))

    @_contract
    def brief(self, project_id, run_id, task_id, *, tx=None):
        """(brief text, budget minutes) bound at materialize, or None."""
        with txn.scope(self._store, tx, False) as w:
            row = w._one('SELECT brief,budget_minutes FROM runtime_brief WHERE project_id=? AND run_id=? AND task_id=?',
                         (project_id, run_id, task_id))
        return None if row is None else (row[0], row[1])

    @staticmethod
    def _control_values(c):
        return (c.plan_id, c.plan_version, c.plan_hash, c.acceptance_id, c.acceptance_version, c.acceptance_hash,
                c.base_commit, c.chain_head, int(c.stop_intent), int(c.pause_intent), int(c.final_suite_passed),
                c.stop_reason)

    @staticmethod
    def _task_values(t):
        return (t.task_id, t.plan_order, json.dumps(list(t.requirement_ids)), t.state.value, t.revision,
                t.attempts_used, t.max_attempts, t.last_failure, _ts(t.not_before), int(t.hold))

    @_contract
    def control(self, project_id, run_id, *, tx=None):
        with txn.scope(self._store, tx, False) as w:
            row = w._one('SELECT ' + _CONTROL_COLS + ' FROM run_control WHERE project_id=? AND run_id=?',
                         (project_id, run_id))
        if row is None:
            return None
        return RunControl(project_id, run_id, row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7],
                          bool(row[8]), bool(row[9]), bool(row[10]), row[11])

    @_contract
    def put_control(self, control, *, tx=None):
        if not isinstance(control, RunControl):
            raise ContractError('not_a_control', 'control')
        with txn.scope(self._store, tx, True) as w:
            cur = _exec(w, 'UPDATE run_control SET chain_head=?, stop_intent=?, pause_intent=?, final_suite_passed=?, '
                           'stop_reason=? WHERE project_id=? AND run_id=? AND plan_hash=? AND acceptance_hash=? '
                           'AND base_commit=?',
                        (control.chain_head, int(control.stop_intent), int(control.pause_intent),
                         int(control.final_suite_passed), control.stop_reason, control.project_id, control.run_id,
                         control.plan_hash, control.acceptance_hash, control.base_commit))
            if cur.rowcount != 1:
                raise ContractError('binding_fixed', 'control')

    # --- tasks -----------------------------------------------------------------------------------------------------
    @_contract
    def tasks(self, project_id, run_id, *, tx=None):
        with txn.scope(self._store, tx, False) as w:
            rows = w._c.execute('SELECT ' + _TASK_COLS + ' FROM runtime_task WHERE project_id=? AND run_id=? '
                                'ORDER BY plan_order,task_id', (project_id, run_id)).fetchall()
            deps = {}
            for tid, dep in w._c.execute('SELECT task_id,depends_on FROM runtime_dependency WHERE project_id=? '
                                         'AND run_id=? ORDER BY task_id,depends_on', (project_id, run_id)):
                deps.setdefault(tid, []).append(dep)
        return tuple(TaskRecord(project_id, run_id, r[0], r[1], tuple(json.loads(r[2])), tuple(deps.get(r[0], ())),
                                TaskState(r[3]), r[4], r[5], r[6], r[7], _dt(r[8]), bool(r[9])) for r in rows)

    @_contract
    def oracle_refs(self, project_id, run_id, *, tx=None):
        with txn.scope(self._store, tx, False) as w:
            rows = w._c.execute('SELECT task_id,oracle_refs_json FROM runtime_task WHERE project_id=? AND run_id=? '
                                'ORDER BY task_id', (project_id, run_id)).fetchall()
        return {r[0]: tuple(tuple(x) for x in json.loads(r[1])) for r in rows}

    @_contract
    def put_task(self, task, *, tx=None):
        if not isinstance(task, TaskRecord):
            raise ContractError('not_a_task', 'task')
        with txn.scope(self._store, tx, True) as w:
            cur = _exec(w, 'UPDATE runtime_task SET state=?, revision=?, attempts_used=?, last_failure=?, not_before=?, '
                           'hold=? WHERE project_id=? AND run_id=? AND task_id=? AND revision=?',
                        (task.state.value, task.revision, task.attempts_used, task.last_failure, _ts(task.not_before),
                         int(task.hold), task.project_id, task.run_id, task.task_id, task.revision - 1))
            if cur.rowcount != 1:
                raise ContractError('stale_revision', 'task')

    # --- leases and attempts -------------------------------------------------------------------------------------
    @_contract
    def lease(self, project_id, run_id, task_id, *, tx=None):
        with txn.scope(self._store, tx, False) as w:
            row = w._one('SELECT holder,fence,expires_at,released FROM lease WHERE project_id=? AND run_id=? '
                         'AND task_id=?', (project_id, run_id, task_id))
        return None if row is None else Lease(project_id, task_id, run_id, row[0], row[1], _dt(row[2]), bool(row[3]))

    @_contract
    def put_lease(self, lease, *, tx=None):
        if not isinstance(lease, Lease):
            raise ContractError('not_a_lease', 'lease')
        with txn.scope(self._store, tx, True) as w:
            args = (lease.holder, lease.fence, _ts(lease.expires_at), int(lease.released))
            if lease.fence == 1 and not lease.released:
                _exec(w, 'INSERT INTO lease(project_id,run_id,task_id,holder,fence,expires_at,released) '
                         'VALUES (?,?,?,?,?,?,?)', (lease.project_id, lease.run_id, lease.task_id) + args, 'stale_fence')
            else:
                cur = _exec(w, 'UPDATE lease SET holder=?, fence=?, expires_at=?, released=? WHERE project_id=? '
                               'AND run_id=? AND task_id=?', args + (lease.project_id, lease.run_id, lease.task_id))
                if cur.rowcount != 1:
                    raise ContractError('stale_fence', 'lease')

    @_contract
    def add_attempt(self, attempt, *, tx=None):
        if not isinstance(attempt, Attempt):
            raise ContractError('not_an_attempt', 'attempt')
        with txn.scope(self._store, tx, True) as w:
            _exec(w, 'INSERT INTO attempt VALUES (?,?,?,?,?,?,?,?)',
                  (attempt.project_id, attempt.attempt_id, attempt.run_id, attempt.task_id, attempt.ordinal,
                   attempt.fence, attempt.base_commit, _ts(attempt.started_at)), 'duplicate_attempt')

    @_contract
    def attempts(self, project_id, run_id, task_id, *, tx=None):
        with txn.scope(self._store, tx, False) as w:
            rows = w._c.execute('SELECT attempt_id,ordinal,fence,base_commit,started_at FROM attempt WHERE '
                                'project_id=? AND run_id=? AND task_id=? ORDER BY ordinal',
                                (project_id, run_id, task_id)).fetchall()
        return tuple(Attempt(project_id, run_id, task_id, r[0], r[1], r[2], r[3], _dt(r[4])) for r in rows)

    # --- checkpoints ---------------------------------------------------------------------------------------------
    @_contract
    def add_checkpoint(self, cp, *, tx=None):
        if not isinstance(cp, Checkpoint):
            raise ContractError('not_a_checkpoint', 'checkpoint')
        with txn.scope(self._store, tx, True) as w:
            _exec(w, 'INSERT INTO checkpoint VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (cp.project_id, cp.run_id, cp.seq, cp.task_id, cp.from_state.value, cp.to_state.value,
                   cp.task_revision, cp.attempt_id, cp.fence, cp.candidate_sha, cp.provider_ref, cp.journal_seq,
                   None if cp.action is None else cp.action.value,
                   None if cp.failure_class is None else cp.failure_class.value, _ts(cp.at)), 'checkpoint_gap')

    @_contract
    def checkpoints(self, project_id, run_id, *, tx=None):
        with txn.scope(self._store, tx, False) as w:
            rows = w._c.execute('SELECT seq,task_id,from_state,to_state,task_revision,attempt_id,fence,candidate_sha,'
                                'provider_ref,journal_seq,action,failure_class,at FROM checkpoint WHERE project_id=? '
                                'AND run_id=? ORDER BY seq', (project_id, run_id)).fetchall()
        return tuple(Checkpoint(project_id, run_id, r[0], r[1], TaskState(r[2]), TaskState(r[3]), r[4], r[5], r[6],
                                r[7], r[8], r[9], None if r[10] is None else Action(r[10]),
                                None if r[11] is None else FailureClass(r[11]), _dt(r[12])) for r in rows)

    # --- subscriber offsets (TD-004) ----------------------------------------------------------------------------
    @_contract
    def last_ack(self, project_id, subscriber_id, stream_id, *, tx=None):
        with txn.scope(self._store, tx, False) as w:
            row = w._one('SELECT last_ack FROM subscriber_offset WHERE project_id=? AND subscriber_id=? AND '
                         'stream_id=? AND epoch=?', (project_id, subscriber_id, stream_id, w._epoch))
        return 0 if row is None else row[0]

    @_contract
    def ack(self, project_id, subscriber_id, stream_id, epoch, seq, *, tx=None):
        """last_ack = max(last_ack, seq). Refused: another epoch (`resync_required`, TD-004 R7), no stream head yet
        (`nothing_to_ack`, R8), a cursor ahead of the head (`resync_required`)."""
        check_id(project_id, 'project_id')
        if type(seq) is not int or seq < 0:
            raise ContractError('invalid_sequence', 'seq')
        with txn.scope(self._store, tx, True) as w:
            if epoch != w._epoch:
                raise ContractError('resync_required', 'epoch')
            head = w._one('SELECT last_seq FROM stream_head WHERE project_id=? AND stream_id=? AND epoch=?',
                          (project_id, stream_id, w._epoch))
            if head is None:
                raise ContractError('nothing_to_ack', 'stream_id')
            if seq > head[0]:
                raise ContractError('resync_required', 'seq')
            _exec(w, 'INSERT INTO subscriber_offset VALUES (?,?,?,?,?) ON CONFLICT(project_id,subscriber_id,stream_id,'
                     'epoch) DO UPDATE SET last_ack=max(last_ack, excluded.last_ack)',
                  (project_id, subscriber_id, stream_id, w._epoch, seq))
            return w._one('SELECT last_ack FROM subscriber_offset WHERE project_id=? AND subscriber_id=? AND '
                          'stream_id=? AND epoch=?', (project_id, subscriber_id, stream_id, w._epoch))[0]
