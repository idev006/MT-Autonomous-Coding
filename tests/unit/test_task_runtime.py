"""WP-P06-01: runtime task lifecycle and DAG-01 (blueprint §7; specs/v060/state-machines.json `task`)."""
import json
import random
import unittest
from pathlib import Path

from mtac.domain.common import DomainError
from mtac.domain.task import (clear_hold, PIPELINE, pipeline_busy, MAX_ATTEMPTS, TASK_EDGES, TASK_TERMINAL, TaskRecord, TaskState,
                              blocked_by_dependency, dag_findings, next_ready, promotable, run_progress,
                              transition_task, validate_dag)

ROOT = Path(__file__).resolve().parents[2]
S = TaskState
HEX = 'a' * 64


def task(tid, deps=(), state=S.BACKLOG, order=None, revision=1, **kw):
    return TaskRecord('p1', 'run-1', tid, order if order is not None else int(tid.split('-')[1]), ('req-1',),
                      tuple(deps), state, revision, **kw)


class SpecIdentity(unittest.TestCase):
    def test_edges_states_and_terminals_match_the_spec(self):
        spec = json.loads((ROOT / 'specs' / 'v060' / 'state-machines.json').read_text(encoding='utf-8'))['task']
        self.assertEqual({(a, b) for a, b, *_ in spec['edges']}, {(a.value, b.value) for a, b in TASK_EDGES})
        self.assertEqual(set(spec['terminal']), {s.value for s in TASK_TERMINAL})
        self.assertEqual(spec['initial'], S.BACKLOG.value)
        self.assertTrue(all(who == 'core' for _, _, who, _ in spec['edges']))

    def test_states_match_the_persistence_spec(self):
        sql = (ROOT / 'specs' / 'v060' / 'persistence.sql').read_text(encoding='utf-8')
        line = next(l for l in sql.splitlines() if "state IN ('BACKLOG'" in l)
        self.assertEqual({s.value for s in S}, set(line.split('IN (')[1].split(')')[0].replace("'", '').split(',')))

    def test_max_attempts_matches_blueprint_and_schema(self):
        self.assertEqual(MAX_ATTEMPTS, 3)


class Record(unittest.TestCase):
    def test_valid_record(self):
        t = task('t-1')
        self.assertEqual(t.attempts_left, 3)
        self.assertFalse(t.terminal)

    def test_invalid_fields_are_refused(self):
        cases = [dict(revision=0), dict(attempts_used=4), dict(max_attempts=4), dict(max_attempts=0),
                 dict(last_failure='xyz'), dict(attempts_used=-1)]
        for kw in cases:
            with self.subTest(kw=kw), self.assertRaises(DomainError):
                task('t-1', **kw)
        with self.assertRaises(DomainError):
            task('t-1', deps=('t-1',))
        with self.assertRaises(DomainError):
            task('t-1', deps=('t-2', 't-2'))
        with self.assertRaises(DomainError):
            TaskRecord('p1', 'run-1', 't-1', 0, (), (), S.BACKLOG, 1)          # no requirement trace
        with self.assertRaises(DomainError):
            TaskRecord('p1', 'run-1', 't-1', 0, ('req-1',), (), 'BACKLOG', 1)  # not an enum


class Transitions(unittest.TestCase):
    def test_every_declared_edge_is_allowed_and_bumps_revision(self):
        for a, b in TASK_EDGES:
            with self.subTest(edge=(a, b)):
                t = task('t-1', state=a, revision=4, attempts_used=1)
                n = transition_task(t, b, 4)
                self.assertEqual((n.state, n.revision), (b, 5))

    def test_every_undeclared_edge_is_denied(self):
        for a in S:
            for b in S:
                if (a, b) in TASK_EDGES:
                    continue
                with self.subTest(edge=(a, b)), self.assertRaises(DomainError) as cm:
                    transition_task(task('t-1', state=a), b, 1)
                self.assertEqual(cm.exception.reason, 'illegal_transition')

    def test_terminal_states_have_no_exit(self):
        self.assertFalse({a for a, _ in TASK_EDGES} & TASK_TERMINAL)

    def test_stale_revision(self):
        with self.assertRaises(DomainError) as cm:
            transition_task(task('t-1', state=S.BACKLOG, revision=2), S.READY, 1)
        self.assertEqual(cm.exception.reason, 'stale_revision')

    def test_blocked_to_ready_needs_attempts_left(self):
        done = task('t-1', state=S.BLOCKED, attempts_used=3)
        with self.assertRaises(DomainError) as cm:
            transition_task(done, S.READY, 1)
        self.assertEqual(cm.exception.reason, 'attempts_exhausted')
        self.assertIs(transition_task(task('t-1', state=S.BLOCKED, attempts_used=2), S.READY, 1).state, S.READY)

    def test_only_attempts_and_failure_change_with_a_transition(self):
        n = transition_task(task('t-1', state=S.READY), S.IMPLEMENTING, 1, attempts_used=1)
        self.assertEqual(n.attempts_used, 1)
        n = transition_task(n, S.BLOCKED, 2, last_failure=HEX)
        self.assertEqual(n.last_failure, HEX)
        with self.assertRaises(DomainError):
            transition_task(task('t-1', state=S.READY), S.IMPLEMENTING, 1, state=S.ACCEPTED)
        with self.assertRaises(DomainError):
            transition_task(task('t-1', state=S.READY), S.IMPLEMENTING, 1, revision=9)


class Dag(unittest.TestCase):
    def test_valid_dag_orders_by_plan_order_then_id(self):
        ts = [task('t-3', ('t-1',), order=2), task('t-1', order=0), task('t-2', ('t-1',), order=1)]
        self.assertEqual([t.task_id for t in validate_dag(ts)], ['t-1', 't-2', 't-3'])

    def test_unknown_and_duplicate(self):
        self.assertEqual(dag_findings([task('t-1', ('t-9',))]), [('t-1', 'unknown_dependency')])
        self.assertIn(('t-1', 'duplicate_task'), dag_findings([task('t-1'), task('t-1')]))

    def test_cycle_names_every_member(self):
        ts = [task('t-1', ('t-3',)), task('t-2', ('t-1',)), task('t-3', ('t-2',)), task('t-4', ('t-1',))]
        f = dag_findings(ts)
        self.assertEqual(f, [('t-1', 'dependency_cycle'), ('t-2', 'dependency_cycle'), ('t-3', 'dependency_cycle')])
        with self.assertRaises(DomainError) as cm:
            validate_dag(ts)
        self.assertEqual(cm.exception.reason, 'invalid_dag')
        self.assertEqual(list(cm.exception.findings), f)

    def test_random_graphs(self):
        """DAG-01 property: forward-only graphs are always valid; one back edge always yields a cycle finding."""
        rng = random.Random(6)
        for _ in range(300):
            n = rng.randint(2, 12)
            deps = {i: tuple(sorted({f't-{j}' for j in range(1, i) if rng.random() < 0.3})) for i in range(1, n + 1)}
            ts = [task(f't-{i}', deps[i]) for i in deps]
            self.assertEqual(dag_findings(ts), [])
            a, b = sorted(rng.sample(range(1, n + 1), 2))
            # b depends (directly or not) on a only if a path exists; force one: b -> a, then a -> b
            ts2 = [task(f't-{i}', tuple(sorted(set(deps[i]) | ({f't-{a}'} if i == b else set())
                                              | ({f't-{b}'} if i == a else set())))) for i in deps]
            self.assertIn((f't-{a}', 'dependency_cycle'), dag_findings(ts2))


class Selection(unittest.TestCase):
    def test_promotable_and_next_ready(self):
        ts = [task('t-1', state=S.ACCEPTED), task('t-2', ('t-1',)), task('t-3', ('t-2',)),
              task('t-4', ('t-1',), state=S.READY), task('t-5', state=S.READY)]
        self.assertEqual([t.task_id for t in promotable(ts)], ['t-2'])
        self.assertEqual(next_ready(ts, None).task_id, 't-4')

    def test_ready_with_unaccepted_dependency_is_not_selected(self):
        self.assertIsNone(next_ready([task('t-1', state=S.BLOCKED, attempts_used=3),
                                      task('t-2', ('t-1',), state=S.READY)], None))

    def test_dead_dependency_blocks_transitively(self):
        ts = [task('t-1', state=S.QUARANTINED), task('t-2', ('t-1',)), task('t-3', ('t-2',)), task('t-4')]
        self.assertEqual(blocked_by_dependency(ts), ('t-2', 't-3'))

    def test_progress(self):
        self.assertEqual(run_progress([task('t-1', state=S.ACCEPTED)]), 'complete')
        self.assertEqual(run_progress([task('t-1', state=S.IMPLEMENTING)]), 'active')
        self.assertEqual(run_progress([task('t-1')]), 'active')                                  # promotable
        self.assertEqual(run_progress([task('t-1', state=S.BLOCKED, attempts_used=1)]), 'active')
        self.assertEqual(run_progress([task('t-1', state=S.BLOCKED, attempts_used=3)]), 'stuck')
        self.assertEqual(run_progress([task('t-1', state=S.CANCELLED), task('t-2', ('t-1',))]), 'stuck')
        self.assertEqual(run_progress([task('t-1', state=S.REVIEWING), task('t-2', ('t-1',))]), 'active')
        self.assertEqual(run_progress([task('t-1', state=S.ACCEPTED), task('t-2', state=S.QUARANTINED),
                                       task('t-3', ('t-2',))]), 'stuck')
        self.assertEqual(run_progress([task('t-1', state=S.BLOCKED, attempts_used=3), task('t-2')]), 'active')

    def test_pipeline_set(self):
        self.assertEqual(PIPELINE, {S.IMPLEMENTING, S.TESTING, S.VERIFYING, S.REVIEWING})

    def test_one_candidate_in_the_pipeline(self):
        """TD-007 M2: while a task is in TESTING or REVIEWING no other task starts, even an independent one."""
        for busy in PIPELINE:
            ts = [task('t-1', state=busy), task('t-2', state=S.READY)]
            self.assertTrue(pipeline_busy(ts))
            self.assertIsNone(next_ready(ts, None))
        self.assertEqual(next_ready([task('t-1', state=S.BLOCKED), task('t-2', state=S.READY)], None).task_id, 't-2')

    def test_backoff_not_before(self):
        from datetime import datetime, timedelta, timezone
        now = datetime(2026, 12, 28, tzinfo=timezone.utc)
        ts = [task('t-1', state=S.READY, not_before=now + timedelta(seconds=30)), task('t-2', state=S.READY)]
        self.assertEqual(next_ready(ts, now).task_id, 't-2')
        self.assertEqual(next_ready(ts[:1], now + timedelta(seconds=30)).task_id, 't-1')
        self.assertIsNone(next_ready(ts[:1], now))
        with self.assertRaises(DomainError):
            task('t-1', not_before=datetime(2026, 12, 28))


if __name__ == '__main__':
    unittest.main()


class Hold(unittest.TestCase):
    """TD-003 T1: a task blocked for good is not retried and lets the run report 'stuck'."""

    def test_hold_blocks_retry_and_progress(self):
        t = transition_task(task('t-1', state=S.IMPLEMENTING, attempts_used=1), S.BLOCKED, 1, hold=True)
        self.assertTrue(t.hold)
        with self.assertRaises(DomainError) as cm:
            transition_task(t, S.READY, t.revision)
        self.assertEqual(cm.exception.reason, 'task_on_hold')
        self.assertEqual(run_progress([t]), 'stuck')
        self.assertEqual(run_progress([t, task('t-2', ('t-1',))]), 'stuck')
        r = clear_hold(t, t.revision)
        self.assertFalse(r.hold)
        self.assertIs(transition_task(r, S.READY, r.revision).state, S.READY)

    def test_hold_only_on_blocked(self):
        with self.assertRaises(DomainError):
            task('t-1', state=S.READY, hold=True)
        with self.assertRaises(DomainError):
            transition_task(task('t-1', state=S.READY), S.IMPLEMENTING, 1, hold=True)
        with self.assertRaises(DomainError):
            clear_hold(task('t-1', state=S.BLOCKED), 1)
        with self.assertRaises(DomainError):
            clear_hold(task('t-1', state=S.BLOCKED, hold=True), 2)

    def test_not_before_without_now_is_not_ready(self):
        from datetime import datetime, timezone
        t = task('t-1', state=S.READY, not_before=datetime(2026, 12, 28, tzinfo=timezone.utc))
        self.assertIsNone(next_ready([t], None))
