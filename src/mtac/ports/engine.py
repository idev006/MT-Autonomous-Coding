"""EnginePort and its optional capability ports (blueprint §4.1, MT-CP §7, specs/v060/engine-boundaries.json).

An engine describes itself and executes one request in a context the core gives it. It returns proposals,
artifact and evidence references; it never accepts, approves or passes a gate (EngineResult has no such field).
Lifecycle, cancellation and health are separate optional ports, not compulsory methods.
"""
import re
import threading
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from types import MappingProxyType
from typing import Callable, Protocol, runtime_checkable

from mtac.domain.common import HEX64, check_id, check_ref
from mtac.ports.messages import ContractError, ErrorInfo, check_count, check_uuid, freeze_json

SEMVER = re.compile(r'^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$')
OPERATION = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$')


@dataclass(frozen=True)
class EngineDescriptor:
    engine_id: str
    version: str                     # semantic version; unknown major fails preflight
    operations: object               # {operation name: schema version}
    dependencies: tuple = ()         # engine ids that must be READY first
    required_capabilities: frozenset = frozenset()

    def __post_init__(self):
        check_id(self.engine_id, 'engine_id')
        if not isinstance(self.version, str) or not SEMVER.match(self.version):
            raise ContractError('invalid_version', 'version')
        if not isinstance(self.operations, (dict, MappingProxyType)) or not self.operations:
            raise ContractError('no_operations', 'operations')
        for name, ver in self.operations.items():
            if not isinstance(name, str) or not OPERATION.match(name):
                raise ContractError('invalid_operation', 'operations')
            check_count(ver, 'operations.schema_version', 1)
        object.__setattr__(self, 'operations', MappingProxyType(dict(self.operations)))
        if not isinstance(self.dependencies, tuple) or len(set(self.dependencies)) != len(self.dependencies):
            raise ContractError('invalid_dependencies', 'dependencies')
        for d in self.dependencies:
            check_id(d, 'dependencies')
        if self.engine_id in self.dependencies:
            raise ContractError('self_dependency', 'dependencies')
        if not isinstance(self.required_capabilities, frozenset):
            raise ContractError('invalid_capabilities', 'required_capabilities')
        for c in self.required_capabilities:
            check_ref(c, 'required_capabilities')

    @property
    def major(self):
        return int(self.version.split('.')[0])


class RuntimeRole(Enum):
    """The five runtime role groups of ROLE_CONTRACTS (DOC-008); distinct from the authority enum
    `ports.messages.Role` (TD-005 R12)."""
    DISCOVERY = 'DISCOVERY'
    RESEARCH = 'RESEARCH'
    PLANNER_ARCHITECT = 'PLANNER_ARCHITECT'
    DEVELOPER = 'DEVELOPER'
    REVIEWER = 'REVIEWER'


# ROLE-01 (TD-005 item 3): the context ports each role may receive. Developer: the pre-bound provider run only.
# Reviewer: read-only candidate access. Discovery, Research and Planner/Architect: no AI port in P06 (A-2, S-2).
# Immutable: no role can change its own permissions.
ROLE_PORTS = MappingProxyType({
    RuntimeRole.DISCOVERY: frozenset(), RuntimeRole.RESEARCH: frozenset(),
    RuntimeRole.PLANNER_ARCHITECT: frozenset(), RuntimeRole.DEVELOPER: frozenset({'gateway.run'}),
    RuntimeRole.REVIEWER: frozenset({'candidate.read'}),
})


class CancellationToken:
    """Cooperative cancellation signal passed in the context. Cancelling only *requests* a stop; the core
    verifies actual process-tree termination separately (MT-CP §7)."""

    def __init__(self):
        self._event = threading.Event()
        self._reason = None
        self._lock = threading.Lock()

    def cancel(self, reason):
        check_ref(reason, 'cancel.reason')
        with self._lock:
            if self._reason is None:
                self._reason = reason
            self._event.set()

    @property
    def cancelled(self):
        return self._event.is_set()

    @property
    def reason(self):
        return self._reason

    def wait(self, timeout_s):
        return self._event.wait(timeout_s)

    def raise_if_cancelled(self):
        if self.cancelled:
            raise ContractError('cancelled', self._reason)


@dataclass(frozen=True)
class ExecutionContext:
    """Everything an engine may use: frozen contract/config hashes, scope, deadline, cancellation and a scoped
    reporter. No service locator, no raw credentials, no global state."""
    project_id: str
    run_id: str
    correlation_id: str
    contract_hash: str
    config_hash: str
    deadline: datetime
    token: CancellationToken
    report: Callable = None          # scoped event reporter supplied by the core (topic allowlist enforced there)
    ports: object = MappingProxyType({})   # role-scoped ports (TD-005 item 2): {port name: callable}, read-only

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        check_id(self.run_id, 'run_id')
        check_uuid(self.correlation_id, 'correlation_id')
        for name in ('contract_hash', 'config_hash'):
            if not isinstance(getattr(self, name), str) or not HEX64.match(getattr(self, name)):
                raise ContractError('invalid_hash', name)
        if not isinstance(self.deadline, datetime) or self.deadline.tzinfo is None:
            raise ContractError('naive_or_missing_time', 'deadline')
        if not isinstance(self.token, CancellationToken):
            raise ContractError('token_required', 'token')
        if self.report is not None and not callable(self.report):
            raise ContractError('invalid_reporter', 'report')
        if not isinstance(self.ports, (dict, MappingProxyType)) or \
                not all(isinstance(k, str) and OPERATION.match(k) and callable(v) for k, v in self.ports.items()):
            raise ContractError('invalid_ports', 'ports')
        object.__setattr__(self, 'ports', MappingProxyType(dict(self.ports)))


@dataclass(frozen=True)
class EngineRequest:
    execution_id: str
    operation: str
    schema_version: int
    payload: object
    role: RuntimeRole                # required, no default (TD-005 R11)

    def __post_init__(self):
        check_ref(self.execution_id, 'execution_id')
        if not isinstance(self.role, RuntimeRole):
            raise ContractError('invalid_role', 'role')
        if not isinstance(self.operation, str) or not OPERATION.match(self.operation):
            raise ContractError('invalid_operation', 'operation')
        check_count(self.schema_version, 'schema_version', 1)
        frozen = freeze_json(self.payload, 'request.payload')
        if not isinstance(frozen, MappingProxyType):
            raise ContractError('payload_not_object', 'request.payload')
        object.__setattr__(self, 'payload', frozen)


class EngineOutcome(Enum):
    SUCCEEDED = 'SUCCEEDED'          # the engine finished; its output is still only a proposal
    FAILED = 'FAILED'
    CANCELLED = 'CANCELLED'


@dataclass(frozen=True)
class EngineResult:
    execution_id: str
    outcome: EngineOutcome
    proposals: tuple = ()            # typed proposals (frozen JSON objects) for the core to validate
    artifact_refs: tuple = ()
    evidence_refs: tuple = ()
    diagnostics: tuple = ()
    error: ErrorInfo = None

    def __post_init__(self):
        check_ref(self.execution_id, 'execution_id')
        if not isinstance(self.outcome, EngineOutcome):
            raise ContractError('invalid_outcome', 'outcome')
        props = freeze_json(self.proposals, 'proposals')
        if not isinstance(props, tuple) or not all(isinstance(p, MappingProxyType) for p in props):
            raise ContractError('proposals_not_objects', 'proposals')
        object.__setattr__(self, 'proposals', props)
        for name in ('artifact_refs', 'evidence_refs'):
            refs = getattr(self, name)
            if not isinstance(refs, tuple):
                raise ContractError('refs_not_tuple', name)
            for r in refs:
                check_ref(r, name)
        if not isinstance(self.diagnostics, tuple) or not all(isinstance(d, str) and len(d) <= 2000
                                                               for d in self.diagnostics):
            raise ContractError('invalid_diagnostics', 'diagnostics')
        if self.outcome is EngineOutcome.SUCCEEDED and self.error is not None:
            raise ContractError('error_on_success', 'error')
        if self.outcome is not EngineOutcome.SUCCEEDED and not isinstance(self.error, ErrorInfo):
            raise ContractError('error_required', 'error')


@runtime_checkable
class EnginePort(Protocol):
    def describe(self) -> EngineDescriptor: ...

    def execute(self, request: EngineRequest, ctx: ExecutionContext) -> EngineResult: ...


@runtime_checkable
class ManagedLifecycle(Protocol):
    def initialize(self, ctx) -> None: ...

    def shutdown(self) -> None: ...


@runtime_checkable
class CancellableExecution(Protocol):
    def cancel(self, execution_id: str) -> None: ...


class HealthStatus(Enum):
    READY = 'READY'
    DEGRADED = 'DEGRADED'
    UNAVAILABLE = 'UNAVAILABLE'
    UNKNOWN = 'UNKNOWN'


@runtime_checkable
class HealthProvider(Protocol):
    def health_check(self) -> HealthStatus: ...


def check_role_ports(role, ports):
    """ROLE-01: a context may hold only the ports its role allows."""
    extra = set(ports) - ROLE_PORTS[role]
    if extra:
        raise ContractError('port_not_allowed_for_role', sorted(extra)[0])


def check_request_supported(descriptor, request):
    """Preflight: the operation must be declared with exactly this schema version (no implicit up/downgrade)."""
    if request.operation not in descriptor.operations:
        raise ContractError('unsupported_operation', 'operation')
    if descriptor.operations[request.operation] != request.schema_version:
        raise ContractError('unsupported_schema_version', 'schema_version')


# --- lifecycles (MT-CP §7); service and execution lifecycles are separate from Task ACCEPTED -----------------
class ServiceState(Enum):
    REGISTERED = 'REGISTERED'
    INITIALIZING = 'INITIALIZING'
    READY = 'READY'
    DRAINING = 'DRAINING'
    STOPPED = 'STOPPED'
    FAILED = 'FAILED'
    RECOVERING = 'RECOVERING'


S = ServiceState
SERVICE_EDGES = frozenset({
    (S.REGISTERED, S.INITIALIZING), (S.INITIALIZING, S.READY), (S.INITIALIZING, S.FAILED),
    (S.READY, S.DRAINING), (S.READY, S.FAILED), (S.DRAINING, S.STOPPED), (S.DRAINING, S.FAILED),
    (S.FAILED, S.RECOVERING), (S.FAILED, S.STOPPED), (S.RECOVERING, S.READY), (S.RECOVERING, S.STOPPED),
    (S.RECOVERING, S.FAILED), (S.REGISTERED, S.STOPPED),
})


class ExecutionState(Enum):
    QUEUED = 'QUEUED'
    RUNNING = 'RUNNING'
    CANCELLING = 'CANCELLING'
    CANCELLED = 'CANCELLED'
    SUCCEEDED = 'SUCCEEDED'
    FAILED = 'FAILED'


X = ExecutionState
EXECUTION_EDGES = frozenset({
    (X.QUEUED, X.RUNNING), (X.QUEUED, X.CANCELLED), (X.RUNNING, X.CANCELLING), (X.RUNNING, X.SUCCEEDED),
    (X.RUNNING, X.FAILED), (X.CANCELLING, X.CANCELLED), (X.CANCELLING, X.FAILED),
})
TERMINAL = frozenset({S.STOPPED, X.CANCELLED, X.SUCCEEDED, X.FAILED})


def check_transition(edges, current, target):
    if (current, target) not in edges:
        raise ContractError('illegal_transition', '%s->%s' % (current.value, target.value))
    return target
