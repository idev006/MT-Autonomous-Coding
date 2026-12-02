"""Trusted fetcher rules (WP-P04-04; blueprint §5 Research "trusted fetcher (scoped egress)"; SEC-13; ADV-05).

Pure rules, no I/O. The core fetcher (`mtac.core.fetcher`) drives a transport behind `FetchTransportPort` and applies
these rules to every hop. In P04 the only transport is offline replay: live egress needs owner decision 2.

- **Targets** (`check_target`): every URL the fetcher would request, the first and every redirect target, must
  - pass the outbound check (`untrusted.check_outbound_url`): https, port 443, a host name, no credentials, and no
    protected value or secret anywhere in it;
  - be on the project's host allowlist (`FetchPolicy`). A rule for `python.org` also covers `docs.python.org`.
- **Method:** GET only. The transport port has no other method.
- **Redirects** (`redirect_target`) are followed by the fetcher, never by the transport, so each target is checked
  before it is requested. Only 301, 302, 303, 307 and 308 with a Location are redirects. A Location is absolute
  https, scheme-relative or path-absolute; anything else is refused. A loop, or more than `max_redirects`, is
  refused.
- **Final response** (`check_response`): status 200, an allowed content type, a body of at most `max_bytes`, a
  Content-Length that matches the body when present, and no content encoding (the fetcher never decompresses).
- **Provenance** (`FetchProvenance`): requested URL, final URL, the redirect chain, status, a fixed subset of
  headers (`HEADER_SUBSET`; cookies and every other header are dropped), content hash and length, retrieval time
  and the transport mode.
- **Source class:** assigned by `research.register_source` from the host of the *final* URL in the project's
  source rules. Content, headers and page claims never affect it.
"""
import hashlib
import re
from dataclasses import dataclass
from enum import Enum

from mtac.domain.common import DomainError, HEX64, check_aware, check_text
from mtac.domain.research import MAX_CONTENT, MAX_URL, Origin, check_host, parse_url
from mtac.domain.untrusted import check_outbound_url

REDIRECT_STATUSES = (301, 302, 303, 307, 308)
HEADER_SUBSET = ('content-language', 'content-length', 'content-type', 'date', 'etag', 'last-modified')
DEFAULT_TYPES = ('text/html', 'text/plain', 'text/markdown', 'application/json', 'application/xml', 'text/xml',
                 'application/pdf')
MAX_REDIRECTS = 10                 # hard cap for any policy
MAX_HEADER_VALUE = 512
MAX_HEADERS = 100
MAX_TIMEOUT = 120


class FetchMode(Enum):
    REPLAY = 'REPLAY'              # recorded exchanges, no network (P04)
    LIVE = 'LIVE'                  # real egress: owner decision 2 (WP-P04-08); no live transport exists yet


@dataclass(frozen=True)
class FetchPolicy:
    """Project egress policy: the hosts the fetcher may reach, and the bounds of one fetch."""
    allow_hosts: tuple
    max_bytes: int = 5 * 1024 * 1024
    max_redirects: int = 5
    content_types: tuple = DEFAULT_TYPES
    timeout_seconds: int = 30

    def __post_init__(self):
        if not isinstance(self.allow_hosts, tuple) or not self.allow_hosts:
            raise DomainError('allowlist_required', 'policy.allow_hosts')
        for host in self.allow_hosts:
            check_host(host, 'policy.allow_hosts')
        if not isinstance(self.max_bytes, int) or not 0 < self.max_bytes <= MAX_CONTENT:
            raise DomainError('invalid_max_bytes', 'policy.max_bytes')
        if not isinstance(self.max_redirects, int) or not 0 <= self.max_redirects <= MAX_REDIRECTS:
            raise DomainError('invalid_max_redirects', 'policy.max_redirects')
        if not isinstance(self.content_types, tuple) or not self.content_types or \
                not all(isinstance(t, str) and t == t.lower() and '/' in t for t in self.content_types):
            raise DomainError('invalid_content_types', 'policy.content_types')
        if not isinstance(self.timeout_seconds, int) or not 0 < self.timeout_seconds <= MAX_TIMEOUT:
            raise DomainError('invalid_timeout', 'policy.timeout_seconds')

    def allows(self, host):
        return any(host == h or host.endswith('.' + h) for h in self.allow_hosts)


def _check_headers(headers, kind):
    if not isinstance(headers, tuple) or len(headers) > MAX_HEADERS:
        raise DomainError('invalid_headers', kind)
    for pair in headers:
        if not (isinstance(pair, tuple) and len(pair) == 2 and all(isinstance(x, str) for x in pair)):
            raise DomainError('invalid_headers', kind)
        name, value = pair
        if not name or len(name) > 64 or len(value) > MAX_HEADER_VALUE or \
                any(ord(c) < 32 or ord(c) == 127 for c in name + value):
            raise DomainError('invalid_header', kind)
    return headers


@dataclass(frozen=True)
class Response:
    """One HTTP exchange as the transport returns it. The transport never follows redirects."""
    url: str                       # the URL that was requested
    status: int
    headers: tuple                 # ((name, value), ...), names in any case
    body: bytes

    def __post_init__(self):
        if not isinstance(self.url, str):
            raise DomainError('invalid_response', 'response.url')
        if not isinstance(self.status, int) or isinstance(self.status, bool) or not 100 <= self.status <= 599:
            raise DomainError('invalid_status', 'response.status')
        _check_headers(self.headers, 'response.headers')
        if not isinstance(self.body, bytes):
            raise DomainError('invalid_body', 'response.body')

    def header(self, name):
        """The single value of a header, or None. Two different values of one header are refused (a smuggling
        ambiguity), never resolved by picking one."""
        values = {v.strip() for n, v in self.headers if n.lower() == name}
        if len(values) > 1:
            raise DomainError('conflicting_header', name)
        return values.pop() if values else None


@dataclass(frozen=True)
class Hop:
    """One followed redirect."""
    url: str
    status: int
    location: str                  # the absolute URL it pointed to

    def __post_init__(self):
        if self.status not in REDIRECT_STATUSES:
            raise DomainError('invalid_hop', 'hop.status')
        parse_url(self.url, 'hop.url')
        parse_url(self.location, 'hop.location')


def check_target(url, policy, protected=()):
    """The host of a URL the fetcher may request now."""
    if not isinstance(policy, FetchPolicy):
        raise DomainError('policy_required', 'policy')
    check_outbound_url(url, protected)
    host = parse_url(url, 'url')
    if not policy.allows(host):
        raise DomainError('host_not_allowed', 'url')
    return host


def redirect_target(current, location):
    """The absolute URL a redirect points to. Only https targets resolve; relative paths without a leading slash,
    other schemes and malformed values are refused."""
    if not isinstance(location, str) or not location or len(location) > MAX_URL or \
            any(c.isspace() or ord(c) < 32 for c in location):
        raise DomainError('invalid_redirect', 'location')
    parse_url(current, 'url')
    if re.match(r'^[A-Za-z][A-Za-z0-9+.-]*://', location):
        target = location                              # absolute; check_target refuses a non-https scheme
    elif location.startswith('//'):
        target = 'https:' + location
    elif location.startswith('/'):
        authority = current[len('https://'):].split('/', 1)[0].split('?', 1)[0].split('#', 1)[0]
        target = 'https://' + authority + location
    else:
        raise DomainError('unsupported_redirect', 'location')
    return target.split('#', 1)[0]                     # a fragment is never sent


def check_response(response, policy):
    """The final response is acceptable content."""
    if response.status != 200:
        raise DomainError('unexpected_status', 'response.status')
    if response.header('content-encoding') not in (None, 'identity'):
        raise DomainError('encoded_body_refused', 'response.content-encoding')
    ctype = response.header('content-type')
    if ctype is None:
        raise DomainError('content_type_missing', 'response.content-type')
    if ctype.split(';', 1)[0].strip().lower() not in policy.content_types:
        raise DomainError('content_type_not_allowed', 'response.content-type')
    if not response.body:
        raise DomainError('empty_body', 'response.body')
    if len(response.body) > policy.max_bytes:
        raise DomainError('body_too_large', 'response.body')
    length = response.header('content-length')
    if length is not None and (not length.isascii() or not length.isdigit() or int(length) != len(response.body)):
        raise DomainError('length_mismatch', 'response.content-length')
    return True


def header_subset(headers):
    """The recorded headers: names lower-cased, only `HEADER_SUBSET`, sorted."""
    _check_headers(headers, 'headers')
    return tuple(sorted((n.lower(), v.strip()) for n, v in headers if n.lower() in HEADER_SUBSET))


@dataclass(frozen=True)
class FetchProvenance:
    project_id: str
    source_id: str
    mode: FetchMode
    requested_url: str
    final_url: str
    redirects: tuple               # (Hop, ...), in order
    status: int
    headers: tuple                 # header_subset of the final response
    content_sha256: str
    content_length: int
    retrieved_at: object           # aware datetime

    def __post_init__(self):
        if not isinstance(self.mode, FetchMode):
            raise DomainError('invalid_mode', 'provenance.mode')
        parse_url(self.requested_url, 'provenance.requested_url')
        parse_url(self.final_url, 'provenance.final_url')
        if not isinstance(self.redirects, tuple) or not all(isinstance(h, Hop) for h in self.redirects) or \
                len(self.redirects) > MAX_REDIRECTS:
            raise DomainError('invalid_redirects', 'provenance.redirects')
        chain = (self.requested_url,) + tuple(h.location for h in self.redirects)
        if tuple(h.url for h in self.redirects) != chain[:-1] or chain[-1] != self.final_url:
            raise DomainError('broken_redirect_chain', 'provenance.redirects')
        if self.status != 200:
            raise DomainError('invalid_status', 'provenance.status')
        if header_subset(self.headers) != self.headers:
            raise DomainError('headers_not_subset', 'provenance.headers')
        for _, value in self.headers:
            check_text(value, 'provenance.header', MAX_HEADER_VALUE)
        if not isinstance(self.content_sha256, str) or not HEX64.match(self.content_sha256):
            raise DomainError('invalid_content_hash', 'provenance.content_sha256')
        if not isinstance(self.content_length, int) or not 0 < self.content_length <= MAX_CONTENT:
            raise DomainError('invalid_content_length', 'provenance.content_length')
        check_aware(self.retrieved_at, 'provenance.retrieved_at')

    def matches(self, source):
        """This provenance describes exactly this registered source."""
        return (source.project_id, source.id, source.locator, source.final_locator, source.content_sha256,
                source.content_length, source.retrieved_at) == \
            (self.project_id, self.source_id, self.requested_url, self.final_url, self.content_sha256,
             self.content_length, self.retrieved_at) and source.origin is Origin.FETCHED


def provenance_of(*, project_id, source_id, mode, requested_url, hops, response, retrieved_at):
    return FetchProvenance(project_id, source_id, mode, requested_url, response.url, tuple(hops), response.status,
                           header_subset(response.headers), hashlib.sha256(response.body).hexdigest(),
                           len(response.body), retrieved_at)
