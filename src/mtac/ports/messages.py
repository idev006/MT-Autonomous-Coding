"""Application boundary messages (blueprint §4.1, MT-CP v1.0 §2–3): caller identity, commands, queries,
results, structured errors and events. Values are validated on construction and deeply immutable."""
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from types import MappingProxyType

from mtac.domain.common import DomainError, check_id, check_ref

TOPIC = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$')
UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')
ERROR_CODE = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$')
MAX_DEPTH = 32                       # MT-CP §2 bounded nesting
MAX_SAFE_INTEGER = 9007199254740991


class ContractError(DomainError):
    """A port contract was violated (stable reason code; never echoes values)."""


class RecordedRefusal(ContractError):
    """A request was refused *and* the refusal was recorded (a denial, a quarantine, a blocker) in the same
    transaction. The record must be kept: a caller holding the transaction commits it, then reports the refusal."""


def check_uuid(value, kind):
    if not isinstance(value, str) or not UUID.match(value):
        raise ContractError('invalid_uuid', kind)
    return value


def check_topic(value):
    if not isinstance(value, str) or len(value) > 128 or not TOPIC.match(value):
        raise ContractError('invalid_topic', 'topic')
    return value


def check_count(value, kind, minimum=0):
    if type(value) is not int or not minimum <= value <= MAX_SAFE_INTEGER:
        raise ContractError('invalid_integer', kind)
    return value


def check_optional_id(value, kind):
    return None if value is None else check_id(value, kind)


def check_utc(value, kind):
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ContractError('timestamp_not_utc', kind)
    return value


def freeze_json(value, kind='payload', depth=0):
    """Validate a JSON value (finite numbers, string keys, depth <= 32) and return a deeply immutable copy."""
    if depth > MAX_DEPTH:
        raise ContractError('too_deep', kind)
    if value is None or isinstance(value, (bool, str)):
        return value
    if type(value) is int:
        if abs(value) > MAX_SAFE_INTEGER:
            raise ContractError('integer_out_of_range', kind)
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ContractError('non_finite_number', kind)
        return value
    if isinstance(value, (dict, MappingProxyType)):
        if not all(isinstance(k, str) for k in value):
            raise ContractError('non_string_key', kind)
        return MappingProxyType({k: freeze_json(v, kind, depth + 1) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(freeze_json(v, kind, depth + 1) for v in value)
    raise ContractError('not_json', kind)


def thaw_json(value):
    """Plain dict/list copy of a frozen JSON value (for serialization)."""
    if isinstance(value, MappingProxyType):
        return {k: thaw_json(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [thaw_json(v) for v in value]
    return value


def _object(value, kind):
    frozen = freeze_json(value, kind)
    if not isinstance(frozen, MappingProxyType):
        raise ContractError('payload_not_object', kind)
    return frozen


class MessageType(Enum):
    COMMAND = 'COMMAND'
    QUERY = 'QUERY'
    RESPONSE = 'RESPONSE'
    EVENT = 'EVENT'
    ERROR = 'ERROR'
    HEARTBEAT = 'HEARTBEAT'
    CONTROL = 'CONTROL'


class ResultStatus(Enum):
    ACCEPTED = 'ACCEPTED'        # durable receipt, not work completed
    SUCCEEDED = 'SUCCEEDED'
    REJECTED = 'REJECTED'
    FAILED = 'FAILED'
    UNKNOWN = 'UNKNOWN'          # outcome must be reconciled, never blindly replayed


class ErrorClass(Enum):          # blueprint §4.1: retryable, blocked, policy-denied, fatal
    RETRYABLE = 'RETRYABLE'
    BLOCKED = 'BLOCKED'
    POLICY_DENIED = 'POLICY_DENIED'
    FATAL = 'FATAL'


DETAIL_SUBJECT = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.:/@>#-]{0,199}$')   # ids, node and edge names; never text
DETAIL_REASON = re.compile(r'^[a-z][a-z0-9_]{0,63}$')
MAX_DETAILS = 100


@dataclass(frozen=True)
class ErrorInfo:
    code: str
    error_class: ErrorClass
    safe_message: str            # localizable human text; never a stack trace, path or credential
    details: tuple = ()          # optional (subject, reason) pairs: what blocks a record or gate, ids and codes only

    def __post_init__(self):
        if not isinstance(self.code, str) or len(self.code) > 128 or not ERROR_CODE.match(self.code):
            raise ContractError('invalid_error_code', 'error.code')
        if not isinstance(self.error_class, ErrorClass):
            raise ContractError('invalid_error_class', 'error.error_class')
        if not isinstance(self.safe_message, str) or not self.safe_message.strip() or len(self.safe_message) > 500 \
                or any(c in self.safe_message for c in '\r\n'):
            raise ContractError('invalid_safe_message', 'error.safe_message')
        if not isinstance(self.details, tuple) or len(self.details) > MAX_DETAILS or not all(
                isinstance(d, tuple) and len(d) == 2 and isinstance(d[0], str) and isinstance(d[1], str)
                and DETAIL_SUBJECT.match(d[0]) and DETAIL_REASON.match(d[1]) for d in self.details):
            raise ContractError('invalid_error_details', 'error.details')

    @property
    def retryable(self):
        return self.error_class is ErrorClass.RETRYABLE


class Role(Enum):
    """Authorities from the MT-CP topic catalog. Assigned by the authenticated boundary, never self-declared."""
    OPERATOR = 'operator'
    APPROVER = 'approver'
    SCOPED_READER = 'scoped_reader'
    STATE_MANAGER = 'state_manager'
    POLICY_GOVERNOR = 'policy_governor'
    TRUSTED_CAPTURE = 'trusted_capture'
    TRUSTED_VERIFIER = 'trusted_verifier'
    GATEWAY = 'gateway'
    SECURITY_GOVERNOR = 'security_governor'
    PUBLISHER = 'publisher'
    AGENT = 'agent'              # untrusted: may only propose


@dataclass(frozen=True)
class Caller:
    """Identity as established by the transport/OS boundary (MT-CP §6). `source` fields in messages are
    diagnostic only; authorization always uses this object."""
    principal: str
    roles: frozenset
    projects: frozenset          # project scope; empty means no project access

    def __post_init__(self):
        check_ref(self.principal, 'caller.principal')
        if not isinstance(self.roles, frozenset) or not self.roles or \
                not all(isinstance(r, Role) for r in self.roles):
            raise ContractError('invalid_roles', 'caller.roles')
        if Role.AGENT in self.roles and len(self.roles) > 1:
            raise ContractError('agent_cannot_hold_trusted_role', 'caller.roles')
        if not isinstance(self.projects, frozenset):
            raise ContractError('invalid_project_scope', 'caller.projects')
        for p in self.projects:
            check_id(p, 'caller.projects')

    def has(self, role):
        return role in self.roles

    def may_access(self, project_id):
        return project_id in self.projects


def _check_caller(caller):
    if not isinstance(caller, Caller):
        raise ContractError('caller_required', 'caller')


@dataclass(frozen=True)
class Command:
    topic: str
    schema_version: int
    command_id: str
    correlation_id: str
    caller: Caller
    project_id: str
    payload: object
    expected_revision: int = None    # required for mutable aggregates (checked by the handler's topic schema)
    idempotency_key: str = None      # required for effects
    run_id: str = None               # envelope scope when the topic requires it

    def __post_init__(self):
        check_topic(self.topic)
        check_count(self.schema_version, 'schema_version', 1)
        check_uuid(self.command_id, 'command_id')
        check_uuid(self.correlation_id, 'correlation_id')
        _check_caller(self.caller)
        check_optional_id(self.project_id, 'project_id')
        object.__setattr__(self, 'payload', _object(self.payload, 'command.payload'))
        if self.expected_revision is not None:
            check_count(self.expected_revision, 'expected_revision')
        if self.idempotency_key is not None and (not isinstance(self.idempotency_key, str)
                                                 or not 1 <= len(self.idempotency_key) <= 128):
            raise ContractError('invalid_idempotency_key', 'idempotency_key')
        check_optional_id(self.run_id, 'run_id')


@dataclass(frozen=True)
class Query:
    topic: str
    schema_version: int
    query_id: str
    correlation_id: str
    caller: Caller
    project_id: str
    payload: object
    run_id: str = None

    def __post_init__(self):
        check_topic(self.topic)
        check_count(self.schema_version, 'schema_version', 1)
        check_uuid(self.query_id, 'query_id')
        check_uuid(self.correlation_id, 'correlation_id')
        _check_caller(self.caller)
        check_optional_id(self.project_id, 'project_id')
        check_optional_id(self.run_id, 'run_id')
        object.__setattr__(self, 'payload', _object(self.payload, 'query.payload'))


def _check_result(status, error, result, allowed):
    if status not in allowed:
        raise ContractError('invalid_status', 'status')
    if status in (ResultStatus.REJECTED, ResultStatus.FAILED):
        if not isinstance(error, ErrorInfo):
            raise ContractError('error_required', 'error')
        if result is not None:
            raise ContractError('result_with_error', 'result')
    elif status in (ResultStatus.ACCEPTED, ResultStatus.SUCCEEDED) and error is not None:
        raise ContractError('error_on_success', 'error')
    elif error is not None and not isinstance(error, ErrorInfo):
        raise ContractError('invalid_error', 'error')


@dataclass(frozen=True)
class CommandResult:
    request_id: str
    correlation_id: str
    status: ResultStatus
    result: object = None
    error: ErrorInfo = None
    receipt_id: str = None           # durable receipt reference (ACCEPTED/SUCCEEDED and idempotent repeats)

    def __post_init__(self):
        check_uuid(self.request_id, 'request_id')
        check_uuid(self.correlation_id, 'correlation_id')
        _check_result(self.status, self.error, self.result, set(ResultStatus))
        if self.result is not None:
            object.__setattr__(self, 'result', _object(self.result, 'result'))
        if self.receipt_id is not None:
            check_ref(self.receipt_id, 'receipt_id')


@dataclass(frozen=True)
class QueryResult:
    request_id: str
    correlation_id: str
    status: ResultStatus
    result: object = None
    error: ErrorInfo = None
    as_of_sequence: int = None
    revision: int = None

    def __post_init__(self):
        check_uuid(self.request_id, 'request_id')
        check_uuid(self.correlation_id, 'correlation_id')
        _check_result(self.status, self.error, self.result,
                      {ResultStatus.SUCCEEDED, ResultStatus.REJECTED, ResultStatus.FAILED})
        if self.result is not None:
            object.__setattr__(self, 'result', _object(self.result, 'result'))
        for name in ('as_of_sequence', 'revision'):
            if getattr(self, name) is not None:
                check_count(getattr(self, name), name)


@dataclass(frozen=True)
class Event:
    topic: str
    schema_version: int
    event_id: str
    source: str                      # diagnostic; authority comes from the publisher's Caller
    correlation_id: str
    causation_id: str
    timestamp: datetime
    payload: object
    project_id: str = None
    run_id: str = None
    task_id: str = None
    attempt_id: str = None
    stream_id: str = None
    sequence: int = None             # durable events only

    def __post_init__(self):
        check_topic(self.topic)
        check_count(self.schema_version, 'schema_version', 1)
        check_uuid(self.event_id, 'event_id')
        check_ref(self.source, 'source')
        check_uuid(self.correlation_id, 'correlation_id')
        if self.causation_id is not None:
            check_uuid(self.causation_id, 'causation_id')
        check_utc(self.timestamp, 'timestamp')
        for name in ('project_id', 'run_id', 'task_id', 'attempt_id'):
            check_optional_id(getattr(self, name), name)
        object.__setattr__(self, 'payload', _object(self.payload, 'event.payload'))
        if (self.sequence is None) != (self.stream_id is None):
            raise ContractError('durable_event_needs_stream_and_sequence', 'sequence')
        if self.sequence is not None:
            check_count(self.sequence, 'sequence', 1)
            check_ref(self.stream_id, 'stream_id')

    @property
    def durable(self):
        return self.sequence is not None
