"""Domain layer: pure, typed business rules (blueprint §3). Imports only the standard library and
mtac.domain; no filesystem, clock, environment, database, Qt or provider access. Time is passed in.
Every state change returns (new immutable entity, typed event); undeclared transitions are rejected and
agents never hold approval authority (specs/v060 global_guard)."""
