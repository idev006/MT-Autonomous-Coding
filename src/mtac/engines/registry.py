"""The single list of engine factories (TD-005 item 5). Only the composition root (`mtac.bootstrap`) reads it.

Each entry names the engine factory, the runtime role that may call it, and the operations that role may call on it.
Adding an engine means adding one entry here; the core's EngineHost receives the role allowlist from bootstrap.
"""
from dataclasses import dataclass
from typing import Callable

from mtac.engines.engineering import OPERATION as ENGINEERING_IMPLEMENT, EngineeringEngine
from mtac.ports.engine import RuntimeRole


@dataclass(frozen=True)
class EngineEntry:
    engine_id: str
    factory: Callable
    role: RuntimeRole
    operations: frozenset


ENGINES = (
    EngineEntry('engineering', EngineeringEngine, RuntimeRole.DEVELOPER, frozenset({ENGINEERING_IMPLEMENT})),
)


def role_operations(entries=ENGINES):
    """{RuntimeRole: frozenset of operations} for EngineHost."""
    table = {}
    for e in entries:
        table[e.role] = table.get(e.role, frozenset()) | e.operations
    return table
