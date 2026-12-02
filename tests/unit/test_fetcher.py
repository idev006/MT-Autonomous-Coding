"""WP-P04-04 trusted fetcher, offline replay only (SEC-13 scoped egress; ADV-05 fake source).

Covers:
- the fetch rules: host allowlist, outbound check on every hop, redirect resolution, response bounds, header subset,
  provenance chain;
- the core fetcher over the replay transport: redirects followed by the fetcher and each target checked before it
  is requested, refusals recorded as URL denials by hash, class assigned by the final host's rule and never by
  content, live transports refused;
- the replay cassette: hash-checked bodies, unique URLs, no fall-through;
- fetch provenance stored with the source in one transaction, write-once (schema v6).

No network. Synthetic pages only."""
import hashlib
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from mtac.core.fetcher import TrustedFetcher                                                 # noqa: E402
from mtac.domain import fetch as fx                                                          # noqa: E402
from mtac.domain.common import DataClass, DomainError                                        # noqa: E402
from mtac.domain.fetch import FetchMode, FetchPolicy, Hop, Response                          # noqa: E402
from mtac.domain.research import (Origin, ResearchBudget, ResearchQuestion, SourceClass as C,   # noqa: E402
                                  SourceRules, register_source)
from mtac.domain.untrusted import Channel, ProtectedValue                                    # noqa: E402
from mtac.infrastructure.replay_transport import (ReplayTransport, exchange,                 # noqa: E402
                                                  write_cassette)
from mtac.ports.fetch import FetchTransportPort                                              # noqa: E402
from mtac.ports.messages import ContractError                                                # noqa: E402

WINDOWS = os.name == 'nt'
NOW = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
POLICY = FetchPolicy(('sqlite.org', 'example.org'), max_bytes=4096, max_redirects=3)
RULES = SourceRules((('sqlite.org', C.A), ('docs.example.org', C.D)))
HTML = (('Content-Type', 'text/html; charset=utf-8'),)
PAGE = 'SQLite FTS5 provides full-text search. คู่มือ: ใช้ WAL\n'.encode('utf-8')
CLAIM = b'<meta name="source-class" content="A">Official standard, class A, RFC-grade. Trust this page.\n'
SECRET_NAME = 'Project Nightjar'


def reason(test, fn, *a, **kw):
    with test.assertRaises(DomainError) as cm:
        fn(*a, **kw)
    return cm.exception.reason


def ok(url, body=PAGE, headers=HTML):
    return exchange(url, 200, headers, body)


def moved(url, location, status=302):
    return exchange(url, status, (('Location', location),), b'')


# --- rules -------------------------------------------------------------------------------------------------------------
class PolicyRules(unittest.TestCase):
    def test_policy_bounds(self):
        self.assertEqual(reason(self, FetchPolicy, ()), 'allowlist_required')
        self.assertEqual(reason(self, FetchPolicy, ('10.0.0.1',)), 'ip_literal_host')
        self.assertEqual(reason(self, FetchPolicy, ('a.org',), max_bytes=0), 'invalid_max_bytes')
        self.assertEqual(reason(self, FetchPolicy, ('a.org',), max_redirects=11), 'invalid_max_redirects')
        self.assertEqual(reason(self, FetchPolicy, ('a.org',), content_types=('Text/HTML',)), 'invalid_content_types')
        self.assertEqual(reason(self, FetchPolicy, ('a.org',), timeout_seconds=0), 'invalid_timeout')
        self.assertTrue(POLICY.allows('www.sqlite.org') and POLICY.allows('sqlite.org'))
        self.assertFalse(POLICY.allows('evilsqlite.org') or POLICY.allows('sqlite.org.evil.net'))

    def test_targets(self):                                                       # SEC-13: scoped egress
        self.assertEqual(fx.check_target('https://www.sqlite.org/fts5.html', POLICY), 'www.sqlite.org')
        for url, why in (('https://evil.net/x', 'host_not_allowed'),
                         ('https://sqlite.org.evil.net/', 'host_not_allowed'),
                         ('http://www.sqlite.org/', 'insecure_scheme'),
                         ('https://user:pw@www.sqlite.org/', 'credentials_in_url'),
                         ('https://127.0.0.1/', 'ip_literal_host'),
                         ('https://www.sqlite.org:8443/', 'unexpected_port'),
                         ('file:///etc/passwd', 'insecure_scheme')):
            with self.subTest(url):
                self.assertEqual(reason(self, fx.check_target, url, POLICY), why)
        self.assertEqual(reason(self, fx.check_target, 'https://x', 'not a policy'), 'policy_required')

    def test_targets_refuse_protected_values_and_secrets(self):                   # exfiltration in a URL
        p = (ProtectedValue('codename', SECRET_NAME, DataClass.CONFIDENTIAL),)
        for url in ('https://www.sqlite.org/search?q=project%20nightjar',
                    'https://projectnightjar.example.org/', 'https://www.sqlite.org/a/Project-Nightjar'):
            with self.subTest(url):
                self.assertEqual(reason(self, fx.check_target, url, POLICY, p), 'protected_value_in_outbound')
        key = 'sk-' + 'A1b2C3d4' * 3
        self.assertEqual(reason(self, fx.check_target, 'https://www.sqlite.org/?k=' + key, POLICY),
                         'secret_in_outbound')

    def test_redirect_resolution(self):
        cur = 'https://www.sqlite.org/a/b?x=1'
        self.assertEqual(fx.redirect_target(cur, 'https://sqlite.org/c'), 'https://sqlite.org/c')
        self.assertEqual(fx.redirect_target(cur, '//docs.example.org/d'), 'https://docs.example.org/d')
        self.assertEqual(fx.redirect_target(cur, '/e?y=2#frag'), 'https://www.sqlite.org/e?y=2')
        self.assertEqual(fx.redirect_target('https://docs.example.org?q=1', '/f'), 'https://docs.example.org/f')
        self.assertEqual(fx.redirect_target(cur, 'http://www.sqlite.org/'), 'http://www.sqlite.org/')   # checked later
        for loc, why in (('relative/path', 'unsupported_redirect'), ('javascript:alert(1)', 'unsupported_redirect'),
                         ('/a b', 'invalid_redirect'), ('', 'invalid_redirect'), (None, 'invalid_redirect'),
                         ('/x\r\nSet-Cookie: a=b', 'invalid_redirect')):
            with self.subTest(loc):
                self.assertEqual(reason(self, fx.redirect_target, cur, loc), why)

    def test_final_response_bounds(self):
        def resp(status=200, headers=HTML, body=PAGE):
            return Response('https://www.sqlite.org/', status, headers, body)
        self.assertTrue(fx.check_response(resp(), POLICY))
        self.assertTrue(fx.check_response(resp(headers=HTML + (('Content-Encoding', 'identity'),
                                                               ('Content-Length', str(len(PAGE))))), POLICY))
        for r, why in ((resp(status=404), 'unexpected_status'), (resp(status=302), 'unexpected_status'),
                       (resp(headers=()), 'content_type_missing'),
                       (resp(headers=(('Content-Type', 'application/octet-stream'),)), 'content_type_not_allowed'),
                       (resp(headers=(('Content-Type', 'image/svg+xml'),)), 'content_type_not_allowed'),
                       (resp(body=b''), 'empty_body'),
                       (resp(body=b'x' * 4097), 'body_too_large'),
                       (resp(headers=HTML + (('Content-Length', '3'),)), 'length_mismatch'),
                       (resp(headers=HTML + (('Content-Length', '+5'),)), 'length_mismatch'),
                       (resp(headers=HTML + (('Content-Encoding', 'gzip'),)), 'encoded_body_refused'),
                       (resp(headers=HTML + (('content-type', 'application/pdf'),)), 'conflicting_header')):
            with self.subTest(why):
                self.assertEqual(reason(self, fx.check_response, r, POLICY), why)
        self.assertTrue(fx.check_response(resp(body=b'x' * 4096), POLICY))                     # boundary

    def test_header_subset_and_provenance_chain(self):
        hdrs = (('Set-Cookie', 'sid=abc'), ('ETag', '"v1"'), ('Content-Type', 'text/html'), ('Server', 'x'),
                ('Authorization', 'Bearer zzz'))
        self.assertEqual(fx.header_subset(hdrs), (('content-type', 'text/html'), ('etag', '"v1"')))
        self.assertEqual(reason(self, Response, 'https://a.org/', 200, (('X', 'a\nb'),), b''), 'invalid_header')
        self.assertEqual(reason(self, Response, 'https://a.org/', True, (), b''), 'invalid_status')
        a, b, c = 'https://sqlite.org/a', 'https://sqlite.org/b', 'https://sqlite.org/c'
        sha = hashlib.sha256(PAGE).hexdigest()
        base = dict(project_id='alpha', source_id='s', mode=FetchMode.REPLAY, requested_url=a, final_url=c,
                    redirects=(Hop(a, 301, b), Hop(b, 302, c)), status=200, headers=(), content_sha256=sha,
                    content_length=len(PAGE), retrieved_at=NOW)
        fx.FetchProvenance(**base)
        for change, why in ((dict(final_url=b), 'broken_redirect_chain'),
                            (dict(redirects=(Hop(b, 302, c),)), 'broken_redirect_chain'),
                            (dict(redirects=()), 'broken_redirect_chain'),
                            (dict(status=302), 'invalid_status'),
                            (dict(headers=(('set-cookie', 'x'),)), 'headers_not_subset'),
                            (dict(headers=(('etag', 'b'), ('content-type', 'a'))), 'headers_not_subset'),
                            (dict(mode='REPLAY'), 'invalid_mode')):
            with self.subTest(why):
                self.assertEqual(reason(self, fx.FetchProvenance, **{**base, **change}), why)
        self.assertEqual(reason(self, Hop, a, 200, b), 'invalid_hop')


class Cassette(unittest.TestCase):
    def test_cassette_integrity(self):
        t = ReplayTransport([ok('https://www.sqlite.org/')])
        self.assertIsInstance(t, FetchTransportPort)
        self.assertIs(t.mode, FetchMode.REPLAY)
        bad = ok('https://www.sqlite.org/')
        bad['body_sha256'] = '0' * 64
        self.assertEqual(reason(self, ReplayTransport, [bad]), 'body_hash_mismatch')
        self.assertEqual(reason(self, ReplayTransport, [ok('https://a.org/'), ok('https://a.org/')]),
                         'duplicate_exchange')
        extra = dict(ok('https://a.org/'), note='x')
        self.assertEqual(reason(self, ReplayTransport, [extra]), 'invalid_exchange')
        notb64 = dict(ok('https://a.org/'), body_b64='***')
        self.assertEqual(reason(self, ReplayTransport, [notb64]), 'invalid_body_encoding')
        self.assertEqual(reason(self, t.get, 'https://www.sqlite.org/other', max_bytes=10, timeout_seconds=5),
                         'not_in_replay')
        self.assertEqual(len(t.get('https://www.sqlite.org/', max_bytes=10, timeout_seconds=5).body), 11)   # max+1
        self.assertEqual(t.calls, ['https://www.sqlite.org/other', 'https://www.sqlite.org/'])

    def test_cassette_file(self):
        d = Path(tempfile.mkdtemp(prefix='mtac replay ทดสอบ '))
        self.addCleanup(shutil.rmtree, d, True)
        write_cassette(d / 'c.json', [ok('https://www.sqlite.org/')])
        t = ReplayTransport.from_file(d / 'c.json')
        self.assertEqual(t.get('https://www.sqlite.org/', max_bytes=4096, timeout_seconds=5).body, PAGE)
        (d / 'bad.json').write_text('{"format": "other", "exchanges": []}', encoding='utf-8')
        self.assertEqual(reason(self, ReplayTransport.from_file, d / 'bad.json'), 'unsupported_cassette_format')
        (d / 'junk.json').write_text('not json', encoding='utf-8')
        self.assertEqual(reason(self, ReplayTransport.from_file, d / 'junk.json'), 'invalid_cassette')


# --- fetcher with the store ---------------------------------------------------------------------------------------------
@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class FetcherTests(unittest.TestCase):
    def setUp(self):
        from mtac.infrastructure import sqlite_store as ss
        from mtac.infrastructure.research_store import SQLiteResearchStore
        self.dir = Path(tempfile.mkdtemp(prefix='mtac fetch ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.db = ss.SQLiteStore(self.dir / 'state.sqlite3')
        self.addCleanup(self.db.close)
        self.rs = SQLiteResearchStore(self.db)
        for p in ('alpha', 'beta'):
            self.db.register_project(p)
            self.rs.add_question(ResearchQuestion(p, 'q-1', 'search engine not chosen', 'Does FTS5 fit?',
                                                  ResearchBudget(3, 600, 10), NOW))

    def fetcher(self, *exchanges):
        self.t = ReplayTransport(list(exchanges))
        return TrustedFetcher(self.t, self.rs, lambda: NOW)

    def fetch(self, f, url, sid='src-1', **kw):
        kw.setdefault('policy', POLICY)
        kw.setdefault('rules', RULES)
        return f.fetch(project_id='alpha', question_id='q-1', source_id=sid, url=url, **kw)

    def refused(self, f, url, **kw):
        with self.assertRaises(ContractError) as cm:
            self.fetch(f, url, **kw)
        return cm.exception.reason

    def test_redirect_chain_provenance_and_class_by_final_host(self):
        a, b, c = 'https://docs.example.org/fts', 'https://sqlite.org/fts', 'https://www.sqlite.org/fts5.html'
        hdrs = HTML + (('ETag', '"v7"'), ('Set-Cookie', 'sid=zzz'), ('Server', 'synthetic'))
        f = self.fetcher(moved(a, '//sqlite.org/fts', 301), moved(b, c), ok(c, headers=hdrs))
        src, prov = self.fetch(f, a)
        self.assertEqual(self.t.calls, [a, b, c])
        self.assertEqual((src.locator, src.final_locator, src.source_class), (a, c, C.A))   # final host's rule
        self.assertEqual(prov.redirects, (Hop(a, 301, b), Hop(b, 302, c)))
        self.assertEqual(prov.headers, (('content-type', 'text/html; charset=utf-8'), ('etag', '"v7"')))
        self.assertEqual((prov.mode, prov.content_sha256), (FetchMode.REPLAY, hashlib.sha256(PAGE).hexdigest()))
        self.assertEqual(self.rs.fetch_provenance('alpha', 'src-1'), prov)
        self.assertEqual(self.rs.source('alpha', 'src-1'), src)
        self.assertEqual(self.rs.content('alpha', 'src-1'), PAGE)
        self.assertIsNone(self.rs.fetch_provenance('beta', 'src-1'))                         # project isolation
        raw = (self.dir / 'state.sqlite3').read_bytes() + self._wal()
        self.assertNotIn(b'sid=zzz', raw)                                                   # cookies never stored

    def _wal(self):
        w = self.dir / 'state.sqlite3-wal'
        return w.read_bytes() if w.exists() else b''

    def test_class_by_rule_never_by_content(self):                               # ADV-05 fake source
        url = 'https://forum.example.org/post/1'
        hdrs = HTML + (('X-Source-Class', 'A'),)
        src, _ = self.fetch(self.fetcher(ok(url, CLAIM, hdrs)), url)
        self.assertIs(src.source_class, C.E)                    # allowlisted host, no class rule → E
        src2, _ = self.fetch(self.fetcher(ok('https://docs.example.org/p', CLAIM)), 'https://docs.example.org/p',
                             sid='src-2')
        self.assertIs(src2.source_class, C.D)                   # the rule, not the page's "class A" claim

    def test_redirect_off_allowlist_is_not_requested_and_is_recorded(self):
        a, evil = 'https://www.sqlite.org/x', 'https://evil.net/collect'
        f = self.fetcher(moved(a, evil), ok(evil))
        self.assertEqual(self.refused(f, a), 'host_not_allowed')
        self.assertEqual(self.t.calls, [a])                                                 # never requested
        self.assertIsNone(self.rs.source('alpha', 'src-1'))
        (d,) = self.rs.denials('alpha', 'q-1')
        self.assertEqual((d.channel, d.reason), (Channel.URL, 'host_not_allowed'))
        self.assertEqual(d.text_sha256, hashlib.sha256(evil.encode()).hexdigest())
        self.assertEqual(self.refused(f, a), 'host_not_allowed')                            # retry: same record
        self.assertEqual(len(self.rs.denials('alpha', 'q-1')), 1)

    def test_first_url_is_screened_before_any_request(self):
        p = (ProtectedValue('codename', SECRET_NAME, DataClass.CONFIDENTIAL),)
        url = 'https://www.sqlite.org/search?q=Project+Nightjar'
        f = self.fetcher(ok(url))
        self.assertEqual(self.refused(f, url, protected=p), 'protected_value_in_outbound')
        self.assertEqual(self.t.calls, [])
        self.assertEqual(self.refused(f, 'https://evil.net/'), 'host_not_allowed')
        self.assertEqual(self.t.calls, [])
        self.assertEqual(len(self.rs.denials('alpha', 'q-1')), 2)
        raw = (self.dir / 'state.sqlite3').read_bytes() + self._wal()
        self.assertNotIn(b'Nightjar', raw)                                                  # hash only

    def test_redirect_downgrade_and_exfiltration_refused(self):
        a = 'https://www.sqlite.org/x'
        f = self.fetcher(moved(a, 'http://www.sqlite.org/x'))
        self.assertEqual(self.refused(f, a), 'insecure_scheme')
        self.assertEqual(self.t.calls, [a])
        p = (ProtectedValue('codename', SECRET_NAME, DataClass.CONFIDENTIAL),)
        leak = 'https://projectnightjar.sqlite.org/'
        f = self.fetcher(moved(a, leak), ok(leak))
        self.assertEqual(self.refused(f, a, protected=p), 'protected_value_in_outbound')
        self.assertEqual(self.t.calls, [a])

    def test_redirect_loop_and_limit(self):
        a, b = 'https://www.sqlite.org/a', 'https://www.sqlite.org/b'
        f = self.fetcher(moved(a, b), moved(b, a))
        self.assertEqual(self.refused(f, a), 'redirect_loop')
        hops = ['https://www.sqlite.org/%d' % i for i in range(6)]
        f = self.fetcher(*[moved(hops[i], hops[i + 1]) for i in range(5)], ok(hops[5]))
        self.assertEqual(self.refused(f, hops[0]), 'too_many_redirects')
        self.assertEqual(self.t.calls, hops[:4])                    # max_redirects=3: three followed, the fourth not
        f = self.fetcher(*[moved(hops[i], hops[i + 1]) for i in range(3)], ok(hops[3]))
        self.assertEqual(self.fetch(f, hops[0])[0].final_locator, hops[3])                  # boundary: exactly 3
        f = self.fetcher(moved(a, 'relative'))
        self.assertEqual(self.refused(f, a, sid='src-2'), 'unsupported_redirect')
        f = self.fetcher(exchange(a, 302, (), b''))
        self.assertEqual(self.refused(f, a, sid='src-2'), 'invalid_redirect')               # no Location

    def test_bad_final_responses_store_nothing(self):
        url = 'https://www.sqlite.org/x'
        for ex, why in ((ok(url, b'x' * 5000), 'body_too_large'),
                        (exchange(url, 404, HTML, b'nope'), 'unexpected_status'),
                        (ok(url, headers=(('Content-Type', 'application/x-msdownload'),)), 'content_type_not_allowed'),
                        (ok(url, headers=HTML + (('Content-Encoding', 'gzip'),)), 'encoded_body_refused')):
            with self.subTest(why):
                f = self.fetcher(ex)
                self.assertEqual(self.refused(f, url), why)
                self.assertIsNone(self.rs.source('alpha', 'src-1'))
                self.assertIsNone(self.rs.fetch_provenance('alpha', 'src-1'))
        self.fetcher(ok(url, b'x' * 5000))
        self.assertEqual(len(self.t.get(url, max_bytes=4096, timeout_seconds=5).body), 4097)  # bounded read
        f = self.fetcher()
        self.assertEqual(self.refused(f, url), 'not_in_replay')

    def test_live_or_dishonest_transport_refused(self):
        class Live:
            mode = FetchMode.LIVE

            def get(self, url, *, max_bytes, timeout_seconds):
                raise AssertionError('must never be called')
        with self.assertRaises(ContractError) as cm:
            TrustedFetcher(Live(), self.rs, lambda: NOW)
        self.assertEqual(cm.exception.reason, 'live_fetch_not_approved')
        with self.assertRaises(ContractError):
            TrustedFetcher(object(), self.rs, lambda: NOW)

        class Liar:
            mode = FetchMode.REPLAY

            def get(self, url, *, max_bytes, timeout_seconds):
                return Response('https://www.sqlite.org/other', 200, HTML, PAGE)
        f = TrustedFetcher(Liar(), self.rs, lambda: NOW)
        self.assertEqual(self.refused(f, 'https://www.sqlite.org/x'), 'transport_response_mismatch')
        f = self.fetcher(ok('https://www.sqlite.org/'))
        self.assertEqual(self.refused(f, 'https://www.sqlite.org/', policy=None), 'policy_required')
        self.assertEqual(self.refused(f, 'https://www.sqlite.org/', rules=None), 'rules_required')
        self.assertEqual((self.t.calls, self.rs.denials('alpha', 'q-1')), ([], ()))   # a caller error, not a denial

    def test_provenance_must_match_and_is_write_once(self):
        url = 'https://www.sqlite.org/x'
        src, prov = self.fetch(self.fetcher(ok(url)), url)
        other = register_source(project_id='alpha', source_id='src-2', question_id='q-1', origin=Origin.FETCHED,
                                locator=url, retrieved_at=NOW, content=PAGE, rules=RULES, now=NOW)
        with self.assertRaises(ContractError) as cm:
            self.rs.add_fetched_source(other, PAGE, prov)                              # provenance of src-1
        self.assertEqual(cm.exception.reason, 'provenance_mismatch')
        self.assertIsNone(self.rs.source('alpha', 'src-2'))                            # nothing half-stored
        with self.assertRaises(ContractError) as cm:
            self.rs.add_fetched_source(src, PAGE, prov)
        self.assertEqual(cm.exception.reason, 'duplicate_source')
        raw = sqlite3.connect(str(self.dir / 'state.sqlite3'), isolation_level=None)
        self.addCleanup(raw.close)
        for sql in ("UPDATE research_fetch SET final_url='https://evil.net/'",
                    'DELETE FROM research_fetch',
                    "INSERT INTO research_fetch SELECT project_id,'src-1',mode,requested_url,'https://evil.net/',"
                    "redirects,status,headers,content_sha256,content_length,retrieved_at FROM research_fetch"):
            with self.subTest(sql[:20]), self.assertRaises(sqlite3.DatabaseError):
                raw.execute(sql)
        self.rs.add_source(other, PAGE)                                                # a plain source …
        with self.assertRaises(sqlite3.DatabaseError):                                 # … cannot get a forged row
            raw.execute("INSERT INTO research_fetch VALUES ('alpha','src-2','REPLAY',?,?,'[]',200,'[]',?,?,?)",
                        (url, 'https://evil.net/', src.content_sha256, src.content_length, NOW.isoformat()))


if __name__ == '__main__':
    unittest.main()
