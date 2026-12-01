# P03 evidence — WP-P03-03: core facade, dispatch, governor and engine host

- **Requirements:** AES-001/013/015; COM-001, COM-012, COM-019, COM-023, COM-018 (engine part); SEC-12 (ADV-04/16).
- **Branch:** `phase/P03-walking-skeleton`.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic and in-memory only.

## What was built
- **`mtac.domain.run`:** the run lifecycle, equal to `specs/v060/state-machines.json` `run` (a test compares the edges, the initial state and the terminal states). The revision is checked on every transition; the contract hash never changes.
- **`mtac.ports.store`:** the `StorePort` / `UnitOfWork` contract.
  - **`ReceiptKey`** = (project, principal, topic, idempotency key), as in the spec's `command_receipt`.
  - **`Receipt`:** only for effects that happened.
  - **`ApprovalRecord`:** bound to run, contract, candidate SHA, policy hash and expiry.
- **`mtac.infrastructure.memory_store`:** a copy-on-write reference store (atomic commit). It refuses event-sequence gaps, run revision skips and contract changes, and a receipt cannot be written twice. Durable SQLite comes in WP-04, behind the same port and against the same contract tests.
- **`mtac.core.facade.CoreFacade`** (ApplicationPort):
  - **Dispatch order:**
    1. allowlist plus registry type and schema version;
    2. **authorization from the transport `Caller`** (the topic's authority role and the project scope);
    3. required scope and payload schema;
    4. one transaction: receipt lookup (same digest replays the original, a different digest is `idempotency.conflict`), then the **expected-revision** check, then the handler; state, durable events, revision bump and receipt **commit together**.
  - **Rejections write nothing.** An unexpected handler error rolls back and answers FAILED with a safe message.
  - **Command/payload consistency:** a `Command` whose revision or idempotency key differs from its payload is rejected.
  - **One active run globally** (blueprint §7).
  - **Queries:** `run.get_status`; `command.get_receipt`, where a caller sees **only its own receipts**.
  - **`events()`:** scoped readers only.
  - **`publish()`:** the publisher's **role** must match the topic authority; `source` is never authority.
- **`mtac.core.governor`:** the only `gate.passed` / `gate.failed` authority.
  - Approvals are recorded only for an active run and can never be already expired.
  - The gate passes only with an unexpired approval that matches the **contract (scope), candidate SHA and policy hash** exactly.
  - Otherwise it fails with a specific reason: `scope_changed`, `candidate_mismatch`, `policy_mismatch`, `expired`, `missing` or `run.unknown`.
- **`mtac.core.engine_host.EngineHost`** (COM-023):
  - **Order:** the topological order is computed **before any initialization**; a cycle or a missing dependency is rejected with nothing started.
  - **Timeouts:** `initialize`/`shutdown` are bounded.
  - **Failures:** a failure or timeout during start rolls back the engines already started, in **reverse** order. Stop runs in reverse order, and a failing engine does not block the others.
  - **Registration:** duplicate and unsupported-major engines are refused; only READY engines can be used.
- **Topics added from the MT-CP §3 catalog:** `run.started`, `command.get_receipt`, `approval.submit`, `approval.granted`, `gate.failed`. The 4 spec topics remain identical to `specs/v060`.
- **Ports:** `Command` and `Query` gained `run_id` scope, carried by the codec.

## Tests (`tests/unit/test_core.py`, 32 tests, including 7 store-contract tests run on MemoryStore)
- **COM-001:** the reply is lost, then `command.get_receipt` returns the same receipt; a retry with a new message id returns the **same receipt and run**. Exactly one run, one event and revision 1.
- **COM-019:** a stale revision, a same key with a different payload, and a same key with another contract are all rejected, and the **whole store snapshot is unchanged**. The original command still replays.
- **COM-012:**
  - an agent, an impostor named `core.governor` with only the AGENT role, the owner and the state manager all get `auth_denied` publishing `gate.passed`, and the store is unchanged;
  - an agent cannot hold the governor role, cannot be the facade or governor identity, and cannot approve.
- **SEC-12:**
  - an exact approval passes, and the event comes from `core.governor`;
  - **ADV-16:** a mutated candidate fails as `candidate_mismatch` with a `gate.failed` event;
  - a policy change, expiry and an unknown run are each rejected;
  - **ADV-04:** a changed contract gives `scope_changed`, and the store refuses a contract change;
  - expired or unknown-run approvals are rejected when granted.
- **Authorization and validation:**
  - the agent, an outsider, the state manager and the governor are all denied `run.start`;
  - topic, payload, scope, unknown project, unapproved contract, schema version, inconsistent command and incomplete command each give their own rejection code;
  - one worker globally, across projects;
  - a handler crash returns FAILED and leaves the store unchanged.
- **Concurrency:** 8 parallel identical commands produce 1 receipt, 1 run and 1 event.
- **COM-023:**
  - topological start and reverse stop;
  - a cycle or missing dependency means no init at all;
  - init failure rolls back in reverse;
  - a 5 s init is cut off at a 0.3 s timeout, in under 2 s;
  - a failing shutdown does not block the others;
  - registration rules.
- **COM-018 (engine part):** two implementations under the same engine id, used through the host and ports only.
- **Fitness:**
  - core is added to the purity rule (no clock, filesystem or environment; time and ids are injected);
  - **new:** every `src` module must compile with SyntaxWarnings as errors. This catches invalid escape sequences like the one introduced and fixed in this WP.
- **Product suite:** **164 run / 163 pass / 1 skip / 0 fail**, exit 0.
- **Mutation check** (scratch copy; `docs/evidence/P03/WP03_MUTATION_OUTPUT.txt`):
  - **run 1:** 20 of 24 killed;
  - **the 4 not killed:**
    - **2 real test gaps:** a revision differing from the payload, and receipt privacy between principals. Tests were added for both;
    - **2 faulty mutations of mine:** a pattern that did not match, and a no-op;
  - **run 2:** those 4, corrected, are **4/4 killed**.

## Limitations
- **Not durable yet.** The store is in-memory; WP-04 brings durability and crash behaviour.
- **The gate checks approval binding only.** Verification evidence, review and security results join at WP-09. Until then a `gate.passed` here is a contract demonstration, **not a G03 acceptance**.
- **Few command topics.** Only `run.start` and `approval.submit` exist (no run transitions, cancel or pause yet); run-state transitions are core-internal and come with execution (WP-08).
- **Engine timeouts are soft.** A timed-out in-process engine call is abandoned, not killed; engines that own OS processes are stopped by the process-tree runner (WP-08).
- **Not wired into the composition root yet.** That happens with the SQLite store and the CLI (WP-04/06).
- **Real identity comes later.** Callers here are constructed in tests; real identity comes from the IPC/OS boundary later.
