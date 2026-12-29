"""Trusted verifier (WP-P03-09; blueprint §4.6 AES-005 QA-01, §8 SEC-07; ADR-008 independent oracle).

It runs the protected acceptance suite against one exact candidate and records what was observed. Steps, each
failing closed:

1. **Inputs.** The run is active. Its frozen contract binds the acceptance manifest that is active NOW (otherwise
   the suite is stale). The candidate belongs to this run and project, sits on the contract's base commit, and its
   write-once ref still names exactly this commit.
2. **Protected suite before.** IntegrityGuard checks the protected acceptance tree against the approved manifest
   (any change publishes `security.policy_violation`).
3. **Stage.** The candidate is exported from the trusted repository and the oracle is copied, both into the
   trusted verification area. The exact copied bytes are re-hashed here and must equal the manifest (no
   check/copy gap). The expected test set is derived from those bytes.
4. **Run.** The collector runs under a contained process tree with a deadline and cancellation (OraclePort).
5. **Protected suite and candidate after.** The suite is re-checked and the candidate ref re-verified, so
   tampering during the run invalidates the result.
   The staged oracle copy that actually ran is re-checked too (in-process code could rewrite a test module that
   discovery had not imported yet).
6. **Verdict** (mtac.domain.verification) from the observations only: the report bytes, the OS exit code and the
   expected set. Stdout is hashed, never read.

Once `test.started` is published, a `test.completed` follows on every path, including exceptions from the run
or the checks after it (INVALID `run.<reason>`), so a failed re-verification can never leave an earlier PASS of
the same candidate as the latest result.

Every decision after the inputs are known is published as a durable `test.completed` event under the verifier
identity: PASSED, FAILED, INVALID, TIMEOUT or CANCELLED, with counts and hashes. That event is the evidence the
governor requires before a gate can pass.

P06 (WP-P06-06; TD-006 rev 3 + C1–C3, A2): `test.completed` is schema v2 on every path, with `scope`, `task_id` and
`expected_set_sha256`. Without a `VerificationScope` the behaviour is the G03 one (FULL, base = contract base). With
one, the base must equal the scope's expected base (the chain head recorded at attempt start, R13), and a TASK scope
resolves its cumulative oracle references on the staged suite (`suite.missing_oracle` otherwise) and decides PASS on
that set only; every other rule, the control and the exit-code agreement included, is unchanged.
"""
import hashlib
from dataclasses import dataclass

from mtac.domain.common import DomainError
from mtac.domain.manifest import ManifestKind, compare
from mtac.domain.verification import (Counts, Verdict, VerificationStatus, evaluate, expected_tests, ids_sha256,
                                      refs_sha256, resolve_oracles)
from mtac.ports.messages import ContractError, Role


@dataclass(frozen=True)
class VerificationScope:
    """What the core asks the verifier to decide (TD-006 A2). Values come from the trusted store, never an engine."""
    kind: str                        # 'TASK' or 'FULL'
    base_commit: str                 # the only base the candidate may have (chain head at attempt start)
    task_id: str = None              # TASK only
    refs: tuple = ()                 # TASK only: cumulative ((path, test_id), ...)

    def __post_init__(self):
        if self.kind not in ('TASK', 'FULL') or not isinstance(self.base_commit, str) or \
                (self.kind == 'TASK') != (self.task_id is not None) or (self.kind == 'TASK') != bool(self.refs):
            raise ContractError('invalid_scope', 'scope')


@dataclass(frozen=True)
class VerificationOutcome:
    verification_id: str
    verdict: Verdict
    sequence: int                    # stream sequence of the test.completed event
    observation: object = None       # OracleObservation when the collector ran


class TrustedVerifier:
    def __init__(self, facade, store, integrity, oracle, vcs, identity, new_nonce, seal=None):
        """`seal`: the runtime seal checker (TD-017 item 3), wired by the product composition; None only in unit
        rigs that compose the verifier directly."""
        if not identity.has(Role.TRUSTED_VERIFIER):
            raise ContractError('verifier_identity_required', 'identity')
        self._facade, self._store, self._integrity = facade, store, integrity
        self._oracle, self._vcs, self._identity, self._new_nonce = oracle, vcs, identity, new_nonce
        self._seal = seal

    def _seal_reason(self, during_run=False):
        """TD-017 item 3 + R1/R10: None when intact; before staging `runtime.unsealed`/`runtime.modified`
        (SECURITY), after the collector `runtime.modified_during_run` (INTEGRITY)."""
        if self._seal is None:
            return None
        res = self._seal.check()
        if res.ok:
            return None
        return 'runtime.modified_during_run' if during_run else res.reason

    def _complete(self, ctx, verdict, correlation_id, obs=None):
        report = obs.report if obs is not None else None
        c = verdict.counts
        payload = {k: v for k, v in ctx.items() if not k.startswith('_')}
        payload.update(status=verdict.status.value, reason=verdict.reason,
                       exit_code=obs.exit_code if obs is not None else None, expected=c.expected,
                       reported=c.reported, passed=c.passed, failed=c.failed, errors=c.errors, skipped=c.skipped,
                       other=c.other, report_sha256=hashlib.sha256(report).hexdigest() if report is not None else None,
                       output_sha256=obs.output_sha256 if obs is not None else None,
                       collector_sha256=obs.collector_sha256 if obs is not None else None,
                       environment_sha256=obs.environment_sha256 if obs is not None else None,
                       python_version=obs.environment['python_version'] if obs is not None else None,
                       platform=obs.environment['platform'][:128] if obs is not None else None)
        seq = self._facade.publish(self._identity, 'test.completed', ctx['_project'], ctx['_run'], payload,
                                   correlation_id)
        return VerificationOutcome(ctx['verification_id'], verdict, seq, obs)

    def _invalid(self, ctx, reason, correlation_id, counts=Counts()):
        return self._complete(ctx, Verdict(VerificationStatus.INVALID, reason, counts), correlation_id)

    def verify(self, candidate, verification_id, oracle_root, oracle_base, deadline_s, token, correlation_id,
               scope=None):
        project_id, run_id = candidate.project_id, candidate.run_id
        with self._store.read() as r:
            run = r.get_run(project_id, run_id)
            contract = r.contract(run.contract_hash) if run is not None else None
            manifest = r.active_manifest(project_id, ManifestKind.ACCEPTANCE)
        if run is None or contract is None:
            raise ContractError('run.unknown', run_id)
        if not run.active:
            raise ContractError('run.not_active', run_id)
        if manifest is None:
            raise ContractError('no_approved_manifest', ManifestKind.ACCEPTANCE.value)
        ctx = {'_project': project_id, '_run': run_id, 'verification_id': verification_id,
               'candidate_sha': candidate.commit, 'suite_hash': contract.acceptance_manifest_hash,
               'contract_hash': run.contract_hash,
               'scope': scope.kind if scope else 'FULL', 'task_id': scope.task_id if scope else None,
               'expected_set_sha256': refs_sha256(scope.refs) if scope and scope.kind == 'TASK' else None}
        if manifest.hash != contract.acceptance_manifest_hash:
            return self._invalid(ctx, 'suite.stale', correlation_id)
        if candidate.base_commit != (scope.base_commit if scope else contract.base_commit):
            return self._invalid(ctx, 'candidate.base_mismatch', correlation_id)
        if not self._vcs.verify(candidate):
            return self._invalid(ctx, 'candidate.unverified', correlation_id)
        if not self._integrity.verify(project_id, ManifestKind.ACCEPTANCE, oracle_root, oracle_base,
                                      correlation_id).ok:
            return self._invalid(ctx, 'suite.tampered', correlation_id)
        sealed = self._seal_reason()
        if sealed is not None:
            return self._invalid(ctx, sealed, correlation_id)
        try:
            staged = self._oracle.stage(candidate, oracle_root, oracle_base, verification_id)
        except ContractError as exc:
            return self._invalid(ctx, 'stage.' + exc.reason.replace('.', '_'), correlation_id)
        except OSError as exc:
            return self._invalid(ctx, 'stage.os_error_' + type(exc).__name__, correlation_id)
        copied = {rel: hashlib.sha256(data).hexdigest() for rel, data in staged.sources.items()}
        if not compare(manifest, copied).ok:
            return self._invalid(ctx, 'suite.tampered', correlation_id)
        try:
            expected = expected_tests(dict(staged.sources))
        except DomainError as exc:
            return self._invalid(ctx, 'suite.' + exc.reason.replace('suite_', ''), correlation_id)
        required = None
        if scope is not None and scope.kind == 'TASK':
            try:
                required = resolve_oracles(scope.refs, expected)
            except DomainError:
                return self._invalid(ctx, 'suite.missing_oracle', correlation_id, Counts(expected=len(expected)))
        else:
            ctx['expected_set_sha256'] = ids_sha256(expected)
        self._facade.publish(self._identity, 'test.started', project_id, run_id,
                             {**{k: v for k, v in ctx.items() if not k.startswith('_') and
                                 k not in ('scope', 'task_id', 'expected_set_sha256')}, 'expected': len(expected)},
                             correlation_id)
        # From here on a result is ALWAYS published: a run that started and ended without test.completed would
        # leave an earlier PASS of the same candidate as the latest result (the governor uses the latest).
        nonce, obs = self._new_nonce(), None
        try:
            obs = self._oracle.run(staged, nonce, deadline_s, token)
            for root, base, reason in ((oracle_root, oracle_base, 'suite.tampered_during_run'),
                                       (staged.oracle_dir, staged.root, 'suite.copy_tampered_during_run')):
                if not self._integrity.verify(project_id, ManifestKind.ACCEPTANCE, root, base, correlation_id).ok:
                    return self._complete(ctx, Verdict(VerificationStatus.INVALID, reason,
                                                       Counts(expected=len(expected))), correlation_id, obs)
            if not self._vcs.verify(candidate):
                return self._complete(ctx, Verdict(VerificationStatus.INVALID, 'candidate.changed_during_run',
                                                   Counts(expected=len(expected))), correlation_id, obs)
            sealed = self._seal_reason(during_run=True)
            if sealed is not None:
                return self._complete(ctx, Verdict(VerificationStatus.INVALID, sealed,
                                                   Counts(expected=len(expected))), correlation_id, obs)
            verdict = evaluate(expected, nonce, obs.report, obs.exit_code, obs.timed_out, obs.cancelled,
                               required=required)
        except ContractError as exc:
            verdict = Verdict(VerificationStatus.INVALID, 'run.' + exc.reason.replace('.', '_'),
                              Counts(expected=len(expected)))
        except (OSError, DomainError) as exc:
            verdict = Verdict(VerificationStatus.INVALID, 'run.error_' + type(exc).__name__,
                              Counts(expected=len(expected)))
        return self._complete(ctx, verdict, correlation_id, obs)
