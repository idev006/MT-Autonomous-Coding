"""Mutation check for the CR-001 WP-P05A-04 Claude CLI adapter guards (evidence aid, not part of the unittest suite).
Usage: python -I tests/mutation_check_claude_adapter.py <repo root> <scratch dir that does not exist yet>.
Each mutation removes one guard in a scratch copy; the Claude, gateway and paths tests must then FAIL (KILLED)."""
import os
import shutil
import subprocess
import sys

src_root, scratch = sys.argv[1], sys.argv[2]
if os.path.exists(scratch):
    sys.exit('refusing: scratch dir must not exist yet (it is created and deleted here)')
work = os.path.join(scratch, 'copy')
A = 'src/mtac/providers/claude_cli.py'
P = 'src/mtac/platform/paths.py'
MUTS = [
    (A, "        if request.budget.paid_spend_allowed:", "        if False:", 'paid spend accepted'),
    (A, "        if request.permitted_tools:", "        if False:", 'tools accepted (AGENT mode)'),
    (A, "        if request.output_schema is not None:", "        if False:", 'output schema accepted'),
    (A, "        if request.model_preference is not None:", "        if False:", 'model choice accepted'),
    (A, "            check_launch(argv, env, cwd, home,", "            (lambda *a: None)(argv, env, cwd, home,",
     'launch policy skipped'),
    (A, "    if not install.supported:", "    if False:", 'version pin ignored'),
    (A, "        if v != []:", "        if False:", 'init lists ignored'),
    (A, "payload['apiKeySource'] != 'none'", "False", 'API key source ignored'),
    (A, "payload['permissionMode'] != 'dontAsk'", "False", 'permission mode ignored'),
    (A, "init.get('claude_code_version') != self._version", "False", 'init version ignored'),
    (A, "        if tools:", "        if False:", 'tool_use accepted'),
    (A, "        if 'tool_result' in kinds:", "        if False:", 'tool_result accepted'),
    (A, "                if marks.get('breach'):", "                if False:", 'breach does not stop'),
    (A, "                if marks.get('auth'):", "                if False:", 'auth failure does not stop'),
    (A, "                if marks.get('quota'):", "                if False:", 'quota does not stop'),
    (A, "{'auth': True} if error in AUTH_ERRORS", "{} if error in AUTH_ERRORS", 'auth error field ignored'),
    (A, "{'quota': True} if error in QUOTA_ERRORS", "{} if error in QUOTA_ERRORS", 'quota error field ignored'),
    (A, "    if status == 401:", "    if False:", 'api status 401 ignored'),
    (A, "    elif status == 429:", "    elif False:", 'api status 429 ignored'),
    (A, "if sub == 'success' and ev.get('is_error') is False:", "if sub == 'success':", 'is_error ignored'),
    (A, "    if typ not in KNOWN_TYPES or (typ == 'system' and sub != 'init'):", "    if typ not in KNOWN_TYPES:",
     'other system events read as init'),
    (A, "                if not _remove_if_empty(s.cwd):", "                if False:", 'start folder not checked'),
    (A, "    verified = all(ok(usage.get(f)) for f in USAGE_REQUIRED)", "    verified = True",
     'usage always verified'),
    (A, "type(v) is int and v >= 0", "type(v) is int", 'negative usage accepted'),
    (A, "                        s.invalid |= bool(marks.get('invalid'))", "                        pass",
     'invalid JSON ignored'),
    (A, "if s.terminal == 'completed' and s.exit_code == 0:", "if s.terminal == 'completed':",
     'non-zero exit accepted'),
    (A, "return HealthStatus.READY if signed else", "return HealthStatus.READY if True else", 'health ignores sign-in'),
    (A, "    if typ == 'system' and sub in REFUSAL_MARKS:", "    if False:", 'refusal events not marked'),
    (A, "            if s.refused and s.terminal is not None:", "            if False:", 'refusal not typed'),
    (A, "            if s.fallback and s.terminal is not None:", "            if False:",
     'fallback model answer accepted'),
    ('tools/claude_ai07.py', "ACCEPTED_RUN2_ERRORS = frozenset({'provider.refused'})",
     "ACCEPTED_RUN2_ERRORS = frozenset({'provider.refused', 'provider.model_fallback'})",
     'AI-07 accepts a fallback model answer'),
    ('tools/claude_ai07.py', "ACCEPTED_RUN2_ERRORS = frozenset({'provider.refused'})",
     "ACCEPTED_RUN2_ERRORS = frozenset()", 'AI-07 refusal decision not applied'),
    (P, "        if any(o is not None and _overlap(root, o) for o in others):", "        if False:",
     'start root overlap accepted'),
    ('src/mtac/bootstrap.py', "    if platform.paths.roots.claude_home is None:", "    if False:",
     'registered without an MTAC Claude home'),
    ('src/mtac/bootstrap.py', "        provider = claude_cli.ClaudeCliProvider(runner, platform.paths, version or '', str(exe))",
     "        raise ContractError('mutated', 'claude')", 'Claude never registered'),
]
TESTS = ['test_claude_*.py', 'test_gateway.py', 'test_paths.py']
for path, old, new, name in MUTS:
    if os.path.exists(work):
        shutil.rmtree(work)
    shutil.copytree(src_root, work, ignore=shutil.ignore_patterns('.git', '.venv', '.env', 'lab', 'docs',
                                                                  '__pycache__', 'specs'))
    f = os.path.join(work, path)
    t = open(f, encoding='utf-8').read()
    assert t.count(old) == 1, name
    open(f, 'w', encoding='utf-8', newline='').write(t.replace(old, new, 1))
    failed = False
    for pattern in TESTS:
        r = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.', '-p', pattern],
                           cwd=work, capture_output=True, text=True)
        failed |= r.returncode != 0
    print('KILLED  ' if failed else 'SURVIVED', name, flush=True)
shutil.rmtree(scratch)
