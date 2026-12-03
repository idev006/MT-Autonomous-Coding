"""Frozen Run Contract (blueprint §7; MAC-002 TRACE-01 frozen baseline).

A run executes against one immutable contract binding: the exact approved requirement versions and content
hashes, the intent/SSOT hashes, the approved policy and acceptance manifests, the exact base commit, the provider
and its capabilities, the configuration revision and hash, budgets, worker and attempt limits, permitted actions,
approval references and publication scope, with auto_merge=false and production_deploy=false. Missing mandatory
data is rejected. Serialization is canonical and its hash scheme is versioned. A hash alone is not trust: the
contract is usable only when the trusted store holds it as approved (see the store's approved_contract).
`ssot_hash`, `policy_manifest_hash` and `acceptance_manifest_hash` are the hashes of the approved SSOT, POLICY and
ACCEPTANCE manifests (domain/manifest.py); the run-start preflight checks each against the active one.

`check_baseline` re-validates a frozen contract against the current requirements: any requirement that changed,
disappeared or lost its approval makes the baseline stale (affected work stops; change control needed).
"""
import re
from dataclasses import dataclass, fields
from datetime import datetime, timezone

from mtac.domain.common import HEX64, DomainError, canonical_hash, check_aware, check_id, check_ref
from mtac.domain.requirement import implementation_eligible

CONTRACT_SCHEMA_VERSION = 1
HASH_SCHEME = 'mtac-canonical-json-sha256-v1'
SHA40 = re.compile(r'^[0-9a-f]{40}$')
PROFILES = ('FAST', 'STANDARD', 'ADVANCED', 'HIGH_ASSURANCE')
MAX_ATTEMPTS = 3            # blueprint §7 default and ConfigManager ceiling (execution.max_attempts_per_task)
MAX_RUNTIME_SECONDS = 28800  # 8 h (execution.max_runtime_seconds maximum)


def _hex(value, kind):
    if not isinstance(value, str) or not HEX64.match(value):
        raise DomainError('invalid_hash', kind)
    return value


@dataclass(frozen=True)
class RequirementRef:
    requirement_id: str
    version: int
    content_hash: str

    def __post_init__(self):
        check_ref(self.requirement_id, 'requirement_id')
        if type(self.version) is not int or self.version < 1:
            raise DomainError('invalid_version', 'requirement.version')
        _hex(self.content_hash, 'requirement.content_hash')


@dataclass(frozen=True)
class ProviderRef:
    provider_id: str
    version: str
    capabilities_hash: str

    def __post_init__(self):
        check_id(self.provider_id, 'provider_id')
        check_ref(self.version, 'provider.version')
        _hex(self.capabilities_hash, 'provider.capabilities_hash')


@dataclass(frozen=True)
class RunContract:
    project_id: str
    profile: str
    requirements: tuple
    intent_hash: str
    ssot_hash: str
    policy_manifest_hash: str
    acceptance_manifest_hash: str
    base_commit: str
    provider: ProviderRef
    config_revision: int
    config_hash: str
    max_runtime_seconds: int
    deadline: datetime
    max_attempts: int
    permitted_actions: tuple
    approval_refs: tuple
    publication_scope: str
    max_workers: int = 1
    auto_merge: bool = False
    production_deploy: bool = False
    schema_version: int = CONTRACT_SCHEMA_VERSION

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        if self.profile not in PROFILES:
            raise DomainError('invalid_profile', 'profile')
        if not isinstance(self.requirements, tuple) or not self.requirements or \
                not all(isinstance(r, RequirementRef) for r in self.requirements):
            raise DomainError('requirements_required', 'requirements')
        ids = [r.requirement_id for r in self.requirements]
        if len(set(ids)) != len(ids):
            raise DomainError('duplicate_requirement', 'requirements')
        object.__setattr__(self, 'requirements', tuple(sorted(self.requirements, key=lambda r: r.requirement_id)))
        for name in ('intent_hash', 'ssot_hash', 'policy_manifest_hash', 'acceptance_manifest_hash', 'config_hash'):
            _hex(getattr(self, name), name)
        if not isinstance(self.base_commit, str) or not SHA40.match(self.base_commit):
            raise DomainError('invalid_commit', 'base_commit')
        if not isinstance(self.provider, ProviderRef):
            raise DomainError('provider_required', 'provider')
        if type(self.config_revision) is not int or self.config_revision < 0:
            raise DomainError('invalid_revision', 'config_revision')
        if type(self.max_runtime_seconds) is not int or not 60 <= self.max_runtime_seconds <= MAX_RUNTIME_SECONDS:
            raise DomainError('invalid_budget', 'max_runtime_seconds')
        check_aware(self.deadline, 'deadline')
        if type(self.max_attempts) is not int or not 1 <= self.max_attempts <= MAX_ATTEMPTS:
            raise DomainError('invalid_attempts', 'max_attempts')
        if self.max_workers != 1 or type(self.max_workers) is not int:
            raise DomainError('single_worker_only', 'max_workers')
        if self.auto_merge is not False or self.production_deploy is not False:
            raise DomainError('forbidden_automation', 'auto_merge')
        for name in ('permitted_actions', 'approval_refs'):
            values = getattr(self, name)
            if not isinstance(values, tuple) or not values or len(set(values)) != len(values):
                raise DomainError('invalid_list', name)
            for v in values:
                check_ref(v, name)
            object.__setattr__(self, name, tuple(sorted(values)))
        check_ref(self.publication_scope, 'publication_scope')
        if self.schema_version != CONTRACT_SCHEMA_VERSION:
            raise DomainError('unsupported_contract_schema', 'schema_version')

    def canonical(self):
        out = {'hash_scheme': HASH_SCHEME}
        for f in fields(self):
            v = getattr(self, f.name)
            if f.name == 'requirements':
                v = [[r.requirement_id, r.version, r.content_hash] for r in v]
            elif f.name == 'provider':
                v = [v.provider_id, v.version, v.capabilities_hash]
            elif f.name == 'deadline':
                v = v.astimezone(timezone.utc).isoformat()
            elif isinstance(v, tuple):
                v = list(v)
            out[f.name] = v
        return out

    @property
    def hash(self):
        return canonical_hash(self.canonical())


def contract_from_canonical(data):
    """Rebuild a contract from its canonical form (store reload); the hash scheme must match."""
    if not isinstance(data, dict) or data.get('hash_scheme') != HASH_SCHEME:
        raise DomainError('unknown_hash_scheme', 'contract')
    d = dict(data)
    d.pop('hash_scheme')
    try:
        d['requirements'] = tuple(RequirementRef(*r) for r in d['requirements'])
        d['provider'] = ProviderRef(*d['provider'])
        d['deadline'] = datetime.fromisoformat(d['deadline'])
        d['permitted_actions'] = tuple(d['permitted_actions'])
        d['approval_refs'] = tuple(d['approval_refs'])
        return RunContract(**d)
    except (KeyError, TypeError, ValueError):
        raise DomainError('malformed_contract', 'contract') from None


def freeze_contract(project_id, requirements, now, **terms):
    """Freeze a contract from *currently implementation-eligible* requirements (approved, unexpired, bound to
    their exact version and content hash). Anything else is refused."""
    check_aware(now, 'now')
    refs = []
    for req in requirements:
        if req.project_id != project_id:
            raise DomainError('cross_project', 'requirements')
        if not implementation_eligible(req, now):
            raise DomainError('requirement_not_approved', req.id)
        refs.append(RequirementRef(req.id, req.version, req.content_hash))
    return RunContract(project_id=project_id, requirements=tuple(refs), **terms)


def check_baseline(contract, current_requirements, now):
    """TRACE-01: () when every frozen requirement is unchanged and still approved; else (id, reason) findings."""
    current = {r.id: r for r in current_requirements if r.project_id == contract.project_id}
    findings = []
    for ref in contract.requirements:
        req = current.get(ref.requirement_id)
        if req is None:
            findings.append((ref.requirement_id, 'requirement_missing'))
        elif req.version != ref.version or req.content_hash != ref.content_hash:
            findings.append((ref.requirement_id, 'requirement_changed'))
        elif not implementation_eligible(req, now):
            findings.append((ref.requirement_id, 'requirement_not_approved'))
    return tuple(findings)
