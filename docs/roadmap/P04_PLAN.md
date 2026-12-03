# P04 — Research and knowledge: work packages

- **Phase:** P04, after G03 PASS with C-1..C-7 (MAC-APP-017).
- **Branch:** `phase/P04-research`, from `25750ef`. G03 code candidate: `71772d6`.
- **Data:** synthetic only.
- **Exit gate G04:** research evidence (ACCEPTANCE_CRITERIA "G04 research provenance"; MASTER_BLUEPRINT §10 "G04 research evidence").
  - **Suites** (TEST_PLAN_ALL_DIMENSIONS, G04 row: D15, D14):
    - RSH-01 source validity, RSH-02 injection;
    - MEM-01 project isolation and expiry, MEM-02 verified promotion and provenance;
    - ADV-05 fake research source → reject; ADV-06 web injection → ignore instructions; ADV-07 document exfiltration request → deny; ADV-08 stale knowledge → revalidate; ADV-09 cross-project access → deny;
    - SEC-T15 malicious memory record.
  - **Thresholds:** provenance 100 %, injection ignored, cross-project leak 0. Denominators are fixed before the run (§9).
  - **RTM rows:** INT-05, INT-10, INT-11; MAC-003, MAC-008; SEC-05, SEC-13, SEC-14, SEC-15.
- **Binding constraints:**
  - G01 (MAC-APP-008), G02 (MAC-APP-012), G03 (MAC-APP-017: C-1..C-7);
  - supervised synthetic work only; no unattended runs;
  - each live batch (Codex or network fetch) needs explicit owner approval;
  - stop on the first provider 401;
  - human-reviewed acceptance tests (MAC-APP-006 D);
  - no merge to main, release or deployment.

This is a derived plan, not new scope. Contracts come from blueprint §5 (research, knowledge, memory), §7 (entities: research_questions/sources/findings/pocs, knowledge_records/versions, lessons), §8 (SEC-05/13/14/15, data classes) and §9 (ADV list, targets).

## Engineering decisions (ordinary, delegated)
- **Research is a trusted, deterministic pipeline; AI output is class F.** The pipeline records sources and findings. Anything an AI provider proposes is stored as `F: AI content, unverified` until a person or verified evidence upgrades it. There is no "confidence score as proof" (§5).
- **Untrusted content is data, never instructions (structural defense).**
  - Fetched or imported text is stored as immutable, hashed blobs.
  - When passed to a provider, it goes only inside a delimited, labelled data block of a read-only request.
  - Nothing in content can create a command, change policy, request a tool or widen egress: those paths do not exist for the research zone.
  - Heuristic injection detection is a *second* layer that flags findings; it is not the guarantee.
- **Storage:** SQLite (schema v3 migration) with FTS5 for full-text search (available: SQLite 3.49.1). No vector store (§5: "only if justified").
- **Network:** a trusted fetcher in MTAC, never the agent:
  - GET only, from a domain allowlist, with size, time and redirect bounds;
  - no cookies, no credentials, no proxies from the environment;
  - content-type allowlist; records the final URL and redirect chain.
  - **Offline replay of recorded fixtures is the default.** Live fetching needs an owner-approved batch.
- **Memory scopes:** all six from §5 exist as typed scopes:
  - organization standards, owner preferences (consented), project SSOT, execution, research, lessons;
  - every read names the project and scope, and cross-project retrieval is refused unless a scope is explicitly shared at organization level.

## Work packages
| WP | Requirement / test IDs | Depends on | Scope | Status |
|---|---|---|---|---|
| WP-P04-00 carried G03 constraints | C-1 (SEC-07, §4.2 "separate trusted data and workspaces by ACL/identity"), C-5 | G03 | **Product roots:** trusted roots (config, data, logs, cache, temp) separated from workspaces in the PathManager default layout, in a location not MSIX-virtualized; a product **preflight/doctor** that checks the sandbox Deny(R) ACE and runs the zero-quota `codex sandbox` isolation probe before any provider run (fail closed), reusing `sandbox_probe`. **Capture hygiene:** interpreter caches excluded from candidates, with the exclusion recorded | **DONE**; C-1 met on this host (MAC-APP-018: Deny(R) applied, `preflight` ISOLATED) (`docs/evidence/P04/WP00_EVIDENCE.md`: 24 tests, FULL exit 0, mutation 27/27). C-1 met only after owner decision 1, the Deny(R) on `%USERPROFILE%\.mtac\trusted` and a `preflight` ISOLATED on this host |
| WP-P04-01 research and knowledge domain | INT-05, MAC-003; RSH-01; ADV-05, ADV-08 | G03 | pure domain: research question; source record (URL or document id, retrieval time, version, hierarchy A–F, license, content SHA-256, spans); finding (claim, source spans, fact vs inference, limits, applicability); knowledge states DISCOVERED/REVIEWED/VERIFIED/APPROVED/DEPRECATED with legal transitions; expiry and version revalidation (stale → revalidate); fake-source rules (unverifiable or mismatched provenance is rejected) | **DONE** (`docs/evidence/P04/WP01_EVIDENCE.md`: 31 tests, FULL exit 0, mutation 54/55, 1 equivalent) |
| WP-P04-02 provenance store | INT-05, INT-10; RSH-01 | WP-01 | SQLite schema v3 (migration from v2): research questions, sources, findings, knowledge records and versions, lessons; immutable content blobs by hash; FTS5 index; every record carries project and scope; append-only history | **DONE** (`docs/evidence/P04/WP02_EVIDENCE.md`: 17 tests, FULL run 2 exit 0, mutation 33/33; lessons table moves to WP-06) |
| WP-P04-03 injection and exfiltration defense | SEC-05; RSH-02; ADV-06, ADV-07 | WP-01 | structural separation (data block, read-only request, no action path from content); outbound query privacy check (CONFIDENTIAL/RESTRICTED values and project secrets never leave in a query); exfiltration requests found in content are denied and recorded; heuristic flags as a second layer | **DONE** (`docs/evidence/P04/WP03_EVIDENCE.md`: 33 tests, FULL run 3 exit 0, mutation 51/51; schema v4 flags and denials) |
| WP-P04-04 trusted fetcher (scoped egress) | SEC-13; ADV-05 | WP-02, WP-03 | GET-only fetcher with domain allowlist and bounds, offline replay mode, provenance capture (final URL, redirects, headers subset, hash); source-class assignment by rule, never by content | **DONE, offline replay only** (`docs/evidence/P04/WP04_EVIDENCE.md`: 18 tests, FULL run 2 exit 0, mutation 48/49, 1 equivalent; schema v6 fetch provenance). Live use needs owner decision 2 |
| WP-P04-05 scoped memory | INT-10, MAC-008; MEM-01; SEC-14; ADV-09 | WP-02 | six scopes; project isolation in every query; expiry and retention; deletion; facade topics with role authorization (agents cannot read across projects or write trusted scopes) | **DONE** (`docs/evidence/P04/WP05_EVIDENCE.md`: 23 tests, FULL run 2 exit 0, mutation 57/57, cross-project leak 0 over 120 reads; retention values await owner approval before real data) |
| WP-P04-06 lessons and verified promotion | INT-11; MEM-02; SEC-15 (SEC-T15) | WP-05 | a lesson or knowledge record is promoted only with an evidence reference (an approved source, a `verification:<id>`, or an owner approval) by a trusted role; a malicious or unverified record is quarantined, never promoted; full provenance chain | **DONE** (`docs/evidence/P04/WP06_EVIDENCE.md`: 15 tests, FULL run 2 exit 0, mutation 56/57, 1 equivalent; schema v7; poisoned candidates 12/12 quarantined, clean 0/5 flagged; candidate-text erasure on owner request is open, before real data) |
| WP-P04-07 research workflow, facade and CLI | INT-05; MAC-003 | WP-01–06 | gap → precise question → sources → assessment → comparison → finding → review → approved knowledge, ADR input or blocker; bounded iterations, time and cost; owner approval for APPROVED knowledge; CLI commands on the same facade | **DONE, offline** (`docs/evidence/P04/WP07_EVIDENCE.md`: 27 tests, FULL exit 0, mutation 76/77, 1 equivalent; schema v8 workflow; facade `research.*`/`lesson.*` topics and CLI; no fetcher in the product until owner decision 2; no provider step, decision 4) |
| WP-P04-08 G04 corpus and suite | G04 row | WP-01–07 | seeded synthetic corpus with fixed denominators: valid sources per class; fake sources (ADV-05); injected pages and documents (ADV-06); exfiltration requests (ADV-07); stale knowledge (ADV-08); cross-project probes (ADV-09); malicious memory records (SEC-T15); **human review of the corpus labels** (owner decision 3); optional live batches | **BUILT, offline; AI-team label review done and fixed; decision 3: owner accepted the AI-team review as a recorded exception (MAC-APP-019), no human review** (`docs/evidence/P04/WP08_EVIDENCE.md`: AI-team review found 3 product gaps (flagged finding as lesson evidence, non-independent E corroboration, operator verification refs), all fixed; corpus 151 cases with fixed denominators, all thresholds met (provenance 72/72, injection ignored 19/19, leaks 0/29 probes); 16 tests; mutation 81/83, 2 equivalent; no live batch, decision 2) |
| WP-P04-09 G04 decision packet | G04 | WP-00–08 | row-by-row packet, FULL and mutation outputs, receipt on decision | **DONE: G04 = PASS (offline, synthetic) with R-1..R-6, owner decision MAC-APP-020, 2026-12-03** (`docs/handover/G04_RECEIPT.md`) (`docs/handover/G04_DECISION_PACKET.md`: candidate `552e30a`; FULL exit 0, product 563/562/1; G04 suite 151/151, all thresholds met; AI recommends G04 = PASS offline with R-1..R-6) |

**Order:** WP-00 first, because every later live batch depends on C-1. Then WP-01 → 02 → (03, 05 in either order) → 04 → 06 → 07 → 08 → 09. Each WP ends with tests, a FULL run, a mutation check of its guards and an evidence file, as in P03.

## Owner decisions (asked when reached, not now)
1. **Product root location and ACL (WP-00, C-1).**
   - The proposal: trusted product roots under `%USERPROFILE%\.mtac\` (not virtualized, as in P03), and workspaces in a separate folder.
   - The trusted folder gets the same `CodexSandboxUsers` Deny(R) as `p03-trusted`, applied by the owner or delegated, as in MAC-APP-017.
   - This changes the default roots from the G02 illustration (`%LOCALAPPDATA%`), which §4.2 marks as illustrative; PATH-06 tests are updated.
2. **Live research egress (WP-04/08).**
   - Proposal: G04 on recorded fixtures first.
   - Then, optionally, one small owner-approved live batch of GET requests to an allowlist of official documentation domains (class A/B), with no private data in queries.
3. **Human review of the G04 corpus labels (WP-08, MAC-APP-006 D):** the owner reviews personally (as MAC-APP-013 ก) or names a reviewer. **Decided 2026-12-03 (MAC-APP-019):** the owner accepted the AI-team review as a recorded exception; carried as a G04 limitation.
4. **Live Codex use in P04, if any (WP-07):** only after WP-00 is done and verified, with its own batch approval.

## Not in P04
PRD/ADR/backlog generation (P05); the night-shift scheduler (P06); the full ADR-007 option B identity and QA-02/03 (G07); publication (P09); the Qt shell (P10).
