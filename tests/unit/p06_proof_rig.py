"""Composition rig of the P06 multi-task proof (WP-P06-09): platform, core, real scheduler effects and a
recorded-stream Codex double, in a fresh root. Used by lab/p06/multi_task_proof.py (evidence) and
tests/unit/test_pipeline.py. Synthetic and offline; harness approvals are NOT owner approvals."""
import hashlib
import json
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mtac.infrastructure.runtime_seal import UNSEALED_FOR_TESTS                           # noqa: E402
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
        core = bootstrap.build_core(self.platform, runtime_seal=UNSEALED_FOR_TESTS)
        core.store.register_project(PROJECT)
        core.store.close()
        # TD-017 R3: the proof composes without a runtime seal check; its evidence says so (runtime_seal: UNSEALED)
        self.core = core = bootstrap.build_core(self.platform, runtime_seal=UNSEALED_FOR_TESTS)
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
            'runtime_seal': 'UNSEALED_FOR_TESTS',                      # TD-017 R3: no seal check in this proof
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


