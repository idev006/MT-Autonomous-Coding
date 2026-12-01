"""EngineHost: core-managed engine lifecycle (MT-CP §7; COM-023; blueprint §4.1).

- Only engine instances handed over by the composition root are registered (trusted installed code); duplicates and
  unsupported major versions are refused at registration (unknown major fails preflight).
- Start order is the topological order of declared dependencies, computed *before* anything is initialized: a
  missing dependency or a cycle is rejected with nothing started.
- Each `initialize`/`shutdown` runs with a bounded timeout. If one fails or times out during start, the engines
  already started are shut down in reverse order and the start is rejected.
- Stop shuts engines down in reverse start order; a failing engine is marked FAILED and the rest still stop.
Engines without ManagedLifecycle (pure describe/execute) go straight to READY.
Limitation: a timed-out Python call cannot be killed in-process; it is abandoned as FAILED. Engines that own OS
processes are stopped through the process-tree runner (WP-P03-08), not here.
"""
import threading

from mtac.ports.engine import (SERVICE_EDGES, EnginePort, ManagedLifecycle, ServiceState, check_transition)
from mtac.ports.messages import ContractError

S = ServiceState


def _bounded(fn, timeout_s):
    """Run fn() in a daemon thread; return None on success, else 'timeout' or 'error'."""
    outcome = {}

    def target():
        try:
            fn()
            outcome['ok'] = True
        except Exception:                                        # noqa: BLE001 - reported as a state, not leaked
            outcome['ok'] = False

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(timeout_s)
    if t.is_alive():
        return 'timeout'
    return None if outcome.get('ok') else 'error'


class EngineHost:
    def __init__(self, supported_majors=None, timeout_s=5.0):
        if not isinstance(timeout_s, (int, float)) or not 0 < timeout_s <= 300:
            raise ContractError('invalid_timeout', 'timeout_s')
        self._majors = dict(supported_majors or {})
        self._timeout = timeout_s
        self._engines, self._states, self._started = {}, {}, []
        self.failures = {}                                       # engine_id -> 'timeout' | 'error'

    def register(self, engine):
        if not isinstance(engine, EnginePort):
            raise ContractError('not_an_engine', 'engine')
        d = engine.describe()
        if d.engine_id in self._engines:
            raise ContractError('duplicate_engine', d.engine_id)
        allowed = self._majors.get(d.engine_id)
        if allowed is not None and d.major not in allowed:
            raise ContractError('unsupported_major_version', d.engine_id)
        self._engines[d.engine_id] = (engine, d)
        self._states[d.engine_id] = S.REGISTERED

    def order(self):
        """Deterministic topological order (Kahn, ties by id). Raises on a missing dependency or a cycle."""
        deps = {eid: set(d.dependencies) for eid, (_, d) in self._engines.items()}
        for eid, ds in deps.items():
            missing = ds - set(deps)
            if missing:
                raise ContractError('missing_dependency', eid)
        ready = sorted(e for e, ds in deps.items() if not ds)
        out = []
        while ready:
            e = ready.pop(0)
            out.append(e)
            for other in sorted(deps):
                if e in deps[other]:
                    deps[other].discard(e)
                    if not deps[other] and other not in out and other not in ready:
                        ready.append(other)
            ready.sort()
        if len(out) != len(deps):
            raise ContractError('dependency_cycle', ','.join(sorted(set(deps) - set(out))))
        return tuple(out)

    def _move(self, eid, target):
        self._states[eid] = check_transition(SERVICE_EDGES, self._states[eid], target)

    def start(self, ctx=None):
        order = self.order()                                     # cycle/missing rejected before any init
        for eid in order:
            engine, _ = self._engines[eid]
            self._move(eid, S.INITIALIZING)
            failure = _bounded(lambda: engine.initialize(ctx), self._timeout) \
                if isinstance(engine, ManagedLifecycle) else None
            if failure:
                self._move(eid, S.FAILED)
                self.failures[eid] = failure
                self.stop()                                      # roll back what already started
                raise ContractError('init_' + failure, eid)
            self._move(eid, S.READY)
            self._started.append(eid)
        return order

    def stop(self):
        """Reverse start order. Returns the ids stopped cleanly."""
        clean = []
        for eid in reversed(self._started):
            engine, _ = self._engines[eid]
            self._move(eid, S.DRAINING)
            failure = _bounded(engine.shutdown, self._timeout) if isinstance(engine, ManagedLifecycle) else None
            if failure:
                self._move(eid, S.FAILED)
                self.failures[eid] = 'shutdown_' + failure
            else:
                self._move(eid, S.STOPPED)
                clean.append(eid)
        self._started = []
        return tuple(clean)

    def state(self, engine_id):
        return self._states[engine_id]

    def engine(self, engine_id):
        """A READY engine (for the core's dispatch); anything else is refused."""
        if self._states.get(engine_id) is not S.READY:
            raise ContractError('engine_not_ready', engine_id)
        return self._engines[engine_id][0]
