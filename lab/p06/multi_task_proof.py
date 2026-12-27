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
import json
import platform as pyplatform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'src'))
sys.path.insert(0, str(REPO / 'tests' / 'unit'))

from mtac.platform.paths import default_roots                                             # noqa: E402
from p06_proof_rig import ORACLE, PROOF, Proof, sha                                       # noqa: E402


def now():
    return datetime.now(timezone.utc)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=None)
    ap.add_argument('--root', default=None, help='scratch root (default: %%USERPROFILE%%\\.mtac\\p06-proof)')
    args = ap.parse_args(argv)
    stamp = now().strftime('%Y%m%dT%H%M%SZ')
    root = Path(args.root) if args.root else default_roots().codex_home.parent / 'p06-proof'
    started = time.monotonic()
    import subprocess
    git = ['git', '-C', str(REPO)]
    head = subprocess.run(git + ['rev-parse', 'HEAD'], capture_output=True, text=True)
    status = subprocess.run(git + ['status', '--porcelain', '--', 'src', 'tests', 'lab'], capture_output=True,
                            text=True)
    if head.returncode or status.returncode or len(head.stdout.strip()) != 40:
        raise SystemExit('cannot identify the MTAC commit; refusing to produce evidence')
    commit, dirty = head.stdout.strip(), bool(status.stdout.strip())
    result = {'kind': 'OFFLINE DRY RUN (recorded-stream double; not live)', 'started_utc': stamp,
              'mtac_commit': commit, 'code_tree_clean': not dirty,      # src, tests, lab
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
