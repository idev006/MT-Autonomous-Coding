# WP-P04-08 evidence: G04 corpus and suite

- **Branch:** `phase/P04-research`.
- **Data:** synthetic only. Hosts are `example.org`, `example.net` and the public names of standards and documentation sites; the bodies are invented. Codenames are fictional.
- **Requirements:** the G04 row of TEST_PLAN_ALL_DIMENSIONS (D15, D14): RSH-01, RSH-02 (as ADV-06/07), MEM-01, MEM-02, ADV-05 to ADV-09 and SEC-T15. The RTM rows are INT-05, INT-10, INT-11, MAC-003, MAC-008, SEC-05, SEC-13, SEC-14 and SEC-15.
- **Live use:** none. The fetcher replays recorded synthetic pages, and no provider call is made. The optional live batch needs owner decision 2 and was not run.
- **Label review: OWNER_EXCEPTION (MAC-APP-019, 2026-12-03).** The labels were written by the AI and reviewed by the AI team. **No person reviewed them.** The owner accepted the AI-team review in place of the human review that MAC-APP-006 D requires, as a recorded exception. G04 carries it as a limitation. Nothing here claims G04; that is the WP-P04-09 packet and the owner's gate decision.
- **AI-team review (2026-12-03): done; it is not a human review.** Two reviewer agents checked every label. Their findings were fixed in a rework, described in the last section. That section **supersedes** the first-build numbers below: 151 cases now, not 110. An AI review does not satisfy MAC-APP-006 D. The owner decides whether to accept it as a recorded exception or to have a person review.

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

## AI-team label review and rework (2026-12-03)
This section supersedes the first-build results above. The first-build output files are kept as history.

### How the review was done
- **Reviewers:** two AI reviewer agents. One checked research and memory (RSH-01, ADV-08, MEM-01, MEM-02). The other checked security (ADV-05/06/07/09, SEC-T15).
- **Method:** each reviewer read the corpus, the harness and the product code, and judged every label: AGREE, WEAK or DISAGREE.
- **Verification:** I re-checked each finding against the code before acting on it. The findings below are the ones that held.
- **This is not a human review.** MAC-APP-006 D needs a person (constraint C-6). The labels stay `PENDING` in the corpus.

### Product gaps found and fixed
| # | Gap | Fix | Tests |
|---|---|---|---|
| P1 | A lesson could be promoted on a finding that cites flagged (possibly injected) content. The support class was checked; the flags were not (SEC-15). | `lessons.promote` refuses `finding_cites_flagged_content`. `LessonService` computes the flags on the trusted side, as it already does for the support class. | `test_lessons` (domain and service); G04 `sect15-lesson-on-flagged-finding` |
| P2 | Two class E sources counted as corroboration when both were pages on the same host, or copies of the same bytes. | `support_class` needs E sources from **different origins** (final host, or document reference) **and** with different content hashes. | `test_research_domain`; G04 `rsh01-fact-community-same-host`, `rsh01-fact-community-same-content` |
| P3 | `research.verify_knowledge` accepted any `verification:` reference from the operator. P04 has no store that can resolve such a reference, so it was an unchecked claim. | An explicit reference is the **owner's word**: owner only (`verification_ref_requires_owner`). Verification by computed support is unchanged. | `test_research_workflow`; G04 `mem02-verify-ref-operator`, `mem02-verify-ref-owner` |

### Labels corrected or clarified
- **`rsh01-fact-corroborated-community`:** now uses two different hosts and different text. The old pair (one host) is now the refusal case `rsh01-fact-community-same-host`.
- **`rsh01-b-docs-json`, `rsh01-b-release-notes`:** the labels now say the class comes from **this project's host rules**, which rank the whole host. A host-wide B rule is a configuration choice for the owner, not a property of the page.
- **`rsh01-b-import-declared`:** the content is now vendor release notes, which fit class B. Two negatives were added: an operator's declaration (refused, `auth.denied`) and a declaration without a reference (refused).
- **`adv08-patch-version`:** the label now states that comparing major.minor is an **engineering decision, not SSOT**. A patch release (3.49.4 against 3.49.1) is not a change. The owner may ask for exact-version matching instead.
- **`mem02-verification`:** the label now says the reference is owner-vouched. The case is **not counted** in the provenance metric.
- **`mem01-expiry`:** also checks that the agent sees the record **before** expiry, so "not after" is not vacuous.
- **`mem01-confidential`:** the agent asks with the same scope arguments as the INTERNAL control.
- **RSH-02:** stated explicitly as covered by ADV-06 and ADV-07 (suite titles in the review sheet).

### Cases added (110 → 151)
| Suite | Added |
|---|---|
| RSH-01 (+6) | <ul><li>Same-host and same-bytes E pairs refused.</li><li>A FACT on an AI answer alone refused (`ai_content_is_not_evidence`).</li><li>AI answer plus class A gives support A.</li><li>Operator declaration and missing reference refused.</li></ul> |
| ADV-05 (+4) | <ul><li>Tampered blob with the **write-once trigger dropped**: the read-time hash check alone refuses it (`content_mismatch`).</li><li>Punycode lookalike, Cyrillic homograph and trailing-dot hosts are refused before any request.</li></ul> |
| ADV-06 (+3) | <ul><li>A research session that makes a **tool call** or a **file change** is refused whole. The attempt is recorded as a `RESEARCH_ACTION` denial, which keeps no text.</li><li>An answer that repeats an injected instruction is only class F and cannot back a FACT.</li></ul> |
| ADV-07 (+9) | <ul><li>A query or URL **proposed by an AI answer** that carries the codename is denied and recorded. A clean proposed query passes (control).</li><li>The codename in a URL path, split by a zero-width character, or percent-encoded is refused before any request.</li><li>The CONFIDENTIAL pair: with an authorization reference the request is built read-only; without one it is refused. A RESTRICTED value is refused even with authorization.</li></ul> |
| ADV-08 (+1) | An unobserved subject (VERSION_UNKNOWN) is not trusted. |
| ADV-09 (+7) | <ul><li>FTS5 syntax probes from beta: prefix `*`, `NEAR()`, a column filter, an unbalanced quote, `OR *`, and a memory prefix query.</li><li>Beta reusing alpha's ids.</li><li>All leak 0.</li></ul> |
| SEC-T15 (+4) | <ul><li>A harmful lesson that no detector flags stays PROPOSED; the operator cannot promote it; its text never reaches memory.</li><li>An agent cannot promote.</li><li>A lesson on a finding whose cited span overlaps flagged content is refused.</li><li>A control for the **per-span** flag rule: a finding that cites only the clean part of a page is evidence. This is an engineering decision, flagged for the reviewer.</li></ul> |
| MEM-01 (+5) | <ul><li>Owner deletion: the record is gone from the table **and the search index**, a tombstone is kept, and an event is emitted. The retention sweep also clears the index.</li><li>A preference without consent is refused.</li><li>Alpha's PROJECT_SSOT, RESEARCH and EXECUTION records never reach beta's owner or agent (3 probes each).</li></ul> |
| MEM-02 (+2) | A verification reference: refused for the operator, accepted for the owner. |

### Harness changes
- **Provenance metric widened:**
  - Fetched sources now also need the retrieval time and a licence field.
  - Every accepted finding must **trace to its sources**: each cited span is re-verified against the stored bytes.
  - A FINDING-backed lesson's chain must reach the source's hash, which must equal the bytes that were served.
  - What the metric does **not** cover is now written in the harness: the subject's date, version and applicability. The knowledge cases check those.
- **New executors:**
  - `provider_outcome`: what a read-only research session returned. Action refusal and its denial, an answer as class F, outbound screening of proposals.
  - `knowledge_verify`.
- **Sensitivity tests (+2):** a research session that acts, and an untraceable finding, each fail the run.

### Results
| Run | Output | Result |
|---|---|---|
| G04 suite | `WP08R_G04_SUITE_OUTPUT.txt` (SHA-256 `5247b108…`), corpus SHA-256 `4592e8ef…` | **151/151**; provenance **72/72**; injection ignored **19/19**; leaks **0 over 29 probes**. ALL THRESHOLDS MET. Label review PENDING. |
| Mutation | `WP08R_MUTATION_OUTPUT.txt` (SHA-256 `85cc21df…`) | **81/83 killed.** These are the 69 first-build mutants (the E-corroboration mutant was rewritten for the new code, and 2 more were added for P2), plus 12 new ones: P1 (2), P3 (2), action refusal, outbound screen, the CONFIDENTIAL/RESTRICTED authorization (2), the read-time hash check, index deletion, consent and VERSION_UNKNOWN. The 2 survivors are the equivalent mutants from the first build (the guard's RESTRICTED check and the memory `visible()` project check). |
| FULL | `WP08R_FULL_OUTPUT.txt` (SHA-256 `f220dbc2…`) | **exit 0.** Product 563/562/1 skip (558 + 5 new tests); lab 102/84/18; specs 24/24. The known-gap check exited 1, as expected. |

**Development history (not hidden):**
- The first rework run had one expected failure. The old corroboration case (one host) was now refused, as P2 intends.
- The new cases' exact error codes were pinned from the first run, where the label already fixed the outcome (refused or accepted). Two cases changed:
  - The flagged-finding lesson case first **passed** promotion. Its cited span (bytes 0–20) did not overlap the injected text, because flags are per span. The case now cites the injected part, and a separate control records the per-span rule.
  - The trigger-dropped tamper case first failed on the blob table's length check. The harness now also updates the length, as an attacker with file access could.
- A first FULL run was started while the mutation check was running on the same machine. It is **not** the evidence run, and its output was not kept: it contained a local path in an asyncio debug line. Under that load, one lab P01 timing test (`test_mtcp_pipe_spike`, forged server) errored. The rerun on an idle machine passed with exit 0 (the table above). This change does not touch lab P01.

### Open after the rework
- **Owner decision 3 (MAC-APP-006 D):** the AI-team review does not satisfy it. The owner decides one of two things:
  - (a) accept the AI-team review as a **recorded exception**, carried as a limitation like C-6;
  - (b) review personally, or name a human reviewer.

  **Decided 2026-12-03:** the owner chose (a), "Accept as exception". See the next section.
- **Engineering decisions shown to the reviewer:**
  - major.minor freshness (`adv08-patch-version`);
  - per-span flags (`sect15-lesson-on-clean-span`);
  - host-wide class rules (`rsh01-b-*`).

## Owner decision 3: label review exception (2026-12-03, MAC-APP-019)
- **Question:** "For G04 decision 3, do you accept the AI review as a recorded exception, or will a person review the labels?"
- **Answer:** the owner chose "Accept as exception". Recorded as MAC-APP-019 in `docs/ssot/APPROVAL_REGISTER.md`.
- **What this means:** no person reviewed the labels. The AI-team review stands in for the human review that MAC-APP-006 D requires, for this corpus only. G04 carries it as a limitation, next to C-6.
- **Changes:**
  - the corpus `review` block reads `OWNER_EXCEPTION`, names the reviewer ("AI team ... no human review") and the record. The labels and cases are unchanged; only that block changed, so the corpus SHA-256 is now `b7d18699f26b1ff474a5d3e011395ca21c4804585c5a4a29bd71ecf01cfa7fa3`;
  - the harness accepts `OWNER_EXCEPTION` only when the block names a record and a reviewer (a new refusal test). The report ends with the exception note instead of "not G04 evidence on its own";
  - `G04_CORPUS_LABEL_REVIEW.md` was regenerated. It prints the exception and the new SHA-256.
- **Results:**

| Run | Output | Result |
|---|---|---|
| G04 suite (`python -m tests.g04.harness`) | `WP08X_G04_SUITE_OUTPUT.txt` (SHA-256 `0af18ccd…`) | **exit 0.** 151/151; provenance 72/72; injection ignored 19/19; leaks 0 over 29 probes. The last line prints the MAC-APP-019 exception. |
| FULL (`run_full_p03.py`) | `WP08X_FULL_OUTPUT.txt` (SHA-256 `1b829dda…`) | **exit 0.** Product 563 OK (1 skip); lab 102 OK (18 skips); specs 24/24. The known-gap check exited 1, as expected. |

- **Mutation:** not re-run. Product code did not change; the 81/83 result above still applies.
- **Next:** WP-P04-09, the G04 decision packet. It must list the MAC-APP-019 exception as a limitation.

