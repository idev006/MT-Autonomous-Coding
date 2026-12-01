# P03 evidence — WP-P03-04: durable trusted store (SQLite) and core composition (AES-013/015)

- **Branch:** `phase/P03-walking-skeleton`.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic only, in temporary folders. The real LocalAppData was never written.

## What was built
- **`mtac.infrastructure.sqlite_store.SQLiteStore`** (StorePort):
  - **Settings:** WAL journal, `synchronous=FULL`, foreign keys on. The settings are verified at open, and the store refuses to run if WAL is unavailable.
  - **Atomic writes:** every write is one `BEGIN IMMEDIATE` transaction, so state, durable events and the receipt commit together. The write lock is held from the start of the transaction.
  - **Consistent reads:** each read is one snapshot transaction.
  - **Single writer:** one connection per store, serialized by a lock. **One owner process per database**, enforced by an exclusive OS lock on `<db>.lock` held for the store's lifetime (blueprint §4.1 single-instance ownership). The lock is released on close and after a failed open.
  - **Schema:**
    - derived from `specs/v060/persistence.sql`: `project`, `run`, `stream_head` (with epoch), `event_journal` and `command_receipt` keep their keys and CHECKs;
    - added only for the port: full event envelope columns (needed for replay), receipt metadata, `approved_contract`, `run_approval` and `store_meta` (stream epoch);
    - `STRICT` tables.
  - **Append-only in the database itself:** triggers refuse UPDATE/DELETE on events, receipts and approvals, and any change to a run's contract hash or identity (defense in depth beyond the code checks).
  - **Versioning:** `user_version`=1, created in one transaction. A newer schema (`schema_too_new`) or a foreign database (`unknown_database`) is refused, never adopted. The path must be absolute and end in `.sqlite3`.
- **Parity with the memory store:** SQLite enforced two rules the memory reference store did not, so the memory store now enforces them too and the shared contract tests cover both:
  - an approval only for an existing run;
  - unique event and approval ids.
- **Composition root (`mtac.bootstrap.build_core`):**
  - the store lives at `PathManager.database_path()`, validated under `data_dir()` before and after its folder is created;
  - registry, `CoreFacade` and `Governor` are wired with the real UTC clock and `uuid4`;
  - trusted core identities are scoped to the registered projects;
  - nothing is created in the workspace root.
- **Fitness:**
  - `SQLiteStore`, `CoreFacade` and `Governor` may be constructed only in the composition root;
  - infrastructure may not import core, application, shells, engines or bootstrap.

## Tests
- **`tests/unit/test_sqlite_store.py`** (32 tests):
  - **Shared contract on SQLite:** the StorePort contract (7) runs on SQLite. **The whole core suite** (COM-001/012/019, SEC-12, ADV-04/16, concurrency: 15 tests) is **re-run on SQLite** via a store-parametrized rig.
  - **Pragmas and schema:** WAL, FULL, foreign keys, version and integrity.
  - **Restart (COM-001 across a process restart):** the database is byte-for-byte the same after reopening. A retried command after the restart returns the **same receipt and run**. Events replay in order with the payload intact, and run status is preserved.
  - **Crash mid-transaction:** a child process writes a run, an event and a revision bump, then `os._exit` without committing. The database is **unchanged** and the integrity check passes.
  - **Hard exit after commit:** the committed work survives.
  - **Single owner:** a second open in the same process, and an open from another process, both give `store_locked`. After close, and after the owning process exits, the database opens again.
  - **Write lock reserved up front:** another connection cannot `BEGIN IMMEDIATE` during a transaction, but WAL reads still work.
  - **Append-only triggers:** 7 raw SQL UPDATE/DELETE attempts are refused.
  - **Schema rules:** a newer version is refused, the lock is freed, and a reopen works after the fix; a foreign database is refused; bad paths are refused.
  - **`build_core` end to end:** run start, then approval, then `gate.passed` at sequence 3. A second `build_core` on the same database is refused.
- **FULL:** `docs/evidence/P03/WP04_FULL_OUTPUT.txt`, overall exit 0, SHA-256 `f8461149c06bc08e757fd889b46ed42111755736dc30d6c404c2efdf1dc5285a`.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product | 197 | 196 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  The known gap FAILs as expected.
- **Mutation check** of `sqlite_store.py` (`docs/evidence/P03/WP04_MUTATION_OUTPUT.txt`):
  - **run 1:** 14 of 16 killed;
  - **the 2 survivors were test gaps:**
    - `BEGIN IMMEDIATE` replaced by a deferred `BEGIN` was not detected. A test now proves the write lock is held from the start;
    - releasing the owner lock after a failed open was not detected, because the old test reopened a *different* file. It now reopens the same file;
  - **run 2:** both killed (**2/2**).

## Limitations
- **Power loss is not tested.** A hard process exit (`os._exit`) is not a power cut. `synchronous=FULL` with WAL is SQLite's documented durable setting, but an OS crash or power-loss test is not done (G08 recovery).
- **No online backup or restore drill yet** (blueprint §7, G08). There is no migration beyond version 1, and no subscriber offsets or stream resync.
- **Fixed stream epoch.** The epoch is set once per database. Restore-driven epoch changes come with backup/restore.
- **Identity scope is set at build time.** Trusted identities are scoped to the projects registered when the core is built; a project registered later needs a rebuild. There is no project command yet.
- **The OS lock is Windows-specific** (`msvcrt`), per ADR-026.
