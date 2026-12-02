"""Research provenance store (WP-P04-02; blueprint §5 Research/Knowledge, §7; INT-05, INT-10; RSH-01).

SQLite schema v3 tables, behind `ResearchStorePort`, in the trusted store's own transactions.
- **Project isolation:** every read and write names its project. Every query filters by it, and a citation, blob
  or finding of another project is never found. Cross-project retrieval does not exist at this layer.
- **Write-once provenance:** questions, sources, content blobs and findings cannot be updated or deleted; database
  triggers enforce this.
  - A source is stored only with content whose SHA-256 and length match it.
  - Content is re-checked against its hash on every read, so a tampered blob is refused, not returned.
- **Findings are checked when stored:** every span must be in a stored source of the same project and question,
  and a FACT needs the support the domain rules require (`support_class`). The class found is stored with it.
- **Knowledge is append-only:** each state or version change is a new row with revision = current + 1, an
  optimistic check, and the latest row is the current state. Its findings must exist in the same project.
- **Full-text search** (FTS5, trigram): source text that decodes as UTF-8, finding claims and knowledge
  statements.
  - The query is always one quoted phrase, so FTS syntax in user text is inert.
  - Results are references only. Whether a hit is trusted is decided by the domain rules on the record, never by
    the search.
"""
import json
import sqlite3
from datetime import datetime, timezone

from mtac.domain.common import DomainError, check_aware, check_id
from mtac.domain.research import (Finding, FindingKind, KnowledgeApproval, KnowledgeRecord, KnowledgeState,
                                  Origin, ResearchBudget, ResearchQuestion, SourceClass, SourceRecord, Span,
                                  check_content, support_class)
from mtac.ports.messages import ContractError

SCOPES = ('ORGANIZATION', 'OWNER_PREFERENCES', 'PROJECT_SSOT', 'EXECUTION', 'RESEARCH', 'LESSONS')
KINDS = ('source', 'finding', 'knowledge')
MAX_QUERY = 200
MAX_RESULTS = 100


def _ts(dt):
    return dt.astimezone(timezone.utc).isoformat()


def _dt(text):
    return datetime.fromisoformat(text)


def _j(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _domain(fn):
    """Domain rule violations surface as ContractError with the same stable reason (port contract)."""
    def wrapped(*a, **kw):
        try:
            return fn(*a, **kw)
        except DomainError as exc:
            raise ContractError(exc.reason, exc.subject) from None
    wrapped.__name__, wrapped.__doc__ = fn.__name__, fn.__doc__
    return wrapped


def _text_of(content):
    try:
        return bytes(content).decode('utf-8')
    except UnicodeDecodeError:
        return None                                   # binary content is stored, not indexed


class SQLiteResearchStore:
    """`store` is the trusted SQLiteStore (schema v3)."""

    def __init__(self, store):
        self._store = store

    # --- questions -----------------------------------------------------------------------------------------------
    @_domain
    def add_question(self, q):
        if not isinstance(q, ResearchQuestion):
            raise ContractError('not_a_question', 'question')
        with self._store.transaction() as tx:
            self._project(tx, q.project_id)
            self._insert(tx, 'INSERT INTO research_question VALUES (?,?,?,?,?,?,?)',
                         (q.project_id, q.id, q.gap, q.question,
                          _j({'max_iterations': q.budget.max_iterations, 'max_seconds': q.budget.max_seconds,
                              'max_sources': q.budget.max_sources}),
                          _j(list(q.requirement_ids)), _ts(q.created_at)), 'duplicate_question')

    @_domain
    def question(self, project_id, question_id):
        with self._store.read() as r:
            row = r._c.execute('SELECT * FROM research_question WHERE project_id=? AND id=?',
                               (check_id(project_id, 'project_id'), check_id(question_id, 'question_id'))).fetchone()
        if row is None:
            return None
        b = json.loads(row[4])
        return ResearchQuestion(row[0], row[1], row[2], row[3], ResearchBudget(b['max_iterations'], b['max_seconds'],
                                b['max_sources']), _dt(row[6]), tuple(json.loads(row[5])))

    # --- sources and content ---------------------------------------------------------------------------------------
    @_domain
    def add_source(self, source, content):
        """Store a registered source with exactly its content (write-once)."""
        if not isinstance(source, SourceRecord):
            raise ContractError('not_a_source', 'source')
        check_content(source, content)
        with self._store.transaction() as tx:
            self._project(tx, source.project_id)
            if tx._c.execute('SELECT 1 FROM research_question WHERE project_id=? AND id=?',
                             (source.project_id, source.question_id)).fetchone() is None:
                raise ContractError('unknown_question', 'source.question_id')
            tx._c.execute('INSERT OR IGNORE INTO research_blob VALUES (?,?,?,?)',
                          (source.project_id, source.content_sha256, source.content_length, bytes(content)))
            self._insert(tx, 'INSERT INTO research_source VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                         (source.project_id, source.id, source.question_id, source.origin.value, source.locator,
                          source.final_locator, _ts(source.retrieved_at), source.content_sha256,
                          source.content_length, source.source_class.value, source.license, source.version,
                          source.declared_ref), 'duplicate_source')
            text = _text_of(content)
            if text is not None:
                self._index(tx, text, source.project_id, 'source', source.id, 0)

    @_domain
    def source(self, project_id, source_id):
        with self._store.read() as r:
            return self._source(r, project_id, source_id)

    @staticmethod
    def _source(r, project_id, source_id):
        row = r._c.execute('SELECT * FROM research_source WHERE project_id=? AND id=?',
                           (check_id(project_id, 'project_id'), check_id(source_id, 'source_id'))).fetchone()
        if row is None:
            return None
        return SourceRecord(row[0], row[1], row[2], Origin(row[3]), row[4], row[5], _dt(row[6]), row[7], row[8],
                            SourceClass(row[9]), row[10], row[11], row[12])

    @_domain
    def content(self, project_id, source_id):
        """The source's bytes, re-checked against its recorded hash (a tampered blob raises content_mismatch)."""
        with self._store.read() as r:
            return self._content(r, project_id, source_id)

    def _content(self, r, project_id, source_id):
        src = self._source(r, project_id, source_id)
        if src is None:
            raise ContractError('unknown_source', 'source_id')
        row = r._c.execute('SELECT data FROM research_blob WHERE project_id=? AND sha256=?',
                           (project_id, src.content_sha256)).fetchone()
        try:
            check_content(src, row[0] if row else b'')
        except DomainError as exc:
            raise ContractError(exc.reason, exc.subject) from None
        return bytes(row[0])

    # --- findings --------------------------------------------------------------------------------------------------
    @_domain
    def add_finding(self, finding):
        """Store a finding after checking every citation against stored content; returns its support class."""
        if not isinstance(finding, Finding):
            raise ContractError('not_a_finding', 'finding')
        with self._store.transaction() as tx:
            self._project(tx, finding.project_id)
            if tx._c.execute('SELECT 1 FROM research_question WHERE project_id=? AND id=?',
                             (finding.project_id, finding.question_id)).fetchone() is None:
                raise ContractError('unknown_question', 'finding.question_id')
            for fid in finding.based_on:
                if tx._c.execute('SELECT 1 FROM research_finding WHERE project_id=? AND id=?',
                                 (finding.project_id, fid)).fetchone() is None:
                    raise ContractError('unknown_finding', 'finding.based_on')
            sources, contents = {}, {}
            for span in finding.spans:
                if span.source_id in sources:
                    continue
                src = self._source(tx, finding.project_id, span.source_id)
                if src is None:
                    raise ContractError('dangling_citation', 'finding.spans')
                sources[src.id], contents[src.id] = src, self._content(tx, finding.project_id, src.id)
            support = support_class(finding, sources, contents)
            self._insert(tx, 'INSERT INTO research_finding VALUES (?,?,?,?,?,?,?,?,?,?)',
                         (finding.project_id, finding.id, finding.question_id, finding.claim, finding.kind.value,
                          _j([[s.source_id, s.start, s.end, s.sha256] for s in finding.spans]),
                          _j(list(finding.based_on)), finding.limits, finding.applicability,
                          support.value if support else None), 'duplicate_finding')
            self._index(tx, finding.claim, finding.project_id, 'finding', finding.id, 0)
        return support

    @_domain
    def finding(self, project_id, finding_id):
        with self._store.read() as r:
            row = r._c.execute('SELECT * FROM research_finding WHERE project_id=? AND id=?',
                               (check_id(project_id, 'project_id'), check_id(finding_id, 'finding_id'))).fetchone()
        if row is None:
            return None
        return Finding(row[0], row[1], row[2], row[3], FindingKind(row[4]),
                       tuple(Span(*s) for s in json.loads(row[5])), tuple(json.loads(row[6])), row[7], row[8])

    @_domain
    def finding_support(self, project_id, finding_id):
        with self._store.read() as r:
            row = r._c.execute('SELECT support_class FROM research_finding WHERE project_id=? AND id=?',
                               (check_id(project_id, 'project_id'), check_id(finding_id, 'finding_id'))).fetchone()
        if row is None:
            raise ContractError('unknown_finding', 'finding_id')
        return SourceClass(row[0]) if row[0] else None

    # --- knowledge (append-only versions) --------------------------------------------------------------------------
    @_domain
    def put_knowledge(self, record, *, actor_id, recorded_at, scope='RESEARCH'):
        """Append `record` as the next revision. The first row must be revision 0; later rows must be exactly the
        current revision + 1, of the same project, and in the same scope."""
        if not isinstance(record, KnowledgeRecord):
            raise ContractError('not_a_knowledge_record', 'record')
        if scope not in SCOPES:
            raise ContractError('invalid_scope', 'scope')
        check_aware(recorded_at, 'recorded_at')
        if not isinstance(actor_id, str) or not actor_id:
            raise ContractError('actor_required', 'actor_id')
        with self._store.transaction() as tx:
            self._project(tx, record.project_id)
            head = tx._c.execute('SELECT revision, version, scope FROM knowledge_version WHERE project_id=? AND '
                                 'record_id=? ORDER BY revision DESC LIMIT 1',
                                 (record.project_id, record.id)).fetchone()
            expected = 0 if head is None else head[0] + 1
            if record.revision != expected:
                raise ContractError('stale_revision', 'record.revision')
            if head is not None and (record.version < head[1] or scope != head[2]):
                raise ContractError('history_mismatch', 'record')
            for fid in record.finding_ids:
                if tx._c.execute('SELECT 1 FROM research_finding WHERE project_id=? AND id=?',
                                 (record.project_id, fid)).fetchone() is None:
                    raise ContractError('unknown_finding', 'record.finding_ids')
            a = record.approval
            self._insert(tx, 'INSERT INTO knowledge_version VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                         (record.project_id, record.id, record.revision, record.version, scope, record.state.value,
                          record.statement, _j(list(record.finding_ids)), _j([list(x) for x in record.applies_to]),
                          _ts(record.valid_until), record.review_ref, record.evidence_ref,
                          _j(a.__dict__) if a else None, record.content_hash, actor_id, _ts(recorded_at)),
                         'stale_revision')
            self._index(tx, record.statement, record.project_id, 'knowledge', record.id, record.revision)

    @_domain
    def knowledge(self, project_id, record_id):
        """Current (latest) version, or None."""
        h = self.knowledge_history(project_id, record_id)
        return h[-1] if h else None

    @_domain
    def knowledge_history(self, project_id, record_id):
        with self._store.read() as r:
            rows = r._c.execute('SELECT * FROM knowledge_version WHERE project_id=? AND record_id=? ORDER BY '
                                'revision', (check_id(project_id, 'project_id'),
                                             check_id(record_id, 'record_id'))).fetchall()
        out = []
        for row in rows:
            rec = KnowledgeRecord(row[0], row[1], row[6], tuple(json.loads(row[7])), _dt(row[9]),
                                  tuple(tuple(x) for x in json.loads(row[8])), KnowledgeState(row[5]), row[3], row[2],
                                  row[10], row[11], KnowledgeApproval(**json.loads(row[12])) if row[12] else None)
            if rec.content_hash != row[13]:
                raise ContractError('knowledge_hash_mismatch', 'record')      # stored row altered outside MTAC
            out.append(rec)
        return tuple(out)

    @_domain
    def knowledge_scope(self, project_id, record_id):
        with self._store.read() as r:
            row = r._c.execute('SELECT scope FROM knowledge_version WHERE project_id=? AND record_id=? LIMIT 1',
                               (check_id(project_id, 'project_id'), check_id(record_id, 'record_id'))).fetchone()
        return row[0] if row else None

    # --- search -----------------------------------------------------------------------------------------------------
    @_domain
    def search(self, project_id, text, kinds=KINDS, limit=20):
        """References (kind, ref_id, revision) in this project whose indexed text contains `text` (≥ 3 characters,
        trigram). Knowledge hits are only the current revision of each record."""
        check_id(project_id, 'project_id')
        if not isinstance(text, str) or not 3 <= len(text.strip()) <= MAX_QUERY:
            raise ContractError('invalid_query', 'text')
        kinds = tuple(kinds)
        if not kinds or any(k not in KINDS for k in kinds):
            raise ContractError('invalid_kinds', 'kinds')
        if not isinstance(limit, int) or isinstance(limit, bool) or not 0 < limit <= MAX_RESULTS:
            raise ContractError('invalid_limit', 'limit')
        phrase = '"' + text.strip().replace('"', '""') + '"'
        with self._store.read() as r:
            rows = r._c.execute(
                'SELECT kind, ref_id, revision FROM research_fts WHERE research_fts MATCH ? AND project_id=? '
                'AND kind IN (%s) ORDER BY rank' % ','.join('?' * len(kinds)),
                (phrase, project_id) + kinds).fetchall()
            heads = {rid: rev for rid, rev in r._c.execute(
                'SELECT record_id, max(revision) FROM knowledge_version WHERE project_id=? GROUP BY record_id',
                (project_id,))}
        out, seen = [], set()
        for kind, ref_id, rev in rows:
            if kind == 'knowledge' and heads.get(ref_id) != rev:
                continue                                                   # an older revision's text
            if (kind, ref_id) in seen:
                continue
            seen.add((kind, ref_id))
            out.append((kind, ref_id, rev))
            if len(out) == limit:
                break
        return tuple(out)

    # --- helpers ------------------------------------------------------------------------------------------------------
    @staticmethod
    def _project(tx, project_id):
        if not tx.project_exists(check_id(project_id, 'project_id')):
            raise ContractError('unknown_project', 'project_id')

    @staticmethod
    def _insert(tx, sql, args, duplicate_reason):
        try:
            tx._c.execute(sql, args)
        except sqlite3.IntegrityError as exc:
            if 'UNIQUE' in str(exc) or 'PRIMARY KEY' in str(exc):
                raise ContractError(duplicate_reason, 'id') from None
            raise ContractError('integrity:' + str(exc).split(':')[0].strip().replace(' ', '_')[:60], 'row') from None

    @staticmethod
    def _index(tx, text, project_id, kind, ref_id, revision):
        tx._c.execute('INSERT INTO research_fts(body, project_id, kind, ref_id, revision) VALUES (?,?,?,?,?)',
                      (text, project_id, kind, ref_id, revision))
