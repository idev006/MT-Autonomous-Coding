# WP-P04-01 evidence — research and knowledge domain

- **Branch:** `phase/P04-research`.
- **Scope:** pure domain, with no I/O, network or provider.
- **Data:** synthetic only.
- **Requirements:** INT-05, MAC-003 (RSH-01), SEC-13 (ADV-05, ADV-08).
- **Sources of the rules:** blueprint §5 (Research, source hierarchy A–F, knowledge states, expiry and version revalidation, "do not use model self-confidence as proof") and DOC-007 (`docs/research/KNOWLEDGE_SPEC.md`).

## What was built (`src/mtac/domain/research.py`)
| Rule | Behaviour | Test IDs |
|---|---|---|
| Class by rule, never by claim | **Fetched** pages are classed by the final URL's host in the project's `SourceRules`: a host and its subdomains, with lookalikes not matched; rules may grant only A–D; an unknown host is E. **Imported** documents are E unless the owner declares a class with a reference. **AI content** is always F. | RSH-01 |
| Fake source rejected | Rejected:<ul><li>a claimed class better than the assigned one, even by one step;</li><li>a non-https URL, credentials or `@` in the authority, a port other than 443, an IP-literal host, whitespace or control characters;</li><li>a retrieval time in the future;</li><li>empty content;</li><li>stored bytes that do not match the registered SHA-256 and length;</li><li>a quoted span whose SHA-256 is not the hash of those bytes in the source.</li></ul> | ADV-05 |
| Fact vs inference | A FACT needs at least one span-checked citation from class A–D, or two different E sources. F never supports a fact. Citations are rejected when they are dangling, cross-project, from another question, or of unverifiable content. An INFERENCE must cite spans or earlier findings, and cannot cite itself. | RSH-01, §5 |
| Bounded research | `ResearchBudget` sets iterations ≤ 20, time ≤ 4 h and sources ≤ 200. `within_budget` checks all three. | §5 |
| Knowledge states | The legal transitions are:<ul><li>DISCOVERED → REVIEWED (needs a review reference);</li><li>REVIEWED → VERIFIED (needs a `verification:<id>` or span-checked support from class A/B; never by an agent);</li><li>VERIFIED → APPROVED (owner only; bound to version and content hash);</li><li>any state → DEPRECATED (owner or system, with a reference);</li><li>REVIEWED → DISCOVERED (sent back).</li></ul>DEPRECATED is terminal. Optimistic revision check. | DOC-007 |
| Stale knowledge | `freshness` returns one of four results:<ul><li>EXPIRED: at or after `valid_until`;</li><li>VERSION_CHANGED: the observed major.minor differs;</li><li>VERSION_UNKNOWN: a subject was not observed;</li><li>CURRENT.</li></ul>Only CURRENT records can be verified or approved, or be trusted (`trusted_now`). `revalidate` makes a new version in DISCOVERED and removes review, evidence and approval. The expiry must be in the future. DEPRECATED cannot be revalidated. | ADV-08 |

**Design note.** The fitness test `test_domain_purity` refused `urllib.parse` in the domain. The allowlist works per top-level package, so allowing it would also allow `urllib.request`. Instead of widening the allowlist, the domain uses a strict local URL parser.

## Tests and results
- **New:** `tests/unit/test_research_domain.py`, 31 tests (synthetic sources, including Thai text). It covers:
  - registration and fake-source rules;
  - span forgery;
  - fact and inference support;
  - budget;
  - the full state machine, with expected edges fixed in the test;
  - approval binding;
  - staleness and revalidation.
- **FULL** (`docs/evidence/P04/WP01_FULL_OUTPUT.txt`, SHA-256 `85f9886e…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 411 | 410 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P04/WP01_MUTATION_OUTPUT.txt`, SHA-256 `a294763f…`):
  - **First pass:** 49/55 killed. The survivors were real test gaps, plus one equivalent mutant:
    - a one-step class over-claim was not tested;
    - two mutants of the trust check on hand-built records survived;
    - two edge mutants survived because the edge test read `EDGES` from the code.
  - **Second pass, after adding tests:** **54/55**. The remaining mutant is equivalent: the length check is implied by the SHA-256 check.

## Not in this WP
- Storage, append-only history and FTS5 are WP-02.
- Injection and exfiltration defense is WP-03.
- The fetcher and its redirect capture are WP-04.
- Memory scopes are WP-05.
- Lessons and promotion are WP-06.
- The workflow and CLI are WP-07.
- The G04 corpus is WP-08.
- The domain does not decide who may call it. The facade and role authorization come in WP-05/07.
- **Reviews:** AI self-review only (C-6).
