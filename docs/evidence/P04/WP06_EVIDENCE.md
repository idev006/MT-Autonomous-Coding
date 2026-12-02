# WP-P04-06 evidence — lessons and verified promotion

- **Branch:** `phase/P04-research`.
- **Data:** synthetic only.
- **Requirements:** INT-11 (§5 lessons); MEM-02 (verified promotion and provenance); SEC-15 (memory poisoning), test SEC-T15 (malicious record).
- **Live use:** none.

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Lesson rules | `domain/lessons.py` | <ul><li>**Candidates:**<ul><li>anyone may propose one: owner, trusted core, or an agent for its own project;</li><li>RESTRICTED data is never a lesson; an agent's candidate is PUBLIC or INTERNAL;</li><li>the content hash covers text, data class, origin and time.</li></ul></li><li>**Screening** (`screen`): the heuristic injection detectors (WP-03, English and Thai) plus the outbound privacy check (credentials, local user paths, e-mail). A flagged candidate starts QUARANTINED.</li><li>**States:**<ul><li>PROPOSED → PROMOTED, QUARANTINED or REJECTED;</li><li>QUARANTINED → REJECTED only. Quarantined is never promoted (`quarantined_never_promoted`);</li><li>promote and quarantine: owner or trusted core; reject: owner only;</li><li>an agent does none of them.</li></ul></li><li>**Promotion needs evidence:**<ul><li>FINDING: support class A or B;</li><li>KNOWLEDGE: trusted now, meaning VERIFIED or APPROVED and fresh;</li><li>VERIFICATION: a `verification:<id>` reference;</li><li>OWNER_APPROVAL: from the owner only.</li></ul>The text is screened again at promotion.</li><li>**Result:** a LESSONS memory record carrying the candidate's exact text and data class, `source_ref = lesson:<candidate id>` and LESSONS retention (365 days, still awaiting owner approval as in WP-05), plus a `LessonPromotion` bound to the candidate's hash and the evidence.</li></ul> |
| Lesson store, schema v7 | `infrastructure/lesson_store.py` behind `ports/lessons.py`; `sqlite_store.py` migration 7 | <ul><li>**Tables:** `lesson_candidate`, `lesson_event` (state history) and `lesson_promotion`, all write-once. A candidate's state is its latest event.</li><li>**Promotion is one transaction:** promotion row, PROMOTED event and LESSONS memory record. If the screen fails at promotion, the candidate is quarantined, that is committed, and the promotion is refused (`malicious_content`).</li><li>**Triggers:**<ul><li>no promotion of a quarantined, rejected or already promoted candidate, or with a different content hash;</li><li>no LESSONS memory record unless a promotion of the same project names it, with the candidate's exact text, data class and `lesson:<id>` source ref, written by the promoting actor.</li></ul></li><li>**CHECKs:** owner approval by the owner only; agents never PROMOTED or REJECTED; promotions carry evidence; quarantine and rejection carry a reason.</li><li>**Integrity:** the candidate hash is re-checked on read.</li></ul> |
| Memory path | `infrastructure/scoped_memory.py` (`put_lesson`) | <ul><li>`put` still refuses LESSONS for every actor (`lessons_require_promotion`).</li><li>`put_lesson` writes one only inside the promotion transaction, after `check_lesson_record`.</li><li>Promoted lessons are read through the WP-05 rules: own project only. An agent sees PUBLIC and INTERNAL lessons, so verified lessons are usable.</li></ul> |
| Lesson service | `core/lesson_service.py` | <ul><li>An agent proposes through its `AgentBinding`: candidate INTERNAL, origin `run:<run id>`.</li><li>Owner and core actions require a non-agent `Actor`.</li><li>**Evidence lookup, by the core, in the same project only:** FINDING by the stored support class; KNOWLEDGE by `trusted_now` with the observed versions. Another project's finding is not found; another project's knowledge counts as untrusted.</li></ul> |

## Tests and results
- **New:** `tests/unit/test_lessons.py`, 15 tests. Rules 6; store and service 9.
- **Key results:**
  - **SEC-T15, poisoned candidates: 12 of 12 quarantined at proposal**:
    - English and Thai instruction override; a second override form; role marker; chat-template token;
    - English and Thai exfiltration;
    - a `curl … | sh` tool request; zero-width hidden text;
    - a credential, a local user path, an e-mail address.

    Each was then refused promotion by owner approval, a verification reference and class-A finding evidence. That is 36 refusals, 0 promotions, 0 LESSONS memory records, and 0 lessons visible to the agent. **Clean lessons: 0 of 5 flagged.**
  - **Promotion succeeds with each evidence kind** (FINDING class A, KNOWLEDGE VERIFIED and fresh, VERIFICATION, OWNER_APPROVAL), and the record reads back.
  - **Refused without valid evidence:**
    - a class-D finding;
    - another project's finding;
    - a missing finding;
    - DISCOVERED knowledge;
    - missing knowledge;
    - knowledge whose subject version changed;
    - knowledge with no observed version;
    - expired knowledge.

    State stays PROPOSED and memory stays empty.
  - **Provenance chain:** a LESSONS record leads to its promotion, the candidate (agent origin and run), and the PROPOSED and PROMOTED events with evidence and actor. The record's `source_ref` and the promotion's hash match the candidate. Another project sees no candidate, no provenance and no lesson. A second promotion is refused.
  - **Re-screen at promotion:** a candidate stored clean (detector patched in the test, as if updated later) is quarantined at promotion. The quarantine is committed; no promotion and no record exist.
  - **Schema:** raw SQL is refused for each of these:
    - a LESSONS record with no promotion, or with different text or source ref;
    - promoting a quarantined candidate, or the same candidate twice;
    - owner approval by the core;
    - an agent PROMOTED event;
    - editing or deleting candidates, events or promotions.

    An exactly matching row passes, as a control. A record that differs from its candidate is refused by `put_lesson` in the domain before SQL. Tampered text or a back-dated `proposed_at` is refused on read (`candidate_hash_mismatch`).

### FULL runs (`run_full_p03.py`)
| Run | Output | Tree | Product run/pass/skip | Status |
|---|---|---|---|---|
| 1 | `WP06_FULL_OUTPUT_run1_SUPERSEDED.txt` (`8a0be1c1…`) | before the test additions | 516/515/1 | exit 0, superseded |
| 2 | `WP06_FULL_OUTPUT.txt` (`5522e180…`) | the committed tree | **517/516/1** | **exit 0, the evidence run** |

Lab and specs: lab 102/84/18 and specs 24/24 in both runs. The known-gap check exited 1, as expected.

### Mutation check (`WP06_MUTATION_OUTPUT.txt`, SHA-256 `9a59652c…`)
- **57 mutants**, each disabling or weakening one guard:
  - candidate rules and hash;
  - screening (detectors, privacy check, initial state);
  - the state machine and trusted roles;
  - evidence rules (presence, owner approval, finding class threshold, knowledge trust, re-screen, verification format, approval reference, retention);
  - promotion and event value objects, and the record-to-candidate link;
  - store (proposer check, initial screen, quarantine on re-screen, hash check, memory write, state check, project filters);
  - `put_lesson`;
  - service (trusted actor, evidence lookup, origin);
  - schema v7 (both triggers and their conditions, CHECKs, write-once triggers).
- **Pass 1:** 50/57. Seven survivors:
  - **Six were real gaps:**
    - the trigger's text and source-ref conditions and the owner-approval CHECK: each raw-SQL case had failed for an earlier reason (no promotion, or a quarantined candidate). Cases now isolate each condition, with a passing control;
    - `put_lesson`'s domain check had no direct test;
    - the knowledge lookup: the "not trusted" cases passed no observed versions, so they were refused as unobserved whatever record was read;
    - the candidate hash's `proposed_at`: no test back-dated it.
  - **One was equivalent:** the owner-approval check in `promote`. `LessonPromotion` repeats the same check with the same reason.
- **Pass 2:** **56/57**. The survivor is the equivalent mutant above.

## Known limitation, recorded
Deleting a promoted lesson's memory record (WP-05 `memory.delete`) removes the record but not the candidate row, which keeps the text for provenance. Erasing candidate text on owner request, with a text-free tombstone as in WP-05, is not built yet. It must be in place before real data, together with owner approval of the retention values.

## Deferred, by design
- **Workflow:** facade topics and CLI for proposing, promoting and rejecting lessons, and agents proposing lessons from runs, are WP-07.
- **SEC-T15 corpus:** the G04 malicious-memory corpus with fixed denominators and human label review is WP-08 (owner decision 3). The 12 cases here are unit tests, not the G04 corpus.
- **Reviews:** AI self-review only (C-6).
