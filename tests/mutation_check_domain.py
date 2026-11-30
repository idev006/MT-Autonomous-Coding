"""Mutation check for the WP-P02-05 domain guards (evidence aid, not part of the unittest suite).
Usage: python tests/mutation_check_domain.py <repo root> <empty scratch dir>. Each mutation removes one
guard in a scratch copy and the product suite must FAIL (KILLED)."""
import shutil, subprocess, sys, os
src_root, scratch = sys.argv[1], sys.argv[2]
if os.path.exists(scratch):
    sys.exit('refusing: scratch dir must not exist yet (it is created and deleted here)')
work = os.path.join(scratch, 'copy')
muts = [
 ('src/mtac/domain/requirement.py', "        require_owner(actor, to.value)", "        pass", 'agents may confirm/approve'),
 ('src/mtac/domain/project.py', "    require_owner(approval.approver, gate)", "    pass", 'project gate without owner'),
 ('src/mtac/domain/project.py', "    if gate == 'HG-02' and not", "    if False and not", 'HG-02 without baseline'),
 ('src/mtac/domain/conflict.py', "    if conflict.kind is ConflictKind.HARD_LIMIT and winner != 'policy':", "    if False:", 'hard limit overridable'),
 ('src/mtac/domain/conflict.py', "            if len({a.value for a in group}) < 2:", "            if True:", 'value mismatches ignored'),
 ('src/mtac/domain/interview.py', "        if key in answered:", "        if False:", 'repeat questions'),
 ('src/mtac/domain/interview.py', "        if head.tier not in MANDATORY and max_optional", "        if max_optional", 'limit drops Q0/Q1'),
 ('src/mtac/domain/requirement.py', "and a.content_hash == req.content_hash", "", 'eligibility ignores hash'),
 ('src/mtac/domain/requirement.py', "'approval': None,", "'approval': req.approval,", 'approval survives state change'),
 ('src/mtac/domain/brief.py', "            raise DomainError('source_already_recorded', 'source.id')", "            pass", 'source overwrite'),
 ('src/mtac/domain/intent.py', "                raise DomainError('inference_needs_alternative', 'intent.alternatives')", "                pass", 'inference without alternative'),
 ('src/mtac/domain/brief.py', "                covered += m[i]", "                covered += 1", 'coverage always full'),
]
for path, old, new, name in muts:
    if os.path.exists(work): shutil.rmtree(work)
    shutil.copytree(src_root, work, ignore=shutil.ignore_patterns('.git', '.env', 'lab', 'docs', '__pycache__', 'specs'))
    f = os.path.join(work, path); t = open(f, encoding='utf-8').read()
    assert old in t, name
    open(f, 'w', encoding='utf-8').write(t.replace(old, new, 1))
    r = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.'], cwd=work, capture_output=True, text=True)
    print('KILLED  ' if r.returncode else 'SURVIVED', name, '|', r.stderr.strip().splitlines()[-1])
shutil.rmtree(scratch)
