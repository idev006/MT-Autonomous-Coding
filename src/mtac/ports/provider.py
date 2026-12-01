"""Universal AI Gateway contracts (blueprint §4.4, AES-010): provider descriptor with explicit capability support,
request, normalized events and result with an honest usage status.

Rules carried here: UNKNOWN capability is not SUPPORTED (AI-03); RESTRICTED data never goes to an external
provider by default (§8); paid spend is off unless explicitly allowed, and unknown cost is never zero (AI-06);
quota exhaustion is a typed outcome, not a retry (AI-05). Provider text is an untrusted proposal.
"""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from types import MappingProxyType
from typing import Protocol, runtime_checkable

from mtac.domain.common import canonical_hash, check_id, check_ref, check_text
from mtac.ports.engine import HealthStatus
from mtac.ports.messages import ContractError, ErrorInfo, check_count, freeze_json


class Capability(Enum):
    TEXT_GENERATION = 'text_generation'
    STRUCTURED_OUTPUT = 'structured_output'
    CODING_AGENT = 'coding_agent'
    TOOL_CALLING = 'tool_calling'
    VISION = 'vision'
    EMBEDDING = 'embedding'
    SESSION = 'session'
    USAGE = 'usage'
    CANCELLATION = 'cancellation'
    SANDBOX = 'sandbox'
    RESUME = 'resume'


class Support(Enum):
    SUPPORTED = 'SUPPORTED'
    UNSUPPORTED = 'UNSUPPORTED'
    UNKNOWN = 'UNKNOWN'          # never treated as supported


@dataclass(frozen=True)
class ProviderDescriptor:
    provider_id: str
    version: str                 # observed provider/CLI version string
    auth_mode: str
    models: tuple                # discovered, allowed model ids (no hard-coded availability)
    capabilities: object         # {Capability: Support}; missing capabilities are UNKNOWN

    def __post_init__(self):
        check_id(self.provider_id, 'provider_id')
        check_ref(self.version, 'version')
        check_ref(self.auth_mode, 'auth_mode')
        if not isinstance(self.models, tuple):
            raise ContractError('models_not_tuple', 'models')
        for m in self.models:
            check_ref(m, 'models')
        if not isinstance(self.capabilities, (dict, MappingProxyType)) or not all(
                isinstance(k, Capability) and isinstance(v, Support) for k, v in self.capabilities.items()):
            raise ContractError('invalid_capabilities', 'capabilities')
        full = {c: self.capabilities.get(c, Support.UNKNOWN) for c in Capability}
        object.__setattr__(self, 'capabilities', MappingProxyType(full))

    def support(self, capability):
        return self.capabilities[capability]

    def supports(self, capability):
        return self.capabilities[capability] is Support.SUPPORTED


def capabilities_hash(descriptor):
    """Canonical hash of the full capability map (a frozen run contract binds it; any change is detected)."""
    return canonical_hash({c.value: s.value for c, s in sorted(descriptor.capabilities.items(),
                                                                key=lambda kv: kv[0].value)})


def require_capabilities(descriptor, needed):
    """AI-03: refuse a request needing a capability that is UNSUPPORTED or UNKNOWN (fail closed)."""
    for cap in sorted(needed, key=lambda c: c.value):
        s = descriptor.support(cap)
        if s is Support.UNSUPPORTED:
            raise ContractError('capability_unsupported', cap.value)
        if s is Support.UNKNOWN:
            raise ContractError('capability_unknown', cap.value)


class DataClass(Enum):
    PUBLIC = 'PUBLIC'
    INTERNAL = 'INTERNAL'
    CONFIDENTIAL = 'CONFIDENTIAL'
    RESTRICTED = 'RESTRICTED'    # external provider denied by default


@dataclass(frozen=True)
class Budget:
    max_runtime_seconds: int
    max_attempts: int = 3
    paid_spend_allowed: bool = False     # no paid fallback; unknown cost is never zero

    def __post_init__(self):
        check_count(self.max_runtime_seconds, 'max_runtime_seconds', 1)
        check_count(self.max_attempts, 'max_attempts', 1)
        if type(self.paid_spend_allowed) is not bool:
            raise ContractError('invalid_flag', 'paid_spend_allowed')


@dataclass(frozen=True)
class ProviderRequest:
    request_id: str
    task: str
    permitted_tools: tuple
    deadline: datetime
    data_classification: DataClass
    budget: Budget
    model_preference: str = None
    output_schema: object = None         # optional JSON schema for structured output

    def __post_init__(self):
        check_ref(self.request_id, 'request_id')
        check_text(self.task, 'task', 100000)
        if not isinstance(self.permitted_tools, tuple):
            raise ContractError('tools_not_tuple', 'permitted_tools')
        for t in self.permitted_tools:
            check_ref(t, 'permitted_tools')
        if not isinstance(self.deadline, datetime) or self.deadline.tzinfo is None:
            raise ContractError('naive_or_missing_time', 'deadline')
        if not isinstance(self.data_classification, DataClass):
            raise ContractError('invalid_data_classification', 'data_classification')
        if self.data_classification is DataClass.RESTRICTED:
            raise ContractError('restricted_data_denied', 'data_classification')
        if not isinstance(self.budget, Budget):
            raise ContractError('budget_required', 'budget')
        if self.model_preference is not None:
            check_ref(self.model_preference, 'model_preference')
        if self.output_schema is not None:
            object.__setattr__(self, 'output_schema', freeze_json(self.output_schema, 'output_schema'))


class ProviderEventType(Enum):
    STARTED = 'STARTED'
    MESSAGE = 'MESSAGE'
    TOOL_CALL = 'TOOL_CALL'
    FILE_CHANGE = 'FILE_CHANGE'
    USAGE = 'USAGE'
    ERROR = 'ERROR'
    COMPLETED = 'COMPLETED'
    FAILED = 'FAILED'
    UNMAPPED = 'UNMAPPED'        # a raw provider event we do not model; kept by reference, not dropped


@dataclass(frozen=True)
class ProviderEvent:
    session_id: str
    sequence: int
    type: ProviderEventType
    payload: object
    raw_ref: str = None          # sanitized raw evidence reference

    def __post_init__(self):
        check_ref(self.session_id, 'session_id')
        check_count(self.sequence, 'sequence', 1)
        if not isinstance(self.type, ProviderEventType):
            raise ContractError('invalid_event_type', 'type')
        frozen = freeze_json(self.payload, 'event.payload')
        if not isinstance(frozen, MappingProxyType):
            raise ContractError('payload_not_object', 'event.payload')
        object.__setattr__(self, 'payload', frozen)
        if self.raw_ref is not None:
            check_ref(self.raw_ref, 'raw_ref')


class UsageStatus(Enum):
    VERIFIED = 'VERIFIED'
    ESTIMATED = 'ESTIMATED'
    UNKNOWN = 'UNKNOWN'
    EXHAUSTED = 'EXHAUSTED'


class ProviderStatus(Enum):
    COMPLETED = 'COMPLETED'          # the provider finished; candidate is unverified
    FAILED = 'FAILED'
    CANCELLED = 'CANCELLED'
    TIMED_OUT = 'TIMED_OUT'
    AUTH_FAILED = 'AUTH_FAILED'      # stop on the first 401 (G01 constraint)
    QUOTA_EXHAUSTED = 'QUOTA_EXHAUSTED'


@dataclass(frozen=True)
class ProviderResult:
    session_id: str
    status: ProviderStatus
    usage_status: UsageStatus
    candidate_refs: tuple = ()
    usage: object = None             # measured counters when VERIFIED/ESTIMATED
    error: ErrorInfo = None

    def __post_init__(self):
        check_ref(self.session_id, 'session_id')
        if not isinstance(self.status, ProviderStatus):
            raise ContractError('invalid_status', 'status')
        if not isinstance(self.usage_status, UsageStatus):
            raise ContractError('invalid_usage_status', 'usage_status')
        if not isinstance(self.candidate_refs, tuple):
            raise ContractError('refs_not_tuple', 'candidate_refs')
        for r in self.candidate_refs:
            check_ref(r, 'candidate_refs')
        if self.usage is not None:
            if self.usage_status not in (UsageStatus.VERIFIED, UsageStatus.ESTIMATED):
                raise ContractError('usage_without_measurement', 'usage')
            object.__setattr__(self, 'usage', freeze_json(self.usage, 'usage'))
        if (self.status is ProviderStatus.QUOTA_EXHAUSTED) != (self.usage_status is UsageStatus.EXHAUSTED):
            raise ContractError('quota_status_mismatch', 'usage_status')
        if self.status is ProviderStatus.COMPLETED:
            if self.error is not None:
                raise ContractError('error_on_success', 'error')
        elif not isinstance(self.error, ErrorInfo):
            raise ContractError('error_required', 'error')

    @property
    def stop_run(self):
        """Outcomes that end the run safely instead of retrying (auth invalid, quota exhausted)."""
        return self.status in (ProviderStatus.AUTH_FAILED, ProviderStatus.QUOTA_EXHAUSTED)


@runtime_checkable
class ProviderPort(Protocol):
    def describe(self) -> ProviderDescriptor: ...

    def health_check(self) -> HealthStatus: ...

    def start(self, request: ProviderRequest, workspace) -> str: ...

    def events(self, session_id: str, after: int) -> tuple: ...

    def wait(self, session_id: str, timeout_s: float) -> bool:
        """True once the session has finished (result available)."""

    def cancel(self, session_id: str) -> None: ...

    def result(self, session_id: str) -> ProviderResult: ...
