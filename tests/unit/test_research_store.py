"""WP-P04-02 provenance store (SQLite schema v3, FTS5): write-once provenance, verified citations at storage,
append-only knowledge versions, project isolation in every read and search (cross-project leak 0), tamper
detection on read, and the v2 → v3 migration. Temporary databases only; synthetic data."""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

WINDOWS = os.name == 'nt'
if WINDOWS:
    from mtac.domain.common import Actor, ActorKind                                         # noqa: E402
    from mtac.domain.research import (Finding, FindingKind, KnowledgeRecord, KnowledgeState as K,   # noqa: E402
                                      Origin, ResearchBudget, ResearchQuestion, SourceClass as C, SourceRules,
                                      Span, register_source, span_of, transition, trusted_now)
    from mtac.infrastructure import sqlite_store as ss                                      # noqa: E402
    from mtac.infrastructure.research_store import SQLiteResearchStore                      # noqa: E402
    from mtac.ports.messages import ContractError                                           # noqa: E402
    from mtac.ports.research import ResearchStorePort                                       # noqa: E402

NOW = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
DOC = 'SQLite FTS5 provides full-text search. คู่มือ: ใช้ WAL กับ synchronous FULL\n'.encode('utf-8')
OTHER_DOC = b'Project beta secret design: use PostgreSQL logical replication\n'
SEEN = {'sqlite': '3.49.1'}


def reason(test, fn, *a, **kw):
    with test.assertRaises(ContractError) as cm:
        fn(*a, **kw)
    return cm.exception.reason


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class StoreBase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix='mtac research ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.db = ss.SQLiteStore(self.dir / 'state.sqlite3')
        self.addCleanup(self.db.close)
        for p in ('alpha', 'beta'):
            self.db.register_project(p)
        self.rs = SQLiteResearchStore(self.db)
        self.rules = SourceRules((('sqlite.org', C.A),))
        for p in ('alpha', 'beta'):
            self.rs.add_question(ResearchQuestion(p, 'q-1', 'search engine not chosen', 'Does FTS5 fit?',
                                                  ResearchBudget(3, 600, 10), NOW))

    def source(self, project='alpha', sid='src-1', content=DOC, url='https://www.sqlite.org/fts5.html'):
        s = register_source(project_id=project, source_id=sid, question_id='q-1', origin=Origin.FETCHED,
                            locator=url, retrieved_at=NOW, content=content, rules=self.rules, now=NOW)
        self.rs.add_source(s, content)
        return s

    def fact(self, project='alpha', fid='f-1', sid='src-1', content=DOC, start=0, end=20):
        f = Finding(project, fid, 'q-1', 'FTS5 provides full-text search', FindingKind.FACT,
                    (span_of(sid, content, start, end),))
        return f, self.rs.add_finding(f)

    def record(self, project='alpha', rid='k-1', **kw):
        base = dict(project_id=project, id=rid, statement='Use SQLite FTS5 for knowledge search',
                    finding_ids=('f-1',), valid_until=NOW + timedelta(days=90), applies_to=(('sqlite', '3.49.1'),))
        base.update(kw)
        return KnowledgeRecord(**base)


class ProvenanceTests(StoreBase):                                                 # RSH-01, INT-05
    def test_round_trip_and_port(self):
        self.assertIsInstance(self.rs, ResearchStorePort)
        s = self.source()
        self.assertEqual(self.rs.source('alpha', 'src-1'), s)
        self.assertEqual(self.rs.content('alpha', 'src-1'), DOC)
        f, support = self.fact()
        self.assertEqual(support, C.A)
        self.assertEqual(self.rs.finding('alpha', 'f-1'), f)
        self.assertEqual(self.rs.finding_support('alpha', 'f-1'), C.A)
        q = self.rs.question('alpha', 'q-1')
        self.assertEqual((q.question, q.budget.max_sources, q.created_at), ('Does FTS5 fit?', 10, NOW))
        self.assertIsNone(self.rs.source('alpha', 'src-9'))

    def test_source_needs_its_exact_content_a_known_question_and_project(self):
        s = register_source(project_id='alpha', source_id='src-1', question_id='q-1', origin=Origin.FETCHED,
                            locator='https://www.sqlite.org/x', retrieved_at=NOW, content=DOC, rules=self.rules,
                            now=NOW)
        self.assertEqual(reason(self, self.rs.add_source, s, DOC[:-1]), 'content_mismatch')
        self.assertEqual(reason(self, self.rs.add_source, replace(s, question_id='q-9'), DOC), 'unknown_question')
        self.assertEqual(reason(self, self.rs.add_source, replace(s, project_id='gamma'), DOC), 'unknown_project')
        self.rs.add_source(s, DOC)
        self.assertEqual(reason(self, self.rs.add_source, s, DOC), 'duplicate_source')       # write-once

    def test_ai_content_cannot_be_stored_above_f(self):
        s = register_source(project_id='alpha', source_id='ai-1', question_id='q-1', origin=Origin.AI_PROPOSED,
                            locator='ai:s1', retrieved_at=NOW, content=b'FTS5 is fastest', rules=self.rules, now=NOW)
        self.assertTrue(reason(self, self.rs.add_source, replace(s, source_class=C.A), b'FTS5 is fastest')
                        .startswith('integrity:'))                                # database CHECK as second layer

    def test_findings_are_checked_against_stored_content(self):
        self.source()
        forged = Finding('alpha', 'f-1', 'q-1', 'FTS5 is a vector store', FindingKind.FACT,
                         (Span('src-1', 0, 20, 'a' * 64),))
        self.assertEqual(reason(self, self.rs.add_finding, forged), 'span_not_in_source')
        ghost = Finding('alpha', 'f-1', 'q-1', 'x', FindingKind.FACT, (span_of('src-9', DOC, 0, 5),))
        self.assertEqual(reason(self, self.rs.add_finding, ghost), 'dangling_citation')
        self.assertEqual(reason(self, self.rs.add_finding, replace(forged, question_id='q-9')), 'unknown_question')
        inf = Finding('alpha', 'f-2', 'q-1', 'fits MTAC', FindingKind.INFERENCE, based_on=('f-1',))
        self.assertEqual(reason(self, self.rs.add_finding, inf), 'unknown_finding')
        self.fact()
        self.assertIsNone(self.rs.add_finding(inf))
        self.assertEqual(reason(self, self.rs.add_finding, inf), 'duplicate_finding')

    def test_provenance_rows_are_write_once_in_the_database(self):
        self.source()
        self.fact()
        raw = sqlite3.connect(str(self.db.path))
        self.addCleanup(raw.close)
        for sql in ("UPDATE research_source SET source_class='A'", 'DELETE FROM research_source',
                    "UPDATE research_blob SET data=randomblob(length)", 'DELETE FROM research_blob',
                    "UPDATE research_finding SET claim='x'", 'DELETE FROM research_finding',
                    "UPDATE research_question SET question='x'", 'DELETE FROM research_question'):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                raw.execute(sql)


class TamperTests(StoreBase):
    def test_a_blob_changed_outside_mtac_is_refused_on_read(self):
        self.source()
        raw = sqlite3.connect(str(self.db.path))
        self.addCleanup(raw.close)
        raw.execute('DROP TRIGGER research_blob_write_once_u')                 # an attacker with file access
        raw.execute("UPDATE research_blob SET data=? WHERE project_id='alpha'", (DOC.upper(),))
        raw.commit()
        self.assertEqual(reason(self, self.rs.content, 'alpha', 'src-1'), 'content_mismatch')
        f = Finding('alpha', 'f-1', 'q-1', 'x', FindingKind.FACT, (span_of('src-1', DOC.upper(), 0, 20),))
        self.assertEqual(reason(self, self.rs.add_finding, f), 'content_mismatch')

    def test_a_knowledge_row_changed_outside_mtac_is_refused_on_read(self):
        self.source()
        self.fact()
        self.rs.put_knowledge(self.record(), actor_id='core.research', recorded_at=NOW)
        raw = sqlite3.connect(str(self.db.path))
        self.addCleanup(raw.close)
        raw.execute('DROP TRIGGER knowledge_version_append_only_u')
        raw.execute("UPDATE knowledge_version SET statement='Use a vector store'")
        raw.commit()
        self.assertEqual(reason(self, self.rs.knowledge, 'alpha', 'k-1'), 'knowledge_hash_mismatch')


class KnowledgeHistoryTests(StoreBase):                                           # append-only versions
    def setUp(self):
        super().setUp()
        self.source()
        self.fact()

    def put(self, r):
        self.rs.put_knowledge(r, actor_id='core.research', recorded_at=NOW)

    def test_every_transition_is_a_new_row_and_the_latest_is_current(self):
        r = self.record()
        self.put(r)
        for to, actor, kw in ((K.REVIEWED, Actor(ActorKind.AGENT, 'rev'), {'ref': 'review:1'}),
                              (K.VERIFIED, Actor(ActorKind.SYSTEM, 'core'), {'evidence_ref': 'verification:v1'}),
                              (K.APPROVED, Actor(ActorKind.OWNER, 'owner'), {'ref': 'MAC-APP-100'})):
            r, _ = transition(r, to, actor=actor, expected_revision=r.revision, now=NOW, observed_versions=SEEN,
                              **kw)
            self.put(r)
        cur = self.rs.knowledge('alpha', 'k-1')
        self.assertEqual(cur, r)
        self.assertTrue(trusted_now(cur, NOW, SEEN))                          # approval survives the round trip
        hist = self.rs.knowledge_history('alpha', 'k-1')
        self.assertEqual([h.state for h in hist], [K.DISCOVERED, K.REVIEWED, K.VERIFIED, K.APPROVED])
        self.assertEqual(self.rs.knowledge_scope('alpha', 'k-1'), 'RESEARCH')

    def test_revision_must_be_next_and_history_consistent(self):
        r = self.record()
        self.assertEqual(reason(self, self.rs.put_knowledge, replace(r, revision=1), actor_id='a', recorded_at=NOW),
                         'stale_revision')
        self.put(r)
        self.assertEqual(reason(self, self.put, r), 'stale_revision')                   # same revision again
        self.assertEqual(reason(self, self.rs.put_knowledge, replace(r, revision=2), actor_id='a', recorded_at=NOW),
                         'stale_revision')
        self.assertEqual(reason(self, self.rs.put_knowledge, replace(r, revision=1), actor_id='a', recorded_at=NOW,
                                scope='LESSONS'), 'history_mismatch')
        v2 = replace(r, revision=1, version=2)
        self.put(v2)
        self.assertEqual(reason(self, self.put, replace(r, revision=2, version=1)), 'history_mismatch')
        self.assertEqual(reason(self, self.rs.put_knowledge, replace(r, id='k-2'), actor_id='a', recorded_at=NOW,
                                scope='SHARED'), 'invalid_scope')

    def test_knowledge_needs_stored_findings_of_its_project(self):
        self.assertEqual(reason(self, self.put, self.record(finding_ids=('f-9',))), 'unknown_finding')
        self.assertEqual(reason(self, self.put, self.record(project='beta')), 'unknown_finding')   # f-1 is alpha's

    def test_database_refuses_approved_without_approval_or_trusted_without_evidence(self):
        self.assertTrue(reason(self, self.put, replace(self.record(), state=K.APPROVED)).startswith('integrity:'))
        approved_no_approval = replace(self.record(), state=K.APPROVED, evidence_ref='verification:v1')
        self.assertTrue(reason(self, self.put, approved_no_approval).startswith('integrity:'))
        self.assertTrue(reason(self, self.put, replace(self.record(), state=K.VERIFIED)).startswith('integrity:'))
        raw = sqlite3.connect(str(self.db.path))
        self.addCleanup(raw.close)
        self.put(self.record())
        for sql in ("UPDATE knowledge_version SET actor_id='someone-else'", 'DELETE FROM knowledge_version'):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                raw.execute(sql)


class IsolationAndSearchTests(StoreBase):                                         # MEM-01 / ADV-09 at this layer
    def setUp(self):
        super().setUp()
        self.source('alpha')
        self.fact('alpha')
        self.rs.put_knowledge(self.record(), actor_id='core', recorded_at=NOW)
        self.source('beta', 'src-1', OTHER_DOC, 'https://www.sqlite.org/beta')

    def test_reads_never_cross_projects(self):
        self.assertEqual(self.rs.content('beta', 'src-1'), OTHER_DOC)
        self.assertEqual(self.rs.content('alpha', 'src-1'), DOC)
        self.assertIsNone(self.rs.finding('beta', 'f-1'))
        self.assertIsNone(self.rs.knowledge('beta', 'k-1'))
        self.assertEqual(self.rs.knowledge_history('beta', 'k-1'), ())
        f = Finding('beta', 'f-x', 'q-1', 'x', FindingKind.FACT, (span_of('src-2', DOC, 0, 20),))
        self.assertEqual(reason(self, self.rs.add_finding, f), 'dangling_citation')    # alpha has no src-2 either

    def test_a_finding_cannot_cite_another_projects_source(self):
        f = Finding('beta', 'f-1', 'q-1', 'FTS5 provides full-text search', FindingKind.FACT,
                    (span_of('src-1', DOC, 0, 20),))                       # alpha's bytes, beta's source id
        self.assertEqual(reason(self, self.rs.add_finding, f), 'span_not_in_source')

    def test_search_is_project_scoped_and_finds_thai(self):
        self.assertEqual(set(self.rs.search('alpha', 'full-text')), {('source', 'src-1', 0), ('finding', 'f-1', 0)})
        self.assertEqual(self.rs.search('alpha', 'synchronous', kinds=('source',)), (('source', 'src-1', 0),))
        self.assertEqual(self.rs.search('alpha', 'คู่มือ'), (('source', 'src-1', 0),))
        # trigram: substrings inside words, which Thai (no spaces) needs
        self.assertEqual(self.rs.search('alpha', 'ynchronou'), (('source', 'src-1', 0),))
        self.assertEqual(self.rs.search('alpha', 'ู่มื'), (('source', 'src-1', 0),))
        self.assertEqual(self.rs.search('alpha', 'knowledge search'), (('knowledge', 'k-1', 0),))
        self.assertEqual(self.rs.search('beta', 'full-text'), ())                         # leak 0
        self.assertEqual(self.rs.search('alpha', 'PostgreSQL'), ())
        self.assertEqual(self.rs.search('beta', 'postgresql'), (('source', 'src-1', 0),))

    def test_search_input_is_inert_and_bounded(self):
        for q in ('full" OR "secret', 'NEAR(full text)', 'project_id:beta', '* OR beta', 'x" OR project_id:"beta'):
            for hit in self.rs.search('alpha', q):
                self.assertNotEqual(hit[1], 'beta')
            self.assertEqual(self.rs.search('alpha', q), ())
        for bad in ('ab', '  a ', 'x' * 201):
            self.assertEqual(reason(self, self.rs.search, 'alpha', bad), 'invalid_query', bad)
        self.assertEqual(reason(self, self.rs.search, 'alpha', 'full', kinds=('memory',)), 'invalid_kinds')
        self.assertEqual(reason(self, self.rs.search, 'alpha', 'full', limit=0), 'invalid_limit')
        self.assertEqual(reason(self, self.rs.search, 'alpha', 'full', limit=101), 'invalid_limit')
        self.assertEqual(reason(self, self.rs.search, '../beta', 'full'), 'invalid_id')
        self.assertEqual(len(self.rs.search('alpha', 'full', limit=1)), 1)

    def test_search_returns_only_the_current_knowledge_revision(self):
        r = self.record()
        r2 = replace(r, statement='Prefer trigram FTS5 tables', revision=1, version=2)
        self.rs.put_knowledge(r2, actor_id='core', recorded_at=NOW)
        self.assertEqual(self.rs.search('alpha', 'knowledge search', kinds=('knowledge',)), ())
        self.assertEqual(self.rs.search('alpha', 'trigram', kinds=('knowledge',)), (('knowledge', 'k-1', 1),))


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class MigrationTests(unittest.TestCase):
    def test_a_v2_database_migrates_to_current_keeping_its_data(self):
        """v2 upgrades through v3 (WP-02) and every later step (v4: WP-03)."""
        d = Path(tempfile.mkdtemp(prefix='mtac migrate '))
        self.addCleanup(shutil.rmtree, d, True)
        path = d / 'state.sqlite3'
        raw = sqlite3.connect(str(path), isolation_level=None)
        for v in (1, 2):
            for stmt in (s for s in ss.MIGRATIONS[v].split(';\n') if s.strip()):
                raw.execute(stmt)
        raw.execute("INSERT INTO store_meta VALUES ('epoch','epoch-test')")
        raw.execute("INSERT INTO project(id,state) VALUES ('alpha','DISCOVERY')")
        raw.execute('PRAGMA user_version=2')
        raw.close()
        db = ss.SQLiteStore(path)
        self.addCleanup(db.close)
        self.assertEqual(db._conn.execute('PRAGMA user_version').fetchone()[0], ss.SCHEMA_VERSION)
        self.assertEqual(db.project_ids(), ('alpha',))
        self.assertEqual(db.integrity_check(), ('ok', []))
        SQLiteResearchStore(db).add_question(ResearchQuestion('alpha', 'q-1', 'gap text', 'question?',
                                                              ResearchBudget(1, 60, 1), NOW))


if __name__ == '__main__':
    unittest.main()
