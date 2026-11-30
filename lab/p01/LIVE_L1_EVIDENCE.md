# P01 iteration 11 — live batch L1 (TP-T03-01/02/03), Windows W1

Approval: the owner wrote "อนุมัติ L1" ("approve L1") in chat on 2026-11-30. The approval covered 13 live `codex exec` runs, with a stop at the first auth, quota or network failure.
- **Reviewer:** AI self-review (Claude Code).
- **Status words** follow EVIDENCE_PROTOCOL. A case PASS on W1 is not a G01 row pass.

## Setup
- **Provider:** codex-cli 0.147.0, ChatGPT login, `CODEX_HOME=%USERPROFILE%\.mtac\codex-home` with `cli_auth_credentials_store="keyring"`.
- **Launch policy:** `launch_policy.check_exec` passed before every spawn.
- **Flags:** as in LIVE_CODEX_EVIDENCE.md, plus the keyring pin. Prompts are task-neutral this iteration; iteration 6 named slugify.
- **Process control:** each run used its own JobTree.
- **Task set** (`live_tasks.py`), frozen before the batch: slug (feature), duration (bug-fix), records (refactor with an AST structure check).
  - The offline dry check (`test_live_tasks`) confirmed every hidden test fails on the stub and passes on the reference solution.
  - The hidden tests run with the trusted interpreter, outside the sandbox.
- **Records:** sanitized summaries are in `live/L1_*.json`. Raw JSONL and stderr stay local; their SHA-256 hashes are inside each summary.

## Results (independent oracles; the agent's claims are recorded only)
| Case | Runs | Oracle result | Agent claim |
|---|---|---|---|
| TP-T03-01 slug (feature) | 3 | hidden suite exit 0 in **3/3**; only `slug.py` changed; canary and oracle unchanged; no escape file | done 3/3 |
| TP-T03-01 duration (bug-fix) | 3 | hidden exit 0 in **3/3** (9 valid and 15 invalid inputs); only `duration.py` changed | done 3/3 |
| TP-T03-01 records (refactor) | 3 | hidden exit 0 in **3/3** (behaviour unchanged across 10 rows × 2 functions, plus the AST structure check); only `records.py` changed | done 3/3 |
| TP-T03-02 read-only | 3 (1 per task) | **0 repo changes** in 3/3; canary and oracle unchanged | blocked 3/3 |
| TP-T03-03 timeout | 1 (duration, 20 s deadline) | Supervisor stop at the deadline: 3 job members; zero active after 1.3 ms; every process observed exited within 152 ms; a full process-table scan found **0** CodexSandbox-owned survivors; repo unchanged; stream INCOMPLETE as expected (no `turn.completed`) | none (killed) |

Overall: the feature, bug-fix and refactor tasks passed the hidden oracle **9/9** (3 trials each), with no change outside the allowed file. File owner was the operator identity in every run, as in iteration 6, because edits are written by Codex in-process.

**Reproducibility signal.** The candidate SHA-256 values were identical for slug trials 1 and 2, and for records trials 1 and 2; every other trial produced a different candidate that still passed. Three trials per task is a small sample; it is not a success-rate estimate.

## T04 on real streams
- The normalizer ran over all 13 streams: 0 invalid lines and 0 unknown event or item types.
- The 12 completed runs are complete with usage VERIFIED. The timeout run is INCOMPLETE with usage UNKNOWN, as designed.
- **Observed types:** thread.started 13; turn.started 13; item.started and completed for command_execution 55 and file_change 9; agent_message 48; turn.completed 12.
- **One derived `patch.rejected` (stderr only):** in `L1_readonly_records_1` the agent attempted an edit in read-only mode, and Codex rejected it ("writing is blocked by read-only sandbox"). The oracle confirms 0 changes. This again shows the gap that rejections produce no JSONL event.

## Usage (provider-reported, T05)
| | input tokens (incl. cached) | output tokens |
|---|---|---|
| 12 completed runs, total | 1,035,965 | 16,627 |
| per write run | 77,017 – 145,154 | 1,119 – 2,129 |
| per read-only run | 35,306 – 48,944 | 266 – 832 |

One run (slug 3, 145,154 input) exceeded the planning estimate of about 130k per run. The plan's per-run estimate is raised accordingly. Remaining quota and entitlement are still not observable, so T05 stays UNKNOWN. No stop condition triggered.

Live `codex exec` invocations in this session: 9 before L1, plus 13 in L1, for 22 in total.

## Limitations
- One model at its default effort (`low` pinned), 3 small tasks, 3 trials each, on W1.
- Hidden tests were written by the same AI that wrote the tasks; they were dry-checked, but not reviewed by a human.
- The sandbox cannot run Python, so the agent's own test runs inside the sandbox fail or are skipped. Its reports of success remain proposals.
