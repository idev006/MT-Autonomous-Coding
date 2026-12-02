"""MT-CP v1.0 framing and envelope codec (MT-CP §2; COM-002, COM-003).

Frame: 4-byte unsigned big-endian payload length, then that many bytes of UTF-8 JSON (one object).
Rejected before any handler runs, with a stable reason code:
- zero-length or oversized frames (checked from the header, before the payload is buffered);
- partial frames at end of stream; invalid UTF-8; nesting deeper than 32 (pre-scanned without parsing);
- duplicate JSON keys, NaN/Infinity, unsafe integers, non-object top level;
- unknown, missing or wrongly-typed envelope fields; unsupported protocol version (no implicit downgrade);
- unregistered topics, a message type that does not match the topic, unsupported topic schema versions,
  missing required scope, and payloads that fail the topic schema.
The `source` field is diagnostic only: decoding to a Command or Query takes the Caller from the authenticated
transport, never from the frame.
"""
import json
import re
import struct
from dataclasses import dataclass
from datetime import datetime, timezone

from mtac.communication.topics import SCOPES, validate
from mtac.domain.common import DomainError, check_ref
from mtac.ports.messages import (MAX_DEPTH, Command, ContractError, Event, MessageType, Query, check_count,
                                 check_optional_id, check_topic, check_uuid, freeze_json, thaw_json)

HEADER = struct.Struct('>I')
MAX_FRAME_BYTES = 1024 * 1024                    # MT-CP §2 initial maximum (1 MiB)
SUPPORTED_VERSIONS = ('1.0',)                    # approved MT-CP v1.0; 1.1 is only a proposed draft
_VERSION = re.compile(r'^(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})$')
_TIMESTAMP = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$')
ENVELOPE_FIELDS = ('protocol_version', 'message_id', 'message_type', 'topic', 'schema_version', 'source',
                   'project_id', 'run_id', 'task_id', 'attempt_id', 'correlation_id', 'causation_id', 'timestamp',
                   'severity', 'stream_id', 'sequence', 'payload')
SEVERITIES = (None, 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')
DECODABLE = (MessageType.COMMAND, MessageType.QUERY, MessageType.EVENT)   # others arrive with the IPC work


# --- version negotiation (COM-003) -------------------------------------------------------------------------
def _parse_version(v):
    if not isinstance(v, str) or not _VERSION.match(v):
        raise ContractError('invalid_protocol_version', 'protocol_version')
    major, minor = v.split('.')
    return int(major), int(minor)


def negotiate(offered, supported=SUPPORTED_VERSIONS):
    """Highest version offered by the peer that we explicitly support. No downgrade: a peer offering only
    versions we do not support is rejected, even if an older version of ours shares the major number."""
    if not isinstance(offered, (list, tuple)) or not offered:
        raise ContractError('no_versions_offered', 'protocol_version')
    peer = {_parse_version(v) for v in offered}
    ours = {_parse_version(v) for v in supported}
    common = peer & ours
    if not common:
        majors = {m for m, _ in peer} & {m for m, _ in ours}
        raise ContractError('unsupported_minor_version' if majors else 'unsupported_major_version',
                            'protocol_version')
    major, minor = max(common)
    return '%d.%d' % (major, minor)


# --- framing (COM-002) -------------------------------------------------------------------------------------
def encode_frame(obj, max_bytes=MAX_FRAME_BYTES):
    body = json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    if not 0 < len(body) <= max_bytes:
        raise ContractError('frame_too_large', 'frame')
    return HEADER.pack(len(body)) + body


class FrameDecoder:
    """Incremental decoder over a byte stream. Memory is bounded by header + max_bytes."""

    def __init__(self, max_bytes=MAX_FRAME_BYTES):
        check_count(max_bytes, 'max_bytes', 1)
        self._max = max_bytes
        self._buf = bytearray()
        self._need = None                         # payload length once the header is read

    def feed(self, data):
        """Append bytes; return the list of complete frame bodies (bytes)."""
        if not isinstance(data, (bytes, bytearray)):
            raise ContractError('not_bytes', 'frame')
        self._buf += data
        out = []
        while True:
            if self._need is None:
                if len(self._buf) < HEADER.size:
                    break
                (length,) = HEADER.unpack_from(self._buf)
                if length == 0:
                    raise ContractError('empty_frame', 'frame')
                if length > self._max:
                    raise ContractError('frame_too_large', 'frame')      # before buffering the payload
                del self._buf[:HEADER.size]
                self._need = length
            if len(self._buf) < self._need:
                if len(self._buf) > self._max:                           # cannot happen; defensive bound
                    raise ContractError('frame_too_large', 'frame')
                break
            out.append(bytes(self._buf[:self._need]))
            del self._buf[:self._need]
            self._need = None
        return out

    def finish(self):
        """End of stream: leftover bytes are a partial frame."""
        if self._buf or self._need is not None:
            raise ContractError('partial_frame', 'frame')


def _nesting_depth(text):
    """Maximum bracket depth outside strings, without parsing (bounded work, no recursion)."""
    depth = deepest = 0
    in_str = esc = False
    for ch in text:
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch in '[{':
            depth += 1
            if depth > deepest:
                deepest = depth
                if deepest > MAX_DEPTH + 1:
                    break
        elif ch in ']}':
            depth -= 1
    return deepest


def _no_duplicates(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ContractError('duplicate_key', 'frame')
        obj[k] = v
    return obj


def _no_constants(name):
    raise ContractError('non_finite_number', 'frame')


def parse_body(body):
    """Frame body bytes -> plain JSON object, strictly."""
    try:
        text = body.decode('utf-8')
    except UnicodeDecodeError:
        raise ContractError('invalid_utf8', 'frame') from None
    if text.startswith('\ufeff'):
        raise ContractError('byte_order_mark', 'frame')
    if _nesting_depth(text) > MAX_DEPTH + 1:                # envelope object + payload nesting <= 32
        raise ContractError('too_deep', 'frame')
    try:
        obj = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constants)
    except ContractError:
        raise
    except (ValueError, RecursionError):
        raise ContractError('invalid_json', 'frame') from None
    if not isinstance(obj, dict):
        raise ContractError('frame_not_object', 'frame')
    return obj


# --- envelope -----------------------------------------------------------------------------------------------
def format_timestamp(dt):
    if not isinstance(dt, datetime) or dt.utcoffset() is None or dt.utcoffset().total_seconds() != 0:
        raise ContractError('timestamp_not_utc', 'timestamp')
    utc = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return utc.isoformat(timespec='microseconds' if utc.microsecond else 'seconds') + 'Z'


def parse_timestamp(text):
    if not isinstance(text, str) or not _TIMESTAMP.match(text):
        raise ContractError('invalid_timestamp', 'timestamp')
    try:
        return datetime.fromisoformat(text[:-1]).replace(tzinfo=timezone.utc)
    except ValueError:
        raise ContractError('invalid_timestamp', 'timestamp') from None


@dataclass(frozen=True)
class Envelope:
    """A validated MT-CP v1.0 message. `topic_spec` is the registry entry it was checked against."""
    protocol_version: str
    message_id: str
    message_type: MessageType
    topic: str
    schema_version: int
    source: str
    project_id: str
    run_id: str
    task_id: str
    attempt_id: str
    correlation_id: str
    causation_id: str
    timestamp: datetime
    severity: str
    stream_id: str
    sequence: int
    payload: object
    topic_spec: object

    def to_command(self, caller):
        if self.message_type is not MessageType.COMMAND:
            raise ContractError('not_a_command', 'message_type')
        return Command(self.topic, self.schema_version, self.message_id, self.correlation_id, caller,
                       self.project_id, self.payload, self.payload.get('expected_revision'),
                       self.payload.get('idempotency_key'), self.run_id)

    def to_query(self, caller):
        if self.message_type is not MessageType.QUERY:
            raise ContractError('not_a_query', 'message_type')
        return Query(self.topic, self.schema_version, self.message_id, self.correlation_id, caller,
                     self.project_id, self.payload, self.run_id)

    def to_event(self):
        if self.message_type is not MessageType.EVENT:
            raise ContractError('not_an_event', 'message_type')
        return Event(self.topic, self.schema_version, self.message_id, self.source, self.correlation_id,
                     self.causation_id, self.timestamp, self.payload, self.project_id, self.run_id, self.task_id,
                     self.attempt_id, self.stream_id, self.sequence)


def decode_envelope(obj, registry, negotiated_version):
    """Validate a parsed frame object against the envelope rules and the topic registry. Every rejection is a
    ContractError (domain-level ID/ref errors are normalized), so transports need to catch one type only."""
    try:
        return _decode_envelope(obj, registry, negotiated_version)
    except ContractError:
        raise
    except DomainError as exc:
        raise ContractError(exc.reason, exc.subject) from None


def _decode_envelope(obj, registry, negotiated_version):
    if not isinstance(obj, dict):
        raise ContractError('frame_not_object', 'frame')
    keys = set(obj)
    if keys - set(ENVELOPE_FIELDS):
        raise ContractError('unknown_envelope_field', 'envelope')
    if set(ENVELOPE_FIELDS) - keys:
        raise ContractError('missing_envelope_field', 'envelope')
    if obj['protocol_version'] != negotiated_version:
        _parse_version(obj['protocol_version'])
        raise ContractError('protocol_version_mismatch', 'protocol_version')     # no per-message downgrade
    check_uuid(obj['message_id'], 'message_id')
    try:
        mtype = MessageType(obj['message_type'])
    except (ValueError, TypeError):
        raise ContractError('invalid_message_type', 'message_type') from None
    if mtype not in DECODABLE:
        raise ContractError('message_type_not_supported', 'message_type')
    check_topic(obj['topic'])
    topic = registry.get(obj['topic'])                                         # unknown topics fail closed
    if topic.message_type is not mtype:
        raise ContractError('message_type_mismatch', 'message_type')
    check_count(obj['schema_version'], 'schema_version', 1)
    if obj['schema_version'] != topic.schema_version:
        raise ContractError('unsupported_topic_schema', 'schema_version')
    if not isinstance(obj['source'], str):
        raise ContractError('invalid_ref', 'source')
    check_ref(obj['source'], 'source')
    for scope in SCOPES:
        check_optional_id(obj[scope], scope)
        if scope in topic.required_scope and obj[scope] is None:
            raise ContractError('missing_scope', scope)
    check_uuid(obj['correlation_id'], 'correlation_id')
    if obj['causation_id'] is not None:
        check_uuid(obj['causation_id'], 'causation_id')
    ts = parse_timestamp(obj['timestamp'])
    if obj['severity'] not in SEVERITIES:
        raise ContractError('invalid_severity', 'severity')
    durable = obj['sequence'] is not None or obj['stream_id'] is not None
    if durable != topic.durable:
        raise ContractError('durability_mismatch', 'sequence')
    if topic.durable:
        check_count(obj['sequence'], 'sequence', 1)
        if not isinstance(obj['stream_id'], str):
            raise ContractError('invalid_ref', 'stream_id')
        check_ref(obj['stream_id'], 'stream_id')
    payload = freeze_json(obj['payload'], 'payload')
    validate(payload, topic.payload_schema)
    return Envelope(obj['protocol_version'], obj['message_id'], mtype, obj['topic'], obj['schema_version'],
                    obj['source'], obj['project_id'], obj['run_id'], obj['task_id'], obj['attempt_id'],
                    obj['correlation_id'], obj['causation_id'], ts, obj['severity'], obj['stream_id'],
                    obj['sequence'], payload, topic)


def decode_frame(body, registry, negotiated_version):
    return decode_envelope(parse_body(body), registry, negotiated_version)


def _checked_frame(obj, registry, version):
    """Senders validate exactly like receivers, so MTAC never emits a frame it would itself reject."""
    decode_envelope(obj, registry, version)
    return encode_frame(obj)


def encode_event(event, version, registry, severity=None):
    """Event -> frame bytes, validated against the topic registry before it leaves."""
    obj = {'protocol_version': version, 'message_id': event.event_id, 'message_type': 'EVENT',
           'topic': event.topic, 'schema_version': event.schema_version, 'source': event.source,
           'project_id': event.project_id, 'run_id': event.run_id, 'task_id': event.task_id,
           'attempt_id': event.attempt_id, 'correlation_id': event.correlation_id,
           'causation_id': event.causation_id, 'timestamp': format_timestamp(event.timestamp),
           'severity': severity, 'stream_id': event.stream_id, 'sequence': event.sequence,
           'payload': thaw_json(event.payload)}
    return _checked_frame(obj, registry, version)


def encode_request(msg, version, registry, source, timestamp, causation_id=None, task_id=None, attempt_id=None):
    """Command or Query -> validated frame bytes. The receiver re-derives the caller from its transport."""
    if isinstance(msg, Command):
        mtype, mid = 'COMMAND', msg.command_id
    elif isinstance(msg, Query):
        mtype, mid = 'QUERY', msg.query_id
    else:
        raise ContractError('not_a_request', 'message')
    obj = {'protocol_version': version, 'message_id': mid, 'message_type': mtype, 'topic': msg.topic,
           'schema_version': msg.schema_version, 'source': source, 'project_id': msg.project_id, 'run_id': msg.run_id,
           'task_id': task_id, 'attempt_id': attempt_id, 'correlation_id': msg.correlation_id,
           'causation_id': causation_id, 'timestamp': format_timestamp(timestamp), 'severity': None,
           'stream_id': None, 'sequence': None, 'payload': thaw_json(msg.payload)}
    return _checked_frame(obj, registry, version)
