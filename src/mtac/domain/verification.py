"""Protected verification rules (blueprint §4.6 AES-005 QA-01; §8 SEC-07; ADR-008 independent oracle).

The verdict is computed by the trusted side from what it observed. Agent stdout and claims are never evidence.
- **Expected set:** the trusted side derives the tests that must run from the protected acceptance sources (AST,
  no import), so a candidate cannot add, hide or rename tests.
- **Report:** the collector's structured report must list every expected test exactly once, plus a per-run
  positive control that must FAIL. A report where the control "passed" is forged or broken, and is invalid.
- **Strict pass:** PASS only when every expected test passed, the control failed and the observed exit code agrees.
  A missing, skipped, expected-failure or zero-test result is not PASS.
- **Task scope (P06, TD-006 rev 3 + C1–C3, A2):** with a `required` set the whole protected suite still runs and
  every rule above still applies, including the control and the exit-code agreement with the FULL report; only the
  final PASS decision looks at the required (cumulative) set. Out-of-set results stay in the counts.
"""
import hashlib
import ast
import json
import re
from dataclasses import dataclass
from enum import Enum

from mtac.domain.common import DomainError

REPORT_SCHEMA = 'mtac-oracle-report-v1'
CONTROL_MODULE = 'mtac_control'
OUTCOMES = ('passed', 'failed', 'error', 'skipped', 'expected_failure', 'unexpected_success')
FIXTURE = 'mtac_fixture.'      # class/module fixture results recorded by the collector
LOADER = 'unittest.loader.'       # module-level results: _FailedTest (import error), ModuleSkipped
NONCE = re.compile(r'^[0-9a-f]{32}$')
_IDENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
MAX_TESTS = 5000


class VerificationStatus(Enum):
    PASSED = 'PASSED'
    FAILED = 'FAILED'            # the candidate was measured and did not meet the suite
    INVALID = 'INVALID'          # no trustworthy measurement (tampering, forged/missing report, stale suite)
    TIMEOUT = 'TIMEOUT'
    CANCELLED = 'CANCELLED'


def control_id(nonce):
    if not isinstance(nonce, str) or not NONCE.match(nonce):
        raise DomainError('invalid_nonce', 'nonce')
    return '%s.Control_%s.test_control' % (CONTROL_MODULE, nonce)


def _module_name(rel):
    if not rel.endswith('.py'):
        return None
    parts = rel[:-3].split('/')
    if not parts[-1].startswith('test') or not all(_IDENT.match(p) for p in parts):
        return None
    return '.'.join(parts)


def _is_testcase_base(node):
    return (isinstance(node, ast.Name) and node.id == 'TestCase') or \
        (isinstance(node, ast.Attribute) and node.attr == 'TestCase')


def _yields(fn):
    """True when the function body itself (not a nested function, lambda or class) contains yield."""
    todo = list(fn.body)
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            return True
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            todo.extend(ast.iter_child_nodes(node))
    return False


def _tests_of_module(module, source):
    try:
        tree = ast.parse(source.decode('utf-8'), filename=module)
    except (SyntaxError, UnicodeDecodeError, ValueError, RecursionError, MemoryError):
        raise DomainError('suite_unparseable', module) from None
    classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
    memo = {}

    def methods(name, seen=()):
        """(is a TestCase, test method names) of a module-level class, following local bases only."""
        if name in memo:
            return memo[name]
        if name in seen:
            raise DomainError('suite_unparseable', module)
        node = classes[name]
        is_case, names = False, set()
        for base in node.bases:
            if _is_testcase_base(base):
                is_case = True
            elif isinstance(base, ast.Name) and base.id in classes:
                b_case, b_names = methods(base.id, seen + (name,))
                is_case, names = is_case or b_case, names | b_names
            elif not (isinstance(base, ast.Name) and base.id == 'object'):
                raise DomainError('suite_base_unsupported', module)     # cannot know its tests statically
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith('test'):
                # unittest never runs the body of an async or generator test method on a plain TestCase (it
                # returns a coroutine/generator and is counted as a success): such a test can never fail
                if isinstance(item, ast.AsyncFunctionDef) or _yields(item):
                    raise DomainError('suite_test_unsupported', module)
                names.add(item.name)
        memo[name] = (is_case, frozenset(names))
        return memo[name]

    out = set()
    for name in classes:
        is_case, names = methods(name)
        if is_case:
            out.update('%s.%s.%s' % (module, name, m) for m in names)
    return out


def expected_tests(sources):
    """Test ids `module.Class.method` that unittest discovery (pattern test*.py) must run, from the protected
    sources {relative POSIX path: bytes}. Packages need `__init__.py` on the way down, as discovery does."""
    if not isinstance(sources, dict):
        raise DomainError('invalid_sources', 'sources')
    expected = set()
    for rel in sorted(sources):
        module = _module_name(rel)
        if module is None:
            continue
        parts = rel.split('/')
        if any('/'.join(parts[:i]) + '/__init__.py' not in sources for i in range(1, len(parts))):
            continue                                       # not importable by discovery: not part of the suite
        expected |= _tests_of_module(module, sources[rel])
    if not expected:
        raise DomainError('suite_empty', 'sources')
    if len(expected) > MAX_TESTS:
        raise DomainError('suite_too_large', 'sources')
    return frozenset(expected)


@dataclass(frozen=True)
class Counts:
    expected: int = 0
    reported: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    other: int = 0               # expected_failure / unexpected_success


@dataclass(frozen=True)
class Verdict:
    status: VerificationStatus
    reason: str
    counts: Counts


def parse_report(data):
    """The collector report as {test id: outcome} plus the control id, or DomainError (never partial)."""
    if not isinstance(data, (bytes, bytearray)):
        raise DomainError('report_missing', 'report')
    try:
        doc = json.loads(bytes(data).decode('utf-8'),
                         parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
    except (ValueError, UnicodeDecodeError):
        raise DomainError('report_malformed', 'report') from None
    if not isinstance(doc, dict) or set(doc) != {'schema', 'control', 'complete', 'results'} or \
            doc['schema'] != REPORT_SCHEMA or not isinstance(doc['results'], list) or \
            not isinstance(doc['control'], str) or type(doc['complete']) is not bool:
        raise DomainError('report_malformed', 'report')
    if not doc['complete']:
        raise DomainError('report_incomplete', 'report')
    if len(doc['results']) > MAX_TESTS + 1:
        raise DomainError('report_too_large', 'report')
    results = {}
    for item in doc['results']:
        if not isinstance(item, dict) or set(item) != {'id', 'outcome'} or not isinstance(item['id'], str) or \
                not 0 < len(item['id']) <= 400 or item['outcome'] not in OUTCOMES:
            raise DomainError('report_malformed', 'report')
        if item['id'] in results:
            raise DomainError('report_duplicate', 'report')
        results[item['id']] = item['outcome']
    return doc['control'], results


def resolve_oracles(refs, expected):
    """TD-006 A2: each (path, test_id) names exactly one expected id of its module (equal, or ending with
    '.' + test_id). Returns the frozenset of ids, or raises `missing_oracle`."""
    out = set()
    for ref in refs:
        if not isinstance(ref, tuple) or len(ref) != 2 or not all(isinstance(x, str) and x for x in ref):
            raise DomainError('missing_oracle', 'oracle_refs')
        module = _module_name(ref[0])
        if module is None:
            raise DomainError('missing_oracle', 'oracle_refs')
        hits = [t for t in expected if t.startswith(module + '.') and
                (t == ref[1] or t.endswith('.' + ref[1]))]
        if len(hits) != 1:
            raise DomainError('missing_oracle', 'oracle_refs')
        out.add(hits[0])
    if not out:
        raise DomainError('missing_oracle', 'oracle_refs')
    return frozenset(out)


def refs_sha256(refs):
    """TD-006 A2: hash of a cumulative reference set (sorted `path::test_id` lines)."""
    lines = sorted('%s::%s' % (p, t) for p, t in refs)
    return hashlib.sha256('\n'.join(lines).encode('utf-8')).hexdigest()


def ids_sha256(ids):
    """TD-006 A2: hash of a FULL expected set (sorted id lines)."""
    return hashlib.sha256('\n'.join(sorted(ids)).encode('utf-8')).hexdigest()


def evaluate(expected, nonce, report, exit_code, timed_out=False, cancelled=False, required=None):
    """Verdict from observed facts only: the expected set (protected sources), the collector report bytes and the
    exit code the OS reported. Every failure mode has a stable reason code. `required` (TASK scope) is the resolved
    cumulative oracle set; it must be a non-empty subset of `expected`."""
    if not isinstance(expected, frozenset) or not expected:
        raise DomainError('suite_empty', 'expected')
    if required is not None and (not isinstance(required, frozenset) or not required or not required <= expected):
        raise DomainError('missing_oracle', 'required')
    ctrl = control_id(nonce)
    base = Counts(expected=len(expected))
    if cancelled:
        return Verdict(VerificationStatus.CANCELLED, 'verification.cancelled', base)
    if timed_out:
        return Verdict(VerificationStatus.TIMEOUT, 'verification.timeout', base)
    try:
        control, results = parse_report(report)
    except DomainError as exc:
        return Verdict(VerificationStatus.INVALID, 'report.' + exc.reason.replace('report_', ''), base)
    if control != ctrl or results.get(ctrl) != 'failed':
        return Verdict(VerificationStatus.INVALID, 'report.control_not_failed', base)
    observed = {k: v for k, v in results.items() if k != ctrl}
    tally = {o: 0 for o in OUTCOMES}
    for outcome in observed.values():
        tally[outcome] += 1
    counts = Counts(len(expected), len(observed), tally['passed'], tally['failed'], tally['error'],
                    tally['skipped'], tally['expected_failure'] + tally['unexpected_success'])
    collector_ok = bool(observed) and counts.passed == len(observed)   # the collector's own exit rule
    if type(exit_code) is not int or (exit_code == 0) != collector_ok:
        return Verdict(VerificationStatus.INVALID, 'exit.inconsistent', counts)
    all_passed = set(observed) == expected and collector_ok
    if any(k.startswith(FIXTURE) for k in observed):  # setUpClass/setUpModule/tearDown*: measured, not a pass
        skipped_only = all(v == 'skipped' for k, v in observed.items() if k.startswith(FIXTURE))
        return Verdict(VerificationStatus.FAILED, 'tests.skipped' if skipped_only else 'tests.fixture_error',
                       counts)
    loader = [v for k, v in observed.items() if k.startswith(LOADER)]
    if loader:                                         # a test module did not load: measured, and not a pass
        return Verdict(VerificationStatus.FAILED,
                       'tests.skipped' if all(v == 'skipped' for v in loader) else 'tests.import_error', counts)
    if set(observed) != expected:
        return Verdict(VerificationStatus.INVALID, 'suite.mismatch', counts)
    if required is not None:                           # TASK scope: decided on the cumulative set only
        mine = [observed[t] for t in required]
        if all(v == 'passed' for v in mine):
            return Verdict(VerificationStatus.PASSED, 'tests.passed', counts)
        if any(v in ('failed', 'error') for v in mine):
            return Verdict(VerificationStatus.FAILED, 'tests.failed', counts)
        if any(v == 'skipped' for v in mine):
            return Verdict(VerificationStatus.FAILED, 'tests.skipped', counts)
        return Verdict(VerificationStatus.FAILED, 'tests.not_passed', counts)
    if all_passed:
        return Verdict(VerificationStatus.PASSED, 'tests.passed', counts)
    if counts.failed or counts.errors:
        return Verdict(VerificationStatus.FAILED, 'tests.failed', counts)
    if counts.skipped:
        return Verdict(VerificationStatus.FAILED, 'tests.skipped', counts)
    return Verdict(VerificationStatus.FAILED, 'tests.not_passed', counts)
