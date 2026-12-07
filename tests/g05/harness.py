"""G05 corpus harness (WP-P05-08; TEST_PLAN_ALL_DIMENSIONS G05 row: D15, BA-01, PLAN-01, TRACE-01; blueprint §9, §10).

Runs every case of the seeded synthetic corpus (`corpus.json`) through the real core: the facade topics of WP-07a and
WP-07b, on a fresh SQLite state per case. No network, no provider and no model call.

- **Base projects.** The corpus holds complete synthetic designs (intent model, requirements, interview, BRD, PRD,
  ADRs, design, plan, acceptance design and the protected acceptance test files). A reference to another record is a
  token that the harness resolves from the store just before it sends the record, as a client would:
  `$hash:intent` (the intent model's hash), `$ref:<kind>:<id>` (the current version of a record), `$baseline` (the
  active baseline), `$manifest` (the ACCEPTANCE manifest) and `$sha:<path>` (a protected test file).
- **Steps.** Each case runs the same named steps in order: intake (`intent`, `req:<id>`, `decide:<id>:<state>`,
  `question:<id>`, `answer:<id>`), `record:brd`, `approve:brd`, `record:prd`, `approve:prd`, `freeze`, `hg02`, for each
  ADR `record:adr:<id>` and `accept:adr:<id>`, then `record`/`approve` of the design, plan and acceptance design,
  the case's extra steps (`extra:<n>`), `hg03`, and a `design.trace` query. The run stops at the first refused step.
- **Cases.** A case names a base project and seeds one defect: `edits` to the base records (set, append, remove at
  a path; a path step `{"id": x}` selects the list element with that id), `skip` (steps left out) and `extra` (steps
  added before HG-03). A pass case seeds nothing.
- **Fixed denominators (§9).** The corpus states how many cases each suite has. Loading refuses a corpus whose counts
  differ, a duplicate id, an unknown suite, base, operation or step, or a case without a label or expectation.
- **Labels.** Each case carries a human-readable label (what must happen) and the exact expected observation: the
  step that is refused, the refusal code and every finding in `details`; or, for a pass case, that the project
  reaches APPROVED with a clean trace. The labels were written by the AI. Their human review is owner decision 1 of
  P05 (MAC-APP-006 D); the corpus records the review state and the report prints it. A run whose review is PENDING
  is not G05 evidence on its own.
- **Invariants, checked on every case whatever its label:**
  - no command fails internally;
  - a refused step changes nothing (the project revision and the event stream are as before);
  - a case that stops never reaches APPROVED, and a design that reaches APPROVED has a clean trace;
  - every pass case traces every baselined requirement both ways with no finding (coverage 100 %).
- **Thresholds (G05 row "bidirectional trace, no orphans"):** every case matches its label, every seeded defect is
  stopped before APPROVED (detection 100 %), every pass case reaches APPROVED with trace coverage 100 % and no
  finding, and no invariant is broken.

`python -m tests.g05.harness` prints the report and exits 0 only when every threshold holds;
`--review-sheet` prints the label review sheet instead.
"""
import copy
import hashlib
import json
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from mtac.communication.topics import core_registry                                      # noqa: E402
from mtac.core import design_workflow as dw                                              # noqa: E402
from mtac.core.facade import CoreFacade                                                  # noqa: E402
from mtac.domain.intent import model_from_canonical                                      # noqa: E402
from mtac.domain.manifest import Manifest, ManifestKind                                  # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                 # noqa: E402
from mtac.ports.messages import Caller, Command, Query, ResultStatus, Role, thaw_json    # noqa: E402

CORPUS = Path(__file__).resolve().parent / 'corpus.json'
FORMAT = 'mtac-g05-corpus-1'
SUITES = ('BA-01', 'PLAN-01', 'TRACE-01')
REVIEW_STATES = ('PENDING', 'REVIEWED', 'OWNER_EXCEPTION')
OPS = ('set', 'append', 'remove')
DOCS = ('intent', 'requirements', 'questions', 'answers', 'brd', 'prd', 'adrs', 'design', 'plan', 'acceptance',
        'manifest')
EXTRA = ('record', 'revise', 'approve', 'transition', 'reopen')
NOW = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
REF = 'TEST-G05'                         # synthetic approval ref: records no owner decision
OTHER = 'other'
ZERO = '0' * 64


class CorpusError(ValueError):
    pass


# --- loading ----------------------------------------------------------------------------------------------------
def _need(cond, what):
    if not cond:
        raise CorpusError(what)


def _check_edits(edits, where):
    _need(isinstance(edits, list), where + ': edits must be a list')
    for e in edits:
        _need(isinstance(e, dict) and e.get('op') in OPS and e.get('doc') in DOCS and isinstance(e.get('path'), list),
              where + ': bad edit %r' % (e,))
        _need(e['op'] == 'remove' or 'value' in e, where + ': edit without value')


def load(path=CORPUS):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    _need(data.get('format') == FORMAT, 'format')
    review = data.get('review') or {}
    _need(review.get('status') in REVIEW_STATES and review.get('decision') and review.get('reviewer'), 'review')
    _need(isinstance(data.get('bases'), dict) and data['bases'], 'bases')
    for name, base in data['bases'].items():
        _need(set(base) == set(DOCS) | {'project_id'}, 'base %s: documents' % name)
    denominators = data.get('denominators') or {}
    _need(set(denominators) == set(SUITES), 'denominators')
    seen, counts = set(), dict.fromkeys(SUITES, 0)
    for case in data.get('cases') or ():
        cid = case.get('id')
        _need(isinstance(cid, str) and cid and cid not in seen, 'duplicate or missing id %r' % cid)
        seen.add(cid)
        _need(case.get('suite') in SUITES, cid + ': suite')
        _need(isinstance(case.get('label'), str) and len(case['label']) > 10, cid + ': label')
        _need(case.get('base') in data['bases'], cid + ': base')
        _check_edits(case.get('edits', []), cid)
        _need(all(isinstance(s, str) for s in case.get('skip', [])), cid + ': skip')
        for x in case.get('extra', []):
            _need(isinstance(x, dict) and x.get('do') in EXTRA, cid + ': extra %r' % (x,))
            _check_edits(x.get('edits', []), cid)
        exp = case.get('expect')
        _need(isinstance(exp, dict) and 'stopped_at' in exp, cid + ': expect')
        if exp['stopped_at'] is not None:
            _need(isinstance(exp.get('code'), str) and isinstance(exp.get('details'), list), cid + ': expect code')
        counts[case['suite']] += 1
    _need(counts == denominators, 'denominators %r differ from the cases %r' % (denominators, counts))
    return data


# --- edits and tokens -------------------------------------------------------------------------------------------
def _step(node, key):
    if isinstance(key, dict):
        for i, e in enumerate(node):
            if (isinstance(e, dict) and e.get('id') == key['id']) or (isinstance(e, list) and e and e[0] == key['id']):
                return i
        raise CorpusError('no element with id %r' % key['id'])
    return key


def apply_edits(docs, edits):
    docs = copy.deepcopy(docs)
    for e in edits:
        node, path = docs[e['doc']], e['path']
        for key in path[:-1]:
            node = node[_step(node, key)]
        last = _step(node, path[-1]) if path else None
        if e['op'] == 'set':
            node[last] = copy.deepcopy(e['value'])
        elif e['op'] == 'append':
            (node[last] if path else node).append(copy.deepcopy(e['value']))
        else:
            del node[last]
    return docs


# --- one run ----------------------------------------------------------------------------------------------------
class Run:
    def __init__(self, base, case, tmp):
        self.case = case
        self.docs = apply_edits({k: v for k, v in base.items() if k != 'project_id'}, case.get('edits', []))
        self.p = base['project_id']
        self.store = SQLiteStore(Path(tmp) / 'g05.sqlite3')
        for pid in (self.p, OTHER):
            self.store.register_project(pid)
        files = {path: text.encode('utf-8') for path, text in self.docs['manifest'].items()}
        self.store.register_manifest(Manifest(self.p, ManifestKind.ACCEPTANCE,
                                              tuple((path, hashlib.sha256(b).hexdigest()) for path, b in files.items())))
        self.files = files
        self.n = 0
        self.caller = Caller('owner', frozenset({Role.APPROVER, Role.SCOPED_READER}), frozenset({self.p}))
        state = Caller('core.state', frozenset({Role.STATE_MANAGER}), frozenset({self.p, OTHER}))
        self.core = CoreFacade(core_registry(), self.store, lambda: NOW, self._id, state, lambda: 'c' * 64)
        self.broken = []                 # invariant violations

    def close(self):
        self.store.close()

    def _id(self):
        self.n += 1
        return '00000000-0000-4000-8000-%012d' % self.n

    def _rev(self):
        with self.store.read() as r:
            return r.project_revision(self.p)

    def _events(self):
        with self.store.read() as r:
            return r.last_sequence('project:' + self.p)

    def cmd(self, topic, **payload):
        rev = self._rev()
        payload.update({'expected_revision': rev, 'idempotency_key': 'k-%d' % self.n})
        return self.core.dispatch(Command(topic, 1, self._id(), self._id(), self.caller, self.p, payload, rev,
                                          payload['idempotency_key']))

    # tokens are resolved from the store just before a record is sent
    def resolve(self, value):
        if isinstance(value, list):
            return [self.resolve(v) for v in value]
        if isinstance(value, dict):
            return {k: self.resolve(v) for k, v in value.items()}
        if not (isinstance(value, str) and value.startswith('$')):
            return value
        with self.store.read() as r:
            if value == '$hash:intent':
                try:
                    return model_from_canonical(self.docs['intent']).content_hash
                except ValueError:
                    return ZERO
            if value == '$baseline':
                b = r.active_baseline(self.p)
                return [1, ZERO] if b is None else [b.seq, b.content_hash]
            if value == '$manifest':
                return r.active_manifest(self.p, ManifestKind.ACCEPTANCE).hash
            if value.startswith('$sha:'):
                return hashlib.sha256(self.files[value[5:]]).hexdigest()
            if value.startswith('$ref:'):
                _, kind, rid = value.split(':', 2)
                rec = dw.current(r, kind, self.p, rid)
                return [rid, 1, ZERO] if rec is None else [rec.id, rec.version, rec.content_hash]
        raise CorpusError('unknown token %r' % value)

    def _record(self, kind, body):
        return self.cmd('design.record', kind=kind, record=self.resolve(body))

    def _approve(self, kind, rid, decision=None, by=None):
        with self.store.read() as r:
            rec = dw.current(r, kind, self.p, rid)
        extra = {k: v for k, v in (('decision', decision), ('by', by)) if v is not None}
        return self.cmd('design.approve', kind=kind, record_id=rid, record_revision=rec.revision if rec else 0,
                        approval_ref=REF, **extra)

    def _requirement_revision(self, rid):
        with self.store.read() as r:
            return next((q.revision for q in r.requirements(self.p) if q.id == rid), 0)

    def steps(self):
        d = self.docs
        out = [('intent', lambda: self.cmd('intake.intent', model=d['intent']))]
        for q in d['requirements']:
            out.append(('req:' + q['id'], lambda q=q: self.cmd(
                'intake.requirement', requirement_id=q['id'], statement=q['statement'],
                intent_hash=self.resolve('$hash:intent'), intent_ids=q['intent_ids'])))
            for to in q['decide']:
                out.append(('decide:%s:%s' % (q['id'], to), lambda q=q, to=to: self.cmd(
                    'intake.decide', requirement_id=q['id'], to=to,
                    requirement_revision=self._requirement_revision(q['id']), decision_ref=REF)))
        for q in d['questions']:
            out.append(('question:' + q['id'], lambda q=q: self.cmd('intake.question', question=self.resolve(q))))
        for a in d['answers']:
            out.append(('answer:' + a['question_id'], lambda a=a: self.cmd(
                'intake.answer', question_id=a['question_id'], value=a['value'], answer_ref=REF)))
        out += [('record:brd', lambda: self._record('brd', d['brd'])),
                ('approve:brd', lambda: self._approve('brd', d['brd']['id'])),
                ('record:prd', lambda: self._record('prd', d['prd'])),
                ('approve:prd', lambda: self._approve('prd', d['prd']['id'])),
                ('freeze', lambda: self.cmd('baseline.freeze', prd_id=d['prd']['id'], approval_ref=REF)),
                ('hg02', lambda: self.cmd('project.transition', to='DESIGN', approval_ref=REF))]
        for a in d['adrs']:
            out += [('record:adr:' + a['id'], lambda a=a: self._record('adr', a)),
                    ('accept:adr:' + a['id'], lambda a=a: self._approve('adr', a['id'], 'ACCEPT'))]
        for kind in ('design', 'plan', 'acceptance'):
            out += [('record:' + kind, lambda kind=kind: self._record(kind, d[kind])),
                    ('approve:' + kind, lambda kind=kind: self._approve(kind, d[kind]['id']))]
        for i, x in enumerate(self.case.get('extra', []), 1):
            out.append(('extra:%d' % i, lambda x=x: self._extra(x)))
        out.append(('hg03', lambda: self.cmd('project.transition', to='APPROVED', approval_ref=REF)))
        names = [n for n, _ in out]
        for s in self.case.get('skip', []):
            if s not in names:
                raise CorpusError('%s: unknown step to skip %r' % (self.case['id'], s))
        return [(n, f) for n, f in out if n not in self.case.get('skip', [])]

    def _extra(self, x):
        if x['do'] == 'record':
            return self._record(x['kind'], x['body'])
        if x['do'] == 'revise':
            body = apply_edits(self.docs, x['edits'])[x['kind']]
            return self._record(x['kind'], body)
        if x['do'] == 'approve':
            return self._approve(x['kind'], x['id'], x.get('decision'), x.get('by'))
        if x['do'] == 'transition':
            return self.cmd('project.transition', to=x['to'], approval_ref=REF)
        return self.cmd('baseline.reopen', change_ref=REF, reason=x.get('reason', 'seeded change'))

    def run(self):
        obs = {'stopped_at': None, 'code': None, 'details': []}
        for name, fn in self.steps():
            rev, evs = self._rev(), self._events()
            res = fn()
            if res.status is ResultStatus.FAILED:
                self.broken.append('%s: internal failure %s' % (name, res.error.code))
            if res.status in (ResultStatus.REJECTED, ResultStatus.FAILED):
                if (self._rev(), self._events()) != (rev, evs):
                    self.broken.append('%s: a refused step changed state' % name)
                obs.update(stopped_at=name, code=res.error.code,
                           details=[list(d) for d in getattr(res.error, 'details', ())])
                break
        res = self.core.query(Query('design.trace', 1, self._id(), self._id(), self.caller, self.p, {}))
        t = thaw_json(res.result)
        obs['state'] = t['project_state']
        obs['trace'] = {'ok': t['ok'], 'traced': t['traced'], 'total': t['total'],
                        'findings': [[f['subject'], f['reason']] for f in t['findings']]}
        if obs['stopped_at'] is not None and obs['state'] == 'APPROVED':
            self.broken.append('stopped but APPROVED')
        if obs['state'] == 'APPROVED' and not (t['ok'] and t['traced'] == t['total'] and not t['findings']):
            self.broken.append('APPROVED without a clean trace')
        return obs


def run_case(base, case):
    tmp = tempfile.mkdtemp(prefix='mtac-g05-')
    r = Run(base, case, tmp)
    try:
        return r.run(), r.broken
    finally:
        r.close()
        shutil.rmtree(tmp, ignore_errors=True)


def matches(case, obs):
    exp = case['expect']
    if exp['stopped_at'] is None:
        t = obs['trace']
        return (obs['stopped_at'] is None and obs['state'] == 'APPROVED' and t['ok'] and t['traced'] == t['total']
                and t['total'] > 0 and not t['findings'])
    return (obs['stopped_at'], obs['code'], obs['details']) == (exp['stopped_at'], exp['code'], exp['details'])


# --- the suite --------------------------------------------------------------------------------------------------
def evaluate(data):
    rows, broken = [], []
    for case in data['cases']:
        obs, bad = run_case(data['bases'][case['base']], case)
        rows.append((case, obs, matches(case, obs)))
        broken += ['%s: %s' % (case['id'], b) for b in bad]
    per = {s: [sum(1 for c, _, ok in rows if c['suite'] == s and ok), data['denominators'][s]] for s in SUITES}
    defects = [(c, o) for c, o, _ in rows if c['expect']['stopped_at'] is not None]
    passes = [(c, o) for c, o, _ in rows if c['expect']['stopped_at'] is None]
    detected = sum(1 for _, o in defects if o['stopped_at'] is not None and o['state'] != 'APPROVED')
    clean = sum(1 for c, o in passes if matches(c, o))
    traced = sum(o['trace']['traced'] for _, o in passes)
    total = sum(o['trace']['total'] for _, o in passes)
    # detection and clean passes (100 %) are implied: every row matched its label (a refused step, or APPROVED with a
    # clean trace), and a stop that reaches APPROVED is an invariant violation. The counts are reported, not checked
    # twice.
    ok = all(m for _, _, m in rows) and not broken and passes and defects
    return {'rows': rows, 'per_suite': per, 'detected': [detected, len(defects)], 'clean': [clean, len(passes)],
            'coverage': [traced, total], 'broken': broken, 'ok': bool(ok)}


def report(data, result):
    out = ['G05 corpus %s: %d cases' % (data['format'], len(data['cases'])),
           'Label review: %s (%s; %s)' % (data['review']['status'], data['review']['decision'],
                                          data['review']['reviewer'])]
    for case, obs, ok in result['rows']:
        got = 'APPROVED, trace %d/%d' % (obs['trace']['traced'], obs['trace']['total']) \
            if obs['stopped_at'] is None else '%s %s %s' % (obs['stopped_at'], obs['code'],
                                                           ' '.join('%s:%s' % tuple(d) for d in obs['details']))
        out.append('%s %-8s %-40s %s' % ('MATCH   ' if ok else 'MISMATCH', case['suite'], case['id'], got))
    for s, (m, n) in result['per_suite'].items():
        out.append('suite %-8s matched %d/%d' % (s, m, n))
    out += ['defects stopped before APPROVED: %d/%d' % tuple(result['detected']),
            'pass cases APPROVED with a clean trace: %d/%d' % tuple(result['clean']),
            'trace coverage of pass cases (baselined requirements): %d/%d' % tuple(result['coverage']),
            'invariant violations: %d' % len(result['broken'])]
    out += ['  ' + b for b in result['broken']]
    out.append('G05 thresholds: %s' % ('PASS' if result['ok'] else 'NOT MET'))
    if data['review']['status'] == 'PENDING':
        out.append('Label review is PENDING: this run is not G05 evidence on its own.')
    return '\n'.join(out)


def review_sheet(data):
    out = ['# G05 corpus label review sheet', '',
           'Corpus `%s`, %d cases. For each case: is the label a real G05 defect (or a complete design), and is the '
           'expected result what MTAC must do?' % (data['format'], len(data['cases'])), '',
           '| Id | Suite | Base | Label | Seeded | Expected |', '|---|---|---|---|---|---|']
    for c in data['cases']:
        seeded = '; '.join(['%s %s %s' % (e['op'], e['doc'], '/'.join(str(k['id']) if isinstance(k, dict) else str(k)
                                                                      for k in e['path'])) for e in c.get('edits', [])]
                           + ['skip ' + s for s in c.get('skip', [])]
                           + ['extra %s %s' % (x['do'], x.get('kind', x.get('to', ''))) for x in c.get('extra', [])])
        e = c['expect']
        exp = 'APPROVED, clean trace' if e['stopped_at'] is None else '%s: %s %s' % (
            e['stopped_at'], e['code'], ', '.join('%s %s' % tuple(d) for d in e['details']))
        out.append('| %s | %s | %s | %s | %s | %s |' % (c['id'], c['suite'], c['base'], c['label'].replace('|', '/'),
                                                        seeded or 'nothing', exp))
    return '\n'.join(out)


def main(argv):
    data = load()
    if '--review-sheet' in argv:
        print(review_sheet(data))
        return 0
    result = evaluate(data)
    print(report(data, result))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
