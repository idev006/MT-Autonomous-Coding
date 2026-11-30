# P01 — target-host evidence after ADR-026 (W1 is the target, 2026-11-30)

ADR-026 / MAC-APP-005 made the owner's development host (W1) the v1.0 target, and the AES-009 budgets are unchanged. Every W1 measurement recorded so far therefore counts as target-host evidence. Each budget is judged on its own, with no averaging.
- **New input:** the owner ran the offline bundle (`run_w2.ps1`) on W1 at 2026-11-30T12:27Z. The sanitized result is `live/target_bundle_run_w1.json`; user, profile and computer names are redacted.
- **Earlier inputs:** STEP1 (iteration 9), LIVE_L4 (iteration 14), PACKAGING_UI (iteration 15) and the bundle dry run.
- **Reviewer:** AI self-review.

## Owner bundle run (W1)
- **Memory:** 18,370 MB total; **2,610 MB available at start** (85% load); 3,077–3,130 MB available later.
- **Suites:** offline lab suite 100 run / 73 pass / 27 skipped (Codex hidden); spec suites 24/24.
- **Cancel, 30 trials per mode:** all exited in every trial. Observed exit p95 / max: tree 11.6 / 14.5 ms, hang 10.9 / 11.2 ms, flood 10.6 / 14.0 ms.
- **Resource probe:** sampler control 11.8% against an expected 12.5%. Idle pipe server: working set 20.0 MB; CPU mean 0.02%, max 0.39%.
- **Dispatch, 100 calls:** p50 0.79 ms, p95 0.95 ms, max 1.41 ms.
- **Startup to ready (30 each):** core lab modules p50 309 ms, max 346 ms; QApplication p50 498 ms, max 579 ms.
- **Frozen Qt app:** 5/5 passed all checks; process wall time 4.5 s (first), then 2.3–2.5 s.

## AES-009 budgets on the target host
"Proxy" means the MTAC core and UI do not exist yet (no P02+ code), so lab spikes stand in for them. **No budget is closed by a proxy.**

| Budget | Measured on W1 | Assessment |
|---|---|---|
| core peak RSS ≤ 300 MB | idle pipe-server spike 19.2–20.1 MB | within (proxy) |
| UI ≤ 250 MB | not measured for a UI process | NOT_RUN |
| idle core CPU ≤ 2% of host | 0.02% mean, 0.39% max | within (proxy) |
| core cold start ≤ 2 s | lab module import 294–731 ms (two runs, warm OS cache) | within (proxy, warm only) |
| UI cold start ≤ 3 s | unfrozen QApplication p50 498–639 ms. **Frozen app process wall time over 15 runs: 2.3–11.0 s**, only 4/15 under 3 s. That wall time includes the in-app checks, so it is an upper bound. | **Superseded by STARTUP_EVIDENCE.md:** those times were process wall time, not time-to-window. Measured time-to-window: Thai in the default font p50 about 2.0–2.5 s, p95 up to 3.4–4.5 s (at risk); **Thai with the `Leelawadee UI` font p50 about 1.1 s, p95 1.4 s, 10/10 under 3 s**. Within, with mitigation (proxy); cold-cache first run unmeasured |
| local command p95 ≤ 100 ms | authenticated pipe round trip p95 0.95 ms / 6.6 ms / 24.5 ms (3 runs) | within (proxy) |
| available memory reserve ≥ 1536 MB | 2.6–3.1 GB available under normal desktop load | within, but **only about 1 GB of headroom** above the reserve while a user's other apps run |
| provider tree (measured separately) | `codex exec` tree working set max 278–313 MB; peak committed 268 MB | recorded; fits within the current free memory |
| 8 h unattended window | not run (P08; also blocked by ADR-007 until option B or E2) | NOT_RUN |

## G01 rows affected
- **T01 runtime:** the target-host run is now W1, which **passes**. The clean-machine check (W3) is still owed.
- **T07 cancellation:** the target distribution is measured (fixture p95 ≤ 12 ms, max 91 ms; live exec ≤ 2.4 ms). Proposed deadline: 5 s, observer-verified, as an ADR input.
- **T11 resources:** target measurements exist for every proxy budget. Remaining:
  - UI cold start is **at risk**;
  - UI RSS has not been measured;
  - the real MTAC core and UI do not exist yet, so the budgets are finally judged at P10/P11.
