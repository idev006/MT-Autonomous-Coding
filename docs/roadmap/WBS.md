# DOC-018 — Roadmap and work breakdown
Phase | Work packages | Depends on | Exit
---|---|---|---
P00 | approval, preserve docs, foundation, validate, publish | owner | G00
P01 | provider auth/events, quota, isolation, IPC, cancellation, packaging | G00 | G01
P02 | roots/config/DI, brief/intent, validation | G01 | G02
P03 | facade/contracts, CLI, journal, isolated task/test | G02 | G03
P04 | research/provenance, scoped memory | G03 | G04
P05 | PRD/ADR/architecture/backlog | G04 | G05
P05A | Claude CLI provider: terms, doctor, auth, isolation, adapter, conformance (CR-001, MAC-APP-021) | G05 | G05A
P06 | DAG/state/leases, retry, outbox/replay | G05; G05A before live Claude use | G06
P07 | protected test oracle, evidence, security | G06 | G07
P08 | backup/reconcile/watchdog/endurance | G07 | G08
P09 | publisher, repo sync, PR/CI | G08 | G09
P10 | PySide6 shell, IPC, theme/digits | G09 | G10
P11 | benchmarks, profiling, compatibility | G10 | G11
P12 | reference projects, installer, audit | G11 | G12
P13 | L5 and further providers | G12 | G13

Each package decomposed into READY task with ID, requirement, dependencies, budget, allowed actions, oracle and evidence before execution. No estimated completion percentage until weighted backlog approved; no phase accepted from task count alone. P00 accepted; P01 offline probes 35/35 reproduced on Linux, target/live checks remain blocked or not run; P02–P12 queued, P13 future. See docs/handover/EXECUTION_BACKLOG.md for operational task decomposition.
