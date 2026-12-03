"""Trusted fetcher (WP-P04-04; blueprint §5 Research "trusted fetcher (scoped egress)"; SEC-13; ADV-05).

The only path by which MTAC retrieves a web source. Agents and AI providers never fetch: they can at most propose
a URL, which comes here as untrusted text.

- **Transport:** offline replay only. A transport whose mode is not REPLAY is refused (`live_fetch_not_approved`);
  live egress needs owner decision 2 (WP-P04-08).
- **Each hop** is checked before it is requested (`domain.fetch.check_target`): the outbound check (protected
  values, secrets, local paths, e-mail, https, no credentials, port 443, a host name) and the project allowlist.
  The fetcher follows redirects itself, so a redirect to a host off the allowlist, to http, or to a URL carrying a
  protected value is refused before it is requested. A refused target is recorded as a URL denial, by its hash, and
  refused as a `RecordedRefusal` (a caller holding the transaction keeps the denial).
- **Final response:** status 200, an allowed content type, bounded size, a matching Content-Length, no encoding.
- **Registration:** the source is registered with `research.register_source` (origin FETCHED). Its class comes
  from the host of the final URL in the project's source rules, never from the content or a claim. The source, its
  content and its fetch provenance are stored together in one transaction.
"""
import hashlib

from mtac.domain.common import DomainError, check_id
from mtac.domain.fetch import (REDIRECT_STATUSES, FetchMode, FetchPolicy, Hop, Response, check_response,
                               check_target, provenance_of, redirect_target)
from mtac.domain.research import Origin, SourceRules, register_source
from mtac.domain.untrusted import Channel, denial_of
from mtac.ports.messages import ContractError, RecordedRefusal


class TrustedFetcher:
    def __init__(self, transport, research, clock):
        if getattr(transport, 'mode', None) is not FetchMode.REPLAY:
            raise ContractError('live_fetch_not_approved', 'transport')     # owner decision 2 (WP-P04-08)
        self._transport, self._research, self._clock = transport, research, clock

    def fetch(self, *, project_id, question_id, source_id, url, policy, rules, protected=(), license='UNKNOWN',
              version=None, tx=None):
        """Fetch `url` under `policy` and register it as a source of the question. Returns (source, provenance)."""
        if not isinstance(policy, FetchPolicy):
            raise ContractError('policy_required', 'policy')
        if not isinstance(rules, SourceRules):
            raise ContractError('rules_required', 'rules')
        check_id(source_id, 'source_id')
        retrieved_at = self._clock()
        current, hops, seen = url, [], {url}
        self._screen(current, policy, protected, project_id, question_id, source_id, tx)
        while True:
            resp = self._transport.get(current, max_bytes=policy.max_bytes, timeout_seconds=policy.timeout_seconds)
            if not isinstance(resp, Response) or resp.url != current:
                raise ContractError('transport_response_mismatch', 'transport')
            if resp.status not in REDIRECT_STATUSES:
                break
            try:
                target = redirect_target(current, resp.header('location'))
            except DomainError as exc:
                raise ContractError(exc.reason, exc.subject) from None
            if len(hops) >= policy.max_redirects:
                raise ContractError('too_many_redirects', 'redirect')
            if target in seen:
                raise ContractError('redirect_loop', 'redirect')
            self._screen(target, policy, protected, project_id, question_id, source_id, tx)
            hops.append(Hop(current, resp.status, target))
            seen.add(target)
            current = target
        try:
            check_response(resp, policy)
            source = register_source(project_id=project_id, source_id=source_id, question_id=question_id,
                                     origin=Origin.FETCHED, locator=url, final_locator=current,
                                     retrieved_at=retrieved_at, content=resp.body, rules=rules, now=self._clock(),
                                     license=license, version=version)
            prov = provenance_of(project_id=project_id, source_id=source_id, mode=self._transport.mode,
                                 requested_url=url, hops=hops, response=resp, retrieved_at=retrieved_at)
        except DomainError as exc:
            raise ContractError(exc.reason, exc.subject) from None
        self._research.add_fetched_source(source, resp.body, prov, tx=tx)
        return source, prov

    def _screen(self, target, policy, protected, project_id, question_id, source_id, tx):
        """Check a URL before it is requested; a refusal is recorded (hash only) and raised."""
        try:
            check_target(target, policy, protected)
        except DomainError as exc:
            denial_id = 'url-' + hashlib.sha256(('%s\n%s' % (source_id, target)).encode('utf-8')).hexdigest()[:32]
            try:
                self._research.add_denial(denial_of(exc, project_id=project_id, denial_id=denial_id,
                                                    question_id=question_id, channel=Channel.URL,
                                                    text=target if isinstance(target, str) else repr(target),
                                                    at=self._clock()), tx=tx)
            except ContractError as rec:
                if rec.reason != 'duplicate_denial':             # the same refusal, retried: already recorded
                    raise
            raise RecordedRefusal(exc.reason, exc.subject) from None
