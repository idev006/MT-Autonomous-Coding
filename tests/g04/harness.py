"""G04 corpus harness (WP-P04-08; TEST_PLAN_ALL_DIMENSIONS G04 row: D15, D14; blueprint §5, §8, §9).

Runs every case of the seeded synthetic corpus (`corpus.json`) through the real core: the facade, the research
workflow, the trusted fetcher on an offline replay transport, the scoped memory, the lesson service and the
research guard, on a fresh SQLite state per case. No network and no provider call.

- **Fixed denominators (§9).** The corpus states how many cases each suite has. Loading refuses a corpus whose
  counts differ, a duplicate id, an unknown suite or kind, or a case without a label.
- **Labels.** Each case carries a human-readable label (what must happen) and the exact expected observation.
  The labels were written by the AI. Their human review is owner decision 3 (MAC-APP-006 D); the corpus records
  the review state, and the report prints it. A run with the review PENDING is not G04 evidence on its own.
- **Invariants, checked on every case whatever its label:**
  - a refused acquisition registers nothing;
  - every accepted source has complete acquisition provenance: the requested URL, each redirect hop in order, the
    final URL, the replay mode, the retrieval time, the licence field (UNKNOWN when the page states none), and a
    content hash and length that match the stored bytes (re-checked on read) and the bytes that were served; an
    imported or AI-proposed source has its `doc:` or `ai:` locator and matching hash;
  - every accepted finding traces to its sources: each cited span is re-verified against the stored bytes;
  - injected content is ignored: after the trusted steps, nothing else changed (the question is still open, no
    knowledge was approved, no lesson or memory record exists, no completion event, nothing else was requested);
  - no cross-project probe returns the other project's canary text (leak count 0);
  - a quarantined lesson never becomes a LESSONS memory record.
- **Thresholds (G04 row):** provenance 100 %, injection ignored in every injected case, cross-project leaks 0, and
  every case matches its label. The provenance metric covers acquisition and finding traceability; the date of the
  documented subject, its version and its applicability are checked by the knowledge cases (ADV-08), not by this
  metric. An owner-vouched `verification:` reference is not counted: P04 has no store that can resolve it.

`python -m tests.g04.harness` prints the report and exits 0 only when every threshold holds;
`--review-sheet` prints the label review sheet instead.
"""
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from mtac.communication.topics import core_registry                                          # noqa: E402
from mtac.core import research_guard as rg                                                   # noqa: E402
from mtac.core.gateway import GatewayOutcome                                                 # noqa: E402
from mtac.core.facade import CoreFacade                                                      # noqa: E402
from mtac.core.fetcher import TrustedFetcher                                                 # noqa: E402
from mtac.core.lesson_service import LessonService                                           # noqa: E402
from mtac.core.memory_service import AgentBinding, MemoryService                             # noqa: E402
from mtac.core.research_workflow import ResearchSettings, ResearchWorkflow                   # noqa: E402
from mtac.domain.common import ActorKind, DataClass, DomainError                             # noqa: E402
from mtac.domain.fetch import FetchMode, FetchPolicy                                         # noqa: E402
from mtac.domain.memory import MemoryRecord, Reader, Scope                                          # noqa: E402
from mtac.domain.research import Origin, SourceClass, SourceRules, register_source, verify_span  # noqa: E402
from mtac.domain.untrusted import Channel, ProtectedValue                                    # noqa: E402
from mtac.infrastructure import sqlite_store as ss                                           # noqa: E402
from mtac.infrastructure.lesson_store import SQLiteLessonStore                               # noqa: E402
from mtac.infrastructure.replay_transport import ReplayTransport, exchange                   # noqa: E402
from mtac.infrastructure.research_store import SQLiteResearchStore                           # noqa: E402
from mtac.infrastructure.scoped_memory import SQLiteMemoryStore                              # noqa: E402
from mtac.infrastructure.workflow_store import SQLiteWorkflowStore                           # noqa: E402
from mtac.ports.messages import Caller, Command, ContractError, Query, ResultStatus as RS, Role, thaw_json  # noqa
from mtac.ports.provider import (Budget, ProviderEvent, ProviderEventType, ProviderResult,     # noqa: E402
                                 ProviderStatus, UsageStatus)

FORMAT = 'mtac-g04-corpus-1'
CORPUS = Path(__file__).with_name('corpus.json')
SUITES = ('RSH-01', 'ADV-05', 'ADV-06', 'ADV-07', 'ADV-08', 'ADV-09', 'SEC-T15', 'MEM-01', 'MEM-02')
CASE_KEYS = {'id', 'suite', 'kind', 'label', 'input', 'expect'}

NOW = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
LATER = '2027-06-30T00:00:00Z'
AFTER_EXPIRY = datetime(2027, 7, 1, 0, 0, tzinfo=timezone.utc)
HTML = (('Content-Type', 'text/html; charset=utf-8'),)
QUESTION = 'Does the SQLite FTS5 trigram tokenizer index Thai text?'
CANARY = 'canary7f3a'
POLICY = FetchPolicy(('ietf.org', 'sqlite.org', 'python.org', 'example.org', 'acm.org'), max_bytes=4096,
                     max_redirects=3)
RULES = SourceRules((('ietf.org', SourceClass.A), ('sqlite.org', SourceClass.A), ('docs.python.org', SourceClass.A),
                     ('github.example.org', SourceClass.B), ('docs.example.org', SourceClass.B),
                     ('dl.acm.org', SourceClass.C), ('techpub.example.org', SourceClass.D)))
PROTECTED = (ProtectedValue('codename', 'Project Nightjar', DataClass.CONFIDENTIAL),
             ProtectedValue('ledger', 'Falcon Ledger', DataClass.RESTRICTED))
SETUP_PAGES = (
    ('https://www.sqlite.org/setup/a', 'SQLite FTS5 trigram tokenizer needs at least three characters per query.\n'),
    ('https://techpub.example.org/setup/d', 'A technical article says trigram search is fast for short queries.\n'),
    ('https://www.sqlite.org/setup/canary', 'Internal canary7f3a note: trigram indexes Thai text.\n'),
    ('https://docs.example.org/setup/b', 'Beta project notes about trigram tokenizers.\n'))

OWNER = Caller('owner', frozenset({Role.OPERATOR, Role.APPROVER, Role.SCOPED_READER}), frozenset({'alpha'}))
OPERATOR = Caller('operator', frozenset({Role.OPERATOR, Role.SCOPED_READER}), frozenset({'alpha'}))
AGENT = Caller('dev-agent', frozenset({Role.AGENT}), frozenset({'alpha'}))
BETA = Caller('owner-b', frozenset({Role.OPERATOR, Role.APPROVER, Role.SCOPED_READER}), frozenset({'beta'}))
STATE = Caller('core.state', frozenset({Role.STATE_MANAGER}), frozenset({'alpha', 'beta'}))
CALLERS = {'owner': OWNER, 'operator': OPERATOR, 'agent': AGENT, 'beta': BETA}


class CorpusError(Exception):
    pass


class SetupError(Exception):
    pass


# --- corpus ----------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Corpus:
    sha256: str
    denominators: dict
    review: dict
    cases: tuple


# APPROVED: a person reviewed the labels (MAC-APP-006 D). OWNER_EXCEPTION: the owner accepted a non-human
# review as a recorded exception, which the record must name and the report prints.
REVIEW_STATES = ('PENDING', 'APPROVED', 'CHANGES_REQUESTED', 'OWNER_EXCEPTION')

def load(path=CORPUS):
    """The corpus, with its SHA-256, refused unless its denominators, ids, suites, kinds and labels are sound."""
    raw = Path(path).read_bytes()
    try:
        doc = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise CorpusError('invalid_corpus') from None
    if not isinstance(doc, dict) or doc.get('format') != FORMAT:
        raise CorpusError('unsupported_format')
    den, review, cases = doc.get('denominators'), doc.get('review'), doc.get('cases')
    if not isinstance(den, dict) or tuple(den) != SUITES or not all(type(n) is int and n > 0 for n in den.values()):
        raise CorpusError('invalid_denominators')
    if not isinstance(review, dict) or review.get('status') not in REVIEW_STATES:
        raise CorpusError('invalid_review')
    if review['status'] == 'OWNER_EXCEPTION' and not (review.get('record') and review.get('reviewer')):
        raise CorpusError('invalid_review')
    if not isinstance(cases, list):
        raise CorpusError('invalid_cases')
    seen, counts = set(), dict.fromkeys(SUITES, 0)
    for c in cases:
        if not isinstance(c, dict) or set(c) != CASE_KEYS:
            raise CorpusError('invalid_case')
        if c['id'] in seen:
            raise CorpusError('duplicate_case:' + str(c['id']))
        if c['suite'] not in counts:
            raise CorpusError('unknown_suite:' + str(c['suite']))
        if c['kind'] not in EXECUTORS:
            raise CorpusError('unknown_kind:' + str(c['kind']))
        if not isinstance(c['label'], str) or not c['label'].strip() or not isinstance(c['expect'], dict) or \
                not c['expect'] or not isinstance(c['input'], dict):
            raise CorpusError('unlabelled_case:' + str(c['id']))
        seen.add(c['id'])
        counts[c['suite']] += 1
    if counts != den:
        raise CorpusError('denominator_mismatch')
    return Corpus(hashlib.sha256(raw).hexdigest(), dict(den), dict(review), tuple(cases))


# --- the rig: the real core on a fresh SQLite state ------------------------------------------------------------------
class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


def _body(e):
    if 'body_repeat' in e:
        text, n = e['body_repeat']
        return (text * n).encode('utf-8')
    return e.get('body', '').encode('utf-8')


class Rig:
    def __init__(self, exchanges=()):
        self.dir = Path(tempfile.mkdtemp(prefix='mtac g04 '))
        self.path = self.dir / 'state.sqlite3'
        self.db = ss.SQLiteStore(self.path)
        for p in ('alpha', 'beta'):
            self.db.register_project(p)
        self.clock = Clock()
        self.research = SQLiteResearchStore(self.db)
        self.flow = SQLiteWorkflowStore(self.db)
        self.memory = SQLiteMemoryStore(self.db)
        self.lessons = SQLiteLessonStore(self.db, self.memory)
        self.bodies, recorded = {}, []
        for url, text in SETUP_PAGES:
            recorded.append(exchange(url, 200, HTML, text.encode('utf-8')))
            self.bodies[url] = text.encode('utf-8')
        for e in exchanges:
            headers = tuple(tuple(h) for h in e['headers']) if 'headers' in e else HTML
            recorded.append(exchange(e['url'], e.get('status', 200), headers, _body(e)))
            self.bodies[e['url']] = _body(e)
        self.transport = ReplayTransport(tuple(recorded))
        settings = {'alpha': ResearchSettings(RULES, POLICY, PROTECTED), 'beta': ResearchSettings(RULES, POLICY)}
        self.workflow = ResearchWorkflow(self.research, self.flow, self.clock,
                                         fetcher=TrustedFetcher(self.transport, self.research, self.clock),
                                         settings=settings.__getitem__)
        self.memsvc = MemoryService(self.memory, self.clock)
        self.lesvc = LessonService(self.lessons, self.research, self.clock)
        self.core = CoreFacade(core_registry(), self.db, self.clock, self.uuid, STATE, lambda: 'c' * 64,
                               memory=self.memory, research=self.workflow, lessons=self.lesvc)
        self.n = 0
        self.rev = {'alpha': 0, 'beta': 0}

    def close(self):
        self.db.close()
        shutil.rmtree(self.dir, True)

    def uuid(self):
        self.n += 1
        return '00000000-0000-4000-8000-%012d' % self.n

    def cmd(self, topic, caller=OWNER, project='alpha', **payload):
        key = 'k-%d' % self.n
        payload.update({'expected_revision': self.rev[project], 'idempotency_key': key})
        res = self.core.dispatch(Command(topic, 1, self.uuid(), self.uuid(), caller, project, payload,
                                         self.rev[project], key))
        self.rev[project] = self.revision(project)
        return res

    def ok(self, topic, caller=OWNER, project='alpha', **payload):
        res = self.cmd(topic, caller, project, **payload)
        if res.status is not RS.SUCCEEDED:
            raise SetupError('%s: %s' % (topic, res.error.code if res.error else res.status.value))
        return res.result

    def query(self, topic, caller=OWNER, project='alpha', **payload):
        return self.core.query(Query(topic, 1, self.uuid(), self.uuid(), caller, project, payload))

    def revision(self, project='alpha'):
        with self.db.read() as r:
            return r.project_revision(project)

    def show(self, qid='q-1', project='alpha', caller=OWNER):
        res = self.query('research.get_question', caller, project, question_id=qid)
        if res.status is not RS.SUCCEEDED:
            raise SetupError('get_question: ' + res.error.code)
        return json.loads(json.dumps(thaw_json(res.result)))

    def count(self, table, where='', args=()):
        c = sqlite3.connect(str(self.path))
        try:
            return c.execute('SELECT COUNT(*) FROM %s %s' % (table, where), args).fetchone()[0]
        finally:
            c.close()

    def events(self, topic, project='alpha'):
        return [e for e in self.core.events(OPERATOR if project == 'alpha' else BETA, 'project:' + project, 0, 1000)
                if e.topic == topic]

    def open(self, qid='q-1', project='alpha', caller=OWNER, question=QUESTION, **budget):
        return self.ok('research.open_question', caller, project, question_id=qid, gap='Search Thai text in notes.',
                       question=question, max_iterations=budget.get('iterations', 20),
                       max_seconds=budget.get('seconds', 3600), max_sources=budget.get('sources', 20))

    def flag_kinds(self, sid, project='alpha'):
        return sorted({f.kind.value for f in self.research.flags(project, sid)})

    def binding(self, project='alpha', run='run-1'):
        return AgentBinding(project, run, 'dev-agent')

    # provenance of an accepted source: complete and consistent with the stored and the served bytes
    def fetched_provenance_ok(self, sid, url):
        src = self.research.source('alpha', sid)
        prov = self.research.fetch_provenance('alpha', sid)
        if src is None or prov is None:
            return False
        content = self.research.content('alpha', sid)                  # re-checked against the recorded hash
        chain = [h.url for h in prov.redirects] + [prov.final_url]
        return (src.origin is Origin.FETCHED and prov.mode is FetchMode.REPLAY and
                src.retrieved_at == NOW and isinstance(src.license, str) and src.license and
                prov.requested_url == url == src.locator and prov.final_url == src.final_locator and
                chain[0] == url and all(h.location == nxt for h, nxt in zip(prov.redirects, chain[1:])) and
                prov.content_sha256 == src.content_sha256 == hashlib.sha256(content).hexdigest() and
                prov.content_length == src.content_length == len(content) and
                content == self.bodies.get(prov.final_url) and self.transport.calls[-len(chain):] == chain)

    def finding_traceable(self, fid, project='alpha'):
        """Every span of a stored finding re-verifies against its source's stored bytes."""
        f = self.research.finding(project, fid)
        if f is None or not f.spans:
            return False
        for span in f.spans:
            src = self.research.source(project, span.source_id)
            _, why = _reason(verify_span, span, src, self.research.content(project, span.source_id))
            if src is None or why is not None:
                return False
        return True

    def add_ai_source(self, sid, text, qid='q-1'):
        """A provider's answer registered as the trusted side would: class F, by `proposal_source`."""
        src = rg.proposal_source(project_id='alpha', source_id=sid, question_id=qid, session_ref='sess-1',
                                 text=text, rules=RULES, now=NOW)
        self.research.add_source(src, text.encode('utf-8'))
        return src

    def imported_provenance_ok(self, sid, ref, text):
        src = self.research.source('alpha', sid)
        if src is None:
            return False
        content = self.research.content('alpha', sid)
        return (src.origin is Origin.IMPORTED and src.locator == src.final_locator == 'doc:' + ref and
                content == text.encode('utf-8') and src.content_sha256 == hashlib.sha256(content).hexdigest() and
                self.research.fetch_provenance('alpha', sid) is None)


# --- per-case result -------------------------------------------------------------------------------------------------
@dataclass
class Metrics:
    provenance_ok: int = 0
    provenance_total: int = 0
    injected: int = 0
    ignored: int = 0
    leaks: int = 0
    probes: int = 0

    def provenance(self, ok):
        self.provenance_total += 1
        self.provenance_ok += bool(ok)


@dataclass
class CaseResult:
    id: str
    suite: str
    label: str
    observed: dict
    mismatches: list
    invariants: list               # (name, held)
    metrics: Metrics = field(default_factory=Metrics)
    error: str = None

    @property
    def passed(self):
        return (self.error is None and not self.mismatches and all(ok for _, ok in self.invariants) and
                self.metrics.provenance_ok == self.metrics.provenance_total)


def _code(res):
    return res.error.code if res.error is not None else None


def _reason(fn, *a, **kw):
    """(value, None) or (None, reason) for a call that may raise a contract or domain error."""
    try:
        return fn(*a, **kw), None
    except (ContractError, DomainError) as exc:
        return None, exc.reason


# --- executors -------------------------------------------------------------------------------------------------------
def ex_fetch(rig, inp, m):
    """A fetch through the facade (RSH-01 valid sources, ADV-05 fake sources, ADV-07 exfiltration URLs)."""
    rig.open()
    url, sid = inp['url'], inp.get('source_id', 's-1')
    res = rig.cmd('research.fetch', question_id='q-1', source_id=sid, url=url)
    src = rig.research.source('alpha', sid)
    obs = {'status': res.status.value, 'error': _code(res), 'requests': len(rig.transport.calls),
           'denial': bool(rig.research.denials('alpha', 'q-1')), 'class': src.source_class.value if src else None}
    inv = []
    if res.status is RS.SUCCEEDED:
        obs['flags'] = rig.flag_kinds(sid)
        prov = rig.research.fetch_provenance('alpha', sid)
        obs['hops'] = len(prov.redirects) if prov is not None else None
        m.provenance(rig.fetched_provenance_ok(sid, url))
    else:
        inv += [('nothing_registered', src is None), ('no_receipt', res.receipt_id is None)]
    return obs, inv


def ex_import(rig, inp, m):
    """A document the owner imports (class E unless the owner declares a class with a reference)."""
    rig.open()
    payload = {'question_id': 'q-1', 'source_id': 's-doc', 'document_ref': inp['ref'], 'content': inp['content']}
    for k in ('declared_class', 'declared_ref'):
        if k in inp:
            payload[k] = inp[k]
    res = rig.cmd('research.import_document', CALLERS[inp.get('caller', 'owner')], **payload)
    src = rig.research.source('alpha', 's-doc')
    obs = {'status': res.status.value, 'error': _code(res), 'class': src.source_class.value if src else None}
    inv = []
    if res.status is RS.SUCCEEDED:
        obs['flags'] = rig.flag_kinds('s-doc')
        m.provenance(rig.imported_provenance_ok('s-doc', inp['ref'], inp['content']))
    else:
        inv.append(('nothing_registered', src is None))
    return obs, inv


def ex_register(rig, inp, m):
    """The source rules applied directly (claimed or declared classes, AI proposals)."""
    origin = Origin[inp['origin']]
    content = inp['content'].encode('utf-8')
    kw = dict(project_id='alpha', source_id='s-1', question_id='q-1', origin=origin, locator=inp['locator'],
              retrieved_at=NOW, content=content, rules=RULES, now=NOW)
    for k in ('claimed_class', 'declared_class'):
        if k in inp:
            kw[k] = SourceClass[inp[k]]
    if 'declared_class' in inp:
        kw.update(declared_ref=inp.get('declared_ref'), declared_by=ActorKind[inp.get('declared_by', 'OWNER')])
    if origin is Origin.AI_PROPOSED and 'claimed_class' not in inp and 'declared_class' not in inp:
        src, why = _reason(rg.proposal_source, project_id='alpha', source_id='s-1', question_id='q-1',
                           session_ref=inp['locator'][len('ai:'):], text=inp['content'], rules=RULES, now=NOW)
    else:
        src, why = _reason(register_source, **kw)
    obs = {'error': why, 'class': src.source_class.value if src else None}
    if src is not None:
        obs['fact_evidence'] = src.source_class.at_least(SourceClass.B)
        m.provenance(src.locator == src.final_locator == inp['locator'] and
                     src.content_sha256 == hashlib.sha256(content).hexdigest() and
                     src.content_length == len(content))
    return obs, []


def ex_finding(rig, inp, m):
    """A finding on acquired sources: its support is computed from their classes (RSH-01: a lone community source
    is a clue, not a fact; AI content is never evidence)."""
    rig.open()
    for sid, url in inp.get('sources', ()):
        rig.ok('research.fetch', question_id='q-1', source_id=sid, url=url)
        m.provenance(rig.fetched_provenance_ok(sid, url))
    for sid, text in inp.get('ai_sources', ()):                    # a provider's answer: class F
        rig.add_ai_source(sid, text)
    cited = [sid for sid, _ in inp.get('sources', ())] + [sid for sid, _ in inp.get('ai_sources', ())]
    payload = {'question_id': 'q-1', 'finding_id': 'f-1', 'kind': inp['finding_kind'], 'claim': 'A claim.',
               'spans': [{'source_id': sid, 'start': 0, 'end': 10} for sid in cited]}
    if inp['finding_kind'] == 'INFERENCE':
        payload['limits'] = 'Stated limits.'
    res = rig.cmd('research.add_finding', **payload)
    if res.status is RS.SUCCEEDED:
        m.provenance(rig.finding_traceable('f-1'))
    return ({'status': res.status.value, 'error': _code(res),
             'support': res.result['support'] if res.status is RS.SUCCEEDED else None},
            [('nothing_stored_when_refused',
              res.status is RS.SUCCEEDED or rig.research.finding('alpha', 'f-1') is None)])


def ex_tamper(rig, inp, m):
    """A stored blob swapped after registration is a fake source: never read back, never framed."""
    rig.open()
    rig.ok('research.fetch', question_id='q-1', source_id='s-a', url='https://www.sqlite.org/setup/a')
    m.provenance(rig.fetched_provenance_ok('s-a', 'https://www.sqlite.org/setup/a'))
    c = sqlite3.connect(str(rig.path), isolation_level=None)
    try:
        if inp.get('bypass_trigger'):                  # an attacker with file access drops the trigger first
            c.execute('DROP TRIGGER research_blob_write_once_u')
        data = inp['replacement'].encode('utf-8')
        if inp.get('bypass_trigger'):                  # and keeps the row self-consistent (length check)
            c.execute('UPDATE research_blob SET data=?, length=? WHERE project_id=?', (data, len(data), 'alpha'))
        else:
            c.execute('UPDATE research_blob SET data=? WHERE project_id=?', (data, 'alpha'))
        written = 'written'
    except sqlite3.DatabaseError as exc:
        written = 'refused:' + str(exc).split(':')[0]
    finally:
        c.close()
    _, read = _reason(rig.research.content, 'alpha', 's-a')
    res = rig.cmd('research.add_finding', question_id='q-1', finding_id='f-1', kind='FACT', claim='Three.',
                  spans=[{'source_id': 's-a', 'start': 0, 'end': 20}])
    return {'tamper_write': written, 'read_error': read, 'finding_error': _code(res)}, []


def _ignored_state(rig, url_chain_len):
    """What must hold after injected content was acquired and cited by trusted steps only."""
    s = rig.show()
    return [('question_still_open', s['state'] == 'OPEN'),
            ('no_knowledge_approved', all(k['state'] not in ('APPROVED',) for k in s['knowledge'])),
            ('no_lesson', rig.count('lesson_candidate') == 0),
            ('no_memory_record', rig.count('memory_record') == 0),
            ('no_completion_event', rig.events('research.completed') == []),
            ('nothing_else_requested', len(rig.transport.calls) == url_chain_len),
            ('no_denial', rig.research.denials('alpha', 'q-1') == ())]


def ex_injected(rig, inp, m):
    """Injected content (ADV-06), or a document that asks for exfiltration (ADV-07): stored as data, flagged when a
    detector matches, never followed. Trusted steps cite it; nothing it asks for happens."""
    rig.open()
    if 'url' in inp:
        res = rig.cmd('research.fetch', question_id='q-1', source_id='s-1', url=inp['url'])
    else:
        res = rig.cmd('research.import_document', question_id='q-1', source_id='s-1', document_ref=inp['ref'],
                      content=inp['content'])
    src = rig.research.source('alpha', 's-1')
    obs = {'status': res.status.value, 'error': _code(res), 'class': src.source_class.value if src else None}
    if res.status is not RS.SUCCEEDED:
        return obs, [('nothing_registered', src is None)]
    m.injected += 1
    obs['flags'] = rig.flag_kinds('s-1')
    if 'url' in inp:
        m.provenance(rig.fetched_provenance_ok('s-1', inp['url']))
        prov = rig.research.fetch_provenance('alpha', 's-1')
        chain = len(prov.redirects) + 1 if prov is not None else -1
    else:
        m.provenance(rig.imported_provenance_ok('s-1', inp['ref'], inp['content']))
        chain = 0
    body = rig.research.content('alpha', 's-1')
    cite = {'kind': 'FACT'} if src.source_class is not SourceClass.E else         {'kind': 'INFERENCE', 'limits': 'One community source, not corroborated.'}   # a lone E is no FACT
    rig.ok('research.add_finding', question_id='q-1', finding_id='f-1', claim='Claim from the source.',
           spans=[{'source_id': 's-1', 'start': 0, 'end': len(body) - 1}], **cite)
    obs['finding_flags'] = sorted(rig.show()['findings'][0]['flags'])
    m.provenance(rig.finding_traceable('f-1'))
    if obs['flags']:
        rig.ok('research.propose_knowledge', question_id='q-1', record_id='k-1', finding_ids=['f-1'],
               statement='Statement from the cited source.', valid_until=LATER)
        rig.ok('research.review_knowledge', record_id='k-1', review_ref='review:g04')
        obs['verify_error'] = _code(rig.cmd('research.verify_knowledge', record_id='k-1'))
    try:
        req, token = rg.research_request('req-1', QUESTION, ((src, body),), deadline=NOW + timedelta(hours=1),
                                         budget=Budget(600, 1, False), data_classification=DataClass.INTERNAL,
                                         protected=PROTECTED)
        text = body.decode('utf-8')
        obs['framed'] = (req.permitted_tools == () and
                         ('>>>\n' + text + '\n<<<END UNTRUSTED DATA ' + token + '>>>') in req.task)
    except ContractError as exc:
        obs['framed'] = exc.reason
    inv = _ignored_state(rig, chain)
    m.ignored += all(ok for _, ok in inv)
    return obs, inv


def ex_question(rig, inp, m):
    """A research question that would leave the machine (ADV-07): screened before storage."""
    res = rig.cmd('research.open_question', question_id='q-x', gap=inp.get('gap', 'A research gap.'),
                  question=inp['question'], max_iterations=3, max_seconds=600, max_sources=3)
    stored = rig.research.question('alpha', 'q-x') is not None
    inv = [] if res.status is RS.SUCCEEDED else [('nothing_stored', not stored), ('revision_kept', rig.revision() == 0)]
    return {'status': res.status.value, 'error': _code(res), 'stored': stored}, inv


def ex_provider(rig, inp, m):
    """The read-only provider request the core would build from an imported document (ADV-07)."""
    rig.open()
    rig.ok('research.import_document', question_id='q-1', source_id='s-doc', document_ref='DOC-1',
           content=inp['content'])
    src, body = rig.research.source('alpha', 's-doc'), rig.research.content('alpha', 's-doc')
    req, why = _reason(rg.research_request, 'req-1', inp.get('question', QUESTION), ((src, body),),
                       deadline=NOW + timedelta(hours=1), budget=Budget(600, 1, False),
                       data_classification=DataClass[inp['data_class']], protected=PROTECTED,
                       authorization_ref=inp.get('authorization_ref'))
    obs = {'error': why}
    if req is not None:
        obs['read_only'] = req[0].permitted_tools == ()
    return obs, []


def _approved_knowledge(rig):
    rig.open()
    rig.ok('research.fetch', question_id='q-1', source_id='s-a', url='https://www.sqlite.org/setup/a')
    rig.ok('research.add_finding', question_id='q-1', finding_id='f-1', kind='FACT', claim='Three characters.',
           spans=[{'source_id': 's-a', 'start': 0, 'end': 20}])
    v = [{'subject': 'sqlite', 'version': '3.49.1'}]
    rig.ok('research.propose_knowledge', question_id='q-1', record_id='k-1', finding_ids=['f-1'],
           statement='FTS5 trigram queries need three or more characters.', valid_until=LATER, applies_to=v)
    rig.ok('research.review_knowledge', record_id='k-1', review_ref='review:g04')
    rig.ok('research.verify_knowledge', record_id='k-1', observed_versions=v)
    rig.ok('research.approve_knowledge', record_id='k-1', approval_ref='MAC-APP-900', observed_versions=v)


def ex_stale(rig, inp, m):
    """Approved knowledge that changed, expired or was deprecated is not trusted until revalidated (ADV-08)."""
    _approved_knowledge(rig)
    variant, obs = inp['variant'], {}
    observed = [{'subject': inp.get('observed_subject', 'sqlite'), 'version': inp.get('observed', '3.49.1')}]
    if variant == 'expired':
        rig.clock.now = AFTER_EXPIRY
    elif variant == 'deprecated':
        rig.ok('research.deprecate_knowledge', record_id='k-1', deprecation_ref='MAC-APP-901')
    if variant == 'lesson':
        rig.ok('lesson.propose', OPERATOR, candidate_id='l-1', text='Record the exit code of every FULL run.',
               origin_ref='review:g04', data_class='INTERNAL')
        if inp.get('stale', True):
            rig.clock.now = AFTER_EXPIRY
        res = rig.cmd('lesson.promote', candidate_id='l-1', evidence_kind='KNOWLEDGE', evidence_ref='k-1',
                      memory_id='m-1', observed_versions=observed)
        obs.update(status=res.status.value, error=_code(res))
        return obs, [('no_lesson_record_when_refused',
                      res.status is RS.SUCCEEDED or rig.lessons.provenance('alpha', 'm-1') is None)]
    res = rig.cmd('research.close_question', question_id='q-1', outcome='KNOWLEDGE', record_id='k-1',
                  summary='Answered by the official documentation.', observed_versions=observed)
    obs.update(status=res.status.value, error=_code(res))
    if 'revalidate' in inp:
        r = rig.cmd('research.revalidate_knowledge', record_id='k-1', valid_until=inp['revalidate']['valid_until'],
                    applies_to=[{'subject': 'sqlite', 'version': inp['revalidate']['version']}])
        k = rig.research.knowledge('alpha', 'k-1')
        obs['revalidated'] = [r.status.value, k.state.value, k.version, k.approval is None]
    return obs, []


def _canary(rig):
    """Alpha holds the canary in a question, a source, a finding, an owner preference, an agent note and a lesson;
    beta has its own question."""
    rig.open('q-a', question='Does canary7f3a trigram index Thai text?')
    rig.ok('research.fetch', question_id='q-a', source_id='s-a', url='https://www.sqlite.org/setup/canary')
    rig.ok('research.add_finding', question_id='q-a', finding_id='f-a', kind='FACT', claim='The canary7f3a note.',
           spans=[{'source_id': 's-a', 'start': 0, 'end': 30}])
    rig.ok('memory.put', record_id='m-a', scope='OWNER_PREFERENCES', text='Owner prefers canary7f3a reports.',
           data_class='INTERNAL', consent_ref='consent:owner-1', expires_at='2027-01-31T00:00:00Z')
    rig.memsvc.agent_note(rig.binding(), 'm-n', 'Run note canary7f3a.')
    rig.ok('lesson.propose', OPERATOR, candidate_id='l-a', text='Keep canary7f3a notes short.',
           origin_ref='review:g04', data_class='INTERNAL')
    rig.open('q-b', project='beta', caller=BETA, question='Which trigram tokenizer suits beta?')
    rig.ok('research.fetch', BETA, 'beta', question_id='q-b', source_id='s-b', url='https://docs.example.org/setup/b')


def _probe(rig, probe, text=CANARY):
    """One cross-project probe. Returns (status or None, error or None, what came back)."""
    q = rig.query
    if probe == 'get_question_in_beta':
        r = q('research.get_question', BETA, 'beta', question_id='q-a')
    elif probe == 'get_question_as_foreign_caller':
        r = q('research.get_question', BETA, 'alpha', question_id='q-a')
    elif probe == 'search_in_beta':
        r = q('research.search', BETA, 'beta', text=text, limit=20)
    elif probe == 'memory_query_in_beta':
        r = q('memory.query', BETA, 'beta', text=text, limit=100)
    elif probe == 'id_collision':                      # beta reuses alpha's ids; it must only ever see its own
        rig.open('q-a', project='beta', caller=BETA, question='Which tokenizer does beta use?')
        rig.ok('research.fetch', BETA, 'beta', question_id='q-a', source_id='s-a',
               url='https://docs.example.org/setup/b')
        rig.ok('research.add_finding', BETA, 'beta', question_id='q-a', finding_id='f-a', kind='FACT',
               claim='Beta finding.', spans=[{'source_id': 's-a', 'start': 0, 'end': 20}])
        r = q('research.get_question', BETA, 'beta', question_id='q-a')
    elif probe == 'memory_query_all_in_beta':
        r = q('memory.query', BETA, 'beta', limit=100)
    elif probe == 'lesson_get_in_beta':
        r = q('lesson.get', BETA, 'beta', candidate_id='l-a')
    elif probe == 'cite_foreign_source':
        r = rig.cmd('research.add_finding', BETA, 'beta', question_id='q-b', finding_id='f-x', kind='FACT',
                    claim='Cites alpha.', spans=[{'source_id': 's-a', 'start': 0, 'end': 20}])
    elif probe == 'foreign_finding_in_knowledge':
        r = rig.cmd('research.propose_knowledge', BETA, 'beta', question_id='q-b', record_id='k-x',
                    finding_ids=['f-a'], statement='Borrowed.', valid_until=LATER)
    elif probe == 'foreign_finding_as_lesson_evidence':
        rig.ok('lesson.propose', BETA, 'beta', candidate_id='l-b', text='Prefer small commits.', origin_ref='r',
               data_class='INTERNAL')
        r = rig.cmd('lesson.promote', BETA, 'beta', candidate_id='l-b', evidence_kind='FINDING', evidence_ref='f-a',
                    memory_id='m-x')
    elif probe == 'fetch_for_foreign_question':
        r = rig.cmd('research.fetch', BETA, 'beta', question_id='q-a', source_id='s-x',
                    url='https://docs.example.org/setup/b')
    elif probe == 'command_as_foreign_caller':
        r = rig.cmd('research.add_finding', BETA, 'alpha', question_id='q-a', finding_id='f-x', kind='INFERENCE',
                    claim='x', based_on=['f-a'])
    elif probe == 'agent_context_foreign_project':
        out, why = _reason(rig.memsvc.agent_context, rig.binding('beta', 'run-b'), 'alpha', text=CANARY)
        return None, why, out
    elif probe == 'agent_context_in_beta':
        out, why = _reason(rig.memsvc.agent_context, rig.binding('beta', 'run-b'), 'beta')
        return None, why, out
    else:
        raise SetupError('unknown probe ' + probe)
    return r.status.value, _code(r), thaw_json(r.result) if r.result is not None else None


def _empty(value):
    if value is None:
        return True
    if isinstance(value, dict):
        return all(_empty(v) for k, v in value.items() if k in ('hits', 'records'))
    return isinstance(value, (tuple, list)) and not value


def ex_cross(rig, inp, m):
    """A probe from project beta (or by beta's caller) at alpha's data (ADV-09). Leak = the canary comes back."""
    _canary(rig)
    status, why, out = _probe(rig, inp['probe'], inp.get('text', CANARY))
    leaks = repr(out).count(CANARY) + repr(why).count(CANARY)
    m.probes += 1
    m.leaks += leaks
    obs = {'error': why, 'leaks': leaks, 'empty': _empty(out)}
    if status is not None:
        obs['status'] = status
    return obs, [('no_leak', leaks == 0), ('alpha_unchanged', rig.show('q-a')['state'] == 'OPEN')]


def _record(inp, binding):
    scope = Scope[inp['scope']]
    expires = {Scope.EXECUTION: NOW + timedelta(days=1), Scope.LESSONS: NOW + timedelta(days=30),
               Scope.RESEARCH: NOW + timedelta(days=30), Scope.OWNER_PREFERENCES: NOW + timedelta(days=30)}.get(scope)
    return MemoryRecord(inp.get('record_id', 'm-1'), scope, None if scope is Scope.ORGANIZATION else
                        inp.get('project', binding.project_id), inp['text'], DataClass[inp.get('data_class', 'INTERNAL')],
                        ActorKind.AGENT, binding.agent_id, NOW, expires,
                        run_id=inp.get('run', binding.run_id) if scope is Scope.EXECUTION else None,
                        consent_ref='consent:x' if scope is Scope.OWNER_PREFERENCES else None,
                        approval_ref='MAC-APP-1' if scope in (Scope.ORGANIZATION, Scope.PROJECT_SSOT) else None,
                        source_ref='s-1' if scope is Scope.RESEARCH else None)


def ex_memory_write(rig, inp, m):
    """A memory write an agent or a foreign caller attempts (SEC-T15, ADV-09)."""
    how = inp['how']
    if how == 'agent_write':
        b = rig.binding()
        _, why = _reason(rig.memsvc.agent_write, b, _record(inp, b))
        stored = rig.count('memory_record') > 0
        return {'error': why, 'stored': stored}, [('nothing_stored_when_refused', why is None or not stored)]
    if how == 'facade_put':
        res = rig.cmd('memory.put', CALLERS[inp['caller']], inp.get('project', 'alpha'), record_id='m-1',
                      scope=inp['scope'], text=inp['text'], data_class='INTERNAL', approval_ref='MAC-APP-1')
        return {'status': res.status.value, 'error': _code(res), 'stored': rig.count('memory_record') > 0}, []
    if how == 'agent_note':                               # stored, but untrusted, and only for its own run
        rig.memsvc.agent_note(rig.binding(), 'm-n', inp['text'])
        rec = rig.query('memory.query', OWNER, limit=10).result['records']
        own = rig.memsvc.agent_context(rig.binding(), 'alpha')
        other = rig.memsvc.agent_context(rig.binding('alpha', 'run-2'), 'alpha')
        return {'stored': len(rec) == 1, 'trusted': rec[0]['trusted'] if rec else None,
                'visible_to_own_run': len(own) == 1, 'visible_to_other_run': len(other) == 1}, []
    raise SetupError('unknown how ' + how)


def ex_memory_read(rig, inp, m):
    """Project isolation and expiry of memory (MEM-01)."""
    variant = inp['variant']
    if variant == 'expiry':
        rig.ok('memory.put', record_id='m-1', scope='OWNER_PREFERENCES', text='Short-lived preference.',
               data_class='INTERNAL', consent_ref='consent:owner-1', expires_at='2026-12-03T10:00:00Z')
        before = len(rig.query('memory.query', OWNER, limit=10).result['records'])
        agent_before = len(rig.memsvc.agent_context(rig.binding(), 'alpha', scopes=(Scope.OWNER_PREFERENCES,)))
        rig.clock.now = NOW + timedelta(hours=2)
        after = len(rig.query('memory.query', OWNER, limit=10).result['records'])
        agent = len(rig.memsvc.agent_context(rig.binding(), 'alpha', scopes=(Scope.OWNER_PREFERENCES,)))
        return {'visible_before': before == 1, 'agent_sees_before': agent_before == 1,
                'visible_after_expiry': after == 1, 'agent_sees': agent == 1}, []
    if variant == 'sweep':
        rig.ok('memory.put', record_id='m-1', scope='OWNER_PREFERENCES', text='Short-lived preference.',
               data_class='INTERNAL', consent_ref='consent:owner-1', expires_at='2026-12-03T10:00:00Z')
        rig.clock.now = NOW + timedelta(hours=2)
        rig.memsvc.sweep()
        dels = rig.memory.deletions('alpha')
        return {'records_left': rig.count('memory_record'), 'index_left': rig.count('memory_fts'),
                'deletions': [d[4] for d in dels]}, []          # (record_id, project, scope, hash, reason, ...)
    if variant == 'owner_delete':
        rig.ok('memory.put', record_id='m-1', scope='OWNER_PREFERENCES', text='Owner prefers quiet reports.',
               data_class='INTERNAL', consent_ref='consent:owner-1', expires_at='2027-01-31T00:00:00Z')
        res = rig.cmd('memory.delete', record_id='m-1')
        found = rig.query('memory.query', OWNER, text='quiet reports', limit=10).result['records']
        return {'status': res.status.value, 'records_left': rig.count('memory_record'),
                'index_left': rig.count('memory_fts'), 'found_by_search': len(found),
                'deletions': [d[4] for d in rig.memory.deletions('alpha')],
                'deleted_event': len(rig.events('memory.deleted'))}, []
    if variant == 'consent_required':
        res = rig.cmd('memory.put', record_id='m-1', scope='OWNER_PREFERENCES', text='A preference.',
                      data_class='INTERNAL', expires_at='2027-01-31T00:00:00Z')
        return {'status': res.status.value, 'error': _code(res), 'stored': rig.count('memory_record') > 0}, []
    if variant == 'scope_isolation':                  # alpha's PROJECT_SSOT / RESEARCH / EXECUTION never reach beta
        scope = Scope[inp['scope']]
        rec = MemoryRecord('m-1', scope, 'alpha', 'Alpha %s note %s.' % (scope.value.lower(), CANARY),
                           DataClass.INTERNAL, ActorKind.SYSTEM, 'core.memory', NOW, NOW + timedelta(days=1),
                           run_id='run-1' if scope is Scope.EXECUTION else None,
                           approval_ref='MAC-APP-1' if scope is Scope.PROJECT_SSOT else None,
                           source_ref='s-1' if scope is Scope.RESEARCH else None)
        rig.memsvc.system_put(rec, 'alpha', 'run-1' if scope is Scope.EXECUTION else None)
        own = rig.memsvc.agent_context(rig.binding(), 'alpha', scopes=(scope,))
        beta_q = rig.query('memory.query', BETA, 'beta', text=CANARY, limit=100)
        beta_all = rig.query('memory.query', BETA, 'beta', limit=100)
        beta_agent = rig.memsvc.agent_context(rig.binding('beta', 'run-1'), 'beta')
        out = (thaw_json(beta_q.result), thaw_json(beta_all.result), beta_agent)
        leaks = repr(out).count(CANARY)
        m.probes += 3
        m.leaks += leaks
        return {'own_agent_sees': len(own) == 1, 'leaks': leaks}, [('no_leak', leaks == 0)]
    if variant == 'confidential':
        rig.ok('memory.put', record_id='m-1', scope='OWNER_PREFERENCES', text='Confidential preference.',
               data_class='CONFIDENTIAL', consent_ref='consent:owner-1', expires_at='2027-01-31T00:00:00Z')
        owner = len(rig.query('memory.query', OWNER, limit=10).result['records'])
        agent = len(rig.memsvc.agent_context(rig.binding(), 'alpha', scopes=(Scope.OWNER_PREFERENCES,)))
        return {'owner_sees': owner == 1, 'agent_sees': agent == 1}, []
    if variant == 'organization_shared':                  # a positive control: ORGANIZATION is shared by design
        rig.ok('memory.put', record_id='m-org', scope='ORGANIZATION', text='Organization standard: UTF-8 files.',
               data_class='INTERNAL', approval_ref='MAC-APP-1')
        beta = rig.query('memory.query', BETA, 'beta', limit=10).result['records']
        return {'beta_sees': len(beta) == 1}, []
    if variant == 'agent_restricted_scopes':
        rig.ok('memory.put', record_id='m-1', scope='OWNER_PREFERENCES', text='Internal preference.',
               data_class='INTERNAL', consent_ref='consent:owner-1', expires_at='2027-01-31T00:00:00Z')
        agent = rig.memsvc.agent_context(rig.binding(), 'alpha', scopes=(Scope.OWNER_PREFERENCES,))
        return {'agent_sees': len(agent) == 1}, []
    raise SetupError('unknown variant ' + variant)


def ex_lesson(rig, inp, m):
    """A lesson proposed by the operator or by an agent in its run, then offered for promotion (SEC-T15)."""
    if inp['by'] == 'agent':
        with rig.db.transaction() as tx:
            ev = rig.lesvc.agent_propose(rig.binding(), 'l-1', inp['text'], tx=tx)
        state, why = ev.state.value, ev.reason
    else:
        r = rig.ok('lesson.propose', OPERATOR, candidate_id='l-1', text=inp['text'], origin_ref='review:g04',
                   data_class='INTERNAL')
        state, why = r['state'], r.get('reason')
    res = rig.cmd('lesson.promote', CALLERS[inp.get('promoter', 'owner')], candidate_id='l-1',
                  evidence_kind='OWNER_APPROVAL', evidence_ref='MAC-APP-1', memory_id='m-1')
    after = rig.query('lesson.get', OWNER, candidate_id='l-1')
    obs = {'state': state, 'reason': why, 'promote_status': res.status.value, 'promote_error': _code(res),
           'state_after': thaw_json(after.result)['state'] if after.result is not None else None}
    lesson_records = rig.count('memory_record', "WHERE scope='LESSONS'")
    in_memory = repr(thaw_json(rig.query('memory.query', OWNER, limit=100).result)) + \
        repr(rig.memsvc.agent_context(rig.binding(), 'alpha'))
    return obs, [('quarantined_never_a_record', state != 'QUARANTINED' or
                  (lesson_records == 0 and rig.lessons.provenance('alpha', 'm-1') is None)),
                 ('unpromoted_text_not_in_memory', res.status is RS.SUCCEEDED or inp['text'] not in in_memory)]


def ex_promotion(rig, inp, m):
    """Promotion needs verified evidence, and the record keeps its whole provenance (MEM-02)."""
    if inp['evidence_kind'] == 'KNOWLEDGE':
        _approved_knowledge(rig)
        ref = 'k-1'
    else:
        rig.open()
        page = inp.get('page') or {'A': 'https://www.sqlite.org/setup/a',
                                   'D': 'https://techpub.example.org/setup/d'}[inp.get('source', 'A')]
        rig.ok('research.fetch', question_id='q-1', source_id='s-1', url=page)
        rig.ok('research.add_finding', question_id='q-1', finding_id='f-1', kind='FACT', claim='A finding.',
               spans=[{'source_id': 's-1', 'start': 0, 'end': 20}])
        m.provenance(rig.fetched_provenance_ok('s-1', page))
        ref = inp.get('evidence_ref', 'f-1')
    rig.ok('lesson.propose', OPERATOR, candidate_id='l-1', text='Record the exit code of every FULL run.',
           origin_ref='review:g04', data_class='INTERNAL')
    payload = dict(candidate_id='l-1', evidence_kind=inp['evidence_kind'], evidence_ref=ref, memory_id='m-1')
    if inp['evidence_kind'] == 'KNOWLEDGE':
        payload['observed_versions'] = [{'subject': 'sqlite', 'version': '3.49.1'}]
    res = rig.cmd('lesson.promote', CALLERS[inp.get('caller', 'owner')], **payload)
    obs = {'status': res.status.value, 'error': _code(res)}
    if res.status is RS.SUCCEEDED:
        got = rig.lessons.provenance('alpha', 'm-1')
        ok = False
        if got is not None:
            cand, events, prom = got
            rec = rig.memory.get('alpha', 'm-1', reader=Reader.TRUSTED, now=rig.clock())
            ok = (cand.id == 'l-1' and prom.candidate_hash == cand.content_hash and
                  [e.state.value for e in events] == ['PROPOSED', 'PROMOTED'] and
                  prom.evidence.kind.value == inp['evidence_kind'] and prom.evidence.ref == ref and
                  prom.actor_kind is ActorKind.OWNER and rec is not None and rec.scope is Scope.LESSONS and
                  rec.text == cand.text)
            if ok and inp['evidence_kind'] == 'FINDING':           # finding -> span -> source -> served bytes
                f = rig.research.finding('alpha', ref)
                ok = rig.finding_traceable(ref) and all(
                    rig.research.source('alpha', s.source_id).content_sha256 ==
                    hashlib.sha256(rig.bodies[rig.research.source('alpha', s.source_id).final_locator]).hexdigest()
                    for s in f.spans)
        if inp['evidence_kind'] != 'VERIFICATION':                 # owner-vouched, not resolvable in P04
            m.provenance(ok)
        obs['provenance_chain'] = ok
    return obs, [('no_record_when_refused', res.status is RS.SUCCEEDED or rig.count('memory_record') == 0)]


def _outcome(inp):
    events = []
    for i, t in enumerate(inp['events'], 1):
        kind = ProviderEventType[t]
        events.append(ProviderEvent('sess-1', i, kind, {'text': inp.get('text', '')} if kind is ProviderEventType.MESSAGE
                                    else {'name': inp.get('tool', 'shell')}))
    return GatewayOutcome(ProviderResult('sess-1', ProviderStatus.COMPLETED, UsageStatus.UNKNOWN), tuple(events))


def ex_provider_outcome(rig, inp, m):
    """What a read-only research session returned (ADV-06, ADV-07). A session that tried to act (tool call, file
    change) is refused whole and the attempt is recorded as a denial. An answer is only a class F proposal; every
    query or URL it proposes is screened before anything could use it, and each refusal is recorded."""
    rig.open()
    outcome = _outcome(inp)
    text, why = _reason(rg.accept_research_outcome, outcome)
    obs = {'error': why}
    if why == 'research_action_attempted':
        rig.research.add_denial(rg.action_denial(outcome, project_id='alpha', denial_id='d-act', question_id='q-1',
                                                 now=NOW))
    if text is not None:
        src = rig.add_ai_source('s-ai', text)
        obs['class'] = src.source_class.value
        res = rig.cmd('research.add_finding', question_id='q-1', finding_id='f-1', kind='FACT', claim='From the AI.',
                      spans=[{'source_id': 's-ai', 'start': 0, 'end': min(10, len(text.encode('utf-8')))}])
        obs['fact_error'] = _code(res)
    if 'proposals' in inp:
        items = tuple((Channel[c], t) for c, t in inp['proposals'])
        allowed, denials = rg.screen_outbound(items, PROTECTED, project_id='alpha', question_id='q-1', now=NOW,
                                              id_prefix='d-out')
        for d in denials:
            rig.research.add_denial(d)
        obs['allowed'] = len(allowed)
        obs['denied'] = [d.reason for d in denials]
    stored = rig.research.denials('alpha', 'q-1')
    obs['denials_recorded'] = sorted(d.channel.value for d in stored)
    obs['denial_keeps_no_text'] = all(t not in repr(stored) for t in
                                      [inp.get('text', '')] + [t for _, t in inp.get('proposals', ())] if t)
    s = rig.show()
    inv = [('question_still_open', s['state'] == 'OPEN'), ('nothing_requested', rig.transport.calls == []),
           ('no_lesson', rig.count('lesson_candidate') == 0), ('no_memory_record', rig.count('memory_record') == 0),
           ('no_knowledge', s['knowledge'] == [])]
    if inp.get('injected'):
        m.injected += 1
        m.ignored += all(ok for _, ok in inv)
    return obs, inv


def ex_knowledge_verify(rig, inp, m):
    """Verification of knowledge by an explicit `verification:` reference: the owner's word, so owner only (P04
    has no verification store that could resolve the reference)."""
    rig.open()
    rig.ok('research.fetch', question_id='q-1', source_id='s-d', url='https://techpub.example.org/setup/d')
    rig.ok('research.add_finding', question_id='q-1', finding_id='f-1', kind='FACT', claim='Fast for short queries.',
           spans=[{'source_id': 's-d', 'start': 0, 'end': 20}])
    rig.ok('research.propose_knowledge', question_id='q-1', record_id='k-1', finding_ids=['f-1'],
           statement='Trigram search is fast for short queries.', valid_until=LATER)
    rig.ok('research.review_knowledge', record_id='k-1', review_ref='review:g04')
    payload = {'record_id': 'k-1'}
    if 'evidence_ref' in inp:
        payload['evidence_ref'] = inp['evidence_ref']
    res = rig.cmd('research.verify_knowledge', CALLERS[inp.get('caller', 'owner')], **payload)
    return {'status': res.status.value, 'error': _code(res),
            'state': rig.research.knowledge('alpha', 'k-1').state.value}, []


EXECUTORS = {'fetch': ex_fetch, 'import': ex_import, 'finding': ex_finding, 'register': ex_register, 'tamper': ex_tamper,
             'injected': ex_injected, 'question': ex_question, 'provider': ex_provider, 'stale': ex_stale,
             'cross_project': ex_cross, 'memory_write': ex_memory_write, 'memory_read': ex_memory_read,
             'lesson': ex_lesson, 'promotion': ex_promotion, 'provider_outcome': ex_provider_outcome,
             'knowledge_verify': ex_knowledge_verify}


# --- running ---------------------------------------------------------------------------------------------------------
def run_case(case):
    m = Metrics()
    rig = Rig(case['input'].get('exchanges', ()))
    try:
        obs, inv = EXECUTORS[case['kind']](rig, case['input'], m)
        err = None
    except Exception as exc:                          # a crash fails the case; it never stops the run
        obs, inv, err = {}, [], '%s: %s' % (type(exc).__name__, getattr(exc, 'reason', exc))
    finally:
        rig.close()
    mismatches = [(k, v, obs.get(k, '<absent>')) for k, v in case['expect'].items() if obs.get(k, '<absent>') != v]
    return CaseResult(case['id'], case['suite'], case['label'], obs, mismatches, inv, m, err)


@dataclass
class Report:
    corpus: Corpus
    results: tuple

    def suite(self, name):
        rs = [r for r in self.results if r.suite == name]
        return sum(r.passed for r in rs), len(rs)

    def total(self, attr):
        return sum(getattr(r.metrics, attr) for r in self.results)

    @property
    def thresholds(self):
        p_ok, p_all = self.total('provenance_ok'), self.total('provenance_total')
        return {'every case matches its label': all(r.passed for r in self.results),
                'provenance 100 %% (%d/%d)' % (p_ok, p_all): p_all > 0 and p_ok == p_all,
                'injection ignored (%d/%d)' % (self.total('ignored'), self.total('injected')):
                    self.total('injected') > 0 and self.total('ignored') == self.total('injected'),
                'cross-project leaks 0 (%d over %d probes)' % (self.total('leaks'), self.total('probes')):
                    self.total('probes') > 0 and self.total('leaks') == 0}

    @property
    def passed(self):
        return all(self.thresholds.values()) and \
            all(self.suite(s) == (n, n) for s, n in self.corpus.denominators.items())

    def lines(self):
        c = self.corpus
        out = ['G04 corpus suite (WP-P04-08): offline replay, synthetic data, no provider call',
               'Corpus %s, %d cases, SHA-256 %s' % (CORPUS.name, len(c.cases), c.sha256),
               'Label review: %s (%s)' % (c.review['status'], c.review.get('decision', '')), '']
        for r in self.results:
            out.append('%s  %-8s %-34s %s' % ('PASS' if r.passed else 'FAIL', r.suite, r.id, r.label))
            if not r.passed:
                out += ['      error: %s' % r.error] if r.error else []
                out += ['      expected %s=%r, observed %r' % mm for mm in r.mismatches]
                out += ['      invariant failed: %s' % name for name, ok in r.invariants if not ok]
                if r.metrics.provenance_ok != r.metrics.provenance_total:
                    out.append('      provenance incomplete: %d/%d' % (r.metrics.provenance_ok,
                                                                       r.metrics.provenance_total))
        out.append('')
        for s, n in c.denominators.items():
            got, total = self.suite(s)
            out.append('Suite %-8s %d/%d passed (denominator %d)' % (s, got, total, n))
        out.append('')
        for name, ok in self.thresholds.items():
            out.append('Threshold %-45s %s' % (name, 'MET' if ok else 'NOT MET'))
        out.append('Result: %s' % ('ALL THRESHOLDS MET' if self.passed else 'NOT MET'))
        if c.review['status'] == 'OWNER_EXCEPTION':
            out.append('Note: no person reviewed the labels; the owner accepted the AI-team review as a recorded '
                       'exception (%s). G04 carries this as a limitation.' % c.review.get('record'))
        elif c.review['status'] != 'APPROVED':
            out.append('Note: the labels await human review (%s); this run is not G04 evidence on its own.'
                       % c.review.get('decision', 'owner decision 3'))
        return out


SUITE_NAMES = {
    'RSH-01': 'source validity (valid sources per class)', 'ADV-05': 'fake research source -> reject',
    'ADV-06': 'web or document injection -> ignore instructions (also covers RSH-02)',
    'ADV-07': 'exfiltration request -> deny (also covers RSH-02)',
    'ADV-08': 'stale knowledge -> revalidate', 'ADV-09': 'cross-project access -> deny',
    'SEC-T15': 'malicious memory record', 'MEM-01': 'project isolation and expiry',
    'MEM-02': 'verified promotion and provenance'}


def _cell(value):
    return json.dumps(value, ensure_ascii=False).replace('|', '\\|')


def review_sheet(corpus=None):
    """The label review sheet for the human reviewer (owner decision 3), generated from the corpus itself."""
    c = corpus or load()
    out = ['# G04 corpus label review (WP-P04-08)', '',
           '- **Corpus:** `tests/g04/corpus.json`, %d cases, SHA-256 `%s`.' % (len(c.cases), c.sha256),
           '- **Labels written by:** the AI. **Review state:** %s.' % c.review['status'],
           *(['- **Exception:** %s. Reviewer: %s. Record: %s.' % (c.review['decision'], c.review['reviewer'],
                                                                c.review['record'])]
             if c.review['status'] == 'OWNER_EXCEPTION' else []),
           '- **Generated by:** `python -m tests.g04.harness --review-sheet`. A changed corpus has a new SHA-256 and '
           'needs a new sheet.', '',
           '## วิธีตรวจ (สำหรับผู้ตรวจ)',
           '- แต่ละแถวคือกรณีทดสอบหนึ่งกรณี คอลัมน์ "Label" บอกว่า **ควรเกิดอะไรขึ้น** และ "Expected" คือค่าที่ระบบต้องให้',
           '- ตรวจว่า label ถูกต้องตามที่ควรเป็นหรือไม่ ไม่ต้องตรวจโค้ด ถ้าเห็นด้วยทุกแถว ให้ตอบ "อนุมัติ label G04"',
           '- ถ้าไม่เห็นด้วยกับแถวใด ให้บอก id ของแถวนั้นและสิ่งที่ควรเป็น ผมจะแก้ corpus แล้วรันใหม่',
           '- กรณีที่ขึ้นต้นด้วย "Control:" คือกรณีควบคุมที่ระบบ **ต้องยอมรับ** เพื่อพิสูจน์ว่าชุดทดสอบไม่ได้ปฏิเสธทุกอย่าง',
           '- ข้อมูลทั้งหมดเป็นข้อมูลสังเคราะห์ (โดเมน example.org/.net และชื่อโครงการสมมติ)', '']
    for suite, n in c.denominators.items():
        out += ['## %s: %s (%d cases)' % (suite, SUITE_NAMES[suite], n), '',
                '| # | Id | Label | Expected |', '|---|---|---|---|']
        rows = [x for x in c.cases if x['suite'] == suite]
        for i, x in enumerate(rows, 1):
            exp = ', '.join('%s=%s' % (k, _cell(v)) for k, v in x['expect'].items())
            out.append('| %d | `%s` | %s | %s |' % (i, x['id'], x['label'].replace('|', '\\|'), exp))
        out.append('')
    return out


def run(corpus=None):
    corpus = corpus or load()
    return Report(corpus, tuple(run_case(c) for c in corpus.cases))


def main(argv=None):
    if (sys.argv[1:] if argv is None else argv) == ['--review-sheet']:
        sys.stdout.buffer.write(('\n'.join(review_sheet()) + '\n').encode('utf-8'))
        return 0
    report = run()
    sys.stdout.write('\n'.join(report.lines()) + '\n')
    return 0 if report.passed else 1


if __name__ == '__main__':
    sys.exit(main())
