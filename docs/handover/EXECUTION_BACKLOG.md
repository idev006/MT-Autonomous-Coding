# Execution backlog and phase exit checklist

Derived work packages for Coding Agent; not a new requirements baseline. Before any task make a READY record with exact requirement IDs (from RTM), dependency, scope, budget, oracle, security policy and evidence. No arbitrary completion percentages. P00 accepted by publication receipt; P01 in progress and all P02+ tasks blocked by upstream gates.

| Phase | Ordered work packages | Mandatory gate evidence |
|---|---|---|
| P00 DONE | Foundation and approval, MIT, runtime and P00 transport ADR, remote receipt | G00 issue #1, immutable remote tree |
| P01 IN PROGRESS | T01 inventory; T02–05 real Codex; T06–09 isolation/cancel/IPC/credentials; T10 Qt packaging; T11 resources; resolve ADRs | G01 P01_TARGET_RUNBOOK, Windows and actual provider evidence; 35 offline probes not sufficient |
| P02 QUEUED | package/bootstrap; PathManager; ConfigManager; DI/import tests; project and brief/intent/conflict state; headless validation | G02 PATH-01–06, CFG-01–05, INT-T01–04, PROJ-01 per RTM, approved intent |
| P03 QUEUED | typed facade and ports; CLI/batch; minimal trusted journal, role auth; scoped Git candidate and execution; protected oracle vertical slice | G03 one real bounded synthetic brief-to-code candidate, ARCH/COM/QA/SEC per RTM, exact evidence |
| P04 QUEUED | research source/provenance, injection handling, scoped knowledge/lessons/context | G04 RSH/MEM and relevant SEC/ADV tests |
| P05 QUEUED | PRD/SRS derivation; architecture/ADR; DAG/backlog design; approval and traceability | G05 approved design and acceptance, BA/PLAN/TRACE |
| P06 QUEUED | scheduler/DAG, leases/fencing, retries/checkpoints, outbox/replay, backpressure and roles | G06 multi-task proof, DAG/REC/COM/ROLE and resource bounds |
| P07 QUEUED | independent QA collector and protected oracle, evidence integrity, redaction, security and architecture fitness | G07 full mandatory QA/EVD/SEC/ADV/COM per RTM |
| P08 QUEUED | reconciliation/backup/restore, emergency stop/watchdog, 1/4/8h workload, evidence reporting | G08 actual endurance and recovery; quota stop is not endurance pass |
| P09 QUEUED | trusted GitHub broker, permissions, phase branch/PR/CI verification and receipts | G09 exact candidate remote SHA and actual CI, no auto merge |
| P10 QUEUED | PySide6 shell and Qt bridge, theme/digits/i18n, detach/reconnect, notification, headless parity | G10 UI/COM real Windows tests |
| P11 QUEUED | fixed benchmark datasets, 130 cases plus separate COM suite, profiling, compatibility and regression | G11 targets per blueprint §9 with predeclared denominators; no critical/high blockers for release |
| P12 QUEUED | 3 reference projects, clean installer, upgrade/rollback, license/SBOM, user guide, final security audit | G12 actual clean host evidence and human-approved v1.0 |
| P13 FUTURE | L5 and additional providers/plugins/remote runner | G13 separately authorized future release contract |

All phases: update applicable RTM evidence, risk register, CHANGELOG, PROJECT_HANDOVER, WBS and GitHub receipt. Respect HG-01–08 and QG-01–09. Future P13 work is not required for v1.0. Do not create empty implementation modules to inflate progress.
