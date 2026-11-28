# MT Communication Protocol v1.0 — normative candidate

Document MAC-CP-001; draft, 2026-11-28. Applies to MAC Blueprint v0.5.0. MUST denotes mandatory after approval. This is a design specification, not implemented software. Transport selection remains subject to P01 Windows POC.

## 1. Architecture and dependency rules

Seven logical tiers: T1 Shell (Qt/CLI), T2 Application communication gateway (commands, queries, subscriptions, IPC), T3 trusted Core (orchestration, state, policy), T4 engine capability contracts, T5 specialized engines, T6 infrastructure adapters, T7 shared platform services. T4 is an interface boundary, T7 is cross-cutting, not a mandatory traversal hop. Domain and ports have no Qt/SQLite/provider dependency. Concrete wiring only in composition root. In-process calls use typed DTOs and explicit ports; cross-process calls use MT-CP. Do not serialize every internal function or build distributed infrastructure merely to implement tiers. No direct engine-to-widget call, peer concrete imports, global mutable event bus or untrusted plugin import. Separate worker, verifier, publisher and untrusted agent identities as in v0.4.0. Core owns business state transitions; UI is a projection.

## 2. Message contract

UTF-8 JSON object, length-prefixed (4-byte unsigned big-endian payload length, excluding header) over reliable byte-stream transport; initial maximum 1 MiB, reject zero/oversize before allocation; no pickle, dynamic imports or executable payloads. Strict typed validation, finite numbers, bounded nesting (32), reject duplicate JSON keys and unknown envelope fields for negotiated schema. Protocol major/minor negotiated via authenticated handshake; reject unsupported major, use explicitly supported minor and topic schema versions. No implicit downgrade. Breaking semantic changes require new major or topic version. Schema fixtures, golden frames and compatibility tests versioned with release. Error code stable, localized human message separate; no raw stack trace or credential.

| Field | Type / rule |
|---|---|
| protocol_version | string, e.g. 1.0 |
| message_id | UUID, unique per logical message; retransmission keeps ID |
| message_type | COMMAND, QUERY, RESPONSE, EVENT, ERROR, HEARTBEAT or CONTROL |
| topic | registered lowercase dotted topic |
| schema_version | positive integer per topic |
| source | diagnostic only; gateway derives authenticated identity |
| project_id/run_id/task_id/attempt_id | scoped identifiers, null only when catalog allows |
| correlation_id | original request or workflow UUID |
| causation_id | immediately preceding message UUID or null |
| timestamp | UTC RFC 3339, not ordering authority |
| severity | DEBUG/INFO/WARNING/ERROR/CRITICAL or null |
| stream_id/sequence | durable stream identifier and positive integer; otherwise null |
| payload | topic-specific JSON object |

Command payload includes expected_revision for mutable aggregates and idempotency_key for effects. Response includes request_id, status (ACCEPTED, SUCCEEDED, REJECTED, FAILED, UNKNOWN), result or structured error {code, retryable, safe_message}. ACCEPTED means durable receipt, not work completed. Queries are read-only and bounded; return as_of_sequence, aggregate revision and pagination cursor where relevant. ERROR is protocol/transport error, never evidence of acceptance. Heartbeat is liveness, not task completion. CONTROL includes hello, subscribe, ack, resync_required and unsubscribe. All topics require registration of schemas, permissions, scope, durability and retention classification. Unknown topics fail closed. Example:

```json
{"protocol_version":"1.0","message_id":"00000000-0000-4000-8000-000000000001","message_type":"EVENT","topic":"task.started","schema_version":1,"source":"core.scheduler","project_id":"demo","run_id":"run-demo","task_id":"task-demo","attempt_id":"attempt-demo","correlation_id":"00000000-0000-4000-8000-000000000002","causation_id":null,"timestamp":"2026-11-28T10:00:00Z","severity":"INFO","stream_id":"project:demo","sequence":42,"payload":{"revision":3,"status":"IMPLEMENTING"}}
```

Examples are illustrative. Actual schema implementation must enforce field applicability and canonical enum values from state machine.

## 3. Command, query and event buses

Command dispatcher maps allowlisted topics to typed handlers, authenticates, authorizes project/action, validates expected revision, checks frozen contract and budgets before effects. Persist receipt and canonical payload digest; same caller/scope/idempotency key and identical digest returns prior receipt, conflicting digest rejected. If response lost, query receipt before retry. External unknown outcomes require reconciliation; never blindly replay side effects. Query bus reads authorized snapshots; no mutable reference escapes. Event publisher validates identity and topic authority; worker output is an untrusted proposal, not authoritative state. Trusted state manager alone commits task transitions. Subscriber exceptions cannot roll back a committed state. No blocking callbacks in writer transaction.

| Topic | Type | Authority / payload minimum |
|---|---|---|
| run.start, run.cancel, run.pause, run.resume | COMMAND | authorized operator; contract/run ID, revision, idempotency key |
| project.get, run.get_status, command.get_receipt | QUERY | scoped reader; target ID |
| approval.submit | COMMAND | authorized approver; candidate/policy hash, scope, expiry |
| application.started, core.ready, engine.initialized | EVENT | core lifecycle; component/version |
| project.loaded, requirement.conflicted, research.completed | EVENT | governance/research service; scoped IDs/revision/findings refs |
| run.started, run.completed, run.stopped, run.failed | durable EVENT | state manager; run revision, outcome, reason |
| task.started, task.blocked, task.accepted | durable EVENT | state manager; task revision, outcome/evidence ref |
| candidate.created | durable EVENT | trusted capture service; immutable candidate SHA, attempt ID |
| test.started, test.completed | durable EVENT | trusted verifier; candidate/suite hash, observed result ref |
| gate.passed, gate.failed | durable EVENT | trusted policy governor; candidate, policy hash, evidence ref |
| approval.required, approval.granted | durable EVENT | approval service; decision ID, scope, hash, expiry |
| provider.quota_exhausted | durable EVENT | gateway; observed reason, usage status |
| security.policy_violation | durable EVENT | security governor; redacted finding ref |
| publishing.completed | durable EVENT | publishing broker; verified remote receipt/SHA |
| system.shutdown_requested | durable EVENT | core lifecycle; stop reason |
| progress.updated, log.chunk, resource.sample, resource.memory_warning | transient EVENT (warning becomes durable if it changes state) | scoped telemetry producers; measured fields, no invented percent |
| worker.heartbeat | HEARTBEAT | authenticated worker; liveness |

The catalog is initial normative scope; expand in P00 via versioned per-topic schemas, never wildcard authorization. Durable project-level events above include lifecycle and governance changes whenever they affect persisted state. No event, even from a trusted UI, is itself permission to perform an operation. Candidate capture and verifier independently inspect real artifacts rather than trusting agent strings.

## 4. Durable journal / transactional outbox

Trusted single writer on local SQLite WAL, FULL synchronous for critical state. In one transaction: validate fenced lease and expected revision, update state, assign next per-stream sequence, insert immutable event and command receipt if applicable; commit then notify relay. Suggested schema: stream_heads(stream_id, epoch, last_seq), event_journal(stream_id, epoch, seq, event_id UNIQUE, topic, schema_version, payload, created_at, PRIMARY KEY(stream_id,epoch,seq)), command_receipts(scope,key,digest,status,result_ref), subscriber_offsets(subscriber_id,stream_id,epoch,last_ack), relay_outbox(event_id, destination, attempts,next_attempt,status) only for reliable side-effect subscribers. Journal itself is UI outbox; do not duplicate every UI event in a second table. Event log and audit evidence have separate access/retention roles. State snapshots are authoritative; no requirement for full event sourcing. Do not perform network calls inside transactions. On restart scan committed journal/outbox; rollback yields neither state nor event. A crash after send before ACK can repeat delivery. At-least-once within retained replay horizon; no exactly-once claim. For external durable subscribers use transactional inbox/dedup where possible and idempotency/reconciliation for effects. ACK denotes applied projection, not business acceptance. Relay never marks all consumers delivered from one ACK.

## 5. Snapshot, replay and reconnect

Stream per authorized project plus separate system stream; no global order across streams. No filtering holes within a sequenced stream: either authorize entire sanitized projection stream or provide separate authorized projection with its own sequence. Cursor = (stream_id, epoch, sequence). Transient events have no durable sequence and do not affect gap detection. Snapshot reads consistent state and stream head H in one read transaction. Server then pages committed events seq > H until caught up, using journal as sole source of durable delivery; wakeups only signal new data. Live mode continues reading journal from last sent cursor, so replay/live race cannot lose events. Client applies in sequence, dedups by cursor/event ID, ACKs last contiguous applied sequence. On gap, disconnect/resubscribe from last applied cursor; bounded buffering, no applying future event before gap repaired. If epoch changes (restore/reset), cursor is ahead, below retention floor, or schema cannot be decoded, return RESYNC_REQUIRED and obtain fresh snapshot. No stale UI state labeled current. Persist client checkpoint only with corresponding projection; otherwise request fresh snapshot at launch. Slow/offline clients may be disconnected and replay on reconnect. Retention floor, disk budget, subscriber lag and audit holds governed by ConfigManager; prune only according to approved policy and preserve authoritative snapshot plus audit evidence. No silent loss on full disk: halt new state-changing work safely, expose failure on separate supervisory channel if possible, reconcile at recovery.

## 6. IPC trust boundary

Preferred Windows named pipes with explicit least-privilege DACL, local-only clients, authenticated peer identity and mutually verified server identity; do not rely on default ACL or secret pipe name. Alternative authenticated loopback transport only after ADR and negative tests; bind loopback only, protect tokens via credential broker, no token in command line/log, rotate session, reject replay. Untrusted agent OS identity cannot access trusted endpoints or credential files, cannot impersonate operator. Use OS identity + scoped session role/project authorization for each command/query/subscription; no trust in source field. Limit concurrent connections, handshake timeout, frame/read deadlines and rate limits; reject malformed input before dispatch. Avoid arbitrary path/command execution through payload. Redact secrets and private data before journal and UI; use data classification at gateway. Emergency cancellation is independent of saturated telemetry lane; watchdog can stop worker tree within OS boundary. Do not expose remote IPC in v1.0.

## 7. Engine lifecycle and Qt bridge

Core-managed service lifecycle REGISTERED → INITIALIZING → READY → DRAINING → STOPPED; failure → FAILED → RECOVERING → READY or STOPPED. Execution lifecycle separately QUEUED → RUNNING → CANCELLING → CANCELLED or SUCCEEDED/FAILED; this is not Task ACCEPTED. Pure stateless engines need only describe/execute; managed lifecycle, cancellation and health are separate capability ports. Initialization dependency graph topologically sorted, shutdown reverse order; bounded timeouts, failure rollback, health status READY/DEGRADED/UNAVAILABLE/UNKNOWN. No implicit retry of uncertain effects. Context has frozen policy/config, scoped event reporter, cancellation token, deadline, trace IDs; result has typed proposal and artifact refs. Cancellation acknowledges request then verifies actual process-tree termination. Engine reporting is restricted by identity and topic allowlist.

```python
class EnginePort(Protocol):
    def describe(self) -> EngineDescriptor: ...
    async def execute(self, request: EngineRequest, ctx: ExecutionContext) -> EngineResult: ...
class ManagedLifecycle(Protocol):
    async def initialize(self, ctx: EngineContext) -> None: ...
    async def shutdown(self) -> None: ...
class CancellableExecution(Protocol):
    async def cancel(self, execution_id: str) -> None: ...
class HealthProvider(Protocol):
    async def health_check(self) -> HealthStatus: ...
```

Qt receiver decodes validated IPC frames outside GUI thread or via nonblocking event loop, emits queued Qt signals to QObject slots with GUI-thread affinity, updates ViewModel/Qt Model/View only in GUI thread. Detach UI without stopping core; explicit stop separate. Snapshot then replay on reconnect; show offline/stale indicator; progress computed from accepted WBS or measured telemetry, unknown stays indeterminate. Core must import no Qt.

## 8. Backpressure and resource defaults (proposed, ConfigManager SSOT)

Bound in-process queues by count AND bytes: initial 256 messages/8 MiB per subscriber, 1 MiB frame ceiling, 4 clients, max 10 progress refreshes/s, telemetry 1 Hz, UI ring buffer 2,000 rows, batch log rendering. Cap disk spool by policy, measure lag and dropped transient counts. Coalesce transient progress by entity, drop oldest transient with counters; durable delivery uses journal and never relies on volatile queue. If durable subscriber exceeds buffer, disconnect and replay, never block state writer on UI. Reserved cancellation/control capacity, fair scheduling, rate-limited malformed requests. Heartbeat 5s and stale after 15s proposed; UI may detach without terminating run. Control lane target cancellation dispatch p95 <= 100 ms locally under defined workload; actual process stop deadline set by P01 based on OS tests. Event flood target 1,000 transient events/s for 60s with bounded memory, responsive UI and no durable gaps; no performance claim before measurement. Resource settings inherit AES-009 limits and security cannot be weakened by overrides.

## 9. Reference basis (consulted 2026-11-28)

- Microsoft named pipe security: https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights and https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipes — explicit access control and local-only policy.
- AWS transactional outbox: https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html — atomic write and duplicate-aware delivery pattern, not a requirement to use AWS.
- Qt for Python signals/slots: https://doc.qt.io/qtforpython-6.10/tutorials/basictutorial/signals_and_slots.html — queued delivery and receiver affinity.
- Python 3.12 queues: https://docs.python.org/3.12/library/asyncio-queue.html — bounded queue semantics; byte accounting is a separate design requirement.
- Python SQLite: https://docs.python.org/3.12/library/sqlite3.html — explicit transaction control; implementation tests still required.

See COMMUNICATION_TEST_PLAN.md for planned oracles and MASTER_BLUEPRINT_v0.5.0.md for phase gates. All untested.
