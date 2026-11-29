"""Review-only contract checks. Not production validation or G01 acceptance."""
import copy
import json
import re
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent

def load(name):
    return json.loads((HERE / name).read_text(encoding='utf-8'))

G = load('governance.json')
S = load('state-machines.json')
E = load('envelope.schema.json')
T = load('topic-registry.json')['topics']
V = Draft202012Validator(E, format_checker=FormatChecker())


def validate_message(message, authenticated_role):
    V.validate(message)
    topic = T.get(message['topic'])
    if (topic is None or message['schema_version'] != 1 or
            topic['type'] != message['message_type'] or
            topic['authority'] != authenticated_role or
            any(message[k] is None for k in topic['required_scope']) or
            topic['durable'] != (message['sequence'] is not None)):
        raise ValueError('DENIED')
    Draft202012Validator(topic['payload']).validate(message['payload'])


def example():
    return dict(protocol_version='1.1', message_id='00000000-0000-4000-8000-000000000001',
                message_type='EVENT', topic='task.started', schema_version=1,
                source='diagnostic', project_id='p', run_id='r', task_id='t', attempt_id='a',
                correlation_id='00000000-0000-4000-8000-000000000002', causation_id=None,
                timestamp='2026-11-29T00:00:00Z', severity='INFO', stream_id='project:p',
                stream_epoch='00000000-0000-4000-8000-000000000003', sequence=1,
                payload={'revision': 1, 'status': 'IMPLEMENTING'})


class ReviewChecks(unittest.TestCase):
    def test_gate_order(self):
        self.assertEqual(G['gates'], [f'G{i:02}' for i in range(14)])

    def test_com_exact(self):
        original = (ROOT/'docs/testing/COMMUNICATION_TEST_PLAN.md').read_text()
        pairs = {}
        for row in original.splitlines():
            if row.startswith('| COM-'):
                fields = row.split('|')
                for gate in re.findall(r'G\d\d', fields[4]):
                    pairs.setdefault(gate, []).append(int(fields[1].strip()[4:]))
        self.assertEqual(pairs, G['com_by_gate'])
        self.assertEqual(set(sum(pairs.values(), [])), set(range(1,31)))

    def test_rtm_ids(self):
        raw = (ROOT/'docs/ssot/REQUIREMENT_TRACEABILITY_MATRIX.md').read_text()
        ids = re.findall(r'^\| ((?:AES|INT|MAC|SEC)-\d+)(?: [^|]*)? \|', raw, re.M)
        self.assertEqual(len(ids),74)
        self.assertEqual(len(set(ids)),74)
        self.assertTrue(set(G['rtm_additional_verification']) <= set(ids))
        self.assertTrue(all(g in G['gates'] for gs in G['rtm_additional_verification'].values() for g in gs))

    def test_adr_aliases(self):
        aliases = G['legacy_adr_aliases']
        self.assertEqual(len({a[0] for a in aliases}),len(aliases))
        self.assertEqual(len({a[2] for a in aliases}),len(aliases))
        self.assertFalse(set(G['existing_decisions_preserved'][3:]) & {a[2] for a in aliases})

    def test_state_graphs(self):
        for name in ('run','task'):
            model = S[name]; edges = model['edges']; seen = {model['initial']}
            self.assertEqual(len({(e[0],e[1]) for e in edges}),len(edges))
            self.assertFalse(set(model['terminal']) & {e[0] for e in edges})
            self.assertTrue(all(e[2]=='core' and e[3] for e in edges))
            for _ in edges:
                seen |= {e[1] for e in edges if e[0] in seen}
            self.assertEqual(seen,{v for e in edges for v in e[:2]})
            self.assertTrue(set(model['terminal']) <= seen)

    def test_schema_metaschema(self):
        Draft202012Validator.check_schema(E)
        for topic in T.values():
            Draft202012Validator.check_schema(topic['payload'])
            self.assertTrue(set(topic['required_scope']) <= set(E['properties']))

    def test_golden_event(self):
        validate_message(example(),'state_manager')

    def test_golden_command(self):
        m = example(); m.update(message_type='COMMAND',topic='run.start',run_id=None,task_id=None,attempt_id=None,stream_id=None,stream_epoch=None,sequence=None,payload={'contract_hash':'a'*64,'expected_revision':0,'idempotency_key':'k'})
        validate_message(m,'operator')

    def test_negative_vectors(self):
        vectors = [({'stream_epoch':None},'state_manager'),({'topic':'unknown.topic'},'state_manager'),({'project_id':None},'state_manager'),({'source':'core'},'developer'),({'protocol_version':'1.0'},'state_manager'),({'schema_version':2},'state_manager'),({'unexpected':1},'state_manager'),({'timestamp':'invalid'},'state_manager'),({'payload':{'revision':1,'status':'ACCEPTED'}},'state_manager'),({'sequence':None,'stream_id':None,'stream_epoch':None},'state_manager')]
        for change, role in vectors:
            with self.subTest(change=change,role=role):
                m=copy.deepcopy(example());m.update(change)
                from jsonschema.exceptions import ValidationError
                with self.assertRaises((ValueError,ValidationError)):
                    validate_message(m,role)

if __name__ == '__main__':
    unittest.main(verbosity=2)
