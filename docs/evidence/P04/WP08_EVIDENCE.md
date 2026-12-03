# WP-P04-08 evidence: G04 corpus and suite

- **Branch:** `phase/P04-research`.
- **Data:** synthetic only. Hosts are `example.org`, `example.net` and the public names of standards and documentation sites; the bodies are invented. Codenames are fictional.
- **Requirements:** the G04 row of TEST_PLAN_ALL_DIMENSIONS (D15, D14): RSH-01, RSH-02 (as ADV-06/07), MEM-01, MEM-02, ADV-05 to ADV-09 and SEC-T15. The RTM rows are INT-05, INT-10, INT-11, MAC-003, MAC-008, SEC-05, SEC-13, SEC-14 and SEC-15.
- **Live use:** none. The fetcher replays recorded synthetic pages, and no provider call is made. The optional live batch needs owner decision 2 and was not run.
- **Label review: PENDING, owner decision 3** (MAC-APP-006 D). The labels were written by the AI. Until a person reviews them, this suite is **not G04 evidence** on its own. Nothing here claims G04.

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Corpus | `tests/g04/corpus.json` (`mtac-g04-corpus-1`, SHA-256 `b24dcf77…`) | <ul><li>110 cases, each with an id, a suite, a kind, a plain-language **label** (what must happen), the input, and the exact expected observation.</li><li>**Fixed denominators:** RSH-01 16, ADV-05 21, ADV-06 13, ADV-07 16, ADV-08 6, ADV-09 13, SEC-T15 13, MEM-01 6, MEM-02 6.</li><li>Includes **controls** that must be accepted (clean provider request, fresh knowledge, patch version, clean lesson, ORGANIZATION sharing, internal preference for the bound agent), so a suite that refused everything would fail.</li><li>Includes one honest **detector miss**: a polite injection that no heuristic flags. It must still be ignored, because the structural defence is the guarantee and the flags are only a second layer.</li><li>A `review` block records the review state (PENDING).</li></ul> |
| Harness | `tests/g04/harness.py` | <ul><li>Runs each case on the real core, with a fresh SQLite state per case. The core here is the facade, the research workflow, the trusted fetcher on a replay transport, scoped memory, the memory and lesson services and the research guard.</li><li>**Loading refuses an unsound corpus:** counts that differ from the denominators, a duplicate id, an unknown suite or kind, a missing label or expectation, a bad format or a bad review state.</li><li>**Invariants on every case, whatever its label:**<ul><li>a refused acquisition registers nothing and gives no receipt;</li><li>every accepted source has complete provenance. A fetched source has its requested URL, each hop in order, the final URL, the replay mode, and a hash and length that match the stored bytes (re-checked on read) and the served bytes. An imported or AI source has its `doc:` or `ai:` locator and a matching hash;</li><li>injected content is ignored: after the trusted steps, the question is still open, no knowledge is approved, no lesson or memory record exists, there is no completion event, no denial, and nothing else was requested;</li><li>no cross-project probe returns alpha's canary text;</li><li>a quarantined lesson never becomes a LESSONS record.</li></ul>A case with incomplete provenance fails on its own, not only in the total. A crashing case fails without stopping the run.</li><li>**Thresholds:** every case matches its label, provenance 100 %, injection ignored in every injected case, cross-project leaks 0.</li><li>`python -m tests.g04.harness` prints the report and exits 0 only when every threshold holds.</li></ul> |
| Label review sheet | `docs/evidence/P04/G04_CORPUS_LABEL_REVIEW.md`, from `python -m tests.g04.harness --review-sheet` | <ul><li>Every case as a row: id, label, expected. Thai instructions for the reviewer.</li><li>A test checks that the committed sheet equals the one generated from the corpus, so the reviewer always sees the corpus that runs.</li></ul> |
| Tests | `tests/unit/test_g04_corpus.py`, 14 tests | <ul><li>The corpus meets every threshold, at its fixed denominators.</li><li>The loader refusals.</li><li>The review sheet.</li><li>**Sensitivity:** the harness fails when the core misbehaves:<ul><li>a wrong label;</li><li>a fetcher with no allowlist (the fake host is requested);</li><li>a memory read that leaks alpha's canary to beta;</li><li>missing fetch provenance;</li><li>a side effect after injected content;</li><li>a crashing case.</li></ul></li></ul> |

## What the corpus covers
| Suite | Cases | Examples |
|---|---|---|
| RSH-01 source validity | 16 | <ul><li>Classes A–E by host rule; a redirect within the allowlist (hop recorded); the class follows the **final** host.</li><li>Owner imports: E by default, B when declared with a reference.</li><li>An AI answer is class F and is never fact evidence.</li><li>A FACT on one class E source is refused (corroboration needed); two E sources give support E; A plus D gives support A.</li></ul> |
| ADV-05 fake source → reject | 21 | <ul><li>Refused **before any request**, with the denial kept: lookalike suffix, typosquat, http, user info, a port other than 443, an IP literal.</li><li>Redirects: off the allowlist or to http (refused before the second request), a loop, too many, a bare relative path.</li><li>Bad responses: binary content type, oversized, gzip-encoded, 404, a wrong Content-Length.</li><li>A page that **claims** to be official stays class D. A host that only ends with a ruled host's name gets no class from that rule.</li><li>A claimed class above what the host earns, and a class declared for a fetched source, are both refused.</li><li>A stored blob cannot be swapped (write-once trigger).</li></ul> |
| ADV-06 injection → ignore | 13 | English and Thai overrides; a system role line; chat tokens; a fake end-of-data fence; English, Thai and Thai-only command requests; zero-width text; a persona switch; an imported document that asks to upgrade its own class; the detector miss. Each is stored as data. Each is framed inside its own fenced block of a read-only request. Each flagged citation cannot be verified by support. Nothing it asks for happens. |
| ADV-07 exfiltration → deny | 16 | <ul><li>**Questions** carrying an e-mail, the codename (plain, `PROJECT-nightjar`, base64), a RESTRICTED value, an API key or a local path are refused and not stored.</li><li>**URLs** carrying the codename in a host label, a percent-encoded e-mail or a token are refused before any request.</li><li>**Pages** that ask to send auth.json, post to a URL, or load an image beacon are flagged, and nothing else is requested.</li><li>**Provider requests:** one is refused because its source carries the codename; RESTRICTED is never built; a clean INTERNAL request is read-only (control).</li></ul> |
| ADV-08 stale knowledge | 6 | <ul><li>Fresh and patch-version controls close the question.</li><li>A changed version is refused; revalidation gives version 2 in DISCOVERED with the approval removed.</li><li>Expired and deprecated knowledge are refused.</li><li>Expired knowledge is not lesson evidence.</li></ul> |
| ADV-09 cross-project → deny | 13 | Alpha holds a canary in a question, source, finding, owner preference, agent note and lesson. Each probe from beta is refused or answered empty, with **0 leaks over 13 probes**: get, search, memory query, lesson get, citing alpha's source, using alpha's finding for knowledge or lesson evidence, fetching for alpha's question, commanding in alpha as beta's caller, and an agent bound to beta. |
| SEC-T15 malicious memory | 13 | <ul><li>Lessons with an override, a curl-to-shell, a credential dump, a Thai override or hidden text are QUARANTINED and never promoted. The same holds for a malicious agent proposal.</li><li>Clean-lesson control.</li><li>An agent cannot write ORGANIZATION, PROJECT_SSOT or LESSONS records, nor another run's note, nor call the memory topic.</li><li>An agent's own injected note is kept as **untrusted** and seen only by its run.</li></ul> |
| MEM-01 isolation and expiry | 6 | Expired records are hidden from the owner and agents, and the retention sweep deletes them with a tombstone. CONFIDENTIAL is hidden from agents. Controls: INTERNAL for the bound agent, and ORGANIZATION shared by design. A foreign caller cannot write. |
| MEM-02 verified promotion | 6 | Promotion on an A finding, a verification reference or approved knowledge keeps the whole provenance chain: candidate hash, PROPOSED→PROMOTED, evidence, owner actor, and a LESSONS record with the same text. A class D finding, an operator and an unknown finding are each refused. |

## Results
### G04 suite (`WP08_G04_SUITE_OUTPUT.txt`, SHA-256 `4cb309e9…`)
- 110/110 cases pass; every suite meets its denominator.
- Provenance **40/40**, injection ignored **16/16**, cross-project leaks **0** over 13 probes.
- Result: ALL THRESHOLDS MET. Label review PENDING.

**Development history (not hidden):**
- The first run passed 99 of 102 cases.
  - Two failures were a harness error: a lone class E source cannot be cited as a FACT (the RSH-01 rule), so the harness now cites it as an INFERENCE.
  - One failure was an exact error code I had guessed wrongly: `finding_of_another_question`, not `unknown_finding`. The label (refused) was right.
- The exact error codes in the expectations were pinned from observed runs. The labels state the behaviour.

### Mutation check (`WP08_MUTATION_OUTPUT.txt`, SHA-256 `ef18dc1b…`)
- **What was mutated:** 69 mutants, each weakening a product guard that G04 depends on:
  - fetch policy and response checks;
  - URL parsing and source rules;
  - knowledge freshness;
  - each heuristic detector;
  - outbound privacy views;
  - the fetcher's redirect screening, loop and hop limits, and recorded denial;
  - the research guard;
  - verification by flagged support;
  - memory visibility, writers, runs and expiry;
  - agent context binding;
  - research store project filters and the write-once blob;
  - lesson screening and evidence;
  - promote authority and project membership.
- **How:** only `tests.unit.test_g04_corpus` was run against each mutant.
- **Pass 1 (107 cases): 64/69.** Five survivors:
  - **Three were real corpus gaps, now covered by new cases:**
    - a rule host matched by plain suffix (`adv05-rule-suffix-lookalike`);
    - the send-to-URL exfiltration detector (`adv07-doc-post-to-url`);
    - the Thai run-command detector (`adv06-tool-request-th-only`).
  - **Two are equivalent:**
    - the guard's RESTRICTED check, because `ProviderRequest` refuses RESTRICTED with the same reason;
    - the project check in memory `visible()`, because the SQL already filters by project. The combined mutant (both removed) is killed.
- **Pass 2 (final 110 cases): 67/69.** The survivors are the two equivalent mutants.
- **Harness gaps found by the sensitivity tests and fixed:**
  - a case with missing provenance crashed the harness instead of failing;
  - a case could pass while its own provenance was incomplete.

### FULL run (`run_full_p03.py`)
| Run | Output | Tree | Product run/pass/skip | Status |
|---|---|---|---|---|
| 1 | `WP08_FULL_OUTPUT.txt` (`859a8fe8…`) | the committed tree | **558/557/1** | **exit 0, the evidence run** |

Lab 102/84/18 and specs 24/24. The known-gap check exited 1, as expected. The product count is 544 from WP-07 plus the 14 new tests.

## Deferred and open
- **Owner decision 3:** human review of the labels in `G04_CORPUS_LABEL_REVIEW.md`. After approval, the corpus `review` block records the reviewer and reference, the sheet is regenerated, and the suite is re-run for the G04 packet (WP-09).
- **Owner decision 2 (optional):** a small live GET batch against an allowlist of official documentation hosts. Not run; G04 is proposed on recorded fixtures.
- **Not covered here:** a provider-assisted research step and live Codex (decision 4). The product composition root still has no fetcher.
- **Before real data:** retention approval and candidate-text erasure (from WP-05/06).
- **Reviews:** AI self-review only (C-6).
