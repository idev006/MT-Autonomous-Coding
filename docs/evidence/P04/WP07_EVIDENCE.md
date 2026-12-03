# WP-P04-07 evidence — research workflow, facade and CLI

- **Branch:** `phase/P04-research`.
- **Data:** synthetic only.
- **Requirements:** INT-05 (§5 research workflow) and MAC-003. The facade and CLI also cover the WP-06 lesson actions.
- **Live use:** none. The fetcher replays recorded synthetic pages. No provider call is made. Live egress needs owner decision 2; live Codex needs decision 4.

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Workflow rules | `domain/research_workflow.py` | <ul><li>**Steps:** a question's history is write-once and ordered: OPENED, then SOURCE, DENIED (an acquisition refused and recorded), FINDING and KNOWLEDGE. Only the owner or the trusted core takes a step, never an agent.</li><li>**Budget (§5):**<ul><li>every acquisition attempt counts as one iteration, whether acquired or denied;</li><li>acquired sources count against `max_sources`;</li><li>time runs from the question's creation.</li></ul>A step past any bound is refused, and the question closes as a BLOCKER that names the bound. Review, verification, approval and closing are not bounded.<br>**Cost:** no paid provider exists, and the workflow makes no provider call.</li><li>**Outcomes**, exactly one per question:<ul><li>KNOWLEDGE: a record proposed from this question, APPROVED by the owner and trusted now (ADV-08);</li><li>ADR_INPUT: findings of this question, with a summary;</li><li>BLOCKER.</li></ul>No step is taken after the outcome. A summary that carries injected text is refused.</li><li>**Verification by support:** every finding of the record must have class A or B support, and none may cite flagged content. Otherwise a `verification:` reference is needed. A support claim in a request is refused by the schema.</li></ul> |
| Workflow service | `core/research_workflow.py` | <ul><li>Gap → question → sources → assessment → comparison → finding → review → verified → owner-approved knowledge, ADR input or blocker.</li><li>**Sources:**<ul><li>through the trusted fetcher (replay), or a document the owner imports;</li><li>an imported document is class E unless the owner declares a class with a reference;</li><li>source rules, fetch policy and protected values are trusted settings, never request fields.</li></ul></li><li>**Questions** are screened before storage: no protected value, credential, local path or e-mail.</li><li>**Assessment** per source: class, origin, host, license, version, flags. **Comparison** per finding: kind, support, cited sources, flags. Both are computed, never claimed.</li><li>**Scope:** citations, `based_on` and knowledge findings must belong to the same question and project.</li></ul> |
| Store, schema v8 | `infrastructure/workflow_store.py` behind `ports/research_workflow.py`; `sqlite_store.py` migration 8 | <ul><li>Tables `research_step`, `research_knowledge_link` and `research_outcome`, all write-once.</li><li>**Triggers:**<ul><li>steps numbered without gaps;</li><li>no step after the outcome;</li><li>a link needs the record's first version;</li><li>a KNOWLEDGE outcome needs a record linked to the same question whose current state is APPROVED.</li></ul></li><li>**CHECKs:** OPENED first; owner or core actors only; a record only for KNOWLEDGE; ADR input names findings.</li></ul> |
| One transaction per command | `infrastructure/txn.py`; research, lesson and memory stores, fetcher and lesson service take `tx=` | <ul><li>A step, its records, the receipt and events commit together, or nothing does.</li><li>**Recorded refusal** (`RecordedRefusal`, new): a URL denial, a budget blocker or a quarantine at promotion is committed with a new revision. The answer is REJECTED (`refused.<reason>`) with no receipt. A retry is refused again by the recorded state.</li></ul> |
| Facade topics | `communication/topics.py`, `core/facade.py` | <ul><li>**Commands, OPERATOR** (the core acts as SYSTEM, with the operator's principal recorded): `research.open_question`, `fetch` (offered only with a fetcher), `add_finding`, `propose_knowledge`, `review_knowledge`, `verify_knowledge`, `revalidate_knowledge`, `close_question`; `lesson.propose`, `lesson.quarantine`.</li><li>**Commands, APPROVER** (OWNER): `research.import_document`, `approve_knowledge`, `deprecate_knowledge`; `lesson.promote`, `lesson.reject`.</li><li>**Queries, SCOPED_READER:** `research.get_question`, `research.search`, `lesson.get`.</li><li>**Durable event** `research.completed` (MT-CP §3 catalog), on each close and each budget blocker.</li><li>No topic names AGENT. The schema subset gained `items` and `maxItems`.</li></ul> |
| CLI | `shells/cli.py`; wired in `bootstrap.py` | <ul><li>`mtac research open\|import\|fetch\|finding\|propose-knowledge\|review\|verify\|approve\|deprecate\|revalidate\|close\|show\|search` and `mtac lesson propose\|promote\|quarantine\|reject\|show`, one ApplicationPort call each.</li><li>`research import --file` reads a UTF-8 file, at most 4 MiB. An unreadable file exits 2.</li><li>The product composition root has no fetcher (no fixture configured; live needs decision 2), so `research.fetch` is not offered there.</li></ul> |

## Tests and results
- **New:** `tests/unit/test_research_workflow.py`, 27 tests: rules 6, workflow 9, budget and denials 4, lessons 3, schema 3, CLI 2.
- **Key results:**
  - **Whole workflow to approved knowledge:**
    - two replayed sources, classed A and B by rule;
    - two FACT findings with A and B support;
    - knowledge proposed, reviewed, verified by support, approved by the owner, then closed as KNOWLEDGE;
    - `get_question` shows usage (2 iterations, 2 sources), the assessment, the comparison, knowledge revision 3 and the outcome; one `research.completed` event.

    Refused along the way: closing before approval (`knowledge_not_approved`), approval by an operator (`auth.denied`), closing without the observed version (`knowledge_not_trusted`), and any step after the close (`question_closed`).
  - **ADR input and blocker:** each closes with its event. Refused: another question's findings, an injected summary, ADR input without findings, a second close.
  - **Verification:** a class D finding, and a class B finding that cites injected content, both need a `verification:` reference. A `support:A` claim is refused by the schema, and an expiry in the past is refused.
  - **Stale knowledge (ADV-08):** a changed version is not trusted for closing. Revalidation makes version 2 in DISCOVERED with the approval removed. Deprecation is by the owner only.
  - **Budget:**
    - iterations: a success, a denial, then a third attempt is refused (`refused.budget_exhausted`) and never requested from the transport. The question is CLOSED as a BLOCKER that names the bound, with its event; revision +1, no receipt;
    - sources and time: refused the same way. The source bound applies to an owner import too;
    - review, verification and approval two days later still work.
  - **URL denial (SEC-13):** refused (`refused.host_not_allowed`) and committed. A retry is refused again: the denial is stored once (by hash), each attempt is a DENIED step and an iteration, and nothing is requested.
  - **Questions and isolation (ADV-09):**
    - an e-mail, a protected codename or a local path in a question is refused, and nothing is stored;
    - another project's caller is denied;
    - the same question id in another project is a different question: its findings are not usable here, and its close does not close this one;
    - another project's search returns nothing.
  - **Roles:** AGENT and READER are denied every command tried. The operator cannot approve, import, deprecate, promote or reject. A reader can query.
  - **Atomicity:** a refused finding writes nothing and keeps the revision. A failure injected in the step write rolls back the finding. An idempotent repeat returns the same receipt and adds no step.
  - **Lessons through the facade:**
    - a clean proposal is PROPOSED; an injected one is QUARANTINED and refused promotion;
    - promotion by the owner with a class A finding from the workflow writes the LESSONS record, with provenance actor OWNER;
    - reject by the owner, and quarantine by the operator;
    - a quarantine at promotion is kept (`refused.malicious_content`, revision +1, no receipt);
    - an agent's proposal through `LessonService` under its run binding has origin `run:<id>`.
  - **Schema v8:** raw SQL is refused for each trigger and CHECK above and for the write-once rules. A matching BLOCKER passes as a control. A KNOWLEDGE outcome is refused for a record that is now deprecated, or that is linked to another question.
  - **CLI:**
    - the whole workflow runs through the CLI, and `research show` equals the direct query (parity);
    - a Thai-named UTF-8 file imports byte-exact;
    - usage errors exit 2 and print nothing: a bad `subject=version`, a bad or negative span, an unknown outcome or evidence kind;
    - a non-UTF-8, missing or oversized file exits 2 with `cli.unreadable_document`.
- **A bug found by the tests and fixed before commit:** `LessonService.reject` did not pass the transaction. Inside the facade it failed as `internal.error`, rolled back.

### FULL run (`run_full_p03.py`)
| Run | Output | Tree | Product run/pass/skip | Status |
|---|---|---|---|---|
| 1 | `WP07_FULL_OUTPUT.txt` (`b5c8398c…`) | the committed tree | **544/543/1** | **exit 0, the evidence run** |

Lab and specs: lab 102/84/18, specs 24/24. The known-gap check exited 1, as expected.

An earlier full product run during development used the host's Python 3.12, not the project's `.venv` 3.13.5. It reported 1 error in the packaging test, because the 3.12 base install has third-party packages with `tests` folders. It is not evidence. A development run on the project interpreter had 543 tests, OK (1 skipped), before the last test additions.

### Mutation check (`WP07_MUTATION_OUTPUT.txt`, SHA-256 `111fefa1…`)
- **77 mutants**, each disabling or weakening one guard:
  - domain: step order and actors, the budget (each bound, iteration kinds, elapsed time), verification by support, outcome rules, closing checks;
  - service: trusted actor, question screening, the budget on each step, the DENIED step, span bounds, question scope of citations, expiry, the knowledge link, the flag check, `check_close`, the closed check, recording the blocker, step numbering, the fetch configuration;
  - facade: committing a recorded refusal, owner and operator actors, the blocker event, offering fetch only with a fetcher, the lesson-reject transaction;
  - topics: approver authority on 5 topics, the verification pattern, `items`, `maxItems`;
  - stores: read-only transactions, project filters;
  - schema v8: every trigger, CHECK and write-once rule;
  - CLI: pair and span parsing, the document size bound, observed versions.
- **Pass 1:** 74/77. Three survivors:
  - **Two were real gaps:**
    - a project with a fetcher but no fetch policy had no test (now: `fetch_not_configured`, nothing requested);
    - the CLI span check: a non-numeric offset already fails in argparse, so only a negative offset tells the two apart (now tested).
  - **One is equivalent:** the service's closed-question check. The schema v8 trigger refuses any step after the outcome, and the outcome's primary key refuses a second close, both with the same `question_closed` reason. The check is defense in depth.
- **Pass 2:** **76/77**. The survivor is the equivalent mutant above.

## Deferred, by design
- **Live fetching:** owner decision 2 (WP-08). A provider-assisted research step (WP-03 read-only request) is not wired, since live Codex needs decision 4.
- **Agent lesson proposals inside a run:** the path is `LessonService.agent_propose` under the run's `AgentBinding` (tested here). Wiring it into agent attempts belongs with the run loop that executes agents.
- **Per-project research settings in the configuration file** (source rules, allowlist, protected values) come with live egress. Until then the product has no rules (every fetched host would be E) and no fetcher.
- **Before real data**, still open from WP-05/06: retention approval and candidate-text erasure.
- **Reviews:** AI self-review only (C-6).
