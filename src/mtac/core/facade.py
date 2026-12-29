"""CoreFacade: the ApplicationPort implementation (blueprint §4.1; MT-CP §3; COM-001, COM-012, COM-019).

Dispatch order for every command (fail closed at each step, nothing written on rejection):
1. topic allowlisted here *and* registered as a COMMAND with the same schema version;
2. authorization from the transport-authenticated Caller: the topic's authority role and project scope
   (an AGENT never holds a trusted role, so it can only be denied);
3. required scope and payload validated against the registry schema;
4. inside one store transaction: idempotency receipt lookup (same digest replays the original result, a different
   digest is a conflict), then expected-revision check, then the handler; state, durable events and the receipt
   commit together.
Events are published only through `publish`, which checks the publisher's role against the topic authority; the
`source` string is never authority. Queries are read-only snapshots.
"""
from dataclasses import dataclass
from datetime import datetime

from mtac.communication.topics import validate
from mtac.core import design_views as dv
from mtac.core import design_workflow as dw
from mtac.core import intake_views as iviews
from mtac.core import intake_workflow as iw
from mtac.core import trace as ct
from mtac.core.errors import Rejected, deny
from mtac.core.governor import grant_approval
from mtac.domain.common import Actor, ActorKind, DataClass, DomainError, canonical_hash
from mtac.core.evidence_export import build_export, document_sha256, export_findings, integrity_findings
from mtac.domain.untrusted import SecretGuard
from mtac.domain.contract import check_baseline
from mtac.domain import interview as iv
from mtac.domain.baseline import contract_findings
from mtac.domain.lessons import Evidence, EvidenceKind
from mtac.domain.manifest import ManifestKind
from mtac.domain.memory import DeletionReason, MemoryRecord, Reader, Scope
from mtac.domain.project import ProjectState
from mtac.domain.research import FindingKind, ResearchBudget, SourceClass
from mtac.domain.research_workflow import OutcomeKind
from mtac.domain.run import RunRecord, RunState
from mtac.ports.messages import (DETAIL_REASON, DETAIL_SUBJECT, MAX_DETAILS, Command, CommandResult, ContractError,
                                 ErrorClass, ErrorInfo, Event, MessageType,
                                 Query, QueryResult, RecordedRefusal, ResultStatus, Role, thaw_json)
from mtac.ports.store import Receipt, ReceiptKey


@dataclass(frozen=True)
class Effect:
    result: dict
    events: tuple = ()               # (topic, run_id, payload) durable events to append atomically
    status: ResultStatus = ResultStatus.ACCEPTED


def _utc(text):
    return datetime.fromisoformat(text.replace('Z', '+00:00'))


def stream_of(project_id):
    return 'project:' + project_id


def _refusal(exc):
    """A refused request. A blocked record or gate lists every finding (ids and codes only) so the caller can see
    what to fix without a second query; when any pair is cut or malformed, the last pair says the list is incomplete.
    Any other refusal names the field it is about, when the rule gave one (a field name, never a value)."""
    found = tuple((str(s), str(r)) for s, r in getattr(exc, 'findings', ()))
    if not found:
        subject = exc.subject if isinstance(exc.subject, str) and DETAIL_SUBJECT.match(exc.subject) else None
        return ErrorInfo('contract.' + exc.reason, ErrorClass.FATAL, 'Invalid request.',
                         ((subject, exc.reason),) if subject and DETAIL_REASON.match(exc.reason) else ())
    kept = tuple(d for d in found if DETAIL_SUBJECT.match(d[0]) and DETAIL_REASON.match(d[1]))
    if len(kept) < len(found) or len(kept) > MAX_DETAILS:
        kept = kept[:MAX_DETAILS - 1] + (('details', 'incomplete'),)
    return ErrorInfo('contract.' + exc.reason, ErrorClass.BLOCKED,
                     'Blocked by %d finding(s); each is listed in details.' % len(found), kept)


class CoreFacade:
    def __init__(self, registry, store, clock, new_id, state_identity, config_hash, memory=None, research=None,
                 lessons=None, runtime=None, audit=None, secrets=None):
        """`clock()` returns an aware UTC datetime; `new_id()` returns a fresh UUID string; `state_identity` is the
        trusted Caller the core itself uses for state events (role STATE_MANAGER); `config_hash()` returns the hash
        of the current effective configuration snapshot (a frozen contract must match it to start). `memory` is the
        scoped memory store (WP-P04-05), `research` the ResearchWorkflow and `lessons` the LessonService
        (WP-P04-07); the topics of a service that is not given are not offered (`research.fetch` only when the
        workflow has a fetcher)."""
        if not state_identity.has(Role.STATE_MANAGER):
            raise ContractError('state_identity_required', 'state_identity')
        if not callable(config_hash):
            raise ContractError('config_hash_required', 'config_hash')
        self._config_hash = config_hash
        self._reg, self._store, self._clock, self._new_id = registry, store, clock, new_id
        self._state_identity = state_identity
        self._audit = audit                     # SecurityAudit (TD-014); None: denials are not audited (tests)
        self._secrets = secrets or SecretGuard()   # TD-015: always on; the composition may add test canaries
        self._commands = {'run.start': self._run_start, 'approval.submit': self._approval_submit,
                          'design.record': self._design_record, 'design.approve': self._design_approve,
                          'project.transition': self._project_transition,
                          'intake.intent': self._intake_intent, 'intake.requirement': self._intake_requirement,
                          'intake.decide': self._intake_decide, 'intake.question': self._intake_question,
                          'intake.answer': self._intake_answer, 'baseline.freeze': self._baseline_freeze,
                          'baseline.reopen': self._baseline_reopen}
        self._queries = {'run.get_status': self._run_status, 'command.get_receipt': self._get_receipt,
                         'design.trace': self._design_trace, 'design.view': self._design_view,
                         'intake.status': self._intake_status, 'intake.view': self._intake_view}
        self._memory = memory
        if memory is not None:
            self._commands.update({'memory.put': self._memory_put, 'memory.delete': self._memory_delete,
                                   'memory.set_hold': self._memory_set_hold})
            self._queries['memory.query'] = self._memory_query
        self._research, self._lessons = research, lessons
        if research is not None:
            self._commands.update({
                'research.open_question': self._research_open, 'research.import_document': self._research_import,
                'research.add_finding': self._research_finding, 'research.propose_knowledge': self._research_propose,
                'research.review_knowledge': self._research_review, 'research.verify_knowledge': self._research_verify,
                'research.approve_knowledge': self._research_approve,
                'research.deprecate_knowledge': self._research_deprecate,
                'research.revalidate_knowledge': self._research_revalidate,
                'research.close_question': self._research_close})
            if research.can_fetch:
                self._commands['research.fetch'] = self._research_fetch
            self._queries.update({'research.get_question': self._research_get,
                                  'research.search': self._research_search})
        if lessons is not None:
            self._commands.update({'lesson.propose': self._lesson_propose, 'lesson.promote': self._lesson_promote,
                                   'lesson.quarantine': self._lesson_quarantine, 'lesson.reject': self._lesson_reject})
            self._queries['lesson.get'] = self._lesson_get
        # P06 run-time (WP-P06-04): operator intents checked against the run revision (TD-003 item 3, R4), the
        # run.tasks snapshot (TD-008 item 3) and the CONTROL ack (TD-004 item 2). Offered only with a runtime store.
        self._runtime = runtime
        self._run_intents, self._controls = {}, {}
        if runtime is not None:
            self._run_intents = {'run.cancel': self._intent_cancel, 'run.pause': self._intent_pause,
                                 'run.resume': self._intent_resume}
            self._controls = {'subscription.ack': self._control_ack}
            self._queries['run.tasks'] = self._run_tasks
        if audit is not None:
            self._queries['audit.read'] = self._audit_read
        self._queries['evidence.export'] = self._evidence_export      # TD-015 item 5 + R9

    # ---------------------------------------------------------------- security audit (TD-014)
    AUDITED = frozenset({'auth.denied', 'payload.secret', 'evidence.export_refused'})
    # TD-015 R5: command topics whose payload carries owner-authored text; checked with the TOKEN patterns only
    OWNER_TEXT = frozenset({'research.import_document', 'research.add_finding', 'memory.put', 'design.record',
                            'lesson.propose'})                  # plus every intake.* command
    # R11: fields denied before persistence by research `check_outbound` (ALL + local paths + e-mail), with the
    # codes and denial record the G04 corpus fixes
    EGRESS_GUARDED = {'research.open_question': ('question', 'gap'), 'research.fetch': ('url',)}

    def _audited(self, surface, msg, rejected):
        """Record an authorization denial or a secret refusal (never the payload; a secret refusal names the pattern
        only). The request's answer is unchanged."""
        if self._audit is not None and rejected.error.code in self.AUDITED:
            self._audit.record(surface, msg.caller.principal, msg.topic, msg.project_id,
                               getattr(rejected, 'audit_reason', rejected.error.code))
        return rejected

    @staticmethod
    def _secret_refusal(names):
        rej = Rejected('payload.secret', ErrorClass.POLICY_DENIED,
                       'The request carries a credential-shaped value; nothing was stored.')
        rej.audit_reason = 'payload.secret.' + names[0]
        return rej

    def _check_trusted(self, payload, caller, topic_name, project_id, in_tx):
        """TD-015 item 2: a trusted durable payload (event, receipt result) with a secret is refused before it is
        persisted. Raises ContractError('payload_secret')."""
        names = self._secrets.trusted(thaw_json(payload))
        if names:
            if self._audit is not None:
                self._audit.record('PUBLISH', caller.principal, topic_name, project_id, 'payload.secret.' + names[0],
                                   in_tx=in_tx)
            raise ContractError('payload_secret', 'payload')

    def flush_audit(self):
        """For trusted callers after their own transaction ends (scheduler step, shutdown)."""
        self._flush_audit()

    def _flush_audit(self):
        if self._audit is not None and self._audit.pending:
            self._audit.flush()

    def _audit_read(self, r, query):
        """audit.read (TD-014 item 4): this project's rows only, newest first; rows with no project are counted."""
        rows = r.audit_for_project(query.project_id, query.payload.get('limit', 100))
        return ({'entries': [{'seq': a.seq, 'occurred_at': a.entry.occurred_at, 'principal': a.entry.principal,
                              'surface': a.entry.surface.value, 'topic': a.entry.topic, 'reason': a.entry.reason,
                              'count': a.entry.count} for a in rows],
                 'unscoped_count': r.audit_unscoped_count()}, r.last_sequence(stream_of(query.project_id)))

    def _evidence_export(self, r, query):
        """evidence.export (TD-015 item 5 + R9): manifests and allowlisted events of one run, scanned before they
        leave the core; any finding refuses the whole export (pattern name only, audited)."""
        if query.run_id is None or r.get_run(query.project_id, query.run_id) is None:
            raise Rejected('run.unknown', ErrorClass.FATAL, 'No such run in this project.')
        doc = build_export(r, query.project_id, query.run_id, thaw_json)
        broken = integrity_findings(r, query.project_id, doc)
        found = broken or export_findings(doc, self._secrets)
        if found:
            why = ('The stored evidence no longer matches what the gate recorded (%s); nothing was exported.' if broken
                   else 'The export would carry a value that must not leave the machine (%s); nothing was exported.')
            rej = Rejected('evidence.export_refused', ErrorClass.POLICY_DENIED, why % found[0])
            rej.audit_reason = 'evidence.export_refused.' + found[0]
            raise rej
        return {'document': doc, 'sha256': document_sha256(doc)}, r.last_sequence(stream_of(query.project_id))

    # ---------------------------------------------------------------- commands
    def dispatch(self, command):
        """Shells call this outside any store transaction; audit rows queued while it ran (a handler's secret
        refusal) are written before it returns (review MINOR, TD-014)."""
        try:
            return self._dispatch(command)
        finally:
            self._flush_audit()

    def _dispatch(self, command):
        if not isinstance(command, Command):
            raise ContractError('not_a_command', 'command')
        self._flush_audit()                                  # entries queued inside a caller's transaction
        if command.topic in self._controls:
            return self._control(command)
        if command.topic in self._run_intents:
            return self._run_intent(command)
        try:
            topic = self._admit(command, self._commands, MessageType.COMMAND)
            if command.idempotency_key is None or command.expected_revision is None:
                raise Rejected('command.incomplete', ErrorClass.FATAL, 'Revision and idempotency key are required.')
            if command.payload.get('idempotency_key') != command.idempotency_key or                     command.payload.get('expected_revision') != command.expected_revision:
                raise Rejected('command.inconsistent', ErrorClass.FATAL,
                               'Revision and idempotency key must match the payload.')
            digest = canonical_hash({'topic': command.topic, 'schema_version': command.schema_version,
                                     'project_id': command.project_id, 'run_id': command.run_id,
                                     'payload': thaw_json(command.payload)})
            key = ReceiptKey(command.project_id, command.caller.principal, command.topic, command.idempotency_key)
            with self._store.transaction() as tx:
                prior = tx.get_receipt(key)
                if prior is not None:
                    if prior.digest != digest:
                        raise Rejected('idempotency.conflict', ErrorClass.FATAL,
                                       'This idempotency key was already used for a different request.')
                    return CommandResult(command.command_id, command.correlation_id, prior.status,
                                         thaw_json(prior.result), receipt_id=prior.receipt_id)
                if not tx.project_exists(command.project_id):
                    raise Rejected('project.unknown', ErrorClass.FATAL, 'Unknown project.')
                current = tx.project_revision(command.project_id)
                if command.expected_revision != current:
                    raise Rejected('revision.stale', ErrorClass.BLOCKED, 'The project changed; reload and retry.')
                try:
                    effect = self._commands[topic.name](tx, command)
                except RecordedRefusal as exc:
                    # refused, but what was recorded (a denial, a blocker, a quarantine) is kept: commit it with a
                    # new revision. No receipt: only effects that happened are receipted, and a retry is refused
                    # again by the recorded state.
                    tx.set_project_revision(command.project_id, current + 1)
                    refused = exc
                else:
                    refused = None
                    now = self._clock()
                    for ev_topic, run_id, payload in effect.events:
                        self._append(tx, ev_topic, command.project_id, run_id, payload, command.correlation_id,
                                     command.command_id, now)
                    tx.set_project_revision(command.project_id, current + 1)
                    names = self._secrets.trusted(thaw_json(effect.result))
                    if names:                                    # TD-015: a receipt result is durable too
                        raise self._secret_refusal(names)
                    receipt = Receipt(key, digest, 'rcpt-' + self._new_id(), effect.status, effect.result, now)
                    tx.put_receipt(receipt)
            if refused is not None:
                return CommandResult(command.command_id, command.correlation_id, ResultStatus.REJECTED,
                                     error=ErrorInfo('refused.' + refused.reason, ErrorClass.POLICY_DENIED,
                                                     'Refused. The refusal was recorded.'))
            return CommandResult(command.command_id, command.correlation_id, effect.status, effect.result,
                                 receipt_id=receipt.receipt_id)
        except Rejected as r:
            self._audited('COMMAND', command, r)
            return CommandResult(command.command_id, command.correlation_id, ResultStatus.REJECTED, error=r.error)
        except (ContractError, DomainError) as exc:
            return CommandResult(command.command_id, command.correlation_id, ResultStatus.REJECTED,
                                 error=_refusal(exc))
        except Exception:                                    # noqa: BLE001 - rolled back; no internals leak out
            return CommandResult(command.command_id, command.correlation_id, ResultStatus.FAILED,
                                 error=ErrorInfo('internal.error', ErrorClass.FATAL,
                                                 'The command failed and nothing was changed.'))

    # ---------------------------------------------------------------- P06: run intents and CONTROL
    def _run_intent(self, command):
        """run.cancel / run.pause / run.resume (TD-003 item 3, R4): checks and bumps the **run** revision, never the
        project revision; commits an intent only, with a durable receipt (ACCEPTED). The scheduler acts on it at its
        next step. Idempotent by key like every command."""
        try:
            topic = self._admit(command, self._run_intents, MessageType.COMMAND)
            if command.idempotency_key is None or command.expected_revision is None or \
                    command.payload.get('idempotency_key') != command.idempotency_key or \
                    command.payload.get('expected_revision') != command.expected_revision:
                raise Rejected('command.inconsistent', ErrorClass.FATAL,
                               'Revision and idempotency key are required and must match the payload.')
            digest = canonical_hash({'topic': command.topic, 'schema_version': command.schema_version,
                                     'project_id': command.project_id, 'run_id': command.run_id,
                                     'payload': thaw_json(command.payload)})
            key = ReceiptKey(command.project_id, command.caller.principal, command.topic, command.idempotency_key)
            with self._store.transaction() as tx:
                prior = tx.get_receipt(key)
                if prior is not None:
                    if prior.digest != digest:
                        raise Rejected('idempotency.conflict', ErrorClass.FATAL,
                                       'This idempotency key was already used for a different request.')
                    return CommandResult(command.command_id, command.correlation_id, prior.status,
                                         thaw_json(prior.result), receipt_id=prior.receipt_id)
                run = tx.get_run(command.project_id, command.run_id)
                control = self._runtime.control(command.project_id, command.run_id, tx=tx)
                if run is None or control is None:
                    raise Rejected('run.unknown', ErrorClass.FATAL, 'Unknown or not yet materialized run.')
                if command.expected_revision != run.revision:
                    raise Rejected('revision.stale', ErrorClass.BLOCKED, 'The run changed; reload and retry.')
                if not run.active:
                    raise Rejected('run.terminal', ErrorClass.BLOCKED, 'The run has ended.')
                control = self._run_intents[topic.name](run, control)
                self._runtime.put_control(control, tx=tx)
                tx.put_run(RunRecord(run.project_id, run.run_id, run.state, run.revision + 1, run.contract_hash,
                                     run.created_at))
                result = {'run_revision': run.revision + 1, 'stop_intent': control.stop_intent,
                          'pause_intent': control.pause_intent}
                receipt = Receipt(key, digest, 'rcpt-' + self._new_id(), ResultStatus.ACCEPTED, result, self._clock())
                tx.put_receipt(receipt)
            return CommandResult(command.command_id, command.correlation_id, ResultStatus.ACCEPTED, result,
                                 receipt_id=receipt.receipt_id)
        except Rejected as r:
            self._audited('COMMAND', command, r)
            return CommandResult(command.command_id, command.correlation_id, ResultStatus.REJECTED, error=r.error)
        except (ContractError, DomainError) as exc:
            return CommandResult(command.command_id, command.correlation_id, ResultStatus.REJECTED,
                                 error=_refusal(exc))
        except Exception:                                    # noqa: BLE001 - rolled back; no internals leak out
            return CommandResult(command.command_id, command.correlation_id, ResultStatus.FAILED,
                                 error=ErrorInfo('internal.error', ErrorClass.FATAL,
                                                 'The command failed and nothing was changed.'))

    @staticmethod
    def _intent_cancel(run, control):
        if control.stop_intent:
            return control
        return control.with_(stop_intent=True, stop_reason='operator_cancel')

    @staticmethod
    def _intent_pause(run, control):
        if control.stop_intent:
            raise Rejected('run.stopping', ErrorClass.BLOCKED, 'The run is stopping.')
        if run.state is not RunState.RUNNING:
            raise Rejected('run.not_running', ErrorClass.BLOCKED, 'Only a running run can be paused.')
        return control.with_(pause_intent=True)

    @staticmethod
    def _intent_resume(run, control):
        if control.stop_intent:
            raise Rejected('run.stopping', ErrorClass.BLOCKED, 'The run is stopping.')
        if run.state is not RunState.PAUSED and not control.pause_intent:
            raise Rejected('run.not_paused', ErrorClass.BLOCKED, 'The run is not paused.')
        return control.with_(pause_intent=False)

    def _control(self, command):
        """CONTROL branch (TD-004 item 2): no expected revision, no receipt, no project revision change."""
        try:
            self._admit(command, self._controls, MessageType.CONTROL)
            return self._controls[command.topic](command)
        except Rejected as r:
            self._audited('CONTROL', command, r)
            return CommandResult(command.command_id, command.correlation_id, ResultStatus.REJECTED, error=r.error)
        except (ContractError, DomainError) as exc:
            return CommandResult(command.command_id, command.correlation_id, ResultStatus.REJECTED,
                                 error=_refusal(exc))

    def _control_ack(self, command):
        p = command.payload
        if p['stream_id'] != stream_of(command.project_id):
            raise deny()                                    # a reader acks only its own project's stream
        subscriber = command.caller.principal + ':' + p['client_id']     # COM-026: never another reader's offset
        last = self._runtime.ack(command.project_id, subscriber, p['stream_id'], p['epoch'], p['sequence'])
        return CommandResult(command.command_id, command.correlation_id, ResultStatus.SUCCEEDED,
                             {'last_ack': last})

    def _run_tasks(self, r, query):
        """Snapshot (TD-008 item 3): run state, revision and intents, every task, as_of_sequence and epoch, from one
        read transaction."""
        run = r.get_run(query.project_id, query.run_id)
        if run is None:
            raise Rejected('run.unknown', ErrorClass.FATAL, 'Unknown run.')
        control = self._runtime.control(query.project_id, query.run_id, tx=r)
        tasks = self._runtime.tasks(query.project_id, query.run_id, tx=r)
        return ({'run_id': run.run_id, 'state': run.state.value, 'revision': run.revision,
                 'materialized': control is not None,
                 'stop_intent': bool(control and control.stop_intent),
                 'pause_intent': bool(control and control.pause_intent),
                 'chain_head': control.chain_head if control else None,
                 'epoch': r._epoch,
                 'tasks': [{'task_id': t.task_id, 'state': t.state.value, 'revision': t.revision,
                            'attempts_used': t.attempts_used, 'max_attempts': t.max_attempts,
                            'depends_on': list(t.depends_on), 'hold': t.hold} for t in tasks]},
                r.last_sequence(stream_of(query.project_id)))

    def _admit(self, msg, table, mtype):
        """Steps 1-3: allowlist, registry, authorization, scope and payload. Raises Rejected."""
        if msg.topic not in table:
            raise Rejected('topic.unsupported', ErrorClass.FATAL, 'Unsupported topic.')
        try:
            topic = self._reg.get(msg.topic)
        except ContractError:
            raise Rejected('topic.unsupported', ErrorClass.FATAL, 'Unsupported topic.') from None
        if topic.message_type is not mtype or msg.schema_version != topic.schema_version:
            raise Rejected('topic.unsupported', ErrorClass.FATAL, 'Unsupported topic or schema version.')
        if not msg.caller.has(topic.authority) or msg.project_id is None or \
                not msg.caller.may_access(msg.project_id):
            raise deny()
        if 'run_id' in topic.required_scope and msg.run_id is None:
            raise Rejected('scope.missing', ErrorClass.FATAL, 'Run scope is required.')
        try:
            validate(msg.payload, topic.payload_schema)
        except ContractError as exc:
            raise Rejected('payload.' + exc.reason, ErrorClass.FATAL, 'Invalid payload.') from None
        if mtype is not MessageType.QUERY:                      # TD-015: nothing credential-shaped is persisted
            body = thaw_json(msg.payload)
            for field in self.EGRESS_GUARDED.get(msg.topic, ()):    # R11: the handler's stricter egress check
                body.pop(field, None)
            owner = msg.topic in self.OWNER_TEXT or msg.topic.startswith('intake.')
            names = self._secrets.owner_text(body) if owner else self._secrets.trusted(body)
            if names:
                raise self._secret_refusal(names)
        return topic

    def _append(self, tx, topic_name, project_id, run_id, payload, correlation_id, causation_id, now, task_id=None,
                attempt_id=None):
        topic = self._reg.get(topic_name)
        if not self._state_identity.has(topic.authority):
            raise ContractError('core_lacks_authority', topic_name)
        stream = stream_of(project_id)
        ev = Event(topic_name, topic.schema_version, self._new_id(), self._state_identity.principal, correlation_id,
                   causation_id, now, payload, project_id=project_id, run_id=run_id, stream_id=stream,
                   sequence=tx.last_sequence(stream) + 1, task_id=task_id, attempt_id=attempt_id)
        validate(ev.payload, topic.payload_schema)
        self._check_trusted(ev.payload, self._state_identity, topic_name, project_id, True)
        tx.append_event(ev)
        return ev.sequence

    def append_state_event(self, tx, topic_name, project_id, run_id, payload, correlation_id, task_id=None,
                           attempt_id=None):
        """For the trusted scheduler (WP-P06-07; MT-CP §4 "atomic state + event update"): append one state-manager
        event inside the caller's open write transaction, so the task transition, its checkpoint and its event commit
        together. Only topics the state identity has authority for. Returns the event's stream sequence."""
        return self._append(tx, topic_name, project_id, run_id, payload, correlation_id, None, self._clock(),
                            task_id, attempt_id)

    def preflight(self, tx, project_id, contract_hash):
        """Blueprint §7 preflight for the scheduler's fresh checks (TD-003 item 4). Raises Rejected."""
        return self._preflight(tx, project_id, contract_hash)

    # ---------------------------------------------------------------- handlers
    def _preflight(self, tx, project_id, contract_hash):
        """Blueprint §7 preflight: the frozen contract must be approved for this project, unexpired, and still bound
        to the current configuration, to the currently approved policy, acceptance and SSOT manifests (SEC-07), and to
        the current requirement versions (TRACE-01: every frozen requirement unchanged and still approved), and to the
        active HG-02 requirement baseline (same intent model hash; every frozen requirement named by the baseline)."""
        c = tx.contract(contract_hash)
        if c is None or c.project_id != project_id:
            raise Rejected('contract.not_approved', ErrorClass.POLICY_DENIED,
                           'The run contract is not an approved frozen contract of this project.')
        if c.deadline <= self._clock():
            raise Rejected('contract.expired', ErrorClass.POLICY_DENIED, 'The run contract deadline has passed.')
        if c.config_hash != self._config_hash():
            raise Rejected('contract.stale_config', ErrorClass.POLICY_DENIED,
                           'The configuration changed after the contract was frozen.')
        for kind, bound in ((ManifestKind.POLICY, c.policy_manifest_hash),
                            (ManifestKind.ACCEPTANCE, c.acceptance_manifest_hash),
                            (ManifestKind.SSOT, c.ssot_hash)):
            active = tx.active_manifest(project_id, kind)
            if active is None or active.hash != bound:
                raise Rejected('contract.stale_' + kind.value.lower(), ErrorClass.POLICY_DENIED,
                               'The approved %s changed after the contract was frozen.' % kind.value.lower())
        if check_baseline(c, tx.requirements(project_id), self._clock()):
            raise Rejected('contract.stale_baseline', ErrorClass.POLICY_DENIED,
                           'A frozen requirement changed, disappeared or lost its approval; change control is needed.')
        findings = contract_findings(c, tx.active_baseline(project_id))
        if findings:
            code = 'contract.no_baseline' if findings[0][1] == 'no_active_baseline' else 'contract.outside_baseline'
            raise Rejected(code, ErrorClass.POLICY_DENIED,
                           'The contract is not within the active HG-02 requirement baseline.')
        return c

    def _run_start(self, tx, command):
        contract = command.payload['contract_hash']
        self._preflight(tx, command.project_id, contract)
        if tx.active_runs():                                   # one developer worker globally (blueprint §7)
            raise Rejected('run.worker_busy', ErrorClass.BLOCKED, 'Another run is active.')
        run = RunRecord(command.project_id, 'run-' + self._new_id()[:8], RunState.INITIALIZING, 1, contract,
                        self._clock())
        if tx.get_run(run.project_id, run.run_id) is not None:
            raise Rejected('run.id_collision', ErrorClass.RETRYABLE, 'Retry with a new idempotency key.')
        tx.put_run(run)
        return Effect({'run_id': run.run_id, 'state': run.state.value},
                      (('run.started', run.run_id, {'revision': 1, 'status': 'INITIALIZING',
                                                    'contract_hash': contract}),))

    def _approval_submit(self, tx, command):
        approval = grant_approval(tx, command, self._clock(), 'apr-' + self._new_id())
        return Effect({'approval_id': approval.approval_id},
                      (('approval.granted', approval.run_id,
                        {'approval_id': approval.approval_id, 'candidate_sha': approval.candidate_sha,
                         'policy_hash': approval.policy_hash, 'expires_at': command.payload['expires_at']}),),
                      ResultStatus.SUCCEEDED)

    # memory (WP-P04-05): the owner (APPROVER) writes organization standards and consented preferences, deletes and
    # holds; every change commits with its receipt (and, for a deletion, its durable event) in one transaction.
    def _memory_put(self, tx, command):
        p = command.payload
        scope = Scope(p['scope'])
        expires = p.get('expires_at')
        record = MemoryRecord(p['record_id'], scope, None if scope is Scope.ORGANIZATION else command.project_id,
                              p['text'], DataClass(p['data_class']), ActorKind.OWNER, command.caller.principal,
                              self._clock(), datetime.fromisoformat(expires) if expires else None,
                              consent_ref=p.get('consent_ref'), approval_ref=p.get('approval_ref'))
        self._memory.put(record, actor_kind=ActorKind.OWNER, actor_id=command.caller.principal,
                         project_id=command.project_id, tx=tx)
        return Effect({'record_id': record.id, 'content_hash': record.content_hash}, (), ResultStatus.SUCCEEDED)

    def _memory_delete(self, tx, command):
        rid = command.payload['record_id']
        rec = self._memory.get(command.project_id, rid, reader=Reader.TRUSTED, now=self._clock(), tx=tx)
        if rec is None:
            raise Rejected('memory.unknown', ErrorClass.FATAL, 'Unknown memory record.')
        _, digest = self._memory.delete(command.project_id, rid, actor_kind=ActorKind.OWNER,
                                        actor_id=command.caller.principal, reason=DeletionReason.OWNER_REQUEST,
                                        now=self._clock(), tx=tx)
        return Effect({'record_id': rid, 'content_hash': digest},
                      (('memory.deleted', None, {'record_id': rid, 'scope': rec.scope.value, 'content_hash': digest,
                                                 'reason': 'OWNER_REQUEST'}),), ResultStatus.SUCCEEDED)

    def _memory_set_hold(self, tx, command):
        p = command.payload
        self._memory.set_hold(command.project_id, p['record_id'], p['hold_ref'], actor_kind=ActorKind.OWNER, tx=tx)
        return Effect({'record_id': p['record_id'], 'hold_ref': p['hold_ref']}, (), ResultStatus.SUCCEEDED)

    # research workflow (WP-P04-07). OPERATOR topics run as the trusted core (SYSTEM) on the operator's behalf, with the
    # operator's principal recorded as the actor; APPROVER topics run as the OWNER. Each change commits with its
    # receipt in one transaction. A recorded refusal (URL denial, budget blocker, quarantine at promotion) is kept
    # and answered REJECTED (see `dispatch`).
    @staticmethod
    def _operator(command):
        return Actor(ActorKind.SYSTEM, command.caller.principal)

    @staticmethod
    def _owner(command):
        return Actor(ActorKind.OWNER, command.caller.principal)

    @staticmethod
    def _versions(items):
        return {i['subject']: i['version'] for i in items or ()}

    @staticmethod
    def _applies(items):
        return tuple((i['subject'], i['version']) for i in items or ())

    def _research_open(self, tx, command):
        p = command.payload
        q = self._research.open_question(
            self._operator(command), command.project_id, p['question_id'], gap=p['gap'], question=p['question'],
            budget=ResearchBudget(p['max_iterations'], p['max_seconds'], p['max_sources']),
            requirement_ids=tuple(p.get('requirement_ids', ())), tx=tx)
        return Effect({'question_id': q.id}, (), ResultStatus.SUCCEEDED)

    def _acquiring(self, tx, command, step):
        """Run an acquisition step; a budget blocker also emits `research.completed` (BLOCKER) before refusing."""
        try:
            return step()
        except RecordedRefusal as exc:
            if exc.reason == 'budget_exhausted':
                self._append(tx, 'research.completed', command.project_id, None,
                             {'question_id': command.payload['question_id'], 'outcome': 'BLOCKER',
                              'record_id': None, 'findings': 0},
                             command.correlation_id, command.command_id, self._clock())
            raise

    def _research_import(self, tx, command):
        p = command.payload
        declared = p.get('declared_class')
        source = self._acquiring(tx, command, lambda: self._research.import_document(
            self._owner(command), command.project_id, p['question_id'], p['source_id'],
            document_ref=p['document_ref'], content=p['content'].encode('utf-8'),
            declared_class=SourceClass(declared) if declared else None, declared_ref=p.get('declared_ref'),
            license=p.get('license', 'UNKNOWN'), version=p.get('version'), tx=tx))
        return Effect({'source_id': source.id, 'class': source.source_class.value,
                       'content_sha256': source.content_sha256}, (), ResultStatus.SUCCEEDED)

    def _research_fetch(self, tx, command):
        p = command.payload
        source, prov = self._acquiring(tx, command, lambda: self._research.fetch(
            self._operator(command), command.project_id, p['question_id'], p['source_id'], url=p['url'],
            license=p.get('license', 'UNKNOWN'), version=p.get('version'), tx=tx))
        return Effect({'source_id': source.id, 'class': source.source_class.value,
                       'content_sha256': source.content_sha256, 'final_url': prov.final_url,
                       'redirects': len(prov.redirects)}, (), ResultStatus.SUCCEEDED)

    def _research_finding(self, tx, command):
        p = command.payload
        finding, support = self._acquiring(tx, command, lambda: self._research.add_finding(
            self._operator(command), command.project_id, p['question_id'], p['finding_id'], claim=p['claim'],
            kind=FindingKind(p['kind']), spans=tuple((s['source_id'], s['start'], s['end'])
                                                     for s in p.get('spans', ())),
            based_on=tuple(p.get('based_on', ())), limits=p.get('limits'), applicability=p.get('applicability'),
            tx=tx))
        return Effect({'finding_id': finding.id, 'support': support.value if support else None},
                      (), ResultStatus.SUCCEEDED)

    def _research_propose(self, tx, command):
        p = command.payload
        rec = self._acquiring(tx, command, lambda: self._research.propose_knowledge(
            self._operator(command), command.project_id, p['question_id'], p['record_id'], statement=p['statement'],
            finding_ids=tuple(p['finding_ids']), valid_until=_utc(p['valid_until']),
            applies_to=self._applies(p.get('applies_to')), tx=tx))
        return self._knowledge_effect(rec)

    @staticmethod
    def _knowledge_effect(rec):
        return Effect({'record_id': rec.id, 'state': rec.state.value, 'version': rec.version,
                       'revision': rec.revision, 'content_hash': rec.content_hash}, (), ResultStatus.SUCCEEDED)

    def _research_review(self, tx, command):
        p = command.payload
        return self._knowledge_effect(self._research.review(self._operator(command), command.project_id,
                                                            p['record_id'], review_ref=p['review_ref'], tx=tx))

    def _research_verify(self, tx, command):
        p = command.payload
        vouched = p.get('evidence_ref') is not None and command.caller.has(Role.APPROVER)
        return self._knowledge_effect(self._research.verify(
            self._owner(command) if vouched else self._operator(command), command.project_id, p['record_id'],
            evidence_ref=p.get('evidence_ref'),
            observed_versions=self._versions(p.get('observed_versions')), tx=tx))

    def _research_approve(self, tx, command):
        p = command.payload
        return self._knowledge_effect(self._research.approve(
            self._owner(command), command.project_id, p['record_id'], approval_ref=p['approval_ref'],
            observed_versions=self._versions(p.get('observed_versions')), tx=tx))

    def _research_deprecate(self, tx, command):
        p = command.payload
        return self._knowledge_effect(self._research.deprecate(self._owner(command), command.project_id,
                                                               p['record_id'], ref=p['deprecation_ref'], tx=tx))

    def _research_revalidate(self, tx, command):
        p = command.payload
        applies = p.get('applies_to')
        return self._knowledge_effect(self._research.revalidate(
            self._operator(command), command.project_id, p['record_id'], valid_until=_utc(p['valid_until']),
            applies_to=self._applies(applies) if applies is not None else None, tx=tx))

    def _research_close(self, tx, command):
        p = command.payload
        out = self._research.close(
            self._operator(command), command.project_id, p['question_id'], kind=OutcomeKind(p['outcome']),
            summary=p['summary'], record_id=p.get('record_id'), finding_ids=tuple(p.get('finding_ids', ())),
            observed_versions=self._versions(p.get('observed_versions')), tx=tx)
        return Effect({'question_id': out.question_id, 'outcome': out.kind.value},
                      (('research.completed', None, {'question_id': out.question_id, 'outcome': out.kind.value,
                                                     'record_id': out.record_id,
                                                     'findings': len(out.finding_ids)}),),
                      ResultStatus.SUCCEEDED)

    # lessons (WP-P04-06/07): the operator proposes and quarantines (as the trusted core); the owner promotes and
    # rejects.
    def _lesson_propose(self, tx, command):
        p = command.payload
        ev = self._lessons.propose(self._operator(command), command.project_id, p['candidate_id'], p['text'],
                                   origin_ref=p['origin_ref'], data_class=DataClass(p['data_class']), tx=tx)
        return Effect({'candidate_id': ev.candidate_id, 'state': ev.state.value, 'reason': ev.reason}, (),
                      ResultStatus.SUCCEEDED)

    def _lesson_promote(self, tx, command):
        p = command.payload
        record, promotion = self._lessons.promote(
            self._owner(command), command.project_id, p['candidate_id'],
            Evidence(EvidenceKind(p['evidence_kind']), p['evidence_ref']), memory_id=p['memory_id'],
            observed_versions=self._versions(p.get('observed_versions')), tx=tx)
        return Effect({'candidate_id': promotion.candidate_id, 'memory_record_id': record.id,
                       'candidate_hash': promotion.candidate_hash}, (), ResultStatus.SUCCEEDED)

    def _lesson_quarantine(self, tx, command):
        p = command.payload
        ev = self._lessons.quarantine(self._operator(command), command.project_id, p['candidate_id'], p['reason'],
                                      tx=tx)
        return Effect({'candidate_id': ev.candidate_id, 'state': ev.state.value}, (), ResultStatus.SUCCEEDED)

    def _lesson_reject(self, tx, command):
        p = command.payload
        ev = self._lessons.reject(self._owner(command), command.project_id, p['candidate_id'], p['reason'], tx=tx)
        return Effect({'candidate_id': ev.candidate_id, 'state': ev.state.value}, (), ResultStatus.SUCCEEDED)

    # design workflow (WP-P05-07a): the owner records, approves and moves the project; each change is one durable
    # event. The workflow functions hold every rule; refusals reach the caller as `contract.<reason>`.
    @staticmethod
    def _design_event(kind, rec):
        state = rec.status if kind == 'adr' else rec.state
        return ('design.changed', None, {'kind': kind, 'record_id': rec.id, 'version': rec.version,
                                         'revision': rec.revision, 'state': state.value,
                                         'content_hash': rec.content_hash})

    def _design_record(self, tx, command):
        p = command.payload
        rec = dw.record(self._owner(command), command.project_id, p['kind'], thaw_json(p['record']), tx=tx)
        return Effect({'kind': p['kind'], 'record_id': rec.id, 'version': rec.version, 'revision': rec.revision,
                       'content_hash': rec.content_hash}, (self._design_event(p['kind'], rec),),
                      ResultStatus.SUCCEEDED)

    def _design_approve(self, tx, command):
        p = command.payload
        out = dw.approve(self._owner(command), command.project_id, p['kind'], p['record_id'],
                         expected_revision=p['record_revision'], ref=p['approval_ref'], now=self._clock(),
                         decision=p.get('decision'), by=p.get('by'), tx=tx)
        return Effect({'kind': p['kind'], 'records': [{'record_id': r.id, 'version': r.version,
                                                       'revision': r.revision, 'content_hash': r.content_hash}
                                                      for r in out]},
                      tuple(self._design_event(p['kind'], r) for r in out), ResultStatus.SUCCEEDED)

    def _project_transition(self, tx, command):
        p = command.payload
        frm, to, gate = dw.transition(self._owner(command), command.project_id, ProjectState(p['to']),
                                      ref=p['approval_ref'], tx=tx)
        return Effect({'from_state': frm.value, 'to_state': to.value, 'gate': gate},
                      (('project.state_changed', None, {'from_state': frm.value, 'to_state': to.value, 'gate': gate,
                                                        'approval_ref': p['approval_ref']}),),
                      ResultStatus.SUCCEEDED)

    # intake (WP-P05-07b): the owner records the intent model, requirements and interview, and freezes or reopens the
    # baseline; each change is one durable event. The intake workflow holds every rule.
    @staticmethod
    def _intake_event(kind, record_id, content_hash, version=None, state=None):
        return ('intake.changed', None, {'kind': kind, 'record_id': record_id, 'version': version, 'state': state,
                                         'content_hash': content_hash})

    def _requirement_effect(self, req, **extra):
        return Effect(dict({'requirement_id': req.id, 'version': req.version, 'revision': req.revision,
                            'state': req.state.value, 'content_hash': req.content_hash}, **extra),
                      (self._intake_event('requirement', req.id, req.content_hash, req.version, req.state.value),),
                      ResultStatus.SUCCEEDED)

    def _intake_intent(self, tx, command):
        model = iw.record_intent(self._owner(command), command.project_id, thaw_json(command.payload['model']), tx=tx)
        return Effect({'content_hash': model.content_hash, 'items': len(model.items),
                       'sources': len(model.brief.sources)},
                      (self._intake_event('intent', None, model.content_hash),), ResultStatus.SUCCEEDED)

    def _intake_requirement(self, tx, command):
        p = command.payload
        req = iw.record_requirement(self._owner(command), command.project_id, p['requirement_id'], p['statement'],
                                    p['intent_hash'], tuple(p['intent_ids']), tx=tx)
        return self._requirement_effect(req)

    def _intake_decide(self, tx, command):
        p = command.payload
        req, frm = iw.decide_requirement(self._owner(command), command.project_id, p['requirement_id'], p['to'],
                                         expected_revision=p['requirement_revision'], ref=p['decision_ref'],
                                         conflict_id=p.get('conflict_id'), tx=tx)
        return self._requirement_effect(req, from_state=frm.value)

    def _intake_question(self, tx, command):
        q = iw.record_question(self._owner(command), command.project_id, thaw_json(command.payload['question']),
                               tx=tx)
        digest = canonical_hash(iv.question_canonical(q))
        return Effect({'question_id': q.id, 'tier': q.tier.name, 'content_hash': digest},
                      (self._intake_event('question', q.id, digest),), ResultStatus.SUCCEEDED)

    def _intake_answer(self, tx, command):
        p = command.payload
        a = iw.record_answer(self._owner(command), command.project_id, p['question_id'], p['value'],
                             ref=p['answer_ref'], tx=tx)
        digest = canonical_hash(iv.answer_canonical(a))
        return Effect({'question_id': a.question_id, 'content_hash': digest},
                      (self._intake_event('answer', a.question_id, digest),), ResultStatus.SUCCEEDED)

    @staticmethod
    def _baseline_effect(entry, kind, ref):
        return Effect({'kind': kind, 'seq': entry.seq, 'content_hash': entry.content_hash},
                      (('baseline.changed', None, {'kind': kind, 'seq': entry.seq, 'content_hash': entry.content_hash,
                                                   'ref': ref}),), ResultStatus.SUCCEEDED)

    def _baseline_freeze(self, tx, command):
        p = command.payload
        entry = iw.freeze(self._owner(command), command.project_id, p['prd_id'], ref=p['approval_ref'],
                          now=self._clock(), tx=tx)
        return self._baseline_effect(entry, 'FREEZE', p['approval_ref'])

    def _baseline_reopen(self, tx, command):
        p = command.payload
        entry = iw.reopen(self._owner(command), command.project_id, change_ref=p['change_ref'], reason=p['reason'],
                          now=self._clock(), tx=tx)
        return self._baseline_effect(entry, 'REOPEN', p['change_ref'])

    # ---------------------------------------------------------------- queries
    def query(self, query):
        if not isinstance(query, Query):
            raise ContractError('not_a_query', 'query')
        self._flush_audit()
        try:
            topic = self._admit(query, self._queries, MessageType.QUERY)
            with self._store.read() as r:
                result, seq = self._queries[topic.name](r, query)
            return QueryResult(query.query_id, query.correlation_id, ResultStatus.SUCCEEDED, result,
                               as_of_sequence=seq)
        except Rejected as rej:
            self._audited('QUERY', query, rej)
            return QueryResult(query.query_id, query.correlation_id, ResultStatus.REJECTED, error=rej.error)

    def _design_trace(self, r, query):
        rep = ct.report(r, query.project_id)
        return ({'ok': rep.ok, 'traced': rep.traced, 'total': rep.total, 'edge_count': rep.edge_count,
                 'node_counts': [list(n) for n in rep.node_counts],
                 'findings': [{'subject': s, 'reason': why} for s, why in rep.findings],
                 'project_state': r.project_state(query.project_id).value}, r.last_sequence(stream_of(query.project_id)))

    def _design_view(self, r, query):
        p = query.payload
        kind = 'plan' if p['kind'] == 'backlog' else p['kind']
        rec = dw.current(r, kind, query.project_id, p['record_id'])
        if rec is None:
            raise Rejected('design.not_found', ErrorClass.FATAL, 'No such record in this project.')
        if p['kind'] == 'backlog':
            acc = [a for a in r.acceptance_designs(query.project_id) if a.plan.id == rec.id]
            text = dv.render_backlog(rec, acc[0] if len(acc) == 1 else None)
        else:
            text = dv.render(rec)
        return {'kind': p['kind'], 'record_id': rec.id, 'version': rec.version, 'markdown': text}, r.last_sequence(stream_of(query.project_id))

    def _intake_status(self, r, query):
        """Readiness from the stored records; with `prd_id`, conflicts in the intent model behind that PRD count too."""
        pid, prd_id = query.project_id, query.payload.get('prd_id')
        model = None
        if prd_id is not None:
            try:
                _, _, model = iw.chain(r, pid, prd_id)
            except DomainError as exc:
                raise Rejected('intake.' + exc.reason, ErrorClass.FATAL, 'The PRD chain is incomplete.') from None
        report = iw.readiness(r, pid, model)
        plan = iv.plan(pid, r.questions(pid), r.answers(pid))
        current = r.active_baseline(pid)
        return ({'project_state': r.project_state(pid).value, 'conflicts_checked': model is not None,
                 'ready': report.ready,
                 'findings': [{'subject': s, 'reason': why} for s, why in iw.findings(report)],
                 'requirements': [{'requirement_id': q.id, 'version': q.version, 'revision': q.revision,
                                   'state': q.state.value} for q in r.requirements(pid)],
                 'ask': [q.id for q in plan.ask], 'research': [q.id for q in plan.research],
                 'blocked_requirements': sorted(plan.blocked_requirements),
                 'baseline': None if current is None else {'seq': current.seq, 'content_hash': current.content_hash},
                 'baseline_entries': len(r.baselines(pid))}, r.last_sequence(stream_of(pid)))

    def _intake_view(self, r, query):
        pid, kind = query.project_id, query.payload['kind']
        if kind == 'intent':
            model = r.intent_model(pid, query.payload.get('intent_hash', ''))
            if model is None:
                raise Rejected('intake.not_found', ErrorClass.FATAL, 'No such intent model in this project.')
            text = iviews.render_intent(model, iw.conflicts(model))
        elif kind == 'requirements':
            text = iviews.render_requirements(pid, r.requirements(pid))
        elif kind == 'interview':
            qs, ans = r.questions(pid), r.answers(pid)
            text = iviews.render_interview(pid, qs, ans, iv.plan(pid, qs, ans), iw.readiness(r, pid))
        else:
            text = iviews.render_baseline(pid, r.baselines(pid))
        return {'kind': kind, 'markdown': text}, r.last_sequence(stream_of(pid))

    def _memory_query(self, r, query):
        p = query.payload
        try:
            recs = self._memory.search(query.project_id, reader=Reader.TRUSTED, now=self._clock(),
                                       scopes=(Scope(p['scope']),) if 'scope' in p else None, text=p.get('text'),
                                       limit=p['limit'], tx=r)
        except ContractError as exc:
            raise Rejected('memory.' + exc.reason, ErrorClass.FATAL, 'Invalid memory query.') from None
        return ({'records': [{'record_id': m.id, 'scope': m.scope.value, 'project_id': m.project_id, 'text': m.text,
                              'data_class': m.data_class.value, 'trusted': m.trusted,
                              'author_kind': m.author_kind.value, 'created_at': m.created_at.isoformat(),
                              'expires_at': m.expires_at.isoformat() if m.expires_at else None} for m in recs]},
                r.last_sequence(stream_of(query.project_id)))

    def _research_get(self, r, query):
        try:
            result = self._research.status(query.project_id, query.payload['question_id'], tx=r)
        except ContractError as exc:
            raise Rejected('research.' + exc.reason, ErrorClass.FATAL, 'Unknown or unreadable question.') from None
        return result, r.last_sequence(stream_of(query.project_id))

    def _research_search(self, r, query):
        p = query.payload
        hits = self._research.search(query.project_id, p['text'], limit=p['limit'], tx=r)
        return ({'hits': [{'kind': k, 'ref_id': ref, 'revision': rev} for k, ref, rev in hits]},
                r.last_sequence(stream_of(query.project_id)))

    def _lesson_get(self, r, query):
        cid = query.payload['candidate_id']
        try:
            cand, events = self._lessons.view(query.project_id, cid, tx=r)
        except ContractError as exc:
            raise Rejected('lesson.' + exc.reason, ErrorClass.FATAL, 'Unreadable lesson.') from None
        if cand is None:
            raise Rejected('lesson.unknown', ErrorClass.FATAL, 'Unknown lesson.')
        return ({'candidate_id': cand.id, 'text': cand.text, 'data_class': cand.data_class.value,
                 'origin_kind': cand.origin_kind.value, 'origin_ref': cand.origin_ref,
                 'state': events[-1].state.value,
                 'events': [{'seq': e.seq, 'state': e.state.value, 'actor_kind': e.actor_kind.value,
                             'at': e.at.isoformat(), 'reason': e.reason,
                             'evidence': None if e.evidence is None else {'kind': e.evidence.kind.value,
                                                                          'ref': e.evidence.ref}}
                            for e in events]}, r.last_sequence(stream_of(query.project_id)))

    def _run_status(self, r, query):
        run = r.get_run(query.project_id, query.run_id)
        if run is None:
            raise Rejected('run.unknown', ErrorClass.FATAL, 'Unknown run.')
        return ({'run_id': run.run_id, 'state': run.state.value, 'revision': run.revision,
                 'contract_hash': run.contract_hash}, r.last_sequence(stream_of(query.project_id)))

    def _get_receipt(self, r, query):
        key = ReceiptKey(query.project_id, query.caller.principal, query.payload['topic'],
                         query.payload['idempotency_key'])          # a caller can only see its own receipts
        rec = r.get_receipt(key)
        if rec is None:
            raise Rejected('receipt.unknown', ErrorClass.FATAL, 'No receipt for this key.')
        return ({'receipt_id': rec.receipt_id, 'status': rec.status.value, 'result': thaw_json(rec.result)},
                r.last_sequence(stream_of(query.project_id)))

    # ---------------------------------------------------------------- events
    def events(self, caller, stream_id, after, limit):
        if not isinstance(stream_id, str) or not stream_id.startswith('project:'):
            raise ContractError('unknown_stream', 'stream_id')
        project_id = stream_id[len('project:'):]
        if not caller.has(Role.SCOPED_READER) or not caller.may_access(project_id):
            if self._audit is not None:                       # COM-013: denied replay is audited (TD-014)
                self._audit.record('REPLAY', caller.principal, None, project_id, 'auth.denied')
            raise ContractError('auth_denied', 'stream_id')
        if type(after) is not int or after < 0 or type(limit) is not int or not 1 <= limit <= 1000:
            raise ContractError('invalid_range', 'after')
        with self._store.read() as r:
            return r.events_after(stream_id, after, limit)

    def publish(self, caller, topic_name, project_id, run_id, payload, correlation_id, causation_id=None, tx=None):
        """Trusted services publish durable events here. Authority is the caller's role, never `source`.
        Returns the sequence, or raises ContractError('auth_denied') without writing anything (COM-012). `tx` appends
        inside the caller's open write transaction (the scheduler's gate step, MT-CP §4)."""
        if tx is not None:
            return self._publish(tx, caller, topic_name, project_id, run_id, payload, correlation_id, causation_id,
                                 True)
        try:
            with self._store.transaction() as work:
                return self._publish(work, caller, topic_name, project_id, run_id, payload, correlation_id,
                                     causation_id, False)
        finally:
            self._flush_audit()

    def _publish(self, tx, caller, topic_name, project_id, run_id, payload, correlation_id, causation_id, tx_given):
        topic = self._reg.get(topic_name)
        if topic.message_type is not MessageType.EVENT or not topic.durable:
            raise ContractError('not_a_durable_event', topic_name)
        if not caller.has(topic.authority) or not caller.may_access(project_id):
            if self._audit is not None:                       # COM-012 (TD-014): always queued here, since this
                self._audit.record('PUBLISH', caller.principal, topic_name, project_id, 'auth.denied',   # runs in a
                                   in_tx=True)                # transaction; publish() or the caller flushes after
            raise ContractError('auth_denied', topic_name)
        now = self._clock()
        stream = stream_of(project_id)
        ev = Event(topic_name, topic.schema_version, self._new_id(), caller.principal, correlation_id,
                   causation_id, now, payload, project_id=project_id, run_id=run_id, stream_id=stream,
                   sequence=tx.last_sequence(stream) + 1)
        for scope in topic.required_scope:
            if getattr(ev, scope) is None:
                raise ContractError('missing_scope', scope)
        validate(ev.payload, topic.payload_schema)
        self._check_trusted(ev.payload, caller, topic_name, project_id, True)      # in a transaction: queue
        tx.append_event(ev)
        return ev.sequence
