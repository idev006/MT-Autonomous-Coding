# WP-P05-07a evidence — design workflow, facade, views and CLI

- **Branch:** `phase/P05-design`. The base is `ffcf619`; the commit is in the handover update.
- **Data:** synthetic only (the room-booking chain from WP-02 to WP-06).
- **Live use:** none. No Codex or Claude run, no model call and no network.
- **Scope split (delegated engineering decision):** WP-P05-07 is split in two.
  - **07a (this file):** the workflow service, the facade topics, the project state, the trace and view queries, the Markdown views and the CLI.
  - **07b (next):** intake through the facade: the intent model, requirements, and the storage of interview questions and answers. The HG-02 freeze and the HG-08 reopen of the baseline also move to 07b, because a freeze needs the interview readiness, and readiness is not stored anywhere yet.
  - Until 07b, the tests set up the baseline with the trusted fixtures of WP-02, as WP-03 to WP-06 did.
- **Requirements:**
  - INT-06..08 and MAC-005 (S08 → S18 on the existing facade);
  - the P05 plan row WP-P05-07;
  - HG-02 and HG-03 (project edges, blueprint §7);
  - the P05 plan's rule: "rendering a Markdown document from the records is a view, never the source".

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Workflow service | `core/design_workflow.py` | Runs inside the caller's store transaction and adds no rule of its own to a record; every check is the record's domain function.<ul><li>**record** (owner or agent): a new record must arrive in its initial state (DRAFT, or PROPOSED for an ADR) at version 1, revision 0. An existing record changes only through its domain `revise`: a new DRAFT version, any approval dropped, and an identical body is refused as `no_change`. Refusals: `claims_authority` (a decided state or a history at birth) and `cross_project`.</li><li>**approve** (owner): BRD, PRD, design, plan and acceptance approval, and ADR accept, reject and supersede, each fed with the records the project holds now. The owner names the exact revision (`expected_revision`). Acceptance is checked against the active ACCEPTANCE manifest.</li><li>**phase:** BRD and PRD change only in DISCOVERY; ADRs, the design, the plan and the acceptance design only in DESIGN (`phase_closed`). After HG-03 nothing changes until HG-08 moves the project back.</li><li>**transition** (owner) along the §7 edges. HG-02 needs a ready baseline. HG-03 needs `design_gate` to be empty. Moving back to DISCOVERY needs the baseline reopened first (`baseline_active`). HG-05 and HG-07 are refused here as `gate_not_in_phase`.</li></ul> |
| HG-03 design gate | `design_gate` | The `trace.check` findings, plus `not_approved` for the design, plan or acceptance design when its approval no longer binds now. A trace that is not ok with no finding (for example an empty baseline) is `trace: not_traced`. The output is sorted and has no duplicates. |
| Project state | `ports/store.py`, both stores | `project_state` and `set_project_state` on the existing `project.state` column; a new project is DISCOVERY. Refusals: an unknown project and a state that is not a `ProjectState`. |
| Facade topics | `core/facade.py`, `communication/topics.py` | <ul><li>Commands (owner, `Role.APPROVER`): `design.record`, `design.approve` and `project.transition`. Each is one transaction with a receipt and one durable event per change: `design.changed` (kind, id, version, revision, state, content hash) or `project.state_changed` (from, to, gate, approval ref).</li><li>Queries (scoped reader): `design.trace`, the trace report with the project state, and `design.view`, the Markdown view of a BRD, PRD, ADR, design or backlog.</li><li>Domain refusals reach the caller as `contract.<reason>`, and nothing is written.</li><li>The registry now has 45 topics.</li></ul> |
| Markdown views | `core/design_views.py` | One pure function per record. Each view starts with the record's identity: id, project, version and revision, state, content hash and approval. The backlog lists tasks in dependency order, with the criteria and oracles that accept each task; a draft with a cycle is shown in record order. Record text is escaped, so it cannot open a table cell, heading, link or code span of its own. Nothing is parsed back. |
| CLI | `shells/cli.py` | `design record --kind --file` (one canonical record as UTF-8 JSON), `design approve`, `design trace`, `design view` and `project transition`. Each is one facade call with one JSON object out. A file that is unreadable, not UTF-8 or not JSON is a usage error (exit 2). |

**Engineering decisions (delegated, shown for review):**
- **Only the owner records through the facade for now.** The service accepts an agent author, but the `design.*` commands are `Role.APPROVER` topics. Agent proposals still come in through the engine boundaries of WP-03 to WP-05, which admit them as drafts.
- **A backlog shows the acceptance design only when exactly one names that plan.** With none or several, the view leaves acceptance out rather than guessing. The trace check reports more than one as `ambiguous_record`.
- **Removed as unreachable or duplicated:** a non-dict body check (the record parser refuses it) and a second owner check in approve (every domain approval is owner-only). The approval-in-the-initial-state check was also removed, because every record type refuses that combination when it is built. A test shows this.

## Tests and results
- **New:** `tests/unit/test_design_workflow.py`, **50 tests**. By class: service 16, facade 9 on each store (plus 1 SQLite restart test), project-state store 2 on each store, views 8, CLI 3.
  - service: BRD and PRD recorded and approved in DISCOVERY, to the same content hash as the WP-02 fixtures; their missing inputs; each record refusal, including forged state, version and revision; each kind only in its phase; revision through the domain (`no_change` on an identical body); each approve refusal; the ADR decisions; the full chain; each design-gate finding, sorted; each transition rule, including HG-08 back to DESIGN and, after a reopen, to DISCOVERY; a refused transition changes nothing;
  - facade: the chain end to end (events in order, HG-03 passes on a clean trace and closes the design phase); results and receipts; retry replay; refusals as `contract.<reason>` and payload codes; who may call each topic (reader, agent, foreign owner); every view; the backlog acceptance choice; a foreign project sees nothing; HG-08 reopens the design for change and HG-03 then blocks on a stale edge;
  - views: escaping; identity header; content of each view; the BRD's constraints and assumptions; backlog order, criteria and oracles; a cyclic draft; no view for other records;
  - CLI: record, approve (including supersede), trace, view and transition; unreadable or non-JSON files; usage errors open nothing;
  - stores: the default state per project, refusals, a read transaction cannot write, and the state survives a SQLite restart.
- **FULL** on the working tree (`docs/evidence/P05/WP07_FULL_OUTPUT.txt`, SHA-256 `664431d0…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 850 | 849 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP07_MUTATION_OUTPUT.txt`, SHA-256 `14baddd9…`). Scratch copy; test `test_design_workflow`.
  - **Run 1: 55/65 killed.** One mutant was not applied because its pattern did not match; it is in run 2. The other survivors:
    - **3 guards that repeated a domain check.** These were removed (see above).
    - **6 real test gaps:**
      - a body in a decided state at revision 0;
      - a version 2 body at revision 0, and a version 1 body at revision 1;
      - the gate output not sorted;
      - the facade dropping trace findings;
      - a backlog showing an acceptance design of another plan;
      - the CLI dropping `--by`.

    Tests were added for each.
  - **Run 2: 8/8 killed** (the 7 remaining survivors and the corrected facade mutant).
  - The mutants covered:
    - the phase rule;
    - every record and approve refusal;
    - each ADR decision branch;
    - every design-gate finding;
    - every transition rule and the state written;
    - the facade's events, results, trace fields, view choice and not-found;
    - escaping and each view section;
    - each CLI field;
    - both stores' project state.

## What this does not do
- **No intake through the facade.** There are no topics yet for the intent model, requirements or interview, and no HG-02 freeze or HG-08 baseline reopen through the facade. That is WP-07b.
- **No gate decision:** the G05 suite and corpus are WP-08, and the decision packet is WP-09.
- **Approval refs in tests are synthetic.** `TEST-HG02`, `TEST-HG03`, `TEST-HG08` and `TEST-DECIDE` record no owner decision.
- **Reviews:** AI self-review only (C-6).

## Follow-up: refusal replies list what blocks (owner request, 2026-12-03)
- **Why:** the owner asked for this after the library demo. A refused approval or gate said only `contract.plan_blocked` and "Invalid request.", so the user had to run `design trace` to learn what was wrong.
- **What changed:**
  - **`DomainError` carries findings.** It now has `findings`: every (subject, reason) pair the domain already computed. Each `*_blocked` refusal passes its full `blockers(...)` list, not only the first reason. The refusals are BRD, PRD, ADR, design, plan and acceptance approval, and the HG-03 `design_gate_blocked`.
  - **`ErrorInfo` has an optional `details` field.** It is a tuple of (subject, reason) pairs, at most 100, and is checked on construction:
    - a subject is an id, node or edge name (`DETAIL_SUBJECT`), never record text;
    - a reason is a snake_case code.
  - **The facade reply.** A blocked refusal is now class `BLOCKED`, not `FATAL`. Its message says how many findings there are, and `details` lists them. If any pair was cut or malformed, the last pair is `('details', 'incomplete')`. A refusal without findings is unchanged.
  - **The CLI** prints `error.details` as a list of `{subject, reason}`.
- **Engineering decision (delegated, for the owner's review):**
  - The protocol's error shape is `{code, retryable, safe_message}` (`docs/architecture/MT_COMMUNICATION_PROTOCOL.md`). `details` is optional and additive; the three fields are unchanged and the protocol document was not edited.
  - `BLOCKED` is used because blueprint §4.1 names it for "cannot proceed until something changes".
- **Tests:** 5 new in `test_design_workflow.py`, now 55. They cover:
  - each of the six domain refusals carries exactly its `blockers(...)`;
  - the default and tuple conversion of `findings`;
  - every `ErrorInfo.details` rule, including the 100 limit;
  - the facade reply: plain, blocked, more than 100, exactly 100, malformed;
  - the HG-03 gate and a plan approval through the facade and the CLI.
- **FULL** (`docs/evidence/P05/WP07_REFUSAL_FULL_OUTPUT.txt`, SHA-256 `2a509baa…`): every suite exited 0, and the known-gap check exited 1, as expected. Product 855/854/1, lab 102/84/18, specs 24/24.
- **Mutation** (`docs/evidence/P05/WP07_REFUSAL_MUTATION_OUTPUT.txt`, SHA-256 `04cb09ce…`): **26/26 killed** on the first run. The mutants covered:
  - the finding carry in each of the 7 refusals;
  - each `details` check and both patterns, plus the limit;
  - each branch of the facade reply: class, count, incomplete marker, filter, truncation boundary;
  - both CLI lines.
