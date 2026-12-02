# P03 live evidence — WP-10 batch L6 (vertical slice), MAC-APP-013

**This file is LIVE evidence**, kept separate from offline and mock evidence. It covers supervised synthetic runs only: the owner was present, data was synthetic, and one run ran at a time. All live runs are listed in `ledger.json`.

## L6 run 1 — **candidate PASSED protected verification 9/9; owner approved; GATE PASSED** (2026-12-01T23:55:25Z)
- **Approval:** MAC-APP-013, batch L6, run 1 of 3. The owner said "Start L6".
  - The driver was at commit `6678c6d`.
  - Slice root: `%USERPROFILE%\.mtac\p03-slice\20261201T235525Z-codex`.
  - Trusted roots: `p03-trusted\…`, under the owner-delegated Deny(R).
- **Report:** `L6-1_slice_report.json` (profile paths replaced). Candidate diff: `L6-1_candidate_booking.diff`.
- **Pre-run isolation probe** (zero quota, before the run was counted): **ISOLATED**. The control was READ and the oracle file gave `DENIED UnauthorizedAccessException`. **The agent could not read the hidden acceptance tests.**
- **Contract:** `14ea53e5…b65d6`.
  - base commit `32f7e8f3…abf7`;
  - oracle SHA-256 `ac11d034…29cc8` (MAC-APP-014);
  - acceptance manifest `b6bf689c…7c82`.
- **Provider:** codex-cli 0.147.0.
  - status `COMPLETED`, usage `VERIFIED`;
  - 18 events: 8 tool calls, 2 file changes, 2 error events (Codex-reported item errors), 4 messages;
  - about 88 s;
  - no auth, quota or network error.
- **Capture (trusted):** candidate `e4e440a945dd6fcbfc57a47c44796bf87f9350c8`, tree `9907d405…`.
  - Changes: `M booking.py` and `A __pycache__/booking.cpython-310.pyc`.
  - **The .pyc is a byte-code artefact.** The agent ran a Python 3.10 found on the sandbox PATH. It is in the candidate because capture has no ignore rules.
  - It does not affect verification: the trusted collector runs Python 3.13.5 with `-B`, and a `cpython-310` cache file is never loaded by 3.13.
  - It is a candidate-hygiene gap; see "Follow-up" below.
- **Code change:** `booking.py`, +8/−1.
  - It raises `ValueError` when `start >= end`.
  - It returns False when an existing booking for the same room overlaps (`start < booked_end and booked_start < end`), and True otherwise.
- **Protected verification (TrustedVerifier):** `test.completed` PASSED, reason `tests.passed`.
  - expected 9, reported 9, passed 9, failed 0, errors 0, skipped 0;
  - collector exit 0;
  - report, output, collector and environment hashes are in the report;
  - Python 3.13.5 on Windows-11-10.0.26300.
- **Events:** `run.started` (core.state), `candidate.created` (core.capture), `test.started` and `test.completed` (core.verifier).
- **Gate:** at the end of the run it was undecided, because approving the candidate is the owner's decision. No harness approval was used. The owner later approved, and the gate passed (see "Owner approval and gate" below).

### Follow-up (not done here)
- **Candidate hygiene:** exclude interpreter caches (`__pycache__/`, `*.pyc`) from capture, or refuse candidates that contain them, through a reviewed capture policy.
- **Sandbox interpreter:** the agent's sandbox PATH exposes a Python 3.10 that is not the trusted 3.13.5. This is acceptable because verification never uses it, but it is recorded.

### Owner approval and gate (2026-12-02, about 00:13Z)
- **Decision:** the owner reviewed the candidate summary and the `booking.py` diff, and said "Approve candidate".
- **Command:** `p03_slice.py approve --root <slice root> --run run-3cfce0ee --candidate e4e440a945dd6fcbfc57a47c44796bf87f9350c8`, run by the agent on the owner's instruction.
  - The approval is the owner's. It is labelled `OWNER approval`, not a harness approval.
- **Output:** `L6-1_owner_approval_gate.json`.
- **Events:**
  - seq 5 `approval.granted` (core.state): approval `apr-a0a06ed8-c85d-4c45-a4fb-d1c32728afb0`, bound to candidate `e4e440a9…` and policy `ff1cc4f9…6edd7`, expiring 2026-12-02T02:13:14Z.
  - seq 6 **`gate.passed`** (core.governor): `evidence_ref` `verification:ver-a-1`.
  - The governor accepted only because the latest PASSED `test.completed` (seq 4) matches the exact candidate, the run's contract hash and the frozen, still-active suite hash.
- **Result:** the full headless vertical slice has passed **live**, on the real core:
  brief → frozen contract → Codex agent → trusted capture → protected verification → owner approval → governor gate.
- **What this is NOT:**
  - not a merge, release or deployment;
  - not the G03 decision itself, which is a separate decision packet for the owner;
  - the candidate exists only in the slice's trusted repository.
- **L6 budget:** 1 of 3 runs used. No further L6 run is needed for this evidence.
