# WP-P05-07b evidence — intake through the facade

- **Branch:** `phase/P05-design`. The base is `098dac2`; the commit is in the handover update.
- **Data:** synthetic only (the room-booking chain from WP-02 to WP-06).
- **Live use:** none. No Codex or Claude run, no model call and no network.
- **Requirements:**
  - INT-02, INT-03, INT-05, INT-06 and INT-07 (intent model, interview, requirements, BRD and PRD inputs);
  - the P05 plan row WP-P05-07b;
  - HG-02 (the baseline freeze) and HG-08 (the reopen), blueprint §6 and §7.
- **Why 07b exists:** in 07a, interview answers were stored nowhere, so readiness for the HG-02 freeze could not be computed from records. Tests built the baseline with trusted fixtures.

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Intake service | `core/intake_workflow.py` | Runs inside the caller's store transaction. Each record check is the record's own domain function.<ul><li>**Open intake:** the intent model, requirements, questions and answers change only while the project is in DISCOVERY (`phase_closed`) and has no active baseline (`baseline_active`). A frozen baseline closes intake until the owner reopens it.</li><li>**Intent model:** a full snapshot (brief sources and items), rebuilt by the domain parser. It is content-addressed and write-once; the same model twice is `no_change`.</li><li>**Requirement:** names the intent snapshot and the intent items it traces to. Each item must be in that snapshot, with no repeats. A new requirement takes its origin state from the weakest item (`from_intent`). An existing one changes only through the domain `revise` (a new CAPTURED version; confirmation and approval revoked; an identical body is `no_change`).</li><li>**Decision:** the owner moves the exact revision of a requirement along its declared edges (`transition`): confirm, approve, defer, reject, supersede, research or decision needed, conflicted (with a conflict id), and back to CAPTURED from DEFERRED.</li><li>**Interview:** a question is write-once (`duplicate_question`). An answer is the owner's, once per question (`already_answered`), and takes the question's topic and context hash.</li><li>**Readiness:** the domain `baseline_readiness` over the stored requirements, questions and answers, plus the conflicts the domain detector finds among the intent model's facets.</li><li>**Freeze (HG-02):** names a PRD. The PRD, its BRD and that BRD's intent model must be stored. If readiness fails, the refusal lists every reason as findings. Otherwise the domain `freeze` runs and the entry is appended.</li><li>**Reopen (HG-08):** the domain `reopen`, only in DISCOVERY or DESIGN (where a baseline governs work).</li></ul> |
| Interview storage | `ports/store.py`, both stores; SQLite schema v15 | `questions`, `put_question`, `answers` and `put_answer`.<ul><li>Rows are write-once, with append-only triggers in SQLite.</li><li>An answer must name a stored question of the same project with the same topic and context hash (a SQLite foreign key), at most one per question.</li><li>Bodies are canonical records with a content hash, checked on read.</li></ul> |
| Canonical forms | `domain/interview.py` | `question_canonical` / `question_from_canonical`, `answer_canonical` / `answer_from_canonical`. Malformed input is `malformed_question` or `malformed_answer`; each field is still checked by the record itself. |
| Facade topics | `core/facade.py`, `communication/topics.py` | <ul><li>Commands (owner, `Role.APPROVER`): `intake.intent`, `intake.requirement`, `intake.decide`, `intake.question`, `intake.answer`, `baseline.freeze` and `baseline.reopen`. Each is one transaction with a receipt and one durable event: `intake.changed` (kind, id, version, state, content hash) or `baseline.changed` (FREEZE or REOPEN, seq, content hash, ref).</li><li>Queries (scoped reader): `intake.status` and `intake.view`.<ul><li>`intake.status` returns readiness with findings, the interview plan (asked next, research, blocked requirements), the requirements, the active baseline and the project state. With `prd_id`, conflicts in the intent model behind that PRD are checked too.</li><li>`intake.view` returns the Markdown view of the intent model, the requirements, the interview or the baseline history.</li></ul></li><li>A blocked freeze is class `BLOCKED` with every finding in `error.details`, as in the 07a follow-up.</li><li>The registry now has 56 topics.</li></ul> |
| Markdown views | `core/intake_views.py` | Pure functions of stored records, escaped as in the design views.<ul><li>The intent view shows sources by id, title and hash, never their text, plus any detected conflicts.</li><li>The interview view shows each question with its answer, what is asked next, research questions and the readiness reasons.</li><li>The baseline view lists each freeze with what it binds and each reopen with its reason.</li></ul> |
| CLI | `shells/cli.py` | `mtac intake intent/requirement/decide/question/answer/status/view` and `mtac baseline freeze/reopen`. Each is one facade call with one JSON object out. `intent` and `question` read one canonical record from a UTF-8 JSON file. |

**Engineering decisions (delegated, shown for review):**
- **Only the owner records intake through the facade.** Agent proposals of intent items or questions would come in through an engine boundary, as in WP-03 to WP-05. None exists for intake yet.
- **Conflicts are derived, not stored.**
  - Readiness uses the domain detector on the intent model's facets (brief assertions only). The trusted policy limits are not wired in at this layer.
  - A conflict is resolved by recording a corrected intent model, a new snapshot without the clash, and pointing the BRD at it.
  - Storing owner resolutions (`conflict.resolve`) is not part of 07b.
- **Intake is closed while a baseline is active**, not only outside DISCOVERY. Without this, a requirement could change between the freeze and the HG-02 transition. The run preflight would still catch that later, but this way the owner sees it at once.

## Tests and results
- **New:** `tests/unit/test_intake_workflow.py`, **46 tests**. By class:

  | Class | Tests |
  |---|---|
  | Service | 14 |
  | Interview store (memory and SQLite) | 3 each, plus 2 SQLite-only |
  | Facade (memory and SQLite) | 8 each |
  | Views | 4 |
  | Canonical forms | 2 |
  | CLI | 2 |

  What they cover:
  - **Service:**
    - the full intake chain freezes a baseline with the same content hash as the trusted WP-02 fixture, then HG-02 passes;
    - intake is closed outside DISCOVERY and while a baseline is active, and opens again after a reopen;
    - only the owner records;
    - each refusal of the intent model, requirement, decision, question and answer;
    - the origin state from the weakest intent item, and revision through the domain;
    - readiness from stored records, including conflicts;
    - a blocked freeze lists every reason;
    - the freeze needs the PRD chain and an approved BRD and PRD;
    - the reopen rules, and a second freeze after a reopen.
  - **Stores:**
    - round trip and order;
    - write-once rows, and an answer bound to its question's topic and context hash;
    - a read transaction cannot write;
    - SQLite rows survive a restart, the triggers refuse UPDATE and DELETE, and an altered body is detected on read.
  - **Facade:**
    - intake to HG-02 end to end, with events, results and content hashes;
    - reopen and the move back to DISCOVERY;
    - a blocked freeze with `details`;
    - refusals write nothing;
    - who may call each topic;
    - retry replay;
    - every view, the not-found cases and the conflict view.
  - **Views:** escaping, conflicts, plan and readiness, baseline rows and the requirements table.
  - **CLI:** each subcommand, unreadable files and usage errors.
- **FULL** on the working tree (`docs/evidence/P05/WP07B_FULL_OUTPUT.txt`, SHA-256 `b1c21acd…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 901 | 900 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P05/WP07B_MUTATION_OUTPUT.txt`, SHA-256 `b8c7f0c2…`). Scratch copy; test `test_intake_workflow`; warnings are errors.
  - **Run 1: 75/79 killed.** One mutant was not applied because its pattern was not unique (another table has the same key text); it is in run 2. The other survivors:
    - **1 guard that repeated a domain check:** the empty `intent_ids` check. `from_intent` and the `Requirement` record already refuse an empty trace. It was removed.
    - **2 real test gaps:**
      - a second question with the same id but another topic (the SQLite primary key);
      - the CLI dropping `--reason` on a reopen.

    Tests were added for each.
  - **Run 2: 4/4 killed.** This covered the two gaps, the duplicate-id guard and the corrected answer-key mutant. That mutant first survived because no test stored a second, different answer to the same question; a store test now does.
  - The mutants covered:
    - the owner check, the phase and active-baseline rules;
    - every intake refusal and every write;
    - the decision table, and the answer's topic binding;
    - the PRD chain, conflicts, readiness, the finding split and order;
    - the freeze findings and append, and the reopen states and append;
    - each facade result and event field, and the status and view fields;
    - each view section and its escaping;
    - both stores' write-once and binding checks, the SQLite hash checks, keys, foreign key and triggers;
    - each CLI line, the canonical-form checks and the requirement state enum.

## What this does not do
- **No gate decision:** the G05 suite and corpus are WP-08, and the decision packet is WP-09.
- **No stored conflict resolution** and no policy limits in readiness (see the decisions above).
- **No agent intake path:** there is no engine boundary for proposed intent items or questions.
- **Approval refs in tests are synthetic.** `TEST-HG02`, `TEST-HG08` and `TEST-DECIDE` record no owner decision.
- **Reviews:** AI self-review only (C-6).
