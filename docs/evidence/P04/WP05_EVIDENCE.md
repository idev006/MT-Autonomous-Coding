# WP-P04-05 evidence — scoped memory

- **Branch:** `phase/P04-research`.
- **Data:** synthetic only.
- **Requirements:** INT-10, MAC-008; MEM-01 (project isolation and expiry); SEC-14; ADV-09 (cross-project access → deny).
- **Live use:** none.

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Six scopes and their rules | `domain/memory.py` | <ul><li>**Scopes** (§5): ORGANIZATION, OWNER_PREFERENCES, PROJECT_SSOT, EXECUTION, RESEARCH, LESSONS. `research_store.SCOPES` now derives from this enum, so there is one definition.</li><li>**Writes** (`check_write`, 6 of 18 scope × actor pairs allowed):<ul><li>the owner writes ORGANIZATION (with an approval reference) and OWNER_PREFERENCES (with consent);</li><li>the trusted core writes PROJECT_SSOT (with approval), RESEARCH (with a source reference) and EXECUTION;</li><li>an agent writes only INTERNAL or PUBLIC EXECUTION notes of its own run, and they are marked untrusted;</li><li>LESSONS has no writer until verified promotion (WP-06).</li></ul></li><li>**Author:** the record's author must be the writer.</li><li>**Reads** (`visible`): one project plus ORGANIZATION (the only shared scope); expired records are never returned. An agent sees only PUBLIC or INTERNAL data, and only EXECUTION notes of its run.</li></ul> |
| Retention and deletion | `domain/memory.py` | <ul><li>**Maximum lifetime per scope**, from the §8 proposals:<ul><li>EXECUTION: 30 days;</li><li>RESEARCH, LESSONS and OWNER_PREFERENCES: 365 days;</li><li>PROJECT_SSOT and ORGANIZATION: the project lifetime.</li></ul>§8 says a retention proposal needs approval. These values apply to synthetic data only until the owner approves them.</li><li>**Deletion:** the owner deletes on request; the trusted core deletes only expired records. A hold blocks both.</li></ul> |
| Store, schema v5 | `infrastructure/scoped_memory.py` behind `ports/scoped_memory.py`; `sqlite_store.py` migration 5 | <ul><li>**Project isolation in SQL:** every query filters to the project plus ORGANIZATION before the visibility rule runs. A test with a tampered row in another project shows that row is never loaded.</li><li>**Integrity:** the content hash is re-checked on read (`memory_hash_mismatch`).</li><li>**Immutable records:** a trigger refuses any change except the hold.</li><li>**Database CHECKs:**<ul><li>project iff not ORGANIZATION;</li><li>a run iff EXECUTION;</li><li>consent for preferences;</li><li>approval for ORGANIZATION and PROJECT_SSOT;</li><li>agents only in EXECUTION, with INTERNAL or PUBLIC data.</li></ul></li><li>**Deletion:** removes the row and its index entry and writes a write-once tombstone (hash, scope, reason, actor, time), never the text. `PRAGMA secure_delete=ON` is set for the store connection, and the FTS5 `secure-delete` option is set on the index.</li><li>**Search:** one quoted trigram phrase (Thai works), with bounds.</li></ul> |
| Agent path | `core/memory_service.py` | <ul><li>**Facade:** no MT-CP topic may name AGENT as its authority; the registry already refused that. An agent therefore reaches memory only through `MemoryService`, under an `AgentBinding` (project, run, agent id) that the core creates.</li><li>**Another project:** a request is refused (`cross_project_denied`), not answered empty.</li><li>**Notes:** INTERNAL, untrusted, at most 30 days.</li></ul> |
| Facade topics | `communication/topics.py`, `core/facade.py`, `bootstrap.py` | <ul><li>**Topics:**<ul><li>`memory.query`: SCOPED_READER, own project;</li><li>`memory.put`: APPROVER, ORGANIZATION or OWNER_PREFERENCES only;</li><li>`memory.delete` and `memory.set_hold`: APPROVER;</li><li>`memory.deleted`: a durable STATE_MANAGER event carrying the hash only.</li></ul></li><li>**Commit:** every change commits with its receipt and event in one transaction.</li><li>**Wiring:** the composition root wires `SQLiteMemoryStore`.</li></ul> |

## Tests and results
- **New:** `tests/unit/test_scoped_memory.py`, 23 tests:
  - record rules 2, write rules 3, read and delete rules 2;
  - store 9;
  - agent service 3;
  - facade 4.
- **Key results:**
  - **Cross-project leak 0** (ADV-09): 16 records across 4 scopes, 2 projects and 2 data classes, plus 1 ORGANIZATION record. 120 reads covered both projects, three reader and run combinations, four text queries and every record id. Leaks counted: 0.
  - **Deletion:** a deleted marker string is absent from the database file and WAL after a checkpoint. The same probe finds a kept record, so the probe does work. The tombstone holds no text, and the `memory.deleted` event carries no text.
  - **Write matrix:** all 18 scope × actor pairs checked; exactly 6 allowed.
  - **Roles:** reader, agent and another project's owner are denied `memory.put`, `memory.delete` and `memory.set_hold`. An agent caller is denied `memory.query`.
- **A mistake during the work, recorded:** the new store was first written to `infrastructure/memory_store.py`, which already held the in-memory `MemoryStore` used by the tests. The project's post-edit hook caught the failing suite at once. The file was restored from Git, identical to HEAD, and the new store now lives in `scoped_memory.py`. Nothing was committed in between.

### FULL runs (`run_full_p03.py`)
| Run | Output | Tree | Product run/pass/skip | Status |
|---|---|---|---|---|
| 1 | `WP05_FULL_OUTPUT_run1_SUPERSEDED.txt` (`3ebbdabb…`) | before three test edits | 482/481/1 | exit 0, superseded |
| 2 | `WP05_FULL_OUTPUT.txt` (`db59d803…`) | the committed tree | **484/483/1** | **exit 0, the evidence run** |

Lab and specs: lab 102/84/18 and specs 24/24 in both runs. The known-gap check exited 1, as expected.

### Mutation check (`WP05_MUTATION_OUTPUT.txt`, SHA-256 `ca7c6115…`)
- **57 mutants**, each disabling or weakening one guard:
  - domain: scopes, retention, record shape, write matrix, author, run binding and data class, visibility, expiry boundary, deletion rules;
  - agent service;
  - store: SQL project filters, hash check, index deletion, tombstone, sweep and hold, inert search, hold authority, write check;
  - schema v5: triggers, CHECKs, both secure-delete settings;
  - topic authorities, the put scope enum, the facade reader kind and the deletion event.
- **Pass 1:** 55/57. Both survivors were real gaps:
  - No test tried `memory.delete` as a non-owner. A test was added.
  - Removing the FTS5 `secure-delete` option was not observable. The trigram index keeps 3-character fragments, which the file probe cannot see. A test now pins the option. This is recorded as a **configuration pin, not a behavioural proof**.
- **Pass 2:** **57/57**.

## Deferred, by design
- **Lessons:** promotion with evidence and quarantine of malicious records (SEC-15) are WP-06.
- **Wider use:** context assembly for provider requests, and the research workflow writing RESEARCH memory, are WP-07.
- **Retention:** the trusted core runs `sweep`. Scheduling it, and an event per retention deletion, come with the workflow (WP-07). Tombstones already record each one.
- **Approval:** the retention values need owner approval before real data is used (§8).
- **Agent identity:** `AgentBinding` is created in-process by the core. Binding an agent's OS identity over IPC comes with the transport (G07/G10), as in G03.
- **Reviews:** AI self-review only (C-6).
