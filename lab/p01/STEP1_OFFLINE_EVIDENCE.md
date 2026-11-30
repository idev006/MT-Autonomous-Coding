# P01 iteration 9 — test plan step 1: offline and no-quota cases (Windows W1)

Scope: TEST_PLAN_ALL_DIMENSIONS.md §8 step 1. The owner said "เริ่มขั้น 1" ("start step 1") on 2026-11-30.
- **No quota used.** No `codex exec`, no `codex sandbox`, no ACL or account changes, no downloads.
- **Reviewer:** AI self-review (Claude Code), not independent human review.
- **Status words** follow EVIDENCE_PROTOCOL. PASS below means the named **case** passed on W1. It does not mean a G01 row passed.
- **Host:** W1, as in P01_WINDOWS_REPORT.md. Python 3.13.5 venv `.env`.
- **Full suite and source hashes:** T01_RUNTIME_OUTPUT.txt. FULL result: lab 91 run / 78 pass / 13 skip / 0 fail; specs 24/24; the default-home known gap FAILs as expected.

| Case | Probe / test | Oracle and control | Result |
|---|---|---|---|
| TP-T04-02 | `test_event_normalizer` (6) | Unknown types and fields are kept, not dropped. A truncated, torn or non-object stream is INCOMPLETE. Usage without numbers is UNKNOWN. Control: the known stream is complete and VERIFIED. | PASS (synthetic) |
| TP-T04-02 (real data) | normalizer on the iteration 8 raw stream (local only, never committed) | Complete; 19/19 events known; usage VERIFIED, 123,728 in / 1,569 out, matching LIVE/T09 evidence | PASS |
| TP-T04-03 | same | A stderr `patch rejected:` line produces a derived `patch.rejected` event; other stderr lines do not | PASS (synthetic) |
| TP-T04-05 | same | Only `0.147.x` is accepted; 0.148, 1.0, empty and garbage input are refused | PASS |
| TP-T05-03 (ADV-18) | `test_provider_policy_spike` | Quota exhaustion gives EXHAUSTED, 1 call, a checkpoint written, and 0 calls to the paid fallback | PASS (fake) |
| TP-T02-03 (ADV-17), offline part | same | An auth failure stops with no retry, 1 call, no fallback | PASS (fake); live part NOT_RUN |
| ADV-19 policy | same | Network loss gets 2 retries with 10/20 ms backoff, then BLOCKED. Control: recovery within the retry budget gives OK | PASS (fake); live TP-T05-02 NOT_RUN |
| TP-T06-05 | `test_launch_policy` (6) | The live probe's real argv passes for all 4 modes. Each of these is refused: bypass/approve/oss/enable/add-dir/profile flags, danger-full-access, a missing `-s`, a non-allowlisted `-c` (7 variants), missing required flags, and a non-exec subcommand. Flag names come from `codex exec --help` 0.147.0. | PASS |
| TP-T09-06 | same | A missing CODEX_HOME, the default `~/.codex` and a foreign CODEX_HOME are all refused. The policy is now enforced inside `codex_live_probe.py` before spawn. | PASS |
| TP-T07-02 (ADV-20) | `test_win_cancel_extended` | Hung parent and child (blocked stdin): all 3 processes alive before stop (control), all exited after; terminate under 2 s; 3 repetitions | PASS |
| TP-T07-04 (COM-014 / ADV-30, offline) | same | The flood exceeded 1000 lines in 1 s (control). The control-lane stop killed the tree in under 2 s. The transient buffer stayed at 64 KiB or less, with drops greater than 0. 0 processes active afterwards. | PASS |
| TP-T07-05 | same | With `close_fds=True` (the launcher's setting) the supervisor's pipe received 0 bytes. Positive control: with `close_fds=False` the child wrote `X` into it. | PASS |
| TP-T07-03 | `tools/bench_cancel.py 30` → `live/t07_cancel_latency_w1.json` | 3 modes × 30 trials; every process exited in every trial. Observed-exit p50 / p95 / max: tree (5 processes) 11.1 / 11.9 / 91.2 ms; hang 5.5 / 10.6 / 11.1 ms; flood 5.6 / 11.1 / 11.2 ms | MEASURED (W1, 5 ms poll granularity) |
| TP-T08-01 (COM-002 subset) | `test_mtcp_pipe_spike` (9 tests, 3/3 runs, ResourceWarnings as errors) | Duplicate keys, NaN, a non-object, invalid UTF-8 and nesting are rejected before the handler (handler count unchanged); the stream stays in sync (control); an oversized header causes a disconnect | PASS |
| TP-T08-02 (COM-020) | same | Rejected: tampered body (bad_mac), replayed counter, unknown session, major version 2.0, expired session. Control: a valid call is accepted. Every reason is read from the server audit log. | PASS |
| TP-T08-02 (identity binding) | same, child process | A session bound to the child's PID is accepted. The same key used by another process (stolen) is rejected with `identity_mismatch`. | PASS |
| TP-T08-03 (COM-020) | same, squatter process | Layer 1: the client refuses when the server PID does not match the expected one. Layer 2: with the PID check fooled, the squatter cannot produce the key proof, so `ForgedServer` is raised. | PASS |
| TP-T08-04 (COM-012) | same | A forged `principal` in the payload is ignored; PID and SID come from the OS | PASS (same-user; cross-identity is in ISOLATION_IPC_EVIDENCE.md) |
| TP-T08-05 | same | 3 concurrent clients × 20 calls: the reply sid and echo always match the caller's own; 60 handled. A stale epoch gets `resync_required`; control: the current epoch is resumed. | PASS |
| TP-T08-06 (COM-029 subset) | same | 8 malformed frames, then the client is rate-limited. The control lane answered a hello in under 1 s throughout. A third client gets ERROR_PIPE_BUSY when instances are exhausted. An idle connection is dropped. | PASS |
| TP-T08-07 | same | Loopback TCP accepts and reads data from any local process before auth, and exposes only an address with no OS identity (ADR-020 input) | RECORDED |
| TP-T09-04 | `secret_scan.py`; control `test_secret_scan` | 148 files scanned (the repo, raw live output, MTAC home `log/`, `.sandbox/`, `logs_2.sqlite`); **0 unexpected hits**; 1 allowed definition site (the canary constant). The planted canary, JWT, key and token field are all detected and none is echoed. `secrets\`, `.sandbox-secrets\` and `.git` were not scanned. | PASS |
| TP-T10-05 | `test_qt_spike` (+2) | ASCII digits for 5 more locales × 5 values; control: native digits from Qt in at least 3 locales. The Thai sample is fully covered by the default UI font (Segoe UI). | PASS |
| TP-T11-01 | `tools/resource_probe.py all` → `live/t11_resources_w1.json` | Sampler control: a busy process reads 11.1% against an expected 12.5% of host. Idle pipe server over 300 s at 1 s: working set p50 19.2 MB (max 19.3), private 10.1 MB; CPU mean 0.02%, p95 0.20%, max 0.39% | MEASURED (W1) |
| TP-T11-04 | same | 100 authenticated cross-process round trips after a 10-call warm-up: p50 1.6 ms, p95 6.6 ms, max 17.4 ms. The earlier smoke run gave p95 1.0 ms, so there is run-to-run variance. | MEASURED (W1) |
| TP-T11-03 | same | 30 starts each, warm cache, venv redirector. Core lab modules: first 434 ms, p50 409, p95 453, max 731 ms. QApplication: first 666 ms, p50 639, p95 704, max 787 ms. | MEASURED (W1) |
| FULL tier in repo | `tools/run_suite.py` | Replaces the scratchpad runner; the source hash list now includes `tools/` and `.claude/hooks/` | DONE |

## Not done in step 1 (and why)
- **TP-T10-01** (pyside6-deploy/PyInstaller build) needs a new dependency download, so it is held for owner OK.
- **TP-T11-02** (active `exec` resources) uses quota and belongs to batch L4.

## Defects found and fixed in this iteration (recorded, not hidden)
1. **T08 test-design bugs** (all caught by the Claude Code hook on first write):
   - a second client on a single-instance server;
   - worker clients never closed;
   - a squatter that accepted only one connection.
2. **T07-05.** An assertion that could never fail was removed; the real oracle is the bytes received.
3. **`run_suite.py`.** The username-leak check could have falsely refused output because hex digests contain digits. It now checks only the non-hash lines.
4. **`launch_policy.py`.** Two forbidden flags that I had added without grounding (one does not exist in 0.147.0) were removed before the first run.
5. **Behaviour change.** `codex_live_probe.py` now refuses to launch unless CODEX_HOME is the MTAC home and the keyring store is pinned. Earlier recorded runs predate this.

## Limitations
- W1 is not target hardware. Latencies use 5 ms polling. Identity-binding tests are same-user; the cross-identity pipe results are from iteration 7.
- The session-key delivery channel is the child's stdin in the probe. The production broker channel is a design decision (ADR-020).
- The TCP comparison is minimal. MT-CP topic schemas, receipts and journal replay are out of scope for G01.
