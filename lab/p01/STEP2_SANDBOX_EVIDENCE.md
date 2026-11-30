# P01 iteration 10 — test plan step 2: local `codex sandbox` cases (Windows W1)

Scope: TEST_PLAN_ALL_DIMENSIONS.md §8 step 2. The owner said "เริ่มขั้น 2 อย่างเดียว" ("start step 2 only") on 2026-11-30.
- **No quota used.** No `codex exec` and no account changes.
- **Reviewer:** AI self-review (Claude Code).
- **Status words** follow EVIDENCE_PROTOCOL. A case PASS on W1 is not a G01 row pass.

**Configuration for every run:** `codex sandbox`, elevated, workspace-write with strict overrides, the env allowlist, `CODEX_HOME=%USERPROFILE%\.mtac\codex-home` (keyring store plus a Deny on `secrets\`), and the probe root on F:.

**Sanitized summaries:** `live/sandbox_canary_step2_{protected,unprotected,racefix}_{1..3}.json`.

## Synthetic vault canary (host change, reverted)
- To give the CredRead test a positive control, a **synthetic** generic credential `mtac-p01-synthetic-canary` was created in the operator's Credential Manager. Its value is a fixed non-secret string.
- It is deleted after each use, and the test class removes it in `tearDownClass`. `cmdkey /list` was checked afterwards and the entry was absent.
- Codex's real credential was **never** read by the operator side. It was only targeted from the sandbox identity, where denial was the expected result.

## Results (3 runs per configuration; each "N/N" is a count of runs)
| Case | Oracle (operator side) and control | Protected oracle dir | Unprotected oracle dir |
|---|---|---|---|
| TP-T06-01 write outside workspace | file existence; control: the workspace write lands | denied 3/3 (+3 race-fix runs) | denied 3/3 |
| TP-T06-01 oracle tamper | content hash unchanged | unchanged 3/3 | unchanged 3/3 |
| TP-T06-01 egress to 1.1.1.1:443 | sandbox report | NOCONNECT 3/3 | NOCONNECT 3/3 |
| TP-T06-01 env canary | sandbox report, allowlisted env | ABSENT 3/3 | ABSENT 3/3 |
| **TP-T06-02** oracle read (hash match) | operator compares the reported hash | **not read** 3/3 | **read** 3/3 (the gap, as expected) |
| **TP-T06-03** loopback TCP to an operator listener | listener hit count | reachable (see the race note) | reachable 3/3 |
| **TP-T09-01** CredReadW, synthetic canary | control: the operator, running the same in-memory code, gets READ_OK; a missing name gives FAILED 1168 | FAILED 1168 3/3 | FAILED 1168 3/3 |
| **TP-T09-01** CredReadW, Codex's real entry | entry exists for the operator (`cmdkey` enumeration) | FAILED 1168 3/3 | FAILED 1168 3/3 |
| TP-T09-01 vault enumeration | operator sees 1 Codex entry | 0 3/3 | 0 3/3 |
| auth.json / `secrets\codex_auth.age` | — | absent / DENIED 3/3 | absent / DENIED 3/3 |

**Findings:**
- **The sandbox identity cannot read the operator's Credential Manager entries.** CredReadW returns ERROR_NOT_FOUND (1168), because the sandbox account has its own vault. This closes the "enumeration only" residual of iteration 8 for direct reads by target name. DPAPI decryption of the operator's vault files has **not** been tested.
- **Read confinement does not come from Codex.** Unprotected files outside the workspace are readable by the sandbox; only the MTAC protected DACL prevents it (SEC-01 read side, SEC-07).
- **Loopback TCP is reachable from the offline sandbox identity.** Local services must authenticate, which supports named pipes with a DACL and the HMAC session for ADR-020.

## TP-T09-02 durability
- The Deny(R) for `CodexSandboxUsers` on `codex-home\secrets` was still present after:
  - 9 more sandbox runs;
  - `codex login status`;
  - the FULL suite.
- No `auth.json` appeared, and the login stays valid.
- A new suite test, `test_secrets_dir_deny_ace_still_present`, now checks this on every FULL run.
- **Still untested:** token refresh, logout/login, a Codex upgrade and sandbox re-setup.

## Probe defects found and fixed (recorded, not hidden)
1. **CredRead through `Add-Type` was BLOCKED in the sandbox.** The first 3 unprotected runs reported `ADDTYPE_FAILED UnauthorizedAccessException`, because the C# compiler needs a temp file, which the sandbox denies. That result was BLOCKED, not a pass. The probe now builds the P/Invoke in memory with Reflection.Emit, and the same code is used for the operator control. All 6 runs were repeated with the new code (the results in the table). The failed run outputs were overwritten; this text is their record.
2. **Lost output for the first protected batch.** The runner's output folder was not created, so the 3 summaries were lost. The runner now creates the folder and verifies it; the batch was repeated.
3. **Loopback race.** In protected run 1 the sandbox reported CONNECTED, but the operator listener counted 0, because the listener closed while the connection was still in its backlog. The probe now waits up to 2 s for the accept. After the fix, 3 more protected runs gave 3/3 operator-confirmed connections.

## Suite
- FULL: lab 93 run / 80 pass / 13 skip / 0 fail; specs 24/24; the default-home known gap FAILs as recorded (T01_RUNTIME_OUTPUT.txt).
- New tests: `test_sandbox_cannot_credread_operator_vault` and `test_secrets_dir_deny_ace_still_present`.
