"""ApplicationPort: the single client entry (specs/v060/engine-boundaries.json `client_entry`). Desktop, CLI and
headless clients call the same facade; no client reaches the database, Git, providers or engines directly.

Synchronous by design decision (docs/roadmap/P03_PLAN.md): the blueprint's async signatures are illustrative;
UI clients talk over IPC and never block on these calls."""
from typing import Protocol, runtime_checkable

from mtac.ports.messages import Command, CommandResult, Query, QueryResult


@runtime_checkable
class ApplicationPort(Protocol):
    def dispatch(self, command: Command) -> CommandResult:
        """Validate, authorize and handle one command. A UI event is never authorization by itself."""

    def query(self, query: Query) -> QueryResult:
        """Read-only, bounded, scoped. No mutable reference escapes."""

    def events(self, caller, stream_id: str, after: int, limit: int) -> tuple:
        """Durable events with sequence > after, in order (at most `limit`); consumers detect gaps."""
