"""Offline replay transport (WP-P04-04; blueprint §5 trusted fetcher; SEC-13). No network: it answers GET requests
from a recorded cassette and nothing else.

- **Cassette** (`mtac-replay-1`, JSON): a list of exchanges, each with the URL, status, headers, the body in
  base64 and the body's SHA-256. Every body is checked against its hash when the cassette loads, and a URL may
  appear only once.
- **Requests:** a URL that is not in the cassette is refused (`not_in_replay`); nothing falls through to a network.
  Every request is recorded in `calls`, in order, so a test can see exactly what the fetcher asked for.
- **Bounds:** like a live transport, it returns at most `max_bytes + 1` body bytes, so the fetcher detects an
  oversized body; the full recorded length is not handed over.
- **Redirects** are returned as recorded, never followed here.
"""
import base64
import binascii
import hashlib
import json
from pathlib import Path

from mtac.domain.common import DomainError
from mtac.domain.fetch import FetchMode, Response
from mtac.ports.messages import ContractError

FORMAT = 'mtac-replay-1'
MAX_CASSETTE = 64 * 1024 * 1024


class ReplayTransport:
    mode = FetchMode.REPLAY

    def __init__(self, exchanges):
        self._by_url = {}
        if not isinstance(exchanges, (list, tuple)):
            raise ContractError('invalid_cassette', 'exchanges')
        for i, ex in enumerate(exchanges):
            resp = self._load(ex, i)
            if resp.url in self._by_url:
                raise ContractError('duplicate_exchange', 'cassette.url')
            self._by_url[resp.url] = resp
        self.calls = []

    @classmethod
    def from_file(cls, path):
        path = Path(path)
        if path.stat().st_size > MAX_CASSETTE:
            raise ContractError('cassette_too_large', 'cassette')
        try:
            doc = json.loads(path.read_text(encoding='utf-8'))
        except (UnicodeDecodeError, ValueError):
            raise ContractError('invalid_cassette', 'cassette') from None
        if not isinstance(doc, dict) or doc.get('format') != FORMAT:
            raise ContractError('unsupported_cassette_format', 'cassette.format')
        return cls(doc.get('exchanges'))

    @staticmethod
    def _load(ex, i):
        if not isinstance(ex, dict) or set(ex) != {'url', 'status', 'headers', 'body_b64', 'body_sha256'}:
            raise ContractError('invalid_exchange', 'cassette[%d]' % i)
        try:
            body = base64.b64decode(ex['body_b64'], validate=True)
        except (binascii.Error, TypeError, ValueError):
            raise ContractError('invalid_body_encoding', 'cassette[%d]' % i) from None
        if hashlib.sha256(body).hexdigest() != ex['body_sha256']:
            raise ContractError('body_hash_mismatch', 'cassette[%d]' % i)
        headers = ex['headers']
        if not isinstance(headers, list) or not all(isinstance(h, list) for h in headers):
            raise ContractError('invalid_headers', 'cassette[%d]' % i)
        try:
            return Response(ex['url'], ex['status'], tuple(tuple(h) for h in headers), body)
        except DomainError as exc:
            raise ContractError(exc.reason, 'cassette[%d]' % i) from None

    def get(self, url, *, max_bytes, timeout_seconds):
        if not isinstance(max_bytes, int) or max_bytes <= 0 or not isinstance(timeout_seconds, int):
            raise ContractError('invalid_bounds', 'get')
        self.calls.append(url)
        resp = self._by_url.get(url)
        if resp is None:
            raise ContractError('not_in_replay', 'url')
        return Response(resp.url, resp.status, resp.headers, resp.body[:max_bytes + 1])


def exchange(url, status, headers, body):
    """One cassette entry (for recording synthetic fixtures)."""
    return {'url': url, 'status': status, 'headers': [list(h) for h in headers],
            'body_b64': base64.b64encode(body).decode('ascii'), 'body_sha256': hashlib.sha256(body).hexdigest()}


def write_cassette(path, exchanges):
    Path(path).write_text(json.dumps({'format': FORMAT, 'exchanges': list(exchanges)}, indent=1, sort_keys=True),
                          encoding='utf-8')
