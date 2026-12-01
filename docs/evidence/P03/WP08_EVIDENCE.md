# P03 evidence — WP-P03-08: execution boundary (MAC-007 EXEC-01) and Git candidates (MAC-016 GIT-01)

- **Branch:** `phase/P03-walking-skeleton`.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic only. Real processes and real Git ran in temporary folders. **No provider call was made.** The only Codex command run was `codex --version` (local, no login, no quota) in the composition test.

## What was built
- **`mtac.infrastructure.job_runner.JobObjectRunner`** (ProcessRunnerPort). It re-implements the P01 T07 design that was verified on the target host:
  - **Containment:** the root is created `CREATE_SUSPENDED`, assigned to a fresh Job Object, and only then resumed, so no descendant can start outside the job. The job has `KILL_ON_JOB_CLOSE` and **no breakaway permission**.
  - **Launch:** no shell; stdin closed; **only the environment the caller passes** (passing none is refused); UTF-8 line streaming on reader threads; bounded line length.
  - **Termination:** `terminate()` returns True **only after the job reports zero active processes**. `close()` releases the job, which kills any leftover process, and reaps the root.
- **`mtac.infrastructure.git_candidates.GitCandidates`** (VcsPort):
  - **Trusted history:** each project's history lives in a **trusted bare repository** under `PathManager.data_dir()/repos`, imported with `clone --bare --no-local --no-hardlinks`.
  - **Agent workspace:** an attempt workspace (`workspace_dir(project)/attempts/<attempt>`) is a plain checkout of the exact base commit with **no Git metadata**. The agent has no hooks, config, filters or index to tamper with (blueprint §8: "Git worktree is convenience, not security").
  - **Capture runs from the trusted side:** trusted git-dir plus the attempt work tree plus a per-attempt index in the trusted area. System and global config are ignored, hooks point at an empty trusted folder, and fsmonitor is off.
  - **Rejected before capture:**
    - **any reparse point/junction**, found by re-hashing through PathManager;
    - **any `.git` entry** the agent planted;
    - an empty change.
  - **Candidate:** a commit whose parent is the base, with a fixed MTAC identity, under the **write-once** ref `refs/mtac/candidates/<run>/<attempt>`. `update-ref` uses the zero old value, so a racing writer is refused too. `verify` re-checks the ref, tree and parent against the exact SHA (protection against swaps).
- **Codex adapter:** may now be given an argv prefix as its executable (used to launch a recorded-stream double); the launch policy still checks every argument after it. **Finished sessions release their job.**
- **`mtac.bootstrap.build_execution`:** wires the runner, Git candidates and the gateway.
  - The Codex adapter is registered **only when the installed CLI is a supported version**, probed with `codex --version` under a Job Object.
  - A missing or unsupported CLI means **no provider at all** (fail closed).
  - Tool lookup (`find_tool`) lives in PathManager, the environment authority.
- **Fitness:** the runner, Git candidates, gateway and Codex adapter may be constructed only in the composition root.

## Findings during the work
- **Breakaway: no escape, and the test was corrected.** Under the `.venv` launcher, `CREATE_BREAKAWAY_FROM_JOB` *succeeds*, which first looked like an escape. A probe showed the child **stays in our job** (`IsProcessInJob`) and **dies on terminate**: it leaves only the launcher's own nested job, as P01 T07 had already recorded. The test now asserts the security property itself (still in our job, killed by terminate) instead of "creation refused". No product change was needed.
- **Leaked SQLite handle (fixed).** `SQLiteStore` leaked its connection when opening failed (for example `schema_too_new`); on Windows that file handle blocks renaming or deleting the database. Fixed, with a regression test that renames the file after a failed open. It was found by running the suite with `-W error::ResourceWarning`. A test-side pipe leak was also fixed.
- **Leaked job handles (fixed).** The Codex adapter never closed a finished session's job handle. `ProcessHandle.close()` was added to the port, and the adapter now closes it.
- **Fitness rule held.** It caught a `strftime` format again; it was replaced with `isoformat`.

## Tests (`tests/unit/test_execution.py`, 18 tests; real processes, real Git)
- **Runner (EXEC-01):**
  - stdout/stderr lines with Thai text and the exit code;
  - **the environment is exactly what was given**: a synthetic secret in the parent never reaches the child;
  - **terminate kills the whole tree**: the grandchild is verified dead by its own process handle, and the job is empty;
  - **closing the job kills leftovers within 5 s**;
  - terminate reports **failure** when the job does not empty (the confirmation is real);
  - **no breakaway from our job**;
  - no shell interpretation (`a & echo pwned > owned.txt` is printed literally and no file appears).
- **Adapter on real processes:**
  - a completed stream through a real child process;
  - **the first 401 kills the real tree in under 5 s**, against the roughly 60 s Codex would spend retrying, and the tree is verified empty;
  - cancel kills a hung real process;
  - finished sessions release their job.
- **Git (GIT-01):**
  - the workspace has no Git metadata; a re-used attempt and an unknown base commit are refused;
  - capture gives the exact changes (`M src/booking.py`, `A tests/test_booking.py`) and a verifiable candidate; the ref is write-once; the same edit in another attempt gives the same tree;
  - **the ref stays write-once even when the existence check is bypassed** (`update-ref` with the zero old value refuses);
  - **a swapped ref is detected**;
  - an empty change, **planted `.git` metadata** and **a junction to an outside folder** are each refused;
  - an undefined `.gitattributes` filter never runs and the trusted hooks folder stays empty;
  - invalid attempt ids and a naive time are refused.
- **Composition:** `build_execution` gives the runner, Git candidates and the gateway. On this host it **probed `codex-cli 0.147.0` and registered the Codex adapter**; without Codex there is no provider.
- **FULL:** `docs/evidence/P03/WP08_FULL_OUTPUT.txt`, overall exit 0, SHA-256 `8a92ddeae408c629274db34130ef3538fac7953077c5a502dce98d02a6d5ea1a`.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product | 268 | 267 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  The known gap FAILs as expected.
- **Mutation check** (`docs/evidence/P03/WP08_MUTATION_OUTPUT.txt`, run with `-W error::ResourceWarning`):
  - **run 1:** 14 of 18 killed;
  - **all 4 survivors were real test gaps**, and a test was added for each:
    - without `KILL_ON_JOB_CLOSE`, `close()` silently waited about 60 s for the tree to exit by itself (shown by a probe); the test now requires the kill within 5 s;
    - nothing tested the termination-confirmation loop;
    - nothing tested the zero-old-value race guard on the candidate ref;
    - nothing tested that a session releases its job;
  - **run 2:** all 18, **18/18 killed**.

## Limitations
- **A Job Object is lifecycle control, not a sandbox.** Filesystem, credential and egress isolation is ADR-007: P01 verified it for supervised use; the separate `mtac-agent` identity (option B) is still open for unattended use.
- **No live Codex execution yet.** A real candidate created by Codex is the WP-P03-10 vertical slice (an owner-approved live batch).
- **Workspace and history are not removed.** Attempt workspaces and the trusted bare repository grow over time; the retention policy is pending (DATA_AND_RETENTION).
- **Attributes can affect the stored text.** `.gitattributes` text/eol rules inside the candidate still apply when it is captured. Filter drivers are inert because they are not defined in the trusted config.
