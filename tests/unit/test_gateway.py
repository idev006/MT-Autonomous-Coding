"""WP-P03-07 AI gateway and Codex CLI adapter, offline (AI-01..06). No provider process is ever started: the Codex
adapter runs over a scripted ProcessRunner replaying the shapes of real codex-cli 0.147 output from P01."""
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(HERE))

import contract_fixtures as cf                                                             # noqa: E402
import provider_fakes as pf                                                                # noqa: E402
import test_core as tc                                                                     # noqa: E402
from mtac.core.gateway import AIGateway                                                    # noqa: E402
from mtac.domain.contract import ProviderRef                                               # noqa: E402
from mtac.platform.paths import PathManager, Roots, child_environment                     # noqa: E402
from mtac.ports.engine import CancellationToken, HealthStatus                              # noqa: E402
from mtac.ports.messages import Caller, ContractError, Role, thaw_json                    # noqa: E402
from mtac.ports.provider import (Budget, Capability, DataClass, ProviderEventType,         # noqa: E402
                                 ProviderRequest, ProviderStatus, UsageStatus, capabilities_hash)
from mtac.providers import codex_cli as cx                                                 # noqa: E402

WINDOWS = os.name == 'nt'
GATEWAY = Caller('core.gateway', frozenset({Role.GATEWAY}), frozenset({'demo'}))
FAR = datetime(2999, 1, 1, tzinfo=timezone.utc)
CORR = '00000000-0000-4000-8000-0000000000c1'


def request(tools=('workspace.write',), paid=False, deadline=FAR, data=DataClass.INTERNAL):
    return ProviderRequest('req-1', 'Add a double-booking check and its test.', tools, deadline, data,
                           Budget(600, paid_spend_allowed=paid))


def reason(test, fn, *a, **kw):
    with test.assertRaises(ContractError) as cm:
        fn(*a, **kw)
    return cm.exception.reason


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class AdapterBase(unittest.TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp(prefix='mtac gateway ทดสอบ '))
        self.addCleanup(shutil.rmtree, base, True)
        self.base = base
        self.paths = PathManager(Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'config',
                                       data_dir=base / 'data', cache_dir=base / 'cache', logs_dir=base / 'logs',
                                       temp_dir=base / 'tmp', workspace_root=base / 'ws',
                                       codex_home=base / 'mtac-codex-home'))
        self.workspace = base / 'ws' / 'demo'
        self.workspace.mkdir(parents=True)

    def provider(self, script, **kw):
        runner = pf.FakeRunner(script, **kw)
        return cx.CodexCliProvider(runner, self.paths, 'codex-cli 0.147.0', default_home=self.base / '.codex',
                                   poll_s=0.01), runner

    def finish(self, p, session, timeout=10):
        self.assertTrue(p.wait(session, timeout), 'provider session did not finish')
        return p.result(session), p.events(session, 0)


class CodexAdapterTests(AdapterBase):                                         # AI-02 events, launch policy
    def test_completed_stream_maps_real_event_shapes(self):
        p, runner = self.provider(pf.COMPLETED)
        s = p.start(request(), self.workspace)
        res, evs = self.finish(p, s)
        self.assertEqual((res.status, res.usage_status), (ProviderStatus.COMPLETED, UsageStatus.VERIFIED))
        self.assertEqual(thaw_json(res.usage), {'input_tokens': 1200, 'cached_input_tokens': 300,
                                                'output_tokens': 150})
        self.assertEqual([e.type for e in evs], [ProviderEventType.STARTED, ProviderEventType.STARTED,
                                                 ProviderEventType.TOOL_CALL, ProviderEventType.TOOL_CALL,
                                                 ProviderEventType.FILE_CHANGE, ProviderEventType.FILE_CHANGE,
                                                 ProviderEventType.MESSAGE, ProviderEventType.COMPLETED])
        self.assertEqual([e.sequence for e in evs], list(range(1, 9)))
        self.assertEqual(thaw_json(evs[5].payload)['changes'], [{'path': 'src/booking.py', 'kind': 'update'}])
        self.assertEqual(evs[3].payload['exit_code'], 0)
        self.assertTrue(all(e.session_id == s for e in evs))
        argv, env, cwd = runner.launches[0]
        self.assertEqual((argv[1], argv[argv.index('-s') + 1], cwd), ('exec', 'workspace-write', self.workspace))
        self.assertEqual(argv[-2:], ('--', request().task))                 # task can never become a flag

    def test_stop_on_the_first_401(self):                                    # G01 carried-forward constraint
        p, runner = self.provider(pf.AUTH_401)
        res, evs = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual((res.status, res.error.code, res.usage_status),
                         (ProviderStatus.AUTH_FAILED, 'provider.auth_failed', UsageStatus.UNKNOWN))
        self.assertTrue(res.stop_run)
        h = runner.handles[0]
        self.assertTrue(h.terminated)
        self.assertEqual(h.consumed, 3)                    # 2 events + the first 401 line; 9 retries never read

    def test_network_loss_quota_invalid_truncated_and_unknown(self):
        p, _ = self.provider(pf.NETLOSS)
        res, _ = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual((res.status, res.error.code, res.error.retryable),
                         (ProviderStatus.FAILED, 'provider.turn_failed', True))
        p, runner = self.provider(pf.QUOTA)
        res, _ = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual((res.status, res.usage_status), (ProviderStatus.QUOTA_EXHAUSTED, UsageStatus.EXHAUSTED))
        self.assertTrue(runner.handles[0].terminated)
        p, _ = self.provider(pf.COMPLETED[:3] + [('stdout', '{not json')] + pf.COMPLETED[3:])
        res, evs = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual(res.error.code, 'provider.invalid_output')
        self.assertTrue(evs[3].payload['invalid_json'])
        p, _ = self.provider(pf.COMPLETED[:-1])                               # no turn.completed
        self.assertEqual(self.finish(p, p.start(request(), self.workspace))[0].error.code, 'provider.truncated')
        odd = pf.j({'type': 'item.completed', 'item': {'id': 'w', 'type': 'web_search', 'query': 'x'}})
        p, _ = self.provider(pf.COMPLETED[:-1] + [odd] + pf.COMPLETED[-1:])
        res, evs = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual(res.status, ProviderStatus.COMPLETED)              # kept, not dropped or guessed
        unmapped = [e for e in evs if e.type is ProviderEventType.UNMAPPED][0]
        self.assertEqual((unmapped.payload['item_type'], len(unmapped.payload['raw_sha256'])), ('web_search', 64))

    def test_usage_is_never_invented_and_patch_rejection_is_derived(self):
        no_usage = pf.COMPLETED[:-1] + [pf.j({'type': 'turn.completed', 'usage': {'input_tokens': 5}})]
        p, _ = self.provider(no_usage)
        res, _ = self.finish(p, p.start(request(), self.workspace))
        self.assertEqual((res.status, res.usage_status, res.usage), (ProviderStatus.COMPLETED, UsageStatus.UNKNOWN,
                                                                      None))
        p, _ = self.provider([pf.COMPLETED[0], ('stderr', 'apply_patch: patch rejected: path outside workspace')]
                             + pf.COMPLETED[1:])
        _, evs = self.finish(p, p.start(request(), self.workspace))
        derived = [e for e in evs if e.payload.get('derived') == 'patch.rejected']
        self.assertEqual(derived[0].payload['message'], 'path outside workspace')

    def test_read_only_when_writing_is_not_permitted(self):
        p, runner = self.provider(pf.COMPLETED)
        self.finish(p, p.start(request(tools=('tests.run',)), self.workspace))
        argv = runner.launches[0][0]
        self.assertEqual(argv[argv.index('-s') + 1], 'read-only')

    def test_launch_policy_fails_closed_before_any_spawn(self):
        p, runner = self.provider(pf.COMPLETED)
        good = p.build_argv(request(), self.workspace)
        env = {'CODEX_HOME': str(self.paths.codex_home())}
        home, default = self.paths.codex_home(), self.base / '.codex'
        cx.check_launch(good, env, home, default)                           # control: the real argv passes
        bad = {
            'forbidden_flag': good[:2] + ('--dangerously-bypass-approvals-and-sandbox',) + good[2:],
            'missing_required_flag': tuple(a for a in good if a != '--ephemeral'),
            'sandbox_mode_not_allowed': tuple('danger-full-access' if a == 'workspace-write' else a for a in good),
            'config_key_not_allowlisted': good[:2] + ('-c', 'model_provider="oss"') + good[2:],
            'config_value_not_allowed': tuple('windows.sandbox="unelevated"' if a == 'windows.sandbox="elevated"'
                                              else a for a in good),
        }
        for want, argv in bad.items():
            with self.subTest(want):
                self.assertEqual(reason(self, cx.check_launch, argv, env, home, default), 'launch_policy:' + want)
        # WP-P03-10 L5-2: the MTAC workspace has no .git, so Codex's own repo check must be skipped explicitly
        self.assertIn('--skip-git-repo-check', good)
        no_skip = tuple(a for a in good if a != '--skip-git-repo-check')
        self.assertEqual(reason(self, cx.check_launch, no_skip, env, home, default),
                         'launch_policy:missing_required_flag')
        self.assertEqual(reason(self, cx.check_launch, good, {}, home, default), 'launch_policy:codex_home_unset')
        self.assertEqual(reason(self, cx.check_launch, good, {'CODEX_HOME': str(default)}, home, default),
                         'launch_policy:codex_home_is_default')
        self.assertEqual(reason(self, p.start, request(paid=True), self.workspace), 'paid_spend_not_supported')
        self.assertEqual(runner.launches, [])                               # nothing was ever spawned

    def test_start_enforces_the_launch_policy(self):
        """start() itself must run the policy: a provider wired to the provider's default home never spawns."""
        default = self.base / '.codex'
        paths = PathManager(Roots(**dict(self.paths.roots.__dict__, codex_home=default)))
        runner = pf.FakeRunner(pf.COMPLETED)
        p = cx.CodexCliProvider(runner, paths, 'codex-cli 0.147.0', default_home=default, poll_s=0.01)
        self.assertEqual(reason(self, p.start, request(), self.workspace), 'launch_policy:codex_home_is_default')
        self.assertEqual(runner.launches, [])

    def test_child_environment_is_an_allowlist(self):
        with mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'sk-synthetic', 'GH_TOKEN': 'ghp-synthetic',
                                          'MY_SECRET': 'x', 'HTTPS_PROXY': 'http://proxy'}):
            p, runner = self.provider(pf.COMPLETED)
            self.finish(p, p.start(request(), self.workspace))
        env = runner.launches[0][1]
        self.assertEqual(env['CODEX_HOME'], str(self.paths.codex_home()))
        for leaked in ('OPENAI_API_KEY', 'GH_TOKEN', 'MY_SECRET', 'HTTPS_PROXY'):
            self.assertNotIn(leaked, env)
        upper = {k.upper(): v for k, v in env.items()}             # Windows env names are case-insensitive
        self.assertEqual(upper.get('SYSTEMROOT'), os.environ.get('SystemRoot'))   # what Windows needs is kept
        self.assertNotIn('OPENAI_API_KEY', child_environment())

    def test_version_pin_and_default_home(self):
        self.assertEqual(reason(self, cx.CodexCliProvider, pf.FakeRunner([]), self.paths, 'codex-cli 0.148.0'),
                         'provider_version_unsupported')
        self.assertEqual(reason(self, cx.parse_version, 'codex 1.0'), 'provider_version_unsupported')
        from mtac.platform.paths import PathError, default_codex_home
        bad = PathManager(Roots(**dict(self.paths.roots.__dict__, codex_home=default_codex_home())))
        with self.assertRaises(PathError):
            bad.codex_home()


class GatewayBase:
    """Gateway scenarios run against a provider factory; subclasses supply the fake, the Codex adapter or the Claude
    adapter (WP-P05A-04). REQUIRED and TOOLS are what each provider is asked for: a PROPOSAL-mode provider gets text
    generation and no tools."""
    REQUIRED = (Capability.CODING_AGENT,)
    TOOLS = ('workspace.write',)

    def contract_for(self, provider):
        d = provider.describe()
        return cf.demo_contract('demo', provider=ProviderRef(d.provider_id, d.version, capabilities_hash(d)))

    def gateway(self, provider):
        self.rig = tc.Rig()
        return AIGateway({provider.describe().provider_id: provider}, self.rig.core, GATEWAY, self.rig.clock,
                         poll_s=0.01)

    def run_gw(self, provider, req=None, required=None, token=None, contract=None):
        gw = self.gateway(provider)
        return gw.run(contract or self.contract_for(provider), 'run-1', req or request(tools=self.TOOLS),
                      self.workspace_dir(), frozenset(self.REQUIRED if required is None else required),
                      token or CancellationToken(), CORR)

    def test_completed(self):                                               # AI-01 parity
        out = self.run_gw(self.make('completed'))
        self.assertEqual(out.result.status, ProviderStatus.COMPLETED)
        self.assertEqual([e.sequence for e in out.events], list(range(1, len(out.events) + 1)))

    def test_auth_failure_stops_the_run(self):
        out = self.run_gw(self.make('auth'))
        self.assertEqual((out.result.status, out.result.stop_run), (ProviderStatus.AUTH_FAILED, True))

    def test_quota_exhaustion_stops_and_is_published(self):                # AI-05
        out = self.run_gw(self.make('quota'))
        self.assertEqual((out.result.status, out.result.usage_status),
                         (ProviderStatus.QUOTA_EXHAUSTED, UsageStatus.EXHAUSTED))
        ev = [e for e in self.rig.core.events(tc.OWNER, 'project:demo', 0, 50) if e.topic == 'provider.quota_exhausted']
        self.assertEqual((len(ev), ev[0].source, ev[0].payload['usage_status'], ev[0].correlation_id),
                         (1, 'core.gateway', 'EXHAUSTED', CORR))

    def test_cancellation_and_deadline(self):                               # AI-04
        token = CancellationToken()
        token.cancel('owner-stop')
        with self.assertRaises(ContractError):
            self.run_gw(self.make('hang'), token=token)                     # cancelled before start: no launch
        token = CancellationToken()
        prov = self.make('hang')
        import threading
        threading.Timer(0.2, token.cancel, args=('owner-stop',)).start()
        out = self.run_gw(prov, token=token)
        self.assertEqual(out.result.status, ProviderStatus.CANCELLED)
        self.assertTrue(self.terminated(prov))
        prov = self.make('hang')
        gw = self.gateway(prov)                                     # the rig clock is fixed at 09:00 UTC ...
        self.rig.clock.now = datetime(2026, 12, 1, 9, 0, 2, tzinfo=timezone.utc)   # ... and now past the deadline
        out = gw.run(self.contract_for(prov), 'run-1', request(tools=self.TOOLS, deadline=datetime(
                         2026, 12, 1, 9, 0, 1, tzinfo=timezone.utc)),
                     self.workspace_dir(), frozenset(self.REQUIRED), CancellationToken(), CORR)
        self.assertEqual(out.result.status, ProviderStatus.TIMED_OUT)
        self.assertTrue(self.terminated(prov))


class FakeProviderGateway(GatewayBase, unittest.TestCase):
    def make(self, outcome):
        return pf.FakeProvider(outcome)

    def workspace_dir(self):
        return Path('C:/synthetic/ws')

    def terminated(self, prov):
        return prov.cancels >= 1

    def test_policy_refusals_and_no_fallback(self):                        # AI-03, AI-06
        prov = self.make('completed')
        self.assertEqual(reason(self, self.run_gw, prov, required=(Capability.VISION,)), 'capability_unknown')
        self.assertEqual(reason(self, self.run_gw, prov, required=(Capability.RESUME,)), 'capability_unsupported')
        self.assertEqual(reason(self, self.run_gw, prov, req=request(paid=True)), 'paid_spend_denied')
        old = self.contract_for(prov)
        changed = pf.FakeProvider('completed', version='0.147.9')
        self.assertEqual(reason(self, self.run_gw, changed, contract=old), 'provider_version_changed')
        other_caps = cf.demo_contract('demo', provider=ProviderRef('codex-cli', '0.147.0', cf.sha(b'other')))
        self.assertEqual(reason(self, self.run_gw, prov, contract=other_caps), 'provider_capabilities_changed')
        down = pf.FakeProvider('completed', health=HealthStatus.UNAVAILABLE)
        self.assertEqual(reason(self, self.run_gw, down), 'provider_unavailable')
        self.assertEqual(prov.starts + changed.starts + down.starts, 0)    # refused before any start
        failing, backup = pf.FakeProvider('netloss'), pf.FakeProvider('completed', provider_id='backup')
        self.rig = tc.Rig()
        gw = AIGateway({'codex-cli': failing, 'backup': backup}, self.rig.core, GATEWAY, self.rig.clock, 0.01)
        out = gw.run(self.contract_for(failing), 'run-1', request(), self.workspace_dir(),
                     frozenset({Capability.CODING_AGENT}), CancellationToken(), CORR)
        self.assertEqual((out.result.status, failing.starts, backup.starts), (ProviderStatus.FAILED, 1, 0))
        with self.assertRaises(ContractError):
            AIGateway({}, self.rig.core, tc.AGENT, self.rig.clock)

    def test_event_gap_is_invalid_output(self):                             # AI-02
        out = self.run_gw(self.make('gap'))
        self.assertEqual((out.result.status, out.result.error.code), (ProviderStatus.FAILED, 'provider.event_gap'))

    def test_agent_cannot_publish_quota_events(self):
        self.gateway(self.make('quota'))
        with self.assertRaises(ContractError):
            self.rig.core.publish(tc.AGENT, 'provider.quota_exhausted', 'demo', 'run-1',
                                  {'provider_id': 'codex-cli', 'usage_status': 'EXHAUSTED', 'reason': 'x'}, None)


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class CodexAdapterGateway(GatewayBase, AdapterBase):                          # AI-01: same scenarios, real adapter
    SCRIPTS = {'completed': pf.COMPLETED, 'auth': pf.AUTH_401, 'quota': pf.QUOTA, 'hang': pf.COMPLETED[:2]}

    def make(self, outcome):
        p, runner = self.provider(self.SCRIPTS[outcome], hang=(outcome == 'hang'))
        p._runner_for_test = runner
        return p

    def workspace_dir(self):
        return self.workspace

    def terminated(self, prov):
        return all(h.terminated for h in prov._runner_for_test.handles) and prov._runner_for_test.handles


if __name__ == '__main__':
    unittest.main()
