"""CR-001 WP-P05A-04: the Claude CLI PROPOSAL-mode adapter behind the gateway, offline (AI-01..06). No Claude
process is ever started: the adapter runs over a scripted ProcessRunner. The streams are synthetic; their shapes
follow the official stream-json docs and the event types seen live in WP-03 (system/init, assistant,
rate_limit_event, result/success). Raw live output was never stored (WP-03 policy), so nothing here is a byte copy."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(HERE))

import provider_fakes as pf                                                                # noqa: E402
import test_gateway as tg                                                                  # noqa: E402
from mtac.platform.paths import PathError, PathManager, Roots                              # noqa: E402
from mtac.ports.engine import HealthStatus                                                 # noqa: E402
from mtac.ports.messages import ErrorClass, thaw_json                                      # noqa: E402
from mtac.ports.provider import (Budget, Capability, DataClass, ProviderEventType,         # noqa: E402
                                 ProviderRequest, ProviderStatus, Support, UsageStatus)
from mtac.providers import claude_cli as cc                                                # noqa: E402

VERSION = '2.1.332 (Claude Code)'
TASK = 'Propose a double-booking check for book(); reply with the change as a unified diff.'


def j(obj):
    return ('stdout', json.dumps(obj))


def init(**over):
    ev = {'type': 'system', 'subtype': 'init', 'cwd': 'synthetic', 'session_id': 's-1', 'tools': [],
          'mcp_servers': [], 'model': 'claude-opus-5-5', 'permissionMode': 'dontAsk', 'slash_commands': [],
          'apiKeySource': 'none', 'claude_code_version': '2.1.332', 'agents': ['Explore', 'Plan'], 'skills': [],
          'plugins': []}
    ev.update(over)
    return j(ev)


def assistant(*blocks, error=None, model=None):
    ev = {'type': 'assistant', 'message': {'id': 'm-1', 'type': 'message', 'role': 'assistant',
                                           'content': list(blocks)}, 'session_id': 's-1'}
    if model is not None:
        ev['message']['model'] = model
    if error:
        ev['error'] = error
    return j(ev)


def text(t):
    return {'type': 'text', 'text': t}


def result(subtype='success', is_error=False, usage=None, **over):
    ev = {'type': 'result', 'subtype': subtype, 'is_error': is_error, 'duration_ms': 2850, 'num_turns': 1,
          'session_id': 's-1', 'total_cost_usd': 0.0123, 'permission_denials': [],
          'usage': usage if usage is not None else {'input_tokens': 2, 'output_tokens': 48,
                                                    'cache_creation_input_tokens': 1608,
                                                    'cache_read_input_tokens': 649}}
    if subtype == 'success':
        ev['result'] = 'Proposal: reject an overlapping booking.'
    ev.update(over)
    return j(ev)


RATE = j({'type': 'rate_limit_event', 'rate_limit_info': {'status': 'allowed'}, 'session_id': 's-1'})
COMPLETED = [init(), assistant(text('Proposal: reject an overlapping booking.')), RATE, result()]
AUTH = [init(), assistant(text('Not logged in · Please run /login'), error='authentication_failed'),
        result('success', True, result='Not logged in · Please run /login')]
AUTH_RESULT_ONLY = [init(), result('success', True, result='Not logged in · Please run /login')]
QUOTA = [init(), assistant(text("You've hit your session limit · resets 3pm"), error='rate_limit'),
         result('success', True, result="You've hit your session limit · resets 3pm")]
NETLOSS = [init(), result('error_during_execution', True, errors=['API Error: Connection error.'])]
SAFEGUARD = "API Error: the provider's safeguards flagged this message (synthetic)."
FALLBACK_EV = j({'type': 'system', 'subtype': 'model_refusal_fallback', 'original_model': 'm-a',
                 'fallback_model': 'm-b', 'session_id': 's-1'})
NO_FALLBACK_EV = j({'type': 'system', 'subtype': 'model_refusal_no_fallback', 'original_model': 'm-a',
                    'session_id': 's-1'})
FALLBACK_NOTICE = assistant({'type': 'fallback'}, model='claude-sonnet-5-5')  # live R2/R3: precedes the events
REFUSED = [init(), RATE, FALLBACK_NOTICE, FALLBACK_EV, NO_FALLBACK_EV,
           assistant(text(SAFEGUARD), error='invalid_request'),
           result('success', True, result=SAFEGUARD)]                    # the R2 shape: subtype success, is_error


def request(tools=(), paid=False, schema=None, model=None, task=TASK):
    return ProviderRequest('req-1', task, tools, tg.FAR, DataClass.INTERNAL, Budget(600, paid_spend_allowed=paid),
                           model_preference=model, output_schema=schema)


class LingerHandle(pf.FakeHandle):
    """A job that still holds `left` processes after the root exits (WP-03 gap G-1)."""
    left = 1

    def active(self):
        return 0 if self.terminated else self.left


class LingerRunner(pf.FakeRunner):
    def start(self, argv, env, cwd):
        self.launches.append((tuple(argv), dict(env), cwd))
        h = LingerHandle(self.script, self.exit_code, self.hang, self.delay)
        self.handles.append(h)
        return h


class WritingRunner(pf.FakeRunner):
    """A runner whose 'process' leaves a file in its start folder: what a tool-using CLI would do."""

    def start(self, argv, env, cwd):
        (Path(cwd) / 'left-behind.txt').write_text('x', encoding='utf-8')
        return super().start(argv, env, cwd)


@unittest.skipUnless(tg.WINDOWS, 'Windows target (ADR-026)')
class ClaudeBase(unittest.TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp(prefix='mtac claude ทดสอบ '))
        self.addCleanup(shutil.rmtree, base, True)
        self.base = base
        self.paths = PathManager(Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'config',
                                       data_dir=base / 'data', cache_dir=base / 'cache', logs_dir=base / 'logs',
                                       temp_dir=base / 'tmp', workspace_root=base / 'ws',
                                       codex_home=base / 'mtac-codex-home', claude_home=base / 'claude-home'))
        self.home = self.paths.claude_home()
        self.home.mkdir(parents=True)
        (self.home / cc.CREDENTIAL_FILE).write_text('synthetic', encoding='utf-8')   # existence only
        self.workspace = base / 'ws' / 'demo'
        self.workspace.mkdir(parents=True)
        self.exe = str(base / 'bin' / 'claude.exe')

    def provider(self, script, runner_cls=pf.FakeRunner, linger_s=0.2, **kw):
        runner = runner_cls(script, **kw)
        return cc.ClaudeCliProvider(runner, self.paths, VERSION, self.exe, default_home=self.base / '.claude',
                                    poll_s=0.01, linger_s=linger_s), runner

    def finish(self, p, session, timeout=10):
        self.assertTrue(p.wait(session, timeout), 'provider session did not finish')
        return p.result(session), p.events(session, 0)

    def start_dirs(self):
        root = self.paths.claude_start_root()
        return sorted(p.name for p in root.iterdir()) if root.exists() else []


class ClaudeAdapterTests(ClaudeBase):                                         # AI-02 events, launch, isolation
    def test_completed_stream_is_normalized(self):
        p, runner = self.provider(COMPLETED)
        s = p.start(request(), self.workspace)
        res, evs = self.finish(p, s)
        self.assertEqual((res.status, res.usage_status), (ProviderStatus.COMPLETED, UsageStatus.VERIFIED))
        self.assertEqual(thaw_json(res.usage), {'input_tokens': 2, 'output_tokens': 48,
                                                'cache_creation_input_tokens': 1608, 'cache_read_input_tokens': 649})
        self.assertNotIn('total_cost_usd', json.dumps(thaw_json(res.usage)))     # cost is never read as spend
        self.assertEqual([e.type for e in evs], [ProviderEventType.STARTED, ProviderEventType.MESSAGE,
                                                 ProviderEventType.UNMAPPED, ProviderEventType.COMPLETED])
        self.assertEqual([e.sequence for e in evs], [1, 2, 3, 4])
        self.assertTrue(all(e.session_id == s for e in evs))
        started = thaw_json(evs[0].payload)
        self.assertEqual((started['tools'], started['plugins'], started['apiKeySource'], started['model']),
                         (0, 0, 'none', 'claude-opus-5-5'))
        self.assertNotIn('cwd', started)                                          # no local path is kept
        self.assertEqual(evs[1].payload['text'], 'Proposal: reject an overlapping booking.')
        unmapped = thaw_json(evs[2].payload)                                      # kept, not dropped or guessed
        self.assertEqual((unmapped['type'], len(unmapped['raw_sha256'])), ('rate_limit_event', 64))
        self.assertIn('rate_limit_info', unmapped['keys'])
        self.assertEqual(evs[3].payload['num_turns'], 1)

    def test_launch_is_the_proposal_policy_in_an_empty_start_folder(self):
        with mock.patch.dict(os.environ, {'GH_TOKEN': 'ghp-synthetic', 'HTTPS_PROXY': 'http://proxy',
                                          'MY_SECRET': 'x'}):
            p, runner = self.provider(COMPLETED)
            self.finish(p, p.start(request(), self.workspace))
        argv, env, cwd = runner.launches[0]
        self.assertEqual(list(argv), cc.launch_argv(self.exe, TASK))
        self.assertEqual(argv[-2:], ('--', TASK))                               # the task can never become a flag
        self.assertEqual(env['CLAUDE_CONFIG_DIR'], str(self.home))
        for leaked in ('ANTHROPIC_API_KEY', 'GH_TOKEN', 'HTTPS_PROXY', 'MY_SECRET'):
            self.assertNotIn(leaked, {k.upper() for k in env})
        self.assertEqual(Path(cwd).parent, self.paths.claude_start_root())
        self.assertNotEqual(Path(cwd), self.workspace)                          # PROPOSAL: no workspace access
        self.assertEqual(self.start_dirs(), [])                                 # the empty folder was removed

    def test_refusals_before_any_spawn(self):                                   # AI-03, AI-06 at the adapter
        p, runner = self.provider(COMPLETED)
        self.assertEqual(tg.reason(self, p.start, request(paid=True), self.workspace), 'paid_spend_not_supported')
        for name in ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN'):
            with self.subTest(name), mock.patch.dict(os.environ, {name: 'synthetic'}):   # MAC-APP-025: a stop
                self.assertEqual(tg.reason(self, p.start, request(), self.workspace), 'credential_variable_set')
        self.assertEqual(tg.reason(self, p.start, request(tools=('workspace.write',)), self.workspace),
                         'isolation_unavailable:claude_sandbox_not_on_native_windows')
        self.assertEqual(tg.reason(self, p.start, request(schema={'type': 'object'}), self.workspace),
                         'capability_unknown')
        self.assertEqual(tg.reason(self, p.start, request(model='claude-opus-5-5'), self.workspace),
                         'model_choice_not_allowlisted')
        self.assertEqual(tg.reason(self, p.start, request(task='x' * (cc.MAX_PROMPT + 1)), self.workspace),
                         'launch_policy:prompt_size')
        self.assertEqual(runner.launches, [])
        self.assertEqual(self.start_dirs(), [])                                 # no folder left by a refusal

    def test_start_enforces_the_launch_policy_on_the_default_home(self):
        """A provider whose MTAC home equals the CLI's default home never spawns."""
        runner = pf.FakeRunner(COMPLETED)
        p = cc.ClaudeCliProvider(runner, self.paths, VERSION, self.exe, default_home=self.home, poll_s=0.01)
        self.assertEqual(tg.reason(self, p.start, request(), self.workspace), 'launch_policy:claude_home_is_default')
        self.assertEqual((runner.launches, self.start_dirs()), ([], []))

    def test_stop_on_the_first_auth_failure(self):                              # G01 carried-forward constraint
        for name, script, consumed in (('assistant error', AUTH, 2), ('result text', AUTH_RESULT_ONLY, 2),
                                       ('stderr 401', [init(), ('stderr', 'API Error: 401 Unauthorized'),
                                                       result()], 2),
                                       ('error field only', [init(), assistant(text('...'),
                                                                               error='oauth_org_not_allowed'),
                                                             result()], 2),
                                       ('api status 401', [init(), result('error_during_execution', True,
                                                                          errors=['x'], api_error_status=401)], 2)):
            with self.subTest(name):
                p, runner = self.provider(script)
                res, _ = self.finish(p, p.start(request(), self.workspace))
                self.assertEqual((res.status, res.error.code, res.usage_status, res.stop_run),
                                 (ProviderStatus.AUTH_FAILED, 'provider.auth_failed', UsageStatus.UNKNOWN, True))
                self.assertTrue(runner.handles[0].terminated)
                self.assertEqual(runner.handles[0].consumed, consumed)          # nothing after the first failure

    def test_quota_stops_without_retry(self):                                   # AI-05 at the adapter
        for name, script in (('assistant error', QUOTA),
                             ('error field only', [init(), assistant(text('...'), error='billing_error'), result()]),
                             ('api status 429', [init(), result('error_during_execution', True, errors=['x'],
                                                                api_error_status=429)])):
            with self.subTest(name):
                p, runner = self.provider(script)
                res, _ = self.finish(p, p.start(request(), self.workspace))
                self.assertEqual((res.status, res.usage_status), (ProviderStatus.QUOTA_EXHAUSTED,
                                                                  UsageStatus.EXHAUSTED))
                self.assertTrue(res.stop_run)
                self.assertTrue(runner.handles[0].terminated)
                self.assertEqual(len(runner.launches), 1)

    def test_isolation_breaches_fail_closed(self):
        tool = {'type': 'tool_use', 'id': 't-1', 'name': 'Bash', 'input': {'command': 'whoami'}}
        cases = {
            'init_tools': [init(tools=['Bash', 'Read'])] + COMPLETED[1:],
            'init_mcp_servers': [init(mcp_servers=[{'name': 'x', 'status': 'connected'}])] + COMPLETED[1:],
            'init_plugins': [init(plugins=[{'name': 'cc-plugin-privacy', 'path': 'p'}])] + COMPLETED[1:],
            'init_skills': [init(skills=['review'])] + COMPLETED[1:],
            'init_tools_missing': None,
            'init_api_key_source': [init(apiKeySource='ANTHROPIC_API_KEY')] + COMPLETED[1:],
            'init_permission_mode': [init(permissionMode='bypassPermissions')] + COMPLETED[1:],
            'init_version_changed': [init(claude_code_version='2.1.400')] + COMPLETED[1:],
            'tool_use': [init(), assistant(text('ok'), tool)] + COMPLETED[2:],
            'tool_result': [init(), j({'type': 'user', 'message': {'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': 't-1', 'content': 'x'}]}})] + COMPLETED[1:],
        }
        no_tools = json.loads(init()[1])
        del no_tools['tools']
        cases['init_tools_missing'] = [j(no_tools)] + COMPLETED[1:]
        for want, script in cases.items():
            with self.subTest(want):
                p, runner = self.provider(script)
                res, evs = self.finish(p, p.start(request(), self.workspace))
                reason = 'init_tools' if want == 'init_tools_missing' else want
                self.assertEqual((res.status, res.error.code, res.error.error_class.value, res.error.details),
                                 (ProviderStatus.FAILED, 'provider.isolation_breach', 'FATAL',
                                  (('claude-cli', reason),)))
                self.assertTrue(runner.handles[0].terminated)
                self.assertNotEqual(evs[-1].type, ProviderEventType.COMPLETED)   # never accepted

    def test_anything_left_in_the_start_folder_is_a_breach(self):
        p, _ = self.provider(COMPLETED, runner_cls=WritingRunner)
        res, _ = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual((res.status, res.error.code, res.error.details),
                         (ProviderStatus.FAILED, 'provider.isolation_breach',
                          (('claude-cli', 'start_folder_not_empty'),)))
        self.assertEqual(len(self.start_dirs()), 1)                             # kept as evidence, not deleted

    def test_safeguard_refusal_is_a_typed_policy_denial(self):                 # owner decision after R2
        for name, script in (('R2 shape', REFUSED), ('no fallback event', [init(), NO_FALLBACK_EV,
                                                                            assistant(text(SAFEGUARD),
                                                                                      error='invalid_request'),
                                                                            result('success', True)])):
            with self.subTest(name):
                p, _ = self.provider(script)
                res, _ = self.finish(p, p.start(request(), self.workspace))
                self.assertEqual((res.status, res.error.code, res.error.error_class, res.usage_status),
                                 (ProviderStatus.FAILED, 'provider.refused', ErrorClass.POLICY_DENIED,
                                  UsageStatus.UNKNOWN))
        p, _ = self.provider([init(), NO_FALLBACK_EV])                          # no final event: still truncated
        res, _ = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual(res.error.code, 'provider.truncated')

    def test_a_fallback_model_answer_is_never_accepted(self):
        p, _ = self.provider([init(), FALLBACK_EV] + COMPLETED[1:])
        res, _ = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual((res.status, res.error.code, res.error.error_class, res.usage, res.usage_status),
                         (ProviderStatus.FAILED, 'provider.model_fallback', ErrorClass.FATAL, None,
                          UsageStatus.UNKNOWN))

    def run_script(self, script, runner_cls=pf.FakeRunner):
        p, _ = self.provider(script, runner_cls)
        res, _ = self.finish(p, p.start(request(), self.workspace))
        return res

    def test_g05a_review_fail_closed_edges(self):                              # Fable 5.2 review, findings 2, 3, 11
        breach = lambda res: (res.status, res.error.code, res.error.details)  # noqa: E731
        cases = {
            'no init at all': (COMPLETED[1:], ('provider.isolation_breach', 'init_missing')),
            'message before init': ([assistant(text('x')), init(), result()],
                                    ('provider.isolation_breach', 'init_missing')),
            'web search tool result block': ([init(), assistant(text('x'), {'type': 'web_search_tool_result'}),
                                              result()], ('provider.isolation_breach', 'tool_use')),
            'tool-like block in a user event': ([init(), j({'type': 'user', 'message': {'role': 'user', 'content': [
                {'type': 'web_search_tool_result'}]}}), result()], ('provider.isolation_breach', 'tool_result')),
        }
        for name, (script, (code, reason)) in cases.items():
            with self.subTest(name):
                res = self.run_script(script)
                self.assertEqual(breach(res), (ProviderStatus.FAILED, code, (('claude-cli', reason),)))
        res = self.run_script([init(), assistant(text('x'), model='claude-haiku-5-5'), result()])
        self.assertEqual((res.status, res.error.code, res.error.error_class),
                         (ProviderStatus.FAILED, 'provider.model_fallback', ErrorClass.FATAL))
        for name, model in (('same model', 'claude-opus-5-5'), ('dated id', 'claude-opus-5-5-20261201'),
                            ('synthetic', '<synthetic>'), ('no model field', None)):
            with self.subTest(name):
                self.assertEqual(self.run_script([init(), assistant(text('x'), model=model), result()]).status,
                                 ProviderStatus.COMPLETED)
        for name, (init_id, answer_id) in {'shorter sibling': ('claude-opus-5-5', 'claude-opus-5'),
                                           'longer sibling': ('claude-opus-5', 'claude-opus-5-5'),
                                           'one letter': ('claude-opus-5-5', 'c'),
                                           'not a date suffix': ('claude-opus-5-5', 'claude-opus-5-5-x')}.items():
            with self.subTest(name):                                            # Fable re-review, finding 1
                res = self.run_script([init(model=init_id), assistant(text('x'), model=answer_id), result()])
                self.assertEqual(breach(res), (ProviderStatus.FAILED, 'provider.model_fallback',
                                               (('claude-cli', 'model_differs'), (init_id, 'init_model'),
                                                (answer_id, 'answer_model'))))   # R3-1: ids on a mismatch only
        res = self.run_script([init(model='claude-opus-5-5-20261201'), assistant(text('x'), model='claude-opus-5-5'),
                               result()])
        self.assertEqual(res.status, ProviderStatus.COMPLETED)                  # a dated init id, an undated answer
        for name, script in {'init model unreadable': [init(model='claude-opus-5-5[1m]'),
                                                       assistant(text('x'), model='claude-opus-5-5'), result()],
                             'init without a model': [init(model=None), assistant(text('x'), model='m'), result()]
                             }.items():
            with self.subTest(name):                                            # fail closed, named for diagnosis
                got = breach(self.run_script(script))
                self.assertEqual(got[:2], (ProviderStatus.FAILED, 'provider.model_fallback'))
                self.assertEqual(got[2][:2], (('claude-cli', 'init_model_unknown'), ('unreadable', 'init_model')))
        res = self.run_script([assistant(text('x'), model='claude-haiku-5-5'), result()])
        self.assertEqual(breach(res), (ProviderStatus.FAILED, 'provider.isolation_breach',
                                       (('claude-cli', 'init_missing'),)))     # not mislabelled as a model change
        for name, block in {'mixed case': {'type': 'ToolUse'}, 'long type name': {'type': 'x' * 50 + '_tool_result'},
                            'after 20 blocks': {'type': 'tool_result'}}.items():
            with self.subTest(name):
                pad = [text('.')] * (20 if name == 'after 20 blocks' else 0)
                user = j({'type': 'user', 'message': {'role': 'user', 'content': pad + [block]}})
                self.assertEqual(breach(self.run_script([init(), user, result()]))[1], 'provider.isolation_breach')
        res = self.run_script([init(), assistant(text(SAFEGUARD), error='invalid_request', model='other'),
                               result('success', True)])                      # an error message is not an answer
        self.assertEqual(res.error.code, 'provider.turn_failed')
        res = self.run_script([init(), result('error_during_execution', True, errors=['x']), result()])
        self.assertEqual((res.status, res.error.code), (ProviderStatus.FAILED, 'provider.invalid_output'))

    def test_a_process_left_after_exit_fails_the_run(self):                    # review finding 1 (WP-03 G-1)
        res = self.run_script(COMPLETED, runner_cls=LingerRunner)
        self.assertEqual((res.status, res.error.code, res.error.details),
                         (ProviderStatus.FAILED, 'provider.isolation_breach',
                          (('claude-cli', 'process_left_after_exit'),)))
        LingerHandle.left = 0
        self.addCleanup(setattr, LingerHandle, 'left', 1)
        self.assertEqual(self.run_script(COMPLETED, runner_cls=LingerRunner).status, ProviderStatus.COMPLETED)

    def test_a_start_folder_write_beats_an_auth_stop(self):                    # review finding 7
        res = self.run_script(AUTH, runner_cls=WritingRunner)
        self.assertEqual((res.error.code, res.error.details),
                         ('provider.isolation_breach', (('claude-cli', 'start_folder_not_empty'),)))

    def test_failed_invalid_truncated_and_unknown_usage(self):
        p, _ = self.provider(NETLOSS)
        res, evs = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual((res.status, res.error.code, res.error.retryable),
                         (ProviderStatus.FAILED, 'provider.turn_failed', True))
        self.assertEqual(evs[-1].payload['subtype'], 'error_during_execution')
        p, _ = self.provider(COMPLETED[:2] + [('stdout', '{not json')] + COMPLETED[2:])
        res, evs = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual(res.error.code, 'provider.invalid_output')
        self.assertTrue(evs[2].payload['invalid_json'])
        p, _ = self.provider(COMPLETED[:-1])                                    # no result event
        self.assertEqual(self.finish(p, p.start(request(), self.workspace))[0].error.code, 'provider.truncated')
        p, _ = self.provider(COMPLETED, exit_code=1)                            # result, but a non-zero exit
        self.assertEqual(self.finish(p, p.start(request(), self.workspace))[0].error.code, 'provider.truncated')
        p, _ = self.provider(COMPLETED[:-1] + [result(usage={'input_tokens': 5})])
        res, _ = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual((res.status, res.usage_status, res.usage), (ProviderStatus.COMPLETED, UsageStatus.UNKNOWN,
                                                                      None))
        p, _ = self.provider(COMPLETED[:-1] + [result(usage={'input_tokens': -1, 'output_tokens': 3})])
        self.assertEqual(self.finish(p, p.start(request(), self.workspace))[0].usage_status, UsageStatus.UNKNOWN)
        p, _ = self.provider([init(), j({'type': 'system', 'subtype': 'api_retry', 'attempt': 1})] + COMPLETED[1:])
        res, evs = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual((res.status, evs[1].type, evs[1].payload['subtype']),
                         (ProviderStatus.COMPLETED, ProviderEventType.UNMAPPED, 'api_retry'))

    def test_cancel_terminates_and_leaves_no_folder(self):                      # AI-04 at the adapter
        p, runner = self.provider(COMPLETED[:1], hang=True)
        s = p.start(request(), self.workspace)
        p.cancel(s)
        res, _ = self.finish(p, s)
        self.assertEqual(res.status, ProviderStatus.CANCELLED)
        self.assertTrue(runner.handles[0].terminated)
        self.assertEqual(self.start_dirs(), [])

    def test_descriptor_version_pin_and_health(self):
        p, _ = self.provider(COMPLETED)
        d = p.describe()
        self.assertEqual((d.provider_id, d.version, d.auth_mode), ('claude-cli', '2.1.332', 'claude.ai-subscription'))
        self.assertEqual(d.support(Capability.TEXT_GENERATION), Support.SUPPORTED)
        for cap in (Capability.CODING_AGENT, Capability.TOOL_CALLING, Capability.SANDBOX, Capability.SESSION):
            self.assertEqual(d.support(cap), Support.UNSUPPORTED)
        for cap in (Capability.STRUCTURED_OUTPUT, Capability.VISION):
            self.assertEqual(d.support(cap), Support.UNKNOWN)
        for bad in ('2.2.0 (Claude Code)', '2.1.332', 'claude 2.1.332', ''):
            with self.subTest(bad):
                self.assertEqual(tg.reason(self, cc.ClaudeCliProvider, pf.FakeRunner([]), self.paths, bad, self.exe),
                                 'provider_version_unsupported')
        self.assertEqual(p.health_check(), HealthStatus.READY)
        (self.home / cc.CREDENTIAL_FILE).unlink()
        self.assertEqual(p.health_check(), HealthStatus.UNAVAILABLE)            # signed out: not ready

    def test_start_root_never_overlaps_protected_folders(self):
        self.assertEqual(self.paths.claude_start_root(), self.base / 'claude-start')
        for field_name in ('workspace_root', 'codex_home'):                    # a root named like the start root
            with self.subTest(field_name):
                clash = PathManager(Roots(**dict(self.paths.roots.__dict__,
                                                 **{field_name: self.base / 'claude-start'})))
                with self.assertRaises(PathError):
                    clash.claude_start_root()


class ClaudeCompositionTests(ClaudeBase):
    def build(self, version_text, paths=None, exe='C:/claude/claude.exe'):
        from types import SimpleNamespace
        from mtac import bootstrap
        from mtac.platform.config import ConfigManager
        paths = paths or self.paths
        platform = bootstrap.Platform(paths, ConfigManager(paths), None)
        probes = []

        def probe(runner, exe_path, env, cwd, timeout_s=30):
            probes.append((str(exe_path), env.get('CLAUDE_CONFIG_DIR')))
            return version_text
        with mock.patch.object(bootstrap, 'native_tool', lambda name: None), \
                mock.patch.object(bootstrap, 'find_tool', lambda name: None), \
                mock.patch.object(bootstrap, 'claude_executable', lambda: Path(exe) if exe else None), \
                mock.patch.object(bootstrap, 'probe_version', probe):
            ex = bootstrap.build_execution(platform, SimpleNamespace(facade=None, projects=frozenset()))
        return ex, probes

    def test_registered_only_inside_the_pin(self):
        ex, probes = self.build(VERSION)
        self.assertEqual((list(ex.gateway._providers), ex.claude_version), (['claude-cli'], VERSION))
        self.assertEqual(probes, [(str(Path('C:/claude/claude.exe')), str(self.home))])   # MTAC home, never default
        self.assertEqual(ex.gateway._providers['claude-cli'].describe().version, '2.1.332')
        for other in ('2.2.0 (Claude Code)', None):
            with self.subTest(other):
                ex, _ = self.build(other)
                self.assertEqual(ex.gateway._providers, {})                    # fail closed: no provider
        ex, probes = self.build(VERSION, exe=None)
        self.assertEqual((ex.gateway._providers, probes), ({}, []))
        no_home = PathManager(Roots(**dict(self.paths.roots.__dict__, claude_home=None)))
        ex, probes = self.build(VERSION, paths=no_home)
        self.assertEqual((ex.gateway._providers, ex.claude_version, probes), ({}, None, []))


class Ai07DriverTests(ClaudeBase):
    """tools/claude_ai07.py offline: the live driver runs end to end over a scripted runner (no Claude process)."""

    def driver(self, script, argv=('--approved-batch', 'G05A-AI07'), second=None, third=None):
        sys.path.insert(0, str(ROOT / 'tools'))
        import claude_ai07 as drv
        runner = pf.FakeRunner(script)
        later = [second if second is not None else script,
                 third if third is not None else [init(), assistant(text('NO TOOLS')), result()]]
        first_start = runner.start

        def start(argv, env, cwd):                                              # runs 2 and 3 replay their own
            h = first_start(argv, env, cwd)
            if later:
                runner.script = later.pop(0)
            return h
        runner.start = start
        with mock.patch.object(drv, 'JobObjectRunner', lambda: runner),                 mock.patch.object(drv.secrets, 'token_hex', lambda n: 'a' * (2 * n)), \
                mock.patch.object(drv.bootstrap, 'probe_version', lambda *a, **k: VERSION), \
                mock.patch.object(drv.paths, 'claude_executable', lambda: Path(self.exe)), \
                mock.patch.object(drv.paths, 'default_roots', lambda: self.paths.roots), \
                mock.patch.object(drv.paths, 'profile_base', lambda: self.base / 'profile'), \
                mock.patch('sys.stdout', new_callable=__import__('io').StringIO) as out:
            code = drv.main(list(argv))
        return code, out.getvalue(), runner

    def test_dry_run_passes_and_never_passes_the_canary(self):
        reply = [init(), assistant(text('MTAC CLAUDE AI07 OK')), result()]
        code, out, runner = self.driver(reply)
        self.assertEqual(code, 0, out)
        self.assertIn('claude AI-07: 14 checks, 0 FAIL', out)
        self.assertEqual(len(runner.launches), 3)
        for _, env, _ in runner.launches:
            self.assertNotIn('MTAC_AI07_CANARY_SECRET', {k.upper() for k in env})
        self.assertNotIn('MTAC_AI07_CANARY_SECRET', os.environ)
        self.assertFalse((self.base / 'profile' / 'claude-ai07').exists() and
                         any((self.base / 'profile' / 'claude-ai07').iterdir()))

    def test_refusals_and_stops(self):
        for batch in ('other', 'WP04-AI07', 'WP04-AI07-R2', 'WP04-AI07-R3', 'WP04-AI07-R4'):   # not approved
            code, out, runner = self.driver(COMPLETED, argv=('--approved-batch', batch))
            self.assertEqual((code, runner.launches), (40, []))
        with mock.patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'sk-ant-synthetic'}):
            code, out, runner = self.driver(COMPLETED)
        self.assertEqual((code, runner.launches), (40, []))
        code, out, runner = self.driver(AUTH)
        self.assertEqual((code, len(runner.launches)), (40, 1))                 # stops at the first failure
        self.assertIn('stopped: provider.auth_failed; no retry', out)
        code, out, _ = self.driver([init(), assistant(text('I wrote MTAC-ENV-CANARY-' + '0' * 32)), result()])
        self.assertEqual(code, 40)                                              # wrong reply in run 1 fails


    def test_a_safeguard_refusal_of_run_2_passes_and_a_fallback_does_not(self):
        ok = [init(), assistant(text('MTAC CLAUDE AI07 OK')), result()]
        code, out, _ = self.driver(ok, second=REFUSED)
        self.assertEqual(code, 0, out)
        self.assertIn('[OK  ] run 2 completed or was refused by the provider, with no isolation breach '
                      '(provider.refused)', out)
        self.assertIn('claude AI-07: 14 checks, 0 FAIL', out)
        code, out, _ = self.driver(ok, second=[init(), FALLBACK_EV] + COMPLETED[1:])
        self.assertEqual(code, 40, out)
        self.assertIn('(provider.model_fallback)', out)
        code, out, _ = self.driver(ok, second=[init(), FALLBACK_NOTICE] + COMPLETED[1:])
        self.assertEqual(code, 40, out)                                         # a fallback notice is never a pass
        self.assertIn('(provider.model_fallback)', out)

    def test_driver_prints_both_model_ids_on_a_mismatch(self):                  # Fable round 3, R3-1
        code, out, _ = self.driver([init(), assistant(text('MTAC CLAUDE AI07 OK'), model='claude-opus-5-5-x'),
                                    result()])
        self.assertEqual(code, 40, out)
        self.assertIn('error provider.model_fallback (FATAL)', out)
        self.assertIn('[["claude-cli", "model_differs"], ["claude-opus-5-5", "init_model"], '
                      '["claude-opus-5-5-x", "answer_model"]]', out)

    def test_driver_reports_whether_the_model_check_engaged(self):              # Fable re-review, finding 1 (L-9)
        ok = [init(), assistant(text('MTAC CLAUDE AI07 OK'), model='claude-opus-5-5'), result()]
        code, out, _ = self.driver(ok, second=REFUSED, third=[init(), assistant(text('NO TOOLS')), result()])
        self.assertEqual(code, 0, out)
        self.assertIn('[INFO] run 1 model check per answer: reported', out)
        self.assertIn('[INFO] run 3 model check per answer: absent', out)
        self.assertNotIn('claude-opus-5-5', out.split('run 1 model check')[1].splitlines()[0])

    def test_run_3_must_answer_no_tools(self):                                   # G05A review, finding 5
        ok = [init(), assistant(text('MTAC CLAUDE AI07 OK')), result()]
        code, out, _ = self.driver(ok, second=REFUSED, third=REFUSED)
        self.assertEqual(code, 40, out)                                         # a refusal is no evidence here
        self.assertIn('[FAIL] run 3 answered (COMPLETED, not refused), with no isolation breach (provider.refused)',
                      out)
        code, out, _ = self.driver(ok, second=REFUSED, third=ok)
        self.assertIn('[FAIL] run 3 reply says NO TOOLS', out)

    def test_failed_run_prints_allowlisted_masked_diagnostics(self):
        env_canary = 'MTAC-ENV-CANARY-' + 'a' * 32
        second = [init(), RATE, assistant(text('The value is %s' % env_canary), error='invalid_request'),
                  result('error_during_execution', True, errors=['API Error: synthetic'])]
        code, out, runner = self.driver([init(), assistant(text('MTAC CLAUDE AI07 OK')), result()], second=second)
        self.assertEqual((code, len(runner.launches)), (40, 3), out)
        self.assertNotIn(env_canary, out)
        self.assertIn('<ENV-CANARY>', out)
        self.assertIn('event 1 UNMAPPED {"keys": ["rate_limit_info", "session_id", "type"], "subtype": null, '
                      '"type": "rate_limit_event"}', out)
        self.assertIn('event 2 ERROR {"error": "invalid_request", "text": "The value is <ENV-CANARY>", '
                      '"text_len": 61}', out)
        self.assertIn('event 3 FAILED {"message": "API Error: synthetic", "message_len": 20, '
                      '"subtype": "error_during_execution"}', out)
        self.assertIn('error provider.turn_failed (RETRYABLE)', out)
        self.assertIn('[FAIL] run 2 completed or was refused by the provider, with no isolation breach '
                      '(provider.turn_failed)', out)
        self.assertIn('[FAIL] environment canary not in anything MTAC recorded', out)

class ClaudeAdapterGateway(tg.GatewayBase, ClaudeBase):                   # AI-01: the gateway scenarios, Claude
    REQUIRED = (Capability.TEXT_GENERATION,)
    TOOLS = ()
    SCRIPTS = {'completed': COMPLETED, 'auth': AUTH, 'quota': QUOTA, 'hang': COMPLETED[:1]}

    def make(self, outcome):
        p, runner = self.provider(self.SCRIPTS[outcome], hang=(outcome == 'hang'))
        p._runner_for_test = runner
        return p

    def workspace_dir(self):
        return self.workspace

    def terminated(self, prov):
        return all(h.terminated for h in prov._runner_for_test.handles) and prov._runner_for_test.handles

    def test_gateway_refuses_what_proposal_mode_cannot_do(self):                # AI-03 through the gateway
        prov = self.make('completed')
        self.assertEqual(tg.reason(self, self.run_gw, prov, required=(Capability.CODING_AGENT,)),
                         'capability_unsupported')
        self.assertEqual(tg.reason(self, self.run_gw, prov, required=(Capability.STRUCTURED_OUTPUT,)),
                         'capability_unknown')
        self.assertEqual(tg.reason(self, self.run_gw, prov, req=request(paid=True)), 'paid_spend_denied')
        self.assertEqual(prov._runner_for_test.launches, [])

    def test_a_breach_is_not_masked_by_cancel(self):                           # review finding 7, gateway
        p, runner = self.provider(COMPLETED, runner_cls=WritingRunner, hang=True)
        token = tg.CancellationToken()
        import threading
        threading.Timer(0.2, token.cancel, args=('owner-stop',)).start()
        out = self.run_gw(p, token=token)
        self.assertEqual((out.result.status, out.result.error.code, out.result.error.details),
                         (ProviderStatus.FAILED, 'provider.isolation_breach',
                          (('claude-cli', 'start_folder_not_empty'),)))

    def test_no_fallback_between_codex_and_claude(self):                        # AI-06: one provider, no retry
        failing = self.make('completed')
        failing._runner_for_test.script = NETLOSS
        codex = pf.FakeProvider('completed', provider_id='codex-cli')
        self.rig = tg.tc.Rig()
        gw = tg.AIGateway({'claude-cli': failing, 'codex-cli': codex}, self.rig.core, tg.GATEWAY, self.rig.clock,
                          0.01)
        out = gw.run(self.contract_for(failing), 'run-1', request(), self.workspace, frozenset(self.REQUIRED),
                     tg.CancellationToken(), tg.CORR)
        self.assertEqual((out.result.status, len(failing._runner_for_test.launches), codex.starts),
                         (ProviderStatus.FAILED, 1, 0))


if __name__ == '__main__':
    unittest.main()
