# P03 evidence — WP-P03-07: Universal AI Gateway and Codex CLI adapter, offline part (AES-010; AI-01..06)

- **Branch:** `phase/P03-walking-skeleton`.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic only. **No provider process was started and no Codex call was made in this WP.** AI-07 (live authentication and secret isolation) needs an owner-approved batch and is **NOT_RUN**.

## What was built
- **`mtac.core.gateway.AIGateway`** (trusted core). It enforces policy whatever the adapter does:
  - **Frozen provider:** the provider must be the one frozen in the run contract: same id, the **same observed version** and the **same capability-map hash** (`ports.provider.capabilities_hash`).
  - **AI-03:** required capabilities must be SUPPORTED; UNKNOWN or UNSUPPORTED is refused before start.
  - **AI-06:** no paid spend and **no fallback**: exactly one provider is tried, and a failure is returned, never retried on another provider.
  - **Health:** the provider must report READY.
  - **AI-04:** a cancellation token and the earlier of the contract and request deadlines. The gateway cancels the provider and waits for it.
  - **AI-02:** events must arrive in order with no gaps, otherwise the result is FAILED (`provider.event_gap`).
  - **AI-05:** quota exhaustion and authentication failure end the run (`stop_run`). Quota exhaustion is published as the durable **`provider.quota_exhausted`** event (from the MT-CP §3 catalog) under the gateway identity, with the run's correlation id.
- **`mtac.providers.codex_cli.CodexCliProvider`**, built on P01 evidence:
  - **Version pin:** 0.147 only; any other version is refused and never parsed by guess.
  - **Launch policy:** the P01-verified rules are re-implemented and applied **before any spawn**. Forbidden bypass, provider and profile flags; the four required flags; the elevated Windows sandbox; `-s read-only|workspace-write` only; `-C` workspace; `-c` keys and values allowlisted; the credential store pinned to keyring; `shell_environment_policy.inherit="core"`; `CODEX_HOME` must be the MTAC home and never `~/.codex`.
  - **Task text:** placed after `--`, so it can never be parsed as a flag.
  - **Event mapping:** only the event and item types observed in real 0.147 runs are mapped. Anything else is kept as UNMAPPED (type, key names, SHA-256 of the raw line). An invalid JSON line makes the result FAILED (`provider.invalid_output`). Usage is VERIFIED only from numeric `turn.completed` fields, otherwise UNKNOWN (never zero). A patch rejection is derived from stderr.
  - **Stop on the first 401** (G01 constraint): Codex itself retries about 10 times over about 60 s (P01 `t02_noauth_live`). The first `401 Unauthorized` line terminates the whole tree and gives AUTH_FAILED.
  - **Quota:** a usage-limit message gives QUOTA_EXHAUSTED with no retry.
  - **Capabilities declared:** CODING_AGENT, TEXT_GENERATION, STRUCTURED_OUTPUT, SANDBOX, CANCELLATION and USAGE are SUPPORTED; SESSION, RESUME and EMBEDDING are UNSUPPORTED; VISION and TOOL_CALLING are UNKNOWN (not verified in P01).
- **`mtac.ports.process.ProcessRunnerPort`:** the process-tree runner contract. The real Job Object runner arrives in WP-P03-08.
- **`PathManager` additions:**
  - **`codex_home()`:** the MTAC-owned Codex home. Refused if unset or equal to `~/.codex`.
  - **`child_environment()`:** the **allowlisted** environment for child processes (the P01 TP-T09-06 list).
  - **Fitness change:** this is the **single, narrow exception** to the "no environment reads" rule, enforced by a test. Any other environment read, including elsewhere in `paths.py`, still fails, and a negative control proves it. The rule's intent (no environment variables as hidden configuration, §4.3) is unchanged.
- **Fitness:** providers may not import core, shells, infrastructure, bootstrap, engines or SQLite. The core still cannot import providers.

## Tests (`tests/unit/test_gateway.py`, 20 tests; streams replay the **shapes** of real 0.147 output from P01, with synthetic content)
- **Adapter:**
  - the completed stream maps to 8 typed events in sequence, with file changes and exit codes kept and verified usage;
  - **the first 401 stops the run**: the tree is terminated after reading 3 of 14 lines, and the remaining 401 retries are never read;
  - network loss gives a retryable FAILED;
  - quota gives QUOTA_EXHAUSTED and termination;
  - an invalid JSON line, a truncated stream and an unknown item type (kept as UNMAPPED) are each handled;
  - missing usage fields give UNKNOWN, never zero;
  - a patch rejection is derived from stderr;
  - read-only mode is used when writing is not permitted.
- **Launch policy:**
  - the real argv passes;
  - 5 policy violations, an unset `CODEX_HOME` and the default home are each refused, and **nothing is spawned**;
  - `start()` itself enforces the policy (test added after the mutation check);
  - paid spend is refused.
- **Child environment:** synthetic `OPENAI_API_KEY`, `GH_TOKEN`, `*_SECRET` and proxy variables never reach the child; `SystemRoot` does.
- **Version:** 0.148 is refused, and the default home is refused by PathManager.
- **Gateway (AI-01 parity):** the same scenarios run on both the **FakeProvider** and the **real Codex adapter** over a scripted runner:
  - completed;
  - auth failure stops the run;
  - quota stops the run and is **published**;
  - cancellation before start launches nothing;
  - cancellation mid-run, and the deadline, give CANCELLED and TIMED_OUT, with the provider terminated.
- **Gateway policy:**
  - UNKNOWN or UNSUPPORTED capabilities, paid spend, a changed version, changed capabilities and an unavailable provider are each refused before start;
  - **no fallback**: when the frozen provider fails, a second registered provider is never started;
  - an event gap gives FAILED;
  - an agent cannot be the gateway identity or publish a quota event.
- **FULL:** `docs/evidence/P03/WP07_FULL_OUTPUT.txt`, overall exit 0, SHA-256 `5866c8ca326bb9b86235104210cda92cf3a07c509f01481713f003d2bceb830b`.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product | 250 | 249 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  The known gap FAILs as expected.
  - **Flake observed during the work:** one hook run had a timing failure in the P01 lab named-pipe spike (`test_forged_server_detected_before_and_after_send`, BrokenPipe). It is unrelated to this change; the next run of the same suite and this FULL run passed. Recorded, not hidden.
- **Mutation check** (`docs/evidence/P03/WP07_MUTATION_OUTPUT.txt`):
  - **run 1:** 27 of 28 killed;
  - **the survivor** was a real gap: nothing proved that `start()` calls the launch policy. A test was added;
  - **run 2:** all 28, **28/28 killed**.

## Findings during the work (fixed)
- **Quota stop could not be recorded.** The gateway published the quota event without a correlation id, so the event failed validation. `run()` now requires the correlation UUID of the command that started the work.
- **Test error, not a product bug.** On Windows, `os.environ` upper-cases names, and environment names are case-insensitive for the child anyway; the test now compares case-insensitively.

## Limitations
- **AI-07 live is NOT_RUN.** Real authentication, a real event stream and secret isolation need an owner-approved Codex batch.
- **The quota wording is not live-verified.** P01 simulated exhaustion offline only, so the patterns (`usage limit`, `usage_limit_reached`, `insufficient_quota`, `quota exceeded`) are conservative assumptions. This needs confirmation when a real limit is observed. **429 alone is not treated as quota.**
- **The gateway is not wired into `build_core` yet.** That needs the real process runner and a `codex --version` probe (WP-P03-08).
- **One-shot runs only.** Structured output and `-o last_message` arguments are supported in argv, but no session or resume (ADR-003).
- **Workspace isolation is the runner's and ADR-007's job.** The gateway does not prove the workspace is isolated (WP-P03-08, G07).
