# As-built architecture: the core and its engines (after G05A)

- **Status:** descriptive, not normative. It describes the code as it stands; it changes no approved SSOT.
- **Normative sources:** `docs/ssot/MASTER_BLUEPRINT.md` §3–§4, `docs/architecture/SYSTEM_ARCHITECTURE.md`, `docs/architecture/MT_COMMUNICATION_PROTOCOL.md`, `specs/v060/engine-boundaries.json` and the accepted ADRs. Where this file and those disagree, they win, and the gap is a finding.
- **Code state:** branch `phase/P05A-claude-cli`, code candidate `882163b` (G05A PASS, MAC-APP-028). Only documentation commits since; `src/`, `tools/` and `tests/` are unchanged.
- **Written:** 2026-12-28 by Claude Code (Opus 5.5), from the source modules, `src/mtac/bootstrap.py` and the call sites.
- **Review:** AI review only, by a Fable 5.2 reviewer (7 MAJOR, 8 MINOR, 2 NIT findings, all fixed). There was no human review.
- **Upkeep:** update this file at each gate, when a module is added, or when wiring changes. Update the kanban board in `docs/handover/EXECUTION_BACKLOG.md` with it.

## Key to the status words
| Status | Meaning |
|---|---|
| **CLI** | reachable from the product entry: `python -m mtac` → `bootstrap.open_cli_session` → `build_platform` + `build_core` → CoreFacade |
| **HARNESS** | built by a `bootstrap.py` builder (`build_execution`, `build_verification`, `build_attempt_runner`) and tested, but no product entry calls those builders. Only development harnesses in `tools/` (`p03_slice.py`, `claude_ai07.py`) and tests drive it |
| **BUILT, NOT WIRED** | built and unit-tested; nothing in `src/` or `tools/` constructs it |
| **PLANNED** | not built. The phase that builds it is named |

The single most important fact is this: **the CLI reaches only the trusted core.** The AI gateway, both providers, the Job Object runner, Git candidates, the verifier and the attempt runner exist and are tested, but today only `tools/p03_slice.py` drives them, under owner-approved supervised batches. Connecting them to the product is P06 work.

"Engine" follows the blueprint (§3, §4.1):
- **Studio Intelligence and Autonomous Engineering** are *logical workflows*, not separate runtime engines.
- **The core** is the trusted orchestrator and the only writer of state. This is what "CoreEngine" means here.
- **An engine** is a pluggable worker behind `EnginePort`. It proposes; the core admits or refuses the proposal. No engine approves its own work.
- **No `EnginePort` implementation exists yet.** Where the map below shows an engine role as built, a core service or an adapter fills that role.

## 1. Layers and modules

The dependency direction is fixed: shell → facade → core → ports ← adapters. `tests/architecture/test_imports.py` enforces the import rules.

```mermaid
flowchart TB
  subgraph SHELL["Shells (CORE-12)"]
    CLI["shells/cli.py<br/>headless CLI"]:::cli
    QT["PySide6 desktop<br/>PLANNED P10"]:::planned
  end
  TOOLS["tools/p03_slice.py · tools/claude_ai07.py<br/>development harnesses"]:::harness
  subgraph COMM["Communication (MT-CP v1.0)"]
    TOPICS["topics.py<br/>topic registry"]:::cli
    CODEC["codec.py<br/>framing, envelope (no transport yet)"]:::notwired
  end
  subgraph CORE["Trusted core: the only writer of state"]
    FACADE["facade.py<br/>CoreFacade = ApplicationPort"]:::cli
    WF["intake_workflow · design_workflow · design_views<br/>intake_views · research_workflow · lesson_service · trace"]:::cli
    GOV["governor.py<br/>approvals; only emitter of gate.passed/failed"]:::cli
    INTEG["integrity.py<br/>IntegrityGuard"]:::harness
    GW["gateway.py<br/>Universal AI Gateway"]:::harness
    VER["verifier.py<br/>TrustedVerifier"]:::harness
    ATT["attempt.py<br/>AttemptRunner"]:::harness
    NW["memory_service · research_guard · fetcher<br/>architecture · planning · acceptance<br/>engine_host"]:::notwired
  end
  subgraph PORTS["Ports (contracts)"]
    P1["application · messages · engine · provider · store<br/>vcs · verification · process · integrity · fetch<br/>research · research_workflow · scoped_memory · lessons"]
  end
  subgraph DOMAIN["Domain (pure rules, no I/O)"]
    D1["brief · intent · interview · conflict · requirement<br/>baseline · business · product · architecture · plan<br/>acceptance · trace · contract · run · project"]
    D2["research · research_workflow · fetch · untrusted<br/>memory · lessons · verification · manifest · common"]
  end
  subgraph INFRA["Infrastructure (adapters)"]
    DB["sqlite_store · txn · research_store<br/>scoped_memory · lesson_store · workflow_store"]:::cli
    EXEC["job_runner (Job Object) · git_candidates<br/>tree_hasher · isolation_preflight · sandbox_probe"]:::harness
    ORA["oracle_runner · oracle_collector"]:::harness
    TST["memory_store (in-memory StorePort)<br/>replay_transport (offline fetch)"]:::notwired
  end
  subgraph PROV["Providers"]
    CODEX["codex_cli.py<br/>coding agent, pin 0.147"]:::harness
    CLAUDE["claude_cli.py<br/>PROPOSAL mode only, pin 2.1"]:::harness
  end
  subgraph PLAT["Platform services"]
    PATHS["paths.py PathManager"]:::cli
    CFG["config.py ConfigManager"]:::cli
    WIN["winfolders.py"]:::cli
  end
  BOOT["bootstrap.py<br/>composition root"]

  CLI --> FACADE
  QT -.-> FACADE
  TOOLS --> BOOT
  TOOLS --> ATT
  FACADE --> TOPICS
  FACADE --> WF
  FACADE --> GOV
  ATT --> GW
  ATT --> VER
  GW --> PROV
  CORE --> PORTS
  CORE --> DOMAIN
  INFRA --> PORTS
  PROV --> PORTS
  BOOT --> PLAT
  BOOT --> CORE
  BOOT --> INFRA
  BOOT --> PROV

  classDef cli fill:#d9f2d9,stroke:#2a7
  classDef harness fill:#e6f0ff,stroke:#36c
  classDef notwired fill:#fff4d6,stroke:#c90
  classDef planned fill:#eeeeee,stroke:#999,stroke-dasharray:5 5,color:#555
```
Green: CLI. Blue: HARNESS. Amber: BUILT, NOT WIRED (`memory_store` and `replay_transport` are test doubles). Grey dashed: PLANNED. Ports and domain are shared code with no colour.

**What the builders in `bootstrap.py` do:**
1. **`build_platform`** reads the roots from the Windows known folders, then builds ConfigManager, then the effective PathManager. Used by the CLI.
2. **`build_core`** builds the SQLite store and the topic registry. It then builds CoreFacade with the scoped memory store (the `SQLiteMemoryStore` adapter, not `MemoryService`), the research workflow (without a fetcher) and the lesson service, and adds the Governor and the IntegrityGuard. Used by the CLI.
3. **`build_execution`** builds the Job Object runner, Git candidates and the AI gateway. It is called only by `tools/p03_slice.py`.
   - **Codex** is registered only inside its version pin (`0.147`). The installed CLI carries the sandbox isolation preflight, which runs before every spawn. The offline `codex_override` double has no preflight.
   - **Claude** is registered only when the roots name an MTAC Claude home, the native `claude.exe` exists, and its version is inside the `2.1` pin.
4. **`build_verification`** builds the TrustedVerifier over the protected oracle runner. Git is mandatory. Called only by `tools/p03_slice.py`.
5. **`build_attempt_runner`** builds one brief-to-verified-candidate attempt. Called only by `tools/p03_slice.py`.

## 2. The core and its engines

```mermaid
flowchart LR
  subgraph CE["Core ('CoreEngine'): trusted, only writer of state"]
    F["CoreFacade<br/>commands · queries · events"]
    G["Governor<br/>approvals, gate decisions"]
    I["IntegrityGuard<br/>protected manifests"]
    S[("SQLite trusted store<br/>journal · receipts · records")]
    GWY["AI Gateway<br/>frozen ProviderRef, no fallback"]
    H["EngineHost<br/>(not wired)"]:::notwired
    F --- S
    G --- S
    I --- S
  end

  subgraph SI["Studio Intelligence workflow (logical)"]
    E1["Intelligence<br/>brief → intent, questions<br/>(records only, no AI)"]:::partial
    E2["Research<br/>question → sources, findings"]:::cli
    E8["Knowledge<br/>scoped memory, lessons"]:::cli
    E3["Architecture<br/>needs → ADR/design proposals"]:::notwired
    E4["Planning<br/>design → DAG task proposals"]:::notwired
    E4b["Acceptance design (§6 S18,<br/>not a §4.1 engine)<br/>plan → criteria + oracle refs"]:::notwired
  end

  subgraph AE["Autonomous Engineering workflow (logical)"]
    E5["Engineering<br/>task contract → candidate"]:::harness
    E6["Verification<br/>candidate + suite → observed results"]:::harness
    E7["Security<br/>policy decisions, findings"]:::partial
    E9["Publishing<br/>candidate → remote receipt"]:::planned
    E10["Evaluation<br/>runs → metrics"]:::planned
  end

  SCHED["Scheduler / DAG / leases<br/>PLANNED P06"]:::planned
  HARN["tools/p03_slice.py<br/>(today's driver)"]:::harness

  F --> SI
  F -->|"run.start, approval.submit only"| AE
  HARN --> E5
  HARN --> E6
  SCHED -.-> AE
  E5 --> GWY
  E1 -.-> GWY
  E3 -.-> GWY
  E4 -.-> GWY
  GWY --> CX["Codex CLI"]
  GWY -.->|"registered, no caller yet"| CL["Claude CLI<br/>(PROPOSAL)"]

  classDef cli fill:#d9f2d9,stroke:#2a7
  classDef harness fill:#e6f0ff,stroke:#36c
  classDef partial fill:#f3e6ff,stroke:#84c
  classDef notwired fill:#fff4d6,stroke:#c90
  classDef planned fill:#eeeeee,stroke:#999,stroke-dasharray:5 5,color:#555
```
Green: role filled by a core service the CLI reaches. Blue: HARNESS. Purple: partial (see the table). Amber: BUILT, NOT WIRED. Grey dashed: PLANNED. Dashed arrows are connections that do not exist yet.

### Context map (blueprint §3 contexts CORE-01..12)
| Context | Code today | Status | Built in | Next |
|---|---|---|---|---|
| CORE-12 Studio Interface | `shells/cli.py`, with the top-level commands `version`, `run`, `receipt`, `events`, `approve`, `research`, `lesson`, `design` (incl. `design trace`), `project`, `intake`, `baseline`, over `ports/application.py` | CLI; desktop PLANNED | P02–P05 | P10 desktop shell |
| CORE-01 Studio Intelligence | `core/intake_workflow.py`, `intake_views.py`; domain `brief`, `intent`, `interview`, `conflict`, `requirement`, `baseline` | **partial:** intake records are on the CLI (`intake.*`, `baseline.*`). No AI intelligence engine: records are entered through the facade (synthetic, S-2) | P02, P05 | AI drafting is a later owner decision |
| CORE-02 Research & Knowledge | CLI: `core/research_workflow.py`, `lesson_service.py`, and the stores `research_store`, `scoped_memory`, `lesson_store`, `workflow_store` | CLI offline | P04 | live egress needs an owner decision (G04 decision 2) |
| | BUILT, NOT WIRED: `core/memory_service.py` (`MemoryService`), `core/research_guard.py` and `core/fetcher.py` (`TrustedFetcher`, tested only over `ReplayTransport`) | | P04 | P06+ |
| | `research.fetch`: the core offers it only when a fetcher is configured, and `build_core` configures none. The CLI still has a `research fetch` subcommand; the core rejects the topic | | | |
| CORE-03 Project Governance | `core/governor.py`: approvals (`approval.submit`) are CLI; `decide_gate` (the gate event) is called only by `tools/p03_slice.py`. `core/design_workflow.py` (BRD, PRD, ADR, design, plan and acceptance records) is CLI. The `core/architecture.py` admission is BUILT, NOT WIRED | mixed | P03, P05 | P06 connects the engine boundary |
| CORE-04 Provider Gateway | `core/gateway.py`; `providers/codex_cli.py`, `providers/claude_cli.py` | HARNESS. **Codex:** the coding agent used by the attempt. **Claude:** registered by `build_execution`, but no core caller can use it yet: the attempt needs `CODING_AGENT` and `SANDBOX`, which Claude declares unsupported. Only `tools/claude_ai07.py` runs it, with its own gateway | P03, P05A | P06 decides which steps may use PROPOSAL mode |
| CORE-05 Run Orchestration | `run.start` and the frozen `RunContract` (`domain/contract.py`, `run.py`) are CLI. The `core/planning.py` admission is BUILT, NOT WIRED | partial; no scheduler | P03, P05 | **P06**: scheduler, DAG, leases, retry, outbox |
| CORE-06 Secure Execution | `infrastructure/job_runner.py` (Job Object), `git_candidates.py`, `isolation_preflight.py`, `sandbox_probe.py`; `core/attempt.py` | HARNESS | P01, P03, P04 | P06 runs attempts from the DAG |
| CORE-07 Durable State | `infrastructure/sqlite_store.py`, `txn.py`, the stores; `ports/store.py` | CLI | P03, P04 | P06 checkpoints and replay; P08 backup and restore |
| CORE-08 Independent Verification | `core/verifier.py`, `infrastructure/oracle_runner.py`, `oracle_collector.py`. The `core/acceptance.py` admission is BUILT, NOT WIRED | HARNESS. The candidate is not isolated at verification (C-3) | P03, P05 | **P07**: separate verification identity, independent QA collector, full ADV suite |
| CORE-09 Evidence & Audit | the journal and receipts in the trusted store, and `core/trace.py` (TRACE-01, via `design trace`), are CLI. `core/integrity.py` (manifest checks) is HARNESS, called by the verifier | partial | P03, P05 | P07 evidence integrity and redaction |
| CORE-10 SCM & Publishing | none | PLANNED | | **P09**: publishing broker, PR and CI receipts |
| CORE-11 Resource & Evaluation | none | PLANNED | | P08 watchdog; **P11** benchmarks |
| Engine lifecycle | `core/engine_host.py` (EngineHost, MT-CP §7) | BUILT, NOT WIRED (unit tests only) | | P06 hosts engines |
| Security (§4.1 engine) | deterministic parts exist: the provider launch policies (allowlisted argv and env), the isolation preflight, the IntegrityGuard, the research untrusted-content rules (`domain/untrusted.py`) and the role checks in the topic registry. There is no security engine or LLM advisor | partial | P01–P05A | P07 security and architecture fitness |

## 3. One attempt, brief to verified candidate (development harness)

This is the only end-to-end path today. It is **not on the CLI**: `tools/p03_slice.py` drives it over `bootstrap.build_attempt_runner` (G03). The harness writes the setup records (manifests, requirement, intent, BRD, PRD, baseline, contract) straight into the store with `core.store.register_*`, not through the facade.

```mermaid
sequenceDiagram
  autonumber
  actor Owner
  participant T as tools/p03_slice.py
  participant F as CoreFacade
  participant A as AttemptRunner
  participant C as GitCandidates
  participant G as AI Gateway
  participant P as Codex adapter + CLI (sandbox)
  participant V as TrustedVerifier
  participant I as IntegrityGuard
  participant O as Oracle runner + collector
  participant Gov as Governor

  T->>T: register setup records in the store
  T->>F: run.start (frozen RunContract)
  F-->>T: ACCEPTED (run_id)
  T->>A: run(project, run_id, attempt, task, oracle)
  A->>C: prepare (checkout of the base commit, no Git metadata)
  A->>G: run(contract, task)
  G->>P: provider.start
  P->>P: isolation preflight, launch under Job Object (allowlisted argv/env)
  P-->>G: typed events, result
  G-->>A: outcome (no fallback to another provider)
  alt provider COMPLETED
    A->>C: capture immutable candidate (tree hash)
    A->>F: publish candidate.created
    A->>V: verify(candidate)
    V->>I: check protected manifests (before)
    V->>F: publish test.started
    V->>O: run the protected suite (staged in the trusted area; candidate not isolated, C-3)
    O-->>V: observed exit, counts, hashes
    V->>I: check protected manifests (after)
    V->>F: publish test.completed
    V-->>A: VerificationOutcome
  end
  A-->>T: AttemptOutcome
  Note over Owner,Gov: The gate is a separate, later step
  Owner->>F: approval.submit (exact candidate, policy, expiry)
  T->>Gov: decide_gate
  Gov->>F: publish gate.passed / gate.failed
```

**Who decides what:**
- The AI never reports its own result. The verdict comes from the oracle's observed counts.
- Neither the verifier nor the attempt emits a gate event. Only the Governor does, through `decide_gate`, which reads the owner's approvals and the latest `test.completed` from the store.
- In live batches the harness stops after verification. The gate runs later, under a separate `approve` subcommand.

## 4. Trust boundaries

```mermaid
flowchart LR
  subgraph T["Trusted (MTAC process, operator identity)"]
    CORE2["core · store · governor"]
    VCHK["verifier checks: manifest re-hash before/after,<br/>candidate ref re-verify, nonce control test,<br/>report read after the tree is terminated"]
  end
  subgraph U1["Untrusted: Codex sandbox (ADR-007 option A)"]
    CX2["codex exec, workspace-write<br/>reads unconfined (SEC-01)<br/>sandboxed commands: egress denied, loopback reachable"]
  end
  subgraph U2["Untrusted: Claude CLI, PROPOSAL mode (ADR-028)"]
    CL2["claude.exe, no tools<br/>configuration-level control, not an OS boundary"]
  end
  subgraph U3["Untrusted: verification child (operator identity, Job Object)"]
    COL["oracle collector + candidate code in one process<br/>no isolation (C-3)"]
  end
  NET(("Provider APIs"))

  CORE2 -->|"Job Object, allowlisted argv/env,<br/>isolation preflight"| CX2
  CORE2 -->|"Job Object, empty start folder,<br/>run-time breach checks"| CL2
  CORE2 -->|"immutable candidate, staged suite"| COL
  COL -->|"report file"| VCHK
  VCHK --> CORE2
  CX2 -->|"CLI's own connection,<br/>not controlled by MTAC"| NET
  CL2 -->|"network not controlled (A-1)"| NET
```

**Carried limits:**
- **A-1 (G05A):** Claude PROPOSAL mode is a configuration-level control only, with no tools and no network control.
- **A-7 (G05A):** whether the Codex sandbox could read the Claude credential file is not tested.
- **C-3 (G03):** candidate code is not isolated at verification time. The collector runs it in the same process, under the operator's account, so it could forge the report. This holds until ADR-007 option B, SEC-11 and the QA-03 tamper tests (G07). The verifier's trusted checks limit the risk, but do not remove it. C-2 and C-4..C-7 also still apply (see MAC-APP-017).

## 5. Gaps this map shows (inputs for the P06 plan)
1. **The product does not run attempts.** The CLI reaches only the core. The gateway, providers, verifier and attempt are driven only by `tools/p03_slice.py`. P06 must connect them behind the facade.
2. **No scheduler.** Nothing yet orders tasks, leases them, retries them or runs more than one attempt.
3. **No `EnginePort` implementation.** The Architecture, Planning and Acceptance admission boundaries are built but not wired. `EngineHost` is not wired either. P05 records were synthetic (S-2).
4. **Claude has no caller in the core.** Only the AI-07 harness runs it. P06 must decide which steps may use a PROPOSAL-mode provider. A-3 and A-7 must be closed first.
5. **Built but not wired:** `MemoryService`, `research_guard`, `TrustedFetcher` and the MT-CP codec framing (no transport until P10).
6. **Not built:** publishing (P09), evaluation and telemetry (P08, P11), and the desktop shell (P10).
7. **This map is AI-written and AI-reviewed.** Re-check the statuses at each gate.
