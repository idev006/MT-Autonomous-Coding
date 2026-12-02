"""Fetch transport port (WP-P04-04; blueprint §5 trusted fetcher; SEC-13). Implemented in P04 only by
`mtac.infrastructure.replay_transport.ReplayTransport` (offline, recorded exchanges). A live transport needs owner
decision 2 (WP-P04-08).

The port has one method, GET, and the transport never follows redirects: the core fetcher checks every target
before it asks for it. A transport returns at most `max_bytes + 1` body bytes, so an oversized body is detected
without reading it all. Errors are ContractError with stable reasons."""
from typing import Protocol, runtime_checkable


@runtime_checkable
class FetchTransportPort(Protocol):
    mode: object                   # mtac.domain.fetch.FetchMode

    def get(self, url, *, max_bytes, timeout_seconds): ...    # -> mtac.domain.fetch.Response
