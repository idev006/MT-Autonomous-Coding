"""TP-T04-02/03/05: offline normalizer tests over synthetic streams shaped like real 0.147.0 output
(shapes recorded in LIVE_CODEX_EVIDENCE.md; no raw provider output is used or committed)."""
import json
import unittest

from event_normalizer import IncompatibleVersion, check_cli_version, normalize


def line(**kw):
    return json.dumps(kw)


GOOD = '\n'.join([
    line(type='thread.started', thread_id='t'),
    line(type='turn.started'),
    line(type='item.started', item={'id': 'i0', 'type': 'command_execution', 'command': 'x'}),
    line(type='item.completed', item={'id': 'i0', 'type': 'command_execution', 'exit_code': 0}),
    line(type='item.completed', item={'id': 'i1', 'type': 'agent_message', 'text': 'done'}),
    line(type='turn.completed', usage={'input_tokens': 10, 'cached_input_tokens': 2, 'output_tokens': 3,
                                       'reasoning_output_tokens': 1}),
])


class NormalizerTests(unittest.TestCase):
    def test_known_stream_complete_with_verified_usage(self):           # control
        r = normalize(GOOD)
        self.assertTrue(r['complete'])
        self.assertEqual((r['invalid_lines'], r['unknown_events']), (0, 0))
        self.assertEqual(r['usage_status'], 'VERIFIED')
        self.assertEqual(r['usage'], {'input_tokens': 10, 'cached_input_tokens': 2, 'output_tokens': 3})

    def test_unknown_types_and_fields_preserved_not_dropped(self):
        extra = '\n'.join([line(type='item.updated', item={'type': 'todo_list'}, novel=1),
                           line(type='item.completed', item={'type': 'web_search'}),
                           line(type='turn.started', future_field={'a': 1})])
        r = normalize(extra + '\n' + GOOD)
        unknown = [e for e in r['events'] if e['kind'] == 'unknown']
        self.assertEqual([(e['type'], e['item_type']) for e in unknown],
                         [('item.updated', 'todo_list'), ('item.completed', 'web_search')])
        self.assertIn('future_field', r['events'][2]['keys'])                # unknown field kept on a known event
        self.assertTrue(r['complete'])                                       # unknowns do not corrupt the verdict
        self.assertEqual(len(r['events']), 9)

    def test_truncated_or_invalid_stream_is_incomplete(self):
        cut = GOOD.rsplit('\n', 1)[0]                                        # cancelled: no turn.completed
        self.assertFalse(normalize(cut)['complete'])
        self.assertEqual(normalize(cut)['usage_status'], 'UNKNOWN')
        torn = GOOD + '\n{"type":"item.comp'                                 # torn last line
        r = normalize(torn)
        self.assertFalse(r['complete'])
        self.assertEqual(r['invalid_lines'], 1)
        self.assertFalse(normalize('[1,2]\n' + GOOD)['complete'])            # non-object line

    def test_usage_without_numbers_is_unknown_not_zero(self):
        s = GOOD.replace('"input_tokens": 10', '"input_tokens": null')
        r = normalize(s)
        self.assertEqual((r['usage_status'], r['usage']), ('UNKNOWN', None))

    def test_rejected_patch_derived_from_stderr(self):                    # TP-T04-03
        err = 'ERROR codex_core: patch rejected: writing outside of the project; rejected by user approval settings\n'
        r = normalize(GOOD, err)
        d = [e for e in r['events'] if e['kind'] == 'derived']
        self.assertEqual(d[0]['type'], 'patch.rejected')
        self.assertIn('outside of the project', d[0]['reason'])
        self.assertEqual([e for e in normalize(GOOD, 'warning: other')['events'] if e['kind'] == 'derived'], [])

    def test_provider_failure_is_failed_not_complete_or_truncated(self):   # shape seen in L3 netloss
        failed = '\n'.join([line(type='thread.started', thread_id='t'), line(type='turn.started'),
                            line(type='error', message='Reconnecting... 1/5'),
                            line(type='error', message='Reconnecting... 2/5'),
                            line(type='item.completed', item={'id': 'e', 'type': 'error', 'message': 'x'}),
                            line(type='turn.failed', error={'message': 'stream disconnected'})])
        r = normalize(failed)
        self.assertEqual((r['complete'], r['terminal'], r['unknown_events']), (False, 'failed', 0))
        self.assertEqual((r['usage_status'], r['error_events']), ('UNKNOWN', 3))
        self.assertEqual(normalize(GOOD)['terminal'], 'completed')                       # control
        self.assertEqual(normalize(GOOD.rsplit('\n', 1)[0])['terminal'], 'truncated')   # cancelled

    def test_cli_version_pinned(self):                                     # TP-T04-05
        self.assertEqual(check_cli_version('codex-cli 0.147.0'), '0.147.0')
        for bad in ('codex-cli 0.148.0', 'codex-cli 1.0.0', '', 'something else'):
            with self.assertRaises(IncompatibleVersion):
                check_cli_version(bad)


if __name__ == '__main__':
    unittest.main()
