# G07 code review by a Fable 5.2 sub-agent (P07, branch `phase/P07-qa-security`)

**Kind:** AI review of AI work, read-only. It is not an independent human review. The reviewer read the diff and files; it ran no tests (FULL, the security suite and the mutation check were running on the host).
**Every finding was checked by the implementing agent before acting on it.** No finding was accepted on the reviewer's word alone. Plan review of TD-012..TD-018 (rev 2, R1–R8) happened before code; that record is in `docs/governance/TEAM_DECISIONS.md`.

## Pass 1 — code on `b836d21` (range `b561229..b836d21`, WP-01..09)
Verdict: no blocker, two MAJOR, the rest minor. MAJOR-9 (from plan review) fixed for rows inside the run; one residual (MAJOR-A).

| # | Sev | Finding (short) | Handling | Where |
|---|---|---|---|---|
| A | major | Gate collected `approval.granted`, `test.completed`, `candidate.created` by run id over the whole stream; a row below `run.started` (outside the verified chain range) edited into this run's approval would pass | fixed in `c56eefd`: evidence counts only from the run's first `run.started`; no start → `evidence.chain_broken`; chain check starts at that seq. Test forges seq 1 + an approval row (memory, SQLite). Mutant added | `core/governor.py` `_run_events`, `decide_gate`; `test_mandatory_gate` |
| B | major | Export dumped stored manifests and events without the TD-016 item 2 checks | fixed in `c56eefd`: `integrity_findings` — chain from the run's start to head, manifest re-hash, manifest matched to its `evidence.recorded` (hash, chain_seq, chain_head), entry at chain_seq still hashes to chain_head; any finding refuses the export (audited). Tests: edited manifest, edited event (memory, SQLite). Mutant added | `core/evidence_export.py`, `core/facade.py`; `test_evidence_export` |
| 1 | minor | A failed audit write dropped the entries | fixed: re-queued, bounded (`REQUEUE_CAP` 1024), overflow counted in `write_failures` | `core/audit.py`; `test_security_audit` |
| 2 | minor | `dispatch` had no flush after a handler's secret refusal | fixed: `dispatch` flushes in `finally` (shells call it outside transactions; checked by grep of callers) | `core/facade.py` |
| 3 | minor | `_last_surface` unbounded | fixed: `SURFACE_CAP` 1024 | `core/audit.py` |
| 4 | minor | Suppressed rows carry no project | carried (packet) | |
| 5 | minor | Owner-text topics get TOKEN over the whole payload; R5 says ALL for non-text fields | carried (packet) | `core/facade.py` |
| 6 | minor | `_secret_refused` returns `stopping` (R6 says `stopped`); its `_fail` is not fenced | carried (packet) | `core/scheduler.py` |
| 7 | minor | `dont_write_bytecode` set after the package import; no `-B` launcher | partly fixed: `run-cli.bat` runs `-I -B`; any other use of the interpreter still writes caches and then every run refuses until re-sealed (fails closed) — carried | `run-cli.bat`, `__main__.py` |
| 8 | minor | Sealing leaves no journal record | carried (packet) | |
| 9 | minor | Binding compares `candidate.created` trees with each other, not with the candidate store (TD-016 item 3) | carried (packet) | `domain/evidence.py` |
| 10 | minor | Export path check did not refuse UNC or device paths | fixed: `out_not_local` | `bootstrap.py`; `test_evidence_export` |
| 11 | minor | U/N/B/L counts registry parts; overlapping IDs (ADV-13/SEC-04, ADV-14/SEC-01, ADV-12/AR4-11) | packet quotes counts "per registry part" and gives distinct-ID counts | |
| 12 | minor | `tree_clean` ignores untracked files | fixed: runner also reports `untracked_files` | `lab/p07/security_suite.py` |

Confirmed sound by the reviewer: gate order and atomicity; secret-guard coverage of every durable write path and the TOKEN/ALL sets; R11 safe (`research_workflow` checks `question`/`gap`, `domain/fetch` checks `url` before storage); no P03–P06 guard weakened (INVALID→UNCLASSIFIED exempts only the two `runtime.*` security reasons; v3 keeps v2 fields); seal classification and wiring per R10; registry spot-check honest.
Not checked by the reviewer: the in-memory store's chain/audit implementation; the mutation list; most registry entries beyond the spot-check.

## Pass 2 — fixes on `c56eefd` (range `b836d21..c56eefd`)
Verdict: MAJOR-A closed (also checked the counter-move: an older row edited into this run's `run.started` becomes `start`, so it lies inside the verified range and its hash mismatch is caught). MAJOR-B closed for manifests and in-run events, with one gap; no serious new problem; the unfixed minors are acceptable as carried items and none should block a G07 decision.

| # | Sev | Finding (short) | Handling |
|---|---|---|---|
| 13 | minor | `build_export` still collected events by run id over the whole stream: an older row edited to this run's id lies below the range `integrity_findings` verifies | fixed on the final candidate: events are exported only from the run's first `run.started`; test `test_rows_before_run_started_are_not_exported`; mutant added |
| 14 | minor | Audit re-queue puts entries back at the head: an entry that can never be written blocks later flushes until the cap, then new rows are dropped and counted | carried (packet) |
| 15 | minor | `export_path_check` refuses UNC and device paths, but a mapped network drive letter still passes | carried (packet) |

Reviewer's advice on carried items, adopted in the packet: state TOKEN-over-whole-payload as a deviation from R5; put the `_secret_refused` `stopping`/unfenced `_fail` item into the P10 worker conditions beside TD-010; note that the verifier checks the candidate against the Git store at verification time (binding compares event trees only); sealing has no journal record but the manifest carries the seal hash. Confirmed fine: `run-cli.bat -I -B` (the package resolves through the venv's `.pth`, not `PYTHONPATH`), the `dispatch` flush, the `_last_surface` cap.
