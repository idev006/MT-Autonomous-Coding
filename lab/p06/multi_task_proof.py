"""P06 multi-task proof (WP-P06-09; blueprint §10 G06 "multi-task proof"). OFFLINE DRY RUN on Windows, NOT live.

A synthetic three-task DAG (t-model -> t-store -> t-service) goes through the real composition: platform, core
(SQLite WAL store, facade, governor), the P06 scheduler with the real effects (Engineering engine via
EngineHost.execute, the AI gateway with the Codex adapter launching a recorded-stream double through the real
JobObjectRunner, Git candidates, the trusted verifier with task and full scope over a protected oracle).

Two runs, each in its own fresh root:
- `main`: the double writes wrong code on t-store attempt 1. That attempt fails measured verification, the task gets
  a bounded retry from the same chain head, and attempt 2 passes. Every candidate is approved by the HARNESS. That
  is NOT an owner approval and is labelled so in the evidence. The final full suite runs on the chain head.
- `quarantine`: after t-model's candidate is captured, the harness tampers with the protected oracle (an injected
  integrity fault). Verification must report it, the task must end QUARANTINED, and the run must stop.

The design chain (requirement, baseline, design, plan, acceptance) uses the synthetic test fixtures. Nothing here
calls a real provider, the network, or a paid service.

  .venv\\Scripts\\python.exe lab\\p06\\multi_task_proof.py [--out docs\\evidence\\P06\\multi_task_proof.json]
Exit 0 only if both runs match their expected outcome.
"""
import argparse
import hashlib
import json
import platform as pyplatform
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'src'))
sys.path.insert(0, str(REPO / 'tests' / 'unit'))

from mtac import bootstrap                                                                # noqa: E402
from mtac.domain.acceptance import OracleRef                                              # noqa: E402
from mtac.domain.contract import ProviderRef, RunContract                                 # noqa: E402
from mtac.domain.manifest import ManifestKind, manifest_from                              # noqa: E402
from mtac.domain.task import TaskState as T                                               # noqa: E402
from mtac.infrastructure.tree_hasher import FsTreeHasher                                  # noqa: E402
from mtac.platform import winfolders                                                      # noqa: E402
from mtac.platform.paths import Roots, child_environment, default_roots, find_tool        # noqa: E402
from mtac.ports.messages import Command, ResultStatus, thaw_json                           # noqa: E402
from mtac.ports.provider import capabilities_hash                                         # noqa: E402
import contract_fixtures as cf                                                            # noqa: E402
import test_acceptance as tac                                                             # noqa: E402

FIX = REPO / 'tests' / 'unit' / 'fixtures'
PROOF = FIX / 'p06_proof'
FAKE = FIX / 'fake_codex_tasks.py'
ORACLE = 'test_acceptance.py'
PROJECT = 'p06-proof'
TASKS = ('t-model', 't-store', 't-service')
TASK_TOPICS = ('task.started', 'task.state_changed', 'task.blocked', 'task.accepted')
HARNESS = 'HARNESS approval for an offline dry run - NOT an owner approval'
POLICY = b'# P06 multi-task proof policy (synthetic)\npaid_fallback = false\nauto_merge = false\nnetwork = "off"\n'


def now():
    return datetime.now(timezone.utc)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def roots_for(base):
    d, t = default_roots(), base / 'trusted'
    return Roots(app_dir=d.app_dir, config_dir=t / 'config', data_dir=t / 'data', cache_dir=t / 'cache',
                 logs_dir=t / 'logs', temp_dir=t / 'tmp', workspace_root=base / 'ws', codex_home=d.codex_home,
                 trusted_root=t)


def git_source(dest):
    shutil.copytree(PROOF / 'base', dest)
    env = child_environment({'GIT_CONFIG_NOSYSTEM': '1', 'GIT_AUTHOR_NAME': 'MTAC proof setup',
                             'GIT_AUTHOR_EMAIL': 'mtac@invalid', 'GIT_COMMITTER_NAME': 'MTAC proof setup',
                             'GIT_COMMITTER_EMAIL': 'mtac@invalid'})
    git = str(find_tool('git'))
    for args in (['init', '-q'], ['-c', 'core.autocrlf=false', 'add', '-A'],
                 ['-c', 'commit.gpgsign=false', 'commit', '-qm', 'proof base']):
        subprocess.run([git, '-C', str(dest)] + args, check=True, env=env, capture_output=True)
    return subprocess.run([git, '-C', str(dest), 'rev-parse', 'HEAD'], check=True, env=env, capture_output=True,
                          text=True).stdout.strip()


class Proof:
    def __init__(self, base, scenario):
        self.base = base
        state = base / 'double-state'
        state.mkdir(parents=True)
        (state / 'scenario.json').write_text(json.dumps(scenario), encoding='utf-8')
        self.platform = bootstrap.build_platform(roots_for(base))
        self.platform.paths.ensure_directories()
        core = bootstrap.build_core(self.platform)
        core.store.register_project(PROJECT)
        core.store.close()
        self.core = core = bootstrap.build_core(self.platform)
        override = ((sys.executable, '-I', str(FAKE), str(state)), 'codex-cli 0.147.0')
        self.execution = ex = bootstrap.build_execution(self.platform, core, codex_override=override)
        if ex.candidates is None or not ex.gateway._providers:                                  # noqa: SLF001
            raise SystemExit('git and the recorded-stream double are required')
        data = self.platform.paths.data_dir()
        protected = data / 'protected' / PROJECT
        self.oracle_dir = protected / 'acceptance'
        policy_dir, ssot_dir = protected / 'policy', protected / 'ssot'
        for d in (self.oracle_dir, policy_dir, ssot_dir):
            d.mkdir(parents=True)
        oracle_bytes = (PROOF / 'oracle' / ORACLE).read_bytes().replace(b'\r\n', b'\n')
        (self.oracle_dir / ORACLE).write_bytes(oracle_bytes)
        (policy_dir / 'policy.toml').write_bytes(POLICY)
        for rel, body in cf.SSOT_FILES.items():
            (ssot_dir / rel).parent.mkdir(parents=True, exist_ok=True)
            (ssot_dir / rel).write_bytes(body)
        h = FsTreeHasher(self.platform.paths)
        acceptance = manifest_from(PROJECT, ManifestKind.ACCEPTANCE, h.snapshot(self.oracle_dir, data))
        policy = manifest_from(PROJECT, ManifestKind.POLICY, h.snapshot(policy_dir, data))
        ssot = manifest_from(PROJECT, ManifestKind.SSOT, h.snapshot(ssot_dir, data))
        for m in (policy, acceptance, ssot):
            core.store.register_manifest(m)
        core.store.register_requirement(cf.demo_requirement(PROJECT))
        cf.register_design(core.store, PROJECT)
        base_commit = git_source(base / 'source')
        ex.candidates.import_source(PROJECT, base / 'source')
        provider = next(iter(ex.gateway._providers.values())).describe()                          # noqa: SLF001
        cfg = self.platform.config.load()
        self.contract = RunContract(
            project_id=PROJECT, profile='STANDARD', requirements=(cf.requirement_ref(cf.demo_requirement(PROJECT)),),
            intent_hash=cf.demo_model(PROJECT).content_hash, ssot_hash=ssot.hash,
            policy_manifest_hash=policy.hash, acceptance_manifest_hash=acceptance.hash, base_commit=base_commit,
            provider=ProviderRef(provider.provider_id, provider.version, capabilities_hash(provider)),
            config_revision=cfg.revision, config_hash=cfg.hash, max_runtime_seconds=900,
            deadline=now() + timedelta(days=1), max_attempts=3, permitted_actions=('tests.run', 'workspace.write'),
            approval_refs=('MAC-APP-030',), publication_scope='none')
        core.store.register_contract(self.contract)
        chain = tac.AccChain(PROJECT)
        chain.manifest = acceptance
        osha = sha(oracle_bytes)
        criteria = tuple(tac.crit('ac-' + t[2:], tasks=(t,), oracles=(OracleRef(ORACLE, 'test_' + t[2:], osha),))
                         for t in TASKS)
        acc = chain.approve_acc(chain.acc(criteria=criteria))
        with core.store.transaction() as tx:
            tx.put_plan(chain.p)
            tx.put_acceptance(acc)
        self.plan_id, self.acc_id = chain.p.id, acc.id
        self.caller = bootstrap.local_caller(core, winfolders.current_user_sid())
        verifier = bootstrap.build_verification(self.platform, core, ex)
        self.sched = bootstrap.build_scheduler(core, ex, verifier, self.oracle_dir, data)
        self.approvals = []

    def command(self, topic, run_id, payload, key, rev):
        body = dict(payload, expected_revision=rev, idempotency_key=key)
        return self.core.facade.dispatch(Command(topic, 1, bootstrap.new_uuid(), bootstrap.new_uuid(), self.caller,
                                                 PROJECT, body, rev, key, run_id))

    def start(self):
        res = self.command('run.start', None, {'contract_hash': self.contract.hash}, 'start-1', 0)
        if res.status is not ResultStatus.ACCEPTED:
            raise SystemExit('run.start refused: %s' % (res.error,))
        self.run_id = res.result['run_id']
        self.sched.materialize(PROJECT, self.run_id, self.plan_id, self.acc_id)

    def approve(self, candidate):
        with self.core.store.read() as r:
            rev = r.project_revision(PROJECT)
        res = self.command('approval.submit', self.run_id, {
            'candidate_sha': candidate, 'policy_hash': self.contract.policy_manifest_hash,
            'expires_at': (now() + timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M:%SZ')}, 'approve-' + candidate[:12],
            rev)
        self.approvals.append({'candidate_sha': candidate, 'status': res.status.value, 'kind': HARNESS})

    def run_state(self):
        with self.core.store.read() as r:
            return r.get_run(PROJECT, self.run_id)

    def drive(self, on_step=None, limit=200, approve=True):
        steps = []
        for _ in range(limit):
            if not self.run_state().active:
                break
            r = self.sched.step(PROJECT, self.run_id)
            steps.append([r.kind, r.task_id, r.detail])
            if on_step:
                on_step(r)
            if r.kind == 'awaiting_approval':
                if not approve:
                    break
                self.approve(r.detail)
            elif r.kind == 'waiting':
                time.sleep(0.2)
        return steps

    def report(self, steps):
        rt = self.sched._rt                                                                        # noqa: SLF001
        events, after = [], 0
        while True:
            batch = self.core.facade.events(self.caller, 'project:' + PROJECT, after, 200)
            events.extend(batch)
            if len(batch) < 200:
                break
            after = batch[-1].sequence
        mine = [e for e in events if e.run_id == self.run_id]
        tasks = {t.task_id: t for t in rt.tasks(PROJECT, self.run_id)}
        replay = {}
        for e in mine:
            if e.topic in TASK_TOPICS:
                replay[e.task_id] = 'IMPLEMENTING' if e.topic == 'task.started' else thaw_json(e.payload)['to']
        stored = {k: v.state.value for k, v in tasks.items() if v.state is not T.BACKLOG}
        cps = rt.checkpoints(PROJECT, self.run_id)
        control = rt.control(PROJECT, self.run_id)
        verifications = []
        for e in mine:
            if e.topic == 'test.completed':
                p = thaw_json(e.payload)
                verifications.append({k: p.get(k) for k in ('verification_id', 'scope', 'task_id', 'candidate_sha',
                                                            'status', 'reason', 'exit_code', 'expected',
                                                            'passed', 'failed', 'errors', 'skipped',
                                                            'expected_set_sha256', 'report_sha256')})
        return {
            'run_id': self.run_id, 'run_state': self.run_state().state.value, 'stop_reason': control.stop_reason,
            'final_suite_passed': control.final_suite_passed, 'base_commit': self.contract.base_commit,
            'chain_head': control.chain_head,
            'tasks': {k: {'state': v.state.value, 'attempts_used': v.attempts_used, 'hold': v.hold,
                          'attempts': [{'ordinal': a.ordinal, 'base_commit': a.base_commit}
                                       for a in rt.attempts(PROJECT, self.run_id, k)]} for k, v in tasks.items()},
            'steps': steps, 'verifications': verifications, 'approvals': self.approvals,
            'event_topics': dict(Counter(e.topic for e in mine)),
            'rec01': {'replay_equals_stored': replay == stored, 'checkpoints': len(cps),
                      'task_events': sum(e.topic in TASK_TOPICS for e in mine),
                      'checkpoint_seq_contiguous': [c.seq for c in cps] == list(range(1, len(cps) + 1))},
        }

    def close(self):
        self.core.store.close()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=None)
    ap.add_argument('--root', default=None, help='scratch root (default: %%USERPROFILE%%\\.mtac\\p06-proof)')
    args = ap.parse_args(argv)
    stamp = now().strftime('%Y%m%dT%H%M%SZ')
    root = Path(args.root) if args.root else default_roots().codex_home.parent / 'p06-proof'
    started = time.monotonic()
    result = {'kind': 'OFFLINE DRY RUN (recorded-stream double; not live)', 'started_utc': stamp,
              'python': sys.version.split()[0], 'os': pyplatform.platform(), 'oracle_sha256':
              sha((PROOF / 'oracle' / ORACLE).read_bytes().replace(b'\r\n', b'\n')), 'runs': {}}

    # main: injected test failure on t-store attempt 1, bounded retry, full suite, COMPLETED
    p = Proof(root / (stamp + '-main'), {'t-store': {'1': 'wrong'}})
    try:
        p.start()
        result['runs']['main'] = p.report(p.drive())
    finally:
        p.close()

    # quarantine: oracle tampered after t-model capture
    q = Proof(root / (stamp + '-quarantine'), {})
    try:
        q.start()

        def tamper(r):
            if r.kind == 'captured' and r.task_id == 't-model':
                f = q.oracle_dir / ORACLE
                f.write_bytes(f.read_bytes() + b'\n# injected by the harness: integrity fault\n')
        result['runs']['quarantine'] = q.report(q.drive(on_step=tamper))
    finally:
        q.close()

    m, k = result['runs']['main'], result['runs']['quarantine']
    checks = {
        'main.completed': m['run_state'] == 'COMPLETED' and m['final_suite_passed'] is True,
        'main.all_accepted': all(t['state'] == 'ACCEPTED' for t in m['tasks'].values()),
        'main.t_store_retried_once': m['tasks']['t-store']['attempts_used'] == 2,
        'main.retry_same_base': len({a['base_commit'] for a in m['tasks']['t-store']['attempts']}) == 1,
        'main.lineage': m['tasks']['t-model']['attempts'][0]['base_commit'] == m['base_commit'] and
        m['tasks']['t-store']['attempts'][0]['base_commit'] != m['base_commit'],
        'main.measured_failure': any(v['task_id'] == 't-store' and v['status'] == 'FAILED'
                                     for v in m['verifications']),
        'main.full_scope_pass': any(v['scope'] == 'FULL' and v['status'] == 'PASSED' for v in m['verifications']),
        'main.rec01': m['rec01']['replay_equals_stored'] and m['rec01']['checkpoints'] == m['rec01']['task_events']
        and m['rec01']['checkpoint_seq_contiguous'],
        'quarantine.task_quarantined': k['tasks']['t-model']['state'] == 'QUARANTINED',
        'quarantine.run_stopped': k['run_state'] == 'STOPPED' and k['stop_reason'] == 'integrity',
        'quarantine.integrity_reason': any(v['status'] == 'INVALID' and v['reason'].startswith('suite.tampered')
                                           for v in k['verifications']),
        'quarantine.rec01': k['rec01']['replay_equals_stored'] and
        k['rec01']['checkpoints'] == k['rec01']['task_events'],
    }
    result['checks'] = checks
    result['passed'] = all(checks.values())
    result['elapsed_s'] = round(time.monotonic() - started, 1)
    text = json.dumps(result, indent=1, ensure_ascii=False)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + '\n', encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'checks': checks, 'elapsed_s': result['elapsed_s']}, indent=1))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
