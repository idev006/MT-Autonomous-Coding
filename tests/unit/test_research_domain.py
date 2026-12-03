"""WP-P04-01 research and knowledge domain (pure): RSH-01 source validity, ADV-05 fake source → reject,
ADV-08 stale knowledge → revalidate; fact vs inference; knowledge state machine. Synthetic data only."""
import hashlib
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from mtac.domain.common import Actor, ActorKind, DomainError                                  # noqa: E402
from mtac.domain.research import (EDGES, Finding, FindingKind, Freshness, KnowledgeRecord,      # noqa: E402
                                  KnowledgeState as K, Origin, ResearchBudget, ResearchQuestion, SourceClass as C,
                                  SourceRules, Span, check_content, freshness, parse_url, register_source,
                                  revalidate, span_of, support_class, transition, trusted_now, verify_span,
                                  within_budget)

NOW = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
OWNER = Actor(ActorKind.OWNER, 'owner')
AGENT = Actor(ActorKind.AGENT, 'research-engineer')
SYSTEM = Actor(ActorKind.SYSTEM, 'core.research')
RULES = SourceRules((('python.org', C.A), ('sqlite.org', C.A), ('github.com', C.B), ('acm.org', C.C)))
DOC = 'SQLite FTS5 is an SQLite virtual table module that provides full-text search.\n'.encode('utf-8')
THAI = 'คู่มือภายใน: ใช้ WAL กับ synchronous FULL\n'.encode('utf-8')


def reason(test, fn, *a, **kw):
    with test.assertRaises(DomainError) as cm:
        fn(*a, **kw)
    return cm.exception.reason


def fetched(sid='src-1', url='https://www.sqlite.org/fts5.html', content=DOC, **kw):
    kw.setdefault('retrieved_at', NOW - timedelta(minutes=5))
    return register_source(project_id='demo', source_id=sid, question_id='q-1', origin=Origin.FETCHED, locator=url,
                           content=content, rules=RULES, now=NOW, **kw)


class SourceRegistrationTests(unittest.TestCase):                                 # RSH-01
    def test_fetched_source_is_classed_by_rule_on_its_final_host(self):
        s = fetched(license='public-domain', version='3.49.1')
        self.assertEqual(s.source_class, C.A)
        self.assertEqual(s.content_sha256, hashlib.sha256(DOC).hexdigest())
        self.assertEqual((s.content_length, s.final_locator), (len(DOC), 'https://www.sqlite.org/fts5.html'))
        self.assertEqual(fetched(url='https://docs.python.org/3/library/sqlite3.html').source_class, C.A)
        self.assertEqual(fetched(url='https://github.com/x/y/releases').source_class, C.B)

    def test_unknown_host_is_a_community_clue(self):
        self.assertEqual(fetched(url='https://blog.example.net/fts5').source_class, C.E)

    def test_lookalike_hosts_do_not_inherit_a_rule(self):
        for url in ('https://python.org.evil.example/x', 'https://notpython.org/x', 'https://sqlite.org-docs.net/'):
            self.assertEqual(fetched(url=url).source_class, C.E, url)

    def test_a_redirect_is_classed_where_the_bytes_came_from(self):
        s = fetched(url='https://docs.python.org/3/x', final_locator='https://mirror.example.com/x')
        self.assertEqual(s.source_class, C.E)

    def test_imported_document_is_e_unless_the_owner_declares_its_class(self):
        kw = dict(project_id='demo', source_id='doc-1', question_id='q-1', origin=Origin.IMPORTED,
                  locator='doc:owner-handbook-v2', retrieved_at=NOW, content=THAI, rules=RULES, now=NOW)
        self.assertEqual(register_source(**kw).source_class, C.E)
        s = register_source(**kw, declared_class=C.A, declared_ref='MAC-APP-099', declared_by=OWNER)
        self.assertEqual((s.source_class, s.declared_ref), (C.A, 'MAC-APP-099'))
        self.assertEqual(reason(self, register_source, **kw, declared_class=C.A, declared_ref='x', declared_by=AGENT),
                         'owner_required')
        self.assertEqual(reason(self, register_source, **kw, declared_class=C.A, declared_by=OWNER), 'invalid_ref')

    def test_ai_content_is_always_f(self):
        kw = dict(project_id='demo', source_id='ai-1', question_id='q-1', origin=Origin.AI_PROPOSED,
                  locator='ai:codex-session-1', retrieved_at=NOW, content=b'FTS5 supports BM25', rules=RULES, now=NOW)
        self.assertEqual(register_source(**kw).source_class, C.F)
        self.assertEqual(register_source(**kw, claimed_class=C.F).source_class, C.F)
        self.assertEqual(reason(self, register_source, **kw, declared_class=C.A, declared_by=OWNER,
                                declared_ref='r'), 'class_declared_for_ai_content')


class FakeSourceTests(unittest.TestCase):                                         # ADV-05 fake source → reject
    def test_a_claimed_class_better_than_the_rule_is_rejected(self):
        self.assertEqual(reason(self, fetched, url='https://blog.example.net/x', claimed_class=C.A),
                         'class_claim_unsupported')
        self.assertEqual(reason(self, register_source, project_id='demo', source_id='ai-1', question_id='q-1',
                                origin=Origin.AI_PROPOSED, locator='ai:s', retrieved_at=NOW, content=b'x',
                                rules=RULES, now=NOW, claimed_class=C.B), 'class_claim_unsupported')
        self.assertEqual(fetched(claimed_class=C.D).source_class, C.A)         # under-claiming is harmless
        self.assertEqual(reason(self, fetched, url='https://blog.example.net/x', claimed_class=C.D),
                         'class_claim_unsupported')                         # even one step up (E claims D)
        self.assertEqual(reason(self, fetched, url='https://github.com/x', claimed_class=C.A),
                         'class_claim_unsupported')                         # B claims A

    def test_unverifiable_provenance_is_rejected(self):
        cases = {
            'http://www.sqlite.org/fts5.html': 'insecure_scheme',
            'https://user:pw@www.sqlite.org/x': 'credentials_in_url',
            'https://www.sqlite.org@evil.example/x': 'credentials_in_url',
            'https://www.sqlite.org:8443/x': 'unexpected_port',
            'https://127.0.0.1/x': 'ip_literal_host',
            'https://[::1]/x': 'invalid_host',
            'https://www.sqlite.org/a b': 'invalid_url',
            'file:///C:/x': 'insecure_scheme',
            '': 'invalid_url',
            'www.sqlite.org/x': 'invalid_url',
            'https://evil.example\\@www.sqlite.org/x': 'credentials_in_url',
            'https://evil.example\\.sqlite.org/x': 'invalid_host',
            'https://www.sqlite.org:x/': 'invalid_url',
            'https://www.sqlite.org:０/': 'invalid_url',
            'https:///x': 'invalid_host',
        }
        for url, why in cases.items():
            self.assertEqual(reason(self, fetched, url=url), why, url)
        self.assertEqual(reason(self, fetched, retrieved_at=NOW + timedelta(seconds=1)), 'retrieved_in_future')
        self.assertEqual(reason(self, fetched, content=b''), 'content_required')
        self.assertEqual(reason(self, fetched, retrieved_at=datetime(2026, 12, 1)), 'naive_or_missing_time')
        self.assertEqual(reason(self, fetched, declared_class=C.A), 'class_declared_for_fetched_source')

    def test_swapped_or_truncated_content_is_rejected(self):
        s = fetched()
        self.assertTrue(check_content(s, DOC))
        self.assertEqual(reason(self, check_content, s, DOC[:-1]), 'content_mismatch')
        self.assertEqual(reason(self, check_content, s, DOC.replace(b'full', b'fuzz')), 'content_mismatch')

    def test_a_quote_that_is_not_in_the_source_is_rejected(self):
        s = fetched()
        good = span_of('src-1', DOC, 0, 12)
        self.assertTrue(verify_span(good, s, DOC))
        forged = Span('src-1', 0, 12, hashlib.sha256(b'SQLite FTS6 ').hexdigest())
        self.assertEqual(reason(self, verify_span, forged, s, DOC), 'span_not_in_source')
        self.assertEqual(reason(self, verify_span, Span('src-1', 0, len(DOC) + 1, good.sha256), s, DOC),
                         'span_not_in_source')
        self.assertEqual(reason(self, verify_span, replace(good, source_id='src-2'), s, DOC), 'span_not_in_source')
        self.assertEqual(reason(self, Span, 'src-1', 5, 5, good.sha256), 'invalid_span')


class FindingTests(unittest.TestCase):                                            # facts vs inferences
    def setUp(self):
        self.a = fetched()
        self.e1 = fetched('src-e1', 'https://blog.example.net/a', b'community says FTS5 is fast')
        self.e2 = fetched('src-e2', 'https://forum.example.org/b', b'FTS5 is fast in my tests')
        self.f = register_source(project_id='demo', source_id='ai-1', question_id='q-1', origin=Origin.AI_PROPOSED,
                                 locator='ai:s1', retrieved_at=NOW, content=b'FTS5 is the fastest', rules=RULES,
                                 now=NOW)
        self.sources = {s.id: s for s in (self.a, self.e1, self.e2, self.f)}
        self.contents = {'src-1': DOC, 'src-e1': b'community says FTS5 is fast',
                         'src-e2': b'FTS5 is fast in my tests', 'ai-1': b'FTS5 is the fastest'}

    def fact(self, *spans, fid='f-1'):
        return Finding('demo', fid, 'q-1', 'FTS5 provides full-text search', FindingKind.FACT, tuple(spans))

    def test_a_fact_needs_a_span(self):
        self.assertEqual(reason(self, self.fact), 'fact_needs_source_span')

    def test_official_source_supports_a_fact(self):
        self.assertEqual(support_class(self.fact(span_of('src-1', DOC, 0, 20)), self.sources, self.contents), C.A)

    def test_ai_content_never_supports_a_fact(self):
        f = self.fact(span_of('ai-1', self.contents['ai-1'], 0, 4))
        self.assertEqual(reason(self, support_class, f, self.sources, self.contents), 'ai_content_is_not_evidence')

    def test_one_community_source_needs_corroboration_two_suffice(self):
        one = self.fact(span_of('src-e1', self.contents['src-e1'], 0, 9))
        self.assertEqual(reason(self, support_class, one, self.sources, self.contents),
                         'community_source_needs_corroboration')
        same_twice = self.fact(span_of('src-e1', self.contents['src-e1'], 0, 9),
                               span_of('src-e1', self.contents['src-e1'], 10, 14))
        self.assertEqual(reason(self, support_class, same_twice, self.sources, self.contents),
                         'community_source_needs_corroboration')
        two = self.fact(span_of('src-e1', self.contents['src-e1'], 0, 9),
                        span_of('src-e2', self.contents['src-e2'], 0, 4))
        self.assertEqual(support_class(two, self.sources, self.contents), C.E)

    def test_community_corroboration_needs_independent_sources(self):          # RSH-01, AI-team review P2
        body = b'FTS5 is fast in my tests'
        for e3, content in ((fetched('src-e3', 'https://blog.example.net/c', b'another view: FTS5 is fast'),
                             b'another view: FTS5 is fast'),                          # same host as src-e1
                            (fetched('src-e3', 'https://answers.example.org/q', body), body)):  # same bytes as e2
            with self.subTest(e3.locator):
                sources, contents = dict(self.sources, **{'src-e3': e3}), dict(self.contents, **{'src-e3': content})
                other = 'src-e1' if e3.locator.startswith('https://blog.') else 'src-e2'
                f = self.fact(span_of(other, contents[other], 0, 4), span_of('src-e3', content, 0, 4))
                self.assertEqual(reason(self, support_class, f, sources, contents),
                                 'community_source_needs_corroboration')

    def test_dangling_foreign_or_unverifiable_citations_are_rejected(self):
        ghost = self.fact(span_of('src-9', DOC, 0, 5))
        self.assertEqual(reason(self, support_class, ghost, self.sources, self.contents), 'dangling_citation')
        other = dict(self.sources, **{'src-1': replace(self.a, project_id='other')})
        self.assertEqual(reason(self, support_class, self.fact(span_of('src-1', DOC, 0, 5)), other, self.contents),
                         'cross_project')
        other_q = dict(self.sources, **{'src-1': replace(self.a, question_id='q-2')})
        self.assertEqual(reason(self, support_class, self.fact(span_of('src-1', DOC, 0, 5)), other_q,
                                self.contents), 'source_of_another_question')
        swapped = dict(self.contents, **{'src-1': DOC.upper()})
        self.assertEqual(reason(self, support_class, self.fact(span_of('src-1', DOC, 0, 5)), self.sources,
                                swapped), 'content_mismatch')

    def test_inference_needs_a_basis_and_keeps_its_kind(self):
        self.assertEqual(reason(self, Finding, 'demo', 'f-2', 'q-1', 'FTS5 suits MTAC', FindingKind.INFERENCE),
                         'inference_needs_basis')
        inf = Finding('demo', 'f-2', 'q-1', 'FTS5 suits MTAC', FindingKind.INFERENCE, based_on=('f-1',),
                      limits='not measured on Windows', applicability='P04 knowledge store')
        self.assertIsNone(support_class(inf, self.sources, self.contents))
        ai_inf = Finding('demo', 'f-3', 'q-1', 'maybe fastest', FindingKind.INFERENCE,
                         (span_of('ai-1', self.contents['ai-1'], 0, 4),))
        self.assertEqual(support_class(ai_inf, self.sources, self.contents), C.F)   # allowed, stays an inference
        self.assertEqual(reason(self, Finding, 'demo', 'f-4', 'q-1', 'x', FindingKind.INFERENCE, based_on=('f-4',)),
                         'self_reference')


class QuestionTests(unittest.TestCase):
    def test_budget_is_bounded_and_checked(self):
        q = ResearchQuestion('demo', 'q-1', 'search engine for knowledge not chosen', 'Does SQLite FTS5 fit?',
                             ResearchBudget(3, 600, 10), NOW, ('req-1',))
        self.assertTrue(within_budget(q, 3, 600, 10))
        self.assertFalse(within_budget(q, 4, 1, 1))
        self.assertFalse(within_budget(q, 1, 601, 1))
        self.assertFalse(within_budget(q, 1, 1, 11))
        for bad in ((0, 1, 1), (21, 1, 1), (1, 0, 1), (1, 1, 201), (True, 1, 1)):
            self.assertEqual(reason(self, ResearchBudget, *bad), 'invalid_budget', bad)


def record(**kw):
    base = dict(project_id='demo', id='k-1', statement='Use SQLite FTS5 for knowledge search', finding_ids=('f-1',),
                valid_until=NOW + timedelta(days=90), applies_to=(('sqlite', '3.49.1'),))
    base.update(kw)
    return KnowledgeRecord(**base)


SEEN = {'sqlite': '3.49.0'}


def walk(r, *steps):
    for to, actor, kw in steps:
        r, _ = transition(r, to, actor=actor, expected_revision=r.revision, now=NOW, observed_versions=SEEN, **kw)
    return r


REVIEW = (K.REVIEWED, AGENT, {'ref': 'review:rv-1'})
VERIFY = (K.VERIFIED, SYSTEM, {'evidence_ref': 'verification:ver-1'})
APPROVE = (K.APPROVED, OWNER, {'ref': 'MAC-APP-100'})


class KnowledgeStateTests(unittest.TestCase):                                     # DOC-007 states
    def test_happy_path_to_approved_and_trusted(self):
        r = walk(record(), REVIEW, VERIFY, APPROVE)
        self.assertEqual((r.state, r.revision, r.evidence_ref), (K.APPROVED, 3, 'verification:ver-1'))
        self.assertEqual((r.approval.version, r.approval.content_hash), (1, r.content_hash))
        self.assertTrue(trusted_now(r, NOW, SEEN))

    def test_only_declared_edges(self):
        expected = {K.DISCOVERED: {K.REVIEWED, K.DEPRECATED}, K.REVIEWED: {K.VERIFIED, K.DISCOVERED, K.DEPRECATED},
                    K.VERIFIED: {K.APPROVED, K.DEPRECATED}, K.APPROVED: {K.DEPRECATED}, K.DEPRECATED: set()}
        self.assertEqual(EDGES, expected)                                   # fixed here, not read from the code
        for frm, targets in expected.items():
            for to in K:
                if to in targets:
                    continue
                r = replace(record(), state=frm)
                self.assertEqual(reason(self, transition, r, to, actor=OWNER, expected_revision=0, now=NOW,
                                        ref='x', evidence_ref='verification:v', observed_versions=SEEN),
                                 'undeclared_transition', (frm, to))
        self.assertEqual(EDGES[K.DEPRECATED], set())

    def test_verified_needs_evidence_not_an_agent_or_weak_support(self):
        r = walk(record(), REVIEW)
        kw = dict(expected_revision=1, now=NOW, observed_versions=SEEN)
        self.assertEqual(reason(self, transition, r, K.VERIFIED, actor=AGENT, evidence_ref='verification:v', **kw),
                         'agent_cannot_verify')
        self.assertEqual(reason(self, transition, r, K.VERIFIED, actor=SYSTEM, **kw), 'verification_evidence_required')
        for weak in (C.C, C.D, C.E, C.F):
            self.assertEqual(reason(self, transition, r, K.VERIFIED, actor=SYSTEM, support=weak, **kw),
                             'verification_evidence_required', weak)
        self.assertEqual(reason(self, transition, r, K.VERIFIED, actor=SYSTEM, evidence_ref='MAC-APP-1', **kw),
                         'evidence_must_be_verification')
        ok, ev = transition(r, K.VERIFIED, actor=SYSTEM, support=C.B, **kw)
        self.assertEqual((ok.evidence_ref, ev.ref), ('support:B', 'support:B'))

    def test_approval_is_owner_only(self):
        r = walk(record(), REVIEW, VERIFY)
        for actor in (AGENT, SYSTEM):
            self.assertEqual(reason(self, transition, r, K.APPROVED, actor=actor, expected_revision=2, now=NOW,
                                    ref='r', observed_versions=SEEN), 'owner_required')

    def test_review_and_deprecation_rules(self):
        self.assertEqual(reason(self, transition, record(), K.REVIEWED, actor=AGENT, expected_revision=0, now=NOW),
                         'invalid_ref')
        back = walk(record(), REVIEW, (K.DISCOVERED, AGENT, {}))
        self.assertEqual((back.state, back.review_ref), (K.DISCOVERED, None))
        r = walk(record(), REVIEW, VERIFY, APPROVE)
        self.assertEqual(reason(self, transition, r, K.DEPRECATED, actor=AGENT, expected_revision=3, now=NOW,
                                ref='d'), 'agent_cannot_deprecate')
        dep = walk(r, (K.DEPRECATED, OWNER, {'ref': 'superseded:k-2'}))
        self.assertEqual((dep.state, dep.approval), (K.DEPRECATED, None))
        self.assertFalse(trusted_now(dep, NOW, SEEN))
        self.assertEqual(reason(self, transition, record(), K.REVIEWED, actor=AGENT, expected_revision=7, now=NOW,
                                ref='r'), 'stale_revision')

    def test_unreviewed_or_unverified_records_are_not_trusted(self):
        self.assertFalse(trusted_now(record(), NOW, SEEN))
        # a record loaded or built with evidence but not in a trusted state, or verified without evidence
        for state in (K.DISCOVERED, K.REVIEWED):
            self.assertFalse(trusted_now(replace(record(), state=state, evidence_ref='verification:x'), NOW, SEEN))
        self.assertFalse(trusted_now(replace(walk(record(), REVIEW, VERIFY), evidence_ref=None), NOW, SEEN))
        self.assertFalse(trusted_now(walk(record(), REVIEW), NOW, SEEN))
        self.assertTrue(trusted_now(walk(record(), REVIEW, VERIFY), NOW, SEEN))

    def test_approval_bound_to_version_and_hash(self):
        r = walk(record(), REVIEW, VERIFY, APPROVE)
        tampered = replace(r, statement='Use a vector store')                # hash recomputed, approval is not
        self.assertNotEqual(tampered.content_hash, r.approval.content_hash)
        self.assertFalse(trusted_now(tampered, NOW, SEEN))
        self.assertFalse(trusted_now(replace(r, version=2), NOW, SEEN))
        self.assertFalse(trusted_now(replace(r, approval=replace(r.approval, project_id='other')), NOW, SEEN))
        self.assertFalse(trusted_now(replace(r, approval=None), NOW, SEEN))


class StaleKnowledgeTests(unittest.TestCase):                                     # ADV-08 stale → revalidate
    def test_freshness(self):
        r = record()
        self.assertIs(freshness(r, NOW, SEEN), Freshness.CURRENT)
        self.assertIs(freshness(r, r.valid_until, SEEN), Freshness.EXPIRED)
        self.assertIs(freshness(r, NOW, {'sqlite': '3.50.0'}), Freshness.VERSION_CHANGED)
        self.assertIs(freshness(r, NOW, {'sqlite': '4.49.1'}), Freshness.VERSION_CHANGED)
        self.assertIs(freshness(r, NOW, {}), Freshness.VERSION_UNKNOWN)
        self.assertIs(freshness(record(applies_to=()), NOW, {}), Freshness.CURRENT)

    def test_stale_approved_knowledge_is_not_trusted(self):
        r = walk(record(), REVIEW, VERIFY, APPROVE)
        self.assertFalse(trusted_now(r, r.valid_until + timedelta(seconds=1), SEEN))
        self.assertFalse(trusted_now(r, NOW, {'sqlite': '3.50.2'}))
        self.assertFalse(trusted_now(r, NOW, {}))

    def test_stale_records_cannot_be_verified_or_approved(self):
        r = walk(record(), REVIEW)
        late = r.valid_until
        self.assertEqual(reason(self, transition, r, K.VERIFIED, actor=SYSTEM, expected_revision=1, now=late,
                                evidence_ref='verification:v', observed_versions=SEEN), 'stale_knowledge')
        v = walk(r, VERIFY)
        self.assertEqual(reason(self, transition, v, K.APPROVED, actor=OWNER, expected_revision=2, now=NOW,
                                ref='r', observed_versions={'sqlite': '3.50.0'}), 'stale_knowledge')

    def test_revalidate_makes_a_new_unapproved_version(self):
        r = walk(record(), REVIEW, VERIFY, APPROVE)
        later = r.valid_until + timedelta(days=1)
        new, ev = revalidate(r, actor=SYSTEM, expected_revision=3, now=later, valid_until=later + timedelta(days=30),
                             applies_to=(('sqlite', '3.50.0'),), finding_ids=('f-1', 'f-9'))
        self.assertEqual((new.state, new.version, new.approval, new.evidence_ref, new.review_ref),
                         (K.DISCOVERED, 2, None, None, None))
        self.assertEqual((ev.from_state, ev.to_state, ev.version), (K.APPROVED, K.DISCOVERED, 2))
        self.assertFalse(trusted_now(new, later, {'sqlite': '3.50.0'}))
        again = walk(new, REVIEW)
        again, _ = transition(again, K.VERIFIED, actor=SYSTEM, expected_revision=again.revision, now=later,
                              evidence_ref='verification:ver-2', observed_versions={'sqlite': '3.50.1'})
        self.assertTrue(trusted_now(again, later, {'sqlite': '3.50.1'}))
        self.assertEqual(reason(self, revalidate, r, actor=SYSTEM, expected_revision=3, now=later,
                                valid_until=later), 'expiry_in_past')
        dep = walk(r, (K.DEPRECATED, OWNER, {'ref': 'd'}))
        self.assertEqual(reason(self, revalidate, dep, actor=SYSTEM, expected_revision=4, now=later,
                                valid_until=later + timedelta(days=1)), 'deprecated_record')


class RecordValidationTests(unittest.TestCase):
    def test_record_fields(self):
        self.assertEqual(reason(self, record, finding_ids=()), 'knowledge_needs_findings')
        self.assertEqual(reason(self, record, valid_until=datetime(2027, 1, 1)), 'naive_or_missing_time')
        self.assertEqual(reason(self, record, applies_to=(('sqlite', '3'), ('sqlite', '4'))), 'duplicate_subject')
        self.assertEqual(reason(self, record, applies_to=(('SQLite', '3'),)), 'invalid_subject')
        self.assertEqual(reason(self, record, applies_to=(('sqlite', None),)), 'invalid_version')
        self.assertNotEqual(record().content_hash, record(valid_until=NOW + timedelta(days=1)).content_hash)

    def test_rules_grant_only_a_to_d(self):
        for cls in (C.E, C.F):
            self.assertEqual(reason(self, SourceRules, (('example.com', cls),)), 'rule_class_must_be_a_to_d')
        self.assertEqual(reason(self, SourceRules, (('bad host', C.A),)), 'invalid_host')
        self.assertEqual(SourceRules((('python.org', C.D), ('docs.python.org', C.A))).class_for('docs.python.org'),
                         C.A)

    def test_parse_url_returns_lowercase_host(self):
        self.assertEqual(parse_url('https://Docs.Python.ORG/3/'), 'docs.python.org')
        self.assertEqual(parse_url('https://www.sqlite.org:443/x?y#z'), 'www.sqlite.org')
        self.assertEqual(parse_url('https://www.sqlite.org?q=1'), 'www.sqlite.org')


if __name__ == '__main__':
    unittest.main()
