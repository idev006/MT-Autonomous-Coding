"""Research workflow store (WP-P04-07; blueprint §5 Research workflow; INT-05, MAC-003).

SQLite schema v8, behind `ResearchWorkflowStorePort`. The rules live in `mtac.domain.research_workflow`; this layer
stores what the trusted workflow decided, and the database backs the order:

- **Steps** are write-once and numbered without gaps, OPENED first. No step is stored after the question's outcome.
- **Knowledge links:** a knowledge record is linked once to the question it was proposed from, and only after its
  first version exists.
- **Outcome:** one per question, write-once. A KNOWLEDGE outcome needs a record linked to the same question whose
  current version is APPROVED (trigger), on top of the domain check that it is trusted now.
- **Project isolation:** every query names its project. Each method takes `tx=` to run inside the caller's
  transaction.
"""
import json
import sqlite3
from datetime import datetime, timezone

from mtac.domain.common import ActorKind, DomainError, check_id
from mtac.domain.research_workflow import Outcome, OutcomeKind, Step, StepKind
from mtac.infrastructure import txn
from mtac.ports.messages import ContractError


def _ts(dt):
    return dt.astimezone(timezone.utc).isoformat()


def _dt(text):
    return datetime.fromisoformat(text)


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


def _execute(w, sql, args, duplicate_reason):
    try:
        w._c.execute(sql, args)
    except sqlite3.IntegrityError as exc:
        text = str(exc)
        if 'UNIQUE' in text or 'PRIMARY KEY' in text:
            raise ContractError(duplicate_reason, 'id') from None
        if 'FOREIGN KEY' in text:
            raise ContractError('unknown_question', 'question_id') from None
        raise ContractError(text.split(':')[0].strip().replace(' ', '_')[:60], 'row') from None


class SQLiteWorkflowStore:
    """`store` is the trusted SQLiteStore (schema v8)."""

    def __init__(self, store):
        self._store = store

    # --- writes ------------------------------------------------------------------------------------------------------
    @_contract
    def add_step(self, step, *, tx=None):
        if not isinstance(step, Step):
            raise ContractError('not_a_step', 'step')
        with txn.scope(self._store, tx, True) as w:
            _execute(w, 'INSERT INTO research_step VALUES (?,?,?,?,?,?,?,?)',
                     (step.project_id, step.question_id, step.seq, step.kind.value, step.ref, step.actor_kind.value,
                      step.actor_id, _ts(step.at)), 'duplicate_step')
        return step

    @_contract
    def link_knowledge(self, project_id, record_id, question_id, *, tx=None):
        with txn.scope(self._store, tx, True) as w:
            _execute(w, 'INSERT INTO research_knowledge_link VALUES (?,?,?)',
                     (check_id(project_id, 'project_id'), check_id(record_id, 'record_id'),
                      check_id(question_id, 'question_id')), 'duplicate_link')

    @_contract
    def close(self, outcome, *, tx=None):
        if not isinstance(outcome, Outcome):
            raise ContractError('not_an_outcome', 'outcome')
        with txn.scope(self._store, tx, True) as w:
            _execute(w, 'INSERT INTO research_outcome VALUES (?,?,?,?,?,?,?,?,?)',
                     (outcome.project_id, outcome.question_id, outcome.kind.value, outcome.record_id,
                      json.dumps(list(outcome.finding_ids)), outcome.summary, outcome.actor_kind.value,
                      outcome.actor_id, _ts(outcome.closed_at)), 'question_closed')
        return outcome

    # --- reads -------------------------------------------------------------------------------------------------------
    @_contract
    def steps(self, project_id, question_id, *, tx=None):
        with txn.scope(self._store, tx, False) as r:
            rows = r._c.execute('SELECT * FROM research_step WHERE project_id=? AND question_id=? ORDER BY seq',
                                (check_id(project_id, 'project_id'),
                                 check_id(question_id, 'question_id'))).fetchall()
        return tuple(Step(p, q, seq, StepKind(k), ref, ActorKind(ak), aid, _dt(at))
                     for p, q, seq, k, ref, ak, aid, at in rows)

    @_contract
    def outcome(self, project_id, question_id, *, tx=None):
        with txn.scope(self._store, tx, False) as r:
            row = r._c.execute('SELECT * FROM research_outcome WHERE project_id=? AND question_id=?',
                               (check_id(project_id, 'project_id'), check_id(question_id, 'question_id'))).fetchone()
        if row is None:
            return None
        return Outcome(row[0], row[1], OutcomeKind(row[2]), row[5], ActorKind(row[6]), row[7], _dt(row[8]), row[3],
                       tuple(json.loads(row[4])))

    @_contract
    def knowledge_question(self, project_id, record_id, *, tx=None):
        """The question a knowledge record was proposed from, or None."""
        with txn.scope(self._store, tx, False) as r:
            row = r._c.execute('SELECT question_id FROM research_knowledge_link WHERE project_id=? AND record_id=?',
                               (check_id(project_id, 'project_id'), check_id(record_id, 'record_id'))).fetchone()
        return row[0] if row else None

    @_contract
    def question_knowledge(self, project_id, question_id, *, tx=None):
        with txn.scope(self._store, tx, False) as r:
            rows = r._c.execute('SELECT record_id FROM research_knowledge_link WHERE project_id=? AND question_id=? '
                                'ORDER BY record_id', (check_id(project_id, 'project_id'),
                                                       check_id(question_id, 'question_id'))).fetchall()
        return tuple(x for x, in rows)

    @_contract
    def question_sources(self, project_id, question_id, *, tx=None):
        with txn.scope(self._store, tx, False) as r:
            rows = r._c.execute('SELECT id FROM research_source WHERE project_id=? AND question_id=? ORDER BY id',
                                (check_id(project_id, 'project_id'), check_id(question_id, 'question_id'))).fetchall()
        return tuple(x for x, in rows)

    @_contract
    def question_findings(self, project_id, question_id, *, tx=None):
        with txn.scope(self._store, tx, False) as r:
            rows = r._c.execute('SELECT id FROM research_finding WHERE project_id=? AND question_id=? ORDER BY id',
                                (check_id(project_id, 'project_id'), check_id(question_id, 'question_id'))).fetchall()
        return tuple(x for x, in rows)
