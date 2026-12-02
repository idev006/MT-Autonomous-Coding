"""WP-P03-02 MT-CP v1.0 codec: COM-002 (malformed input rejected before any handler, bounded memory) and COM-003
(version/topic-schema negotiation, no downgrade), plus round trips and cross-checks against specs/v060."""
import json
import struct
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from mtac.communication import codec                                                     # noqa: E402
from mtac.communication.topics import (CORE_TOPICS, Topic, TopicRegistry, core_registry,  # noqa: E402
                                       validate)
from mtac.ports.messages import (Caller, Command, ContractError, Event, MessageType, Query, Role,  # noqa: E402
                                 freeze_json, thaw_json)

REG = core_registry()
V = '1.0'
U1, U2, U3 = ('00000000-0000-4000-8000-00000000000%d' % i for i in (1, 2, 3))
H = 'b' * 64
NOW = datetime(2026, 12, 1, 9, 30, 15, tzinfo=timezone.utc)
CALLER = Caller('cli-owner', frozenset({Role.OPERATOR}), frozenset({'demo'}))
# Golden frame: the MT-CP v1.0 §2 example, verbatim.
GOLDEN = ('{"protocol_version":"1.0","message_id":"00000000-0000-4000-8000-000000000001","message_type":"EVENT",'
          '"topic":"task.started","schema_version":1,"source":"core.scheduler","project_id":"demo",'
          '"run_id":"run-demo","task_id":"task-demo","attempt_id":"attempt-demo",'
          '"correlation_id":"00000000-0000-4000-8000-000000000002","causation_id":null,'
          '"timestamp":"2026-11-28T10:00:00Z","severity":"INFO","stream_id":"project:demo","sequence":42,'
          '"payload":{"revision":3,"status":"IMPLEMENTING"}}')


def golden(**changes):
    obj = json.loads(GOLDEN)
    obj.update(changes)
    return obj


def frame(obj_or_text):
    text = obj_or_text if isinstance(obj_or_text, str) else json.dumps(obj_or_text)
    body = text.encode('utf-8')
    return struct.pack('>I', len(body)) + body


def reason(test, fn, *a, **kw):
    with test.assertRaises(ContractError) as cm:                 # exactly ContractError, not a bare DomainError
        fn(*a, **kw)
    return cm.exception.reason


class Receiver:
    """Transport-side pipeline used by the tests: decode first, the handler only ever sees valid envelopes."""

    def __init__(self):
        self.decoder, self.handled, self.rejected = codec.FrameDecoder(), [], []

    def receive(self, data):
        try:
            for body in self.decoder.feed(data):
                env = codec.decode_frame(body, REG, V)
                self.handled.append(env)                          # the handler
        except ContractError as exc:
            self.rejected.append(exc.reason)


class FramingTests(unittest.TestCase):                                         # COM-002
    def test_golden_frame_decodes(self):
        env = codec.decode_frame(GOLDEN.encode(), REG, V)
        self.assertIs(env.message_type, MessageType.EVENT)
        ev = env.to_event()
        self.assertEqual((ev.sequence, ev.stream_id, ev.payload['status']), (42, 'project:demo', 'IMPLEMENTING'))
        self.assertEqual(ev.timestamp, datetime(2026, 11, 28, 10, 0, tzinfo=timezone.utc))

    def test_malformed_input_never_reaches_the_handler(self):
        bad = {
            'duplicate_key': GOLDEN[:-1] + ',"payload":{}}',
            'nested_duplicate': GOLDEN.replace('"revision":3', '"revision":3,"revision":4'),
            'nan': GOLDEN.replace('"revision":3', '"revision":NaN'),
            'infinity': GOLDEN.replace('"revision":3', '"revision":Infinity'),
            'neg_infinity': GOLDEN.replace('"revision":3', '"revision":-Infinity'),
            'big_int': GOLDEN.replace('"revision":3', '"revision":%d' % 2 ** 60),
            'not_object': '[1,2]',
            'garbage': '{"protocol_version":',
            'bool_as_int': GOLDEN.replace('"revision":3', '"revision":true'),
        }
        for name, text in bad.items():
            with self.subTest(name):
                r = Receiver()
                r.receive(frame(text))
                self.assertEqual(r.handled, [])
                self.assertEqual(len(r.rejected), 1, name)
        self.assertEqual(reason(self, codec.parse_body, bad['duplicate_key'].encode()), 'duplicate_key')
        self.assertEqual(reason(self, codec.parse_body, bad['nan'].encode()), 'non_finite_number')
        self.assertEqual(reason(self, codec.parse_body, b'\xff\xfe{}'), 'invalid_utf8')
        self.assertEqual(reason(self, codec.parse_body, '\ufeff{}'.encode()), 'byte_order_mark')

    def test_seeded_fuzz_never_crashes(self):
        """3000 corrupted variants of the golden frame (byte flips, truncation, splices): each one either decodes
        to a valid envelope or is rejected with ContractError. Any other exception is a crash."""
        import random
        rng = random.Random(20261201)
        base = GOLDEN.encode()
        outcomes = {'decoded': 0, 'rejected': 0}
        for _ in range(3000):
            b = bytearray(base)
            op = rng.randrange(4)
            if op == 0:
                for _ in range(rng.randint(1, 4)):
                    b[rng.randrange(len(b))] = rng.randrange(256)
            elif op == 1:
                b = b[:rng.randrange(len(b))]
            elif op == 2:
                i = rng.randrange(len(b))
                b[i:i] = rng.choice([b'"', b'{', b'[', b',', b':', b'\\', b'null', b'1e999', 'ไ'.encode()])
            else:
                i, j = sorted(rng.randrange(len(b)) for _ in range(2))
                del b[i:j]
            try:
                env = codec.decode_frame(bytes(b), REG, V)
                self.assertIsInstance(env, codec.Envelope)
                outcomes['decoded'] += 1
            except ContractError:
                outcomes['rejected'] += 1
        self.assertEqual(sum(outcomes.values()), 3000)
        self.assertGreater(outcomes['rejected'], 2500)

    def test_depth_is_bounded_without_recursion(self):
        deep = golden(payload={'revision': 3, 'status': 'IMPLEMENTING'})
        text = json.dumps(deep).replace('"payload": {', '"payload": {"x": ' + '[' * 40 + ']' * 40 + ', ')
        self.assertEqual(reason(self, codec.parse_body, text.encode()), 'too_deep')
        huge = ('[' * 200000 + ']' * 200000).encode()             # would blow the recursion limit if parsed
        self.assertEqual(reason(self, codec.parse_body, huge), 'too_deep')
        self.assertEqual(codec._nesting_depth('{"a":"[[[[{{{{","b":[1]}'), 2)   # brackets in strings ignored

    def test_frame_sizes_checked_from_the_header(self):
        d = codec.FrameDecoder(max_bytes=1000)
        self.assertEqual(reason(self, d.feed, struct.pack('>I', 1001)), 'frame_too_large')   # no payload sent
        self.assertEqual(reason(self, codec.FrameDecoder().feed, struct.pack('>I', codec.MAX_FRAME_BYTES + 1)),
                         'frame_too_large')
        self.assertEqual(reason(self, codec.FrameDecoder().feed, struct.pack('>I', 0)), 'empty_frame')
        self.assertEqual(reason(self, codec.encode_frame, {'x': 'y' * 2000}, 1000), 'frame_too_large')

    def test_partial_and_split_frames(self):
        data = frame(GOLDEN) * 3
        d = codec.FrameDecoder()
        bodies = []
        for i in range(0, len(data), 7):                           # arbitrary chunking reassembles exactly
            bodies += d.feed(data[i:i + 7])
        d.finish()
        self.assertEqual(len(bodies), 3)
        self.assertTrue(all(b == GOLDEN.encode() for b in bodies))
        d = codec.FrameDecoder()
        self.assertEqual(d.feed(frame(GOLDEN)[:-5]), [])
        self.assertEqual(reason(self, d.finish), 'partial_frame')
        d = codec.FrameDecoder()
        d.feed(b'\x00\x00')
        self.assertEqual(reason(self, d.finish), 'partial_frame')

    def test_envelope_fields_are_strict(self):
        obj = golden(extra=1)
        self.assertEqual(reason(self, codec.decode_envelope, obj, REG, V), 'unknown_envelope_field')
        obj = golden()
        del obj['severity']
        self.assertEqual(reason(self, codec.decode_envelope, obj, REG, V), 'missing_envelope_field')
        cases = {
            'invalid_uuid': golden(message_id='x'),
            'invalid_message_type': golden(message_type='EVENTS'),
            'invalid_timestamp': golden(timestamp='2026-11-28T10:00:00+07:00'),
            'invalid_severity': golden(severity='LOUD'),
            'missing_scope': golden(task_id=None),
            'invalid_id': golden(project_id='Demo Project'),
            'durability_mismatch': golden(sequence=None, stream_id=None),
            'payload_unknown_field': golden(payload={'revision': 3, 'status': 'IMPLEMENTING', 'x': 1}),
            'payload_const': golden(payload={'revision': 3, 'status': 'ACCEPTED'}),
            'payload_range': golden(payload={'revision': 0, 'status': 'IMPLEMENTING'}),
            'payload_missing': golden(payload={'status': 'IMPLEMENTING'}),
        }
        for want, obj in cases.items():
            with self.subTest(want):
                self.assertEqual(reason(self, codec.decode_envelope, obj, REG, V), want)


class NegotiationTests(unittest.TestCase):                                     # COM-003
    def test_negotiate(self):
        self.assertEqual(codec.negotiate(['1.0']), '1.0')
        self.assertEqual(codec.negotiate(['1.0', '1.1']), '1.0')
        self.assertEqual(codec.negotiate(['1.0', '1.1'], ('1.0', '1.1')), '1.1')   # highest common
        self.assertEqual(reason(self, codec.negotiate, ['1.1']), 'unsupported_minor_version')   # no downgrade
        self.assertEqual(reason(self, codec.negotiate, ['2.0']), 'unsupported_major_version')
        self.assertEqual(reason(self, codec.negotiate, []), 'no_versions_offered')
        self.assertEqual(reason(self, codec.negotiate, ['1']), 'invalid_protocol_version')
        self.assertEqual(reason(self, codec.negotiate, ['v1.0']), 'invalid_protocol_version')

    def test_messages_must_use_the_negotiated_version(self):
        for v in ('1.1', '2.0', '0.9'):
            self.assertEqual(reason(self, codec.decode_envelope, golden(protocol_version=v), REG, V),
                             'protocol_version_mismatch')
        self.assertEqual(reason(self, codec.decode_envelope, golden(protocol_version='x'), REG, V),
                         'invalid_protocol_version')

    def test_topic_negotiation_is_deterministic(self):
        self.assertEqual(reason(self, codec.decode_envelope, golden(topic='task.exploded'), REG, V), 'unknown_topic')
        self.assertEqual(reason(self, codec.decode_envelope, golden(schema_version=2), REG, V),
                         'unsupported_topic_schema')
        self.assertEqual(reason(self, codec.decode_envelope, golden(message_type='COMMAND'), REG, V),
                         'message_type_mismatch')
        for t in ('HEARTBEAT', 'CONTROL', 'RESPONSE', 'ERROR'):
            self.assertEqual(reason(self, codec.decode_envelope, golden(message_type=t), REG, V),
                             'message_type_not_supported')

    def test_proposed_1_1_frames_are_rejected_not_downgraded(self):
        obj = golden(protocol_version='1.1', stream_epoch='00000000-0000-4000-8000-000000000009')
        self.assertEqual(reason(self, codec.decode_envelope, obj, REG, V), 'unknown_envelope_field')
        try:
            import jsonschema
        except ImportError:
            self.skipTest('jsonschema (dev profile) not installed')
        schema = json.loads((ROOT / 'specs' / 'v060' / 'envelope.schema.json').read_text(encoding='utf-8'))
        jsonschema.validate(obj, schema)                           # it is a valid 1.1 draft frame, yet refused


class RoundTripTests(unittest.TestCase):
    def test_command_round_trip_takes_caller_from_transport(self):
        cmd = Command('run.start', 1, U1, U2, CALLER, 'demo',
                      {'contract_hash': H, 'expected_revision': 4, 'idempotency_key': 'คำสั่ง-1'}, 4, 'คำสั่ง-1')
        data = codec.encode_request(cmd, V, REG, 'cli', NOW)
        env = codec.decode_frame(codec.FrameDecoder().feed(data)[0], REG, V)
        other = Caller('pipe-peer', frozenset({Role.OPERATOR}), frozenset({'demo'}))
        back = env.to_command(other)
        self.assertEqual(back.caller, other)                       # never from the frame's `source`
        self.assertEqual((back.command_id, back.expected_revision, back.idempotency_key), (U1, 4, 'คำสั่ง-1'))
        self.assertEqual(thaw_json(back.payload), thaw_json(cmd.payload))
        self.assertEqual(reason(self, env.to_query, other), 'not_a_query')
        self.assertEqual(reason(self, env.to_event), 'not_an_event')

    def test_query_and_event_round_trip(self):
        q = Query('run.get_status', 1, U1, U2, CALLER, 'demo', {}, run_id='run-1')
        env = codec.decode_frame(codec.encode_request(q, V, REG, 'cli', NOW)[4:], REG, V)
        back = env.to_query(CALLER)
        self.assertEqual((back.query_id, back.run_id), (U1, 'run-1'))
        ev = Event('gate.passed', 1, U3, 'core.governor', U2, U1, NOW.replace(microsecond=123456),
                   {'candidate_sha': 'c' * 40, 'policy_hash': H, 'evidence_ref': 'ev:1'},
                   project_id='demo', run_id='run-1', stream_id='project:demo', sequence=7)
        back = codec.decode_frame(codec.encode_event(ev, V, REG)[4:], REG, V).to_event()
        self.assertEqual(back, ev)

    def test_senders_cannot_emit_invalid_frames(self):
        ev = Event('task.exploded', 1, U3, 'core', U2, None, NOW, {})
        self.assertEqual(reason(self, codec.encode_event, ev, V, REG), 'unknown_topic')
        ev = Event('gate.passed', 1, U3, 'core', U2, None, NOW, {'candidate_sha': 'short'}, project_id='demo',
                   run_id='run-1', stream_id='s', sequence=1)
        self.assertEqual(reason(self, codec.encode_event, ev, V, REG), 'payload_missing')
        cmd = Command('run.start', 1, U1, U2, CALLER, None, {'contract_hash': H, 'expected_revision': 0,
                                                             'idempotency_key': 'k'})
        self.assertEqual(reason(self, codec.encode_request, cmd, V, REG, 'cli', NOW), 'missing_scope')
        self.assertEqual(reason(self, codec.format_timestamp, NOW.replace(tzinfo=None)), 'timestamp_not_utc')


class RegistryTests(unittest.TestCase):
    def topic(self, **kw):
        base = dict(name='x.y', message_type=MessageType.EVENT, schema_version=1, authority=Role.STATE_MANAGER,
                    required_scope=('project_id',), durable=True,
                    payload_schema={'type': 'object', 'additionalProperties': False})
        base.update(kw)
        return Topic(**base)

    def test_registry_rules(self):
        self.assertEqual(reason(self, TopicRegistry, [self.topic(), self.topic()]), 'duplicate_topic')
        self.assertEqual(reason(self, self.topic, authority=Role.AGENT), 'invalid_authority')
        self.assertEqual(reason(self, self.topic, payload_schema={'type': 'object'}),
                         'payload_schema_must_be_closed_object')
        self.assertEqual(reason(self, self.topic, payload_schema={'type': 'object', 'additionalProperties': False,
                                                                  'format': 'uuid'}), 'unsupported_schema_keyword')
        self.assertEqual(reason(self, self.topic, message_type=MessageType.COMMAND), 'invalid_durability')
        self.assertEqual(reason(self, self.topic, message_type=MessageType.HEARTBEAT), 'unsupported_topic_type')
        self.assertEqual(reason(self, self.topic, required_scope=('tenant_id',)), 'invalid_scope')
        self.assertEqual(reason(self, REG.get, 'run.*'), 'unknown_topic')

    def test_core_topics_match_the_spec_registry(self):                       # SSOT cross-check
        spec = json.loads((ROOT / 'specs' / 'v060' / 'topic-registry.json').read_text(encoding='utf-8'))['topics']
        self.assertLessEqual(set(spec), set(REG.names()))           # every spec topic registered, identically
        for t in [t for t in CORE_TOPICS if t.name in spec]:
            s = spec[t.name]
            with self.subTest(t.name):
                self.assertEqual(s['type'], t.message_type.value)
                self.assertEqual(s['authority'], t.authority.value)
                self.assertEqual(s['required_scope'], list(t.required_scope))
                self.assertEqual(s['durable'], t.durable)
                self.assertEqual(s['payload'], thaw_json(t.payload_schema))

    def test_validator_agrees_with_jsonschema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest('jsonschema (dev profile) not installed')
        samples = [{}, {'contract_hash': H, 'expected_revision': 0, 'idempotency_key': 'k'},
                   {'contract_hash': H.upper(), 'expected_revision': 0, 'idempotency_key': 'k'},
                   {'contract_hash': H, 'expected_revision': -1, 'idempotency_key': 'k'},
                   {'contract_hash': H, 'expected_revision': True, 'idempotency_key': 'k'},
                   {'contract_hash': H, 'expected_revision': 0, 'idempotency_key': ''},
                   {'revision': 1, 'status': 'IMPLEMENTING'}, {'revision': 1, 'status': 'X'},
                   {'candidate_sha': 'c' * 40, 'policy_hash': H, 'evidence_ref': 'e'},
                   {'candidate_sha': 'c' * 39, 'policy_hash': H, 'evidence_ref': 'e'},
                   {'candidate_sha': 'c' * 40, 'policy_hash': H, 'evidence_ref': 'e', 'extra': 1}]
        checked = 0
        for t in CORE_TOPICS:
            schema = thaw_json(t.payload_schema)
            for sample in samples:
                theirs = jsonschema.Draft202012Validator(schema).is_valid(sample)
                try:
                    validate(freeze_json(sample), t.payload_schema)
                    ours = True
                except ContractError:
                    ours = False
                self.assertEqual(ours, theirs, (t.name, sample))
                checked += 1
        self.assertEqual(checked, len(CORE_TOPICS) * len(samples))


if __name__ == '__main__':
    unittest.main()
