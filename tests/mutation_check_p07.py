"""Mutation check for the P07 guards (WP-P07-10 evidence aid, not part of the unittest suite).
Usage: python tests/mutation_check_p07.py <repo root> <empty scratch dir>
Each mutation removes one P07 guard in a scratch copy; the targeted P07 test modules must then FAIL (KILLED). A control
mutation that changes nothing observable must SURVIVE, and the unmutated baseline must pass, or no verdict counts.
The copy keeps tests/ and docs/ (the G04 corpus test reads its committed review sheet) and drops .git, .venv, lab, caches."""
import os
import shutil
import subprocess
import sys

src_root, scratch = sys.argv[1], sys.argv[2]
if os.path.exists(scratch):
    sys.exit('refusing: scratch dir must not exist yet (it is created and deleted here)')
work = os.path.join(scratch, 'copy')
MODULES = ['tests.unit.test_journal_chain', 'tests.unit.test_security_audit', 'tests.unit.test_secret_guard',
           'tests.unit.test_mandatory_gate', 'tests.unit.test_runtime_seal', 'tests.unit.test_seal_wiring',
           'tests.unit.test_qa03_tamper', 'tests.unit.test_com_g07', 'tests.unit.test_evidence_export',
           'tests.architecture.test_runtime_immutable', 'tests.unit.test_g04_corpus',
           'tests.unit.test_scheduler.SecretAndChain']
G, F, S = 'src/mtac/core/governor.py', 'src/mtac/core/facade.py', 'src/mtac/core/scheduler.py'
V, C = 'src/mtac/core/verifier.py', 'src/mtac/domain/chain.py'
muts = [
    # TD-013 journal chain
    (C, "        if row.entry_hash != link(row.prev_hash, row.fields()):", "        if False:",
     'edited row not detected (hash_mismatch)'),
    (C, "        if row.prev_hash != prev:", "        if False:", 'relinked row not detected (link_broken)'),
    (C, "    if last != head_seq:", "    if False:", 'truncated tail not detected (head_mismatch)'),
    # TD-016 mandatory gate
    (G, "                return None\n    return 'approval.unrecorded'", "                return None\n    return None",
     'approval row without its chained event accepted'),
    (G, "                reason = 'security.open_violation'", "                pass", 'open violation ignored'),
    (G, "                    reason = 'evidence.chain_broken'", "                    pass", 'broken chain ignored'),
    (G, "                    reason = 'evidence.binding'", "                    pass", 'unbound evidence accepted'),
    (S, "            if reason == 'evidence.chain_broken':", "            if False:", 'broken chain does not stop run'),
    (G, "                continue\n            if e.topic == 'security.policy_violation':",
     "                if e.topic != 'approval.granted':\n                    continue\n"
     "            if e.topic == 'security.policy_violation':", 'row below run.started counted as evidence (MAJOR-A)'),
    (F, "        broken = integrity_findings(r, query.project_id, doc)", "        broken = ()",
     'export does not verify what it exports (MAJOR-B)'),
    ('src/mtac/core/evidence_export.py', "            if not started:", "            if False:",
     'export includes rows before run.started (review pass 2)'),
    # TD-015 secret guard and export
    (F, "            if names:\n                raise self._secret_refusal(names)", "            if False:\n"
        "                raise self._secret_refusal(names)", 'secret in a command payload stored'),
    (F, "        if names:\n            if self._audit is not None:", "        if False:\n            if self._audit is not None:",
     'secret in a trusted event stored'),
    (S, "            if exc.reason != 'payload_secret':\n                raise\n            return self._secret_refused",
     "            raise\n            return self._secret_refused", 'payload_secret not classified by the scheduler'),
    ('src/mtac/core/evidence_export.py', "        if LOCAL_PATH.search(text):", "        if False:",
     'local path exported'),
    # TD-014 audit
    (F, "                self._audit.record('PUBLISH', caller.principal, topic_name, project_id, 'auth.denied',",
     "                (lambda *a, **k: None)('PUBLISH', caller.principal, topic_name, project_id, 'auth.denied',",
     'denied publish not audited'),
    ('src/mtac/domain/audit.py', "        if self._used.get(key, 0) < self.burst and self._all < self.total:",
     "        if True:", 'audit flood unbounded'),
    # TD-017 runtime seal
    ('src/mtac/domain/seal.py', "    reason = MODIFIED if changed or missing or extra else None",
     "    reason = MODIFIED if missing or extra else None", 'changed sealed file accepted'),
    (V, "        sealed = self._seal_reason()\n        if sealed is not None:\n            return self._invalid(ctx, sealed, correlation_id)",
     "        sealed = None", 'seal not checked before staging'),
    (V, "            sealed = self._seal_reason(during_run=True)", "            sealed = None",
     'seal not checked after the collector'),
    (S, "            if not res.ok:\n                sealed = res", "            if False:\n                sealed = res",
     'seal not checked at run start'),
    # control
    (C, "GENESIS = ", "GENESIS  = ", 'CONTROL: whitespace only'),
]
results = []
muts = [('src/mtac/__init__.py', '', '', 'BASELINE: unmutated tree')] + muts   # must pass, or no verdict counts
for path, old, new, name in muts:
    if os.path.exists(work):
        shutil.rmtree(work)
    shutil.copytree(src_root, work, ignore=shutil.ignore_patterns('.git', '.venv', '.env', 'lab',
                                                                  '__pycache__'))
    f = os.path.join(work, path)
    t = open(f, encoding='utf-8').read()
    if old and old not in t:
        print('MISSING ', name, flush=True)
        results.append((name, 'MISSING'))
        continue
    if old:
        open(f, 'w', encoding='utf-8').write(t.replace(old, new, 1))
    env = dict(os.environ, PYTHONPATH=os.path.join(work, 'src'), PYTHONDONTWRITEBYTECODE='1')
    r = subprocess.run([sys.executable, '-B', '-m', 'unittest'] + MODULES, cwd=work, capture_output=True,
                       text=True, env=env)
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
