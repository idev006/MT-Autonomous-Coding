# P03 evidence — WP-P03-01: ports and contracts (AES-001/004/010)

- **Branch:** `phase/P03-walking-skeleton`, from `2433c65` (G02 PASS).
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic only.

## What was built (`src/mtac/ports/`, pure)
- **`messages`** (blueprint §4.1, MT-CP v1.0 §2–3):
  - **`Caller`:** identity and roles assigned by the boundary. An agent can never also hold a trusted role.
  - **`Command` / `Query`:** UUID ids, registered-style topics, scope, expected revision and idempotency key.
  - **`CommandResult` / `QueryResult`:**
    - statuses ACCEPTED, SUCCEEDED, REJECTED, FAILED and UNKNOWN;
    - an error is required on rejection and forbidden on success;
    - ACCEPTED is not allowed for queries.
  - **`ErrorInfo`:** a stable code, one of four classes, and a one-line safe message (no stack traces).
  - **`Event`:** the timestamp must be UTC; a durable event needs both a stream and a sequence.
  - **Payloads** are strict JSON: finite numbers, string keys, depth ≤ 32 and safe integers. They are **deeply immutable**, so caller mutations cannot leak in.
- **`application`:** the `ApplicationPort` protocol (dispatch, query, events), the single client entry.
- **`engine`** (MT-CP §7):
  - **`EngineDescriptor`:** semver, a declared operation-to-schema map, and dependencies with no self or duplicates.
  - **`check_request_supported`:** an exact schema version is required, with no implicit up- or downgrade.
  - **`ExecutionContext`:** hashes, scope, deadline, cancellation token and a scoped reporter only; no locator and no credentials.
  - **`EngineResult`:** proposals and references only. It **has no acceptance, approval or gate field**.
  - **Optional ports:** `ManagedLifecycle`, `CancellableExecution` and `HealthProvider`.
  - **Lifecycles:** the service and execution state machines; terminal states have no outgoing edges.
- **`provider`** (§4.4):
  - **Capabilities:** every capability is SUPPORTED, UNSUPPORTED or UNKNOWN, and a missing one counts as UNKNOWN. `require_capabilities` fails closed on UNKNOWN (AI-03 part).
  - **Requests:** RESTRICTED data is denied; `Budget.paid_spend_allowed` defaults to False.
  - **Results:** QUOTA_EXHAUSTED goes together with usage EXHAUSTED; measured usage only with VERIFIED or ESTIMATED; `stop_run` is set for AUTH_FAILED and QUOTA_EXHAUSTED (stop on the first 401).
  - **Events:** unmapped provider events are kept by reference, not dropped.
- **Design decision:** synchronous ports (`docs/roadmap/P03_PLAN.md`).

## Tests
- **`tests/unit/test_ports.py`** (17 tests): message, engine and provider rules. COM-018 (part): two different engines are driven through the ports only. Thread-safe cancellation is covered.
- **`tests/architecture/test_domain_purity.py`:** ports added. They may import only stdlib plus `math` and `threading`, and `mtac.domain`/`mtac.ports`; no clock, filesystem or environment calls.
- **Composition-root fitness** already covers `mtac.ports` as an inner layer (transitive closure).
- **Product suite:** `.venv\Scripts\python.exe -m unittest discover -s tests -t .` gives **112 run / 111 pass / 1 skip / 0 fail**, exit 0. The skip is the PATH-04 symlink variant.
- **Ad-hoc mutation check of the port guards** (scratch copy): **14/14 killed**. The first run reported 13/14 only because one search pattern was mistyped and the mutation never applied; corrected and re-run, it was killed.

## Limitations
- These are contracts only. Nothing dispatches, persists or executes yet (WP-02 to WP-09).
- COM-018 is partial: true substitution through the registry and composition root comes with WP-03.
- AI-03 is the contract part only; the gateway enforcement comes with WP-07.
