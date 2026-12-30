# Execution backlog and phase exit checklist

Derived work packages for Coding Agent; not a new requirements baseline. Before any task make a READY record with exact requirement IDs (from RTM), dependency, scope, budget, oracle, security policy and evidence. No arbitrary completion percentages.

## Kanban board

**Last updated:** 2026-12-30.
**Branch tip:** `phase/P07-qa-security` (from `3741074` on `phase/P06-workflow`). G06 PASS (MAC-APP-032, 2026-12-28), candidate `a18b807`. P07 built under MAC-APP-033/034. Last gate: **G07 PASS** (MAC-APP-035, 2026-12-30), candidate `0c9bae5`, C-3 open, Q-1..Q-4 carried. P08 not started (owner's word needed).

**How this board is kept:**
- The AI team updates it in the same commit whenever a work package, gate or open item changes column. It is not left until a phase ends.
- A card moves to **Done** only on its evidence (a file in `docs/evidence/` or a receipt), and a gate only on the owner's recorded decision in `docs/ssot/APPROVAL_REGISTER.md`.
- The board shows state, not new scope. The work packages come from the phase plans in `docs/roadmap/`.

### ✅ Done
| Phase | Work packages | Gate (owner decision) |
|---|---|---|
| P00 Foundation | approval, MIT licence, runtime and P00 transport ADR, remote receipt | G00 (issue #1, remote tree) |
| P01 Feasibility | T01–T11 on the target host: real Codex, isolation, cancel, IPC, credentials, Qt packaging, resources | G01 PASS (MAC-APP-008, 2026-11-30) |
| P02 Core skeleton | WP-P02-01..06: bootstrap, PathManager, ConfigManager, composition root, project and discovery domain, G02 evidence | G02 PASS (MAC-APP-012, 2026-12-01) |
| P03 Brief to code | WP-P03-01..10: ports, MT-CP codec, facade, trusted journal, frozen contract, CLI, provider gateway, Git candidate, protected verification, vertical slice | G03 PASS with C-1..C-7 (MAC-APP-017, 2026-12-02) |
| P04 Research and knowledge | WP-P04-00..09: provenance, injection defence, trusted fetcher, scoped memory, lessons, research workflow, corpus (labels by AI-team review, MAC-APP-019) | G04 PASS offline with R-1..R-6 (MAC-APP-020, 2026-12-03) |
| P05 Product and architecture | WP-P05-00..09: BRD, PRD and baseline, ADR records, WBS and task DAG, acceptance, trace engine, design workflow, intake, corpus (MAC-APP-022), design accepted (MAC-APP-023) | G05 PASS with S-1..S-5 (MAC-APP-024, 2026-12-08) |
| P05A Claude CLI (CR-001) | WP-P05A-00..05: terms (MAC-APP-025), install and doctor, sign-in and secret isolation, PROPOSAL-mode isolation, adapter and conformance, ADR-028 (MAC-APP-027) | G05A PASS with A-1..A-9 (MAC-APP-028, 2026-12-16) |
| P06 Autonomous core | WP-P06-00..10: plan and team decisions TD-001..011, runtime domain, leases and fencing, failure table, persistence, events, engines, scheduler, subscription/relay, real pipeline and multi-task proof (12/12), W-2/W-4 (MAC-APP-031); FULL EXIT 0, mutation 23/23, Fable passes 1–6 | G06 PASS offline with W-1, W-3, P-1..P-3 (MAC-APP-032, 2026-12-28) |

**Closed open items:** A-9 (G05A): the owner confirmed that overage billing is off and that `claude.exe` is the official copy ("Both confirmed", MAC-APP-029, 2026-12-28).

### 🔄 In progress
| Card | State |
|---|---|
| P07 security and QA | **Done: G07 PASS** (MAC-APP-035; offline, synthetic, runnable parts; C-3 open; Q-1..Q-4) (MAC-APP-033/034), plan `docs/roadmap/P07_PLAN.md`, TD-012..018 rev 2 + R1..R11. WP-01..10 done. Candidate `0c9bae5`: security suite U = 0 of N = 49 (B 25, L 8), FULL pass (product 1310), mutation 21/21, Fable passes 1–2 no open MAJOR. Packet `docs/handover/G07_DECISION_PACKET.md` |
| Merge of `phase/P06-workflow` | not authorized; branch pushed, not merged |

### 📌 Open items carried from gates
| Item | What is needed | Who | Deadline |
|---|---|---|---|
| A-3 (G05A) | check offline whether a Claude CLI setting turns off its own refusal retry and fallback; report to the owner | AI team | before P06 uses Claude |
| A-7 (G05A) | offline existence/ACL probe: could the Codex sandbox read the Claude credential file? Or the owner accepts the risk | AI team, then owner | before any run that uses both providers |
| R5-1 (G05A review) | the AI-07 driver prints UNMAPPED details and the model check for every run | AI team | before the next AI-07 batch |
| G04 decisions 2 and 4 | live research egress and live Codex for research stay unapproved | Owner | when P06+ needs them |
| P-1 (G06) | cancel through the real provider process tree and during verification tested; restart after an effect began recovered | AI team | before P08 closes |
| P-2 (G06) | lease or single-runner rule for the final FULL check; `_promote` aligned with TD-003 item 5 | AI team | before any multi-worker composition (P10) |
| P-3 (G06) | review TD-003 O2 (implement-failure digest) | AI team | when real provider error classes are mapped |
| W-3 (G06) | wire the relay; client reads its stored offset; re-run COM-009 transient input with a real producer | AI team | before the UI depends on it (P10) |
| C-3 (G07) | 25 BLOCKED parts re-run once ADR-007 option B exists (separate Windows identity) | Owner, then AI team | when the owner creates the account |
| Q-1 (G07) | the 8 L parts run at their gates (G08, G09, G11, G12) or in an owner-approved live batch | AI team | at each gate |
| Q-2 (G07) | secret-refusal stop fenced and ending `stopped` | AI team | before any multi-worker composition (P10) |
| Q-3 (G07) | R5 deviation corrected, or accepted by the owner | AI team, then owner | before real owner text is processed |
| Q-4 (G07) | PATH-04 symlink escape passes on a host with the symlink privilege | AI team | before G12 |
| Carried constraints | W-1 (G06), S-1..S-5 (G05), R-1..R-6 (G04), C-2..C-7 (G03), A-1..A-8 (G05A; A-9 closed), the MAC-APP-025 conditions | everyone | until a later owner decision |

### ⬜ Later (v1.0)
| Phase | Work packages | Gate evidence |
|---|---|---|
| P08 | reconciliation/backup/restore, emergency stop/watchdog, 1/4/8h workload, evidence reporting | G08 actual endurance and recovery; quota stop is not endurance pass |
| P09 | trusted GitHub broker, permissions, phase branch/PR/CI verification and receipts | G09 exact candidate remote SHA and actual CI, no auto merge |
| P10 | PySide6 shell and Qt bridge, theme/digits/i18n, detach/reconnect, notification, headless parity | G10 UI/COM real Windows tests |
| P11 | fixed benchmark datasets, 130 cases plus separate COM suite, profiling, compatibility and regression | G11 targets per blueprint §9 with predeclared denominators; no critical/high blockers for release |
| P12 | 3 reference projects, clean installer, upgrade/rollback, license/SBOM, user guide, final security audit | G12 actual clean host evidence and human-approved v1.0 |
| P13 (future, not v1.0) | L5 and additional providers/plugins/remote runner | G13 separately authorized future release contract |

## Phase exit checklist

| Phase | Ordered work packages | Mandatory gate evidence |
|---|---|---|
| P00 DONE | Foundation and approval, MIT, runtime and P00 transport ADR, remote receipt | G00 issue #1, immutable remote tree |
| P01 DONE (G01) | T01 inventory; T02–05 real Codex; T06–09 isolation/cancel/IPC/credentials; T10 Qt packaging; T11 resources; resolve ADRs | G01 P01_TARGET_RUNBOOK, Windows and actual provider evidence; 35 offline probes not sufficient |
| P02 DONE (G02) | package/bootstrap; PathManager; ConfigManager; DI/import tests; project and brief/intent/conflict state; headless validation | G02 PATH-01–06, CFG-01–05, INT-T01–04, PROJ-01 per RTM, approved intent |
| P03 DONE (G03) | typed facade and ports; CLI/batch; minimal trusted journal, role auth; scoped Git candidate and execution; protected oracle vertical slice | G03 one real bounded synthetic brief-to-code candidate, ARCH/COM/QA/SEC per RTM, exact evidence |
| P04 DONE (G04) | research source/provenance, injection handling, scoped knowledge/lessons/context | G04 RSH/MEM and relevant SEC/ADV tests |
| P05 DONE (G05) | PRD/SRS derivation; architecture/ADR; DAG/backlog design; approval and traceability | G05 approved design and acceptance, BA/PLAN/TRACE |
| P05A DONE (G05A) | Claude CLI as a second provider (CR-001): terms, doctor, sign-in, isolation, adapter, ADR-028 | G05A both providers conformant through one gateway; ADR accepted |
| P06 DONE (G06) | scheduler/DAG, leases/fencing, retries/checkpoints, outbox/replay, backpressure and roles | G06 multi-task proof, DAG/REC/COM/ROLE and resource bounds |
| P07 DONE (G07) | independent QA collector and protected oracle, evidence integrity, redaction, security and architecture fitness | G07 full mandatory QA/EVD/SEC/ADV/COM per RTM |
| P08 QUEUED | reconciliation/backup/restore, emergency stop/watchdog, 1/4/8h workload, evidence reporting | G08 actual endurance and recovery; quota stop is not endurance pass |
| P09 QUEUED | trusted GitHub broker, permissions, phase branch/PR/CI verification and receipts | G09 exact candidate remote SHA and actual CI, no auto merge |
| P10 QUEUED | PySide6 shell and Qt bridge, theme/digits/i18n, detach/reconnect, notification, headless parity | G10 UI/COM real Windows tests |
| P11 QUEUED | fixed benchmark datasets, 130 cases plus separate COM suite, profiling, compatibility and regression | G11 targets per blueprint §9 with predeclared denominators; no critical/high blockers for release |
| P12 QUEUED | 3 reference projects, clean installer, upgrade/rollback, license/SBOM, user guide, final security audit | G12 actual clean host evidence and human-approved v1.0 |
| P13 FUTURE | L5 and additional providers/plugins/remote runner | G13 separately authorized future release contract |

All phases: update applicable RTM evidence, risk register, CHANGELOG, PROJECT_HANDOVER, WBS, GitHub receipt **and the kanban board above**. Respect HG-01–08 and QG-01–09. Future P13 work is not required for v1.0. Do not create empty implementation modules to inflate progress.
