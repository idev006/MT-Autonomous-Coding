"""Topic registry (MT-CP §2–3): every topic has a message type, authority, required scope, durability and a
versioned payload schema. Unregistered topics fail closed; there is no wildcard.

Payload schemas use a small, strict JSON-Schema subset validated here (no third-party dependency). A schema that
uses any keyword outside the subset is refused when the registry is built, so nothing is silently ignored.
The first four entries mirror specs/v060/topic-registry.json (a test keeps them identical). The others are
derived from the MT-CP v1.0 §3 catalog (authority and minimum payload per topic) as P03 handlers need them.
"""
import re
from dataclasses import dataclass
from types import MappingProxyType

from mtac.ports.messages import ContractError, MessageType, Role, check_count, check_topic, freeze_json

SUPPORTED_KEYWORDS = frozenset({'type', 'additionalProperties', 'required', 'properties', 'pattern', 'minLength',
                                'maxLength', 'minimum', 'maximum', 'const', 'enum'})
_TYPES = {'object': (dict, MappingProxyType), 'string': (str,), 'integer': (int,), 'boolean': (bool,),
          'array': (list, tuple), 'null': (type(None),)}
SCOPES = ('project_id', 'run_id', 'task_id', 'attempt_id')


def _check_schema(schema, where='payload'):
    if not isinstance(schema, (dict, MappingProxyType)):
        raise ContractError('schema_not_object', where)
    unknown = set(schema) - SUPPORTED_KEYWORDS
    if unknown:
        raise ContractError('unsupported_schema_keyword', where)
    types = schema.get('type')
    for t in ([types] if isinstance(types, str) else types or []):
        if t not in _TYPES:
            raise ContractError('unsupported_schema_type', where)
    if 'pattern' in schema:
        re.compile(schema['pattern'])
    for name, sub in schema.get('properties', {}).items():
        _check_schema(sub, where + '.' + name)


def _is_type(value, t):
    if t == 'integer':
        return type(value) is int                       # bool is not an integer
    if t == 'boolean':
        return type(value) is bool
    return isinstance(value, _TYPES[t])


def validate(value, schema, where='payload'):
    """Validate a frozen JSON value against a registry schema; raise ContractError(reason, field path)."""
    types = schema.get('type')
    if types is not None:
        options = [types] if isinstance(types, str) else list(types)
        if not any(_is_type(value, t) for t in options):
            raise ContractError('payload_type', where)
    if 'const' in schema and (value != schema['const'] or type(value) is not type(schema['const'])):
        raise ContractError('payload_const', where)
    if 'enum' in schema and not any(value == e and type(value) is type(e) for e in schema['enum']):
        raise ContractError('payload_enum', where)
    if isinstance(value, str):
        if 'minLength' in schema and len(value) < schema['minLength'] or \
                'maxLength' in schema and len(value) > schema['maxLength']:
            raise ContractError('payload_length', where)
        if 'pattern' in schema and not re.search(schema['pattern'], value):
            raise ContractError('payload_pattern', where)
    if type(value) is int:
        if 'minimum' in schema and value < schema['minimum'] or 'maximum' in schema and value > schema['maximum']:
            raise ContractError('payload_range', where)
    if isinstance(value, MappingProxyType):
        props = schema.get('properties', {})
        for key in schema.get('required', ()):
            if key not in value:
                raise ContractError('payload_missing', where + '.' + key)
        if schema.get('additionalProperties') is False:
            extra = set(value) - set(props)
            if extra:
                raise ContractError('payload_unknown_field', where)
        for key, sub in props.items():
            if key in value:
                validate(value[key], sub, where + '.' + key)


@dataclass(frozen=True)
class Topic:
    name: str
    message_type: MessageType
    schema_version: int
    authority: Role
    required_scope: tuple
    durable: bool
    payload_schema: object

    def __post_init__(self):
        check_topic(self.name)
        if self.message_type not in (MessageType.COMMAND, MessageType.QUERY, MessageType.EVENT):
            raise ContractError('unsupported_topic_type', self.name)
        check_count(self.schema_version, 'schema_version', 1)
        if not isinstance(self.authority, Role) or self.authority is Role.AGENT:
            raise ContractError('invalid_authority', self.name)
        if not isinstance(self.required_scope, tuple) or not set(self.required_scope) <= set(SCOPES):
            raise ContractError('invalid_scope', self.name)
        if type(self.durable) is not bool or (self.durable and self.message_type is not MessageType.EVENT):
            raise ContractError('invalid_durability', self.name)
        schema = freeze_json(self.payload_schema, 'payload_schema')
        _check_schema(schema, self.name)
        if schema.get('type') != 'object' or schema.get('additionalProperties') is not False:
            raise ContractError('payload_schema_must_be_closed_object', self.name)
        object.__setattr__(self, 'payload_schema', schema)


class TopicRegistry:
    """Immutable allowlist of topics. `get` fails closed for anything unregistered."""

    def __init__(self, topics):
        table = {}
        for t in topics:
            if not isinstance(t, Topic):
                raise ContractError('not_a_topic', 'registry')
            if t.name in table:
                raise ContractError('duplicate_topic', t.name)
            table[t.name] = t
        self._topics = MappingProxyType(table)

    def get(self, name):
        topic = self._topics.get(name)
        if topic is None:
            raise ContractError('unknown_topic', 'topic')
        return topic

    def names(self):
        return tuple(sorted(self._topics))


_HEX64 = {'type': 'string', 'pattern': '^[0-9a-f]{64}$'}
_SHA40 = {'type': 'string', 'pattern': '^[0-9a-f]{40}$'}
_REV = {'type': 'integer', 'minimum': 0}
_IDEM = {'type': 'string', 'minLength': 1, 'maxLength': 128}
_UTC = {'type': 'string', 'pattern': r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$'}
_REF = {'type': 'string', 'minLength': 1, 'maxLength': 128}
_MEMORY_ID = {'type': 'string', 'pattern': '^[a-z0-9][a-z0-9-]{0,62}$'}
_MEMORY_SCOPE = {'enum': ['ORGANIZATION', 'OWNER_PREFERENCES', 'PROJECT_SSOT', 'EXECUTION', 'RESEARCH', 'LESSONS']}
CORE_TOPICS = (
    Topic('run.start', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['contract_hash', 'expected_revision', 'idempotency_key'],
        'properties': {'contract_hash': _HEX64, 'expected_revision': {'type': 'integer', 'minimum': 0},
                       'idempotency_key': {'type': 'string', 'minLength': 1, 'maxLength': 128}}}),
    Topic('run.get_status', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id', 'run_id'), False, {
        'type': 'object', 'additionalProperties': False}),
    Topic('task.started', MessageType.EVENT, 1, Role.STATE_MANAGER, SCOPES, True, {
        'type': 'object', 'additionalProperties': False, 'required': ['revision', 'status'],
        'properties': {'revision': {'type': 'integer', 'minimum': 1}, 'status': {'const': 'IMPLEMENTING'}}}),
    Topic('gate.passed', MessageType.EVENT, 1, Role.POLICY_GOVERNOR, ('project_id', 'run_id'), True, {
        'type': 'object', 'additionalProperties': False, 'required': ['candidate_sha', 'policy_hash', 'evidence_ref'],
        'properties': {'candidate_sha': {'type': 'string', 'pattern': '^[0-9a-f]{40}$'}, 'policy_hash': _HEX64,
                       'evidence_ref': {'type': 'string', 'minLength': 1, 'maxLength': 128}}}),
    # --- derived from the MT-CP v1.0 §3 catalog ---
    Topic('run.started', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id', 'run_id'), True, {
        'type': 'object', 'additionalProperties': False, 'required': ['revision', 'status', 'contract_hash'],
        'properties': {'revision': {'type': 'integer', 'minimum': 1}, 'status': {'const': 'INITIALIZING'},
                       'contract_hash': _HEX64}}),
    Topic('command.get_receipt', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'required': ['topic', 'idempotency_key'],
        'properties': {'topic': {'type': 'string', 'pattern': r'^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$',
                                 'maxLength': 128}, 'idempotency_key': _IDEM}}),
    Topic('approval.submit', MessageType.COMMAND, 1, Role.APPROVER, ('project_id', 'run_id'), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['candidate_sha', 'policy_hash', 'expires_at', 'expected_revision', 'idempotency_key'],
        'properties': {'candidate_sha': _SHA40, 'policy_hash': _HEX64, 'expires_at': _UTC,
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('approval.granted', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id', 'run_id'), True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['approval_id', 'candidate_sha', 'policy_hash', 'expires_at'],
        'properties': {'approval_id': _REF, 'candidate_sha': _SHA40, 'policy_hash': _HEX64, 'expires_at': _UTC}}),
    Topic('security.policy_violation', MessageType.EVENT, 1, Role.SECURITY_GOVERNOR, ('project_id',), True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['manifest_kind', 'manifest_hash', 'changed', 'missing', 'extra', 'finding'],
        'properties': {'manifest_kind': {'enum': ['POLICY', 'ACCEPTANCE', 'SSOT']}, 'manifest_hash': _HEX64,
                       'changed': _REV, 'missing': _REV, 'extra': _REV, 'finding': _REF}}),
    Topic('provider.quota_exhausted', MessageType.EVENT, 1, Role.GATEWAY, ('project_id', 'run_id'), True, {
        'type': 'object', 'additionalProperties': False, 'required': ['provider_id', 'usage_status', 'reason'],
        'properties': {'provider_id': _REF, 'usage_status': {'enum': ['EXHAUSTED']}, 'reason': _REF}}),
    Topic('gate.failed', MessageType.EVENT, 1, Role.POLICY_GOVERNOR, ('project_id', 'run_id'), True, {
        'type': 'object', 'additionalProperties': False, 'required': ['candidate_sha', 'policy_hash', 'reason'],
        'properties': {'candidate_sha': _SHA40, 'policy_hash': _HEX64, 'reason': _REF}}),
    # trusted capture service (WP-P03-10): immutable candidate SHA, attempt ID (MT-CP §3)
    Topic('candidate.created', MessageType.EVENT, 1, Role.TRUSTED_CAPTURE, ('project_id', 'run_id'), True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['attempt_id', 'candidate_sha', 'base_commit', 'tree', 'changed_files'],
        'properties': {'attempt_id': _REF, 'candidate_sha': _SHA40, 'base_commit': _SHA40, 'tree': _SHA40,
                       'changed_files': {'type': 'integer', 'minimum': 1}}}),
    # trusted verifier (WP-P03-09): candidate/suite hash and observed result ref (MT-CP §3)
    Topic('test.started', MessageType.EVENT, 1, Role.TRUSTED_VERIFIER, ('project_id', 'run_id'), True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['verification_id', 'candidate_sha', 'suite_hash', 'contract_hash', 'expected'],
        'properties': {'verification_id': _REF, 'candidate_sha': _SHA40, 'suite_hash': _HEX64,
                       'contract_hash': _HEX64, 'expected': _REV}}),
    Topic('test.completed', MessageType.EVENT, 1, Role.TRUSTED_VERIFIER, ('project_id', 'run_id'), True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['verification_id', 'candidate_sha', 'suite_hash', 'contract_hash', 'status', 'reason',
                     'exit_code', 'expected', 'reported', 'passed', 'failed', 'errors', 'skipped', 'other',
                     'report_sha256', 'output_sha256', 'collector_sha256', 'environment_sha256',
                     'python_version', 'platform'],
        'properties': {'verification_id': _REF, 'candidate_sha': _SHA40, 'suite_hash': _HEX64,
                       'contract_hash': _HEX64,
                       'status': {'enum': ['PASSED', 'FAILED', 'INVALID', 'TIMEOUT', 'CANCELLED']},
                       'reason': _REF, 'exit_code': {'type': ['integer', 'null']},
                       'expected': _REV, 'reported': _REV, 'passed': _REV, 'failed': _REV, 'errors': _REV,
                       'skipped': _REV, 'other': _REV, 'report_sha256': {'type': ['string', 'null'],
                                                                         'pattern': '^[0-9a-f]{64}$'},
                       'output_sha256': {'type': ['string', 'null'], 'pattern': '^[0-9a-f]{64}$'},
                       'collector_sha256': {'type': ['string', 'null'], 'pattern': '^[0-9a-f]{64}$'},
                       'environment_sha256': {'type': ['string', 'null'], 'pattern': '^[0-9a-f]{64}$'},
                       'python_version': {'type': ['string', 'null'], 'maxLength': 32},
                       'platform': {'type': ['string', 'null'], 'maxLength': 128}}}),
    # scoped memory (WP-P04-05; blueprint §5, §8). No topic names AGENT: agents reach memory only through the core's
    # MemoryService, bound to their project and run. The owner writes organization standards and consented
    # preferences, deletes and holds; scoped readers query their own project.
    Topic('memory.query', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'required': ['limit'],
        'properties': {'scope': _MEMORY_SCOPE, 'text': {'type': 'string', 'minLength': 3, 'maxLength': 200},
                       'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100}}}),
    Topic('memory.put', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['record_id', 'scope', 'text', 'data_class', 'expected_revision', 'idempotency_key'],
        'properties': {'record_id': _MEMORY_ID, 'scope': {'enum': ['ORGANIZATION', 'OWNER_PREFERENCES']},
                       'text': {'type': 'string', 'minLength': 1, 'maxLength': 20000},
                       'data_class': {'enum': ['PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED']},
                       'expires_at': _UTC, 'consent_ref': _REF, 'approval_ref': _REF,
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('memory.delete', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['record_id', 'expected_revision', 'idempotency_key'],
        'properties': {'record_id': _MEMORY_ID, 'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('memory.set_hold', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['record_id', 'hold_ref', 'expected_revision', 'idempotency_key'],
        'properties': {'record_id': _MEMORY_ID, 'hold_ref': {'type': ['string', 'null'], 'minLength': 1,
                                                             'maxLength': 128},
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('memory.deleted', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id',), True, {
        'type': 'object', 'additionalProperties': False, 'required': ['record_id', 'scope', 'content_hash', 'reason'],
        'properties': {'record_id': _MEMORY_ID, 'scope': _MEMORY_SCOPE, 'content_hash': _HEX64,
                       'reason': {'enum': ['OWNER_REQUEST', 'RETENTION_EXPIRED']}}}),
)


def core_registry():
    return TopicRegistry(CORE_TOPICS)
