# Communication acceptance plan — v0.5.0

All cases NOT RUN. Test fixtures synthetic. Independent verifier controls assertions, clock, fault hooks and state oracle. Use offline fake transport/provider for deterministic tests, then Windows real IPC and Qt integration separately; never substitute mocks for live gate. Capture candidate SHA, suite hash, OS/Python/Qt/transport versions, seed, commands, exit code, counts, timestamps, resource measurements and artifact hashes. Mandatory skip/unknown blocks gate. COM cases are additional to the original 130 benchmark cases (not added to the benchmark denominator).

| ID | Stimulus | Required oracle | Gate |
|---|---|---|---|
| COM-001 | valid authorized start command, lost reply and retry | one receipt and one run; query returns same ID | G03 |
| COM-002 | invalid fields, JSON duplicate keys, oversized/partial frame, NaN | reject before handler; no mutation; bounded memory | G03 |
| COM-003 | unsupported major/minor/topic schema | deterministic negotiation/rejection; no downgrade | G03 |
| COM-004 | duplicate event and ACK | projection changes once, contiguous cursor | G06 |
| COM-005 | disconnect after seq 10, commit 11–15 | replay 11–15 and matching snapshot | G06 |
| COM-006 | deliver 12 before 11 | no application of 12 until replay fixes gap | G06 |
| COM-007 | close desktop while synthetic run active | worker PID/run state continues by policy | G10 |
| COM-008 | reopen after state changes | authorized snapshot and replay equal independent DB query | G10 |
| COM-009 | stall subscriber, exceed queue byte/count limit | coalesce transient, disconnect laggard; writer continues | G06 |
| COM-010 | saturate queues while committing security and task events | all committed durable IDs remain in journal/replay | G07 |
| COM-011 | crash before/after commit and after send before ACK | neither/both state and event; duplicates safe | G08 |
| COM-012 | agent claims source=governor and emits gate.passed | OS identity/ACL denies, no accepted state | G03,G07 |
| COM-013 | cross-project query/subscription/replay | deny; no payload leaked; audit | G07 |
| COM-014 | emergency stop during saturated telemetry | control lane responsive, process tree termination verified | G01,G08 |
| COM-015 | event from non-GUI receiver thread | slot executes on GUI thread, no direct widget calls | G10 |
| COM-016 | 1,000 transient events/s for 60s | bounded queues, no durable gaps, measured RAM and latency | G11 |
| COM-017 | real IPC disconnect during snapshot/replay/live transition | final projection equals authoritative state, no gap | G08,G10 |
| COM-018 | substitute compatible engine and fake provider | same interface, no UI/core concrete imports | G03 |
| COM-019 | stale expected_revision / conflicting idempotency digest | reject; state and receipts consistent | G03 |
| COM-020 | expired session, forged server, remote pipe client | reject under real Windows identity/ACL; no disclosure | G01,G07 |
| COM-021 | expired retention cursor / backup restore epoch change | RESYNC_REQUIRED, fresh snapshot, no false current state | G08 |
| COM-022 | disk full, journal write failure, relay exception | rollback or safe stop; no phantom accepted event | G08 |
| COM-023 | initialization dependency cycle / failure / shutdown | reject cycle, reverse cleanup, bounded timeout | G03 |
| COM-024 | cancel races with completion / stale worker lease | fenced legal transition, no duplicate execution | G08 |
| COM-025 | event payload includes credential/private log | redact/deny before persistence and IPC; scan artifacts | G07 |
| COM-026 | two subscribers ACK independently / one disconnects | distinct offsets; no premature shared delivery marker | G06 |
| COM-027 | snapshot plus concurrent commits, repeated randomized interleavings | no missing committed seq, projection equals oracle | G06,G08 |
| COM-028 | unknown event version during replay | safe resync or compatibility error; no silent skip | G06 |
| COM-029 | flood malformed messages / idle connections | rate limits, bounded clients, cancellation lane available | G07,G11 |
| COM-030 | heartbeat lost while worker alive or dead | stale UI indicator; no inferred run success; watchdog verifies identity | G08,G10 |

G01 tests limited to POC transport/identity and process control; G03 synthetic end-to-end contracts; G06 durable stream and scheduler; G07 independent security; G08 failure recovery; G10 real Qt; G11 performance. Repeat affected cases after changes. For COM-016 measure peak RSS by process, queue bytes, durable gap count, transient drop count and control dispatch p95; compare AES-009 budget, target <=100 ms local control dispatch and <=300 MB core RSS on specified host. Termination deadline fixed at G01; no successful cancellation claim until actual process tree inspection. Include cold/warm repetitions and report raw measurements. No tests have been executed in this document revision.
