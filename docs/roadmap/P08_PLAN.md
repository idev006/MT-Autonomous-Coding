# P08 plan: recovery and night shift (G08 "endurance/stop/recovery")

- **Authority:**
  - MAC-APP-035 (G07 PASS) allows P08 to start; MAC-APP-036 ("Start P08") starts it.
  - The AI team works under the MAC-APP-030/034 rules: plan, record team decisions before the code they govern, build, verify, review (Fable 5.2), up to a G08 decision packet.
- **Branch:** `phase/P08-recovery-endurance`, cut from `phase/P07-qa-security` at `ecc85ac` (code identical to the G07 candidate `0c9bae5`).
- **Scope source:**
  - WBS and blueprint §10 P08: "backup, reconciliation, watchdog, 1/4/8h trials"; gate "G08 endurance/stop/recovery".
  - Blueprint §4.8 (resources: low memory/disk pauses new work and stops at the hard floor; persisted UTC deadlines; monotonic clock; 8-hour window; RES-01..05).
  - Blueprint §7: failure taxonomy (DB lock bounded retry; disk full stop; quota checkpoint safe stop; emergency stop verifies the process tree; no auto resume by default), persistence (WAL, single writer, synchronous FULL, online backup and restore drill, reconcile Git refs, receipts and process identity before retry; unknown outcomes are reconciled, never replayed).
  - Blueprint §8 SEC-09 (budget), SEC-10 (emergency stop), SEC-18 (backup/restore verification); §9 "recovery 100% of defined scenarios"; §1 "a safe quota stop is correct but not an endurance pass".
  - `docs/testing/TEST_PLAN_ALL_DIMENSIONS.md` G08 row: D9, D13; REC-02/03, END-01–03, RPT-01, COM-011/017/021/022/024/030, ADV-22–25/28; threshold "recovery 100 % of scenarios; 8 h active window without quota early-stop pass". D7 (process control and stop, then G08): SEC-10, ADV-30, COM-014 (TP-T07-04).
  - `docs/testing/COMMUNICATION_TEST_PLAN.md` COM-011, COM-017, COM-021, COM-022, COM-024, COM-030.
  - RTM rows with a P08/G08 part: AES-009 (END-01–03 part), AES-015 (COM-023/024), AES-016 (COM-010/011/021/022), MAC-010 (REC-02), MAC-020 (RPT-01), SEC-09, SEC-10, SEC-18.
  - MT-CP §4–5 (transactional journal, epoch, retention floor, resync), §7 (control lane).
  - Carried: P-1 (real provider-tree cancel, cancel during verification, restart after an effect began is recovered, not just stopped) must close before P08 closes.
- **Out of scope** (nothing here pulls them forward):
  - IPC transport and worker process (P10): the real-IPC parts of COM-017 and COM-030 are recorded BLOCKED on P10 (W-3).
  - Publishing (P09): ADV-23 crash during push.
  - Benchmarks with fixed denominators (P11, RES-01–05 targets): P08 measures, it does not certify the budgets.
  - OS identity (ADR-007 option B, C-3): unchanged.
- **Mode:** offline, fake or recorded providers, synthetic data, supervised.

## What P08 cannot close without the owner
- **Endurance trials (END-01..03).** A 1 h, 4 h and 8 h active workload is by definition long and, at 4 h and 8 h, not watched throughout. The standing rule is "synthetic, supervised work only; no unattended runs". Each trial needs the owner's approval of: the workload (fake provider only, or a live provider batch), the duration, and whether it may run unwatched. The AI team builds and smoke-tests the harness (minutes, supervised) and asks before any trial.
- **"Without quota early-stop pass".** With a fake provider there is no real quota, so a fake-provider 8 h run shows MTAC's own endurance (memory, handles, journal growth, watchdog) but not provider endurance. A live-provider 8 h run is a separate owner batch (Q-1 style) and may end in a quota stop, which is correct behaviour but not an endurance pass (blueprint §1).

## Work packages
Design details the documents do not fix are team decisions TD-019.. in `docs/governance/TEAM_DECISIONS.md`, accepted before code.

| WP | Content | Source | Tests |
|---|---|---|---|
| WP-P08-00 | this plan; team decisions | MAC-APP-036 | Fable plan review |
| WP-P08-01 | **Online backup, restore drill, cross-epoch reads** (REC-03, SEC-18, schema v18): backup through the SQLite backup API with a verified manifest; restore with a new epoch, history still readable and chained across the epoch; reviewed recovery from a broken chain by restore (TD-013 item 5) | §7 persistence; §8; SEC-18; COM-021 | restore drill; tampered or mismatched backup refused; v17→v18 migration |
| WP-P08-02 | **Reconciliation** (REC-02, ADV-22, COM-011, COM-024, P-1 restart part): `effect.begun` before each effect; an effect begun by an earlier process is never re-run (amends TD-010 item 1); the run goes RECOVERING until the operator resumes; orphan job trees killed by verified identity; crash windows injected by hard exit | §7; MT-CP §4; AR4-18 | crash-window matrix in a child process; fenced cancel-vs-completion race |
| WP-P08-03 | **Store faults** (ADV-24, ADV-25, COM-022): DB lock gives a bounded retry then a typed conflict; a full store (forced with `max_page_count`) and a journal write failure roll back and stop safely with no phantom event | §7 failure taxonomy | fault tests on a real SQLite file |
| WP-P08-04 | **Retention floor and resync** (COM-021): a cursor below the retention floor, or from another epoch, gets RESYNC_REQUIRED and a fresh snapshot | MT-CP §5 | COM-021 tests |
| WP-P08-05 | **Watchdog, heartbeat and deadlines** (COM-030, RES-02, RES-04, ADV-28): heartbeat recorded; a stale worker is shown stale, never inferred successful; the watchdog checks process identity; low memory or disk pauses new work, the hard floor stops the run | §4.8; MT-CP; AR5-17 | fake probe tests; Windows memory probe test |
| WP-P08-06 | **Emergency stop under load** (ADV-20/21/30, SEC-02, SEC-10, COM-014, TP-T07-04, P-1 cancel during verification): cancel tokens and kill trees first, then write; stop during an event flood with a real child tree; latency recorded; cross-process stop BLOCKED on P10 | §7; D7 | stop-under-load test with latency evidence |
| WP-P08-07 | **Quota checkpointed pause** (SEC-09, ADV-18 part, ADV-27 regression): quota or provider-unavailable → checkpoint and RUNNING→PAUSED (amends TD-003 item 7); resume only by the operator with fresh preflight | §7; §8 SEC-09 | checkpoint/resume tests |
| WP-P08-08 | **Run report** (RPT-01): the core builds an evidence-backed handover report for a run from the journal and the evidence manifest; every statement links to an event or artifact | §8, §9; MAC-020 | report tests: no unbacked claim |
| WP-P08-09 | **Endurance harness** (END-01..03): a synthetic fake-provider workload driven through the facade; samples memory, handles, CPU, store size and lag; watchdog on; writes evidence; supervised smoke only until the owner approves trials | §4.8; D13 | harness self-test; smoke run |
| WP-P08-10 | **G08 registry, evidence and packet**: registry of every G08 case; suite run; FULL; mutation check; Fable code review; packet; kanban, handover and traceability | EVIDENCE_PROTOCOL | outputs; packet |

**Team decisions:** TD-019 scope and registry; TD-020 store faults (WP-03); TD-021 backup and restore (WP-01); TD-022 reconciliation (WP-02); TD-023 retention floor (WP-04); TD-024 heartbeat and watchdog (WP-05); TD-025 emergency stop (WP-06); TD-026 quota checkpoint and continuation (WP-07); TD-027 run report and endurance harness (WP-08, WP-09).

**Starting point (code survey of `ecc85ac`):** WAL, `synchronous=FULL`, single owner lock and `BEGIN IMMEDIATE` exist; the epoch is made once and never changes; there is no backup, restore, retention, integrity check, reconcile, heartbeat, watchdog, resource probe, stop-latency measurement or run report; `sqlite3.OperationalError` surfaces raw; a restart re-runs an in-flight effect; the RECOVERING run state exists but is unused; `cancel_deadline_seconds` is unused.

**Order:** WP-03 (store faults, used by the rest), WP-01, WP-02, WP-04, WP-05, WP-06, WP-07, WP-08, WP-09, WP-10.

## Definition of done (G08 candidate)
- Every G08 case ID is in the registry with PASS from an actual run, or NOT_RUN or BLOCKED with the reason and the gate or owner action that unblocks it. Nothing skipped counts as a pass.
- Recovery: every defined scenario passes (100 %).
- Endurance: the trials the owner approved have run and their evidence is recorded; trials not approved are NOT_RUN, not passed.
- FULL still passes; the P08 mutation check kills every guard mutant; Fable review has no open MAJOR.
- The G08 decision is the owner's.
