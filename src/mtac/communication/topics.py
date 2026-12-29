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
                                'maxLength', 'minimum', 'maximum', 'const', 'enum', 'items', 'maxItems'})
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
    if 'items' in schema:
        _check_schema(schema['items'], where + '[]')
    if 'maxItems' in schema and (type(schema['maxItems']) is not int or schema['maxItems'] < 0):
        raise ContractError('invalid_max_items', where)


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
    if isinstance(value, (list, tuple)):
        if 'maxItems' in schema and len(value) > schema['maxItems']:
            raise ContractError('payload_too_many_items', where)
        if 'items' in schema:
            for i, item in enumerate(value):
                validate(item, schema['items'], '%s[%d]' % (where, i))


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
        if self.message_type not in (MessageType.COMMAND, MessageType.QUERY, MessageType.EVENT,
                                     MessageType.CONTROL):   # CONTROL: subscription.ack (TD-004 item 2)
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
_ID = {'type': 'string', 'pattern': '^[a-z0-9][a-z0-9-]{0,62}$'}
_VERSION = {'type': 'string', 'pattern': '^[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}$'}
_VERSIONS = {'type': 'array', 'maxItems': 20, 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['subject', 'version'],
    'properties': {'subject': {'type': 'string', 'pattern': '^[a-z0-9][a-z0-9._-]{0,63}$'}, 'version': _VERSION}}}
MAX_DOCUMENT = 1000000                                   # characters of an imported document (UTF-8 text)


_DESIGN_KIND = {'enum': ['brd', 'prd', 'adr', 'design', 'plan', 'acceptance']}
_REQUIREMENT_STATE = {'enum': ['RESEARCH_REQUIRED', 'DECISION_REQUIRED', 'CONFIRMED', 'APPROVED', 'CONFLICTED',
                               'DEFERRED', 'REJECTED', 'SUPERSEDED', 'CAPTURED']}
_PROJECT_STATE = {'enum': ['DISCOVERY', 'DESIGN', 'APPROVED', 'DEVELOPMENT', 'RELEASED']}


def _text(n):
    return {'type': 'string', 'minLength': 1, 'maxLength': n}


_MEMORY_SCOPE = {'enum': ['ORGANIZATION', 'OWNER_PREFERENCES', 'PROJECT_SSOT', 'EXECUTION', 'RESEARCH', 'LESSONS']}
_TASK_STATES = ['BACKLOG', 'READY', 'IMPLEMENTING', 'TESTING', 'VERIFYING', 'REVIEWING', 'ACCEPTED', 'BLOCKED',
                'QUARANTINED', 'CANCELLED']
_RUN_STATES = ['INITIALIZING', 'RUNNING', 'PAUSED', 'RECOVERING', 'COMPLETED', 'STOPPED']
_NULLABLE_REF = {'type': ['string', 'null'], 'minLength': 1, 'maxLength': 128}
_RUN_INTENT = {'type': 'object', 'additionalProperties': False, 'required': ['expected_revision', 'idempotency_key'],
               'properties': {'expected_revision': {'type': 'integer', 'minimum': 1}, 'idempotency_key': _IDEM}}
_TASK_CHANGE = {   # TD-008 item 1: one payload for every task transition event except task.started (v1, rev 3)
    'type': 'object', 'additionalProperties': False,
    'required': ['task_id', 'from', 'to', 'revision', 'attempt', 'fence', 'action', 'failure_class', 'candidate_sha'],
    'properties': {'task_id': {'type': 'string', 'minLength': 1, 'maxLength': 64},
                   'from': {'enum': _TASK_STATES}, 'to': {'enum': _TASK_STATES},
                   'revision': {'type': 'integer', 'minimum': 1},
                   'attempt': {'type': 'integer', 'minimum': 0, 'maximum': 3},
                   'fence': {'type': ['integer', 'null'], 'minimum': 1},
                   'action': _NULLABLE_REF, 'failure_class': _NULLABLE_REF,
                   'candidate_sha': {'type': ['string', 'null'], 'pattern': '^[0-9a-f]{40}$'}}}
_RUN_CHANGE = {    # TD-008 amendment A1
    'type': 'object', 'additionalProperties': False, 'required': ['revision', 'from', 'to', 'reason'],
    'properties': {'revision': {'type': 'integer', 'minimum': 1}, 'from': {'enum': _RUN_STATES},
                   'to': {'enum': _RUN_STATES}, 'reason': _NULLABLE_REF}}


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
    # TD-016: the evidence manifest a passing gate recorded (in the same transaction, before gate.passed)
    Topic('evidence.recorded', MessageType.EVENT, 1, Role.POLICY_GOVERNOR, ('project_id', 'run_id'), True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['manifest_hash', 'candidate_sha', 'verification_id', 'chain_seq', 'chain_head'],
        'properties': {'manifest_hash': _HEX64, 'candidate_sha': {'type': 'string', 'pattern': '^[0-9a-f]{40}$'},
                       'verification_id': {'type': 'string', 'minLength': 1, 'maxLength': 128},
                       'chain_seq': {'type': 'integer', 'minimum': 1}, 'chain_head': _HEX64}}),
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
    Topic('security.policy_violation', MessageType.EVENT, 3, Role.SECURITY_GOVERNOR, ('project_id',), True, {
        # TD-009: manifest findings (kind MANIFEST) and capture/launch findings of a task attempt; v3 (TD-012..018 R2)
        # adds RUNTIME (runtime seal, TD-017) and SECRET (secret guard, TD-015)
        'type': 'object', 'additionalProperties': False,
        'required': ['kind', 'finding', 'manifest_kind', 'manifest_hash', 'changed', 'missing', 'extra', 'task_id',
                     'attempt_id'],
        'properties': {'kind': {'enum': ['MANIFEST', 'CAPTURE', 'LAUNCH', 'RUNTIME', 'SECRET']}, 'finding': _REF,
                       'manifest_kind': {'enum': ['POLICY', 'ACCEPTANCE', 'SSOT', None]},
                       'manifest_hash': {'type': ['string', 'null'], 'pattern': '^[0-9a-f]{64}$'},
                       'changed': {'type': ['integer', 'null'], 'minimum': 0},
                       'missing': {'type': ['integer', 'null'], 'minimum': 0},
                       'extra': {'type': ['integer', 'null'], 'minimum': 0},
                       'task_id': {'type': ['string', 'null'], 'minLength': 1, 'maxLength': 64},
                       'attempt_id': {'type': ['string', 'null'], 'minLength': 1, 'maxLength': 128}}}),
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
    # v2 (TD-006 rev 3 + C3): scope, task_id, expected_set_sha256 on every path; readers treat v1 events as FULL
    Topic('test.completed', MessageType.EVENT, 2, Role.TRUSTED_VERIFIER, ('project_id', 'run_id'), True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['verification_id', 'candidate_sha', 'suite_hash', 'contract_hash', 'status', 'reason',
                     'scope', 'task_id', 'expected_set_sha256',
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
                       'platform': {'type': ['string', 'null'], 'maxLength': 128},
                       'scope': {'enum': ['TASK', 'FULL']},
                       'task_id': {'type': ['string', 'null'], 'minLength': 1, 'maxLength': 64},
                       'expected_set_sha256': {'type': ['string', 'null'], 'pattern': '^[0-9a-f]{64}$'}}}),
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
    # research workflow (WP-P04-07; blueprint §5). No topic names AGENT. The operator drives research steps (the core
    # acts as SYSTEM on the operator's behalf); the owner (APPROVER) imports documents, approves and deprecates
    # knowledge, promotes and rejects lessons. Source rules, the fetch policy and protected values are trusted
    # settings, never payload fields.
    Topic('research.open_question', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['question_id', 'gap', 'question', 'max_iterations', 'max_seconds', 'max_sources',
                     'expected_revision', 'idempotency_key'],
        'properties': {'question_id': _ID, 'gap': _text(4000), 'question': _text(2000),
                       'max_iterations': {'type': 'integer', 'minimum': 1, 'maximum': 20},
                       'max_seconds': {'type': 'integer', 'minimum': 1, 'maximum': 14400},
                       'max_sources': {'type': 'integer', 'minimum': 1, 'maximum': 200},
                       'requirement_ids': {'type': 'array', 'items': _ID, 'maxItems': 50},
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('research.import_document', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['question_id', 'source_id', 'document_ref', 'content', 'expected_revision', 'idempotency_key'],
        'properties': {'question_id': _ID, 'source_id': _ID, 'document_ref': _REF,
                       'content': _text(MAX_DOCUMENT), 'declared_class': {'enum': ['A', 'B', 'C', 'D', 'E']},
                       'declared_ref': _REF, 'license': _text(200), 'version': _VERSION,
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('research.fetch', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['question_id', 'source_id', 'url', 'expected_revision', 'idempotency_key'],
        'properties': {'question_id': _ID, 'source_id': _ID, 'url': {'type': 'string', 'minLength': 1,
                                                                      'maxLength': 2048},
                       'license': _text(200), 'version': _VERSION, 'expected_revision': _REV,
                       'idempotency_key': _IDEM}}),
    Topic('research.add_finding', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['question_id', 'finding_id', 'claim', 'kind', 'expected_revision', 'idempotency_key'],
        'properties': {'question_id': _ID, 'finding_id': _ID, 'claim': _text(4000),
                       'kind': {'enum': ['FACT', 'INFERENCE']},
                       'spans': {'type': 'array', 'maxItems': 50, 'items': {
                           'type': 'object', 'additionalProperties': False, 'required': ['source_id', 'start', 'end'],
                           'properties': {'source_id': _ID, 'start': _REV, 'end': _REV}}},
                       'based_on': {'type': 'array', 'items': _ID, 'maxItems': 50},
                       'limits': _text(2000), 'applicability': _text(2000),
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('research.propose_knowledge', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['question_id', 'record_id', 'statement', 'finding_ids', 'valid_until', 'expected_revision',
                     'idempotency_key'],
        'properties': {'question_id': _ID, 'record_id': _ID, 'statement': _text(4000),
                       'finding_ids': {'type': 'array', 'items': _ID, 'maxItems': 50}, 'valid_until': _UTC,
                       'applies_to': _VERSIONS, 'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('research.review_knowledge', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['record_id', 'review_ref', 'expected_revision', 'idempotency_key'],
        'properties': {'record_id': _ID, 'review_ref': _REF, 'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('research.verify_knowledge', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['record_id', 'expected_revision', 'idempotency_key'],
        'properties': {'record_id': _ID, 'evidence_ref': {'type': 'string', 'pattern': '^verification:',
                                                          'maxLength': 128},
                       'observed_versions': _VERSIONS, 'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('research.approve_knowledge', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['record_id', 'approval_ref', 'expected_revision', 'idempotency_key'],
        'properties': {'record_id': _ID, 'approval_ref': _REF, 'observed_versions': _VERSIONS,
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('research.deprecate_knowledge', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['record_id', 'deprecation_ref', 'expected_revision', 'idempotency_key'],
        'properties': {'record_id': _ID, 'deprecation_ref': _REF, 'expected_revision': _REV,
                       'idempotency_key': _IDEM}}),
    Topic('research.revalidate_knowledge', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['record_id', 'valid_until', 'expected_revision', 'idempotency_key'],
        'properties': {'record_id': _ID, 'valid_until': _UTC, 'applies_to': _VERSIONS,
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('research.close_question', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['question_id', 'outcome', 'summary', 'expected_revision', 'idempotency_key'],
        'properties': {'question_id': _ID, 'outcome': {'enum': ['KNOWLEDGE', 'ADR_INPUT', 'BLOCKER']},
                       'summary': _text(4000), 'record_id': _ID,
                       'finding_ids': {'type': 'array', 'items': _ID, 'maxItems': 50},
                       'observed_versions': _VERSIONS, 'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('research.get_question', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'required': ['question_id'],
        'properties': {'question_id': _ID}}),
    Topic('research.search', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'required': ['text', 'limit'],
        'properties': {'text': {'type': 'string', 'minLength': 3, 'maxLength': 200},
                       'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100}}}),
    Topic('research.completed', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id',), True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['question_id', 'outcome', 'record_id', 'findings'],
        'properties': {'question_id': _ID, 'outcome': {'enum': ['KNOWLEDGE', 'ADR_INPUT', 'BLOCKER']},
                       'record_id': {'type': ['string', 'null'], 'pattern': _ID['pattern']},
                       'findings': {'type': 'integer', 'minimum': 0, 'maximum': 50}}}),
    # lessons (WP-P04-06/07): an agent proposes only through the core's LessonService under its run binding.
    Topic('lesson.propose', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['candidate_id', 'text', 'origin_ref', 'data_class', 'expected_revision', 'idempotency_key'],
        'properties': {'candidate_id': _ID, 'text': _text(4000), 'origin_ref': _REF,
                       'data_class': {'enum': ['PUBLIC', 'INTERNAL', 'CONFIDENTIAL']},
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('lesson.promote', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['candidate_id', 'evidence_kind', 'evidence_ref', 'memory_id', 'expected_revision',
                     'idempotency_key'],
        'properties': {'candidate_id': _ID,
                       'evidence_kind': {'enum': ['FINDING', 'KNOWLEDGE', 'VERIFICATION', 'OWNER_APPROVAL']},
                       'evidence_ref': _REF, 'memory_id': _MEMORY_ID, 'observed_versions': _VERSIONS,
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('lesson.quarantine', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['candidate_id', 'reason', 'expected_revision', 'idempotency_key'],
        'properties': {'candidate_id': _ID, 'reason': _REF, 'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('lesson.reject', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['candidate_id', 'reason', 'expected_revision', 'idempotency_key'],
        'properties': {'candidate_id': _ID, 'reason': _REF, 'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('lesson.get', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'required': ['candidate_id'],
        'properties': {'candidate_id': _ID}}),
    # design workflow (WP-P05-07a): the owner records and approves design records and moves the project along its
    # gated edges; scoped readers query the trace report and Markdown views. Bodies are canonical records that the
    # core rebuilds and checks (the schema bounds only the envelope).
    Topic('design.record', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['kind', 'record', 'expected_revision', 'idempotency_key'],
        'properties': {'kind': _DESIGN_KIND, 'record': {'type': 'object'}, 'expected_revision': _REV,
                       'idempotency_key': _IDEM}}),
    Topic('design.approve', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['kind', 'record_id', 'record_revision', 'approval_ref', 'expected_revision', 'idempotency_key'],
        'properties': {'kind': _DESIGN_KIND, 'record_id': _ID, 'record_revision': _REV, 'approval_ref': _REF,
                       'decision': {'enum': ['ACCEPT', 'REJECT', 'SUPERSEDE']}, 'by': _ID,
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('project.transition', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['to', 'approval_ref', 'expected_revision', 'idempotency_key'],
        'properties': {'to': {'enum': ['DISCOVERY', 'DESIGN', 'APPROVED']}, 'approval_ref': _REF,
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('design.trace', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'properties': {}}),
    Topic('design.view', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'required': ['kind', 'record_id'],
        'properties': {'kind': {'enum': ['brd', 'prd', 'adr', 'design', 'backlog']}, 'record_id': _ID}}),
    Topic('design.changed', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id',), True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['kind', 'record_id', 'version', 'revision', 'state', 'content_hash'],
        'properties': {'kind': _DESIGN_KIND, 'record_id': _ID, 'version': {'type': 'integer', 'minimum': 1},
                       'revision': _REV, 'state': {'type': 'string', 'pattern': '^[A-Z_]{1,20}$'},
                       'content_hash': _HEX64}}),
    Topic('project.state_changed', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id',), True, {
        'type': 'object', 'additionalProperties': False, 'required': ['from_state', 'to_state', 'gate', 'approval_ref'],
        'properties': {'from_state': _PROJECT_STATE, 'to_state': _PROJECT_STATE,
                       'gate': {'enum': ['HG-02', 'HG-03', 'HG-08']}, 'approval_ref': _REF}}),
    # intake (WP-P05-07b): the owner records the intent model, requirements and the interview, freezes the HG-02
    # baseline and reopens it under HG-08; scoped readers query the readiness status and Markdown views. Intent model
    # and question bodies are canonical records that the core rebuilds and checks.
    Topic('intake.intent', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'required': ['model', 'expected_revision', 'idempotency_key'],
        'properties': {'model': {'type': 'object'}, 'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('intake.requirement', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['requirement_id', 'statement', 'intent_hash', 'intent_ids', 'expected_revision',
                     'idempotency_key'],
        'properties': {'requirement_id': _ID, 'statement': _text(8000), 'intent_hash': _HEX64,
                       'intent_ids': {'type': 'array', 'items': _ID, 'maxItems': 50},
                       'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('intake.decide', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['requirement_id', 'to', 'requirement_revision', 'decision_ref', 'expected_revision',
                     'idempotency_key'],
        'properties': {'requirement_id': _ID, 'to': _REQUIREMENT_STATE, 'requirement_revision': _REV,
                       'decision_ref': _REF, 'conflict_id': _ID, 'expected_revision': _REV,
                       'idempotency_key': _IDEM}}),
    Topic('intake.question', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['question', 'expected_revision', 'idempotency_key'],
        'properties': {'question': {'type': 'object'}, 'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('intake.answer', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['question_id', 'value', 'answer_ref', 'expected_revision', 'idempotency_key'],
        'properties': {'question_id': _ID, 'value': _text(8000), 'answer_ref': _REF, 'expected_revision': _REV,
                       'idempotency_key': _IDEM}}),
    Topic('baseline.freeze', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['prd_id', 'approval_ref', 'expected_revision', 'idempotency_key'],
        'properties': {'prd_id': _ID, 'approval_ref': _REF, 'expected_revision': _REV, 'idempotency_key': _IDEM}}),
    Topic('baseline.reopen', MessageType.COMMAND, 1, Role.APPROVER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'required': ['change_ref', 'reason', 'expected_revision', 'idempotency_key'],
        'properties': {'change_ref': _REF, 'reason': _text(2000), 'expected_revision': _REV,
                       'idempotency_key': _IDEM}}),
    Topic('intake.status', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'properties': {'prd_id': _ID}}),
    Topic('intake.view', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'required': ['kind'],
        'properties': {'kind': {'enum': ['intent', 'requirements', 'interview', 'baseline']},
                       'intent_hash': _HEX64}}),
    Topic('intake.changed', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id',), True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['kind', 'record_id', 'version', 'state', 'content_hash'],
        'properties': {'kind': {'enum': ['intent', 'requirement', 'question', 'answer']},
                       'record_id': {'type': ['string', 'null'], 'pattern': _ID['pattern']},
                       'version': {'type': ['integer', 'null'], 'minimum': 1},
                       'state': {'type': ['string', 'null'], 'pattern': '^[A-Z_]{1,20}$'},
                       'content_hash': _HEX64}}),
    Topic('baseline.changed', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id',), True, {
        'type': 'object', 'additionalProperties': False, 'required': ['kind', 'seq', 'content_hash', 'ref'],
        'properties': {'kind': {'enum': ['FREEZE', 'REOPEN']}, 'seq': {'type': 'integer', 'minimum': 1},
                       'content_hash': _HEX64, 'ref': _REF}}),
    # --- P06 runtime (TD-003 item 3, TD-004 item 2, TD-007 item 1, TD-008 rev 3 + A1) ---
    Topic('run.cancel', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id', 'run_id'), False, _RUN_INTENT),
    Topic('run.pause', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id', 'run_id'), False, _RUN_INTENT),
    Topic('run.resume', MessageType.COMMAND, 1, Role.OPERATOR, ('project_id', 'run_id'), False, _RUN_INTENT),
    Topic('run.tasks', MessageType.QUERY, 1, Role.SCOPED_READER, ('project_id', 'run_id'), False, {
        'type': 'object', 'additionalProperties': False}),
    # TD-014: the security audit, read by the operator only; no topic writes or deletes audit rows
    Topic('audit.read', MessageType.QUERY, 1, Role.OPERATOR, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False,
        'properties': {'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}}),
    # TD-015 item 5 + R9: the run's evidence for export (the CLI writes it; the core scans it first)
    Topic('evidence.export', MessageType.QUERY, 1, Role.OPERATOR, ('project_id', 'run_id'), False, {
        'type': 'object', 'additionalProperties': False, 'properties': {}}),
    Topic('subscription.ack', MessageType.CONTROL, 1, Role.SCOPED_READER, ('project_id',), False, {
        'type': 'object', 'additionalProperties': False, 'required': ['client_id', 'stream_id', 'epoch', 'sequence'],
        'properties': {'client_id': _ID, 'stream_id': {'type': 'string', 'pattern': r'^project:[a-z0-9][a-z0-9_-]{0,63}$'},
                       'epoch': _REF, 'sequence': _REV}}),
    Topic('task.state_changed', MessageType.EVENT, 1, Role.STATE_MANAGER, SCOPES, True, _TASK_CHANGE),
    Topic('task.blocked', MessageType.EVENT, 1, Role.STATE_MANAGER, SCOPES, True, _TASK_CHANGE),
    Topic('task.accepted', MessageType.EVENT, 1, Role.STATE_MANAGER, SCOPES, True, _TASK_CHANGE),
    Topic('run.state_changed', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id', 'run_id'), True, _RUN_CHANGE),
    Topic('run.paused', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id', 'run_id'), True, _RUN_CHANGE),
    Topic('run.resumed', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id', 'run_id'), True, _RUN_CHANGE),
    Topic('run.completed', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id', 'run_id'), True, _RUN_CHANGE),
    Topic('run.stopped', MessageType.EVENT, 1, Role.STATE_MANAGER, ('project_id', 'run_id'), True, _RUN_CHANGE),
    Topic('approval.required', MessageType.EVENT, 1, Role.STATE_MANAGER, SCOPES, True, {
        'type': 'object', 'additionalProperties': False,
        'required': ['task_id', 'candidate_sha', 'verification_id', 'scope', 'expected_set_sha256', 'expires_at'],
        'properties': {'task_id': _ID, 'candidate_sha': _SHA40, 'verification_id': _REF,
                       'scope': {'enum': ['TASK', 'FULL']}, 'expected_set_sha256': _HEX64, 'expires_at': _UTC}}),
)


def core_registry():
    return TopicRegistry(CORE_TOPICS)
