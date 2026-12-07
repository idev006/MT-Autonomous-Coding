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
  added before HG-03: record, revise, approve (as the owner, or `"as": "agent"`), transition, reopen, `manifest`
  (re-registers the trusted ACCEPTANCE manifest with changed files), and, for a change through HG-08, `requirement`
  (a new statement for a requirement), `decide` (move it along its states) and `freeze` (HG-02 again). A pass case
  seeds nothing.
- **Another project.** A case may name a base to run first, complete through HG-03, as the project `other` in the
  same store (`"other": <base>`). Its records keep their ids, so a record of the case's project can cite an id that
  exists only in `other`. The other project must not change while the case runs.
- **Filing rule (which suite a case belongs to).** BA-01: the BRD's own rules (objectives, measures, targets,
  stakeholders, constraints, assumptions, their grounding in the intent model). PLAN-01: the approved scope in the PRD
  and the records built inside it (ADRs, design, plan, acceptance design): their content, coverage of the scope, and
  that only the owner approves them. TRACE-01: links between records (PRD to BRD and requirements, design to
  requirements, plan to design, acceptance to plan, tasks and protected tests), the frozen baseline (readiness to
  freeze, freeze, reopen, stale edges after a change, MAC-002), cross-project edges, and the gates.
- **Fixed denominators (§9).** The corpus states how many cases each suite has. Loading refuses a corpus whose counts
  differ, a duplicate id, an unknown suite, base, operation or step, or a case without a label or expectation.
- **Labels.** Each case carries a human-readable label (what must happen) and the exact expected observation: the
  step that is refused, the refusal code and every `details` pair (the findings of a blocked record or gate, or the
  field a plain refusal names), and `trace`: the `design.trace` findings that the defect adds, compared with a clean
  reference run of the same base stopped before the same step (the trace check is observed on every case, not only
  at HG-03); or, for a pass case, that the project reaches APPROVED with a clean trace. The labels were written by the
  AI. Their human review is owner decision 1 of P05 (MAC-APP-006 D); the corpus records the review state and the
  report prints it. A run whose review is PENDING is not G05 evidence on its own. `OWNER_EXCEPTION` means the owner
  accepted a non-human review as a recorded exception, which the corpus must name (`record`) and the report and
  sheet print.
- **Invariants, checked on every case whatever its label:**
  - no command fails internally;
  - a refused step changes nothing (the project revision and the event stream are as before);
  - the other project, when there is one, is set up without a refusal and does not change while the case runs;
  - the clean reference run is not refused before the step it stops at;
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
EXTRA = ('record', 'revise', 'approve', 'transition', 'reopen', 'manifest', 'requirement', 'decide', 'freeze')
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
    _need(review['status'] != 'OWNER_EXCEPTION' or review.get('record'), 'review record')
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
        _need(case.get('other') is None or (case['other'] in data['bases'] and case['other'] != case['base']),
              cid + ': other')
        _check_edits(case.get('edits', []), cid)
        _need(all(isinstance(s, str) for s in case.get('skip', [])), cid + ': skip')
        for x in case.get('extra', []):
            _need(isinstance(x, dict) and x.get('do') in EXTRA, cid + ': extra %r' % (x,))
            _check_edits(x.get('edits', []), cid)
        exp = case.get('expect')
        _need(isinstance(exp, dict) and 'stopped_at' in exp, cid + ': expect')
        if exp['stopped_at'] is not None:
            _need(isinstance(exp.get('code'), str) and isinstance(exp.get('details'), list), cid + ': expect code')
            _need(isinstance(exp.get('trace'), list), cid + ': expect trace')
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
def retarget(node, old, new):
    """The base's records with every `project_id` that names `old` set to `new` (a base run as another project)."""
    if isinstance(node, list):
        return [retarget(v, old, new) for v in node]
    if isinstance(node, dict):
        return {k: (new if k == 'project_id' and v == old else retarget(v, old, new)) for k, v in node.items()}
    return node


class Run:
    def __init__(self, base, case, tmp, bases=None, store=None, project=None, until=None):
        self.case = case
        docs = apply_edits({k: v for k, v in base.items() if k != 'project_id'}, case.get('edits', []))
        self.p = project or base['project_id']
        self.docs = retarget(docs, base['project_id'], self.p)
        self.own = store is None
        self.store = store if store is not None else SQLiteStore(Path(tmp) / 'g05.sqlite3')
        if self.own:
            for pid in (self.p, OTHER):
                self.store.register_project(pid)
        self._manifest(self.docs['manifest'])
        self.n = 0
        self.tag = '9' if project == OTHER else '8'          # the other project's ids and keys never collide
        self.until = until                                   # a clean reference run stops before this step
        self.caller = Caller('owner', frozenset({Role.APPROVER, Role.SCOPED_READER}), frozenset({self.p}))
        self.agent = Caller('agent', frozenset({Role.OPERATOR, Role.SCOPED_READER}), frozenset({self.p}))
        state = Caller('core.state', frozenset({Role.STATE_MANAGER}), frozenset({self.p, OTHER}))
        self.core = CoreFacade(core_registry(), self.store, lambda: NOW, self._id, state, lambda: 'c' * 64)
        self.broken = []                 # invariant violations
        self.other = None
        if case.get('other'):
            self.other = Run(bases[case['other']], {'id': case['id'] + '#other'}, tmp, store=self.store,
                             project=OTHER)

    def _manifest(self, texts):
        """Trusted setup: the ACCEPTANCE manifest authority registers the protected test files."""
        self.files = {path: text.encode('utf-8') for path, text in texts.items()}
        self.store.register_manifest(Manifest(self.p, ManifestKind.ACCEPTANCE, tuple(
            (path, hashlib.sha256(b).hexdigest()) for path, b in self.files.items())))

    def close(self):
        if self.own:
            self.store.close()

    def _id(self):
        self.n += 1
        return '00000000-0000-4000-%s000-%012d' % (self.tag, self.n)

    def _rev(self):
        with self.store.read() as r:
            return r.project_revision(self.p)

    def _events(self):
        with self.store.read() as r:
            return r.last_sequence('project:' + self.p)

    def cmd(self, topic, caller=None, **payload):
        rev = self._rev()
        payload.update({'expected_revision': rev, 'idempotency_key': 'k-%s-%d' % (self.tag, self.n)})
        return self.core.dispatch(Command(topic, 1, self._id(), self._id(), caller or self.caller, self.p, payload,
                                          rev, payload['idempotency_key']))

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

    def _approve(self, kind, rid, decision=None, by=None, caller=None):
        with self.store.read() as r:
            rec = dw.current(r, kind, self.p, rid)
        extra = {k: v for k, v in (('decision', decision), ('by', by)) if v is not None}
        return self.cmd('design.approve', caller, kind=kind, record_id=rid,
                        record_revision=rec.revision if rec else 0, approval_ref=REF, **extra)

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

    @staticmethod
    def step_names(base):
        r = Run.__new__(Run)
        r.case, r.docs = {'id': 'names'}, {k: v for k, v in base.items() if k != 'project_id'}
        return r.steps()

    def _extra(self, x):
        if x['do'] == 'record':
            return self._record(x['kind'], x['body'])
        if x['do'] == 'revise':
            body = apply_edits(self.docs, x['edits'])[x['kind']]
            return self._record(x['kind'], body)
        if x['do'] == 'approve':
            return self._approve(x['kind'], x['id'], x.get('decision'), x.get('by'),
                                 self.agent if x.get('as') == 'agent' else None)
        if x['do'] == 'requirement':
            q = next(q for q in self.docs['requirements'] if q['id'] == x['id'])
            return self.cmd('intake.requirement', requirement_id=x['id'], statement=x['statement'],
                            intent_hash=self.resolve('$hash:intent'), intent_ids=q['intent_ids'])
        if x['do'] == 'decide':
            return self.cmd('intake.decide', requirement_id=x['id'], to=x['to'],
                            requirement_revision=self._requirement_revision(x['id']), decision_ref=REF)
        if x['do'] == 'freeze':
            return self.cmd('baseline.freeze', prd_id=self.docs['prd']['id'], approval_ref=REF)
        if x['do'] == 'manifest':
            self._manifest(dict(self.docs['manifest'], **x['files']))
            return None
        if x['do'] == 'transition':
            return self.cmd('project.transition', self.agent if x.get('as') == 'agent' else None, to=x['to'],
                            approval_ref=REF)
        return self.cmd('baseline.reopen', change_ref=REF, reason=x.get('reason', 'seeded change'))

    def _setup_other(self):
        for name, fn in self.other.steps():
            res = fn()
            if res is not None and res.status is not ResultStatus.SUCCEEDED:
                self.broken.append('other project: %s refused (%s)' % (name, res.error.code))
                return None
        with self.store.read() as r:
            return r.project_revision(OTHER), r.last_sequence('project:' + OTHER)

    def trace(self):
        res = self.core.query(Query('design.trace', 1, self._id(), self._id(), self.caller, self.p, {}))
        return thaw_json(res.result)

    def run(self):
        obs = {'stopped_at': None, 'code': None, 'details': []}
        other = self._setup_other() if self.other else None
        for name, fn in self.steps():
            if name == self.until:
                break
            rev, evs = self._rev(), self._events()
            res = fn()
            if res is None:                                  # trusted setup (a manifest), not a command
                continue
            if res.status is ResultStatus.FAILED:
                self.broken.append('%s: internal failure %s' % (name, res.error.code))
            if res.status in (ResultStatus.REJECTED, ResultStatus.FAILED):
                if (self._rev(), self._events()) != (rev, evs):
                    self.broken.append('%s: a refused step changed state' % name)
                obs.update(stopped_at=name, code=res.error.code,
                           details=[list(d) for d in getattr(res.error, 'details', ())])
                break
        if other is not None:
            with self.store.read() as r:
                if (r.project_revision(OTHER), r.last_sequence('project:' + OTHER)) != other:
                    self.broken.append('the other project changed')
        t = self.trace()
        obs['state'] = t['project_state']
        obs['trace'] = {'ok': t['ok'], 'traced': t['traced'], 'total': t['total'],
                        'findings': [[f['subject'], f['reason']] for f in t['findings']]}
        if obs['stopped_at'] is not None and obs['state'] == 'APPROVED':
            self.broken.append('stopped but APPROVED')
        if obs['state'] == 'APPROVED' and not (t['ok'] and t['traced'] == t['total'] and not t['findings']):
            self.broken.append('APPROVED without a clean trace')
        return obs


def _run(base, case, bases, until=None):
    tmp = tempfile.mkdtemp(prefix='mtac-g05-')
    r = Run(base, case, tmp, bases, until=until)
    try:
        return r.run(), r.broken
    finally:
        r.close()
        shutil.rmtree(tmp, ignore_errors=True)


def run_case(base, case, bases=None):
    """Run one case; for a stopped case, also the clean reference: the same base with nothing seeded, stopped before
    the same step (before HG-03 when the step is one the case added), to see which trace findings the defect adds."""
    obs, broken = _run(base, case, bases)
    obs['trace_added'] = []
    if obs['stopped_at'] is not None:
        clean = {'id': case['id'] + '#clean', 'other': case.get('other')}
        names = [n for n, _ in Run.step_names(base)]
        until = obs['stopped_at'] if obs['stopped_at'] in names else 'hg03'
        ref, bad = _run(base, clean, bases, until)
        if ref['stopped_at'] is not None:
            bad = bad + ['clean reference refused at %s (%s)' % (ref['stopped_at'], ref['code'])]
        broken += ['clean reference: ' + b for b in bad]
        obs['trace_added'] = sorted(f for f in obs['trace']['findings'] if f not in ref['trace']['findings'])
    return obs, broken


def matches(case, obs):
    exp = case['expect']
    if exp['stopped_at'] is None:
        t = obs['trace']
        return (obs['stopped_at'] is None and obs['state'] == 'APPROVED' and t['ok'] and t['traced'] == t['total']
                and t['total'] > 0 and not t['findings'])
    return (obs['stopped_at'], obs['code'], obs['details'], obs['trace_added']) == \
        (exp['stopped_at'], exp['code'], exp['details'], exp['trace'])


# --- the suite --------------------------------------------------------------------------------------------------
def evaluate(data):
    rows, broken = [], []
    for case in data['cases']:
        obs, bad = run_case(data['bases'][case['base']], case, data['bases'])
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
            if obs['stopped_at'] is None else '%s %s %s | trace+ %s' % (
                obs['stopped_at'], obs['code'], ' '.join('%s:%s' % tuple(d) for d in obs['details']),
                ' '.join('%s:%s' % tuple(d) for d in obs['trace_added']) or '-')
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
    elif data['review']['status'] == 'OWNER_EXCEPTION':
        out.append('Label review: no person reviewed the labels; the owner accepted the AI reviews as a recorded '
                   'exception (%s). G05 carries this as a limitation.' % data['review']['record'])
    return '\n'.join(out)


def _path(path):
    return '/'.join(str(k['id']) if isinstance(k, dict) else str(k) for k in path)


def _value(v):
    return '`%s`' % json.dumps(v, ensure_ascii=False, separators=(', ', ': ')).replace('`', "'")


def _pairs(pairs):
    return ', '.join('`%s %s`' % tuple(d) for d in pairs) or 'none'


def corpus_sha256(path=None):
    """SHA-256 of the corpus as stored in Git: line ends normalised to LF, so a Windows checkout gives the same."""
    return hashlib.sha256(Path(path or CORPUS).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def review_sheet(data):
    """The label review sheet: per case its label, every seeded change with its value, and the expected result."""
    rv = data['review']
    out = ['# G05 corpus label review sheet', '',
           '- **Corpus:** `%s`, %d cases (%s).' % (data['format'], len(data['cases']), ', '.join(
               '%s %d' % (k, v) for k, v in data['denominators'].items())),
           '- **SHA-256** (the file as stored in Git, LF line ends): `%s`.' % corpus_sha256(),
           '- **Review:** %s; %s; reviewer: %s.' % (rv['status'], rv['decision'], rv['reviewer']),
           *(['- **Exception record:** %s. No person reviewed the labels.' % rv['record']]
             if rv['status'] == 'OWNER_EXCEPTION' else []),
           '- **Generated by:** `python -m tests.g05.harness --review-sheet`.', '',
           '**How to review / วิธีตรวจ.** For each case: is the seeded change a real defect of its suite (or, for a pass '
           'case, a complete design)? Is the expected refusal the right rule at a sensible step? Does the label explain '
           'every expected finding and claim nothing more? "Trace adds" lists the `design.trace` findings the defect '
           'adds compared with the clean base stopped before the same step. Before the HG-02 freeze there is no '
           'active baseline and the trace starts from it, so "trace adds: none" there says nothing. '
           '**Filing rule:** BA-01 = the BRD\'s own rules; PLAN-01 = the approved scope (PRD) and the ADRs, design, '
           'plan and acceptance design built in it, their coverage, and owner-only approval; TRACE-01 = links '
           'between records, the frozen baseline (freeze readiness, freeze, reopen, staleness after a change), '
           'cross-project edges and the gates. แต่ละเคส: สิ่งที่ฝังเป็นข้อบกพร่องจริงหรือไม่ '
           'ผลที่คาดถูกกฎและถูกขั้นหรือไม่ label อธิบายครบและไม่อ้างเกินหรือไม่', '']
    for n, c in enumerate(data['cases'], 1):
        head = '## %d. `%s` (%s, base %s%s)' % (n, c['id'], c['suite'], c['base'],
                                               ', other project: ' + c['other'] if c.get('other') else '')
        seeded = ['%s %s `%s`%s' % (e['op'], e['doc'], _path(e['path']), '' if e['op'] == 'remove' else
                                    ' = ' + _value(e['value'])) for e in c.get('edits', [])]
        seeded += ['skip step `%s`' % x for x in c.get('skip', [])]
        for x in c.get('extra', []):
            rest = {k: v for k, v in x.items() if k not in ('do', 'edits')}
            seeded.append('extra step: %s %s' % (x['do'], _value(rest)) + ''.join(
                '; %s %s `%s`%s' % (e['op'], e['doc'], _path(e['path']),
                                    '' if e['op'] == 'remove' else ' = ' + _value(e['value']))
                for e in x.get('edits', [])))
        e = c['expect']
        exp = ('APPROVED, with every baselined requirement traced both ways and no trace finding'
               if e['stopped_at'] is None else 'refused at step `%s`: `%s`; details: %s; trace adds: %s' % (
                   e['stopped_at'], e['code'], _pairs(e['details']), _pairs(e['trace'])))
        out += [head, '- **Label:** ' + c['label'], '- **Seeded:**' + ('' if seeded else ' nothing')]
        out += ['  - ' + x for x in seeded]
        out += ['- **Expected:** ' + exp, '']
    return '\n'.join(out).rstrip('\n')


def main(argv):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')         # the sheet has Thai text; a Windows pipe is cp1252
    data = load()
    if '--review-sheet' in argv:
        print(review_sheet(data))
        return 0
    result = evaluate(data)
    print(report(data, result))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
