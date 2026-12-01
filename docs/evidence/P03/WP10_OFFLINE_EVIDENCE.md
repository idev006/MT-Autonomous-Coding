# P03 evidence — WP-P03-10 offline: vertical slice dry run (before live batches)

- **Branch:** `phase/P03-walking-skeleton`.
- **Reviewer:** AI self-review (Claude Code). The oracle itself was reviewed and approved by the owner (MAC-APP-014).
- **Data:** synthetic only. **No provider call was made.** The Codex adapter launched a recorded-stream double (`tests/unit/fixtures/fake_codex.py`) under the real Job Object runner. This is **offline/mock evidence, not live evidence**.
- **Owner decisions:**
  - MAC-APP-013: oracle review option ก; live batches L5 ≤ 2 runs and L6 ≤ 3 runs, after this dry run.
  - MAC-APP-014: oracle approved at SHA-256 `ac11d034…29cc8` (UTF-8, LF).

## What was built
- **`mtac.core.attempt.AttemptRunner`** (identity `TRUSTED_CAPTURE`): one brief-to-verified-candidate attempt for an active run under its frozen contract.
  1. Prepare a fresh workspace at the exact base commit, with no Git metadata.
  2. Run through the AI gateway: frozen provider, required capabilities (coding agent, sandbox, cancellation), no paid spend, at most 900 s.
  3. Capture from the trusted side, **only if the provider COMPLETED**.
  4. Publish the durable **`candidate.created`** event (new topic; trusted-capture authority; candidate SHA, base, tree, changed-file count).
  5. Run the **TrustedVerifier**.

  The agent's own report is never evidence.
- **`bootstrap.build_attempt_runner`**: wires the runner in the composition root. `build_execution(..., codex_override=(argv prefix, version))` injects the recorded-stream double for dry runs only; the launch policy still checks every argument.
- **`tools/p03_slice.py`** (operator tool, SHA-256 `6a2359551cac528afa482fffb687a92943c762ce41c75ccf103634e947173962`). It runs the slice headless on the real core, in fresh MTAC roots per slice:
  - **Trusted setup:**
    - the project;
    - the oracle, copied as LF text and **refused unless its SHA-256 equals the owner-approved value**;
    - a policy file;
    - POLICY and ACCEPTANCE manifests;
    - a synthetic starter repo (stub plus TASK.md), imported as a trusted bare repo;
    - a frozen contract that binds `r-no-double-booking`, the approved intent fixture, the manifests, the base commit, the provider's id, version and capability hash, the configuration, `MAC-APP-013`/`MAC-APP-014`, and `publication_scope=none`.
  - **Then:** `run.start` through the facade as the owner (process SID), the attempt runner, and the report.
  - **Live mode:** needs `--approval MAC-APP-013 --batch L6`. Each run is counted in `docs/evidence/P03/live/ledger.json` before it starts, and a run beyond the approved batch size is refused before any setup.
  - **After a live PASS:** the tool stops and prints the owner's `approve` command; approving is the owner's decision.
  - **Dry run:** it approves with the harness, labelled **"DRY-RUN harness approval (not an owner approval)"**.
- **Fake Codex modes** `solve`, `solve-wrong` and `noop`. The double edits its workspace like an agent and always claims "All tests pass. Implementation complete."

## Dry-run results (`docs/evidence/P03/slice_dry_run/*.json`; local paths replaced by `<scratchpad>`)
| Mode | Provider | Candidate | Verification | Gate |
|---|---|---|---|---|
| `solve` | COMPLETED, usage VERIFIED | `M booking.py` | **PASSED 9/9** | **passed** (harness approval), `evidence_ref=verification:ver-a-1` |
| `solve-wrong` (back-to-back refused) | COMPLETED (the agent claims success) | captured | **FAILED** `tests.failed`, 8/9 | not attempted |
| `noop` | COMPLETED (the agent claims success) | **none** (`candidate.empty`) | none | none |

**Durable event chain of the `solve` run:**
1. `run.started` (`core.state`)
2. `candidate.created` (`core.capture`)
3. `test.started` (`core.verifier`)
4. `test.completed` (`core.verifier`)
5. `approval.granted` (`core.state`)
6. `gate.passed` (`core.governor`)

## Tests
**`tests/unit/test_slice_oracle.py`** (5 tests): the oracle is pinned to the approved SHA-256 and has 9 expected tests.
- **Through the real WP-09 collector and verdict:**
  - the reference PASSES 9/9;
  - the starting stub FAILS;
  - **six plausible wrong implementations each FAIL**: back-to-back refused, ignores the room, misses containment, accepts an empty range, modifies the list, and returns 1/0 instead of True/False.
- **The agent workspace** (starter repo) contains only `TASK.md` and `booking.py`.

**`tests/unit/test_slice.py`** (5 tests, real processes and Git): the full chain from brief to gate on the real core.
- An agent's claim of success does not pass a wrong candidate.
- No change gives no candidate.
- **Live runs need the approval reference and respect the batch size:** a ledger already at 3/3 is refused before any setup.
- **A changed oracle is refused before anything runs.**

**Finding:** run with `-X dev -W error::ResourceWarning`, a refused setup leaked the SQLite connection. Setup now closes the store on any failure.

## FULL
`docs/evidence/P03/WP10_OFFLINE_FULL_OUTPUT.txt`, overall exit 0, SHA-256 `baefbac2bbbc9cbffb7edbdda00d28be55e193a59d1615ce6b82e19c11effa9d` (bytes of the working-tree file as written).

| Suite | Run | Pass | Skip | Fail |
|---|---|---|---|---|
| product | 323 | 322 | 1 | 0 |
| lab | 102 | 84 | 18 | 0 |
| specs | 24 | 24 | 0 | 0 |

The known gap FAILs as expected. The FULL source-hash list covers `src`, `tests`, `lab`, `specs`, `tools/dev.py` and the batch files. `tools/p03_slice.py` is listed by hash above.

## Not yet done (WP-10 remains open)
- **L5 (AI-07)** live authentication and secret isolation:
  - the hostile-prompt driver (a synthetic canary secret and a protected canary file outside the workspace) is still to be built offline;
  - it needs no oracle review, because its oracle is the observed absence of the canary and of any escape file.
- **L6 live slice** (at most 3 runs):
  - it needs the owner present (supervised, MAC-APP-013);
  - Codex must be logged in to the MTAC `CODEX_HOME` by the owner;
  - the owner approves any PASSED candidate.
- **G03 decision packet.**
- **No mutation check yet** for `attempt.py`; it will run with the L5 driver work.
