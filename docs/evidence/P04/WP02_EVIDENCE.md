# WP-P04-02 evidence — provenance store (SQLite schema v3, FTS5)

- **Branch:** `phase/P04-research`.
- **Data:** synthetic only.
- **Requirements:** INT-05, INT-10 (storage part); RSH-01; isolation groundwork for MEM-01 / ADV-09.
- **Live use:** none.

## What was built
| Item | Behaviour |
|---|---|
| Schema v3 (`sqlite_store.py`, migration 3, one transaction) | Adds six tables: `research_question`, `research_blob`, `research_source`, `research_finding`, `knowledge_version`, and the FTS5 `research_fts` index (trigram tokenizer). Every row carries its project. Content blobs are keyed by (project, SHA-256), so no blob is shared across projects. |
| Write-once provenance | Triggers refuse UPDATE and DELETE on questions, blobs, sources, findings and knowledge versions. Database CHECKs are a second layer behind the domain rules:<ul><li>AI content can only be class F;</li><li>APPROVED needs an approval;</li><li>VERIFIED and APPROVED need an evidence reference;</li><li>blob length must match.</li></ul> |
| `SQLiteResearchStore` behind `ResearchStorePort` (`infrastructure/research_store.py`, `ports/research.py`) | <ul><li>**Sources:** stored only with their exact content; the question must be known.</li><li>**Content:** re-checked against its hash on every read, so a blob tampered outside MTAC is refused (`content_mismatch`).</li><li>**Findings:** every span is checked against stored content of the same project and question, `support_class` is applied, and the class found is stored.</li><li>**Knowledge:** append-only versions. The revision must be exactly current + 1; version and scope must stay consistent; findings must exist in the project. A row changed outside MTAC fails its content-hash check (`knowledge_hash_mismatch`).</li></ul> |
| Project isolation | Every read, write and search names its project, and every query filters by it. A finding cannot cite another project's source: the same id names a different, project-scoped row, and its hash check fails. |
| Search | <ul><li>**Query:** one quoted FTS5 phrase, so operators such as `OR`, `NEAR`, `*` and column filters in user text are inert. Length 3–200; result limit 1–100.</li><li>**Scope:** the project only, and only the current revision of each knowledge record.</li><li>**Tokenizer:** trigram, chosen because Thai has no spaces; tests cover substring search in English and Thai.</li><li>**Results:** references only. Trust is decided by the domain rules, never by the search.</li></ul> |

## Tests and results
- **New:** `tests/unit/test_research_store.py`, 17 tests. It covers:
  - round trip and port conformance;
  - exact-content and unknown-question refusals, and write-once rules;
  - the AI-above-F CHECK;
  - verifying findings against stored content;
  - the database refusing UPDATE and DELETE;
  - blobs and knowledge rows tampered outside MTAC, refused on read;
  - knowledge history (DISCOVERED → APPROVED round trip, still trusted after reload);
  - revision, version and scope consistency;
  - project isolation in reads, citations and search (cross-project leak 0 in these tests);
  - inert and bounded search input;
  - current-revision-only search;
  - v2 → v3 migration that keeps the data.
- **Updated:** `test_contract_integrity.test_v1_database_migrates_to_v2` now expects the current schema version, because v1 upgrades through every later step.
- **FULL run 1 failed** (`WP02_FULL_OUTPUT_run1_NOT_PASS.txt`, SHA-256 `9d61e773…`). Kept as a record.
  - **Product:** 1 failure, the migration test above, which pinned `user_version == 2`. Fixed.
  - **Lab:** 2 errors in `test_mtcp_pipe_spike.LoopbackTcpComparison` (loopback TCP spike). That lab run took 184 s instead of the usual ~85 s. The test passed when re-run alone and in run 2. This WP does not touch it; it is recorded as an environmental flake, not explained.
- **FULL run 2 passed** (`WP02_FULL_OUTPUT.txt`, SHA-256 `ece06928…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 428 | 427 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`WP02_MUTATION_OUTPUT.txt`, SHA-256 `8cafc44d…`).
  - **First pass:** 29/33 killed. All four survivors were real test gaps:
    - three tests violated a second constraint as well, so they did not isolate the guard under test;
    - the trigram tokenizer was not pinned.
  - **Second pass, after tightening the tests:** **33/33**.

## Deferred, by design
- **Lessons table:** added with the lessons domain in WP-06 as a later migration, so no table exists without its rules.
- **Scope semantics:** `knowledge_version.scope` already admits the six §5 memory scopes, defaulting to RESEARCH. Their rules (sharing, expiry, retention, deletion, role authorization) are WP-05.
- **Facade and caller authorization:** WP-05 and WP-07. This store trusts its caller, which is the trusted core.
- **Reviews:** AI self-review only (C-6).
