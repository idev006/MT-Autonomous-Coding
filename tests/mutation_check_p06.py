"""Mutation check for the P06 guards (WP-P06-10 evidence aid, not part of the unittest suite).
Usage: python tests/mutation_check_p06.py <repo root> <empty scratch dir>
Each mutation removes one guard in a scratch copy; the targeted P06 test modules must then FAIL (KILLED). A control
mutation that changes nothing observable must SURVIVE, which shows the harness does not kill everything.
The copy keeps tests/ (the pipeline rig lives in tests/unit) and drops .git, lab, docs and caches."""
import os
import shutil
import subprocess
import sys

src_root, scratch = sys.argv[1], sys.argv[2]
if os.path.exists(scratch):
    sys.exit('refusing: scratch dir must not exist yet (it is created and deleted here)')
work = os.path.join(scratch, 'copy')
MODULES = ['tests.unit.test_task_runtime', 'tests.unit.test_lease', 'tests.unit.test_runtime_store',
           'tests.unit.test_scheduler', 'tests.unit.test_subscription', 'tests.unit.test_task_verification',
           'tests.unit.test_engine_roles', 'tests.unit.test_runtime_facade', 'tests.unit.test_pipeline']
PL = 'src/mtac/core/pipeline.py'
S, V, D = 'src/mtac/core/scheduler.py', 'src/mtac/domain/verification.py', 'src/mtac/communication/subscription.py'
muts = [
    # scheduler (TD-003, TD-006, TD-007)
    (S, "                return self._refused(tx, task, attempt, outcome, reason, corr, pre=False)\n"
        "            if out.candidate_sha is None:",
     "                pass\n            if out.candidate_sha is None:", 'implement commit (after the effect) not fenced'),
    (S, "        with self._s.transaction() as tx:                # TD-003 item 6, TD-010: no effect under a lost lease\n"
        "            outcome, reason = self._fenced(tx, task, attempt)\n            if outcome is not None:\n"
        "                return self._refused(tx, task, attempt, outcome, reason, corr, pre=True)\n"
        "        token, done",
     "        token, done", 'implement runs under a lost lease'),
    (S, "        if not tx.get_run(task.project_id, task.run_id).active:", "        if False:",
     'fenced commit after the run ended'),
    (S, "            if out.reason == 'provider.cancelled' and not token.cancelled:",
     "            if False:", 'engine cancel claim trusted'),
    (S, "                if v.status == 'INVALID' and failure is not F.INTEGRITY:",
     "                if False:", 'INVALID verdict retried as a test failure'),
    (S, "        if v.status != 'PASSED':\n            return self._stop(project_id, run_id, corr, 'final_suite_failed')",
     "        if False:\n            return self._stop(project_id, run_id, corr, 'final_suite_failed')",
     'final full suite ignored'),
    (S, "            out |= set(refs[tid])", "            pass", 'task oracle not cumulative'),
    # lease / failure table (TD-003 item 7)
    ('src/mtac/domain/lease.py', "    if failure in IDENTICAL_STOPS and previous_digest is not None and digest == previous_digest:",
     "    if False:", 'identical failure retried'),
    # task hold (TD-003 T1)
    ('src/mtac/domain/task.py', "raise DomainError('task_on_hold'", "(lambda *a: None)('task_on_hold'",
     'held task released to READY'),
    # verification (TD-006 A2, C2)
    (V, "        if len(hits) != 1:", "        if not hits:", 'ambiguous oracle accepted'),
    # governor scope (TD-007 N1)
    ('src/mtac/core/governor.py', "'verification.scope_mismatch'", "None", 'task-scope result passes FULL gate'),
    # subscription (MT-CP §5)
    (D, "        if e.sequence > self.cursor + 1:", "        if False:", 'future event applied before the gap'),
    (D, "            raise ResyncRequired('unknown_schema:%s:%d' % (e.topic, e.schema_version))   # COM-028",
     "            pass", 'unknown schema skipped silently'),
    ('src/mtac/communication/relay.py', "                            self._disconnect(q)           # laggard: replay from its stored offset later",
     "                            pass", 'laggard never disconnected'),
    # Fable review findings 1-4 (pipeline reasons, digest, gate atomicity)
    (PL, "        return refused if refused.startswith(('gateway.', 'provider.')) else 'gateway.' + refused",
     "        return refused", 'gateway refusal unprefixed'),
    (PL, "    return verdict.reason + '|' + ','.join(bad)", "    return verdict.reason", 'digest ignores failing tests'),
    (S, "            if control.stop_intent:\n                return StepResult('stopping', task.task_id)\n            passed,",
     "            passed,", 'gate decided after a stop intent'),
    (S, "                                                           contract.policy_manifest_hash, corr, tx=tx)",
     "                                                           contract.policy_manifest_hash, corr)",
     'gate published outside the outcome transaction'),
    (S, "                if v.status == 'INVALID' and failure is not F.INTEGRITY:",
     "                if v.status == 'INVALID' and failure not in (F.INTEGRITY, F.SECURITY):",
     'INVALID candidate.* treated as SECURITY'),
    # TD-010 (W-2): worker fencing
    (S, "        if current.holder != self._holder:", "        if False:", 'lease holder not checked'),
    (S, "        if outcome == 'expired':", "        if outcome in ('expired', 'superseded'):", 'superseded outcome committed'),
    # TD-011 (W-4): the core's watcher sets the token on a stop intent
    (S, "                    token.cancel('operator_cancel')", "                    pass", 'stop intent never cancels the effect'),
    # TD-009 (review finding 2)
    (S, "        if failure is F.SECURITY:                        # TD-003 item 5 row, TD-009: in the same commit",
     "        if False:", 'security finding not published'),
    # runtime store trigger (fence)
    ('src/mtac/infrastructure/sqlite_store.py', "SCHEMA_VERSION = 16", "SCHEMA_VERSION = 16  # control",
     'CONTROL: comment only'),
]
muts = [m for m in muts if m[2] is not None]
results = []
muts = [('src/mtac/__init__.py', '', '', 'BASELINE: unmutated tree')] + muts   # must pass, or no verdict counts
for path, old, new, name in muts:
    if os.path.exists(work):
        shutil.rmtree(work)
    shutil.copytree(src_root, work, ignore=shutil.ignore_patterns('.git', '.venv', '.env', 'lab', 'docs',
                                                                  '__pycache__'))       # specs kept: DAG tests read it
    f = os.path.join(work, path)
    t = open(f, encoding='utf-8').read()
    if old and old not in t:
        print('MISSING ', name)
        results.append((name, 'MISSING'))
        continue
    if old:
        open(f, 'w', encoding='utf-8').write(t.replace(old, new) if name.startswith('CONTROL') else t.replace(old, new, 1))
    env = dict(os.environ, PYTHONPATH=os.path.join(work, 'src'))
    r = subprocess.run([sys.executable, '-m', 'unittest'] + MODULES, cwd=work, capture_output=True, text=True,
                       env=env)
    last = (r.stderr.strip().splitlines() or ['?'])[-1]
    verdict = 'KILLED  ' if r.returncode else 'SURVIVED'
    print(verdict, name, '|', last, flush=True)
    if name.startswith('BASELINE') and r.returncode:
        print(r.stderr[-3000:])
        shutil.rmtree(scratch)
        sys.exit('baseline fails in the scratch copy: no mutation verdict is valid')
    results.append((name, verdict.strip()))
shutil.rmtree(scratch)
real = [v for n, v in results if not n.startswith(('CONTROL', 'BASELINE'))]
ctrl = [v for n, v in results if n.startswith('CONTROL')]
print('summary: killed %d/%d; control %s' % (real.count('KILLED'), len(real), ctrl))
sys.exit(0 if real.count('KILLED') == len(real) and ctrl == ['SURVIVED'] else 1)
